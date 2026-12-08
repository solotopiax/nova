"""从随包命令验证阶段验收的阻断项、缺证与长稳观察窗口。"""

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL = Path(__file__).resolve().parents[2] / "Skills/nova-project-development"
CHECKER = SKILL / "scripts/check-qa.py"


class StudioQaTests(unittest.TestCase):
    """在项目临时交接夹执行真实 CLI，检查 JSON 结论与退出码。"""

    def setUp(self):
        """每个用例使用独立的权威清单、结果目录和可核对附件。"""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.scope = self.root / "scope.json"
        self.results = self.root / "qa/results.json"
        self.results.parent.mkdir()
        self.evidence = self.results.with_name("run.log")
        self.evidence.write_text("测试夹具 rc-08，恢复语言后重开成功。\n", encoding="utf-8")
        self.requirement = {"id": "R1", "criterion": "恢复已选语言", "blocking": True}
        self.check = {
            "id": "R1", "build": "rc-08", "result": "met",
            "observation": "重开语言页后仍显示所选语言", "evidence": "run.log",
        }

    def write_record(self, requirements, checks):
        """分别生成需求范围与 QA 结果，测试可以省去其中任一文件。"""
        self.scope.write_text(json.dumps({"build": "rc-08", "requirements": requirements}), encoding="utf-8")
        self.results.write_text(json.dumps({"checks": checks}), encoding="utf-8")

    def invoke(self, status, code, build="rc-08"):
        """经独立进程取得项目或流水线真实可见的判定。"""
        result = subprocess.run(
            [sys.executable, "-B", str(CHECKER), str(self.scope), str(self.results), "--build", build],
            cwd=self.root, capture_output=True, text=True, check=False,
        )
        self.assertEqual(result.returncode, code, result.stderr + result.stdout)
        report = json.loads(result.stdout)
        self.assertEqual(report["status"], status, report)
        return report

    def test_documented_soak_failure_survives_missing_blocking_result(self):
        """执行文档里的两段 JSON，验证提前崩溃和未覆盖时长同时交付。"""
        manual = (SKILL / "references/studio-checks.md").read_text(encoding="utf-8")
        section = manual.split("## 需求验收与放行", 1)[1].split("\n## ", 1)[0]
        scope, results = re.findall(r"```json\n(.*?)\n```", section, re.DOTALL)[:2]
        self.scope.write_text(scope, encoding="utf-8")
        self.results.write_text(results, encoding="utf-8")
        self.results.with_name("soak.log").write_text("演练样例，15 分钟时已崩溃。", encoding="utf-8")
        report = self.invoke("failed", 1)
        by_id = {row["id"]: row for row in report["items"]}
        self.assertEqual(by_id["STAB-1"]["status"], "missed")
        self.assertEqual(by_id["STAB-1"]["uncoveredMinutes"], 105)
        self.assertEqual(by_id["SAVE-1"]["status"], "pending")
        self.assertFalse(by_id["HUD-1"]["blocking"])

    def test_current_build_and_advisory_result(self):
        """同版阻断项通过时保留建议失败和原版记录，重复运行不改交接材料。"""
        suggestion = {"id": "H2", "criterion": "比较选择音效", "blocking": False}
        checks = [
            self.check,
            dict(self.check, build="rc-07", result="missed", evidence="old.log"),
            dict(self.check, id="H2", result="missed", observation="选择音效过短"),
        ]
        self.write_record([self.requirement, suggestion], checks)
        before = {path: path.read_bytes() for path in self.root.rglob("*") if path.is_file()}
        first = self.invoke("ready", 0)
        self.assertEqual([row["status"] for row in first["items"]], ["met", "missed"])
        self.assertEqual(first, self.invoke("ready", 0))
        self.assertEqual(before, {path: path.read_bytes() for path in self.root.rglob("*") if path.is_file()})

    def test_empty_scope_missing_inputs_and_wrong_build_remain_unassessed(self):
        """零需求、缺文件、无当前版本或仅有建议时给出待评原因。"""
        self.write_record([], [])
        self.assertIn("0 条", self.invoke("not_assessed", 1)["reason"])
        self.scope.unlink()
        self.assertIn("缺验收清单", self.invoke("not_assessed", 1)["reason"])
        self.write_record([self.requirement], [dict(self.check, build="rc-07")])
        row = self.invoke("not_assessed", 1)["items"][0]
        self.assertEqual(row["otherBuilds"], ["rc-07"])
        self.results.unlink()
        report = self.invoke("not_assessed", 1)
        self.assertIn("缺 QA 结果", report["reason"])
        self.assertEqual(report["items"][0]["status"], "pending")
        self.write_record([self.requirement], [self.check])
        self.assertIn("指定构建", self.invoke("not_assessed", 1, build="rc-07")["reason"])
        self.write_record([dict(self.requirement, blocking=False)], [self.check])
        self.assertIn("只有建议项", self.invoke("not_assessed", 1)["reason"])

    def test_soak_threshold_and_unknown_duration(self):
        """短时通过和未知时长保留待验，已发生的失败和足时通过各自保留。"""
        requirement = dict(self.requirement, minMinutes=60)
        for observed, elapsed, status, code in (
            ("met", 59.5, "not_assessed", 1),
            ("met", 60, "ready", 0),
            ("met", None, "not_assessed", 1),
            ("missed", None, "failed", 1),
        ):
            with self.subTest(observed=observed, elapsed=elapsed):
                check = dict(self.check, result=observed)
                if elapsed is not None:
                    check["elapsedMinutes"] = elapsed
                self.write_record([requirement], [check])
                item = self.invoke(status, code)["items"][0]
                if elapsed is None:
                    self.assertIn("时长未知", item["reason"])
                else:
                    self.assertEqual(item["uncoveredMinutes"], 60 - elapsed)

    def test_missing_evidence_and_advisory_cannot_hide_a_blocking_failure(self):
        """保留故障、缺另一个附件以及尚未运行的建议项三条事实。"""
        waiting = dict(self.requirement, id="R2")
        suggestion = dict(self.requirement, id="H3", blocking=False)
        pending = {"id": "H3", "build": "rc-08", "result": "pending", "reason": "等待设备"}
        self.results.with_name("empty.log").touch()
        for evidence in ("missing.log", "empty.log"):
            with self.subTest(evidence=evidence):
                self.write_record(
                    [waiting, self.requirement, suggestion],
                    [dict(self.check, id="R2", evidence=evidence), dict(self.check, result="missed"), pending],
                )
                items = self.invoke("failed", 1)["items"]
                self.assertEqual([item["status"] for item in items], ["pending", "missed", "pending"])

    def test_soak_failure_duration_and_missing_evidence_are_reported_independently(self):
        """交接附件暂缺时保留同版失败及未覆盖窗口，短时无故障仍待验。"""
        requirement = dict(self.requirement, minMinutes=120)
        self.results.with_name("empty.log").touch()
        for evidence in (None, "", "empty.log", "missing.log"):
            for observed, incident, status in (("missed", "第 15 分钟崩溃", "failed"), ("met", "15 分钟内无故障", "not_assessed")):
                with self.subTest(evidence=evidence, observed=observed):
                    check = dict(self.check, result=observed, elapsedMinutes=15, observation=incident)
                    if evidence is None:
                        del check["evidence"]
                    else:
                        check["evidence"] = evidence
                    self.write_record([requirement], [check])
                    item = self.invoke(status, 1)["items"][0]
                    self.assertEqual(item["status"], "missed" if observed == "missed" else "pending")
                    self.assertFalse(item["evidenceAvailable"])
                    self.assertEqual(item["uncoveredMinutes"], 105)
                    self.assertIn("附件", item["reason"])
                    self.assertIn("未覆盖", item["reason"])

    def test_references_cannot_escape_or_prove_themselves(self):
        """拒绝目录外引用、记录自身以及指向记录或外部文件的别名。"""
        alias = self.results.with_name("results-alias.json")
        self.write_record([self.requirement], [self.check])
        os.link(self.scope, alias)
        invalid_paths = (
            "../scope.json", r"..\scope.json", r"logs\..\one.log", r"C:\qa\one.log",
            str(self.evidence.resolve()), self.results.name, alias.name,
        )
        for name in invalid_paths:
            with self.subTest(name=name):
                self.write_record([self.requirement], [dict(self.check, evidence=name)])
                self.invoke("invalid", 2)
        self.write_record(
            [self.requirement],
            [dict(self.check, result="pending", reason="等待复测", evidence=self.results.name)],
        )
        self.invoke("invalid", 2)
        nested = self.results.parent / "logs/on-device.log"
        nested.parent.mkdir()
        nested.write_text("演练用目标设备记录", encoding="utf-8")
        for name in ("logs/on-device.log", r"logs\on-device.log"):
            with self.subTest(name=name):
                self.write_record([self.requirement], [dict(self.check, evidence=name)])
                self.assertTrue(self.invoke("ready", 0)["items"][0]["evidenceAvailable"])
        link = self.results.with_name("outside.log")
        outside = self.root / "other.log"
        outside.write_text("不在交接目录内", encoding="utf-8")
        try:
            link.symlink_to(outside)
        except OSError:
            return
        self.write_record([self.requirement], [dict(self.check, evidence=link.name)])
        self.invoke("invalid", 2)

    def test_ambiguous_or_malformed_records_are_rejected(self):
        """同号重复、范围外记录、非布尔阻断标志及无效时长均不能放行。"""
        cases = (
            ([self.requirement, self.requirement], [self.check]),
            ([self.requirement], [self.check, dict(self.check, result="missed")]),
            ([self.requirement], [dict(self.check, id="unknown")]),
            ([dict(self.requirement, blocking="true")], [self.check]),
            ([dict(self.requirement, minMinutes=True)], [self.check]),
            ([dict(self.requirement, minMinutes=0)], [self.check]),
            ([dict(self.requirement, minMinutes=60)], [dict(self.check, elapsedMinutes=-1)]),
            ([dict(self.requirement, minMinutes=60)], [dict(self.check, elapsedMinutes=float("inf"))]),
        )
        for requirements, checks in cases:
            with self.subTest(requirements=requirements, checks=checks):
                self.write_record(requirements, checks)
                self.invoke("invalid", 2)
        self.results.write_text('{"checks":[],"checks":[]}', encoding="utf-8")
        self.assertIn("重复字段", self.invoke("invalid", 2)["reason"])

    def test_documented_delivery_requires_every_file_and_current_receipt(self):
        """演练两件交付，分别补实物、同版回报，再验证旧版记录无法代替。"""
        manual = (SKILL / "references/studio-checks.md").read_text(encoding="utf-8")
        section = manual.split("## 核对承诺交付的文件", 1)[1].split("\n## ", 1)[0]
        scope, results = [json.loads(part) for part in re.findall(r"```json\n(.*?)\n```", section, re.DOTALL)[:2]]
        requirement = scope["requirements"][0]
        check = results["checks"][0]
        map_file = self.results.parent / "level/map.png"
        map_file.parent.mkdir()
        map_file.write_bytes(b"route fixture")
        self.results.with_name("level-review.log").write_text("演练用导出观察", encoding="utf-8")
        balance = map_file.with_name("balance.csv")
        old = dict(check, build="rc-07", deliverables=requirement["deliverables"])
        self.write_record([requirement], [check, old])
        for content, expected in ((None, "missing"), (b"", "empty"), (b"hp,10\n", "unreported")):
            with self.subTest(expected=expected):
                if content is not None:
                    balance.write_bytes(content)
                rows = self.invoke("not_assessed", 1)["items"][0]["deliverables"]
                self.assertEqual([row["status"] for row in rows], ["verified", expected])
                self.assertFalse(rows[1]["reported"])
        self.write_record([requirement], [old])
        item = self.invoke("not_assessed", 1)["items"][0]
        self.assertEqual(item["otherBuilds"], ["rc-07"])
        self.assertTrue(all(row["status"] == "unreported" for row in item["deliverables"]))
        self.write_record([requirement], [dict(check, deliverables=requirement["deliverables"]), old])
        self.assertTrue(all(row["status"] == "verified" for row in self.invoke("ready", 0)["items"][0]["deliverables"]))
        balance.unlink()
        item = self.invoke("not_assessed", 1)["items"][0]["deliverables"][1]
        self.assertEqual(item, {"path": "level/balance.csv", "reported": True, "status": "missing"})

    def test_declared_or_reported_hash_binds_delivered_bytes(self):
        """签收时可从任一清单核对字节；两处均填写时分别核验。"""
        path = self.results.with_name("level.csv")
        content = b"hp,10\n"
        digest = hashlib.sha256(content).hexdigest()
        artifact = {"path": path.name}
        declared = dict(artifact, sha256=digest.upper())
        for promise, receipt in ((declared, artifact), (artifact, declared), (declared, declared)):
            with self.subTest(promise=promise, receipt=receipt):
                path.write_bytes(content)
                self.write_record([dict(self.requirement, deliverables=[promise])], [dict(self.check, deliverables=[receipt])])
                ok = self.invoke("ready", 0)["items"][0]["deliverables"][0]
                self.assertEqual(ok["actualSha256"], digest)
                path.write_bytes(b"hp,99\n")
                item = self.invoke("failed", 1)["items"][0]
                self.assertEqual(item["status"], "missed")
                self.assertEqual(item["deliverables"][0]["status"], "hash_mismatch")
        path.write_bytes(content)
        self.write_record(
            [dict(self.requirement, deliverables=[declared])],
            [dict(self.check, deliverables=[dict(artifact, sha256="0" * 64)])],
        )
        row = self.invoke("failed", 1)["items"][0]["deliverables"][0]
        self.assertEqual((row["expectedSha256"], row["reportedSha256"], row["actualSha256"]), (digest, "0" * 64, digest))

    def test_invalid_paths_duplicates_and_unpromised_files(self):
        """拒绝越界、清单自证、替换承诺、文件别名以及不合法的交付格式。"""
        artifact = {"path": "folder/map.png"}
        relative = self.results.parent / artifact["path"]
        relative.parent.mkdir()
        relative.write_bytes(b"fixture")
        self.write_record([self.requirement], [self.check])
        alias = self.results.parent / "alias.png"
        os.link(relative, alias)
        control_alias = self.results.parent / "scope-copy.json"
        os.link(self.scope, control_alias)
        cases = [
            ([artifact], [{"path": "other.png"}]), ([], [artifact]),
            ([artifact, {"path": r"folder\map.png"}], []),
            ([artifact], [artifact, artifact]), ([artifact, {"path": alias.name}], []),
            ([dict(artifact, sha256="short")], []), ([artifact], [dict(artifact, sha256=None)]),
            ([dict(artifact, sha265="f" * 64)], []), ([artifact], [dict(artifact, build="rc-07")]),
            (["map.png"], []), ([{"path": ""}], []), ([artifact], None),
        ]
        for name in ("../outside", r"..\outside", r"C:\temp\map.png", "/map.png", ".", "results.json", control_alias.name, "folder"):
            cases.append(([{"path": name}], []))
        outside = self.results.parent / "outside"
        try:
            outside.symlink_to(self.root, target_is_directory=True)
        except OSError:
            pass
        else:
            cases.append(([{"path": "outside/missing.png"}], []))
        for promises, receipts in cases:
            with self.subTest(promises=promises, receipts=receipts):
                self.write_record([dict(self.requirement, deliverables=promises)], [dict(self.check, deliverables=receipts)])
                self.invoke("invalid", 2)

    def test_artifacts_preserve_observed_failure_and_advisory_priority(self):
        """未交文件不能掩盖已观察到的失败，建议项缺件也保留在报告内。"""
        requirement = dict(self.requirement, deliverables=[{"path": "missing.txt"}])
        self.write_record([requirement], [dict(self.check, result="missed")])
        row = self.invoke("failed", 1)["items"][0]
        self.assertEqual((row["status"], row["deliverables"][0]["status"]), ("missed", "missing"))
        self.write_record(
            [self.requirement, dict(requirement, id="A", blocking=False)],
            [self.check, dict(self.check, id="A")],
        )
        rows = self.invoke("ready", 0)["items"]
        self.assertNotIn("deliverables", rows[0])
        self.assertEqual(rows[1]["status"], "pending")


if __name__ == "__main__":
    unittest.main()
