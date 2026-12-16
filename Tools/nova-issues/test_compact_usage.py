"""聚合写入、迟到回执和历史压缩均在临时数据库上验证。"""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
import uuid

from compact_usage import DAY, maintain_rollups, window_start
from database import Conflict, Database, digest, encoded


class CompactUsageTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.store = Database(Path(directory.name) / "test.sqlite")
        self.project = "test-project"
        self.token = self.store.register(self.project, "汇总测试", "")
        self.workspace = uuid.uuid4().hex
        self.time = 20000 * DAY + 1000

    def event(self, kind, at, **data):
        return {"version": 1, "workspace": self.workspace, "id": uuid.uuid4().hex, "observed_at": at,
                "kind": kind, "data": {"framework": "0.8.0", **data}}

    def put(self, event):
        with patch("database.now", return_value=self.time):
            return self.store.ingest(self.project, event, self.token)

    def rows(self, query, *args):
        with self.store.connect() as db:
            return [tuple(row) for row in db.execute(query, args)]

    def maintain(self, at, limit=1):
        for _ in range(100):
            with self.store.connect() as db:
                db.execute("BEGIN IMMEDIATE")
                if not maintain_rollups(db, at, limit):
                    return
        self.fail("历史压缩未能在有限批次内完成")

    def action(self, at, source, op_id, outcome, **fields):
        return self.event("usage", at, module="config", operation="nova.project.config.export-runtime",
                          entry="action", source=source, outcome=outcome, action_operation=op_id, **fields)

    def test_all_outcomes_compact_and_retry_is_atomic(self):
        events = []
        for outcome in ("executed", "success", "partial", "blocked", "failed", "cancelled"):
            for age in (0, 20):
                event = self.event("usage", self.time - age, module="table", operation="nova-project-export-tables",
                                   entry="skill", source="codex", outcome=outcome)
                self.assertTrue(self.put(event)[0])
                events.append(event)
        latest = events[-2]
        with patch("database.now", return_value=self.time):
            with ThreadPoolExecutor(4) as executor:
                retries = list(executor.map(lambda _: self.store.ingest(self.project, latest, self.token), range(8)))
        self.assertEqual(retries, [(False, None, self.time)] * 8)
        with self.assertRaises(Conflict):
            self.put(latest | {"data": latest["data"] | {"outcome": "success"}})
        self.assertEqual(self.rows("SELECT reports,development_calls,last_used FROM usage_rollups"),
                         [(2, 2, self.time)] * 6)
        self.assertEqual(self.rows("SELECT count(*) FROM activity_receipts WHERE kind='usage-group'"), [(6,)])
        self.assertEqual(self.rows("SELECT count(*) FROM usage_rollup_members"), [(0,)])
        self.assertEqual(self.rows("SELECT count(*) FROM reports"), [(0,)])
        self.assertEqual(self.rows("SELECT count(*),min(length(report_id)),min(length(digest)) FROM usage_rollup_receipts"),
                         [(12, 16, 32)])
        # 事务中后段出错，不应留下去重凭据导致重新发送永远无法计数。
        with self.store.connect() as db:
            db.execute("""CREATE TRIGGER test_abort_usage BEFORE UPDATE ON usage_rollups
                       BEGIN SELECT RAISE(ABORT, 'test rollback'); END""")
        event = latest | {"id": uuid.uuid4().hex}
        with self.assertRaises(sqlite3.IntegrityError):
            self.put(event)
        with self.store.connect() as db:
            db.execute("DROP TRIGGER test_abort_usage")
        self.assertTrue(self.put(event)[0])

    def test_grouped_page_counts_once_and_clamps_before_reading_reporter(self):
        """总数、超出范围的末页和上报人共用一次分组，迟到快照不得改写旧页。"""
        snap = dict(packages=[], tools={}, coverage={}, unity="6000.0")
        self.put(self.event("snapshot", self.time - 90, git_user_name="first", **snap))
        with patch("compact_usage.record_usage", return_value=False):
            for step in ("table", "sound", "asset"):
                self.put(self.event("implementation", self.time - 10, stage="editor-module", outcome="success",
                                    step=step, unity="6000.0", calls=2, call_times=[self.time - 30, self.time - 10]))
        through = self.rows("SELECT MAX(id) FROM activity_receipts")[0][0]
        self.put(self.event("snapshot", self.time - 20, git_user_name="late", **snap))
        statements = []
        with self.store.connect() as db, patch("database.now", return_value=self.time):
            db.set_trace_callback(statements.append)
            with patch.object(self.store, "connect", return_value=db):
                rows, page = self.store.list_usage_timeline(1, through=through, play_view="grouped", page=(99, 2))
        self.assertEqual((page["page"], page["total"]), (2, 3))
        self.assertEqual([(r["module"], r["call_count"], r["git_user_name"]) for r in rows], [("table", 2, "first")])
        self.assertEqual(sum("matching_reports AS" in sql for sql in statements), 1)
        with patch("database.now", return_value=self.time):
            rows, page = self.store.list_usage_timeline(1, play_view="grouped", page=(99, 2), reporter="missing")
        self.assertEqual((rows, page["page"], page["total"]), ([], 1, 0))

    def test_usage_window_tracks_unsorted_calls_and_snapshot_changes_within_one_minute(self):
        """预先读取后同一分钟有调用过期、未来调用生效，批次计数与筛选环境都要随之变化。"""
        start = self.time - DAY
        snap = dict(packages=[], tools={}, coverage={}, unity="6000.0")
        self.put(self.event("snapshot", start - 1, git_user_name="early", **snap))
        self.put(self.event("snapshot", start + 2, git_user_name="late", **snap))
        times = [self.time + 2, start, self.time - 5, start]
        with patch("compact_usage.record_usage", return_value=False):
            self.put(self.event("implementation", max(times), stage="editor-module", outcome="success",
                                step="table", unity="6000.0", calls=4, call_times=times))
        through = self.rows("SELECT MAX(id) FROM activity_receipts")[0][0]
        for offset, count, reporters in [(0, 3, ["early", "late"]), (1, 1, ["late"]), (2, 2, ["late"])]:
            with patch("database.now", return_value=self.time + offset):
                items, _ = self.store.list_usage_timeline(1, play_view="grouped", through=through)
                analysis = self.store.usage_analysis(1, through=through)
                choices = self.store.usage_timeline_options(1, through=through)
                self.assertEqual([row["call_count"] for row in items], [count])
                self.assertEqual([row["play_calls"] for row in analysis], [count])
                self.assertEqual(choices["reporter"], reporters)
                self.assertEqual(items[0]["observed_at"], self.time + (2 if offset == 2 else -5))
                self.assertEqual(items[0]["git_user_name"], "late")

    def test_group_reporter_tracks_latest_matching_call_across_workspaces(self):
        def report(workspace, kind, age, **fields):
            self.put(self.event(kind, self.time - age, **fields) | {"workspace": workspace})

        def grouped(**filters):
            with patch("database.now", return_value=self.time):
                items, _ = self.store.list_usage_timeline(1, play_view="grouped", **filters)
            item, = items
            return item["call_count"], item["git_user_name"], item["snapshot_at"]

        older, newer = self.workspace, uuid.uuid4().hex
        snapshot = {"packages": [], "tools": {}, "coverage": {}, "unity": "6000.0"}
        usage = {"module": "table", "operation": "nova-project-export-tables",
                 "entry": "skill", "source": "codex", "outcome": "success"}
        report(older, "snapshot", 100, git_user_name="Alice", **snapshot)
        report(newer, "snapshot", 90, git_user_name="Bob", **snapshot)
        report(newer, "usage", 10, **usage)
        report(older, "usage", 20, **usage)
        self.assertEqual(grouped(), (2, "Bob", self.time - 90))
        self.assertEqual(grouped(reporter="Alice"), (1, "Alice", self.time - 100))
        report(newer, "snapshot", 5, **snapshot)
        report(newer, "usage", 1, **usage)
        self.assertEqual(grouped(), (3, None, self.time - 5))

    def test_play_splits_across_days_and_preserves_unknown_sessions(self):
        today = self.time // DAY * DAY
        times = [today - 1, today - 1, today, today + 10]
        fields = {"stage": "editor-module", "outcome": "success", "step": "table", "unity": "6000.0"}
        self.put(self.event("implementation", times[-1], calls=len(times), call_times=times, **fields))
        self.put(self.event("implementation", today + 50, **fields))
        self.put(self.event("implementation", today + 60, calls=25, **fields))
        self.assertEqual(self.rows("""SELECT day,reports,play_calls,unmeasured_sessions,last_used
                                      FROM usage_rollups ORDER BY day"""),
                         [(today - DAY, 0, 2, 0, today - 1), (today, 3, 27, 1, today + 60)])
        self.assertEqual(self.rows("SELECT count(*) FROM play_call_spans"), [(0,)])
        self.assertEqual(self.rows("SELECT count(*) FROM activity_receipts WHERE kind='usage-group'"), [(0,)])
        self.assertTrue(all("call_times" not in fact for fact, in self.rows("SELECT last_fact FROM usage_rollups")))
        self.maintain(self.time + 31 * DAY)
        self.assertEqual(self.rows("SELECT day,snapshot_id,reports,play_calls,unmeasured_sessions FROM usage_rollups"),
                         [(0, "", 3, 29, 1)])

    def test_two_action_reports_and_children_in_either_order(self):
        for order in ("editor-first", "codex-first"):
            with self.subTest(order=order):
                self.workspace = uuid.uuid4().hex
                op_id = uuid.uuid4().hex
                child = self.event("implementation", self.time - 10, stage="config-export", unity="6000.0",
                                   outcome="failed", parent_action_operation=op_id)
                editor = self.action(self.time, "editor", op_id, "partial", driver="unknown")
                codex = self.action(self.time - 15, "codex", op_id, "executed", framework="0.7.99")
                for event in ([child, editor, codex] if order == "editor-first" else [codex, child, editor]):
                    self.put(event)
                self.assertEqual(self.rows("""SELECT operation,source,outcome,reports,development_calls,last_used
                    FROM usage_rollups WHERE workspace=? ORDER BY operation""", self.workspace),
                    [("config-export", "codex", "failed", 1, 1, self.time - 10),
                     ("nova.project.config.export-runtime", "codex", "partial", 1, 0, self.time)])
                self.assertEqual(self.rows("""SELECT report_id,version_min,version_max,linked FROM usage_rollup_actions
                    WHERE workspace=?""", self.workspace), [(editor["id"], "0.7.99", "0.8.0", 1)])
        # 同一键指向另一项不同的父操作，不能让它给子操作声明发起方。
        other = self.action(self.time, "codex", op_id, "success")
        other["data"].update(module="table", operation="nova.project.table.export")
        self.put(other)
        self.assertEqual(self.rows("SELECT source FROM usage_rollups WHERE workspace=? AND operation='config-export'",
                                   self.workspace), [("legacy",)])

    def test_cross_upgrade_and_cutoff_replays(self):
        op_id = uuid.uuid4().hex
        old = self.action(self.time - 60, "editor", op_id, "success", driver="unknown")
        with self.store.connect() as db:
            db.execute("INSERT INTO reports VALUES (?,?,?,?,?,?,?,?,NULL)",
                       (self.project, old["id"], old["workspace"], old["kind"], digest(encoded(old)),
                        encoded(old["data"]), old["observed_at"], self.time))
        child = self.event("implementation", self.time - 30, stage="config-export", unity="6000.0",
                           outcome="failed", parent_action_operation=op_id)
        self.put(child)
        self.put(self.action(self.time - 50, "codex", op_id, "executed"))
        for _ in range(4):
            self.put(self.action(self.time - 50, "codex", op_id, "executed"))
        self.assertEqual(self.rows("SELECT count(*) FROM reports WHERE kind='usage'"), [(2,)])
        self.assertEqual(self.rows("SELECT reports,source FROM usage_rollups"), [(1, "codex")])
        self.assertEqual(self.rows("SELECT count(*) FROM current_usage"), [(1,)])
        self.maintain(self.time + 366 * DAY)
        self.assertEqual(self.rows("SELECT count(*) FROM usage_rollup_receipts"), [(0,)])
        self.assertEqual(self.rows("SELECT count(*) FROM usage_rollup_members"), [(0,)])
        self.time += 366 * DAY
        self.assertFalse(self.put(child)[0])
        self.assertEqual(self.rows("SELECT day,reports,source FROM usage_rollups"), [(0, 1, "codex")])

    def test_archived_action_enriches_driver_without_new_detail(self):
        op_id = uuid.uuid4().hex
        parent = self.action(self.time, "codex", op_id, "executed")
        with self.store.connect() as db:
            db.execute("INSERT INTO archived_action_drivers VALUES(?,?,?,?,?,?)",
                       (self.project, self.workspace, op_id, "config", parent["data"]["operation"], "legacy"))
        self.put(self.event("implementation", self.time - 1, stage="config-export", unity="6000.0",
                            outcome="failed", parent_action_operation=op_id))
        self.put(parent)
        self.put(parent | {"id": uuid.uuid4().hex})
        self.assertEqual(self.rows("SELECT count(*) FROM reports"), [(0,)])
        self.assertEqual(self.rows("SELECT source FROM archived_action_drivers"), [("codex",)])
        self.assertEqual(self.rows("SELECT reports,source FROM usage_rollups"), [(1, "codex")])

    def test_retention_merges_snapshots_and_preserves_newest_occurrence(self):
        cutoff = window_start(self.time, 30)
        fields = {"module": "test", "operation": "test", "entry": "skill", "source": "codex", "outcome": "failed"}
        for offset in (-1, 1, 2 * DAY):
            stamp = cutoff + offset
            self.put(self.event("snapshot", stamp - 1, **{"unity": "6000.0"}))
            self.put(self.event("usage", stamp, **fields))
        rows = self.rows("SELECT day,snapshot_id FROM usage_rollups ORDER BY day")
        self.assertEqual(rows[0], (0, ""))
        self.assertEqual(len({snapshot for day, snapshot in rows if day}), 2)
        self.maintain(self.time + 4 * DAY)
        self.assertEqual(self.rows("SELECT day,snapshot_id,reports,last_used FROM usage_rollups"),
                         [(0, "", 3, cutoff + 2 * DAY)])

    def test_future_clock_does_not_hide_earlier_calls_in_same_utc_day(self):
        fields = {"module": "test", "operation": "test", "entry": "skill", "source": "codex", "outcome": "success"}
        for offset in (-20, 30, 40):
            self.put(self.event("usage", self.time + offset, **fields))
        for offset, expected in ((0, 1), (30, 2), (40, 3)):
            at = self.time + offset
            self.assertEqual(self.rows("SELECT sum(reports) FROM usage_rollups WHERE last_used<=?", at), [(expected,)])
            self.maintain(at)
            self.assertEqual(self.rows("SELECT sum(reports) FROM usage_rollups WHERE last_used<=?", at), [(expected,)])
        self.assertEqual(self.rows("SELECT pending_at,reports,last_used FROM usage_rollups"), [(0, 3, self.time + 40)])
