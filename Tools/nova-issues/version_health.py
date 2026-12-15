"""版本健康只采用发行信息和能定位到 Framework 版本的缺陷。工作区状态另行展示。"""

from collections import defaultdict
import json
from pathlib import Path
import re

import compilation_review
from database import FRAMEWORK_PACKAGE, issue_report_details
from registries import package_version


CHANGELOG = Path(__file__).resolve().parents[2] / "Assets/Framework/CHANGELOG.md"
SECTIONS = {"Added": "新增", "Fixed": "修复", "Changed": "调整", "Breaking": "兼容性变更", "Important": "重要说明"}


def release_notes(path):
    """只读正式版。普通条目取首句，重要说明取标题，避免把公告正文拆成多项功能。"""
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except (OSError, UnicodeError):
        return {}
    releases = {}
    version = section = None
    in_topic = False
    for line in lines:
        if line.startswith("## "):
            match = re.match(r"## \[(\d+\.\d+\.\d+)\]", line)
            version = match[1] if match else None
            section = None
            if version:
                releases[version] = []
        elif line.startswith("### "):
            section = line[4:].strip()
            in_topic = False
        elif version and section in SECTIONS:
            if section == "Important" and line.startswith("#### "):
                title = line[5:]
                in_topic = True
            elif line.startswith("- ") and not in_topic:
                title = line[2:]
            else:
                continue
            title = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", title).replace("**", "").replace("`", "")
            title = title.split("。", 1)[0].strip()
            if title:
                releases[version].append(dict(kind=section, category=SECTIONS[section], title=title))
    return releases


def issue_index(db, now):
    """按项目和实际出错的包版本去重。扩展包、未归因、已处理且无复发依据的记录不作当前缺陷。"""
    result = defaultdict(dict)
    rows = db.execute("""
        SELECT r.project_id,r.payload,r.observed_at,i.id,i.title,i.priority,i.status,i.fixed_version,i.handled_through,
               r.workspace,i.area
        FROM issues i JOIN current_reports r ON r.issue_id=i.id
        WHERE i.duplicate_of IS NULL AND i.status!='duplicate' AND i.package_id=? AND r.kind='issue' AND r.observed_at<=?
          AND (i.status!='closed' OR i.fixed_version!='' OR r.observed_at>i.handled_through)
        """, (FRAMEWORK_PACKAGE, now)).fetchall()
    events = compilation_review.workflows(db, {row[0] for row in rows if row[-1] == "editor-compilation"}, now)
    for project, payload, observed, key, title, priority, status, fixed, handled, workspace, area in rows:
        data = json.loads(payload)
        if area == "editor-compilation":
            review = compilation_review.observation(dict(data=data, project_id=project, workspace=workspace,
                                                         observed_at=observed), events)
            if review and (review["origin"] in compilation_review.LOGS or review["state"] == "recovered"):
                continue
        package, _ = issue_report_details(data)
        if not package or package["id"] != FRAMEWORK_PACKAGE or not package["version"]:
            continue
        version = package["version"]
        seen, target = package_version(version), package_version(fixed)
        fixed_after = seen and target and seen < target
        recurred = handled is not None and observed > handled and (not fixed or (seen and target and seen >= target))
        if status == "closed" and not fixed_after and not recurred:
            continue
        result[project, version][key] = dict(id=key, title=title, priority=priority,
                                             fixed_in=fixed if fixed_after else None)
    return result


def major_fixes(group, configured):
    """只计正式发布区间内的指定版本和本项目已定位修复版的高优先级问题，每版最多一次。"""
    marked = set(configured)
    marked.update(i["fixed_in"] for i in group.get("issues") or [] if i["priority"] in ("P0", "P1") and i["fixed_in"])
    return [v for v in (group["gap"] or {}).get("versions") or [] if v in marked]


def evaluate(version, group, options, major, notes, known_defect):
    """覆盖率描述推行进度，不参与升级建议。升级收益仅取同一仓库确认存在的正式版本。"""
    gap = group["gap"] or {}
    count = group["count"]
    latest = group.get("latest") or gap.get("latest") or (version if count == 0 else None)
    interval = gap.get("versions") or []
    releases = [dict(version=v, changes=notes.get(v), major=v in major) for v in reversed(interval)]
    issues = group.get("issues")
    addressed = [i for i in issues or [] if i["fixed_in"] in interval]
    important = any(note["kind"] == "Important" for release in releases for note in release["changes"] or [])
    risks = []
    if major:
        risks.append("major-fix")
    if gap.get("exceeded"):
        risks.append("version-lag")
    if issues or known_defect:
        risks.append("known-defect")
    if important:
        risks.append("important-update")
    if count is None:
        level, conclusion = "unknown", "版本待核实"
        reason = "缺少可比的正式发布记录，暂时无法判断升级目标。"
    elif major:
        level, conclusion = "high", "尽快升级"
        reason = "有重要修复可用，建议优先验证并升级至 " + latest + "。"
    elif addressed or gap.get("exceeded") or important:
        level, conclusion = "medium", "建议升级"
        why = "已有对应修复" if addressed else "达到版本滞后阈值" if gap.get("exceeded") else "有重要升级说明"
        reason = f"{why}，请核对变更后升级至 {latest}。"
    elif issues or known_defect:
        level, conclusion = "low", "关注已知问题"
        reason = "请核对项目受影响的范围，尚无可确认解决这些问题的正式版本。"
    elif issues is None:
        level, conclusion = "unknown", "版本待核实"
        reason = "本轮缺少版本问题记录，等待下一次完整巡检。"
    else:
        level, conclusion = "healthy", "暂无需升级"
        reason = "已是最新正式版。" if count == 0 else "未达到版本滞后阈值，未发现需要优先安装的修复。"
    current = next((v["current"] for v in options if v["framework"] == version), 0)
    return dict(latest=latest, behind=count, major=major, releases=releases, issues=issues,
                advisory=known_defect.get("reason") if known_defect else None,
                coverage=dict(current=current, total=sum(v["current"] for v in options)),
                level=level, conclusion=conclusion, reason=reason, risks=risks)
