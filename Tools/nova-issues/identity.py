"""项目与成员的团队归属；只维护身份事实，原始使用记录和计数保持不变。"""

from collections import defaultdict
import hashlib
import json
import time

from compact_usage import window_start
from protocol import InvalidInput, UUID, int_range, key, obj

ROLES = ("程序", "策划", "美术")

# 单独维护工作区事实，手动登记和自动登记共用，不向任何查询暴露工作区凭据。
TABLES = (
    """CREATE TABLE IF NOT EXISTS teams (
        id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE)""",
    """CREATE TABLE IF NOT EXISTS members (
        id INTEGER PRIMARY KEY, reporter TEXT NOT NULL UNIQUE, team_id INTEGER REFERENCES teams(id),
        role TEXT CHECK(role IN ('程序','策划','美术')), first_seen INTEGER, last_seen INTEGER,
        source TEXT NOT NULL DEFAULT 'unclaimed', basis_project TEXT, confidence REAL,
        updated_by TEXT, updated_at INTEGER, alias TEXT NOT NULL DEFAULT '')""",
    """CREATE TABLE IF NOT EXISTS workspace_facts (
        project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE, workspace TEXT NOT NULL,
        machine_name TEXT, project_path TEXT, os TEXT, os_at INTEGER, last_seen INTEGER, last_heartbeat INTEGER,
        events INTEGER NOT NULL DEFAULT 0, member_id INTEGER REFERENCES members(id),
        mixed INTEGER NOT NULL DEFAULT 0, manual_member_id INTEGER REFERENCES members(id),
        binding_paused INTEGER NOT NULL DEFAULT 0,
        updated_by TEXT, updated_at INTEGER, PRIMARY KEY(project_id,workspace))""",
    """CREATE TABLE IF NOT EXISTS workspace_members (
        project_id TEXT NOT NULL, workspace TEXT NOT NULL, member_id INTEGER NOT NULL REFERENCES members(id),
        source TEXT NOT NULL, samples INTEGER NOT NULL, last_seen INTEGER NOT NULL,
        PRIMARY KEY(project_id,workspace,member_id,source),
        FOREIGN KEY(project_id,workspace) REFERENCES workspace_facts(project_id,workspace) ON DELETE CASCADE)""",
    "CREATE INDEX IF NOT EXISTS identity_member ON workspace_members(member_id,project_id)",
    """CREATE TABLE IF NOT EXISTS identity_sync (
        id INTEGER PRIMARY KEY CHECK(id=1), heartbeat_id INTEGER NOT NULL DEFAULT 0)""",
    # 早期汇总已丢失工作区。迁移后另存带工作区的归档增量，避免过期后跨组记录重新入榜。
    """CREATE TABLE IF NOT EXISTS workspace_archive (
        project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE, workspace TEXT NOT NULL,
        module TEXT NOT NULL, operation TEXT NOT NULL, source TEXT NOT NULL, entry TEXT NOT NULL,
        reports INTEGER NOT NULL, unlinked INTEGER NOT NULL, development_calls INTEGER NOT NULL, play_calls INTEGER NOT NULL,
        last_used INTEGER NOT NULL, last_success INTEGER NOT NULL,
        PRIMARY KEY(project_id,workspace,module,operation,source,entry))""",
    """CREATE TABLE IF NOT EXISTS legacy_module_history (
        project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE, module TEXT NOT NULL,
        last_use INTEGER NOT NULL, last_success INTEGER NOT NULL, last_play INTEGER NOT NULL,
        PRIMARY KEY(project_id,module))""",
)

# 清空历史后仍可管理人工填写的别名。仅关联已屏蔽项目的成员继续隐藏。
VISIBLE_MEMBERS = """CREATE VIEW IF NOT EXISTS visible_members AS SELECT m.* FROM members m
    WHERE EXISTS (SELECT 1 FROM workspace_members s JOIN projects p ON p.id=s.project_id
                  WHERE s.member_id=m.id AND p.screened=0)
       OR EXISTS (SELECT 1 FROM workspace_identity w WHERE w.manual_member_id=m.id)
       OR ((m.source='manual' OR m.alias!='') AND NOT EXISTS (SELECT 1 FROM workspace_members s WHERE s.member_id=m.id)
           AND NOT EXISTS (SELECT 1 FROM workspace_facts w WHERE w.manual_member_id=m.id))"""

