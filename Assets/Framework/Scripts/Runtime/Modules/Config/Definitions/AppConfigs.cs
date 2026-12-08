/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  AppConfigs.cs
 * author:    taoye
 * created:   2026/4/29
 * descrip:   应用运行时配置数据结构
 ***************************************************************/

using System;
using UnityEngine;
using UnityEngine.Serialization;

namespace NovaFramework.Runtime
{
    /// <summary>
    /// 应用运行时配置；由 Editor 配置中心按当前维度导出为单格快照。
    /// </summary>
    [Serializable]
    public sealed class AppConfigs : ISerializationCallbackReceiver
    {
        /// <summary>
        /// 应用标识符。
        /// </summary>
        [Tooltip("应用唯一标识符。公司 GM 后台登记的 App ID，用于识别当前应用。若仅用于 Nova Demo 展示，可手动填写公开的 Demo 专属物料：1007；正式项目请使用项目自身配置。")]
        public string AppID;

        /// <summary>
        /// AES 加密密钥。
        /// </summary>
        [Tooltip("App Aes Key：公司 GM 后台登记的应用参数；不用于 Util.Encrypt.AES 默认密钥或 Persist 本地数据。若仅用于 Nova Demo 展示，可手动填写公开的 Demo 专属物料：ada87355fc39d643；正式项目请使用项目自身配置。")]
        public string AppAesKey;

        /// <summary>
        /// AES 初始化向量。
        /// </summary>
        [Tooltip("App Aes IV：公司 GM 后台登记的应用参数，与 AppAesKey 配合使用；不用于 Util.Encrypt.AES 默认密钥或 Persist 本地数据。若仅用于 Nova Demo 展示，可手动填写公开的 Demo 专属物料：e461ae0bc82d1130；正式项目请使用项目自身配置。")]
        public string AppAesIV;

        /// <summary>
        /// 是否使用 GM 后台的应用配置和已缓存的远端快照。
        /// </summary>
        [Tooltip("启用后，启动时读取缓存并拉取 GM 后台的应用配置。关闭时仅使用项目的本地默认值。")]
        public bool EnableRemoteCustomConfig = true;

        /// <summary>
        /// GM 后台应用配置项名称；作为 PbNetAppCustomConfigReq.key 发送。
        /// </summary>
        [Tooltip("GM 后台 Custom 配置项名称；为空时关闭自动拉取。")]
        public string CustomName;

        // 新对象首次保存后使用业务开关。旧资产缺少指令或指令为空时，沿用原来的关闭状态。
        [SerializeField, HideInInspector] private bool m_HasRemoteConfigSwitch;
        [SerializeField, HideInInspector, FormerlySerializedAs("CustomConfigCmdName"), FormerlySerializedAs("GetCustomConfigCmdName")]
        private string m_LegacyRemoteRoute;

        /// <summary>旧版 ConfigMaster 与运行时快照中的项目指令名。仅供保留单表时沿用原路由。</summary>
        internal string LegacyRemoteRoute
        {
            get => m_LegacyRemoteRoute;
            set => m_LegacyRemoteRoute = value;
        }

        /// <summary>标记新建或已升级的应用配置，后续按显式开关读取。</summary>
        void ISerializationCallbackReceiver.OnBeforeSerialize() => m_HasRemoteConfigSwitch = true;

        /// <summary>把旧指令是否填写转换成一次性的启停状态，同时保留项目的后台配置项名称。</summary>
        void ISerializationCallbackReceiver.OnAfterDeserialize()
        {
            if (m_HasRemoteConfigSwitch) return;
            EnableRemoteCustomConfig = !string.IsNullOrWhiteSpace(m_LegacyRemoteRoute);
            m_HasRemoteConfigSwitch = true;
        }
    }
}
