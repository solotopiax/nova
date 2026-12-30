/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  AdPrivacyRulesTests.cs
 * author:    Solotopia
 * created:   2026/12/11
 * descrip:   广告隐私启动判定的定向回归测试
 ***************************************************************/

using NUnit.Framework;

namespace NovaFramework.SDK.AdPrivacy.Tests.Editor
{
    using Runtime;

    /// <summary>
    /// 验证展示时机、安装级共享记录与 ATT 判定的边界。
    /// </summary>
    public sealed class AdPrivacyRulesTests
    {
        /// <summary>
        /// 模拟真实序列化输入，确认正式构建、缺失设备和未知地区不会向 UMP 传递调试覆盖。
        /// </summary>
        /// <param name="development">是否为开发构建。</param>
        /// <param name="geography">配置资产保存的地区值。</param>
        /// <param name="device">模拟测试设备哈希，保留大小写。</param>
        /// <param name="expected">允许传给原生 UMP 的地区编号。</param>
        [TestCase(false, 3, "testHash", 0)]
        [TestCase(true, 0, "testHash", 0)]
        [TestCase(true, 1, " testHash ", 1)]
        [TestCase(true, 2, "testHash", 0)]
        [TestCase(true, 3, "testHash", 3)]
        [TestCase(true, 4, "testHash", 4)]
        [TestCase(true, 3, " ", 0)]
        [TestCase(true, 99, "testHash", 0)]
        public void DebugGeographyRequiresDevelopmentBuildAndTestDevice(bool development, int geography, string device, int expected)
        {
            // 使用配置导出中的字段名称，检测枚举序号和序列化契约漂移。
            var config = UnityEngine.JsonUtility.FromJson<AdPrivacyPluginConfig>(
                $"{{\"m_DebugGeography\":{geography},\"m_TestDeviceHashedId\":\"{device}\"}}");
            // 关闭时不得把设备哈希传给原生桥。
            var result = config.GetDebugGeography(development, out string identifier);
            Assert.That((int)result, Is.EqualTo(expected));
            Assert.That(identifier, Is.EqualTo(expected == 0 ? null : "testHash"));
        }

        /// <summary>
        /// 新建配置只开启业务预弹总开关，默认直接展示适用的 GDPR 表单。
        /// </summary>
        [Test]
        public void NewConfigSkipsPrePromptBeforeGdprButKeepsOutsidePrompt()
        {
            // 通过正常构造检查首次接入时两个开关的默认值。
            var config = new AdPrivacyPluginConfig();
            Assert.That(config.ShowPrePrompt, Is.True);
            Assert.That(config.ShowPrePromptBeforeGdpr, Is.False);
            Assert.That(AdPrivacyRules.ShouldShowPrePrompt(StartupPrivacyPath.GdprForm, config.ShowPrePrompt,
                config.ShowPrePromptBeforeGdpr, PrePromptDisplayState.Available), Is.False);
            Assert.That(AdPrivacyRules.ShouldShowPrePrompt(StartupPrivacyPath.OutsideTarget, config.ShowPrePrompt,
                config.ShowPrePromptBeforeGdpr, PrePromptDisplayState.Available), Is.True);
        }

        /// <summary>
        /// 旧配置升级不启用地区模拟，不改变原有 GDPR 开关。
        /// </summary>
        [Test]
        public void ExistingConfigDefaultsToRealGeography()
        {
            // 升级前资产不包含新增的调试字段。
            var original = UnityEngine.JsonUtility.FromJson<AdPrivacyPluginConfig>("{\"m_ShowPrePromptBeforeGdpr\":true}");
            Assert.That(original.GetDebugGeography(true, out string hash), Is.EqualTo(UmpDebugGeography.Disabled));
            Assert.That(hash, Is.Null);
            Assert.That(original.ShowPrePrompt, Is.True);
            Assert.That(original.ShowPrePromptBeforeGdpr, Is.True);
        }

