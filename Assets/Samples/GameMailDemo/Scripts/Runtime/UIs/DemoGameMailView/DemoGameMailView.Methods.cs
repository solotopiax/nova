/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  DemoGameMailView.Methods.cs
 * author:    nova-create-sample
 * created:   2026/12/01
 * descrip:   GameMail Kit 演示 View — 私有方法
 *            演示 GameMail 邮箱 9 个公开接口，先登录取得 UID 再调用。
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.Text;
using Cysharp.Threading.Tasks;
using Google.Protobuf.Collections;
using NovaFramework.Kit.Network.GameLogin.Runtime;
using NovaFramework.Kit.Network.GameMail.Runtime;
using NovaFramework.Runtime;
using TMPro;

namespace NovaFramework.Kit.Network.GameMail.Samples.Runtime
{
    /// <summary>
    /// GameMail Kit 演示 View 的私有方法。
    /// </summary>
    public sealed partial class DemoGameMailView
    {
        /// <summary>
        /// 摘要分页大小。
        /// </summary>
        private const int c_PageSize = 20;

        /// <summary>
        /// 摘要列表中的一封邮件，只保留演示需要的状态。
        /// </summary>
        private readonly struct PreviewEntry
        {
            /// <summary>
            /// 邮件 ID。
            /// </summary>
            public readonly string Id;

            /// <summary>
            /// 是否带奖励。
            /// </summary>
            public readonly bool HasReward;

            /// <summary>
            /// 是否已读。
            /// </summary>
            public readonly bool Read;

            /// <summary>
            /// 构造摘要条目。
            /// </summary>
            /// <param name="id">邮件 ID。</param>
            /// <param name="hasReward">是否带奖励。</param>
            /// <param name="read">是否已读。</param>
            public PreviewEntry(string id, bool hasReward, bool read)
            {
                Id = id;
                HasReward = hasReward;
                Read = read;
            }
        }

        /// <summary>
        /// 登录按钮点击回调。
        /// </summary>
        private void OnLoginButtonClick()
        {
            LoginAsync().Forget();
        }

        /// <summary>
        /// 刷新摘要按钮点击回调。
        /// </summary>
        private void OnRefreshSummariesButtonClick()
        {
            RefreshSummariesAsync().Forget();
        }

        /// <summary>
        /// 查询所有邮件的详情按钮点击回调。
        /// </summary>
        private void OnGetAllDetailsButtonClick()
        {
            GetAllDetailsAsync().Forget();
        }

        /// <summary>
        /// 查看详情按钮点击回调。
        /// </summary>
        private void OnGetDetailButtonClick()
        {
            GetDetailAsync().Forget();
        }

        /// <summary>
        /// 单封已读按钮点击回调。
        /// </summary>
        private void OnMarkAsReadButtonClick()
        {
            MarkAsReadAsync().Forget();
        }

        /// <summary>
        /// 批量已读按钮点击回调。
        /// </summary>
        private void OnMarkAsReadBatchButtonClick()
        {
            MarkAsReadBatchAsync().Forget();
        }

        /// <summary>
        /// 领取按钮点击回调。
        /// </summary>
        private void OnClaimButtonClick()
        {
            ClaimAsync().Forget();
        }

        /// <summary>
        /// 一键领取按钮点击回调。
        /// </summary>
        private void OnClaimAllButtonClick()
        {
            ClaimAllAsync().Forget();
        }

        /// <summary>
        /// 删除按钮点击回调。
        /// </summary>
        private void OnDeleteReadButtonClick()
        {
            DeleteReadAsync().Forget();
        }

        /// <summary>
        /// 删除全部已读按钮点击回调。
        /// </summary>
        private void OnDeleteAllReadButtonClick()
        {
            DeleteAllReadAsync().Forget();
        }

