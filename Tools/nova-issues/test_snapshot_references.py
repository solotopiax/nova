"""快照复用、心跳复查和普通心跳移交的兼容性测试，所有数据均在临时目录中。"""

from pathlib import Path
import tempfile
import time
import unittest
from uuid import uuid4

import test_nova_issues as fixtures
from database import Conflict, Database, SnapshotReferenceError
import patrol_rules
from protocol import InvalidInput, validate_event


def report(kind, workspace, stamp, **fields):
    """生成带有真实协议字段的独立报告。"""
    return dict(version=2 if kind == "heartbeat" else 1, kind=kind, id=uuid4().hex, workspace=workspace,
                observed_at=stamp, data={"framework": "0.7.31", "unity": "6000.4.2f1", **fields})


class SnapshotReferenceTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Database(Path(folder.name) / "test.sqlite3")
        self.token = self.db.register("project", "项目", "测试组")
        self.now = int(time.time())
        self.ws = uuid4().hex
        self.snap = report("snapshot", self.ws, self.now - 40 * 86400, tools={}, packages=[], coverage={},
                           editor_framework="0.7.31")
        self.snap["data"]["framework"] = "0.7.30"
        self.ingest(self.snap)

    def ingest(self, event):
        return self.db.ingest("project", validate_event(event), self.token)

    def rows(self, sql):
        with self.db.connect() as db:
            return list(map(tuple, db.execute(sql)))

    def heartbeat(self, **fields):
        base = dict(environment_snapshot_id=self.snap["id"], environment_checked_at=self.now - 20)
        return report("heartbeat", self.ws, self.now - 10, reporter="test", os="macos", **{**base, **fields})

    def test_protocol_keeps_legacy_and_rejects_partial_or_future_checks(self):
        original = self.heartbeat()
        for key in ("environment_snapshot_id", "environment_checked_at"):
            data = original["data"].copy()
            del data[key]
            with self.assertRaises(InvalidInput):
                validate_event(dict(original, data=data))
        for change in (dict(environment_checked_at=True), dict(environment_checked_at=self.now),
                       dict(environment_snapshot_id="A" * 32), dict(environment_snapshot_id=None)):
            with self.assertRaises(InvalidInput):
                validate_event(self.heartbeat(**change))
        with self.assertRaises(InvalidInput):
            validate_event(dict(self.heartbeat(environment_checked_at=self.now + 300), observed_at=self.now + 500))
        nested = dict(id=uuid4().hex, observed_at=self.snap["observed_at"], stage="config-export",
                      outcome="success", environment_snapshot_id=self.snap["id"])
        with self.assertRaises(InvalidInput):
            validate_event(dict(self.snap, data=dict(self.snap["data"], facts=[nested])))
        legacy = report("heartbeat", self.ws, self.now, reporter="test", os="macos")
        self.assertTrue(self.ingest(legacy)[0])
        self.assertEqual(self.rows("SELECT * FROM snapshot_checks"), [])

    def test_verify_at_occurrence_and_never_rewrite_snapshot_or_operation(self):
        action = report("implementation", self.ws, self.now - 300, stage="config-export", outcome="success",
                        environment_snapshot_id=self.snap["id"])
        build = report("implementation", self.ws, self.now - 200, stage="player-build", build_kind="player",
                       development=True, platform="Android", outcome="success", environment_snapshot_id=self.snap["id"])
        self.assertTrue(self.ingest(action)[0])
        self.assertTrue(self.ingest(build)[0])
        self.assertEqual(self.rows("SELECT snapshot_id,last_used FROM usage_rollups"),
                         [(self.snap["id"], action["observed_at"])])
        self.assertEqual(self.rows("SELECT snapshot_id,report_id FROM snapshot_facts"), [(self.snap["id"], build["id"])])
        self.assertEqual(self.rows("SELECT observed_at FROM reports WHERE kind='implementation'"), [(build["observed_at"],)])
        self.assertEqual(self.rows("SELECT * FROM snapshot_checks"), [])
        recent = self.heartbeat()
        self.ingest(recent)
        self.ingest(dict(self.heartbeat(environment_checked_at=self.now - 40), observed_at=self.now - 30))
        self.assertEqual(self.rows("SELECT snapshot_id,checked_at,heartbeat_at FROM snapshot_checks"),
                         [(self.snap["id"], self.now - 20, self.now - 10)])
        self.assertEqual(self.rows("SELECT observed_at FROM reports WHERE kind='snapshot'"), [(self.snap["observed_at"],)])
        # 迟到的另一份快照改变了查找结果。已入库报告的重传仍沿用原回执，新报告不能套用旧证据。
        self.ingest(dict(self.snap, id=uuid4().hex, observed_at=self.now - 500))
        self.assertFalse(self.ingest(action)[0])
        self.assertFalse(self.ingest(recent)[0])
        with self.assertRaises(SnapshotReferenceError):
            self.ingest(dict(action, id=uuid4().hex))
        with self.assertRaises(SnapshotReferenceError):
            self.ingest(self.heartbeat())

    def test_auth_first_and_unverifiable_links_leave_no_side_effects(self):
        missing = self.heartbeat(environment_snapshot_id=uuid4().hex)
        with self.assertRaises(PermissionError):
            self.db.ingest("project", missing, "wrong")
        other = self.db.register("other", "另一项目", "测试组")
        with self.assertRaises(SnapshotReferenceError):
            self.db.ingest("other", self.heartbeat(), other)
        for invalid in (missing, dict(self.heartbeat(), workspace=uuid4().hex),
                        dict(self.heartbeat(), observed_at=self.now + 120),
                        self.heartbeat(environment_checked_at=self.snap["observed_at"] - 1),
                        self.heartbeat(framework="0.7.30"), self.heartbeat(unity="6000.4.3f1")):
            with self.assertRaises(SnapshotReferenceError):
                self.ingest(invalid)
        self.assertEqual(self.rows("SELECT * FROM snapshot_checks"), [])
        self.assertEqual(self.rows("SELECT count(*) FROM reports"), [(1,)])
        del missing["data"]["environment_snapshot_id"], missing["data"]["environment_checked_at"]
        self.assertTrue(self.ingest(missing)[0])
        self.assertFalse(self.ingest(missing)[0])

    def test_receipt_handoff_rolls_back_on_conflict_and_retries_are_idempotent(self):
        first = self.heartbeat()
        second = self.heartbeat()
        receipt = self.ingest(first)
        self.ingest(second)
        items = self.rows("SELECT project_id,id,digest FROM reports WHERE kind='heartbeat'")
        with self.assertRaises(Conflict):
            self.db.acknowledge_heartbeats([items[0], ("project", self.snap["id"], items[1][2])])
        self.assertEqual(self.rows("SELECT count(*) FROM reports"), [(3,)])
        self.assertEqual(self.rows("SELECT count(*) FROM usage_rollup_receipts"), [(0,)])
        self.db.acknowledge_heartbeats(items)
        self.db.acknowledge_heartbeats(items)
        with self.assertRaises(Conflict):
            self.db.acknowledge_heartbeats([("project", first["id"], "a" * 64)])
        self.assertEqual(self.rows("SELECT kind FROM reports"), [("snapshot",)])
        self.assertEqual(self.rows("SELECT count(*) FROM usage_rollup_receipts"), [(2,)])
        self.assertEqual(self.ingest(first), (False, None, receipt[2]))
        with self.assertRaises(Conflict):
            self.ingest(dict(first, observed_at=self.now))

    def test_future_heartbeat_waits_for_its_observed_time(self):
        future = report("heartbeat", self.ws, self.now + 300, reporter="test", os="macos")
        self.assertTrue(self.ingest(future)[0])
        self.assertEqual(self.rows("SELECT last_seen,last_heartbeat FROM workspace_facts"),
                         [(self.snap["observed_at"], None)])

    def test_existing_database_preserves_dashboard_clocks_and_unread_during_handoff(self):
        # 在临时库中模拟旧版视图及触发器，原有阅读进度和其他项目的数据不能受升级影响。
        clock = "SELECT * FROM dashboard_clock"
        before = self.rows(clock)
        with self.db.connect() as db:
            db.execute("DROP VIEW current_reports")
            db.execute("CREATE VIEW current_reports AS SELECT rowid,* FROM reports")
            for operation in ("INSERT", "DELETE"):
                db.execute(f"DROP TRIGGER dashboard_report_{operation}")
                db.execute(f"""CREATE TRIGGER dashboard_report_{operation} AFTER {operation} ON reports
                               BEGIN UPDATE dashboard_clock SET revision=revision+1; END""")
        self.db = Database(self.db.path)
        self.assertEqual(self.rows(clock), before)
        workspace = uuid4().hex
        event = report("heartbeat", workspace, self.now, reporter="unknown", os="macos")
        self.db.ingest("auto", event, "token", automatic_name="自动登记项目", allow_registration=lambda: True)
        snap = dict(self.snap, id=uuid4().hex, workspace=workspace)
        self.db.ingest("auto", snap, "token", automatic_name="自动登记项目")
        unread = "SELECT id FROM dashboard_activity WHERE section='projects' AND item='auto'"
        first = self.rows(unread)
        self.assertEqual(len(first), 1)
        after = self.rows(clock)
        self.assertNotEqual(after, before)
        self.db.ingest("auto", dict(event, id=uuid4().hex), "token", automatic_name="自动登记项目")
        self.db.acknowledge_heartbeats(self.rows("SELECT project_id,id,digest FROM reports WHERE kind='heartbeat'"))
        self.assertEqual(self.rows(clock), after)
        self.assertEqual(self.rows(unread), first)
        self.assertEqual(self.rows("PRAGMA foreign_key_check"), [])


