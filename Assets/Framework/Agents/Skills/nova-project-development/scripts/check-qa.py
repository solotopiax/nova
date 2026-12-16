"""按目标构建逐条复核项目已确定的验收条件和 QA 观察。"""

import argparse
import hashlib
import json
import math
import re
import runpy
import stat
import sys
from pathlib import Path, PureWindowsPath


def unique_fields(pairs):
    """拒绝同一对象内重复的字段，防止构建或结果被覆盖。"""
    fields = {}
    for name, value in pairs:
        if name in fields:
            raise ValueError(f"重复字段 {name}")
        fields[name] = value
    return fields


def read_document(path):
    """从显式指定的普通文件读取一个 JSON 对象。"""
    if not stat.S_ISREG(path.stat().st_mode):
        raise ValueError(f"{path} 需要是普通文件")
    document = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_fields)
    if not isinstance(document, dict):
        raise ValueError(f"{path} 的顶层需要 JSON 对象")
    return document


def text_field(row, field):
    """读取必需的非空文本，保留编号及构建号的前导零。"""
    value = row.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} 需要非空文本")
    return value.strip()


def records(document, field):
    """取得可为空的对象列表，分别报告格式错误和没有验收对象。"""
    rows = document.get(field)
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise ValueError(f"{field} 需要 JSON 对象列表")
    return rows


def minutes(row, field):
    """接受有限的非负分钟数，避免把布尔值当作时长。"""
    value = row[field]
    if type(value) not in (int, float) or value < 0 or (isinstance(value, float) and not math.isfinite(value)):
        raise ValueError(f"{field} 需要有限的非负分钟数")
    return value


def requirements_by_id(scope):
    """以冻结的清单决定需要检查的条件、阻断属性与观察窗口。"""
    requirements = {}
    for row in records(scope, "requirements"):
        identifier = text_field(row, "id")
        if identifier in requirements:
            raise ValueError(f"重复的验收条件 {identifier}")
        criterion = text_field(row, "criterion")
        if not isinstance(row.get("blocking"), bool):
            raise ValueError(f"{identifier} 的 blocking 需要 true 或 false")
        requirement = {"id": identifier, "criterion": criterion, "blocking": row["blocking"]}
        if "deliverables" in row:
            requirement["deliverables"] = records(row, "deliverables")
        if "minMinutes" in row:
            duration = minutes(row, "minMinutes")
            if duration == 0:
                raise ValueError(f"{identifier} 的 minMinutes 需要大于零")
            requirement["minMinutes"] = duration
        requirements[identifier] = requirement
    return requirements


def local_file(name, scope_file, results_file):
    """定位结果目录下的普通文件，排除输入清单及别名，缺件时保留路径。"""
    # 两种分隔符按相同规则解析，跨系统接手时仍能识别上级路径。
    relative = PureWindowsPath(name)
    if relative.anchor or not relative.parts or ".." in relative.parts:
        raise ValueError(f"{name} 应为结果所在目录内的相对文件路径")
    target = results_file.parent.joinpath(*relative.parts).resolve()
    if results_file.parent not in target.parents:
        raise ValueError(f"{name} 超出结果所在目录")
    if target in (scope_file, results_file):
        raise ValueError("验收清单和结果文件都不能作为自己的证据")
    try:
        info = target.stat()
    except FileNotFoundError:
        return target, None
    if not stat.S_ISREG(info.st_mode):
        raise ValueError(f"{name} 应指向普通文件")
    if target.samefile(scope_file) or (results_file.exists() and target.samefile(results_file)):
        raise ValueError("验收清单和结果文件都不能作为自己的证据")
    return target, info


def deliverables_by_path(rows, scope_file, results_file):
    """按交付路径核对清单，拒绝重复文件及格式有误的摘要。"""
    files = {}
    identities = set()
    for row in rows:
        name = text_field(row, "path")
        unknown = row.keys() - {"path", "sha256"}
        if unknown:
            raise ValueError(f"{name} 的交付字段不支持 " + "、".join(sorted(unknown)))
        # 一份清单可跨系统移交，统一分隔符，并排除驱动器与备用数据流写法。
        if ":" in name or any(ord(char) < 32 for char in name):
            raise ValueError(f"交付物路径无效 {name}")
        target, info = local_file(name, scope_file, results_file)
        name = PureWindowsPath(name).as_posix()
        identity = target if info is None else (info.st_dev, info.st_ino)
        if name in files or identity in identities:
            raise ValueError(f"重复的交付物 {name}")
        identities.add(identity)
        digest = None
        if "sha256" in row:
            digest = text_field(row, "sha256").lower()
            if not re.fullmatch(r"[0-9a-f]{64}", digest):
                raise ValueError(f"{name} 的 sha256 需要 64 位十六进制摘要")
        files[name] = (target, info, digest)
    return files


