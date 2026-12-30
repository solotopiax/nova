"""验证按需定位、消费来源边界及当前契约，不依赖人工知识账本或 Unity。"""
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))
import nova_api_index as api
import nova_capabilities as cap
import test_nova_skills as skill_fixtures


class PackageImpactTests(unittest.TestCase):
    """从消费项目的实际文件调用只读入口，不需要编辑器或个人配置。"""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.name = "com.solotopia.nova.framework.kit.network.gamelogin"
        self.owner = "com.solotopia.nova.framework.sdk.datamaster.abtest"
        self.child = "com.solotopia.nova.framework"
        self.registry = "https://registry.example.invalid"
        self.folder = self.root / "Library/PackageCache" / (self.name + "@0.2.2")
        self.manifest = dict(scopedRegistries=[dict(url=self.registry, scopes=["com.solotopia"])],
                             dependencies={self.name:"0.2.2", self.owner:"0.1.9", self.child:"0.7.37"})
        self.metadata = dict(name=self.name, version="0.2.2", dependencies={self.child:"0.7.9"})
        self.lock = {n:dict(source="registry", version=v, depth=0, url=self.registry, dependencies={})
                     for n, v in self.manifest["dependencies"].items()}
        self.lock[self.owner]["dependencies"] = {self.name:"0.1.18"}
        self.lock[self.name]["dependencies"] = self.metadata["dependencies"].copy()
        self.flush()

    def flush(self):
        for path, data in ((self.root/"Packages/manifest.json", self.manifest),
                           (self.root/"Packages/packages-lock.json", dict(dependencies=self.lock)),
                           (self.folder/"package.json", self.metadata)):
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_text(json.dumps(data), encoding="utf-8")

    def query(self, expect="success", name=None):
        def files():
            return {p.relative_to(self.root):p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        before = files()
        stream = io.StringIO()
        with redirect_stdout(stream):
            exit_code = cap.main(["--root", str(self.root), "package-impact", name or self.name])
        self.assertEqual(files(), before)
        report = json.loads(stream.getvalue())
        self.assertNotIn("example.invalid", stream.getvalue())
        self.assertNotIn(str(self.root), stream.getvalue())
        self.assertEqual(expect, report["status"], report)
        self.assertEqual(0 if expect=="success" else 1, exit_code)
        if expect != "success":
            self.assertNotIn("requiredBy", report)
            self.assertNotIn("dependencies", report)
            self.assertTrue(report["reason"])
        return report

    def test_direct_and_reverse_are_separate_from_uninstall(self):
        docs = self.folder/"Nova/DOCS"
        docs.mkdir(parents=True)
        (docs/"INDEX.md").write_text("# SDK", encoding="utf-8")
        row = self.query()
        self.assertEqual([self.owner], row["requiredBy"])
        self.assertEqual({self.child:{"requested":"0.7.9","locked":"0.7.37"}}, row["dependencies"])
        self.assertEqual("Nova/DOCS/INDEX.md", row["index"])
        self.assertEqual("disk-only", row["evidence"])
        self.assertEqual(["0.2.2"]*3, [row[k] for k in ("declared","locked","installed")])
        self.assertNotIn("canUninstall", row)

    def test_empty_reverse_and_no_index(self):
        self.lock[self.owner]["dependencies"] = {}
        self.flush()
        row = self.query()
        self.assertEqual([], row["requiredBy"])
        self.assertIsNone(row["index"])

    def test_missing_or_unbound_lock(self):
        del self.manifest["dependencies"][self.name]
        self.flush()
        self.query("partial")
        del self.lock[self.name]
        del self.lock[self.owner]["dependencies"][self.name]
        self.flush()
        self.query("not_applicable")

    def test_incomplete_graph_does_not_look_empty(self):
        del self.lock[self.owner]["dependencies"]
        self.flush()
        self.query("partial")

    def test_wrong_target_or_ambiguous_cache(self):
        self.query("blocked", "../outside")
        self.query("blocked", "com.solotopia.nova.*")
        shutil.copytree(self.folder, self.folder.with_name(self.name+"@other"))
        self.query("partial")

    def test_metadata_and_lock_disagree(self):
        self.metadata["dependencies"][self.child]="0.7.8"
        self.flush()
        self.query("partial")

    def test_unconfirmed_source_is_not_printed_or_followed(self):
        self.lock[self.name]["source"]="local"
        self.lock[self.name]["version"]=self.manifest["dependencies"][self.name]="file:../../example.invalid"
        self.flush()
        self.query("partial")

    def test_shadow_registry_is_rejected(self):
        self.manifest["scopedRegistries"].append(dict(url="https://another.example.invalid", scopes=[self.name]))
        self.flush()
        self.query("partial")

    def test_missing_child_is_not_treated_as_a_resolved_version(self):
        del self.lock[self.child]
        self.flush()
        self.query("partial")

    def test_duplicate_field_is_not_silently_overwritten(self):
        f=self.root/"Packages/packages-lock.json"
        f.write_text('{"dependencies":{},'+f.read_text(encoding="utf-8")[1:],encoding="utf-8")
        self.query("partial")

    def test_change_during_read(self):
        read = cap.nova_skills._selection_bytes
        seen = False
        def swap(root, path, **options):
            nonlocal seen
            raw = read(root, path, **options)
            if path.name != "packages-lock.json":
                return raw
            if not seen:
                seen = True
                return raw
            self.lock[self.owner]["dependencies"]={}
            return json.dumps(dict(dependencies=self.lock)).encode()
        with patch.object(cap.nova_skills, "_selection_bytes", side_effect=swap):
            self.query("partial")

    def test_two_indexes_cannot_be_arbitrarily_chosen(self):
        for kind in ("Doc","Docs"):
            doc = self.folder/"Nova"/kind
            doc.mkdir(parents=True)
            (doc/"INDEX.md").write_text("# Docs",encoding="utf-8")
        self.query("partial")


class StudioRuleBudgetTests(unittest.TestCase):
    def test_release_check_uses_the_same_limit_as_the_callback(self):
        """刚好在边界的合法表能读，超出一个字节时不能继续准备没有候选的包。"""
        with tempfile.TemporaryDirectory() as temporary:
            agents = Path(temporary).resolve()
            reader = cap.nova_issues_agent
            source = agents / reader.STUDIO_INTENTS
            source.parent.mkdir(parents=True)
            group = 'qa-testing'
            skill = reader.GAME_PREFIX + group
            entry = agents / 'Skills' / skill / 'SKILL.md'
            entry.parent.mkdir(parents=True)
            entry.write_text('`qa-plan`', encoding='utf-8')
            source.with_name('studio-workflows.md').write_text('| `qa-plan` | 计划 |', encoding='utf-8')
            operations = agents / reader.STUDIO_OPERATIONS
            operations.write_text(json.dumps(dict(documentOnly=[['发我']], alsoProduce=[['写一份']])))
            row = json.dumps({group: {'qa-plan': [['测试计划']]}}).encode()
            source.write_bytes(row.ljust(reader.STUDIO_INTENT_BYTES))
            tasks = [dict(skill=skill, execution=dict(mode='read-only'))]
            self.assertFalse(cap._studio_intent_errors(agents, {skill}, tasks))
            self.assertEqual(reader.studio_candidates(agents, '测试计划'), [(skill, 'qa-plan')])
            # Mac 上仍可读取，但检出后新补的一个 CR 会使整张表失效。已有 CRLF 不得重复计数。
            source.write_bytes((row + b'\r\n\n').ljust(reader.STUDIO_INTENT_BYTES))
            self.assertTrue(reader.studio_candidates(agents, '测试计划'))
            self.assertIn('Windows', cap._studio_intent_errors(agents, {skill}, tasks)[0])
            source.write_bytes((row + b'\r\n\r\n').ljust(reader.STUDIO_INTENT_BYTES))
            self.assertFalse(cap._studio_intent_errors(agents, {skill}, tasks))
            source.write_bytes(source.read_bytes() + b' ')
            self.assertIn('字节上限', cap._studio_intent_errors(agents, {skill}, tasks)[0])
            self.assertFalse(reader.studio_candidates(agents, '测试计划'))
            source.write_bytes(row)
            rules = dict(documentOnly=[['发我']], alsoProduce=[['写一份']], existingResult=[['转存', '表格']],
                         outcomes=[['qa-plan', '签到', '每一步的预期']])
            sample = json.dumps(rules).encode()
            operations.write_bytes(sample.ljust(reader.STUDIO_OPERATIONS_BYTES))
            self.assertFalse(cap._studio_intent_errors(agents, {skill}, tasks))
            self.assertEqual(reader.studio_candidates(agents, '签到流程给出每一步的预期'), [(skill, 'qa-plan')])
            operations.write_bytes((sample + b'\n').ljust(reader.STUDIO_OPERATIONS_BYTES))
            self.assertTrue(reader.studio_document_operations(agents))
            self.assertIn('Windows', cap._studio_intent_errors(agents, {skill}, tasks)[0])
            operations.write_bytes(operations.read_bytes() + b' ')
            self.assertFalse(reader.studio_document_operations(agents))
            self.assertIn('资料操作词表', cap._studio_intent_errors(agents, {skill}, tasks)[0])
            # 字节预算和每组条数分别受限。不能在申报包里悄悄丢掉所有资料操作。
            for count in (64, 65):
                operations.write_text(json.dumps(dict(rules, documentOnly=[[str(i)] for i in range(count)])))
                self.assertEqual(bool(reader.studio_document_operations(agents)), count == 64)
                self.assertEqual(bool(cap._studio_intent_errors(agents, {skill}, tasks)), count == 65)
            for name in ('unknown-method', 'hotfix', '../qa-plan'):
                rules['outcomes'][0][0] = name
                operations.write_text(json.dumps(rules))
                self.assertTrue(cap._studio_intent_errors(agents, {skill}, tasks))
                self.assertFalse(reader.studio_candidates(agents, '签到流程给出每一步的预期'))
            # 新规则必须有两份依据和一个当前要求，且只能引用已登记的自然入口。
            del rules['outcomes']
            rules['decisions'] = [['qa-plan', '签到', '流程', '怎么测']]
            operations.write_text(json.dumps(rules))
            self.assertFalse(cap._studio_intent_errors(agents, {skill}, tasks))
            self.assertEqual(reader.studio_candidates(agents, '签到的完整流程怎么测'), [(skill, 'qa-plan')])
            for row in (['qa-plan', '签到', '怎么测'], ['hotfix', '签到', '流程', '怎么测'],
                        ['unknown-method', '签到', '流程', '怎么测'], ['qa-plan', '签到', '', '怎么测']):
                rules['decisions'] = [row]
                operations.write_text(json.dumps(rules))
                self.assertTrue(cap._studio_intent_errors(agents, {skill}, tasks))
                self.assertFalse(reader.studio_candidates(agents, '签到的完整流程怎么测'))
            operations.unlink()
            self.assertIn('资料操作词表', cap._studio_intent_errors(agents, {skill}, tasks)[0])
            self.assertEqual(reader.studio_candidates(agents, '测试计划'), [(skill, 'qa-plan')])


class MaterialProfileTests(unittest.TestCase):
    """用随包真源核对入口和权限，防止普通运行配置导出要求进入物料任务。"""

    def test_shipped_material_profiles_are_independent_of_runtime_export(self):
        agents = TOOLS.parent
        coverage = json.loads((agents / 'coverage.json').read_text(encoding='utf-8'))
        tasks = [task for task in coverage['userTasks'] if task['id'].startswith('project.config.materials.')]
        report = cap.nova_skills.execution_coverage_report(agents.parents[2], agents, dict(coverage, userTasks=tasks, features=[]))
        self.assertEqual([], report['errors'])
        self.assertEqual(2, len(report['items']))
        for row in report['items']:
            with self.subTest(task=row['id']):
                preview = row['id'].endswith('.preview')
                profile = row['resolvedProfile']
                self.assertEqual('materials-preview' if preview else 'materials-import', profile['id'])
                expected = {'projectRoot', 'configMaster'} | (set() if preview else {'previewId'})
                self.assertEqual(expected, {item['name'] for item in row['effectiveInputs']})
                self.assertEqual({'static', 'external' if preview else 'artifact'}, set(row['validation']['required']))
                effects = {'read', 'credential'} | (set() if preview else {'workspace-write', 'unity-write'})
                self.assertEqual(effects, set(row['effectiveEffects']))
                action = 'nova.project.config.' + ('preview' if preview else 'import') + '-materials'
                self.assertEqual([{'kind': 'agent-action', 'entry': action}], profile['actionAdapters'])
        for skill in ('router', 'development', 'check-readiness', 'onboard-sdk-kit'):
            text = (agents / 'Skills' / ('nova-project-' + skill) / 'SKILL.md').read_text(encoding='utf-8')
            self.assertIn('nova-project-configure-runtime/SKILL.md#线上物料', text)
        for skill in ('router', 'configure-runtime'):
            text = (agents / 'Skills' / ('nova-project-' + skill) / 'SKILL.md').read_text(encoding='utf-8')
            self.assertIn('https://t-nova-admin.ahameet.com/#/project/settings', text)
            self.assertIn('客户端令牌', text)


class CapabilityTests(unittest.TestCase):
    def setUp(self):
        """建立独立开发工程及真实白名单快照，测试后自动删除所有本地缓存。"""
        self.temp = tempfile.TemporaryDirectory(prefix='nova-capability-test-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.agents = self.root / 'Assets/Framework/Agents'
        fixture = skill_fixtures.NovaSkillsToolTests()
        fixture.agents_root = self.agents
        fixture._write_agents_root()
        self.rel = 'Assets/Framework/Scripts/Example.cs'
        self.source = self.root / self.rel
        self.source.parent.mkdir(parents=True)
        self.body = 'public void Run(int value = 3) { }'
        self.text = 'class Example {\n/// <summary>执行示例。</summary>\n' + self.body + '\n}\n'
        self.source.write_text(self.text, encoding='utf-8')
        self.doc = self.agents.parent / 'Docs/START_HERE.md'
        self.doc_rel = self.doc.relative_to(self.root).as_posix()
        self.node = {'id': self.rel + '#Example.Run(int)', 'source': self.rel, 'name': 'Run',
            'namespace': '', 'type': 'Example', 'signature': 'public void Run(int value = 3)',
            'line': 3, 'endLine': 3, 'startChar': self.text.index(self.body),
            'endChar': self.text.index(self.body) + len(self.body), 'kind': 'method_declaration',
            'hasBody': True, 'visibility': 'public', 'family': 'example',
            'sourceHash': hashlib.sha256(self.body.encode()).hexdigest(),
            'sourceFileHash': hashlib.sha256(self.source.read_bytes()).hexdigest(),
            'parameters': [{'name': 'value', 'type': 'int', 'default': '3', 'modifiers': []}],
            'returns': 'void', 'attributes': []}
        self.sources = {'functions': [self.node], 'fields': [], 'files': [
            {'source': self.rel, 'sourceHash': self.node['sourceFileHash'], 'family': 'example'}],
            'inputs': [{'source': self.doc_rel, 'sourceHash': hashlib.sha256(self.doc.read_bytes()).hexdigest(),
                'family': 'example', 'kind': 'documentation'}]}
        self.cov = {'schemaVersion': 2, 'features': [{'id': 'example', 'sources': [self.rel],
            'docs': [self.doc_rel], 'skills': ['nova-project-router', 'nova-project-ui-create-view'],
            'adapters': [{'kind': 'workspace-inspection', 'entry': 'test adapter', 'when': '读取当前工程'}],
            'limitations': ['声明导航不代表语义已审或运行已验收'], 'taskScope': 'internal',
            'nonUserReason': '测试独立定位链路'}], 'userTasks': []}
        self.persist()
        for name in ('_discover_registered_agent_actions', '_discover_exposed_agent_actions'):
            mocked = patch.object(cap.nova_skills, name, return_value=set())
            mocked.start()
            self.addCleanup(mocked.stop)
        self.source_files = patch('nova_function_index.source_files', side_effect=lambda _: [self.source] if self.source.is_file() else [])
        self.source_files.start()
        self.addCleanup(self.source_files.stop)
        self.input_files = patch('nova_function_index.input_files', side_effect=lambda _: [self.doc] if self.doc.is_file() else [])
        self.input_files.start()
        self.addCleanup(self.input_files.stop)

    def persist(self):
        """写当前导航及派生快照，不保存人工语义或历史运行结果。"""
        (self.agents / 'coverage.json').write_text(json.dumps(self.cov, ensure_ascii=False), encoding='utf-8')
        api.write_snapshot(self.sources, self.agents / 'api-index.jsonl', self.cov)

    def run_check(self, root=None):
        """使用真实检查入口并保留真实 Catalog 和安全契约校验。"""
        return cap.check(root or self.root, self.agents)

    def consumer(self):
        """建立与包真源位置独立的消费工程。"""
        root = self.root / 'Consumer'
        root.mkdir(exist_ok=True)
        return root

    def write_lock(self, root, package, entry):
        """冻结指定消费包的精确 UPM lock 条目。"""
        packages = root / 'Packages'
        packages.mkdir(exist_ok=True)
        path = packages / 'packages-lock.json'
        lock = json.loads(path.read_text()) if path.is_file() else {'dependencies': {}}
        lock['dependencies'][package] = entry
        path.write_text(json.dumps(lock), encoding='utf-8')
        (packages / 'manifest.json').write_text('{"dependencies":{}}', encoding='utf-8')

    def add_task(self, identity=None):
        """引用既有 Skill 契约，任务仍要求当次 compile 证据。"""
        task = {'id': 'example.run', 'goal': '查阅现有功能及执行前提',
            'skill': 'nova-project-ui-create-view',
            'reference': 'Assets/Framework/Agents/Skills/nova-project-ui-create-view/SKILL.md',
            'functions': [identity or self.node['id']],
            'execution': {'mode': 'read-only', 'adapters': [
                {'kind': 'workspace-inspection', 'entry': 'test adapter', 'relation': 'direct'}],
                'conditions': ['读取当前实际工程'], 'gaps': []}, 'verification': {'additionalRequired': []}}
        self.cov['userTasks'] = [task]
        self.cov['features'][0].update(taskScope='consumer', taskRefs=[task['id']])
        self.persist()
        return task

    def test_current_check_reports_navigation_without_semantic_or_runtime_claims(self):
        """检查通过仅表示当前声明、来源和契约一致，不创建已审或已验收统计。"""
        result = self.run_check()
        self.assertTrue(result['valid'], result['errors'])
        self.assertEqual('not-performed', result['summary']['semanticReview'])
        self.assertEqual(1, result['summary']['functions'])
        for name in ('reviewedFunctions', 'pendingFunctions', 'recordedCurrentTasks', 'liveVerifiedTasks'):
            self.assertNotIn(name, result['summary'])

    def installed_manifest(self):
        """只在临时工程重现 UPM 9.21.3 对普通仓库包的末尾追加。"""
        root = self.consumer()
        name, version, fp = cap.nova_skills.FRAMEWORK_PACKAGE_NAME, '0.7.37', 'abcdef1234' * 4
        url = 'https://packages.example'
        self.write_lock(root, name, dict(version=version, depth=0, source='registry', url=url))
        (root/'Packages/manifest.json').write_text(json.dumps(dict(dependencies={name: version}, registry=url)))
        original = (json.dumps(dict(name=name, version=version, dependencies={}), indent=2) + '\n').encode()
        node = dict(source='Assets/Framework/package.json', kind='package', family='example',
                    sourceHash=hashlib.sha256(original).hexdigest())
        self.sources['inputs'].append(node)
        self.persist()
        package = root/'Library/PackageCache'/(name + '@' + fp[:12])
        shutil.copytree(self.agents.parent, package)
        installed = original[:-3] + b',\n  "_fingerprint": "' + fp.encode() + b'"\n}\n'
        (package/'package.json').write_bytes(installed)
        resolution = root/'Library/PackageManager/projectResolution.json'
        resolution.parent.mkdir()
        row = dict(name=name, version=version, resolvedPath=str(package), source='registry', fingerprint=fp)
        resolution.write_text(json.dumps(dict(context=dict(projectPath=str(root/'Packages')),
                                               outputs={name+'@'+version: row})))
        return root, package, node, resolution, original, installed

    def test_registry_manifest_current_only_for_exact_installed_bytes(self):
        root, package, node, _, original, installed = self.installed_manifest()
        file = package/'package.json'
        result = cap.check(root)
        self.assertTrue(result['valid'], result['errors'])
        self.assertEqual(installed, file.read_bytes())
        for bad in (installed.replace(b'{}', b'{ }'), installed.replace(b'0.7.37', b'0.7.38'),
                    installed.replace(b'": "abc', b'":"abc'), installed.replace(b'1234"\n}', b'1235"\n}'),
                    installed.replace(b'  "_fingerprint"', b'  "_fingerprint": "",\n  "_fingerprint"'),
                    installed[:-3] + b',\n  "other": true\n}\n', installed.replace(b'\n', b'\r\n')):
            with self.subTest(case=hashlib.sha256(bad).hexdigest()[:8]):
                self.assertNotEqual(installed, bad)
                file.write_bytes(bad)
                result = cap.check(root, package/'Agents')
                self.assertIn('能力输入索引需刷新：' + node['source'], result['errors'])
                self.assertEqual(bad, file.read_bytes())
        file.write_bytes(original)
        self.assertEqual('current', cap._source_state(root, package/'Agents', node))

    def test_registry_manifest_requires_matching_resolution_and_current_binding(self):
        root, package, node, resolution, original, installed = self.installed_manifest()
        name = cap.nova_skills.FRAMEWORK_PACKAGE_NAME
        def status():
            return cap._source_state(root, package/'Agents', node)
        text = resolution.read_text()
        self.assertEqual('current', status())
        for bad in (text.replace('1234"', '1235"'), text.replace('PackageCache', 'OtherCache'),
                    text.replace('Packages', 'Elsewhere'), text.replace('registry', 'local'),
                    text.replace('0.7.37', '0.7.36'), text.replace('"outputs":', '"outputs": {}, "outputs":'),
                    text.replace('"outputs": {', '"outputs": {"' + name + '@0.7.36": {}, '),
                    text.replace('"context": {', '"context": [], "broken": {'), '{}', '{'):
            self.assertNotEqual(text, bad)
            resolution.write_text(bad)
            self.assertEqual('stale', status())
        resolution.unlink()
        self.assertEqual('stale', status())
        resolution.write_text(text)
        other = package.with_name(name + '@other')
        shutil.copytree(package, other)
        self.assertEqual('stale', status())
        shutil.rmtree(other)
        self.assertEqual('current', status())
        (self.agents.parent/'package.json').write_bytes(installed)
        self.assertEqual('stale', cap._source_state(self.root, self.agents, node))
        self.assertEqual('stale', cap._source_state(root, package/'Agents', dict(node, kind='documentation')))
        lock = root/'Packages/packages-lock.json'
        saved = lock.read_text()
        for bad in (saved.replace('packages.example', 'changed.example'), saved.replace('registry', 'embedded'),
                    saved.replace('0.7.37', '0.7.36'), '{}'):
            lock.write_text(bad)
            self.assertEqual('stale', status())
        (package/'package.json').write_bytes(original)
        self.assertEqual('current', status())

    def test_registry_manifest_rejects_resolution_links(self):
        root, package, node, resolution, _, _ = self.installed_manifest()
        saved = resolution.with_suffix('.copy')
        resolution.rename(saved)
        try:
            resolution.symlink_to(saved)
        except (OSError, NotImplementedError):
            self.skipTest('当前文件系统不支持本次符号链接测试')
        self.assertEqual('stale', cap._source_state(root, package/'Agents', node))

    def test_registry_manifest_rejects_indirect_only(self):
        root, package, node, _, _, _ = self.installed_manifest()
        name = cap.nova_skills.FRAMEWORK_PACKAGE_NAME
        manifest = root/'Packages/manifest.json'
        lock = root/'Packages/packages-lock.json'
        records = json.loads(lock.read_bytes())['dependencies']
        records[name]['depth'] = 1
        records['parent'] = dict(depth=0, version='1.0.0', dependencies={name: '0.7.37'})
        lock.write_text(json.dumps(dict(dependencies=records)))
        manifest.write_text(json.dumps(dict(dependencies=dict(parent='1.0.0'),registry='https://packages.example')))
        self.assertEqual('stale', cap._source_state(root, package/'Agents', node))

    def test_default_summary_defers_body_and_full_reads_current_exact_span(self):
        """默认只返回导航，显式 full 才读取命中正文与附近 XML。"""
        with patch.object(cap, '_function_body', wraps=cap._function_body) as body:
            summary = cap.describe(self.root, self.agents, self.node['id'])
            body.assert_not_called()
            full = cap.describe(self.root, self.agents, self.node['id'], 'full')
            body.assert_called_once()
        self.assertIsNone(summary['sourceBody'])
        self.assertEqual(self.body, full['sourceBody'])
        self.assertIn('执行示例', full['sourceDocumentation'])
        self.assertEqual('not-performed', full['function']['semanticReview'])
        self.assertEqual('3', full['function']['parameters'][0]['default'])
        self.assertNotIn('review', full)

    def test_utf16_span_handles_bom_crlf_and_non_bmp_character(self):
        """Roslyn UTF-16 偏移不被 BOM、CRLF 或代理对误导。"""
        prefix = '// 😀\r\nclass Example {\r\n'
        text = prefix + self.body + '\r\n}\r\n'
        self.source.write_bytes(b'\xef\xbb\xbf' + text.encode())
        start = len(prefix.encode('utf-16-le')) // 2
        self.node.update(startChar=start, endChar=start + len(self.body.encode('utf-16-le')) // 2,
            sourceFileHash=hashlib.sha256(self.source.read_bytes()).hexdigest())
        self.sources['files'][0]['sourceHash'] = self.node['sourceFileHash']
        self.persist()
        self.assertEqual(self.body, cap.describe(self.root, self.agents, self.node['id'], 'full')['sourceBody'])

    def test_stale_or_missing_source_never_uses_old_span_or_returns_body(self):
        """来源变化或缺失时禁止使用陈旧偏移，不恢复历史正文。"""
        self.source.write_text('class Changed {}', encoding='utf-8')
        with patch.object(cap, '_function_body', side_effect=AssertionError('陈旧偏移不能读取')):
            result = cap.describe(self.root, self.agents, self.node['id'], 'full')
        self.assertEqual('stale', result['status'])
        self.assertIsNone(result['sourceBody'])
        self.source.unlink()
        result = cap.describe(self.root, self.agents, self.node['id'], 'full')
        self.assertEqual('unavailable', result['status'])
        self.assertIsNone(result['sourceBody'])

    def test_check_detects_bad_span_even_when_file_hash_matches(self):
        """文件指纹匹配不能掩盖错误声明偏移。"""
        self.node['startChar'] += 1
        self.persist()
        result = self.run_check()
        self.assertFalse(result['valid'])
        self.assertTrue(any('span' in error for error in result['errors']))

    def test_same_name_overloads_are_ambiguous_until_exact_identity_selected(self):
        """同名不同签名不能猜选，精确身份只命中目标重载。"""
        other = dict(self.node, id=self.rel + '#Example.Run(string)', signature='public void Run(string value)')
        self.sources['functions'].append(other)
        self.persist()
        result = cap.describe(self.root, self.agents, 'Run')
        self.assertEqual('ambiguous', result['status'])
        self.assertEqual({self.node['id'], other['id']}, set(result['candidates']))
        self.assertEqual(self.node['id'], cap.describe(self.root, self.agents, self.node['id'])['function']['id'])

    def test_query_reads_only_target_source_without_full_scan_or_knowledge(self):
        """命中单个函数时不扫描全源码、全快照、其它输入或旧 Knowledge。"""
        with api.open_index(self.root, self.agents):
            pass
        original_read = Path.read_bytes
        original_open = Path.open
        reads = []
        def guarded(path):
            """记录正文读取并拒绝当前命中源码以外的任何文件。"""
            reads.append(path.resolve())
            if path.resolve() != self.source.resolve():
                raise AssertionError('不允许读取：' + str(path))
            return original_read(path)
        def guarded_open(path, *args, **kwargs):
            """覆盖文本及二进制打开路径，旧知识目录不能因读取 API 不同绕过测试。"""
            if any(part in {'Knowledge', 'Reviews'} for part in path.parts):
                raise AssertionError('不能读取旧知识账本：' + str(path))
            return original_open(path, *args, **kwargs)
        with patch.object(api.Index, 'all_rows', side_effect=AssertionError('查询不能全取')), \
                patch.object(api, '_stream', side_effect=AssertionError('热查询不能载快照')), \
                patch('nova_function_index.source_files', side_effect=AssertionError('查询不能扫源码')), \
                patch('nova_function_index.input_files', side_effect=AssertionError('查询不能扫输入')), \
                patch.object(Path, 'read_bytes', guarded), patch.object(Path, 'open', guarded_open):
            result = cap.inventory(self.root, self.agents, 'functions', None, 'Run', 1, 0)
        self.assertEqual(1, len(result['items']))
        self.assertEqual([self.source.resolve()], reads)
        self.assertEqual('current', result['items'][0]['sourceStatus'])

    def test_paging_does_not_read_unreturned_sources(self):
        """分页先筛选，续页探测不读取尚未展示函数的源码。"""
        other = dict(self.node, id='Assets/Framework/Scripts/Z.cs#Z.Stop()',
            source='Assets/Framework/Scripts/Z.cs', name='Stop')
        self.sources['functions'].append(other)
        self.sources['files'].append({'source': other['source'], 'sourceHash': self.node['sourceFileHash'], 'family': 'example'})
        self.persist()
        with patch.object(cap, '_source_state', wraps=cap._source_state) as states:
            result = cap.inventory(self.root, self.agents, 'functions', None, None, 1, 0)
        self.assertEqual(1, states.call_count)
        self.assertEqual(1, result['nextOffset'])

    def test_natural_query_distinguishes_related_no_match_and_empty_page(self):
        """一个口语助词仍可找到相关任务，未知词与翻过末页的查询分别返回。"""
        task = self.add_task()
        task['goal'] = '给按钮加点击音效'
        self.persist()
        for phrase, offset, status, ids in [('给按钮加个点击音效', 0, 'related', [task['id']]),
                                          ('火星天气', 0, 'no_match', []),
                                          ('点击音效', 1, 'matched', [])]:
            result = cap.inventory(self.root, self.agents, 'tasks', None, phrase, 1, offset)
            self.assertEqual(status, result['queryStatus'])
            self.assertEqual(ids, [row['id'] for row in result['items']])

    def test_material_navigation_respects_scope_and_read_only_intent(self):
        """候选区分双服导入、只看差异与运行时配置，不能从其他功能族引入动作。"""
        base = self.add_task()
        prefix = 'project.config.materials.'
        self.cov['userTasks'] = [base, dict(base, id=prefix + 'preview', goal='只读预览线上配置差异和物料'),
                                 dict(base, id=prefix + 'import', goal='从运营物料导入线上配置到 ConfigMaster，不导出运行配置')]
        self.persist()
        cases = {
            'import': ['从运营物料导入', '把后台配置同步到 ConfigMaster', '一键拉取线上配置到ConfigMaster',
                       '帮我同步最新的运营后台配置', '同步双服物料', '同步双服', '同步广告位、SDK 参数、支付商品', prefix + 'import'],
            'preview': ['拉取线上配置', '帮我拉最新物料', '只看物料差异，不要写入', '预览从运营物料导入的结果',
                        '项目配置', '只看双服物料，不要同步', '只同步测试服的运营物料', '拉取线上配置不要直接写入', prefix + 'preview'],
            '': ['运行时拉取线上配置', '游戏内更新后台配置', '不要拉取物料', '不要同步线上配置',
                 '手动填写 ConfigMaster', '同步美术物料', '导出运行配置', '从 Luban 同步线上配置']}
        for expected, queries in cases.items():
            for query in queries:
                with self.subTest(query=query):
                    result = cap.inventory(self.root, self.agents, 'tasks', None, query, 10, 0)
                    ids = [t['id'] for t in result['items'] if t['id'].startswith(prefix)]
                    self.assertEqual([prefix + expected] if expected else [], ids)
        self.assertFalse(cap.inventory(self.root, self.agents, 'tasks', 'example', '从运营物料导入', 10, 0)['items'])

    def test_external_task_uses_consumer_package_identity_and_existing_index(self):
        """独立任务可从随包导航查询，缺锁、错误包、丢失文档和实际可读逐层区分。"""
        root = self.consumer()
        package = 'com.solotopia.nova.framework.sdk.aihelp'
        task = self.add_task()
        task.update(functions=[], packageCandidates=[package])
        self.persist()
        def query():
            """从公开查询入口读取主体合同、可用性和独立包入口。"""
            result = cap.describe(root, self.agents, task['id'])
            self.assertEqual('success', result['status'], result)
            return result['task']

        self.assertEqual('not_applicable', query()['applicability'])
        packages = root / 'Packages'
        packages.mkdir()
        (packages / 'manifest.json').write_text(json.dumps({'dependencies': {package: '1.0.0'}}))
        source = 'UPMPackages/' + package + '/Nova/Runtime.cs'
        self.assertEqual('unresolved', cap._source_applicability(root, self.agents, source)['status'])
        self.assertEqual('unresolved', query()['applicability'])
        self.write_lock(root, package, {'source': 'registry', 'version': '1.0.0'})
        installed = root / ('Library/PackageCache/' + package + '@fixture')
        installed.mkdir(parents=True)
        metadata = installed / 'package.json'
        metadata.write_text(json.dumps({'name': 'wrong', 'version': '1.0.0'}))
        self.assertEqual('unresolved', query()['packages'][0]['status'])
        metadata.write_text(json.dumps({'name': package, 'version': '1.0.0'}))
        self.assertEqual('missing_index', query()['packages'][0]['status'])
        index = installed / 'Nova/Docs/INDEX.md'
        index.parent.mkdir(parents=True)
        index.write_text('# 客服接入')
        row = query()
        self.assertEqual('applicable', row['applicability'])
        self.assertEqual('unknown', row['sourceStatus'])
        self.assertEqual([{'package': package, 'status': 'resolved', 'index': str(index)}], row['packages'])
        result = cap.inventory(root, self.agents, 'tasks', 'package.sdk.aihelp', None, 1, 0)
        self.assertEqual(task['id'], result['items'][0]['id'])
        family = cap.describe(root, self.agents, 'package.sdk.aihelp')['feature']
        self.assertEqual([str(index)], family['docs'])
        self.assertEqual([task['id']], family['taskRefs'])
        found = cap.inventory(root, self.agents, 'features', None, 'aihelp', 1, 0)['items']
        self.assertEqual('package.sdk.aihelp', found[0]['id'])
        # 某些发行包保留 Sample 的定位。消费工程未导入 Demo 时，已安装的 SDK 仍然适用。
        task['functions'] = ['Assets/Samples/HelpDemo/Example.cs#HelpDemo.Open()']
        self.persist()
        self.assertEqual('applicable', query()['applicability'])

    def test_specialty_lifecycle_keeps_generic_task_and_rechecks_lock(self):
        """模拟发行后的 GameSave 消费导航，全程保留通用任务和验收边界。"""
        root = self.consumer()
        name = 'com.solotopia.nova.framework.kit.network.gamesave'
        task = self.add_task()
        task.update(functions=[], packageCandidates=[name])
        self.persist()
        packages = root / 'Packages'
        registry = 'https://registry.example.invalid'

        def query():
            """任务和功能族必须给出相同的当前导航并保留原执行边界。"""
            report = cap.describe(root, self.agents, task['id'])
            self.assertEqual('success', report['status'], report)
            row = report['task']
            self.assertEqual(task['skill'], row['skill'])
            self.assertNotEqual('current', row['sourceStatus'])
            package = row['packages'][0]
            self.assertEqual('disk-only', package['evidence'])
            feature = cap.describe(root, self.agents, name)['feature']
            self.assertEqual([package], feature['packages'])
            self.assertEqual([package['index']] if 'index' in package else [], feature['docs'])
            return package

        def install(version):
            """按版本新建独立缓存，保留旧版模拟真实升级。"""
            self.write_lock(root, name, dict(version=version, source='registry', url=registry, depth=0))
            (packages / 'manifest.json').write_text(json.dumps(dict(dependencies={name: version},
                scopedRegistries=[dict(scopes=['com.solotopia'], url=registry + '/')])))
            location = root / 'Library/PackageCache' / (name + '@' + version)
            docs = location / 'Nova/Docs'
            docs.mkdir(parents=True)
            (location / 'package.json').write_text(json.dumps(dict(name=name, version=version)))
            return docs

        self.assertEqual('not_installed', query()['status'])
        old = install('0.2.0')
        self.assertEqual('missing_index', query()['status'])
        (old / 'INDEX.md').write_text('# Previous release')
        self.assertEqual([], query()['guides'])
        current = install('0.2.1')
        (current / 'INDEX.md').write_text('[API](./Save.md) [API](Save.md#section) [setup](SaveKitConfig.md)')
        (current / 'Save.md').write_text('guide')
        row = query()
        self.assertEqual(('registry', '0.2.1', 'resolved'), (row['source'], row['version'], row['status']))
        self.assertEqual([str(current / 'Save.md')], row['guides'])
        self.assertNotIn(str(old), str(row))
        # 旧锁和旧缓存仍在，直接声明被移除后必须立即撤回专项路径。
        (packages / 'manifest.json').write_text(json.dumps(dict(dependencies={}, registry=registry)))
        self.assertEqual(dict(package=name, status='unresolved', evidence='disk-only'), query())
        (packages / 'packages-lock.json').unlink()
        self.assertEqual(dict(package=name, status='not_installed', evidence='disk-only'), query())

    def specialty_case(self):
        """只安装一个带排障小节的测试包，模拟没有源码索引的消费工程。"""
        root = self.consumer()
        family = 'package.kit.network.gamesave'
        name = cap._SPECIALTIES[family]
        task = self.add_task()
        task.update(skill='nova-project-onboard-sdk-kit', packageCandidates=[name])
        self.persist()
        (self.agents / 'api-index.jsonl').unlink()
        self.write_lock(root, name, dict(version='0.2.1', source='embedded'))
        package = root / 'Packages' / name
        docs = package / 'Nova/Docs'
        docs.mkdir(parents=True)
        (package / 'package.json').write_text(json.dumps(dict(name=name, version='0.2.1')))
        index, guide = docs / 'INDEX.md', docs / 'Save.md'
        index.write_text('[只读排障：配置缺失](./Save.md#配置缺失)\n', encoding='utf-8')
        guide.write_bytes(('# Save\r\n\r\n## 配置缺失\r\n\r\n适用于 GameSave `0.2.1`。\r\n'
                           '本地检查 A。\r\n\r\n## 另一个条目\r\n不得回显\r\n').encode('utf-8-sig'))
        return root, family, index, guide

    def test_specialty_read_is_explicit_scoped_and_does_not_need_a_symbol_snapshot(self):
        """摘要不展开，详情只返回指定小节。精确包名和功能编号一致，不生成符号库。"""
        root, family, _, page = self.specialty_case()
        with patch.object(cap, '_read_specialty_section', side_effect=AssertionError('unexpected body read')):
            summary = cap.describe(root, self.agents, family)['feature']['packages'][0]
        self.assertEqual(summary['troubleshooting'], dict(title='配置缺失', page='Save.md', status='listed'))
        result = cap.describe(root, self.agents, cap._SPECIALTIES[family], 'full')
        info = result['feature']['packages'][0]
        self.assertEqual(info['evidence'], 'disk-only')
        topic = info['troubleshooting']
        self.assertEqual(('read', 3, 'Save.md'), (topic['status'], topic['line'], topic['page']))
        self.assertEqual(topic['pageSha256'], hashlib.sha256(page.read_bytes()).hexdigest())
        self.assertIn('本地检查 A', topic['content'])
        self.assertNotIn('不得回显', str(result))
        self.assertNotIn('_topic', str(result))
        self.assertFalse((root / 'Library').exists())

    def test_specialty_examples_duplicate_and_cross_package_links_cannot_provide_content(self):
        """文档中示例、同名外链和不唯一的索引均不得提供排查内容。"""
        root, family, index, _ = self.specialty_case()
        valid = index.read_text(encoding='utf-8')
        for text in ('```md\n' + valid + '```\n', '<!--\n' + valid + '-->\n',
                     '~~~\n' + valid, valid * 2, '    ' + valid,
                     valid.replace('./', '../'), valid.replace('Save.md', 'save.md'),
                     valid.replace('#配置缺失', '#其他'), valid.replace('./', 'https://example.invalid/')):
            with self.subTest(text=text), patch.object(cap, '_read_specialty_section', side_effect=AssertionError('read')):
                index.write_text(text, encoding='utf-8')
                result = cap.describe(root, self.agents, family, 'full')
                self.assertNotIn('troubleshooting', str(result))

    def test_specialty_invalid_section_preserves_generic_navigation(self):
        """小节缺失、重复、示例、旧版和不完整字符不能使通用工作流或 API 导航失效。"""
        root, family, _, guide = self.specialty_case()
        valid = guide.read_text(encoding='utf-8-sig')
        for data in (valid + valid, valid.replace('0.2.1', '0.2.0'), valid.replace('GameSave', 'Mobile IAP'),
                     '```\n' + valid + '```\n',
                     '<!--\n' + valid + '-->', valid.replace('## 配置缺失', '    ## 配置缺失'),
                     valid.replace('本地检查', 'x' * 1500), '## 配置缺失\n', b'\x80'):
            guide.write_bytes(data if isinstance(data, bytes) else data.encode())
            result = cap.describe(root, self.agents, family, 'full')['feature']
            self.assertIn('nova-project-onboard-sdk-kit', result['skills'])
            self.assertEqual('resolved', result['packages'][0]['status'])
            self.assertEqual({'status': 'unavailable'}, result['packages'][0]['troubleshooting'])
            self.assertNotIn('不得回显', str(result))

    def test_specialty_rejects_same_size_and_timestamp_edit_between_reads(self):
        """不凭路径、版本、字节数和时间戳复用已替换的正文。"""
        root, family, _, guide = self.specialty_case()
        original = cap._read_specialty_section

        def replace_after_read(docs, package, version):
            topic = original(docs, package, version)
            info = guide.stat()
            guide.write_bytes(guide.read_bytes().replace('检查 A'.encode(), '检查 B'.encode()))
            os.utime(guide, ns=(info.st_atime_ns, info.st_mtime_ns))
            return topic

        with patch.object(cap, '_read_specialty_section', side_effect=replace_after_read):
            entry = cap.describe(root, self.agents, family, 'full')['feature']['packages'][0]
        self.assertEqual(dict(package=cap._SPECIALTIES[family], status='unresolved', evidence='disk-only'), entry)
        current = cap.describe(root, self.agents, family, 'full')['feature']['packages'][0]
        self.assertIn('本地检查 B', current['troubleshooting']['content'])

    def test_specialty_development_pages_match_own_package_and_version(self):
        """开发仓换版时核对四个包的实际条目。消费端或旧插件无需补齐开发仓文档。"""
        root = TOOLS.parents[3] / 'UPMPackages'
        if not root.is_dir():
            self.skipTest('仅开发仓包含四个试点包的源码')
        for name in cap._SPECIALTIES.values():
            with self.subTest(package=name):
                package = root / name
                meta = cap._identity_json(package / 'package.json')
                self.assertEqual(meta.get('name'), name)
                docs = cap._specialty_docs(package)
                self.assertIn('_topic', docs)
                section = cap._read_specialty_section(docs, name, meta['version'])
                self.assertIsNotNone(section, '核对适用包名、版本和小节格式')
                self.assertEqual(section['status'], 'read')

    def test_specialty_honors_role_withdrawal_before_and_during_read(self):
        """已停用不展开，读取中途收回也不得返回旧说明。"""
        root, family, _, _ = self.specialty_case()
        with patch.object(cap.nova_issues_agent, 'prompt_framework_scope', return_value=frozenset()), \
                patch.object(cap, '_read_specialty_section', side_effect=AssertionError('read')):
            row = cap.describe(root, self.agents, family, 'full')['feature']
            self.assertEqual([], row['skills'])
            self.assertNotIn('troubleshooting', str(row))
        with patch.object(cap.nova_issues_agent, 'prompt_framework_scope', side_effect=[None, frozenset()]):
            result = cap.describe(root, self.agents, family, 'full')
        self.assertEqual('blocked', result['status'])
        self.assertNotIn('本地检查', str(result))

    def test_specialty_current_development_and_mobile_bindings(self):
        """按开发功能族及实际任务引用发现本地 IAP 和移动子包，不保留快照路径。"""
        names = ['com.solotopia.nova.framework.sdk.iap' + suffix for suffix in ('', '.mobile')]
        packages = self.root / 'Packages'
        packages.mkdir()
        direct = {name: 'file:../UPMPackages/' + name for name in names}
        locks = {name: dict(source='local', version=spec) for name, spec in direct.items()}
        (packages / 'manifest.json').write_text(json.dumps(dict(dependencies=direct)))
        (packages / 'packages-lock.json').write_text(json.dumps(dict(dependencies=locks)))
        task = self.add_task()
        task['functions'] = []
        expected = []
        for name, folder, document in zip(names, ['Doc', 'DOCS'], ['PaymentTroubleshooting.md', 'MobileStore.md']):
            location = self.root / 'UPMPackages' / name
            docs = location / 'Nova' / folder
            docs.mkdir(parents=True)
            (location / 'package.json').write_text(json.dumps(dict(name=name, version='0.2.7')))
            (docs / 'INDEX.md').write_text('[guide](./' + document + ')')
            (docs / document).write_text('guide')
            expected.append(str(docs / document))
            self.cov['features'].append(dict(self.cov['features'][0],
                id='package.' + name.split('.framework.')[1], docs=['old/INDEX.md'], navigationInputs=['old/INDEX.md']))
            task['functions'].append('UPMPackages/' + name + '/Example.cs#Example.Run()')
        self.persist()
        # 使用当前源码映射，模拟开发快照中已登记的函数。
        with patch.object(cap, '_source_state', return_value='current'), patch.object(
                api.Index, 'get_function', return_value=self.node):
            rows = cap.inventory(self.root, self.agents, 'tasks', 'package.sdk.iap', None, 5, 0)
        self.assertEqual(expected, [guide for pkg in rows['items'][0]['packages'] for guide in pkg['guides']])
        mobile = cap.describe(self.root, self.agents, names[1])['feature']
        self.assertEqual('local', mobile['packages'][0]['source'])
        self.assertNotIn('old/INDEX.md', str(mobile))
        (packages / 'manifest.json').write_text('{"dependencies":{}}')
        mobile = cap.describe(self.root, self.agents, names[1])['feature']
        self.assertEqual([], mobile['docs'])
        self.assertNotIn('old/INDEX.md', str(mobile))

    def test_specialty_rejects_untrusted_links_ambiguous_cache_and_drift(self):
        """MAX 说明仅收录同目录直属页，链接、来源与版本不可信时均不披露越界路径。"""
        root = self.consumer()
        name = 'com.solotopia.nova.framework.sdk.max'
        registry = 'https://registry.example.invalid'
        self.write_lock(root, name, dict(version='0.2.9', source='registry', url=registry))
        manifest = root / 'Packages/manifest.json'
        manifest.write_text(json.dumps(dict(dependencies={name: '0.2.9'}, registry=registry)))
        location = root / 'Library/PackageCache' / (name + '@fixture')
        metadata = location / 'package.json'
        docs = location / 'Nova/Doc'
        docs.mkdir(parents=True)
        index = docs / 'INDEX.md'
        index.write_text('[good](MaxAdPlugin.md) ![image](Photo.md) [up](../Outside.md) [root](/Outside.md) '
                         '[sub](Core/Outside.md) [url](https://example.invalid/Outside.md) [alias](Alias.md) '
                         '[encoded](%2e%2e%2fOutside.md) [win](C:\\Outside.md) [self](INDEX.md)\n'
                         '<!-- [comment](Photo.md) -->\n`[code](Photo.md)`\n~~~\n[example](Photo.md)\n~~~\n')
        for path in (docs / 'MaxAdPlugin.md', docs / 'Photo.md', docs.parent / 'Outside.md'):
            path.write_text('do not return this content')
        (docs / 'Alias.md').symlink_to(docs.parent / 'Outside.md')

        def query():
            """每轮从当前 manifest、lock 与元数据重新发现。"""
            return cap._package_navigation(root, name)

        for wrong in [dict(name=name, version='0.2.8'), dict(name=name + '.other', version='0.2.9')]:
            metadata.write_text(json.dumps(wrong))
            self.assertEqual('unresolved', query()['status'])
        metadata.write_text('{"name":"duplicate", "name":"' + name + '", "version":"0.2.9"}')
        self.assertEqual('unresolved', query()['status'])
        metadata.write_text(json.dumps(dict(name=name, version='0.2.9')))
        self.assertEqual([str(docs / 'MaxAdPlugin.md')], query()['guides'])
        self.assertNotIn('do not return', str(query()))
        duplicate = location.with_name(name + '@second')
        duplicate.mkdir()
        shutil.copy(metadata, duplicate / 'package.json')
        self.assertEqual('unresolved', query()['status'])
        (duplicate / 'package.json').unlink()
        original = cap._specialty_docs

        def change_registry(folder):
            """在读取索引后模拟 Unity 正在切换来源。"""
            result = original(folder)
            manifest.write_text(json.dumps(dict(dependencies={name: '0.2.9'}, registry=registry + '/other')))
            return result

        with patch.object(cap, '_specialty_docs', side_effect=change_registry):
            self.assertEqual('unresolved', query()['status'])
        self.assertNotIn('index', query())
        manifest.write_text(json.dumps(dict(dependencies={name: '0.2.9'}, registry=registry)))
        index.unlink()
        index.symlink_to(docs.parent / 'Outside.md')
        self.assertNotIn('index', query())
        index.unlink()
        docs.rename(root / 'external')
        docs.symlink_to(root / 'external', target_is_directory=True)
        (root / 'external/INDEX.md').write_text('# index')
        self.assertNotIn('index', query())

    def test_specialty_refuses_competing_indexes_and_inexact_case(self):
        """文档目录没有优先级。跨平台大小写必须与当前包实际文件一致。"""
        root = self.consumer()
        name = 'com.solotopia.nova.framework.kit.network.gamesave'
        self.write_lock(root, name, dict(version='0.2.1', source='embedded'))
        package = root / 'Packages' / name
        docs = package / 'Nova/Docs'
        docs.mkdir(parents=True)
        (package / 'package.json').write_text(json.dumps(dict(name=name, version='0.2.1')))
        (docs / 'Save.md').write_text('guide')
        (docs / 'INDEX.md').write_text('[可用](Save.md) [大小写不符](save.md)')
        def query():
            return cap._package_navigation(root, name)
        row = query()
        self.assertEqual([str(docs / 'Save.md')], row['guides'])
        self.assertNotIn('_check', row)
        alternate = package / 'Nova/Doc'
        alternate.mkdir()
        (alternate / 'INDEX.md').write_text('[旧文档](Save.md)')
        self.assertEqual(dict(package=name, status='unresolved', evidence='disk-only'), query())
        (docs / 'INDEX.md').unlink()
        self.assertEqual(str(alternate / 'INDEX.md'), query()['index'])
        self.assertEqual([], query()['guides'])

    def test_specialty_rechecks_guide_membership_and_index_during_navigation(self):
        """仅改入口或页面也会过期，不能将首次查到的路径作为当前结果。"""
        root = self.consumer()
        name = 'com.solotopia.nova.framework.sdk.iap.mobile'
        self.write_lock(root, name, dict(version='0.2.7', source='embedded'))
        package = root / 'Packages' / name
        docs = package / 'Nova/DOCS'
        docs.mkdir(parents=True)
        (package / 'package.json').write_text(json.dumps(dict(name=name, version='0.2.7')))
        index = docs / 'INDEX.md'
        guide = docs / 'Guide.md'
        original = cap._specialty_docs
        for change in ('index', 'remove', 'replace'):
            index.write_text('[first](Guide.md)')
            guide.write_text('current')
            def drift(location):
                result = original(location)
                if change == 'remove':
                    guide.unlink(missing_ok=True)
                elif change == 'replace':
                    if guide.stat().st_size == 7:
                        guide.write_text('a different guide')
                elif index.read_text().startswith('[first]'):
                    index.write_text('[other](Guide.md)')
                return result
            with patch.object(cap, '_specialty_docs', side_effect=drift):
                row = cap._package_navigation(root, name)
            self.assertEqual(dict(package=name, status='unresolved', evidence='disk-only'), row, change)
            self.assertEqual('resolved', cap._package_navigation(root, name)['status'])

    def test_selected_project_hides_disabled_skill_references_across_feature_and_function_views(self):
        """任务禁用后静态导航仍可查源码，但不得附上已停用技能、任务或完整功能族的动作列表。"""
        task = self.add_task()
        family = self.cov['features'][0]
        self.assertIn(task['skill'], cap.describe(self.root, self.agents, 'example')['feature']['skills'])
        with patch.object(cap.nova_issues_agent, 'prompt_framework_scope', return_value=frozenset()):
            for kind, name in (('features', 'feature'), ('functions', 'function')):
                identity = 'example' if kind == 'features' else self.node['id']
                one = cap.describe(self.root, self.agents, identity)[name]
                page = cap.inventory(self.root, self.agents, kind, None, None, 5, 0, 'full')['items'][0]
                for row in (one, page):
                    self.assertEqual([], row['skills'])
                    self.assertFalse(row.get('taskRefs'))
                    self.assertNotIn('adapters', row)
        with patch.object(cap.nova_issues_agent, 'prompt_framework_scope', return_value={task['skill']}), \
             patch.object(cap.nova_issues_agent, 'prompt_entry_valid', return_value=True):
            one = cap.describe(self.root, self.agents, 'example')['feature']
            self.assertEqual([task['skill']], one['skills'])
            self.assertEqual([task['id']], one['taskRefs'])
        self.assertEqual(2, len(family['skills']))

    def test_specialty_requires_reachable_transitive_dependency_and_matching_scope(self):
        """移动子包可以由直接依赖引入。来源冲突、锁定边断开时不借用旧缓存。"""
        root = self.consumer()
        parent = 'com.solotopia.nova.framework.sdk.iap'
        name = parent + '.mobile'
        registry = 'https://registry.example.invalid'
        self.write_lock(root, parent, dict(version='0.2.10', source='registry', depth=0, url=registry,
                                           dependencies={name: '0.2.7'}))
        self.write_lock(root, name, dict(version='0.2.7', source='registry', depth=1, url=registry))
        location = root / 'Library/PackageCache' / (name + '@abc123')
        docs = location / 'Nova/DOCS'
        docs.mkdir(parents=True)
        (location / 'package.json').write_text(json.dumps(dict(name=name, version='0.2.7')))
        (docs / 'INDEX.md').write_text('# Mobile')
        manifest = root / 'Packages/manifest.json'
        config = dict(dependencies={parent: '0.2.10'}, scopedRegistries=[
            dict(scopes=['com.solotopia'], url=registry + '/other'), dict(scopes=[parent], url=registry)])
        manifest.write_text(json.dumps(config))
        self.assertEqual('resolved', cap._package_navigation(root, name)['status'])
        for route, expected in (({}, 'unresolved'), (dict(registry=registry + '/'), 'resolved'),
                                (dict(registry=registry + '/other'), 'unresolved'),
                                (dict(registry=registry, scopedRegistries=[dict(scopes=[name], url=registry),
                                     dict(scopes=[name], url=registry + '/other')]), 'unresolved')):
            manifest.write_text(json.dumps(dict(dependencies=config['dependencies'], **route)))
            self.assertEqual(expected, cap._package_navigation(root, name)['status'])
        config['scopedRegistries'][1]['url'] = registry + '/other'
        manifest.write_text(json.dumps(config))
        self.assertEqual('unresolved', cap._package_navigation(root, name)['status'])
        self.write_lock(root, parent, dict(version='0.2.10', source='registry', depth=0,
                                          url=registry, dependencies={}))
        manifest.write_text(json.dumps(dict(dependencies={parent: '0.2.10'}, registry=registry)))
        self.assertEqual('unresolved', cap._package_navigation(root, name)['status'])

    def test_specialty_local_alias_and_embedded_version_are_not_authoritative(self):
        """file 目录链接与嵌入版本冲突不能将旧入口留在当前项目。"""
        root = self.consumer()
        name = 'com.solotopia.nova.framework.sdk.max'
        location = root / 'Plugins' / name
        docs = location / 'Nova/Doc'
        docs.mkdir(parents=True)
        (location / 'package.json').write_text(json.dumps(dict(name=name, version='0.2.9')))
        (docs / 'INDEX.md').write_text('# MAX')
        (root / 'Alias').symlink_to(root / 'Plugins', target_is_directory=True)
        spec = 'file:../Alias/' + name
        self.write_lock(root, name, dict(version=spec, source='local'))
        (root / 'Packages/manifest.json').write_text(json.dumps(dict(dependencies={name: spec})))
        self.assertEqual('unresolved', cap._package_navigation(root, name)['status'])
        installed = root / 'Packages' / name
        location.rename(installed)
        for spec, status in [('file:' + name, 'resolved'), ('0.2.9', 'resolved'), ('0.2.8', 'unresolved')]:
            self.write_lock(root, name, dict(version=spec, source='embedded'))
            self.assertEqual(status, cap._package_navigation(root, name)['status'])

    def test_fields_never_expose_initializer_or_effective_asset_value(self):
        """字段导航保留声明，初始化表达式与当前资产值均不进入快照或响应。"""
        self.sources['fields'] = [{'source': self.rel, 'sourceFileHash': self.node['sourceFileHash'],
            'line': 1, 'owner': 'Example', 'name': 'Count', 'type': 'int', 'family': 'example',
            'initializer': '5', 'serialized': True, 'attributes': []}]
        self.persist()
        row = cap.inventory(self.root, self.agents, 'fields', None, None, 25, 0)['items'][0]
        self.assertEqual('Count', row['name'])
        self.assertNotIn('initializer', row)
        self.assertIn('unknown', row['effectiveConfiguration'])

    def test_check_detects_source_input_hash_and_membership_changes(self):
        """完整检查分别发现源码与输入的增删和内容漂移。"""
        added_source = self.source.with_name('Added.cs')
        added_source.write_text('class Added {}', encoding='utf-8')
        added_input = self.doc.with_name('Added.md')
        added_input.write_text('新增输入', encoding='utf-8')
        with patch('nova_function_index.source_files', return_value=[self.source, added_source]), \
                patch('nova_function_index.input_files', return_value=[self.doc, added_input]):
            result = self.run_check()
        self.assertTrue(any('新增源码未索引' in error for error in result['errors']))
        self.assertTrue(any('新增输入未索引' in error for error in result['errors']))
        self.doc.write_text('内容变化', encoding='utf-8')
        self.source.write_text(self.text + '// 变化\n', encoding='utf-8')
        result = self.run_check()
        self.assertTrue(any('源码索引需刷新' in error for error in result['errors']))
        self.assertTrue(any('能力输入索引需刷新' in error for error in result['errors']))
        self.source.unlink()
        self.doc.unlink()
        result = self.run_check()
        self.assertTrue(any('已删除源码仍在索引' in error for error in result['errors']))
        self.assertTrue(any('已删除输入仍在索引' in error for error in result['errors']))

    def test_contract_safety_and_adapter_membership_remain_hard_gates(self):
        """当前 contract 安全字段及功能族入口归属仍为检查硬门。"""
        path = self.agents / 'Skills/nova-project-ui-create-view/references/contract.json'
        contract = json.loads(path.read_text())
        del contract['confirmation']
        path.write_text(json.dumps(contract), encoding='utf-8')
        self.cov['features'][0]['adapters'].append({'kind': 'agent-action',
            'entry': 'nova.project.missing.execute', 'when': '伪造入口'})
        self.persist()
        result = self.run_check()
        self.assertFalse(result['valid'])
        self.assertTrue(any('confirmation' in error for error in result['errors']))
        self.assertTrue(any('Action 不存在或未暴露' in error for error in result['errors']))

    def test_obsolete_knowledge_references_are_rejected_without_reading_ledger(self):
        """覆盖清单不能重新挂接旧账本，检查也不读取其内容。"""
        self.cov['reviewFiles'] = ['Assets/Framework/Agents/Knowledge/missing.json']
        self.persist()
        result = self.run_check()
        self.assertFalse(result['valid'])
        self.assertTrue(any('人工知识账本' in error for error in result['errors']))

    def test_consumer_framework_source_ignores_residual_development_copy(self):
        """消费工程残留 Assets/Framework 源不能覆盖已选择的实际包真源。"""
        root = self.consumer()
        shadow = root / self.rel
        shadow.parent.mkdir(parents=True)
        shadow.write_text('class Wrong {}', encoding='utf-8')
        self.assertEqual(self.source, cap._source_path(root, self.agents, self.rel))
        self.source.unlink()
        self.assertEqual('applicable', cap._source_applicability(root, self.agents, self.rel)['status'])
        self.assertIsNone(cap._source_path(root, self.agents, self.rel))
        self.assertFalse(self.run_check(root)['valid'])

    def test_consumer_source_symlink_cannot_escape_resolved_framework_package(self):
        """包内同名符号链接不能把源码定位重定向到包边界以外。"""
        root = self.consumer()
        outside = self.root / 'Outside.cs'
        outside.write_text('class Outside {}')
        self.source.unlink()
        self.source.symlink_to(outside)
        self.assertIsNone(cap._source_path(root, self.agents, self.rel))

    def test_registry_extension_uses_exact_lock_despite_residual_directories(self):
        """lock 和 package.json 决定扩展实际来源，残留本地目录与旧缓存不可抢占。"""
        root = self.consumer()
        package = 'com.solotopia.nova.framework.kit.example'
        self.write_lock(root, package, {'source': 'registry', 'version': '2.0.0'})
        locations = [('UPMPackages/' + package, '8.0.0'), ('Packages/' + package, '7.0.0'),
            ('Library/PackageCache/' + package + '@old', '1.0.0'), ('Library/PackageCache/' + package + '@hash', '2.0.0')]
        for relative, version in locations:
            directory = root / relative
            (directory / 'Nova').mkdir(parents=True)
            (directory / 'package.json').write_text(json.dumps({'name': package, 'version': version}))
            (directory / 'Nova/Example.cs').write_text('class Extension {}')
        expected = root / ('Library/PackageCache/' + package + '@hash/Nova/Example.cs')
        source = 'UPMPackages/' + package + '/Nova/Example.cs'
        self.assertEqual(expected, cap._source_path(root, self.agents, source))
        expected.unlink()
        self.assertEqual('applicable', cap._source_applicability(root, self.agents, source)['status'])
        self.assertIsNone(cap._source_path(root, self.agents, source))

    def test_default_context_resolves_locked_framework_over_residual_agents_directory(self):
        """自动定位必须服从当前 Framework lock，残留 Assets/Framework/Agents 不可覆盖。"""
        root = self.consumer()
        package = 'com.solotopia.nova.framework'
        self.write_lock(root, package, {'source': 'registry', 'version': '0.6.9'})
        (root / 'Packages/manifest.json').write_text(json.dumps({'dependencies': {package: '0.6.9'}}))
        installed = root / ('Library/PackageCache/' + package + '@hash')
        shutil.copytree(self.agents.parent, installed)
        residual = root / 'Assets/Framework/Agents'
        residual.mkdir(parents=True)
        (residual / 'coverage.json').write_text('{"obsolete":true}')
        result = cap.describe(root, None, self.node['id'])
        self.assertEqual('success', result['status'])
        self.assertEqual('current', result['function']['sourceStatus'])

    def test_uninstalled_and_development_sources_are_explicitly_not_applicable(self):
        """未安装扩展与开发工具仅保留导航；Framework 自身缺文件始终适用。"""
        root = self.consumer()
        for source in ('UPMPackages/com.solotopia.nova.framework.kit.absent/Nova/Example.cs',
                       '.agents/skills/nova-publish/scripts/tool.py', 'NovaSpark.cs'):
            self.assertEqual('not_applicable', cap._source_applicability(root, self.agents, source)['status'])
        self.assertEqual('applicable', cap._source_applicability(root, self.agents, 'Assets/Framework/Missing.cs')['status'])

    def sample(self, version='0.6.9'):
        """只在隔离目录写 Sample 文本夹具，验证工具的只读身份判定。"""
        package = json.loads((self.agents.parent / 'package.json').read_text())
        package.update(displayName='Nova Framework', samples=[{'displayName': 'MainDemo', 'path': 'Samples~/MainDemo'}])
        (self.agents.parent / 'package.json').write_text(json.dumps(package))
        root = self.consumer()
        imported = root / ('Assets/Samples/Nova Framework/' + version + '/MainDemo')
        (imported / 'Editor').mkdir(parents=True)
        (imported / 'Scripts/Editor').mkdir(parents=True)
        guid = 'abc12300000000000000000000000000'
        manifest = imported / 'Editor/SamplePathManifest.asset'
        manifest.write_text('  m_DevSampleRoot: Assets/Samples/MainDemo\n'
            '  m_Script: {fileID: 11500000, guid: ' + guid + ', type: 3}\n')
        (imported / 'Scripts/Editor/SamplePathManifest.cs').write_text('class SamplePathManifest {}')
        (imported / 'Scripts/Editor/SamplePathManifest.cs.meta').write_text('guid: ' + guid + '\n')
        expected = imported / 'Scripts/Example.cs'
        expected.write_text('class Sample {}')
        return root, imported, manifest, expected

    def test_sample_requires_exact_manifest_identity_and_script_guid(self):
        """Sample 位置、manifest 来源及 MonoScript 绑定缺一项均不猜选。"""
        root, _, manifest, expected = self.sample()
        source = 'Assets/Samples/MainDemo/Scripts/Example.cs'
        valid = manifest.read_text()
        self.assertEqual(expected, cap._source_path(root, self.agents, source))
        for text in (valid.replace('Assets/Samples/MainDemo', 'Assets/Samples/OtherDemo'),
                     valid.replace('abc123', 'def456'), valid.replace('fileID: 11500000', 'fileID: 0'),
                     valid.replace('type: 3', 'type: 2'), valid + valid):
            manifest.write_text(text)
            self.assertEqual('applicable', cap._source_applicability(root, self.agents, source)['status'])
            self.assertIsNone(cap._source_path(root, self.agents, source))
        manifest.write_text(valid)
        expected.unlink()
        self.assertTrue(cap._installed_source(root, source, self.agents))
        self.assertIsNone(cap._source_path(root, self.agents, source))

    def test_old_sample_import_and_unrelated_same_name_have_distinct_statuses(self):
        """同包旧版不误判为未导入，其它包同名目录不算当前 Sample。"""
        root, _, _, _ = self.sample(version='0.5.0')
        source = 'Assets/Samples/MainDemo/Scripts/Example.cs'
        self.assertEqual('applicable', cap._source_applicability(root, self.agents, source)['status'])
        self.assertIsNone(cap._source_path(root, self.agents, source))
        other = self.root / 'OtherConsumer'
        (other / 'Assets/Samples/Other Package/0.6.9/MainDemo').mkdir(parents=True)
        self.assertEqual('not_applicable', cap._source_applicability(other, self.agents, source)['status'])

    def test_task_summary_and_full_preserve_minimum_evidence_without_history(self):
        """摘要与 full 均保留最低证据，full 仅展开当前契约。"""
        task = self.add_task()
        summary = cap.describe(self.root, self.agents, task['id'])['task']
        full = cap.describe(self.root, self.agents, task['id'], 'full')['task']
        self.assertEqual('current', summary['sourceStatus'])
        self.assertEqual('not-performed', summary['semanticReview'])
        self.assertEqual(['compile'], summary['validation']['required'])
        self.assertEqual('verify-at-execution', summary['validation']['status'])
        self.assertEqual('ephemeral', summary['validation']['retention'])
        self.assertNotIn('contract', summary)
        self.assertIn('contract', full)
        self.assertEqual(summary['validation']['required'], full['validation']['required'])

    def test_task_history_is_rejected_without_reading_old_result_files(self):
        """历史 passed 与上下文记录不能变为当次运行通过，也不触发文件读取。"""
        task = self.add_task()
        task['verification']['evidence'] = [{'record': {'path': '../outside.json', 'sha256': 'a' * 64}}]
        self.persist()
        with patch.object(cap.nova_skills, '_task_file_state', side_effect=AssertionError('不能读取历史结果')):
            result = cap.describe(self.root, self.agents, task['id'])
        self.assertEqual('blocked', result['status'])
        self.assertTrue(any('verification' in error for error in result['errors']))

    def test_invalid_task_contract_returns_blocked_without_index_error(self):
        """契约缺安全字段时即使报告没有任务行，也必须返回结构化 blocked。"""
        task = self.add_task()
        path = self.agents / 'Skills/nova-project-ui-create-view/references/contract.json'
        contract = json.loads(path.read_text())
        del contract['confirmation']
        path.write_text(json.dumps(contract))
        result = cap.describe(self.root, self.agents, task['id'])
        self.assertEqual('blocked', result['status'])
        self.assertTrue(any('confirmation' in error for error in result['errors']))
        listing = cap.inventory(self.root, self.agents, 'tasks', None, task['id'], 1, 0)
        self.assertEqual(('blocked', 'matched'), (listing['status'], listing['queryStatus']))
        self.assertTrue(any('confirmation' in error for error in listing['errors']))

    def test_missing_task_function_is_invalid_not_not_applicable(self):
        """Framework 中不存在的任务函数不能通过未安装范围豁免。"""
        task = self.add_task('Assets/Framework/Scripts/Absent.cs#Absent.Run()')
        result = cap.describe(self.root, self.agents, task['id'])
        self.assertEqual('blocked', result['status'])
        self.assertEqual('applicable', result['task']['applicability'])
        self.assertTrue(any('不存在的函数' in error for error in result['errors']))

    def test_rebuilt_check_needs_no_existing_snapshot_or_permanent_cache(self):
        """首次检出可显式全量检查，只使用自动清理的临时快照。"""
        (self.agents / 'api-index.jsonl').unlink()
        before = {p.relative_to(self.root): p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        with patch('nova_function_index.build_index', return_value=self.sources), \
                patch.object(api, 'open_index', side_effect=AssertionError('全量重建不得创建永久缓存')):
            result = cap.check_rebuilt(self.root, self.agents)
        self.assertTrue(result['valid'], result['errors'])
        self.assertEqual('not-performed', result['summary']['semanticReview'])
        after = {p.relative_to(self.root): p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        self.assertEqual(before, after)

    def test_python_line_range_must_match_normalized_body_hash(self):
        """Python CRLF 与生成器一致规范化，错误行范围或正文摘要必须拒绝。"""
        from nova_function_index import index_python
        path = self.source.with_suffix('.py')
        path.write_bytes(b'def run():\r\n    return 3\r\n')
        node = index_python(path, self.root)[0]
        self.assertEqual('def run():\n    return 3\n', cap._function_body(path, node))
        for changed in (dict(node, line=2), dict(node, sourceHash='0' * 64)):
            with self.assertRaisesRegex(ValueError, '行范围与正文指纹不一致'):
                cap._function_body(path, changed)

    def test_rebuilt_check_rejects_parse_issues_before_projection(self):
        """解析不完整必须阻断，不能把部分发现当作成功导航。"""
        with patch('nova_function_index.build_index', return_value={'parseIssues': ['incomplete branch']}), \
                patch.object(api, 'write_snapshot', side_effect=AssertionError('有解析问题不得投影')):
            with self.assertRaisesRegex(ValueError, 'AST 解析存在问题'):
                cap.check_rebuilt(self.root, self.agents)

    def test_cli_default_summary_and_explicit_full(self):
        """通过 argparse 验证默认摘要与显式 full 的实际 JSON 接线。"""
        prefix = ['--root', str(self.root), '--agents-root', str(self.agents)]
        def invoke(arguments):
            """捕获 CLI 输出并确认成功退出。"""
            stream = io.StringIO()
            with redirect_stdout(stream):
                self.assertEqual(0, cap.main(prefix + arguments))
            return json.loads(stream.getvalue())
        summary = invoke(['describe', self.node['id'], '--json'])
        full = invoke(['describe', self.node['id'], '--detail', 'full', '--json'])
        self.assertIsNone(summary['sourceBody'])
        self.assertEqual(self.body, full['sourceBody'])


if __name__ == '__main__':
    unittest.main()