# 查询时只排除双方团队均已知且不同的记录。未迁移或尚未出现的工作区仍计入原统计。
VIEWS = (
    """CREATE VIEW IF NOT EXISTS workspace_identity AS
       SELECT w.*,p.name AS project,p.team AS project_team,p.team_id AS project_team_id,
              m.id AS resolved_id,m.reporter,m.team_id AS member_team_id,t.name AS member_team,
              CASE WHEN m.team_id IS NULL OR p.team_id IS NULL THEN 'unclaimed'
                   WHEN m.team_id!=p.team_id THEN 'cross-group' ELSE 'local' END AS classification
       FROM workspace_facts w JOIN projects p ON p.id=w.project_id AND p.screened=0
       LEFT JOIN members m ON w.binding_paused=0 AND m.id=COALESCE(w.manual_member_id,w.member_id)
       LEFT JOIN teams t ON t.id=m.team_id""",
    VISIBLE_MEMBERS,
    """CREATE VIEW IF NOT EXISTS cross_workspaces AS
       SELECT project_id,workspace FROM workspace_identity WHERE classification='cross-group'""",
    # 老归档单独登记了关联 Action；这里只从普通累计值扣除能证明确属跨组的新增归档。
    """CREATE VIEW IF NOT EXISTS project_history AS
       WITH excluded AS (
           SELECT project_id,module,operation,source,entry,SUM(unlinked) AS n
           FROM workspace_archive JOIN cross_workspaces USING(project_id,workspace)
           GROUP BY project_id,module,operation,source,entry)
       SELECT project_id,module,operation,source,entry,h.count-COALESCE(e.n,0) AS count,h.play_calls
       FROM archived_usage_history h LEFT JOIN excluded e USING(project_id,module,operation,source,entry)
       WHERE h.count>COALESCE(e.n,0)""",
    """CREATE VIEW IF NOT EXISTS project_module_history AS
       SELECT * FROM legacy_module_history UNION ALL
       SELECT project_id,CASE WHEN operation IN ('nova.project.bundle.build-asset','nova.project.bundle.build-raw-file')
                             THEN 'asset' ELSE module END, last_used,last_success,
              CASE WHEN entry='play' THEN last_used ELSE 0 END FROM project_archive WHERE last_used>0""",
)


def invalidate(db):
    """人员归属可能改变既往统计，同时使带接收截止编号的分页缓存失效。"""
    db.execute("""UPDATE dashboard_clock SET revision=revision+1,usage=usage+1,
                  projects=projects+1,history_edits=history_edits+1 WHERE id=1""")


def team_id(db, name):
    """旧项目文本保留原值，团队名只清理首尾空白。"""
    name = name.strip()
    if not name:
        return None
    db.execute("INSERT OR IGNORE INTO teams(name) VALUES(?)", (name,))
    return db.execute("SELECT id FROM teams WHERE name=?", (name,)).fetchone()[0]


def create_team(db, name, conflict):
    """单独建组，不修改任何项目或成员的归属。并发重名由唯一约束裁定。"""
    created = db.execute("INSERT INTO teams(name) VALUES(?) ON CONFLICT(name) DO NOTHING", (name,))
    if not created.rowcount:
        raise conflict("团队名称已存在，请使用已有团队或换一个名称。")
    return {"id": created.lastrowid, "name": name}


def infer(db, member=None):
    """按可见项目的署名样本数选唯一首位。并列、首位未分组或人工清空时不猜测。"""
    rows = db.execute("""
        WITH counts AS (
            SELECT w.member_id,w.project_id,p.team_id,SUM(w.samples) AS samples
            FROM workspace_members w JOIN projects p ON p.id=w.project_id AND p.screened=0
            WHERE (:member IS NULL OR w.member_id=:member) GROUP BY w.member_id,w.project_id
        ), ranked AS (
            SELECT *,SUM(samples) OVER (PARTITION BY member_id) AS total,
                   ROW_NUMBER() OVER by_count AS n, LEAD(samples) OVER by_count AS second
            FROM counts WINDOW by_count AS (PARTITION BY member_id ORDER BY samples DESC,project_id)
        )
        SELECT m.id,m.team_id AS previous,r.team_id,r.project_id,1.0*r.samples/r.total AS confidence
        FROM members m LEFT JOIN ranked r ON r.member_id=m.id AND r.n=1 AND r.samples>COALESCE(r.second,0)
        WHERE m.source!='manual' AND (:member IS NULL OR m.id=:member)""", {"member": member}).fetchall()
    for row in rows:
        source = "inferred" if row["team_id"] is not None else "unclaimed"
        db.execute("UPDATE members SET team_id=?,source=?,basis_project=?,confidence=? WHERE id=?",
                   (row["team_id"], source, row["project_id"], row["confidence"], row["id"]))
    if any(row["team_id"] != row["previous"] for row in rows):
        invalidate(db)


