/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  MaterialImportWindow.cs
 * author:    Nova
 * created:   2026/12/09
 * descrip:   运营物料导入前的逐项配置对比与显式确认窗口
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEngine;
using Coord = NovaFramework.Editor.EditorUtil.Config.DimensionProjector.Coord;
using MaterialImportChange = NovaFramework.Editor.EditorUtil.Config.MaterialImportChange;
using MaterialImportCoverage = NovaFramework.Editor.EditorUtil.Config.MaterialImportCoverage;
using MaterialImportRow = NovaFramework.Editor.EditorUtil.Config.MaterialImportRow;
using MaterialImportModule = NovaFramework.Editor.EditorUtil.Config.MaterialImportModule;
using MaterialImportPlan = NovaFramework.Editor.EditorUtil.Config.MaterialImportPlan;

namespace NovaFramework.Editor
{
    internal sealed partial class MaterialImportWindow : EditorWindow
    {
        [NonSerialized] private MaterialImportPlan m_Plan;
        [NonSerialized] private Func<ConfigMasterSO> m_Current;
        [NonSerialized] private string m_Error;
        [NonSerialized] private Func<Coord> m_Coordinate;
        [NonSerialized] private EditorApplication.CallbackFunction m_PendingConfirmation;
        private const float NavigationWidth = 176f;
        private Vector2 m_NavigationScroll, m_DetailScroll, m_NoticeScroll;
        [NonSerialized] private bool m_Finished, m_Busy;
        private bool m_ShowNotices, m_ShowMatches;
        private readonly HashSet<MaterialImportRow> m_Expanded = new();
        private readonly Dictionary<(MaterialImportRow, bool), Vector2> m_TextScroll = new();
        [NonSerialized] private GUIStyle m_Cell, m_Title, m_Field, m_Equal, m_Added, m_Removed, m_Modified;
        [NonSerialized] private bool m_ProSkin;
        internal MaterialImportModule SelectedModule { get; private set; }
        internal IReadOnlyList<MaterialImportModule> ChangedModules { get; private set; } = Array.Empty<MaterialImportModule>();
        private (string Count, string Uncompared)[] m_Coverage = Array.Empty<(string, string)>();
        internal bool ImportCompleted => m_Finished;
        internal bool IsBusy => m_Busy;
        internal string ErrorMessage => m_Error;

        /// <summary>
        /// 打开可并行操作编辑器的比较工具窗，若已有预览则释放上一份。
        /// </summary>
        internal static MaterialImportWindow Open(Func<ConfigMasterSO> current, Func<Coord> coordinate)
        {
            var window = GetWindow<MaterialImportWindow>(true, "Nova · 运营物料对比", true);
            window.LoadComparison(current, coordinate);
            return window;
        }

        /// <summary>
        /// 绑定当前配置并恢复令牌，已验证且未暂停时自动获取一次。
        /// </summary>
        internal void LoadComparison(Func<ConfigMasterSO> current, Func<Coord> coordinate,
            EditorUtil.Config.MaterialServiceSettings connection = null)
        {
            minSize = new Vector2(800, 460);
            CancelRequest();
            ReleasePreview();
            m_Current = current;
            m_Coordinate = coordinate;
            BeginSourceSession(current?.Invoke());
            QueueSourceAction(() => RestoreToken(connection));
        }

        /// <summary>
        /// 刷新两服覆盖范围，默认只选中第一项仍有差异的模块。
        /// </summary>
        private void ShowPlan()
        {
            m_Coverage = m_Plan.Coverage.Select(FormatCoverage).ToArray();
            ChangedModules = m_Plan.Modules.Where(module => module.DifferenceCount > 0).ToArray();
            SelectModule(ChangedModules.FirstOrDefault());
        }

        /// <summary>
        /// 把确认绑定到点击时看到的预览，切换目标或重新获取后先前的点击失效。
        /// </summary>
        internal void RequestConfirmation()
        {
            if (m_Busy || m_Error != null || m_Finished || m_Plan?.HasChanges != true) return;
            m_Busy = true;
            var reviewed = m_Plan;
            m_PendingConfirmation = () => ConfirmImport(reviewed);
            EditorApplication.update += m_PendingConfirmation;
        }

