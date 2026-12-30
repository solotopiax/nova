/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  NetworkComponentInspector.Methods.cs
 * author:    taoye
 * created:   2026/3/9
 * descrip:   Network组件编辑器面板定制 —— 私有方法
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.IO;
using IOPath = System.IO.Path;
using System.Linq;
using NovaFramework.Runtime;
using UnityEditor;
using UnityEngine;

namespace NovaFramework.Editor
{
    internal sealed partial class NetworkComponentInspector : BaseComponentInspector
    {
        /// <summary>
        /// 绘制三个管理器实现类类型选择器，及说明 HelpBox 与分隔线。
        /// </summary>
        private void DrawManagerSelectors()
        {
            EditorUtil.Draw.TypesSelector("Network 管理器", m_NetworkManagerTypeNames, m_CurNetworkManagerTypeName, true, null, GUILayout.Width(175));
            EditorUtil.Draw.TypesSelector("HTTP 管理器", m_HttpManagerTypeNames, m_CurHttpManagerTypeName, true, null, GUILayout.Width(175));
            EditorUtil.Draw.TypesSelector("WebSocket 管理器", m_WebSocketManagerTypeNames, m_CurWebSocketManagerTypeName, true, null, GUILayout.Width(175));
            EditorUtil.Draw.HelpBox(MessageType.Info, new[]
            {
                "(1)实现 INetworkManager 接口的自定义类型将出现在 Network 管理器列表",
                "(2)实现 IHttpManager 接口的自定义类型将出现在 HTTP 管理器列表",
                "(3)实现 IWebSocketManager 接口的自定义类型将出现在 WebSocket 管理器列表"
            });
            EditorUtil.Draw.Line();
        }

        /// <summary>
        /// 绘制 Network 表格数据格式，并同步 HostKey 与 NetCmd 的标准数据文件后缀。
        /// </summary>
        private void DrawDataFormat()
        {
            EditorUtil.Luban.DrawDataFormat(
                m_DataFormat,
                "表格数据导出格式：",
                "HostKey 和 NetCmd",
                m_HostKeyUnitsSettings,
                m_NetCmdUnitsSettings);
            EditorUtil.Draw.Line();
        }

        /// <summary>
        /// 获取当前 Network 表格数据格式；字段未绑定时回退到 JSON。
        /// </summary>
        /// <returns>当前选择的数据格式。</returns>
        private LubanDataFormat GetDataFormat()
        {
            return m_DataFormat == null
                ? LubanDataFormat.Json
                : (LubanDataFormat)m_DataFormat.enumValueIndex;
        }

        /// <summary>
        /// 绘制域名表导出区域，提示区域匹配、备用地址顺序及通用行的兼容用途。
        /// </summary>
        private void DrawHostKeyExport()
        {
            if (m_HostKeySourceDirPath == null)
            {
                return;
            }

            if (m_HostKeyUnitsSettings == null)
            {
                return;
            }

            if (!EditorUtil.Draw.Foldout("域名表格导出", "NetworkHostKeyExport", true))
            {
                EditorUtil.Draw.Line();
                return;
            }

            EditorUtil.Draw.IncreaseIndentLevel();
            string dirPath = m_HostKeySourceDirPath.stringValue;
            DrawTemplatePathHintReadOnly(c_HostKeyTemplateFileName, "模板文件位置：", dirPath, 102);
            EditorUtil.Draw.HelpBox(MessageType.Info, new[]
            {
                "区域类型必填。保留 Default 通用行供旧版和未匹配的国家使用。同名专用行可填 RU 或 RU, KZ。",
                "多个国家码或备用地址用英文逗号分隔，逗号后可加空格。命中专用行后，只按该行顺序尝试主备地址。"
            });

            DrawSourceDirRow(m_HostKeySourceDirPath, "表格目录位置：", "选择域名表目录位置");
            if (!string.IsNullOrEmpty(dirPath) && Util.SysIO.Directory.Exists(dirPath))
            {
                if (!m_IsHostKeyLubanConfigExists)
                {
                    EditorUtil.Draw.HelpBox(MessageType.Info, new[] { "Luban 配置目录 (_configs/) 尚未初始化，首次导出时将自动创建。" });
                }

                DrawNetworkSourceFilesListWithFolders(dirPath, m_HostKeyUnitsSettings, m_HostKeyFolderFoldoutState, "HostKeySettings");
                EditorUtil.Draw.Button("导出所有域名表数据和类型", true, () =>
                {
                    DoExportAllDataAndTypes(m_HostKeyUnitsSettings, "HostKeySettings");
                });
            }

            EditorUtil.Draw.DecreaseIndentLevel();
            EditorUtil.Draw.Line();
        }

        /// <summary>
        /// 绘制指令表（NetCmd）导出区域：模板提示、表格目录、文件树、全局导出按钮。
        /// </summary>
        private void DrawNetCmdExport()
        {
            if (m_NetCmdSourceDirPath == null)
            {
                return;
            }

            if (m_NetCmdUnitsSettings == null || m_BuiltinSourceDirPath == null)
            {
                return;
            }

            if (!EditorUtil.Draw.Foldout("指令表格导出", NetworkCmdMigrationPrompt.FoldoutKey, true))
            {
                m_NetCmdExpanded = false;
                EditorUtil.Draw.Line();
                return;
            }

            if (!m_NetCmdExpanded)
            {
                m_NetCmdExpanded = true;
                QueueBuiltinRefresh();
            }

            EditorUtil.Draw.IncreaseIndentLevel();
            if (m_MigrationPlan != null)
            {
                DrawMigrationPreview();
                EditorUtil.Draw.DecreaseIndentLevel();
                EditorUtil.Draw.Line();
                return;
            }
            string dirPath = m_NetCmdSourceDirPath.stringValue;
            const float labelWidth = 135f;
            DrawTemplatePathHintReadOnly(c_NetCmdTemplateFileName, "模板文件位置：", dirPath, labelWidth);

            DrawSourceDirRow(m_NetCmdSourceDirPath, "表格目录位置：", "选择指令表目录位置", labelWidth,
                () => OnNetCmdDirectoryChanged(dirPath));
            DrawBuiltinWorkbook(labelWidth);
            DrawMigrationStatus();
            if (!string.IsNullOrEmpty(dirPath) && Util.SysIO.Directory.Exists(dirPath))
            {
                if (!m_IsNetCmdLubanConfigExists)
                {
                    EditorUtil.Draw.HelpBox(MessageType.Info, new[] { "Luban 配置目录 (_configs/) 尚未初始化，首次导出时将自动创建。" });
                }

                DrawNetworkSourceFilesListWithFolders(dirPath, m_NetCmdUnitsSettings, m_NetCmdFolderFoldoutState, "NetCmdSettings");
                EditorUtil.Draw.Button("导出所有指令表数据和类型", true, () =>
                {
                    DoExportAllDataAndTypes(m_NetCmdUnitsSettings, "NetCmdSettings");
                });
            }

            EditorUtil.Draw.DecreaseIndentLevel();
            EditorUtil.Draw.Line();
        }

