#!/usr/bin/env python3
"""按需查询源码、XML/Docs 导航和既有执行契约；全量检查使用显式 check。"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote
sys.dont_write_bytecode = True
import nova_skills
import nova_issues_agent
import nova_api_index


# 仅限定首批试点。版本、文档名和调用说明均随当前插件发布，不在 Framework 维护副本。
_SPECIALTY_LABELS = {
    'kit.network.gamesave': 'GameSave',
    'sdk.max': 'MAX 渠道包',
    'sdk.iap': 'IAP 核心包',
    'sdk.iap.mobile': 'Mobile IAP',
}
_SPECIALTIES = {'package.' + suffix: nova_skills.FRAMEWORK_PACKAGE_NAME + '.' + suffix
                for suffix in _SPECIALTY_LABELS}
_DOC_FOLDERS = ('Doc', 'Docs', 'DOCS')


def _read(path: Path):
    """读取当前 JSON 配置，不从历史审查或备份恢复语义。"""
    return json.loads(path.read_text(encoding='utf-8'))


def _configuration(root: Path, agents_root: Path | None = None):
    """解析当前项目唯一真源及任务导航，不要求预先存在缓存。"""
    root = root.resolve()
    if agents_root is None:
        local = root/'Assets/Framework/Agents'
        manifest = root/'Packages/manifest.json'
        installed = manifest.is_file() and 'com.solotopia.nova.framework' in _read(manifest).get('dependencies', {})
        agents_root = nova_skills.resolve_agents_root(root) if installed or not local.is_dir() else local
    agents_root = agents_root.resolve()
    coverage = _read(agents_root/'coverage.json')
    return root, agents_root, coverage


def _context(root: Path, agents_root: Path | None = None):
    """解析唯一包真源并打开本地派生缓存；不隐式全库重建。"""
    root, agents_root, coverage = _configuration(root, agents_root)
    return root, agents_root, coverage, nova_api_index.open_index(root, agents_root)


def _development_checkout(root: Path, agents_root: Path) -> bool:
    """仅当前真源位于工程 Assets/Framework 时使用开发仓来源范围，不凭残留目录猜环境。"""
    return (root/'Assets/Framework/Agents').resolve()==agents_root.resolve()

def _dependency_map(root: Path, filename: str) -> dict:
    """只读当前工程的 UPM 依赖声明或解析结果。文件尚未生成时按空集合处理。"""
    path = root / 'Packages' / filename
    return _read(path).get('dependencies', {}) if path.is_file() else {}

def _resolved_package_root(root: Path, package: str) -> Path | None:
    """复用包身份解析，消费导航和反馈引用须归属同一来源与版本。"""
    _, location = nova_issues_agent.resolved_nova_package(root, package)
    return location

def _bound_dependency(package: str, direct: dict, locks: dict) -> bool:
    """只接受当前 manifest 可达的锁定项，移除直接依赖后不沿用孤立的旧 lock。"""
    pending = [name for name, spec in direct.items() if isinstance(spec, str)
               and isinstance(locks.get(name), dict) and locks[name].get('version') == spec
               and locks[name].get('depth', 0) == 0]
    seen = set()
    while pending:
        name = pending.pop()
        if name in seen:
            continue
        seen.add(name)
        entry = locks[name]
        if name == package:
            return True
        for child, requested in entry.get('dependencies', {}).items():
            if (child not in direct and isinstance(locks.get(child), dict)
                    and locks[child].get('depth') == entry.get('depth', 0) + 1
                    and requested == locks[child].get('version')):
                pending.append(child)
    return False


def _identity_json(path: Path, limit: int = 2 << 20) -> dict:
    """包身份字段不接受同名覆盖，损坏或更新中的文件不能当成正常卸载。"""
    def unique(pairs):
        """JSON 重复字段不能使用最后一个值覆盖前值。"""
        fields = dict(pairs)
        if len(fields) != len(pairs):
            raise ValueError('重复的包元数据字段')
        return fields

    if nova_skills._is_link_or_junction(path):
        raise ValueError('包元数据含链接')
    if not path.exists():
        return {}
    if not path.is_file() or path.stat().st_size > limit or path.stat().st_nlink != 1:
        raise ValueError('包元数据不可核对')
    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def _specialty_identity(root: Path, package: str):
    """复用 UPM 身份解析并核对来源，任何冲突等待重新解析，不猜 PackageCache 哈希。"""
    packages = root / 'Packages'
    linked = nova_skills._is_link_or_junction
    if linked(packages):
        raise ValueError('UPM 绑定含链接')
    manifest = _identity_json(packages / 'manifest.json')
    direct = manifest.get('dependencies', {})
    locks = _identity_json(packages / 'packages-lock.json').get('dependencies', {})
    entry = locks.get(package)
    if package not in direct and package not in locks:
        return None
    if not isinstance(entry, dict) or not isinstance(direct, dict):
        raise ValueError('缺少锁定项')
    from nova_framework_upgrade import version_key
    source, spec = entry.get('source'), entry.get('version')
    embedded = packages / package
    if source != 'embedded' and (linked(embedded) or embedded.exists()):
        raise ValueError('另有嵌入包')
    if source == 'local':
        # 复用 file: 解码，再校验原始路径，避免 resolve 把链接伪装成普通目录。
        for binding in (spec, direct.get(package)):
            actual = nova_issues_agent.local_package_path(packages, binding)
            if actual is None:
                raise ValueError('缺少本地绑定')
            raw = unquote(binding[5:]).removeprefix('//localhost')
            if os.name == 'nt' and re.match(r'^/+[a-zA-Z]:/', raw):
                raw = raw.lstrip('/')
            if actual != Path(os.path.abspath(packages / raw)) or linked(packages / raw):
                raise ValueError('本地绑定含链接')
    elif source == 'embedded':
        if linked(embedded) or (package in direct and direct[package] != spec):
            raise ValueError('嵌入包与声明不一致')
    elif source in ('registry', 'git'):
        if (not _bound_dependency(package, direct, locks)
                or any(linked(path) for path in (root / 'Library', root / 'Library/PackageCache'))):
            raise ValueError('缓存来源不确定')
        if source == 'registry':
            nova_skills.registry_binding(manifest, package, entry.get('url'), require_configured=True)
        elif not isinstance(spec, str) or not spec.startswith(('git+', 'git:', 'https:', 'ssh:', 'git@')):
            raise ValueError('缺少 Git 来源')
    else:
        raise ValueError('不支持的来源')
    version, location = nova_issues_agent.resolved_nova_package(root, package)
    if not location:
        raise ValueError('无法确认包身份')
    version_key(version)
    metadata = _identity_json(location / 'package.json', 96 << 10)
    if metadata.get('name') != package or metadata.get('version') != version:
        raise ValueError('元数据不一致')
    if source == 'embedded' and spec not in (version, 'file:' + package):
        raise ValueError('嵌入包版本不一致')
    if source in ('registry', 'git'):
        suffix = location.name.removeprefix(package + '@')
        if (location.parent != root / 'Library/PackageCache' or not location.name.startswith(package + '@')
                or not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9.+_-]{0,127}', suffix)
                or (re.match(r'^\d+\.\d+\.\d+', suffix) and suffix != version)):
            raise ValueError('缓存位置或版本不一致')
    return location, version, source, entry


def _visible_markdown(text: str) -> str:
    """屏蔽代码围栏、注释和行内示例，保留行号，避免示例标题和链接进入导航。"""
    return re.sub(r'(?ms)^ {0,3}(`{3,}|~{3,})[^\n]*\n.*?(?:^ {0,3}\1[ \t]*$|\Z)|<!--.*?(?:-->|\Z)|`[^`\n]*`',
                  lambda m: '\n' * m[0].count('\n') + ' ', text)


def _specialty_docs(location: Path) -> dict:
    """仅返回权威索引与同目录 Markdown 说明。忽略外链、跨目录链接、图片和锚点重复。"""
    linked = nova_skills._is_link_or_junction
    nova = location / 'Nova'
    if linked(nova) or not nova.is_dir() or not any(path.name == 'Nova' for path in location.iterdir()):
        return {}
    # 保留磁盘的真实拼写，避免在 Mac 上将 DOCS 误报成 Docs 后传到区分大小写的平台。
    candidates = []
    for directory in nova.iterdir():
        if directory.name not in _DOC_FOLDERS:
            continue
        if linked(directory) or not directory.is_dir():
            return {}
        files = {item.name: item for item in directory.iterdir()}
        index = files.get('INDEX.md')
        if index is None:
            continue
        if linked(index) or not index.is_file() or index.stat().st_nlink != 1 or index.stat().st_size > 128 << 10:
            return {}
        candidates.append((index, files))
    if len(candidates) > 1:
        raise ValueError('同一版本存在多个专项索引，不能猜测归属')
    if candidates:
        index, files = candidates[0]
        raw = index.read_bytes()
        text = raw.decode('utf-8-sig').replace('\r\n', '\n')
        if not text.strip():
            return {}
        # 示例代码和注释中的链接不属于导航，未闭合的围栏也不越过。
        text = _visible_markdown(text)
        names = re.findall(r'(?<!!)\[[^\[\]\n]{1,256}\]\((?:\./)?([a-zA-Z0-9][a-zA-Z0-9_-]{0,95}\.md)(?:#[^()\s]*)?\)', text)
        guides, stamps = [], []
        for name in dict.fromkeys(names):
            document = files.get(name)
            if document is None or name.casefold() == 'index.md' or linked(document) or not document.is_file():
                continue
            info = document.stat()
            if info.st_nlink == 1 and info.st_size > 0:
                guides.append(str(document))
                stamps.append((info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns))
        # 比对期间只读索引和说明页元数据，不预加载业务正文。内部比对值不输出到导航。
        result = {'index': str(index), 'guides': guides, '_check': (hashlib.sha256(raw).digest(), stamps)}
        # 首批包只声明一个排障入口。只接受已核对的同目录页面，标题必须和锚点相同。
        links = re.findall(r'(?m)^\[只读排障：([^\n]+)$', text)
        if len(links) == 1:
            link = re.fullmatch(r'([\u4e00-\u9fffA-Za-z0-9]{2,64})\]\((?:\./)?([a-zA-Z0-9][a-zA-Z0-9_-]{0,95}\.md)#\1\)', links[0])
            if link and str(index.parent / link[2]) in guides:
                result['_topic'] = {'title': link[1], 'page': link[2]}
        return result
    return {}


def _read_specialty_section(docs: dict, package: str, version: str) -> dict | None:
    """只交付所选标题下的短说明，不跟随正文链接或执行包内代码。异常不回显文件内容。"""
    topic = docs['_topic']
    page = Path(docs['index']).parent / topic['page']
    try:
        if (str(page) not in docs['guides'] or page.resolve(strict=True) != page
                or nova_skills._is_link_or_junction(page) or not page.is_file()):
            return None
        maximum = 256 << 10
        with page.open('rb') as stream:
            info = os.fstat(stream.fileno())
            if info.st_nlink != 1 or not 0 < info.st_size <= maximum:
                return None
            raw = stream.read(maximum + 1)
        if len(raw) != info.st_size:
            return None
        text = raw.decode('utf-8-sig').replace('\r\n', '\n')
        visible = _visible_markdown(text).split('\n')
        headings = [i for i, line in enumerate(visible) if line.rstrip() == '## ' + topic['title']]
        if len(headings) != 1:
            return None
        start = headings[0] + 1
        end = next((i for i in range(start, len(visible)) if re.match(r'^ {0,3}#{1,2}(?:\s|$)', visible[i])), len(visible))
        lines = text.split('\n')
        if lines[start - 1].rstrip() != '## ' + topic['title']:
            return None
        section = '\n'.join(lines[start:end]).strip()
        if (not section or len(section) > 1200 or '<!--' in section or '\x00' in section
                or re.search(r'(?m)^\s*(?:`{3,}|~{3,}|#{3,})', section)):
            return None
        # 同版插件也可能有不同的职责。拒绝误复制自另一包或上一版的说明。
        label = _SPECIALTY_LABELS.get(package.removeprefix(nova_skills.FRAMEWORK_PACKAGE_NAME + '.'))
        if not label or not section.startswith(f'适用于 {label} `{version}`'):
            return None
        return dict(topic, status='read', line=start, content=section, pageSha256=hashlib.sha256(raw).hexdigest())
    except (OSError, RuntimeError, ValueError):
        return None


def _specialty_navigation(root: Path, package: str, *, topic_detail: str | None = None) -> dict:
    """每次按当前安装状态发现，返回前复核，磁盘证据不代表 Unity 注册、启用或授权。"""
    result = {'package': package, 'status': 'unresolved', 'evidence': 'disk-only'}
    try:
        identity = _specialty_identity(root, package)
        if not identity:
            return dict(result, status='not_installed')
        location, version, source, _ = identity
        docs = _specialty_docs(location)
        read = topic_detail == 'full' and '_topic' in docs
        section = _read_specialty_section(docs, package, version) if read else None
        if docs != _specialty_docs(location) or identity != _specialty_identity(root, package):
            return result
        if read and (section != _read_specialty_section(docs, package, version) or docs != _specialty_docs(location)
                     or identity != _specialty_identity(root, package)):
            return result
        docs.pop('_check', None)
        topic = docs.pop('_topic', None)
        if topic and topic_detail:
            if read:
                docs['troubleshooting'] = section or {'status': 'unavailable'}
            else:
                docs['troubleshooting'] = dict(topic, status='listed')
        return dict(result, status='resolved' if docs else 'missing_index',
                    version=version, source=source, **docs)
    except (OSError, ValueError, TypeError, AttributeError, RuntimeError, KeyError, ImportError):
        # 卸载或刷新期间文件可能消失，原始异常可能含私有源地址。
        pass
    return result


def _impact_snapshot(root: Path, package: str) -> tuple:
    """静态检查已配置仓库包。复核时比较完整输入，不把版本相同当作内容未变。"""
    from nova_framework_upgrade import version_key

    def document(path: Path, limit: int = 2 << 20):
        raw = nova_skills._selection_bytes(root, path, limit=limit)
        value, digest = nova_skills._selection_snapshot(raw)
        return value, digest, raw

    packages = root / 'Packages'
    manifest, manifest_hash, _ = document(packages / 'manifest.json')
    lock, lock_hash, _ = document(packages / 'packages-lock.json')
    direct, rows = manifest['dependencies'], lock['dependencies']
    if not isinstance(direct, dict) or not isinstance(rows, dict):
        raise ValueError
    stamps = (manifest_hash, lock_hash)
    required_by = []
    for owner, row in rows.items():
        if (not re.fullmatch(r'[a-z0-9][a-z0-9._-]{0,213}', owner)
                or not isinstance(row, dict) or not isinstance(row.get('dependencies'), dict)):
            raise ValueError
        if package in row['dependencies']:
            version_key(row['dependencies'][package])
            required_by.append(owner)
    if package not in rows and package not in direct and not required_by:
        return stamps, dict(status='not_applicable', reason='not-in-graph')
    entry = rows[package]
    if entry.get('source') != 'registry':
        return stamps, dict(status='partial', reason='other-source')
    version = entry['version']
    version_key(version)
    depth = entry['depth']
    if (type(depth) is not int or depth < 0 or (depth == 0) != (package in direct)
            or not _bound_dependency(package, direct, rows)):
        return stamps, dict(status='partial', reason='unbound-package')
    nova_skills.registry_binding(manifest, package, entry['url'], require_configured=True)
    cache = root / 'Library/PackageCache'
    if (any(nova_skills._is_link_or_junction(p) for p in (root / 'Library', cache, packages / package))
            or (packages / package).exists()):
        raise ValueError
    matches = []
    for folder in cache.iterdir():
        if not folder.name.startswith(package + '@'):
            continue
        data, digest, raw = document(folder / 'package.json', 96 << 10)
        if data.get('name') != package:
            raise ValueError
        if data.get('version') == version:
            matches.append((folder, data, digest, raw))
    if len(matches) != 1:
        return stamps, dict(status='partial', reason='cache-not-unique')
    folder, meta, digest, raw = matches[0]
    _, fingerprint = nova_skills.upm_manifest_bytes(folder, package, raw)
    if (folder.name != package + '@' + version and not fingerprint
            or not nova_skills.registry_resolution_matches(root, folder, package, version, fingerprint)):
        return stamps, dict(status='partial', reason='resolution-mismatch')
    if meta.get('dependencies', {}) != entry['dependencies']:
        return stamps, dict(status='partial', reason='metadata-mismatch')
    dependencies = {}
    for name, requested in sorted(entry['dependencies'].items()):
        locked = rows[name]['version']
        version_key(requested)
        version_key(locked)
        dependencies[name] = dict(requested=requested, locked=locked)
    docs = _specialty_docs(folder)
    index = Path(docs['index']).relative_to(folder).as_posix() if docs else None
    return (*stamps, folder, digest, docs.get('_check')), dict(
        status='success', package=package, declared=direct.get(package), locked=version,
        installed=meta['version'], source='registry', depth=depth, dependencies=dependencies,
        requiredBy=sorted(required_by), index=index)


def package_impact(root: Path, package: str) -> dict:
    """只报告锁文件中的直接引用和磁盘身份，不执行卸载，不回显私有来源和原始异常。"""
    result = {'evidence': 'disk-only', 'scope': 'locked-direct-edges'}
    if not re.fullmatch(r'com\.solotopia\.nova(?:\.[a-z0-9][a-z0-9-]*)+', package) or len(package) > 214:
        return dict(result, status='blocked', reason='invalid-package')
    try:
        root = root.resolve(strict=True)
        current = _impact_snapshot(root, package)
        if current != _impact_snapshot(root, package):
            return dict(result, status='partial', reason='changed-during-read')
        return dict(result, **current[1])
    except (OSError, ValueError, KeyError, IndexError, RuntimeError, TypeError, AttributeError, ImportError):
        return dict(result, status='partial', reason='unverified-input')


def _package_navigation(root: Path, package: str) -> dict:
    """独立包只提供本机已核对的文档入口，区分尚未安装、解析未完成与包内文档缺失。"""
    if package in _SPECIALTIES.values():
        return _specialty_navigation(root, package)
    location = _resolved_package_root(root, package)
    if location is None:
        declared = any(package in _dependency_map(root, filename) for filename in ('manifest.json', 'packages-lock.json'))
        return {'package': package, 'status': 'unresolved' if declared else 'not_installed'}
    for folder in _DOC_FOLDERS:
        index = location / 'Nova' / folder / 'INDEX.md'
        if index.is_file() and index.resolve().is_relative_to(location.resolve()):
            return {'package': package, 'status': 'resolved', 'index': str(index.resolve())}
    return {'package': package, 'status': 'missing_index'}

def _sample_source_context(root: Path, agents_root: Path, source: str) -> dict:
    """用已安装包的 samples 元数据与精确导入路径判定 Sample，不做同名目录宽扫。"""
    parts=source.split('/')
    prefix='/'.join(parts[:3])
    if len(parts)<4:return {'status':'applicable','path':None,'reason':'Sample 路径缺精确相对文件'}
    sample_name=parts[2]
    # 手工保持开发路径的副本也必须自带当前 Sample 的权威 manifest 身份。
    direct=root/prefix
    candidates=[direct] if direct.is_dir() else []
    package_roots=[agents_root.parent]
    lock=root/'Packages/packages-lock.json'
    dependencies=_read(lock).get('dependencies',{}) if lock.is_file() else {}
    for package in dependencies:
        if package.startswith('com.solotopia.nova.framework.'):
            package_root=_resolved_package_root(root,package)
            if package_root is not None:package_roots.append(package_root)
    for package_root in package_roots:
        manifest=package_root/'package.json'
        if not manifest.is_file():continue
        info=_read(manifest)
        display,version=info.get('displayName'),info.get('version')
        if not all(isinstance(value,str) and value and '/' not in value and '\\' not in value
                   and value not in {'.','..'} for value in (display,version)):
            continue
        for sample in info.get('samples',[]):
            if not isinstance(sample,dict) or sample.get('path')!='Samples~/'+sample_name or sample.get('displayName')!=sample_name:
                continue
            imported=root/'Assets/Samples'/display/version/sample_name
            if imported.is_dir():candidates.append(imported)
            # 仅检查同一已解析包 displayName 下的版本目录；旧版留存也不能被误标未导入。
            parent=root/'Assets/Samples'/display
            for old_version in parent.iterdir() if parent.is_dir() else []:
                old_sample=old_version/sample_name
                if old_version.name!=version and old_sample.is_dir():
                    return {'status':'applicable','path':None,'reason':'已导入旧版或并存版本 Sample；当前包索引不能验证旧来源'}
    candidates=list(dict.fromkeys(candidates))
    if not candidates:return {'status':'not_applicable','path':None,'reason':'当前消费项目未导入该 Sample；包内模板不代表已安装业务源'}
    if len(candidates)!=1:return {'status':'applicable','path':None,'reason':'多个精确 Sample 导入位置冲突，不能猜选'}
    sample_root=candidates[0]
    identity=sample_root/'Editor/SamplePathManifest.asset'
    if not identity.is_file():return {'status':'applicable','path':None,'reason':'已导入 Sample 缺权威 SamplePathManifest'}
    text=identity.read_text(encoding='utf-8-sig')
    roots=re.findall(r'^\s*m_DevSampleRoot:\s*(.*?)\s*$',text,re.MULTILINE)
    if len(roots)!=1 or roots[0].strip('\"\'')!=prefix:
        return {'status':'applicable','path':None,'reason':'已导入 Sample manifest 来源身份不匹配'}
    # 同名 SO 文本不能证明真实 Sample 资产；只核当前 Sample 精确脚本与其 MonoScript 绑定。
    script=sample_root/'Scripts/Editor/SamplePathManifest.cs'
    script_meta=sample_root/'Scripts/Editor/SamplePathManifest.cs.meta'
    if not script.is_file() or not script_meta.is_file():
        return {'status':'applicable','path':None,'reason':'已导入 Sample 缺精确 SamplePathManifest 脚本或 meta'}
    guids=re.findall(r'^guid:\s*([0-9a-fA-F]{32})\s*$',script_meta.read_text(encoding='utf-8-sig'),re.MULTILINE)
    bindings=re.findall(r'^\s*m_Script:\s*\{([^{}]*)\}\s*$',text,re.MULTILINE)
    fields=[re.fullmatch(r'\s*(fileID|guid|type)\s*:\s*([^,\s]+)\s*',value)
            for value in bindings[0].split(',')] if len(bindings)==1 else []
    binding={field.group(1):field.group(2) for field in fields if field is not None}
    if (len(guids)!=1 or len(fields)!=3 or any(field is None for field in fields)
            or set(binding)!={'fileID','guid','type'} or binding.get('fileID')!='11500000'
            or binding.get('type')!='3' or binding.get('guid','').lower()!=guids[0].lower()):
        return {'status':'applicable','path':None,'reason':'已导入 Sample manifest 未绑定精确 SamplePathManifest MonoScript'}
    candidate=sample_root/Path(*parts[3:])
    return {'status':'applicable','path':candidate if candidate.is_file() else None,
            'reason':'精确导入目录、SamplePathManifest 来源与脚本绑定已核对；仍需源码指纹与实际运行验收'}

def _source_applicability(root: Path, agents_root: Path, source: str) -> dict:
    """区分开发专属、未安装扩展与未导入 Sample；真实缺损不能变成不适用。"""
    if _development_checkout(root,agents_root):return {'status':'applicable','reason':'开发仓完整来源范围'}
    if source=='NovaSpark.cs' or source.startswith('.nova/') or source.startswith('.agents/skills/'):
        return {'status':'not_applicable','reason':'开发仓工具和规则不随 Framework 消费快照分发；投影也不是真源'}
    if source.startswith('Assets/Samples/'):
        return _sample_source_context(root,agents_root,source)
    if source.startswith('UPMPackages/'):
        parts=source.split('/')
        if len(parts) > 2:
            if parts[1] in _dependency_map(root, 'packages-lock.json'):
                return {'status': 'applicable', 'reason': 'lock 含扩展，需要核对实际包根和文件'}
            if parts[1] in _dependency_map(root, 'manifest.json'):
                return {'status': 'unresolved', 'reason': 'manifest 已声明该包，尚无对应的 lock 解析记录'}
        return {'status': 'not_applicable', 'reason': '未发现当前扩展依赖'}
    return {'status':'applicable','reason':'消费项目或已安装 Framework 权威来源，缺文件必须阻断'}

def _installed_source(root: Path, source: str, agents_root: Path | None = None) -> bool:
    """保留已安装判断入口，统一按明确来源适用性处理消费与开发范围。"""
    return _source_applicability(root,agents_root or root/'Assets/Framework/Agents',source)['status'] != 'not_applicable'

def _entry_context(agents_root: Path,functions: list[dict]) -> dict:
    """复用真实 Handler 注册与 AST 特性，不维护第二份可执行白名单。"""
    registered=nova_skills._discover_registered_agent_actions(agents_root.parent)
    exposed=nova_skills._discover_exposed_agent_actions(agents_root.parent)
    pipify={match.group(1) for f in functions for attr in f.get('attributes',[])
            for match in re.finditer(r'\bPipifyStep(?:Attribute)?\s*\(\s*"([^"]+)"',attr)}
    cli=set();contracts={}
    for path in (agents_root/'Skills').glob('*/references/contract.json'):
        contract=_read(path);contracts[path.parents[1].name]=contract
        cli.update(a['entry'] for a in contract.get('actionAdapters',[]) if a.get('kind')=='cli')
    return {'actions':registered & exposed,'pipify':pipify,'functions':{f['id'] for f in functions},'cli':cli,'contracts':contracts}

def _navigation_adapter_errors(adapters,entries: dict,skills: list[str]) -> list[str]:
    """功能族只继承已核验 Skill 契约入口，不建立独立执行协议。"""
    if not isinstance(adapters,list):return ['功能族 Adapter 必须为数组']
    issues=[]
    for a in adapters:
        if not isinstance(a,dict) or a.get('kind') not in nova_skills.ACTION_ADAPTER_KINDS or not isinstance(a.get('entry'),str) or not a['entry'].strip() or not isinstance(a.get('when'),str) or not a['when'].strip():
            issues.append('功能族 Adapter 无效');continue
        if a['kind']=='agent-action' and a['entry'] not in entries['actions']:issues.append('功能族 Action 不存在或未暴露：'+a['entry'])
        if a['kind']=='cli' and a['entry'] not in entries['cli']:issues.append('功能族 CLI 不属于既有 Skill 契约：'+a['entry'])
        if 'contracts' in entries:
            allowed={(x['kind'],x['entry']) for sid in skills if isinstance(sid,str) for x in entries['contracts'].get(sid,{}).get('actionAdapters',[])}
            if (a['kind'],a['entry']) not in allowed:issues.append('功能族入口不属于关联 Skill 契约：'+a['entry'])
    return issues

def _source_path(root: Path, agents_root: Path, source: str) -> Path | None:
    """只解析当前项目或有效包内真实来源，拒绝路径跳转及越过权威根的符号链接。"""
    if (not isinstance(source, str) or not source or source.startswith('/') or '\\' in source
            or '..' in source.split('/') or re.match(r'^[A-Za-z]:', source)):
        return None

    def contained(candidate: Path, base: Path) -> Path | None:
        """包根可来自显式本地依赖，最终文件仍必须在该根内部。"""
        try:
            candidate.resolve().relative_to(base.resolve())
        except (ValueError, OSError):
            return None
        return candidate if candidate.is_file() else None

    development = _development_checkout(root, agents_root)
    if development:
        return contained(root/source, root)
    if source.startswith('Assets/Samples/'):
        context = _sample_source_context(root, agents_root, source)
        candidate = context.get('path')
        # 精确 Sample 身份已经验证；导入目录不能经链接逃出消费项目。
        return contained(candidate, root) if candidate else None
    if _source_applicability(root, agents_root, source)['status'] == 'not_applicable':
        return None
    if source.startswith('Assets/Framework/'):
        return contained(agents_root.parent/source.removeprefix('Assets/Framework/'), agents_root.parent)
    if source.startswith('UPMPackages/'):
        parts = source.split('/', 2)
        if len(parts) != 3 or not all(parts):
            return None
        package_root = _resolved_package_root(root, parts[1])
        return contained(package_root/parts[2], package_root) if package_root else None
    return contained(root/source, root)


def _function_body(path: Path,node: dict) -> str:
    """按 C# UTF-16 span 或 Python 规范换行片段核验准确正文，不沿用错误偏移。"""
    with path.open(encoding='utf-8-sig',newline='') as stream:
        source=stream.read()
    if 'startChar' in node and 'endChar' in node:
        encoded=source.encode('utf-16-le')
        body=encoded[node['startChar']*2:node['endChar']*2].decode('utf-16-le')
        if hashlib.sha256(body.encode('utf-8')).hexdigest()!=node['sourceHash']:
            raise ValueError('函数 span 与正文指纹不一致：'+node['id'])
        return body
    source = source.replace('\r\n', '\n').replace('\r', '\n')
    body = ''.join(source.splitlines(keepends=True)[node['line']-1:node['endLine']])
    if hashlib.sha256(body.encode('utf-8')).hexdigest() != node['sourceHash']:
        raise ValueError('函数行范围与正文指纹不一致：' + node['id'])
    return body

