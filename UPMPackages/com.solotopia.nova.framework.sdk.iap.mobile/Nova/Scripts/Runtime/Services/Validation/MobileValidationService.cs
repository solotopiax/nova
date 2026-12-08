/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  MobileValidationService.cs
 * author:    yingzheng
 * created:   2026/5/25
 * descrip:   订单状态机核心：验单队列、状态转移、启动补单扫描
 ***************************************************************/

using System.Collections.Generic;
using System.Threading;
using Cysharp.Threading.Tasks;
using NovaFramework.SDK.IAP.Runtime;
using NovaFramework.Runtime;
using UnityEngine.Purchasing;

namespace NovaFramework.SDK.IAP.Mobile.Runtime
{
    /// <summary>
    /// 订单状态机服务。
    /// 管理内存订单字典（与持久化同步）、验单队列、服务端重试、启动时补单扫描。
    /// </summary>
    internal sealed partial class MobileValidationService : MobileLogOwner
    {
        /// <summary>
        /// 服务容器，持有共享外部依赖与其他服务引用。
        /// </summary>
        private readonly MobileServiceHub m_Hub;

        /// <summary>
        /// 构造 MobileValidationService。
        /// </summary>
        /// <param name="hub">服务容器，持有共享外部依赖与其他服务引用。</param>
        internal MobileValidationService(MobileServiceHub hub)
        {
            m_Hub = hub;
        }

        /// <summary>
        /// 扫描本地未完成订单并触发补单验单流程。
        /// 须在用户登录成功、SetAccountID 调用后手动触发。
        /// 每次扫描都会先向服务端拉取未发货订单再执行本地扫描。
        /// </summary>
        /// <param name="ct">取消令牌。</param>
        internal async UniTask CheckLocalOrdersAsync(CancellationToken ct)
        {
            if (m_IsCheckingLocalOrders)
            {
                m_PendingCheckLocalOrders = true;
                LogDebug("补单扫描正在执行，已标记当前轮结束后补跑一次。");
                return;
            }

            m_IsCheckingLocalOrders = true;
            bool entitlementRefreshed = false;
            try
            {
                do
                {
                    m_PendingCheckLocalOrders = false;
                    EnsurePersistDataLoaded();
                    if (!IsUserReadyForValidation())
                    {
                        LogDebug("账号未登录，跳过补单扫描和订阅查询。");
                        return;
                    }

                    MergePreLoginOrderRecords();
                    await DoQueryPendingFromServerAsync(ct);

                    // 补单扫描期间又有新触发（如登录与平台购买拉取并发）时，先把订单扫描再收敛一轮。
                    if (m_PendingCheckLocalOrders)
                    {
                        continue;
                    }

                    // 权益恢复是平台态查询、与订单扫描无关：无论后续触发落在扫描期还是恢复期，本批只做一次，
                    // 避免同一已发货商品每次启动被重复验单并重复触发全局恢复事件。
                    if (!entitlementRefreshed)
                    {
                        entitlementRefreshed = true;
                        await m_Hub.RestoreService.RefreshEntitlementsAsync(ct);
                    }
                } while (m_PendingCheckLocalOrders);
            }
            finally
            {
                m_IsCheckingLocalOrders = false;
            }
        }

