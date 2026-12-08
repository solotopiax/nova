/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  AIHelpPluginConfig.cs
 * author:    taoye
 * created:   2026/7/9
 * descrip:   AIHelp 插件运行期初始化配置；作为 ISDKPluginConfig 由
 *            ConfigMasterSO 静态配置，SDKManager 按 RequiredConfigType 自动
 *            注入给 AIHelpPlugin.OnInitializeAsync。
 ***************************************************************/

using System;
using NovaFramework.Runtime;
using UnityEngine;
using UnityEngine.Serialization;

namespace NovaFramework.SDK.AIHelp.Runtime
{
    /// <summary>
    /// AIHelp 服务地址从包内指令 AIHelpServerUrl 解析。AppId 由 AIHelp 后台提供，InitialLanguage
    /// 为初始语言码（空则用 AIHelp 默认），EnableLogging 控制 vendor 日志开关。
    /// 标注 [Serializable] 以便被 ConfigWindow SDKPluginScanner 扫描到，并可作为
    /// SDKConfigsByMode 的 [SerializeReference] 条目持久化；由 Editor 面板直接编辑字段值。
    /// </summary>
    [Serializable]
    public sealed class AIHelpPluginConfig : ISDKPluginConfig, ISerializationCallbackReceiver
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

        /// <summary>是否初始化 AIHelp 客服服务。</summary>
        [SerializeField, Tooltip("是否初始化 AIHelp 客服服务。")]
        private bool m_EnableService = true;

        /// <summary>只在升级时读取旧指令是否已填写，以保留此前的启用状态。</summary>
        [FormerlySerializedAs("m_ServerCmdName"), SerializeField, HideInInspector]
        private string m_LegacyService = string.Empty;

        /// <summary>
        /// AIHelp 应用 ID 序列化字段，传入 vendor Initialize。
        /// </summary>
        [SerializeField, Tooltip("AIHelp 应用 ID。填写 AIHelp 控制台为当前应用分配的 AppId。")]
        private string m_AppId;

        /// <summary>
        /// 初始语言码序列化字段，空则用 AIHelp 默认；运行时可经 SetLanguage 切换。
        /// </summary>
        [SerializeField, Tooltip("初始语言码（如 en、zh-CN）。留空则用 AIHelp 默认；运行时可经 SetLanguage 切换。")]
        private string m_InitialLanguage;

        /// <summary>
        /// vendor 日志开关序列化字段，开发期建议开。
        /// </summary>
        [SerializeField, Tooltip("是否开启 AIHelp SDK 日志。开发期建议勾选。")]
        private bool m_EnableLogging;

        /// <summary>是否初始化 AIHelp 客服服务。</summary>
        public bool EnableService => m_EnableService;

        /// <summary>包内网络指令清单登记的固定名称。</summary>
        public string ServerCmdName => SelectCommandName("AIHelpServerUrl", m_LegacyService);

        /// <summary>
        /// AIHelp 应用 ID，传入 vendor Initialize。
        /// </summary>
        public string AppId => m_AppId;

        /// <summary>
        /// 初始语言码，可为空（空则用 AIHelp 默认）。
        /// </summary>
        public string InitialLanguage => m_InitialLanguage;

        /// <summary>
        /// vendor 日志开关。
        /// </summary>
        public bool EnableLogging => m_EnableLogging;

        /// <summary>
        /// ConfigWindow 左树展示的名称。
        /// </summary>
        public string DisplayName => "AIHelp";

        /// <summary>
        /// 无参构造器；供 ConfigWindow SDKPluginScanner 通过 Activator 创建空实例使用。
        /// </summary>
        public AIHelpPluginConfig() { }

        /// <summary>
        /// 构造 AIHelpPluginConfig 实例。
        /// </summary>
        /// <param name="serverCmdName">兼容旧构造参数，非空启用客服服务，旧指令表沿用该名称。</param>
        /// <param name="appId">AIHelp 应用 ID。</param>
        /// <param name="initialLanguage">初始语言码，可为空。</param>
        /// <param name="enableLogging">是否开启 vendor 日志。</param>
        public AIHelpPluginConfig(string serverCmdName, string appId, string initialLanguage = null, bool enableLogging = false)
            : this(appId, !string.IsNullOrWhiteSpace(serverCmdName), initialLanguage, enableLogging)
        {
            m_LegacyService = serverCmdName;
        }

        /// <summary>使用应用 ID 和客服服务开关初始化配置。</summary>
        public AIHelpPluginConfig(string appId, bool enableService = true, string initialLanguage = null, bool enableLogging = false)
        {
            m_EnableService = enableService;
            m_AppId = appId;
            m_InitialLanguage = initialLanguage;
            m_EnableLogging = enableLogging;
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
            m_HasExplicitNetworkOptions = true;
        }
    }
}
