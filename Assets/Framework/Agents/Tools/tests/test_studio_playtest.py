"""用临时文件从命令行核对试玩交接记录的三类结果。"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


CHECKER = Path(__file__).resolve().parents[2] / "Skills/nova-project-development/scripts/check-playtest.py"


class PlaytestHandoffTests(unittest.TestCase):
    """通过公开命令验证试玩交接记录的退出码和接手人可见结果。"""

    def setUp(self):
        """建立带独立试玩笔记的同版交接夹，每个测试独立。"""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.record = self.directory / "handoff.json"
        (self.directory / "observation.txt").write_text("匿名原始观察样例\n", encoding="utf-8")
        self.row = {
            "criterion": "玩家能自行重试关卡",
            "kind": "independent-play",
            "participant": "P1",
            "tester": "independent",
            "unaided": True,
            "build": "a42",
            "result": "met",
            "observation": "P1 未求助，从结算页重新开局",
            "evidence": "observation.txt",
        }

    def run_record(self, checks, build="a42"):
        """经公开入口和独立进程核对退出码，运行后不留下 Python 缓存。"""
        self.record.write_text(json.dumps({"build": "a42", "checks": checks}), encoding="utf-8")
        return subprocess.run(
            [sys.executable, "-B", str(CHECKER), str(self.record), "--build", build],
            cwd=self.directory,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_independent_player_and_runtime_observations(self):
        """已运行且有同版外部文件的两种观察都能提交复核。"""
        runtime = {
            "criterion": "奖励只发一次",
            "kind": "runtime",
            "result": "met",
            "build": "a42",
            "observation": "重进奖励数仍为一份",
            "evidence": "observation.txt",
        }
        for row in (self.row, runtime):
            with self.subTest(kind=row["kind"]):
                result = self.run_record([row])
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_pending_and_unsuccessful_playtest_remain_incomplete(self):
        """没有试玩与有人试玩却没独立完成，都不得作为通过信号。"""
        pending = {
            "criterion": "能自行重试关卡",
            "kind": "independent-play",
            "result": "pending",
            "reason": "尚未约到试玩家",
        }
        for row in (pending, dict(self.row, unaided=False, result="missed")):
            with self.subTest(outcome=row["result"]):
                result = self.run_record([row])
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn(row["result"], result.stdout)

    def test_unusable_evidence_or_mismatched_build(self):
        """拦截自审、提示后通过、跨构建、缺证据、缺原因以及自证文件。"""
        cases = (
            ({"participant": ""}, "a42"),
            ({"tester": "author"}, "a42"),
            ({"unaided": False}, "a42"),
            ({"evidence": "absent.txt"}, "a42"),
            ({"evidence": self.record.name}, "a42"),
            ({"build": "older"}, "a42"),
            ({}, "different"),
            ({"result": "pending"}, "a42"),
        )
        for change, build in cases:
            with self.subTest(change=change, build=build):
                result = self.run_record([dict(self.row, **change)], build)
                self.assertEqual(result.returncode, 2, result.stdout)
                self.assertIn("无效记录", result.stderr)

    def test_different_players_can_report_different_results_for_one_criterion(self):
        """同名条件的独立样本保留差异，先到或最后到的记录都不能覆盖另一条。"""
        missed = dict(self.row, participant="P2", observation="P2 未找到重试入口，请求提示", result="missed")
        result = self.run_record([missed, self.row])
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("记录已达 1，未达 1，待验 0", result.stdout)


if __name__ == "__main__":
    unittest.main()
