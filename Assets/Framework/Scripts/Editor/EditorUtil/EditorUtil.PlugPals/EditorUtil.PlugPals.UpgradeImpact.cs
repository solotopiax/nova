/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  EditorUtil.PlugPals.UpgradeImpact.cs
 * author:    taoye
 * created:   2026/12/22
 * descrip:   版本确认时核对协作职责与钩子变化
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;

namespace NovaFramework.Editor
{
    public static partial class EditorUtil
    {
        public static partial class PlugPals
        {
            /// <summary>窗口和 Agent 共用同一份只读摘要。仅绑定本次确认，不写入项目或个人配置。</summary>
            internal sealed class UpgradeImpact
            {
                internal readonly string Message;
                internal readonly string Fingerprint;

                internal UpgradeImpact(string message, JArray inputs)
                {
                    Message = message;
                    Fingerprint = StudioDigest(Encoding.UTF8.GetBytes(inputs.ToString(Formatting.None)));
                }
            }

            private static readonly string[] s_FeedbackEvents =
                { "SessionStart", "UserPromptSubmit", "PostToolUse", "Stop", "Interrupt" };

            /// <summary>只展示当前版本对的白名单事件。远端元数据仅为预告，不能作为本机授权证据。</summary>
            internal static string FrameworkHookImpact(PackageDisplayEntry entry, bool sameSource)
            {
                const string unknown = "缺少与当前版本和来源匹配的钩子对照。升级后请核对五项自动反馈及可选的 Unity MCP 统计。";
                if (entry.Status == PackageStatus.NotInstalled && string.IsNullOrEmpty(entry.LocalVersion))
                    return "首次使用 Codex 时，由每位成员审查五项自动反馈。Unity MCP 统计单独选择。";
                if (!sameSource || !IsStudioVersion(entry.LocalVersion) || !IsStudioVersion(entry.LatestVersion) ||
                    CompareSemVer(entry.LatestVersion, entry.LocalVersion) <= 0 ||
                    !(entry.Nova?.HookImpact is JObject data) || data.Count != 5 ||
                    !JToken.DeepEquals(data["schemaVersion"], new JValue(1)) ||
                    !JToken.DeepEquals(data["fromVersion"], new JValue(entry.LocalVersion)) ||
                    !JToken.DeepEquals(data["toVersion"], new JValue(entry.LatestVersion)))
                    return unknown;

                bool ReadEvents(string field, out HashSet<string> names)
                {
                    names = new HashSet<string>(StringComparer.Ordinal);
                    if (!(data[field] is JArray rows) || rows.Count > s_FeedbackEvents.Length + 1) return false;
                    foreach (var row in rows)
                        if (row.Type != JTokenType.String ||
                            ((string)row != "UnityMcp" && !s_FeedbackEvents.Contains((string)row)) ||
                            !names.Add((string)row)) return false;
                    return true;
                }

                if (!ReadEvents("scripts", out var scripts) || !ReadEvents("configuration", out var config)) return unknown;
                var events = s_FeedbackEvents.Where(id => scripts.Contains(id) || config.Contains(id)).ToArray();
                string changes = events.Length == 0 ? "五项自动反馈未列出变化" :
                    $"自动反馈有 {events.Length}/5 项变化，升级后请复核 " +
                    string.Join("、", events.Select(id => id + (scripts.Contains(id)
                        ? config.Contains(id) ? "（脚本及配置）" : "（脚本）" : "（配置）")));
                string optional = scripts.Contains("UnityMcp") || config.Contains("UnityMcp")
                    ? "可选的 Unity MCP 统计有变化，已启用时请单独复核" : "可选的 Unity MCP 统计未列出变化";
                return $"按仓库版本说明，{changes}。{optional}。个人授权以本机检查为准。";
            }

            /// <summary>只显示已知职责的短名。未知编号、冲突和未完成登记均不推断为默认全量或未选择。</summary>
            private static string UpgradeSelectionMessage(string text, bool pending, bool includesFramework)
            {
                const string unknown = "项目职责、登记或入口尚未核实。保留原件，到「本地项目职责」预览并核对。勿运行旧版全量同步。";
                if (pending) return unknown;
                if (text == null) return "尚未采用项目职责选择。本次不自动迁移已有入口。";
                try
                {
                    string mode = SelectionMode(text, out var enabled, out _);
                    if (mode == "off") return "项目已选择关闭官方入口。请保留项目选择和本地登记。登记丢失后，旧版全量同步可能重新创建所有入口。";
                    string Label(string id) => id switch
                    {
                        "nova.studio.handoff" => "交接", "nova.studio.prototype" => "原型",
                        "nova.studio.design" => "玩法设计", "nova.studio.content" => "内容制作",
                        "nova.studio.playtest" => "试玩", "nova.studio.architecture" => "工程方案",
                        "nova.studio.planning" => "排期", "nova.studio.qa" => "QA",
                        "nova.studio.release" => "发布准备", _ => null
                    };
                    var labels = enabled.OrderBy(id => id, StringComparer.Ordinal).Select(Label).ToArray();
                    if (labels.Any(label => label == null)) return unknown;
                    string studio = labels.Length == 0 ? "未选制作职责" : "制作职责保留" + string.Join("、", labels);
                    var skills = StudioObject(text)["frameworkSkills"] as JArray;
                    string framework = skills == null ? "工程入口范围待核实" : $"工程入口已选 {skills.Count} 项";
                    if (includesFramework && skills?.Count > 0)
                        return $"{studio}，{framework}。新增职责保持关闭。\n" +
                            "请先备份并在副本演练。若仅缓存位置变化，换包后保留原选择，到「本地项目职责」预览并确认更新链接，再刷新会话。\n" +
                            "正文有变化时，旧工程入口可能无法更新或移除。原版本关闭官方入口会同时停用制作和工程，请先与团队确认。";
                    return $"{studio}，{framework}。新增职责保持关闭。升级后请检查入口，再刷新当前会话。";
                }
                catch (Exception) { return unknown; }
            }