def observe_setting(db, project, workspace, stamp, field, value):
    """分平台采信现场值。空字段名专指产品名，其他字段名是快照中使用的构建平台。"""
    prior = db.execute("""SELECT value,observed_at FROM workspace_settings
                          WHERE project_id=? AND workspace=? AND field=?""", (project, workspace, field)).fetchone()
    if prior and stamp <= prior["observed_at"]:
        return False
    current = db.execute("""SELECT value,previous_value,observed_at FROM project_settings
                            WHERE project_id=? AND field=?""", (project, field)).fetchone()
    # 同秒竞争或迟到的设置不能覆盖现值，也不能耗掉一次变更。若下一轮仍是新值，再按新时间确认。
    if current and stamp <= current["observed_at"] and value != current["value"]:
        return False
    db.execute("""INSERT INTO workspace_settings VALUES(?,?,?,?,?)
                  ON CONFLICT(project_id,workspace,field) DO UPDATE SET
                  value=excluded.value,observed_at=excluded.observed_at""", (project, workspace, field, value, stamp))
    if current:
        if value == current["value"]:
            db.execute("UPDATE project_settings SET observed_at=? WHERE project_id=? AND field=? AND observed_at<?",
                       (stamp, project, field, stamp))
            return False
        # 旧副本持续发来的未变值不能把新设置改回去。回到上一个值需要看见当前副本实际改过设置。
        if (prior and prior["value"] == value) or (not prior and value == current["previous_value"]):
            return False
    previous = current["value"] if current else None
    if not field:
        if not current:
            previous = db.execute("SELECT name FROM projects WHERE id=?", (project,)).fetchone()[0]
        db.execute("UPDATE projects SET name=? WHERE id=? AND name!=?", (value, project, value))
    db.execute("""INSERT INTO project_settings VALUES(?,?,?,?,?)
                  ON CONFLICT(project_id,field) DO UPDATE SET value=excluded.value,
                  previous_value=excluded.previous_value,observed_at=excluded.observed_at""",
               (project, field, value, previous, stamp))
    return True


def observe_profile(db, project, workspace, stamp, data):
    """保留设备冲突，不把一个工作区历史重复分摊。只有自动登记的工作区能更新工程显示信息。"""
    device = data.get("device_id")
    changed = False
    if device:
        # 缺行表示从未采到，空值表示同一工作区已出现不同标识，此后不按单台设备展示。
        changed = db.execute("""INSERT INTO workspace_devices VALUES(?,?,?)
            ON CONFLICT(project_id,workspace) DO UPDATE SET device_id=NULL
            WHERE device_id!=excluded.device_id""", (project, workspace, device)).rowcount > 0
    name = data.get("project_name")
    identifiers = data.get("application_identifiers") or {}
    if (name or identifiers) and db.execute("""SELECT 1 FROM automatic_workspaces
            WHERE workspace=? AND project_id=?""", (workspace, project)).fetchone():
        if name:
            observe_setting(db, project, workspace, stamp, "", name.strip())
        for platform, identifier in identifiers.items():
            changed |= observe_setting(db, project, workspace, stamp, platform, identifier)
    # 名称变化已有项目触发器。设备和包名没有普通报告，只有可见变化才通知已打开的维护台。
    if changed:
        db.execute("UPDATE dashboard_clock SET revision=revision+1,projects=projects+1 WHERE id=1")