        /// <summary>
        /// 仅提交与此次明确确认相同的预览；写入失败须重新比较。
        /// </summary>
        private void ConfirmImport(MaterialImportPlan reviewed)
        {
            if (this == null || m_Plan != reviewed) return;
            EditorApplication.update -= m_PendingConfirmation;
            m_PendingConfirmation = null;
            m_Busy = false;
            if (m_Error != null || m_Finished) return;
            try
            {
                var master = m_Current?.Invoke();
                EditorUtil.Config.MaterialService.VerifyTarget(master, m_Receipt);
                reviewed.Confirm(master);
            }
            catch (Exception e)
            {
                m_Error = ErrorText(e);
                Repaint();
                return;
            }

            // 保存通知可能关闭窗口或更换预览，不能把上一次提交的结果写回新会话。
            if (this == null || m_Plan != reviewed) return;
            m_Finished = true;
            try
            {
                if (!HasSameTarget(reviewed.Master)) throw new InvalidOperationException("Config 绑定的目标已变化。");
                var saved = reviewed.RecompareSaved();
                ReleasePreview();
                m_Plan = saved;
                ShowPlan();
            }
            catch (Exception e)
            {
                ReleasePreview();
                m_Error = "配置已保存，但未能刷新对比结果。请重新获取物料核对。\n" + ErrorText(e);
            }
            Repaint();
        }

        /// <summary>
        /// 展示可操作的错误，避免把 JSON 解析片段或附件正文写入日志。
        /// </summary>
        private static string ErrorText(Exception e)
        {
            if ((e is TypeInitializationException || e is EditorUtil.Config.DesignTimeEditing.DesignTimeSaveException) && e.InnerException != null)
                return ErrorText(e.InnerException);
            if (e is AggregateException) return "附件未能全部恢复，请重新比较并核对项目中的附件文件。";
            if (e is System.Text.DecoderFallbackException) return "无法读取文本，请检查配置附件的 UTF-8 编码。";
            if (e is InvalidOperationException || e is InvalidDataException || e is FormatException) return e.Message;
            if (e is IOException || e is UnauthorizedAccessException) return "无法读取或写入项目配置或附件，请检查路径、占用状态和权限后重新比较。";
            return "本次比较或保存未完成，请核对项目配置后重新获取物料。";
        }

        /// <summary>
        /// 选择一个有差异的模块，只切换右侧的阅读位置，不影响确认导入的范围。
        /// </summary>
        internal void SelectModule(MaterialImportModule module)
        {
            if (module == null || !ChangedModules.Contains(module)) return;
            SelectedModule = module;
            m_DetailScroll = Vector2.zero;
            m_ShowMatches = module.Matches.Length <= 6;
            m_Expanded.Clear();
            m_TextScroll.Clear();
        }

        /// <summary>
        /// 显示当前发布信息与目标，按模块浏览比较结果，底栏统一确认本次全部变更。
        /// </summary>
        private void OnGUI()
        {
            if (Event.current.type == EventType.KeyDown && Event.current.keyCode == KeyCode.Escape)
            { Event.current.Use(); Close(); return; }
            EnsureStyles();
            GUILayout.Space(6);
            GUILayout.Label("运营物料导入对比", m_Title);
            EditorUtil.Draw.Line();
            using (new EditorGUILayout.VerticalScope(EditorStyles.inspectorDefaultMargins))
            {
                DrawSources();
                var master = m_Current?.Invoke();
                EditorGUILayout.LabelField("目标 ConfigMaster", m_Plan?.TargetPath ?? (master != null ? AssetDatabase.GetAssetPath(master) : "—"));
                if (!string.IsNullOrEmpty(m_Error)) EditorGUILayout.HelpBox(m_Error, m_Finished ? MessageType.Warning : MessageType.Error);
                if (m_Busy && m_Plan == null) GUILayout.Label(m_Request == null ? "正在准备物料…" : "正在读取项目后台…", EditorStyles.miniLabel);
                if (m_Current == null) EditorGUILayout.HelpBox("请在 Config 窗口重新点击「从运营物料导入」。", MessageType.Info);
                if (m_Plan != null)
                {
                    if (m_Finished)
                    {
                        if (m_Plan.HasChanges)
                            EditorGUILayout.HelpBox("配置已保存，重新核对后仍有可写差异。请核对下方内容并重新获取物料。", MessageType.Warning);
                        else GUILayout.Label("已导入并重新核对当前 ConfigMaster。", m_Equal);
                    }
                    DrawCoverage();
                    DrawSummary();
                    if (SelectedModule != null) DrawModuleBrowser();
                    else GUILayout.FlexibleSpace();
                    DrawNotices();
                }
                else GUILayout.FlexibleSpace();
            }
            if (m_Plan == null && !m_Finished) return;
            using (new EditorGUILayout.HorizontalScope(EditorStyles.toolbar))
            {
                GUILayout.FlexibleSpace();
                EditorUtil.Draw.Button(m_Finished ? "关闭" : "取消", false, Close, GUILayout.Width(72));
                if (!m_Finished)
                    EditorUtil.Draw.DisabledGroup(m_Busy || m_Error != null || m_Plan?.HasChanges != true, () =>
                        EditorUtil.Draw.SuccessButton("确认导入可写差异", false, RequestConfirmation, GUILayout.Width(124)));
            }
        }

