/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  AppsFlyerPluginConfig.cs
 * author:    yingzheng
 * created:   2026/4/20
 * descrip:   AppsFlyer 插件运行期初始化配置；作为 ISDKPluginConfig 由 ConfigMasterSO
 *            静态配置，SDKManager 按 ConfigType 自动注入给
 *            AppsFlyerPlugin.OnInitializeAsync。
 ***************************************************************/

using System;
using NovaFramework.Runtime;
using UnityEngine;
using UnityEngine.Serialization;

namespace NovaFramework.SDK.AppsFlyerPlugin.Runtime
{
    /// <summary>
    /// AppsFlyer 插件初始化所需数据：DevKey / LogEnable 来自 TbAppsFlyerConfigs，AppId 来自 TbCommonConfigs 的 MGAppID。
    /// 标注 [Serializable] 以便被 ConfigWindow SDKPluginScanner 扫描到，并可作为
    /// PlatformChannelEntry.SDKConfigsByMode 的 [SerializeReference] 条目持久化。
    /// 由 Editor 面板直接编辑字段值；Game 层亦可通过带参构造器手工生成。
    /// </summary>
    [Serializable]
    public sealed class AppsFlyerPluginConfig : ISDKPluginConfig, ISerializationCallbackReceiver
    {
        /// <summary>旧项目继续使用保存的别名，加载内置指令表后切换为包提供的名称。</summary>
        private static string SelectCommandName(string standardName, string legacyName)
        {
            if (string.IsNullOrWhiteSpace(legacyName) || legacyName == standardName) return standardName;
            var network = FrameworkManagersGroup.GetManager<INetworkManager>();
            return network != null && network.GetNetCmd("TbNetworkCmdsBuiltin") == null ? legacyName : standardName;
        }

        /// <summary>识别已保存独立开关的配置。旧资产可能连指令字段都没有，原先等同于关闭。</summary>
        [SerializeField, HideInInspector]
        private bool m_HasExplicitNetworkOptions;

        /// <summary>
        /// AppsFlyer Dev Key 序列化字段，对应 AFDevKey。
        /// </summary>
        [SerializeField, Tooltip("AppsFlyer Dev Key。填写 AppsFlyer 后台为当前应用提供的鉴权密钥。")]
        private string m_DevKey;

        /// <summary>
        /// 商店或平台应用 ID 序列化字段，对应 TbCommonConfigs.MGAppID。
        /// </summary>
        [SerializeField, Tooltip("App Store 应用商店 ID：填写 App Store Connect 中应用的 Apple ID。")]
        private string m_AppId;

        /// <summary>
        /// 是否开启 AppsFlyer 调试日志序列化字段，对应 AFLogEnable。
        /// </summary>
        [SerializeField, Tooltip("是否输出 AppsFlyer 调试日志。排查问题时开启，正式发布建议关闭。")]
        private bool m_LogEnable;

        /// <summary>
        /// AF OneLink 自定义链接 Host 序列化字段，对应 AFOneLink；构建时注入 AndroidManifest intent-filter 与 iOS Associated Domains。
        /// </summary>
        [SerializeField, Tooltip("OneLink 回流域名。填写 AppsFlyer 后台配置的 OneLink Host，用于唤起 App 并接收深链回流。")]
        private string m_OneLinkHost;

        /// <summary>
        /// AF OneLink URI scheme 备选方案名称序列化字段，对应 AFOneLinkFallbackName；构建时注入 AndroidManifest intent-filter scheme 与 iOS CFBundleURLSchemes。
        /// </summary>
        [SerializeField, Tooltip("OneLink 备用唤起 scheme。填写为 App 配置的自定义 scheme 名称，用于部分场景下的回流唤起。")]
        private string m_OneLinkFallbackName;

        /// <summary>
        /// AF OneLink URI scheme 路径前缀序列化字段，对应 AFOneLinkPathPrefix；构建时注入 AndroidManifest intent-filter pathPrefix。
        /// </summary>
        [SerializeField, Tooltip("OneLink 回流路径前缀。填写与 OneLink 配置一致的 pathPrefix，用于匹配对应的唤起链接。")]
        private string m_OneLinkPathPrefix;

        /// <summary>登录后是否向业务服务器上报 AppsFlyer 设备标识。</summary>
        [SerializeField, Tooltip("登录后是否向业务服务器上报 AppsFlyer 设备标识。")]
        private bool m_EnableIdentifierReport = true;

