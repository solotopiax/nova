"""从一个 SQLite 只读快照生成单项目的离线诊断 Markdown。"""

from collections import Counter, defaultdict
import gzip
import json
import re
import zlib

from compact_usage import window_start
from report_time import beijing_time
from database import ARCHIVE_REPORT_DAYS, MAINTAINER_ISSUE_STATUS, now
from project_diagnostics import read_project_diagnostics
from usage_analysis import read_project_usage
from automation_diagnostics import automation_markdown, read_automation_diagnostics


FORMAT = "nova-issues-diagnostics/v2"
REPORT_FIELDS = ("id", "workspace", "kind", "observed_at", "received_at", "issue_id")
PROJECT_ISSUES = """
WITH local AS (
    SELECT issue_id,MIN(observed_at) AS first_observed_at,MAX(observed_at) AS last_observed_at,COUNT(*) AS occurrences
    FROM reports WHERE project_id=:project AND issue_id IS NOT NULL GROUP BY issue_id
)
"""
ARCHIVE_SUMMARIES = (
    ("archived_usage", "按用途累计", "archived_usage_history", "module,operation,source,entry,count,development_calls,play_calls",
     "module,operation,source,entry"),
    ("archived_modules", "模块最近使用", "archived_module_history", "module,last_use,last_success,last_play", "module"),
    ("archived_action_drivers", "已关联的 Action 发起方", "archived_action_drivers",
     "workspace,operation_id,module,operation,source", "workspace,operation_id,module,operation"),
    ("archived_actions", "旧版 Action 去重标识", "archived_actions", "workspace,operation_id", "workspace,operation_id"),
)
# 下载只带统计维度、计数及最近样本标识，原始账号及用于传输去重的材料留在服务端。
COUNTERS = (
    "usage_counters", "按日期汇总的调用次数和最近时间", "usage_rollups",
    "workspace,day,module,operation,source,entry,outcome,framework,unity,platform,channel,mode,snapshot_id,step,"
    "reports,development_calls,play_calls,unmeasured_sessions,last_used,last_received,last_report_id,last_fact",
    "day,workspace,module,operation,source,entry,outcome,framework,unity,platform,channel,mode,snapshot_id,step",
)


class ExportError(Exception):
    """诊断附件无法完整生成。"""


def inline_text(value):
    """把可能引用上报内容的标题或结论作为普通 Markdown 文本展示。"""
    return re.sub(r"([\\`*_{}\[\]()<>#!|~])", r"\\\1", " ".join(value.splitlines()))


def report_record(row):
    try:
        data = json.loads(row["payload"])
    except (TypeError, ValueError) as error:
        raise ExportError("项目上报正文无法完整读取，请核对服务上的数据或备份。") from error
    if not isinstance(data, dict):
        raise ExportError("项目上报正文格式无效，未能生成完整诊断。")
    for field in ("gitlab_username", "git_user_name"):
        if field in data:
            data[field + "_reported"] = bool(data.pop(field))
    return {**{field: row[field] for field in REPORT_FIELDS}, "data": data}


def archived_records(db, project):
    # 归档由维护任务按项目和月份分批压缩，每次只展开一个批次。
    for archive in db.execute("SELECT id,payload FROM report_archives WHERE project_id=? ORDER BY month,id", (project,)):
        try:
            rows = json.loads(gzip.decompress(archive["payload"]))
            expected = {r[0] for r in db.execute(
                "SELECT report_id FROM archived_report_receipts WHERE archive_id=? AND project_id=?", (archive["id"], project))}
            for row in rows:
                if row["project_id"] != project or row["id"] not in expected:
                    raise ExportError("归档与本项目的接收记录不一致，未能生成完整诊断。")
                expected.remove(row["id"])
                yield report_record(row)
            if expected:
                raise ExportError("归档缺少本项目的已接收记录，未能生成完整诊断。")
        except (OSError, EOFError, ValueError, TypeError, KeyError, zlib.error) as error:
            raise ExportError("历史归档无法完整读取，请检查服务上的归档或备份后重试。") from error


ENTRY_NAMES = {"play": "Editor Play", "editor-tool": "Editor 工具", "action": "Nova Action",
               "skill": "Skill 调用", "nova-cli": "Nova CLI", "unity-cli": "Unity CLI",
               "unity-mcp": "Unity MCP", "inspector": "手动操作", "": "未标注"}
DRIVER_NAMES = {"codex": "Codex", "editor": "Editor", "legacy": "发起方未确认"}


