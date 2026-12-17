"""在独立的回环服务上验证准备记录、同轮编译问题及旧库重开。"""

from copy import deepcopy
import json
import time
import unittest
from unittest.mock import patch
from uuid import uuid4

from database import Database
import test_nova_issues as fixtures


class OperationBatchHTTP(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.IssuesTest.setUpClass()

    def setUp(self):
        self.app = fixtures.IssuesTest()
        self.addCleanup(self.app.doCleanups)
        self.app.setUp()
        self.project = "auto-" + uuid4().hex
        self.headers = {"X-Nova-Project": self.project, "Authorization": "Bearer " + "a" * 64}
        self.ws, self.round = uuid4().hex, uuid4().hex
        self.at = int(time.time()) - 60

    def post(self, *, headers=None, **fields):
        return self.app.http("/api/v1/auto-reports", dict(name="准备与编译", **fields), headers or self.headers)[:2]

    def rows(self, sql):
        with self.app.database.connect() as db:
            return list(map(tuple, db.execute(sql)))

    def event(self, kind, **data):
        return dict(version=1, workspace=self.ws, id=uuid4().hex, observed_at=self.at, kind=kind,
                    data=dict(framework="0.7.32", **data))

    def preparation(self, stage="config-load", **fields):
        return self.event("implementation", stage=stage, unity="6000.4.2f1", outcome="success", **fields)

    def compilation(self, count=2):
        """模拟同轮共有首错和锁文件，各自拥有不同程序集与问题位置。"""
        shared = ["callback", "Entry.cs(1,2): error CS0246: Type not found", False,
                  {"status": "captured", "packages": [{"name": "com.example.table", "source": "registry",
                                                       "version": "1.2.3"}]}]
        issues = []
        for i in range(count):
            assembly = f"Example.Editor{i}"
            shared.append(dict(status="captured", name=assembly, references=["Table.Editor"]))
            issue = self.event("issue", area="editor-compilation", source="editor", code=f"unity.CS0246.case{i}",
                               title="编译错误 CS0246", summary=f"Packages/com.example.table/Entry.cs({i + 1},2)",
                               expected="包代码可以编译。", actual="Unity 编译器报告 CS0246。",
                               evidence=[dict(source="unity.compiler", detail="包版本 1.2.3。"),
                                         dict(source="unity.compilation.round", detail=self.round),
                                         dict(source="unity.compiler.assembly", detail=assembly)],
                               compiler_context=dict(origin=0, error=1, error_truncated=2, error_redacted=2,
                                                     lock=3, assembly=4 + i))
            issues.append(issue)
        return {"operations": issues, "shared": shared}

    def test_preparation_rollup_table_receipt_and_single_retries(self):
        health = self.app.http("/health")[1]
        self.assertIs(health["operation_batch_v1"], True)
        self.assertIs(health["snapshot_activity_v1"], True)
        config, table = self.preparation(driver="editor"), self.preparation("table-ready")
        table["observed_at"] += 1
        self.assertEqual(self.post(report=config)[0], 201)
        batch = dict(operations=[config, table], shared=[])
        receipt = dict(accepted=True, ids=[config["id"], table["id"]], issue_ids=[None, None])
        self.assertEqual(self.post(**batch), (201, receipt))
        self.assertEqual(self.post(**batch), (200, receipt))
        self.assertEqual(self.post(report=table)[0], 200)
        self.assertEqual(self.rows("SELECT operation,reports,play_calls,last_used FROM usage_rollups"),
                         [("config-load", 1, 1, self.at)])
        self.assertEqual(self.rows("SELECT id,observed_at FROM reports"), [(table["id"], self.at + 1)])
        full = [self.preparation() for _ in range(20)]
        self.assertEqual(self.post(operations=full, shared=[])[0], 201)
        self.assertEqual(self.rows("SELECT SUM(play_calls) FROM usage_rollups"), [(21,)])

    def test_compiler_round_restores_distinct_assemblies_and_ordered_issue_receipts(self):
        batch = self.compilation(8)
        shared, events = batch["shared"], batch["operations"]
        status, receipt = self.post(**batch)
        self.assertEqual(status, 201)
        self.assertTrue(receipt["accepted"])
        self.assertEqual(receipt["ids"], [event["id"] for event in events])
        self.assertTrue(all(type(i) is int and i > 0 for i in receipt["issue_ids"]))
        self.assertEqual(len(set(receipt["issue_ids"])), 8)
        self.assertEqual(self.post(**batch), (200, receipt))
        stored = {r[0]: json.loads(r[1]) for r in self.rows("SELECT id,payload FROM reports")}
        for i, event in enumerate(events):
            full = deepcopy(event)
            context = full["data"]["compiler_context"]
            full["data"]["compiler_context"] = {k: shared[v] for k, v in context.items()}
            self.assertEqual(stored[event["id"]], full["data"])
            status, single = self.post(report=full)
            self.assertEqual((status, single["issue_id"]), (200, receipt["issue_ids"][i]))
        status, retry = self.post(operations=events[::-1], shared=shared)
        self.assertEqual((status, retry["issue_ids"]), (200, receipt["issue_ids"][::-1]))
        self.assertEqual(self.rows("SELECT COUNT(*) FROM reports"), [(8,)])

    def test_agent_shares_the_package_lock_without_losing_single_report_receipts(self):
        """使用随包发送端及真实 HTTP 入口，检查压缩大字段、逐条回执及补发去重。"""
        agent = fixtures.agent
        project = dict(id=self.project, name="同轮上报")
        batch = self.compilation(8)
        batch["shared"][3]["packages"] = [
            dict(name=f"com.example.table{i}", source="registry", version="1.2.3",
                 dependencies={f"com.example.depend{k}": "1.0.0" for k in range(20)}) for i in range(20)]
        issues = batch["operations"]
        for event in issues:
            fields = event["data"]["compiler_context"]
            event["data"]["compiler_context"] = {k: batch["shared"][v] for k, v in fields.items()}
        with patch.object(agent, "REPORT_SERVER", self.app.url), \
                patch.object(agent, "post_reports", wraps=agent.post_reports) as post:
            receipts, error = agent.deliver_operation_batch(project, "a" * 64, issues)
            self.assertFalse(error)
            self.assertEqual(post.call_count, 1)
            wire = post.call_args.args[-1]
            self.assertEqual(wire.count(b'"com.example.table0"'), 1)
            self.assertEqual([r["id"] for r in receipts], [e["id"] for e in issues])
            for receipt, event in zip(receipts, issues):
                status, single = self.post(report=event)
                self.assertEqual((status, single["issue_id"]), (200, receipt["issue_id"]))

    def test_authentication_reference_and_conflict_roll_back_entire_batch(self):
        self.app.database.issue_notifier = self.app.server.issue_notifier
        stale = self.preparation("table-ready", environment_snapshot_id=uuid4().hex)
        self.assertEqual(self.post(operations=[self.preparation(), stale], shared=[])[0], 412)
        for table in ("automatic_workspaces", "usage_rollups", "usage_rollup_receipts"):
            self.assertEqual(self.rows(f"SELECT COUNT(*) FROM {table}"), [(0,)])
        batch = self.compilation()
        self.assertEqual(self.post(**batch)[0], 201)
        bad_headers = self.headers | {"Authorization": "Bearer " + "b" * 64}
        self.assertEqual(self.post(headers=bad_headers, **batch)[0], 401)
        first, second = batch["operations"]
        first["id"] = uuid4().hex
        first["data"]["code"] = "unity.CS0246.another"
        second["data"]["summary"] = "同号不同内容"
        self.assertEqual(self.post(**batch)[0], 409)
        self.assertEqual(self.rows("SELECT COUNT(*) FROM issues"), [(2,)])
        self.assertEqual(self.rows("SELECT COUNT(*) FROM dawei_notifications"), [(2,)])
        self.assertEqual(self.rows("SELECT COUNT(*) FROM reports"), [(2,)])

    def test_reject_mixed_operation_types_invalid_indexes_or_unrelated_context(self):
        config = self.preparation()
        batch = self.compilation()
        invalid = [dict(operations=[config]), dict(operations=[config], shared=[1]),
                   dict(batch, report=config), dict(batch, reports=[config]), self.compilation(1), self.compilation(9)]
        for group in ([], [self.preparation() for _ in range(21)], [config, config],
                      [config, dict(self.preparation(), workspace=uuid4().hex)], [None], [dict(config, version=2)],
                      [self.preparation("config-export")], [dict(config, data=dict(config["data"], outcome="failed"))],
                      [config, batch["operations"][0]]):
            invalid.append(dict(operations=group, shared=[]))
        for index in (-1, 6, True, 1.0, "1", None, []):
            bad = deepcopy(batch)
            bad["operations"][1]["data"]["compiler_context"]["error"] = index
            invalid.append(bad)
        for change in ({"detail": uuid4().hex}, {"source": "unity.compilation.callback"}, {"detail": "invalid"}):
            bad = deepcopy(batch)
            bad["operations"][1]["data"]["evidence"][1].update(change)
            invalid.append(bad)
        bad = deepcopy(batch)
        bad["shared"].append("未引用")
        invalid.append(bad)
        for index, value in ((0, "editor-log"), (1, "/private/tmp/foreign.cs"), (1, "A" * 4097),
                             (4, dict(status="captured", references=["../foreign.dll"]))):
            bad = deepcopy(batch)
            bad["shared"][index] = value
            invalid.append(bad)
        # 单次传输虽未达到请求体上限，但每个展开后的现场超过独立编译问题的限制。
        bad = self.compilation(8)
        package = bad["shared"][3]["packages"][0]
        package["dependencies"] = {"com.example." + "a" * 72 + str(i): "1.0.0" for i in range(30)}
        bad["shared"][3]["packages"] = [package] * 24
        invalid.append(bad)
        for i, data in enumerate(invalid):
            with self.subTest(case=i):
                self.assertEqual(self.post(**data)[0], 400)
        self.assertEqual(self.rows("SELECT COUNT(*) FROM automatic_workspaces"), [(0,)])

    def test_reopen_without_activity_tables_and_delete_referenced_report(self):
        """兼容已完成迁移及仍需迁移的库，删除源记录时同步失效。"""
        snapshot = self.event("snapshot", unity="6000.4.2f1", packages=[], tools={}, coverage={}, schema=2)
        self.assertEqual(self.post(report=snapshot)[0], 201)
        db = self.app.database
        for version in (19, 20):
            with db.connect() as c:
                c.execute("DROP TABLE snapshot_activity")
                c.execute("DROP TABLE mcp_keepalive")
                c.execute(f"PRAGMA user_version={version}")
            db = Database(db.path)
            with db.connect() as c:
                source = (self.project, self.ws, snapshot["id"], self.at)
                c.execute("INSERT INTO snapshot_activity VALUES (?,?,?,?,?)", (*source, "{}"))
                c.execute("INSERT INTO mcp_keepalive VALUES (?,?,?,?)", source)
                self.assertEqual(c.execute("PRAGMA foreign_key_check").fetchall(), [])
        with db.connect() as c:
            c.execute("DELETE FROM reports WHERE id=?", (snapshot["id"],))
            for name in ("snapshot_activity", "mcp_keepalive"):
                self.assertEqual(c.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0], 0)