def observe(db, project, workspace, stamp, *, kind="", data=None, samples=1, refresh=True):
    """同一写事务累计工作区事实。非署名事件不参与成员推导，多个不同署名自动降级待确认。"""
    data = data or {}
    reporter = None
    source = "git"
    os_name = None
    if kind == "snapshot":
        reporter = data.get("git_user_name")
        if (reporter or "").strip().casefold() in ("", "unknown") and data.get("gitlab_username"):
            reporter, source = "gitlab:" + data["gitlab_username"], "gitlab"
        os_name = data.get("operating_system")
    elif kind == "heartbeat":
        reporter, source = data.get("reporter"), "heartbeat"
        os_name = data.get("os")
    if os_name == "unknown":
        os_name = None
    db.execute("""INSERT INTO workspace_facts(project_id,workspace,last_seen,last_heartbeat,os,os_at,events)
        VALUES(?,?,?,?,?,?,?) ON CONFLICT(project_id,workspace) DO UPDATE SET
        last_seen=MAX(COALESCE(last_seen,0),excluded.last_seen),events=events+excluded.events,
        last_heartbeat=CASE WHEN excluded.last_heartbeat>COALESCE(last_heartbeat,0)
                            THEN excluded.last_heartbeat ELSE last_heartbeat END,
        os=CASE WHEN excluded.os_at>=COALESCE(os_at,0) THEN excluded.os ELSE os END,
        os_at=CASE WHEN excluded.os_at>=COALESCE(os_at,0) THEN excluded.os_at ELSE os_at END""",
               (project, workspace, stamp, stamp if kind == "heartbeat" else None, os_name,
                stamp if os_name else None, samples))
    # 项目与工作区共用发生时间。先到的新记录不能被补传的旧事件覆盖。
    db.execute("""UPDATE projects SET last_seen=? WHERE id=? AND (last_seen IS NULL OR last_seen<?)""",
               (stamp, project, stamp))
    if kind == "heartbeat":
        observe_profile(db, project, workspace, stamp, data)
    reporter = (reporter or "").strip()
    if not reporter or reporter.casefold() == "unknown":
        return
    db.execute("""INSERT INTO members(reporter,first_seen,last_seen) VALUES(?,?,?)
        ON CONFLICT(reporter) DO UPDATE SET first_seen=MIN(COALESCE(first_seen,excluded.first_seen),excluded.first_seen),
        last_seen=MAX(COALESCE(last_seen,0),excluded.last_seen)""", (reporter, stamp, stamp))
    member = db.execute("SELECT id FROM members WHERE reporter=?", (reporter,)).fetchone()[0]
    db.execute("""INSERT INTO workspace_members VALUES(?,?,?,?,?,?)
        ON CONFLICT(project_id,workspace,member_id,source) DO UPDATE SET
        samples=samples+excluded.samples,last_seen=MAX(last_seen,excluded.last_seen)""",
               (project, workspace, member, source, samples, stamp))
    changed = db.execute("""UPDATE workspace_facts SET
        mixed=(member_id IS NOT NULL), member_id=CASE WHEN member_id IS NULL THEN ? END
        WHERE project_id=? AND workspace=? AND mixed=0 AND member_id IS NOT ?""",
                         (member, project, workspace, member))
    if refresh:
        if changed.rowcount:
            invalidate(db)
        infer(db, member)


def migrate(db, development_call):
    """按版本 18 的真实表增量补齐团队、工作区与历史署名；游标行同时充当完成标记。"""
    for statement in TABLES:
        db.execute(statement)
    if "team_id" not in {row[1] for row in db.execute("PRAGMA table_info(projects)")}:
        db.execute("ALTER TABLE projects ADD COLUMN team_id INTEGER REFERENCES teams(id)")
    if "binding_paused" not in {row[1] for row in db.execute("PRAGMA table_info(workspace_facts)")}:
        db.execute("ALTER TABLE workspace_facts ADD COLUMN binding_paused INTEGER NOT NULL DEFAULT 0")
        db.execute("DROP VIEW IF EXISTS workspace_identity")
    for statement in VIEWS:
        db.execute(statement)
    for name, source in (("project_rollups", "usage_rollups"), ("project_usage", "maintainer_usage"),
                         ("project_events", "current_reports"), ("project_archive", "workspace_archive"),
                         ("project_actions", "archived_action_drivers"), ("project_entries", "usage_entries"),
                         ("project_current_usage", "current_usage"), ("project_rollup_actions", "usage_rollup_actions")):
        db.execute(f"""CREATE VIEW IF NOT EXISTS {name} AS SELECT u.* FROM {source} u
            WHERE NOT EXISTS (SELECT 1 FROM cross_workspaces x
                              WHERE x.project_id=u.project_id AND x.workspace=u.workspace)""")
    for project, team in db.execute("SELECT id,team FROM projects WHERE team_id IS NULL AND team!=''").fetchall():
        db.execute("UPDATE projects SET team_id=? WHERE id=?", (team_id(db, team), project))
    if db.execute("SELECT 1 FROM identity_sync").fetchone():
        return
    db.execute("INSERT INTO legacy_module_history SELECT * FROM archived_module_history")
    db.execute("""INSERT OR IGNORE INTO workspace_facts(project_id,workspace)
                  SELECT project_id,workspace FROM automatic_workspaces
                  UNION SELECT project_id,workspace FROM archived_actions
                  UNION SELECT project_id,workspace FROM archived_action_drivers""")
    # 老 Action 仍有工作区、去重编号和操作名，缺少时间，不能编造最近使用时间。
    db.execute(f"""INSERT INTO workspace_archive
        SELECT project_id,workspace,module,operation,source,entry,COUNT(*),0,SUM({development_call}),0,0,0
        FROM (SELECT *, 'action' AS entry FROM archived_action_drivers)
        GROUP BY project_id,workspace,module,operation,source,entry""")
    for row in db.execute("""SELECT project_id,workspace,MAX(observed_at),COUNT(*) FROM reports
                             WHERE kind NOT IN ('snapshot','heartbeat') GROUP BY project_id,workspace
                             UNION ALL SELECT project_id,workspace,MAX(last_used),SUM(reports)
                             FROM usage_rollups GROUP BY project_id,workspace"""):
        observe(db, row[0], row[1], row[2], samples=row[3], refresh=False)
    for row in db.execute("""SELECT project_id,workspace,observed_at,kind,payload FROM reports
                             WHERE kind IN ('snapshot','heartbeat') ORDER BY observed_at,rowid"""):
        observe(db, row[0], row[1], row[2], kind=row[3], data=json.loads(row[4]), refresh=False)
    infer(db)
    db.execute("INSERT INTO identity_sync(id) VALUES(1)")


