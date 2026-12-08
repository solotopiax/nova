/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  FirebasePluginConfig.cs
 * author:    yingzheng
 * created:   2026/5/28
 * descrip:   Firebase 插件运行期初始化配置；存放标识上报开关与推送任务批量发送策略；
 *            其他 Firebase 运行期配置由 Firebase SDK 自身托管，无需在此暴露。
 ***************************************************************/

using System;
using NovaFramework.Runtime;
using UnityEngine;
using UnityEngine.Serialization;

namespace NovaFramework.SDK.FirebasePlugin.Runtime
{
    /// <summary>
    /// Firebase 插件初始化所需数据。
    /// 持有标识上报开关与推送任务批量发送策略；标注 [Serializable] 以便被 ConfigWindow SDKPluginScanner 扫描到，
    /// 并可作为 PlatformChannelEntry.SDKConfigsByMode 的 [SerializeReference] 条目持久化。
    /// </summary>
    [Serializable]
    public sealed class FirebasePluginConfig : ISDKPluginConfig, ISerializationCallbackReceiver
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

        /// <summary>登录后是否向业务服务器上报 Firebase 标识。</summary>
        [SerializeField, Tooltip("登录后是否向业务服务器上报 Firebase 标识。")]
        private bool m_EnableIdentifierReport = true;

        /// <summary>只在升级时读取旧指令是否已填写，以保留此前的启用状态。</summary>
        [FormerlySerializedAs("m_ReportCmdName"), SerializeField, HideInInspector]
        private string m_LegacyIdentifierReport = string.Empty;

        /// <summary>是否向业务服务器发送推送任务。关闭后继续保留本地待发送的任务。</summary>
        [SerializeField, Tooltip("是否向业务服务器发送推送任务。关闭后继续保留本地待发送的任务。")]
        private bool m_EnablePushTasks = true;

        /// <summary>只在升级时读取旧指令是否已填写，以保留此前的启用状态。</summary>
        [FormerlySerializedAs("m_PushCmdName"), SerializeField, HideInInspector]
        private string m_LegacyPushTasks = string.Empty;

        /// <summary>
        /// Firebase push task 缓存达到时间阈值后的批量发送间隔，单位秒。
        /// </summary>
        [SerializeField, Tooltip("Firebase push task 本地缓存后的批量发送间隔（秒）。默认 100 秒；小于等于 0 时表示写入后立即尝试发送。")]
        private float m_PushFlushIntervalSeconds = 100f;

        /// <summary>
        /// Firebase push task 缓存达到数量阈值后的批量发送数量。
        /// </summary>
        [SerializeField, Tooltip("Firebase push task 本地缓存达到该数量时立即尝试发送。默认 5 条；小于 1 时运行时按 1 处理。")]
        private int m_PushFlushBatchSize = 5;

        /// <summary>
        /// 是否在 Firebase 依赖初始化成功后自动请求通知权限。
        /// </summary>
        [SerializeField, Tooltip("Firebase 初始化完成后是否自动请求通知权限。默认开启；如业务不希望 Firebase 初始化后触发，可在配置中关闭。")]
        private bool m_AutoRequestNotificationPermission = true;

        /// <summary>登录后是否向业务服务器上报 Firebase 标识。</summary>
        public bool EnableIdentifierReport => m_EnableIdentifierReport;

        /// <summary>包内网络指令清单登记的固定名称。</summary>
        public string ReportCmdName => SelectCommandName("FirebaseReport", m_LegacyIdentifierReport);

        /// <summary>是否向业务服务器发送推送任务。关闭后继续保留本地待发送的任务。</summary>
        public bool EnablePushTasks => m_EnablePushTasks;

        /// <summary>包内网络指令清单登记的固定名称。</summary>
        public string PushCmdName => SelectCommandName("FirebasePush", m_LegacyPushTasks);

        /// <summary>
        /// Firebase push task 批量发送时间阈值，单位秒。
        /// </summary>
        public float PushFlushIntervalSeconds => m_PushFlushIntervalSeconds;

        /// <summary>
        /// Firebase push task 批量发送数量阈值。
        /// </summary>
        public int PushFlushBatchSize => m_PushFlushBatchSize;

        /// <summary>
        /// 是否在 Firebase 依赖初始化成功后自动请求通知权限。
        /// </summary>
        public bool AutoRequestNotificationPermission => m_AutoRequestNotificationPermission;

        /// <summary>
        /// ConfigWindow 左树显示的中文名称。
        /// </summary>
        public string DisplayName => "Firebase";

        /// <summary>
        /// 无参构造器；供 ConfigWindow SDKPluginScanner 通过 Activator 创建空实例使用。
        /// </summary>
        public FirebasePluginConfig() { }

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
            m_EnablePushTasks = !string.IsNullOrWhiteSpace(m_LegacyPushTasks);
            m_HasExplicitNetworkOptions = true;
        }
    }
}
