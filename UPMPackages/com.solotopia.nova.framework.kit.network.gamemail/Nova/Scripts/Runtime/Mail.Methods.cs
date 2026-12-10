/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  Mail.Methods.cs
 * author:    shanmao
 * created:   2026/12/1
 * descrip:   邮件业务网络 Service — 私有方法
 ***************************************************************/

using System.Collections.Generic;
using System.Text;
using Cysharp.Threading.Tasks;
using Google.Protobuf;
using NovaFramework.Runtime;

namespace NovaFramework.Kit.Network.GameMail.Runtime
{
    /// <summary>
    /// 邮件业务网络 Service — 配置解析、参数校验与发送实现。
    /// </summary>
    public sealed partial class Mail
    {
        /// <summary>
        /// 单次批量已读允许的最大邮件数，与服务端约束一致。
        /// </summary>
        private const int c_MaxBatchCount = 100;

        /// <summary>
        /// 单个邮件 ID 允许的最大 UTF-8 字节数，与服务端约束一致。
        /// </summary>
        private const int c_MaxMailIdBytes = 128;

        /// <summary>
        /// 拉取邮件 Kit 配置：确认 ConfigWindow「Kit 配置」已启用 MailKitConfig 并取得固定指令名，未启用时抛 KitConfigMissingException（开发期 fail-fast）。
        /// </summary>
        /// <returns>已配置的 MailKitConfig。</returns>
        private static MailKitConfig ResolveConfig()
        {
            MailKitConfig config = Nova.Config.GetKitConfig<MailKitConfig>();
            if (config == null)
            {
                throw new KitConfigMissingException(typeof(MailKitConfig).FullName);
            }
            return config;
        }

        /// <summary>
        /// 组装 /list 与 /previews 共用的请求并发送；userInfo 为 null 时不写入，由服务端按全 0 处理。
        /// </summary>
        /// <typeparam name="TResp">响应 Proto 类型。</typeparam>
        /// <param name="cmdName">内置网络指令名，由 MailKitConfig 提供。</param>
        /// <param name="limit">本次最多返回条数。</param>
        /// <param name="skip">偏移量，仅 /previews 生效。</param>
        /// <param name="userInfo">玩家存档快照，可为 null。</param>
        /// <param name="parser">响应解析器。</param>
        /// <returns>包含响应数据或错误信息的 NetResponse。</returns>
        private static UniTask<NetResponse<TResp>> SendListAsync<TResp>(
            string cmdName, int limit, int skip, PbRealTimeUserInfo userInfo, MessageParser<TResp> parser)
            where TResp : IMessage<TResp>
        {
            var body = new PbNetMailListReq
            {
                Head = NetBuilder.BuildHeader(),
                Limit = limit,
                Skip = skip,
            };
            if (userInfo != null)
            {
                body.RealtimeUserInfo = userInfo;
            }
            return SendAsync(cmdName, body, parser);
        }

        /// <summary>
        /// 解析指令行并通过 NetService 发送；失败时按错误码输出可读日志。
        /// </summary>
        /// <typeparam name="TReq">请求 Proto 类型。</typeparam>
        /// <typeparam name="TResp">响应 Proto 类型。</typeparam>
        /// <param name="cmdName">内置网络指令名，由 MailKitConfig 提供。</param>
        /// <param name="body">已填充 Head 的请求体。</param>
        /// <param name="parser">响应解析器。</param>
        /// <returns>包含响应数据或错误信息的 NetResponse。</returns>
        private static async UniTask<NetResponse<TResp>> SendAsync<TReq, TResp>(
            string cmdName, TReq body, MessageParser<TResp> parser)
            where TReq : IMessage<TReq>
            where TResp : IMessage<TResp>
        {
            INetworkCmdRow cmdRow = Nova.Network.ResolveNetCmdRow(cmdName);
            NetResponse<TResp> resp = await NetService.SendAsync(cmdRow, body, parser);
            if (!resp.IsSuccess)
            {
                LogMailError(cmdName, resp.ErrorCode, resp.ErrorMessage);
            }
            return resp;
        }

        /// <summary>
        /// 构造客户端参数校验失败的响应，不发起网络请求。
        /// </summary>
        /// <typeparam name="TResp">响应 Proto 类型。</typeparam>
        /// <param name="apiName">接口名，用于日志。</param>
        /// <param name="reason">失败原因。</param>
        /// <returns>错误码为 NetErrorCode.PARAM_ERROR 的失败响应。</returns>
        private static NetResponse<TResp> FailParam<TResp>(string apiName, string reason)
            where TResp : IMessage<TResp>
        {
            Log.Warning(LogTag.Network, "Mail.{0}：参数不合法，未发起请求。{1}", apiName, reason);
            return NetResponse<TResp>.Fail(NetErrorCode.PARAM_ERROR, reason);
        }

