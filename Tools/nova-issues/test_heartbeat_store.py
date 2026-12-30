"""用内存监控库和临时主库验证心跳迁移、重试、滚动质量和版本证据。"""

from contextlib import closing
from datetime import datetime
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from database import Database
import heartbeat_store as store
import identity
from monitor import Monitor
from report_time import BEIJING
from work_calendar import WorkCalendar


NOW = int(datetime(2026, 12, 15, 16, tzinfo=BEIJING).timestamp())
ERROR = {"code": "transport", "target": "snapshot"}


class HeartbeatStoreTest(unittest.TestCase):
    def setUp(self):
        """从升级前监控库的真实列定义开始，每项测试使用独立事务。"""
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.db.execute("""CREATE TABLE heartbeats(
            id INTEGER PRIMARY KEY AUTOINCREMENT, project TEXT NOT NULL, workspace TEXT NOT NULL,
            framework TEXT NOT NULL, unity TEXT NOT NULL, reporter TEXT NOT NULL, os TEXT NOT NULL,
            session TEXT NOT NULL DEFAULT 'editor', package_name TEXT, failure_reasons TEXT,
            observed_at INTEGER NOT NULL, received_at INTEGER NOT NULL)""")
        self.calendar = WorkCalendar.install(self.db)
        self.db.commit()

    def install(self, cursor=0):
        """冻结迁移时刻，确保本机时区、日期不影响边界断言。"""
        with patch("heartbeat_store.time.time", return_value=NOW), self.db:
            store.install(self.db, self.calendar, cursor)

    def beat(self, key, at, *, version="0.7.31", ws="w", failures=(), received=NOW, **data):
        """模拟协议校验后的专用入口心跳。"""
        event = {"id": key, "workspace": ws, "observed_at": at,
                 "data": dict(framework=version, unity="6000.4.2f1", os="linux",
                              reporter=ws, failure_reasons=failures, **data)}
        return store.record(self.db, "p", event, received)

    def quality(self, now=NOW, window=store.DAY, interval=180):
        """按巡检的工作日历和可选短周期计算滚动数据。"""
        return store.quality(self.db, "p", now, dict(heartbeat_window_seconds=window,
                                                   heartbeat_interval_seconds=interval), self.calendar)

    def rows(self, query):
        """按列顺序取结果，便于直接核对游标与分组。"""
        return list(map(tuple, self.db.execute(query)))

    def test_one_latest_per_workspace_with_retries_late_recovery_and_version_history(self):
        """补传更新旧版证据，不能覆盖已恢复的新版本或使重复记录增加统计量。"""
        self.install()
        self.beat("a", NOW - 360, version="0.7.29")
        self.beat("b", NOW, environment_snapshot_id="new", environment_checked_at=NOW - 80)
        self.beat("c", NOW - 180, version="0.7.29", failures=[ERROR],
                  environment_snapshot_id="old", environment_checked_at=NOW - 300)
        self.assertFalse(self.beat("c", NOW - 180, version="0.7.29", failures=[ERROR]))
        self.beat("d", NOW, ws="other")
        store.prepare(self.db, [], NOW)
        self.assertEqual(self.rows("SELECT workspace,framework FROM heartbeats ORDER BY workspace"),
                         [("other", "0.7.31"), ("w", "0.7.31")])
        self.assertEqual(self.rows("""SELECT framework,observed_at,environment_snapshot_id,environment_checked_at
                                    FROM patrol_beats WHERE workspace='w' ORDER BY framework"""),
                         [("0.7.29", NOW - 180, "old", NOW - 300), ("0.7.31", NOW, "new", NOW - 80)])
        self.assertEqual(self.rows("SELECT samples FROM heartbeat_activity WHERE workspace='w' ORDER BY framework"),
                         [(2,), (1,)])
        self.assertEqual(self.rows("SELECT id FROM heartbeat_identity ORDER BY id"), [(1,), (2,), (3,), (4,)])
        metric = self.quality()
        self.assertEqual((metric["heartbeat_count"], metric["clean_heartbeat_rate"], metric["received_slots"]),
                         (4, 0.75, 3))

    def test_migration_rollback_cursor_and_restart(self):
        """模拟旧库迁移中断并重启，原文、质量、署名和旧版本均须只迁一次。"""
        with self.db:
            self.db.executemany("""INSERT INTO heartbeats(project,workspace,framework,unity,reporter,os,
                                 observed_at,received_at,failure_reasons) VALUES('p','w',?,'unity','r','macos',?,?,?)""",
                                [("1", NOW - 32 * store.DAY, NOW, "[]"), ("2", NOW, NOW, "[]"),
                                 ("1", NOW - 1, NOW, json.dumps([ERROR])), ("3", NOW + 50, NOW, "[]")])
        with self.assertRaises(RuntimeError), self.db, patch("heartbeat_store.time.time", return_value=NOW):
            store.install(self.db, self.calendar)
            raise RuntimeError("模拟迁移事务中断")
        self.assertEqual(self.rows("SELECT COUNT(*) FROM heartbeats"), [(4,)])
        self.install(2)
        self.install(2)
        store.prepare(self.db, [], NOW)
        self.assertEqual(self.rows("SELECT id FROM heartbeats"), [(2,)])
        self.assertEqual(self.rows("SELECT id FROM heartbeat_identity"), [(3,)])
        self.assertEqual(self.rows("SELECT framework,id FROM patrol_beats ORDER BY framework"), [("1", 3), ("2", 2)])
        self.assertEqual(self.rows("SELECT observed_at,reasons FROM heartbeat_changes ORDER BY id"),
                         [(NOW - 1, '[["transport", "snapshot"]]'), (NOW, "[]")])
        self.assertEqual(self.quality()["heartbeat_count"], 2)
        self.assertEqual(self.rows("SELECT SUM(samples) FROM heartbeat_activity"), [(2,)])
        store.prepare(self.db, [], NOW + 50)
        self.assertEqual(self.rows("SELECT id,framework FROM heartbeats"), [(5, "3")])
        self.assertEqual(self.rows("SELECT id FROM heartbeat_identity ORDER BY id"), [(3,), (5,)])

    def test_profile_migration_preserves_pending_and_future_legacy_heartbeats(self):
        """旧版压缩库升级时，保留待确认记录，旧未来样本仍能按原时间和游标同步。"""
        self.install()
        with self.db:
            self.db.execute("DROP TRIGGER heartbeat_latest")
            self.db.execute("ALTER TABLE heartbeat_identity DROP COLUMN profile")
            self.db.execute(store.ON_INSERT.replace("heartbeat_identity(id,project,workspace,observed_at,reporter,os)",
                                                    "heartbeat_identity"))
            self.beat("old", NOW)
            self.beat("later", NOW+30)
            self.db.execute("UPDATE heartbeat_future SET payload=json_remove(payload,'$[14]')")
        self.install()
        self.install()
        with self.db:
            self.beat("new", NOW+1, received=NOW+1, device_id="b"*64, project_name="新项目")
            store.prepare(self.db, [], NOW+31)
        self.assertEqual(self.rows("SELECT id,json_extract(profile,'$.project_name') FROM heartbeat_identity ORDER BY id"),
                         [(1, None), (2, "新项目"), (3, None)])
        self.assertEqual(self.rows("SELECT COUNT(*) FROM heartbeats"), [(1,)])

    def test_two_database_receipt_replay_and_conflict(self):
        """模拟两次提交之间崩溃，核对普通入口不会重复计数或重复推导成员。"""
        self.install()
        report = (4, "p", "w", NOW - 50, NOW, "1", "u", "r", "linux", "editor",
                  json.dumps([ERROR]), "s", NOW - 60, "event", "digest", "com.example")
        with self.db:
            first = store.prepare(self.db, [report], NOW)
        self.assertEqual(first, [("p", "event", "digest")])
        self.install()
        with self.db:
            self.assertEqual(store.prepare(self.db, [report], NOW), first)
            self.assertEqual(store.pending_receipts(self.db), first)
        with self.assertRaises(ValueError), self.db:
            store.prepare(self.db, [(*report[:14], "changed")], NOW)
        self.assertEqual(self.rows("SELECT package_name FROM heartbeats"), [("com.example",)])
        self.assertEqual(self.rows("SELECT COUNT(*) FROM heartbeat_identity"), [(0,)])
        with self.db:
            store.acknowledge(self.db, first)
            store.acknowledge(self.db, first)
            store.prepare(self.db, [report], NOW)
        self.assertEqual(self.quality()["heartbeat_count"], 1)
        self.assertEqual(self.quality()["failure_reasons"], [dict(ERROR, count=1, last_observed_at=NOW - 50)])

    def test_repeated_faults_recovery_and_restored_identity_cursor(self):
        """同一类型多次失败后恢复只记两次变化，恢复后的新心跳编号必须越过主库原游标。"""
        self.install(300)
        self.beat("a", NOW - 300, failures=[ERROR])
        self.beat("b", NOW - 120, failures=[dict(ERROR, last_observed_at=NOW - 121)])
        self.beat("c", NOW)
        self.beat("d", NOW - 60, failures=[ERROR])
        self.assertEqual(self.rows("SELECT MIN(id),MAX(id) FROM heartbeat_identity"), [(301, 304)])
        self.assertEqual(self.rows("SELECT observed_at,reasons FROM heartbeat_changes ORDER BY id"),
                         [(NOW - 300, '[["transport", "snapshot"]]'), (NOW, "[]")])
        self.assertEqual(self.quality()["failure_reasons"], [dict(ERROR, count=3, last_observed_at=NOW - 60)])

    def test_identity_survives_displaced_rows_and_failed_confirmation(self):
        """主库先提交后监控库清理失败，恢复时不能把已被覆盖的心跳再次计入成员证据。"""
        self.install()
        with tempfile.TemporaryDirectory() as folder:
            primary = Database(Path(folder) / "primary.sqlite3")
            primary.register("p", "项目", "测试组")
            with self.db:
                self.beat("a", NOW)
                self.beat("b", NOW - 50)
            self.db.execute("""CREATE TEMP TRIGGER interrupt_cleanup BEFORE DELETE ON heartbeat_identity
                               BEGIN SELECT RAISE(ABORT,'模拟确认失败'); END""")
            with self.assertRaises(sqlite3.IntegrityError):
                identity.sync_heartbeats(primary, self.db)
            self.db.execute("DROP TRIGGER interrupt_cleanup")
            identity.sync_heartbeats(primary, self.db)
            self.assertEqual(self.rows("SELECT COUNT(*) FROM heartbeat_identity"), [(0,)])
            with primary.connect() as db:
                self.assertEqual(tuple(db.execute("SELECT events,last_heartbeat FROM workspace_facts").fetchone()),
                                 (2, NOW))
                self.assertEqual(tuple(db.execute("SELECT first_seen,last_seen FROM members").fetchone()),
                                 (NOW - 50, NOW))

    def test_rolling_cutoff_lunch_and_expiration(self):
        """窗口左开右闭，休息时失败正常入统计，工作时段和迟到失败的发生时间分别计算。"""
        self.install()
        self.beat("old", NOW - store.DAY, failures=[ERROR])
        self.beat("lunch", NOW - 4 * 3600, failures=[dict(ERROR, last_observed_at=NOW - 14410)])
        self.beat("early", NOW - 181)
        self.beat("recent", NOW - 180)
        self.beat("now", NOW)
        store.prepare(self.db, [], NOW)
        metric = self.quality()
        self.assertEqual((metric["work_seconds"], metric["expected_slots"], metric["received_slots"]),
                         (28800, 160, 2))
        self.assertEqual(metric["failure_reasons"], [dict(ERROR, count=1, last_observed_at=NOW - 14410)])
        short = self.quality(window=181, interval=30)
        self.assertEqual((short["heartbeat_count"], short["received_slots"], short["expected_slots"]), (2, 2, 7))
        self.assertEqual(self.quality(window=180)["heartbeat_count"], 1)
        store.prepare(self.db, [], NOW + 31 * store.DAY)
        for table in ("heartbeat_segments", "heartbeat_failures", "heartbeat_changes", "heartbeat_activity", "heartbeat_seen"):
            self.assertEqual(self.rows(f"SELECT COUNT(*) FROM {table}"), [(0,)])
        self.assertEqual(self.rows("SELECT COUNT(*) FROM heartbeats"), [(1,)])

    def test_future_heartbeats_wait_for_both_sources(self):
        """提前到达的样本不会遮挡有效心跳或提前推进环境证据、身份、覆盖率。"""
        self.install()
        self.beat("past", NOW - 50)
        self.beat("future", NOW + 100)
        ordinary = (2, "p", "other", NOW + 200, NOW, "2", "u", "r", "linux", "editor", None,
                    None, None, "ordinary", "hash")
        store.prepare(self.db, [ordinary], NOW)
        self.assertEqual(self.rows("SELECT observed_at FROM patrol_beats"), [(NOW - 50,)])
        self.assertEqual(self.quality()["heartbeat_count"], 1)
        store.prepare(self.db, [], NOW + 100)
        self.assertEqual(self.rows("SELECT observed_at FROM patrol_beats"), [(NOW + 100,)])
        for _ in range(2):
            store.prepare(self.db, [], NOW + 200)
        self.assertEqual(self.quality(NOW + 200)["heartbeat_count"], 3)
        self.assertEqual(self.rows("SELECT COUNT(*) FROM heartbeat_identity"), [(3,)])
        self.assertEqual(self.rows("SELECT COUNT(*) FROM heartbeat_future"), [(0,)])

    def test_legacy_ordinary_clock_skew_does_not_repeat_identity(self):
        """旧版已同步的超前记录与新版明确延迟的记录同批迁移，只有后者需要补署名。"""
        self.install()
        rows = [(n, "p", key, NOW + 60, NOW, "2", "u", key, "linux", "editor", None,
                 None, None, key, "digest", None, n) for n, key in enumerate(("legacy", "new"))]
        store.prepare(self.db, rows, NOW)
        store.prepare(self.db, [], NOW + 60)
        self.assertEqual(self.rows("SELECT workspace FROM heartbeat_identity"), [("new",)])
        self.assertEqual(self.quality(NOW + 60)["heartbeat_count"], 2)

    def test_patrol_resumes_pending_import_before_confirming_future_identity(self):
        """实测主库确认前中断，服务重建后重试移交，到期才同步身份且只同步一次。"""
        event = dict(kind="heartbeat", version=2, id="a" * 32, workspace="b" * 32, observed_at=NOW + 60,
                     data=dict(framework="0.7.31", unity="6000.4.2f1", reporter="测试", os="linux"))
        with tempfile.TemporaryDirectory() as folder:
            primary = Database(Path(folder) / "primary.sqlite3")
            path = Path(folder) / "monitor.sqlite3"
            token = primary.register("p", "项目", "测试组")
            with patch("time.time", return_value=NOW):
                self.assertTrue(primary.ingest("p", event, token)[0])
                with closing(Monitor(primary, path)) as monitor, patch.object(
                        primary, "acknowledge_heartbeats", side_effect=sqlite3.OperationalError("busy")):
                    with self.assertRaises(sqlite3.OperationalError):
                        monitor.patrol()
                with closing(Monitor(primary, path)) as monitor:
                    monitor.patrol()
                    with primary.connect() as db:
                        self.assertIsNone(db.execute("SELECT 1 FROM reports WHERE kind='heartbeat'").fetchone())
                        self.assertIsNone(db.execute("SELECT 1 FROM members").fetchone())
                    with patch("time.time", return_value=NOW + 60):
                        monitor.check_heartbeats()
                        monitor.patrol()
                self.assertFalse(primary.ingest("p", event, token)[0])
            with primary.connect() as db:
                self.assertEqual(tuple(db.execute("SELECT events,last_heartbeat FROM workspace_facts").fetchone()),
                                 (1, NOW + 60))