def _validation_summary(validation: dict) -> dict:
    """只展示当前任务验收要求与临时保留策略，不累计历史验收进度。"""
    result={key:validation[key] for key in ('status','required','retention','boundary') if key in validation}
    result['counts']={'required':len(validation.get('required',[]))}
    return result


def _matches_installed_manifest(root: Path, agents_root: Path, raw: bytes, expected: str) -> bool:
    """仅按 UPM 实际解析记录还原尾部追加，仍须逐字节命中分发索引。"""
    name = nova_skills.FRAMEWORK_PACKAGE_NAME
    package = agents_root.parent
    if len(raw) > 96 << 10:
        return False
    original, fingerprint = nova_skills.upm_manifest_bytes(package, name, raw)
    if not fingerprint or hashlib.sha256(original).hexdigest() != expected:
        return False
    if agents_root != root/'Library/PackageCache'/(name + '@' + fingerprint[:12])/'Agents':
        return False
    try:
        # 指纹不提供版本或信任。只接受当前声明、锁、缓存和同一工程的解析结果共同指向的包。
        if any(nova_skills._is_link_or_junction(p) for p in (
                root/'Packages', root/'Library', root/'Library/PackageManager', root/'Library/PackageCache',
                package, agents_root)):
            return False
        if _identity_json(root/'Packages/packages-lock.json')['dependencies'][name]['source'] != 'registry':
            return False
        binding = _specialty_identity(root, name)
        if not binding:
            return False
        location, version, source, _ = binding
        if location != package or source != 'registry' or nova_skills.resolve_agents_root(root) != agents_root:
            return False
        return (nova_skills.registry_resolution_matches(root, package, name, version, fingerprint)
                and (package/'package.json').read_bytes() == raw)
    except (OSError, ValueError, TypeError, AttributeError, RuntimeError, KeyError, ImportError):
        # 解析中、文件不完整或有多个候选时保留过期状态，不把诊断转成修复动作。
        return False