def sync_heartbeats(database, monitor):
    """按原心跳序号分批同步。主库进度和归属同事务提交后再清理待同步项。"""
    while True:
        with database.connect() as db:
            start = db.execute("SELECT heartbeat_id FROM identity_sync WHERE id=1").fetchone()[0]
            rows = monitor.execute("""SELECT id,project,workspace,observed_at,reporter,os,profile
                                      FROM heartbeat_identity WHERE id>? ORDER BY id LIMIT 500""", (start,)).fetchall()
            if rows:
                db.execute("BEGIN IMMEDIATE")
                if db.execute("SELECT heartbeat_id FROM identity_sync WHERE id=1").fetchone()[0] != start:
                    continue
                for row in rows:
                    if db.execute("SELECT 1 FROM projects WHERE id=?", (row["project"],)).fetchone():
                        data = json.loads(row["profile"]) if row["profile"] else {}
                        data.update(reporter=row["reporter"], os=row["os"])
                        observe(db, row["project"], row["workspace"], row["observed_at"],
                                kind="heartbeat", data=data, refresh=len(rows) == 1)
                if len(rows) > 1:
                    infer(db)
                    invalidate(db)
                db.execute("UPDATE identity_sync SET heartbeat_id=? WHERE id=1", (rows[-1]["id"],))
        # 两个库不同时持有写锁。即使上次提交后中断，也只清理主库已确认的序号。
        through = rows[-1]["id"] if rows else start
        if rows or monitor.execute("SELECT 1 FROM heartbeat_identity WHERE id<=? LIMIT 1", (through,)).fetchone():
            with monitor:
                monitor.execute("DELETE FROM heartbeat_identity WHERE id<=?", (through,))
        if len(rows) < 500:
            return


def migrate_aliases(db):
    """主库版本 21 只补别名和可见性规则，保留旧署名、工作区绑定及推导结果。"""
    if "alias" not in {row[1] for row in db.execute("PRAGMA table_info(members)")}:
        db.execute("ALTER TABLE members ADD COLUMN alias TEXT NOT NULL DEFAULT ''")
    db.execute("DROP VIEW IF EXISTS visible_members")
    db.execute(VISIBLE_MEMBERS)


def assign_member(db, member, team, role, previous_team, previous_role, actor, conflict, *,
                  previous_reporter=None, alias=None, previous_alias=None):
    """核对原署名和编辑前的值。只改别名时保留自动推导，旧客户端不覆盖别名。"""
    row = db.execute("""SELECT COALESCE(t.name,''),COALESCE(m.role,''),m.reporter,m.alias,m.source FROM visible_members m
                        LEFT JOIN teams t ON t.id=m.team_id WHERE m.id=?""", (member,)).fetchone()
    if row is None:
        return None
    if previous_reporter is not None and row[2] != previous_reporter:
        raise conflict("该成员已被删除，请刷新后重新核对。")
    if row[:2] not in ((previous_team, previous_role), (team, role)):
        raise conflict("成员归属已变化，请刷新后重试。")
    if alias is not None:
        if row["alias"] not in (previous_alias, alias):
            raise conflict("成员别名已变化，请刷新后重新核对。")
        db.execute("UPDATE members SET alias=? WHERE id=?", (alias, member))
        if (team, role) == (previous_team, previous_role):
            db.execute("UPDATE dashboard_clock SET revision=revision+1,projects=projects+1 WHERE id=1")
            return {"id": member, "team": team, "role": role, "source": row["source"], "alias": alias}
    db.execute("""UPDATE members SET team_id=?,role=?,source='manual',confidence=NULL,basis_project=NULL,
                  updated_by=?,updated_at=? WHERE id=?""",
               (team_id(db, team), role or None, actor, int(time.time()), member))
    invalidate(db)
    return {"id": member, "team": team, "role": role, "source": "manual",
            "alias": row["alias"] if alias is None else alias}


