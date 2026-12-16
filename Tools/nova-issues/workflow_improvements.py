"""从现有真实提交、操作回执和现场快照提取可复核的改进线索，不保存请求或工具正文。"""

from collections import Counter, defaultdict
from itertools import groupby
import json

from protocol import HOST_EVENTS, VERSION
from registries import package_version


# 标题和核对建议在维护台与诊断附件共用。次数只说明观察范围，不给成员评分。
GROUPS = {
    "later_action": ("提交未匹配，后续调用了 Nova Action", "对照实际操作检查入口用语。补充需求和后续改口也可能触发操作。"),
    "later_tool": ("提交未匹配，后续有其他工具执行", "按工具用途检查是否存在值得补充的入口。工具回执不能证明应当推荐某个入口。"),
    "alternate": ("观察到替代执行", "核对入口可发现性、适用条件及替代命令出现的先后。仅统计有明确替代执行证据的轮次。"),
    "read_gap": ("查阅后未见对应执行", "核对所读入口的前置条件。只统计已收尾且有明确目标的请求，排除只做计划的目标。"),
    "read_only": ("仅见查阅，未指定执行目标", "没有明确指向操作的目标。咨询、只读任务也会出现在这里，不能判定为漏执行。"),
    "failed": ("Action 执行失败", "核对执行失败时的版本、操作和后续重试。已恢复的请求也可能经历过失败。"),
    "blocked": ("Action 执行受阻", "核对执行条件及权限提示。受阻不能认定为已执行。"),
    "tool_error": ("宿主报告工具出错", "先检查工具连接和网关。宿主错误无法证明 Editor 执行失败。"),
    "mcp": ("多轮使用同一 Unity MCP 工具", "核对重复操作是否可以封装成 Nova 能力。只统计至少两轮有工具结果的操作。"),
    "verify_gap": ("收尾后缺同次验证", "检查此操作是否需要验证，以及验证是否已送达。纯查询可能无需复核。"),
    "unlinked": ("Action 缺关联编号", "缺少操作编号无法核对同次验证。检查客户端版本和执行回执。"),
    "verify_failed": ("同次验证失败或受阻", "查看对应操作最后一次验证和失败原因。"),
    "verify_conflict": ("同秒验证结果冲突", "检查同一编号的原始证据。不同结果发生在同一秒时无法确定先后。"),
    "delivery": ("收尾声明与回执需要核对", "查看声明时缺少的证据和后续补充。曾触发核对不代表最终仍有问题。"),
    "verified": ("已有同次验证通过", "同次验证只证明这项操作。提交时是否匹配、整轮是否完成分别判断。"),
}
ALTERNATE = {"verified-alternate", "alternate-after-entry", "entry-after-alternate", "action-after-alternate"}
DELIVERY = {"delivery-execution-missing", "delivery-execution-failed", "delivery-verification-missing"}


def _review(row):
    """仅以同一现场五项均可判断且绑定脚本为当前版本的证据比较授权。"""
    if not row["captured"] or row["script"] != "current":
        return None
    events = json.loads(row["events"] or "{}")
    if not isinstance(events, dict) or set(events) != set(HOST_EVENTS):
        return None
    states = set(events.values())
    if states == {"ready"}:
        return "ready"
    if states <= {"ready", "unapproved", "disabled_unapproved"}:
        return "pending"
    return None


def _authorization_changes(db, args, source, versions):
    """按工作区比较相邻快照。同秒冲突、无版本和授权未知都会中断推断，不跨样本填补。"""
    snapshots = db.execute(f"""
        SELECT workspace,observed_at,json_extract(payload,'$.framework') AS version,
               json_extract(payload,'$.point_in_time') AS captured,
               json_extract(payload,'$.codex_hook_script') AS script,
               json_extract(payload,'$.codex_hook_events') AS events
        FROM {source} WHERE project_id=:project AND kind='snapshot' AND observed_at BETWEEN :since AND :through
        ORDER BY workspace,observed_at
        """, args)
    for _, history in groupby(snapshots, lambda row: row["workspace"]):
        previous = None
        seen = set()
        for _, batch in groupby(history, lambda row: row["observed_at"]):
            samples = {(row["version"], _review(row)) for row in batch}
            if len(samples) != 1:
                previous = None
                continue
            version, state = samples.pop()
            order = package_version(version)
            if order:
                if version not in seen:
                    versions[version]["sampled"] += 1
                    seen.add(version)
                if previous and previous[0] < order:
                    versions[version]["upgrades"] += 1
                    if previous[1] == "ready" and state:
                        versions[version]["comparable"] += 1
                        if state == "pending":
                            versions[version]["pending"] += 1
            previous = (order, state) if order else None