def _source_state(root: Path, agents_root: Path, node: dict) -> str:
    """只核命中来源的当前字节；指纹用于保护位置，不代表语义或运行已验证。"""
    source = node['source']
    if _source_applicability(root, agents_root, source)['status'] == 'not_applicable':
        return 'not_applicable'
    path = _source_path(root, agents_root, source)
    if path is None:
        return 'unavailable'
    expected = node.get('sourceFileHash', node.get('sourceHash'))
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() == expected:
        return 'current'
    if (source == 'Assets/Framework/package.json' and node.get('kind') == 'package'
            and 'sourceFileHash' not in node and _matches_installed_manifest(root, agents_root, raw, expected)):
        return 'current'
    return 'stale'


def _navigation(node: dict, cov: dict) -> dict:
    """返回定位信息和文档引用；不把导航存在转换为已审、有效配置或可执行权限。"""
    family = next((item for item in cov.get('features', []) if item['id'] == node.get('family')), {})
    return dict(node, skills=family.get('skills', []), semanticAuthority='source-xml-docs-contract',
                semanticReview='not-performed', effectiveConfiguration='unknown; read actual project state')


def _task_report(root: Path, agents_root: Path, cov: dict, index, tasks: list[dict]) -> dict:
    """复用任务契约校验；仅精读本次选中任务的函数，保留原有执行与最低证据门。"""
    states = {}
    pending_sources = set()
    for task in tasks:
        for key in task.get('functions', []):
            node = index.get_function(key)
            if node is not None:
                states[key] = _source_state(root, agents_root, node)
            else:
                applicability = _source_applicability(root, agents_root, key.split('#', 1)[0])['status']
                if applicability == 'not_applicable':
                    states[key] = 'not_applicable'
                elif applicability == 'unresolved':
                    states[key] = 'unavailable'
                    pending_sources.add(key)
    selected = dict(cov, userTasks=tasks, features=[])
    # Entry 集合来自真实 Handler/ExposurePolicy；不由说明文案生成可执行入口。
    entries = _entry_context(agents_root, [])
    report = nova_skills.execution_coverage_report(root, agents_root, selected,
        function_states=states, available_entries=entries)
    by_id = {task['id']: task for task in tasks}
    # 开发快照未做发行投影，沿用发行器的功能族关联和包内函数双重约束。
    development_packages = {}
    if _development_checkout(root, agents_root):
        for family in cov.get('features', []):
            name = _SPECIALTIES.get(family.get('id'))
            if name:
                for task_id in family.get('taskRefs', []):
                    if task_id in by_id:
                        development_packages.setdefault(task_id, []).append(name)
    package_state = {}
    for row in report['items']:
        task = by_id[row['id']]
        applicable = any(states.get(key) != 'not_applicable' for key in task.get('functions', []))
        row['applicability'] = 'applicable' if applicable else 'not_applicable'
        if pending_sources.intersection(task.get('functions', [])):
            row['applicability'] = 'unresolved'
        candidates = task.get('packageCandidates', [])
        if isinstance(candidates, list) and row['id'] in development_packages:
            candidates = candidates + [name for name in development_packages[row['id']] if name not in candidates
                and any(key.startswith('UPMPackages/' + name + '/') for key in task.get('functions', []))]
        if candidates and isinstance(candidates, list):
            packages = []
            for package in candidates:
                if not isinstance(package, str) or not nova_skills.NAVIGATION_PACKAGE.fullmatch(package):
                    continue
                if package not in package_state:
                    package_state[package] = _package_navigation(root, package)
                packages.append(package_state[package])
            row['packages'] = packages
            if not applicable:
                # 快照可能只保留未导入的 Sample。独立包仍可提供实际入口，文档可达仅证明可继续查阅。
                outcomes = {package['status'] for package in packages}
                if 'resolved' in outcomes or 'missing_index' in outcomes:
                    row['applicability'] = 'applicable'
                    row['sourceStatus'] = 'unknown' if 'resolved' in outcomes else 'unavailable'
                elif 'unresolved' in outcomes:
                    row['applicability'], row['sourceStatus'] = 'unresolved', 'unavailable'
                else:
                    row['sourceStatus'] = 'not_applicable'
        if row['applicability'] == 'not_applicable' and row['validation']['status'] != 'invalid':
            row['validation']['status'] = 'not_applicable'
    return report


