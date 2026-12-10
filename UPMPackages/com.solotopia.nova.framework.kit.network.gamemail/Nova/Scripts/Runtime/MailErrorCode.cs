/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  MailErrorCode.cs
 * author:    shanmao
 * created:   2026/12/1
 * descrip:   邮件业务错误码常量
 ***************************************************************/

namespace NovaFramework.Kit.Network.GameMail.Runtime
{
    /// <summary>
    /// 邮件业务错误码常量。
    /// 21000~21999 为服务端邮件模块专用号段；1003/1004/1500/1600/10400 是服务端各模块共用的公共码，沿用统一值。
    /// 服务端原样返回，经 NetService 透传到 <see cref="NovaFramework.Runtime.NetResponse{T}.ErrorCode"/>，业务侧用本类常量与 ErrorCode 比对。
    /// 请求格式（1000/1001）、数据库（5001）等通用错误码见 <see cref="NovaFramework.Runtime.NetErrorCode"/>；
    /// 玩家不存在、账号已删除等账号类错误码见 GameLogin 的 LoginErrorCode，交给现有登录流程处理。
    /// </summary>
    public static class MailErrorCode
    {
        /// <summary>
        /// 成功。
        /// </summary>
        public const int OK = 0;

        /// <summary>
        /// 业务参数不合法，例如 mail_ids 数量超出 1~100、某项为空或超过 128 字节。
        /// </summary>
        public const int ErrInvalidParam = 1003;

        /// <summary>
        /// 请求头身份与当前登录身份不一致。
        /// </summary>
        public const int ErrIdentityMismatch = 1004;

        /// <summary>
        /// 操作不符合业务规则，例如删除未读邮件。服务端公共码，根据最新状态更新按钮。
        /// </summary>
        public const int ErrOperationNotAllowed = 1500;

        /// <summary>
        /// 邮件接口限流或存储熔断（服务端公共码）。固定间隔或指数退避后重试；领取操作按结果未知处理，先按邮件 ID 对账。
        /// </summary>
        public const int ErrRateLimited = 1600;

        /// <summary>
        /// 设备已被顶号，交给登录流程处理。
        /// </summary>
        public const int ErrKicked = 10400;

        /// <summary>
        /// 邮件不存在、已删除或不属于当前玩家。从列表首页刷新。
        /// </summary>
        public const int ErrMailNotFound = 21001;

        /// <summary>
        /// 邮件已过期。从列表首页刷新；过期记录被清理后也可能返回 <see cref="ErrMailNotFound"/>。
        /// </summary>
        public const int ErrMailExpired = 21002;

        /// <summary>
        /// 邮件奖励已领取：重复领取，或领取无奖励邮件（无奖励邮件投递时 claimed 即为 true）。按邮件 ID 对账：已入账的不再入账，未入账的补入账。
        /// </summary>
        public const int ErrMailAlreadyReceived = 21003;

        /// <summary>
        /// 邮件已读。服务端预留，当前接口不返回：标记已读会直接跳过已读邮件并返回成功。
        /// </summary>
        public const int ErrMailAlreadyRead = 21004;
    }
}