        /// <summary>
        /// 未保存路径的配置、留空及空白均使用包内预制体，显式覆盖时保留实际资源键。
        /// </summary>
        /// <param name="path">模拟项目保存的预制体路径。</param>
        /// <param name="expected">应当交给 Resources 的实际路径。</param>
        [TestCase(null, AdPrivacyPrompt.PrefabKey)]
        [TestCase("", AdPrivacyPrompt.PrefabKey)]
        [TestCase("  ", AdPrivacyPrompt.PrefabKey)]
        [TestCase("  Privacy/StudioPanel  ", "Privacy/StudioPanel")]
        public void PromptResourcePathUsesConfiguredKeyOrPackageDefault(string path, string expected)
        {
            // 缺少路径字段模拟尚未重新导出的旧配置。
            string json = path == null ? "{}" : "{\"m_PrePromptPrefab\":\"" + path + "\"}";
            // 从正式配置使用的序列化类型读取运行时路径。
            var config = UnityEngine.JsonUtility.FromJson<AdPrivacyPluginConfig>(json);
            Assert.That(config.PrePromptPrefab, Is.EqualTo(expected));
        }

        /// <summary>
        /// 首次安装没有 TCF 标记或旧标记不适用时，仍以本轮 UMP 要求和可用性为准。
        /// </summary>
        /// <param name="formAvailable">UMP 是否有可展示的表单。</param>
        /// <param name="storedGdprApplies">本地已保存的 GDPR 适用标记。</param>
        /// <param name="expected">是否应选择 GDPR 启动分支。</param>
        [TestCase(true, true, true)]
        [TestCase(true, null, true)]
        [TestCase(true, false, true)]
        [TestCase(false, true, false)]
        public void RequiredFormUsesAvailabilityWithoutStoredTcf(bool formAvailable, bool? storedGdprApplies, bool expected)
        {
            // 将本轮表单可用性和本地历史适用标记分开设置。
            var snapshot = new UmpSnapshot(UmpStatus.Required, formAvailable, false, false, storedGdprApplies, false, null);

            Assert.That(AdPrivacyRules.SelectStartupPath(snapshot, string.Empty, UmpDebugGeography.Disabled),
                Is.EqualTo(expected ? StartupPrivacyPath.GdprForm : StartupPrivacyPath.OtherForm));
        }

        /// <summary>
        /// 开启才插入 GDPR 预弹框，旧展示或待确认记录均抑制重复展示。
        /// </summary>
        /// <param name="enabled">是否开启 GDPR 前业务预弹。</param>
        /// <param name="displayState">存储中的展示记录值。</param>
        /// <param name="expected">本次是否应展示业务预弹框。</param>
        [TestCase(false, 0, false)]
        [TestCase(true, 0, true)]
        [TestCase(true, 1, false)]
        [TestCase(true, 2, false)]
        public void GdprPrePromptChecksSwitchAndSharedDisplayRecord(bool enabled, int displayState, bool expected)
        {
            Assert.That(AdPrivacyRules.ShouldShowPrePrompt(StartupPrivacyPath.GdprForm, true, enabled,
                (PrePromptDisplayState)displayState), Is.EqualTo(expected));
        }

        /// <summary>
        /// 无需展示的 GDPR 分支不显示业务弹窗，其他地区的首启独立于 GDPR 开关。
        /// </summary>
        [Test]
        public void GdprSwitchDoesNotAffectTheOutsideRegionPrompt()
        {
            Assert.That(AdPrivacyRules.ShouldShowPrePrompt(StartupPrivacyPath.OutsideGdpr, true, false,
                PrePromptDisplayState.Available), Is.True);
            Assert.That(AdPrivacyRules.ShouldShowPrePrompt(StartupPrivacyPath.NoForm, true, true,
                PrePromptDisplayState.Available), Is.False);
        }

        /// <summary>
        /// 业务预弹总开关关闭时，非 GDPR 地区及已勾选 GDPR 前预弹的地区都不能显示业务页。
        /// </summary>
        [Test]
        public void MasterSwitchOverridesBothStartupPaths()
        {
            Assert.That(AdPrivacyRules.ShouldShowPrePrompt(StartupPrivacyPath.GdprForm, false, true, PrePromptDisplayState.Available), Is.False);
            Assert.That(AdPrivacyRules.ShouldShowPrePrompt(StartupPrivacyPath.OutsideGdpr, false, true, PrePromptDisplayState.Available), Is.False);
        }

