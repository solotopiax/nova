"""从自动上报 HTTP 入口验证 Play 批次、旧入口重试和原子回滚。"""

import time
import unittest
from uuid import uuid4

import test_nova_issues as fixtures


class PlayBatchHTTP(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.IssuesTest.setUpClass()

    def setUp(self):
        self.app = fixtures.IssuesTest()
        self.addCleanup(self.app.doCleanups)
        self.app.setUp()
        self.ws = uuid4().hex
        self.headers = {"X-Nova-Project": "auto-" + uuid4().hex, "Authorization": "Bearer " + "a" * 64}
        self.at = int(time.time()) - 60

    def rows(self, sql):
        with self.app.database.connect() as db:
            return list(map(tuple, db.execute(sql)))

    def post(self, *, headers=None, **fields):
        return self.app.http("/api/v1/auto-reports", dict(name="合并测试", **fields), headers or self.headers)[:2]

    def play(self, at=None, **changes):
        stamp = at or self.at
        data = dict(framework="0.7.32", unity="6000.4.2f1", stage="editor-module", driver="editor",
                    step="sound", outcome="success", calls=3, call_counts=[[stamp, 3]])
        return dict(version=1, workspace=self.ws, kind="implementation", observed_at=stamp,
                    id=uuid4().hex, data=data | changes)

    def snapshot(self, at, reporter, facts=()):
        data = dict(framework="0.7.32", unity="6000.4.2f1", packages=[], tools={}, coverage={},
                    git_user_name=reporter, schema=2, facts=list(facts))
        return dict(version=1, workspace=self.ws, kind="snapshot", observed_at=at, id=uuid4().hex, data=data)

    def test_retries_across_single_batch_and_embedded_reports_count_only_once(self):
        self.assertIs(self.app.http("/health")[1]["play_batch_v1"], True)
        first = self.play(calls=500, call_counts=[[self.at, 500]])
        second = self.play(step="asset")
        single = dict(first, data=dict(first["data"], call_times=[self.at] * 500))
        del single["data"]["call_counts"]
        self.assertEqual(self.post(report=single)[0], 201)
        self.assertEqual(self.post(reports=[first, second]),
                         (201, {"accepted": True, "ids": [first["id"], second["id"]]}))
        self.assertEqual(self.post(reports=[second, first]),
                         (200, {"accepted": True, "ids": [second["id"], first["id"]]}))
        self.assertEqual(self.post(report=single)[0], 200)
        fact = dict(single["data"], id=single["id"], observed_at=self.at)
        third = self.play()
        new = dict(fact, id=third["id"], calls=3, call_times=[self.at] * 3)
        self.assertEqual(self.post(report=self.snapshot(self.at + 1, "甲", [fact, new]))[0], 201)
        self.assertEqual(self.post(reports=[third])[0], 200)
        self.assertEqual(self.rows("SELECT SUM(reports),SUM(play_calls) FROM usage_rollups"), [(3, 506)])
        self.assertEqual(self.rows("SELECT COUNT(*) FROM usage_rollup_receipts"), [(3,)])
        self.assertEqual(self.rows("SELECT kind FROM reports"), [("snapshot",)])
        self.assertEqual(self.rows("SELECT COUNT(*) FROM play_call_spans"), [(0,)])

    def test_occurrences_keep_order_day_reporter_and_snapshot_reference(self):
        midnight = self.at // 86400 * 86400 - 86400
        old = self.snapshot(midnight - 10, "甲")
        latest = self.snapshot(midnight + 5, "乙")
        for snap in (latest, old):
            self.assertEqual(self.post(report=snap)[0], 201)
        # 跨日、跨署名、同一秒分段并出现时钟回拨。传输只能改变表示方式。
        times = [midnight - 1] * 2 + [midnight + 6, midnight, midnight + 6]
        event = self.play(midnight + 6, calls=5, environment_snapshot_id=latest["id"],
                          call_counts=[[midnight - 1, 2], [midnight + 6, 1], [midnight, 1], [midnight + 6, 1]])
        self.assertEqual(self.post(reports=[event])[0], 201)
        single = dict(event, data=dict(event["data"], call_times=times))
        del single["data"]["call_counts"]
        self.assertEqual(self.post(report=single)[0], 200)
        del single["data"]["environment_snapshot_id"]
        self.assertEqual(self.post(report=single)[0], 200)
        self.assertEqual(self.rows("SELECT day,snapshot_id,reports,play_calls,last_used FROM usage_rollups ORDER BY last_used"),
                         [(midnight - 86400, old["id"], 0, 2, midnight - 1),
                          (midnight, old["id"], 0, 1, midnight), (midnight, latest["id"], 1, 2, midnight + 6)])
        for name, total in (("甲", 3), ("乙", 2)):
            items, _ = self.app.database.list_usage_timeline(7, play_view="grouped", reporter=name)
            self.assertEqual([item["call_count"] for item in items], [total])

    def test_atomic_rollback_on_stale_reference_or_conflict_and_auth_before_retry(self):
        first = self.play()
        stale = self.play(environment_snapshot_id=uuid4().hex)
        self.assertEqual(self.post(reports=[first, stale])[0], 412)
        for table in ("automatic_workspaces", "usage_rollups", "usage_rollup_receipts"):
            self.assertEqual(self.rows(f"SELECT COUNT(*) FROM {table}"), [(0,)])
        self.assertEqual(self.post(reports=[first])[0], 201)
        unrelated = dict(id=first["id"], observed_at=self.at, stage="config-export", outcome="success")
        self.assertEqual(self.post(report=self.snapshot(self.at + 1, "甲", [unrelated]))[0], 409)
        self.assertEqual(self.rows("SELECT COUNT(*) FROM reports"), [(0,)])
        wrong = self.headers | {"Authorization": "Bearer " + "b" * 64}
        self.assertEqual(self.post(reports=[first], headers=wrong)[0], 401)
        changed = dict(first, data=first["data"] | {"step": "table"})
        another = self.play()
        self.assertEqual(self.post(reports=[another, changed])[0], 409)
        self.assertEqual(self.rows("SELECT reports,play_calls FROM usage_rollups"), [(1, 3)])
        self.assertEqual(self.post(reports=[another])[0], 201)
        self.assertEqual(self.rows("SELECT reports,play_calls FROM usage_rollups"), [(2, 6)])

    def test_only_bounded_valid_batches_are_admitted(self):
        report = self.play()
        self.assertEqual(self.post(report=report)[0], 400)
        self.assertEqual(self.post(report=report, reports=[report])[0], 400)
        bad = [[], [self.play() for _ in range(21)], [report, report],
               [report, dict(self.play(), workspace=uuid4().hex)], [None], [dict(report, version=2)],
               [dict(report, kind="usage")], [self.play(stage="config-load")], [self.play(outcome="failed")],
               [self.play(calls=True)], [self.play(calls=501, call_counts=[[self.at, 501]])],
               [self.play(call_times=[self.at] * 3)]]
        for pair in ([], [[self.at]], [[self.at, True]], [[self.at, 2]], [[self.at, 4]], [[self.at, 0]],
                     [[True, 3]], [[self.at - 1, 3]], [[self.at + 1, 3]], [[self.at, 3], [self.at, 1]]):
            bad.append([self.play(call_counts=pair)])
        for index, reports in enumerate(bad):
            with self.subTest(case=index):
                self.assertEqual(self.post(reports=reports)[0], 400)
        self.assertEqual(self.rows("SELECT COUNT(*) FROM automatic_workspaces"), [(0,)])
        full = [self.play(calls=500, call_counts=[[self.at, 500]]) for _ in range(20)]
        self.assertEqual(self.post(reports=full), (201, {"accepted": True, "ids": [r["id"] for r in full]}))
        self.assertEqual(self.rows("SELECT reports,play_calls FROM usage_rollups"), [(20, 10000)])
