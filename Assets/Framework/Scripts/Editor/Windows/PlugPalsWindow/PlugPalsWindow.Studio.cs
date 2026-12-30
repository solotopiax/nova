/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  PlugPalsWindow.Studio.cs
 * author:    taoye
 * created:   2026/12/22
 * descrip:   制作包详情中的项目职责选择
 ***************************************************************/

using System;
using System.Linq;
using UnityEditor;
using UnityEngine;

namespace NovaFramework.Editor
{
    public sealed partial class PlugPalsWindow
    {
        /// <summary>退出、重新打开或切换职责页时作废待执行回调和预览，保留磁盘上的项目选择。</summary>
        private void ResetStudioView()
        {
            EditorApplication.delayCall -= RefreshLocalModules;
            m_ReadingModules = false;
            m_LocalGeneration = null;
            m_LocalModules = null;
            CancelPackageChange();
            CancelRoleAction();
            m_RoleEntry = null;
            m_Roles = null;
            m_RolePlan = null;
            m_RoleStatus = null;
            m_ShowFrameworkRoles = false;
            m_ShowRetainedRoles = false;
            m_LocalRoles = false;
            m_LocalRoleScroll = Vector2.zero;
        }

        /// <summary>本地页不依赖远端列表，不构造虚拟包行。返回 true 时跳过所有仓库控件。</summary>
        private bool DrawLocalRolePage()
        {
            EditorUtil.Draw.Layout.Horizontal(() =>
            {
                EditorUtil.Draw.Button(m_LocalRoles ? "返回包列表" : "本地项目职责", 120f, false, () =>
                {
                    bool showLocal = !m_LocalRoles;
                    ResetStudioView();
                    m_LocalRoles = showLocal;
                });
                EditorUtil.Draw.Label(m_LocalRoles ?
                    "只检查本项目已安装的包。切换检查对象或返回列表会丢弃未应用的选择。" :
                    "无需等待仓库响应，即可管理已安装包的 Codex 入口。", false);
            });
            if (!m_LocalRoles) return false;
            m_LocalRoleScroll = EditorGUILayout.BeginScrollView(m_LocalRoleScroll);
            try
            {
                DrawLocalModules();
                DrawStudioChoices(null);
            }
            finally
            {
                EditorGUILayout.EndScrollView();
            }
            return true;
        }

        /// <summary>进入本地页或注册发生变化时只读一次，不在绘制期间访问包文件。</summary>
        private void EnsureLocalModules()
        {
            if (m_LocalGeneration != EditorUtil.PlugPals.StudioGeneration)
            {
                if (m_LocalGeneration != null)
                {
                    CancelRoleAction();
                    m_Roles = null;
                    m_RolePlan = null;
                    m_RoleStatus = "已安装的包有变化，请重新检查。";
                }
                m_LocalGeneration = EditorUtil.PlugPals.StudioGeneration;
                m_LocalModules = null;
                m_ReadingModules = true;
                EditorApplication.delayCall -= RefreshLocalModules;
                EditorApplication.delayCall += RefreshLocalModules;
            }
        }

        /// <summary>概览先于选择区显示。远端列表迟到时只更新可核实的最新版本。</summary>
        private void DrawLocalModules()
        {
            EnsureLocalModules();
            EditorUtil.Draw.Line();
            EditorUtil.Draw.Label("本地协作模块", EditorStyles.boldLabel, false);
            DrawLocalModule("Nova Framework", m_LocalModules?[0], s_LastFrameworkCheck);
            DrawLocalModule("Game Studios", m_LocalModules?[1], s_LastStudioCheck);
            EditorUtil.Draw.Label("检查记录仅供参考。下载、升级或重新解析请返回包列表并刷新对应仓库。", EditorStyles.wordWrappedLabel, false);
        }

