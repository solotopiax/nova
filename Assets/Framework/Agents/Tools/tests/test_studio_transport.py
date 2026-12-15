"""制作观测的本机授权、受管来源、队列和发送协议回归。"""

import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


AGENTS = Path(__file__).resolve().parents[2]
PACKAGE = "com.solotopia.nova.framework"
SKILL = "nova-project-development"


def _digest(directory):
    """按投影器的相对路径和文件内容构造临时工作区的锁条目。"""
    digest = hashlib.sha256()
    for file in sorted(directory.rglob("*")):
        if file.is_file():
            digest.update(file.relative_to(directory).as_posix().encode() + b"\0" + file.read_bytes() + b"\0")
    return digest.hexdigest()


class StudioTransportTests(unittest.TestCase):
    """全部工具、数据库及网络收据均限于临时测试工程。"""

    def setUp(self):
        """复制真实的随包脚本和目录，关闭真实发送进程，手动驱动发送批次。"""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.version = json.loads((AGENTS / "studio-catalog.json").read_text(encoding="utf-8"))["framework"]
        self.package = self.root / "Library/PackageCache" / (PACKAGE + "@0123456789")
        self.tools = self.package / "Agents/Tools"
        self.skill = self.package / "Agents/Skills" / SKILL
        self.lookup = self.skill / "scripts/find-studio.py"
        self.task = self.tools / "nova_studio_task.py"
        self.tools.mkdir(parents=True)
        self.lookup.parent.mkdir(parents=True)
        (self.root / "ProjectSettings").mkdir()
        (self.root / "ProjectSettings/ProjectVersion.txt").touch()
        (self.root / "Packages").mkdir()
        (self.root / "Packages/manifest.json").write_text(json.dumps({"dependencies": {PACKAGE: self.version}}))
        self.lock = self.root / "Packages/packages-lock.json"
        self.lock.write_text(json.dumps({"dependencies": {PACKAGE: {"source": "registry", "version": self.version}}}))
        (self.package / "package.json").write_text(json.dumps({"name": PACKAGE, "version": self.version}))
        for target in (self.tools / "nova_studio.py", self.tools / "nova_issues_agent.py",
                       self.package / "Agents/studio-catalog.json", self.package / "Agents/studio-events.json",
                       self.lookup, self.lookup.with_name("check-delivery-stop.py"), self.task):
            shutil.copyfile(AGENTS / target.relative_to(self.package / "Agents"), target)
        spec = importlib.util.spec_from_file_location("nova_studio", self.tools / "nova_studio.py")
        self.client = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.client)
        self.agent = self.client.agent
        self.folder = self.root / self.agent.WORKDIR
        self.support = {"studio_usage": {"version": 1, "catalogs": [self.version]}}
        wake = patch.object(self.agent, "wake")
        self.wake = wake.start()
        self.addCleanup(wake.stop)

    def _rows(self):
        """读取本机待发事件，不解析普通反馈正文。"""
        with self.agent.ledger(self.folder) as db:
            return [json.loads(row[0]) for row in db.execute("SELECT payload FROM studio_outbox ORDER BY rowid")]

    def _read(self, script=None, invocation="a" * 32):
        """模拟一次成功的精确查询，同编号重送的语义保持不变。"""
        return self.client.record(script or self.lookup, "workflow", "sprint-plan", "read", "observed",
                                  invocation=invocation, root=self.root)

    def _flush(self, health, deliver):
        """只运行一次现有队列发送逻辑，替换网络边界。"""
        with patch.object(self.agent, "automatic_report_health", return_value=health), \
                patch.object(self.agent, "deliver", deliver):
            self.agent.work(self.root, self.folder, "", single=True)

    def test_shared_editor_snapshot_reference_survives_retry_and_missing_reference(self):
        """共用账本的发送者保留采集、操作时间和编号。网络故障保留引用，明确失效才降级。"""
        agent = self.agent
        self.folder = agent.project_folder(self.root)
        health = {"implementation_tracking": True, "snapshot_reference": True}
        stamp = agent.now() - 1000
        evidence = {"framework": self.version, "unity": "6000.4.2f1", "tools": {}, "packages": [], "coverage": {}}
        with agent.ledger(self.folder) as db:
            agent.save(db, agent.SNAPSHOT_REFERENCE_KEY, True)
            agent.report_editor_environment(self.root, db, evidence, stamp)
            snapshot = agent.state(db, agent.ENVIRONMENT_REPORT_KEY)["snapshot_id"]
            agent.report_editor_environment(self.root, db, evidence, stamp + 300)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM outbox").fetchone()[0], 1)
            db.execute("UPDATE outbox SET accepted=?", (stamp + 301,))
            agent.report_editor_environment(self.root, db, evidence, stamp + 600)
            checked = agent.state(db, agent.ENVIRONMENT_REPORT_KEY)
            self.assertEqual((checked["snapshot_id"], checked["snapshot_at"], checked["checked_at"]),
                             (snapshot, stamp, stamp + 600))
            agent.enqueue(db, "implementation", {"framework": self.version, "environment_snapshot_id": snapshot,
                          "stage": "unity-mcp-connection", "state": "connected"}, "d" * 32, stamp + 610)
        calls = []

        def send(_project, _token, row):
            calls.append(json.loads(row["payload"]))
            if len(calls) == 1:
                return None, "transport"
            if len(calls) == 2:
                return None, "http-412"
            if len(calls) == 3:
                return None, "transport"  # 失效后无引用的请求已发出，回执丢失。
            return {"accepted": True, "id": row["id"]}, ""

        health["unity_mcp_monitoring"] = True
        self._flush(health, send)
        self.assertEqual(len(calls), 1)
        with agent.ledger(self.folder) as db:
            self.assertEqual(agent.state(db, agent.ENVIRONMENT_REPORT_KEY), checked)
            db.execute("UPDATE outbox SET ready_at=0")
        self._flush(health, send)
        self.assertEqual(len(calls), 3)
        self.assertEqual(calls[0], calls[1])
        self.assertEqual(calls[1]["observed_at"], stamp + 610)
        self.assertEqual(calls[1]["data"].pop("environment_snapshot_id"), snapshot)
        self.assertEqual(calls[1], calls[2])
        with agent.ledger(self.folder) as db:
            db.execute("UPDATE outbox SET ready_at=0")
        self._flush(health, send)
        self.assertEqual(len(calls), 4)
        self.assertEqual(calls[2], calls[3])
        with agent.ledger(self.folder) as db:
            self.assertIsNone(agent.state(db, agent.ENVIRONMENT_REPORT_KEY))
            self.assertEqual(db.execute("SELECT COUNT(*) FROM outbox").fetchone()[0], 0)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM report_receipts").fetchone()[0], 2)

    def test_editor_action_omits_only_optional_reference_after_downgrade(self):
        """旧服务沿用原操作及其发生时间，后续补传使用同一份不含引用的正文。"""
        self.folder = self.agent.project_folder(self.root)
        with self.agent.ledger(self.folder) as db:
            self.agent.enqueue(db, "implementation", {"environment_snapshot_id": "b" * 32, "outcome": "success"},
                               "a" * 32, 123)
            row = db.execute("SELECT id,payload FROM outbox").fetchone()
        with patch.object(self.agent, "deliver", return_value=(None, "transport")) as deliver:
            self.assertEqual(self.agent.deliver_implementation(self.root, self.folder, {}, "", row, False),
                             (None, "transport"))
            sent = json.loads(deliver.call_args.args[2]["payload"])
        original = json.loads(row["payload"])
        del original["data"]["environment_snapshot_id"]
        self.assertEqual(sent, original)
        with self.agent.ledger(self.folder) as db:
            self.assertEqual(json.loads(db.execute("SELECT payload FROM outbox").fetchone()[0]), sent)

    def test_separate_consent_revocation_and_workspace_scope(self):
        """普通反馈默认不授予制作观测；撤回授权清空制作待发，普通队列仍保留。"""
        self.assertFalse(self._read())
        self.assertFalse(self.folder.exists())
        folder = self.agent.project_folder(self.root)
        with self.agent.ledger(folder) as db:
            self.agent.enqueue(db, "hook_activity", {"framework": self.version})
        self.assertFalse(self._read())
        self.assertEqual(self._rows(), [])
        self.wake.assert_not_called()
        self.assertTrue(self.client.configure(self.root, "enable")["enabled"])
        self.assertTrue(self._read())
        self.assertEqual(len(self._rows()), 2)
        with self.agent.ledger(folder) as db:
            db.execute("UPDATE state SET value=? WHERE key='workspace'", ("c" * 32,))
        self.assertFalse(self._read())
        self.assertEqual(self.client.configure(self.root, "disable"), {"enabled": False, "pending": 0})
        self.assertFalse(self._read())
        with self.agent.ledger(folder) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM outbox").fetchone()[0], 1)

    def test_action_requires_consent_when_terminal_receipt_is_observed(self):
        """既有反馈仍记执行，后续开启观测不能给旧执行补授权。"""
        action = "nova.project.player.build"
        turn = {"id": "e" * 32, "version": self.version}

        def execute(key):
            event = {"tool_use_id": key, "tool_response": {
                "action_id": action, "operation": "execute", "status": "success",
                "payload": {"operation_id": key * 32}}}
            with self.agent.ledger(self.folder) as db:
                self.assertTrue(self.agent.observe_action_workflow(db, event, turn, action, "execute", root=self.root))

        self.agent.project_folder(self.root)
        execute("a")
        self.client.configure(self.root, "enable")
        execute("a")
        self.assertEqual(len(self._rows()), 1)
        execute("b")
        execute("b")
        self.assertEqual(len(self._rows()), 2)
        self.assertEqual(self._rows()[-1]["data"]["trace"], self.agent.event_id("action", action, "b" * 32))
        self.client.configure(self.root, "disable")
        execute("c")
        self.assertFalse(self._rows())

    def test_exact_archive_read_and_verified_projection_only(self):
        """原件路径只在本地归一。缺锁、摘要漂移和同号本地包不得计数。"""
        self.client.configure(self.root, "enable")
        target = self.root / ".agents/skills" / SKILL
        shutil.copytree(self.skill, target)
        script = target / "scripts/find-studio.py"
        self.assertFalse(self._read(script))
        lock = {"package": PACKAGE, "packageVersion": self.version, "managed": {
            SKILL: {"sourceHash": _digest(self.skill), "targetHash": _digest(target)}}}
        (self.root / ".agents/nova-skills.lock.json").write_text(json.dumps(lock))
        self.assertTrue(self._read(script))
        self.assertTrue(self._read(script))
        self.assertTrue(self._read(script, "b" * 32))
        script.write_text("drift")
        self.assertFalse(self._read(script, "c" * 32))
        self.assertFalse(self.client.record_source(self.lookup, "sprint-plan", root=self.root))
        self.assertTrue(self.client.record_source(self.lookup, ".claude/skills/help/SKILL.md", root=self.root))
        rows = self._rows()
        self.assertEqual([row["data"]["asset_id"] for row in rows], ["studio", "sprint-plan", "sprint-plan", "next-step"])
        self.assertNotIn(".claude", json.dumps(rows))
        self.lock.write_text(json.dumps({"dependencies": {PACKAGE: {"source": "local", "version": self.version}}}))
        self.assertFalse(self._read())
        self._flush(self.support, lambda *_: self.fail("本地同号包不得发送"))
        self.assertEqual(self.client.configure(self.root, "disable")["pending"], 0)

    def test_task_atomicity_and_check_decision(self):
        """任务关联本工作区同版本，非法内容整批回滚，交付判断和核对结果不可拆分入队。"""
        self.client.configure(self.root, "enable")
        turn = "c" * 32
        batch = [("review", "QL-STORY-READY", "required", "applicable", "3" * 32)]
        self.assertFalse(self.client.record_many(self.task, batch, trace=turn, root=self.root))
        with self.agent.ledger(self.folder) as db:
            db.execute("INSERT INTO turns(id,version,started,updated) VALUES (?, 'unknown', 1, 1)", (turn,))
        self.assertFalse(self.client.record_many(self.task, batch, trace=turn, root=self.root))
        with self.agent.ledger(self.folder) as db:
            db.execute("UPDATE turns SET version=?, started=?, updated=?", (self.version, self.agent.now(), self.agent.now()))
        bad = batch + [("review", "QL-STORY-READY", "execute", "业务原文", "4" * 32)]
        self.assertFalse(self.client.record_many(self.task, bad, trace=turn, root=self.root))
        self.assertEqual(len(self._rows()), 1)
        self.assertTrue(self.client.record_many(self.task, batch, trace=turn, root=self.root))
        self.assertTrue(self.client.record_many(self.task, batch, trace=turn, root=self.root))
        stop = self.lookup.with_name("check-delivery-stop.py")
        args = ("check", "delivery-stop", "execute", "failed")
        self.assertFalse(self.client.record(stop, *args, decision="arbitrary", root=self.root))
        self.assertFalse(self.client.record(self.lookup, *args, decision="block", root=self.root))
        self.assertFalse(self.client.record(stop, *args, invocation="a command", root=self.root))
        self.assertEqual(len(self._rows()), 2)
        self.assertTrue(self.client.record(stop, *args, decision="block", root=self.root))
        first, second = self._rows()[-2:]
        self.assertEqual(first["data"]["trace"], second["data"]["trace"])
        self.assertNotEqual(first["id"], second["id"])

    def test_old_service_offline_and_rollback_preserve_feedback(self):
        """旧服务、错误目录、断网和重送不干扰旧事件；成功后只保留短回执。"""
        self.client.configure(self.root, "enable")
        self._read()
        initial = self._rows()
        received = []

        def accept(_project, _token, row):
            """捕获本批次出站正文。"""
            received.append(json.loads(row["payload"]))
            return {"accepted": True, "id": row["id"]}, ""

        with self.agent.ledger(self.folder) as db:
            self.agent.enqueue(db, "hook_activity", {"framework": self.version})
        self._flush({"hook_activity": True}, accept)
        self.assertEqual([event["kind"] for event in received], ["hook_activity"])
        received.clear()
        for health in ({}, {"studio_usage": {"version": 1, "catalogs": ["0.0.0"]}},
                       {"studio_usage": {"version": 2, "catalogs": [self.version]}}):
            with self.agent.ledger(self.folder) as db:
                db.execute("UPDATE studio_outbox SET ready_at=0")
            self._flush(health, accept)
            self.assertEqual(received, [])
            self.assertEqual(self._rows(), initial)
        with self.agent.ledger(self.folder) as db:
            db.execute("UPDATE studio_outbox SET ready_at=0")
            self.assertIsNone(self.agent.state(db, "report_queue_interrupted"))
        self._flush(self.support, accept)
        self.assertEqual(received, initial)
        self.assertTrue(self._read())
        self.assertEqual(self._rows(), [])
        with self.agent.ledger(self.folder) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM report_receipts WHERE kind='studio_usage'").fetchone()[0], 2)
        self.assertTrue(self._read(invocation="b" * 32))
        self._flush({"hook_activity": True}, accept)
        self.assertEqual(len(received), 2)
        self.assertEqual(len(self._rows()), 1)

    def test_wire_contains_only_v2_envelope_and_signed_workspace(self):
        """出站正文不带产品名、账号、业务内容、路径、命令或素材摘要。"""
        self.client.configure(self.root, "enable")
        self._read()
        with self.agent.ledger(self.folder) as db:
            row = db.execute("SELECT * FROM studio_outbox ORDER BY rowid DESC LIMIT 1").fetchone()
            with patch.object(self.agent, "report_client") as client:
                client.return_value.open.return_value.__enter__.return_value.read.return_value = json.dumps(
                    {"accepted": True, "id": row["id"]}).encode()
                result, error = self.agent.studio_deliver(self.root, db, self.support, {
                    "id": "auto-test", "name": "隐私项目名"}, "private-token", row)
                self.assertEqual((result["id"], error), (row["id"], ""))
                request = client.return_value.open.call_args.args[0]
                self.assertTrue(request.full_url.endswith("/api/v1/studio-reports"))
                event = json.loads(request.data)
                self.assertEqual(event["version"], 2)
                self.assertEqual(set(event), {"version", "kind", "id", "workspace", "observed_at", "data"})
                self.assertEqual(set(event["data"]), {"framework", "category", "asset_id", "stage", "outcome", "trace"})
                self.assertNotIn("隐私项目名", request.data.decode())
                self.assertNotIn("private-token", request.data.decode())
                event["data"]["path"] = "/private/untrusted"
                db.execute("UPDATE studio_outbox SET payload=? WHERE id=?", (json.dumps(event), row["id"]))
                invalid = db.execute("SELECT * FROM studio_outbox WHERE id=?", (row["id"],)).fetchone()
                self.assertIsNone(self.agent.studio_deliver(self.root, db, self.support, {}, "", invalid)[0])
                self.assertEqual(client.call_count, 1)

    def test_live_lookup_and_task_write_only_structured_rows(self):
        """以真实命令执行精确查阅、选用和项目任务，查询及业务材料均不得直接流入账本。"""
        shutil.copytree(AGENTS / "Skills" / SKILL, self.skill, dirs_exist_ok=True)
        self.client.configure(self.root, "enable")
        turn = "b" * 32
        with self.agent.ledger(self.folder) as db:
            self.agent.save(db, "worker", {"lease": self.agent.now() + 300})
            db.execute("INSERT INTO turns(id,version,started,updated) VALUES (?,?,?,?)",
                       (turn, self.version, self.agent.now(), self.agent.now()))

        def run(script, *args):
            """用隔离解释器和临时包运行，发送进程已由测试持有租约。"""
            return subprocess.check_output([sys.executable, "-I", "-B", str(script), *args],
                                           cwd=self.root, timeout=5).decode()

        run(self.lookup, "sprint-plan")
        run(self.lookup, "--help")
        self.assertEqual(len(self._rows()), 1)
        run(self.lookup, "help", "--kind", "workflows")
        run(self.lookup, "sprint-plan", "--kind", "workflows", "--select")
        run(self.lookup, "--source", ".claude/skills/help/SKILL.md")
        requirement = {"id": "private-test", "criterion": "项目任务", "blocking": True,
                       "studio": {"category": "review", "id": "QL-STORY-READY", "applicable": True}}
        check = {"id": requirement["id"], "build": "private-build", "result": "missed", "studioDecision": "returned",
                 "observation": "测试业务原文", "evidence": "private.log"}
        (self.root / "private.log").write_text("本地证据", encoding="utf-8")
        (self.root / "scope.json").write_text(json.dumps({
            "studioTurn": turn, "build": check["build"], "requirements": [requirement]}))
        (self.root / "results.json").write_text(json.dumps({"studioTurn": turn, "checks": [check]}))
        for _ in range(2):
            result = json.loads(run(self.task, "scope.json", "results.json", "--record"))
            self.assertEqual(result["status"], "recorded")
        rows = self._rows()
        self.assertEqual([(row["data"]["asset_id"], row["data"]["stage"]) for row in rows], [
            ("studio", "observation"), ("next-step", "read"), ("sprint-plan", "select"), ("next-step", "read"),
            ("QL-STORY-READY", "required"), ("QL-STORY-READY", "execute")])
        self.assertNotIn("private", json.dumps(rows))
        self.assertNotIn("业务原文", json.dumps(rows, ensure_ascii=False))


if __name__ == "__main__":
    unittest.main()
