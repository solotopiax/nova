/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  Mail.Track.cs
 * author:    shanmao
 * created:   2026/12/9
 * descrip:   GameMail 领取与删除的请求结果埋点
 ***************************************************************/

using System;
using System.Collections.Generic;
using Google.Protobuf;
using NovaFramework.Runtime;

namespace NovaFramework.Kit.Network.GameMail.Runtime
{
    /// <summary>
    /// 邮件业务网络 Service — 埋点。
    /// 只记录 Kit 知道结果的请求：领取、一键领取、删除已读、删除全部已读；奖励是否最终入账由业务在入账处记录。
    /// 通过框架 ITrackPlugin 分发，未装统计插件时不上报，单个插件异常被隔离，不影响邮件操作。
    /// </summary>
    public sealed partial class Mail
    {
        /// <summary>
        /// 埋点结果：成功。
        /// </summary>
        private const string c_ResultSuccess = "success";

        /// <summary>
        /// 埋点结果：服务端返回已领取（重复领取）。
        /// </summary>
        private const string c_ResultAlreadyReceived = "already_received";

        /// <summary>
        /// 埋点结果：请求失败（含客户端参数校验失败）。
        /// </summary>
        private const string c_ResultFailed = "failed";

        /// <summary>
        /// 埋点结果：调用抛出异常，错误码记为 -1。
        /// </summary>
        private const string c_ResultException = "exception";

        /// <summary>
        /// 上报单封领取结果。
        /// </summary>
        /// <param name="mailId">邮件 ID。</param>
        /// <param name="response">领取响应；为 null 时按异常上报。</param>
        /// <param name="durationMilliseconds">调用耗时，单位毫秒。</param>
        private static void TrackClaim(string mailId, NetResponse<PbNetMailOperationResp> response, long durationMilliseconds)
        {
            string result = ResolveResult(response);
            if (response != null && !response.IsSuccess && response.ErrorCode == MailErrorCode.ErrMailAlreadyReceived)
            {
                result = c_ResultAlreadyReceived;
            }
            var properties = new Dictionary<string, object>
            {
                { MailTrackFields.ClaimMailId, mailId ?? string.Empty },
                { MailTrackFields.ClaimResult, result },
                { MailTrackFields.ClaimErrorCode, ResolveErrorCode(response) },
                { MailTrackFields.ClaimRewardKinds, response != null && response.IsSuccess && response.Data != null ? response.Data.Rewards.Count : 0 },
                { MailTrackFields.ClaimDurationMs, NormalizeDuration(durationMilliseconds) },
            };
            WithTrackPlugin(trackPlugin => trackPlugin.TrackEvent(MailTrackEvents.Claim, properties));
        }

        /// <summary>
        /// 上报一键领取结果。
        /// </summary>
        /// <param name="response">一键领取响应；为 null 时按异常上报。</param>
        /// <param name="durationMilliseconds">调用耗时，单位毫秒。</param>
        private static void TrackClaimAll(NetResponse<PbNetMailClaimAllResp> response, long durationMilliseconds)
        {
            bool hasData = response != null && response.IsSuccess && response.Data != null;
            var properties = new Dictionary<string, object>
            {
                { MailTrackFields.ClaimAllResult, ResolveResult(response) },
                { MailTrackFields.ClaimAllErrorCode, ResolveErrorCode(response) },
                { MailTrackFields.ClaimAllRewardKinds, hasData ? response.Data.Rewards.Count : 0 },
                { MailTrackFields.ClaimAllUnclaimableCount, hasData ? response.Data.UnclaimableMailIds.Count : 0 },
                { MailTrackFields.ClaimAllDurationMs, NormalizeDuration(durationMilliseconds) },
            };
            WithTrackPlugin(trackPlugin => trackPlugin.TrackEvent(MailTrackEvents.ClaimAll, properties));
        }

