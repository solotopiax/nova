"""显式复核一份游戏试玩交接记录的字段、目标版本和本地证据引用。"""

import argparse
import json
import runpy
import sys
from pathlib import Path


def unique_fields(pairs):
    """拒绝重复 JSON 字段，避免两个不同结果被后一个静默覆盖。"""
    fields = {}
    for name, value in pairs:
        if name in fields:
            raise ValueError(f"重复字段 {name}")
        fields[name] = value
    return fields


def required_text(record, field):
    """读取非空文本；构建号也用文本以保留前导零。"""
    value = record.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} 需要非空文本")
    return value.strip()


def check_observation(row, build, record_file):
    """核对一项待验或已观察条件，返回记录中的实际结果。"""
    if not isinstance(row, dict):
        raise ValueError("检查项需要 JSON 对象")
    required_text(row, "criterion")
    kind = required_text(row, "kind")
    if kind not in ("runtime", "independent-play"):
        raise ValueError("kind 只接受 runtime 或 independent-play")
    result = required_text(row, "result")
    if result == "pending":
        required_text(row, "reason")
        return result
    if result not in ("met", "missed"):
        raise ValueError("result 只接受 met、missed 或 pending")
    if required_text(row, "build") != build:
        raise ValueError("观察构建号与交接构建号不同")
    required_text(row, "observation")
    if kind == "independent-play":
        required_text(row, "participant")
        if row.get("tester") != "independent":
            raise ValueError("独立试玩需要外部于本项实现的试玩家；自测可作为运行观察，独立项应待验")
        if not isinstance(row.get("unaided"), bool):
            raise ValueError("unaided 需要明确记录玩家有无获得提示（true 或 false）")
        if result == "met" and not row["unaided"]:
            raise ValueError("依赖提示完成的操作不能标为独立完成")

    relative_path = Path(required_text(row, "evidence"))
    if relative_path.is_absolute():
        raise ValueError("evidence 应为记录目录内的相对文件路径")
    evidence_root = record_file.parent
    # 先展开相对路径和符号链接，避免记录引用交接目录外的文件。
    evidence = (evidence_root / relative_path).resolve()
    if evidence_root not in evidence.parents or not evidence.is_file() or evidence.stat().st_size == 0:
        raise ValueError("evidence 须指向记录目录内存在的非空普通文件")
    if evidence.samefile(record_file):
        raise ValueError("记录不能引用自己作为证据")
    return result


def _observe(record, status):
    """路径只用于本机核对工程范围。离线运行和采集失败均保留原退出码。"""
    try:
        helper = Path(__file__).resolve().with_name("studio_observation.py")
        runpy.run_path(str(helper))["observe"](
            __file__, "check", "playtest", "execute", status, inputs=(record,))
    except Exception:
        pass


def main():
    """只读检查显式传入的记录；已达、待验/未达和无效输入使用不同退出码。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("record", type=Path, help="UTF-8 JSON 试玩交接记录")
    parser.add_argument("--build", help="接手人实际打开的构建号，用于与整份记录比对")
    args = parser.parse_args()
    try:
        record_file = args.record.resolve()
        document = json.loads(
            record_file.read_text(encoding="utf-8-sig"),
            object_pairs_hook=unique_fields,
        )
        if not isinstance(document, dict):
            raise ValueError("记录需要 JSON 对象")
        build = required_text(document, "build")
        if args.build is not None and args.build != build:
            raise ValueError("接手人指定的构建号与记录不同")
        checks = document.get("checks")
        if not isinstance(checks, list) or not checks:
            raise ValueError("checks 需要至少一条验收条件")
        counts = {"met": 0, "missed": 0, "pending": 0}
        for number, row in enumerate(checks, 1):
            try:
                result = check_observation(row, build, record_file)
            except (ValueError, OSError, RuntimeError) as error:
                raise ValueError(f"第 {number} 项：{error}") from error
            counts[result] += 1
            print(f"{number}. {result}  {row['criterion']}")
    except (ValueError, OSError, RuntimeError) as error:
        print(f"无效记录: {error}", file=sys.stderr)
        _observe(args.record, "invalid")
        return 2
    print(f"构建 {build}  记录已达 {counts['met']}，未达 {counts['missed']}，待验 {counts['pending']}")
    _observe(args.record, "failed" if counts["missed"] else "pending" if counts["pending"] else "ready")
    return 1 if counts["missed"] or counts["pending"] else 0


if __name__ == "__main__":
    sys.exit(main())
