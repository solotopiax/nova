/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  MailKitConfig.cs
 * author:    shanmao
 * created:   2026/12/1
 * descrip:   邮件 Kit 的启用标记与内置网络指令的只读名称
 ***************************************************************/

using System;
using NovaFramework.Runtime;

namespace NovaFramework.Kit.Network.GameMail.Runtime
{
    /// <summary>邮件 Kit 的配置类型。配置中心按此类型记录启用状态，协议调用使用包登记的固定指令名。</summary>
    [Serializable]
    public sealed class MailKitConfig : IKitConfig
    {
        /// <summary>分页刷新邮件摘要和未读数使用的内置网络指令名。</summary>
        public string RefreshSummariesCmdName => "GameMailRefreshSummaries";

        /// <summary>查询当前玩家邮箱中所有邮件的详情（含正文和奖励明细）使用的内置网络指令名。</summary>
        public string GetAllDetailsCmdName => "GameMailGetAllDetails";

        /// <summary>按 ID 查看一封邮件详情使用的内置网络指令名。</summary>
        public string GetDetailCmdName => "GameMailGetDetail";

        /// <summary>把无奖励邮件标记为已读使用的内置网络指令名（单封与批量共用）。</summary>
        public string MarkAsReadCmdName => "GameMailMarkAsRead";

        /// <summary>领取单封邮件奖励使用的内置网络指令名。</summary>
        public string ClaimCmdName => "GameMailClaim";

        /// <summary>一键领取全部可自动领取奖励使用的内置网络指令名。</summary>
        public string ClaimAllCmdName => "GameMailClaimAll";

        /// <summary>按 ID 删除指定的一封已读邮件使用的内置网络指令名。</summary>
        public string DeleteReadCmdName => "GameMailDeleteRead";

        /// <summary>删除所有有效的已读邮件使用的内置网络指令名。</summary>
        public string DeleteAllReadCmdName => "GameMailDeleteAllRead";

        /// <summary>
        /// ConfigWindow 左树展示的名称。
        /// </summary>
        public string DisplayName => "Mail 邮件";

        /// <summary>
        /// 无参构造器；供 ConfigWindow KitConfigScanner 创建当前配置格的 Kit 实例。
        /// </summary>
        public MailKitConfig() { }
    }
}
