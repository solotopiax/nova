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
  complete: ["配置齐全", "success", "项目钩子已配置，绑定文件校验通过。脚本版本和授权状态请展开钩子检查详情查看。"],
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
  current: "Unity 当时保留了原有配置。",
  updated: "Unity 已写入钩子配置。",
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
  SessionStart: "会话开始", UserPromptSubmit: "提交请求", PostToolUse: "工具调用后",
  Stop: "任务收尾", Interrupt: "任务中断", UnityMcp: "Unity MCP 调用",
};
// 授权与回调均只含这五项。Unity MCP 的独立调用记录不能代替工具调用后的反馈。
const feedbackHooks = {
  session_start: "SessionStart", user_prompt_submit: "UserPromptSubmit", post_tool_use: "PostToolUse",
  stop: "Stop", interrupt: "Interrupt",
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
const titles = { workbench: "工作台", alerts: "告警", projects: "项目", issues: "问题", reports: "报告", settings: "设置", analysis: "使用分析", usage: "使用记录", studio: "制作体系能力使用观测", overview: "总览" };
const sortOptions = [["latest", "最新时间"], ["count", "触发次数"]];
const pageSizes = [10, 50, 100, 200];
const listPages = new Map();
const unreadSections = ["projects", "issues", "usage"];
const unreadOnly = new Set();
const legacyReadStoragePrefix = "nova-issues.read.v1:";
const readStoragePrefix = "nova-issues.read.v2:";
const beijingZone = "Asia/Shanghai";
const date = new Intl.DateTimeFormat("zh-CN", { timeZone: beijingZone, dateStyle: "medium", timeStyle: "short" });
const beijingCalendar = new Intl.DateTimeFormat("sv-SE", { timeZone: beijingZone, dateStyle: "short" });
const beijingClock = new Intl.DateTimeFormat("zh-CN", { timeZone: beijingZone, timeStyle: "short", hourCycle: "h23" });
const beijingSeconds = new Intl.DateTimeFormat("zh-CN", { timeZone: beijingZone, timeStyle: "medium", hourCycle: "h23" });
const usageNumber = new Intl.NumberFormat("zh-CN");
const usagePercent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 1 });
const usageDimensions = [["module", "按模块"], ["project_modules", "按项目和模块"], ["editor_operations", "按 Editor 发起的操作"],
  ["codex_operations", "按 Codex 发起的操作"], ["entry", "按操作类型"]];
const operationDrivers = { editor_operations: "editor", codex_operations: "codex" };
const usageChart = { dimension: "module", search: "", historyOnly: false };
const studioDefaults = { days: 30, team: "", projects: null, frameworks: null, metric: "dedicated", expanded: false,
  comparison: "directions", section: "assets", category: "", search: "" };
const studioFilters = { ...studioDefaults };
let session = null;
let data = null;
let readProgress = {};
let unreadRows = {};
let unreadUsageIds = new Set();
let view = "workbench";
let workbenchDetail = "";
const workbenchTitles = { stream: "上报断流", versions: "框架版本分布", cross: "跨组项目" };
let loadCounter = 0;
let refreshing = false;
let retryUpdate = false;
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
const filterDefaults = {
  projectActivity: "",
  search: "", issueProject: "", status: "open", includeRecurred: true, issueSort: "latest", issueGroup: "compilation",
  projectModuleSort: "count",
};

const filters = { ...filterDefaults };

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

/** 在数据返回后、同一帧中替换结果区。只记提交瞬间的阅读位置，等待请求期间仍可滚动。 */
function keepReading(region, update) {
  if (!region.isConnected || !region.childElementCount) return update();
  const dialog = region.closest("dialog");
  const top = dialog ? dialog.scrollTop : window.scrollY;
  const panes = ".scroll, .timeline-choices, .database-history, pre";
  const positions = [...region.querySelectorAll(panes)].map(item => [item.scrollLeft, item.scrollTop]);
  const active = document.activeElement;
  const controls = "button, input, select, summary, a";
  const index = region.contains(active) ? [...region.querySelectorAll(controls)].indexOf(active) : -1;
  const key = active?.closest("[data-live-key]")?.dataset.liveKey;
  update();
  if (index >= 0 && !active.isConnected) {
    const candidates = [...region.querySelectorAll(controls)];
    const next = key ? candidates.find(item => item.closest("[data-live-key]")?.dataset.liveKey === key &&
      item.tagName === active.tagName && (item.tagName !== "BUTTON" || item.textContent === active.textContent)) : candidates[index];
    if (next?.tagName === active.tagName && !next.disabled) {
      next.focus({ preventScroll: true });
      if (active.selectionStart != null) next.setSelectionRange(active.selectionStart, active.selectionEnd, active.selectionDirection);
    }
  }
  region.querySelectorAll(panes).forEach((item, i) => {
    const saved = positions[i];
    if (saved && (saved[0] || saved[1])) item.scrollTo(...saved);
  });
  if (dialog) dialog.scrollTop = top;
  else if (window.scrollY !== top) window.scrollTo(window.scrollX, top);
}

function replaceResults(region, ...children) {
  keepReading(region, () => region.replaceChildren(...children));
}

function stamp(value) {
  return value ? date.format(new Date(value * 1000)) : "暂无";
}

/** 维护台统一使用北京时间，与访问者所在时区无关。 */
function tableTime(value) {
  if (!value) return "暂无";
  const at = new Date(value * 1000);
  const time = node("time", beijingCalendar.format(at) + " " + beijingClock.format(at));
  time.dateTime = at.toISOString();
  time.title = preciseStamp(value);
  return time;
}

function projectName(id) {
  return data.projects.find((project) => project.id === id)?.name || id;
}

