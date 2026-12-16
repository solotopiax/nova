"""按真实请求、同轮目标和执行回执分析自动化采用情况。"""

from collections import Counter, defaultdict
from datetime import datetime, timezone
from itertools import groupby

from database import latest_action_verification, workflow_traces_sql
from protocol import INSPECTOR_OPERATIONS
from report_time import beijing_day
from workflow_improvements import Improvements, improvement_markdown


COUNT_LABELS = {
    "requests": "收到真实请求", "matched": "匹配到专项入口", "unmatched": "未匹配专项入口",
    "skill_read": "已读取 Skill", "execution": "已有一次执行结果", "execution_success": "至少一项执行成功",
    "failed": "出现失败或阻塞", "receipt_gap": "收尾发现应有回执缺失", "finished": "已收到结束事件",
    "interrupted": "最后一次收尾为中断", "open": "窗口内未见收尾",
}
REASONS = {
    "mcp-tool-error": "宿主工具返回错误", "execution-receipt-missing": "收尾明确缺少预期操作回执",
    "business-execution-unverified": "已进入专项流程，业务实施结果待核实",
    "alternate-after-entry": "读入口后观察到替代执行", "entry-after-alternate": "替代执行之后才读取入口",
    "action-after-alternate": "替代执行之后才调用 Action", "failed": "收到失败结果",
    "blocked": "操作受到阻塞", "partial": "操作返回部分完成",
    "verified-alternate": "未查阅入口时观察到已确认的替代执行",
    "delivery-execution-missing": "收尾声明缺执行依据", "delivery-execution-failed": "收尾声明与执行结果不符",
    "delivery-verification-missing": "收尾声明缺验证依据",
}
UNMATCHED = {
    "prompt-text-unavailable": "观察器没有取得可用于匹配的请求文本",
    "prompt-clauses-excluded": "所有分句都被咨询、否定等规则跳过",
    "prompt-explicit-entry-unverified": "指定的入口未能在已定位的包中核实",
    "prompt-catalog-ambiguous": "同一句在任务目录中对应多个目标",
    "prompt-catalog-unavailable": "未取得可读的任务目录",
    "prompt-no-rule-match": "现有规则和目录均未找到适用入口",
    "not-collected": "该轮已确认未匹配，具体原因未采集",
}
VERIFY_RESULTS = {"success": "同次复核通过", "partial": "同次复核部分完成", "failed": "同次复核失败",
                  "blocked": "同次复核受阻", "cancelled": "同次复核取消", "conflicting": "同秒复核结果冲突",
                  "not-observed": "窗口内缺同次复核结果", "no-receipt": "执行记录缺操作关联编号"}
VERIFY_OUTCOMES = {"success", "partial", "failed", "blocked", "cancelled"}
# 映射的是有明确等价入口的 Editor 操作。独立部署无需安装 Unity 或读取消费项目。
# 回归测试核对当前包的 coverage.json 中 task、skill 与 direct Action 的对应关系。
PILOTS = {
    "localization": ("localization.export", "nova-project-update-localization", "nova.project.localization.export"),
    "table": ("data.table.export", "nova-project-export-tables", "nova.project.table.export"),
    "ui": ("ui.export", "nova-project-ui-create-view", "nova.project.ui.export"),
    "sound": ("sound.export", "nova-project-integrate-sound", "nova.project.sound.export"),
    "network": ("network.export", "nova-project-integrate-network-api", "nova.project.network.export"),
    "vibrate": ("vibration.export", "nova-project-integrate-vibration", "nova.project.vibration.export"),
    "config-export": ("project.config.runtime.export", "nova-project-configure-runtime", "nova.project.config.export-runtime"),
    "pipify-batch": ("pipeline.run.saved", "nova-project-configure-pipeline", "nova.project.pipify.run-batch"),
}
DOMAIN = {"table": "数据表", "localization": "本地化", "ui": "UI 注册表", "sound": "声音配置",
          "network": "网络表", "vibrate": "振动配置"}
