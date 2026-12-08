/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  EditorUtil.NovaIssues.CodexHooks.Methods.cs
 * author:    taoye
 * created:   2026/12/08
 * descrip:   识别并合并项目配置中的 Nova 钩子。
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;

namespace NovaFramework.Editor
{
    public static partial class EditorUtil
    {
        internal static partial class NovaIssues
        {
            /// <summary>读取单一钩子配置，保留项目字段中的日期文本。遇到重复字段或额外根节点时抛出解析异常。</summary>
            private static JToken ParseCodexConfiguration(string json)
            {
                using var reader = new JsonTextReader(new StringReader(json)) { DateParseHandling = DateParseHandling.None };
                var settings = new JsonLoadSettings { DuplicatePropertyNameHandling = DuplicatePropertyNameHandling.Error };
                var document = JToken.ReadFrom(reader, settings);
                if (reader.Read())
                    throw new JsonReaderException("钩子配置根节点后仍有内容。");
                return document;
            }

            /// <summary>检查每个事件都包含分组数组，且每组的 hooks 数组中只有处理器对象。</summary>
            private static bool HasValidCodexHookGroups(JObject hooks) =>
                hooks.Properties().All(entry => entry.Value is JArray groups && groups.All(group =>
                    group is JObject && group["hooks"] is JArray handlers && handlers.All(handler => handler is JObject)));

            /// <summary>核对框架生成的分组字段。未指定匹配器时只接受 hooks 字段。</summary>
            private static bool MatchesCodexHookGroup(JObject group, string matcher)
            {
                if (matcher == null)
                    return group.Count == 1 && group["matcher"] == null;
                return group.Count == 2 && JToken.DeepEquals(group["matcher"], new JValue(matcher));
            }

            /// <summary>检查任一平台的命令是否提到 Nova 反馈脚本。命中后仍需和框架模板核对。</summary>
            private static bool ReferencesNova(JObject handler) => new[] { "command", "commandWindows" }.Any(key =>
                handler[key]?.Type == JTokenType.String && ((string)handler[key]).Contains(c_CodexAgentName));

            /// <summary>从项目配置定位框架生成的处理器，保留它们在原配置中的位置。</summary>
            /// <param name="document">可能同时包含项目和框架钩子的配置。</param>
            /// <param name="folder">本机反馈脚本目录，用于还原完整的平台命令。</param>
            /// <param name="owned">按事件和 Unity MCP 条目分别索引的原始处理器。</param>
            /// <param name="feedbackDigest">已识别的反馈脚本摘要，尚无该类钩子时为空。</param>
            /// <param name="monitoringDigest">已识别的 Unity MCP 观察脚本摘要，尚无该条目时为空。</param>
            /// <returns>配置结构有效、所有疑似 Nova 的条目都能唯一归属时返回 true。</returns>
            private static bool TryCollectCodexHooks(JObject document, string folder, out Dictionary<string, JObject> owned,
                out string feedbackDigest, out string monitoringDigest)
            {
                owned = new Dictionary<string, JObject>(StringComparer.Ordinal);
                feedbackDigest = monitoringDigest = null;
                if (document["hooks"] == null)
                    return true;
                if (document["hooks"] is not JObject hooks || !HasValidCodexHookGroups(hooks))
                    return false;

                string description = (document["description"] as JValue)?.Value as string;
                bool? priorLegacyWindows = null;
                var handlers = from entry in hooks.Properties()
                               from hookGroup in CodexHookGroups(entry.Value)
                               from item in ((JArray)hookGroup["hooks"]).OfType<JObject>()
                               select (entry.Name, hookGroup, item);
                foreach (var (eventName, group, handler) in handlers)
                {
                    // 命令或历史名称只用于筛出候选项，归属由下方的完整模板比较确定。
                    string label = (handler["statusMessage"] as JValue)?.Value as string;
                    if (!ReferencesNova(handler) && !s_CodexHookLabels.Any(item => item.Label == label)
                        && label != c_CodexUnityMcpTitle && label != c_PreviousCodexFeedbackTitle
                        && label != c_PreviousCodexFeedbackTitle + "（可选）" && label != "Nova 在本机识别框架相关任务")
                        continue;

                    string command = (handler["command"] as JValue)?.Value as string ?? string.Empty;
                    var monitor = s_CodexUnityMcpAgentDigest.Match(command);
                    var match = monitor.Success ? monitor : s_CodexAgentDigest.Match(command);
                    if (!match.Success)
                        return false;
                    string digest = match.Groups[1].Value;
                    var declared = s_CodexHookLabels.FirstOrDefault(item => item.Event == eventName);
                    if (declared.Event == null || (monitor.Success && eventName != "PostToolUse"))
                        return false;
                    string matcher = null;
                    if (eventName == "PostToolUse")
                        matcher = monitor.Success ? c_CodexUnityMcpMatcher : c_CodexPostToolMatcher;
                    if (!MatchesCodexHookGroup(group, matcher))
                        return false;

                    string action = monitor.Success ? "mcp-usage" : "hook";
                    string expectedLabel = monitor.Success ? c_CodexUnityMcpTitle : CodexObservedLabel(eventName, declared.Label, description, label);
                    var expected = CodexHookHandler(folder, digest, action, expectedLabel);
                    bool legacyWindows = !JToken.DeepEquals(handler, expected);
                    if (legacyWindows && !MatchesGeneratedCodexHook(handler, expected, folder))
                        return false;
                    // 同次生成的 Windows 命令使用同一模板，混用两代命令时无法确认归属。
                    if (priorLegacyWindows.HasValue && priorLegacyWindows != legacyWindows)
                        return false;
                    priorLegacyWindows = legacyWindows;

                    string key = monitor.Success ? "UnityMcp" : eventName;
                    if (owned.ContainsKey(key))
                        return false;
                    owned.Add(key, handler);
                    if (monitor.Success)
                        monitoringDigest = digest;
                    else
                    {
                        if (feedbackDigest != null && digest != feedbackDigest)
                            return false;
                        feedbackDigest = digest;
                    }
                }
                return true;
            }

