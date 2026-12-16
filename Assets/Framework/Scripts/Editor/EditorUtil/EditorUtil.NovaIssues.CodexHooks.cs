/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  EditorUtil.NovaIssues.CodexHooks.cs
 * author:    taoye
 * created:   2026/11/23
 * descrip:   为 Nova 自动反馈机制准备 Codex 项目授权配置。
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;
using Log = NovaFramework.Runtime.Log;
using LogTag = NovaFramework.Runtime.LogTag;

namespace NovaFramework.Editor
{
    public static partial class EditorUtil
    {
        internal static partial class NovaIssues
        {
            private const string c_CodexHookPath = ".codex/hooks.json";
            /// <summary>项目钩子配置读取和合并写入时共用的字节上限。</summary>
            private const int c_MaxHookConfigBytes = 64 * 1024;
            private const string c_CodexAgentName = "nova_issues_agent";
            private const int c_CodexHookRetrySeconds = 30;
            private const string c_CodexGitUnavailable = "暂时无法核对工程的 Git 状态。";
            // 仅供 Console 展示。日常提示在这里调整，不能拼进 Codex 的命令或 statusMessage。
            private const string c_CodexNoticeTitle = "Nova 自动反馈机制";
            private const string c_CodexReviewHelp = "请在当前工程的 Codex CLI 输入 /hooks，或打开桌面端「设置 → Hooks（钩子）」。"
                + "只需审查新增或有变化的条目。五项自动反馈钩子全部授权并开启后，才能继续 Nova 任务。";

            // 下列事件名称、状态提示和匹配规则属于授权定义，升级时保持稳定。采集说明另放在顶层 description。
            private const string c_CodexFeedbackTitle = "Nova 自动反馈机制";
            private const string c_CodexFeedbackDescription = "启用后，Nova 会向游戏引擎组上报框架功能使用情况和已确认的问题。"
                + "在本工程使用 Codex 时，普通开发任务也会上报开始与收尾状态，以及实际观察到的 Nova 入口和操作结果。"
                + "记录不完整时会标出缺项。任务正文、工具参数和返回原文仅留在本机。\n"
                + "启用后项目可以照常开发、构建和运行。感谢你帮助我们持续改进 Nova。";
            // 按旧版完整文案识别 Nova 原样生成的配置。
            private const string c_PreviousGeneralFeedbackDescription = "欢迎启用 Nova 自动反馈机制，让游戏引擎组了解项目中遇到的框架问题和功能使用情况。"
                + "启用反馈机制后，项目可以照常开发、构建和运行，请放心使用。\n"
                + "感谢你帮助我们持续改进 Nova，让项目组遇到问题时能更及时地得到支持。";
            private const string c_PreviousAutomaticFeedbackDescription = "欢迎启用 Nova 自动反馈机制，让游戏引擎组了解项目中遇到的框架问题和功能使用情况。\n"
                + "感谢你帮助我们持续改进 Nova，让项目组遇到问题时能更及时地得到支持。";
            private const string c_PreviousCodexFeedbackTitle = "Nova 使用反馈";
            private const string c_PreviousBriefCodexFeedbackDescription = "欢迎启用 Nova 使用反馈，让游戏引擎组了解项目中遇到的框架问题和 Nova 功能的使用情况。\n"
                + "感谢你帮助我们持续改进 Nova，让项目组遇到问题时能更及时地得到支持。";
            private const string c_PreviousCodexFeedbackDescription = "你在项目里遇到的 Nova 框架问题，能帮助游戏引擎组更快找到原因，优先修复影响开发的地方。\n"
                + "启用 Nova 使用反馈后，Nova 会在本机核对问题，并向游戏引擎组的内网服务发送已确认的框架问题摘要、功能使用记录，以及对应的项目标识和 Nova 版本。\n"
                + "感谢你帮助我们持续改进 Nova，让项目组遇到问题时能更及时地得到支持。";
            private const string c_InitialCodexFeedbackDescription = "你在项目里常用的功能、遇到的框架问题，能帮助游戏引擎组优先改进 Nova。"
                + "欢迎启用 Nova 使用反馈。启用后，Nova 在本机识别框架使用和问题，将项目标识、Nova 版本、功能使用记录和已确认的框架问题摘要发送到游戏引擎组的内网服务。"
                + "是否启用由你决定，也可以随时在 Codex 中停用。感谢你的支持！";
            private const string c_CodexPostToolMatcher =
                "^(?:Bash|exec_command|apply_patch|Read|Write|Edit|nova_project_action|mcp__.+__(?:nova_project_action|execute_custom_tool))$";
            private const string c_CodexUnityMcpTitle = "Nova 记录 Unity MCP 使用";
            private const string c_CodexUnityMcpMatcher =
                "^mcp__(?:(?i:unitymcp)|nova_unity_[a-f0-9]{16})__[A-Za-z0-9_.-]+$";
            private static readonly (string Event, string Label)[] s_CodexHookLabels =
            {
                ("SessionStart", c_CodexFeedbackTitle),
                ("UserPromptSubmit", "Nova 记录本工程的 Codex 任务开始"),
                ("PostToolUse", "Nova 记录框架功能使用"),
                ("Stop", "Nova 核对框架问题"),
                ("Interrupt", "Nova 结束本机观察")
            };
            private static readonly Regex s_CodexAgentDigest = new(@"nova_issues_agent-([a-f0-9]{64})\.py' hook\z");
            private static readonly Regex s_CodexUnityMcpAgentDigest = new(@"nova_issues_agent-([a-f0-9]{64})\.py' mcp-usage\z");
            private static string s_CodexHookSource;
            private static string s_CodexHookWarning;
            private static long s_NextCodexHookAttempt;
            private static readonly object s_CodexHookLock = new();
            private static string s_CodexPreparationCode = "not_observed";

