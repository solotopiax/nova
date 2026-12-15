#!/usr/bin/env python3
"""管理当前工作区的制作观测授权。启用后只提交目录编号和阶段结果，不发送检查材料。"""

import argparse
from contextlib import closing
import importlib.util
import json
from pathlib import Path
import re
import sqlite3
import sys
import uuid


def _load_agent():
    """检查工具可以由隔离解释器启动，始终使用脚本同目录的反馈实现。"""
    path = Path(__file__).resolve().with_name("nova_issues_agent.py")
    if path.is_symlink():
        raise ValueError("反馈工具的位置无效")
    spec = importlib.util.spec_from_file_location("nova_issues_agent", path)
    agent = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(agent)
    return agent


agent = _load_agent()
SKILL = "nova-project-development"
CHECKS = {"check-qa.py": "qa", "check-playtest.py": "playtest", "check-delivery-stop.py": "delivery-stop"}
WAIT = 0.025


def _managed(root, catalog, script):
    """核对当前包内脚本。投影还须同时匹配本版锁条目、原件及当前投影的内容摘要。"""
    framework, agents = catalog[:2]
    if Path(__file__).resolve() != agents / "Tools/nova_studio.py":
        return False
    if script.name == "nova_studio_task.py":
        return script == agents / "Tools/nova_studio_task.py"
    source = agents / "Skills" / SKILL
    projection = root / ".agents/skills" / SKILL
    relative = Path("scripts") / script.name
    if script == source / relative:
        return True
    lock_file = root / ".agents/nova-skills.lock.json"
    if script != projection / relative or lock_file.is_symlink():
        return False
    lock = agent.read_json(lock_file)
    entry = lock.get("managed", {}).get(SKILL, {})
    return (lock.get("package") == agent.FRAMEWORK and lock.get("packageVersion") == framework
            and source.resolve() == source and (source / relative).is_file()
            and agent.skill_tree_matches(source, entry.get("sourceHash"))
            and agent.skill_tree_matches(projection, entry.get("targetHash")))


def _existing_folder(root):
    """未启用时不为一次查询或离线检查创建反馈账本。"""
    if not (root / agent.WORKDIR / "agent.sqlite3").is_file():
        return None
    return agent.project_folder(root)


def _queue(script, rows, root, trace, *, task=False, source=None, selection_turn=False):
    """同一任务的一批证据共用短事务。入队后仅唤醒后台发送者，调用者无需等待网络。"""
    try:
        root = agent.nova_project(Path(root or Path.cwd()).resolve())
        folder = _existing_folder(root) if root else None
        if folder is None:
            return False
        # 只打开已初始化的账本，不在未授权项目执行结构迁移。锁竞争直接放弃本次观测。
        with closing(sqlite3.connect((folder / "agent.sqlite3").as_uri() + "?mode=rw",
                                     uri=True, timeout=WAIT)) as db, db:
            db.row_factory = sqlite3.Row
            if not agent.studio_enabled(db):
                return False
            catalog = agent.studio_catalog(root)
            script = Path(script).resolve(strict=True)
            if not catalog or not _managed(root, catalog, script):
                return False
            if source is not None:
                # 原件存放在压缩包中。只认读取成功的唯一精确路径，不采集搜索词或外部同名文件。
                matches = [(item["category"], item["id"]) for item in catalog[2] if source in item["paths"]]
                if len(matches) != 1:
                    return False
                rows = [(*matches[0], "read", "observed", trace)]
            if not rows or (task and script.name != "nova_studio_task.py"):
                return False
            db.execute("BEGIN IMMEDIATE")
            if not agent.studio_enabled(db):
                return False
            if task or selection_turn:
                # 在同一写事务内核对，避免任务已收尾或被清理后仍把新选用算入旧轮次。
                turn = db.execute("SELECT status FROM turns WHERE id=? AND version=?", (trace, catalog[0])).fetchone()
                if not turn:
                    return False
                if selection_turn:
                    # 工具回执也会建轮次。只有实际收到提交的活跃轮次才能关联选用，事后 QA 仍可单独核对。
                    prompt = agent.event_id("workflow", trace, "started", "user-prompt-submit")
                    if (turn["status"] not in ("observing", "awaiting-stop", "awaiting-review")
                            or not agent.has_report(db, (prompt,))):
                        return False
            for category, asset, stage, outcome, invocation in rows:
                if category == "check":
                    allowed = not task and CHECKS.get(script.name) == asset
                else:
                    allowed = task or (script.name == "find-studio.py" and stage in ("read", "select"))
                if not allowed:
                    raise ValueError("调用脚本与制作观测条目不匹配")
                agent.enqueue_studio(db, catalog, category, asset, stage, outcome, trace, invocation)
            wake = agent.state(db, "worker", {}).get("lease", 0) <= agent.now()
        if wake:
            agent.wake(root, folder, timeout=WAIT)
        return True
    except (OSError, ValueError, AttributeError, RuntimeError, TypeError, KeyError, sqlite3.Error):
        # 观测不可用不改变查阅、验收和交付的输出及退出码。
        return False