def assign_workspace(db, project, workspace, reporter, previous, actor, conflict, *, previous_paused=False):
    """无署名或混用时允许人工绑定到已登记成员，清空恢复自动判断。"""
    row = db.execute("""SELECT COALESCE(m.reporter,''),w.binding_paused FROM workspace_identity w
                        LEFT JOIN members m ON m.id=w.manual_member_id
                        WHERE w.project_id=? AND w.workspace=?""", (project, workspace)).fetchone()
    if row is None:
        return None
    if row[0] not in (previous, reporter) or bool(row[1]) != previous_paused:
        raise conflict("工作区归属已变化，请刷新后重试。")
    member = db.execute("SELECT id FROM members WHERE reporter=?", (reporter,)).fetchone()
    if reporter and not member:
        if reporter.casefold() == "unknown" or len(reporter) > 100:
            raise InvalidInput("请填写可识别的上报人。")
        member = (db.execute("INSERT INTO members(reporter) VALUES(?)", (reporter,)).lastrowid,)
    db.execute("""UPDATE workspace_facts SET manual_member_id=?,binding_paused=0,updated_by=?,updated_at=?
                  WHERE project_id=? AND workspace=?""",
               (member[0] if member else None, actor, int(time.time()), project, workspace))
    invalidate(db)
    return {"project_id": project, "workspace": workspace, "manual_reporter": reporter}


def directory(db):
    """读取可见项目名册、工作区和待认领队列；不返回任何凭据或原始上报正文。"""
    projects = list(map(dict, db.execute("""SELECT id,name,team,team_id,created_at FROM projects
                                            WHERE screened=0 ORDER BY name,id""")))
    members = list(map(dict, db.execute("""
        SELECT m.id,m.reporter,m.team_id,COALESCE(t.name,'') AS team,m.role,m.first_seen,m.last_seen,
               m.source,m.basis_project,m.confidence,m.updated_by,m.updated_at
        FROM visible_members m LEFT JOIN teams t ON t.id=m.team_id
        ORDER BY m.reporter""")))
    teams = [dict(row, projects=[], members=[]) for row in db.execute("SELECT * FROM teams ORDER BY name")]
    by_id = {team["id"]: team for team in teams}
    for key, rows in (("projects", projects), ("members", members)):
        for row in rows:
            if row["team_id"] is not None:
                by_id[row["team_id"]][key].append(row["id"])
    evidence = defaultdict(list)
    for row in db.execute("""SELECT s.project_id,s.workspace,m.reporter,s.source,s.samples,s.last_seen
            FROM workspace_members s JOIN members m ON m.id=s.member_id JOIN projects p ON p.id=s.project_id
            WHERE p.screened=0 ORDER BY m.reporter,s.source"""):
        evidence[row[0], row[1]].append(dict(zip(("reporter", "source", "samples", "last_seen"), row[2:])))
    workspaces = []
    for row in db.execute("""SELECT w.*,m.reporter AS manual_reporter FROM workspace_identity w
                             LEFT JOIN members m ON m.id=w.manual_member_id ORDER BY w.last_seen DESC,w.workspace"""):
        reason = []
        if row["binding_paused"]:
            reason.append("已解除跨组关联")
        elif not row["reporter"]:
            reason.append("多个署名" if row["mixed"] else "缺少署名")
        elif row["member_team_id"] is None:
            reason.append("成员未分组")
        if row["project_team_id"] is None:
            reason.append("项目未分组")
        state = "registered" if row["last_seen"] is None else "observed"
        workspaces.append(dict(row, state=state, reasons=reason, evidence=evidence[row["project_id"], row["workspace"]]))
    return {"teams": teams, "members": members, "projects": projects, "workspaces": workspaces,
            "unclaimed": {"projects": [p for p in projects if p["team_id"] is None],
                          "members": [m for m in members if m["team_id"] is None],
                          "workspaces": [w for w in workspaces if w["classification"] == "unclaimed"]}}


