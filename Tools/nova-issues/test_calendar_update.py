"""用离线通知和独立临时库验证日历来源、后台更新、重试和关闭。"""

from contextlib import closing
from datetime import date, datetime
import json
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest
from unittest.mock import patch

import calendar_update as update
from report_time import BEIJING
from work_calendar import HOURS, NOTICES, SOURCES, WorkCalendar


_TITLE = "国务院办公厅关于2027年部分节假日安排的通知"
_ROW = dict(TITLE=_TITLE, URL=SOURCES[2027], DOCRELPUBTIME="2026-11-05")
# 模拟政府网富文本，并保留跨月补班、多个补班、农历中含枚举标点、单日放假等格式。
_PAGE = f"""<p>{_TITLE}</p><span>国办发明电〔2026〕10号</span>
    放假调休日期的具体安排通知如下。
    <p>一、元旦：1月1日（周五）至3日（周日）放假，共3天。</p>
    <p>二、春节：2月5日（农历除夕、周五）至13日（农历正月初八、周六）放假调休，共9天。
    1月31日（周日）、2月14日（周日）上班。</p>
    三、清明节：4月3日（周六）至5日（周一）放假，共3天。
    四、劳动节：5月1日（周六）至5日（周三）放假调休，共5天。5月8日（周六）上班。
    五、端午节：6月9日（周三）放假，共1天。
    六、中秋节：9月15日（周三）放假，共1天。
    七、国庆节：10月1日（周五）至7日（周四）放假调休，共7天。9月26日（周日）、10月9日（周六）上班。
    节假日期间，……国务院办公厅&nbsp;2026年11月5日"""


def _time(day):
    """按北京时间生成测试时刻，覆盖零点切换。"""
    return int(datetime.fromisoformat(day).replace(tzinfo=BEIJING).timestamp())


class NoticeTest(unittest.TestCase):
    def test_source_and_dates(self):
        """来源、发文年份及发布日期必须同时匹配才可请求正文。"""
        today = date(2026, 11, 6)
        with patch.object(update, "_read", side_effect=[json.dumps([_ROW]), _PAGE]):
            self.assertEqual(update._fetch(2027, today), (SOURCES[2027], NOTICES[2027]))
        for rows in ([], [_ROW, _ROW], [dict(_ROW, TITLE=_TITLE.replace("2027", "2028"))],
                     [dict(_ROW, URL=SOURCES[2027].replace("www.gov.cn", "www.gov.cn.example.com"))],
                     [dict(_ROW, URL=SOURCES[2026])], [dict(_ROW, DOCRELPUBTIME="2026-11-07")]):
            with self.subTest(rows=rows), patch.object(update, "_read", return_value=json.dumps(rows)) as read:
                with self.assertRaises((ValueError, LookupError)):
                    update._fetch(2027, today)
                read.assert_called_once_with(update._INDEX)

    def test_invalid_document(self):
        """拒绝缺项、截断、星期不符、冲突补班、重复假期和错误日期。"""
        for old, new in (("国办发明电", "文件"), ("2026年11月5日", "2026年11月6日"), ("春节", "元旦"),
                         ("七、国庆节", "国庆节"), ("6月9日", "6月31日"), ("共9天", "共8天"),
                         ("5月8日（周六）上班。", ""), ("1月31日（周日）", "1月3日（周日）"),
                         ("周四", "周一"), ("10月9日（周六）", "9月26日（周日）")):
            with self.subTest(old=old), self.assertRaises(ValueError):
                update._parse(2027, _TITLE, date(2026, 11, 5), _PAGE.replace(old, new))