        /// <summary>
        /// 支付发起前优先处理当前订单键已支付但尚未完成服务端验单的订单。
        /// 命中当前请求订单键时，将验单结果直接作为本次 PayAsync 结果返回，避免再次向平台发起购买。
        /// </summary>
        /// <param name="requestTableId">当前支付请求的商品配置表行 ID。</param>
        /// <param name="requestReceiptParam">当前支付请求的票据透传参数。</param>
        /// <param name="customData">当前支付请求透传数据，仅在旧订单未记录透传数据时兜底使用。</param>
        /// <param name="ct">取消令牌。</param>
        /// <returns>当前请求命中本地待验订单时返回验单结果；未命中时返回 null。</returns>
        internal async UniTask<IAPResult> TryValidatePaidLocalOrdersBeforePayAsync(long requestTableId, string requestReceiptParam, string customData, CancellationToken ct)
        {
            ct.ThrowIfCancellationRequested();
            if (CurrentPayTcs != null)
            {
                return new IAPResult(requestTableId, (int)IAPMobileErrorCode.AlreadyPurchasing, IAPErrorSource.Mobile, "当前已有支付验单进行中。", customData, requestReceiptParam);
            }

            while (m_ValidationQueueCoordinator.IsProcessing)
            {
                await UniTask.Yield(PlayerLoopTiming.Update, ct);
            }

            EnsurePersistDataLoaded();
            string orderKey = MobileOrderKey.Build(requestTableId, requestReceiptParam);

            if (!m_OrderRecords.TryGetValue(orderKey, out MobileOrderRecord currentRequestRecord) ||
                !IsPaidUnvalidatedStatus(currentRequestRecord.Status))
            {
                return null;
            }

            currentRequestRecord.IsReplenish = false;
            if (string.IsNullOrEmpty(currentRequestRecord.CustomDataParam))
            {
                currentRequestRecord.CustomDataParam = customData;
            }

            m_ValidationQueueCoordinator.Enqueue(orderKey);

            var payTcs = new UniTaskCompletionSource<IAPResult>();
            CurrentPayTcs = payTcs;

            m_Hub.Store.AddWaitingRef();
            try
            {
                SaveOrderRecords();
                await ProcessQueueAsync(ct);
                return payTcs == null ? null : await payTcs.Task;
            }
            finally
            {
                if (payTcs != null && CurrentPayTcs == payTcs)
                {
                    CurrentPayTcs = null;
                }

                m_Hub.Store.SubWaitingRef();
            }
        }

        /// <summary>
        /// 将指定订单记录加入验单队列（去重），并触发队列处理。
        /// </summary>
        /// <param name="record">待验单订单记录。</param>
        internal void EnqueueValidation(MobileOrderRecord record)
        {
            string orderKey = MobileOrderKey.Build(record);
            if (!MobileOrderKey.IsValid(orderKey))
            {
                return;
            }

            if (!IsUserReadyForValidation())
            {
                LogDebug($"账号未登录，暂不启动验单队列，{MobileOrderKey.Describe(record)}");
                return;
            }

            m_ValidationQueueCoordinator.Enqueue(orderKey);

            m_Hub.RunBackgroundTask(ProcessQueueAsync, "验单队列处理");
        }

        /// <summary>
        /// 将新购订单记录写入内存字典和持久化，并加入验单队列。
        /// </summary>
        /// <param name="record">新建的订单记录（Status 应为 PendingValidate）。</param>
        internal void AddAndEnqueue(MobileOrderRecord record)
        {
            if (record == null || record.TableId == 0L)
            {
                return;
            }

            string orderKey = MobileOrderKey.Build(record);
            if (!IsUserReadyForValidation())
            {
                if (m_PreLoginOrderRecords.TryGetValue(orderKey, out MobileOrderRecord existingPreLogin) &&
                    CanMergeDuplicateOrder(existingPreLogin))
                {
                    MergeDuplicateOrderRecord(existingPreLogin, record);
                    return;
                }

                m_PreLoginOrderRecords[orderKey] = record;
                LogDebug($"账号未登录，仅暂存待验订单，{MobileOrderKey.Describe(record)}，订单号={record.TransactionId}");
                return;
            }

            if (m_OrderRecords.TryGetValue(orderKey, out MobileOrderRecord existing) &&
                CanMergeDuplicateOrder(existing))
            {
                MergeDuplicateOrderRecord(existing, record);
                SaveOrderRecords();
                if (existing.Status != MobileOrderStatus.AwaitingConfirm)
                {
                    EnqueueValidation(existing);
                }

                return;
            }

            m_OrderRecords[orderKey] = record;
            SaveOrderRecords();
            EnqueueValidation(record);
        }

        /// <summary>
        /// 判断现有记录是否可以接收重复平台回调的数据更新。
        /// Purchasing 记录需要由首个有效平台回调替换；失败清理记录不能重新打开。
        /// </summary>
        /// <param name="record">当前本地订单记录。</param>
        /// <returns>可以合并重复回调时返回 true。</returns>
        private static bool CanMergeDuplicateOrder(MobileOrderRecord record)
        {
            return record != null &&
                   record.Status != MobileOrderStatus.Purchasing &&
                   record.Status != MobileOrderStatus.LocalPayFailed;
        }

