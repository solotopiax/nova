"""批次 3b。真实 SQLite、HTTP 登录与只读凭据，包仓库使用本地确定性夹具。"""

from contextlib import closing
import json
import sqlite3
import time
import unittest
from unittest.mock import patch
import uuid

from maintenance import archive_batch
from monitor import LATEST_FRAMEWORK_PACKAGE, Monitor
from patrol_rules import DAY
from protocol import HOOK_EVENTS, HOST_EVENTS
from registries import REGISTRIES
from test_heartbeat import work_time
import test_nova_issues as fixtures


class PatrolTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.IssuesTest.setUpClass()

    def setUp(self):
        self.service = fixtures.IssuesTest()
        self.addCleanup(self.service.doCleanups)
        self.service.setUp()
        self.server = self.service.server
        self.db = self.service.database
        self.monitor = self.server.monitor
        self.monitor.latest_framework = None
        self.reader = {"Authorization": "Bearer " + self.monitor.create_token("巡检", "taoye")}
        self.session = self.service.login()
        self.now = int(time.time())
        self.ws = uuid.uuid4().hex
        self.project = "project-a"

    def read(self, path, status=200):
        code, body, _ = self.service.http("/api/read/" + path, headers=self.reader)
        self.assertEqual(code, status, body)
        return body

    def patrol(self, at=None):
        with patch("monitor.time.time", return_value=at or self.now):
            self.monitor.patrol()
        result = self.read("projects/" + self.project)
        self.health = result["health"]
        return {item["rule"]: item for item in result["alerts"]}

    def report(self, kind, data, at=None, workspace=None):
        event = {"version": 1, "id": uuid.uuid4().hex, "workspace": workspace or self.ws,
                 "observed_at": at or self.now, "kind": kind, "data": {"framework": "0.7.29", **data}}
        status, body, _ = self.service.ingest(event)
        self.assertEqual(status, 201, body)

    def snap(self, at=None, workspace=None, **fields):
        self.report("snapshot", {"unity": "6000.4.2f1", "packages": [], "tools": {}, "coverage": {},
                                 "point_in_time": True, **fields}, at, workspace)

    def hooks(self, state, **kwargs):
        self.snap(codex_hooks="complete", codex_hook_counts={"added": 6, "expected": 6},
                  codex_hook_events=dict.fromkeys(HOST_EVENTS, "ready") | {"stop": state}, **kwargs)

    def usage(self, module, at=None, workspace=None):
        self.report("usage", {"module": module, "operation": "export", "entry": "skill",
                              "source": "codex", "outcome": "success"}, at, workspace)

    def beat(self, at=None, framework="0.7.29", failures=()):
        self.monitor.record_heartbeat(self.project, {"workspace": self.ws, "observed_at": at or self.now,
            "data": {"reporter": "tester", "framework": framework, "unity": "6000.4.2f1",
                     "os": "macos", "failure_reasons": failures}})

    def external(self):
        self.snap(git_user_name="tester")
        member, = self.read("members")["members"]
        self.assertEqual(self.service.http("/api/maintainer/identity/member", {
            "id": member["id"], "previous_team": "QA", "previous_role": "", "team": "O组", "role": "",
        }, self.session)[0], 200)

    def test_real_registry_adapter_semver_and_independent_major_fix(self):
        self.monitor.latest_framework = self.server.latest_framework_version
        registry = self.server.registry_versions
        name = LATEST_FRAMEWORK_PACKAGE
        package = (REGISTRIES["internal"], name)
        versions = ["0.7.24", "0.7.25", "0.7.27", "0.7.27+build", "0.8.0-rc.1", "0.8.0", "1.0.0"]
        self.snap(editor_framework="0.7.24")
        self.monitor.settings["major_fix_versions"] = ["0.7.27"]
        with patch.object(registry, "for_packages", return_value={
                name: {"registry": "internal", "latest": "0.8.0"}}), patch.object(
                registry, "package_metadata", return_value=({package: dict.fromkeys(versions)}, False)) as metadata:
            alerts = self.patrol()
            self.assertEqual(metadata.call_args.args[0], [package])
            self.assertEqual(alerts["version-lag"]["severity"], "medium")
            self.assertEqual(alerts["major-fix"]["severity"], "high")
            lag = self.health["version_lag"]
            self.assertEqual(lag["versions"], ["0.7.25", "0.7.27", "0.8.0"])
            self.assertEqual(lag["release_count"], 3)
            self.assertTrue(any("Reloading Domain" in text for text in lag["missed_fixes"]))
            self.beat(framework="0.7.25")
            alerts = self.patrol()
            self.assertNotIn("version-lag", alerts)
            self.assertEqual(self.health["version_lag"]["release_count"], 2)
            self.assertIn("major-fix", alerts)
            self.beat(framework="0.8.0")
            self.assertFalse(self.patrol())

    def test_unknown_release_or_registry_outage_is_not_confirmation(self):
        self.monitor.latest_framework = lambda: "0.7.29"
        self.monitor.framework_releases = lambda: ("0.7.24", "0.7.25", "0.7.27", "0.7.29")
        self.beat(framework="0.7.24")
        alert = self.patrol()["version-lag"]
        self.monitor.act(alert["id"], "assign", "taoye", assignee="维护人")
        for installed in ("0.7.21", "0.7.24-beta.1", "unknown"):
            self.beat(framework=installed)
            self.assertNotIn("version-lag", self.patrol())
        self.monitor.framework_releases = lambda: None
        self.beat(framework="0.7.24")
        self.assertNotIn("version-lag", self.patrol())
        self.assertIsNone(self.health["version_lag"]["release_count"])
        self.assertTrue(self.health["version_lag"]["missed_fixes"])
        self.assertEqual(self.monitor.timeline(alert["id"])["status"], "assigned")

    def test_hook_matching_five_not_six_and_unknown_does_not_resolve(self):
        self.hooks("ready")
        self.assertNotIn("hook-trust", self.patrol())
        self.hooks("disabled_unapproved")
        alert = self.patrol()["hook-trust"]
        self.assertEqual(alert["severity"], "medium")
        gap, = alert["evidence"]["gaps"]
        self.assertEqual((gap["installed"], gap["trusted"], gap["unapproved"]), (5, 4, ["stop"]))
        self.monitor.act(alert["id"], "notify", "taoye")
        self.hooks("ready", workspace=uuid.uuid4().hex)
        for state in ("disabled", "trust_unknown", "global_disabled", "host_missing"):
            self.hooks(state)
            self.assertNotIn("hook-trust", self.patrol())
        self.snap()
        self.assertNotIn("hook-trust", self.patrol())
        self.assertEqual(self.monitor.timeline(alert["id"])["status"], "notified")
        self.hooks("ready")
        self.patrol()
        self.assertEqual(self.monitor.timeline(alert["id"])["status"], "resolved")

    def test_partial_install_requires_matching_evidence_and_recent_samples(self):
        counts = {"added": 5, "expected": 6}
        events = dict.fromkeys(HOST_EVENTS, "ready") | {"stop": "unapproved"}
        fields = {"codex_hooks": "incomplete", "codex_hook_counts": counts, "codex_hook_events": events}
        self.snap(**fields)
        self.assertNotIn("hook-trust", self.patrol())
        evidence = dict.fromkeys(HOOK_EVENTS, "verified") | {"config": "ready", "prepare": "current"}
        self.snap(**fields, codex_hook_evidence=evidence | {"Stop": "missing_entry"})
        self.assertNotIn("hook-trust", self.patrol())
        self.snap(**fields, codex_hook_evidence=evidence | {"UnityMcp": "missing_entry"})
        self.assertIn("hook-trust", self.patrol())
        self.assertNotIn("hook-trust", self.patrol(self.now + 31 * DAY))

    def test_removed_hook_is_not_evidence_of_reauthorization(self):
        self.hooks("unapproved")
        alert = self.patrol()["hook-trust"]
        evidence = dict.fromkeys(HOOK_EVENTS, "verified") | {"config": "ready", "prepare": "current"}
        self.snap(codex_hooks="incomplete", codex_hook_counts={"added": 5, "expected": 6},
                  codex_hook_events=dict.fromkeys(HOST_EVENTS, "ready") | {"stop": "definition_missing"},
                  codex_hook_evidence=evidence | {"Stop": "missing_entry"})
        self.assertNotIn("hook-trust", self.patrol())
        self.assertEqual(self.monitor.timeline(alert["id"])["status"], "open")
        self.hooks("ready")
        self.patrol()
        self.assertEqual(self.monitor.timeline(alert["id"])["status"], "resolved")
        self.assertIsNone(self.monitor.act(alert["id"], "notify", "taoye"))

    def test_cold_boundary_catalog_play_recovery_and_api(self):
        self.usage("table", self.now - 30 * DAY)
        self.usage("sound", self.now - 30 * DAY + 1)
        self.usage("business-only", self.now - 60 * DAY)
        self.usage("persist", self.now - 40 * DAY)
        self.usage("persistence")
        row = self.patrol()["cold-modules"]
        self.assertEqual(row["severity"], "low")
        cold, = self.read("cold-modules")["cold_modules"]
        self.assertEqual((cold["project"], cold["module"], cold["inactive_days"]), (self.project, "table", 30))
        self.report("implementation", {"unity": "6000.4.2f1", "stage": "editor-module",
                                       "outcome": "success", "step": "table", "calls": 3})
        self.assertNotIn("cold-modules", self.patrol())
        self.assertEqual(self.read("cold-modules")["cold_modules"], [])

    def test_cold_suppression_inactive_project_legacy_archive_and_cross_group(self):
        with patch("compact_usage.record_usage", return_value=False):
            self.usage("table", self.now - 40 * DAY)
        self.assertNotIn("cold-modules", self.patrol())
        self.assertEqual(archive_batch(self.db, self.now + 32 * DAY), 1)
        self.usage("sound", workspace=uuid.uuid4().hex)
        self.assertIn("cold-modules", self.patrol())
        self.external()
        self.assertNotIn("cold-modules", self.patrol())

    def test_cross_ratio_strict_threshold_unknowns_and_screening(self):
        self.external()
        for _ in range(4):
            self.usage("table", workspace=uuid.uuid4().hex)
        self.assertNotIn("cross-group", self.patrol())
        ratio = self.health["cross_group_ratio"]
        self.assertEqual((ratio["active"], ratio["external"], ratio["unclaimed"], ratio["ratio"]), (5, 1, 4, 0.2))
        self.monitor.settings["cross_group_percent"] = 19
        self.assertEqual(self.patrol()["cross-group"]["severity"], "low")
        self.assertNotIn("cross-group", self.patrol(self.now + 31 * DAY))
        self.assertIsNone(self.health["cross_group_ratio"])
        self.patrol()
        self.db.set_project_screening(self.project, True, False)
        self.assertFalse(self.read("alerts")["alerts"])
        self.read("alerts/cross-group:project-a/timeline", 404)

    def test_settings_health_restart_and_limits(self):
        path = self.monitor.path.with_name("monitor.json")
        for bad in ({"cold_module_days": False}, {"version_lag_releases": 0},
                    {"cross_group_percent": 101}, {"major_fix_versions": ["1.2.3-dev"]}):
            path.write_text(json.dumps(bad))
            with self.assertRaises(ValueError):
                Monitor(self.db, self.monitor.path)
        settings = {"cold_module_days": 7, "version_lag_releases": 1, "cross_group_percent": 100,
                    "major_fix_versions": ["0.7.29"]}
        path.write_text(json.dumps(settings))
        self.monitor = self.server.monitor = Monitor(self.db, self.monitor.path, lambda: "0.7.29",
                                                     framework_releases=lambda: ("0.7.28", "0.7.29"))
        active = self.service.http("/health")[1]["monitor_settings"]
        self.assertEqual({key: active[key] for key in settings}, settings)
        self.usage("table", self.now - 8 * DAY)
        self.usage("sound")
        self.beat(framework="0.7.28")
        self.assertEqual(set(self.patrol()), {"version-lag", "major-fix", "cold-modules"})

    @patch("monitor.time.time", work_time)
    def test_timeline_discovery_recheck_ignore_expiry_recovery_and_recurrence(self):
        self.now = work_time()
        self.beat(self.now - 7 * DAY)
        alert = self.patrol()["stream-broken"]
        self.assertEqual(alert["severity"], "high")
        self.patrol()
        path = "alerts/stream-broken%3Aproject-a/timeline"
        for route in ("cold-modules", path):
            self.assertEqual(self.service.http("/api/read/" + route)[0], 401)
        self.assertEqual(self.service.http("/api/maintainer/" + path, headers=self.reader)[0], 401)
        def act(action, **fields):
            status, body, _ = self.service.http("/api/maintainer/alert-action",
                {"id": alert["id"], "action": action, **fields}, self.session)
            self.assertEqual(status, 200, body)
        act("assign", assignee="测试", note="跟进")
        act("notify")
        self.patrol()
        self.patrol()
        act("ignore", days=1)
        self.assertEqual(len(self.monitor.workbench()["ignored"]), 1)
        self.patrol(self.now + 2 * DAY)
        self.beat(self.now + 2 * DAY)
        self.patrol(self.now + 2 * DAY)
        result = self.read(path)
        self.assertEqual(result["status"], "resolved")
        events = result["events"]
        self.assertEqual([e["action"] for e in events],
                         ["discovered", "assign", "notify", "rechecked", "ignore", "reopen", "verified", "resolved"])
        self.assertEqual(events[1]["context"]["assignee"], "测试")
        self.assertGreater(events[5]["elapsed_seconds"], 86000)
        self.assertEqual(self.service.http("/api/maintainer/" + path, headers=self.session)[1], result)
        restored = Monitor(self.db, self.monitor.path)
        self.assertEqual(restored.timeline(alert["id"]), result)
        self.patrol(self.now + 9 * DAY)
        again = self.read(path)
        self.assertEqual((again["status"], again["events"][-1]["action"]), ("open", "discovered"))

    def test_manual_resolve_does_not_stay_in_queue_or_duplicate_discovery(self):
        alert = self.patrol()["no-heartbeat"]
        self.monitor.act(alert["id"], "resolve", "taoye", note="已核对")
        self.patrol()
        self.assertFalse(self.monitor.workbench()["alerts"])
        self.beat()
        self.patrol()
        result = self.monitor.timeline(alert["id"])
        self.assertEqual([e["action"] for e in result["events"]],
                         ["discovered", "resolve", "rechecked", "verified"])
        self.assertEqual(self.monitor.alert_history()[0]["updated_by"], "taoye")
        self.db.set_project_screening(self.project, True, False)
        self.assertFalse(self.monitor.alert_history())

    def test_legacy_monitor_schema_and_token_rollback(self):
        with closing(self.monitor.connect()) as db, db:
            db.execute("ALTER TABLE alert_events DROP COLUMN context")
            db.execute("ALTER TABLE alert_states DROP COLUMN pending_hooks")
            db.execute("""INSERT INTO alert_states(alert_id,status,updated_at)
                          VALUES('stream-broken:project-a','assigned',1)""")
            db.execute("""INSERT INTO alert_events(alert_id,action,actor,detail,created_at)
                          VALUES('stream-broken:project-a','assign','taoye','旧记录',1)""")
        self.monitor = self.server.monitor = Monitor(self.db, self.monitor.path)
        self.beat()
        original = self.monitor._auto_resolve
        def fail(*args):
            original(*args)
            raise sqlite3.OperationalError("rollback")
        with patch.object(self.monitor, "_auto_resolve", side_effect=fail), self.assertRaises(sqlite3.OperationalError):
            self.monitor.patrol()
        path = "alerts/stream-broken:project-a/timeline"
        self.assertEqual([e["action"] for e in self.read(path)["events"]], ["assign"])
        self.patrol()
        self.assertEqual([e["action"] for e in self.read(path)["events"]], ["assign", "verified", "resolved"])
