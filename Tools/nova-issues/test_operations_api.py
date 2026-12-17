"""用临时数据库和真实 HTTP 请求验证远程分析、业务维护和原始记录保护。"""

import json
import unittest
from unittest.mock import patch
import uuid

import operations
import test_patrol_rules as fixtures


class OperationsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.PatrolTest.setUpClass()

    def setUp(self):
        self.f = fixtures.PatrolTest()
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()
        self.http = self.f.service.http
        self.tokens = "/api/maintainer/api-tokens"
        self.reader = self.issue_token("analysis")
        self.writer = self.issue_token("manage")

    def issue_token(self, access):
        code, data, _ = self.http(self.tokens, {"name": "测试", "access": access}, self.f.session)
        self.assertEqual(code, 201)
        return {"Authorization": "Bearer " + data["token"]}

    def call(self, path, payload=None, *, headers=None, method=None, status=200):
        code, data, _ = self.http("/api/ops/" + path, payload, self.reader if headers is None else headers, method=method)
        self.assertEqual(code, status, data)
        return data

    def test_grants_revocation_and_isolation(self):
        scoped = self.f.monitor.create_token("项目甲", "taoye", "project-a")
        for headers in ({}, self.f.session, self.f.reader, {"Authorization": "Bearer " + scoped},
                        {"Authorization": "Bearer " + self.f.service.project_token}):
            self.call("catalog", headers=headers, status=401)
        for headers in (self.reader, self.writer):
            for url in (self.tokens, "/api/read/projects"):
                self.assertEqual(self.http(url, headers=headers)[0], 401)
            for path in ("api-tokens", "disk-cleanup", "api-tokens/1", "projects/project-a/rotate",
                         "projects/project-a/records", "projects/project-a/records.jsonl", "issues/1/projects"):
                self.call(path, {}, headers=headers, status=404)
            self.call("projects/project-a/records", headers=headers, method="DELETE", status=404)
        for body in ({"access": "manage", "project_id": "project-a"}, {"access": "all"}):
            self.assertEqual(self.http(self.tokens, {"name": "错误", **body}, self.f.session)[0], 400)
        self.assertEqual(self.http(self.tokens, {"name": "错误", "access": "manage"},
                                   self.f.session | {"X-Nova-CSRF": ""})[0], 403)
        routes = self.call("catalog")["routes"]
        self.assertEqual(list(routes), ["GET"])
        self.assertIn("多选", routes["GET"]["studio"])
        self.call("identity/team", {"name": "新团队"}, headers=self.writer, status=404)
        changes = dict(id=1, team="", previous_team="", role="", previous_role="",
                       previous_reporter="Alice", alias="别名", previous_alias="")
        self.call("identity/member", changes, headers=self.writer, status=400)
        self.assertEqual(set(self.call("catalog", headers=self.writer)["routes"]), {"GET", "POST", "DELETE"})
        self.call("projects", {}, status=403)
        self.call("projects/project-a", method="DELETE", status=403)
        tokens = self.http(self.tokens, headers=self.f.session)[1]["tokens"]
        self.assertNotIn("token_hash", str(tokens))
        token, = [t for t in tokens if t["access"] == "manage"]
        self.assertTrue(token["last_used_at"])
        self.assertEqual(self.http(self.tokens + "/" + str(token["id"]), headers=self.f.session, method="DELETE")[0], 200)
        self.call("catalog", headers=self.writer, status=401)

    def test_snapshot_filters_same_second_cursor_and_jsonl(self):
        f = self.f
        for name in ("甲", "", ""):
            f.snap(at=f.now-10, editor_framework="0.7.31", **({"git_user_name": name} if name else {}))
        f.snap(at=f.now-11, workspace=uuid.uuid4().hex)
        path = "projects/project-a/records"
        query = f"?kind=snapshot&workspace={f.ws[:8]}&framework=0.7.31&since={f.now-10}&until={f.now}&git_name=missing"
        first = self.call(path + query + "&limit=1")
        rows = self.call(path + query)["records"]
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(r["workspace"] == f.ws and "git_user_name" not in r["data"] for r in rows))
        self.assertNotIn("digest", str(rows))
        self.assertEqual(first["records"] + self.call(path + query + "&cursor=" + first["next_cursor"])["records"], rows)
        self.assertEqual(self.call(path + query.replace("missing", "present"))["records"][0]["data"]["git_user_name"], "甲")
        code, body, headers = self.http("/api/ops/" + path + ".jsonl" + query + "&limit=1", headers=self.reader)
        self.assertEqual(code, 200)
        self.assertEqual(headers["X-Next-Cursor"], first["next_cursor"])
        self.assertEqual(json.loads(body), rows[0])
        self.assertEqual(self.call(path + f"?kind=snapshot&until={f.now-10}")["records"][0]["observed_at"], f.now-11)
        for extra in ("", "?kind=unknown", "?kind=snapshot&limit=0", "?kind=heartbeat&git_name=present",
                      "?kind=snapshot&kind=task", "?kind=snapshot&sql=x", "?kind=issue&workspace=*",
                      "?kind=issue&cursor=x", "?kind=task&since=123&until=99"):
            self.call(path + extra, status=400)
        self.call("projects/missing/records?kind=heartbeat", status=404)

    def test_latest_heartbeat_rollup_and_hooks(self):
        f = self.f
        f.hooks("unapproved", at=f.now-60)
        f.beat(f.now-20)
        f.beat(f.now-10)
        f.usage("ui")
        f.patrol()
        path = "projects/project-a/"
        for kind in operations.KINDS:
            body = self.call(path + "records?kind=" + kind)
            if kind == "heartbeat":
                self.assertEqual([r["observed_at"] for r in body["records"]], [f.now-10])
            if kind == "usage_rollup":
                self.assertEqual(body["records"][0]["module"], "ui")
        check = next(c for c in self.call(path + "diagnosis/internal")["checks"] if c["code"] == "hook-trust")
        self.assertIn("已授权 4/5 项", check["summary"])
        self.assertIn("1 个工作区有 1 项待授权", check["summary"])
        self.assertIn("任务收尾", check["details"][0]["detail"])
        self.assertTrue(self.call(path + "diagnostics.md"))
        self.call("alert-action", {"id": "hook-trust:project-a", "action": "assign", "assignee": "taoye"},
                  headers=self.writer)
        timeline = self.call("alerts/hook-trust:project-a/timeline")
        self.assertEqual(timeline["status"], "assigned")
        self.assertIn("api#", str(timeline))
        f.hooks("ready")
        f.patrol()
        check = next(c for c in self.call(path + "diagnosis/internal")["checks"] if c["code"] == "hook-trust")
        self.assertIn("已授权 5/5 项", check["summary"])
        self.assertEqual(check["status"], "clear")

    def test_studio_events_and_aggregates_stay_separate(self):
        f = self.f
        with f.db.connect() as db:
            db.execute("INSERT INTO studio_events VALUES(?,?,?,?,?,?,?,?,?,?)",
                       (f.project, f.ws, uuid.uuid4().hex, f.now, "0.7.31", "workflow",
                        "next-step", "deliver", "milestone", uuid.uuid4().hex))
            db.execute("INSERT INTO studio_history VALUES(?,?,?,?,?,?,?,?)",
                       (f.project, f.ws, "0.7.31", "workflow", "next-step", "deliver", "milestone", 8))
        path = "projects/project-a/"
        records = self.call(path + "records?kind=studio_usage&framework=0.7.31")["records"]
        self.assertEqual([row["observed_at"] for row in records], [f.now])
        history = self.call(path + "studio-history?page=1")["records"]
        self.assertEqual([row["reports"] for row in history], [8])
        self.assertNotIn("observed_at", history[0])
        f.db.set_project_screening(f.project, True, False)
        self.call(path + "studio-history", status=404)
        self.call(path + "records?kind=studio_usage", status=404)

    def test_maintenance_issue_needs_real_workspace_evidence_and_retry_id(self):
        f = self.f
        f.snap()
        path = "projects/project-a/issues"
        issue = f.service.sample_issue()
        data = issue["data"]
        data.pop("source")
        body = dict(id=issue["id"], observed_at=f.now, workspace=f.ws, data=data)
        self.call(path, body, status=403)
        self.call(path, body | {"workspace": uuid.uuid4().hex}, headers=self.writer, status=404)
        self.call(path, body | {"data": data | {"source": "editor"}}, headers=self.writer, status=400)
        self.call(path, body | {"data": data | {"evidence": []}}, headers=self.writer, status=400)
        created = self.call(path, body, headers=self.writer, status=201)
        self.assertEqual(self.call(path, body, headers=self.writer), created)
        self.call(path, body | {"data": data | {"actual": "内容冲突"}}, headers=self.writer, status=409)
        detail = self.call("issues/" + str(created["issue_id"]))
        projects = self.call(f"issues/{created['issue_id']}/projects")["projects"]
        self.assertEqual(detail["projects"], projects)
        self.assertEqual(projects[0]["id"], "project-a")
        self.assertEqual(projects[0]["workspaces"][0]["workspace"], f.ws)
        self.assertIn("api#", str(detail["history"]))
        self.assertEqual(len(detail["history"]), 1)
        rows = self.call("projects/project-a/records?kind=issue")["records"]
        self.assertEqual([row["data"]["source"] for row in rows], ["maintainer"])

    def test_project_and_issue_lifecycle_preserves_reports(self):
        writer = self.writer
        with patch("serve.service_log") as log:
            added = self.call("projects", {"id": "new", "team": "", "name": "新项目"}, headers=writer, status=201)
            self.assertNotIn(added["token"], str(log.call_args_list))
            self.assertIn("api#", str(log.call_args_list))
        self.assertNotIn("token", str(self.call("projects")))
        self.call("projects/new/team", {"previous_team": "", "team": "A"}, headers=writer)
        self.call("projects/new/team", {"previous_team": "", "team": "B"}, headers=writer, status=409)
        event = self.f.service.sample_issue()
        code, body, _ = self.f.service.ingest(event, "new", added["token"])
        self.assertEqual(code, 201, body)
        issue = self.call("issues?project=new&page=1")["issues"][0]
        path = "issues/" + str(issue["id"])
        self.call(path, {"status": "open", "revision": 1, "assignee": "taoye", "note": "待核对"}, headers=writer)
        self.call(path + "?revision=1", method="DELETE", headers=writer, status=409)
        batch = {"action": "delete", "issues": [{"id": issue["id"], "revision": 2}]}
        self.call("issues/batch", batch, headers=writer, status=403)
        self.call("issues/batch", batch | {"action": "update", "changes": {"status": "closed"},
                                          "compilation": {"project_id": "new", "through": 1}},
                  headers=writer, status=403)
        self.call(path + "?revision=2", method="DELETE", headers=writer)
        self.assertEqual(self.call(path)["issue"]["status"], "closed")
        self.call("issues/batch", {"action": "update", "changes": {"status": "open"},
                  "issues": [{"id": issue["id"], "revision": 3}]}, headers=writer)
        self.call("projects/new", method="DELETE", headers=writer)
        self.call("projects?screened=1", status=403)
        self.assertEqual(self.call("projects?screened=1", headers=writer)["projects"], [{"id": "new", "name": "新项目"}])
        self.call("projects/new/records?kind=issue", status=404)
        self.call(path, status=404)
        self.call("projects/new/screening", {"previous_screened": True, "screened": False}, headers=writer)
        self.assertEqual(self.call("projects/new/records?kind=issue")["records"][0]["id"], event["id"])
        self.assertEqual(self.call(path)["issue"]["status"], "open")
