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


def _workflow_index(references):
    """按当前手册核对归属。入口目录名只接受已登记的分组，不能由查询词指定路径。"""
    entries, _ = _read_guide(references, "workflows")
    routes = json.loads((references / "studio-intents.json").read_text(encoding="utf-8"))
    if not isinstance(routes, dict) or not all(
            re.fullmatch(r"[a-z][a-z0-9-]{0,52}", group) and isinstance(rows, dict)
            for group, rows in routes.items()):
        raise ValueError("制作入口分组损坏")
    if sorted(name for rows in routes.values() for name in rows) != sorted(entries):
        raise ValueError("制作入口与正式手册不一致")
    return entries, routes


def _workflow_skill(references, name):
    """显式选用时可一并读取对应的完整入口，旧查询的输出保持不变。"""
    _, routes = _workflow_index(references)
    group = next(group for group, rows in routes.items() if name in rows)
    skill = "nova-project-game-" + group
    path = references.parents[1] / skill / "SKILL.md"
    if path.resolve() != path or not path.is_file() or path.stat().st_size > 65536:
        raise ValueError("制作入口缺失、指向其他目录或过大")
    body = path.read_text(encoding="utf-8")
    if not body.startswith(f"---\nname: {skill}\n"):
        raise ValueError("制作入口与当前手册不符")
    return body


def _section(path, heading):
    """读取当前包的完整 Markdown 小节，不用固定行号，也不把后面的章节一起返回。"""
    if path.resolve() != path or not path.is_file() or path.stat().st_size > 512 << 10:
        raise ValueError(f"无法读取当前包的 {path.name}")
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    matches = [i for i, line in enumerate(lines) if line.rstrip() == heading]
    if len(matches) != 1:
        raise ValueError(f"{path.name} 中缺少唯一标题 {heading}")
    start = matches[0]
    level = heading.index(" ")
    end = next((i for i in range(start + 1, len(lines))
                if re.match(r"^#{1,%d}\s" % level, lines[i])), len(lines))
    if not any(line.strip() for line in lines[start + 1:end]):
        raise ValueError(f"{path.name} 的 {heading} 没有正文")
    return "\n".join(lines[start:end]).rstrip()


def _workflow_menu(references, groups, *, with_basics=False, visible=None):
    """只列可按自然语言选择的方法及其用途，不触发单项查阅或选用。"""
    if with_basics:
        agents = _source_agents()
        if not agents:
            raise ValueError("请从当前已解析的 Framework 包运行 --menu --with-basics")
        # 受管副本的文档链接可能被调整。共同说明、意图表和手册统一取同一份包内原件。
        references = agents / "Skills/nova-project-development/references"
        for filename in ("studio-intents.json", "studio-workflows.md"):
            if (references / filename).resolve() != references / filename:
                raise ValueError("请核对当前包的制作手册位置")
    entries, routes = _workflow_index(references)
    # 可并排对照有歧义的入口。分组名称只用来查当前目录，全部核实后才输出。
    selected = dict.fromkeys(g.removeprefix("nova-project-game-") for g in groups)
    if selected.keys() - routes.keys():
        raise ValueError("未知制作入口，可用分组短名或完整技能名。单独使用 --menu 查看全部入口")
    if visible is not None:
        if selected.keys() - visible:
            raise ValueError("指定的制作入口在当前工程不可用，请核对技能登记和同步状态")
        if not selected:
            selected = {group: None for group in routes if group in visible}
        if not selected:
            raise ValueError("当前工程没有可用的制作入口")
    if with_basics:
        docs = agents.parent / "Docs"
        start = _section(docs / "START_HERE.md", "## 日常研发的共同入口")
        rules = _section(docs / "Onboarding/DEVELOPMENT_CONSTRAINTS.md", "### 日常研发的最小原则")
        print(start, rules,
              "先看这次要交付什么。只查现成结果、整理格式或照给定值操作时，直接处理。"
              "需要判断时，即使没有候选，也按下表选最贴近目标的用途。候选只说中了背景就换掉。"
              "例如，已估过工时还要安排先后就选排期，已经排好只要重排序号就跳过。"
              "本组都不合适时再用 --menu 看全部。选定后按提示单独读取方法。",
              "## 制作方法速查（只列用途，未选用）", sep="\n\n")
    for group in selected or routes:
        print(f"[nova-project-game-{group}]")
        for name, cues in routes[group].items():
            if cues:
                print(f"{name}  {entries[name].cells[1]}")
    return 0