class SnapshotReferenceHTTP(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.IssuesTest.setUpClass()

    def setUp(self):
        self.app = fixtures.IssuesTest()
        self.addCleanup(self.app.doCleanups)
        self.app.setUp()
        self.project, self.ws = "auto-" + uuid4().hex, uuid4().hex
        self.headers = {"X-Nova-Project": self.project, "Authorization": "Bearer " + "a" * 64}
        self.now = int(time.time())
        self.snap = report("snapshot", self.ws, self.now - 40 * 86400, tools={}, packages=[], coverage={})
        self.assertEqual(self.send(self.snap), 201)

    def send(self, event, headers=None):
        path = "/api/v1/heartbeats" if event["kind"] == "heartbeat" else "/api/v1/auto-reports"
        return self.app.http(path, {"name": "测试项目", "report": event}, headers or self.headers)[0]

    def test_heartbeat_refreshes_evidence_only_after_reference_and_identity_are_verified(self):
        self.assertTrue(self.app.http("/health")[1]["snapshot_reference"])
        beat = report("heartbeat", self.ws, self.now, reporter="test", os="macos",
                      environment_snapshot_id=self.snap["id"], environment_checked_at=self.now - 50)
        bad = dict(beat, data=dict(beat["data"], environment_snapshot_id=uuid4().hex))
        self.assertEqual(self.send(bad, {**self.headers, "Authorization": "Bearer " + "b" * 64}), 401)
        self.assertEqual(self.send(bad), 412)
        self.assertEqual(self.send(dict(beat, workspace=uuid4().hex)), 412)
        with self.app.database.connect() as db:
            self.assertEqual(patrol_rules.hook_status(db, self.now)[self.project]["sampled"], 0)
        self.assertEqual(self.send(beat), 201)
        self.assertEqual(self.send(beat), 201)
        with self.app.database.connect() as db:
            self.assertEqual(patrol_rules.hook_status(db, self.now)[self.project]["sampled"], 1)
            self.assertEqual(db.execute("SELECT checked_at FROM snapshot_checks").fetchone()[0], self.now - 50)
            self.assertEqual(db.execute("SELECT count(*) FROM reports").fetchone()[0], 1)

    def test_fallback_reuses_original_action_id_and_time(self):
        action = report("implementation", self.ws, self.now - 100, stage="config-export", outcome="success",
                        environment_snapshot_id=uuid4().hex)
        self.assertEqual(self.send(action), 412)
        del action["data"]["environment_snapshot_id"]
        self.assertEqual(self.send(action), 201)
        self.assertEqual(self.send(action), 200)
        with self.app.database.connect() as db:
            row = db.execute("SELECT reports,last_report_id,last_used FROM usage_rollups").fetchone()
            self.assertEqual(tuple(row), (1, action["id"], action["observed_at"]))