class UpdateTest(unittest.TestCase):
    def setUp(self):
        """只预置 2026 年，使 2027 年走真实的后台校验与落库流程。"""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "calendar.db"
        with closing(self.connect()) as db, db:
            WorkCalendar.install(db, {2026: NOTICES[2026]})
            update.install(db)
            before = db.total_changes
            update.install(db)
            self.assertEqual(before, db.total_changes)
        self.results = []

    def connect(self):
        """使用与巡检线程分离的连接，避免单连接测试掩盖锁和提交先后问题。"""
        return sqlite3.connect(self.path, timeout=1)

    def run_check(self, day):
        """按指定时刻模拟重启后第一次巡检，确保后台线程已交还资源。"""
        worker = update.Updater(self.connect, self.results.append)
        worker.check(_time(day))
        worker._thread.join(3)
        self.assertFalse(worker._thread.is_alive())
        worker.close()

    def test_retry_install_and_report(self):
        """当日失败重启后也不重试，跨日补全后无需再次联网，旧日历原样可用。"""
        with patch.object(update, "_fetch", side_effect=OSError("offline")) as fetch:
            self.run_check("2026-10-31")
            fetch.assert_not_called()
            with self.assertLogs(level="WARNING"):
                self.run_check("2026-11-01")
            self.run_check("2026-11-01 23:59")
            fetch.assert_called_once_with(2027, date(2026, 11, 1))
        with closing(self.connect()) as db:
            report = update.report(db, 2026, _time("2026-11-01"))
            self.assertEqual(report["source"], SOURCES[2026])
            self.assertEqual(len(report["days"]), 365)
            self.assertIn("无法连接", report["warning"])
            self.assertEqual(update.report(db, 2027, _time("2026-11-01"))["days"], [])
            self.assertIn("2027", update.warning(db, _time("2027-01-01")))
        with patch.object(update, "_read", side_effect=[json.dumps([_ROW]), _PAGE]) as read:
            self.run_check("2026-11-05")
            self.run_check("2026-11-06")
            self.assertEqual(read.call_count, 2)
        calendar, = self.results
        self.assertEqual(calendar.years, {2026, 2027})
        with closing(self.connect()) as db:
            now = _time("2026-11-05")
            report = update.report(db, 2027, now)
            self.assertEqual((report["updated_at"], report["warning"], report["source"]), (now, "", SOURCES[2027]))
            self.assertEqual(report["years"], [2026, 2027])
            self.assertEqual(len(report["days"]), 365)
            self.assertEqual(report["days"][30]["hours"], HOURS)
            self.assertEqual(report["days"][32], dict(day="2027-02-02", national="工作日", spring_early=True, hours=""))
            self.assertEqual(db.total_changes, 0)

    def test_network_is_off_patrol_thread_and_outside_transaction(self):
        """请求未完成时另一个连接仍能写入，连续唤醒不并发下载。"""
        started, release = threading.Event(), threading.Event()

        def wait_for_notice(year, today):
            """模拟网络阻塞，保持测试失败时也能自行结束。"""
            started.set()
            release.wait(3)
            return SOURCES[year], NOTICES[year]

        worker = update.Updater(self.connect, self.results.append)
        with patch.object(update, "_fetch", side_effect=wait_for_notice) as fetch:
            try:
                worker.check(_time("2026-11-05"))
                self.assertTrue(started.wait(1))
                worker.check(_time("2026-11-06"))
                with closing(self.connect()) as db, db:
                    db.execute("BEGIN IMMEDIATE")
                    self.assertEqual(db.execute("SELECT count(*) FROM work_calendar").fetchone()[0], 365)
                fetch.assert_called_once()
            finally:
                release.set()
                worker.close()
            worker.check(_time("2026-11-07"))
            fetch.assert_called_once()

    def test_incomplete_current_year_before_next_year(self):
        """当年缺日不参与计时，补齐后当天重启仍遵守每日一次限制。"""
        with closing(self.connect()) as db, db:
            db.execute("INSERT INTO work_calendar VALUES('2027-11-05','工作日',0,?)", (HOURS,))
            calendar = WorkCalendar.install(db, {})
            now = _time("2027-11-05 11:00")
            self.assertFalse(calendar.status(now)["current"])
            self.assertFalse(calendar.active(now))
            self.assertIn("2027", update.warning(db, now))
        with patch.object(update, "_fetch", return_value=(SOURCES[2027], NOTICES[2027])) as fetch:
            self.run_check("2027-11-05")
            self.run_check("2027-11-05 12:00")
            fetch.assert_called_once_with(2027, date(2027, 11, 5))
        with closing(self.connect()) as db:
            self.assertEqual(update.report(db, 2027, now)["years"], [2026, 2027])
            self.assertIn("2028", update.warning(db, now))
