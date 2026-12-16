"""从项目已有 QA 条件和同版观察提取制作证据。默认只核对，显式请求后才尝试入队。"""

import argparse
import importlib.util
import json
import re
import sys
import uuid
from pathlib import Path


TOOLS = Path(__file__).resolve().parent
SCRIPTS = TOOLS.parent / "Skills/nova-project-development/scripts"


def _load(path):
    """限定在本包加载核对函数，不运行检查脚本的命令入口，避免重复计次。"""
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


qa = _load(SCRIPTS / "check-qa.py")


def _catalog():
    """只认本包中类别和编号完全匹配的条目，兼容旧名统一到正式编号。"""
    catalog = qa.read_document(TOOLS.parent / "studio-catalog.json")
    return {(row["category"], name): row["id"] for row in catalog["items"]
            for name in (row["id"], *row.get("aliases", []))}


def _material(root, path):
    """项目只交出明确指定的工程内材料，附件继续沿用 QA 的目录边界。"""
    path = (root / path).resolve()
    if root not in path.parents:
        raise ValueError("请使用本工程内的 QA 材料")
    return path


def _check_template(asset, fields, files):
    """按项目预先选定的必填栏核对唯一一份同版回报的结构化模板产物。"""
    if len(files) != 1:
        raise ValueError("模板需绑定一份已核对的填写产物")
    document = qa.read_document(files[0])
    if document.get("template") != asset:
        raise ValueError("填写产物的模板编号与清单不同")
    for name in fields:
        value = qa.text_field(document, name)
        if value.casefold() in {"todo", "tbd", "待填", "待补", "...", "…"} or "〔" in value:
            raise ValueError("模板必填栏尚有占位内容")


def _check_playtest(path, build, asset, status):
    """品类卡关联试玩时再核对记录中的构建、卡片、实际观察和引用的证据。"""
    playtest = _load(SCRIPTS / "check-playtest.py")
    document = qa.read_document(path)
    if document.get("genre") != asset or document.get("build") != build:
        raise ValueError("试玩交接记录的构建或品类卡与本次不同")
    observations = [playtest.check_observation(row, build, path) for row in qa.records(document, "checks")]
    if status not in observations:
        raise ValueError("试玩交接记录缺少与同版结果对应的观察")


def _outcomes(binding, asset, item, check, scope, results, turn, build):
    """只从同版、附证的明确结果提取执行与交付。普通 QA 不推导专业结论。"""
    status = item["status"]
    if status == "pending" or not item["evidenceAvailable"]:
        return []
    category = binding["category"]
    decision = check.get("studioDecision")
    stage = "verify" if binding.get("recheck") else "execute"
    met = status == "met"
    evidence, _ = qa.local_file(item["evidence"], scope, results)
    if category == "review":
        if not binding["applicable"]:
            raise ValueError("不适用的评审不能登记结论")
        if decision is None:
            return []
        if decision not in ("uncertain", "passed" if met else "returned"):
            raise ValueError("评审结论与同版观察不符")
        return [(stage, decision)]
    if category == "workflow":
        outcomes = [(stage, "success" if met else "failed")]
        if decision is not None:
            if not met or decision != "milestone":
                raise ValueError("只有已达的约定里程碑能登记交付")
            outcomes.append(("deliver", "milestone"))
        return outcomes
    if category == "genre":
        if binding["method"] == "playtest":
            _check_playtest(evidence, build, asset, status)
        outcomes = [("execute", binding["method"])]
        if decision is not None:
            if decision != ("validated" if met else "rejected"):
                raise ValueError("品类判断与本次实验或试玩结果不符")
            outcomes.append(("deliver", decision))
        return outcomes
    if not met:
        return []
    files = [qa.local_file(row["path"], scope, results)[0] for row in item["deliverables"]]
    if any(evidence.samefile(file) for file in files):
        raise ValueError("交付文件不能充当自己的接收或核对凭据")
    if category == "template":
        _check_template(asset, binding["fields"], files)
        return [("deliver", "validated")]
    # 只确认此任务在本构建的交接，接收单不证明由不同人员独立复核。
    receipt = qa.read_document(evidence)
    if (receipt.get("accepted") is not True or receipt.get("studioTurn") != turn
            or receipt.get("build") != build or receipt.get("role") != asset
            or receipt.get("id") != item["id"]):
        raise ValueError("职责交付需要接收方对本轮、本版和本项的确认单")
    return [("deliver", "accepted")]


