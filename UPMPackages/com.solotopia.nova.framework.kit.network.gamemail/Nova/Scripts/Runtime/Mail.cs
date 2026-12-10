/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  Mail.cs
 * author:    shanmao
 * created:   2026/12/1
 * descrip:   邮件业务网络 Service，封装摘要/详情/已读/领取/删除协议
 ***************************************************************/

using System.Collections.Generic;
using System.Diagnostics;
using Cysharp.Threading.Tasks;
using NovaFramework.Runtime;

namespace NovaFramework.Kit.Network.GameMail.Runtime
{
    /// <summary>
    /// 邮件业务网络 Service。
    /// 封装玩家邮箱的摘要刷新、所有邮件详情、单封详情、标记已读、领取、一键领取、删除已读、删除全部已读协议，
    /// 通过 NetService.SendAsync 完成 Protobuf 序列化、AES 加密、HTTP 请求及解析全流程。
    /// 只负责协议收发与客户端参数校验，不缓存邮箱、不维护红点、不替业务入账——这些由业务层按响应自行编排。
    /// 身份统一由请求 Header.Uid（当前登录态）识别，调用前须已完成登录。
    /// 通过 Nova.Network.Kit&lt;Mail&gt;() 获取实例，不继承任何基类，无参构造即可使用。
    /// </summary>
    /// <remarks>
    /// 奖励由业务以邮件 ID 为幂等键入账：<see cref="ClaimAsync"/> 成功时按响应 rewards 入账并记录邮件 ID；
    /// 领取失败、抛出异常或结果未知时，用 <see cref="GetDetailAsync"/> 按这封邮件的 ID 对账；调用 <see cref="ClaimAllAsync"/> 后
    /// 用 <see cref="GetAllDetailsAsync"/> 对账；对已领取且未记录的邮件按其 rewards 补入账。领取与对账串行执行，入账保存前不要删除邮件。详见 Mail.md 第 3 节。
    /// </remarks>
    public sealed partial class Mail
    {
        /// <summary>
        /// 分页刷新邮件摘要（不含正文与奖励明细），同时返回未读数（红点）与最近过期时间。
        /// 服务端会先把当前生效且符合玩家条件的配置邮件投递进邮箱，再读取邮箱。
        /// 翻页时下一页 skip = 当前 skip + 本页条数，达到 total 或收到空页时结束；领取/已读/删除后应从 skip=0 重新拉取。
        /// 使用内置指令 GameMailRefreshSummaries。
        /// </summary>
        /// <param name="limit">本页最多条数；&lt;=0 时使用服务端默认值 50，服务端最大 100。</param>
        /// <param name="skip">偏移量，从 0 开始；负数直接返回 PARAM_ERROR，不发请求。</param>
        /// <param name="userInfo">当前玩家存档快照，用于条件邮件筛选；传 null 时各项按 0 参与筛选。</param>
        /// <returns>包含摘要列表、total、total_unread、nearest_expire_at 的 NetResponse。</returns>
        public UniTask<NetResponse<PbNetMailPreviewsResp>> RefreshSummariesAsync(int limit = 0, int skip = 0, PbRealTimeUserInfo userInfo = null)
        {
            if (skip < 0)
            {
                return UniTask.FromResult(FailParam<PbNetMailPreviewsResp>("RefreshSummariesAsync", "skip must be >= 0"));
            }
            if (!ValidateUserInfo(userInfo, out string userInfoError))
            {
                return UniTask.FromResult(FailParam<PbNetMailPreviewsResp>("RefreshSummariesAsync", userInfoError));
            }
            return SendListAsync(ResolveConfig().RefreshSummariesCmdName, limit, skip, userInfo, PbNetMailPreviewsResp.Parser);
        }

        /// <summary>
        /// 查询当前玩家邮箱中所有邮件的详情，包含正文和奖励明细。
        /// 单次返回数量受 <paramref name="limit"/> 限制，邮箱超过本次上限时只返回其中一部分。
        /// 已删除或已过期的邮件不在可查询范围内。
        /// 服务端会先把当前生效且符合玩家条件的配置邮件投递进邮箱，再读取邮箱。
        /// 邮箱界面建议用 <see cref="RefreshSummariesAsync"/> + <see cref="GetDetailAsync"/>；本接口主要用于按邮件 ID 对账。
        /// 使用内置指令 GameMailGetAllDetails。
        /// </summary>
        /// <param name="limit">单次最多返回的邮件数。小于或等于 0 时默认取 50 封，单次最多取 100 封。</param>
        /// <param name="userInfo">当前玩家存档快照，用于条件邮件筛选；传 null 时各项按 0 参与筛选。</param>
        /// <returns>包含本次返回邮件详情的 NetResponse。</returns>
        public UniTask<NetResponse<PbNetMailListResp>> GetAllDetailsAsync(int limit = 0, PbRealTimeUserInfo userInfo = null)
        {
            if (!ValidateUserInfo(userInfo, out string userInfoError))
            {
                return UniTask.FromResult(FailParam<PbNetMailListResp>("GetAllDetailsAsync", userInfoError));
            }
            return SendListAsync(ResolveConfig().GetAllDetailsCmdName, limit, 0, userInfo, PbNetMailListResp.Parser);
        }

