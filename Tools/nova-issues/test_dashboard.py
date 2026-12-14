"""工作台和诊断出口的真实 HTTP 契约，沿用 3b 的巡检测试库。"""

from contextlib import closing
import json
import unittest
from unittest.mock import patch
import uuid

from patrol_rules import DAY
import test_patrol_rules as fixtures


class DashboardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.PatrolTest.setUpClass()

    def setUp(self):
        f = self.f = fixtures.PatrolTest()
        self.addCleanup(f.doCleanups)
        f.setUp()
        self.db, self.monitor = f.db, f.monitor
        self.session = f.session
        self.read = "/api/read/projects/project-a/diagnosis"
        self.path = "/api/maintainer/projects/project-a/diagnosis/"
        self.headers = f.reader

    def call(self, path, payload=None, headers=None, expected=200, method=None):
        code, result, _ = self.f.service.http(path, payload, self.session if headers is None else headers, method=method)
        self.assertEqual(code, expected, result)
        return result

    def token(self):
        data = self.call("/api/maintainer/api-tokens", {"name": "仅项目甲", "project_id": "project-a"}, expected=201)
        return {"Authorization": "Bearer " + data["token"]}

    def test_report_days_and_visible_alert_actions(self):
        path = "/api/maintainer/period-report"
        self.call(path, headers=self.headers, expected=401)
        for query in ("days=8", "days=7&days=14", "days="):
            self.call(path + "?" + query, expected=400)
        empty = self.call(path)
        self.assertEqual(len(empty["daily"]), 7)
        self.assertEqual(empty["overview"]["summary"]["pending"], 1)
        self.assertEqual(empty["history"], [])
        now = self.f.now
        start = now // DAY * DAY - 13 * DAY
        self.f.beat(start - 3 * DAY)
        self.f.patrol(start - 1)
        with patch("monitor.time.time", return_value=start):
            self.monitor.act("stream-broken:project-a", "resolve", "甲")
        self.f.beat(start)
        self.f.patrol(start)
        self.f.patrol(now - 2 * DAY)
        with patch("monitor.time.time", return_value=now - DAY):
            self.monitor.act("stream-broken:project-a", "ignore", "乙")
            self.monitor.act("stream-broken:project-a", "note", "乙", note="不重复计数")
        self.f.beat()
        self.f.patrol(now)
        with patch("monitor.time.time", return_value=now):
            week, fortnight, month = [self.call(path + f"?days={n}") for n in (7, 14, 30)]
        self.assertEqual(fortnight["daily"][-7:], week["daily"])
        self.assertEqual(fortnight["daily"][0]["resolved"], 1)
        self.assertEqual(week["daily"][-1]["resolved"], 1)
        self.assertEqual(sum(r["found"] for r in month["daily"]), 2)
        self.assertEqual(sum(r["found"] for r in fortnight["daily"]), 1)
        self.assertEqual(sum(r["ignored"] for r in week["daily"]), 1)
        self.assertEqual([row["action"] for row in fortnight["history"]], ["resolved", "ignore", "resolve"])
        self.db.set_project_screening("project-a", True, False)
        screened = self.call(path + "?days=30")
        self.assertFalse(screened["history"] or screened["overview"]["cards"])
        self.assertFalse(any(row["found"] or row["resolved"] or row["ignored"] for row in screened["daily"]))

    def test_period_totals_are_not_limited_to_the_history_preview(self):
        self.f.patrol()
        with closing(self.monitor.connect()) as db, db:
            for _ in range(53):
                self.monitor._event(db, "no-heartbeat:project-a", "ignore", "甲", "", self.f.now)
        report = self.call("/api/maintainer/period-report")
        self.assertEqual(sum(d["ignored"] for d in report["daily"]), 53)
        self.assertEqual(len(report["history"]), 50)

    def test_empty_and_registered_after_patrol(self):
        initial = self.call("/api/maintainer/workbench")["overview"]
        self.assertEqual(initial["summary"]["pending"], 1)
        self.assertEqual(initial["cards"][0]["health"], "unknown")
        self.assertEqual(self.call("/api/maintainer/alert-center")["alerts"], [])
        report = self.call(self.read, headers=self.token())
        self.assertIsNone(report["generated_at"])
        self.assertFalse(report["risks"])
        self.assertEqual(report["conclusion"], "等待巡检")
        self.f.patrol()
        self.db.register("project-b", "未巡检", "")
        self.assertEqual(self.call("/api/maintainer/projects/project-b/diagnosis/internal")["health"], "unknown")
        for p in ("project-a", "project-b"):
            self.db.set_project_screening(p, True, False)
        self.assertFalse(self.call("/api/maintainer/workbench")["overview"]["cards"])
        self.assertFalse(self.call("/api/maintainer/alert-center")["alerts"])

    def test_all_rules_are_reproducible_and_no_live_usage_scan(self):
        f = self.f
        self.monitor.latest_framework = lambda: "0.7.29"
        self.monitor.framework_releases = lambda: ["0.7.24", "0.7.25", "0.7.27", "0.7.29"]
        self.monitor.settings["major_fix_versions"] = ["0.7.27"]
        # 心跳已过期时以较新的现场版本为准，两个工作区要给出一致的加载版本。
        f.external()
        other = uuid.uuid4().hex
        f.hooks("unapproved", workspace=other, editor_framework="0.7.24")
        f.usage("table", f.now - 35 * DAY, other)
        f.usage("sound", workspace=other)
        f.beat(f.now - 2 * DAY, "0.7.24", [{"code": "transport", "target": "usage"}])
        alerts = f.patrol()
        self.assertEqual(set(alerts), {"stream-broken", "send-failures", "version-lag", "major-fix",
                                       "cold-modules", "cross-group", "hook-trust"})
        with patch.object(self.monitor, "patrol", side_effect=AssertionError("禁止请求触发巡检")), \
                patch.object(self.db, "project_detail", side_effect=AssertionError("禁止全量诊断")):
            report = self.call(self.path + "internal")
            self.assertEqual(set(report["risks"]), set(alerts))
            self.assertEqual(report["health"], "high")
            self.assertEqual(len(report["actions"]), len(alerts))
            checks = {item["code"]: item for item in report["checks"]}
            self.assertEqual(checks["version-lag"]["evidence"]["release_count"], 3)
            self.assertIn("Reloading Domain", checks["version-lag"]["summary"])
            self.assertEqual(checks["hook-trust"]["evidence"]["gaps"][0]["unapproved"], ["stop"])
            self.assertIn("Table", checks["cold-modules"]["summary"])
            self.assertEqual(checks["cross-group"]["evidence"]["ratio"], 0.5)
            self.monitor.act(alerts["stream-broken"]["id"], "assign", "taoye", assignee="负责人")
            self.assertEqual(report, self.call(self.path + "internal.json"))
            markdown = self.call(self.path + "internal.md").decode()
            self.assertIn("完整诊断", markdown)
            self.assertIn("每格一项", markdown)
            self.assertIn("优先核对 **", markdown)
            self.assertIn("项目标识 project-a", markdown)
            self.assertIn("告警级别 高危", markdown)
            self.assertEqual(json.loads(markdown.split("仅供维护使用，包含项目归属和排查证据。")[-1]),
                             report["settings"])
            for check in checks.values():
                self.assertIn(check["title"], markdown)
            card, = self.call("/api/maintainer/workbench")["overview"]["cards"]
            self.assertEqual((card["alerts"]["high"], card["alerts"]["medium"], card["alerts"]["low"]), (2, 3, 2))
            self.assertEqual(card["health"], report["health"])

    def test_known_defect_no_heartbeat_is_not_offline(self):
        self.f.snap(editor_framework="0.7.29")
        self.f.patrol()
        internal = self.call(self.path + "internal")
        self.assertIn("401", json.dumps(internal, ensure_ascii=False))
        external = self.call(self.read, headers=self.headers)
        self.assertIn("no-heartbeat", external["risks"])
        md = self.call(self.read + ".md", headers=self.headers).decode()
        self.assertIn("版本可能影响心跳采集", md)
        self.assertNotIn("离线", md)
        self.assertNotIn("401", md)
        self.assertNotIn("待发布", md)

    def test_external_allowlist_removes_internal_only_risk_and_free_text(self):
        self.db.register("project-b", "秘密乙", "内部团队")
        self.f.external()
        self.f.beat(framework="0.7.29+private")
        alerts = self.f.patrol()
        self.monitor.act(alerts["cross-group"]["id"], "assign", "taoye", assignee="秘密人员", note="内部备注")
        self.assertEqual(self.call(self.path + "internal")["health"], "low")
        token = self.token()
        public = self.call(self.read + "?audience=internal", headers=token)
        self.assertEqual(public, self.call(self.path + "external"))
        self.assertEqual(public, self.call(self.read + ".json", headers=self.headers))
        self.assertEqual(public["audience"], "external")
        self.assertFalse(public["risks"])
        self.assertEqual(public["conclusion"], "本轮未发现异常")
        self.assertIsNone(public["framework"])
        self.assertEqual(set(public), {"audience", "project", "generated_at", "framework", "conclusion",
                                       "checks", "risks", "actions"})
        md = self.call(self.read + ".md", headers=token).decode()
        for bad in ("秘密", "内部", "跨组", "O组", "QA", "tester", "taoye", "private", self.f.ws,
                    "threshold", "settings", "severity", "workspace", "project-b", "cross-group", "cross_group"):
            self.assertNotIn(bad, json.dumps(public, ensure_ascii=False) + md)

    def test_project_bearer_cannot_use_global_or_maintenance_apis(self):
        self.db.register("project-b", "乙", "")
        self.f.patrol()
        self.call(self.read, headers={}, expected=401)
        self.call(self.read, headers=self.session, expected=401)
        token = self.token()
        for path in ("projects", "projects/project-a", "projects/project-b/diagnosis.md",
                     "projects/project-a/diagnosis/internal", "alerts", "teams", "overview", "members",
                     "alerts/no-heartbeat:project-a/timeline", "unclaimed", "cross-group", "cold-modules", "issues"):
            self.call("/api/read/" + path, headers=token, expected=403)
        for path in (self.path + "internal", self.path + "external", "/api/maintainer/alert-center",
                     "/api/maintainer/workbench", "/api/maintainer/projects/project-a/activity"):
            self.call(path, headers=token, expected=401)
        self.call(self.read.replace("project-a", "project-b"), headers=self.headers)
        self.call(self.read, headers=token)
        self.db.set_project_screening("project-a", True, False)
        self.call(self.read, headers=token, expected=404)
        self.call(self.path + "external.md", expected=404)
        self.call("/api/maintainer/api-tokens", {"name": "错误", "project_id": "project-a"}, expected=404)
        self.db.set_project_screening("project-a", False, True)
        self.call("/api/maintainer/projects/project-a", method="DELETE")
        self.db.register("project-a", "重新登记", "")
        self.call(self.read, headers=token, expected=401)

    def test_legacy_global_token_migrates_and_scoped_token_can_be_revoked(self):
        with closing(self.monitor.connect()) as db, db:
            db.execute("ALTER TABLE api_tokens DROP COLUMN project_id")
        self.f.server.monitor = fixtures.Monitor(self.db, self.monitor.path)
        self.call("/api/read/teams", headers=self.headers)
        token = self.token()
        # 旧服务不认识 project_id，回退到旧查询也不能把单项目凭据识别成全局凭据。
        digest = self.monitor._token_hash(token["Authorization"].split()[1])
        with closing(self.monitor.connect()) as db:
            self.assertIsNone(db.execute("SELECT id FROM api_tokens WHERE token_hash=?", (digest,)).fetchone())
        tokens = self.call("/api/maintainer/api-tokens")["tokens"]
        self.assertEqual([t["project_id"] for t in tokens], [None, "project-a"])
        self.call(self.read, headers=token)
        self.call("/api/maintainer/api-tokens/" + str(tokens[-1]["id"]), method="DELETE")
        self.call(self.read, headers=token, expected=401)

    def test_verified_latest_and_refresh_timestamp(self):
        self.monitor.latest_framework = lambda: "0.7.29"
        self.monitor.framework_releases = lambda: ["0.7.29"]
        self.f.beat()
        self.f.patrol()
        board = self.call("/api/maintainer/workbench")["overview"]
        self.assertEqual(board["generated_at"], self.call("/api/maintainer/changes")["patrol_at"])
        card, = board["cards"]
        self.assertEqual((card["health"], card["release_count"]), ("healthy", 0))
        checks = {item["code"]: item for item in self.call(self.read, headers=self.token())["checks"]}
        self.assertEqual(checks["version-lag"]["evidence"]["release_count"], 0)

    def test_overview_distribution_and_screened_project(self):
        self.f.beat(failures=[{"target": "usage", "code": "transport"}])
        self.db.register("project-b", "乙", "")
        self.f.patrol()
        board = self.call("/api/maintainer/workbench")["overview"]
        self.assertEqual(board["summary"]["failures"], {"transport": 1})
        self.assertEqual(board["summary"]["versions"], {"0.7.29": 1, "unknown": 1})
        self.assertEqual([row["health"] for row in board["cards"]], ["medium", "low"])
        self.db.set_project_screening("project-a", True, False)
        remaining = self.call("/api/maintainer/workbench")["overview"]["summary"]
        self.assertEqual((remaining["projects"], remaining["no_heartbeat"], remaining["failures"]), (1, 1, {}))

    def test_activity_preserves_cross_and_pending_breakdown(self):
        self.f.external()
        self.f.usage("table")
        self.f.usage("table", workspace=uuid.uuid4().hex)
        self.f.report("implementation", {"stage": "editor-module", "unity": "6000.4.2f1",
                                         "outcome": "success", "step": "table", "calls": 5})
        self.f.patrol()
        path = "/api/maintainer/projects/project-a"
        result = self.call(path + "/activity")
        rows = {w["classification"]: w for w in result["workspaces"]}
        self.assertEqual(rows["cross-group"]["play_calls"], 5)
        self.assertEqual(rows["unclaimed"]["development_calls"], 1)
        module, = self.call(path)["project_module_evidence"]
        self.assertEqual((module["development_calls"], module["play_calls"]), (1, 0))
        self.assertIn("cross-group", {item["rule"] for item in result["alerts"]})

    def test_alert_center_notes_do_not_reopen_or_change_assignment(self):
        self.f.patrol()
        path = "/api/maintainer/alert-center"
        def current():
            row, = self.call(path)["alerts"]
            return row
        def act(action, **kwargs):
            self.call("/api/maintainer/alert-action", {"id": "no-heartbeat:project-a", "action": action, **kwargs})
        self.assertEqual(current()["group"], "pending")
        act("assign", assignee="甲")
        act("note", note="核实中")
        row = current()
        self.assertEqual((row["group"], row["assignee"], row["note"]), ("processing", "甲", "核实中"))
        act("notify")
        self.assertEqual(current()["note"], "核实中")
        act("ignore", days=2)
        self.assertEqual(current()["group"], "ignored")
        act("note", note="待确认")
        self.assertEqual(current()["group"], "ignored")
        self.f.beat()
        self.f.patrol()
        act("note", note="验证完成")
        self.f.patrol()
        self.assertEqual((current()["group"], current()["severity"]), ("closed", "low"))
        timeline = self.monitor.timeline("no-heartbeat:project-a")["events"]
        self.assertEqual([e["detail"] for e in timeline if e["action"] == "note"], ["核实中", "待确认", "验证完成"])
        self.assertEqual(sum(e["action"] == "verified" for e in timeline), 1)