        /// <summary>
        /// 登录：uid 为空时按设备登录游客，非空时作为候选 UID 登录。
        /// 填了与当前不同的 UID 时先 Clear() 清掉登录态，否则请求头仍带旧 UID，服务端返回 10012。
        /// 成功后作废旧账号的摘要缓存与进行中请求的回包，并对账一次，补上“入账后、保存前退出”的奖励。
        /// </summary>
        private async UniTaskVoid LoginAsync()
        {
            string uid = ReadInput(m_UidInput);
            string currentUid = CurrentUid();
            if (!string.IsNullOrEmpty(uid) && !string.IsNullOrEmpty(currentUid) && uid != currentUid)
            {
                Nova.Network.Kit<Login>().Clear();
                ResetPreviewCache();
                AppendFeedback($"切换账号：先 Kit<Login>().Clear() 清掉当前 UID={currentUid}，否则请求头仍带旧 UID，服务端会返回 10012。");
            }

            int generation = m_Generation;
            AppendFeedback($"Nova.Network.Kit<Login>().Async(\"{uid}\", \"\", false) → 登录中...");

            NetResponse<PbNetLoginResp> resp = await Nova.Network.Kit<Login>().Async(uid, string.Empty, false);
            if (resp.IsSuccess)
            {
                // 登录成功就按 SDK 当前 UID 登记待对账，不管发起登录的页面是否已经关闭
                s_PendingReconcileUid = CurrentUid();
            }
            if (generation != m_Generation)
            {
                // 登录回包前关页或又发起了新登录：交给当前打开的邮箱页补跑
                KickPendingReconcile();
                return;
            }
            if (!resp.IsSuccess)
            {
                AppendFeedback($"登录失败，ErrorCode={resp.ErrorCode}, ErrorMessage={resp.ErrorMessage}", FeedbackLevel.Error);
                return;
            }

            ResetPreviewCache();
            string responseUid = resp.Data != null ? resp.Data.Uid : string.Empty;
            AppendFeedback($"登录成功，UID={responseUid}，可以拉取邮件了。", FeedbackLevel.Success);
            AppendFeedback($"  演示背包：{FormatInventory(LoadInventory(CurrentUid()))}");

            RunPendingReconcileAsync().Forget();
        }

        /// <summary>
        /// 执行登录后待补的对账。上一个账号的领取、对账或删除还没返回时先不跑，
        /// 由 <see cref="EndClaim"/> 在那次操作结束后再触发；界面关闭时留到下次打开。
        /// 待补标记按 UID 放在静态字段里，对账完成并保存后才清除：登录或对账在途时关页，新页面打开或旧请求返回时接着补跑；
        /// 同一页面里请求失败时不立即重试，留到下次打开或下一次操作结束。
        /// </summary>
        private async UniTaskVoid RunPendingReconcileAsync()
        {
            string uid = CurrentUid();
            if (!m_IsOpen || string.IsNullOrEmpty(uid) || s_PendingReconcileUid != uid)
            {
                return;
            }
            if (s_IsClaiming)
            {
                AppendFeedback("上一次领取、对账或删除尚未返回，结束后自动对账当前账号。", FeedbackLevel.Warn);
                return;
            }

            s_IsClaiming = true;
            int generation = m_Generation;
            bool completed = false;
            try
            {
                completed = await ReconcileAsync("登录后");
            }
            finally
            {
                s_IsClaiming = false;
                if (completed && s_PendingReconcileUid == uid)
                {
                    s_PendingReconcileUid = null;
                }
                // 完成时看期间是否有新账号登录；回包因重新登录或关页重开作废时交给当前打开的页面接着补跑
                if (completed || generation != m_Generation)
                {
                    KickPendingReconcile();
                }
            }
        }