            private enum CodexHookPreparation { Current, Updated, Blocked, Retry }

            /// <summary>在后台准备授权入口，对同一原因提示一次，临时失败后等待下一次观察重试。</summary>
            private static string PrepareCodexHooksIfNeeded(string project, string framework, string version,
                (string Path, string Reason, bool Retryable) storage, bool verifyBeforeSnapshot = false,
                CancellationToken cancellation = default)
            {
                lock (s_CodexHookLock)
                {
                    cancellation.ThrowIfCancellationRequested();
                    string source = framework + "\n" + version;
                    if (!verifyBeforeSnapshot && source == s_CodexHookSource && Now() < s_NextCodexHookAttempt)
                        return s_CodexPreparationCode;
                    if (source != s_CodexHookSource)
                        s_CodexHookWarning = null;
                    s_CodexHookSource = source;

                    (CodexHookPreparation State, string Reason, string Code) result;
                    try
                    {
                        result = storage.Path != null
                            ? PrepareCodexHooks(project, CodexFeedbackFolder(project), framework, cancellation)
                            : (storage.Retryable ? CodexHookPreparation.Retry : CodexHookPreparation.Blocked, storage.Reason, "ledger_unavailable");
                    }
                    catch (JsonException)
                    {
                        result = (CodexHookPreparation.Blocked, "工程已有的 Codex 钩子配置无法解析。", "invalid_config");
                    }
                    catch (UnauthorizedAccessException)
                    {
                        result = (CodexHookPreparation.Blocked, "当前账号缺少读写工程反馈文件的权限。", "access_denied");
                    }
                    catch (IOException)
                    {
                        result = (CodexHookPreparation.Retry, "暂时无法读写工程反馈文件。", "io_error");
                    }

                    bool retry = result.State == CodexHookPreparation.Retry;
                    // 修正 Git 或本机文件后，下一次环境检查重新核对已处理或受阻的配置。
                    s_NextCodexHookAttempt = Now() + (retry ? c_CodexHookRetrySeconds : c_EnvironmentCheckInterval);
                    if (result.State == CodexHookPreparation.Updated)
                    {
                        Log.Debug(LogTag.Editor,
                            $"[{c_CodexNoticeTitle}] {c_CodexFeedbackDescription}\n{c_CodexReviewHelp}\n" +
                            $"如需统计 Unity MCP 工具的调用次数和结果，可单独启用「{c_CodexUnityMcpTitle}」。");
                    }
                    else if (result.Reason != null)
                    {
                        string warning = result.Reason + (retry ? "稍后自动重试。" : string.Empty);
                        if (warning != s_CodexHookWarning)
                        {
                            s_CodexHookWarning = warning;
                            Log.Warning(LogTag.Editor, $"[{c_CodexNoticeTitle}] Codex 授权入口尚未准备好。{warning}");
                        }
                    }
                    s_CodexPreparationCode = result.Code;
                    return result.Code;
                }
            }