        /// <summary>
        /// 沿用 Config 窗口的标题与表格样式，按当前主题设置四种比较状态的颜色。
        /// </summary>
        private void EnsureStyles()
        {
            if (m_Cell != null && m_ProSkin == EditorGUIUtility.isProSkin) return;
            m_ProSkin = EditorGUIUtility.isProSkin;
            m_Cell = new GUIStyle(EditorStyles.label) { wordWrap = true, richText = false };
            m_Field = new GUIStyle(EditorStyles.boldLabel) { wordWrap = true, richText = false };
            m_Title = new GUIStyle(EditorStyles.boldLabel) { alignment = TextAnchor.MiddleCenter, fontSize = 15, fixedHeight = 25 };
            m_Equal = StatusStyle(m_Field, new Color32(139, 214, 149, 255), new Color32(20, 86, 43, 255));
            m_Added = StatusStyle(EditorStyles.boldLabel, new Color32(118, 191, 255, 255), new Color32(18, 74, 128, 255));
            m_Removed = StatusStyle(EditorStyles.boldLabel, new Color32(255, 147, 153, 255), new Color32(144, 34, 48, 255));
            m_Modified = StatusStyle(EditorStyles.boldLabel, new Color32(246, 186, 114, 255), new Color32(121, 62, 8, 255));
        }

        private GUIStyle StatusStyle(GUIStyle basis, Color32 dark, Color32 light) =>
            new GUIStyle(basis) { normal = { textColor = m_ProSkin ? dark : light } };

        /// <summary>
        /// 汇总与字段行共用状态名称和样式。
        /// </summary>
        private (string Label, GUIStyle Style) Status(MaterialImportChange change) => change switch
        {
            MaterialImportChange.Added => ("新增", m_Added),
            MaterialImportChange.Removed => ("删除", m_Removed),
            MaterialImportChange.Modified => ("修改", m_Modified),
            MaterialImportChange.Unchanged => ("一致", m_Equal),
            _ => throw new ArgumentOutOfRangeException(nameof(change))
        };

        private void DrawChangeCount(MaterialImportChange change, int count)
        {
            var (label, style) = Status(change);
            GUILayout.Label($"{label} {count}", style, GUILayout.ExpandWidth(false));
        }

        /// <summary>
        /// 每服只统计实际纳入比较的模块，分别列明其余模块的原因。
        /// </summary>
        internal static (string Count, string Uncompared) FormatCoverage(MaterialImportCoverage coverage)
        {
            var reasons = new List<string>();
            foreach (var (label, ids) in new[] { ("待确认", coverage.Pending), ("校验未通过", coverage.Blocked), ("本期不接入", coverage.Skipped) })
                if (ids.Length > 0) reasons.Add($"{label}（{string.Join("、", ids.Select(coverage.DisplayName))}）");
            string count = $"{MaterialImportPlan.ModeName(coverage.Mode)}　已比较 {coverage.Included.Length}/{coverage.Total}";
            return (count, reasons.Count == 0 ? string.Empty : "未比较　" + string.Join("　", reasons));
        }