def _plan(binding, requirement):
    """用任务清单建立应评、必需职责与选择范围，结论不能反向增加应评数。"""
    category = binding["category"]
    allowed = {"workflow": {"recheck"}, "review": {"applicable", "required", "recheck"},
               "role": {"required"}, "template": {"fields"}, "genre": {"method"}}
    if category not in allowed or binding.keys() - {"category", "id"} - allowed[category]:
        raise ValueError("制作条目的类别或字段不支持")
    if any(type(binding[key]) is not bool for key in ("required", "recheck", "applicable") if key in binding):
        raise ValueError("required、recheck 和 applicable 只能填 true 或 false")
    if category in ("role", "template") and not requirement.get("deliverables"):
        raise ValueError("职责或模板需在清单中指定交付物")
    if category == "review":
        if "applicable" not in binding:
            raise ValueError("需明确本次评审是否适用")
        if binding.get("required", True):
            return [("required", "applicable" if binding["applicable"] else "not_applicable")]
    elif category == "role" and binding.get("required", True):
        return [("required", "applicable")]
    elif category == "workflow":
        return [("start", "confirmed")]
    elif category == "genre":
        if binding.get("method") not in ("experiment", "playtest"):
            raise ValueError("请指定本次选卡用于 experiment 或 playtest")
        return [("select", "confirmed")]
    elif category == "template":
        fields = binding.get("fields")
        if (not isinstance(fields, list) or not fields
                or any(not isinstance(name, str) or not name.strip() or name == "template" for name in fields)
                or len(set(fields)) != len(fields)):
            raise ValueError("请指定模板要核对的不同必填栏")
    return []


def prepare(root, scope, results=None, *, latest=None):
    """核对现有任务的整批材料。返回值只保留轮次、目录条目、阶段、结果和幂等调用号。"""
    scope = _material(root, scope)
    plan = qa.read_document(scope)
    turn = qa.text_field(plan, "studioTurn")
    if not re.fullmatch("[0-9a-f]{32}", turn):
        raise ValueError("studioTurn 需要本工作区已有的任务编号")
    build = qa.text_field(plan, "build")
    requirements = qa.requirements_by_id(plan)
    checks = {}
    if results is not None:
        results = _material(root, results)
        document = qa.read_document(results)
        if scope.samefile(results) or document.get("studioTurn") != turn:
            raise ValueError("结果需来自独立的同一任务记录")
        for row in qa.records(document, "checks"):
            if qa.text_field(row, "build") == build:
                key = qa.text_field(row, "id")
                if key in checks or key not in requirements:
                    raise ValueError("同版结果编号重复或不在范围内")
                checks[key] = row

    catalog = _catalog()
    rows, attempts = [], {}
    for source in plan["requirements"]:
        if "studio" not in source:
            continue
        binding = source["studio"]
        if not isinstance(binding, dict):
            raise ValueError("studio 需要指定一个制作条目")
        category = qa.text_field(binding, "category")
        asset = catalog.get((category, qa.text_field(binding, "id")))
        if not asset or category != binding["category"]:
            raise ValueError("本版目录没有对应的类别和编号")
        key = qa.text_field(source, "id")
        requirement = requirements[key]
        events = _plan(binding, requirement)
        pair = (category, asset)
        if binding.get("recheck"):
            if not attempts.get(pair):
                raise ValueError("复验需在同一清单中保留有证据的首次结果")
            events = []
        elif pair in attempts:
            raise ValueError("同一条目只能登记一次首次范围，复验请明确标记 recheck")
        check = checks.get(key)
        outcomes = []
        if check is not None:
            item = qa.review_check(requirement, check, scope, results)
            if "deliverables" in requirement or "deliverables" in check:
                qa.apply_deliverables(item, qa.review_deliverables(requirement, check, scope, results))
            outcomes = _outcomes(binding, asset, item, check, scope, results, turn, build)
        # 序号只随已取到的复核结果推进。同一批材料重送不变，不取业务字段或其摘要。
        attempt = attempts.get(pair, 0)
        invocation = uuid.uuid5(uuid.UUID(hex=turn), str(attempt)).hex
        rows.extend((category, asset, stage, outcome, invocation) for stage, outcome in events + outcomes)
        attempts[pair] = attempt + int(bool(outcomes))
        if latest is not None and category in ("workflow", "role", "review"):
            # 复核即使缺证也覆盖上一次的本地建议。缺证本身不生成执行或交付事件。
            if category != "review" or binding["applicable"]:
                latest[pair] = outcomes[-1][1] if outcomes else "pending"
    if not attempts:
        raise ValueError("请在任务清单中明确绑定制作条目")
    return turn, rows


