"""以北京时间固定样本核实服务日历、项目健康和按版本诊断。"""

from contextlib import closing
from datetime import datetime
import sqlite3
import unittest

from report_time import BEIJING
from work_calendar import WorkCalendar
import test_patrol_rules as fixtures


def stamp(value):
    """测试输入一律视为北京时间，不依赖运行机器的时区。"""
    return int(datetime.fromisoformat(value).replace(tzinfo=BEIJING).timestamp())


class CalendarTest(unittest.TestCase):
    def test_schedule_and_repeat_install(self):
        with closing(sqlite3.connect(":memory:")) as db:
            calendar = WorkCalendar.install(db)
            first = db.total_changes
            WorkCalendar.install(db)
            self.assertEqual(first, db.total_changes)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM work_calendar WHERE day BETWEEN '2026-01-01' AND '2027-12-31'").fetchone()[0], 730)
            # 国家安排的周六补班落在公司春节提前放假期间。
            self.assertEqual(db.execute("SELECT national,spring_early,hours FROM work_calendar WHERE day='2026-02-14'").fetchone(),
                             ("调休上班", 1, ""))
        for day in ("2026-01-04", "2026-02-28", "2026-05-09", "2026-09-20", "2026-10-10",
                    "2027-01-31", "2027-02-14", "2027-05-08", "2027-09-26", "2027-10-09"):
            self.assertEqual(calendar.seconds(stamp(day), stamp(day) + 86400), 8 * 3600, day)
        for day in ("2026-01-01", "2026-04-06", "2026-05-05", "2026-06-19", "2026-09-25", "2026-10-07",
                    "2027-01-01", "2027-04-05", "2027-05-05", "2027-06-09", "2027-09-15", "2027-10-07"):
            self.assertEqual(calendar.seconds(stamp(day), stamp(day) + 86400), 0, day)
        for begin, end in (("2026-02-11 19:30", "2026-02-24 10:00"),
                           ("2027-02-01 19:30", "2027-02-14 10:00"),
                           ("2026-12-31 19:30", "2027-01-04 10:00")):
            self.assertEqual(calendar.seconds(stamp(begin) - 1, stamp(end) + 1), 2)
        for at, active in (("09:59:59", False), ("10:00", True), ("12:00", False), ("13:30", True),
                           ("19:29:59", True), ("19:30", False)):
            self.assertEqual(calendar.active(stamp("2026-12-15 " + at)), active, at)
        self.assertFalse(calendar.status(stamp("2099-01-05"))["current"])


class PatrolCalendarTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.PatrolTest.setUpClass()

    def setUp(self):
        self.f = fixtures.PatrolTest()
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()

    def test_weekend_lunch_thresholds_versions_and_recovery(self):
        f = self.f
        f.beat(stamp("2026-12-11 19:29"), "0.7.31")
        path = "/api/maintainer/projects/project-a/diagnosis/internal?framework=0.7.31"
        for at, seconds in (("2026-12-13 18:00", 60), ("2026-12-14 10:01", 120),
                            ("2026-12-14 13:30", 7260), ("2026-12-14 15:29", 14400),
                            ("2026-12-14 15:30", 14460), ("2026-12-14 19:29", 28800),
                            ("2026-12-14 19:30", 28860)):
            alerts = f.patrol(stamp(at))
            self.assertEqual(f.health["heartbeat_work_age"], seconds, at)
            self.assertEqual(f.health["heartbeat_warning"], seconds >= 14400, at)
            self.assertEqual("stream-broken" in alerts, seconds >= 28800, at)
            status, report, _ = f.service.http(path, headers=f.session)
            self.assertEqual(status, 200)
            check = next(item for item in report["checks"] if item["code"] == "stream-broken")
            self.assertEqual(check["status"], "risk" if seconds >= 28800 else "clear", at)
        self.assertIn("stream-broken", f.patrol(stamp("2026-12-19 20:00")))
        f.beat(stamp("2026-12-19 20:01"), "0.7.31")
        self.assertNotIn("stream-broken", f.patrol(stamp("2026-12-19 20:02")))
        self.assertEqual(f.monitor.timeline("stream-broken:project-a")["status"], "resolved")

    def test_holiday_heartbeat_keeps_failures_without_inflating_coverage(self):
        f = self.f
        f.beat(stamp("2027-02-01 19:29"), "0.7.31")
        self.assertNotIn("stream-broken", f.patrol(stamp("2027-02-13 12:00")))
        self.assertEqual(f.health["heartbeat_work_age"], 60)
        f.beat(stamp("2027-02-13 12:01"), "0.7.31", [{"code": "transport", "target": "usage"}])
        self.assertIn("send-failures", f.patrol(stamp("2027-02-13 12:02")))
        q = f.health["quality"]
        self.assertEqual((q["expected_slots"], q["received_slots"], q["heartbeat_count"]), (0, 0, 1))
        self.assertIsNone(q["heartbeat_delivery_rate"])
        self.assertEqual(q["failure_reasons"][0]["target"], "usage")
        f.beat(stamp("2027-02-14 10:00"), "0.7.31")
        f.patrol(stamp("2027-02-14 10:02"))
        q = f.health["quality"]
        self.assertEqual((q["expected_slots"], q["received_slots"], q["heartbeat_count"]), (1, 1, 2))
