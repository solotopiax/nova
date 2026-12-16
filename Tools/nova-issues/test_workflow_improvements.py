"""逐轮归因、跨组隔离、版本采样和维护台入口的真实 HTTP 回归。"""

import json
import shutil
import time
import unittest
import uuid

from protocol import HOST_EVENTS
import test_nova_issues as fixtures
import test_studio_web


TABLE = "nova.project.table.export"
SOUND = "nova.project.sound.export"
SKILL = "nova-project-export-tables"
MCP = "unity-mcp.manage_prefabs"


class WorkflowImprovementsTest(unittest.TestCase):
    """用临时维护服务接收真实格式的上报，避免写入开发库或线上数据。"""

    @classmethod
    def setUpClass(cls):
        fixtures.IssuesTest.setUpClass()

    def setUp(self):
        self.service = fixtures.IssuesTest()
        self.addCleanup(self.service.doCleanups)
        self.service.setUp()
        self.session = self.service.login()
        self.stamp = int(time.time()) - 200
        self.workspace = uuid.uuid4().hex
        self.path = "/api/maintainer/projects/project-a/workflow"
        self.cut = self.stamp + 100
        self.query = f"?improvements=1&as_of={self.cut}"

    def report(self, kind, fields, workspace=None, version="0.7.35", offset=0):
        """构造同时间窗内外的回执。"""
        event = {"version": 1, "id": uuid.uuid4().hex, "workspace": workspace or self.workspace, "kind": kind,
                 "observed_at": self.stamp + offset, "data": {"framework": version, **fields}}
        code, result, _ = self.service.ingest(event)
        self.assertEqual((code, result.get("accepted")), (201, True), result)

    def stage(self, trace, stage, op="nova-task", outcome="observed", reason=None, receipt=None, source="codex", **scope):
        fields = dict(trace=trace, stage=stage, source=source, operation=op, outcome=outcome)
        if reason:
            fields["reason"] = reason
        if receipt:
            fields["receipt"] = receipt
        self.report("workflow", fields, **scope)

    def snapshot(self, version, state, offset, *, script="current", **scope):
        self.report("snapshot", {"unity": "6000.4", "packages": [], "tools": {}, "coverage": {},
                                 "point_in_time": True, "codex_hook_events": dict.fromkeys(HOST_EVENTS, state),
                                 "codex_hook_script": script}, version=version, offset=offset, **scope)

    def read(self):
        code, result, _ = self.service.http(self.path + self.query, headers=self.session)
        self.assertEqual(code, 200, result)
        return result, {group["kind"]: group["rows"] for group in result["groups"]}

    def test_initial_match_is_independent_from_real_action_and_verification(self):
        """多轮多操作和补发按真实操作编号查证，未知版本、缺提交、跨工作区及早到记录不补绑。"""
        a, b, c, rid, other, missing = [uuid.uuid4().hex for _ in range(6)]
        self.stage(a, "started", reason="prompt-unmatched")
        self.stage(a, "started", reason="prompt-unmatched")
        self.stage(a, "execute", TABLE, "partial", receipt=rid, offset=3)
        self.stage(a, "execute", TABLE, "partial", receipt=rid, offset=3)
        self.stage(a, "execute", SOUND, "success", receipt=missing, offset=4)
        self.stage(a, "verify", SOUND, "success", receipt=missing, offset=2)
        self.stage(a, "verify", SOUND, "success", receipt=rid, offset=6)
        self.stage(a, "verify", SOUND, "success", receipt=missing, workspace=other, offset=7)
        self.stage(a, "verify", SOUND, "success", receipt=missing, version="0.7.36", offset=8)
        self.stage(b, "verify", SOUND, "success", receipt=missing, offset=8)
        self.stage(a, "verify", SOUND, "success", receipt=missing, offset=150)
        self.stage(a, "execute", MCP, "success", offset=5)
        self.stage(a, "finished", reason="not-assessed", offset=10)
        self.stage(rid, "verify", TABLE, "success", receipt=rid, source="editor", offset=6)
        self.stage(b, "started", reason="prompt-unmatched")
        self.stage(b, "execute", MCP, "success")
        self.stage(b, "execute", MCP, "success")
        self.stage(b, "execute", TABLE, "success", offset=-5)
        self.stage(b, "execute", SOUND, "failed", reason="mcp-tool-error")
        self.stage(c, "started", reason="prompt-unmatched")
        self.stage(c, "execute", TABLE, "failed")
        self.stage(c, "execute", TABLE, "blocked")
        self.stage(c, "execute", SOUND, "success")
        self.stage(c, "execute", "unity-mcp.read_console", "success", version="unknown")
        self.stage(c, "started", reason="prompt-unmatched", version="unknown")
        self.stage(c, "finished", reason="pending-evidence")
        self.stage(uuid.uuid4().hex, "execute", "unity-mcp.read_console", "success")
        result, groups = self.read()
        self.assertEqual(result["counts"], dict(matched=0, unmatched=3, action_only=1, both=1, mcp_only=1,
                                                no_execution=0, other_tool=0, unknown_version=1))
        self.assertEqual([(x["operation"], x["requests"]) for x in groups["mcp"]], [(MCP, 2)])
        self.assertEqual(groups["verified"][0]["receipt"], rid)
        self.assertEqual(next(row for row in result["actions"] if row["operation"] == TABLE),
                         dict(operation=TABLE, expected=0, observed=2, both=0, unmatched=2, verified=1))
        self.assertEqual(groups["verify_gap"][0]["receipt"], missing)
        self.assertEqual([(x["operation"], x["requests"]) for x in groups["later_action"]], [(SOUND, 2), (TABLE, 2)])
        self.assertEqual(groups["tool_error"][0]["operation"], SOUND)
        self.assertEqual(groups["unlinked"][0]["operation"], SOUND)
        self.assertEqual(groups["failed"][0]["operation"], TABLE)
        self.assertEqual(groups["blocked"][0]["operation"], TABLE)
        code, detail, _ = self.service.http(self.path +
            f"?trace={a}&workspace={self.workspace}&framework=0.7.35&as_of={self.cut}", headers=self.session)
        self.assertEqual(code, 200)
        self.assertTrue(detail["workflow"])
        self.assertTrue(all(row["data"]["framework"] == "0.7.35" and row["workspace"] == self.workspace
                            and row["observed_at"] <= self.cut for row in detail["workflow"]))
        code, attachment, _ = self.service.http("/api/maintainer/projects/project-a/diagnostics.md", headers=self.session)
        self.assertEqual(code, 200)
        self.assertIn("### 改进分析", attachment.decode())
        self.assertIn("已有同次验证通过", attachment.decode())
        self.assertIn('"improvements":', attachment.decode())

    def test_read_gap_requires_real_target_and_closeout_and_ignores_plan_or_interrupt(self):
        """仅在同轮有明确执行目标时统计，不用无关操作抵消缺项。"""
        for mode in ("plan", "read-only", "open", "interrupted", "gap", "ran", "also-ran"):
            trace, marker = uuid.uuid4().hex, uuid.uuid4().hex
            self.stage(trace, "started", SKILL, reason="prompt-matched")
            self.stage(trace, "check", SKILL, reason="prompt-target-matched", receipt=marker)
            if mode != "read-only":
                self.stage(trace, "check", TABLE, reason="prompt-target-action", receipt=marker)
            self.stage(trace, "entry", SKILL)
            if mode == "plan":
                self.stage(trace, "check", TABLE, reason="plan-mode-closeout")
            if mode == "gap":
                self.stage(trace, "execute", SOUND, "success")
                self.stage(trace, "check", SKILL, reason="alternate-after-entry")
                self.stage(trace, "check", SKILL, reason="verified-alternate")
                self.stage(trace, "check", TABLE, reason="delivery-execution-missing")
            if mode in ("ran", "also-ran"):
                rid = uuid.uuid4().hex
                self.stage(trace, "execute", TABLE, "partial", receipt=rid)
                self.stage(trace, "verify", TABLE, "partial", receipt=rid, offset=4)
                self.stage(trace, "verify", TABLE, "success", receipt=rid, offset=4)
            if mode == "interrupted":
                self.stage(trace, "interrupted", outcome="cancelled")
            elif mode != "open":
                self.stage(trace, "finished", reason="pending-evidence")
        result, groups = self.read()
        self.assertEqual(result["counts"]["matched"], 7)
        self.assertEqual(groups["read_gap"][0]["requests"], 1)
        self.assertEqual(groups["read_only"][0]["requests"], 1)
        self.assertEqual(next(row for row in result["actions"] if row["operation"] == TABLE),
                         dict(operation=TABLE, expected=6, observed=2, both=2, unmatched=0, verified=0))
        self.assertEqual(groups["alternate"][0]["requests"], 1)
        self.assertEqual(groups["delivery"][0]["operation"], TABLE)
        self.assertEqual(groups["verify_conflict"][0]["requests"], 2)
        self.assertNotIn("verified", groups)
        self.assertNotIn("later_action", groups)

    def test_terminal_before_submission_and_late_replay(self):
        """只以第一次真实提交为起点，更早的收尾不能虚构缺验证，重送不能抹掉已有回执。"""
        trace, rid = uuid.uuid4().hex, uuid.uuid4().hex
        self.stage(trace, "finished", reason="pending-evidence", offset=-1)
        self.stage(trace, "started", reason="prompt-unmatched")
        self.stage(trace, "execute", TABLE, "partial", receipt=rid, offset=1)
        self.stage(trace, "started", reason="prompt-unmatched", offset=3)
        before, groups = self.read()
        self.assertEqual(before["actions"][0]["observed"], 1)
        self.assertNotIn("verify_gap", groups)
        self.stage(trace, "finished", reason="pending-evidence", offset=2)
        self.assertEqual(self.read()[1]["verify_gap"][0]["receipt"], rid)
        self.stage(trace, "verify", TABLE, "success", receipt=rid, offset=4)
        after, groups = self.read()
        self.assertEqual(after["actions"][0]["verified"], 1)
        self.assertNotIn("verify_gap", groups)

    def test_version_denominators_and_unknown_or_conflicting_samples(self):
        """未知样本不会被跳过来拼接授权，旧版本也不作为升级目标。"""
        self.snapshot("0.7.31", "ready", 0)
        self.snapshot("0.7.32", "unapproved", 1)
        self.snapshot("0.7.32", "ready", 2)
        self.snapshot("0.7.33", "ready", 3)
        self.snapshot("0.7.34", "unapproved", 4, script="outdated")
        self.snapshot("0.7.34", "ready", 5)
        self.snapshot("0.7.34", "project_untrusted", 5)
        self.snapshot("0.7.35", "unapproved", 6)
        self.snapshot("0.7.32", "unapproved", 7)
        self.snapshot("0.7.32", "ready", 1, workspace=uuid.uuid4().hex)
        self.snapshot("0.7.36", "ready", 110)
        result, _ = self.read()
        versions = {v["framework"]: v for v in result["versions"]}
        self.assertEqual(list(versions), ["0.7.35", "0.7.34", "0.7.33", "0.7.32", "0.7.31"])
        self.assertEqual(versions["0.7.32"], dict(framework="0.7.32", requests=0, matched=0, unmatched=0,
                          later_action=0, sampled=2, upgrades=1, comparable=1, pending=1))
        self.assertEqual(versions["0.7.33"]["comparable"], 1)
        self.assertEqual(versions["0.7.33"]["pending"], 0)
        self.assertEqual(versions["0.7.34"]["comparable"], 0)
        self.assertEqual(versions["0.7.35"]["comparable"], 0)

    def test_screened_cross_group_and_access_requirements(self):
        """通过服务接口检查可见范围，跨组不计，客户端和不完整的查询不放行。"""
        self.assertEqual(self.service.http(self.path + self.query)[0], 401)
        for query in ("?improvements=2", self.query + "&gap=unmatched", "?framework=0.7.35"):
            self.assertEqual(self.service.http(self.path + query, headers=self.session)[0], 400)
        trace = uuid.uuid4().hex
        self.stage(trace, "started", reason="prompt-unmatched")
        self.stage(trace, "execute", TABLE, "success")
        self.snapshot("0.7.35", "ready", 2)
        self.assertEqual(self.read()[0]["counts"]["unmatched"], 1)
        with self.service.database.connect() as db:
            db.execute("INSERT INTO teams(name) VALUES('other')")
            member = db.execute("INSERT INTO members(reporter,team_id) SELECT 'other-team',id FROM teams WHERE name='other'").lastrowid
            db.execute("UPDATE workspace_facts SET manual_member_id=? WHERE workspace=?", (member, self.workspace))
        result, groups = self.read()
        self.assertEqual((result["counts"]["unmatched"], result["versions"], groups), (0, [], {}))
        self.assertNotIn(self.workspace, json.dumps(result))
        self.service.database.set_project_screening("project-a", True, False)
        self.assertEqual(self.service.http(self.path + self.query, headers=self.session)[0], 404)

    @unittest.skipUnless(shutil.which("node"), "需要 Node.js 执行维护台渲染")
    def test_dashboard_opens_sample_with_frozen_scope(self):
        """用服务返回的真实汇总渲染改进分析并点击回查，核对旧服务降级。"""
        trace, receipt = uuid.uuid4().hex, uuid.uuid4().hex
        self.stage(trace, "started", reason="prompt-unmatched")
        self.stage(trace, "execute", TABLE, "partial", receipt=receipt)
        self.stage(trace, "verify", TABLE, "success", receipt=receipt)
        result, _ = self.read()
        test_studio_web.StudioWebTest().run_script("const sample = " + json.dumps(result) + ";\n" + r"""
(async () => {
  const project = {id: "project-a", name: "项目甲"};
  const requests = [];
  request = async path => { requests.push(path); return sample; };
  const block = workflowCoverage(project, {since: sample.since, through: sample.through, counts:{}, workspaces:[]});
  assert.equal(requests.length, 0);
  await [...block.walk()].find(node => node.textContent === "改进分析").click();
  assert.equal(requests[0], "/api/maintainer/projects/project-a/workflow?improvements=1&as_of=" + sample.through);
  const body = byId("detail-body");
  assert.match(body.textContent, /提交未匹配，后续调用了 Nova Action/);
  assert.match(body.textContent, /已有同次验证通过/);
  assert.match(body.textContent, /nova.project.table.export/);
  assert.doesNotMatch(body.textContent, /NaN|undefined/);
  const row = sample.groups[0].rows[0];
  let ready;
  const detail = new Promise(resolve => { ready = resolve; });
  request = async path => { ready(path); return {workflow: [], pagination:{page:1,page_size:10,total:0}}; };
  [...body.walk()].find(n => n.tag === "button" && n.textContent.startsWith("操作 ")).click();
  const q = new URL(await detail, "https://example.test").searchParams;
  assert.equal(q.get("workspace"), row.workspace);
  assert.equal(q.get("framework"), row.framework);
  assert.equal(q.get("trace"), row.receipt);
  assert.equal(+q.get("as_of"), sample.through);
  request = async () => ({workflow: []});
  await openWorkflowImprovements(project, sample.through);
  assert.match(body.textContent, /未提供此窗口/);
  process.stdout.write("ok");
})().catch(error => { console.error(error); process.exit(1); });
""")


if __name__ == "__main__":
    unittest.main()