        /// <summary>
        /// 比较范围始终可见，部分交付、没有差异和导入完成时均使用相同的两服清单。
        /// </summary>
        private void DrawCoverage()
        {
            using (new EditorGUILayout.VerticalScope(EditorStyles.helpBox))
            {
                GUILayout.Label("接入开关按服同步，适用于该服全部平台和渠道。配置字段只写入本次发布范围。", EditorStyles.wordWrappedLabel);
                GUILayout.Label("字段比较范围", EditorStyles.boldLabel);
                foreach (var (count, uncompared) in m_Coverage)
                {
                    using (new EditorGUILayout.HorizontalScope())
                    {
                        GUILayout.Label(count, EditorStyles.boldLabel, GUILayout.Width(150));
                        if (uncompared.Length > 0) GUILayout.Label(uncompared, m_Cell);
                    }
                }
            }
        }

        /// <summary>
        /// 绿色“一致”只说明实际比较过的配置项，单服交付时注明对应环境。
        /// </summary>
        private void DrawSummary()
        {
            if (m_Plan.Modules.Count == 0)
            {
                EditorGUILayout.HelpBox("本次没有可比较的配置项。", MessageType.Info);
                return;
            }
            var equal = m_Plan.Modules.Where(module => module.DifferenceCount == 0)
                .Select(module => string.IsNullOrEmpty(module.ComparedModes) ? module.Name : $"{module.Name}（{module.ComparedModes}）").ToArray();
            if (equal.Length > 0)
            {
                GUILayout.Label("已比较的配置项一致　" + string.Join("、", equal), m_Equal);
            }
        }

        /// <summary>
        /// 左栏列出有差异的模块，右栏分别展示接入状态和参与导入的配置项。
        /// </summary>
        private void DrawModuleBrowser()
        {
            GUILayout.Space(4);
            using (new EditorGUILayout.HorizontalScope(GUILayout.ExpandHeight(true)))
            {
                using (new EditorGUILayout.VerticalScope(EditorStyles.helpBox, GUILayout.Width(NavigationWidth), GUILayout.ExpandHeight(true)))
                {
                    GUILayout.Label("有差异的模块", EditorStyles.boldLabel);
                    GUILayout.Space(3);
                    using var navigation = new EditorGUILayout.ScrollViewScope(m_NavigationScroll);
                    m_NavigationScroll = navigation.scrollPosition;
                    foreach (var module in ChangedModules) DrawModuleButton(module);
                }
                GUILayout.Space(5);
                using (new EditorGUILayout.VerticalScope(GUILayout.ExpandWidth(true)))
                {
                    var module = SelectedModule;
                    using (new EditorGUILayout.HorizontalScope())
                    {
                        GUILayout.Label(module.Name, EditorStyles.boldLabel, GUILayout.ExpandWidth(false));
                        DrawChangeCount(MaterialImportChange.Added, module.AddedCount);
                        DrawChangeCount(MaterialImportChange.Removed, module.RemovedCount);
                        DrawChangeCount(MaterialImportChange.Modified, module.ModifiedCount);
                        GUILayout.FlexibleSpace();
                    }
                    using var details = new EditorGUILayout.ScrollViewScope(m_DetailScroll);
                    m_DetailScroll = details.scrollPosition;
                    string axes = module.CurrentDimensions == module.ProposedDimensions ? module.CurrentDimensions :
                        module.CurrentDimensions + "  →  " + module.ProposedDimensions;
                    GUILayout.Label("配置范围　" + axes, EditorStyles.boldLabel);
                    if (module.HasIncludedFields && !string.IsNullOrEmpty(module.ComparedModes))
                        GUILayout.Label("参与字段比较的环境　" + module.ComparedModes, EditorStyles.miniLabel);
                    using (new EditorGUILayout.HorizontalScope(EditorStyles.toolbar))
                    {
                        GUILayout.Label("当前配置", EditorStyles.boldLabel, GUILayout.Width(ColumnWidth));
                        GUILayout.Label("导入后", EditorStyles.boldLabel, GUILayout.Width(ColumnWidth));
                    }
                    foreach (var row in module.Changes) DrawRow(row);
                    DrawMatches(module);
                }
            }
        }

