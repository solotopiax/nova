"""编译诊断的只读视图。发生记录、人工处理状态和阅读回执仍按原问题编号维护。"""

from collections import Counter, defaultdict
import hashlib
import json
import re

LOGS = {"editor-log", "previous-editor-log"}
BATCH_ID = re.compile(r"[0-9a-f]{32}")
UPGRADE_WINDOW = 10 * 60
UPGRADE_STEPS = {"framework-registration-started", "framework-registration-finished",
                 "framework-compilation", "framework-loaded"}


def origin(data, evidence):
    """回读日志的时间是采集时间。来源冲突时宁可保留日志标记。"""
    context = data.get("compiler_context", {}).get("origin")
    source = evidence.get("unity.diagnostic.origin")
    if context in LOGS:
        return context
    return source if source in LOGS else context or source or "unknown"


def workflows(db, projects, through=None):
    """一次读取所选项目的编译复验与升级记录，按工作区隔离，不使用入库先后判定恢复。"""
    events = defaultdict(list)
    if projects:
        for row in db.execute("""
            SELECT project_id,workspace,observed_at,payload FROM current_reports
            WHERE kind='workflow' AND project_id IN (SELECT value FROM json_each(?))
              AND (? IS NULL OR observed_at<=?) AND json_extract(payload,'$.source')='editor'
              AND (json_extract(payload,'$.stage')='upgrade' OR
                   (json_extract(payload,'$.stage')='verify' AND json_extract(payload,'$.operation')='editor-compilation'))
            ORDER BY observed_at,rowid""", (json.dumps(sorted(projects)), through, through)):
            event = json.loads(row["payload"])
            if event["stage"] == "upgrade":
                if event["operation"] not in UPGRADE_STEPS or not (event.get("previous_version") and event.get("target_version")):
                    continue
                key = "upgrade"
            else:
                key = event["trace"]
            events[row["project_id"], row["workspace"], key].append(dict(event, at=row["observed_at"]))
    return events


def nearby_upgrade(events, version, at):
    """只展示时间相近、版本相符的一次升级。时间相近不能说明升级导致了报错。"""
    nearby = [e for e in events if abs(e["at"] - at) <= UPGRADE_WINDOW
              and version in (None, "unknown", e["target_version"], e["previous_version"])]
    if not nearby:
        return None
    closest = min(nearby, key=lambda e: abs(e["at"] - at))
    before, target = closest["previous_version"], closest["target_version"]
    steps = {e["operation"]: e["at"] for e in nearby
             if (e["previous_version"], e["target_version"]) == (before, target)
             and (e["operation"] != "framework-loaded" or e["outcome"] == "success")}
    return {"before": before, "target": target, "steps": steps}


def observation(item, events):
    """只承认同项目工作区、同一复验编号且晚于失败的完整编译回执。"""
    data = item["data"]
    evidence = {e["source"]: e["detail"] for e in data["evidence"]}
    if data["area"] != "editor-compilation" or "unity.compiler" not in evidence:
        return None
    scope = item["project_id"], item["workspace"]
    at, version = item["observed_at"], data.get("framework")
    source = origin(data, evidence)
    trace = evidence.get("unity.compilation.followup")
    assembly = evidence.get("unity.compiler.assembly")
    info = dict(origin=source, at=at, framework=version, assembly=assembly, state="unknown")
    upgrade = nearby_upgrade(events.get((*scope, "upgrade"), ()), version, at)
    if upgrade:
        info["upgrade"] = upgrade
    if source == "callback" and trace:
        info["state"] = "pending"
    later = [e for e in events.get((*scope, trace), ()) if e["at"] > at and e["outcome"] in ("success", "failed", "partial")]
    if later:
        last = later[-1]
        info["verified_at"] = last["at"]
        info["verified_version"] = last["framework"]
        # 客户端仅在后续编译覆盖全部失败程序集时发送 success。补采和未知程序集不据此推断恢复。
        if last["outcome"] == "success":
            target = upgrade["target"] if upgrade else version
            if (source == "callback" and assembly and assembly != "unknown" and target not in (None, "unknown")
                    and last["framework"] == target and all(e["outcome"] == "success" for e in later if e["at"] == last["at"])
                    and (not upgrade or last["at"] > max(upgrade["steps"].values(), default=at))):
                info["state"] = "recovered"
        elif last["outcome"] == "partial":
            info["state"] = "partial"
        else:
            info["state"] = "failed"
    return info


