/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  DemoGameMailView.Credit.cs
 * author:    shanmao
 * created:   2026/12/8
 * descrip:   GameMail Kit 演示 View — 演示背包、按邮件 ID 幂等入账与对账
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.Text;
using Cysharp.Threading.Tasks;
using Google.Protobuf.Collections;
using NovaFramework.Kit.Network.GameLogin.Runtime;
using NovaFramework.Kit.Network.GameMail.Runtime;
using NovaFramework.Runtime;
using UnityEngine;

namespace NovaFramework.Kit.Network.GameMail.Samples.Runtime
{
    /// <summary>
    /// GameMail Kit 演示 View 的入账部分：演示背包按 UID 通过 Nova.Persist 的 FileFragment 保存，
    /// “已入账邮件 ID”与道具数量放在同一个存档值里一次写入，以邮件 ID 作为幂等键。
    /// </summary>
    public sealed partial class DemoGameMailView
    {
        /// <summary>
        /// 演示背包使用的 FileFragment 分类（单个文件名）。
        /// </summary>
        private const string c_InventoryClassify = "NovaGameMailDemo";

        /// <summary>
        /// 演示背包条目名前缀，后接 UID。
        /// </summary>
        private const string c_InventoryItemPrefix = "Inventory.";

        /// <summary>
        /// 对账时查询所有邮件的详情的条数，取服务端上限。
        /// </summary>
        private const int c_ReconcileLimit = 100;

        /// <summary>
        /// 演示背包存档：道具数量与已入账邮件 ID 存在一起，保证“到账”和“已记录”同时写入。
        /// </summary>
        [Serializable]
        private sealed class DemoInventory
        {
            /// <summary>
            /// 已入账的邮件 ID。
            /// </summary>
            public List<string> CreditedMailIds = new List<string>();

            /// <summary>
            /// 道具数量。
            /// </summary>
            public List<DemoItem> Items = new List<DemoItem>();

            /// <summary>
            /// 待对账的邮件 ID：领取请求发出前记录，确认入账或确认不需要入账后清除。
            /// 记录在存档里，关页、重启或按 ID 对账失败后，下次对账会再按 ID 核对，不受对账列表 100 封上限影响。
            /// </summary>
            public List<string> PendingMailIds = new List<string>();
        }

        /// <summary>
        /// 演示背包中的一种道具。
        /// </summary>
        [Serializable]
        private sealed class DemoItem
        {
            /// <summary>
            /// 道具 ID。
            /// </summary>
            public long Id;

            /// <summary>
            /// 数量。
            /// </summary>
            public long Count;
        }

        /// <summary>
        /// 取当前登录 UID；未登录时为空串。
        /// </summary>
        /// <returns>当前 UID。</returns>
        private static string CurrentUid()
        {
            return Nova.Network.Kit<Login>().UID ?? string.Empty;
        }

        /// <summary>
        /// 读取指定 UID 的演示背包；没有存档时返回空背包。
        /// </summary>
        /// <param name="uid">玩家 UID。</param>
        /// <returns>演示背包。</returns>
        private static DemoInventory LoadInventory(string uid)
        {
            string json = Nova.Persist.ReadFileFragmentString(c_InventoryClassify, c_InventoryItemPrefix + uid);
            DemoInventory inventory = string.IsNullOrEmpty(json) ? null : JsonUtility.FromJson<DemoInventory>(json);
            inventory = inventory ?? new DemoInventory();
            // 旧版本存档没有这两个字段
            inventory.CreditedMailIds = inventory.CreditedMailIds ?? new List<string>();
            inventory.PendingMailIds = inventory.PendingMailIds ?? new List<string>();
            return inventory;
        }