        /// <summary>两个仓库都返回同一来源时，不凭列表先后顺序猜测版本。</summary>
        internal string LocalLatest(EditorUtil.PlugPals.RoleModule module)
        {
            if (module?.Registry == null) return null;
            bool external = m_LoadedExternalUrl?.TrimEnd('/') == module.Registry && m_ExternalPackages != null;
            bool cloud = m_LoadedInternalUrl?.TrimEnd('/') == module.Registry && m_InternalPackages != null;
            if (external == cloud) return null;
            if (external && m_ExternalUrl == m_LoadedExternalUrl && string.IsNullOrEmpty(m_ExternalErrorMessage))
                return module.Latest(m_LoadedExternalUrl, m_ExternalPackages);
            if (cloud && m_InternalUrl == m_LoadedInternalUrl && string.IsNullOrEmpty(m_InternalErrorMessage))
                return module.Latest(m_LoadedInternalUrl, m_InternalPackages);
            return null;
        }

        /// <summary>分别展示本地记录、同源远端版本和上次检查，历史结果不用于当前操作。</summary>
        private void DrawLocalModule(string title, EditorUtil.PlugPals.RoleModule module, string lastCheck)
        {
            string local = module?.Local ?? (m_ReadingModules ? "读取中…" : "本地状态待核实");
            EditorUtil.Draw.Label($"{title}    {ReleaseText(local)}    最新版本 {ReleaseText(LocalLatest(module)) ?? "未知"}",
                EditorStyles.wordWrappedLabel, false);
            EditorUtil.Draw.Label("上次检查    " + (ReleaseText(lastCheck) ?? "暂无记录"), EditorStyles.wordWrappedLabel, false);
        }

        /// <summary>进入页面及主动检查时读取安装概况。读取失败不阻断原检查入口，也不沿用旧结果。</summary>
        private void RefreshLocalModules()
        {
            EditorApplication.delayCall -= RefreshLocalModules;
            m_ReadingModules = false;
            if (!this || !m_LocalRoles) return;
            try { m_LocalModules = EditorUtil.PlugPals.ReadRoleModules(); }
            catch (Exception) { m_LocalModules = null; }
            Repaint();
        }

        /// <summary>本地检查没有包行。仓库操作必须仍指向完成刷新后可见的同一个已安装条目。</summary>
        internal static bool IsRoleContextCurrent(bool local, bool fetching, EditorUtil.PlugPals.PackageDisplayEntry entry,
            System.Collections.Generic.IReadOnlyList<EditorUtil.PlugPals.PackageDisplayEntry> visible)
        {
            if (local) return entry == null;
            return !fetching && HasRoleControls(entry) && visible != null && visible.Any(row => ReferenceEquals(row, entry));
        }

        /// <summary>检查前立即撤下上一个目标的草稿，即使延后检查被取消也不允许沿用旧预览。</summary>
        private void QueueRoleCheck(EditorUtil.PlugPals.PackageDisplayEntry entry, bool framework)
        {
            m_Roles = null;
            m_RolePlan = null;
            QueueRoleAction(entry, () => ReadRoles(entry, framework));
        }

        /// <summary>关闭、切页或再次请求时撤销旧回调。更新循环已取出的旧委托仍须核对请求编号。</summary>
        private void CancelRoleAction()
        {
            m_RoleRequest++;
            if (m_PendingRoleAction != null) EditorApplication.update -= m_PendingRoleAction;
            m_PendingRoleAction = null;
            m_CheckingRoles = false;
        }

