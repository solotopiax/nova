/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  VoucherStoreConfig.cs
 * author:    yingzheng
 * created:   2026/5/26
 * descrip:   礼券/代金券 store 专属配置，实现 IIAPStoreConfig
 ***************************************************************/

using System;
using NovaFramework.SDK.IAP.Runtime;
using UnityEngine;
using UnityEngine.Serialization;
using NovaFramework.Runtime;

namespace NovaFramework.SDK.IAP.Voucher.Runtime
{
    /// <summary>
    /// 礼券/代金券 store 专属配置。
    /// 在 IAPPluginConfig Inspector 中以 [SerializeReference] 多态条目添加。
    /// </summary>
    [Serializable]
    public sealed class VoucherStoreConfig : IIAPStoreConfig, ISerializationCallbackReceiver
    {
        /// <summary>旧项目继续使用保存的别名，加载内置指令表后切换为包提供的名称。</summary>
        private static string SelectCommandName(string standardName, string legacyName)
        {
            if (string.IsNullOrWhiteSpace(legacyName) || legacyName == standardName) return standardName;
            var network = FrameworkManagersGroup.GetManager<INetworkManager>();
            return network != null && network.GetNetCmd("TbNetworkCmdsBuiltin") == null ? legacyName : standardName;
        }

        /// <summary>
        /// 当前配置对应的 store 渠道类型，固定为 Voucher。
        /// </summary>
        public IAPStoreType StoreType => IAPStoreType.Voucher;

        /// <summary>
        /// 当前 store 是否启用；false 时 IAPPlugin 跳过初始化。
        /// </summary>
        [SerializeField, Tooltip("默认是否启用 Voucher Store；运行时可通过 IAPPlugin.SetStoreEnabled 覆盖")]
        private bool m_Enabled = true;
        /// <summary>
        /// 当前 store 是否启用。
        /// </summary>
        public bool Enabled => m_Enabled;

        /// <summary>仅供测试环境显式启用礼券和赠币发放，正式钱包查询与扣减不读取此开关。</summary>
        [SerializeField, InspectorName("允许测试发放"), Tooltip("开启后，测试接口可以请求向当前账号发放礼券或赠币。服务端仍须验证环境和权限。")]
        private bool m_TestGrantEnabled;

        /// <summary>保留旧发放指令名，并在首次读取旧配置时迁移发放开关。</summary>
        [SerializeField, HideInInspector, FormerlySerializedAs("m_TestGrantVoucherCmdName")]
        private string m_LegacyTestGrantCommand;

        [SerializeField, HideInInspector]
        private bool m_HasExplicitTestGrantOption;

        /// <summary>是否允许业务通过测试接口请求发放礼券或赠币。</summary>
        public bool TestGrantEnabled => m_TestGrantEnabled;

        [SerializeField, HideInInspector, FormerlySerializedAs("m_GetVoucherListCmdName")]
        private string m_LegacyGetVoucherListRoute;

        /// <summary>钱包查询使用的包内指令名。</summary>
        public string GetVoucherListCmdName => SelectCommandName("ThirdGetVoucherInfo", m_LegacyGetVoucherListRoute);

        [SerializeField, HideInInspector, FormerlySerializedAs("m_DeductVoucherCmdName")]
        private string m_LegacyDeductVoucherRoute;

        /// <summary>扣减代金券或赠币使用的包内指令名。</summary>
        public string DeductVoucherCmdName => SelectCommandName("ThirdGiftVoucherDeduct", m_LegacyDeductVoucherRoute);

        /// <summary>测试发放使用的包内指令名，发放权限独立由 TestGrantEnabled 控制。</summary>
        public string TestGrantVoucherCmdName => SelectCommandName("ThirdGiftVoucherTestGrant", m_LegacyTestGrantCommand);

        /// <summary>当前格式仅使用测试开关，序列化前无需转换。</summary>
        void ISerializationCallbackReceiver.OnBeforeSerialize() => m_HasExplicitTestGrantOption = true;

        /// <summary>旧版本通过填写测试协议启用测试发放，首次读取旧配置时将启用状态转为开关。</summary>
        void ISerializationCallbackReceiver.OnAfterDeserialize()
        {
            if (m_HasExplicitTestGrantOption) return;
            m_HasExplicitTestGrantOption = true;
            if (!string.IsNullOrEmpty(m_LegacyTestGrantCommand))
            {
                m_TestGrantEnabled = true;
            }
        }
    }
}
