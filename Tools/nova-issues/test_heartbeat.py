"""从真实 HTTP 入口验证 v2 心跳、工作区凭据、断流和只读项目详情。"""

from contextlib import closing
from datetime import datetime
import json
from pathlib import Path
import sqlite3
import threading
import time
import unittest
from unittest.mock import patch
import uuid

from monitor import Monitor
from report_time import BEIJING
import test_nova_issues as fixtures


def work_time():
    """冻结在普通周二下午，避免本机时间、双休日或午休改变时段样本。"""
    return int(datetime(2026, 12, 15, 16, 0, tzinfo=BEIJING).timestamp())


class HeartbeatTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.IssuesTest.setUpClass()

    def setUp(self):
        self.service = fixtures.IssuesTest()
        self.addCleanup(self.service.doCleanups)
        # 监控库与主库共用测试临时目录，避免写入本机数据或访问真实包仓库。
        with patch("serve.Monitor", lambda database, path, latest_framework, framework_releases:
                   Monitor(database, database.path.with_name(path.name))):
            self.service.setUp()
        self.monitor = self.service.server.monitor
        self.project = "auto-" + uuid.uuid4().hex
        self.workspace = uuid.uuid4().hex
        self.token = "a" * 64

    def send(self, *, token=None, project=None, workspace=None, stamp=None, failures=None, ordinary=False,
             framework="0.7.29", os="macos"):
        event = self.service.sample_issue()
        event["workspace"] = workspace or self.workspace
        if not ordinary:
            event.update(version=2, kind="heartbeat", observed_at=stamp or int(time.time()),
                         data={"framework": framework, "unity": "6000.4.2f1", "reporter": "tester",
                               "os": os, "session": "editor"})
            if failures is not None:
                event["data"]["failure_reasons"] = failures
        path = "/api/v1/auto-reports" if ordinary else "/api/v1/heartbeats"
        return self.service.http(path, {"name": "心跳项目", "report": event},
                                 {"X-Nova-Project": project or self.project,
                                  "Authorization": "Bearer " + (token or self.token)})[0]

    def test_activity_and_keepalive_refresh_only_the_matching_observations(self):
        """经真实心跳入口核对时间、身份、原记录和后续断开。"""
        self.assertTrue(self.service.http("/health")[1]["snapshot_activity_v1"])
        at = int(time.time()) - 1800
        version = {"framework": "0.7.32", "unity": "6000.4.2f1"}

        def post(kind, stamp, data, workspace=None):
            event = dict(kind=kind, version=2 if kind == "heartbeat" else 1, workspace=workspace or self.workspace,
                         id=uuid.uuid4().hex, observed_at=stamp, data=version | data)
            path = "/api/v1/heartbeats" if kind == "heartbeat" else "/api/v1/auto-reports"
            code = self.service.http(path, {"name": "活动复核", "report": event},
                                     {"X-Nova-Project": self.project, "Authorization": "Bearer " + self.token})[0]
            return code, event["id"]

        code, snap = post("snapshot", at, {"packages": [], "tools": {}, "coverage": {}, "git_user_name": "tester"})
        self.assertEqual(code, 201)
        bridge = dict(stage="unity-mcp-connection", state="connected", provider_version="10.3.0")
        code, report = post("implementation", at + 1, bridge)
        self.assertEqual(code, 201)
        base = dict(reporter="tester", os="macos", session="editor")
        activity = dict(codex="observed", codex_runtime={"callbacks": {"stop": at + 295}})
        pulse = dict(base, environment_snapshot_id=snap, environment_checked_at=at + 300,
                     snapshot_activity=activity, mcp_keepalive=dict(observed_at=at + 301, report_id=report))
        self.assertEqual(post("heartbeat", at + 360, pulse)[0], 201)
        self.assertEqual(post("heartbeat", at + 180, dict(pulse, environment_checked_at=at + 170,
                              snapshot_activity={"codex": "unverified"},
                              mcp_keepalive=dict(report_id=report, observed_at=at + 120)))[0], 201)
        self.assertEqual(post("heartbeat", at + 400, dict(pulse, environment_checked_at=at + 290))[0], 400)
        self.assertEqual(post("heartbeat", at + 400, dict(base, snapshot_activity=activity))[0], 400)
        self.assertEqual(post("heartbeat", at + 400, dict(pulse, snapshot_activity={"extra": "bad"}))[0], 400)
        self.assertEqual(post("heartbeat", at + 400, dict(pulse, environment_snapshot_id=uuid.uuid4().hex))[0], 412)
        self.assertEqual(post("heartbeat", at + 400, dict(base, mcp_keepalive=dict(report_id=report, observed_at=at + 450)))[0], 400)
        self.assertEqual(post("heartbeat", at + 400, dict(base, mcp_keepalive=pulse["mcp_keepalive"]), uuid.uuid4().hex)[0], 201)
        detail = self.service.database.project_detail(self.project)
        self.assertEqual(detail["unity_mcp_connections"][0]["observed_at"], at + 301)
        with self.service.database.connect() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM reports").fetchone()[0], 2)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM mcp_keepalive").fetchone()[0], 1)
            row = db.execute("SELECT observed_at,payload FROM snapshot_activity").fetchone()
            self.assertEqual((row[0], json.loads(row[1])), (at + 300, activity))
            self.assertNotIn("codex_runtime", json.loads(db.execute("SELECT payload FROM reports WHERE id=?", (snap,)).fetchone()[0]))
        self.assertEqual(post("implementation", at + 500, dict(bridge, state="disconnected"))[0], 201)
        self.assertEqual(post("heartbeat", at + 720, dict(base, mcp_keepalive=dict(report_id=report, observed_at=at + 601)))[0], 201)
        detail = self.service.database.project_detail(self.project)
        self.assertEqual(detail["unity_mcp_connections"][0]["observed_at"], at + 500)
        self.assertEqual(detail["unity_mcp_connections"][0]["data"]["state"], "disconnected")

    def test_registered_workspace_requires_matching_bearer(self):
        self.assertEqual(self.send(ordinary=True), 201)
        self.assertEqual(self.send(token=f'"{self.token}"'), 401)
        self.assertEqual(self.send(token="b" * 64), 401)
        self.assertEqual(self.send(project="auto-" + uuid.uuid4().hex), 401)
        self.assertEqual(self.send(), 201)
        with closing(self.monitor.connect()) as db:
            rows = db.execute("SELECT project, workspace FROM heartbeats")
            self.assertEqual(list(map(tuple, rows)), [(self.project, self.workspace)])

    def send_profile(self, stamp, *, workspace=None, token=None, event_id=None, **profile):
        """用不随现场改名的登记名模拟旧工作区，只有心跳正文表示这次实际采集值。"""
        event = dict(version=2, kind="heartbeat", id=event_id or uuid.uuid4().hex,
                     workspace=workspace or self.workspace, observed_at=stamp,
                     data=dict(framework="0.7.37", unity="6000.4.2f1", os="windows",
                               reporter="tester", session="editor", **profile))
        return self.service.http("/api/v1/heartbeats", {"name": "Prototype", "report": event},
                                 {"X-Nova-Project": self.project, "Authorization": "Bearer " + (token or self.token)})[0]

    def test_live_project_settings_ignore_stale_clones_and_preserve_identity(self):
        """同一工程按平台独立更正，旧版本、旧分支重复心跳、重放和未授权更新不能回退。"""
        self.assertTrue(self.service.http("/health")[1]["workspace_device_v1"])
        now = int(time.time()) - 200
        old = dict(project_name="Prototype", application_identifiers={"Android": "com.test.old", "iOS": "com.test.ios"})
        updated = dict(project_name="Pixel Loop", application_identifiers={"Android": "com.test.new"})
        other = uuid.uuid4().hex
        self.assertEqual(self.send_profile(now, **old), 201)
        self.assertEqual(self.send_profile(now+1, workspace=other, **old), 201)
        self.service.database.update_team(self.project, "QA", "")
        self.monitor.patrol()
        event_id = uuid.uuid4().hex
        self.assertEqual(self.send_profile(now+10, event_id=event_id, **updated), 201)
        self.assertEqual(self.send_profile(now+2, project_name="Too late"), 201)
        self.assertEqual(self.send_profile(now+11, workspace=other, **old), 201)
        self.assertEqual(self.send_profile(now+12, workspace=uuid.uuid4().hex, **old), 201)
        self.assertEqual(self.send_profile(now+13, event_id=event_id, **old), 201)
        self.assertEqual(self.send_profile(now+14, token="b"*64, **old), 401)
        self.assertEqual(self.send(stamp=now+15), 201)
        detail = self.service.database.project_detail(self.project)
        self.assertEqual((detail["project"]["name"], detail["project"]["team"]), ("Pixel Loop", "QA"))
        live = self.monitor.snapshot()
        self.assertEqual(next(p["name"] for p in live["projects"] if p["id"] == self.project), "Pixel Loop")
        self.assertTrue(all(a["project_name"] == "Pixel Loop" for a in live["alerts"] if a["project"] == self.project))
        self.assertEqual(detail["application_identifiers"], {"Android": "com.test.new", "iOS": "com.test.ios"})
        with self.service.database.connect() as db:
            revision = db.execute("SELECT revision FROM dashboard_clock").fetchone()[0]
        self.assertEqual(self.send_profile(now+16, application_identifiers={"iOS": "com.test.ios2"}), 201)
        with self.service.database.connect() as db:
            self.assertGreater(db.execute("SELECT revision FROM dashboard_clock").fetchone()[0], revision)
        self.assertEqual(self.send_profile(now+17, **old), 201)
        self.assertEqual(self.service.database.project_detail(self.project)["project"]["name"], "Prototype")
        # 两个副本同秒上报时保持先到的有效值，下一次较新采样仍可确认真正的新名称。
        self.assertEqual(self.send_profile(now+17, workspace=other, project_name="Launch"), 201)
        self.assertEqual(self.service.database.project_detail(self.project)["project"]["name"], "Prototype")
        self.assertEqual(self.send_profile(now+18, workspace=other, project_name="Launch"), 201)
        self.assertEqual(self.service.database.project_detail(self.project)["project"]["name"], "Launch")

    def test_device_evidence_is_scoped_and_optional(self):
        """通过维护台接口核对同机多个副本、旧版未知和同一工作区换机，名册不泄露摘要。"""
        now = int(time.time()) - 100
        for invalid in (dict(device_id="desktop"), dict(device_id="B"*64), dict(project_name="a\nb"),
                        dict(project_name="/Users/me/project"), dict(application_identifiers={"Android": "bad"})):
            self.assertEqual(self.send_profile(now, **invalid), 400)
        self.assertIsNone(self.service.database.project_detail(self.project))
        second, legacy = uuid.uuid4().hex, uuid.uuid4().hex
        for workspace in (self.workspace, second):
            self.assertEqual(self.send_profile(now, workspace=workspace, device_id="a"*64), 201)
        self.assertEqual(self.send_profile(now+1, workspace=legacy), 201)
        self.assertEqual(self.send_profile(now+2), 201)
        headers = self.service.login()
        url = "/api/maintainer/projects/" + self.project + "/activity"
        rows = {row["workspace"]: row for row in self.service.http(url, headers=headers)[1]["workspaces"]}
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[self.workspace]["device_id"], "a"*32)
        self.assertEqual(rows[self.workspace]["device_id"], rows[second]["device_id"])
        self.assertEqual(rows[second]["os"], "windows")
        self.assertTrue(rows[second]["member_id"])
        self.assertIsNone(rows[legacy]["device_id"])
        self.assertFalse(rows[legacy]["device_conflict"])
        self.assertEqual(self.send_profile(now+3, device_id="b"*64), 201)
        self.assertEqual(self.send_profile(now+4, device_id="a"*64), 201)
        rows = {row["workspace"]: row for row in self.service.http(url, headers=headers)[1]["workspaces"]}
        self.assertIsNone(rows[self.workspace]["device_id"])
        self.assertTrue(rows[self.workspace]["device_conflict"])
        self.assertEqual(rows[second]["device_id"], "a"*32)
        status, roster, _ = self.service.http("/api/maintainer/identity", headers=headers)
        self.assertEqual(status, 200)
        self.assertNotIn("device_id", json.dumps(roster))

    def test_current_display_survives_reset_without_old_device_history(self):
        """清历史保留当前项目资料与防回退依据，删除项目则一并移除。"""
        now = int(time.time()) - 180
        profile = dict(device_id="c"*64, project_name="New", application_identifiers={"Android": "com.test.actual"})
        self.assertEqual(self.send_profile(now, **profile), 201)
        self.service.database.reset_history()
        self.assertEqual(self.send_profile(now-1, project_name="Old"), 201)
        detail = self.service.database.project_detail(self.project)
        self.assertEqual(detail["project"]["name"], "New")
        self.assertEqual(detail["application_identifiers"], profile["application_identifiers"])
        with self.service.database.connect() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM workspace_devices").fetchone()[0], 0)
        self.assertTrue(self.service.database.delete_project(self.project))
        with self.service.database.connect() as db:
            for table in ("project_settings", "workspace_settings", "workspace_devices"):
                self.assertEqual(db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], 0)
            self.assertFalse(db.execute("PRAGMA foreign_key_check").fetchall())

    def test_profile_is_deferred_and_manual_registration_name_is_preserved(self):
        """未来心跳到期后才更新；手工登记的项目不能被工作区改名。"""
        now = int(time.time())
        profile = dict(device_id="f"*64, project_name="Renamed", application_identifiers={"Android": "com.live.app"})
        self.assertEqual(self.send_profile(now+90, **profile), 201)
        self.assertEqual(self.service.database.project_detail(self.project)["project"]["name"], "Prototype")
        event = dict(version=2, kind="heartbeat", id=uuid.uuid4().hex, workspace=uuid.uuid4().hex, observed_at=now+90,
                     data=dict(framework="0.7.37", unity="6000.4.2f1", os="macos", reporter="tester", **profile))
        self.assertEqual(self.service.ingest(event)[0], 201)
        with patch("monitor.time.time", return_value=now+91):
            self.monitor.patrol()
        self.assertEqual(self.service.database.project_detail("project-a")["project"]["name"], "项目甲")
        self.assertEqual(self.service.database.project_detail(self.project)["project"]["name"], "Renamed")
        with self.service.database.connect() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM workspace_devices WHERE device_id=?", ("f"*64,)).fetchone()[0], 2)

    def test_first_heartbeat_enrolls_once_and_binds_later_reports(self):
        with patch.object(self.service.server.enrollment_limits, "allow", side_effect=[False, True]) as allow:
            self.assertEqual(self.send(), 429)
            self.assertIsNone(self.service.database.project_detail(self.project))
            self.assertEqual(self.send(), 201)
            with self.service.database.connect() as db:
                row = db.execute("SELECT token_hash FROM automatic_workspaces WHERE workspace=?",
                                 (self.workspace,)).fetchone()
                self.assertEqual(row["token_hash"], fixtures.digest(self.token))
                self.assertEqual(db.execute("SELECT COUNT(*) FROM reports").fetchone()[0], 0)
            self.assertEqual(self.send(ordinary=True, token="b" * 64), 401)
            self.assertEqual(self.send(ordinary=True), 201)
            self.assertEqual(allow.call_count, 2)

    def test_failure_reasons_are_normalized_before_storage(self):
        codes = ["http-500", "http-404", "http-401", "http-403", "http-429", "transport", "future-error"]
        failures = [{"code": code, "target": "usage"} for code in codes]
        self.assertEqual(self.send(failures=failures), 201)
        with closing(self.monitor.connect()) as db:
            stored = json.loads(db.execute("SELECT failure_reasons FROM heartbeats").fetchone()[0])
        self.assertEqual([item["code"] for item in stored],
                         ["http-5xx", "http-4xx", "http-401", "http-403", "http-429", "transport", "other"])
        for invalid in ([{"code": 500, "target": "usage"}], [{"code": "http-500", "target": "invalid"}], {}):
            self.assertEqual(self.send(failures=invalid), 400)

    def test_read_project_details_require_read_token(self):
        self.assertEqual(self.send(ordinary=True), 201)
        stamp = int(time.time())
        self.assertEqual(self.send(stamp=stamp, failures=[{"code": "transport", "target": "usage"}]), 201)
        self.monitor.patrol()
        token = self.monitor.create_token("只读测试", "taoye")
        for project, name, team in [(self.project, "心跳项目", ""), ("project-a", "项目甲", "QA")]:
            path = "/api/read/projects/" + project
            self.assertEqual(self.service.http(path, headers={"Authorization": "Bearer " + self.token})[0], 401)
            status, body, _ = self.service.http(path, headers={"Authorization": "Bearer " + token})
            self.assertEqual(status, 200)
            self.assertEqual(body["detail"]["project"]["id"], project)
            health = body["health"]
            self.assertEqual((health["name"], health["team"]), (name, team))
            self.assertEqual(health["heartbeat_at"], stamp if project == self.project else None)
            rule = "send-failures" if project == self.project else "no-heartbeat"
            self.assertEqual([(item["project"], item["rule"]) for item in body["alerts"]], [(project, rule)])

    @patch("monitor.time.time", work_time)
    def test_stream_broken_only_while_all_workspaces_are_stale(self):
        now = int(time.time())
        self.assertEqual(self.send(stamp=now - 8 * 86400), 201)
        self.assertEqual(self.send(workspace=uuid.uuid4().hex, token="b" * 64, stamp=now - 7 * 86400), 201)
        self.monitor.patrol()
        broken = [item for item in self.monitor.alerts()["alerts"] if item["rule"] == "stream-broken"]
        self.assertEqual([(item["project"], item["severity"]) for item in broken], [(self.project, "high")])
        self.assertEqual(broken[0]["evidence"]["last_heartbeat_at"], now - 7 * 86400)
        self.assertEqual(self.send(stamp=now), 201)
        self.monitor.patrol()
        self.assertFalse(any(item["rule"] == "stream-broken" for item in self.monitor.alerts()["alerts"]))

    def read(self, path):
        token = self.monitor.create_token("诊断", "taoye")
        status, body, _ = self.service.http("/api/read/" + path, headers={"Authorization": "Bearer " + token})
        self.assertEqual(status, 200)
        return body

    @patch("monitor.time.time", work_time)
    def test_monitor_settings_default_override_and_validation(self):
        health = self.service.http("/health")[1]
        self.assertTrue(health["work_calendar"]["current"])
        self.assertIn(2027, health["work_calendar"]["years"])
        self.assertEqual(health["monitor_settings"], {
            "heartbeat_interval_seconds": 180, "heartbeat_stale_seconds": 28800,
            "heartbeat_check_seconds": 60, "heartbeat_window_seconds": 86400,
            "heartbeat_warning_seconds": 14400, "patrol_interval_seconds": 300,
            "version_lag_releases": 3, "cross_group_percent": 20, "cold_module_days": 30, "major_fix_versions": []})
        config = self.monitor.path.with_name("monitor.json")
        for bad in ({"heartbeat_interval_seconds": 0}, {"patrol_interval_seconds": True}, {"typo": 1}, []):
            config.write_text(json.dumps(bad))
            with self.assertRaises(ValueError):
                Monitor(self.service.database, self.monitor.path)
        settings = {"heartbeat_stale_seconds": 60, "heartbeat_window_seconds": 60, "heartbeat_interval_seconds": 10,
                    "heartbeat_warning_seconds": 30, "patrol_interval_seconds": 5}
        config.write_text(json.dumps(settings))
        self.monitor = self.service.server.monitor = Monitor(self.service.database, self.monitor.path)
        self.assertEqual(self.service.http("/health")[1]["monitor_settings"], health["monitor_settings"] | settings)
        self.assertEqual(self.send(stamp=int(time.time()) - 61, os="unknown", framework="0.7.30"), 201)
        self.monitor.patrol()
        health = self.read("projects/" + self.project)["health"]
        self.assertTrue(health["heartbeat_stale"])
        self.assertEqual(health["quality"]["expected_slots"], 6)
        self.assertIsNone(health["quality"]["clean_heartbeat_rate"])
        self.assertTrue(any(item["rule"] == "stream-broken" for item in self.read("alerts")["alerts"]))

    @patch("monitor.time.time", work_time)
    def test_quality_groups_by_code_target_and_counts_distinct_intervals(self):
        now = int(time.time())
        self.assertEqual(self.send(stamp=now-90000, failures=[{"code": "transport", "target": "hook"}]), 201)
        self.assertEqual(self.send(stamp=now-2000, failures=[
            {"code": "http-500", "target": "usage"}, {"code": "http-503", "target": "issue"}]), 201)
        self.assertEqual(self.send(stamp=now-100, failures=[
            {"code": "http-502", "target": "usage", "last_observed_at": now-200}]), 201)
        self.assertEqual(self.send(stamp=now), 201)
        self.monitor.patrol()
        project = self.read("projects/" + self.project)["health"]
        quality = project["quality"]
        self.assertEqual(project["failure_codes"], [])
        self.assertEqual(quality["failure_reasons"], [
            {"code": "http-5xx", "target": "issue", "count": 1, "last_observed_at": now-2000},
            {"code": "http-5xx", "target": "usage", "count": 2, "last_observed_at": now-200}])
        self.assertEqual((quality["heartbeat_count"], quality["received_slots"]), (3, 2))
        self.assertEqual(quality["expected_slots"], 160)
        self.assertEqual(quality["heartbeat_delivery_rate"], round(2 / 160, 4))
        self.assertEqual(quality["clean_heartbeat_rate"], round(1 / 3, 4))
        self.assertIn(project, self.read("projects")["projects"])

    def test_ordinary_v2_report_contributes_once_across_patrols(self):
        event = self.service.sample_issue()
        event.update(version=2, kind="heartbeat",
                     data={"framework": "0.7.30", "unity": "6000.4.2f1", "reporter": "local", "os": "macos",
                           "failure_reasons": [{"code": "http-500", "target": "snapshot"}]})
        self.assertEqual(self.service.ingest(event)[0], 201)
        self.monitor.patrol()
        self.monitor.patrol()
        result = self.read("projects/project-a")
        self.assertEqual(result["health"]["heartbeat_at"], event["observed_at"])
        self.assertEqual(result["health"]["quality"]["heartbeat_count"], 1)
        self.assertEqual(result["health"]["failure_codes"], ["http-5xx"])
        self.assertEqual([item["rule"] for item in result["alerts"]], ["send-failures"])
        with closing(self.monitor.connect()) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM heartbeats").fetchone()[0], 1)
        self.assertEqual(self.service.ingest(event)[0], 200)

    def test_missing_heartbeat_uses_loaded_snapshot_version_and_recovery(self):
        event = self.service.sample_issue()
        event.update(kind="snapshot", data={"framework": "0.7.30", "editor_framework": "0.7.27",
                                            "unity": "6000.4.2f1", "packages": [], "tools": {}, "coverage": {}})
        self.assertEqual(self.service.ingest(event)[0], 201)
        self.monitor.patrol()
        result = self.read("projects/project-a")
        self.assertIsNone(result["health"]["heartbeat_at"])
        alert, = result["alerts"]
        self.assertEqual((alert["rule"], alert["title"]), ("no-heartbeat", "疑似已知缺陷版本"))
        self.assertIn("401", alert["detail"])
        self.assertEqual(alert["evidence"]["framework_source"], "snapshot")
        self.assertIn("待发布", alert["evidence"]["known_defect"]["fixedIn"])
        self.assertEqual(self.send(framework="0.7.27"), 201)
        self.monitor.patrol()
        self.assertEqual(self.read("projects/" + self.project)["health"]["known_defect"]["version"], "0.7.27")
        self.assertEqual(self.send(framework="0.7.30"), 201)
        self.monitor.patrol()
        self.assertIsNone(self.read("projects/" + self.project)["health"]["known_defect"])

    @patch("monitor.time.time", work_time)
    def test_patrol_snapshot_survives_restart_and_rollback_with_live_actions(self):
        self.assertEqual(self.send(stamp=int(time.time()) - 7 * 86400), 201)
        self.monitor.patrol()
        first = self.read("alerts")
        broken = next(item for item in first["alerts"] if item["rule"] == "stream-broken")
        self.assertIn("401", broken["detail"])
        self.monitor.act(broken["id"], "assign", "tester", assignee="tester")
        self.assertEqual(self.send(), 201)
        restored = Monitor(self.service.database, self.monitor.path)
        self.assertEqual(restored.last_patrol, first["generated_at"])
        with patch.object(restored, "_projects", side_effect=AssertionError("读取不得重新巡检")):
            self.assertEqual(restored.workbench()["alerts"][0]["state"], "assigned")
            self.assertEqual(restored.alerts(), self.read("alerts"))
        with patch.object(restored, "_auto_resolve", side_effect=sqlite3.OperationalError("busy")):
            with self.assertRaises(sqlite3.OperationalError):
                restored.patrol()
        self.assertEqual(self.read("alerts")["alerts"][0]["state"], "assigned")
        restored.patrol()
        self.assertFalse(any(a["id"] == broken["id"] for a in self.read("alerts")["alerts"]))
        self.assertEqual(restored.alert_history()[0]["updated_by"], "system")
        self.service.database.set_project_screening("project-a", True, False)
        self.assertFalse(self.read("alerts")["alerts"])

    def test_committed_snapshots_wake_patrol_and_coalesce_while_running(self):
        ready, release, done = threading.Event(), threading.Event(), threading.Event()
        patrol = self.monitor.patrol
        rounds = []

        def run():
            patrol()
            rounds.append(self.monitor.last_patrol)
            if len(rounds) == 1:
                ready.set()
                release.wait(5)
            else:
                done.set()

        def snapshot():
            event = self.service.sample_issue()
            event.update(kind="snapshot", data={"framework": "0.7.29", "editor_framework": "0.7.31",
                                                "unity": "6000.4.2f1", "packages": [], "tools": {}, "coverage": {}})
            return event

        self.monitor.settings["patrol_interval_seconds"] = 300
        with patch.object(self.monitor, "patrol", run), patch.object(
                self.monitor, "request_patrol", wraps=self.monitor.request_patrol) as wake:
            self.monitor.start()
            try:
                self.assertTrue(ready.wait(5))
                self.assertEqual(self.service.ingest(self.service.sample_issue())[0], 201)
                self.assertEqual(self.service.ingest(snapshot(), token="b" * 64)[0], 401)
                wake.assert_not_called()
                event = snapshot()
                self.assertEqual(self.service.ingest(event)[0], 201)
                self.assertEqual(self.service.ingest(event)[0], 200)
                wake.assert_called_once_with()
                payload = {"name": "快照项目", "report": snapshot()}
                headers = {"X-Nova-Project": self.project, "Authorization": "Bearer " + self.token}
                for status in (201, 200):
                    self.assertEqual(self.service.http("/api/v1/auto-reports", payload, headers)[0], status)
                self.assertEqual(wake.call_count, 2)
                release.set()
                self.assertTrue(done.wait(5))
            finally:
                release.set()
                self.monitor.close()
        self.assertGreater(rounds[1], rounds[0])
        self.assertEqual(len(rounds), 2)
        for project in ("project-a", self.project):
            health = self.read("projects/" + project)["health"]
            self.assertEqual(health["framework"], "0.7.31")
            self.assertIsNone(health["heartbeat_at"])

    def test_scheduled_light_checks_do_not_reset_full_deadline(self):
        """模拟五分钟，验证完整巡检代替同一时刻的心跳检查，不重叠执行。"""
        times, clock = [], 0

        def advance(delay):
            nonlocal clock
            clock += delay
            return False

        def full():
            times.append(("full", clock))
            if clock >= 300:
                self.monitor.stop.set()

        with patch("monitor.time.monotonic", side_effect=lambda: clock), \
                patch.object(self.monitor._patrol_requested, "wait", side_effect=advance), \
                patch.object(self.monitor, "patrol", side_effect=full), \
                patch.object(self.monitor, "check_heartbeats", side_effect=lambda: times.append(("light", clock))), \
                patch.object(self.monitor.calendar_updater, "check"):
            self.monitor._run()
        self.assertEqual(times, [("full", 0), ("light", 60), ("light", 120),
                                 ("light", 180), ("light", 240), ("full", 300)])

    @patch("monitor.time.time", work_time)
    def test_ordinary_future_heartbeat_synchronizes_identity_when_due_once(self):
        stamp = work_time() + 120
        event = self.service.sample_issue()
        event.update(version=2, kind="heartbeat", observed_at=stamp,
                     data={"framework": "0.7.31", "unity": "6000.4.2f1", "reporter": "delayed", "os": "macos"})
        self.assertEqual(self.service.ingest(event)[0], 201)
        self.monitor.patrol()
        self.assertIsNone(self.read("projects/project-a")["health"]["heartbeat_at"])
        with patch("monitor.time.time", return_value=stamp):
            self.monitor.check_heartbeats()
            self.monitor.check_heartbeats()
        self.assertEqual(self.read("projects/project-a")["health"]["heartbeat_at"], stamp)
        with self.service.database.connect() as db:
            self.assertEqual(tuple(db.execute("SELECT events,last_heartbeat FROM workspace_facts WHERE workspace=?",
                                              (event["workspace"],)).fetchone()), (1, stamp))

    def test_background_patrol_retries_and_stops_without_requests(self):
        completed = threading.Event()
        patrol = self.monitor.patrol
        attempts = []

        def run():
            attempts.append(1)
            if len(attempts) == 1:
                raise sqlite3.OperationalError("busy")
            patrol()
            completed.set()

        self.monitor.settings["patrol_interval_seconds"] = 1
        with patch.object(self.monitor, "patrol", run), self.assertLogs(level="ERROR"):
            self.monitor.start()
            try:
                self.assertTrue(completed.wait(5))
            finally:
                self.monitor.close()
        self.assertFalse(self.monitor.thread.is_alive())
        self.assertIsNone(self.monitor.last_error)
        self.assertEqual(self.service.http("/health")[1]["last_patrol_at"], self.monitor.last_patrol)
        self.assertEqual(self.read("alerts")["alerts"][0]["rule"], "no-heartbeat")

    def test_patrol_covers_cross_group_and_version_lag(self):
        for _ in range(2):
            self.assertEqual(self.send(framework="0.7.30"), 201)
        other = "auto-" + uuid.uuid4().hex
        self.assertEqual(self.send(project=other, workspace=uuid.uuid4().hex, framework="0.7.26"), 201)
        # 两个自动登记项目起初都没有团队，只有补齐团队后才能验证跨组告警。
        self.service.database.update_team(self.project, "O组", "")
        self.service.database.update_team(other, "L组", "")
        self.monitor.latest_framework = lambda: "0.7.30"
        self.monitor.framework_releases = lambda: ("0.7.26", "0.7.27", "0.7.28", "0.7.29", "0.7.30")
        self.monitor.patrol()
        self.assertEqual([item["rule"] for item in self.read("projects/" + other)["alerts"]],
                         ["version-lag", "cross-group"])