        /// <summary>
        /// 将重复平台回调中的新凭据合并到原记录，保持正在验单的记录对象身份不变。
        /// </summary>
        /// <param name="existing">当前正在使用的订单记录。</param>
        /// <param name="incoming">重复平台回调构造出的新订单记录。</param>
        private static void MergeDuplicateOrderRecord(MobileOrderRecord existing, MobileOrderRecord incoming)
        {
            if (existing == null || incoming == null)
            {
                return;
            }

            if (!string.IsNullOrEmpty(incoming.TransactionId))
            {
                existing.TransactionId = incoming.TransactionId;
            }

            if (!string.IsNullOrEmpty(incoming.GoogleToken))
            {
                existing.GoogleToken = incoming.GoogleToken;
            }

            if (string.IsNullOrEmpty(existing.CustomDataParam))
            {
                existing.CustomDataParam = incoming.CustomDataParam;
            }

            if (string.IsNullOrEmpty(existing.ReceiptParam))
            {
                existing.ReceiptParam = incoming.ReceiptParam;
            }

            existing.IsReplenish = existing.IsReplenish && incoming.IsReplenish;
            if (existing.Status == MobileOrderStatus.ValidateFailed)
            {
                existing.Status = MobileOrderStatus.PendingValidate;
            }
        }

        /// <summary>
        /// 登记待服务端验单通过后再确认的平台 PendingOrder。
        /// </summary>
        /// <param name="tableId">商品配置表行 ID。</param>
        /// <param name="receiptParam">票据透传参数。</param>
        /// <param name="order">平台待确认订单。</param>
        internal void RegisterPendingPlatformOrder(long tableId, string receiptParam, PendingOrder order)
        {
            string orderKey = MobileOrderKey.Build(tableId, receiptParam);
            if (!MobileOrderKey.IsValid(orderKey) || order == null)
            {
                return;
            }

            m_PendingPlatformOrders[orderKey] = order;
        }

        /// <summary>
        /// 判断本地是否仍保留指定订单键的待验订单记录。
        /// </summary>
        /// <param name="tableId">商品配置表行 ID。</param>
        /// <param name="receiptParam">票据透传参数。</param>
        /// <returns>仍存在订单记录时返回 true。</returns>
        internal bool HasOrderRecord(long tableId, string receiptParam)
        {
            string orderKey = MobileOrderKey.Build(tableId, receiptParam);
            return MobileOrderKey.IsValid(orderKey) && m_OrderRecords.ContainsKey(orderKey);
        }

        /// <summary>
        /// 判断本地是否保留任意指定 tableId 的待验订单记录。
        /// 仅用于诊断或无法可靠取得 ReceiptParam 的兜底判断。
        /// </summary>
        /// <param name="tableId">商品配置表行 ID。</param>
        /// <returns>存在同 tableId 订单记录时返回 true。</returns>
        internal bool HasOrderRecord(long tableId)
        {
            if (tableId == 0L)
            {
                return false;
            }

            foreach (MobileOrderRecord record in m_OrderRecords.Values)
            {
                if (record != null && record.TableId == tableId)
                {
                    return true;
                }
            }

            return false;
        }

        /// <summary>
        /// 平台确认 ack（OnPurchaseConfirmed → ConfirmedOrder）到达时收尾 AwaitingConfirm 记录：
        /// 命中处于 AwaitingConfirm 的记录则删除并落盘，返回 true；否则返回 false，交由常规确认流程处理。
        /// </summary>
        /// <param name="tableId">商品配置表行 ID。</param>
        /// <param name="receiptParam">票据透传参数。</param>
        /// <returns>命中并完成 AwaitingConfirm 记录时返回 true。</returns>
        internal bool TryCompleteAwaitingConfirm(long tableId, string receiptParam)
        {
            string orderKey = MobileOrderKey.Build(tableId, receiptParam);
            if (!MobileOrderKey.IsValid(orderKey) ||
                !m_OrderRecords.TryGetValue(orderKey, out MobileOrderRecord record) ||
                record.Status != MobileOrderStatus.AwaitingConfirm)
            {
                return false;
            }

            m_PendingPlatformOrders.Remove(orderKey);
            m_OrderRecords.Remove(orderKey);
            SaveOrderRecords();
            return true;
        }

