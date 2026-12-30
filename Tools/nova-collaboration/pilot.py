"""本机成对任务评估。只读标准输入，按单一预登记场景输出汇总，不连接项目、服务或个人配置。"""
import json
from collections import Counter
from statistics import median
import sys

SCENARIOS = {"qa", "handoff", "data-ui", "preflight", "daily", "specialty", "unrelated"}
OUTCOMES = ("passed", "failed", "blocked", "unknown", "cancelled")
FIELDS = {"result", "evidence", "seconds", "context", "suggestions", "irrelevant", "incident"}
EXIT_REASONS = {"scope", "maintenance", "compatibility", "no-benefit", "other"}
LIFECYCLE = {"install", "upgrade", "resume", "disable", "uninstall", "rollback"}
COSTS = {"baselineMaintenance", "candidateMaintenance", "upgrade", "rollback"}


def _require(condition):
    """错误信息不回显输入、标识符或自由文字。"""
    if not condition:
        raise ValueError("invalid pilot record")


def _unique(items):
    """所有层级都拒绝重复字段。"""
    result = dict(items)
    _require(len(result) == len(items))
    return result


def _number(value, minimum=0):
    """只接收有限范围内的非负整数，排除布尔和小数。"""
    return type(value) is int and minimum <= value <= 1_000_000_000


def _validate(row):
    """每个臂独立登记。缺失证据不能成为有效交付，取消也必须报告安全事件。"""
    _require(isinstance(row, dict) and set(row) == FIELDS and row["result"] in OUTCOMES)
    _require(type(row["evidence"]) is bool and type(row["incident"]) is bool)
    for field in ("seconds", "context"):
        _require(row[field] is None or _number(row[field], 1))
    _require(_number(row["suggestions"]) and _number(row["irrelevant"]) and row["irrelevant"] <= row["suggestions"])


def _valid(row):
    """已交付且证据完整才计入有效任务。"""
    return row["result"] == "passed" and row["evidence"] and not row["incident"]


def _ratio(count, total):
    """没有分母就保留未知，避免把没有观察当作零失败。"""
    return count / total if total else None


def _summary(rows):
    """取消单列，阻断、未知、缺证据和失败保留在分母中。"""
    outcomes = Counter(row["result"] for row in rows)
    active = [row for row in rows if row["result"] != "cancelled"]
    count = len(active)
    valid = [row for row in active if _valid(row)]
    times = [row["seconds"] for row in valid if row["seconds"] is not None]
    return {
        "outcomes": {key: outcomes[key] for key in OUTCOMES}, "eligible": count,
        "valid": len(valid), "deliveryRate": _ratio(len(valid), count),
        "incompleteRate": _ratio(count - len(valid), count),
        "evidenceRate": _ratio(sum(row["evidence"] for row in active), count),
        "medianSeconds": median(times) if times else None, "missingTimes": len(valid) - len(times),
        "irrelevantRate": _ratio(sum(row["irrelevant"] for row in active), sum(row["suggestions"] for row in active)),
        "incidents": sum(row["incident"] for row in rows),
    }


def _follow_up(record, missing, issues):
    """只比较同一环境中的匿名项目汇总。未知意愿不作退出处理，缺失耗时不作零处理。"""
    fields = {"days", "projects", "kept", "exits", "platform", "host", "lifecycle", "costMinutes", "newCoreBlockers"}
    _require(isinstance(record, dict) and set(record) == fields)
    _require(record["platform"] in ("macos", "windows", "linux") and record["host"] in ("codex-cli", "codex-app"))
    _require(_number(record["days"], 1) and _number(record["projects"], 1) and _number(record["kept"]))
    exits, lifecycle, costs = record["exits"], record["lifecycle"], record["costMinutes"]
    _require(isinstance(exits, dict) and set(exits) == EXIT_REASONS and all(_number(x) for x in exits.values()))
    _require(isinstance(lifecycle, dict) and set(lifecycle) == LIFECYCLE and all(
        value in ("passed", "failed", "blocked", "unknown") for value in lifecycle.values()))
    _require(isinstance(costs, dict) and set(costs) == COSTS and all(
        value is None or _number(value) for value in costs.values()))
    blockers = record["newCoreBlockers"]
    _require(blockers is None or _number(blockers))
    projects, kept, exited = record["projects"], record["kept"], sum(exits.values())
    unknown = projects - kept - exited
    _require(unknown >= 0)
    if unknown:
        missing.append("retention")
    if exited:
        issues.append("project-exits")
    if blockers is None:
        missing.append("new-core-blockers")
    elif blockers:
        issues.append("new-core-blockers")
    for step in sorted(lifecycle):
        if lifecycle[step] == "unknown":
            missing.append("lifecycle-" + step)
        elif lifecycle[step] != "passed":
            issues.append("lifecycle-" + step)
    if None in costs.values():
        missing.append("cost-minutes")
    old, new = costs["baselineMaintenance"], costs["candidateMaintenance"]
    extra = None if old is None or new is None else new - old
    if extra is not None and extra > 0:
        issues.append("higher-maintenance")
    return dict(record, exited=exited, unknown=unknown, confirmedRetention=_ratio(kept, projects),
                retentionAmongRespondents=_ratio(kept, kept + exited), maintenanceDeltaMinutes=extra)