        /// <summary>
        /// 领取前把邮件 ID 记为待对账并保存；保存失败时不要发领取请求。
        /// </summary>
        /// <param name="uid">玩家 UID。</param>
        /// <param name="mailId">邮件 ID。</param>
        /// <returns>已写入存档时返回 true。</returns>
        private bool MarkPending(string uid, string mailId)
        {
            DemoInventory inventory = LoadInventory(uid);
            if (!inventory.PendingMailIds.Contains(mailId))
            {
                inventory.PendingMailIds.Add(mailId);
            }
            // 缓存里已有这个 ID 也要再保存：Persist 先更新缓存再写盘，缓存里有不代表上次已经落盘
            return SaveInventory(uid, inventory);
        }

        /// <summary>
        /// 把演示背包整体写入存档（一次写入道具、已入账记录和待对账记录）。
        /// 保存失败或抛出存储异常时缓存可能已更新，下次保存会重试同一快照；调用方此时不能领取或删除邮件。
        /// </summary>
        /// <param name="uid">玩家 UID。</param>
        /// <param name="inventory">演示背包。</param>
        /// <returns>保存成功时返回 true。</returns>
        private bool SaveInventory(string uid, DemoInventory inventory)
        {
            try
            {
                if (Nova.Persist.SaveFileFragmentString(c_InventoryClassify, c_InventoryItemPrefix + uid, JsonUtility.ToJson(inventory)))
                {
                    return true;
                }
                AppendFeedback("演示背包保存失败：本次不领取、不删除邮件，稍后再对账会重新保存。", FeedbackLevel.Error);
            }
            catch (Exception exception)
            {
                Log.Warning(LogTag.UI, "[GameMailDemo] 演示背包保存异常：{0}", exception);
                AppendFeedback($"演示背包保存异常：{exception.Message}；本次不领取、不删除邮件，稍后再对账会重新保存。", FeedbackLevel.Error);
            }
            return false;
        }

        /// <summary>
        /// 按邮件 ID 幂等入账：该邮件已记录时跳过，否则加道具并记录邮件 ID；同时清掉它的待对账记录。调用方负责随后保存。
        /// </summary>
        /// <param name="inventory">演示背包。</param>
        /// <param name="mailId">邮件 ID。</param>
        /// <param name="rewards">该邮件的奖励。</param>
        /// <returns>本次实际入账时返回 true。</returns>
        private static bool GrantOnce(DemoInventory inventory, string mailId, RepeatedField<PbMailReward> rewards)
        {
            inventory.PendingMailIds.Remove(mailId);
            if (inventory.CreditedMailIds.Contains(mailId))
            {
                return false;
            }
            foreach (PbMailReward reward in rewards)
            {
                DemoItem item = inventory.Items.Find(i => i.Id == reward.Id);
                if (item == null)
                {
                    item = new DemoItem { Id = reward.Id };
                    inventory.Items.Add(item);
                }
                item.Count += reward.Count;
            }
            inventory.CreditedMailIds.Add(mailId);
            return true;
        }

