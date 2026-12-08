/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  BindKitConfig.cs
 * descrip:   账号绑定 Kit 的启用标记与内置网络指令的只读名称
 ***************************************************************/

using System;
using NovaFramework.Runtime;
using UnityEngine;
using UnityEngine.Serialization;

namespace NovaFramework.Kit.Network.GameBind.Runtime
{
    /// <summary>账号绑定 Kit 的配置类型。配置中心按此类型记录启用状态，协议调用使用包登记的固定指令名。</summary>
    [Serializable]
    public sealed class BindKitConfig : IKitConfig
    {
        /// <summary>旧项目继续使用保存的别名，加载内置指令表后切换为包提供的名称。</summary>
        private static string SelectCommandName(string standardName, string legacyName)
        {
            if (string.IsNullOrWhiteSpace(legacyName) || legacyName == standardName) return standardName;
            var network = FrameworkManagersGroup.GetManager<INetworkManager>();
            return network != null && network.GetNetCmd("TbNetworkCmdsBuiltin") == null ? legacyName : standardName;
        }

        [SerializeField, HideInInspector, FormerlySerializedAs("m_BindCmdName")]
        private string m_LegacyBindRoute;

        /// <summary>绑定第三方账号使用的内置网络指令名。</summary>
        public string BindCmdName => SelectCommandName("GameAccountBind", m_LegacyBindRoute);

        [SerializeField, HideInInspector, FormerlySerializedAs("m_BindingQueryCmdName")]
        private string m_LegacyBindingQueryRoute;

        /// <summary>查询绑定状态使用的内置网络指令名。</summary>
        public string BindingQueryCmdName => SelectCommandName("GameAccountBindingQuery", m_LegacyBindingQueryRoute);

        [SerializeField, HideInInspector, FormerlySerializedAs("m_BindConflictCmdName")]
        private string m_LegacyBindConflictRoute;

        /// <summary>查询绑定冲突使用的内置网络指令名。</summary>
        public string BindConflictCmdName => SelectCommandName("GameAccountBindConflict", m_LegacyBindConflictRoute);

        [SerializeField, HideInInspector, FormerlySerializedAs("m_BindResolveCmdName")]
        private string m_LegacyBindResolveRoute;

        /// <summary>处理绑定冲突使用的内置网络指令名。</summary>
        public string BindResolveCmdName => SelectCommandName("GameAccountBindResolve", m_LegacyBindResolveRoute);

        /// <summary>
        /// ConfigWindow 左树展示的名称。
        /// </summary>
        public string DisplayName => "Bind 账号绑定";

        /// <summary>
        /// 无参构造器；供 ConfigWindow KitConfigScanner 创建当前配置格的 Kit 实例。
        /// </summary>
        public BindKitConfig() { }
    }
}