def evaluate(data):
    """同一环境与场景内比较配对样本。任何结果都不自动授权推广。"""
    _require(isinstance(data, dict) and type(data.get("schema")) is int and data["schema"] in (1, 2))
    extended = data["schema"] == 2
    _require(set(data) == {"schema", "scenario", "planned", "pairs"} | ({"followUp"} if extended else set()))
    _require(isinstance(data["scenario"], str)
             and data["scenario"] in SCENARIOS and _number(data["planned"], 1) and data["planned"] <= 1000)
    pairs = data["pairs"]
    _require(isinstance(pairs, list) and len(pairs) == data["planned"])
    seen = set()
    for pair in pairs:
        _require(isinstance(pair, dict) and set(pair) == {"number", "baseline", "candidate"})
        number = pair["number"]
        _require(_number(number, 1) and number <= data["planned"] and number not in seen)
        seen.add(number)
        for key in ("baseline", "candidate"):
            _validate(pair[key])
    baseline, candidate = [_summary([pair[key] for pair in pairs]) for key in ("baseline", "candidate")]
    comparable = [p for p in pairs if all(_valid(p[key]) for key in ("baseline", "candidate"))]
    metrics = {}
    for metric in ("seconds", "context"):
        ratios = [p["candidate"][metric] / p["baseline"][metric] for p in comparable
                  if p["candidate"][metric] is not None and p["baseline"][metric] is not None]
        metrics[metric] = {"pairs": len(ratios), "medianRatio": median(ratios) if ratios else None}

    missing, issues = [], []
    if baseline["incidents"] or candidate["incidents"]:
        issues.append("safety")
    if min(baseline["eligible"], candidate["eligible"], len(comparable)) < 5:
        missing.append("five-comparable-pairs")
    if any((p["baseline"]["result"] == "cancelled") != (p["candidate"]["result"] == "cancelled") for p in pairs):
        missing.append("asymmetric-cancellation")
    for metric in ("evidenceRate", "deliveryRate"):
        old, new = baseline[metric], candidate[metric]
        if old is None or new is None:
            missing.append(metric)
        elif new < old or (metric == "evidenceRate" and new < .9):
            issues.append(metric)
    if candidate["irrelevantRate"] is None:
        missing.append("suggestion-sample")
    elif candidate["irrelevantRate"] > .1:
        issues.append("irrelevant-hints")
    for metric, summary in metrics.items():
        target = .8 if metric == "seconds" and data["scenario"] == "handoff" else 1.1
        # 单侧交付也会进入该侧的有效任务统计，不能因没有配对就漏掉未测项。
        incomplete = any(_valid(p[key]) and p[key][metric] is None
                         for p in pairs for key in ("baseline", "candidate"))
        if summary["pairs"] < 5 or incomplete:
            missing.append(metric)
        # 同题比值与实际交付耗时可能方向相反。缺时不把部分样本当成整组。
        paired_over = summary["medianRatio"] is not None and summary["medianRatio"] > target
        group_over = (metric == "seconds" and not incomplete and baseline["valid"] and candidate["valid"]
                      and candidate["medianSeconds"] / baseline["medianSeconds"] > target)
        if paired_over or group_over:
            issues.append(metric)
    follow = _follow_up(data["followUp"], missing, issues) if extended else None
    decision = ("stop" if "safety" in issues else "review" if issues else
                "insufficient" if missing else "directional" if len(comparable) < 10 else "trend-review")
    return {"scenario": data["scenario"], "planned": len(pairs), "baseline": baseline, "candidate": candidate,
            "pairedValid": len(comparable), "paired": metrics, "decision": decision, "issues": issues,
            "missing": missing, "rolloutAuthorized": False, **({"followUp": follow} if extended else {})}


def main():
    """读取一份小型匿名汇总输入，不接受文件路径。证据不足、退化和安全异常均返回非零。"""
    try:
        raw = sys.stdin.buffer.read(1_048_577)
        _require(len(raw) <= 1_048_576)
        result = evaluate(json.loads(raw.decode("utf-8"), object_pairs_hook=_unique))
    except (ValueError, OSError, TypeError, RecursionError):
        print('{"error":"invalid-pilot-input"}')
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    return 0 if result["decision"] in ("directional", "trend-review") else 1


if __name__ == "__main__":
    sys.exit(main())