def _contains_query(node: dict, query: str | None) -> bool:
    """导航筛选只匹配当前记录，不展开全部函数和源码。"""
    return not query or query.casefold() in json.dumps(node, ensure_ascii=False).casefold()

def _feature_catalog(coverage: dict) -> list[dict]:
    """Framework 签名包省略独立实现时，从已有任务映射恢复功能族查询入口。"""
    families = [dict(family, package=_SPECIALTIES[family['id']]) if family['id'] in _SPECIALTIES else family
                for family in coverage.get('features', [])]
    known_ids = {family['id'] for family in families}
    navigation = {}
    for task in coverage.get('userTasks', []):
        for package in task.get('packageCandidates', []):
            if not isinstance(package, str) or not nova_skills.NAVIGATION_PACKAGE.fullmatch(package):
                continue
            family_id = 'package.' + package.removeprefix(nova_skills.FRAMEWORK_PACKAGE_NAME + '.')
            if family_id in known_ids:
                continue
            family = navigation.setdefault(family_id, {'id': family_id, 'package': package,
                'skills': [], 'taskScope': 'consumer', 'taskRefs': []})
            family['taskRefs'].append(task['id'])
            if task['skill'] not in family['skills']:
                family['skills'].append(task['skill'])
    return families + sorted(navigation.values(), key=lambda family: family['id'])

