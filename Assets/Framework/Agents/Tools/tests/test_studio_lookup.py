"""验证游戏制作手册可从公开查询命令定位，兼容旧名和项目路径。"""

import hashlib
import json
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


LOOKUP = Path(__file__).resolve().parents[2] / "Skills/nova-project-development/scripts/find-studio.py"


def run_lookup(script, *arguments, text=True, cwd=None):
    """在脚本外部的目录执行，与项目组使用已解析包的情形一致。"""
    return subprocess.run(
        [sys.executable, "-B", str(script), *arguments],
        cwd=cwd or script.parent.parent,
        capture_output=True,
        text=text,
        check=False,
    )


class StudioLookupTests(unittest.TestCase):
    """查询结果需要能从真实行复查，重名、空输入和资料损坏各有相应结果。"""

    def test_short_menu_does_not_select_or_include_explicit_only_methods(self):
        """无法靠措辞定位时，按目的选，避免把用途速查当成批量查阅。"""
        result = run_lookup(LOOKUP, "--menu")
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = result.stdout.splitlines()
        self.assertEqual(9, sum(line.startswith("[nova-project-game-") for line in lines))
        methods = {line.split()[0] for line in lines if not line.startswith("[")}
        self.assertEqual(70, len(methods))
        self.assertIn("balance-check", methods)
        self.assertFalse(methods & {"story-done", "dev-story", "launch-checklist", "day-one-patch", "hotfix"})
        self.assertEqual(2, run_lookup(LOOKUP, "--menu", "--select", "--kind", "workflows").returncode)
        self.assertEqual(2, run_lookup(LOOKUP, "--menu", "--turn", "f" * 32).returncode)

    def test_natural_language_is_a_candidate_not_an_authorization(self):
        """自然语言找到用途与原件；查到唯一候选也不能代替点名选用。"""
        query = "每次抽卡有保底，从零开始多久能换到奖励"
        result = run_lookup(LOOKUP, query, "--kind", "workflows")
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn("【工作流】balance-check", result.stdout)
        self.assertEqual(2, run_lookup(LOOKUP, query, "--kind", "workflows", "--select").returncode)
        self.assertEqual(1, run_lookup(LOOKUP, query, "--kind", "roles").returncode)

    def test_suggestions_respect_intent_boundaries_and_explicit_workflows(self):
        """直接用独立回调脚本验证只读候选、拒绝、多目标、被引用的指令和跨句背景。"""
        agents = LOOKUP.parents[3]
        tools = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))

        def suggest(text, **options):
            return [m for _, m in tools["studio_candidates"](agents, text, **options)]

        for text, want in (
                ("不要改工程，帮我准备一次真人试玩", {"playtest-report"}),
                ("这份玩法规则已写完。帮我找漏洞", {"design-review"}),
                ("整理玩家反馈，然后给新成员准备交接清单", {"playtest-report", "onboard"}),
                ("每天打十局，多久才能攒够买新道具的钱？", {"balance-check"}),
                ("抽卡第80次一定出，平均要多少抽？", {"balance-check"}),
                ("这段任务对白太生硬，帮我重写。", {"team-narrative"}),
                ("玩家总是找不到背包入口，我怎么验证？", {"playtest-report"}),
                ("把战斗系统拆成可分配的任务。", {"create-stories"}),
                ("How long to earn enough coins to upgrade?", {"balance-check"}),
                ("上次说的试玩先放下。做一轮架构评审", {"architecture-review"})):
            with self.subTest(text=text):
                self.assertTrue(want.issubset(suggest(text)), suggest(text))
        for text in ("先不要准备试玩", "只把试玩按钮往右挪", "导出掉率配置表", "不用制作体系，评审玩法规则",
                     "先不弄回归测试", "排一下周末两天的行程", "招聘排期给我一份",
                     "这个词怎么翻译：保底", "统计操作说明里提到 /hotfix 的次数", "介绍 JavaScript 原型链",
                     "确认《回归测试》的错别字", "请解释 `/launch-checklist`", "别用 /dev-story"):
            with self.subTest(text=text):
                self.assertEqual([], suggest(text))
        for name in tools["STUDIO_MANUAL"]:
            with self.subTest(name=name):
                self.assertEqual([], suggest(name))
                self.assertEqual([name], suggest(name, lookup=True))
                self.assertEqual([name], suggest("请用 /" + name))
                self.assertEqual([], suggest("不要用 /" + name))

    def test_each_implicit_workflow_is_reachable_from_its_published_purpose(self):
        """手册的用途列和入口应能互相核对，不能以正式编号作为自然语言样例。"""
        agents = LOOKUP.parents[3]
        tools = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))
        lookup = runpy.run_path(str(LOOKUP))
        entries, _ = lookup["_read_guide"](LOOKUP.parents[1] / "references", "workflows")
        for name, entry in entries.items():
            if name in tools["STUDIO_MANUAL"]:
                continue
            query = lookup["_visible_text"]([entry.cells[1]])
            with self.subTest(name=name):
                methods = tools["studio_candidates"](agents, query)
                self.assertLessEqual(len(methods), 3)
                self.assertIn(name, [m for _, m in methods])

    def test_original_name_and_three_aliases(self):
        """正式名及旧名均定位到当前手册的正式工作流和原文行。"""
        names = {"sprint-plan": "sprint-plan", "help": "next-step", "/settings": "project-settings",
                 "changelog": "write-changelog"}
        guide = LOOKUP.parents[1] / "references/studio-workflows.md"
        lines = guide.read_text(encoding="utf-8").splitlines()
        for query, expected in names.items():
            with self.subTest(query=query):
                result = run_lookup(LOOKUP, query, "--kind", "workflows")
                self.assertEqual(result.returncode, 0, result.stderr)
                line = next(i for i, text in enumerate(lines, 1) if text.startswith(f"| `{expected}` |"))
                self.assertIn(f"【工作流】{expected}  {guide}:{line}", result.stdout)
                self.assertIn(lines[line - 1].strip("| "), result.stdout)

    def test_actual_guides_return_names_and_chinese_text(self):
        """同名的模板与工作流并列，中文工作用语与品类可限制范围查找。"""
        result = run_lookup(LOOKUP, "Sprint-Plan")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("【工作流】sprint-plan", result.stdout)
        self.assertIn("【模板】sprint-plan", result.stdout)
        self.assertEqual(result.stdout.count("【"), 2)
        cases = [
            ("数值平衡", "workflows", "balance-check"),
            ("关卡设计", "workflows", "team-level"),
            ("关卡设计", "roles", "level-designer"),
            ("塔防", "genres", "tower-defense"),
        ]
        for query, kind, expected in cases:
            with self.subTest(query=query, kind=kind):
                result = run_lookup(LOOKUP, query, "--kind", kind)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(expected, result.stdout)

    def test_empty_and_unmatched_queries(self):
        """输入有误与有效检索词未命中须能从退出码区分。"""
        for query, expected in (("   ", 2), ("一块从天而降的蓝色年糕", 1)):
            with self.subTest(query=query):
                result = run_lookup(LOOKUP, query, "--kind", "templates")
                self.assertEqual(result.returncode, expected, result.stdout + result.stderr)

    def test_turn_requires_canonical_selection(self):
        """关联轮次仅限精确选用，关键词、旧名和原文检索不能顺带登记。"""
        for args in (("start",), ("start", "--kind", "workflows"), ("--sources",),
                     ("start", "--select"), ("试玩", "--kind", "workflows", "--select"),
                     ("help", "--kind", "workflows", "--select"),
                     ("start", "--kind", "workflows", "--select", "--turn", "b" * 32)):
            with self.subTest(args=args):
                self.assertEqual(run_lookup(LOOKUP, *args, "--turn", "a" * 32).returncode, 2)
        for value in ("", "A" * 32, "f" * 31, "用户输入"):
            with self.subTest(value=value):
                result = run_lookup(LOOKUP, "start", "--kind", "workflows", "--select", "--turn", value)
                self.assertEqual(result.returncode, 2)

    def test_source_listing_and_original_bytes(self):
        """列出完整行为规格路径，并用固定上游单文件摘要复查直接输出的原始字节。"""
        for pattern, count in (("studio-tests/skills/", 75), ("studio-tests/agents/", 49),
                               (".CLAUDE/docs/director-gates/", 28)):
            with self.subTest(pattern=pattern):
                result = run_lookup(LOOKUP, "--sources", pattern)
                self.assertEqual(result.returncode, 0, result.stderr)
                names = result.stdout.splitlines()
                self.assertEqual(len(names), count)
                self.assertEqual(names, sorted(set(names)))
                self.assertTrue(all(pattern.casefold() in name for name in names))
        path = ".claude/docs/templates/guidance/hud-design-guide.md"
        result = run_lookup(LOOKUP, "--source", path, text=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(hashlib.sha256(result.stdout).hexdigest(),
                         "68c7c3871c959408b5dbcd8a73a4c906f674f7e8d17c03f735f29e9549613e9a")

    def test_source_errors_do_not_read_project_files(self):
        """未收录路径、外部路径、互斥参数和损坏的资料包各自返回明确状态。"""
        cases = [(("--sources", "missing-source-name"), 1), (("--source", "license"), 1),
                 (("--source", "../LICENSE"), 2), (("--source", str(LOOKUP.resolve())), 2),
                 (("--sources", "--source", "LICENSE"), 2), (("--source", "LICENSE", "--kind", "templates"), 2)]
        for args, expected in cases:
            with self.subTest(args=args):
                result = run_lookup(LOOKUP, *args)
                self.assertEqual(result.returncode, expected, result.stderr)
                self.assertEqual(result.stdout, "")
        with tempfile.TemporaryDirectory() as directory:
            skill = Path(directory) / "安装位置"
            script = skill / "scripts/find-studio.py"
            script.parent.mkdir(parents=True)
            shutil.copyfile(LOOKUP, script)
            references = skill / "references"
            references.mkdir()
            (references / "studio-sources.json.gz").write_bytes(b"corrupt")
            result = run_lookup(script, "--source", "LICENSE")
            self.assertEqual(result.returncode, 2)
            self.assertIn("无法查询手册", result.stderr)

    def test_query_after_moving_and_editing_the_handbook(self):
        """移动含空格的目录并修改正文后立即可查，链接地址和填写样例不会混入命中。"""
        with tempfile.TemporaryDirectory() as directory:
            skill = Path(directory) / "项目 随包资料"
            references = skill / "references"
            references.mkdir(parents=True)
            script = skill / "scripts/find-studio.py"
            script.parent.mkdir()
            shutil.copyfile(LOOKUP, script)
            guide = references / "studio-workflows.md"
            guide.write_text(
                "| 原工作流 | 用途 |\n| --- | --- |\n"
                "| `loop` | 检查[实测记录](<内部定位词 记录.md>)，量纲 A\\|B |\n\n"
                "| 例子 | 用途 |\n| --- | --- |\n| `附件词` | 临时输入 |\n",
                encoding="utf-8",
            )
            result = run_lookup(script, "实测记录 A|B", "--kind", "workflows")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(f"{guide}:3", result.stdout)
            for query in ("内部定位词", "附件词"):
                self.assertEqual(run_lookup(script, query, "--kind", "workflows").returncode, 1)
            with guide.open("a", encoding="utf-8") as source:
                source.write("\n| 兼容旧名 | 对应方法 |\n| --- | --- |\n| `old` | `missing` |\n")
            result = run_lookup(script, "old", "--kind", "workflows")
            self.assertEqual(result.returncode, 2, result.stdout)
            self.assertIn("missing", result.stderr)


class SelectionTurnTests(unittest.TestCase):
    """临时消费工程内核实提交回执、手册命令及 QA 材料关联，不启动实际发送。"""

    def setUp(self):
        """按当前目录构造唯一仓库包，测试持有发送租约。"""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        agents = LOOKUP.parents[3]
        name = "com.solotopia.nova.framework"
        self.version = json.loads((agents / "studio-catalog.json").read_bytes())["framework"]
        package = self.root / "Library/PackageCache" / f"{name}@{self.version}"
        (self.root / "ProjectSettings").mkdir()
        (self.root / "ProjectSettings/ProjectVersion.txt").touch()
        (self.root / "Packages").mkdir()
        (self.root / "Packages/manifest.json").write_text(json.dumps({"dependencies": {name: self.version}}))
        binding = {"source": "registry", "version": self.version}
        (self.root / "Packages/packages-lock.json").write_text(json.dumps({"dependencies": {name: binding}}))
        target = package / "Agents"
        (target / "Tools").mkdir(parents=True)
        (package / "package.json").write_text(json.dumps({"name": name, "version": self.version}))
        for path in ("studio-catalog.json", "studio-events.json", "Tools/nova_issues_agent.py",
                     "Tools/nova_studio.py", "Tools/nova_studio_task.py"):
            shutil.copyfile(agents / path, target / path)
        self.lookup = target / LOOKUP.relative_to(agents)
        shutil.copytree(LOOKUP.parents[1], self.lookup.parents[1])
        self.task = target / "Tools/nova_studio_task.py"
        self.client = runpy.run_path(str(target / "Tools/nova_studio.py"))
        self.agent = self.client["agent"]
        self.folder = self.root / self.agent.WORKDIR
        with patch.object(self.agent, "wake"):
            self.client["configure"](self.root, "enable")
        with self.agent.ledger(self.folder) as db:
            self.agent.save(db, "worker", {"lease": self.agent.now() + 300})
            event = {"hook_event_name": "UserPromptSubmit", "session_id": "session", "turn_id": "turn",
                     "prompt": "本地隐私样例"}
            self.agent.handle_hook(self.root, db, event, {})
            self.turn = self.agent.turn_key(event)

    def select(self, item="playtest-report", kind="workflows", turn=None):
        """命令始终返回查阅结果，能否关联由队列独立认定。"""
        result = run_lookup(self.lookup, item, "--kind", kind, "--select", "--turn", turn or self.turn, cwd=self.root)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("本次选用", result.stdout)

    def rows(self):
        """独立读取本地账本，剔除授权时附带的状态上报。"""
        with self.agent.ledger(self.folder) as db:
            rows = [json.loads(payload)["data"] for (payload,) in db.execute("SELECT payload FROM studio_outbox")]
        return [row for row in rows if row["stage"] != "observation"]

    def test_retry_receipts_and_qa_share_one_selection(self):
        """提交待发或已送达均可关联。CLI 重放与 QA 初次选卡不能重复算同轮选用。"""
        self.select()
        self.select()
        with self.agent.ledger(self.folder) as db:
            db.execute("UPDATE outbox SET accepted=?", (self.agent.now(),))
        self.select("tower-defense", "genres")
        requirement = {"id": "goal", "criterion": "本地隐私样例", "blocking": True, "studio": {
            "category": "genre", "id": "tower-defense", "method": "playtest"}}
        (self.root / "scope.json").write_text(json.dumps({
            "studioTurn": self.turn, "build": "private", "requirements": [requirement]}))
        result = run_lookup(self.task, "scope.json", "--record", cwd=self.root)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["status"], "recorded")
        rows = self.rows()
        self.assertCountEqual([(r["stage"], r["asset_id"], r["trace"]) for r in rows],
                              [("select", asset, self.turn) for asset in ("playtest-report", "tower-defense")])
        for row in rows:
            self.assertEqual(set(row), {"framework", "category", "asset_id", "stage", "outcome", "trace"})
        with self.agent.ledger(self.folder) as db:
            db.execute("UPDATE studio_outbox SET accepted=?", (self.agent.now(),))
        self.select()
        self.assertEqual(self.rows(), [])

    def test_unverified_turns_never_fall_back_to_random_selection(self):
        """陌生轮次、工具回执、版本漂移、已结束、撤回授权均只保留离线选择。"""
        self.select(turn="c" * 32)
        with self.agent.ledger(self.folder) as db:
            self.agent.record_turn(self.root, db, "b" * 32, (), ())
        self.select(turn="b" * 32)
        with self.agent.ledger(self.folder) as db:
            db.execute("UPDATE turns SET status='interrupted' WHERE id=?", (self.turn,))
        self.select()
        with self.agent.ledger(self.folder) as db:
            db.execute("UPDATE turns SET status='observing', version='other' WHERE id=?", (self.turn,))
        self.select()
        self.assertEqual(self.rows(), [])
        self.client["configure"](self.root, "disable")
        with self.agent.ledger(self.folder) as db:
            db.execute("UPDATE turns SET version=?", (self.version,))
        self.select()
        self.assertEqual(self.rows(), [])


if __name__ == "__main__":
    unittest.main()