        /// <summary>
        /// 绘制表格目录位置行（可编辑 + 选择 / 打开文件夹按钮）。
        /// </summary>
        /// <param name="sourceDirPath">数据源目录路径属性。</param>
        /// <param name="label">行首标签文本。</param>
        /// <param name="dialogTitle">选择对话框标题。</param>
        /// <param name="labelWidth">标签宽度，同一区域的路径首列保持对齐。</param>
        /// <param name="onChanged">成功切换目录后同步依赖该目录的表格入口。</param>
        private void DrawSourceDirRow(SerializedProperty sourceDirPath, string label, string dialogTitle,
            float labelWidth = c_LabelWidth, Action onChanged = null)
        {
            if (sourceDirPath == null) return;

            EditorUtil.Draw.Layout.Horizontal(() =>
            {
                EditorUtil.Draw.Label(label, false, GUILayout.Width(labelWidth));
                EditorUtil.Draw.TextField(sourceDirPath, true, onChanged);
                EditorUtil.Draw.Button("选择", true, () => EditorUtil.Draw.Panel.SelectFolderDelay(dialogTitle, "", "", sourceDirPath, onComplete: () =>
                {
                    onChanged?.Invoke();
                    EditorUtil.FileSystem.RefreshDelayed();
                }), GUILayout.Width(EditorUtil.Draw.SourceFileTree.c_ButtonWidthSmall));
                EditorUtil.Draw.Button("打开文件夹", false, () => EditorUtil.FileSystem.OpenFolder(sourceDirPath.stringValue), GUILayout.Width(EditorUtil.Draw.SourceFileTree.c_ButtonWidthLarge));
            });
        }

        /// <summary>绘制内置模板及工作簿目录；数据、类型与资源地址统一在下方文件树编辑。</summary>
        private void DrawBuiltinWorkbook(float labelWidth)
        {
            bool hasSource = !string.IsNullOrWhiteSpace(m_NetCmdSourceDirPath.stringValue);
            string directory = string.IsNullOrWhiteSpace(m_BuiltinSourceDirPath.stringValue)
                ? m_NetCmdSourceDirPath.stringValue : m_BuiltinSourceDirPath.stringValue;
            DrawTemplatePathRow(EditorUtil.FileSystem.GetProjectRelativePath(m_BuiltinTemplatePath), "内置模板文件位置：", labelWidth,
                m_IsMigrationCandidate ? "迁移预览" : m_BuiltinWorkbookExists ? "刷新" : "创建",
                !hasSource, () => RefreshBuiltinWorkbook(create: true),
                () => EditorUtil.FileSystem.OpenFolder(IOPath.GetDirectoryName(m_BuiltinTemplatePath)), highlightAction: m_IsMigrationCandidate);
            EditorUtil.Draw.Layout.Horizontal(() =>
            {
                EditorUtil.Draw.Label("内置表格目录位置：", false, GUILayout.Width(labelWidth));
                EditorUtil.Draw.DisabledGroup(!hasSource || m_IsMigrationCandidate, () =>
                {
                    string edited = EditorUtil.Draw.DelayedTextField(directory ?? "", true, GUILayout.ExpandWidth(true));
                    if (edited != (directory ?? "")) ChangeBuiltinDirectory(edited);
                });
                EditorUtil.Draw.DisabledGroup(!hasSource || m_IsMigrationCandidate, () => EditorUtil.Draw.Button("选择", true,
                    SelectBuiltinDirectory, GUILayout.Width(EditorUtil.Draw.SourceFileTree.c_ButtonWidthSmall)));
                EditorUtil.Draw.DisabledGroup(string.IsNullOrEmpty(directory), () => EditorUtil.Draw.Button("打开文件夹", false,
                    () => EditorUtil.FileSystem.OpenFolder(directory), GUILayout.Width(EditorUtil.Draw.SourceFileTree.c_ButtonWidthLarge)));
            });
            if (!string.IsNullOrEmpty(m_BuiltinWorkbookError))
            {
                EditorUtil.Draw.HelpBox(MessageType.Warning, new[] { m_BuiltinWorkbookError }, false);
            }
        }

        /// <summary>指令表目录改变时保留原内置表的位置，以便继续读取已有项目覆盖。</summary>
        private void OnNetCmdDirectoryChanged(string previousDir)
        {
            if (m_NetCmdSourceDirPath.stringValue == previousDir) return;
            if (string.IsNullOrWhiteSpace(m_BuiltinSourceDirPath.stringValue) &&
                !string.IsNullOrWhiteSpace(previousDir) && File.Exists(IOPath.Combine(previousDir, NetworkBuiltinLocation.FileName)))
            {
                m_BuiltinSourceDirPath.stringValue = previousDir;
                serializedObject.ApplyModifiedProperties();
            }
            QueueBuiltinRefresh();
        }

        /// <summary>Unity 完成包注册后重新收集已安装包，避免在重绘期间持续扫描。</summary>
        private void OnRegisteredPackages(UnityEditor.PackageManager.PackageRegistrationEventArgs changes)
        {
            QueueBuiltinRefresh();
        }

        /// <summary>回到编辑态时补做播放期间跳过的内置表刷新，兼容禁用域重载的项目。</summary>
        private void OnBuiltinPlayModeChanged(PlayModeStateChange state)
        {
            if (state == PlayModeStateChange.EnteredEditMode) QueueBuiltinRefresh();
        }

        /// <summary>合并 Inspector 首次进入、重新展开及包变更产生的重复刷新。</summary>
        private void QueueBuiltinRefresh()
        {
            if (m_BuiltinRefreshQueued) return;
            m_BuiltinRefreshQueued = true;
            EditorApplication.delayCall += RefreshEnabledBuiltin;
        }

        /// <summary>刷新已启用的内置表，保留旧单表项目原有的工作方式。</summary>
        private void RefreshEnabledBuiltin()
        {
            m_BuiltinRefreshQueued = false;
            if (this == null || target == null || m_MigrationPlan != null || EditorApplication.isPlayingOrWillChangePlaymode) return;
            RefreshBuiltinWorkbook();
        }

        /// <summary>按现有项目设置登记真正的内置指令单元；仅在字段有实质变化时记录 Prefab 或场景修改。</summary>
        private void RegisterBuiltinUnit()
        {
            serializedObject.ApplyModifiedProperties();
            var settings = ((NetworkComponent)target).NetworkSettings?.NetCmdSettings;
            if (NetworkBuiltinLocation.EnsureUnit(settings))
            {
                PrefabUtility.RecordPrefabInstancePropertyModifications(target);
                EditorUtility.SetDirty(target);
                var scene = ((NetworkComponent)target).gameObject.scene;
                if (scene.IsValid()) UnityEditor.SceneManagement.EditorSceneManager.MarkSceneDirty(scene);
                serializedObject.Update();
            }
            m_BuiltinUnitReady = true;
        }

