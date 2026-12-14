"""巡检快照的确定性投影。对外文案从允许的事实逐项生成，不转发内部告警正文。"""

from collections import Counter, defaultdict
from datetime import datetime, timezone
import json
import re

from diagnostic_export import inline_text

LEVELS = ("high", "medium", "low", "info")
HEALTH = {"high": "优先处理", "medium": "需要跟进", "low": "建议关注", "info": "提示",
          "healthy": "本轮未发现异常", "unknown": "等待巡检"}
STATUS = {"risk": "需关注", "clear": "未触发", "unknown": "证据不足"}


def health_level(counts, observed):
    if not observed:
        return "unknown"
    return next((level for level in LEVELS if counts.get(level)), "healthy")


def overview(snapshot):
    """一次遍历可见项目与告警。按本轮规则命中计数，人工处置状态另见告警中心。"""
    health = {p["id"]: p for p in snapshot["projects"]}
    counts = defaultdict(Counter)
    for alert in snapshot["alerts"]:
        counts[alert["project"]][alert["severity"]] += 1
    cards, versions, failures = [], Counter(), Counter()
    for project in snapshot["registry"]:
        pid = project["id"]
        row = health.get(pid, {})
        versions[row.get("framework") or "unknown"] += 1
        for reason in row.get("quality", {}).get("failure_reasons", []):
            failures[reason["code"]] += reason["count"]
        levels = {level: counts[pid][level] for level in LEVELS}
        level = health_level(levels, bool(row))
        cards.append({"id": pid, "name": project["name"], "framework": row.get("framework"),
                      "heartbeat_at": row.get("heartbeat_at"), "heartbeat_age": row.get("heartbeat_age"),
                      "release_count": release_count(row), "alerts": levels, "health": level,
                      "conclusion": HEALTH[level], "known_defect": bool(row.get("known_defect"))})
    order = (*LEVELS, "unknown", "healthy")
    cards.sort(key=lambda c: (order.index(c["health"]), c["name"], c["id"]))
    return {"generated_at": snapshot["generated_at"], "cards": cards,
            "summary": {"projects": len(cards), "pending": len(cards) - len(health),
                        "stream_broken": sum(bool(p.get("heartbeat_at") and p["heartbeat_stale"]) for p in health.values()),
                        "no_heartbeat": sum(not p.get("heartbeat_at") for p in health.values()),
                        "high": sum(c["alerts"]["high"] for c in cards),
                        "cross_group": sum(bool(p.get("cross_group")) for p in health.values()),
                        "versions": dict(versions.most_common()), "failures": dict(failures.most_common())}}


def release_count(row):
    lag = row.get("version_lag")
    return lag.get("release_count") if lag else row.get("release_count")


def public_version(value):
    # 工程可能填入本地构建标识，群内版本只保留正式的三段式数字。
    return value if isinstance(value, str) and re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", value) else None