            /// <summary>在原位置更新已确认的 Nova 处理器，将缺少的分组追加到对应事件末尾，保留项目命令的顺序。</summary>
            /// <param name="document">要就地合并的项目配置。</param>
            /// <param name="generated">当前框架为此工程生成的完整配置。</param>
            /// <param name="owned">已在项目配置中完成归属核对的处理器。</param>
            /// <returns>说明或钩子发生变化、需要写回文件时返回 true。</returns>
            private static bool MergeCodexHooks(JObject document, JObject generated, Dictionary<string, JObject> owned)
            {
                string description = (document["description"] as JValue)?.Value as string;
                bool changed = owned.Count > 0 && CodexFeedbackTitle(description) != null && description != c_CodexFeedbackDescription;
                if (changed)
                    document["description"] = c_CodexFeedbackDescription;
                if (document["hooks"] == null)
                    document["hooks"] = new JObject();
                var hooks = (JObject)document["hooks"];
                foreach (var entry in ((JObject)generated["hooks"]).Properties())
                {
                    foreach (var group in CodexHookGroups(entry.Value))
                    {
                        string key = (string)group["matcher"] == c_CodexUnityMcpMatcher ? "UnityMcp" : entry.Name;
                        if (owned.TryGetValue(key, out var handler))
                        {
                            var replacement = group["hooks"][0];
                            if (JToken.DeepEquals(handler, replacement))
                                continue;
                            handler.Replace(replacement.DeepClone());
                        }
                        else
                        {
                            if (hooks[entry.Name] == null)
                                hooks[entry.Name] = new JArray();
                            ((JArray)hooks[entry.Name]).Add(group.DeepClone());
                        }
                        changed = true;
                    }
                }
                return changed;
            }

            /// <summary>根据事件和历史模板确定应核对的名称。项目自有说明下只接受对应事件已发布过的名称。</summary>
            private static string CodexObservedLabel(string eventName, string currentLabel, string description, string actual)
            {
                string title = CodexFeedbackTitle(description);
                if (title != null)
                    return CodexHookLabel(eventName, currentLabel, description, title);
                if (eventName == "SessionStart" && (actual == c_PreviousCodexFeedbackTitle || actual == c_PreviousCodexFeedbackTitle + "（可选）"))
                    return actual;
                if (eventName == "UserPromptSubmit" && actual == "Nova 在本机识别框架相关任务")
                    return actual;
                return currentLabel;
            }
        }
    }
}
