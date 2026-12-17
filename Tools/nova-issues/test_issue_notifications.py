"""临时服务接收真实上报，只替换飞书网络连接，不访问本机或服务机的私有配置。"""

import json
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
        self.assertEqual(notifications.deliver("/test", 1, "example"), "retry")
        self.connection.request.assert_not_called()
        self.connection.connect.side_effect = None
        self.response.status = 503
        self.assertEqual(notifications.deliver("/test", 1, "example"), "retry")
        self.response.status = 200
        self.response.read.return_value = b"unrecognized"
        self.assertEqual(notifications.deliver("/test", 1, "example"), "uncertain")