        /// <summary>只读取得本次 Inspector 展示的模板和工作簿状态，首次绘制无需等待延迟组装。</summary>
        private string ReadBuiltinWorkbookState(NetCmdSettings settings)
        {
            m_BuiltinWorkbookExists = false;
            m_BuiltinUnitReady = false;
            m_BuiltinWorkbookPath = null;
            m_BuiltinWorkbookError = null;
            try
            {
                m_BuiltinTemplatePath = NetworkBuiltinWorkbook.TemplatePath;
                m_BuiltinWorkbookPath = NetworkBuiltinLocation.GetWorkbookPath(settings);
                m_BuiltinWorkbookExists = File.Exists(m_BuiltinWorkbookPath);
                m_IsMigrationCandidate = NetworkCmdMigration.IsCandidate((NetworkComponent)target);
                return m_BuiltinWorkbookPath;
            }
            catch (Exception e)
            {
                m_BuiltinWorkbookError = e.Message;
                return null;
            }
        }

        /// <summary>在打开或刷新前重组工作簿，发生占用或配置冲突时在面板中显示原因。</summary>
        /// <param name="create">用户明确使用创建或刷新按钮，允许首次生成。</param>
        /// <param name="open">重组成功后用系统关联的表格程序打开。</param>
        private void RefreshBuiltinWorkbook(bool create = false, bool open = false)
        {
            try
            {
                var settings = ((NetworkComponent)target).NetworkSettings?.NetCmdSettings;
                string path = ReadBuiltinWorkbookState(settings);
                if (m_MigrationPlan != null) return;
                if (m_IsMigrationCandidate)
                {
                    if (create || open) PreviewMigration();
                    return;
                }
                if (string.IsNullOrEmpty(path) || (!create && !NetworkBuiltinLocation.IsEnabled(settings))) return;
                if (!m_BuiltinWorkbookExists && create && string.IsNullOrWhiteSpace(settings.BuiltinSourceDirPath))
                {
                    // 从空配置主动创建也遵循显式目录规则，避免在 _temp 或包缓存中生成工作簿。
                    path = NetworkBuiltinLocation.GetWorkbookPath(new NetCmdSettings
                    {
                        SourceDirPath = settings.SourceDirPath, BuiltinSourceDirPath = settings.SourceDirPath
                    });
                }
                bool changed = NetworkBuiltinWorkbook.Ensure(path);
                m_BuiltinWorkbookExists = true;
                RegisterBuiltinUnit();
                if (changed && EditorUtil.FileSystem.TryGetProjectAssetPath(path, out string assetPath))
                {
                    AssetDatabase.ImportAsset(assetPath);
                }
                if (open) EditorUtil.FileSystem.OpenFile(path);
            }
            catch (Exception e)
            {
                m_BuiltinWorkbookError = e.Message;
            }
            finally
            {
                Repaint();
            }
        }

        /// <summary>先核对新目录，再把已有内置表连同 Unity 引用和项目覆盖迁移过去；冲突时保留原配置。</summary>
        private void SelectBuiltinDirectory()
        {
            var settings = ((NetworkComponent)target).NetworkSettings?.NetCmdSettings;
            if (settings == null) return;
            string selected = EditorUtil.Draw.Panel.SelectFolder("选择内置指令表目录",
                string.IsNullOrWhiteSpace(settings.BuiltinSourceDirPath) ? settings.SourceDirPath : settings.BuiltinSourceDirPath);
            if (string.IsNullOrEmpty(selected)) return;
            ChangeBuiltinDirectory(selected);
        }

        /// <summary>目录输入确认或选择后迁移内置表；清空显式路径恢复跟随普通指令表目录。</summary>
        private void ChangeBuiltinDirectory(string selected)
        {
            var settings = ((NetworkComponent)target).NetworkSettings?.NetCmdSettings;
            if (settings == null) return;
            try
            {
                if (m_MigrationPlan != null) return;
                if (NetworkCmdMigration.IsCandidate((NetworkComponent)target))
                {
                    m_IsMigrationCandidate = true;
                    PreviewMigration();
                    return;
                }
                string directory = string.IsNullOrWhiteSpace(selected) ? settings.SourceDirPath : selected.Trim();
                var proposed = new NetCmdSettings { SourceDirPath = settings.SourceDirPath, BuiltinSourceDirPath = directory };
                string newPath = NetworkBuiltinLocation.GetWorkbookPath(proposed);
                if (!Directory.Exists(IOPath.GetDirectoryName(newPath)))
                    throw new DirectoryNotFoundException("请先创建目标文件夹，再选择内置指令表目录。");
                string oldDirectory = string.IsNullOrWhiteSpace(settings.BuiltinSourceDirPath)
                    ? settings.SourceDirPath : settings.BuiltinSourceDirPath;
                string oldPath = IOPath.Combine(oldDirectory, NetworkBuiltinLocation.FileName);
                if (File.Exists(oldPath) && !string.Equals(IOPath.GetFullPath(oldPath), newPath, StringComparison.Ordinal))
                {
                    if (File.Exists(newPath) || File.Exists(newPath + ".meta"))
                        throw new IOException("目标目录已有同名内置表或资产标识。请选择空目录，以保留现有工作簿里的项目修改。");
                    if (!EditorUtil.FileSystem.TryGetProjectAssetPath(oldPath, out string sourceAsset) ||
                        !EditorUtil.FileSystem.TryGetProjectAssetPath(newPath, out string targetAsset))
                        throw new IOException("请将原内置表和它的 .meta 一同移入项目 Assets 目录后再选择位置。");
                    NetworkBuiltinWorkbook.Ensure(oldPath);
                    AssetDatabase.ImportAsset(sourceAsset);
                    string error = AssetDatabase.MoveAsset(sourceAsset, targetAsset);
                    if (!string.IsNullOrEmpty(error)) throw new IOException(error);
                }
                else
                {
                    if (NetworkBuiltinWorkbook.Ensure(newPath) && EditorUtil.FileSystem.TryGetProjectAssetPath(newPath, out string assetPath))
                    {
                        AssetDatabase.ImportAsset(assetPath);
                    }
                }
                m_BuiltinSourceDirPath.stringValue = string.IsNullOrWhiteSpace(selected) ? "" : EditorUtil.FileSystem.GetProjectRelativePath(directory);
                // 工作簿移动不进入 Unity Undo，目录记录与磁盘迁移在同一操作内提交。
                serializedObject.ApplyModifiedPropertiesWithoutUndo();
                m_BuiltinWorkbookExists = true;
                m_BuiltinWorkbookPath = newPath;
                RegisterBuiltinUnit();
                m_BuiltinWorkbookError = null;
            }
            catch (Exception e)
            {
                m_BuiltinWorkbookError = e.Message;
            }
        }