        /// <summary>
        /// 拉取第一页摘要：打印未读数、总数、最早过期时间与每封邮件状态，并缓存为当前账号的摘要，供后续操作取默认邮件。
        /// </summary>
        private async UniTaskVoid RefreshSummariesAsync()
        {
            int generation = m_Generation;
            string uid = CurrentUid();
            AppendFeedback($"RefreshSummariesAsync(limit={c_PageSize}, skip=0, userInfo=演示快照) → 拉取中...");
            NetResponse<PbNetMailPreviewsResp> resp = await Nova.Network.Kit<Mail>().RefreshSummariesAsync(c_PageSize, 0, BuildDemoUserInfo());
            if (IsStale(generation, uid, "刷新摘要"))
            {
                return;
            }
            if (!resp.IsSuccess)
            {
                AppendError("刷新摘要", resp.ErrorCode, resp.ErrorMessage);
                return;
            }

            m_LastPreviews.Clear();
            m_LastPreviewsUid = uid;
            PbNetMailPreviewsResp data = resp.Data;
            AppendFeedback($"刷新摘要成功：total={data.Total}，未读数 total_unread={data.TotalUnread}，最早过期 nearest_expire_at={data.NearestExpireAt}", FeedbackLevel.Success);
            foreach (PbMailPreview mail in data.Mails)
            {
                m_LastPreviews.Add(new PreviewEntry(mail.Id, mail.HasReward, mail.Read));
                AppendFeedback($"  [{mail.Id}] {mail.Title} | 奖励={mail.HasReward} 已读={mail.Read} 已领={mail.Claimed} 特殊={mail.Special} 不参与一键领取={mail.NoAutoClaim} 过期={mail.ExpireAt}");
            }
            if (data.Mails.Count == 0)
            {
                AppendFeedback("  邮箱为空：可在后台“游戏基础 → 邮件”给当前 UID 发送测试邮件。");
            }
        }

        /// <summary>
        /// 查询所有邮件的详情：打印正文与奖励。
        /// </summary>
        private async UniTaskVoid GetAllDetailsAsync()
        {
            int generation = m_Generation;
            string uid = CurrentUid();
            AppendFeedback($"GetAllDetailsAsync(limit={c_PageSize}, userInfo=演示快照) → 拉取中...");
            NetResponse<PbNetMailListResp> resp = await Nova.Network.Kit<Mail>().GetAllDetailsAsync(c_PageSize, BuildDemoUserInfo());
            if (IsStale(generation, uid, "查询所有邮件的详情"))
            {
                return;
            }
            if (!resp.IsSuccess)
            {
                AppendError("查询所有邮件的详情", resp.ErrorCode, resp.ErrorMessage);
                return;
            }

            AppendFeedback($"查询所有邮件的详情成功：本次返回 {resp.Data.Mails.Count} 封。", FeedbackLevel.Success);
            foreach (PbMailItem mail in resp.Data.Mails)
            {
                AppendFeedback($"  [{mail.Id}] {mail.Title}：{mail.Content} | 奖励={FormatRewards(mail.Rewards)} 已领={mail.Claimed}");
            }
        }

        /// <summary>
        /// 查看详情：不会改变已读状态。
        /// </summary>
        private async UniTaskVoid GetDetailAsync()
        {
            if (!TryResolveMailId(out string mailId))
            {
                return;
            }

            int generation = m_Generation;
            string uid = CurrentUid();
            AppendFeedback($"GetDetailAsync(\"{mailId}\") → 拉取中...");
            NetResponse<PbNetMailDetailResp> resp = await Nova.Network.Kit<Mail>().GetDetailAsync(mailId);
            if (IsStale(generation, uid, "查看详情"))
            {
                return;
            }
            if (!resp.IsSuccess)
            {
                AppendError("查看详情", resp.ErrorCode, resp.ErrorMessage);
                return;
            }

            PbMailItem mail = resp.Data.Mail;
            AppendFeedback($"详情：{mail.Title}（发件人：{mail.FromName}）", FeedbackLevel.Success);
            AppendFeedback($"  正文：{mail.Content}");
            AppendFeedback($"  奖励：{FormatRewards(mail.Rewards)}；已领={mail.Claimed}；自定义数据：{mail.CustomData}");
            AppendFeedback(mail.HasReward && !mail.Claimed
                ? "  这是一封未领取的奖励邮件：查看后仍为未读，领取成功才会变成已读。"
                : "  无奖励邮件可以点“已读”。");
        }