        /// <summary>
        /// 对账：查询所有邮件的详情，把已领取但未记录的奖励邮件补入账并保存。
        /// 用于一键领取之后、登录之后和删除全部已读之前；单封领取的结果未知时改用 <see cref="ReconcileMailAsync"/> 按 ID 核对。
        /// 返回数达到上限时只核对了前 100 封，<see cref="m_ReconcileCoversAll"/> 为 false。
        /// </summary>
        /// <param name="reason">触发对账的原因，只用于反馈。</param>
        /// <returns>对账完成并保存时返回 true；失败、异常或回包已作废时返回 false，稍后再对账，期间不要删除邮件。</returns>
        private async UniTask<bool> ReconcileAsync(string reason)
        {
            int generation = m_Generation;
            string uid = CurrentUid();
            m_ReconcileCoversAll = false;
            if (string.IsNullOrEmpty(uid))
            {
                return false;
            }

            AppendFeedback($"对账（{reason}）：GetAllDetailsAsync(limit={c_ReconcileLimit}) → 拉取中...");
            NetResponse<PbNetMailListResp> resp;
            try
            {
                resp = await Nova.Network.Kit<Mail>().GetAllDetailsAsync(c_ReconcileLimit, BuildDemoUserInfo());
            }
            catch (Exception exception)
            {
                if (!IsStale(generation, uid, "对账"))
                {
                    AppendFeedback($"对账异常：{exception.Message}；稍后再对账，期间不要删除邮件。", FeedbackLevel.Error);
                }
                return false;
            }
            if (IsStale(generation, uid, "对账"))
            {
                return false;
            }
            if (!resp.IsSuccess)
            {
                AppendError("对账", resp.ErrorCode, resp.ErrorMessage);
                AppendFeedback("对账失败：稍后再对账，期间不要删除邮件。", FeedbackLevel.Warn);
                return false;
            }

            DemoInventory inventory = LoadInventory(uid);
            var credited = new List<string>();
            foreach (PbMailItem mail in resp.Data.Mails)
            {
                if (mail.HasReward && mail.Claimed)
                {
                    if (GrantOnce(inventory, mail.Id, mail.Rewards))
                    {
                        credited.Add($"{mail.Id}（{FormatRewards(mail.Rewards)}）");
                    }
                }
                else
                {
                    // 奖励未领取或没有奖励：不需要入账，不用再追
                    inventory.PendingMailIds.Remove(mail.Id);
                }
            }
            if (!SaveInventory(uid, inventory))
            {
                return false;
            }

            AppendFeedback(credited.Count > 0
                ? $"  列表内已核对：补入账 {credited.Count} 封：{string.Join("，", credited)}"
                : "  列表内已核对：没有需要补入账的邮件。");
            bool coversAll = resp.Data.Mails.Count < c_ReconcileLimit;
            if (!coversAll)
            {
                AppendFeedback($"  本次返回 {c_ReconcileLimit} 封，只核对了前 {c_ReconcileLimit} 封：后面的邮件删除前按 ID 逐封核对。", FeedbackLevel.Warn);
            }

            // 列表里没出现的待对账邮件（例如排在 100 封之后），逐封按 ID 核对；某封失败时继续核对其余邮件
            var pendingIds = new List<string>(inventory.PendingMailIds);
            var unresolved = new List<string>();
            foreach (string pendingId in pendingIds)
            {
                if (!await ReconcileMailAsync(pendingId, "待对账邮件"))
                {
                    unresolved.Add(pendingId);
                }
                if (generation != m_Generation || uid != CurrentUid())
                {
                    return false;
                }
            }
            if (unresolved.Count > 0)
            {
                AppendFeedback($"对账未完成：{unresolved.Count} 封待对账邮件还没核对成功（{string.Join("，", unresolved)}），下次对账再查；期间不能删除全部已读，其他已核对的邮件可以单封删除。", FeedbackLevel.Warn);
                return false;
            }

            m_ReconcileCoversAll = coversAll;
            // 背包明细在“对账完成”之前输出，保证本次对账的最后一行是结论
            AppendFeedback($"  演示背包：{FormatInventory(LoadInventory(uid))}");
            AppendFeedback("对账完成。", FeedbackLevel.Success);
            return true;
        }

        /// <summary>
        /// 按邮件 ID 对账单封邮件：单封领取失败或结果未知时使用，不受对账列表 100 封上限影响。
        /// 有奖励且已领取时补入账并保存；确认不需要入账（未领取、无奖励、已删除或已过期）时清掉待对账记录。
        /// 查询或保存失败时待对账记录留在存档里，之后每次对账都会再按 ID 核对。
        /// </summary>
        /// <param name="mailId">邮件 ID。</param>
        /// <param name="reason">触发对账的原因，只用于反馈。</param>
        /// <returns>核对完成并保存时返回 true；查询失败、异常或回包已作废时返回 false，稍后再对账。</returns>
        private async UniTask<bool> ReconcileMailAsync(string mailId, string reason)
        {
            int generation = m_Generation;
            string uid = CurrentUid();
            (PbMailItem mail, int errorCode) = await QueryMailAsync(mailId, $"对账（{reason}）");
            if (generation != m_Generation || uid != CurrentUid())
            {
                // 回包已作废：待对账记录留在存档里，之后再核对
                return false;
            }
            if (mail == null)
            {
                if (errorCode == MailErrorCode.ErrMailNotFound || errorCode == MailErrorCode.ErrMailExpired)
                {
                    AppendFeedback($"对账：邮件 {mailId} 已删除或已过期，查不到奖励，不再跟踪。", FeedbackLevel.Warn);
                    return ClearPending(uid, mailId);
                }
                AppendFeedback($"对账失败：邮件 {mailId} 留在待对账记录里，下次对账再按 ID 核对。", FeedbackLevel.Warn);
                return false;
            }
            if (mail.HasReward && !mail.Claimed)
            {
                AppendFeedback($"对账完成：服务端确认邮件 {mailId} 的奖励还没领取，可以重新领取。", FeedbackLevel.Warn);
                return ClearPending(uid, mailId);
            }
            return CreditVerifiedMail(uid, mail, "对账");
        }

