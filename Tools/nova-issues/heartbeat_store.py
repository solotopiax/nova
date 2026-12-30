"""心跳只保留每个工作区的最新原文。版本证据、短期质量统计和身份同步各自独立。"""

from hashlib import sha256
import json
import time

from compact_usage import DAY, RECENT_DAYS, window_start


# 三分钟一段。段内仅按秒累计总数和正常数，保留滚动窗口及自定义心跳周期的精确边界。
SEGMENT = 180
SCHEMA = (
    """CREATE TABLE heartbeat_segments(
        project TEXT, start INTEGER, counts TEXT NOT NULL, PRIMARY KEY(project,start)) WITHOUT ROWID""",
    "CREATE INDEX heartbeat_segments_time ON heartbeat_segments(start)",
    """CREATE TABLE heartbeat_failures(
        project TEXT, observed_at INTEGER, code TEXT, target TEXT, samples INTEGER, last_observed_at INTEGER,
        PRIMARY KEY(project,observed_at,code,target)) WITHOUT ROWID""",
    "CREATE INDEX heartbeat_failures_time ON heartbeat_failures(observed_at)",
    """CREATE TABLE heartbeat_changes(
        id INTEGER PRIMARY KEY, project TEXT, workspace TEXT, observed_at INTEGER, reasons TEXT)""",
    "CREATE INDEX heartbeat_changes_time ON heartbeat_changes(observed_at)",
    """CREATE TABLE heartbeat_activity(
        id INTEGER PRIMARY KEY, project TEXT, workspace TEXT, framework TEXT, day INTEGER,
        observed_at INTEGER, samples INTEGER, UNIQUE(project,workspace,framework,day))""",
    "CREATE INDEX heartbeat_activity_time ON heartbeat_activity(day)",
    """CREATE TABLE heartbeat_versions(
        project TEXT, workspace TEXT, framework TEXT, id INTEGER, observed_at INTEGER, received_at INTEGER,
        reporter TEXT, failure_reasons TEXT, environment_snapshot_id TEXT, environment_checked_at INTEGER,
        PRIMARY KEY(project,workspace,framework)) WITHOUT ROWID""",
    """CREATE TABLE heartbeat_identity(
        id INTEGER PRIMARY KEY, project TEXT, workspace TEXT, observed_at INTEGER, reporter TEXT, os TEXT,
        profile TEXT)""",
    """CREATE TABLE heartbeat_imports(
        project TEXT, report_id TEXT, digest TEXT NOT NULL, PRIMARY KEY(project,report_id)) WITHOUT ROWID""",
    "CREATE TABLE heartbeat_seen(token BLOB PRIMARY KEY, day INTEGER NOT NULL) WITHOUT ROWID",
    "CREATE INDEX heartbeat_seen_time ON heartbeat_seen(day)",
    """CREATE TABLE heartbeat_future(
        id INTEGER PRIMARY KEY, observed_at INTEGER, payload TEXT NOT NULL)""",
    "CREATE INDEX heartbeat_future_time ON heartbeat_future(observed_at)",
    """CREATE INDEX heartbeat_workspace_time
        ON heartbeats(project,workspace,observed_at DESC,received_at DESC,id DESC)""",
)

# 所有写入共用原表的自增序号。普通报告仅在主库明确延迟处理身份时加入待同步项。
ON_INSERT = """
CREATE TRIGGER heartbeat_latest AFTER INSERT ON heartbeats BEGIN
    INSERT INTO heartbeat_identity(id,project,workspace,observed_at,reporter,os) SELECT
        NEW.id,NEW.project,NEW.workspace,NEW.observed_at,NEW.reporter,NEW.os WHERE NEW.from_report=0;
    INSERT INTO heartbeat_versions VALUES(
        NEW.project,NEW.workspace,NEW.framework,NEW.id,NEW.observed_at,NEW.received_at,
        NEW.reporter,NEW.failure_reasons,NEW.environment_snapshot_id,NEW.environment_checked_at)
        ON CONFLICT(project,workspace,framework) DO UPDATE SET
            id=excluded.id, observed_at=excluded.observed_at, received_at=excluded.received_at,
            reporter=excluded.reporter, failure_reasons=excluded.failure_reasons,
            environment_snapshot_id=excluded.environment_snapshot_id,
            environment_checked_at=excluded.environment_checked_at
        WHERE (excluded.observed_at,excluded.received_at,excluded.id) > (observed_at,received_at,id);
    DELETE FROM heartbeats WHERE project=NEW.project AND workspace=NEW.workspace AND id<>(
        SELECT id FROM heartbeats WHERE project=NEW.project AND workspace=NEW.workspace
        ORDER BY observed_at DESC,received_at DESC,id DESC LIMIT 1);
END"""

