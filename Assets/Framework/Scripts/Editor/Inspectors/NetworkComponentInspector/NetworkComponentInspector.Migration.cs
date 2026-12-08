/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  NetworkComponentInspector.Migration.cs
 * author:    taoye
 * created:   2026/12/04
 * descrip:   旧指令表的只读预览、确认迁移及备份入口
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.Linq;
using NovaFramework.Runtime;
using UnityEditor;
using UnityEngine;

namespace NovaFramework.Editor
{
    internal sealed partial class NetworkComponentInspector
    {
        // 这些状态仅属于当前打开的 Inspector；折叠、翻页、预览与取消均不写入组件或工程。
        private bool m_IsMigrationCandidate;
        private NetworkCmdMigration.Plan m_MigrationPlan;
        private string m_MigrationIssue;
        private string m_MigrationBackup;
        private string m_MigrationSummary;
        private readonly List<List<string>> m_MigrationGroups = new();
        private string[] m_MigrationGroupNames;
        private bool m_MigrationExpanded;
        private int m_MigrationGroup;
        private int m_MigrationPage;
        private Vector2 m_MigrationScroll;

        /// <summary>仅在本次 Unity 会话中保留成功回执，使导出后的脚本重载仍可打开对应备份。</summary>
        private string MigrationBackupKey => "Nova.NetworkCmdMigration.Backup." + GlobalObjectId.GetGlobalObjectIdSlow(target);

        /// <summary>只在已登记旧表、预览失败或完成迁移时显示对应提示。</summary>
        private void DrawMigrationStatus()
        {
            if (m_IsMigrationCandidate)
            {
                EditorUtil.Draw.HelpBox(MessageType.Info, new[]
                {
                    "(1) 当前项目使用旧指令表，可照常编辑和导出。",
                    "(2) 选择「迁移预览」核对将移入内置表的指令、项目修改和代码引用。确认后才开始迁移，完成后可调整内置表目录。"
                }, false);
            }
            if (!string.IsNullOrEmpty(m_MigrationIssue))
                EditorUtil.Draw.HelpBox(MessageType.Warning, new[] { m_MigrationIssue }, false);
            if (!string.IsNullOrEmpty(m_MigrationBackup))
            {
                EditorUtil.Draw.HelpBox(MessageType.Info, new[] { $"迁移已完成。迁移前的备份位于 {m_MigrationBackup}" }, false);
                EditorUtil.Draw.Button("打开备份目录", false, () => EditorUtil.FileSystem.OpenFolder(m_MigrationBackup));
            }
        }

        /// <summary>仅在用户点预览时分析当前组件；一次生成分组显示内容，重绘和翻页直接读取内存。</summary>
        private void PreviewMigration()
        {
            m_MigrationIssue = null;
            m_MigrationPlan = null;
            try
            {
                var component = (NetworkComponent)target;
                m_IsMigrationCandidate = NetworkCmdMigration.IsCandidate(component);
                if (!m_IsMigrationCandidate)
                {
                    ReadBuiltinWorkbookState(component.NetworkSettings?.NetCmdSettings);
                    m_MigrationIssue = "当前组件已不再使用待迁移的旧指令表，请核对最新目录和指令单元。";
                    return;
                }
                var plan = NetworkCmdMigration.Preview(component);
                var groups = new List<string>();
                m_MigrationGroups.Clear();
                void AddGroup(string title, List<string> records)
                {
                    if (records.Count == 0) return;
                    groups.Add($"{title}（{records.Count}）");
                    m_MigrationGroups.Add(records);
                }
                AddGroup("须先处理的冲突", plan.Conflicts);
                AddGroup("代码引用与处理建议", plan.References);
                var analysis = plan.Analysis;
                if (analysis != null)
                {
                    int moved = analysis.Rows.Count(row => row.Move && !row.Dormant);
                    int dormant = analysis.Rows.Count(row => row.Move && row.Dormant);
                    int overrides = analysis.Rows.Count(row => row.Move && row.Differences.Count > 0);
                    int retained = analysis.Rows.Count(row => string.IsNullOrEmpty(row.Owner));
                    int unresolved = analysis.Rows.Count - moved - dormant - retained;
                    m_MigrationSummary = $"{moved} 条移入内置表，{dormant} 条因所属包未安装而停止导出，{retained} 条保留在普通表。共保留 {overrides} 条指令的项目改值。内置表另补充 {analysis.AddedNames.Count} 条当前已安装包的指令。";
                    if (unresolved > 0) m_MigrationSummary += $" 另有 {unresolved} 条须先处理冲突。";
                    AddGroup("旧表逐行去向", analysis.Rows.Select(row =>
                    {
                        string destination = string.IsNullOrEmpty(row.Owner) ? "保留在普通表" :
                            !row.Move ? $"须先处理冲突（{row.Owner}）" :
                            row.Dormant ? $"所属包未安装，从普通表移除并停止导出（{row.Owner}）" : $"移入内置表（{row.Owner}）";
                        string changes = row.Differences.Count == 0 ? "" : "。保留项目修改　" + string.Join("，", row.Differences);
                        return $"{row.Sheet} 第 {row.RowNumber} 行　{row.Name}　{destination}{changes}";
                    }).ToList());
                    if (dormant > 0) plan.Notices.Add("未安装包的上述旧指令将从运行时数据中移除。项目改过的字段会存入内置表末页，安装对应包并刷新、导出后恢复。");
                    AddGroup("补充的内置指令", analysis.AddedNames);
                }
                else
                {
                    m_MigrationSummary = "旧表分析未完成，请先查看检查结果。";
                }
                AddGroup("涉及的文件", plan.Files);
                AddGroup("迁移说明", plan.Notices);
                m_MigrationGroupNames = groups.ToArray();
                m_MigrationPlan = plan;
                m_MigrationExpanded = true;
                m_MigrationGroup = m_MigrationPage = 0;
                m_MigrationScroll = Vector2.zero;
            }
            catch (Exception e)
            {
                m_MigrationIssue = e.Message;
            }
            finally
            {
                Repaint();
            }
        }

