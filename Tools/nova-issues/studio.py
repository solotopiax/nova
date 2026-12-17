"""制作体系观测的入库、限期保留、既有事实投影和分受众查询。"""

from contextlib import closing
import json
import time

import compact_usage
import studio_catalog
import studio_metrics
from protocol import InvalidInput, STUDIO_EVENTS


# 不进通用原始报告、协作明细和诊断附件。长周期只留项目汇总及原有的上报去重凭据。
SCHEMA = """
CREATE TABLE IF NOT EXISTS studio_events (
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    workspace TEXT NOT NULL, id TEXT NOT NULL, observed_at INTEGER NOT NULL,
    framework TEXT NOT NULL, category TEXT NOT NULL, asset_id TEXT NOT NULL,
    stage TEXT NOT NULL, outcome TEXT NOT NULL, trace TEXT NOT NULL,
    PRIMARY KEY(project_id,id)
);
CREATE INDEX IF NOT EXISTS studio_time ON studio_events(observed_at);
CREATE INDEX IF NOT EXISTS studio_project_time ON studio_events(project_id,observed_at);
CREATE TABLE IF NOT EXISTS studio_history (
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    workspace TEXT NOT NULL, framework TEXT NOT NULL, category TEXT NOT NULL, asset_id TEXT NOT NULL,
    stage TEXT NOT NULL, outcome TEXT NOT NULL, reports INTEGER NOT NULL,
    PRIMARY KEY(project_id,workspace,framework,category,asset_id,stage,outcome)
) WITHOUT ROWID;
"""


def capabilities():
    """沿用服务探测入口，返回版本键，不把整份目录塞入旧客户端的响应缓冲。"""
    return {"version": STUDIO_EVENTS["version"], "catalogs": list(studio_catalog.SUPPORTED_VERSIONS)}


def record(db, project, event, digest, stamp):
    """调用者已在同一写事务核实工作区、信封和幂等键。别名在此归一，回执保留原始请求摘要。"""
    observed = event["observed_at"]
    if observed < stamp - compact_usage.RECEIPT_DAYS * compact_usage.DAY:
        return False
    data = event["data"]
    category, asset = data["category"], data["asset_id"]
    if category != "check":
        asset = studio_catalog.resolve(data["framework"], category, asset)
    db.execute("INSERT INTO usage_rollup_receipts VALUES(?,?,?,?,?)",
               (project, compact_usage.receipt_id(event["id"]), bytes.fromhex(digest), stamp, observed))
    db.execute("INSERT INTO studio_events VALUES(?,?,?,?,?,?,?,?,?,?)", (
        project, event["workspace"], event["id"], observed, data["framework"], category,
        asset, data["stage"], data["outcome"], data["trace"]))
    return True


def compact(db, stamp, limit):
    """按 UTC 日期将过期明细并入历史。工作区随名册重分类，任务关联和逐次时间不做长期归档。"""
    cutoff = compact_usage.window_start(stamp, compact_usage.RECENT_DAYS)
    rows = db.execute("""SELECT rowid,* FROM studio_events WHERE observed_at<?
                         ORDER BY observed_at LIMIT ?""", (cutoff, limit)).fetchall()
    if not rows:
        return False
    db.executemany("""INSERT INTO studio_history VALUES(?,?,?,?,?,?,?,1)
                      ON CONFLICT DO UPDATE SET reports=reports+1""",
                   ((r["project_id"], r["workspace"], r["framework"], r["category"], r["asset_id"],
                     r["stage"], r["outcome"]) for r in rows))
    db.executemany("DELETE FROM studio_events WHERE rowid=?", ((r["rowid"],) for r in rows))
    return True