PATROL = """
CREATE TEMP VIEW IF NOT EXISTS patrol_beats AS
    SELECT v.id,v.project,v.workspace,v.observed_at,v.received_at,v.framework,
           h.unity,v.reporter,h.os,h.session,v.failure_reasons,v.environment_snapshot_id,v.environment_checked_at
    FROM heartbeat_versions v LEFT JOIN heartbeats h ON h.id=v.id"""


def _count(db, project, stamp, failures):
    """按采样秒聚合。相同目标可同时出现多项错误，只在计算正常率时按心跳去重。"""
    start = stamp // SEGMENT * SEGMENT
    row = db.execute("SELECT counts FROM heartbeat_segments WHERE project=? AND start=?",
                     (project, start)).fetchone()
    counts = json.loads(row[0]) if row else {}
    sample = counts.setdefault(str(stamp - start), [0, 0])
    sample[0] += 1
    sample[1] += int(not failures)
    db.execute("""INSERT INTO heartbeat_segments VALUES(?,?,?)
                  ON CONFLICT(project,start) DO UPDATE SET counts=excluded.counts""",
               (project, start, json.dumps(counts, separators=(",", ":"))))
    if failures:
        db.executemany("""INSERT INTO heartbeat_failures VALUES(?,?,?,?,1,?)
                          ON CONFLICT DO UPDATE SET samples=samples+1,
                            last_observed_at=MAX(last_observed_at,excluded.last_observed_at)""",
                       ((project, stamp, f["code"], f["target"], f.get("last_observed_at", stamp)) for f in failures))


def _change(db, project, workspace, stamp, before, after):
    """只记当前工作区的故障类型变化，空列表表示恢复，重复报错时间变化不产生新记录。"""
    previous = {(f["code"], f["target"]) for f in before}
    current = {(f["code"], f["target"]) for f in after}
    if previous != current:
        db.execute("INSERT INTO heartbeat_changes(project,workspace,observed_at,reasons) VALUES(?,?,?,?)",
                   (project, workspace, stamp, json.dumps(sorted(current))))


def install(db, calendar, identity_cursor=0):
    """在调用者事务中一次迁移旧表，保留原编号和未同步署名。工作日历在查询时应用。"""
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    # 恢复旧监控库或重建空库时，新分配的序号必须越过主库已确认的游标。
    if identity_cursor:
        db.execute("""INSERT INTO sqlite_sequence(name,seq) SELECT 'heartbeats',?
                      WHERE NOT EXISTS (SELECT 1 FROM sqlite_sequence WHERE name='heartbeats')""", (identity_cursor,))
        db.execute("UPDATE sqlite_sequence SET seq=? WHERE name='heartbeats' AND seq<?",
                   (identity_cursor, identity_cursor))
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='heartbeat_segments'").fetchone():
        # 已经压缩的监控库只扩展待同步队列，不能重建旧心跳或重置主库的同步游标。
        if "profile" not in {row[1] for row in db.execute("PRAGMA table_info(heartbeat_identity)")}:
            db.execute("ALTER TABLE heartbeat_identity ADD COLUMN profile TEXT")
            db.execute("DROP TRIGGER IF EXISTS heartbeat_latest")
            db.execute(ON_INSERT)
        return
    db.execute("ALTER TABLE heartbeats ADD COLUMN environment_snapshot_id TEXT")
    db.execute("ALTER TABLE heartbeats ADD COLUMN environment_checked_at INTEGER")
    db.execute("ALTER TABLE heartbeats ADD COLUMN from_report INTEGER NOT NULL DEFAULT 0")
    for sql in SCHEMA:
        db.execute(sql)
    now = int(time.time())
    # 协议允许短时钟偏差。未来样本在到期前不能替换当前有效心跳，也不提前计入工作区活跃。
    for row in db.execute("""SELECT id,project,workspace,observed_at,received_at,framework,unity,reporter,
                            os,session,package_name,failure_reasons FROM heartbeats WHERE observed_at>? ORDER BY id""",
                          (now,)):
        _defer(db, (*row[1:], None, None, int(row[0] <= identity_cursor)))
    db.execute("DELETE FROM heartbeats WHERE observed_at>?", (now,))
    db.execute("""INSERT INTO heartbeat_identity(id,project,workspace,observed_at,reporter,os)
                  SELECT id,project,workspace,observed_at,reporter,os
                  FROM heartbeats WHERE id>?""", (identity_cursor,))
    db.execute("""INSERT INTO heartbeat_versions
        SELECT project,workspace,framework,id,observed_at,received_at,reporter,failure_reasons,NULL,NULL
        FROM (SELECT *,ROW_NUMBER() OVER(PARTITION BY project,workspace,framework
              ORDER BY observed_at DESC,received_at DESC,id DESC) AS n FROM heartbeats) WHERE n=1""")
    db.execute("""INSERT INTO heartbeat_activity(project,workspace,framework,day,observed_at,samples)
        SELECT project,workspace,framework,observed_at/86400*86400 AS day,MAX(observed_at),COUNT(*)
        FROM heartbeats WHERE observed_at>=? GROUP BY project,workspace,framework,day""",
               (window_start(now, RECENT_DAYS),))
    cutoff = window_start(now, RECENT_DAYS)
    previous, failures = None, ()
    # 按工作区逐条读取，避免把旧库全量心跳载入内存。
    for project, ws, stamp, raw in db.execute("""SELECT project,workspace,observed_at,failure_reasons
            FROM heartbeats ORDER BY project DESC,workspace DESC,observed_at,received_at,id"""):
        before = failures if previous == (project, ws) else ()
        previous = project, ws
        failures = json.loads(raw) if raw and raw != "[]" else ()
        if stamp >= cutoff and (before or failures):
            _change(db, project, ws, stamp, before, failures)
        if stamp > now - DAY:
            _count(db, project, stamp, failures)
    db.execute("""DELETE FROM heartbeats WHERE id IN (
        SELECT id FROM (SELECT id,ROW_NUMBER() OVER(PARTITION BY project,workspace
             ORDER BY observed_at DESC,received_at DESC,id DESC) AS n FROM heartbeats) WHERE n>1)""")
    db.execute(ON_INSERT)