def _feature_navigation(root: Path, family: dict, *, topic_detail: str | None = None) -> dict:
    """仅为当前命中页的包导航核对本机实际包根及文档。"""
    if 'package' not in family:
        return family
    if family['package'] in _SPECIALTIES.values():
        package = _specialty_navigation(root, family['package'], topic_detail=topic_detail)
        # 开发快照可能仍有上版的包路径，不能在卸载或换源后把它作为当前入口返回。
        family = {key: value for key, value in family.items() if key not in ('sources', 'semanticInputs', 'navigationInputs')}
    else:
        package = _package_navigation(root, family['package'])
    return dict(family, packages=[package], docs=[package['index']] if 'index' in package else [])


def _scope_navigation(root: Path, agents_root: Path, coverage: dict, rows: list[dict]) -> list[dict]:
    """功能、函数与任务共用已选入口范围。公开技术索引可查，不能由静态功能族重新推荐已停用操作。"""
    if not rows:
        return rows
    scope = nova_issues_agent.prompt_framework_scope(root, agents_root.parent)
    references = {ref for row in rows for ref in row.get('taskRefs', [])}
    targets = {task['id']: task['skill'] for task in coverage.get('userTasks', []) if task['id'] in references}
    skills = {skill for row in rows for skill in row.get('skills', [])} | set(targets.values())
    if scope is None:
        missing = nova_issues_agent.unavailable_legacy_entries(root, agents_root.parent, skills)
        if not missing:
            return rows
        valid = skills - missing
    else:
        valid = {skill for skill in skills if skill in scope and
                 nova_issues_agent.prompt_entry_valid(root, agents_root.parent, scope, skill)}
    filtered = []
    for row in rows:
        if scope is None and not (missing.intersection(row.get('skills', [])) or
                                  any(targets.get(ref) in missing for ref in row.get('taskRefs', []))):
            filtered.append(row)
            continue
        item = dict(row, skills=[skill for skill in row.get('skills', []) if skill in valid])
        if 'taskRefs' in row:
            item['taskRefs'] = [ref for ref in row['taskRefs'] if targets.get(ref) in valid]
        # 功能族的静态适配器没有逐项授权信息。选择模式下按当前任务再查对应的实时入口。
        item.pop('adapters', None)
        filtered.append(item)
    return filtered

def _related_tasks(tasks: list[dict], query: str) -> list[dict]:
    """完整词句未命中时按业务目标的中文字对及英文词给候选排序，单个通用字不足以匹配。"""
    def terms(value: str) -> set[str]:
        """连续中文按相邻字对取词，标识符取整词，不跨标点拼接。"""
        result = set(re.findall(r'[a-z0-9]+', value.casefold()))
        for run in re.findall(r'[\u3400-\u9fff]+', value):
            result.update(run[i:i + 2] for i in range(len(run) - 1))
        return result

    asked = terms(query)
    if not asked:
        return []
    scored = []
    for task in tasks:
        overlap = len(asked & terms(task['goal'] + ' ' + task['id']))
        if overlap >= 2 and overlap * 2 >= len(asked):
            scored.append((overlap, task))
    return [task for _, task in sorted(scored, key=lambda match: -match[0])]


