"""将新收到的使用结果累计到 UTC 日汇总，按原上报编号确认重试。"""

from collections import Counter
from hashlib import sha256
import json

from protocol import GENERATED_ACTIONS, INSPECTOR_OPERATIONS


DAY = 86_400
RECENT_DAYS = 30
RECEIPT_DAYS = 365


def window_start(through, days):
    """返回包含给定时刻的连续 UTC 日期范围起点。"""
    return through // DAY * DAY - (days - 1) * DAY


def receipt_id(value):
    """线上 UUID 压为 16 字节。兼容直接调用数据库的旧标识，使用独立的 33 字节编码。"""
    if len(value) == 32 and all(c in "0123456789abcdef" for c in value):
        return bytes.fromhex(value)
    return b"\xff" + sha256(value.encode("utf-8")).digest()


# 升级前的 SQL 和新的写入端共享入口名称及开发调用口径。
TOOL_MODULES = {"config-export": "config", "config-load": "config", "pipify-batch": "pipify",
                "plugpals-query": "upm", "bundle-build": "bundle"}
SPECIAL_ACTIONS = ("nova.project.config.export-runtime", "nova.project.pipify.run-batch",
                   "nova.project.bundle.build-asset", "nova.project.bundle.build-raw-file")
DIMENSIONS = ("project_id", "workspace", "day", "module", "operation", "source", "entry", "outcome",
              "framework", "unity", "platform", "channel", "mode", "snapshot_id", "step", "pending_at")
COLUMNS = ",".join(DIMENSIONS)
PARAMS = ",".join("?" for _ in DIMENSIONS)
METRICS = ("reports", "development_calls", "play_calls", "unmeasured_sessions")
LATEST = ("last_used", "last_received", "last_report_id", "last_fact")
MEMBER_LATEST = ("observed_at", "received_at", "report_id", "fact")
FACT_FIELDS = ("stage", "step", "outcome", "framework", "unity", "platform", "channel", "mode",
               "failure_reason", "http_status", "provider_code")