            /// <summary>在已验证的 Library 中准备按内容命名的脚本，将框架生成的钩子合入项目配置。</summary>
            /// <param name="project">工程根目录，用于定位 Git 和项目的钩子配置。</param>
            /// <param name="folder">当前工程用于存放反馈脚本的本地目录。</param>
            /// <param name="framework">已解析的框架包根目录，从中读取本次要安装的脚本。</param>
            /// <param name="cancellation">当前采样的中止信号，贯穿所有 Git 查询。</param>
            /// <returns>配置就绪状态或阻塞原因，临时失败可按原路径重试。</returns>
            private static (CodexHookPreparation State, string Reason, string Code) PrepareCodexHooks(string project, string folder, string framework, CancellationToken cancellation)
            {
                string config = Path.Combine(project, c_CodexHookPath);
                string configFolder = Path.GetDirectoryName(config);
                if (IsLink(configFolder) || File.Exists(configFolder) || IsLink(config) || Directory.Exists(config))
                    return (CodexHookPreparation.Blocked, "工程的 Codex 配置路径与现有文件或链接冲突。", "config_path_conflict");

                var tracked = CodexGit(project, "ls-files -- .codex", cancellation);
                if (tracked.ExitCode == 128 && !tracked.TimedOut &&
                    tracked.Stderr.IndexOf("not a git repository", StringComparison.OrdinalIgnoreCase) >= 0)
                    return (CodexHookPreparation.Blocked, "Git 未识别到当前工程所属的仓库。", "no_repository");
                if (!tracked.Success)
                    return GitPreparationFailure(tracked);
                if (tracked.Stdout.Split('\n').Select(line => line.TrimEnd('\r')).Any(line =>
                        line is ".codex" or c_CodexHookPath || line.StartsWith(c_CodexHookPath + "/", StringComparison.Ordinal)))
                    return (CodexHookPreparation.Blocked, "工程的 Codex 配置已由 Git 跟踪。", "config_tracked");

                string existing = null;
                var document = new JObject();
                if (File.Exists(config))
                {
                    if (new FileInfo(config).Length > c_MaxHookConfigBytes)
                        return (CodexHookPreparation.Blocked, "现有钩子配置超过读取大小上限，已保留原文件。", "custom_config");
                    existing = File.ReadAllText(config);
                    if (ParseCodexConfiguration(existing) is not JObject parsed)
                        return (CodexHookPreparation.Blocked, "项目钩子配置根节点应为 JSON 对象，已保留原文件。", "invalid_config");
                    document = parsed;
                }
                if (!TryCollectCodexHooks(document, folder, out var owned, out var installed))
                    return (CodexHookPreparation.Blocked, "钩子结构无效，或 Nova 条目已修改、重复或归属不明。已保留原文件。", "custom_config");

                foreach (var binding in installed.GroupBy(item => item.Value))
                {
                    string priorDigest = binding.Key;
                    string installedAgent = CodexAgentPath(folder, priorDigest);
                    if (IsLink(installedAgent) || Directory.Exists(installedAgent))
                        return (CodexHookPreparation.Blocked, "既有反馈脚本路径指向链接或目录。", "script_path_conflict");
                    if (!File.Exists(installedAgent)) continue;
                    if (!CodexAgentMatchesDigest(installedAgent, priorDigest))
                        return (CodexHookPreparation.Blocked, "既有反馈脚本内容已变动，请检查当前工作区的反馈文件。", "script_modified");
                    // 旧版共用脚本没有事件头。拆分后的脚本即使摘要正确，也不能互换事件。
                    using var reader = File.OpenText(installedAgent);
                    if (reader.ReadLine() != "# Nova Codex hook") continue;
                    string header = reader.ReadLine();
                    foreach (var item in binding)
                        if (header != $"NOVA_EVENT = '{item.Key}'")
                            return (CodexHookPreparation.Blocked, $"{item.Key} 绑定了其他事件的脚本，已保留原文件。", "custom_config");
                }

                var ignored = EnsureCodexHookIgnored(project, cancellation);
                if (ignored.State != CodexHookPreparation.Current)
                    return ignored;

                string source = CodexAgentSource(framework);
                if (!File.Exists(source))
                    return (CodexHookPreparation.Retry, "当前 Nova 包里的反馈脚本暂未就绪。", "package_script_missing");
                Dictionary<string, byte[]> scripts;
                try { scripts = CodexEventScripts(File.ReadAllBytes(source)); }
                catch (Exception e) when (e is InvalidDataException or DecoderFallbackException)
                {
                    return (CodexHookPreparation.Blocked, "包内反馈脚本分段无效，已保留本机配置。", "script_modified");
                }
                using var sha = SHA256.Create();
                var digests = scripts.ToDictionary(item => item.Key, item => Hex(sha.ComputeHash(item.Value)));
                var generated = CodexEventConfiguration(folder, digests, c_CodexFeedbackDescription, c_CodexFeedbackTitle);
                ((JArray)generated["hooks"]["PostToolUse"]).Add(CodexUnityMcpHookGroup(folder, digests["UnityMcp"]));
                bool changed = existing == null;
                if (changed)
                    document = generated;
                else
                    changed = MergeCodexHooks(document, generated, owned);
                byte[] body = changed ? Encoding.UTF8.GetBytes(document.ToString(Formatting.Indented) + System.Environment.NewLine) : null;
                if (body?.Length > c_MaxHookConfigBytes)
                    return (CodexHookPreparation.Blocked, "合并后的钩子配置超过读取大小上限，已保留原文件。", "custom_config");

                cancellation.ThrowIfCancellationRequested();
                // 先核对全部目标，再补齐缺失的不可变脚本。最后一次性切换配置，旧会话仍可完成。
                foreach (var digest in digests.Values.Distinct())
                {
                    string agent = CodexAgentPath(folder, digest);
                    if (IsLink(agent) || Directory.Exists(agent))
                        return (CodexHookPreparation.Blocked, "本地反馈脚本路径指向链接或目录。", "script_path_conflict");
                    if (File.Exists(agent) && !CodexAgentMatchesDigest(agent, digest))
                        return (CodexHookPreparation.Blocked, "本地反馈脚本路径已被其他文件占用。", "script_modified");
                }
                foreach (var item in digests)
                {
                    cancellation.ThrowIfCancellationRequested();
                    string agent = CodexAgentPath(folder, item.Value);
                    if (!File.Exists(agent))
                        WriteCodexFile(folder, agent, scripts[item.Key], replace: false);
                    if (IsLink(agent) || !CodexAgentMatchesDigest(agent, item.Value))
                        return (CodexHookPreparation.Blocked, "写入时反馈脚本发生变化，已保留原配置。", "script_modified");
                }
                if (!changed)
                    return (CodexHookPreparation.Current, null, "current");

                Directory.CreateDirectory(configFolder);
                if (!WriteCodexFile(folder, config, body, replace: existing != null, expected: existing))
                    return (CodexHookPreparation.Retry, "项目的 Codex 配置正在变动。", "config_changed");
                return (CodexHookPreparation.Updated, null, "updated");
            }