        /// <summary>
        /// 用整行作为导航点击目标，并高亮当前模块；数字表示该模块的差异项数。
        /// </summary>
        private void DrawModuleButton(MaterialImportModule module)
        {
            Rect line = GUILayoutUtility.GetRect(0, 26, GUILayout.ExpandWidth(true));
            bool selected = module == SelectedModule;
            if (selected && Event.current.type == EventType.Repaint)
            {
                var color = EditorGUIUtility.isProSkin ? new Color(0.18f, 0.31f, 0.41f) : new Color(0.74f, 0.85f, 0.93f);
                EditorGUI.DrawRect(line, color);
            }
            if (GUI.Button(line, GUIContent.none, GUIStyle.none) && !selected)
            {
                GUI.FocusControl(null);
                SelectModule(module);
                GUIUtility.ExitGUI();
            }
            GUI.Label(new Rect(line.x + 6, line.y, line.width - 38, line.height), module.Name, selected ? EditorStyles.boldLabel : EditorStyles.label);
            GUI.Label(new Rect(line.xMax - 34, line.y, 28, line.height), module.DifferenceCount.ToString(), EditorStyles.centeredGreyMiniLabel);
        }

        private float ColumnWidth => Mathf.Max(180f, Mathf.Floor((position.width - NavigationWidth - 74f) / 2f));

        /// <summary>
        /// 只为有变化的配置显示两列值；新增直接显示新值，长文件在行内滚动。
        /// </summary>
        private void DrawRow(MaterialImportRow row)
        {
            var (status, style) = Status(row.Change);
            using (var card = new EditorGUILayout.VerticalScope(EditorStyles.helpBox))
            {
                if (Event.current.type == EventType.Repaint)
                {
                    var rect = card.rect;
                    EditorGUI.DrawRect(new Rect(rect.x + 1, rect.y + 1, 3, rect.height - 2), style.normal.textColor);
                }
                using (new EditorGUILayout.HorizontalScope())
                {
                    GUILayout.Space(4);
                    GUILayout.Label(row.IsAdIdMembershipChange ? status + "广告 ID" : status, style, GUILayout.ExpandWidth(false));
                    GUILayout.Space(4);
                    GUILayout.Label(row.Field, m_Field, GUILayout.ExpandWidth(true));
                    if (CanExpandValues(row))
                    {
                        bool full = m_Expanded.Contains(row);
                        if (GUILayout.Button(full ? "收起原文" : "查看全文", EditorStyles.miniButton, GUILayout.Width(70)))
                        {
                            if (full) m_Expanded.Remove(row); else m_Expanded.Add(row);
                            GUIUtility.ExitGUI();
                        }
                    }
                }
                string scope = string.Join("；", row.Scopes);
                if (row.PreviousScope == null) GUILayout.Label(scope, EditorStyles.wordWrappedMiniLabel);
                else
                {
                    using (new EditorGUILayout.HorizontalScope())
                    {
                        GUILayout.Label(row.PreviousScope, EditorStyles.wordWrappedMiniLabel, GUILayout.Width(ColumnWidth));
                        GUILayout.Label(scope, EditorStyles.wordWrappedMiniLabel, GUILayout.Width(ColumnWidth));
                    }
                }
                bool compact = CanExpandValues(row) && !m_Expanded.Contains(row);
                using (new EditorGUILayout.HorizontalScope())
                {
                    DrawValue(row, false, compact);
                    DrawValue(row, true, compact);
                }
            }
        }

        /// <summary>
        /// 只在新旧均有内容且至少一侧较长时提供全文比较；范围始终直接可见。
        /// </summary>
        internal static bool CanExpandValues(MaterialImportRow row) =>
            !string.IsNullOrWhiteSpace(row.Before) && !string.IsNullOrWhiteSpace(row.After) &&
            (NeedsExpansion(row.Before) || NeedsExpansion(row.After));

