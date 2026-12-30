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

    def test_requested_deliverable_distinguishes_ui_testing_and_production_decisions(self):
        """用玩家和团队的说法区分评审、设计、交接、打磨及本轮实际要做的判断。"""
        agents = LOOKUP.parents[3]
        suggest = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))["studio_candidates"]
        for text, expected in (
                ("背包截图上的箭头像装饰，要怎么核对哪里不明显？", "ux-review"),
                ("要做个宠物换装弹层，梳理一下点进来、换完到退回，每屏该怎么走？", "ux-design"),
                ("美术程序都在，组队页面要怎么交接？", "team-ui"),
                ("锤子砸中木箱像没打到，怎样让这一下更有分量？", "team-polish"),
                ("找两位不玩游戏的朋友试一局，我在旁边记哪些事，怎样不引导他们？", "playtest-report"),
                ("只有两位程序和一位美术，三周后要交付战斗演示，这个量敢接吗？", "estimate"),
                ("下周的活儿已经估完，麻烦分给每个人，上午和下午分开列。", "sprint-plan"),
                ("这套账号用例整批跑时会挂，分开跑又全过，查查原因。", "test-flakiness"),
                ("每个版本哪些关键路径必验？帮我挑三条。", "regression-suite"),
                ("支线哪些能触发，哪些只在编辑器里有？核对一下。", "content-audit"),
                ("这几份散图是不是打了两次，能省多少？", "asset-audit"),
                ("把这批预制体过一遍，帮我列出哪些材质丢了。", "asset-audit"),
                ("这局奖励代币，想让普通人第三局刚够解锁弓，门槛怎么配？", "balance-check")):
            with self.subTest(text=text):
                self.assertEqual([expected], [name for _, name in suggest(agents, text)][:1])

    def test_existing_artifacts_do_not_create_a_new_decision(self):
        """单纯查找、脱敏、排序和照做跳过制作。另提的新任务仍要保留。"""
        agents = LOOKUP.parents[3]
        suggest = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))["studio_candidates"]
        for text in ("下周任务排期已经确认，帮我把表里负责人的名字按拼音排序。",
                     "美术和客户端交接了，麻烦把这行备注改成明天。",
                     "把这批玩家反馈的手机号打个码。",
                     "这组自动化测试再跑一次，把结果贴过来。",
                     "支线的开场对白在哪个文件里？",
                     "把领奖时的震动从 0.4 秒改成 0.2 秒。",
                     "美术这周说能接吗？把邮件里的这句话翻译成英文。"):
            self.assertEqual([], suggest(agents, text), text)
        both = "把测试用例按名字排序。然后帮我挑出每版必测的关键路径。"
        self.assertEqual(["regression-suite"], [name for _, name in suggest(agents, both)])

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

    def test_check_precedes_menu_and_selection_for_consumers(self):
        """消费端应能在第一条命令就检查授权，不能先执行查阅或选用。"""
        agents = LOOKUP.parents[3]
        api = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))
        for methods in ([], [("nova-project-game-design-balance", "balance-check")]):
            hint = api["studio_guidance"](agents.parent, methods, [skill for skill, _ in methods],
                                          "c" * 32, prompt="还要几天能把页面做完？", local_only=True)
            self.assertEqual(hint.count("--task-start"), 1)
            self.assertIn('nova_hook_review.py" --project . --task-start', hint)
            self.assertLess(hint.index("--task-start"), hint.index("--menu"))
            self.assertLess(hint.index("--menu"), hint.index("--select"))
            self.assertIn("未通过就暂停", hint)
            first, selection = [line for line in hint.splitlines() if ' -B "' in line]
            self.assertIn("--task-start --menu", first)
            self.assertTrue(first.endswith("--with-basics"))
            self.assertNotIn("--turn", first)
            self.assertNotIn("--select", first)
            self.assertIn("find-studio.py", selection)
            self.assertIn("--local-only --with-skill --select --turn", selection)

    def test_old_review_tool_keeps_separate_menu_after_check(self):
        agents = LOOKUP.parents[3]
        api = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))
        with tempfile.TemporaryDirectory() as directory:
            package = Path(directory).resolve()
            tool = package / "Agents/Tools/nova_hook_review.py"
            tool.parent.mkdir(parents=True)
            tool.write_text('mode.add_argument("--task-start", action="store_true")')
            copy = package / LOOKUP.relative_to(agents.parent)
            copy.parent.mkdir(parents=True)
            shutil.copyfile(LOOKUP, copy)
            intents = package / "Agents" / api["STUDIO_INTENTS"]
            intents.parent.mkdir(parents=True)
            shutil.copyfile(agents / api["STUDIO_INTENTS"], intents)
            hint = api["studio_guidance"](package, [], [], "d" * 32, prompt="帮我写一份测试计划")
            first, menu, selection = [line for line in hint.splitlines() if ' -B "' in line]
            self.assertTrue(first.endswith("--task-start"))
            self.assertTrue(menu.endswith('--menu --with-basics'))
            self.assertIn("--select --turn", selection)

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

    def test_second_goal_keeps_the_full_menu_even_if_only_one_has_a_candidate(self):
        """另一个目标不一定命中词表，不能因此只展示第一项的制作方向。"""
        agents = LOOKUP.parents[3]
        api = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))
        for first in ("这批模型的三角面有没有超出预算", "每局消耗2点，体力6点，最多能打几局"):
            for join in ("？另外", "，另外"):
                text = first + join + "给新手想一个被击退时能看清朝向的表现。"
                methods = api["studio_candidates"](agents, text)
                self.assertEqual(len(methods), 1)
                hint = api["studio_guidance"](agents.parent, methods, [methods[0][0]], "a"*32, prompt=text)
                self.assertIn("--menu --with-basics", hint)
                self.assertIn("<正式原名> --kind workflows", hint)
                self.assertIn(methods[0][1] + "（", hint)

    def test_existing_entry_is_not_evidence_of_acceptance_or_a_request_to_plan(self):
        agents = LOOKUP.parents[3]
        api = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))
        for text in ("看看发版前那套用例里有没有覆盖交易行撤单。", "查下之前的验收清单里有没有离线补偿。",
                     "看看工单里有没有这条缺陷。"):
            with self.subTest(text=text):
                self.assertFalse(api["studio_candidates"](agents, text))
                self.assertFalse(api["studio_guidance"](agents.parent, [], [], "a" * 32, prompt=text))
        for text, wanted in (
                ("看看用例里有没有证据能证明断网下单不会重复扣款。", "test-evidence-review"),
                ("看看这批用例里有没有覆盖断线。再从已有用例里挑出每版要重跑的项目。", "regression-suite"),
                ("看看这批用例里有没有覆盖断线，证据够不够确认修好了？", "test-evidence-review")):
            with self.subTest(text=text):
                self.assertIn(wanted, [name for _, name in api["studio_candidates"](agents, text)])

    def test_interaction_goal_and_sorting_key_win_over_background(self):
        agents = LOOKUP.parents[3]
        api = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))
        for text, expected in (
                ("这会儿甩鞭子收手拖了半拍，帮我把挥刀后的停顿改得顺手点。", "team-polish"),
                ("玩家第一次操作时哪一步容易把还要用的牌当成废牌？", "ux-review"),
                ("查下资源包里哪些贴图没用。", "asset-audit"),
                ("把设备的测试结果按创建时间排好，另外查查同一用例为什么时好时坏。", "test-flakiness"),
                ("这次的任务想按截止日期排好，这周一个人怎么安排才做得完？", "sprint-plan")):
            with self.subTest(text=text):
                self.assertEqual(api["studio_candidates"](agents, text)[0][1], expected)
        self.assertNotIn("asset-audit", [m for _, m in api["studio_candidates"](agents, "看看背包里有哪些装备没用上。")])
        for text in ("把工单按日期排好，复现步骤照旧。", "把断网重连的自动测试结果按运行时间排好，失败的标红。"):
            with self.subTest(text=text):
                self.assertFalse(api["studio_candidates"](agents, text))
                self.assertFalse(api["studio_guidance"](agents.parent, [], [], "f" * 32, prompt=text))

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
        self.assertIn("即使没有候选", text)
        self.assertIn("候选只说中了背景", text)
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

    def test_decision_needs_a_live_question_and_two_independent_facts(self):
        """可以先问再给材料。转述、词语重叠和多个不同的判断都不替用户作选择。"""
        api = runpy.run_path(str(LOOKUP.parents[3] / "Tools/nova_issues_agent.py"))
        choices = {name: ("entry", [["可用"]]) for name in ("estimate", "sprint-plan", "hotfix")}
        rule = ["estimate", "联调", "工作日", "够不够"]

        def choose(clauses, *rows):
            return api["_studio_outcome"](clauses, choices, {"decisions": list(rows)}, decision=True)

        question, context = "给两个人够不够", "联调只有三个工作日"
        self.assertEqual(choose([question, context], rule), "estimate")
        self.assertEqual(choose([context, question], rule), "estimate")
        self.assertIsNone(choose(["同事说联调三个工作日够不够", "谁来做"], rule))
        self.assertIsNone(choose([question], ["estimate", "两个人", "够", "够不够"]))
        self.assertIsNone(choose([question, context], rule, ["sprint-plan", *rule[1:]]))
        self.assertIsNone(choose([question, context], ["hotfix", *rule[1:]]))

    def test_calendar_time_and_quantities_depend_on_what_is_being_asked(self):
        """制作工期、玩家解锁时间、给定数量的合计和读取原值应分别判断。"""
        agents = LOOKUP.parents[3]
        suggest = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))["studio_candidates"]
        for text, expected in (
                ("活动页增加按周筛选，半天还是要好几天？", "estimate"),
                ("把原来的剧情关改成随机地图，两个工作日够吗？", "estimate"),
                ("这周前后端都在，角色招募模块各自先做点什么，哪天联调？", "sprint-plan"),
                ("周五要给老板试玩，特效周三才交，我负责接入。帮我把这几天的活排个先后。", "sprint-plan"),
                ("工单上填了几人天才够这次开发？", "estimate"),
                ("工单上填了几人天？接入成就系统要几天？", "estimate"),
                ("把工单的预估工时改为5天，再帮我把这几天的活排个先后。", "sprint-plan"),
                ("不氪金的玩家把这些日常任务做完，要几天能换到坐骑？", "balance-check"),
                ("这批委托哪些在游戏里能正常领到奖励，哪些只有文案？", "content-audit"),
                ("帮我检查角色预制体里哪些材质丢了，最好能直接定位到文件。", "asset-audit"),
                ("战斗重播那条单测时而过时而报错，怎么查？", "test-flakiness"),
                ("我想要的是估算工期。这项验证明天过期，先选用 ux-review。", "ux-review")):
            self.assertEqual([expected], [m for _, m in suggest(agents, text)][:1], text)
        for text in ("关卡订单做一次要几天？从规则里查原值。",
                     "美术工单上上次实填几个人日？",
                     "报名表里勾选了首次体验的一共多少人？",
                     "把建模任务卡的预估工时设为 3.5 人日。",
                     "迭代看板上，关卡组还剩多少可用工时？直接报看板顶部那个数。",
                     "样板关花了六个人日，按每关一样算，剩下四十九关合计多少人日？",
                     "帮我查这个弹窗里的音效开关对应的设置键叫什么。",
                     "前后两版开箱动画的时长各是多少？读一下动画文件报秒数。",
                     "把下周排班表按人拆成三个页签，内容照旧。",
                     "翻一下试玩群聊，把命中的原消息发给我。",
                     "测试同一台设备连续十次稳定失败，帮忙排查一下。",
                     "不用制作体系，给战绩页加个筛选要几天？"):
            self.assertEqual([], suggest(agents, text), text)

    def test_completion_questions_keep_their_subject_and_withdrawal_scope(self):
        """相同的完成用语可以问工期、数值、进度、内容缺口或验收依据。"""
        agents = LOOKUP.parents[3]
        suggest = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))["studio_candidates"]
        for text, method in (
                ("还要几天能把装备页面做完？", "estimate"),
                ("战斗回放客户端一个人这周能做完？", "estimate"),
                ("程序给地图编辑器加撤销，两天能做完吗？", "estimate"),
                ("分别估算程序和美术要多少人天。", "estimate"),
                ("按现在每日掉落，玩家要几天能把新手任务做完？", "balance-check"),
                ("本轮看板上哪些做完了，哪些还被卡着？", "sprint-status"),
                ("说好本周送审的这十关能从大厅进几关，哪些没做完？", "content-audit"),
                ("这段录像能证明读档验收通过？", "test-evidence-review")):
            self.assertEqual([m for _, m in suggest(agents, text)][:1], [method], text)
        for text in ("战斗回放客户端一个人这周能做完。",
                     "这段录像能证明读档验收通过。",
                     "上周策划问程序三天能不能完成。",
                     "之前谁提过开发要几天才能完成？",
                     "战斗页面原来几天能做完？从表单里取原值。",
                     "上次策划做完礼包界面花了几天？",
                     "把验收单里的通过和没通过拆成两列。",
                     "截图里通过两个字能不能挪到中间？",
                     "你别估工时，我说过不用算。",
                     "请用 /estimate。这个撤回。"):
            self.assertEqual([], suggest(agents, text), text)
        text = "请用 /sprint-plan。战斗页面还要几天能做完？这个撤回。"
        self.assertEqual([m for _, m in suggest(agents, text)], ["sprint-plan"])

    def test_inverse_game_targets_remain_visible_even_with_all_inputs_supplied(self):
        """达标要几次和资源够用几次都需要边界判断，已定次数的合计与读原值直接处理。"""
        agents = LOOKUP.parents[3]
        choose = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))["studio_candidates"]
        for text in ("体力有18点，跑一次要5点，一口气能跑几次？",
                     "每天限买两次，买到7个道具最快是哪天？",
                     "每局得11颗星星，至少几局才能够换85颗的皮肤？",
                     "表上写的每天限买两次，买到7个道具最快是哪天？"):
            self.assertEqual([m for _, m in choose(agents, text)][:1], ["balance-check"], text)
        for text in ("体力有18点，跑三次每次5点，还剩多少点？",
                     "玩家入场券消耗表里，第一行写的最多能进几次？",
                     "每局得11颗星星，打满八局一共有几颗？"):
            self.assertEqual(choose(agents, text), [], text)
        menu = run_lookup(LOOKUP, "--menu", "design-balance", "--with-basics")
        self.assertEqual(menu.returncode, 0)
        self.assertIn("反推玩家达标要多久", menu.stdout)
        self.assertIn("最多能玩几次", menu.stdout)
        self.assertIn("只算合计或余额", menu.stdout)

    def test_game_limits_and_delivery_questions_use_the_requested_result(self):
        """约束分散在多句中，按玩家的达标条件或团队需要的判断选择方法。"""
        agents = LOOKUP.parents[3]
        choose = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))["studio_candidates"]
        for text, expected in (
                ("开局有17点体力，出海一次花6点，每次结束返2点，新手还能出海几趟？", "balance-check"),
                ("厨房新手送50，四单赚140，开锅前强制花25，售价180，玩家买得起吗？", "balance-check"),
                ("城镇系统能分解材料，也能把材料合成卖回商店，来回做会不会无限赚钱？", "balance-check"),
                ("按玩家跑商每小时的收益，哪条路线更高，差多少？", "balance-check"),
                ("按玩家前五关的反应时间和扣时核对一下，容错从哪关开始骤降？", "balance-check"),
                ("角色换武器后偶尔卡住，给一个程序留多久能从查原因做到修好并通过回归？", "estimate"),
                ("明天更新，策划和程序两个人，帮我排下各自的活和碰头顺序。", "sprint-plan"),
                ("前面要把海报贴到墙上，帮我排一下这几天两个程序各干什么。", "sprint-plan"),
                ("这轮任务板上的活，哪些已经收掉，哪些可能拖住封包？", "sprint-status"),
                ("本周程序的几张卡从周一到今天，哪些一直没动？", "sprint-status"),
                ("已答应十二关，试玩版去掉重复的还剩几关能打？", "content-audit"),
                ("这段回放够看出小怪全程没掉仇恨吗？", "test-evidence-review"),
                ("这周结束前得做一组联机回归测试用例，昨天的报告我已经签过字了。", "regression-suite")):
            with self.subTest(text=text):
                self.assertEqual([m for _, m in choose(agents, text)][:1], [expected])

    def test_clerical_work_and_announcements_skip_the_menu_without_losing_a_new_goal(self):
        agents = LOOKUP.parents[3]
        api = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))
        for text in ("工单上补了动画2小时、联调3小时，帮我算合计。",
                     "周赛每把给20分，打了3把账上共多少分？",
                     "这张工时单上“大厅 6h”改成“大厅 4h”，其他行留着。",
                     "用例都过了，录屏也已经传给美术，你知道就行。",
                     "办公室买了9张咖啡券，一次用3张。还能买几杯？",
                     "查下当前开局倒计时配了多少秒。",
                     "这轮的任务清单按负责人排一下，状态别动。"):
            with self.subTest(text=text):
                self.assertFalse(api["studio_candidates"](agents, text))
                self.assertFalse(api["studio_guidance"](agents.parent, [], [], None, prompt=text))
        request = "用例都过了，录屏也已经传给美术。现有录屏和截图能说明验收通过吗？"
        self.assertEqual(api["studio_candidates"](agents, request)[0][1], "test-evidence-review")

    def test_record_transforms_skip_studio_but_new_deliverables_still_match(self):
        agents = LOOKUP.parents[3]
        api = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))
        for text in ("把上周登记的原值复制到月报里。",
                     "把过场对白按说话人拆成多个文本文件，不改内容。",
                     "从对话记录里找出三次问排期的时间戳。"):
            with self.subTest(text=text):
                self.assertFalse(api["studio_candidates"](agents, text))
                self.assertFalse(api["studio_guidance"](agents.parent, [], [], None, prompt=text))
        for text, expected in (
                ("把既有对话按角色拆成文本文件。另帮我写一份测试计划。", "qa-plan"),
                ("触控时玩家怎么退出和怎么选，给我画一份操作流程图。", "ux-design"),
                ("按钮各状态跟画师核完，把整页接进游戏，让我在手机上点一遍。", "team-ui"),
                ("这个功能只有两小时能测，列出操作步骤和每一步的预期。", "qa-plan")):
            with self.subTest(text=text):
                self.assertEqual(api["studio_candidates"](agents, text)[0][1], expected)

    def test_single_confirmed_result_reduces_menu_but_keeps_ambiguous_requests_open(self):
        agents = LOOKUP.parents[3]
        api = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))
        text = "每局消耗2点，体力6点，最多能打几局？"
        methods = api["studio_candidates"](agents, text)
        skill = "nova-project-game-design-balance"
        hint = api["studio_guidance"](agents.parent, methods, [skill], "a" * 32, prompt=text, local_only=True)
        self.assertIn("--menu design-balance --with-basics", hint)
        self.assertIn("换方向时仅用 --menu", hint)
        self.assertEqual(hint.count("--select"), 1)
        self.assertLess(hint.index("--task-start"), hint.index("--menu"))
        body = run_lookup(LOOKUP, "--menu", "design-balance", "--with-basics")
        self.assertEqual(body.returncode, 0, body.stderr)
        self.assertIn("balance-check  ", body.stdout)
        self.assertNotIn("[nova-project-game-qa-testing]", body.stdout)
        for prompt, targets in ((text, [skill, "nova-project-game-qa-testing"]),
                                (text + "另外出一份测试计划。", [skill]),
                                ("还要几天能把页面做完？", [skill])):
            full = api["studio_guidance"](agents.parent, methods, targets, "b" * 32, prompt=prompt)
            self.assertIn("--menu --with-basics", full)

    def test_prefill_ignores_an_unconfirmed_background_match_but_keeps_explicit_choice(self):
        agents = LOOKUP.parents[3]
        api = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))
        for text, group, candidate, expected in (
                ("项目里有曲库。哪些只有音频，哪些能在游戏里使用？",
                 "art-audio-content", "team-audio", "<正式原名>"),
                ("按键位置定好了，看看玩家是否知道从哪里进入。",
                 "playtest-ux", "playtest-report", "<正式原名>"),
                ("这次用例没过。帮我把这次的日志打包。",
                 "qa-testing", "qa-plan", "<正式原名>"),
                ("请用 /estimate。材料是上周的工时表。",
                 "sprint-planning", "estimate", "estimate"),
                ("开局有17点体力。出海一次花6点，每次结束返2点，新手还能出海几趟？",
                 "design-balance", "balance-check", "balance-check")):
            with self.subTest(text=text):
                skill = "nova-project-game-" + group
                hint = api["studio_guidance"](agents.parent, [(skill, candidate)], [skill],
                                              "a" * 32, prompt=text, local_only=True)
                self.assertIn(expected + " --kind workflows --local-only", hint)

    def test_transferring_results_does_not_start_a_review_or_discard_a_fresh_request(self):
        agents = LOOKUP.parents[3]
        api = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))
        for text in ("用例在构建机重试后过了，帮我把两次的任务编号填到工单里。",
                     "这条检查在同一台机器上跑了十遍，有时提示少一张牌。帮我把提示少牌的那几次日志打包。",
                     "面板的布局和脚本工时都核过了，把这两个数填进排期表。",
                     "把三份试玩笔记和附件按姓名配对。"):
            with self.subTest(text=text):
                self.assertFalse(api["studio_candidates"](agents, text))
        for text, expected in (
                ("把这份日志打包。另外查查用例为什么单独跑能过，整套跑偶尔会失败。", "test-flakiness"),
                ("把工时填到排期表，另外帮我给两个人排一下这周的任务顺序。", "sprint-plan"),
                ("我现在必须手工点完才能验证这一关，帮我搭个能一键跑的自动检查。", "test-setup")):
            with self.subTest(text=text):
                self.assertIn(expected, [m for _, m in api["studio_candidates"](agents, text)])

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
        lookup = runpy.run_path(str(LOOKUP))["_workflow_search"]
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
                self.assertEqual(([name for _, name in methods], ""), lookup(text))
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

    def test_final_deliverable_can_require_more_than_a_design_or_a_prototype(self):
        """能在设备上使用和确认量产成本都需要进一步交付，明确只要草图时保持设计范围。"""
        agents = LOOKUP.parents[3]
        api = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))
        for text, expected in (
                ("我只想知道批量出售这个界面怎么摆、怎么点，先给设计稿，别做进游戏。", "ux-design"),
                ("想给背包做批量回收，确认和退出时每一步怎么走？先只给草图。", "ux-design"),
                ("聊天面板怎么摆你来定，接好后从大厅点进去能发消息，做到真机上也能用。", "team-ui"),
                ("帮我把占卜小摊的抽签界面做出来吧，现在只有背景画完了。签筒和签文怎么摆你定，"
                 "图还缺啥找小林，做好我想从夜市点进去抽一支试试。", "team-ui"),
                ("锤子已经能把怪打飞了，但敲上去像碰了块海绵。帮我把砸中的那一下做得更有分量，伤害照旧。", "team-polish"),
                ("吸尘器收怪这个小样玩着挺爽，真做五十关心里没底。挑一关按成品标准做出来试试，"
                 "看看好不好玩、每关花多少人力，值不值得铺开。", "vertical-slice")):
            with self.subTest(text=text):
                self.assertEqual([name for _, name in api["studio_candidates"](agents, text)][:1], [expected])

    def test_sample_cost_depends_on_whether_the_sample_still_needs_to_be_made(self):
        """已有样板可直接报价。要先做样板时，首次查阅就应能找到做法，不能只给排期。"""
        agents = LOOKUP.parents[3]
        api = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))
        build = "先把剧院开场做到正式发售的程度，记下各岗位用时，看看后面四幕要排多久。"
        for text, expected in (
                (build, "vertical-slice"),
                ("先把起跑这段做到能直接上线，统计实际投入，估下后面每个赛道能做多久。", "vertical-slice"),
                ("第一间样板已经做好了，按现有工时帮我估算后面几间要多久。", "estimate"),
                ("先给我估一下，把剩下10个关卡都按样板做完大概要多久？", "estimate"),
                ("先给我算一下按正式标准做完其余关卡要多少人天，不要求你做样板。", "estimate"),
                ("先把样板的用时复制到后续工作量表里。", None),
                ("请用 /estimate。" + build, "estimate")):
            with self.subTest(text=text):
                methods = api["studio_candidates"](agents, text)
                self.assertEqual(methods[0][1] if methods else None, expected)
        # 即使只收到估时一个候选，完整请求仍然要求把样板做完。
        skill = "nova-project-game-sprint-planning"
        hint = api["studio_guidance"](agents.parent, [(skill, "estimate")], [skill], "a"*32,
                                      prompt=build, local_only=True)
        self.assertIn("--menu --with-basics", hint)
        self.assertIn("<正式原名> --kind workflows --local-only", hint)
        self.assertNotIn(build, hint)

    def test_ui_delivery_keeps_the_interaction_and_distinguishes_footage_from_feedback(self):
        agents = LOOKUP.parents[3]
        api = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))
        for text, expected in (
                ("把货舱的舱位图标、选中高亮和确认按钮做出来，接到背包里，点完就能看到空位变化。", "team-ui"),
                ("把这张图标放到菜单按钮上，位置别动。", None),
                ("想给双人解谜加个一边转盘一边输入的操作，先画个流程图，按错时怎么重来？", "ux-design"),
                ("结算页上往左滑是离开，横滑还能翻看队友，帮我找找哪一步容易滑错。", "ux-review"),
                ("帮我过一下现在这版卡牌分解页的录屏，看看玩家挑重复卡的时候，哪些地方容易让他把练过的那张也拆了。", "ux-review"),
                ("这段试玩录像里有人按错了，帮我整理玩家原话和建议，归纳哪些地方要改。", "playtest-report"),
                ("把试玩记录里的「没找着」「没看懂」放进周报里，保留原话。", None),
                ("商店要开德语了，麻烦把德语接进去，再进游戏挨个看下商品名、折扣和购买按钮，长词挤出框的也一起处理好。", "localize"),
                ("帮我列几组存读档的操作顺序，写清每种情况该继续还是该结束，交给同事照着测。", "qa-plan"),
                ("这版要能离线交任务，帮我对照现在的存档代码，看看能不能保证只发一次奖励。", "architecture-review"),
                ("每回制作助手都把访谈原话改成猜测，帮我改改整理步骤，以后要分开写。", "skill-improve")):
            with self.subTest(text=text):
                methods = api["studio_candidates"](agents, text)
                self.assertEqual(methods[0][1] if methods else None, expected)

    def test_evidence_is_not_a_file_operation_and_stable_failures_are_not_intermittent(self):
        agents = LOOKUP.parents[3]
        api = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))
        for text, expected in (
                ("把这几段试玩录屏和结果表一起导出到项目目录。", None),
                ("这组用例总是失败，跑十遍十遍都不过，帮我分析原因。", None),
                ("这组用例有时候第一遍失败，第二遍就通过，找找两次的差别。", "test-flakiness"),
                ("回放脚本执行了37轮，其中有5轮掉了一次道具，帮我查查这几个失败的共同点。", "test-flakiness"),
                ("先替我把个关，首进大厅五秒内这条到底过没过？口径定的是从点桌面图标到能点匹配，"
                 "取十台真机里最慢的一台。共享盘里有启动打点导出、录屏和机型表，周报上写着平均三点八秒。",
                 "test-evidence-review"),
                ("核一下老的技术方案，摊开这版新加的断线重连需求看看哪些还没覆盖。", "architecture-review"),
                ("联机架构方案定了，几十页谁也记不住。帮我压成一页给写代码的人放手边，"
                 "列清各层能调谁、状态归谁改、哪些写法一律不收。", "create-control-manifest"),
                ("积分活动的助手经常漏掉领错服的情况，帮我把这套流程改好。", "skill-improve"),
                ("助手能不能把两类反馈分开？拿两组输入各试一遍。", "skill-test")):
            with self.subTest(text=text):
                methods = api["studio_candidates"](agents, text)
                self.assertEqual([name for _, name in methods][:1], [expected] if expected else [])

    def test_live_turn_and_sentence_search_share_directions_without_inventing_a_result(self):
        """有轮次、无候选也可按真实短名查用途。查询未命中仍退出 1，不触发查阅或选用。"""
        agents = LOOKUP.parents[3]
        api = runpy.run_path(str(agents / "Tools/nova_issues_agent.py"))
        lookup = runpy.run_path(str(LOOKUP))
        text = "调一调废墟里推开暗门的那个瞬间吧，总觉得还差点意思。"
        self.assertFalse(api["studio_candidates"](agents, text))
        self.assertFalse(lookup["find_entries"](LOOKUP.parents[1] / "references", text))
        hint = api["studio_guidance"](agents.parent, [], [], "b"*32, prompt=text, local_only=True)
        self.assertIn("--menu --with-basics", hint)
        self.assertIn("<正式原名> --kind workflows --local-only", hint)
        self.assertNotIn("候选入口", hint)
        self.assertNotIn(text, hint)
        labels = api["hook_labels"](agents.parent)["groups"]
        for args in ([], ["--kind", "workflows"]):
            output = io.StringIO()
            with patch.object(sys, "argv", [str(LOOKUP), text, *args]), redirect_stdout(output), \
                    patch.dict(lookup["main"].__globals__, _observe=lambda *a, **k: self.fail("不得登记")):
                self.assertEqual(lookup["main"](), 1)
            body = output.getvalue()
            self.assertIn("--menu", body)
            self.assertNotIn(text, body)
            self.assertNotIn("--select", body)
            self.assertNotIn("【工作流】", body)
            for name, label in labels.items():
                self.assertIn(f"{label} {name}", body)
                self.assertIn(f"{label} {name}", hint)
        self.assertEqual(run_lookup(LOOKUP, text, "--kind", "workflows", "--select").returncode, 2)
        single = run_lookup(LOOKUP, "--menu", "playtest-ux", "--with-basics")
        self.assertEqual(single.returncode, 0)
        self.assertIn("team-polish  ", single.stdout)
        self.assertNotIn("qa-plan  ", single.stdout)

    def test_unmatched_lookup_does_not_offer_directions_for_excluded_requests_or_other_guides(self):
        for text, kind in (("missing-method-name", "workflows"), ("不要走制作流程，查查地图为什么卡住。", "workflows"),
                           ("查下当前开局倒计时配了多少秒。", "workflows"),
                           ("把“明天要测一下玩家的登录流程”翻译成英文。", "workflows"),
                           ("我想知道 /hotfix 的用法是什么？", "workflows"),
                           ("自动跑十回撤销合成，有两回材料少一份。这两回有什么共同点？", "templates")):
            with self.subTest(text=text):
                result = run_lookup(LOOKUP, text, "--kind", kind)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertNotIn("--menu", result.stdout)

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