def review_deliverables(requirement, check, scope_file, results_file):
    """用同一构建的逐件回报核对承诺，只在声明摘要时读取文件内容。"""
    promised = deliverables_by_path(requirement.get("deliverables", []), scope_file, results_file)
    reported_rows = records(check, "deliverables") if "deliverables" in check else []
    reported = deliverables_by_path(reported_rows, scope_file, results_file)
    unexpected = reported.keys() - promised.keys()
    if unexpected:
        raise ValueError("当前结果回报了范围外的交付物 " + "、".join(sorted(unexpected)))

    findings = []
    for name, (path, info, expected_hash) in promised.items():
        item = {"path": name, "reported": name in reported}
        if expected_hash:
            item["expectedSha256"] = expected_hash
        reported_hash = reported[name][2] if name in reported else None
        if reported_hash:
            item["reportedSha256"] = reported_hash
        if info is None:
            item["status"] = "missing"
        elif not info.st_size:
            item["status"] = "empty"
        elif name not in reported:
            item["status"] = "unreported"
        else:
            item["status"] = "verified"
            if expected_hash or reported_hash:
                # 大型构建文件分段读取，分别与冻结值、交付方记录值核对。
                digest = hashlib.sha256()
                with path.open("rb") as stream:
                    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                        digest.update(chunk)
                item["actualSha256"] = digest.hexdigest()
                if any(value and value != item["actualSha256"] for value in (expected_hash, reported_hash)):
                    item["status"] = "hash_mismatch"
        findings.append(item)
    return findings


def apply_deliverables(item, findings):
    """将缺交并入待验、将已核实的摘要冲突并入失败，保留原观察与原因。"""
    item["deliverables"] = findings
    statuses = {finding["status"] for finding in findings}
    if "hash_mismatch" in statuses:
        item["status"] = "missed"
        reason = "交付文件的 SHA-256 与清单或同版回报不符"
    elif statuses - {"verified"}:
        if item["status"] == "met":
            item["status"] = "pending"
        reason = "交付物仍有缺件、空件或缺同版回报，见逐件结果"
    else:
        return
    item["reason"] = "。".join(filter(None, (item.get("reason"), reason)))


def review_check(requirement, check, scope_file, results_file):
    """保留已观察到的失败，同时独立计算长稳目标还缺多少时长。"""
    verdict = text_field(check, "result")
    if verdict not in ("met", "missed", "pending"):
        raise ValueError("result 只接受 met、missed 或 pending")
    item = dict(requirement, status=verdict)
    reasons = []
    if verdict == "pending":
        reasons.append(text_field(check, "reason"))
    else:
        item["observation"] = text_field(check, "observation")

    name = check.get("evidence")
    if name is not None and not isinstance(name, str):
        raise ValueError("evidence 需要相对路径文本")
    name = (name or "").strip()
    item["evidenceAvailable"] = False
    if name:
        item["evidence"] = name
        _, info = local_file(name, scope_file, results_file)
        item["evidenceAvailable"] = info is not None and info.st_size > 0

    if not item["evidenceAvailable"] and verdict != "pending":
        if verdict == "missed":
            reasons.append("已报告失败，附件待补")
        else:
            reasons.append("观察附件缺失或为空，待接手人复核")
    if "minMinutes" in requirement:
        if "elapsedMinutes" in check:
            elapsed = minutes(check, "elapsedMinutes")
            remaining = max(0, requirement["minMinutes"] - elapsed)
            item.update(elapsedMinutes=elapsed, uncoveredMinutes=remaining)
            if remaining:
                reasons.append(f"观察窗口仍有 {remaining} 分钟未覆盖")
        elif verdict != "pending":
            reasons.append("实际观察时长未知，待补足窗口证据")
    if reasons:
        item["reason"] = "。".join(reasons)
        if verdict == "met":
            item["status"] = "pending"
    return item