        /// <summary>
        /// Network 专用的文件树绘制：过滤 _configs/ 和 _temp/ 子目录，通过闭包捕获 settingsPropertyName 上下文。
        /// </summary>
        /// <param name="directoryPath">数据源目录完整路径。</param>
        /// <param name="unitsSettingsProp">单元设置列表属性。</param>
        /// <param name="foldoutState">目录树折叠状态字典。</param>
        /// <param name="settingsPropertyName">Settings 内属性名称。</param>
        private void DrawNetworkSourceFilesListWithFolders(string directoryPath, SerializedProperty unitsSettingsProp, Dictionary<string, bool> foldoutState, string settingsPropertyName)
        {
            string rootPathNorm = directoryPath.TrimEnd('/', '\\');
            string configsDirPrefix = (rootPathNorm + "/_configs/").Replace('\\', '/');
            string tempDirPrefix = (rootPathNorm + "/_temp/").Replace('\\', '/');

            bool isCmd = settingsPropertyName == "NetCmdSettings";
            string[] files = EditorUtil.FileSystem.GetFiles(directoryPath, EditorUtil.Excel.c_SearchPattern, EditorUtil.Excel.c_ExcludePrefix) ?? Array.Empty<string>();
            var sourceFiles = files.Where(file =>
            {
                string norm = file.Replace('\\', '/');
                return !norm.StartsWith(configsDirPrefix) && !norm.StartsWith(tempDirPrefix) &&
                       (!isCmd || !NetworkBuiltinLocation.IsReserved(norm));
            }).ToList();
            var settings = ((NetworkComponent)target).NetworkSettings?.NetCmdSettings;
            if (isCmd && settings != null &&
                (m_BuiltinWorkbookExists || !string.IsNullOrWhiteSpace(settings.BuiltinSourceDirPath) ||
                 settings.NetCmdUnits?.Any(unit => NetworkBuiltinLocation.IsReserved(unit?.SourcePath)) == true))
            {
                try
                {
                    // 数组末尾若恰是内置表，Unity 新增行会复制其导出路径和资源地址；先为普通新文件分配干净的单元。
                    var known = new HashSet<string>((settings.NetCmdUnits ?? new List<NetCmdUnitSetting>())
                        .Where(unit => unit != null).Select(unit => unit.SourcePath), StringComparer.Ordinal);
                    bool added = false;
                    foreach (string file in sourceFiles)
                    {
                        string key = Util.SysIO.Path.GetRelativePath(rootPathNorm, file);
                        if (!known.Add(key)) continue;
                        int index = unitsSettingsProp.arraySize++;
                        unitsSettingsProp.GetArrayElementAtIndex(index).boxedValue = new NetCmdUnitSetting { SourcePath = key };
                        added = true;
                    }
                    if (added || !m_BuiltinUnitReady) RegisterBuiltinUnit();
                    // 单元标识恒定。行内的打开、文件夹使用实际物理路径；孤儿清理与导出按逻辑标识定位。
                    sourceFiles.Add(IOPath.Combine(directoryPath, NetworkBuiltinLocation.FileName));
                }
                catch (Exception e)
                {
                    m_BuiltinWorkbookError = e.Message;
                    return;
                }
            }
            EditorUtil.Draw.SourceFileTree.DrawSourceFileTree(directoryPath, sourceFiles.ToArray(), unitsSettingsProp, foldoutState,
                (filePath, capturedRelativePath, seq, indentSpace, savedIndent, detailProp, sourceUnitsSettingsProperty) =>
            {
                DrawNetworkSourceFileRow(filePath, capturedRelativePath, seq, indentSpace, savedIndent, detailProp, sourceUnitsSettingsProperty, settingsPropertyName);
            });
        }

        /// <summary>
        /// 绘制单个数据源文件的所有行：文件名行、数据导出行、类型导出行、Asset 地址行。
        /// 通过闭包捕获 Network 多套导出上下文（表格所属的配置与单元路径）。
        /// </summary>
        /// <param name="filePath">文件完整路径。</param>
        /// <param name="capturedRelativePath">文件相对路径。</param>
        /// <param name="seq">序号。</param>
        /// <param name="indentSpace">缩进像素。</param>
        /// <param name="savedIndent">保存的缩进级别。</param>
        /// <param name="detailProp">当前文件的单元设置属性。</param>
        /// <param name="sourceUnitsSettingsProperty">全部单元设置列表属性。</param>
        /// <param name="settingsPropertyName">Settings 内属性名称。</param>
        private void DrawNetworkSourceFileRow(string filePath, string capturedRelativePath, int seq, float indentSpace, int savedIndent, SerializedProperty detailProp, SerializedProperty sourceUnitsSettingsProperty, string settingsPropertyName)
        {
            if (settingsPropertyName == "NetCmdSettings" && NetworkBuiltinLocation.IsReserved(capturedRelativePath))
            {
                filePath = m_BuiltinWorkbookPath ?? filePath;
                EditorUtil.Draw.SourceFileTree.DrawDefaultFileNameRow(filePath, seq, indentSpace, savedIndent, () => RefreshBuiltinWorkbook(open: true));
            }
            else
            {
                EditorUtil.Draw.SourceFileTree.DrawDefaultFileNameRow(filePath, seq, indentSpace, savedIndent);
            }
            EditorUtil.Draw.SourceFileTree.DrawDataExportRow(filePath, capturedRelativePath, indentSpace, savedIndent, detailProp, sourceUnitsSettingsProperty, (fp, dep, dp) => DoExportDataForFile(capturedRelativePath, dep, settingsPropertyName));
            EditorUtil.Draw.SourceFileTree.DrawClassExportRow(filePath, capturedRelativePath, indentSpace, savedIndent, detailProp, sourceUnitsSettingsProperty, (fp, cep, dp) => DoExportClassForFile(capturedRelativePath, cep, settingsPropertyName));
            EditorUtil.Draw.SourceFileTree.DrawAssetLocationRow(detailProp, indentSpace, savedIndent);
        }

        /// <summary>
        /// 对单个数据源文件执行数据导出：定位 Network 单元后交给统一暂存发布编排。
        /// </summary>
        /// <param name="relativePath">列表中该导出单元的逻辑源路径。</param>
        /// <param name="dataExportPath">导出数据的目标路径。</param>
        /// <param name="settingsPropertyName">Settings 内属性名称。</param>
        private void DoExportDataForFile(string relativePath, string dataExportPath, string settingsPropertyName)
        {
            if (string.IsNullOrEmpty(dataExportPath))
            {
                return;
            }

            IDataTableSettings settings = GetDataTableSettings(settingsPropertyName);
            if (settings == null)
            {
                return;
            }

            if (settings is HostKeySettings hostKeySettings)
            {
                HostKeyUnitSetting unitSetting = hostKeySettings.HostKeyUnits.Find(unit => unit.SourcePath == relativePath);
                if (unitSetting == null)
                {
                    Log.Error(LogTag.Editor, "未找到文件 {0} 对应的 UnitSetting。", relativePath);
                    return;
                }
                EditorUtil.NovaIssues.RunManualExport("network", "hostkey-data", () => NetworkExporter.ExportHostKeys(
                    hostKeySettings, NetworkExporter.ExportMode.Data, GetDataFormat(), unitSetting));
                return;
            }

            if (settings is NetCmdSettings netCmdSettings)
            {
                NetCmdUnitSetting unitSetting = netCmdSettings.NetCmdUnits.Find(unit => unit.SourcePath == relativePath);
                if (unitSetting == null)
                {
                    Log.Error(LogTag.Editor, "未找到文件 {0} 对应的 UnitSetting。", relativePath);
                    return;
                }
                EditorUtil.NovaIssues.RunManualExport("network", "netcmd-data", () => NetworkExporter.ExportNetCmds(
                    netCmdSettings, NetworkExporter.ExportMode.Data, GetDataFormat(), unitSetting));
            }
        }

