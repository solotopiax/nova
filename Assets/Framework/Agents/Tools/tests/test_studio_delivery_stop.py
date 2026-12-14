"""验证按会话启用的交付检查，以及 Codex 实际注册的本机命令。"""

import importlib.util
import json
import os
import runpy
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[2] / "Skills/nova-project-development/scripts/check-delivery-stop.py"


class StudioDeliveryStopTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.project = Path(self.temporary.name) / "成员's 工程"
        self.project.mkdir()
        self.session = "test-thread-1"
        self.manifest = self.project / "Library/Nova/Studio" / (self.session + ".json")
        group = subprocess.check_output([sys.executable, "-B", str(SCRIPT), "--project", str(self.project), "--group"])
        self.handler = json.loads(group)["hooks"][0]

    def write(self, path, document):
        """只在本用例工程中准备清单及观察。"""
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(document), encoding="utf-8")

    def register_delivery(self, **overrides):
        """模拟项目成员只为当前对话指定验收范围和目标版。"""
        self.write(self.manifest, dict({"scope": "QA/scope.json", "results": "QA/results.json", "build": "r2"},
                                       **overrides))

    def prepare_qa(self, build="r2"):
        """建立一个阻断条件，要求同版结果提交回放文件。"""
        files = [{"path": "回放.txt"}]
        self.write(self.project / "QA/scope.json", {
            "build": "r2", "requirements": [{"id": "R1", "criterion": "可从首关返回", "blocking": True,
                                             "deliverables": files}],
        })
        self.write(self.project / "QA/results.json", {"checks": [{
            "id": "R1", "build": build, "result": "met", "observation": "已回到大厅",
            "evidence": "session.log", "deliverables": files,
        }]})
        (self.project / "QA/session.log").write_text("test-only", encoding="utf-8")

    def stop(self, **overrides):
        """按生成的宿主命令传入事件，核对回执可作为 Codex 的 JSON 输出。"""
        event = {"hook_event_name": "Stop", "session_id": self.session, "cwd": str(self.project),
                 "stop_hook_active": False}
        event.update(overrides)
        if os.name == "nt":
            args = ["powershell.exe", "-NoProfile", "-Command", self.handler["commandWindows"]]
        else:
            args = ["/bin/sh", "-c", self.handler["command"]]
        output = subprocess.check_output(args, cwd=self.project, input=json.dumps(event).encode("utf-8"))
        return json.loads(output)

    def prepare_observation(self):
        """在临时项目安装真实查询和核对脚本，只运行本地入队，不启动外部发送者。"""
        agents = SCRIPT.parents[3]
        info = json.loads((agents.parent / "package.json").read_text(encoding="utf-8"))
        name, version = info["name"], info["version"]
        package = self.project / "Library/PackageCache" / f"{name}@{version}"
        self.write(self.project / "Packages/manifest.json", {"dependencies": {name: version}})
        self.write(self.project / "Packages/packages-lock.json",
                   {"dependencies": {name: {"source": "registry", "version": version}}})
        self.write(package / "package.json", info)
        (self.project / "ProjectSettings").mkdir()
        (self.project / "ProjectSettings/ProjectVersion.txt").touch()
        target = package / "Agents"
        (target / "Tools").mkdir(parents=True)
        for path in ("studio-catalog.json", "studio-events.json", "Tools/nova_studio.py", "Tools/nova_issues_agent.py"):
            shutil.copyfile(agents / path, target / path)
        skill = target / "Skills/nova-project-development"
        shutil.copytree(SCRIPT.parents[1], skill)
        self.scripts = skill / "scripts"
        spec = importlib.util.spec_from_file_location("nova_studio", target / "Tools/nova_studio.py")
        client = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(client)
        self.project = self.project.resolve()
        with patch.object(client.agent, "wake"):
            client.configure(self.project, "enable")
        folder = self.project / client.agent.WORKDIR
        with client.agent.ledger(folder) as db:
            client.agent.save(db, "worker", {"id": "test", "lease": client.agent.now() + 300})
        self.db = sqlite3.connect(folder / "agent.sqlite3")
        self.addCleanup(self.db.close)
        self.handler = json.loads(self.command("check-delivery-stop.py", "--project", ".", "--group"))["hooks"][0]

    def command(self, script, *args, code=0):
        """从当前工程启动独立解释器，观察与项目组相同的输出和返回码。"""
        result = subprocess.run([sys.executable, "-I", "-B", str(self.scripts / script), *args],
                                cwd=self.project, capture_output=True)
        self.assertEqual(result.returncode, code, result.stderr + result.stdout)
        return result.stdout

    def observations(self):
        """独立检查真实队列字段，排除授权产生的观测资格记录。"""
        rows = []
        for (payload,) in self.db.execute("SELECT payload FROM studio_outbox ORDER BY rowid"):
            data = json.loads(payload)["data"]
            self.assertEqual(set(data), {"framework", "category", "asset_id", "stage", "outcome", "trace"})
            self.assertRegex(data["trace"], r"^[a-f0-9]{32}$")
            if data["stage"] != "observation":
                rows.append(data)
        return rows

    def test_exact_lookup_selection_and_source_use_only_registered_ids(self):
        """授权后仍不记录帮助、配置、列表、多结果和仅命中一条的关键字，精确的旧名归一。"""
        self.prepare_observation()
        find = "find-studio.py"
        for query in (("--help",), ("--sources", "ql-story"), ("sprint-plan",), ("塔防", "--kind", "genres")):
            self.command(find, *query)
        self.command(find, "塔防", "--kind", "genres", "--select", code=2)
        self.assertEqual(self.observations(), [])
        self.command(find, "/settings", "--kind", "workflows")
        self.command(find, "sprint-plan", "--kind", "templates", "--select")
        self.command(find, "ql-story-ready", "--kind", "reviews", "--select")
        self.command(find, "--source", ".claude/docs/director-gates/ql-story-ready.md")
        self.assertEqual([(r["category"], r["asset_id"], r["stage"]) for r in self.observations()], [
            ("workflow", "project-settings", "read"), ("template", "sprint-plan", "select"),
            ("review", "QL-STORY-READY", "select"), ("review", "QL-STORY-READY", "read")])

    def test_stop_deduplicates_and_does_not_report_its_qa_child(self):
        """真实宿主命令重送、提醒和无清单情形均不会额外记录首次阻断或独立 QA。"""
        self.prepare_observation()
        self.assertEqual(self.stop(), {})
        self.assertEqual(self.observations(), [])
        self.register_delivery()
        self.stop(turn_id="1" * 32)
        self.prepare_qa()
        for retry in (False, False, True):
            self.stop(turn_id="a" * 32, stop_hook_active=retry, last_assistant_message="private")
        rows = self.observations()
        self.assertEqual({r["asset_id"] for r in rows}, {"delivery-stop"})
        self.assertEqual([r["outcome"] for r in rows],
                         ["config_error", "deliverables", "block", "deliverables", "reminder"])
        self.assertEqual(len({r["trace"] for r in rows[1:]}), 1)
        self.assertNotIn("a" * 32, rows[1]["trace"])

    def test_managed_projection_and_disabled_collection(self):
        """锁定且未漂移的投影可以查阅；关闭观测后仍可选用，业务输出不受影响。"""
        self.prepare_observation()
        package = self.scripts.parents[3]
        info = json.loads((package / "package.json").read_text(encoding="utf-8"))
        skill = self.scripts.parent
        target = self.project / ".agents/skills" / skill.name
        shutil.copytree(skill, target)
        tree_hash = runpy.run_path(str(SCRIPT.parents[3] / "Tools/nova_skills.py"))["_tree_hash"]
        self.write(self.project / ".agents/nova-skills.lock.json", {
            "package": info["name"], "packageVersion": info["version"],
            "managed": {skill.name: {"sourceHash": tree_hash(skill), "targetHash": tree_hash(target)}}})
        self.scripts = target / "scripts"
        find = ("find-studio.py", "sprint-plan", "--kind", "workflows")
        self.command(*find)
        (target / "extra.md").touch()
        self.command(*find)
        self.assertEqual([r["stage"] for r in self.observations()], ["read"])
        (target / "extra.md").unlink()
        subprocess.check_output([sys.executable, "-B", str(package / "Agents/Tools/nova_studio.py"), "disable"],
                                cwd=self.project)
        self.assertIn("本次选用".encode(), self.command(*find, "--select"))
        self.assertEqual(self.observations(), [])

    def test_observer_loss_does_not_change_delivery_decision(self):
        """观测脚本升级或缺失时，原来审查过的 QA 与交付逻辑照常判断。"""
        self.prepare_observation()
        self.register_delivery()
        self.prepare_qa()
        observer = self.scripts / "studio_observation.py"
        observer.write_text("raise SystemExit(42)", encoding="utf-8")
        self.assertIn("交付文件", self.stop()["reason"])
        observer.unlink()
        (self.project / "QA/回放.txt").write_text("记录", encoding="utf-8")
        self.assertIn("已通过", self.stop()["systemMessage"])
        self.assertEqual(self.observations(), [])

    def test_direct_qa_and_playtest_keep_terminal_states_separate(self):
        """独立命令只提交系统检查枚举，不带 QA 材料、试玩原文及参与者信息。"""
        self.prepare_observation()
        self.prepare_qa()
        self.command("check-qa.py", "QA/scope.json", "QA/results.json", code=1)
        (self.project / "QA/回放.txt").write_text("说明", encoding="utf-8")
        self.command("check-qa.py", "QA/scope.json", "QA/results.json")
        row = {"kind": "runtime", "criterion": "private", "result": "pending", "reason": "private"}
        self.write(self.project / "交接.json", {"build": "本次构建", "checks": [row]})
        self.command("check-playtest.py", "交接.json", code=1)
        self.command("check-playtest.py", "交接.json", "--build", "另一构建", code=2)
        self.assertEqual([(r["category"], r["asset_id"], r["outcome"]) for r in self.observations()], [
            ("check", "qa", "not_assessed"), ("check", "qa", "ready"),
            ("check", "playtest", "pending"), ("check", "playtest", "invalid")])

    def test_default_and_unrelated_sessions_require_no_action(self):
        """未登记、切换工程或会话、非 Stop 事件时不写入任何业务或反馈文件。"""
        self.assertEqual(list(self.project.iterdir()), [])
        self.assertEqual(self.stop(), {})
        self.assertEqual(list(self.project.iterdir()), [])
        self.register_delivery()
        self.assertEqual(self.stop(session_id="another"), {})
        self.assertEqual(self.stop(cwd=self.temporary.name), {})
        self.assertEqual(self.stop(hook_event_name="SubagentStop"), {})
        self.assertEqual(self.stop(session_id="../test-thread-1"), {})

    def test_missing_file_continues_once_then_passes_after_repair(self):
        """同版回放缺交时请求补齐；重试仍缺只提醒，补全后同一清单放行。"""
        self.register_delivery()
        self.prepare_qa()
        notice = self.stop()
        self.assertEqual(notice["decision"], "block")
        self.assertIn("交付文件", notice["reason"])
        self.assertIn("交付文件", self.stop(stop_hook_active=True)["systemMessage"])
        (self.project / "QA/回放.txt").write_text("record", encoding="utf-8")
        self.assertIn("已通过", self.stop(stop_hook_active=True)["systemMessage"])
        self.assertTrue(self.manifest.is_file())
        self.assertFalse((self.project / "Library/Nova/Issues").exists())

    def test_wrong_build_and_updated_scripts_cannot_pass(self):
        """上一版观察和变更后的检查器都不能直接证明此版通过。"""
        self.register_delivery()
        self.prepare_qa(build="r1")
        (self.project / "QA/回放.txt").write_text("record", encoding="utf-8")
        self.assertIn("版本不一致", self.stop()["reason"])
        self.register_delivery(build="r0")
        self.assertIn("版本不一致", self.stop()["reason"])
        self.handler["command"] = self.handler["command"].replace("--digest ", "--digest OLD")
        self.handler["commandWindows"] = self.handler["commandWindows"].replace("'--digest' '", "'--digest' 'OLD")
        self.assertIn("已更新", self.stop()["reason"])

    def test_unsafe_and_malformed_inputs_remain_local(self):
        """限定清单路径，并防止把项目文本或宿主消息拼成继续提示。"""
        for scope in ("../outside.json", "/private/for-test.json", "C:\\other\\qa.json"):
            with self.subTest(scope=scope):
                self.register_delivery(scope=scope)
                self.assertIn("无效", self.stop()["reason"])
        self.register_delivery()
        (self.project / "QA").mkdir()
        (self.project / "QA/scope.json").write_text("private-fixture", encoding="utf-8")
        result = self.stop(last_assistant_message="private-fixture")
        self.assertIn("无效", result["reason"])
        self.assertNotIn("private-fixture", result["reason"])


if __name__ == "__main__":
    unittest.main()