def _config_tasks(tasks: list[dict], query: str) -> list[dict] | None:
    """项目配置入口与线上物料导航。仅选择当前范围内的候选，不代表读取或写入授权。"""
    prefix = 'project.config.materials.'
    available = {task['id']: task for task in tasks if task['id'].startswith('project.config.')}
    if not available or query in available:
        return None
    phrase = re.sub(r'\s+', '', query.casefold())
    if phrase in {'项目配置', '项目配置入口', '配置项目', '配置configmaster'}:
        order = ('project.config.panels', prefix + 'preview', 'project.config.coordinate', 'project.config.runtime.export')
        return [available[key] for key in order if key in available]
    if re.search(r'运行时|游戏内|远端应用配置|nova\.config|appcustomconfig|gm配置|luban|配表|手动填写|导出运行配置|美术物料|买量物料|宣传物料|投放物料', phrase):
        return []
    if not re.search(r'物料|同步双服|(?:线上|运营|后台|双服)(?:后台|已发布的?|最新的?|的)?配置'
                     r'|(?:广告位|sdk参数|支付商品).*configmaster|同步广告位[、,，]sdk参数[、,，]支付商品', phrase):
        return None
    if re.search(r'(?:不要|禁止|不用|无需|不允许|不需要|不)(?:自动|直接)?(?:联网|请求|拉|获取|访问|读)|不从(?:线上|运营|后台)', phrase):
        return []
    preview = re.search(r'只看|仅看|对比|差异|比较|预览|不(?:要|用|能|得)?(?:直接|自动)?(?:保存|写|改)|仅查询|先看', phrase)
    limited = re.search(r'(?:只|仅)(?:想|需要)?(?:同步|导入|更新)|单服|单个模块', phrase)
    if not preview and re.search(r'(?:不要|不用|无需|禁止|不需要|不)(?:直接|自动)?(?:导入|同步)', phrase):
        return []
    apply = re.search(r'导入|同步|填入|写入|应用到|更新到|(?:拉|获取).*到configmaster', phrase)
    key = prefix + ('import' if apply and not (preview or limited) else 'preview')
    return [available[key]] if key in available else []


def _task_summary(row: dict) -> dict:
    """保留任务执行边界与本次验收要求，省去重复的完整契约。"""
    result = {key: row[key] for key in ('id', 'goal', 'skill', 'sourceStatus', 'semanticReview',
        'entryStatus', 'executionStatus', 'mode', 'applicability', 'liveAvailability', 'gaps', 'packages') if key in row}
    result['validation'] = _validation_summary(row['validation'])
    return result


def _project_tasks(root, agents_root, tasks):
    """分页与直接查阅共用提交提示的工程范围。独立制作包不回落到旧版查阅任务。"""
    def studio(skill):
        return skill.startswith(nova_issues_agent.GAME_PREFIX) or skill == 'nova-project-development'

    scope = nova_issues_agent.prompt_framework_scope(root, agents_root.parent)
    if scope is not None:
        enabled = {skill for skill in {task['skill'] for task in tasks}
                   if not studio(skill) and nova_issues_agent.prompt_entry_valid(root, agents_root.parent, scope, skill)}
        return [task for task in tasks if task['skill'] in enabled]
    missing = nova_issues_agent.unavailable_legacy_entries(root, agents_root.parent, {task['skill'] for task in tasks})
    if missing:
        tasks = [task for task in tasks if task['skill'] not in missing]
    if not any(studio(task['skill']) for task in tasks):
        return tasks
    visible = nova_issues_agent.studio_project_entries(root, agents_root.parent)
    if visible is None:
        return tasks
    return [task for task in tasks if not studio(task['skill']) or task['skill'] in visible]


def inventory(root: Path, agents_root: Path | None, kind: str, feature: str | None,
              query: str | None, limit: int, offset: int, detail: str = 'summary') -> dict:
    """先筛选分页再读命中来源；查询一个函数不遍历全索引、Docs 或契约。"""
    root, agents_root, cov, index = _context(root, agents_root)
    query_status = 'matched'
    errors = []
    with index:
        if kind in {'features', 'tasks'}:
            families = _feature_catalog(cov)
            candidates = families if kind == 'features' else cov.get('userTasks', [])
            family = next((x for x in families if x['id'] == feature or (feature and x.get('package') == feature)), {})
            scoped = candidates
            if feature:
                if kind == 'features':
                    scoped = [family] if family else []
                else:
                    scoped = [task for task in candidates if task['id'] in family.get('taskRefs', [])]
            if kind == 'tasks':
                active = _project_tasks(root, agents_root, scoped)
                # 精确查询已停用任务时，不能把相似任务或另一写入入口当作替代。
                if query and any(row['id'] == query for row in scoped) and not any(row['id'] == query for row in active):
                    active = []
                scoped = active
            candidates = [x for x in scoped if _contains_query(x, query)]
            studio = {}
            if kind == 'tasks' and query:
                config = _config_tasks(scoped, query)
                if config is not None:
                    # 防止否定或运行时请求通过模糊匹配又选中设计态写入。
                    scoped = [x for x in scoped if not x['id'].startswith('project.config.materials.')]
                    candidates = config or [x for x in candidates if x in scoped]
                    if config:
                        query_status = 'related'
                # 保留精确任务 ID 和普通工程匹配。制作原名优先于 adopt 等片段在无关管理项中的命中。
                if any(item['skill'].startswith(nova_issues_agent.GAME_PREFIX) for item in scoped):
                    for skill, method in nova_issues_agent.studio_candidates(agents_root, query, lookup=True):
                        studio.setdefault(skill, []).append(method)
                specific = {x['skill']: x for x in scoped if x['skill'] in studio}
                if specific and not any(x['id'] == query for x in candidates):
                    candidates = [specific[s] for s in studio if s in specific] + [
                        x for x in candidates if not x['skill'].startswith(nova_issues_agent.GAME_PREFIX)]
                    query_status = 'related'
            if kind == 'tasks' and query and not candidates:
                candidates = _related_tasks(scoped, query)
                query_status = 'related' if candidates else 'no_match'
            elif query and not candidates:
                query_status = 'no_match'
            page = candidates[offset:offset + limit]
            if kind == 'tasks':
                if page:
                    report = _task_report(root, agents_root, cov, index, page)
                    errors = report['errors']
                    page = [_task_summary(x) for x in report['items']] if detail == 'summary' else report['items']
                    for item in page:
                        if item['skill'] in studio:
                            item['workflowCandidates'] = studio[item['skill']]
            else:
                page = _scope_navigation(root, agents_root, cov, [_feature_navigation(root, item) for item in page])
                if detail == 'summary':
                    page = [{k: x[k] for k in ('id', 'docs', 'skills', 'taskScope', 'taskRefs', 'limitations',
                                                 'packages') if k in x} for x in page]
            more = offset + limit < len(candidates)
        else:
            # 多取一条用于分页，避免为了 total 扫描所有来源文件。
            row_kind = 'function' if kind == 'entries' else kind
            page = index.rows(row_kind, query=query, feature=feature, limit=limit + 1, offset=offset)
            more, page = len(page) > limit, page[:limit]
            states = {}
            output = []
            for node in page:
                if node['source'] not in states:
                    states[node['source']] = _source_state(root, agents_root, node)
                output.append(_navigation(dict(node, sourceStatus=states[node['source']]), cov))
            page = _scope_navigation(root, agents_root, cov, output)
        result = {'status': 'success', 'kind': kind, 'items': page, 'offset': offset,
                'nextOffset': offset + limit if more else None, 'detail': detail,
                'note': '导航和静态声明不证明运行通过；执行仍须当前 Skill 与 live Action 契约'}
        if errors:
            result.update(status='blocked', errors=errors)
        if query and kind in {'tasks', 'features'}:
            result['queryStatus'] = query_status
            if query_status == 'no_match':
                result['hint'] = '本次搜索没有匹配项。可缩短为领域词、按准确包名或任务 ID 查询，再核对当前包文档。'
            elif query_status == 'related':
                result['hint'] = '以下为可能相关的任务。请核对目标、当前包与任务合同后再选择。'
        return result


