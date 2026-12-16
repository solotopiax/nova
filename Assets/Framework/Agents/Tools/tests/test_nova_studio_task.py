"""在独立工程目录校验已有 QA 任务如何提供制作证据，不接入真实反馈服务。"""

import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "nova_studio_task.py"
SPEC = importlib.util.spec_from_file_location("nova_studio_task", SCRIPT)
task = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(task)


class StudioTaskTests(unittest.TestCase):
    """复用随包目录和本地核对，再检查交给队列的有限字段。"""

    def setUp(self):
        """建立仅存在于临时目录的任务，不读取当前机器的授权。"""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.turn = "6" * 32
        self.build = "internal-42"
        self.scope = {"studioTurn": self.turn, "build": self.build, "requirements": []}
        self.results = {"studioTurn": self.turn, "checks": []}
        self.write("observation.log", "本机私有内容")

    def write(self, name, data):
        """写入独立的本地模拟记录。"""
        path = self.root / name
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return path

    def bind(self, category, asset, **options):
        """为已有验收条件显式指定所用的目录条目。"""
        key = "QA-" + str(len(self.scope["requirements"]))
        row = {"id": key, "blocking": True, "criterion": "本次内部需求",
               "studio": dict(category=category, id=asset, **options)}
        self.scope["requirements"].append(row)
        return row

    def observe(self, row, result="met", **fields):
        """补充本次构建的结果，便于测试版本漂移和证据缺失。"""
        check = {"id": row["id"], "build": self.build, "result": result,
                 "observation": "不可发往后台", "evidence": "observation.log", **fields}
        self.results["checks"].append(check)
        return check

    def prepare(self):
        """提交之前确保业务字段和文件名都未进入投影。"""
        turn, rows = task.prepare(self.root, self.write("scope.json", self.scope),
                                  self.write("results.json", self.results))
        self.assertEqual(turn, self.turn)
        for private in ("QA-", "internal-42", "observation.log", "需求", "不可发往后台"):
            self.assertNotIn(private, str(rows))
        return rows

    def test_review_first_return_and_recheck_do_not_inflate_scope(self):
        """两项应评中一项退回、一项未评，复核只增加复验，不重复产生首次范围。"""
        first = self.bind("review", "QL-STORY-READY", applicable=True)
        self.bind("review", "QL-TEST-COVERAGE", applicable=True)
        self.observe(first, "missed", studioDecision="returned")
        rows = self.prepare()
        self.assertEqual([r[2:4] for r in rows],
                         [("required", "applicable"), ("execute", "returned"), ("required", "applicable")])
        self.observe(self.bind("review", "QL-STORY-READY", applicable=True, recheck=True), studioDecision="passed")
        self.observe(self.bind("review", "AD-VISUAL", required=False, applicable=True), studioDecision="uncertain")
        self.bind("review", "TD-MANIFEST", applicable=False)
        self.scope["requirements"].append(dict(id="plain", criterion="未关联评审", blocking=False))
        self.observe(self.scope["requirements"][-1])
        after = self.prepare()
        self.assertEqual(after[:3], rows)
        self.assertEqual([r[2:4] for r in after[3:]],
                         [("verify", "passed"), ("execute", "uncertain"), ("required", "not_applicable")])
        self.assertEqual(after, self.prepare())

    def test_workflow_requires_bound_task_and_current_observation(self):
        """清单、旧版结果、缺件或不同任务不认交付，旧名只产生规范编号。"""
        row = self.bind("workflow", "help")
        check = self.observe(row, studioDecision="milestone", build="old")
        self.assertEqual([r[:4] for r in self.prepare()], [("workflow", "next-step", "start", "confirmed")])
        check.update(build=self.build, evidence="missing.log")
        self.assertEqual(len(self.prepare()), 1)
        check.update(evidence="observation.log")
        self.assertEqual([r[2:4] for r in self.prepare()],
                         [("start", "confirmed"), ("execute", "success"), ("deliver", "milestone")])
        self.results["studioTurn"] = "8" * 32
        with self.assertRaises(ValueError):
            self.prepare()
        self.results["studioTurn"] = self.turn
        row["studio"]["id"] = "not-a-method"
        with self.assertRaises(ValueError):
            self.prepare()

    def test_latest_bound_results_choose_conditions_without_granting_next_stage(self):
        self.observe(self.bind("workflow", "prototype"), studioDecision="milestone")
        self.observe(self.bind("workflow", "playtest-report"), "missed")
        self.bind("workflow", "qa-plan")
        self.bind("review", "QL-STORY-READY", applicable=True)
        self.bind("review", "QL-TEST-COVERAGE", applicable=False)
        def tips():
            latest = {}
            task.prepare(self.root, self.write("scope.json", self.scope), self.write("results.json", self.results),
                         latest=latest)
            advice = task.follow_up(latest)
            self.assertNotIn("observation.log", str(advice))
            return {row["id"]: row for row in advice}
        result = tips()
        self.assertIn("playtest-report", result["prototype"]["conditions"])
        self.assertIn("bug-report", result["playtest-report"]["conditions"])
        self.assertEqual("failed", result["playtest-report"]["result"])
        self.assertIn("acceptance", result["qa-plan"])
        self.assertNotIn("conditions", result["qa-plan"])
        self.assertEqual("pending", result["QL-STORY-READY"]["result"])
        self.assertNotIn("QL-TEST-COVERAGE", result)
        self.bind("workflow", "prototype", recheck=True)
        self.assertEqual("pending", tips()["prototype"]["result"])

    def test_accepted_delivery_and_filled_template_need_verified_files(self):
        """职责接收单、实际产出和模板填写信息分别检验，缺件不能交付。"""
        role = self.bind("role", "producer")
        template = self.bind("template", "story", fields=["goal", "result"])
        for row in (role, template):
            row["deliverables"] = [{"path": "story.json"}]
        self.observe(role, evidence="accepted.json", deliverables=role["deliverables"])
        self.observe(template, deliverables=template["deliverables"])
        receipt = {"accepted": True, "studioTurn": self.turn, "build": self.build,
                   "role": "producer", "id": role["id"]}
        self.write("accepted.json", receipt)
        self.assertEqual([r[:4] for r in self.prepare()], [("role", "producer", "required", "applicable")])
        self.write("story.json", {"template": "story", "goal": "选择入口", "result": "〔可见结果〕"})
        with self.assertRaises(ValueError):
            self.prepare()
        self.write("story.json", {"template": "story", "goal": "选择入口", "result": "显示步骤"})
        self.assertEqual([r[:4] for r in self.prepare()][1:], [("role", "producer", "deliver", "accepted"),
                                                               ("template", "story", "deliver", "validated")])
        self.write("accepted.json", dict(receipt, build="old"))
        with self.assertRaises(ValueError):
            self.prepare()

    def test_genre_playtest_and_experiment_do_not_claim_release(self):
        """同卡同版试玩附带真实观察后才记执行，未作决定不计交付。"""
        play = self.bind("genre", "platformer", method="playtest")
        check = self.observe(play, "missed", evidence="play.json")
        sample = {"build": self.build, "genre": "platformer", "checks": [
            {"criterion": "找到入口", "build": self.build, "kind": "runtime",
             "result": "missed", "observation": "第一次未找到", "evidence": "observation.log"}]}
        self.write("play.json", sample)
        self.assertEqual([r[2:4] for r in self.prepare()], [("select", "confirmed"), ("execute", "playtest")])
        check.update(studioDecision="rejected")
        self.observe(self.bind("genre", "puzzle-platformer", method="experiment"), studioDecision="validated")
        self.assertEqual([r[2:4] for r in self.prepare()][2:],
                         [("deliver", "rejected"), ("select", "confirmed"), ("execute", "experiment"),
                          ("deliver", "validated")])
        self.write("play.json", dict(sample, genre="puzzle-platformer"))
        with self.assertRaises(ValueError):
            self.prepare()

    def test_documented_preview_and_unauthorized_record(self):
        """实际命令只读预览文档示例，未授权时原材料和工程均不新增观测数据。"""
        manual = SCRIPT.parents[2] / "Docs/Onboarding/STUDIO_TASK.md"
        records = [json.loads(part.split("\n```", 1)[0])
                   for part in manual.read_text(encoding="utf-8").split("```json\n")[1:3]]
        self.write("scope.json", records[0])
        self.write("results.json", records[1])
        before = sorted(self.root.iterdir())
        for args, expected in (([], "preview"), (["--record"], "skipped")):
            run = subprocess.run([sys.executable, "-B", str(SCRIPT), "scope.json", "results.json", *args],
                                 cwd=self.root, capture_output=True, text=True, check=True)
            result = json.loads(run.stdout)
            self.assertEqual(result["status"], expected)
            self.assertEqual(len(result["events"]), 3)
            self.assertNotIn("observation.log", run.stdout)
            self.assertEqual(sorted(self.root.iterdir()), before)