        /// <summary>
        /// 单封已读：有奖励的邮件会被服务端跳过。
        /// </summary>
        private async UniTaskVoid MarkAsReadAsync()
        {
            if (!TryResolveMailId(out string mailId))
            {
                return;
            }

            int generation = m_Generation;
            string uid = CurrentUid();
            AppendFeedback($"MarkAsReadAsync(\"{mailId}\") → 标记中...");
            NetResponse<PbNetMailOperationResp> resp = await Nova.Network.Kit<Mail>().MarkAsReadAsync(mailId);
            if (IsStale(generation, uid, "标记已读"))
            {
                return;
            }
            if (!resp.IsSuccess)
            {
                AppendError("标记已读", resp.ErrorCode, resp.ErrorMessage);
                return;
            }
            AppendFeedback("已读请求成功（有奖励的邮件会被跳过）；请重新刷新摘要核对状态。", FeedbackLevel.Success);
        }

        /// <summary>
        /// 批量已读：取当前账号最近一次摘要中无奖励且未读的邮件。
        /// </summary>
        private async UniTaskVoid MarkAsReadBatchAsync()
        {
            var ids = new List<string>();
            if (HasPreviewCache())
            {
                foreach (PreviewEntry entry in m_LastPreviews)
                {
                    if (!entry.HasReward && !entry.Read)
                    {
                        ids.Add(entry.Id);
                    }
                }
            }
            if (ids.Count == 0)
            {
                AppendFeedback("当前账号最近一次摘要中没有无奖励的未读邮件；请先刷新摘要。", FeedbackLevel.Warn);
                return;
            }

            int generation = m_Generation;
            string uid = CurrentUid();
            AppendFeedback($"MarkAsReadAsync(mailIds × {ids.Count}) → 标记中...");
            NetResponse<PbNetMailOperationResp> resp = await Nova.Network.Kit<Mail>().MarkAsReadAsync(ids);
            if (IsStale(generation, uid, "批量已读"))
            {
                return;
            }
            if (!resp.IsSuccess)
            {
                AppendError("批量已读", resp.ErrorCode, resp.ErrorMessage);
                return;
            }
            AppendFeedback("批量已读成功；请重新刷新摘要核对状态。", FeedbackLevel.Success);
        }

        /// <summary>
        /// 领取单封奖励：发请求前先把邮件 ID 记为待对账并保存；成功时按本次 rewards 入账并清掉待对账记录；
        /// 失败（含 21003、请求抛出异常、模拟丢包等结果未知）时按这封邮件的 ID 对账，不受对账列表 100 封上限影响。
        /// 按 ID 对账没能完成时待对账记录留在存档里，之后每次对账都会再按 ID 核对。
        /// 成功回包即使在界面关闭或换号后才到，也记到发起时的账号上，只是不再写界面。
        /// </summary>
        private async UniTaskVoid ClaimAsync()
        {
            if (!TryResolveMailId(out string mailId))
            {
                return;
            }
            if (HasPreviewCache() && m_LastPreviews.Exists(entry => entry.Id == mailId && !entry.HasReward))
            {
                // 无奖励邮件投递时就是已领取状态，邮箱界面不显示领取按钮；服务端也会返回 21003
                AppendFeedback("这封邮件没有奖励，不需要领取：请用“标记已读”。", FeedbackLevel.Warn);
                return;
            }
            if (!TryBeginClaim())
            {
                return;
            }

            int generation = m_Generation;
            string uid = CurrentUid();
            try
            {
                if (!MarkPending(uid, mailId))
                {
                    AppendFeedback("无法记录待对账的邮件，本次不领取。", FeedbackLevel.Warn);
                    return;
                }

                AppendFeedback($"ClaimAsync(\"{mailId}\") → 领取中...");
                NetResponse<PbNetMailOperationResp> resp;
                try
                {
                    resp = await Nova.Network.Kit<Mail>().ClaimAsync(mailId);
                }
                catch (Exception exception)
                {
                    // 请求可能已经到达服务端，按结果未知处理
                    if (IsStale(generation, uid, "领取"))
                    {
                        return;
                    }
                    AppendFeedback($"领取异常，结果未知：{exception.Message}；按邮件 ID 对账。", FeedbackLevel.Error);
                    await ReconcileMailAsync(mailId, "领取结果未知");
                    return;
                }
                bool lost = m_SimulateLostResponse;
                if (resp.IsSuccess && !lost)
                {
                    DemoInventory inventory = LoadInventory(uid);
                    bool granted = GrantOnce(inventory, mailId, resp.Data.Rewards);
                    bool saved = SaveInventory(uid, inventory);
                    if (IsStale(generation, uid, "领取"))
                    {
                        return;
                    }
                    AppendFeedback(granted
                        ? $"领取成功，{(saved ? "已入账" : "已记入背包但未保存")}：{FormatRewards(resp.Data.Rewards)}"
                        : "领取成功，但这封邮件之前已入账，跳过。", FeedbackLevel.Success);
                    AppendFeedback($"  演示背包：{FormatInventory(inventory)}");
                    return;
                }

                if (IsStale(generation, uid, "领取"))
                {
                    return;
                }
                if (lost)
                {
                    AppendFeedback($"模拟丢包：服务端已处理（ErrorCode={resp.ErrorCode}），客户端丢弃本次回包，按结果未知处理。", FeedbackLevel.Warn);
                }
                else if (resp.ErrorCode == MailErrorCode.ErrMailAlreadyReceived)
                {
                    AppendFeedback("奖励已领取或邮件无奖励（21003）：按邮件 ID 对账。", FeedbackLevel.Warn);
                }
                else
                {
                    AppendError("领取", resp.ErrorCode, resp.ErrorMessage);
                }
                await ReconcileMailAsync(mailId, "领取失败或结果未知");
            }
            finally
            {
                EndClaim();
            }
        }

