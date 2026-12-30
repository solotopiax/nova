"""制作观测的本机授权、受管来源和共享上报队列的发送协议回归。"""

import hashlib
import importlib.util
from io import BytesIO
import json
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


AGENTS = Path(__file__).resolve().parents[2]
PACKAGE = "com.solotopia.nova.framework"
SKILL = "nova-project-development"


def _digest(directory):
    """按投影器的相对路径和文件内容构造临时工作区的锁条目。"""
    digest = hashlib.sha256()
    for file in sorted(directory.rglob("*")):
        if file.is_file():
            digest.update(file.relative_to(directory).as_posix().encode() + b"\0" + file.read_bytes() + b"\0")
    return digest.hexdigest()


class StudioTransportTests(unittest.TestCase):
    """全部工具、数据库及网络收据均限于临时测试工程。"""

    def setUp(self):
        """复制真实的随包脚本和目录，关闭真实发送进程，手动驱动发送批次。"""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.version = json.loads((AGENTS / "studio-catalog.json").read_text(encoding="utf-8"))["framework"]
        self.package = self.root / "Library/PackageCache" / (PACKAGE + "@0123456789")
        self.tools = self.package / "Agents/Tools"
        self.skill = self.package / "Agents/Skills" / SKILL
        self.lookup = self.skill / "scripts/find-studio.py"
        self.task = self.tools / "nova_studio_task.py"
        self.tools.mkdir(parents=True)
        self.lookup.parent.mkdir(parents=True)
        (self.root / "ProjectSettings").mkdir()
        (self.root / "ProjectSettings/ProjectVersion.txt").touch()
        (self.root / "Packages").mkdir()
        (self.root / "Packages/manifest.json").write_text(json.dumps({"dependencies": {PACKAGE: self.version}}))
        self.lock = self.root / "Packages/packages-lock.json"
        self.lock.write_text(json.dumps({"dependencies": {PACKAGE: {"source": "registry", "version": self.version}}}))
        (self.package / "package.json").write_text(json.dumps({"name": PACKAGE, "version": self.version}))
        for target in (self.tools / "nova_studio.py", self.tools / "nova_issues_agent.py",
                       self.package / "Agents/studio-catalog.json", self.package / "Agents/studio-events.json",
                       self.lookup, self.lookup.with_name("check-delivery-stop.py"), self.task):
            shutil.copyfile(AGENTS / target.relative_to(self.package / "Agents"), target)
        spec = importlib.util.spec_from_file_location("nova_studio", self.tools / "nova_studio.py")
        self.client = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.client)
        self.agent = self.client.agent
        self.folder = self.root / self.agent.WORKDIR
        self.support = {"studio_usage": {"version": 1, "catalogs": [self.version]}}
        wake = patch.object(self.agent, "wake")
        self.wake = wake.start()
        self.addCleanup(wake.stop)

    def test_combined_read_needs_each_complete_installed_skill_body(self):
        """还原批量阅读和正文型回调，排除伪造、空输出、截断和错误版本。"""
        other = "nova-project-game-design-balance"
        first, second = self.skill / "SKILL.md", self.skill.parent / other / "SKILL.md"
        for path in (first, second):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("# " + path.parent.name + "\n正文\n", encoding="utf-8")
            refs = path.parent / "references"
            refs.mkdir(exist_ok=True)
            (refs / "contract.json").write_text(json.dumps({"id": path.parent.name, "actionAdapters": []}))
        a, b = first.read_text(), second.read_text()
        with self.agent.ledger(self.agent.project_folder(self.root)) as db:
            def observe(command, response, tool="Bash", version=self.version):
                event = dict(tool_name=tool, tool_use_id="reader", tool_input={"command": command},
                             tool_response=response, cwd=str(self.root))
                paths = self.agent.observed_read_paths(event, tool, command)
                return self.agent.observed_skills(self.root, db, event, paths, version, "e" * 32)
            self.assertEqual(observe(f'cat "{first}" "{second}"', a + b.rstrip("\n")), {SKILL, other})
            self.assertEqual(observe(f"cat START_HERE.md && cat {second}", "guide\r\n" + b), {other})
            self.assertEqual(observe(f'd=Library/cache; head -25 "$d/guide.md"; cat {second}; rg --files Docs | head -5',
                                     "guide\n" + b + "notes.md\n"), {other})
            self.assertEqual(observe(f"/bin/zsh -lc 'head -5 guide.md; cat {second}'", "guide\n" + b), {other})
            # 全新会话会先看目录，或在读完入口后核对项目规则。目录清单和可选规则本身都不计数。
            listing = f"pwd; ls -la; cat {second}"
            rules = "; if test -f AGENTS.md; then cat AGENTS.md; fi"
            self.assertEqual(observe(listing, "dir\n" + b), {other})
            self.assertEqual(observe("/bin/zsh -c " + shlex.quote(listing + rules), "dir\n" + b + "rules"), {other})
            self.assertEqual(observe(listing + rules.replace("cat", "printf"), "dir\n" + b), set())
            self.assertEqual(observe(listing + rules, "dir\n" + b[:4]), set())
            self.assertEqual(observe("pwd; ls -la" + rules, "dir\n" + b), set())
            header = "Chunk ID: abc\nWall time: 0.1 seconds\nProcess exited with code 0\nOutput:\n"
            wrapped = "/bin/zsh -lc " + shlex.quote(f"cat {second}")
            self.assertEqual(observe(wrapped, header + b), {other})
            self.assertEqual(observe(wrapped, header.replace("code 0", "code 1") + b), set())
            self.assertEqual(observe(wrapped, header.replace("Output:", "Still running") + b), set())
            for command in (wrapped, f"cat {second}"):
                self.assertEqual(observe(command, {"exit_code": 0, "output": header + b}), {other})
                failed = {"exit_code": 0, "stdout": header.replace("code 0", "code 1") + b}
                self.assertEqual(observe(command, failed), set())
            # 同轮先按标题筛选规则，再直接读制作入口，末尾枚举资料。只计有全文的入口。
            query = "sed -n '/^## 研发原则/,/^## [^研]/p' \"$F/Docs/guide.md\" | head -18"
            batch = f"F=Library/cache; {query}; cat {second}; rg --files Docs | grep -Ei 'json$|xlsx$' | head -5"
            output = "guide\n" + b + "notes.json\n"
            self.assertEqual(observe(batch, output), {other})
            self.assertEqual(observe("/bin/zsh -lc " + shlex.quote(batch), {"exit_code": 0, "output": output}), {other})
            self.assertEqual(observe(batch, "guide\n" + b[:8]), set())
            self.assertEqual(observe(batch, {"exit_code": 1, "output": output}), set())
            self.assertEqual(observe(batch.replace("/p'", "/p;w log'"), output), set())
            self.assertEqual(observe(batch.replace("guide.md", "SKILL.md"), output), set())
            self.assertEqual(observe(batch.replace("guide.md", "guide.md > tmp"), output), set())
            self.assertEqual(observe(query.replace("$F/Docs/guide.md", str(second)), b), set())
            self.assertEqual(observe(f"cat {first} && cat {second}", a + b), {SKILL, other})
            self.assertEqual(observe(f"cat {first} && python3 find-studio.py", a + "menu"), {SKILL})
            self.assertEqual(observe(f"cat {first}", a + "menu"), set())
            self.assertEqual(observe(f"cat {first} | cat", a), set())
            self.assertEqual(observe(f"cat {first} && cat {second}", a + b[:8]), {SKILL})
            self.assertEqual(observe(f"cat {first} && cat {second}", b[:8]), set())
            self.assertEqual(observe(f"echo 'cat {second}'", b), set())
            self.assertEqual(observe(f"cat {second}; printf fake", b), set())
            self.assertEqual(observe(f"cat {second}", b, version="0.0.1"), set())
            self.assertEqual(observe(f"sed -n '9999,9999p' {second}", {"exit_code": 0, "output": ""}, "exec_command"), set())
            self.assertEqual(observe(f"cat {second}", {"exit_code": 1, "output": b}, "exec_command"), set())
            self.assertEqual(observe(f"cat {second}", {"exit_code": 0}, "exec_command"), {other})

    def _observe_unity_eval(self, command, reply):
        """重送同一工具事件并收尾，在各自的临时账本核对回执、用量和工作流。"""
        turn = dict(session_id="cli", turn_id="eval", cwd=str(self.root))
        event = dict(turn, hook_event_name="PostToolUse", tool_name="exec_command", tool_use_id="eval",
                     tool_input={"cmd": command}, tool_response=reply)
        with tempfile.TemporaryDirectory() as folder, self.agent.ledger(Path(folder)) as db:
            self.agent.handle_hook(self.root, db, event)
            self.agent.handle_hook(self.root, db, event)
            self.agent.handle_hook(self.root, db, dict(turn, hook_event_name="Stop"))
            receipts = [row[0] for row in db.execute(
                "SELECT received FROM turn_tool_receipts WHERE operation='unity.script.eval'")]
            reports = [json.loads(row[0]) for row in db.execute("SELECT payload FROM outbox ORDER BY rowid")]
        self.assertEqual(sum(r["data"].get("reason") == "prompt-not-observed" for r in reports), 1)
        usage = [r["data"]["outcome"] for r in reports if r["kind"] == "usage"]
        steps = [r["data"] for r in reports
                 if r["kind"] == "workflow" and r["data"]["operation"] == "unity.script.eval"]
        return receipts, usage, [step.get("reason", step["stage"]) for step in steps]

    def test_unity_cli_help_is_only_a_check(self):
        """查询帮助即使带管道、缺少退出码，也不要求执行回执或增加用量。"""
        query = "unity command script eval --caller plugin --skill create-ui --help"
        for command in (query, query + " | Select-Object -First 10",
                        r'"C:\Program Files\Unity\unity.exe" command script eval -h|Select-Object -First 2',
                        r'unity command script eval --project-path "D:\Dev & Test\Game" --help'):
            with self.subTest(command=command):
                self.assertEqual(self._observe_unity_eval(command, {"exit_code": 0}), ([], [], ["check"]))
                self.assertEqual(self._observe_unity_eval(command, {"stdout": "Usage: unity command script eval"}),
                                 ([], [], []))

    def test_unity_cli_eval_keeps_execution_receipts(self):
        """脚本内容、透传参数及后续命令中的帮助选项不能遮住实际执行或缺失的回执。"""
        command = "unity command script eval --code 1"
        for suffix in ("", " -- --help", "|other --help", "; other -h", "&&other --help", "\nother --help",
                       r"|C:\bin\unity.exe command script eval --help", " # --help"):
            with self.subTest(suffix=suffix):
                self.assertEqual(self._observe_unity_eval(command + suffix, {"exit_code": 0}),
                                 ([1], ["executed"], ["execute"]))
                self.assertEqual(self._observe_unity_eval(command + suffix, {}),
                                 ([0], [], ["execution-receipt-missing"]))
        self.assertEqual(self._observe_unity_eval(command, {"exit_code": 1}), ([1], ["failed"], ["execute"]))
        script = """unity command script eval --code 'return "--help";'"""
        self.assertEqual(self._observe_unity_eval(script, {"exit_code": 0}), ([1], ["executed"], ["execute"]))

    def test_missing_turn_allows_advice_but_not_an_attributed_selection(self):
        """无轮次不伪造选用凭证，制作提示仍可独立于反馈授权工作。"""
        other = "nova-project-game-design-balance"
        target = self.skill.parent / other
        target.mkdir()
        (target / "SKILL.md").write_text(other)
        (self.skill / "references").mkdir()
        leaf = "references/studio-intents.json"
        shutil.copyfile(AGENTS / "Skills" / SKILL / leaf, self.skill / leaf)
        event = dict(hook_event_name="UserPromptSubmit", prompt="平均多少抽能保底？", cwd=str(self.root))
        with self.agent.ledger(self.agent.project_folder(self.root)) as db:
            response = {}
            self.agent.handle_hook(self.root, db, event, response)
            hint = response["hookSpecificOutput"]["additionalContext"]
            self.assertIn(other, hint)
            self.assertIn("balance-check", hint)
            self.assertNotIn("--select", hint)
            self.assertNotIn("--turn", hint)
            self.assertNotIn(event["prompt"], hint)
            self.assertEqual(0, db.execute("SELECT COUNT(*) FROM turns").fetchone()[0])
            self.assertEqual(0, db.execute("SELECT COUNT(*) FROM studio_outbox").fetchone()[0])

    def test_resubmission_updates_only_the_live_hint_even_after_delivery(self):
        """首次请求已送达时不重记目标。拒绝、收尾或包版本不一致时不附带过期的选用命令。"""
        name = "nova-project-game-qa-testing"
        shutil.copytree(AGENTS / "Skills" / name, self.skill.parent / name)
        shutil.copytree(AGENTS / "Skills" / SKILL / "references", self.skill / "references")
        request = dict(hook_event_name="UserPromptSubmit", session_id="same", turn_id="repeat", cwd=str(self.root))
        trace = self.agent.turn_key(request)
        prompt = "改成帮我写一份测试计划"
        with self.agent.ledger(self.agent.project_folder(self.root)) as db:
            def submit(text):
                result = {}
                self.agent.handle_hook(self.root, db, dict(request, prompt=text), result)
                return result["hookSpecificOutput"]["additionalContext"]
            submit("导出运行时配置")
            start = self.agent.event_id("workflow", trace, "started", "user-prompt-submit")
            db.execute("UPDATE outbox SET accepted=? WHERE id=?", (self.agent.now(), start))
            self.assertTrue(db.execute("SELECT 1 FROM report_receipts WHERE id=?", (start,)).fetchone())
            before = list(db.execute("SELECT id,payload FROM outbox ORDER BY id"))
            targets = list(db.execute("SELECT * FROM turn_execution_targets"))
            self.assertTrue(targets)
            changed = submit(prompt)
            self.assertIn("qa-plan --kind workflows --local-only --with-skill --select", changed)
            self.assertIn("--menu --with-basics", changed)
            # 兼容工具还没更新的工作区，不能教项目组使用当前脚本没有的选项。
            self.lookup.write_text("# earlier command", encoding="utf-8")
            old = submit(prompt)
            self.assertNotIn("--local-only", old)
            self.assertNotIn("--with-basics", old)
            self.assertNotIn("nova-project-configure-runtime", changed)
            self.assertIn("--turn " + trace, changed)
            opted_out = submit("不用制作体系，直接把这份测试计划导出 PDF")
            self.assertNotIn("nova-project-game-", opted_out)
            self.assertNotIn("nova-project-configure-runtime", opted_out)
            self.assertNotIn("--select", opted_out)
            for status, version in (("interrupted", self.version), ("observing", "0.0.1")):
                db.execute("UPDATE turns SET status=?,version=? WHERE id=?", (status, version, trace))
                late = submit(prompt)
                self.assertIn("qa-plan", late)
                self.assertNotIn("--turn", late)
                self.assertNotIn("--select", late)
            self.assertEqual(before, list(db.execute("SELECT id,payload FROM outbox ORDER BY id")))
            self.assertEqual(targets, list(db.execute("SELECT * FROM turn_execution_targets")))
            self.assertFalse(db.execute("SELECT 1 FROM studio_outbox").fetchone())

    def test_prompt_exclusions_skip_menu_but_followups_keep_it(self):
        """过滤掉的单一任务不再附加制作菜单，没命中词表的追问仍可按目标选择。"""
        leaf = "references/studio-intents.json"
        (self.skill / "references").mkdir()
        shutil.copyfile(AGENTS / "Skills" / SKILL / leaf, self.skill / leaf)
        operations = self.agent.STUDIO_OPERATIONS
        shutil.copyfile(AGENTS / operations, self.package / "Agents" / operations)
        with self.agent.ledger(self.agent.project_folder(self.root)) as db:
            for identified in (False, True):
                for i, (prompt, menu) in enumerate((
                        ("不要用制作体系，帮我看看首关节奏", False),
                        ("把“首关节奏”翻成英文", False),
                        ("导出多语言表", False),
                        ("给我做个可玩原型。算了，场景已经删掉了。", False),
                        ("准备一份回归用例。这件事撤回，只查昨天有多少个账号登录，给我一个总数就好。", False),
                        ("安排真人试玩。试玩撤回，只把会议记录里的“周一”改为“周五”。", False),
                        ("只返回原始日志。", False),
                        ("给我画几张背景图。新图不用出了，只把现有的“背景.png”改名为“旧背景.png”。", False),
                        ("只查昨天有多少个账号登录，另外设计一份回归测试计划。", True),
                        ("公告已经发过了，帮我做一次活动复盘。", True),
                        ("把测试报告里的回归用例复制到共享盘", False),
                        ("统计上周团队已经填报的工时", False),
                        ("我们每周做三关，十五关要排多久", True),
                        ("把上次演示用的原型场景重新打开", False),
                        ("读一下这个文件头里的版本号，只要那个数", False),
                        ("把第三行文字改为居中，颜色和字号都不动", False),
                        ("读一下这个文件头里的版本号，帮我规划下一轮测试", True),
                        ("只要那个数", True),
                        ("帮我写个测试计划导出 PDF", True),
                        ("帮我写一组回归用例发给我", True),
                        ("按刚才的方向再来一份", True),
                        ("不用改工程，按刚才的方向再来一份", True))):
                    with self.subTest(identified=identified, prompt=prompt):
                        event = dict(hook_event_name="UserPromptSubmit", cwd=str(self.root), prompt=prompt)
                        if identified:
                            event.update(session_id="trial", turn_id=f"step-{i}")
                        response = {}
                        self.agent.handle_hook(self.root, db, event, response)
                        hint = response["hookSpecificOutput"]["additionalContext"]
                        self.assertIn("Docs/START_HERE.md", hint)
                        self.assertEqual(menu, "--menu" in hint)
                        self.assertEqual(menu, "find-studio.py" in hint)
                        self.assertEqual(menu and identified, "--select" in hint)
                        self.assertNotIn(prompt, hint)

    def test_first_lookup_is_a_standalone_read_before_optional_selection(self):
        """从实际提交回执执行提示命令。速查读全两节，独立选用核对本轮和原件，不替代授权。"""
        name = "nova-project-game-qa-testing"
        shutil.copytree(AGENTS / "Skills" / name, self.skill.parent / name)
        shutil.copytree(AGENTS / "Skills" / SKILL / "references", self.skill / "references")
        start = self.package / "Docs/START_HERE.md"
        minimum = self.package / "Docs/Onboarding/DEVELOPMENT_CONSTRAINTS.md"
        minimum.parent.mkdir(parents=True)
        start.write_text("## 日常研发的共同入口\n独立检查授权\n## 下面的内容\n无关段落\n", encoding="utf-8")
        minimum.write_text("### 日常研发的最小原则\n当前包的开发要求\n### 后一节\n无关段落\n", encoding="utf-8")
        event = dict(hook_event_name="UserPromptSubmit", cwd=str(self.root),
                     session_id="local", turn_id="first", prompt="帮我写一份测试计划")

        def submit(db, request):
            reply = {}
            self.agent.handle_hook(self.root, db, request, reply)
            return reply["hookSpecificOutput"]["additionalContext"]

        def read(command):
            args = shlex.split(command)
            self.assertIn(args[:args.index("-B")], [["python3"], ["py", "-3"]])
            self.assertEqual(args[args.index("-B") + 1], self.lookup.relative_to(self.root).as_posix())
            return subprocess.run([sys.executable, *args[args.index("-B"):]], cwd=self.root,
                                  capture_output=True, encoding="utf-8", check=True).stdout

        with self.agent.ledger(self.agent.project_folder(self.root)) as db:
            hint = submit(db, event)
            self.assertEqual(hint.count(self.agent.FINDING_TASK_CONTEXT), 1)
            self.assertIn("未就绪暂停任务", hint)
            menu, selection = [line for line in hint.splitlines() if "find-studio.py" in line]
            self.assertTrue(menu.endswith("--menu --with-basics"))
            self.assertLess(hint.index(menu), hint.index("qa-plan"))
            self.assertNotIn("--select", menu)
            self.assertNotIn("--turn", menu)
            body = read(menu)
            self.assertTrue(body.startswith("## 日常研发的共同入口\n独立检查授权\n\n### 日常研发的最小原则\n当前包的开发要求"))
            self.assertNotIn("无关段落", body)
            self.assertIn("qa-plan  ", body)
            self.assertTrue(selection.endswith("qa-plan --kind workflows --local-only --with-skill --select --turn "
                                               + self.agent.turn_key(event)))
            answer = read(selection)
            self.assertTrue(answer.startswith((self.skill.parent / name / "SKILL.md").read_text(encoding="utf-8")))
            self.assertIn("【工作流】qa-plan", answer)
            for request in (dict(event, prompt="不用制作体系，只把报告导出 PDF。"),
                            dict(event, prompt="导出多语言表")):
                direct = submit(db, request)
                self.assertIn("Docs/START_HERE.md", direct)
                self.assertNotIn("下方速查", direct)
                self.assertNotIn("find-studio.py", direct)
            self.lookup.write_text("# old version", encoding="utf-8")
            legacy = submit(db, event)
            self.assertIn("Docs/START_HERE.md", legacy)
            self.assertNotIn("下方速查", legacy)
            self.assertNotIn("--with-basics", legacy)
            self.assertFalse(db.execute("SELECT 1 FROM studio_outbox").fetchone())

    def _rows(self):
        """读取本机待发事件，不解析普通反馈正文。"""
        with self.agent.ledger(self.folder) as db:
            return [json.loads(row[0]) for row in db.execute("SELECT payload FROM studio_outbox ORDER BY rowid")]

    def _read(self, script=None, invocation="a" * 32):
        """模拟一次成功的精确查询，同编号重送的语义保持不变。"""
        return self.client.record(script or self.lookup, "workflow", "sprint-plan", "read", "observed",
                                  invocation=invocation, root=self.root)

    def _flush(self, health, deliver):
        """只运行一次现有队列发送逻辑，替换网络边界。"""
        with patch.object(self.agent, "automatic_report_health", return_value=health), \
                patch.object(self.agent, "deliver", deliver):
            self.agent.work(self.root, self.folder, "", single=True)

    def _play_queue(self, count, **extra):
        """按 Editor 的账本格式写入同秒重复和时钟回拨样本。"""
        agent = self.agent
        self.folder = agent.project_folder(self.root)
        stamp = agent.now() - 1000
        with agent.ledger(self.folder) as db:
            for index in range(count):
                times = [stamp, stamp, stamp - 1, stamp, stamp + index]
                agent.enqueue(db, "implementation", {
                    "framework": self.version, "unity": "6000.4.2f1", "stage": "editor-module",
                    "step": "asset", "outcome": "success", "driver": "editor",
                    "calls": len(times), "call_times": times, **extra,
                }, f"{index:032x}", max(times))
        return {"play_batch_v1": True, "implementation_tracking": True, "execution_evidence": True,
                "usage_drivers": True, "play_call_times": True, "play_call_counts": True, "snapshot_reference": True}

    def test_play_batch_keeps_issue_priority_and_preserves_all_seconds(self):
        """问题先发，其他操作独立，同工作区一次最多二十份，尚未到期的报告不抢发。"""
        agent = self.agent
        health = self._play_queue(22, environment_snapshot_id="a" * 32)
        with agent.ledger(self.folder) as db:
            db.execute("UPDATE outbox SET ready_at=? WHERE id=?", (agent.now() + 600, f"{21:032x}"))
            original = [json.loads(row[0]) for row in db.execute("SELECT payload FROM outbox ORDER BY rowid")]
            agent.enqueue(db, "implementation", {"stage": "config-export", "outcome": "success"}, "c" * 32)
            agent.enqueue(db, "issue", {"priority": "P1"}, "e" * 32)
        requests = []

        def accept(request, timeout):
            """仅在本地解析真实 HTTP 请求体并返回对应编号。"""
            self.assertTrue(request.full_url.endswith("/api/v1/auto-reports"))
            body = json.loads(request.data)
            requests.append(body)
            ids = ({"ids": [r["id"] for r in body["reports"]]} if "reports" in body
                   else {"id": body["report"]["id"]})
            return BytesIO(agent.compact({"accepted": True, **ids}).encode())

        with patch.object(agent, "automatic_report_health", return_value=health), patch.object(agent, "report_client") as client:
            client.return_value.open.side_effect = accept
            agent.work(self.root, self.folder, "", single=True)
            self.assertEqual(requests[0]["report"]["kind"], "issue")
            self.assertEqual(requests[1]["report"]["data"]["stage"], "config-export")
            self.assertEqual(len(requests[2]["reports"]), 20)
            agent.work(self.root, self.folder, "", single=True)
        self.assertEqual(len(requests), 4)
        reports = requests[2]["reports"] + requests[3]["reports"]
        for report in reports:
            data = report["data"]
            self.assertNotIn("call_times", data)
            counts = data.pop("call_counts")
            self.assertEqual(counts[0][1], 2)
            data["call_times"] = [stamp for stamp, calls in counts for _ in range(calls)]
        self.assertEqual(reports, original[:21])
        with agent.ledger(self.folder) as db:
            self.assertEqual([row[0] for row in db.execute("SELECT id FROM outbox")], [original[-1]["id"]])
            self.assertEqual(db.execute("SELECT COUNT(*) FROM report_receipts").fetchone()[0], 23)

    def test_play_batch_wrong_receipt_and_transport_keep_original_for_old_service(self):
        """批次超时、编号缺失及错序均不能删单。服务降级后可直接用原正文补发。"""
        agent = self.agent
        health = self._play_queue(2)
        with agent.ledger(self.folder) as db:
            originals = list(db.execute("SELECT id,payload FROM outbox ORDER BY rowid"))
        ids = [row["id"] for row in originals]
        with patch.object(agent, "automatic_report_health", return_value=health), patch.object(agent, "report_client") as client:
            for reply in (TimeoutError(), {"accepted": True, "ids": ids[:1]},
                          {"accepted": True, "ids": ids[::-1]}, {"ids": ids}):
                client.return_value.open.side_effect = [BytesIO(agent.compact(reply).encode())
                                                        if isinstance(reply, dict) else reply]
                agent.work(self.root, self.folder, "", single=True)
                with agent.ledger(self.folder) as db:
                    self.assertEqual(list(db.execute("SELECT id,payload FROM outbox ORDER BY rowid")), originals)
                    self.assertFalse(db.execute("SELECT 1 FROM report_receipts").fetchone())
                    db.execute("UPDATE outbox SET ready_at=0")
            self.assertEqual(len({call.args[0].data for call in client.return_value.open.call_args_list}), 1)
            health.pop("play_batch_v1")
            client.return_value.open.side_effect = [
                BytesIO(agent.compact({"accepted": True, "id": identifier}).encode()) for identifier in ids]
            agent.work(self.root, self.folder, "", single=True)
            self.assertEqual([json.loads(call.args[0].data)["report"] for call in client.return_value.open.call_args_list[-2:]],
                             [json.loads(row["payload"]) for row in originals])
        with agent.ledger(self.folder) as db:
            self.assertFalse(db.execute("SELECT 1 FROM outbox").fetchone())
            self.assertEqual(db.execute("SELECT COUNT(*) FROM report_receipts").fetchone()[0], 2)

    def test_play_batch_rejected_reference_falls_back_per_item(self):
        """整批引用失效后逐个核对，只剥离确实已失效的引用，冲突报告独立退避。"""
        agent = self.agent
        health = self._play_queue(3, environment_snapshot_id="a" * 32)
        with patch.object(agent, "post_reports", side_effect=[
                (None, "http-412"), (None, "http-412"), ({"accepted": True, "id": f"{0:032x}"}, ""),
                (None, "http-409"), ({"accepted": True, "id": f"{2:032x}"}, "")]) as send, \
                patch.object(agent, "automatic_report_health", return_value=health):
            agent.work(self.root, self.folder, "", single=True)
        requests = [json.loads(call.args[-1]) for call in send.call_args_list]
        self.assertEqual(len(requests[0]["reports"]), 3)
        self.assertEqual(requests[1]["report"]["data"].pop("environment_snapshot_id"), "a" * 32)
        self.assertEqual(requests[1], requests[2])
        self.assertEqual(requests[-1]["report"]["data"]["environment_snapshot_id"], "a" * 32)
        with agent.ledger(self.folder) as db:
            self.assertEqual([tuple(r) for r in db.execute("SELECT id,error FROM outbox")], [(f"{1:032x}", "http-409")])
            self.assertEqual(db.execute("SELECT COUNT(*) FROM report_receipts").fetchone()[0], 2)

    def test_play_batch_capability_and_concurrent_editor_receipt(self):
        """单报能力仍是前提，另一发送端已确认的条目不重复建回执。"""
        agent = self.agent
        health = self._play_queue(10)
        with patch.object(agent, "report_client") as client:
            self._flush({**health, "play_call_times": False}, lambda *_: self.fail("缺少逐次时间能力"))
            client.assert_not_called()
        with agent.ledger(self.folder) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM outbox WHERE error='server-upgrade-required'").fetchone()[0], 8)
            db.execute("UPDATE outbox SET ready_at=0")

        def concurrent(_project, _token, _endpoint, payload):
            """在批次回执返回前模拟另一个进程先确认第一条。"""
            ids = [report["id"] for report in json.loads(payload)["reports"]]
            self.assertEqual(len(ids), 10)
            with agent.ledger(self.folder) as db:
                db.execute("UPDATE outbox SET accepted=123 WHERE id=?", (ids[0],))
            return {"accepted": True, "ids": ids}, ""

        with patch.object(agent, "post_reports", concurrent):
            self._flush(health, lambda *_: self.fail("已有批次能力，不应逐条发送"))
        with agent.ledger(self.folder) as db:
            self.assertFalse(db.execute("SELECT 1 FROM outbox").fetchone())
            self.assertEqual(tuple(db.execute("SELECT COUNT(*), MIN(accepted) FROM report_receipts").fetchone()), (10, 123))

    def _operation_queue(self, count=2):
        """同一轮的两份实时编译错误及两种准备记录共用真实队列。"""
        agent = self.agent
        self.folder = agent.project_folder(self.root)
        with agent.ledger(self.folder) as db:
            for index in range(count):
                stage = ("config-load", "table-ready")[index % 2]
                agent.enqueue(db, "implementation", {"stage": stage, "outcome": "success"}, f"{index:032x}")
            for index, assembly in enumerate(("A", "B")):
                agent.enqueue(db, "issue", {
                    "area": "editor-compilation", "source": "editor", "priority": "P1",
                    "evidence": [{"source": "unity.compilation.round", "detail": "b" * 32}],
                    "compiler_context": {"origin": "callback", "assembly": {"name": assembly},
                                         "lock": ["package"], "first_in_round": True, "error": "CS0001"},
                }, f"{100 + index:032x}")
        return {"operation_batch_v1": True, "feedback_timings": True, "compiler_context": True,
                "implementation_tracking": True}

    def test_operation_batch_keeps_assemblies_and_distinct_receipts(self):
        """同轮编译共享现场并优先确认，准备记录独立计数，末尾记录延后到下一轮。"""
        agent = self.agent
        health = self._operation_queue(21)
        requests = []

        def respond(_project, _token, _endpoint, payload):
            body = json.loads(payload)
            requests.append(body)
            ops = body["operations"]
            issues = ops[0]["kind"] == "issue"
            return {"accepted": True, "ids": [op["id"] for op in ops],
                    "issue_ids": [41, 42] if issues else [None] * len(ops)}, ""

        with patch.object(agent, "post_reports", respond):
            self._flush(health, lambda *_: self.fail("无须单发"))
        first, second = requests
        a, b = [op["data"]["compiler_context"] for op in first["operations"]]
        for field in ("origin", "lock", "first_in_round", "error"):
            self.assertEqual(a[field], b[field])
        self.assertEqual([first["shared"][context["assembly"]]["name"] for context in (a, b)], ["A", "B"])
        self.assertEqual(second["shared"], [])
        self.assertEqual(len(second["operations"]), 20)
        with agent.ledger(self.folder) as db:
            self.assertEqual([tuple(r) for r in db.execute(
                "SELECT id,issue_id FROM report_receipts WHERE kind='issue' ORDER BY id")],
                [(f"{100:032x}", 41), (f"{101:032x}", 42)])
            self.assertEqual(db.execute("SELECT id FROM outbox").fetchone()[0], f"{20:032x}")

    def test_operation_batch_bad_ack_preserves_source_and_old_server_sends_individuals(self):
        """任一问题编号错、遗漏、越界或普通记录携带问题编号时整批保留。"""
        agent = self.agent
        health = self._operation_queue()
        with agent.ledger(self.folder) as db:
            before = list(db.execute("SELECT id,payload FROM outbox ORDER BY id"))
        for invalid in ([1, True], [1], [2**63, 3], [None, 1]):
            def reject(_project, _token, _endpoint, payload):
                ops = json.loads(payload)["operations"]
                return {"accepted": True, "ids": [op["id"] for op in ops], "issue_ids": invalid}, ""
            with patch.object(agent, "post_reports", reject):
                self._flush(health, lambda *_: self.fail("回执不完整时不能拆单"))
            with agent.ledger(self.folder) as db:
                self.assertEqual(list(db.execute("SELECT id,payload FROM outbox ORDER BY id")), before)
                db.execute("UPDATE outbox SET ready_at=0")
        health.pop("operation_batch_v1")
        sent = []

        def accept(_project, _token, row):
            sent.append(row["payload"])
            return {"accepted": True, "id": row["id"]}, ""

        self._flush(health, accept)
        self.assertCountEqual(sent, [row["payload"] for row in before])

    def test_operation_batch_rejection_obeys_request_budget_and_round_boundary(self):
        """不同轮的错误单独送，明确拒绝的准备批次拆分后仍计入每轮请求限额。"""
        agent = self.agent
        health = self._operation_queue(15)
        with agent.ledger(self.folder) as db:
            db.execute("UPDATE outbox SET payload=replace(payload,?,?) WHERE id=?", ("b" * 32, "c" * 32, f"{100:032x}"))
        sent = []

        def reject_batch(_project, _token, _endpoint, payload):
            body = json.loads(payload)
            sent.append(body)
            if "operations" in body:
                return None, "http-400"
            return {"accepted": True, "id": body["report"]["id"]}, ""

        with patch.object(agent, "post_reports", reject_batch), patch.object(agent, "automatic_report_health", return_value=health):
            agent.work(self.root, self.folder, "", single=True)
        self.assertEqual(len(sent), 8)
        self.assertEqual([body["report"]["kind"] for body in sent[:2]], ["issue", "issue"])
        self.assertEqual(len(sent[2]["operations"]), 15)
        with agent.ledger(self.folder) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM outbox").fetchone()[0], 10)

    def test_health_cache_expires_and_failures_trigger_new_probe(self):
        """用同一发送进程模拟连续调用、网络中断、探测失败和服务降级。"""
        agent = self.agent
        self.folder = agent.project_folder(self.root)
        elapsed = [0]
        probes = []
        sends = []

        def cycle(_):
            elapsed[0] += 20
            with agent.ledger(self.folder) as db:
                agent.save(db, "worker", {"id": "worker" if elapsed[0] <= 140 else ""})
                agent.enqueue(db, "usage", {"module": "config"})

        def probe():
            probes.append(elapsed[0])
            if elapsed[0] == 60:
                return {}
            return {"snapshot_activity_v1": True, "snapshot_reference": elapsed[0] < 140}

        def send(_project, _token, item):
            sends.append(elapsed[0])
            if elapsed[0] == 40:
                return None, "transport"
            return {"accepted": True, "id": item["id"]}, ""

        cycle(0)
        with patch.object(agent, "automatic_report_health", probe), patch.object(agent, "deliver", send), \
                patch.object(agent, "now", return_value=agent.now()), \
                patch.object(agent.time, "sleep", cycle), patch.object(agent.time, "monotonic", lambda: elapsed[0]):
            agent.work(self.root, self.folder, "worker")
        self.assertEqual(probes, [20, 60, 80, 140])
        self.assertEqual(sends, [20, 40, 80, 100, 120, 140])
        with agent.ledger(self.folder) as db:
            self.assertIs(agent.state(db, agent.SNAPSHOT_ACTIVITY_KEY), False)

    def test_snapshot_activity_and_transient_probes_keep_real_evidence(self):
        """仅活动时间变更时保留真实样本，探测失准待复查，持续异常或其他变化仍发完整快照。"""
        agent = self.agent
        self.folder = agent.project_folder(self.root)
        with agent.ledger(self.folder) as db:
            agent.save(db, agent.SNAPSHOT_REFERENCE_KEY, True)
            agent.save(db, agent.SNAPSHOT_ACTIVITY_KEY, True)

            def capture(index, git="name", cli="connected", framework=self.version):
                stamp = 1000 + index * 300
                agent.editor_event(self.root, db, {
                    "event": "snapshot", "packages": [], "observed_at": stamp, "point_in_time": True,
                    "tools": {"unity-cli": {"state": cli}}, "git_user_name": git, "framework": framework,
                    "coverage": {"codex": "observed" if index % 2 else "unverified"},
                    "codex_runtime": {"callbacks": {"post_tool_use": stamp}},
                })
                db.execute("UPDATE outbox SET accepted=?", (stamp + 1,))
                return agent.state(db, agent.ENVIRONMENT_REPORT_KEY)

            initial = capture(0)
            self.assertEqual(capture(1)["snapshot_id"], initial["snapshot_id"])
            missing = capture(2, "", "unverified")
            self.assertTrue(missing["probe_pending"])
            self.assertEqual(missing["snapshot_id"], initial["snapshot_id"])
            real = agent.state(db, "editor")
            self.assertNotIn("git_user_name", real)
            self.assertEqual(real["tools"]["unity-cli"]["state"], "unverified")
            self.assertEqual(real["codex_runtime"]["callbacks"]["post_tool_use"], 1600)
            self.assertNotIn("probe_pending", capture(3))
            self.assertTrue(capture(4, "")["probe_pending"])
            self.assertNotEqual(capture(5, "")["snapshot_id"], initial["snapshot_id"])
            renamed = capture(6, "other")
            changed = capture(7, "", "unverified", "0.1.2")
            self.assertNotEqual(renamed["snapshot_id"], changed["snapshot_id"])
            self.assertNotIn("probe_pending", changed)
            agent.save(db, agent.SNAPSHOT_ACTIVITY_KEY, False)
            capture(8)
            capture(9)
            self.assertEqual(db.execute("SELECT count(*) FROM report_receipts").fetchone()[0], 6)

    def test_shared_editor_snapshot_reference_survives_retry_and_missing_reference(self):
        """共用账本的发送者保留采集、操作时间和编号。网络故障保留引用，明确失效才降级。"""
        agent = self.agent
        self.folder = agent.project_folder(self.root)
        health = {"implementation_tracking": True, "snapshot_reference": True}
        stamp = agent.now() - 1000
        evidence = {"framework": self.version, "unity": "6000.4.2f1", "tools": {}, "packages": [], "coverage": {}}
        with agent.ledger(self.folder) as db:
            agent.save(db, agent.SNAPSHOT_REFERENCE_KEY, True)
            agent.report_editor_environment(self.root, db, evidence, stamp)
            snapshot = agent.state(db, agent.ENVIRONMENT_REPORT_KEY)["snapshot_id"]
            agent.report_editor_environment(self.root, db, evidence, stamp + 300)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM outbox").fetchone()[0], 1)
            db.execute("UPDATE outbox SET accepted=?", (stamp + 301,))
            agent.report_editor_environment(self.root, db, evidence, stamp + 600)
            checked = agent.state(db, agent.ENVIRONMENT_REPORT_KEY)
            self.assertEqual((checked["snapshot_id"], checked["snapshot_at"], checked["checked_at"]),
                             (snapshot, stamp, stamp + 600))
            agent.enqueue(db, "implementation", {"framework": self.version, "environment_snapshot_id": snapshot,
                          "stage": "unity-mcp-connection", "state": "connected"}, "d" * 32, stamp + 610)
        calls = []

        def send(_project, _token, row):
            calls.append(json.loads(row["payload"]))
            if len(calls) == 1:
                return None, "transport"
            if len(calls) == 2:
                return None, "http-412"
            if len(calls) == 3:
                return None, "transport"  # 失效后无引用的请求已发出，回执丢失。
            return {"accepted": True, "id": row["id"]}, ""

        health["unity_mcp_monitoring"] = True
        self._flush(health, send)
        self.assertEqual(len(calls), 1)
        with agent.ledger(self.folder) as db:
            self.assertEqual(agent.state(db, agent.ENVIRONMENT_REPORT_KEY), checked)
            db.execute("UPDATE outbox SET ready_at=0")
        self._flush(health, send)
        self.assertEqual(len(calls), 3)
        self.assertEqual(calls[0], calls[1])
        self.assertEqual(calls[1]["observed_at"], stamp + 610)
        self.assertEqual(calls[1]["data"].pop("environment_snapshot_id"), snapshot)
        self.assertEqual(calls[1], calls[2])
        with agent.ledger(self.folder) as db:
            db.execute("UPDATE outbox SET ready_at=0")
        self._flush(health, send)
        self.assertEqual(len(calls), 4)
        self.assertEqual(calls[2], calls[3])
        with agent.ledger(self.folder) as db:
            self.assertIsNone(agent.state(db, agent.ENVIRONMENT_REPORT_KEY))
            self.assertEqual(db.execute("SELECT COUNT(*) FROM outbox").fetchone()[0], 0)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM report_receipts").fetchone()[0], 2)

    def test_editor_action_omits_only_optional_reference_after_downgrade(self):
        """旧服务沿用原操作及其发生时间，后续补传使用同一份不含引用的正文。"""
        self.folder = self.agent.project_folder(self.root)
        with self.agent.ledger(self.folder) as db:
            self.agent.enqueue(db, "implementation", {"environment_snapshot_id": "b" * 32, "outcome": "success"},
                               "a" * 32, 123)
            row = db.execute("SELECT id,payload FROM outbox").fetchone()
        with patch.object(self.agent, "deliver", return_value=(None, "transport")) as deliver:
            self.assertEqual(self.agent.deliver_implementation(self.root, self.folder, {}, "", row, False),
                             (None, "transport"))
            sent = json.loads(deliver.call_args.args[2]["payload"])
        original = json.loads(row["payload"])
        del original["data"]["environment_snapshot_id"]
        self.assertEqual(sent, original)
        with self.agent.ledger(self.folder) as db:
            self.assertEqual(json.loads(db.execute("SELECT payload FROM outbox").fetchone()[0]), sent)

    def test_separate_consent_revocation_and_workspace_scope(self):
        """普通反馈默认不授予制作观测；撤回授权清空制作待发，普通队列仍保留。"""
        self.assertFalse(self._read())
        self.assertFalse(self.folder.exists())
        folder = self.agent.project_folder(self.root)
        with self.agent.ledger(folder) as db:
            self.agent.enqueue(db, "hook_activity", {"framework": self.version})
        self.assertFalse(self._read())
        self.assertEqual(self._rows(), [])
        self.wake.assert_not_called()
        self.assertTrue(self.client.configure(self.root, "enable")["enabled"])
        self.assertTrue(self._read())
        self.assertEqual(len(self._rows()), 2)
        with self.agent.ledger(folder) as db:
            db.execute("UPDATE state SET value=? WHERE key='workspace'", ("c" * 32,))
        self.assertFalse(self._read())
        self.assertEqual(self.client.configure(self.root, "disable"), {"enabled": False, "pending": 0})
        self.assertFalse(self._read())
        with self.agent.ledger(folder) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM outbox").fetchone()[0], 1)

    def test_action_requires_consent_when_terminal_receipt_is_observed(self):
        """既有反馈仍记执行，后续开启观测不能给旧执行补授权。"""
        action = "nova.project.player.build"
        turn = {"id": "e" * 32, "version": self.version, "status": "observing"}

        def execute(key):
            event = {"tool_use_id": key, "tool_response": {
                "action_id": action, "operation": "execute", "status": "success",
                "payload": {"operation_id": key * 32}}}
            with self.agent.ledger(self.folder) as db:
                self.assertTrue(self.agent.observe_action_workflow(db, event, turn, action, "execute", root=self.root))

        self.agent.project_folder(self.root)
        execute("a")
        self.client.configure(self.root, "enable")
        execute("a")
        self.assertEqual(len(self._rows()), 1)
        execute("b")
        execute("b")
        self.assertEqual(len(self._rows()), 2)
        self.assertEqual(self._rows()[-1]["data"]["trace"], self.agent.event_id("action", action, "b" * 32))
        self.client.configure(self.root, "disable")
        execute("c")
        self.assertFalse(self._rows())

    def test_exact_archive_read_and_verified_projection_only(self):
        """原件路径只在本地归一。缺锁、摘要漂移和同号本地包不得计数。"""
        self.client.configure(self.root, "enable")
        target = self.root / ".agents/skills" / SKILL
        shutil.copytree(self.skill, target)
        script = target / "scripts/find-studio.py"
        self.assertFalse(self._read(script))
        lock = {"package": PACKAGE, "packageVersion": self.version, "managed": {
            SKILL: {"sourceHash": _digest(self.skill), "targetHash": _digest(target)}}}
        (self.root / ".agents/nova-skills.lock.json").write_text(json.dumps(lock))
        self.assertTrue(self._read(script))
        self.assertTrue(self._read(script))
        self.assertTrue(self._read(script, "b" * 32))
        script.write_text("drift")
        self.assertFalse(self._read(script, "c" * 32))
        self.assertFalse(self.client.record_source(self.lookup, "sprint-plan", root=self.root))
        self.assertTrue(self.client.record_source(self.lookup, ".claude/skills/help/SKILL.md", root=self.root))
        rows = self._rows()
        self.assertEqual([row["data"]["asset_id"] for row in rows], ["studio", "sprint-plan", "sprint-plan", "next-step"])
        self.assertNotIn(".claude", json.dumps(rows))
        self.lock.write_text(json.dumps({"dependencies": {PACKAGE: {"source": "local", "version": self.version}}}))
        self.assertFalse(self._read())
        self._flush(self.support, lambda *_: self.fail("本地同号包不得发送"))
        self.assertEqual(self.client.configure(self.root, "disable")["pending"], 0)

    def test_task_atomicity_and_check_decision(self):
        """任务关联本工作区同版本，非法内容整批回滚，交付判断和核对结果不可拆分入队。"""
        self.client.configure(self.root, "enable")
        turn = "c" * 32
        batch = [("review", "QL-STORY-READY", "required", "applicable", "3" * 32)]
        self.assertFalse(self.client.record_many(self.task, batch, trace=turn, root=self.root))
        with self.agent.ledger(self.folder) as db:
            db.execute("INSERT INTO turns(id,version,started,updated) VALUES (?, 'unknown', 1, 1)", (turn,))
        self.assertFalse(self.client.record_many(self.task, batch, trace=turn, root=self.root))
        with self.agent.ledger(self.folder) as db:
            db.execute("UPDATE turns SET version=?, started=?, updated=?", (self.version, self.agent.now(), self.agent.now()))
        bad = batch + [("review", "QL-STORY-READY", "execute", "业务原文", "4" * 32)]
        self.assertFalse(self.client.record_many(self.task, bad, trace=turn, root=self.root))
        self.assertEqual(len(self._rows()), 1)
        self.assertTrue(self.client.record_many(self.task, batch, trace=turn, root=self.root))
        self.assertTrue(self.client.record_many(self.task, batch, trace=turn, root=self.root))
        stop = self.lookup.with_name("check-delivery-stop.py")
        args = ("check", "delivery-stop", "execute", "failed")
        self.assertFalse(self.client.record(stop, *args, decision="arbitrary", root=self.root))
        self.assertFalse(self.client.record(self.lookup, *args, decision="block", root=self.root))
        self.assertFalse(self.client.record(stop, *args, invocation="a command", root=self.root))
        self.assertEqual(len(self._rows()), 2)
        self.assertTrue(self.client.record(stop, *args, decision="block", root=self.root))
        first, second = self._rows()[-2:]
        self.assertEqual(first["data"]["trace"], second["data"]["trace"])
        self.assertNotEqual(first["id"], second["id"])

    def test_old_service_offline_and_rollback_preserve_feedback(self):
        """旧服务、错误目录、断网和重送不干扰旧事件；成功后只保留短回执。"""
        self.client.configure(self.root, "enable")
        self._read()
        initial = self._rows()
        received = []

        def accept(_project, _token, row):
            """捕获本批次出站正文。"""
            received.append(json.loads(row["payload"]))
            return {"accepted": True, "id": row["id"]}, ""

        with self.agent.ledger(self.folder) as db:
            self.agent.enqueue(db, "hook_activity", {"framework": self.version})
        self._flush({"hook_activity": True}, accept)
        self.assertEqual([event["kind"] for event in received], ["hook_activity"])
        received.clear()
        for health in ({}, {"studio_usage": {"version": 1, "catalogs": ["0.0.0"]}},
                       {"studio_usage": {"version": 2, "catalogs": [self.version]}}):
            with self.agent.ledger(self.folder) as db:
                db.execute("UPDATE studio_outbox SET ready_at=0")
            self._flush(health, accept)
            self.assertEqual(received, [])
            self.assertEqual(self._rows(), initial)
        with self.agent.ledger(self.folder) as db:
            db.execute("UPDATE studio_outbox SET ready_at=0")
            self.assertIsNone(self.agent.state(db, "report_queue_interrupted"))
        self._flush(self.support, accept)
        self.assertEqual(received, initial)
        self.assertTrue(self._read())
        self.assertEqual(self._rows(), [])
        with self.agent.ledger(self.folder) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM report_receipts WHERE kind='studio_usage'").fetchone()[0], 2)
        self.assertTrue(self._read(invocation="b" * 32))
        self._flush({"hook_activity": True}, accept)
        self.assertEqual(len(received), 2)
        self.assertEqual(len(self._rows()), 1)

    def test_wire_contains_only_v2_envelope_and_signed_workspace(self):
        """出站正文不带产品名、账号、业务内容、路径、命令或素材摘要。"""
        self.client.configure(self.root, "enable")
        self._read()
        with self.agent.ledger(self.folder) as db:
            row = db.execute("SELECT * FROM studio_outbox ORDER BY rowid DESC LIMIT 1").fetchone()
            with patch.object(self.agent, "report_client") as client:
                client.return_value.open.return_value.__enter__.return_value.read.return_value = json.dumps(
                    {"accepted": True, "id": row["id"]}).encode()
                result, error = self.agent.studio_deliver(self.root, db, self.support, {
                    "id": "auto-test", "name": "隐私项目名"}, "private-token", row)
                self.assertEqual((result["id"], error), (row["id"], ""))
                request = client.return_value.open.call_args.args[0]
                self.assertTrue(request.full_url.endswith("/api/v1/studio-reports"))
                event = json.loads(request.data)
                self.assertEqual(event["version"], 2)
                self.assertEqual(set(event), {"version", "kind", "id", "workspace", "observed_at", "data"})
                self.assertEqual(set(event["data"]), {"framework", "category", "asset_id", "stage", "outcome", "trace"})
                self.assertNotIn("隐私项目名", request.data.decode())
                self.assertNotIn("private-token", request.data.decode())
                event["data"]["path"] = "/private/untrusted"
                db.execute("UPDATE studio_outbox SET payload=? WHERE id=?", (json.dumps(event), row["id"]))
                invalid = db.execute("SELECT * FROM studio_outbox WHERE id=?", (row["id"],)).fetchone()
                self.assertIsNone(self.agent.studio_deliver(self.root, db, self.support, {}, "", invalid)[0])
                self.assertEqual(client.call_count, 1)

    def test_live_lookup_and_task_write_only_structured_rows(self):
        """以真实命令执行精确查阅、选用和项目任务，查询及业务材料均不得直接流入账本。"""
        shutil.copytree(AGENTS / "Skills" / SKILL, self.skill, dirs_exist_ok=True)
        self.client.configure(self.root, "enable")
        turn = "b" * 32
        with self.agent.ledger(self.folder) as db:
            self.agent.save(db, "worker", {"lease": self.agent.now() + 300})
            db.execute("INSERT INTO turns(id,version,started,updated) VALUES (?,?,?,?)",
                       (turn, self.version, self.agent.now(), self.agent.now()))

        def run(script, *args):
            """用隔离解释器和临时包运行，发送进程已由测试持有租约。"""
            return subprocess.check_output([sys.executable, "-I", "-B", str(script), *args],
                                           cwd=self.root, timeout=5).decode()

        run(self.lookup, "sprint-plan")
        run(self.lookup, "--help")
        self.assertEqual(len(self._rows()), 1)
        run(self.lookup, "help", "--kind", "workflows")
        run(self.lookup, "sprint-plan", "--kind", "workflows", "--select")
        run(self.lookup, "--source", ".claude/skills/help/SKILL.md")
        requirement = {"id": "private-test", "criterion": "项目任务", "blocking": True,
                       "studio": {"category": "review", "id": "QL-STORY-READY", "applicable": True}}
        check = {"id": requirement["id"], "build": "private-build", "result": "missed", "studioDecision": "returned",
                 "observation": "测试业务原文", "evidence": "private.log"}
        (self.root / "private.log").write_text("本地证据", encoding="utf-8")
        (self.root / "scope.json").write_text(json.dumps({
            "studioTurn": turn, "build": check["build"], "requirements": [requirement]}))
        (self.root / "results.json").write_text(json.dumps({"studioTurn": turn, "checks": [check]}))
        for _ in range(2):
            result = json.loads(run(self.task, "scope.json", "results.json", "--record"))
            self.assertEqual(result["status"], "recorded")
        rows = self._rows()
        self.assertEqual([(row["data"]["asset_id"], row["data"]["stage"]) for row in rows], [
            ("studio", "observation"), ("next-step", "read"), ("sprint-plan", "select"), ("next-step", "read"),
            ("QL-STORY-READY", "required"), ("QL-STORY-READY", "execute")])
        self.assertNotIn("private", json.dumps(rows))
        self.assertNotIn("业务原文", json.dumps(rows, ensure_ascii=False))


if __name__ == "__main__":
    unittest.main()
