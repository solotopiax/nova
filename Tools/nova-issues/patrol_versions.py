"""维护台按项目、Framework 版本和工作区查看同一次巡检的证据。"""

from collections import defaultdict
import json

import version_health

from database import MODULE_ALIASES
from patrol_rules import DAY, RECENT_DAYS, hook_counts, version_gap
from registries import package_version
from report_time import beijing_time
from snapshot_reasons import HOST_EVENT_NAMES

# 先选工作区在每版的最后一份快照，再读取内容，避免将历次授权状态拼在一起。
SNAPSHOTS = """
WITH ranked AS (
    SELECT rowid AS seq,
           COALESCE(NULLIF(NULLIF(json_extract(payload,'$.editor_framework'),''),'unknown'),
                    json_extract(payload,'$.framework')) AS version,
           ROW_NUMBER() OVER (PARTITION BY project_id,workspace,
               COALESCE(NULLIF(NULLIF(json_extract(payload,'$.editor_framework'),''),'unknown'),
                        json_extract(payload,'$.framework'))
               ORDER BY observed_at DESC,received_at DESC,rowid DESC) AS n
    FROM reports WHERE kind='snapshot' AND observed_at<=?
)
SELECT r.project_id,r.workspace,ranked.version,r.observed_at,r.received_at,r.rowid,r.payload,c.checked_at
FROM ranked JOIN reports r ON r.rowid=ranked.seq
LEFT JOIN snapshot_checks c ON c.project_id=r.project_id AND c.workspace=r.workspace
    AND c.snapshot_id=r.id AND c.heartbeat_at<=?
WHERE n=1
"""

USAGE = """
WITH calls AS (
    SELECT project_id,workspace,framework,module,observed_at AS at,development_call AS dev,play_calls AS play
    FROM project_usage
    UNION ALL
    SELECT project_id,workspace,framework,module,last_used,development_calls,play_calls FROM project_rollups
)
SELECT project_id,workspace,framework,module,MAX(at),SUM(CASE WHEN at>:cut THEN dev ELSE 0 END),
       SUM(CASE WHEN at>:cut THEN play ELSE 0 END)
FROM calls WHERE at<=:now AND (dev>0 OR play>0)
GROUP BY project_id,workspace,framework,module
"""


def _name(value):
    text = (value or "").strip()
    return text if text.lower() != "unknown" else ""


def device_groups(main):
    """按项目给相同设备分配本轮编号。0 表示归属冲突，缺行表示未知，巡检库不保存设备摘要。"""
    return {(pid, ws): group for pid, ws, group in main.execute("""
        SELECT project_id,workspace,
               CASE WHEN device_id IS NULL THEN 0
                    ELSE DENSE_RANK() OVER (PARTITION BY project_id ORDER BY device_id NULLS LAST) END
        FROM workspace_devices""")}


def capture(main, now, settings):
    """所有查询都使用项目巡检正在读取的主库事务。"""
    identities = {(r[0], r[1]): (r[2], r[3]) for r in main.execute(
        "SELECT project_id,workspace,reporter,classification FROM workspace_identity")}
    rows = {}
    for pid, ws, version, at, received, seq, payload, checked in main.execute(SNAPSHOTS, (now, now)):
        if (pid, ws) not in identities or not _name(version):
            continue
        data = json.loads(payload)
        gitlab = _name(data.get("gitlab_username"))
        rows[pid, ws, version] = dict(snapshot_at=at, checked_at=checked, snapshot_order=(at, received, 0, seq), hooks=hook_counts(data),
                                      author=_name(data.get("git_user_name")) or ("gitlab:" + gitlab if gitlab else ""))
    cutoff = now - settings["cold_module_days"] * DAY
    for pid, ws, version, module, at, dev, play in main.execute(USAGE, {"cut": cutoff, "now": now}):
        if (pid, ws) not in identities or not _name(version):
            continue
        key = MODULE_ALIASES.get(module, module)
        item = rows.setdefault((pid, ws, version), {}).setdefault("modules", {}).setdefault(key, [0, 0, 0])
        item[:] = max(at, item[0]), item[1] + (dev or 0), item[2] + (play or 0)
    return identities, rows, version_health.issue_index(main, now), device_groups(main)


