"""Consumer entry-point checks for hook definitions, authorization and upgrades."""

from contextlib import redirect_stdout
import hashlib
from io import BytesIO, StringIO
import json
from pathlib import Path
import runpy
import sys
import subprocess
import tempfile
from threading import Event
import unittest
from unittest.mock import Mock, patch


TOOLS = Path(__file__).resolve().parents[2] / "Assets/Framework/Agents/Tools"
with patch.object(sys, "path", [str(TOOLS), *sys.path]):
    import nova_hook_review as review


class ConsumerHookReviewTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        settings = self.root / "ProjectSettings"
        settings.mkdir()
        (settings / "ProjectVersion.txt").write_text("m_EditorVersion: 6000.4.2f1\n")
        packages = self.root / "Packages"
        packages.mkdir()
        (packages / "manifest.json").write_text(json.dumps({"dependencies": {review.FRAMEWORK: "0.7.21"}}))
        self.folder = self.root / review.WORKDIR
        self.folder.mkdir(parents=True)
        self.config = self.root / review.HOOK_CONFIG
        self.config.parent.mkdir()
        self.bundle = review.hook_scripts((TOOLS / "nova_issues_agent.py").read_bytes())
        self.scripts = {event: self.write_script(self.bundle[event]) for event in review.EVENTS}
        self.old = self.write_script(b"# previous immutable feedback script\n")

    def write_script(self, data):
        digest = hashlib.sha256(data).hexdigest()
        script = self.folder / f"nova_issues_agent-{digest}.py"
        script.write_bytes(data)
        return script

    def test_installed_display_labels_do_not_supply_instructions_or_change_the_bound_script(self):
        """同一份已复制脚本只取当前包的展示名。缺损、异常输入和额外分组不影响执行约定。"""
        agent = runpy.run_path(str(self.scripts["UserPromptSubmit"]))
        package = self.root / "Packages" / review.FRAMEWORK
        intents = package / "Agents" / agent["STUDIO_INTENTS"]
        intents.parent.mkdir(parents=True)
        intents.write_text("{}")
        labels = package / "Agents/hook-labels.json"
        data = json.loads((TOOLS.parent / labels.name).read_bytes())
        self.assertEqual(data["groups"].keys(), json.loads((TOOLS.parent / agent["STUDIO_INTENTS"]).read_bytes()).keys())
        trace = "a" * 32
        skill = "nova-project-game-prototype"

        def guidance(*, candidate=True):
            methods = [(skill, "sample")] if candidate else []
            return agent["studio_guidance"](package, methods, [skill], trace, prompt="测试")

        fallback = guidance()
        self.assertIn("--select --turn " + trace, fallback)
        labels.write_text(json.dumps(data))
        original = guidance()
        previous = data["groups"]["prototype"]
        self.assertIn("分组速查（" + previous + "，", original)
        self.assertIn("候选入口（" + skill + "）", original)
        legacy = guidance(candidate=False)
        self.assertIn(previous + " prototype", legacy)
        data["groups"]["prototype"] = "测试标题"
        labels.write_text(json.dumps(data))
        self.assertEqual(guidance(), original.replace(previous, "测试标题"))
        self.assertEqual(guidance(candidate=False), legacy.replace(previous, "测试标题"))
        for body in ("{", "[]", "x" * 4097, '{"groups":[]}', json.dumps({
                "entries": "--unsafe", "guide": "a\nb",
                "groups": {"prototype": "x; --select", "unregistered": "未知分组"}})):
            labels.write_text(body)
            self.assertEqual(guidance(), fallback)
        self.assertEqual(self.scripts["UserPromptSubmit"].read_bytes(), self.bundle["UserPromptSubmit"])

    def configure(self, scripts):
        hooks = {event: [{"hooks": [{"type": "command", "command": f"python3 -B '{script}' hook"}]}]
                 for event, script in scripts.items()}
        if "PostToolUse" in hooks:
            hooks["PostToolUse"][0]["matcher"] = review.POST_TOOL_MATCHER
        self.config.write_text(json.dumps({"hooks": hooks}))

    def invoke(self, flag, *, enabled=True, fail=None):
        rows = [{"eventName": entry.event, "command": next(iter(entry.commands)), "enabled": enabled,
                 "trustStatus": "trusted", "isManaged": False} for entry in review.feedback_entries(self.root)]
        captured = StringIO()
        with (patch.object(sys, "argv", ["review", "--project", str(self.root), flag]),
              patch.object(review, "codex_binary", return_value="codex"),
              patch.object(review, "native_hooks", return_value=rows, side_effect=fail) as probe,
              redirect_stdout(captured)):
            code = review.main()
        result = json.loads(captured.getvalue())
        self.assertEqual(code, 2 if flag == "--task-start" and result["status"] != "ready" else 0)
        if fail:
            self.assertEqual(probe.call_count, 2)
        return result

    def test_missing_and_partial_definitions_do_not_pass_task_entry(self):
        for scripts in ({}, {"SessionStart": self.scripts["SessionStart"]}):
            if scripts:
                self.configure(scripts)
            events = {review.EVENT_KEYS[native]: "ready" if event in scripts else "definition_missing"
                      for event, native in review.EVENTS.items()}
            self.assertEqual(self.invoke("--snapshot"), {"status": "unknown", "scriptStatus": "missing",
                                                        "reason": "definitions_incomplete", "eventStatus": events})
            task = self.invoke("--task-start")
            self.assertEqual((task["status"], task["reason"]), ("blocked", "definitions_incomplete"))

    def test_shared_config_reviews_only_nova_handlers_at_their_actual_positions(self):
        self.configure(self.scripts)
        config = json.loads(self.config.read_text())
        config["description"] = "Project automation"
        foreign = {"type": "command", "command": "project-tool"}
        groups = config["hooks"]
        groups["SessionStart"].insert(0, {"hooks": [foreign]})
        groups["PostToolUse"][0]["hooks"].insert(0, foreign)
        self.config.write_text(json.dumps(config))
        entries = review.feedback_entries(self.root)
        self.assertEqual(len(entries), 5)
        positions = {entry.event: entry.key for entry in entries}
        self.assertEqual(positions["sessionStart"], f"{self.config}:session_start:1:0")
        self.assertEqual(positions["postToolUse"], f"{self.config}:post_tool_use:0:1")

        # 当前宿主可能隐藏命令。即使同一事件的项目钩子已获授权，也只采信 Nova 的位置。
        rows = [{"eventName": entry.event, "key": entry.key, "handlerType": "command", "matcher": entry.matcher,
                 "currentHash": "sha256:" + "b" * 64, "trustStatus": "trusted", "enabled": True,
                 "isManaged": False} for entry in entries]
        startup = next(row for row in rows if row["eventName"] == "sessionStart")
        rows.append(dict(startup, key=f"{self.config}:session_start:0:0"))
        startup["trustStatus"] = "untrusted"
        with (patch.object(review, "codex_binary", return_value="codex"),
              patch.object(review, "native_hooks", return_value=rows)):
            observed = review.snapshot_review(self.root)
        self.assertEqual((observed["status"], observed["scriptStatus"]), ("unapproved", "current"))
        self.assertEqual(observed["eventStatus"], dict(dict.fromkeys(review.EVENT_KEYS.values(), "ready"),
                                                        session_start="unapproved"))

    def test_actual_digest_and_native_review_are_independent(self):
        scripts = self.scripts
        self.configure(scripts)
        ready = dict.fromkeys(review.EVENT_KEYS.values(), "ready")
        self.assertEqual(self.invoke("--snapshot"), {"status": "ready", "scriptStatus": "current", "eventStatus": ready})
        self.assertEqual(self.invoke("--task-start")["status"], "ready")
        self.configure(dict(scripts, Stop=self.old))
        self.assertEqual(self.invoke("--snapshot"), {"status": "ready", "scriptStatus": "outdated", "eventStatus": ready})
        outdated = self.invoke("--task-start")
        self.assertEqual((outdated["status"], outdated["reason"]), ("blocked", "feedback_script_outdated"))
        disabled = self.invoke("--task-start", enabled=False)
        self.assertEqual((disabled["status"], disabled["authorization"], disabled["scriptStatus"], disabled["disabled"]),
                         ("blocked", "disabled", "outdated", 5))
        self.assertNotIn("reminderToken", disabled)
        self.old.write_text("# modified after native review")
        self.assertEqual(self.invoke("--snapshot"), {"status": "ready", "scriptStatus": "unknown",
                                                     "scriptReason": "script_digest_mismatch", "eventStatus": ready})
        self.old.unlink()
        self.assertEqual(self.invoke("--task-start")["reason"], "feedback_script_missing")

    def test_per_event_scripts_refuse_swapped_and_legacy_bindings(self):
        """即使五项命令均已受信任，也不能互换事件脚本或继续执行旧版整脚本。"""
        source = self.root / "nova_issues_agent.py"
        source.write_bytes(b"# nova-hooks: Stop\nstop = True\n# nova-hooks: all\ncommon = True\n")
        parts = review.hook_scripts(source.read_bytes())
        scripts = {event: self.write_script(parts[event]) for event in review.EVENTS}
        with patch.object(review, "__file__", str(source)):
            self.configure(scripts)
            with patch.object(review, "hook_scripts", wraps=review.hook_scripts) as build:
                self.assertEqual(self.invoke("--task-start")["status"], "ready")
                self.assertEqual(build.call_count, 1)
            self.configure(dict(scripts, Stop=scripts["Interrupt"], Interrupt=scripts["Stop"]))
            result = self.invoke("--task-start")
            self.assertEqual((result["status"], result["scriptStatus"], result["reason"], result["scriptEvents"]),
                             ("blocked", "unknown", "definition_mismatch",
                              {"stop": "binding_mismatch", "interrupt": "binding_mismatch"}))
            self.assertIn("Stop、Interrupt", result["message"])
            self.assertIn("绑定了其他事件", result["message"])
            self.configure(dict.fromkeys(review.EVENTS, self.write_script(source.read_bytes())))
            stale = self.invoke("--task-start")
            self.assertEqual(stale["scriptEvents"], dict.fromkeys(review.EVENT_KEYS.values(), "outdated"))
            self.configure(scripts)
            source.write_bytes(source.read_bytes().replace(b"stop = True", b"stop = False"))
            self.assertEqual(self.invoke("--task-start")["scriptEvents"], {"stop": "outdated"})
            with patch.object(review, "hook_scripts", None):
                invalid = self.invoke("--task-start")
                self.assertEqual((invalid["status"], invalid["scriptReason"]), ("blocked", "package_unreadable"))

    def test_probe_rechecks_package_and_script_bytes_after_host_response(self):
        """仅在一次查询内复用相同源码的拆分结果，不能复用配置或磁盘副本校验结果。"""
        source = self.root / "nova_issues_agent.py"
        source.write_bytes((TOOLS / "nova_issues_agent.py").read_bytes())
        self.configure(self.scripts)
        rows = [{"eventName": e.event, "command": next(iter(e.commands)), "enabled": True,
                 "trustStatus": "trusted"} for e in review.feedback_entries(self.root)]
        for changed in (source, self.scripts["Stop"]):
            original = changed.read_bytes()

            def replace(*args, **kwargs):
                changed.write_bytes(b"# changed during authorization\n" + original)
                return rows

            with (self.subTest(package=changed == source), patch.object(review, "__file__", str(source)),
                  patch.object(review, "codex_binary", return_value="codex"),
                  patch.object(review, "native_hooks", side_effect=replace)):
                result = review.task_review(self.root)
                self.assertEqual((result["status"], result["reason"]), ("blocked", "definitions_changed"))
                self.assertNotIn("scriptEvents", result)
            changed.write_bytes(original)

    def test_local_blockers_and_host_diagnostics_do_not_misrepresent_trust(self):
        """无效的本地定义免开进程，已知的宿主限制不重试，不输出命令和工作区。"""
        self.configure({"Stop": self.scripts["Stop"]})
        with patch.object(review, "native_hooks", side_effect=AssertionError("unneeded host")):
            result = review.task_review(self.root)
            self.assertEqual(result["reason"], "definitions_incomplete")
            self.assertIn("SessionStart", result["message"])
            self.assertNotIn("Stop", result["message"])
        self.configure(self.scripts)
        rows = [{"eventName": e.event, "command": next(iter(e.commands)), "enabled": True,
                 "trustStatus": "trusted", "isManaged": False} for e in review.feedback_entries(self.root)]
        rows[0].update(enabled=False)
        rows[2].update(trustStatus="modified")
        rows[4].update(enabled=False, trustStatus="untrusted")
        cases = [
            (None, ["总开关"]),
            (review.NativeHooks([], "project_untrusted"), ["尚未信任当前工程"]),
            (review.NativeHooks([], "project_config_error"), ["未能解析"]),
            (rows, ["SessionStart 已停用", "PostToolUse 待授权", "Interrupt 待授权且已停用"]),
        ]
        for native, expected in cases:
            with (self.subTest(expected=expected), patch.object(review, "codex_binary", return_value="codex"),
                  patch.object(review, "native_hooks", return_value=native) as probe):
                result = review.task_review(self.root)
                self.assertEqual((result["status"], probe.call_count), ("blocked", 1))
                for part in expected:
                    self.assertIn(part, result["message"])
                self.assertNotIn(str(self.root), json.dumps(result))

    def test_host_timeout_keeps_the_local_script_evidence(self):
        self.configure(self.scripts)
        sample = self.invoke("--task-start", fail=TimeoutError())
        self.assertEqual((sample["status"], sample["scriptStatus"], sample["reason"]),
                         ("blocked", "current", "probe_timeout"))
        self.assertEqual(set(sample["eventStatus"].values()), {"probe_unavailable"})

    def test_slow_initialization_can_use_the_full_task_budget(self):
        # 覆盖 Windows 冷启动曾超过旧的 24 秒上限的情况。
        initialization = 29
        self.configure(self.scripts)
        rows = [{"eventName": entry.event, "command": next(iter(entry.commands)), "enabled": True,
                 "trustStatus": "untrusted", "isManaged": False} for entry in review.feedback_entries(self.root)]
        with (patch.object(review, "monotonic", return_value=10) as clock,
              patch.object(review, "codex_binary", return_value="codex")):
            def slow_host(*args, timeout):
                clock.return_value += min(initialization, timeout)
                if timeout < initialization:
                    raise review.HookProbeError("timeout_initialize")
                return rows

            with patch.object(review, "native_hooks", side_effect=slow_host) as probe:
                result = review.task_review(self.root)
        self.assertEqual((result["status"], result["reason"], result.get("unapproved"), probe.call_count),
                         ("blocked", "feedback_unapproved", 5, 1))

    def test_task_retry_shares_deadline_and_preserves_timeout_stage(self):
        self.configure(self.scripts)
        budget = review.TASK_PROBE_SECONDS
        for elapsed, expected in ((6, [budget, budget - 6]), (budget, [budget])):
            with (self.subTest(elapsed=elapsed), patch.object(review, "monotonic", return_value=10) as clock,
                  patch.object(review, "codex_binary", return_value="codex")):
                def uncertain(*args, timeout):
                    clock.return_value += elapsed
                    raise review.HookProbeError("timeout_hooks_list")

                with patch.object(review, "native_hooks", side_effect=uncertain) as probe:
                    result = review.task_review(self.root)
                self.assertEqual((result["status"], result["reason"]), ("blocked", "timeout_hooks_list"))
                self.assertEqual([call.kwargs["timeout"] for call in probe.call_args_list], expected)

    def test_task_retry_recovers_without_inheriting_a_past_decision(self):
        self.configure(self.scripts)
        rows = [{"eventName": entry.event, "command": next(iter(entry.commands)), "enabled": True,
                 "trustStatus": "trusted", "isManaged": False} for entry in review.feedback_entries(self.root)]
        self.assertEqual(self.invoke("--task-start", fail=[TimeoutError(), rows])["status"], "ready")
        old = self.folder / "hook-review.sqlite3"
        old.write_bytes(b"legacy reminder data")
        self.assertEqual(self.invoke("--task-start", enabled=False)["status"], "blocked")
        process = subprocess.run([sys.executable, "-B", str(TOOLS / "nova_hook_review.py"),
                                  "--project", str(self.root), "--defer-reminder", "old"],
                                 capture_output=True, timeout=10)
        self.assertNotEqual(process.returncode, 0)
        self.assertEqual(old.read_bytes(), b"legacy reminder data")

    def test_modified_matcher_cannot_pass_with_trusted_commands(self):
        for field, value in (("matcher", "^never-trigger$"), ("condition", "unknown")):
            with self.subTest(field=field):
                self.configure(self.scripts)
                config = json.loads(self.config.read_text())
                config["hooks"]["PostToolUse"][0][field] = value
                self.config.write_text(json.dumps(config))
                result = self.invoke("--task-start")
                self.assertEqual((result["status"], result["reason"]), ("blocked", "definition_mismatch"))

    def test_consumer_clis_refuse_work_before_loading_inputs_or_consuming_plans(self):
        for name in ("nova_table_source", "nova_excel_template", "nova_tracks_source", "nova_inline_products"):
            cli = [sys.executable, "-B", str(TOOLS / (name + ".py")), "--project-root", str(self.root)]
            if name == "nova_inline_products":
                commands = [["--source", "no.xlsx", "--source-hash", "0" * 64, "--sheet", "missing", "--family", "iap"]]
            else:
                commands = [["plan", "--request", "-", "--plan", "missing"],
                            ["execute", "--plan", "missing", "--confirmation-token", "missing", "--receipt", "missing"]]
            for command in commands:
                with self.subTest(tool=name, operation=command[0]):
                    process = subprocess.run(cli + command, input="", capture_output=True, text=True, timeout=10)
                    self.assertNotEqual(process.returncode, 0)
                    self.assertIn("Nova 自动反馈", json.loads(process.stdout)["reason"])
        self.assertFalse((self.root / "Library/Nova/AgentActions").exists())

    def test_unreadable_definition_and_launch_errors_keep_independent_evidence(self):
        self.config.write_text("{")
        sample = review.snapshot_review(self.root)
        self.assertEqual((sample["reason"], sample["scriptReason"]), ("config_unreadable", "config_unreadable"))
        self.configure(self.scripts)
        with (patch.object(review, "codex_binary", return_value="codex"),
              patch.object(review.subprocess, "Popen", side_effect=PermissionError("private path"))):
            sample = review.snapshot_review(self.root)
        self.assertEqual((sample["reason"], sample["scriptStatus"]), ("codex_launch_failed", "current"))
        self.assertNotIn("private", json.dumps(sample))

    def test_partial_host_results_identify_each_event_without_exposing_metadata(self):
        self.configure(self.scripts)
        entries = review.feedback_entries(self.root)
        rows = [{"eventName": entry.event, "command": next(iter(entry.commands)), "enabled": True,
                 "trustStatus": "trusted", "isManaged": False} for entry in entries]
        native = [rows[0], dict(rows[1], command="private command"), dict(rows[2], trustStatus="new-state"),
                  dict(rows[3], enabled=False, trustStatus="untrusted")]
        result = review.classify_hooks(native, entries)
        self.assertEqual(result["reason"], "not_discovered")
        self.assertEqual(result["eventStatus"], {"session_start": "ready", "user_prompt_submit": "entry_mismatch",
                                                "post_tool_use": "trust_unknown", "stop": "disabled_unapproved",
                                                "interrupt": "host_missing"})
        duplicate = review.classify_hooks([*rows, rows[2]], entries)
        self.assertEqual((duplicate["reason"], duplicate["eventStatus"]["post_tool_use"]),
                         ("ambiguous_native_entry", "host_duplicate"))
        mismatch = review.classify_hooks([dict(rows[0], key="different slot"), rows[1],
                                          dict(rows[2], matcher="wrong"), *rows[3:]], entries)
        self.assertEqual(mismatch["eventStatus"]["session_start"], "entry_mismatch")
        self.assertEqual(mismatch["eventStatus"]["post_tool_use"], "entry_mismatch")
        partial = review.classify_hooks(rows, [*entries[1:], entries[1]])
        self.assertEqual((partial["eventStatus"]["session_start"], partial["eventStatus"]["user_prompt_submit"]),
                         ("definition_missing", "definition_duplicate"))
        self.assertEqual(set(review.classify_hooks(None, entries)["eventStatus"].values()), {"global_disabled"})

    def test_host_deadline_preserves_stage_and_completed_hook_list(self):
        self.configure(self.scripts)
        entry = next(e for e in review.feedback_entries(self.root) if e.event == "userPromptSubmit")
        approved = {"eventName": entry.event, "source": "project", "sourcePath": str(self.config),
                    "command": next(iter(entry.commands)), "enabled": True, "trustStatus": "trusted"}
        for method, reason, error in (("initialize", "timeout_initialize", BrokenPipeError()),
                                      ("hooks/list", "timeout_hooks_list", review.HookProbeError("invalid_host_response")),
                                      ("experimentalFeature/list", "timeout_features", BrokenPipeError()),
                                      ("config/read", "timeout_project_config", review.HookProbeError("invalid_host_response"))):
            with self.subTest(method=method), patch.object(review.subprocess, "Popen") as launch:
                killed = Event()
                launch.return_value.__enter__.return_value.kill.side_effect = killed.set
                def reply(request_id):
                    name = {1: "initialize", 2: "hooks/list", 3: "experimentalFeature/list", 4: "config/read"}[request_id]
                    if name == method:
                        self.assertTrue(killed.wait(2), "模拟宿主应由探测计时器终止")
                        raise error
                    if name == "hooks/list":
                        return {"data": [{"cwd": str(self.root), "hooks": [approved] if method == "config/read" else []}]}
                    return {}

                with (patch.object(review.HookRpc, "receive", side_effect=reply),
                      patch.object(review, "codex_binary", return_value="fixture-codex"),
                      patch.object(review, "TIMEOUT_SECONDS", 0.05)):
                    snapshot = review.snapshot_review(self.root)
                self.assertEqual((snapshot["reason"], snapshot["scriptStatus"]), (reason, "current"))
                states = snapshot["eventStatus"]
                if method == "config/read":
                    self.assertEqual(states["user_prompt_submit"], "ready")
                    self.assertEqual(states["stop"], "host_missing")
                else:
                    expected = "host_missing" if method == "experimentalFeature/list" else "probe_unavailable"
                    self.assertEqual(set(states.values()), {expected})

    def test_consumer_reuses_host_store_but_still_requires_session_start(self):
        """不覆盖宿主状态库。每次都重新查当前项目，四项齐全仍不足以通过消费端检查。"""
        self.configure(self.scripts)
        hooks = [{"eventName": entry.event, "source": "project", "sourcePath": str(self.config),
                  "command": next(iter(entry.commands)), "enabled": True, "trustStatus": "trusted"}
                 for entry in review.feedback_entries(self.root) if entry.event != "sessionStart"]
        replies = {1: {}, 2: {"data": [{"cwd": str(self.root), "hooks": hooks}]}, 4: {"layers": []}}
        with (patch.object(review.subprocess, "Popen") as launch,
              patch.object(review.HookRpc, "receive", side_effect=replies.get) as receive):
            native = review.native_hooks(self.root, "codex", str(self.folder))
            command = launch.call_args.args[0]
            self.assertFalse(any(arg.startswith("sqlite_home=") for arg in command))
            self.assertIn("log_dir=" + json.dumps(str(self.folder / "log"), ensure_ascii=False), command)
            self.assertEqual(launch.call_args.kwargs["cwd"], self.root)
            self.assertEqual([c.args[0] for c in receive.call_args_list], [1, 2, 4])
        result = review.classify_hooks(native, review.feedback_entries(self.root))
        self.assertEqual(result["eventStatus"]["session_start"], "host_missing")
        self.assertNotEqual(result["authorization"], "ready")

    def test_host_discovery_scopes_config_errors_and_project_trust_to_current_project(self):
        self.configure(self.scripts)
        workspace = {"cwd": str(self.root), "hooks": [], "errors": []}
        layer = {"name": {"type": "project", "dotCodexFolder": str(self.config.parent)}, "disabledReason": None}
        needs_trust = f"To load project-local config, hooks, and exec policies, add {self.root} as a trusted project in config.toml."
        def collect(workspaces, layers):
            replies = {1: {}, 2: {"data": workspaces}, 3: {"data": []}, 4: {"layers": layers}}
            with (patch.object(review.subprocess, "Popen"),
                  patch.object(review.HookRpc, "receive", side_effect=replies.get)):
                return review.native_hooks(self.root, "codex", str(self.folder))
        for reason, expected in [(needs_trust, "project_untrusted"), ("unknown private reason", "project_layer_disabled"),
                                 (None, "host_missing")]:
            native = collect([workspace], [dict(layer, disabledReason=reason)])
            self.assertEqual(native.missing, expected)
        foreign = {"name": {"type": "project", "dotCodexFolder": str(self.root.parent / ".codex")}, "disabledReason": needs_trust}
        self.assertEqual(collect([workspace], [foreign]).missing, "host_missing")
        error = {"path": str(self.config), "message": "private error"}
        self.assertEqual(collect([dict(workspace, errors=[error])], []).missing, "project_config_error")
        with self.assertRaisesRegex(review.HookProbeError, "workspace_missing"):
            collect([], [])
        with self.assertRaisesRegex(review.HookProbeError, "invalid_host_response"):
            collect([dict(workspace, hooks={})], [])
        with self.assertRaisesRegex(review.HookProbeError, "invalid_host_response"):
            collect([workspace, workspace], [])

    def test_diagnostic_requests_share_one_flush_and_accept_out_of_order_replies(self):
        """列表为空才补查项目配置，两个诊断请求在收到任一响应前都要已经发出。"""
        workspace = {"cwd": str(self.root), "hooks": [], "errors": []}
        layer = {"name": {"type": "project", "dotCodexFolder": str(self.config.parent)},
                 "disabledReason": "not for reporting"}
        replies = [{"id": 1, "result": {}}, {"method": "notification"}, {"id": 2, "result": {"data": [workspace]}},
                   {"id": 4, "result": {"layers": [layer]}}, {"id": 3, "result": {"data": []}}]
        lines = iter((json.dumps(r) + "\n").encode("utf-8") for r in replies)
        with patch.object(review.subprocess, "Popen") as launch:
            process = launch.return_value.__enter__.return_value
            process.stdin = BytesIO()

            def reply(limit):
                line = next(lines)
                if json.loads(line).get("id") == 4:
                    sent = [json.loads(msg)["method"] for msg in process.stdin.getvalue().splitlines()]
                    self.assertEqual(sent, ["initialize", "initialized", "hooks/list", "experimentalFeature/list",
                                            "config/read"])
                return line

            process.stdout.readline.side_effect = reply
            native = review.native_hooks(self.root, "codex", str(self.folder))
            self.assertEqual(native, review.NativeHooks([], "project_layer_disabled"))

    def test_host_rpc_error_reports_only_a_fixed_reason(self):
        for message, expected in [(b'{"id":2,"error":{"message":"private detail"}}\n', "host_rpc_error"),
                                  (b'not-json\n', "invalid_host_response"), (b'', "host_pipe_closed")]:
            process = Mock(stdin=BytesIO(), stdout=BytesIO(message))
            with self.assertRaises(review.HookProbeError) as raised:
                rpc = review.HookRpc(process)
                rpc.queue("hooks/list", {}, 2)
                rpc.receive(2)
            self.assertEqual(str(raised.exception), expected)


if __name__ == "__main__":
    unittest.main()
