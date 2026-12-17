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

    def roster(self):
        status, data, _ = self.http.http("/api/maintainer/identity", headers=self.session)
        self.assertEqual(status, 200, data)
        return data

    def remove(self, kind, row, expected=200, *, headers=None):
        fields = {"workspace": ("project_id", "workspace"), "cross-group": ("project_id", "member_id")}
        payload = {k: row[k] for k in fields.get(kind, ("id",))}
        payload["revision"] = row["delete_revision"]
        status, result, _ = self.http.http("/api/maintainer/identity/" + kind, payload,
                                            self.session if headers is None else headers, method="DELETE")
        self.assertEqual(status, expected, result)
        return result

    def test_create_team_without_members_or_projects(self):
        """建组无需先改归属，空白、重复和未授权请求都不新增。"""
        path = "/api/maintainer/identity/team"
        for headers, expected in [(self.reader, 401), (self.session | {"X-Nova-CSRF": ""}, 403)]:
            self.assertEqual(self.http.http(path, {"name": "新组"}, headers)[0], expected)
        self.post("identity/team", {"name": "   "}, 400)
        self.post("identity/team", {"name": "x" * 101}, 400)
        team = self.post("identity/team", {"name": "  新组  "}, 201)
        self.post("identity/team", {"name": "新组"}, 409)
        row, = [t for t in self.roster()["teams"] if t["name"] == "新组"]
        self.assertEqual((row["id"], row["members"], row["projects"]), (team["id"], [], []))
        self.snapshot(self.a, self.one, "Alice")
        self.assign("Alice", "新组")
        self.assertEqual(self.roster()["members"][0]["team_id"], team["id"])

    def test_member_alias_preserves_identity_inference_and_old_clients(self):
        """别名只影响展示。旧请求、同名别名、并发修改与清空均按原成员区分。"""
        self.snapshot(self.a, self.one, "Alice")
        self.usage(self.a, self.one)
        before, = self.roster()["members"]
        change = dict(id=before["id"], previous_reporter="Alice", previous_role="", role="", previous_team="QA",
                      team="QA", previous_alias="", alias="  小明  ")
        self.post("identity/member", change | {"previous_reporter": "Bob"}, 409)
        self.post("identity/member", change | {"alias": "x" * 101}, 400)
        self.post("identity/member", {k:v for k,v in change.items() if k != "previous_alias"}, 400)
        self.post("identity/member", change)
        self.post("identity/member", change | {"alias": "另一人", "team": "L组"}, 409)
        self.remove("member", before, 409)
        member, = self.roster()["members"]
        self.assertEqual((member["alias"], member["reporter"], member["team"], member["source"]),
                         ("小明", "Alice", "QA", "inferred"))
        self.assertNotIn("alias", self.read("members")[0])
        self.monitor.patrol()
        row, = self.http.http("/api/maintainer/projects/project-a/activity", headers=self.session)[1]["workspaces"]
        self.assertEqual((row["alias"], row["reporter"], row["development_calls"]), ("小明", "Alice", 1))
        self.snapshot(self.b, self.two, "Alice")
        self.assertEqual(self.roster()["members"][0]["source"], "unclaimed")
        self.assign("Alice", "L组", "程序")
        self.assertEqual(self.roster()["members"][0]["alias"], "小明")
        self.snapshot(self.a, self.three, "Bob")
        bob = next(m for m in self.roster()["members"] if m["reporter"] == "Bob")
        self.post("identity/member", change | {"id": bob["id"], "previous_reporter": "Bob", "role": "美术"})
        self.assertEqual([m["alias"] for m in self.roster()["members"]], ["小明", "小明"])
        self.post("identity/member", change | {"previous_alias": "小明", "alias": "", "team": "L组",
                  "previous_team": "L组", "previous_role": "程序", "role": "程序"})
        self.assertEqual([(m["reporter"], m["alias"]) for m in self.roster()["members"]], [("Alice", ""), ("Bob", "小明")])

    def test_version20_alias_migration_restart_and_history_reset(self):
        """升级只补空别名；只写过别名的成员在清理历史后仍保留人工信息。"""
        self.snapshot(self.a, self.one, "Alice")
        with self.db.connect() as db:
            db.execute("DROP VIEW visible_members")
            db.execute("ALTER TABLE members DROP COLUMN alias")
            db.execute(identity.VISIBLE_MEMBERS.replace("(m.source='manual' OR m.alias!='')", "m.source='manual'"))
            db.execute("PRAGMA user_version=20")
        upgraded = database.Database(self.db.path)
        row, = self.roster()["members"]
        self.assertEqual((row["alias"], row["reporter"], row["team"]), ("", "Alice", "QA"))
        self.post("identity/member", dict(id=row["id"], team="QA", previous_team="QA", role="", previous_role="",
                                         previous_reporter="Alice", alias="小明", previous_alias=""))
        upgraded.reset_history()
        with database.Database(self.db.path).connect() as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 21)
            self.assertFalse(db.execute("PRAGMA foreign_key_check").fetchall())
            row, = identity.management(db)["members"]
            self.assertEqual((row["alias"], row["source"], row["team"]), ("小明", "unclaimed", ""))

    def test_team_delete_detaches_only_confirmed_links_and_preserves_roles_and_reports(self):
        self.snapshot(self.a, self.one, "Alice")
        self.assign("Alice", "QA", "程序")
        self.usage(self.a, self.one)
        team = next(t for t in self.roster()["teams"] if t["name"] == "QA")
        self.remove("team", team, 401, headers=self.reader)
        self.remove("team", team, 403, headers=self.session | {"X-Nova-CSRF": ""})
        self.db.update_team(self.b, "QA", "L组")
        self.remove("team", team, 409)
        self.db.set_project_screening(self.b, True, False)
        self.remove("team", team, 409)
        self.db.set_project_screening(self.b, False, True)
        self.db.update_team(self.b, "L组", "QA")
        self.remove("team", team)
        self.remove("team", team, 404)
        info = self.roster()
        self.assertEqual([t["name"] for t in info["teams"]], ["L组"])
        self.assertEqual({p["id"]: p["team"] for p in info["projects"]}, {self.a: "", self.b: "L组"})
        member, = info["unclaimed"]["members"]
        self.assertEqual((member["role"], member["source"]), ("程序", "manual"))
        self.assertEqual(self.counts(self.a), (1, 0))
        with database.Database(self.db.path).connect() as db:
            self.assertFalse(db.execute("PRAGMA foreign_key_check").fetchall())
            self.assertEqual(db.execute("SELECT COUNT(*) FROM teams").fetchone()[0], 1)

    def test_member_delete_recomputes_shared_workspace_and_preserves_other_bindings(self):
        self.snapshot(self.a, self.one, "Alice")
        self.snapshot(self.a, self.one, "Bob")
        self.snapshot(self.a, self.two, "Alice")
        self.snapshot(self.b, self.three, "Bob")
        def bind(project, workspace, name):
            self.post("identity/workspace", dict(project_id=project, workspace=workspace, reporter=name, previous_reporter=""))
        bind(self.a, self.two, "Bob")
        old = self.roster()["members"][0]
        bind(self.b, self.three, "Alice")
        self.remove("member", old, 409)
        member = self.roster()["members"][0]
        self.assertEqual(member["workspace_count"], 3)
        self.db.set_project_screening(self.b, True, False)
        self.remove("member", self.roster()["members"][0], 409)
        self.db.set_project_screening(self.b, False, True)
        self.remove("member", member)
        current = self.roster()
        self.assertEqual([m["reporter"] for m in current["members"]], ["Bob"])
        self.assertEqual({w["workspace"]: (w["reporter"], w["manual_reporter"]) for w in current["workspaces"]},
                         {self.one: ("Bob", None), self.two: ("Bob", "Bob"), self.three: ("Bob", None)})
        with self.db.connect() as db:
            self.assertFalse(db.execute("PRAGMA foreign_key_check").fetchall())
            self.assertEqual(db.execute("SELECT COUNT(*) FROM reports WHERE kind='snapshot'").fetchone()[0], 4)
        self.remove("member", member, 404)
        self.remove("member", current["members"][0])
        self.snapshot(self.a, self.two, "Carol")
        self.remove("member", member, 409)
        self.post("identity/member", dict(id=member["id"], previous_reporter="Alice", team="L组",
                                          role="", previous_team="QA", previous_role=""), 409)
        self.assertEqual(self.read("members")[0]["reporter"], "Carol")

    def test_workspace_removal_does_not_backdate_activity_on_restart(self):
        self.snapshot(self.a, self.one, "Alice")
        self.stamp += 30
        self.snapshot(self.a, self.two, "Bob")
        self.remove("workspace", self.roster()["workspaces"][0])
        reopened = database.Database(self.db.path)
        self.assertEqual(reopened.project_detail(self.a)["project"]["last_seen"], self.stamp)
        self.assertEqual([r["workspace"] for r in self.roster()["workspaces"]], [self.one])

    def test_workspace_delete_is_scoped_and_new_reports_can_register_again(self):
        first = self.snapshot(self.a, self.one, "Alice")
        self.usage(self.a, self.one)
        self.snapshot(self.b, self.one, "Alice")
        def workspace():
            return next(w for w in self.roster()["workspaces"] if w["project_id"] == self.a)
        old = workspace()
        self.snapshot(self.a, self.one, "Alice")
        self.remove("workspace", old, 409)
        self.remove("workspace", workspace())
        self.assertEqual(self.http.ingest(first)[0], 200)
        self.assertEqual([w["project_id"] for w in self.roster()["workspaces"]], [self.b])
        self.assertEqual(self.read("members")[0]["team"], "L组")
        self.assertEqual(self.counts(self.a), (1, 0))
        self.snapshot(self.a, self.one, "Alice")
        self.assertEqual(workspace()["events"], 1)
        project = "auto-" + uuid.uuid4().hex
        self.db.authorize_heartbeat(project, self.two, "fixture", "自动登记", lambda: True)
        self.remove("workspace", next(w for w in self.roster()["workspaces"] if w["workspace"] == self.two))
        self.db.reset_history()
        self.assertFalse(self.roster()["workspaces"])
        with self.assertRaises(PermissionError):
            self.db.authorize_heartbeat(project, self.two, "wrong", "自动登记", lambda: True)
        self.db.authorize_heartbeat(project, self.two, "fixture", "自动登记", lambda: False)
        self.monitor.record_heartbeat(project, {"workspace": self.two, "observed_at": self.stamp, "data": {
            "reporter": "Alice", "framework": "0.7.30", "unity": "6000.4.2f1", "os": "linux"}})
        self.assertEqual(self.roster()["workspaces"][0]["reporter"], "Alice")

    def test_remove_cross_group_pauses_only_confirmed_project_member_until_reclaimed(self):
        self.snapshot(self.b, self.one, "访客")
        self.assign("访客", "外部")
        self.usage(self.b, self.one)
        self.snapshot(self.a, self.three, "访客")
        def target():
            return next(c for c in self.roster()["cross_group"] if c["project_id"] == self.b)
        old = target()
        self.usage(self.b, self.two)
        binding = dict(project_id=self.b, workspace=self.two, reporter="访客", previous_reporter="")
        self.post("identity/workspace", binding)
        self.remove("cross-group", old, 409)
        self.assertEqual(self.counts(self.b), (0, 0))
        self.assertEqual(self.remove("cross-group", target())["workspaces"], 2)
        self.snapshot(self.b, self.one, "访客")
        self.assertEqual([c["project_id"] for c in self.read("cross-group")], [self.a])
        self.assertEqual(self.counts(self.b), (2, 0))
        pending = self.roster()["unclaimed"]["workspaces"]
        self.assertEqual({w["workspace"] for w in pending if w["binding_paused"]}, {self.one, self.two})
        self.post("identity/workspace", binding, 409)
        self.post("identity/workspace", binding | {"previous_paused": True, "workspace": self.one, "reporter": ""})
        self.assertEqual(target()["workspaces"], [self.one])
        self.assertEqual(self.counts(self.b), (1, 0))
        self.db.reset_history()
        self.assertTrue(self.roster()["workspaces"][0]["binding_paused"])
        self.post("identity/workspace", binding | {"previous_paused": True})
        self.assertFalse(self.roster()["workspaces"][0]["binding_paused"])

    def test_project_delete_from_roster_checks_assignment_before_deleting(self):
        old = next(p for p in self.roster()["projects"] if p["id"] == self.a)
        path = "/api/maintainer/projects/" + self.a + "?revision="
        self.db.update_team(self.a, "L组", "QA")
        self.assertEqual(self.http.http(path + old["delete_revision"], headers=self.session, method="DELETE")[0], 409)
        project = next(p for p in self.roster()["projects"] if p["id"] == self.a)
        self.assertEqual(self.http.http(path + project["delete_revision"], headers=self.session, method="DELETE")[0], 200)
        self.assertEqual([p["id"] for p in self.roster()["projects"]], [self.b])

    def test_version19_migration_preserves_manual_binding_and_evidence(self):
        self.snapshot(self.a, self.one, "访客")
        self.assign("访客", "L组")
        self.post("identity/workspace", dict(project_id=self.a, workspace=self.one, reporter="访客", previous_reporter=""))
        with self.db.connect() as db:
            db.execute("DROP VIEW workspace_identity")
            db.execute(identity.VIEWS[0].replace("w.binding_paused=0 AND ", ""))
            db.execute("ALTER TABLE workspace_facts DROP COLUMN binding_paused")
            db.execute("PRAGMA user_version=19")
        for _ in range(2):
            with database.Database(self.db.path).connect() as db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 21)
                workspace, = identity.directory(db)["workspaces"]
                self.assertEqual((workspace["binding_paused"], workspace["manual_reporter"],
                                  workspace["evidence"][0]["samples"]), (0, "访客", 1))
                self.assertFalse(db.execute("PRAGMA foreign_key_check").fetchall())
        self.remove("cross-group", self.roster()["cross_group"][0])
        self.assertFalse(self.roster()["cross_group"])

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
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 21)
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
