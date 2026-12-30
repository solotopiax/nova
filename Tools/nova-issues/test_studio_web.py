"""验证维护台导航、制作体系和项目详情。节点替身只覆盖渲染需要的 DOM 接口，不发出网络请求。"""

import json
from pathlib import Path
import re
import shutil
import subprocess
import unittest

from studio_catalog import SUPPORTED_VERSIONS
from studio_metrics import summarize
from usage_analysis import usage_breakdown


DOM = r"""
const assert = require("node:assert/strict");
class Node {
  constructor(tag) { this.tag = tag; this.children = []; this.isConnected = true; if (tag === "input") this.value = ""; }
  dataset = {};
  style = { setProperty() {} };
  append(...items) { this.children.push(...items); }
  prepend(...items) { this.children.unshift(...items); }
  replaceChildren(...items) { this.children = items; }
  get textContent() { return this.children.map(x => x instanceof Node ? x.textContent : String(x)).join(" "); }
  set textContent(value) { this.replaceChildren(value); }
  get childElementCount() { return this.children.length; }
  get firstElementChild() { return this.children[0]; }
  get firstChild() { return this.children[0]; }
  get lastElementChild() { return this.children.at(-1); }
  // 表头排序后核对焦点跟随新列，其他可交互节点可覆盖此方法。
  focus() { document.activeElement = this; }
  closest() { return null; }
  contains(node) { return [...this.walk()].includes(node); }
  querySelectorAll(tags) { return [...this.walk()].filter(n => tags.split(", ").includes(n.tag)); }
  get classList() { return { add: name => { this.className = ((this.className || "") + " " + name).trim(); },
    toggle: (name, show) => { const parts = new Set((this.className || "").split(" "));
      if (show) parts.add(name); else parts.delete(name); this.className = [...parts].join(" ").trim(); } }; }
  addEventListener(type, callback) { this[type] = callback; }
  setAttribute(key, value) { this[key] = value; }
  removeAttribute(key) { delete this[key]; }
  toggleAttribute() {}
  *walk() {
    yield this;
    for (const child of this.children) if (child instanceof Node) yield* child.walk();
  }
  querySelector(selector) {
    return [...this.walk()].find(n => selector.startsWith(".")
      ? n.className?.split(" ").includes(selector.slice(1)) : n.tag === selector);
  }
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
  createElementNS: (ns, tag) => new Node(tag),
  getElementById: id => nodes[id] ??= new Node(id),
  addEventListener(type, handler) { if (type === "popstate") this.popstate = handler; },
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
  const project = page.children[0].children[2];
  const check = (field, value, checked) => {
    const input = value ? field.querySelector(".timeline-choices").querySelectorAll("input").find(i => i.value === value)
      : field.querySelector(".usage-select-all").querySelector("input");
    input.checked = checked;
    input.change();
  };
  check(project, "", false);
  assert.match(page.textContent, /请至少选择一个项目/);
  assert.equal(pending.length, 2);
  check(project, "P1", true);
  assert.equal(pending[2].path, "/api/maintainer/studio?days=30&team=A+%2B+B&project=P1");
  pending[2].resolve(empty);
  await flush();
  pending[0].resolve(fixture);
  await slow;
  assert.match(page.textContent, /暂无可比数据/);
  assert.doesNotMatch(page.textContent, /1\/3|0%|100%|NaN|undefined/);
  const framework = page.children[0].children[3];
  assert.equal(framework.querySelector("summary").textContent, "全部版本");
  const details = page.querySelector(".studio-details");
  assert.equal(details.open, false);
  assert.match(details.firstChild.textContent, /^详细分析.*能力清单/);
  details.open = true;
  details.toggle();
  const refreshVersions = paintLists();
  pending.at(-1).resolve({...fixture, frameworks:["0.7.35","0.7.30","__unknown__"]});
  await refreshVersions;
  assert.equal(page.querySelector(".studio-details").open, true);
  assert.match(framework.textContent, /全部版本.*0\.7\.35.*0\.7\.30.*版本待核实/);
  const titles = [...page.walk()].filter(n => n.className === "studio-metric");
  assert.deepEqual(titles.slice(0,11).map(n => n.textContent),
    ["类别","条目","完整覆盖 / 活跃项目","部分覆盖","不支持","待核实","查阅","选用","执行","交付","渗透率 · 采用 / 可观测"]);
  assert(titles.every(n => n["aria-description"]?.length > 12));
  assert.match(titles[2]["aria-description"], /分子.*全部条目.*分母/);
  assert.match(titles[10]["aria-description"], /采用证据.*观测回执/);
  assert.match(titles.find((n,i) => i > 10 && n.textContent === titles[2].textContent)["aria-description"], /这一项/);
  check(project, "P2", true);
  check(framework, "", false);
  check(framework, "0.7.35", true);
  const stale = pending.at(-1);
  check(framework, "0.7.30", true);
  assert.match(pending.at(-1).path, /project=P1&project=P2&framework=0.7.35&framework=0.7.30$/);
  pending.at(-1).resolve({...fixture, selected_frameworks:["0.7.35","0.7.30"], frameworks:["0.7.35","0.7.30","__unknown__"]});
  await flush();
  assert.equal(framework.querySelector("summary").textContent, "0.7.35 等 2 项");
  assert.equal(project.querySelector("summary").textContent, "项目一 等 2 项");
  check(project, "P2", false);
  check(framework, "0.7.35", false);
  assert.equal(pending.at(-1).path, "/api/maintainer/studio?days=30&team=A+%2B+B&project=P1&framework=0.7.30");
  pending.at(-1).resolve({...empty, framework:"0.7.30", selected_frameworks:["0.7.30"], catalog_framework:"0.7.30"});
  await flush();
  stale.resolve({...fixture, framework:"0.7.35"});
  await flush();
  assert.deepEqual(studioFilters.frameworks, ["0.7.30"]);
  assert.match(framework.textContent, /0\.7\.30（暂无记录）/);
  assert.match(page.textContent, /对照 Nova 0\.7\.30/);
  click(page, "入口与选用");
  assert.match(page.textContent, /工作流结果 · 0\.7\.30/);
  assert.doesNotMatch(page.textContent, /工作流结果 · 全部版本/);
  assert.match(page.textContent, /未见可核实的专门制作入口版本/);
  assert.match(page.textContent, /缺观测回执/);
  assert.doesNotMatch(page.textContent, /0%|100%|NaN|undefined/);
  click(page, "交付与评审");
  assert.doesNotMatch(page.textContent, /0%|100%|NaN|undefined/);
  check(framework, "", true);
  assert.equal(pending.at(-1).path, "/api/maintainer/studio?days=30&team=A+%2B+B&project=P1");
  pending.at(-1).resolve(empty);
  await flush();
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
  const matches = () => [...viewBox.walk()].filter(n => n.className === "studio-asset")
    .map(n => [n.querySelector("button").textContent, n.querySelector("small").textContent]);
  // 搜索按子串匹配。正式目录中同名工作流与模板、排期入口都应保留各自的类别。
  assert.deepEqual(matches().sort(), [
    ["sprint-plan", studioCategories.workflow],
    ["sprint-plan", studioCategories.template],
    ["nova-project-game-sprint-planning", studioCategories.skill],
  ].sort());
  const category = viewBox.querySelector("select");
  category.value = "workflow";
  category.change();
  await flush();
  assert.deepEqual(matches(), [["sprint-plan", studioCategories.workflow]]);
  click(viewBox, "sprint-plan");
  await flush();
  assert.match(byId("detail-body").textContent, /每周执行/);
  assert.match(byId("detail-body").textContent, /项目一/);
  assert.doesNotMatch(byId("detail-body").textContent, /项目二/);
  click(viewBox, "入口与选用");
  assert.match(viewBox.textContent, /实际执行 1 项/);
  assert.match(viewBox.textContent, /确认里程碑交付 0 项/);
  const routing = {available:3, observable:2, reporting:1, dedicated:4, general:2,
    read_suggested:2, read_other:1, read_without_hint:1, read_rate:0.5,
    linked:5, with_dedicated:3, with_general:1, without_hint:1, unlinked:2, prompt_coverage:0.6};
  const screen = studioRouting({...fixture, routing})[0];
  assert.match(screen.textContent, /当前服务尚未提供提示后选用率/);
  const after = {observed:2, missing:2, selected:1, selected_without_observation:2,
    started:1, executed:1, delivered:0, selection_rate:.5};
  const withFollowUp = studioRouting({...fixture, routing:{...routing, after_hint:after}})[0].textContent;
  assert.match(withFollowUp, /提示时已有当日观测 2 轮/);
  assert.match(withFollowUp, /其中另有选用回执 2 轮/);
  assert.match(withFollowUp, /提示后选用率 50% · 1\/2/);
  assert.match(withFollowUp, /取得里程碑确认 0 轮/);
  assert.match(withFollowUp, /专门提示覆盖率 60% · 3\/5/);
  const noObserved = studioRouting({...fixture, routing:{...routing, after_hint:{...after,
    observed:0, missing:4, selected:0, selected_without_observation:3, started:0, executed:0, selection_rate:null}}})[0];
  assert.match(noObserved.textContent, /提示后选用率 暂无可比数据/);
  assert.match(noObserved.textContent, /取得里程碑确认 暂无可比数据/);
  assert.doesNotMatch(noObserved.textContent, /NaN|undefined|0\/0/);
  assert.match(screen.textContent, /专门提示覆盖率 60% · 3\/5/);
  assert.match(screen.textContent, /建议入口查阅率 50% · 2\/4/);
  assert.match(screen.textContent, /提示后未见查阅 1 轮/);
  assert.match(screen.textContent, /无专门提示也有查阅 1 轮/);
  assert.match(screen.textContent, /仅提示通用研发入口 2 轮/);
  assert.match(screen.textContent, /未关联提交的选用 2 个编号/);
  assert.match(screen.textContent, /当前服务尚未提供选用一致性统计/);
  assert.doesNotMatch(screen.textContent, /NaN|undefined/);
  assert.equal(studioRouting({...fixture, routing}).length, 1);
  const current = {framework:"0.7.35", available:1, reporting:1, observable:1, submissions:8,
    dedicated:4, general:2, other:2, dedicated_rate:0.5, read_suggested:2, linked:5, with_dedicated:3};
  const silent = {framework:"0.7.33", available:1, reporting:0, observable:0, submissions:0,
    dedicated:0, general:0, other:0, dedicated_rate:null, read_suggested:0, linked:0, with_dedicated:0};
  const zero = {...silent, framework:"0.7.34", reporting:1, submissions:3, other:3, dedicated_rate:0};
  const [totals, versions] = studioRouting({...fixture, routing:{...routing, submissions:11, other:5,
    versions:[current, zero, silent]}});
  assert.match(totals.textContent, /可核实的提交 11 轮/);
  assert.match(versions.textContent, /0\.7\.35.*50% · 4\/8.*3 \/ 5 轮/);
  assert.match(versions.textContent, /0\.7\.34.*0% · 0\/3.*缺观测回执/);
  assert.match(versions.textContent, /0\.7\.33.*缺提交记录/);
  assert.doesNotMatch(versions.textContent, /NaN|undefined|0\/0/);
  const agreement = {full:1, partial:1, changed:1, unknown:1, full_rate:1/3};
  const compared = studioRouting({...fixture, routing:{...routing, with_dedicated:4, linked:6,
    prompt_coverage:4/6, agreement}})[0].textContent;
  assert.match(compared, /完全一致 1 轮/);
  assert.match(compared, /部分一致 1 轮/);
  assert.match(compared, /全部改选 1 轮/);
  assert.match(compared, /归属未知，无法判断 1 轮/);
  assert.match(compared, /完全一致率 [^ ]+ · 1\/3/);
  assert.match(compared, /一致率不能判断推荐是否正确/);
  assert.doesNotMatch(compared, /NaN|undefined/);
  const missing = studioRouting({...fixture, routing:{...routing,
    agreement:{full:0, partial:0, changed:0, unknown:3, full_rate:null}}})[0].textContent;
  assert.match(missing, /归属未知，无法判断 3 轮/);
  assert.match(missing, /完全一致率 暂无可比数据/);
  const unobserved = studioRouting({...fixture, routing:{...routing, reporting:0, observable:0,
    linked:0, prompt_coverage:null}})[0];
  assert.match(unobserved.textContent, /缺提交记录/);
  assert.match(unobserved.textContent, /专门提示覆盖率 暂无可比数据/);
  assert.match(studioRouting({...fixture, routing:undefined})[0].textContent, /服务尚未提供入口统计/);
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
    def test_comparison_default_sort_categories_and_refresh(self):
        """默认按制作方向比较，切换指标、分组与后台刷新均保留当前选择。"""
        self.run_script(r"""
