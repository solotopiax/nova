"""统一快照第一期：v2 协议、事实投影和项目状态双读。"""

import tempfile
import time
import unittest
from pathlib import Path

import protocol
from database import Conflict, Database, digest


class UnifiedSnapshotTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.tmp.name) / "nova-issues.sqlite3")
        self.token = "t" * 32
        self.project = "p" * 32
        self.workspace = "c" * 32
        with self.db.connect() as db:
            db.execute(
                "INSERT INTO projects(id,name,team,token_hash,created_at,last_seen) VALUES (?,?,?,?,?,NULL)",
                (self.project, "Pixel Loop", "Weeknd", digest(self.token), int(time.time())),
            )

    def tearDown(self):
        self.tmp.cleanup()

    def snapshot(self, report_id, observed_at, framework, facts=()):
        return {
            "version": 1,
            "id": report_id,
            "workspace": self.workspace,
            "observed_at": observed_at,
            "kind": "snapshot",
            "data": {
                "framework": framework,
                "unity": "6000.4.3f1",
                "git_user_name": "taoye",
                "packages": [],
                "tools": {},
                "coverage": {},
                "editor_framework": framework,
                "schema": 2,
                "implementation": {
                    "tools": {"config": "configured", "pipify": "configured", "plugpals": "pending"},
                    "editor_framework": framework,
                    "sdk_packages": [],
                    "sdk_configs": [],
                },
                "facts": list(facts),
            },
        }

    def test_v2_snapshot_projects_workspace_and_facts(self):
        stamp = int(time.time())
        fact_id = "b" * 32
        event = self.snapshot("a" * 32, stamp, "0.7.26", [{
            "id": fact_id,
            "observed_at": stamp,
            "stage": "editor-module",
            "step": "asset",
            "outcome": "success",
            "calls": 2,
            "call_times": [stamp, stamp],
        }])
        protocol.validate_event(event)
        result = self.db.ingest(self.project, event, self.token)
        self.assertTrue(result[0])
        with self.db.connect() as db:
            reports = list(db.execute("SELECT id,kind FROM reports ORDER BY rowid"))
            facts = list(db.execute("SELECT fact_id,report_id FROM snapshot_facts ORDER BY fact_id"))
            fact = db.execute("SELECT fact_id,report_id FROM snapshot_facts WHERE fact_id=?", (fact_id,)).fetchone()
            usage = list(db.execute("SELECT report_id,operation,play_calls FROM implementation_usage"))
            summary = self.db.project_report_summary(db)
        self.assertEqual([row["kind"] for row in reports], ["snapshot", "implementation", "implementation"])
        self.assertEqual(len(facts), 2)
        self.assertEqual(fact["fact_id"], fact_id)
        self.assertEqual(fact["report_id"], fact_id)
        self.assertEqual(usage[0]["report_id"], fact_id)
        self.assertEqual(usage[0]["operation"], "editor-module")
        self.assertEqual(usage[0]["play_calls"], 2)
        self.assertEqual(summary["implementation"][0]["editor_framework"], "0.7.26")
        self.assertEqual(summary["implementation"][0]["tools"]["config"], "configured")
        self.assertEqual(summary["snapshot_states"][0]["snapshot_id"], "a" * 32)
        self.assertEqual(summary["snapshot_states"][0]["git_user_name"], "taoye")
        self.assertEqual(summary["snapshot_states"][0]["implementation"]["editor_framework"], "0.7.26")
        detail = self.db.project_detail(self.project)
        self.assertEqual(detail["snapshot_states"][0]["snapshot_id"], "a" * 32)
        self.assertEqual(detail["snapshot_states"][0]["git_user_name"], "taoye")
        self.assertEqual(detail["snapshot_states"][0]["implementation"]["tools"]["config"], "configured")

    def test_latest_v2_snapshot_wins_over_legacy_implementation(self):
        stamp = int(time.time())
        legacy = {
            "version": 1,
            "id": "1" * 32,
            "workspace": self.workspace,
            "observed_at": stamp - 60,
            "kind": "implementation",
            "data": {
                "framework": "0.7.24",
                "unity": "6000.4.3f1",
                "stage": "workspace",
                "tools": {"config": "configured", "pipify": "configured", "plugpals": "pending"},
                "editor_framework": "0.7.24",
                "sdk_packages": [],
                "sdk_configs": [],
            },
        }
        self.db.ingest(self.project, legacy, self.token)
        self.db.ingest(self.project, self.snapshot("2" * 32, stamp, "0.7.26"), self.token)
        with self.db.connect() as db:
            summary = self.db.project_report_summary(db)
        latest = summary["implementation"][0]
        self.assertEqual(latest["observed_at"], stamp)
        self.assertEqual(latest["editor_framework"], "0.7.26")
        self.assertEqual(latest["framework"], "0.7.26")

    def test_latest_snapshot_version_overrides_older_implementation_column(self):
        stamp = int(time.time())
        legacy = {
            "version": 1,
            "id": "1" * 32,
            "workspace": self.workspace,
            "observed_at": stamp - 60,
            "kind": "implementation",
            "data": {
                "framework": "0.7.24",
                "unity": "6000.4.3f1",
                "stage": "workspace",
                "tools": {"config": "configured", "pipify": "configured", "plugpals": "pending"},
                "editor_framework": "0.7.24",
                "sdk_packages": [],
                "sdk_configs": [],
            },
        }
        snapshot = self.snapshot("2" * 32, stamp, "0.7.26")
        snapshot["data"].pop("schema")
        snapshot["data"].pop("implementation")
        snapshot["data"].pop("facts")
        self.db.ingest(self.project, legacy, self.token)
        self.db.ingest(self.project, snapshot, self.token)
        with self.db.connect() as db:
            latest = self.db.project_report_summary(db)["implementation"][0]
        self.assertEqual(latest["observed_at"], stamp - 60)
        self.assertEqual(latest["editor_framework"], "0.7.26")

    def test_snapshot_states_expose_latest_workspace_state(self):
        stamp = int(time.time())
        self.db.ingest(self.project, self.snapshot("a" * 32, stamp, "0.7.24"), self.token)
        self.db.ingest(self.project, self.snapshot("b" * 32, stamp + 1, "0.7.26"), self.token)
        with self.db.connect() as db:
            summary = self.db.project_report_summary(db)["snapshot_states"][0]
        self.assertEqual(summary["snapshot_id"], "b" * 32)
        self.assertEqual(summary["implementation"]["editor_framework"], "0.7.26")
        detail = self.db.project_detail(self.project)["snapshot_states"][0]
        self.assertEqual(detail["snapshot_id"], "b" * 32)
        self.assertEqual(detail["implementation"]["editor_framework"], "0.7.26")

    def test_duplicate_snapshot_does_not_duplicate_projection(self):
        stamp = int(time.time())
        event = self.snapshot("a" * 32, stamp, "0.7.26")
        first = self.db.ingest(self.project, event, self.token)
        second = self.db.ingest(self.project, event, self.token)
        self.assertTrue(first[0])
        self.assertFalse(second[0])
        with self.db.connect() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM reports").fetchone()[0], 2)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM snapshot_facts").fetchone()[0], 1)

    def test_legacy_snapshot_is_unchanged(self):
        event = self.snapshot("a" * 32, int(time.time()), "0.7.26")
        event["data"].pop("schema")
        event["data"].pop("implementation")
        event["data"].pop("facts")
        protocol.validate_event(event)
        self.db.ingest(self.project, event, self.token)
        with self.db.connect() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM reports").fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM snapshot_facts").fetchone()[0], 0)

    def test_fact_id_reuse_with_different_content_is_rejected(self):
        stamp = int(time.time())
        fact_id = "b" * 32
        first = self.snapshot("a" * 32, stamp, "0.7.26", [{
            "id": fact_id, "observed_at": stamp, "stage": "editor-module", "step": "asset", "outcome": "success",
        }])
        second = self.snapshot("c" * 32, stamp + 1, "0.7.26", [{
            "id": fact_id, "observed_at": stamp + 1, "stage": "editor-module", "step": "asset", "outcome": "failed",
        }])
        self.db.ingest(self.project, first, self.token)
        with self.assertRaises(Conflict):
            self.db.ingest(self.project, second, self.token)

    def test_fact_cannot_be_newer_than_snapshot(self):
        stamp = int(time.time())
        event = self.snapshot("a" * 32, stamp, "0.7.26", [{
            "id": "b" * 32,
            "observed_at": stamp + 1,
            "stage": "editor-module",
            "step": "asset",
            "outcome": "success",
        }])
        with self.assertRaises(protocol.InvalidInput):
            protocol.validate_event(event)


if __name__ == "__main__":
    unittest.main()