class HeartbeatEditorContractTest(unittest.TestCase):
    def test_editor_reserves_attempt_before_dispatch_and_finally_flushes_once(self):
        # Python 服务测试不启动 Unity，锁定两个退出订阅、预约时机和只读快照边界。
        source = (Path(__file__).resolve().parents[2] /
                  "Assets/Framework/Scripts/Editor/EditorUtil/EditorUtil.NovaIssues.cs").read_text(encoding="utf-8")
        self.assertIn("c_HeartbeatInterval = 180;", source)
        self.assertIn("c_EnvironmentCheckInterval = 300;", source)
        self.assertRegex(source, r"quitting \+= FlushBatchObservations;\s+return;")
        self.assertEqual(source.count("quitting += FlushObservationsBeforeQuit;"), 1)
        dispatch = source.split("void MaybeSendHeartbeat(", 1)[1].split("bool PrepareHeartbeat(", 1)[0]
        self.assertLess(dispatch.index("PrepareHeartbeat(stamp)"), dispatch.index("Task.Run"))
        gate, send = source.split("bool PrepareHeartbeat(", 1)[1].split("void SendHeartbeatOnce(", 1)
        self.assertLess(gate.index("stamp - previous < c_HeartbeatInterval"), gate.index("SessionState.SetFloat"))
        self.assertIn('["observed_at"] = snapshot.ObservedAt', send)
        self.assertIn("CaptureApplicationIdentifiers()", gate)
        self.assertIn("value.Type == JTokenType.String", gate)
        self.assertIn("Timeout = TimeSpan.FromSeconds(3)", source)
        self.assertIn("s_Client.SendAsync(request, cancellation)", source)
        self.assertNotRegex(send.split("string HeartbeatTarget(", 1)[0], r"Application\.|PlayerSettings|CaptureApplicationIdentifiers")
        batch, quit_body = source.split("void FlushBatchObservations()", 1)[1].split("void FlushObservationsBeforeQuit()", 1)
        self.assertIn("|| s_BatchFlushed", batch)
        self.assertLess(batch.index("s_BatchFlushed = true"), batch.index("FlushObservationsBeforeQuit();"))
        self.assertLess(quit_body.index("pending.Length == 0"), quit_body.index("finally"))
        self.assertLess(quit_body.index("finally"), quit_body.index("PrepareHeartbeat(EditorApplication.timeSinceStartup)"))
        self.assertEqual(quit_body.count("SendHeartbeatOnce("), 1)
        self.assertIn("new CancellationTokenSource(TimeSpan.FromSeconds(8))", quit_body)
        self.assertIn("SendPending(db, limit: 2, cancellation: quitTimeout.Token)", quit_body)
        self.assertIn("SendHeartbeatOnce(s_HeartbeatSnapshot, quitTimeout.Token)", quit_body)
