"""验证游戏制作手册可从公开查询命令定位，兼容旧名和项目路径。"""

import hashlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


LOOKUP = Path(__file__).resolve().parents[2] / "Skills/nova-project-development/scripts/find-studio.py"


def run_lookup(script, *arguments, text=True):
    """在脚本外部的目录执行，与项目组使用已解析包的情形一致。"""
    return subprocess.run(
        [sys.executable, "-B", str(script), *arguments],
        cwd=script.parent.parent,
        capture_output=True,
        text=text,
        check=False,
    )


class StudioLookupTests(unittest.TestCase):
    """查询结果需要能从真实行复查，重名、空输入和资料损坏各有相应结果。"""

    def test_original_name_and_three_aliases(self):
        """正式名及旧名均定位到当前手册的正式工作流和原文行。"""
        names = {"sprint-plan": "sprint-plan", "help": "next-step", "/settings": "project-settings",
                 "changelog": "write-changelog"}
        guide = LOOKUP.parents[1] / "references/studio-workflows.md"
        lines = guide.read_text(encoding="utf-8").splitlines()
        for query, expected in names.items():
            with self.subTest(query=query):
                result = run_lookup(LOOKUP, query, "--kind", "workflows")
                self.assertEqual(result.returncode, 0, result.stderr)
                line = next(i for i, text in enumerate(lines, 1) if text.startswith(f"| `{expected}` |"))
                self.assertIn(f"【工作流】{expected}  {guide}:{line}", result.stdout)
                self.assertIn(lines[line - 1].strip("| "), result.stdout)

    def test_actual_guides_return_names_and_chinese_text(self):
        """同名的模板与工作流并列，中文工作用语与品类可限制范围查找。"""
        result = run_lookup(LOOKUP, "Sprint-Plan")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("【工作流】sprint-plan", result.stdout)
        self.assertIn("【模板】sprint-plan", result.stdout)
        self.assertEqual(result.stdout.count("【"), 2)
        cases = [
            ("数值平衡", "workflows", "balance-check"),
            ("关卡设计", "workflows", "team-level"),
            ("关卡设计", "roles", "level-designer"),
            ("塔防", "genres", "tower-defense"),
        ]
        for query, kind, expected in cases:
            with self.subTest(query=query, kind=kind):
                result = run_lookup(LOOKUP, query, "--kind", kind)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(expected, result.stdout)

    def test_empty_and_unmatched_queries(self):
        """输入有误与有效检索词未命中须能从退出码区分。"""
        for query, expected in (("   ", 2), ("一块从天而降的蓝色年糕", 1)):
            with self.subTest(query=query):
                result = run_lookup(LOOKUP, query, "--kind", "templates")
                self.assertEqual(result.returncode, expected, result.stdout + result.stderr)

    def test_source_listing_and_original_bytes(self):
        """列出完整行为规格路径，并用固定上游单文件摘要复查直接输出的原始字节。"""
        for pattern, count in (("studio-tests/skills/", 75), ("studio-tests/agents/", 49),
                               (".CLAUDE/docs/director-gates/", 28)):
            with self.subTest(pattern=pattern):
                result = run_lookup(LOOKUP, "--sources", pattern)
                self.assertEqual(result.returncode, 0, result.stderr)
                names = result.stdout.splitlines()
                self.assertEqual(len(names), count)
                self.assertEqual(names, sorted(set(names)))
                self.assertTrue(all(pattern.casefold() in name for name in names))
        path = ".claude/docs/templates/guidance/hud-design-guide.md"
        result = run_lookup(LOOKUP, "--source", path, text=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(hashlib.sha256(result.stdout).hexdigest(),
                         "68c7c3871c959408b5dbcd8a73a4c906f674f7e8d17c03f735f29e9549613e9a")

    def test_source_errors_do_not_read_project_files(self):
        """未收录路径、外部路径、互斥参数和损坏的资料包各自返回明确状态。"""
        cases = [(("--sources", "missing-source-name"), 1), (("--source", "license"), 1),
                 (("--source", "../LICENSE"), 2), (("--source", str(LOOKUP.resolve())), 2),
                 (("--sources", "--source", "LICENSE"), 2), (("--source", "LICENSE", "--kind", "templates"), 2)]
        for args, expected in cases:
            with self.subTest(args=args):
                result = run_lookup(LOOKUP, *args)
                self.assertEqual(result.returncode, expected, result.stderr)
                self.assertEqual(result.stdout, "")
        with tempfile.TemporaryDirectory() as directory:
            skill = Path(directory) / "安装位置"
            script = skill / "scripts/find-studio.py"
            script.parent.mkdir(parents=True)
            shutil.copyfile(LOOKUP, script)
            references = skill / "references"
            references.mkdir()
            (references / "studio-sources.json.gz").write_bytes(b"corrupt")
            result = run_lookup(script, "--source", "LICENSE")
            self.assertEqual(result.returncode, 2)
            self.assertIn("无法查询手册", result.stderr)

    def test_query_after_moving_and_editing_the_handbook(self):
        """移动含空格的目录并修改正文后立即可查，链接地址和填写样例不会混入命中。"""
        with tempfile.TemporaryDirectory() as directory:
            skill = Path(directory) / "项目 随包资料"
            references = skill / "references"
            references.mkdir(parents=True)
            script = skill / "scripts/find-studio.py"
            script.parent.mkdir()
            shutil.copyfile(LOOKUP, script)
            guide = references / "studio-workflows.md"
            guide.write_text(
                "| 原工作流 | 用途 |\n| --- | --- |\n"
                "| `loop` | 检查[实测记录](<内部定位词 记录.md>)，量纲 A\\|B |\n\n"
                "| 例子 | 用途 |\n| --- | --- |\n| `附件词` | 临时输入 |\n",
                encoding="utf-8",
            )
            result = run_lookup(script, "实测记录 A|B", "--kind", "workflows")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(f"{guide}:3", result.stdout)
            for query in ("内部定位词", "附件词"):
                self.assertEqual(run_lookup(script, query, "--kind", "workflows").returncode, 1)
            with guide.open("a", encoding="utf-8") as source:
                source.write("\n| 兼容旧名 | 对应方法 |\n| --- | --- |\n| `old` | `missing` |\n")
            result = run_lookup(script, "old", "--kind", "workflows")
            self.assertEqual(result.returncode, 2, result.stdout)
            self.assertIn("missing", result.stderr)


if __name__ == "__main__":
    unittest.main()