def diagnosis(snapshot, project, *, external, modules):
    """仅依赖本轮巡检和随服务发布的模块目录。与账号、当前时钟、实时备注无关。"""
    registered = next((p for p in snapshot["registry"] if p["id"] == project), None)
    if not registered:
        return None
    row = next((p for p in snapshot["projects"] if p["id"] == project), {})
    alerts = {a["rule"]: a for a in snapshot["alerts"] if a["project"] == project} if row else {}
    checks, risks = [], []
    levels = Counter()

    def check(code, title, available, text, action, facts, internal=None):
        alert = alerts.get(code)
        status = "risk" if alert else "clear" if available else "unknown"
        item = {"code": code, "title": title, "status": status, "summary": text,
                "evidence": facts if external or internal is None else internal}
        if alert:
            levels[alert["severity"]] += 1
            item["action"] = action
            if not external:
                item["severity"] = alert["severity"]
            risks.append(item)
        checks.append(item)

    framework = public_version(row.get("framework")) if external else row.get("framework")
    beat, age = row.get("heartbeat_at"), row.get("heartbeat_age")
    defect = row.get("known_defect")
    if defect and row.get("heartbeat_stale"):
        message = "当前版本可能影响心跳采集，现有记录不足以判断项目运行状态。"
        action = "核对实际加载的框架版本，确认心跳支持和上报配置，更新后复查。"
    else:
        message = ("等待首次巡检。" if not row else "尚未收到心跳。" if beat is None else
                   "近期未收到新的心跳。" if row["heartbeat_stale"] else "已收到近期心跳。")
        action = "打开编辑器后检查网络和上报配置，再确认是否收到新心跳。"
    if beat is not None:
        message += f" 最近心跳 {datetime.fromtimestamp(beat, timezone.utc).isoformat()}。"
    check("no-heartbeat" if beat is None else "stream-broken", "接入与心跳", beat is not None,
          message, action, {"last_heartbeat": beat, "age_seconds": age},
          {"last_heartbeat": beat, "age_seconds": age, "known_defect": defect, "source": row.get("framework_source")})
    lag = row.get("version_lag") or {}
    gap = release_count(row)
    latest = public_version(lag.get("latest"))
    version_text = f"相差 {gap} 个正式版本。" if gap is not None else "暂无可核实的正式版本差额。"
    if latest:
        version_text += f" 最新正式版为 {latest}。"
    if not external and lag.get("missed_fixes"):
        version_text += " 涉及修复：" + "、".join(lag["missed_fixes"]) + "。"
    check("version-lag", "框架版本", gap is not None, version_text,
          "核对升级说明并安排兼容性回归。", {"latest": latest, "release_count": gap},
          lag or {"release_count": gap})
    major = alerts.get("major-fix")
    check("major-fix", "重要修复", gap is not None,
          "当前版本尚未包含重要修复。" if major else
          "暂无可比较的版本依据。" if gap is None else "当前未发现需单独跟进的重要修复。",
          "优先评估包含重要修复的正式版，完成升级验证。", {}, major["evidence"] if major else {})
    hooks = row.get("hook_trust") or {}
    pending = sum(len(g["unapproved"]) for g in hooks.get("gaps", []))
    check("hook-trust", "钩子授权", bool(hooks.get("comparable")),
          f"有 {pending} 项钩子授权待确认。" if pending else
          "可核对的钩子未发现授权缺口。" if hooks.get("comparable") else "暂无可核对的授权记录。",
          "检查项目钩子的启用和授权状态，重新采集环境快照。", {"pending": pending}, hooks)
    cold = row.get("cold_modules")
    names = [m["name"] for m in cold or [] if m["name"] in modules.values()]
    check("cold-modules", "模块使用", cold is not None,
          "近期未观察到调用的模块有 " + "、".join(names) + "。" if names else
          "部分模块近期未观察到调用。" if cold else
          "暂无可比较的模块使用记录。" if cold is None else "未发现需要复核的模块使用变化。",
          "核对模块是否仍在使用，若仍使用，请确认调用记录能正常上报。", {"modules": names}, cold)
    failures = row.get("failure_codes") or []
    check("send-failures", "上报反馈", beat is not None,
          "最近心跳包含上报失败记录。" if failures else "最近心跳未反馈发送失败。" if beat else "暂无心跳反馈。",
          "检查上报网络和队列重试情况，待重试完成后复查。",
          {"failure_types": len(failures)}, {"codes": failures, "distribution": row.get("quality", {}).get("failure_reasons", [])})
    if not external:
        ratio = row.get("cross_group_ratio")
        check("cross-group", "跨组占比", bool(ratio),
              f"跨组工作区 {ratio['external']}/{ratio['active']}，占 {ratio['ratio']:.1%}。" if ratio else "暂无活跃工作区依据。",
              "核对团队归属、待认领工作区和跨组访问记录。", ratio or {})
    level = health_level(levels, bool(row))
    risks.sort(key=lambda r: LEVELS.index(alerts[r["code"]]["severity"]))
    result = {"audience": "external" if external else "internal", "project": registered["name"],
              "generated_at": snapshot["generated_at"] if row else None, "framework": framework,
              "conclusion": HEALTH[level], "checks": checks,
              "risks": [r["code"] for r in risks], "actions": [r["action"] for r in risks]}
    if not external:
        result.update(project_id=project, health=level, settings=snapshot.get("settings", {}))
    return result


def markdown(report):
    """两个出口使用同一结构，Markdown 只渲染已经按受众裁剪的字段。"""
    external = report["audience"] == "external"
    at = report["generated_at"]
    stamp = datetime.fromtimestamp(at, timezone.utc).isoformat() if at is not None else "待巡检"
    lines = ["# " + inline_text(report["project"]) + " · " + ("接入诊断" if external else "完整诊断"),
             "", f"巡检时间 {stamp} · Framework {inline_text(report['framework'] or '待确认')}",
             "", "## 整体结论", "", report["conclusion"], ""]
    checks = {item["code"]: item for item in report["checks"]}
    if not external:
        counts = Counter(item["status"] for item in report["checks"])
        lines.extend(["| 检查结果 | 项数 | 分布（每格一项） |", "| --- | ---: | --- |"])
        for key in ("risk", "clear", "unknown"):
            count = counts[key]
            bar = "■" * count + "□" * (len(checks) - count)
            lines.append(f"| {STATUS[key]} | {count} | {bar} |")
        lines.append("")
        if report["risks"]:
            lines.extend(["优先核对 **" + checks[report["risks"][0]]["title"] + "**。", ""])
        elif counts["unknown"]:
            lines.extend(["证据不足的检查项仍需补充记录，不能据此判断正常。", ""])
    lines.extend(["## 风险与建议", ""])
    for code in report["risks"]:
        item = checks[code]
        lines.append("- **" + item["title"] + "** " + inline_text(item["summary"]) + " " + item["action"])
    if not report["risks"]:
        lines.append("暂无已确认的风险。")
    lines.extend(["", "## 检查依据", ""])
    for item in report["checks"]:
        lines.append(f"- {item['title']}（{STATUS[item['status']]}） " + inline_text(item["summary"]))
        if not external:
            if item.get("severity"):
                level = {"high": "高危", "medium": "中危", "low": "低危", "info": "提示"}[item["severity"]]
                lines.append("  - 告警级别 " + level)
            if item["evidence"]:
                lines.append("  - " + inline_text(json.dumps(item["evidence"], ensure_ascii=False, sort_keys=True)))
    if not external:
        lines.extend(["", "## 巡检配置", "", "项目标识 " + inline_text(report["project_id"]), "",
                      "仅供维护使用，包含项目归属和排查证据。", ""])
        # 缩进代码块保留阈值和列表结构，配置中的文本不能结束代码块。
        lines.extend("    " + line for line in json.dumps(
            report["settings"], ensure_ascii=False, sort_keys=True, indent=2).splitlines())
    return "\n".join(lines) + "\n"