            /// <summary>先复核可用版本，再准备本次确认，防止旧候选列表在切换身份后继续弹出。</summary>
            internal static UpgradeImpact PreviewUpgrade(string manifestPath, IReadOnlyList<RegistryPackageCandidate> targets)
            {
                if (!CanPreviewReleaseTargets(targets)) throw new InvalidOperationException(c_ReleaseUnavailable);
                return BuildUpgradeImpact(manifestPath, targets);
            }

            /// <summary>普通包不读取协作文件。摘要使用真实版本绑定确认，仅在展示文字中隐藏不可见版本。</summary>
            private static UpgradeImpact BuildUpgradeImpact(string manifestPath, IReadOnlyList<RegistryPackageCandidate> targets)
            {
                var framework = targets.FirstOrDefault(t => t?.entry?.Name == c_FrameworkPackageName);
                var studio = targets.FirstOrDefault(t => t?.entry?.Name == c_StudioPackageName);
                if (framework == null && studio == null) return null;
                string folder = Path.GetDirectoryName(Path.GetFullPath(manifestPath));
                string project = Path.GetDirectoryName(folder);
                string lockPath = Path.Combine(folder, "packages-lock.json");
                var choice = AgentSkills.ReadUpgradeSelection(project);
                var lines = new List<string>();
                var inputs = new JArray(StudioGeneration, ComputePackageStateFingerprint(manifestPath, lockPath),
                    choice.Fingerprint, choice.Pending);
                foreach (var target in targets.OrderBy(t => t.entry.Name, StringComparer.Ordinal))
                {
                    var entry = target.entry;
                    var dependencies = new JObject();
                    if (entry.Dependencies != null)
                        foreach (var pair in entry.Dependencies.OrderBy(p => p.Key, StringComparer.Ordinal))
                            dependencies[pair.Key] = pair.Value;
                    inputs.Add(new JArray(entry.Name, entry.LocalVersion, entry.LatestVersion, target.source.Url,
                        target.source.Name, entry.IsNonRegistry, (int)entry.Status, dependencies,
                        entry.Nova == null ? null : JObject.FromObject(entry.Nova)));
                }
                if (framework != null)
                {
                    var entry = framework.entry;
                    bool sameSource = MatchesRoleFramework(ReadManifest(manifestPath), ReadPackagesLock(lockPath),
                        framework.source.Url, entry.LocalVersion);
                    lines.Add(string.IsNullOrEmpty(entry.LocalVersion) ? $"安装 Framework {entry.LatestVersion}" :
                        $"Framework {VisibleInstalledVersion(entry.LocalVersion) ?? "当前安装版本"} → {entry.LatestVersion}");
                    lines.Add(FrameworkHookImpact(entry, sameSource));
                }
                if (studio != null)
                {
                    lines.Add(StudioImpact(studio.entry));
                    if (framework == null) lines.Add("本批未选择 Framework，制作资料本身不提供自动反馈脚本。");
                }
                lines.Add(UpgradeSelectionMessage(choice.Text, choice.Pending, framework != null));
                string message = string.Join("\n", lines);
                inputs.Add(message);
                return new UpgradeImpact(message, inputs);
            }

            /// <summary>在确认时显示的版本必须仍是 Unity 已注册的版本，包括原本未安装的条目。</summary>
            internal static bool MatchesInstalledVersions(IReadOnlyList<RegistryPackageCandidate> targets,
                IReadOnlyDictionary<string, string> installed) => targets.All(target =>
                installed.TryGetValue(target.entry.Name, out var version)
                    ? !string.IsNullOrEmpty(version) && target.entry.LocalVersion == version
                    : string.IsNullOrEmpty(target.entry.LocalVersion));

            /// <summary>确认后再次检查版本范围，普通包没有协作摘要也不能跳过。其余内容仍按原指纹复核。</summary>
            internal static bool MatchesUpgrade(UpgradeImpact approved, string manifestPath,
                IReadOnlyList<RegistryPackageCandidate> targets) =>
                CanPreviewReleaseTargets(targets) && approved?.Fingerprint == BuildUpgradeImpact(manifestPath, targets)?.Fingerprint;
        }
    }
}
