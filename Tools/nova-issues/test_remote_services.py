"""隔离 macOS 系统调用，验证日常更新不会提权或重启无关进程。"""

import contextlib
import io
import os
from pathlib import Path
import runpy
import shlex
import signal
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch


TOOLS = Path(__file__).resolve().parents[1]
ENTRY = TOOLS / "nova-services-remote.command"
REMOTE = runpy.run_path(str(ENTRY))


class RemoteEntryTests(unittest.TestCase):
    @unittest.skipUnless(sys.platform == "darwin", "使用 macOS 的 ps 核对本进程")
    def test_process_identity_is_independent_of_terminal_locale(self):
        read_process = runpy.run_path(str(TOOLS / "_shared/macos_launchd.py"))["read_process"]
        with patch.dict(os.environ, LC_ALL="C"):
            expected = read_process(os.getpid())
        self.assertIsNotNone(expected)
        for locale in ("zh_CN.UTF-8", "en_US.UTF-8"):
            with self.subTest(locale=locale), patch.dict(os.environ, LC_ALL=locale):
                self.assertEqual(read_process(os.getpid()), expected)
                self.assertEqual(os.environ["LC_ALL"], locale)

    def test_default_runs_without_prompts_and_repair_is_explicit(self):
        for args in ([], ["--repair"], ["--check"]):
            with self.subTest(args=args), patch.object(sys, "argv", [str(ENTRY), *args]), \
                    patch.object(sys.stdin, "isatty", return_value=True), patch("subprocess.run") as ssh, \
                    contextlib.redirect_stdout(io.StringIO()):
                ssh.return_value.returncode = 0
                self.assertEqual(REMOTE["main"](), 0)
                ssh.assert_called_once()
                command = ssh.call_args.args[0]
                self.assertEqual("BatchMode=yes" in command, not args)
                self.assertEqual("-t" in command, bool(args))
                source = shlex.split(shlex.split(command[-1])[-1])[-1]
                compile(source, "remote", "exec")
                self.assertIn(f"update_on_mac({REMOTE['REPOSITORY']!r}, {'--check' in args}, False, {'--repair' in args})",
                              source)


@unittest.skipUnless(sys.platform == "darwin", "macOS 服务入口")
class RegisteredServiceTests(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        home = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        (home / "Library/Logs/nova-services").mkdir(parents=True)
        stack.enter_context(patch.object(sys, "path", [str(TOOLS / "nova-issues"), *sys.path]))
        issues = runpy.run_path(str(TOOLS / "nova-issues/nova-issues-server-macos.py"))
        registry = runpy.run_path(str(TOOLS / "nova-verdaccio/nova-verdaccio-macos.py"))
        manager = issues["macos_launchd"]
        self.manager = manager
        self.label = issues["ISSUES_LABEL"]
        self.pid = 1234
        self.uid = os.geteuid()
        self.revision = "a" * 64
        self.keepalive = True
        self.disabled = False
        self.script = TOOLS / "nova-issues/serve.py"
        issues.update(read_accounts=lambda path: {}, runtime_revision=lambda: "b" * 64)
        registry["verdaccio_listener"] = lambda *args: ("0.0.0.0", 4874, "http", "verdaccio")
        entries = {"nova-issues-server-macos.py": issues, "nova-verdaccio-macos.py": registry}
        stack.enter_context(patch("runpy.run_path", side_effect=lambda path: entries[Path(path).name]))
        stack.enter_context(patch("shutil.which", side_effect=lambda name: f"/usr/local/bin/{name}"))
        stack.enter_context(patch("syslog.syslog"))
        self.stop = stack.enter_context(patch("os.kill", side_effect=self.restart))
        self.registered = stack.enter_context(patch.object(manager, "verify_existing", return_value=True))
        stack.enter_context(patch.object(manager, "deployment_account",
                                         return_value=SimpleNamespace(pw_name="fixture", pw_dir=str(home))))
        stack.enter_context(patch.object(manager, "read_process", side_effect=self.process))
        stack.enter_context(patch.object(manager, "probe_json", side_effect=self.probe))
        stack.enter_context(patch.object(manager, "command", side_effect=self.command))
        stack.enter_context(patch("subprocess.run", side_effect=AssertionError("不应调用系统安装脚本")))

    def process(self, pid):
        return self.manager.Process(self.uid if pid == self.pid else os.geteuid(), "started", "Python",
                                    f"python3 -B {self.script} --host 0.0.0.0 --port 8787")

    def probe(self, host, port, *args):
        if port == 4874:
            return {}
        return {"service": "nova-issues-server", "status": "ok", "revision": self.revision}

    def command(self, *argv, **kwargs):
        self.assertFalse(kwargs.get("admin"))
        if argv[0] == self.manager.LSOF:
            result = "n*:8787" if str(self.pid) in argv else "n*:4874"
        elif argv[1] == "print-disabled":
            result = f'"{self.label}" => disabled' if self.disabled else ""
        else:
            self.assertEqual(argv[1], "print")
            pid = self.pid if argv[2] == f"system/{self.label}" else 2234
            result = f"pid = {pid}\nproperties = " + ("keepalive" if self.keepalive else "")
        return subprocess.CompletedProcess(argv, 0, result, "")

    def restart(self, pid, sig):
        self.assertEqual((pid, sig), (1234, signal.SIGTERM))
        self.pid += 1
        self.revision = "b" * 64

    def refresh(self):
        REMOTE["refresh_registered"](TOOLS.parent, False)

    def test_current_version_keeps_both_processes(self):
        self.revision = "b" * 64
        self.refresh()
        self.stop.assert_not_called()

    def test_old_version_requests_one_restart_and_checks_replacement(self):
        self.refresh()
        self.stop.assert_called_once_with(1234, signal.SIGTERM)
        self.assertEqual(self.registered.call_count, 3)

    def test_unverified_services_stay_running(self):
        for key, value in (("uid", self.uid + 1), ("keepalive", False), ("disabled", True),
                           ("revision", None), ("script", Path("/unrelated/serve.py"))):
            with self.subTest(key=key), patch.object(self, key, value):
                with self.assertRaises(RuntimeError):
                    self.refresh()
                self.stop.assert_not_called()

    def test_missing_registration_does_not_invoke_installer(self):
        self.registered.return_value = False
        with self.assertRaisesRegex(RuntimeError, "尚未注册"):
            self.refresh()
        self.stop.assert_not_called()


if __name__ == "__main__":
    unittest.main()
