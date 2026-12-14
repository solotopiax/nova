"use strict";

const byId = (id) => document.getElementById(id);
const statusNames = { open: "待处理", closed: "已处理" };
const outcomeNames = {
  executed: "已执行", success: "成功", partial: "部分完成", blocked: "有阻塞",
  failed: "失败", cancelled: "已取消", observed: "已观察",
};
const completedOutcomes = new Set(["executed", "success", "advanced", "recovered"]);
const usageSources = { codex: "Codex", editor: "Editor", legacy: "发起方未确认" };
const usageEntries = {
  action: "Nova Action", skill: "Skill 调用", "unity-cli": "Unity CLI", "nova-cli": "Nova CLI",
  inspector: "手动操作", "unity-mcp": "Unity MCP", "editor-tool": "Editor 工具", play: "Editor Play",
};
const coverageNames = {
  observed: "已观察", waiting: "待采集", registered: "已注册", not_observed: "未验证",
  connected: "已连接", installed: "已安装", unavailable: "未获得证据", ready: "可用",
  static: "静态证据", interrupted: "已中断", pending: "待分析",
  disconnected: "未连接", not_installed: "未安装", unknown: "本次未能核实", unverified: "本次未能核实",
};
const readyCoverageStates = new Set(["observed", "registered", "connected", "installed", "ready"]);
const unityMcpStates = {
  connected: "已连接", listening: "已监听", disconnected: "未连接", unknown: "本次未能核实", not_installed: "未安装", stale: "近期未上报",
};
const operatingSystemNames = { macos: "macOS", windows: "Windows", linux: "Linux" };
const hookStatuses = {
  complete: ["已加全", "success", "项目钩子已配置，绑定文件校验通过。任务反馈脚本版本和授权另行显示。"],
  pending: ["待追加", "warning", "工作区中还没有 Nova 自动反馈钩子。"],
  incomplete: ["不完整", "urgent", "工作区的反馈钩子或绑定脚本缺失，或校验未通过。"],
};
const reviewLabels = {
  ready: "已授权并启用", unapproved: "有待授权项", disabled: "有停用项",
  mixed: "有待授权和停用项", unknown: "本次未能核实",
};
const scriptLabels = {
  current: "与当时安装包一致", outdated: "仍绑定旧脚本，任务记录可能不完整",
  missing: "反馈入口或脚本缺失", unknown: "本次未能核实",
};
const hookConfigFacts = {
  ready: "已读到 Nova 钩子定义。",
  missing_file: "工程中未找到 .codex/hooks.json。",
  missing_hooks: "已读取 .codex/hooks.json，文件内没有 hooks 配置。",
  no_nova: "已读取项目钩子配置，其中没有 Nova 反馈条目。",
  invalid_json: "项目钩子文件无法解析。请检查 .codex/hooks.json 的 JSON 内容。",
  invalid_shape: "钩子配置结构无效。请检查 .codex/hooks.json 中的 hooks 对象。",
  too_large: "项目钩子文件超过 64 KiB 的读取上限。请检查文件内容和大小。",
  unsafe_path: "钩子配置路径存在文件类型或链接冲突。请检查工程内的 .codex 和 hooks.json。",
  access_denied: "读取项目钩子配置时被拒绝。请检查 Unity 运行账号的读取权限。",
  io_error: "读取项目钩子配置时发生文件读写错误。请在该工作区核对文件可读性。",
};
const hookPreparationFacts = {
  not_observed: "采样时没有可用的准备记录。请在当前工程的 Unity Console 查看反馈入口准备结果。",
  current: "已有 Nova 反馈入口通过准备检查。",
  updated: "Unity 已写入 Nova 反馈入口。",
  no_repository: "Git 未识别到此工程所属的仓库。请核对工程目录是否位于预期的 Git 工作区。",
  git_unavailable: "Git 已返回失败结果。请在该工程核对 Git 状态和 Unity Console 的提示。",
  git_timeout: "Git 查询超过等待时间。请核对工作站响应情况及后续自动重试结果。",
  git_process_error: "Unity 未取得 Git 进程退出结果。请核对 Unity 运行账号能否启动和访问 Git。",
  config_path_conflict: "工程的钩子配置路径被其他文件、目录或链接占用。请核对 .codex/hooks.json。",
  config_tracked: "Git 已跟踪项目钩子配置。请与项目维护者核对该文件的管理方式。",
  custom_config: "Unity 已保留原钩子配置。请在该工程的 Unity Console 查看具体原因，例如 Nova 条目被修改、条目重复或配置文件过大。",
  invalid_config: "已有配置无法解析。请检查 .codex/hooks.json 的 JSON 内容。",
  access_denied: "准备反馈文件时被拒绝。请核对 Unity 运行账号对相关目录的权限。",
  io_error: "读写反馈文件时出错。请核对工作区文件状态并查看下一次准备结果。",
  script_path_conflict: "反馈脚本路径存在文件类型或链接冲突。请检查 Library/Nova/Issues。",
  script_modified: "本地反馈脚本内容与预期不符。请与项目维护者核对已有更改。",
  package_script_missing: "安装包内的反馈脚本尚未就绪。请核对 Framework 包解析结果。",
  config_changed: "准备期间项目配置发生变化。请在配置稳定后查看下一次准备结果。",
  explicit_include: "工程 Git 规则显式保留钩子配置。请与维护者核对这条规则。",
  exclude_unverified: "无法确认 Git 本机排除文件的位置。请核对工程仓库与 Git 配置。",
  exclude_link: "Git 本机排除文件路径含有链接。请核对仓库的 info/exclude 路径。",
  not_ignored: "准备后 Git 仍会显示钩子配置。请核对该文件的忽略规则。",
  ledger_unavailable: "本地反馈记录目录未就绪。请在该工程的 Unity Console 查看目录检查结果。",
};
const hookEventLabels = {
  SessionStart: "会话开始", UserPromptSubmit: "任务开始", PostToolUse: "框架功能使用",
  Stop: "任务收尾", Interrupt: "任务中断", UnityMcp: "Unity MCP 调用",
};
const hookEventFacts = {
  missing_entry: "缺少条目，请核对项目钩子配置",
  definition_mismatch: "条目与预期定义不匹配，请核对事件配置及绑定命令",
  script_missing: "绑定的脚本文件缺失，请核对 Library/Nova/Issues 中的脚本",
  script_path_conflict: "脚本路径存在类型或链接冲突，请核对绑定目标",
  script_digest_mismatch: "脚本内容与绑定时的摘要不同，请核对文件是否被修改",
  access_denied: "校验脚本时读取被拒绝，请检查文件权限",
  io_error: "校验脚本时发生读写错误，请检查该工作区的反馈文件",
};
const titles = { workbench: "工作台", alerts: "告警", projects: "项目", issues: "问题", reports: "报告", settings: "设置", analysis: "使用分析", usage: "使用记录", studio: "制作体系能力使用观测", disk: "磁盘清理", overview: "总览" };
const sortOptions = [["latest", "最新时间"], ["count", "触发次数"]];
const pageSizes = [10, 50, 100, 200];
const listPages = new Map();
const unreadSections = ["projects", "issues", "usage"];
const unreadUnits = { projects: "个项目", issues: "个问题", usage: "组调用" };
const unreadOnly = new Set();
const legacyReadStoragePrefix = "nova-issues.read.v1:";
const readStoragePrefix = "nova-issues.read.v2:";
const date = new Intl.DateTimeFormat("zh-CN", { dateStyle: "medium", timeStyle: "short" });
const usageNumber = new Intl.NumberFormat("zh-CN");
const usagePercent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 1 });
const usageDimensions = [["module", "按模块"], ["project_modules", "按项目和模块"], ["editor_operations", "按 Editor 发起的操作"],
  ["codex_operations", "按 Codex 发起的操作"], ["entry", "按操作类型"]];
const operationDrivers = { editor_operations: "editor", codex_operations: "codex" };
const usageChart = { dimension: "module", search: "", historyOnly: false };
const studioDefaults = { days: 30, team: "", project: "", section: "assets", category: "", search: "" };
const studioFilters = { ...studioDefaults };
let session = null;
let data = null;
let readProgress = {};
let unreadRows = {};
let unreadUsageIds = new Set();
const displayedUsageGroups = new Set();
let view = "workbench";
let workbenchDetail = "";
const workbenchTitles = { stream: "上报断流", versions: "框架版本分布", cross: "跨组项目" };
let loadCounter = 0;
let refreshing = false;
const diskCleanupPath = "/api/maintainer/disk-cleanup";
const diskConfirmation = "清空全部历史数据";
const diskScopes = {
  routine: {
    name: "日常清理",
    description: "保留最近一份可用的自动备份，删除其余自动备份和临时备份文件，并清空服务日志。项目历史数据会保留。",
  },
  all: {
    name: "清空全部历史数据",
    description: "永久删除所有项目的上报历史、问题、使用统计、归档和自动备份，并清空本服务日志。保留项目登记、上报凭据、团队设置和维护台账号。",
  },
};
let disk = {};
let days = 14;
let reportDays = 7;
let paintLists = null;
let paintUnreadList = null;
let unreadListNeedsPaint = false;
let projectLive = null;
let dialogHasEdits = null;
const filters = {
  projectActivity: "",
  search: "", issueProject: "", status: "open", includeRecurred: true, issueSort: "latest",
  projectModuleSort: "count",
};

const timelineDimensions = {
  source: "来源", entry: "操作类型", project: "项目", module: "模块", operation: "操作",
  reporter: "上报人", framework: "Framework", unity: "Unity", outcome: "结果", os: "操作系统", days: "最近",
};
const usagePeriods = ["1", "7", "14", "30"];
const analysisPrimaryKeys = ["days", "project", "module", "source", "entry"];
const analysisExtraKeys = ["operation", "outcome", "reporter", "framework", "unity", "os"];
const analysisFilters = createUsageFilters([...analysisPrimaryKeys, ...analysisExtraKeys]);
const extraTimelineKeys = ["source", "entry", "reporter", "framework", "unity", "os"];
const expandedUsageFilters = new Set();
const timelineFilters = createUsageFilters(Object.keys(timelineDimensions));
const projectReportDimensions = {
  team: ["团队", "未设置团队"], framework: ["Framework 版本", "待上报"], unity: ["Unity 版本", "暂无"],
};
const projectReportFilters = createUsageFilters(Object.keys(projectReportDimensions));
const projectListFilters = createUsageFilters(Object.keys(projectReportDimensions));

/** 全选时只存被取消的值，清空后只存重新勾选的值。 */
function createUsageFilters(keys) {
  return Object.fromEntries(keys.map(key => [key, { all: true, values: new Set() }]));
}

function resetUsageFilters(fields, period) {
  for (const field of Object.values(fields)) {
    field.all = true;
    field.values.clear();
  }
  if (period) {
    fields.days.all = false;
    fields.days.values.add(String(period));
  }
}

function usageMatches(field, value) {
  return field.all !== field.values.has(value);
}

function noUsageSelection(fields) {
  return Object.values(fields).some(field => !field.all && field.values.size === 0);
}

function usageWindowDays(fields) {
  return Math.max(0, ...usagePeriods.filter(value => usageMatches(fields.days, value)));
}

function usageFilterQuery(fields) {
  const query = new URLSearchParams({ days: usageWindowDays(fields) });
  for (const [key, field] of Object.entries(fields)) {
    if (key === "days") continue;
    for (const value of field.values) query.append(field.all ? `exclude_${key}` : key, value);
  }
  return query;
}

function node(tag, text, className) {
  const value = document.createElement(tag);
  if (text !== undefined && text !== null) value.textContent = String(text);
  if (className) value.className = className;
  return value;
}

function button(text, action, className = "secondary") {
  const element = node("button", text, className);
  element.type = "button";
  element.addEventListener("click", action);
  return element;
}

function showError(element, message) {
  element.textContent = message || "";
  element.hidden = !message;
}

function stamp(value) {
  return value ? date.format(new Date(value * 1000)) : "暂无";
}

/** 列表保留完整年月日和本地时间，避免拆散日期或省略跨年信息。 */
function tableTime(value) {
  if (!value) return "暂无";
  const at = new Date(value * 1000);
  const two = n => String(n).padStart(2, "0");
  const day = [at.getFullYear(), two(at.getMonth() + 1), two(at.getDate())].join("-");
  const time = node("time", day + " " + two(at.getHours()) + ":" + two(at.getMinutes()));
  time.dateTime = at.toISOString();
  time.title = preciseStamp(value);
  return time;
}

function projectName(id) {
  return data.projects.find((project) => project.id === id)?.name || id;
}

