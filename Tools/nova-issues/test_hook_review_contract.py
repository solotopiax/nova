"""Consumer entry-point checks for hook definitions, authorization and upgrades."""

from contextlib import redirect_stderr, redirect_stdout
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

    def invoke(self, flag, *options, enabled=True, fail=None):
        rows = [{"eventName": entry.event, "command": next(iter(entry.commands)), "enabled": enabled,
                 "trustStatus": "trusted", "isManaged": False} for entry in review.feedback_entries(self.root)]
        captured = StringIO()
        with (patch.object(sys, "argv", ["review", "--project", str(self.root), flag, *options]),
              patch.object(Path, "cwd", return_value=self.root),
              patch.object(review, "codex_binary", return_value="codex"),
              patch.object(review, "native_hooks", return_value=rows, side_effect=fail) as probe,
              redirect_stdout(captured)):
            code = review.main()
        first, _, body = captured.getvalue().partition("\n")
        result = json.loads(first)
        self.assertEqual(code, 2 if flag == "--task-start" and result["status"] != "ready" else 0)
        if fail:
            self.assertEqual(probe.call_count, 2)
        if options:
            return result, body
        self.assertFalse(body)
        return result

    def test_task_start_stops_before_probing_another_unity_project(self):
        """相邻或嵌套工程都不能借用目标项目的任务结果。诊断单独按指定项目运行。"""
        self.configure(self.scripts)
        with tempfile.TemporaryDirectory() as other:
            sibling = Path(other).resolve()
            nested = self.root / "Assets/Other"
            for workspace in (sibling, nested):
                (workspace / "ProjectSettings").mkdir(parents=True)
                (workspace / "ProjectSettings/ProjectVersion.txt").touch()
                (workspace / "Assets").mkdir()
            for selected in (False, True):
                if selected:
                    self.prepare_selection()
                for cwd in (sibling, sibling / "Assets", nested, nested / "Assets"):
                    output = StringIO()
                    args = ["review", "--project", str(self.root), "--task-start", "--menu", "qa-testing", "--with-basics"]
                    with (self.subTest(cwd=cwd, selected=selected), patch.object(Path, "cwd", return_value=cwd),
                          patch.object(sys, "argv", args), patch.object(review, "task_review", return_value={"status": "ready"}) as probe,
                          patch.object(review, "task_menu") as legacy, redirect_stdout(output)):
                        self.assertEqual(review.main(), 2)
                        probe.assert_not_called()
                        legacy.assert_not_called()
                        record = output.getvalue()
                        result = json.loads(record)
                        self.assertEqual((result["status"], result["authorization"], result["reason"]),
                                         ("blocked", "unknown", "workspace_mismatch"))
                        self.assertNotIn("skillDiscovery", result)
                        self.assertNotIn(str(self.root), record)
                        self.assertNotIn(str(sibling), record)
            with (patch.object(Path, "cwd", return_value=sibling),
                  patch.object(review, "observe", return_value={"status": "ready", "scriptStatus": "current"}) as probe):
                self.assertEqual(review.review(self.root)["status"], "ready")
                probe.assert_called_once_with(self.root, with_script_identity=True)
            for cwd in (self.root, self.root / "Assets", self.root.parent):
                with (self.subTest(cwd=cwd), patch.object(Path, "cwd", return_value=cwd),
                      patch.object(review, "task_review", return_value={"status": "ready"}) as probe):
                    self.assertEqual(review.review(self.root, task_start=True)["status"], "ready")
                    probe.assert_called_once_with(self.root, with_discovery=True)

    def test_incomplete_nested_project_is_not_a_normal_subdirectory(self):
        nested = self.root / "Sub"
        nested.mkdir()
        for marker in ("Packages/manifest.json", ".agents/nova-skills.lock.json",
                       ".agents/nova-skills.transaction.json", ".agents/.nova-skills-staging"):
            path = nested / marker
            path.parent.mkdir(exist_ok=True)
            path.touch()
            with (self.subTest(marker=marker), patch.object(Path, "cwd", return_value=nested),
                  patch.object(review, "task_review", return_value={"status": "ready"}) as probe):
                result = review.review(self.root, task_start=True)
                self.assertEqual(result.get("reason"), "workspace_mismatch")
                with patch.object(Path, "cwd", return_value=self.root):
                    self.assertEqual(review.review(nested, task_start=True).get("reason"), "workspace_mismatch")
                probe.assert_not_called()
            path.unlink()

    def test_task_menu_waits_for_all_five_and_reads_only_the_current_package(self):
        self.configure(self.scripts)
        package = self.root / "Packages" / review.FRAMEWORK
        name = "Agents/Tools/nova_hook_review.py"
        directory = "Agents/Skills/nova-project-development/"
        script = directory + "scripts/find-studio.py"
        for item in (name, "Agents/Tools/nova_issues_agent.py", script,
                     directory + "references/studio-workflows.md", directory + "references/studio-intents.json",
                     "Docs/START_HERE.md", "Docs/Onboarding/DEVELOPMENT_CONSTRAINTS.md"):
            (package / item).parent.mkdir(parents=True, exist_ok=True)
            (package / item).write_bytes((TOOLS.parents[1] / item).read_bytes())
        metadata = package / "package.json"
        metadata.write_text(json.dumps({"name": review.FRAMEWORK, "version": "0.7.21"}))
        args = ("--menu", "qa-testing", "playtest-ux", "--with-basics")
        expected = subprocess.run([sys.executable, "-B", str(package / script), *args],
                                  cwd=self.root, capture_output=True, encoding="utf-8", check=True).stdout
        with patch.object(review, "__file__", str(package / name)):
            plain = self.invoke("--task-start")
            receipt, body = self.invoke("--task-start", *args)
            self.assertEqual(receipt, plain)
            self.assertEqual(body, expected)
            self.assertIn("qa-plan  ", body)
            self.assertNotIn("balance-check  ", body)
            self.assertFalse((self.folder / "agent.sqlite3").exists())
            with patch.object(review, "task_menu") as menu:
                for kwargs in (dict(enabled=False), dict(fail=TimeoutError())):
                    receipt, body = self.invoke("--task-start", *args, **kwargs)
                    self.assertEqual((receipt["status"], body), ("blocked", ""))
                self.configure(dict(self.scripts, Stop=self.old))
                receipt, body = self.invoke("--task-start", *args)
                self.assertEqual((receipt["scriptStatus"], body), ("outdated", ""))
                self.configure(self.scripts)
                menu.assert_not_called()
            (package / "Docs/START_HERE.md").unlink()
            receipt, body = self.invoke("--task-start", *args)
            self.assertEqual(receipt, plain)
            self.assertIn("制作速查不可用", body)
            self.assertNotIn("qa-plan", body)
            metadata.unlink()
            with patch.object(subprocess, "run") as launch:
                self.assertIsNone(review.task_menu(self.root, []))
                launch.assert_not_called()

    def test_task_menu_rejects_other_modes_or_unrelated_options(self):
        for args in (["--snapshot", "--menu", "--with-basics"], ["--menu", "--with-basics"],
                     ["--task-start", "--menu"], ["--task-start", "--with-basics"],
                     ["--task-start", "--menu", "../other", "--with-basics"],
                     ["--task-start", "--menu", "--select", "--with-basics"]):
            with (self.subTest(args=args), patch.object(sys, "argv", ["review", "--project", str(self.root), *args]),
                  redirect_stderr(StringIO()), patch.object(review, "review") as check, self.assertRaises(SystemExit)):
                review.main()
            check.assert_not_called()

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

    def test_event_impact_keeps_independent_monitor_outside_the_five_required_scripts(self):
        """重复生成与换行不产生额外变更。公用段会影响全部脚本，独立统计不改变任务授权。"""
        source = self.root / "nova_issues_agent.py"
        original = (TOOLS / source.name).read_bytes()
        self.configure(self.scripts)
        config = json.loads(self.config.read_bytes())
        optional = self.write_script(self.bundle["UnityMcp"])
        config["hooks"]["PostToolUse"].append({"hooks": [
            {"type": "command", "command": f"python3 -B '{optional}' mcp-usage"}]})
        self.config.write_text(json.dumps(config))
        initial = self.config.read_bytes()
        self.assertEqual(len(review.feedback_entries(self.root)), 5)
        cases = [(original, set()), (original.replace(b"\n", b"\r\n"), set())]
        for scope in (*review.EVENTS, "UnityMcp", "cli", "all"):
            change = f"# nova-hooks: {scope}\n# fixture\n# nova-hooks: all\n".encode()
            affected = set(self.bundle) if scope == "all" else set() if scope == "cli" else {scope}
            cases.append((change + original, affected))
        with patch.object(review, "__file__", str(source)):
            for data, changed in cases:
                with self.subTest(affected=sorted(changed)):
                    source.write_bytes(data)
                    current = review.hook_scripts(data)
                    self.assertEqual({name for name in current if current[name] != self.bundle[name]}, changed)
                    expected = {key: "outdated" for key, name in review.EVENT_LABELS.items() if name in changed}
                    result = self.invoke("--task-start")
                    self.assertEqual(result.get("scriptEvents", {}), expected)
                    self.assertEqual(result["status"], "blocked" if expected else "ready")
                    self.assertEqual(result["authorization"], "ready")
                    self.assertEqual(self.config.read_bytes(), initial)

    def test_grouped_script_diagnostics_preserve_every_problem_without_changing_authorization(self):
        """同时缺失、过期和内容不符时，逐项反馈给操作人。快照协议保持原状。"""
        self.configure(dict(self.scripts, Stop=self.old))
        self.scripts["Interrupt"].unlink()
        self.scripts["PostToolUse"].write_text("# changed by fixture")
        result = self.invoke("--task-start")
        self.assertEqual((result["status"], result["authorization"], result["scriptStatus"]),
                         ("blocked", "ready", "unknown"))
        self.assertEqual(result["scriptEvents"], {"post_tool_use": "script_digest_mismatch",
                                                  "stop": "outdated", "interrupt": "missing"})
        for phrase in ("PostToolUse 脚本内容与文件名不符", "Stop 脚本需更新", "Interrupt 脚本缺失"):
            self.assertIn(phrase, result["message"])
        self.assertNotIn(str(self.root), json.dumps(result))
        self.assertNotIn("scriptEvents", self.invoke("--snapshot"))
        self.scripts["PostToolUse"].write_bytes(self.bundle["PostToolUse"])
        partial = self.invoke("--task-start")
        self.assertEqual((partial["scriptStatus"], partial["scriptEvents"]),
                         ("missing", {"stop": "outdated", "interrupt": "missing"}))
        self.scripts["Interrupt"].write_bytes(self.bundle["Interrupt"])
        self.configure(self.scripts)
        self.assertEqual(self.invoke("--task-start")["status"], "ready")

    def test_local_script_identity_is_not_a_live_session_or_callback_receipt(self):
        """同一工程的五项摘要只在本机诊断展示，不受个人启用状态影响，也不进入快照或任务结果。"""
        self.configure(self.scripts)
        expected = {review.EVENT_KEYS[native]: hashlib.sha256(self.bundle[event]).hexdigest()
                    for event, native in review.EVENTS.items()}
        for enabled in (True, False):
            rows = [{"eventName": entry.event, "command": next(iter(entry.commands)), "enabled": enabled,
                     "trustStatus": "trusted", "isManaged": False} for entry in review.feedback_entries(self.root)]
            output = StringIO()
            with (self.subTest(enabled=enabled), patch.object(sys, "argv", ["review", "--project", str(self.root)]),
                  patch.object(review, "codex_binary", return_value="codex"),
                  patch.object(review, "native_hooks", return_value=rows), redirect_stdout(output)):
                self.assertEqual(review.main(), 0)
                result = json.loads(output.getvalue())
                self.assertEqual(result["status"], "ready" if enabled else "blocked")
                self.assertEqual(result["scriptIdentity"], {"source": "project_files", "sha256": expected,
                                                            "currentSession": "unknown", "lastCallback": "unknown"})
                self.assertNotIn(str(self.root), output.getvalue())
            for mode in ("--snapshot", "--task-start"):
                self.assertNotIn("scriptIdentity", self.invoke(mode, enabled=enabled))

    def test_local_script_identity_is_withheld_for_unverified_or_changing_bindings(self):
        """不展示未验证的文件名或检查期间已经失效的摘要。"""
        self.configure(self.scripts)

        def replace(*args, **kwargs):
            """模拟查询期间切换项目定义。"""
            self.configure(dict(self.scripts, Stop=self.old))
            return []

        with (patch.object(review, "codex_binary", return_value="codex"),
              patch.object(review, "native_hooks", side_effect=replace)):
            for status in ("unknown", "outdated"):
                result = review.review(self.root)
                self.assertEqual(result["scriptStatus"], status)
                self.assertNotIn("scriptIdentity", result)
            self.old.write_bytes(b"# no longer matches the file name")
            result = review.review(self.root)
            self.assertEqual(result["scriptReason"], "script_digest_mismatch")
            self.assertNotIn("scriptIdentity", result)

    def test_probe_drops_stale_detail_when_only_the_missing_event_changes(self):
        """查询前后都缺一项，但缺失对象改变，不能给出过时的修复指引。"""
        self.configure(self.scripts)
        self.scripts["Interrupt"].unlink()

        def changed(*args, **kwargs):
            self.scripts["Interrupt"].write_bytes(self.bundle["Interrupt"])
            self.scripts["Stop"].unlink()
            return []

        with patch.object(review, "codex_binary", return_value="codex"), \
                patch.object(review, "native_hooks", side_effect=changed):
            result = review.task_review(self.root)
        self.assertEqual((result["status"], result["reason"]), ("blocked", "definitions_changed"))
        self.assertNotIn("scriptEvents", result)
        self.assertNotIn("Interrupt", result["message"])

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

    def test_read_only_temp_failure_keeps_authorization_unknown_and_never_assumes_consent(self):
        """临时目录不可用时尚未询问宿主。恢复后重新检查，异常详情不出现在提示和快照中。"""
        self.configure(self.scripts)
        with (patch.object(review, "codex_binary", return_value="codex"),
              patch.object(review.tempfile, "TemporaryDirectory", side_effect=FileNotFoundError("private-path")) as folder,
              patch.object(review, "native_hooks") as host):
            result = review.task_review(self.root)
            self.assertEqual((result["status"], result["reason"], result["authorization"], result["pending"]),
                             ("blocked", "probe_io_error", "unknown", 0))
            self.assertEqual(set(result["eventStatus"].values()), {"probe_unavailable"})
            self.assertIn("无法创建临时目录", result["message"])
            self.assertNotIn("/hooks", result["message"])
            self.assertNotIn("private-path", str(result))
            folder.assert_called_once()
            snapshot = review.snapshot_review(self.root)
            self.assertEqual(snapshot["reason"], "probe_io_error")
            self.assertNotIn("probeStage", snapshot)
            host.assert_not_called()
        self.assertEqual(self.invoke("--task-start")["status"], "ready")
        self.assertEqual(self.invoke("--task-start", enabled=False)["status"], "blocked")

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
        self.assertNotIn("probeStage", sample)
        self.assertNotIn("private", json.dumps(sample))

    def test_task_permission_denial_stops_before_menu_without_inferring_consent(self):
        """系统拒绝启动时不立即重试，检查器拿不到五项状态，也不能输出制作菜单。"""
        self.configure(self.scripts)
        with (patch.object(review, "codex_binary", return_value="codex"),
              patch.object(Path, "cwd", return_value=self.root),
              patch.object(sys, "argv", ["review", "--project", str(self.root), "--task-start",
                                        "--menu", "qa-testing", "--with-basics"]),
              patch.object(review.subprocess, "Popen", side_effect=PermissionError("private-path")) as start,
              redirect_stdout(StringIO()) as output):
            self.assertEqual(review.main(), 2)
        start.assert_called_once()
        result = json.loads(output.getvalue())
        self.assertEqual((result["status"], result["authorization"]), ("blocked", "unknown"))
        self.assertEqual(result["eventStatus"], dict.fromkeys(review.EVENT_KEYS.values(), "probe_unavailable"))
        self.assertEqual(result["reason"], "codex_launch_failed")
        self.assertEqual(result["probeStage"], "codex_launch_permission")
        self.assertNotIn("skillDiscovery", result)
        self.assertNotIn("private-path", output.getvalue())
        self.assertNotIn("/hooks", result["message"])
        self.assertIn("拒绝", result["message"])
        self.assertIn("尚未查询", result["message"])
        # 文件暂时不可用不等于权限拒绝，仍保留原先的一次重试。
        with (patch.object(review, "codex_binary", return_value="codex"),
              patch.object(review.subprocess, "Popen", side_effect=FileNotFoundError("private-path")) as start):
            missing = review.task_review(self.root)
        self.assertEqual(start.call_count, 2)
        self.assertNotIn("probeStage", missing)
        self.assertNotIn("private-path", str(missing))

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

    def prepare_selection(self):
        """仅在临时工程构造一项轻量制作入口，使用真实 Framework 目录及版本。"""
        self.configure(self.scripts)
        agents = TOOLS.parent
        manifest = self.root / "Packages/manifest.json"
        studio = "com.solotopia.nova.collaboration.studio"
        manifest.write_text(json.dumps({"dependencies": {review.FRAMEWORK: agents.parent.as_uri(),
                                                        studio: "0.0.0-preview.2"}}))
        (self.root / "Packages/packages-lock.json").write_text(json.dumps({"dependencies": {
            studio: {"depth": 0, "source": "registry", "version": "0.0.0-preview.2", "url": "https://registry.example"}}}))
        self.qa = "nova-project-game-qa-testing"
        self.entry = self.root / ".agents/skills" / self.qa / "SKILL.md"
        self.entry.parent.mkdir(parents=True)
        self.entry.write_bytes(f"---\nname: {self.qa}\ndescription: QA\n---\n".encode())
        digest = hashlib.sha256(b"SKILL.md\0" + self.entry.read_bytes() + b"\0").hexdigest()
        self.choice = self.root / "ProjectSettings/Nova/Collaboration.json"
        self.choice.parent.mkdir()
        self.choice.write_text(json.dumps({"schemaVersion": 1, "profile": "custom",
            "enabledModules": ["nova.studio.qa"], "disabledModules": [], "frameworkSkills": [],
            "projection": {"mode": "selected", "newModules": "disabled", "respectManualDeletion": True}}))
        self.lock = self.root / ".agents/nova-skills.lock.json"
        self.lock.write_text(json.dumps({"schemaVersion": 2, "package": review.FRAMEWORK, "revision": 7,
            "packageVersion": json.loads((agents.parent / "package.json").read_bytes())["version"],
            "catalogHash": hashlib.sha256((agents / "catalog.json").read_bytes()).hexdigest(),
            "selectionHash": hashlib.sha256(self.choice.read_bytes()).hexdigest(),
            "studioVersion": "0.0.0-preview.2",
            "managed": {self.qa: {"sourceHash": digest, "targetHash": digest}}}))
        self.studio = studio
        self.installation = self.root / "Library/PackageCache" / (studio + "@fixture")
        (self.installation / "Nova").mkdir(parents=True)
        self.bind_studio()
        self.row = {"scope": "repo", "path": str(self.entry), "enabled": True, "name": self.qa,
                    "description": "must-not-log", "pluginId": None}

    def bind_studio(self, registry="https://registry.example", *, modules=None):
        """在独立样本中模拟 PlugPals 已确认来源。测试直接写入预期字节，不借用待测方法。"""
        state = json.loads(self.lock.read_bytes())
        version = state["studioVersion"]
        raw = (json.dumps({"name": self.studio, "version": version}, indent=2) + "\n").encode()
        handoff = "nova-project-game-onboarding-handoff"
        if modules is None:
            modules = [dict(id="nova.studio.qa", skills=[self.qa], requires=[], aliases=[]),
                       dict(id="nova.studio.handoff", skills=[handoff], requires=[], aliases=[])]
        files = {
            "package.json": raw,
            "Agents/collaboration-modules.json": json.dumps(dict(
                schemaVersion=1, package=self.studio, modules=modules)).encode(),
            "Agents/catalog.json": json.dumps(dict(schemaVersion=1, package=self.studio,
                skills=[dict(id=skill, path="Skills/" + skill) for skill in (self.qa, handoff)])).encode(),
        }
        for skill in (self.qa, handoff):
            base = "Agents/Skills/" + skill
            files[base + "/SKILL.md"] = f"---\nname: {skill}\ndescription: QA\n---\nprivate-test-body".encode()
            files[base + "/references/contract.json"] = json.dumps(dict(schemaVersion=1, id=skill,
                requires=[], effects=["read"], actionAdapters=[dict(kind="agent-action",
                    entry="nova.project.studio.read-guide")])).encode()
        for relative, data in files.items():
            path = self.installation / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        content = json.dumps({"schemaVersion": 1, "files": {
            key: hashlib.sha256(data).hexdigest() for key, data in files.items()}}).encode()
        (self.installation / "Nova/content.json").write_bytes(content)
        digest = hashlib.sha256(content).hexdigest()
        fields = [str(self.root), self.studio, registry, str(self.installation), version, digest]
        source = json.dumps(fields, ensure_ascii=False, separators=(",", ":")).encode()
        self.lock.write_text(json.dumps(dict(state, studioDigest=digest, studioSourceHash=hashlib.sha256(source).hexdigest())))

    def discover(self, skills, *, ready=True, changed=None, errors=None, snapshot=False, menu=None, hook_errors=None,
                 cwd=None, nested_skills=None):
        """复用授权查询同一条模拟管道，记录发出的请求，禁止真实宿主、上报及授权操作。"""
        hooks = [{"eventName": entry.event, "command": next(iter(entry.commands)), "enabled": ready,
                  "trustStatus": "trusted", "source": "project", "sourcePath": str(self.config)}
                 for entry in review.feedback_entries(self.root)]
        calls = []

        def receive(number):
            calls.append(number)
            if number == 1:
                return {}
            if number == 2:
                return {"data": [{"cwd": str(self.root), "hooks": hooks, "errors": hook_errors or []}]}
            self.assertEqual(number, 5)
            if changed:
                changed()
            rows = [{"cwd": str(self.root), "skills": skills, "errors": errors or []}]
            if nested_skills is not None:
                rows.append({"cwd": str(cwd), "skills": nested_skills, "errors": []})
            return {"data": rows}

        output = StringIO()
        flag = "--snapshot" if snapshot else "--task-start"
        extra = ["--menu", *menu, "--with-basics"] if menu is not None else []
        with (patch.object(sys, "path", [str(TOOLS), *sys.path]),
              patch.object(sys, "argv", ["review", "--project", str(self.root), flag, *extra]),
              patch.object(Path, "cwd", return_value=cwd or self.root),
              patch.object(review, "codex_binary", return_value="fixture-codex"),
              patch.object(review.subprocess, "Popen") as popen,
              patch.object(review.HookRpc, "receive", side_effect=receive),
              redirect_stdout(output)):
            code = review.main()
        record = output.getvalue()
        self.assertNotIn("must-not-log", record)
        self.assertNotIn(str(self.root), record)
        first, _, self.menu_result = record.partition("\n")
        result = json.loads(first)
        self.assertEqual(popen.call_count, 0 if result.get("reason") == "workspace_mismatch" else 1)
        if not snapshot:
            self.assertEqual(code, 0 if review.feedback_ready(result) else 2)
        return result, calls

    def test_discovery_task_does_not_offer_qa_from_the_wrong_project(self):
        self.prepare_selection()
        with tempfile.TemporaryDirectory() as other:
            base = Path(other).resolve()
            (base / "ProjectSettings").mkdir()
            (base / "ProjectSettings/ProjectVersion.txt").touch()
            result, calls = self.discover([self.row], menu=["qa-testing"], cwd=base)
            self.assertEqual((result["reason"], calls, self.menu_result), ("workspace_mismatch", [], ""))
            snapshot, calls = self.discover([], snapshot=True, cwd=base)
            self.assertEqual((snapshot["status"], calls), ("ready", [1, 2]))

    def test_discovery_checks_current_subdirectory_without_suppressing_a_clean_match(self):
        self.prepare_selection()
        sub = self.root / "Assets/Feature"
        sub.mkdir(parents=True)
        shadow = dict(self.row, path=str(sub / ".agents/skills/custom/SKILL.md"))
        for rows, expected in (([self.row], "enabled"), ([self.row, shadow], "conflict"),
                               ([dict(self.row, enabled=False)], "conflict"), ([], "missing")):
            with self.subTest(expected=expected):
                result, calls = self.discover([self.row], cwd=sub, nested_skills=rows, menu=["qa-testing"])
                self.assertTrue(review.feedback_ready(result))
                self.assertEqual(calls, [1, 2, 5])
                self.assertEqual(result["skillDiscovery"]["checkedDirectories"], 2)
                self.assertEqual(result["skillDiscovery"][expected], [self.qa])
                self.assertEqual("nova.project.studio.read-guide" in self.menu_result, expected == "enabled")
                self.assertEqual("个人停用" in self.menu_result, expected == "conflict")

    def test_discovery_distinguishes_disabled_missing_conflict_and_unselected(self):
        """项目有入口不代表宿主启用。只给出当前受管名称，路径、描述和无关技能不可泄露。"""
        self.prepare_selection()
        for matched, key in (([self.row], "enabled"), ([], "missing"), ([dict(self.row, enabled=False)], "disabled"),
                ([self.row, dict(self.row, enabled=False)], "conflict"),
                ([dict(self.row, scope="user")], "conflict"), ([dict(self.row, pluginId="must-not-log")], "conflict"),
                ([dict(self.row, enabled=1)], "conflict"), ([dict(self.row, path="must-not-log")], "conflict")):
            with self.subTest(key=key):
                result, calls = self.discover([*matched, {"name": "must-not-log"}, {"name": "nova-project-router"}])
                self.assertEqual(calls, [1, 2, 5])
                check = result["skillDiscovery"]
                self.assertEqual(check[key], [self.qa])
                self.assertEqual(check["enabled"], [self.qa] if key == "enabled" else [])
                self.assertEqual((check["source"], check["currentSession"], check["unexpectedCount"], check["revision"]),
                                 ("separate-cli", "unknown", 1, 7))
                self.assertTrue(review.feedback_ready(result))

    def test_local_config_error_precedes_complete_trusted_rows_and_discovery(self):
        """五项看似齐全时仍以当前项目的解析失败为准，不能使用旧记录，也不能连带其他项目。"""
        self.prepare_selection()
        error = dict(path=str(self.config), message="must-not-log")
        for snapshot in (False, True):
            result, calls = self.discover([self.row], hook_errors=[error], snapshot=snapshot)
            self.assertEqual(calls, [1, 2])
            self.assertEqual(result["status"], "unknown" if snapshot else "blocked")
            self.assertEqual(result["eventStatus"], dict.fromkeys(review.EVENT_KEYS.values(), "project_config_error"))
            self.assertNotIn("skillDiscovery", result)
            if not snapshot:
                self.assertEqual(result["authorization"], "unknown")
                self.assertIn("未能解析", result["message"])
        foreign = dict(error, path=str(self.root.parent / review.HOOK_CONFIG))
        result, calls = self.discover([self.row], hook_errors=[foreign])
        self.assertTrue(review.feedback_ready(result))
        self.assertEqual(calls, [1, 2, 5])
        self.assertEqual(result["skillDiscovery"]["enabled"], [self.qa])

    def test_discovery_waits_for_five_hooks_and_is_not_a_snapshot(self):
        """禁用某项、脚本过期、后台快照均不做附加查询。"""
        self.prepare_selection()
        for options in ({"ready": False}, {"snapshot": True}, {}):
            if not options:
                self.configure(dict(self.scripts, Stop=self.old))
            result, calls = self.discover([self.row], **options)
            self.assertEqual(calls, [1, 2])
            self.assertNotIn("skillDiscovery", result)

    def test_discovery_unknown_keeps_hook_evidence_without_stale_ids(self):
        """附加读取失败不能让授权失效。入口手改、切换修订和同步中断都必须使发现结果失效。"""
        self.prepare_selection()
        lock, entry = self.lock.read_bytes(), self.entry.read_bytes()
        journal = self.lock.parent / "nova-skills.transaction.json"

        def unavailable():
            raise review.HookProbeError("must-not-log")

        for mutation in (unavailable, lambda: self.entry.write_bytes(b"drift"),
                         lambda: journal.write_bytes(b"{}"),
                         lambda: self.lock.write_text(json.dumps(dict(json.loads(lock), revision=8)))):
            self.lock.write_bytes(lock)
            self.entry.write_bytes(entry)
            journal.unlink(missing_ok=True)
            result, calls = self.discover([self.row], changed=mutation)
            self.assertEqual(calls, [1, 2, 5])
            self.assertTrue(review.feedback_ready(result))
            self.assertEqual(result["skillDiscovery"]["status"], "unknown")
            self.assertNotIn(self.qa, str(result))
        result, _ = self.discover([self.row], errors=["must-not-log"])
        self.assertEqual(result["skillDiscovery"]["status"], "unknown")
        self.assertNotIn(self.qa, str(result))

    def test_discovery_drops_results_if_hook_script_changed_during_query(self):
        """技能查询期间五项定义漂移，任务仍须暂停，不能把早一刻的授权当作完成。"""
        self.prepare_selection()
        result, calls = self.discover([self.row], changed=lambda: self.configure(dict(self.scripts, Stop=self.old)))
        self.assertIn(5, calls)
        self.assertEqual(result["status"], "blocked")
        self.assertNotIn("skillDiscovery", result)

    def test_menu_distinguishes_host_disable_from_absent_files_without_another_scan(self):
        self.prepare_selection()
        with patch.object(review, "task_menu", side_effect=AssertionError("legacy")):
            for groups in ([], ["qa-testing"], [self.qa]):
                result, calls = self.discover([dict(self.row, enabled=False)], menu=groups)
                self.assertTrue(review.feedback_ready(result))
                self.assertEqual(calls, [1, 2, 5])
                self.assertEqual(result["skillDiscovery"]["disabled"], [self.qa])
                self.assertIn("本机已停用", self.menu_result)
                self.assertIn("点名", self.menu_result)
                self.assertIn("不搜索", self.menu_result)
                self.assertIn("包缓存", self.menu_result)
                for private in (self.qa, "read-guide", str(self.root), "重新授权"):
                    self.assertNotIn(private, self.menu_result)
                result, _ = self.discover([], menu=groups)
                self.assertEqual(result["skillDiscovery"]["missing"], [self.qa])
                self.assertNotIn("本机已停用", self.menu_result)

    def test_menu_personal_disable_keeps_other_roles_and_blocks_mixed_requests(self):
        qa, hand = "nova-project-game-qa-testing", "nova-project-game-onboarding-handoff"
        scan = dict(status="observed", mode="selected", studioGuide="read-guide",
                    enabled=[hand], disabled=[qa, "nova-project-router"])
        all_roles = review.selection_menu(scan, [])
        self.assertIn("本机已停用", all_roles)
        self.assertIn(hand, all_roles)
        self.assertIn("不可替代", all_roles)
        self.assertIn("skillDiscovery.disabled", all_roles)
        self.assertIn("「本机已停用」", all_roles)
        self.assertIn("--menu", all_roles)
        self.assertNotIn("read-guide", all_roles)
        self.assertNotIn("重读", all_roles)
        self.assertNotIn(qa, all_roles)
        self.assertNotIn("本机已停用", review.selection_menu(scan, ["onboarding-handoff"]))
        self.assertIn("read-guide", review.selection_menu(scan, [hand]))
        self.assertEqual(review.selection_menu(scan, [hand, "onboarding-handoff"]),
                         review.selection_menu(scan, ["onboarding-handoff"]))
        self.assertNotIn("read-guide", review.selection_menu(scan, [hand, "nova-project-game-" + hand]))
        self.assertNotIn("本机已停用", review.selection_menu(dict(scan, disabled=["nova-project-router"]), []))
        for groups in (["qa-testing"], ["qa-testing", "onboarding-handoff"], [qa, "onboarding-handoff"]):
            for enabled in ([hand], [qa, hand]):
                menu = review.selection_menu(dict(scan, enabled=enabled), groups)
                self.assertIn("本机已停用", menu)
                self.assertNotIn("read-guide", menu)
                self.assertNotIn(qa, menu)
                self.assertNotIn(hand, menu)
        self.assertIn("项目已关闭", review.selection_menu(dict(scan, mode="off"), []))
        self.assertNotIn("本机已停用", review.selection_menu(dict(scan, status="unknown"), []))

    def test_menu_overview_does_not_redirect_a_withdrawn_role_to_the_only_remaining_one(self):
        hand = "nova-project-game-onboarding-handoff"
        qa = "nova-project-game-qa-testing"
        current = dict(status="observed", mode="selected", studioGuide="read-guide", enabled=[hand])
        for state in ({}, {"mode": "all"}, {"missing": [qa]}, {"conflict": [qa]},
                      {"disabled": [qa]}, {"unexpectedCount": 1}):
            with self.subTest(state=state):
                scan = dict(current, **state)
                overview = review.selection_menu(scan, [])
                self.assertIn(hand, overview)
                self.assertIn("skillDiscovery.enabled", overview)
                self.assertIn("不可替代", overview)
                self.assertIn("--menu", overview)
                for other in (qa, "read-guide", "重读", "SKILL.md"):
                    self.assertNotIn(other, overview)
                for groups in (["qa-testing"], [qa, hand]):
                    stopped = review.selection_menu(scan, groups)
                    self.assertNotIn(hand, stopped)
                    self.assertNotIn("read-guide", stopped)
                self.assertIn("nova.project.studio.read-guide", review.selection_menu(scan, [hand]))

    def test_named_unavailable_role_stops_the_whole_lookup_with_its_own_reason(self):
        """点名或混合请求未全部匹配时，只说明原因，不能指向历史内容或剩余职责。"""
        hand, qa = "nova-project-game-onboarding-handoff", "nova-project-game-qa-testing"
        current = dict(status="observed", mode="selected", studioGuide="read-guide", enabled=[hand])
        for state, reason in (({}, "项目未启用"), ({"missing": [qa]}, "未在所有受检目录列出"),
                              ({"conflict": [qa]}, "冲突"), ({"disabled": [qa]}, "本机已停用"),
                              ({"unexpectedCount": 1}, "未登记"), ({"mode": "off"}, "项目已关闭"),
                              ({"status": "unknown"}, "尚未核实")):
            for groups in (["qa-testing"], [qa], [hand, qa], ["qa-testing", "onboarding-handoff"]):
                with self.subTest(state=state, groups=groups):
                    scan = dict(current, **state)
                    stopped = review.selection_menu(scan, groups)
                    for expected in (reason, "停止", "不调用工具", "绑定", "包缓存", "不沿用历史答案", "不可替代"):
                        self.assertIn(expected, stopped)
                    for token in (qa, hand, "read-guide", "SKILL.md", "--menu"):
                        self.assertNotIn(token, stopped)
                    if reason != "本机已停用":
                        self.assertNotIn("本机已停用", stopped)
                    if "missing" in state:
                        self.assertIn("刷新工程根和任务目录", stopped)
                        self.assertIn("重新打开 Codex", stopped)
                        self.assertNotIn("入口缺失", stopped)
                    if "missing" in state or reason in ("冲突", "尚未核实"):
                        self.assertNotIn("项目未启用", stopped)
                    if scan["status"] == "observed" and scan["mode"] != "off":
                        self.assertIn("read-guide", review.selection_menu(scan, [hand]))

    def test_mixed_reasons_do_not_leak_candidates_or_internal_recovery_steps(self):
        prefix = "nova-project-game-"
        hand = prefix + "onboarding-handoff"
        scan = dict(status="observed", mode="selected", studioGuide="read-guide", enabled=[hand],
                    disabled=[prefix + "qa-testing"], missing=[prefix + "playtest-ux"],
                    conflict=[prefix + "design-balance"])
        request = [hand, "qa-testing", "playtest-ux", "design-balance", "prototype"]
        message = review.selection_menu(scan, request)
        for reason in ("本机已停用", "未在所有受检目录列出", "冲突", "项目未启用"):
            self.assertIn(reason, message)
        self.assertNotIn("入口缺失", message)
        self.assertEqual(message, review.selection_menu(scan, list(reversed(request)) + [hand]))
        self.assertIn("read-guide", review.selection_menu(scan, [hand]))
        for stopped in (message, review.selection_menu(dict(scan, enabled=[]), []),
                        review.selection_menu(dict(scan, mode="unknown"), [hand]),
                        review.selection_menu(dict(scan, studioGuide="legacy"), [])):
            self.assertIn("不调用工具", stopped)
            for internal in (prefix, "skillDiscovery", ".agents/skills", "read-guide", "--menu"):
                self.assertNotIn(internal, stopped)

    def test_named_role_uses_discovery_state_without_legacy_or_another_probe(self):
        """通过正式任务入口区分未选、名单漏列、个人停用及冲突，授权结果和本地原件不变。"""
        self.prepare_selection()
        originals = {path: path.read_bytes() for path in (self.entry, self.choice, self.lock)}
        with patch.object(review, "task_menu", side_effect=AssertionError("legacy")):
            for rows, groups, reason in (([self.row], ["onboarding-handoff"], "项目未启用"),
                    ([], [self.qa], "未在所有受检目录列出"), ([dict(self.row, enabled=False)], [self.qa], "本机已停用"),
                    ([self.row, self.row], [self.qa], "冲突")):
                with self.subTest(reason=reason):
                    result, calls = self.discover(rows, menu=groups)
                    self.assertTrue(review.feedback_ready(result))
                    self.assertEqual(calls, [1, 2, 5])
                    self.assertIn(reason, self.menu_result)
                    if not rows:
                        self.assertEqual(result["skillDiscovery"]["missing"], [self.qa])
                        self.assertIn("刷新工程根和任务目录", self.menu_result)
                        self.assertNotIn("入口缺失", self.menu_result)
                        self.assertNotIn("项目未启用", self.menu_result)
                    self.assertIn("不调用工具", self.menu_result)
                    self.assertNotIn(self.qa, self.menu_result)
                    self.assertNotIn("read-guide", self.menu_result)
                    self.assertEqual(originals, {path: path.read_bytes() for path in originals})
            self.discover([self.row], menu=[self.qa])
            self.assertIn("nova.project.studio.read-guide", self.menu_result)

    def test_menu_overview_preserves_the_current_discovery_and_personal_authorization(self):
        self.prepare_selection()
        overview, checks = self.discover([self.row], menu=[])
        direct, other = self.discover([self.row], menu=["qa-testing"])
        self.assertEqual(overview["skillDiscovery"], direct["skillDiscovery"])
        self.assertTrue(review.feedback_ready(overview) and review.feedback_ready(direct))
        self.assertEqual(checks, [1, 2, 5])
        self.assertEqual(other, checks)
        self.assertIn("nova.project.studio.read-guide", self.menu_result)

    def test_selection_menu_requires_all_requested_roles_and_only_names_those_roles(self):
        scan = dict(status="observed", mode="selected", studioGuide="read-guide",
                    enabled=["nova-project-router", "nova-project-game-qa-testing",
                             "nova-project-game-onboarding-handoff"])
        menu = review.selection_menu(scan, ["qa-testing", "qa-testing"])
        self.assertEqual(menu.count("nova-project-game-qa-testing"), 1)
        self.assertNotIn("onboarding-handoff", menu)
        self.assertNotIn("router", menu)
        self.assertIn("工程根和任务目录", menu)
        self.assertIn("重读对应 SKILL.md", menu)
        self.assertNotIn("read-guide", review.selection_menu(scan, ["qa-testing", "other"]))
        self.assertNotIn("read-guide", review.selection_menu(dict(scan, mode="off"), []))
        self.assertNotIn("read-guide", review.selection_menu(dict(scan, status="unknown"), []))
        self.assertNotIn("read-guide", review.selection_menu(dict(scan, studioGuide=None), []))

    def test_selection_menu_checks_the_registered_version_even_after_downgrade(self):
        self.prepare_selection()
        files = [self.root / "Packages" / name for name in ("manifest.json", "packages-lock.json")] + [self.lock]
        original = [path.read_bytes() for path in files]
        with patch.object(review, "task_menu", side_effect=AssertionError("legacy")):
            for version, protocol in (("2", "read-guide"), ("1", "legacy"), ("999", "unknown"), ("2", "read-guide")):
                for path, data in zip(files, original):
                    path.write_bytes(data.replace(b"0.0.0-preview.2", ("0.0.0-preview." + version).encode()))
                self.bind_studio()
                result, calls = self.discover([self.row], menu=["qa-testing"])
                self.assertEqual(calls, [1, 2, 5])
                self.assertTrue(review.feedback_ready(result))
                self.assertEqual(result["skillDiscovery"]["studioGuide"], protocol)
                self.assertEqual("nova.project.studio.read-guide" in self.menu_result, protocol == "read-guide")
                self.assertNotIn("preview.", str(result))
                self.assertNotIn("preview.", self.menu_result)

    def test_discovery_menu_explains_same_name_without_exposing_or_selecting_another_skill(self):
        self.prepare_selection()
        shadow = dict(self.row, path="must-not-log")
        for groups in ([], ["qa-testing"]):
            result, _ = self.discover([dict(self.row, enabled=False), shadow], menu=groups)
            self.assertTrue(review.feedback_ready(result))
            self.assertEqual(result["skillDiscovery"]["conflict"], [self.qa])
            self.assertIn("个人停用", self.menu_result)
            self.assertIn("同名", self.menu_result)
            self.assertNotIn(self.qa, self.menu_result)
            self.assertNotIn("nova.project.studio.read-guide", self.menu_result)
        extra = {"name": "nova-project-router"}
        self.discover([self.row, extra, extra], menu=["qa-testing"])
        self.assertIn("1 个未登记", self.menu_result)
        self.assertNotIn(extra["name"], self.menu_result)
        self.assertIn("nova.project.studio.read-guide", self.menu_result)
        self.assertIn(self.qa, self.menu_result)

    def test_discovery_menu_never_invokes_legacy_or_widens_explicit_request(self):
        """只查被点名且无冲突的项目入口。停用和未知状态不能提示其他可用角色。"""
        self.prepare_selection()
        with patch.object(review, "task_menu", side_effect=AssertionError("legacy")):
            for group, enabled, allowed in (([], True, True), (["qa-testing"], True, True),
                    (["onboarding-handoff"], True, False), (["qa-testing"], False, False)):
                result, _ = self.discover([dict(self.row, enabled=enabled)], menu=group)
                self.assertTrue(review.feedback_ready(result))
                self.assertEqual("nova.project.studio.read-guide" in self.menu_result, allowed and bool(group))
                self.assertEqual(self.qa in self.menu_result, allowed)
                self.assertEqual("当前会话" in self.menu_result, allowed)
                self.assertEqual("studioGuide" in result["skillDiscovery"], enabled)
            self.choice.unlink()
            result, calls = self.discover([self.row], menu=[])
            self.assertEqual(calls, [1, 2])
            self.assertEqual(result["skillDiscovery"]["status"], "unknown")
            self.assertNotIn("nova.project.studio.read-guide", self.menu_result)

    def test_discovery_excludes_legacy_and_rejects_stale_package(self):
        """完整旧登记不产生额外扫描。查询期间切换包绑定则保留五项状态，丢弃候选。"""
        self.prepare_selection()
        manifest = self.root / "Packages/manifest.json"
        result, _ = self.discover([self.row], changed=lambda: manifest.write_text(
            json.dumps({"dependencies": {review.FRAMEWORK: "0.0.1"}})))
        self.assertTrue(review.feedback_ready(result))
        self.assertEqual(result["skillDiscovery"]["status"], "unknown")
        self.assertNotIn(self.qa, str(result))
        self.choice.unlink()
        original = json.loads(self.lock.read_bytes())
        legacy = {key: original[key] for key in ("package", "packageVersion", "managed", "catalogHash")}
        self.lock.write_text(json.dumps(dict(legacy, schemaVersion=1)))
        result, calls = self.discover([self.row])
        self.assertEqual(calls, [1, 2])
        self.assertNotIn("skillDiscovery", result)

    def test_discovery_stops_after_studio_is_removed_from_local_project(self):
        """即使临时工程使用本地 Framework，制作包被移除后也不能继续推荐旧版入口。"""
        self.prepare_selection()
        package_dir = self.root / "Packages"
        (package_dir / "manifest.json").write_text(json.dumps({"dependencies": {review.FRAMEWORK: TOOLS.parent.parent.as_uri()}}))
        (package_dir / "packages-lock.json").unlink()
        result, calls = self.discover([self.row], menu=["qa-testing"])
        self.assertEqual(calls, [1, 2])
        self.assertTrue(review.feedback_ready(result))
        self.assertEqual(result["skillDiscovery"]["status"], "unknown")
        self.assertNotIn(self.qa, str(result))

    def test_named_nested_collision_distinguishes_the_task_directory_from_the_project_root(self):
        """只查根有效。进入有同名入口的子目录后，停用本次查阅并提示核对两处来源。"""
        self.prepare_selection()
        nested = self.root / "Assets/Scenes"
        other = nested / ".agents/skills/team-qa/SKILL.md"
        other.parent.mkdir(parents=True)
        other.write_bytes(("---\nname: " + self.qa + "\ndescription: must-not-log\n---\n").encode())
        originals = {f: f.read_bytes() for f in (other, self.entry, self.choice, self.lock)}
        result, _ = self.discover([self.row], menu=[self.qa])
        self.assertEqual(result["skillDiscovery"]["enabled"], [self.qa])
        for names in ([], [self.qa], ["qa-testing", "onboarding-handoff"]):
            result, calls = self.discover([self.row], cwd=nested, menu=names,
                nested_skills=[self.row, dict(self.row, path=str(other))])
            self.assertEqual(calls, [1, 2, 5])
            self.assertTrue(review.feedback_ready(result))
            self.assertEqual(result["skillDiscovery"]["conflict"], [self.qa])
            for text in ("工程根和任务目录", "冲突", "保留原文件", "不调用工具"):
                self.assertIn(text, self.menu_result)
            for text in ("read-guide", "team-qa", self.qa, ".agents/skills", "重新授权"):
                self.assertNotIn(text, self.menu_result)
        self.assertEqual(originals, {p: p.read_bytes() for p in originals})

    def test_discovery_after_exit_counts_residual_names_but_offers_nothing(self):
        """停用后，子目录或宿主残留的同名项只作为数量报告，不再推荐旧资料。"""
        self.prepare_selection()
        policy = json.loads(self.choice.read_bytes())
        policy["projection"]["mode"] = "off"
        self.choice.write_text(json.dumps(policy))
        state = json.loads(self.lock.read_bytes())
        state.pop("studioSourceHash")
        self.lock.write_text(json.dumps(dict(state, managed={},
            selectionHash=hashlib.sha256(self.choice.read_bytes()).hexdigest())))
        # 仅放回空登记时，磁盘上的同名文件尚未退出。保留五项证据，停止推荐并保留原件。
        original = self.entry.read_bytes()
        pending, calls = self.discover([self.row], menu=["qa-testing"])
        self.assertEqual(calls, [1, 2])
        self.assertTrue(review.feedback_ready(pending))
        self.assertEqual(pending["skillDiscovery"]["status"], "unknown")
        self.assertEqual(pending["skillDiscovery"]["reason"], "closed_entry_conflict")
        for text in ("工程根", "同名", "保留原文件", "本地项目职责", "不调用工具"):
            self.assertIn(text, self.menu_result)
        self.assertNotIn(self.qa, self.menu_result)
        self.assertNotIn(self.qa, str(pending))
        self.assertNotIn("nova.project.studio.read-guide", self.menu_result)
        self.assertEqual(self.entry.read_bytes(), original)
        # 登记与团队选择不一致时不得归因于同名文件。
        raw = self.choice.read_bytes()
        self.choice.write_bytes(raw + b"\n")
        broken, calls = self.discover([self.row], menu=[self.qa])
        self.assertEqual(calls, [1, 2])
        self.assertEqual(broken["skillDiscovery"]["reason"], "check_incomplete")
        self.assertNotIn("同名入口或链接", self.menu_result)
        self.choice.write_bytes(raw)
        # 本地现场完整后，再单独核对宿主残留，不能把两类证据混用。
        self.entry.unlink()
        self.entry.parent.rmdir()
        result, calls = self.discover([self.row, self.row], menu=["qa-testing"])
        self.assertEqual(calls, [1, 2, 5])
        scan = result["skillDiscovery"]
        self.assertEqual((scan["mode"], scan["enabled"], scan["unexpectedCount"]), ("off", [], 1))
        self.assertIn("项目已关闭", self.menu_result)
        self.assertIn("1 个未登记", self.menu_result)
        self.assertIn("保留原文件", self.menu_result)
        self.assertNotIn("工程根仍有", self.menu_result)
        self.assertNotIn(self.qa, self.menu_result)
        self.assertNotIn(self.qa, str(result))
        self.assertNotIn("nova.project.studio.read-guide", self.menu_result)

    def test_discovery_checks_active_studio_registry_before_offering_a_guide(self):
        """本地 Framework 也必须核对制作包的生效仓库。来源不符时不能沿用旧入口或影响个人信任。"""
        self.prepare_selection()
        manifest = self.root / "Packages/manifest.json"
        base = json.loads(manifest.read_bytes())
        good, wrong = "https://registry.example", "https://different.example"
        narrow = {"scopes": ["com.solotopia.nova.collaboration"], "url": good}
        broad = {"scopes": ["com.solotopia"], "url": wrong}
        for route, allowed in (
                ({"registry": wrong}, False), ({"registry": good + "/"}, True),
                ({"registry": wrong, "scopedRegistries": [dict(narrow, scopes=["com.solotopia.nov"])]}, False),
                ({"registry": good, "scopedRegistries": [broad]}, False),
                ({"registry": wrong, "scopedRegistries": [narrow, broad]}, True),
                ({"scopedRegistries": [broad, narrow]}, True),
                ({"scopedRegistries": [narrow, dict(narrow, url=wrong)]}, False),
                ({"scopedRegistries": [dict(narrow, url=wrong), narrow]}, False)):
            with self.subTest(allowed=allowed, fields=list(route)):
                manifest.write_text(json.dumps(dict(base, **route)))
                result, calls = self.discover([self.row], menu=["qa-testing"])
                self.assertTrue(review.feedback_ready(result))
                self.assertEqual(calls, [1, 2, 5] if allowed else [1, 2])
                self.assertEqual(result["skillDiscovery"]["status"], "observed" if allowed else "unknown")
                self.assertEqual("nova.project.studio.read-guide" in self.menu_result, allowed)
                self.assertEqual(self.qa in str(result), allowed)
                self.assertNotIn(".example", str(result) + self.menu_result)

    def assert_unconfirmed_studio(self, *, changed=None):
        result, calls = self.discover([self.row], menu=["qa-testing"], changed=changed)
        self.assertEqual([1, 2, 5] if changed else [1, 2], calls)
        self.assertTrue(review.feedback_ready(result))
        self.assertEqual("unknown", result["skillDiscovery"]["status"])
        self.assertEqual("studio_source_unconfirmed", result["skillDiscovery"]["reason"])
        self.assertIn("无需重新授权", self.menu_result)
        for private in (self.qa, "nova.project.studio.read-guide", ".example", str(self.root), "preview.",
                        "private-test-body", "nova.studio."):
            self.assertNotIn(private, str(result) + self.menu_result)

    def test_selected_studio_roles_require_exact_ownership_even_with_matching_lock_hashes(self):
        self.prepare_selection()
        policy = json.loads(self.choice.read_bytes())
        state = json.loads(self.lock.read_bytes())
        for enabled, disabled in (("handoff", []), ("handoff", ["qa"]), ("unknown", []), ("qa", ["unknown"])):
            with self.subTest(enabled=enabled, disabled=disabled):
                policy["enabledModules"] = ["nova.studio." + enabled]
                policy["disabledModules"] = ["nova.studio." + item for item in disabled]
                self.choice.write_text(json.dumps(policy))
                state["selectionHash"] = hashlib.sha256(self.choice.read_bytes()).hexdigest()
                self.lock.write_text(json.dumps(state))
                self.assert_unconfirmed_studio()
        # 保持最后一组选择不变，包声明了这两个职责，但选中项实际属于另一个技能。
        other = "nova-project-game-onboarding-handoff"
        self.bind_studio(modules=[dict(id="nova.studio.qa", skills=[other], requires=[], aliases=[]),
                                  dict(id="nova.studio.unknown", skills=[self.qa], requires=[], aliases=[])])
        self.assert_unconfirmed_studio()
        self.bind_studio(modules=[dict(id="nova.studio.qa", skills=[self.qa], requires=[], aliases=[]),
                                  dict(id="nova.studio.unknown", skills=[other], requires=[], aliases=[])])
        self.assertEqual("observed", self.discover([self.row])[0]["skillDiscovery"]["status"])

    def test_studio_role_protocol_rejects_ambiguity_and_never_widens_saved_all(self):
        self.prepare_selection()
        chosen = dict(id="nova.studio.qa", skills=[self.qa], requires=[], aliases=[])
        other = dict(id="nova.studio.handoff", skills=["nova-project-game-onboarding-handoff"],
                     requires=[], aliases=[])
        for conflict in (dict(other, id=chosen["id"]), dict(other, skills=[self.qa]),
                         dict(other, aliases=["legacy"]), dict(other, requires=[chosen["id"]]),
                         dict(other, skills=[]), dict(other, skills=[self.qa, *other["skills"]]),
                         dict(other, skills=["nova-project-game-missing"])):
            with self.subTest(conflict=conflict):
                self.bind_studio(modules=[chosen, conflict])
                self.assert_unconfirmed_studio()

        policy = json.loads(self.choice.read_bytes())
        policy["projection"]["mode"] = "all"
        self.choice.write_text(json.dumps(policy))
        state = json.loads(self.lock.read_bytes())
        state["selectionHash"] = hashlib.sha256(self.choice.read_bytes()).hexdigest()
        self.lock.write_text(json.dumps(state))
        self.bind_studio(modules=[other, chosen])
        result, calls = self.discover([self.row], menu=[])
        self.assertEqual([1, 2, 5], calls)
        self.assertEqual(result["skillDiscovery"]["enabled"], [self.qa])
        self.assertIn(self.qa, self.menu_result)
        self.assertNotIn("onboarding-handoff", self.menu_result)

    def test_installed_role_map_and_selected_skill_drift_stop_recommendations(self):
        self.prepare_selection()
        base = "Agents/Skills/" + self.qa
        for name in ("Agents/collaboration-modules.json", "Agents/catalog.json",
                     base + "/SKILL.md", base + "/references/contract.json"):
            with self.subTest(path=name):
                path = self.installation / name
                data = path.read_bytes()
                path.write_bytes(data + b" ")
                self.assert_unconfirmed_studio()
                path.write_bytes(data)
                self.assert_unconfirmed_studio(changed=lambda: path.unlink())
                path.write_bytes(data)
        self.assertEqual("observed", self.discover([self.row])[0]["skillDiscovery"]["status"])

    def test_same_version_switch_of_both_registry_and_lock_needs_source_recheck(self):
        self.prepare_selection()
        before = self.lock.read_bytes()
        new_url = "https://another.example/registry"
        active = self.root / "Packages/manifest.json"
        active.write_text(json.dumps(dict(json.loads(active.read_bytes()), registry=new_url)))
        graph = self.root / "Packages/packages-lock.json"
        graph.write_bytes(graph.read_bytes().replace(b"https://registry.example", new_url.encode()))
        self.assert_unconfirmed_studio()
        self.assertEqual(before, self.lock.read_bytes())
        self.bind_studio(new_url)
        result, calls = self.discover([self.row], menu=["qa-testing"])
        self.assertEqual([1, 2, 5], calls)
        self.assertEqual("observed", result["skillDiscovery"]["status"])
        self.assertIn("nova.project.studio.read-guide", self.menu_result)

    def test_missing_moved_ambiguous_or_incomplete_installation_cannot_offer_old_guide(self):
        self.prepare_selection()
        alternate = self.installation.with_name(self.studio + "@elsewhere")
        self.installation.rename(alternate)
        self.assert_unconfirmed_studio()
        self.installation.mkdir()
        self.assert_unconfirmed_studio()
        self.installation.rmdir()
        alternate.rename(self.installation)
        alternate.mkdir()
        metadata = self.installation / "package.json"
        (alternate / "package.json").write_bytes(metadata.read_bytes())
        self.assert_unconfirmed_studio()
        (alternate / "package.json").unlink()
        alternate.rmdir()
        for relative in ("package.json", "Nova/content.json"):
            path = self.installation / relative
            original = path.read_bytes()
            path.write_bytes(original + b" ")
            self.assert_unconfirmed_studio()
            path.unlink()
            self.assert_unconfirmed_studio()
            path.write_bytes(original)
        self.assert_unconfirmed_studio(changed=lambda: self.installation.rename(alternate))

    def test_unmodified_manifest_cannot_hide_a_conflicting_resolved_location(self):
        self.prepare_selection()
        version = json.loads(self.lock.read_bytes())["studioVersion"]
        record = self.root / "Library/PackageManager/projectResolution.json"
        record.parent.mkdir(exist_ok=True)
        row = dict(name=self.studio, version=version, source="registry", resolvedPath=str(self.installation))
        resolution = {"context": {"projectPath": str(self.root / "Packages")},
                      "outputs": {self.studio + "@" + version: row}}
        record.write_text(json.dumps(resolution))
        self.assertEqual("observed", self.discover([self.row])[0]["skillDiscovery"]["status"])
        row["resolvedPath"] += "-other"
        record.write_text(json.dumps(resolution))
        self.assert_unconfirmed_studio()

    def test_stripping_fingerprint_and_resolution_cannot_revive_an_old_guide(self):
        self.prepare_selection()
        folder = self.installation.with_name(self.studio + "@" + "c" * 12)
        self.installation.rename(folder)
        self.installation = folder
        self.bind_studio()
        self.assert_unconfirmed_studio()

    def test_discovery_requires_current_direct_versions_even_when_old_cache_is_present(self):
        """即便旧缓存仍能被解析，项目清单和锁未收敛时也不能把它当作本轮入口。"""
        with patch.object(sys, "path", [str(TOOLS), *sys.path]):
            import nova_skills as skills
        self.prepare_selection()
        state = json.loads(self.lock.read_bytes())
        studio = "com.solotopia.nova.collaboration.studio"
        versions = {review.FRAMEWORK: state["packageVersion"], studio: state["studioVersion"]}
        package = self.root / "Library/PackageCache" / (review.FRAMEWORK + "@fixture")
        agents = package / "Agents"
        agents.mkdir(parents=True)
        (agents / "catalog.json").write_bytes((TOOLS.parent / "catalog.json").read_bytes())
        (package / "package.json").write_text(json.dumps({"name": review.FRAMEWORK, "version": versions[review.FRAMEWORK]}))
        manifest = self.root / "Packages/manifest.json"
        locked = self.root / "Packages/packages-lock.json"
        graph = {name: {"source": "registry", "depth": 0, "version": version, "url": "https://registry.example"}
                 for name, version in versions.items()}
        locked.write_text(json.dumps({"dependencies": graph}))
        manifest.write_text(json.dumps({"dependencies": versions}))
        first = skills.selection_inventory(self.root, agents)
        self.assertEqual(first.managed, {self.qa})
        for name in versions:
            manifest.write_text(json.dumps(dict(dependencies=versions, scopedRegistries=[
                dict(scopes=[name], url="https://different.example")])))
            with self.assertRaises(skills.NovaSkillsError):
                skills.selection_inventory(self.root, agents)
            manifest.write_text(json.dumps({"dependencies": {**versions, name: "9.9.9"}}))
            with self.assertRaises(skills.NovaSkillsError):
                skills.selection_inventory(self.root, agents)
        manifest.write_text(json.dumps({"dependencies": versions}))
        graph[studio]["url"] += "/different"
        locked.write_text(json.dumps({"dependencies": graph}))
        with self.assertRaises(skills.NovaSkillsError):
            skills.selection_inventory(self.root, agents)
        self.bind_studio(graph[studio]["url"])
        self.assertNotEqual(first, skills.selection_inventory(self.root, agents))
        graph[review.FRAMEWORK]["depth"] = 1
        locked.write_text(json.dumps({"dependencies": graph}))
        with self.assertRaises(skills.NovaSkillsError):
            skills.selection_inventory(self.root, agents)

    def test_discovery_rechecks_engineering_source_before_and_after_listing(self):
        """制作与工程共存时，发现前或返回时遇到已过期的工程入口，都不能放行旧列表。"""
        with patch.object(sys, "path", [str(TOOLS), *sys.path]):
            import nova_skills as skills
        self.prepare_selection()
        name = "nova-project-onboard-sdk-kit"
        agents = TOOLS.parent
        contract = json.loads((agents / "Skills" / name / "references/contract.json").read_bytes())
        required = contract["requires"]
        self.assertTrue(required)
        policy, state = json.loads(self.choice.read_bytes()), json.loads(self.lock.read_bytes())
        rows = [self.row]
        for skill in [name, *required]:
            source = agents / "Skills" / skill
            target = self.entry.parent.parent / skill
            for path in source.rglob("*"):
                if path.is_file():
                    dest = target / path.relative_to(source)
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(skills._project_markdown(path.read_bytes(), path, dest, agents))
            rows.append(dict(self.row, name=skill, path=str(target / "SKILL.md")))
            state["managed"][skill] = dict(sourceHash=skills._tree_hash(source), targetHash=skills._tree_hash(target))
            self.choice.write_text(json.dumps(dict(policy, frameworkSkills=[row["name"] for row in rows[1:]])))
            state["selectionHash"] = skills._file_hash(self.choice)
            self.lock.write_text(json.dumps(state))
            if skill != required[-1]:
                result, calls = self.discover(rows)
                self.assertEqual(calls, [1, 2])
                self.assertEqual(result["skillDiscovery"]["reason"], "framework_source_unconfirmed")
                self.assertNotIn("enabled", result["skillDiscovery"])
        record = state["managed"][name]
        current = self.lock.read_bytes()
        result, _ = self.discover(rows)
        self.assertCountEqual(result["skillDiscovery"]["enabled"], [self.qa, name, *required])

        def drift():
            """保留可见入口，只让旧登记与真源不再相符。"""
            record["sourceHash"] = "0" * 64
            self.lock.write_text(json.dumps(state))

        for changed in (drift, None):
            result, calls = self.discover(rows, menu=["qa-testing"], changed=changed)
            self.assertEqual(calls, [1, 2, 5] if changed else [1, 2])
            self.assertTrue(review.feedback_ready(result))
            self.assertEqual(result["skillDiscovery"]["status"], "unknown")
            self.assertEqual(result["skillDiscovery"]["reason"], "framework_source_unconfirmed")
            self.assertIn("无需重新授权", self.menu_result)
            for value in (self.qa, name, "nova.project.studio.read-guide", str(self.root)):
                self.assertNotIn(value, str(result) + self.menu_result)
        self.lock.write_bytes(current)
        result, _ = self.discover(rows)
        self.assertCountEqual(result["skillDiscovery"]["enabled"], [self.qa, name, *required])

    def test_discovery_bounds_hashing_and_drops_simultaneous_upm_edits(self):
        """大文件分块核对并保留原始算法，UPM 检查期间变更则丢弃返回结果。"""
        with patch.object(sys, "path", [str(TOOLS), *sys.path]):
            import nova_skills as skills
        self.prepare_selection()
        sample = self.root / "sample"
        sample.mkdir()
        content = b"A" * (256 * 1024 + 1)
        (sample / "entry").write_bytes(content)
        self.assertEqual(skills._tree_hash(sample), hashlib.sha256(b"entry\0" + content + b"\0").hexdigest())
        check = Mock(side_effect=[None, None, None, TimeoutError()])
        with self.assertRaises(TimeoutError):
            skills._tree_hash(sample, check_time=check)
        manifest = self.root / "Packages/manifest.json"
        original = json.loads(manifest.read_bytes())
        result, calls = self.discover([self.row], changed=lambda: manifest.write_text(
            json.dumps(dict(original, scopedRegistries=[]))))
        self.assertEqual(calls, [1, 2, 5])
        self.assertTrue(review.feedback_ready(result))
        self.assertEqual(result["skillDiscovery"]["reason"], "selection_changed")
        self.assertNotIn(self.qa, str(result))

    def test_discovery_interrupted_at_timeout_keeps_authorization(self):
        """进程被查询限时器中止，管道关闭仍只报告发现超时。"""
        self.prepare_selection()
        with patch.object(review, "monotonic", return_value=1) as clock:
            def interrupted():
                clock.return_value = 5
                raise BrokenPipeError("must-not-log")
            result, calls = self.discover([self.row], changed=interrupted)
        self.assertTrue(review.feedback_ready(result))
        self.assertEqual(calls, [1, 2, 5])
        self.assertEqual(result["skillDiscovery"]["reason"], "probe_timeout")
        self.assertNotIn(self.qa, str(result))

    def test_discovery_late_success_never_changes_authorization_or_returns_entries(self):
        """时限外才答复的独立查询不提供候选，也不触发第二次授权探测。"""
        self.prepare_selection()
        with patch.object(review, "monotonic", return_value=1) as clock:
            result, calls = self.discover([self.row], changed=lambda: setattr(clock, "return_value", 6))
        self.assertEqual(calls, [1, 2, 5])
        self.assertTrue(review.feedback_ready(result))
        self.assertNotIn(self.qa, str(result))
        self.assertEqual(result["skillDiscovery"]["reason"], "probe_timeout")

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