def cross_group(db):
    """全部可定位工作区的去重使用记录，开发与 Play 分列；心跳等非使用事件不充当调用。"""
    rows = db.execute("""
        WITH activity AS (
            SELECT project_id,workspace,1 AS reports,development_call AS development,play_calls AS plays,
                   observed_at AS last_used FROM maintainer_usage
            UNION ALL SELECT project_id,workspace,reports,development_calls,play_calls,last_used FROM usage_rollups
            UNION ALL SELECT project_id,workspace,reports,development_calls,play_calls,last_used FROM workspace_archive
        ), totals AS (
            SELECT project_id,workspace,SUM(reports) AS reports,SUM(development) AS development,
                   SUM(plays) AS plays,MAX(last_used) AS last_used FROM activity GROUP BY project_id,workspace
        )
        SELECT w.project_id,w.project,w.project_team,w.resolved_id AS member_id,w.reporter,w.member_team,
               SUM(w.events) AS events,MAX(w.last_seen) AS last_seen,NULLIF(MAX(a.last_used),0) AS last_used,
               COALESCE(SUM(a.reports),0) AS count,COALESCE(SUM(a.development),0) AS development_calls,
               COALESCE(SUM(a.plays),0) AS play_calls,json_group_array(w.workspace) AS workspaces
        FROM workspace_identity w LEFT JOIN totals a ON a.project_id=w.project_id AND a.workspace=w.workspace
        WHERE w.classification='cross-group' AND (w.events>0 OR a.reports>0)
        GROUP BY w.project_id,w.resolved_id ORDER BY last_seen DESC,w.project_id,w.reporter""")
    return [dict(row, workspaces=json.loads(row["workspaces"])) for row in rows]


def revision(*values):
    """只比较本次确认的对象和关联范围，其他工作区的心跳不打断操作。"""
    return hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()


def _cross_revision(row, workspaces):
    return revision(row["project_id"], row["project_team"], row["member_id"], row["reporter"],
                    row["member_team"], sorted(workspaces))


def management(db, *, include_cross=True):
    """为维护台生成删除校验值。名册行与待认领列表引用同一批对象。"""
    result = directory(db)
    for p in result["projects"]:
        p["delete_revision"] = revision(p["id"], p["name"], p["team"], p["created_at"])
    affected = defaultdict(list)
    for w in result["workspaces"]:
        names = {s["reporter"] for s in w["evidence"]}
        names.add(w["manual_reporter"])
        for reporter in names:
            if reporter:
                affected[reporter].append((w["project_id"], w["workspace"], w["manual_reporter"]))
        w["delete_revision"] = revision(w)
    # 别名只给维护台展示，不改只读报告、上报署名和跨组判定。
    aliases = dict(db.execute("SELECT id,alias FROM members WHERE alias!=''"))
    for m in result["members"]:
        m["alias"] = aliases.get(m["id"], "")
        links = sorted(affected[m["reporter"]])
        m["workspace_count"] = len(links)
        m["delete_revision"] = revision(m["id"], m["reporter"], m["alias"], m["team_id"], m["role"], m["source"], links)
    for team in result["teams"]:
        team["delete_revision"] = revision(team)
    if include_cross:
        result["cross_group"] = cross_group(db)
        for row in result["cross_group"]:
            row["delete_revision"] = _cross_revision(row, row["workspaces"])
    return result


def _remove_member(db, member, actor, conflict):
    # 只重算有该署名的工作区。一个人有多个采样来源时仍算一个人。
    links = db.execute("""SELECT w.project_id,w.workspace,p.screened FROM workspace_facts w
        JOIN projects p ON p.id=w.project_id
        WHERE w.member_id=:id OR w.manual_member_id=:id OR EXISTS (
            SELECT 1 FROM workspace_members s WHERE s.project_id=w.project_id
            AND s.workspace=w.workspace AND s.member_id=:id)""", {"id": member}).fetchall()
    if any(row["screened"] for row in links):
        raise conflict("该成员仍关联已屏蔽项目，请先解除屏蔽并核对归属。")
    db.execute("DELETE FROM workspace_members WHERE member_id=?", (member,))
    for project, workspace, _ in links:
        count, single = db.execute("""SELECT COUNT(DISTINCT member_id),MIN(member_id)
            FROM workspace_members WHERE project_id=? AND workspace=?""", (project, workspace)).fetchone()
        db.execute("""UPDATE workspace_facts SET member_id=?,mixed=?,
            manual_member_id=NULLIF(manual_member_id,?),updated_by=?,updated_at=?
            WHERE project_id=? AND workspace=?""",
                   (single if count == 1 else None, count > 1, member, actor, int(time.time()), project, workspace))
    db.execute("DELETE FROM members WHERE id=?", (member,))