async function request(path, body, method = body === undefined ? "GET" : "POST") {
  const headers = method === "GET" ? {} : { "X-Nova-CSRF": session?.csrf || "" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const response = await fetch(path, {
    method,
    cache: "no-store",
    headers,
    body: JSON.stringify(body),
  });
  const result = await response.json();
  if (response.status === 401 && session) setSession(null);
  if (!response.ok) {
    const failure = new Error(result.error || `请求失败（${response.status}）`);
    failure.status = response.status;
    throw failure;
  }
  return result;
}

/** 同一浏览器按账号和栏目保存连续已读位置及单独查阅的上报。 */
function readKey(section, prefix = readStoragePrefix) {
  return `${prefix}${session.username}:${section}`;
}

/** 合并当前页面和其它标签页记录的已读进度。 */
function currentReadProgress(section) {
  const current = readProgress[section];
  let saved;
  try {
    const value = JSON.parse(localStorage.getItem(readKey(section)));
    if (Number.isSafeInteger(value?.after) && value.after >= 0 && Array.isArray(value.viewed)) saved = value;
  } catch {
    // 浏览器存储不可用时使用当前页面的进度。
  }
  if (!current && !saved) return undefined;
  const after = Math.max(current?.after ?? 0, saved?.after ?? 0);
  const viewed = new Set([...(current?.viewed || []), ...(saved?.viewed || []).filter(Number.isSafeInteger)]);
  return { after, viewed };
}

/** 带上本机已有的栏目版本与已读位置，首次使用时沿用旧版进度。 */
function dashboardQuery() {
  const query = new URLSearchParams({ days });
  for (const section of unreadSections) {
    if (data?.versions[section]) query.set(`${section}_version`, data.versions[section]);
    const progress = currentReadProgress(section);
    if (progress) query.set(`${section}_after`, progress.after);
    else {
      try {
        const count = Number(localStorage.getItem(readKey(section, legacyReadStoragePrefix)) ?? -1);
        if (Number.isSafeInteger(count) && count >= 0) query.set(`${section}_seen`, count);
      } catch {
        // 没有已保存的进度时，从服务器当前数据开始计数。
      }
    }
  }
  return query;
}

/** 更新侧栏的未读条目数，按需同步已展示的条目红点和次数增量。 */
function updateUnread({ sidebarOnly = false } = {}) {
  const activity = data?.activity;
  for (const section of unreadSections) {
    const rows = new Map();
    const sectionActivity = activity?.sections?.[section];
    if (session && sectionActivity) {
      const { after, items } = sectionActivity;
      const progress = currentReadProgress(section) || { after, viewed: new Set() };
      let nextAfter = activity.latest;
      for (const [id, key] of items) {
        if (id <= progress.after || progress.viewed.has(id)) continue;
        if (!rows.has(key)) rows.set(key, []);
        rows.get(key).push(id);
        nextAfter = Math.min(nextAfter, id - 1);
      }
      nextAfter = Math.max(progress.after, nextAfter);
      const viewed = [...progress.viewed].filter((id) => id > nextAfter).sort((a, b) => a - b);
      readProgress[section] = { after: nextAfter, viewed: new Set(viewed) };
      try {
        const key = readKey(section);
        const value = JSON.stringify({ after: nextAfter, viewed });
        if (localStorage.getItem(key) !== value) localStorage.setItem(key, value);
      } catch {
        // 继续使用本页已读进度。
      }
    }
    unreadRows[section] = rows;
    if (section === "usage") {
      unreadUsageIds = new Set([...rows.values()].flat());
      for (const id of displayedUsageGroups) {
        if (!unreadUsageIds.has(id)) displayedUsageGroups.delete(id);
      }
    }
    const count = rows.size;
    const item = byId("nav").querySelector(`[data-view="${section}"]`);
    const badge = item?.querySelector(".nav-unread");
    if (!item || !badge) continue;
    badge.textContent = count || "";
    badge.hidden = count === 0;
    if (count) {
      const suffix = section === "usage" ? "未读" : "有未读上报";
      const label = `${count} ${unreadUnits[section]}${suffix}`;
      item.title = label;
      item.setAttribute("aria-label", `${titles[section]}，${label}`);
    } else {
      item.removeAttribute("title");
      item.removeAttribute("aria-label");
    }
  }
  const markAll = byId("mark-all-read");
  if (markAll) markAll.disabled = !unreadRows[view]?.size;
  for (const item of document.querySelectorAll("button[data-usage-receipt]")) updateTimelineReadButton(item);
  if (sidebarOnly) {
    for (const item of document.querySelectorAll('button[data-unread-section="projects"]')) {
      item.dataset.unreadThrough = activity?.latest ?? 0;
      updateUnreadButton(item);
    }
    return;
  }
  for (const item of document.querySelectorAll("button[data-unread-section]")) updateUnreadButton(item);
  for (const item of document.querySelectorAll(".unread-increment")) updateUnreadIncrement(item);
}

/** 将本栏截至最近一次刷新收到的上报全部标为已读。 */
function markSectionRead(section) {
  if (!unreadRows[section]?.size) return;
  const progress = readProgress[section];
  progress.after = Math.max(progress.after, data.activity.latest);
  updateUnread();
  refreshUnreadList(section);
}

/** 已读后更新当前筛选结果，详情打开期间保留原有列表。 */
function refreshUnreadList(section) {
  if ((view !== section && !(view === "analysis" && section === "usage")) || !unreadOnly.has(view)) return;
  if (byId("details").open) unreadListNeedsPaint = true;
  else paintUnreadList?.({ background: true });
}

/** 只取当前条目渲染时已到达的上报，避免把后台新收到的上报计入旧列表。 */
function unreadItemIds(item) {
  const through = Number(item.dataset.unreadThrough);
  const ids = unreadRows[item.dataset.unreadSection]?.get(item.dataset.unreadKey) || [];
  return ids.filter((id) => id <= through);
}

/** 显示条目红点，并向读屏软件提供该条目的未读数量。 */
function updateUnreadButton(item) {
  const indicator = item.querySelector(".row-unread");
  const count = unreadItemIds(item).length;
  indicator.hidden = count === 0;
  indicator.setAttribute("aria-label", `${count} 条未读`);
}

function markProjectChange(element, changed) {
  let indicator = element.querySelector(":scope > .project-unread");
  if (!indicator && changed) {
    indicator = node("span", null, "row-unread project-unread");
    indicator.setAttribute("role", "img");
    indicator.setAttribute("aria-label", "有更新");
    element.prepend(indicator);
  }
  if (indicator) indicator.hidden = !changed;
}

function projectChangeValue(value, changed) {
  if (!changed) return value;
  const wrapper = node("span");
  wrapper.append(value);
  markProjectChange(wrapper, true);
  return wrapper;
}

/** 在当前条目显示渲染时已收到且尚未查阅的上报数量。 */
function updateUnreadIncrement(item) {
  const count = unreadItemIds(item).length;
  item.textContent = count ? `+${count}` : "";
  item.hidden = count === 0;
}

/** 在同一条目的总次数后显示当前浏览器尚未查看的上报数。 */
function countWithUnread(section, key, total) {
  const count = node("span", String(total), "count-with-unread");
  const increment = node("span", null, "unread-increment");
  increment.dataset.unreadSection = section;
  increment.dataset.unreadKey = key;
  increment.dataset.unreadThrough = data.activity.latest;
  increment.setAttribute("aria-hidden", "true");
  count.append(increment);
  updateUnreadIncrement(increment);
  return count;
}

/** 打开条目成功后，只标记点击时已出现在该条目上的上报。 */
function unreadButton(section, key, label, open) {
  const item = button(null, async () => {
    const account = session;
    const ids = unreadItemIds(item);
    if (!await open(ids) || account !== session || !ids.length) return;
    const progress = readProgress[section];
    for (const id of ids) progress.viewed.add(id);
    updateUnread();
    refreshUnreadList(section);
  }, "link");
  item.append(label);
  addUnreadIndicator(item, section, key);
  return item;
}

/** 项目或问题的红点只对应渲染时已到达的上报。 */
function addUnreadIndicator(item, section, key) {
  item.dataset.unreadSection = section;
  item.dataset.unreadKey = key;
  item.dataset.unreadThrough = data.activity.latest;
  const indicator = node("span", null, "row-unread");
  indicator.setAttribute("role", "img");
  item.prepend(indicator);
  updateUnreadButton(item);
}

/** 清除上一会话的页面数据与临时已读进度。 */
/** 切换账号时丢弃上个账号的筛选、缓存和进行中的页面请求。 */
function setSession(value) {
  saveDisplayedUsage();
  displayedUsageGroups.clear();
  session = value;
  data = null;
  disk = {};
  updateCapacityBadge(0);
  readProgress = {};
  unreadRows = {};
  unreadOnly.clear();
  listPages.clear();
  expandedUsageFilters.clear();
  resetUsageFilters(projectReportFilters);
  resetUsageFilters(projectListFilters);
  resetUsageFilters(analysisFilters, days);
  resetUsageFilters(timelineFilters, days);
  Object.assign(usageChart, { dimension: "module", search: "", historyOnly: false });
  Object.assign(studioFilters, studioDefaults);
  reportDays = 7;
  workbenchDetail = "";
  Object.assign(alertFilters, alertDefaults);
  Object.assign(highAlertFilters, alertDefaults);
  byId("sidebar-status").hidden = true;
  byId("nav-alert-count").hidden = true;
  byId("nav-workbench").removeAttribute("title");
  paintLists = null;
  paintUnreadList = null;
  unreadListNeedsPaint = false;
  refreshing = false;
  loadCounter++;
  byId("login").hidden = Boolean(value);
  byId("workspace").hidden = !value;
  byId("account").textContent = value?.username || "";
  byId("content").replaceChildren();
  updateUnread();
  if (!value && byId("details").open) byId("details").close();
}

function pill(text, tone = "") {
  return node("span", text, `pill ${tone}`.trim());
}

/** 用文字和颜色同时标记已通过、已完成或待核对的状态。 */
function statusPill(text, complete) {
  return pill(text, complete ? "success" : "warning");
}

/** 按环境快照的上报值显示工具版本和状态。 */
function snapshotToolStatus(item) {
  const status = node("span", item.version ? `${item.version} ` : "");
  status.append(statusPill(coverageNames[item.state] || item.state, readyCoverageStates.has(item.state)));
  return status;
}

function table(headers, rows) {
  if (!rows.length) return node("p", "暂无符合条件的记录", "empty");
  const wrapper = node("div", null, headers.length >= 5 ? "scroll data-grid" : "scroll compact-grid");
  const element = node("table");
  const head = element.createTHead().insertRow();
  headers.forEach((title, i) => {
    const th = node("th", title, typeof rows[0][i] === "number" ? "number-cell" : "");
    th.scope = "col";
    head.append(th);
  });
  const body = element.createTBody();
  for (const row of rows) {
    const tr = body.insertRow();
    for (const [index, cell] of row.entries()) {
      const td = tr.insertCell();
      td.setAttribute("data-label", headers[index]);
      if (cell instanceof Node) td.append(cell);
      else {
        const text = String(cell ?? "—");
        td.textContent = text;
        if (typeof cell === "number") td.className = "number-cell";
        else if (text.length <= 8 || /^\d{4}年\d{1,2}月\d{1,2}日\s/.test(text)) td.className = "short-cell";
      }
    }
  }
  wrapper.append(element);
  return wrapper;
}

function panel(title, ...content) {
  const box = node("section", null, "panel");
  if (title) box.append(node("h2", title));
  box.append(...content);
  return box;
}

/** 创建带标签的下拉框，筛选控件可以在选项变化时刷新结果。 */
function control(label, field, options, run) {
  const box = node("label", label);
  const select = node("select");
  for (const [value, name] of options) {
    const option = node("option", name);
    option.value = value;
    select.append(option);
  }
  select.value = String(field);
  if (run) select.addEventListener("change", () => run(select.value));
  box.append(select);
  return box;
}

function filter(name, label, options, repaint) {
  return control(label, filters[name], options, (value) => {
    filters[name] = value;
    repaint();
  });
}

/** 各栏目独立开关未读筛选，并从筛选结果的第一页开始查看。 */
function unreadFilter(section, repaint) {
  const label = node("label", null, "unread-filter");
  const input = node("input");
  input.type = "checkbox";
  input.checked = unreadOnly.has(section);
  input.addEventListener("change", () => {
    if (input.checked) unreadOnly.add(section);
    else unreadOnly.delete(section);
    repaint({ reset: true, background: true });
  });
  label.append(input, "仅未读");
  return label;
}

/** 筛选范围改变时回到第一页，保留该列表选定的每页条数。 */
function resetListPage(id) {
  const state = listPages.get(id);
  if (state) state.page = 1;
}

/** 在浏览器中对已加载的结果取页，筛选后页码最多到新的末页。 */
function localListPage(items, page, size) {
  const total = items.length;
  const number = Math.min(page, Math.max(1, Math.ceil(total / size)));
  return { items: items.slice((number - 1) * size, number * size), page: number, total };
}

/** 分析和列表沿用当前浏览器收到的上报及其已读进度。 */
function unreadSelection(section) {
  const through = data.activity.latest;
  const { after, viewed } = currentReadProgress(section) || { after: through, viewed: [] };
  return { after, through, viewed: [...viewed].filter(id => id > after && id <= through) };
}

/** 让服务端在分页前应用筛选。 */
async function remoteListPage(resource, filters, page, size, onlyUnread = false) {
  const query = new URLSearchParams(filters);
  query.set("page", page);
  query.set("page_size", size);
  const timeline = resource === "usage-timeline";
  const section = timeline ? "usage" : resource;
  if (onlyUnread && !unreadRows[section]?.size) return localListPage([], page, size);
  const selection = onlyUnread ? unreadSelection(section) : undefined;
  const result = await request(`/api/maintainer/${resource}?${query}`, selection);
  return { items: result[resource], ...result.pagination };
}

/** 每张列表独立保存页码和条数，过期请求不能覆盖新的翻页或筛选结果。 */
function paginatedList(id, title, defaultSize, readPage, renderRows, availableSizes = pageSizes.filter(size => size >= defaultSize), topControls, onDisplayed) {
  const state = listPages.get(id) || { page: 1, size: defaultSize };
  listPages.set(id, state);
  const element = node("div");
  const results = node("div");
  const footer = node("div", null, "pagination");
  footer.setAttribute("role", "group");
  footer.setAttribute("aria-label", `${title}分页`);
  const summary = node("span", null, "pagination-summary");
  summary.setAttribute("role", "status");
  const sizes = availableSizes.map((size) => [size, `${size} 条`]);
  const sizeControl = control("每页", state.size, sizes, (value) => {
    state.size = Number(value);
    paint({ reset: true });
  });
  sizeControl.querySelector("select").setAttribute("aria-label", `${title}每页条数`);
  const previous = button("上一页", () => move(-1));
  const next = button("下一页", () => move(1));
  previous.disabled = next.disabled = true;
  const navigation = node("div", null, "pagination-buttons");
  navigation.append(previous, next);
  const topSummary = topControls && node("span", null, "pagination-summary");
  const topPrevious = topControls && button("上一页", () => move(-1));
  const topNext = topControls && button("下一页", () => move(1));
  if (topControls) {
    topControls.setAttribute("role", "group");
    topControls.setAttribute("aria-label", `${title}顶部翻页`);
    topControls.append(topSummary, sizeControl, topPrevious, topNext);
    footer.append(summary, navigation);
  } else {
    footer.append(summary, sizeControl, navigation);
  }
  element.append(results, footer);

  let timer;
  let latest = 0;
  let lastPage = 1;

  /** 翻页时保留页脚和键盘焦点，待新一页返回后替换表格。 */
  function move(delta) {
    state.page = Math.max(1, Math.min(lastPage, state.page + delta));
    paint({ background: true });
  }

  /** 读取当前页，筛选时清除旧结果，翻页时继续显示现有表格。 */
  function paint({ reset = false, delay = 0, background = false } = {}) {
    if (reset) state.page = 1;
    clearTimeout(timer);
    const run = ++latest;
    if (!background) {
      results.replaceChildren(node("p", "正在读取…", "empty"));
      summary.textContent = "";
      previous.disabled = next.disabled = true;
    }
    syncTopControls();
    results.setAttribute("aria-busy", "true");
    timer = setTimeout(async () => {
      if (!element.isConnected) return;
      try {
        const { items, page, total } = await readPage(state.page, state.size);
        if (run !== latest || !element.isConnected) return;
        state.page = page;
        lastPage = Math.max(1, Math.ceil(total / state.size));
        const content = renderRows(items, page);
        if (results.firstChild !== content) results.replaceChildren(content);
        onDisplayed?.();
        summary.textContent = total ? `第 ${page} / ${lastPage} 页 · 共 ${total} 条` : "共 0 条";
        previous.disabled = page <= 1;
        next.disabled = page >= lastPage;
      } catch (error) {
        if (run === latest && element.isConnected) {
          results.replaceChildren(node("p", error.message, "error"));
          summary.textContent = "";
          previous.disabled = next.disabled = true;
        }
      } finally {
        if (run === latest) {
          results.removeAttribute("aria-busy");
          syncTopControls();
        }
      }
    }, delay);
  }
  function syncTopControls() {
    if (!topControls) return;
    topSummary.textContent = summary.textContent;
    topPrevious.disabled = previous.disabled;
    topNext.disabled = next.disabled;
  }
  return { element, paint };
}

/** 显示上报确认的包标识及版本，缺少归因时由调用处省略。 */
function issuePackage(packageInfo) {
  if (!packageInfo) return null;
  const label = packageInfo.version ? `${packageInfo.id}@${packageInfo.version}` : packageInfo.id;
  return node("code", label, "issue-package");
}

/** 复发记录缺少包归属时，单独说明上报时的 Framework 版本。 */
function issueVersion(issue) {
  if (!issue.recurred || issue.package?.version) return issuePackage(issue.package);
  if (issue.package) return node("code", `${issue.package.id}（版本未知）`, "issue-package");
  return issue.framework_version ? `所属包未知，上报时 Framework ${issue.framework_version}` : "所属包和发生版本未知";
}

/** 总览和问题列表共用同一张表，并标记有新发生记录的问题。 */
function issueRows(issues, checkboxFor) {
  const headers = ["问题", "所属包 / 版本", "状态", "影响项目", "发生次数", "最近发生"];
  if (checkboxFor) headers.unshift("选择");
  const result = table(headers, issues.map((item) => {
    const projects = button(item.projects, () => openIssueProjects(item.id), "link issue-project-count");
    projects.setAttribute("aria-label", `查看问题 #${item.id} 影响的 ${item.projects} 个项目`);
    const title = unreadButton("issues", String(item.id), `#${item.id}  ${item.title}`, () => openIssue(item.id));
    const status = node("span");
    status.append(statusPill(statusNames[item.status], item.status === "closed"));
    if (item.recurred) status.append(" ", pill("处理后有新发生", "warning"));
    const cells = [title, issueVersion(item), status, projects,
      countWithUnread("issues", String(item.id), item.occurrences), preciseStamp(item.last_seen)];
    if (checkboxFor) cells.unshift(checkboxFor(item));
    return cells;
  }));
  result.classList?.add("issues-table");
  return result;
}

/** 读取当前问题的项目名单，关闭弹窗后忽略该次查询结果。 */
async function openIssueProjects(id) {
  const title = `#${id} 受影响的项目`;
  const loading = node("p", "正在读取项目…", "empty");
  const options = { closeOnBackdrop: true };
  openDialog(title, [loading], options);
  try {
    const { projects } = await request(`/api/maintainer/issues/${id}/projects`);
    if (!loading.isConnected || !byId("details").open) return;
    const list = node("ul", null, "issue-projects");
    for (const project of projects) {
      const item = node("li");
      item.append(unreadButton("projects", project.id, project.name, () => openProject(project.id)));
      list.append(item);
    }
    openDialog(title, [projects.length ? list : node("p", "暂无受影响的项目", "empty")], options);
  } catch (failure) {
    if (loading.isConnected && byId("details").open) openDialog(title, [node("p", failure.message, "error")], options);
  }
}

function activeProject(project) {
  return project.last_seen && data.server_time - project.last_seen <= 86400;
}

function teamControl(project, returnToProject = false) {
  const control = node("div", null, "project-team");
  if (project.team) control.append(node("span", project.team));
  const edit = button(project.team ? "修改" : "设置团队", () => editTeam(project, returnToProject), "link");
  edit.setAttribute("aria-label", `修改 ${project.name} 的团队`);
  control.append(edit);
  return control;
}

/** 工作区已按上报时间倒序排列。筛选选项和表格读取同一份项目汇总，每列取最近的有效版本。 */
function projectReports() {
  const reports = new Map(data.projects.map(project => [project.id, {
    ...project, framework: "", unity: "", reporter: "", snapshotAt: 0,
    hasImplementation: false, hasSnapshotState: false, hasSnapshotImplementation: false,
  }]));
  for (const item of data.snapshot_states || []) {
    const report = reports.get(item.project_id);
    if (!report) continue;
    if (!report.hasSnapshotState) report.reporter = item.git_user_name || "";
    report.hasSnapshotState = true;
    report.unity ||= reportedVersion(item.unity, "");
    report.snapshotAt = Math.max(report.snapshotAt, item.observed_at);
    report.framework ||= reportedVersion(item.editor_framework, "");
    if (item.implementation) {
      report.framework ||= reportedVersion(item.implementation.editor_framework ?? item.editor_framework, "");
      report.hasImplementation = true;
      report.hasSnapshotImplementation = true;
    }
  }
  for (const item of data.workspaces) {
    const report = reports.get(item.project_id);
    if (!report || report.hasSnapshotState) continue;
    report.unity ||= reportedVersion(item.unity, "");
    report.reporter ||= item.git_user_name || "";
    report.snapshotAt = Math.max(report.snapshotAt, item.observed_at);
  }
  for (const item of data.implementation || []) {
    const report = reports.get(item.project_id);
    if (!report || report.hasSnapshotImplementation) continue;
    report.framework ||= reportedVersion(item.editor_framework, "");
    report.hasImplementation = true;
  }
  return [...reports.values()];
}

/** 项目列表沿用快照里的 Git user.name；旧版没有姓名时明确标出缺失。 */
function projectReporter(project) {
  const name = project.reporter || "";
  const reporter = node("span", name || (project.snapshotAt ? "未上报 Git 名称" : "暂无快照"));
  if (project.snapshotAt) reporter.title = `工程的 Git user.name · 最近快照 ${preciseStamp(project.snapshotAt)}`;
  return reporter;
}

/** 汇总项目环境和实施状态，并标记新登记或收到新上报的项目。 */
function projectRows(projects) {
  const result = table(["项目", "团队", "Framework", "Unity", "实施状态", "最近上报人", "最近快照", "下载诊断", "屏蔽"], projects.map((project) => {
    const name = unreadButton("projects", project.id, project.name, (ids) => openProject(project.id, ids));
    const download = node("a", "内部排查附件", "diagnostic-download");
    download.href = `/api/maintainer/projects/${encodeURIComponent(project.id)}/diagnostics.md`;
    download.setAttribute("aria-label", `下载 ${project.name} 的诊断 Markdown`);
    const screening = button("屏蔽项目", () => toggleProjectScreening(project, true));
    screening.setAttribute("aria-label", `屏蔽项目 ${project.name}`);
    return [
      name, teamControl(project), project.framework || "待上报", project.unity || "暂无",
      implementationSummary(project.id, project.hasImplementation), projectReporter(project),
      tableTime(project.snapshotAt), download, screening,
    ];
  }));
  result.classList?.add("projects-table");
  return result;
}

/** 屏蔽只改变维护台可见范围；项目上报留在服务端，解除后会重新纳入页面和统计。 */
async function toggleProjectScreening(project, screened) {
  try {
    await request(`/api/maintainer/projects/${encodeURIComponent(project.id)}/screening`, {
      screened, previous_screened: !screened,
    });
    await refresh(true);
  } catch (failure) {
    showError(byId("page-error"), failure.message);
  }
}

function screenedProjectRows(projects) {
  return table(["项目", "标识", "操作"], projects.map(project => {
    const restore = button("解除屏蔽", () => toggleProjectScreening(project, false), "primary");
    restore.setAttribute("aria-label", `解除屏蔽 ${project.name}`);
    return [project.name, project.id, restore];
  }));
}

/** 显示项目已确认的三工具配置进度。 */
function implementationSummary(projectId, hasReport) {
  const tools = data.configured_tools?.[projectId];
  const summary = Array.isArray(tools) ? statusPill(`三工具已配置 ${tools.length}/3`, tools.length === 3)
    : hasReport ? node("span", "配置汇总待取得", "muted") : statusPill("待上报", false);
  summary.dataset.toolSummaryProject = projectId;
  return summary;
}

/** 两个项目列表共用筛选和分页，各自保存勾选；栏目的额外条件也在分页前匹配。 */
function projectReportList(id, title, selections, includeProject = () => true) {
  const reports = projectReports();
  const dimensions = Object.keys(projectReportDimensions);
  const list = paginatedList(id, title, 10, (page, size) => {
    const matches = reports.filter(project => includeProject(project) &&
      dimensions.every(key => usageMatches(selections[key], project[key] || "")));
    return localListPage(matches, page, size);
  }, projectRows);
  const controls = node("div", null, "timeline-filters project-report-filters");
  for (const key of dimensions) {
    const [label, missing] = projectReportDimensions[key];
    const picker = multiSelectFilter(label, selections[key], value => value || missing, () => list.paint({ reset: true }));
    const values = new Set(reports.map(project => project[key] || ""));
    picker.setOptions([...values].sort((a, b) => a.localeCompare(b, "zh-CN", { numeric: true })));
    controls.append(picker.field);
  }
  return { ...list, controls };
}

/* ================= 工作台：待办与告警闭环 ================= */

const severityNames = { high: "高危", medium: "中危", low: "低危", info: "提示" };
const ruleNames = {
  "stream-broken": "上报断流", "no-heartbeat": "暂无心跳", "version-lag": "版本滞后",
  "send-failures": "上报失败", "cross-group": "跨组访问", "major-fix": "重大修复未送达",
  "hook-trust": "钩子待授权", "cold-modules": "冷门模块",
};
const failureCodeNames = {
  transport: "网络失败", "invalid-receipt": "回执无效", "offline-queue-full": "离线队列已满",
  "host-blocked": "主机被拦截", "server-upgrade-required": "需升级客户端",
  "service-unavailable": "服务不可用", unknown: "未知原因",
};

function heartbeatAgeText(age) {
  if (age === null || age === undefined) return "从未上报";
  if (age < 60) return "刚刚";
  if (age < 3600) return `${Math.floor(age / 60)} 分钟前`;
  if (age < 86400) return `${Math.floor(age / 3600)} 小时前`;
  return `${Math.floor(age / 86400)} 天前`;
}

function failureCodeName(code) {
  return failureCodeNames[code] || (code?.startsWith("http-") ? `服务端拒绝（${code.slice(5)}）` : code);
}

function monitorCard(label, value, sub, color, open) {
  const entry = button(null, open, "monitor-card");
  entry.style.setProperty("--card-color", color);
  entry.append(node("span", label), node("strong", value));
  if (sub) entry.append(node("small", sub));
  return entry;
}

function showAllProjects() {
  filters.projectActivity = "";
  resetUsageFilters(projectListFilters);
  unreadOnly.delete("projects");
  resetListPage("projects");
  openView("projects");
}

function showHighAlerts() {
  // 顶部数字按本轮命中计算，包含已处置仍命中的告警，排除仅存在于历史中的告警。
  Object.assign(highAlertFilters, alertDefaults, { severity: "high", current: "true" });
  resetListPage("high-alerts");
  openView("alerts", "high");
}

/** 只使用同轮巡检的项目明细。尚未巡检的项目没有心跳结论，仍需计入版本分布。 */
function workbenchCollection(result, section) {
  const { cards, generated_at: at } = result.overview;
  const projects = result.projects || [];
  const time = node("p", at ? "巡检时间 " + stamp(at) : "等待首次巡检", "muted");
  if (section === "stream") {
    const broken = projects.filter(p => p.heartbeat_at && p.heartbeat_stale);
    const missing = projects.filter(p => !p.heartbeat_at);
    return [
      panel(`上报断流 · ${broken.length} 个项目`, time,
        broken.length ? healthTable(broken) : node("p", "本轮没有上报断流的项目。", "empty")),
      panel(`从未收到心跳 · ${missing.length} 个项目`,
        node("p", "这些项目单独列出，不计入断流。请先核对编辑器版本和上报配置。", "muted"),
        missing.length ? healthTable(missing) : node("p", "本轮没有缺少心跳记录的项目。", "empty")),
    ];
  }
  if (section === "cross") {
    const cross = projects.filter(p => p.cross_group);
    return [panel(`近 30 天有跨组访问 · ${cross.length} 个项目`, time,
      cross.length ? healthTable(cross) : node("p", "本轮没有发现跨组访问。", "empty"))];
  }
  const groups = new Map();
  for (const card of cards) {
    const version = reportedVersion(card.framework, "版本待确认");
    if (!groups.has(version)) groups.set(version, []);
    groups.get(version).push(card);
  }
  const versions = [...groups].sort(([a], [b]) =>
    Number(a === "版本待确认") - Number(b === "版本待确认") || b.localeCompare(a, "zh-CN", { numeric: true }));
  const rows = versions.map(([version, items]) => {
    const links = node("div", null, "version-projects");
    for (const item of items) links.append(button(item.name, () => openProject(item.id), "link"));
    return [version, items.length, links];
  });
  return [panel(`框架版本分布 · ${cards.length} 个项目`, time,
    rows.length ? table(["框架版本", "项目数", "项目"], rows) : node("p", "暂无可见项目。", "empty"))];
}

/** 总览、项目卡和待办共用一次巡检结果，避免重复读取。 */
function overviewPanel(result, strip) {
  const { cards, summary: totals, generated_at: at } = result.overview;
  const summary = data => Object.entries(data).map(([key, n]) => `${reportedVersion(key)} × ${n}`).join(" · ");
  const failures = Object.entries(totals.failures).map(([key, n]) => `${failureCodeName(key)} × ${n}`).join(" · ");
  strip.replaceChildren(
    monitorCard("可见项目", totals.projects, `${totals.pending} 个待巡检`, "var(--accent)", showAllProjects),
    monitorCard("上报断流", totals.stream_broken, `另有 ${totals.no_heartbeat} 个无心跳`, "var(--danger)",
      () => openView("workbench", "stream")),
    monitorCard("高危告警", totals.high, "按本轮命中计数", "var(--danger)", showHighAlerts),
    monitorCard("框架版本", Object.keys(totals.versions).length, "含版本待确认项目", "var(--warn)",
      () => openView("workbench", "versions")));
  const header = node("div", null, "overview-heading");
  header.append(node("h2", "全局总览"),
    button(`跨组项目 · ${totals.cross_group}`, () => openView("workbench", "cross"), "link"));
  const grid = node("div", null, "project-cards");
  for (const card of cards) {
    const tile = button(null, () => openProject(card.id), "project-card severity-" + card.health);
    const top = node("span", null, "project-card-header");
    top.append(node("strong", card.name), node("span", card.conclusion, "card-conclusion"));
    const lag = card.release_count == null ? "版差待确认" : card.release_count ? `落后 ${card.release_count} 版` : "已是最新";
    const beat = card.health === "unknown" ? "待巡检" : card.heartbeat_at
      ? `${stamp(card.heartbeat_at)} · ${heartbeatAgeText(card.heartbeat_age)}` : "暂无心跳";
    const counts = node("span", null, "project-card-counts");
    for (const key of ["high", "medium", "low"]) {
      counts.append(node("span", `${severityNames[key]} ${card.alerts[key]}`, "severity-tag " + (card.alerts[key] ? key : "info")));
    }
    tile.append(top, node("span", `Framework ${reportedVersion(card.framework)} · ${lag}`),
      node("span", "心跳 " + beat, "muted"), counts);
    if (card.known_defect) tile.append(node("span", "版本可能影响心跳采集", "card-conclusion"));
    grid.append(tile);
  }
  if (!cards.length) grid.append(node("p", "暂无可见项目。", "empty"));
  return panel(null, header, node("p", `巡检时间 ${stamp(at)} · 告警数含已处置但本轮仍命中的条件`, "muted"),
    node("p", "版本分布  " + (summary(totals.versions) || "暂无"), "muted"),
    node("p", "心跳反馈的失败分布  " + (failures || "暂无记录"), "muted"), grid);
}

function workbenchPage() {
  paintLists = () => {};
  paintUnreadList = null;
  const strip = node("div", null, "monitor-strip");
  const box = node("div", null, "workbench-page");
  box.append(node("p", "正在读取项目巡检…", "empty"));
  void loadWorkbench(box, strip);
  return workbenchDetail ? [box] : [strip, box];
}

const alertGroups = { pending: "待处理", processing: "处理中", ignored: "已忽略", closed: "已闭环" };
const alertDefaults = { group: "", severity: "", project: "", current: "" };
const alertFilters = { ...alertDefaults };
const highAlertFilters = { ...alertDefaults };

function alertsPage() {
  paintLists = () => {};
  // 工作台的快捷筛选和分页只在这次查看期间生效，不覆盖侧栏「告警」中手动选择的条件。
  const fromCard = workbenchDetail === "high";
  const selection = fromCard ? highAlertFilters : alertFilters;
  const box = node("div", "正在读取告警…", "workbench-page");
  void request("/api/maintainer/alert-center").then(result => {
    if (!box.isConnected) return;
    const toolbar = node("div", null, "toolbar alert-toolbar");
    const list = paginatedList(fromCard ? "high-alerts" : "alert-center", titles.alerts, 10, (page, size) =>
      localListPage(result.alerts.filter(a => Object.entries(selection).every(([key, value]) =>
        !value || String(a[key]) === value)), page, size), rows => {
      const items = node("div", null, "alert-list");
      for (const row of rows) items.append(workbenchAlertItem(row));
      if (!rows.length) {
        const high = selection.current && selection.severity === "high" && !selection.project && !selection.group;
        items.append(node("p", high ? "本轮没有高危告警。" : "没有符合条件的告警。", "empty"));
      }
      return items;
    });
    const select = (field, label, options) => {
      if (!options.some(([key]) => selection[field] === key)) selection[field] = "";
      return control(label, selection[field], [["", "全部"], ...options], value => {
        selection[field] = value;
        list.paint({ reset: true });
      });
    };
    toolbar.append(select("group", "状态", Object.entries(alertGroups)), select("severity", "级别", Object.entries(severityNames)),
      select("project", "项目", data.projects.map(p => [p.id, p.name])),
      select("current", "巡检范围", [["true", "本轮命中"]]));
    box.replaceChildren(panel("告警列表", toolbar, node("p",
      "按项目和规则显示最新状态，历史轮次可查时间线。巡检时间 " + stamp(result.generated_at), "muted"), list.element));
    list.paint();
  }).catch(error => { box.textContent = error.message; });
  return box;
}

function alertStateTag(alert) {
  if (alert.state === "resolved") return node("span", "已闭环", "state-tag resolved");
  if (alert.state === "assigned") return node("span", `已指派 ${alert.assignee || ""}`.trim(), "state-tag assigned");
  if (alert.state === "notified") return node("span", "已通知，待验证", "state-tag notified");
  if (alert.state === "ignored") return node("span", `已忽略至 ${stamp(alert.until)}`, "state-tag ignored");
  return null;
}

async function alertAction(alert, action, extra = {}) {
  try {
    await request("/api/maintainer/alert-action", { id: alert.id, action, ...extra });
    await refresh(true);
  } catch (error) {
    showError(byId("page-error"), error.message || "操作失败，请重试。");
  }
}

async function openAlertTimeline(alert) {
  const title = "告警时间线 · " + alert.project_name;
  const loading = node("p", "正在读取处置记录…", "muted");
  openDialog(title, [loading]);
  try {
    const result = await request("/api/maintainer/alerts/" + encodeURIComponent(alert.id) + "/timeline");
    if (!loading.isConnected || !byId("details").open) return;
    const labels = { note: "备注", discovered: "发现", assign: "指派", notify: "已通知", ignore: "忽略",
      resolve: "人工核销", reopen: "恢复待办", rechecked: "复验未通过", verified: "复验通过", resolved: "自动核销" };
    const rows = result.events.map(e => [preciseStamp(e.created_at), labels[e.action] || e.action,
      e.actor === "system" ? "系统" : e.actor, e.detail || "—",
      e.elapsed_seconds == null ? "—" : e.elapsed_seconds + " 秒"]);
    openDialog(title, [node("p", result.title), table(["时间", "节点", "操作人", "说明", "距上一节点"], rows)]);
  } catch (error) {
    loading.textContent = error.message;
  }
}

function workbenchAlertItem(alert) {
  const item = node("article", null, `alert-item severity-${alert.severity}`);
  const head = node("div", null, "alert-item-head");
  head.append(node("span", severityNames[alert.severity], `severity-tag ${alert.severity}`),
    node("strong", alert.project_name + " · " + alert.title));
  const tag = alertStateTag(alert);
  if (tag) head.append(tag);
  const foot = node("div", null, "alert-item-foot");
  foot.append(node("span", alert.detail, "alert-detail"), node("span", stamp(alert.observed_at), "alert-time"));
  const actions = node("div", null, "todo-actions");
  const resolve = button("核销", () => {
    if (window.confirm("确认该告警已处理完成？条件消失时也会自动核销。")) void alertAction(alert, "resolve");
  }, "secondary");
  const copy = button("复制完整诊断", async () => {
    let text;
    try {
      const result = await fetch(diagnosisPath(alert.project) + ".md", { cache: "no-store" });
      if (!result.ok || !result.headers.get("Content-Type")?.startsWith("text/markdown")) throw new Error();
      text = await result.text();
    } catch {
      showError(byId("page-error"), "读取完整诊断失败，请刷新后重试。");
      return;
    }
    try {
      await navigator.clipboard.writeText(text);
      copy.textContent = "已复制";
      setTimeout(() => { copy.textContent = "复制完整诊断"; }, 1500);
    } catch {
      window.prompt("复制本项目的完整诊断，仅供维护使用", text);
    }
  }, "secondary");
  copy.title = "包含项目归属和排查证据，仅供维护使用";
  const open = button("项目详情", () => openProject(alert.project), "link");
  const active = alert.state !== "resolved" && alert.current !== false;
  if (active && alert.state === "ignored") {
    const reopen = button("恢复待办", () => void alertAction(alert, "reopen"), "secondary");
    actions.append(reopen, resolve);
  } else if (active) {
    const assign = button("指派", () => {
      const name = window.prompt("指派给（负责人姓名）：", alert.assignee || "");
      if (name === null || !name.trim()) return;
      void alertAction(alert, "assign", { assignee: name.trim() });
    }, "secondary");
    const notified = button("已通知", () => void alertAction(alert, "notify"), "secondary");
    const ignore = button("忽略 7 天", () => void alertAction(alert, "ignore", { days: 7 }), "secondary");
    actions.append(assign, notified, ignore, resolve, copy);
  }
  actions.append(button("备注", () => {
    const note = window.prompt("添加处理备注（最多 500 字）", "");
    if (note?.trim()) void alertAction(alert, "note", { note: note.trim() });
  }), open, button("时间线", () => openAlertTimeline(alert), "link"));
  item.append(head, foot);
  if (alert.note) item.append(node("p", "备注 · " + alert.note));
  item.append(actions);
  return item;
}

/** 侧栏按项目的最高风险分级，与待办告警条数和未读上报数分开。 */
function updatePatrolStatus({ cards, generated_at: at }) {
  const status = byId("sidebar-status");
  const level = ["high", "medium", "low"].find(key => cards.some(card => card.health === key));
  const pending = cards.filter(card => card.health === "unknown").length;
  let text;
  if (level) {
    const count = cards.filter(card => card.health === level).length;
    text = `${severityNames[level]} · ${count} 个项目`;
  } else if (!cards.length) text = "暂无可见项目";
  else if (!at || pending) text = `${pending} 个项目待巡检`;
  else text = "未发现异常";
  status.dataset.level = level || (pending || !cards.length ? "unknown" : "healthy");
  status.title = at ? `巡检时间 ${stamp(at)}。按本轮最高风险统计项目数，含已处置但仍命中的项目。` : "等待首次巡检";
  byId("sidebar-status-label").textContent = level ? "巡检最高风险" : "巡检状态";
  byId("sidebar-status-text").textContent = text;
  status.hidden = false;
}

async function loadWorkbench(box, strip) {
  try {
    const result = await request("/api/maintainer/workbench");
    if (view !== "workbench" || !box.isConnected) return;
    updatePatrolStatus(result.overview);
    const counts = result.summary || {};
    const badge = byId("nav-alert-count");
    if (badge) {
      badge.textContent = counts.active || "";
      badge.hidden = !counts.active;
      byId("nav-workbench").title = `待办告警 ${counts.active || 0} 条`;
    }
    if (workbenchDetail) {
      box.replaceChildren(...workbenchCollection(result, workbenchDetail));
      return;
    }
    const children = [overviewPanel(result, strip)];
    if (!(result.alerts || []).length && !(result.issues || []).length) {
      const hero = node("div", null, "wb-hero");
      hero.append(node("strong", "当前没有待办。"),
        node("p", counts.resolved_week
          ? `近 7 天已核销 ${counts.resolved_week} 条告警，处置闭环运转正常。`
          : "没有待处理告警，也没有待处理问题。"));
      children.push(hero);
    } else {
      const list = node("div", null, "alert-list");
      for (const alert of result.alerts || []) list.append(workbenchAlertItem(alert));
      if (!(result.alerts || []).length) list.append(node("p", "没有待处理告警。", "empty"));
      children.push(panel(`待办告警 · ${counts.active || 0}`, list));
    }
    if ((result.issues || []).length) {
      const rows = node("div", null, "wb-issue-list");
      for (const issue of result.issues.slice(0, 8)) {
        const row = node("div", null, "wb-issue-row");
        row.append(button(`#${issue.id} ${issue.title}`, () => openIssue(issue.id), "link wb-issue-title"),
          node("span", `${issue.occurrences ?? 0} 次 · ${issue.projects ?? 0} 项目`, "muted"),
          node("span", stamp(issue.last_seen), "muted"));
        rows.append(row);
      }
      const more = button(`去问题列表处理（共 ${counts.open_issues || 0} 条待处理）`, () => openView("issues"), "secondary");
      children.push(panel("待处理问题", rows, more));
    }
    if ((result.ignored || []).length) {
      const folded = node("details", null, "wb-fold");
      folded.append(node("summary", `已忽略，到期自动恢复（${result.ignored.length}）`));
      const list = node("div", null, "alert-list");
      for (const alert of result.ignored) list.append(workbenchAlertItem(alert));
      folded.append(list);
      children.push(folded);
    }
    if ((result.history || []).length) {
      const folded = node("details", null, "wb-fold");
      folded.append(node("summary", `近 7 天闭环记录（${result.history.length}）`));
      const list = node("div", null, "history-list");
      for (const entry of result.history) {
        const row = node("div", null, "history-row");
        row.append(node("span", entry.status === "resolved" ? "已核销" : "已忽略", `state-tag ${entry.status}`),
          button(`${entry.project_name || ""} · ${entry.title || entry.id}`, () => openAlertTimeline(entry), "link"),
          node("span", `${entry.updated_by || ""} · ${stamp(entry.updated_at)}`, "muted"));
        list.append(row);
      }
      folded.append(list);
      children.push(folded);
    }
    const health = node("details", null, "wb-fold wb-health");
    health.append(node("summary", "项目健康明细 · 巡检于 " + stamp(result.generated_at)), healthTable(result.projects || []));
    children.push(health);
    box.replaceChildren(...children);
  } catch (error) {
    if (box.isConnected) box.replaceChildren(node("p", error.message || "读取工作台失败，请刷新重试。", "error"));
  }
}

function healthTable(projects) {
  const rows = projects.map(project => {
    const name = button(project.name, () => openProject(project.id), "link");
    const team = project.team || "未分组";
    const age = project.heartbeat_age;
    const state = project.heartbeat_stale ? "bad" : project.heartbeat_warning ? "warn" : "ok";
    const beatWrap = node("span", heartbeatAgeText(age), "health-state");
    beatWrap.prepend(node("span", null, `status-dot ${state}`));
    const beat = node("div", null);
    beat.append(beatWrap);
    const quality = project.quality;
    if (quality) {
      const coverage = node("div", `覆盖 ${quality.received_slots}/${quality.expected_slots} 个时段`, "muted");
      coverage.title = `最近 ${quality.window_seconds} 秒，按项目统计有心跳的时段，编辑器关闭期间也计入分母。`;
      beat.append(coverage);
    }
    const version = node("div", project.framework || "—", "mono");
    if (project.known_defect) {
      const tag = node("span", project.known_defect.label, "pill warning");
      tag.title = `${project.known_defect.reason} 修复版本：${project.known_defect.fixedIn}`;
      version.append(" ", tag);
    }
    if (project.version_lag) {
      const lag = project.version_lag;
      const tag = node("span", `↗ ${lag.latest}`, "pill warning");
      tag.title = [lag.release_count == null ? "正式版差额待核实" : `落后 ${lag.release_count} 个正式版`,
        ...(lag.missed_fixes || [])].join("；");
      version.append(" ", tag);
    }
    const failures = node("div");
    if (project.failure_codes?.length) {
      const pills = node("div", null, "failure-pills");
      for (const code of project.failure_codes) pills.append(node("span", failureCodeName(code), "pill urgent"));
      failures.append(pills);
    } else {
      failures.append(node("span", "无", "muted"));
    }
    const cross = node("div");
    const ratio = project.cross_group_ratio;
    if (ratio) {
      cross.append(node("span", `${ratio.external}/${ratio.active}（${(ratio.ratio * 100).toFixed(1)}%）`,
        ratio.exceeded ? "cross-group-tag" : "muted"));
      cross.title = `近 ${ratio.window_days} 天活跃工作区，含待认领 ${ratio.unclaimed} 个`;
    } else cross.append(node("span", project.cross_group ? "存在" : "—", "muted"));
    return [name, team, beat, version, failures, cross];
  });
  if (!rows.length) return node("p", "还没有已登记的项目。", "empty");
  const wrapper = node("div", null, "health-table");
  wrapper.append(table(["项目", "团队", "最近心跳", "框架版本", "本地上报失败", "跨组访问"], rows));
  return wrapper;
}

async function renderTokens() {
  const placeholder = node("p", "正在读取…", "muted");
  const panelBox = panel("只读 API 凭据", placeholder);
  try {
    const { tokens } = await request("/api/maintainer/api-tokens");
    if (view !== "settings") return panelBox;
    placeholder.remove();
    const note = node("p", "供 AI 同事与自动化工具访问 /api/read/* 只读接口，凭据只在创建时显示一次。", "muted");
    const create = node("div", null, "token-create");
    const nameField = node("label", "凭据名称");
    const input = node("input");
    input.placeholder = "例如 ci-bot / 数据分析";
    input.maxLength = 60;
    nameField.append(input);
    const scope = control("读取范围", "", [["", "请选择范围"], ["*", "全局只读（内部）"],
      ...data.projects.map(p => [p.id, p.name + " · 仅本项目摘要"])]);
    const createButton = button("创建凭据", async () => {
      const name = input.value.trim();
      if (!name) return;
      createButton.disabled = true;
      try {
        const project_id = scope.querySelector("select").value;
        if (!project_id) {
          scope.querySelector("select").focus();
          return;
        }
        const result = await request("/api/maintainer/api-tokens", project_id === "*" ? { name } : { name, project_id });
        if (view !== "settings") return;
        const once = node("p", "凭据已生成，请立即保存（之后不再显示）：", "token-once");
        const field = node("input", null, "token");
        field.value = result.token;
        field.readOnly = true;
        field.addEventListener("focus", () => field.select());
        create.replaceWith(once, field);
      } catch (error) {
        create.append(node("p", error.message || "创建失败。", "error"));
      } finally {
        createButton.disabled = false;
      }
    }, "primary");
    create.append(nameField, scope, createButton);
    const list = node("div");
    for (const token of tokens) {
      const row = node("div", null, "token-row");
      const meta = node("div", null, "token-meta");
      meta.append(node("span", token.name + " · " + (token.project_id ? projectName(token.project_id) + " 项目摘要" : "全局只读")),
        node("small", `由 ${token.created_by} 创建 · ${stamp(token.created_at)} · 最近使用 ${stamp(token.last_used_at)}`));
      const revoke = button("吊销", async () => {
        if (!window.confirm(`确定吊销凭据「${token.name}」吗？使用该凭据的服务会立即失去访问。`)) return;
        revoke.disabled = true;
        try {
          await request(`/api/maintainer/api-tokens/${token.id}`, undefined, "DELETE");
          if (view === "settings") void refresh(true);
        } catch (error) {
          revoke.disabled = false;
          row.append(node("p", error.message || "吊销失败。", "error"));
        }
      }, "danger");
      row.append(meta, revoke);
      list.append(row);
    }
    if (!tokens.length) list.append(node("p", "还没有创建任何凭据。", "empty"));
    const body = node("div", null, "token-panel");
    body.append(note, create, list);
    panelBox.append(body);
  } catch (error) {
    placeholder.remove();
    panelBox.append(node("p", error.message || "读取凭据失败。", "error"));
  }
  return panelBox;
}

/* ================= 报告：周期性产物，可导出 ================= */

/** 维护台的预览、复制和两种下载使用同一个完整报告。项目只读接口仍由服务端限定范围。 */
function diagnosisPath(id) {
  return `/api/maintainer/projects/${encodeURIComponent(id)}/diagnosis/internal`;
}

function diagnosisSummary(report) {
  const heading = node("div", null, "diagnosis-summary");
  const tone = { high: "urgent", medium: "warning", low: "info", healthy: "success" };
  const when = report.generated_at ? "巡检于 " + stamp(report.generated_at) : "等待首次巡检";
  heading.append(pill(report.conclusion, tone[report.health] || "quiet"),
    node("span", `Framework ${reportedVersion(report.framework)}`, "mono"),
    node("span", when, "muted"));
  const rows = node("div", null, "diagnosis-checks");
  const labels = { risk: "需关注", clear: "未触发", unknown: "证据不足" };
  const balance = node("div", null, "check-balance");
  const marks = node("div", null, "check-marks");
  marks.setAttribute("aria-hidden", "true");
  for (const [key, label] of Object.entries(labels)) {
    const count = report.checks.filter(check => check.status === key).length;
    for (let i = 0; i < count; i++) marks.append(node("i", null, key));
    balance.append(node("span", label + " " + count, key));
  }
  balance.prepend(marks);
  const priority = report.checks.find(check => check.code === report.risks?.[0] && check.status === "risk");
  if (priority) balance.append(node("strong", "优先核对" + priority.title));
  for (const check of report.checks) {
    const row = node("article", null, "diagnosis-check");
    const status = check.status === "risk" ? tone[check.severity] || "warning"
      : check.status === "clear" ? "success" : "quiet";
    const badge = pill(labels[check.status], status);
    if (check.severity) badge.title = severityNames[check.severity];
    const description = node("div", null, "check-copy");
    description.append(node("p", check.summary));
    if (check.action) {
      const action = node("p", null, "check-advice");
      action.append(node("strong", "建议"), check.action);
      description.append(action);
    }
    row.append(node("h3", check.title), badge, description);
    rows.append(row);
  }
  const facts = node("details", null, "diagnosis-evidence");
  facts.append(node("summary", "查看巡检配置与原始证据"),
    node("pre", JSON.stringify({ settings: report.settings, checks: report.checks.map(
      ({ title, severity, evidence }) => ({ title, severity, evidence })) }, null, 2)));
  return [heading, balance, rows, facts];
}

function diagnosisPanel(projects, selected = "") {
  const header = node("div", null, "diagnosis-head");
  header.append(node("h2", "自动诊断报告"));
  const preview = node("div", null, "diagnosis-preview");
  preview.setAttribute("aria-live", "polite");
  const exports = node("div", null, "actions");
  if (!selected && projects.length) {
    header.append(control("项目", projects[0].id, projects.map(p => [p.id, p.name]), load));
  }
  header.append(exports);
  let run = 0;
  async function load(id) {
    const current = ++run;
    exports.replaceChildren();
    if (!id) {
      preview.replaceChildren(node("p", "暂无可见项目。", "empty"));
      return;
    }
    preview.replaceChildren(node("p", "正在读取本轮诊断…", "muted"));
    const path = diagnosisPath(id);
    try {
      const report = await request(path);
      if (current !== run || !preview.isConnected) return;
      preview.replaceChildren(...diagnosisSummary(report));
      for (const [extension, name] of [["md", "Markdown"], ["json", "JSON"]]) {
        const link = node("a", "下载 " + name, "diagnostic-download");
        link.href = path + "." + extension;
        link.title = "含项目归属和排查证据，仅供维护使用";
        exports.append(link);
      }
    } catch (error) {
      if (current === run) preview.replaceChildren(node("p", error.message, "error"));
    }
  }
  void load(selected || projects[0]?.id);
  const box = panel(null, header, preview);
  box.classList.add("diagnosis-panel");
  return box;
}

function projectUsageBoard(result) {
  const modules = result.project_module_evidence || [];
  const ranking = (key, label) => {
    const rows = modules.filter(row => row[key] > 0).sort((a, b) => b[key] - a[key] || b.last_use - a.last_use);
    return panel(label, table(["模块", "次数", "最近调用"], rows.map(m => [m.module, usageNumber.format(m[key]), tableTime(m.last_use)])));
  };
  const grid = node("div", null, "settings-grid project-rankings");
  grid.append(ranking("development_calls", "开发排行 · 近 30 天"), ranking("play_calls", "Play 排行 · 近 30 天"));
  return grid;
}

function projectActivityPanel(path) {
  const box = node("div", "正在读取工作区和告警…");
  const calls = value => Number.isFinite(value) ? usageNumber.format(value) : "—";
  const badges = { local: ["同组", "success"], unclaimed: ["待认领", "warning"], "cross-group": ["跨组", "info"] };
  const tableFor = rows => {
    const result = table(["成员", "工作区", "团队", "归属", "开发", "Play", "最近调用", "最近出现"], rows.map(w => {
      const ws = node("code", w.workspace.slice(0, 10));
      ws.title = w.workspace;
      return [w.reporter || node("span", "未识别", "muted"), ws, w.member_team || "—",
        pill(...(badges[w.classification] || ["未知", "quiet"])),
        calls(w.development_calls), calls(w.play_calls), tableTime(w.last_used), tableTime(w.last_seen)];
    }));
    if (rows.length) result.classList.add("workspace-table");
    return result;
  };
  void request(path + "/activity").then(({ workspaces, alerts }) => {
    if (!box.isConnected) return;
    box.replaceChildren(panel("成员与工作区 · 近 30 天",
      node("p", "按工作区当前归属汇总。待认领计入项目，跨组单列。无法逐次确认操作人。", "muted"),
      tableFor(workspaces.filter(w => w.classification !== "cross-group"))),
      panel("跨组访问 · 近 30 天", tableFor(workspaces.filter(w => w.classification === "cross-group"))),
      panel("告警记录", table(["规则", "级别", "状态", "最近变化", "记录"], alerts.map(a =>
        [a.title, severityNames[a.severity], alertGroups[a.group], stamp(a.updated_at),
          button("时间线", () => openAlertTimeline(a), "link")]))));
  }).catch(error => { box.textContent = error.message; });
  return box;
}

/** 将项目等级、当前待办和期间事件分开统计，预览和下载复用同一份结果。 */
function reportAnalysis(report) {
  const { overview: { cards }, alerts, daily } = report;
  const levels = { ...severityNames, healthy: "未发现异常", unknown: "待巡检" };
  const health = Object.entries(levels).map(([key, label]) => ({
    key, label, count: cards.filter(c => c.health === key).length,
  })).filter(item => item.count || ["high", "medium", "low"].includes(item.key));
  const groups = new Map();
  const byProject = new Map();
  for (const a of alerts) {
    const rule = ruleNames[a.rule] || a.title;
    groups.set(rule, (groups.get(rule) || 0) + 1);
    if (!byProject.has(a.project)) byProject.set(a.project, []);
    byProject.get(a.project).push(a);
  }
  const rules = [...groups].sort((a, b) => b[1] - a[1]);
  const affected = new Set(alerts.map(a => a.project)).size;
  const mainTypes = rules.filter(([, count]) => count === rules[0][1]).map(([label]) => label);
  const distribution = !rules.length ? "当前没有待办告警。" :
    `涉及 ${affected} 个项目，${mainTypes.slice(0, 2).join("、")}${mainTypes.length > 2 ? "等 " + mainTypes.length + " 类" : ""}` +
    (mainTypes.length === 1 ? "最多。" : "并列最多。");
  const priority = Object.keys(severityNames).find(key => alerts.some(a => a.severity === key));
  const ranked = [...byProject.values()].map(items => ({
    items, urgent: items.filter(a => a.severity === priority),
  })).sort((a, b) => b.urgent.length - a.urgent.length || b.items.length - a.items.length);
  const first = ranked[0];
  const focus = first?.urgent[0];
  let advice = "当前没有待办告警。";
  if (focus) {
    advice = `${focus.project_name} 有 ${first.items.length} 条待办，其中 ${first.urgent.length} 条为${severityNames[priority]}。优先核对「${focus.title}」。`;
  } else if (!cards.length) advice = "暂无可见项目。";
  else if (!report.overview.generated_at) advice = "等待首次巡检，暂时无法判断项目风险。";
  else if (cards.some(c => c.alerts.high || c.alerts.medium || c.alerts.low)) {
    advice += "本轮仍有项目命中风险，请复核已处置或已忽略的记录。";
  }
  const sum = key => daily.reduce((total, d) => total + d[key], 0);
  const found = sum("found"), resolved = sum("resolved"), ignored = sum("ignored");
  const peak = daily.reduce((best, d) => d.found > best.found ? d : best);
  const period = found ? `单日最多发现 ${peak.found} 次告警，出现在 ${peak.date.slice(5)}。` : "期间未记录到新发现的告警。";
  return { health, rules, focus, advice, distribution, found, resolved, ignored, peak, period };
}

function riskDistribution(health, total) {
  const box = node("div", null, "report-risk");
  box.append(node("h3", "项目风险分布"));
  const chart = node("div", null, "risk-distribution");
  const ring = node("div", null, "risk-ring");
  const center = node("div");
  center.append(node("strong", total), node("span", "可见项目"));
  ring.append(center);
  const legend = node("div", null, "risk-legend");
  const stops = [];
  let used = 0;
  for (const level of health) {
    const color = `var(--risk-${level.key})`;
    if (level.count) {
      const start = used / total * 100;
      used += level.count;
      stops.push(`${color} ${start}% ${used / total * 100}%`);
    }
    const row = node("div");
    row.style.setProperty("--series", color);
    row.append(node("span", level.label), node("strong", level.count + " 个"));
    legend.append(row);
  }
  if (stops.length) ring.style.setProperty("--ring", "conic-gradient(" + stops.join(",") + ")");
  chart.append(ring, legend);
  box.append(chart, node("p", "按本轮最高风险分级，每个项目只计一次。", "muted"));
  return box;
}

function pendingDistribution({ rules, distribution }, total) {
  const box = node("div", null, "report-pending");
  box.append(node("h3", `待办告警 · ${total} 条`));
  if (!total) {
    box.append(node("p", "当前没有待办告警。已核销和有效期内已忽略的记录不计入待办。", "muted"));
    return box;
  }
  for (const [label, count] of rules) {
    const row = node("div", null, "rule-bar");
    const track = node("div", null, "usage-chart-track");
    const bar = node("span");
    bar.style.setProperty("width", count / total * 100 + "%");
    track.append(bar);
    row.append(node("span", label), track, node("strong", count + " 条"),
      node("span", usagePercent.format(count / total), "muted"));
    box.append(row);
  }
  box.append(node("p", distribution, "muted"));
  return box;
}

/** 每天两根柱子共用同一刻度。文字读数支持鼠标、触屏和键盘。 */
function reportTrend(daily, analysis) {
  const box = node("div", null, "report-trend");
  const heading = node("div", null, "period-head");
  heading.append(node("h3", "告警变化"),
    node("span", `发现 ${analysis.found} 次`, "found"),
    node("span", `核销 ${analysis.resolved} 次`, "resolved"),
    node("span", `忽略 ${analysis.ignored} 次`, "muted"));
  const dates = `${daily[0].date} 至 ${daily.at(-1).date} · UTC`;
  box.append(heading, node("p", dates + "，今天统计到当前时间。", "muted"));
  const max = Math.max(...daily.map(d => Math.max(d.found, d.resolved)));
  if (!max) {
    box.append(node("p", analysis.ignored ? "期间只有忽略操作，没有发现或核销记录。" :
      "所选日期内没有发现、核销或忽略记录。", "empty"));
    return box;
  }
  const plot = node("div", null, "daily-plot");
  const ceiling = Math.ceil(max / 3) * 3;
  const ticks = node("div", null, "daily-scale");
  ticks.setAttribute("aria-hidden", "true");
  for (let n = 3; n >= 0; n--) ticks.append(node("span", n * ceiling / 3));
  plot.append(ticks);
  const caption = node("p", null, "daily-readout");
  let selected;
  const step = Math.ceil(daily.length / 7);
  for (const [index, d] of daily.entries()) {
    const label = `${d.date} · 发现 ${d.found} 次，核销 ${d.resolved} 次，忽略 ${d.ignored} 次`;
    const show = () => {
      selected?.removeAttribute("aria-pressed");
      selected = day;
      day.setAttribute("aria-pressed", "true");
      caption.textContent = label;
    };
    const day = button(null, show, "plot-day");
    day.setAttribute("aria-label", label);
    day.addEventListener("mouseenter", show);
    day.addEventListener("focus", show);
    for (const key of ["found", "resolved"]) {
      const bar = node("i", null, key);
      bar.style.setProperty("height", 100 * d[key] / ceiling + "%");
      day.append(bar);
    }
    const left = daily.length - 1 - index;
    if (!left || (index % step === 0 && left >= step * 0.75)) {
      const minor = left && (index / step % 2 || left < step * 1.5);
      day.append(node("span", d.date.slice(5).replace("-", "/"), minor ? "minor-tick" : ""));
    }
    plot.append(day);
    if (analysis.found ? d === analysis.peak : index === daily.length - 1) show();
  }
  box.append(plot, caption, node("p", analysis.period + " 发现和核销按发生次数统计，可能涉及不同批次的告警。", "muted"));
  return box;
}

function periodPreview(report, analysis) {
  const current = node("div", null, "report-current");
  current.append(riskDistribution(analysis.health, report.overview.cards.length),
    pendingDistribution(analysis, report.alerts.length));
  const note = node("div", null, "report-advice");
  note.append(node("strong", analysis.focus ? "建议先看" : "巡检提示"), node("span", analysis.advice));
  if (analysis.focus) note.append(button("查看项目", () => openProject(analysis.focus.project), "link"));
  return [current, note, reportTrend(report.daily, analysis)];
}

/** 使用可离线阅读的字符图，保留准确数字。 */
function periodMarkdown(report, analysis) {
  const { daily, overview, alerts, issue_counts: counts } = report;
  const safe = value => String(value).replace(/[\r\n]+/g, " ").replace(/[\\`*_[\]<>|]/g, "\\$&");
  const bar = (n, total) => n ? "█".repeat(Math.max(1, Math.round(12 * n / total))) : "—";
  const lines = [`# Nova 采集与协作周报（最近 ${daily.length} 天）`, "",
    `统计日期 ${daily[0].date} 至 ${daily.at(-1).date}（UTC）`,
    `数据截至 ${stamp(report.through)} · 最近巡检 ${stamp(overview.generated_at)}`, "",
    "## 一、上报概览", "",
    `当前可见项目 ${overview.cards.length} 个，待处理问题 ${counts.active} 条，已处理 ${counts.handled} 条。`, "",
    safe(analysis.advice), "",
    "### 本轮项目风险", "", "每个项目按最高风险计一次，含已处置但仍命中的告警。", "",
    "| 等级 | 项目数 | 占比 | 分布 |", "| --- | ---: | ---: | --- |"];
  const share = (label, count, total) =>
    `| ${safe(label)} | ${count} | ${total ? usagePercent.format(count / total) : "—"} | ${bar(count, total)} |`;
  for (const item of analysis.health) lines.push(share(item.label, item.count, overview.cards.length));
  lines.push("", `### 待办告警分布 · ${alerts.length} 条`, "");
  if (alerts.length) {
    lines.push(safe(analysis.distribution), "", Object.entries(severityNames).map(([key, label]) =>
      `${label} ${alerts.filter(a => a.severity === key).length} 条`).join(" · "), "");
    lines.push("| 类型 | 条数 | 占比 | 分布 |", "| --- | ---: | ---: | --- |");
    for (const [label, count] of analysis.rules) lines.push(share(label, count, alerts.length));
  } else lines.push("暂无待办告警。");
  lines.push("", "### 期间告警变化", "",
    `发现 ${analysis.found} 次，核销 ${analysis.resolved} 次，忽略 ${analysis.ignored} 次。${analysis.period}`, "",
    "按实际事件统计，发现和核销可能涉及不同批次。两列图示使用相同刻度。", "",
    "| 日期（UTC） | 发现 | 核销 | 忽略 |", "| --- | --- | --- | ---: |");
  const max = Math.max(...daily.map(d => Math.max(d.found, d.resolved)));
  for (const d of daily) lines.push(
    `| ${d.date} | ${d.found} ${bar(d.found, max)} | ${d.resolved} ${bar(d.resolved, max)} | ${d.ignored} |`);
  lines.push("", "## 二、项目健康", "");
  for (const p of report.projects) {
    const flags = [];
    if (p.heartbeat_stale) flags.push(p.heartbeat_at == null ? "暂无心跳" : "心跳超时");
    if (p.known_defect) flags.push(p.known_defect.label + "，" + p.known_defect.reason);
    if (p.version_lag) flags.push(`版本滞后 → 建议 ${p.version_lag.latest}`);
    if (p.failure_codes?.length) flags.push("本地上报失败 " + p.failure_codes.map(failureCodeName).join("、"));
    if (p.cross_group) flags.push("存在跨组访问");
    lines.push("- " + safe(`${p.name}（${p.team || "未分组"}） Framework ${p.framework || "待上报"}，心跳 ${heartbeatAgeText(p.heartbeat_age)}，${flags.join("、") || "未发现链路异常"}`));
  }
  for (const card of overview.cards) if (card.health === "unknown") lines.push("- " + safe(card.name) + " 待巡检");
  if (!overview.cards.length) lines.push("- 暂无可见项目");
  lines.push("", "## 三、待办告警", "");
  for (const a of alerts) {
    const state = { open: "未处置", assigned: "已指派 " + (a.assignee || ""), notified: "已通知", ignored: "忽略到期" };
    lines.push("- " + safe(`【${severityNames[a.severity]}】${a.project_name} · ${a.title} ${a.detail}（${state[a.state] || a.state}）`));
  }
  if (!alerts.length) lines.push("- 当前没有待办告警");
  lines.push("", `## 四、近 ${daily.length} 天处置记录`, "");
  if (analysis.resolved + analysis.ignored > report.history.length) lines.push("以下列出最近 50 条，趋势图包含该周期全部记录。", "");
  for (const h of report.history) {
    const action = { resolve: "手动核销", resolved: "自动核销", ignore: "忽略" }[h.action];
    lines.push("- " + safe(`${action} · ${h.project_name} ${h.title || h.id}（${h.actor}，${stamp(h.created_at)}）`));
  }
  if (!report.history.length) lines.push("- 暂无处置记录");
  return lines.join("\n") + "\n";
}

function periodPanel() {
  const preview = node("div");
  const status = node("p", null, "muted");
  status.setAttribute("role", "status");
  let run = 0;
  let markdown;
  const download = button("下载周报", () => {
    const link = node("a");
    link.href = URL.createObjectURL(new Blob([markdown], { type: "text/markdown;charset=utf-8" }));
    link.download = `Nova-周报-${reportDays}天-${new Date().toISOString().slice(0, 10)}.md`;
    link.click();
    URL.revokeObjectURL(link.href);
  }, "primary");
  download.title = "下载当前图文分析和项目明细（Markdown），仅供内部复盘";
  const range = control("统计周期", reportDays, [7, 14, 30].map(d => [String(d), `最近 ${d} 天`]), load);
  const heading = node("div", null, "period-head");
  heading.append(node("h2", "周期报告"), range, download);
  const box = panel(null, heading, status, preview);
  box.classList.add("period-panel");
  async function load(value) {
    const current = ++run;
    reportDays = Number(value);
    download.disabled = true;
    status.className = "muted";
    status.textContent = "正在汇总巡检和告警记录…";
    preview.replaceChildren();
    try {
      const report = await request("/api/maintainer/period-report?days=" + reportDays);
      if (current !== run || !box.isConnected) return;
      const analysis = reportAnalysis(report);
      markdown = periodMarkdown(report, analysis);
      preview.replaceChildren(...periodPreview(report, analysis));
      status.textContent = `最近巡检 ${stamp(report.overview.generated_at)} · 风险和待办为当前情况，所选周期用于告警变化及处置记录。`;
      download.disabled = false;
    } catch (error) {
      if (current !== run || !box.isConnected) return;
      status.className = "error";
      status.textContent = error.message || "读取报告失败";
      preview.replaceChildren(button("重新读取", () => load(reportDays)));
    }
  }
  void load(reportDays);
  return box;
}

/** 报告页集中提供巡检分析、单项目诊断和内部统计入口。 */
function reportsPage() {
  paintLists = () => {};
  paintUnreadList = null;
  const reportPanel = periodPanel();
  const entries = node("div", null, "settings-grid");
  entries.append(
    panel("制作体系", node("p", "查看各项目可用的能力、实际查阅的入口和有执行或交付证据的采用情况。", "muted"),
      button("打开制作体系", () => openView("studio"), "secondary")),
    panel("跨组访问", node("p", "查看已从项目统计排除的外组访问，以及对应开发和 Play 调用。", "muted"),
      button("查看跨组访问", () => openIdentity("cross"), "secondary")),
    panel("使用分析", node("p", "模块与操作的周期性使用统计，用于版本复盘，不占日常待办。", "muted"),
      button("打开使用分析", () => openView("analysis"), "secondary")),
    panel("使用记录", node("p", "逐条上报记录检索，用于追溯具体项目的上报行为。", "muted"),
      button("打开使用记录", () => openView("usage"), "secondary")),
  );
  return [reportPanel, diagnosisPanel(data.projects), entries];
}

/* ================= 报告 · 制作体系能力使用观测 ================= */

const studioCategories = {
  skill: "项目技能", workflow: "制作工作流", genre: "玩法品类卡",
  role: "角色分工", template: "制作模板", review: "专业评审",
};
const studioNoRate = "暂无可比数据";

/** 仅展示有分母的比例，保留原始分子、分母，避免舍入成虚假的零或全通过。 */
function studioRate(value, count, total) {
  if (!Number.isFinite(value) || !total) return studioNoRate;
  const rate = value > 0 && value < .001 ? "<0.1%" : value < 1 && value > .999 ? ">99.9%" : usagePercent.format(value);
  return `${rate} · ${count}/${total}`;
}

/** 条目与类别均使用后端去重后的项目数，跨类别不能相加。 */
function studioPenetration(row) {
  const label = node("span", studioRate(row.penetration, row.adopted, row.observable), "studio-rate");
  if (Number.isFinite(row.penetration) && row.observable) {
    const bar = node("progress");
    bar.value = row.penetration;
    bar.setAttribute("aria-hidden", "true");
    label.append(bar);
  }
  return label;
}

/** 复用维护台分页，按需生成当前页，避免一次性展开整个目录或全部趋势。 */
function studioList(id, title, headers, rows, format) {
  const list = paginatedList(`studio-${id}`, title, 10, (page, size) => localListPage(rows, page, size),
    items => table(headers, items.map(format)));
  list.paint({ reset: true });
  return panel(title, list.element);
}

/** 仅按当前类别和编号取趋势，相同短名在不同手册中分别展示。 */
function studioTrend(result, item) {
  const matches = row => row.category === item.category && row.asset_id === item.asset_id;
  const rows = (source, key) => source.filter(matches).sort((a, b) => b[key].localeCompare(a[key]));
  const parts = [
    node("p", item.observable
      ? `本期可观测 ${item.observable} 个项目，采用渗透率为 ${studioRate(item.penetration, item.adopted, item.observable)}。`
      : "本期缺少可观测项目，无法计算采用渗透率。"),
    node("p", "按 UTC 日期分项目列出有回执的时段。技能入口读取和工作流入口事件分别统计，缺少回执的时段不补零。", "muted"),
    studioList("daily", "每日查阅", ["日期", "项目", "查阅次数"], rows(result.daily, "day"),
      row => [row.day, projectName(row.project_id), row.reads]),
  ];
  if (["skill", "workflow"].includes(item.category)) {
    parts.push(node("p", `本期共启动 ${item.started} 次，执行 ${item.executed} 次，成功 ${item.success} 次，复验 ${item.verified} 次。`),
      studioList("weekly", "每周执行", ["周一", "项目", "启动", "执行", "成功", "复验"], rows(result.weekly, "week"),
        row => [row.week, projectName(row.project_id), row.started, row.executed, row.success, row.verified]));
  }
  openDialog(`${studioCategories[item.category]} · ${item.asset_id}`, parts, { closeOnBackdrop: true });
}

/** 展示可用、查阅、选用、执行及交付五种证据。查阅次数不会替代采用项目数。 */
function studioAssets(result) {
  const toolbar = node("div", null, "toolbar");
  const search = node("input");
  search.type = "search";
  search.placeholder = "搜索编号或类别";
  search.value = studioFilters.search;
  const searchBox = node("label", "能力条目", "search");
  searchBox.append(search);
  const headers = ["可用 / 活跃", "部分覆盖", "不支持", "待核实", "查阅", "选用", "执行", "交付", "渗透率 · 采用 / 可观测"];
  const measures = row => [
    result.active ? `${row.available}/${result.active}` : "—", row.partial, row.unsupported, row.unknown,
    row.reads, row.selected, row.executed, row.delivered, studioPenetration(row),
  ];
  const category = control("类别", studioFilters.category, [["", "全部类别"], ...Object.entries(studioCategories)], value => {
    studioFilters.category = value;
    list.paint({ reset: true });
  });
  const rows = [...result.items].sort((a, b) => b.adopted - a.adopted || b.executed - a.executed ||
    b.reads - a.reads || b.selected - a.selected || a.asset_id.localeCompare(b.asset_id));
  const list = paginatedList("studio-items", "能力条目", 10, (page, size) => {
    const query = studioFilters.search.trim().toLowerCase();
    return localListPage(rows.filter(item => (!studioFilters.category || studioFilters.category === item.category) &&
      `${item.asset_id} ${studioCategories[item.category]}`.toLowerCase().includes(query)), page, size);
  }, items => table(["编号与趋势", ...headers], items.map(item => {
    const title = node("div", null, "studio-asset");
    title.append(button(item.asset_id, () => studioTrend(result, item), "link"), node("small", studioCategories[item.category], "muted"));
    return [title, ...measures(item)];
  })));
  search.addEventListener("input", () => {
    studioFilters.search = search.value;
    list.paint({ reset: true });
  });
  toolbar.append(category, searchBox);
  list.paint();
  const funnel = node("details");
  funnel.append(node("summary", "项目技能与制作工作流的执行情况"),
    table(["类别", "启动", "执行", "成功", "复验"], result.categories.filter(row => ["skill", "workflow"].includes(row.category))
      .map(row => [studioCategories[row.category], row.started, row.executed, row.success, row.verified])),
    node("p", "技能执行需同轮确定目标和有效动作回执，无法归因到唯一目标的动作另列在观测缺口。", "muted"));
  return [
    panel("六类能力", node("p", "版本覆盖按项目数统计，查阅、选用、执行和交付按次数统计。渗透率的分母是具备该能力且可观测的活跃项目数。同一项目可使用多类能力，各类项目数不可相加。", "muted"),
      table(["类别", "条目", ...headers], result.categories.map(row => [studioCategories[row.category], row.total, ...measures(row)])), funnel),
    panel("能力条目", toolbar, node("p", "点击编号查看分项目的每日查阅和技能、工作流的每周执行趋势。", "muted"), list.element),
  ];
}

/** 项目按目标团队汇总，证据不足与确认采用分开标注。 */
function studioProjects(result) {
  const coverage = { full: "完整覆盖", partial: "部分覆盖", unsupported: "仅旧版技能", unknown: "待核实" };
  return [
    node("p", "按项目当前所属团队统计。待认领的工作区保留标记，跨组访问仅在观测缺口中列示。", "muted"),
    studioList("teams", "团队", ["团队", "活跃项目", "可观测项目", "查阅次数", "渗透率 · 采用 / 可观测"], result.teams,
      team => [team.team || "未设置团队", team.active, team.observable, team.reads, studioPenetration(team)]),
    studioList("projects", "活跃项目", ["项目", "团队", "Framework", "版本覆盖", "可用 / 部分 / 待核实", "查阅", "选用", "执行", "交付", "采用证据"],
      result.projects, project => {
        const name = node("div", project.name);
        if (project.unclaimed) name.append(" ", pill("有待认领", "warning"));
        return [name, project.team || "未设置团队", project.versions.join("、") || "待核实", coverage[project.coverage],
          `${project.available} / ${project.partial} / ${project.unknown}`, project.reads, project.selected, project.executed,
          project.delivered, project.adopted ? pill("已观察采用", "success") : project.observable ? "暂无采用证据" : "缺观测回执"];
      }),
  ];
}

/** 核对脚本只产生系统检查结果，专业评审以应评清单和结论为准。 */
function studioDelivery(result) {
  const names = { qa: "QA 核对", playtest: "试玩核对", "delivery-stop": "交付检查" };
  const outcomes = {
    ready: "就绪", not_assessed: "待补充", pending: "待验", failed: "未通过", invalid: "输入无效",
    wrong_build: "构建不一致", deliverables: "交付材料缺失", hash_mismatch: "交付材料不匹配",
    updated: "脚本有更新", unavailable: "未能核对", timeout: "超时", config_error: "配置错误",
  };
  const { reviews, roles, genres } = result;
  const checks = result.checks.map(check => {
    const states = node("div", null, "studio-states");
    for (const [outcome, count] of Object.entries(check.outcomes)) {
      if (count) states.append(pill(`${outcomes[outcome]} ${count}`, outcome === "ready" ? "success" : "warning"));
    }
    return [names[check.asset_id], check.total, states.childElementCount ? states : "暂无记录",
      check.asset_id === "delivery-stop" ? studioRate(check.block_rate, check.blocked, check.first) : "不适用"];
  });
  const cards = node("div", null, "studio-breakdown");
  cards.append(
    panel("专业评审", fields([
      ["有效执行", `${reviews.executed} 项`],
      ["应评且适用", reviews.required ? `${reviews.required} 项` : "暂无适用项"],
      ["执行率", studioRate(reviews.execution_rate, reviews.completed, reviews.required)],
      ["首次退回率", studioRate(reviews.return_rate, reviews.first_returned, reviews.completed)],
      ["复验通过率", studioRate(reviews.recheck_rate, reviews.passed, reviews.rechecked)],
    ]), node("p", "每个任务的同一评审项只计一次。通过、退回、有据存疑均为有效结论。", "muted")),
    panel("角色分工", fields([
      ["已接收职责", `${roles.distinct} 种`],
      ["必需职责覆盖率", studioRate(roles.coverage, roles.fulfilled, roles.required)],
      ["单人多视角", roles.single ?? "缺少证据"],
      ["独立复核", roles.independent ?? "缺少证据"],
    ]), node("p", "仅统计有接收回执的职责交付。分工描述和岗位不能证明独立复核。", "muted")),
    panel("品类卡验证", fields([
      ["选卡项目", `${genres.selected} 个`],
      ["实验或试玩", `${genres.validated} 个`],
      ["有判断", `${genres.judged} 个`],
      ["确认正式发布", genres.released ?? "缺渠道回执"],
      ["上线转化率", Number.isFinite(genres.conversion_rate) ? usagePercent.format(genres.conversion_rate) : studioNoRate],
    ]), node("p", "跟踪选卡后同项目、同卡的验证。上线还需同一玩法任务与渠道正式发布回执。", "muted")),
  );
  return [
    panel("系统检查", table(["检查项", "核对次数", "结果分布", "首次阻断请求率"], checks),
      node("p", "只计有效首次核对中发出的阻断请求，同一交付的后续提醒不重复计入。实际拦停需宿主确认。系统检查不计入能力目录或专业评审。", "muted")),
    cards,
  ];
}

/** 展示版本及观测盲区，跨组和待认领保留工作区编号以便核对归属。 */
function studioGaps(result) {
  const { gaps } = result;
  const earliest = gaps.first_read_at
    ? `最早可核对的查阅日期为 ${new Date(gaps.first_read_at * 1000).toISOString().slice(0, 10)}（UTC）。`
    : "本期暂无可核对的查阅记录。";
  const workspaces = (key, title) => studioList(key, title, ["目标项目", "所属团队", "工作区", "事件数", "查阅次数"],
    result[key], row => [row.name, row.team || "未设置团队", node("code", row.workspace), row.events, row.reads]);
  const actions = node("div", null, "actions");
  actions.append(button("核对待认领工作区", () => openIdentity("unclaimed")), button("核对跨组访问", () => openIdentity("cross")));
  return [
    panel("观测缺口", table(["统计范围", "数量", "如何理解"], [
      ["版本待核实", gaps.unknown_version, "缺少可匹配的发布版本。"],
      ["包来源待核实", gaps.unverified, "同版本号的本地包或来源未确认，不能直接套用发布目录。"],
      ["部分覆盖", gaps.partial, "同一项目使用的版本所含能力不一致。"],
      ["仅支持技能", gaps.unsupported, "旧版本尚未包含其他五类制作资料。"],
      ["反馈入口未授权或停用", gaps.unapproved, "仅反映已明确的反馈钩子状态。"],
      ["缺制作体系观测回执", gaps.unobserved, "可能缺授权、版本支持或有效证据，无法据此判断是否采用。"],
      ["未归因动作", gaps.unmatched_actions, "按动作计数，缺少同轮唯一目标时不分摊给技能。"],
    ]), node("p", `项目可能同时存在多种缺口。${earliest}没有原始证据的历史时段无法补算。`, "muted"), actions),
    workspaces("unclaimed", "待认领 · 计入目标项目，按当前归属重算"),
    workspaces("cross_group", "跨组访问 · 不计入目标项目"),
  ];
}

/** 切换报告内容时复用同一份项目统计，只有时间、团队或项目变化才重新读取。 */
function studioSummary(result) {
  const totals = node("div", null, "usage-analysis-totals");
  for (const [title, value] of [
    ["活跃项目", result.active], ["观测覆盖 · 可观测 / 活跃", studioRate(result.observable / result.active, result.observable, result.active)],
    ["已观察采用项目", result.observable ? result.adopted : studioNoRate],
    ["渗透率 · 采用 / 可观测", studioRate(result.penetration, result.adopted, result.observable)],
  ]) {
    const tile = node("div", null, "usage-analysis-metric");
    tile.append(node("span", title), node("strong", value));
    totals.append(tile);
  }
  const tabs = node("div", null, "usage-analysis-dimensions");
  tabs.setAttribute("role", "group");
  tabs.setAttribute("aria-label", "制作体系统计内容");
  const body = node("div");
  const sections = [
    ["assets", "能力清单", studioAssets], ["projects", "项目与团队", studioProjects],
    ["delivery", "交付与评审", studioDelivery], ["gaps", "观测缺口", studioGaps],
  ];
  const controls = sections.map(([key, title]) => button(title, () => {
    studioFilters.section = key;
    show();
  }));
  /** 同步当前分区和按钮选中状态。 */
  function show() {
    const index = sections.findIndex(([key]) => key === studioFilters.section);
    controls.forEach((item, i) => item.setAttribute("aria-pressed", String(i === index)));
    body.replaceChildren(...sections[index][2](result));
  }
  tabs.append(...controls);
  show();
  return [totals, node("p", result.active
    ? "活跃项目有心跳、快照或有效使用记录。查阅和选用不计采用，采用需有效执行或交付证据。入口查阅及角色使用不得用于个人绩效。"
    : "所选范围内暂无活跃项目。只有登记或配置的项目不计入统计，仍可查阅能力清单。", "muted"), tabs, body];
}

/** 团队筛选联动项目范围。请求序号和页面挂载状态共同阻止较晚返回的旧结果覆盖最新选择。 */
function studioPage() {
  const box = node("div", null, "studio-page");
  const toolbar = node("div", null, "toolbar");
  const result = node("div");
  const teamKey = project => project.team || "__unclaimed__";
  const teams = [...new Set(data.projects.map(teamKey))].sort();
  if (!teams.includes(studioFilters.team)) studioFilters.team = "";
  const period = control("时间", studioFilters.days, usagePeriods.map(value => [value, `近 ${value} 天`]), value => {
    studioFilters.days = Number(value);
    paintLists();
  });
  const team = control("团队", studioFilters.team, [["", "全部团队"], ...teams.map(key => [key, key === "__unclaimed__" ? "未设置团队" : key])], value => {
    studioFilters.team = value;
    studioFilters.project = "";
    syncProjects();
    paintLists();
  });
  /** 屏蔽、归属更正或筛选变动后清除失效的项目选项。 */
  function syncProjects() {
    const projects = data.projects.filter(p => !studioFilters.team || studioFilters.team === teamKey(p));
    if (!projects.some(p => p.id === studioFilters.project)) studioFilters.project = "";
    const project = control("项目", studioFilters.project, [["", "全部项目"], ...projects.map(p => [p.id, p.name])], value => {
      studioFilters.project = value;
      paintLists();
    });
    toolbar.replaceChildren(period, team, project);
  }
  syncProjects();
  box.append(toolbar, result);
  let revision = 0;
  paintLists = async () => {
    const run = ++revision;
    const query = new URLSearchParams({ days: studioFilters.days });
    if (studioFilters.team) query.set("team", studioFilters.team);
    if (studioFilters.project) query.set("project", studioFilters.project);
    result.replaceChildren(node("p", "正在汇总制作体系使用情况…", "empty"));
    try {
      const response = await request(`/api/maintainer/studio?${query}`);
      if (run === revision && box.isConnected) result.replaceChildren(...studioSummary(response));
    } catch (error) {
      if (run === revision && box.isConnected) result.replaceChildren(node("p", error.message, "error"), button("重试", () => paintLists()));
    }
  };
  return box;
}

/* ================= 设置：凭据、磁盘与项目维护 ================= */

/** 名册和历史归类均按需读取，轮询工作台时不扫描使用明细。 */
async function openIdentity(section = "unclaimed") {
  const loading = node("p", "正在读取归属…", "muted");
  openDialog("团队与成员", [loading]);
  try {
    const info = await request("/api/maintainer/identity");
    if (!loading.isConnected || !byId("details").open) return;
    const pending = info.unclaimed;
    const actions = node("div", null, "toolbar");
    for (const [key, title] of [
      ["unclaimed", `待认领 · ${pending.workspaces.length} 个工作区`],
      ["teams", "团队与项目"], ["members", "成员"], ["workspaces", "工作区"], ["cross", "跨组访问"],
    ]) actions.append(button(title, () => show(key), key === section ? "primary" : "secondary"));

    function memberTable(rows) {
      return table(["上报人", "团队", "角色", "归属依据", "最近出现", "维护"], rows.map(m => {
        const project = info.projects.find(p => p.id === m.basis_project);
        const source = m.source === "manual" ? `人工 · ${m.updated_by}`
          : project ? `推导 · ${project.name} 占 ${Math.round(m.confidence * 100)}%` : "待确认";
        return [m.reporter, m.team || "未分组", m.role, source, stamp(m.last_seen),
          button("分配", () => editIdentity(info, m, null, section), "link")];
      }));
    }

    function workspaceTable(rows) {
      return table(["目标项目", "工作区", "上报人", "依据", "上报条数", "最近出现", "维护"], rows.map(w => {
        const id = node("span", w.workspace.slice(0, 10), "mono");
        id.title = [w.workspace, w.os, ...w.evidence.map(e => `${e.reporter} · ${e.source} × ${e.samples}`)].filter(Boolean).join(" / ");
        const reason = w.reasons.join("、") || (w.classification === "local" ? "同组" : "跨组");
        return [w.project, id, w.reporter, (w.manual_reporter ? "人工 · " : "") + reason, w.events,
          stamp(w.last_seen), button("绑定", () => editIdentity(info, null, w, section), "link")];
      }));
    }

    function show(key) {
      section = key;
      [...actions.children].forEach((btn, i) => {
        btn.className = ["unclaimed", "teams", "members", "workspaces", "cross"][i] === key ? "primary" : "secondary";
      });
      const content = [actions, node("p", "按目标项目和工作区归类。团队不同的使用记录从项目统计排除，归属不明的暂时保留。保存后历史与后续统计一起更新。", "muted")];
      if (key === "teams") {
        content.push(table(["团队", "项目", "成员"], info.teams.map(t => [t.name,
          info.projects.filter(p => p.team_id === t.id).map(p => p.name).join("、") || "—",
          info.members.filter(m => m.team_id === t.id).map(m => m.reporter).join("、") || "—"])));
      }
      if (key === "unclaimed" || key === "teams") {
        const projects = key === "teams" ? info.projects : pending.projects;
        content.push(node("h3", "项目归属"), table(["项目", "团队"], projects.map(p => [p.name, teamControl(p, () => openIdentity(section))])));
      }
      if (key === "unclaimed" || key === "members") {
        content.push(node("h3", "成员归属"), memberTable(key === "members" ? info.members : pending.members));
      }
      if (key === "unclaimed" || key === "workspaces") {
        content.push(node("h3", "工作区归属"), workspaceTable(key === "workspaces" ? info.workspaces : pending.workspaces));
      }
      if (key === "cross") {
        content.push(node("p", "全历史可归属记录。使用条数已合并同一次 Action，开发和 Play 按实际调用分别统计。仅收到心跳时使用条数为零。", "muted"),
          table(["上报人", "成员团队", "目标项目", "项目团队", "使用条数", "开发", "Play", "最近使用", "最近出现"],
            info.cross_group.map(row => [row.reporter, row.member_team, row.project, row.project_team, row.count,
              row.development_calls, row.play_calls, stamp(row.last_used), stamp(row.last_seen)])));
      }
      openDialog("团队与成员", content);
    }
    show(section);
  } catch (failure) {
    loading.textContent = failure.message;
  }
}

/** 维护成员或工作区，提交时带上编辑前的值，避免覆盖其他维护者的修改。 */
function editIdentity(info, member, workspace, section) {
  const form = node("form", null, "form-grid");
  const error = node("p", "", "error");
  const save = node("button", "保存并重新归类", "primary");
  const back = () => openIdentity(section);
  let payload;
  if (member) {
    const [box, team] = textField("团队名称，留空保持待认领", "team", member.team);
    const choices = node("datalist");
    choices.id = "known-teams";
    for (const t of info.teams) choices.append(new Option(t.name, t.name));
    team.setAttribute("list", choices.id);
    const role = control("角色", member.role || "", [["", "未指定"], ...["程序", "策划", "美术"].map(name => [name, name])]);
    form.append(box, choices, role, node("p", "保存后以人工归属为准，自动推导不会再覆盖该团队。", "muted"));
    payload = () => ({ id: member.id, team: team.value, role: role.querySelector("select").value,
      previous_team: member.team, previous_role: member.role || "" });
  } else {
    const [binding, reporter] = textField("绑定上报人，留空恢复自动判断", "reporter", workspace.manual_reporter || "", 262);
    const members = node("datalist");
    members.id = "known-members";
    for (const m of info.members) members.append(new Option(m.team || "未分组", m.reporter));
    reporter.setAttribute("list", members.id);
    form.append(node("p", workspace.workspace, "mono"), binding, members,
      node("p", "绑定会影响该工作区全部历史。多人共用且无法确认时请保持自动判断。", "muted"));
    payload = () => ({ project_id: workspace.project_id, workspace: workspace.workspace,
      reporter: reporter.value, previous_reporter: workspace.manual_reporter || "" });
  }
  form.append(error, save, button("返回", back));
  form.addEventListener("submit", async event => {
    event.preventDefault();
    save.disabled = true;
    try {
      await request("/api/maintainer/identity/" + (member ? "member" : "workspace"), payload());
      if (form.isConnected && byId("details").open) void back();
      void refresh(true);
    } catch (failure) {
      showError(error, failure.message);
      save.disabled = false;
    }
  });
  openDialog(member ? `成员 · ${member.reporter}` : `工作区 · ${workspace.project}`, [form]);
}

function settingsPage() {
  paintLists = () => {};
  paintUnreadList = null;
  const box = node("div", null, "settings-page");
  const quick = node("div", null, "settings-grid");
  quick.append(
    panel("团队与成员", node("p", "维护成员角色、项目和工作区归属，处理待认领记录。", "muted"),
      button("管理归属", () => openIdentity(), "secondary")),
    panel("磁盘清理", node("p", "日常清理自动备份与服务日志，或清空全部历史数据。", "muted"),
      button("打开磁盘清理", () => openView("disk"), "secondary")),
    panel("项目与屏蔽", node("p", "项目登记、团队分组与屏蔽在项目栏目中维护。", "muted"),
      button("打开项目栏目", () => openView("projects"), "secondary")),
  );
  const tokenPanel = panel("只读 API 凭据", node("p", "正在读取…", "muted"));
  box.append(quick, tokenPanel);
  void (async () => {
    const tokens = await renderTokens();
    if (tokenPanel.isConnected) tokenPanel.replaceWith(tokens);
  })();
  return box;
}

/** 项目列表与总览共用 24 小时上报口径，切换筛选时只刷新表格。 */
function projectsPage() {
  const toolbar = node("div", null, "toolbar project-toolbar");
  const list = projectReportList("projects", "项目", projectListFilters, project =>
    (filters.projectActivity !== "24h" || activeProject(project)) &&
    (!unreadOnly.has("projects") || unreadRows.projects?.has(project.id)));
  toolbar.append(filter("projectActivity", "上报时间", [["", "全部项目"], ["24h", "过去 24 小时有上报"]],
    () => list.paint({ reset: true })), unreadFilter("projects", list.paint));
  const screened = paginatedList("screenedProjects", "已屏蔽项目", 10,
    (page, size) => localListPage(data.screened_projects || [], page, size), screenedProjectRows);
  paintLists = (options) => { list.paint(options); screened.paint(options); };
  paintUnreadList = list.paint;
  toolbar.append(list.controls);
  return [
    panel("当前项目", toolbar,
      node("p", `近 24 小时上报项目快照 ${usageNumber.format(data.snapshot_count_24h)} 份`, "muted"), list.element),
    panel("已屏蔽项目", node("p", "屏蔽后，项目上报不会显示，也不会计入使用记录、问题和统计；可随时解除屏蔽。", "muted"), screened.element),
  ];
}

/** 本页选择随表格一起重建，批处理只提交用户看到并勾选的版本。 */
function selectableIssueRows(items, onSaved) {
  if (!items.length) return issueRows(items);
  const wrapper = node("div", null, "issue-selection");
  const bar = node("div", null, "issue-batch-bar");
  const all = node("input");
  all.type = "checkbox";
  const label = node("label");
  label.append(all, "全选本页");
  const count = node("span", "", "muted");
  count.setAttribute("role", "status");
  const error = node("p", "", "error");
  error.hidden = true;
  error.setAttribute("role", "alert");
  const selected = new Map();
  const inputs = new Map();
  let deleting = false;

  /** 冻结弹窗打开时的问题编号与版本，不从筛选条件重新推算。 */
  function targets() {
    return [...selected.values()].map(({ id, revision }) => ({ id, revision }));
  }

  const edit = button("批量处理", () => {
    const issues = targets();
    const editor = issueForm(null, data.assignees, async (changes, form) => {
      const result = await request("/api/maintainer/issues/batch", { action: "update", issues, changes });
      if (form.isConnected && byId("details").open) byId("details").close();
      onSaved(`已处理 ${result.count} 个问题。`);
    });
    openDialog(`批量处理 · ${issues.length} 个问题`, [editor.form], { closeOnBackdrop: true, hasEdits: editor.hasEdits });
  }, "primary");
  const remove = button("批量删除", async () => {
    const issues = targets();
    if (!window.confirm(`确定删除选中的 ${issues.length} 个问题吗？这些问题的发生记录和处理记录也会删除。此操作不可撤销。`)) return;
    deleting = true;
    sync();
    showError(error, "");
    try {
      const result = await request("/api/maintainer/issues/batch", { action: "delete", issues });
      onSaved(`已删除 ${result.count} 个问题。`);
    } catch (failure) {
      showError(error, failure.message);
    } finally {
      deleting = false;
      sync();
    }
  }, "danger");

  /** 同步半选状态，旧合并记录仍可选中删除。 */
  function sync() {
    const merged = [...selected.values()].some(item => item.duplicate_of);
    all.checked = selected.size === items.length;
    all.indeterminate = selected.size > 0 && !all.checked;
    all.disabled = deleting;
    count.textContent = `已选 ${selected.size} 个问题` + (merged ? "（含已合并的问题，仅可删除）" : "");
    edit.disabled = deleting || !selected.size || merged;
    remove.disabled = deleting || !selected.size;
    for (const [id, input] of inputs) {
      input.checked = selected.has(id);
      input.disabled = deleting;
    }
  }
  all.addEventListener("change", () => {
    selected.clear();
    if (all.checked) for (const item of items) selected.set(item.id, item);
    sync();
  });
  const rows = issueRows(items, item => {
    const input = node("input");
    input.type = "checkbox";
    input.setAttribute("aria-label", `选择问题 #${item.id}`);
    inputs.set(item.id, input);
    input.addEventListener("change", () => {
      if (input.checked) selected.set(item.id, item);
      else selected.delete(item.id);
      sync();
    });
    return input;
  });
  sync();
  bar.append(label, count, edit, remove);
  wrapper.append(bar, error, rows);
  return wrapper;
}

/** 将筛选条件和排序一起交给服务端查询问题。 */
function issuesPage() {
  const fields = node("div", null, "issue-filter-fields");
  const options = node("div", null, "issue-filter-options");
  const nameCounts = new Map();
  for (const { name } of data.projects) nameCounts.set(name, (nameCounts.get(name) || 0) + 1);
  const projects = data.projects.map(({ id, name }) => [id, nameCounts.get(name) > 1 ? `${name}（${id}）` : name]);
  if (filters.issueProject && !projects.some(([id]) => id === filters.issueProject)) {
    filters.issueProject = "";
    resetListPage("issues");
  }
  const search = node("label", "搜索问题");
  const input = node("input");
  input.type = "search";
  input.placeholder = "编号、模块或标题";
  input.value = filters.search;
  const receipt = node("p", "", "muted");
  receipt.hidden = true;
  receipt.setAttribute("role", "status");
  const list = paginatedList("issues", "问题", 50, (page, size) => remoteListPage("issues", {
    sort: filters.issueSort, q: filters.search.trim(), project: filters.issueProject, status: filters.status,
    include_recurred: filters.status === "open" && filters.includeRecurred ? "1" : "0",
  }, page, size, unreadOnly.has("issues")), items => selectableIssueRows(items, message => {
    if (!receipt.isConnected) return;
    receipt.textContent = message;
    receipt.hidden = false;
    list.paint();
  }));
  input.addEventListener("input", () => {
    filters.search = input.value;
    list.paint({ reset: true, delay: 180 });
  });
  search.append(input);
  const applyFilters = () => list.paint({ reset: true });
  const recurrences = node("label", null, "unread-filter");
  const include = node("input");
  include.type = "checkbox";
  include.checked = filters.includeRecurred;
  recurrences.hidden = filters.status !== "open";
  recurrences.append(include, "包含处理后新发生");
  include.addEventListener("change", () => {
    filters.includeRecurred = include.checked;
    applyFilters();
  });
  fields.append(search, filter("issueProject", "项目", [["", "全部项目"], ...projects], applyFilters),
    filter("status", "状态", [["", "全部"], ...Object.entries(statusNames)], () => {
      include.checked = filters.includeRecurred = false;
      recurrences.hidden = filters.status !== "open";
      applyFilters();
    }), filter("issueSort", "排序", sortOptions, applyFilters));
  options.append(recurrences, unreadFilter("issues", list.paint));
  paintLists = paintUnreadList = list.paint;
  const box = panel(null, fields, options, receipt, list.element);
  box.classList.add("issues-panel");
  return box;
}

function usageReporter(record, snapshotAt = record.snapshot_at) {
  const name = record.git_user_name;
  const reporter = node("span", name || (snapshotAt ? "未上报 Git 名称" : "暂无对应环境快照"));
  if (snapshotAt) reporter.title = `工程的 Git user.name · 环境快照 ${preciseStamp(snapshotAt)}`;
  return reporter;
}

/** 红点只对应渲染这行时的接收编号。新到达的同组记录有自己的编号。 */
function updateTimelineReadButton(item) {
  item.hidden = !unreadUsageIds.has(Number(item.dataset.usageReceipt));
}

let visibleUsageGroups;

/** 记录前台可见的组。主动打开栏目时，只确认首批可见且在点击前已收到的红点。 */
function observeUsageGroups(readOnOpenThrough = 0) {
  visibleUsageGroups?.disconnect();
  if (view !== "usage" || document.hidden) return;
  visibleUsageGroups = new IntersectionObserver((entries, observer) => {
    if (observer !== visibleUsageGroups || view !== "usage" || document.hidden) return;
    const opened = [];
    for (const { target, isIntersecting } of entries) {
      const id = Number(target.dataset.usageReceipt);
      if (!isIntersecting || !target.isConnected || target.hidden || !unreadUsageIds.has(id)) continue;
      displayedUsageGroups.add(id);
      if (id <= readOnOpenThrough) opened.push(id);
    }
    if (opened.length) {
      readOnOpenThrough = 0;
      if (markUsageGroupsRead(opened)) {
        updateUnread();
        refreshUnreadList("usage");
      }
    }
  });
  for (const dot of byId("content").querySelectorAll("button[data-usage-receipt]:not([hidden])")) {
    visibleUsageGroups.observe(dot);
  }
}

function markUsageGroupsRead(ids) {
  const progress = currentReadProgress("usage");
  if (!progress) return false;
  let changed = false;
  for (const id of ids) {
    displayedUsageGroups.delete(id);
    if (id <= progress.after || progress.viewed.has(id) || !unreadUsageIds.has(id)) continue;
    progress.viewed.add(id);
    changed = true;
  }
  readProgress.usage = progress;
  return changed;
}

function saveDisplayedUsage() {
  if (markUsageGroupsRead(displayedUsageGroups)) updateUnread();
}

document.addEventListener("visibilitychange", () => observeUsageGroups());
window.addEventListener("pagehide", saveDisplayedUsage);

function timelineReadButton(id) {
  const item = button(null, () => {
    if (item.hidden || !markUsageGroupsRead([id])) return;
    updateUnread();
    refreshUnreadList("usage");
  }, "timeline-read");
  item.title = "将这组调用标为已读";
  item.setAttribute("aria-label", item.title);
  item.dataset.usageReceipt = id;
  item.append(node("span", null, "row-unread"));
  updateTimelineReadButton(item);
  return item;
}

function closeUsageHint() {
  const hint = document.getElementById("usage-operation-hint");
  if (!hint) return;
  hint.previousElementSibling.removeAttribute("aria-describedby");
  hint.remove();
}

/** 横向滚动和键盘自动滚动后，说明仍紧贴可见的操作名称。 */
function positionUsageHint() {
  const hint = document.getElementById("usage-operation-hint");
  if (!hint) return;
  const bounds = hint.previousElementSibling.getBoundingClientRect();
  const table = hint.closest(".usage-details-table").getBoundingClientRect();
  if (bounds.bottom <= 0 || bounds.top >= window.innerHeight ||
      bounds.right <= Math.max(0, table.left) || bounds.left >= Math.min(window.innerWidth, table.right)) {
    closeUsageHint();
    return;
  }
  const left = Math.max(8, Math.min(bounds.left, document.documentElement.clientWidth - hint.offsetWidth - 8));
  const below = bounds.bottom + hint.offsetHeight <= window.innerHeight;
  hint.style.left = `${left}px`;
  hint.style.top = `${below ? bounds.bottom : Math.max(0, bounds.top - hint.offsetHeight)}px`;
}

function showUsageHint(event) {
  const operation = event.target.closest(".usage-operation");
  if (!operation || operation.hasAttribute("aria-describedby")) return;
  closeUsageHint();
  const hint = node("span", operation.getAttribute("aria-description"), "usage-operation-hint");
  hint.id = "usage-operation-hint";
  hint.setAttribute("role", "tooltip");
  operation.after(hint);
  operation.setAttribute("aria-describedby", hint.id);
  positionUsageHint();
}

function leaveUsageHint(event) {
  const hint = document.getElementById("usage-operation-hint");
  if (!hint) return;
  const operation = hint.previousElementSibling;
  if (operation.contains(event.relatedTarget) || hint.contains(event.relatedTarget)) return;
  if (event.type === "pointerout" && operation === document.activeElement) return;
  closeUsageHint();
}

document.addEventListener("keydown", event => { if (event.key === "Escape") closeUsageHint(); });
document.addEventListener("scroll", positionUsageHint, true);
window.addEventListener("resize", positionUsageHint);

/** 当前筛选下每项操作及结果共用一行，旧版只记场次时单独标明。 */
function usageRows(items) {
  const headers = ["最近发生时间", "项目", "模块", "操作", "来源", "操作类型", "结果", "最近上报人", "调用次数"];
  const details = table(headers, items.map((item) => {
    const name = usageOperationName(item.operation);
    const operation = node(name === item.operation ? "code" : "span", name, "usage-operation");
    operation.tabIndex = 0;
    operation.setAttribute("aria-description", item.description || "暂无该操作的说明。");
    const label = node("span");
    if (unreadUsageIds.has(item.activity_id)) label.append(timelineReadButton(item.activity_id));
    label.append(operation);
    const onlySessions = item.call_count === 0 && item.unmeasured_sessions > 0;
    const count = node("span", onlySessions ? "—" : usageNumber.format(item.call_count));
    if (item.unmeasured_sessions) {
      count.append(node("small", `${usageNumber.format(item.unmeasured_sessions)} 场仅记录场次`, "timeline-time-note"));
    }
    return [preciseStamp(item.observed_at), projectName(item.project_id), usageCategoryLabel("module", { id: item.module }),
      label, usageSources[item.source] || "未标注", usageCategoryLabel("entry", { id: item.entry }),
      statusPill(outcomeNames[item.outcome] || item.outcome, completedOutcomes.has(item.outcome)), usageReporter(item), count];
  }));
  details.classList.add("usage-details-table");
  details.addEventListener("pointerover", showUsageHint);
  details.addEventListener("focusin", showUsageHint);
  details.addEventListener("pointerout", leaveUsageHint);
  details.addEventListener("focusout", leaveUsageHint);
  return details;
}

function usageOperationName(id) {
  return Object.hasOwn(implementationStages, id) ? implementationStages[id] : id;
}

/** 显示工具的产品名称，筛选查询仍使用原标识。 */
function usageModuleName(id) {
  if (id === "upm") return implementationModules.upm;
  return id === "unity-mcp" ? usageEntries[id] : id;
}

function resetUsageRankings() {
  for (const id of ["usageAnalysis", "usageDevelopment", "usagePlay", "usageProjectModules"]) resetListPage(id);
}

/** 维度名称沿用使用记录与模块清单，保留历史未知类型。 */
function usageCategoryLabel(dimension, item) {
  if (dimension === "operation") return usageOperationName(item.id);
  if (dimension === "source") return usageSources[item.id] || item.id || "未标注";
  if (dimension === "entry") return usageEntries[item.id] || item.id || "未标注";
  if (dimension === "module") {
    const id = moduleAliases.get(item.id) || item.id;
    if (Object.hasOwn(implementationModules, id)) return implementationModules[id];
    if (id === "bundle") return implementationStages["bundle-build"];
    return item.label || usageModuleName(id);
  }
  return item.id;
}

/** 有采集入口且没有任何已保留调用证据的模块可归入历史无上报。 */
function unreportedUsageModule(item) {
  return item.tracked && !item.history && !item.tool_history && !item.play_history;
}

/** 以当前排行的总次数为分母，保留未采集次数的条目。 */
function usageChartRow(dimension, { item, title, count }, total) {
  const row = node("li", null, "usage-chart-row");
  const label = node("span", null, "usage-chart-label");
  const name = node(dimension === "operation" && title === item.id ? "code" : "span", title);
  name.title = item.description || item.id;
  label.append(name);
  if (dimension !== "module" && !count) {
    label.append(node("small", item.history ? "有历史记录" : "历史无上报",
      item.history ? "muted" : "usage-history-empty"));
  }

  const share = total && count !== null ? count / total : 0;
  const bar = node("span", null, "usage-chart-track");
  bar.setAttribute("aria-hidden", "true");
  if (share) {
    const fill = node("span");
    fill.style.width = `${share * 100}%`;
    bar.append(fill);
  }
  const percent = share > 0 && share < .001 ? "<0.1%" : usagePercent.format(share);
  row.append(label, bar, node("span", count === null ? "—" : usageNumber.format(count), "usage-chart-value"),
    node("span", count === null ? "—" : percent, "usage-chart-value"));
  return row;
}

/** 各排行独立排序和翻页，占比使用搜索前的总次数。 */
function usageRanking(id, title, emptyMessage = "没有匹配的类型") {
  let rows = [];
  let total = 0;
  let dimension = "module";
  const chart = paginatedList(id, title, 10, (page, size) => localListPage(rows, page, size), (visible) => {
    if (!visible.length) return node("p", emptyMessage, "empty");
    const header = node("div", null, "usage-chart-row usage-chart-header");
    header.append(node("span", "名称"), node("span"), node("span", "次数"), node("span", "占比"));
    const list = node("ul", null, "usage-chart-list");
    for (const row of visible) list.append(usageChartRow(dimension, row, total));
    const content = document.createDocumentFragment();
    content.append(header, list);
    return content;
  });
  chart.element.classList.add("usage-ranking-list");
  chart.element.setAttribute("role", "region");
  chart.element.setAttribute("aria-label", title);
  return {
    element: chart.element,
    show(items, chartDimension, chartTotal, countFor) {
      dimension = chartDimension;
      total = chartTotal;
      rows = items.map(({ item, title }) => ({ item, title, count: countFor(item) }))
        .sort((a, b) => (b.count ?? -1) - (a.count ?? -1) || a.title.localeCompare(b.title, "zh-CN"));
      chart.paint({ background: true });
    },
  };
}

/** 按项目和模块展示同一筛选范围内的记录、调用与失败情况。 */
function projectModuleRanking() {
  const projects = new Map(data.projects.map(project => [project.id, project.name]));
  let rows = [];
  const list = paginatedList("usageProjectModules", "项目 × 模块", 10,
    (page, size) => localListPage(rows, page, size),
    items => table(["项目", "模块", "记录数", "开发调用", "其中 Skill 调用", "Play 调用", "失败或阻塞", "最近使用"],
      items.map(row => [row.project, row.moduleName, usageNumber.format(row.count), usageNumber.format(row.development_calls),
        usageNumber.format(row.skill_calls), row.play_calls == null ? "—" : usageNumber.format(row.play_calls),
        usageNumber.format(row.problems), stamp(row.last_used)])));
  list.element.classList.add("usage-project-modules");
  list.element.setAttribute("role", "region");
  list.element.setAttribute("aria-label", "项目与模块排行");
  const order = filter("projectModuleSort", "排序", [["count", "记录数"], ["development_calls", "开发调用"],
    ["skill_calls", "Skill 调用"], ["play_calls", "Play 调用"], ["problems", "失败或阻塞"], ["last_used", "最近使用"]],
    () => paint({ reset: true }));
  order.classList.add("usage-rank-sort");
  function paint(options) {
    const key = filters.projectModuleSort;
    rows.sort((a, b) => (b[key] ?? -1) - (a[key] ?? -1) || a.project.localeCompare(b.project, "zh-CN")
      || a.moduleName.localeCompare(b.moduleName, "zh-CN") || a.project_id.localeCompare(b.project_id));
    list.paint(options);
  }
  return {
    element: list.element, order,
    show(items, query) {
      rows = items.map(row => ({ ...row, project: projects.get(row.project_id) || row.project_id,
        moduleName: usageCategoryLabel("module", { id: row.module }) }))
        .filter(row => !query || `${row.project} ${row.moduleName} ${row.project_id} ${row.module}`.toLowerCase().includes(query));
      paint({ background: true });
    },
  };
}

/** 按页显示使用分析，切换维度、搜索和翻页复用已加载的数据。 */
function usageAnalysis(updateModuleOptions) {
  const through = data.activity.latest;
  const element = node("section", null, "usage-analysis");
  const totals = node("div", null, "usage-analysis-totals");
  const metrics = ["记录数", "开发调用", "其中 Skill 调用", "历史无调用上报的模块"].map((label) => {
    const tile = node("div", null, "usage-analysis-metric");
    const number = node("strong", "—");
    tile.append(node("span", label), number);
    totals.append(tile);
    return number;
  });
  const controls = node("div", null, "usage-analysis-controls");
  const rankingTitle = node("div", null, "usage-ranking-title");
  rankingTitle.append(node("h2", "使用排行"));
  const tabs = node("div", null, "usage-analysis-dimensions");
  tabs.setAttribute("role", "group");
  tabs.setAttribute("aria-label", "使用分析维度");
  const search = node("input");
  search.type = "search";
  search.placeholder = "搜索名称";
  search.setAttribute("aria-label", "搜索当前维度");
  search.value = usageChart.search;
  search.addEventListener("input", () => {
    usageChart.search = search.value;
    showChart({ reset: true });
  });
  const choices = usageDimensions.map(([id, label]) => button(label, () => {
    if (usageChart.dimension === id) return;
    Object.assign(usageChart, { dimension: id, search: "" });
    search.value = "";
    showChart({ reset: true });
  }, "secondary"));
  tabs.append(...choices);
  rankingTitle.append(tabs);
  const projectModules = projectModuleRanking();
  const tools = node("div", null, "usage-ranking-tools");
  tools.append(projectModules.order, search);
  controls.append(rankingTitle, tools);
  const historyControl = node("label");
  const history = node("input");
  history.type = "checkbox";
  history.checked = usageChart.historyOnly;
  history.addEventListener("change", () => {
    usageChart.historyOnly = history.checked;
    resetListPage("usageDevelopment");
    showChart();
  });
  historyControl.append(history, "只看历史无上报");

  const note = node("p", null, "usage-analysis-note muted");
  const status = node("p", "正在读取使用分析…", "empty");
  status.setAttribute("role", "status");
  const chart = usageRanking("usageAnalysis", "使用分析");
  chart.element.setAttribute("aria-label", "使用次数与占比");
  const development = usageRanking("usageDevelopment", "开发次数");
  const play = usageRanking("usagePlay", "Play 次数", "暂无匹配的 Play 上报");
  const rankings = node("div", null, "usage-module-rankings");
  const developmentHeading = node("div", null, "usage-ranking-heading");
  developmentHeading.append(node("h3", "开发次数"), historyControl);
  const playHeading = node("div", null, "usage-ranking-heading");
  playHeading.append(node("h3", "Play 次数"));
  const developmentSection = node("section");
  developmentSection.append(developmentHeading, development.element);
  const playSection = node("section");
  playSection.append(playHeading, play.element);
  rankings.append(developmentSection, playSection);
  element.append(totals, panel(null, controls, note, rankings, projectModules.element, chart.element, status));

  let payload = null;
  let scope = "";
  let latest = 0;

  /** 更新当前维度的完整排行，再用分页展示符合条件的条目。 */
  function showChart({ reset = false } = {}) {
    if (reset) resetUsageRankings();
    const dimension = usageChart.dimension;
    const driver = operationDrivers[dimension];
    const category = driver ? "operation" : dimension;
    choices.forEach((choice, index) => choice.setAttribute("aria-pressed", String(usageDimensions[index][0] === dimension)));
    search.hidden = dimension === "entry";
    const modules = dimension === "module";
    const byProject = dimension === "project_modules";
    search.placeholder = byProject ? "搜索项目或模块" : "搜索名称";
    search.setAttribute("aria-label", search.placeholder);
    projectModules.order.hidden = !byProject;
    if (modules) {
      note.textContent = "开发次数包含 Skill 调用和手动操作。一次 Play 上报可包含多次调用，旧版只记录场次时显示「—」。";
    } else if (byProject) {
      note.textContent = "开发调用包含 Skill 调用。Play 调用列统计已上报的次数，仅有旧版场次时显示「—」。";
    } else if (driver) {
      note.textContent = "";
    } else {
      note.textContent = "占比按收到的上报条数计算，含 Skill 调用。历史状态查看所选项目的全部上报时间。";
    }
    rankings.hidden = !payload || !modules;
    projectModules.element.hidden = !payload || !byProject;
    chart.element.hidden = !payload || modules || byProject;
    if (!payload) return;
    const query = usageChart.search.trim().toLowerCase();
    if (byProject) {
      projectModules.show(payload.project_modules, query);
      return;
    }
    let items = payload.dimensions[dimension];
    let total = payload.total;
    if (driver) {
      const sources = payload.dimensions.source;
      total = sources.find(item => item.id === driver).count;
      const legacy = sources.find(item => item.id === "legacy").count;
      if (usageMatches(analysisFilters.source, driver)) {
        const share = payload.total ? total / payload.total : 0;
        note.textContent = `${usageSources[driver]} 共 ${usageNumber.format(total)} 条上报，占当前筛选记录的 ${usagePercent.format(share)}。表内占比按该来源计算。`;
      } else {
        items = [];
        note.textContent = `当前来源筛选未包含 ${usageSources[driver]}。`;
      }
      if (legacy) note.textContent += ` 另有 ${usageNumber.format(legacy)} 条记录的发起方未确认。`;
    }
    const field = analysisFilters[category];
    const rows = items.filter(item => !field || usageMatches(field, item.id || "legacy"))
      .map((item) => ({ item, title: usageCategoryLabel(category, item) }))
      .filter(({ item, title }) => !query || `${title} ${item.id} ${item.description || ""}`.toLowerCase().includes(query));
    if (!modules) {
      chart.show(rows, category, total, (item) => item.count);
      return;
    }
    const developmentRows = usageChart.historyOnly ? rows.filter(({ item }) => unreportedUsageModule(item)) : rows;
    const playRows = usageMatches(analysisFilters.source, "editor")
      ? rows.filter(({ item }) => item.play_history) : [];
    development.show(developmentRows, dimension, payload.development_calls,
      (item) => item.tracked ? item.development_calls : null);
    play.show(playRows, dimension, payload.play_calls, (item) => item.play_calls);
  }

  /** 按当前筛选更新图表，旧请求返回时不覆盖新范围。 */
  async function paint() {
    const query = usageFilterQuery(analysisFilters);
    query.set("through", through);
    const selection = unreadOnly.has("analysis") ? unreadSelection("usage") : undefined;
    const empty = noUsageSelection(analysisFilters);
    const scopeKey = JSON.stringify([query.toString(), selection, empty]);
    const run = ++latest;
    if (scopeKey !== scope) {
      const reset = Boolean(scope);
      scope = scopeKey;
      payload = null;
      for (const metric of metrics) metric.textContent = "—";
      status.textContent = "正在读取使用分析…";
      status.hidden = false;
      showChart({ reset });
    }
    if (empty) {
      for (const metric of metrics) metric.textContent = "0";
      status.textContent = "暂无符合条件的记录";
      status.hidden = false;
      return;
    }
    try {
      const result = await request(`/api/maintainer/usage-analysis?${query}`, selection);
      if (run !== latest || !element.isConnected) return;
      payload = result;
      const neverReported = result.dimensions.module.filter(item =>
        usageMatches(analysisFilters.module, item.id) && unreportedUsageModule(item)).length;
      [result.total, result.development_calls, result.skill_calls, neverReported].forEach((value, index) => {
        metrics[index].textContent = usageNumber.format(value);
      });
      status.hidden = true;
      showChart();
      updateModuleOptions(result.dimensions.module);
    } catch (error) {
      if (run === latest && element.isConnected) {
        status.textContent = error.message;
        status.hidden = false;
      }
    }
  }
  return { element, paint };
}

/** 按选定范围展示调用统计和各维度排行。 */
function analysisPage() {
  const moduleIds = new Set(data.usage_modules.map(id => moduleAliases.get(id) || id));
  const options = {
    source: Object.keys(usageSources), entry: [...Object.keys(usageEntries), "legacy"],
    project: data.projects.map(item => item.id), module: [...moduleIds], days: usagePeriods,
  };
  const analysis = usageAnalysis(modules => {
    const previous = moduleIds.size;
    for (const item of modules) moduleIds.add(item.id);
    if (moduleIds.size !== previous) controls.pickers.get("module").setOptions([...moduleIds].sort());
  });
  const controls = usageFilterPanel("analysis", analysisFilters, analysisPrimaryKeys, analysisExtraKeys, options, () => {
    resetUsageRankings();
    analysis.paint();
  });
  paintUnreadList = analysis.paint;
  paintLists = () => { void controls.loadOptions(); void analysis.paint(); };
  return [controls.element, analysis.element];
}

function timelineLabel(key, value) {
  switch (key) {
    case "days": return `${value} 天`;
    case "project": return projectName(value);
    case "operation": return usageOperationName(value);
    case "module": return usageCategoryLabel("module", { id: value });
    case "entry": return usageEntries[value] || (value === "legacy" ? "未标注" : value);
    case "source": return usageSources[value] || value;
    case "outcome": return outcomeNames[value] || value;
    case "os": return operatingSystemNames[value] || value || "待上报";
    case "reporter": return value || "未上报 Git 名称";
    default: return reportedVersion(value);
  }
}

/** 点击选项立即筛选，面板保持打开，便于继续勾选同一维度的其他值。 */
function multiSelectFilter(title, selection, optionLabel, onChange) {
  let choices = [];
  const field = node("div", null, "timeline-field");
  const caption = node("span", title);
  const picker = node("details", null, "timeline-picker");
  picker.name = "timeline-filters";
  const summary = node("summary");
  const current = node("span");
  summary.append(current);
  const menu = node("div", null, "timeline-menu");
  menu.setAttribute("role", "group");
  menu.setAttribute("aria-label", title);
  const search = node("input");
  search.type = "search";
  search.placeholder = `搜索${title}`;
  search.setAttribute("aria-label", search.placeholder);
  const all = node("label", null, "usage-select-all");
  const master = node("input");
  master.type = "checkbox";
  all.append(master, "全部");
  master.addEventListener("change", () => {
    selection.all = master.checked;
    selection.values.clear();
    for (const input of list.querySelectorAll("input")) input.checked = selection.all;
    updateSummary();
    onChange();
  });
  const list = node("div", null, "timeline-choices");
  const empty = node("span", "暂无匹配项", "muted");

  function updateSummary() {
    const names = choices.filter(value => usageMatches(selection, value)).map(optionLabel);
    master.checked = choices.length ? names.length === choices.length : selection.all;
    master.indeterminate = names.length > 0 && !master.checked;
    current.textContent = master.checked ? "全部" : names.length > 1 ? `${names[0]} 等 ${names.length} 项` : names[0] || "未选择";
    summary.setAttribute("aria-label", `${title}，${current.textContent}`);
    summary.title = master.indeterminate ? names.join("、") : current.textContent;
    picker.classList.toggle("has-selection", !master.checked);
  }

  function searchOptions() {
    const text = search.value.trim().toLowerCase();
    let count = 0;
    for (const row of list.children) {
      row.hidden = !row.dataset.search.includes(text);
      if (!row.hidden) count++;
    }
    empty.hidden = count > 0;
  }

  function setOptions(values) {
    list.replaceChildren();
    // 窄时间窗中暂时消失的已选值仍可取消。
    choices = [...new Set([...values, ...selection.values])];
    for (const value of choices) {
      const row = node("label");
      const name = optionLabel(value);
      row.dataset.search = `${name} ${value}`.toLowerCase();
      const input = node("input");
      input.type = "checkbox";
      input.value = value;
      input.checked = usageMatches(selection, value);
      input.addEventListener("change", () => {
        if (input.checked !== selection.all) selection.values.add(value);
        else selection.values.delete(value);
        if (selection.values.size === choices.length) {
          selection.all = !selection.all;
          selection.values.clear();
        }
        updateSummary();
        onChange();
      });
      row.append(input, node("span", name));
      list.append(row);
    }
    search.hidden = choices.length < 7;
    if (search.hidden) search.value = "";
    searchOptions();
    updateSummary();
  }

  search.addEventListener("input", searchOptions);
  picker.addEventListener("toggle", () => {
    if (!picker.open) {
      search.value = "";
      searchOptions();
    }
  });
  picker.addEventListener("keydown", event => {
    if (event.key === "Escape") {
      picker.open = false;
      summary.focus();
    }
  });
  menu.append(search, all, list, empty);
  picker.append(summary, menu);
  field.append(caption, picker);
  updateSummary();
  function sync() {
    for (const input of list.querySelectorAll("input")) input.checked = usageMatches(selection, input.value);
    updateSummary();
  }
  return { field, setOptions, sync };
}

document.addEventListener("pointerdown", event => {
  const open = document.querySelector(".timeline-picker[open]");
  if (open && !open.contains(event.target)) open.open = false;
});

/** 两页共用的筛选区，收起次要条件时仍保留选择。 */
function usageFilterPanel(section, fields, primary, extra, presets, onChange) {
  const heading = node("div", null, "usage-filter-heading");
  const actions = node("div", null, "timeline-actions");
  const main = node("div", null, "timeline-filters");
  const more = node("div", null, "timeline-filters usage-extra-filters");
  const pickers = new Map();
  const dynamicKeys = [...primary, ...extra].filter(key => !Object.hasOwn(presets, key));
  const through = data.activity.latest;
  const feedback = node("p", "", "error");
  feedback.setAttribute("role", "alert");
  feedback.hidden = true;
  let lastWindow;
  let optionsRevision;
  let expiresAt;
  let pendingOptions;
  let optionRequest = 0;
  const clear = button("清除筛选", () => {
    resetUsageFilters(fields);
    unreadOnly.delete(section);
    unread.querySelector("input").checked = false;
    for (const picker of pickers.values()) picker.sync();
    changed("days");
  }, "link");
  const unread = unreadFilter(section, () => changed());
  const expanded = button(null, () => {
    if (expandedUsageFilters.has(section)) expandedUsageFilters.delete(section);
    else expandedUsageFilters.add(section);
    updateControls();
    if (!more.hidden) void loadOptions();
  }, "link more-filters");
  more.id = `${section}-extra-filters`;
  expanded.setAttribute("aria-controls", more.id);
  function active(key) {
    const field = fields[key];
    return !field.all || field.values.size > 0;
  }
  function updateControls() {
    clear.disabled = !unreadOnly.has(section) && !Object.keys(fields).some(active);
    const count = extra.filter(active).length;
    more.hidden = !expandedUsageFilters.has(section);
    expanded.setAttribute("aria-expanded", String(!more.hidden));
    expanded.textContent = (more.hidden ? "更多筛选" : "收起筛选") + (count ? `（已用 ${count} 项）` : "");
  }
  function changed(key) {
    updateControls();
    if (key === "days" && section === "analysis") void loadOptions();
    onChange();
  }
  for (const key of [...primary, ...extra]) {
    const picker = multiSelectFilter(timelineDimensions[key], fields[key], value => timelineLabel(key, value), () => changed(key));
    picker.setOptions(presets[key] || []);
    pickers.set(key, picker);
    (extra.includes(key) ? more : main).append(picker.field);
  }
  actions.append(unread, clear);
  heading.append(node("h2", "筛选"), actions);
  const element = panel(null, heading, main);
  element.classList.add("usage-filter-panel");
  element.append(expanded, more, feedback);
  updateControls();

  /** 翻页按服务端版本和时间复用候选项；本地空列表没有版本时传 null 单独核实候选。 */
  async function loadOptions(revision, asOf) {
    const days = usageWindowDays(fields);
    if (lastWindow === days && pendingOptions) {
      const current = optionRequest;
      try { await pendingOptions; } catch { return; }
      if (optionRequest !== current || lastWindow !== days || !element.isConnected || revision === null) return;
    }
    if (lastWindow === days && (revision === undefined ||
        (revision !== null && optionsRevision === revision && (expiresAt == null || asOf < expiresAt)))) return;
    const run = ++optionRequest;
    // 分析页的常用项已就绪，只在展开时读取其余实际取值。
    if (more.hidden && dynamicKeys.every(key => extra.includes(key))) {
      lastWindow = undefined;
      return;
    }
    lastWindow = days;
    showError(feedback, "");
    try {
      const cutoff = section === "usage" ? data.activity.latest : through;
      pendingOptions = days ? request(`/api/maintainer/usage-timeline-options?${new URLSearchParams({ days, through: cutoff })}`) : Promise.resolve({ options: {} });
      const result = await pendingOptions;
      if (run !== optionRequest || !element.isConnected) return;
      optionsRevision = result.revision;
      expiresAt = result.expires_at;
      for (const key of dynamicKeys) pickers.get(key).setOptions(result.options[key] || []);
    } catch (error) {
      if (run === optionRequest && element.isConnected) {
        lastWindow = undefined;
        showError(feedback, error.message);
      }
    } finally {
      if (run === optionRequest) pendingOptions = null;
    }
  }
  return { element, pickers, loadOptions };
}

/** 先筛选再汇总。首次展示可确认本次打开时的未读，后续重绘保留新提醒。 */
function usagePage(readOnOpenThrough) {
  const heading = node("div", null, "usage-list-heading");
  const caption = node("div", null, "usage-list-title");
  caption.append(node("h2", "调用汇总"));
  const topControls = node("div", null, "usage-list-controls");
  heading.append(caption, topControls);
  let requestedVersion;
  const details = paginatedList("usageDetails", "调用汇总", 50, async (page, size) => {
    const version = data.versions.usage;
    requestedVersion = version;
    if (noUsageSelection(timelineFilters)) {
      void controls.loadOptions(null);
      return localListPage([], page, size);
    }
    const query = usageFilterQuery(timelineFilters);
    query.set("match", "exact");
    query.set("through", data.activity.latest);
    query.set("play", "grouped");
    try {
      const result = await remoteListPage("usage-timeline", query, page, size, unreadOnly.has("usage"));
      if (controls.element.isConnected && version === data.versions.usage) {
        byId("updated").textContent = `最近刷新 ${stamp(data.server_time)}`;
        void controls.loadOptions(result.revision ?? null, result.as_of);
      }
      return result;
    } catch (error) {
      if (requestedVersion === version) requestedVersion = undefined;
      throw error;
    }
  }, usageRows, [...pageSizes, 500], topControls, () => {
    observeUsageGroups(readOnOpenThrough);
    readOnOpenThrough = 0;
  });
  const controls = usageFilterPanel("usage", timelineFilters, ["days", "project", "module", "operation", "outcome"],
    extraTimelineKeys, { days: usagePeriods }, () => details.paint({ reset: true }));
  paintUnreadList = details.paint;
  paintLists = ({ background = false } = {}) => {
    if (background && requestedVersion === data.versions.usage) return;
    void controls.loadOptions();
    details.paint({ background });
  };
  const records = panel(null, heading, details.element);
  return [controls.element, records];
}

/** 制作体系是报告下的二级页面，保留侧栏的归属提示。 */
function pageHeading() {
  byId("page-title").textContent = workbenchTitles[workbenchDetail] || titles[view];
  for (const item of byId("nav").querySelectorAll("button")) {
    if (item.dataset.view === view) item.setAttribute("aria-current", "page");
    else item.removeAttribute("aria-current");
  }
}

function diskSize(bytes) {
  if (!Number.isFinite(bytes) || bytes < 0) return "未知";
  const units = ["B", "KiB", "MiB", "GiB", "TiB"];
  let size = bytes;
  let unit = 0;
  while (size >= 1024 && unit < units.length - 1) {
    size /= 1024;
    unit++;
  }
  return `${size.toLocaleString("zh-CN", { maximumFractionDigits: 2 })} ${units[unit]}`;
}

function diskUsage(stats) {
  const backupCount = Number.isInteger(stats.backup_count) ? `自动备份 ${stats.backup_count} 份` : "自动备份份数未知";
  return fields([
    ["磁盘可用空间", `${diskSize(stats.volume_free_bytes)} / 共 ${diskSize(stats.volume_total_bytes)}`],
    ["数据库", diskSize(stats.database_bytes)],
    ["数据库辅助文件", diskSize(stats.wal_bytes)],
    ["备份及临时文件", `${diskSize(stats.backup_bytes)}（${backupCount}）`],
    ["服务日志（macOS 后台服务）", diskSize(stats.log_bytes)],
    ["日常清理预计可释放", diskSize(stats.routine_reclaimable_bytes)],
  ]);
}

function updateCapacityBadge(count) {
  const item = byId("nav").querySelector('[data-view="disk"]') || byId("nav").querySelector('[data-view="settings"]');
  if (!item) return;
  let badge = item.querySelector(".nav-unread");
  if (!badge && !count) return;
  if (!badge) {
    badge = node("span", null, "nav-unread");
    badge.setAttribute("aria-hidden", "true");
    item.append(badge);
  }
  badge.hidden = !count;
  badge.textContent = count || "";
  if (count) {
    item.title = `${count} 条磁盘或备份告警`;
    item.setAttribute("aria-label", `磁盘清理，${item.title}`);
  } else {
    item.removeAttribute("title");
    item.removeAttribute("aria-label");
  }
}

function capacityChange(bytes) {
  if (!Number.isFinite(bytes)) return "未知";
  if (!bytes) return "无变化";
  return `${bytes > 0 ? "增加" : "减少"} ${diskSize(Math.abs(bytes))}`;
}

function capacityLevel(level) {
  if (level === "recovered") return pill("已恢复", "success");
  if (level === "critical") return pill("紧急", "urgent");
  return pill("预警", "warning");
}

function capacityPanel(monitor) {
  const box = panel("容量与备份监控");
  if (monitor.read_error) {
    box.append(node("p", `最近一次采样失败（${monitor.read_error}），以下显示上次取得的数据。`, "error"));
  }
  for (const alert of monitor.alerts) {
    const line = node("p");
    line.append(capacityLevel(alert.level), " ", alert.message);
    box.append(line);
  }
  const status = [
    ["最近容量采样", monitor.sampled_at ? stamp(monitor.sampled_at) : "等待首次采样"],
    ["最近成功备份", monitor.last_backup_at ? stamp(monitor.last_backup_at) : "暂无校验成功记录"],
    ["下次备份预计需要", diskSize(monitor.required_bytes)],
  ];
  if (!monitor.alerts.length && monitor.sampled_at && !monitor.read_error) status.push(["当前告警", "无"]);
  box.append(fields(status));
  const trend = monitor.trend;
  if (trend) {
    const changes = [
      ["整盘可用空间", capacityChange(trend.free_change_bytes)],
      ["Nova Issues 文件占用", capacityChange(trend.service_change_bytes)],
      ...Object.entries({ database_bytes: "数据库", wal_bytes: "数据库辅助文件", backup_bytes: "备份及临时文件", log_bytes: "服务日志" })
        .map(([key, label]) => [label, capacityChange(trend.component_changes[key])]),
    ];
    if (Number.isFinite(trend.days_to_critical) && trend.days_to_critical > 0) {
      changes.push(["预计降至 10 GiB", `约 ${trend.days_to_critical.toLocaleString("zh-CN", { maximumFractionDigits: 1 })} 天后`]);
    }
    box.append(node("h3", "近 7 天变化"), fields(changes));
  } else {
    box.append(node("p", "暂缺可比较的 7 天采样记录。采样覆盖完整一周且中途没有超过一天的空档后显示趋势。", "muted"));
  }
  if (monitor.events.length) {
    const list = node("ul");
    for (const event of monitor.events.slice(0, 5)) {
      const item = node("li");
      item.append(stamp(event.at), " ", capacityLevel(event.level), " ", event.message);
      list.append(item);
    }
    box.append(node("h3", "最近告警与恢复"), list);
  }
  return box;
}

function updateDiskSummary(summary) {
  summary.replaceChildren(panel("磁盘占用", diskUsage(disk.stats)));
  if (disk.monitor) summary.append(capacityPanel(disk.monitor));
}

function acceptDiskStatus(stats) {
  disk.stats = stats;
  disk.monitor = stats.capacity_monitor;
  disk.updated = Date.now() / 1000;
  updateCapacityBadge((disk.monitor?.alerts.length || 0) + Number(Boolean(disk.monitor?.read_error)));
}

function renderDisk() {
  pageHeading();
  byId("updated").textContent = disk.updated ? `最近刷新 ${stamp(disk.updated)}` : "";
  const refreshButton = button("刷新", () => refresh(true));
  const busy = refreshing || disk.previewing || disk.running;
  refreshButton.disabled = Boolean(busy);
  byId("page-actions").replaceChildren(refreshButton);
  showError(byId("page-error"), disk.error);
  const content = byId("content");
  content.replaceChildren();
  if (disk.receipt) {
    const result = disk.receipt;
    const details = fields([
      ["服务文件实际释放空间", diskSize(result.reclaimed_bytes)],
      ["清理前磁盘可用", diskSize(result.before.volume_free_bytes)],
      ["清理后磁盘可用", diskSize(result.after.volume_free_bytes)],
    ]);
    const receipt = panel(`${diskScopes[disk.lastScope].name}${result.complete ? "已完成" : "部分完成"}`, details);
    receipt.setAttribute("role", "status");
    if (result.notes?.length) {
      const notes = node("ul");
      for (const note of result.notes) notes.append(node("li", note));
      receipt.append(notes);
    }
    content.append(receipt);
  }
  if (!disk.stats) {
    if (refreshing) content.append(node("p", "正在读取磁盘占用…", "empty"));
    return;
  }
  const summary = node("div", null, "disk-choices");
  summary.id = "disk-summary";
  updateDiskSummary(summary);
  content.append(summary);
  const choices = node("div", null, "disk-choices");
  for (const [scope, option] of Object.entries(diskScopes)) {
    const preview = button("预览" + option.name, () => previewDisk(scope), scope === "all" ? "danger" : "secondary");
    preview.disabled = Boolean(busy);
    choices.append(panel(option.name, node("p", option.description), preview));
  }
  if (disk.running || disk.previewing) {
    const status = node("p", disk.running ? "正在清理，请稍候…" : "正在核对清理范围…");
    status.setAttribute("role", "status");
    content.append(status);
  }
  content.append(choices);
}

async function loadDisk(run) {
  if (disk.running) {
    refreshing = false;
    renderDisk();
    return;
  }
  disk.error = "";
  refreshing = true;
  renderDisk();
  try {
    const stats = await request(diskCleanupPath);
    if (run !== loadCounter) return;
    acceptDiskStatus(stats);
  } catch (error) {
    if (run === loadCounter) disk.error = error.message;
  } finally {
    if (run === loadCounter) {
      refreshing = false;
      renderDisk();
    }
  }
}

/** 打开磁盘页时更新监控数据，保留正在操作的清理按钮和确认弹窗。 */
async function pollDisk() {
  const owner = disk;
  const previous = owner.stats;
  if (!previous || refreshing || owner.polling || owner.previewing || owner.running || document.hidden ||
      byId("details").open || Date.now() / 1000 - (owner.lastPoll || owner.updated) < 60) return;
  owner.lastPoll = Date.now() / 1000;
  owner.polling = true;
  const run = loadCounter;
  try {
    const stats = await request(diskCleanupPath);
    if (run !== loadCounter || view !== "disk" || owner !== disk || previous !== owner.stats ||
        owner.previewing || owner.running || byId("details").open) return;
    acceptDiskStatus(stats);
    byId("updated").textContent = `最近刷新 ${stamp(owner.updated)}`;
    updateDiskSummary(byId("disk-summary"));
    showError(byId("page-error"), owner.error);
  } catch (error) {
    if (run === loadCounter && session) showError(byId("page-error"), error.message);
  } finally {
    owner.polling = false;
  }
}

async function previewDisk(scope) {
  if (view !== "disk" || refreshing || disk.previewing || disk.running) return;
  const run = loadCounter;
  disk.previewing = true;
  disk.error = "";
  renderDisk();
  try {
    const preview = await request(diskCleanupPath + "/preview", { scope });
    if (run !== loadCounter) return;
    if (preview.scope !== scope || !preview.token) throw new Error("未取得所选范围的清理预览，请重新预览。");
    disk.stats = preview;
    disk.updated = Date.now() / 1000;
    confirmDisk(preview, run);
  } catch (error) {
    if (run === loadCounter) disk.error = error.message;
  } finally {
    if (run === loadCounter) {
      disk.previewing = false;
      renderDisk();
    }
  }
}

function confirmDisk(preview, run) {
  const { scope, token } = preview;
  const option = diskScopes[scope];
  const parts = [node("p", option.description), diskUsage(preview)];
  let input;
  if (scope === "all") {
    const label = node("label", `请输入“${diskConfirmation}”以确认永久删除`);
    input = node("input");
    input.autocomplete = "off";
    input.spellcheck = false;
    label.append(input);
    parts.push(label);
  }
  const submit = button(scope === "all" ? "确认永久删除" : "确认日常清理", async () => {
    const confirmation = input?.value || "";
    if (run !== loadCounter || disk.running || (scope === "all" && confirmation !== diskConfirmation)) return;
    const owner = disk;
    disk.running = true;
    disk.receipt = null;
    byId("details").close();
    renderDisk();
    try {
      const result = await request(diskCleanupPath, { scope, token, confirmation });
      if (disk !== owner) return;
      disk.receipt = result;
      disk.lastScope = scope;
      disk.stats = result.after;
      disk.updated = Date.now() / 1000;
    } catch (error) {
      if (disk === owner) disk.error = `${error.message}。请刷新磁盘占用，重新预览后再操作。`;
    } finally {
      owner.running = false;
      if (view === "disk" && disk === owner) renderDisk();
    }
  }, scope === "all" ? "danger" : "primary");
  if (input) {
    submit.disabled = true;
    input.addEventListener("input", () => { submit.disabled = input.value !== diskConfirmation; });
  }
  const actions = node("div", null, "actions disk-confirm");
  actions.append(button("取消", closeDialog), submit);
  openDialog(option.name + "预览", [...parts, actions]);
}

/** 挂载当前栏目后再触发列表查询，使用记录可在首次显示时确认点击前已收到的记录。 */
function render(readOnOpenThrough) {
  if (!session || !data || view === "disk") return;
  byId("updated").textContent = `最近刷新 ${stamp(data.server_time)}`;
  pageHeading();
  const actions = byId("page-actions");
  actions.replaceChildren(button("刷新", () => refresh(true)));
  if (unreadSections.includes(view)) {
    const section = view;
    const markAll = button("全部已读", () => markSectionRead(section));
    markAll.id = "mark-all-read";
    markAll.title = "标记本栏全部未读上报，包括筛选隐藏的条目";
    markAll.disabled = !unreadRows[section]?.size;
    actions.append(markAll);
  }
  if (view === "projects") actions.append(button("添加项目", registerProject, "primary"));
  if (view === "studio") actions.append(button("返回报告", () => openView("reports")));
  if (workbenchDetail) actions.append(button("返回工作台", () => openView("workbench")));
  const pages = { workbench: workbenchPage, alerts: alertsPage, issues: issuesPage, projects: projectsPage, reports: reportsPage, settings: settingsPage, analysis: analysisPage, studio: studioPage, usage: () => usagePage(readOnOpenThrough) };
  paintUnreadList = null;
  unreadListNeedsPaint = false;
  const content = pages[view]();
  byId("content").replaceChildren(...(Array.isArray(content) ? content : [content]));
  paintLists();
}

/** 同步上报与汇总。主动刷新确认之前已展示的记录，打开使用记录还会确认这次看到的记录。 */
async function refresh(refreshPage = false, readOnOpenThrough = 0) {
  if (!session || (!refreshPage && refreshing)) return;
  if (view === "disk" && !refreshPage) return pollDisk();
  const run = ++loadCounter;
  if (view === "disk") return loadDisk(run);
  const displayed = refreshPage && view === "usage" ? [...displayedUsageGroups] : [];
  refreshing = true;
  try {
    let renderPage = refreshPage || !paintLists;
    const query = dashboardQuery();
    if (renderPage) query.set("view", view);
    let latest = await request(`/api/maintainer/${renderPage ? "page" : "changes"}?${query}`);
    const newPatrol = ["workbench", "alerts"].includes(view) && latest.patrol_at !== data?.patrol_at;
    if (!renderPage && (latest.activity.sections.projects || newPatrol)) {
      const pageQuery = dashboardQuery();
      pageQuery.set("view", view);
      latest = await request(`/api/maintainer/page?${pageQuery}`);
      renderPage = true;
    }
    if (run !== loadCounter) return;
    updateCapacityBadge(latest.capacity_alert_count);
    const oldActivity = data?.activity;
    const changed = latest.activity.sections;
    // 同一份快照只替换实际返回的栏目；保留其它栏的未读明细和项目变化红点。
    latest.activity.sections = { ...oldActivity?.sections, ...changed };
    if (!changed.projects) latest.activity.project_changes = oldActivity?.project_changes || {};
    data = renderPage ? latest : { ...data, ...latest };
    // 请求成功后只确认发起主动刷新时已经展示的行。
    if (displayed.length) markUsageGroupsRead(displayed);
    if (renderPage || Object.keys(changed).length || latest.activity.latest !== oldActivity?.latest) {
      updateUnread({ sidebarOnly: !renderPage });
    }
    if (renderPage) {
      showError(byId("page-error"), "");
      render(readOnOpenThrough);
    } else if (view === "usage" && !document.hidden) {
      paintLists({ background: true });
    }
    void refreshProjectDetail();
  } catch (error) {
    if (refreshPage && session && run === loadCounter) showError(byId("page-error"), error.message);
  } finally {
    if (run === loadCounter) refreshing = false;
  }
}

/** 打开共用弹窗，按当前内容设置遮罩关闭和草稿检查。 */
function openDialog(title, children, { closeOnBackdrop = false, hasEdits = null, navigation = null } = {}) {
  projectLive = null;
  dialogHasEdits = hasEdits;
  const dialog = byId("details");
  dialog.toggleAttribute("data-close-on-backdrop", closeOnBackdrop);
  byId("detail-title").textContent = title;
  byId("detail-nav").replaceChildren(...(navigation ? [navigation] : []));
  byId("detail-body").replaceChildren(...children);
  if (!dialog.open) dialog.showModal();
  dialog.scrollTop = 0;
}

function reportedVersion(value, missing = "待上报") {
  return value && value !== "unknown" ? value : missing;
}

function closeDialog() {
  if (dialogHasEdits?.() && !window.confirm("有未保存的修改。确定放弃修改并关闭吗？")) return;
  byId("details").close();
}

/** 先确认，再删除服务端记录。失败时保留详情和错误提示。 */
function deleteAction(path, message) {
  const footer = node("div", null, "dialog-delete");
  const error = node("p", "", "error");
  error.hidden = true;
  error.setAttribute("role", "alert");
  const remove = button("删除", async () => {
    if (!window.confirm(message)) return;
    remove.disabled = true;
    showError(error, "");
    try {
      await request(path, undefined, "DELETE");
      if (footer.isConnected && byId("details").open) byId("details").close();
      await refresh(true);
    } catch (failure) {
      showError(error, failure.message);
      remove.disabled = false;
    }
  }, "danger");
  footer.append(remove, error);
  return footer;
}

/** 原生 dialog 会把遮罩点击交给自身，按弹窗边界识别外部空位。 */
function isDialogBackdrop(event) {
  const dialog = event.currentTarget;
  if (event.target !== dialog || !dialog.hasAttribute("data-close-on-backdrop")) return false;
  const bounds = dialog.getBoundingClientRect();
  return event.clientX < bounds.left || event.clientX >= bounds.right ||
    event.clientY < bounds.top || event.clientY >= bounds.bottom;
}

function fields(entries, changes) {
  const list = node("dl");
  for (const [name, value, key] of entries) {
    const term = node("dt", name);
    if (key) {
      term.dataset.projectChange = key;
      markProjectChange(term, changes?.has(key));
    }
    const detail = node("dd");
    detail.append(value || "—");
    list.append(term, detail);
  }
  return list;
}

function textField(label, name, value = "", limit = 100) {
  const box = node("label", label);
  const input = node("input");
  Object.assign(input, { name, value, maxLength: limit });
  box.append(input);
  return [box, input];
}

function tokenDialog(id, token) {
  const [field, input] = textField("项目上报凭据", "token", token);
  input.readOnly = true;
  input.className = "token";
  input.addEventListener("focus", () => input.select());
  openDialog(`接入 ${id}`, [node("p", "请将此凭据保存在维护端的项目部署配置中。凭据只在生成时显示。"), field]);
  input.focus();
}

function registerProject() {
  const group = node("form", null, "form-grid");
  const [idField, id] = textField("项目标识", "id", "", 96);
  id.pattern = "[A-Za-z0-9][A-Za-z0-9_.\\-]{0,95}";
  id.required = true;
  const [nameField, name] = textField("项目名称", "name");
  name.required = true;
  const [teamField] = textField("项目组", "team");
  const error = node("p", "", "error");
  error.setAttribute("role", "alert");
  error.hidden = true;
  const save = node("button", "创建项目和凭据", "primary");
  group.append(idField, nameField, teamField, error, save);
  group.addEventListener("submit", async (event) => {
    event.preventDefault();
    save.disabled = true;
    try {
      const result = await request("/api/maintainer/projects", Object.fromEntries(new FormData(group)));
      tokenDialog(result.id, result.token);
      refresh(true);
    } catch (failure) {
      showError(error, failure.message);
    } finally {
      save.disabled = false;
    }
  });
  openDialog("添加项目", [group]);
}

function editTeam(project, returnToProject) {
  const form = node("form", null, "form-grid");
  const [teamField, team] = textField("团队", "team", project.team);
  const save = node("button", "保存", "primary");
  const error = node("p", "", "error");
  error.setAttribute("role", "alert");
  error.hidden = true;
  function finish() {
    if (typeof returnToProject === "function") returnToProject();
    else if (returnToProject) openProject(project.id);
    else byId("details").close();
  }
  const actions = node("div", null, "actions");
  actions.append(save, button("取消", finish));
  form.append(teamField, error, actions);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    save.disabled = true;
    try {
      await request(`/api/maintainer/projects/${encodeURIComponent(project.id)}/team`, {
        team: team.value, previous_team: project.team,
      });
      if (form.isConnected && byId("details").open) finish();
      refresh(true);
    } catch (failure) {
      showError(error, failure.message);
    } finally {
      save.disabled = false;
    }
  });
  openDialog(`修改团队 · ${project.name}`, [form]);
  team.focus();
  team.select();
}

