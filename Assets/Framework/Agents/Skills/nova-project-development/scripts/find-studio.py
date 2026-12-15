"""在随包的游戏制作手册中按词定位条目，或按上游路径查阅离线原文。"""

import argparse
import gzip
import json
import re
import runpy
import sys
import zlib
from pathlib import Path
from typing import NamedTuple


GUIDES = {
    "workflows": ("工作流", "原工作流"),
    "roles": ("岗位", "角色与源文件标识"),
    "templates": ("模板", "用于什么（原文件名）"),
    "genres": ("品类", "品类与源文件标识"),
    "reviews": ("专业评审", "何时用"),
}
DISPLAY_LIMIT = 8
IDENTIFIER = re.compile(r"`([A-Za-z0-9_.-]+)`")
REVIEW_LINK = re.compile(r"\[([A-Z]+(?:-[A-Z0-9]+)+)\]\([^)]*/director-gates/([a-z0-9-]+)\.md\)")


class Entry(NamedTuple):
    """原件标识、实际文件行及该行在手册中显示的各列。"""

    kind: str
    identifier: str
    path: Path
    line: int
    cells: tuple


def _identifier(cell, path, line):
    """只将表中标注的单个原件标识作为条目的精确名称。"""
    names = IDENTIFIER.findall(cell)
    if len(names) != 1:
        raise ValueError(f"{path}:{line} 需要标注唯一的原件名")
    return names[0]


def _read_guide(references, kind):
    """按约定表头读取正式条目与旧名，忽略同页的示范和填写表格。"""
    path = references / f"studio-{kind}.md"
    header = GUIDES[kind][1]
    entries = {}
    aliases = {}
    table = None
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.startswith("|"):
            table = None
            continue
        cells = tuple(cell.strip() for cell in re.split(r"(?<!\\)\|", line.strip().strip("|")))
        first = cells[0]
        if first == header or (kind == "workflows" and first == "兼容旧名"):
            table = first
            width = len(cells)
            continue
        if table is None or re.fullmatch(r"[-:\s]+", first):
            continue
        if len(cells) != width or len(cells) < 2 or not all(cells):
            raise ValueError(f"{path}:{number} 条目与表头列数不符或含空列")
        if kind == "reviews":
            # 各分组的第一列用原件链接标注评审编号。正文提及和填写样例均不登记。
            links = REVIEW_LINK.findall(first)
            if len(links) != 1 or links[0][0].lower() != links[0][1]:
                raise ValueError(f"{path}:{number} 评审编号与原件名不一致")
            name = links[0][0]
        else:
            name = _identifier(first, path, number)
        key = name.casefold()
        if key in entries or key in aliases:
            raise ValueError(f"{path}:{number} 标识重复 {name}")
        if table == header:
            entries[key] = Entry(kind, name, path, number, cells)
        else:
            aliases[key] = _identifier(cells[1], path, number).casefold()
    if not entries:
        raise ValueError(f"{path} 未找到「{header}」表的条目")
    for alias, target in aliases.items():
        if target not in entries:
            raise ValueError(f"{path} 旧名 {alias} 指向的正式条目 {target} 缺失")
    return entries, aliases


def _visible_text(cells):
    """用于比对可见正文，避免链接地址或 Markdown 标记造成误命中。"""
    text = " ".join(cells).replace(r"\|", "|")
    text = re.sub(r"\[([^\]]+)\]\((?:<[^>]+>|[^)]*)\)", r"\1", text)
    return text.replace("`", "").casefold()


def _check_handoffs(references, methods, manual):
    """发布时用当前手册的正式条目验证转交关系。只验证一跳，不递归启动或记录任何方法。"""
    workflows, _ = _read_guide(references, "workflows")
    known = {kind: {entry.identifier for entry in _read_guide(references, kind)[0].values()}
             for kind in GUIDES if kind != "workflows"}
    if set(methods) != set(workflows):
        raise ValueError("制作入口与工作流交接表不一致")
    for name, entry in workflows.items():
        if len(entry.cells) != 6:
            raise ValueError(f"{name} 缺少交接条件或按需参考")
        condition, links = entry.cells[4:]
        destinations = re.findall(r"`([^`]+)`", condition)
        for target in destinations:
            if target not in workflows or target == name or target in manual:
                raise ValueError(f"{name} 的下游须为其他可自然选用的正式工作流：{target}")
        if links == "无需附表":
            continue
        materials = re.findall(r"`([^`]+)`", links)
        if not 1 <= len(materials) <= 3 or len(set(materials)) != len(materials):
            raise ValueError(f"{name} 的按需参考须列出一至三项不同的材料")
        for item in materials:
            kind, _, key = item.partition(":")
            if key not in known.get(kind, ()):
                raise ValueError(f"{name} 引用了未登记的制作材料：{item}")


