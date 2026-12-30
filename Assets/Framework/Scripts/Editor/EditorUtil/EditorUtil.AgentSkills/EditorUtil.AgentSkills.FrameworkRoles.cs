/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  EditorUtil.AgentSkills.FrameworkRoles.cs
 * author:    taoye
 * created:   2026/12/22
 * descrip:   读取 Framework 的工程职责，校验原有归属与必要依赖
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Newtonsoft.Json.Linq;

namespace NovaFramework.Editor
{
    public static partial class EditorUtil
    {
        public static partial class AgentSkills
        {
            /// <summary>只接受当前包目录与合同共同承认的工程技能。展示分组不复制或替代技能合同。</summary>
            private static HashSet<string> ReadFrameworkGroups(string agents, JObject catalog,
                Dictionary<string, CatalogSkill> skills, PlugPals.StudioChoices choices = null)
            {
                var modules = ReadJsonObject(Path.Combine(agents, "collaboration-modules.json"));
                var fields = new HashSet<string>(StringComparer.Ordinal) { "schemaVersion", "package", "modules" };
                ValidateObjectFields(modules, fields, fields, "工程职责目录");
                if (modules["schemaVersion"].Type != JTokenType.Integer || (int)modules["schemaVersion"] != 1 ||
                    (string)modules["package"] != c_FrameworkPackageName || !(modules["modules"] is JArray groups))
                    throw new InvalidDataException("工程职责目录版本或提供方不匹配。");
                var official = new HashSet<string>(skills.Keys, StringComparer.Ordinal);
                var studio = ReadStringArray(catalog["capabilityGroups"]?["game-studios"], "Game Studios", false, true, true);
                official.ExceptWith(studio);
                var assigned = new HashSet<string>(StringComparer.Ordinal);
                var ids = new HashSet<string>(StringComparer.Ordinal);
                var labels = new HashSet<string>(StringComparer.Ordinal);
                var rowFields = new HashSet<string>(StringComparer.Ordinal) { "id", "label", "skills", "requires", "aliases" };
                foreach (var group in groups)
                {
                    if (!(group is JObject row)) throw new InvalidDataException("职责分组必须是对象。");
                    ValidateObjectFields(row, rowFields, rowFields, "工程职责分组");
                    string id = ReadRequiredString(row, "id", "工程职责");
                    string label = ReadRequiredString(row, "label", "工程职责");
                    var members = ReadStringArray(row["skills"], id, true, true, true);
                    if (!id.StartsWith("nova.framework.", StringComparison.Ordinal) || !ids.Add(id) ||
                        !labels.Add(label) || label.Length > 50 ||
                        ReadStringArray(row["requires"], id, false, true, true).Count != 0 ||
                        ReadStringArray(row["aliases"], id, false, true, true).Count != 0)
                        throw new InvalidDataException("工程职责标识、标签或依赖规则无效。");
                    foreach (var member in members)
                    {
                        if (!official.Contains(member) || !assigned.Add(member) ||
                            member.StartsWith("nova-project-game-", StringComparison.Ordinal))
                            throw new InvalidDataException("工程入口重复、归属不明或与制作入口冲突。");
                        if (choices == null) continue;
                        choices.Titles.Add(member, FrameworkEntryTitle(agents, skills[member]));
                    }
                    choices?.Groups.Add(label, members.AsReadOnly());
                }
                if (!official.SetEquals(assigned)) throw new InvalidDataException("存在尚未归类的工程技能，保留现有入口。");
                return assigned;
            }

            /// <summary>勾选框与缺项提示共用当前安装包的标题，缺少标题时保留可核对的入口编号。</summary>
            private static string FrameworkEntryTitle(string agents, CatalogSkill skill)
            {
                string path = Path.Combine(GetSafeChild(agents, skill.RelativePath, skill.Id), "SKILL.md");
                string heading = File.ReadLines(path).FirstOrDefault(line => line.StartsWith("# ", StringComparison.Ordinal));
                string title = heading?.Substring(2).Trim();
                return string.IsNullOrEmpty(title) ? skill.Id : title;
            }

