"""验证维护台导航、制作体系和项目详情。节点替身只覆盖渲染需要的 DOM 接口，不发出网络请求。"""

import json
from pathlib import Path
import re
import shutil
import subprocess
import unittest

from studio_catalog import SUPPORTED_VERSIONS
from studio_metrics import summarize


DOM = r"""
const assert = require("node:assert/strict");
class Node {
  constructor(tag) { this.tag = tag; this.children = []; this.isConnected = true; }
  dataset = {};
  style = { setProperty() {} };
  append(...items) { this.children.push(...items); }
  prepend(...items) { this.children.unshift(...items); }
  replaceChildren(...items) { this.children = items; }
  get textContent() { return this.children.map(x => x instanceof Node ? x.textContent : String(x)).join(" "); }
  set textContent(value) { this.replaceChildren(value); }
  get childElementCount() { return this.children.length; }
  get classList() { return { add: name => { this.className = ((this.className || "") + " " + name).trim(); } }; }
  addEventListener(type, callback) { this[type] = callback; }
  setAttribute(key, value) { this[key] = value; }
  removeAttribute(key) { delete this[key]; }
  toggleAttribute() {}
  *walk() {
    yield this;
    for (const child of this.children) if (child instanceof Node) yield* child.walk();
  }
  querySelector(tag) { return [...this.walk()].find(n => n.tag === tag); }
  row() { const entry = new Node("row"); this.append(entry); return entry; }
  createTHead() { return this.row(); }
  createTBody() { return this.row(); }
  insertRow() { return this.row(); }
  insertCell() { return this.row(); }
  showModal() { this.open = true; }
}
const nodes = {};
const document = {
  createElement: tag => new Node(tag),
  getElementById: id => nodes[id] ??= new Node(id),
  addEventListener() {},
};
const window = document;
const setInterval = () => {};
const fetch = () => new Promise(() => {});
"""

TEST = r"""
const flush = () => new Promise(resolve => setTimeout(resolve, 5));
const click = (page, label) => [...page.walk()].find(n => n.tag === "button" && n.textContent === label).click();
(async () => {
  data = { projects: fixture.projects };
  const pending = [];
  request = path => new Promise(resolve => pending.push({ path, resolve }));
  const page = studioPage();
  const slow = paintLists();
  assert.equal(pending[0].path, "/api/maintainer/studio?days=30");
  const team = page.children[0].children[1].querySelector("select");
  team.value = "A + B";
  team.change();
  const project = page.children[0].children[2].querySelector("select");
  project.value = "P1";
  project.change();
  assert.equal(pending[2].path, "/api/maintainer/studio?days=30&team=A+%2B+B&project=P1");
  pending[2].resolve(empty);
  await flush();
  pending[0].resolve(fixture);
  await slow;
  assert.match(page.textContent, /暂无可比数据/);
  assert.doesNotMatch(page.textContent, /1\/3|0%|100%|NaN|undefined/);
  click(page, "交付与评审");
  assert.doesNotMatch(page.textContent, /0%|100%|NaN|undefined/);
  const viewBox = new Node("main");
  studioFilters.section = "assets";
  viewBox.append(...studioSummary(fixture));
  await flush();
  assert.match(viewBox.textContent, /33\.3% · 1\/3/);
  assert.equal([...viewBox.walk()].filter(n => n.className === "studio-asset").length, 10);
  const search = viewBox.querySelector("input");
  search.value = "sprint-plan";
  search.input();
  await flush();
  assert.equal([...viewBox.walk()].filter(n => n.className === "studio-asset").length, 2);
  const category = viewBox.querySelector("select");
  category.value = "workflow";
  category.change();
  await flush();
  assert.equal([...viewBox.walk()].filter(n => n.className === "studio-asset").length, 1);
  click(viewBox, "sprint-plan");
  await flush();
  assert.match(byId("detail-body").textContent, /每周执行/);
  assert.match(byId("detail-body").textContent, /项目一/);
  assert.doesNotMatch(byId("detail-body").textContent, /项目二/);
  for (const [section, expected] of [["项目与团队", /项目一/], ["交付与评审", /首次阻断请求率/], ["观测缺口", /待认领/]]) {
    click(viewBox, section);
    await flush();
    assert.match(viewBox.textContent, expected);
    assert.doesNotMatch(viewBox.textContent, /NaN|undefined/);
  }
  process.stdout.write("ok");
})().catch(error => { console.error(error); process.exitCode = 1; });
"""