const sample = {submissions:100, dedicated:8, observed:4, selected:1, started:0, observable:3, adopted:1};
const directions = [
  {...sample, asset_id:"nova-project-game-prototype", dedicated:1, observed:1, started:1},
  {...sample, asset_id:"nova-project-game-design-balance"},
  {...sample, asset_id:"nova-project-game-qa-testing", dedicated:0, observed:0, selected:0, adopted:0},
];
const result = {active:3, routing:{submissions:100, dedicated:9}, comparison:{directions,
  categories:{skill:{submissions:100, dedicated:49}, workflow:sample,
    genre:{observed:4, selected:2, started:1}, template:{observed:4, selected:0, started:0}}},
  categories:Object.keys(studioCategories).map(category => ({category, observable:3, adopted:0}))};
const page = new Node("main");
page.append(...studioOverview(result));
const tiles = page.querySelector(".studio-indicators").children;
const tabs = page.querySelector(".studio-views").children;
const grid = () => page.querySelector(".studio-comparison").querySelector("table");
assert.equal(tabs[0]["aria-pressed"], "true");
assert.match(grid().textContent, /玩法、关卡与数值平衡.*8% 8\/100 轮.*25% 1\/4 轮.*0% 0\/1 轮.*33\.3% 1\/3 个项目.*玩法探索与可玩原型/);
assert.match(grid().textContent, /测试计划与质量验收.*0% 0\/100 轮.*—.*—.*0% 0\/3 个项目/);
assert.doesNotMatch(page.textContent, /每日触发率|NaN|undefined/);
grid().querySelectorAll("button")[1].click();
assert.equal(document.activeElement, grid().querySelectorAll("button")[1]);
assert.equal(tiles[1]["aria-pressed"], "true");
tiles[2].click();
assert.equal(grid().querySelectorAll("th")[3]["aria-sort"], "descending");
assert.match(grid().textContent, /玩法探索与可玩原型.*100% 1\/1 轮.*玩法、关卡与数值平衡.*测试计划与质量验收/);
tabs[1].click();
assert.equal(tabs[1]["aria-pressed"], "true");
assert.equal(grid().lastElementChild.children.length, 6);
assert.match(grid().textContent, /玩法品类卡.*无独立提示.*50% 2\/4 轮.*50% 1\/2 轮/);
assert.match(grid().textContent, /项目技能.*49% 49\/100 轮.*无独立选用/);
assert.match(grid().textContent, /制作模板.*无独立提示.*0% 0\/4 轮.*—/);
page.replaceChildren(...studioOverview(result));
assert.equal(page.querySelector(".studio-views").children[1]["aria-pressed"], "true");
assert.equal(grid().querySelectorAll("th")[3]["aria-sort"], "descending");
page.querySelector(".studio-views").children[0].click();
page.replaceChildren(...studioOverview({...result, comparison:{directions:[]}}));
assert.match(page.textContent, /所选版本没有专门制作入口/);
process.stdout.write("ok");
""")

    def test_studio_contribution_rates_include_zeros_and_disambiguate_projects(self):
        """点击方向或类别的数值，按该指标的分母展开项目，区分项目内比例和贡献占比。"""
        self.run_script(r"""
const projects = [
  {id:"p1", name:"同名", team:"A", submissions:4, dedicated:1, observable:1, adopted:0},
  {id:"p2", name:"同名", team:"B", submissions:3, dedicated:2, observable:1, adopted:1},
  {id:"p3", name:"未触发", submissions:3, dedicated:0, observable:0, adopted:0},
  {id:"p4", name:"无样本", submissions:0, dedicated:0, observable:0, adopted:0},
];
const row = {asset_id:"nova-project-game-design-balance", submissions:10, dedicated:3, observable:2, adopted:1, projects};
const result = {selected_frameworks:["0.7.36","0.7.35"], categories:[{category:"skill", observable:2, adopted:1}],
  comparison:{directions:[row], categories:{skill:{submissions:10,dedicated:3,projects}}}};
const buttons = byCategory => studioComparison(result, studioIndicators[0], byCategory, () => {})
  .querySelectorAll("button").filter(b => b["aria-haspopup"] === "dialog");
const cells = buttons(false);
assert.equal(cells.length,2);
cells[0].click();
assert.match(byId("detail-title").textContent, /玩法、关卡与数值平衡 · 触发率 · 项目贡献/);
const body = byId("detail-body");
assert.match(body.textContent, /0\.7\.36、0\.7\.35.*30% · 3\/10 轮/);
assert.match(body.textContent, /同名（p2） B 2 3 66\.7% 66\.7%.*同名（p1） A 1 4 25% 33\.3%.*未触发 未设置团队 0 3 0% 0%/);
assert.doesNotMatch(body.textContent, /无样本|NaN/);
buttons(true)[1].click();
assert.match(byId("detail-title").textContent, /项目技能 · 项目渗透率/);
assert.match(body.textContent, /同名（p2） B 已采用 100%.*同名（p1） A 未采用 0%/);
assert.doesNotMatch(body.textContent, /未触发|无样本/);
row.dedicated = 0;
projects.forEach(p => { p.dedicated = 0; });
buttons(false)[0].click();
assert.match(body.textContent, /同名（p1） A 0 4 0% —/);
process.stdout.write("ok");
""")

    def test_overview_turns_missing_evidence_and_version_comparison(self):
        """首页以同轮的提示、明确选用和确认开始为准。缺少观测时不套用全部提示数。"""
        self.run_script(r"""
const sample = {submissions:139, dedicated:9, observed:4, selected:2, started:1, adopted:0, observable:1};
const result = {active:5, observable:1, adopted:0, routing:{reporting:3, submissions:139, dedicated:9,
  after_hint:{observed:4, missing:5, selected:2, started:1, executed:0, selected_without_observation:1}},
  overview:{daily:[{...sample, date:"2026-12-15"}, {date:"2026-12-16", submissions:0}],
    versions:[{framework:"0.7.35", ...sample}, {framework:"0.7.34", submissions:0}]}};
const page = new Node("main");
page.append(...studioOverview(result));
const tiles = page.querySelector(".studio-indicators").children;
assert.deepEqual(tiles.map(t => t.children[1].textContent), ["6.5%", "50%", "50%", "0%"]);
assert.deepEqual(tiles.map(t => t.children[2].textContent), ["9/139 轮", "2/4 轮", "1/2 轮", "0/1 个项目"]);
assert(tiles.every(t => t["aria-description"].length > 12));
assert.match(page.textContent, /5 轮缺少提示时的观测记录.*1 轮有选用回执/);
assert.match(page.textContent, /Nova 版本对比.*0\.7\.35.*6\.5%.*0\.7\.34.*—/);
assert.match(page.textContent, /当前服务尚未提供能力对比/);
page.querySelector(".studio-views").children[2].click();
assert.match(page.textContent, /每日触发率.*2026-12-15 · 触发率 6\.5%/);
tiles[1].click();
assert.equal(tiles[1]["aria-pressed"], "true");
assert.equal(tiles[0]["aria-pressed"], "false");
assert.match(page.textContent, /每日激活率.*激活率 50% · 2\/4 轮/);
const points = [...page.walk()].filter(n => n.className === "plot-day");
points[1].focus();
assert.match(page.textContent, /2026-12-16 · 激活率 — · 暂无可观测提示/);
const old = new Node("main");
old.append(...studioOverview({...result, routing:{submissions:139, dedicated:9, with_dedicated:1}, overview:null}));
assert.match(old.textContent, /6\.5%.*暂无可观测提示.*服务尚未提供/);
assert.doesNotMatch(old.textContent, /11\.1%|100%|NaN|undefined|版本对比/);
process.stdout.write("ok");
""")

    def test_studio_metric_tooltip(self):
        """验证指针和键盘提示共用定位逻辑，移出后解除描述引用，右边缘不超出视口。"""
        self.run_script(r"""
const grid = studioMetricsTable(["渗透率 · 采用 / 可观测"], [["0% · 0/1"]]);
const trigger = grid.querySelector("button");
let hint = null;
document.getElementById = id => id === "usage-operation-hint" ? hint : nodes[id];
document.documentElement = { clientWidth: 800 };
window.innerHeight = 500;
window.innerWidth = 800;
grid.getBoundingClientRect = () => ({left:0, right:800});
trigger.getBoundingClientRect = () => ({left:650, right:780, top:430, bottom:460, width:130});
trigger.closest = selector => selector.includes(".studio-metric") ? trigger : null;
trigger.hasAttribute = key => key in trigger;
trigger.getAttribute = key => trigger[key];
trigger.after = node => {
  hint = node;
  Object.assign(hint, {previousElementSibling:trigger, offsetWidth:320, offsetHeight:80,
    closest: () => grid, remove: () => { hint = null; }});
};
for (const [enter, leave] of [["pointerover","pointerout"],["focusin","focusout"]]) {
  grid[enter]({target:trigger});
  assert.equal(hint.role, "tooltip");
  assert.equal(hint.id, trigger["aria-describedby"]);
  assert.match(hint.textContent, /采用证据.*0\/1/);
  assert.deepEqual([hint.style.left, hint.style.top], ["472px", "350px"]);
  grid[leave]({type:leave, relatedTarget:null});
  assert.equal(hint, null);
  assert.equal(trigger["aria-describedby"], undefined);
}
process.stdout.write("ok");
""")

    def test_recent_issues_below_list_have_independent_scope_and_detail_receipts(self):
        """最近历史不受待处理、仅未读和分页限制，切换项目后忽略迟到的旧数据。"""
        self.run_script(r"""