/** 按包名汇总已上报的平台，标记缺少上报或未配置的状态。 */
function gamePackageNames(identifiers) {
  if (!identifiers) return "本次未采集";
  const platforms = new Map();
  for (const [platform, identifier] of Object.entries(identifiers)) {
    if (!platforms.has(identifier)) platforms.set(identifier, []);
    platforms.get(identifier).push(platform);
  }
  return [...platforms].map(([identifier, targets]) => `${identifier}（${targets.join(" / ")}）`).join("、") ||
    statusPill("未配置", false);
}

/** 显示该份快照上报的钩子状态和实测数量。 */
function hookStatus(snapshot) {
  const status = hookStatuses[snapshot.codex_hooks];
  if (!status) return statusPill("待上报", false);
  const [text, tone, title] = status;
  const counts = snapshot.codex_hook_counts;
  const value = pill(counts ? `${text}（${counts.added}/${counts.expected}）` : text, tone);
  value.title = counts ? title : `${title} 这份快照未记录钩子数量。`;
  return value;
}

/** 将同一次采样的文件、最近准备和逐项校验结果分开显示，相同故障合并列出受影响事件。 */
function hookEvidence(snapshot) {
  const evidence = snapshot.data.codex_hook_evidence;
  if (!evidence?.config) return null;
  const facts = node("details", null, "hook-evidence");
  facts.append(node("summary", "查看配置和准备记录"));
  if (evidence.config) facts.append(node("div", hookConfigFacts[evidence.config]));
  if (evidence.prepare) facts.append(node("div", `最近一次准备检查　${hookPreparationFacts[evidence.prepare]}`));
  const failures = new Map();
  for (const [key, label] of Object.entries(hookEventLabels)) {
    const code = evidence[key];
    if (!code || code === "verified") continue;
    if (!failures.has(code)) failures.set(code, []);
    failures.get(code).push(label);
  }
  facts.open = failures.size > 0 || evidence.config !== "ready";
  for (const [code, labels] of failures) {
    facts.append(node("div", `${labels.join("、")} · ${hookEventFacts[code]}。`));
  }
  return facts;
}

