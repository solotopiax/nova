"""内部远程接口。目录就是授权白名单，管理操作复用维护台的业务校验。"""

from contextlib import closing, nullcontext
import json
import re
from urllib.parse import parse_qs

from protocol import InvalidInput, KEY, VERSION, enum, int_range, key, obj
from report_time import beijing_time


READ = {
    "catalog": "当前凭据可用的接口和记录查询参数",
    "projects": "可见项目编号、名称和团队，维护凭据可用 screened=1 查看待恢复的项目编号和名称",
    "projects/{project}": "项目详情",
    "projects/{project}/activity": "工作区活动和告警",
    "projects/{project}/snapshots": "快照，按 page 和 page_size 分页",
    "projects/{project}/studio-history": "已合并的制作体系历史计数，按 page 和 page_size 分页",
    "projects/{project}/records": "按发生时间倒序查询留存记录，必填 kind",
    "projects/{project}/records.jsonl": "导出同一页记录，下一页见 X-Next-Cursor",
    "projects/{project}/diagnostics.md": "排查附件，含留存归档和历史汇总",
    "projects/{project}/diagnosis/internal": "完整诊断和成员明细，可按 framework 选择版本",
    "projects/{project}/diagnosis/internal.md": "下载完整诊断，可按 framework 选择版本",
    "projects/{project}/diagnosis/internal.json": "下载完整诊断，可按 framework 选择版本",
    "projects/{project}/workflow": "协作记录，支持 workspace、trace、framework 或 gap。improvements=1 查询改进分析",
    "projects/{project}/package-versions": "包版本，可按 snapshot 查看",
    "identity": "团队、成员、工作区归属和跨组情况",
    "issues": "问题，支持 project、status、q、sort、page 和 page_size",
    "issues/{issue}": "问题详情、受影响项目、发生和处理记录",
    "issues/{issue}/projects": "受影响项目及报错工作区的版本、复验和跟进情况",
    "alerts": "当前巡检告警",
    "alerts-summary": "项目巡检摘要",
    "alerts/{alert}/timeline": "单条告警处置记录",
    "alert-center": "告警中心与历史",
    "workbench": "工作台",
    "overview": "总览",
    "period-report": "周期报告，支持 days",
    "work-calendar": "工作日历，支持 year",
    "studio": "制作体系，支持 days、team，重复传 project 或 framework 可多选项目或 Nova 版本，__unknown__ 表示版本待核实",
    "usage": "使用统计",
    "usage-analysis": "使用分析",
    "usage-occurrences": "调用明细",
    "usage-timeline": "使用记录，支持 days、page 和 page_size",
    "usage-timeline-options": "使用记录可用筛选值",
}
WRITE = {
    "POST": {
        "projects": "登记项目，提交 id、name、team，返回一次性项目上报凭据",
        "projects/{project}/issues": "在已有工作区登记问题，提交 id、workspace、observed_at、data（含 evidence，来源由服务填写）",
        "projects/{project}/team": "修改团队，提交 team、previous_team",
        "projects/{project}/screening": "屏蔽或恢复，提交 screened、previous_screened",
        "identity/member": "成员归属，提交 id、team、role、previous_team、previous_role",
        "identity/workspace": "认领工作区，提交 project_id、workspace、reporter、previous_reporter",
        "issues/{issue}": "处理问题，提交 revision、status、assignee、note，可附 fixed_version 和 confirmed_receipt",
        "issues/batch": "批量更新，提交 action=update、issues（id 和 revision）、changes",
        "alert-action": "告警处置，提交 id、action，可附 assignee、days 和 note",
    },
    "DELETE": {
        "projects/{project}": "屏蔽项目并保留全部上报，可通过 screening 恢复",
        "issues/{issue}": "关闭问题并保留发生记录，必填查询参数 revision",
    },
}
KINDS = ("snapshot", "issue", "usage", "implementation", "workflow", "task", "hook_activity",
         "heartbeat", "studio_usage", "usage_rollup")
FILTERS = ("kind", "workspace", "framework", "git_name", "since", "until", "limit", "cursor")
PARAMS = {"{project}": KEY.pattern.removesuffix(r"\Z"), "{issue}": r"[0-9]{1,15}", "{alert}": r"[^/]+"}


def route(method, path):
    """只匹配目录中的完整路径，新增的维护台能力不会自动开放。"""
    paths = READ if method == "GET" else WRITE.get(method, {})
    for template in paths:
        pattern = "/".join(PARAMS.get(part, re.escape(part)) for part in template.split("/"))
        if re.fullmatch(pattern, path):
            return template
    return None


def catalog(access):
    return {"access": access, "base": "/api/ops/", "routes": {"GET": READ, **(WRITE if access == "manage" else {})},
            "records": {"kinds": KINDS, "parameters": FILTERS, "limit": "1-100，默认 50",
                        "time": "Unix 秒，含 since、不含 until。心跳仅保留工作区最新值，使用汇总按最后调用时间。",
                        "git_name": "仅快照，可选 present 或 missing"}}