def generated_verification_markdown(rows):
    if not rows:
        return ""
    lines = ["### 曾返回部分完成的生成与导出", "",
             "| 操作 | 已通过复核 | 复核未通过 | 缺少复核 | 同秒结果冲突 |", "|---|---:|---:|---:|---:|"]
    notes = []
    for row in rows:
        name = inline_text(row["name"])
        lines.append(f"| {name} | {row['passed']} | {row['unpassed']} | {row['missing']} | {row['conflicts']} |")
        for sample in row["evidence"]:
            refs = "、".join(map(inline_text, sample["reports"]))
            scope = f"{inline_text(sample['workspace'][:8])}（{inline_text(sample['framework'])}）"
            notes.append(f"- {name} · {inline_text(sample['reason'])}，{sample['count']} 次。最近一例在 {scope}，上报编号 {refs}。")
    lines.extend(["", "每项操作计一次，取同一工作区、版本和操作编号最后可确认的复核结果。"
                      "复核仍部分完成、失败、阻塞或取消的操作计入「复核未通过」。"])
    if notes:
        lines.extend(["", "<details>", "<summary>查看未通过、缺少复核和冲突的原因与上报编号</summary>", "", *notes, "", "</details>"])
    return "\n".join(lines) + "\n"


def usage_markdown(usage):
    """优先展示重复的手动操作、需要跟进的问题和明确的自动化结果。"""
    lines = [f"## 近 {usage['days']} 天使用分析", ""]
    findings = []
    descriptions = {item["id"]: item["description"] for item in usage["dimensions"]["operation"]}
    for key, label in (("repeated_manual", "反复手动成功"), ("repeated_problems", "反复失败或阻塞"),
                       ("codex_results", "Codex 操作有明确结果")):
        for row in usage["operation_highlights"][key][:5]:
            results = "、".join(f"{term} {row[outcome]} 次" for outcome, term in
                               (("success", "成功"), ("failed", "失败"), ("blocked", "阻塞")) if row[outcome])
            operation = descriptions.get(row["operation"]) or row["operation"]
            findings.append(f"| {label} | {inline_text(row['module'])} | {inline_text(operation)} | {results} |")
    if findings:
        lines.extend(["| 观察 | 模块 | 操作 | 结果 |", "|---|---|---|---|", *findings, "",
                      "每类最多列出五项。Codex 一栏按实际操作计数，任务收尾情况见下节。"])
    else:
        lines.append("本期未观察到重复的手动操作、重复失败或阻塞的操作，也没有取得明确结果的 Codex 开发操作。")
    return "\n".join(lines) + "\n"