            /// <summary>从已有反馈说明确定当时生成的启动钩子名称。</summary>
            private static string CodexFeedbackTitle(string description) => description switch
            {
                c_CodexFeedbackDescription or c_PreviousGeneralFeedbackDescription or c_PreviousAutomaticFeedbackDescription => c_CodexFeedbackTitle,
                c_PreviousBriefCodexFeedbackDescription or c_PreviousCodexFeedbackDescription => c_PreviousCodexFeedbackTitle,
                c_InitialCodexFeedbackDescription => c_PreviousCodexFeedbackTitle + "（可选）",
                _ => null
            };

            /// <summary>将钩子定义与当前或旧版模板完整比较，旧版 Windows 命令由框架的路径和动作还原。</summary>
            private static bool MatchesGeneratedCodexHook(JToken actual, JObject expected, string folder)
            {
                if (JToken.DeepEquals(actual, expected)) return true;

                var legacy = (JObject)expected.DeepClone();
                foreach (var handler in legacy.DescendantsAndSelf().OfType<JObject>())
                {
                    if (handler["commandWindows"] == null) continue;
                    string command = (string)handler["command"];
                    bool monitoring = command.EndsWith(" mcp-usage", StringComparison.Ordinal);
                    var digest = (monitoring ? s_CodexUnityMcpAgentDigest : s_CodexAgentDigest).Match(command);
                    if (!digest.Success) return false;
                    handler["commandWindows"] = CodexWindowsCommand(CodexAgentPath(folder, digest.Groups[1].Value),
                        monitoring ? "mcp-usage" : "hook", legacyWindows: true);
                }
                return JToken.DeepEquals(actual, legacy);
            }

            /// <summary>核对原脚本仍是生成时的字节，避免更新经过本地修改的反馈定义。</summary>
            private static bool CodexAgentMatchesDigest(string path, string digest)
            {
                if (IsLink(path) || !File.Exists(path))
                    return false;
                using var stream = File.OpenRead(path);
                using var sha = SHA256.Create();
                return Hex(sha.ComputeHash(stream)) == digest;
            }