def _workflow_menu(references):
    """只列可按自然语言选择的方法及其用途，不触发单项查阅或选用。"""
    entries, _ = _read_guide(references, "workflows")
    routes = json.loads((references / "studio-intents.json").read_text(encoding="utf-8"))
    if not isinstance(routes, dict) or not all(isinstance(rows, dict) for rows in routes.values()):
        raise ValueError("制作入口分组损坏")
    if sorted(name for rows in routes.values() for name in rows) != sorted(entries):
        raise ValueError("制作入口与正式手册不一致")
    for group, rows in routes.items():
        print(f"[nova-project-game-{group}]")
        for name, cues in rows.items():
            if cues:
                print(f"{name}  {entries[name].cells[1]}")
    return 0


def _workflow_candidates(query):
    """只复用随包反馈工具中的纯查询函数。不按调用目录或用户输入查找 Python 模块。"""
    script = Path(__file__).resolve()
    skill = script.parents[1]
    if skill.name != "nova-project-development":
        return []
    agents = skill.parents[1]
    if agents.name == ".agents":
        # 投影是发现副本。只在本地锁定的同版缓存中找到唯一、与当前脚本相同的源时加载。
        root = agents.parent
        try:
            package = "com.solotopia.nova.framework"
            lock = json.loads((agents / "nova-skills.lock.json").read_bytes())
            binding = json.loads((root / "Packages/packages-lock.json").read_bytes())["dependencies"][package]
            if (binding["source"] != "registry" or lock["package"] != package or
                    binding["version"] != lock["packageVersion"] or (root / "Packages" / package).exists()):
                return []
            sources = []
            for folder in (root / "Library/PackageCache").glob(package + "@*"):
                if folder.resolve() != folder:
                    continue
                manifest = json.loads((folder / "package.json").read_bytes())
                if manifest.get("name") == package and manifest.get("version") == binding["version"]:
                    sources.append(folder / "Agents")
            if len(sources) != 1:
                return []
            agents = sources[0]
            source = agents / "Skills" / skill.name / "scripts" / script.name
            if source.resolve() != source or source.read_bytes() != script.read_bytes():
                return []
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return []
    tool = agents / "Tools/nova_issues_agent.py"
    if agents.name != "Agents" or not tool.is_file() or tool.resolve() != tool:
        return []
    match = runpy.run_path(str(tool)).get("studio_candidates")
    return [name for _, name in match(agents, query, lookup=True)] if match else []


def _matches(references, query, kind):
    """同时保留精确命中标记，防止把仅有一项结果的关键词检索当成条目查阅。"""
    query = query.strip().casefold()
    if re.fullmatch(r"/[a-z0-9_.-]+", query):
        query = query[1:]
    if not any(char.isalnum() for char in query):
        raise ValueError("请输入中文词或原件名")
    if kind is not None and kind not in GUIDES:
        raise ValueError(f"未知手册类别 {kind}")
    exact = []
    candidates = []
    workflows = {}
    terms = query.split()
    for category in (GUIDES if kind is None else (kind,)):
        entries, aliases = _read_guide(references, category)
        if category == "workflows":
            workflows = entries
        target = aliases.get(query, query)
        if target in entries:
            exact.append(entries[target])
        for entry in entries.values():
            # 后续去向不参与当前目的检索，避免一处提及带出所有上游方法。
            content = _visible_text(entry.cells[:4] if category == "workflows" else entry.cells)
            if all(term in content for term in terms):
                # 工作流的用途在第二列。其他手册的中文名称与原件标识同列。
                first_columns = entry.cells[:2] if category == "workflows" else entry.cells[:1]
                title = _visible_text(first_columns)
                prominent = all(term in title for term in terms)
                candidates.append((prominent, entry))
    if exact:
        return exact, True
    found = [entry for _, entry in sorted(candidates, key=lambda item: item[0], reverse=True)]
    if workflows and not any(prominent for prominent, _ in candidates):
        # 精确 ID、原有名称及用途搜索优先，句意只补充候选，绝不冒充 --select 的精确命中。
        related = [workflows[name] for name in _workflow_candidates(query) if name in workflows]
        found = related + [entry for entry in found if entry not in related]
    return found, False


def find_entries(references, query, kind=None):
    """优先返回精确名称及旧名所指的正式行，其次按可见的名称、用途和内容查词。"""
    return _matches(references, query, kind)[0]


def _observe(*args, **kwargs):
    """只将唯一条目标识或已查到的原件目录键交给本机匹配，离线拷贝无需采集工具。"""
    try:
        helper = Path(__file__).resolve().with_name("studio_observation.py")
        return runpy.run_path(str(helper))["observe"](__file__, *args, **kwargs)
    except Exception:
        return False


def _read_sources(references):
    """仅读取随包资料文件，原文里的命令和配置按普通文本返回。"""
    with gzip.open(references / "studio-sources.json.gz", "rt", encoding="utf-8") as archive:
        document = json.load(archive)
    if not isinstance(document, dict) or document.get("schemaVersion") != 1:
        raise ValueError("原文资料包格式无法识别")
    sources = document.get("sources")
    if not isinstance(sources, dict) or not sources or not all(isinstance(v, str) for v in sources.values()):
        raise ValueError("原文目录或正文无效")
    return sources


