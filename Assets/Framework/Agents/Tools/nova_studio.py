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
    return (script == projection / relative and (source / relative).is_file()
            and agent.managed_skill_copy(root, framework, source, projection))


def _existing_folder(root):
    """未启用时不为一次查询或离线检查创建反馈账本。"""
    if not (root / agent.WORKDIR / "agent.sqlite3").is_file():
        return None
    return agent.project_folder(root)


def _queue(script, rows, root, trace, *, task=False, source=None, selection_turn=False, qa_link=None,
           pending_rechecks=()):
    """同一任务的一批证据共用短事务。复验缺证只影响本机收尾，不加入发送队列。"""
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
            # 事后 QA 可核对已收尾的任务。新选用只接受同版、已收到提交的活跃轮次。
            if task and not db.execute("SELECT 1 FROM turns WHERE id=? AND version=?", (trace, catalog[0])).fetchone():
                return False
            if selection_turn and not agent.studio_selection_active(db, trace, catalog[0]):
                return False
            if (qa_link and script.name == "check-qa.py" and len(rows) == 1
                    and rows[0][:3] == ("check", "qa", "execute") and rows[0][3] in ("ready", "failed")):
                turn, method = qa_link
                if (agent.studio_selection_active(db, turn, catalog[0])
                        and db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='turn_studio_methods'").fetchone()
                        and db.execute("SELECT 1 FROM turn_studio_methods WHERE turn_id=? AND method=? AND selected=1",
                                       (turn, method)).fetchone()):
                    # 复用已有检查事件，仅替换关联号，不替工作流生成执行、交付或评审结论。
                    trace = turn
            for category, asset, stage, outcome, invocation in rows:
                if category == "check":
                    allowed = not task and CHECKS.get(script.name) == asset
                else:
                    allowed = task or (script.name == "find-studio.py" and stage in ("read", "select"))
                if not allowed:
                    raise ValueError("调用脚本与制作观测条目不匹配")
                added = agent.enqueue_studio(db, catalog, category, asset, stage, outcome, trace, invocation)
                if added and category == "workflow" and (task or selection_turn):
                    agent.remember_studio_progress(db, trace, asset, stage, outcome, invocation)
            if task and pending_rechecks and db.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='turn_studio_methods'").fetchone():
                # 仅在本机仍是清单中最后一次有证的成功时保留待验。旧清单不能覆盖更新的复验或清掉失败。
                db.executemany("""UPDATE turn_studio_methods SET result='pending',milestone=0
                                  WHERE turn_id=? AND method=? AND invocation=? AND result='success'""",
                               [(trace, name, invocation) for name, invocation in pending_rechecks])
            wake = agent.state(db, "worker", {}).get("lease", 0) <= agent.now()
        if wake:
            agent.wake(root, folder, timeout=WAIT)
        return True
    except (OSError, ValueError, AttributeError, RuntimeError, TypeError, KeyError, sqlite3.Error):
        # 观测不可用不改变查阅、验收和交付的输出及退出码。
        return False


def record(script, category, asset_id, stage, outcome, *, trace=None, invocation=None, root=None, decision=None,
           qa_link=None):
    """登记一次精确查阅、明确选用或系统检查。同一次交付检查与决定共用事务和关联编号。"""
    selection_turn = stage == "select" and trace is not None
    if selection_turn:
        if not isinstance(trace, str) or not re.fullmatch("[0-9a-f]{32}", trace):
            return False
        # 与 nova_studio_task.prepare 中的首次选卡共用调用号，同轮重试和补交同一品类卡只计一次。
        invocation = agent.studio_selection_id(trace)
    else:
        invocation = invocation or uuid.uuid4().hex
    rows = [(category, asset_id, stage, outcome, invocation)]
    if decision is not None:
        if (category, asset_id, stage) != ("check", "delivery-stop", "execute"):
            return False
        rows.append((category, asset_id, "decision", decision, invocation))
    return _queue(script, rows, root, trace or invocation, selection_turn=selection_turn, qa_link=qa_link)


def record_source(script, path, *, root=None):
    """根据唯一原件路径在本机查表。路径不存入队列。"""
    return _queue(script, [], root, uuid.uuid4().hex, source=path)


def record_many(script, rows, *, trace, root=None, pending=()):
    """提交同版本任务。待验工作流以最近一次有证的执行编号定位，无首验的范围声明不改变已有结果。"""
    rechecks = {}
    if pending:
        rows = list(rows)
        rechecks = {asset: invocation for category, asset, stage, _, invocation in rows
                    if category == "workflow" and asset in pending and stage in ("execute", "verify")}
    return _queue(script, rows, root, trace, task=True, pending_rechecks=rechecks.items())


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
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='turn_studio_methods'").fetchone():
                db.execute("DELETE FROM turn_studio_methods")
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
