/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  TGAPluginConfig.cs
 * author:    taoye
 * created:   2026/5/8
 * descrip:   TGA 插件运行期初始化配置；作为 ISDKPluginConfig 由 ConfigMasterSO
 *            静态配置，SDKManager 按 ConfigType 自动注入给
 *            TGAPlugin.OnInitializeAsync。
 ***************************************************************/

using System;
using NovaFramework.Runtime;
using UnityEngine;
using UnityEngine.Serialization;

namespace NovaFramework.SDK.TGAPlugin.Runtime
{
    /// <summary>
    /// TGA 数据上报模式。数值与厂商 TDMode 保持一致，配置层不直接依赖厂商 API。
    /// </summary>
    public enum TGAReportMode
    {
        Normal = 0,
        Debug = 1,
        DebugOnly = 2,
    }

    /// <summary>
    /// TGA 数据时区。数值与厂商 TDTimeZone 保持一致，配置层不直接依赖厂商 API。
    /// </summary>
    public enum TGATimeZone
    {
        Local = 0,
        UTC = 1,
        Asia_Shanghai = 2,
        Asia_Tokyo = 3,
        America_Los_Angeles = 4,
        America_New_York = 5,
        Other = 100,
    }

    /// <summary>
    /// TGA 插件初始化所需数据。
    /// 标注 [Serializable] 以便被 ConfigWindow SDKPluginScanner 扫描到，并可作为
    /// PlatformChannelEntry.SDKConfigsByMode 的 [SerializeReference] 条目持久化。
    /// 由 Editor 面板直接编辑字段值；Game 层亦可通过带参构造器手工生成。
    /// </summary>
    [Serializable]
    public sealed class TGAPluginConfig : ISDKPluginConfig, ISerializationCallbackReceiver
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
        /// 应用 ID 序列化字段。
        /// </summary>
        [SerializeField, Tooltip("TGA 应用 ID。填写 TGA 后台为当前应用分配的 AppID。")]
        private string m_AppID;

        /// <summary>
        /// TGA SDK 上报模式。
        /// </summary>
        [SerializeField, Tooltip("TGA 数据上报模式。调试阶段可用 Debug 或 DebugOnly，正式环境建议使用 Normal。")]
        private TGAReportMode m_Mode = TGAReportMode.Normal;

        /// <summary>
        /// TGA SDK 时区。
        /// </summary>
        [SerializeField, Tooltip("TGA SDK 时区。默认使用本地时区 Local。")]
        private TGATimeZone m_TimeZone = TGATimeZone.Local;

        /// <summary>
        /// 是否开启 SDK 日志序列化字段。
        /// </summary>
        [SerializeField, Tooltip("是否输出 TGA 调试日志。排查问题时开启，正式发布建议关闭。")]
        private bool m_LogEnable;

        /// <summary>是否初始化数数采集服务。</summary>
        [SerializeField, Tooltip("是否初始化数数采集服务。")]
        private bool m_EnableService = true;

        /// <summary>只在升级时读取旧指令是否已填写，以保留此前的启用状态。</summary>
        [FormerlySerializedAs("m_ServerCmdName"), SerializeField, HideInInspector]
        private string m_LegacyService = string.Empty;

        /// <summary>登录后是否向游戏服上报数数标识。关闭后仍可向数数采集服务发送事件。</summary>
        [SerializeField, Tooltip("登录后是否向游戏服上报数数标识。关闭后仍可向数数采集服务发送事件。")]
        private bool m_EnableIdentifierReport = true;

        /// <summary>只在升级时读取旧指令是否已填写，以保留此前的启用状态。</summary>
        [FormerlySerializedAs("m_ReportCmdName"), SerializeField, HideInInspector]
        private string m_LegacyIdentifierReport = string.Empty;

        /// <summary>
        /// 测试用户标识序列化字段，对应 TGA 字段 nova_test。
        /// </summary>
        [SerializeField, Tooltip("是否按测试用户上报。测试环境可开启，正式发版前应关闭。")]
        private bool m_IsTestUser = true;

        /// <summary>
        /// 是否在 TGA 初始化后将 DeviceId 设置为 DistinctId。
        /// </summary>
        [SerializeField, Tooltip("是否在 TGA 初始化后将 DeviceId 设置为 DistinctId。开启后会调用 TDAnalytics.SetDistinctId(TDAnalytics.GetDeviceId())。")]
        private bool m_AssignDeviceIdToDistinctId;