/** 按该份快照记录的 Unity 兼容版本分组。 */
function renderPackageGroups(element, packages) {
  const groups = {
    different: { label: "非最新版本", rows: [] },
    latest: { label: "最新版本", rows: [] },
    builtin: { label: "随 Unity 版本", rows: [] },
    other: { label: "其他版本", rows: [] },
  };
  const ordered = [...packages].sort((a, b) =>
    Number(b.id.startsWith("com.solotopia.")) - Number(a.id.startsWith("com.solotopia.")) || a.id.localeCompare(b.id));
  for (const item of ordered) {
    const followsUnity = item.source === "builtin";
    const latest = followsUnity ? null : item.latest_compatible;
    const canCompare = latest && item.version && item.version !== "unknown";
    let current = node("span", item.version);
    let group = followsUnity ? groups.builtin : groups.other;
    if (canCompare) {
      const isLatest = item.version === latest;
      group = isLatest ? groups.latest : groups.different;
      const status = isLatest ? "采集时 Unity 提供的最新兼容版本" : "与采集时 Unity 提供的最新兼容版本不同";
      current = pill(item.version, isLatest ? "success" : "warning");
      current.title = status;
      current.setAttribute("aria-label", `${item.version}，${status}`);
    }
    group.rows.push([node("code", item.id), current, latest || (followsUnity ? "随 Unity" : "本次未采集")]);
  }
  for (const { label, rows } of Object.values(groups)) {
    const section = node("details");
    const list = table(["已发现包", "采集版本", "采集时最新兼容版本"], rows);
    list.classList.add("package-list");
    section.append(node("summary", `${label}（${rows.length}）`), list);
    element.append(section);
  }
}