SCHEMA = f"""
CREATE TABLE IF NOT EXISTS usage_rollups (
    id INTEGER PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    workspace TEXT NOT NULL, day INTEGER NOT NULL, module TEXT NOT NULL, operation TEXT NOT NULL,
    source TEXT NOT NULL, entry TEXT NOT NULL, outcome TEXT NOT NULL, framework TEXT NOT NULL, unity TEXT NOT NULL,
    platform TEXT NOT NULL, channel TEXT NOT NULL, mode TEXT NOT NULL, snapshot_id TEXT NOT NULL, step TEXT NOT NULL,
    reports INTEGER NOT NULL DEFAULT 0, development_calls INTEGER NOT NULL DEFAULT 0, play_calls INTEGER,
    unmeasured_sessions INTEGER NOT NULL DEFAULT 0, last_used INTEGER NOT NULL DEFAULT 0,
    pending_at INTEGER NOT NULL DEFAULT 0, last_received INTEGER NOT NULL DEFAULT 0, last_report_id TEXT NOT NULL DEFAULT '', last_fact TEXT NOT NULL DEFAULT '',
    fixed_used INTEGER NOT NULL DEFAULT 0, fixed_received INTEGER NOT NULL DEFAULT 0,
    fixed_id TEXT NOT NULL DEFAULT '', fixed_fact TEXT NOT NULL DEFAULT '', UNIQUE({COLUMNS})
);
CREATE INDEX IF NOT EXISTS compact_usage_days ON usage_rollups(day,project_id);
CREATE INDEX IF NOT EXISTS compact_usage_latest ON usage_rollups(project_id,last_used DESC);
CREATE INDEX IF NOT EXISTS compact_usage_pending ON usage_rollups(pending_at) WHERE pending_at>0;
CREATE TABLE IF NOT EXISTS usage_rollup_receipts (
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE, report_id BLOB NOT NULL, digest BLOB NOT NULL,
    received_at INTEGER NOT NULL, observed_at INTEGER NOT NULL, PRIMARY KEY(project_id,report_id)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS compact_usage_receipt_expiry ON usage_rollup_receipts(observed_at);
-- 同一次 Action 两端的结果需要归并。专项子调用仅在有父操作编号时留存重新归因所需的字段。
CREATE TABLE IF NOT EXISTS usage_rollup_members (
    id INTEGER PRIMARY KEY, bucket INTEGER NOT NULL REFERENCES usage_rollups(id) ON DELETE CASCADE,
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE, workspace TEXT NOT NULL,
    module TEXT NOT NULL, operation TEXT NOT NULL, operation_id TEXT NOT NULL, linked INTEGER NOT NULL,
    parent_id TEXT NOT NULL, observed_at INTEGER NOT NULL, received_at INTEGER NOT NULL,
    report_id TEXT NOT NULL, fact TEXT NOT NULL, development_call INTEGER NOT NULL,
    native_source TEXT NOT NULL, parent_source TEXT NOT NULL DEFAULT 'legacy',
    codex_seen INTEGER NOT NULL, origin_editor INTEGER NOT NULL,
    driver_rank INTEGER NOT NULL, version_min TEXT NOT NULL, version_max TEXT NOT NULL, expires_at INTEGER NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS compact_action_identity ON usage_rollup_members
    (project_id,workspace,operation_id,module,operation,linked) WHERE parent_id='';
CREATE INDEX IF NOT EXISTS compact_children ON usage_rollup_members(project_id,workspace,parent_id) WHERE parent_id!='';
CREATE INDEX IF NOT EXISTS compact_member_latest ON usage_rollup_members(bucket,observed_at DESC,received_at DESC,report_id DESC);
CREATE INDEX IF NOT EXISTS compact_member_expiry ON usage_rollup_members(expires_at);
CREATE VIEW IF NOT EXISTS usage_rollup_actions AS
    SELECT m.project_id,m.workspace,m.module,m.operation,m.operation_id,m.linked,m.report_id,m.observed_at,
           b.framework,b.outcome,b.source,m.parent_source,m.version_min,m.version_max
      FROM usage_rollup_members m JOIN usage_rollups b ON b.id=m.bucket WHERE m.parent_id='';
"""


def _bucket(db, dimensions):
    db.execute(f"INSERT INTO usage_rollups({COLUMNS}) VALUES({PARAMS}) ON CONFLICT DO NOTHING", dimensions)
    return db.execute(f"SELECT id FROM usage_rollups WHERE ({COLUMNS})=({PARAMS})", dimensions).fetchone()[0]


def _latest(db, bucket, record, *, fixed):
    used, received, report, fact = record
    params = (used, received, report, fact, bucket, used, received, report)
    db.execute("""UPDATE usage_rollups SET last_used=?,last_received=?,last_report_id=?,last_fact=?
                  WHERE id=? AND (last_used,last_received,last_report_id)<=(?,?,?)""", params)
    if fixed:
        db.execute("""UPDATE usage_rollups SET fixed_used=?,fixed_received=?,fixed_id=?,fixed_fact=?
                      WHERE id=? AND (fixed_used,fixed_received,fixed_id)<=(?,?,?)""", params)


def _sum(db, bucket, reports, development, play, sessions):
    db.execute("""UPDATE usage_rollups SET reports=reports+?,development_calls=development_calls+?,
                  play_calls=CASE WHEN ? IS NULL THEN play_calls ELSE COALESCE(play_calls,0)+? END,
                  unmeasured_sessions=unmeasured_sessions+? WHERE id=?""",
               (reports, development, play, play, sessions, bucket))