        /// <summary>
        /// 应用 ID。
        /// </summary>
        public string AppID => m_AppID;

        /// <summary>
        /// TGA SDK 上报模式。
        /// </summary>
        public TGAReportMode Mode => m_Mode;

        /// <summary>
        /// TGA SDK 时区。
        /// </summary>
        public TGATimeZone TimeZone => m_TimeZone;

        /// <summary>
        /// 是否开启 SDK 日志。
        /// </summary>
        public bool LogEnable => m_LogEnable;

        /// <summary>是否初始化数数采集服务。</summary>
        public bool EnableService => m_EnableService;

        /// <summary>包内网络指令清单登记的固定名称。</summary>
        public string ServerCmdName => SelectCommandName("TGAServerUrl", m_LegacyService);

        /// <summary>登录后是否向游戏服上报数数标识。关闭后仍可向数数采集服务发送事件。</summary>
        public bool EnableIdentifierReport => m_EnableIdentifierReport;

        /// <summary>包内网络指令清单登记的固定名称。</summary>
        public string ReportCmdName => SelectCommandName("TGAReport", m_LegacyIdentifierReport);

        /// <summary>
        /// 测试用户标识；用于区分测试用户与正式用户，对应 TGA 字段 nova_test。
        /// </summary>
        public bool IsTestUser => m_IsTestUser;

        /// <summary>
        /// 是否在 TGA 初始化后将 DeviceId 设置为 DistinctId。
        /// </summary>
        public bool AssignDeviceIdToDistinctId => m_AssignDeviceIdToDistinctId;

        /// <summary>
        /// ConfigWindow 左树展示的中文名称。
        /// </summary>
        public string DisplayName => "TGA 数据分析";

        /// <summary>
        /// 无参构造器；供 ConfigWindow SDKPluginScanner 通过 Activator 创建空实例使用。
        /// </summary>
        public TGAPluginConfig() { }

        /// <summary>
        /// 构造 TGAPluginConfig 实例。
        /// </summary>
        /// <param name="appID">应用 ID。</param>
        /// <param name="mode">TGA SDK 上报模式。</param>
        /// <param name="logEnable">是否开启 SDK 日志。</param>
        /// <param name="serverCmdName">兼容旧构造参数，非空启用数数服务，旧指令表沿用该名称。</param>
        /// <param name="isTestUser">测试用户标识，对应 TGA 字段 nova_test。</param>
        /// <param name="assignDeviceIdToDistinctId">是否在 TGA 初始化后将 DeviceId 设置为 DistinctId。</param>
        /// <param name="timeZone">TGA SDK 时区。</param>
        public TGAPluginConfig(string appID, TGAReportMode mode = TGAReportMode.Normal, bool logEnable = false, string serverCmdName = "", bool isTestUser = true, bool assignDeviceIdToDistinctId = false, TGATimeZone timeZone = TGATimeZone.Local)
            : this(appID, !string.IsNullOrWhiteSpace(serverCmdName), false, mode, logEnable, isTestUser, assignDeviceIdToDistinctId, timeZone)
        {
            m_LegacyService = serverCmdName;
        }

        /// <summary>从应用 ID 创建配置，可分别启用采集服务和登录后的游戏服标识上报。</summary>
        public TGAPluginConfig(string appID, bool enableService, bool enableIdentifierReport = true, TGAReportMode mode = TGAReportMode.Normal, bool logEnable = false, bool isTestUser = true, bool assignDeviceIdToDistinctId = false, TGATimeZone timeZone = TGATimeZone.Local)
        {
            m_AppID = appID;
            m_Mode = mode;
            m_TimeZone = timeZone;
            m_LogEnable = logEnable;
            m_EnableService = enableService;
            m_EnableIdentifierReport = enableIdentifierReport;
            m_IsTestUser = isTestUser;
            m_AssignDeviceIdToDistinctId = assignDeviceIdToDistinctId;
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
            m_EnableService = !string.IsNullOrWhiteSpace(m_LegacyService);
            m_EnableIdentifierReport = !string.IsNullOrWhiteSpace(m_LegacyIdentifierReport);
            m_HasExplicitNetworkOptions = true;
        }
    }
}