def record(script, category, asset_id, stage, outcome, *, trace=None, invocation=None, root=None, decision=None):
    """登记一次精确查阅、明确选用或系统检查。同一次交付检查与决定共用事务和关联编号。"""
    selection_turn = stage == "select" and trace is not None
    if selection_turn:
        if not isinstance(trace, str) or not re.fullmatch("[0-9a-f]{32}", trace):
            return False
        # 与 nova_studio_task.prepare 中的首次选卡共用调用号，同轮重试和补交同一品类卡只计一次。
        invocation = uuid.uuid5(uuid.UUID(hex=trace), "0").hex
    else:
        invocation = invocation or uuid.uuid4().hex
    rows = [(category, asset_id, stage, outcome, invocation)]
    if decision is not None:
        if (category, asset_id, stage) != ("check", "delivery-stop", "execute"):
            return False
        rows.append((category, asset_id, "decision", decision, invocation))
    return _queue(script, rows, root, trace or invocation, selection_turn=selection_turn)


def record_source(script, path, *, root=None):
    """根据唯一原件路径在本机查表。路径不存入队列。"""
    return _queue(script, [], root, uuid.uuid4().hex, source=path)


def record_many(script, rows, *, trace, root=None):
    """提交已在本工作区登记的同版本任务；重复回执沿用原始编号。"""
    return _queue(script, rows, root, trace, task=True)


def configure(root, command):
    """显式启用或撤回独立授权，撤回时同时删除本工作区所有未送达制作记录。"""
    root = agent.nova_project(root.resolve())
    if not root:
        raise ValueError("请指定已接入 Nova 的工程")
    if command == "enable":
        catalog = agent.studio_catalog(root)
        if not catalog or Path(__file__).resolve() != catalog[1] / "Tools/nova_studio.py":
            raise ValueError("请从本工程当前已解析的仓库版 Framework 启用制作观测")
        folder = agent.project_folder(root)
    else:
        folder = _existing_folder(root)
        if not (root / agent.WORKDIR / "agent.sqlite3").exists():
            return {"enabled": False, "pending": 0}
    if not folder:
        raise ValueError("本工程的本地反馈目录不可用")
    with agent.ledger(folder) as db:
        if command == "disable":
            db.execute("DELETE FROM state WHERE key=?", (agent.STUDIO_CONSENT,))
            db.execute("DELETE FROM studio_outbox")
        elif command == "enable":
            agent.save(db, agent.STUDIO_CONSENT, agent.state(db, "workspace"))
            agent.studio_ready(root, db, 0)
        result = {"enabled": agent.studio_enabled(db),
                  "pending": db.execute("SELECT count(*) FROM studio_outbox").fetchone()[0]}
    if command == "enable":
        agent.wake(root, folder, timeout=WAIT)
    return result


def main():
    """通过明确命令管理授权。状态只输出本地开关和待发数量，不显示凭据或个人信息。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("enable", "disable", "status"), help="启用、关闭并清空待发记录，或查询本机状态")
    parser.add_argument("--project", type=Path, default=Path.cwd(), help="当前 Unity 工程根目录")
    args = parser.parse_args()
    try:
        print(json.dumps(configure(args.project, args.command)))
        return 0
    except (OSError, ValueError, TypeError, RuntimeError, sqlite3.Error):
        print("无法处理制作观测授权，请核对当前工程、已解析的仓库版 Framework 与本地反馈账本。", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