def _repair(db, bucket):
    """移走代表样本后，从同组的普通调用及尚可重新归因的操作中选出真实最近一次。"""
    row = db.execute("""SELECT observed_at,received_at,report_id,fact FROM (
        SELECT fixed_used AS observed_at,fixed_received AS received_at,fixed_id AS report_id,fixed_fact AS fact
          FROM usage_rollups WHERE id=? AND fixed_used>0
        UNION ALL SELECT observed_at,received_at,report_id,fact FROM usage_rollup_members WHERE bucket=?
    ) ORDER BY observed_at DESC,received_at DESC,report_id DESC LIMIT 1""", (bucket, bucket)).fetchone()
    if row is None:
        db.execute("DELETE FROM usage_rollups WHERE id=?", (bucket,))
    else:
        db.execute("UPDATE usage_rollups SET last_used=?,last_received=?,last_report_id=?,last_fact=? WHERE id=?",
                   (*row, bucket))


def _snapshot(db, project, workspace, at):
    row = db.execute("""SELECT id FROM reports WHERE project_id=? AND workspace=? AND kind='snapshot'
                        AND observed_at<=? ORDER BY observed_at DESC,received_at DESC,rowid DESC LIMIT 1""",
                     (project, workspace, at)).fetchone()
    return row[0] if row else ""


def _group(dimensions):
    d = dict(zip(DIMENSIONS, dimensions))
    if not d["day"] or (d["entry"] == "play" and d["outcome"] == "success"):
        return None
    module = {"persist": "persistence", "vibrate": "vibration"}.get(d["module"], d["module"])
    return (d["project_id"], module, d["operation"], d["source"], d["entry"], d["outcome"])


def _mark(db, groups):
    for group, present in groups.items():
        if group is None:
            continue
        project = group[0]
        fields = json.dumps(group, separators=(",", ":"), ensure_ascii=False)
        if not present:
            # 这里只移走了一个工作区/日期桶；同一跨工作区分组仍可能有其他调用。
            remaining = db.execute("""SELECT 1 FROM usage_rollups WHERE project_id=? AND day>0
                AND CASE module WHEN 'persist' THEN 'persistence' WHEN 'vibrate' THEN 'vibration' ELSE module END=?
                AND operation=? AND source=? AND entry=? AND outcome=? LIMIT 1""", group).fetchone()
            if remaining:
                continue
        db.execute("DELETE FROM activity_receipts WHERE project_id=? AND kind='usage-group' AND project_fields=?",
                   (project, fields))
        if present:
            db.execute("INSERT INTO activity_receipts(project_id,kind,project_fields) VALUES (?,'usage-group',?)",
                       (project, fields))


def _usage_identity(event):
    d = event["data"]
    module, op, result = d["module"], d["operation"], d["outcome"]
    known_inspector = (d.get("source") == "editor" and d.get("entry", "inspector") == "inspector" and
                       op in INSPECTOR_OPERATIONS and op.startswith(f"editor.{module}.export-"))
    legacy_action = (d.get("source", "editor") == "editor" and "entry" not in d and result != "executed"
                     and op.startswith(f"nova.project.{module}.") and len(op) > len(f"nova.project.{module}."))
    entry = d.get("entry", "")
    if not entry and known_inspector:
        entry = "inspector"
    elif not entry and legacy_action:
        entry = "action"
    source = d.get("driver")
    if source is None:
        source = "editor" if known_inspector else "legacy"
        if d.get("source") == "codex":
            source = "codex"
    if source not in ("editor", "codex"):
        source = "legacy"
    op_id = d.get("action_operation", "")
    if (not op_id and d.get("source") == "editor" and d.get("entry") == "action" and "driver" not in d
            and op.startswith(f"nova.project.{module}.") and len(op) > len(f"nova.project.{module}.")):
        op_id = event["id"]
    development = int(bool(entry) and (entry == "skill" or op not in SPECIAL_ACTIONS))
    return module, op, source, entry, op_id, development