        /// <summary>
        /// 清掉一封邮件的待对账记录并保存。
        /// </summary>
        /// <param name="uid">玩家 UID。</param>
        /// <param name="mailId">邮件 ID。</param>
        /// <returns>保存成功时返回 true。</returns>
        private bool ClearPending(string uid, string mailId)
        {
            DemoInventory inventory = LoadInventory(uid);
            inventory.PendingMailIds.Remove(mailId);
            // 缓存里已经没有也要保存：上次清除可能只更新了缓存、没有落盘
            return SaveInventory(uid, inventory);
        }

        /// <summary>
        /// 删除单封邮件前按邮件 ID 核对：有奖励且已领取时先补入账并保存；奖励未领取或查询失败时不删除。
        /// </summary>
        /// <param name="mailId">要删除的邮件 ID。</param>
        /// <returns>核对通过、可以删除时返回 true。</returns>
        private async UniTask<bool> VerifyBeforeDeleteAsync(string mailId)
        {
            string uid = CurrentUid();
            (PbMailItem mail, _) = await QueryMailAsync(mailId, "删除前核对");
            if (mail == null)
            {
                AppendFeedback("核对失败：查不到这封邮件的状态，本次不删除。", FeedbackLevel.Warn);
                return false;
            }
            if (mail.HasReward && !mail.Claimed)
            {
                AppendFeedback("这封邮件的奖励还没领取：先领取再删除，本次不删除。", FeedbackLevel.Warn);
                return false;
            }
            return CreditVerifiedMail(uid, mail, "核对");
        }

        /// <summary>
        /// 按 ID 查询一封邮件的当前状态；查询失败、抛出异常或回包已作废时邮件为 null（失败原因已写入反馈）。
        /// </summary>
        /// <param name="mailId">邮件 ID。</param>
        /// <param name="action">操作名，用于反馈。</param>
        /// <returns>邮件与服务端错误码；只有服务端返回失败时错误码才非 0。</returns>
        private async UniTask<(PbMailItem Mail, int ErrorCode)> QueryMailAsync(string mailId, string action)
        {
            int generation = m_Generation;
            string uid = CurrentUid();
            if (string.IsNullOrEmpty(uid))
            {
                return (null, 0);
            }

            AppendFeedback($"{action}：GetDetailAsync(\"{mailId}\") → 查询中...");
            NetResponse<PbNetMailDetailResp> resp;
            try
            {
                resp = await Nova.Network.Kit<Mail>().GetDetailAsync(mailId);
            }
            catch (Exception exception)
            {
                if (!IsStale(generation, uid, action))
                {
                    AppendFeedback($"{action}异常：{exception.Message}", FeedbackLevel.Error);
                }
                return (null, 0);
            }
            if (IsStale(generation, uid, action))
            {
                return (null, 0);
            }
            if (!resp.IsSuccess)
            {
                AppendError(action, resp.ErrorCode, resp.ErrorMessage);
                return (null, resp.ErrorCode);
            }
            return (resp.Data.Mail, 0);
        }