def _beat_fields(item, beat, now, calendar):
    """版本内按同一工作区的快照和实际调用辅助判断，保留当轮的工作时间口径。"""
    at = beat["observed_at"]
    activity = max([item.get("snapshot_at", 0)] + [m[0] for m in item.get("modules", {}).values()])
    return dict(beat_at=at, beat_id=beat["id"], beat_work_age=calendar.seconds(at, now),
                activity_age=calendar.seconds(activity, now) if activity > at else None,
                sender=_name(beat["reporter"]), failures=json.loads(beat["failure_reasons"] or "[]"))


def freeze(db, captured, now, latest, versions, fixes, settings, calendar):
    """合并同版真实心跳。只把精简证据留给维护台，不改变项目告警或其核销条件。"""
    identities, rows, issues, devices = captured
    for beat in db.execute("SELECT * FROM patrol_beats WHERE observed_at<=?", (now,)):
        pid, ws, version = beat["project"], beat["workspace"], beat["framework"]
        if (pid, ws) not in identities or not _name(version):
            continue
        item = rows.setdefault((pid, ws, version), {})
        item.update(_beat_fields(item, beat, now, calendar))
        item["beat_order"] = (beat["observed_at"], beat["received_at"], 1, beat["id"])

    current, groups = {}, defaultdict(lambda: defaultdict(list))
    for (pid, ws, version), item in rows.items():
        # 只有实际环境采样可判断工作区是否换版。没有环境时保留可追溯的调用。
        sample = item.pop("snapshot_order", ())
        beat = item.pop("beat_order", ())
        observed = max(sample, beat)
        if observed:
            source = "snapshot" if sample > beat else "heartbeat"
            current[pid, ws] = max(current.get((pid, ws), ()), (*observed, version))
        else:
            source = "usage"
        reporter, classification = identities[pid, ws]
        item.update(workspace=ws, device_group=devices.get((pid, ws)), member=reporter,
                    classification=classification, source=source,
                    observed_at=observed[0] if observed else max(m[0] for m in item["modules"].values()))
        groups[pid][version].append(item)

    for pid, records in groups.items():
        by_version = {}
        for version, items in records.items():
            if all(i["source"] == "usage" for i in items):
                continue
            for item in items:
                last = current.get((pid, item["workspace"]))
                item["current_framework"] = last[-1] if last else None
            gap = version_gap(version, latest, versions, fixes, settings["version_lag_releases"])
            count = gap["release_count"] if gap else None
            order = package_version(version)
            if order and order[3] and version == latest and versions and latest in versions:
                count = 0
            defects = sorted(issues.get((pid, version), {}).values(), key=lambda i: (i["priority"], i["id"]))
            by_version[version] = dict(workspaces=items, gap=gap, count=count, latest=latest, issues=defects)
        if by_version:
            yield pid, json.dumps(by_version, ensure_ascii=False, separators=(",", ":"))


def refresh_heartbeats(db, now, calendar, devices):
    """轻量轮次同步已有工作区的设备归属和心跳。新增工作区和换版随下一次完整巡检确认。"""
    beats = {(b["project"], b["workspace"], b["framework"]): b
             for b in db.execute("SELECT * FROM patrol_beats WHERE observed_at<=?", (now,))}
    for pid, payload in db.execute("SELECT project,payload FROM patrol_versions"):
        records = json.loads(payload)
        changed = False
        for version, group in records.items():
            for item in group["workspaces"]:
                # 同版心跳也可能首次携带设备或暴露冲突。整轮一起换编号，避免混用不同轮次的分组。
                device = devices.get((pid, item["workspace"]))
                if item.get("device_group") != device:
                    item["device_group"] = device
                    changed = True
                beat = beats.get((pid, item["workspace"], version))
                if not beat:
                    continue
                fields = _beat_fields(item, beat, now, calendar)
                # 同版本的新心跳是最新的版本依据，授权仍只认同一工作区的快照。
                if item["source"] != "usage" and beat["observed_at"] > item["observed_at"]:
                    fields.update(source="heartbeat", observed_at=beat["observed_at"])
                if all(item.get(k) == v for k, v in fields.items()):
                    continue
                item.update(fields)
                changed = True
        if changed:
            yield pid, json.dumps(records, ensure_ascii=False, separators=(",", ":"))


