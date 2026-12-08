/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  NetworkCmdMigrationPrompt.cs
 * author:    taoye
 * created:   2026/12/07
 * descrip:   Framework 升级后引导旧指令表项目进入 Network Inspector
 ***************************************************************/

using System;
using System.Linq;
using NovaFramework.Runtime;
using UnityEditor;
using UnityEditor.PackageManager;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace NovaFramework.Editor
{
    /// <summary>只提示已有单表的项目。打开面板、预览与确认迁移各自独立。</summary>
    internal static class NetworkCmdMigrationPrompt
    {
        internal const string FoldoutKey = "NetworkNetCmdExport";
        // EditorUserSettings 仅记录这个项目当前用户看过的 Framework 版本，并非迁移完成标志。
        private const string SeenVersionKey = "Nova.NetworkCmdMigration.PromptVersion";
        private const string InspectedEntryKey = "Nova.NetworkCmdMigration.InspectedEntry";
        private static double s_NextCheck;

        /// <summary>脚本加载、包解析和切换编辑场景后补查；无界面及导入子进程不触发展示。</summary>
        [InitializeOnLoadMethod]
        private static void Initialize()
        {
            if (Application.isBatchMode || AssetDatabase.IsAssetImportWorkerProcess()) return;
            Events.registeredPackages += _ => Schedule();
            EditorSceneManager.activeSceneChangedInEditMode += (_, _) => Schedule();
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
            // 检查只读取本地数据；等待编辑操作和正在展示的升级说明，工具链联网核验可独立继续。
            if (EditorApplication.isCompiling || EditorApplication.isUpdating || EditorApplication.isPlayingOrWillChangePlaymode ||
                BuildPipeline.isBuildingPlayer || PrefabStageUtility.GetCurrentPrefabStage() != null ||
                EditorUtil.ImportantUpdates.IsPresentationShowing) return;

            EditorApplication.update -= CheckWhenReady;
            var package = UnityEditor.PackageManager.PackageInfo.FindForAssembly(typeof(NetworkComponent).Assembly);
            if (package == null || string.IsNullOrEmpty(package.version) ||
                EditorUserSettings.GetConfigValue(SeenVersionKey) == package.version) return;

            try
            {
                var active = SceneManager.GetActiveScene();
                var candidate = FindCandidate(active);
                for (int i = 0; candidate == null && i < SceneManager.sceneCount; i++)
                {
                    var scene = SceneManager.GetSceneAt(i);
                    if (scene != active) candidate = FindCandidate(scene);
                }
                string path = candidate != null ? candidate.gameObject.scene.path : FindUnopenedEntry(package.version);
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
                Debug.LogWarning($"[Nova] 无法检查旧版网络指令表。可从 Network 面板手动查看迁移预览。\n{e.Message}");
            }
        }

        /// <summary>只识别已保存项目场景中符合正式迁移条件的组件，包括未激活对象。</summary>
        private static NetworkComponent FindCandidate(Scene scene)
        {
            if (!scene.IsValid() || !scene.isLoaded || !scene.path.StartsWith("Assets/", StringComparison.Ordinal)) return null;
            return scene.GetRootGameObjects().SelectMany(root => root.GetComponentsInChildren<NetworkComponent>(true))
                .FirstOrDefault(NetworkCmdMigration.IsCandidate);
        }

        /// <summary>当前打开的场景没有旧表时，单独检查构建入口。每个会话、版本及入口只预读一次，随即关闭预览场景。</summary>
        private static string FindUnopenedEntry(string version)
        {
            string path = EditorBuildSettings.scenes.FirstOrDefault(scene => scene.enabled)?.path;
            if (string.IsNullOrEmpty(path) || !path.StartsWith("Assets/", StringComparison.Ordinal) ||
                SceneManager.GetSceneByPath(path).isLoaded || !System.IO.File.Exists(path)) return null;
            string identity = version + "\n" + path;
            if (SessionState.GetString(InspectedEntryKey, "") == identity) return null;
            var preview = EditorSceneManager.OpenPreviewScene(path);
            try
            {
                bool found = FindCandidate(preview) != null;
                SessionState.SetString(InspectedEntryKey, identity);
                return found ? path : null;
            }
            finally { EditorSceneManager.ClosePreviewScene(preview); }
        }
    }
}
