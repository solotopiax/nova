"""用真实钩子入口验证本机收尾、工作区隔离、再次选路及回复去重，不连接反馈服务。"""

import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
import uuid


script = Path(__file__).resolve().parents[1] / "nova_issues_agent.py"
spec = importlib.util.spec_from_file_location("pipify_hook", script)
agent = importlib.util.module_from_spec(spec)
spec.loader.exec_module(agent)


class DailyTests(unittest.TestCase):
    """按真实网关外层格式重放独立轮次，所有数据限制在临时消费项目。"""

    def setUp(self):
        """准备嵌入包、已绑定工作区与现有本机账本。"""
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.meta = self.root / "Packages" / agent.FRAMEWORK / "package.json"
        self.meta.parent.mkdir(parents=True)
        self.meta.write_text(json.dumps({"name": agent.FRAMEWORK, "version": "0.1.0"}))
        self.path = self.root / "ProjectSettings/Nova/Globals.json"
        self.path.parent.mkdir(parents=True)
        self.path.write_text(json.dumps({"pipifySettingsGuid": "a" * 32, "configMasterGuid": "b" * 32,
                                         "pipifySettingsPathHint": "Assets/Pipify.asset"}))
        self.folder = agent.project_folder(self.root)
        self.turn = "one"
        self.prompt("导出界面数据和音效代码")

    def emit(self, name, **values):
        """每次事件独立打开本机数据库，模拟不同钩子进程。"""
        event = dict(hook_event_name=name, turn_id=self.turn, session_id="client", cwd=str(self.root), **values)
        response = {}
        with agent.ledger(self.folder) as db:
            agent.handle_hook(self.root, db, event, response)
        return response

    def prompt(self, value, **extra):
        """返回交给当前会话的附加引导。"""
        return self.emit("UserPromptSubmit", prompt=value, **extra)["hookSpecificOutput"]["additionalContext"]

    def run_action(self, module, request, *, plan=None, verify="success", job="Succeeded",
                   reissue=False, wrong=False, nested=False, queued=False, change=None):
        """按同一操作编号送达计划、提交和核验，覆盖直连与 MCP 转发。"""
        token = "nova-action-operation-v1:" + uuid.uuid4().hex
        plan_id = uuid.uuid4().hex
        action = agent.DAILY_RUN if module == "batch" else "nova.project." + module + ".export"
        snapshot = dict(plan or request)
        if module == "batch":
            snapshot.setdefault("batchName", request.get("batchName"))
            executed = {"jobId": "same", "batch": snapshot}
            verified = dict(executed, state=job)
        else:
            artifact = {"path": "<project-root>/Output/never-copy.json", "kind": "file",
                        "sha256": "3" * 64, "fileCount": 1}
            if module == "ui":
                verified = [dict(path=artifact["path"], exists=True, sha256=artifact["sha256"]),
                            dict(path="<project-root>/old.bytes", exists=False, sha256=None)]
            elif module == "localization":
                verified = [artifact]
            else:
                verified = [{"artifact": artifact, "kind": request["scope"]}]
            executed = dict(snapshot)
            executed["artifacts" if module == "localization" else "outputs"] = verified
        for op, status, args, data in [
            ("plan", "ready", {"request": request}, snapshot),
            ("execute", "partial", {"plan_id": plan_id}, executed),
            ("verify", verify, {"receipt": "other" if wrong else token}, verified),
        ]:
            if not status:
                continue
            payload = {"data": data, "recovery_token": token, "plan_id": plan_id}
            if op == "verify":
                payload["evidence_kinds"] = ["static"] if module == "batch" else ["compile", "artifact"]
            if change:
                change(op, payload)
            reply = dict(status=status, action_id=action, operation=op, payload=payload)
            args.update(action_id=action, operation=op)
            tool = "mcp__unityMCP__nova_project_action"
            if queued and op in ("plan", "verify"):
                ident = uuid.uuid4().hex
                control = dict(action_id=action, operation=op, request_id=ident)
                envelope = dict(action_id=action, operation=op, status="queued", payload={"request_id": ident})
                self.emit("PostToolUse", tool_name=tool, tool_use_id=uuid.uuid4().hex,
                          tool_input={**args, **control, op + "_mode": "start"},
                          tool_response={"data": envelope, "success": True})
                args = {**control, op + "_mode": "status"}
                reply = dict(envelope, status="completed", payload={"request_id": ident, "response": {"data": reply}})
            if nested:
                tool = "mcp__unityMCP__execute_custom_tool"
                args = dict(tool_name="nova_project_action", parameters=args)
            event = dict(tool_name=tool, tool_use_id=uuid.uuid4().hex, tool_input=args,
                         tool_response={"data": reply, "success": True})
            self.emit("PostToolUse", **event)
            if reissue:
                self.emit("PostToolUse", **event)

    def test_close_reopen_and_reuse(self):
        """换种说法命中相同组合。调序和只要数据不能套用原组合，重复回执只计一次。"""
        self.run_action("ui", {"scope": "data"}, reissue=True)
        self.run_action("sound", {"scope": "code"}, nested=True)
        self.assertEqual([], agent.daily_catalog(self.root))
        self.emit("Stop")
        self.emit("Stop")
        rows = agent.daily_catalog(self.root)
        self.assertEqual([1, 1, 1], [row["count"] for row in rows])
        self.assertNotIn("never-copy", json.dumps(rows))
        self.turn = "two"
        name = "daily-288f2af1fc76547a93e19f6c"
        self.assertIn(name, self.prompt("帮我刷新UI数据和声音代码"))
        self.assertNotIn(name, self.prompt("导出声音代码和UI数据"))
        self.assertNotIn(name, self.prompt("导出声音数据和UI数据"))
        self.run_action("ui", {"scope": "data"})
        self.run_action("sound", {"scope": "code"})
        self.emit("Stop")
        self.assertEqual({2}, {row["count"] for row in agent.daily_catalog(self.root)})
        with agent.ledger(self.folder) as db:
            self.assertFalse(db.execute("SELECT * FROM pipify_turns").fetchall())
            self.assertFalse(any("daily-" in r[0] or "never-copy" in r[0] for r in db.execute("SELECT payload FROM outbox")))

    def test_safety_and_scope(self):
        """问答、只读、限定字段和扩大的目标都不借全量批次执行。"""
        for prompt in ("怎么导出所有表格", "不要导出全部表", "导出所有表格但不要UI", "举例：导出所有表格",
                       "我刚说的是‘全量导表’", "导出所有表格并上传", "导出 UI 表中某条", "导出全部表格？"):
            self.assertNotIn("日常批次命中", self.prompt(prompt), prompt)
        self.assertNotIn("日常批次命中", self.prompt("导出全部表格", permission_mode="plan"))
        self.assertEqual(("export.excel.all",), agent.daily_intent("全量导表"))
        self.assertIn('"batchName":"excel-all"', self.prompt("导出所有表格"))
        self.assertIn('"batchName":"config-excel-all"', self.prompt("把当前配置和全部 Excel 导出"))
        for module, scope in (("table", {"projectId": "only"}), ("sound", {"sourcePaths": ["one"]}),
                              ("ui", {"sourcePath": "one"}), ("network", {"targets": ["netcmd", "proto"]})):
            self.run_action(module, dict(scope="data", **scope))
        self.emit("Stop")
        self.assertFalse(agent.daily_catalog(self.root))

    def test_queued_scope_and_shared_suffix(self):
        """异步收件箱只恢复本次选区。共享数据后缀不扩大成全量，也不跨写入条件。"""
        self.run_action("ui", {"scope": "data"}, queued=True, reissue=True)
        self.run_action("sound", {"scope": "data"}, queued=True)
        self.emit("Stop")
        self.turn = "again"
        expected = ("export.ui.data", "export.sound.data")
        name = agent.daily_name(agent.daily_binding(self.root, "0.1.0"), expected)
        for phrase in ("刷新 UI 和声音数据", "麻烦帮我把界面、音效的数据导出一下", "导出UI数据和声音数据",
                       "导出 UI 表和声音表的数据", "导出 UI 表格、声音表数据", "刷新所有 UI 表和声音表的数据"):
            self.assertIn(name, self.prompt(phrase))
        for phrase in ("导出 UI 然后刷新声音数据", "导出 UI 和音效代码", "刷新 UI 和声音", "不要刷新UI和声音数据"):
            self.assertNotIn(name, self.prompt(phrase))
        self.run_action("table", {"scope": "data"}, queued=True, wrong=True)
        self.run_action("sound", {"scope": "all", "sourcePaths": ["one"]}, queued=True)
        self.emit("Stop")
        self.assertEqual(3, len(agent.daily_catalog(self.root)))

    def test_named_table_suffix_never_adds_a_second_scope_or_another_module(self):
        """共享后缀只修饰并列模块。保留逐项明确范围、顺序和单独请求。"""
        self.assertEqual(("export.ui.code", "export.sound.code"), agent.daily_intent("导出 UI 表及声音表的类型"))
        self.assertEqual(("export.ui.data", "export.sound.code"), agent.daily_intent("导出 UI 表数据和声音表代码"))
        self.assertEqual(("export.ui.data",), agent.daily_intent("只导出 UI 表的数据"))
        self.assertEqual((), agent.daily_intent("导出 UI 表和声音表的数据，但不包括音效"))
        self.run_action("ui", {"scope": "all"})
        self.run_action("sound", {"scope": "data"})
        self.emit("Stop")
        self.turn = "narrower"
        self.assertNotIn("日常批次命中", self.prompt("导出 UI 表和声音表的数据"))
        self.assertNotIn("日常批次命中", self.prompt("只导出 UI 表数据"))

    def test_export_evidence_rejects_empty_foreign_or_changed_outputs(self):
        """同一操作的成功状态必须携带本次产物，兼容异步核验与缺少可选证据标签的旧适配器。"""
        for index, (phase, replacement) in enumerate((
            ("verify", {"data": []}), ("verify", {"data": None}),
            ("verify", {"data": {"jobId": "same", "state": "Succeeded"}}),
            ("verify", {"evidence_kinds": ["static"]}),
            ("verify", {"data": [{"path": "<project-root>/Output/never-copy.json",
                                  "exists": True, "sha256": "9" * 64}]}),
            ("execute", {"data": {"scope": "data", "outputs": []}}),
            ("plan", {"data": {"scope": "data", "sourcePath": "only.xlsx"}}),
        )):
            with self.subTest(index=index):
                self.turn = str(index)
                self.prompt("只导出 UI 数据")
                self.run_action("ui", {"scope": "data"}, queued=index % 2 == 1,
                                change=lambda op, payload: payload.update(replacement) if op == phase else None)
                self.emit("Stop")
                self.assertFalse(agent.daily_catalog(self.root))
        self.turn = "old"
        self.prompt("导出 UI 数据")
        self.run_action("ui", {"scope": "data"}, change=lambda _, payload: payload.pop("evidence_kinds", None))
        with agent.ledger(self.folder) as db:
            trace = db.execute("SELECT trace FROM pipify_turns").fetchone()[0]
            self.assertNotIn("never-copy", trace)
            self.assertNotIn("3" * 64, trace)
        self.emit("Stop")
        self.assertEqual(["export.ui.data"], agent.daily_catalog(self.root)[0]["steps"])

    def test_export_receipt_uses_each_native_output_shape(self):
        """UI 文件状态、普通嵌套产物和本地化原生产物都要有相符的非空证据。"""
        self.assertIsNone(agent.daily_artifact_digest("nova.project.ui.export", [dict(path="old", exists=False)]))
        self.assertIsNone(agent.daily_artifact_digest("nova.project.sound.export", [
            dict(artifact=dict(path="out", kind="directory", sha256="3" * 64, fileCount=0))]))
        for module, request in (
                ("sound", dict(scope="code")), ("table", dict(scope="data")),
                ("vibration", dict(scope="code", area="custom")),
                ("network", dict(scope="data", targets=["hostkey"])),
                ("localization", dict(scope="data", target="languages"))):
            self.run_action(module, request, nested=True, queued=True)
        self.emit("Stop")
        steps = [tuple(row["steps"]) for row in agent.daily_catalog(self.root)]
        self.assertIn(("export.sound.code", "export.table.data", "export.vibrate.custom.code",
                       "export.network.hostkey.data", agent.DAILY_LANGUAGES), steps)

    def test_batch_proof_requires_the_same_request_job_platform_and_ordered_steps(self):
        """Job 成功不能替代批次身份，单项与组合不能借用彼此的回执。"""
        plan = dict(batchName="daily-demo", activeBuildTarget="Android", pipifySettingsGuid="a" * 32,
                    masterGuid="b" * 32, pipifySettingsHash="c" * 64, source="daily", savedBatchIndex=-1,
                    workbookInputsHash="e" * 64,
                    steps=[dict(stepId="export.ui.data"), dict(stepId="export.sound.code")])
        request = dict(batchName="daily-demo", source="daily")
        for index, (stage, override) in enumerate((
            ("plan", dict(batchName="other")), ("execute", dict(jobId="other")),
            ("execute", dict(batch=dict(plan, activeBuildTarget="iOS"))),
            ("execute", dict(batch=dict(plan, workbookInputsHash="f" * 64))),
            ("verify", dict(batch=None)), ("verify", dict(batch=dict(plan, steps=list(reversed(plan["steps"]))))),
            ("verify", dict(batch=dict(plan, steps=plan["steps"][:1]))),
            ("verify", dict(batch=dict(plan, pipifySettingsHash="d" * 64))),
            ("verify", dict(state="Failed")), ("verify", dict(state="Running")),
        )):
            with self.subTest(index=index):
                self.turn = str(index)
                self.prompt("导出 UI 数据和声音代码")
                self.run_action("batch", request, plan=plan, queued=index % 2 == 0,
                                change=lambda op, payload: payload.update(
                                    data=dict(payload["data"], **override)) if op == stage else None)
                self.emit("Stop")
                self.assertFalse(agent.daily_catalog(self.root))
        self.turn = "matching"
        self.prompt("导出 UI 数据和声音代码")
        self.run_action("batch", request, plan=plan, queued=True, reissue=True)
        self.emit("Stop")
        self.assertEqual(["export.ui.data", "export.sound.code"], agent.daily_catalog(self.root)[0]["steps"])

    def test_batch_requires_workbook_hash_and_unchanged_unit_selection(self):
        """缺少来源证据的旧回执不能新建推荐。同名步骤更换源表也使选区失效。"""
        def unit(path):
            return {"stepId": "export.sound.unit.code", "paramsJson": json.dumps({"SourcePath": path})}
        plan = dict(batchName="sample", activeBuildTarget="Android", pipifySettingsGuid="a" * 32,
                    masterGuid="b" * 32, pipifySettingsHash="c" * 64, steps=[unit("One.xlsx")])
        self.assertIsNone(agent.daily_batch_digest(plan))
        for value in ("", "z" * 64, "a" * 65):
            self.assertIsNone(agent.daily_batch_digest(dict(plan, workbookInputsHash=value)))
        plan["workbookInputsHash"] = "e" * 64
        before = agent.daily_batch_digest(plan)
        self.assertTrue(before)
        self.assertNotEqual(before, agent.daily_batch_digest(dict(plan, steps=[unit("Two.xlsx")])))
        self.assertIsNone(agent.daily_batch_digest(dict(plan, steps=[unit("")])))

    def test_failures_or_cancel_never_deploy(self):
        """缺核验、结果未知、错位令牌、任务中断与计划模式都不产生复用记录。"""
        for index, extra in enumerate(({"verify": None}, {"verify": "partial"}, {"wrong": True},
                                       {"verify": "blocked"}, {}, {})):
            self.turn = str(index)
            self.prompt("导出界面数据")
            self.run_action("ui", {"scope": "data"}, **extra)
            if index == 4:
                self.emit("Interrupt")
            self.emit("Stop", permission_mode="plan" if index == 5 else "default")
            self.assertEqual([], agent.daily_catalog(self.root))

    def test_do_not_merge_across_edit_or_rebind(self):
        """源修改隔开两次导出，重新绑定工作区或更换包版本后不命中旧条目。"""
        self.run_action("ui", {"scope": "data"})
        self.emit("PostToolUse", tool_name="apply_patch", tool_input={})
        self.run_action("sound", {"scope": "code"})
        self.emit("Stop")
        self.assertEqual(2, len(agent.daily_catalog(self.root)))
        self.turn = "new"
        self.assertIn("日常批次命中", self.prompt("导出UI数据"))
        self.assertNotIn("日常批次命中", self.prompt("导出UI数据和声音代码"))
        self.path.write_text(self.path.read_text().replace("b" * 32, "c" * 32))
        self.assertNotIn("日常批次命中", self.prompt("导出UI数据"))
        self.path.write_text(self.path.read_text().replace("c" * 32, "b" * 32))
        self.meta.write_text(self.meta.read_text().replace("0.1.0", "0.1.1"))
        self.turn = "upgrade"
        self.assertNotIn("日常批次命中", self.prompt("导出UI数据"))

    def test_saved_build_and_external_boundary(self):
        """只提示唯一的已保存本地构建。设置变化或含外部发布的组合不参与自动选路。"""
        asset = self.root / "Assets/Pipify.asset"
        asset.parent.mkdir()
        asset.write_bytes(b"test-digest-only")
        plan = {"savedBatchIndex": 7, "activeBuildTarget": "Android", "pipifySettingsGuid": "a" * 32,
                "masterGuid": "b" * 32, "pipifySettingsHash": hashlib.sha256(asset.read_bytes()).hexdigest(),
                "steps": [{"stepId": "build.package", "paramsJson": "never-copy"}]}
        for i, (steps, job) in enumerate([(["build.package", "cdn.deploy"], "Succeeded"),
                                          (["build.package"], "Failed"), (["build.package"], "Succeeded")]):
            self.turn = "build" + str(i)
            self.assertNotIn("savedBatchIndex", self.prompt("打包Android"))
            plan["steps"] = [{"stepId": key} for key in steps]
            self.run_action("batch", {"batchName": "local"}, plan=plan, job=job)
            self.emit("Stop")
        self.turn = "again"
        self.assertIn("savedBatchIndex=7", self.prompt("帮我打安卓包"))
        self.assertNotIn("savedBatchIndex", self.prompt("打包iOS"))
        self.assertNotIn("savedBatchIndex", self.prompt("请解释打包Android"))
        self.assertFalse(agent.daily_catalog(self.root))
        asset.write_bytes(b"changed")
        self.assertNotIn("savedBatchIndex", self.prompt("打包Android"))

    def test_excel_partition_and_selected_steps(self):
        """单表只定位已验证原批次，不在缓存记录文件名，不扩大为整表或更换顺序。"""
        self.assertIn('"batchName":"excel-data"', self.prompt("只导出全部 Excel 的数据"))
        self.assertIn('"batchName":"excel-code"', self.prompt("帮我导出全部表格代码"))
        self.assertNotIn("日常批次命中", self.prompt("导出全部表格代码但跳过UI"))
        self.assertFalse(agent.daily_valid([agent.DAILY_DATA, agent.DAILY_EXCEL]))
        asset = self.root / "Assets/Pipify.asset"
        asset.parent.mkdir()
        asset.write_bytes(b"test")
        plan = {"savedBatchIndex": 3, "activeBuildTarget": "Android", "pipifySettingsGuid": "a" * 32,
                "workbookInputsHash": "e" * 64,
                "masterGuid": "b" * 32, "pipifySettingsHash": hashlib.sha256(asset.read_bytes()).hexdigest(),
                "steps": [{"stepId": "check.scene"},
                          {"stepId": "export.ui.unit.data", "paramsJson": json.dumps({"SourcePath": "Menu.xlsx"})},
                          {"stepId": "artifact.asset"}, {"stepId": "check.json"},
                          {"stepId": "export.sound.unit.code", "paramsJson": json.dumps({"SourcePath": "Music.xlsx"})}]}
        self.run_action("batch", {"batchName": "local"}, plan=plan)
        self.emit("Stop")
        self.turn = "again"
        with agent.ledger(self.folder) as db:
            self.assertNotIn("Menu.xlsx", json.dumps(agent.state(db, "pipify_saved_v1")))
        self.assertIn("savedBatchIndex=3", self.prompt("导出 UI 表 Menu.xlsx 数据和声音 Music.xlsx 类型"))
        for prompt in ("导出UI Menu.xlsx 数据", "导出UI menu.xlsx 数据和音效 Music.xlsx 代码",
                       "导出 UI Menu.xlsx 数据和音效 Music.xlsx 数据", "导出音效 Music.xlsx 代码和UI Menu.xlsx 数据",
                       "怎么导出UI Menu.xlsx 数据和音效 Music.xlsx 代码"):
            self.assertNotIn("savedBatchIndex", self.prompt(prompt))
        self.assertFalse(agent.daily_catalog(self.root))

    def test_protect_cache_and_other_hooks(self):
        """异常缓存和符号链接不能被覆盖，也不能吞掉既有反馈。"""
        path = agent.daily_catalog_path(self.root)
        path.parent.mkdir()
        path.write_text("damaged")
        self.run_action("table", {"scope": "data"})
        self.emit("Stop")
        self.assertEqual("damaged", path.read_text())
        path.unlink()
        other = self.root / "outside"
        other.write_text("keep")
        path.symlink_to(other)
        self.turn = "another"
        self.assertIn("Nova 自动反馈", self.prompt("刷新数据表数据"))
        self.run_action("table", {"scope": "data"})
        self.emit("Stop")
        self.assertEqual("keep", other.read_text())