        /// <summary>
        /// 对单个数据源文件执行类型导出：定位 Network 单元后交给统一暂存发布编排。
        /// </summary>
        /// <param name="relativePath">列表中该导出单元的逻辑源路径。</param>
        /// <param name="classExportPath">类型导出目标目录。</param>
        /// <param name="settingsPropertyName">Settings 内属性名称。</param>
        private void DoExportClassForFile(string relativePath, string classExportPath, string settingsPropertyName)
        {
            if (string.IsNullOrEmpty(classExportPath))
            {
                return;
            }

            IDataTableSettings settings = GetDataTableSettings(settingsPropertyName);
            if (settings == null)
            {
                return;
            }

            if (settings is HostKeySettings hostKeySettings)
            {
                HostKeyUnitSetting unitSetting = hostKeySettings.HostKeyUnits.Find(unit => unit.SourcePath == relativePath);
                if (unitSetting == null)
                {
                    Log.Error(LogTag.Editor, "未找到文件 {0} 对应的 UnitSetting。", relativePath);
                    return;
                }
                EditorUtil.NovaIssues.RunManualExport("network", "hostkey-code", () => NetworkExporter.ExportHostKeys(
                    hostKeySettings, NetworkExporter.ExportMode.Code, GetDataFormat(), unitSetting));
                return;
            }

            if (settings is NetCmdSettings netCmdSettings)
            {
                NetCmdUnitSetting unitSetting = netCmdSettings.NetCmdUnits.Find(unit => unit.SourcePath == relativePath);
                if (unitSetting == null)
                {
                    Log.Error(LogTag.Editor, "未找到文件 {0} 对应的 UnitSetting。", relativePath);
                    return;
                }
                EditorUtil.NovaIssues.RunManualExport("network", "netcmd-code", () => NetworkExporter.ExportNetCmds(
                    netCmdSettings, NetworkExporter.ExportMode.Code, GetDataFormat(), unitSetting));
            }
        }

        /// <summary>
        /// 导出所有已配置的数据源文件：清理旧导出目录、委托 EditorUtil.Network 执行 Luban 全量导出、更新 Inspector 配置存在状态。
        /// </summary>
        /// <param name="unitsSettingsProp">单元设置列表属性（用于 null 守卫和 ApplyModifiedProperties 前检查）。</param>
        /// <param name="settingsPropertyName">Settings 内属性名称（"HostKeySettings" 或 "NetCmdSettings"）。</param>
        private void DoExportAllDataAndTypes(SerializedProperty unitsSettingsProp, string settingsPropertyName)
        {
            if (unitsSettingsProp == null)
            {
                return;
            }

            serializedObject.ApplyModifiedProperties();

            NetworkComponent networkComponent = (NetworkComponent)target;
            NetworkSettings ns = networkComponent.NetworkSettings;
            if (ns == null)
            {
                return;
            }

            bool success = false;
            if (settingsPropertyName == "HostKeySettings")
            {
                success = EditorUtil.NovaIssues.RunManualExport("network", "hostkey-all", () =>
                    EditorUtil.Network.HostKeyExporter.ExportHostKeyAll(ns.HostKeySettings, ns.DataFormat));
                if (success)
                {
                    m_IsHostKeyLubanConfigExists = true;
                }
            }
            else if (settingsPropertyName == "NetCmdSettings")
            {
                success = EditorUtil.NovaIssues.RunManualExport("network", "netcmd-all", () =>
                    EditorUtil.Network.NetCmdExporter.ExportNetCmdAll(ns.NetCmdSettings, ns.DataFormat));
                if (success)
                {
                    m_IsNetCmdLubanConfigExists = true;
                }
            }
        }

        /// <summary>
        /// 通过反射获取 IDataTableSettings 实例。
        /// </summary>
        /// <param name="settingsPropertyName">Settings 内属性名称（"HostKeySettings" 或 "NetCmdSettings"）。</param>
        /// <returns>IDataTableSettings 实例，无法获取时返回 null。</returns>
        private IDataTableSettings GetDataTableSettings(string settingsPropertyName)
        {
            NetworkComponent networkComponent = (NetworkComponent)target;
            NetworkSettings ns = networkComponent.NetworkSettings;
            if (ns == null)
            {
                return null;
            }

            if (settingsPropertyName == "HostKeySettings") return ns.HostKeySettings;
            if (settingsPropertyName == "NetCmdSettings") return ns.NetCmdSettings;
            return null;
        }

        /// <summary>
        /// 获取指定 Settings 的单元设置列表。
        /// </summary>
        /// <param name="settingsPropertyName">Settings 内属性名称（"HostKeySettings" 或 "NetCmdSettings"）。</param>
        /// <returns>单元设置列表，无法获取时返回 null。</returns>
        private IReadOnlyList<IDataTableUnitSetting> GetCurrentRegionUnitSettings(string settingsPropertyName)
        {
            NetworkComponent networkComponent = (NetworkComponent)target;
            NetworkSettings ns = networkComponent.NetworkSettings;
            if (ns == null) return null;
            if (settingsPropertyName == "HostKeySettings") return ns.HostKeySettings?.HostKeyUnits;
            if (settingsPropertyName == "NetCmdSettings") return ns.NetCmdSettings?.NetCmdUnits;
            return null;
        }

        /// <summary>
        /// HostKey Luban _configs/ 文件变更回调。
        /// </summary>
        private void OnHostKeyLubanConfigChanged()
        {
            m_IsHostKeyLubanConfigExists = true;
            Repaint();
        }

        /// <summary>
        /// NetCmd Luban _configs/ 文件变更回调。
        /// </summary>
        private void OnNetCmdLubanConfigChanged()
        {
            m_IsNetCmdLubanConfigExists = true;
            Repaint();
        }

