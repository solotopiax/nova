/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  NetworkCmdMigrationPrompt.cs
 * author:    taoye
 * created:   2026/12/07
 * descrip:   Framework 升级后更新域名表结构和批注，并单独引导旧指令表项目进入 Network Inspector
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using NovaFramework.Runtime;
using UnityEditor;
using UnityEditor.PackageManager;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.SceneManagement;
using IOPath = System.IO.Path;

namespace NovaFramework.Editor
{
    /// <summary>共用场景发现，域名表升级与指令表提醒互不依赖。指令表迁移仍需预览和确认。</summary>
    internal static class NetworkCmdMigrationPrompt
    {
        internal const string FoldoutKey = "NetworkNetCmdExport";
        // EditorUserSettings 仅记录这个项目当前用户看过的 Framework 版本，并非迁移完成标志。
        private const string SeenVersionKey = "Nova.NetworkCmdMigration.PromptVersion";
        private const string InspectedEntryKey = "Nova.NetworkCmdMigration.InspectedEntry";
        private static double s_NextCheck;
        private static bool s_RetryHostKeys;
        private static string s_CheckedHostEntry;

        /// <summary>脚本加载、包解析和切换编辑场景后补查；无界面及导入子进程不触发展示。</summary>
        [InitializeOnLoadMethod]
        private static void Initialize()
        {
            if (Application.isBatchMode || AssetDatabase.IsAssetImportWorkerProcess()) return;
            Events.registeredPackages += _ => Schedule();
            EditorSceneManager.activeSceneChangedInEditMode += (_, _) => Schedule();
            EditorSceneManager.sceneOpened += (scene, _) => { if (!EditorSceneManager.IsPreviewScene(scene)) Schedule(); };
            EditorApplication.focusChanged += focused => { if (focused && s_RetryHostKeys) Schedule(); };
            EditorBuildSettings.sceneListChanged += Schedule;
            Schedule();
        }

        /// <summary>合并同一轮检查，等待场景还原和包导入结束后再判断。</summary>
        private static void Schedule()
        {
            s_NextCheck = EditorApplication.timeSinceStartup + 0.5;
            EditorApplication.update -= CheckWhenReady;
            EditorApplication.update += CheckWhenReady;
        }

        /// <summary>等待编辑器可交互，然后根据实际安装版本、场景组件及旧工作簿判断。</summary>
        private static void CheckWhenReady()
        {
            if (EditorApplication.timeSinceStartup < s_NextCheck) return;
            s_NextCheck = EditorApplication.timeSinceStartup + 1;
            // 等待编辑操作和正在展示的升级说明，工具链联网核验可独立继续。
            if (EditorApplication.isCompiling || EditorApplication.isUpdating || EditorApplication.isPlayingOrWillChangePlaymode ||
                BuildPipeline.isBuildingPlayer || PrefabStageUtility.GetCurrentPrefabStage() != null ||
                EditorUtil.ImportantUpdates.IsPresentationShowing) return;

            EditorApplication.update -= CheckWhenReady;
            var package = UnityEditor.PackageManager.PackageInfo.FindForAssembly(typeof(NetworkComponent).Assembly);
            bool checkCommands = package != null && !string.IsNullOrEmpty(package.version) &&
                                 EditorUserSettings.GetConfigValue(SeenVersionKey) != package.version;

            try
            {
                var active = SceneManager.GetActiveScene();
                s_RetryHostKeys = false;
                var visited = new HashSet<string>(StringComparer.Ordinal);
                NetworkComponent candidate = checkCommands ? FindCandidate(active) : null;
                for (int i = 0; i < SceneManager.sceneCount; i++)
                {
                    var scene = SceneManager.GetSceneAt(i);
                    UpgradeHostKeys(scene, visited);
                    if (checkCommands && candidate == null && scene != active) candidate = FindCandidate(scene);
                }
                string entry = FindUnopenedEntry(checkCommands && candidate == null ? package.version : null, visited);
                if (!checkCommands) return;
                string path = candidate != null ? candidate.gameObject.scene.path : entry;
                if (path == null) return;

                bool navigate = EditorUtility.DisplayDialog("检测到旧版网络指令表",
                    $"场景 {System.IO.Path.GetFileNameWithoutExtension(path)} 仍在使用旧版 NetworkCmds.xlsx。\n\n" +
                    "可以先预览哪些指令会移入内置表，以及哪些项目修改会保留。确认迁移后才会写入表格。\n\n" +
                    "选择「稍后处理」可以继续使用旧表，本版本不再提醒。",
                    "前往 Network 面板", "稍后处理");
                EditorUserSettings.SetConfigValue(SeenVersionKey, package.version);
                if (!navigate) return;

                if (candidate == null)
                {
                    // 用户选择前往后才加载入口场景，以叠加方式保留当前场景及其未保存修改。
                    var scene = SceneManager.GetSceneByPath(path);
                    if (!scene.isLoaded) scene = EditorSceneManager.OpenScene(path, OpenSceneMode.Additive);
                    candidate = FindCandidate(scene);
                }
                if (candidate == null || !NetworkCmdMigration.IsCandidate(candidate)) return;
                UnityEditorInternal.InternalEditorUtility.SetIsInspectorExpanded(candidate, true);
                EditorUtil.Draw.SetCachedFoldoutState(FoldoutKey, true);
                Selection.activeGameObject = candidate.gameObject;
                EditorGUIUtility.PingObject(candidate.gameObject);
            }
            catch (Exception e)
            {
                Debug.LogWarning($"[Nova] 无法检查旧版网络表格。请核对入口场景和 Network 配置。\n{e.Message}");
            }
        }