        /// <summary>只在升级时读取旧指令是否已填写，以保留此前的启用状态。</summary>
        [FormerlySerializedAs("m_ReportCmdName"), SerializeField, HideInInspector]
        private string m_LegacyIdentifierReport = string.Empty;

        /// <summary>
        /// AppsFlyer Dev Key，对应 AFDevKey。
        /// </summary>
        public string DevKey => m_DevKey;

        /// <summary>
        /// 商店或平台应用 ID，对应 TbCommonConfigs.MGAppID。
        /// </summary>
        public string AppId => m_AppId;

        /// <summary>
        /// 是否开启 AppsFlyer 调试日志，对应 AFLogEnable。
        /// </summary>
        public bool LogEnable => m_LogEnable;

        /// <summary>
        /// AF OneLink 自定义链接 Host，对应 AFOneLink。
        /// </summary>
        public string OneLinkHost => m_OneLinkHost;

        /// <summary>
        /// AF OneLink URI scheme 备选方案名称，对应 AFOneLinkFallbackName。
        /// </summary>
        public string OneLinkFallbackName => m_OneLinkFallbackName;

        /// <summary>
        /// AF OneLink URI scheme 路径前缀，对应 AFOneLinkPathPrefix。
        /// </summary>
        public string OneLinkPathPrefix => m_OneLinkPathPrefix;

        /// <summary>登录后是否向业务服务器上报 AppsFlyer 设备标识。</summary>
        public bool EnableIdentifierReport => m_EnableIdentifierReport;

        /// <summary>包内网络指令清单登记的固定名称。</summary>
        public string ReportCmdName => SelectCommandName("AppsFlyerReport", m_LegacyIdentifierReport);

        /// <summary>
        /// ConfigWindow 左树展示的中文名称。
        /// </summary>
        public string DisplayName => "AppsFlyer 归因";

        /// <summary>
        /// 无参构造器；供 ConfigWindow SDKPluginScanner 通过 Activator 创建空实例使用。
        /// </summary>
        public AppsFlyerPluginConfig() { }

        /// <summary>
        /// 构造 AppsFlyerPluginConfig 实例。
        /// </summary>
        /// <param name="devKey">AppsFlyer Dev Key。</param>
        /// <param name="appId">商店或平台应用 ID。</param>
        /// <param name="logEnable">是否开启调试日志。</param>
        /// <param name="oneLinkHost">AF OneLink 自定义链接 Host。</param>
        /// <param name="oneLinkFallbackName">AF OneLink URI scheme 备选方案名称。</param>
        /// <param name="oneLinkPathPrefix">AF OneLink URI scheme 路径前缀。</param>
        public AppsFlyerPluginConfig(string devKey, string appId, bool logEnable = false, string oneLinkHost = "", string oneLinkFallbackName = "", string oneLinkPathPrefix = "")
            : this(devKey, appId, logEnable, false, oneLinkHost, oneLinkFallbackName, oneLinkPathPrefix) { }

        /// <summary>按应用参数与标识上报开关创建配置。旧构造器沿用关闭标识上报的行为。</summary>
        public AppsFlyerPluginConfig(string devKey, string appId, bool logEnable, bool enableIdentifierReport, string oneLinkHost = "", string oneLinkFallbackName = "", string oneLinkPathPrefix = "")
        {
            m_EnableIdentifierReport = enableIdentifierReport;
            m_DevKey = devKey;
            m_AppId = appId;
            m_LogEnable = logEnable;
            m_OneLinkHost = oneLinkHost;
            m_OneLinkFallbackName = oneLinkFallbackName;
            m_OneLinkPathPrefix = oneLinkPathPrefix;
        }

        /// <summary>首次保存新配置时标记独立开关，保留新建配置的默认值和后续修改。</summary>
        void ISerializationCallbackReceiver.OnBeforeSerialize()
        {
            m_HasExplicitNetworkOptions = true;
        }

        /// <summary>将旧指令的启停意图转换一次，由显式开关管理后续行为。</summary>
        void ISerializationCallbackReceiver.OnAfterDeserialize()
        {
            if (m_HasExplicitNetworkOptions) return;
            m_EnableIdentifierReport = !string.IsNullOrWhiteSpace(m_LegacyIdentifierReport);
            m_HasExplicitNetworkOptions = true;
        }
    }
}
