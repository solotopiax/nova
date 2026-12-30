"""从维护台 HTTP 入口验证磁盘清理、确认范围、登录状态和后续上报。"""

from datetime import datetime, timedelta
import errno
import io
import unittest
from unittest.mock import patch

import test_nova_issues as fixtures


class DiskCleanupHttpTest(unittest.TestCase):
    route = "/api/maintainer/disk-cleanup"

    @classmethod
    def setUpClass(cls):
        fixtures.IssuesTest.setUpClass()

    def setUp(self):
        self.service = fixtures.IssuesTest()
        self.service.setUp()
        self.addCleanup(self.service.doCleanups)
        self.session = self.service.login()

    def preview(self, scope, session=None):
        code, response, _ = self.service.http(self.route + "/preview", {"scope": scope}, session or self.session)
        self.assertEqual(code, 200, response)
        self.assertEqual(response["scope"], scope)
        return response["token"]

    def submit(self, scope, token, confirmation="", session=None):
        payload = {"scope": scope, "token": token, "confirmation": confirmation}
        return self.service.http(self.route, payload, session or self.session)[:2]

    def test_capacity_sampling_alerts_reach_the_maintainer_and_recover(self):
        worker = self.service.server.maintenance
        self.assertTrue(worker.run_due())
        disk = worker.disk_status()
        with patch.object(worker, "disk_status", return_value={**disk, "volume_free_bytes": 8 * 1024**3}):
            worker.observe_capacity()
            code, payload, _ = self.service.http(self.route, headers=self.session)
        self.assertEqual(code, 200)
        monitor = payload["capacity_monitor"]
        self.assertGreater(disk["monitor_bytes"], 0)
        self.assertEqual(monitor["database_history"][-1]["monitor_bytes"], disk["monitor_bytes"])
        self.assertEqual([(item["kind"], item["level"]) for item in monitor["alerts"]], [("disk", "critical")])
        self.assertGreater(monitor["last_backup_at"], 0)
        self.assertGreater(monitor["required_bytes"], 0)
        self.assertEqual(monitor["sample_count"], 1)
        changes = "/api/maintainer/changes"
        self.assertEqual(self.service.http(changes, headers=self.session)[1]["capacity_alert_count"], 1)
        current = {**disk, "volume_free_bytes": 310 * 1024**3, "monitor_bytes": 7654321}
        with patch.object(worker, "disk_status", return_value=current), \
                patch("maintenance.check_backup", side_effect=AssertionError("刷新不应校验备份")):
            monitor = self.service.http(self.route, headers=self.session)[1]["capacity_monitor"]
            again = self.service.http(self.route, headers=self.session)[1]["capacity_monitor"]
        self.assertFalse(monitor["alerts"])
        self.assertEqual(monitor["sample_count"], 1)
        self.assertEqual(monitor["database_history"][-1]["monitor_bytes"], current["monitor_bytes"])
        self.assertEqual(again["events"], monitor["events"])
        self.assertEqual(self.service.http(changes, headers=self.session)[1]["capacity_alert_count"], 0)
        self.assertEqual(monitor["events"][0]["level"], "recovered")
        self.assertEqual(worker.disk_status()["backup_count"], 1)

    def test_backup_alert_clears_once_a_verified_backup_exists_even_if_archiving_fails(self):
        worker = self.service.server.maintenance
        with patch("maintenance.backup", side_effect=OSError(errno.ENOSPC, "disk full")):
            with self.assertRaises(OSError):
                worker.run_due()
        worker.observe_capacity()
        monitor = self.service.http(self.route, headers=self.session)[1]["capacity_monitor"]
        failure = next(item for item in monitor["alerts"] if item["kind"] == "backup")
        self.assertIn("ENOSPC", failure["message"])
        self.assertIsNone(monitor["last_backup_at"])

        with patch("maintenance.archive_batch", side_effect=OSError("archive unavailable")):
            with self.assertRaises(OSError):
                worker.run_due()
        worker.observe_capacity()
        monitor = self.service.http(self.route, headers=self.session)[1]["capacity_monitor"]
        self.assertFalse(any(item["kind"] == "backup" for item in monitor["alerts"]))
        self.assertGreater(monitor["last_backup_at"], 0)
        self.assertTrue(any(item["kind"] == "backup" and item["level"] == "recovered" for item in monitor["events"]))

    def test_cleanup_reports_recovery_without_another_get_or_background_check(self):
        worker = self.service.server.maintenance
        disk = worker.disk_status()
        low = {**disk, "volume_free_bytes": 6 * 1024**3}
        healthy = {**disk, "volume_free_bytes": 310 * 1024**3}
        with patch.object(worker, "disk_status", side_effect=[low, low, healthy]):
            token = self.preview("routine")
            self.assertEqual(worker.capacity.active_alert_count(), 1)
            code, receipt = self.submit("routine", token)
        self.assertEqual(code, 200)
        monitor = receipt["after"]["capacity_monitor"]
        self.assertFalse(monitor["alerts"])
        self.assertEqual([e["level"] for e in monitor["events"]], ["recovered", "critical"])
        self.assertEqual(worker.capacity.active_alert_count(), 0)

    def test_cleanup_is_bound_to_signed_in_session_scope_and_one_confirmation(self):
        self.assertEqual(self.service.http(self.route)[0], 401)
        self.assertEqual(self.service.http(self.route, headers={
            "X-Nova-Project": "project-a", "Authorization": "Bearer " + self.service.project_token})[0], 401)
        for key in ("Origin", "X-Nova-CSRF"):
            headers = {k: v for k, v in self.session.items() if k != key}
            self.assertEqual(self.service.http(self.route + "/preview", {"scope": "all"}, headers)[0], 403)
        for bad_scope in ("../", "some-file"):
            self.assertEqual(self.service.http(self.route + "/preview", {"scope": bad_scope}, self.session)[0], 400)
        token = self.preview("all")
        other = self.service.login()
        self.assertEqual(self.submit("all", token, "清空全部历史数据", other)[0], 409)
        self.assertEqual(self.submit("routine", token)[0], 409)
        self.assertEqual(self.submit("all", token, "清空")[0], 400)
        with patch("serve.time.monotonic", return_value=float("inf")):
            self.assertEqual(self.submit("all", token, "清空全部历史数据")[0], 409)
        token = self.preview("routine")
        self.assertEqual(self.submit("routine", token)[0], 200)
        self.assertEqual(self.submit("routine", token)[0], 409)

    def test_routine_then_full_cleanup_release_space_and_keep_the_service_usable(self):
        db = self.service.database
        self.assertEqual(self.service.ingest(self.service.sample_issue())[0], 201)
        maintenance = self.service.server.maintenance
        today = datetime.now()
        for age in (2, 1, 0):
            maintenance.daily_backup(today - timedelta(days=age), None)
        code, initial, _ = self.service.http(self.route, headers=self.session)
        self.assertEqual(code, 200)
        self.assertEqual(initial["backup_count"], 3)
        self.assertGreater(initial["routine_reclaimable_bytes"], 0)
        self.assertGreater(initial["volume_total_bytes"], 0)
        token = self.preview("routine")
        code, routine = self.submit("routine", token)
        self.assertEqual(code, 200, routine)
        self.assertTrue(routine["complete"], routine["notes"])
        self.assertEqual(routine["after"]["backup_count"], 1)
        self.assertGreater(routine["reclaimed_bytes"], 0)
        with db.connect() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM issues").fetchone()[0], 1)
        token = self.preview("all")
        output = io.StringIO()
        with patch("serve.sys.stdout", output):
            code, full = self.submit("all", token, "清空全部历史数据")
        self.assertEqual(code, 200, full)
        self.assertTrue(full["complete"], full["notes"])
        self.assertEqual(full["after"]["backup_count"], 0)
        self.assertGreater(full["reclaimed_bytes"], 0)
        self.assertIn("磁盘清理回执：清空全部历史数据完成", output.getvalue())
        self.assertIn(f"服务文件释放字节数={full['reclaimed_bytes']}", output.getvalue())
        self.assertNotIn(token, output.getvalue())
        with db.connect() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM reports").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM issues").fetchone()[0], 0)
        self.assertEqual(self.service.http("/api/session", headers=self.session)[0], 200)
        self.assertEqual(self.service.ingest(self.service.sample_issue())[0], 201)
        self.assertEqual(self.submit("all", token, "清空全部历史数据")[0], 409)
        with db.connect() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM reports").fetchone()[0], 1)