def projects(database, *, screened=False):
    with database.connect() as db:
        if screened:
            return {"projects": [dict(row) for row in db.execute(
                "SELECT id,name FROM projects WHERE screened=1 ORDER BY name,id")]}
        return {"projects": [dict(row) for row in db.execute(
            "SELECT id,name,team,created_at,last_seen FROM projects WHERE screened=0 ORDER BY name,id")]}


# 表名和字段全部由服务定义。独立存放的心跳、制作观测和调用汇总不拼回通用上报正文。
REPORT_VERSION = """COALESCE(NULLIF(NULLIF(json_extract(payload,'$.editor_framework'),''),'unknown'),
                             json_extract(payload,'$.framework'))"""
SOURCES = {
    "heartbeat": ("heartbeats", "project", "observed_at", """id,workspace,framework,unity,reporter,os,
        session,package_name,failure_reasons,environment_snapshot_id,environment_checked_at"""),
    "studio_usage": ("studio_events", "project_id", "observed_at",
                     "id,workspace,framework,category,asset_id,stage,outcome,trace"),
    "usage_rollup": ("usage_rollups", "project_id", "last_used", """id,workspace,framework,day,module,operation,
        source,entry,outcome,unity,platform,channel,mode,snapshot_id,step,reports,development_calls,play_calls,
        unmeasured_sessions,last_report_id,last_fact"""),
}


def record_page(database, monitor, project, query):
    values = obj(parse_qs(query, keep_blank_values=True), ("kind",), FILTERS)
    if any(len(v) != 1 for v in values.values()):
        raise InvalidInput("同一筛选项只能填写一次。")
    args = {k: v[0] for k, v in values.items()}
    kind = enum(args["kind"], KINDS)
    limit = int_range(int(key(args.get("limit", "50"), re.compile(r"[0-9]{1,3}"))), 1, 100)
    table, pid, stamp, fields = SOURCES.get(kind, ("current_reports", "project_id", "observed_at",
                                                   "id,workspace,issue_id,payload"))
    where = [f"{pid}=?"]
    params = [project]
    if kind not in SOURCES:
        where.append("kind=?")
        params.append(kind)
    if "workspace" in args:
        where.append("workspace GLOB ?")
        params.append(key(args["workspace"], re.compile("[a-f0-9]{8,32}")) + "*")
    if "framework" in args:
        where.append(("framework" if kind in SOURCES else REPORT_VERSION) + "=?")
        params.append(key(args["framework"], VERSION))
    if "git_name" in args:
        if kind != "snapshot":
            raise InvalidInput("只有快照支持 Git 署名筛选。")
        where.append("(COALESCE(json_extract(payload,'$.git_user_name'),'')!='')=?")
        params.append(enum(args["git_name"], ("present", "missing")) == "present")
    for name, op in (("since", ">="), ("until", "<")):
        if name in args:
            where.append(f"{stamp}{op}?")
            params.append(int(key(args[name], re.compile("[0-9]{1,12}"))))
    if "since" in args and "until" in args and int(args["since"]) >= int(args["until"]):
        raise InvalidInput("起始时间必须早于结束时间。")
    if "cursor" in args:
        cursor = key(args["cursor"], re.compile(r"[0-9]{1,12}\.[0-9]{1,19}"))
        at, seq = map(int, cursor.split("."))
        where.append(f"({stamp},rowid)<(?,?)")
        params.extend((at, int_range(seq, 1, 2**63 - 1)))
    with database.connect() as db:
        db.execute("BEGIN")
        if not db.execute("SELECT 1 FROM projects WHERE id=? AND screened=0", (project,)).fetchone():
            return None
        with (closing(monitor.connect()) if kind == "heartbeat" else nullcontext(db)) as source:
            rows = source.execute(f"""SELECT rowid AS seq,{stamp} AS observed_at,{fields} FROM {table}
                                      WHERE {' AND '.join(where)} ORDER BY {stamp} DESC,rowid DESC LIMIT ?""",
                                  [*params, limit + 1]).fetchall()
    records = []
    for row in rows[:limit]:
        item = dict(row)
        item.pop("seq")
        item.update(project_id=project, kind=kind, observed_beijing=beijing_time(item["observed_at"]))
        if "payload" in item:
            item["data"] = json.loads(item.pop("payload"))
        for field in ("failure_reasons", "last_fact"):
            if item.get(field):
                item[field] = json.loads(item[field])
        records.append(item)
    cursor = f"{rows[limit-1]['observed_at']}.{rows[limit-1]['seq']}" if len(rows) > limit else None
    return {"records": records, "next_cursor": cursor}


def studio_history(database, project, page):
    """归档后只剩分组计数，不能当作带有发生时间的单次事件。"""
    number, size = page
    with database.connect() as db:
        db.execute("BEGIN")
        if not db.execute("SELECT 1 FROM projects WHERE id=? AND screened=0", (project,)).fetchone():
            return None
        rows = db.execute("""SELECT project_id,workspace,framework,category,asset_id,stage,outcome,reports
                             FROM studio_history WHERE project_id=?
                             ORDER BY workspace,framework,category,asset_id,stage,outcome LIMIT ? OFFSET ?""",
                          (project, size + 1, (number - 1) * size)).fetchall()
    return {"records": [dict(row) for row in rows[:size]], "next_page": number + 1 if len(rows) > size else None}