        /// <summary>
        /// UMP 允许广告仍须结合 Purpose 1 决定是否请求系统跟踪授权。
        /// </summary>
        /// <param name="purposeOne">TCF 目的 1 的同意、拒绝或未知状态。</param>
        /// <param name="expected">是否应继续检查系统 ATT。</param>
        [TestCase(true, true)]
        [TestCase(false, false)]
        [TestCase(null, false)]
        public void PurposeOneGatesAttIndependentlyOfAdEligibility(bool? purposeOne, bool? expected)
        {
            // 已有选择时由目的首位决定是否请求 ATT。
            var snapshot = new UmpSnapshot(UmpStatus.Obtained, false, true, true, true, purposeOne, null);

            Assert.That(AdPrivacyRules.ShouldRequestTracking(snapshot), Is.EqualTo(expected));
        }

        /// <summary>
        /// 已收集选择但适用性未知时，必须确认目的 1 同意。明确拒绝优先于不适用标记。
        /// </summary>
        /// <param name="gdpr">本机 GDPR 适用标记。</param>
        /// <param name="purpose">目的 1 的选择，缺失时为空。</param>
        /// <param name="expected">预期是否检查系统授权。</param>
        [TestCase(null, true, true)]
        [TestCase(null, null, false)]
        [TestCase(false, false, false)]
        [TestCase(false, null, true)]
        public void CollectedChoiceRespectsPurposeOne(bool? gdpr, bool? purpose, bool expected)
        {
            // 已收集选择可能包含拒绝，不能只凭状态判断可申请跟踪。
            var collected = new UmpSnapshot(UmpStatus.Obtained, false, false, null, gdpr, purpose, null);
            Assert.That(AdPrivacyRules.ShouldRequestTracking(collected), Is.EqualTo(expected));
        }

        /// <summary>
        /// UMP 明确不要求 TCF 时，可以在没有 Purpose 1 字段的情况下检查 ATT。
        /// </summary>
        [Test]
        public void UmpNotRequiredAllowsAttWithoutTcfFields()
        {
            // 模拟本次无需收集且没有历史 TCF 字段的设备。
            var snapshot = new UmpSnapshot(UmpStatus.NotRequired, false, true, false, null, null, null);

            Assert.That(AdPrivacyRules.SelectStartupPath(snapshot, string.Empty, UmpDebugGeography.Disabled), Is.EqualTo(StartupPrivacyPath.OutsideGdpr));
            Assert.That(AdPrivacyRules.ShouldRequestTracking(snapshot), Is.True);
        }