const implementationStages = {
  "config-export": "Config 导出", "config-load": "Editor 读取 Config",
  "pipify-batch": "Pipify Batch", "plugpals-query": "PlugPals 仓库查询",
  "bundle-build": "Bundle 构建", "player-build": "目标平台构建", "editor-module": "Play 模块调用",
};
const moduleAliases = new Map([["persist", "persistence"], ["vibrate", "vibration"]]);
const implementationModules = {
  config: "Config", pipify: "Pipify", upm: "PlugPals", procedure: "流程", asset: "资源",
  table: "表", localization: "本地化", ui: "UI", network: "网络", sdk: "SDK",
  persistence: "存档", event: "事件", sound: "声音", vibration: "振动",
};
const buildKinds = { player: "Player", project: "平台工程" };
const workflowStages = {
  started: "任务开始", entry: "使用入口", lookup: "查阅资料", check: "执行检查",
  plan: "计划", execute: "执行", verify: "验证", wait: "等待回执", finished: "本轮结束",
  interrupted: "中断", startup: "Editor 启动", upgrade: "Framework 升级",
  queue: "队列恢复", sign: "打包签名", registry: "仓库发布", github: "GitHub 同步",
};
const workflowOperations = {
  "nova-task": "Nova 任务", "project-rules": "工程协作规则", "nova-project-action": "Nova Action 发现",
  "nova-constraints": "Nova 开发约束", "nova-docs": "Nova 文档", "nova-minds": "Nova 知识库",
  "editor-ready": "Editor 就绪", "editor-compilation": "Editor 编译",
  "framework-loaded": "Framework 已载入", "framework-compilation": "Framework 编译",
  "reports-resumed": "待发上报恢复", "public-sync": "公开仓同步",
};
const workflowReasons = {
  "mcp-tool-error": "Codex 宿主返回 MCP 工具调用失败，尚未确认网关或 Editor 的执行结果",
  "prompt-matched": "已收到请求并匹配入口",
  "prompt-unmatched": "已收到请求，未匹配入口",
  "prompt-not-observed": "已收到其他回执，缺少原始请求记录",
  "hook-identity-missing": "宿主回调缺少可关联的轮次标识",
  "execution-receipt-missing": "该操作缺少执行回执",
  "business-execution-unverified": "业务接线效果需核实",
  "entry-observed": "已读取操作入口",
  "execution-observed": "已取得各项操作的执行回执",
  "not-assessed": "本轮未识别出可核对的操作",
  "pending-evidence": "证据待核对",
  confirmed: "已登记问题",
  "alternate-after-entry": "读取入口后执行了其他命令",
  "entry-after-alternate": "执行其他命令后补读入口",
  "action-after-alternate": "执行其他命令后补做对应操作",
};
const preciseDate = new Intl.DateTimeFormat("zh-CN", { dateStyle: "medium", timeStyle: "medium" });