        /// <summary>
        /// 一键领取：响应中的奖励已按道具合并、对应不到具体邮件，只用于展示；入账统一由随后的对账完成。
        /// </summary>
        private async UniTaskVoid ClaimAllAsync()
        {
            if (!TryBeginClaim())
            {
                return;
            }

            int generation = m_Generation;
            string uid = CurrentUid();
            try
            {
                AppendFeedback("ClaimAllAsync() → 领取中...");
                NetResponse<PbNetMailClaimAllResp> resp = null;
                Exception claimException = null;
                try
                {
                    resp = await Nova.Network.Kit<Mail>().ClaimAllAsync();
                }
                catch (Exception exception)
                {
                    // 请求可能已经到达服务端，按结果未知处理，随后照常对账
                    claimException = exception;
                }
                if (IsStale(generation, uid, "一键领取"))
                {
                    return;
                }
                if (claimException != null)
                {
                    AppendFeedback($"一键领取异常，结果未知：{claimException.Message}；对账补入账。", FeedbackLevel.Error);
                }
                else if (m_SimulateLostResponse)
                {
                    AppendFeedback($"模拟丢包：服务端已处理（ErrorCode={resp.ErrorCode}），客户端丢弃本次回包。", FeedbackLevel.Warn);
                }
                else if (!resp.IsSuccess)
                {
                    AppendError("一键领取", resp.ErrorCode, resp.ErrorMessage);
                }
                else
                {
                    AppendFeedback($"一键领取成功，本次奖励（仅展示，入账以对账为准）：{FormatRewards(resp.Data.Rewards)}", FeedbackLevel.Success);
                    if (resp.Data.UnclaimableMailIds.Count > 0)
                    {
                        AppendFeedback($"  因状态变化未领取：{string.Join(", ", resp.Data.UnclaimableMailIds)}", FeedbackLevel.Warn);
                    }
                }
                if (await ReconcileAsync("一键领取后") && !m_ReconcileCoversAll)
                {
                    // 一键领取的回包没有逐封邮件 ID，排在前 100 封之外的已领邮件只能等它进入前 100 封后再补
                    AppendFeedback("本次已返回上限 100 封，可能还有未核对的邮件：一键领取中排在前 100 封之外的邮件，要等它们进入前 100 封后才能补入账；大邮箱建议逐封领取。", FeedbackLevel.Warn);
                }
            }
            finally
            {
                EndClaim();
            }
        }

