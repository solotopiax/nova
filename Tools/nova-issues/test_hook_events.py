"""在临时消费项目逐项执行分发的独立脚本。使用未过期的本地工作租约，禁止启动联网发送进程。"""

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch


TOOLS = Path(__file__).resolve().parents[2] / "Assets/Framework/Agents/Tools"
with patch.object(sys, "path", [str(TOOLS), *sys.path]):
    import nova_issues_agent as agent
    from nova_hook_bundle import hook_scripts


class HookEventsTest(unittest.TestCase):
    def setUp(self):
        """只复制目标技能和非执行数据，不在钩子旁提供可动态加载的框架实现。"""
        temp = tempfile.TemporaryDirectory(prefix="nova hook 事件 ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        settings = self.root / "ProjectSettings"
        settings.mkdir()
        (settings / "ProjectVersion.txt").write_text("m_EditorVersion: 6000.4.2f1")
        package = self.root / "Packages" / agent.FRAMEWORK
        self.agents = package / "Agents"
        self.agents.mkdir(parents=True)
        (package / "package.json").write_text(json.dumps({"name": agent.FRAMEWORK, "version": "1.0.0"}))
        self.data = self.agents / "hook-guidance.json"
        shutil.copyfile(TOOLS.parent / self.data.name, self.data)
        for skill in json.loads(self.data.read_bytes())["entries"]:
            guide = self.agents / "Skills" / skill / "SKILL.md"
            guide.parent.mkdir(parents=True)
            shutil.copyfile(TOOLS.parent / "Skills" / skill / "SKILL.md", guide)
        self.folder = agent.project_folder(self.root)
        with agent.ledger(self.folder) as db:
            agent.save(db, "worker", {"lease": int(time.time()) + 600, "id": "test"})
        self.scripts = {}
        for name, body in hook_scripts((TOOLS / "nova_issues_agent.py").read_bytes()).items():
            path = self.folder / f"nova_issues_agent-{hashlib.sha256(body).hexdigest()}.py"
            path.write_bytes(body)
            self.scripts[name] = path
        self.assertEqual(len(set(self.scripts.values())), 6)

    def invoke(self, name, turn="one", **extra):
        """按 Unity 生成的命令调用，模拟宿主传入事件，直接核对返回给宿主的 JSON。"""
        mcp = name == "UnityMcp"
        event = {"cwd": str(self.root), "session_id": "test-session", "turn_id": turn,
                 "hook_event_name": "PostToolUse" if mcp else name, **extra}
        run = subprocess.run([sys.executable, "-B", str(self.scripts[name]), "mcp-usage" if mcp else "hook"],
                             input=json.dumps(event), capture_output=True, text=True, cwd=self.root, timeout=5)
        self.assertEqual((run.returncode, run.stderr), (0, ""))
        return json.loads(run.stdout)

    def test_generated_events_share_turn_without_sharing_permissions(self):
        self.invoke("SessionStart")
        output = self.invoke("UserPromptSubmit", prompt="帮我导表")
        self.assertIn("表源与导出范围", output["hookSpecificOutput"]["additionalContext"])
        self.invoke("UnityMcp", tool_input={}, tool_name="mcp__unityMCP__read_console",
                    tool_use_id="console", tool_response={"success": True})
        action = "nova.project.table.export"
        for phase in ("execute", "verify"):
            args = {"action_id": action, "operation": phase}
            data = {"recovery_token": "nova-action-operation-v1:" + "c"*32} if phase == "execute" else {"operation_id": "c"*32}
            self.invoke("PostToolUse", tool_name="nova_project_action", tool_input=args, tool_use_id=phase,
                        tool_response={"data": args | {"payload": data, "status": "success"}})
        self.assertEqual(self.invoke("Stop", last_assistant_message="导表已完成并验证通过。"), {})
        self.invoke("UserPromptSubmit", "two", prompt="请求内容不应上报")
        self.invoke("Interrupt", "two")
        self.invoke("UserPromptSubmit", "three", prompt="帮我导表")
        self.assertEqual(self.invoke("Stop", "three", last_assistant_message="导表已完成")["decision"], "block")
        self.assertEqual(self.invoke("Stop", "three", last_assistant_message="尚未执行", stop_hook_active=True), {})
        self.assertEqual(self.invoke("SessionStart", "other", hook_event_name="UserPromptSubmit", prompt="帮我导表"), {})
        with agent.ledger(self.folder) as db:
            states = dict(db.execute("SELECT id,status FROM turns"))
            self.assertEqual(len(states), 3)
            self.assertEqual(states[agent.event_id("test-session", "one")], "execution-observed")
            self.assertEqual(states[agent.event_id("test-session", "two")], "interrupted")
            reports = [row[0] for row in db.execute("SELECT payload FROM outbox")]
            self.assertNotIn("请求内容不应上报", str(reports))
            self.assertTrue(any("unity-mcp.read_console" in value for value in reports))
            self.assertTrue(any("hook_activity" in value for value in reports))

    def test_new_phrases_only_suggest_installed_skills_without_creating_write_targets(self):
        doc = json.loads(self.data.read_bytes())
        rows = list(doc["entries"].values())
        for row in rows:
            row["phrases"] = ["查询新入口"]
        rows[0]["checks"] = ["--unsafe"]
        self.data.write_text(json.dumps(doc))
        context = self.invoke("UserPromptSubmit", prompt="查询新入口")["hookSpecificOutput"]["additionalContext"]
        self.assertNotIn("--unsafe", context)
        self.assertNotIn("nova-project-export-tables", context)
        self.assertEqual(context.count("nova-project-"), 3)
        with agent.ledger(self.folder) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM turn_execution_targets").fetchone()[0], 0)
        self.assertEqual(self.invoke("Stop", last_assistant_message="已给出建议。"), {})
        for i, prompt in enumerate(("不要查询新入口", "如何查询新入口", "翻译导出数据表", "修改一个普通业务函数")):
            reply = self.invoke("UserPromptSubmit", str(i), prompt=prompt)
            self.assertNotIn("本轮已识别的入口", reply["hookSpecificOutput"]["additionalContext"])

    def test_suggestion_alone_cannot_turn_shell_activity_into_a_required_delivery_or_an_issue(self):
        doc = json.loads(self.data.read_bytes())
        doc["entries"]["nova-project-export-tables"]["phrases"].append("查看示例")
        self.data.write_text(json.dumps(doc))
        output = self.invoke("UserPromptSubmit", prompt="查看示例")
        self.assertIn("表源与导出范围", output["hookSpecificOutput"]["additionalContext"])
        self.invoke("PostToolUse", tool_name="exec_command", tool_use_id="example",
                    tool_input={"cmd": "python3 export_luban_tables.py"}, tool_response={"exit_code": 0})
        self.assertEqual(self.invoke("Stop", last_assistant_message="数据表已导出并验证通过。"), {})
        with agent.ledger(self.folder) as db:
            self.assertEqual(db.execute("SELECT status FROM turns").fetchone()[0], "not-assessed")
            self.assertEqual(db.execute("SELECT count(*) FROM outbox WHERE json_extract(payload,'$.kind')='issue'").fetchone()[0], 0)