        /// <summary>
        /// 绘制 Http 管理折叠区和启动 GM 单次请求超时；标签宽度包含缩进，确保完整显示。
        /// </summary>
        private void DrawHttpSettings()
        {
            if (!EditorUtil.Draw.Foldout("Http 管理", "NetworkHttpSettings", true))
            {
                EditorUtil.Draw.Line();
                return;
            }

            const string startupTimeoutLabel = "启动时GM配置请求超时时间（秒）";
            EditorUtil.Draw.IncreaseIndentLevel();
            float indentWidth = EditorGUI.IndentedRect(new Rect(0f, 0f, 1000f, EditorGUIUtility.singleLineHeight)).x;
            float labelWidth = Mathf.Max(175f, EditorStyles.label.CalcSize(new GUIContent(startupTimeoutLabel)).x + indentWidth + 8f);
            EditorUtil.Draw.Toggle("启用 UWR 网络埋点", m_HttpSettings.FindPropertyRelative("EnableUWRTracks"), true, null, null, GUILayout.Width(labelWidth));
            EditorUtil.Draw.Layout.Horizontal(() =>
            {
                EditorUtil.Draw.Space(16f);
                EditorUtil.Draw.HelpBox(MessageType.Info, new[] { "仅控制 UWR 请求链埋点，不影响请求。" }, false, GUILayout.ExpandWidth(true));
            });
            EditorUtil.Draw.Toggle("业务请求优先最近成功域名", m_HttpSettings.FindPropertyRelative("PreferLastSuccessfulHost"), true, null, null, GUILayout.Width(labelWidth));
            EditorUtil.Draw.Layout.Horizontal(() =>
            {
                EditorUtil.Draw.Space(16f);
                EditorUtil.Draw.HelpBox(MessageType.Info, new[] { "新业务请求优先使用同 HostKey 最近成功的域名；失败后仍会尝试其他地址。" }, false, GUILayout.ExpandWidth(true));
            });
            EditorUtil.Draw.Property("业务主备候选轮数", m_HttpSettings.FindPropertyRelative("BusinessFallbackRoundCount"), true, GUILayout.Width(labelWidth));
            EditorUtil.Draw.Layout.Horizontal(() =>
            {
                EditorUtil.Draw.Space(16f);
                EditorUtil.Draw.HelpBox(MessageType.Info, new[] { "每轮依次尝试当前业务配置中全部有效的主备地址。" }, false, GUILayout.ExpandWidth(true));
            });
            EditorUtil.Draw.Property("业务请求重试次数", m_HttpSettings.FindPropertyRelative("RetryRequestCount"), true, GUILayout.Width(labelWidth));
            EditorUtil.Draw.Layout.Horizontal(() =>
            {
                EditorUtil.Draw.Space(16f);
                EditorUtil.Draw.HelpBox(MessageType.Info, new[] { "全部轮次失败后的重试次数；每次重试重新执行全部轮次。" }, false, GUILayout.ExpandWidth(true));
            });
            EditorUtil.Draw.Property("业务请求超时时间（秒）", m_HttpSettings.FindPropertyRelative("RequestTimeout"), true, GUILayout.Width(labelWidth));
            EditorUtil.Draw.Layout.Horizontal(() =>
            {
                EditorUtil.Draw.Space(16f);
                EditorUtil.Draw.HelpBox(MessageType.Info, new[] { "单次业务请求的超时时间；主备请求分别计时。" }, false, GUILayout.ExpandWidth(true));
            });
            EditorUtil.Draw.Property(startupTimeoutLabel, m_HttpSettings.FindPropertyRelative("StartupAppConfigRequestTimeout"), true, GUILayout.Width(labelWidth));
            EditorUtil.Draw.Layout.Horizontal(() =>
            {
                EditorUtil.Draw.Space(16f);
                EditorUtil.Draw.HelpBox(MessageType.Info, new[] { "单次启动 GM 配置请求的超时时间；主备请求分别计时。" }, false, GUILayout.ExpandWidth(true));
            });
            EditorUtil.Draw.DecreaseIndentLevel();
            EditorUtil.Draw.Line();
        }

        /// <summary>
        /// 绘制 WebSocket 管理折叠区（超时 / 心跳 / 重连 / 运行时通道列表），并加分隔线。
        /// </summary>
        private void DrawWebSocketSettings()
        {
            if (!EditorUtil.Draw.Foldout("WebSocket 管理", "NetworkWebSocketSettings", true))
            {
                EditorUtil.Draw.Line();
                return;
            }

            EditorUtil.Draw.IncreaseIndentLevel();
            EditorUtil.Draw.Property("WS 连接超时时间 (秒)", m_WebSocketSettings.FindPropertyRelative("ConnectTimeout"), true, GUILayout.Width(175));
            EditorUtil.Draw.Property("WS 身份认证超时时间 (秒)", m_WebSocketSettings.FindPropertyRelative("AuthenticateTimeout"), true, GUILayout.Width(175));
            EditorUtil.Draw.Property("WS 心跳发送间隔 (秒)", m_WebSocketSettings.FindPropertyRelative("HeartBeatTimeInterval"), true, GUILayout.Width(175));
            EditorUtil.Draw.Property("WS 心跳响应超时时间 (秒)", m_WebSocketSettings.FindPropertyRelative("HeartBeatTimeout"), true, GUILayout.Width(175));
            EditorUtil.Draw.Toggle("WS 启用自动重连", m_WebSocketSettings.FindPropertyRelative("EnableAutoReconnect"), true, null, null, GUILayout.Width(175));
            EditorUtil.Draw.DisabledGroup(!m_WebSocketSettings.FindPropertyRelative("EnableAutoReconnect").boolValue, () =>
            {
                EditorUtil.Draw.Property("WS 自动重连最大次数", m_WebSocketSettings.FindPropertyRelative("AutoReconnectMaxCounter"), true, GUILayout.Width(175));
                EditorUtil.Draw.Property("WS 自动重连间隔时间 (秒)", m_WebSocketSettings.FindPropertyRelative("AutoReconnectTimeInterval"), true, GUILayout.Width(175));
                if (EditorUtil.Draw.Foldout("WS 自动重连失败 UI", "WSAutoReconnectFailedUI", true))
                {
                    EditorUtil.Draw.IncreaseIndentLevel();
                    EditorUtil.Draw.Property("Asset 地址", m_WebSocketSettings.FindPropertyRelative("AutoReconnectFailedUIAssetLocation"), true, GUILayout.Width(175));
                    EditorUtil.Draw.DecreaseIndentLevel();
                }
                EditorUtil.Draw.Layout.Horizontal(() =>
                {
                    EditorUtil.Draw.Space(16f);
                    EditorUtil.Draw.HelpBox(MessageType.Info, new[]
                    {
                        "(1)断线重连计数器达到最大次数后自动弹出此 UI",
                        "(2)用户手动操作后清空计数器并重新开始计数"
                    }, false, GUILayout.ExpandWidth(true));
                });
            });
            DrawRuntimeWebSocketChannels((NetworkComponent)target);
            EditorUtil.Draw.DecreaseIndentLevel();
            EditorUtil.Draw.Line();
        }

        /// <summary>
        /// 绘制 WebSocket 通道列表运行时状态，以颜色区分连接状态。
        /// </summary>
        /// <param name="t">目标 NetworkComponent。</param>
        private void DrawRuntimeWebSocketChannels(NetworkComponent t)
        {
            if (!EditorApplication.isPlaying)
            {
                return;
            }

            if (t.WebSocketManager == null)
            {
                EditorUtil.Draw.HelpBox(MessageType.Warning, new[] { "WebSocketManager 未初始化。" });
                return;
            }

            var channels = t.WebSocketManager.NetChannels;
            if (!EditorUtil.Draw.Foldout($"WebSocket 通道列表 ({channels?.Count ?? 0})", "NetworkWSList"))
            {
                return;
            }

            EditorUtil.Draw.Layout.Vertical("box", () =>
            {
                if (channels == null || channels.Count == 0)
                {
                    return;
                }

                for (int i = 0; i < channels.Count; i++)
                {
                    WebSocketScope.NetChannelBase channel = channels[i];

                    Color prevColor = GUI.color;
                    if (channel.IsConnected) GUI.color = Color.green;
                    else if (channel.IsDisconnectedSubjectively) GUI.color = Color.red;
                    else GUI.color = Color.yellow;

                    bool expanded = EditorUtil.Draw.Foldout($"[{i}] {channel}", $"NetworkWSChannel_{i}");
                    GUI.color = prevColor;

                    if (expanded)
                    {
                        EditorUtil.Draw.Layout.Vertical("box", () =>
                        {
                            EditorUtil.Draw.Label("通道类型", channel.GetNetChannelType().ToString(), false);
                            EditorUtil.Draw.Label("服务器地址", channel.ServerAddress, false);
                            EditorUtil.Draw.Label("已连接", channel.IsConnected.ToString(), false);
                            EditorUtil.Draw.Label("主动断开", channel.IsDisconnectedSubjectively.ToString(), false);
                        });
                    }
                }
            });
        }

