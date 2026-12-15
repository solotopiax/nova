"""用真实上报、维护台和版本健康查询验证编译分组及恢复证据。"""

import time
import unittest
import uuid

import test_nova_issues as fixtures
import version_health


class CompilationReviewTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.IssuesTest.setUpClass()

    def setUp(self):
        self.service = fixtures.IssuesTest()
        self.service.setUp()
        self.addCleanup(self.service.doCleanups)
        self.session = self.service.login()
        self.workspace = uuid.uuid4().hex
        self.trace = uuid.uuid4().hex
        self.batch = uuid.uuid4().hex
        self.at = int(time.time()) - 200
        self.route = "/api/maintainer/issues?group=compilation&page=1&page_size=10"

    def submit(self, kind, data, offset=0, workspace=None):
        event = {"version": 1, "id": uuid.uuid4().hex, "workspace": workspace or self.workspace,
                 "observed_at": self.at + offset, "kind": kind, "data": {"framework": "1.0.0", **data}}
        status, result, _ = self.service.ingest(event)
        self.assertEqual(status, 201, result)
        return result.get("issue_id")

    def issue(self, case, origin="callback", batch="round", offset=0, workspace=None, assembly="NovaFramework.Editor"):
        evidence = {"unity.compiler": "包版本 1.0.0。"}
        if origin:
            evidence.update({"unity.diagnostic.origin": origin, "unity.compilation.followup": self.trace})
        if batch:
            evidence["unity.compilation." + batch] = self.batch
        if assembly:
            evidence["unity.compiler.assembly"] = assembly
        return self.submit("issue", dict(code=f"unity.CS0246.case{case}", area="editor-compilation", source="editor",
            title="编译错误 CS0246", summary=f"Packages/com.solotopia.nova.framework/Entry.cs({case},3)",
            expected="包代码可以编译。", actual="Unity 编译器报告 CS0246。",
            evidence=[dict(source=k, detail=v) for k, v in evidence.items()]), offset, workspace)

    def verify(self, outcome, offset, workspace=None, **changes):
        data = dict(source="editor", trace=self.trace, stage="verify", operation="editor-compilation", outcome=outcome)
        self.submit("workflow", data | changes, offset, workspace)

    def get(self, path=None, post=None):
        status, result, _ = self.service.http(path or self.route, payload=post, headers=self.session)
        self.assertEqual(status, 200, result)
        return result

    def health(self):
        with self.service.database.connect() as db:
            return version_health.issue_index(db, int(time.time()))

    def test_group_before_pagination_and_keep_numbered_actions(self):
        first = [self.issue(i, offset=i) for i in range(1, 13)]
        self.batch = uuid.uuid4().hex
        second = self.issue(20, offset=12)
        self.issue(21, offset=12, workspace=uuid.uuid4().hex)
        view = self.get()
        self.assertEqual(view["pagination"], dict(page=1, page_size=10, total=3, issue_count=14))
        self.assertEqual({r["project_id"] for r in view["issues"]}, {"project-a"})
        self.assertEqual([len(r["members"]) for r in view["issues"]], [1, 1, 12])
        self.assertCountEqual([r["id"] for r in view["issues"][-1]["members"]], first)
        self.assertEqual(self.get(self.route + "&q=%23" + str(second))["pagination"]["issue_count"], 1)
        raw = self.get(self.route.replace("group=compilation", "group="))
        self.assertEqual(raw["pagination"]["total"], 14)
        self.assertNotIn("members", raw["issues"][0])
        self.assertEqual(self.get("/api/maintainer/issues/" + str(second))["issue"]["status"], "open")
        board = self.get("/api/maintainer/workbench?group=compilation")
        self.assertEqual({r["project_id"] for r in board["issues"]}, {"project-a"})
        self.assertEqual(board["summary"]["open_issues"], 14)
        self.assertEqual(len(board["issues"]), 3)

    def test_logs_are_collections_and_legacy_groups_never_imply_one_compile(self):
        history = self.issue(1, "previous-editor-log", "scan", assembly=None)
        self.issue(2, "previous-editor-log", "scan", offset=1, assembly=None)
        self.issue(3, "editor-log", "scan", assembly=None)
        self.issue(4, "previous-editor-log", None, assembly=None)
        self.issue(5, "previous-editor-log", None, assembly=None)
        self.verify("success", 10)
        self.assertFalse(self.health())
        self.issue(6, None, None, assembly=None)
        self.issue(7, None, None, assembly=None)
        groups = self.get()["issues"]
        self.assertCountEqual([(r["kind"], len(r["members"])) for r in groups],
                              [("scan", 2), ("scan", 1), ("log", 2), ("legacy", 2)])
        self.assertTrue(all(g["compilation"]["state"] == "unknown" for g in groups))
        occurrence, = self.get(f"/api/maintainer/issues/{history}")["occurrences"]
        self.assertEqual(occurrence["compilation"]["origin"], "previous-editor-log")
        self.assertEqual(occurrence["compilation"]["at"], self.at)

    def test_only_complete_followup_after_matching_upgrade_recovers_this_workspace(self):
        key = self.issue(1)
        self.verify("success", -5, stage="upgrade", operation="framework-loaded",
                    previous_version="0.9.0", target_version="1.0.0")
        self.verify("success", 1, trace=uuid.uuid4().hex)
        self.verify("success", 2, workspace=uuid.uuid4().hex)
        self.verify("success", 3, operation="game-build")
        self.verify("success", 0)
        review = lambda: self.get()["issues"][0]["compilation"]
        self.assertEqual(review()["state"], "pending")
        self.assertEqual(review()["upgrade"]["steps"]["framework-loaded"], self.at - 5)
        self.verify("failed", 4)
        self.assertEqual(review()["state"], "failed")
        self.verify("partial", 5, reason="assembly-coverage-incomplete")
        self.assertEqual(review()["state"], "partial")
        self.verify("success", 6, framework="1.0.1")
        self.assertNotEqual(review()["state"], "recovered")
        self.assertTrue(self.health())
        self.verify("success", 8)
        self.assertEqual(review()["state"], "recovered")
        self.assertFalse(self.health())
        self.assertEqual(self.get(f"/api/maintainer/issues/{key}")["issue"]["status"], "open")
        self.issue(1, workspace=uuid.uuid4().hex, offset=9)
        self.assertTrue(self.health())
        self.assertEqual(review()["state"], "pending")
        latest, earlier = self.get(f"/api/maintainer/issues/{key}")["occurrences"]
        self.assertEqual(earlier["compilation"]["state"], "recovered")
        self.assertEqual(latest["compilation"]["state"], "pending")
