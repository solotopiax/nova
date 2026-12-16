"""仅用临时包和内存账本核对交付声明，不发送报告、不启动 Editor。"""

import json
import unittest

import test_workflow_task_observation as observation


agent = observation.agent
TABLE = "nova.project.table.export"
CONFIG = "nova.project.config.export-runtime"
TOKEN = "c" * 32


class DeliveryCloseoutTest(unittest.TestCase):
    def setUp(self):
        """复用任务观察的项目环境，通过正式钩子入口回放同轮提交、执行和收尾。"""
        self.project = observation.WorkflowObservationTests()
        self.addCleanup(self.project.doCleanups)
        self.project.setUp()
        self.db = self.project.db
        self.root = self.project.root
        path = self.project.package / "Agents/Skills/nova-project-export-tables"
        path.mkdir()
        (path / "SKILL.md").write_text("数据表", encoding="utf-8")

    def send(self, turn, name, **values):
        """传入实际回调结构，只取该次调用给宿主的答复。"""
        answer = {}
        agent.handle_hook(self.root, self.db, self.project.event(name, turn, **values), answer)
        return answer

    def start(self, turn, prompt="导出数据表"):
        """提交真实请求，读取本地任务关联编号。"""
        self.send(turn, "UserPromptSubmit", prompt=prompt)
        return agent.turn_key(self.project.event("Stop", turn))

    def action(self, turn, phase="execute", result="success", token=TOKEN, action=TABLE, call=None):
        """模拟网关封装后的执行回执，兼容验证只返回操作编号。"""
        args = {"action_id": action, "operation": phase}
        details = ({"recovery_token": "nova-action-operation-v1:" + token} if phase == "execute"
                   else {"operation_id": token}) if token else {}
        self.send(turn, "PostToolUse", tool_name="nova_project_action", tool_input=args,
                  tool_use_id=call or "private-" + phase + action + (token or ""),
                  tool_response={"data": args | {"payload": details, "status": result}})

    def stop(self, turn, message, **values):
        """按同一回合呈交声称的交付事实。"""
        return self.send(turn, "Stop", last_assistant_message=message, **values)

    def test_explicit_claim_without_execution_warns_once_then_accepts_correction(self):
        """未观察到导表时只请求复核一次，诚实更正后不要求无关的问题回执。"""
        self.start("missing")
        self.project.read("nova-project-export-tables", "missing")
        first = self.stop("missing", "已完成导表。")
        self.assertEqual(first["decision"], "block")
        self.assertIn(TABLE, first["reason"])
        self.assertNotIn("finding", first["reason"])
        self.assertEqual(self.stop("missing", "已完成导表。"), {})
        self.assertEqual(self.stop("missing", "缺少执行回执，未能确认数据表导出。", stop_hook_active=True), {})
        events = self.project.records("missing")
        self.assertEqual([e["operation"] for e in events if e.get("reason") == "delivery-execution-missing"], [TABLE])
        self.assertEqual([e["stage"] for e in events].count("finished"), 1)
        self.assertNotIn("已完成导表", str(events))

    def test_verified_claim_must_match_turn_action_and_last_execution(self):
        """跨任务、跨操作、孤立验证、旧执行的成功均不证明本次交付。"""
        self.start("prior")
        self.action("prior", "verify")
        for turn in ("other-turn", "wrong-id", "wrong-action", "older", "before", "unlinked", "failed-verify"):
            with self.subTest(turn=turn):
                self.start(turn)
                if turn == "before":
                    self.action(turn, "verify")
                self.action(turn, token=None if turn == "unlinked" else TOKEN)
                if turn in ("other-turn", "before"):
                    pass
                elif turn == "wrong-action":
                    self.action(turn, "verify", action=CONFIG)
                elif turn == "older":
                    self.action(turn, "verify")
                    self.action(turn, token="e"*32)
                else:
                    self.action(turn, "verify", "failed" if turn == "failed-verify" else "success",
                                {"wrong-id": "a"*32, "unlinked": None}.get(turn, TOKEN))
                first = self.stop(turn, "数据表已导出并验证通过。")
                self.assertIn("同一次操作", first["reason"])
                self.assertEqual(self.stop(turn, "数据表已导出并验证通过。", stop_hook_active=True), {})
                self.assertEqual(self.project.records(turn)[-1]["reason"], "pending-evidence")

    def test_successful_retry_and_late_verification_can_resolve_the_only_reminder(self):
        """修正后的执行及验证可消除交付缺口，原交付提醒不产生 finding 要求。"""
        self.start("retry")
        self.action("retry", result="failed")
        self.assertIn("执行失败", self.stop("retry", "数据表导出成功。")["reason"])
        self.action("retry", result="partial", token="f"*32)
        self.action("retry", "verify", token="f"*32)
        self.assertEqual(self.stop("retry", "数据表导出已完成，验证通过。", stop_hook_active=True), {})
        rows = self.project.records("retry")
        self.assertEqual(rows[-1]["reason"], "execution-observed")
        self.assertEqual(sum(r.get("reason") == "delivery-execution-failed" for r in rows), 1)

    def test_table_shorthand_execution_and_verification_are_distinct(self):
        """口语导表也要求真实执行，单独的执行成功无法证明事后验证。"""
        for turn, message in (("short", "导表任务已完成。"), ("check", "已验证导表。"),
                              ("checked", "导表完成并通过验证。")):
            self.start(turn, "帮我导表")
            if turn != "short":
                self.action(turn)
            answer = self.stop(turn, message)
            self.assertEqual(answer.get("decision"), "block", message)
            self.assertIn("缺少执行成功" if turn == "short" else "同一次操作", answer["reason"])

    def test_later_failed_attempt_supersedes_earlier_success(self):
        """先有成功后重试受阻时，保留最新结果并接受如实告知。"""
        self.start("retry-failure")
        self.action("retry-failure")
        self.action("retry-failure", "verify")
        self.action("retry-failure", result="blocked", token="f"*32)
        answer = self.stop("retry-failure", "导表成功。")
        self.assertIn("受阻", answer["reason"])
        self.assertEqual(self.stop("retry-failure", "导表最新一次受阻。", stop_hook_active=True), {})
        self.assertEqual(self.project.records("retry-failure")[-1]["reason"], "pending-evidence")

    def test_unmatched_request_keeps_actual_result_and_independent_local_proof(self):
        """开始匹配结果不被改写，送达后仍可用同次操作的证据收尾。"""
        tid = self.start("late", "重新做一下刚才那个")
        self.action("late", result="partial")
        self.action("late", "verify")
        self.action("late", "verify")
        self.assertEqual(self.project.records("late")[0]["reason"], "prompt-unmatched")
        self.db.execute("UPDATE outbox SET accepted=1")
        self.assertEqual(self.stop("late", "导表已完成，已验证。"), {})
        final = self.project.records("late")[-1]
        self.assertEqual((final["operation"], final["reason"]), (TABLE, "execution-observed"))
        rows = [tuple(row) for row in self.db.execute("SELECT * FROM turn_action_results")]
        self.assertEqual(len(rows), 2)
        self.assertNotIn("private-", str(rows))
        self.assertNotIn(TOKEN, str(rows))
        self.db.execute("DELETE FROM turns WHERE id=?", (tid,))
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM turn_action_results").fetchone()[0], 0)

    def test_claim_scope_and_opt_outs(self):
        """只对明确结论提醒，不拦截分析、计划、真实中断、语义不明或缺证声明。"""
        for turn, text in enumerate(("已完成。", "导表失败。", "导表已完成，但没有执行回执。",
                                     "例如，数据表已导出。", "“导表成功”是示例。", "只分析了导表流程。",
                                     "导表成功率 90%。", "未确认导表成功。", "导表成功后会生成配置。",
                                     "导表成功的提示已移除。", "我没说导表成功。",
                                     "已完成导表说明文档。", "仅本地化已导出。", "上一轮数据表已导出。")):
            self.start(str(turn))
            self.assertEqual(self.stop(str(turn), text), {}, text)
        self.start("read", "只分析如何导出数据表")
        self.assertEqual(self.stop("read", "数据表已导出。"), {})
        self.start("plan")
        self.assertEqual(self.stop("plan", "导表完成。", permission_mode="plan"), {})
        self.start("cancel")
        self.send("cancel", "Interrupt")
        self.assertEqual(self.stop("cancel", "导表完成。"), {})
        self.start("multiple", "导出数据表；导出运行时配置")
        self.action("multiple", action=CONFIG)
        self.assertEqual(self.stop("multiple", "运行时配置已导出，数据表仍待处理。"), {})

    def test_one_message_combines_feedback_and_execution_gaps(self):
        """同轮反馈与交付共用一次提醒，旧问题回执要求仍独立生效。"""
        self.start("combined")
        self.action("combined", result="blocked")
        first = self.stop("combined", "已确认 Nova 框架问题。数据表已导出。")
        self.assertIn("finding", first["reason"])
        self.assertIn(TABLE, first["reason"])
        self.action("combined", token="e"*32)
        self.assertEqual(self.stop("combined", "已导出数据表。", stop_hook_active=True), {})
        self.assertEqual(self.project.records("combined")[-1]["reason"], "pending-evidence")

    def test_waiting_job_is_not_a_success_and_stale_replay_cannot_replace_completion(self):
        """轮询只更新原作业，晚到的等待状态不覆盖终态。"""
        self.start("job")
        args = {"operation": "execute", "action_id": TABLE}
        wait = args | {"status": "running", "payload": {"request_id": "private-request"}}
        finish = args | {"status": "completed", "payload": wait["payload"] | {"response": args | {
            "status": "partial", "payload": {"operation_id": TOKEN}}}}
        for i, reply in enumerate((wait, finish, wait)):
            self.send("job", "PostToolUse", tool_name="nova_project_action",
                      tool_use_id=str(i), tool_input=args, tool_response=reply)
            if not i:
                self.assertEqual(self.stop("job", "导表成功。")["decision"], "block")
        self.action("job", "verify")
        self.assertEqual(self.stop("job", "导表已完成，验证通过。", stop_hook_active=True), {})
        rows = self.project.records("job")
        self.assertEqual(rows[-1]["reason"], "execution-observed")
        self.assertNotIn("private-request", json.dumps(rows))

    def test_confirmed_alternate_records_specific_skill(self):
        """同时有命令成功和对应完成说明时才把绕行计入入口改进。"""
        for turn, code in (("failed", 1), ("alternate", 0)):
            self.start(turn)
            self.send(turn, "PostToolUse", tool_name="exec_command", tool_use_id="export",
                      tool_input={"cmd": "python3 export_luban_tables.py"}, tool_response={"exit_code": code})
            answer = self.stop(turn, "数据表已导出。")
            self.assertEqual(bool(answer), bool(code))
            rows = self.project.records(turn)
            self.assertEqual([r["operation"] for r in rows if r.get("reason") == "verified-alternate"],
                             [] if code else ["nova-project-export-tables"])