def _current_sample(item, version, cutoff):
    """沿用巡检已确认的工作区版本。换版前的记录和仅有调用的版本不算当前环境。"""
    return (item["current_framework"] == version and item["source"] != "usage"
            and max(item["observed_at"], item.get("checked_at") or 0) >= cutoff)


def current_workspaces(records, now):
    """为列表和版本健康提供同轮的当前版本与设备分组，不附带署名或设备摘要。"""
    cutoff = now - DAY * RECENT_DAYS
    rows = [dict(workspace=item["workspace"], framework=version, source=item["source"],
                 observed_at=item["observed_at"], device_group=item.get("device_group"))
            for version, group in records.items() for item in group["workspaces"]
            if _current_sample(item, version, cutoff)]
    return sorted(rows, key=lambda item: (-item["observed_at"], item["workspace"]))


def device_coverage(workspaces, version):
    """同项目的一台设备只计一次，任一当前工作区使用目标版本即覆盖。旧巡检无设备依据时不推算。"""
    devices, covered = set(), set()
    unknown = conflicts = 0
    for row in workspaces:
        device = row.get("device_group")
        if device is None:
            unknown += 1
        elif device == 0:
            conflicts += 1
        else:
            devices.add(device)
            if row["framework"] == version:
                covered.add(device)
    return dict(unit="device", current=len(covered), total=len(devices),
                unknown_workspaces=unknown, conflicting_workspaces=conflicts)


def versions(records, now):
    """按本轮巡检时间筛选近 30 天有环境依据的版本，默认取最高语义版本。"""
    cutoff = now - DAY * RECENT_DAYS
    result = []
    for version, group in records.items():
        items = group["workspaces"]
        at = max(i["observed_at"] for i in items if i["source"] != "usage")
        # 复查可确认旧快照仍有效，但不能改写原始采集时间。模块调用不作为版本依据。
        if at < cutoff and not any((i.get("checked_at") or 0) >= cutoff for i in items):
            continue
        active = sum(_current_sample(i, version, cutoff) for i in items)
        result.append(dict(framework=version, observed_at=at, total=len(items), current=active))
    return sorted(result, key=lambda i: (package_version(i["framework"]) or (), i["observed_at"], i["framework"]),
                  reverse=True)


