"""统一快照第一期：v2 协议、事实投影和项目状态双读。"""

import json
import tempfile
import time
import unittest
from pathlib import Path

import protocol
from database import Conflict, Database, digest, encoded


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
        }, {"id": "f" * 32, "observed_at": stamp, "stage": "config-export", "outcome": "failed"}])
        protocol.validate_event(event)
        result = self.db.ingest(self.project, event, self.token)
        self.assertTrue(result[0])
        with self.db.connect() as db:
            reports = list(db.execute("SELECT id,kind FROM reports ORDER BY rowid"))
            facts = list(db.execute("SELECT fact_id,report_id FROM snapshot_facts ORDER BY fact_id"))
            fact = db.execute("SELECT fact_id,report_id FROM snapshot_facts WHERE fact_id=?", (fact_id,)).fetchone()
            usage = list(db.execute("SELECT last_report_id,operation,play_calls FROM usage_rollups"))
            self.assertEqual(db.execute("SELECT COUNT(*) FROM play_call_spans").fetchone()[0], 0)
            self.assertEqual(json.loads(db.execute("SELECT payload FROM reports WHERE kind='snapshot'").fetchone()[0]),
                             event["data"])
            self.assertEqual(tuple(db.execute("SELECT report_id,operation,outcome FROM implementation_usage").fetchone()),
                             ("f" * 32, "config-export", "failed"))
            summary = self.db.project_report_summary(db)
        self.assertEqual([row["kind"] for row in reports], ["snapshot", "implementation", "implementation"])
        self.assertEqual(len(facts), 3)
        self.assertEqual(fact["fact_id"], fact_id)
        self.assertEqual(fact["report_id"], event["id"])
        self.assertEqual(usage[0]["last_report_id"], fact_id)
        self.assertEqual(usage[0]["operation"], "editor-module")
        self.assertEqual(usage[0]["play_calls"], 2)
        self.assertEqual(summary["implementation"][0]["editor_framework"], "0.7.26")
        self.assertEqual(summary["implementation"][0]["tools"]["config"], "configured")
        self.assertEqual(summary["snapshot_states"][0]["snapshot_id"], "a" * 32)
        self.assertEqual(summary["snapshot_states"][0]["fact_count"], 3)
        self.assertEqual(summary["snapshot_states"][0]["git_user_name"], "taoye")
        self.assertEqual(summary["snapshot_states"][0]["implementation"]["editor_framework"], "0.7.26")
        detail = self.db.project_detail(self.project)
        self.assertEqual(detail["snapshot_states"][0]["snapshot_id"], "a" * 32)
        self.assertEqual(detail["snapshot_states"][0]["git_user_name"], "taoye")
        self.assertEqual(detail["snapshot_states"][0]["implementation"]["tools"]["config"], "configured")

    def test_replayed_pre_upgrade_play_projection_is_not_recounted(self):
        stamp = int(time.time()) - 10
        raw = dict(stage="editor-module", framework="0.7.31", unity="6000.4.3f1", step="asset",
                   outcome="success", calls=2, call_times=[stamp, stamp])
        fact = dict(raw, id="b" * 32, observed_at=stamp)
        # 旧快照投影的摘要只有正文。保留已有证据，也不能把它再累加一次。
        with self.db.connect() as db:
            db.execute("INSERT INTO reports VALUES (?,?,?,?,?,?,?,?,NULL)",
                       (self.project, fact["id"], self.workspace, "implementation", digest(encoded(raw)),
                        encoded(raw), stamp, stamp))
        event = self.snapshot("a" * 32, stamp + 5, "0.7.31", [fact])
        self.db.ingest(self.project, protocol.validate_event(event), self.token)
        with self.db.connect() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM usage_rollups").fetchone()[0], 0)
            self.assertEqual(db.execute("SELECT play_calls FROM implementation_usage").fetchone()[0], 2)
        event["id"] = "c" * 32
        fact["observed_at"] += 1
        with self.assertRaises(Conflict):
            self.db.ingest(self.project, event, self.token)
        with self.assertRaises(protocol.InvalidInput):
            protocol.validate_event(event)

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

    def test_bridge_keepalive_refreshes_connection_without_changing_snapshot_or_unread(self):
        stamp = int(time.time()) - 650
        state = {"stage": "unity-mcp-connection", "provider_version": "10.3.0", "state": "connected"}
        snapshot = self.snapshot("a" * 32, stamp, "0.7.29",
                                 [dict(state, id="b" * 32, observed_at=stamp - 5)])
        protocol.validate_event(snapshot)
        self.db.ingest(self.project, snapshot, self.token)
        unread = self.db.overview(30)["activity_totals"]
        pulse = dict(snapshot, kind="implementation", id="c" * 32, observed_at=stamp + 600,
                     data=dict(state, framework="0.7.29", unity="6000.4.3f1"))
        protocol.validate_event(pulse)
        self.db.ingest(self.project, pulse, self.token)
        self.db.ingest(self.project, dict(pulse, id="d" * 32, observed_at=stamp + 300), self.token)
        detail = self.db.project_detail(self.project)
        self.assertEqual(detail["unity_mcp_connections"][0]["observed_at"], stamp + 600)
        self.assertEqual([r["observed_at"] for r in detail["snapshots"]], [stamp])
        self.assertEqual(self.db.overview(30)["activity_totals"], unread)

    def test_delayed_events_keep_capture_times_and_never_refresh_project_to_arrival_time(self):
        latest = int(time.time()) - 2 * 86400
        snapshot = self.snapshot("a" * 32, latest, "0.7.31")
        snapshot["data"].update(point_in_time=True, capture_started_at=latest - 8)
        protocol.validate_event(snapshot)
        created, _, received = self.db.ingest(self.project, snapshot, self.token)
        self.assertTrue(created)
        self.assertGreater(received, latest + 86400)
        self.assertEqual(self.db.ingest(self.project, snapshot, self.token), (False, None, received))
        older = self.snapshot("b" * 32, latest - 300, "0.7.29")
        self.db.ingest(self.project, older, self.token)
        usage = {"framework": "0.7.29", "module": "table", "operation": "nova-project-export-tables",
                 "source": "codex", "entry": "skill", "outcome": "success"}
        self.db.ingest(self.project, dict(older, id="c" * 32, kind="usage", data=usage), self.token)
        overview = self.db.overview(30)
        self.assertEqual(overview["snapshot_count_24h"], 0)
        self.assertEqual(overview["projects"][0]["last_seen"], latest)
        detail = self.db.project_detail(self.project)
        self.assertEqual([r["observed_at"] for r in detail["snapshots"]], [latest, latest - 300])
        self.assertEqual(detail["snapshots"][0]["data"]["capture_started_at"], latest - 8)
        with self.db.connect() as db:
            db.execute("UPDATE projects SET last_seen=?", (received,))  # 模拟旧库曾使用收件时间
            db.execute("PRAGMA user_version=19")
        reopened = Database(self.db.path)
        self.assertEqual(reopened.project_detail(self.project)["project"]["last_seen"], latest)
        reopened.ingest(self.project, dict(older, id="d" * 32, kind="usage", data=usage,
                                           observed_at=latest + 60), self.token)
        self.assertEqual(reopened.overview(30)["projects"][0]["last_seen"], latest + 60)

    def test_issue_and_task_details_sort_by_occurrence_before_limiting(self):
        latest = int(time.time()) - 300
        issue = {"code": "sdk-case", "area": "sdk", "source": "editor", "framework": "0.7.29",
                 "title": "启动未完成", "summary": "启动阶段等待。", "expected": "插件应返回终态。",
                 "actual": "初始化仍在等待。", "priority": "P1",
                 "evidence": [{"source": "editor.preload", "detail": "阶段状态仍在等待。"}]}
        for index, at in enumerate((latest, latest - 300)):
            event = self.snapshot(str(index) * 32, at, "0.7.29")
            _, issue_id, _ = self.db.ingest(self.project, dict(event, kind="issue", data=issue), self.token)
            self.db.ingest(self.project, dict(event, id=str(index + 2) * 32, kind="task",
                           data={"framework": "0.7.29", "unity": "6000.4.0f1"}), self.token)
        for rows in (self.db.issue_detail(issue_id)["occurrences"], self.db.project_detail(self.project)["tasks"]):
            self.assertEqual([r["observed_at"] for r in rows], [latest, latest - 300])
        self.assertEqual(self.db.overview(30)["codex_activity"][0]["last_report"], latest)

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