function preciseStamp(value) {
  return value ? preciseDate.format(value * 1000) : "—";
}

function workflowCount(counts, key) {
  const count = counts?.[key];
  return Number.isSafeInteger(count) && count >= 0 ? String(count) : "未提供";
}

const workflowGaps = {
  unmatched: "未匹配入口", missing_terminal: "未见收尾", missing_execution_receipt: "收尾时缺执行回执",
};

/** 显示最后一次环境采样，并保留过期、未采集和成员停用的区别。 */
function workflowWorkspace(row, since) {
  const snapshot = row.snapshot;
  const sample = snapshot?.observed_at;
  const status = node("div");
  const old = sample && sample < since;
  if (snapshot) {
    status.append(node("div", `授权 · ${reviewLabels[snapshot.review] || "未采集"}`),
      node("div", `脚本 · ${scriptLabels[snapshot.script] || "未采集"}`));
  } else status.append("尚无环境快照");
  const hints = [];
  if (!sample || old) hints.push("在此工作区打开 Unity 工程，再查看新环境快照。");
  if (snapshot && snapshot.script !== "current") hints.push("在 Unity Console 核对反馈脚本准备结果。");
  if (snapshot && (snapshot.review !== "ready" || snapshot.script === "outdated")) {
    hints.push("成员可在当前工程的 Codex 设置 → Hooks 或 CLI 的 /hooks 核对授权和停用项。");
  }
  if (row.last_identity_gap_at) hints.push(`最近有宿主回调缺少轮次标识（${preciseStamp(row.last_identity_gap_at)}），请核对该工作区的 Codex 和反馈脚本版本。`);
  if (hints.length) status.append(node("p", hints.join(""), "muted"));
  const limited = row.last_limited_snapshot;
  if (limited && (limited.observed_at !== sample || limited.review !== snapshot?.review || limited.script !== snapshot?.script)) {
    const reasons = [];
    if (["disabled", "unapproved", "mixed"].includes(limited.review)) reasons.push(reviewLabels[limited.review]);
    if (["missing", "outdated"].includes(limited.script)) reasons.push(scriptLabels[limited.script]);
    if (reasons.length) status.append(node("p", `统计期内最近一次反馈受限采样 · ${preciseStamp(limited.observed_at)} · ${reasons.join("，")}。`, "muted"));
  }
  const workspace = node("code", row.workspace);
  return [workspace, workflowCount(row.counts, "prompts"),
    sample ? preciseStamp(sample) + (old ? "（早于统计期）" : "") : "未知", status];
}