def _parent_source(db, project, workspace, parent, fallback):
    # 老客户端的原始 Action 和归档中的来源继续用于跨版本父子关联。
    from database import action_key_sql
    rows = db.execute(f"""
        SELECT module,operation,NULLIF(parent_source,'legacy') AS driver FROM usage_rollup_actions
         WHERE project_id=:p AND workspace=:w AND linked=1 AND operation_id=:parent
        UNION ALL SELECT module,operation,NULLIF(source,'legacy') FROM archived_action_drivers
         WHERE project_id=:p AND workspace=:w AND operation_id=:parent
        UNION ALL SELECT json_extract(payload,'$.module'),json_extract(payload,'$.operation'),
              CASE WHEN json_extract(payload,'$.source')='codex' OR json_extract(payload,'$.driver')='codex'
                   THEN 'codex' WHEN json_extract(payload,'$.driver')='editor' THEN 'editor' END
          FROM reports WHERE project_id=:p AND workspace=:w AND kind='usage' AND {action_key_sql()}=:parent
    """, {"p": project, "w": workspace, "parent": parent}).fetchall()
    proven = [r[2] for r in rows if r[2]]
    return min(proven) if len({(r[0], r[1]) for r in rows}) == 1 and proven else fallback


def _action_priority(data, observed_at, received_at):
    editor = int(data.get("source") == "editor")
    if data.get("driver") in ("editor", "codex"):
        rank = 2
    else:
        rank = int("driver" in data)
    return -editor, -rank, observed_at, received_at


def _explicit_driver(data):
    if data.get("source") == "codex":
        return "codex"
    driver = data.get("driver")
    return driver if driver in ("codex", "editor") else "legacy"


def _legacy_action(db, project, event, operation_id, stamp):
    """仅在新观察能补充升级前原始执行的可信结果、发起方或版本冲突时沿用旧路径。"""
    from database import action_key_sql
    data = event["data"]
    scope = {"project": project, "workspace": event["workspace"], "id": operation_id,
             "module": data["module"], "operation": data["operation"]}
    archived = db.execute("""
        SELECT 1 FROM archived_action_drivers WHERE project_id=:project AND workspace=:workspace
          AND operation_id=:id AND module=:module AND operation=:operation
        UNION ALL SELECT 1 FROM archived_actions WHERE project_id=:project AND workspace=:workspace
          AND operation_id=:id LIMIT 1""", scope).fetchone()
    if archived:
        # 归档已贡献历史次数，只补足所属执行的发起方，不再写单次正文。
        db.execute("""UPDATE archived_action_drivers SET source=MIN(source,:driver)
            WHERE project_id=:project AND workspace=:workspace AND operation_id=:id
            AND module=:module AND operation=:operation""", scope | {"driver": _explicit_driver(data)})
        refresh_legacy_action(db, project, event)
        return "receipt"

    rows = db.execute(f"""SELECT payload,observed_at,received_at FROM reports
        WHERE kind='usage' AND project_id=:project AND workspace=:workspace AND {action_key_sql()}=:id
          AND json_extract(payload,'$.module')=:module AND json_extract(payload,'$.operation')=:operation""", scope)
    sides = [(json.loads(payload), observed, received) for payload, observed, received in rows]
    if not sides:
        return "new"
    if _action_priority(data, event["observed_at"], stamp) < min(_action_priority(*side) for side in sides):
        return "raw"
    if _explicit_driver(data) < min(_explicit_driver(side) for side, _, _ in sides):
        return "raw"
    if data.get("source") == "codex" and not any(side.get("source") == "codex" for side, _, _ in sides):
        return "raw"
    versions = [side["framework"] for side, _, _ in sides]
    if not min(versions) <= data["framework"] <= max(versions):
        return "raw"
    return "receipt"


def applies(kind, data):
    return kind == "usage" or (kind == "implementation" and data["stage"] in (*TOOL_MODULES, "editor-module"))


def _day(at, stamp):
    return at // DAY * DAY if at >= window_start(stamp, RECENT_DAYS) else 0


def _dimensions(db, project, event, identity, at, stamp):
    day = _day(at, stamp)
    snapshot = _snapshot(db, project, event["workspace"], at) if day else ""
    d = event["data"]
    module, op, source, entry = identity
    return (project, event["workspace"], day, module, op, source, entry, d["outcome"],
            d["framework"], d.get("unity", ""), d.get("platform", ""), d.get("channel", ""), d.get("mode", ""),
            snapshot, d.get("step", ""), at if at > stamp else 0)


