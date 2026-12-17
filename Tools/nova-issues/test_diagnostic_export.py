"""从鉴权的真实 HTTP 入口复核离线附件、归档边界和下载失败语义。"""

from contextlib import nullcontext
import json
from pathlib import Path
import subprocess
import sys
import time
import unittest
from unittest.mock import patch
from urllib.parse import unquote
import uuid

import diagnostic_export
from maintenance import archive_batch
from protocol import HOST_EVENTS, InvalidInput, validate_event, validate_implementation
import test_nova_issues as fixtures


def attachment_sections(content):
    lines = iter(content.decode("utf-8").split("\n"))
    sections = {}
    for line in lines:
        if line.startswith("<!-- section: "):
            key = line.removeprefix("<!-- section: ").removesuffix(" -->")
            if key in sections or next(lines) != "```jsonl":
                raise ValueError("重复或无效的诊断分节")
            sections[key] = [json.loads(item) for item in iter(lines.__next__, "```")]
    return sections


class DiagnosticExportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.IssuesTest.setUpClass()

    def setUp(self):
        self.service = fixtures.IssuesTest()
        self.service.setUp()
        self.addCleanup(self.service.doCleanups)
        self.session = self.service.login()
        self.route = "/api/maintainer/projects/project-a/diagnostics.md"
        self.workspace = uuid.uuid4().hex
        self.stamp = int(time.time())

    def report(self, kind, fields, age=0, *, legacy=False):
        stamp = self.stamp - age * 86400
        event = {"version": 1, "id": uuid.uuid4().hex, "workspace": self.workspace,
                 "observed_at": stamp, "kind": kind, "data": {"framework": "1.0.0", **fields}}
        # 用旧版写入路径提供真实旧明细，以便归档和新版计数能在同一份附件中复核。
        writer = patch("compact_usage.record_usage", return_value=False) if legacy else nullcontext()
        with patch("database.now", return_value=stamp), writer:
            status, body, _ = self.service.ingest(event)
        self.assertEqual(status, 201, body)
        return event

    def download(self):
        status, content, headers = self.service.http(self.route, headers=self.session)
        self.assertEqual(status, 200, content[:500])
        self.assertEqual(int(headers["Content-Length"]), len(content))
        self.assertEqual(headers["Content-Type"], "text/markdown; charset=utf-8")
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertTrue(content.startswith(b"# Nova Issues "))
        self.assertTrue(content.endswith(b"<!-- end nova-issues-diagnostics/v2 -->\n"))
        sections = attachment_sections(content)
        self.assertEqual(sections["counts"], [{k: len(v) for k, v in sections.items() if k != "counts"}])
        return content.decode("utf-8"), sections, headers

    def test_login_unknown_id_empty_project_and_filename(self):
        self.assertEqual(self.service.http(self.route)[0], 401)
        token = {"X-Nova-Project": "project-a", "Authorization": "Bearer " + self.service.project_token}
        self.assertEqual(self.service.http(self.route, headers=token)[0], 401)
        self.assertEqual(self.service.http(self.route.replace("project-a", "missing"), headers=self.session)[0], 404)
        self.assertEqual(self.service.http(self.route.removesuffix(".md"), headers=self.session)[0], 404)
        with self.service.database.connect() as db:
            db.execute("UPDATE projects SET name=? WHERE id='project-a'", ('项目甲/中文"演示',))
        body, sections, headers = self.download()
        disposition = headers["Content-Disposition"]
        self.assertIn('attachment; filename="nova-issues-project-a.md"', disposition)
        name = unquote(disposition.split("filename*=UTF-8''")[1])
        self.assertTrue(name.startswith("Nova-Issues-项目甲_中文_演示-"))
        self.assertTrue(name.endswith(".md"))
        self.assertIn("近期实施情况未知", body)
        self.assertEqual(sections["metadata"][0]["id"], "project-a")
        self.assertEqual(sections["reports"], [])

    def test_all_kinds_history_archive_receipts_and_project_isolation(self):
        snapshot = self.report("snapshot", {"packages": [], "tools": {}, "coverage": {}, "unity": "6000.4",
                                            "git_user_name": "unique-local-user", "gitlab_username": "unique-account"})
        self.report("task", {"unity": "6000.4"})
        self.report("hook_activity", {})
        self.report("workflow", {"trace": uuid.uuid4().hex, "source": "codex", "stage": "started",
                                 "operation": "nova-task", "reason": "prompt-matched", "outcome": "observed"})
        play = self.report("implementation", {"stage": "editor-module", "unity": "6000.4", "step": "asset",
                                              "calls": 2, "call_times": [self.stamp, self.stamp], "outcome": "success"})
        action = {"module": "config", "operation": "nova.project.config.export-runtime", "source": "codex",
                  "outcome": "success", "entry": "action", "action_operation": uuid.uuid4().hex}
        archived = self.report("usage", action, age=40, legacy=True)
        early_skill = self.report("usage", {"module": "router", "operation": "nova-project-router",
                                            "source": "codex", "entry": "skill", "outcome": "executed"}, age=45, legacy=True)
        self.assertEqual(archive_batch(self.service.database, self.stamp), 2)
        self.assertEqual(self.service.ingest(archived)[0], 200)
        self.report("usage", dict(action, action_operation=uuid.uuid4().hex))
        second = self.service.database.register("project-b", "另一项目", "QA")
        other = self.service.sample_issue()
        other["data"]["title"] = "其他项目独有的标题"
        other["data"]["actual"] = "其他项目独有的现场内容"
        status, receipt, _ = self.service.ingest(other, "project-b", second)
        self.assertEqual(status, 201)
        shared_id = receipt["issue_id"]
        shared = self.service.sample_issue()
        status, receipt, _ = self.service.ingest(shared)
        self.assertEqual((status, receipt["issue_id"]), (201, shared_id))
        revision = self.service.database.issue_detail(shared_id)["issue"]["revision"]
        self.service.database.update_issue(shared_id, {"note": "已确认处理条件", "status": "closed", "revision": revision}, "taoye")
        with self.service.database.connect() as db:
            # 超出网页的 200 条发生记录上限，避开逐次 HTTP 会话的额外开销。
            for _ in range(205):
                db.execute("""INSERT INTO reports SELECT project_id,?,workspace,kind,digest,payload,
                              observed_at,received_at,issue_id FROM reports WHERE project_id='project-a' AND id=?""",
                           (uuid.uuid4().hex, shared["id"]))
        text, sections, _ = self.download()
        records = {r["id"]: r for r in sections["reports"]}
        self.assertEqual({r["kind"] for r in records.values()},
                         {"issue", "snapshot", "task", "workflow", "hook_activity"})
        self.assertEqual(sum(r["kind"] == "issue" for r in records.values()), 206)
        self.assertEqual(records[snapshot["id"]]["data"]["gitlab_username_reported"], True)
        self.assertNotIn(play["id"], records)
        counter = next(row for row in sections["usage_counters"] if row["last_report_id"] == play["id"])
        self.assertEqual((counter["reports"], counter["play_calls"], counter["last_used"]), (1, 2, self.stamp))
        self.assertNotIn("call_times", counter["last_fact"])
        archive_rows = sections["archived_reports"]
        self.assertCountEqual([r["id"] for r in archive_rows], [archived["id"], early_skill["id"]])
        self.assertEqual(next(r["data"] for r in archive_rows if r["id"] == archived["id"]), archived["data"])
        self.assertNotIn(archived["id"], records)
        self.assertEqual(sections["archived_usage"][0]["count"], 1)
        self.assertEqual(sections["archived_action_drivers"][0]["operation_id"], action["action_operation"])
        self.assertEqual(sections["issues"][0]["shared"], 1)
        self.assertEqual(sections["issues"][0]["occurrences"], 206)
        self.assertEqual(sections["issues"][0]["status"], "closed")
        self.assertTrue(any(h["note"] == "已确认处理条件" for h in sections["issue_history"]))
        for hidden in ("unique-local-user", "unique-account", other["id"], "其他项目独有", second,
                       self.service.project_token, "token_hash", '"digest"'):
            self.assertNotIn(hidden, text)

    def test_incomplete_archive_returns_error_without_attachment(self):
        self.report("task", {"unity": "6000.4"}, age=40)
        self.assertEqual(archive_batch(self.service.database, self.stamp), 1)
        with self.service.database.connect() as db:
            db.execute("UPDATE report_archives SET payload=?", (b"invalid gzip",))
        status, error, headers = self.service.http(self.route, headers=self.session)
        self.assertEqual(status, 503)
        self.assertIn("归档", error["error"])
        self.assertNotIn("Content-Disposition", headers)

    def test_compiler_context_follows_each_occurrence_into_maintenance_and_download(self):
        """新旧上报归入同一问题；回执、维护详情及原始附件均保留各自采样。"""
        package = "com.solotopia.nova.framework"
        issue = {"code": "unity.CS0246.case", "area": "editor-compilation", "source": "editor",
                 "title": "编译错误 CS0246", "summary": f"Packages/{package}/Entry.cs(20,3)",
                 "expected": "包代码可以编译。", "actual": "Unity 编译器报告 CS0246。",
                 "evidence": [{"source": "unity.compiler", "detail": "包版本 1.0.0。"}]}
        error = ("[assembly: NovaFramework.Editor]\nTable.cs(9,2): error CS7036: "
                 "There is no argument given that corresponds to the required formal parameter 'mode' of 'Table.Make(int)'")
        context = {
            "origin": "callback", "error": error, "error_truncated": False, "error_redacted": False,
            "lock": {"status": "captured", "packages": [{"name": package, "source": "registry", "version": "1.0.0",
                      "depth": 0, "hash": "abcabc123", "dependencies": {"com.example.table": ">= 1.0.0 <2.0.0"}},
                      {"name": "com.example.table", "source": "local", "version": "unknown", "registered_version": "1.2.3-m1"}]},
            "assembly": {"status": "partial", "name": "NovaFramework.Editor", "references": ["Table.Editor"]},
        }
        historical = {"origin": "previous-editor-log", "error": error, "error_truncated": True,
                      "lock": {"status": "historical", "packages": []},
                      "assembly": {"status": "historical", "references": []}}
        self.assertTrue(self.service.http("/health")[1]["compiler_context"])
        legacy = self.report("issue", issue)
        current = self.report("issue", issue | {"compiler_context": context})
        assembly_only = self.report("issue", issue | {"compiler_context": context | {"first_in_round": False}})
        old_log = self.report("issue", issue | {"compiler_context": historical})
        status, receipt, _ = self.service.ingest(current)
        self.assertEqual(status, 200)
        route = f"/api/maintainer/issues/{receipt['issue_id']}"
        self.assertEqual(self.service.http(route)[0], 401)
        status, detail, _ = self.service.http(route, headers=self.session)
        self.assertEqual(status, 200)
        self.assertEqual(len(detail["occurrences"]), 4)
        for row in detail["occurrences"]:
            self.assertIn(issue["actual"], row["error_log"]["text"])
            self.assertNotIn(error, row["error_log"]["text"])
        contexts = [row["data"].get("compiler_context") for row in detail["occurrences"]]
        self.assertCountEqual(contexts, [None, context, context | {"first_in_round": False}, historical])
        _, sections, _ = self.download()
        reports = {r["id"]: r["data"] for r in sections["reports"]}
        self.assertEqual(reports[current["id"]]["compiler_context"], context)
        self.assertIs(reports[assembly_only["id"]]["compiler_context"]["first_in_round"], False)
        self.assertEqual(reports[old_log["id"]]["compiler_context"], historical)
        self.assertNotIn("compiler_context", reports[legacy["id"]])

        # 校验走真实上报入口；无效正文不会作为新的发生记录进入维护台或附件。
        pkg = context["lock"]["packages"][0]
        changes = [
            {"error": "Table.cs(9,2): error CS7036: /opt/company/secret.cs"},
            {"error": "error CS7036: token=example-value"},
            {"error": error + "\nOther.cs(2,5): error CS0103: Other error"}, {"error": "例" * 4097},
            {"origin": "editor-log"}, {"first_in_round": 0}, historical | {"first_in_round": True},
            {"error_truncated": 1}, {"assembly": {"status": "unavailable", "references": ["X"]}},
            {"assembly": {"status": "captured", "references": ["../private.dll"]}},
            {"assembly": {"status": "captured", "references": ["X"] * 97}},
            {"lock": {"status": "captured", "packages": [pkg] * 25}},
        ]
        for changed in ({"version": "free text"}, {"version": "git+https://example.test/repo.git"},
                        {"dependencies": {"com.example.table": "file:../private"}}, {"hash": "not-a-hash"},
                        {"source": "http://example.test"}, {"name": "com.example/foo"},
                        {"registered_version": "file:../private"}, {"registered_version": "unknown"}, {"registered_version": "1.2.x"},
                        {"dependencies": {"com.example." + str(i): "1.0" for i in range(33)}}):
            changes.append({"lock": {"status": "captured", "packages": [pkg | changed]}})
        many = {"name": "com.example.one", "source": "registry", "version": "1.0.0",
                "dependencies": {"com.example." + "a" * 100 + str(i): "1.2.3" for i in range(32)}}
        changes.append({"lock": {"status": "captured", "packages": [many] * 16}})
        for changed in changes:
            with self.subTest(field=list(changed)):
                event = current | {"id": uuid.uuid4().hex, "data": current["data"] | {"compiler_context": context | changed}}
                self.assertEqual(self.service.ingest(event)[0], 400)
        self.assertEqual(len(self.service.http(route, headers=self.session)[1]["occurrences"]), 4)

    def test_first_hand_evidence_survives_replay_export_and_recovery(self):
        health = self.service.http("/health")[1]
        self.assertTrue(all(health.get(key) is True for key in (
            "snapshot_hook_events", "snapshot_codex_runtime", "pipify_failure_reason")))
        base = {"unity": "6000.4", "point_in_time": True, "packages": [], "tools": {}, "coverage": {}}
        events = dict.fromkeys(HOST_EVENTS, "ready")
        queue = {"pending": 2, "retrying": 1, "error": "http-403", "last_hook_ack_at": 0}
        now = self.stamp
        self.stamp -= 10
        legacy = self.report("snapshot", base)
        self.stamp += 1
        snapshot = self.report("snapshot", base | {
            "codex_hook_events": events | {"user_prompt_submit": "project_untrusted", "post_tool_use": "entry_mismatch"},
            "codex_hook_review": "unknown", "codex_runtime": {
                "callbacks": {}, "opportunities": {"action_request": self.stamp - 1}, "queue": queue}})
        batch = {"unity": "6000.4", "stage": "pipify-batch", "step": "notification.feishu_webhook",
                 "outcome": "failed", "platform": "iOS", "channel": "Apple", "mode": "Debug"}
        self.report("implementation", batch | {"failure_reason": "provider-rejected", "provider_code": 19024})
        self.report("implementation", batch | {"platform": "Android", "channel": "Release",
                                               "failure_reason": "http-error", "http_status": 429})
        self.assertEqual(self.service.ingest(snapshot)[0], 200)
        body, sections, _ = self.download()
        summary = body.split("<!-- section: metadata -->")[0]
        for expected in ("提交请求：宿主未信任该工程", "工具调用后：宿主条目与项目定义不匹配", "已记录独立工具活动",
                         "HTTP 403", "待发 2 条", "飞书返回码 19024", "iOS / Apple / Debug",
                         "Android / Release / Debug", "HTTP 429"):
            self.assertIn(expected, summary)
        records = {row["id"]: row["data"] for row in sections["reports"]}
        self.assertEqual(records[snapshot["id"]], snapshot["data"])
        self.assertNotIn("codex_runtime", records[legacy["id"]])
        self.stamp = now
        self.report("snapshot", base | {"codex_hook_events": events, "codex_hook_review": "ready",
                    "codex_runtime": {"callbacks": {"user_prompt_submit": now}, "opportunities": {},
                                      "queue": {"pending": 0, "retrying": 0, "error": "none", "last_hook_ack_at": now}}})
        self.report("implementation", batch | {"outcome": "success"})
        body, sections, _ = self.download()
        summary = body.split("<!-- section: metadata -->")[0]
        self.assertIn("已确认本机进入反馈钩子", summary)
        self.assertIn("HTTP 429", summary)
        for previous in ("工作区的授权检查遇到", "宿主未信任该工程", "待发 2 条", "飞书返回码 19024"):
            self.assertNotIn(previous, summary)
        self.assertTrue(any(json.loads(row["last_fact"] or "{}").get("provider_code") == 19024
                            for row in sections["usage_counters"]))

    def test_snapshot_reasons_match_detail_and_download_without_disclosing_names(self):
        snapshot = {"unity": "6000.4", "point_in_time": True, "packages": [], "coverage": {}, "tools": {}}
        self.report("snapshot", snapshot | {"git_user_name_error": "timeout", "codex_hook_review": "unknown", "codex_hook_evidence": {"review": "not_discovered"},
                    "codex_hook_events": dict.fromkeys(HOST_EVENTS, "project_untrusted"), "codex_hook_script": "current"})
        older_workspace = self.workspace
        self.workspace = uuid.uuid4().hex
        new = self.report("snapshot", snapshot | {"gitlab_identity": {"primary_system": "publickey_denied"},
                    "codex_hook_script": "unknown", "codex_hook_review": "unknown", "codex_hook_evidence": {
                        "review": "probe_exit_nonzero", "exit": "23", "script": "script_digest_mismatch"}})
        self.workspace = uuid.uuid4().hex
        self.report("snapshot", snapshot | {"git_user_name": "Private Git Name", "gitlab_username": "verified.private.account",
                    "gitlab_identity": {"primary_system": "verified"}})
        _, page, _ = self.service.http(self.route.replace("/diagnostics.md", "/snapshots"), headers=self.session)
        details = {s["workspace"]: s["diagnosis"] for s in page["snapshots"]}
        self.assertNotIn("reporter", details[self.workspace])
        self.assertEqual(details[older_workspace]["reporter"], "Git 名称查询超时")
        self.assertIn("未信任该工程", details[older_workspace]["review"])
        self.assertNotIn("未返回足够", details[older_workspace]["review"])
        self.assertIn("退出码 23", details[new["workspace"]]["review"])
        self.assertIn("摘要不符", details[new["workspace"]]["script"])
        body, sections, _ = self.download()
        self.assertNotIn("verified.private.account", body)
        self.assertNotIn("Private Git Name", body)
        self.assertIn("Git 名称查询超时", body)
        self.assertIn("本次快照未上报工程的 Git 名称", body)
        self.assertEqual([r["workspace"] for r in sections["reports"] if r["data"].get("git_user_name_reported")],
                         [self.workspace])
        for row in sections["workspaces"]:
            self.assertEqual(row["last_snapshot"]["diagnosis"], details[row["workspace"]])

    def test_rejects_raw_or_contradictory_snapshot_diagnostics(self):
        base = {"framework": "0.7.23", "unity": "6000.4", "point_in_time": True,
                "packages": [], "tools": {}, "coverage": {}}
        for fields in (
            {"gitlab_identity": {"check": "unknown raw message"}},
            {"gitlab_identity": {"primary_system": "verified"}},
            {"gitlab_username": "borrowed", "gitlab_identity": {"check": "health_unavailable"}},
            {"gitlab_username": "someone", "gitlab_identity": {"primary_system": "verified", "alternate_system": "timeout"}},
            {"gitlab_identity": {"primary_system": "publickey_denied", "alternate_git": "timeout"}},
            {"codex_hook_review": "unknown", "codex_hook_evidence": {"review": "probe_failed", "exit": "1"}},
            {"codex_hook_review": "unknown", "codex_hook_evidence": {"review": "probe_exit_nonzero", "exit": "9999999999"}},
            {"codex_hook_script": "current", "codex_hook_evidence": {"script": "script_unreadable"}},
        ):
            event = {"version": 1, "id": uuid.uuid4().hex, "workspace": self.workspace,
                     "observed_at": self.stamp, "kind": "snapshot", "data": base | fields}
            with self.subTest(fields=fields):
                self.assertEqual(self.service.ingest(event)[0], 400)

    def test_old_unknown_and_empty_measured_ledger_stay_distinct_across_workspaces(self):
        base = {"unity": "6000.4", "point_in_time": True, "packages": [], "tools": {}, "coverage": {}}
        self.report("snapshot", base | {"codex_hook_review": "unknown", "codex_hooks": "pending",
                    "codex_hook_counts": {"added": 0, "expected": 6},
                    "codex_hook_evidence": {"config": "missing_file", "prepare": "not_observed", "review": "not_discovered"}})
        old_workspace = self.workspace
        self.workspace = uuid.uuid4().hex
        self.report("snapshot", base | {"codex_hook_review": "ready", "codex_hook_events": dict.fromkeys(HOST_EVENTS, "ready"),
                    "codex_runtime": {"callbacks": {"interrupt": self.stamp - 31 * 86400}, "opportunities": {},
                                      "queue": {"pending": 0, "retrying": 0, "error": "none", "last_hook_ack_at": 0}}})
        self.report("implementation", {"unity": "6000.4", "stage": "pipify-batch", "step": "notification.feishu_webhook",
                                       "outcome": "failed", "platform": "iOS"})
        body, _, _ = self.download()
        conclusions = body.split("<!-- section: metadata -->")[0]
        for expected in ("宿主授权查询未能完成", old_workspace[:8], "宿主未返回足够的条目", self.workspace[:8],
                         "未能确认回调的触发机会", "授权全部五项反馈事件", "这次失败未采集具体原因"):
            self.assertIn(expected, conclusions)
        self.assertNotIn("已确认本机进入反馈钩子", conclusions)
        self.assertNotIn("飞书拒绝请求", conclusions)

    def test_malformed_and_misplaced_evidence_is_rejected(self):
        fields = {"framework": "1.0.0", "unity": "6000.4", "packages": [], "tools": {}, "coverage": {},
                  "point_in_time": True}
        envelope = {"version": 1, "id": uuid.uuid4().hex, "workspace": self.workspace,
                    "kind": "snapshot", "observed_at": self.stamp}
        events = dict.fromkeys(HOST_EVENTS, "ready")
        queue = {"pending": 1, "retrying": 1, "error": "http-401", "last_hook_ack_at": 0}
        for extra in ({"codex_hook_events": {"stop": "ready"}},
                      {"codex_hook_events": events | {"stop": "raw exception"}},
                      {"codex_hook_events": events, "codex_hook_review": "unapproved"},
                      {"codex_runtime": {}}, {"codex_runtime": {"opportunities": {"user_text": self.stamp}}},
                      {"codex_runtime": {"callbacks": {"stop": self.stamp + 1}}},
                      {"codex_runtime": {"callbacks": {"session_start": False}}},
                      {"codex_runtime": {"queue": queue | {"last_hook_ack_at": self.stamp + 1}}},
                      {"codex_runtime": {"queue": queue | {"retrying": 2}}},
                      {"codex_runtime": {"queue": queue | {"retrying": 0}}},
                      {"codex_runtime": {"queue": queue | {"error": "/Users/project/private"}}}):
            with self.subTest(extra=extra), self.assertRaises(InvalidInput):
                validate_event(envelope | {"data": fields | extra})
        batch = {"framework": "1.0.0", "unity": "6000.4", "stage": "pipify-batch",
                 "step": "notification.feishu_webhook", "outcome": "failed"}
        for extra in ({"failure_reason": "http-error"}, {"http_status": 403},
                      {"failure_reason": "http-error", "http_status": 200},
                      {"failure_reason": "provider-rejected", "provider_code": 0},
                      {"failure_reason": "transport-connect", "provider_code": 403},
                      {"failure_reason": "message-empty", "outcome": "success"},
                      {"failure_reason": "message-empty", "step": "build.start"},
                      {"failure_reason": "raw", "error": "secret text"}):
            with self.subTest(extra=extra), self.assertRaises(InvalidInput):
                validate_implementation(batch | extra)
        validate_implementation(batch)
        validate_implementation(batch | {"failure_reason": "http-error", "http_status": 401})

    def test_ui_partial_export_groups_rechecks_and_only_its_own_success_recovers_it(self):
        operation = uuid.uuid4().hex
        data = {"source": "editor", "operation": "nova.project.ui.export", "outcome": "partial",
                "trace": operation, "receipt": operation}
        self.stamp -= 10
        self.report("workflow", data | {"stage": "execute"})  # 旧版不含具体原因。
        for _ in range(2):
            self.stamp += 1
            pending = self.report("workflow", data | {"stage": "verify", "reason": "compile-pending"})
        self.report("workflow", data | {"stage": "verify", "outcome": "success", "receipt": uuid.uuid4().hex})
        # 同秒先后顺序也未核实。
        passed = self.report("workflow", data | {"stage": "verify", "outcome": "success"})
        self.report("workflow", data | {"source": "codex", "stage": "execute", "outcome": "failed",
                                       "reason": "mcp-tool-error"})
        summary = self.download()[0].split("<!-- section: metadata -->")[0]
        for expected in ("| UI 导出 | 0 | 0 | 0 | 1 |", "编译尚未完成", pending["id"], passed["id"],
                         "工具调用在宿主侧返回失败", "是否进入网关或 Editor"):
            self.assertIn(expected, summary)
        self.stamp += 1
        self.report("workflow", data | {"stage": "verify", "outcome": "success"})
        summary = self.download()[0].split("<!-- section: metadata -->")[0]
        self.assertIn("| UI 导出 | 1 | 0 | 0 | 0 |", summary)
        self.assertNotIn("编译尚未完成", summary)
        envelope = {"id": uuid.uuid4().hex, "workspace": self.workspace, "version": 1, "observed_at": self.stamp,
                    "kind": "workflow"}
        for stage, reason in (("execute", "compile-failed"), ("verify", "execute-exception"), ("verify", "free-text")):
            with self.subTest(stage=stage, reason=reason), self.assertRaises(InvalidInput):
                validate_event(envelope | {"data": data | {"framework": "1.0.0", "stage": stage, "reason": reason}})

    def test_conclusions_and_detail_share_one_read_snapshot(self):
        original = diagnostic_export.read_project_diagnostics

        def after_snapshot(db, project, stamp, **kwargs):
            self.report("task", {"unity": "6000.4"})
            return original(db, project, stamp, **kwargs)

        with patch("diagnostic_export.read_project_diagnostics", side_effect=after_snapshot):
            first, sections, _ = self.download()
        self.assertIn("近期实施情况未知", first)
        self.assertEqual(sections["reports"], [])
        _, following, _ = self.download()
        self.assertEqual(len(following["reports"]), 1)

    def test_partial_summary_links_execution_evidence_and_requires_matching_codex_trace(self):
        self.stamp -= 10
        receipt, trace = uuid.uuid4().hex, uuid.uuid4().hex
        action = "nova.project.ui.export"
        usage = {"operation": action, "module": "ui", "entry": "action", "action_operation": receipt}
        first = self.report("usage", usage | {"source": "codex", "outcome": "success"})
        workflow = {"operation": action, "receipt": receipt, "trace": trace, "source": "codex"}
        self.report("workflow", workflow | {"stage": "verify", "outcome": "success"})  # 早于执行。
        self.stamp += 1
        actual = self.report("usage", usage | {"source": "editor", "outcome": "partial"})
        self.report("workflow", workflow | {"stage": "execute", "outcome": "executed"})
        self.report("workflow", workflow | {"stage": "verify", "outcome": "success", "trace": uuid.uuid4().hex})
        summary = self.download()[0].split("## 近 30 天使用分析")[0]
        self.assertIn("| UI 导出 | 0 | 0 | 1 | 0 |", summary)
        self.assertIn(actual["id"], summary)
        self.assertNotIn(first["id"], summary)
        self.report("workflow", workflow | {"stage": "verify", "outcome": "success"})
        self.assertIn("| UI 导出 | 1 | 0 | 0 | 0 |", self.download()[0])

    def test_generated_actions_count_partial_usage_once_and_require_same_operation_for_recovery(self):
        # 同一标识也不可跨 Action、工作区或版本认定恢复。
        ref = uuid.uuid4().hex
        self.stamp -= 10
        def usage(action, operation):
            self.report("usage", {"module": action.split(".")[2], "operation": action, "entry": "action",
                                  "source": "editor", "action_operation": operation, "outcome": "partial"})

        def workflow(action, stage, outcome, reason=None):
            data = {"source": "editor", "trace": ref, "receipt": ref, "stage": stage,
                    "operation": action, "outcome": outcome}
            self.report("workflow", data | ({"reason": reason} if reason else {}))

        loc = "nova.project.localization.export"
        tracks = "nova.project.tracks.generate-registry"
        hotfix = "nova.project.hotfix.refresh-game-dlls"
        usage(loc, ref)
        usage(loc, uuid.uuid4().hex)  # 旧报告仅留执行状态。
        usage(tracks, ref)
        self.stamp += 1
        workflow(loc, "execute", "partial", "verify-pending")
        workflow(tracks, "execute", "partial", "artifact-capture-failed")
        workflow(hotfix, "execute", "partial", "backup-mismatch")
        workflow("nova.project.sound.export", "verify", "partial", "type-mismatch")
        self.stamp += 1
        workflow(loc, "verify", "partial", "compile-pending")
        workflow(loc, "verify", "partial", "compile-pending")
        workflow(hotfix, "verify", "partial", "asset-import-pending")
        self.stamp += 1
        workflow(loc, "verify", "success")
        summary = self.download()[0].split("<!-- section: metadata -->")[0]
        self.assertEqual(summary.count("| 已通过复核 | 复核未通过 | 缺少复核 | 同秒结果冲突 |"), 1)
        for row in ("| 本地化导出 | 1 | 0 | 1 | 0 |", "| Tracks 注册表生成 | 0 | 0 | 1 | 0 |",
                    "| 业务热更 DLL 刷新 | 0 | 1 | 0 | 0 |", "| 声音导出 | 0 | 1 | 0 | 0 |"):
            self.assertEqual(summary.count(row), 1)
        for cause in ("本地化导出 · 仅有部分完成记录", "Tracks 注册表生成 · 执行时写入后未能采集产物依据",
                      "业务热更 DLL 刷新 · 复核时等待完成资源导入", "声音导出 · 复核时生成类型与预期不符"):
            self.assertIn(cause, summary)
        self.assertLess(summary.index("曾返回部分完成的生成与导出"), summary.index("近 30 天使用分析"))
        self.assertLess(summary.index("自然语言任务和自动化执行"), summary.index("<summary>查看使用统计详情和完整排行</summary>"))

    def test_consumer_queue_to_downloaded_offline_skill(self):
        agent = fixtures.agent
        root, folder = self.service.fixture_project()
        with agent.ledger(folder) as db:
            project, _ = agent.automatic_credentials(root, db)
            for event in ("UserPromptSubmit", "Stop"):
                agent.handle_hook(root, db, self.service.event(event, prompt="fixture-private-text"))
            runtime = agent.snapshot_codex_runtime(db, "0.7.13", agent.now())
            self.assertEqual(set(runtime["callbacks"]), {"user_prompt_submit", "stop"})
            self.assertGreater(runtime["queue"]["pending"], 0)
            agent.editor_event(root, db, {"event": "snapshot", "framework": "0.7.13", "unity": "6000.4.2f1",
                               "packages": [], "tools": {}, "point_in_time": True},
                               host_sample={"codex_runtime": runtime})
            ids = {row[0] for row in db.execute("SELECT id FROM outbox")}
        with patch.object(agent, "REPORT_SERVER", self.service.url):
            agent.work(root, folder, "", single=True)
        with agent.ledger(folder) as db:
            self.assertEqual({row[0] for row in db.execute("SELECT id FROM report_receipts")}, ids)
            self.assertFalse(agent.has_pending_reports(db))
        self.route = f"/api/maintainer/projects/{project['id']}/diagnostics.md"
        body, sections, _ = self.download()
        self.assertNotIn("fixture-private-text", body)
        self.assertEqual({row["id"] for row in sections["reports"]}, ids)
        attachment = self.service.base / "诊断.md"
        attachment.write_text(body, encoding="utf-8")
        reader = Path(__file__).resolve().parents[2] / ".agents/skills/nova-issues-analyze/scripts/inspect_report.py"
        output = subprocess.check_output([sys.executable, "-B", str(reader), str(attachment), "--kind", "snapshot"])
        result = json.loads(output)
        self.assertEqual(result["matched_rows"], 1)
        self.assertEqual(result["samples"][0]["row"]["data"]["codex_runtime"], runtime)
        # 采样时尚待发送的那一条开始记录，下载时可能已由同一服务接收。
        prompt = sections["workspaces"][0]["last_snapshot"]["prompt"]
        self.assertEqual(prompt["state"], "pending")
        self.assertEqual(sections["workspaces"][0]["last_snapshot"]["pending_prompts"], {"waiting": 1})
        started = next(row for row in sections["reports"] if row["id"] == prompt["report_id"])
        self.assertEqual((started["data"]["stage"], started["data"]["trace"], started["received_at"]),
                         ("started", prompt["trace"], prompt["server_received_at"]))
        self.assertIn("维护台已收到与该次请求相符的开始记录", body)

    def test_prompt_snapshot_never_borrows_another_workspaces_start(self):
        base = {"unity": "6000.4", "point_in_time": True, "packages": [], "tools": {}, "coverage": {}}
        started = self.report("workflow", {"source": "codex", "stage": "started", "reason": "prompt-matched",
                                           "trace": uuid.uuid4().hex, "operation": "nova-task", "outcome": "observed"})
        self.workspace = uuid.uuid4().hex
        sample = {"state": "retrying", "trace": started["data"]["trace"], "report_id": started["id"],
                  "observed_at": self.stamp, "error": "http-403"}
        self.report("snapshot", base | {"codex_runtime": {"prompt_delivery": sample, "pending_prompts": {"http-403": 3}},
                                       "codex_hook_review": "unknown",
                                       "codex_hook_evidence": {"review": "timeout_hooks_list"}})
        body, sections, _ = self.download()
        snapshot = next(r["last_snapshot"] for r in sections["workspaces"] if r["workspace"] == self.workspace)
        self.assertEqual(snapshot["prompt"], sample)
        self.assertIn("读取宿主钩子列表时超时", body)
        self.assertIn("该条开始记录正在重试", body)
        self.assertIn("该快照中共 3 条", body)

    def test_legacy_offline_usage_matches_embedded_analysis_including_archived_history(self):
        action = {"module": "config", "operation": "nova.project.config.export-runtime",
                  "source": "codex", "entry": "action", "outcome": "success", "action_operation": uuid.uuid4().hex}
        self.report("usage", action, age=40, legacy=True)
        self.assertEqual(archive_batch(self.service.database, self.stamp), 1)
        self.report("usage", dict(action, action_operation=uuid.uuid4().hex), legacy=True)
        self.report("implementation", {"unity": "6000.4", "stage": "editor-module", "step": "sound",
                                       "outcome": "success", "calls": 3,
                                       "call_times": [self.stamp - 1, self.stamp, self.stamp]}, legacy=True)
        _, sections, _ = self.download()
        metadata = sections["metadata"][0]
        del metadata["usage_counter_since"]
        attachment = self.service.base / "old-format.md"
        # 复建原有 v1 附件的章节及结束清单。旧客户端只有逐次证据和长期归档汇总。
        for name in ("usage_counters", "usage_action_evidence"):
            self.assertEqual(sections.pop(name), [])
            del sections["counts"][0][name]
        lines = ["# Nova Issues 项目实施诊断\n", "<!-- nova-issues-diagnostics/v1 -->\n"]
        for name, records in sections.items():
            lines.extend([f"<!-- section: {name} -->\n", "```jsonl\n"])
            lines.extend(json.dumps(record) + "\n" for record in records)
            lines.append("```\n")
        lines.append("<!-- end nova-issues-diagnostics/v1 -->\n")
        index = lines.index("<!-- section: metadata -->\n") + 2
        lines[index] = json.dumps({k: v for k, v in metadata.items() if k not in ("usage_analysis", "automation")}) + "\n"
        attachment.write_text("".join(lines), encoding="utf-8")
        reader = Path(__file__).resolve().parents[2] / ".agents/skills/nova-issues-analyze/scripts/inspect_report.py"
        old = json.loads(subprocess.check_output([sys.executable, "-B", str(reader), str(attachment), "--usage"]))
        self.assertEqual((old["format"], old["analysis_source"]), ("nova-issues-diagnostics/v1", "replayed"))
        for field in ("usage_analysis", "automation"):
            self.assertEqual(old[field], metadata[field])
        # 同一时间窗的旧附件已经有当时的服务端统计，只重算缺少最终复核的自动化部分。
        earlier = dict(metadata, usage_analysis=metadata["usage_analysis"] | {"original_catalog": "fixture"},
                       automation={k: v for k, v in metadata["automation"].items() if k != "action_verification"})
        lines[index] = json.dumps(earlier) + "\n"
        attachment.write_text("".join(lines), encoding="utf-8")
        result = json.loads(subprocess.check_output([sys.executable, "-B", str(reader), str(attachment), "--usage"]))
        self.assertEqual(result["usage_analysis"], earlier["usage_analysis"])
        self.assertEqual(result["automation"], metadata["automation"])