def batch_key(item, info, issue):
    """轮次、单个程序集回调、日志读取批次用不同键。旧版同秒线索永远不升级为编译轮次。"""
    scope = item["project_id"], item["workspace"], info["origin"]
    evidence = {e["source"]: e["detail"] for e in item["data"]["evidence"]}
    for kind in (("scan",) if info["origin"] in LOGS else ("round", "callback") if info["origin"] == "callback" else ()):
        token = evidence.get("unity.compilation." + kind, "")
        if BATCH_ID.fullmatch(token):
            return kind, *scope, token
    trace = evidence.get("unity.compilation.followup")
    if info["origin"] in LOGS and trace:
        return "log", *scope, trace, info["at"]
    package = issue["package"] or {}
    if not package.get("id") or not package.get("version"):
        return "legacy", *scope, issue["id"]
    return "legacy", *scope, info["at"], trace, info["framework"], package["id"], package["version"]


def grouped_page(db, rows, project, page, details, eligible):
    """先选每个匹配编号在查询范围内的最近诊断，再合并和分页。保留原排序和每个编号的全部记录入口。"""
    ids = [row["id"] for row in rows if row["area"] == "editor-compilation"]
    latest = {}
    if ids:
        for report in db.execute(f"""
            SELECT r.issue_id,r.project_id,p.name,r.workspace,r.observed_at,r.payload
            FROM current_reports r JOIN projects p ON p.id=r.project_id JOIN issues i ON i.id=r.issue_id
            WHERE r.kind='issue' AND r.issue_id IN (SELECT value FROM json_each(?))
              AND (?='' OR r.project_id=?) AND ({eligible})
            ORDER BY r.observed_at DESC,r.received_at DESC,r.rowid DESC""", (json.dumps(ids), project, project)):
            key = report["issue_id"]
            if key not in latest:
                latest[key] = dict(report, data=json.loads(report["payload"]))
    events = workflows(db, {item["project_id"] for item in latest.values()})
    groups = {}
    for issue in rows:
        item = latest.get(issue["id"])
        info = observation(item, events) if item else None
        if not info:
            groups[issue["id"]] = issue
            continue
        issue["package"] = details(item["data"])[0]
        issue["compilation"] = info
        key = batch_key(item, info, issue)
        if key not in groups:
            groups[key] = dict(kind=key[0], key=hashlib.sha256(json.dumps(key).encode()).hexdigest()[:20],
                               project_id=item["project_id"], name=item["name"],
                               workspace=item["workspace"][:10], members=[])
        group = groups[key]
        group["members"].append(issue)
        context = item["data"].get("compiler_context") or {}
        if key[0] == "round" and context.get("first_in_round", True) and context.get("error"):
            group.setdefault("first_error", context["error"])

    result = list(groups.values())
    pagination = None
    if page:
        number, size = page
        number = min(number, max(1, (len(result) + size - 1) // size))
        pagination = {"page": number, "page_size": size, "total": len(result), "issue_count": len(rows)}
        result = result[(number - 1) * size:number * size]
    else:
        result = result[:500]
    for group in result:
        if "members" not in group:
            continue
        members = group["members"]
        infos = [member["compilation"] for member in members]
        group["codes"] = dict(Counter(member["code"].split(".")[1] if member["code"].startswith("unity.")
                                      else member["code"] for member in members))
        group["packages"] = sorted({p["id"] + ("@" + p["version"] if p.get("version") else "")
                                    for member in members if (p := member.get("package"))})
        group["assemblies"] = sorted({i["assembly"] for i in infos if i["assembly"]})
        group["compilation"] = dict(infos[0])
        states = {i["state"] for i in infos}
        if len(states) > 1:
            group["compilation"]["state"] = "mixed"
            group["compilation"].pop("verified_at", None)
    return result, pagination
