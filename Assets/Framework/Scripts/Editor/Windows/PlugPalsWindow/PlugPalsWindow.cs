/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  PlugPalsWindow.cs
 * author:    taoye
 * created:   2026/4/8
 * descrip:   PlugPals 私有 Verdaccio 仓库 UPM 包管理窗口
 ***************************************************************/

using UnityEditor;
using PackageEvents = UnityEditor.PackageManager.Events;
using UnityEngine;

namespace NovaFramework.Editor
{
    /// <summary>
    /// PlugPals 编辑器窗口，用于管理私有 Verdaccio 仓库中的 UPM 包。
    /// 提供包列表浏览、搜索过滤、一键安装/卸载/升级功能。
    /// </summary>
    public sealed partial class PlugPalsWindow : EditorWindow
    {
        /// <summary>
        /// 打开 PlugPals 窗口（菜单入口）。
        /// </summary>
        [MenuItem(c_MenuPath)]
        public static void Open()
        {
            s_Instance = GetWindow<PlugPalsWindow>(utility: true, title: c_WindowTitle, focus: true);
            s_Instance.minSize = new Vector2(1000f, 400f);
            s_Instance.ResetStudioView();
            s_Instance.FetchPackages();
        }

        /// <summary>
        /// 打开 PlugPals 窗口并指定初始页签（已安装 / 全部）。
        /// 在 FetchPackages 之前写入 m_ShowInstalledOnly，FetchPackagesAsync 完成后 ApplyFilter 会自动落到对应页签。
        /// </summary>
        /// <param name="showInstalledOnly">true 进入"已安装"页签；false 进入"全部"页签。</param>
        public static void Open(bool showInstalledOnly)
        {
            s_Instance = GetWindow<PlugPalsWindow>(utility: true, title: c_WindowTitle, focus: true);
            s_Instance.minSize = new Vector2(1000f, 400f);
            s_Instance.ResetStudioView();
            s_Instance.m_ShowInstalledOnly = showInstalledOnly;
            s_Instance.FetchPackages();
        }

        /// <summary>
        /// 打开 PlugPals 窗口并直接进入内部云仓库页签。
        /// </summary>
        public static void OpenInternalRegistry()
        {
            s_Instance = GetWindow<PlugPalsWindow>(utility: true, title: c_WindowTitle, focus: true);
            s_Instance.minSize = new Vector2(1000f, 400f);
            s_Instance.ResetStudioView();
            s_Instance.m_SelectedCategory = EditorUtil.PlugPals.PackageCategory.All;
            s_Instance.m_ShowInstalledOnly = false;
            s_Instance.m_ShowInternalOnly = true;
            s_Instance.FetchPackages();
        }

        /// <summary>
        /// 窗口启用时监听注册变化，加载 registry 配置并检查是否需要拉取包列表。
        /// </summary>
        private void OnEnable()
        {
            EditorApplication.focusChanged -= OnEditorFocusChanged;
            EditorApplication.focusChanged += OnEditorFocusChanged;
            PackageEvents.registeredPackages -= OnRegisteredPackages;
            PackageEvents.registeredPackages += OnRegisteredPackages;
            EditorApplication.update -= UpdatePackageList;
            EditorApplication.update += UpdatePackageList;

            EditorUtil.PlugPals.RegistriesConfig registries = EditorUtil.PlugPals.LoadRegistries();
            m_ExternalUrl = registries.externalUrl;
            m_ExternalName = registries.externalName;
            m_InternalUrl = registries.internalUrl;
            m_InternalName = registries.internalName;

            // 菜单会在设置初始页签后主动查询。仅在窗口重载且仍无列表时补查，关闭后不再发请求。
            EditorApplication.delayCall -= FetchIfEmpty;
            EditorApplication.delayCall += FetchIfEmpty;
        }

        private void FetchIfEmpty()
        {
            if (this && !m_IsFetching && m_ExternalPackages == null && m_InternalPackages == null)
                FetchPackages();
        }