        /// <summary>
        /// 绘制 Proto 协议管理区域：协议目录 + .proto 文件树 + 类型导出位置 + protoc 编译按钮。
        /// </summary>
        private void DrawProtoManagement()
        {
            if (m_ProtoSettings == null)
            {
                return;
            }

            if (!EditorUtil.Draw.Foldout("Proto 协议导出", "NetworkProtoManagement", true))
            {
                EditorUtil.Draw.Line();
                return;
            }

            EditorUtil.Draw.IncreaseIndentLevel();
            DrawSourceDirRow(m_ProtoSourceDirPath, "协议目录位置：", "选择 Proto 协议目录位置");

            string protoDir = m_ProtoSourceDirPath?.stringValue;
            if (!string.IsNullOrEmpty(protoDir) && Util.SysIO.Directory.Exists(protoDir))
            {
                DrawProtoFilesTree(protoDir);
            }

            DrawProtoExportButton();
            EditorUtil.Draw.DecreaseIndentLevel();
            EditorUtil.Draw.Line();
        }

        /// <summary>
        /// 按目录层级绘制可折叠的 .proto 文件树：Layout 事件时刷新缓存并预建设置条目，再构建目录树递归绘制。
        /// </summary>
        /// <param name="protoDir">Proto 协议目录完整路径。</param>
        private void DrawProtoFilesTree(string protoDir)
        {
            if (m_ProtoUnitsSettings == null)
            {
                return;
            }

            SerializedProperty currentProtoUnits = m_ProtoUnitsSettings;

            if (Event.current.type == EventType.Layout)
            {
                m_CachedProtoFiles = EditorUtil.Proto.CliRunner.GetProtoFiles(protoDir);

                if (m_CachedProtoFiles != null)
                {
                    string rootNorm = protoDir.TrimEnd('/', '\\');
                    bool modified = false;
                    foreach (string filePath in m_CachedProtoFiles)
                    {
                        string relativePath = Util.SysIO.Path.GetRelativePath(rootNorm, filePath);
                        bool found = false;
                        for (int i = 0; i < currentProtoUnits.arraySize; i++)
                        {
                            SerializedProperty pathProp = currentProtoUnits.GetArrayElementAtIndex(i).FindPropertyRelative("SourcePath");
                            if (pathProp != null && pathProp.stringValue == relativePath)
                            {
                                found = true;
                                break;
                            }
                        }
                        if (!found)
                        {
                            currentProtoUnits.arraySize++;
                            SerializedProperty newElem = currentProtoUnits.GetArrayElementAtIndex(currentProtoUnits.arraySize - 1);
                            SerializedProperty newPathProp = newElem.FindPropertyRelative("SourcePath");
                            if (newPathProp != null)
                            {
                                newPathProp.stringValue = relativePath;
                            }
                            modified = true;
                        }
                    }
                    if (modified)
                    {
                        serializedObject.ApplyModifiedProperties();
                    }
                }
            }

            if (m_CachedProtoFiles == null || m_CachedProtoFiles.Length == 0)
            {
                return;
            }

            string rootPathNorm = protoDir.TrimEnd('/', '\\');
            FileFolderTree.TreeNode root = FileFolderTree.BuildTree(rootPathNorm, m_CachedProtoFiles);
            if (root == null)
            {
                return;
            }

            EnsureProtoFileStylesInitialized();
            DrawProtoFolderNode(root, rootPathNorm, currentProtoUnits);
        }

        /// <summary>
        /// 确保 Proto 文件名样式已初始化（延迟创建，避免 OnEnable 时 EditorStyles 未就绪）。
        /// </summary>
        private static void EnsureProtoFileStylesInitialized()
        {
            if (s_ProtoFileNameStyle != null)
            {
                return;
            }

            s_ProtoFileNameStyle = new GUIStyle(EditorStyles.label);
            s_ProtoFileNameStyle.normal.textColor = new Color(0xB8 / 255f, 0xF2 / 255f, 0xF2 / 255f);
            s_ProtoFileNameStyle.padding = new RectOffset(0, 0, 0, 0);
        }

        /// <summary>
        /// 递归绘制 Proto 目录树节点：若为根节点则绘制根目录 Foldout 并维护缩进；再绘制子文件夹；最后绘制当前节点下的 .proto 文件行。
        /// </summary>
        /// <param name="node">当前目录树节点。</param>
        /// <param name="rootPathNorm">Proto 根目录规范化路径（无末尾斜杠）。</param>
        /// <param name="currentProtoUnits">Proto 单元设置列表属性。</param>
        private void DrawProtoFolderNode(FileFolderTree.TreeNode node, string rootPathNorm, SerializedProperty currentProtoUnits)
        {
            bool isRoot = string.IsNullOrEmpty(node.SegmentName);
            if (isRoot)
            {
                if (!m_ProtoFileFolderFoldoutState.TryGetValue(rootPathNorm, out bool rootExpanded))
                {
                    m_ProtoFileFolderFoldoutState[rootPathNorm] = rootExpanded = true;
                }
                string rootDisplayName = Util.SysIO.Path.GetFileName(rootPathNorm);
                if (string.IsNullOrEmpty(rootDisplayName))
                {
                    rootDisplayName = rootPathNorm;
                }
                int rootFileCount = node.TotalFileCount();
                rootExpanded = EditorUtil.Draw.Foldout(ref rootExpanded, $"{rootDisplayName} ({rootFileCount})", true);
                m_ProtoFileFolderFoldoutState[rootPathNorm] = rootExpanded;
                if (!rootExpanded)
                {
                    return;
                }
                EditorUtil.Draw.IncreaseIndentLevel();
            }

            foreach (var child in node.Children.OrderBy(c => c.SegmentName))
            {
                if (!m_ProtoFileFolderFoldoutState.TryGetValue(child.FullPath, out bool expanded))
                {
                    m_ProtoFileFolderFoldoutState[child.FullPath] = expanded = true;
                }
                int childFileCount = child.TotalFileCount();
                expanded = EditorUtil.Draw.Foldout(ref expanded, $"{child.SegmentName} ({childFileCount})", true);
                m_ProtoFileFolderFoldoutState[child.FullPath] = expanded;
                if (expanded)
                {
                    EditorUtil.Draw.IncreaseIndentLevel();
                    DrawProtoFolderNode(child, rootPathNorm, currentProtoUnits);
                    EditorUtil.Draw.DecreaseIndentLevel();
                }
            }

            int savedIndent = EditorUtil.Draw.SaveIndentLevel();
            float indentSpace = savedIndent * EditorUtil.Draw.SourceFileTree.c_IndentPixelsPerLevel;

            var orderedFiles = node.FileFullPaths.OrderBy(f => f).ToList();
            for (int index = 0; index < orderedFiles.Count; index++)
            {
                string filePath = orderedFiles[index];
                DrawProtoFileRow(filePath, rootPathNorm, index + 1, indentSpace, savedIndent, currentProtoUnits);
            }

            if (isRoot)
            {
                EditorUtil.Draw.DecreaseIndentLevel();
            }
        }