def _source_agents():
    """定位本脚本的包内来源。只认脚本所在的包或当前工作区锁定且脚本一致的唯一副本。"""
    script = Path(__file__).resolve()
    skill = script.parents[1]
    if skill.name != "nova-project-development":
        return None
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
                return None
            sources = []
            for folder in (root / "Library/PackageCache").glob(package + "@*"):
                if folder.resolve() != folder:
                    continue
                manifest = json.loads((folder / "package.json").read_bytes())
                if manifest.get("name") == package and manifest.get("version") == binding["version"]:
                    sources.append(folder / "Agents")
            if len(sources) != 1:
                return None
            agents = sources[0]
            source = agents / "Skills" / skill.name / "scripts" / script.name
            if source.resolve() != source or source.read_bytes() != script.read_bytes():
                return None
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return None
    return agents if agents.name == "Agents" and agents.resolve() == agents else None


def _workflow_search(query, *, offer_directions=False):
    """只加载一次随包的纯查询函数。分组提示单独返回，不能计入检索结果。"""
    agents = _source_agents()
    if not agents:
        return [], ""
    tool = agents / "Tools/nova_issues_agent.py"
    if not tool.is_file() or tool.resolve() != tool:
        return [], ""
    tools = runpy.run_path(str(tool))
    match = tools.get("studio_candidates")
    names = [name for _, name in match(agents, query, lookup=True)] if match else []
    directions = tools.get("studio_search_directions")
    if offer_directions and not names and directions:
        return [], directions(agents, query)
    return names, ""


def _matches(references, query, kind, *, offer_directions=False):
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
        return exact, True, ""
    found = [entry for _, entry in sorted(candidates, key=lambda item: item[0], reverse=True)]
    directions = ""
    if workflows and not any(prominent for prominent, _ in candidates):
        # 精确 ID、原有名称及用途搜索优先，句意只补充候选，绝不冒充 --select 的精确命中。
        names, directions = _workflow_search(query, offer_directions=offer_directions and not found)
        related = [workflows[name] for name in names if name in workflows]
        found = related + [entry for entry in found if entry not in related]
    return found, False, directions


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


def _show_sources(references, path, query, *, visible_workflows=None):
    """按精确路径输出原始 UTF-8 字节，或按不区分大小写的路径关键词列出匹配项。"""
    sources = _read_sources(references)
    if visible_workflows is not None:
        # 部分入口可用时只能证明已登记材料的归属，不按路径子串猜测原文属于哪个工作流。
        agents = _source_agents()
        if not agents:
            raise ValueError("无法确认当前包的制作原文目录")
        catalog = agents / "studio-catalog.json"
        if catalog.resolve() != catalog:
            raise ValueError("制作原文目录的来源不明")
        records = json.loads(catalog.read_bytes())["items"]
        allowed = {name for row in records if row["category"] != "workflow" or row["id"] in visible_workflows
                   for name in row["paths"]}
        sources = {name: content for name, content in sources.items() if name in allowed}
        if path is not None and path not in sources:
            raise ValueError("当前工程无法核实这份原文的可用入口")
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


