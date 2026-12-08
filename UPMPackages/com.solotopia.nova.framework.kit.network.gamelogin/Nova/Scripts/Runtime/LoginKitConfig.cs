/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  LoginKitConfig.cs
 * descrip:   登录 Kit 的启用标记与内置网络指令的只读名称
 ***************************************************************/

using System;
using NovaFramework.Runtime;
using UnityEngine;
using UnityEngine.Serialization;

namespace NovaFramework.Kit.Network.GameLogin.Runtime
{
    /// <summary>登录 Kit 的配置类型。配置中心按此类型记录启用状态，协议调用使用包登记的固定指令名。</summary>
    [Serializable]
    public sealed class LoginKitConfig : IKitConfig
    {
        /// <summary>旧项目继续使用保存的别名，加载内置指令表后切换为包提供的名称。</summary>
        private static string SelectCommandName(string standardName, string legacyName)
        {
            if (string.IsNullOrWhiteSpace(legacyName) || legacyName == standardName) return standardName;
            var network = FrameworkManagersGroup.GetManager<INetworkManager>();
            return network != null && network.GetNetCmd("TbNetworkCmdsBuiltin") == null ? legacyName : standardName;
        }

        [SerializeField, HideInInspector, FormerlySerializedAs("m_CmdName"), FormerlySerializedAs("m_LoginCmdName")]
        private string m_LegacyLoginRoute;

        /// <summary>登录账号使用的内置网络指令名。</summary>
        public string LoginCmdName => SelectCommandName("GameAccountLogin", m_LegacyLoginRoute);

        [SerializeField, HideInInspector, FormerlySerializedAs("m_DeleteCmdName")]
        private string m_LegacyDeleteRoute;

        /// <summary>删除账号使用的内置网络指令名。</summary>
        public string DeleteCmdName => SelectCommandName("GameAccountDelete", m_LegacyDeleteRoute);

        /// <summary>
        /// ConfigWindow 左树展示的名称。
        /// </summary>
        public string DisplayName => "Login 登录";

        /// <summary>
        /// 无参构造器；供 ConfigWindow KitConfigScanner 创建当前配置格的 Kit 实例。
        /// </summary>
        public LoginKitConfig() { }
    }
}
