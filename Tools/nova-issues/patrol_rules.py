"""巡检证据只取同一份主库快照，不把缺少采样当作异常或恢复。"""

from collections import defaultdict
import json

from database import MODULE_ALIASES
from protocol import HOOK_EVENTS, HOST_EVENTS
from registries import package_version
from usage_analysis import load_usage_modules

DAY = 86400
RECENT_DAYS = 30
# UnityMcp 只检查安装。宿主只对另外五项逐项返回信任状态。
HOST_KEYS = {"SessionStart": "session_start", "UserPromptSubmit": "user_prompt_submit",
             "PostToolUse": "post_tool_use", "Stop": "stop", "Interrupt": "interrupt"}


def hook_counts(data):
    """disabled 不区分已信任和信任未知，不能据此断言未授权。"""
    counts = data.get("codex_hook_counts")
    events = data.get("codex_hook_events")
    if not counts or not events or not data.get("point_in_time"):
        return None
    evidence = data.get("codex_hook_evidence", {})
    if evidence.get("config") == "ready":
        installed = [key for name, key in HOST_KEYS.items() if evidence.get(name) == "verified"]
    elif counts["added"] == counts["expected"] == len(HOOK_EVENTS):
        installed = list(HOST_EVENTS)
    else:
        return None
    if not installed or any(events.get(k) not in ("ready", "unapproved", "disabled_unapproved") for k in installed):
        return None
    pending = [key for key in installed if events[key] != "ready"]
    return {"installed": len(installed), "trusted": len(installed) - len(pending),
            "unapproved": pending, "ready": [key for key in installed if events[key] == "ready"]}


def hook_status(db, now):
    """各工作区只看最新快照，不能用不同采样时刻的安装和授权拼出故障。"""
    result = defaultdict(lambda: {"sampled": 0, "comparable": 0, "gaps": [], "verified": []})
    for row in db.execute("""
        SELECT r.project_id,r.workspace,r.observed_at,r.payload FROM workspace_identity w
        JOIN reports r ON r.rowid=(
            SELECT s.rowid FROM reports s WHERE s.project_id=w.project_id AND s.workspace=w.workspace
            AND s.kind='snapshot' AND s.observed_at<=:now
            ORDER BY s.observed_at DESC,s.received_at DESC,s.rowid DESC LIMIT 1)
        LEFT JOIN snapshot_checks c ON c.project_id=r.project_id AND c.workspace=r.workspace AND c.snapshot_id=r.id
        WHERE w.classification!='cross-group' AND (r.observed_at>=:cut OR
              (c.checked_at BETWEEN :cut AND :now AND c.heartbeat_at<=:now))""",
            {"cut": now - RECENT_DAYS * DAY, "now": now}):
        status = result[row["project_id"]]
        status["sampled"] += 1
        counts = hook_counts(json.loads(row["payload"]))
        if counts is None:
            continue
        status["comparable"] += 1
        status["verified"].extend(f"{row['workspace']}:{key}" for key in counts.pop("ready"))
        if counts["trusted"] < counts["installed"]:
            status["gaps"].append(dict(counts, workspace=row["workspace"], observed_at=row["observed_at"]))
    return result


def access_ratios(db, now, threshold):
    """按活跃工作区去重，待认领仍在分母，避免高估跨组占比。"""
    result = {}
    for row in db.execute("""
        SELECT project_id,COUNT(*) AS total,SUM(classification='cross-group') AS external,
               SUM(classification='unclaimed') AS unknown_count
        FROM workspace_identity WHERE last_seen BETWEEN ? AND ?
        GROUP BY project_id""", (now - RECENT_DAYS * DAY, now)):
        total, external = row["total"], row["external"]
        result[row["project_id"]] = {
            "active": total, "external": external, "unclaimed": row["unknown_count"],
            "ratio": external / total, "threshold_percent": threshold, "window_days": RECENT_DAYS,
            "exceeded": external * 100 > total * threshold,
        }
    return result


def cold_modules(db, now, days):
    """仅曾有明确调用且窗口内项目仍在使用其他模块的组合，按最后一次证据判断。"""
    names = {MODULE_ALIASES.get(k, k): v for k, v in load_usage_modules().items()}
    cutoff = now - days * DAY
    by_project = defaultdict(dict)
    # 保留未计次 Play 等最近活动作为排除依据，不把已丢工作区的旧汇总当作入选证据。
    for project, module, last_used, last_call in db.execute("""
        WITH samples AS (
            SELECT project_id,module,observed_at AS at,development_call OR COALESCE(play_calls,0)>0 AS called
            FROM project_usage
            UNION ALL SELECT project_id,module,last_used,development_calls>0 OR play_calls>0 FROM project_rollups
            UNION ALL SELECT project_id,module,last_used,development_calls>0 OR play_calls>0 FROM project_archive
            UNION ALL SELECT project_id,module,last_use,0 FROM legacy_module_history
        )
        SELECT project_id,module,MAX(at),MAX(CASE WHEN called THEN at END) FROM samples
        GROUP BY project_id,module"""):
        key = "asset" if module == "bundle" else MODULE_ALIASES.get(module, module)
        if key not in names:
            continue
        previous, call = by_project[project].get(key, (0, 0))
        by_project[project][key] = max(last_used, previous), max(last_call or 0, call)
    result = {}
    for project, modules in by_project.items():
        if not any(cutoff < call <= now for _, call in modules.values()):
            continue
        result[project] = [{"module": key, "name": names[key], "last_call": call,
                            "inactive_days": (now - call) // DAY}
                           for key, (latest, call) in sorted(modules.items()) if call and latest <= cutoff]
    return result


def version_gap(installed, latest, versions, fixes, threshold):
    """只在同仓目录包含两个正式端点时计算差额。忽略预发布，构建元数据不重复计数。"""
    start, end = package_version(installed), package_version(latest)
    if not start or not end or not start[3] or not end[3] or start >= end:
        return None
    stable = {order: ".".join(map(str, order[:3])) for v in versions or ()
              if (order := package_version(v)) and order[3]}
    interval = None
    if start in stable and end in stable:
        interval = [stable[k] for k in sorted(stable) if start < k <= end]
    missed = [fix for version, notes in fixes if start < package_version(version) <= end
              and (interval is None or version in interval) for fix in notes]
    return {"installed": installed, "latest": latest, "missed_fixes": missed,
            "versions": interval, "release_count": len(interval) if interval is not None else None,
            "threshold": threshold, "exceeded": interval is not None and len(interval) >= threshold}
