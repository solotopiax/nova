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
    owners = {}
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
        # 缺少归属的旧目录仍可提供原有统计。未知关系绝不从前后版本推断。
        workflow_skills = group.get("workflowSkills", {})
        if not isinstance(workflow_skills, dict) or any(
                ("workflow", name) not in items or not isinstance(skill, str)
                or not skill.startswith("nova-project-game-") or ("skill", skill) not in items
                for name, skill in workflow_skills.items()):
            raise ValueError("制作工作流或所属入口未在当版登记")
        mapping = MappingProxyType(workflow_skills)
        for version in group["versions"]:
            if version in versions:
                raise ValueError("重复的 Framework 发布版本")
            versions[version] = catalog
            aliases[version] = names
            owners[version] = mapping
    return versions, aliases, owners


_ITEMS, _ALIASES, _WORKFLOW_SKILLS = _load()
SUPPORTED_VERSIONS = tuple(sorted(_ITEMS, key=lambda v: tuple(map(int, v.split(".")))))


def items_for(version):
    """未知版本返回 None。版本号是否来自正式包须由调用方据工作区事实判断。"""
    return _ITEMS.get(version) if isinstance(version, str) else None


def workflow_skill(version, workflow):
    """按本版已经归一的工作流编号查入口。目录无归属时保留未知。"""
    return _WORKFLOW_SKILLS.get(version, {}).get(workflow)


def resolve(version, category, asset_id):
    """只允许该版本登记的精确类别和编号。搜索词、路径及任意字符串不参与归一。"""
    items = items_for(version)
    if items is None or not isinstance(category, str) or not isinstance(asset_id, str):
        return None
    key = (category, asset_id)
    return asset_id if key in items else _ALIASES[version].get(key)
