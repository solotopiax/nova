"""工作台和诊断出口的真实 HTTP 契约，沿用 3b 的巡检测试库。"""

from contextlib import closing
import gzip
import http.client
import json
import threading
import unittest
from unittest.mock import Mock, patch
import uuid

from patrol_rules import DAY
import version_health
from test_heartbeat import work_time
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

    def test_dashboard_compression_keeps_plain_clients_and_json(self):
        """首屏资源和大查询允许压缩。显式禁用时同一份数据仍可直接读取。"""
        def read(path, accept):
            with closing(http.client.HTTPConnection("127.0.0.1", self.f.service.server.server_port, timeout=5)) as conn:
                conn.request("GET", path, headers={**self.session, "Accept-Encoding": accept})
                response = conn.getresponse()
                content = response.read()
                self.assertEqual(response.status, 200)
                self.assertEqual(int(response.getheader("Content-Length")), len(content))
                self.assertEqual(response.getheader("Vary"), "Accept-Encoding")
                return response.getheader("Content-Encoding"), content

        for path in ("/app.js", "/api/maintainer/studio"):
            with self.subTest(path=path), patch("studio.time.time", return_value=work_time()):
                encoding, plain = read(path, "br, gzip;q=0")
                self.assertIsNone(encoding)
                encoding, compressed = read(path, "br, GZIP;q=0.5")
                self.assertEqual(encoding, "gzip")
                self.assertLess(len(compressed), len(plain))
                self.assertEqual(gzip.decompress(compressed), plain)

    def test_prepared_usage_views_are_reused_until_data_changes(self):
        """真实页面请求准备两个默认视图，不确认未读；新汇总到达后立即按新版本读取。"""
        f = self.f
        f.usage("table")
        ready = threading.Event()
        original = f.server._warm_usage_views

        def prepare(*args):
            original(*args)
            ready.set()

        root = "/api/maintainer/"
        with patch("database.now", return_value=f.now), patch.object(f.server, "_warm_usage_views", side_effect=prepare) as warm:
            page = self.call(root + "page?view=workbench&usage_after=0")
            self.assertTrue(ready.wait(5))
            through = page["activity"]["latest"]
            route = root + f"usage-timeline?days=30&match=exact&play=grouped&through={through}"
            with patch.object(self.db, "usage_analysis_rows", side_effect=AssertionError("重复统计")):
                self.assertEqual(self.call(root + f"usage-analysis?days=14&through={through}")["total"], 1)
            self.assertEqual(len(self.db._usage_page_cache), 1)
            first = next(iter(self.db._usage_page_cache.values()))
            self.assertEqual(self.call(route)["usage-timeline"][0]["call_count"], 1)
            self.assertIs(first, next(reversed(self.db._usage_page_cache.values())))
            self.assertEqual(self.call(root + "page?view=usage&usage_after=0")["activity"], page["activity"])
            warm.assert_called_once()
            f.usage("table")
            latest = self.call(root + "page?view=analysis&usage_after=0")
            self.assertEqual(latest["usage_modules"], ["table"])
            end = latest["activity"]["latest"]
            self.assertEqual(self.call(root + f"usage-analysis?days=14&through={end}")["total"], 2)
            rows = self.call(root + f"usage-timeline?days=30&play=grouped&through={end}")
            self.assertEqual(rows["usage-timeline"][0]["call_count"], 2)

    def test_work_calendar_and_two_patrol_clocks(self):
        path = "/api/maintainer/work-calendar"
        self.call(path, headers={}, expected=401)
        self.call(path + "?year=x", expected=400)
        self.call(path + "?year=2026&year=2027", expected=400)
        f = self.f
        f.beat(work_time() - 1, "0.7.31")
        f.patrol(work_time())
        with patch("monitor.time.time", return_value=work_time() + 60):
            self.monitor.check_heartbeats()
            settings = self.call(path + "?year=2027")
            changes = self.call("/api/maintainer/changes")
        self.assertEqual(len(settings["days"]), 365)
        days = {d["day"]: d for d in settings["days"]}
        self.assertTrue(days["2027-02-02"]["spring_early"])
        self.assertFalse(days["2027-02-02"]["hours"])
        self.assertEqual(days["2027-02-14"]["hours"], "10:00-12:00,13:30-19:30")
        self.assertEqual(settings["patrol"], changes["patrol"])
        self.assertEqual(changes["patrol_at"], work_time() + 60)
        self.assertEqual(changes["full_patrol_at"], work_time())
        self.assertEqual(changes["calendar_warning"], "")
        for kind in ("full", "heartbeat"):
            self.assertGreaterEqual(changes["patrol"][kind + "_ms"], 0)
        code, health, headers = f.service.http("/health")
        self.assertEqual(code, 200)
        self.assertTrue(health["snapshot_reference"])
        self.assertLessEqual(int(headers["Content-Length"]), 4096)

    def test_light_checks_change_heartbeat_only_and_resolve_once(self):
        f = self.f
        now = work_time()
        f.hooks("unapproved", at=now - 2 * DAY, editor_framework="0.7.31")
        f.beat(now - DAY, "0.7.31")
        first = f.patrol(now - 60)
        self.assertEqual(set(first), {"hook-trust"})
        self.assertEqual(f.health["heartbeat_status"], "warning")
        self.monitor.act("hook-trust:project-a", "assign", "tester", assignee="tester")
        with patch("monitor.time.time", return_value=now), patch("patrol_versions.capture", side_effect=AssertionError), \
                patch("patrol_rules.cold_modules", side_effect=AssertionError), \
                patch.object(self.monitor, "latest_framework", side_effect=AssertionError):
            self.monitor.check_heartbeats()
            project = f.read("projects/project-a")
            self.assertEqual(project["health"]["heartbeat_status"], "inactive")
            self.assertEqual(len(self.monitor.timeline("hook-trust:project-a")["events"]), 2)
            self.assertEqual(len(self.monitor.timeline("stream-broken:project-a")["events"]), 1)
            # 调用已被压缩到用量汇总，仍是活跃证据，但不能代替心跳。
            f.usage("table", now - 1)
            self.monitor.check_heartbeats()
            project = f.read("projects/project-a")
            self.assertEqual(project["health"]["heartbeat_status"], "channel-failure")
            self.assertEqual(project["health"]["heartbeat_at"], now - DAY)
            self.assertEqual(len(self.monitor.timeline("stream-broken:project-a")["events"]), 1)
            report = self.call(self.path + "internal?framework=0.7.31")
            self.assertEqual(report["checks"][0]["status"], "risk")
            f.beat(now, "0.7.31")
            self.monitor.check_heartbeats()
            self.monitor.check_heartbeats()
            report = self.call(self.path + "internal?framework=0.7.31")
            self.assertEqual(report["checks"][0]["status"], "clear")
            self.assertEqual(report["checks"][0]["details"][0]["observed_at"], now)
            timeline = self.monitor.timeline("stream-broken:project-a")
            self.assertEqual([e["action"] for e in timeline["events"]], ["discovered", "verified", "resolved"])
            self.assertEqual(self.monitor.timeline("hook-trust:project-a")["status"], "assigned")

    def test_light_check_updates_version_source_without_overwriting_snapshot_evidence(self):
        f = self.f
        f.hooks("unapproved", at=f.now-180, git_user_name="采集人")
        f.beat(f.now-240)
        f.patrol(f.now-120)
        with patch.object(self.monitor, "request_patrol") as wake:
            f.beat(f.now-30)
            self.monitor.check_heartbeats()
            wake.assert_not_called()
            for suffix in ("", "?framework="):
                report = self.call(self.path + "internal" + suffix)
                self.assertEqual((report["framework_source"], report["framework_observed_at"]),
                                 ("heartbeat", f.now-30))
            checks = {item["code"]: item for item in report["checks"]}
            self.assertEqual(checks["version-lag"]["details"][0]["reporter"], "tester")
            hook = checks["hook-trust"]["details"][0]
            self.assertEqual((hook["observed_at"], hook["reporter"]), (f.now-180, "采集人"))
            f.beat(f.now-200, "0.7.27")
            wake.assert_not_called()
            f.beat(f.now-5, "0.7.31")
            wake.assert_called_once()
        f.patrol()
        self.assertEqual(self.call(self.path + "internal?framework=")["framework"], "0.7.31")

    def test_unchanged_environment_keeps_original_time_and_version_hook_evidence(self):
        f = self.f
        now = work_time()
        original = now - 40 * DAY
        f.hooks("unapproved", at=original, editor_framework="0.7.31")
        self.assertNotIn("hook-trust", f.patrol(now - 1))
        with f.db.connect() as db:
            snapshot = db.execute("SELECT id FROM reports WHERE kind='snapshot'").fetchone()[0]
        event = dict(kind="heartbeat", version=2, id=uuid.uuid4().hex, workspace=f.ws, observed_at=now,
                     data=dict(framework="0.7.31", unity="6000.4.2f1", reporter="tester", os="macos",
                               environment_snapshot_id=snapshot, environment_checked_at=now - 1))
        with patch("monitor.time.time", return_value=now):
            self.assertEqual(f.service.ingest(event)[0], 201)
        self.assertIn("hook-trust", f.patrol(now))
        check = next(c for c in self.call(self.path + "internal?framework=0.7.31")["checks"] if c["code"] == "hook-trust")
        self.assertEqual(check["status"], "risk")
        self.assertEqual(check["details"][0]["observed_at"], original)
        self.assertIn("复查于", check["details"][0]["detail"])
        with f.db.connect() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM reports WHERE kind='snapshot'").fetchone()[0], 1)

    def test_report_days_and_visible_alert_actions(self):
        path = "/api/maintainer/period-report"
        self.call(path, headers=self.headers, expected=401)
        for query in ("days=8", "days=7&days=14", "days="):
            self.call(path + "?" + query, expected=400)
        empty = self.call(path)
        self.assertEqual(len(empty["daily"]), 7)
        self.assertEqual(empty["overview"]["summary"]["pending"], 1)
        self.assertEqual(empty["history"], [])
        now = self.f.now = work_time()
        # 北京零点前一秒的发现属于前一天，零点的核销属于统计首日。
        start = (now + 8 * 3600) // DAY * DAY - 8 * 3600 - 13 * DAY
        self.f.beat(start - 7 * DAY)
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
        self.assertEqual(initial["cards"][0]["team"], "QA")
        self.assertEqual(self.call("/api/maintainer/alert-center")["alerts"], [])
        report = self.call(self.read, headers=self.token())
        self.assertIsNone(report["generated_at"])
        self.assertFalse(report["risks"])
        self.assertEqual(report["conclusion"], "等待巡检")
        self.f.patrol()
        self.db.update_team("project-a", "引擎组", "QA")
        self.db.register("project-b", "未巡检", "")
        cards = self.call("/api/maintainer/workbench")["overview"]["cards"]
        self.assertEqual({c["id"]: c["team"] for c in cards}, {"project-a": "引擎组", "project-b": ""})
        self.assertEqual(self.call("/api/maintainer/projects/project-b/diagnosis/internal")["health"], "unknown")
        for p in ("project-a", "project-b"):
            self.db.set_project_screening(p, True, False)
        self.assertFalse(self.call("/api/maintainer/workbench")["overview"]["cards"])
        self.assertFalse(self.call("/api/maintainer/alert-center")["alerts"])

    @patch("monitor.time.time", work_time)
    def test_all_rules_are_reproducible_and_no_live_usage_scan(self):
        f = self.f
        f.now = work_time()
        self.monitor.latest_framework = lambda: "0.7.29"
        self.monitor.framework_releases = lambda: ["0.7.24", "0.7.25", "0.7.27", "0.7.29"]
        self.monitor.settings["major_fix_versions"] = ["0.7.27"]
        # 心跳已过期时以较新的现场版本为准，两个工作区要给出一致的加载版本。
        f.external()
        other = uuid.uuid4().hex
        f.hooks("unapproved", workspace=other, editor_framework="0.7.24")
        f.usage("table", f.now - 35 * DAY, other)
        f.usage("sound", workspace=other)
        f.beat(f.now - 7 * DAY, "0.7.24", [{"code": "transport", "target": "usage"}])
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

    def test_shared_framework_evidence_in_workbench_projects_and_poll(self):
        """新心跳与另一工作区旧快照并存，旧版历史、过期快照和使用记录不制造混用。"""
        f = self.f
        other = uuid.uuid4().hex
        page = "/api/maintainer/page?view=projects"
        poll = "/api/maintainer/changes?project_patrol_at="
        board = "/api/maintainer/workbench"
        f.snap(f.now - 31 * DAY, uuid.uuid4().hex, editor_framework="0.7.20")
        f.snap(f.now - 600, editor_framework="0.7.21")
        f.snap(f.now - 300, other, editor_framework="0.7.23")
        f.beat(f.now - 120, "0.7.35")
        f.usage("sound", f.now - 100, other)
        self.assertEqual(self.call(page)["project_frameworks"], {})
        f.patrol(f.now - 60)
        first = self.call(page)
        result = self.call(board)
        self.assertEqual(first["project_frameworks"], result["project_frameworks"])
        info = first["project_frameworks"]["project-a"]
        self.assertEqual(info["framework"], result["overview"]["cards"][0]["framework"])
        self.assertEqual((info["framework"], info["source"], info["observed_at"]),
                         ("0.7.35", "heartbeat", f.now - 120))
        self.assertEqual(info["workspaces"], [
            dict(workspace=f.ws, framework="0.7.35", source="heartbeat", observed_at=f.now - 120, device_group=None),
            dict(workspace=other, framework="0.7.23", source="snapshot", observed_at=f.now - 300, device_group=None)])
        self.assertEqual(info["coverage"], dict(unit="device", current=0, total=0,
                                                unknown_workspaces=2, conflicting_workspaces=0))
        self.assertEqual(first["snapshot_states"][0]["observed_at"], f.now - 300)
        self.assertNotIn("project_frameworks", self.call(poll + str(first["patrol_at"])))
        f.beat(f.now - 10, "0.7.35")
        self.monitor.check_heartbeats()
        delta = self.call(poll + str(first["patrol_at"]))
        self.assertNotIn("snapshot_states", delta)
        self.assertEqual(delta["project_frameworks"]["project-a"]["workspaces"][0]["observed_at"], f.now - 10)
        # 该工作区已回退，之后补发的旧采样不能抬高主版本或把同一工作区算两遍。
        f.snap(f.now - 5, editor_framework="0.7.23")
        f.snap(f.now - 30, editor_framework="0.7.36")
        f.patrol()
        latest = self.call(page)["project_frameworks"]["project-a"]
        self.assertEqual((latest["framework"], latest["source"]), ("0.7.23", "snapshot"))
        self.assertEqual([item["framework"] for item in latest["workspaces"]], ["0.7.23", "0.7.23"])
        self.assertEqual(self.call(board)["project_frameworks"]["project-a"], latest)
        self.db.set_project_screening("project-a", True, False)
        for path in (page, board, poll + "0"):
            self.assertEqual(self.call(path)["project_frameworks"], {})

    def test_version_coverage_counts_devices_across_workspaces_and_reports(self):
        """同机多副本、混版、同名异机、未知及冲突共存时，卡片、报告与轮询使用同一批设备。"""
        f = self.f
        latest, older = "0.7.37", "0.7.35"
        clone, mixed, other, moved, legacy = (uuid.uuid4().hex for _ in range(5))

        def beat(ws, device, version, age, reporter="甲"):
            """通过已有上报入口写入带设备摘要的心跳，覆盖身份同步与巡检。"""
            event = dict(version=2, kind="heartbeat", id=uuid.uuid4().hex, workspace=ws, observed_at=f.now-age,
                         data=dict(framework=version, unity="6000.4.2f1", os="macos", reporter=reporter,
                                   device_id=device * 64))
            self.assertEqual(f.service.ingest(event)[0], 201)

        beat(f.ws, "a", older, 200)
        f.snap(f.now-150, editor_framework=latest)
        beat(clone, "a", latest, 120, "乙")
        beat(mixed, "a", older, 100)
        beat(other, "b", older, 100)
        beat(moved, "c", latest, 100)
        beat(moved, "d", latest, 90)
        beat(uuid.uuid4().hex, "e", latest, 31 * DAY)
        f.snap(f.now-80, legacy, editor_framework=latest)
        f.patrol(f.now-60)
        root = "/api/maintainer/"
        info = self.call(root + "workbench")["project_frameworks"][f.project]
        scope = dict(unit="device", current=1, total=2, unknown_workspaces=1, conflicting_workspaces=1)
        self.assertEqual(info["coverage"], scope)
        groups = {w["workspace"]: w["device_group"] for w in info["workspaces"]}
        self.assertEqual(groups, {f.ws: 1, clone: 1, mixed: 1, other: 2, moved: 0, legacy: None})
        url = self.path + "internal"
        report = self.call(url + ".json?framework=" + latest)
        self.assertEqual(report["version_health"]["coverage"], scope)
        self.assertNotIn("a"*32, json.dumps([info, report]))
        self.assertEqual(report["versions"][0]["current"], 4)
        self.assertEqual(self.call(url + "?framework=" + older)["version_health"]["coverage"],
                         dict(scope, current=2))
        markdown = self.call(url + ".md?framework=" + latest).decode()
        self.assertIn("版本覆盖率　1/2 台", markdown)
        self.assertIn("设备未知 1 个，设备标识有变更 1 个", markdown)

        # 同版心跳补齐设备或暴露冲突之前，已保存的巡检结果保持不变。
        beat(legacy, "a", latest, 30)
        beat(other, "c", older, 10)
        self.assertEqual(self.call(url + "?framework=")["version_health"]["coverage"], scope)
        with patch("monitor.time.time", return_value=f.now):
            self.monitor.check_heartbeats()
        poll = self.call(root + "changes?project_patrol_at=" + str(f.now-60))
        refreshed = dict(scope, total=1, unknown_workspaces=0, conflicting_workspaces=2)
        self.assertEqual(poll["project_frameworks"][f.project]["coverage"], refreshed)
        self.assertEqual(self.call(url + "?framework=")["version_health"]["coverage"], refreshed)

    def test_highest_current_framework_survives_later_heartbeats_and_drops_on_rollback(self):
        """工作台和项目按在用版本展示，最近心跳、告警及快照仍保留各自的依据。"""
        f = self.f
        self.monitor.latest_framework = lambda: "0.7.37"
        self.monitor.framework_releases = lambda: ["0.7.23", "0.7.35", "0.7.36", "0.7.37"]
        self.monitor.settings["version_lag_releases"] = 2
        upgraded = uuid.uuid4().hex
        f.snap(f.now - 31 * DAY, uuid.uuid4().hex, editor_framework="0.8.0")
        f.snap(f.now - 200, upgraded, editor_framework="0.7.38")
        f.snap(f.now - 120, upgraded, editor_framework="0.7.37")
        for _ in range(6):
            f.snap(f.now - 110, uuid.uuid4().hex, editor_framework="0.7.35")
        f.snap(f.now - 100, uuid.uuid4().hex, editor_framework="0.7.23")
        f.beat(f.now - 90, "0.7.35")
        f.patrol(f.now - 60)
        root = "/api/maintainer/"
        board = self.call(root + "workbench")
        page = self.call(root + "page?view=projects")
        self.assertEqual(board["project_frameworks"], page["project_frameworks"])
        info = page["project_frameworks"][f.project]
        self.assertEqual((info["framework"], info["source"], info["observed_at"]),
                         ("0.7.37", "snapshot", f.now - 120))
        self.assertEqual([w["workspace"] for w in info["workspaces"] if w["framework"] == info["framework"]],
                         [upgraded])
        self.assertEqual(len(info["workspaces"]), 9)
        card, = board["overview"]["cards"]
        self.assertEqual((card["framework"], card["release_count"], card["heartbeat_at"]),
                         ("0.7.37", 0, f.now - 90))
        self.assertEqual(board["overview"]["summary"]["versions"], {"0.7.37": 1})
        self.assertIsNone(board["projects"][0]["version_lag"])
        self.assertIn("version-lag", [alert["rule"] for alert in board["alerts"]])
        self.assertEqual(self.call(self.path + "internal")["framework"], "0.7.35")

        f.beat(f.now - 10, "0.7.35")
        with patch("monitor.time.time", return_value=f.now - 5):
            self.monitor.check_heartbeats()
        poll = self.call(root + "changes?project_patrol_at=" + str(page["patrol_at"]))
        updated = poll["project_frameworks"][f.project]
        self.assertEqual(updated["workspaces"][0]["observed_at"], f.now - 10)
        self.assertEqual((updated["framework"], updated["observed_at"]), ("0.7.37", f.now - 120))

        f.snap(f.now, upgraded, editor_framework="0.7.9")
        f.patrol()
        card, = self.call(root + "workbench")["overview"]["cards"]
        self.assertEqual((card["framework"], card["release_count"]), ("0.7.35", 2))

    def test_display_version_expires_with_last_current_workspace(self):
        f = self.f
        f.snap(f.now - 30 * DAY, editor_framework="0.7.37")
        f.patrol()
        board = "/api/maintainer/workbench"
        self.assertEqual(self.call(board)["overview"]["cards"][0]["framework"], "0.7.37")
        with patch("monitor.time.time", return_value=f.now + 1):
            self.monitor.check_heartbeats()
        result = self.call(board)
        self.assertEqual(result["project_frameworks"][f.project], dict(
            framework=None, observed_at=None, source=None, workspaces=[],
            coverage=dict(unit="device", current=0, total=0, unknown_workspaces=0, conflicting_workspaces=0)))
        self.assertEqual(result["overview"]["summary"]["versions"], {"unknown": 1})

    def test_snapshot_updates_diagnosis_and_version_alerts_without_adding_heartbeats(self):
        f = self.f
        self.monitor.latest_framework = lambda: "0.7.31"
        self.monitor.framework_releases = lambda: ["0.7.29", "0.7.30", "0.7.31"]
        self.monitor.settings["version_lag_releases"] = 2
        f.beat(f.now - 600, "0.7.29")
        alert = f.patrol()["version-lag"]
        self.assertTrue(f.health["known_defect"])
        f.snap(at=f.now - 60, editor_framework="0.7.31", unity="6000.4.3f1")
        # 旧快照补发、较新的问题和缺版本的采样都不能遮住实际加载版本。
        f.snap(at=f.now - 120, editor_framework="0.7.28")
        f.snap(framework="unknown", editor_framework="unknown")
        self.assertEqual(f.service.ingest(f.service.sample_issue())[0], 201)
        self.assertNotIn("version-lag", f.patrol())
        self.assertEqual(self.monitor.timeline(alert["id"])["status"], "resolved")
        report = self.call(self.path + "internal")
        self.assertEqual((report["framework"], report["framework_source"], report["framework_observed_at"]),
                         ("0.7.31", "snapshot", f.now - 60))
        self.assertIn("版本取自项目快照", self.call(self.path + "internal.md").decode())
        self.assertEqual(f.health["unity"], "6000.4.3f1")
        self.assertIsNone(f.health["known_defect"])
        self.assertEqual(f.health["release_count"], 0)
        self.assertEqual(f.health["heartbeat_at"], f.now - 600)
        self.assertEqual(f.health["quality"]["heartbeat_count"], 1)
        f.beat(f.now - 30, "0.7.30")
        f.patrol()
        self.assertEqual((f.health["framework_source"], f.health["framework"]), ("heartbeat", "0.7.30"))

    def test_version_picker_uses_last_30_days_of_environment_evidence(self):
        f = self.f
        url = self.path + "internal"
        cutoff = f.now - 30 * DAY
        # 最高版本刚补发旧快照，即使今天有模块调用也不能重新进入版本列表。
        f.snap(at=cutoff - 1, editor_framework="0.7.40")
        f.report("usage", {"framework": "0.7.40", "module": "sound", "operation": "export",
                           "entry": "skill", "source": "codex", "outcome": "success"}, f.now)
        f.snap(at=cutoff, editor_framework="0.7.31")
        f.beat(f.now - 10, "0.7.9")
        f.patrol()
        result = self.call(url + "?framework=")
        self.assertEqual([v["framework"] for v in result["versions"]], ["0.7.31", "0.7.9"])
        self.assertEqual(result["framework"], "0.7.31")
        self.assertEqual(self.call(url + ".json?framework="), result)
        with patch("monitor.time.time", return_value=f.now + 60):
            self.monitor.check_heartbeats()
        result = self.call(url + "?framework=")
        self.assertEqual([v["framework"] for v in result["versions"]], ["0.7.9"])
        self.assertEqual(result["framework"], "0.7.9")
        f.patrol(f.now + 31 * DAY)
        self.assertEqual(self.call(url + "?framework="), self.call(url))
        self.assertEqual(self.call(url + "?framework=0.7.40")["framework"], "0.7.40")
        self.assertIn("仅统计所选版本", self.call(url + ".md?framework=0.7.40").decode())

    def test_version_notes_and_upgrade_basis(self):
        source = Mock()
        source.read_text.return_value = """## [Unreleased]
### Added
- 待发布
## [1.2.4-rc.1]
### Fixed
- 测试版修复
## [1.2.3] - 2026-10-10
### Important
#### 第一条说明
- 正文中的清单
#### 第二条说明
### Added
- 新增 [能力](example.md)。操作说明。
## [1.2.2]
### Important
- 第一条
- 第二条
"""
        notes = version_health.release_notes(source)
        self.assertEqual(list(notes), ["1.2.3", "1.2.2"])
        self.assertEqual([n["title"] for n in notes["1.2.3"]], ["第一条说明", "第二条说明", "新增 能力"])
        self.assertEqual([n["title"] for n in notes["1.2.2"]], ["第一条", "第二条"])
        group = dict(count=1, gap=dict(versions=["1.2.3"], latest="1.2.3"), issues=[])
        health = version_health.evaluate("1.2.2", group, {}, [], notes, None)
        self.assertEqual((health["level"], health["risks"]), ("medium", ["important-update"]))
        self.assertEqual(health["major"], [])
        del group["issues"]
        self.assertEqual(version_health.evaluate("1.2.2", group, {}, [], {}, None)["level"], "unknown")
        source.read_text.side_effect = FileNotFoundError
        self.assertEqual(version_health.release_notes(source), {})

    def test_version_health_excludes_workstation_alerts_and_uses_real_releases(self):
        f = self.f
        url = self.path + "internal?framework="
        self.monitor.latest_framework = lambda: "0.7.31"
        self.monitor.framework_releases = lambda: ["0.7.25", "0.7.30-rc.1", "0.7.30", "0.7.31"]
        f.hooks("unapproved", at=f.now-10, editor_framework="0.7.31")
        f.beat(f.now-5, "0.7.31", [{"code": "transport", "target": "usage"}])
        f.snap(at=f.now-20, workspace=uuid.uuid4().hex, editor_framework="0.7.25")
        f.snap(at=f.now-31*DAY, workspace=uuid.uuid4().hex, editor_framework="0.7.31")
        self.assertIn("hook-trust", f.patrol())
        latest = self.call(url)
        self.assertEqual((latest["health"], latest["conclusion"], latest["risks"]), ("healthy", "暂无需升级", []))
        self.assertEqual(latest["version_health"]["coverage"], dict(
            unit="device", current=0, total=0, unknown_workspaces=2, conflicting_workspaces=0))
        self.assertIn("暂无设备数据", self.call(self.path + "internal.md?framework=").decode())
        self.assertEqual({c["code"] for c in latest["checks"] if c["status"] == "risk"},
                         {"hook-trust", "send-failures"})
        old = self.call(url + "0.7.25")["version_health"]
        self.assertEqual(old["behind"], 2)
        self.assertEqual([r["version"] for r in old["releases"]], ["0.7.31", "0.7.30"])
        self.assertEqual(old["major"], [])
        self.assertIn("Fixed", {n["kind"] for n in old["releases"][1]["changes"]})
        self.monitor.settings["major_fix_versions"] = ["0.7.30"]
        f.patrol()
        self.assertEqual(self.call(url + "0.7.25")["conclusion"], "尽快升级")
        self.assertEqual(self.call(url)["health"], "healthy")
        self.monitor.framework_releases = lambda: None
        f.patrol()
        self.assertEqual(self.call(url)["health"], "unknown")
        self.assertEqual(self.call(url + "0.7.25")["version_health"]["releases"], [])

    def test_version_issues_are_attributed_deduplicated_and_frozen(self):
        f = self.f
        self.monitor.latest_framework = lambda: "0.7.31"
        self.monitor.framework_releases = lambda: ["0.7.30", "0.7.31"]
        f.snap(at=f.now-20, editor_framework="0.7.30")
        f.snap(at=f.now-15, editor_framework="0.7.31")
        url = self.path + "internal?framework="
        def issue(code, source="framework.source"):
            event = f.service.sample_issue(code)
            event.update(observed_at=f.now-10, workspace=f.ws)
            event["data"].update(title="测试" + code, framework="0.7.30", source="local-agent",
                                 evidence=[{"source": source, "detail": "已核实"}])
            if source == "package.source":
                event["data"]["evidence"].append({"source":"nova.package", "detail":"com.solotopia.nova.framework.sdk.ad"})
                event["data"]["version"] = "0.7.30"
            status, body, _ = f.service.ingest(event)
            self.assertEqual(status, 201, body)
            return body["issue_id"]
        key = issue("test.framework")
        self.assertEqual(issue("test.framework"), key)
        issue("test.sdk", "package.source")
        issue("test.unattributed", "editor.preload")
        f.patrol()
        old = self.call(url + "0.7.30")
        self.assertEqual(old["conclusion"], "关注已知问题")
        self.assertEqual([item["id"] for item in old["version_health"]["issues"]], [key])
        self.assertEqual(self.call(url)["version_health"]["issues"], [])
        self.assertNotIn("version_health", self.call(self.read, headers=self.token()))
        self.db.update_issue(key, dict(revision=1, status="closed", fixed_version="0.7.31"), "taoye")
        self.assertEqual(self.call(url + "0.7.30"), old)
        f.patrol()
        fixed = self.call(url + "0.7.30")
        self.assertEqual(fixed["conclusion"], "尽快升级")
        self.assertEqual(fixed["version_health"]["major"], ["0.7.31"])
        self.assertTrue(fixed["version_health"]["releases"][0]["major"])
        self.assertEqual(fixed["version_health"]["issues"][0]["fixed_in"], "0.7.31")
        self.assertEqual(self.call(url)["version_health"]["issues"], [])
        md = self.call(self.path + "internal.md?framework=0.7.30").decode()
        self.assertIn("修复版 0.7.31", md)
        self.assertNotIn("测试test.sdk", md)
        self.assertIn("版本健康", md)

    def test_version_members_are_scoped_and_download_matches_patrol(self):
        f = self.f
        self.monitor.latest_framework = lambda: "0.7.32"
        self.monitor.framework_releases = lambda: ["0.7.9", "0.7.30", "0.7.31", "0.7.32"]
        self.monitor.settings["major_fix_versions"] = ["0.7.30"]
        second, third, fourth = (uuid.uuid4().hex for _ in range(3))
        f.hooks("unapproved", at=f.now-300, editor_framework="0.7.9", git_user_name="同名")
        f.hooks("ready", at=f.now-60, editor_framework="0.7.31", git_user_name="同名")
        f.hooks("unapproved", at=f.now-30, editor_framework="0.7.31", git_user_name="同名", workspace=second)
        f.hooks("ready", at=f.now-120, editor_framework="0.7.31", git_user_name="同名", workspace=second)
        f.snap(at=f.now-90, workspace=third, editor_framework="0.7.31")
        f.hooks("ready", workspace=fourth, git_user_name="旧版用户", editor_framework="0.7.9")
        f.beat(f.now-200, "0.7.9", [{"code": "transport", "target": "usage"}])
        f.beat(f.now-70, "0.7.31")
        for version, module in (("0.7.9", "table"), ("0.7.31", "sound")):
            f.report("usage", {"framework": version, "module": module, "operation": "export", "entry": "skill",
                               "source": "codex", "outcome": "success"}, f.now-100)
        f.patrol()
        url = self.path + "internal"
        latest = self.call(url + "?framework=")
        self.assertEqual([r["framework"] for r in latest["versions"]], ["0.7.31", "0.7.9"])
        self.assertEqual(latest["framework"], "0.7.31")
        self.assertEqual(latest, self.call(url + ".json?framework=0.7.31"))
        self.assertNotIn("旧版用户", json.dumps(latest, ensure_ascii=False))
        checks = {c["code"]: c for c in latest["checks"]}
        self.assertEqual(len(checks), 7)
        self.assertTrue(all(len(c["details"]) == 3 for c in checks.values()))
        hooks = {d["workspace"]: d for d in checks["hook-trust"]["details"]}
        self.assertEqual([hooks[ws]["status"] for ws in (f.ws, second, third)], ["clear", "risk", "unknown"])
        self.assertEqual(hooks[second]["reporter"], "同名")
        self.assertIn("任务收尾", hooks[second]["detail"])
        self.assertIsNone(hooks[third]["reporter"])
        self.assertEqual(checks["major-fix"]["status"], "clear")
        self.assertNotIn("transport", str(checks["send-failures"]))
        usage = next(d for d in checks["cold-modules"]["details"] if d["workspace"] == f.ws)
        self.assertIn("Sound", usage["detail"])
        self.assertNotIn("Table", usage["detail"])
        old = self.call(url + "?framework=0.7.9")
        self.assertIn("major-fix", old["risks"])
        self.assertNotIn("hook-trust", old["risks"])
        history = next(c for c in old["checks"] if c["code"] == "hook-trust")["details"]
        past = next(d for d in history if d["workspace"] == f.ws)
        self.assertEqual((past["status"], past["exclusion"]), ("risk", "已换至 0.7.31"))
        markdown = self.call(url + ".md?framework=0.7.9").decode()
        self.assertIn("旧版用户", markdown)
        self.assertIn("已换至 0.7.31", markdown)
        self.assertIn("北京时间", markdown)
        self.assertNotIn("+00:00", markdown)
        f.hooks("ready", editor_framework="0.7.31", workspace=second)
        self.assertEqual(latest, self.call(url + "?framework="))
        f.patrol()
        self.assertNotIn("hook-trust", self.call(url + "?framework=")["risks"])
        self.call(url + "?framework=0.7.32", expected=404)
        self.call(url + "?framework=0.7.31&framework=0.7.9", expected=400)
        self.call(url + "?framework=", headers=f.reader, expected=401)
        external = self.call(self.read + "?framework=0.7.31", headers=self.token())
        self.assertNotIn("versions", external)
        self.assertNotIn(second, str(external))
        self.assertNotIn("同名", str(external))
        self.assertNotIn("version_records", self.monitor.snapshot())
        self.db.set_project_screening(f.project, True, False)
        self.call(url + "?framework=0.7.31", expected=404)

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

    def test_delete_screened_project_requires_current_state_and_maintainer(self):
        """屏蔽列表按标识删除，过期页面不影响已恢复项目及其凭据。"""
        self.f.snap()
        self.db.register("project-b", "项目甲", "QA")
        self.db.set_project_screening("project-b", True, False)
        token = self.token()
        route = "/api/maintainer/screened-projects/project-a"
        original = "/api/maintainer/projects/project-a"
        self.db.set_project_screening("project-a", True, False)
        self.call(route, headers=token, method="DELETE", expected=401)
        self.call(route, headers=self.session | {"X-Nova-CSRF": ""}, method="DELETE", expected=403)
        self.call(original, method="DELETE", expected=404)
        self.db.set_project_screening("project-a", False, True)
        self.call(route, method="DELETE", expected=409)
        self.call(self.read, headers=token)
        self.db.set_project_screening("project-a", True, False)
        self.assertEqual(self.call(route, method="DELETE"), {"deleted": True})
        self.call(route, method="DELETE", expected=404)
        with self.db.connect() as db:
            self.assertIsNone(db.execute("SELECT 1 FROM reports WHERE project_id='project-a'").fetchone())
            self.assertIsNotNone(db.execute("SELECT 1 FROM projects WHERE id='project-b' AND screened=1").fetchone())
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