def report(records, version, now, settings, modules, notes, defects):
    """对同轮已保存证据分组，曾用版本可查，已换版工作区不再计入当前风险。"""
    options = versions(records, now)
    if not version and not options:
        return None
    version = version or options[0]["framework"]
    group = records[version]
    items = group["workspaces"]
    latest = max((i for i in items if i["source"] != "usage"), key=lambda i: i["observed_at"])
    count, gap = group["count"], group["gap"] or {}
    major = version_health.major_fixes(group, settings["major_fix_versions"])
    days = settings["cold_module_days"]
    recent = now - DAY * RECENT_DAYS
    checks = []

    def add(code, title, severity, action, describe, *, summary=None):
        details = []
        hook_samples = []
        for item in items:
            status, label, detail, at, reporter = describe(item)
            current = item["current_framework"]
            exclusion = ""
            if current and current != version:
                exclusion = "已换至 " + current
            elif item["classification"] == "cross-group" and code in ("cold-modules", "hook-trust"):
                exclusion = "跨组单列"
            if code == "hook-trust" and not exclusion and status != "unknown":
                hook_samples.append(item["hooks"])
            details.append(dict(workspace=item["workspace"], reporter=reporter or None,
                                member=item["member"], classification=item["classification"],
                                status=status, label=label, detail=detail, observed_at=at, exclusion=exclusion))
        details.sort(key=lambda r: (bool(r["exclusion"]), ("risk", "unknown", "clear").index(r["status"]),
                                    r["reporter"] or r["member"] or "", r["workspace"]))
        included = [r for r in details if not r["exclusion"]]
        risks = sum(r["status"] == "risk" for r in included)
        unknown = sum(r["status"] == "unknown" for r in included)
        status = "risk" if risks else "unknown" if unknown or not included else "clear"
        text = summary or " · ".join(f"{label} {sum(r['label'] == label for r in included)}"
                                    for label in dict.fromkeys(r["label"] for r in included))
        if code == "hook-trust":
            parts = []
            if hook_samples:
                trusted = sum(sample["trusted"] for sample in hook_samples)
                installed = sum(sample["installed"] for sample in hook_samples)
                parts.append(f"{len(hook_samples)} 个工作区已核实，已授权 {trusted}/{installed} 项")
                if risks:
                    parts.append(f"{risks} 个工作区有 {installed - trusted} 项待授权")
            if unknown:
                parts.append(f"{unknown} 个工作区未确认")
            text = " · ".join(parts)
        if not included:
            text = "没有可计入当前判断的工作区，可查看留存记录。"
        entry = dict(code=code, title=title, status=status, summary=text, details=details,
                     evidence=dict(included=len(included), excluded=len(details) - len(included),
                                   risks=risks, unknown=unknown))
        if status == "risk":
            entry.update(severity=severity, action=action)
        checks.append(entry)

    def heartbeat(i):
        at = i.get("beat_at")
        if not at:
            return "unknown", "未收到心跳", "缺少该版本的心跳，无法判断是否断流。", None, None
        # 读取上次成功结果时沿用当轮工作时间，兼容升级前按自然时间计算的记录。
        work_age = i.get("beat_work_age")
        stale = (now - at if work_age is None else work_age) >= settings["heartbeat_stale_seconds"]
        detail = f"上次心跳后累计工作 {work_age // 60} 分钟。" if work_age is not None else ""
        if stale:
            active = i.get("activity_age") is not None and i["activity_age"] < settings["heartbeat_stale_seconds"]
            return ("risk", "请核查心跳链路" if active else "心跳超时", detail + (
                "此后仍有快照或调用。" if active else "请先确认工作区是否仍在使用。"), at, i["sender"])
        warning = work_age is not None and work_age >= settings["heartbeat_warning_seconds"]
        return ("clear", "心跳预警" if warning else "近期有心跳",
                detail or "已收到该版本的心跳。", at, i["sender"])

    add("stream-broken", "接入与心跳", "high", "检查编辑器运行、网络和上报配置。", heartbeat)
    last_beat = max((i["beat_at"] for i in items if i.get("beat_at") and i["current_framework"] == version),
                    default=None)
    if last_beat:
        checks[-1]["summary"] += " · 最近心跳 " + beijing_time(last_beat) + "（北京时间）"
    version_text = f"相差 {count} 个正式版本。" if count is not None else "暂无可核实的正式版本差额。"
    if gap.get("latest"):
        version_text += f" 最新正式版为 {gap['latest']}。"
    if gap.get("missed_fixes"):
        version_text += " 涉及修复有 " + "、".join(gap["missed_fixes"][:4]) + "。"
    fix_text = ("缺少重大修复 " + "、".join(major) + "。" if major else
                "暂无可比较的版本依据。" if count is None else "未发现需单独跟进的重要修复。")

    def version_result(hit, label, text):
        def describe(i):
            source = {"snapshot": "快照", "heartbeat": "心跳", "usage": "调用记录"}[i["source"]]
            status = "unknown" if count is None else "risk" if hit else "clear"
            reporter = i.get("author") if i["source"] == "snapshot" else i.get("sender")
            return status, label if hit else "待核对" if count is None else "未触发", (
                f"{source} · {version} · {text}"), i["observed_at"], reporter
        return describe

    add("version-lag", "框架版本", "medium", "核对升级说明并安排兼容性回归。",
        version_result(gap.get("exceeded"), "版本滞后", version_text), summary=version_text)
    add("major-fix", "重要修复", "high", "优先评估包含重大修复的版本。",
        version_result(major, "缺少修复", fix_text), summary=fix_text)

    def hooks(i):
        at, counts = i.get("snapshot_at"), i.get("hooks")
        fresh = max(at or 0, i.get("checked_at") or 0) >= recent
        if not at or not counts or not fresh:
            reason = ("没有同版本快照。" if not at else "快照已超过 30 天。" if not fresh else
                      "该快照未能确认已安装事件的授权状态。")
            return "unknown", "未确认", reason, at, i.get("author")
        pending = counts["unapproved"]
        parts = [f"已授权 {counts['trusted']}/{counts['installed']}"]
        if i.get("checked_at") and i["checked_at"] > at:
            parts.append("环境复查于 " + beijing_time(i["checked_at"]) + "（北京时间）")
        if pending:
            parts.append("未授权 " + "、".join(HOST_EVENT_NAMES[k] for k in pending))
        if counts["ready"]:
            parts.append("已授权 " + "、".join(HOST_EVENT_NAMES[k] for k in counts["ready"]))
        return ("risk" if pending else "clear", "含未授权" if pending else "已授权",
                " · ".join(parts), at, i.get("author"))

    add("hook-trust", "钩子授权", "medium", "在对应工程的 Codex 中用 /hooks 核对信任状态。UnityMcp 只检查安装，不计入授权项。", hooks)

    def usage(i):
        seen = i.get("modules", {})
        if not seen:
            return "unknown", "无调用依据", "没有可归属到此工作区和版本的调用。", None, None
        active = [f"{modules.get(k, k)}（开发 {dev}，Play {play}）" for k, (_, dev, play) in sorted(seen.items())
                  if dev or play]
        cold = [modules[k] for k, (at, _, _) in seen.items() if k in modules and at <= now - days * DAY]
        text = f"近 {days} 天" + (" · " + "、".join(active) if active else "未观察到调用。")
        if active and cold:
            text += " · 此前用过但近期未调用 " + "、".join(cold)
        status = "unknown" if not active else "risk" if cold else "clear"
        return status, {"clear": "有调用", "risk": "有停用迹象", "unknown": "近期无调用"}[status], text, max(
            m[0] for m in seen.values()), None

    add("cold-modules", "模块使用", "low", "核对近期未调用的模块是否仍需要使用。", usage)

    def feedback(i):
        if not i.get("beat_at"):
            return "unknown", "无反馈", "没有该版本的心跳反馈。", None, None
        failures = i["failures"]
        text = "、".join(f"{f.get('target', '未知')} · {f['code']}" for f in failures)
        return ("risk" if failures else "clear", "有失败" if failures else "未反馈失败",
                text or "这次心跳未携带失败记录。", i["beat_at"], i["sender"])

    add("send-failures", "上报反馈", "medium", "核对失败类型和本地重试队列。", feedback)
    active = [i for i in items if i["current_framework"] in (None, version) and i["observed_at"] >= recent]
    external = sum(i["classification"] == "cross-group" for i in active)
    exceeded = external * 100 > len(active) * settings["cross_group_percent"]

    def access(i):
        kind = i["classification"]
        label = {"local": "同组", "unclaimed": "待认领", "cross-group": "跨组"}[kind]
        status = "risk" if exceeded and kind == "cross-group" else "clear"
        if i["observed_at"] < recent:
            status, label = "unknown", "超过 30 天"
        return status, label, "按当前工作区归属统计。", i["observed_at"], None

    ratio = f"跨组工作区 {external}/{len(active)}，占 {external/len(active):.1%}。" if active else "暂无活跃工作区。"
    add("cross-group", "跨组占比", "low", "复核工作区与团队归属。", access, summary=ratio)
    coverage = device_coverage(current_workspaces(records, now), version)
    health = version_health.evaluate(version, group, coverage, major, notes, defects.get(version))
    return dict(framework=version, framework_source=latest["source"], framework_observed_at=latest["observed_at"],
                versions=options, checks=checks, version_health=health)