        /// <summary>
        /// 删除单封已读邮件：先按邮件 ID 核对这一封，已领取的奖励确认入账后再删除；未读邮件返回 1500。
        /// </summary>
        private async UniTaskVoid DeleteReadAsync()
        {
            if (!TryResolveMailId(out string mailId) || !TryBeginClaim())
            {
                return;
            }

            int generation = m_Generation;
            string uid = CurrentUid();
            try
            {
                if (!await VerifyBeforeDeleteAsync(mailId))
                {
                    return;
                }

                AppendFeedback($"DeleteReadAsync(\"{mailId}\") → 删除中...");
                NetResponse<PbNetMailOperationResp> resp = await Nova.Network.Kit<Mail>().DeleteReadAsync(mailId);
                if (IsStale(generation, uid, "删除"))
                {
                    return;
                }
                if (resp.IsSuccess)
                {
                    // 已删除的邮件从本地摘要缓存移除，避免“邮件 ID 留空”时再次选中它
                    m_LastPreviews.RemoveAll(entry => entry.Id == mailId);
                    AppendFeedback("删除成功；请重新刷新摘要。", FeedbackLevel.Success);
                }
                else if (resp.ErrorCode == MailErrorCode.ErrOperationNotAllowed)
                {
                    AppendFeedback("未读邮件不能删除（1500）：先已读或领取。", FeedbackLevel.Warn);
                }
                else
                {
                    AppendError("删除", resp.ErrorCode, resp.ErrorMessage);
                }
            }
            finally
            {
                EndClaim();
            }
        }

        /// <summary>
        /// 删除全部已读邮件：先对账，确保已领取的奖励都已入账；对账覆盖整个邮箱（返回数少于上限）时才删除。
        /// </summary>
        private async UniTaskVoid DeleteAllReadAsync()
        {
            if (!TryBeginClaim())
            {
                return;
            }

            int generation = m_Generation;
            string uid = CurrentUid();
            try
            {
                if (!await ReconcileAsync("删除前"))
                {
                    return;
                }
                if (!m_ReconcileCoversAll)
                {
                    // DeleteAllReadAsync 会删除整个邮箱的已读邮件；对账只看到前 100 封时，后面可能还有未入账的已领取邮件
                    AppendFeedback($"对账返回了 {c_ReconcileLimit} 封，邮箱可能还有未核对的邮件：本次不删除全部已读，请改用单封删除。", FeedbackLevel.Warn);
                    return;
                }

                AppendFeedback("DeleteAllReadAsync() → 删除中...");
                NetResponse<PbNetMailDeleteAllReadResp> resp = await Nova.Network.Kit<Mail>().DeleteAllReadAsync();
                if (IsStale(generation, uid, "删除全部已读"))
                {
                    return;
                }
                if (!resp.IsSuccess)
                {
                    AppendError("删除全部已读", resp.ErrorCode, resp.ErrorMessage);
                    return;
                }
                // 缓存里的已读状态可能已过期，整体作废，下次操作前需要重新刷新摘要
                m_LastPreviews.Clear();
                AppendFeedback($"删除全部已读成功：本次删除 {resp.Data.DeletedCount} 封；请重新刷新摘要。", FeedbackLevel.Success);
            }
            finally
            {
                EndClaim();
            }
        }

        /// <summary>
        /// 作废摘要缓存，并让此前发出的请求回包失效；登录成功和关闭界面时调用。
        /// </summary>
        private void ResetPreviewCache()
        {
            m_LastPreviews.Clear();
            m_LastPreviewsUid = string.Empty;
            m_Generation++;
        }

        /// <summary>
        /// 摘要缓存是否属于当前登录账号且非空。
        /// </summary>
        /// <returns>可用时返回 true。</returns>
        private bool HasPreviewCache()
        {
            return m_LastPreviews.Count > 0 && m_LastPreviewsUid == CurrentUid();
        }