        /// <summary>
        /// 对服务端已验单、仍待平台确认的 AwaitingConfirm 订单，用再次收到的 PendingOrder 重试确认，
        /// 跳过重复的服务端验单。命中并发起重试时返回 true。
        /// </summary>
        /// <param name="tableId">商品配置表行 ID。</param>
        /// <param name="receiptParam">票据透传参数。</param>
        /// <param name="order">平台重新拉取到的待确认订单。</param>
        /// <returns>命中 AwaitingConfirm 记录并重试确认时返回 true。</returns>
        internal bool TryReconfirmAwaitingOrder(long tableId, string receiptParam, PendingOrder order)
        {
            string orderKey = MobileOrderKey.Build(tableId, receiptParam);
            if (!MobileOrderKey.IsValid(orderKey) || order == null ||
                !m_OrderRecords.TryGetValue(orderKey, out MobileOrderRecord record) ||
                record.Status != MobileOrderStatus.AwaitingConfirm)
            {
                return false;
            }

            m_PendingPlatformOrders[orderKey] = order;
            ConfirmPendingPlatformOrder(record);
            return true;
        }

        /// <summary>
        /// 支付发起前写入 Purchasing 占位存档，防止支付中途退出后订单丢失。
        /// 平台回调到来后 HandleConfirmedOrder 会覆盖为完整记录并重新入队验单。
        /// </summary>
        /// <param name="tableId">待支付商品配置表行 ID。</param>
        /// <param name="customDataParam">业务透传数据，原样写入存档。</param>
        /// <param name="receiptParam">票据透传参数。</param>
        internal void WritePurchasingRecord(long tableId, string customDataParam, string receiptParam)
        {
            var record = new MobileOrderRecord
            {
                TableId = tableId,
                Status = MobileOrderStatus.Purchasing,
                CustomDataParam = customDataParam,
                ReceiptParam = receiptParam,
            };
            string orderKey = MobileOrderKey.Build(record);
            m_DispatchedPaySuccessOrderKeys.Remove(orderKey);
            m_OrderRecords[orderKey] = record;
            SaveOrderRecords();
        }

        /// <summary>
        /// 清除所有 Purchasing 状态的存档，防止上次异常遗留的占位记录干扰本次支付。
        /// 每次发起新支付前调用。
        /// </summary>
        internal void RemoveAllPurchasingRecords()
        {
            var toRemove = new List<string>();
            foreach (var kv in m_OrderRecords)
            {
                if (kv.Value.Status == MobileOrderStatus.Purchasing)
                {
                    // 收集 Purchasing 记录，不在遍历中直接删
                    toRemove.Add(kv.Key);
                }
            }

            // 无 Purchasing 记录，无需落盘
            if (toRemove.Count == 0)
            {
                return;
            }

            // 批量删除
            foreach (string orderKey in toRemove)
            {
                m_OrderRecords.Remove(orderKey);
            }

            // 落盘
            SaveOrderRecords();
        }

        /// <summary>
        /// 平台本地支付失败时，先标记 LocalPayFailed 并落盘，再删除记录。
        /// 如果标记后删除前崩溃，下次启动扫描会按失败终态直接清理，不会误入补单。
        /// </summary>
        /// <param name="tableId">失败订单的商品配置表行 ID。</param>
        /// <param name="receiptParam">失败订单的票据透传参数。</param>
        internal void MarkLocalPayFailedAndRemove(long tableId, string receiptParam)
        {
            string orderKey = MobileOrderKey.Build(tableId, receiptParam);
            if (!MobileOrderKey.IsValid(orderKey) || !m_OrderRecords.TryGetValue(orderKey, out MobileOrderRecord record))
            {
                return;
            }

            record.Status = MobileOrderStatus.LocalPayFailed;
            SaveOrderRecords();
            m_OrderRecords.Remove(orderKey);
            SaveOrderRecords();
        }

        /// <summary>
        /// Restore 流程：准备订阅 tableId 验单记录，返回实际可发送验单的 tableId。
        /// </summary>
        /// <param name="tableIds">需要验单的订阅商品 tableId 列表。</param>
        /// <returns>实际具备验单凭据、可入队的 tableId 列表。</returns>
        internal List<long> PrepareRestoreSubscriptions(List<long> tableIds)
        {
            var prepared = new List<long>();
            foreach (long tableId in tableIds)
            {
                MobileOrderRecord record = EnsureRestoreOrderRecord(tableId);
                if (!CanEnqueueRestoreRecord(record))
                {
                    continue;
                }

                prepared.Add(tableId);
            }

            SaveOrderRecords();
            return prepared;
        }

