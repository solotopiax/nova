"""从当前包或受管投影连接可选的本机反馈工具，核对脚本本身仍可离线使用。"""

import importlib.util
import json
import sys
from pathlib import Path


PACKAGE = "com.solotopia.nova.framework"


def _client(script, root, inputs):
    """只从本工程的已锁定包加载工具。是否已授权、投影和包摘要是否匹配由反馈工具复核。"""
    path = Path(script).resolve()
    if root is None:
        cwd = Path.cwd().resolve()
        root = next((p for p in (cwd, *cwd.parents) if (p / "ProjectSettings/ProjectVersion.txt").is_file()), None)
    if root is None or not (root / "Library/Nova/Issues/agent.sqlite3").is_file():
        return None
    if any(root not in item.resolve().parents for item in inputs):
        return None
    lock = json.loads((root / "Packages/packages-lock.json").read_text(encoding="utf-8-sig"))
    binding = lock["dependencies"][PACKAGE]
    if binding["source"] != "registry":
        return None
    cache = root / "Library/PackageCache"
    if cache.resolve() != cache:
        return None
    matches = []
    for package in cache.glob(PACKAGE + "@*"):
        metadata = package / "package.json"
        if package.is_symlink() or not metadata.is_file() or metadata.is_symlink():
            continue
        manifest = json.loads(metadata.read_text(encoding="utf-8-sig"))
        if manifest.get("name") == PACKAGE and manifest.get("version") == binding["version"]:
            matches.append(package)
    if len(matches) != 1:
        return None
    agents = matches[0] / "Agents"
    relative = Path("nova-project-development/scripts") / path.name
    source = agents / "Skills" / relative
    if path != source:
        if path != root / ".agents/skills" / relative:
            return None
        projection = json.loads((root / ".agents/nova-skills.lock.json").read_text(encoding="utf-8-sig"))
        if projection["package"] != PACKAGE or projection["packageVersion"] != binding["version"]:
            return None
    # Stop 以 Python -I 启动，不向模块搜索路径添加项目目录。
    module_path = agents / "Tools/nova_studio.py"
    if module_path.resolve(strict=True) != module_path:
        return None
    spec = importlib.util.spec_from_file_location("nova_studio", module_path)
    module = importlib.util.module_from_spec(spec)
    previous = sys.dont_write_bytecode
    try:
        sys.dont_write_bytecode = True
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    return module


def observe(script, category=None, asset_id=None, stage=None, outcome=None, *, source=None,
            inputs=(), root=None, trace=None, invocation=None, decision=None, qa_link=None):
    """只传相应条目或检查终态。一次交付的检查和决定共用本次回执，原件路径仅用于本机查表。"""
    client = _client(script, root, inputs)
    if client is None:
        return False
    if source is not None:
        return client.record_source(script, source, root=root)
    options = {"qa_link": qa_link} if qa_link else {}
    return client.record(script, category, asset_id, stage, outcome,
                         root=root, trace=trace, invocation=invocation, decision=decision, **options)