def _facts(db, beats, project, since, until):
    """按工作区读取最少字段。旧版保留的原始记录和新版日汇总分别投影，不按日计数伪造事件。"""
    params = {"project": project, "since": since, "until": until}
    for row in beats.execute("""SELECT workspace,framework,MAX(observed_at) AS stamp,MAX(id) AS id,SUM(samples) AS n
            FROM heartbeat_activity WHERE project=:project AND observed_at BETWEEN :since AND :until
            GROUP BY workspace,framework""", params):
        yield row["workspace"], "heartbeat", "beat-" + str(row["id"]), row["stamp"], {"framework": row["framework"]}, row["n"]

    # 每份快照仍计入活跃与归属统计。只有同工作区、同版本最后一秒的快照参与来源和授权判定。
    # 保留该秒的全部并列证据。窗口前的最近一份仍只作基线，不激活项目。
    for row in db.execute("""WITH snapshots AS (
            SELECT rowid AS report_order,workspace,id,observed_at,json_extract(payload,'$.framework') AS framework,
                   RANK() OVER (PARTITION BY workspace,json_extract(payload,'$.framework')
                                ORDER BY observed_at DESC) AS position
            FROM reports INDEXED BY reports_snapshot_framework
            WHERE project_id=:project AND kind='snapshot' AND observed_at BETWEEN :since AND :until
        )
        SELECT s.workspace,s.id,s.observed_at,s.framework,r.payload FROM snapshots s
        LEFT JOIN reports r ON r.rowid=CASE WHEN s.position=1 THEN s.report_order END
        UNION ALL
        SELECT workspace,id,observed_at,NULL,payload FROM reports WHERE rowid IN (
            SELECT (SELECT rowid FROM reports WHERE project_id=:project AND workspace=w.workspace
                    AND kind='snapshot' AND observed_at<:since
                    ORDER BY observed_at DESC,received_at DESC,rowid DESC LIMIT 1)
            FROM workspace_facts w WHERE project_id=:project)""", params):
        if row["payload"]:
            data = json.loads(row["payload"])
            data = {k: data[k] for k in ("framework", "editor_framework", "packages", "codex_hook_review") if k in data}
        else:
            data = {"framework": row["framework"]}
        yield row["workspace"], "snapshot", row["id"], row["observed_at"], data, 1

    for row in db.execute("""SELECT workspace,kind,id,observed_at,payload FROM reports
            WHERE project_id=:project AND kind IN ('workflow','heartbeat','usage')
              AND observed_at BETWEEN :since AND :until""", params):
        data = json.loads(row["payload"])
        kind = row["kind"]
        if kind == "heartbeat":
            data = {"framework": data["framework"]}
        elif kind == "usage" and data.get("operation") == "editor.preload.sdk":
            continue
        yield row["workspace"], kind, row["id"], row["observed_at"], data, 1

    # 配对 Action 已按两端回执合并，单独取出用于复核。其余条目沿用入口日桶的有效次数。
    for row in db.execute("""SELECT b.workspace,b.operation,b.entry,b.framework,b.outcome,b.last_used,b.id,
                   b.reports-CASE WHEN b.entry='action' THEN
                     (SELECT COUNT(*) FROM usage_rollup_members m WHERE m.bucket=b.id AND m.parent_id='' AND m.linked=1)
                   ELSE 0 END AS n
            FROM usage_rollups b WHERE b.project_id=:project AND b.day>=:since AND b.last_used<=:until
              AND b.reports>0""", params):
        if row["n"] > 0:
            data = {key: row[key] for key in ("operation", "entry", "framework", "outcome")}
            yield row["workspace"], "usage", "daily-" + str(row["id"]), row["last_used"], data, row["n"]
    # driver 可为 Codex，但要核实终态是否真的来自 Editor，不能按发起方代替结果来源。
    for row in db.execute("""SELECT m.workspace,m.operation,m.operation_id,m.observed_at,m.report_id,
                                   m.origin_editor,m.version_min,m.version_max,b.framework,b.outcome
                            FROM usage_rollups b JOIN usage_rollup_members m ON m.bucket=b.id
                            WHERE b.day>=:since AND b.project_id=:project AND m.linked=1 AND m.parent_id=''
                              AND m.observed_at BETWEEN :since AND :until""", params):
        data = {"operation": row["operation"], "entry": "action", "framework": row["framework"],
                "source": "editor" if row["origin_editor"] else "codex",
                "outcome": row["outcome"], "action_operation": row["operation_id"]}
        if row["version_min"] != row["version_max"]:
            data["framework"] = ""
        yield row["workspace"], "usage", row["report_id"], row["observed_at"], data, 1

    for row in db.execute("""SELECT * FROM studio_events WHERE project_id=:project
                             AND observed_at BETWEEN :since AND :until""", params):
        data = {key: row[key] for key in ("framework", "category", "asset_id", "stage", "outcome", "trace")}
        yield row["workspace"], "studio_usage", row["id"], row["observed_at"], data, 1


def _events(db, beats, projects, since, until):
    """仅在服务端按当前身份关联，不向统计层传递姓名、账号或工作区路径。"""
    for project in projects:
        pid = project["id"]
        scopes = dict(db.execute("SELECT workspace,classification FROM workspace_identity WHERE project_id=?", (pid,)))
        for ws, kind, identifier, stamp, data, count in _facts(db, beats, pid, since, until):
            yield {"project_id": pid, "workspace": ws, "classification": scopes.get(ws, "unclaimed"),
                   "kind": kind, "id": identifier, "observed_at": stamp, "data": data, "count": count,
                   "baseline": stamp < since}


def report(monitor, days, *, project="", projects=(), team="", framework="", frameworks=(), external=False):
    """先取可见项目与团队筛选的交集，外部凭据始终只能查看指定的单个项目。"""
    if external and (not project or projects):
        return None
    selected = set(projects)
    if project:
        selected.add(project)
    if any(v != studio_metrics.UNKNOWN_FRAMEWORK and v not in studio_catalog.SUPPORTED_VERSIONS
           for v in (*frameworks, framework) if v):
        raise InvalidInput("请选择制作体系列表中的 Nova 版本。")
    until = int(time.time())
    since = compact_usage.window_start(until, days)
    with monitor.database.connect() as db, closing(monitor.connect()) as beats:
        db.execute("BEGIN")
        beats.execute("BEGIN")
        visible = list(map(dict, db.execute("""SELECT id,name,team FROM projects WHERE screened=0
            AND (:ids IS NULL OR id IN (SELECT value FROM json_each(:ids)))
            AND (:team='' OR team=:team OR (:team='__unclaimed__' AND team=''))
            ORDER BY name,id""", {"ids": json.dumps(sorted(selected)) if selected else None, "team": team})))
        if selected and not visible:
            return None
        result = studio_metrics.summarize(visible, _events(db, beats, visible, since, until), since, until,
                                          framework=framework, frameworks=frameworks)
    if not external:
        return result
    # 对外按白名单重建响应。即使维护台以后新增内部字段，也不会下发工作区、团队或跨组信息。
    tip = ("请结合任务交付记录核对实际使用情况。入口查阅次数不代表采用。"
           if result["observable"] else "当前缺少可比的制作结果。可在项目内核实版本与观测授权。")
    fields = ("category", "reads", "selected", "executed", "delivered")
    return {"project": project, "since": since, "until": until, "suggestion": tip,
            "categories": [{key: row[key] for key in fields} for row in result["categories"]]
            if result["active"] else []}