class Improvements:
    """同一个操作每个分类每轮只记一次。分组保留最近一轮以便维护者核对。"""

    def __init__(self):
        self.ranking = {}
        self.actions = defaultdict(Counter)
        self.seen = set()
        self.versions = defaultdict(Counter)
        self.counts = Counter(dict.fromkeys(("matched", "unmatched", "action_only", "mcp_only", "both",
                                             "other_tool", "no_execution", "unknown_version"), 0))

    def note(self, kind, operation, row, *, receipt=None):
        """用工作区、版本及轮次去重，不按事件个数放大同一请求的影响。"""
        identity = (kind, operation, row["workspace"], row["framework"], row["trace"])
        item = self.ranking.setdefault((kind, operation), {"operation": operation, "requests": 0})
        if identity not in self.seen:
            item["requests"] += 1
            self.seen.add(identity)
        if row["observed_at"] >= item.get("last_at", 0):
            item.update(workspace=row["workspace"], framework=row["framework"], trace=row["trace"],
                        last_at=row["observed_at"], receipt=receipt, report=row["report_id"])

    def observe(self, rows, matched, required, reads, actions, plans, expected):
        """入口匹配、入口查阅和实际执行分别记录。普通请求和未收尾任务不推断缺陷。"""
        first = rows[0]
        version = first["framework"]
        if version == "unknown" or not VERSION.fullmatch(version):
            self.counts["unknown_version"] += 1
            return
        totals = self.versions[version]
        totals["requests"] += 1
        submitted = "matched" if first["matched"] else "unmatched"
        self.counts[submitted] += 1
        totals[submitted] += 1
        # 同轮同操作只作一次对照。提交时匹配到其他入口不能计成该操作的推荐。
        for op in expected | actions.keys():
            if not op.startswith("nova.project."):
                continue
            summary = self.actions[op]
            summary["expected"] += op in expected
            summary["observed"] += op in actions
            summary["both"] += op in expected and op in actions
            summary["unmatched"] += not first["matched"] and op in actions
        used = set()
        for row in rows:
            stage, op, reason = row["stage"], row["operation"], row["reason"]
            if stage == "check" and reason in ALTERNATE:
                self.note("alternate", op, row)
            if stage == "check" and reason in DELIVERY:
                self.note("delivery", op, row)
            if reason == "mcp-tool-error":
                self.note("tool_error", op, row)
                continue
            if stage != "execute" or op not in actions or row["outcome"] not in actions[op]:
                continue
            if op.startswith("nova.project."):
                used.add("action")
                if row["outcome"] in ("failed", "blocked"):
                    self.note(row["outcome"], op, row, receipt=row["receipt"])
                if not first["matched"]:
                    self.note("later_action", op, row, receipt=row["receipt"])
            else:
                if op.startswith("unity-mcp."):
                    used.add("mcp")
                    self.note("mcp", op, row)
                if not first["matched"]:
                    self.note("later_tool", op, row)
        if not first["matched"]:
            if "action" in used:
                totals["later_action"] += 1
            bucket = ("both" if len(used) == 2 else "action_only" if "action" in used else
                      "mcp_only" if "mcp" in used else "other_tool" if actions else "no_execution")
            self.counts[bucket] += 1
        if first["terminal"] not in (None, "interrupted"):
            for skill, event in reads.items():
                targets = required.get(matched.get(skill), set())
                if targets - plans - actions.keys():
                    self.note("read_gap", skill, event)
                elif not targets and not actions and not plans:
                    self.note("read_only", skill, event)

    def verification(self, event, state):
        """只有具体操作可核对，已失败、受阻或取消的尝试不认作成功交付或缺验证。"""
        if event["outcome"] not in ("partial", "executed", "success") or not VERSION.fullmatch(event["framework"]):
            return
        if event["framework"] == "unknown":
            return
        group = {"success": "verified", "failed": "verify_failed", "blocked": "verify_failed",
                 "conflicting": "verify_conflict", "no-receipt": "unlinked"}.get(state)
        if state == "not-observed" and event["terminal"] not in (None, "interrupted"):
            group = "verify_gap"
        if group:
            self.note(group, event["operation"], event, receipt=event["receipt"])

    def build(self, db, args, source):
        """只返回按入口排序的计数与单个可定位样本，授权统计不使用成员身份。"""
        _authorization_changes(db, args, source, self.versions)
        groups = []
        for kind, (label, hint) in GROUPS.items():
            items = [item for (name, _), item in self.ranking.items()
                     if name == kind and (name != "mcp" or item["requests"] >= 2)]
            if items:
                items.sort(key=lambda item: (-item["requests"], -item["last_at"], item["operation"]))
                groups.append(dict(kind=kind, label=label, hint=hint, rows=items))
        actions = []
        for op, counts in self.actions.items():
            verified = self.ranking.get(("verified", op), {}).get("requests", 0)
            actions.append(dict(operation=op, verified=verified, **counts))
        actions.sort(key=lambda row: (-row["observed"], -row["expected"], row["operation"]))
        keys = ("requests", "matched", "unmatched", "later_action", "sampled", "upgrades", "comparable", "pending")
        return {"since": args["since"], "through": args["through"], "counts": dict(self.counts),
                "groups": groups, "actions": actions,
                "versions": [dict(framework=v, **{k: self.versions[v][k] for k in keys}) for v in
                             sorted(self.versions, key=lambda v: (package_version(v) or (), v), reverse=True)]}