def _defer(db, values):
    """暂存还没到观察时刻的样本，仅在到期后投影一次。"""
    db.execute("INSERT INTO heartbeat_future(observed_at,payload) VALUES(?,?)", (values[2], json.dumps(values)))


def _apply(db, values, now):
    """最新原文、版本摘要、待同步身份和短期统计在同一事务生效。"""
    project, workspace, stamp, received, framework = values[:5]
    failures = json.loads(values[10] or "[]")
    recent = stamp >= window_start(now, RECENT_DAYS)
    if recent:
        previous = db.execute("""SELECT observed_at,received_at,failure_reasons FROM heartbeats
                                 WHERE project=? AND workspace=?""", (project, workspace)).fetchone()
        # 迟到样本参加历史质量统计，但不能把已经恢复的工作区重新标为故障。
        if not previous or (stamp, received) >= previous[:2]:
            _change(db, project, workspace, stamp, json.loads(previous[2] or "[]") if previous else (), failures)
    # 旧版暂存的未来心跳只有前 14 项。扩展字段只交给同事务中触发器生成的身份队列。
    cursor = db.execute("""INSERT INTO heartbeats(project,workspace,observed_at,received_at,framework,unity,reporter,os,
                  session,package_name,failure_reasons,environment_snapshot_id,environment_checked_at,from_report)
                  VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", values[:14])
    if len(values) > 14 and values[14] and not values[13]:
        db.execute("UPDATE heartbeat_identity SET profile=? WHERE id=?", (values[14], cursor.lastrowid))
    if recent:
        db.execute("""INSERT INTO heartbeat_activity(project,workspace,framework,day,observed_at,samples)
                      VALUES(?,?,?,?,?,1) ON CONFLICT DO UPDATE SET
                      observed_at=MAX(observed_at,excluded.observed_at), samples=samples+1""",
                   (project, workspace, framework, stamp // DAY * DAY, stamp))
    if stamp > now - DAY:
        _count(db, project, stamp, failures)


def _accept(db, values, event_id, now):
    """同一项目内重复投递只认首次，短回执仅保留编号指纹和到期日期。"""
    project, workspace, stamp = values[:3]
    if event_id:
        token = sha256(f"{project}\0{event_id}".encode()).digest()[:16]
        if not db.execute("INSERT OR IGNORE INTO heartbeat_seen VALUES(?,?)", (token, now // DAY * DAY)).rowcount:
            return False
    else:
        # 旧内部调用没有信封编号，只能确认与工作区最新原文完全相同的重试。
        previous = db.execute("""SELECT observed_at,framework,unity,reporter,os,session,package_name,failure_reasons,
                                 environment_snapshot_id,environment_checked_at FROM heartbeats
                                 WHERE project=? AND workspace=?""", (project, workspace)).fetchone()
        if previous and tuple(previous) == (stamp, *values[4:13]):
            return False
    if stamp > now:
        _defer(db, values)
    else:
        _apply(db, values, now)
    return True


def record(db, project, event, received_at):
    """记录已验证的专用入口心跳。延迟上报保留其实际发生时间。"""
    data = event["data"]
    profile = {key: data[key] for key in ("device_id", "project_name", "application_identifiers") if key in data}
    return _accept(db, (
        project, event["workspace"], event["observed_at"], received_at, data["framework"], data["unity"],
        data["reporter"], data["os"], data.get("session", "editor"), data.get("package_name"),
        json.dumps(data.get("failure_reasons", ()), ensure_ascii=False),
        data.get("environment_snapshot_id"), data.get("environment_checked_at"), 0,
        json.dumps(profile, ensure_ascii=False) if profile else None,
    ), event.get("id"), received_at)


def prepare(db, reports, now):
    """折叠主库普通报告，返回可确认的编号和签名。监控库提交成功后才能清理主库原文。"""
    receipts = []
    for row in reports:
        _, project, workspace, stamp, received, framework, unity, reporter, os, session, failures, *extra = row
        snapshot, checked, event_id, digest, package, deferred, profile = (extra + [None] * 7)[:7]
        if not event_id:
            # 兼容旧的 11 列投影，行号只作为重试标识，不能影响观察顺序。
            digest = sha256(json.dumps(tuple(row)).encode()).hexdigest()
            event_id = "legacy-" + digest
        receipt = (project, event_id, digest)
        if db.execute("INSERT OR IGNORE INTO heartbeat_imports VALUES(?,?,?)", receipt).rowcount:
            # 旧版已同步时钟超前的署名，以主库标记为准。仅无标记列的过渡投影按时间推断。
            observed_in_primary = not deferred if deferred is not None else stamp <= received
            _accept(db, (project, workspace, stamp, received, framework, unity, reporter, os, session, package,
                         failures, snapshot, checked, int(observed_in_primary), profile), event_id, now)
        elif not db.execute("SELECT 1 FROM heartbeat_imports WHERE project=? AND report_id=? AND digest=?",
                            receipt).fetchone():
            raise ValueError("同一心跳编号对应不同的上报内容。")
        receipts.append(receipt)
    for row in db.execute("SELECT payload FROM heartbeat_future WHERE observed_at<=? ORDER BY observed_at,id", (now,)):
        _apply(db, json.loads(row[0]), now)
    db.execute("DELETE FROM heartbeat_future WHERE observed_at<=?", (now,))
    db.execute("DELETE FROM heartbeat_segments WHERE start<?", ((now - DAY + 1) // SEGMENT * SEGMENT,))
    db.execute("DELETE FROM heartbeat_failures WHERE observed_at<=?", (now - DAY,))
    cutoff = window_start(now, RECENT_DAYS)
    db.execute("DELETE FROM heartbeat_activity WHERE day<?", (cutoff,))
    db.execute("DELETE FROM heartbeat_changes WHERE observed_at<?", (cutoff,))
    db.execute("DELETE FROM heartbeat_seen WHERE day<?", (cutoff,))
    db.execute(PATROL)
    return receipts


def pending_receipts(db, limit=500):
    """跨库提交中断后，按批核对主库已签收而监控库尚未释放的回执。"""
    return list(map(tuple, db.execute("""SELECT project,report_id,digest FROM heartbeat_imports
                                         ORDER BY project,report_id LIMIT ?""", (limit,))))


def acknowledge(db, receipts):
    """主库已提交去重回执后方可释放监控库待确认项，重复确认无副作用。"""
    db.executemany("DELETE FROM heartbeat_imports WHERE project=? AND report_id=? AND digest=?", receipts)


def quality(db, project, now, settings, calendar):
    """自然时间窗口内计算故障分布和正常率，覆盖率只计算其中的有效工作时段。"""
    window = settings.get("heartbeat_window_seconds", DAY)
    interval = settings["heartbeat_interval_seconds"]
    first = now - window + 1
    working = calendar.seconds(first, now + 1)
    expected = (working + interval - 1) // interval
    total = clean = 0
    slots = set()
    for start, counts in db.execute("""SELECT start,counts FROM heartbeat_segments
                                      WHERE project=? AND start BETWEEN ? AND ?""",
                                    (project, first // SEGMENT * SEGMENT, now)):
        for offset, (samples, healthy) in json.loads(counts).items():
            stamp = start + int(offset)
            if first <= stamp <= now:
                total += samples
                clean += healthy
                if calendar.active(stamp):
                    slots.add(calendar.seconds(stamp + 1, now + 1) // interval)
    reasons = [dict(code=code, target=target, count=count, last_observed_at=last)
               for code, target, count, last in db.execute("""
                  SELECT code,target,SUM(samples),MAX(last_observed_at) FROM heartbeat_failures
                  WHERE project=? AND observed_at BETWEEN ? AND ? GROUP BY code,target ORDER BY code,target""",
                                                            (project, first, now))]
    return {"window_seconds": window, "work_seconds": working, "heartbeat_count": total,
            "expected_slots": expected, "received_slots": len(slots),
            "heartbeat_delivery_rate": round(len(slots) / expected, 4) if expected else None,
            "clean_heartbeat_rate": round(clean / total, 4) if total else None,
            "failure_reasons": reasons}
