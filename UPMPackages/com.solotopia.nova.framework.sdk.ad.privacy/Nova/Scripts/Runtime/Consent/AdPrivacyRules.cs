/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  AdPrivacyRules.cs
 * author:    Solotopia
 * created:   2026/12/11
 * descrip:   UMP 启动路径、业务预弹框与 ATT 判定
 ***************************************************************/

namespace NovaFramework.SDK.AdPrivacy.Runtime
{
    /// <summary>
    /// 统一处理展示范围与授权边界，供移动平台实现共用。
    /// </summary>
    internal static class AdPrivacyRules
    {
        /// <summary>
        /// 普通启动表单覆盖 EEA、英国、瑞士和巴西。国家未知时仍交由 UMP 决定。
        /// </summary>
        private const string c_StartupCountries =
            " AT BE BG HR CY CZ DK EE FI FR DE GR HU IE IT LV LT LU MT NL PL PT RO SK SI ES SE IS LI NO GB CH BR ";

        /// <summary>
        /// 根据本轮有效国家码和 UMP 表单状态选择路径。首装时可能尚无任何本地 TCF 记录。
        /// </summary>
        /// <param name="snapshot">当前设备的 UMP 与 TCF 信号。</param>
        /// <param name="countryCode">网络模块已校验的大写国家码，未知时为空。</param>
        /// <param name="debug">通过测试配置校验的 UMP 模拟地区。</param>
        /// <returns>本次启动对应的 UMP 展示分支。</returns>
        public static StartupPrivacyPath SelectStartupPath(UmpSnapshot snapshot, string countryCode, UmpDebugGeography debug)
        {
            // 已有官方选择会补记展示记录。名单外的普通首启提示不依赖 UMP 能否返回表单。
            if (snapshot.Status == UmpStatus.Obtained) return StartupPrivacyPath.NoForm;
            // 模拟欧洲时不能被设备的实际网络所在地拦截。
            bool outside = debug switch
            {
                UmpDebugGeography.Eea => false,
                UmpDebugGeography.RegulatedUSState or UmpDebugGeography.Other => true,
                _ => countryCode?.Length == 2 &&
                     c_StartupCountries.IndexOf(" " + countryCode + " ", System.StringComparison.Ordinal) < 0,
            };
            if (outside) return StartupPrivacyPath.OutsideTarget;
            if (snapshot.Status == UmpStatus.Required)
                return snapshot.FormAvailable ? StartupPrivacyPath.GdprForm : StartupPrivacyPath.OtherForm;

            return snapshot.Status == UmpStatus.NotRequired
                ? StartupPrivacyPath.OutsideGdpr
                : StartupPrivacyPath.NoForm;
        }

        /// <summary>
        /// 先检查业务预弹总开关，再根据本次表单分支和共用存档判断是否允许展示。
        /// </summary>
        /// <param name="path">本次启动的表单分支。</param>
        /// <param name="showPrePrompt">是否允许任何业务预弹框。</param>
        /// <param name="showBeforeGdpr">项目是否启用了 GDPR 前的业务预弹框。</param>
        /// <param name="state">本次安装的共享展示记录。</param>
        /// <returns>仍有展示机会并满足该分支的业务预弹条件时为 true。</returns>
        public static bool ShouldShowPrePrompt(StartupPrivacyPath path, bool showPrePrompt, bool showBeforeGdpr, PrePromptDisplayState state)
        {
            return showPrePrompt && state == PrePromptDisplayState.Available &&
                   (path == StartupPrivacyPath.OutsideGdpr || path == StartupPrivacyPath.OutsideTarget ||
                    (path == StartupPrivacyPath.GdprForm && showBeforeGdpr));
        }

        /// <summary>
        /// 确认启动所需的普通表单已处理。项目跳过表单不会改写平台状态或表示用户已同意。
        /// </summary>
        /// <param name="snapshot">本次更新或展示后的原生快照。</param>
        /// <param name="skipRequiredForm">本轮是否因明确位于名单外跳过了必需表单。</param>
        /// <returns>普通表单步骤已结束时为 true，未知状态继续等待。</returns>
        public static bool HasFinishedStartupForm(UmpSnapshot snapshot, bool skipRequiredForm)
            => snapshot.Status == UmpStatus.Obtained || snapshot.Status == UmpStatus.NotRequired ||
               (skipRequiredForm && snapshot.Status == UmpStatus.Required);

        /// <summary>
        /// 先确认普通表单步骤已结束，再按目的 1、适用性和本轮表单路径判断是否检查 ATT。
        /// </summary>
        /// <param name="snapshot">本轮 UMP 返回的结果和 TCF 信号。</param>
        /// <param name="outsideTargetStatus">选择名单外路径时的 UMP 状态，其他路径为空。</param>
        /// <returns>只有尚未完成表单时返回 null。已完成时返回是否检查 ATT。</returns>
        public static bool? ShouldRequestTracking(UmpSnapshot snapshot, UmpStatus? outsideTargetStatus = null)
        {
            // 只有选路径时确实跳过的 Required 才能结束本轮，不能放行随后新出现的必需表单。
            if (!HasFinishedStartupForm(snapshot, outsideTargetStatus == UmpStatus.Required)) return null;

            // 目的 1 的明确选择优先于地区，名单外也不能覆盖拒绝。
            if (snapshot.PurposeOne.HasValue) return snapshot.PurposeOne.Value;

            // 全球消息可能在名单外写入 GDPR 适用标记。未收集选择时仍检查 ATT，不把该标记当作拒绝。
            if (outsideTargetStatus.HasValue && snapshot.Status is UmpStatus.Required or UmpStatus.NotRequired)
                return true;

            // 已收集选择、名单内和国家未知的设备继续遵循 TCF 适用性。
            if (snapshot.GdprApplies.HasValue) return !snapshot.GdprApplies.Value;
            return snapshot.Status == UmpStatus.NotRequired;
        }
    }
}