            /// <summary>查看已有登记时，按明确选择或迁移前的受管项目预填，不把未登记目录作为选择依据。</summary>
            internal static void PopulateFrameworkChoices(PlugPals.StudioChoices choices, string agents)
            {
                var skills = LoadAndValidateCatalog(agents, out var catalog, out _)
                    .ToDictionary(skill => skill.Id, StringComparer.Ordinal);
                var framework = ReadFrameworkGroups(agents, catalog, skills, choices);
                if (choices.Original != null)
                {
                    var saved = JObject.Parse(choices.Original)["frameworkSkills"];
                    if (saved != null)
                        choices.Framework.UnionWith(ReadStringArray(saved, "工程选择", false, true, true));
                    if (!choices.Framework.IsSubsetOf(framework))
                        throw new InvalidDataException("项目选择含未识别的工程职责，保留原状。");
                    return;
                }
                var paths = GetManagedPaths(NormalizeDirectory(choices.Project, "项目根目录"));
                var state = ReadJsonObjectIfExists(paths.StatePath);
                if (state == null) return;
                if ((int?)state["schemaVersion"] == c_SelectionSchema)
                    throw new InvalidOperationException("项目选择文件缺失，先从项目备份恢复原选择。");
                var owned = ValidateTransactionState(state, "state", paths.StatePath, true);
                choices.Framework.UnionWith(owned.Properties().Select(p => p.Name).Where(framework.Contains));
            }

            /// <summary>只用于填入本次草稿。保存时仍逐项列出入口，升级不会重新展开预设。</summary>
            internal enum RolePreset { Engineering, Standard, Solo }

            /// <summary>以已检查的目录为范围。缺少任一必选项时保留整个草稿，调用方仍须重新预览。</summary>
            internal static bool TryFillRolePreset(PlugPals.StudioChoices draft, RolePreset preset)
            {
                IEnumerable<string> framework = draft.Titles.Keys;
                IEnumerable<string> studio;
                switch (preset)
                {
                    case RolePreset.Engineering:
                        framework = new[]
                        {
                            "nova-project-router", "nova-project-development", "nova-project-check-readiness",
                            "nova-project-manage-upm-package", "nova-project-upgrade-framework",
                            "nova-project-preflight-build", "nova-project-diagnose-build",
                            "nova-project-diagnose-startup", "nova-project-diagnose-device-runtime"
                        };
                        studio = Array.Empty<string>();
                        break;
                    case RolePreset.Standard:
                        studio = new[] { "nova.studio.planning", "nova.studio.qa", "nova.studio.handoff" };
                        break;
                    case RolePreset.Solo:
                        studio = draft.Roles.Keys;
                        break;
                    default:
                        return false;
                }
                if (draft.Titles.Count == 0 || !framework.All(draft.Titles.ContainsKey) ||
                    (preset != RolePreset.Engineering && (draft.FrameworkOnly || draft.Roles.Count == 0)) ||
                    !studio.All(draft.Roles.ContainsKey)) return false;

                draft.Framework.Clear();
                draft.Framework.UnionWith(framework);
                draft.Enabled.Clear();
                draft.Enabled.UnionWith(studio);
                draft.Mode = "selected";
                return true;
            }

            /// <summary>旧版制作选择缺少工程范围时不能移除旧项目的工程入口。依赖必须由项目明确选中。</summary>
            private static HashSet<string> FrameworkSelection(string selection, JObject old, HashSet<string> framework,
                Dictionary<string, CatalogSkill> catalog, string agents)
            {
                var policy = JObject.Parse(selection);
                var raw = policy["frameworkSkills"];
                if (raw == null && old.Properties().Any(p => framework.Contains(p.Name)))
                    throw new InvalidOperationException("当前选择没有列明工程入口，无法安全修改原有工程职责。");
                var enabled = new HashSet<string>(StringComparer.Ordinal);
                if (raw != null) enabled.UnionWith(ReadStringArray(raw, "工程选择", false, true, true));
                if (!enabled.IsSubsetOf(framework))
                    throw new InvalidDataException("工程选择与当前 Framework 职责目录不匹配。");
                if ((string)policy["projection"]["mode"] == "off")
                {
                    enabled.Clear();
                    return enabled;
                }

                string Label(string id)
                {
                    string title = FrameworkEntryTitle(agents, catalog[id]);
                    return title == id ? id : $"{title}（{id}）";
                }
                var missing = new List<string>();
                foreach (string id in enabled.OrderBy(id => id, StringComparer.Ordinal))
                {
                    bool first = true;
                    foreach (string dependency in catalog[id].Requires)
                    {
                        if (enabled.Contains(dependency)) continue;
                        if (first) missing.Add(Label(id) + " 还需要");
                        first = false;
                        missing.Add("• " + Label(dependency));
                    }
                }
                if (missing.Count != 0)
                    throw new InvalidOperationException("请在「基础与工程入口」补选下列入口，或取消对应工作流，再点「预览项目变更」。\n" +
                        string.Join("\n", missing));
                return enabled;
            }
        }
    }
}