function workflowCoverage(project, coverage) {
  const section = panel("最近 30 天的任务可见范围");
  if (!coverage?.counts) {
    section.append(node("p", "当前服务未提供任务可见范围。请核对维护服务版本，已有阶段记录可在下方查阅。", "muted"));
    return section;
  }
  section.append(node("p", `${preciseStamp(coverage.since)} 至 ${preciseStamp(coverage.through)}。按任务去重，只计已收到的回执。未上报的工作区和请求数量未知。`, "muted"));
  const metrics = node("dl", null, "workflow-counts");
  for (const [key, label] of [["prompts", "实收请求"], ...Object.entries(workflowGaps)]) {
    const group = node("div");
    const value = node("dd", workflowCount(coverage.counts, key));
    if (Object.hasOwn(workflowGaps, key) && Number(value.textContent) > 0) {
      const link = button(value.textContent, () => openWorkflowGaps(project, key, coverage.through), "link");
      link.setAttribute("aria-label", `查看${label}的 ${value.textContent} 个任务`);
      value.replaceChildren(link);
    }
    group.append(node("dt", label), value);
    metrics.append(group);
  }
  section.append(metrics, node("p", "未见收尾的请求可能仍在进行。收尾时缺执行回执按当时的核对结果统计，后续补到的执行回执可在任务明细中查看。", "muted"));
  const details = node("details");
  const counts = [
    ["有执行回执（含失败）", "with_execution"], ["只见入口，未见执行", "entry_only"],
    ["收尾证据待核对", "pending_evidence"], ["已中断", "interrupted"], ["收尾未评估", "not_assessed"],
    ["缺少原始请求记录", "missing_prompt"], ["仅见旧版开始记录的任务", "legacy_starts"],
    ["有收尾，未见开始", "terminal_without_start"],
  ];
  details.append(node("summary", "查看阶段统计和缺少请求依据的记录"),
    fields(counts.map(([label, key]) => [label, workflowCount(coverage.counts, key)])),
    node("p", "同一任务可出现在多项统计中。缺少原始请求、仅见旧版开始、有收尾未见开始的记录单独列示。", "muted"));
  section.append(details, node("h3", "已知工作区的最近快照"));
  if (coverage.last_identity_gap_at) section.append(node("p", `最近一次无法关联任务的宿主回调发生在 ${preciseStamp(coverage.last_identity_gap_at)}，已从任务计数中排除。`, "muted"));
  if (coverage.workspaces?.length) {
    section.append(table(["工作区", "实收请求", "采样时间", "采样时的反馈状态"],
      coverage.workspaces.map((row) => workflowWorkspace(row, coverage.since))));
  } else section.append(node("p", Array.isArray(coverage.workspaces) ? "尚无已知工作区。" : "当前服务未提供工作区明细。", "empty"));
  return section;
}

/** 缺口列表按工作区和任务去重。查看明细后沿用同一筛选和页码。 */
function openWorkflowGaps(project, gap, asOf, restorePage = false) {
  const title = workflowGaps[gap];
  const operationLabel = gap === "missing_execution_receipt" ? "收尾时缺少回执的操作" : "请求时识别的入口";
  const list = paginatedList(`workflowGaps:${project.id}:${gap}`, title, 10, async (page, size) => {
    const query = new URLSearchParams({ gap, page, page_size: size });
    if (asOf) query.set("as_of", asOf);
    const result = await request(`/api/maintainer/projects/${encodeURIComponent(project.id)}/workflow?${query}`);
    if (!Array.isArray(result.gaps)) throw new Error("当前服务未提供缺口任务明细，请核对维护服务版本。");
    return { items: result.gaps, ...result.pagination };
  }, (items) => table(["请求时间", "工作区", operationLabel, "任务编号"], items.map((row) => {
    const operation = workflowOperations[row.operation] || row.description?.match(/「([^」]+)」/)?.[1] || row.operation;
    const id = button(row.trace.slice(0, 8), () => openWorkflow(project, { trace: row.trace, workspace: row.workspace, gap, asOf }), "link");
    id.title = row.trace;
    return [preciseStamp(row.observed_at), node("code", row.workspace), gap === "unmatched" ? "未匹配入口" : operation, id];
  })));
  const controls = node("div", null, "toolbar");
  controls.append(button("查看全部记录", () => openWorkflow(project)));
  openDialog(`${title} · ${project.name}`, [controls, list.element], { closeOnBackdrop: true });
  list.paint({ reset: !restorePage });
}

function workflowRows(project, items, gap, asOf) {
  return table(["发生时间", "工作区", "来源", "阶段", "记录", "状态", "编号"], items.map((row) => {
    const item = row.data;
    const outcome = node("span", outcomeNames[item.outcome] || item.outcome);
    if (item.reason) {
      const reason = Object.hasOwn(workflowReasons, item.reason) ? workflowReasons[item.reason] : item.reason;
      outcome.append(` · ${reason}`);
    }
    if (item.stage === "queue") outcome.append(` · 待发 ${item.pending} · 重试 ${item.retries}`);
    const scope = node("div");
    const identityGap = item.stage === "check" && item.reason === "hook-identity-missing";
    for (const [id, label] of identityGap ? [] : [[item.trace, "任务"], [item.receipt, "操作"]]) {
      if (!id || (label === "操作" && id === item.trace)) continue;
      const entry = button(`${label} ${id.slice(0, 8)}`, () => openWorkflow(project, { trace: id, workspace: row.workspace, gap, asOf }), "link");
      entry.title = id;
      scope.append(entry, " ");
    }
    if (identityGap) scope.append("工作区诊断");
    const operation = workflowOperations[item.operation] || item.operation;
    const versions = [item.previous_version, item.target_version].filter(Boolean);
    const source = item.stage === "queue" ? "本地队列" : usageSources[item.source] || "发布工具";
    const legacyStart = item.source === "codex" && item.stage === "started" && !item.reason;
    const stage = legacyStart ? "旧版开始记录" : workflowStages[item.stage] || item.stage;
    return [preciseStamp(row.observed_at), row.workspace.slice(0, 8), source, stage,
      [identityGap ? "工作区反馈" : operation, versions.join(" → ")].filter(Boolean).join(" · "), outcome, scope];
  }));
}

function openWorkflow(project, { trace = "", workspace = "", gap = "", asOf = null } = {}) {
  const overview = node("div");
  const list = paginatedList("projectWorkflow", "协作记录", 10, async (page, size) => {
    const query = new URLSearchParams({ trace, page, page_size: size });
    if (workspace) query.set("workspace", workspace);
    if (asOf) query.set("as_of", asOf);
    const result = await request(`/api/maintainer/projects/${encodeURIComponent(project.id)}/workflow?${query}`);
    if (workspace && result.workflow.some((row) => row.workspace !== workspace)) {
      throw new Error("当前服务返回了其他工作区的记录，请核对维护服务版本后再查看本轮明细。");
    }
    return { items: { ...result, requestedPage: page }, ...result.pagination };
  }, (result) => {
    if (!trace && result.requestedPage === 1) overview.replaceChildren(workflowCoverage(project, result.coverage));
    return workflowRows(project, result.workflow, gap, asOf);
  });
  const controls = node("div", null, "toolbar");
  controls.append(button("返回项目", () => openProject(project.id)));
  if (gap) controls.append(button(`返回${workflowGaps[gap]}任务`, () => openWorkflowGaps(project, gap, asOf, true)));
  if (trace) controls.append(button("查看全部记录", () => openWorkflow(project)));
  const intro = trace ? node("p", `仅显示与所选编号关联的阶段记录。${workspace ? `工作区 ${workspace}` : ""}`, "muted") : overview;
  openDialog(`协作记录 · ${project.name}${trace ? ` · ${trace.slice(0, 8)}` : ""}`, [controls, intro, list.element],
    { closeOnBackdrop: true });
  list.paint({ reset: true });
}

// 环境快照用短名展示已启用的 SDK 和 Kit。
const enabledModuleNames = new Map([
  ["NovaFramework.SDK.AdPlugin.Runtime.AdPluginConfig", "Ad"],
  ["NovaFramework.SDK.AIHelp.Runtime.AIHelpPluginConfig", "AIHelp"],
  ["NovaFramework.SDK.AppleSignIn.AppleSignInPluginConfig", "AppleSignIn"],
  ["NovaFramework.SDK.AppsFlyerPlugin.Runtime.AppsFlyerPluginConfig", "AppsFlyer"],
  ["NovaFramework.SDK.StarlusDataMaster.ABTest.Runtime.DataMasterPluginConfig", "DataMaster"],
  ["NovaFramework.SDK.Facebook.FacebookPluginConfig", "Facebook"],
  ["NovaFramework.SDK.FirebasePlugin.Runtime.FirebasePluginConfig", "Firebase"],
  ["NovaFramework.SDK.GoogleSignIn.GoogleSignInPluginConfig", "GoogleSignIn"],
  ["NovaFramework.SDK.IAP.Runtime.IAPPluginConfig", "IAP"],
  ["NovaFramework.SDK.TGAPlugin.Runtime.TGAPluginConfig", "TGA"],
  ["NovaFramework.SDK.WeChatMiniGame.Runtime.WeChatMiniGamePluginConfig", "WeChatMiniGame"],
  ["NovaFramework.Kit.Network.GameLogin.Runtime.LoginKitConfig", "GameLogin"],
  ["NovaFramework.Kit.Network.GameSave.Runtime.SaveKitConfig", "GameSave"],
  ["NovaFramework.Kit.Network.GameBind.Runtime.BindKitConfig", "GameBind"],
]);

/** 在快照中按上报顺序列出 SDK 和 Kit，旧类型或自定义类型取其简短类名。 */
function enabledModuleList(types = []) {
  if (!types.length) return "无";
  const list = node("ul", null, "enabled-modules");
  for (const type of new Set(types)) {
    const className = type.split(".").filter(Boolean).at(-1);
    const name = enabledModuleNames.get(type) || className.replace(/(?:PluginConfig|KitConfig|Config)$/, "") || className;
    list.append(node("li", name));
  }
  return list;
}

/** 显示实际执行结果及其版本和工作区。 */
function implementationResult(fact) {
  const item = fact.data;
  const label = outcomeNames[item.outcome] || item.outcome;
  const status = statusPill(label, completedOutcomes.has(item.outcome));
  status.title = `Framework ${item.framework} · Unity ${item.unity} · 本地工程 ${fact.workspace.slice(0, 8)}`;
  return status;
}

function implementationVerification(success) {
  const status = statusPill(success ? "已验证" : "待验证", Boolean(success));
  if (success) {
    const { stage, framework, unity } = success.data;
    status.title = `${implementationStages[stage]} · ${stamp(success.observed_at)} · Framework ${framework} · Unity ${unity} · 本地工程 ${success.workspace.slice(0, 8)}`;
    status.setAttribute("aria-label", `已验证 · ${status.title}`);
  }
  return status;
}

function sameVerificationScope(first, second) {
  return first.workspace === second.workspace && first.data.framework === second.data.framework && first.data.unity === second.data.unity;
}

function timedImplementationResult(row, label = "") {
  const value = node("span", label ? `${label} · ` : null);
  value.append(implementationResult(row), ` · ${stamp(row.observed_at)}`);
  return value;
}

function implementationLabel({ data }) {
  const stage = implementationStages[data.stage];
  return data.step && data.stage === "pipify-batch" ? `${stage} · ${data.step}` : stage;
}

/** 按构建类型汇总最近结果，每个项目独立翻页。 */
function projectBuildPanel(projectId, outcomes, changes) {
  const builds = new Map();
  for (const row of outcomes) {
    const item = row.data;
    if (item.stage !== "player-build" || !["Android", "iOS", "WebGL"].includes(item.platform) || item.build_kind === "scripts") continue;
    const key = `${item.platform}:${item.build_kind}:${item.development}:${Boolean(item.batch_mode)}`;
    if (!builds.has(key)) builds.set(key, { latest: row, success: null });
    if (item.outcome === "success" && sameVerificationScope(row, builds.get(key).latest)) builds.get(key).success = row;
  }
  const title = "项目构建记录";
  if (!builds.size) return panel(title, node("p", "暂无 Android / iOS / WebGL 构建记录", "empty"));
  const items = [...builds];
  const list = paginatedList(`projectBuilds:${projectId}`, title, 10,
    (page, size) => localListPage(items, page, size),
    (rows) => table(["构建", "入口", "验证", "最近结果"], rows.map(([key, { latest, success }]) => {
      const { platform, build_kind, development, batch_mode } = latest.data;
      const result = projectChangeValue(timedImplementationResult(latest), changes.has(`build:${key}`));
      return [`${platform} ${buildKinds[build_kind]} · ${development ? "开发构建" : "普通构建"}`, batch_mode ? "批处理" : "Editor",
        implementationVerification(success), result];
    })));
  list.paint();
  const box = panel(title, list.element);
  markProjectChange(box.firstElementChild, items.some(([key]) => changes.has(`build:${key}`)));
  return box;
}

/** 从按采集时间倒序排列的环境快照中取最近一次 Unity CLI 状态。 */
function latestUnityCliStatus(snapshots = []) {
  const snapshot = snapshots.find(({ data }) => data.tools?.["unity-cli"]);
  if (!snapshot) return null;
  return { tool: snapshot.data.tools["unity-cli"], observedAt: snapshot.observed_at };
}

/** 连接上报已按观察时间倒序排列，项目详情只取最新一条。 */
function latestUnityMcpStatus(result) {
  const row = result.unity_mcp_connections?.[0];
  if (!row) return null;
  return {
    observedAt: row.observed_at,
    state: (data?.server_time || 0) - row.observed_at > 600 ? "stale" : row.data.state,
  };
}

/** 区分尚无工作区上报、未取得配置汇总和已取得的配置状态。 */
function toolConfigurationStatus(hasWorkspaceReport, configured) {
  if (!hasWorkspaceReport) return node("span", "暂无配置上报", "muted");
  if (configured === undefined) return node("span", "配置汇总待取得", "muted");
  return statusPill(configured ? "已配置" : "待检查", configured);
}

/** 普通模块按实际上报显示使用状态。 */
function moduleUseStatus(evidence, registeredAt) {
  if (evidence?.last_success) {
    const status = statusPill("有成功记录", true);
    status.title = `最近成功 · ${stamp(evidence.last_success)}`;
    return status;
  }
  if (registeredAt) return statusPill("已注册", true);
  return evidence?.last_use ? statusPill("待验证", false) : node("span", "暂无上报", "muted");
}

/** 按本次生成的最后一次验证归类，重复验证不会增加开发调用数。 */
function tracksVerificationStatus(groups) {
  const labels = { success: "已验证", partial: "验证部分完成", failed: "验证失败", blocked: "验证受阻",
    cancelled: "验证已取消", conflicting: "验证结果冲突", "not-observed": "缺少验证记录",
    "execute-failed": "生成失败", "execute-blocked": "生成受阻", "execute-cancelled": "生成已取消" };
  const box = node("span");
  for (const group of groups) {
    const badge = statusPill(`${labels[group.state]} · ${group.count} 次`, group.state === "success");
    badge.title = `近 30 天的 Tracks 汇总表生成 · 最近记录 ${preciseStamp(group.last_at)}`;
    box.append(badge, " ");
  }
  return box;
}

/** 显示各模块的状态和两类调用次数，最近时间在末列统一显示。 */
function moduleUsagePanel(usage, hasWorkspaceReport, configuredTools, outcomes, unityCli, unityMcp, tracksVerification, changes) {
  const modules = new Set([...Object.keys(implementationModules), ...usage.keys()]);
  // SDK 不在项目详情展示；安装与启用情况由环境快照说明，历史记录仍保留在使用记录。
  modules.delete("sdk");
  if (unityCli) modules.add("unity-cli");
  if (unityMcp) modules.add("unity-mcp");
  const toolKeys = { config: "config", pipify: "pipify", upm: "plugpals" };
  const tableReadyAt = outcomes.find(({ data }) => data.stage === "table-ready")?.observed_at || 0;
  const rows = [...modules].map((id) => {
    const evidence = usage.get(id);
    const isUnityCli = id === "unity-cli";
    const isUnityMcp = id === "unity-mcp";
    const tool = toolKeys[id];
    const registeredAt = id === "table" ? tableReadyAt : 0;
    let configuration;
    if (tool) {
      configuration = toolConfigurationStatus(hasWorkspaceReport, configuredTools?.has(tool));
    } else if (id === "tracks" && tracksVerification.length) {
      configuration = tracksVerificationStatus(tracksVerification);
    } else if (isUnityCli) {
      configuration = unityCli ? snapshotToolStatus(unityCli.tool) : node("span", "暂无状态上报", "muted");
      if (unityCli) configuration.title = `环境快照 · ${stamp(unityCli.observedAt)}`;
    } else if (isUnityMcp) {
      if (unityMcp) {
        const { state, observedAt } = unityMcp;
        configuration = statusPill(unityMcpStates[state], state === "connected" || state === "listening");
        configuration.title = `最近连接上报 · ${stamp(observedAt)}`;
      } else {
        configuration = node("span", "暂无状态上报", "muted");
      }
      configuration = projectChangeValue(configuration, changes.has("unity-mcp"));
    } else {
      configuration = moduleUseStatus(evidence, registeredAt);
    }

    const latest = Math.max(evidence?.last_use || 0, registeredAt,
      id === "tracks" ? tracksVerification[0]?.last_at || 0 : 0,
      isUnityCli ? unityCli?.observedAt || 0 : 0, isUnityMcp ? unityMcp?.observedAt || 0 : 0);
    return [implementationModules[id] || usageModuleName(id), configuration,
      evidence?.development_calls || 0, evidence?.play_calls || 0, stamp(latest)];
  });
  const summary = table(["模块", "状态", "开发调用次数", "Play 调用次数", "最近记录"], rows);
  const headers = summary.querySelectorAll("th");
  headers[2].title = "Skill 调用、开发工具执行、导出和命令调用的总次数。";
  headers[3].title = "Unity Editor Play 中成功调用模块入口的次数。旧版按场次上报的记录不计入。";
  summary.classList.add("module-usage");
  return panel("模块接入与使用", node("p", "次数按项目统计近 30 天。", "muted"), summary);
}