def _with_source(dimensions, source):
    return (*dimensions[:5], source, *dimensions[6:])


def _member_dimensions(db, member):
    return tuple(db.execute(f"SELECT {COLUMNS} FROM usage_rollups WHERE id=?", (member["bucket"],)).fetchone())


def _move_member(db, member, dimensions, latest, development, groups):
    before = member["bucket"]
    old_dims = _member_dimensions(db, member)
    after = _bucket(db, dimensions)
    _sum(db, before, -1, -member["development_call"], None, 0)
    db.execute("""UPDATE usage_rollup_members SET bucket=?,observed_at=?,received_at=?,report_id=?,fact=?,development_call=?
                  WHERE id=?""", (after, *latest, development, member["id"]))
    _sum(db, after, 1, development, None, 0)
    _repair(db, before)
    _latest(db, after, latest, fixed=False)
    if old_dims != dimensions:
        groups[_group(old_dims)] = db.execute("SELECT 1 FROM usage_rollups WHERE id=?", (before,)).fetchone() is not None
    groups[_group(dimensions)] = True


def _update_children(db, project, workspace, parent, groups):
    rows = db.execute("""SELECT * FROM usage_rollup_members WHERE project_id=? AND workspace=? AND parent_id=?""",
                      (project, workspace, parent)).fetchall()
    parent_source = _parent_source(db, project, workspace, parent, None) if rows else None
    for row in rows:
        dims = _member_dimensions(db, row)
        source = parent_source or row["native_source"]
        if dims[5] != source:
            latest = tuple(row[key] for key in MEMBER_LATEST)
            _move_member(db, row, _with_source(dims, source), latest, row["development_call"], groups)


def refresh_legacy_action(db, project, event):
    """原始或已归档的旧 Action 收到新的一端后，刷新已经按组保存的专项子调用。"""
    if event["kind"] != "usage":
        return
    op_id = _usage_identity(event)[4]
    if op_id:
        groups = {}
        _update_children(db, project, event["workspace"], op_id, groups)
        _mark(db, groups)