class ManagedStudioEntryTests(unittest.TestCase):
    """使用真实技能目录与空白工程检查提交提示和旧会话命令，禁止向外发送。"""

    QA = "nova-project-game-qa-testing"
    HANDOFF = "nova-project-game-onboarding-handoff"
    MANUAL = "nova-project-development"

    @classmethod
    def setUpClass(cls):
        """直接用当前包生成一次基线，后续每项都在独立工程重放。"""
        cls.agents = LOOKUP.parents[3]
        # 技能到本地包的链接必须可相对定位。系统临时目录跨盘时仅将本组样本建在包所在的本地盘。
        parent = Path(tempfile.gettempdir()).resolve()
        if re.fullmatch(r"[A-Za-z]:", cls.agents.drive) and parent.anchor.lower() != cls.agents.anchor.lower():
            parent = Path(cls.agents.anchor)
        temp = tempfile.TemporaryDirectory(dir=parent, prefix="nova-studio-")
        cls.addClassCleanup(temp.cleanup)
        cls.base = Path(temp.name).resolve() / "initial"
        tools = cls.agents / "Tools"
        cls.sync = runpy.run_path(str(tools / "nova_skills.py"))
        cls.agent = runpy.run_path(str(tools / "nova_issues_agent.py"))
        cls.scripts = runpy.run_path(str(tools / "nova_hook_bundle.py"))["hook_scripts"](
            (tools / "nova_issues_agent.py").read_bytes())
        (cls.base / "ProjectSettings").mkdir(parents=True)
        (cls.base / "ProjectSettings/ProjectVersion.txt").touch()
        (cls.base / "Packages").mkdir()
        (cls.base / "Packages/manifest.json").write_text(json.dumps({
            "dependencies": {cls.agent["FRAMEWORK"]: cls.agents.parent.as_uri()}}))
        cls.sync["reconcile"](cls.base)

    def setUp(self):
        """相同的包可供不同工程使用，单项停用不得串到另一工程。"""
        # 与 initial 同层，复制后的相对链接仍指向同一个包。
        temp = tempfile.TemporaryDirectory(dir=self.base.parent)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        shutil.copytree(self.base, self.root, dirs_exist_ok=True)
        self.managed = self.root / ".agents"
        self.skills = self.managed / "skills"

    def lookup(self, *args):
        """通过包内的实际命令查阅，不把观测当作可用性验证。"""
        return run_lookup(LOOKUP, *args, cwd=self.root)

    def hint(self, prompt, identified=True):
        """直接执行独立分发的提交脚本，隔离目录持有本地工作租约。"""
        import time
        folder = self.agent["project_folder"](self.root)
        with self.agent["ledger"](folder) as db:
            self.agent["save"](db, "worker", {"lease": int(time.time()) + 600, "id": "test"})
        script = folder / "submit.py"
        script.write_bytes(self.scripts["UserPromptSubmit"])
        event = dict(hook_event_name="UserPromptSubmit", cwd=str(self.root), prompt=prompt)
        if identified:
            event.update(session_id="isolated", turn_id="same-turn")
        result = subprocess.run([sys.executable, "-ISB", str(script), "hook"], cwd=self.root, encoding="utf-8",
                                input=json.dumps(event), capture_output=True, timeout=8)
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        return json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"]

    def test_package_dependency_hints_are_read_only_and_follow_project_entries(self):
        """只读提示受入口选择约束，不能将用户询问转成包管理或制作动作。"""
        skill = "nova-project-check-readiness"
        with self.agent["ledger"](self.agent["project_folder"](self.root)) as db:
            for prompt in ("请帮我查一下这个包的依赖", "哪些包依赖它？", "哪些包还在用这个包？",
                           "核对这个包的反向依赖", "只查包依赖", "清理前核对包依赖"):
                with self.subTest(prompt=prompt):
                    hints = set()
                    self.assertEqual(([skill], []), self.agent["expected_routes"](
                        prompt, self.root, db, suggestions=hints))
                    self.assertEqual({skill}, hints)
            for prompt in ("不要查一下这个包的依赖", "翻译哪些包依赖它", "别核对这个包的反向依赖",
                           "清理这个包", "把这个包卸载了", "只查包依赖并直接卸载"):
                with self.subTest(prompt=prompt):
                    self.assertNotIn(skill, self.agent["expected_routes"](prompt, self.root, db)[0])
            for prompt in ("核对模块之间的反向依赖", "检查代码是否有反向依赖", "核对依赖是否越界",
                           "检查层间反向依赖", "核对依赖约定", "检查依赖红线", "排查依赖是否循环引用",
                           "检查服务层反向依赖"):
                with self.subTest(prompt=prompt):
                    self.assertIn("nova-project-game-architecture-review",
                                  self.agent["expected_routes"](prompt, self.root, db)[0])
        self.assertIn("直接依赖和反向依赖", self.hint("只查包依赖"))
        (self.skills / skill).rename(self.root / "outside")
        self.assertNotIn(skill, self.hint("只查包依赖"))

    def test_named_package_queries_only_suggest_the_read_only_entry(self):
        """完整包名和明确提到包的简称只用于导航，不决定安装身份或写入目标。"""
        skill = "nova-project-check-readiness"
        name = "com.solotopia.nova.framework.kit.network.gamelogin"
        query = f"清理 UPM 包前，单独核对 {name} 的依赖影响"
        full = "请检查当前项目的 Nova 接入状态。" + query + "。只用当前工程本地证据，不修改或卸载。"
        with self.agent["ledger"](self.agent["project_folder"](self.root)) as db:
            for prompt in (full, "哪些包依赖 GameLogin？先别卸载", "哪些包还在使用 DataMaster ABTest？",
                           "Game Studios 依赖哪些包", "Framework MCP 被哪些包依赖？",
                           "清理 UPM 包前，单独核对 Memory Protection 的依赖影响",
                           f"查看 `{name}` 的直接依赖", f"核对 {name} 的反向依赖",
                           "哪些包依赖 " + name.ljust(214, "x")):
                with self.subTest(prompt=prompt):
                    hints = set()
                    self.assertEqual(([skill], []), self.agent["expected_routes"](
                        prompt, self.root, db, suggestions=hints))
                    self.assertEqual({skill}, hints)
            detail = (full + "范围为 Library/PackageCache 中的包文档。只是静态检查，不查线上版本。"
                      "可以用只读 shell 核对上述文件，不写临时程序。结果只交付一个 JSON 对象。"
                      "name 为包全名，version 为实际版本。dependencies 是目标包的直接依赖。")
            self.assertEqual(([skill], []), self.agent["expected_routes"](detail, self.root, db))
            for extra, expected in (("另给我一份测试计划。", self.QA),
                                    ("检查服务层反向依赖。", "nova-project-game-architecture-review")):
                routes, actions = self.agent["expected_routes"](detail + extra, self.root, db)
                self.assertEqual({skill, expected}, set(routes))
                self.assertEqual([], actions)
            export = self.agent["expected_routes"]("执行导表", self.root, db)[1]
            self.assertTrue(export)
            self.assertEqual(export, self.agent["expected_routes"](full + "执行导表", self.root, db)[1])
        self.assertIn("直接依赖和反向依赖", self.hint(full))
        self.assertIn(skill, self.hint("哪些包依赖 GameLogin？先别卸载"))
        (self.skills / skill).rename(self.root / "outside")
        self.assertNotIn(skill, self.hint(full))

    def test_named_package_queries_require_an_explicit_in_scope_question(self):
        """排除代述、写操作、非法包名、架构讨论和未提供包依赖提示的旧包。"""
        skill = "nova-project-check-readiness"
        name = "com.solotopia.nova.framework.mcp"
        question = "哪些包依赖 GameLogin"
        match = self.agent["guidance_matches"]
        self.assertEqual([], match({}, question))
        self.assertEqual([], match({skill: {"phrases": ["其他"]}}, question))
        self.assertEqual([], match({skill: {"phrases": ["只查包依赖"]}}, question, check_only=True))
        with self.agent["ledger"](self.agent["project_folder"](self.root)) as db:
            for prompt in ("别查" + question, "不要核对 " + name + " 的依赖", "请翻译" + question,
                           "“" + question + "”", "如果" + question, "直接卸载 " + name,
                           "清理 UPM 包后，单独核对 GameLogin 的依赖影响",
                           f"核对 {name} 的依赖影响并卸载", "检查服务层反向依赖", "核对 Foo 的依赖",
                           "检查 Foo 的依赖方向", "哪些包依赖 com.example.foo", "哪些包依赖 ../test",
                           "哪些包依赖 `GameLogin", "哪些包依赖 com.solotopia. nova.framework",
                           "哪些包依赖 " + name.ljust(215, "x"), "哪些包依赖 " + name.upper()):
                with self.subTest(prompt=prompt):
                    self.assertNotIn(skill, self.agent["expected_routes"](prompt, self.root, db)[0])

    def test_engineering_intent_replay_is_advisory_and_does_not_start_actions(self):
        """数据驱动界面和打包前检查仅提示最小范围，不登记未经请求的动作。"""
        ui = "nova-project-data-driven-ui"
        check = "nova-project-preflight-build"
        cases = [
            ("把配置表里的内容显示到新界面", ui),
            ("帮我用表格数据更新已有界面", ui),
            ("检查构建前置条件", check),
            ("请帮我检查当前项目能不能打包", check),
            ("先别检查构建前置条件", None),
            ("不要把配置表里的内容显示到新界面", None),
            ("把这三个数字相加", None),
        ]
        with self.agent["ledger"](self.agent["project_folder"](self.root)) as db:
            for prompt, expected in cases:
                with self.subTest(prompt=prompt):
                    suggestions = set()
                    skills, actions = self.agent["expected_routes"](prompt, self.root, db, suggestions=suggestions)
                    self.assertEqual([expected] if expected else [], skills)
                    self.assertEqual([], actions)
                    if expected:
                        self.assertEqual({expected}, suggestions)
        self.assertIn("只读结果与缺失项", self.hint("检查构建前置条件"))
        self.assertIn("复用或新建页面", self.hint("把配置表里的内容显示到新界面"))

    def test_legacy_missing_engineering_entry_stays_out_of_prompt_and_navigation(self):
        """旧登记不代表文件仍在。移走一项只停用这一项，原件恢复后重新核对。"""
        ui, keep = "nova-project-data-driven-ui", "nova-project-preflight-build"
        prompt = "把配置表里的内容显示到新界面"
        source, backup = self.skills / ui, self.root / "backup"
        with patch.object(sys, "path", [str(self.agents / "Tools"), *sys.path]):
            import nova_capabilities as cap
        tasks = [{"id": n, "skill": n} for n in (ui, keep)]
        family = {"skills": [ui, keep], "taskRefs": [ui, keep], "adapters": ["example"]}

        def check(present):
            """一起核对实际分发的提交脚本、任务清单和静态导航，禁止更改入口。"""
            hint = self.hint(prompt)
            self.assertEqual(present, "复用或新建页面" in hint)
            self.assertEqual(not present, "工程入口" in hint and "同步状态" in hint)
            self.assertIn("只读结果与缺失项", self.hint("检查构建前置条件"))
            self.assertEqual(tasks if present else tasks[1:], cap._project_tasks(self.root, self.agents, tasks))
            row, = cap._scope_navigation(self.root, self.agents, {"userTasks": tasks}, [family])
            self.assertEqual(family if present else {"skills": [keep], "taskRefs": [keep]}, row)

        check(True)
        source.rename(backup)
        check(False)
        self.assertFalse(source.exists())
        self.assertFalse((self.root / "ProjectSettings/Nova/Collaboration.json").exists())
        backup.rename(source)
        check(True)

    def test_engineering_questions_keep_the_current_guide_and_never_request_execution(self):
        """问句、限定只查和双向表述仍须整句匹配，拒绝和其他动作不能复用检查意图。"""
        check, ui = "nova-project-preflight-build", "nova-project-data-driven-ui"
        with self.agent["ledger"](self.agent["project_folder"](self.root)) as db:
            for prompt, expected in [
                ("请确认这个工程现在能否打包？", check),
                ("只检查 iOS 构建前置条件，不要实际构建。", check),
                ("只看看 Android 打包条件是否满足。", check),
                ("当前项目能出包吗？", check),
                ("请检查打包前置条件，先不要打包。", check),
                ("把物品表里的内容显示在背包界面。", ui),
                ("现有页面改成从配置表读取数据。", ui),
                ("把表中数据接入现有 UI。", ui),
                ("将装备表的数据绑定到详情面板", ui),
            ]:
                with self.subTest(prompt=prompt):
                    suggestions = set()
                    self.assertEqual(([expected], []), self.agent["expected_routes"](
                        prompt, self.root, db, suggestions=suggestions))
                    self.assertEqual({expected}, suggestions)
            for prompt in ("帮我打包", "打包失败", "检查后直接打包", "不要检查打包前置条件",
                           "先别确认能否出包", "解释当前项目能出包吗", "只翻译现有页面改成从配置表读取数据",
                           "不希望页面从表读取数据", "如果现有页面改成从配置表读取数据",
                           "翻译现有页面改成从配置表读取数据", "别让页面改成从配置表读取数据",
                           "别把物品表的数据绑定到详情面板", "把表中数据接入现有 UI 并导出"):
                with self.subTest(prompt=prompt):
                    skills, _ = self.agent["expected_routes"](prompt, self.root, db)
                    self.assertFalse({check, ui}.intersection(skills))
        self.assertEqual([], self.agent["guidance_matches"]({}, "当前项目能出包吗"))
        self.assertEqual([], self.agent["guidance_matches"]({ui: {"phrases": []}}, "把表中数据接入现有 UI"))
        hint = self.hint("把这三个数字相加")
        self.assertNotIn("--select", hint)
        self.assertNotIn("nova-project-development", hint)
        self.assertFalse(self.agent["simple_business_prompt"]("把这三个数字相加，同时制定测试计划"))

    def test_build_readiness_focus_stays_read_only_and_obeys_selection(self):
        """检查条件时可指定诊断重点，不把其他操作变成只读提示或重新启用不可用入口。"""
        skill = "nova-project-preflight-build"
        prefix = "请帮我检查当前项目能不能打包，重点回答："
        prompts = [prefix + detail for detail in (
            "当前是否具备打包条件？", "要打包到 Mac，目标和编辑器当前实际目标是否一致？",
            "本次可以打进包的已启用场景有几个？", "要能打包，哪些阻断规则需要先处理？",
            "哪些规则是警告或不适用项，对本次能否打包有什么影响？")]
        with self.agent["ledger"](self.agent["project_folder"](self.root)) as db:
            scoped = prompts[2] + "目标 Android。只做一次只读构建前检查，不修复、不打包、不切平台。"
            for prompt in prompts + [
                    "只检查 iOS 构建条件,重点回答:哪些错误会阻断构建？先不要打包。",
                    prompts[1].replace("Mac", "Android").replace("？", "?"),
                    prompts[3].replace("，", "？", 1), scoped,
                    scoped + "按项目技能执行。只读取错误摘要。"]:
                with self.subTest(prompt=prompt):
                    hints = set()
                    self.assertEqual(([skill], []), self.agent["expected_routes"](
                        prompt, self.root, db, suggestions=hints))
                    self.assertEqual({skill}, hints)
            for prompt in ["先别" + prompts[0], "翻译" + prompts[1], "如果" + prompts[3],
                           "帮我打包，重点回答：哪些规则是警告？", prefix, prefix + "今天吃什么？",
                           prefix + "哪些错误不用检查？", prefix + "是否需要取消检查？",
                           prefix + "场景有几个并直接构建", prefix + "哪个关卡的目标需要调整？",
                           prefix + "哪些规则是警告，顺便切换到 Android？",
                           prefix + "别检查目标", prefix + "切到 Mac 并打包"]:
                with self.subTest(prompt=prompt):
                    self.assertNotIn(skill, self.agent["expected_routes"](prompt, self.root, db)[0])
            tasks, writes = self.agent["expected_routes"](prompts[1] + "另给我一份测试计划。", self.root, db)
            self.assertIn(skill, tasks)
            self.assertIn(self.QA, tasks)
            self.assertEqual([], writes)
            self.assertIn(self.QA, self.agent["expected_routes"](scoped + "测试计划怎么写？", self.root, db)[0])
            export = self.agent["expected_routes"]("执行导表", self.root, db)[1]
            self.assertTrue(export)
            self.assertEqual(export, self.agent["expected_routes"](scoped + "执行导表", self.root, db)[1])
        self.assertIn("只读结果与缺失项", self.hint(prompts[1]))
        settings = self.root / "ProjectSettings/Nova"
        settings.mkdir()
        policy = settings / "Collaboration.json"
        state = self.managed / "nova-skills.lock.json"
        original = json.loads(state.read_bytes())
        for mode, ids in (("selected", [skill]), ("selected", ["nova-project-router"]), ("off", [skill])):
            policy.write_text(json.dumps({
                "schemaVersion": 1, "profile": "custom", "enabledModules": [], "disabledModules": [],
                "projection": {"mode": mode, "newModules": "disabled", "respectManualDeletion": True},
                "frameworkSkills": ids}), encoding="utf-8")
            state.write_text(json.dumps(dict(original, schemaVersion=2, revision=1,
                selectionHash=hashlib.sha256(policy.read_bytes()).hexdigest(), studioDigest=None, studioVersion=None,
                managed={key: original["managed"][key] for key in ids if mode != "off"})), encoding="utf-8")
            self.assertEqual("只读结果与缺失项" in self.hint(prompts[3]), mode == "selected" and skill in ids)

    def test_selected_prompt_requests_current_check_even_without_a_turn_or_after_exit(self):
        """失去选择文件也不能假定用户已回到默认模式。提示只导航，不自行重扫或恢复技能。"""
        settings = self.root / "ProjectSettings/Nova"
        settings.mkdir()
        choice = settings / "Collaboration.json"
        state = self.managed / "nova-skills.lock.json"
        previous = json.loads(state.read_bytes())
        qa = "nova-project-game-qa-testing"
        self.assertNotIn("skillDiscovery", self.hint("算个合计"))
        for mode in ("selected", "off", "lost"):
            if mode == "lost":
                choice.unlink()
            else:
                choice.write_text(json.dumps({
                    "schemaVersion": 1, "profile": "custom", "enabledModules": ["nova.studio.qa"],
                    "disabledModules": [], "frameworkSkills": [],
                    "projection": {"mode": mode, "newModules": "disabled", "respectManualDeletion": True}}))
                state.write_text(json.dumps(dict(previous, schemaVersion=2, revision=2,
                    selectionHash=hashlib.sha256(choice.read_bytes()).hexdigest(), studioDigest="0" * 64,
                    studioVersion="0.0.0-preview.2", managed={qa: previous["managed"][qa]} if mode == "selected" else {})))
            for prompt, identified in (("$" + qa, True), ("帮我制定测试计划", False)):
                hint = self.hint(prompt, identified)
                self.assertEqual(hint.count("--task-start"), 1)
                self.assertIn("skillDiscovery.enabled", hint)
                self.assertIn("重读对应 SKILL.md", hint)
                self.assertIn("个人停用", hint)
                self.assertIn("工程根和任务目录", hint)
                self.assertNotIn("find-studio.py", hint)
                self.assertNotIn(qa, hint)

    def test_hook_version_uses_local_package_uri_in_every_event(self):
        """Windows 盘符、编码路径和相对路径均应与本轮实际包一致，不能把网络位置拼成本地目录。"""
        framework = self.agent["FRAMEWORK"]
        package = self.root / "框架 副本"
        package.mkdir()
        version = "0.7.900048"
        (package / "package.json").write_text(json.dumps({"name": framework, "version": version}), encoding="utf-8")
        specs = [package.as_uri(), "file:../框架%20副本"]
        manifest = self.root / "Packages/manifest.json"
        with self.agent["ledger"](self.agent["project_folder"](self.root)) as db:
            for spec in specs:
                manifest.write_text(json.dumps({"dependencies": {framework: spec}}), encoding="utf-8")
                self.assertEqual((version, package), self.agent["resolved_framework"](self.root, db))
                self.assertEqual(version, self.agent["observed_framework"](self.root, db))
        for event, body in self.scripts.items():
            with self.subTest(event=event):
                mod = {"__name__": "local_hook_probe", "__file__": str(self.root / "probe.py")}
                exec(compile(body, event, "exec"), mod)
                for spec in specs:
                    self.assertEqual((version, package), mod["local_framework"](self.root, {framework: spec}, {}))
                    self.assertEqual((version, package), mod["local_framework"](self.root, {}, {framework: {"version": spec}}))
                self.assertIsNone(mod["local_package_path"](manifest.parent, "file://server/share"))
                self.assertEqual((None, None), mod["local_framework"](self.root, {framework: "file:%00"}, {}))

    def test_selection_filters_engineering_and_pipify_recommendations_in_same_session(self):
        """使用独立提交钩子复核工程入口与日常批次。停用、删入口和旧会话均不能越过选择。"""
        settings = self.root / "ProjectSettings/Nova"
        settings.mkdir()
        (settings / "Globals.json").write_text(json.dumps({
            "pipifySettingsGuid": "a" * 32, "configMasterGuid": "b" * 32}), encoding="utf-8")
        policy = settings / "Collaboration.json"
        state = self.managed / "nova-skills.lock.json"
        before = json.loads(state.read_bytes())
        pipeline = "nova-project-configure-pipeline"
        router = "nova-project-router"
        ui = "nova-project-ui-create-view"

        def select(ids, mode="selected"):
            """模拟 Editor 写入后的选择及登记，仅用于独立提示脚本的可见性判断。"""
            policy.write_text(json.dumps({
                "schemaVersion": 1, "profile": "custom", "enabledModules": [], "disabledModules": [],
                "projection": {"mode": mode, "newModules": "disabled", "respectManualDeletion": True},
                "frameworkSkills": ids}), encoding="utf-8")
            doc = dict(before, schemaVersion=2, selectionHash=hashlib.sha256(policy.read_bytes()).hexdigest(),
                       studioDigest="0" * 64, studioVersion="0.0.0-preview.2", revision=1,
                       managed={sid: before["managed"][sid] for sid in ids if mode != "off"})
            state.write_text(json.dumps(doc), encoding="utf-8")

        select([router])
        hint = self.hint("$" + router)
        self.assertLess(hint.index("skillDiscovery.enabled"), hint.index(router))
        lock = json.loads(state.read_bytes())
        lock.update(studioVersion=None, studioDigest=None)
        state.write_text(json.dumps(lock), encoding="utf-8")
        self.assertIn(router, self.hint("$" + router))
        for changes in ({"studioDigest": "a" * 64}, {"studioVersion": "0.0.0-preview.2"},
                        {"revision": True}, {"unexpected": 1}, {"studioSourceHash": "c" * 64}):
            state.write_text(json.dumps(dict(lock, **changes)), encoding="utf-8")
            self.assertNotIn(router, self.hint("$" + router, False))
        select([router])
        self.assertNotIn(ui, self.hint("$" + ui))
        self.assertNotIn(ui, self.hint("新建一个登录界面"))
        self.assertNotIn("nova-project-check-readiness", self.hint("哪些包依赖 GameLogin？"))
        self.assertNotIn("excel-all", self.hint("全量导表"))
        select([pipeline, ui])
        self.assertIn("excel-all", self.hint("全量导表"))
        self.assertIn(ui, self.hint("新建一个登录界面"))
        self.assertNotIn(router, self.hint("$" + router, False))
        with patch.object(sys, "path", [str(self.agents / "Tools"), *sys.path]):
            import nova_capabilities as cap
        with patch.object(cap.nova_api_index, "open_index") as index:
            index.return_value.get_function.return_value = None
            self.assertEqual(cap.describe(self.root, None, "pipeline.run.daily")["task"]["skill"], pipeline)
            self.assertNotIn("task", cap.describe(self.root, None, "project.build.preflight"))
            self.assertEqual(cap.inventory(self.root, None, "tasks", None, "project.build.preflight", 20, 0)["items"], [])
            visible = cap.inventory(self.root, None, "tasks", None, None, 500, 0)
            self.assertEqual({row["skill"] for row in visible["items"]}, {pipeline, ui})
            specialty = cap.describe(self.root, None, "package.kit.network.gamesave")["feature"]
            self.assertEqual([], specialty["skills"])
            self.assertEqual([], specialty["taskRefs"])
            self.assertNotIn("adapters", specialty)
            self.assertEqual("disk-only", specialty["packages"][0]["evidence"])
            page = cap.inventory(self.root, None, "features", "package.kit.network.gamesave", None, 20, 0)
            self.assertEqual([], page["items"][0]["skills"])
        (self.skills / pipeline / "SKILL.md").unlink()
        self.assertNotIn("excel-all", self.hint("全量导表"))
        with patch.object(cap.nova_api_index, "open_index"):
            self.assertNotIn("task", cap.describe(self.root, None, "pipeline.run.daily"))
        self.assertIn(ui, self.hint("$" + ui))
        policy.write_bytes(policy.read_bytes() + b"\n")
        self.assertNotIn(ui, self.hint("$" + ui))
        select([ui], "off")
        self.assertNotIn(ui, self.hint("$" + ui))
        policy.unlink()
        self.assertNotIn(ui, self.hint("$" + ui))

    def test_explicit_policy_disables_legacy_suggestions_even_before_migration(self):
        """完整旧副本仍在时，已选职责也不可回退到 Framework 旧正文。"""
        choice = self.root / "ProjectSettings/Nova/Collaboration.json"
        choice.parent.mkdir()
        for content in ('{"projection":{"mode":"off"}}', '{"projection":{"mode":"selected"}}', '{'):
            choice.write_text(content, encoding="utf-8")
            self.assertNotIn("qa-plan", self.hint("帮我准备一份测试计划"))
            self.assertNotIn(self.QA, self.hint("$" + self.QA))
            result = self.lookup("qa-plan", "--kind", "workflows", "--local-only", "--select", "--with-skill")
            self.assertEqual((result.returncode, result.stdout), (2, ""))
        self.assertTrue((self.skills / self.QA / "SKILL.md").is_file())

    def test_removed_entry_cannot_be_suggested_or_read_from_an_old_command(self):
        """相同轮次删除入口后，显式点名、自然语言、无编号提示及旧选用命令均重新判断。"""
        prompt = "帮我准备一份测试计划"
        selection = ("qa-plan", "--kind", "workflows", "--local-only", "--select", "--with-skill")
        self.assertIn("qa-plan", self.hint(prompt))
        self.assertIn("本次选用", self.lookup(*selection).stdout)
        shutil.move(self.skills / self.QA, self.root / "saved")
        for text, identified in [(prompt, True), ("$" + self.QA, True), (prompt, False)]:
            with self.subTest(text=text, identified=identified):
                context = self.hint(text, identified)
                for term in ("qa-plan", self.QA, "--select", "--menu"):
                    self.assertNotIn(term, context)
        for args in (selection, ("qa-plan", "--kind", "workflows"), ("qa-plan", "--kind", "workflows", "--select"),
                     ("--menu", "qa-testing"), ("--menu", "qa-testing", "onboarding-handoff", "--with-basics")):
            with self.subTest(arguments=args):
                result = self.lookup(*args)
                self.assertEqual((result.returncode, result.stdout), (2, ""))
        menu = self.lookup("--menu", "--with-basics")
        self.assertEqual(menu.returncode, 0, menu.stderr)
        self.assertIn(self.HANDOFF, menu.stdout)
        self.assertNotIn("qa-plan", menu.stdout)
        self.assertNotIn(self.QA, menu.stdout)
        self.assertIn("qa-plan", run_lookup(LOOKUP, "--menu", cwd=self.base).stdout)
        shutil.move(self.root / "saved", self.skills / self.QA)
        self.assertIn("本次选用", self.lookup(*selection).stdout)

    def test_unregistered_staging_stops_legacy_handbook_and_prompt(self):
        """无日志的暂存也应阻止旧会话、包内速查和推荐继续使用全量入口。"""
        staging = self.managed / ".nova-skills-staging"
        staging.mkdir()
        self.assertFalse(self.agent["studio_project_entries"](self.root, self.agents.parent))
        with self.assertRaisesRegex(self.sync["NovaSkillsError"], "同步未完成"):
            self.sync["verified_studio_entries"](self.root, self.agents)
        result = self.lookup("qa-plan", "--kind", "workflows", "--select", "--local-only")
        self.assertEqual((result.returncode, result.stdout), (2, ""))
        self.assertTrue(staging.is_dir())

    def test_edited_unowned_or_interrupted_entries_are_not_routes(self):
        """检查锁损坏、目录冲突、手册漂移和中断期间两侧的拒绝结果。"""
        lock = self.managed / "nova-skills.lock.json"
        state = json.loads(lock.read_bytes())
        unowned = json.loads(lock.read_bytes())
        del unowned["managed"][self.QA]
        entry = self.skills / self.QA / "SKILL.md"
        manual = self.skills / self.MANUAL / "SKILL.md"
        for path, edit in [(entry, b"custom"), (manual, b"modified"), (lock, b"{"),
                           (lock, json.dumps(unowned).encode()), (lock, None),
                           (lock, json.dumps(dict(state, schemaVersion=2)).encode()),
                           (lock, json.dumps(dict(state, packageVersion="0.0.0")).encode()),
                           (lock, json.dumps(dict(state, unexpected=True)).encode()),
                           (lock, json.dumps(dict(state, catalogHash="0"*64)).encode()),
                           (self.managed / "nova-skills.transaction.json", b"{}")]:
            with self.subTest(file=path.name, action="missing" if edit is None else "changed"):
                original = path.read_bytes() if path.exists() else None
                if edit is None:
                    path.unlink()
                else:
                    path.write_bytes(edit)
                try:
                    methods = []
                    routes, targets = self.agent["expected_routes"]("$" + self.QA, self.root, None, methods=methods)
                    self.assertEqual((routes, targets, methods), ([], [], []))
                    result = self.lookup("qa-plan", "--kind", "workflows", "--select", "--local-only")
                    self.assertEqual((result.returncode, result.stdout), (2, ""))
                    self.assertEqual(path.read_bytes() if path.exists() else None, edit)
                finally:
                    if original is None:
                        path.unlink()
                    else:
                        path.write_bytes(original)

    def test_incomplete_project_or_redirected_entry_cannot_fall_back_to_standalone(self):
        """损坏的工程标记、目录链接、跨工程旧命令不能退回离线全量。"""
        redirected = self.skills / self.QA
        saved = self.root / "saved"
        redirected.rename(saved)
        try:
            redirected.symlink_to(saved, target_is_directory=True)
        except OSError as exc:
            self.skipTest(f"当前系统不允许测试目录链接 {exc.errno}")
        self.assertNotIn("qa-plan", self.hint("$" + self.QA))
        self.assertEqual(self.lookup("qa-plan", "--kind", "workflows").returncode, 2)
        other = self.base / ".agents/skills" / self.MANUAL / "scripts/find-studio.py"
        self.assertEqual(run_lookup(other, "--menu", cwd=self.root).returncode, 2)
        (self.root / "ProjectSettings/ProjectVersion.txt").unlink()
        self.assertEqual(self.lookup("qa-plan", "--kind", "workflows").returncode, 2)
        self.assertEqual(run_lookup(self.skills / self.MANUAL / "scripts/find-studio.py",
                                    "--menu", cwd=self.root).returncode, 2)

    def test_empty_set_does_not_reopen_menu_or_hide_engineering_requests(self):
        """制作入口全部缺失时，不影响独立工程请求或暴露候选的后备菜单。"""
        for skill in self.skills.glob("nova-project-game-*"):
            shutil.rmtree(skill)
        self.assertNotIn("--menu", self.hint("继续完善玩法设计"))
        self.assertIn("nova-project-export-tables", self.hint("帮我导表"))
        for args in (("--menu",), ("--menu", "--with-basics"), ("--sources",), ("qa-plan",)):
            result = self.lookup(*args)
            self.assertEqual((result.returncode, result.stdout), (2, ""))

    def test_partial_set_applies_to_sources_and_review_menu(self):
        """包由两个工程共用时，菜单子进程必须以发起检查的工程为准。"""
        with patch.object(sys, "path", [str(self.agents / "Tools"), *sys.path]):
            import nova_hook_review as review
        source = ".claude/skills/qa-plan/SKILL.md"
        self.assertEqual(self.lookup("--source", source).returncode, 0)
        shutil.rmtree(self.skills / self.QA)
        blocked = self.lookup("--source", source)
        self.assertEqual((blocked.returncode, blocked.stdout), (2, ""))
        self.assertNotIn(source, self.lookup("--sources", "qa-plan").stdout)
        self.assertIn("sprint-plan", self.lookup("--sources", "sprint-plan").stdout)
        self.assertIsNone(review.task_menu(self.root, ["qa-testing"]))
        self.assertIn("qa-plan", review.task_menu(self.base, ["qa-testing"]))
        menu = review.task_menu(self.root, [])
        self.assertNotIn("qa-plan", menu)
        self.assertIn(self.HANDOFF, menu)

    def test_navigation_checks_current_tasks_including_direct_lookup_and_paging(self):
        """仅替换与任务筛选无关的 C# 函数索引，保留真实任务目录、匹配和说明入口。"""
        with patch.object(sys, "path", [str(self.agents / "Tools"), *sys.path]):
            import nova_capabilities as cap
        key = "studio.game.qa-testing"

        def navigation(query):
            report = cap.inventory(self.root, None, "tasks", None, query, 500, 0)
            return {row["skill"]: row for row in report["items"]}

        with patch.object(cap.nova_api_index, "open_index") as index:
            index.return_value.get_function.return_value = None
            self.assertIn("qa-plan", navigation("qa-plan")[self.QA]["workflowCandidates"])
            self.assertEqual(cap.describe(self.root, None, key)["task"]["skill"], self.QA)
            shutil.rmtree(self.skills / self.QA)
            for query in (key, "qa-plan", "帮我准备一份测试计划", None):
                with self.subTest(query=query):
                    self.assertNotIn(self.QA, list(navigation(query)))
            self.assertIn(self.HANDOFF, navigation(None))
            detail = cap.describe(self.root, None, key)
            self.assertEqual(detail["status"], "blocked")
            self.assertNotIn("task", detail)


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
        tool = LOOKUP.parents[3] / "Tools/nova_skills.py"
        shutil.copyfile(tool, source.parent / "Tools/nova_skills.py")
        sync = runpy.run_path(str(tool))
        digest = sync["_tree_hash"]
        shutil.copytree(LOOKUP.parents[3] / "Skills" / entry, source / entry)
        catalog = source.parent / "catalog.json"
        catalog.write_text(json.dumps({"package": self.agent.FRAMEWORK, "schemaVersion": 1,
                                       "capabilityGroups": {"game-studios": [entry]},
                                       "skills": [{"id": s, "path": "Skills/" + s} for s in [manual, entry]]}))
        lock = {"schemaVersion": 1, "catalogHash": hashlib.sha256(catalog.read_bytes()).hexdigest(),
                "package": self.agent.FRAMEWORK, "packageVersion": self.version, "managed": {}}
        docs = source.parents[1] / "Docs"
        docs.mkdir()
        (docs / "START_HERE.md").write_text("# 共同入口\n")
        for name in (manual, entry):
            # 保留真实工作流和意图表，给最小独立包中的 Markdown 使用确实存在的文档目标。
            for document in (source / name).rglob("*.md"):
                if document.name == "studio-workflows.md":
                    text = re.sub(r"\]\(\.\./[^)]+\)", "](../../../../Docs/START_HERE.md)",
                                  document.read_text(encoding="utf-8"))
                    document.write_text(text, encoding="utf-8")
                else:
                    document.write_text(f"---\nname: {name}\n---\n[入口](../../../Docs/START_HERE.md)\n"
                                        if document.name == "SKILL.md" else "# 测试参考\n")
            shutil.copytree(source / name, target / name)
            for document in (source / name).rglob("*.md"):
                page = target / name / document.relative_to(source / name)
                page.write_bytes(sync["_project_markdown"](document.read_bytes(), document, page, source.parent))
            lock["managed"][name] = {"sourceHash": digest(source / name), "targetHash": digest(target / name)}
        lookup = target / manual / "scripts/find-studio.py"
        args = ["prototype", "--kind", "workflows", "--with-skill", "--select", "--turn", self.turn]
        cmd = shlex.join(["python3", "-B", str(lookup.relative_to(self.root)), *args])
        missing = run_lookup(lookup, *args, cwd=self.root)
        self.assertEqual((missing.returncode, missing.stdout), (2, ""))
        state = self.root / ".agents/nova-skills.lock.json"
        state.write_text(json.dumps(lock))
        # 模拟手册查阅成功但观测账本忙，交由 PostToolUse 补记真实回显。
        with self.agent.ledger(self.folder) as db:
            db.execute("BEGIN IMMEDIATE")
            result = run_lookup(lookup, *args, cwd=self.root)
            db.rollback()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.rows(), [])
        state.unlink()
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
