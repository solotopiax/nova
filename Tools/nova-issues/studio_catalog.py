"""按发布时的精确版本查询制作条目和 Action 归属，无需访问 Git 或开发仓。"""

import json
from pathlib import Path
from types import MappingProxyType


def _load():
    """共享相同版本组的只读映射，旧名只用于归一，不增加分母。"""
    directory = json.loads(Path(__file__).with_name("studio-catalog.json").read_bytes())
    if directory["schemaVersion"] != 1:
        raise ValueError("制作能力目录格式不兼容")
    versions = {}
    aliases = {}
    for group in directory["groups"]:
        items = {("skill", name): tuple(actions) for name, actions in group["skills"].items()}
        names = {}
        for category, entries in group["methods"].items():
            for name, previous in entries.items():
                items[category, name] = ()
                for alias in previous:
                    if alias in entries or (category, alias) in names:
                        raise ValueError("制作能力旧名冲突")
                    names[category, alias] = name
        catalog = MappingProxyType(items)
        for version in group["versions"]:
            if version in versions:
                raise ValueError("重复的 Framework 发布版本")
            versions[version] = catalog
            aliases[version] = names
    return versions, aliases


_ITEMS, _ALIASES = _load()
SUPPORTED_VERSIONS = tuple(sorted(_ITEMS, key=lambda v: tuple(map(int, v.split(".")))))


def items_for(version):
    """未知版本返回 None。版本号是否来自正式包须由调用方据工作区事实判断。"""
    return _ITEMS.get(version) if isinstance(version, str) else None


def resolve(version, category, asset_id):
    """只允许该版本登记的精确类别和编号。搜索词、路径及任意字符串不参与归一。"""
    items = items_for(version)
    if items is None or not isinstance(category, str) or not isinstance(asset_id, str):
        return None
    key = (category, asset_id)
    return asset_id if key in items else _ALIASES[version].get(key)