        /// <summary>
        /// 解析要操作的邮件 ID：优先取输入框，为空时取当前账号最近一次摘要的第一封。
        /// </summary>
        /// <param name="mailId">解析出的邮件 ID。</param>
        /// <returns>有可用邮件 ID 时返回 true。</returns>
        private bool TryResolveMailId(out string mailId)
        {
            mailId = ReadInput(m_MailIdInput);
            if (string.IsNullOrEmpty(mailId) && HasPreviewCache())
            {
                mailId = m_LastPreviews[0].Id;
                AppendFeedback($"邮件 ID 为空，使用当前账号摘要列表第一封：{mailId}");
            }
            if (string.IsNullOrEmpty(mailId))
            {
                AppendFeedback("没有可操作的邮件：请填写邮件 ID，或先拉取当前账号的摘要。", FeedbackLevel.Warn);
                return false;
            }
            return true;
        }

        /// <summary>
        /// 进入领取、对账或删除操作；已有操作进行中时拒绝，演示同一邮箱的这些操作需要串行。
        /// </summary>
        /// <returns>可以开始时返回 true。</returns>
        private bool TryBeginClaim()
        {
            if (string.IsNullOrEmpty(CurrentUid()))
            {
                // 没有 UID 时待对账记录和入账会写到空账号名下
                AppendFeedback("请先完成登录再领取或删除。", FeedbackLevel.Warn);
                return false;
            }
            if (s_IsClaiming)
            {
                AppendFeedback("上一次领取、对账或删除尚未返回，请等待结果后再操作（需要串行，避免重复入账）。", FeedbackLevel.Warn);
                return false;
            }
            s_IsClaiming = true;
            return true;
        }

        /// <summary>
        /// 结束领取、对账或删除操作；当前账号还有没完成的登录后对账时，接着补跑。
        /// </summary>
        private void EndClaim()
        {
            s_IsClaiming = false;
            KickPendingReconcile();
        }

        /// <summary>
        /// 触发待补的登录后对账：本页仍打开时由本页执行，否则交给当前打开的邮箱页；都没打开时留到下次打开。
        /// </summary>
        private void KickPendingReconcile()
        {
            DemoGameMailView view = m_IsOpen ? this : s_OpenView;
            if (view != null)
            {
                view.RunPendingReconcileAsync().Forget();
            }
        }

        /// <summary>
        /// 构造演示用玩家快照；真实业务应从当前存档读取等级、累计付费（分）与登录/注册时间（Unix 秒）。
        /// </summary>
        /// <returns>演示快照。</returns>
        private static PbRealTimeUserInfo BuildDemoUserInfo()
        {
            long now = System.DateTimeOffset.UtcNow.ToUnixTimeSeconds();
            return new PbRealTimeUserInfo
            {
                PlayerLevel = 1,
                TotalPayment = 0,
                LastLoginAt = now,
                RegisterAt = now,
            };
        }

        /// <summary>
        /// 把奖励列表格式化为“道具ID×数量”。
        /// </summary>
        /// <param name="rewards">奖励列表。</param>
        /// <returns>可读文本；为空时返回“无”。</returns>
        private static string FormatRewards(RepeatedField<PbMailReward> rewards)
        {
            if (rewards == null || rewards.Count == 0)
            {
                return "无";
            }
            var sb = new StringBuilder();
            for (int i = 0; i < rewards.Count; i++)
            {
                if (i > 0)
                {
                    sb.Append(", ");
                }
                sb.Append(rewards[i].Id).Append('×').Append(rewards[i].Count);
            }
            return sb.ToString();
        }

        /// <summary>
        /// 输出统一格式的失败反馈。
        /// </summary>
        /// <param name="action">操作名。</param>
        /// <param name="errorCode">错误码。</param>
        /// <param name="errorMessage">错误信息。</param>
        private void AppendError(string action, int errorCode, string errorMessage)
        {
            AppendFeedback($"{action}失败，ErrorCode={errorCode}, ErrorMessage={errorMessage}", FeedbackLevel.Error);
        }

        /// <summary>
        /// 读取输入框文本并去除首尾空白；输入框未绑定或为空时返回空串。
        /// </summary>
        /// <param name="input">输入框。</param>
        /// <returns>去除空白后的文本。</returns>
        private static string ReadInput(TMP_InputField input)
        {
            return input == null || string.IsNullOrWhiteSpace(input.text) ? string.Empty : input.text.Trim();
        }
    }
}
