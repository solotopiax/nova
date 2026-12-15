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


def preview_source(root):
    """把实际待发布入口、目录和历史复制到隔离目录，只给临时包分配测试版本。"""
    source = root / "Assets/Framework"
    source.mkdir(parents=True)
    shutil.copytree(FRAMEWORK / "Agents", source / "Agents")
    manifest = {"name": studio_release.PACKAGE, "version": "99.0.1"}
    (source / "package.json").write_text(json.dumps(manifest), encoding="utf-8")
    history = root / studio_release.HISTORY
    history.parent.mkdir(parents=True)
    shutil.copyfile(ROOT / studio_release.HISTORY, history)
    shutil.copyfile(source / studio_release.EVENTS, history.parent / studio_release.EVENTS.name)
    return source, history


class StudioCatalogTests(unittest.TestCase):
    def test_released_catalogs_are_exact_not_semver_floors(self):
        self.assertEqual(len(studio_catalog.items_for("0.6.11")), 4)
        self.assertEqual(len(studio_catalog.items_for("0.7.24")), 35)
        self.assertIsNone(studio_catalog.resolve("0.7.24", "workflow", "sprint-plan"))
        # 此发布标签包含两个包号，版本目录只有 0.7.1，不能据此猜测 0.7.0。
        for version in ("0.7.0", "0.7.30-local", "unknown", "0.7", "", None):
            self.assertIsNone(studio_catalog.items_for(version))
        for version in ("0.7.25", "0.7.30", "0.7.32"):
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

    def test_workflow_ownership_is_frozen_for_each_release(self):
        """旧包不推断归属。入口迁移要拆分版本组，不得改写早期发布。"""
        self.assertIsNone(studio_catalog.workflow_skill("0.7.32", "prototype"))
        self.assertIsNone(studio_catalog.workflow_skill("unknown", "prototype"))
        for version in ("0.7.33", "0.7.34"):
            owners = studio_catalog._WORKFLOW_SKILLS[version]
            self.assertEqual((len(owners), len(set(owners.values()))), (75, 9))
            self.assertEqual(owners["prototype"], "nova-project-game-prototype")
            self.assertEqual(owners["hotfix"], "nova-project-game-release-live-ops")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, history = preview_source(root)
            path = source / studio_release.INTENTS
            groups = json.loads(path.read_bytes())
            groups["playtest-ux"]["prototype"] = groups["prototype"]["prototype"]
            path.write_text(json.dumps(groups), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "归属重复"):
                studio_release.generate(source)
            del groups["prototype"]["prototype"]
            path.write_text(json.dumps(groups), encoding="utf-8")
            release = studio_release.ReleaseCatalog(root)
            release.record()
            by_version = {v: group for group in json.loads(history.read_bytes())["groups"] for v in group["versions"]}
            self.assertEqual(by_version["0.7.34"]["workflowSkills"]["prototype"], "nova-project-game-prototype")
            self.assertEqual(by_version["99.0.1"]["workflowSkills"]["prototype"], "nova-project-game-playtest-ux")
            path.unlink()
            with self.assertRaises(OSError):
                studio_release.generate(source)

    def test_current_package_and_server_use_the_same_originals(self):
        catalog, actions = studio_release.generate(FRAMEWORK)
        released = json.loads((FRAMEWORK / studio_release.CATALOG).read_bytes())
        # 正式目录只在上传成功后更新。开发中的新只读制作入口不能改写旧目录或既有动作归属。
        previous = {i["id"] for i in released["items"] if i["category"] == "skill"}
        added = actions.keys() - previous
        self.assertTrue(all(name.startswith("nova-project-game-") and not actions[name] for name in added))
        retained = [i for i in catalog["items"] if i["category"] != "skill" or i["id"] not in added]
        self.assertEqual(dict(catalog, items=retained, framework=released["framework"]), released)
        self.assertEqual(set(actions), {p.parent.name for p in (FRAMEWORK / "Agents/Skills").glob("*/SKILL.md")})
        paths = {}
        for item in catalog["items"]:
            self.assertEqual(set(item), {"category", "id", "aliases", "paths"})
            for path in item["paths"]:
                self.assertNotIn(path, paths)
                paths[path] = (item["category"], item["id"])
        self.assertEqual(paths[".claude/skills/help/SKILL.md"], ("workflow", "next-step"))
        self.assertEqual(paths[".claude/docs/templates/sprint-plan.md"], ("template", "sprint-plan"))
        self.assertNotIn("studio-tests/skills/sprint/sprint-plan.md", paths)
        self.assertEqual(released["framework"], studio_catalog.SUPPORTED_VERSIONS[-1])
        items = studio_catalog.items_for(released["framework"])
        self.assertEqual(dict(items), {(i["category"], i["id"]): tuple(actions.get(i["id"], ()))
                                       for i in released["items"]})

    def test_release_preview_staging_integrity_and_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, history = preview_source(root)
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
            # 列表、合同和随包目录都没变时，也要检测签名包内工作流归属漂移。
            intents = package / studio_release.INTENTS
            groups = json.loads(intents.read_bytes())
            groups["playtest-ux"]["prototype"] = groups["prototype"].pop("prototype")
            intents.write_text(json.dumps(groups), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "签名包"):
                release.verify(package)
            shutil.copyfile(source / studio_release.INTENTS, intents)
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