def _project_scope(references):
    """仅在使用受管技能的工程复核当前来源。独立手册和开发仓保留原有离线查询。"""
    script = Path(__file__).resolve()
    cwd = Path.cwd().resolve()
    # 优先认调用方。工程标记丢失时不能跳到 file: 包所在的开发仓，或放宽成独立手册。
    root = None
    for parent in (cwd, *cwd.parents, *script.parents):
        if (parent / "ProjectSettings/ProjectVersion.txt").is_file():
            root = parent
            break
        if ((parent / "Packages/manifest.json").is_file()
                or any((parent / ".agents" / filename).exists() or (parent / ".agents" / filename).is_symlink()
                       for filename in ("nova-skills.lock.json", "nova-skills.transaction.json", ".nova-skills-staging"))):
            raise ValueError("工程标记不完整，请核对当前项目根目录")
    if root is None:
        if script.parents[3].name == ".agents":
            raise ValueError("无法确认手册副本所属的工程")
        return references, None, None
    agents = _source_agents()
    owner = script.parents[3]
    if owner.name == ".agents" and root != owner.parent:
        raise ValueError("当前工程与手册副本不属于同一工作区")
    if agents == root / "Assets/Framework/Agents" and (root / ".nova/WORKFLOW.md").is_file():
        return references, None, None
    state = root / ".agents/nova-skills.lock.json"
    pending = root / ".agents/nova-skills.transaction.json"
    staging = root / ".agents/.nova-skills-staging"
    if any(path.exists() or path.is_symlink() for path in (pending, staging)):
        raise ValueError("当前工程的技能同步尚未完成")
    if not agents:
        if owner.name == ".agents" or state.exists() or state.is_symlink():
            raise ValueError("未能确认当前工程的手册来源")
        return references, None, None
    tool = agents / "Tools/nova_skills.py"
    # 未分发目录、同步器和登记的旧独立手册沿用只读模式。损坏的管理文件不能降为旧模式。
    if not any(p.exists() or p.is_symlink() for p in (tool, agents / "catalog.json", state)):
        return references, None, None
    if tool.resolve() != tool or not tool.is_file():
        raise ValueError("当前包缺少技能校验工具")
    try:
        # 使用当前包的纯文件校验器，不读取观测模块、授权或账本。
        checked = runpy.run_path(str(tool))["verified_studio_entries"](root, agents)
    except (OSError, RuntimeError, ValueError, KeyError, AttributeError, TypeError, SyntaxError) as error:
        raise ValueError("当前工程的制作手册未通过校验，请核对包来源和技能同步状态") from error
    # 已验证投影须按其自身位置读取改写后的链接，确保回显与调用入口一致。
    _, routes = _workflow_index(references)
    groups = {group for group in routes if "nova-project-game-" + group in checked}
    if not groups:
        raise ValueError("当前工程没有可用的制作入口")
    methods = {method for group in groups for method in routes[group]}
    return references, groups, methods if groups != routes.keys() else None