        /// <summary>
        /// 校验单个邮件 ID：去除首尾空白后非空，且不超过 128 字节。
        /// </summary>
        /// <param name="mailId">邮件 ID。</param>
        /// <param name="error">不合法时的原因。</param>
        /// <returns>合法返回 true。</returns>
        private static bool ValidateMailId(string mailId, out string error)
        {
            if (string.IsNullOrWhiteSpace(mailId))
            {
                error = "mailId is null or empty";
                return false;
            }
            if (Encoding.UTF8.GetByteCount(mailId.Trim()) > c_MaxMailIdBytes)
            {
                error = "mailId exceeds 128 bytes";
                return false;
            }
            error = null;
            return true;
        }

        /// <summary>
        /// 校验批量邮件 ID：数量 1~100，且每项均通过 <see cref="ValidateMailId"/>。
        /// </summary>
        /// <param name="mailIds">邮件 ID 列表。</param>
        /// <param name="error">不合法时的原因。</param>
        /// <returns>合法返回 true。</returns>
        private static bool ValidateMailIds(IReadOnlyList<string> mailIds, out string error)
        {
            if (mailIds == null || mailIds.Count == 0 || mailIds.Count > c_MaxBatchCount)
            {
                error = "mailIds count must be 1~100";
                return false;
            }
            for (int i = 0; i < mailIds.Count; i++)
            {
                if (!ValidateMailId(mailIds[i], out string itemError))
                {
                    error = Txt.Format("mailIds[{0}]: {1}", i, itemError);
                    return false;
                }
            }
            error = null;
            return true;
        }

        /// <summary>
        /// 校验玩家快照：允许为 null；非 null 时等级、付费、登录时间、注册时间均须非负。
        /// </summary>
        /// <param name="userInfo">玩家存档快照。</param>
        /// <param name="error">不合法时的原因。</param>
        /// <returns>合法返回 true。</returns>
        private static bool ValidateUserInfo(PbRealTimeUserInfo userInfo, out string error)
        {
            if (userInfo != null
                && (userInfo.PlayerLevel < 0 || userInfo.TotalPayment < 0
                    || userInfo.LastLoginAt < 0 || userInfo.RegisterAt < 0))
            {
                error = "userInfo fields must be non-negative";
                return false;
            }
            error = null;
            return true;
        }

        /// <summary>
        /// 按错误码输出可读的失败日志。
        /// </summary>
        /// <param name="cmdName">内置网络指令名，由 MailKitConfig 提供。</param>
        /// <param name="errorCode">错误码。</param>
        /// <param name="errorMessage">错误信息。</param>
        private static void LogMailError(string cmdName, int errorCode, string errorMessage)
        {
            switch (errorCode)
            {
                case MailErrorCode.ErrMailNotFound:
                    Log.Warning(LogTag.Network, "GameMail 错误（{0}）：邮件不存在、已删除或不属于当前玩家（ErrMailNotFound={1}），请从列表首页刷新。msg={2}", cmdName, errorCode, errorMessage);
                    break;
                case MailErrorCode.ErrMailExpired:
                    Log.Warning(LogTag.Network, "GameMail 错误（{0}）：邮件已过期（ErrMailExpired={1}），请从列表首页刷新。msg={2}", cmdName, errorCode, errorMessage);
                    break;
                case MailErrorCode.ErrMailAlreadyReceived:
                    Log.Warning(LogTag.Network, "GameMail 错误（{0}）：奖励已领取或邮件无奖励（ErrMailAlreadyReceived={1}），请按邮件 ID 对账，已入账的不要重复入账。msg={2}", cmdName, errorCode, errorMessage);
                    break;
                case MailErrorCode.ErrOperationNotAllowed:
                    Log.Warning(LogTag.Network, "GameMail 错误（{0}）：操作不符合业务规则（ErrOperationNotAllowed={1}），例如删除未读邮件。msg={2}", cmdName, errorCode, errorMessage);
                    break;
                case MailErrorCode.ErrRateLimited:
                    Log.Warning(LogTag.Network, "GameMail 错误（{0}）：接口限流或存储熔断（ErrRateLimited={1}），请退避后重试；领取结果未知时先按邮件 ID 对账。msg={2}", cmdName, errorCode, errorMessage);
                    break;
                default:
                    Log.Warning(LogTag.Network, "GameMail 错误（{0}）：code={1}，msg={2}", cmdName, errorCode, errorMessage);
                    break;
            }
        }
    }
}
