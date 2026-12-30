/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  AssetComponentInspector.Visitors.cs
 * author:    taoye
 * created:   2026/3/4
 * descrip:   Asset组件编辑器面板定制 —— 属性与字段
 ***************************************************************/

using System.Collections.Generic;
using UnityEditor;

namespace NovaFramework.Editor
{
    internal sealed partial class AssetComponentInspector : BaseComponentInspector
    {
        // ① Manager 选择

        /// <summary>
        /// 当前 AssetManager 类型名称。
        /// </summary>
        private SerializedProperty m_CurAssetManagerTypeName;

        /// <summary>
        /// AssetManager 所有类型名称。
        /// </summary>
        private List<string> m_AssetManagerTypeNames;

        // ② 加载模式

        /// <summary>
        /// 编辑器下资源加载模式。
        /// </summary>
        private SerializedProperty m_EditorPlayMode;

        /// <summary>
        /// 终端下资源加载模式。
        /// </summary>
        private SerializedProperty m_RuntimePlayMode;

        /// <summary>
        /// WebGL 启动资源策略。
        /// </summary>
        private SerializedProperty m_WebGLAssetStrategy;

        // ③ 资源包配置

        /// <summary>
        /// 资源包名列表。
        /// </summary>
        private SerializedProperty m_Packages;

        /// <summary>
        /// 默认包名。
        /// </summary>
        private SerializedProperty m_DefaultPackageName;

        /// <summary>
        /// 场景卸载时是否自动清理。
        /// </summary>
        private SerializedProperty m_AutoCleanupOnSceneUnload;

        // ④ 热更配置（开关 + 服务器分发 + 下载行为）

        /// <summary>
        /// 是否启用热更新。
        /// </summary>
        private SerializedProperty m_EnableHotfix;

        /// <summary>
        /// 是否启用启动设备白名单。
        /// </summary>
        private SerializedProperty m_EnableStartupWhitelist;

        /// <summary>
        /// Debug 启动白名单文件 URL。
        /// </summary>
        private SerializedProperty m_StartupWhitelistUrlDebug;

        /// <summary>
        /// Debug 启动白名单文件备用 URL 列表。
        /// </summary>
        private SerializedProperty m_StartupWhitelistUrlFallbacksDebug;

        /// <summary>
        /// Release 启动白名单文件 URL。
        /// </summary>
        private SerializedProperty m_StartupWhitelistUrlRelease;

        /// <summary>
        /// Release 启动白名单文件备用 URL 列表。
        /// </summary>
        private SerializedProperty m_StartupWhitelistUrlFallbacksRelease;

        /// <summary>
        /// Debug 白名单版本元数据根 URL。
        /// </summary>
        private SerializedProperty m_StartupWhitelistMetadataRootUrlDebug;

        /// <summary>
        /// Debug 白名单版本元数据备用根 URL 列表。
        /// </summary>
        private SerializedProperty m_StartupWhitelistMetadataRootUrlFallbacksDebug;

        /// <summary>
        /// Release 白名单版本元数据根 URL。
        /// </summary>
        private SerializedProperty m_StartupWhitelistMetadataRootUrlRelease;

        /// <summary>
        /// Release 白名单版本元数据备用根 URL 列表。
        /// </summary>
        private SerializedProperty m_StartupWhitelistMetadataRootUrlFallbacksRelease;

        /// <summary>
        /// 启动白名单主备完整轮数。
        /// </summary>
        private SerializedProperty m_StartupWhitelistFallbackRoundCount;

        /// <summary>
        /// 启动白名单请求重试次数。
        /// </summary>
        private SerializedProperty m_StartupWhitelistRetryRequestCount;

        /// <summary>
        /// 启动白名单是否优先最近成功域名。
        /// </summary>
        private SerializedProperty m_StartupWhitelistPreferLastSuccessfulHost;

        /// <summary>
        /// 是否启用启动白名单 UWR 埋点。
        /// </summary>
        private SerializedProperty m_StartupWhitelistEnableUWRTracks;

        /// <summary>
        /// 启动白名单请求超时（秒）。
        /// </summary>
        private SerializedProperty m_StartupWhitelistCheckTimeout;

        /// <summary>
        /// Debug 主机服务器地址 URL。
        /// </summary>
        private SerializedProperty m_HostServerUrlDebug;

        /// <summary>
        /// Debug 备用主机服务器地址列表。
        /// </summary>
        private SerializedProperty m_HostServerUrlFallbacksDebug;

        /// <summary>
        /// Release 主机服务器地址 URL。
        /// </summary>
        private SerializedProperty m_HostServerUrlRelease;

        /// <summary>
        /// Release 备用主机服务器地址列表。
        /// </summary>
        private SerializedProperty m_HostServerUrlFallbacksRelease;

        /// <summary>
        /// 失败或取消时是否强制退出。
        /// </summary>
        private SerializedProperty m_QuitOnFailedOrCancel;

        /// <summary>
        /// 资源请求最大并发数。
        /// </summary>
        private SerializedProperty m_MaxDownloadConcurrency;

        /// <summary>
        /// 主备候选完整轮数。
        /// </summary>
        private SerializedProperty m_FallbackRoundCount;

        /// <summary>
        /// 完整轮次组合失败后的逻辑重试次数。
        /// </summary>
        private SerializedProperty m_RetryDownloadCount;

        /// <summary>
        /// 是否优先最近成功域名。
        /// </summary>
        private SerializedProperty m_PreferLastSuccessfulHost;

        /// <summary>
        /// 是否启用 Asset UnityWebRequest 埋点。
        /// </summary>
        private SerializedProperty m_EnableUWRTracks;

        /// <summary>
        /// 版本检查超时（秒）。
        /// </summary>
        private SerializedProperty m_CheckTimeout;

        /// <summary>
        /// Manifest 请求总超时（秒）。
        /// </summary>
        private SerializedProperty m_ManifestRequestTimeout;

        /// <summary>
        /// WebGL Bundle 请求超时（秒）。
        /// </summary>
        private SerializedProperty m_WebGLBundleRequestTimeout;

        /// <summary>
        /// 单文件字节流入超时（秒）。
        /// </summary>
        private SerializedProperty m_IdleTimeout;

        /// <summary>
        /// 启动期切片下载 tag 列表。
        /// </summary>
        private SerializedProperty m_LaunchHotfixTags;

        /// <summary>
        /// 热更完成后是否自动清理磁盘旧缓存。
        /// </summary>
        private SerializedProperty m_AutoClearUnusedCacheOnHotfix;
    }
}
