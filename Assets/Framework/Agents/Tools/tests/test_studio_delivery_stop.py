"""验证按会话启用的交付检查，以及 Codex 实际注册的本机命令。"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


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