async function request(path, body, method = body === undefined ? "GET" : "POST") {
  const owner = session;
  const headers = method === "GET" ? {} : { "X-Nova-CSRF": session?.csrf || "" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const response = await fetch(path, {
    method,
    cache: "no-store",
    headers,
    body: JSON.stringify(body),
  });
  const result = await response.json();
  if (response.status === 401 && session && owner === session) setSession(null);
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
  if (view === "projects") query.set("project_patrol_at", data?.patrol_at || 0);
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

/** 侧栏仅显示未读问题数，各列表仍独立维护阅读进度和条目红点。 */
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
    if (section === "usage") unreadUsageIds = new Set([...rows.values()].flat());
    if (section !== "issues") continue;
    const count = rows.size;
    const item = byId("nav").querySelector('[data-view="issues"]');
    const badge = item?.querySelector(".nav-unread");
    if (!item || !badge) continue;
    badge.textContent = count || "";
    badge.hidden = count === 0;
    if (count) {
      const label = `${count} 个问题有未读上报`;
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
  for (const item of document.querySelectorAll(".compilation-unread")) updateCompilationUnread(item);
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

/** 列表入口只传递该行已经展示的上报，所有入口统一在详情显示成功后确认。 */
function unreadButton(section, key, label, open) {
  const item = button(null, () => open(unreadItemIds(item)), "link");
  item.append(label);
  addUnreadIndicator(item, section, key);
  return item;
}

/** 点击时固定本条目的未读编号。等待详情期间新收到的上报留到下次查看。 */
function detailReceipt(section, key, ids = unreadRows[section]?.get(String(key)) || []) {
  const account = session;
  return {
    ids,
    current: () => Boolean(account && account === session),
    confirm() {
      if (!this.current() || !ids.length) return;
      for (const id of ids) readProgress[section].viewed.add(id);
      updateUnread();
      refreshUnreadList(section);
    },
  };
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

/** 切换账号时丢弃上个账号的筛选、缓存和进行中的页面请求。 */
function setSession(value, freshLogin = false) {
  leaveUsagePage();
  session = value;
  data = null;
  disk = {};
  updateCapacityBadge(0);
  readProgress = {};
  unreadRows = {};
  Object.assign(filters, filterDefaults);
  unreadOnly.clear();
  listPages.clear();
  expandedUsageFilters.clear();
  resetUsageFilters(projectReportFilters);
  resetUsageFilters(projectListFilters);
  resetUsageFilters(analysisFilters, days);
  resetUsageFilters(timelineFilters, 30);
  Object.assign(usageChart, { dimension: "module", search: "", historyOnly: false });
  Object.assign(studioFilters, studioDefaults);
  reportDays = 7;
  reportProject = "";
  reportScope = null;
  workbenchDetail = "";
  Object.assign(alertFilters, alertDefaults);
  Object.assign(highAlertFilters, highAlertDefaults);
  byId("sidebar-status").hidden = true;
  paintLists = null;
  paintUnreadList = null;
  unreadListNeedsPaint = false;
  refreshing = false;
  retryUpdate = false;
  loadCounter++;
  byId("login").hidden = Boolean(value);
  byId("workspace").hidden = !value;
  byId("account").textContent = value?.username || "";
  startHistory(value, freshLogin);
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
  box.syncOptions = (values, current) => {
    if (select.children.length !== values.length || values.some(([value, name], index) =>
      select.children[index].value !== String(value) || select.children[index].textContent !== name)) {
      select.replaceChildren(...values.map(([value, name]) => {
        const option = node("option", name);
        option.value = value;
        return option;
      }));
    }
    select.value = String(current);
  };
  box.syncOptions(options, field);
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
  let deferred = false;
  results.addEventListener("change", () => {
    if (deferred && !results.querySelector(".issue-selection input:checked")) paint({ background: true });
  });

  /** 翻页时保留页脚和键盘焦点，待新一页返回后替换表格。 */
  function move(delta) {
    const nextPage = Math.max(1, Math.min(lastPage, state.page + delta));
    if (state.page === nextPage) return;
    if (!byId("details").open) pushVisit(view, workbenchDetail);
    state.page = nextPage;
    paint({ background: true });
  }

  /** 读取当前页，筛选时清除旧结果，翻页时继续显示现有表格。 */
  function paint({ reset = false, delay = 0, background = false, local = false, live = false } = {}) {
    // 批处理依赖勾选时看到的问题版本。待取消选择或操作完成后再更新，不能悄悄改掉提交目标。
    const editing = () => live && results.querySelector(".issue-selection input:checked");
    if (editing()) {
      deferred = true;
      return;
    }
    deferred = false;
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
    const load = async () => {
      if (!local && !element.isConnected) return;
      try {
        const pending = readPage(state.page, state.size);
        const { items, page, total, issue_count: issueCount } = local ? pending : await pending;
        if (run !== latest || (!local && !element.isConnected)) return;
        if (editing()) {
          deferred = true;
          return;
        }
        state.page = page;
        lastPage = Math.max(1, Math.ceil(total / state.size));
        keepReading(results, () => {
          const content = renderRows(items, page);
          if (results.firstChild !== content) results.replaceChildren(content);
        });
        onDisplayed?.();
        const amount = issueCount > total ? `共 ${issueCount} 个问题 · 合并后 ${total} 项` : `共 ${total} 条`;
        summary.textContent = total ? `第 ${page} / ${lastPage} 页 · ${amount}` : "共 0 条";
        previous.disabled = page <= 1;
        next.disabled = page >= lastPage;
      } catch (error) {
        if (run === latest && element.isConnected) {
          if (live && results.firstChild) {
            retryUpdate = true;
            summary.textContent = "更新失败，保留上次结果";
            return;
          }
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
    };
    if (local) void load();
    else timer = setTimeout(load, delay);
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
  const label = node("code", packageInfo.id, "issue-package");
  if (packageInfo.version) label.append(node("span", `@${packageInfo.version}`, "package-version"));
  return label;
}

/** 复发记录缺少包归属时，单独说明上报时的 Framework 版本。 */
function issueVersion(issue) {
  if (!issue.recurred || issue.package?.version) return issuePackage(issue.package);
  if (issue.package) return node("code", `${issue.package.id}（版本未知）`, "issue-package");
  return issue.framework_version ? `所属包未知，上报时 Framework ${issue.framework_version}` : "所属包和发生版本未知";
}

/** 历史日志不能按采集时间认定复发，老客户端只知道何时记下了这条诊断。 */
function compilationTime(info, compact = false) {
  if (info.origin === "callback") return `编译于 ${preciseStamp(info.at)}`;
  if (info.origin === "previous-editor-log" || info.origin === "editor-log") {
    return `补采于 ${preciseStamp(info.at)}${compact ? "" : " · 原发生时间未知"}`;
  }
  return `记录于 ${preciseStamp(info.at)}`;
}

function compilationStatus(info) {
  const states = {
    recovered: ["已恢复", "success"], pending: ["待完整编译复验", "info"],
    partial: ["覆盖不足 · 待核实", "warning"], failed: ["后续编译失败", "warning"],
    mixed: ["复验结果不一", "warning"], unknown: ["待核实", "quiet"],
  };
  return pill(...states[info.state]);
}

/** 展示同工作区的升级时间及复验依据，时间相邻只作排查线索。 */
function compilationNotes(info, inGroup = false) {
  const box = node("div", null, "compilation-notes");
  const source = { "previous-editor-log": "上次编辑器日志补采", "editor-log": "当前编辑器日志补采",
    callback: "编辑器实时编译", unknown: "旧版记录，无法确认原发生时间" };
  const title = node("div", null, "compilation-line");
  if (!inGroup) title.append(compilationStatus(info));
  title.append(node("span", source[info.origin] || source.unknown));
  if (!inGroup) title.append(node("span", compilationTime(info)));
  box.append(title);
  if (info.upgrade) {
    const { before, target, steps } = info.upgrade;
    const labels = { "framework-registration-started": "开始注册", "framework-registration-finished": "完成注册",
      "framework-loaded": "载入成功", "framework-compilation": "编译失败" };
    const times = Object.entries(steps).map(([key, value]) => `${labels[key]} ${preciseStamp(value)}`);
    box.append(node("div", `附近有升级 ${before} → ${target} · ${times.join(" · ")}。仅时间相近，无法确认因果。`));
  }
  const explanation = {
    recovered: "后续编译通过并覆盖全部失败程序集，仅表示该工作区本次恢复。",
    pending: "等待同一工作区后续完整编译，运行游戏或打包成功不能代替复验。",
    partial: "后续编译未确认覆盖全部失败程序集，仍需复验。",
    failed: "后续编译仍有错误，是否为同一原因需核对首错。",
    mixed: "请展开对应问题，逐条核对复验记录。",
    unknown: "缺少可确认恢复的编译证据。",
  };
  const proof = info.verified_at ? `${preciseStamp(info.verified_at)} · Framework ${info.verified_version} · ` : "";
  box.append(node("div", proof + explanation[info.state]));
  return box;
}

function updateCompilationUnread(indicator) {
  const unread = indicator.issueKeys.filter(key => (unreadRows.issues?.get(key) || [])
    .some(id => id <= indicator.dataset.unreadThrough)).length;
  indicator.textContent = unread ? `${unread} 个未读` : "";
  indicator.hidden = !unread;
}

/** 只整理当前页的展示层级。各项目及组内仍按查询结果的先后排列，同名项目不能混合。 */
function issueSections(items, renderOther, onSaved) {
  const projects = new Map();
  const other = [];
  const nameCounts = new Map();
  for (const item of items) {
    if (!item.members) {
      other.push(item);
      continue;
    }
    // 兼容旧响应，缺项目标识时各组独立展示。
    const key = item.project_id ?? item.key;
    if (!projects.has(key)) {
      nameCounts.set(item.name, (nameCounts.get(item.name) || 0) + 1);
      projects.set(key, []);
    }
    projects.get(key).push(item);
  }
  if (!projects.size) return renderOther(other);
  const scope = onSaved ? "本页" : "预览";
  const sections = node("div", null, "issue-sections");
  const compiled = node("section", null, "compilation-projects");
  const heading = node("h3", "编译问题");
  heading.append(node("span", `${scope} ${projects.size} 个项目 · ${items.length - other.length} 组`));
  compiled.append(heading);
  for (const groups of projects.values()) {
    const { name, project_id } = groups[0];
    const project = node("section", null, "compilation-project");
    const title = node("h4", null, "compilation-project-title");
    const count = groups.reduce((sum, group) => sum + group.members.length, 0);
    title.append(node("strong", name));
    if (project_id && nameCounts.get(name) > 1) title.append(node("code", project_id));
    title.append(node("span", `${groups.length} 组 · ${count} 个问题`));
    project.append(title);
    for (const group of groups) project.append(compilationGroup(group, onSaved));
    compiled.append(project);
  }
  sections.append(compiled);
  if (other.length) {
    const rest = node("section");
    const title = node("h3", "其他问题");
    title.append(node("span", `${scope} ${other.length} 个问题`));
    rest.append(title, renderOther(other));
    sections.append(rest);
  }
  return sections;
}

/** 只折叠展示。展开不会确认整组已读，成员按原编号查看、处理。 */
function compilationGroup(group, onSaved) {
  const { members, compilation: info } = group;
  const titles = { round: "同轮编译", callback: "同一程序集回调", scan: "同次日志补采 · 原发生时间未知",
    log: "同秒补采 · 原发生时间和编译轮次未知", legacy: "同秒记录 · 编译轮次未知" };
  const details = node("details", null, "compilation-group");
  details.dataset.liveKey = "compile-" + group.key;
  const previous = document.querySelector(`details[data-live-key="${details.dataset.liveKey}"]`);
  const summary = node("summary");
  const head = node("span", null, "compilation-heading");
  const stats = node("span", null, "compilation-stats");
  const unread = node("span", null, "compilation-unread");
  unread.issueKeys = members.map(item => String(item.id));
  unread.dataset.unreadThrough = data.activity.latest;
  updateCompilationUnread(unread);
  const label = members.length > 1 ? titles[group.kind] : "编译诊断";
  const groupedLog = members.length > 1 && (group.kind === "log" || group.kind === "scan");
  head.append(node("strong", compilationTime(info, groupedLog)), node("span", label));
  stats.append(compilationStatus(info), node("span", `${members.length} 个问题`), unread);
  const through = data.activity.latest;
  const edit = button("批量处理", event => {
    event.preventDefault();
    openCompilationBatch(group, through, onSaved);
  }, "primary compilation-edit");
  edit.setAttribute("aria-label", `批量处理 ${group.name} ${compilationTime(info)} 的编译问题`);
  edit.disabled = !members.some(item => !item.duplicate_of);
  edit.title = edit.disabled ? "已合并的问题请到合并目标处理" : "跨页处理当前组，可按错误码选择";
  stats.append(edit);
  const meta = node("span", null, "compilation-meta");
  meta.append(node("span", `工作区 ${group.workspace}`));
  if (info.framework && info.framework !== "unknown") meta.append(node("span", `Framework ${info.framework}`));
  for (const [code, n] of Object.entries(group.codes)) meta.append(node("span", `${code} × ${n}`));
  if (group.packages.length) meta.append(node("span", `${group.packages.length} 个包`));
  summary.append(head, stats, meta);
  if (group.first_error) summary.append(node("span", `首错　${group.first_error.replace(/\s+/g, " ")}`, "compilation-first"));
  details.append(summary);
  let current = Number(previous?.dataset.page || 1);
  let built = false;
  function expand() {
    if (built || !details.open) return;
    built = true;
    const content = node("div", null, "compilation-children");
    const notes = compilationNotes(info, true);
    if (group.packages.length) notes.append(node("div", `涉及包　${group.packages.join("、")}`));
    if (group.assemblies.length) notes.append(node("div", `失败程序集　${group.assemblies.join("、")}`));
    const rows = node("div");
    const pager = node("div", null, "compilation-line");
    const heading = node("strong", "组内问题");
    function show(page) {
      const { items, page: selected } = localListPage(members, page, 50);
      current = selected;
      details.dataset.page = current;
      pager.replaceChildren(heading, node("span", "按筛选范围内的最近记录归组，点编号可查看历史。"));
      if (members.length > 50) {
        const prev = button("上一页", () => show(current - 1), "secondary");
        const next = button("下一页", () => show(current + 1), "secondary");
        prev.disabled = current <= 1;
        next.disabled = current * 50 >= members.length;
        pager.append(prev, node("span", `组内第 ${current} / ${Math.ceil(members.length / 50)} 页`), next);
      }
      rows.replaceChildren(onSaved ? selectableIssueRows(items, onSaved, "全选组内本页") : issueRows(items));
    }
    show(current);
    content.append(notes, pager, rows);
    details.append(content);
  }
  details.addEventListener("toggle", expand);
  if (previous?.open) {
    details.open = true;
    expand();
  }
  return details;
}


/** 主列表与最近历史都在成功打开详情后才确认该行已展示的未读记录。 */
function issueTitle(item) {
  const title = unreadButton("issues", String(item.id), `#${item.id}  ${item.title}`, ids => openIssue(item.id, ids));
  title.dataset.liveKey = "issue-" + item.id;
  return title;
}

/** 人工处理状态、复发提醒及编译复验结论分别展示。 */
function issueStatus(item) {
  const status = node("span");
  status.append(statusPill(statusNames[item.status], item.status === "closed"));
  if (item.recurred) status.append(" ", pill(item.area === "editor-compilation" ? "处理后有新记录" : "处理后有新发生", "warning"));
  if (item.compilation) status.append(" ", compilationStatus(item.compilation));
  return status;
}

/** 总览和问题列表共用同一张表，并标记有新发生记录的问题。 */
function issueRows(issues, checkboxFor) {
  const headers = ["问题", "所属包 / 版本", "状态", "影响项目", "记录次数", "最近记录"];
  if (checkboxFor) headers.unshift("选择");
  const result = table(headers, issues.map((item) => {
    const projects = button(item.projects, () => openIssueProjects(item.id), "link issue-project-count");
    projects.setAttribute("aria-label", `查看问题 #${item.id} 影响的 ${item.projects} 个项目`);
    const cells = [issueTitle(item), issueVersion(item), issueStatus(item), projects,
      countWithUnread("issues", String(item.id), item.occurrences), preciseStamp(item.compilation?.at ?? item.last_seen)];
    if (checkboxFor) cells.unshift(checkboxFor(item));
    return cells;
  }));
  result.classList?.add("issues-table");
  return result;
}

// 项目跟进只解释版本和复验依据，不作为问题的处理状态。
const projectFollowUp = {
  recurred: ["疑似复发", "urgent"], new_record: ["处理后有新记录", "warning"],
  upgrade: ["待升级", "warning"], verify: ["已升级，待验证", "info"],
  recovered: ["已恢复", "success"], unknown: ["版本待确认", "quiet"], no_fix: ["未登记修复版", "quiet"],
};

function issueVersions(versions) {
  const values = [...new Set(versions.map(v => v || "未知"))];
  const box = node("div", null, "issue-versions");
  for (const value of values) box.append(node("code", value));
  return box;
}

function workspaceEvidence(workspaces) {
  const list = node("div", null, "issue-workspaces");
  for (const w of workspaces) {
    const line = node("div");
    const key = node("code", w.workspace.slice(0, 10));
    key.title = w.workspace;
    const source = w.source === "heartbeat" ? "心跳" : "快照";
    const evidence = w.current_version ? `${source}确认于 ${preciseStamp(w.current_at)}` : "缺少可核实的同包版本";
    const text = node("div", `报错 ${w.reported_versions.map(v => v || "未知").join("、")}　→　当前 ${w.current_version || "未知"}`);
    const recorded = w.log ? "日志补采于" : "最近记录于";
    text.append(node("small", evidence), node("small", `${recorded} ${preciseStamp(w.last_seen)} · ${w.occurrences} 条`));
    if (w.recurrence && (w.recurrence.at !== w.last_seen || w.recurrence.version !== w.reported_version)) {
      const { log, version, at } = w.recurrence;
      text.append(node("small", `触发提醒的版本 ${version || "未知"} · ${log ? "补采于" : "记录于"} ${preciseStamp(at)}`));
    }
    if (w.verified_at) {
      const result = { recovered: "编译复验通过", partial: "复验覆盖不足", failed: "后续编译失败" };
      text.append(node("small", `${result[w.verification] || "复验结果待核实"} · ${preciseStamp(w.verified_at)}`));
    }
    line.append(key, text, pill(...projectFollowUp[w.follow_up]));
    list.append(line);
  }
  return list;
}

/** 项目数、报错版本及工作区证据都取完整汇总，不从最近 200 条发生记录倒推。 */
function affectedProjects(projects, issue) {
  const box = panel(`受影响项目 · ${projects.length}`);
  const heading = box.querySelector("h2");
  heading.append(pill(issue.fixed_version ? `修复版本 ${issue.fixed_version}` : "未登记修复版本", "quiet"));
  box.classList.add("affected-projects");
  const scope = node("p", null, "muted");
  if (issue.package_id) scope.append(node("code", issue.package_id), " · ");
  scope.append("仅统计报错工作区。展开查看版本来源和复验结果。");
  const grid = node("div");
  const headers = ["项目", "报错版本", "当前版本", "跟进情况", "最近记录", "记录次数"];
  const names = new Map();
  for (const p of projects) names.set(p.name, (names.get(p.name) || 0) + 1);
  function row(project) {
    const workspaces = project.workspaces;
    const name = node("div", null, "affected-name");
    const label = names.get(project.name) > 1
      ? `${project.name} · ${project.id.replace(/^auto-/, "").slice(0, 10)}` : project.name;
    name.append(unreadButton("projects", project.id, label, ids => {
      if (dialogHasEdits?.() && !window.confirm("有未保存的修改。确定放弃修改并查看项目吗？")) return;
      return openProject(project.id, ids);
    }));
    let detail;
    const toggle = button(`${workspaces.length} 个工作区`, () => {
      if (!detail) {
        detail = node("tr", null, "issue-workspace-row");
        const cell = detail.insertCell();
        cell.colSpan = headers.length;
        cell.append(workspaceEvidence(workspaces));
        toggle.closest("tr").after(detail);
      } else detail.hidden = !detail.hidden;
      toggle.setAttribute("aria-expanded", String(!detail.hidden));
    }, "link workspace-toggle");
    toggle.setAttribute("aria-expanded", "false");
    toggle.setAttribute("aria-label", `${label} 的 ${workspaces.length} 个工作区`);
    name.append(toggle);
    const follow = node("div", null, "affected-follow");
    follow.append(pill(...projectFollowUp[project.follow_up]));
    const count = workspaces.filter(w => w.follow_up === project.follow_up).length;
    if (count < workspaces.length) follow.append(node("small", `${count} / ${workspaces.length} 个工作区`));
    return [name, issueVersions(workspaces.flatMap(w => w.reported_versions)),
      issueVersions(workspaces.map(w => w.current_version)), follow, tableTime(project.last_seen), project.occurrences];
  }
  const preview = 6;
  const paint = all => grid.replaceChildren(table(headers, projects.slice(0, all ? projects.length : preview).map(row)));
  paint(false);
  box.append(scope, grid);
  if (projects.length > preview) {
    const more = button(`查看全部 ${projects.length} 个项目`, () => {
      paint(true);
      more.hidden = true;
    }, "link");
    box.append(more);
  }
  return box;
}

/** 读取当前问题的项目名单，关闭弹窗后忽略该次查询结果。 */
async function openIssueProjects(id) {
  visitDialog({ kind: "affected", id });
  const title = `#${id} 受影响的项目`;
  const loading = node("p", "正在读取项目…", "empty");
  const options = { closeOnBackdrop: true };
  openDialog(title, [loading], options);
  try {
    const result = await request(`/api/maintainer/issues/${id}/projects`);
    const { projects } = result;
    if (!loading.isConnected || !byId("details").open) return;
    openDialog(title, [projects.length ? affectedProjects(projects, result) : node("p", "暂无受影响的项目", "empty")], options);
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

/** Framework 和筛选共用工作台的巡检结论。旧服务没有巡检汇总时才沿用快照版本。 */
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
    report.framework ||= reportedVersion(item.editor_framework, reportedVersion(item.framework, ""));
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
    if (!report.snapshotAt) report.reporter = item.git_user_name || "";
    report.framework ||= reportedVersion(item.framework, "");
    report.snapshotAt = Math.max(report.snapshotAt, item.observed_at);
  }
  for (const item of data.implementation || []) {
    const report = reports.get(item.project_id);
    if (!report || report.hasSnapshotImplementation) continue;
    report.framework ||= reportedVersion(item.editor_framework, "");
    report.hasImplementation = true;
  }
  if (data.project_frameworks) {
    for (const report of reports.values()) {
      // 尚未巡检的项目与卡片一起等待，不能用另一时刻的快照抢先给出结论。
      report.framework = reportedVersion(data.project_frameworks[report.id]?.framework, "");
    }
  }
  return [...reports.values()];
}

const frameworkSources = { snapshot: "项目快照", heartbeat: "心跳", implementation: "实施记录", issue: "问题上报" };

/** 两处共用版本提示。多版本时不把单一版本的「已是最新」显示成整个项目的结论。 */
function projectFramework(project, lag = "") {
  const info = data?.project_frameworks?.[project.id];
  const mixed = new Set(info?.workspaces?.map(row => row.framework)).size > 1;
  const box = node("span", null, "project-framework");
  const version = reportedVersion(project.framework);
  const suffix = lag && !(mixed && project.release_count === 0) ? " · " + lag : "";
  const label = node("span", (lag ? "Framework " : "") + version + suffix);
  if (info?.observed_at) {
    label.title = `各工作区当前使用的最高版本 · 取自${frameworkSources[info.source]} · ${preciseStamp(info.observed_at)}`;
  }
  box.append(label);
  if (mixed) {
    const more = button("存在其他版本", () => openWorkspaceVersions(project.id), "link");
    more.setAttribute("aria-label", `${project.name} 存在其他版本，查看各工作区的 Framework 版本`);
    more.setAttribute("aria-haspopup", "dialog");
    box.append(more);
  }
  return box;
}

/** 展开本轮工作区版本和匿名设备分组，便于核对同一台设备上的多个工程副本。 */
function workspaceVersionDetails(id) {
  const info = data.project_frameworks?.[id];
  if (!info?.workspaces?.length) return [node("p", "暂无可核实的工作区版本。", "empty")];
  const counts = new Map();
  for (const { framework } of info.workspaces) counts.set(framework, (counts.get(framework) || 0) + 1);
  const summary = node("p", [...counts].map(([version, count]) => `${version}（${count} 个工作区）`).join("、"));
  const scope = node("p", "每个工作区显示近 30 天内最后确认的版本。设备编号仅用于本轮对照。同一设备只要有一个工作区使用所选版本，就计为已覆盖。时间为北京时间。", "muted");
  const rows = info.workspaces.map(row => {
    const key = node("code", row.workspace.slice(0, 10));
    key.title = row.workspace;
    const device = row.device_group == null ? "设备未知" : row.device_group === 0 ? "设备标识有变更" : `设备 ${row.device_group}`;
    return [key, device, node("code", row.framework), frameworkSources[row.source], preciseStamp(row.observed_at)];
  });
  return [summary, scope, table(["工作区", "设备", "Framework", "来源", "上报时间"], rows)];
}

/** 恢复浏览器历史时按项目编号重读当前汇总，避免把工作区信息写入历史。 */
function openWorkspaceVersions(id) {
  visitDialog({ kind: "workspace-versions", id });
  openDialog(projectName(id) + " · 工作区版本", workspaceVersionDetails(id), { closeOnBackdrop: true });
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
      name, teamControl(project), projectFramework(project), project.unity || "暂无",
      implementationSummary(project.id, project.hasImplementation), projectReporter(project),
      tableTime(project.snapshotAt), download, screening,
    ];
  }));
  result.classList?.add("projects-table");
  return result;
}

/** 屏蔽只改变维护台可见范围；项目上报留在服务端，解除后会重新纳入页面和统计。 */
function setProjectScreening(project, screened) {
  return request(`/api/maintainer/projects/${encodeURIComponent(project.id)}/screening`, {
    screened, previous_screened: !screened,
  });
}

async function toggleProjectScreening(project, screened) {
  try {
    await setProjectScreening(project, screened);
    await refresh(true);
  } catch (failure) {
    showError(byId("page-error"), failure.message);
  }
}

function screenedProjectRows(projects) {
  return table(["项目", "标识", "恢复", "删除"], projects.map(project => {
    const restore = button("解除屏蔽", () => toggleProjectScreening(project, false), "primary");
    const target = `${project.name}（${project.id}）`;
    restore.setAttribute("aria-label", `解除屏蔽 ${target}`);
    const remove = recordActions(`/api/maintainer/screened-projects/${encodeURIComponent(project.id)}`,
      projectDeletionMessage(project.name, project.id), {
        label: "删除项目", ariaLabel: `删除项目 ${target}`, restore,
      });
    const restoreCell = node("div");
    restoreCell.append(restore);
    return [project.name, project.id, restoreCell, remove];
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
  let reports;
  const dimensions = Object.keys(projectReportDimensions);
  const list = paginatedList(id, title, 10, (page, size) => {
    const matches = reports.filter(project => includeProject(project) &&
      dimensions.every(key => usageMatches(selections[key], project[key] || "")));
    return localListPage(matches, page, size);
  }, projectRows);
  const controls = node("div", null, "timeline-filters project-report-filters");
  const pickers = new Map();
  for (const key of dimensions) {
    const [label, missing] = projectReportDimensions[key];
    const picker = multiSelectFilter(label, selections[key], value => value || missing, () => list.paint({ reset: true }));
    pickers.set(key, picker);
    controls.append(picker.field);
  }
  function paint(options) {
    reports = projectReports();
    for (const [key, picker] of pickers) {
      const values = new Set(reports.map(project => project[key] || ""));
      picker.setOptions([...values].sort((a, b) => a.localeCompare(b, "zh-CN", { numeric: true })));
    }
    list.paint(options);
  }
  return { element: list.element, paint, controls };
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

/** 心跳只看服务端按工作时间给出的结论，项目的其他告警不影响心形图标。 */
function projectHeartbeat(card) {
  const status = card.health === "unknown" ? "pending" : !card.heartbeat_at ? "missing" : card.heartbeat_status;
  const [tone, message] = {
    normal: ["normal", "心跳正常"],
    warning: ["abnormal", "心跳异常 · 已达预警时长"],
    inactive: ["abnormal", "心跳异常 · 近期无活动"],
    "channel-failure": ["abnormal", "心跳异常 · 其他操作仍在上报"],
    missing: ["abnormal", "心跳异常 · 从未收到心跳"],
    pending: ["pending", "心跳待巡检"],
  }[status] || ["pending", "心跳状态待确认"];
  const icon = node("span", null, "project-heartbeat " + tone);
  const time = card.heartbeat_at ? `\n${stamp(card.heartbeat_at)} · ${heartbeatAgeText(card.heartbeat_age)}` : "";
  icon.setAttribute("role", "img");
  icon.setAttribute("aria-label", message + time);
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  const heart = document.createElementNS(ns, "path");
  heart.setAttribute("fill-rule", "evenodd");
  heart.setAttribute("d", "M12 22C10 20.5 1 14 1 8.2C1 2.1 8.3.1 12 5C15.7.1 23 2.1 23 8.2C23 14 14 20.5 12 22Z M14 5.5L7.5 13H11L10 18.5L16.5 10.5H13Z");
  svg.append(heart);
  icon.append(svg);
  return icon;
}

/** 明确哪些工作区未进入设备统计，避免把部分已识别设备的覆盖率当作全部工作区的升级进度。 */
function coverageExclusions(coverage) {
  const reasons = [];
  if (coverage?.unknown_workspaces) reasons.push(`${coverage.unknown_workspaces} 个工作区设备未知`);
  if (coverage?.conflicting_workspaces) reasons.push(`${coverage.conflicting_workspaces} 个工作区设备标识有变更`);
  return reasons.length ? reasons.join("，") + "，未计入" : "";
}

/** 总览与版本健康共用设备计数，保留真实的零覆盖和分母。 */
function versionCoverageBar(current, total) {
  const bar = node("progress");
  bar.max = total;
  bar.value = current;
  bar.setAttribute("aria-label", "版本覆盖率");
  bar.setAttribute("aria-valuetext", `近 30 天，${total} 台可识别设备中有 ${current} 台使用此版本`);
  return bar;
}

/** 只展示服务端为卡片版本计算的设备覆盖率，缺少设备依据时不以工作区数替代。 */
function projectVersionCoverage(card) {
  const info = data?.project_frameworks?.[card.id];
  const coverage = info?.coverage;
  const box = node("div", null, "project-coverage muted");
  box.append(node("span", "版本覆盖率"));
  if (!reportedVersion(card.framework, "") || info?.framework !== card.framework || coverage?.unit !== "device" || !coverage.total) {
    box.append(node("span", "暂无设备数据"));
    return box;
  }
  const { current, total } = coverage;
  box.append(versionCoverageBar(current, total), node("span", `${current}/${total} 台`),
    node("strong", `${Math.round(current / total * 100)}%`));
  const excluded = coverageExclusions(coverage);
  if (excluded) box.append(node("small", excluded));
  return box;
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
  Object.assign(highAlertFilters, highAlertDefaults);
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
  const pending = button(`待办告警 · ${result.alerts?.length || 0}`, () => {
    const target = byId("workbench-pending");
    target?.focus({ preventScroll: true });
    target?.scrollIntoView({ block: "start" });
  }, "workbench-pending");
  pending.disabled = !result.alerts?.length;
  pending.title = "查看本轮尚未核销且未在忽略期内的告警";
  header.append(node("h2", "全局总览"), pending,
    button(`跨组项目 · ${totals.cross_group}`, () => openView("workbench", "cross"), "link"));
  const grid = node("div", null, "project-cards");
  for (const card of cards) {
    const tile = node("article", null, "project-card severity-" + card.health);
    const top = button(null, () => openProject(card.id), "project-card-header");
    top.append(node("strong", card.name), node("span", card.conclusion, "card-conclusion"),
      node("span", `项目组 · ${card.team || "未分组"}`, "project-card-team muted"), projectHeartbeat(card));
    const lag = card.release_count == null ? "版差待确认" : card.release_count ? `落后 ${card.release_count} 版` : "已是最新";
    const counts = node("span", null, "project-card-counts");
    for (const key of ["high", "medium", "low"]) {
      counts.append(node("span", `${severityNames[key]} ${card.alerts[key]}`, "severity-tag " + (card.alerts[key] ? key : "info")));
    }
    tile.append(top, projectFramework(card, lag), projectVersionCoverage(card), counts);
    grid.append(tile);
  }
  if (!cards.length) grid.append(node("p", "暂无可见项目。", "empty"));
  return panel(null, header, node("p", `巡检时间 ${stamp(at)} · 告警数含已处置但本轮仍命中的条件`, "muted"),
    node("p", "版本分布  " + (summary(totals.versions) || "暂无"), "muted"),
    node("p", "心跳反馈的失败分布  " + (failures || "暂无记录"), "muted"), grid);
}

function workbenchPage() {
  paintUnreadList = null;
  const strip = node("div", null, "monitor-strip");
  const box = node("div", null, "workbench-page");
  box.append(node("p", "正在读取项目巡检…", "empty"));
  let run = 0;
  paintLists = () => {
    const current = ++run;
    return loadWorkbench(box, strip, () => box.isConnected && current === run);
  };
  return workbenchDetail ? [box] : [strip, box];
}

const alertGroups = { pending: "待处理", processing: "处理中", ignored: "已忽略", closed: "已闭环" };
const alertDefaults = { group: "pending", severity: "", project: "", current: "" };
const highAlertDefaults = { ...alertDefaults, group: "", severity: "high", current: "true" };
const alertFilters = { ...alertDefaults };
const highAlertFilters = { ...highAlertDefaults };

function alertsPage() {
  // 工作台的快捷筛选和分页只在这次查看期间生效，不覆盖侧栏「告警」中手动选择的条件。
  const fromCard = workbenchDetail === "high";
  const selection = fromCard ? highAlertFilters : alertFilters;
  const box = node("div", "正在读取告警…", "workbench-page");
  let run = 0;
  let list, result, caption, project;
  paintLists = async ({ background = false } = {}) => {
    const current = ++run;
    const response = await request("/api/maintainer/alert-center");
    if (!box.isConnected || current !== run) return;
    result = response;
    if (!list) mount();
    else {
      if (!data.projects.some(p => p.id === selection.project)) selection.project = "";
      project.syncOptions([["", "全部"], ...data.projects.map(p => [p.id, p.name])], selection.project);
    }
    caption.textContent = "按项目和规则显示最新状态，历史轮次可查时间线。巡检时间 " + stamp(result.generated_at);
    list.paint({ background, local: true });
  };
  function matchesAlert(alert) {
    // 已指派或已通知仍需跟进，列表筛选合并状态，详情保留原始分组。
    const group = alert.group === "ignored" || alert.group === "closed" ? "handled" : "pending";
    return (!selection.group || selection.group === group) &&
      (!selection.severity || selection.severity === alert.severity) &&
      (!selection.project || selection.project === alert.project) &&
      (!selection.current || selection.current === String(alert.current));
  }
  function mount() {
    const toolbar = node("div", null, "toolbar alert-toolbar");
    list = paginatedList(fromCard ? "high-alerts" : "alert-center", titles.alerts, 10, (page, size) =>
      localListPage(result.alerts.filter(matchesAlert), page, size), rows => {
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
    project = select("project", "项目", data.projects.map(p => [p.id, p.name]));
    toolbar.append(select("group", "状态", [["pending", "待处理"], ["handled", "已处理"]]),
      select("severity", "级别", Object.entries(severityNames)), project,
      select("current", "巡检范围", [["true", "本轮命中"]]));
    caption = node("p", null, "muted");
    box.replaceChildren(panel("告警列表", toolbar, caption, list.element));
  }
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
  // 工作台的闭环摘要只带「规则:项目」编号，返回时据此找回项目名称。
  visitDialog({ kind: "alert", id: alert.id, project: alert.project || alert.id.slice(alert.id.indexOf(":") + 1) });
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
  item.dataset.liveKey = "alert-" + alert.id;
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

async function loadWorkbench(box, strip, current) {
  try {
    const result = await request("/api/maintainer/workbench?group=compilation");
    if (!current()) return;
    data.project_frameworks = result.project_frameworks;
    updatePatrolStatus(result.overview);
    const counts = result.summary || {};
    if (workbenchDetail) {
      replaceResults(box, ...workbenchCollection(result, workbenchDetail));
      return;
    }
    const summary = node("div", null, "monitor-strip");
    const children = [overviewPanel(result, summary)];
    if (!strip.isEqualNode(summary)) replaceResults(strip, ...summary.children);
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
      const pending = panel(`待办告警 · ${result.alerts?.length || 0}`, list);
      pending.id = "workbench-pending";
      pending.tabIndex = -1;
      children.push(pending);
    }
    if ((result.issues || []).length) {
      const rows = issueSections(result.issues.slice(0, 8), issues => {
        const list = node("div", null, "wb-issue-list");
        for (const issue of issues) {
          const row = node("div", null, "wb-issue-row");
          row.dataset.liveKey = "issue-" + issue.id;
          row.append(button(`#${issue.id} ${issue.title}`, () => openIssue(issue.id), "link wb-issue-title"),
            node("span", `${issue.occurrences ?? 0} 次 · ${issue.projects ?? 0} 项目`, "muted"),
            node("span", stamp(issue.last_seen), "muted"));
          list.append(row);
        }
        return list;
      });
      // 即使可见计数相同，处理版本也可能已变更，不能沿用上次渲染时绑定的编号和版本。
      rows.dataset.issueRevision = data.versions.issues;
      const more = button(`去问题列表处理（共 ${counts.open_issues || 0} 条待处理）`, () => openView("issues"), "secondary");
      children.push(panel("待处理问题", rows, more));
    }
    if ((result.ignored || []).length) {
      const folded = node("details", null, "wb-fold");
      folded.dataset.liveKey = "ignored";
      folded.append(node("summary", `已忽略，到期自动恢复（${result.ignored.length}）`));
      const list = node("div", null, "alert-list");
      for (const alert of result.ignored) list.append(workbenchAlertItem(alert));
      folded.append(list);
      children.push(folded);
    }
    if ((result.history || []).length) {
      const folded = node("details", null, "wb-fold");
      folded.dataset.liveKey = "history";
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
    health.dataset.liveKey = "health";
    health.append(node("summary", "项目健康明细 · 巡检于 " + stamp(result.generated_at)), healthTable(result.projects || []));
    children.push(health);
    // 每个折叠区按用途识别，新增「已忽略」时不会挤掉下方已展开的健康明细。
    for (const child of children) {
      if (child.dataset.liveKey) child.open = !!box.querySelector(`details[data-live-key="${child.dataset.liveKey}"]`)?.open;
    }
    keepReading(box, () => {
      children.forEach((child, index) => {
        const old = box.children[index];
        if (!old) box.append(child);
        else if (!old.isEqualNode(child)) old.replaceWith(child);
      });
      while (box.childElementCount > children.length) box.lastElementChild.remove();
    });
  } catch (error) {
    if (current()) throw error;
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
    const hint = { inactive: "近期无活动", "channel-failure": "心跳链路异常", warning: "心跳预警" }[project.heartbeat_status];
    if (hint) beat.append(node("div", hint, "muted"));
    if (project.heartbeat_work_age != null) {
      const minutes = Math.floor(project.heartbeat_work_age / 60);
      const elapsed = minutes >= 60 ? `${Math.floor(minutes / 60)} 小时 ${minutes % 60} 分钟` : `${minutes} 分钟`;
      beatWrap.title = `最近心跳后累计工作 ${elapsed}，预警和断流均按工作时间判断。`;
    }
    const quality = project.quality;
    if (quality) {
      const scheduled = quality.work_seconds != null;
      const text = quality.expected_slots
        ? `覆盖 ${quality.received_slots}/${quality.expected_slots} 个${scheduled ? "工作" : ""}时段`
        : "暂无应报时段";
      const coverage = node("div", text, "muted");
      coverage.title = scheduled ? "按北京时间计算，扣除午休、下班和假期，调休补班计入。"
        : "上次巡检按自然时间统计。";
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
  const panelBox = panel("API 凭据", placeholder);
  try {
    const { tokens } = await request("/api/maintainer/api-tokens");
    if (view !== "settings") return panelBox;
    placeholder.remove();
    const note = node("p", "远程分析可查询和导出所有可见项目的内部明细。远程维护还可修改业务数据。用新凭据访问 /api/ops/catalog 查看接口，原只读凭据继续使用 /api/read/*。", "muted");
    const create = node("div", null, "token-create");
    const nameField = node("label", "凭据名称");
    const input = node("input");
    input.placeholder = "例如 ci-bot / 数据分析";
    input.maxLength = 60;
    nameField.append(input);
    const scope = control("访问权限", "", tokenScopes());
    const createButton = button("创建凭据", async () => {
      const name = input.value.trim();
      if (!name) return;
      createButton.disabled = true;
      try {
        const selected = scope.querySelector("select").value;
        if (!selected) {
          scope.querySelector("select").focus();
          return;
        }
        if (selected === "@manage" && !window.confirm("此凭据可维护所有可见项目、成员、问题和告警。确定授予读写权限吗？")) return;
        const grant = selected.startsWith("@") ? { access: selected.slice(1) }
          : selected === "*" ? {} : { project_id: selected };
        const result = await request("/api/maintainer/api-tokens", { name, ...grant });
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
      const access = token.project_id ? projectName(token.project_id) + " 项目摘要"
        : remoteScopes[token.access] || "全局只读";
      meta.append(node("span", `${token.name} · ${access} · #${token.id}`),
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

/** 历史署名只供核对，项目内的修改入口按工作区重读当前归属。 */
function diagnosisMembers(check, filters, editable = false) {
  const box = node("div", null, "diagnosis-members");
  const rows = node("div");
  const names = { local: "同组", unclaimed: "待认领", "cross-group": "跨组" };
  const tones = { risk: "warning", unknown: "quiet", clear: "success" };
  const choose = status => {
    filters.set(check.code, status);
    rows.replaceChildren();
    for (const item of check.details) {
      if (status && status !== (item.exclusion ? "excluded" : item.status)) continue;
      const row = node("div", null, "diagnosis-member");
      const who = node("div");
      const name = item.reporter || item.member;
      who.append(node("strong", name || "未识别"));
      if (editable) who.append(" ", workspaceShortcut(item.workspace, "reporter", "改归属"));
      const relation = item.reporter ? (item.member && item.member !== item.reporter ? "上报署名 · 归属 " + item.member : "上报署名")
        : item.member ? "工作区归属" : "无署名";
      who.append(node("small", relation + " · " + names[item.classification]));
      const workspace = node("code", item.workspace.slice(0, 10));
      workspace.title = item.workspace;
      const state = node("div");
      state.append(pill(item.label, item.exclusion ? "quiet" : tones[item.status]));
      if (item.exclusion) state.append(node("small", item.exclusion));
      row.append(who, workspace, state, node("span", item.detail), node("span",
        item.observed_at ? preciseStamp(item.observed_at) : "暂无记录", "muted"));
      rows.append(row);
    }
  };
  const hooks = check.code === "hook-trust";
  const options = [["", "全部工作区"], ["risk", hooks ? "含未授权" : "需关注"],
    ["unknown", hooks ? "未确认" : "证据不足"], ["clear", hooks ? "已授权" : "未触发"], ["excluded", "单列记录"]]
    .map(([key, text]) => {
      const count = check.details.filter(i => !key || key === (i.exclusion ? "excluded" : i.status)).length;
      return count ? [key, text + " · " + count] : null;
    }).filter(Boolean);
  const tools = node("div", null, "member-tools");
  const selected = options.find(([key]) => key === filters.get(check.code))?.[0] || "";
  tools.append(control(check.title, selected, options, choose),
    node("span", "按工作区列出。无当次署名时仅显示归属，不能据此确定操作人。", "muted"));
  const head = node("div", null, "diagnosis-member member-head");
  for (const title of ["成员", "工作区", "检查结果", "依据", "采集时间（北京）"]) head.append(node("span", title));
  choose(selected);
  box.append(tools, head, rows);
  return box;
}

function diagnosisSummary(report, { expanded = new Set(), filters = new Map() } = {}) {
  const heading = node("div", null, "diagnosis-summary");
  const tone = { high: "urgent", medium: "warning", low: "info", healthy: "success" };
  const when = report.generated_at ? "巡检于 " + preciseStamp(report.generated_at) + "（北京时间）" : "等待首次巡检";
  heading.append(pill(report.conclusion, tone[report.health] || "quiet"),
    node("span", `Framework ${reportedVersion(report.framework)}`, "mono"));
  const source = frameworkSources[report.framework_source];
  if (source && report.framework_observed_at) {
    heading.append(node("span", `版本取自${source} · ${preciseStamp(report.framework_observed_at)}`, "muted"));
  }
  heading.append(node("span", when, "muted"));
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
    row.dataset.liveKey = check.code || check.title;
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
    if (check.details?.length) {
      const content = node("div", null, "member-content");
      const toggle = button(null, () => {
        if (expanded.has(check.code)) expanded.delete(check.code);
        else expanded.add(check.code);
        paint();
      }, "link member-toggle");
      function paint() {
        const open = expanded.has(check.code);
        toggle.textContent = open ? "收起明细 ↑" : `成员明细 · ${check.details.length} ↓`;
        toggle.setAttribute("aria-label", check.title + " · " + toggle.textContent);
        toggle.setAttribute("aria-expanded", String(open));
        content.hidden = !open;
        if (open && !content.childElementCount) content.append(diagnosisMembers(check, filters));
      }
      paint();
      row.append(toggle, content);
    }
    rows.append(row);
  }
  const facts = node("details", null, "diagnosis-evidence");
  facts.append(node("summary", "查看巡检配置与原始证据"),
    node("pre", JSON.stringify({ settings: report.settings, checks: report.checks.map(
      ({ title, severity, evidence }) => ({ title, severity, evidence })) }, null, 2)));
  return [heading, balance, rows, facts];
}

/** 版本健康与总览按设备展示覆盖率，工作区问题在各自页面处理。 */
function versionHealthSummary(report, scope, inProject) {
  const info = report.version_health;
  const { current, total } = info.coverage?.unit === "device" ? info.coverage : {};
  const percent = total ? Math.round(current / total * 100) : null;
  const banner = node("div", null, "version-advice");
  banner.append(pill(info.conclusion, { high:"urgent", medium:"warning", low:"info", healthy:"success" }[info.level] || "quiet"),
    node("span", info.reason));
  const metrics = node("div", null, "version-metrics");
  const metric = (label, value, hint) => {
    const item = node("div");
    item.append(node("span", label, "muted"), node("strong", value), node("small", hint, "muted"));
    metrics.append(item);
    return item;
  };
  metric("版本差距", info.behind == null ? "待核实" : info.behind ? `落后 ${info.behind} 版` : "已是最新",
    "最新正式版 " + (info.latest || "待核实"));
  metric("重要修复", info.behind == null ? "待核实" : info.major.length ? `${info.major.length} 个版本` : "未发现",
    info.major.length ? "涉及 " + info.major.join("、") : "核对重要修复清单和本项目 P0 / P1 问题");
  metric("已知缺陷", info.issues ? `${info.issues.length} 项` : "待核实",
    info.advisory ? "另有发行包提示，需核实" : "本项目该版本的框架问题");
  const coverage = metric("版本覆盖率", total ? percent + "%" : "暂无设备数据",
    total ? `近 30 天 · ${current}/${total} 台设备` : "近 30 天无可识别设备");
  if (total) coverage.append(versionCoverageBar(current, total));
  const excluded = coverageExclusions(info.coverage);
  if (excluded) coverage.append(node("small", excluded, "muted"));
  const body = node("div", null, "version-info");
  if (info.advisory) body.append(node("p", "发行包提示 · " + info.advisory, "version-notice"));
  if (info.issues?.length) {
    const list = versionFold("本项目已知缺陷 · " + info.issues.length, "issues", scope);
    for (const item of info.issues) {
      const row = node("div", null, "version-issue");
      row.append(button(`#${item.id} ${item.title}`, () => openIssue(item.id), "link"),
        node("small", item.fixed_in ? "修复版 " + item.fixed_in : "修复版待确认", "muted"));
      list.append(row);
    }
    body.append(list);
  }
  const changes = info.releases.flatMap(release => release.changes || []);
  const missing = info.releases.filter(release => !release.changes?.length).length;
  if (info.releases.length) {
    const types = ["Important", "Breaking", "Fixed", "Added", "Changed"];
    const counts = types.map(kind => changes.filter(note => note.kind === kind))
      .filter(items => items.length).map(items => `${items[0].category} ${items.length}`);
    if (missing) counts.push(`${missing} 版缺少说明`);
    const updates = versionFold("升级收益 · " + counts.join(" · "), "releases", scope);
    for (const release of info.releases) {
      const entry = node("section", null, "version-notes");
      const heading = node("strong", release.version);
      if (release.major) heading.append(pill("重要修复", "warning"));
      entry.append(heading);
      if (!release.changes?.length) entry.append(node("div", "未取得该版变更说明。", "muted"));
      for (const kind of types) {
        for (const note of (release.changes || []).filter(n => n.kind === kind)) {
          const line = node("div", null, "version-change");
          line.append(pill(note.category, {Important:"warning", Breaking:"warning", Fixed:"info", Added:"success"}[kind] || "quiet"),
            node("span", note.title));
          entry.append(line);
        }
      }
      updates.append(entry);
    }
    body.append(updates);
  } else if (info.behind == null) body.append(node("p", "升级收益 · 等待核实正式发布记录。", "muted"));
  const meta = node("div", null, "version-meta muted");
  const source = report.framework_source === "heartbeat" ? "心跳" : "快照";
  meta.append(node("span", `${source}确认于 ${preciseStamp(report.framework_observed_at)} · 巡检于 ${preciseStamp(report.generated_at)}（北京时间）`));
  if (!inProject) meta.append(button("查看工作区与快照", () => openProject(scope.id, undefined, 1, scope.version), "link"));
  meta.append(button("查看此版本使用分析", () => openVersionAnalysis(scope.id, report.framework), "link"));
  return [banner, metrics, body, meta];
}

function versionFold(title, key, scope) {
  const box = node("details");
  box.append(node("summary", title));
  box.open = scope.expanded.has(key);
  box.addEventListener("toggle", () => {
    if (!box.isConnected) return;
    if (box.open) scope.expanded.add(key);
    else scope.expanded.delete(key);
  });
  return box;
}

function openVersionAnalysis(project, version) {
  pushVisit("analysis", "");
  if (byId("details").open) byId("details").close();
  resetUsageFilters(analysisFilters, 30);
  for (const [key, value] of [["project", project], ["framework", version]]) {
    analysisFilters[key].all = false;
    analysisFilters[key].values.add(value);
  }
  expandedUsageFilters.add("analysis");
  unreadOnly.delete("analysis");
  resetUsageRankings();
  return showView("analysis");
}

/** 工作区检查沿用同一次巡检的版本和筛选，不把个人状态当作版本风险。 */
function workspaceCheck(report, code, scope, editable = false) {
  const check = report.checks.find(item => item.code === code);
  if (!check?.details?.length) return null;
  const period = code === "cold-modules" ? ` · 近 ${report.settings.cold_module_days} 天` : "";
  const box = versionFold(`${check.title} · ${report.framework}${period}`, code, scope);
  box.className = "workspace-check";
  box.firstChild.append(node("span", check.summary, "muted"));
  const show = () => {
    if (box.open && !box.querySelector(".diagnosis-members")) box.append(diagnosisMembers(check, scope.filters, editable));
  };
  box.addEventListener("toggle", show);
  show();
  return box;
}

function diagnosisPanel(projects, selected = "", distribute, initialVersion = "") {
  const header = node("div", null, "diagnosis-head");
  header.append(node("h2", "版本健康"));
  const preview = node("div", null, "diagnosis-preview");
  preview.setAttribute("aria-live", "polite");
  const exports = node("div", null, "actions");
  const versions = node("div", null, "diagnosis-versions");
  const initial = selected || projects.find(p => p.id === reportProject)?.id || projects[0]?.id;
  const scope = !selected && reportScope?.id === initial ? reportScope :
    { id: initial, version: initialVersion, expanded: new Set(), filters: new Map() };
  if (!selected) reportScope = scope;
  let picker;
  if (!selected) {
    picker = control("项目", initial, projects.map(p => [p.id, p.name]), id => {
      reportProject = id;
      scope.id = id;
      scope.version = "";
      scope.expanded.clear();
      scope.filters.clear();
      versions.replaceChildren();
      void load(id);
    });
    picker.hidden = !projects.length;
    header.append(picker);
  }
  header.append(exports);
  let run = 0;
  async function load(id, background = false) {
    const current = ++run;
    if (!background || !id) exports.replaceChildren();
    if (!id) {
      preview.replaceChildren(node("p", "暂无可见项目。", "empty"));
      return;
    }
    if (!background) preview.replaceChildren(node("p", "正在读取本轮诊断…", "muted"));
    const path = diagnosisPath(id);
    const followLatest = () => {
      scope.version = "";
      scope.filters.clear();
      return load(id, background);
    };
    try {
      const report = await request(path + "?framework=" + encodeURIComponent(scope.version));
      if (current !== run || !preview.isConnected) return;
      // 旧版仍可通过指定版本的接口查阅，页面选择过期后则回到近 30 天的默认项。
      if (scope.version && !report.versions?.some(v => v.framework === scope.version)) return followLatest();
      if (report.versions?.length) {
        const options = report.versions.map((v, index) => [
          index ? v.framework : "", (index ? "" : "最新 · ") + v.framework
        ]);
        const currentVersion = report.versions.find(v => v.framework === report.framework);
        // 手选的旧版在后台刷新时保持选中，默认项随项目最高实测版本变化。
        if (scope.version && scope.version === report.versions[0].framework) scope.version = "";
        replaceResults(versions, control("Framework 版本（近 30 天）", scope.version, options, version => {
          scope.version = version;
          scope.filters.clear();
          void load(id);
        }), node("span", `当前使用 ${currentVersion.current} 个工作区 · 曾用 ${currentVersion.total} 个`, "muted"));
      } else {
        versions.replaceChildren(node("span", "近 30 天暂无可选版本，暂不评价版本健康。", "muted"));
      }
      if (report.version_health) {
        replaceResults(preview, ...versionHealthSummary(report, scope, Boolean(selected)));
      } else {
        // 无版本时保留项目级排查入口，不把项目告警当作版本结论。
        const summary = diagnosisSummary(report, scope);
        if (report.versions?.length) replaceResults(preview, ...summary);
        else {
          const fallback = versionFold("查看项目巡检结果", "project", scope);
          if (background && preview.querySelector("details")?.open) fallback.open = true;
          fallback.append(...summary);
          replaceResults(preview, fallback);
        }
      }
      distribute?.(report, scope);
      const links = [];
      const query = report.versions?.length ? "?framework=" + encodeURIComponent(report.framework) : "";
      for (const [extension, name] of [["md", "Markdown"], ["json", "JSON"]]) {
        const link = node("a", "下载 " + name, "diagnostic-download");
        link.href = path + "." + extension + query;
        link.title = "含项目归属和排查证据，仅供维护使用";
        links.push(link);
      }
      replaceResults(exports, ...links);
    } catch (error) {
      if (current !== run) return;
      if (scope.version && error.status === 404) return followLatest();
      if (!background || !exports.childElementCount) preview.replaceChildren(node("p", error.message, "error"));
      if (background) throw error;
    }
  }
  void load(initial);
  const box = panel(null, header, versions, preview);
  box.classList.add("diagnosis-panel");
  box.selectedVersion = () => scope.version;
  box.refreshDiagnosis = () => {
    if (picker) {
      picker.hidden = !data.projects.length;
      if (!data.projects.some(p => p.id === scope.id)) {
        scope.id = data.projects[0]?.id;
        scope.version = "";
        scope.expanded.clear();
        scope.filters.clear();
        versions.replaceChildren();
      }
      picker.syncOptions(data.projects.map(p => [p.id, p.name]), scope.id);
    }
    return load(scope.id, true);
  };
  return box;
}

/** 纯制作入口的查阅不代表模块接入。只筛项目详情，使用记录和制作体系仍保留原始统计。 */
function projectModuleEvidence(result) {
  return (result.project_module_evidence || []).filter(({ module }) => {
    // 没有对应框架模块的 Skill 上报时会省略 nova-project- 前缀。
    const skill = module.startsWith("nova-project-") ? module : "nova-project-" + module;
    return skill !== "nova-project-development" && !Object.hasOwn(studioDirections, skill);
  });
}

function projectUsageBoard(result) {
  const modules = projectModuleEvidence(result);
  const ranking = (key, label) => {
    const rows = modules.filter(row => row[key] > 0).sort((a, b) => b[key] - a[key] || b.last_use - a.last_use);
    return panel(label, table(["模块", "次数", "最近调用"], rows.map(m => [m.module, usageNumber.format(m[key]), tableTime(m.last_use)])));
  };
  const grid = node("div", null, "settings-grid project-rankings");
  grid.append(ranking("development_calls", "开发排行 · 近 30 天"), ranking("play_calls", "Play 排行 · 近 30 天"));
  return grid;
}

/** 根据所点字段聚焦别名、团队或工作区绑定，按完整编号区分同名成员的不同工作区。 */
function workspaceShortcut(workspace, field, label) {
  const edit = button(label, () => openWorkspaceEditor(workspace, field), "link");
  const target = { alias: "成员别名和角色", team: "成员所属团队", reporter: "工作区绑定" }[field];
  edit.setAttribute("aria-label", `修改${target} · ${workspace}`);
  edit.setAttribute("aria-haspopup", "dialog");
  edit.dataset.liveKey = `${workspace}-${field}`;
  return edit;
}

/** 只在点修改时读取名册。独立小窗保留项目详情的滚动位置、已选版本和折叠状态。 */
async function openWorkspaceEditor(workspace, field) {
  const project = projectLive;
  if (!project) return;
  const editor = node("dialog", null, "workspace-editor");
  editor.setAttribute("aria-label", "修改成员与工作区");
  const head = node("div", null, "dialog-head");
  const close = () => editor.close();
  head.append(node("h2", "修改成员与工作区"), button("关闭", close));
  const body = node("div", "正在读取当前归属…", "workspace-editor-body");
  editor.append(head, body);
  byId("detail-body").append(editor);
  editor.addEventListener("close", () => editor.remove(), { once: true });
  editor.showModal();
  const done = () => {
    close();
    if (projectLive !== project) return;
    void project.activity.refreshActivity().catch(error => {
      if (projectLive !== project) return;
      project.patrolAt = undefined;
      project.activity.prepend(node("p", "名册已更新，工作区刷新失败。" + error.message, "error"));
    });
  };
  const retry = () => {
    close();
    if (projectLive === project) void openWorkspaceEditor(workspace, field);
  };
  try {
    const info = await request("/api/maintainer/identity");
    if (!editor.open || !editor.isConnected || projectLive !== project) return;
    const w = info.workspaces.find(item => item.project_id === project.id && item.workspace === workspace);
    if (!w) {
      body.replaceChildren(node("p", "当前名册中已无此工作区。", "muted"), button("刷新工作区", done));
      return;
    }
    const member = info.members.find(m => m.id === w.resolved_id);
    const team = member && info.teams.find(t => t.id === member.team_id);
    const cross = info.cross_group.find(row => row.project_id === project.id &&
      row.member_id === member?.id && row.workspaces.includes(workspace));
    const caption = node("p", `${w.project} · ${memberLabel(member)} · ${member?.team || "未分组"}`, "muted");
    const binding = identityForm(info, null, w, close, done);
    const profile = member && identityForm(info, member, null, close, done);
    const tabs = node("div", null, "toolbar");
    if (profile) {
      const person = button("成员资料", () => select(true));
      const link = button("工作区绑定", () => select(false));
      /** 切换只控制显示，保留两个表单中各自的输入。 */
      function select(showMember) {
        profile.hidden = !showMember;
        binding.hidden = showMember;
        person.setAttribute("aria-pressed", String(showMember));
        link.setAttribute("aria-pressed", String(!showMember));
        person.className = showMember ? "primary" : "secondary";
        link.className = showMember ? "secondary" : "primary";
      }
      tabs.append(person, link);
      select(field !== "reporter");
    }
    const removals = node("details", null, "workspace-removals");
    removals.append(node("summary", "删除与解除关联"));
    const actions = node("div", null, "actions");
    for (const [kind, row] of [["workspace", w], ["member", member], ["team", team], ["cross-group", cross]]) {
      if (row) actions.append(identityActions(kind, row, done, retry));
    }
    removals.append(actions);
    body.replaceChildren(caption, ...(profile ? [tabs, profile] : []), binding, removals);
    body.querySelector(`input[name="${member ? field : "reporter"}"]`)?.focus();
  } catch (failure) {
    body.replaceChildren(node("p", failure.message, "error"), button("重试", retry));
  }
}

/** 按首次出现的顺序分组，保留服务端按最近活动排序的工作区明细。 */
function groupWorkspaces(rows, keyFor) {
  const groups = new Map();
  for (const row of rows) {
    const key = keyFor(row);
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(row);
  }
  return groups;
}

/** 每个工作区只计一次。旧响应缺少次数时不把缺失项按零计入合计。 */
function workspaceSummary(rows, title, caption, badge) {
  const summary = node("summary");
  const heading = node("span", null, "workspace-heading");
  heading.append(node("strong", title));
  if (badge) heading.append(badge);
  heading.append(node("span", caption, "muted"));
  summary.append(heading);
  for (const [label, field] of [["开发", "development_calls"], ["Play", "play_calls"],
                                ["最近调用", "last_used"], ["最近出现", "last_seen"]]) {
    const metric = node("span", null, "workspace-metric");
    metric.append(node("span", label, "muted"));
    if (field.startsWith("last_")) {
      metric.append(tableTime(rows.reduce((last, w) => Math.max(last, w[field] || 0), 0)));
    } else {
      const total = rows.every(w => Number.isFinite(w[field])) ? rows.reduce((n, w) => n + w[field], 0) : null;
      metric.append(total === null ? "—" : usageNumber.format(total));
    }
    summary.append(metric);
  }
  return summary;
}

/** 近 30 天先按成员再按设备展开。工作区仍是绑定和改绑的最小单位，跨组单列。 */
function projectActivityPanel(path, environment = node("div")) {
  const box = node("div", "正在读取工作区和告警…");
  const calls = value => Number.isFinite(value) ? usageNumber.format(value) : "—";
  const badges = { local: ["同组", "success"], unclaimed: ["待认领", "warning"], "cross-group": ["跨组", "info"] };
  const tableFor = rows => {
    const result = table(["成员", "工作区", "团队", "归属", "开发", "Play", "最近调用", "最近出现"], rows.map(w => {
      const ws = node("code", w.workspace.slice(0, 10));
      ws.title = w.workspace;
      const workspace = node("div", null, "project-team");
      workspace.append(ws);
      if (w.reporter) workspace.append(workspaceShortcut(w.workspace, "reporter", "改绑"));
      const member = node("div", null, "project-team");
      member.append(node("span", memberLabel(w)), workspaceShortcut(w.workspace, w.reporter ? "alias" : "reporter", w.reporter ? "修改" : "绑定"));
      const team = node("div", null, "project-team");
      team.append(node("span", w.member_team || "未分组"));
      if (w.reporter) team.append(workspaceShortcut(w.workspace, "team", w.member_team ? "修改" : "设置"));
      return [member, workspace, team,
        pill(...(badges[w.classification] || ["未知", "quiet"])),
        calls(w.development_calls), calls(w.play_calls), tableTime(w.last_used), tableTime(w.last_seen)];
    }));
    if (rows.length) result.classList.add("workspace-table");
    return result;
  };
  // 刷新时按完整分组键保留展开状态和键盘焦点，完整设备标识仅用于内存比较。
  let folds = new Map(), serial = 0;
  const fold = (next, key, style, summary) => {
    const prior = folds.get(key);
    const section = node("details", null, style);
    section.open = prior?.open || false;
    section.dataset.liveKey = prior?.dataset.liveKey || `workspace-fold-${++serial}`;
    section.append(summary);
    next.set(key, section);
    return section;
  };
  const grouped = (rows, scope, next) => {
    if (!rows.length) return tableFor(rows);
    const list = node("div", null, "workspace-groups");
    // 别名可能相同或被修改。无成员编号的旧版用原署名，缺署名的只作为待认领集合。
    const members = groupWorkspaces(rows, w => w.member_id ?? (w.reporter || null));
    for (const [member, entries] of members) {
      const first = entries[0];
      // 多设备工作区的调用无法拆分。用两个独立标记区分冲突和未上报，两者都不推算设备数。
      const devices = groupWorkspaces(entries, w => w.device_conflict ? false : w.device_id || null);
      const known = [...devices.keys()].filter(Boolean).length;
      const caption = [first.member_team, `${entries.length} 个工作区`];
      if (known) caption.push(`已识别 ${known} 台设备`);
      for (const [key, label] of [[null, "设备未知"], [false, "设备标识有变更"]]) {
        if (devices.has(key)) caption.push(devices.size === 1 ? label : `${devices.get(key).length} 个工作区${label}`);
      }
      const group = fold(next, JSON.stringify([scope, member]), "workspace-member",
        workspaceSummary(entries, member === null ? "待认领工作区" : memberLabel(first), caption.filter(Boolean).join(" · "),
          member === null ? null : pill(...(badges[first.classification] || ["未知", "quiet"]))));
      for (const [device, workspaces] of devices) {
        const systems = [...new Set(workspaces.map(w => operatingSystemNames[w.os]).filter(Boolean))];
        const title = device ? `设备 ${device.slice(0, 8)}` : device === false ? "设备标识有变更" : "设备未知";
        const detail = [...systems, `${workspaces.length} 个工作区`].join(" · ");
        const item = fold(next, JSON.stringify([scope, member, device]), "workspace-device",
          workspaceSummary(workspaces, title, detail));
        item.append(tableFor(workspaces));
        group.append(item);
      }
      list.append(group);
    }
    return list;
  };
  let run = 0;
  box.refreshActivity = async () => {
    const current = ++run;
    const { workspaces, alerts } = await request(path + "/activity");
    if (current !== run || !box.isConnected) return;
    const next = new Map();
    replaceResults(box, panel("成员与工作区 · 近 30 天",
      node("p", "展开成员和设备可查看或改绑工作区。按工作区当前归属统计，无法逐次确认操作人。待认领计入项目，跨组单列。", "muted"),
      environment, grouped(workspaces.filter(w => w.classification !== "cross-group"), "project", next)),
      panel("跨组访问 · 近 30 天", grouped(workspaces.filter(w => w.classification === "cross-group"), "cross", next)),
      panel("告警记录", table(["规则", "级别", "状态", "最近变化", "记录"], alerts.map(a =>
        [a.title, severityNames[a.severity], alertGroups[a.group], stamp(a.updated_at),
          button("时间线", () => openAlertTimeline(a), "link")]))));
    folds = next;
  };
  void box.refreshActivity().catch(error => { if (run === 1) box.textContent = error.message; });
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
  const dates = `${daily[0].date} 至 ${daily.at(-1).date} · 北京时间`;
  box.append(heading, node("p", dates + "，今天统计到当前时间。", "muted"));
  const max = Math.max(...daily.map(d => Math.max(d.found, d.resolved)));
  if (!max) {
    box.append(node("p", analysis.ignored ? "期间只有忽略操作，没有发现或核销记录。" :
      "所选日期内没有发现、核销或忽略记录。", "empty"));
    return box;
  }
  const ceiling = Math.ceil(max / 3) * 3;
  const series = daily.map(d => ({
    date: d.date, label: `${d.date} · 发现 ${d.found} 次，核销 ${d.resolved} 次，忽略 ${d.ignored} 次`,
    bars: { found: d.found, resolved: d.resolved },
    selected: analysis.found ? d === analysis.peak : d === daily.at(-1),
  }));
  box.append(...dailyPlot(series, ceiling), node("p", analysis.period + " 发现和核销按发生次数统计，可能涉及不同批次的告警。", "muted"));
  return box;
}

/** 柱高共用刻度。没有样本的日期留空，允许用鼠标、触屏和键盘查看日期及读数。 */
function dailyPlot(daily, ceiling, format = String) {
  const plot = node("div", null, "daily-plot");
  const ticks = node("div", null, "daily-scale");
  ticks.setAttribute("aria-hidden", "true");
  for (let n = 3; n >= 0; n--) ticks.append(node("span", format(n * ceiling / 3)));
  plot.append(ticks);
  const caption = node("p", null, "daily-readout");
  let selected;
  const step = Math.ceil(daily.length / 7);
  for (const [index, d] of daily.entries()) {
    const show = () => {
      selected?.removeAttribute("aria-pressed");
      selected = day;
      day.setAttribute("aria-pressed", "true");
      caption.textContent = d.label;
    };
    const day = button(null, show, "plot-day");
    day.setAttribute("aria-label", d.label);
    day.addEventListener("mouseenter", show);
    day.addEventListener("focus", show);
    for (const [key, value] of Object.entries(d.bars)) {
      const bar = node("i", null, key);
      bar.style.setProperty("height", 100 * value / ceiling + "%");
      day.append(bar);
    }
    const left = daily.length - 1 - index;
    if (!left || (index % step === 0 && left >= step * 0.75)) {
      const minor = left && (index / step % 2 || left < step * 1.5);
      day.append(node("span", d.date.slice(5).replace("-", "/"), minor ? "minor-tick" : ""));
    }
    plot.append(day);
    if (d.selected) show();
  }
  return [plot, caption];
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
    `统计日期 ${daily[0].date} 至 ${daily.at(-1).date}（北京时间）`,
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
    "| 日期（北京时间） | 发现 | 核销 | 忽略 |", "| --- | --- | --- | ---: |");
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
    link.download = `Nova-周报-${reportDays}天-${beijingCalendar.format(Date.now())}.md`;
    link.click();
    URL.revokeObjectURL(link.href);
  }, "primary");
  download.title = "下载当前图文分析和项目明细（Markdown），仅供内部复盘";
  const range = control("统计周期", reportDays, [7, 14, 30].map(d => [String(d), `最近 ${d} 天`]), load);
  const heading = node("div", null, "period-head");
  heading.append(node("h2", "周期报告"), range, download);
  const box = panel(null, heading, status, preview);
  box.classList.add("period-panel");
  async function load(value, background = false) {
    const current = ++run;
    reportDays = Number(value);
    if (!background) {
      download.disabled = true;
      status.className = "muted";
      status.textContent = "正在汇总巡检和告警记录…";
      preview.replaceChildren();
    }
    try {
      const report = await request("/api/maintainer/period-report?days=" + reportDays);
      if (current !== run || !box.isConnected) return;
      const analysis = reportAnalysis(report);
      markdown = periodMarkdown(report, analysis);
      replaceResults(preview, ...periodPreview(report, analysis));
      status.className = "muted";
      status.textContent = `最近巡检 ${stamp(report.overview.generated_at)} · 风险和待办为当前情况，所选周期用于告警变化及处置记录。`;
      download.disabled = false;
    } catch (error) {
      if (current !== run || !box.isConnected) return;
      if (background && !download.disabled) throw error;
      status.className = "error";
      status.textContent = error.message || "读取报告失败";
      preview.replaceChildren(button("重新读取", () => load(reportDays)));
    }
  }
  void load(reportDays);
  box.refreshPeriod = () => load(reportDays, true);
  return box;
}

/** 报告页集中提供巡检分析、单项目诊断和内部统计入口。 */
function reportsPage() {
  paintUnreadList = null;
  const reportPanel = periodPanel();
  const diagnosis = diagnosisPanel(data.projects);
  paintLists = ({ background = false } = {}) => {
    if (background) return Promise.all([reportPanel.refreshPeriod(), diagnosis.refreshDiagnosis()]);
  };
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
  return [reportPanel, diagnosis, entries];
}

/* ================= 报告 · 制作体系能力使用观测 ================= */

const studioCategories = {
  skill: "项目技能", workflow: "制作工作流", genre: "玩法品类卡",
  role: "角色分工", template: "制作模板", review: "专业评审",
};
const studioDirections = {
  "nova-project-game-prototype": "玩法探索与可玩原型",
  "nova-project-game-design-balance": "玩法、关卡与数值平衡",
  "nova-project-game-qa-testing": "测试计划与质量验收",
  "nova-project-game-playtest-ux": "真人试玩与交互复测",
  "nova-project-game-architecture-review": "游戏工程方案与审查",
  "nova-project-game-art-audio-content": "美术、音频与内容制作",
  "nova-project-game-onboarding-handoff": "开工与项目交接",
  "nova-project-game-release-live-ops": "版本发布准备与活动运营",
  "nova-project-game-sprint-planning": "需求拆分、排期与里程碑",
};
const studioNoRate = "暂无可比数据";

/** 仅展示有分母的比例，保留原始分子、分母，避免舍入成虚假的零或全通过。 */
function studioPercent(value) {
  return value > 0 && value < .001 ? "<0.1%" : value < 1 && value > .999 ? ">99.9%" : usagePercent.format(value);
}

function studioRate(value, count, total) {
  return Number.isFinite(value) && total ? `${studioPercent(value)} · ${count}/${total}` : studioNoRate;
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
  list.paint({ local: true });
  return panel(title, list.element);
}

/** 同一筛选同时用于看板、条目趋势和历史导航恢复。 */
function studioPath() {
  if (studioFilters.projects?.length === 0 || studioFilters.frameworks?.length === 0) {
    throw new Error("请至少选择一个项目和一个 Nova 版本。");
  }
  const query = new URLSearchParams({ days: studioFilters.days });
  if (studioFilters.team) query.set("team", studioFilters.team);
  for (const id of studioFilters.projects || []) query.append("project", id);
  for (const version of studioFilters.frameworks || []) query.append("framework", version);
  return `/api/maintainer/studio?${query}`;
}

/** 版本不明时只显示分组名称，不回显未经核实的上报值。 */
function studioVersion(value) {
  return value === "__unknown__" ? "版本待核实" : value || "全部版本";
}

/** 多选时列出实际版本，避免误读成全部版本。 */
function studioVersionScope(result) {
  return result.selected_frameworks?.map(studioVersion).join("、") || studioVersion(result.framework);
}

/** 按历史筛选恢复条目趋势或项目贡献，找不到原有样本时不扩大查询。 */
async function restoreStudioTrend(entry) {
  const loading = node("p", entry.metric ? "正在读取项目贡献…" : "正在读取趋势…", "muted");
  openDialog(entry.id, [loading], { closeOnBackdrop: true });
  try {
    const result = await request(studioPath());
    if (!loading.isConnected || !byId("details").open) return;
    if (entry.metric) {
      const row = studioComparisonRows(result, entry.byCategory).find(r => (r.category || r.asset_id) === entry.id);
      const metric = studioIndicators.find(m => m.count === entry.metric);
      if (row?.projects && metric && row[metric.total]) studioContributions(result, row, metric);
      else loading.textContent = "当前范围内已没有可比样本。";
      return;
    }
    const item = result.items.find(row => row.category === entry.category && row.asset_id === entry.id);
    if (item) studioTrend(result, item);
    else loading.textContent = "当前范围内已没有这项记录。";
  } catch (error) {
    loading.textContent = error.message;
  }
}

/** 仅按当前类别和编号取趋势，相同短名在不同手册中分别展示。 */
function studioTrend(result, item) {
  visitDialog({ kind: "studio", category: item.category, id: item.asset_id });
  const matches = row => row.category === item.category && row.asset_id === item.asset_id;
  const rows = (source, key) => source.filter(matches).sort((a, b) => b[key].localeCompare(a[key]));
  const parts = [
    node("p", item.observable
      ? `本期可观测 ${item.observable} 个项目，采用渗透率为 ${studioRate(item.penetration, item.adopted, item.observable)}。`
      : "本期缺少可观测项目，无法计算采用渗透率。"),
    node("p", "按北京时间分项目列出有回执的时段。技能入口读取和工作流入口事件分别统计，缺少回执的时段不补零。", "muted"),
    studioList("daily", "每日查阅", ["日期", "项目", "查阅次数"], rows(result.daily, "day"),
      row => [row.day, projectName(row.project_id), row.reads]),
  ];
  if (["skill", "workflow"].includes(item.category)) {
    parts.push(node("p", `本期共启动 ${item.started} 次，执行 ${item.executed} 次，成功 ${item.success} 次，复验 ${item.verified} 次。`),
      studioList("weekly", "每周执行", ["周一", "项目", "启动", "执行", "成功", "复验"], rows(result.weekly, "week"),
        row => [row.week, projectName(row.project_id), row.started, row.executed, row.success, row.verified]));
  }
  openDialog(`${studioCategories[item.category]} · ${item.asset_id} · ${studioVersionScope(result)}`, parts, { closeOnBackdrop: true });
}

/** 两张表共用计数口径。类别要求覆盖全部条目，单项只核对该条目。 */
function studioMetricsTable(headers, rows, single = false) {
  const grid = table(headers, rows);
  if (!rows.length) return grid;
  const target = single ? "这一项" : "该类全部条目";
  const notes = {
    "类别": "按制作方法的用途分组。同一项目可以使用多类能力，各行的项目数不能相加。",
    "条目": "当前对照的 Nova 版本中，这类能力一共有多少项。0 表示当版尚未提供这一类。",
    "编号与趋势": "点击条目编号，按项目查看每日查阅。项目技能和制作工作流还可查看每周执行。",
    "完整覆盖 / 活跃项目": `分子是所有活跃工作区用过的每个版本都包含${target}的项目数。分母是有心跳、快照或有效使用记录的项目数。例如 0/6 表示 6 个活跃项目都未完整覆盖，仍可能部分可用。`,
    "部分覆盖": single
      ? "部分工作区或版本能确认提供这一项，其他工作区或版本缺少这一项或尚未核实。按项目计。"
      : "能确认至少一项可用，但无法确认所有工作区和版本都提供全部条目。项目升级前的记录也会影响结果。按项目计。",
    "不支持": "已核实所用版本，均未提供" + (single ? "这一项。" : "这类能力中的任何一项。") + "按项目计。",
    "待核实": "版本缺少对应的发布目录，或包来源未核实，暂时无法确认是否提供" + (single ? "这一项。" : "这类能力。") + "按项目计。",
    "查阅": "收到的技能入口或制作资料读取次数。同一项目可多次查阅，查阅本身不计入采用。",
    "选用": "明确确认使用某项方法的次数。只收到建议或打开资料不计入选用。同一任务重复选同一项只算一次。",
    "执行": "有执行回执的次数。失败或评审退回也计入。同一轮的同一技能、同一任务的同一条目重复执行只算一次。",
    "交付": "收到工作流里程碑、品类验证结论、角色成果被接收或模板验证通过等回执的次数。同一任务的同一项只算一次。",
    "渗透率 · 采用 / 可观测": "有采用证据的项目数 ÷ 具备相应能力且有观测回执的活跃项目数。成功执行技能或工作流、完成评审或确认交付可计入采用。0/1 表示仅 1 个项目可观测，尚无采用证据。",
  };
  // 窄屏会改排为卡片，字段名也需要能点开同一份说明。
  for (const cell of grid.querySelectorAll("th, td")) {
    const title = cell.dataset.label || cell.textContent;
    const trigger = button(title, showUsageHint, "studio-metric");
    trigger.setAttribute("aria-description", notes[title]);
    if (cell.dataset.label) cell.prepend(trigger);
    else cell.replaceChildren(trigger);
  }
  enableTableHints(grid);
  return grid;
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
  const headers = ["完整覆盖 / 活跃项目", "部分覆盖", "不支持", "待核实", "查阅", "选用", "执行", "交付", "渗透率 · 采用 / 可观测"];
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
  }, items => studioMetricsTable(["编号与趋势", ...headers], items.map(item => {
    const title = node("div", null, "studio-asset");
    title.append(button(item.asset_id, () => studioTrend(result, item), "link"), node("small", studioCategories[item.category], "muted"));
    return [title, ...measures(item)];
  }), true));
  search.addEventListener("input", () => {
    studioFilters.search = search.value;
    list.paint({ reset: true });
  });
  toolbar.append(category, searchBox);
  list.paint({ local: true });
  const funnel = node("details");
  funnel.append(node("summary", "项目技能与制作工作流的执行情况"),
    table(["类别", "启动", "执行", "成功", "复验"], result.categories.filter(row => ["skill", "workflow"].includes(row.category))
      .map(row => [studioCategories[row.category], row.started, row.executed, row.success, row.verified])),
    node("p", "技能执行需同轮确定目标和有效动作回执，无法归因到唯一目标的动作另列在观测缺口。", "muted"));
  return [
    panel("六类能力", node("p", `对照 Nova ${result.catalog_framework} 的能力清单。项目在筛选范围内用过的所有版本都包含该类全部条目，才算完整覆盖。悬停或点击表头可查看说明。`, "muted"),
      studioMetricsTable(["类别", "条目", ...headers], result.categories.map(row => [studioCategories[row.category], row.total, ...measures(row)])), funnel),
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

/** 提示只统计有专门入口的版本。工作流结果使用筛选范围内的独立回执。 */
function studioRouting(result) {
  const route = result.routing;
  const workflow = result.categories.find(row => row.category === "workflow");
  const cards = node("div", null, "studio-breakdown");
  if (!route?.available) {
    cards.append(panel("提交时的提示", node("p", route
      ? "本期未见可核实的专门制作入口版本。旧版通用入口不能补算为专门提示。"
      : "当前服务尚未提供入口统计。", "muted")));
  } else {
    const hints = n => route.reporting ? `${n} 轮` : "缺提交记录";
    const linked = n => route.linked ? `${n} 轮` : studioNoRate;
    // 旧服务的提示覆盖率以已选用为分母，不能倒推提示后的选用率。
    const after = route.after_hint;
    const observed = n => after?.observed ? hints(n) : studioNoRate;
    cards.append(
      panel("提交时的提示", fields([
        ["有专门制作入口", `${route.available} 个项目`],
        ["有提交记录", `${route.reporting} 个项目`],
        ["有制作观测回执", `${route.observable} 个项目`],
        ...(route.submissions == null ? [] : [["可核实的提交", hints(route.submissions)]]),
        ["提示专门制作入口", hints(route.dedicated)],
        ["仅提示通用研发入口", hints(route.general)],
        ...(route.other == null ? [] : [["未提示这两类入口", hints(route.other)]]),
      ]), node("p", "同一轮提示多个制作入口只计一次，专门入口优先。提交记录来自基础反馈，选用记录需单独开启制作观测。", "muted")),
      ...(route.read_suggested == null ? [] : [panel("专门制作入口的查阅", fields([
        ["读过建议入口", hints(route.read_suggested)],
        ["只读了其他制作入口", hints(route.read_other)],
        ["提示后未见查阅", hints(route.dedicated - route.read_suggested - route.read_other)],
        ["建议入口查阅率", studioRate(route.read_rate, route.read_suggested, route.dedicated)],
        ["无专门提示也有查阅", hints(route.read_without_hint)],
      ]), node("p", "同轮读过任一建议入口计一次，分母为有专门提示的轮次。缺回执时无法判断是否查阅。查阅、选用、执行分别统计。", "muted"))]),
      after ? panel("专门提示之后", fields([
        ["提示时已有当日观测", hints(after.observed)],
        ["提示时缺当日观测", hints(after.missing)],
        ...(after.selected_without_observation ? [["其中另有选用回执", hints(after.selected_without_observation)]] : []),
        ["提示后选用率", studioRate(after.selection_rate, after.selected, after.observed)],
        ["选用后确认开始", observed(after.started)],
        ["继续取得执行结果", observed(after.executed)],
        ["取得里程碑确认", observed(after.delivered)],
      ]), node("p", "以提示时已有当日观测回执的轮次为分母，统计其后有选用回执的比例，含改选。按 UTC 日核对，同秒计入。后续阶段按同一选用方法逐项核对，每轮只计一次。缺回执不能判定没用，试点需单列。", "muted"))
        : panel("专门提示之后", node("p", "当前服务尚未提供提示后选用率。", "muted")),
      panel("选用工作流之前", fields([
        ["见到专门提示", linked(route.with_dedicated)],
        ["仅见通用研发提示", linked(route.with_general)],
        ["未见这两类提示", linked(route.without_hint)],
        ["专门提示覆盖率", studioRate(route.prompt_coverage, route.with_dedicated, route.linked)],
        ["未关联提交的选用", route.observable ? `${route.unlinked} 个编号` : "缺观测回执"],
      ]), node("p", "分母只含同项目、工作区和版本中能关联提交的选用轮次。无法判断是谁点名或推荐是否正确，普通请求和未关联记录不作分母。", "muted")),
    );
    // 老服务只有覆盖率，不能据此推断具体选用了哪个入口。
    const agreement = route.agreement;
    if (!agreement) {
      cards.append(panel("选用与建议入口是否一致", node("p", "当前服务尚未提供选用一致性统计。", "muted")));
    } else {
      const known = route.with_dedicated - agreement.unknown;
      cards.append(panel("选用与建议入口是否一致", fields([
        ["完全一致", linked(agreement.full)],
        ["部分一致", linked(agreement.partial)],
        ["全部改选", linked(agreement.changed)],
        ["归属未知，无法判断", linked(agreement.unknown)],
        ["完全一致率", studioRate(agreement.full_rate, agreement.full, known)],
      ]), node("p", "只看选用前有专门提示的轮次。所选工作流都属于建议入口时算完全一致，多给的备选不扣分。归属未知的轮次不计入比例。一致率不能判断推荐是否正确。", "muted")));
    }
  }
  const count = n => workflow.observable ? `${n} 项` : "缺观测回执";
  cards.append(panel(`工作流结果 · ${studioVersionScope(result)}`, fields([
    ["有观测回执", `${workflow.observable} 个项目`],
    ["明确选用", count(workflow.selected)],
    ["确认开始", count(workflow.started)],
    ["实际执行", count(workflow.executed)],
    ["首次执行成功", count(workflow.success)],
    ["有复验结果", count(workflow.verified)],
    ["确认里程碑交付", count(workflow.delivered)],
  ]), node("p", "同一任务的同一工作流每阶段只计一次。一次可选多项，复验含未通过。各阶段只看收到的证据，缺记录无法判断是否实际使用。", "muted")));
  if (!route?.versions?.length) return [cards];
  const versions = panel("按 Framework 版本对照",
    table(["版本", "有提交 / 可用项目", "有观测项目", "专门提示占比", "仅通用提示", "无这两类提示", "查阅建议入口", "提示后选用 / 关联选用"],
      route.versions.map(row => {
        const turns = n => row.submissions ? `${n} 轮` : "缺提交记录";
        return [row.framework, `${row.reporting} / ${row.available}`, row.observable,
          row.submissions ? studioRate(row.dedicated_rate, row.dedicated, row.submissions) : "缺提交记录",
          turns(row.general), turns(row.other), row.dedicated ? turns(row.read_suggested) : "—",
          !row.observable ? "缺观测回执" : row.linked ? `${row.with_dedicated} / ${row.linked} 轮` : "无关联选用"];
      })),
    node("p", "专门提示占比按专门提示轮数除以可核实的全部提交轮数计算。普通工程操作也在分母里，不能据此判断制作需求的命中率。最后一列只比较能关联提交的选用，分子为选用前有专门提示的轮数。一个项目可出现在多版，合计按项目去重。", "muted"));
  return [cards, versions];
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
    ? `最早可核对的查阅日期为 ${beijingCalendar.format(gaps.first_read_at * 1000)}（北京时间）。`
    : "本期暂无可核对的查阅记录。";
  const workspaces = (key, title) => studioList(key, title, ["目标项目", "所属团队", "工作区", "事件数", "查阅次数"],
    result[key], row => [row.name, row.team || "未设置团队", node("code", row.workspace), row.events, row.reads]);
  const actions = node("div", null, "actions");
  actions.append(button("核对待认领工作区", () => openIdentity("unclaimed")), button("核对跨组访问", () => openIdentity("cross")));
  return [
    panel("观测缺口", table(["统计范围", "数量", "如何理解"], [
      ["版本待核实", gaps.unknown_version, "缺少可匹配的发布版本。"],
      ["包来源待核实", gaps.unverified, "同版本号的本地包或来源未确认，不能直接套用发布目录。"],
      ["部分覆盖", gaps.partial, "已确认部分能力可用，尚未在所有活跃工作区和版本上覆盖整个目录。"],
      ["仅支持技能", gaps.unsupported, "旧版本尚未包含其他五类制作资料。"],
      ["反馈入口未授权或停用", gaps.unapproved, "仅反映已明确的反馈钩子状态。"],
      ["缺制作体系观测回执", gaps.unobserved, "可能缺授权、版本支持或有效证据，无法据此判断是否采用。"],
      ["未归因动作", gaps.unmatched_actions, "按动作计数，缺少同轮唯一目标时不分摊给技能。"],
    ]), node("p", `项目可能同时存在多种缺口。${earliest}没有原始证据的历史时段无法补算。`, "muted"), actions),
    workspaces("unclaimed", "待认领 · 计入目标项目，按当前归属重算"),
    workspaces("cross_group", "跨组访问 · 不计入目标项目"),
  ];
}

const studioIndicators = [
  { title: "触发率", count: "dedicated", total: "submissions", formula: "专门提示 / 可核实请求", empty: "暂无可核实请求",
    note: "在有专门制作入口的版本中，多少轮 Codex 请求收到了专门制作提示。请求包含普通研发任务，不能据此判断制作需求的命中率。" },
  { title: "激活率", count: "selected", total: "observed", formula: "明确选用 / 可观测提示", empty: "暂无可观测提示",
    note: "提示后同轮明确选用工作流的比例，含改选。只统计提示时已有当日制作观测开启回执的轮次。" },
  { title: "执行率", count: "started", total: "selected", formula: "确认开始 / 明确选用", empty: "暂无可比的选用",
    note: "在已激活的轮次里，多少轮确认开始了所选工作流。开始后可能尚未完成，也可能执行失败。" },
  { title: "项目渗透率", count: "adopted", total: "observable", formula: "实际采用 / 可观测项目", empty: "暂无可观测项目",
    note: "可观测的活跃项目中，有成功执行、评审或交付等采用证据的项目占比。每个项目只计一次，仅查阅或选用不计入。" },
];

/** 卡片、趋势和版本对照共用分子和分母。缺少回执时不使用全部提示或活跃项目补分母。 */
function studioSample(row, { count, total, empty }) {
  const n = row[count], base = row[total];
  if (!base || !Number.isFinite(n)) return { rate: null, value: "—", sample: empty };
  return { rate: n / base, value: studioPercent(n / base), sample: `${n}/${base} ${count === "adopted" ? "个项目" : "轮"}` };
}

/** 同名项目在筛选项和贡献明细中都显示标识，便于对照。 */
function studioProjectNames(projects) {
  const counts = new Map();
  for (const { name } of projects) counts.set(name, (counts.get(name) || 0) + 1);
  return new Map(projects.map(({ id, name }) => [id, counts.get(name) > 1 ? `${name}（${id}）` : name]));
}

/** 只展开该格实际分母内的项目。项目内比例与占全部分子的份额分列，零贡献也保留。 */
function studioContributions(result, row, metric) {
  visitDialog({ kind: "studio", byCategory: !!row.category, id: row.category || row.asset_id, metric: metric.count });
  const { count, total } = metric;
  const projects = row.projects.filter(p => p[total] > 0).sort((a, b) =>
    b[count] - a[count] || b[total] - a[total] || a.name.localeCompare(b.name, "zh-CN"));
  const { value, sample } = studioSample(row, metric);
  const names = studioProjectNames(row.projects);
  const team = studioFilters.team === "__unclaimed__" ? "未设置团队" : studioFilters.team || "全部团队";
  const scope = studioFilters.projects ? `已选 ${studioFilters.projects.length} 个项目` : "全部项目";
  const context = node("p", `近 ${studioFilters.days} 天 · ${team} · ${scope} · Nova ${studioVersionScope(result)}`, "muted");
  const heading = node("h3", `${value} · ${sample}`);
  const adopted = count === "adopted";
  const description = node("p", adopted ? "每个可观测项目只计一次。已采用项目计入分子。" :
    "按贡献轮数排序。项目内比例 = 贡献轮数 ÷ 本项目样本轮数。贡献占比 = 贡献轮数 ÷ 所选范围的总贡献轮数。", "muted");
  const headers = adopted ? ["项目", "团队", "采用情况", "贡献占比"] :
    ["项目", "团队", "贡献轮数", "样本轮数", "项目内比例", "贡献占比"];
  const rows = projects.map(p => {
    const share = row[count] ? studioPercent(p[count] / row[count]) : "—";
    return [names.get(p.id), p.team || "未设置团队", ...(adopted ? [p.adopted ? "已采用" : "未采用"] :
      [p[count], p[total], studioSample(p, metric).value]), share];
  });
  openDialog(`${row.name} · ${metric.title} · 项目贡献`, [context, heading, description, table(headers, rows)],
    { closeOnBackdrop: true });
}

/** 数值和样本数并列。缺少分母或没有独立信号时保留原因，不画零值进度条。 */
function studioComparisonCell(result, row, metric, highlighted) {
  const { value, sample, rate } = studioSample(row, metric);
  if (rate === null) {
    let unsupported;
    if (row.category === "skill" && ["selected", "started"].includes(metric.count)) unsupported = "无独立选用";
    if (row.category && metric.count === "dedicated" && !("submissions" in row)) unsupported = "无独立提示";
    const blank = node("span", unsupported || "—", "muted");
    blank.title = unsupported || sample;
    blank.setAttribute("aria-label", blank.title);
    return blank;
  }
  const available = row.projects?.length;
  const cell = available
    ? button(null, () => studioContributions(result, row, metric), "studio-comparison-cell")
    : node("div", null, "studio-comparison-cell");
  if (available) {
    cell.setAttribute("aria-label", `${row.name} · ${metric.title} ${value}，${sample}，查看项目贡献`);
    cell.setAttribute("aria-haspopup", "dialog");
    cell.title = "查看项目贡献";
  }
  if (highlighted) cell.classList.add("highlight");
  const bar = node("progress");
  bar.value = rate;
  bar.setAttribute("aria-hidden", "true");
  cell.append(node("strong", value), node("small", sample, "muted"), bar);
  return cell;
}

/** 对比表和历史恢复共用同一行的类别、方向及渗透率。 */
function studioComparisonRows(result, byCategory) {
  const comparison = result.comparison;
  if (!comparison) return [];
  return byCategory
    ? result.categories.map(({ category, adopted, observable }) => ({
        category, name: studioCategories[category], adopted, observable, ...comparison.categories[category],
      }))
    : comparison.directions.map(row => ({ ...row, name: studioDirections[row.asset_id] || row.asset_id }));
}

/** 按同一指标比较各行，缺样本排在真实零值之后。同率优先看样本较多的行。 */
function studioComparison(result, metric, byCategory, select) {
  const box = node("div", null, "studio-comparison");
  if (!result.comparison) return node("p", "当前服务尚未提供能力对比，可查看每日趋势或展开详细分析。", "empty");
  const rows = studioComparisonRows(result, byCategory);
  if (!rows.length) return node("p", "所选版本没有专门制作入口，可切换到六类能力查看项目渗透率。", "empty");
  // 排序用原始比值，避免格式化后的百分比掩盖差异。
  const score = row => row[metric.total] ? row[metric.count] / row[metric.total] : -1;
  rows.sort((a, b) => score(b) - score(a) || (b[metric.total] || 0) - (a[metric.total] || 0));
  const grid = table([byCategory ? "能力类别" : "制作方向", ...studioIndicators.map(m => m.title)],
    rows.map(row => [row.name, ...studioIndicators.map(m => studioComparisonCell(result, row, m, m === metric))]));
  const headers = grid.querySelectorAll("th");
  studioIndicators.forEach((m, i) => {
    const header = headers[i + 1];
    if (m === metric) header.setAttribute("aria-sort", "descending");
    const sort = button(m.title, () => select(m), "studio-sort");
    sort.setAttribute("aria-label", `按${m.title}从高到低排列`);
    header.replaceChildren(sort);
  });
  const note = byCategory
    ? "项目技能的触发率看有多少请求匹配到任一技能，制作工作流看有多少请求收到专门制作提示。其余四类没有独立提示。激活率看可观测制作提示后同轮选用该类的比例。"
    : "同一轮可触发多个方向。激活看提示后是否选用本方向的工作流，执行看是否开始所选工作流。项目渗透率看有成功执行或里程碑交付的项目占比。";
  box.append(node("p", note, "muted"), grid);
  if (byCategory) box.append(node("p", "执行率只跟踪同轮选用的同一条目。工作流看开始，品类卡看实验或试玩，评审看执行，角色和模板看交付确认。项目渗透率沿用能力清单的采用标准。", "muted"));
  return box;
}

/** 在每日趋势页签查看所选总指标，不把缺少样本的日期画成零。 */
function studioDaily(daily, metric) {
  const box = node("div");
  box.append(node("h3", `每日${metric.title}`), node("p", metric.note, "muted"));
  const points = daily.map(row => ({ date: row.date, ...studioSample(row, metric) }));
  const latest = points.filter(point => point.rate !== null).at(-1);
  if (!latest) {
    box.append(node("p", daily.length ? `${studioNoRate}，${metric.empty}。` : "当前服务尚未提供每日趋势。", "empty"));
    return box;
  }
  const series = points.map(point => ({
    date: point.date, selected: point === latest,
    label: `${point.date} · ${metric.title} ${point.value} · ${point.sample}`,
    bars: point.rate === null ? {} : { [point.rate ? "studio-bar" : "studio-zero"]: point.rate },
  }));
  const peak = Math.max(...points.map(point => point.rate ?? 0));
  const ceiling = [.03, .06, .15, .3, .6, 1].find(limit => peak <= limit) ?? 1;
  box.classList.add("studio-daily");
  box.append(...dailyPlot(series, ceiling, value => usagePercent.format(value)),
    node("p", "按 UTC 日统计，短横线表示 0%，空白表示没有可比样本。点击上方指标切换趋势，悬停或点按日期查看样本数。", "muted"));
  return box;
}

/** 顶部卡片切换对比表排序或每日趋势，切换分组和刷新数据时沿用当前指标。 */
function studioOverview(result) {
  const route = result.routing;
  const after = route?.after_hint;
  const row = { submissions: route?.submissions, dedicated: route?.dedicated, observed: after?.observed,
    selected: after?.selected, started: after?.started, observable: result.observable, adopted: result.adopted };
  const totals = node("div", null, "usage-analysis-totals studio-indicators");
  totals.setAttribute("role", "group");
  totals.setAttribute("aria-label", "选择能力排序或每日趋势指标");
  const tabs = node("div", null, "usage-analysis-dimensions studio-views");
  tabs.setAttribute("role", "group");
  tabs.setAttribute("aria-label", "选择能力对比或每日趋势");
  const views = [["directions", "九个制作方向"], ["categories", "六类能力"], ["daily", "每日趋势"]];
  const body = node("div");
  const instruction = node("span", null, "muted");
  const heading = node("div", null, "usage-analysis-controls studio-comparison-heading");
  heading.append(tabs, instruction);
  const controls = views.map(([key, title]) => button(title, () => {
    studioFilters.comparison = key;
    select(studioIndicators.find(metric => metric.count === studioFilters.metric));
  }));
  tabs.append(...controls);
  const tiles = studioIndicators.map(metric => {
    const { value, sample } = studioSample(row, metric);
    const tile = button(null, () => select(metric), "usage-analysis-metric studio-indicator");
    tile.setAttribute("aria-description", metric.note);
    tile.append(node("span", metric.title), node("strong", value), node("small", sample), node("span", metric.formula));
    return tile;
  });
  /** 只切换当前响应中的视图，保留按钮焦点，无需再次查询。 */
  function select(metric) {
    studioFilters.metric = metric.count;
    tiles.forEach((tile, i) => tile.setAttribute("aria-pressed", String(studioIndicators[i] === metric)));
    const key = studioFilters.comparison;
    controls.forEach((control, i) => control.setAttribute("aria-pressed", String(key === views[i][0])));
    instruction.textContent = key === "daily" ? "" : `按${metric.title}从高到低排列。点击表头排序，点击数值查看项目贡献。— 表示暂无可比样本。`;
    body.replaceChildren(key === "daily" ? studioDaily(result.overview?.daily || [], metric)
      : studioComparison(result, metric, key === "categories", sortByHeader));
  }
  /** 表头排序会重建行和表头，键盘焦点留在刚操作的列。 */
  function sortByHeader(metric) {
    select(metric);
    body.querySelector(".studio-comparison").querySelectorAll("button")[studioIndicators.indexOf(metric)]
      .focus({ preventScroll: true });
  }
  totals.append(...tiles);
  enableTableHints(totals);
  select(studioIndicators.find(metric => metric.count === studioFilters.metric) || studioIndicators[0]);
  const context = [result.active
    ? `${result.active} 个活跃项目中，${route?.reporting ?? "—"} 个有可核实请求，${result.observable ?? "—"} 个有制作观测记录。`
    : "所选范围内暂无活跃项目。"];
  if (after?.missing) {
    context.push(`${route.dedicated} 轮提示中，${after.missing} 轮缺少提示时的观测记录` +
      (after.selected_without_observation ? `（其中 ${after.selected_without_observation} 轮有选用回执）` : "") +
      "，未计入激活率和执行率。");
  } else if (route?.dedicated && !after) {
    context.push("当前服务尚未提供提示后的选用和开始记录。");
  }
  const parts = [totals, node("p", context.join(""), "muted"), panel(null, heading, body)];
  const versions = result.overview?.versions || [];
  if (versions.length > 1) {
    parts.push(panel("Nova 版本对比", table(["版本", ...studioIndicators.map(metric => metric.title)],
      versions.map(version => [version.framework, ...studioIndicators.map(metric => {
        const { rate, value, sample } = studioSample(version, metric);
        return rate === null ? "—" : `${value} · ${sample}`;
      })])), node("p", "按请求或使用发生时的版本统计。横线表示没有可比样本，升级过的项目可出现在多个版本中。", "muted")));
  }
  return parts;
}

/** 默认收起详细分析，筛选或后台刷新时保留用户展开状态和分区。 */
function studioSummary(result) {
  const details = node("details", null, "studio-details");
  details.open = studioFilters.expanded;
  details.addEventListener("toggle", () => {
    if (details.isConnected) studioFilters.expanded = details.open;
  });
  const summary = node("summary", "详细分析");
  details.append(summary);
  const tabs = node("div", null, "usage-analysis-dimensions");
  tabs.setAttribute("role", "group");
  tabs.setAttribute("aria-label", "制作体系统计内容");
  const body = node("div");
  const sections = [
    ["assets", "能力清单", studioAssets], ["routing", "入口与选用", studioRouting], ["projects", "项目与团队", studioProjects],
    ["delivery", "交付与评审", studioDelivery], ["gaps", "观测缺口", studioGaps],
  ];
  summary.append(node("span", " · " + sections.map(([, title]) => title).join("、"), "muted"));
  const controls = sections.map(([key, title]) => button(title, () => {
    if (key === studioFilters.section) return;
    pushVisit(view, workbenchDetail);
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
  details.append(tabs, body, node("p", "活跃项目有心跳、快照或有效使用记录。入口查阅及角色使用不得用于个人绩效。", "muted"));
  return [...studioOverview(result), details];
}

/** 全部用 null 表示，清空用空数组表示。部分选择固定为勾选值，切换范围后不自动扩选。 */
function studioPicker(title, key, optionLabel) {
  const selection = { all: studioFilters[key] === null, values: new Set(studioFilters[key]) };
  let options = [];
  const picker = multiSelectFilter(title, selection, optionLabel, () => {
    studioFilters[key] = selection.all && !selection.values.size ? null : options.filter(v => usageMatches(selection, v));
    for (const id of listPages.keys()) if (id.startsWith("studio-")) resetListPage(id);
    paintLists();
  }, key === "projects" ? "全部项目" : "全部版本");
  return {
    field: picker.field,
    update(values) {
      selection.all = studioFilters[key] === null;
      selection.values = new Set(studioFilters[key]);
      options = [...new Set([...values, ...selection.values])];
      picker.setOptions(options);
      picker.sync();
    },
  };
}

/** 团队筛选联动项目，版本按当前范围提供。过期请求不得覆盖选项和统计。 */
function studioPage() {
  const box = node("div", null, "studio-page");
  const toolbar = node("div", null, "toolbar");
  const result = node("div");
  const teamKey = project => project.team || "__unclaimed__";
  const period = control("时间", studioFilters.days, usagePeriods.map(value => [value, `近 ${value} 天`]), value => {
    studioFilters.days = Number(value);
    paintLists();
  });
  const team = control("团队", "", [], value => {
    studioFilters.team = value;
    studioFilters.projects = null;
    syncProjects();
    paintLists();
  });
  let names = new Map();
  const project = studioPicker("项目", "projects", id => names.get(id) || id);
  const available = new Set();
  const framework = studioPicker("Nova 版本", "frameworks", version =>
    studioVersion(version) + (available.has(version) ? "" : "（暂无记录）"));
  /** 切换范围后即使没有对应版本也保留选择，避免静默扩大到全部版本。 */
  function syncFrameworks(versions) {
    available.clear();
    for (const value of versions) available.add(value);
    framework.update(versions);
  }
  syncFrameworks(studioFilters.frameworks || []);
  toolbar.append(period, team, project.field, framework.field);
  /** 屏蔽、归属更正或筛选变动后清除失效的项目选项。 */
  function syncProjects() {
    const teams = [...new Set(data.projects.map(teamKey))].sort();
    if (!teams.includes(studioFilters.team)) studioFilters.team = "";
    team.syncOptions([["", "全部团队"], ...teams.map(key => [key, key === "__unclaimed__" ? "未设置团队" : key])], studioFilters.team);
    const projects = data.projects.filter(p => !studioFilters.team || studioFilters.team === teamKey(p));
    names = studioProjectNames(projects);
    if (studioFilters.projects) studioFilters.projects = studioFilters.projects.filter(id => names.has(id));
    project.update(names.keys());
  }
  syncProjects();
  box.append(toolbar, result);
  let revision = 0;
  paintLists = async ({ background = false } = {}) => {
    const run = ++revision;
    if (background) syncProjects();
    if (studioFilters.projects?.length === 0 || studioFilters.frameworks?.length === 0) {
      result.replaceChildren(node("p", "请至少选择一个项目和一个 Nova 版本。", "empty"));
      return;
    }
    if (!background) result.replaceChildren(node("p", "正在汇总制作体系使用情况…", "empty"));
    try {
      const response = await request(studioPath());
      if (run !== revision || !box.isConnected) return;
      const selected = response.selected_frameworks || (response.framework ? [response.framework] : []);
      if (JSON.stringify(selected) !== JSON.stringify(studioFilters.frameworks || [])) {
        throw new Error("服务未按所选 Nova 版本返回统计，请刷新后重试。");
      }
      syncFrameworks(response.frameworks || []);
      replaceResults(result, ...studioSummary(response));
    } catch (error) {
      if (background && run === revision && box.isConnected) throw error;
      if (run === revision && box.isConnected) result.replaceChildren(node("p", error.message, "error"), button("重试", () => paintLists()));
    }
  };
  return box;
}

/* ================= 设置：凭据、磁盘与项目维护 ================= */

/** 确认删除前指出实际作用范围，项目级操作始终带项目标识。 */
function identityRemoval(kind, row) {
  if (kind === "member") return ["删除成员", row.reporter,
    `确定删除成员「${row.reporter}」吗？\n\n移除该成员的别名、角色、分组和署名关联，重新判断 ${row.workspace_count} 个工作区的归属。保留工作区和历史上报。收到新的同名上报后会重新登记。`];
  if (kind === "workspace") return ["删除工作区", row.project + " " + row.workspace,
    `确定从「${row.project}」删除工作区吗？\n项目标识 ${row.project_id}\n工作区 ${row.workspace}\n\n删除名册记录、绑定和署名样本，保留历史上报和上报凭据。收到新上报后会重新登记。`];
  if (kind === "team") return ["删除团队", row.name,
    `确定删除团队「${row.name}」吗？\n\n${row.projects.length} 个项目和 ${row.members.length} 名成员将解除分组，保留项目、成员和历史上报。`];
  if (kind === "project") return ["删除项目", `${row.name}（${row.id}）`, projectDeletionMessage(row.name, row.id)];
  return ["删除关联", `${row.reporter} → ${row.project}`,
    `确定解除「${row.reporter}」对「${row.project}」的跨组关联吗？\n项目标识 ${row.project_id}\n\n${row.workspaces.length} 个工作区将转为待认领，暂停自动绑定。成员、工作区和上报都保留。相关使用记录将重新计入项目统计。`];
}

/** 同一份名册确认文案和版本校验用于设置页及项目内的快捷编辑。 */
function identityActions(kind, row, onDeleted, onRetry, edit) {
  const [title, target, message] = identityRemoval(kind, row);
  const box = node("div", null, "identity-actions");
  const error = node("p", "", "error");
  error.hidden = true;
  error.setAttribute("role", "alert");
  const retry = button("刷新名册", onRetry, "link");
  retry.hidden = true;
  const remove = button(title, async () => {
    if (remove.disabled || !window.confirm(message)) return;
    const buttons = (box.closest("dialog") || byId("detail-body")).querySelectorAll("button");
    for (const item of buttons) item.disabled = true;
    let deleted = false;
    try {
      if (kind === "project") {
        await request(`/api/maintainer/projects/${encodeURIComponent(row.id)}?revision=${row.delete_revision}`, undefined, "DELETE");
      } else {
        const key = kind === "workspace" ? { project_id: row.project_id, workspace: row.workspace }
          : kind === "cross-group" ? { project_id: row.project_id, member_id: row.member_id } : { id: row.id };
        await request("/api/maintainer/identity/" + kind, { ...key, revision: row.delete_revision }, "DELETE");
      }
      deleted = true;
      void refresh(true);
      if (box.isConnected && byId("details").open) await onDeleted(box);
    } catch (failure) {
      showError(error, (deleted ? "删除成功，名册刷新失败。 " : "") + failure.message);
      retry.hidden = false;
    } finally {
      for (const item of buttons) item.disabled = false;
      remove.disabled = deleted;
    }
  }, "danger");
  remove.setAttribute("aria-label", `${title} ${target}`);
  if (edit) box.append(edit);
  box.append(remove, error, retry);
  return box;
}

/** 成员有别名时只显示别名，工作区绑定仍用原署名。 */
function memberLabel(member) {
  if (!member?.reporter) return "未识别";
  return member.alias || member.reporter;
}

/** 建组后回到团队名册，无需先给项目或成员分组。 */
function newTeam() {
  const form = node("form", null, "form-grid");
  const [field, input] = textField("团队名称", "name");
  input.required = true;
  const error = node("p", "", "error");
  error.setAttribute("role", "alert");
  error.hidden = true;
  const save = node("button", "创建", "primary");
  const back = () => openIdentity("teams");
  const actions = node("div", null, "actions");
  actions.append(save, button("取消", back));
  form.append(field, error, actions);
  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (save.disabled) return;
    if (!input.value.trim()) return showError(error, "请填写团队名称。");
    save.disabled = true;
    try {
      await request("/api/maintainer/identity/team", { name: input.value.trim() });
      if (form.isConnected && byId("details").open) void back();
    } catch (failure) {
      showError(error, failure.message);
      save.disabled = false;
    }
  });
  openDialog("新建团队", [form]);
  input.focus();
}

/** 名册和历史归类均按需读取，轮询工作台时不扫描使用明细。 */
async function openIdentity(section = "unclaimed") {
  visitDialog({ kind: "identity", section });
  const loading = node("p", "正在读取归属…", "muted");
  openDialog("团队与成员", [loading]);
  try {
    const path = "/api/maintainer/identity";
    let info = await request(path);
    if (!loading.isConnected || !byId("details").open) return;
    const actions = node("div", null, "toolbar");
    for (const [key, title] of [
      ["unclaimed", "待认领"],
      ["teams", "团队与项目"], ["members", "成员"], ["workspaces", "工作区"], ["cross", "跨组访问"],
    ]) actions.append(button(title, () => show(key), key === section ? "primary" : "secondary"));

    function projectLabel(name, id, team) {
      const label = node("div", name);
      if (team) label.append(node("small", team, "muted"));
      if (info.projects.some(p => p.name === name && p.id !== id)) label.append(node("small", id, "muted mono"));
      return label;
    }

    /** 删除后保留所选页签和滚动位置，慢请求不得覆盖后打开的内容。 */
    function controls(kind, row, edit) {
      return identityActions(kind, row, async box => {
        const latest = await request(path);
        if (!box.isConnected || !byId("details").open) return;
        info = latest;
        keepReading(byId("detail-body"), () => show(section));
      }, () => openIdentity(section), edit);
    }

    /** 成员名称按别名展示，修改和删除仍按成员编号定位。 */
    function memberTable(rows) {
      return table(["上报人", "团队", "角色", "归属依据", "最近出现", "操作"], rows.map(m => {
        const project = info.projects.find(p => p.id === m.basis_project);
        const source = m.source === "manual" ? `人工 · ${m.updated_by}`
          : project ? `推导 · ${project.name} 占 ${Math.round(m.confidence * 100)}%` : "待确认";
        return [memberLabel(m), m.team || "未分组", m.role, source, tableTime(m.last_seen),
          controls("member", m,
            button("修改", () => editIdentity(info, m, null, section), "link"))];
      }));
    }

    /** 待认领与工作区页签共用简表，署名样本保留在工作区编号的提示中。 */
    function workspaceTable(rows) {
      const members = new Map(info.members.map(m => [m.id, m]));
      return table(["目标项目", "工作区", "上报人", "上报条数", "最近出现", "操作"], rows.map(w => {
        const id = node("span", w.workspace.slice(0, 10), "mono");
        id.title = [w.workspace, w.os, ...w.evidence.map(e => `${e.reporter} · ${e.source} × ${e.samples}`)].filter(Boolean).join(" / ");
        return [projectLabel(w.project, w.project_id), id, memberLabel(members.get(w.resolved_id) || w), w.events,
          tableTime(w.last_seen), controls("workspace", w,
            button("绑定", () => editIdentity(info, null, w, section), "link"))];
      }));
    }

    /** 保留当前名册页签，切换时只使用本次读取的成员和关联关系。 */
    function show(key) {
      if (key !== section) visitDialog({ kind: "identity", section: key });
      section = key;
      const pending = info.unclaimed;
      actions.children[0].textContent = `待认领 · ${pending.workspaces.length} 个工作区`;
      [...actions.children].forEach((btn, i) => {
        btn.className = ["unclaimed", "teams", "members", "workspaces", "cross"][i] === key ? "primary" : "secondary";
      });
      const content = [actions, node("p", "跨组使用单独统计，待认领记录计入目标项目。调整归属后，历史统计也会更新。", "muted")];
      if (key === "teams") {
        const heading = node("div", null, "team-heading");
        heading.append(node("h3", "团队名册"), button("新建团队", newTeam, "primary"));
        content.push(heading, table(["团队", "项目", "成员", "操作"], info.teams.map(t => [t.name,
          info.projects.filter(p => p.team_id === t.id).map(p => p.name).join("、") || "—",
          info.members.filter(m => m.team_id === t.id).map(memberLabel).join("、") || "—",
          controls("team", t)])));
      }
      if (key === "unclaimed" || key === "teams") {
        const projects = key === "teams" ? info.projects : pending.projects;
        content.push(node("h3", "项目归属"), table(["项目", "团队", "操作"], projects.map(p => [
          projectLabel(p.name, p.id), teamControl(p, () => openIdentity(section)),
          controls("project", p)])));
      }
      if (key === "unclaimed" || key === "members") {
        content.push(node("h3", "成员归属"), memberTable(key === "members" ? info.members : pending.members));
      }
      if (key === "unclaimed" || key === "workspaces") {
        content.push(node("h3", "工作区归属"), workspaceTable(key === "workspaces" ? info.workspaces : pending.workspaces));
      }
      if (key === "cross") {
        content.push(node("p", "同一次 Action 合并为一条使用记录，开发与 Play 分开计数。删除关联后，相关工作区转入待认领。", "muted"),
          table(["上报人 / 团队", "目标项目 / 团队", "工作区", "使用条数", "开发", "Play", "最近使用", "最近出现", "操作"],
            info.cross_group.map(row => {
              const reporter = node("div", memberLabel(info.members.find(m => m.id === row.member_id) || row));
              reporter.append(node("small", row.member_team, "muted"));
              return [reporter, projectLabel(row.project, row.project_id, row.project_team),
              row.workspaces.length, row.count, row.development_calls, row.play_calls, tableTime(row.last_used), tableTime(row.last_seen),
              controls("cross-group", row)];
            })));
      }
      openDialog("团队与成员", content);
    }
    show(section);
  } catch (failure) {
    loading.textContent = failure.message;
  }
}

/** 从名册编辑后返回原页签。 */
function editIdentity(info, member, workspace, section) {
  const back = () => openIdentity(section);
  openDialog(member ? `成员 · ${memberLabel(member)}` : `工作区 · ${workspace.project}`,
    [identityForm(info, member, workspace, back, back)]);
}

/** 名册和项目详情共用编辑前的值，别名不参与绑定，空绑定恢复自动判断。 */
function identityForm(info, member, workspace, back, saved) {
  const form = node("form", null, "form-grid");
  const error = node("p", "", "error");
  error.setAttribute("role", "alert");
  error.hidden = true;
  const save = node("button", "保存", "primary");
  let payload;
  if (member) {
    const [aliasField, alias] = textField("成员别名，留空显示原署名", "alias", member.alias || "");
    alias.placeholder = member.reporter;
    const [box, team] = textField("团队名称，留空保持待认领", "team", member.team);
    const choices = node("datalist");
    choices.id = "known-teams";
    for (const t of info.teams) choices.append(new Option(t.name, t.name));
    team.setAttribute("list", choices.id);
    const role = control("角色", member.role || "", [["", "未指定"], ...["程序", "策划", "美术"].map(name => [name, name])]);
    form.append(aliasField, box, choices, role, node("p",
      "单独改别名只影响显示。其余情况下，保存会固定该成员在所有项目中的团队归属。", "muted"));
    payload = () => {
      const changes = { id: member.id, previous_reporter: member.reporter, team: team.value.trim(),
        role: role.querySelector("select").value, previous_team: member.team, previous_role: member.role || "" };
      if (alias.value.trim() !== (member.alias || "")) {
        changes.alias = alias.value.trim();
        changes.previous_alias = member.alias || "";
      }
      return changes;
    };
  } else {
    const [binding, reporter] = textField("绑定上报人，留空恢复自动判断", "reporter", workspace.manual_reporter || "", 262);
    const members = node("datalist");
    members.id = "known-members";
    for (const m of info.members) members.append(new Option([m.alias, m.team || "未分组"].filter(Boolean).join(" · "), m.reporter));
    reporter.setAttribute("list", members.id);
    form.append(node("p", workspace.workspace, "mono"), binding, members,
      node("p", workspace.binding_paused ? "已解除跨组关联，自动绑定已暂停。填写上报人重新绑定，或留空保存以恢复自动判断。"
        : "选择已有成员或填写新署名即可绑定。绑定会影响该工作区全部历史。", "muted"));
    payload = () => ({ project_id: workspace.project_id, workspace: workspace.workspace,
      reporter: reporter.value, previous_reporter: workspace.manual_reporter || "", previous_paused: !!workspace.binding_paused });
  }
  const actions = node("div", null, "actions");
  actions.append(save, button("取消", back));
  form.append(error, actions);
  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (save.disabled) return;
    const changes = payload();
    const buttons = (form.closest("dialog") || form).querySelectorAll("button");
    for (const item of buttons) item.disabled = true;
    try {
      await request("/api/maintainer/identity/" + (member ? "member" : "workspace"), changes);
      if (form.isConnected && byId("details").open) void saved();
      void refresh(true);
    } catch (failure) {
      showError(error, failure.message);
    } finally {
      for (const item of buttons) item.disabled = false;
    }
  });
  return form;
}

const remoteScopes = { analysis: "远程分析（只读）", manage: "远程维护（读写）" };

function tokenScopes() {
  return [["", "请选择权限"], ...Object.entries(remoteScopes).map(([key, name]) => ["@" + key, name]),
    ["*", "全局只读（内部）"], ...data.projects.map(p => [p.id, p.name + " · 仅本项目摘要"])];
}

function settingsPage() {
  paintUnreadList = null;
  disk.previewing = false;
  const box = node("div", null, "settings-page");
  const quick = node("div", null, "settings-grid");
  quick.append(
    panel("团队与成员", node("p", "管理团队、项目、成员和工作区，处理待认领和跨组访问。", "muted"),
      button("管理归属", () => openIdentity(), "secondary")),
    panel("项目与屏蔽", node("p", "项目登记、团队分组与屏蔽在项目栏目中维护。", "muted"),
      button("打开项目栏目", () => openView("projects"), "secondary")),
  );
  let tokenPanel = panel("API 凭据", node("p", "正在读取…", "muted"));
  const calendar = workCalendar();
  box.append(quick, calendar.element, tokenPanel, diskSection());
  let run = 0;
  async function loadTokens() {
    const current = ++run;
    const tokens = await renderTokens();
    if (!tokenPanel.isConnected || current !== run) return;
    const list = tokenPanel.querySelector(".token-panel");
    const fresh = tokens.querySelector(".token-panel");
    // 只替换凭据列表。保留正在填写的名称、读取范围和只显示一次的明文。
    if (list && fresh) list.lastElementChild.replaceWith(fresh.lastElementChild);
    else if (!list) {
      tokenPanel.replaceWith(tokens);
      tokenPanel = tokens;
    }
  }
  paintLists = ({ background = false, manual = false } = {}) => {
    const scope = tokenPanel.querySelector(".token-create select");
    if (scope) scope.parentElement.syncOptions(tokenScopes(), scope.value);
    if (!background || manual) {
      void loadTokens();
      if (manual) void loadDisk();
      return calendar.load();
    }
    calendar.update(data.patrol, data.calendar_warning);
  };
  return box;
}

/** 日历日期由服务端决定，浏览器只按北京时间定位今天。 */
function workCalendar() {
  const status = node("div", null, "patrol-status");
  const warning = node("p", null, "calendar-warning");
  warning.hidden = true;
  const controls = node("div", null, "calendar-controls");
  const monthGrid = node("div", null, "calendar-month");
  const schedule = node("div", null, "calendar-schedule");
  const info = node("div", null, "calendar-info");
  const grid = node("div", null, "calendar-layout");
  const element = panel("工作日历与巡检", warning, status, grid);
  const error = node("p", null, "error");
  error.hidden = true;
  schedule.append(controls, monthGrid);
  grid.append(schedule, info);
  element.append(error);
  let year, month, calendar, run = 0;
  function update(patrol, message) {
    showError(warning, message);
    if (!patrol) return;
    const frequency = seconds => seconds % 60 ? `${seconds} 秒` : `${seconds / 60} 分钟`;
    const duration = ms => Number.isFinite(ms) ? ` · 耗时 ${usageNumber.format(ms)} 毫秒` : "";
    const metrics = [
      ["心跳检查", "每 " + frequency(patrol.heartbeat_check_seconds), stamp(patrol.heartbeat_at) + duration(patrol.heartbeat_ms)],
      ["完整巡检", "每 " + frequency(patrol.interval_seconds), stamp(patrol.full_at) + duration(patrol.full_ms)],
      ["心跳预警", `${patrol.warning_seconds / 3600} 个工作小时`, "从最近一次心跳开始累计"],
      ["疑似断流", `${patrol.stale_seconds / 3600} 个工作小时`, "结合其他活动区分原因"],
    ];
    replaceResults(status, ...metrics.map(([label, value, detail]) => {
      const item = node("div");
      item.append(node("span", label), node("strong", value), node("small", detail));
      return item;
    }));
  }
  function showMonth() {
    const today = beijingCalendar.format(new Date(data.server_time * 1000));
    const selected = calendar.days.filter(row => Number(row.day.slice(5, 7)) === month);
    if (!selected.length) {
      monthGrid.replaceChildren();
      info.replaceChildren(node("p", `${year} 年的安排尚未核实，暂不累计缺失日期的工作时长。`, "muted"));
      return;
    }
    const rows = Array.from("一二三四五六日", day => node("span", day, "weekday"));
    const count = selected.filter(row => row.hours).length;
    const legend = node("div", null, "calendar-legend");
    legend.append(pill("放假", "success"), pill("调休上班", "warning"), pill("春节提前放假", "info"));
    const changes = node("ul", null, "calendar-changes");
    for (const row of selected) {
      const special = row.spring_early || !["工作日", "周末"].includes(row.national);
      const label = row.spring_early ? "春节提前放假" : row.national;
      const tone = row.spring_early ? "early" : special ? (row.hours ? "extra" : "holiday") : row.hours ? "" : "weekend";
      const day = node("time", Number(row.day.slice(-2)), tone);
      day.dateTime = row.day;
      day.title = `${row.day} · ${label} · ${row.hours || "休息"}`;
      day.setAttribute("aria-label", day.title);
      if (today === row.day) day.setAttribute("aria-current", "date");
      if (rows.length === 7) day.style.gridColumnStart = new Date(row.day + "T00:00:00Z").getUTCDay() || 7;
      if (special) {
        const key = row.spring_early ? "提前" : row.hours ? "班" : "休";
        day.append(node("small", key));
        const previous = changes.lastElementChild;
        const d = Number(row.day.slice(-2));
        if (previous?.dataset.label === label && Number(previous.dataset.last) === d - 1) {
          previous.dataset.last = String(d);
          previous.textContent = `${month} 月 ${previous.dataset.first}–${d} 日 · ${label}`;
        } else {
          const entry = node("li", `${month} 月 ${d} 日 · ${label}`);
          Object.assign(entry.dataset, { label, first: d, last: d });
          changes.append(entry);
        }
      }
      rows.push(day);
    }
    monthGrid.replaceChildren(...rows);
    info.replaceChildren(node("h3", `${month} 月 · ${count} 个工作日`),
      node("p", `北京时间 ${calendar.hours.replace(",", "、")}`), legend,
      changes.childElementCount ? changes : node("p", "本月无额外放假或补班。", "muted"),
      node("p", "午休、下班和休息日不计入预警与断流时间，调休上班按工作日计算。", "muted"));
    if (calendar.source && /^https:\/\/(?:[\w-]+\.)*gov\.cn\//i.test(calendar.source)) {
      const source = node("a", "国家节假日安排");
      source.href = calendar.source;
      source.target = "_blank";
      source.rel = "noopener noreferrer";
      info.append(source);
    }
    if (calendar.updated_at) info.append(node("small", "日历更新于 " + stamp(calendar.updated_at), "muted"));
  }
  async function load(value = year) {
    const current = ++run;
    showError(error, "");
    try {
      const result = await request("/api/maintainer/work-calendar" + (value ? "?year=" + value : ""));
      if (run !== current || !element.isConnected) return;
      calendar = result;
      year = result.year;
      month ??= Number(beijingCalendar.format(new Date(data.server_time * 1000)).slice(5, 7));
      update(result.patrol, result.warning);
      const years = [...new Set([...result.years, year])].sort();
      replaceResults(controls, control("年份", year, years.map(y => [y, y + " 年"]), load),
        control("月份", month, Array.from({ length: 12 }, (_, i) => [i + 1, (i + 1) + " 月"]), chosen => {
          month = Number(chosen);
          showMonth();
        }));
      showMonth();
    } catch (failure) {
      if (run !== current || !element.isConnected) return;
      if (year) controls.querySelector("select").value = year;
      showError(error, failure.status === 404 ? "当前服务暂未提供工作日历。" : failure.message);
    }
  }
  return { element, load, update };
}

/** 项目列表与总览均按事件发生时间判断近 24 小时活跃，切换筛选时只刷新表格。 */
function projectsPage() {
  const toolbar = node("div", null, "toolbar project-toolbar");
  const list = projectReportList("projects", "项目", projectListFilters, project =>
    (filters.projectActivity !== "24h" || activeProject(project)) &&
    (!unreadOnly.has("projects") || unreadRows.projects?.has(project.id)));
  toolbar.append(filter("projectActivity", "活跃时间", [["", "全部项目"], ["24h", "过去 24 小时有活动"]],
    () => list.paint({ reset: true })), unreadFilter("projects", list.paint));
  const screened = paginatedList("screenedProjects", "已屏蔽项目", 10,
    (page, size) => localListPage(data.screened_projects || [], page, size), screenedProjectRows);
  const caption = node("p", null, "muted");
  paintLists = (options) => {
    caption.textContent = `近 24 小时采集项目快照 ${usageNumber.format(data.snapshot_count_24h)} 份`;
    list.paint(options);
    screened.paint(options);
  };
  paintUnreadList = list.paint;
  toolbar.append(list.controls);
  return [
    panel("当前项目", toolbar, caption, list.element),
    panel("已屏蔽项目", node("p", "屏蔽期间保留上报，解除屏蔽后恢复显示和统计。删除项目会清除该项目的上报，无法撤销。", "muted"), screened.element),
  ];
}

/** 只处理打开弹窗时这组已有的编号，范围不跟随轮询或组内翻页变化。 */
function openCompilationBatch(group, through, onSaved) {
  const candidates = group.members.filter(item => !item.duplicate_of);
  const excluded = group.members.length - candidates.length;
  const byCode = new Map();
  for (const item of candidates) {
    const code = item.code.startsWith("unity.") ? item.code.split(".")[1] : item.code;
    if (!byCode.has(code)) byCode.set(code, []);
    byCode.get(code).push(item);
  }
  let selected = candidates;
  const context = node("div", null, "compilation-scope");
  context.append(node("strong", group.name), node("span", `工作区 ${group.workspace} · ${compilationTime(group.compilation)}`));
  const range = control("处理范围", "", [
    ["", `本组全部 · ${candidates.length} 个问题（含所有页）`],
    ...[...byCode].map(([code, items]) => [code, `${code} · ${items.length} 个问题`]),
  ], code => {
    selected = byCode.get(code) || candidates;
    updateScope();
  });
  const hint = node("p", null, "muted");
  const editor = issueForm(null, data.assignees, async (changes, form) => {
    const issues = selected.map(({ id, revision }) => ({ id, revision }));
    const compilation = { project_id: group.project_id, through };
    const recurred = selected.filter(item => item.recurred).length;
    if (changes.status === "closed" && recurred) {
      if (!window.confirm(`其中 ${recurred} 个问题在处理后有新记录。确认已核对这些新记录并保持已处理？`)) return;
      compilation.confirm_recurred = true;
    }
    const ids = issues.flatMap(({ id }) => unreadRows.issues?.get(String(id)) || []).filter(id => id <= through);
    const receipt = detailReceipt("issues", null, ids);
    const result = await request("/api/maintainer/issues/batch", { action: "update", issues, changes, compilation });
    if (!receipt.current()) return;
    receipt.confirm();
    if (form.isConnected && byId("details").open) byId("details").close();
    const message = `${group.name} · 已更新 ${result.count} 个问题。`;
    if (onSaved) onSaved(message);
    else void refresh(true);
    const notice = node("div", message, "issue-batch-result");
    notice.setAttribute("role", "status");
    byId("page-actions").append(notice);
    setTimeout(() => notice.remove(), 4500);
  });
  function updateScope() {
    const shared = selected.filter(item => item.projects > 1).length;
    hint.textContent = "仅更新本次列表中的问题，保存后所选问题将标为已读。" +
      (excluded ? `已排除 ${excluded} 个已合并的问题。` : "") +
      (shared ? `其中 ${shared} 个编号涉及多个项目，处理结果对这些项目同时生效。` : "");
    editor.save.textContent = `保存 ${selected.length} 个问题`;
  }
  updateScope();
  editor.form.prepend(context, range, hint);
  openDialog("批量处理编译问题", [editor.form], { closeOnBackdrop: true, hasEdits: editor.hasEdits });
}

/** 本页选择随表格一起重建，批处理只提交用户看到并勾选的版本。 */
function selectableIssueRows(items, onSaved, selectLabel = "全选本页") {
  if (!items.length) return issueRows(items);
  if (items.some(item => item.members)) {
    return issueSections(items, other => selectableIssueRows(other, onSaved, "全选本页其他问题"), onSaved);
  }
  const wrapper = node("div", null, "issue-selection");
  const bar = node("div", null, "issue-batch-bar");
  const all = node("input");
  all.type = "checkbox";
  const label = node("label");
  label.append(all, selectLabel);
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
      const ids = issues.flatMap(({ id }) => unreadRows.issues?.get(String(id)) || []);
      const receipt = detailReceipt("issues", null, ids);
      const result = await request("/api/maintainer/issues/batch", { action: "update", issues, changes });
      if (!receipt.current()) return;
      receipt.confirm();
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
    const ids = issues.flatMap(({ id }) => unreadRows.issues?.get(String(id)) || []);
    const receipt = detailReceipt("issues", null, ids);
    try {
      const result = await request("/api/maintainer/issues/batch", { action: "delete", issues });
      if (receipt.current()) receipt.confirm();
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

/** 最近历史按问题展示最后一次处理，只提供详情入口，不参与上方的批量选择。 */
function recentIssueRows(issues) {
  if (!issues.length) return node("p", "暂无符合条件的已处理问题", "empty");
  return table(["问题", "处理记录", "状态", "处理人", "处理时间"], issues.map(item => [
    issueTitle(item), node("span", item.note || "—", "recent-issue-note"), issueStatus(item),
    item.actor, preciseStamp(item.handled_at),
  ]));
}

/** 将筛选条件和排序一起交给服务端查询问题。 */
function issuesPage() {
  const fields = node("div", null, "issue-filter-fields");
  const options = node("div", null, "issue-filter-options");
  const search = node("label", "搜索问题");
  const input = node("input");
  input.type = "search";
  input.placeholder = "编号、模块或标题";
  input.value = filters.search;
  const receipt = node("p", "", "muted");
  receipt.hidden = true;
  receipt.setAttribute("role", "status");
  const scope = () => ({ q: filters.search.trim(), project: filters.issueProject });
  const recent = node("div", null, "recent-issues");
  let recentTimer, recentRun = 0;

  /** 历史单独处理失败与过期响应，重试不重置主列表的勾选。 */
  function paintRecent({ background = false, delay = 0 } = {}) {
    const run = ++recentRun;
    clearTimeout(recentTimer);
    if (!background) recent.replaceChildren(node("p", "正在读取最近历史…", "empty"));
    recentTimer = setTimeout(async () => {
      if (!recent.isConnected) return;
      try {
        const result = await request(`/api/maintainer/issues/recent?${new URLSearchParams(scope())}`);
        if (run === recentRun && recent.isConnected) replaceResults(recent, recentIssueRows(result.issues));
      } catch (error) {
        if (run !== recentRun || !recent.isConnected) return;
        recent.replaceChildren(node("p", error.message, "error"), button("重试", () => paintRecent()));
      }
    }, delay);
  }

  /** 只有范围、数据或处理结果变化时才同时刷新两张表。 */
  function paintScope(options) {
    list.paint(options);
    paintRecent(options);
  }

  const list = paginatedList("issues", "问题", 50, (page, size) => remoteListPage("issues", {
    ...scope(), group: filters.issueGroup, sort: filters.issueSort, status: filters.status,
    include_recurred: filters.status === "open" && filters.includeRecurred ? "1" : "0",
  }, page, size, unreadOnly.has("issues")), items => selectableIssueRows(items, message => {
    if (!receipt.isConnected) return;
    receipt.textContent = message;
    receipt.hidden = false;
    paintScope();
  }));
  input.addEventListener("input", () => {
    filters.search = input.value;
    paintScope({ reset: true, delay: 180 });
  });
  search.append(input);
  const applyFilters = () => list.paint({ reset: true });
  const recurrences = node("label", null, "unread-filter");
  const include = node("input");
  include.type = "checkbox";
  include.checked = filters.includeRecurred;
  recurrences.hidden = filters.status !== "open";
  recurrences.append(include, "包含处理后新增记录");
  include.addEventListener("change", () => {
    filters.includeRecurred = include.checked;
    applyFilters();
  });
  const project = filter("issueProject", "项目", [], () => paintScope({ reset: true }));
  fields.append(search, project,
    filter("status", "状态", [["", "全部"], ...Object.entries(statusNames)], () => {
      include.checked = filters.includeRecurred = false;
      recurrences.hidden = filters.status !== "open";
      applyFilters();
    }), filter("issueSort", "排序", sortOptions, applyFilters),
    filter("issueGroup", "显示", [["compilation", "合并编译诊断"], ["", "按编号 · 批量处理"]], applyFilters));
  options.append(recurrences, unreadFilter("issues", list.paint));
  paintUnreadList = list.paint;
  paintLists = options => {
    const nameCounts = new Map();
    for (const { name } of data.projects) nameCounts.set(name, (nameCounts.get(name) || 0) + 1);
    const choices = data.projects.map(({ id, name }) => [id, nameCounts.get(name) > 1 ? `${name}（${id}）` : name]);
    if (filters.issueProject && !choices.some(([id]) => id === filters.issueProject)) {
      filters.issueProject = "";
      resetListPage("issues");
    }
    project.syncOptions([["", "全部项目"], ...choices], filters.issueProject);
    paintScope(options);
  };
  const box = panel(null, fields, options, receipt, list.element);
  box.classList.add("issues-panel");
  return [box, panel("最近历史", recent)];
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

/** 每次只确认前台视口真正露出的调用行。翻页、轮询和历史导航没有特殊的确认时机。 */
function observeUsageGroups() {
  visibleUsageGroups?.disconnect();
  visibleUsageGroups = null;
  if (view !== "usage" || document.hidden || byId("details").open) return;
  const observer = new IntersectionObserver(entries => {
    if (observer !== visibleUsageGroups || view !== "usage" || document.hidden || byId("details").open) return;
    const seen = [];
    for (const { target, isIntersecting, intersectionRatio } of entries) {
      if (!isIntersecting || intersectionRatio < 0.01 || !target.isConnected) continue;
      const dot = target.querySelector("button[data-usage-receipt]:not([hidden])");
      if (dot) seen.push(Number(dot.dataset.usageReceipt));
      observer.unobserve(target);
    }
    // 仅未读模式保留刚读到的行至下一次查询，避免列表自行上移、连带读掉后面的整页。
    if (seen.length && markUsageGroupsRead(seen)) updateUnread();
  }, { threshold: 0.01 });
  visibleUsageGroups = observer;
  for (const dot of byId("content").querySelectorAll("button[data-usage-receipt]:not([hidden])")) {
    observer.observe(dot.closest("tr"));
  }
}

/** 切换前补齐浏览器尚未投递的可见回调，不读取隐藏页、筛选外或屏幕外的数据。 */
function leaveUsagePage() {
  visibleUsageGroups?.disconnect();
  visibleUsageGroups = null;
  if (view !== "usage" || document.hidden || byId("details").open || !session) return;
  const seen = [];
  for (const dot of byId("content").querySelectorAll("button[data-usage-receipt]:not([hidden])")) {
    const bounds = dot.closest("tr").getBoundingClientRect();
    const visibleHeight = Math.min(bounds.bottom, window.innerHeight) - Math.max(bounds.top, 0);
    if (bounds.height > 0 && visibleHeight >= bounds.height * 0.01 && bounds.right > 0 && bounds.left < window.innerWidth) {
      seen.push(Number(dot.dataset.usageReceipt));
    }
  }
  if (seen.length && markUsageGroupsRead(seen)) updateUnread();
}

function markUsageGroupsRead(ids) {
  const progress = currentReadProgress("usage");
  if (!progress) return false;
  let changed = false;
  for (const id of ids) {
    if (id <= progress.after || progress.viewed.has(id) || !unreadUsageIds.has(id)) continue;
    progress.viewed.add(id);
    changed = true;
  }
  readProgress.usage = progress;
  return changed;
}

document.addEventListener("visibilitychange", observeUsageGroups);
window.addEventListener("pagehide", leaveUsagePage);
window.addEventListener("pageshow", observeUsageGroups);
byId("details").addEventListener("close", observeUsageGroups);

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

/** 表格共用一个说明浮层，关闭时一并解除无障碍描述引用。 */
function closeUsageHint() {
  const hint = document.getElementById("usage-operation-hint");
  if (!hint) return;
  hint.previousElementSibling.removeAttribute("aria-describedby");
  hint.remove();
}

/** 横向滚动和键盘自动滚动后，说明仍紧贴可见的操作名称或统计字段。 */
function positionUsageHint() {
  const hint = document.getElementById("usage-operation-hint");
  if (!hint) return;
  const bounds = hint.previousElementSibling.getBoundingClientRect();
  const table = hint.closest(".scroll, .studio-indicators").getBoundingClientRect();
  if (!bounds.width || bounds.bottom <= 0 || bounds.top >= window.innerHeight ||
      bounds.right <= Math.max(0, table.left) || bounds.left >= Math.min(window.innerWidth, table.right)) {
    closeUsageHint();
    return;
  }
  const left = Math.max(8, Math.min(bounds.left, document.documentElement.clientWidth - hint.offsetWidth - 8));
  const below = bounds.bottom + hint.offsetHeight <= window.innerHeight;
  hint.style.left = `${left}px`;
  hint.style.top = `${below ? bounds.bottom : Math.max(0, bounds.top - hint.offsetHeight)}px`;
}

/** 操作和制作指标复用同一套悬停、点击与键盘提示。 */
function showUsageHint(event) {
  const operation = event.target.closest(".usage-operation, .studio-metric, .studio-indicator");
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

/** 将悬停和键盘事件委托到当前表格，分页或刷新时随表格销毁。 */
function enableTableHints(grid) {
  grid.addEventListener("pointerover", showUsageHint);
  grid.addEventListener("focusin", showUsageHint);
  grid.addEventListener("pointerout", leaveUsageHint);
  grid.addEventListener("focusout", leaveUsageHint);
}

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
  enableTableHints(details);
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

/** 只扣除 Play 上报及其历史，保留同名开发操作和其他排行共用的原始计数。 */
function withoutPlayReports(item) {
  return { ...item, count: item.count - (item.play_reports || 0),
    history: item.history - (item.play_report_history || 0) };
}

/** 按操作类型或发起方生成开发操作排行。搜索和分页不改变占比的分母。 */
function usageOperationRanking(dimensions, dimension) {
  const entries = dimensions.entry.filter(item => item.id !== "play");
  if (!entries.some(item => usageMatches(analysisFilters.entry, item.id || "legacy"))) {
    return { items: [], total: 0, note: "当前只筛选了 Editor Play。请切换到「按模块」或「按项目和模块」查看 Play 调用。" };
  }
  const all = entries.reduce((sum, item) => sum + item.count, 0);
  if (dimension === "entry") {
    return { items: entries, total: all,
      note: "按开发操作的记录条数计算占比，包含 Skill 调用，不含 Play 期间的模块调用和 Config 读取。" };
  }

  const driver = operationDrivers[dimension];
  const sources = dimensions.source.map(withoutPlayReports);
  const legacy = sources.find(item => item.id === "legacy").count;
  const unknown = legacy ? ` 另有 ${usageNumber.format(legacy)} 条记录的发起方未确认。` : "";
  if (!usageMatches(analysisFilters.source, driver)) {
    return { items: [], total: 0, note: `当前来源筛选未包含 ${usageSources[driver]}。${unknown}` };
  }
  const items = dimensions[dimension].map(withoutPlayReports).filter(item => item.count || item.history);
  const total = sources.find(item => item.id === driver).count;
  const share = all ? total / all : 0;
  const note = `${usageSources[driver]} 共 ${usageNumber.format(total)} 条，占开发操作记录的 ${usagePercent.format(share)}。表内占比按该来源计算，均不含 Play 运行记录。`;
  return { items, total, note: note + unknown };
}

/** 按页显示使用分析，切换维度、搜索和翻页复用已加载的数据。 */
function usageAnalysis(updateModuleOptions) {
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
    pushVisit(view, workbenchDetail);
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
    } else {
      note.textContent = "";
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
    const ranking = modules ? null : usageOperationRanking(payload.dimensions, dimension);
    if (ranking) note.textContent = ranking.note;
    const items = ranking ? ranking.items : payload.dimensions.module;
    const field = analysisFilters[category];
    const rows = items.filter(item => !field || usageMatches(field, item.id || "legacy"))
      .map((item) => ({ item, title: usageCategoryLabel(category, item) }))
      .filter(({ item, title }) => !query || `${title} ${item.id} ${item.description || ""}`.toLowerCase().includes(query));
    if (!modules) {
      chart.show(rows, category, ranking.total, (item) => item.count);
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
  async function paint({ background = false } = {}) {
    const query = usageFilterQuery(analysisFilters);
    query.set("through", data.activity.latest);
    const selection = unreadOnly.has("analysis") ? unreadSelection("usage") : undefined;
    const empty = noUsageSelection(analysisFilters);
    const scopeKey = JSON.stringify([query.toString(), selection, empty]);
    const run = ++latest;
    if (scopeKey !== scope && !(background && payload && !empty)) {
      const reset = Boolean(scope);
      payload = null;
      for (const metric of metrics) metric.textContent = "—";
      status.textContent = "正在读取使用分析…";
      status.hidden = false;
      showChart({ reset });
    }
    scope = scopeKey;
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

/** 巡检明细只适用于完整的项目、版本和统计天数。缩小筛选范围后仅展示实际匹配的调用。 */
function analysisWorkspaces() {
  const element = node("div");
  element.hidden = true;
  const single = field => !field.all && field.values.size === 1 ? [...field.values][0] : "";
  let key = "", scope;
  async function paint() {
    const project = single(analysisFilters.project);
    const version = single(analysisFilters.framework);
    const days = single(analysisFilters.days);
    const whole = !unreadOnly.has("analysis") && Object.entries(analysisFilters).every(([name, field]) =>
      ["project", "framework", "days"].includes(name) || (field.all && !field.values.size));
    const next = project && version && whole ? JSON.stringify([project, version, days, data.patrol_at]) : "";
    if (next === key) return;
    if (scope?.project !== project || scope?.version !== version || scope?.days !== days) {
      scope = {project, version, days, expanded: new Set(), filters: new Map()};
      element.replaceChildren();
    }
    key = next;
    element.hidden = !key || !element.childElementCount;
    if (!key) return;
    try {
      const report = await request(diagnosisPath(project) + "?framework=" + encodeURIComponent(version));
      if (key !== next || !element.isConnected) return;
      const check = report.version_health && String(report.settings.cold_module_days) === days
        && workspaceCheck(report, "cold-modules", scope);
      element.hidden = !check;
      if (check) replaceResults(element, check);
    } catch (error) {
      if (key !== next) return;
      element.hidden = true;
      if (error.status !== 404) key = "";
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
  const workspaces = analysisWorkspaces();
  const paint = options => {
    void workspaces.paint();
    return analysis.paint(options);
  };
  const controls = usageFilterPanel("analysis", analysisFilters, analysisPrimaryKeys, analysisExtraKeys, options, () => {
    resetUsageRankings();
    paint();
  });
  paintUnreadList = paint;
  paintLists = options => {
    if (options?.background) controls.pickers.get("project").setOptions(data.projects.map(item => item.id));
    void controls.loadOptions(options?.background ? null : undefined);
    return paint(options);
  };
  return [controls.element, workspaces.element, analysis.element];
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
function multiSelectFilter(title, selection, optionLabel, onChange, allLabel = "全部") {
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
    current.textContent = master.checked && selection.all ? allLabel : names.length > 1 ? `${names[0]} 等 ${names.length} 项` : names[0] || "未选择";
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
    // 窄时间窗中暂时消失的已选值仍可取消。
    const next = [...new Set([...values, ...selection.values])];
    if (choices.length && choices.length === next.length && next.every((value, i) =>
      choices[i] === value && list.children[i]?.lastElementChild?.textContent === optionLabel(value))) return;
    choices = next;
    const rows = [];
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
      rows.push(row);
    }
    const top = list.scrollTop;
    replaceResults(list, ...rows);
    list.scrollTop = top;
    search.hidden = choices.length < 7 && !search.value && document.activeElement !== search;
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
      const cutoff = data.activity.latest;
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

/** 先筛选再汇总，每次成功渲染后重新观察可见行。 */
function usagePage() {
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
  }, usageRows, [...pageSizes, 500], topControls, observeUsageGroups);
  const controls = usageFilterPanel("usage", timelineFilters, ["days", "project", "module", "operation", "outcome"],
    extraTimelineKeys, { days: usagePeriods }, () => details.paint({ reset: true }));
  paintUnreadList = details.paint;
  paintLists = ({ background = false, manual = false } = {}) => {
    if (background && !manual && requestedVersion === data.versions.usage) return;
    void controls.loadOptions();
    details.paint({ background, live: background });
  };
  const records = panel(null, heading, details.element);
  return [controls.element, records];
}

function setReportsExpanded(expanded) {
  const toggle = byId("report-toggle");
  byId("report-links").hidden = !expanded;
  toggle.setAttribute("aria-expanded", String(expanded));
  toggle.title = expanded ? "收起报告子项" : "展开报告子项";
  toggle.setAttribute("aria-label", toggle.title);
}

function pageHeading() {
  byId("page-title").textContent = workbenchTitles[workbenchDetail] || titles[view];
  document.title = byId("page-title").textContent + " · Nova Issues";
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
  const item = byId("nav-settings");
  const badge = item.querySelector(".nav-unread");
  const calendar = data?.calendar_warning;
  const hasAlert = Boolean(count || calendar);
  badge.hidden = !hasAlert;
  badge.textContent = hasAlert ? "!" : "";
  if (hasAlert) {
    item.title = [count && "有磁盘或备份告警", calendar].filter(Boolean).join(" · ");
    item.setAttribute("aria-label", `设置，${item.title}`);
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
  if (monitor.database_history?.length) {
    const history = monitor.database_history;
    const peak = Math.max(1, ...history.map(row => row.database_bytes));
    const chart = node("div", null, "database-history");
    for (const point of history) {
      const column = node("div");
      const time = beijingCalendar.format(new Date(point.at * 1000)).slice(5);
      const size = diskSize(point.database_bytes);
      column.title = `${stamp(point.at)} · ${size}`;
      const bar = node("i");
      bar.style.height = `${100 * point.database_bytes / peak}%`;
      column.append(node("span", size), bar, node("time", time));
      chart.append(column);
    }
    box.append(node("h3", "近 7 天主库占用"), chart,
      node("p", "按北京时间取每天最后一次采样，仅展示有记录的日期。", "muted"));
    const samples = history.filter(row => Number.isFinite(row.monitor_bytes) && row.monitor_bytes >= 0);
    if (samples.length) {
      const first = samples[0], last = samples.at(-1);
      const change = samples.length >= 2 ? `，较 ${stamp(first.at)} ${capacityChange(last.monitor_bytes - first.monitor_bytes)}` : "";
      box.append(node("p", `监控库（含心跳）最近采样 ${stamp(last.at)} 占用 ${diskSize(last.monitor_bytes)}${change}。`));
    } else {
      box.append(node("p", "监控库（含心跳）暂无采样。", "muted"));
    }
  }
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
  const children = [panel("磁盘占用", diskUsage(disk.stats))];
  if (disk.monitor) children.push(capacityPanel(disk.monitor));
  replaceResults(summary, ...children);
}

function capacityAlertCount(monitor) {
  return monitor.alerts.length + Number(Boolean(monitor.read_error));
}

function acceptDiskStatus(stats) {
  disk.stats = stats;
  disk.updated = Date.now() / 1000;
  if (!stats.capacity_monitor) return;
  disk.monitor = stats.capacity_monitor;
  updateCapacityBadge(capacityAlertCount(disk.monitor));
}

/** 磁盘操作只更新设置页的本区，保留凭据输入和一次性显示的凭据。 */
function diskSection() {
  const section = node("section", null, "disk-section");
  const heading = node("div", null, "disk-heading");
  const updated = node("span", null, "muted");
  updated.id = "disk-updated";
  const reload = button("刷新磁盘占用", () => loadDisk());
  reload.id = "disk-refresh";
  heading.append(node("h2", "磁盘清理"), updated, reload);
  const error = node("p", null, "error");
  error.id = "disk-error";
  error.setAttribute("role", "alert");
  error.hidden = true;
  const content = node("div");
  content.id = "disk-content";
  section.append(heading, error, content);
  return section;
}

function renderDisk(summaryOnly = false) {
  const content = byId("disk-content");
  if (!content) return;
  const busy = Boolean(disk.loading || disk.previewing || disk.running);
  byId("disk-refresh").disabled = busy;
  byId("disk-updated").textContent = disk.updated ? `最近刷新 ${stamp(disk.updated)}` : "";
  showError(byId("disk-error"), disk.error);
  if (summaryOnly && byId("disk-summary")) {
    updateDiskSummary(byId("disk-summary"));
    return;
  }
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
    if (disk.loading) content.append(node("p", "正在读取磁盘占用…", "empty"));
    return;
  }
  const summary = node("div", null, "disk-choices");
  summary.id = "disk-summary";
  updateDiskSummary(summary);
  content.append(summary);
  const choices = node("div", null, "disk-choices");
  for (const [scope, option] of Object.entries(diskScopes)) {
    const preview = button("预览" + option.name, () => previewDisk(scope), scope === "all" ? "danger" : "secondary");
    preview.disabled = busy;
    choices.append(panel(option.name, node("p", option.description), preview));
  }
  if (disk.running || disk.previewing) {
    const status = node("p", disk.running ? "正在清理，请稍候…" : "正在核对清理范围…");
    status.setAttribute("role", "status");
    content.append(status);
  }
  content.append(choices);
}

/** 仅对仍在展示的设置页应用结果。后台采样不替换清理按钮和确认弹窗。 */
async function loadDisk(background = false) {
  const content = byId("disk-content");
  if (!content) return;
  const owner = disk;
  if (owner.running || owner.previewing) {
    if (!background) renderDisk();
    return;
  }
  const now = Date.now() / 1000;
  if (background && (document.hidden || byId("details").open || owner.loading ||
      now - Math.max(owner.lastPoll || 0, owner.updated || 0) < 60)) return;
  owner.lastPoll = now;
  const previous = owner.stats;
  if (!background) {
    owner.loading = true;
    owner.error = "";
    renderDisk();
  }
  const current = () => content.isConnected && owner === disk && (!background ||
    (!owner.loading && owner.lastPoll === now && previous === owner.stats &&
      !owner.previewing && !owner.running && !byId("details").open));
  let stats;
  try {
    stats = await request(diskCleanupPath);
  } catch (error) {
    if (!current()) return;
    if (!background) {
      owner.loading = false;
      renderDisk();
    }
    showError(byId("disk-error"), error.message);
    return;
  }
  if (!current()) return;
  owner.loading = false;
  acceptDiskStatus(stats);
  renderDisk(background);
}

async function previewDisk(scope) {
  const content = byId("disk-content");
  if (!content || disk.loading || disk.previewing || disk.running) return;
  disk.previewing = true;
  disk.error = "";
  renderDisk();
  try {
    const preview = await request(diskCleanupPath + "/preview", { scope });
    if (!content.isConnected) return;
    if (preview.scope !== scope || !preview.token) throw new Error("未取得所选范围的清理预览，请重新预览。");
    acceptDiskStatus(preview);
    confirmDisk(preview, content);
  } catch (error) {
    if (content.isConnected) disk.error = error.message;
  } finally {
    if (content.isConnected) {
      disk.previewing = false;
      renderDisk();
    }
  }
}

function confirmDisk(preview, content) {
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
    if (!content.isConnected || disk.running || (scope === "all" && confirmation !== diskConfirmation)) return;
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
      acceptDiskStatus(result.after);
    } catch (error) {
      if (disk === owner) disk.error = `${error.message}。请刷新磁盘占用，重新预览后再操作。`;
    } finally {
      owner.running = false;
      if (disk === owner) renderDisk();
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

/** 挂载当前栏目后再触发列表查询。 */
function render() {
  if (!session || !data) return;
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
  if (view === "studio") actions.append(button("返回报告", () => returnToView("reports")));
  if (workbenchDetail) actions.append(button("返回工作台", () => returnToView("workbench")));
  const pages = { workbench: workbenchPage, alerts: alertsPage, issues: issuesPage, projects: projectsPage, reports: reportsPage, settings: settingsPage, analysis: analysisPage, studio: studioPage, usage: usagePage };
  paintUnreadList = null;
  unreadListNeedsPaint = false;
  const content = pages[view]();
  byId("content").replaceChildren(...(Array.isArray(content) ? content : [content]));
  if (view === "settings") void loadDisk();
  return paintLists();
}

/** 巡检与项目上报有独立时钟。新巡检只更新依赖它的视图，不重挂页面或重新下载项目资料。 */
function needsUpdate(latest, changed) {
  const patrol = latest.patrol_at !== data?.patrol_at;
  switch (view) {
    case "workbench": return patrol || changed.projects || changed.issues;
    case "alerts": case "reports": return patrol || changed.projects;
    case "issues": return changed.issues || changed.projects;
    case "projects": return patrol || changed.projects;
    case "analysis": return changed.usage || changed.projects;
    // 制作体系上报只推进全局变更编号，不会生成使用记录未读项。
    case "studio": return latest.revision !== data?.revision || changed.usage || changed.projects;
    case "settings": return patrol || latest.calendar_warning !== data?.calendar_warning;
    case "usage": return changed.usage || changed.projects;
  }
}

/** 仅首次打开栏目需要挂载。手动刷新与轮询共享已有视图。 */
async function refresh(refreshPage = false) {
  if (!session || (!refreshPage && (refreshing || document.hidden))) return;
  const previousMonitor = disk.monitor;
  if (view === "settings" && !refreshPage) void loadDisk(true);
  const run = ++loadCounter;
  refreshing = true;
  try {
    const mount = !paintLists;
    let page = refreshPage || mount;
    const query = dashboardQuery();
    if (page) query.set("view", view);
    let latest = await request(`/api/maintainer/${page ? "page" : "changes"}?${query}`);
    if (run !== loadCounter) return;
    if (!page && latest.activity.sections.projects) {
      query.set("view", view);
      latest = await request(`/api/maintainer/page?${query}`);
      page = true;
    }
    if (run !== loadCounter || (!refreshPage && document.hidden)) return;
    const oldActivity = data?.activity;
    const changed = latest.activity.sections;
    const update = page || retryUpdate || needsUpdate(latest, changed);
    // 同一份快照只替换实际返回的栏目；保留其它栏的未读明细和项目变化红点。
    latest.activity.sections = { ...oldActivity?.sections, ...changed };
    if (!changed.projects) latest.activity.project_changes = oldActivity?.project_changes || {};
    data = page ? latest : { ...data, ...latest };
    // 同轮磁盘请求可能先返回，不能用采样前的计数重新点亮告警。
    if (view === "settings" && disk.monitor && disk.monitor !== previousMonitor) {
      data.capacity_alert_count = capacityAlertCount(disk.monitor);
    }
    updateCapacityBadge(data.capacity_alert_count);
    if (page || Object.keys(changed).length || latest.activity.latest !== oldActivity?.latest) {
      updateUnread({ sidebarOnly: !page });
    }
    if (refreshPage || retryUpdate) showError(byId("page-error"), "");
    retryUpdate = false;
    void refreshProjectDetail();
    if (mount) await render();
    else if (update) {
      await paintLists({ background: true, live: true, manual: refreshPage });
      if (run === loadCounter) {
        if (visit?.overlay?.kind === "workspace-versions" && byId("details").open) {
          replaceResults(byId("detail-body"), ...workspaceVersionDetails(visit.overlay.id));
        }
        const label = `最近刷新 ${stamp(data.server_time)}`;
        if (byId("updated").textContent !== label) byId("updated").textContent = label;
      }
    }
  } catch (error) {
    if (session && run === loadCounter) {
      retryUpdate = true;
      if (refreshPage) showError(byId("page-error"), error.message);
    }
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
  dismissDetails();
}

function dismissDetails() {
  dialogHasEdits = null;
  const position = byId("details").scrollTop;
  byId("details").close();
  if (visit?.depth) {
    rememberVisit(position);
    window.history.go(-visit.depth);
  }
}

function projectDeletionMessage(name, id) {
  return `确定删除项目「${name}」吗？\n项目标识 ${id}\n\n该项目的工作区、全部上报和仅由该项目上报的问题会一并删除，无法撤销。今后的自动上报仍可重新登记该项目。`;
}

/** 项目详情允许屏蔽，删除仍需单独确认。提交期间锁定同一条记录的两个操作。 */
function recordActions(path, message, { screenProject, restore, label = "删除", ariaLabel } = {}) {
  const footer = node("div", null, restore ? "" : "dialog-delete");
  const error = node("p", "", "error");
  error.hidden = true;
  error.setAttribute("role", "alert");
  const remove = button(label, () => {
    if (!window.confirm(typeof message === "function" ? message() : message)) return;
    return submit(() => request(path, undefined, "DELETE"));
  }, "danger");
  if (ariaLabel) remove.setAttribute("aria-label", ariaLabel);
  const screen = screenProject && button("屏蔽", () => submit(() => setProjectScreening(screenProject, true)));
  if (screen) {
    screen.title = "保留项目上报，可在「已屏蔽项目」中解除屏蔽";
    footer.classList.add("project-actions");
    footer.append(screen);
  }
  const other = screen || restore;
  async function submit(action) {
    remove.disabled = true;
    if (other) other.disabled = true;
    showError(error, "");
    try {
      await action();
      if (!restore && footer.isConnected && byId("details").open) dismissDetails();
      await refresh(true);
    } catch (failure) {
      showError(error, failure.message);
      remove.disabled = false;
      if (other) other.disabled = false;
    }
  }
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

/** 只统计本次可核实授权的五个反馈事件。Unity MCP 单独授权，不能用配置数推算。 */
function hookReviewStatus(snapshot, reason) {
  const review = snapshot.codex_hook_review;
  const events = snapshot.codex_hook_events;
  const states = Object.keys(feedbackHooks).map(key => events?.[key]);
  let text = reviewLabels[review] || (events || reason ? "授权待确认" : "本次未采集");
  let tone = review === "ready" ? "success" : review && review !== "unknown" ? "warning" : "quiet";
  if (states.every(state => ["ready", "unapproved", "disabled_unapproved"].includes(state))) {
    const ready = states.filter(state => state === "ready").length;
    const label = ready === states.length ? "已授权" : ready ? "部分授权" : "未授权";
    text = `${label}（${ready}/${states.length}）`;
    tone = ready === states.length ? "success" : "warning";
  } else if (events) {
    const limits = {
      global_disabled: "总开关已关闭", project_untrusted: "工程未受信任",
      project_layer_disabled: "工程配置已停用", project_config_error: "工程配置异常",
      disabled: "有停用项", disabled_unapproved: "有停用和待授权项", unapproved: "有待授权项",
    };
    const limit = Object.keys(limits).find(state => states.includes(state));
    const mixed = states.includes("unapproved") && states.includes("disabled");
    text = mixed ? reviewLabels.mixed : limits[limit] || "授权待确认";
    tone = limit ? "warning" : "quiet";
  }
  const value = pill(text, tone);
  value.title = "统计已授权并启用的任务反馈钩子。Unity MCP 调用单独授权。" + (reason || "");
  value.setAttribute("aria-label", `${text}。${value.title}`);
  return value;
}

/** 只读本工作区、该版本在快照中留存的回调。旧版采样结果不能推算单项时间。 */
function hookExecution(snapshot) {
  const snap = snapshot.data;
  if (!snap.point_in_time) return pill("本次未采集", "quiet");
  const callbacks = snap.codex_runtime?.callbacks;
  const observed = snap.coverage.codex === "observed";
  if (!callbacks) {
    if (observed) return pill("采样期间已执行", "success");
    return pill(snap.coverage.codex === "unverified" ? "采样期间无新记录" : "本次未采集", "quiet");
  }

  const events = Object.entries(feedbackHooks).map(([key, name]) => [name, callbacks[key]]);
  const latest = Math.max(...events.map(([, at]) => at || 0));
  const details = node("details", null, "hook-execution");
  const summary = node("summary");
  const hint = snapshot.hook_execution_hint;
  summary.append(latest ? pill("已执行", "success") : observed ? pill("采样期间已执行", "success")
    : pill("暂无执行记录", "quiet"));
  if (latest) {
    // 仅省略与快照标题相同的北京日期。跨日执行保留完整日期，避免误读为当天。
    const sameDay = beijingCalendar.format(latest * 1000) === beijingCalendar.format(snapshot.observed_at * 1000);
    const time = node("time", sameDay ? beijingSeconds.format(latest * 1000) : preciseStamp(latest));
    time.dateTime = new Date(latest * 1000).toISOString();
    time.title = preciseStamp(latest);
    const lastRun = node("span", "最近一次 ", "hook-last-run");
    lastRun.append(time);
    summary.append(lastRun);
  }
  if (hint) summary.append(pill("待核对", "warning"));
  summary.append(node("span", "执行详情"));
  details.append(summary);
  if (hint) details.append(node("p", hint, "hook-hint"));
  const list = node("ul");
  for (const [name, at] of events) {
    const row = node("li");
    const event = node("span", hookEventLabels[name]);
    event.title = name;
    row.append(event, node("span", at ? preciseStamp(at) : "暂无执行记录", at ? "" : "muted"));
    list.append(row);
  }
  details.append(list, node("p", "仅显示采集时该工作区、该 Nova 版本的记录。时间为北京时间，未触发的钩子也会显示暂无记录。", "muted"));
  details.open = Boolean(hint);
  return details;
}

/** 将脚本版本和每个钩子的配置结果分开。缺少逐项记录时不从总数猜测。 */
function hookEvidence(snapshot) {
  const evidence = snapshot.data.codex_hook_evidence || {};
  const script = snapshot.data.codex_hook_script;
  const reasons = snapshot.diagnosis || {};
  if (!evidence.config && !script && !reasons.script && !reasons.review) return null;
  const entries = Object.entries(hookEventLabels).filter(([key]) => evidence[key]);
  const failures = entries.filter(([key]) => evidence[key] !== "verified");
  const configIssue = evidence.config && evidence.config !== "ready";
  const prepareIssue = evidence.prepare && !["current", "updated", "not_observed"].includes(evidence.prepare);
  const facts = node("details", null, "hook-evidence");
  facts.open = Boolean(failures.length || configIssue || prepareIssue || (script && script !== "current"));
  const summary = node("summary", "钩子检查详情");
  summary.dataset.projectChange = "hook-script";
  facts.append(summary);
  if (script || reasons.script) {
    const section = node("section");
    const heading = node("div", null, "hook-script-result");
    const labels = {current: "与安装包一致", outdated: "仍在用旧脚本", missing: "缺少钩子或脚本"};
    heading.append(node("strong", "记录任务的脚本是否已更新？"),
      pill(labels[script] || "暂时无法确认", script === "current" ? "success" : "warning"));
    section.append(heading, node("p",
      "这段脚本在本机记录 Codex 任务的开始、结束或中断，以及工具调用结果。升级后如果漏记任务，先看脚本是否与采集时安装的 Nova 包一致。", "muted"));
    if (reasons.script) section.append(node("div", reasons.script, "hook-hint"));
    else if (script === "outdated") section.append(node("div",
      "即使配置齐全，旧脚本也可能漏记任务结果。请在该工作区打开 Unity，检查钩子是否已更新。", "hook-hint"));
    else if (script === "missing") section.append(node("div", "任务记录可能不完整。请在该工作区检查缺少的钩子或脚本。", "hook-hint"));
    facts.append(section);
  }
  if (evidence.config) {
    const section = node("section");
    const heading = node("div", null, "hook-script-result");
    heading.append(node("strong", "哪些钩子已配好？"));
    if (failures.length) heading.append(pill(`${failures.length} 项需要处理`, "warning"));
    section.append(heading, node("p", "每项都要有正确的配置和可用的脚本。授权情况请看「钩子授权」。", "muted"));
    if (entries.length) {
      const list = node("ul", null, "hook-check-list");
      for (const [key, label] of entries) {
        const state = evidence[key];
        const ok = state === "verified";
        const line = node("li", null, ok ? "verified" : "incomplete");
        line.append(node("span", label), node("strong", ok ? "✓ 已配好" : "需处理"));
        list.append(line);
      }
      section.append(list);
      for (const [key, label] of failures) {
        section.append(node("div", `${label} · ${hookEventFacts[evidence[key]]}。`, "hook-hint"));
      }
    } else section.append(node("div", configIssue ? hookConfigFacts[evidence.config] : "这份快照没有逐项检查记录。"));
    if (evidence.prepare) section.append(node("p", "采集前的准备记录 · " + hookPreparationFacts[evidence.prepare],
      prepareIssue ? "hook-hint" : "muted"));
    facts.append(section);
  }
  if (reasons.review) {
    const section = node("section");
    section.append(node("strong", "授权检查结果"), node("p", reasons.review, "muted"));
    facts.append(section);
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
  "verified-alternate": "已确认使用替代命令完成该操作",
  "delivery-execution-missing": "收尾声明缺执行依据",
  "delivery-execution-failed": "收尾声明与执行结果不符",
  "delivery-verification-missing": "收尾声明缺验证依据",
  "prompt-target-matched": "提交时匹配的入口",
  "prompt-target-action": "提交时识别的预期操作",
  "plan-mode-closeout": "计划模式收尾",
  "business-execution-unverified": "业务接线效果需核实",
  "entry-observed": "已读取操作入口",
  "execution-observed": "收尾时观察到操作执行回执",
  "not-assessed": "收尾未评估预期目标",
  "pending-evidence": "证据待核对",
  confirmed: "已登记问题",
  "alternate-after-entry": "读取入口后执行了其他命令",
  "entry-after-alternate": "执行其他命令后补读入口",
  "action-after-alternate": "执行其他命令后补做对应操作",
};
const preciseDate = new Intl.DateTimeFormat("zh-CN", { timeZone: beijingZone, dateStyle: "medium", timeStyle: "medium" });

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
  section.append(button("改进分析", () => openWorkflowImprovements(project, coverage.through)),
    details, node("h3", "已知工作区的最近快照"));
  if (coverage.last_identity_gap_at) section.append(node("p", `最近一次无法关联任务的宿主回调发生在 ${preciseStamp(coverage.last_identity_gap_at)}，已从任务计数中排除。`, "muted"));
  if (coverage.workspaces?.length) {
    section.append(table(["工作区", "实收请求", "采样时间", "采样时的反馈状态"],
      coverage.workspaces.map((row) => workflowWorkspace(row, coverage.since))));
  } else section.append(node("p", Array.isArray(coverage.workspaces) ? "尚无已知工作区。" : "当前服务未提供工作区明细。", "empty"));
  return section;
}

/** 缺口列表按工作区和任务去重。查看明细后沿用同一筛选和页码。 */
function openWorkflowGaps(project, gap, asOf, restorePage = false) {
  visitDialog({ kind: "gaps", id: project.id, gap, asOf });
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

/** 改进项按受影响轮次排序。任务回查固定工作区和版本，操作回查还能看到 Editor 的同次验证。 */
function improvementRows(project, group, through) {
  const block = node("details");
  block.append(node("summary", `${group.label} · ${group.rows.length} 项`), node("p", group.hint, "muted"));
  const rows = group.rows.map(row => {
    const links = node("div");
    for (const [name, trace] of [["任务", row.trace], ["操作", row.receipt]]) {
      if (!trace) continue;
      const link = button(`${name} ${trace.slice(0, 8)}`, () => openWorkflow(project,
        { trace, workspace: row.workspace, framework: row.framework, asOf: through }), "link");
      link.title = trace;
      links.append(link, " ");
    }
    return [node("code", row.operation), row.requests, preciseStamp(row.last_at), row.framework, links];
  });
  block.append(table(["入口或操作", "轮次", "最近样本时间", "样本版本", "回查依据"], rows));
  return block;
}

/** 区分提交时的入口推荐和实际工具使用，同一请求出现两个操作时仍只计一轮。 */
function improvementSummary(project, result) {
  const c = result.counts;
  const panelBody = panel("提交时未匹配，后来做了什么？",
    node("p", `${preciseStamp(result.since)} 至 ${preciseStamp(result.through)}。按工作区、版本和轮次统计，排除已确认跨组的工作区。提交时已匹配 ${c.matched} 轮，未匹配 ${c.unmatched} 轮。另有 ${c.unknown_version} 轮版本不明，未参与归因。`, "muted"));
  if (c.unmatched > 0) {
    const metrics = node("dl", null, "workflow-counts");
    for (const [key, title] of [["action_only", "仅 Nova Action"], ["mcp_only", "仅 Unity MCP"],
      ["both", "两者都有"], ["other_tool", "仅其他工具"], ["no_execution", "未见执行"]]) {
      const group = node("div");
      group.append(node("dt", title), node("dd", workflowCount(c, key)));
      metrics.append(group);
    }
    panelBody.append(metrics, node("p", "按有无 Nova Action 和 Unity MCP 执行回执分类，含失败和受阻。普通业务请求也可能没有专项入口。", "muted"));
  }
  if (result.actions?.length) {
    panelBody.append(node("h3", "提交目标与实际操作"),
      table(["Action", "明确预期", "有执行回执", "预期且调用", "未匹配后调用", "同次验证通过"],
        result.actions.map(row => [node("code", row.operation), row.expected, row.observed, row.both, row.unmatched, row.verified])),
      node("p", "每项按轮去重。匹配其他目标后调用的操作也有执行回执。同次验证通过只证明对应操作。", "muted"));
  }
  const ranking = panel("按入口或操作核对", node("p",
    "每个分类内同一操作每轮计一次。展开后点击任务或操作编号，可查看最近样本。", "muted"));
  if (!result.groups.length) ranking.append(node("p", "当前窗口缺少可归类的执行或查阅依据。", "empty"));
  for (const group of result.groups) {
    const block = improvementRows(project, group, result.through);
    block.open = group === result.groups[0];
    ranking.append(block);
  }
  const versions = panel("不同版本的请求与授权变化",
    table(["Framework", "请求", "未匹配", "未匹配后调用 Action", "采样工作区", "升版次数", "可比升版", "转为待授权"],
      result.versions.map(row => [row.framework, row.requests, row.unmatched, row.later_action, row.sampled,
        row.upgrades, row.comparable, row.comparable ? row.pending : "—"])),
    node("p", "按同一工作区相邻快照统计版本升高。可比升版要求脚本均为当前版，五项从就绪变为待授权或仍就绪。无可比样本时不判断，时间相邻也无法证明升版导致了重新授权。", "muted"));
  return [panelBody, ranking, versions];
}

/** 按需加载，不增加项目和协作记录首页的查询。旧服务缺少字段时不展示推断的零值。 */
async function openWorkflowImprovements(project, asOf) {
  visitDialog({ kind: "workflow-improvements", id: project.id, asOf });
  const output = node("div");
  output.append(node("p", "正在核对同轮任务和验证回执…", "muted"));
  openDialog(`改进分析 · ${project.name}`, [button("返回协作记录", () => openWorkflow(project, { asOf })), output],
    { closeOnBackdrop: true });
  const query = new URLSearchParams({ improvements: 1, as_of: asOf });
  try {
    const result = await request(`/api/maintainer/projects/${encodeURIComponent(project.id)}/workflow?${query}`);
    if (!result.counts || !Array.isArray(result.groups) || !Array.isArray(result.versions) || result.through !== asOf)
      throw new Error("当前服务未提供此窗口的改进分析，请核对服务版本。");
    output.replaceChildren(...improvementSummary(project, result));
  } catch (error) {
    output.replaceChildren(node("p", error.message, "error"), button("重试", () => openWorkflowImprovements(project, asOf)));
  }
}

function workflowRows(project, items, gap, asOf, framework) {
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
      const entry = button(`${label} ${id.slice(0, 8)}`, () => openWorkflow(project, { trace: id, workspace: row.workspace, gap, asOf, framework }), "link");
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

function openWorkflow(project, { trace = "", workspace = "", gap = "", asOf = null, framework = "" } = {}, restorePage = false) {
  visitDialog({ kind: "workflow", id: project.id, trace, workspace, gap, asOf, framework });
  const overview = node("div");
  const list = paginatedList("projectWorkflow", "协作记录", 10, async (page, size) => {
    const query = new URLSearchParams({ trace, page, page_size: size });
    if (workspace) query.set("workspace", workspace);
    if (framework) query.set("framework", framework);
    if (asOf) query.set("as_of", asOf);
    const result = await request(`/api/maintainer/projects/${encodeURIComponent(project.id)}/workflow?${query}`);
    if (workspace && result.workflow.some((row) => row.workspace !== workspace)) {
      throw new Error("当前服务返回了其他工作区的记录，请核对维护服务版本后再查看本轮明细。");
    }
    if (framework && result.workflow.some(row => row.data.framework !== framework)) {
      throw new Error("当前服务返回了其他版本的记录，请核对维护服务版本后再查看本轮明细。");
    }
    return { items: { ...result, requestedPage: page }, ...result.pagination };
  }, (result) => {
    if (!trace && result.requestedPage === 1) overview.replaceChildren(workflowCoverage(project, result.coverage));
    return workflowRows(project, result.workflow, gap, asOf, framework);
  });
  const controls = node("div", null, "toolbar");
  controls.append(button("返回项目", () => {
    for (let distance = 1; distance < visit?.depth; distance++) {
      const parent = visitState.get(visit.step - distance)?.route.overlay;
      if (parent?.kind === "project" && parent.id === project.id) return window.history.go(-distance);
    }
    return openProject(project.id);
  }));
  if (gap) controls.append(button(`返回${workflowGaps[gap]}任务`, () => openWorkflowGaps(project, gap, asOf, true)));
  if (framework) controls.append(button("返回改进分析", () => openWorkflowImprovements(project, asOf)));
  if (trace) controls.append(button("查看全部记录", () => openWorkflow(project)));
  const intro = trace ? node("p", `仅显示与所选编号关联的阶段记录。${framework ? `Framework ${framework} · ` : ""}${workspace ? `工作区 ${workspace}` : ""}`, "muted") : overview;
  openDialog(`协作记录 · ${project.name}${trace ? ` · ${trace.slice(0, 8)}` : ""}`, [controls, intro, list.element],
    { closeOnBackdrop: true });
  list.paint({ reset: !restorePage });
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
    const tag = node("li", name, "pill");
    tag.title = name;
    list.append(tag);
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
  const usage = new Map(projectModuleEvidence(result).map((row) => [row.module, row]));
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
    projectModuleEvidence(result), Boolean(result.snapshots?.length), result.tracks_verification, result.archived_play_at,
    result.upgrade_issues, latestUnityCliStatus(result.snapshots), latestUnityMcpStatus(result)]);
}

/** 展示环境信息、采集状态及按需读取的包清单。 */
function snapshotPanel(snapshot) {
  const snap = snapshot.data;
  const missing = "本次未采集";
  const nova = reportedVersion(snap.editor_framework, reportedVersion(snap.framework, missing));
  const unity = reportedVersion(snap.unity, missing);
  const reporter = usageReporter(snap, snapshot.observed_at);
  const workspace = snapshot.workspace.slice(0, 10);
  if (!snap.git_user_name && snapshot.diagnosis?.reporter) {
    reporter.textContent = snapshot.diagnosis.reporter;
    reporter.title = "本次快照未取得 Git 名称。可在对应工程目录运行 git config --get user.name 核对当前配置。";
  }
  const byline = snap.git_user_name ? reporter.textContent : `${reporter.textContent} · 工作区 ${workspace}`;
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
  const mcp = tools["unity-mcp"]?.state;
  const toolNames = new Set([...Object.keys(tools), ...(snapshot.changed_fields || [])
    .filter((key) => key.startsWith("tool:")).map((key) => key.slice(5))]);
  const when = snap.point_in_time ? "采集于" : "旧版记录于";
  const heading = node("summary", `Unity ${unity} · Nova ${nova} · ${byline} · ${when} ${stamp(snapshot.observed_at)}`);
  heading.title = snap.capture_started_at
    ? `北京时间 · 采样开始 ${preciseStamp(snap.capture_started_at)} · 完成 ${preciseStamp(snapshot.observed_at)}`
    : `北京时间 · ${when} ${preciseStamp(snapshot.observed_at)}`;
  section.append(heading);
  if (!snap.point_in_time) section.append(node("p", "以下为旧版客户端当时提交的内容，无法逐项核实采样时间。", "muted"));
  section.append(fields([["Framework版本", nova, "framework"], ["Unity", unity, "unity"], ["上报人", reporter, "reporter"],
      ["本地工作区", workspace],
      ["上报坐标", [snap.platform, snap.channel, snap.mode].some(Boolean)
        ? [snap.platform, snap.channel, snap.mode].map(value => value || "—").join(" · ") : missing, "coordinate"],
      ["操作系统", operatingSystemNames[snap.operating_system] || missing, "system"],
      ["游戏包名", gamePackageNames(snap.application_identifiers), "application-identifiers"],
      ["钩子配置", snap.codex_hooks ? hookStatus(snap) : (snap.codex_hook_evidence?.config ? hookConfigFacts[snap.codex_hook_evidence.config] : missing), "hooks"],
      ["钩子授权", hookReviewStatus(snap, snapshot.diagnosis?.review), "hook-review"],
      ["钩子执行", hookExecution(snapshot), "coverage:codex"],
      ["已启用SDK/Kit", snap.enabled ? enabledModuleList(snap.enabled) : missing, "enabled"],
      ...["agent", "editor"].map((name) => {
        const state = coverage[name];
        const value = state ? statusPill(coverageNames[state] || state, readyCoverageStates.has(state)) : missing;
        return [`${name} 采集`, value, `coverage:${name}`];
      }),
      ...[...toolNames].filter((name) => !["mcp", "pipeline", "unity-cli", "unity-mcp"].includes(name))
        .map((name) => [name, tools[name] ? snapshotToolStatus(tools[name]) : missing, `tool:${name}`]),
      ["unity-cli", tools["unity-cli"] ? snapshotToolStatus(tools["unity-cli"]) : missing, "tool:unity-cli"],
      ["unity-mcp", mcp ? statusPill(unityMcpStates[mcp], mcp === "connected" || mcp === "listening") : missing, "tool:unity-mcp"]]),
    ...(configEvidence ? [configEvidence] : []), packageSection);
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
      // 迟到的快照可能改变前后对照提示，只更新这一项，保留其他展开状态。
      const execution = previous?.querySelector(".hook-execution");
      if (execution && execution.querySelector(".hook-hint")?.textContent !== snapshot.hook_execution_hint) {
        const refreshed = hookExecution(snapshot);
        refreshed.open ||= execution.open;
        execution.replaceWith(refreshed);
      }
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

/** 当前包名按平台来自新版心跳，旧项目只标注最近一份快照的现场值。 */
function paintProjectPackages(target, result) {
  const identifiers = result.application_identifiers;
  const snapshot = result.snapshots?.[0]?.data?.application_identifiers;
  if (identifiers) target.replaceChildren(gamePackageNames(identifiers));
  else if (snapshot) target.replaceChildren(gamePackageNames(snapshot), "（最近快照）");
  else target.replaceChildren("暂未采集");
}

/** 更新已打开项目的基本信息和变化提示，保留阅读位置。 */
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
  paintProjectPackages(current.packageField, result);
  current.hookField.textContent = preciseStamp(result.hook_activity?.[0]?.last_run);
  current.hookField.title = "汇总项目下各工作区的独立运行上报，每个工作区每小时最多一次。逐项执行时间请展开项目快照。";
  markProjectChange(current.basics.querySelector('[data-project-change="hook"]'),
    changes.some((change) => change.kind === "hook_activity"));
  markProjectChange(current.basics.querySelector('[data-project-change="registration"]'),
    changes.some((change) => change.kind === "project"));
  markProjectChange(current.snapshotSection.firstElementChild, changes.some((change) => change.kind === "snapshot"));
}

/** 巡检和快照单独更新。滚动阅读时，保留其他详情的当前位置。 */
async function refreshProjectDetail() {
  const current = projectLive;
  const dialog = byId("details");
  if (!current || !current.implementation.isConnected || !dialog.open) return;
  // 巡检在独立库完成，快照已展示后主库版本可能不再变化。
  if (current.patrolAt !== data.patrol_at) {
    const patrolAt = current.patrolAt = data.patrol_at;
    void Promise.all([current.diagnosis.refreshDiagnosis(), current.activity.refreshActivity()]).catch(() => {
      // 短暂断线时保留上次成功结果，下次轮询再试。
      if (current.patrolAt === patrolAt) current.patrolAt = undefined;
    });
  }
  if (current.pending) return;
  const revision = data.revision;
  const incoming = unreadProjectChanges(current.id);
  const hasNewChanges = [...incoming.keys()].some((id) => !current.changes.has(id));
  if (revision === current.revision && !hasNewChanges && data.server_time < current.nextExpiry) return;
  current.pending = true;
  try {
    const result = await request(current.path);
    if (projectLive !== current || !session || !dialog.open) return;
    for (const [id, change] of incoming) current.changes.set(id, change);
    const changedFields = projectImplementationFields(current.changes);
    const evidence = implementationEvidence(result);
    if (evidence !== current.evidence || changedFields.size !== current.implementationChanges.size) {
      const rankings = projectUsageBoard(result);
      const next = implementationPanel(result, changedFields);
      const opened = new Set([...current.implementation.querySelectorAll("details[open]")].map(
        section => section.querySelector("summary")?.textContent));
      for (const section of next.querySelectorAll("details")) {
        if (opened.has(section.querySelector("summary")?.textContent)) section.open = true;
      }
      keepReading(current.implementation.parentElement, () => {
        current.rankings.replaceWith(rankings);
        current.rankings = rankings;
        current.implementation.replaceWith(next);
        current.implementation = next;
      });
      current.evidence = evidence;
      current.implementationChanges = changedFields;
    }
    paintProjectChanges(current, result);
    current.snapshots.paint({ background: true, live: true });
    // 详情下的协作记录、屏蔽和删除确认都持有原对象，保留引用并同步工程现名。
    if (current.project.name !== result.project.name) byId("detail-title").textContent = result.project.name;
    if (current.project.team !== result.project.team || current.project.name !== result.project.name) {
      Object.assign(current.project, result.project);
      current.teamField.replaceChildren(teamControl(current.project, true));
    }
    current.revision = revision;
    current.nextExpiry = projectDetailExpiry(result);
  } catch (failure) {
    if (failure.status === 404 && projectLive === current) {
      projectLive = null;
      dismissDetails();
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
async function openProject(id, receiptIds, section = 0, initialVersion = "") {
  const receipt = detailReceipt("projects", id, receiptIds);
  visitDialog({ kind: "project", id, section });
  const changes = unreadProjectChanges(id, receipt.ids);
  const loading = node("p", "正在读取项目…", "empty");
  const options = { closeOnBackdrop: true };
  openDialog("读取项目", [loading], options);
  const path = `/api/maintainer/projects/${encodeURIComponent(id)}`;
  const revision = data?.revision;
  try {
    const result = await request(path);
    if (!receipt.current() || !loading.isConnected || !byId("details").open) return;
    const changedFields = projectImplementationFields(changes);
    const snapshots = projectSnapshotList(id, path, changes);
    const teamField = node("span");
    const packageField = node("span");
    const hookField = node("span");
    const hookChecks = node("div");
    const environment = node("div");
    const cross = node("small", null, "muted");
    const distribute = (report, scope) => {
      const group = report.version_health && report.checks.find(c => c.code === "cross-group");
      const active = group ? group.evidence.included - group.evidence.unknown : 0;
      cross.textContent = active ? report.framework + " · " + group.summary : "";
      cross.hidden = !active;
      const render = (region, codes) => replaceResults(region, ...(report.version_health
        ? codes.map(code => workspaceCheck(report, code, scope, region === environment)).filter(Boolean) : []));
      render(environment, ["stream-broken", "send-failures"]);
      render(hookChecks, ["hook-trust"]);
    };
    const current = {
      id, path, revision, project: result.project, packageField, nextExpiry: projectDetailExpiry(result),
      changes, implementationChanges: changedFields, implementation: implementationPanel(result, changedFields),
      rankings: projectUsageBoard(result), patrolAt: data.patrol_at,
      diagnosis: diagnosisPanel([result.project], id, distribute, initialVersion), activity: projectActivityPanel(path, environment),
      snapshots, snapshotSection: panel("项目快照", hookChecks, snapshots.element), teamField, hookField,
      basics: fields([["标识", id, "registration"], ["团队", teamField], ["游戏包名", packageField],
                      ["最近钩子独立上报", hookField, "hook"]]),
      evidence: implementationEvidence(result),
    };
    teamField.append(teamControl(result.project, true));
    paintProjectChanges(current, result);
    const profile = node("div", null, "project-profile");
    profile.append(current.basics, cross, button("协作记录", () => openWorkflow(result.project)));
    const { diagnosis, activity } = current;
    const navigation = node("nav", null, "project-sections");
    navigation.setAttribute("aria-label", "项目详情定位");
    // 排行和实施状态会原位刷新，跳转时使用当前节点。
    const sections = [["版本健康", () => diagnosis], ["成员与工作区", () => activity],
      ["模块排行", () => current.rankings], ["实施状态", () => current.implementation], ["项目快照", () => current.snapshotSection]];
    const header = byId("detail-nav").parentElement;
    current.locate = index => {
      const target = sections[index][1]();
      target.tabIndex = -1;
      target.focus({ preventScroll: true });
      const dialog = byId("details");
      dialog.scrollTop = target === diagnosis ? 0 :
        dialog.scrollTop + target.getBoundingClientRect().top - header.getBoundingClientRect().bottom - 14;
    };
    for (const [index, [label]] of sections.entries()) {
      navigation.append(button(label, () => {
        visitDialog({ kind: "project", id, section: index });
        current.locate(index);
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
      recordActions(path, () => projectDeletionMessage(result.project.name, id), { screenProject: result.project }),
    ], { ...options, navigation });
    projectLive = current;
    current.snapshots.paint();
    if (section) current.locate(section);
    current.updateSection();
    receipt.confirm();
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
  return { form, hasEdits, save };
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
  box.append(title, item.compilation ? compilationNotes(item.compilation) : node("p", stamp(item.observed_at), "muted"));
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
async function openIssue(id, receiptIds) {
  const receipt = detailReceipt("issues", id, receiptIds);
  visitDialog({ kind: "issue", id });
  const loading = node("p", "正在读取问题…", "empty");
  const options = { closeOnBackdrop: true };
  const path = `/api/maintainer/issues/${id}`;
  openDialog(`#${id}`, [loading], options);
  try {
    const result = await request(path);
    if (!receipt.current() || !loading.isConnected || !byId("details").open) return;
    const issue = result.issue;
    const editor = issue.duplicate_of ? null : issueForm(issue, result.assignees, async (changes, form) => {
      await request(path, { ...changes, revision: issue.revision });
      refresh(true);
      if (form.isConnected && byId("details").open) openIssue(issue.id, []);
    });
    const management = editor?.form || button(`打开合并目标 #${issue.duplicate_of}`, () => openIssue(issue.duplicate_of));
    const history = result.history.length ? [table(["时间", "维护者", "状态", "处理记录"], result.history.map((entry) =>
      [stamp(entry.created_at), entry.actor, statusPill(statusNames[entry.status], entry.status === "closed"),
        node("span", entry.note, "issue-note")]))] : [];
    openDialog(`#${id}  ${issue.title}`, [
      fields([["所属包 / 版本", issueVersion(issue)], ["模块", issue.area], ["首次记录", stamp(issue.first_seen)],
        [issue.recurred ? "处理后最近记录" : "最近记录", preciseStamp(issue.last_seen)]]),
      ...(result.projects?.length ? [affectedProjects(result.projects, issue)] : []),
      panel("快速处理", management, ...history),
      panel("发生记录", ...(result.occurrences.length ? result.occurrences.map(occurrence)
        : [node("p", "暂无发生记录", "empty")])),
      recordActions(path, `确定删除问题 #${id}「${issue.title}」吗？发生记录和处理记录会一并删除。此操作不可撤销。`),
    ], { ...options, hasEdits: editor?.hasEdits });
    receipt.confirm();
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

/* 浏览器只保存栏目、明细和只读详情的定位信息。筛选、页码和滚动位置留在当前登录页内。 */
let visit = null;
const visitState = new Map();
let stopScrollRestore = null;
let reportProject = "";
let reportScope = null;

function pageUrl({ view, detail }) {
  return window.location.pathname + window.location.search + "#" + view + (detail ? "/" + detail : "");
}

function pageFromAddress() {
  const [name, section] = window.location.hash.slice(1).split("/");
  const page = Object.hasOwn(titles, name) && name !== "overview" ? name : "workbench";
  const detail = (page === "workbench" && Object.hasOwn(workbenchTitles, section)) ||
    (page === "alerts" && section === "high") ? section : "";
  return { view: page, detail };
}

function rememberVisit(dialogScroll = byId("details").scrollTop) {
  if (!visit) return;
  stopScrollRestore?.();
  const state = { route: visit, scroll: window.scrollY, dialogScroll,
    expanded: !byId("report-links").hidden, filters, listPages, unreadOnly, expandedUsageFilters,
    alertFilters, highAlertFilters, studioFilters, usageChart, analysisFilters, timelineFilters,
    projectListFilters, reportDays, reportProject, reportScope, projectVersion: projectLive?.diagnosis?.selectedVersion() };
  visitState.set(visit.step, structuredClone(state));
  // 不随长时间运行的维护台无限累积筛选快照。
  if (visitState.size > 100) visitState.delete(visitState.keys().next().value);
}

function restoreSelection(saved) {
  if (!saved) return;
  const state = structuredClone(saved);
  const fields = { filters, alertFilters, highAlertFilters, studioFilters, usageChart,
    analysisFilters, timelineFilters, projectListFilters };
  for (const [key, target] of Object.entries(fields)) Object.assign(target, state[key]);
  listPages.clear();
  for (const [key, value] of state.listPages) listPages.set(key, value);
  for (const [target, source] of [[unreadOnly, state.unreadOnly], [expandedUsageFilters, state.expandedUsageFilters]]) {
    target.clear();
    for (const id of source) target.add(id);
  }
  reportDays = state.reportDays;
  reportProject = state.reportProject;
  reportScope = state.reportScope;
}

/** 先等异步列表撑开页面。用户接管滚动或离开时立即停止定位。 */
function restoreScroll(target, top) {
  if (!top) return;
  stopScrollRestore?.();
  const container = target === window ? byId("content") : byId("detail-body");
  const observer = new ResizeObserver(locate);
  const timer = setTimeout(stop, 4000);
  function stop() {
    observer.disconnect();
    clearTimeout(timer);
    for (const type of ["wheel", "touchstart", "pointerdown", "keydown"]) window.removeEventListener(type, stop, true);
    stopScrollRestore = null;
  }
  function locate() {
    target.scrollTo(0, top);
    if (Math.abs((target === window ? window.scrollY : target.scrollTop) - top) < 1) stop();
  }
  stopScrollRestore = stop;
  for (const type of ["wheel", "touchstart", "pointerdown", "keydown"]) window.addEventListener(type, stop, true);
  observer.observe(container);
  locate();
}

function pushVisit(page, detail, overlay = null) {
  if (!visit) return;
  rememberVisit();
  const step = visit.step + 1;
  for (const key of visitState.keys()) if (key >= step) visitState.delete(key);
  visit = { chain: visit.chain, step, view: page, detail, overlay, depth: overlay ? visit.depth + 1 : 0 };
  window.history.pushState({ nova: visit }, "", pageUrl(visit));
}

function visitDialog(overlay) {
  if (!visit || JSON.stringify(visit.overlay) === JSON.stringify(overlay)) return;
  pushVisit(view, workbenchDetail, overlay);
}

/** 只重新读取详情，永远不重放提交、删除、清理或生成凭据。 */
function restoreDialog(item) {
  switch (item.kind) {
    case "workspace-versions": return openWorkspaceVersions(item.id);
    case "project": return openProject(item.id, undefined, item.section, visitState.get(visit.step)?.projectVersion);
    case "issue": return openIssue(item.id);
    case "affected": return openIssueProjects(item.id);
    case "identity": return openIdentity(item.section);
    case "alert": return openAlertTimeline({ id: item.id, project_name: projectName(item.project), project: item.project });
    case "workflow-improvements":
      return openWorkflowImprovements({ id: item.id, name: projectName(item.id) }, item.asOf);
    case "workflow":
    case "gaps": {
      const project = { id: item.id, name: projectName(item.id) };
      if (item.kind === "gaps") return openWorkflowGaps(project, item.gap, item.asOf, true);
      return openWorkflow(project, item, true);
    }
    case "studio": return restoreStudioTrend(item);
  }
}

async function followVisit(next) {
  if (!session || !visit) return;
  // 换账号后只保留栏目位置，不恢复之前的详情和本页快照。
  if (!next || next.chain !== visit.chain) {
    next = { ...pageFromAddress(), step: next?.step ?? visit.step + 1, chain: visit.chain, depth: 0, overlay: null };
    window.history.replaceState({ nova: next }, "", pageUrl(next));
  }
  if (next.step === visit.step) return;
  if (dialogHasEdits?.() && !window.confirm("有未保存的修改。确定放弃修改并离开吗？")) {
    window.history.go(visit.step - next.step);
    return;
  }
  if (!visit.overlay || byId("details").open) rememberVisit();
  const samePage = visit.step - visit.depth === next.step - next.depth;
  visit = next;
  const saved = visitState.get(next.step);
  const dialog = byId("details");
  dialog.querySelector(".workspace-editor")?.close();
  if (samePage && dialog.open && next.overlay?.kind === "project" && projectLive?.id === next.overlay.id) {
    projectLive.locate(next.overlay.section);
    if (saved) dialog.scrollTop = saved.dialogScroll;
    return;
  }
  if (dialog.open) dialog.close();
  dialogHasEdits = null;
  projectLive = null;
  if (!samePage || !paintLists) {
    restoreSelection(saved);
    await showView(next.view, next.detail);
    if (visit !== next || !session || !paintLists) return;
    restoreScroll(window, saved?.scroll);
  }
  if (saved) setReportsExpanded(saved.expanded);
  if (next.overlay) {
    await restoreDialog(next.overlay);
    if (visit === next && dialog.open) restoreScroll(dialog, saved?.dialogScroll);
  }
}

function startHistory(user, freshLogin = false) {
  stopScrollRestore?.();
  visitState.clear();
  visit = null;
  if (!window.history) return;
  window.history.scrollRestoration = "manual";
  const page = user && !freshLogin ? pageFromAddress() : { view: "workbench", detail: "" };
  view = page.view;
  workbenchDetail = page.detail;
  if (workbenchDetail === "high") Object.assign(highAlertFilters, highAlertDefaults);
  const current = window.history.state?.nova;
  const existing = user && !freshLogin && current && current.view === view && current.detail === workbenchDetail;
  const entry = existing ? current : { ...page, step: current?.step ?? 0, chain: Date.now(), depth: 0, overlay: null };
  window.history.replaceState({ nova: entry }, "", pageUrl(entry));
  if (user) visit = entry;
  setReportsExpanded(["reports", "studio", "analysis", "usage"].includes(view));
}

async function startDashboard(user, freshLogin = false) {
  setSession(user, freshLogin);
  const initial = visit;
  await refresh(true);
  if (visit === initial && initial?.overlay && paintLists) await restoreDialog(initial.overlay);
}

window.addEventListener("popstate", event => {
  void followVisit(event.state?.nova);
});

/** 上一条就是来源页时直接后退，避免「返回」把刚离开的页面又压进历史。 */
function returnToView(target) {
  const previous = visit && visitState.get(visit.step - 1)?.route;
  if (previous?.view === target && !previous.detail && !previous.overlay) window.history.back();
  else openView(target);
}

function openView(next, detail = "") {
  if (next !== view || detail !== workbenchDetail) pushVisit(next, detail);
  return showView(next, detail);
}

/** 切换或恢复视图前，保存刚刚出现在视口中的调用。 */
function showView(next, detail = "") {
  leaveUsagePage();
  if (["reports", "studio", "analysis", "usage"].includes(next)) setReportsExpanded(true);
  if (view === "settings" && byId("details").open) byId("details").close();
  showError(byId("page-error"), "");
  view = next;
  workbenchDetail = detail;
  paintLists = paintUnreadList = null;
  pageHeading();
  byId("page-actions").replaceChildren();
  byId("content").replaceChildren(node("p", "正在读取…", "empty"));
  window.scrollTo(0, 0);
  return refresh(true);
}

byId("nav").addEventListener("click", (event) => {
  const item = event.target.closest("button");
  const next = item?.dataset.view;
  if (item === byId("report-toggle") || (view === "reports" && next === "reports")) {
    setReportsExpanded(byId("report-links").hidden);
  } else if (next && titles[next]) openView(next);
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
    await startDashboard(user, true);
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

request("/api/session").then(startDashboard).catch(() => setSession(null));
document.addEventListener("visibilitychange", () => { if (!document.hidden) void refresh(); });
setInterval(() => refresh(), 15000);