        /// <summary>在下一次编辑器更新执行一次，离开绘制回调且不依赖检查器刷新。仓库刷新只影响包行操作。</summary>
        private void QueueRoleAction(EditorUtil.PlugPals.PackageDisplayEntry entry, Action action)
        {
            CancelRoleAction();
            int request = m_RoleRequest;
            m_CheckingRoles = true;
            m_RoleEntry = entry;
            m_PendingRoleAction = Run;
            EditorApplication.update += m_PendingRoleAction;

            void Run()
            {
                EditorApplication.update -= Run;
                if (!this || request != m_RoleRequest || m_PendingRoleAction == null) return;
                m_PendingRoleAction = null;
                try
                {
                    if (m_IsOperating || !IsRoleContextCurrent(m_LocalRoles, m_IsFetching, entry, m_FilteredPackages) ||
                        EditorApplication.isCompiling || EditorApplication.isUpdating || EditorApplication.isPlayingOrWillChangePlaymode)
                        throw new InvalidOperationException("包列表或编辑器状态已变化，请重新检查。");
                    action();
                }
                catch (Exception error)
                {
                    m_RolePlan = null;
                    m_RoleStatus = error is InvalidOperationException || error is System.IO.InvalidDataException ?
                        error.Message : "无法完成入口检查。请确认文件可读写，再检查已保存的选择和恢复状态。";
                }
                finally
                {
                    if (this && request == m_RoleRequest)
                    {
                        m_CheckingRoles = false;
                        Repaint();
                    }
                }
            }
        }

        /// <summary>直接核对 Editor 当前安装来源和既有选择。由仓库行进入时还需匹配该行的包名、来源和版本。</summary>
        private void ReadRoles(EditorUtil.PlugPals.PackageDisplayEntry entry, bool framework)
        {
            m_Roles = null;
            m_RolePlan = null;
            if (m_LocalRoles) RefreshLocalModules();
            string result = "未通过，请重新检查。";
            try
            {
                InspectRoleSource(entry, framework);
                result = m_Roles.Version + "  " + (m_Roles.Original == null ? "未迁移" :
                    m_Roles.Mode == "off" ? "已选择关闭" :
                    $"已选工程 {m_Roles.Framework.Count} 项、制作 {m_Roles.Enabled.Count} 项");
            }
            finally
            {
                string record = $"{DateTime.Now:MM-dd HH:mm:ss}  {result}";
                if (framework) s_LastFrameworkCheck = record;
                else s_LastStudioCheck = record;
            }
        }

        /// <summary>从当前生效的安装读取草稿与状态，不接受历史检查作为本次依据。</summary>
        private void InspectRoleSource(EditorUtil.PlugPals.PackageDisplayEntry entry, bool framework)
        {
            var source = framework ? EditorUtil.PlugPals.CurrentFrameworkInstallation() : EditorUtil.PlugPals.CurrentStudioInstallation();
            if (entry != null && (entry.Name != (framework ? c_NovaFrameworkPackagePrefix : EditorUtil.PlugPals.c_StudioPackageName) ||
                entry.LocalVersion != source.Version || GetRegistryUrl(entry)?.TrimEnd('/') != source.Registry?.TrimEnd('/')))
                throw new InvalidOperationException("此行与当前生效的仓库或版本不一致，请刷新包列表。");
            m_Roles = EditorUtil.PlugPals.InspectRoles(source);
            m_ShowFrameworkRoles = framework;
            m_RoleStatus = !framework ? EditorUtil.PlugPals.StudioEntryStatus(source, EditorUtil.AgentSkills.ResolveAgentsRoot) :
                m_Roles.Original == null ? "未迁移，原有入口保持不变" :
                m_Roles.Mode == "off" ? "已保存关闭选择，可预览检查同步状态" :
                $"已保存制作 {m_Roles.Enabled.Count} 项、工程 {m_Roles.Framework.Count} 项";
        }

        /// <summary>仅展示已检查的包版本与仓库主机及端口，不展示凭据、查询串或本机目录。</summary>
        internal static string RoleSourceLabel(bool framework, string version, string registry)
        {
            string host = Uri.TryCreate(registry, UriKind.Absolute, out var uri) &&
                (uri.Scheme == Uri.UriSchemeHttp || uri.Scheme == Uri.UriSchemeHttps) ? uri.Authority : "仓库名称不可用";
            return $"{(framework ? "Nova Framework" : "Game Studios")}  {version}  ·  {host}";
        }

        /// <summary>更新当前窗口的选择草稿并作废旧差量，不写入磁盘。</summary>
        private void ChooseRoleMode(string mode)
        {
            if (mode == "all") m_Roles.Enabled.UnionWith(m_Roles.Roles.Keys);
            m_Roles.Mode = mode;
            m_RolePlan = null;
            m_RoleStatus = mode == "off" ? "准备关闭所有官方入口" :
                $"准备启用制作 {m_Roles.Enabled.Count} 项、工程 {m_Roles.Framework.Count} 项";
        }