        /// <summary>
        /// 窗口禁用时停止监听并丢弃本次尚未处理的注册变更。
        /// </summary>
        private void OnDisable()
        {
            EditorApplication.delayCall -= FetchIfEmpty;
            EditorApplication.focusChanged -= OnEditorFocusChanged;
            ++m_IdentityRequest;
            m_CheckingIdentity = m_ReleaseDeveloper = m_IsFetching = false;
            CancelFetchRequest();
            m_ExternalPackages = m_InternalPackages = m_FilteredPackages = null;
            ResetStudioView();
            PackageEvents.registeredPackages -= OnRegisteredPackages;
            EditorApplication.update -= UpdatePackageList;
            m_RegistrationChanges.Clear();
        }

        /// <summary>返回本窗口时重新核对可见范围。</summary>
        private void OnFocus() => OnEditorFocusChanged(true);

        /// <summary>从外部回到编辑器时异步复核。身份改变后舍弃列表和待确认操作。</summary>
        private async void OnEditorFocusChanged(bool focused)
        {
            if (!focused || m_CancellationTokenSource == null || m_CheckingIdentity) return;
            int request = ++m_IdentityRequest;
            m_CheckingIdentity = true;
            bool developer = await EditorUtil.PlugPals.CanViewReleaseCandidatesAsync();
            if (!this || request != m_IdentityRequest) return;
            m_CheckingIdentity = false;
            if (m_ReleaseDeveloper != developer)
            {
                CancelFetchRequest();
                m_IsFetching = false;
                ResetStudioView();
                FetchPackages();
            }
            Repaint();
        }

        /// <summary>在本轮可见范围内展示版本文字，不在绘制时调用 Git。</summary>
        private string ReleaseText(string value) => EditorUtil.PlugPals.DisplayReleaseText(value, m_ReleaseDeveloper);

        /// <summary>
        /// 在编辑器空闲后合并核对注册变更。没有变更时仅刷新最新版本号颜色。
        /// </summary>
        private void UpdatePackageList()
        {
            if (m_RegistrationChanges.Count != 0 && !m_IsOperating && !EditorApplication.isCompiling && !EditorApplication.isUpdating)
                RefreshRegistration();
            if (m_FilteredPackages != null && m_FilteredPackages.Count > 0)
            {
                Repaint();
            }
        }

        /// <summary>
        /// 本地职责入口独立于两侧仓库的加载和失败状态。进入后只绘制职责页，不显示包变更或仓库配置操作。
        /// </summary>
        private void OnGUI()
        {
            EnsureStyles();
            DrawMainTitle();
            if (m_CheckingIdentity && m_ReleaseDeveloper)
            {
                DrawLoadingMessage("正在核对可用版本…");
                return;
            }
            if (DrawLocalRolePage()) return;
            DrawToolbar();

            if (IsFetchingExternalRegistry)
            {
                DrawLoadingMessage("正在拉取公网仓库信息，请稍等...");
                return;
            }

            DrawCategoryTabs();
            EditorUtil.Draw.Space(2f);

            if (m_IsFetching && (m_FilteredPackages == null || m_FilteredPackages.Count == 0))
            {
                DrawLoadingMessage("正在加载包列表，请稍等...");
                return;
            }

            if (m_IsFetching)
            {
                EditorUtil.Draw.HelpBox(MessageType.Info, new[] { "正在加载其余仓库，已返回的包可正常使用。" }, false);
            }

            if (!string.IsNullOrEmpty(m_ErrorMessage) && (m_FilteredPackages == null || m_FilteredPackages.Count == 0))
            {
                EditorUtil.Draw.Space(10f);
                EditorUtil.Draw.HelpBox(MessageType.Error, new[] { m_ErrorMessage }, false);
                EditorUtil.Draw.Space(4f);
                EditorUtil.Draw.Button("重试", 80f, false, FetchPackages);
                return;
            }

            DrawRepoWarnings();
            DrawResolutionWarnings();

            if (m_FilteredPackages != null)
            {
                DrawBatchUpgradeButton();
                DrawHeader();
                m_ScrollPos = EditorGUILayout.BeginScrollView(m_ScrollPos);
                for (int i = 0; i < m_FilteredPackages.Count; i++)
                {
                    DrawPackageCard(m_FilteredPackages[i]);
                }
                EditorUtil.Draw.Space(10f);
                EditorGUILayout.EndScrollView();

            }
        }

        /// <summary>
        /// 窗口销毁时取消进行中的请求并清除单例引用。
        /// </summary>
        private void OnDestroy()
        {
            CancelFetchRequest();
            if (s_Instance == this) s_Instance = null;
        }
    }
}