def improvement_markdown(result):
    """正文列出每类影响轮次最多的入口，完整排序在附件元数据中。"""
    c = result["counts"]
    lines = ["", "### 改进分析", "",
             f"有版本依据的请求中，提交时匹配 {c['matched']} 轮、未匹配 {c['unmatched']} 轮。"
             f"另有 {c['unknown_version']} 轮版本不明，未参与归因。",
             f"未匹配的轮次按是否出现 Action、Unity MCP 执行回执划分。仅前者 {c['action_only']} 轮，"
             f"仅后者 {c['mcp_only']} 轮，两者都有 {c['both']} 轮，仅其他工具 {c['other_tool']} 轮，"
             f"未见执行 {c['no_execution']} 轮。执行包括失败和受阻，入口匹配与最终验证分开判断。"]
    if result["actions"]:
        lines += ["", "#### 提交目标与实际操作", "",
                  "| Action | 明确预期 | 有执行回执 | 预期且调用 | 未匹配入口后调用 | 同次验证通过 |", "|---|---:|---:|---:|---:|---:|"]
        for row in result["actions"]:
            lines.append("| " + " | ".join(str(row[k]) for k in
                         ("operation", "expected", "observed", "both", "unmatched", "verified")) + " |")
        lines.append("\n每项按轮去重。匹配其他目标后调用的操作也有执行回执。只验证了一项不能说明整个任务完成。")
    for group in result["groups"]:
        lines += ["", f"#### {group['label']}", "", group["hint"], "",
                  "| 入口或操作（前五项） | 轮次 | 最近样本版本 | 任务编号 |", "|---|---:|---|---|"]
        for row in group["rows"][:5]:
            lines.append(f"| {row['operation']} | {row['requests']} | {row['framework']} | {row['trace']} |")
    if result["versions"]:
        lines += ["", "#### 版本与授权变化", "", "| Framework | 请求 | 提交未匹配 | 未匹配后调用 Action | 采样工作区 | 升版次数 | 可比升版 | 转为待授权 |",
                  "|---|---:|---:|---:|---:|---:|---:|---:|"]
        for row in result["versions"]:
            lines.append("| " + " | ".join(str(row[k]) for k in ("framework", "requests", "unmatched", "later_action",
                                                        "sampled", "upgrades", "comparable", "pending")) + " |")
        lines.append("\n可比升版要求同一工作区相邻快照版本升高、脚本均为当前版、五项从就绪变为待授权或仍就绪。"
                     "仅凭时间相邻无法确定升版导致重新授权。")
    return lines
