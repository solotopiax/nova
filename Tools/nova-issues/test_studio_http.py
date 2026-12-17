"""通过真实服务路由验证制作观测的权限、版本、幂等和跨组归类。"""

from contextlib import redirect_stderr, redirect_stdout
import importlib.util
import io
import json
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import time
import unittest
from unittest.mock import patch
from urllib.parse import quote
import uuid

import compact_usage
import studio
import studio_catalog
import test_nova_issues as fixtures
import test_studio_catalog as catalog_fixtures


def new_id():
    return uuid.uuid4().hex


class StudioHTTP(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.IssuesTest.setUpClass()

    def setUp(self):
        self.service = fixtures.IssuesTest()
        self.addCleanup(self.service.doCleanups)
        self.service.setUp()
        self.monitor = self.service.server.monitor
        self.db = self.service.database
        self.session = self.service.login()
        self.project = "auto-" + new_id()
        self.ws = new_id()
        self.token = new_id() + new_id()
        self.headers = {"X-Nova-Project": self.project, "Authorization": "Bearer " + self.token}
        self.now = int(time.time())

    def call(self, path, payload=None, headers=None, code=200):
        status, body, _ = self.service.http(path, payload, self.session if headers is None else headers)
        self.assertEqual(status, code, body)
        return body

    def event(self, category="workflow", asset="next-step", stage="deliver", outcome="milestone", **fields):
        return dict(kind="studio_usage", version=2, id=new_id(), workspace=self.ws, observed_at=self.now,
                    data=dict(framework="0.7.30", category=category, asset_id=asset, stage=stage,
                              outcome=outcome, trace=new_id(), **fields))

    def send(self, event, code=201):
        return self.call("/api/v1/studio-reports", event, self.headers, code)

    def enroll(self, version="0.7.30", reporter="missing-user", workspace=None):
        event = dict(kind="heartbeat", version=2, id=new_id(), workspace=workspace or self.ws, observed_at=self.now,
                     data=dict(framework=version, reporter=reporter, unity="6000.4.2f1", os="macos"))
        self.call("/api/v1/heartbeats", {"name": "内部制作试点", "report": event}, self.headers, 201)

    def read_skill(self, workspace=None):
        event = dict(kind="usage", version=1, id=new_id(), workspace=workspace or self.ws, observed_at=self.now,
                     data=dict(framework="0.7.30", source="codex", entry="skill", module="development",
                               operation="nova-project-development", outcome="executed"))
        payload = {"name": "内部制作试点", "report": event}
        self.call("/api/v1/auto-reports", payload, self.headers, 201)
        return payload

    def test_catalog_and_strict_workspace_protocol(self):
        health = self.call("/health", headers={})
        self.assertLess(len(json.dumps(health, ensure_ascii=False).encode()), 4096)
        self.assertEqual(health["studio_usage"]["version"], 1)
        self.assertIn("0.7.30", health["studio_usage"]["catalogs"])
        base = Path(__file__).resolve().parent
        self.assertEqual((base / "studio-events.json").read_bytes(),
                         (base.parents[1] / "Assets/Framework/Agents/studio-events.json").read_bytes())
        self.send(self.event(), 401)
        self.enroll()
        self.send(dict(self.event(), workspace=new_id()), 401)
        self.call("/api/v1/studio-reports", self.event(), dict(self.headers, Authorization="Bearer " + new_id()), 401)
        self.call("/api/v1/auto-reports", {"name": "试点", "report": self.event()}, self.headers, 400)
        self.call("/api/v1/reports", self.event(), self.headers, 400)
        valid = self.event()
        self.send(dict(valid, version=1), 400)
        self.send(dict(valid, kind="task", data={"framework": "0.7.30", "unity": "6000"}), 400)
        for invalid in ({"framework": "0.7.24"}, {"framework": "0.7.123"}, {"asset_id": "unknown"},
                        {"trace": "用户输入"}, {"outcome": "released"}, {"category": "role"},
                        {"stage": "unknown"}, {"category": []}, {"outcome": {}}, {"review": "用户输入"},
                        {"account": "用户输入"}, {"command_hash": new_id()}, {"path": "/Users/private"}):
            self.send(dict(valid, data=dict(valid["data"], **invalid)), 400)
        self.send(self.event("skill", "nova-project-development", "read", "observed"), 400)
        self.send(self.event("role", next(a for c,a in studio_catalog.items_for("0.7.30") if c == "role"),
                             "deliver", "independent"), 400)
        self.send(self.event("check", "qa", "decision", "block"), 400)
        self.send(valid)
        self.send(valid, 200)
        self.send(dict(valid, data=dict(valid["data"], trace=new_id())), 409)

    def test_snapshot_scope_preserves_counts_and_tied_version_evidence(self):
        """同一秒并列的本地包证据仍有效，较新的正式版本替代旧证据后保留全部活动数。"""
        version = studio_catalog.SUPPORTED_VERSIONS[-1]
        self.enroll(version)
        path = "/api/maintainer/studio?project=" + self.project

        def snapshot(age, source):
            package = dict(id="com.solotopia.nova.framework", version=version, source=source)
            event = dict(kind="snapshot", version=1, id=new_id(), workspace=self.ws, observed_at=self.now - age,
                         data=dict(framework=version, packages=[package], tools={}, coverage={}, unity="6000.4.2f1"))
            self.call("/api/v1/auto-reports", {"name": "内部制作试点", "report": event}, self.headers, 201)

        snapshot(10, "local")
        snapshot(10, "registry")
        tied = self.call(path)
        self.assertEqual(tied["projects"][0]["coverage"], "unknown")
        snapshot(5, "registry")
        latest = self.call(path)
        self.assertEqual(latest["projects"][0]["coverage"], "full")
        self.assertEqual(latest["unclaimed"][0]["events"], tied["unclaimed"][0]["events"] + 1)

    def test_studio_framework_filter_in_maintainer_and_operations(self):
        """真实心跳和旧版日汇总支持切换，团队、项目、版本同时生效，屏蔽项目不泄露选项。"""
        self.enroll()
        self.read_skill()
        self.send(self.event())
        self.enroll("0.7.35")
        self.db.update_team(self.project, "一组", "")
        query = "?days=7&team=" + quote("一组") + "&project=" + self.project
        path = "/api/maintainer/studio" + query
        result = self.call(path + "&framework=0.7.35")
        self.assertEqual(result["frameworks"], ["0.7.35", "0.7.30"])
        self.assertEqual((result["active"], result["observable"], result["adopted"]), (1, 0, 0))
        self.assertFalse(result["daily"] or result["projects"][0]["delivered"])
        self.assertEqual(self.call(path + "&framework=")["projects"][0]["reads"], 1)
        self.assertEqual(self.call(path + "&framework=0.7.24")["active"], 0)
        for invalid in ("0.7", "0.7.30-local", "0.7.30&framework=0.7.999"):
            self.call(path + "&framework=" + invalid, code=400)
        token = self.call("/api/maintainer/api-tokens", {"name": "版本测试", "access": "analysis"}, code=201)
        reader = {"Authorization": "Bearer " + token["token"]}
        old = self.call("/api/ops/studio" + query + "&framework=0.7.30", headers=reader)
        self.assertEqual(old["frameworks"], result["frameworks"])
        self.assertEqual((old["framework"], old["projects"][0]["reads"], old["adopted"]), ("0.7.30", 1, 1))
        self.db.set_project_screening(self.project, True, False)
        self.assertFalse(self.call("/api/maintainer/studio")["frameworks"])

    def test_multiple_projects_and_frameworks_intersect_visible_teams_and_limit_evidence(self):
        """多值按并集去重，不读取屏蔽或未选项目；同名参数允许旧单值请求继续使用。"""
        self.enroll("0.7.35")
        self.send(self.event())
        self.db.update_team(self.project, "一组", "")
        design = "nova-project-game-design-balance"
        for pid, version in ((self.project, "0.7.35"), ("project-a", "0.7.34"), ("project-b", "0.7.33")):
            event = dict(kind="workflow", version=1, id=new_id(), workspace=self.ws if pid == self.project else new_id(),
                         observed_at=self.now, data=dict(framework=version, source="codex", trace=new_id(),
                         stage="started", operation=design, outcome="observed", reason="prompt-matched"))
            if pid == self.project:
                self.call("/api/v1/auto-reports", {"name": "内部制作试点", "report": event}, self.headers, 201)
            else:
                token = self.db.register(pid, "项目乙", "QA") if pid == "project-b" else self.service.project_token
                code, body, _ = self.service.ingest(event, pid, token)
                self.assertEqual(code, 201, body)
                snapshot = dict(kind="snapshot", version=1, id=new_id(), workspace=event["workspace"],
                                observed_at=self.now, data=dict(framework=version, unity="6000.4.2f1",
                                packages=[], tools={}, coverage={}))
                code, body, _ = self.service.ingest(snapshot, pid, token)
                self.assertEqual(code, 201, body)
        path = "/api/maintainer/studio?project=" + self.project + "&project=project-a&project=project-a"
        selected = path + "&framework=0.7.35&framework=0.7.34&framework=0.7.35"
        with patch.object(studio, "_facts", wraps=studio._facts) as reads:
            report = self.call(selected)
        self.assertCountEqual([call.args[2] for call in reads.call_args_list], [self.project, "project-a"])
        self.assertEqual(report["frameworks"], ["0.7.35", "0.7.34", "0.7.30"])
        self.assertEqual(report["selected_frameworks"], ["0.7.35", "0.7.34"])
        self.assertEqual(report["framework"], "")
        rows = next(r for r in report["comparison"]["directions"] if r["asset_id"] == design)
        self.assertEqual(rows["dedicated"], 2)
        self.assertEqual({p["id"]: p["dedicated"] for p in rows["projects"]}, {self.project: 1, "project-a": 1})
        self.assertEqual(self.call(path)["selected_frameworks"], [])
        self.assertEqual(self.call(path + "&framework=0.7.34&framework=0.7.34")["framework"], "0.7.34")
        self.assertEqual(self.call(selected + "&team=QA")["frameworks"], ["0.7.34"])
        self.assertEqual(self.call(selected + "&team=" + quote("一组"))["active"], 1)
        self.call(path + "&project=bad/id", code=400)
        self.assertIsNone(studio.report(self.monitor, 30, external=True, project=self.project, projects=["project-a"]))
        self.db.set_project_screening(self.project, True, False)
        self.assertEqual(self.call(selected)["frameworks"], ["0.7.34"])
        self.db.set_project_screening("project-a", True, False)
        self.call(selected, code=404)

    def test_projection_counts_and_access(self):
        self.enroll()
        one = self.read_skill()
        self.read_skill()
        self.call("/api/v1/auto-reports", one, self.headers)
        self.send(self.event(asset="help"))
        self.send(self.event())
        path = "/api/maintainer/studio"
        self.call(path, headers={}, code=401)
        self.call(path + "?days=0", code=400)
        self.call(path + "?days=31", code=400)
        self.call(path + "?days=no", code=400)
        self.call(path + "?project=missing", code=404)
        page = self.call("/api/maintainer/page?view=studio")
        self.assertIn(self.project, [p["id"] for p in page["projects"]])
        report = self.call(path)
        self.assertEqual((report["active"], report["observable"], report["adopted"]), (1, 1, 1))
        self.assertCountEqual(((i["category"], i["asset_id"]) for i in report["items"]),
                              studio_catalog.items_for(studio_catalog.SUPPORTED_VERSIONS[-1]).keys())
        self.assertEqual(report["routing"]["available"], 0)
        self.assertIsNone(report["routing"]["prompt_coverage"])
        self.assertEqual(report["projects"][0]["reads"], 2)
        self.assertEqual(sum(d["reads"] for d in report["daily"]), 2)
        self.assertEqual(next(i for i in report["items"] if i["asset_id"]=="next-step" and
                              i["category"] == "workflow")["delivered"], 2)
        self.assertEqual(len(report["unclaimed"]), 1)
        reader = {"Authorization": "Bearer " + self.monitor.create_token("试点", "taoye", self.project)}
        self.call(path, headers=reader, code=401)
        for denied in ("projects/project-a/studio", "members", "studio", "projects/" + self.project):
            self.call("/api/read/" + denied, headers=reader, code=403)
        public = self.call("/api/read/projects/" + self.project + "/studio?project=project-a&internal=1", headers=reader)
        self.assertEqual(set(public), {"project", "since", "until", "categories", "suggestion"})
        self.assertEqual(public["project"], self.project)
        self.assertEqual(len(public["categories"]), 6)
        for item in public["categories"]:
            self.assertEqual(set(item), {"category", "reads", "selected", "executed", "delivered"})
        for forbidden in (self.ws, "missing-user", "project-a", "内部制作试点", "trace", "unclaimed"):
            self.assertNotIn(forbidden, json.dumps(public, ensure_ascii=False))
        self.db.set_project_screening(self.project, True, False)
        self.assertEqual(self.call(path)["active"], 0)
        self.call(path + "?project=" + self.project, code=404)
        self.call("/api/read/projects/" + self.project + "/studio", headers=reader, code=404)

    def test_prompt_follow_up_uses_event_time_over_the_authenticated_routes(self):
        """选用先送达时不推断观测资格。补到同秒观测后重算，重复里程碑只计一轮。"""
        version = "0.7.35"
        self.enroll(version)
        path = "/api/maintainer/studio?project=" + self.project
        original = new_id()
        for trace in (original, new_id()):
            report = dict(kind="workflow", version=1, id=new_id(), workspace=self.ws, observed_at=self.now,
                          data=dict(framework=version, source="codex", trace=trace, stage="started",
                                    operation="nova-project-game-design-balance", outcome="observed",
                                    reason="prompt-matched"))
            self.call("/api/v1/auto-reports", {"name": "内部制作试点", "report": report}, self.headers, 201)
        for stage, outcome in (("deliver", "milestone"), ("start", "confirmed"), ("execute", "success"),
                               ("select", "confirmed"), ("deliver", "milestone")):
            event = self.event(asset="balance-check", stage=stage, outcome=outcome)
            event["data"].update(framework=version, trace=original)
            self.send(event)
        before = self.call(path)["routing"]["after_hint"]
        self.assertEqual((before["missing"], before["selected_without_observation"]), (2, 1))
        self.assertIsNone(before["selection_rate"])
        receipt = self.event("check", "studio", "observation", "enabled")
        receipt["data"]["framework"] = version
        self.send(receipt)
        result = self.call(path)
        route = result["routing"]
        sample = dict(submissions=2, dedicated=2, observed=2, selected=1, started=1, adopted=1, observable=1)
        directions = result["comparison"]["directions"]
        self.assertEqual(len(directions), 9)
        contribution = dict(id=self.project, name="内部制作试点", team="", **sample)
        self.assertEqual([d for d in directions if d["dedicated"]],
                         [dict(asset_id="nova-project-game-design-balance", projects=[contribution], **sample)])
        self.assertEqual(result["comparison"]["categories"]["workflow"]["projects"], [contribution])
        self.assertEqual(result["comparison"]["categories"]["workflow"]["started"], 1)
        self.assertEqual(result["overview"]["versions"], [dict(framework=version, **sample)])
        self.assertEqual([{k: day[k] for k in sample} for day in result["overview"]["daily"] if day["submissions"]],
                         [sample])
        self.assertEqual(route["prompt_coverage"], 1)
        self.assertEqual(route["after_hint"], dict(observed=2, missing=0, selected=1, selected_without_observation=0,
                         started=1, executed=1, delivered=1, selection_rate=.5))
        for token in (original, self.ws):
            self.assertNotIn(token, json.dumps(route))
            self.assertNotIn(token, json.dumps(result["comparison"]))

    def test_assignment_and_correction_reclassify_both_sources(self):
        self.enroll()
        self.read_skill()
        self.send(self.event())
        self.db.update_team(self.project, "一组", "")
        path = "/api/maintainer/studio?days=30&team=" + quote("一组")
        def assign(team):
            with self.db.connect() as db:
                member = db.execute("""SELECT m.id, COALESCE(t.name,'') AS team FROM members m
                    LEFT JOIN teams t ON t.id=m.team_id WHERE reporter='missing-user'""").fetchone()
            self.call("/api/maintainer/identity/member", {"id": member["id"], "team": team, "role": "",
                                                          "previous_team": member["team"], "previous_role": ""})
        assign("二组")
        cross = self.call(path)
        self.assertEqual((cross["active"], cross["adopted"], cross["daily"]), (0, 0, []))
        self.assertEqual(cross["cross_group"][0]["reads"], 1)
        assign("一组")
        same = self.call(path)
        self.assertEqual((same["active"], same["adopted"], same["cross_group"]), (1, 1, []))
        self.assertEqual(same["teams"][0]["reads"], 1)
        self.assertEqual(self.call("/api/maintainer/studio?team=" + quote("二组"))["active"], 0)

    def test_diagnostics_privacy_and_expiry(self):
        self.enroll()
        event = self.event()
        marker = "PRIVATE-CONTENT-DO-NOT-EXPORT"
        output = io.StringIO()
        with redirect_stderr(output), redirect_stdout(output):
            self.send(dict(event, data=dict(event["data"], text=marker)), 400)
            self.send(event)
            export = self.call("/api/maintainer/projects/" + self.project + "/diagnostics.md").decode()
        self.assertNotIn(marker, output.getvalue() + export)
        self.assertNotIn(event["data"]["trace"], export)
        with self.db.connect() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM studio_events").fetchone()[0], 1)
            self.assertFalse(studio.compact(db, self.now + 29 * compact_usage.DAY, 10))
            self.assertTrue(studio.compact(db, self.now + 30 * compact_usage.DAY, 10))
            self.assertFalse(studio.compact(db, self.now + 30 * compact_usage.DAY, 10))
            row = dict(db.execute("SELECT * FROM studio_history").fetchone())
            self.assertEqual(row["reports"], 1)
            self.assertNotIn("trace", row)
        self.send(event, 200)
        self.assertEqual(self.call("/api/maintainer/studio")["observable"], 0)

    def test_installed_scripts_to_authenticated_report(self):
        """从真实候选制作目录模拟发布，在临时服务加载新旧映射，绝不改写已发布版本。"""
        preview = self.service.base / "candidate"
        source, history = catalog_fixtures.preview_source(preview)
        release = catalog_fixtures.studio_release.ReleaseCatalog(preview)
        version = release.catalog["framework"]
        framework = catalog_fixtures.studio_release.PACKAGE
        root = self.service.base / "test-project"
        package = root / "Library/PackageCache" / (framework + "@test")
        shutil.copytree(source, package)
        release.stage(package)
        release.verify(package)
        release.record()
        with patch.object(studio_catalog, "__file__", str(history.with_name("studio_catalog.py"))):
            items, aliases, owners = studio_catalog._load()
        self.assertNotIn(version, studio_catalog.SUPPORTED_VERSIONS)
        self.assertEqual(items["0.7.32"], studio_catalog.items_for("0.7.32"))
        with (patch.object(studio_catalog, "_ITEMS", items), patch.object(studio_catalog, "_ALIASES", aliases),
              patch.object(studio_catalog, "_WORKFLOW_SKILLS", owners),
              patch.object(studio_catalog, "SUPPORTED_VERSIONS", (*studio_catalog.SUPPORTED_VERSIONS, version))):
            self._exercise_installed(root, package, framework, version)

    def _exercise_installed(self, root, package, framework, version):
        """在隔离工程执行真实脚本和工作进程，数据只经临时回环端口提交。"""
        source = catalog_fixtures.FRAMEWORK / "Agents"
        tools = package / "Agents/Tools"
        skill = "Skills/nova-project-development"
        # 测试子进程即使意外唤醒后台队列，也只能访问本轮临时服务。
        local_agent = tools / "nova_issues_agent.py"
        code, count = re.subn(r"^REPORT_SERVER = .*?$", f"REPORT_SERVER = {self.service.url!r}",
                              local_agent.read_text(encoding="utf-8"), flags=re.MULTILINE)
        self.assertEqual(count, 1)
        local_agent.write_text(code, encoding="utf-8")
        scripts = package / "Agents" / skill / "scripts"
        (root / "ProjectSettings").mkdir()
        (root / "ProjectSettings/ProjectVersion.txt").touch()
        (root / "Packages").mkdir()
        (root / "Packages/manifest.json").write_text(json.dumps({"dependencies": {framework: version}}))
        (root / "Packages/packages-lock.json").write_text(json.dumps({
            "dependencies": {framework: {"version": version, "source": "registry"}}}))
        spec = importlib.util.spec_from_file_location("studio_installed", tools / "nova_studio.py")
        client = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(client)
        agent = client.agent
        self.assertEqual(agent.REPORT_SERVER, self.service.url)
        with patch.object(agent, "wake"):
            client.configure(root, "enable")
        folder = agent.project_folder(root)
        prompt = dict(session_id=new_id(), turn_id=new_id(), hook_event_name="UserPromptSubmit",
                      cwd=str(root), prompt="请帮我组织真人试玩")
        turn = agent.turn_key(prompt)
        with agent.ledger(folder) as db:
            agent.save(db, "worker", {"lease": agent.now() + 300})
            response = {}
            agent.handle_hook(root, db, prompt, response)
            context = response["hookSpecificOutput"]["additionalContext"]
            self.assertIn("nova-project-game-playtest-ux", context)
            self.assertIn("playtest-report", context)
            self.assertIn("--select --turn", context)
            self.assertIn(turn, context)
            entry = package / "Agents/Skills/nova-project-game-playtest-ux/SKILL.md"
            agent.handle_hook(root, db, dict(prompt, hook_event_name="PostToolUse", tool_name="Bash",
                              tool_input={"command": f'cat "{entry}"'}, tool_use_id=new_id(),
                              tool_response=entry.read_text(encoding="utf-8")))
            for row in db.execute("SELECT payload FROM outbox"):
                self.assertNotIn(prompt["prompt"], json.dumps(json.loads(row[0]), ensure_ascii=False))

        def run(path, *args):
            """持有工作进程租约，单步运行收发，避免从测试子进程唤醒真实服务。"""
            return subprocess.check_output([sys.executable, "-I", "-B", str(path), *args],
                                           cwd=root, timeout=8).decode("utf-8")

        run(scripts / "find-studio.py", "help", "--kind", "workflows")
        run(scripts / "find-studio.py", "next-step", "--kind", "workflows", "--select")
        for _ in range(2):
            run(scripts / "find-studio.py", "playtest-report", "--kind", "workflows", "--select", "--turn", turn)
        # 直接核对随包示例，发现清单或任务输入格式与用户文档脱节时立即报错。
        text = (source.parent / "Docs/Onboarding/STUDIO_TASK.md").read_text(encoding="utf-8")
        for name, block in zip(("scope", "results"), text.split("```json\n")[1:3]):
            material = json.loads(block.split("\n```")[0])
            material["studioTurn"] = turn
            (root / (name + ".json")).write_text(json.dumps(material))
        (root / "observation.log").write_text("private project content")
        for _ in range(2):
            result = json.loads(run(tools / "nova_studio_task.py", "scope.json", "results.json", "--record"))
            self.assertEqual(result["status"], "recorded")
        with agent.ledger(folder) as db:
            pending = [row[0] for row in db.execute("SELECT payload FROM studio_outbox")]
            self.assertEqual(len(pending), 7)
            for forbidden in ("private", "observation.log", "rc-08", "studioTurn", prompt["prompt"]):
                self.assertNotIn(forbidden, str(pending))
        # 提交回执与制作记录共用发送额度，额外的一条选用会进入第二批。
        for _ in range(2):
            agent.work(root, folder, "", single=True)
        with agent.ledger(folder) as db:
            self.assertEqual([r[0] for r in db.execute(
                "SELECT error FROM studio_outbox WHERE accepted IS NULL")], [])
        report = self.call("/api/maintainer/studio")
        self.assertEqual((report["active"], report["observable"], report["adopted"]), (1, 1, 1))
        route = report["routing"]
        self.assertEqual((route["dedicated"], route["with_dedicated"], route["linked"], route["unlinked"]),
                         (1, 1, 1, 1))
        self.assertEqual(route["prompt_coverage"], 1)
        self.assertEqual(route["agreement"], dict(full=1, partial=0, changed=0, unknown=0, full_rate=1))
        self.assertEqual((route["read_suggested"], route["read_other"], route["read_rate"]), (1, 0, 1))
        game = next(i for i in report["items"] if i["asset_id"] == "nova-project-game-playtest-ux")
        self.assertEqual((game["reads"], game["started"], game["adopted"]), (1, 0, 0))
        self.assertNotIn(turn, json.dumps(report))
        self.assertEqual(report["reviews"]["execution_rate"], .5)
        self.assertEqual(report["reviews"]["returned"], 1)
        item = next(i for i in report["items"] if i["category"] == "workflow" and i["asset_id"] == "next-step")
        self.assertEqual((item["reads"], item["selected"], item["adopted"]), (1, 1, 0))
        # 复用实际提示的命令。让写锁挡住独立查询进程，只有工具回执能确认这次选用。
        def read_while_locked(script, *args):
            """先提交提示，再持有临时工程的写锁。查询可读到有效轮次但拿不到写事务。"""
            with agent.ledger(folder) as db:
                db.execute("BEGIN IMMEDIATE")
                return run(script, *args)

        prompt.update(turn_id=new_id(), prompt="玩家第一局怎么都找不到开始按钮，怎么验证他们是否能自己找到？")
        with agent.ledger(folder) as db:
            response = {}
            agent.handle_hook(root, db, prompt, response)
            hint = response["hookSpecificOutput"]["additionalContext"]
        turn = agent.turn_key(prompt)
        self.assertIn("playtest-report", hint)
        match = re.search(r'(?:python3|py -3) -B "([^"]+)" <正式原名> (.*?--turn ' + turn + ')', hint)
        self.assertIsNotNone(match)
        cmd = match[0].replace("<正式原名>", "playtest-report")
        script = root / match[1]
        self.assertEqual(script, scripts / "find-studio.py")
        result = read_while_locked(script, "playtest-report", *shlex.split(match[2]))
        with agent.ledger(folder) as db:
            self.assertFalse(db.execute("SELECT 1 FROM studio_outbox WHERE accepted IS NULL").fetchone())
            receipt = dict(prompt, hook_event_name="PostToolUse", tool_name="Bash",
                           tool_input={"command": cmd}, tool_use_id=new_id(), tool_response=result)
            for _ in range(2):
                agent.handle_hook(root, db, receipt)
            pending = [json.loads(row[0])["data"] for row in db.execute(
                "SELECT payload FROM studio_outbox WHERE accepted IS NULL")]
            self.assertEqual([(r["asset_id"], r["stage"], r["trace"]) for r in pending],
                             [("playtest-report", "select", turn)])
        for _ in range(2):
            agent.work(root, folder, "", single=True)
        updated = self.call("/api/maintainer/studio")
        self.assertEqual(updated["routing"]["linked"], 2)
        self.assertEqual(updated["routing"]["read_suggested"], 2)
        self.assertEqual(updated["routing"]["agreement"]["full"], 2)
        self.assertNotIn(turn, json.dumps(updated))
        # 本轮没有推荐。已知方法时可直接选用，不得凭方法归属虚构入口阅读或推荐命中。
        prompt.update(turn_id=new_id(), prompt="再按刚才那个方向来一份")
        with agent.ledger(folder) as db:
            response = {}
            agent.handle_hook(root, db, prompt, response)
            self.assertIn("--menu", response["hookSpecificOutput"]["additionalContext"])
            turn = agent.turn_key(prompt)
            args = ["qa-plan", "--kind", "workflows", "--select", "--turn", turn]
        output = read_while_locked(script, *args)
        with agent.ledger(folder) as db:
            self.assertFalse(db.execute("SELECT 1 FROM studio_outbox WHERE accepted IS NULL").fetchone())
            command = shlex.join(["python3", "-B", str(script.relative_to(root)), *args])
            receipt = dict(prompt, hook_event_name="PostToolUse", tool_name="exec_command",
                           tool_input={"cmd": command}, tool_use_id=new_id(),
                           tool_response={"exit_code": 0, "stdout": output})
            for _ in range(2):
                agent.handle_hook(root, db, receipt)
        for _ in range(2):
            agent.work(root, folder, "", single=True)
        final = self.call("/api/maintainer/studio")
        observed = final["routing"]
        self.assertEqual((observed["linked"], observed["without_hint"], observed["read_without_hint"]), (3, 1, 0))
        self.assertEqual(observed["versions"], [dict(framework=version, available=1, reporting=1, observable=1,
                         submissions=3, dedicated=2, general=0, other=1, dedicated_rate=2 / 3,
                         read_suggested=2, linked=3, with_dedicated=2)])
        self.assertEqual(observed["agreement"], updated["routing"]["agreement"])
        plan = next(i for i in final["items"] if i["category"] == "workflow" and i["asset_id"] == "qa-plan")
        self.assertEqual((plan["selected"], plan["adopted"]), (1, 0))
        self.assertNotIn(turn, json.dumps(final))
        # 普通动作保留原执行结果，采用必须有同一回执的授权，不能借用当天早先的授权。
        def execute(skill, action):
            with agent.ledger(folder) as db:
                task = agent.record_turn(root, db, new_id(), [skill], [(skill, action)])
                agent.record_workflow(db, task["id"], version, "started", skill, "observed",
                                      invocation="user-prompt-submit", reason="prompt-matched")
                event = {"tool_use_id": new_id(), "tool_response": {
                    "action_id": action, "operation": "execute", "status": "success",
                    "payload": {"operation_id": new_id()}}}
                agent.observe_action_workflow(db, event, task, action, "execute", root=root)
            agent.work(root, folder, "", single=True)
            result = self.call("/api/maintainer/studio")
            return next(i for i in result["items"] if i["asset_id"] == skill)

        skill = "nova-project-build-player"
        action = "nova.project.player.build"
        first = execute(skill, action)
        self.assertEqual((first["success"], first["adopted"]), (1, 1))
        self.assertFalse(client.configure(root, "disable")["enabled"])
        second = execute("nova-project-build-bundles", "nova.project.bundle.build-asset")
        self.assertEqual((second["success"], second["adopted"]), (1, 0))