        /// <summary>只识别已保存项目场景中符合正式迁移条件的组件，包括未激活对象。</summary>
        private static NetworkComponent FindCandidate(Scene scene)
        {
            if (!scene.IsValid() || !scene.isLoaded || !scene.path.StartsWith("Assets/", StringComparison.Ordinal)) return null;
            return scene.GetRootGameObjects().SelectMany(root => root.GetComponentsInChildren<NetworkComponent>(true))
                .FirstOrDefault(NetworkCmdMigration.IsCandidate);
        }

        /// <summary>仅更新已保存项目场景中明确登记的域名工作簿。文件占用时回到编辑器后重试。</summary>
        private static void UpgradeHostKeys(Scene scene, HashSet<string> visited)
        {
            if (!scene.IsValid() || !scene.isLoaded || !scene.path.StartsWith("Assets/", StringComparison.Ordinal)) return;
            foreach (var component in scene.GetRootGameObjects().SelectMany(root => root.GetComponentsInChildren<NetworkComponent>(true)))
            {
                var settings = component.NetworkSettings?.HostKeySettings;
                if (settings?.HostKeyUnits == null || string.IsNullOrWhiteSpace(settings.SourceDirPath)) continue;
                foreach (var unit in settings.HostKeyUnits)
                {
                    if (string.IsNullOrWhiteSpace(unit?.SourcePath)) continue;
                    try
                    {
                        string path = ResolveHostKeyPath(settings.SourceDirPath, unit.SourcePath);
                        if (path == null || !visited.Add(path)) continue;
                        if (NetworkHostKeyWorkbookUpgrade.Ensure(path))
                        {
                            AssetDatabase.ImportAsset(path);
                            Debug.Log($"[Nova] 已更新域名表结构和填写说明，保留原有域名。{path}");
                        }
                    }
                    catch (Exception e)
                    {
                        s_RetryHostKeys = true;
                        Debug.LogWarning($"[Nova] 未能完成域名表升级。请保存并关闭表格、确认可写，再切回 Unity 重试。{unit.SourcePath}\n{e.Message}");
                    }
                }
            }
        }

        /// <summary>自动写入仅限当前工程 Assets 下的登记源表，排除链接、越界路径及临时文件。</summary>
        internal static string ResolveHostKeyPath(string directory, string relative)
        {
            relative = relative.Replace('\\', '/');
            if (!relative.EndsWith(".xlsx", StringComparison.OrdinalIgnoreCase) ||
                IOPath.GetFileName(relative).StartsWith("~$", StringComparison.Ordinal) ||
                IOPath.IsPathRooted(relative) || relative.Split('/').Contains("..") ||
                !EditorUtil.FileSystem.TryGetProjectAssetPath(IOPath.Combine(directory, relative), out string path) ||
                path.Split('/').Any(s => s == "_configs" || s == "_temp") || !File.Exists(path)) return null;
            for (string part = path; !string.IsNullOrEmpty(part); part = IOPath.GetDirectoryName(part))
                if ((File.GetAttributes(part) & FileAttributes.ReparsePoint) != 0) return null;
            return path;
        }

        /// <summary>共用一次入口预览。已跳过指令迁移仍须检查域名表，升级失败不能记为成功。</summary>
        private static string FindUnopenedEntry(string version, HashSet<string> visited)
        {
            string path = EditorBuildSettings.scenes.FirstOrDefault(scene => scene.enabled)?.path;
            if (string.IsNullOrEmpty(path) || !path.StartsWith("Assets/", StringComparison.Ordinal) ||
                SceneManager.GetSceneByPath(path).isLoaded || !System.IO.File.Exists(path)) return null;
            string identity = version + "\n" + path;
            bool checkCommands = version != null && SessionState.GetString(InspectedEntryKey, "") != identity;
            if (!checkCommands && s_CheckedHostEntry == path) return null;
            var preview = EditorSceneManager.OpenPreviewScene(path);
            try
            {
                UpgradeHostKeys(preview, visited);
                s_CheckedHostEntry = s_RetryHostKeys ? null : path;
                if (!checkCommands) return null;
                bool found = FindCandidate(preview) != null;
                SessionState.SetString(InspectedEntryKey, identity);
                return found ? path : null;
            }
            finally { EditorSceneManager.ClosePreviewScene(preview); }
        }
    }
}
