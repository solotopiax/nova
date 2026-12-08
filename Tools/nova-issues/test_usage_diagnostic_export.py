"""从鉴权 HTTP 入口比较同一项目同一时间窗的使用分析和诊断下载。"""

import json
from pathlib import Path
import subprocess
import sys
import time
import unittest
from unittest.mock import patch
import uuid

from compact_usage import window_start
from test_diagnostic_export import attachment_sections
import test_nova_issues as fixtures


class UsageDiagnosticExportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.IssuesTest.setUpClass()

    def test_dashboard_counts_and_diagnostic_evidence_share_one_project_window(self):
        service = fixtures.IssuesTest()
        service.setUp()
        self.addCleanup(service.doCleanups)
        session = service.login()
        end = int(time.time()) - 10
        since = window_start(end, 30)
        work = uuid.uuid4().hex
        old = {"module": "table", "operation": "nova_table_source.query", "entry": "nova-cli", "source": "codex"}
        second_token = service.database.register("project-b", "其他项目", "QA")

        def ingest(kind, stamp, fields, workspace=work, project="project-a", token=None):
            event = {"version": 1, "id": uuid.uuid4().hex, "workspace": workspace,
                     "kind": kind, "observed_at": stamp, "data": {"framework": "0.7.20", "outcome": "success"} | fields}
            with patch("database.now", return_value=stamp):
                status, response, _ = service.ingest(event, project, token)
            self.assertEqual(status, 201, response)

        ingest("usage", since - 10, old)
        ingest("usage", end, {"module": "private", "operation": "other-project-secret"}, project="project-b", token=second_token)
        action = {"module": "sound", "operation": "nova.project.sound.export", "entry": "action",
                  "action_operation": uuid.uuid4().hex}
        ingest("usage", end - 2, action | {"source": "editor", "outcome": "partial"})
        ingest("usage", end - 1, action | {"source": "codex"})
        play = {"stage": "editor-module", "step": "asset", "unity": "6000.4.2f1"}
        ingest("implementation", end, play | {"calls": 3, "call_times": [since - 1, since, end]})
        ingest("implementation", end, play | {"step": "ui"}, uuid.uuid4().hex)
        ingest("usage", end, {"module": "table", "operation": "nova-project-export-tables", "source": "codex", "entry": "skill"})
        with patch("database.now", return_value=end), patch("diagnostic_export.now", return_value=end):
            dashboard = service.http("/api/maintainer/usage-analysis?project=project-a&days=30", headers=session)[1]
            status, body, _ = service.http("/api/maintainer/projects/project-a/diagnostics.md", headers=session)
        self.assertEqual(status, 200)
        usage = attachment_sections(body)["metadata"][0]["usage_analysis"]
        self.assertEqual({k: usage[k] for k in dashboard}, dashboard)
        self.assertEqual((usage["total"], usage["development_calls"], usage["play_calls"], usage["skill_calls"],
                          usage["unmeasured_play_reports"]), (4, 2, 2, 1, 1))
        self.assertEqual(usage["operation_highlights"], {"repeated_manual": [], "repeated_problems": [], "codex_results": []})
        entries = {row["id"]: (row["count"], row["history"]) for row in usage["dimensions"]["entry"]}
        self.assertEqual((entries["nova-cli"], entries["unity-mcp"]), ((0, 1), (0, 0)))
        matched = [row for row in usage["activity"] if row["entry"] == "action"]
        self.assertEqual([(row["workspace"], row["source"], row["outcome"], row["count"]) for row in matched],
                         [(work, "codex", "partial", 1)])
        self.assertEqual(sum(row["count"] for row in usage["activity"]), usage["total"])
        self.assertEqual({row["entry"]: row["count"] for row in usage["non_play_daily"]}, {"action": 1, "skill": 1})
        self.assertNotIn(b"other-project-secret", body)
        self.assertIn("仅其他时段有上报", body.decode())
        self.assertNotIn("gitlab_username", json.dumps(usage))
        # 离线改看 14 天时，使用汇总的次数和实际日界；仍能按原报告号找部分完成的依据。
        attachment = service.base / "汇总附件.md"
        attachment.write_bytes(body)
        reader = Path(__file__).resolve().parents[2] / ".agents/skills/nova-issues-analyze/scripts/inspect_report.py"

        def inspect(*options):
            return json.loads(subprocess.check_output([sys.executable, "-B", str(reader), str(attachment), *options]))

        replay = inspect("--usage", "--days", "14")
        with patch("database.now", return_value=end):
            expected = service.http("/api/maintainer/usage-analysis?project=project-a&days=14", headers=session)[1]
        self.assertEqual(replay["analysis_source"], "replayed")
        self.assertEqual({key: replay["usage_analysis"][key] for key in expected}, expected)
        partial = attachment_sections(body)["usage_action_evidence"][0]
        self.assertEqual(partial["operation_id"], action["action_operation"])
        evidence = inspect("--id", partial["report_id"])
        self.assertIn("usage_action_evidence", [sample["section"] for sample in evidence["samples"]])

    def test_highlights_follow_filters_and_count_operations_with_known_results(self):
        service = fixtures.IssuesTest()
        service.setUp()
        self.addCleanup(service.doCleanups)
        session = service.login()
        workspace = uuid.uuid4().hex
        action = "nova.project.table.export"
        manual = "editor.table.export-data"
        other_token = service.database.register("project-b", "项目乙", "QA")

        def ingest(operation, entry, source, outcome, *, project="project-a", token=None, **extra):
            data = {"module": "table", "operation": operation, "entry": entry, "source": source,
                    "outcome": outcome, "framework": "0.7.20", **extra}
            event = {"version": 1, "id": uuid.uuid4().hex, "workspace": workspace, "kind": "usage",
                     "observed_at": int(time.time()) - 1, "data": data}
            status, body, _ = service.ingest(event, project, token)
            self.assertEqual(status, 201, body)

        for _ in range(2):
            ingest(manual, "inspector", "editor", "success")
            ingest("nova-project-export-tables", "skill", "codex", "success")
        ingest(manual, "inspector", "editor", "success", project="project-b", token=other_token)
        receipt = uuid.uuid4().hex
        ingest(action, "action", "editor", "failed", action_operation=receipt)
        ingest(action, "action", "codex", "success", action_operation=receipt)
        ingest(action, "action", "editor", "blocked", driver="unknown")
        ingest(action, "action", "codex", "partial")

        def highlights(query):
            status, body, _ = service.http("/api/maintainer/usage-analysis?days=14" + query, headers=session)
            self.assertEqual(status, 200, body)
            return body["operation_highlights"]

        scope = {"project_id": "project-a", "module": "table"}
        expected_manual = scope | {"operation": manual, "success": 2, "failed": 0, "blocked": 0}
        expected_problem = scope | {"operation": action, "success": 0, "failed": 1, "blocked": 1}
        expected_codex = expected_problem | {"blocked": 0}
        expected = {"repeated_manual": [expected_manual], "repeated_problems": [expected_problem], "codex_results": [expected_codex]}
        self.assertEqual(highlights(""), expected)
        self.assertEqual(highlights("&source=codex&outcome=failed&match=exact"),
                         {"repeated_manual": [], "repeated_problems": [], "codex_results": [expected_codex]})

        status, body, _ = service.http("/api/maintainer/projects/project-a/diagnostics.md", headers=session)
        self.assertEqual(status, 200)
        lines = body.decode().splitlines(keepends=True)
        index = lines.index("<!-- section: metadata -->\n") + 2
        metadata = json.loads(lines[index])
        del metadata["usage_analysis"]["operation_highlights"]
        lines[index] = json.dumps(metadata) + "\n"
        attachment = service.base / "old-analysis.md"
        attachment.write_text("".join(lines), encoding="utf-8")
        reader = Path(__file__).resolve().parents[2] / ".agents/skills/nova-issues-analyze/scripts/inspect_report.py"
        analyzed = json.loads(subprocess.check_output([sys.executable, "-B", str(reader), str(attachment), "--usage"]))
        self.assertEqual(analyzed["usage_analysis"], metadata["usage_analysis"] | {"operation_highlights": expected})
