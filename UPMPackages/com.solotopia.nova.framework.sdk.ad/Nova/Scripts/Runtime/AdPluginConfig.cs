/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  AdPluginConfig.cs
 * author:    yingzheng
 * created:   2026/5/14
 * descrip:   AdPlugin 配置，声明启用的 IAdInternalPlugin 渠道列表
 ***************************************************************/

using System;
using NovaFramework.Runtime;
using UnityEngine;
using UnityEngine.Serialization;

namespace NovaFramework.SDK.AdPlugin.Runtime
{
    /// <summary>
    /// AdPlugin 配置，由 SDKManager 注入到 AdPlugin.OnInitializeAsync。
    /// ChannelConfigs 存储所有渠道的配置实例（含启用状态），
    /// AdPlugin 初始化时遍历此列表，按 IAdChannelConfig.PluginType 反射创建渠道实例。
    /// </summary>
    [Serializable]
    public sealed class AdPluginConfig : ISDKPluginConfig, ISerializationCallbackReceiver
    {
        /// <summary>旧项目继续使用保存的别名，加载内置指令表后切换为包提供的名称。</summary>
        internal static string SelectCommandName(string standardName, string legacyName)
        {
            if (string.IsNullOrWhiteSpace(legacyName) || legacyName == standardName) return standardName;
            var network = FrameworkManagersGroup.GetManager<INetworkManager>();
            return network != null && network.GetNetCmd("TbNetworkCmdsBuiltin") == null ? legacyName : standardName;
        }

        /// <summary>识别已保存独立开关的配置。旧资产可能连指令字段都没有，原先等同于关闭。</summary>
        [SerializeField, HideInInspector]
        private bool m_HasExplicitNetworkOptions;

        /// <summary>广告包清单中登记的收益上报指令。</summary>
        internal const string BuiltinRevenueReportCmdName = "AdRevenueReport";

        /// <summary>
        /// 配置项在 ConfigWindow 左树中展示的中文名称，不可为空。
        /// </summary>
        public string DisplayName => "广告聚合";

        /// <summary>
        /// 渠道配置列表；每个元素对应一个渠道，存储该渠道的参数与启用状态，
        /// 同时承载竞价模式 / Banner ILRD 间隔 / 静音 / 加载重试等全局开关。
        /// AdPlugin 初始化时遍历此列表，按 IAdChannelConfig.PluginType 反射创建渠道实例。
        /// </summary>
        [SerializeField, Tooltip("广告渠道配置列表，每个渠道含启用状态、竞价开关、Banner ILRD 间隔、静音及加载重试等参数。")]
        private AdChannelConfigList m_ChannelConfigs = new AdChannelConfigList();

        /// <summary>
        /// 等待广告 SDK 返回国家码的超时时间，单位秒。
        /// </summary>
        [SerializeField, HideInInspector, Tooltip("等待广告 SDK 返回国家码的超时时间（秒）。默认 5 秒；超时后返回空字符串。")]
        private float m_CountryCodeWaitTimeoutSeconds = 5f;

        /// <summary>是否向业务服务器上报广告收益。关闭后仍会收到广告收益事件。</summary>
        [SerializeField, HideInInspector, Tooltip("是否向业务服务器上报广告收益。关闭后仍会收到广告收益事件。")]
        private bool m_EnableRevenueReport = true;

        /// <summary>保留旧项目的收益上报别名，并承接原有功能开关。</summary>
        [FormerlySerializedAs("m_IaaReportCmdName")]
        [FormerlySerializedAs("m_RevenueReportCmdName"), SerializeField, HideInInspector]
        private string m_LegacyRevenueReport = string.Empty;

        internal string LegacyRevenueRoute => m_LegacyRevenueReport;

        /// <summary>
        /// 渠道配置访问入口，AdPlugin 通过 Items 遍历渠道，通过其余只读属性读取全局开关。
        /// </summary>
        public AdChannelConfigList ChannelConfigs => m_ChannelConfigs;

        /// <summary>
        /// 等待广告 SDK 返回国家码的超时时间，单位秒。
        /// </summary>
        public float CountryCodeWaitTimeoutSeconds => m_CountryCodeWaitTimeoutSeconds;

        /// <summary>是否向业务服务器上报广告收益。关闭后仍会收到广告收益事件。</summary>
        public bool EnableRevenueReport => m_EnableRevenueReport;

        /// <summary>包内网络指令清单登记的固定名称。</summary>
        public string RevenueReportCmdName => SelectCommandName(BuiltinRevenueReportCmdName, m_LegacyRevenueReport);

        /// <summary>
        /// 无参构造器；供 ConfigWindow SDKPluginScanner 通过 Activator 创建空实例使用。
        /// </summary>
        public AdPluginConfig() { }

        /// <summary>首次保存新配置时标记独立开关，保留新建配置的默认值和后续修改。</summary>
        void ISerializationCallbackReceiver.OnBeforeSerialize()
        {
            m_HasExplicitNetworkOptions = true;
        }

        /// <summary>将旧指令的启停意图转换一次，由显式开关管理后续行为。</summary>
        void ISerializationCallbackReceiver.OnAfterDeserialize()
        {
            if (m_HasExplicitNetworkOptions) return;
            m_EnableRevenueReport = !string.IsNullOrWhiteSpace(m_LegacyRevenueReport);
            m_HasExplicitNetworkOptions = true;
        }
    }
}