(async () => {
  data = {projects:[{id:"a",name:"项目甲"}], activity:{latest:7}};
  unreadOnly.add("issues");
  filters.search = " 阶段 ";
  const requests = [];
  request = path => new Promise(resolve => requests.push({path, resolve}));
  const [main, recent] = issuesPage();
  const flush = () => new Promise(resolve => setTimeout(resolve, 5));
  paintLists();
  await flush();
  assert(main.querySelector(".pagination"));
  assert.match(recent.textContent, /最近历史/);
  assert.equal(requests.length, 1);
  const project = main.querySelector(".issue-filter-fields").querySelector("select");
  project.value = "a";
  project.change();
  await flush();
  const url = new URL(requests[1].path, "http://localhost");
  assert.equal(url.pathname, "/api/maintainer/issues/recent");
  assert.deepEqual(Object.fromEntries(url.searchParams), {q:"阶段",project:"a"});
  unreadRows.issues = new Map([["9",[6,8]]]);
  requests[1].resolve({issues:[{id:9, title:"启动阶段", status:"closed", recurred:true,
    note:"处理说明", actor:"taoye", handled_at:3600}]});
  requests[0].resolve({issues:[]});
  await flush();
  assert.match(recent.textContent, /#9.*启动阶段.*处理说明.*已处理.*处理后有新发生.*taoye.*09:00/);
  assert.equal(recent.querySelectorAll("input").length, 0);
  let opened;
  openIssue = (id, ids) => opened = [id, ids];
  recent.querySelector("button").click();
  assert.deepEqual(opened, [9,[6]]);
  assert.match(recentIssueRows([]).textContent, /暂无符合条件的已处理问题/);
  process.stdout.write("ok");
})().catch(error => { console.error(error); process.exitCode = 1; });
""")

    def test_issue_project_progress_and_workspace_evidence(self):
        """跟进提示不改变两个处理选项，项目跳转前保护草稿，重复项目名仍能区分。"""
        self.run_script(r"""
document.querySelector = () => null;
data = {activity:{latest:7}};
assert.deepEqual(statusNames, {open:"待处理", closed:"已处理"});
const w = {workspace:"abcdef123456", current_version:"3.0.0", reported_versions:["1.0.0"],
  source:"heartbeat", current_at:3600, last_seen:60, follow_up:"verify", occurrences:2};
const projects = Array.from({length:7}, (_,i) => ({name:"同名项目", id:"project-"+i,
  follow_up:"verify", workspaces:[w], occurrences:2, last_seen:60}));
const box = affectedProjects(projects, {package_id:"com.solotopia.nova.framework", fixed_version:"3.0.0"});
assert.match(box.textContent, /修复版本 3.0.0/);
assert.match(box.textContent, /已升级，待验证/);
assert.match(box.textContent, /同名项目 · project-0/);
assert.doesNotMatch(box.textContent, /project-6/);
box.lastElementChild.click();
assert.match(box.textContent, /同名项目 · project-6/);
const name = box.querySelector(".affected-name").querySelector("button");
let destination = null;
openProject = id => destination = id;
dialogHasEdits = () => true;
window.confirm = () => false;
name.click();
assert.equal(destination, null);
dialogHasEdits = null;
name.click();
assert.equal(destination, "project-0");
const detail = workspaceEvidence([w, {...w, log:true, follow_up:"recurred", verification:"partial",
  verified_at:3700, recurrence:{at:30, version:"3.0.1"}}]);
assert.match(detail.textContent, /心跳确认于 .*09:00:00/);
assert.match(detail.textContent, /日志补采于/);
assert.match(detail.textContent, /触发提醒的版本 3.0.1/);
assert.match(detail.textContent, /复验覆盖不足/);
assert.match(detail.textContent, /疑似复发/);
assert.doesNotMatch(detail.textContent, /undefined|NaN/);
process.stdout.write("ok");
""")

    def test_collapsed_compilation_batch_all_pages_and_code_scope(self):
        """工作台和问题页的折叠组都有入口，跨页按编号提交，只确认对应未读。"""
        self.run_script(r"""
(async () => {
  document.querySelector = () => null;
  globalThis.setTimeout = () => {};
  data = {activity:{latest:20}, assignees:["taoye"]};
  unreadRows.issues = new Map([["1",[10,21]],["2",[11]],["339",[12]]]);
  const members = Array.from({length:338}, (_, i) => ({id:i+1, revision:3,
    code:"unity." + (i % 2 ? "CS0234" : "CS0246") + ".location" + i}));
  const group = {project_id:"p", name:"甲", key:"k", workspace:"ws", kind:"round",
    members, codes:{CS0234:169,CS0246:169}, packages:[], compilation:{origin:"callback", at:5, state:"pending"}};
  let submit, editor, requestBody, read, refreshed;
  issueForm = (_, accounts, run) => {
    assert.deepEqual(accounts, ["taoye"]);
    submit = run;
    editor = {form:node("form"), save:node("button")};
    return editor;
  };
  openDialog = () => {};
  detailReceipt = (section, key, ids) => ({current:()=>true, confirm:()=>{read=ids;}});
  refresh = () => {refreshed=true;};
  request = async (path, body) => {
    assert.equal(path, "/api/maintainer/issues/batch");
    requestBody = body;
    return {count:body.issues.length};
  };
  const preview = compilationGroup(group);
  preview.querySelector(".compilation-edit").click({preventDefault() {}});
  assert(!preview.open && !requestBody);
  assert.match(editor.save.textContent, /338/);
  await submit({status:"closed"},editor.form);
  assert.equal(requestBody.issues.length,338);
  assert.deepEqual(requestBody.compilation,{project_id:"p", through:20});
  assert.deepEqual(read,[10,11]);
  assert(refreshed);
  let message;
  const list = compilationGroup(group, text => {message=text;});
  list.querySelector(".compilation-edit").click({preventDefault() {}});
  const code = editor.form.querySelector("select");
  code.value = "CS0246";
  code.change();
  assert.match(editor.save.textContent, /169/);
  await submit({assignee:"taoye"},editor.form);
  assert.deepEqual(requestBody.issues,members.filter(m=>m.id%2).map(({id,revision})=>({id,revision})));
  assert.deepEqual(read,[10]);
  assert.match(message,/169/);
  process.stdout.write("ok");
})().catch(error => { console.error(error); process.exitCode=1; });
""")

    def test_compilation_projects_and_issue_hierarchy(self):
        """同一项目的分组相邻，同名项目分开，普通问题不隶属于任意编译组。"""
        self.run_script(r"""
document.querySelector = () => null;
data = {activity:{latest:20}};
unreadRows.issues = new Map([["2", [10]], ["3", [11]]]);
const item = id => ({id, title:"问题" + id, status:"open", projects:1, occurrences:1, last_seen:50});
const group = (project_id, ids) => ({
  project_id, name:"同名项目", workspace:"cafe", key:String(ids[0]), kind:"legacy",
  members:ids.map(item), codes:{CS0246:ids.length}, packages:[], assemblies:[],
  compilation:{origin:"unknown", state:"unknown", at:50}
});
const items = [group("one", [2,3]), item(4), group("two", [5]), group("one", [6])];
const result = selectableIssueRows(items, () => {});
const projects = result.querySelectorAll("h4");
assert.equal(projects.length, 2);
assert.match(projects[0].textContent, /同名项目.*one.*2 组.*3 个问题/);
assert.match(projects[1].textContent, /同名项目.*two.*1 组.*1 个问题/);
assert.match(result.lastElementChild.textContent, /其他问题.*#4/);
const groups = result.querySelectorAll("details");
assert.deepEqual(groups.map(g => g.dataset.liveKey), ["compile-2", "compile-6", "compile-5"]);
assert.match(groups[0].textContent, /2 个未读/);
assert.doesNotMatch(groups[0].textContent, /#2/);
groups[0].open = true;
groups[0].toggle();
assert.match(groups[0].textContent, /2 个未读.*组内问题.*#2.*#3/);
assert.doesNotMatch(groups[0].textContent, /#4|#5|#6/);
assert.equal(groups[1].querySelector("table"), undefined);
process.stdout.write("ok");
""")

    def test_project_detail_screening_and_delete(self):
        self.run_script(r"""
(async () => {
  const project = {id:"project-a", name:"ColorWindow"};
  const path = "/api/maintainer/projects/project-a";
  const footer = recordActions(path, projectDeletionMessage(project.name, project.id), {screenProject: project});
  const buttons = footer.querySelectorAll("button");
  assert.deepEqual(buttons.map(n => n.textContent), ["屏蔽", "删除"]);
  const [screen, remove] = buttons;
  const calls = [];
  byId("details").open = true;
  dismissDetails = () => calls.push("close");
  refresh = async force => calls.push(["refresh", force]);
  window.confirm = msg => { assert.match(msg, /ColorWindow.*project-a.*无法撤销/s); return false; };
  request = async (url, body, method) => {
    assert(screen.disabled && remove.disabled);
    calls.push([url, body, method]);
    if (calls.length === 1) throw new Error("项目状态已变化");
  };
  await remove.click();
  assert.deepEqual(calls, []);
  await screen.click();
  assert.match(footer.querySelector(".error").textContent, /项目状态已变化/);
  assert(!screen.disabled && !remove.disabled);
  await screen.click();
  const post = [path + "/screening", {screened:true, previous_screened:false}, undefined];
  assert.deepEqual(calls, [post, post, "close", ["refresh", true]]);
  assert.deepEqual(recordActions("issue", "确认删除").querySelectorAll("button").map(n => n.textContent), ["删除"]);
  process.stdout.write("ok");
})().catch(error => { console.error(error); process.exitCode = 1; });
""")

    def test_screened_project_delete_column(self):
        self.run_script(r"""
(async () => {
  const list = screenedProjectRows([{name:"Consumer", id:"same-a"}, {name:"Consumer", id:"same-b"}]);
  const buttons = [...list.walk()].filter(n => n.tag === "button");
  assert.deepEqual(buttons.map(n => n.textContent), ["解除屏蔽", "删除项目", "解除屏蔽", "删除项目"]);
  const [,, restore, remove] = buttons;
  assert.equal(remove.className, "danger");
  const calls = [];
  request = async (path, body, method) => calls.push([method, path]);
  refresh = async force => calls.push(["refresh", force]);
  window.confirm = message => {
    assert.match(message, /Consumer.*same-b.*无法撤销/s);
    return false;
  };
  await remove.click();
  assert.deepEqual(calls, []);
  window.confirm = () => true;
  await remove.click();
  assert(restore.disabled && remove.disabled);
  assert.deepEqual(calls, [["DELETE", "/api/maintainer/screened-projects/same-b"], ["refresh", true]]);
  process.stdout.write("ok");
})().catch(error => { console.error(error); process.exitCode = 1; });
""")

    def test_project_activity_groups_devices_within_member_and_keeps_workspace_actions(self):
        """共用设备、同名成员、缺标识和设备变更不串组，刷新后保留展开和工作区改绑入口。"""
        self.run_script(r"""
(async () => {
  const id = "abcde123" + "f".repeat(24);
  const row = {member_id:1, reporter:"original", alias:"小明", classification:"local", member_team:"团队甲",
    device_id:id, os:"windows", development_calls:2, play_calls:1000, last_used:100, last_seen:150};
  const workspaces = [
    {...row, workspace:"one"}, {...row, workspace:"two", development_calls:3, last_used:120},
    {...row, workspace:"third", device_id:"76543210" + "1".repeat(24), os:"macos", last_seen:180},
    {...row, workspace:"old", device_id:null}, {...row, workspace:"moved", device_conflict:1, device_id:null},
    {...row, workspace:"shared", member_id:2, reporter:"other"},
    {...row, workspace:"external", member_id:3, reporter:"cross", classification:"cross-group"},
    {workspace:"pending", classification:"unclaimed"}, {workspace:"unknown", classification:"unclaimed"},
    {workspace:"legacy1", reporter:"Alice", classification:"local"},
    {workspace:"legacy2", reporter:"Alice", classification:"local"},
  ];
  request = async path => {
    assert.equal(path, "/project/activity");
    return {workspaces, alerts:[]};
  };
  const activity = projectActivityPanel("/project");
  await new Promise(resolve => setImmediate(resolve));
  const groups = () => activity.querySelector(".workspace-groups").children;
  const [member, shared, pending, legacy] = groups();
  assert.equal(groups().length, 4);
  assert(activity.querySelectorAll("details").every(n => n.open === false));
  assert.doesNotMatch(activity.textContent, /original|undefined|NaN|abcde123f/);
  assert(![...activity.walk()].some(n => n.dataset.liveKey?.includes(id)));
  assert.match(member.firstChild.textContent, /小明.*同组.*团队甲.*5 个工作区.*已识别 2 台设备.*设备未知.*设备标识有变更.*开发 11.*Play 5,000/);
  assert.deepEqual(member.firstChild.querySelectorAll("time").map(t => t.dateTime),
    ["1970-01-01T00:02:00.000Z", "1970-01-01T00:03:00.000Z"]);
  const devices = member.querySelectorAll("details").slice(1);
  assert.equal(devices.length, 4);
  assert.match(devices[0].firstChild.textContent, /设备 abcde123.*Windows.*2 个工作区.*开发 5.*Play 2,000/);
  assert.match(devices[1].firstChild.textContent, /设备 76543210.*macOS/);
  assert.match(devices[2].textContent, /设备未知.*old/);
  assert.match(devices[3].textContent, /设备标识有变更.*moved/);
  assert.doesNotMatch(member.textContent, /shared|external/);
  assert.match(shared.textContent, /小明.*1 个工作区.*设备 abcde123.*shared/);
  assert.match(pending.firstChild.textContent, /待认领工作区.*2 个工作区 · 设备未知/);
  assert.doesNotMatch(pending.firstChild.textContent, /台设备/);
  assert.match(legacy.firstChild.textContent, /Alice.*2 个工作区.*设备未知/);
  assert.match(activity.textContent, /跨组访问.*external/);
  let clicked;
  openWorkspaceEditor = (...args) => { clicked = args; };
  devices[0].querySelectorAll("button").find(n => n["aria-label"] === "修改工作区绑定 · two").click();
  assert.deepEqual(clicked, ["two", "reporter"]);
  member.open = devices[0].open = true;
  workspaces.reverse();
  await activity.refreshActivity();
  const opened = activity.querySelectorAll("details").filter(n => n.open);
  assert.equal(opened.length, 2);
  assert.match(opened[0].firstChild.textContent, /小明.*5 个工作区/);
  assert.match(opened[1].firstChild.textContent, /设备 abcde123.*2 个工作区/);
  process.stdout.write("ok");
})().catch(error => { console.error(error); process.exitCode = 1; });
""")

    def test_project_workspace_quick_edit_keeps_project_and_refreshes_activity(self):
        """同名工作区须按目标项目查找，保存别名后原位刷新。"""
        self.run_script(r"""
(async () => {
  globalThis.Option = class {};
  const member = {id:1, reporter:"Alice", alias:"小明", role:"程序", team:"A", team_id:2};
  const directory = {members:[member], teams:[{id:2, name:"A", projects:["p"], members:[1]}], cross_group:[],
    workspaces:[{project_id:"other",workspace:"w1"}, {project_id:"p", project:"目标项目", workspace:"w1",resolved_id:1}]};
  const body = byId("detail-body");
  byId("details").open = true;
  let reads = 0, write;
  const project = projectLive = {id:"p", activity:{refreshActivity:async()=>{ reads++; }}};
  refresh = () => {};
  request = async (path, change) => {
    if (!change) return directory;
    write = [path, change];
  };
  await workspaceShortcut("w1", "alias", "修改").click();
  const editor = body.querySelector(".workspace-editor");
  assert.match(editor.textContent, /目标项目 · 小明 · A.*工作区绑定.*删除工作区.*删除成员.*删除团队/);
  editor.close = () => { editor.open = false; };
  const [profile, binding] = editor.querySelectorAll("form");
  assert(!profile.hidden && binding.hidden);
  profile.querySelector("input").value = "明明";
  await profile.submit({preventDefault(){}});
  assert.deepEqual(write, ["/api/maintainer/identity/member", {id:1, previous_reporter:"Alice", team:"A",
    role:"程序", previous_team:"A",previous_role:"程序",alias:"明明",previous_alias:"小明"}]);
  assert(!editor.open && byId("details").open && projectLive === project);
  assert.equal(reads, 1);
  process.stdout.write("ok");
})().catch(error => { console.error(error); process.exitCode = 1; });
""")

    def test_identity_delete_actions_keep_section_and_check_previous_scope(self):
        self.run_script(r"""
(async () => {
  const project = {id:"p2", name:"重复项目", team:"A", team_id:2, delete_revision:"project"};
  const member = {id:3, reporter:"Alice",alias:"小明",workspace_count:1,delete_revision:"member"};
  const ws = {project_id:"p2", project:"重复项目", workspace:"w1", reasons:["缺少署名"], evidence:[],
    delete_revision:"workspace"};
  const directory = {projects:[{...project, id:"p1"},project], members:[member], workspaces:[ws],
    teams:[{id:2,name:"A",projects:["p1","p2"],members:[],delete_revision:"team"}],
    unclaimed:{projects:[],members:[member],workspaces:[ws]},
    cross_group:[{...ws, member_id:3,reporter:"Alice",workspaces:["w1"],delete_revision:"cross"}]};
  const body = byId("detail-body"), calls = [];
  let accept = false, reject = false, refreshes = 0;
  window.confirm = message => { assert.doesNotMatch(message, /undefined/); return accept; };
  refresh = async force => { assert(force); refreshes++; };
  request = async (path, payload, method) => {
    if (!method) return directory;
    assert(body.querySelector(".danger").disabled);
    assert.equal(method,"DELETE");
    if (reject) throw new Error("归属已变化");
    calls.push([path.replace("/api/maintainer/",""),payload]);
    if (path.endsWith("/cross-group")) directory.cross_group = [];
  };
  await openIdentity("teams");
  const click = text => body.querySelectorAll("button").find(b => b.textContent === text).click();
  assert.match(body.textContent, /重复项目 p2/);
  assert.match(body.textContent, /团队名册 新建团队/);
  await click("删除团队");
  assert(!calls.length);
  accept = true;
  reject = true;
  await click("删除团队");
  assert.match(body.textContent,/归属已变化/);
  reject = false;
  await click("删除团队");
  await body.querySelectorAll("button").find(b => b["aria-label"] === "删除项目 重复项目（p2）").click();
  click("成员");
  assert.match(body.textContent, /小明.*修改/);
  assert.doesNotMatch(body.textContent, /Alice/);
  await click("删除成员");
  click("工作区");
  assert.doesNotMatch(body.textContent, /依据/);
  await click("删除工作区");
  click("跨组访问"); await click("删除关联");
  assert.deepEqual(calls, [
    ["identity/team",{id:2,revision:"team"}], ["projects/p2?revision=project",undefined],
    ["identity/member",{id:3,revision:"member"}],
    ["identity/workspace",{project_id:"p2",workspace:"w1",revision:"workspace"}],
    ["identity/cross-group",{project_id:"p2",member_id:3,revision:"cross"}]]);
  assert.equal(refreshes,5);
  assert.match(body.textContent,/暂无符合条件的记录/);
  assert(byId("details").open);
  process.stdout.write("ok");
})().catch(error => { console.error(error); process.exitCode = 1; });
""")

    def test_navigation_and_workbench(self):
        """实际导航入口、巡检风险和卡片点击后的明细应与本轮计数一致。"""
        html = Path(__file__).with_name("web").joinpath("index.html").read_text(encoding="utf-8")
        views = re.findall(r'data-view="(\w+)"', html)
        self.assertEqual(views, ["workbench", "projects", "issues", "alerts", "reports",
                                 "studio", "analysis", "usage", "settings"])
        self.assertNotIn("nav-alert-count", html)
        self.assertNotIn("report-unread", html)
        self.assertIn('</svg>项目</button>', html)
        self.assertIn('问题<span class="nav-unread"', html)
        self.assertIn('data-view="usage">使用记录</button>', html)
        self.assertEqual(re.findall(r'class="nav-children"[^>]+aria-labelledby="nav-(\w+)"', html),
                         ["reports"])
        self.assertIn('aria-controls="report-links" aria-expanded="false"', html)
        self.assertRegex(html, r'id="report-links"[^>]* hidden>')
        self.run_script(f"\nconst views={json.dumps(views)};\n" + r"""
(async () => {
  const nav = byId("nav");
  const entries = views.map(key => { const n = node("button"); n.dataset.view = key; return n; });
  nav.querySelectorAll = () => entries;
  window.scrollTo = () => {};
  refresh = () => {};
  const navClick = entry => nav.click({target: {closest: () => entry}});
  const toggle = byId("report-toggle");
  const links = byId("report-links");
  unreadRows.usage = new Map([["x", [1, 2]], ["y", [3]]]);
  setReportsExpanded(false);
  assert.equal(byId("nav-reports")["aria-label"], undefined);
  navClick(toggle);
  assert.equal(view, "workbench");
  assert.equal(toggle["aria-expanded"], "true");
  assert.equal(unreadRows.usage.size, 2);
  navClick(toggle);
  assert.equal(links.hidden, true);
  const reports = entries.find(n => n.dataset.view === "reports");
  navClick(reports);
  assert.equal(view, "reports");
  assert.equal(links.hidden, false);
  navClick(reports);
  assert.equal(links.hidden, true);
  for (const key of ["issues", "alerts", "studio", "analysis", "usage", "settings"]) {
    const entry = entries.find(n => n.dataset.view === key);
    assert(entry);
    navClick(entry);
    if (["studio", "analysis", "usage"].includes(key)) {
      assert.equal(links.hidden, false);
      navClick(toggle);
      assert.equal(links.hidden, true);
    }
    assert.equal(view, key);
    if (key === "issues" || key === "alerts") {
      assert.equal(byId("page-title").textContent, key === "issues" ? "问题" : "告警");
    }
    assert.deepEqual(entries.filter(n => n["aria-current"] === "page"), [entry]);
  }
  const projects = [
    {id:"a", name:"旧心跳", team:"引擎组", heartbeat_at:10, heartbeat_age:90, heartbeat_status:"inactive", heartbeat_stale:true, cross_group:true, framework:"0.7.28"},
    {id:"b", name:"新心跳", heartbeat_at:100, heartbeat_age:0, heartbeat_status:"normal", framework:"0.7.28"},
    {id:"c", name:"无心跳", heartbeat_at:null, heartbeat_stale:true},
  ];
  const cards = [...projects, {id:"d", name:"待巡项目"}].map((p,i) => ({
    ...p, health:["high","healthy","low","unknown"][i], alerts:{high:i ? 0 : 2, medium:0, low:0}}));
  const overview = {cards, generated_at:100, summary:{projects:4, pending:1, stream_broken:1, no_heartbeat:1,
    high:2, cross_group:1, versions:{"0.7.28":2, unknown:2}, failures:{}}};
  const result = {projects, overview, alerts:Array(8).fill({})};
  const strip = node("div");
  const board = overviewPanel(result, strip);
  const tiles = board.querySelector(".project-cards").children;
  assert.equal(tiles[0].querySelector(".project-card-team").textContent, "项目组 · 引擎组");
  assert.equal(tiles[3].querySelector(".project-card-team").textContent, "项目组 · 未分组");
  const hearts = tiles.map(tile => tile.querySelector(".project-heartbeat"));
  assert(hearts.every(heart => heart.querySelector("svg") && heart.role === "img"));
  assert.match(hearts[0]["aria-label"], /心跳异常.*近期无活动.*\n.*1 分钟前/);
  assert.match(hearts[1]["aria-label"], /心跳正常\n.*刚刚/);
  assert.match(hearts[2]["aria-label"], /从未收到心跳/);
  assert.equal(hearts[3]["aria-label"], "心跳待巡检");
  assert(tiles.every(tile => !tile.querySelector("progress") && tile.textContent.includes("暂无设备数据")));
  assert.doesNotMatch(tiles[1].textContent, /刚刚/);
  for (const [status, tone] of [["normal","normal"], ["warning","abnormal"], ["channel-failure","abnormal"]]) {
    const heart = projectHeartbeat({...cards[0], heartbeat_status:status});
    assert.equal(heart.className, "project-heartbeat " + tone);
  }
  updatePatrolStatus(overview);
  assert.equal(byId("sidebar-status-text").textContent, "高危 · 1 个项目");
  const click = (box, label) => [...box.walk()].find(n => n.tag === "button" && n.textContent.startsWith(label)).click();
  assert.equal(strip.children.length, 4);
  let located = false;
  const pending = byId("workbench-pending");
  pending.focus = () => {};
  pending.scrollIntoView = () => { located = true; };
  click(board, "待办告警 · 8");
  assert(located);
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
  Object.assign(alertFilters, {group:"handled", project:"c"});
  listPages.set("alert-center", {page:3, size:10});
  click(strip, "高危告警");
  assert.equal(view, "alerts");
  data = {projects};
  const alert = {project:"a", severity:"high", current:true, observed_at:100};
  request = async () => ({generated_at:100, alerts:[
    {...alert,state:"resolved",group:"closed",title:"本轮已核销"}, {...alert,state:"ignored",group:"ignored",title:"本轮已忽略"},
    {...alert,current:false,title:"历史高危"}, {...alert,severity:"low",title:"低级别"}]});
  const list = alertsPage();
  await paintLists();
  await new Promise(resolve => setTimeout(resolve, 10));
  assert.equal(list.querySelector(".alert-toolbar").querySelector("select").value, "");
  assert.match(list.textContent, /本轮已核销.*本轮已忽略/);
  assert.doesNotMatch(list.textContent, /历史高危|低级别/);
  nav.click({target: {closest: () => entries.find(n => n.dataset.view === "alerts")}});
  assert.equal(workbenchDetail, "");
  assert.deepEqual(alertFilters, {...alertDefaults, group:"handled", project:"c"});
  assert.equal(listPages.get("alert-center").page, 3);
  process.stdout.write("ok");
})().catch(error => { console.error(error); process.exitCode = 1; });
""")

    def test_alert_status_filter(self):
        """告警默认只列待办，切换筛选后保留每条记录的处置状态。"""
        self.run_script(r"""
(async () => {
  data = {projects:[{id:"a", name:"项目甲"}]};
  const alerts = [["open","pending"], ["assigned","processing"], ["notified","processing"],
    ["ignored","ignored"], ["resolved","closed"]].map(([state, group]) => ({
      id:state, title:state, state, group, project:"a", project_name:"项目甲", severity:"low", current:true
    }));
  request = async () => ({generated_at:100, alerts});
  const page = alertsPage();
  await paintLists();
  const status = page.querySelector(".alert-toolbar").querySelector("select");
  const rows = () => page.querySelectorAll("article").map(row => row.dataset.liveKey);
  assert.deepEqual(status.children.map(option => option.textContent), ["全部", "待处理", "已处理"]);
  assert.equal(status.value, "pending");
  assert.deepEqual(rows(), ["alert-open", "alert-assigned", "alert-notified"]);
  const choose = async value => {
    status.value = value;
    status.change();
    await new Promise(resolve => setTimeout(resolve, 5));
  };
  await choose("handled");
  assert.deepEqual(rows(), ["alert-ignored", "alert-resolved"]);
  assert.match(page.textContent, /已忽略至.*已闭环/);
  await choose("");
  assert.equal(rows().length, 5);
  process.stdout.write("ok");
})().catch(error => { console.error(error); process.exitCode = 1; });
""")

    def test_browser_history(self):
        """在同一浏览器记录中逐步前进后退，恢复筛选和详情，不重放操作。"""
        self.run_script(r"""
(async () => {
  const entries = [];
  let cursor = 0;
  window.location = { pathname: "/", search: "", hash: "" };
  window.scrollY = 0;
  window.scrollTo = () => {};
  const history = window.history = {
    replaceState(state, title, url) {
      entries[cursor] = structuredClone(state);
      this.state = entries[cursor];
      window.location.hash = url.slice(url.indexOf("#"));
    },
    pushState(...args) { entries.splice(++cursor); this.replaceState(...args); },
    go(delta) {
      cursor += delta;
      this.state = entries[cursor];
      window.popstate({ state: structuredClone(this.state) });
    },
    back() { this.go(-1); },
  };
  const dialog = byId("details");
  dialog.scrollTop = 0;
  dialog.close = () => { dialog.open = false; };
  byId("nav").querySelectorAll = () => [];
  session = { username: "test" };
  refresh = async () => { paintLists = () => {}; };
  startHistory(session);
  assert.equal(entries.length, 1);
  await openView("issues");
  await openView("issues");
  filters.search = "本地搜索词";
  listPages.set("issues", {page: 2, size: 50});
  await openView("reports");
  await openView("studio");
  setReportsExpanded(false);
  assert.equal(entries.length, 4);
  returnToView("reports");
  assert.equal(view, "reports");
  history.back();
  assert.equal(view, "issues");
  assert.equal(listPages.get("issues").page, 2);
  assert.equal(filters.search, "本地搜索词");
  assert(!JSON.stringify(entries).includes(filters.search));
  history.go(1);
  assert.equal(view, "reports");
  history.go(1);
  assert.equal(view, "studio");
  history.go(-2);
  assert.equal(view, "issues");
  let reads = 0;
  request = async (path, body) => {
    assert.equal(path, "/api/maintainer/issues/7/projects");
    assert.equal(body, undefined);
    reads++;
    return {projects:[]};
  };
  await openIssueProjects(7);
  assert.equal(entries.length, 3);
  history.back();
  assert.equal(dialog.open, false);
  history.go(1);
  assert.equal(dialog.open, true);
  assert.equal(reads, 2);
  assert.equal(entries.length, 3);
  closeDialog();
  assert.equal(cursor, 1);
  await openView("workbench");
  await openView("workbench", "versions");
  assert.equal(window.location.hash, "#workbench/versions");
  history.back();
  assert.equal(workbenchDetail, "");
  history.go(1);
  assert.equal(workbenchDetail, "versions");
  process.stdout.write("ok");
})().catch(error => { console.error(error); process.exitCode = 1; });
""")

    def test_detail_receipts_preserve_new_and_unrelated_reports(self):
        self.run_script(r"""
(async () => {
  document.querySelectorAll = () => [];
  const issues = node("button"), badge = node("span", null, "nav-unread");
  issues.append(badge);
  byId("nav").querySelector = selector => {
    assert.equal(selector, '[data-view="issues"]');
    return issues;
  };
  session = {username:"reader"};
  data = {activity:{latest:5, sections:{
    projects:{after:0, items:[[1,"a"],[2,"b"],[3,"a"]]},
    issues:{after:0, items:[[4,"30"],[5,"31"]]},
  },project_changes:{1:{kind:"project"},3:{kind:"snapshot"},6:{kind:"snapshot"}}}};
  updateUnread();
  assert.equal(badge.textContent, "2");
  assert.equal(badge.hidden, false);
  assert.match(issues["aria-label"], /2 个问题有未读上报/);
  const opening = detailReceipt("projects", "a");
  const highlights = unreadProjectChanges("a", opening.ids);
  data.activity.latest = 6;
  data.activity.sections.projects.items.push([6,"a"]);
  updateUnread();
  opening.confirm();
  assert.deepEqual([...highlights.keys()], [1,3]);
  assert.deepEqual([...unreadProjectChanges("a").keys()], [6]);
  assert.deepEqual(unreadRows.projects.get("b"), [2]);
  assert.deepEqual(unreadRows.issues.get("30"), [4]);
  detailReceipt("projects", "a").confirm();
  assert.equal(unreadProjectChanges("a").size, 0);
  const issue = detailReceipt("issues", 30);
  data.activity.latest = 7;
  data.activity.sections.issues.items.push([7,"30"]);
  updateUnread();
  issue.confirm();
  assert.deepEqual(unreadRows.issues.get("30"), [7]);
  assert.deepEqual(unreadRows.issues.get("31"), [5]);
  assert.equal(badge.textContent, "2");
  request = async () => { throw new Error("读取失败"); };
  await openProject("b");
  await openIssue(31);
  assert.deepEqual(unreadRows.projects.get("b"), [2]);
  assert.deepEqual(unreadRows.issues.get("31"), [5]);
  detailReceipt("issues", 30).confirm();
  assert.equal(badge.textContent, "1");
  detailReceipt("issues", 31).confirm();
  assert.equal(badge.hidden, true);
  assert.equal(issues["aria-label"], undefined);
  const saved = detailReceipt("projects", "b");
  session = {username:"another"};
  saved.confirm();
  assert.deepEqual(unreadRows.projects.get("b"), [2]);
  process.stdout.write("ok");
})().catch(error => { console.error(error); process.exitCode = 1; });
""")

    def test_usage_rankings_exclude_play_reports_but_keep_module_calls(self):
        """用真实汇总结果切换排行，核对发起方、历史、搜索、批次条数和模块调用次数。"""
        rows = []
        for source, entry, operation, count, calls in [
            ("editor", "play", "editor-module", 100, 5000),
            ("editor", "play", "config-load", 3, 3),
            ("legacy", "play", "config-load", 4, 4),
            ("editor", "editor-tool", "config-export", 2, None),
            ("editor", "editor-tool", "plugpals-query", 1, None),
            ("editor", "editor-tool", "bundle-build", 0, None),
            ("codex", "unity-cli", "unity.editor.playmode.start", 2, None),
            ("legacy", "", "old.operation", 1, None),
        ]:
            module = "sound" if operation == "editor-module" else "config"
            rows.append(dict(project_id="p", module=module, operation=operation, source=source, entry=entry,
                             count=count, history=count or 1, play_calls=calls, matched_play_calls=calls,
                             development_calls=count if entry and entry != "play" else 0, problems=0, last_used=1,
                             success_calls=count, failed_calls=0, blocked_calls=0))
        fixture = usage_breakdown(rows, {}, {}, [], [])
        self.run_script(f"\nconst fixture={json.dumps(fixture)};\n" + r"""
(async () => {
  document.createDocumentFragment = () => node("fragment");
  data = { projects: [{id:"p", name:"项目"}], activity: {latest:1} };
  request = async () => fixture;
  const {element, paint} = usageAnalysis(() => {});
  const flush = () => new Promise(resolve => setTimeout(resolve, 5));
  const select = async label => {
    element.querySelectorAll("button").find(b => b.textContent === label).click();
    await flush();
  };
  const note = element.querySelector(".usage-analysis-note");
  const chart = [...element.walk()].find(n => n["aria-label"] === "使用次数与占比");
  await paint();
  await select("按 Editor 发起的操作");
  assert.match(note.textContent, /Editor 共 3 条.*50%.*另有 1 条/);
  assert.doesNotMatch(chart.textContent, /Play 模块调用|Editor 读取 Config/);
  assert.match(chart.textContent, /Config 导出.*66\.7%.*33\.3%.*有历史记录/);
  const search = element.querySelector("input");
  search.value = "Config";
  search.input();
  await flush();
  assert.match(chart.textContent, /66\.7%/);
  assert.doesNotMatch(chart.textContent, /读取 Config|PlugPals/);
  await select("按 Codex 发起的操作");
  assert.match(note.textContent, /Codex 共 2 条.*33\.3%/);
  assert.match(chart.textContent, /unity\.editor\.playmode\.start.*100%/);
  await select("按操作类型");
  assert.doesNotMatch(chart.textContent, /Editor Play/);
  assert.match(chart.textContent, /Editor 工具.*50%.*Unity CLI.*33\.3%.*未标注.*16\.7%/);
  await select("按模块");
  assert.match(element.querySelector(".usage-module-rankings").textContent, /5,000.*99\.9%/);
  await select("按项目和模块");
  assert.match(element.querySelector(".usage-project-modules").textContent, /100.*5,000/);
  assert.match(element.querySelector(".usage-analysis-totals").textContent, /记录数.*113/);
  analysisFilters.source.values.add("editor");
  await select("按 Editor 发起的操作");
  assert.match(note.textContent, /未包含 Editor.*另有 1 条/);
  assert.equal(chart.querySelectorAll("li").length, 0);
  analysisFilters.source.values.clear();
  analysisFilters.entry = {all:false, values:new Set(["play"])};
  await select("按操作类型");
  assert.match(note.textContent, /按模块/);
  assert.equal(chart.querySelectorAll("li").length, 0);
  process.stdout.write("ok");
})().catch(error => { console.error(error); process.exitCode = 1; });
""")

    def test_usage_reads_visible_rows_across_scroll_refresh_history_and_hidden_tabs(self):
        """实际露出的行即时扣减。隐藏页、过期节点和没看到的新回执不扣减。"""
        self.run_script(r"""
(() => {
  const saved = new Map();
  global.localStorage = {getItem:key => saved.get(key), setItem:(key,value) => saved.set(key,value)};
  global.IntersectionObserver = class {
    constructor(callback) { this.deliver = callback; }
    observe() {}
    disconnect() {}
    unobserve() {}
  };
  session = {username:"reader"};
  view = "usage";
  document.querySelectorAll = () => [];
  byId("report-links").hidden = true;
  data = {activity:{latest:4, sections:{usage:{after:0,items:[[1,"a"],[2,"b"],[3,"c"],[4,"d"]]}}}};
  const row = id => ({isConnected:true, querySelector:()=>({dataset:{usageReceipt:String(id)}})});
  const shown = id => ({target:row(id),isIntersecting:true,intersectionRatio:1});
  updateUnread();
  observeUsageGroups();
  const old = visibleUsageGroups;
  old.deliver([shown(1), {...shown(2),isIntersecting:false}]);
  assert.deepEqual([...unreadUsageIds],[2,3,4]);
  assert.equal(byId("nav-reports")["aria-label"], undefined);
  old.deliver([shown(2)]);
  assert.deepEqual([...unreadUsageIds],[3,4]);
  data.activity.latest = 5;
  data.activity.sections.usage.items[0] = [5,"a"];
  updateUnread({sidebarOnly:true});
  observeUsageGroups();
  old.deliver([shown(3)]);
  visibleUsageGroups.deliver([shown(1)]);
  assert.equal(unreadUsageIds.size,3);
  document.hidden = true;
  visibleUsageGroups.deliver([shown(3)]);
  assert.equal(unreadUsageIds.size,3);
  document.hidden = false;
  unreadOnly.add("usage");
  observeUsageGroups();
  visibleUsageGroups.deliver([shown(3)]);
  assert.deepEqual([...unreadUsageIds],[5,4]);
  window.innerWidth = 1000;
  window.innerHeight = 700;
  byId("content").querySelectorAll = () => [[4,705],[5,630]].map(([id, top]) => ({
    dataset:{usageReceipt:String(id)}, closest:()=>({getBoundingClientRect:()=>({top,bottom:top+50,height:50,left:10,right:300})})
  }));
  leaveUsagePage();
  readProgress = {};
  updateUnread();
  assert.deepEqual([...unreadUsageIds],[4]);
  assert.equal(unreadRows.usage.size,1);
  process.stdout.write("ok");
})();
""")

    def test_incremental_refresh(self):
        """不重复挂载，巡检只刷新局部，过期结果不能在切页或手动刷新后生效。"""
        self.run_script(r"""
(async () => {
  session = {username: "test"};
  const make = (at, sections = {}) => ({
    patrol_at: at, server_time: at, versions: {}, activity: {latest: 7, sections}
  });
  data = make(100);
  updateCapacityBadge = updateUnread = () => {};
  const root = byId("content"), list = node("section"), filter = node("input");
  filter.value = "保留搜索";
  root.append(filter, list);
  list.append(node("p", "原内容"));
  const requests = [], paints = [];
  render = () => { throw new Error("刷新不应重新挂载页面"); };
  paintLists = options => {
    paints.push(options);
    keepReading(list, () => {
      window.scrollY = 0;
      list.replaceChildren(node("p", String(data.patrol_at)));
    });
  };
  window.scrollY = 50;
  window.scrollTo = (_, y) => { window.scrollY = y; };
  request = url => new Promise(resolve => requests.push({url, resolve}));
  document.hidden = true;
  await refresh();
  assert.equal(requests.length, 0);
  document.hidden = false;
  const idle = refresh();
  await refresh();
  assert.equal(requests.length, 1);
  assert.match(requests[0].url, /changes\?/);
  requests.shift().resolve(make(100));
  await idle;
  assert.equal(paints.length, 0);
  const poll = refresh();
  window.scrollY = 368;
  requests.shift().resolve(make(101));
  await poll;
  assert.equal(requests.length, 0);
  assert.deepEqual(paints, [{background:true, live:true, manual:false}]);
  assert.equal(root.children[0], filter);
  assert.equal(list.textContent, "101");
  assert.equal(window.scrollY, 368);
  const late = refresh();
  const manual = refresh(true);
  assert.match(requests[1].url, /page\?.*view=workbench/);
  requests.pop().resolve(make(104));
  await manual;
  requests.shift().resolve(make(102, {projects:{}}));
  await late;
  assert.equal(requests.length, 0);
  assert.equal(paints.length, 2);
  assert(paints.at(-1).manual);
  assert.equal(data.patrol_at, 104);
  assert.equal(list.textContent, "104");
  assert.equal(window.scrollY, 368);
  view = "studio";
  const studio = refresh();
  requests.shift().resolve({...make(104), revision: "standalone-studio-event"});
  await studio;
  assert.equal(paints.length, 3);
  assert.equal(window.scrollY, 368);
  view = "projects";
  const heartbeat = refresh();
  const requestVersions = requests.shift();
  assert.match(requestVersions.url, /changes\?.*project_patrol_at=104/);
  requestVersions.resolve({...make(105), project_frameworks:{p:{framework:"0.7.35"}}});
  await heartbeat;
  assert.equal(paints.length, 4);
  assert.equal(requests.length, 0);
  assert.equal(data.project_frameworks.p.framework, "0.7.35");
  process.stdout.write("ok");
})().catch(error => { console.error(error); process.exitCode = 1; });
""")

    def test_calendar_and_live_patrol(self):
        """一年只读一次。轻巡检不覆盖所选年月，缺少日历时不把全年误报为放假。"""
        self.run_script(r"""
(async () => {
  data = {server_time: Date.parse("2027-01-31T17:00:00Z") / 1000};
  const patrol = {heartbeat_check_seconds:60, interval_seconds:300, warning_seconds:14400, stale_seconds:28800,
    full_at:data.server_time, heartbeat_at:data.server_time, full_ms:24.2, heartbeat_ms:0.9};
  const days = [
    {day:"2027-02-01", national:"工作日", hours:"10:00-12:00,13:30-19:30"},
    ...[2,3,4].map(n => ({day:"2027-02-0" + n, national:"工作日", spring_early:true, hours:""})),
    {day:"2027-02-05", national:"春节", hours:""},
    {day:"2027-02-14", national:"调休上班", hours:"10:00-12:00,13:30-19:30"},
  ];
  const requests = [];
  request = async url => {
    requests.push(url);
    return {year:2027, years:[2026,2027], hours:"10:00-12:00,13:30-19:30", days, patrol};
  };
  const calendar = workCalendar();
  await calendar.load();
  const box = calendar.element;
  assert.match(box.textContent, /每 1 分钟.*0\.9 毫秒.*每 5 分钟.*24\.2 毫秒.*4 个工作小时.*8 个工作小时/);
  assert.match(box.textContent, /2 月 · 2 个工作日.*10:00-12:00、13:30-19:30.*2–4 日 · 春节提前放假.*14 日 · 调休上班/);
  const picker = box.querySelector("select");
  calendar.update({...patrol, heartbeat_ms:1.3}, "日历更新提醒");
  assert.equal(box.querySelector("select"), picker);
  assert.deepEqual(requests, ["/api/maintainer/work-calendar"]);
  assert.match(box.textContent, /日历更新提醒.*1\.3 毫秒/);
  request = async () => ({year:2028, years:[2026,2027], days:[], warning:"缺失日历", patrol});
  await calendar.load(2028);
  assert.match(box.textContent, /缺失日历.*2028 年的安排尚未核实/);
  assert.doesNotMatch(box.textContent, /0 个工作日/);
  const samples = [{at:data.server_time, database_bytes:1024, monitor_bytes:null},
    {at:data.server_time+86400, database_bytes:2048, monitor_bytes:4096}];
  const chart = capacityPanel({alerts:[], events:[], database_history:samples});
  assert.match(chart.textContent, /近 7 天主库占用.*1 KiB.*02-01.*2 KiB.*02-02.*监控库（含心跳）.*4 KiB/);
  assert.doesNotMatch(chart.textContent, /增加|减少|无变化/);
  assert.deepEqual(chart.querySelectorAll("i").map(n=>n.style.height), ["50%", "100%"]);
  samples.push({at:data.server_time+2*86400, database_bytes:1536, monitor_bytes:6144});
  assert.match(capacityPanel({alerts:[],events:[],database_history:samples}).textContent,
    /监控库（含心跳）.*6 KiB.*增加 2 KiB/);
  process.stdout.write("ok");
})().catch(error => { console.error(error); process.exitCode = 1; });
""")

    def test_workspace_versions_on_card_and_project_row(self):
        """三个工作区分属两台设备，卡片按设备显示，明细仍可核对每个工作区。"""
        self.run_script(r"""
const project = {id:"p", name:"测试项目"};
const workspaces = [
  {workspace:"newerbeat01", device_group:1, framework:"0.7.23", source:"heartbeat", observed_at:3601},
  {workspace:"9deb87e0abc", device_group:1, framework:"0.7.35", source:"heartbeat", observed_at:3600},
  {workspace:"ab42e0d5abc", device_group:2, framework:"0.7.23", source:"snapshot", observed_at:60},
];
const info = {...workspaces[1], workspaces, coverage:{unit:"device", current:1, total:2}};
data = {projects:[project], workspaces:[], activity:{latest:10}, project_frameworks:{p:info},
        snapshot_states:[{project_id:"p", observed_at:60, editor_framework:"0.7.23", git_user_name:"甲"}]};
const [row] = projectReports();
assert.deepEqual([row.framework, row.reporter, row.snapshotAt], ["0.7.35", "甲", 60]);
const card = {...project, framework:"0.7.35", release_count:0, alerts:{high:0, medium:0, low:0}};
const summary = {versions:{"0.7.35":1}, failures:{}};
const renderBoard = () => overviewPanel({overview:{cards:[card], summary, generated_at:3601}}, node("div"));
const board = renderBoard();
const bar = board.querySelector("progress");
assert.deepEqual([bar.value, bar.max, bar["aria-label"]], [1, 2, "版本覆盖率"]);
assert.match(bar["aria-valuetext"], /2 台可识别设备中有 1 台/);
assert.match(board.querySelector(".project-coverage").textContent, /1\/2 台 50%/);
for (const view of [board, projectRows([row])]) {
  const version = view.querySelector(".project-framework");
  assert.match(version.textContent, /0\.7\.35.*存在其他版本/);
  assert.match(version.firstChild.title, /最高版本.*心跳.*09:00:00/);
  assert.doesNotMatch(version.textContent, /已是最新/);
  version.querySelector("button").click();
  assert.match(byId("detail-title").textContent, /测试项目.*工作区版本/);
  const detail = byId("detail-body").textContent;
  assert.match(detail, /0\.7\.23（2 个工作区）、0\.7\.35（1 个工作区）/);
  assert.match(detail, /9deb87e0.*设备 1.*0\.7\.35.*心跳.*09:00:00/);
  assert.match(detail, /ab42e0d5.*设备 2.*0\.7\.23.*项目快照.*08:01:00/);
}
workspaces[0].device_group = 0;
workspaces[1].device_group = null;
info.coverage = {unit:"device", current:0, total:1, unknown_workspaces:1, conflicting_workspaces:1};
assert.match(renderBoard().textContent, /0\/1 台 0%.*设备未知.*设备标识有变更.*未计入/);
assert.match(workspaceVersionDetails("p").at(-1).textContent, /设备标识有变更.*设备未知/);
for (const item of info.workspaces) item.framework = "0.7.35";
assert.doesNotMatch(projectRows([row]).textContent, /存在其他版本/);
assert.match(projectFramework(card, "已是最新").textContent, /已是最新/);
info.coverage.current = 1;
assert.match(renderBoard().textContent, /1\/1 台 100%/);
for (const coverage of [undefined, {current:3,total:3}, {unit:"device",current:0,total:0}]) {
  info.coverage = coverage;
  assert(!renderBoard().querySelector("progress"));
  assert.match(renderBoard().textContent, /暂无设备数据/);
}
card.framework = "unknown";
assert(!renderBoard().querySelector("progress"));
data.project_frameworks = {};
assert.equal(projectReports()[0].framework, "");
process.stdout.write("ok");
""")

    def test_legacy_project_list_uses_snapshot_framework_and_does_not_borrow_a_reporter(self):
        self.run_script(r"""
const latest = {project_id:"p", observed_at:20, framework:"0.7.31", editor_framework:"unknown"};
const older = {project_id:"p", observed_at:10, framework:"0.7.26", editor_framework:"0.7.26", git_user_name:"旧署名"};
data = {projects:[{id:"p"}], workspaces:[latest,older], snapshot_states:[latest,older]};
for (const states of [[latest,older], []]) {
  data.snapshot_states = states;
  const [row] = projectReports();
  assert.equal(row.framework, "0.7.31");
  assert.equal(row.reporter, "");
  assert.equal(row.snapshotAt, 20);
}
process.stdout.write("ok");
""")

    def test_remote_token_scopes(self):
        self.run_script(r"""
(async () => {
  view = "settings";
  data = { projects: [{id:"project-a", name:"项目甲"}] };
  Node.prototype.remove = function() {};
  Node.prototype.replaceWith = function() {};
  const issued = [];
  request = async (url, body) => {
    assert.equal(url, "/api/maintainer/api-tokens");
    if (body) { issued.push(body); return {token:"once"}; }
    return {tokens:[{id:7, name:"工具", access:"manage", created_by:"tester"}]};
  };
  for (const value of ["@analysis","@manage","*","project-a"]) {
    const panel = await renderTokens();
    assert.match(panel.textContent, /工具 · 远程维护（读写） · #7/);
    panel.querySelector("input").value = "例";
    const scope = panel.querySelector("select");
    assert.equal(scope.value, "");
    scope.value = value;
    const create = panel.querySelector("button");
    if (value === "@manage") {
      window.confirm = () => false;
      await create.click();
      assert.equal(issued.length, 1);
      window.confirm = () => true;
    }
    await create.click();
  }
  assert.deepEqual(issued, [{name:"例",access:"analysis"}, {name:"例",access:"manage"},
    {name:"例"}, {name:"例",project_id:"project-a"}]);
  process.stdout.write("ok");
})().catch(error => { console.error(error); process.exitCode = 1; });
""")

    def test_project_modules_exclude_studio_skills_without_changing_usage(self):
        """制作方法不产生模块状态和排名，技术模块、工具及未知业务模块照常显示。"""
        self.run_script(r"""
const row = module => ({module, development_calls:5, play_calls:0, last_use:20});
const skills = ["nova-project-development", ...Object.keys(studioDirections)];
const reads = skills.flatMap(skill => [row(skill.slice("nova-project-".length)), row(skill)]);
const actual = [{...row("ui"), play_calls:3, last_success:18}, row("unity-cli"), row("game-runtime")];
const result = {project:{id:"p"}, project_module_evidence:[...reads, ...actual]};
const panelText = implementationPanel(result, new Set()).querySelector(".module-usage").textContent;
const ranking = projectUsageBoard(result).textContent;
assert.doesNotMatch(panelText + ranking, /game-design-balance|game-qa-testing|nova-project-|development/);
assert.match(panelText, /UI 有成功记录 5 3.*unity-cli.*game-runtime/);
assert.match(ranking, /开发排行.*ui 5.*game-runtime 5.*Play 排行.*ui 3/);
assert.equal(implementationEvidence(result), implementationEvidence({...result, project_module_evidence:actual}));
assert.deepEqual(result.project_module_evidence, [...reads, ...actual]);
const only = {project_module_evidence:reads};
assert.match(implementationPanel(only, new Set()).textContent, /等待项目首次上报工程状态/);
assert.equal(projectUsageBoard(only).querySelectorAll("table").length, 0);
process.stdout.write("ok");
""")

    def test_project_details_refresh_while_scrolled(self):
        self.run_script(r"""
(async () => {
  session = {username:"test"};
  data = {revision:2, patrol_at:2, server_time:100};
  const dialog = byId("details");
  dialog.open = true;
  dialog.scrollTop = 370;
  const body = node("section");
  body.closest = () => dialog;
  const first = node("div"), rankings = node("div");
  body.append(first, rankings);
  first.parentElement = body;
  first.replaceWith = rankings.replaceWith = () => { dialog.scrollTop = 0; };
  const calls = [];
  const project = {id:"project-a", name:"Prototype", team:"QA"};
  const current = projectLive = {id:"project-a", revision:1, patrolAt:1, project, teamField:node("span"), changes:new Map(),
    implementation:first, rankings, implementationChanges:new Set(), path:"project", nextExpiry:Infinity,
    activity:{refreshActivity:()=>calls.push("activity")}, diagnosis:{refreshDiagnosis:()=>calls.push("diagnosis")},
    snapshots:{paint:()=>calls.push("snapshots")}};
  request = async () => ({project:{...project, name:"Pixel Loop"}});
  implementationEvidence = () => "new";
  implementationPanel = () => node("div", "已更新");
  projectUsageBoard = () => node("div", "排行");
  paintProjectChanges = () => {};
  await refreshProjectDetail();
  assert.equal(current.revision, 2);
  assert.equal(byId("detail-title").textContent, "Pixel Loop");
  assert.equal(project.name, "Pixel Loop");
  const field = node("span");
  const snapshots = [{data:{application_identifiers:{Android:"com.old.test"}}}];
  paintProjectPackages(field, {snapshots});
  assert.match(field.textContent, /com\.old\.test.*最近快照/);
  paintProjectPackages(field, {snapshots, application_identifiers:{Android:"com.new.release", iOS:"com.new.release"}});
  assert.equal(field.textContent, "com.new.release（Android / iOS）");
  assert.equal(current.implementation.textContent, "已更新");
  assert.equal(dialog.scrollTop, 370);
  assert.deepEqual(calls, ["diagnosis", "activity", "snapshots"]);
  process.stdout.write("ok");
})().catch(error => { console.error(error); process.exitCode = 1; });
""")

    def test_inline_disk_settings(self):
        """磁盘刷新只更新设置中的占用与监控，旧页面返回的清理预览失效。"""
        self.run_script(r"""
(async () => {
  view = "settings";
  const badge = node("span");
  byId("nav-settings").querySelector = () => badge;
  renderTokens = async () => new Promise(() => {});
  const settings = settingsPage();
  for (const child of settings.walk()) if (child.id) nodes[child.id] = child;
  byId("content").append(settings);
  const stats = {volume_free_bytes: 2048, capacity_monitor: {alerts:[{level:"warning",message:"容量提醒"}],events:[]}};
  request = async path => { assert.equal(path, diskCleanupPath); return stats; };
  await loadDisk();
  assert.match(settings.textContent, /团队与成员.*API 凭据.*磁盘清理.*磁盘占用.*容量提醒.*预览日常清理.*预览清空全部历史数据/);
  assert.doesNotMatch(settings.textContent, /打开磁盘清理/);
  assert.equal(badge.textContent, "!");
  assert.match(byId("nav-settings")["aria-label"], /设置，有磁盘或备份告警/);
  request = async () => { throw new Error("读取失败"); };
  await loadDisk();
  assert.equal(byId("disk-error").textContent, "读取失败");
  assert.equal(byId("disk-refresh").disabled, false);
  request = async () => ({...stats, capacity_monitor:{alerts:[], events:[]}});
  disk.lastPoll = disk.updated = 0;
  await loadDisk(true);
  assert.equal(byId("disk-error").hidden, true);
  assert.equal(badge.hidden, true);
  assert.equal(byId("content").children[0], settings);
  let finish;
  request = () => new Promise(resolve => { finish = resolve; });
  const delayed = previewDisk("routine");
  byId("disk-content").isConnected = false;
  finish({scope:"routine", token:"test"});
  await delayed;
  assert(!byId("details").open);
  process.stdout.write("ok");
})().catch(error => { console.error(error); process.exitCode = 1; });
""")

    def test_disk_badge_ignores_earlier_poll_and_updates_with_cleanup_receipt(self):
        self.run_script(r"""
(async () => {
  session = {username:"tester"};
  data = {versions:{}, activity:{latest:1, sections:{}}};
  view = "settings";
  const badge = node("span");
  byId("nav-settings").querySelector = () => badge;
  const settings = settingsPage();
  for (const child of settings.walk()) if (child.id) nodes[child.id] = child;
  byId("content").append(settings);
  const low = {volume_free_bytes:6*1024**3, capacity_monitor:{alerts:[{level:"critical", message:"空间紧急"}], events:[]}};
  const good = {volume_free_bytes:310*1024**3, capacity_monitor:{sampled_at:1800000000,alerts:[],events:[]}};
  acceptDiskStatus(low);
  disk.lastPoll = disk.updated = 0;
  let resolveChanges;
  request = path => path === diskCleanupPath ? Promise.resolve(good)
    : new Promise(resolve => {resolveChanges = resolve;});
  const pending = refresh();
  await Promise.resolve();
  resolveChanges({activity:{latest:1,sections:{}},capacity_alert_count:1});
  await pending;
  assert.equal(data.capacity_alert_count, 0);
  assert.equal(badge.hidden, true);
  byId("details").close = () => { byId("details").open = false; };
  request = async () => ({...low, scope:"routine",token:"test"});
  await previewDisk("routine");
  assert.equal(badge.hidden, false);
  request = async () => ({before:low, after:good, complete:true, reclaimed_bytes:0});
  await byId("detail-body").querySelectorAll("button").find(b => b.textContent === "确认日常清理").click();
  assert.equal(badge.hidden, true);
  assert.match(settings.textContent, /当前告警.*无/);
  assert.doesNotMatch(settings.textContent, /空间紧急/);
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
  assert.deepEqual(pending.map(p => p.path), ["/api/maintainer/projects/A/diagnosis/internal?framework=", path + "?framework="]);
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
  data = {patrol_at: 100, revision: 4, server_time: 100};
  const detail = diagnosisPanel(projects, "B");
  await flush();
  assert.equal(detail.querySelector("select"), undefined);
  assert.equal(detail.querySelector("a").href, path + ".md");
  detail.querySelector("details").open = true;
  let activityUpdates = 0;
  projectLive = {id: "B", diagnosis: detail, implementation: new Node("div"), revision: 4, nextExpiry: Infinity,
    patrolAt: data.patrol_at, activity: {refreshActivity() { activityUpdates++; }}};
  const dialog = byId("details");
  dialog.open = true;
  dialog.scrollTop = 120;
  request = url => new Promise(resolve => pending.push({path:url, resolve}));
  await refreshProjectDetail();
  assert.equal(pending.length, 2);
  data.patrol_at++;
  await refreshProjectDetail();
  assert.equal(activityUpdates, 1);
  assert.equal(pending[2].path, path + "?framework=");
  assert.match(detail.textContent, /0\.7\.30/);
  pending[2].resolve({...report, framework: "0.7.31", framework_source: "snapshot", framework_observed_at: 99});
  await flush();
  assert.match(detail.textContent, /0\.7\.31.*版本取自项目快照/);
  assert.equal(detail.querySelector("details").open, true);
  assert.equal(dialog.scrollTop, 120);
  assert.equal([...detail.walk()].filter(n => n.tag === "a").length, 2);
  projectLive = null;
  request = async () => ({alerts: [], workspaces: [
    {workspace: "abc", classification: "unclaimed", development_calls: 0, play_calls: 255887, last_seen: 100},
    {workspace: "xyz", classification: "cross-group", reporter: "gitlab:Alice", alias: "小明"}]});
  const activity = projectActivityPanel("/projects/B");
  await flush();
  assert.doesNotMatch(activity.textContent, /NaN|undefined/);
  assert.match(activity.textContent, /未识别.*绑定.*待认领.*0.*255,887.*跨组访问.*小明.*修改.*xyz/);
  assert.doesNotMatch(activity.textContent, /gitlab:Alice/);
  assert.equal(memberLabel({reporter: "Alice", alias: ""}), "Alice");
  const counts = [...activity.walk()].filter(n => n["data-label"] === "开发");
  assert.deepEqual(counts.map(n => n.textContent), ["0", "—"]);
  assert.equal(activity.querySelector("time").dateTime, "1970-01-01T00:01:40.000Z");
  process.stdout.write("ok");
})().catch(error => { console.error(error); process.exitCode = 1; });
""")

    def test_snapshot_hook_review_badge(self):
        self.run_script(r"""
const events = Object.fromEntries(["session_start", "user_prompt_submit", "post_tool_use", "stop", "interrupt"]
  .map(key => [key, "unapproved"]));
const snap = {point_in_time:true, tools:{}, packages:[], coverage:{codex:"unverified"}, enabled:[],
  codex_hooks:"complete", codex_hook_script:"current", codex_hook_evidence:{config:"ready", prepare:"current",
    SessionStart:"verified", UserPromptSubmit:"verified", PostToolUse:"verified", Stop:"verified",
    Interrupt:"verified", UnityMcp:"verified"},
  codex_hook_counts:{added:6, expected:6}, codex_hook_events:events, codex_hook_review:"unapproved"};
const reason = "五个反馈事件：尚未获授权。在 Codex 的钩子审查列表核对待授权的事件。";
const snapshotView = snapshotPanel({workspace:"abc12345", observed_at:100, data:snap, diagnosis:{review:reason}});
const label = snapshotView.querySelectorAll("dt").find(term => term.dataset.projectChange === "hook-review");
assert.equal(label.textContent, "钩子授权");
assert.match(snapshotView.textContent, /配置齐全（6\/6） 钩子授权 未授权（0\/5）/);
assert.match(snapshotView.textContent, /未授权（0\/5） 钩子执行 采样期间无新记录 已启用SDK\/Kit 无/);
assert.doesNotMatch(snapshotView.querySelectorAll("dt").map(n => n.textContent).join(), /Codex 钩子执行|钩子核对依据|任务反馈脚本/);
const evidence = snapshotView.querySelectorAll("details").find(n => n.className === "hook-evidence");
assert.equal(evidence.open, false);
assert.equal(evidence.firstChild.dataset.projectChange, "hook-script");
assert.ok(evidence.textContent.includes(reason));
assert.match(evidence.textContent, /记录任务的脚本是否已更新.*与安装包一致.*任务的开始、结束或中断/);
assert.match(evidence.textContent, /哪些钩子已配好.*采集前的准备记录/);
assert.equal(evidence.querySelectorAll("li").length, 6);
assert.ok(evidence.querySelectorAll("li").every(entry => entry.textContent.includes("已配好")));
const outdated = hookEvidence({data:{codex_hook_script:"outdated"}});
assert.ok(outdated.open);
assert.match(outdated.textContent, /旧脚本.*漏记任务结果/);
assert.doesNotMatch(outdated.textContent, /哪些钩子已配好/);
const absent = hookEvidence({data:{codex_hook_evidence:{config:"ready",Stop:"script_missing"}}});
assert.ok(absent.open);
assert.match(absent.textContent, /任务收尾.*需处理.*脚本文件缺失/);
assert.doesNotMatch(absent.textContent, /已更新|已配好 ✓/);
assert.equal(hookEvidence({data:{}}), null);
const badge = snapshotView.querySelectorAll("span").find(n => n.textContent === "未授权（0/5）");
assert.equal(badge.className, "pill warning");
assert.ok(badge.title.includes(reason));
for (const key of Object.keys(events)) events[key] = "ready";
delete snap.codex_hook_review;
assert.equal(hookReviewStatus(snap).textContent, "已授权（5/5）");
assert.equal(hookReviewStatus(snap).className, "pill success");
for (const state of ["unapproved", "disabled_unapproved"]) {
  events.stop = state;
  assert.equal(hookReviewStatus(snap).textContent, "部分授权（4/5）");
}
for (const state of ["disabled", "trust_unknown", "project_untrusted", "probe_unavailable", undefined]) {
  events.stop = state;
  const value = hookReviewStatus(snap);
  assert.doesNotMatch(value.textContent, /未授权|\//);
  assert.notEqual(value.className, "pill success");
}
assert.equal(hookReviewStatus({codex_hook_review:"unapproved"}).textContent, "有待授权项");
assert.equal(hookReviewStatus({}).textContent, "本次未采集");
process.stdout.write("ok");
""")

    def test_snapshot_hook_execution_uses_its_own_five_callbacks(self):
        """采样前一秒的工具回调保留到秒；授权、机会、队列和后来的独立上报不补写历史。"""
        self.run_script(r"""
const last = Date.parse("2026-12-16T19:11:18+08:00") / 1000;
const snap = {point_in_time:true, capture_started_at:last+1, tools:{}, packages:[],
  coverage:{codex:"unverified"}, codex_hooks:"complete", codex_hook_review:"ready"};
const runtime = {callbacks:{post_tool_use:last, user_prompt_submit:last-75, stop:last-86400},
  opportunities:{unity_mcp_receipt:last+3}, queue:{last_hook_ack_at:last+5}};
const record = {workspace:"01234567", observed_at:last+25, data:{...snap, codex_runtime:runtime}};
const execution = snapshotPanel(record).querySelector(".hook-execution");
assert.equal(execution.open, false);
assert.equal(execution.firstChild.querySelector(".pill").className, "pill success");
assert.match(execution.firstChild.textContent, /已执行 最近一次\s+19:11:18 执行详情/);
assert.equal(execution.firstChild.querySelector("time").dateTime, "2026-12-16T11:11:18.000Z");
const priorDay = hookExecution({...record, observed_at:last+86400});
assert.equal(priorDay.querySelector("time").textContent, preciseStamp(last));
assert.deepEqual(execution.querySelectorAll("li").map(row => row.textContent), [
  "会话开始 暂无执行记录", "提交请求 " + preciseStamp(last-75), "工具调用后 " + preciseStamp(last),
  "任务收尾 " + preciseStamp(last-86400), "任务中断 暂无执行记录",
]);
assert.doesNotMatch(execution.textContent, /Unity MCP|19:11:2|未观测到|待核对/);
const empty = {...snap, codex_runtime:{...runtime, callbacks:{}}};
const idle = hookExecution({data:empty});
assert.match(idle.firstChild.textContent, /^暂无执行记录/);
assert.equal(idle.firstChild.querySelector(".pill").className, "pill quiet");
const check = hookExecution({data:empty, hook_execution_hint:"请复查工具反馈"});
assert.ok(check.open);
assert.match(check.textContent, /待核对.*请复查工具反馈/);
assert.equal(hookExecution({data:{...snap, coverage:{}, codex_runtime:{queue:runtime.queue}}}).textContent, "本次未采集");
assert.equal(hookExecution({data:{...snap, coverage:{codex:"observed"}}}).textContent, "采样期间已执行");
assert.equal(hookExecution({data:{...record.data, point_in_time:false}}).textContent, "本次未采集");
process.stdout.write("ok");
""")

    def test_version_health_and_independent_workspace_checks(self):
        """版本健康沿用设备覆盖率，保留工作区检查明细，未知设备不能显示为零覆盖。"""
        self.run_script(r"""
(async () => {
  const scope = {id:"a", version:"0.7.30", expanded:new Set(), filters:new Map()};
  const report = {
    framework:scope.version, framework_source:"heartbeat", framework_observed_at:90, generated_at:100,
    settings:{cold_module_days:30},
    version_health:{coverage:{unit:"device",current:1,total:4}, behind:1, latest:"0.7.31", major:[], issues:[],
      conclusion:"暂无需升级", reason:"无优先修复", level:"healthy",
      releases:[{version:"0.7.31",changes:[{category:"新增",kind:"Added",title:"制作手册"}]}]},
    checks:[{code:"hook-trust", title:"钩子授权", summary:"1 个工作区有 5 项待授权", details:[{}]},
      {code:"cold-modules",title:"模块使用",summary:"有调用 1",details:[{}]}],
  };
  const page = new Node("main");
  page.append(...versionHealthSummary(report, scope, true));
  assert.match(page.textContent, /暂无需升级.*落后 1 版.*25%.*1\/4 台设备.*升级收益.*新增 1.*制作手册.*心跳确认于/);
  assert.doesNotMatch(page.textContent, /待授权|钩子|undefined|NaN/);
  assert.match(workspaceCheck(report, "hook-trust", scope).textContent, /钩子授权.*0.7.30.*5 项待授权/);
  report.version_health.issues = [{id:77, title:"框架缺陷", fixed_in:"0.7.31"}];
  report.version_health.coverage = {unit:"device",current:0,total:0,unknown_workspaces:11};
  page.replaceChildren(...versionHealthSummary(report, scope, false));
  assert.match(page.textContent, /暂无设备数据.*11 个工作区设备未知/);
  assert(!page.querySelector("progress"));
  assert.match(page.textContent, /已知缺陷.*1 项.*#77 框架缺陷.*修复版 0.7.31.*查看工作区与快照/);
  data = {patrol_at:100};
  resetUsageFilters(analysisFilters, 30);
  for (const [key, value] of [["project",scope.id], ["framework",scope.version]]) {
    analysisFilters[key].all = false;
    analysisFilters[key].values.add(value);
  }
  const panel = analysisWorkspaces();
  let calls = 0;
  request = async () => {calls++; return report;};
  await panel.paint();
  assert.equal(panel.element.hidden, false);
  assert.match(panel.element.textContent, /模块使用.*0.7.30.*近 30 天.*有调用 1/);
  analysisFilters.module.values.add("table");
  await panel.paint();
  assert.equal(panel.element.hidden, true);
  assert.equal(calls, 1);
  process.stdout.write("ok");
})().catch(error => { console.error(error); process.exitCode = 1; });
""")

    def test_version_filter_drilldown_and_beijing_time(self):
        self.run_script(r"""
(async () => {
  const at = Date.parse("2026-12-15T02:19:05+00:00") / 1000;
  assert.match(preciseStamp(at), /2026年12月15日 10:19:05/);
  assert.equal(tableTime(at).textContent, "2026-12-15 10:19");
  assert.match(stamp(at + 14*3600), /12月16日 00:19/);
  const heading = snapshotPanel({observed_at:at, received_at:at+86400, workspace:"abc12345",
    data:{framework:"0.7.29", unity:"6000.4.0f1", point_in_time:true, capture_started_at:at-6,
      git_user_name:"edmond", coverage:{}, packages:[], tools:{}}}).querySelector("summary");
  assert.match(heading.textContent, /采集于 2026年12月15日 10:19/);
  assert.match(heading.title, /北京时间.*10:18:59.*10:19:05/);
  assert.doesNotMatch(heading.textContent + heading.title, /12月16日/);
  const unnamed = {workspace:"1234567890abcdef",observed_at:at,data:{tools:{},packages:[],gitlab_username:"legacy"}};
  const old = snapshotPanel(unnamed).querySelector("summary").textContent;
  assert.match(old,/未上报 Git 名称 · 工作区 1234567890/);
  assert.doesNotMatch(old,/legacy|edmond/);
  const failed = snapshotPanel({...unnamed,diagnosis:{reporter:"Git 名称查询超时"}});
  assert.match(failed.querySelector("summary").textContent,/Git 名称查询超时 · 工作区 1234567890/);
  assert.doesNotMatch(failed.textContent,/未上报 Git 名称/);
  const versions = ["0.7.31", "0.7.9"].map(framework => ({framework, current: 2, total: 2}));
  const details = [
    {workspace: "abcdef", reporter:"甲", status:"risk", classification:"local", label:"含未授权", detail:"任务收尾", observed_at:at},
    {workspace: "uvwxyz", reporter:"乙", status:"clear", classification:"local", label:"已授权", detail:"已授权 5/5", observed_at:at}
  ];
  const requests = [];
  request = async path => {
    requests.push(path);
    const framework = new URL(path, "https://example.invalid").searchParams.get("framework") || versions[0]?.framework;
    return {versions, framework, generated_at: at, health:"medium", conclusion:"需要跟进", checks:[
      {code:"hook-trust", title:"钩子授权", status:"risk", summary:"检查结果", details}
    ]};
  };
  const box = diagnosisPanel([{id:"a", name:"项目"}], "a");
  const flush = () => new Promise(resolve => setImmediate(resolve));
  await flush();
  const version = box.querySelector("select");
  assert.match(version.textContent, /最新 · 0\.7\.31.*0\.7\.9/);
  assert.match(box.querySelector("a").href, /\.md\?framework=0\.7\.31$/);
  box.querySelector("button").click();
  assert.match(box.textContent, /甲.*任务收尾.*乙.*已授权/);
  const filter = [...box.walk()].filter(n=>n.tag==="select")[1];
  filter.value = "risk";
  filter.change();
  assert.doesNotMatch(box.textContent, /乙/);
  version.value = "0.7.9";
  version.change();
  await flush();
  await box.refreshDiagnosis();
  assert.match(requests.at(-1), /framework=0\.7\.9$/);
  assert.match(box.querySelector("a").href, /\.md\?framework=0\.7\.9$/);
  assert.match(box.textContent, /甲.*乙/);
  assert.doesNotMatch(box.textContent, /\+00:00|NaN|undefined/);
  versions.pop();
  await box.refreshDiagnosis();
  assert.match(requests.at(-1), /framework=$/);
  assert.match(box.textContent, /近 30 天/);
  assert.doesNotMatch(box.textContent, /0\.7\.9/);
  assert.match(box.querySelector("a").href, /\.md\?framework=0\.7\.31$/);
  versions.pop();
  await box.refreshDiagnosis();
  assert.match(box.textContent, /近 30 天暂无可选版本/);
  assert.match(box.querySelector("a").href, /internal\.md$/);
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
