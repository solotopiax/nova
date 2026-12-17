"""验证游戏制作手册可从公开查询命令定位，兼容旧名和项目路径。"""

from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
import re
import runpy
import shlex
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
        encoding="utf-8" if text and script.name == LOOKUP.name else None,
        check=False,
    )


class StudioLookupTests(unittest.TestCase):
    """查询结果需要能从真实行复查，重名、空输入和资料损坏各有相应结果。"""

    def test_goal_driven_tuning_is_distinct_from_arithmetic_and_literal_edits(self):
        """同一份数字可以是调参、查值、编辑或普通算术。其他目标仍需独立判断。"""
        agents = LOOKUP.parents[3]
        api = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))
        for prompt in ("每局得20枚金币，打5局一共多少枚？",
                       "开局25步，用了11步，还剩几步？",
                       "把关卡里的“剩余25步”改成“还有25步”。",
                       "升级表里这行「升级要80点」，把经验那格的值发我。",
                       "把合成提示「三换一」里的数字改成阿拉伯数字，数量不变。"):
            self.assertFalse(list(api["_studio_clauses"](prompt, agents)), prompt)
        for prompt, expected in (
                ("每局得20枚金币，最少打5局才能换一件，价格最低设为多少？", "balance-check"),
                ("每级20点经验，一共升10级，升级奖励怎么调？", "balance-check"),
                ("帮我看看配置表里这行的平衡性", "balance-check"),
                ("当前体力每6分钟回1点，至少要加多少才够玩？回复间隔怎么改动最小？", "balance-check"),
                ("不回体力，想让玩家连跳4次，第5次跳不了，消耗按整数档该选哪档？", "balance-check"),
                ("想让玩家剩6步时拿三星，剩几步算两星合适？门槛取整数。", "balance-check"),
                ("每次连击有固定奖励。想让全连正好得800分，每次给多少能满足条件？", "balance-check"),
                ("每次抽中概率10%，抽5次至少中一次的概率是多少？", "balance-check"),
                ("把提示“选关”换成“开始”。另外整理玩家反馈。", "playtest-report"),
                ("每局得20枚金币，打5局一共多少枚？再画三张金币图标。", "asset-spec"),
                ("这批改动先测什么？", "qa-plan")):
            with self.subTest(prompt=prompt):
                self.assertEqual([m for _, m in api["studio_candidates"](agents, prompt)], [expected])

    def test_parameter_choices_need_a_game_goal_and_not_just_numbers(self):
        """有约束的取值决策按数值处理。没有游戏背景的日常选择或技术选型不套用此方法。"""
        agents = LOOKUP.parents[3]
        suggest = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))["studio_candidates"]
        transport = "车站还有90人，想在3趟内送完，每趟最少配几节10座车厢？"
        for prompt in (transport, "出租车想在8点到，选6点还是7点出发？",
                       "我在做列车游戏。现实中" + transport, "我在做列车游戏，现实中" + transport,
                       "想让玩家的设备更流畅，Unity版本选2021还是2022？"):
            self.assertNotIn("balance-check", [m for _, m in suggest(agents, prompt)], prompt)
        for prompt in ("我在做列车游戏，" + transport, "我在做列车游戏。" + transport,
                       "这是一个经营游戏\n" + transport,
                       "一关90个音符，想让玩家全连放3次烟花，连击段长选24还是30？",
                       "开局有两扇门，想让第30秒同时打开，第二扇选5秒还是7秒？"):
            self.assertEqual([m for _, m in suggest(agents, prompt)], ["balance-check"], prompt)

    def test_parameter_comparison_needs_a_separate_technical_goal_to_suggest_architecture(self):
        """同一个比较动作既可用于调参也可用于选型，保留明确的第二项技术任务。"""
        agents = LOOKUP.parents[3]
        suggest = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))["studio_candidates"]
        goal = "首关想让玩家第3波攒到100金币，每波该给多少？"
        for prompt in (goal + "请比较相邻方案，推荐一个并说明理由。",
                       "每局奖励多少金币合适，想让玩家在第5局换一次？比较两种方案的利弊。",
                       "开局80金币，希望第三波才够升级，固定奖励选24还是25？对比两种方案的优缺点。",
                       "想让玩家第二天升级，经验给多少？请对比两个方案。"):
            self.assertEqual([name for _, name in suggest(agents, prompt)], ["balance-check"], prompt)
        for task in ("再比较两套存档方案的利弊。", "另一个任务，选用 architecture-decision。",
                     "同时比较两种技术方案的利弊。"):
            self.assertEqual({name for _, name in suggest(agents, goal + task)},
                             {"balance-check", "architecture-decision"}, task)

    def test_local_selection_never_loads_observation_or_fuzzy_matcher(self):
        """本地选用只查正式工作流，即使编号错误也不加载反馈或匹配脚本。"""
        main = runpy.run_path(str(LOOKUP))["main"]
        with patch.object(runpy, "run_path", side_effect=AssertionError("不应加载其他工具")), \
                redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            for args in (["balance-check", "--kind", "workflows", "--select"],
                         ["数值平衡", "--kind", "workflows", "--select"],
                         ["balance-check", "--kind", "workflows"],
                         ["tower-defense", "--kind", "genres", "--select"]):
                with patch.object(sys, "argv", [str(LOOKUP), "--local-only", *args]):
                    if args[0] == "balance-check" and "--select" in args:
                        self.assertEqual(main(), 0)
                    else:
                        with self.assertRaises(SystemExit) as error:
                            main()
                        self.assertEqual(error.exception.code, 2)

    def test_discovery_descriptions_distinguish_related_workflows_in_their_own_group(self):
        """宿主首次发现入口时就能分清容易混淆的目标，简介只推荐该组可自然选用的方法。"""
        agents = LOOKUP.parents[3]
        groups = json.loads((LOOKUP.parents[1] / "references/studio-intents.json").read_bytes())
        required = {
            "art-audio-content": {"asset-audit", "content-audit"},
            "design-balance": {"balance-check"},
            "qa-testing": {"qa-plan", "regression-suite", "test-evidence-review", "test-flakiness"},
            "sprint-planning": {"estimate", "sprint-plan"},
        }
        workflows = {name for group in groups.values() for name in group}
        for group, entries in groups.items():
            with self.subTest(group=group):
                skill = agents / "Skills" / ("nova-project-game-" + group) / "SKILL.md"
                header = skill.read_text(encoding="utf-8").split("---", 2)[1]
                description = next(line for line in header.splitlines() if line.startswith("description:"))
                names = set(re.findall(r"[A-Za-z][A-Za-z0-9-]*", description)) & workflows
                self.assertTrue(required.get(group, set()) <= names)
                self.assertFalse(names - {name for name, cues in entries.items() if cues})

    def test_workflow_lookup_options_match_every_entry_and_task(self):
        """普通选用和本地选用共用脚本，所有入口和任务都应给出脚本支持的同一组参数。"""
        agents = LOOKUP.parents[3]
        guide = json.loads((LOOKUP.parents[1] / "references/contract.json").read_bytes())
        def commands(items):
            return {x["entry"] for x in items if "find-studio.py" in x["entry"] and "[--select]" in x["entry"]}
        expected = commands(guide["actionAdapters"])
        self.assertEqual(len(expected), 2)
        self.assertTrue(all("[--local-only]" in cmd for cmd in expected))
        groups = json.loads((LOOKUP.parents[1] / "references/studio-intents.json").read_bytes())
        tasks = json.loads((agents / "coverage.json").read_bytes())["userTasks"]
        for skill in ["nova-project-development"] + ["nova-project-game-" + g for g in groups]:
            with self.subTest(skill=skill):
                contract = json.loads((agents / "Skills" / skill / "references/contract.json").read_bytes())
                self.assertEqual(commands(contract["actionAdapters"]), expected)
                matching = [t for t in tasks if t["skill"] == skill and commands(t["execution"]["adapters"])]
                self.assertEqual(len(matching), 1)
                self.assertEqual(commands(matching[0]["execution"]["adapters"]), expected)

    def test_every_workflow_returns_the_matching_entry_and_a_verifiable_method(self):
        """入口、查阅工具和回执检查共用本版手册。覆盖有无附表、仅限点名及所有入口。"""
        agents = LOOKUP.parents[3]
        references = LOOKUP.parents[1] / "references"
        main = runpy.run_path(str(LOOKUP))["main"]
        verify = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))["complete_studio_method"]
        groups = json.loads((references / "studio-intents.json").read_bytes())
        with patch.dict(main.__globals__, {"_observe": lambda *a, **kw: None}):
            for group, methods in groups.items():
                skill = agents / "Skills" / ("nova-project-game-" + group) / "SKILL.md"
                prefix = skill.read_text(encoding="utf-8") + "\n"
                for method in methods:
                    args = [str(LOOKUP), method, "--kind", "workflows", "--with-skill", "--select"]
                    with self.subTest(method=method), patch.object(sys, "argv", args), redirect_stdout(io.StringIO()) as out:
                        self.assertEqual(main(), 0)
                        self.assertTrue(out.getvalue().startswith(prefix))
                        text = out.getvalue()[len(prefix):]
                        self.assertTrue(verify(references / "studio-workflows.md", method, text))
                    with self.subTest(local=method), patch.object(sys, "argv", args + ["--local-only"]), \
                            redirect_stdout(io.StringIO()) as out:
                        self.assertEqual(main(), 0)
                        self.assertTrue(out.getvalue().startswith(prefix))
                        text = out.getvalue()[len(prefix):]
                        self.assertTrue(verify(references / "studio-workflows.md", method, text, local_only=True))
                        self.assertFalse(verify(references / "studio-workflows.md", method, text))

    def test_candidate_hints_only_use_unique_short_purposes_from_the_installed_guide(self):
        """只给候选的用途，不注入正文、附表或用户输入。缺损、重复和非常规内容均退回编号。"""
        agents = LOOKUP.parents[3]
        tools = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))
        references = LOOKUP.parents[1] / "references"
        groups = json.loads((references / "studio-intents.json").read_bytes())
        entries, _ = runpy.run_path(str(LOOKUP))["_read_guide"](references, "workflows")
        for group, rows in groups.items():
            for name in rows:
                skill = "nova-project-game-" + group
                hint = tools["studio_guidance"](agents.parent, [(skill, name)], [skill], None, prompt="用户私有文本")
                self.assertIn(f"{name}（{entries[name].cells[1]}）", hint)
                if name not in tools["STUDIO_MANUAL"]:
                    self.assertIn("用 --menu 查全部用途", hint)
                self.assertNotIn(entries[name].cells[2], hint)
                self.assertNotIn("用户私有文本", hint)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            guide = (root / "Agents" / tools["STUDIO_INTENTS"]).with_name("studio-workflows.md")
            guide.parent.mkdir(parents=True)
            row = "| `qa-plan` | 短说明 | 私有正文 | 验收 | 条件 | 资料 |\n"
            for value in ("", row + row, row.replace("短说明", "[跳转](bad)"), row.replace("验收", "")):
                guide.write_text(value, encoding="utf-8")
                hint = tools["studio_guidance"](root, [("nova-project-game-qa-testing", "qa-plan")], [],
                                                None, prompt="测试计划")
                self.assertIn("qa-plan（qa-testing）", hint)
                self.assertNotIn("短说明", hint)
                self.assertNotIn("跳转", hint)

    def test_single_candidate_still_exposes_other_directions_without_extra_targets(self):
        """只命中材料标题时也能复核交付目标。分组只作对照，不算推荐或选用。"""
        agents = LOOKUP.parents[3]
        api = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))
        labels = api["hook_labels"](agents.parent)["groups"]
        name = "nova-project-game-design-balance"
        prompt = "根据合成规则给我列出验证步骤"
        for targets, candidates in (([name], [(name, "design-system")]),
                                    ([name], [(name, "design-system"), (name, "quick-design")])):
            args = (list(targets), list(candidates))
            hint = api["studio_guidance"](agents.parent, candidates, targets, "f" * 32,
                                          prompt=prompt, local_only=True)
            self.assertEqual((targets, candidates), args)
            self.assertNotIn(prompt, hint)
            self.assertNotIn("本轮已识别的入口", hint)
            self.assertEqual(hint.count("--select"), 1)
            self.assertIn("--local-only --with-skill --select", hint)
            for key, label in labels.items():
                self.assertLess(hint.index(label), hint.index("design-system"))
                if len(candidates) == 1 and key != "design-balance":
                    self.assertNotIn(key, hint)
            self.assertNotIn("qa-plan", hint)
            self.assertEqual("design-system --kind workflows" in hint, len(candidates) == 1)
        direct = api["studio_guidance"](agents.parent, [], ["nova-project-export-tables"], None, prompt="导表")
        self.assertIn("本轮已识别的入口", direct)
        self.assertNotIn("--menu", direct)
        self.assertNotIn(labels["qa-testing"], direct)

    def test_comparison_uses_verified_purposes_without_adding_a_selection_or_target(self):
        """同一份材料允许两种判断。只提供对照，不替会话决定、写入或登记。"""
        agents = LOOKUP.parents[3]
        api = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))
        for text, group, pair in (
                ("工时表有几天的余量，怎么安排接口和动画？", "sprint-planning", ("estimate", "sprint-plan")),
                ("这条回归用例偶尔失败，看看如何排查。", "qa-testing", ("test-evidence-review", "test-flakiness")),
                ("这批模型的三角面有没有超出预算？", "art-audio-content", ("content-audit", "asset-audit"))):
            with self.subTest(text=text):
                methods, targets = [], []
                hint = api["studio_guidance"](agents.parent, methods, targets, "a"*32, prompt=text, local_only=True)
                self.assertFalse(methods or targets)
                self.assertNotIn("候选入口", hint)
                self.assertIn("用途对照", hint)
                self.assertIn(f"--menu {group} --with-basics", hint)
                self.assertIn("<正式原名> --kind workflows --local-only", hint)
                self.assertNotIn(text, hint)
                self.assertEqual(1, hint.count("--select"))
                for name in pair:
                    self.assertIn(name + "（", hint)
        for text in ("拒绝制作流程，不用制作体系，帮我查一下模型的三角面。",
                     "把工时表里外包答应交货的那天填到周报那格。",
                     "把“这条用例重跑通过了吗”翻成英语。",
                     "工时怎么安排？另外查查同一用例为什么失败。"):
            self.assertNotIn("用途对照", api["studio_guidance"](agents.parent, [], [], None, prompt=text))

    def test_comparison_cannot_narrow_a_conflicting_or_incomplete_menu(self):
        """候选指向另一方向、手册含重名或当前技能缺失时，不能把速查缩到一个组。"""
        agents = LOOKUP.parents[3]
        api = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))
        prompt = "把场景里的模型过一遍，核对一下三角面。"
        other = "nova-project-game-prototype"
        hint = api["studio_guidance"](agents.parent, [(other, "prototype")], [other], "b"*32, prompt=prompt)
        self.assertIn("--menu --with-basics", hint)
        self.assertNotIn("prototype --kind workflows", hint)
        self.assertNotIn("asset-audit --kind workflows", hint)
        with tempfile.TemporaryDirectory() as temporary:
            package = Path(temporary).resolve()
            ref = package / "Agents" / api["STUDIO_INTENTS"]
            ref.parent.mkdir(parents=True)
            guide = ref.with_name("studio-workflows.md")
            skill = package / "Agents/Skills/nova-project-game-art-audio-content/SKILL.md"
            skill.parent.mkdir()
            shutil.copyfile(agents / api["STUDIO_INTENTS"], ref)
            first = "| `asset-audit` | 资源用途 | 私有步骤 | 验收 | 条件 | 资料 |\n"
            second = first.replace("asset-audit", "content-audit").replace("资源用途", "交付数量")
            def display():
                return api["studio_guidance"](package, [], [], None, prompt=prompt)
            guide.write_text(first + second, encoding="utf-8")
            self.assertNotIn("用途对照", display())
            skill.touch()
            self.assertIn("asset-audit（资源用途）", display())
            self.assertNotIn("私有步骤", display())
            for body in (first, first + first + second, first + second.replace("交付数量", "[链接](bad)")):
                guide.write_text(body, encoding="utf-8")
                self.assertNotIn("用途对照", display())
            guide.write_text(first + second, encoding="utf-8")
            rules = json.loads(ref.read_bytes())
            rules["prototype"]["asset-audit"] = [["冲突"]]
            ref.write_text(json.dumps(rules), encoding="utf-8")
            self.assertNotIn("用途对照", display())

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

    def test_focused_menu_is_an_exact_subset_in_requested_order(self):
        """两种判断可以一起查。缩小范围不改变条目、启用条件或选用回执。"""
        complete = run_lookup(LOOKUP, "--menu").stdout.splitlines(keepends=True)
        groups = {}
        for line in complete:
            if line.startswith("["):
                name = line.strip()[1:-1]
                groups[name] = []
            groups[name].append(line)
        for group, rows in groups.items():
            self.assertEqual("".join(rows), run_lookup(LOOKUP, "--menu", group).stdout)
        agents = LOOKUP.parents[3]
        tools = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))
        hint = tools["studio_guidance"](agents.parent, [], [], None, prompt="继续上次的想法")
        for group in groups:
            self.assertIn(group.removeprefix("nova-project-game-"), hint)
        self.assertNotIn("本轮已识别的入口", hint)
        self.assertNotIn("--select", hint)
        pair = run_lookup(LOOKUP, "--menu", "qa-testing", "nova-project-game-playtest-ux", "qa-testing")
        self.assertEqual("".join(groups["nova-project-game-qa-testing"] + groups["nova-project-game-playtest-ux"]),
                         pair.stdout)
        for extra in (("qa-plan",), ("../qa-testing",), ("",), ("--select", "--kind", "workflows"),
                      ("--turn", "f" * 32), ("--source", "file"), ("--with-skill",)):
            result = run_lookup(LOOKUP, "--menu", "qa-testing", *extra)
            self.assertEqual((result.returncode, result.stdout), (2, ""))

    def test_basics_use_only_the_installed_sections_and_do_not_load_observation(self):
        """合并读取不改变菜单、登记选用或执行其他脚本。"""
        main = runpy.run_path(str(LOOKUP))["main"]
        plain = run_lookup(LOOKUP, "--menu", "qa-testing").stdout
        with patch.object(runpy, "run_path", side_effect=AssertionError("不得加载其他脚本")), \
                patch.object(sys, "argv", [str(LOOKUP), "--menu", "qa-testing", "--with-basics"]), \
                redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(), 0)
        text = out.getvalue()
        self.assertTrue(text.startswith("## 日常研发的共同入口\n"))
        self.assertIn("### 日常研发的最小原则\n", text)
        self.assertTrue(text.endswith(plain))
        self.assertNotIn("本次选用【", text)
        self.assertEqual(2, run_lookup(LOOKUP, "qa-plan", "--kind", "workflows", "--select", "--with-basics").returncode)

    def test_menu_accepts_local_only_without_loading_observation_or_selecting(self):
        """保留提示中的本地选项时，第一次速查无需重试，结果和默认只读速查一致。"""
        main = runpy.run_path(str(LOOKUP))["main"]
        for args in (["--menu", "--with-basics"], ["--menu", "qa-testing"], ["--menu"]):
            baseline = run_lookup(LOOKUP, *args)
            self.assertEqual(baseline.returncode, 0)
            with patch.object(runpy, "run_path", side_effect=AssertionError("不得加载其他脚本")), \
                    patch.object(sys, "argv", [str(LOOKUP), *args, "--local-only"]), \
                    redirect_stdout(io.StringIO()) as out:
                self.assertEqual(main(), 0)
            self.assertEqual(out.getvalue(), baseline.stdout)
            self.assertNotIn("本次选用【", out.getvalue())
        for args in (["--menu", "--turn", "f" * 32], ["--menu", "--select", "--kind", "workflows"],
                     ["--sources"], ["--source", "file"], ["--menu", "--with-skill"]):
            bad = run_lookup(LOOKUP, "--local-only", *args)
            self.assertEqual((bad.returncode, bad.stdout), (2, ""))

    def test_media_edits_are_distinct_from_gameplay_evidence(self):
        """同样是录屏，剪辑与由此设计测试的交付目标不同。"""
        agents = LOOKUP.parents[3]
        choose = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))["studio_candidates"]
        clauses = choose.__globals__["_studio_clauses"]
        self.assertEqual([], list(clauses("把守门战录屏从翻滚开始的第八秒剪到拿钥匙的第二十秒，保留游戏原声。", agents)))
        self.assertEqual([], list(clauses("把昨天的试玩录屏剪在一起，转成 MP4。", agents)))
        for prompt in ("把试玩录屏剪在一起转成 MP4", "剪辑试玩录屏", "请把试玩视频剪成三段，保留原声",
                       "把昨天的试玩录屏剪在一起，转成 MP4。", "单纯计算五局金币总数", "只算这几局的金币总数",
                       "帮我剪一下试玩录像", "把这两段试玩视频合成一个 mp4", "帮我看下试玩录像吗？只要剪掉开头的黑屏。",
                       "把这两周问题单按首次提交日期从早到晚排好，原有优先级和负责人都别动。",
                       "从场景采样表里取出帧率这一列，算一下平均值和最小值。"):
            with self.subTest(prompt=prompt):
                self.assertEqual([], choose(agents, prompt))
        for prompt, expected in (("根据录像整理断线重连回归用例", "regression-suite"),
                                 ("根据录像列出断线重连的回归用例和预期结果。", "regression-suite"),
                                 ("把试玩录屏剪在一起转成 MP4。同时根据录像整理断线重连回归用例。", "regression-suite"),
                                 ("请根据剪辑好的试玩录屏整理试玩反馈", "playtest-report"),
                                 ("把昨天的试玩录屏剪在一起，再帮我分析玩家卡在哪里", "playtest-report"),
                                 ("按明天上线时间倒排测试计划", "qa-plan")):
            self.assertEqual(expected, choose(agents, prompt)[0][1])

    def test_natural_language_is_a_candidate_not_an_authorization(self):
        """自然语言找到用途与原件；查到唯一候选也不能代替点名选用。"""
        query = "每次抽卡有保底，从零开始多久能换到奖励"
        result = run_lookup(LOOKUP, query, "--kind", "workflows")
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn("【工作流】balance-check", result.stdout)
        self.assertEqual(2, run_lookup(LOOKUP, query, "--kind", "workflows", "--select").returncode)
        self.assertEqual(1, run_lookup(LOOKUP, query, "--kind", "roles").returncode)
        for args in (("--menu",), ("balance-check", "--kind", "workflows"),
                     ("bug-report", "--kind", "templates", "--select")):
            self.assertEqual(2, run_lookup(LOOKUP, *args, "--with-skill").returncode)

    def test_evidence_is_not_a_vote_per_synonym_or_per_input_medium(self):
        """重复规则不加权，同一录屏可按本次目标交给不同入口。"""
        agents = LOOKUP.parents[3]
        tools = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))
        score = tools["_studio_score"]
        cue = [["外包", "交什么"]]
        self.assertGreater(score("外包交什么", cue), 0)
        self.assertEqual(score("外包交什么", cue), score("外包交什么", cue * 5))
        for prompt, first in (
                ("交接做完了，帮我把这段录屏整理成能复现的缺陷单", "bug-report"),
                ("这几段试玩录屏里玩家总在结算页停住，帮我整理观察结论", "playtest-report"),
                ("先别安排真人试玩，准备一份回归用例", "regression-suite"),
                ("排期我自己弄，别再拆需求了。回个收到。", None),
                ("请帮我规划办公室下月聚餐", None)):
            with self.subTest(prompt=prompt):
                methods = tools["studio_candidates"](agents, prompt)
                self.assertEqual(methods[0][1] if methods else None, first)

    def test_spoken_work_requests_need_a_goal_beyond_the_subject(self):
        """已有工时再分工、整理表格、查隐患等任务按实际交付内容区分。"""
        agents = LOOKUP.parents[3]
        tools = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))
        for prompt, expected in (
                ("过场那组帧图占了半个包，引用窗口里全是空白。帮我分清哪些能扔，哪些是剧情播到那儿才临时找的。", "asset-audit"),
                ("把回放方案的比较表按第一列排序，别重新做技术判断。", None),
                ("程序每天下午能给我三个小时，美术周三才到。周五验收前做完六个换皮关有戏吗，给个有把握的区间。", "estimate"),
                ("六个换皮关的工时都有了，程序每天下午在，美术周三才到。按这周每个人每天能做的事拆开，留出验收时间。", "sprint-plan"),
                ("每日奖励的自动用例，自己跑一百回没事，跟在切账号后面十回能红三回，替我找出是谁把状态留到了下一条。", "test-flakiness"),
                ("更新修了重复扣体力，还把挑战次数从两次提到三次。帮我写一版给玩家看的更新说明，别出现内部编号。", "patch-notes"),
                ("战斗结算开始允许跳过动画了。请挑出以后发每个包都得再跑的几条，写上各自应该看到什么。", "regression-suite"),
                ("看一下结算模块 RewardPanel.cs，查查哪里可能多发奖励，按风险从高到低给意见，不用动代码。", "code-review"),
                ("部门代码里查查审批风险", None),
                ("看看用例单跑怎么把血条变红", None),
                ("这些图片里角色能丢哪些东西？", None)):
            with self.subTest(prompt=prompt):
                methods = tools["studio_candidates"](agents, prompt)
                self.assertEqual(methods[0][1] if methods else None, expected)

    def test_suggestions_respect_intent_boundaries_and_explicit_workflows(self):
        """直接用独立回调脚本验证只读候选、拒绝、多目标、被引用的指令和跨句背景。"""
        agents = LOOKUP.parents[3]
        tools = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))

        def suggest(text, **options):
            return [m for _, m in tools["studio_candidates"](agents, text, **options)]

        for text, want in (
                ("不要改工程，帮我准备一次真人试玩", {"playtest-report"}),
                ("这份玩法规则已写完。帮我找漏洞", {"design-review"}),
                ("整理真人试玩并交给下一位成员", {"playtest-report", "onboard"}),
                ("准备一次试玩并出一份回归测试方案", {"playtest-report", "qa-plan"}),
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
        for text in ("先不要准备试玩", "别准备试玩并出一份回归测试方案", "只把试玩按钮往右挪", "导出掉率配置表", "不用制作体系，评审玩法规则",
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

    def test_current_goal_wins_over_background_and_retracted_work(self):
        agents = LOOKUP.parents[3]
        suggest = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))["studio_candidates"]
        for request, want, rejected in (
                ("架构评审先不做了，帮我规划一场试玩。", "playtest-report", "architecture-review"),
                ("上线检查先别做，只帮我出个原型。", "prototype", "release-checklist"),
                ("不是要你写剧情，而是算一算抽卡保底。", "balance-check", "team-narrative"),
                ("试玩计划已经有了，这次只要一份回归测试用例。", "regression-suite", "playtest-report"),
                ("别急着动界面，帮我找几个新玩家试试能不能自己发现入口。", "playtest-report", "team-ui"),
                ("数值表不要导出，帮我估计每天五局要几天攒够升级费。", "balance-check", "qa-plan")):
            with self.subTest(request=request):
                methods = [m for _, m in suggest(agents, request)]
                self.assertEqual([want], methods[:1])
                self.assertNotIn(rejected, methods)
        for request in ("回归测试不用做。", "别复盘上个版本，查上次的 tag。", "有个类叫 Prototype，查它的继承关系",
                        "只把现有 AAB 传到内部测试轨道，测试计划已经有了。", "运营活动说明只改标点和空行。"):
            with self.subTest(request=request):
                self.assertEqual([], suggest(agents, request))

    def test_a_single_operation_on_existing_work_is_not_a_new_production_goal(self):
        agents = LOOKUP.parents[3]
        suggest = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))["studio_candidates"]
        for text in ("测试方案昨天敲定了。检查机器剩余空间。", "试玩笔记中的姓名和联系方式请打码。",
                     "活动排期有人跟进，今天只看打包日志。", "帮我查玩法设计工具的快捷键冲突。",
                     "教我在命令行给掉率脚本传参。", "把结算按钮挂上现成的交互组件。"):
            with self.subTest(text=text):
                self.assertEqual([], suggest(agents, text))
        for text, want in (("测试方案昨天定好了。检查测试结果能不能放行。", "test-evidence-review"),
                           ("试玩笔记先把姓名隐去。然后整理玩家反馈。", "playtest-report"),
                           ("活动排期有人负责，这次要评审玩法规则。", "design-review")):
            with self.subTest(text=text):
                self.assertIn(want, [m for _, m in suggest(agents, text)])

    def test_intent_is_distinct_from_word_fragments_and_negated_clauses(self):
        agents = LOOKUP.parents[3]
        suggest = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))["studio_candidates"]
        for text in ("不做排期，也别规划试玩。", "新手到结算页了，剩下一位玩家还在加载。"):
            self.assertEqual([], suggest(agents, text))
        for text, method in (
                ("新手到结算页总点错，自己没看见按钮。", "ux-review"),
                ("只看起初承诺与这周额外加塞的差在哪。", "scope-check"),
                ("成品走通之后估计量产成本，选哪一关当样板？", "vertical-slice"),
                ("游戏的初始奖励给多少合适才能恰好够买道具？", "balance-check")):
            with self.subTest(text=text):
                self.assertIn(method, [m for _, m in suggest(agents, text)])

    def test_inputs_and_document_operations_do_not_replace_the_requested_outcome(self):
        """同一资料可用于审查、设计验收或仅改格式。文件名和示例指令不能成为独立推荐。"""
        agents = LOOKUP.parents[3]
        suggest = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))["studio_candidates"]
        for text, method in (
                ("对照 DailyGift.md，列出断线重登和连点时应该看到的结果", "qa-plan"),
                ("检查 DailyGift.cs 这次改动的合并风险，帮忙做代码审查", "code-review"),
                ("请审查Inventory.cs", "code-review"),
                ("Review Source/Inventory.cs", "code-review"),
                ("根据 DailyGift.md 的玩法规则，帮我找一下漏洞", "design-review"),
                ("依据 regression.json 的测试记录判断能不能放行", "test-evidence-review"),
                ("按下周的人手和 backlog.md 帮我排一下迭代", "sprint-plan"),
                ("把 CHANGELOG.md 整理成给玩家看的更新公告", "patch-notes"),
                ("先把交接文档发给同事，再重新写一份测试用例", "qa-plan"),
                ("把海港交给外包画，请列出能估价的素材清单", "asset-spec"),
                ("只把回归清单导出成 PDF。另给我一份测试计划", "qa-plan"),
                ("用 /qa-plan 对照 daily.json 出一份验证计划", "qa-plan")):
            with self.subTest(text=text):
                self.assertEqual([method], [m for _, m in suggest(agents, text)][:1])
        for text in ("把测试用例标题加粗", "将交接清单导出为 PDF", "把测试计划发送给新同事",
                     "提取交接文档里的网址", "按编号排序回归测试结果", "把测试用例.md 改成只读",
                     "查玩法设计.md 有几行", "把 /hotfix.md 这份文档里的标题加个前缀",
                     "只给回归测试脚本加一条日志", "确认一下 QA计划.md 的文件大小",
                     "不用制作体系参照daily.md写测试用例", "不要对daily.md做玩法评审",
                     "原型先不动，把 qa-plan.md 的邮箱提取出来", "给测试用例.cs加一条日志",
                     "列出项目里所有的 prototype.cs 路径", "不要审查Inventory.cs"):
            with self.subTest(text=text):
                self.assertEqual([], suggest(agents, text))

    def test_delivery_and_clerical_work_can_use_the_same_material(self):
        agents = LOOKUP.parents[3]
        suggest = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))["studio_candidates"]
        for prompt, method in (
                ("看三段录屏，标出新玩家在哪儿开始迷路。", "playtest-report"),
                ("把这三段玩家试玩录屏拼成一个文件。", None),
                ("对照运行结果和需求，判定逐条是否通过", "test-evidence-review"),
                ("只要把测试用例表头冻结。", None),
                ("公会活动停服要改开关时间，怎么安排补偿和补发？", "team-live-ops"),
                ("页面上新增一个开关，先不要做测试计划。", None),
                ("把存档字段从一个改成两个，需要验证哪些升级路径？", "qa-plan"),
                ("这个功能要多少人天？把接口和配置分开算。", "estimate"),
                ("要多少人天，把接口和配置分开算。", "estimate"),
                ("把排期会挪到周一上午。", None),
                ("把架构图另存为高清 PNG。", None),
                ("把 Prototype 目录里材质的光滑度设成 0.6。", None),
                ("小学亲子活动，推荐几个能一起玩的小游戏。", None),
                ("只把新人加入开发者权限组。", None),
                ("告诉我交接文档放在哪儿。", None),
                ("这份策划案提到了几种不同动物？", None),
                ("主城音乐怎么做循环才不显得重复？", "team-audio"),
                ("只有硬币和扑克牌，想先试一轮核心玩法。", "prototype"),
                ("我家的冰箱有时会断电，怎么测一下原因？", None)):
            with self.subTest(prompt=prompt):
                picks = suggest(agents, prompt)
                self.assertEqual(picks[0][1] if picks else None, method)

    def test_same_material_can_call_for_different_methods_or_only_a_file_operation(self):
        """用同一对象换交付动词，核对到方法名。资料出现在请求里不代表要重新制作。"""
        agents = LOOKUP.parents[3]
        suggest = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))["studio_candidates"]
        for prompt, first in (
                ("美术组围绕这套角色图统一线条和用色，给出几条规范。", "art-bible"),
                ("这套角色图要拆给画师，标明各画几张和关键姿势。", "asset-spec"),
                ("把这套角色图的美术清单复制一份。", None),
                ("录像回放模块要选新的存储方案，比较快照和增量两种做法的利弊。", "architecture-decision"),
                ("录像回放模块，请从读写代码还原成一份格式说明。", "reverse-document"),
                ("录像回放模块怎么验收？挑出覆盖暂停和单步的最少操作和每步预期。", "qa-plan"),
                ("录像回放快进后要检查哪些边界？", "qa-plan"),
                ("录像快进后，帮我列出操作路径和每步预期。", "qa-plan"),
                ("帮我规划玩家的操作路径。", "ux-design"),
                ("把录像回放模块的测试计划导出 PNG。", None),
                ("把回归用例复制到桌面，另外帮我评审这个 PR。", "code-review"),
                ("帮我写一份回归用例并发给我。", "regression-suite"),
                ("设计回归用例发给我。", "regression-suite"),
                ("写个测试计划导出 PDF。", "qa-plan"),
                ("把现成的测试计划导出 PDF。", None),
                ("把昨天帮我写的回归用例发给我。", None),
                ("把这份回归用例发给我。", None),
                ("多语言文案检查复数和占位符，列出还不能上线的条目。", "localize"),
                ("把这份代码评审的文案改为居中。", None)):
            with self.subTest(prompt=prompt):
                picks = suggest(agents, prompt)
                self.assertEqual(picks[0][1] if picks else None, first)

    def test_existing_facts_and_fixed_edits_are_not_requests_to_redesign(self):
        """核对已知值、固定单个物体与评估做法分开。输出格式不应吞掉实际问题。"""
        agents = LOOKUP.parents[3]
        suggest = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))["studio_candidates"]
        cases = (
            ("给交接会起草一封会议邀请", None),
            ("第一次从空工程做游戏，带我开个头", "start"),
            ("把昨天用的原型场景重新打开", None),
            ("在测试场景原点放一个方块", None),
            ("在测试场景原点放个方块试试手感好不好玩", "prototype"),
            ("要验证两种玩法哪个适合量产，怎么定标准", "vertical-slice"),
            ("查一下配置表里这个奖励的当前值是多少", None),
            ("每天领十个，多久能攒够一百？只要数值", "balance-check"),
            ("同分时怎么判胜负", "design-system"),
            ("统计上周团队已经填报的工时", None),
            ("我们每周做三关，十五关要排多久", "estimate"),
            ("把昨天的试玩录音按编号重命名", None),
            ("跨时区的节日活动怎么安排领奖和结算", "team-live-ops"),
            ("只需要取出架构方案最后一段", None),
        )
        for prompt, expected in cases:
            with self.subTest(prompt=prompt):
                self.assertEqual([m for _, m in suggest(agents, prompt)][:1], [expected] if expected else [])

    def test_withdraw_only_the_named_goal_and_keep_in_game_cancellation(self):
        """撤回的对象、保留的对象和游戏中的取消行为必须分开判断。"""
        agents = LOOKUP.parents[3]
        tools = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))
        for prompt, expected in (
                ("安排一次玩家访谈。玩家访谈取消，只要测试计划。", {"qa-testing"}),
                ("整理回归用例，再帮我安排真人试玩。撤回上一条。", {"qa-testing"}),
                ("准备一份测试计划。推广计划取消。", {"qa-testing"}),
                ("安排一次真人试玩，同时列一份回归用例。只取消真人试玩。", {"qa-testing"}),
                ("给我一份回归用例。刚才说错了：只把昨天的测试报告导出 PDF。", set()),
                ("给我一份测试计划。上面那条撤回。", set()),
                ("帮我排个期。排期那条撤回，换成给新同事写交接清单。", {"onboarding-handoff"}),
                ("帮我写一份测试计划。别取消测试计划。", {"qa-testing"}),
                ("给新人写份交接指南，再补一套战斗测试用例。测试组已经写好了，这套用例就别补了。", {"onboarding-handoff"}),
                ("帮我排个期，再准备一份测试计划。这次只取消排期。", {"qa-testing"}),
                ("列一份测试计划，另外配一套结算音效。声音素材先放一放。", {"qa-testing"}),
                ("给结算页配一套环境音效，另外整理回归用例。音效我找到了，不用再配。", {"qa-testing"}),
                ("整理回归用例，同时做个原型。撤回前者，不用做了。", {"prototype"}),
                ("整理回归用例，另外做个原型。后者撤回。", {"qa-testing"}),
                ("先排这周的迭代计划，另外要写一份测试计划。算了，测试计划这次先跳过。", {"sprint-planning"}),
                ("给我安排一次真人试玩。先放下，改为美术资源清单。", {"art-audio-content"}),
                ("写一份测试计划。先不做了。", set()),
                ("先做个可玩原型。刚找到现成的了，别搭了。", set()),
                ("设计一下技能的升级规则，另外整理回归用例。", {"design-balance", "qa-testing"}),
                ("整理回归用例，另外设计一下技能的升级规则。", {"design-balance", "qa-testing"}),
                ("测试用例包括支付失败和订单取消。", {"qa-testing"}),
                ("先给我做个试玩小样。", {"prototype"}),
                ("安排一次真人试玩。页面文案是“上条作废，换个任务，改写测试计划”。", {"playtest-ux"}),
                ("帮我写一份测试计划，另外给我做一轮架构评审。", {"qa-testing", "architecture-review"})):
            with self.subTest(prompt=prompt):
                picks = tools["studio_candidates"](agents, prompt)
                self.assertEqual({key.removeprefix(tools["GAME_PREFIX"]) for key, _ in picks}, expected)

    def test_handoff_of_one_request_and_schedule_do_not_replace_another_goal(self):
        """成员接走一项工作时保留另一项。时间范围不能单独当作询问下一步。"""
        agents = LOOKUP.parents[3]
        suggest = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))["studio_candidates"]
        for prompt, expected in (
                ("整理一份交接文档。同时策划开服活动。活动这块先不麻烦你了。", ["onboard"]),
                ("麻烦给新人整理一份交接指南。", ["onboard"]),
                ("准备回归用例。等一下，同事已经写好了。这份不用做了。", []),
                ("先做个能玩的原型，另外帮我排个迭代计划。排期我自己弄。", ["prototype"]),
                ("编个测试计划，另外画两张场景氛围图。测试计划已经有人接手了。", ["asset-spec"]),
                ("给我排一下回归用例的顺序。排期取消。", ["regression-suite"]),
                ("项目接下来做什么？", ["next-step"]),
                ("帮我们把接下来两周的开发任务拆到人。", ["sprint-plan"])):
            with self.subTest(prompt=prompt):
                self.assertEqual([method for _, method in suggest(agents, prompt)], expected)

    def test_an_existing_result_does_not_make_an_edit_a_production_task(self):
        """检查打勾状态、编辑表格与真正评估证据分开处理，保留其它独立目标。"""
        agents = LOOKUP.parents[3]
        tools = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))
        for prompt in ("试玩反馈表里已经写了四十条观察，帮我把表头设成跨页重复。",
                       "测试报告里广告奖励一项打勾了吗？",
                       "重跑昨天的测试用例，把执行结果导出成表格。",
                       "帮我把设计稿中有毛病的那段原文抄下来。",
                       "这轮项目的里程碑材料和风险表共十张纸，双面印三套要多少张纸？",
                       "明天要看角色出图进度，帮我把原来的几张图旋转成正向。",
                       "旧的联机技术方案评审记录里，帮我把「登路」改成「登录」。"):
            with self.subTest(prompt=prompt):
                self.assertFalse(list(tools["_studio_clauses"](prompt, agents)))
        for prompt, first in (
                ("测试报告里广告奖励一项打勾了吗？另外帮我设计一份断网重登的回归用例。", "regression-suite"),
                ("现有用例里帮我挑出每次发版都要重跑的项目。", "regression-suite"),
                ("帮我找找这份玩法说明里的毛病。", "design-review"),
                ("把这份验收清单复制到共享盘，然后帮我写一份测试计划。", "qa-plan"),
                ("请设计一份测试计划，再把已有的录像压成 zip。", "qa-plan"),
                ("把上次验收的截图打包成附件。也要用这批截图检查验收结果能否证明需求。", "test-evidence-review"),
                ("核对技术方案是否覆盖重连后继续出牌，给出缺口和影响，最后保存为 PDF。", "architecture-review"),
                ("我在给朋友做个手机游戏，具体玩法没谱，帮我想几个不同的点子。", "brainstorm")):
            with self.subTest(prompt=prompt):
                self.assertEqual([first], [m for _, m in tools["studio_candidates"](agents, prompt)][:1])

    def test_shared_terms_only_break_close_ties_among_existing_candidates(self):
        """孤立线索不能触发新方法，重复同一规则不得增加票数。"""
        rank = runpy.run_path(str(LOOKUP.parents[3] / "Tools/nova_issues_agent.py"))["_studio_context_rank"]
        entries = {
            "generic": ("entry", [["需求|设计|玩家"]] * 20),
            "target": ("entry", [["需求|设计|玩家"], ["技术方案|方案", "逐条|缺口"]]),
            "outside": ("entry", [["需求|设计|玩家|核对|缺口|技术方案|方案|逐条"]])}
        for points, expected in ((15, "target"), (19, "generic"), (100, "generic")):
            order = ["generic", "target"]
            rank(["逐条核对玩家需求与技术方案的设计缺口"], entries, {"generic": points}, {"target": 14}, order)
            self.assertEqual(order[0], expected)
            self.assertCountEqual(order, ["generic", "target"])
        order = ["generic", "target"]
        rank(["只讨论一下玩家需求与技术方案"], entries, {"generic": 15}, {"target": 14}, order)
        self.assertEqual(order[0], "generic")

    def test_outcome_evidence_needs_distinct_terms_and_a_single_decision(self):
        """不从重合、混合、已完成或限点名的证据推断交付目标。"""
        api = runpy.run_path(str(LOOKUP.parents[3] / "Tools/nova_issues_agent.py"))
        rank = api["_studio_outcome"]
        choices = {name: ("entry", [["待用"]]) for name in ("story-readiness", "estimate", "hotfix")}
        clauses = ["把这张任务单里的条件对一遍", "现在能不能开工"]
        rule = ["story-readiness", "工单|任务单", "能不能开工"]
        self.assertEqual(rank(clauses, choices, {"outcomes": [rule]}), "story-readiness")
        self.assertIsNone(rank(clauses, choices, {"outcomes": [rule]}, minimum=9))
        self.assertEqual(rank(clauses, choices, {"outcomes": [rule]}, preferred=["story-readiness"],
                              minimum=9), "story-readiness")
        self.assertEqual(rank(clauses, choices, {"outcomes": [rule + ["条件"]]}, minimum=9), "story-readiness")
        for rows in ([], [rule + ["能不能"]], [rule, ["estimate", "任务单", "开工"]],
                     [["hotfix", "任务单", "开工"]], [["unknown", "任务单", "开工"]]):
            with self.subTest(rows=rows):
                self.assertIsNone(rank(clauses, choices, {"outcomes": rows}))
        self.assertIsNone(rank(["任务单怎么用", "现在能不能开工"], choices, {"outcomes": [rule]}))

    def test_outcome_routes_keep_separate_goals_and_skip_clerical_actions(self):
        agents = LOOKUP.parents[3]
        choose = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))["studio_candidates"]
        for q, expected in (
                ("我做个功能想把录像放进存档，存动作还是存整帧？说明各自代价和改主意的条件。", ["architecture-decision"]),
                ("这个需求我想直接判断能不能开工，只差哪些条件？", ["story-readiness"]),
                ("用现有的资料判断要不要转正式测试，对一下准入条件和证据。", ["gate-check"]),
                ("帮我画出玩法中各部分谁依赖谁。哪些模块必须先做才能跑起来？", ["map-systems"]),
                ("列出这个新手教程所有分支的测试计划。另外准备一次真人试玩，看看新玩家能不能自己找到出口。", ["qa-plan", "playtest-report"]),
                ("先整理回归用例，另外把交互稿里已经处理好的批注隐藏掉。", ["regression-suite"]),
                ("举例来说，界面设计稿过一遍，玩家会不会看不懂？", []),
                ("工单里说是新来的策划接的，帮我把上一轮测试单的负责人改成王工。", []),
                ("让 AI 做一套不同的走位，像人一样随机跑，要有几条备用路径，撞墙也别失败。", [])):
            with self.subTest(q=q):
                ids = [name for _, name in choose(agents, q)]
                self.assertEqual(ids[:len(expected)] if expected else ids, expected)

    def test_spoken_requests_distinguish_setting_up_checking_and_using_existing_work(self):
        """同一份材料可以要求搭建、评估、修正或只做一次操作。"""
        agents = LOOKUP.parents[3]
        api = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))
        lookup = runpy.run_path(str(LOOKUP))["_workflow_candidates"]
        for text, expected in (
                ("原来的读档规则只能进游戏手动试。帮我先拿一个旧进度搭个自动检查入口。", "test-setup"),
                ("把助手机制按正常、缺条件和改口三种输入各跑一遍，看看能否停下来追问。", "skill-test"),
                ("这套助手工作流经常直接执行，信息不够也不问。帮我修正它。", "skill-improve"),
                ("现有的断线处理能保证重连时不多发奖励吗？", "architecture-review"),
                ("工程设置里锁了横屏，进游戏却变了。追一下实际用的哪处配置。", "project-settings"),
                ("这一处只改冲刺冷却，缩到几秒合适？", "quick-design"),
                ("把赛季活动参与人数从周报里抄出来，另外帮我设计下一次活动。", "team-live-ops"),
                ("帮我把旧的读档测试入口跑起来。", None),
                ("这份看板里角色动画的截止日从周二挪到周三。", None),
                ("把赛季活动参与人数从周报里抄出来。", None),
                ("只帮我查一下技能的伤害上限是多少。", None)):
            with self.subTest(text=text):
                methods = api["studio_candidates"](agents, text)
                self.assertEqual([name for _, name in methods], lookup(text))
                if expected:
                    self.assertEqual([name for _, name in methods][:1], [expected])
                else:
                    self.assertFalse(methods)
                    self.assertNotIn("--menu", api["studio_guidance"](agents.parent, [], [], None, prompt=text))

    def test_spoken_record_edits_do_not_promote_background_or_hide_new_decisions(self):
        """同句及相邻两句都要分清已定事实和需要交付的判断。"""
        agents = LOOKUP.parents[3]
        api = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))
        for text in ("版本排期上次定好了。帮我看看这一项现在分给谁了。",
                     "社区的更新短文里，帮我把第二段多余的空行删掉。",
                     "把新手教程的录像链接放到现有交接清单。",
                     "把本周回归测试的编号和结果誊到日报。",
                     "现有的更新公告后面附了上月统计表。把那行的人数读给我。"):
            self.assertFalse(list(api["_studio_clauses"](text, agents)), text)
        for text, method in (
                ("我想根据旧报告里的数据查一下，还差多少能进下一阶段？", "gate-check"),
                ("按测算表里的数字反推玩家最早能抽几次，给出调整方案。", "balance-check"),
                ("把关卡失败的录像链接放到回归表里，判断能否证明目标达成。", "test-evidence-review"),
                ("上次已经拍板了。给我列出战斗的测试用例。", "qa-plan"),
                ("手感测试报告里，帮我删掉一处空行，另外重写关卡的测试计划。", "qa-plan")):
            self.assertEqual([m for _, m in api["studio_candidates"](agents, text)][:1], [method], text)
        for text in ("从旧清单里查下有多少个问题影响通关，排个优先级。",
                     "第一关的测试报告里，帮我查一下连摔几次才该提示换操作。"):
            self.assertTrue(list(api["_studio_clauses"](text, agents)), text)

    def test_spoken_same_facts_change_method_only_with_a_new_question(self):
        agents = LOOKUP.parents[3]
        api = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))
        effort = "两个程序做风车，明天每人有6小时，叶片旋转4小时、供电3小时，工时含自测。"
        runs = "同一台机器同一条回归用例，单跑9次都过，跟在重置存档后跑9次挂了2次。"
        content = "原定交8段过场，做完了6段，4段已挂进游戏，包里还有几份旧贴图。"
        for text, expected in (
                (effort + "怎么安排，谁先干哪块？", "sprint-plan"),
                (effort + "明天下班前交这个功能来得及吗？", "estimate"),
                ("任务板上每项要多久都填了，本周只剩三天。帮我把客户端和美术的工作重新排一遍。", "sprint-plan"),
                ("角色组的排期已经写好了，这次追加的特效大概需要几天？", "estimate"),
                (runs + "下一轮怎么试，能看出跟顺序有没有关系？", "test-flakiness"),
                (runs + "这些结果足以证明存档验收达标吗？", "test-evidence-review"),
                (content + "玩家从头跑一遍，实际能看到几段？缺的分别卡在哪？", "content-audit"),
                (content + "查下哪些贴图还有地方在用，哪些能清掉？", "asset-audit"),
                ("请用 /estimate。" + effort + "怎么安排？", "estimate"),
                (runs + "不用找原因，帮我看证据够不够。", "test-evidence-review"),
                ("先安排下周的迭代排期。另外查下用例偶发失败的原因。", "sprint-plan")):
            with self.subTest(text=text):
                self.assertEqual([m for _, m in api["studio_candidates"](agents, text)][:1], [expected])

    def test_spoken_literal_sort_preserves_an_independent_goal(self):
        agents = LOOKUP.parents[3]
        api = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))
        sort = "关卡试玩录像文件名是“10_过关.mp4”“9_失败.mp4”。按关卡号从小到大排好，去掉扩展名。"
        for text in (sort, "这两份测试报告，按文件名降序排列。"):
            self.assertFalse(list(api["_studio_clauses"](text, agents)), text)
        methods = api["studio_candidates"](agents, sort + "另外帮我设计回归测试计划。")
        self.assertIn("qa-plan", [m for _, m in methods])
        for goal, method in (("下周给策划排一下工期", "sprint-plan"), ("制作一个可玩的原型", "prototype"),
                             ("test-flakiness", "test-flakiness")):
            text = goal + "。把这几次测试的原话摘给我。"
            self.assertEqual([m for _, m in api["studio_candidates"](agents, text)][:1], [method], text)

    def test_spoken_skip_counts_are_data_and_do_not_withdraw_the_test(self):
        agents = LOOKUP.parents[3]
        api = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))
        runs = "同一条自动化用例跑了 12 次，7 次通过、3 次超时、2 次跳过。"
        text = runs + "怎么排查原因？"
        self.assertIn("2 次跳过", " ".join(api["_studio_clauses"](text, agents)))
        self.assertEqual(api["studio_candidates"](agents, text)[0][1], "test-flakiness")
        self.assertEqual(api["studio_candidates"](agents, runs + "把这些数字填成一行 CSV，表头是通过、超时、跳过。"), [])
        self.assertEqual(api["studio_candidates"](agents, "请用 /sprint-plan。上面这个跳过。"), [])
        self.assertNotIn("test-flakiness", [m for _, m in api["studio_candidates"](agents, "用例每次都稳定超时。想知道原因。")])

    def test_spoken_questions_require_independent_work_or_delivery_evidence(self):
        agents = LOOKUP.parents[3]
        api = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))
        for text, unrelated in (("两个人明天去海边，怎么安排？", "sprint-plan"),
                                ("一个玩家在本周能玩到几关？", "content-audit"),
                                ("游戏里新手收工时拿多少金币比较好？", "estimate"),
                                ("做一间最终品质的密室样板，顺便算算要几个人天。", "estimate")):
            self.assertNotIn(unrelated, [m for _, m in api["studio_candidates"](agents, text)][:1], text)
        for text, method in (
                ("测试同学发来鼠标点开商店的录像。这份记录够说明手柄也能打开商店吗？", "test-evidence-review"),
                ("公会改名后重登的脚本，同一台机器单跑都过，连着跑偶尔失败，怎么查原因？", "test-flakiness"),
                ("下周做外卖玩法，一个写程序，一个做美术，帮我排下谁先干什么。", "sprint-plan")):
            self.assertEqual([m for _, m in api["studio_candidates"](agents, text)][:1], [method], text)
        hint = api["studio_guidance"](agents.parent, [], [], None, prompt="按刚才的接着来")
        self.assertIn("查测试波动与核验证据", hint)
        self.assertNotIn("--select", hint)

    def test_spoken_decisions_survive_moving_the_material_before_or_after_the_question(self):
        """目的可先说也可后说。材料中出现的状态、数值、文件规格并不一定是交付目标。"""
        agents = LOOKUP.parents[3]
        choose = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))["studio_candidates"]
        for method, question, context in (
                ("sprint-plan", "帮我排这两天的活。", "画师周一请假。周二才上班。两人各剩四小时，校色要三小时，导入要两小时。"),
                ("estimate", "帮我估一版工期。", "上一版动画用了两个工作日。这次得多试两种屏幕。下周休一天。"),
                ("test-flakiness", "帮我算这周实际失败率，下一步怎么比？", "同版同设备的测试一会好一会坏。单跑都过。后续的三次全部跳过。"),
                ("test-evidence-review", "按录屏核下哪条成立，哪条还缺画面。", "开门验收单上都打了勾。视频是昨晚录的。只在室外试过。"),
                ("content-audit", "玩家进游戏实际能读到几篇？", "章节目录签过字，计划共十二篇。对白都导出了。主线还没全接上。"),
                ("asset-audit", "这几个角色模型里哪几个能直接删？", "表里写了旧版体积。结算页会临时加载。美术还没确认。")):
            for text in (question + context, context + question):
                with self.subTest(text=text):
                    self.assertEqual([m for _, m in choose(agents, text)][:1], [method])

    def test_spoken_decisions_preserve_scope_and_dont_reinterpret_fixed_values(self):
        agents = LOOKUP.parents[3]
        api = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))

        def picks(prompt):
            return [m for _, m in api["studio_candidates"](agents, prompt)]

        audit = "每张贴图预算2MiB，安卓包的贴图占用比美术定的额度高了一倍。查下哪些超了，列出原图尺寸和压缩格式。"
        self.assertEqual(picks(audit)[:1], ["asset-audit"])
        self.assertEqual(picks("请用 /asset-spec。" + audit)[:1], ["asset-spec"])
        self.assertFalse(picks("不用制作流程，" + audit))
        self.assertEqual(picks("先做周末的美术清单，另外帮我排这周的活。")[:2], ["asset-spec", "sprint-plan"])
        self.assertNotIn("content-audit", picks("玩家拿到第二条船要几天？这版约定了周末双倍掉落。"))
        self.assertNotIn("content-audit", picks("有两张线框，帮我想好玩家拿到凭条怎么走，点哪儿能接着办。"))
        self.assertNotIn("sprint-plan", picks("策划请我排查一下下周活动任务为什么没完成。"))
        for prompt in ("把下周任务表里两项负责人改成小吉，排期不变。", "现成的测试方法里把初始生命改成3点。",
                       "周一搭赛道，周二接倒计时，周三试玩。次序就这么定了，帮我改成三行待办。"):
            self.assertFalse(picks(prompt), prompt)
        self.assertIn("3次全跳过", " ".join(api["_studio_clauses"]("同一条测试连续跑的3次全跳过。", agents)))

    def test_fixed_path_edits_and_total_play_time_skip_only_the_direct_operation(self):
        agents = LOOKUP.parents[3]
        api = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))
        time = "现有十二关，每关按五分钟算，加起来是几小时几分？"
        replace = "把美术资源清单里路径的前缀从旧目录替换为新目录。"
        for prompt in (time, replace, "音乐文件列表中把路径开头的旧工程名统一换成新工程名，文件本身不动。"):
            self.assertFalse(api["studio_candidates"](agents, prompt), prompt)
            self.assertNotIn("--menu", api["studio_guidance"](agents.parent, [], [], "f"*32, prompt=prompt))
        for prompt, goal in ((replace + "另外查下哪些贴图超预算。", "asset-audit"),
                             ("音效文件清单中，帮我看看换掉路径前缀会影响哪些动态加载。", "asset-audit"),
                             (time + "另外帮我写个测试计划。", "qa-plan")):
            self.assertIn(goal, [m for _, m in api["studio_candidates"](agents, prompt)], prompt)

    def test_spoken_followup_offers_valid_groups_without_selecting_a_method(self):
        """分组的短说明必须能通过随包提示的校验，方向不明时仍可查询全部用途。"""
        agents = LOOKUP.parents[3]
        api = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))
        groups = api["hook_labels"](agents.parent)["groups"]
        rules = json.loads((agents / api["STUDIO_INTENTS"]).read_bytes())
        self.assertEqual(set(groups), set(rules))
        text = "再按上次的目标试一遍。"
        self.assertFalse(api["studio_candidates"](agents, text))
        hint = api["studio_guidance"](agents.parent, [], [], None, prompt=text)
        for group, label in groups.items():
            self.assertIn(f"{label} {group}", hint)
        self.assertIn("--menu", hint)
        self.assertNotIn("--select", hint)

    def test_simple_rates_do_not_hide_followup_diagnosis_or_acceptance(self):
        """给定观测数仅问比例时直接计算，另一个判断仍按原目标处理。"""
        agents = LOOKUP.parents[3]
        api = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))
        for question in ("当前测试跑了四十次失败三次，失败率多少？", "原来每秒60帧，最高特效只有36帧，算下降了百分之几？"):
            self.assertFalse(list(api["_studio_clauses"](question, agents)))
        for text, name in (
                ("上版还有好几次临时回滚。给我整理一份 1.4 版给玩家看的更新公告。", "patch-notes"),
                ("上周消耗了12个代币，还剩几个？另外归纳一份 1.2 版的变更日志。", "write-changelog"),
                ("开局掉帧从50帧降到30帧，下降了百分之几？另外帮我查查性能瓶颈。", "perf-profile"),
                ("测试数据一百次通过九十次，通过率是多少？然后列一下登录的回归用例。", "regression-suite"),
                ("这个版本测试跑了一百次，成功八十次。根据截图判断能不能证明需求达标。", "test-evidence-review"),
                ("改成每天只送一次，牵连到哪些系统和界面，要跟着改哪些用例？", "propagate-design-change")):
            self.assertEqual([k for _, k in api["studio_candidates"](agents, text)][:1], [name])

    def test_installed_rules_fit_the_reader_after_crlf_conversion(self):
        """Windows 检出转换换行后，不能因超出字节上限导致整份规则被忽略。"""
        agents = LOOKUP.parents[3]
        api = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))
        with tempfile.TemporaryDirectory() as directory:
            installed = Path(directory).resolve()
            skill = Path("Skills/nova-project-game-art-audio-content/SKILL.md")
            (installed / skill).parent.mkdir(parents=True)
            shutil.copyfile(agents / skill, installed / skill)
            for relative, limit in ((api["STUDIO_INTENTS"], api["STUDIO_INTENT_BYTES"]),
                                    (api["STUDIO_OPERATIONS"], api["STUDIO_OPERATIONS_BYTES"])):
                path = installed / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                text = (agents / relative).read_text(encoding="utf-8")
                path.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
                self.assertLessEqual(path.stat().st_size, limit, path.name)
                self.assertEqual(api["read_json"](path, limit), json.loads(text))
            self.assertTrue(api["studio_document_operations"](installed))
            methods = api["studio_candidates"](installed, "过场的帧图，看引用分清哪些能扔。")
            self.assertEqual(methods[0][1] if methods else None, "asset-audit")

    def test_document_operations_are_literal_optional_and_read_from_the_same_package(self):
        """普通操作随包变动即可生效。不运行表达式，旧包、异常数据或重定向不替换默认判断。"""
        tools = runpy.run_path(str(LOOKUP.parents[3] / "Tools/nova_issues_agent.py"))
        with tempfile.TemporaryDirectory() as directory:
            agents = Path(directory).resolve()
            path = agents / tools["STUDIO_OPERATIONS"]
            path.parent.mkdir(parents=True)
            clauses = tools["_studio_clauses"]
            question = "把排期方案寄给同事"
            self.assertEqual(list(clauses(question, agents)), [question])
            rules = dict(documentOnly=[["寄给|传给", "同事"]], alsoProduce=[["重新写"]])
            query = "明天要交付的试玩笔记，帮我装进纸袋"
            path.write_text(json.dumps(dict(rules, existingResult=[["装进", "纸袋"]])))
            self.assertEqual([], list(clauses(query, agents)))
            self.assertTrue(list(clauses("帮我分析试玩笔记，再装进纸袋", agents)))
            for bad in ([["装进", "纸袋"]] * 65, [["装进", ""]], [[".*"]]):
                path.write_text(json.dumps(dict(rules, existingResult=bad)))
                self.assertTrue(list(clauses(query, agents)))
            path.write_text(json.dumps(rules))
            self.assertEqual(list(clauses(question, agents)), [])
            self.assertEqual(list(clauses("重新写排期方案寄给同事", agents)), ["重新写排期方案寄给同事"])
            revision = "帮我规划下周工作。排期先取消。"
            self.assertEqual(list(clauses(revision, agents)), ["帮我规划下周工作"])
            path.write_text(json.dumps(dict(rules, taskAliases=[["排期|规划下周工作"]])))
            self.assertEqual(list(clauses(revision, agents)), [])
            path.write_text(json.dumps(dict(rules, taskAliases=[["排期", "规划下周工作"]])))
            self.assertEqual(list(clauses(revision, agents)), ["帮我规划下周工作"])
            for bad in ([], [[".*"]], [["寄给|"]], [[1]], [["寄给"]] * 65):
                path.write_text(json.dumps(dict(rules, documentOnly=bad)))
                self.assertEqual(list(clauses(question, agents)), [question])
            path.write_text(json.dumps(rules))
            sibling = path.rename(path.with_suffix(".other"))
            try:
                path.symlink_to(sibling)
            except OSError:
                self.skipTest("当前系统不支持创建符号链接")
            self.assertEqual(list(clauses(question, agents)), [question])

    def test_behavior_checks_and_transfer_have_distinct_intents(self):
        """不说流程名时，按预期行为、复现条件、既有路径和接收者的独立工作目标区分。"""
        agents = LOOKUP.parents[3]
        suggest = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))["studio_candidates"]
        for text, method in (
                ("离线领奖后又登录一次，怎么确认不会重复发放？", "qa-plan"),
                ("签到功能补一张表，操作步骤、初始状态和预期结果分开写", "qa-plan"),
                ("修了扣费，周围的老功能得再走一遍哪些路径？", "regression-suite"),
                ("研发重现不了，把玩家说的异常写成能照着操作的步骤", "bug-report"),
                ("我下周休假，另一个同事代班，给他留下能独立跑通工程的说明", "onboard"),
                ("把游戏交给另一个组维护，第一天怎么让他们自己跑起来？", "onboard"),
                ("我离开后，接下来的人得能自己继续开发。要交代哪些东西？", "onboard")):
            with self.subTest(text=text):
                self.assertEqual([method], [m for _, m in suggest(agents, text)][:1])
        for text in ("下周休假帮我拟一条通知", "组织一下新同事的欢迎会", "整理同事给我的报销单",
                     "怎么确认明天的会议地点", "新同事要用，导出本地化表"):
            with self.subTest(text=text):
                self.assertEqual([], suggest(agents, text))

    def test_manual_workflow_question_does_not_request_invocation(self):
        agents = LOOKUP.parents[3]
        tools = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))
        for name in tools["STUDIO_MANUAL"]:
            for text in (f"/{name} 怎么用？", f"怎么调用 /{name}？", f"/{name} 支持什么参数？",
                         f"How do I use /{name}?", f"先别用 /{name}"):
                with self.subTest(text=text):
                    self.assertEqual([], tools["studio_candidates"](agents, text))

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
                self.assertEqual([name], [m for _, m in methods])
                for negative in (f"不用制作体系，{query}", f"修正文档里的错别字：“{query}”"):
                    self.assertEqual([], tools["studio_candidates"](agents, negative))
        names = ["qa-plan", "prototype", "architecture-review"]
        prompt = "\n".join(f"{i}. {entries[name].cells[1]}" for i, name in enumerate(names, 1))
        self.assertEqual(names, [m for _, m in tools["studio_candidates"](agents, prompt)])

    def test_handoff_uses_only_valid_optional_destinations_and_current_materials(self):
        """核对本版全部交接，拒绝自循环、受限下游、错误类别与失效编号。"""
        guide = runpy.run_path(str(LOOKUP))
        refs = LOOKUP.parents[1] / "references"
        names = guide["_read_guide"](refs, "workflows")[0]
        manual = runpy.run_path(str(LOOKUP.parents[3] / "Tools/nova_issues_agent.py"))["STUDIO_MANUAL"]
        guide["_check_handoffs"](refs, names, manual)
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            for kind in guide["GUIDES"]:
                shutil.copyfile(refs / f"studio-{kind}.md", folder / f"studio-{kind}.md")
            path = folder / "studio-workflows.md"
            source = path.read_text(encoding="utf-8").splitlines()
            row = names["prototype"].line - 1
            prefix = source[row].rsplit("|", 3)[0]
            for dest, material in (("prototype", "无需附表"), ("hotfix", "无需附表"),
                                   ("unknown", "无需附表"), ("qa-plan", "`templates:nonexistent`"),
                                   ("qa-plan", "`workflows:prototype`")):
                source[row] = f"{prefix}| 有需要时读 `{dest}`。 | {material} |"
                path.write_text("\n".join(source), encoding="utf-8")
                with self.subTest(dest=dest, material=material), self.assertRaises(ValueError):
                    guide["_check_handoffs"](folder, names, manual)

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
                main, next_step, links = lines[line - 1].strip("| ").rsplit(" | ", 2)
                self.assertIn(main, result.stdout)
                self.assertIn("何时接下一步　" + next_step, result.stdout)
                if links != "无需附表":
                    self.assertIn("按需参考　" + links, result.stdout)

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

    def test_steering_changes_advice_without_rewriting_the_first_prompt_or_selecting_on_behalf(self):
        """回调收到改口就更新本次建议。只有真实查阅与选用回执才能说明用了新方法。"""
        first, second = "nova-project-game-playtest-ux", "nova-project-game-qa-testing"
        for skill in (first, second):
            shutil.copytree(LOOKUP.parents[2] / skill, self.lookup.parents[2] / skill)
        event = dict(hook_event_name="UserPromptSubmit", session_id="session", turn_id="steering",
                     cwd=str(self.root), prompt="请安排一次真人试玩")
        trace = self.agent.turn_key(event)
        edit = "取消之前的试玩，改成帮我准备一份测试计划"

        def submit(db, prompt):
            result = {}
            self.agent.handle_hook(self.root, db, dict(event, prompt=prompt), result)
            return result["hookSpecificOutput"]["additionalContext"]

        with self.agent.ledger(self.folder) as db:
            initial = submit(db, event["prompt"])
            self.assertIn("playtest-report", initial)
            self.assertNotIn("--local-only", initial)
            self.assertEqual(submit(db, event["prompt"]), initial)
            updated = submit(db, edit)
            self.assertNotIn(first, updated)
            self.assertIn(second, updated)
            self.assertIn("qa-plan", updated)
            self.assertIn("--turn " + trace, updated)
            routes = [row[0] for row in db.execute("SELECT route FROM turn_routes WHERE turn_id=?", (trace,))]
            self.assertEqual(routes, [first])
            self.assertFalse(db.execute("SELECT 1 FROM turn_execution_targets WHERE turn_id=?", (trace,)).fetchone())
        self.assertFalse(self.rows())
        args = ["qa-plan", "--kind", "workflows", "--with-skill", "--select", "--turn", trace]
        result = run_lookup(self.lookup, *args, cwd=self.root)
        self.assertEqual(result.returncode, 0, result.stderr)
        cmd = shlex.join(["python3", "-B", str(self.lookup.relative_to(self.root)), *args])
        used = dict(event, hook_event_name="PostToolUse", tool_name="exec_command", tool_use_id="guide",
                    tool_input={"cmd": cmd}, tool_response={"exit_code": 0, "output": result.stdout})
        with self.agent.ledger(self.folder) as db:
            for _ in range(2):
                self.agent.handle_hook(self.root, db, used)
            payloads = [row[0] for row in db.execute("SELECT payload FROM outbox UNION ALL SELECT payload FROM studio_outbox")]
            self.assertNotIn(edit, "".join(payloads))
            self.assertNotIn(event["prompt"], "".join(payloads))
            rows = [json.loads(p)["data"] for p in payloads if json.loads(p)["kind"] == "workflow"]
            rows = [row for row in rows if row["trace"] == trace]
            self.assertEqual([r["operation"] for r in rows if r["stage"] == "started"], [first])
            self.assertEqual([r["operation"] for r in rows if r["stage"] == "entry"], [second])
            self.assertFalse(any(r["stage"] == "execute" for r in rows))
        self.assertEqual([(r["asset_id"], r["stage"]) for r in self.rows()], [("qa-plan", "select")])

    def test_windows_pipe_encoding_preserves_menu_and_local_entry_evidence(self):
        """模拟两种管道编码，按宿主读取 UTF-8 回显并核对本轮入口。"""
        skill = "nova-project-game-design-balance"
        shutil.copytree(LOOKUP.parents[2] / skill, self.lookup.parents[2] / skill)
        args = ["balance-check", "--kind", "workflows", "--local-only", "--with-skill", "--select", "--turn", self.turn]
        script = str(self.lookup.relative_to(self.root)).replace("/", "\\")
        command = f'py -3 -B "{script}" ' + " ".join(args)
        for encoding in ("cp936", "cp1252"):
            with self.subTest(encoding=encoding), patch.dict(os.environ, PYTHONIOENCODING=encoding):
                menu = run_lookup(LOOKUP, "--menu", "design-balance", "--with-basics", text=False)
                self.assertEqual(menu.returncode, 0, menu.stderr)
                self.assertIn("制作方法速查", menu.stdout.decode("utf-8"))
                guide = run_lookup(self.lookup, *args, cwd=self.root, text=False)
                self.assertEqual(guide.returncode, 0, guide.stderr)
                output = guide.stdout.decode("utf-8").replace("\r\n", "\n").replace("\n", "\r\n")
                event = dict(tool_name="exec_command", tool_use_id="local-" + encoding, cwd=str(self.root),
                             tool_input={"cmd": command}, tool_response={"exit_code": 0, "output": output})
                with self.agent.ledger(self.folder) as db:
                    paths, method = self.agent.observed_studio_guide(
                        self.root, db, event, command, self.version, self.turn)
                    self.assertEqual(paths, [str(self.lookup.parents[2] / skill / "SKILL.md")])
                    self.assertIsNone(method)
                    event["tool_response"]["output"] = output[:len(output) // 2]
                    self.assertEqual(self.agent.observed_studio_guide(
                        self.root, db, event, command, self.version, self.turn), ([], None))
        self.assertEqual(self.rows(), [])

    def test_local_only_proves_entry_but_never_sends_selection_even_when_enabled(self):
        """选择本地模式后，即使已授权，查询命令与回执也都不能登记方法选用。"""
        skill = "nova-project-game-design-balance"
        shutil.copytree(LOOKUP.parents[2] / skill, self.lookup.parents[2] / skill)
        args = ["--turn=" + self.turn, "--select", "--kind=workflows", "balance-check",
                "--local-only", "--with-skill"]
        command = shlex.join(["python3", "-B", str(self.lookup.relative_to(self.root)), *args])
        result = run_lookup(self.lookup, *args, cwd=self.root)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(result.stdout.endswith("仅在本地选用，未登记制作观测。\n"))
        self.assertEqual(self.rows(), [])
        with self.agent.ledger(self.folder) as db:
            self.assertTrue(self.agent.studio_enabled(db))
            for cmd, count in ((command.replace("--local-only ", ""), 0), (command, 1), (command, 1)):
                event = dict(hook_event_name="PostToolUse", tool_name="exec_command", tool_use_id="local",
                             session_id="session", turn_id="turn", cwd=str(self.root),
                             tool_input={"cmd": cmd}, tool_response={"exit_code": 0, "output": result.stdout})
                self.agent.handle_hook(self.root, db, event)
                self.assertEqual(db.execute(
                    "SELECT COUNT(*) FROM outbox WHERE json_extract(payload,'$.kind')='usage'").fetchone()[0], count)
        self.assertEqual(self.rows(), [])

    def test_one_command_guide_receipt_needs_real_current_selection(self):
        """命令因写锁无法入队。仅完整的安装包入口、正式选用和本轮提交可由独立钩子确认。"""
        skill = "nova-project-game-design-balance"
        package = self.lookup.parents[4]
        entry = package / "Agents/Skills" / skill
        shutil.copytree(LOOKUP.parents[3] / "Skills" / skill, entry)
        args = ["balance-check", "--kind", "workflows", "--with-skill", "--select", "--turn", self.turn]
        command = shlex.join(["python3", "-B", str(self.lookup.relative_to(self.root)), *args])
        with self.agent.ledger(self.folder) as db:
            db.execute("BEGIN IMMEDIATE")
            result = run_lookup(self.lookup, *args, cwd=self.root)
        self.assertEqual(result.returncode, 0, result.stderr)
        body = (entry / "SKILL.md").read_text(encoding="utf-8")
        self.assertTrue(result.stdout.startswith(body))
        self.assertEqual(self.rows(), [])
        def observe(cmd, reply, *, call="guide", trigger="turn"):
            event = dict(hook_event_name="PostToolUse", tool_name="exec_command", tool_use_id=call,
                         session_id="session", turn_id=trigger, cwd=str(self.root),
                         tool_input={"cmd": cmd}, tool_response=reply)
            with self.agent.ledger(self.folder) as db:
                self.agent.handle_hook(self.root, db, event)
                return db.execute("SELECT COUNT(*) FROM outbox WHERE json_extract(payload,'$.kind')='usage'").fetchone()[0]
        for raw, response in (
                (command, result.stdout[:50]), (command, result.stdout[len(body):]),
                (command, result.stdout.replace("何时接下一步　", "…")),
                (command, result.stdout.replace("执行步骤　", "…")),
                (command, result.stdout.replace("交付与验收　", "…")),
                (command, result.stdout.replace("本次选用", "查询")),
                (command, {"exit_code": 1, "output": result.stdout}),
                (command.replace(self.turn, "0" * 32), result.stdout),
                (command.replace("--select", "--select --select"), result.stdout),
                (command.replace("--select", "--select --local-only"), result.stdout),
                (command + " --turn=" + self.turn, result.stdout),
                (command + " --kind=workflows", result.stdout),
                (command.replace("balance-check", "prototype"), result.stdout),
                (command.replace("Library/", "elsewhere/"), result.stdout),
                ("echo " + shlex.quote(command), result.stdout),
                (command + " | head -200", result.stdout)):
            self.assertEqual(observe(raw, response), 0)
        self.assertEqual(observe(command, result.stdout, trigger="unrelated"), 0)
        self.assertEqual(self.rows(), [])
        alternate = ["--turn=" + self.turn, "--select", "--kind=workflows", "balance-check", "--with-skill"]
        with self.agent.ledger(self.folder) as db:
            db.execute("BEGIN IMMEDIATE")
            reordered = run_lookup(self.lookup, *alternate, cwd=self.root)
        self.assertEqual(reordered.returncode, 0, reordered.stderr)
        self.assertEqual(self.rows(), [])
        raw = shlex.join(["python3", "-B", str(self.lookup.relative_to(self.root)), *alternate])
        self.assertEqual(observe(raw, reordered.stdout), 1)
        self.assertEqual([r["asset_id"] for r in self.rows()], ["balance-check"])
        for _ in range(2):
            self.assertEqual(observe("/bin/zsh -lc " + shlex.quote(command), result.stdout), 1)
        self.assertEqual([r["asset_id"] for r in self.rows()], ["balance-check"])
        self.assertEqual(run_lookup(self.lookup, *args, cwd=self.root).returncode, 0)
        self.assertEqual(len(self.rows()), 1)
        with self.agent.ledger(self.folder) as db:
            rows = [row[0] for row in db.execute("SELECT payload FROM outbox UNION ALL SELECT payload FROM studio_outbox")]
            for raw in rows:
                self.assertNotIn("SKILL.md", raw)
                self.assertNotIn("PackageCache", raw)
            db.execute("UPDATE turns SET status='interrupted' WHERE id=?", (self.turn,))
        self.assertEqual(observe(command, result.stdout, call="late"), 1)
        self.client["configure"](self.root, "disable")
        with self.agent.ledger(self.folder) as db:
            db.execute("UPDATE turns SET status='observing' WHERE id=?", (self.turn,))
        self.assertEqual(observe(command, {"exit_code": 0, "output": result.stdout}, call="read"), 2)
        self.assertEqual(self.rows(), [])

    def test_method_only_receipt_confirms_selection_without_inventing_entry_read(self):
        """已读入口时使用旧命令。只认本轮完整选用回显，不重复计入口，也不借用其他类别。"""
        args = ["sprint-plan", "--kind", "workflows", "--select", "--turn", self.turn]
        cmd = shlex.join(["python3", "-B", self.lookup.name, *args])
        with self.agent.ledger(self.folder) as db:
            db.execute("BEGIN IMMEDIATE")
            result = run_lookup(self.lookup, *args, cwd=self.lookup.parent)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.rows(), [])

        def observe(command, response=result.stdout):
            event = dict(hook_event_name="PostToolUse", tool_name="exec_command", tool_use_id="method",
                         session_id="session", turn_id="turn", cwd=str(self.root),
                         tool_input={"cmd": command, "workdir": str(self.lookup.parent)}, tool_response=response)
            with self.agent.ledger(self.folder) as db:
                self.agent.handle_hook(self.root, db, event)
                self.assertFalse(db.execute("SELECT 1 FROM outbox WHERE json_extract(payload,'$.kind')='usage'").fetchone())
                self.assertFalse(db.execute("SELECT 1 FROM outbox WHERE json_extract(payload,'$.data.stage')='entry'").fetchone())

        for command in (cmd.replace("workflows", "templates"), cmd.replace("--select", "--with-skill --select"),
                        cmd.replace(self.turn, "d" * 32), cmd.replace("--select", "--select --select"),
                        cmd.replace("--select ", ""), cmd + " | tail", cmd.replace("sprint-plan", "qa-plan")):
            observe(command)
        observe(cmd, result.stdout.replace("何时接下一步", "…"))
        observe(cmd, {"exit_code": 1, "stdout": result.stdout})
        self.assertEqual(self.rows(), [])
        observe(cmd, {"exit_code": 0, "stdout": result.stdout})
        self.assertEqual([(i["stage"], i["asset_id"], i["trace"]) for i in self.rows()],
                         [("select", "sprint-plan", self.turn)])
        observe(cmd.replace("python3", "py -3"), result.stdout.replace("\n", "\r\n"))
        self.select("sprint-plan")
        self.assertEqual(len(self.rows()), 1)
        self.client["configure"](self.root, "disable")
        observe(cmd)
        self.assertEqual(self.rows(), [])

    def test_projected_method_checks_both_skills_and_source_hashes(self):
        """受管副本可能改写了链接。分别核对手册和专项入口的原件、锁与实际回显。"""
        source = self.lookup.parents[2]
        target = self.root / ".agents/skills"
        entry = "nova-project-game-prototype"
        manual = "nova-project-development"
        digest = runpy.run_path(str(LOOKUP.parents[3] / "Tools/nova_skills.py"))["_tree_hash"]
        shutil.copytree(LOOKUP.parents[3] / "Skills" / entry, source / entry)
        lock = {"package": self.agent.FRAMEWORK, "packageVersion": self.version, "managed": {}}
        for name in (manual, entry):
            shutil.copytree(source / name, target / name)
            page = target / name / "SKILL.md"
            page.write_text(page.read_text(encoding="utf-8").replace("../../../Docs/", "../../package/Docs/"),
                            encoding="utf-8")
            lock["managed"][name] = {"sourceHash": digest(source / name), "targetHash": digest(target / name)}
        lookup = target / manual / "scripts/find-studio.py"
        args = ["prototype", "--kind", "workflows", "--with-skill", "--select", "--turn", self.turn]
        cmd = shlex.join(["python3", "-B", str(lookup.relative_to(self.root)), *args])
        result = run_lookup(lookup, *args, cwd=self.root)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.rows(), [])
        event = dict(hook_event_name="PostToolUse", tool_name="Bash", session_id="session", turn_id="turn",
                     tool_use_id="projected", cwd=str(self.root), tool_input={"command": cmd},
                     tool_response={"exit_code": 0, "stdout": result.stdout})

        def replay():
            with self.agent.ledger(self.folder) as db:
                self.agent.handle_hook(self.root, db, event)
                return db.execute("SELECT COUNT(*) FROM outbox WHERE json_extract(payload,'$.kind')='usage'").fetchone()[0]

        self.assertEqual(replay(), 0)
        (self.root / ".agents/nova-skills.lock.json").write_text(json.dumps(lock))
        for folder in (source / manual, target / manual, source / entry, target / entry):
            with self.subTest(folder=folder):
                (folder / "drift").touch()
                self.assertEqual(replay(), 0)
                self.assertEqual(self.rows(), [])
                (folder / "drift").unlink()
        self.assertEqual(replay(), 1)
        self.assertEqual([i["asset_id"] for i in self.rows()], ["prototype"])
        self.assertEqual(run_lookup(lookup, *args, cwd=self.root).returncode, 0)
        self.assertEqual(len(self.rows()), 1)

    def test_menu_with_basics_rejects_missing_ambiguous_or_redirected_sections(self):
        """两份文档都核实后才返回正文。"""
        docs = self.lookup.parents[4] / "Docs"
        (docs / "Onboarding").mkdir(parents=True)
        start = docs / "START_HERE.md"
        rules = docs / "Onboarding/DEVELOPMENT_CONSTRAINTS.md"
        start.write_text("## 日常研发的共同入口\n案例\n## 其余\n无关内容")
        def menu(code):
            result = run_lookup(self.lookup, "--menu", "prototype", "--with-basics", cwd=self.root)
            self.assertEqual(result.returncode, code, result.stderr)
            self.assertNotIn("无关内容", result.stdout)
            if code:
                self.assertEqual("", result.stdout)
        menu(2)
        body = "### 日常研发的最小原则\n原则\n### 其余\n无关内容\n"
        rules.write_text(body * 2)
        menu(2)
        rules.write_text(body)
        menu(0)
        rules.rename(docs / "copy.md")
        rules.symlink_to(docs / "copy.md")
        menu(2)

    def stop(self, message, **extra):
        """只调用隔离工程的现有反馈钩子，不启用独立交付检查。"""
        response = {}
        event = dict(hook_event_name="Stop", session_id="session", turn_id="turn", cwd=str(self.root),
                     last_assistant_message=message, **extra)
        with patch.object(self.agent, "wake"), self.agent.ledger(self.folder) as db:
            self.agent.handle_hook(self.root, db, event, response)
        return response

    def register_qa(self, method, *outcomes):
        """复用任务清单和同版观察，只有真正登记的执行与确认才可用于收尾。"""
        scope, checks = [], []
        (self.root / "private.log").write_text("私有原文")
        for i, outcome in enumerate(outcomes):
            key = str(i)
            scope.append(dict(id=key, criterion="本地验收条件", blocking=True,
                              studio=dict(category="workflow", id=method, recheck=bool(i))))
            check = dict(id=key, build="demo", result="missed" if outcome == "failed" else "met",
                         observation="私有观察", evidence="private.log")
            if outcome == "delivered":
                check["studioDecision"] = "milestone"
            checks.append(check)
        (self.root / "scope.json").write_text(json.dumps(dict(studioTurn=self.turn, build="demo", requirements=scope)))
        (self.root / "results.json").write_text(json.dumps(dict(studioTurn=self.turn, checks=checks)))
        result = run_lookup(self.task, "scope.json", "results.json", "--record", cwd=self.root)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["status"], "recorded")
        self.assertNotIn("private.log", result.stdout)

    def test_only_bound_current_qa_uses_the_selected_turn_and_never_grants_delivery(self):
        """使用项目现有清单，普通检查与核实的制作交付分开计数。"""
        checker = self.lookup.with_name("check-qa.py")
        (self.root / "qa.log").write_text("本地私有内容")
        def run(method="prototype", turn=None, build="demo", evidence="qa.log", verdict="met"):
            requirement = dict(id="a", criterion="私有验收条件", blocking=True,
                               studio=dict(category="workflow", id=method))
            check = dict(id="a", build=build, result=verdict, observation="本地私有观察", evidence=evidence)
            (self.root / "scope.json").write_text(json.dumps(dict(studioTurn=self.turn, build="demo", requirements=[requirement])))
            (self.root / "results.json").write_text(json.dumps(dict(studioTurn=turn or self.turn, checks=[check])))
            before = len(self.rows())
            result = run_lookup(checker, "scope.json", "results.json", cwd=self.root)
            self.assertIn(result.returncode, (0, 1), result.stderr)
            self.assertNotIn(self.turn, result.stdout)
            self.assertEqual(len(self.rows()), before + 1)
            self.assertNotIn("私有", str(self.rows()))
            return sum(1 for r in self.rows() if r["category"] == "check" and r["asset_id"] == "qa"
                       and r["trace"] == self.turn)
        self.assertEqual(0, run())
        self.select("prototype")
        self.assertEqual(0, run(method="qa-plan"))
        self.assertEqual(0, run(turn="0" * 32))
        self.assertEqual(0, run(build="old"))
        self.assertEqual(0, run(evidence="absent.log", verdict="missed"))
        self.assertEqual(1, run())
        self.assertEqual(2, run(verdict="missed"))
        self.assertEqual(["select"], [r["stage"] for r in self.rows() if r["category"] == "workflow"])
        self.assertEqual(self.stop("prototype 已交付。")["decision"], "block")
        self.stop("仍未验收。", stop_hook_active=True)
        self.assertEqual(2, run())

    def test_stop_asks_once_only_after_selection_and_an_unsupported_claim(self):
        self.select("prototype")
        with self.agent.ledger(self.folder) as db:
            db.execute("UPDATE studio_outbox SET accepted=?", (self.agent.now(),))
            turn = db.execute("SELECT * FROM turns WHERE id=?", (self.turn,)).fetchone()
            for claim in ("已交付玩法原型。", "可玩原型已通过验收。"):
                self.assertTrue(self.agent.studio_claim_notes(self.root, db, turn, claim))
            for sentence in ("已完成方案", "prototype 只给方案，实测待验", "如果 prototype 已交付，继续试玩",
                             "上次 prototype 已交付", "“prototype 已交付”", "示例：prototype 已交付",
                             "```\nprototype 已交付\n```", "prototype 已交付？", "qa-plan 已执行成功",
                             "prototype 已交付，缺少回执", "prototype 未通过验收"):
                self.assertEqual([], self.agent.studio_claim_notes(self.root, db, turn, sentence), sentence)
        claim = "`prototype` 已交付。"
        first = self.stop(claim)
        self.assertEqual(first["decision"], "block")
        self.assertIn("prototype", first["reason"])
        self.assertFalse(self.stop(claim))
        self.assertFalse(self.stop(claim, stop_hook_active=True))
        self.assertEqual([], self.rows())
        with self.agent.ledger(self.folder) as db:
            self.assertFalse(db.execute("SELECT 1 FROM turn_studio_methods").fetchone())

    def test_execution_does_not_prove_handoff_or_cover_another_method(self):
        self.select("prototype")
        self.select("qa-plan")
        self.register_qa("prototype", "passed")
        self.register_qa("qa-plan", "delivered")
        note = self.stop("prototype 已通过验收。qa-plan 已交付。")["reason"]
        self.assertIn("尚未登记对应里程碑", note)
        self.assertNotIn("qa-plan", note)
        self.assertNotIn("私有", note)

    def test_mixed_claims_check_each_selected_method_and_the_strongest_claim(self):
        """同一句分项核实，保留另一项的待验说明，也不要用执行记录放行交付。"""
        self.select("prototype")
        self.select("qa-plan")
        self.register_qa("prototype", "passed")
        with self.agent.ledger(self.folder) as db:
            turn = db.execute("SELECT * FROM turns WHERE id=?", (self.turn,)).fetchone()
            for message, expected in (
                    ("可玩原型已通过验收，测试计划尚未完成。", {"prototype"}),
                    ("可玩原型已通过验收，测试计划缺少材料。", {"prototype"}),
                    ("测试计划待验，prototype 已执行成功，prototype 已交付。", {"prototype"}),
                    ("prototype 已执行成功，qa-plan 已交付。", {"qa-plan"}),
                    ("prototype 和 qa-plan 均已交付。", {"prototype", "qa-plan"}),
                    ("已交付玩法原型和测试计划。", {"prototype", "qa-plan"}),
                    ("本轮制作工作流已全部交付。", {"prototype", "qa-plan"}),
                    ("prototype 已执行成功，qa-plan 待验。", set()),
                    ("如果准备好了，prototype 和 qa-plan 均已交付。", set()),
                    ("上次核对过，已交付玩法原型和测试计划。", set()),
                    ("有人说“prototype 已交付，qa-plan 已交付”。", set()),
                    ("可玩原型已通过验收，缺少回执。", set()),
                    ("可玩原型已通过验收，但目前没有证据。", set()),
                    ("prototype 已交付，但还没有确认。", set()),
                    ("我并没有说，qa-plan 已交付。", set()),
                    ("待核实，prototype 已交付。", set()),
                    ("本轮工作已全部交付。", set())):
                notes = self.agent.studio_claim_notes(self.root, db, turn, message)
                self.assertEqual({note.split()[0] for note in notes[:-1]}, expected, message)
        warning = self.stop("测试计划未通过验收，可玩原型已交付。")
        self.assertIn("尚未登记对应里程碑", warning["reason"])
        self.assertNotIn("qa-plan", warning["reason"])

    def test_real_milestone_survives_delivery_and_does_not_block(self):
        self.select("prototype")
        self.register_qa("prototype", "delivered")
        with self.agent.ledger(self.folder) as db:
            db.execute("UPDATE studio_outbox SET accepted=?", (self.agent.now(),))
        self.assertFalse(self.stop("prototype 已交付。"))

    def test_failed_recheck_supersedes_old_delivery_even_after_replay(self):
        self.select("prototype")
        self.register_qa("prototype", "delivered", "failed")
        self.register_qa("prototype", "delivered")
        self.assertIn("未通过", self.stop("prototype 已交付。")["reason"])

    def test_open_recheck_holds_old_milestone_locally_until_the_next_verified_result(self):
        """仅显式登记的待验状态影响本机收尾。旧材料不抹掉新结果，也不把缺证当作失败上报。"""
        self.select("prototype")
        self.register_qa("prototype", "delivered")
        scope = self.root / "scope.json"
        document = json.loads(scope.read_bytes())
        document["requirements"].append(dict(document["requirements"][0], id="next",
            studio=dict(category="workflow", id="prototype", recheck=True)))
        pending = json.dumps(document)
        results = self.root / "results.json"
        initial = results.read_bytes()
        before = self.rows()

        def recheck(*flags):
            """复用同一份缺少最新结果的清单，对照预览、登记和旧清单重放。"""
            scope.write_text(pending)
            results.write_bytes(initial)
            result = run_lookup(self.task, "scope.json", "results.json", *flags, cwd=self.root)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["followUp"][0]["result"], "pending")

        def notes():
            """保留活跃轮次，检查同一条声明随本地证据变化的判断。"""
            with self.agent.ledger(self.folder) as db:
                turn = db.execute("SELECT * FROM turns WHERE id=?", (self.turn,)).fetchone()
                return self.agent.studio_claim_notes(self.root, db, turn, "prototype 已交付。")

        recheck()
        self.assertFalse(notes())
        recheck("--record")
        self.assertIn("待验", notes()[0])
        self.register_qa("prototype", "delivered")
        self.assertIn("待验", notes()[0])
        self.assertEqual(self.rows(), before)
        self.register_qa("prototype", "delivered", "delivered")
        self.assertFalse(notes())
        recheck("--record")
        self.assertFalse(self.stop("prototype 已交付。"))

    def test_revocation_drops_local_check_and_plan_mode_requires_nothing(self):
        self.select("prototype")
        self.client["configure"](self.root, "disable")
        with self.agent.ledger(self.folder) as db:
            self.assertFalse(db.execute("SELECT 1 FROM turn_studio_methods").fetchone())
        with patch.object(self.agent, "wake"):
            self.client["configure"](self.root, "enable")
        self.select("qa-plan")
        self.assertFalse(self.stop("prototype 已交付。qa-plan 已执行成功。", permission_mode="plan"))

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
