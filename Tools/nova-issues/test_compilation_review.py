"""用真实上报、维护台和版本健康查询验证编译分组及恢复证据。"""

import time
import unittest
import uuid
from unittest.mock import patch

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

    def test_workbench_updates_whole_compilation_across_pages_atomically(self):
        """工作台显示的 338 条可一次处理，任一版本不符时没有部分写入。"""
        for index in range(338):
            self.issue(index)
        self.batch = uuid.uuid4().hex
        outside = self.issue(339)
        page = self.get("/api/maintainer/page?view=workbench")
        self.assertIn("taoye", page["assignees"])
        group = max(self.get("/api/maintainer/workbench?group=compilation")["issues"],
                    key=lambda item: len(item["members"]))
        targets = [dict(id=item["id"], revision=item["revision"]) for item in group["members"]]
        self.assertEqual(len(targets), 338)
        route = "/api/maintainer/issues/batch"
        batch = dict(action="update", issues=targets, changes=dict(status="closed", assignee="taoye", note="已排查"))
        self.assertEqual(self.service.http(route, batch, self.session)[0], 400)
        batch["compilation"] = dict(project_id=group["project_id"], through=page["activity"]["latest"])
        self.assertEqual(self.service.http(route, batch | {"action": "delete"}, self.session)[0], 403)
        targets[-1]["revision"] += 1
        self.assertEqual(self.service.http(route, batch, self.session)[0], 409)
        targets[-1]["revision"] -= 1
        with self.service.database.connect() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM history").fetchone()[0], 0)
        self.assertEqual(self.get(route, batch), {"count": 338})
        with self.service.database.connect() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM history WHERE note='已排查'").fetchone()[0], 338)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM issues WHERE status='closed' AND assignee='taoye'")
                             .fetchone()[0], 338)
            self.assertEqual(db.execute("SELECT status FROM issues WHERE id=?", (outside,)).fetchone()[0], "open")

    def test_compilation_batch_rechecks_new_reports_and_requires_explicit_recurrence_review(self):
        issue = self.issue(1)
        route = "/api/maintainer/issues/batch"
        def through():
            return self.get("/api/maintainer/page?view=issues")["activity"]["latest"]
        scope = dict(project_id="project-a", through=through())
        target = dict(id=issue, revision=1)
        batch = dict(action="update", issues=[target], changes=dict(status="closed"), compilation=scope)
        self.assertEqual(self.issue(1), issue)
        self.assertEqual(self.service.http(route, batch, self.session)[0], 409)
        scope["through"] = through()
        self.assertEqual(self.service.http(route, batch | {"compilation": scope | {"project_id": "other"}},
                                           self.session)[0], 409)
        self.get(route, batch)
        self.assertEqual(self.issue(1, offset=210), issue)
        scope["through"] = through()
        target["revision"] += 1
        self.get(route, batch)
        self.assertTrue(self.get(f"/api/maintainer/issues/{issue}")["issue"]["recurred"])
        target["revision"] += 1
        scope["confirm_recurred"] = True
        self.get(route, batch)
        detail = self.get(f"/api/maintainer/issues/{issue}")
        self.assertFalse(detail["issue"]["recurred"])
        self.assertTrue(any("已核对本次新发生" in row["note"] for row in detail["history"]))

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

    def test_backfill_does_not_replace_current_environment_or_prove_recurrence(self):
        key = self.issue(1)
        path = f"/api/maintainer/issues/{key}"
        with patch("database.now", return_value=self.at + 1):
            self.get(path, dict(status="closed", revision=1, assignee="", note="", fixed_version="1.0.0"))
        self.submit("snapshot", dict(framework="2.0.0", unity="6000.4.2f1", packages=[], tools={}, coverage={}), 2)
        self.issue(1, "previous-editor-log", "scan", offset=4)
        project, = self.get(path)["projects"]
        self.assertEqual(project["follow_up"], "new_record")
        self.assertEqual(project["workspaces"][0]["current_version"], "2.0.0")
        self.issue(1, offset=3)
        project, = self.get(path)["projects"]
        self.assertEqual(project["follow_up"], "recurred")
        self.assertEqual(project["workspaces"][0]["recurrence"]["at"], self.at + 3)

    def test_project_follow_up_requires_matching_upgrade_and_full_retest(self):
        key = self.issue(1)
        path = f"/api/maintainer/issues/{key}"
        self.get(path, dict(status="closed", revision=1, assignee="", note="", fixed_version="2.0.0"))
        self.verify("success", 1, stage="upgrade", operation="framework-loaded",
                    framework="2.0.0", previous_version="1.0.0", target_version="2.0.0")
        snapshot = dict(unity="6000.4.2f1", packages=[], tools={}, coverage={})
        self.submit("snapshot", dict(snapshot, framework="2.0.0"), 2)
        self.verify("success", 3, workspace=uuid.uuid4().hex, framework="2.0.0")
        follow = lambda: self.get(path)["projects"][0]["follow_up"]
        self.assertEqual(follow(), "verify")
        self.verify("partial", 4, reason="assembly-coverage-incomplete", framework="2.0.0")
        self.assertEqual(follow(), "verify")
        self.verify("success", 5, framework="2.0.0")
        self.assertEqual(follow(), "recovered")
        self.submit("snapshot", dict(snapshot, framework="3.0.0"), 6)
        self.assertEqual(follow(), "verify")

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