SCOPE = {"text": "文本", "font": "字体", "code": "代码", "data": "数据", "all": "数据及代码",
         "emphasis": "强调振动", "custom": "自定义振动", "netcmd": "NetCmd", "hostkey": "HostKey",
         "proto": "协议", "file": "文件"}


def pilot_tasks(activity):
    """按发生过的具体操作选择下次真实需求，保留操作范围及其版本分布。"""
    candidates = defaultdict(list)
    for row in activity:
        if row["source"] != "editor" or row["outcome"] != "success" or row["count"] <= 0:
            continue
        op = row["operation"]
        if (row["entry"] == "inspector" and op in INSPECTOR_OPERATIONS or
                row["entry"] == "editor-tool" and op in ("config-export", "pipify-batch")):
            candidates[op].append(row)
    result = []
    for operation, rows in sorted(candidates.items()):
        total = sum(row["count"] for row in rows)
        if total < 2:
            continue
        if operation == "config-export":
            key = operation
            prompt = "按当前平台、渠道和开发模式导出运行时配置，核对导出结果。"
        elif operation == "pipify-batch":
            key = operation
            prompt = "运行 Pipify 中已确认的具名流水线批次，先核对选定的批次、参数和执行影响。"
        else:
            _, key, scope = operation.split(".", 2)
            scope = "".join(SCOPE[item] for item in scope.removeprefix("export-").split("-"))
            prompt = f"按项目已有配置导出{DOMAIN[key]}的{scope}，核对本次产物。"
            # 三个专项入口当前按能力目录的完整目标识别；单列具体范围供执行时核对。
            catalog_goal = {"ui": "正式导出已有 UI 注册数据和访问代码", "vibrate": "正式导出震动数据和访问代码",
                            "sound": "只导出声音表"}.get(key)
            if catalog_goal:
                prompt = f"{catalog_goal}。本次范围为{scope}，请按项目已有配置核对产物。"
        task, skill, action = PILOTS[key]
        result.append({"operation": operation, "editor_successes": total, "catalog_task": task, "skill": skill,
                       "action": action, "prompt": prompt,
                       "evidence": [{k: row[k] for k in ("workspace", "framework", "count", "last_used")} for row in rows]})
    return sorted(result, key=lambda row: (-row["editor_successes"], row["operation"]))


def summarize_action_verification(db, args, executions, codex_checks, improvements, source):
    """按编号逐次复核实际 Action。既有预期操作汇总仍只计提交时明确关联的操作。"""
    if not executions:
        return []
    editor_checks = defaultdict(list)
    for row in db.execute(f"""
        SELECT workspace, json_extract(payload,'$.framework') AS framework, json_extract(payload,'$.operation') AS operation,
               json_extract(payload,'$.receipt') AS receipt, json_extract(payload,'$.outcome') AS outcome,
               json_extract(payload,'$.reason') AS reason, observed_at, id AS report_id
        FROM {source} WHERE project_id=:project AND kind='workflow' AND observed_at BETWEEN :since AND :through
          AND json_extract(payload,'$.source')='editor' AND json_extract(payload,'$.stage')='verify'
          AND json_extract(payload,'$.trace')=json_extract(payload,'$.receipt')
          AND json_extract(payload,'$.reason') IS NOT 'mcp-tool-error'
        """, args):
        if row["outcome"] in VERIFY_OUTCOMES and row["framework"] not in ("", "unknown", None):
            editor_checks[row["workspace"], row["framework"], row["operation"], row["receipt"]].append(row)
    summary = {}
    for (workspace, version, trace, op, receipt, _), (execute, submitted, expected) in executions.items():
        identity = (workspace, version, op, receipt)
        candidates = editor_checks.get(identity, []) + codex_checks.get((*identity, trace), [])
        state, verified = latest_action_verification(receipt, execute["observed_at"], candidates)
        if op.startswith("nova.project."):
            improvements.verification(execute, state)
        if not expected:
            continue
        group = summary.setdefault((op, state), {"operation": op, "state": state, "count": 0})
        group["count"] += 1
        observed = verified[0]["observed_at"] if verified else execute["observed_at"]
        if group.get("last_at", -1) > observed:
            continue
        # 收到顺序受补传影响。保留同秒不同结果的依据，不能用行号决定当时哪次复核最后。
        group.update(last_at=observed, workspace=workspace, framework=version, trace=trace, receipt=receipt,
                     submitted_at=submitted, executed_at=execute["observed_at"], execute_report=execute["report_id"],
                     execute_outcome=execute["outcome"], verify_reports=sorted(row["report_id"] for row in verified),
                     verify_reasons=sorted({row["reason"] for row in verified if row["reason"]}))
    return [summary[key] for key in sorted(summary)]


