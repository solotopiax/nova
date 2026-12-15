"""活动采样和连接保活不能改写历史环境或借用别的工作区的证据。"""

from io import BytesIO
import json
from pathlib import Path
import tempfile
import time
import unittest
from uuid import uuid4

from database import Database, digest
from diagnostic_export import write_diagnostics
from project_diagnostics import read_project_diagnostics


class ActivityDiagnosticsTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.database = Database(Path(folder.name) / "activity.sqlite3")
        self.at = int(time.time()) - 90
        self.workspace = uuid4().hex
        self.snapshot = {"framework": "1.0", "editor_framework": "1.0", "unity": "6000.4", "point_in_time": True,
                         "coverage": {"codex": "unverified"}, "packages": [], "tools": {}, "git_user_name": "A",
                         "codex_runtime": {"callbacks": {}, "pending_prompts": {"waiting": 2},
                                           "prompt_delivery": {"state": "unobserved"}}}
        self.bridge = {"framework": "1.0", "unity": "6000.4", "stage": "unity-mcp-connection",
                       "provider_version": "10.3.0", "state": "connected"}
        with self.database.connect() as db:
            db.execute("INSERT INTO projects(id,name,team,token_hash,created_at) VALUES ('p','A','',?,?)",
                       (digest("token"), self.at))

    def report(self, kind, data, at, workspace=None):
        event = {"id": uuid4().hex, "version": 1, "workspace": workspace or self.workspace,
                 "observed_at": at, "kind": kind, "data": data}
        self.database.ingest("p", event, "token")
        return event["id"]

    def activity(self, snapshot, at, **fields):
        with self.database.connect() as db:
            db.execute("INSERT OR REPLACE INTO snapshot_activity VALUES ('p',?,?,?,?)",
                       (self.workspace, snapshot, at, json.dumps(fields)))

    def keepalive(self, report, at):
        with self.database.connect() as db:
            db.execute("INSERT OR REPLACE INTO mcp_keepalive VALUES ('p',?,?,?)", (self.workspace, report, at))

    def read(self, through=None):
        with self.database.connect() as db:
            result = read_project_diagnostics(db, "p", through or self.at + 120)
        group, = [g for g in result["workspaces"] if g["workspace"] == self.workspace]
        return group, {check["key"]: check for check in group["checks"]}

    def test_activity_updates_only_runtime_and_correlates_prompt(self):
        snapshot = self.report("snapshot", self.snapshot, self.at)
        trace = uuid4().hex
        start = self.report("workflow", {"framework": "1.0", "source": "codex", "stage": "started",
                            "operation": "nova-task", "outcome": "observed", "reason": "prompt-matched",
                            "trace": trace}, self.at + 1)
        prompt = {"report_id": start, "trace": trace, "observed_at": self.at + 1, "state": "pending"}
        runtime = {"callbacks": {"stop": self.at + 2}, "opportunities": {"action_request": self.at + 1},
                   "queue": {"pending": 1, "retrying": 1, "error": "http-403", "last_hook_ack_at": 0},
                   "prompt_delivery": prompt}
        self.activity(snapshot, self.at + 3, codex_runtime=runtime)
        group, checks = self.read()
        sample = group["last_snapshot"]
        self.assertEqual((sample["id"], sample["observed_at"], sample["activity_at"]), (snapshot, self.at, self.at + 3))
        self.assertIn("server_received_at", sample["prompt"])
        self.assertNotIn("pending_prompts", sample)
        self.assertEqual(checks["runtime"]["callbacks"], runtime["callbacks"])
        self.assertEqual(checks["runtime"]["activities"], runtime["opportunities"])
        self.assertEqual(checks["callback"]["observed_at"], self.at + 2)
        self.assertEqual(checks["delivery"]["status"], "limited")
        for key in ("runtime", "delivery", "prompt-delivery"):
            self.assertEqual(checks[key]["observed_at"], self.at + 3)
        for key in ("review", "reporter", "hooks", "version", "script"):
            self.assertEqual(checks[key]["observed_at"], self.at)
        with self.database.connect() as db:
            raw = db.execute("SELECT payload FROM reports WHERE id=?", (snapshot,)).fetchone()[0]
        self.assertEqual(json.loads(raw), self.snapshot)
        stream = BytesIO()
        self.assertTrue(write_diagnostics(self.database, "p", stream))
        lines = stream.getvalue().decode().split("<!-- section: workspaces -->")[1].splitlines()
        exported = json.loads(lines[2])["last_snapshot"]
        self.assertEqual(exported["activity"], {"codex_runtime": runtime})
        self.assertEqual(exported["activity_at"], self.at + 3)
        self.assertEqual(exported["observed_at"], self.at)

    def test_scope_window_and_replaced_snapshots(self):
        snapshot = self.report("snapshot", self.snapshot, self.at)
        peer = self.report("snapshot", self.snapshot, self.at, uuid4().hex)
        for reference, offset in ((snapshot, -1), (peer, 5), (snapshot, 11)):
            self.activity(reference, self.at + offset, codex="observed")
            group, _ = self.read(self.at + 10)
            self.assertNotIn("activity_at", group["last_snapshot"])
        self.activity(snapshot, self.at + 7, codex="observed")
        group, checks = self.read()
        self.assertEqual(checks["callback"]["observed_at"], self.at + 7)
        self.assertEqual(checks["runtime"]["status"], "unknown")
        self.assertEqual(group["last_snapshot"]["activity"], {"codex": "observed"})
        self.assertNotIn("prompt", group["last_snapshot"])
        newer = self.report("snapshot", self.snapshot, self.at + 6)
        group, _ = self.read()
        self.assertEqual(group["last_snapshot"]["id"], newer)
        self.assertNotIn("activity_at", group["last_snapshot"])

    def test_recent_updates_can_reference_older_reports_without_refreshing_old_environment(self):
        old = self.at - 31 * 86400
        self.activity(self.report("snapshot", self.snapshot, old), self.at, codex_runtime={"callbacks": {"stop": self.at}})
        self.keepalive(self.report("implementation", self.bridge, old), self.at + 1)
        group, checks = self.read()
        self.assertIsNone(group["loaded_at"])
        self.assertIsNone(checks["reporter"]["observed_at"])
        self.assertEqual(checks["runtime"]["observed_at"], self.at)
        self.assertEqual(checks["mcp-connection"]["observed_at"], self.at + 1)

    def test_old_keepalive_cannot_hide_disconnect(self):
        connected = self.report("implementation", self.bridge, self.at)
        self.keepalive(connected, self.at + 10)
        self.assertEqual(self.read(self.at + 9)[1]["mcp-connection"]["observed_at"], self.at)
        self.assertEqual(self.read()[1]["mcp-connection"]["observed_at"], self.at + 10)
        self.report("implementation", self.bridge | {"state": "disconnected"}, self.at + 5)
        check = self.read()[1]["mcp-connection"]
        self.assertEqual((check["status"], check["observed_at"]), ("limited", self.at + 5))