def _remove_cross(db, data, actor, conflict):
    """仅解除这一行对应的工作区。保留署名样本，等待人工重新绑定或恢复自动判断。"""
    obj(data, ("project_id", "member_id", "revision"))
    project = key(data["project_id"])
    member = int_range(data["member_id"], 1, 2**63 - 1)
    # 与 cross_group 的有活动条件一致。只对没有事件的旧登记查归档，不在写锁下汇总全库用量。
    rows = db.execute("""SELECT w.workspace,w.project_id,w.project_team,w.resolved_id AS member_id,
                         w.reporter,w.member_team FROM workspace_identity w
        WHERE w.project_id=? AND w.resolved_id=? AND w.classification='cross-group'
          AND (w.events>0 OR EXISTS (SELECT 1 FROM workspace_archive a
                WHERE a.project_id=w.project_id AND a.workspace=w.workspace AND a.reports>0)
            OR EXISTS (SELECT 1 FROM usage_rollups u WHERE u.project_id=w.project_id AND u.workspace=w.workspace)
            OR EXISTS (SELECT 1 FROM maintainer_usage u WHERE u.project_id=w.project_id AND u.workspace=w.workspace))""",
                      (project, member)).fetchall()
    if not rows:
        return None
    workspaces = [row["workspace"] for row in rows]
    if _cross_revision(rows[0], workspaces) != data["revision"]:
        raise conflict("跨组成员或工作区已变化，请刷新后重新核对。")
    db.executemany("""UPDATE workspace_facts SET manual_member_id=NULL,binding_paused=1,updated_by=?,updated_at=?
                      WHERE project_id=? AND workspace=?""",
                   [(actor, int(time.time()), project, w) for w in workspaces])
    invalidate(db)
    return {"deleted": True, "workspaces": len(rows)}


def remove(db, kind, data, actor, conflict):
    """调用方持有写事务。名册删除不改上报、历史汇总或客户端登记凭据。"""
    if kind == "cross-group":
        return _remove_cross(db, data, actor, conflict)
    if kind == "workspace":
        obj(data, ("project_id", "workspace", "revision"))
        project, workspace = key(data["project_id"]), key(data["workspace"], UUID)
        target = next((w for w in management(db, include_cross=False)["workspaces"]
                       if w["project_id"] == project and w["workspace"] == workspace), None)
    else:
        obj(data, ("id", "revision"))
        item = int_range(data["id"], 1, 2**63 - 1)
        target = next((r for r in management(db, include_cross=False)[kind + "s"] if r["id"] == item), None)
    if target is None:
        return None
    if target["delete_revision"] != data["revision"]:
        raise conflict("名册或关联范围已变化，请刷新后重新核对。")
    if kind == "team":
        if db.execute("""SELECT 1 FROM projects WHERE team_id=? AND screened=1
            UNION ALL SELECT 1 FROM members WHERE team_id=? AND id NOT IN (SELECT id FROM visible_members)
            LIMIT 1""", (item, item)).fetchone():
            raise conflict("该团队仍关联已屏蔽项目或不可见成员，请先核对归属。")
        db.execute("UPDATE projects SET team='',team_id=NULL WHERE team_id=?", (item,))
        db.execute("""UPDATE members SET team_id=NULL,updated_by=?,updated_at=? WHERE team_id=?""",
                   (actor, int(time.time()), item))
        db.execute("DELETE FROM teams WHERE id=?", (item,))
    elif kind == "member":
        _remove_member(db, item, actor, conflict)
    else:
        db.execute("DELETE FROM workspace_facts WHERE project_id=? AND workspace=?", (project, workspace))
    infer(db)
    invalidate(db)
    return {"deleted": True}


def project_activity(db, project, now):
    """单项目近 30 天按工作区汇总。保留跨组明细供单列展示，不并入项目排行。"""
    return [dict(r) for r in db.execute("""
        WITH activity AS (
            SELECT workspace,development_call AS development,play_calls AS plays,observed_at AS used
            FROM maintainer_usage WHERE project_id=:project AND observed_at BETWEEN :since AND :now
            UNION ALL
            SELECT workspace,development_calls,play_calls,last_used FROM usage_rollups
            WHERE project_id=:project AND day>=:day AND last_used BETWEEN :since AND :now
        ), totals AS (
            SELECT workspace,SUM(development) AS development,SUM(plays) AS plays,MAX(used) AS last_used
            FROM activity GROUP BY workspace
        )
        SELECT w.workspace,w.reporter,m.alias,w.resolved_id AS member_id,w.member_team,w.classification,w.last_seen,
               w.os,substr(d.device_id,1,32) AS device_id,
               (d.workspace IS NOT NULL AND d.device_id IS NULL) AS device_conflict,
               COALESCE(t.development,0) AS development_calls,COALESCE(t.plays,0) AS play_calls,t.last_used
        FROM workspace_identity w LEFT JOIN totals t USING(workspace) LEFT JOIN members m ON m.id=w.resolved_id
        LEFT JOIN workspace_devices d ON d.project_id=w.project_id AND d.workspace=w.workspace
        WHERE w.project_id=:project AND (w.last_seen>=:since OR t.workspace IS NOT NULL)
        ORDER BY t.last_used DESC,w.last_seen DESC,w.workspace""",
        {"project": project, "now": now, "since": now - 30 * 86400, "day": window_start(now, 30)})]