def _show_sources(references, path, query):
    """按精确路径输出原始 UTF-8 字节，或按不区分大小写的路径关键词列出匹配项。"""
    sources = _read_sources(references)
    if path is not None:
        if not path or "\\" in path or any(part in ("", ".", "..") for part in path.split("/")):
            raise ValueError("请使用目录中列出的上游相对路径")
        if path not in sources:
            print(f"未收录原文「{path}」。可用 --sources 查找。", file=sys.stderr)
            return 1
        sys.stdout.buffer.write(sources[path].encode("utf-8"))
        _observe(source=path)
        return 0
    terms = query.casefold().split()
    matches = sorted(name for name in sources if all(term in name.casefold() for term in terms))
    if not matches:
        print(f"原文目录中未找到「{query}」。", file=sys.stderr)
        return 1
    for name in matches:
        print(name)
    return 0


def main():
    """定位手册或明确选用一项，不改项目资料。命中、未命中和输入无效分别返回 0、1、2。"""
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", nargs="?", help="中文词或原件名，例如 数值平衡、sprint-plan")
    parser.add_argument("--kind", choices=GUIDES, help="只查指定类别，默认查全部五类")
    parser.add_argument("--select", action="store_true", help="明确选用一项，需同时指定 --kind 和精确原件名或评审编号")
    parser.add_argument("--turn", action="append", help="仅在选用正式编号时关联本轮提交提示提供的 32 位小写十六进制编号")
    original = parser.add_mutually_exclusive_group()
    original.add_argument("--menu", action="store_true", help="按入口只列能自然选用的工作流名称和用途")
    original.add_argument("--sources", nargs="?", const="", metavar="关键词", help="列出原文路径，可按路径关键词筛选")
    original.add_argument("--source", metavar="原路径", help="按完整上游相对路径输出一份原文")
    args = parser.parse_args()
    use_sources = args.source is not None or args.sources is not None
    if (use_sources or args.menu) and (args.kind is not None or args.query is not None or args.select):
        parser.error("用途速查或原文查询请单独使用 --menu、--source 或 --sources")
    if args.select and not args.kind:
        parser.error("选用条目需要用 --kind 指明类别")
    # 不允许多个轮次互相覆盖，避免拼接命令时将选用错误归给最后一个编号。
    if args.turn and (not args.select or len(args.turn) != 1 or not re.fullmatch(r"[0-9a-f]{32}", args.turn[0])):
        parser.error("--turn 仅用于 --select，请仅提供当前轮次的 32 位小写十六进制编号")
    turn = args.turn[0] if args.turn else None
    if not use_sources and not args.menu and args.query is None:
        parser.error("请输入中文词、原件名或原文查询选项")
    references = Path(__file__).resolve().parents[1] / "references"
    try:
        if args.menu:
            return _workflow_menu(references)
        if use_sources:
            return _show_sources(references, args.source, args.sources)
        entries, exact = _matches(references, args.query, args.kind)
    except (OSError, ValueError, EOFError, zlib.error) as error:
        print(f"无法查询手册：{error}", file=sys.stderr)
        return 2
    identified = args.kind is not None and exact and len(entries) == 1
    if args.select and not identified:
        parser.error("只能选用该类别唯一的精确原件名或评审编号，请先查询确认")
    if turn is not None and args.query != entries[0].identifier:
        parser.error("关联轮次请使用手册列出的正式编号，不要使用旧名或命令前缀")
    if not entries:
        print(f"手册中未找到「{args.query}」。可缩短查询词或使用原件名。")
        return 1
    print(f"找到 {len(entries)} 条，显示 {min(len(entries), DISPLAY_LIMIT)} 条。")
    for entry in entries[:DISPLAY_LIMIT]:
        print(f"【{GUIDES[entry.kind][0]}】{entry.identifier}  {entry.path}:{entry.line}")
        if entry.kind == "workflows" and len(entry.cells) == 6:
            print(" | ".join(entry.cells[:4]))
            if identified:
                print(f"何时接下一步　{entry.cells[4]}")
                if entry.cells[5] != "无需附表":
                    print(f"按需参考　{entry.cells[5]}。仅在需要时用 <原名> --kind <类别> 查阅。")
        else:
            print(" | ".join(entry.cells))
    if len(entries) > DISPLAY_LIMIT:
        print("可用更具体的查询词或 --kind 缩小范围。")
    if identified:
        entry = entries[0]
        if args.select:
            print(f"本次选用【{GUIDES[entry.kind][0]}】{entry.identifier}。未修改项目资料。")
        stage, outcome = ("select", "confirmed") if args.select else ("read", "observed")
        _observe(entry.kind[:-1], entry.identifier, stage, outcome, trace=turn)
    return 0


if __name__ == "__main__":
    sys.exit(main())