def describe(root: Path, agents_root: Path | None, key: str, detail: str = 'summary') -> dict:
    """精确查包时无需打开符号库。函数正文仍要求文件与 span 指纹均匹配。"""
    root, agents_root, cov = _configuration(root, agents_root)
    family = next((x for x in _feature_catalog(cov) if x['id'] == key or x.get('package') == key), None)
    if family and family.get('package') in _SPECIALTIES.values():
        scoped = _scope_navigation(root, agents_root, cov, [family])[0]
        allow = 'nova-project-onboard-sdk-kit' in scoped.get('skills', [])
        entry = _feature_navigation(root, scoped, topic_detail=detail if allow else None)
        if _scope_navigation(root, agents_root, cov, [family])[0] != scoped:
            return {'status': 'blocked', 'errors': ['查询期间项目职责发生变化，请重新核对入口']}
        return {'status': 'success', 'feature': entry,
                'semanticAuthority': 'source-xml-docs-contract', 'semanticReview': 'not-performed'}
    with nova_api_index.open_index(root, agents_root) as index:
        if family:
            return {'status': 'success', 'feature': _scope_navigation(root, agents_root, cov, [_feature_navigation(root, family)])[0],
                    'semanticAuthority': 'source-xml-docs-contract', 'semanticReview': 'not-performed'}
        task = next((x for x in cov.get('userTasks', []) if x['id'] == key), None)
        if task:
            if not _project_tasks(root, agents_root, [task]):
                return {'status': 'blocked', 'taskId': key, 'errors': ['本项目未核实该任务入口，请在 PlugPals 核对职责和同步状态']}
            report = _task_report(root, agents_root, cov, index, [task])
            if not report['items']:
                return {'status': 'blocked', 'taskId': key, 'errors': report['errors']}
            return {'status': 'success' if not report['errors'] else 'blocked',
                    'task': _task_summary(report['items'][0]) if detail == 'summary' else report['items'][0],
                    'errors': report['errors']}
        node = index.get_function(key)
        if node is None:
            matches = index.find_functions(key, limit=21)
            if len(matches) != 1:
                return {'status': 'ambiguous' if matches else 'not_found', 'key': key,
                        'candidates': [x['id'] for x in matches[:20]]}
            node = matches[0]
        state = _source_state(root, agents_root, node)
        navigation = _navigation(dict(node, sourceStatus=state), cov)
        result = {'status': 'success' if state == 'current' else state,
                  'function': _scope_navigation(root, agents_root, cov, [navigation])[0], 'sourceBody': None,
                  'execution': 'use current Skill; Action requires live describe/plan/execute/verify'}
        if state != 'current':
            result['message'] = ('当前位置不可沿用；开发仓显式重建索引，消费项目核对实际已安装包；'
                                 '指纹变化不产生历史审查续签任务')
        elif detail == 'full':
            path = _source_path(root, agents_root, node['source'])
            result['sourceBody'] = _function_body(path, node)
            # XML 注释留在源码唯一真源，按命中函数附近读取，不复制进永久快照。
            lines = path.read_text(encoding='utf-8-sig').splitlines()
            start = node['line'] - 1
            while start > 0 and (lines[start - 1].lstrip().startswith('///') or
                                  lines[start - 1].lstrip().startswith('[')):
                start -= 1
            result['sourceDocumentation'] = '\n'.join(lines[start:node['line'] - 1])
        return result


class _CheckSnapshot:
    """显式重建检查的内存视图，不建立可遗留的 SQLite 或工程快照。"""

    def __init__(self, data: dict):
        """只接收已经过便携格式校验的临时快照。"""
        self.data = data
        self.counts = {key: data['manifest'][key] for key in
                       ('functions', 'fields', 'sourceFiles', 'capabilityInputs')}

    def all_rows(self, kind: str) -> list[dict]:
        """完整检查显式读取当前类别的声明。"""
        return self.data[{'function': 'functions', 'field': 'fields', 'file': 'files', 'input': 'inputs'}[kind]]

    def __enter__(self):
        """与只读缓存视图使用同一检查路径。"""
        return self

    def __exit__(self, *_):
        """本视图不持有文件句柄，临时文件由构建范围负责清理。"""
        return None


def _studio_table_fits(source: Path, budget: int) -> bool:
    """同一份表在 LF 和 CRLF 检出时都必须能由已安装的钩子完整读取。"""
    if source.stat().st_size > budget:
        return False
    raw = source.read_bytes()
    return len(raw) + raw.count(b'\n') - raw.count(b'\r\n') <= budget


def _studio_intent_errors(agents_root: Path, skill_ids: set[str], tasks: list[dict]) -> list[str]:
    """分发前核对手册、只读入口和提示词表。历史包没有分领域入口时沿用原检查。"""
    prefix = nova_issues_agent.GAME_PREFIX
    skills = {s for s in skill_ids if s.startswith(prefix)}
    if not skills:
        return []
    base = agents_root / 'Skills'
    ref = base / 'nova-project-development/references'
    try:
        # 以实际提示脚本能读到的目录为准，避免打包检查通过、所有候选和选用归属却同时消失。
        source = agents_root / nova_issues_agent.STUDIO_INTENTS
        budget = nova_issues_agent.STUDIO_INTENT_BYTES
        if source.is_symlink() or not source.resolve().is_relative_to(agents_root.resolve()):
            return ['制作提示词表不能指向其他目录']
        if not _studio_table_fits(source, budget):
            return [f'制作提示词表按当前或 Windows 换行计算超过 {budget} 字节上限']
        rules = _read(source)
        if not isinstance(rules, dict) or {prefix + key for key in rules} != skills:
            return ['制作提示分组与已登记入口不一致']
        guide = (ref / 'studio-workflows.md').read_text(encoding='utf-8').split('## 旧名称与来源')[0]
        names = re.findall(r'^\| `([a-z][a-z0-9-]*)` \|', guide, re.M)
        owned = []
        errors = []
        operations = nova_issues_agent.studio_document_operations(agents_root)
        if not operations:
            errors.append('制作入口的资料操作词表缺失、超限、格式无效或指向其他目录')
        elif not _studio_table_fits(agents_root / nova_issues_agent.STUDIO_OPERATIONS,
                                    nova_issues_agent.STUDIO_OPERATIONS_BYTES):
            errors.append('制作入口的资料操作词表按 Windows 换行计算超过字节上限')
        for group, rows in rules.items():
            skill = prefix + group
            modes = [t['execution']['mode'] for t in tasks if t['skill'] == skill]
            text = (base / skill / 'SKILL.md').read_text(encoding='utf-8')
            if modes != ['read-only'] or not isinstance(rows, dict) or not rows:
                errors.append('制作入口须有唯一只读任务及非空方法表：' + skill)
                continue
            if set(rows) != {name for name in names if f'`{name}`' in text}:
                errors.append('制作方法与入口说明不一致：' + skill)
            owned.extend(rows)
            for name, cues in rows.items():
                if (not isinstance(cues, list) or (not cues) != (name in nova_issues_agent.STUDIO_MANUAL)
                        or any(not isinstance(c, list) or not 1 <= len(c) <= 3 or
                               not all(isinstance(field, str) and all(t.strip() for t in field.split('|'))
                                       for field in c) for c in cues)):
                    errors.append('制作提示词格式或仅限点名规则错误：' + name)
        if sorted(owned) != sorted(names):
            errors.append('每项正式工作流必须恰好归属一个入口')
        for name, *_ in (*operations.get('outcomes', []), *operations.get('decisions', [])):
            if name not in owned or name in nova_issues_agent.STUDIO_MANUAL:
                errors.append('交付条件只能指向当前可自然选用的制作方法：' + name)
        return errors
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return ['无法核对制作提示入口：' + str(exc)]