def _action(db, dimensions, latest, event, op_id, linked, development, groups):
    d = event["data"]
    project, ws, _, module, op, src = dimensions[:6]
    at, received, report, fact = latest
    row = db.execute("""SELECT * FROM usage_rollup_members WHERE project_id=? AND workspace=? AND operation_id=?
                        AND module=? AND operation=? AND linked=? AND parent_id=''""",
                     (project, ws, op_id, module, op, linked)).fetchone()
    codex = int(d.get("source") == "codex" and linked)
    priority = _action_priority(d, at, received)
    editor, rank = -priority[0], -priority[1]
    parent_source = _explicit_driver(d)
    version = d["framework"]
    # 缺少操作编号的部分完成只能参与近期项目复核；同一上报的重试仍由独立摘要确认。
    expires = at + RECEIPT_DAYS * DAY if linked else (at // DAY + RECENT_DAYS) * DAY
    if row is None:
        bucket = _bucket(db, dimensions)
        db.execute("""INSERT INTO usage_rollup_members
            (bucket,project_id,workspace,module,operation,operation_id,linked,parent_id,observed_at,received_at,report_id,
             fact,development_call,native_source,parent_source,codex_seen,origin_editor,driver_rank,version_min,version_max,expires_at)
            VALUES(?,?,?,?,?,?,?,'',?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                   (bucket, project, ws, module, op, op_id, linked, at, received, report, fact, development, src, parent_source, codex, editor, rank,
                    version, version, expires))
        _sum(db, bucket, 1, development, None, 0)
        _latest(db, bucket, latest, fixed=False)
        groups[_group(dimensions)] = True
    else:
        # Editor 的最终结果优先；同等可信的记录沿用先发生、先送达的一份。
        previous_priority = (-row["origin_editor"], -row["driver_rank"], row["observed_at"], row["received_at"])
        better = priority < previous_priority
        codex = max(codex, row["codex_seen"])
        old_dims = _member_dimensions(db, row)
        if not better:
            dimensions = old_dims
            latest = tuple(row[key] for key in MEMBER_LATEST)
            development, src = row["development_call"], row["native_source"]
            editor, rank = row["origin_editor"], row["driver_rank"]
        dimensions = _with_source(dimensions, "codex" if codex else src)
        if better or dimensions != old_dims:
            _move_member(db, row, dimensions, latest, development, groups)
        db.execute("""UPDATE usage_rollup_members SET codex_seen=?,origin_editor=?,native_source=?,driver_rank=?,parent_source=MIN(parent_source,?),
                      version_min=MIN(version_min,?),version_max=MAX(version_max,?),expires_at=MAX(expires_at,?)
                      WHERE id=?""", (codex, editor, src, rank, parent_source, version, version, expires, row["id"]))
    if linked:
        _update_children(db, project, ws, op_id, groups)


def record_usage(db, project_id, event, data_digest, stamp):
    """在调用方的写事务中保存汇总。返回 False 时沿用原始事实写入路径。"""
    kind, d, at = event["kind"], event["data"], event["observed_at"]
    if not applies(kind, d):
        return False
    # 过期重发直接确认。认证及现存的同号正文冲突已在 Database.ingest 核对。
    if at < stamp - RECEIPT_DAYS * DAY:
        return True
    legacy = "new"
    if kind == "usage":
        module, op, source, entry, op_id, development = _usage_identity(event)
        legacy = _legacy_action(db, project_id, event, op_id, stamp) if op_id else "new"
        if legacy == "raw":
            return False
    else:
        op = d["stage"]
        module = d["step"] if op == "editor-module" else TOOL_MODULES[op]
        development = int(op not in ("editor-module", "config-load"))
        entry = "editor-tool" if development else "play"
        source = d.get("driver") or ("editor" if op in ("editor-module", "config-load", "plugpals-query") else "legacy")
        if source == "unknown":
            source = "legacy"
        op_id = ""
    ws, report = event["workspace"], event["id"]
    db.execute("INSERT INTO usage_rollup_receipts VALUES(?,?,?,?,?)",
               (project_id, receipt_id(report), bytes.fromhex(data_digest), stamp, at))
    if legacy == "receipt":
        return True
    parent = d.get("parent_action_operation", "")
    native_source = source
    if parent:
        source = _parent_source(db, project_id, ws, parent, source)
    identity = module, op, source, entry
    fact = ""
    if kind == "implementation":
        fields = {k: d[k] for k in FACT_FIELDS if k in d}
        fact = json.dumps(fields, ensure_ascii=False, separators=(",", ":"))
    groups = {}
    needs_verification = entry == "action" and d["outcome"] == "partial" and op in GENERATED_ACTIONS
    if op_id or needs_verification:
        dims = _dimensions(db, project_id, event, identity, at, stamp)
        _action(db, dims, (at, stamp, report, fact), event, op_id or report, bool(op_id), development, groups)
    elif parent:
        dims = _dimensions(db, project_id, event, identity, at, stamp)
        bucket = _bucket(db, dims)
        db.execute("""INSERT INTO usage_rollup_members
            (bucket,project_id,workspace,module,operation,operation_id,linked,parent_id,observed_at,received_at,report_id,
             fact,development_call,native_source,codex_seen,origin_editor,driver_rank,version_min,version_max,expires_at)
            VALUES(?,?,?,?,?,'',0,?,?,?,?,?,?,?,0,0,0,'','',?)""",
                   (bucket, project_id, ws, module, op, parent, at, stamp, report, fact, development, native_source, at + RECEIPT_DAYS * DAY))
        _sum(db, bucket, 1, development, None, 0)
        _latest(db, bucket, (at, stamp, report, fact), fixed=False)
        groups[_group(dims)] = True
    else:
        # 跨日的 Play 批次按各调用发生的 UTC 日期计数。整批报告数只在批末计一次。
        times = d.get("call_times") or [at]
        # 快照可能在同一批调用之间发生变化，先按不同发生秒临时查找，对到达本次请求之后不保留这些秒。
        buckets = {}
        for occurrence, n in Counter(times).items():
            dims = _dimensions(db, project_id, event, identity, occurrence, stamp)
            count, last = buckets.get(dims, (0, 0))
            buckets[dims] = count + n, max(last, occurrence)
        for dims, (calls, last) in buckets.items():
            terminal = int(last == at)
            known_play = None
            old_sessions = 0
            if entry == "play" and d["outcome"] == "success":
                if op == "config-load":
                    known_play = 1
                elif "calls" in d:
                    known_play = calls if "call_times" in d else d["calls"]
                else:
                    old_sessions = 1
            bucket = _bucket(db, dims)
            _sum(db, bucket, terminal, development * terminal, known_play, old_sessions)
            _latest(db, bucket, (last, stamp, report, fact), fixed=True)
            groups[_group(dims)] = True
    _mark(db, groups)
    return True


def _merged_dimensions(row, cutoff):
    dims = dict(row)
    dims["pending_at"] = 0
    if dims["day"] < cutoff:
        dims.update(day=0, snapshot_id="")
    return tuple(dims[key] for key in DIMENSIONS)


def maintain_rollups(db, stamp, limit=256):
    """在一个短写事务中合并过期日桶并清理配对身份。返回 True 表示本批有工作。"""
    cutoff = window_start(stamp, RECENT_DAYS)
    # 同一热门日桶也能分批迁移，避免一次 UPDATE 锁住全部配对记录。
    # 允许客户端时钟领先一天。未来的秒临时分桶，避免最新值藏掉同组已经发生的调用。
    mergeable = "((b.day>0 AND b.day<:cutoff) OR (b.pending_at>0 AND b.pending_at<=:stamp))"
    scope = {"cutoff": cutoff, "stamp": stamp, "limit": limit}
    moving = db.execute(f"""SELECT m.* FROM usage_rollups b JOIN usage_rollup_members m ON m.bucket=b.id
                           WHERE {mergeable} LIMIT :limit""", scope).fetchall()
    for member in moving:
        original = db.execute("SELECT * FROM usage_rollups WHERE id=?", (member["bucket"],)).fetchone()
        latest = tuple(member[k] for k in MEMBER_LATEST)
        _move_member(db, member, _merged_dimensions(original, cutoff), latest, member["development_call"], {})
    if len(moving) == limit:
        return True
    expired = db.execute(f"""SELECT b.* FROM usage_rollups b WHERE {mergeable}
                            AND NOT EXISTS (SELECT 1 FROM usage_rollup_members m WHERE m.bucket=b.id)
                            LIMIT :limit""", scope).fetchall()
    for row in expired:
        bucket = _bucket(db, _merged_dimensions(row, cutoff))
        _sum(db, bucket, *(row[k] for k in METRICS))
        _latest(db, bucket, tuple(row[k] for k in LATEST), fixed=True)
        db.execute("DELETE FROM usage_rollups WHERE id=?", (row["id"],))
    stale = db.execute("SELECT * FROM usage_rollup_members WHERE expires_at<? LIMIT ?", (stamp, limit)).fetchall()
    for member in stale:
        latest = tuple(member[k] for k in MEMBER_LATEST)
        _latest(db, member["bucket"], latest, fixed=True)
        db.execute("DELETE FROM usage_rollup_members WHERE id=?", (member["id"],))
    deleted = db.execute("""DELETE FROM usage_rollup_receipts WHERE (project_id,report_id) IN
                            (SELECT project_id,report_id FROM usage_rollup_receipts WHERE observed_at<? LIMIT ?)""",
                         (stamp - RECEIPT_DAYS * DAY, limit)).rowcount
    return bool(moving or expired or stale or deleted)