        /// <summary>
        /// 绘制单个 .proto 文件行：文件名 + 打开 / 打开文件夹按钮，以及类型导出位置配置行。
        /// </summary>
        /// <param name="filePath">.proto 文件完整路径。</param>
        /// <param name="rootPathNorm">Proto 根目录规范化路径。</param>
        /// <param name="seq">当前节点下的序号。</param>
        /// <param name="indentSpace">缩进像素偏移。</param>
        /// <param name="savedIndent">保存的缩进级别，绘制完毕后恢复。</param>
        /// <param name="currentProtoUnits">Proto 单元设置列表属性。</param>
        private void DrawProtoFileRow(string filePath, string rootPathNorm, int seq, float indentSpace, int savedIndent, SerializedProperty currentProtoUnits)
        {
            string fileName = Util.SysIO.Path.GetFileName(filePath);

            EditorUtil.Draw.SetIndentLevel(0);
            EditorUtil.Draw.Layout.Horizontal(() =>
            {
                EditorUtil.Draw.Space(indentSpace);
                EditorUtil.Draw.Label($"[{seq}] {fileName}", s_ProtoFileNameStyle, false, GUILayout.ExpandWidth(true));
                EditorUtil.Draw.Button("打开", false, () => EditorUtil.FileSystem.OpenFile(filePath), GUILayout.Width(EditorUtil.Draw.SourceFileTree.c_ButtonWidthSmall));
                EditorUtil.Draw.Button("打开文件夹", false, () => EditorUtil.FileSystem.OpenFolder(filePath), GUILayout.Width(EditorUtil.Draw.SourceFileTree.c_ButtonWidthMedium));
            });
            EditorUtil.Draw.RestoreIndentLevel(savedIndent);

            string capturedRelativePath = Util.SysIO.Path.GetRelativePath(rootPathNorm, filePath);
            SerializedProperty detailProp = GetOrCreateProtoUnitSetting(capturedRelativePath, currentProtoUnits);
            SerializedProperty csharpExportProp = detailProp?.FindPropertyRelative("CSharpExportPath");

            if (csharpExportProp != null)
            {
                EditorUtil.Draw.SourceFileTree.EnsureStylesInitialized();
                EditorUtil.Draw.SetIndentLevel(0);
                EditorUtil.Draw.Layout.Horizontal(() =>
                {
                    bool isValid = EditorUtil.Draw.SourceFileTree.IsValidDirectoryPath(csharpExportProp.stringValue);
                    EditorUtil.Draw.Space(indentSpace);
                    EditorUtil.Draw.Label("类型导出位置：", EditorUtil.Draw.SourceFileTree.ContentStyle, false, GUILayout.Width(EditorUtil.Draw.SourceFileTree.c_ExportLabelWidth));
                    EditorUtil.Draw.TextField(csharpExportProp, EditorUtil.Draw.SourceFileTree.ContentFieldStyle, true, null, GUILayout.ExpandWidth(true));
                    if (!isValid)
                    {
                        EditorUtil.Draw.SourceFileTree.DrawInvalidBorderForLastRect();
                    }
                    EditorUtil.Draw.Button("选择", true, () => EditorUtil.Draw.Panel.SelectFolderDelay("选择 C# 类型输出目录", "", "", csharpExportProp), GUILayout.Width(EditorUtil.Draw.SourceFileTree.c_ButtonWidthSmall));
                    EditorUtil.Draw.Button("导出", true, () =>
                    {
                        string protoDir = m_ProtoSourceDirPath?.stringValue;
                        if (!string.IsNullOrEmpty(protoDir))
                        {
                            string exportPath = csharpExportProp.stringValue;
                            if (!string.IsNullOrEmpty(exportPath))
                            {
                                EditorUtil.NovaIssues.RunManualExport("network", "proto-file", () =>
                                    EditorUtil.Proto.CliRunner.CompileSingle(filePath, protoDir.TrimEnd('/', '\\'), exportPath));
                                AssetDatabase.Refresh();
                            }
                        }
                    }, GUILayout.Width(EditorUtil.Draw.SourceFileTree.c_ButtonWidthSmall));
                    EditorUtil.Draw.Button("打开文件夹", false, () => EditorUtil.FileSystem.OpenFolder(csharpExportProp.stringValue), GUILayout.Width(EditorUtil.Draw.SourceFileTree.c_ButtonWidthMedium));
                });
                EditorUtil.Draw.RestoreIndentLevel(savedIndent);
            }
        }

        /// <summary>
        /// 在 ProtoUnits 中查找或创建指定 proto 文件的单元设置。
        /// </summary>
        /// <param name="sourceRelativePath">相对于 Proto 根目录的文件路径。</param>
        /// <param name="currentProtoUnits">Proto 单元设置列表属性。</param>
        /// <returns>对应的 SerializedProperty，无法操作时返回 null。</returns>
        private SerializedProperty GetOrCreateProtoUnitSetting(string sourceRelativePath, SerializedProperty currentProtoUnits)
        {
            if (currentProtoUnits == null)
            {
                return null;
            }

            for (int i = 0; i < currentProtoUnits.arraySize; i++)
            {
                SerializedProperty elem = currentProtoUnits.GetArrayElementAtIndex(i);
                SerializedProperty pathProp = elem.FindPropertyRelative("SourcePath");
                if (pathProp != null && pathProp.stringValue == sourceRelativePath)
                {
                    return elem;
                }
            }

            currentProtoUnits.arraySize++;
            SerializedProperty newElem = currentProtoUnits.GetArrayElementAtIndex(currentProtoUnits.arraySize - 1);
            SerializedProperty newPathProp = newElem.FindPropertyRelative("SourcePath");
            if (newPathProp != null)
            {
                newPathProp.stringValue = sourceRelativePath;
            }
            return newElem;
        }

        /// <summary>
        /// 绘制 protoc 编译按钮：委托 EditorUtil.Network.ProtoExporter 遍历所有已配置的 .proto 文件，逐个编译到各自的类型导出位置。
        /// </summary>
        private void DrawProtoExportButton()
        {
            string protoDir = m_ProtoSourceDirPath?.stringValue;
            bool hasProtoDir = !string.IsNullOrEmpty(protoDir) && Util.SysIO.Directory.Exists(protoDir);

            EditorUtil.Draw.DisabledGroup(!hasProtoDir || m_ProtoUnitsSettings == null, () =>
            {
                EditorUtil.Draw.Button("导出所有协议类型", true, () =>
                {
                    NetworkComponent networkComponent = (NetworkComponent)target;
                    EditorUtil.NovaIssues.RunManualExport("network", "proto-all", () =>
                    {
                        bool success = EditorUtil.Network.ProtoExporter.ExportAllProtos(networkComponent.ProtoSettings, out bool attempted);
                        return success && !attempted ? null : success;
                    });
                });
            });
        }
    }
}