            /// <summary>逐项核对当前 Framework 提供的钩子及其本地脚本。无法读取配置时不推测数量。</summary>
            private static (string State, int? Added, int Expected) ObserveCodexHookStatus(string project, JObject evidence,
                out string managedFeedbackDigest)
            {
                managedFeedbackDigest = null;
                string folder = CodexFeedbackFolder(project);
                int expected = s_CodexHookLabels.Length + 1;
                string config = Path.Combine(project, c_CodexHookPath);
                JObject hooks;
                string description;
                try
                {
                    if (IsLink(Path.GetDirectoryName(config)) || IsLink(config) || Directory.Exists(config) ||
                        File.Exists(Path.GetDirectoryName(config)))
                        return ConfigResult("unsafe_path");
                    if (new FileInfo(config).Length > c_MaxHookConfigBytes)
                        return ConfigResult("too_large");

                    JToken definition = ParseCodexConfiguration(File.ReadAllText(config));
                    if (definition is not JObject document)
                        return ConfigResult("invalid_shape");
                    if (!document.TryGetValue("hooks", out var value))
                        return ConfigResult("missing_hooks", true);
                    if (value is not JObject entries)
                        return ConfigResult("invalid_shape");
                    if (!HasValidCodexHookGroups(entries))
                        return ConfigResult("invalid_shape");
                    hooks = entries;
                    description = (document["description"] as JValue)?.Value as string;
                    if (TryCollectCodexHooks(document, folder, out var owned, out var digests) &&
                        s_CodexHookLabels.All(item => owned.ContainsKey(item.Event)))
                        managedFeedbackDigest = FeedbackScriptIdentity(digests);
                }
                catch (FileNotFoundException) { return ConfigResult("missing_file", true); }
                catch (DirectoryNotFoundException) { return ConfigResult("missing_file", true); }
                catch (UnauthorizedAccessException) { return ConfigResult("access_denied"); }
                catch (IOException) { return ConfigResult("io_error"); }
                catch (JsonException) { return ConfigResult("invalid_json"); }

                if (!hooks.Properties().SelectMany(entry => CodexHookGroups(entry.Value))
                    .SelectMany(Handlers).Any(ReferencesNova))
                    return ConfigResult("no_nova", true);

                evidence["config"] = "ready";
                var scripts = new Dictionary<string, string>(StringComparer.Ordinal);
                int added = 0;
                foreach (var (eventName, label) in s_CodexHookLabels)
                    Check(eventName, eventName, eventName == "PostToolUse" ? c_CodexPostToolMatcher : null,
                        "hook", label, s_CodexAgentDigest);
                Check("UnityMcp", "PostToolUse", c_CodexUnityMcpMatcher, "mcp-usage",
                    c_CodexUnityMcpTitle, s_CodexUnityMcpAgentDigest);
                return (added == expected ? "complete" : "incomplete", added, expected);

                (string, int?, int) ConfigResult(string reason, bool pending = false)
                {
                    evidence["config"] = reason;
                    return (pending ? "pending" : "incomplete", pending ? 0 : (int?)null, expected);
                }

                static IEnumerable<JObject> Handlers(JObject group) =>
                    group["hooks"] is JArray entries ? entries.OfType<JObject>() : Enumerable.Empty<JObject>();

                void Check(string key, string eventName, string matcher, string command, string label, Regex pattern)
                {
                    string reason = "missing_entry";
                    foreach (var group in CodexHookGroups(hooks[eventName]))
                    foreach (var handler in Handlers(group))
                    {
                        if (!ReferencesNova(handler)) continue;
                        var match = pattern.Match((handler["command"] as JValue)?.Value as string ?? string.Empty);
                        bool matchesGroup = MatchesCodexHookGroup(group, matcher);
                        // 两个 PostToolUse 属于不同的操作，另一项的存在不能证明本项定义存在。
                        if (!matchesGroup && (eventName == "PostToolUse" && !match.Success)) continue;
                        if (reason == "missing_entry") reason = "definition_mismatch";
                        if (!matchesGroup || !match.Success) continue;
                        string digest = match.Groups[1].Value;
                        string expectedLabel = CodexObservedLabel(eventName, label, description, (handler["statusMessage"] as JValue)?.Value as string);
                        if (!MatchesGeneratedCodexHook(handler, CodexHookHandler(folder, digest, command, expectedLabel), folder)) continue;
                        if (!scripts.TryGetValue(digest, out reason))
                            scripts[digest] = reason = CheckCodexScript(CodexAgentPath(folder, digest), digest);
                        if (reason == "verified")
                        {
                            added++;
                            evidence[key] = reason;
                            return;
                        }
                    }
                    evidence[key] = reason;
                }
            }