def check(root: Path, agents_root: Path | None = None, *, _snapshot_data: dict | None = None) -> dict:
    """显式全量检查导航、源码/输入指纹和执行契约；不颁发人工语义或运行已审状态。"""
    if _snapshot_data is None:
        root, agents_root, cov, index = _context(root, agents_root)
    else:
        root, agents_root, cov = _configuration(root, agents_root)
        index = _CheckSnapshot(_snapshot_data)
    errors, warnings = [], []
    with index:
        functions, files = index.all_rows('function'), index.all_rows('file')
        fields, inputs = index.all_rows('field'), index.all_rows('input')
        if cov.get('schemaVersion') != 2:
            errors.append('coverage schemaVersion 必须为 2')
        forbidden = {'reviewFiles', 'inputReviewFiles', 'reviewPolicy', 'reviewResolution'} & set(cov)
        if forbidden:
            errors.append('coverage 仍引用已退出的人工知识账本：' + ','.join(sorted(forbidden)))
        families = cov.get('features', [])
        family_ids = {x['id'] for x in families}
        if len(family_ids) != len(families):
            errors.append('功能族 ID 重复')
        known = {x['source']: x for x in files}
        freshness = {source: _source_state(root, agents_root, node) for source, node in known.items()}
        for kind, records in (('源码', files), ('能力输入', inputs)):
            for node in records:
                state = freshness.get(node['source']) if kind == '源码' else _source_state(root, agents_root, node)
                if state in {'stale', 'unavailable'}:
                    errors.append(kind + '索引需刷新：' + node['source'])
        for node in functions + fields:
            if node.get('family') not in family_ids:
                errors.append('声明缺功能族：' + str(node.get('id', node.get('source'))))
            if node.get('sourceFileHash') != known.get(node['source'], {}).get('sourceHash'):
                errors.append('声明与文件指纹不一致：' + node['source'])
            # 只有 current 来源才可按 span 验证，陈旧偏移不得用来提取代码。
            if 'id' in node and freshness.get(node['source']) == 'current':
                try:
                    _function_body(_source_path(root, agents_root, node['source']), node)
                except ValueError as error:
                    errors.append(str(error))
            for reference in node.get('docRefs', []):
                path = reference['path']
                if _source_path(root, agents_root, path) is None and _installed_source(root, path, agents_root):
                    errors.append('声明文档不可达：' + path)
        catalog = nova_skills.load_catalog(agents_root)
        skill_ids = {x['id'] for x in catalog['skills']}
        errors.extend(_studio_intent_errors(agents_root, skill_ids, cov.get('userTasks', [])))
        entries = _entry_context(agents_root, functions)
        mapped_skills = set()
        for family in families:
            for name in ('docs', 'skills', 'limitations'):
                # 仅由根开发 Skill 提供的能力沿 developerReferences 校验，无消费 Catalog 入口。
                developer_only = name == 'skills' and family.get('taskScope') == 'developer' and family.get('developerReferences')
                if not isinstance(family.get(name), list) or (not family[name] and not developer_only):
                    errors.append('功能族缺 ' + name + '：' + family['id'])
            for path in family.get('docs', []):
                if _source_path(root, agents_root, path) is None and _installed_source(root, path, agents_root):
                    errors.append('功能族文档不可达：' + path)
            for skill in family.get('skills', []):
                mapped_skills.add(skill)
                if skill not in skill_ids:
                    errors.append('功能族未知 Skill：' + skill)
            errors.extend(family['id'] + ':' + issue for issue in
                _navigation_adapter_errors(family.get('adapters'), entries, family.get('skills', [])))
        if skill_ids - mapped_skills:
            errors.append('Skill 无功能归属：' + ','.join(sorted(skill_ids - mapped_skills)))
        if _development_checkout(root, agents_root):
            from nova_function_index import source_files, input_files
            for label, actual, indexed in (
                ('源码', source_files(root), set(known)),
                ('输入', input_files(root), {x['source'] for x in inputs})):
                current = {p.relative_to(root).as_posix() for p in actual}
                if current - indexed:
                    errors.append('新增' + label + '未索引：' + ','.join(sorted(current - indexed)))
                if indexed - current:
                    errors.append('已删除' + label + '仍在索引：' + ','.join(sorted(indexed - current)))
        errors.extend(nova_skills.validate_agents_root(agents_root))
        states = {node['id']: freshness.get(node['source'], 'unavailable') for node in functions}
        # 未分发的扩展/开发来源可明确不适用；Framework 自身缺函数仍是错误。
        for task in cov.get('userTasks', []):
            for key in task.get('functions', []):
                if key not in states and not _installed_source(root, key.split('#', 1)[0], agents_root):
                    states[key] = 'not_applicable'
        execution = nova_skills.execution_coverage_report(root, agents_root, cov,
            function_states=states, available_entries=entries)
        errors.extend(execution['errors'])
        warnings.extend(execution['warnings'])
        return {'valid': not errors, 'errors': errors, 'warnings': warnings,
                'summary': dict(index.counts, featureFamilies=len(families), skills=len(skill_ids),
                    semanticAuthority='source-xml-docs-contract', semanticReview='not-performed',
                    executionCoverage=execution['summary']), 'executionCoverage': execution['items']}


def check_rebuilt(root: Path, agents_root: Path | None = None) -> dict:
    """开发/发布显式从当前源检查，首次 Git 检出无需先保存 Library 索引。"""
    import tempfile
    from nova_function_index import build_index
    root, agents_root, coverage = _configuration(root, agents_root)
    if not _development_checkout(root, agents_root):
        raise ValueError('check --rebuild 仅供框架开发仓；消费项目读取已安装便携索引')
    parsed = build_index(root)
    if parsed.get('parseIssues'):
        raise ValueError('AST 解析存在问题，未执行后续发布检查：' + str(parsed['parseIssues']))
    with tempfile.TemporaryDirectory(prefix='nova-navigation-check-') as directory:
        snapshot = Path(directory)/'api-index.jsonl'
        nova_api_index.write_snapshot(parsed, snapshot, coverage,
            docs_resolver=lambda record: nova_api_index.resolve_doc_refs(record, root, coverage))
        data = nova_api_index.read_snapshot(snapshot)
    # 私有完整 AST 不进入缓存；这里只把已校验的结构白名单用于当前全量检查。
    del parsed
    return check(root, agents_root, _snapshot_data=data)


def main(argv=None) -> int:
    """固定查询入口；index 只写派生缓存，不执行目标函数。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path.cwd())
    parser.add_argument('--agents-root', type=Path)
    sub = parser.add_subparsers(dest='command', required=True)
    inv = sub.add_parser('inventory')
    inv.add_argument('--kind', choices=['functions', 'fields', 'files', 'inputs', 'entries', 'features', 'tasks'], default='features')
    inv.add_argument('--feature'); inv.add_argument('--query')
    inv.add_argument('--limit', type=int, default=25); inv.add_argument('--offset', type=int, default=0)
    desc = sub.add_parser('describe'); desc.add_argument('key')
    chk = sub.add_parser('check')
    chk.add_argument('--rebuild', action='store_true', help='开发/发布显式解析当前源，仅使用自动清理的临时快照')
    impact = sub.add_parser('package-impact', help='只读核对已解析 Nova 仓库包及锁文件中的直接依赖关系')
    impact.add_argument('package')
    build = sub.add_parser('index')
    for command in (inv, desc):
        command.add_argument('--detail', choices=['summary', 'full'], default='summary')
    for command in (inv, desc, chk, build, impact):
        command.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    try:
        if args.command == 'package-impact':
            result = package_impact(args.root, args.package)
            print(json.dumps(result, ensure_ascii=False))
            return 0 if result['status'] == 'success' else 1
        if args.command == 'index':
            from nova_function_index import build_navigation
            result = build_navigation(args.root.resolve())
        elif args.command == 'check':
            result = check_rebuilt(args.root, args.agents_root) if args.rebuild else check(args.root, args.agents_root)
        elif args.command == 'describe':
            result = describe(args.root, args.agents_root, args.key, args.detail)
        else:
            if not 1 <= args.limit <= 200 or args.offset < 0:
                raise ValueError('分页 limit 需 1..200，offset >= 0')
            result = inventory(args.root, args.agents_root, args.kind, args.feature, args.query,
                               args.limit, args.offset, args.detail)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 1 if result.get('valid') is False else 0
    except (ValueError, KeyError, TypeError, OSError, RuntimeError, subprocess.CalledProcessError,
            nova_skills.NovaSkillsError) as error:
        print(json.dumps({'valid': False, 'errors': [str(error)], 'warnings': [], 'summary': {}}, ensure_ascii=False))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