        /// <summary>
        /// 显示可选中复制的字段。长原文使用限高滚动区，新增长值无需再点开详情。
        /// </summary>
        private void DrawValue(MaterialImportRow row, bool proposed, bool compact)
        {
            string value = proposed ? row.After : row.Before;
            string visible = string.IsNullOrWhiteSpace(value) ? "（未配置）" : value;
            if (compact && NeedsExpansion(visible))
            {
                int end = visible.IndexOfAny(new[] { '\r', '\n' });
                visible = visible.Substring(0, Mathf.Min(end < 0 ? visible.Length : end, 110)) + " …";
            }
            float width = ColumnWidth;
            float height = Mathf.Max(EditorGUIUtility.singleLineHeight, m_Cell.CalcHeight(new GUIContent(visible), width)) + 4;
            if (height <= 134)
            {
                EditorGUILayout.SelectableLabel(visible, m_Cell, GUILayout.Width(width), GUILayout.Height(height));
                return;
            }
            var key = (row, proposed);
            m_TextScroll.TryGetValue(key, out Vector2 position);
            using var scroll = new EditorGUILayout.ScrollViewScope(position, GUIStyle.none, GUI.skin.verticalScrollbar,
                GUILayout.Width(width), GUILayout.Height(134));
            m_TextScroll[key] = scroll.scrollPosition;
            float inner = width - 20;
            EditorGUILayout.SelectableLabel(visible, m_Cell, GUILayout.Width(inner),
                GUILayout.Height(m_Cell.CalcHeight(new GUIContent(visible), inner) + 4));
        }

        /// <summary>
        /// 短列表直接列出一致项；较多的商品或配置可按需查看字段名和范围，相同值只显示绿色状态。
        /// </summary>
        private void DrawMatches(MaterialImportModule module)
        {
            if (module.Matches.Length == 0) return;
            GUILayout.Space(4);
            using (new EditorGUILayout.HorizontalScope())
            {
                GUILayout.Label($"一致（{module.Matches.Length} 项）", m_Equal, GUILayout.ExpandWidth(true));
                if (GUILayout.Button(m_ShowMatches ? "收起" : "查看字段", EditorStyles.miniButton, GUILayout.Width(70)))
                {
                    m_ShowMatches = !m_ShowMatches;
                    GUIUtility.ExitGUI();
                }
            }
            if (!m_ShowMatches) return;
            foreach (var row in module.Matches)
            {
                using (new EditorGUILayout.HorizontalScope())
                {
                    GUILayout.Label(row.Field + "　" + string.Join("；", row.Scopes), m_Cell);
                    GUILayout.Label("一致", m_Equal, GUILayout.Width(36));
                }
            }
        }

        /// <summary>
        /// 展示全局 SDK 开关、保存回调等附加提示。
        /// </summary>
        private void DrawNotices()
        {
            if (m_Plan.Notices.Count == 0) return;
            m_ShowNotices = EditorGUILayout.Foldout(m_ShowNotices, $"其他提示（{m_Plan.Notices.Count}）", true);
            if (!m_ShowNotices) return;
            using var scroll = new EditorGUILayout.ScrollViewScope(m_NoticeScroll, GUILayout.MaxHeight(96));
            m_NoticeScroll = scroll.scrollPosition;
            foreach (var notice in m_Plan.Notices) GUILayout.Label(notice, EditorStyles.wordWrappedMiniLabel);
        }

        /// <summary>
        /// 长文本或含换行时显示原文比较或行内滚动区。
        /// </summary>
        private static bool NeedsExpansion(string value) => value != null && (value.Length > 110 || value.Contains("\r") || value.Contains("\n"));

        /// <summary>
        /// 关窗与程序集重载都取消尚未执行的回调并丢弃内存副本。
        /// </summary>
        private void OnDisable()
        {
            CancelRequest();
            ResetTokenInput();
            m_Receipt = null;
            ReleasePreview();
        }

        /// <summary>
        /// 释放预览和配置副本，避免下一次打开沿用旧比较。
        /// </summary>
        private void ReleasePreview()
        {
            EditorApplication.update -= m_PendingConfirmation;
            m_PendingConfirmation = null;
            m_NavigationScroll = m_DetailScroll = m_NoticeScroll = Vector2.zero;
            m_Expanded.Clear();
            m_TextScroll.Clear();
            SelectedModule = null;
            ChangedModules = Array.Empty<MaterialImportModule>();
            m_Coverage = Array.Empty<(string, string)>();
            m_ShowNotices = false;
            m_Plan?.Dispose();
            m_Plan = null;
        }
    }
}