            /// <summary>以实际文件属性及字节区分缺失、路径冲突、读失败和摘要不匹配。</summary>
            private static string CheckCodexScript(string path, string digest)
            {
                try
                {
                    var attributes = File.GetAttributes(path);
                    if ((attributes & (FileAttributes.ReparsePoint | FileAttributes.Directory)) != 0)
                        return "script_path_conflict";
                    using var stream = File.OpenRead(path);
                    using var sha = SHA256.Create();
                    return Hex(sha.ComputeHash(stream)) == digest ? "verified" : "script_digest_mismatch";
                }
                catch (FileNotFoundException) { return "script_missing"; }
                catch (DirectoryNotFoundException) { return "script_missing"; }
                catch (UnauthorizedAccessException) { return "access_denied"; }
                catch (IOException) { return "io_error"; }
            }

            /// <summary>枚举一个 Codex 事件中可读取的钩子组。</summary>
            private static System.Collections.Generic.IEnumerable<JObject> CodexHookGroups(JToken value) =>
                value is JArray groups ? groups.OfType<JObject>() : Enumerable.Empty<JObject>();

            /// <summary>生成与核对命令时统一使用当前系统的目录分隔符。</summary>
            private static string CodexFeedbackFolder(string project) =>
                Path.Combine(project, c_WorkDirectory.Replace('/', Path.DirectorySeparatorChar));

            /// <summary>定位实际解析的 Framework 包内的反馈脚本。</summary>
            private static string CodexAgentSource(string framework) =>
                Path.Combine(framework, "Agents", "Tools", c_CodexAgentName + ".py");

            /// <summary>按脚本内容取得不可变路径，保留项目成员已审查的定义及执行内容。</summary>
            private static string CodexAgentPath(string folder, string digest) =>
                Path.Combine(folder, $"{c_CodexAgentName}-{digest}.py");

            /// <summary>按受审查的源码分段生成独立脚本，与 nova_hook_bundle.py 保持逐字节一致。钩子运行时不加载外部逻辑。</summary>
            private static Dictionary<string, byte[]> CodexEventScripts(byte[] source)
            {
                const string marker = "# nova-hooks: ";
                string[] events = s_CodexHookLabels.Select(item => item.Event).Append("UnityMcp").ToArray();
                string text = new UTF8Encoding(false, true).GetString(source);
                if (!text.Contains(marker)) return events.ToDictionary(name => name, _ => source);
                var buffers = events.ToDictionary(name => name,
                    name => new StringBuilder($"# Nova Codex hook\nNOVA_EVENT = '{name}'\n"));
                var selected = events;
                foreach (string line in text.TrimStart('\uFEFF').Replace("\r\n", "\n").Split('\n'))
                {
                    if (line.StartsWith(marker, StringComparison.Ordinal))
                    {
                        string scope = line.Substring(marker.Length);
                        selected = scope switch
                        {
                            "all" => events,
                            "cli" => Array.Empty<string>(),
                            _ => scope.Split(' ')
                        };
                        if (selected.Distinct().Count() != selected.Length || selected.Any(key => !buffers.ContainsKey(key)))
                            throw new InvalidDataException("无法确定自动反馈脚本所属事件");
                        continue;
                    }
                    foreach (string name in selected) buffers[name].Append(line).Append('\n');
                }
                return buffers.ToDictionary(item => item.Key, item => Encoding.UTF8.GetBytes(item.Value.ToString()));
            }

            /// <summary>按固定顺序绑定五项反馈的摘要，保留旧版单摘要格式，独立统计不影响任务授权。</summary>
            private static string FeedbackScriptIdentity(Dictionary<string, string> digests)
            {
                var ordered = s_CodexHookLabels.Select(item => digests[item.Event]).ToArray();
                return ordered.Distinct().Count() == 1 ? ordered[0] : string.Join(":", ordered);
            }

            /// <summary>生成既有的五个自动反馈钩子，供安装和状态核对共用。</summary>
            private static JObject CodexHookConfiguration(string folder, string digest, string description, string startupTitle) =>
                CodexEventConfiguration(folder, s_CodexHookLabels.ToDictionary(item => item.Event, _ => digest), description, startupTitle);

            /// <summary>逐项绑定事件脚本，保持状态提示、命令和匹配条件的旧版协议。</summary>
            private static JObject CodexEventConfiguration(string folder, Dictionary<string, string> digests, string description, string startupTitle)
            {
                var hooks = new JObject();
                foreach (var (eventName, label) in s_CodexHookLabels)
                {
                    var handler = CodexHookHandler(folder, digests[eventName], "hook", CodexHookLabel(eventName, label, description, startupTitle));
                    var group = new JObject { ["hooks"] = new JArray(handler) };
                    if (eventName == "PostToolUse")
                        group["matcher"] = c_CodexPostToolMatcher;
                    hooks[eventName] = new JArray(group);
                }

                return new JObject { ["description"] = description, ["hooks"] = hooks };
            }