        /// <summary>替换未应用的选择前检查预设。成功和失败都作废旧预览。</summary>
        private void FillRolePreset(EditorUtil.AgentSkills.RolePreset preset)
        {
            m_RolePlan = null;
            if (!EditorUtil.AgentSkills.TryFillRolePreset(m_Roles, preset))
            {
                m_RoleStatus = "当前包缺少预设所需入口，已保留原选择。请重新检查或自定义。";
                return;
            }
            ChooseRoleMode(m_Roles.Mode);
        }

        /// <summary>两种检查范围共用当前草稿。只有核对过制作包才提供含制作职责的预设。</summary>
        private void DrawRolePresets(bool framework)
        {
            EditorUtil.Draw.Label("从预设开始，也可以直接勾选", EditorStyles.boldLabel, false);
            EditorUtil.Draw.Label("预设会替换尚未应用的勾选。可继续删减，预览并确认后才保存。不会下载包、授权或开启统计。",
                EditorStyles.wordWrappedLabel, false);
            EditorUtil.Draw.Layout.Horizontal(() =>
            {
                EditorUtil.Draw.Button("工程轻量", true, () => FillRolePreset(EditorUtil.AgentSkills.RolePreset.Engineering));
                if (framework) return;
                EditorUtil.Draw.Button("标准协作", true, () => FillRolePreset(EditorUtil.AgentSkills.RolePreset.Standard));
                EditorUtil.Draw.Button("一人项目", true, () => FillRolePreset(EditorUtil.AgentSkills.RolePreset.Solo));
            });
            EditorUtil.Draw.Label(framework
                ? "工程轻量包含基础协作、构建前检查和故障诊断。需要标准协作或一人项目时，请检查已安装的 Game Studios。"
                : "工程轻量只保留基础协作、构建前检查和故障诊断。标准协作包含全部工程入口和规划、测试、交接。一人项目包含当前全部入口。",
                EditorStyles.wordWrappedLabel, false);
        }

        /// <summary>逐项选择已有工程能力。仅调整制作职责时不改变工程入口，不自动勾选其他依赖。</summary>
        private void DrawFrameworkRoles()
        {
            string title = $"基础与工程入口   {m_Roles.Framework.Count} / {m_Roles.Titles.Count}";
            if (!EditorUtil.Draw.Foldout(ref m_ShowFrameworkRoles, title)) return;
            EditorUtil.Draw.Layout.Horizontal(() =>
            {
                EditorUtil.Draw.Button("全选当前工程入口", true, () =>
                {
                    m_Roles.Framework.UnionWith(m_Roles.Titles.Keys);
                    ChooseRoleMode("selected");
                });
                EditorUtil.Draw.Button("清空工程选择", true, () =>
                {
                    m_Roles.Framework.Clear();
                    ChooseRoleMode("selected");
                });
            });
            foreach (var group in m_Roles.Groups)
            {
                EditorUtil.Draw.Label(group.Key, EditorStyles.boldLabel, false);
                foreach (string id in group.Value)
                {
                    bool selected = m_Roles.Framework.Contains(id);
                    if (EditorUtil.Draw.ToggleLeft(m_Roles.Titles[id], selected) == selected) continue;
                    if (selected) m_Roles.Framework.Remove(id);
                    else m_Roles.Framework.Add(id);
                    ChooseRoleMode("selected");
                }
            }
        }

        /// <summary>保留项沿用已核对的计划顺序，单独展开，不从磁盘重新推断。</summary>
        internal static string DescribeRetained(EditorUtil.AgentSkills.SelectionPreview plan) =>
            string.Join("\n", plan.Changes.Unchanged);

