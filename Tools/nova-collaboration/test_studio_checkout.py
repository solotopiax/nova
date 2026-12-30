"""验证 Game Studios 预览包的正文、签出格式与 Unity 导入标识。"""
import hashlib
import json
from pathlib import Path
import subprocess
import unittest


ROOT = Path(__file__).resolve().parents[2]
PACKAGE = "UPMPackages/com.solotopia.nova.collaboration.studio"


class StudioCheckoutTests(unittest.TestCase):
    def test_unity_metadata_matches_only_registered_content_and_its_folders(self):
        """正文仍按原清单核对。Unity 的标识随包交付，不在安装缓存临时生成。"""
        root = ROOT / PACKAGE
        index = root / "Nova/content.json"
        registered = set(json.loads(index.read_bytes())["files"]) | {"Nova/content.json"}
        folders = {folder.as_posix() for entry in registered for folder in Path(entry).parents
                   if folder != Path(".")}
        expected = registered | folders
        paths = {path.relative_to(root).as_posix(): path for path in root.rglob("*")}
        self.assertEqual(set(paths), expected | {name + ".meta" for name in expected})
        guids = {}
        for name in sorted(expected):
            with self.subTest(entry=name):
                target, meta = paths[name], paths[name + ".meta"]
                self.assertFalse(target.is_symlink() or meta.is_symlink())
                self.assertTrue(target.is_dir() if name in folders else target.is_file())
                self.assertTrue(meta.is_file())
                lines = meta.read_text(encoding="utf-8-sig").splitlines()
                self.assertIn("fileFormatVersion: 2", lines)
                ids = [line[6:] for line in lines if line.startswith("guid: ")]
                self.assertEqual(len(ids), 1)
                guid, = ids
                self.assertRegex(guid, r"^[0-9a-f]{32}$")
                self.assertNotEqual(guid, "0" * 32)
                self.assertNotIn(guid, guids, f"{name} 与 {guids.get(guid)} 复用资源标识")
                guids[guid] = name
                self.assertEqual("folderAsset: yes" in lines, name in folders)
                importer = "DefaultImporter:" if name in folders else "TextScriptImporter:"
                if name == "package.json":
                    importer = "PackageManifestImporter:"
                self.assertEqual([line for line in lines if line.endswith("Importer:")], [importer])

    def test_checkout_keeps_manifest_and_payload_lf(self):
        """即使当前电脑使用 LF，也要检查声明，避免另一台设备签出时再次转换。"""
        paths = sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / PACKAGE).rglob("*")
                       if p.is_file() and p.suffix in (".json", ".md", ".txt", ".meta"))
        self.assertIn(PACKAGE + "/Nova/content.json", paths)
        raw = subprocess.check_output(
            ["git", "--no-optional-locks", "check-attr", "-z", "--stdin", "text", "eol"],
            cwd=ROOT, input=("\0".join(paths) + "\0").encode("utf-8"))
        fields = raw.decode("utf-8").split("\0")
        self.assertEqual(len(fields), 6 * len(paths) + 1)
        attrs = {(p, key): value for p, key, value in zip(fields[::3], fields[1::3], fields[2::3])}
        for path in paths:
            with self.subTest(path=path):
                self.assertEqual(attrs[path, "text"], "set")
                self.assertEqual(attrs[path, "eol"], "lf")

    def test_working_copy_matches_inventory(self):
        """只读本地受管文件，不修复旧副本，不改写清单。宿主独立核对清单本身的摘要。"""
        root = ROOT / PACKAGE
        index = root / "Nova/content.json"
        self.assertNotIn(b"\r", index.read_bytes())
        inventory = json.loads(index.read_bytes())["files"]
        files = {p.relative_to(root).as_posix(): p for p in root.rglob("*")
                 if p != index and p.is_file() and not p.is_symlink() and p.suffix in (".json", ".md", ".txt")}
        self.assertEqual(set(files), set(inventory))
        for name, path in files.items():
            with self.subTest(name=name):
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), inventory[name])


if __name__ == "__main__":
    unittest.main()
