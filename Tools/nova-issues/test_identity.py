"""身份模型、旧库迁移、真实维护登录/只读令牌和使用排行的一致性。"""

from contextlib import closing
import json
import sqlite3
import time
import unittest
from unittest.mock import patch
import uuid

import compact_usage
import database
import identity
from maintenance import archive_batch
from monitor import Monitor
import test_nova_issues as fixtures
from usage_analysis import read_project_usage


class IdentityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.IssuesTest.setUpClass()

    def setUp(self):
        self.http = fixtures.IssuesTest()
        self.addCleanup(self.http.doCleanups)
        self.http.setUp()
        self.db = self.http.database
        self.monitor = self.http.server.monitor
        self.monitor.latest_framework = None
        self.session = self.http.login()
        self.reader = {"Authorization": "Bearer " + self.monitor.create_token("读取名册", "taoye")}
        self.a, self.b = "project-a", "project-b"
        self.tokens = {self.a: self.http.project_token, self.b: self.db.register(self.b, "项目乙", "L组")}
        self.stamp = int(time.time()) - 100
        self.one, self.two, self.three = [uuid.uuid4().hex for _ in range(3)]

    def read(self, section):
        status, body, _ = self.http.http("/api/read/" + section, headers=self.reader)
        self.assertEqual(status, 200, body)
        return body[section.replace("-", "_")]

    def post(self, path, payload, expected=200):
        status, body, _ = self.http.http("/api/maintainer/" + path, payload, self.session)
        self.assertEqual(status, expected, body)
        return body

    def put(self, project, workspace, kind, **fields):
        event = {"id": uuid.uuid4().hex, "kind": kind, "workspace": workspace, "version": 1,
                 "observed_at": self.stamp, "data": {"framework": "0.7.29", **fields}}
        status, body, _ = self.http.ingest(event, project, self.tokens[project])
        self.assertEqual(status, 201, body)
        return event

    def snapshot(self, project, workspace, reporter):
        return self.put(project, workspace, "snapshot", git_user_name=reporter,
                        unity="6000.4.2f1", packages=[], tools={}, coverage={}, operating_system="macos")

    def usage(self, project, workspace):
        self.put(project, workspace, "usage", module="table", operation="nova-project-export-tables",
                 source="codex", entry="skill", outcome="success")

    def play(self, project, workspace, calls):
        self.put(project, workspace, "implementation", stage="editor-module", unity="6000.4.2f1",
                 outcome="success", step="table", calls=calls)

    def assign(self, name, team, role=""):
        member = next(m for m in self.read("members") if m["reporter"] == name)
        return self.post("identity/member", {"id": member["id"], "team": team, "role": role,
            "previous_team": member["team"], "previous_role": member["role"] or ""})

    def counts(self, project, through=None):
        rows = self.db.usage_analysis(14, project_id=project, through=through)
        return sum(r["development_calls"] for r in rows), sum(r["play_calls"] or 0 for r in rows)

    def test_fresh_and_version18_migration_preserves_tokens_and_is_idempotent(self):
        path = self.http.base / "old.sqlite3"
        with closing(sqlite3.connect(path)) as db, db:
            db.row_factory = sqlite3.Row
            db.executescript(database.SCHEMA + compact_usage.SCHEMA)
            db.execute(database.CURRENT_REPORTS)
            database.Database.migrate_activity(db)
            db.execute("ALTER TABLE activity_receipts ADD COLUMN project_fields TEXT")
            db.execute(database.MAINTAINER_ACTIVITY)
            db.execute("PRAGMA user_version=18")
            db.execute("INSERT INTO projects VALUES('old','旧项目','O组',?,1,NULL,0)", (database.digest("keep"),))
            db.execute("INSERT INTO automatic_workspaces VALUES('ws','old','protected')")
            db.execute("""INSERT INTO reports VALUES('old','a','ws','snapshot','d',?,10,11,NULL)""",
                       (json.dumps({"gitlab_username": "alex"}),))
            db.execute("INSERT INTO archived_action_drivers VALUES('old','ws','op','table','export','editor')")
            db.execute("INSERT INTO archived_module_history VALUES('old','asset',10,10,10)")
        for _ in range(2):
            old = database.Database(path)
            self.assertTrue(old.authorize_project("old", "keep"))
            with old.connect() as db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 19)
                self.assertFalse(db.execute("PRAGMA foreign_key_check").fetchall())
                self.assertEqual(db.execute("SELECT COUNT(*) FROM teams").fetchone()[0], 1)
                self.assertEqual(db.execute("SELECT COUNT(*) FROM project_module_history").fetchone()[0], 1)
                self.assertEqual(tuple(db.execute("SELECT team,team_id FROM projects").fetchone()), ("O组", 1))
                self.assertEqual(tuple(db.execute("SELECT reporter,source,team_id FROM members").fetchone()),
                                 ("gitlab:alex", "inferred", 1))
                self.assertEqual(db.execute("SELECT SUM(samples) FROM workspace_members").fetchone()[0], 1)
        with old.connect() as db:
            identity.assign_member(db, 1, "L组", "", "O组", "", "taoye", database.Conflict)
            access, = identity.cross_group(db)
            self.assertEqual((access["count"], access["development_calls"], access["last_used"]), (1, 1, None))
            self.assertEqual(db.execute("SELECT COUNT(*) FROM project_actions").fetchone()[0], 0)
        self.assertEqual(self.read("members"), [])
        self.assertEqual({t["name"] for t in self.read("teams")}, {"QA", "L组"})

    def test_inference_tie_manual_clear_and_reopen(self):
        event = self.snapshot(self.a, self.one, "Alice")
        self.assertEqual(self.http.ingest(event)[0], 200)
        self.snapshot(self.b, self.two, "Alice")
        member, = self.read("members")
        self.assertEqual((member["source"], member["team_id"]), ("unclaimed", None))
        self.assertFalse(self.read("cross-group"))
        self.snapshot(self.a, self.one, "Alice")
        member, = self.read("members")
        self.assertEqual((member["team"], member["source"]), ("QA", "inferred"))
        self.assertAlmostEqual(member["confidence"], 2/3)
        self.assign("Alice", "Apex组", "程序")
        self.snapshot(self.a, self.one, "Alice")
        self.assertEqual(len(self.read("cross-group")), 2)
        self.assign("Alice", "", "美术")
        self.snapshot(self.a, self.one, "Alice")
        with database.Database(self.db.path).connect() as db:
            member, = identity.directory(db)["members"]
            self.assertEqual((member["team"], member["source"], member["role"]), ("", "manual", "美术"))
        self.assertEqual(len(self.read("unclaimed")["workspaces"]), 2)

    def test_rankings_exclude_only_known_cross_group_and_reclassify_history(self):
        self.snapshot(self.b, self.one, "外组")
        self.assign("外组", "QA", "策划")
        self.snapshot(self.b, self.two, "同组")
        for ws, dev, play in [(self.one, 4, 11), (self.two, 2, 5), (self.three, 1, 3)]:
            for _ in range(dev):
                self.usage(self.b, ws)
            self.play(self.b, ws, play)
        self.assertEqual(self.counts(self.b), (3, 8))
        self.assertEqual(self.counts(self.b, 999999), (3, 8))
        self.assertEqual(self.counts(self.a), (0, 0))
        detail = self.db.project_detail(self.b)
        self.assertEqual({m["workspace"] for m in detail["module_evidence"]}, {self.two, self.three})
        row, = detail["project_module_evidence"]
        self.assertEqual((row["development_calls"], row["play_calls"]), (3, 8))
        for items in [self.db.list_usage(14, project_id=self.b)[0],
                      self.db.list_usage_timeline(14, project_id=self.b, play_view="grouped")[0]]:
            self.assertEqual(sorted(r.get("call_count", r.get("play_calls") or r.get("count")) for r in items), [3, 8])
        self.assertEqual(self.db.overview(14, include_lists=False)["codex_modules"][0]["skill_calls"], 3)
        with self.db.connect() as db:
            export = read_project_usage(db, self.b, int(time.time()))
            self.assertEqual((export["development_calls"], export["play_calls"]), (3, 8))
        cross, = self.read("cross-group")
        self.assertEqual((cross["reporter"], cross["project_id"], cross["count"], cross["development_calls"],
                          cross["play_calls"], cross["last_used"]), ("外组", self.b, 5, 4, 11, self.stamp))
        self.assertEqual(self.read("unclaimed")["workspaces"][0]["workspace"], self.three)
        self.assign("外组", "L组")
        self.assertEqual(self.counts(self.b, 999999), (7, 19))
        self.usage(self.b, self.one)
        self.assertEqual(self.counts(self.b), (8, 19))
        self.assertFalse(self.read("cross-group"))

    def test_project_claim_ambiguous_workspace_and_manual_binding(self):
        self.db.update_team(self.b, "", "L组")
        self.snapshot(self.b, self.one, "甲")
        self.assign("甲", "QA")
        self.usage(self.b, self.one)
        pending = self.read("unclaimed")
        self.assertEqual(pending["projects"][0]["id"], self.b)
        self.assertEqual(self.counts(self.b), (1, 0))
        self.post("projects/project-b/team", {"team": "L组", "previous_team": ""})
        self.assertEqual(self.counts(self.b), (0, 0))
        self.snapshot(self.b, self.one, "乙")
        self.assertEqual(self.counts(self.b), (1, 0))
        self.assertIn("多个署名", self.read("unclaimed")["workspaces"][0]["reasons"])
        binding = {"project_id": self.b, "workspace": self.one, "reporter": "甲", "previous_reporter": ""}
        self.post("identity/workspace", binding)
        self.assertEqual(self.counts(self.b), (0, 0))
        self.post("identity/workspace", binding | {"reporter": "乙"}, 409)
        self.post("identity/workspace", binding | {"reporter": "", "previous_reporter": "甲"})
        self.assertEqual(self.counts(self.b), (1, 0))

    def test_legacy_usage_and_archive_keep_workspace_scope(self):
        self.snapshot(self.b, self.one, "访客")
        self.assign("访客", "QA")
        with patch("compact_usage.record_usage", return_value=False):
            self.usage(self.b, self.one)
            self.play(self.b, self.one, 7)
            self.usage(self.b, self.two)
        self.assertEqual(self.counts(self.b), (1, 0))
        self.assertEqual(self.read("cross-group")[0]["play_calls"], 7)
        self.assertEqual(archive_batch(self.db, int(time.time()) + 32 * 86400), 3)
        self.assertEqual(self.read("cross-group")[0]["count"], 2)
        self.assertEqual(sum(r["history"] for r in self.db.usage_analysis(14, project_id=self.b)), 1)
        self.assign("访客", "L组")
        self.assertEqual(sum(r["history"] for r in self.db.usage_analysis(14, project_id=self.b)), 3)
        self.assertFalse(self.read("cross-group"))

    def test_action_pair_counts_once_and_screening_hides_all_access(self):
        self.snapshot(self.b, self.one, "访客")
        self.assign("访客", "QA")
        operation = uuid.uuid4().hex
        for side in ("codex", "editor"):
            self.put(self.b, self.one, "usage", module="table", operation="nova.project.table.export",
                     action_operation=operation, source=side, entry="action", outcome="success")
        row, = self.read("cross-group")
        self.assertEqual((row["count"], row["development_calls"]), (1, 1))
        self.assertEqual(self.db.list_usage(30)[0], [])
        self.db.set_project_screening(self.b, True, False)
        self.assertEqual(self.read("cross-group"), [])
        self.assertNotIn("访客", json.dumps(self.read("members"), ensure_ascii=False))
        self.db.set_project_screening(self.b, False, True)
        self.assertEqual(len(self.read("cross-group")), 1)

    def test_heartbeat_replay_does_not_duplicate_or_confuse_same_team(self):
        self.db.update_team(self.b, "QA", "L组")
        self.snapshot(self.a, self.one, "Tester")
        self.snapshot(self.a, self.one, "Tester")
        self.usage(self.b, self.two)
        event = {"workspace": self.two, "observed_at": self.stamp, "data": {
            "reporter": "Tester", "framework": "0.7.30", "unity": "6000.4.2f1", "os": "linux"}}
        with patch.object(self.monitor, "sync_identity"):
            self.monitor.record_heartbeat(self.b, event)
        for _ in range(2):
            restored = Monitor(self.db, self.monitor.path)
            restored.patrol()
            self.assertFalse(any(a["rule"] == "cross-group" for a in restored.alerts()["alerts"]))
        self.assertEqual(self.counts(self.b), (1, 0))
        self.db.update_team(self.b, "L组", "QA")
        self.assertEqual(self.counts(self.b), (0, 0))
        body = self.http.http("/api/read/members", headers=self.reader)[1]
        ws = next(w for w in body["workspaces"] if w["workspace"] == self.two)
        self.assertEqual((ws["os"], ws["last_heartbeat"], ws["evidence"][0]["samples"]), ("linux", self.stamp, 1))
        self.assertIsNone(ws["machine_name"])
        self.assertIsNone(ws["project_path"])
        with closing(self.monitor.connect()) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM heartbeats").fetchone()[0], 1)

    def test_reset_keeps_manual_roster_and_bindings_without_old_inference(self):
        self.snapshot(self.a, self.one, "人工")
        self.assign("人工", "L组", "程序")
        self.snapshot(self.a, self.two, "推导")
        self.usage(self.b, self.three)
        self.post("identity/workspace", {"project_id": self.b, "workspace": self.three,
                                         "reporter": "推导", "previous_reporter": ""})
        self.assertEqual(len(self.read("cross-group")), 2)
        self.db.reset_history()
        self.monitor.patrol()
        people = {row["reporter"]: row for row in self.read("members")}
        self.assertEqual((people["人工"]["role"], people["人工"]["team"]), ("程序", "L组"))
        self.assertIsNone(people["人工"]["last_seen"])
        self.assertEqual((people["推导"]["source"], people["推导"]["team_id"]), ("unclaimed", None))
        self.assertFalse(self.read("cross-group"))
        ws, = self.read("unclaimed")["workspaces"]
        self.assertEqual((ws["manual_reporter"], ws["events"]), ("推导", 0))

    def test_anonymous_usage_assignment_and_unknown_heartbeat(self):
        self.usage(self.b, self.one)
        self.monitor.record_heartbeat(self.b, {"workspace": self.one, "observed_at": self.stamp, "data": {
            "reporter": "unknown", "framework": "0.7.30", "unity": "6000.4.2f1", "os": "unknown"}})
        self.assertFalse(self.read("members"))
        self.assertEqual(self.counts(self.b), (1, 0))
        self.post("identity/workspace", {"project_id": self.b, "workspace": self.one,
                                         "reporter": "补录", "previous_reporter": ""})
        self.assertEqual(self.counts(self.b), (1, 0))
        self.assign("补录", "QA")
        self.assertFalse(self.read("unclaimed")["workspaces"])
        self.assertEqual(self.counts(self.b), (0, 0))
        self.usage(self.b, self.one)
        self.assertEqual(self.read("cross-group")[0]["count"], 2)
        self.assertEqual(self.counts(self.b), (0, 0))

    def test_first_registration_then_multiple_heartbeat_batches(self):
        project = "auto-" + uuid.uuid4().hex
        self.db.authorize_heartbeat(project, self.one, "fixture", "自动登记", lambda: True)
        pending, = self.read("unclaimed")["workspaces"]
        self.assertEqual((pending["state"], pending["events"]), ("registered", 0))
        self.db.update_team(project, "L组", "")
        with closing(self.monitor.connect()) as db, db:
            db.executemany("""INSERT INTO heartbeats(project,workspace,framework,unity,reporter,os,observed_at,received_at)
                VALUES(?,?,'0.7.30','6000.4.2f1','测试','linux',?,?)""",
                [(project, self.one, self.stamp - i, self.stamp) for i in range(501)])
        for _ in range(2):
            self.monitor.sync_identity()
        member, = self.read("members")
        self.assertEqual((member["team"], member["first_seen"], member["last_seen"]),
                         ("L组", self.stamp - 500, self.stamp))
        self.assertFalse(self.read("unclaimed")["workspaces"])
        self.assign("测试", "QA")
        access, = self.read("cross-group")
        self.assertEqual((access["events"], access["last_seen"], access["count"]), (501, self.stamp, 0))

    def test_read_permissions_maintainer_csrf_and_role_validation(self):
        self.snapshot(self.a, self.one, "Alice")
        for path in ("teams", "members", "cross-group", "unclaimed"):
            self.assertEqual(self.http.http("/api/read/" + path)[0], 401)
            self.read(path)
        route = "/api/maintainer/identity"
        self.assertEqual(self.http.http(route, headers=self.reader)[0], 401)
        status, body, _ = self.http.http(route, headers=self.session)
        self.assertEqual(status, 200)
        self.assertNotIn("token_hash", json.dumps(body))
        payload = {"id": body["members"][0]["id"], "team": "L组", "role": "程序",
                   "previous_team": "QA", "previous_role": ""}
        self.assertEqual(self.http.http(route+"/member", payload, self.session | {"X-Nova-CSRF": ""})[0], 403)
        self.post("identity/member", payload | {"role": "管理员"}, 400)
        self.post("identity/member", payload)
        self.post("identity/member", payload | {"team": "O组"}, 409)
        self.assertEqual(self.read("members")[0]["updated_by"], "taoye")
