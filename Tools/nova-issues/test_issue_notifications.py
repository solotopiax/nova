"""临时服务接收真实上报，只替换飞书网络连接，不访问本机或服务机的私有配置。"""

import json
import os
from threading import Event
import time
import unittest
from unittest.mock import patch

import issue_notifications as notifications
import test_nova_issues as fixtures
from database import Database


class NotificationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.IssuesTest.setUpClass()

    def setUp(self):
        env = patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        for key in list(os.environ):
            if key.startswith("NOVA_ISSUES_DAWEI_"):
                del os.environ[key]
        self.app = fixtures.IssuesTest()
        self.app.setUp()
        self.db = self.app.database
        self.sender = self.app.server.issue_notifier
        self.path = self.app.base / "dawei-webhook"
        self.path.write_text("https://tag.feishu.cn/hook/test?key=private-key\n")
        self.path.chmod(0o600)
        connect = patch.object(notifications.http.client, "HTTPSConnection")
        self.connection = connect.start().return_value
        self.addCleanup(connect.stop)
        logging = patch.object(notifications, "service_log")
        self.log = logging.start()
        self.addCleanup(logging.stop)
        self.addCleanup(self.app.doCleanups)
        self.response = self.connection.getresponse.return_value
        self.response.status = 200
        self.response.read.return_value = b'{"code":0}'

    def queued(self):
        with self.db.connect() as db:
            return [dict(row) for row in db.execute("SELECT * FROM dawei_notifications ORDER BY issue_id")]

    def queue_without_thread(self):
        self.sender.path = self.path
        self.db.issue_notifier = self.sender

    def restart(self, **settings):
        with patch.dict(os.environ, {"NOVA_ISSUES_DAWEI_" + k: str(v) for k, v in settings.items()}):
            self.sender = notifications.IssueNotifier(Database(self.db.path))
        self.queue_without_thread()

    def payloads(self):
        return [json.loads(call.kwargs["body"]) for call in self.connection.request.call_args_list]

    def compiler_issue(self, suffix, origin):
        event = self.app.sample_issue(f"unity.CS0246.{suffix}")
        state = "unavailable" if origin == "callback" else "historical"
        event["data"].update(area="editor-compilation", evidence=[{"source": "unity.compiler", "detail": "包版本 1.0.0。"}],
                             compiler_context={"origin": origin, "error": "Entry.cs(1,2): error CS0246: Type not found",
                                               "error_truncated": False, "lock": {"status": state, "packages": []},
                                               "assembly": {"status": state, "references": []}})
        return event

    def test_disabled_does_not_backfill_or_renotify(self):
        self.sender.start(self.app.base / "missing")
        self.assertFalse(self.sender.status()["running"])
        self.assertEqual(self.app.ingest(self.app.sample_issue())[0], 201)
        self.queue_without_thread()
        self.assertEqual(self.app.ingest(self.app.sample_issue())[0], 201)
        self.assertFalse(self.queued())
        self.connection.request.assert_not_called()

    def test_worker_wakes_after_commit_and_does_not_block_http_or_duplicate_on_repeat(self):
        sending, release = Event(), Event()

        def wait_for_response():
            sending.set()
            release.wait(5)
            return self.response

        self.connection.getresponse.side_effect = wait_for_response
        self.addCleanup(release.set)
        self.sender.batch_size = 1
        self.sender.start(self.path)
        event = self.app.sample_issue()
        event["data"]["title"] = "不可信的上报内容"
        status, receipt, _ = self.app.ingest(event)
        self.assertEqual(status, 201)
        self.assertTrue(sending.wait(2))
        self.assertTrue(self.app.http("/health")[1]["dawei_notifications"]["running"])
        self.assertEqual(self.app.ingest(event)[0], 200)
        self.assertEqual(self.app.ingest(self.app.sample_issue())[1]["issue_id"], receipt["issue_id"])
        self.assertEqual(len(self.queued()), 1)
        args, kwargs = self.connection.request.call_args
        self.assertEqual(args, ("POST", "/hook/test?key=private-key"))
        payload = json.loads(kwargs["body"])
        self.assertEqual((payload["source"], payload["event"], payload["project"]), ("Codex", "update", "Nova Issues"))
        self.assertIn(f"/api/ops/issues/{receipt['issue_id']}", payload["message"])
        self.assertNotIn(event["data"]["title"], payload["message"])
        self.assertNotIn(event["workspace"], payload["message"])
        self.assertRegex(payload["message_id"], r"^codex-[a-f0-9]{32}$")
        release.set()
        deadline = time.monotonic() + 2
        while self.queued() and time.monotonic() < deadline:
            time.sleep(.01)
        self.assertFalse(self.queued())
        self.sender.close()
        self.assertFalse(self.sender.status()["running"])
        self.connection.request.assert_called_once()
        self.assertNotIn("private-key", str(self.log.call_args_list))

    def test_screened_closed_and_deleted_issues_are_not_sent(self):
        self.queue_without_thread()
        self.db.set_project_screening("project-a", True, False)
        issue = self.app.ingest(self.app.sample_issue())[1]["issue_id"]
        self.sender._dispatch()
        self.connection.request.assert_not_called()
        self.db.set_project_screening("project-a", False, True)
        self.assertTrue(self.db.update_issue(issue, {"revision": 1, "status": "closed"}, "taoye"))
        other = self.app.ingest(self.app.sample_issue("other"))[1]["issue_id"]
        self.assertTrue(self.db.delete_issue(other))
        self.sender._dispatch()
        self.assertFalse(self.queued())
        self.connection.request.assert_not_called()

    def test_rejection_retries_after_restart_using_original_id(self):
        self.sender.window = 0
        self.queue_without_thread()
        self.app.ingest(self.app.sample_issue())
        self.response.read.return_value = b'{"code":1,"success":false}'
        now = int(time.time())
        self.sender._dispatch()
        row, = self.queued()
        self.assertGreater(row["next_at"], now)
        self.assertGreater(self.sender._dispatch(), 0)
        self.connection.request.assert_called_once()
        sender = notifications.IssueNotifier(Database(self.db.path))
        sender.path = self.path
        self.response.read.return_value = b'{"code":"0"}'
        with patch.object(notifications.time, "time", return_value=row["next_at"]):
            sender._dispatch()
        self.assertFalse(self.queued())
        calls = self.connection.request.call_args_list
        self.assertEqual([json.loads(c.kwargs["body"])["message_id"] for c in calls], [row["message_id"]] * 2)

    def test_unknown_outcome_is_not_blindly_replayed(self):
        self.sender.window = self.sender.min_interval = 0
        self.queue_without_thread()
        self.app.ingest(self.app.sample_issue())
        self.connection.getresponse.side_effect = TimeoutError("private-key")
        self.sender._dispatch()
        self.sender._dispatch()
        self.connection.request.assert_called_once()
        self.assertIsNone(self.queued()[0]["next_at"])
        self.assertEqual(self.sender.status()["last_result"], "uncertain")
        self.assertEqual(self.sender.status()["unconfirmed"], 1)
        self.assertIn(self.queued()[0]["message_id"], str(self.log.call_args_list))
        self.assertNotIn("private-key", str(self.log.call_args_list))
        message = self.queued()[0]["message_id"]
        self.assertFalse(notifications.retry_unconfirmed(self.db, "codex-" + "0" * 32))
        self.assertTrue(notifications.retry_unconfirmed(self.db, message))
        self.assertFalse(notifications.retry_unconfirmed(self.db, message))
        self.connection.getresponse.side_effect = None
        self.sender._dispatch()
        self.assertEqual(self.sender.status()["unconfirmed"], 0)
        self.assertFalse(self.queued())
        self.assertFalse(notifications.retry_unconfirmed(self.db, message))

    def test_restart_identifies_interrupted_delivery_without_sending_again(self):
        self.sender.window = 0
        self.queue_without_thread()
        self.app.ingest(self.app.sample_issue())
        with patch.object(notifications, "deliver", side_effect=SystemExit):
            with self.assertRaises(SystemExit):
                self.sender._dispatch()
        row, = self.queued()
        self.log.reset_mock()
        restarted = notifications.IssueNotifier(Database(self.db.path))
        restarted.path = self.path
        restarted._dispatch()
        restarted._dispatch()
        self.assertEqual(restarted.status()["unconfirmed"], 1)
        self.log.assert_called_once()
        self.assertIn(row["message_id"], self.log.call_args.args[0])
        self.assertIn(f"#{row['issue_id']}", self.log.call_args.args[0])
        self.connection.request.assert_not_called()

    def test_restrict_endpoint_and_handle_transport_failures(self):
        for url in ("http://tag.feishu.cn/test", "https://tag.feishu.cn@example.org/test",
                    "https://tag.feishu.cn/", "https://tag.feishu.cn/other#test"):
            self.path.write_text(url)
            with self.assertRaises(ValueError):
                notifications.webhook_target(self.path)
        self.connection.connect.side_effect = ConnectionRefusedError()
        self.assertEqual(notifications.deliver("/test", "测试", "example"), "retry")
        self.connection.request.assert_not_called()
        self.connection.connect.side_effect = None
        self.response.status = 503
        self.assertEqual(notifications.deliver("/test", "测试", "example"), "retry")
        self.response.status = 200
        self.response.read.return_value = b"unrecognized"
        self.assertEqual(notifications.deliver("/test", "测试", "example"), "uncertain")

    def test_window_survives_restart_and_counts_only_distinct_new_issues(self):
        self.queue_without_thread()
        status = self.app.http("/health")[1]["dawei_notifications"]
        self.assertEqual((status["window_seconds"], status["batch_size"], status["min_interval_seconds"],
                          status["include_historical"]), (60, 20, 10, False))
        token = self.db.register("project-b", "不可信的项目名称", "QA")
        start = int(time.time())
        with patch.object(notifications.time, "time", return_value=start) as clock:
            first = self.compiler_issue("first", "callback")
            first["observed_at"] -= 3600
            first["data"]["title"] = "不可信的标题"
            self.assertEqual(self.app.ingest(first)[0], 201)
            self.assertGreater(self.sender._dispatch(), 0)
            clock.return_value += 59
            self.assertEqual(self.app.ingest(self.compiler_issue("second", "callback"))[0], 201)
            self.assertEqual(self.app.ingest(self.compiler_issue("second", "callback"), "project-b", token)[0], 201)
            self.assertEqual(self.app.ingest(self.app.sample_issue("crash"), "project-b", token)[0], 201)
            self.restart()
            self.assertEqual(self.sender._dispatch(), 1)
            self.connection.request.assert_not_called()
            clock.return_value += 1
            self.sender._dispatch()
            self.restart()
            self.sender._dispatch()
        payload, = self.payloads()
        body = payload["message"]
        for expected in ("新增问题 3 单", "#1–#3", "#1、#2、#3", "CS0246 ×2", "crash ×1",
                         "project-a ×2", "project-b ×1", "未验证前不要关闭问题"):
            self.assertIn(expected, body)
        for secret in ("不可信", "Entry.cs", "private-key", first["workspace"], "还有"):
            self.assertNotIn(secret, body)
        self.assertFalse(self.queued())
        with self.db.connect() as db:
            self.assertEqual(list(map(tuple, db.execute("SELECT status,revision,duplicate_of FROM issues"))),
                             [("open", 1, None)] * 3)

    def test_auto_reports_log_scans_are_stored_without_realtime_notifications(self):
        self.queue_without_thread()
        headers = {"X-Nova-Project": "auto-" + "a" * 32, "Authorization": "Bearer " + "b" * 64}

        def post(event):
            event["workspace"] = "c" * 32
            status, body, _ = self.app.http("/api/v1/auto-reports", {"name": "历史扫描", "report": event}, headers)
            self.assertEqual(status, 201, body)
            return body["issue_id"]

        for index in range(8):
            post(self.compiler_issue(str(index), ("editor-log", "previous-editor-log")[index % 2]))
        legacy = self.compiler_issue("legacy", "editor-log")
        del legacy["data"]["compiler_context"]
        legacy["data"]["evidence"].append({"source": "unity.diagnostic.origin", "detail": "editor-log"})
        post(legacy)
        self.assertEqual(post(self.compiler_issue("0", "callback")), 1)
        self.assertFalse(self.queued())
        self.sender._dispatch()
        self.connection.request.assert_not_called()
        live = post(self.compiler_issue("live", "callback"))
        self.assertEqual([row["issue_id"] for row in self.queued()], [live])
        with self.db.connect() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM issues").fetchone()[0], 10)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM reports").fetchone()[0], 11)

    def test_opt_in_and_upgrade_remove_queued_scans_but_keep_unknown_outcomes(self):
        self.restart(INCLUDE_HISTORICAL=1, WINDOW_SECONDS=0, BATCH_SIZE=2, MIN_INTERVAL_SECONDS=5)
        self.assertTrue(self.sender.status()["include_historical"])
        for name in ("first", "second", "third"):
            self.assertEqual(self.app.ingest(self.compiler_issue(name, "previous-editor-log"))[0], 201)
        self.assertEqual(len(self.queued()), 3)
        self.connection.getresponse.side_effect = TimeoutError()
        self.sender._dispatch()
        self.assertIn("CS0246 ×2", self.payloads()[0]["message"])
        self.restart()
        self.sender._dispatch()
        self.assertEqual([row["issue_id"] for row in self.queued()], [1, 2])
        self.assertEqual(self.sender.status()["unconfirmed"], 2)
        self.connection.request.assert_called_once()

    def test_full_batches_are_throttled_with_backlog_count_across_restart(self):
        self.queue_without_thread()
        start = int(time.time())
        with patch.object(notifications.time, "time", return_value=start) as clock:
            for i in range(45):
                self.assertEqual(self.app.ingest(self.app.sample_issue(f"case-{i}"))[0], 201)
            self.sender._dispatch()
            self.assertEqual(len(self.queued()), 25)
            self.assertEqual(self.sender._dispatch(), 10)
            self.restart()
            clock.return_value += 9
            self.assertEqual(self.sender._dispatch(), 1)
            self.connection.request.assert_called_once()
            clock.return_value += 1
            self.sender._dispatch()
            self.assertEqual(len(self.queued()), 5)
            clock.return_value = start + 59
            self.assertEqual(self.sender._dispatch(), 1)
            clock.return_value += 1
            self.sender._dispatch()
        first, second, last = self.payloads()
        self.assertIn("新增问题 20 单（#1–#20）", first["message"])
        self.assertIn("还有 25 单待通知", first["message"])
        self.assertIn("还有 5 单待通知", second["message"])
        self.assertIn("新增问题 5 单（#41–#45）", last["message"])
        self.assertNotIn("待通知", last["message"])
        self.assertFalse(self.queued())

    def test_batch_backoff_preserves_message_id_and_does_not_replay_after_success(self):
        self.restart(BATCH_SIZE=2)
        self.response.status = 503
        with patch.object(notifications.time, "time", return_value=int(time.time())) as clock:
            for code in ("first", "second"):
                self.app.ingest(self.app.sample_issue(code))
            for attempt, delay in enumerate((10, 60, 300, 900, 3600, 3600), 1):
                self.sender._dispatch()
                self.assertEqual([(r["attempts"], r["next_at"]) for r in self.queued()],
                                 [(attempt, clock.return_value + delay)] * 2)
                self.restart()
                clock.return_value += delay - 1
                self.assertEqual(self.sender._dispatch(), 1)
                self.assertEqual(len(self.payloads()), attempt)
                clock.return_value += 1
            self.response.status = 200
            self.sender._dispatch()
            self.restart()
            self.sender._dispatch()
        self.assertEqual(len(self.payloads()), 7)
        self.assertEqual(len({p["message_id"] for p in self.payloads()}), 1)
        self.assertFalse(self.queued())

    def test_interrupted_batch_requeues_by_one_id_after_first_issue_deleted(self):
        self.restart(BATCH_SIZE=3)
        for code in ("first", "second", "third"):
            self.app.ingest(self.app.sample_issue(code))
        with patch.object(notifications, "deliver", side_effect=SystemExit) as deliver:
            with self.assertRaises(SystemExit):
                self.sender._dispatch()
        message = deliver.call_args.args[-1]
        self.assertTrue(self.db.delete_issue(1))
        self.restart()
        self.log.reset_mock()
        self.sender._dispatch()
        self.sender._dispatch()
        self.assertEqual(self.sender.status()["unconfirmed"], 2)
        self.log.assert_called_once()
        self.assertIn(message, self.log.call_args.args[0])
        self.connection.request.assert_not_called()
        self.assertTrue(notifications.retry_unconfirmed(self.db, message))
        self.assertFalse(notifications.retry_unconfirmed(self.db, message))
        self.sender._dispatch()
        payload, = self.payloads()
        self.assertEqual(payload["message_id"], message)
        self.assertIn("#2、#3", payload["message"])
        self.assertFalse(self.queued())

    def test_closed_duplicate_and_screened_issues_are_excluded_from_summary(self):
        self.restart(WINDOW_SECONDS=0)
        for i in range(5):
            self.app.ingest(self.app.sample_issue(f"case-{i}"))
        token = self.db.register("hidden", "屏蔽项目", "QA")
        self.app.ingest(self.app.sample_issue("private-case"), "hidden", token)
        self.db.set_project_screening("hidden", True, False)
        self.assertTrue(self.db.update_issue(2, {"revision": 1, "status": "closed"}, "taoye"))
        with self.db.connect() as db:
            db.execute("UPDATE issues SET status='duplicate' WHERE id=3")
            db.execute("UPDATE issues SET duplicate_of=1 WHERE id=4")
        self.sender._dispatch()
        body = self.payloads()[0]["message"]
        self.assertIn("本批编号：#1、#5。", body)
        self.assertNotIn("还有", body)
        self.assertNotIn("hidden", body)
        self.assertNotIn("private-case", body)
        self.assertEqual([r["issue_id"] for r in self.queued()], [6])

    def test_invalid_configuration_falls_back_to_defaults(self):
        self.restart(WINDOW_SECONDS="-1", BATCH_SIZE=0, MIN_INTERVAL_SECONDS="bad", INCLUDE_HISTORICAL=2)
        status = self.sender.status()
        self.assertEqual((status["window_seconds"], status["batch_size"], status["min_interval_seconds"],
                          status["include_historical"]), (60, 20, 10, False))

    def test_new_arrivals_cannot_bypass_cooldown_or_shorten_retry_backoff(self):
        self.restart(WINDOW_SECONDS=7, BATCH_SIZE=2, MIN_INTERVAL_SECONDS=3)
        start = int(time.time())
        with patch.object(notifications.time, "time", return_value=start) as clock:
            self.app.ingest(self.app.sample_issue("first"))
            self.assertEqual(self.sender._dispatch(), 7)
            self.response.status = 503
            clock.return_value += 7
            self.sender._dispatch()
            self.response.status = 200
            for code in ("second", "third"):
                self.app.ingest(self.app.sample_issue(code))
            self.assertEqual(self.sender._dispatch(), 3)
            clock.return_value += 3
            self.sender._dispatch()
            self.assertIn("本批编号：#2、#3。", self.payloads()[1]["message"])
            self.assertIn("还有 1 单待通知", self.payloads()[1]["message"])
            self.assertEqual(self.queued()[0]["next_at"], start + 17)
            clock.return_value += 7
            self.sender._dispatch()
            self.assertEqual(self.payloads()[0]["message_id"], self.payloads()[2]["message_id"])
            self.assertFalse(self.queued())

    def test_split_retry_cannot_acknowledge_a_screened_member(self):
        self.restart(BATCH_SIZE=2)
        token = self.db.register("project-b", "乙", "QA")
        self.app.ingest(self.app.sample_issue("first"))
        self.app.ingest(self.app.sample_issue("second"), "project-b", token)
        self.response.status = 503
        self.sender._dispatch()
        self.db.set_project_screening("project-b", True, False)
        self.response.status = 200
        with patch.object(notifications.time, "time", return_value=self.queued()[0]["next_at"]) as clock:
            self.sender._dispatch()
            self.assertEqual([row["issue_id"] for row in self.queued()], [2])
            self.db.set_project_screening("project-b", False, True)
            clock.return_value += 10
            self.sender._dispatch()
        rejected, first, second = self.payloads()
        self.assertNotEqual(rejected["message_id"], first["message_id"])
        self.assertNotEqual(first["message_id"], second["message_id"])
        self.assertIn("issues/1", first["message"])
        self.assertIn("issues/2", second["message"])
        self.assertFalse(self.queued())