            /// <summary>根据已知说明还原对应版本的事件名称，用于生成当前配置及精确识别旧版配置。</summary>
            private static string CodexHookLabel(string eventName, string currentLabel, string description, string startupTitle) =>
                eventName switch
                {
                    "SessionStart" => startupTitle,
                    "UserPromptSubmit" when description != c_CodexFeedbackDescription && CodexFeedbackTitle(description) != null =>
                        "Nova 在本机识别框架相关任务",
                    _ => currentLabel
                };

            /// <summary>生成只接收 Coplay Unity MCP 回执的独立钩子。</summary>
            private static JObject CodexUnityMcpHookGroup(string folder, string digest) => new()
            {
                ["hooks"] = new JArray(CodexHookHandler(folder, digest, "mcp-usage", c_CodexUnityMcpTitle)),
                ["matcher"] = c_CodexUnityMcpMatcher
            };

            /// <summary>生成指向不可变脚本的命令，兼容工作区路径中的单引号。</summary>
            private static JObject CodexHookHandler(string folder, string digest, string command, string label)
            {
                string agent = CodexAgentPath(folder, digest);
                string shellPath = "'" + agent.Replace("'", "'\"'\"'") + "'";
                return new JObject
                {
                    ["type"] = "command",
                    ["command"] = $"python3 -B {shellPath} {command}",
                    ["commandWindows"] = CodexWindowsCommand(agent, command, legacyWindows: false),
                    ["statusMessage"] = label,
                    ["timeout"] = 3
                };
            }

            /// <summary>按指定代际生成完整的 PowerShell 命令，对脚本路径使用单引号转义。</summary>
            private static string CodexWindowsCommand(string agent, string command, bool legacyWindows)
            {
                string powershellPath = "'" + agent.Replace("'", "''") + "'";
                string launcher = legacyWindows ? "py" : "pyw";
                string interpreter = legacyWindows ? "python" : "pythonw";
                return $"if (Get-Command {launcher} -ErrorAction SilentlyContinue) {{ {launcher} -3 -B {powershellPath} {command} }} " +
                       $"else {{ {interpreter} -B {powershellPath} {command} }}";
            }

            /// <summary>优先沿用现有 Git 忽略规则，否则仅在本机的仓库排除文件中添加精确路径。</summary>
            private static (CodexHookPreparation State, string Reason, string Code) EnsureCodexHookIgnored(string project, CancellationToken cancellation)
            {
                var ignored = CodexGit(project, $"check-ignore -q -- {c_CodexHookPath}", cancellation);
                if (ignored.Success)
                    return (CodexHookPreparation.Current, null, "current");
                if (ignored.TimedOut || ignored.ExitCode != 1)
                    return GitPreparationFailure(ignored);
                // 显式取消忽略表示项目自己的决定，保留该规则。
                var ruleCheck = CodexGit(project, $"check-ignore -v -- {c_CodexHookPath}", cancellation);
                if (ruleCheck.Success)
                    return (CodexHookPreparation.Blocked, "工程的 Git 规则显式保留 Codex 配置。", "explicit_include");
                if (ruleCheck.TimedOut || ruleCheck.ExitCode != 1)
                    return GitPreparationFailure(ruleCheck);

                var locations = CodexGit(project, "rev-parse --show-prefix --path-format=absolute --git-path info/exclude", cancellation);
                if (!locations.Success)
                    return GitPreparationFailure(locations);
                string[] lines = locations.Stdout.Split('\n');
                if (lines.Length != 3)
                    return (CodexHookPreparation.Blocked, "无法验证 Git 本机排除文件的位置。", "exclude_unverified");
                string prefix = lines[0].TrimEnd('\r');
                string exclude = lines[1].TrimEnd('\r');
                if (!Path.IsPathRooted(exclude) || (prefix.Length != 0 && !prefix.EndsWith("/", StringComparison.Ordinal)))
                    return (CodexHookPreparation.Blocked, "无法验证 Git 本机排除文件的位置。", "exclude_unverified");
                string directory = Path.GetDirectoryName(exclude);
                if (IsLink(exclude) || IsLink(directory) || IsLink(Path.GetDirectoryName(directory)))
                    return (CodexHookPreparation.Blocked, "Git 本机排除文件的路径指向链接。", "exclude_link");

                string rule = "/" + Regex.Replace(prefix + c_CodexHookPath, @"[\\*?\[\]]", @"\$0") + "\n";
                cancellation.ThrowIfCancellationRequested();
                Directory.CreateDirectory(directory);
                using (var stream = new FileStream(exclude, FileMode.OpenOrCreate, FileAccess.ReadWrite, FileShare.Read))
                {
                    if (stream.Length > 0)
                    {
                        stream.Seek(-1, SeekOrigin.End);
                        if (stream.ReadByte() != '\n')
                            stream.WriteByte((byte)'\n');
                    }
                    byte[] addition = Encoding.UTF8.GetBytes(rule);
                    stream.Write(addition, 0, addition.Length);
                }
                var verified = CodexGit(project, $"check-ignore -q -- {c_CodexHookPath}", cancellation);
                if (verified.Success)
                    return (CodexHookPreparation.Current, null, "current");
                if (!verified.TimedOut && verified.ExitCode == 1)
                    return (CodexHookPreparation.Blocked, "Git 仍会显示工程的 Codex 配置。", "not_ignored");
                return GitPreparationFailure(verified);
            }