/** 汇总项目的工具验证、模块使用和构建记录。 */
function implementationPanel(result, changes) {
  const workspaceFacts = (result.implementation || []).filter((row) => row.data.stage === "workspace");
  const snapshotStates = result.snapshot_states || [];
  const snapshotWorkspaceFacts = snapshotStates.filter((row) => row.implementation)
    .map((row) => ({ workspace: row.workspace, observed_at: row.observed_at, data: { ...row.implementation, stage: "workspace" } }));
  const allWorkspaceFacts = [...snapshotWorkspaceFacts, ...workspaceFacts.filter((row) =>
    !snapshotWorkspaceFacts.some((fact) => fact.workspace === row.workspace))];
  const outcomes = result.implementation_outcomes || [];
  const issue = result.upgrade_issues?.[0];
  const usage = new Map((result.project_module_evidence || []).map((row) => [row.module, row]));
  const unityCli = latestUnityCliStatus(result.snapshots);
  const unityMcp = latestUnityMcpStatus(result);
  const hasWorkspaceReport = allWorkspaceFacts.length > 0;
  if (!hasWorkspaceReport && !outcomes.length && !usage.size && !issue && !unityCli && !unityMcp && !result.snapshots?.length) {
    return panel("工程状态", node("p", "等待项目首次上报工程状态。", "empty"));
  }
  const configuredTools = Array.isArray(result.configured_tools) ? new Set(result.configured_tools) : null;
  const latestAt = Math.max(result.archived_play_at || 0, ...[...allWorkspaceFacts, ...outcomes].map((item) => item.observed_at),
    issue?.observed_at || 0);
  const box = panel("工程状态",
    fields([["最近状态", stamp(latestAt)],
      ["最近编译或导入异常", issue ? button(`#${issue.issue_id} · ${stamp(issue.observed_at)}`,
        () => openIssue(issue.issue_id), "link") : "暂无记录"]], changes),
    table(["工具", "配置", "验证", "最近结果"], [["config", "Config", ["config-load", "config-export"]],
      ["pipify", "Pipify", ["pipify-batch"]], ["plugpals", "PlugPals", ["plugpals-query"]]].map(([id, label, stages]) => {
      const recent = outcomes.find((row) => stages.includes(row.data.stage));
      const success = recent && outcomes.find((row) => stages.includes(row.data.stage) &&
        row.data.outcome === "success" && sameVerificationScope(row, recent));
      const configured = configuredTools?.has(id);
      const configuration = projectChangeValue(toolConfigurationStatus(hasWorkspaceReport, configured), changes.has(id));
      return [label, configuration, implementationVerification(success),
        recent ? timedImplementationResult(recent, implementationLabel(recent)) : "暂无记录"];
    })),
    moduleUsagePanel(usage, hasWorkspaceReport, configuredTools, outcomes, unityCli, unityMcp, result.tracks_verification || [], changes),
    projectBuildPanel(result.project.id, outcomes, changes));
  markProjectChange(box.firstElementChild, changes.size > 0);
  return box;
}

/** 提取会影响工程实施面板的上报，工具状态变化时同样刷新。 */
function implementationEvidence(result) {
  return JSON.stringify([result.implementation, result.snapshot_states, result.configured_tools, result.implementation_outcomes,
    result.project_module_evidence, Boolean(result.snapshots?.length), result.tracks_verification, result.archived_play_at,
    result.upgrade_issues, latestUnityCliStatus(result.snapshots), latestUnityMcpStatus(result)]);
}

/** 展示环境信息、采集状态及按需读取的包清单。 */
function snapshotPanel(snapshot) {
  const snap = snapshot.data;
  const missing = "本次未采集";
  const nova = reportedVersion(snap.editor_framework ?? snap.framework, missing);
  const unity = reportedVersion(snap.unity, missing);
  const reasons = snapshot.diagnosis || {};
  const reporter = usageReporter(snap, snapshot.observed_at);
  const configEvidence = hookEvidence(snapshot);
  const section = node("details");
  const packageSection = node("section", null, "snapshot-packages");
  const packages = node("div", null, "snapshot-package-groups");
  const packageHeading = node("h3", "包清单");
  packageHeading.dataset.projectChange = "packages";
  packageSection.append(packageHeading, packages);
  section.addEventListener("toggle", () => {
    if (!section.open || packages.childElementCount) return;
    if (snap.packages.length) renderPackageGroups(packages, snap.packages);
    else packages.append(node("p", "暂无已发现包", "empty"));
  });
  // 旧版工具和采集状态可能取自本地缓存，只展示明确属于本次观察的值。
  const coverage = snap.point_in_time ? snap.coverage : {};
  const tools = snap.point_in_time ? snap.tools : {};
  const review = snap.codex_hook_review;
  const reviewValue = reasons.review || (review ? statusPill(reviewLabels[review], review === "ready") : missing);
  const mcp = tools["unity-mcp"]?.state;
  const toolNames = new Set([...Object.keys(tools), ...(snapshot.changed_fields || [])
    .filter((key) => key.startsWith("tool:")).map((key) => key.slice(5))]);
  const heading = node("summary", `Unity ${unity} · Nova ${nova} · ${reporter.textContent} · ${stamp(snapshot.observed_at)}${snap.point_in_time ? "" : " · 旧版上报"}`);
  if (snap.capture_started_at) heading.title = `采样开始 ${preciseStamp(snap.capture_started_at)} · 完成 ${preciseStamp(snapshot.observed_at)}`;
  section.append(heading);
  if (!snap.point_in_time) section.append(node("p", "以下为旧版客户端当时提交的内容，无法逐项核实采样时间。", "muted"));
  section.append(fields([["Framework版本", nova, "framework"], ["Unity", unity, "unity"], ["上报人", reporter, "reporter"],
      ["本地工作区", snapshot.workspace.slice(0, 8)],
      ["上报坐标", [snap.platform, snap.channel, snap.mode].some(Boolean)
        ? [snap.platform, snap.channel, snap.mode].map(value => value || "—").join(" · ") : missing, "coordinate"],
      ["操作系统", operatingSystemNames[snap.operating_system] || missing, "system"],
      ["游戏包名", gamePackageNames(snap.application_identifiers), "application-identifiers"],
      ["钩子追加", snap.codex_hooks ? hookStatus(snap) : (snap.codex_hook_evidence?.config ? hookConfigFacts[snap.codex_hook_evidence.config] : missing), "hooks"],
      ["Codex 钩子授权", reviewValue, "hook-review"],
      ["任务反馈脚本", reasons.script || scriptLabels[snap.codex_hook_script] || missing, "hook-script"],
      ...(configEvidence ? [["钩子核对依据", configEvidence, "hooks"]] : []),
      ["已启用", snap.enabled ? enabledModuleList(snap.enabled) : missing, "enabled"],
      ...["agent", "codex", "editor"].map((name) => {
        const state = coverage[name];
        let value = missing;
        if (name === "codex" && state === "unverified") value = "本次未观测到执行";
        else if (name === "codex" && state === "observed") value = statusPill("本次已观测到执行", true);
        else if (state) value = statusPill(coverageNames[state] || state, readyCoverageStates.has(state));
        return [name === "codex" ? "Codex 钩子执行" : `${name} 采集`, value, `coverage:${name}`];
      }),
      ...[...toolNames].filter((name) => !["mcp", "pipeline", "unity-cli", "unity-mcp"].includes(name))
        .map((name) => [name, tools[name] ? snapshotToolStatus(tools[name]) : missing, `tool:${name}`]),
      ["unity-cli", tools["unity-cli"] ? snapshotToolStatus(tools["unity-cli"]) : missing, "tool:unity-cli"],
      ["unity-mcp", mcp ? statusPill(unityMcpStates[mcp], mcp === "connected" || mcp === "listening") : missing, "tool:unity-mcp"]]),
    packageSection);
  return section;
}

/** 分页读取快照，后台刷新时复用当前页已展开的内容。 */
function projectSnapshotList(id, path, changes) {
  const sections = node("div");
  return paginatedList(`projectSnapshots:${id}`, "项目快照", 10, async (page, size) => {
    const query = new URLSearchParams({ page, page_size: size });
    const { snapshots, pagination } = await request(`${path}/snapshots?${query}`);
    return { items: snapshots, ...pagination };
  }, (snapshots, page) => {
    const existing = new Map([...sections.children].map((section) => [section.dataset.snapshot, section]));
    const changedSnapshots = new Set();
    for (const change of changes.values()) {
      if (change.kind === "snapshot") changedSnapshots.add(change.report_id);
    }
    snapshots.forEach((snapshot, index) => {
      const previous = existing.get(snapshot.id);
      const section = previous || snapshotPanel(snapshot);
      const newSnapshot = changedSnapshots.has(snapshot.id);
      const changedFields = new Set(newSnapshot ? snapshot.changed_fields : []);
      markProjectChange(section.firstElementChild, newSnapshot || changedFields.size > 0);
      for (const label of section.querySelectorAll("[data-project-change]")) {
        markProjectChange(label, changedFields.has(label.dataset.projectChange));
      }
      section.dataset.snapshot = snapshot.id;
      const atIndex = sections.children[index];
      if (section !== atIndex) sections.insertBefore(section, atIndex || null);
      existing.delete(snapshot.id);
      if (!previous && page === 1 && index === 0 && !sections.querySelector(":scope > details[open]")) section.open = true;
    });
    for (const section of existing.values()) section.remove();
    if (!snapshots.length) sections.append(node("p", "等待该项目的首次上报。", "empty"));
    return sections;
  });
}

function unreadProjectChanges(projectId, ids = unreadRows.projects?.get(projectId) || []) {
  const changes = data?.activity?.project_changes || {};
  return new Map(ids.filter((id) => changes[id]).map((id) => [id, changes[id]]));
}

function projectImplementationFields(changes) {
  return new Set([...changes.values()].flatMap((change) => change.fields).filter(field => field !== "coordinate"));
}

function paintProjectChanges(current, result) {
  // 详情可能比列表更新，只同步该项目的配置单元格，保留列表分页和阅读位置。
  if ((view === "overview" || view === "projects") && Array.isArray(result.configured_tools) &&
      result.implementation?.some(row => row.data.stage === "workspace")) {
    data.configured_tools ??= {};
    data.configured_tools[current.id] = result.configured_tools;
    const previous = byId("content").querySelector(`[data-tool-summary-project="${CSS.escape(current.id)}"]`);
    if (previous) {
      const summary = implementationSummary(current.id, true);
      if (summary.textContent !== previous.textContent) previous.replaceWith(summary);
    }
  }
  const changes = [...current.changes.values()];
  current.hookField.textContent = stamp(result.hook_activity?.[0]?.last_run);
  markProjectChange(current.basics.querySelector('[data-project-change="hook"]'),
    changes.some((change) => change.kind === "hook_activity"));
  markProjectChange(current.basics.querySelector('[data-project-change="registration"]'),
    changes.some((change) => change.kind === "project"));
  markProjectChange(current.snapshotSection.firstElementChild, changes.some((change) => change.kind === "snapshot"));
}

/** 在弹窗顶部更新项目详情，滚动阅读时将更新留到下一轮。 */
async function refreshProjectDetail() {
  const current = projectLive;
  const dialog = byId("details");
  if (!current || current.pending || !current.implementation.isConnected || !dialog.open || dialog.scrollTop) return;
  const revision = data.revision;
  const incoming = unreadProjectChanges(current.id);
  const hasNewChanges = [...incoming.keys()].some((id) => !current.changes.has(id));
  if (revision === current.revision && !hasNewChanges && data.server_time < current.nextExpiry) return;
  current.pending = true;
  try {
    const result = await request(current.path);
    if (projectLive !== current || !session || !dialog.open || dialog.scrollTop) return;
    for (const [id, change] of incoming) current.changes.set(id, change);
    const changedFields = projectImplementationFields(current.changes);
    const evidence = implementationEvidence(result);
    if (evidence !== current.evidence || changedFields.size !== current.implementationChanges.size) {
      const rankings = projectUsageBoard(result);
      current.rankings.replaceWith(rankings);
      current.rankings = rankings;
      const next = implementationPanel(result, changedFields);
      current.implementation.replaceWith(next);
      current.implementation = next;
      current.evidence = evidence;
      current.implementationChanges = changedFields;
    }
    paintProjectChanges(current, result);
    current.snapshots.paint({ background: true });
    if (current.team !== result.project.team) current.teamField.replaceChildren(teamControl(result.project, true));
    current.team = result.project.team;
    current.revision = revision;
    current.nextExpiry = projectDetailExpiry(result);
  } catch (failure) {
    if (failure.status === 404 && projectLive === current) {
      projectLive = null;
      dialog.close();
      showError(byId("page-error"), "该项目已不在当前维护台可见范围内。");
    }
    // 短暂断线时保留当前详情，下一轮刷新继续读取。
  } finally {
    current.pending = false;
  }
}

/** 到达连接十分钟有效期时重新显示状态，即使这段时间没有收到新上报。 */
function projectDetailExpiry(result) {
  const expires = (result.unity_mcp_connections?.[0]?.observed_at || 0) + 601;
  return expires > data.server_time ? expires : Infinity;
}

/** 打开项目详情，详情成功显示后返回查阅结果。 */
async function openProject(id, receiptIds) {
  const changes = unreadProjectChanges(id, receiptIds);
  const loading = node("p", "正在读取项目…", "empty");
  const options = { closeOnBackdrop: true };
  openDialog("读取项目", [loading], options);
  const path = `/api/maintainer/projects/${encodeURIComponent(id)}`;
  const revision = data?.revision;
  try {
    const result = await request(path);
    if (!session || !loading.isConnected || !byId("details").open) return;
    const changedFields = projectImplementationFields(changes);
    const snapshots = projectSnapshotList(id, path, changes);
    const teamField = node("span");
    const hookField = node("span");
    const current = {
      id, path, revision, team: result.project.team, nextExpiry: projectDetailExpiry(result),
      changes, implementationChanges: changedFields, implementation: implementationPanel(result, changedFields),
      rankings: projectUsageBoard(result),
      snapshots, snapshotSection: panel("项目快照", snapshots.element), teamField, hookField,
      basics: fields([["标识", id, "registration"], ["团队", teamField], ["最近钩子运行", hookField, "hook"]]),
      evidence: implementationEvidence(result),
    };
    teamField.append(teamControl(result.project, true));
    paintProjectChanges(current, result);
    const profile = node("div", null, "project-profile");
    profile.append(current.basics, button("协作记录", () => openWorkflow(result.project)));
    const diagnosis = diagnosisPanel([result.project], id);
    const activity = projectActivityPanel(path);
    const navigation = node("nav", null, "project-sections");
    navigation.setAttribute("aria-label", "项目详情定位");
    // 排行和实施状态会原位刷新，跳转时使用当前节点。
    const sections = [["诊断报告", () => diagnosis], ["成员与工作区", () => activity],
      ["模块排行", () => current.rankings], ["实施状态", () => current.implementation], ["项目快照", () => current.snapshotSection]];
    const header = byId("detail-nav").parentElement;
    for (const [label, target] of sections) {
      navigation.append(button(label, () => {
        const section = target();
        section.tabIndex = -1;
        section.focus({ preventScroll: true });
        const dialog = byId("details");
        dialog.scrollTop = section === diagnosis ? 0 :
          dialog.scrollTop + section.getBoundingClientRect().top - header.getBoundingClientRect().bottom - 14;
      }, "link"));
    }
    current.updateSection = () => {
      const top = header.getBoundingClientRect().bottom + 16;
      const selected = Math.max(0, sections.findLastIndex(([, section]) => section().getBoundingClientRect().top <= top));
      [...navigation.children].forEach((entry, index) => {
        if (index === selected) entry.setAttribute("aria-current", "location");
        else entry.removeAttribute("aria-current");
      });
    };
    openDialog(result.project.name, [
      profile, diagnosis, activity, current.rankings,
      current.implementation,
      current.snapshotSection,
      deleteAction(path, `确定删除项目「${result.project.name}」吗？项目的上报和仅由该项目上报的问题会一并删除。此操作不可撤销。今后的自动上报仍可重新登记该项目。`),
    ], { ...options, navigation });
    projectLive = current;
    current.snapshots.paint();
    current.updateSection();
    return true;
  } catch (failure) {
    if (session && loading.isConnected && byId("details").open) {
      openDialog("读取项目失败", [node("p", failure.message, "error")], options);
    }
  }
}

/** 单条处理显示当前值，批量处理默认保留每个问题原有的状态与负责人。 */
function issueForm(issue, assignees, submit) {
  const form = node("form", null, "form-grid");
  const row = node("div", null, "fields");
  const keep = "__keep__";
  const unchanged = issue ? [] : [[keep, "保持原值"]];
  const status = control("状态", issue?.status ?? keep, [...unchanged, ...Object.entries(statusNames)]);
  status.querySelector("select").name = "status";
  const currentAssignee = issue && assignees.includes(issue.assignee) ? issue.assignee : "";
  const assignee = control("负责人", issue ? currentAssignee : keep,
    [...unchanged, ["", "未分配"], ...assignees.map((name) => [name, name])]);
  assignee.querySelector("select").name = "assignee";
  const noteBox = node("label", "补充处理记录");
  const note = node("textarea");
  Object.assign(note, { name: "note", maxLength: 1000 });
  noteBox.append(note);
  row.append(status, assignee);
  if (issue) {
    const [field, input] = textField("所属包的修复版本（选填）", "fixed_version", issue.fixed_version || "", 80);
    input.placeholder = "例如 0.7.16";
    field.append(node("small", "填写后，只有能确认发生在该版本或更高版本的记录才会提醒。", "muted"));
    row.append(field);
  }
  const actions = node("div", null, "actions");
  const save = node("button", "保存", "primary");
  actions.append(save);
  const confirm = issue?.recurred ? node("button", "确认本次新发生，保持已处理") : null;
  if (confirm) actions.append(confirm);
  const error = node("p", "", "error");
  error.hidden = true;
  error.setAttribute("role", "alert");
  form.append(row, noteBox, error, actions);
  const saved = Object.fromEntries(new FormData(form));
  const hasEdits = () => Object.entries(saved).some(([name, value]) => form.elements[name].value !== value);
  let saving = false;
  /** 批量保存需要至少一项修改；发送中阻止重复提交。 */
  function syncSave() {
    save.disabled = saving || (!issue && status.querySelector("select").value === keep &&
      assignee.querySelector("select").value === keep && !note.value.trim());
    if (confirm) confirm.disabled = saving || form.elements.status.value !== "closed" ||
      form.elements.fixed_version.value.trim() !== saved.fixed_version;
  }
  form.addEventListener("input", syncSave);
  syncSave();
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (save.disabled) return;
    const payload = Object.fromEntries(new FormData(form));
    if (issue) {
      payload.fixed_version = payload.fixed_version.trim();
      if (payload.fixed_version === saved.fixed_version) delete payload.fixed_version;
    }
    if (confirm && event.submitter === confirm) payload.confirmed_receipt = issue.recurrence_receipt;
    if (!issue) {
      if (payload.status === keep) delete payload.status;
      if (payload.assignee === keep) delete payload.assignee;
    }
    saving = true;
    syncSave();
    showError(error, "");
    try {
      await submit(payload, form);
    } catch (failure) {
      showError(error, failure.message);
    } finally {
      saving = false;
      syncSave();
    }
  });
  return { form, hasEdits };
}

/** 将这次编译附带的包与引用展开显示，明确区分现场采样、部分采样和补读日志。 */
function compilerContextDetails(context) {
  const origins = { callback: "编译回调", "editor-log": "本次编辑器日志", "previous-editor-log": "上次编辑器日志" };
  const states = { captured: "已采集", partial: "部分采集", unavailable: "未取得", historical: "历史日志，未采集当时现场" };
  const panel = node("details");
  panel.append(node("summary", "编译现场"));
  panel.append(fields([
    ["错误来源", origins[context.origin]],
    ["包锁定记录", states[context.lock.status]],
    ["程序集引用", states[context.assembly.status]],
  ]));
  if (context.error_redacted) panel.append(node("p", "错误正文已脱敏。"));
  if (context.error_truncated) panel.append(node("p", "错误正文已截断。"));
  if (context.lock.packages.length) {
    const list = node("ul");
    for (const pkg of context.lock.packages) {
      const item = node("li", `${pkg.name}（${pkg.source}） · 锁定版本 ${pkg.version === "unknown" ? "未知" : pkg.version}`);
      if (pkg.registered_version) item.append(` · Unity 实际注册版本 ${pkg.registered_version}`);
      if (pkg.depth !== undefined) item.append(` · 依赖深度 ${pkg.depth}`);
      if (pkg.hash) item.append(` · 提交 ${pkg.hash}`);
      const dependencies = Object.entries(pkg.dependencies || {});
      if (dependencies.length) {
        item.append(node("p", "直接依赖：" + dependencies.map(([name, version]) => `${name}@${version}`).join("、")));
      }
      list.append(item);
    }
    panel.append(node("h4", "相关包"), list);
  }
  if (context.assembly.name) panel.append(node("p", `出错程序集：${context.assembly.name}`));
  if (context.assembly.references.length) panel.append(node("p", "引用：" + context.assembly.references.join("、")));
  return panel;
}

/** 展示单次发生的包版本和已上报的诊断，方便复制错误内容。 */
function occurrence(item) {
  const box = node("section", null, "occurrence");
  const report = item.data;
  const title = node("h3", item.name);
  const packageInfo = issuePackage(item.package);
  if (packageInfo) title.append(" · ", packageInfo);
  box.append(title, node("p", stamp(item.observed_at), "muted"));
  const details = [["预期", report.expected], ["触发步骤", report.steps],
    ["绕行", report.workaround], ["来源", report.source]];
  if (report.compiler_context) {
    const context = report.compiler_context;
    let scope = "日志中的编译错误";
    if (context.origin === "callback") {
      scope = context.first_in_round === false ? "该程序集回调的首条错误，未观测到整轮开始" : "本轮编译的首条错误";
    }
    box.append(node("p", "本条错误"), node("pre", item.error_log?.text || `${report.summary}\n${report.actual}`, "issue-error-log"),
      node("p", scope), node("pre", context.error, "issue-error-log"), compilerContextDetails(context));
  } else if (item.error_log) {
    box.append(node("p", "错误日志"), node("pre", item.error_log.text, "issue-error-log"));
  } else {
    box.append(node("p", report.summary));
    details.splice(1, 0, ["实际", report.actual]);
  }
  box.append(fields(details));
  const evidence = report.evidence.filter((entry) => entry.source !== item.error_log?.source);
  if (evidence.length) {
    const list = node("ul");
    for (const entry of evidence) list.append(node("li", `${entry.source} · ${entry.detail}`));
    box.append(list);
  }
  return box;
}

/** 打开问题详情和快速处理，详情成功显示后返回查阅结果。 */
async function openIssue(id) {
  const loading = node("p", "正在读取问题…", "empty");
  const options = { closeOnBackdrop: true };
  const path = `/api/maintainer/issues/${id}`;
  openDialog(`#${id}`, [loading], options);
  try {
    const result = await request(path);
    if (!loading.isConnected || !byId("details").open) return;
    const issue = result.issue;
    const editor = issue.duplicate_of ? null : issueForm(issue, result.assignees, async (changes, form) => {
      await request(path, { ...changes, revision: issue.revision });
      refresh(true);
      if (form.isConnected && byId("details").open) openIssue(issue.id);
    });
    const management = editor?.form || button(`打开合并目标 #${issue.duplicate_of}`, () => openIssue(issue.duplicate_of));
    const history = result.history.length ? [table(["时间", "维护者", "状态", "处理记录"], result.history.map((entry) =>
      [stamp(entry.created_at), entry.actor, statusPill(statusNames[entry.status], entry.status === "closed"),
        node("span", entry.note, "issue-note")]))] : [];
    openDialog(`#${id}  ${issue.title}`, [
      fields([["所属包 / 版本", issueVersion(issue)], ["模块", issue.area], ["首次发现", stamp(issue.first_seen)],
        [issue.recurred ? "处理后最近发生" : "最近发生", preciseStamp(issue.last_seen)]]),
      panel("快速处理", management, ...history),
      panel("发生记录", ...(result.occurrences.length ? result.occurrences.map(occurrence)
        : [node("p", "暂无发生记录", "empty")])),
      deleteAction(path, `确定删除问题 #${id}「${issue.title}」吗？发生记录和处理记录会一并删除。此操作不可撤销。`),
    ], { ...options, hasEdits: editor?.hasEdits });
    return true;
  } catch (failure) {
    if (loading.isConnected && byId("details").open) {
      openDialog("读取问题失败", [node("p", failure.message, "error")], options);
    }
  }
}

// 按下和点击都落在遮罩上时关闭，避免拖选弹窗内文本时误关。
let pointerDownOnBackdrop = false;
const detailDialog = byId("details");
byId("detail-close").addEventListener("click", closeDialog);
detailDialog.addEventListener("scroll", () => projectLive?.updateSection(), { passive: true });
detailDialog.addEventListener("cancel", (event) => {
  event.preventDefault();
  closeDialog();
});
detailDialog.addEventListener("close", () => {
  if (!detailDialog.open) {
    projectLive = null;
    dialogHasEdits = null;
    byId("detail-nav").replaceChildren();
    byId("detail-body").replaceChildren();
    byId("detail-title").textContent = "";
    if (unreadListNeedsPaint) {
      unreadListNeedsPaint = false;
      refreshUnreadList(view);
    }
  }
});
detailDialog.addEventListener("pointerdown", (event) => {
  pointerDownOnBackdrop = event.isPrimary && event.button === 0 && isDialogBackdrop(event);
});
detailDialog.addEventListener("click", (event) => {
  if (pointerDownOnBackdrop && isDialogBackdrop(event)) closeDialog();
  pointerDownOnBackdrop = false;
});

/** 打开栏目时固定使用记录的接收上限，加载期间的新上报继续提醒。 */
function openView(next, detail = "") {
  visibleUsageGroups?.disconnect();
  if (view === "disk") {
    disk.previewing = false;
    if (byId("details").open) byId("details").close();
  }
  showError(byId("page-error"), "");
  view = next;
  workbenchDetail = detail;
  paintLists = paintUnreadList = null;
  pageHeading();
  byId("page-actions").replaceChildren();
  byId("content").replaceChildren(node("p", "正在读取…", "empty"));
  window.scrollTo(0, 0);
  void refresh(true, next === "usage" ? data?.activity.latest : 0);
}

byId("nav").addEventListener("click", (event) => {
  const next = event.target.closest("button")?.dataset.view;
  if (next && titles[next]) openView(next);
});

window.addEventListener("storage", (event) => {
  if (!session || !unreadSections.some((section) => event.key === readKey(section))) return;
  const section = view === "analysis" ? "usage" : view;
  const previous = unreadRows[section];
  updateUnread();
  if (unreadOnly.has(view) && event.key === readKey(section) &&
      (section === "usage" || [...previous.keys()].some((key) => !unreadRows[section].has(key)))) refreshUnreadList(section);
});

byId("login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const submit = form.querySelector("button");
  submit.disabled = true;
  showError(byId("login-error"), "");
  try {
    const user = await request("/api/session", Object.fromEntries(new FormData(form)));
    form.reset();
    setSession(user);
    await refresh(true);
  } catch (error) {
    showError(byId("login-error"), error.message);
  } finally {
    form.elements.password.value = "";
    submit.disabled = false;
  }
});

byId("logout").addEventListener("click", async () => {
  try {
    await request("/api/session/logout", {});
    setSession(null);
  } catch (error) {
    if (session) showError(byId("page-error"), error.message);
  }
});

request("/api/session").then((user) => {
  setSession(user);
  return refresh(true);
}).catch(() => setSession(null));
setInterval(() => refresh(), 15000);
