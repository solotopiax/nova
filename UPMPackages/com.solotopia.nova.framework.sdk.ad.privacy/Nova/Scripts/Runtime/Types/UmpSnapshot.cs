/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  UmpSnapshot.cs
 * author:    Solotopia
 * created:   2026/12/11
 * descrip:   原生 UMP 状态与同意选择快照
 ***************************************************************/

namespace NovaFramework.SDK.AdPrivacy.Runtime
{
    /// <summary>
    /// 一次调用读到的 UMP 状态和本机官方同意记录。
    /// </summary>
    internal readonly struct UmpSnapshot
    {
        /// <summary>
        /// UMP 报告的同意收集状态。
        /// </summary>
        public readonly UmpStatus Status;

        /// <summary>
        /// 是否有 UMP 同意表单可供加载。
        /// </summary>
        public readonly bool FormAvailable;

        /// <summary>
        /// Google UMP 返回的原始请求资格，仅供诊断。Nova 根据本轮授权流程是否完成启动广告。
        /// </summary>
        public readonly bool CanRequestAds;

        /// <summary>
        /// UMP 是否要求应用提供设置页隐私选项入口，尚未确定时为 null。
        /// </summary>
        public readonly bool? RequiresPrivacyOptions;

        /// <summary>
        /// IAB TCF 的 GDPR 适用标记；缺失或无效时为 null。
        /// </summary>
        public readonly bool? GdprApplies;

        /// <summary>
        /// TCF 目的同意字符串的第一位；缺失或无效时为 null。
        /// </summary>
        public readonly bool? PurposeOne;

        /// <summary>
        /// 用于比对设置页前后同意记录的设备侧值，相关字段全部缺失时为 null。
        /// </summary>
        public readonly string ConsentFingerprint;

        /// <summary>
        /// 构造 UMP 快照。缺失或不可辨认的 TCF 数据使用 null。
        /// </summary>
        /// <param name="status">UMP 同意收集状态。</param>
        /// <param name="formAvailable">是否可加载同意表单。</param>
        /// <param name="canRequestAds">UMP 报告的广告请求许可。</param>
        /// <param name="requiresPrivacyOptions">是否必须提供隐私选项入口。</param>
        /// <param name="gdprApplies">GDPR 三态适用标记。</param>
        /// <param name="purposeOne">TCF 目的 1 三态同意标记。</param>
        /// <param name="consentFingerprint">用于比较本机选择变化的值。</param>
        public UmpSnapshot(UmpStatus status, bool formAvailable, bool canRequestAds, bool? requiresPrivacyOptions, bool? gdprApplies, bool? purposeOne, string consentFingerprint)
        {
            Status = status;
            FormAvailable = formAvailable;
            CanRequestAds = canRequestAds;
            RequiresPrivacyOptions = requiresPrivacyOptions;
            GdprApplies = gdprApplies;
            PurposeOne = purposeOne;
            ConsentFingerprint = consentFingerprint;
        }
    }
}