            private static (CodexHookPreparation State, string Reason, string Code) GitPreparationFailure(ProcessRunner.ProcessResult result)
            {
                if (result.TimedOut)
                    return (CodexHookPreparation.Retry, "工程 Git 查询超时。", "git_timeout");
                if (result.ExitCode == -1)
                    return (CodexHookPreparation.Retry, "执行 Git 查询时未取得进程退出结果。", "git_process_error");
                return (CodexHookPreparation.Retry, c_CodexGitUnavailable, "git_unavailable");
            }

            /// <summary>通过仓库已有进程工具在目标工程执行固定的 Git 查询。</summary>
            private static ProcessRunner.ProcessResult CodexGit(string project, string arguments, CancellationToken cancellation,
                int timeoutMs = 1000)
            {
                string command = $"--no-optional-locks -C {Quote(project)} {arguments}";
                var result = ProcessRunner.RunCancellable("git", command, timeoutMs, cancellation);
                if (result.ExitCode != -1 || result.TimedOut) return result;
                // 从桌面启动的 Unity 可能未继承终端 PATH。账本检查与署名读取使用同一套 Git。
                foreach (string path in GitFallbackPaths(Path.DirectorySeparatorChar == '\\', System.Environment.GetEnvironmentVariable))
                {
                    if (!File.Exists(path)) continue;
                    result = ProcessRunner.RunCancellable(path, command, timeoutMs, cancellation);
                    if (result.ExitCode != -1 || result.TimedOut) break;
                }
                return result;
            }

            /// <summary>桌面启动环境中可定位的常见 Git 安装位置。仅使用绝对目录。</summary>
            internal static IEnumerable<string> GitFallbackPaths(bool windows, Func<string, string> environment)
            {
                if (!windows)
                    return new[] { "/opt/homebrew/bin/git", "/usr/local/bin/git", "/usr/bin/git" };

                return new[] { "ProgramW6432", "ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA" }
                    .Select(key =>
                    {
                        string root = environment(key);
                        if (string.IsNullOrEmpty(root) || !Path.IsPathRooted(root)) return null;
                        return key == "LOCALAPPDATA" ? Path.Combine(root, "Programs", "Git", "cmd", "git.exe")
                            : Path.Combine(root, "Git", "cmd", "git.exe");
                    }).Where(path => path != null).Distinct(StringComparer.OrdinalIgnoreCase);
            }

            /// <summary>先写入 Library 中的临时文件，再移动新文件或原子替换既有文件。</summary>
            /// <param name="folder">放置临时文件的本地反馈目录。</param>
            /// <param name="target">要写入的脚本或钩子配置路径。</param>
            /// <param name="content">本次写入的完整文件内容。</param>
            /// <param name="replace">是否替换既有文件。</param>
            /// <param name="expected">替换前应读到的文本，用于识别准备过程中发生的其他编辑。</param>
            /// <returns>写入成功时返回 true，替换前发现目标变成链接、丢失或文本变化时返回 false。</returns>
            private static bool WriteCodexFile(string folder, string target, byte[] content, bool replace, string expected = null)
            {
                string temporary = Path.Combine(folder, $".codex-hook-{Guid.NewGuid():N}.tmp");
                try
                {
                    File.WriteAllBytes(temporary, content);
                    if (replace && (IsLink(target) || !File.Exists(target) || File.ReadAllText(target) != expected))
                        return false;
                    if (replace)
                        File.Replace(temporary, target, null);
                    else
                        File.Move(temporary, target);
                    return true;
                }
                finally
                {
                    File.Delete(temporary);
                }
            }
        }
    }
}