def main():
    """定位手册或明确选用一项，不改项目资料。命中、未命中和输入无效分别返回 0、1、2。"""
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", nargs="?", help="中文词或原件名，例如 数值平衡、sprint-plan")
    parser.add_argument("--kind", choices=GUIDES, help="只查指定类别，默认查全部五类")
    parser.add_argument("--select", action="store_true", help="明确选用一项，需同时指定 --kind 和精确原件名或评审编号")
    parser.add_argument("--with-skill", action="store_true", help="选用工作流时一并读取所属制作入口的完整说明")
    parser.add_argument("--local-only", action="store_true", help="本地速查用途或选用工作流，不连接制作观测工具或读写其账本")
    parser.add_argument("--with-basics", action="store_true", help="速查时一并读取当前包的共同入口与最小原则")
    parser.add_argument("--turn", action="append", help="仅在选用正式编号时关联本轮提交提示提供的 32 位小写十六进制编号")
    original = parser.add_mutually_exclusive_group()
    original.add_argument("--menu", nargs="*", metavar="入口", help="速查方法用途，可选一个或多个入口，如 qa-testing playtest-ux")
    original.add_argument("--sources", nargs="?", const="", metavar="关键词", help="列出原文路径，可按路径关键词筛选")
    original.add_argument("--source", metavar="原路径", help="按完整上游相对路径输出一份原文")
    args = parser.parse_args()
    use_sources = args.source is not None or args.sources is not None
    if (use_sources or args.menu is not None) and (args.kind is not None or args.query is not None or args.select):
        parser.error("用途速查或原文查询请单独使用 --menu、--source 或 --sources")
    if args.select and not args.kind:
        parser.error("选用条目需要用 --kind 指明类别")
    if args.with_skill and (not args.select or args.kind != "workflows"):
        parser.error("--with-skill 仅用于明确选用工作流")
    # 速查本身只读，允许保留提交提示给出的本地选项。其他查询仍不能冒充只读选用。
    if args.local_only and args.menu is None and (not args.select or args.kind != "workflows"):
        parser.error("--local-only 仅用于 --menu 或明确选用工作流")
    if args.with_basics and args.menu is None:
        parser.error("--with-basics 仅用于 --menu，不与选用混用")
    # 不允许多个轮次互相覆盖，避免拼接命令时将选用错误归给最后一个编号。
    if args.turn and (not args.select or len(args.turn) != 1 or not re.fullmatch(r"[0-9a-f]{32}", args.turn[0])):
        parser.error("--turn 仅用于 --select，请仅提供当前轮次的 32 位小写十六进制编号")
    turn = args.turn[0] if args.turn else None
    if not use_sources and args.menu is None and args.query is None:
        parser.error("请输入中文词、原件名或原文查询选项")
    references = Path(__file__).resolve().parents[1] / "references"
    try:
        references, groups, methods = _project_scope(references)
        if args.menu is not None:
            return _workflow_menu(references, args.menu, with_basics=args.with_basics, visible=groups)
        if use_sources:
            return _show_sources(references, args.source, args.sources, visible_workflows=methods)
        if args.local_only:
            # 只查正式编号。即使拼错，也不加载自然语言匹配器或任何观测模块。
            workflows, _ = _read_guide(references, "workflows")
            if args.query not in workflows:
                parser.error("本地选用请使用正式工作流编号")
            entries, exact = [workflows[args.query]], True
        else:
            entries, exact, directions = _matches(references, args.query, args.kind, offer_directions=not args.select)
        if methods is not None:
            available = [entry for entry in entries if entry.kind != "workflows" or entry.identifier in methods]
            if entries and not available:
                raise ValueError("该工作流在当前工程没有可用入口，请核对技能登记和同步状态")
            entries = available
            directions = ""
    except (OSError, ValueError, EOFError, zlib.error, KeyError, TypeError, AttributeError, RuntimeError) as error:
        print(f"无法查询手册：{error}", file=sys.stderr)
        return 2
    identified = args.kind is not None and exact and len(entries) == 1
    if args.select and not identified:
        parser.error("只能选用该类别唯一的精确原件名或评审编号，请先查询确认")
    if turn is not None and args.query != entries[0].identifier:
        parser.error("关联轮次请使用手册列出的正式编号，不要使用旧名或命令前缀")
    if not entries:
        if directions:
            print("手册中未找到匹配条目。需要制作判断时，用 --menu 后接一个或多个分组短名查用途。"
                  "方向不清时用 --menu 看全部。仅供查找，未选用。")
            print(directions)
        else:
            print(f"手册中未找到「{args.query}」。可缩短查询词或使用原件名。")
        return 1
    if args.with_skill:
        try:
            print(_workflow_skill(references, entries[0].identifier))
        except (OSError, ValueError, RuntimeError) as error:
            print(f"无法一并读取制作入口：{error}", file=sys.stderr)
            return 2
    print(f"找到 {len(entries)} 条，显示 {min(len(entries), DISPLAY_LIMIT)} 条。")
    for entry in entries[:DISPLAY_LIMIT]:
        print(f"【{GUIDES[entry.kind][0]}】{entry.identifier}  {entry.path}:{entry.line}")
        if entry.kind == "workflows" and len(entry.cells) == 6:
            if args.select:
                print(f"本轮目标　{entry.cells[1]}")
                print(f"执行步骤　{entry.cells[2]}")
                print(f"交付与验收　{entry.cells[3]}")
                print("收尾按已有证据区分已做、未验和受阻。只给方案时不要求实测，条件满足且属于本轮目标才接下一步。")
            else:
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
        if args.local_only:
            # 工作区只用于核实可用入口。不加载观测模块，不打开数据库。
            print("仅在本地选用，未登记制作观测。")
            return 0
        stage, outcome = ("select", "confirmed") if args.select else ("read", "observed")
        _observe(entry.kind[:-1], entry.identifier, stage, outcome, trace=turn)
    return 0


if __name__ == "__main__":
    # 宿主按 UTF-8 读取管道并核对完整中文正文。只配置独立命令，避免改变导入方的输出。
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors=stream.errors)
    sys.exit(main())