        /// <summary>
        /// 名单内和未知地区都由 UMP 决定，名单外只跳过普通表单，仍可展示一次普通业务提示。
        /// </summary>
        [Test]
        public void CountryFilterKeepsAllThirtyThreeCountriesAndUnknown()
        {
            // 全球发布的消息在测试回包中始终要求展示。
            var snapshot = new UmpSnapshot(UmpStatus.Required, true, false, true, null, null, null);
            // 将完整产品名单与未知、非目标地区分开校验。
            const string countries = "AT BE BG HR CY CZ DK EE FI FR DE GR HU IE IT LV LT LU MT NL PL PT RO SK SI ES SE IS LI NO GB CH BR";
            foreach (string country in countries.Split(' '))
                Assert.That(AdPrivacyRules.SelectStartupPath(snapshot, country, UmpDebugGeography.Disabled),
                    Is.EqualTo(StartupPrivacyPath.GdprForm), country);
            foreach (string country in new[] { null, "" })
                Assert.That(AdPrivacyRules.SelectStartupPath(snapshot, country, UmpDebugGeography.Disabled),
                    Is.EqualTo(StartupPrivacyPath.GdprForm));
            foreach (string country in new[] { "JP", "US", "CN", "CA" })
                Assert.That(AdPrivacyRules.SelectStartupPath(snapshot, country, UmpDebugGeography.Disabled),
                    Is.EqualTo(StartupPrivacyPath.OutsideTarget), country);
            Assert.That(AdPrivacyRules.SelectStartupPath(snapshot, "US", UmpDebugGeography.Eea), Is.EqualTo(StartupPrivacyPath.GdprForm));
            Assert.That(AdPrivacyRules.SelectStartupPath(snapshot, "DE", UmpDebugGeography.RegulatedUSState), Is.EqualTo(StartupPrivacyPath.OutsideTarget));
            Assert.That(AdPrivacyRules.ShouldShowPrePrompt(StartupPrivacyPath.OutsideTarget, true, false, PrePromptDisplayState.Available), Is.True);
            Assert.That(AdPrivacyRules.ShouldShowPrePrompt(StartupPrivacyPath.OutsideTarget, true, true, PrePromptDisplayState.Consumed), Is.False);
            Assert.That(AdPrivacyRules.ShouldShowPrePrompt(StartupPrivacyPath.OutsideTarget, false, true, PrePromptDisplayState.Available), Is.False);
        }

        /// <summary>
        /// 全球消息在名单外要求表单时，首装没有目的 1 仍检查 ATT。名单内和国家未知仍需等待表单。
        /// </summary>
        /// <param name="country">选择普通启动表单时的网络国家码。</param>
        /// <param name="gdpr">业务提示关闭时读取的 GDPR 适用标记。</param>
        /// <param name="expected">是否应检查 ATT，空值表示仍在等待表单。</param>
        [TestCase("AU", true, true)]
        [TestCase("CA", null, true)]
        [TestCase("FR", true, null)]
        [TestCase("", true, null)]
        public void OnlyDeliberatelySkippedRequiredCanFinishWithoutConsent(string country, bool? gdpr, bool? expected)
        {
            // 使用真机日志中的可用表单和关闭地区模拟的组合。
            var required = new UmpSnapshot(UmpStatus.Required, true, false, true, gdpr, null, null);
            // 模拟 iOS 仅使用本轮网络国家选路径。
            var path = AdPrivacyRules.SelectStartupPath(required, country, UmpDebugGeography.Disabled);
            // 只有选中名单外路径时才保留当时的状态。
            UmpStatus? outside = path == StartupPrivacyPath.OutsideTarget ? required.Status : null;
            Assert.That(AdPrivacyRules.ShouldRequestTracking(required, outside), Is.EqualTo(expected));
        }

        /// <summary>
        /// 名单外的例外只用于未收集选择的启动流程，不能绕过新的必需表单或已收集选择的目的 1 检查。
        /// </summary>
        /// <param name="initial">选中名单外路径时的状态，其他路径为空。</param>
        /// <param name="current">结束业务提示或恢复前台时的最新状态。</param>
        /// <param name="expected">是否检查 ATT，空值表示等待表单。</param>
        [TestCase((int)UmpStatus.NotRequired, (int)UmpStatus.NotRequired, true)]
        [TestCase(null, (int)UmpStatus.NotRequired, false)]
        [TestCase((int)UmpStatus.NotRequired, (int)UmpStatus.Required, null)]
        [TestCase((int)UmpStatus.Unknown, (int)UmpStatus.Required, null)]
        [TestCase((int)UmpStatus.Required, (int)UmpStatus.Unknown, null)]
        [TestCase((int)UmpStatus.Required, (int)UmpStatus.Obtained, false)]
        public void OutsideTargetRespectsUpdatedConsentStatus(int? initial, int current, bool? expected)
        {
            // 模拟全球消息标记适用但没有目的 1 的设备。
            var snapshot = new UmpSnapshot((UmpStatus)current, true, false, true, true, null, null);
            Assert.That(AdPrivacyRules.ShouldRequestTracking(snapshot, (UmpStatus?)initial), Is.EqualTo(expected));
        }
    }
}
