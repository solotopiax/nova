/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  MobileValidationService.Visitors.cs
 * author:    yingzheng
 * created:   2026/5/25
 * descrip:   MobileValidationService 字段与属性
 ***************************************************************/

using System.Collections.Generic;
using Cysharp.Threading.Tasks;
using NovaFramework.SDK.IAP.Runtime;
using UnityEngine.Purchasing;

namespace NovaFramework.SDK.IAP.Mobile.Runtime
{
    /// <summary>
    /// MobileValidationService 的字段与属性分部。
    /// </summary>
    internal sealed partial class MobileValidationService
    {
        /// <summary>
        /// 验单队列协调器，负责订单键入队去重和队列单次执行保护。
        /// </summary>
        private readonly MobileValidationQueueCoordinator m_ValidationQueueCoordinator = new MobileValidationQueueCoordinator();

        /// <summary>
        /// 本地订单扫描器，负责把存档订单按状态筛选为待验单订单键。
        /// </summary>
        private readonly MobileValidationLocalOrderScanner m_LocalOrderScanner = new MobileValidationLocalOrderScanner();

        /// <summary>
        /// 等待平台确认的 PendingOrder 对象仅保存在内存中，重启后通过平台再次回调取得。
        /// </summary>
        private readonly Dictionary<string, PendingOrder> m_PendingPlatformOrders = new Dictionary<string, PendingOrder>();

        /// <summary>
        /// AddAndEnqueue 在登录前收到的待验记录，登录后由补单扫描合并。
        /// 平台 PendingOrder 已在购买服务按票据 UID 分流，登录前直接写入购买账号存档。
        /// </summary>
        private readonly Dictionary<string, MobileOrderRecord> m_PreLoginOrderRecords = new Dictionary<string, MobileOrderRecord>();

        /// <summary>
        /// 当前运行期已经派发过 PaySuccess 的订单键，用于避免服务端补单与平台 PendingOrder 双回调重复通知业务。
        /// 发起同订单键的新支付时会清理对应标记。
        /// </summary>
        private readonly HashSet<string> m_DispatchedPaySuccessOrderKeys = new HashSet<string>(System.StringComparer.Ordinal);

        /// <summary>
        /// 当无法访问 Store.PersistData 时使用的兜底空字典，避免空引用。
        /// </summary>
        private static readonly Dictionary<string, MobileOrderRecord> s_EmptyOrderRecords = new Dictionary<string, MobileOrderRecord>();

        /// <summary>
        /// 进行中订单字典，路由到 MobileStore.PersistData.OrderRecordsByKey，
        /// 与统一存档共享同一份字典引用，避免双源不同步。
        /// </summary>
        private Dictionary<string, MobileOrderRecord> m_OrderRecords => m_Hub.Store?.PersistData?.OrderRecordsByKey ?? s_EmptyOrderRecords;

        /// <summary>
        /// 是否正在执行完整补单扫描流程，覆盖查服务端、本地扫描和权益刷新。
        /// </summary>
        private bool m_IsCheckingLocalOrders;

        /// <summary>
        /// 完整补单扫描期间又收到扫描请求；当前轮结束后补跑一次。
        /// </summary>
        private bool m_PendingCheckLocalOrders;

        /// <summary>
        /// 当前正常支付完成信号（非 recovered order），验单结束后通知 PurchaseService。
        /// </summary>
        internal UniTaskCompletionSource<IAPResult> CurrentPayTcs;

        /// <summary>
        /// 订阅升级时被替换的旧订阅 tableId。
        /// 升级支付发起前由 PurchaseService 写入，验单成功后用于清零旧订阅到期时间，清零后重置为 0。
        /// </summary>
        internal long SubscriptionUpgradeTableId;
    }
}