        /// <summary>
        /// 按 ID 查看一封邮件的详情（正文与奖励明细）；查看后已读状态保持原值（有奖励的邮件查看后仍为未读，领取成功才变已读）。
        /// 使用内置指令 GameMailGetDetail。
        /// </summary>
        /// <param name="mailId">邮件 ID，取自摘要或详情中的 id。</param>
        /// <returns>包含完整邮件视图的 NetResponse。</returns>
        public UniTask<NetResponse<PbNetMailDetailResp>> GetDetailAsync(string mailId)
        {
            if (!ValidateMailId(mailId, out string error))
            {
                return UniTask.FromResult(FailParam<PbNetMailDetailResp>("GetDetailAsync", error));
            }
            var body = new PbNetMailDetailReq
            {
                Head = NetBuilder.BuildHeader(),
                MailId = mailId,
            };
            return SendAsync(ResolveConfig().GetDetailCmdName, body, PbNetMailDetailResp.Parser);
        }

        /// <summary>
        /// 把单封无奖励邮件标记为已读。传入有奖励的邮件时服务端成功返回但跳过（有奖励邮件需领取才会变已读）。
        /// 使用内置指令 GameMailMarkAsRead。
        /// </summary>
        /// <param name="mailId">邮件 ID。</param>
        /// <returns>成功时只含响应头的 NetResponse；以重新拉取的列表状态为准。</returns>
        public UniTask<NetResponse<PbNetMailOperationResp>> MarkAsReadAsync(string mailId)
        {
            if (!ValidateMailId(mailId, out string error))
            {
                return UniTask.FromResult(FailParam<PbNetMailOperationResp>("MarkAsReadAsync", error));
            }
            var body = new PbNetMailOperationReq
            {
                Head = NetBuilder.BuildHeader(),
                MailId = mailId,
            };
            return SendAsync(ResolveConfig().MarkAsReadCmdName, body, PbNetMailOperationResp.Parser);
        }

        /// <summary>
        /// 批量把无奖励邮件标记为已读。数量须为 1~100，服务端会去除首尾空白并去重；
        /// 有奖励、已读、不存在、已删除或已过期的目标会被跳过。
        /// 使用内置指令 GameMailMarkAsRead。
        /// </summary>
        /// <param name="mailIds">邮件 ID 列表。</param>
        /// <returns>成功时只含响应头的 NetResponse；以重新拉取的列表状态为准。</returns>
        public UniTask<NetResponse<PbNetMailOperationResp>> MarkAsReadAsync(IReadOnlyList<string> mailIds)
        {
            if (!ValidateMailIds(mailIds, out string error))
            {
                return UniTask.FromResult(FailParam<PbNetMailOperationResp>("MarkAsReadAsync", error));
            }
            var body = new PbNetMailOperationReq
            {
                Head = NetBuilder.BuildHeader(),
            };
            for (int i = 0; i < mailIds.Count; i++)
            {
                body.MailIds.Add(mailIds[i]);
            }
            return SendAsync(ResolveConfig().MarkAsReadCmdName, body, PbNetMailOperationResp.Parser);
        }

        /// <summary>
        /// 手动领取单封邮件的奖励；成功时服务端原子地置为已读 + 已领取，并通过 rewards 返回本次领取的奖励。
        /// <c>no_auto_claim=true</c> 的邮件也可以手动领取；重复领取或领取无奖励邮件（无奖励邮件投递时 claimed 即为 true）返回 <see cref="MailErrorCode.ErrMailAlreadyReceived"/>。
        /// 成功时按 rewards 入账并记录邮件 ID；失败（含已领取、抛出异常和结果未知）时用 <see cref="GetDetailAsync"/> 按这封邮件的 ID 对账补入账。
        /// 使用内置指令 GameMailClaim。
        /// </summary>
        /// <param name="mailId">邮件 ID。</param>
        /// <returns>成功时 Data.Rewards 为本次领取的奖励。</returns>
        public async UniTask<NetResponse<PbNetMailOperationResp>> ClaimAsync(string mailId)
        {
            Stopwatch stopwatch = Stopwatch.StartNew();
            try
            {
                NetResponse<PbNetMailOperationResp> response;
                if (!ValidateMailId(mailId, out string error))
                {
                    response = FailParam<PbNetMailOperationResp>("ClaimAsync", error);
                }
                else
                {
                    var body = new PbNetMailOperationReq
                    {
                        Head = NetBuilder.BuildHeader(),
                        MailId = mailId,
                    };
                    response = await SendAsync(ResolveConfig().ClaimCmdName, body, PbNetMailOperationResp.Parser);
                }
                TrackClaim(mailId, response, stopwatch.ElapsedMilliseconds);
                return response;
            }
            catch
            {
                TrackClaim(mailId, null, stopwatch.ElapsedMilliseconds);
                throw;
            }
        }

