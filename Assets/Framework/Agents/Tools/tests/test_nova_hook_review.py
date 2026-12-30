import sys
import tempfile
import unittest
from pathlib import Path, PureWindowsPath

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))

import nova_hook_review as hook
from nova_skills import SelectionInventory


class StudioDiscoveryMenuTests(unittest.TestCase):
    """项目登记已核对，宿主仍可能未在全部任务目录列出某项制作职责。"""

    qa = "nova-project-game-qa-testing"
    handoff = "nova-project-game-onboarding-handoff"

    def scan(self, *, keep_handoff=True, disabled=False, missing=True):
        root = Path("Demo")
        dirs = [root, root / "Assets/Game"]
        roles = {self.qa, self.handoff} if keep_handoff else {self.qa}
        inventory = SelectionInventory("lock", "choice", "upm", 4, "selected", frozenset(roles),
                                       frozenset((self.qa, self.handoff)), "0.0.0-preview.2")
        rows = []
        for cwd in dirs:
            entries = [{"name": name, "path": str(root / ".agents/skills" / name / "SKILL.md"),
                        "scope": "repo", "enabled": not (disabled and name == self.qa)}
                       for name in sorted(roles) if not (missing and cwd != root and name == self.qa)]
            rows.append({"cwd": str(cwd), "errors": [], "skills": entries})
        return hook.compare_discovery(root, dirs, inventory, {"data": rows})

    def test_overview_distinguishes_missing_listing_while_another_role_is_enabled(self):
        scan = self.scan()
        self.assertEqual(scan["missing"], [self.qa])
        self.assertEqual(scan["enabled"], [self.handoff])
        overview = hook.selection_menu(scan, [])
        self.assertIn("skillDiscovery.missing", overview)
        self.assertNotIn("项目未启用", overview)
        self.assertIn("任务目录", overview)
        self.assertIn(self.handoff, overview)
        self.assertNotIn(self.qa, overview)
        self.assertNotIn("nova.project.studio.read-guide", overview)

    def test_incomplete_listing_blocks_the_requested_set_without_claiming_file_loss(self):
        for keep, groups in ((True, ["qa-testing"]), (True, [self.handoff, self.qa]), (False, [])):
            with self.subTest(keep=keep, groups=groups):
                menu = hook.selection_menu(self.scan(keep_handoff=keep), groups)
                self.assertTrue(menu.startswith("立即停止"))
                self.assertIn("未在所有受检目录列出", menu)
                self.assertIn("重新打开 Codex", menu)
                self.assertIn("不沿用历史答案", menu)
                for wrong in ("制作入口缺失", "项目未启用", "本机已停用", "nova.project.studio.read-guide"):
                    self.assertNotIn(wrong, menu)

    def test_available_role_still_requires_current_session_after_independent_scan(self):
        for scan, role in ((self.scan(), self.handoff), (self.scan(missing=False), self.qa)):
            menu = hook.selection_menu(scan, [role])
            self.assertIn("当前会话已停用时停止查阅", menu)
            self.assertIn("仅在当前会话已启用且位置一致时", menu)
            self.assertIn("重新打开 Codex", menu)
            self.assertIn("nova.project.studio.read-guide", menu)
            self.assertNotIn("未在所有受检目录列出", menu)

    def test_disabled_or_unselected_role_is_not_advised_to_refresh(self):
        disabled = hook.selection_menu(self.scan(disabled=True, missing=False), [self.qa])
        unselected = hook.selection_menu(self.scan(keep_handoff=False, missing=False), [self.handoff])
        self.assertIn("本机已停用", disabled)
        self.assertIn("项目未启用", unselected)
        for message in (disabled, unselected):
            self.assertNotIn("重新打开 Codex", message)
            self.assertNotIn("nova.project.studio.read-guide", message)


class WindowsCodexDiscoveryTests(unittest.TestCase):
    def test_release_sort_ignores_versions_in_parent_folders(self):
        root = PureWindowsPath(r"C:\Users\研发 1.2.3\.codex\packages\app-server-daemon\releases")
        old = root / "0.9.0-x86_64-pc-windows-msvc/bin/codex.exe"
        new = root / "0.10.0-x86_64-pc-windows-msvc/bin/codex.exe"
        missing = root / "current/bin/codex.exe"
        for items in ([old, missing, new], [new, missing, old]):
            self.assertEqual(sorted(items, key=hook.semver_path_key, reverse=True), [new, old, missing])
        self.assertEqual(hook.semver_path_key(missing), (0, 0, 0))

    def test_prefers_highest_app_server_release(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            local_appdata = root / "Local"
            home = root / "home"
            release_root = home / ".codex/packages/app-server-daemon/releases"
            old = release_root / "0.9.0-x86_64-pc-windows-msvc/bin/codex.exe"
            new = release_root / "0.10.0-x86_64-pc-windows-msvc/bin/codex.exe"
            old.parent.mkdir(parents=True)
            new.parent.mkdir(parents=True)
            old.write_bytes(b"old")
            new.write_bytes(b"new")

            candidates = hook.windows_codex_candidates(local_appdata, home)

            self.assertEqual(candidates[0].resolve(), new.resolve())
            self.assertNotIn(old.resolve(), candidates[:1])

    def test_desktop_builds_come_before_legacy_path(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            local_appdata = root / "Local"
            home = root / "home"
            desktop = local_appdata / "OpenAI/Codex/bin/abc123/codex.exe"
            legacy = local_appdata / "Programs/OpenAI/Codex/bin/codex.exe"
            desktop.parent.mkdir(parents=True)
            legacy.parent.mkdir(parents=True)
            desktop.write_bytes(b"desktop")
            legacy.write_bytes(b"legacy")

            candidates = hook.windows_codex_candidates(local_appdata, home)

            self.assertEqual([path.resolve() for path in candidates],
                             [desktop.resolve(), legacy.resolve()])


if __name__ == "__main__":
    unittest.main()