def follow_up(latest):
    """只返回本地接手建议。读取已核对的条目和本版手册，不从候选或反馈状态推断结果。"""
    if not latest:
        return []
    workflows = {}
    if any(category == "workflow" for category, _ in latest):
        try:
            script = SCRIPTS / "find-studio.py"
            references = SCRIPTS.parent / "references"
            guide = references / "studio-workflows.md"
            if script.resolve() == script and guide.resolve() == guide and guide.stat().st_size <= 256 << 10:
                workflows, _ = _load(script)._read_guide(references, "workflows")
        except (OSError, ValueError, ImportError, RuntimeError, AttributeError):
            pass  # 缺少随包手册时仍保留原核对结果。
    tips = {
        "workflow": {"pending": "尚无本次有效结果。先核对同版观察和附件，保留待验项。",
                     "failed": "本项未达标。保留重现步骤与实际结果，修正后复测，暂不交付。",
                     "success": "本项执行达标。需要交付时先核对约定里程碑与接手人确认。",
                     "milestone": "本项里程碑已有确认。若仍有后续目标，再核对衔接条件。"},
        "review": {"pending": "本项尚未取得评审结论。", "uncertain": "先补齐评审依据。",
                   "returned": "保留退回原因，修正后交回复评。", "passed": "本项通过，其他应评项分别核对。"},
        "role": {"pending": "核对交付件和接收方同版确认单。", "accepted": "本项交接有据，独立复核另验。"}}
    advice = []
    for (category, asset), result in latest.items():
        row = dict(category=category, id=asset, result=result, advice=tips[category][result])
        entry = workflows.get(asset) if category == "workflow" else None
        if entry and len(entry.cells) == 6:
            if result == "pending":
                row["acceptance"] = entry.cells[3]
            else:
                row["conditions"] = entry.cells[4]
        advice.append(row)
    return advice


def main():
    """显式记录时才加载传输模块。监测不可用不改变核对结果，也不阻塞 QA。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scope", type=Path, help="现有项目验收清单")
    parser.add_argument("results", nargs="?", type=Path, help="同一任务的 QA 结果，可在确定范围时省略")
    parser.add_argument("--project", type=Path, default=Path.cwd(), help="工程根目录")
    parser.add_argument("--record", action="store_true", help="已授权且任务匹配时将枚举结果交给本机队列")
    args = parser.parse_args()
    try:
        root = args.project.resolve()
        latest = {}
        turn, rows = prepare(root, args.scope, args.results, latest=latest)
    except (OSError, ValueError, RuntimeError, KeyError, TypeError) as error:
        print(f"无法核对制作条目，{error}", file=sys.stderr)
        return 2
    state = "preview"
    if args.record:
        state = "skipped"
        try:
            pending = {asset for (category, asset), outcome in latest.items()
                       if category == "workflow" and outcome == "pending"}
            if rows and _load(TOOLS / "nova_studio.py").record_many(
                    __file__, rows, trace=turn, root=root, pending=pending):
                state = "recorded"
        except Exception:
            # 即使旧包缺模块或本地账本不可用，也只跳过观测，禁止把错误详情带入队列。
            pass
    print(json.dumps({"status": state, "events": [row[:4] for row in rows],
                      "followUp": follow_up(latest)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