@unittest.skipUnless(shutil.which("node"), "需 Node.js 执行维护台脚本")
class StudioWebTest(unittest.TestCase):
    def test_navigation_and_workbench(self):
        """实际导航入口、巡检风险和卡片点击后的明细应与本轮计数一致。"""
        html = Path(__file__).with_name("web").joinpath("index.html").read_text(encoding="utf-8")
        views = re.findall(r'data-view="(\w+)"', html)
        self.assertEqual(views[:4], ["workbench", "projects", "issues", "alerts"])
        self.assertEqual(re.findall(r'class="nav-children"[^>]+aria-labelledby="nav-(\w+)"', html),
                         ["reports", "settings"])
        self.run_script(f"\nconst views={json.dumps(views)};\n" + r"""
(async () => {
  const nav = byId("nav");
  const entries = views.map(key => { const n = node("button"); n.dataset.view = key; return n; });
  nav.querySelectorAll = () => entries;
  window.scrollTo = () => {};
  refresh = () => {};
  for (const key of ["issues", "alerts", "studio", "analysis", "usage", "disk"]) {
    const entry = entries.find(n => n.dataset.view === key);
    assert(entry);
    nav.click({target: {closest: () => entry}});
    assert.equal(view, key);
    if (key === "issues" || key === "alerts") {
      assert.equal(byId("page-title").textContent, key === "issues" ? "问题" : "告警");
    }
    assert.deepEqual(entries.filter(n => n["aria-current"] === "page"), [entry]);
  }
  const projects = [
    {id:"a", name:"旧心跳", heartbeat_at:10, heartbeat_stale:true, cross_group:true, framework:"0.7.28"},
    {id:"b", name:"新心跳", heartbeat_at:100, framework:"0.7.28"},
    {id:"c", name:"无心跳", heartbeat_at:null, heartbeat_stale:true},
  ];
  const cards = [...projects, {id:"d", name:"待巡项目"}].map((p,i) => ({
    ...p, health:["high","healthy","low","unknown"][i], alerts:{high:i ? 0 : 2, medium:0, low:0}}));
  const overview = {cards, generated_at:100, summary:{projects:4, pending:1, stream_broken:1, no_heartbeat:1,
    high:2, cross_group:1, versions:{"0.7.28":2, unknown:2}, failures:{}}};
  const result = {projects, overview};
  const strip = node("div");
  const board = overviewPanel(result, strip);
  updatePatrolStatus(overview);
  assert.equal(byId("sidebar-status-text").textContent, "高危 · 1 个项目");
  const click = (box, label) => [...box.walk()].find(n => n.tag === "button" && n.textContent.startsWith(label)).click();
  assert.equal(strip.children.length, 4);
  assert.doesNotMatch(strip.textContent, /跨组/);
  click(board, "跨组项目");
  const [cross] = workbenchCollection(result, workbenchDetail);
  assert.match(cross.textContent, /旧心跳/);
  assert.doesNotMatch(cross.textContent, /新心跳|无心跳/);
  click(strip, "上报断流");
  const [broken, missing] = workbenchCollection(result, workbenchDetail);
  assert.match(broken.textContent, /断流 · 1 个项目.*旧心跳/);
  assert.match(missing.textContent, /从未收到心跳 · 1 个项目.*无心跳/);
  assert.doesNotMatch(broken.textContent + missing.textContent, /新心跳|待巡项目/);
  click(strip, "框架版本");
  const [versions] = workbenchCollection(result, workbenchDetail);
  assert.match(versions.textContent, /0.7.28 2 旧心跳 新心跳/);
  assert.match(versions.textContent, /版本待确认 2 无心跳 待巡项目/);
  unreadOnly.add("projects");
  filters.projectActivity = "24h";
  click(strip, "可见项目");
  assert.equal(view, "projects");
  assert(!unreadOnly.has("projects") && !filters.projectActivity && !workbenchDetail);
  Object.assign(alertFilters, {group:"ignored", project:"c"});
  listPages.set("alert-center", {page:3, size:10});
  click(strip, "高危告警");
  assert.equal(view, "alerts");
  data = {projects};
  const alert = {project:"a", severity:"high", current:true, observed_at:100};
  request = async () => ({generated_at:100, alerts:[
    {...alert,state:"resolved",title:"本轮已核销"}, {...alert,state:"ignored",title:"本轮已忽略"},
    {...alert,current:false,title:"历史高危"}, {...alert,severity:"low",title:"低级别"}]});
  const list = alertsPage();
  await new Promise(resolve => setTimeout(resolve, 10));
  assert.match(list.textContent, /本轮已核销.*本轮已忽略/);
  assert.doesNotMatch(list.textContent, /历史高危|低级别/);
  nav.click({target: {closest: () => entries.find(n => n.dataset.view === "alerts")}});
  assert.equal(workbenchDetail, "");
  assert.deepEqual(alertFilters, {...alertDefaults, group:"ignored", project:"c"});
  assert.equal(listPages.get("alert-center").page, 3);
  process.stdout.write("ok");
})().catch(error => { console.error(error); process.exitCode = 1; });
""")

    def test_studio_dashboard(self):
        """核对分母、筛选切换、过期请求、同名条目、趋势分组和其他报表的真实渲染代码。"""
        projects = [dict(id=f"P{i}", name="项目" + name, team="A + B") for i, name in enumerate("一二三", 1)]
        events = []
        for project, category, stage, outcome in [
            ("P1", "workflow", "read", "observed"), ("P1", "workflow", "execute", "success"),
            ("P2", "template", "read", "observed"), ("P3", "check", "execute", "ready"),
        ]:
            data = dict(framework=SUPPORTED_VERSIONS[-1], trace="a" * 32, category=category,
                        asset_id="qa" if category == "check" else "sprint-plan", stage=stage, outcome=outcome)
            events.append(dict(project_id=project, workspace="b" * 32, classification="local", id=f"{len(events):032x}",
                               observed_at=100, kind="studio_usage", data=data))
        fixture = summarize(projects, events, 1, 200)
        empty = summarize([], [], 1, 200)
        self.run_script(f"\nconst fixture={json.dumps(fixture)}, empty={json.dumps(empty)};\n" + TEST)

    def test_diagnosis_and_workspaces(self):
        """检查完整诊断、快速切换项目、两种下载格式和成员表缺值。"""
        self.run_script(r"""
(async () => {
  const flush = () => new Promise(resolve => setImmediate(resolve));
  const pending = [];
  request = path => new Promise(resolve => pending.push({ path, resolve }));
  const projects = [{id: "A", name: "甲"}, {id: "B", name: "乙"}];
  const box = diagnosisPanel(projects);
  const select = box.querySelector("select");
  select.value = "B";
  select.change();
  const path = "/api/maintainer/projects/B/diagnosis/internal";
  assert.deepEqual(pending.map(p => p.path), ["/api/maintainer/projects/A/diagnosis/internal", path]);
  const report = {framework: "0.7.30", conclusion: "需要跟进", health: "medium", settings: {limit: 5},
    checks: [{title: "跨组占比", status: "risk", action: "核对归属", summary: "涉及跨组", evidence: {active: 2}}]};
  pending[1].resolve(report);
  await flush();
  pending[0].resolve({...report, conclusion: "旧诊断"});
  await flush();
  assert.doesNotMatch(box.textContent, /报告用途|对外版|内部版|旧诊断/);
  assert.match(box.textContent, /需要跟进.*跨组占比.*核对归属/);
  assert.match(box.querySelector("pre").textContent, /"limit": 5[\s\S]*"active": 2/);
  assert.deepEqual([...box.walk()].filter(n => n.tag === "a").map(n => n.href), [path + ".md", path + ".json"]);
  request = async () => report;
  const detail = diagnosisPanel(projects, "B");
  await flush();
  assert.equal(detail.querySelector("select"), undefined);
  assert.equal(detail.querySelector("a").href, path + ".md");
  request = async () => ({alerts: [], workspaces: [
    {workspace: "abc", classification: "unclaimed", development_calls: 0, play_calls: 255887, last_seen: 100},
    {workspace: "xyz", classification: "cross-group"}]});
  const activity = projectActivityPanel("/projects/B");
  await flush();
  assert.doesNotMatch(activity.textContent, /NaN|undefined/);
  assert.match(activity.textContent, /待认领.*0.*255,887.*跨组访问.*xyz/);
  const counts = [...activity.walk()].filter(n => n["data-label"] === "开发");
  assert.deepEqual(counts.map(n => n.textContent), ["0", "—"]);
  assert.equal(activity.querySelector("time").dateTime, "1970-01-01T00:01:40.000Z");
  process.stdout.write("ok");
})().catch(error => { console.error(error); process.exitCode = 1; });
""")

    def test_period_charts_and_markdown(self):
        """区分项目、待办和事件，切换周期后忽略上一次请求。"""
        self.run_script(r"""
(async () => {
  const daily = Array.from({ length: 14 }, (_, i) => ({date: "2026-12-" + String(i+1).padStart(2, "0"),
    found: i === 1 ? 4 : 0, resolved: i === 13 ? 1 : 0, ignored: 0}));
  const alert = { project:"p", project_name:"项目甲", title:"心跳超时", rule:"stream-broken",
    severity:"high", state:"open", detail:"已超时" };
  const report = { through: 1000, overview:{ generated_at:900, cards:[
    {name:"项目甲", health:"high", alerts:{high:1, medium:1}}, {name:"项目乙", health:"unknown", alerts:{}}]},
    alerts:[alert, {...alert, severity:"medium", rule:"hook-trust", title:"钩子待授权"}],
    issue_counts:{ active:2, handled:5 }, projects:[], history:[], daily };
  const a = reportAnalysis(report);
  assert.equal(a.health.find(x => x.key === "high").count, 1);
  assert.equal(a.health.find(x => x.key === "unknown").count, 1);
  assert.match(a.advice, /项目甲.*2 条待办.*1 条为高危/);
  assert.deepEqual([a.found, a.resolved, a.peak.date], [4, 1, "2026-12-02"]);
  const md = periodMarkdown(report, a);
  assert.match(md, /最近 14 天/);
  assert.match(md, /高危.*1.*50%.*█/);
  assert.equal(md.match(/^\| 2026-12-/gm).length, 14);
  const empty = {...report, overview:{cards:[], generated_at:null}, alerts:[],
    daily:daily.slice(0,7).map(d => ({...d, found:0}))};
  assert.doesNotMatch(periodMarkdown(empty, reportAnalysis(empty)), /undefined|NaN|Infinity/);
  const pending = [];
  request = path => new Promise(resolve => pending.push({path, resolve}));
  const panel = periodPanel();
  const range = panel.querySelector("select");
  range.value = "14";
  range.change();
  assert(panel.querySelector("button").disabled);
  assert.deepEqual(pending.map(p => p.path), [7,14].map(n => "/api/maintainer/period-report?days=" + n));
  pending[1].resolve(report);
  await new Promise(resolve => setImmediate(resolve));
  pending[0].resolve(empty);
  await new Promise(resolve => setImmediate(resolve));
  assert.equal([...panel.walk()].filter(n => n.className === "plot-day").length, 14);
  assert(panel.textContent.includes(a.advice));
  assert(!panel.querySelector("button").disabled);
  process.stdout.write("ok");
})().catch(error => { console.error(error); process.exitCode = 1; });
""")

    def run_script(self, test):
        app = Path(__file__).with_name("web").joinpath("app.js").read_text(encoding="utf-8")
        script = DOM + app + test
        process = subprocess.run(["node", "--input-type=commonjs", "-"], input=script, capture_output=True,
                                 encoding="utf-8", timeout=15)
        self.assertEqual(process.returncode, 0, process.stderr[-2000:])
        self.assertEqual(process.stdout, "ok")