def read_automation_diagnostics(db, project, since, through, usage_analysis, *, project_scope=False):
    """沿用维护台的真实开始与最终收尾判定。跨版本、工作区或轮次隔离。"""
    args = {"project": project, "since": since, "through": through}
    source = "project_events" if project_scope else "reports"
    improvements = Improvements()
    events = db.execute(workflow_traces_sql(by_framework=True, project_scope=project_scope) + """
        SELECT e.*, r.id AS report_id,json_extract(r.payload,'$.receipt') AS receipt,
               f.prompt,f.matched,f.first_prompt_at,
               CASE WHEN f.terminal_at>=f.first_prompt_at THEN f.terminal END AS terminal
        FROM events e JOIN flags f USING(workspace,framework,trace) JOIN reports r ON r.rowid=e.seq
        ORDER BY e.workspace,e.framework,e.trace,e.observed_at,e.received_at,e.seq
        """, args)
    counts = Counter(dict.fromkeys(COUNT_LABELS, 0))
    scopes = defaultdict(Counter)
    targets = defaultdict(Counter)
    bottlenecks = {}
    daily = defaultdict(Counter)
    display_days = set()
    unmatched = Counter()
    unlinked = 0
    action_executions = {}
    codex_checks = defaultdict(list)

    for identity, records in groupby(events, lambda e: (e["workspace"], e["framework"], e["trace"])):
        rows = list(records)
        first = rows[0]
        if not first["prompt"]:
            unlinked += 1
            continue
        workspace, version, trace = identity
        submitted = first["first_prompt_at"]
        # 仅核对实际提交后的阶段，补报到达顺序不改变发生时间。
        rows = [event for event in rows if event["observed_at"] >= submitted]
        first = rows[0]
        seen = {"requests", "matched" if first["matched"] else "unmatched"}
        terminal = first["terminal"]
        seen.add("open" if terminal is None else "interrupted" if terminal == "interrupted" else "finished")
        matched = {}       # Skill -> 本轮该目标的配对标识；旧版仅确认首个匹配入口
        required = defaultdict(set)
        read = {}
        executions = defaultdict(set)
        failed = set()
        gaps = set()
        plan_closeout = set()
        problems = {}
        no_match = "not-collected"
        for event in rows:
            stage, op, outcome, reason = (event[k] for k in ("stage", "operation", "outcome", "reason"))
            if stage == "started" and reason == "prompt-matched" and op.startswith("nova-project-"):
                matched.setdefault(op, None)
            if stage == "check" and reason == "prompt-target-matched" and op.startswith("nova-project-"):
                matched[op] = event["receipt"]
            if stage == "check" and reason == "prompt-target-action" and event["receipt"]:
                required[event["receipt"]].add(op)
            if stage == "check" and op == "nova-task" and reason in UNMATCHED:
                no_match = reason
            if stage == "entry" and outcome == "observed" and op.startswith("nova-project-") and op != "nova-project-action":
                read[op] = event
                seen.add("skill_read")
            if stage == "execute" and reason != "mcp-tool-error" and outcome in (
                    "success", "executed", "partial", "failed", "blocked", "cancelled"):
                executions[op].add(outcome)
                seen.add("execution")
                if outcome == "success":
                    seen.add("execution_success")
            if stage in ("entry", "check", "plan", "execute", "verify") and outcome in ("failed", "blocked"):
                seen.add("failed")
                if stage == "execute":
                    failed.add(op)
            if stage == "check" and reason == "execution-receipt-missing":
                gaps.add(op)
                seen.add("receipt_gap")
            if stage == "check" and reason == "plan-mode-closeout" and outcome == "observed":
                plan_closeout.add(op)
            problem = reason if reason in REASONS else outcome if stage in ("plan", "execute", "verify") else None
            if problem in REASONS:
                problems[stage, op, problem] = event
        counts.update(seen)
        if not first["matched"]:
            unmatched[no_match] += 1
        scopes[workspace, version].update(seen)
        expected = {op for marker in matched.values() for op in required.get(marker, ())}
        improvements.observe(rows, matched, required, read, executions, plan_closeout, expected)
        for event in rows:
            op, receipt = event["operation"], event["receipt"]
            if event["reason"] == "mcp-tool-error" or (op not in expected and not op.startswith("nova.project.")):
                continue
            if event["stage"] == "execute" and event["outcome"] in VERIFY_OUTCOMES | {"executed"}:
                # 无编号的回执只计收到的执行记录，不跨记录推断身份。
                identity = workspace, version, trace, op, receipt, None if receipt else event["report_id"]
                action_executions.setdefault(identity, (event, submitted, op in expected))
            if receipt and event["stage"] == "verify" and event["outcome"] in VERIFY_OUTCOMES:
                codex_checks[workspace, version, op, receipt, trace].append(event)
        # 保留附件机器可读区的原始日期契约，正文按真实请求时刻重新划分北京自然日。
        display_days.add(beijing_day(submitted).isoformat())
        day = datetime.fromtimestamp(submitted, timezone.utc).date().isoformat()
        daily[day].update(seen)
        for skill, marker in matched.items():
            totals = targets[skill]
            totals["matched_requests"] += 1
            totals["skill_read"] += skill in read
            totals["closed"] += terminal is not None
            actions = required.get(marker, set())
            if not actions:
                continue
            totals["with_expected_action"] += 1
            totals["expected_actions"] += len(actions)
            totals["execution"] += sum(op in executions for op in actions)
            totals["execution_success"] += sum("success" in executions.get(op, ()) for op in actions)
            totals["failed"] += len(actions & failed)
            totals["receipt_gap"] += len(actions & gaps)
            if terminal not in (None, "interrupted"):
                totals["plan_mode_without_execution"] += len((actions & plan_closeout) - executions.keys() - failed - gaps)
        for key, event in problems.items():
            stage, op, problem = key
            context = bottlenecks.setdefault(key, {"stage": stage, "operation": op, "reason": problem, "requests": 0})
            context["requests"] += 1
            if event["observed_at"] >= context.get("last_at", 0):
                context.update(last_at=event["observed_at"], workspace=workspace, framework=version,
                               trace=trace, report=event["report_id"])

    verified = summarize_action_verification(db, args, action_executions, codex_checks, improvements, source)
    return {"since": since, "through": through, "counts": dict(counts), "unlinked_traces": unlinked,
            "unmatched_reasons": dict(unmatched),
            "action_verification": verified,
            "improvements": improvements.build(db, args, source),
            "request_days": [{"date_utc": day, "counts": dict(n)} for day, n in sorted(daily.items())],
            "request_dates_beijing": sorted(display_days),
            "workspaces": [{"workspace": w, "framework": v, "counts": dict(n)} for (w, v), n in sorted(scopes.items())],
            "targets": [{"skill": skill, **details} for skill, details in sorted(targets.items())],
            "bottlenecks": sorted(bottlenecks.values(), key=lambda item: (-item["requests"], -item["last_at"],
                                                                          item["operation"], item["reason"])),
            "pilot_tasks": pilot_tasks(usage_analysis["activity"])}