        /// <summary>
        /// 上报单封删除已读结果。
        /// </summary>
        /// <param name="mailId">邮件 ID。</param>
        /// <param name="response">删除响应；为 null 时按异常上报。</param>
        /// <param name="durationMilliseconds">调用耗时，单位毫秒。</param>
        private static void TrackDeleteRead(string mailId, NetResponse<PbNetMailOperationResp> response, long durationMilliseconds)
        {
            var properties = new Dictionary<string, object>
            {
                { MailTrackFields.DeleteReadMailId, mailId ?? string.Empty },
                { MailTrackFields.DeleteReadResult, ResolveResult(response) },
                { MailTrackFields.DeleteReadErrorCode, ResolveErrorCode(response) },
                { MailTrackFields.DeleteReadDurationMs, NormalizeDuration(durationMilliseconds) },
            };
            WithTrackPlugin(trackPlugin => trackPlugin.TrackEvent(MailTrackEvents.DeleteRead, properties));
        }

        /// <summary>
        /// 上报删除全部已读结果。
        /// </summary>
        /// <param name="response">删除响应；为 null 时按异常上报。</param>
        /// <param name="durationMilliseconds">调用耗时，单位毫秒。</param>
        private static void TrackDeleteAllRead(NetResponse<PbNetMailDeleteAllReadResp> response, long durationMilliseconds)
        {
            long deleted = response != null && response.IsSuccess && response.Data != null ? response.Data.DeletedCount : 0L;
            var properties = new Dictionary<string, object>
            {
                { MailTrackFields.DeleteAllReadResult, ResolveResult(response) },
                { MailTrackFields.DeleteAllReadErrorCode, ResolveErrorCode(response) },
                { MailTrackFields.DeleteAllReadDeletedCount, (int)Math.Min(int.MaxValue, Math.Max(0L, deleted)) },
                { MailTrackFields.DeleteAllReadDurationMs, NormalizeDuration(durationMilliseconds) },
            };
            WithTrackPlugin(trackPlugin => trackPlugin.TrackEvent(MailTrackEvents.DeleteAllRead, properties));
        }

        /// <summary>
        /// 把响应转换为埋点结果：null 为 exception，成功为 success，其余为 failed。
        /// </summary>
        /// <typeparam name="TResp">响应 Proto 类型。</typeparam>
        /// <param name="response">响应。</param>
        /// <returns>埋点结果字符串。</returns>
        private static string ResolveResult<TResp>(NetResponse<TResp> response)
            where TResp : IMessage<TResp>
        {
            if (response == null)
            {
                return c_ResultException;
            }
            return response.IsSuccess ? c_ResultSuccess : c_ResultFailed;
        }

        /// <summary>
        /// 取埋点错误码：成功为 0，失败取 NetResponse.ErrorCode，异常为 -1。
        /// </summary>
        /// <typeparam name="TResp">响应 Proto 类型。</typeparam>
        /// <param name="response">响应。</param>
        /// <returns>错误码。</returns>
        private static int ResolveErrorCode<TResp>(NetResponse<TResp> response)
            where TResp : IMessage<TResp>
        {
            if (response == null)
            {
                return -1;
            }
            return response.IsSuccess ? 0 : response.ErrorCode;
        }

        /// <summary>
        /// 把耗时规整为非负 int 毫秒。
        /// </summary>
        /// <param name="durationMilliseconds">耗时，单位毫秒。</param>
        /// <returns>非负毫秒数。</returns>
        private static int NormalizeDuration(long durationMilliseconds)
            => (int)Math.Min(int.MaxValue, Math.Max(0L, durationMilliseconds));

        /// <summary>
        /// 向所有已注册的 ITrackPlugin 分发；未装插件时直接返回，单个插件异常只记日志。
        /// </summary>
        /// <param name="action">对单个插件执行的上报动作。</param>
        private static void WithTrackPlugin(Action<ITrackPlugin> action)
        {
            try
            {
                if (Nova.SDK == null)
                {
                    return;
                }

                IReadOnlyList<ITrackPlugin> trackPlugins = Nova.SDK.GetAll<ITrackPlugin>();
                for (int i = 0; i < trackPlugins.Count; i++)
                {
                    try
                    {
                        action(trackPlugins[i]);
                    }
                    catch (Exception exception)
                    {
                        Log.Warning(LogTag.SDK, "GameMail 单个埋点插件上报异常（已隔离）：{0}", exception);
                    }
                }
            }
            catch (Exception exception)
            {
                Log.Warning(LogTag.SDK, "GameMail 埋点上报异常（已隔离）：{0}", exception);
            }
        }
    }
}
