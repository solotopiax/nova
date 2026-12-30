/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  AdvertisingTrackingInfo.cs
 * author:    Solotopia
 * created:   2026/12/22
 * descrip:   一次系统广告追踪查询的授权状态与可选广告标识
 ***************************************************************/

using System;

namespace NovaFramework.Runtime
{
    /// <summary>
    /// 操作系统当前的广告追踪状态。未决定、无法读取和不支持均不能视为授权。
    /// </summary>
    public enum AdvertisingTrackingStatus
    {
        Unavailable = 0,
        Unsupported,
        NotDetermined,
        Restricted,
        Denied,
        Authorized
    }

    /// <summary>
    /// 一次只读查询的结果。应用内部的隐私选择由调用方独立管理。
    /// </summary>
    public readonly struct AdvertisingTrackingInfo
    {
        private readonly string m_AdvertisingId;

        /// <summary>
        /// 系统广告追踪状态，不代表应用内授权或是否允许请求广告。
        /// </summary>
        public AdvertisingTrackingStatus Status { get; }

        /// <summary>
        /// 本次明确请求且系统允许时取得的 GAID 或 IDFA。缺失、无效或全零时返回空串。
        /// </summary>
        public string AdvertisingId => m_AdvertisingId ?? string.Empty;

        /// <summary>
        /// 记录本次系统状态，丢弃未授权或格式不合法的广告标识。
        /// </summary>
        /// <param name="status">本次查询到的系统状态。</param>
        /// <param name="advertisingId">调用方明确要求读取的广告标识，可为空。</param>
        public AdvertisingTrackingInfo(AdvertisingTrackingStatus status, string advertisingId = null)
        {
            Status = status;
            m_AdvertisingId = status == AdvertisingTrackingStatus.Authorized &&
                Guid.TryParseExact(advertisingId, "D", out var id) && id != Guid.Empty
                ? advertisingId : string.Empty;
        }
    }
}