def automation_markdown(analysis):
    counts = analysis["counts"]
    lines = ["", "## 自然语言任务和自动化执行", "",
             f"窗口内收到 {counts['requests']} 个有真实提交依据的请求。各项按同工作区、Framework 版本和轮次去重。"
             "同一轮可以既有成功执行，也遇到过失败。"]
    if counts["requests"]:
        lines.extend(["", "| 请求阶段 | 轮次 |", "|---|---:|"])
        lines.extend(f"| {label} | {counts[k]} |" for k, label in COUNT_LABELS.items())
        days = analysis["request_dates_beijing"]
        lines.append(f"\n这些请求分布在 {len(days)} 个自然日（北京时间），最近一次为 {days[-1]}。"
                     "按提交日期汇总的同轮执行、失败和收尾数可用于比较相同天数的采样窗口。")
    else:
        lines.append("当前没有可用于计算任务匹配率、执行率或完成率的请求样本。")
    if analysis["unlinked_traces"]:
        lines.append(f"另有 {analysis['unlinked_traces']} 个 Codex 追踪编号在窗口内缺少真实请求开始，单独保留。")
    if analysis["unmatched_reasons"]:
        lines.extend(["", "| 未匹配专项入口的原因 | 请求数 |", "|---|---:|"])
        for reason, n in sorted(analysis["unmatched_reasons"].items(), key=lambda item: (-item[1], item[0])):
            lines.append(f"| {UNMATCHED[reason]} | {n} |")
    if analysis.get("improvements"):
        lines.extend(improvement_markdown(analysis["improvements"]))
    if analysis["targets"]:
        lines.extend(["", "| 匹配到的专项入口 | 匹配请求 | 同轮读过该入口 | 明确预期 Action 项 | 已有执行结果 | 执行成功 | 明确缺回执 | 计划模式收尾且无执行结果 |",
                      "|---|---:|---:|---:|---:|---:|---:|---:|"])
        for target in analysis["targets"]:
            values = [str(target.get(k, 0)) for k in ("matched_requests", "skill_read", "expected_actions",
                                                      "execution", "execution_success", "receipt_gap", "plan_mode_without_execution")]
            lines.append(f"| {target['skill']} | " + " | ".join(values) + " |")
        lines.append("\n每个明确的 Action 每轮、每个目标各计一项。只读任务、业务接线或旧版未记录具体预期操作的请求，仍只按已取得的入口证据分析。")
    if analysis.get("action_verification"):
        lines.extend(["", "### 已执行的预期操作通过复核了吗？", "",
                      "| 预期操作 | 最后一次复核结果 | 数量 | 最近执行证据 | 对应复核证据 |", "|---|---|---:|---|---|"])
        for item in analysis["action_verification"]:
            refs = "、".join(item["verify_reports"]) or "—"
            lines.append(f"| {item['operation']} | {VERIFY_RESULTS[item['state']]} | {item['count']} | {item['execute_report']} | {refs} |")
        lines.append("\n按真实请求与操作编号统计，缺编号时只计执行记录。同一次操作可用 Editor 或 Codex 的复核回执确认。"
                     "复核通过证明该项操作达到其验收条件；任务整体完成和节省工时还需要对应证据。")
    if analysis["bottlenecks"]:
        lines.extend(["", "| 直接观察到的卡点 | 操作 | 受影响请求 | 最近一份证据编号 |", "|---|---|---:|---|"])
        for issue in analysis["bottlenecks"]:
            lines.append(f"| {REASONS[issue['reason']]}（{issue['stage']}） | {issue['operation']} | {issue['requests']} | {issue['report']} |")
    if analysis["pilot_tasks"]:
        lines.extend(["", "### 优先尝试的真实任务", "",
                      "下列操作在窗口内各有至少两次已确认由 Editor 发起的成功记录。选在项目下次确实需要同项工作时尝试，先核对工作区已安装对应能力。"])
        for pilot in analysis["pilot_tasks"]:
            lines.append(f"\n- {pilot['operation']} 有 {pilot['editor_successes']} 次。可以这样提需求：“{pilot['prompt']}”"
                         f"对应入口是 {pilot['skill']}，执行为 {pilot['action']}。")
        lines.append("\n验收时核对同轮真实请求、匹配入口、预期操作的成功回执，并按任务核实导出产物或批次结果。"
                     "后续按相同时间窗对比同项任务使用自动化的次数、失败和缺回执；历史 Editor 次数仅用来选择试点。")
    return "\n".join(lines) + "\n"