def evaluate(scope_file, results_file, expected_build=None, *, association=None):
    """根据范围、同版结果与缺项给出本次阻断项的总体结论。"""
    scope_file = Path(scope_file).resolve()
    results_file = Path(results_file).resolve()
    try:
        scope = read_document(scope_file)
    except FileNotFoundError:
        return {"status": "not_assessed", "reason": f"缺验收清单 {scope_file}"}
    build = text_field(scope, "build")
    report = {"build": build, "status": "not_assessed", "items": []}
    if expected_build is not None and expected_build != build:
        report["reason"] = f"验收清单的构建与指定构建 {expected_build} 不同"
        return report
    requirements = requirements_by_id(scope)
    if not requirements:
        report["reason"] = "本次范围内有 0 条验收条件，需从项目需求确认要验什么"
        return report

    observations = {}
    try:
        results = read_document(results_file)
    except FileNotFoundError:
        report["reason"] = f"缺 QA 结果文件 {results_file}"
        results = {"checks": []}
    else:
        if results_file.samefile(scope_file):
            raise ValueError("验收清单和 QA 结果应为两个独立文件")
    for row in records(results, "checks"):
        identifier = text_field(row, "id")
        if identifier not in requirements:
            raise ValueError(f"本次验收范围没有编号 {identifier}")
        row_build = text_field(row, "build")
        builds = observations.setdefault(identifier, {})
        if row_build in builds:
            raise ValueError(f"{identifier} 在构建 {row_build} 有多份结论")
        builds[row_build] = row

    blocking_statuses = set()
    for identifier, requirement in requirements.items():
        builds = observations.get(identifier, {})
        try:
            if build in builds:
                item = review_check(requirement, builds[build], scope_file, results_file)
            else:
                item = dict(requirement, status="pending", reason="缺当前构建的结果")
                if builds:
                    item["otherBuilds"] = list(builds)
            check = builds.get(build, {})
            if "deliverables" in requirement or "deliverables" in check:
                findings = review_deliverables(requirement, check, scope_file, results_file)
                apply_deliverables(item, findings)
        except (OSError, ValueError, RuntimeError) as error:
            raise ValueError(f"{identifier} 的结果无效，{error}") from error
        report["items"].append(item)
        if requirement["blocking"]:
            blocking_statuses.add(item["status"])

    if "missed" in blocking_statuses:
        report["status"] = "failed"
    elif blocking_statuses == {"met"}:
        report["status"] = "ready"
    elif not blocking_statuses:
        report["reason"] = "清单里只有建议项，未定义可据以放行的阻断条件"
    # 只关联任务本来已绑定的、同版且附证的单一方法。关联失败仍保留普通 QA 结论。
    if association is not None and report["status"] in ("ready", "failed"):
        turn = scope.get("studioTurn")
        links = [row.get("studio") for row in scope["requirements"]]
        if (isinstance(turn, str) and re.fullmatch("[a-f0-9]{32}", turn) and results.get("studioTurn") == turn
                and all(isinstance(link, dict) and link.get("category") == "workflow"
                        and isinstance(link.get("id"), str) and link["id"] == links[0]["id"] for link in links)
                and all(item.get("evidenceAvailable") and item["status"] in ("met", "missed")
                        for item in report["items"])):
            association.append((turn, links[0]["id"]))
    return report


def main():
    """将复核结果输出为 JSON，使用退出码区分已达、未达或待评和输入无效。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scope", type=Path, help="含目标构建和验收条件的项目清单")
    parser.add_argument("results", type=Path, help="按条件编号记录的 QA 观察")
    parser.add_argument("--build", help="接手人实际打开的目标构建号")
    parser.add_argument("--delivery-child", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    try:
        association = []
        report = evaluate(args.scope, args.results, args.build, association=association)
    except (OSError, ValueError, RuntimeError) as error:
        report = {"status": "invalid", "reason": str(error)}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    # 收尾脚本负责自己的结果与请求。内部的 QA 子进程不再记为一次手工核对。
    if not args.delivery_child:
        try:
            helper = Path(__file__).resolve().with_name("studio_observation.py")
            runpy.run_path(str(helper))["observe"](
                __file__, "check", "qa", "execute", report["status"], inputs=(args.scope, args.results),
                qa_link=association[0] if association else None)
        except Exception:
            pass  # 单独复制、未授权或账本暂不可用时仍按原有结果交付。
    return {"ready": 0, "not_assessed": 1, "failed": 1, "invalid": 2}[report["status"]]


if __name__ == "__main__":
    sys.exit(main())