        /// <summary>
        /// 对已核实状态的单封邮件入账：有奖励且已领取时按邮件 ID 幂等入账并保存；无奖励时直接通过。
        /// </summary>
        /// <param name="uid">发起核对时的 UID。</param>
        /// <param name="mail">服务端返回的邮件。</param>
        /// <param name="action">操作名，用于反馈。</param>
        /// <returns>无需入账或入账并保存成功时返回 true。</returns>
        private bool CreditVerifiedMail(string uid, PbMailItem mail, string action)
        {
            if (!mail.HasReward)
            {
                AppendFeedback($"{action}完成：这封邮件没有奖励。", FeedbackLevel.Success);
                return ClearPending(uid, mail.Id);
            }

            DemoInventory inventory = LoadInventory(uid);
            bool granted = GrantOnce(inventory, mail.Id, mail.Rewards);
            if (!SaveInventory(uid, inventory))
            {
                return false;
            }
            AppendFeedback(granted
                ? $"{action}完成：这封邮件已领取但未入账，已补入账：{FormatRewards(mail.Rewards)}"
                : $"{action}完成：这封邮件的奖励已入账。", FeedbackLevel.Success);
            AppendFeedback($"  演示背包：{FormatInventory(inventory)}");
            return true;
        }

        /// <summary>
        /// 把演示背包格式化为“道具ID×数量”与已入账邮件数。
        /// </summary>
        /// <param name="inventory">演示背包。</param>
        /// <returns>可读文本。</returns>
        private static string FormatInventory(DemoInventory inventory)
        {
            var sb = new StringBuilder();
            if (inventory.Items.Count == 0)
            {
                sb.Append("空");
            }
            for (int i = 0; i < inventory.Items.Count; i++)
            {
                if (i > 0)
                {
                    sb.Append(", ");
                }
                sb.Append(inventory.Items[i].Id).Append('×').Append(inventory.Items[i].Count);
            }
            sb.Append("；已入账邮件 ").Append(inventory.CreditedMailIds.Count).Append(" 封");
            return sb.ToString();
        }

        /// <summary>
        /// 回包是否已作废：发起后界面关闭、重新登录或切换了账号时返回 true，此时不再写缓存和界面。
        /// </summary>
        /// <param name="generation">发起时的页面代次。</param>
        /// <param name="uid">发起时的 UID。</param>
        /// <param name="action">操作名，只用于日志。</param>
        /// <returns>已作废时返回 true。</returns>
        private bool IsStale(int generation, string uid, string action)
        {
            if (generation == m_Generation && uid == CurrentUid())
            {
                return false;
            }
            if (m_IsOpen)
            {
                AppendFeedback($"{action}：发起后已重新登录或切换账号，丢弃这次旧回包。", FeedbackLevel.Warn);
            }
            else
            {
                Log.Info(LogTag.UI, "[GameMailDemo] {0}：界面已关闭，丢弃这次旧回包。", action);
            }
            return true;
        }

        /// <summary>
        /// 切换“模拟丢包”：开启后领取请求照常发给服务端，但客户端丢弃回包，按结果未知走对账。
        /// </summary>
        private void OnSimulateLossButtonClick()
        {
            m_SimulateLostResponse = !m_SimulateLostResponse;
            RefreshSimulateLossLabel();
            AppendFeedback(m_SimulateLostResponse
                ? "模拟丢包已开启：领取和一键领取的回包会被丢弃，随后自动对账。"
                : "模拟丢包已关闭。", FeedbackLevel.Warn);
        }

        /// <summary>
        /// 刷新“模拟丢包”按钮文字。
        /// </summary>
        private void RefreshSimulateLossLabel()
        {
            if (m_SimulateLossButton == null)
            {
                return;
            }
            Transform label = m_SimulateLossButton.transform.Find("Text");
            if (label != null && label.TryGetComponent(out TMPro.TMP_Text text))
            {
                text.text = m_SimulateLostResponse ? "模拟丢包：开" : "模拟丢包：关";
            }
        }
    }
}
