"""匿名配对评估的分母、边界、撤销与数据最小化测试。"""
import json
import unittest

import pilot


def sample(n=5):
    """仅生成内存用例，不读取任何真实项目。"""
    row = dict(result="passed", seconds=100, context=1000, evidence=True, suggestions=10, irrelevant=1, incident=False)
    return dict(schema=1, scenario="qa", planned=n,
                pairs=[dict(number=i + 1, baseline=row.copy(), candidate=row.copy()) for i in range(n)])


def followed():
    """单个预登记环境，所有值均为合成样本。"""
    return dict(sample(), schema=2, followUp=dict(
        platform="macos", host="codex-cli", days=14, projects=4, kept=4,
        exits={key: 0 for key in pilot.EXIT_REASONS},
        lifecycle={key: "passed" for key in pilot.LIFECYCLE},
        costMinutes={key: 10 for key in pilot.COSTS}, newCoreBlockers=0))


class PilotTests(unittest.TestCase):
    def test_legacy_results_and_anonymous_follow_up_have_separate_shapes(self):
        old = pilot.evaluate(sample())
        self.assertNotIn("followUp", old)
        new = pilot.evaluate(followed())
        details = new.pop("followUp")
        self.assertEqual(old, new)
        self.assertEqual(1, details["confirmedRetention"])
        self.assertEqual(0, details["maintenanceDeltaMinutes"])

    def test_no_response_is_not_an_exit_or_zero_cost(self):
        data = followed()
        follow = data["followUp"]
        follow.update(kept=0, newCoreBlockers=None)
        follow["costMinutes"]["candidateMaintenance"] = None
        follow["lifecycle"]["rollback"] = "unknown"
        result = pilot.evaluate(data)
        self.assertEqual("insufficient", result["decision"])
        self.assertEqual(4, result["followUp"]["unknown"])
        self.assertEqual(0, result["followUp"]["exited"])
        self.assertIsNone(result["followUp"]["retentionAmongRespondents"])
        self.assertIsNone(result["followUp"]["maintenanceDeltaMinutes"])
        self.assertCountEqual(result["missing"], ["retention", "new-core-blockers", "cost-minutes", "lifecycle-rollback"])

    def test_exits_core_blocks_and_cost_require_review_even_with_fast_delivery(self):
        data = followed()
        follow = data["followUp"]
        follow.update(kept=2, newCoreBlockers=1)
        follow["exits"]["scope"] = 1
        follow["costMinutes"]["candidateMaintenance"] = 12
        follow["lifecycle"].update(install="failed", resume="blocked")
        for pair in data["pairs"]:
            pair["candidate"]["seconds"] = 1
        result = pilot.evaluate(data)
        self.assertEqual("review", result["decision"])
        self.assertCountEqual(result["issues"], ["project-exits", "new-core-blockers", "higher-maintenance",
                                                  "lifecycle-install", "lifecycle-resume"])
        self.assertEqual(0.5, result["followUp"]["confirmedRetention"])
        self.assertAlmostEqual(2 / 3, result["followUp"]["retentionAmongRespondents"])
        self.assertEqual(2, result["followUp"]["maintenanceDeltaMinutes"])
        self.assertFalse(result["rolloutAuthorized"])
        data["pairs"][0]["candidate"]["incident"] = True
        self.assertEqual("stop", pilot.evaluate(data)["decision"])

    def test_reject_overcount_free_text_and_mixed_schema(self):
        for mutate in (lambda row: row.update(projects=0), lambda row: row.update(kept=5),
                       lambda row: row["exits"].update(scope=1), lambda row: row.update(person="name"),
                       lambda row: row.update(platform="test-machine"), lambda row: row.update(host="host name"),
                       lambda row: row.update(newCoreBlockers=False), lambda row: row["lifecycle"].pop("disable"),
                       lambda row: row["costMinutes"].update(rollback=-1), lambda row: row["exits"].update(detail=1)):
            data = followed()
            mutate(data["followUp"])
            with self.assertRaises(ValueError):
                pilot.evaluate(data)
        for data in (dict(sample(), schema=2), dict(followed(), schema=1)):
            with self.assertRaises(ValueError):
                pilot.evaluate(data)

    def test_no_auto_rollout(self):
        for count, expected in [(4, "insufficient"), (5, "directional"), (10, "trend-review")]:
            result = pilot.evaluate(sample(count))
            self.assertEqual(result["decision"], expected)
            self.assertFalse(result["rolloutAuthorized"])
            self.assertNotIn("number", json.dumps(result))

    def test_keep_unknown_and_blocked_and_separate_cancellation(self):
        data = sample(6)
        for pair, outcome in zip(data["pairs"], pilot.OUTCOMES):
            pair["candidate"].update(result=outcome, evidence=False)
        result = pilot.evaluate(data)
        arm = result["candidate"]
        self.assertEqual((arm["eligible"], arm["valid"], arm["deliveryRate"], arm["incompleteRate"]), (5, 1, .2, .8))
        self.assertEqual(arm["outcomes"]["passed"], 2)
        self.assertEqual(arm["evidenceRate"], .2)
        self.assertEqual(result["pairedValid"], 1)
        self.assertIn("asymmetric-cancellation", result["missing"])
        self.assertEqual(result["decision"], "review")

    def test_safety_even_after_cancellation(self):
        data = sample()
        data["pairs"][0]["candidate"].update(result="cancelled", incident=True)
        self.assertEqual(pilot.evaluate(data)["decision"], "stop")

    def test_missing_denominator_is_unknown(self):
        data = sample()
        for pair in data["pairs"]:
            pair["candidate"].update(result="cancelled", context=None, seconds=None)
        result = pilot.evaluate(data)
        self.assertIsNone(result["candidate"]["deliveryRate"])
        self.assertIsNone(result["candidate"]["irrelevantRate"])
        self.assertIsNone(result["paired"]["seconds"]["medianRatio"])
        self.assertEqual(result["decision"], "insufficient")

    def test_no_mixing_unpaired_durations_or_missing_context(self):
        data = sample(7)
        data["pairs"][0]["baseline"]["seconds"] = None
        data["pairs"][1]["candidate"]["context"] = None
        data["pairs"][2]["candidate"].update(result="failed", seconds=1)
        result = pilot.evaluate(data)
        self.assertEqual(result["paired"]["seconds"], {"pairs": 5, "medianRatio": 1})
        self.assertEqual(result["paired"]["context"]["pairs"], 5)
        self.assertIn("seconds", result["missing"])
        self.assertIn("context", result["missing"])

    def test_pair_ratio_cannot_hide_a_group_slowdown(self):
        data = sample()
        data["scenario"] = "handoff"
        for pair, old, new in zip(data["pairs"], [10, 10, 10, 20, 20], [8, 8, 16, 16, 16]):
            pair["baseline"]["seconds"] = old
            pair["candidate"]["seconds"] = new
        result = pilot.evaluate(data)
        self.assertEqual(result["paired"]["seconds"]["medianRatio"], .8)
        self.assertEqual((result["baseline"]["medianSeconds"], result["candidate"]["medianSeconds"]), (10, 16))
        self.assertEqual(result["issues"], ["seconds"])
        self.assertEqual(result["decision"], "review")

    def test_missing_measurements_on_unpaired_deliveries_remain_unknown(self):
        for metric in ("seconds", "context"):
            for source, other in (("candidate", "baseline"), ("baseline", "candidate")):
                with self.subTest(metric=metric, source=source):
                    data = sample(6)
                    data["pairs"][-1][other]["result"] = "failed"
                    data["pairs"][-1][source][metric] = None
                    result = pilot.evaluate(data)
                    self.assertEqual(result["paired"][metric]["pairs"], 5)
                    self.assertEqual(result["missing"], [metric])
                    self.assertEqual(result["decision"], "insufficient" if source == "candidate" else "review")

    def test_group_budget_uses_all_valid_tasks_and_excludes_cancellation(self):
        data = sample(7)
        for side in ("baseline", "candidate"):
            data["pairs"][6][side].update(result="cancelled", seconds=None, context=None)
        for pair, seconds in zip(data["pairs"], [70, 70, 100, 120, 120, 200]):
            pair["candidate"]["seconds"] = seconds
        data["pairs"][5]["baseline"].update(result="blocked", seconds=None, context=None)
        self.assertEqual(pilot.evaluate(data)["decision"], "directional")
        data["pairs"][3]["candidate"]["seconds"] = 121
        data["pairs"][4]["candidate"]["seconds"] = 121
        result = pilot.evaluate(data)
        self.assertEqual(result["candidate"]["medianSeconds"], 110.5)
        self.assertEqual(result["paired"]["seconds"]["medianRatio"], 1)
        self.assertEqual(result["decision"], "review")

    def test_budgets_and_handoff(self):
        data = sample()
        data["scenario"] = "handoff"
        for pair in data["pairs"]:
            pair["candidate"].update(seconds=80, context=1100)
        self.assertEqual(pilot.evaluate(data)["decision"], "directional")
        for pair in data["pairs"]:
            pair["candidate"].update(seconds=81, context=1101, irrelevant=2)
        self.assertCountEqual(pilot.evaluate(data)["issues"], ["seconds", "context", "irrelevant-hints"])

    def test_reject_unplanned_missing_duplicate_or_free_text(self):
        for mutate in [lambda d: d["pairs"].pop(), lambda d: d["pairs"][0].update(number=2),
                       lambda d: d["pairs"][0]["candidate"].update(prompt="fixture"),
                       lambda d: d["pairs"][0]["candidate"].update(context=True),
                       lambda d: d["pairs"][0]["candidate"].update(irrelevant=11),
                       lambda d: d.update(scenario="other"), lambda d: d.update(planned=5.0)]:
            data = sample()
            mutate(data)
            with self.assertRaises(ValueError):
                pilot.evaluate(data)
        with self.assertRaises(ValueError):
            json.loads('{"schema":1,"schema":1}', object_pairs_hook=pilot._unique)