        /// <summary>在指令导出区直接显示绑定本次预览的确认和取消按钮，不触发工作簿同步。</summary>
        private void DrawMigrationPreview()
        {
            var plan = m_MigrationPlan;
            EditorUtil.Draw.Label("旧指令表迁移预览", EditorStyles.boldLabel, false);
            EditorUtil.Draw.Label(m_MigrationSummary, EditorStyles.wordWrappedLabel, false);
            if (plan.Conflicts.Count > 0)
                EditorUtil.Draw.HelpBox(MessageType.Warning, new[] { $"有 {plan.Conflicts.Count} 项冲突。请按明细处理后重新预览。" }, false);
            if (plan.References.Count > 0)
                EditorUtil.Draw.Label($"检测到 {plan.References.Count} 处代码引用。请在明细中查看文件与行号，按提示核对调用。", EditorStyles.wordWrappedLabel, false);
            if (!string.IsNullOrEmpty(m_MigrationIssue))
                EditorUtil.Draw.HelpBox(MessageType.Warning, new[] { m_MigrationIssue }, false);
            if (m_MigrationGroups.Count > 0 && EditorUtil.Draw.Foldout(ref m_MigrationExpanded, "迁移明细"))
            {
                DrawMigrationRecords();
            }
            EditorUtil.Draw.Layout.Horizontal(() =>
            {
                bool blocked = plan.Conflicts.Count > 0 || plan.Analysis == null || !string.IsNullOrEmpty(m_MigrationIssue);
                EditorUtil.Draw.DisabledGroup(blocked, () => EditorUtil.Draw.SuccessButton("确认迁移", true, ConfirmMigration));
                EditorUtil.Draw.WarningButton("重新预览", true, PreviewMigration);
                EditorUtil.Draw.DangerButton("取消", false, CancelMigration);
            });
        }

        /// <summary>每页最多绘制二十项；长路径和字段差异可换行和复制，整个预览无需重新扫描工程。</summary>
        private void DrawMigrationRecords()
        {
            int group = EditorUtil.Draw.Popup("查看", m_MigrationGroup, m_MigrationGroupNames, false);
            if (group != m_MigrationGroup)
            {
                m_MigrationGroup = group;
                m_MigrationPage = 0;
                m_MigrationScroll = Vector2.zero;
            }
            var records = m_MigrationGroups[group];
            const int pageSize = 20;
            int start = m_MigrationPage * pageSize;
            int end = Mathf.Min(start + pageSize, records.Count);
            m_MigrationScroll = EditorUtil.Draw.Layout.ScrollView(m_MigrationScroll, () =>
            {
                float width = Mathf.Max(100f, EditorGUIUtility.currentViewWidth - 110f);
                for (int i = start; i < end; i++)
                {
                    string item = records[i];
                    float height = EditorStyles.wordWrappedLabel.CalcHeight(new GUIContent(item), width) + 4f;
                    EditorUtil.Draw.SelectableLabel(item, EditorStyles.wordWrappedLabel, false, GUILayout.Height(height));
                }
            }, GUILayout.Height(Mathf.Clamp((end - start) * 32f, 56f, 220f)));
            if (records.Count <= pageSize) return;
            EditorUtil.Draw.Layout.Horizontal(() =>
            {
                EditorUtil.Draw.DisabledGroup(start == 0, () => EditorUtil.Draw.Button("上一页", false, () =>
                {
                    m_MigrationPage--;
                    m_MigrationScroll = Vector2.zero;
                }));
                EditorUtil.Draw.Label($"{m_MigrationPage + 1} / {(records.Count + pageSize - 1) / pageSize}", false);
                EditorUtil.Draw.DisabledGroup(end == records.Count, () => EditorUtil.Draw.Button("下一页", false, () =>
                {
                    m_MigrationPage++;
                    m_MigrationScroll = Vector2.zero;
                }));
            });
        }

        /// <summary>只提交用户看到的计划；失败后保留原清单，重新预览后方可再次提交。</summary>
        private void ConfirmMigration()
        {
            if (m_MigrationPlan?.Analysis == null || m_MigrationPlan.Conflicts.Count > 0 || !string.IsNullOrEmpty(m_MigrationIssue)) return;
            try
            {
                var component = (NetworkComponent)target;
                m_MigrationBackup = NetworkCmdMigration.Apply(component, m_MigrationPlan);
                SessionState.SetString(MigrationBackupKey, m_MigrationBackup);
                CancelMigration();
                serializedObject.Update();
                ReadBuiltinWorkbookState(component.NetworkSettings?.NetCmdSettings);
                Log.Info(LogTag.Editor, "旧指令表迁移已完成。备份位于 {0}", m_MigrationBackup);
            }
            catch (Exception e)
            {
                m_MigrationIssue = e.Message;
            }
            Repaint();
        }

        /// <summary>取消时只释放当前面板持有的预览，不修改工作簿、导出单元或组件。</summary>
        private void CancelMigration()
        {
            m_MigrationPlan = null;
            m_MigrationIssue = null;
            m_MigrationGroups.Clear();
            m_MigrationGroupNames = null;
            Repaint();
        }
    }
}