        /// <summary>只显示本次选择实际依赖的操作，复用勾选框标题，找不到标题时保留编号。</summary>
        internal static string DescribeDependencies(EditorUtil.AgentSkills.SelectionPreview plan, EditorUtil.PlugPals.StudioChoices choices)
        {
            Func<string, string> label = id => choices.Titles.TryGetValue(id, out var name) ? name : id;
            return string.Join("\n", plan.Dependencies.Select(row =>
                $"{label(row.Workflow)} 需要 {string.Join("、", row.Operations.Select(label))}"));
        }

        /// <summary>汇总预览差异。冲突时仍可核对其余入口，整批不开放应用。</summary>
        internal static string DescribeSelection(EditorUtil.AgentSkills.SelectionPreview plan)
        {
            var changes = plan.Changes;
            string text = $"新增 {changes.Added.Count} 项，转换 {changes.Updated.Count} 项，移除 {changes.Removed.Count} 项，保留 {changes.Unchanged.Count} 项。";
            if (changes.Conflicts.Count > 0)
            {
                bool unknownFramework = changes.Conflicts.Any(c => c.Reason == "unverified-owner" &&
                    !c.Id.StartsWith("nova-project-game-", StringComparison.Ordinal));
                text = $"本次未应用。{changes.Conflicts.Count} 项冲突，整批暂停。请先核对并保留本地内容。\n" +
                    (unknownFramework
                        ? "若刚换包，请先备份并恢复原 Framework 版本、来源和安装位置，再预览。仍有冲突请停止，不要删除登记或覆盖入口。\n"
                        : string.Empty) +
                    string.Join("\n", changes.Conflicts.Select(c => c.Id + " · " + ConflictLabel(plan, c))) +
                    "\n其余入口的预览差异　" + text;
            }
            bool applicable = changes.Conflicts.Count == 0;
            if (applicable && plan.Recovering) text = "将续传中断的整批变更。\n" + text;
            if (applicable && plan.LegacyVersion != null)
                text += $"\n已核对 Framework {plan.LegacyVersion} 的 44 项旧版入口。将按当前包更新所选工程技能的正文和链接。请备份并核对下方移除清单。";
            int links = FrameworkLinkUpdates(plan);
            if (applicable && links > 0) text += $"\n其中 {links} 项工程入口将更新包链接。已按当前包内容核对旧副本，无需关闭官方入口。";
            if (applicable && plan.SourceRebind)
                text += "\n制作包来源或位置需要重新确认。即使入口数量不变，也请核对当前仓库和版本后再应用。";
            if (changes.Added.Count > 0) text += "\n新增  " + string.Join("、", changes.Added);
            if (changes.Updated.Count > 0) text += "\n转换  " + string.Join("、", changes.Updated);
            if (changes.Removed.Count > 0) text += "\n移除  " + string.Join("、", changes.Removed);
            text += "\n仅调整项目入口不会改动个人授权。若同时升级了包，请另查升级提示，按需重审钩子。";
            return text;
        }

        /// <summary>工程入口只允许已核实的链接重定位，制作入口另按制作包版本转换。</summary>
        private static int FrameworkLinkUpdates(EditorUtil.AgentSkills.SelectionPreview plan) =>
            plan.LegacyVersion == null ? plan.Changes.Updated.Count(id => !id.StartsWith("nova-project-game-", StringComparison.Ordinal)) : 0;

        /// <summary>仅按预览时的事实描述目录与归属，不推断缺失原因，也不在窗口绘制时访问磁盘。</summary>
        private static string ConflictLabel(EditorUtil.AgentSkills.SelectionPreview plan, EditorUtil.AgentSkills.ReconcileConflict conflict)
        {
            switch (conflict.Reason)
            {
                case "missing-managed": return "未找到入口目录，未补回";
                case "modified-managed": return "有本地改动";
                case "unowned-collision": return "存在同名项目入口";
                case "unsafe-link": return "路径包含链接";
                case "unverified-owner" when plan.UnverifiedDirectories.TryGetValue(conflict.Id, out bool present):
                    return present ? "入口目录仍在，无法确认归属，请保留原件" : "未找到入口目录，无法确认归属，未补回";
                default: return "无法确认归属";
            }
        }