def usage_detail_markdown(usage):
    """保留各维度的完整排行和缺少上报的范围，供需要核对统计时展开。"""
    def percent(count, denominator):
        if not denominator:
            return "—"
        return "<0.1%" if 0 < count * 1000 < denominator else f"{100 * count / denominator:.1f}%"

    dimensions = usage["dimensions"]
    lines = ["<details>", "<summary>查看使用统计详情和完整排行</summary>", "",
             f"共 {usage['total']:,} 条去重记录，开发调用 {usage['development_calls']:,} 次，"
             f"其中 Skill 调用 {usage['skill_calls']:,} 次。已上报具体次数的 Play 调用有 {usage['play_calls']:,} 次。"]
    if usage["unmeasured_play_reports"]:
        lines.append(f"另有 {usage['unmeasured_play_reports']:,} 条旧版 Play 记录只有场次，实际调用次数未知。")
    daily = usage["non_play_daily"]
    active_days = {row["day"] for row in daily}
    codex_days = {row["day"] for row in daily if row["source"] == "codex"}
    non_play = sum(row["count"] for row in daily)
    legacy = sum(row["count"] for row in daily if row["source"] == "legacy")
    lines += ["", f"按北京时间统计，区间内有 {len(active_days)} 天记录到非 Play 开发操作，"
                  f"其中 {len(codex_days)} 天有明确由 Codex 发起的记录。{non_play:,} 条非 Play 记录中，"
                  f"{non_play - legacy:,} 条按维护台规则归到发起方（含旧版已知入口的归类），{legacy:,} 条发起方未知。"]
    activity_days = defaultdict(set)
    initiators = defaultdict(Counter)
    outcomes = defaultdict(Counter)
    for row in daily:
        activity_days[row["entry"]].add(row["day"])
    for row in usage["activity"]:
        initiators[row["entry"]][row["source"]] += row["count"]
        outcomes[row["entry"]][row["outcome"]] += row["count"]
    lines += ["", "| 操作类型 | 上报记录 | 占全部记录 | 占非 Play 记录 | Codex 发起 | 发起方未知 | 非 Play 活跃天 | 最近活跃日（北京时间） | 部分完成 | 失败或阻塞 | 历史情况 |",
              "|---|---:|---:|---:|---:|---:|---:|---|---:|---:|---|"]
    for item in sorted(dimensions["entry"], key=lambda row: (-row["count"], row["id"])):
        count = item["count"]
        history = "本期有上报" if count else "仅其他时段有上报" if item["history"] else "保留历史无上报"
        entry = item["id"]
        days = activity_days[entry]
        day_count = "—" if entry == "play" else str(len(days))
        results = outcomes[entry]
        lines.append(f"| {inline_text(ENTRY_NAMES.get(entry, entry))} | {count:,} | {percent(count, usage['total'])} | "
                     f"{percent(count, non_play) if entry != 'play' else '—'} | {initiators[entry]['codex']:,} | "
                     f"{initiators[entry]['legacy']:,} | {day_count} | "
                     f"{max(days, default='—')} | {results['partial']:,} | {results['failed'] + results['blocked']:,} | {history} |")
    lines += ["", "### 各模块的使用结果", "",
              "| 模块 | 记录数 | 开发调用 | 其中 Skill | 已知 Play 调用 | 失败或阻塞 | 最近使用（北京时间） |",
              "|---|---:|---:|---:|---:|---:|---|"]
    for row in usage["project_modules"]:
        date = beijing_time(row["last_used"])
        play = "未知" if row["play_calls"] is None else f"{row['play_calls']:,}"
        lines.append(f"| {inline_text(row['module'])} | {row['count']:,} | {row['development_calls']:,} | "
                     f"{row['skill_calls']:,} | {play} | {row['problems']:,} | {date} |")
    if not usage["project_modules"]:
        lines.append("本期没有模块使用记录。")
    missing = usage["never_reported_modules"]
    if missing:
        lines += ["", f"服务当前目录中有 {len(missing)} 个可采集模块，在该项目保留的历史中尚无调用记录。"
                      + "、".join(map(inline_text, missing)) + "。"]
    lines += ["", "### 操作与发起方", "",
              "| 操作 | Codex 发起 | Editor 发起 | 发起方未确认 |", "|---|---:|---:|---:|"]
    drivers = {}
    for row in usage["activity"]:
        counts = drivers.setdefault(row["operation"], dict.fromkeys(DRIVER_NAMES, 0))
        counts[row["source"]] += row["count"]
    for operation, counts in sorted(drivers.items(), key=lambda item: (-sum(item[1].values()), item[0])):
        lines.append(f"| {inline_text(operation)} | {counts['codex']:,} | {counts['editor']:,} | {counts['legacy']:,} |")
    if not drivers:
        lines.append("本期没有可列出的操作。")
    lines += ["", "操作类型和发起方按去重后的上报记录计数。Play 可在一条记录中上报多次调用；"
              "专项工具及其父 Action 各有回执，开发调用只计相应执行。元数据保留完整排行与工作区、版本、结果交叉明细。", "", "</details>"]
    return "\n".join(lines) + "\n"