        /// <summary>
        /// Restore 流程：准备非消耗品 tableId 验单记录，返回实际可发送验单的 tableId。
        /// </summary>
        /// <param name="tableIds">需要验单的非消耗品商品 tableId 列表。</param>
        /// <returns>实际具备验单凭据、可入队的 tableId 列表。</returns>
        internal List<long> PrepareRestoreNonConsumables(List<long> tableIds)
        {
            var prepared = new List<long>();
            foreach (long tableId in tableIds)
            {
                MobileOrderRecord record = EnsureRestoreOrderRecord(tableId);
                if (!CanEnqueueRestoreRecord(record))
                {
                    continue;
                }

                prepared.Add(tableId);
            }

            SaveOrderRecords();
            return prepared;
        }

        /// <summary>
        /// Restore 准备完成后按实际待验 tableId 入队。
        /// </summary>
        /// <param name="tableIds">实际可验单的 tableId 列表。</param>
        internal void EnqueuePreparedRestoreRecords(List<long> tableIds)
        {
            if (tableIds == null)
            {
                return;
            }

            foreach (long tableId in tableIds)
            {
                MobileOrderRecord record = EnsureRestoreOrderRecord(tableId);
                EnqueueValidation(record);
            }
        }

        /// <summary>
        /// 确保 Restore tableId 有本地待验订单记录。
        /// </summary>
        /// <param name="tableId">商品配置表行 ID。</param>
        /// <returns>待验订单记录；商品配置缺失时返回 null。</returns>
        private MobileOrderRecord EnsureRestoreOrderRecord(long tableId)
        {
            IAPProductEntry entry = m_Hub.Table?.FindByTableId(tableId);
            if (entry == null)
            {
                return null;
            }

            string orderKey = MobileOrderKey.Build(tableId, null);
            if (m_OrderRecords.TryGetValue(orderKey, out MobileOrderRecord existing))
            {
                existing.IsReplenish = true;
                FillMissingRestoreCredential(existing, entry);
                return existing;
            }

            var record = new MobileOrderRecord
            {
                TableId = tableId,
                Status = MobileOrderStatus.PendingValidate,
                IsReplenish = true,
            };
            FillMissingRestoreCredential(record, entry);
            m_OrderRecords[orderKey] = record;
            return record;
        }

        /// <summary>
        /// 用最新平台票据回填 Restore 记录缺失的验单凭据，避免商品权益先于 FetchPurchases 到达时固化空 token/orderId。
        /// </summary>
        /// <param name="record">待回填的 Restore 订单记录。</param>
        /// <param name="entry">订单对应商品配置。</param>
        private void FillMissingRestoreCredential(MobileOrderRecord record, IAPProductEntry entry)
        {
            if (record == null || entry == null)
            {
                return;
            }

            m_Hub.ProductService.GetReceiptInfo(entry.ProductID, out string orderId, out string googleToken);
            if (string.IsNullOrEmpty(record.TransactionId) && !string.IsNullOrEmpty(orderId))
            {
                record.TransactionId = orderId;
            }

            if (string.IsNullOrEmpty(record.GoogleToken) && !string.IsNullOrEmpty(googleToken))
            {
                record.GoogleToken = googleToken;
            }
        }

        /// <summary>
        /// Restore 入队前按平台校验必要凭据。
        /// </summary>
        /// <param name="record">待验订单记录。</param>
        /// <returns>凭据完整、可入队时返回 true。</returns>
        private bool CanEnqueueRestoreRecord(MobileOrderRecord record)
        {
            if (record == null)
            {
                return false;
            }

            if (CanEnqueueLocalRecord(record))
            {
                return true;
            }

            if (ShouldRemoveLocalRecordWithoutCredential(record))
            {
                RemoveLocalOrderRecord(record, "Restore 订单缺少 iOS order_id，删除本地待验记录。");
            }

            return false;
        }

        /// <summary>
        /// 释放服务资源。
        /// </summary>
        internal void Dispose()
        {
            // 不清空 m_OrderRecords：它指向 Store.PersistData.OrderRecordsByKey 共享引用，清空会抹除持久化中未完成订单
            // 丢弃队列中未处理的订单键
            m_ValidationQueueCoordinator.Clear();
            // PendingOrder 引用只在当前运行期有效
            m_PendingPlatformOrders.Clear();
            // 重置队列锁，防止 Dispose 后无法再入队
            m_IsCheckingLocalOrders = false;
            m_PendingCheckLocalOrders = false;
            // 释放可能悬空的 TCS
            CurrentPayTcs = null;
        }
    }
}