        /// <summary>精确匹配已安装的 Framework 本体或制作包，不把 SDK 和 Kit 当成工程入口。</summary>
        internal static bool HasRoleControls(EditorUtil.PlugPals.PackageDisplayEntry entry)
        {
            return entry != null && (entry.Name == c_NovaFrameworkPackagePrefix ||
                entry.Name == EditorUtil.PlugPals.c_StudioPackageName) &&
                (entry.Status == EditorUtil.PlugPals.PackageStatus.Installed ||
                 entry.Status == EditorUtil.PlugPals.PackageStatus.Upgradeable);
        }

        /// <summary>本地页显式选择检查对象，仓库行由已安装包名决定。检查和应用统一延后执行。</summary>
        private void DrawStudioChoices(EditorUtil.PlugPals.PackageDisplayEntry entry)
        {
            if (m_LocalRoles ? entry != null : !HasRoleControls(entry)) return;
            bool framework = m_LocalRoles ? m_Roles?.FrameworkOnly == true : entry.Name == c_NovaFrameworkPackagePrefix;
            bool current = ReferenceEquals(m_RoleEntry, entry);
            EditorUtil.Draw.Line();
            EditorUtil.Draw.Label("项目职责与 Codex 入口", EditorStyles.boldLabel, false);
            EditorUtil.Draw.DisabledGroup(m_CheckingRoles || (!m_LocalRoles && m_IsFetching) || m_IsOperating, () =>
            {
                EditorUtil.Draw.Layout.Horizontal(() =>
                {
                    if (m_LocalRoles)
                    {
                        EditorUtil.Draw.Button("检查基础与工程", 140f, true, () => QueueRoleCheck(null, true));
                        EditorUtil.Draw.Button("检查 Game Studios", 164f, true, () => QueueRoleCheck(null, false));
                    }
                    else EditorUtil.Draw.Button("检查项目", 100f, true, () => QueueRoleCheck(entry, framework));
                    EditorUtil.Draw.Label(current ? (m_CheckingRoles ? "检查中…" : ReleaseText(m_RoleStatus) ?? "未检查") : "未检查",
                        EditorStyles.wordWrappedLabel, false);
                });
                if (m_LocalRoles && m_Roles == null)
                {
                    EditorUtil.Draw.HelpBox(MessageType.Info, new[]
                    {
                        "只管理基础与工程入口时，检查基础与工程。需要制作职责或已保存制作选择时，检查 Game Studios。"
                    }, false);
                    return;
                }
                EditorUtil.Draw.HelpBox(MessageType.Info, new[]
                {
                    framework ?
                        "只管理基础与工程入口无需安装 Game Studios。已有制作选择请到制作包详情调整。旧全量项目切换到纯工程时会移除现有制作入口，请先核对预览。" :
                        "调整制作职责时保留已选的工程入口。展开「基础与工程入口」可单独调整。关闭官方入口会同时停用两类入口，项目自有内容和个人授权保留。"
                }, false);
                if (!current || m_Roles == null || m_Roles.FrameworkOnly != framework ||
                    (entry != null && m_Roles.Version != entry.LocalVersion)) return;
                string sourceLabel = ReleaseText(RoleSourceLabel(framework, m_Roles.Version, m_Roles.Registry));
                EditorUtil.Draw.Label(sourceLabel, EditorStyles.wordWrappedLabel, false);
                DrawRolePresets(framework);

                EditorUtil.Draw.Layout.Horizontal(() =>
                {
                    if (!framework) EditorUtil.Draw.Button("全选当前制作职责", true, () => ChooseRoleMode("all"));
                    EditorUtil.Draw.Button("自定义（仅启用所选）", true, () => ChooseRoleMode("selected"));
                    if (!framework) EditorUtil.Draw.Button("清空制作选择", true, () =>
                    {
                        m_Roles.Enabled.Clear();
                        ChooseRoleMode("selected");
                    });
                    EditorUtil.Draw.Button("只用框架（关闭官方入口）", true, () => ChooseRoleMode("off"));
                });
                EditorUtil.Draw.DisabledGroup(m_Roles.Mode == "off", () =>
                {
                    foreach (var role in m_Roles.Roles)
                    {
                        bool enabled = m_Roles.Enabled.Contains(role.Key);
                        if (EditorUtil.Draw.ToggleLeft(role.Value, enabled) == enabled) continue;
                        if (enabled) m_Roles.Enabled.Remove(role.Key);
                        else m_Roles.Enabled.Add(role.Key);
                        ChooseRoleMode("selected");
                    }
                    DrawFrameworkRoles();
                });
                EditorUtil.Draw.Button("预览项目变更", true, () => QueueRoleAction(entry, () =>
                {
                    m_RolePlan = EditorUtil.PlugPals.PreviewRoles(m_Roles);
                    m_ShowRetainedRoles = false;
                    m_RoleStatus = m_RolePlan.Changes.Conflicts.Count != 0 ? "有冲突，暂不应用" :
                        m_RolePlan.Recovering ? "等待恢复" : m_RolePlan.RegistrationChanges ? "等待确认" : "入口与选择一致";
                }));
                if (m_RolePlan == null) return;
                EditorUtil.Draw.Label(ReleaseText(DescribeSelection(m_RolePlan)), EditorStyles.wordWrappedLabel, false);
                if (m_RolePlan.Dependencies.Count != 0)
                    EditorUtil.Draw.Label(DescribeDependencies(m_RolePlan, m_Roles), EditorStyles.wordWrappedLabel, false);
                if (m_RolePlan.Changes.Unchanged.Count != 0 &&
                    EditorUtil.Draw.Foldout(ref m_ShowRetainedRoles, $"保留的入口（{m_RolePlan.Changes.Unchanged.Count}）"))
                    EditorUtil.Draw.Label(DescribeRetained(m_RolePlan), EditorStyles.wordWrappedLabel, false);
                if (m_RolePlan.Changes.Conflicts.Count != 0 || !m_RolePlan.RegistrationChanges) return;
                EditorUtil.Draw.Button(m_RolePlan.Recovering ? "恢复入口同步" : "应用项目选择", true, () =>
                {
                    var approved = m_RolePlan;
                    var draft = m_Roles;
                    if (!EditorUtility.DisplayDialog("确认更改整个项目的官方入口",
                        sourceLabel + "\n" + (approved.SourceRebind ? "将重新确认制作包来源或位置。\n" : "") +
                        (approved.LegacyVersion != null ? $"从 Framework {ReleaseText(approved.LegacyVersion)} 全量入口迁移，将更新所选工程技能的正文和链接。\n" : "") +
                        (FrameworkLinkUpdates(approved) > 0 ? $"将更新 {FrameworkLinkUpdates(approved)} 项工程入口的包链接。\n" : "") +
                        $"启用 {approved.Changes.Added.Count + approved.Changes.Updated.Count + approved.Changes.Unchanged.Count} 项，移除 {approved.Changes.Removed.Count} 项。\n" +
                        $"其中移除工程入口 {approved.Changes.Removed.Count(id => draft.Titles.ContainsKey(id))} 项，" +
                        $"制作入口 {approved.Changes.Removed.Count(id => id.StartsWith("nova-project-game-", StringComparison.Ordinal))} 项。" +
                        "将保存项目选择并同步受管入口。已打开的会话可能需要刷新。", "确认应用", "取消")) return;
                    QueueRoleAction(entry, () =>
                    {
                        EditorUtil.PlugPals.ApplyRoles(draft, approved);
                        ReadRoles(entry, draft.FrameworkOnly);
                        m_RoleStatus = draft.Mode == "off"
                            ? "已关闭官方入口。请勿沿用旧会话中的入口，刷新 Codex 技能列表后核对。"
                            : "入口已同步。请在 Codex 刷新工程根和任务目录的技能列表，核对后再用。仅新开会话可能仍显示旧入口。";
                    });
                });
            });
        }
    }
}