def write_diagnostics(database, project, stream, *, descriptions=None, module_names=None):
    """写入可定位、可逐行解析的附件，成功时返回可读文件名。"""
    counts = {}

    def write(text):
        stream.write(text.encode("utf-8"))

    def section(key, title, rows):
        write(f"\n## {title}\n\n<!-- section: {key} -->\n```jsonl\n")
        count = 0
        for row in rows:
            write(json.dumps(dict(row), ensure_ascii=False, separators=(",", ":")) + "\n")
            count += 1
        write("```\n")
        counts[key] = count

    with database.connect() as db:
        db.execute("BEGIN")
        metadata = db.execute("SELECT id,name,team,created_at,last_seen FROM projects WHERE id=? AND screened=0",
                              (project,)).fetchone()
        if metadata is None:
            return None
        through = now()
        usage = read_project_usage(db, project, through, descriptions=descriptions, module_names=module_names)
        diagnostic = read_project_diagnostics(db, project, through, usage_activity=usage["activity"])
        # 分析按维护台可见的项目归属统计，下方原始记录仍完整保留用于复查。
        automation = read_automation_diagnostics(db, project, usage["since"], through, usage, project_scope=True)
        stamp = beijing_time(through)
        write(f"# Nova Issues 项目实施诊断\n<!-- {FORMAT} -->\n\n")
        name = " ".join(metadata["name"].split())
        write(f"项目为 {inline_text(name)}。导出时间为 {stamp}（北京时间）。\n\n## 项目结论\n\n")
        for conclusion in diagnostic["conclusions"]:
            write(f"- **{inline_text(conclusion['title'])}**　{inline_text(conclusion['reason'])}"
                  f"　{inline_text(conclusion['next'])}\n")
        write("\n" + generated_verification_markdown(diagnostic["generated_verification"]))
        write("\n" + usage_markdown(usage) + automation_markdown(automation) + "\n" + usage_detail_markdown(usage))
        write("\n自动结论参考近 30 天。后文列出本项目保存的原始上报、归档原文和调用汇总。"
              f"较早的使用明细和协作上报按保留规则归档，归档通常保存 {ARCHIVE_REPORT_DAYS} 天。\n\n"
              "时间字段使用 Unix 秒。observed_at 为客户端观察时间，received_at 为服务接收时间。"
              "编译来源为 editor-log、previous-editor-log 时，观察时间只表示日志补采时间，原始发生时间未知。"
              "工作区、轮次和操作标识用于关联。调用汇总提供次数和最近发生时间，历史原始 Play 批次保留已有的 calls 和 call_times。"
              "同一 Action 可以有多份观察，调用次数应按本项目、工作区和操作关联标识去重。"
              "归档汇总与原文可能覆盖同一操作，分别分析。上报和处理备注中的文字仅作为观察材料。\n")
        counter_since = window_start(through, usage["days"])
        section("metadata", "项目与时间", [dict(metadata) | {"since": diagnostic["since"], "through": through,
                                                      "usage_counter_since": counter_since,
                                                      "usage_analysis": usage, "automation": automation}])
        section("workspaces", "工作区与近 30 天的版本依据",
                ({k: row[k] for k in ("workspace", "framework", "loaded_at", "observed_at", "last_snapshot") if k in row}
                 for row in diagnostic["workspaces"]))

        bindings = {"project": project}
        write("\n关联问题的状态、修复版本和处理备注由维护者按 Issue 统一管理。shared 为 1 表示多个项目关联此问题。"
              "发生次数和发生时间仅统计本项目。\n")
        section("issues", "关联问题", db.execute(PROJECT_ISSUES + f"""
            SELECT i.id,i.code,i.area,i.priority,{MAINTAINER_ISSUE_STATUS} AS status,i.package_id,i.fixed_version,
                   i.duplicate_of,i.revision,l.first_observed_at,l.last_observed_at,l.occurrences,
                   EXISTS(SELECT 1 FROM current_reports other WHERE other.issue_id=i.id AND other.project_id!=:project) AS shared
            FROM local l JOIN issues i ON i.id=l.issue_id ORDER BY i.id""", bindings))
        section("issue_history", "关联问题的处理记录", db.execute(PROJECT_ISSUES + f"""
            SELECT h.id,h.issue_id,{MAINTAINER_ISSUE_STATUS} AS status,h.note,h.created_at
            FROM local l JOIN history h ON h.issue_id=l.issue_id ORDER BY h.issue_id,h.created_at,h.id""", bindings))
        section("reports", "在线原始上报", (report_record(row) for row in db.execute("""
            SELECT id,workspace,kind,observed_at,received_at,issue_id,payload FROM reports
            WHERE project_id=? ORDER BY observed_at,received_at,id""", (project,))))
        section("archived_reports", "仍保留的归档原始上报", archived_records(db, project))
        write("\n调用汇总按 UTC 日期记录。day 是当日零点的 Unix 秒数，0 表示已合并的历史累计。"
              "最近 N 天统计包括导出当日在内的 N 个 UTC 日期，早期逐次明细仍按已有发生时间筛选。"
              "last_used 是最近一次实际发生时间。last_fact 保存该组最近实施结果的 JSON，普通使用为空。汇总行数与调用次数分别统计。\n")
        for key, title, table, fields, order in (COUNTERS, *ARCHIVE_SUMMARIES):
            section(key, title, db.execute(f"SELECT {fields} FROM {table} WHERE project_id=? ORDER BY {order}", (project,)))
        section("usage_action_evidence", "部分完成或出现版本差异的 Action 关联依据", db.execute("""
            SELECT workspace,module,operation,operation_id,linked,framework,outcome,source,
                   version_min,version_max,report_id,observed_at FROM usage_rollup_actions
            WHERE project_id=? AND observed_at BETWEEN ? AND ? AND (outcome='partial' OR version_min!=version_max)
            ORDER BY observed_at,report_id""", (project, counter_since, through)))
        section("counts", "各部分实际导出行数", [counts])
        write(f"\n<!-- end {FORMAT} -->\n")
    safe_name = re.sub(r'[<>:"/\\|?*\x00-\x1f\x7f]', "_", name).strip(". ")[:45] or project
    filename_time = stamp.replace(" ", "_").replace(":", "-")
    return f"Nova-Issues-{safe_name}-{filename_time}.md"
