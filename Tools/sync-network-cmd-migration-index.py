"""从各扩展包的权威声明生成旧表迁移所需的离线归属与默认值。"""
import argparse
import json
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="只核对现有索引")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    destination = root / "Assets/Framework/Nova/NetworkCmdsMigrationIndex.json"
    packages = {}
    owners = {}
    for catalog in sorted((root / "UPMPackages").glob("*/Nova/NetworkCmds.json")):
        manifest = catalog.parents[1] / "package.json"
        owner = json.loads(manifest.read_text(encoding="utf-8-sig"))["name"]
        commands = json.loads(catalog.read_text(encoding="utf-8-sig"))["commands"]
        if owner in packages or not isinstance(commands, list):
            raise ValueError(f"包名重复或指令列表无效：{catalog}")
        for command in commands:
            name = command["Name"]
            if not name or name.strip() != name or name.casefold() in owners:
                raise ValueError(f"指令名称无效或重复：{owner} / {name}")
            if any(not isinstance(command[key], str) for key in ("Desc", "Way", "HostKey", "Path")):
                raise ValueError(f"指令默认值必须是文本：{owner} / {name}")
            owners[name.casefold()] = owner
        packages[owner] = sorted(commands, key=lambda cmd: cmd["Name"])
    if not packages:
        raise ValueError("没有找到提供网络指令的扩展包")
    data = json.dumps({"packages": packages}, indent=2, ensure_ascii=False) + "\n"
    if destination.is_file() and destination.read_bytes() == data.encode("utf-8"):
        return 0
    if args.check:
        print("迁移索引与包声明不一致，请运行本脚本更新。", file=sys.stderr)
        return 1
    destination.write_bytes(data.encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
