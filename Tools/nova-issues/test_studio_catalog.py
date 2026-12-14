"""从项目技能、手册和离线原件验证制作目录，发布测试在临时目录内完成。"""

from collections import Counter
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

import studio_catalog

ROOT = Path(__file__).resolve().parents[2]
FRAMEWORK = ROOT / "Assets/Framework"
sys.path.insert(0, str(ROOT / ".agents/skills/nova-publish/scripts"))
try:
    import studio_release
finally:
    sys.path.pop(0)


class StudioCatalogTests(unittest.TestCase):
    def test_released_catalogs_are_exact_not_semver_floors(self):
        self.assertEqual(len(studio_catalog.items_for("0.6.11")), 4)
        self.assertEqual(len(studio_catalog.items_for("0.7.24")), 35)
        self.assertIsNone(studio_catalog.resolve("0.7.24", "workflow", "sprint-plan"))
        # 此发布标签包含两个包号，版本目录只有 0.7.1，不能据此猜测 0.7.0。
        for version in ("0.7.0", "0.7.30-local", "unknown", "0.7", "", None):
            self.assertIsNone(studio_catalog.items_for(version))
        for version in ("0.7.25", "0.7.30"):
            items = studio_catalog.items_for(version)
            self.assertEqual(Counter(key[0] for key in items),
                             dict(skill=35, workflow=75, genre=69, role=49, template=62, review=28))
            owners = Counter(action for links in items.values() for action in links)
            self.assertEqual(len(owners), 41)
            self.assertEqual(sum(n == 1 for n in owners.values()), 23)
            self.assertEqual(owners["nova.project.build.inspect-readiness"], 3)

    def test_exact_names_aliases_and_category_collisions(self):
        for alias, target in (("help", "next-step"), ("settings", "project-settings"),
                              ("changelog", "write-changelog")):
            self.assertEqual(studio_catalog.resolve("0.7.30", "workflow", alias), target)
            self.assertNotIn(("workflow", alias), studio_catalog.items_for("0.7.30"))
        for category in ("template", "workflow"):
            self.assertEqual(studio_catalog.resolve("0.7.30", category, "sprint-plan"), "sprint-plan")
        self.assertEqual(studio_catalog.resolve("0.7.30", "review", "QL-STORY-READY"), "QL-STORY-READY")
        for name in ("ql-story-ready", "sprint-plan", "help", "unknown", [], None):
            self.assertIsNone(studio_catalog.resolve("0.7.30", "review", name))

    def test_current_package_and_server_use_the_same_originals(self):
        catalog, actions = studio_release.generate(FRAMEWORK)
        self.assertEqual(catalog, json.loads((FRAMEWORK / studio_release.CATALOG).read_bytes()))
        self.assertEqual(len(catalog["items"]), 318)
        paths = {}
        for item in catalog["items"]:
            self.assertEqual(set(item), {"category", "id", "aliases", "paths"})
            for path in item["paths"]:
                self.assertNotIn(path, paths)
                paths[path] = (item["category"], item["id"])
        self.assertEqual(paths[".claude/skills/help/SKILL.md"], ("workflow", "next-step"))
        self.assertEqual(paths[".claude/docs/templates/sprint-plan.md"], ("template", "sprint-plan"))
        self.assertNotIn("studio-tests/skills/sprint/sprint-plan.md", paths)
        items = studio_catalog.items_for(catalog["framework"])
        if items is not None:  # 新版本发布之前，服务端还没有该版本映射。
            self.assertEqual(dict(items), {(i["category"], i["id"]): tuple(actions.get(i["id"], ()))
                                           for i in catalog["items"]})

    def test_release_preview_staging_integrity_and_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "Assets/Framework"
            source.mkdir(parents=True)
            shutil.copytree(FRAMEWORK / "Agents", source / "Agents")
            manifest = {"name": studio_release.PACKAGE, "version": "99.0.1"}
            (source / "package.json").write_text(json.dumps(manifest), encoding="utf-8")
            history = root / studio_release.HISTORY
            history.parent.mkdir(parents=True)
            shutil.copyfile(ROOT / studio_release.HISTORY, history)
            server_events = history.parent / studio_release.EVENTS.name
            server_events.write_bytes(b'{"version":1}')
            with self.assertRaisesRegex(ValueError, "枚举"):
                studio_release.ReleaseCatalog(root)
            shutil.copyfile(source / studio_release.EVENTS, server_events)
            release = studio_release.ReleaseCatalog(root)
            with self.assertRaises(ValueError):
                release.stage(source)
            package = root / "package"
            shutil.copytree(source, package)
            release.stage(package)
            release.verify(package)
            (package / studio_release.EVENTS).write_bytes(b'{"version":1}')
            with self.assertRaisesRegex(ValueError, "签名包"):
                release.verify(package)
            shutil.copyfile(server_events, package / studio_release.EVENTS)
            for path, original in release.original.items():
                self.assertEqual(path.read_bytes(), original)
            staged = package / studio_release.CATALOG
            staged.write_bytes(b"{}")
            with self.assertRaises(ValueError):
                release.verify(package)
            release.stage(package)
            contract = package / "Agents/Skills/nova-project-configure-runtime/references/contract.json"
            original_contract = contract.read_bytes()
            content = json.loads(original_contract)
            content["actionAdapters"] = []
            contract.write_text(json.dumps(content), encoding="utf-8")
            with self.assertRaises(ValueError):
                release.verify(package)
            contract.write_bytes(original_contract)
            release.verify(package)
            # 并发修改不允许被正式发布覆盖。
            history.write_bytes(b"{}")
            with self.assertRaises(ValueError):
                release.record()
            self.assertEqual(history.read_bytes(), b"{}")
            history.write_bytes(release.original[history])
            release.record()
            self.assertEqual(json.loads((source / studio_release.CATALOG).read_bytes())["framework"], "99.0.1")
            self.assertEqual(sum("99.0.1" in g["versions"] for g in json.loads(history.read_bytes())["groups"]), 1)
            with self.assertRaises(ValueError):
                studio_release.include(json.loads(history.read_bytes()), release.catalog, {})


if __name__ == "__main__":
    unittest.main()