        /// <summary>
        /// 一键领取当前可自动领取的奖励：每次最多处理 100 封已投递、有效、有奖励、未领取且 <c>no_auto_claim=false</c> 的邮件。
        /// 成功时 rewards 已按道具 id 合并数量，unclaimable_mail_ids 为因并发状态变化被跳过的邮件；无可领邮件时成功返回空结果。
        /// rewards 无法对应到具体邮件，只用于展示；调用后无论成功、失败还是抛出异常，都用 <see cref="GetAllDetailsAsync"/> 按邮件 ID 对账入账。
        /// 使用内置指令 GameMailClaimAll。
        /// </summary>
        /// <returns>成功时 Data.Rewards 为本次合并后的领取奖励。</returns>
        public async UniTask<NetResponse<PbNetMailClaimAllResp>> ClaimAllAsync()
        {
            Stopwatch stopwatch = Stopwatch.StartNew();
            try
            {
                var body = new PbNetMailAllOperationReq
                {
                    Head = NetBuilder.BuildHeader(),
                };
                NetResponse<PbNetMailClaimAllResp> response = await SendAsync(ResolveConfig().ClaimAllCmdName, body, PbNetMailClaimAllResp.Parser);
                TrackClaimAll(response, stopwatch.ElapsedMilliseconds);
                return response;
            }
            catch
            {
                TrackClaimAll(null, stopwatch.ElapsedMilliseconds);
                throw;
            }
        }

        /// <summary>
        /// 按 ID 删除指定的一封已读邮件；删除前先确认这封邮件的奖励已入账（见 Mail.md 第 3 节）。删除未读邮件返回 <see cref="MailErrorCode.ErrOperationNotAllowed"/>。
        /// 使用内置指令 GameMailDeleteRead。
        /// </summary>
        /// <param name="mailId">邮件 ID。</param>
        /// <returns>成功时只含响应头的 NetResponse。</returns>
        public async UniTask<NetResponse<PbNetMailOperationResp>> DeleteReadAsync(string mailId)
        {
            Stopwatch stopwatch = Stopwatch.StartNew();
            try
            {
                NetResponse<PbNetMailOperationResp> response;
                if (!ValidateMailId(mailId, out string error))
                {
                    response = FailParam<PbNetMailOperationResp>("DeleteReadAsync", error);
                }
                else
                {
                    var body = new PbNetMailOperationReq
                    {
                        Head = NetBuilder.BuildHeader(),
                        MailId = mailId,
                    };
                    response = await SendAsync(ResolveConfig().DeleteReadCmdName, body, PbNetMailOperationResp.Parser);
                }
                TrackDeleteRead(mailId, response, stopwatch.ElapsedMilliseconds);
                return response;
            }
            catch
            {
                TrackDeleteRead(mailId, null, stopwatch.ElapsedMilliseconds);
                throw;
            }
        }

        /// <summary>
        /// 删除所有有效的已读邮件，未读邮件保留。删除范围可能超过本次查到的邮件，确认全部已读邮件都已入账后再调用。
        /// 使用内置指令 GameMailDeleteAllRead。
        /// </summary>
        /// <returns>成功时 Data.DeletedCount 为本次实际删除数量，可为 0。</returns>
        public async UniTask<NetResponse<PbNetMailDeleteAllReadResp>> DeleteAllReadAsync()
        {
            Stopwatch stopwatch = Stopwatch.StartNew();
            try
            {
                var body = new PbNetMailAllOperationReq
                {
                    Head = NetBuilder.BuildHeader(),
                };
                NetResponse<PbNetMailDeleteAllReadResp> response = await SendAsync(ResolveConfig().DeleteAllReadCmdName, body, PbNetMailDeleteAllReadResp.Parser);
                TrackDeleteAllRead(response, stopwatch.ElapsedMilliseconds);
                return response;
            }
            catch
            {
                TrackDeleteAllRead(null, stopwatch.ElapsedMilliseconds);
                throw;
            }
        }
    }
}
