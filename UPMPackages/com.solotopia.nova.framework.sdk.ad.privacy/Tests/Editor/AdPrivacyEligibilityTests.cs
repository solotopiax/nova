/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  AdPrivacyEligibilityTests.cs
 * author:    Solotopia
 * created:   2026/12/11
 * descrip:   验证广告隐私启动顺序和 UMP 操作失败时的广告许可
 ***************************************************************/

using System.Reflection;
using System.Threading;
using Cysharp.Threading.Tasks;
using NUnit.Framework;

namespace NovaFramework.SDK.AdPrivacy.Tests.Editor
{
    using Runtime;

    /// <summary>
    /// 用受控平台回调驱动正式启动与设置页流程，不触碰设备存档或原生界面。
    /// </summary>
    public sealed class AdPrivacyEligibilityTests
    {
        /// <summary>
        /// 用于装配当前用例的插件和安装级展示记录。
        /// </summary>
        private const BindingFlags c_PrivateInstance = BindingFlags.Instance | BindingFlags.NonPublic;

        /// <summary>
        /// 当前测试独占的广告隐私插件。
        /// </summary>
        private AdPrivacyPlugin m_Plugin;

        /// <summary>
        /// 可分别控制 UMP、表单及系统授权回执的平台。
        /// </summary>
        private StartupPlatform m_Platform;

        /// <summary>
        /// 在空生命周期中装配平台替身，模拟当前安装已经展示过业务弹框。
        /// </summary>
        [SetUp]
        public void SetUp()
        {
            m_Plugin = new AdPrivacyPlugin();
            m_Platform = new TrackingStartupPlatform();
            typeof(AdPrivacyPlugin).GetField("m_Platform", c_PrivateInstance).SetValue(m_Plugin, m_Platform);
            typeof(AdPrivacyPlugin).GetField("m_Config", c_PrivateInstance).SetValue(m_Plugin, new AdPrivacyPluginConfig());
            // 仅使用默认已展示的内存状态，禁止测试读取或改写真机记录。
            var record = typeof(AdPrivacyPlugin).GetField("m_Record", c_PrivateInstance).GetValue(m_Plugin);
            typeof(CmpDisplayRecord).GetField("m_Loaded", c_PrivateInstance).SetValue(record, true);
        }

        /// <summary>
        /// 释放当前用例的插件及未完成的等待者。
        /// </summary>
        [TearDown]
        public void TearDown() => m_Plugin.DisposeAsync(CancellationToken.None).GetAwaiter().GetResult();

        /// <summary>
        /// 仅提供 UMP 能力的平台在更新失败后直接结束，无需等待不存在的系统跟踪请求。
        /// </summary>
        [Test]
        public void PlatformWithoutTrackingCanFinishAfterUpdateFailure()
        {
            m_Platform = new StartupPlatform { Updated = false };
            typeof(AdPrivacyPlugin).GetField("m_Platform", c_PrivateInstance).SetValue(m_Plugin, m_Platform);
            RunStartup().GetAwaiter().GetResult();
            Assert.That(m_Platform.TrackingCount, Is.Zero);
            Assert.That(m_Plugin.CanRequestAds, Is.True);
        }

        /// <summary>
        /// 原生 UMP 返回错误码时，即使旧标记为不适用 GDPR，也跳过 ATT 和旧设置入口。
        /// </summary>
        [Test]
        public void NativeUpdateErrorSkipsTracking()
        {
            m_Platform.Snapshot = new UmpSnapshot(UmpStatus.Unknown, false, false, null, false, null, null);
            m_Platform.PendingUpdate = new UniTaskCompletionSource<bool>();
            // 通过模拟的原生回调完成这次更新。
            var startup = RunStartup();
            m_Platform.PendingUpdate.TrySetException(new UmpOperationException(3));
            Assert.That(m_Platform.TrackingCount, Is.Zero);
            startup.GetAwaiter().GetResult();
            Assert.That(m_Plugin.RequiresPrivacyOptions, Is.False);
            Assert.That(m_Plugin.CanRequestAds, Is.True);
        }

        /// <summary>
        /// 更新失败或平台抛错后跳过 ATT，只放行一次广告，不恢复旧的 UMP 快照。
        /// </summary>
        /// <param name="throws">平台是否通过异常结束更新。</param>
        [TestCase(false)]
        [TestCase(true)]
        public void FailedUpdateAllowsAdsOnceWithoutUsingStaleConsent(bool throws)
        {
            m_Platform.Snapshot = new UmpSnapshot(UmpStatus.Obtained, false, true, true, true, true, "old");
            m_Platform.PendingUpdate = new UniTaskCompletionSource<bool>();
            // 记录广告渠道收到的放行次数。
            int notifications = 0;
            m_Plugin.AdRequestEligibilityChanged += allowed => { if (allowed) notifications++; };
            // 等待广告的调用方必须在失败结算时被唤醒。
            var permission = m_Plugin.WaitForAdRequestsAsync();
            // 验证更新回调到达之前广告渠道仍在等待。
            var startup = RunStartup();
            Assert.That(permission.Status, Is.EqualTo(UniTaskStatus.Pending));
            Assert.That(m_Plugin.CanRequestAds, Is.False);
            if (throws) m_Platform.PendingUpdate.TrySetException(new System.InvalidOperationException());
            else m_Platform.PendingUpdate.TrySetResult(false);
            Assert.That(m_Plugin.WaitForFlowAsync().Status, Is.EqualTo(UniTaskStatus.Succeeded));
            startup.GetAwaiter().GetResult();
            m_Plugin.OnFocus(true);
            Assert.That(m_Platform.UpdateCount, Is.EqualTo(1));
            Assert.That(m_Platform.TrackingCount, Is.Zero);
            Assert.That(m_Platform.PresentCount, Is.Zero);
            Assert.That(m_Platform.SnapshotReads, Is.Zero);
            Assert.That(m_Plugin.RequiresPrivacyOptions, Is.False);
            Assert.That(permission.Status, Is.EqualTo(UniTaskStatus.Succeeded));
            Assert.That(notifications, Is.EqualTo(1));
            Assert.That(m_Plugin.CanRequestAds, Is.True);
        }

        /// <summary>
        /// 预加载失败或展示前失败都跳过 ATT，保留本轮更新已确认的设置入口。
        /// </summary>
        /// <param name="gdpr">是否使用预先加载的 GDPR 表单。</param>
        /// <param name="loaded">独立加载是否成功。</param>
        [TestCase(true, false)]
        [TestCase(true, true)]
        [TestCase(false, true)]
        public void FailedFormSkipsTrackingAndKeepsOptions(bool gdpr, bool loaded)
        {
            m_Platform.Snapshot = new UmpSnapshot(UmpStatus.Required, gdpr, false, true, gdpr, true, "current");
            m_Platform.Loaded = loaded;
            m_Platform.FormCompleted = false;
            RunStartup().GetAwaiter().GetResult();
            Assert.That(m_Platform.PresentCount, Is.EqualTo(loaded ? 1 : 0));
            Assert.That(m_Plugin.RequiresPrivacyOptions, Is.True);
            Assert.That(m_Plugin.CanRequestAds, Is.True);
            Assert.That(m_Plugin.ShowPrivacyOptionsAsync().GetAwaiter().GetResult(), Is.False);
            Assert.That(m_Plugin.CanRequestAds, Is.True);
            Assert.That(m_Platform.TrackingCount, Is.Zero);
        }

        /// <summary>
        /// 明确拒绝时跳过 ATT。独立预加载失败也不能使用过期的广告许可。
        /// </summary>
        /// <param name="updated">是否完成更新后在预加载阶段失败。</param>
        [TestCase(false)]
        [TestCase(true)]
        public void FailureRespectsExplicitPurposeOneDenial(bool updated)
        {
            m_Platform.Updated = updated;
            m_Platform.Loaded = false;
            m_Platform.Snapshot = new UmpSnapshot(UmpStatus.Required, true, false, true, true, false, null);
            RunStartup().GetAwaiter().GetResult();
            Assert.That(m_Platform.TrackingCount, Is.Zero);
            Assert.That(m_Platform.PresentCount, Is.Zero);
            Assert.That(m_Plugin.RequiresPrivacyOptions, Is.EqualTo(updated));
            Assert.That(m_Plugin.CanRequestAds, Is.True);
        }

        /// <summary>
        /// 已经放行后补请求必须重新检查当前选择，拒绝、未完成表单和插件释放都不能继续申请。
        /// </summary>
        /// <param name="status">恢复时的最新 UMP 状态。</param>
        /// <param name="purpose">恢复时的目的 1 标记。</param>
        /// <param name="dispose">恢复前台时插件是否已释放。</param>
        [TestCase((int)UmpStatus.Obtained, false, false)]
        [TestCase((int)UmpStatus.Required, true, false)]
        [TestCase((int)UmpStatus.Obtained, true, true)]
        public void TrackingRetryRequiresCurrentEligibility(int status, bool purpose, bool dispose)
        {
            m_Platform.Snapshot = new UmpSnapshot(UmpStatus.Obtained, false, true, false, true, true, "first");
            m_Platform.Tracking.TrySetResult(false);
            RunStartup().GetAwaiter().GetResult();
            Assert.That(m_Platform.TrackingCount, Is.EqualTo(1));
            Assert.That(m_Plugin.CanRequestAds, Is.True);
            m_Platform.Snapshot = new UmpSnapshot((UmpStatus)status, true, false, false, false, purpose, "changed");
            if (dispose) m_Plugin.DisposeAsync(CancellationToken.None).GetAwaiter().GetResult();
            m_Plugin.OnFocus(true);
            Assert.That(m_Platform.TrackingCount, Is.EqualTo(1));
            Assert.That(m_Platform.UpdateCount, Is.EqualTo(1));
            Assert.That(m_Plugin.CanRequestAds, Is.EqualTo(!dispose));
        }

        /// <summary>
        /// 同一个模拟配置只影响平台确认的测试机，另一台设备沿用真实国家和官方表单。
        /// </summary>
        /// <param name="verified">平台是否确认当前设备可使用该地区。</param>
        [TestCase(true)]
        [TestCase(false)]
        public void DebugRegionAppliesOnlyToVerifiedDevice(bool verified)
        {
            // 相同安装包写入统一模拟地区，本机认证结果由平台提供。
            var config = UnityEngine.JsonUtility.FromJson<AdPrivacyPluginConfig>(
                "{\"m_DebugGeography\":3,\"m_TestDeviceHashedId\":\"test\"}");
            m_Platform.EffectiveDebugGeography = verified ? config.GetDebugGeography(true, out _) : UmpDebugGeography.Disabled;
            // 明确的欧洲国家使两个测试分支的路径具有可比性。
            var snapshot = new UmpSnapshot(UmpStatus.Required, true, false, false, true, null, null);
            Assert.That(AdPrivacyRules.SelectStartupPath(snapshot, "DE", m_Platform.EffectiveDebugGeography),
                Is.EqualTo(verified ? StartupPrivacyPath.OutsideTarget : StartupPrivacyPath.GdprForm));
        }

        /// <summary>
        /// 初始化期间启动的 UMP 更新在插件释放后失败，不得再请求 ATT 或放行广告。
        /// </summary>
        [Test]
        public void DisposedPluginIgnoresLateUpdateFailure()
        {
            m_Platform.PendingUpdate = new UniTaskCompletionSource<bool>();
            m_Plugin.InitializeAsync(new AdPrivacyPluginConfig(), CancellationToken.None).GetAwaiter().GetResult();
            Assert.That(m_Platform.UpdateCount, Is.EqualTo(1));
            m_Plugin.DisposeAsync(CancellationToken.None).GetAwaiter().GetResult();
            m_Platform.PendingUpdate.TrySetResult(false);
            Assert.That(m_Platform.TrackingCount, Is.Zero);
            Assert.That(m_Plugin.CanRequestAds, Is.False);
        }

        /// <summary>
        /// 编辑器关闭总开关时不初始化预览资源，首轮等待正常结束。
        /// </summary>
        [Test]
        public void DisabledPromptSkipsEditorPreview()
        {
            typeof(AdPrivacyPlugin).GetField("m_Platform", c_PrivateInstance).SetValue(m_Plugin, null);
            // 不存在的地址必须被忽略。
            var config = UnityEngine.JsonUtility.FromJson<AdPrivacyPluginConfig>("{\"m_ShowPrePrompt\":false,\"m_PrePromptPrefab\":\"Missing/Panel\"}");
            m_Plugin.InitializeAsync(config, CancellationToken.None).GetAwaiter().GetResult();
            Assert.That(m_Plugin.WaitForFlowAsync().Status, Is.EqualTo(UniTaskStatus.Succeeded));
            Assert.That(m_Plugin.CanRequestAds, Is.False);
        }

        /// <summary>
        /// 关闭业务预弹框时初始化立即发起 UMP，等待适用的 ATT，不消耗预弹记录。
        /// </summary>
        /// <param name="globalMessage">是否模拟名单外仍收到全球必需表单的情况。</param>
        [TestCase(false)]
        [TestCase(true)]
        public void DisabledPromptKeepsTrackingGateAndUnusedOpportunity(bool globalMessage)
        {
            // 即使保留了前置开关和无效的自定义路径，也不得尝试打开业务面板。
            var config = UnityEngine.JsonUtility.FromJson<AdPrivacyPluginConfig>("{\"m_ShowPrePrompt\":false,\"m_ShowPrePromptBeforeGdpr\":true,\"m_PrePromptPrefab\":\"Missing/Panel\"}");
            // 仅测试内存中的首次展示机会。
            var record = (CmpDisplayRecord)typeof(AdPrivacyPlugin).GetField("m_Record", c_PrivateInstance).GetValue(m_Plugin);
            typeof(CmpDisplayRecord).GetProperty("State").SetValue(record, PrePromptDisplayState.Available);
            m_Platform.EffectiveDebugGeography = UmpDebugGeography.Other;
            m_Platform.Snapshot = globalMessage
                ? new UmpSnapshot(UmpStatus.Required, true, false, true, true, null, null)
                : new UmpSnapshot(UmpStatus.NotRequired, false, true, false, false, null, null);
            m_Plugin.InitializeAsync(config, CancellationToken.None).GetAwaiter().GetResult();
            Assert.That(m_Platform.UpdateCount, Is.EqualTo(1));
            Assert.That(m_Platform.PresentCount, Is.Zero);
            Assert.That(m_Platform.TrackingCount, Is.EqualTo(1));
            Assert.That(m_Plugin.CanRequestAds, Is.False);
            m_Platform.Tracking.TrySetResult(true);
            m_Plugin.WaitForFlowAsync().GetAwaiter().GetResult();
            Assert.That(m_Plugin.CanRequestAds, Is.True);
            Assert.That(record.State, Is.EqualTo(PrePromptDisplayState.Available));
        }

        /// <summary>
        /// 美国适用州可以只要求提供选项。启动不自动打开表单，广告仍等 ATT 回执。
        /// </summary>
        [Test]
        public void OptionsOnlyRegionDoesNotRequireAnOptOutBeforeAds()
        {
            m_Platform.Snapshot = new UmpSnapshot(UmpStatus.NotRequired, false, false, true, false, null, "gpp");
            // 本轮应直接进入系统跟踪授权。
            var startup = RunStartup();
            Assert.That(m_Platform.UpdateCount, Is.EqualTo(1));
            Assert.That(m_Platform.PresentCount, Is.Zero);
            Assert.That(m_Platform.TrackingCount, Is.EqualTo(1));
            Assert.That(m_Plugin.CanRequestAds, Is.False);
            Assert.That(m_Plugin.ShowPrivacyOptionsAsync().GetAwaiter().GetResult(), Is.False);
            m_Platform.Tracking.TrySetResult(true);
            startup.GetAwaiter().GetResult();
            Assert.That(m_Plugin.RequiresPrivacyOptions, Is.True);
            Assert.That(m_Plugin.CanRequestAds, Is.True);
            Assert.That(m_Platform.PresentCount, Is.Zero);
            Assert.That(m_Plugin.ShowPrivacyOptionsAsync().GetAwaiter().GetResult(), Is.True);
            Assert.That(m_Platform.LastForm, Is.EqualTo(UmpForm.PrivacyOptions));
            Assert.That(m_Plugin.ShowPrivacyOptionsAsync().GetAwaiter().GetResult(), Is.True);
            Assert.That(m_Platform.PresentCount, Is.EqualTo(2));
            Assert.That(m_Platform.UpdateCount, Is.EqualTo(1));
        }

        /// <summary>
        /// 更新成功后仅在 UMP 明确要求时发布一次设置入口变化。
        /// </summary>
        /// <param name="required">更新后实际获得的入口要求。</param>
        [TestCase(true)]
        [TestCase(false)]
        [TestCase(null)]
        public void OptionsRefreshOnlyAfterSuccessfulUpdate(bool? required)
        {
            // 记录页面实际收到的通知，不依赖广告许可事件。
            var changes = new System.Collections.Generic.List<bool>();
            Runtime.AdPrivacy.PrivacyOptionsRequirementChanged += changes.Add;
            try
            {
                m_Platform.Snapshot = new UmpSnapshot(UmpStatus.Obtained, false, false, required, true, false, "current");
                RunStartup().GetAwaiter().GetResult();
                Assert.That(m_Plugin.RequiresPrivacyOptions, Is.EqualTo(required == true));
                Assert.That(changes.Count, Is.EqualTo(required == true ? 1 : 0));
                Assert.That(m_Plugin.ShowPrivacyOptionsAsync().GetAwaiter().GetResult(), Is.EqualTo(required == true));
                Assert.That(m_Plugin.CanRequestAds, Is.True);
                Assert.That(m_Platform.TrackingCount, Is.Zero);
                Assert.That(m_Platform.PresentCount, Is.EqualTo(required == true ? 1 : 0));
            }
            finally
            {
                Runtime.AdPrivacy.PrivacyOptionsRequirementChanged -= changes.Add;
            }
        }

        /// <summary>
        /// 点击隐私选项后关掉业务页，只取消本页等待。原生表单仍独占入口并结算新的 GPP 选择。
        /// </summary>
        [Test]
        public void CancelledPageCannotOpenAnotherFormOrReuseOldInventory()
        {
            m_Platform.Snapshot = new UmpSnapshot(UmpStatus.NotRequired, false, true, true, false, null, "gpp-old");
            m_Platform.Tracking.TrySetResult(true);
            RunStartup().GetAwaiter().GetResult();
            Assert.That(m_Plugin.CanRequestAds, Is.True);
            m_Platform.PendingOptions = new UniTaskCompletionSource<bool>();
            // 页面令牌只拥有本次点击的等待。
            using var page = new CancellationTokenSource();
            // 由原生返回前的等待模拟快速关页。
            var first = m_Plugin.ShowPrivacyOptionsAsync(page.Token);
            Assert.That(m_Plugin.CanRequestAds, Is.False);
            page.Cancel();
            Assert.Throws<System.OperationCanceledException>(() => first.GetAwaiter().GetResult());
            Assert.That(m_Plugin.ShowPrivacyOptionsAsync().GetAwaiter().GetResult(), Is.False);
            Assert.That(m_Platform.PresentCount, Is.EqualTo(1));
            m_Platform.Snapshot = new UmpSnapshot(UmpStatus.NotRequired, false, true, false, false, null, "gpp-new");
            m_Platform.PendingOptions.TrySetResult(true);
            Assert.That(m_Plugin.RequiresPrivacyOptions, Is.False);
            Assert.That(m_Plugin.CanRequestAds, Is.False);
            Assert.That(m_Plugin.ShowPrivacyOptionsAsync().GetAwaiter().GetResult(), Is.False);
        }

        /// <summary>
        /// 业务预弹框中断后仍允许主动管理隐私，不能借此跨过启动授权或恢复广告。
        /// </summary>
        [Test]
        public void BrokenPromptDoesNotDisableRequiredPrivacyOptions()
        {
            m_Platform.Snapshot = new UmpSnapshot(UmpStatus.Obtained, false, false, true, true, false, "same");
            RunStartup().GetAwaiter().GetResult();
            typeof(AdPrivacyPlugin).GetField("m_BusinessPromptInterrupted", c_PrivateInstance).SetValue(m_Plugin, true);
            m_Platform.Snapshot = new UmpSnapshot(UmpStatus.Obtained, false, true, true, true, false, "same");
            Assert.That(m_Plugin.ShowPrivacyOptionsAsync().GetAwaiter().GetResult(), Is.True);
            Assert.That(m_Platform.LastForm, Is.EqualTo(UmpForm.PrivacyOptions));
            Assert.That(m_Plugin.CanRequestAds, Is.False);
            Assert.That(m_Platform.TrackingCount, Is.Zero);
        }

        /// <summary>
        /// SDK 初始化在 UMP 更新期间立即完成，重复初始化和前台通知不会重复发起授权。
        /// </summary>
        [Test]
        public void InitializationStartsConsentWithoutWaitingForPageOrNetwork()
        {
            m_Platform.PendingUpdate = new UniTaskCompletionSource<bool>();
            m_Platform.Snapshot = new UmpSnapshot(UmpStatus.Obtained, false, true, false, true, true, null);
            // 从插件公开生命周期进入，不调用任何业务启动接口。
            var config = new AdPrivacyPluginConfig();
            m_Plugin.InitializeAsync(config, CancellationToken.None).GetAwaiter().GetResult();
            Assert.That(m_Plugin.IsAvailable, Is.True);
            Assert.That(m_Platform.UpdateCount, Is.EqualTo(1));
            Assert.That(m_Plugin.WaitForFlowAsync().Status, Is.EqualTo(UniTaskStatus.Pending));
            m_Plugin.InitializeAsync(config, CancellationToken.None).GetAwaiter().GetResult();
            m_Plugin.OnFocus(true);
            m_Platform.PendingUpdate.TrySetResult(true);
            Assert.That(m_Plugin.CanRequestAds, Is.False);
            Assert.That(m_Platform.TrackingCount, Is.EqualTo(1));
            m_Platform.Tracking.TrySetResult(true);
            m_Plugin.WaitForFlowAsync().GetAwaiter().GetResult();
            m_Plugin.OnFocus(true);
            Assert.That(m_Platform.UpdateCount, Is.EqualTo(1));
            Assert.That(m_Plugin.CanRequestAds, Is.True);
        }

        /// <summary>
        /// 页面取消自己的等待不影响插件正在处理的 ATT，后续页面共享本轮结果。
        /// </summary>
        [Test]
        public void CancellingPageWaitDoesNotInterruptStartupTracking()
        {
            m_Platform.Snapshot = new UmpSnapshot(UmpStatus.Obtained, false, true, false, true, true, null);
            m_Plugin.InitializeAsync(new AdPrivacyPluginConfig(), CancellationToken.None).GetAwaiter().GetResult();
            // 页面切换只取消一个等待者。
            using var page = new CancellationTokenSource();
            // 模拟第一个页面关页时放弃等待。
            var first = m_Plugin.WaitForFlowAsync(page.Token);
            page.Cancel();
            Assert.Catch<System.OperationCanceledException>(() => first.GetAwaiter().GetResult());
            Assert.That(m_Plugin.CanRequestAds, Is.False);
            m_Platform.Tracking.TrySetResult(true);
            m_Plugin.WaitForFlowAsync().GetAwaiter().GetResult();
            Assert.That(m_Platform.TrackingCount, Is.EqualTo(1));
            Assert.That(m_Plugin.CanRequestAds, Is.True);
        }

        /// <summary>
        /// 明确在名单外时，普通首次提示只依赖总开关与展示记录。更新失败也要等业务页关闭。
        /// </summary>
        /// <param name="updated">本轮更新是否成功。</param>
        /// <param name="status">原生快照中的状态，更新失败时不得读取。</param>
        /// <param name="confirmed">是否明确确认业务提示。</param>
        /// <param name="allowed">业务提示结束后是否允许广告。</param>
        [TestCase(false, (int)UmpStatus.Obtained, true, true)]
        [TestCase(false, (int)UmpStatus.Obtained, false, false)]
        [TestCase(true, (int)UmpStatus.Unknown, true, false)]
        [TestCase(true, (int)UmpStatus.NotRequired, true, true)]
        [TestCase(true, (int)UmpStatus.Required, true, true)]
        public void OutsideTargetAlwaysUsesFirstPromptWhenAvailable(bool updated, int status, bool confirmed, bool allowed)
        {
            // 只开启普通预弹，模拟非目标国家。
            var config = UnityEngine.JsonUtility.FromJson<AdPrivacyPluginConfig>(
                "{\"m_ShowPrePrompt\":true,\"m_ShowPrePromptBeforeGdpr\":false,\"m_DebugGeography\":4,\"m_TestDeviceHashedId\":\"test\"}");
            m_Platform.EffectiveDebugGeography = config.GetDebugGeography(true, out _);
            typeof(AdPrivacyPlugin).GetField("m_Config", c_PrivateInstance).SetValue(m_Plugin, config);
            // 使用隔离的内存状态，避免访问真实安装记录。
            var record = typeof(AdPrivacyPlugin).GetField("m_Record", c_PrivateInstance).GetValue(m_Plugin);
            // 预先标记内存记录可消耗。
            var state = typeof(CmpDisplayRecord).GetProperty("State");
            state.SetValue(record, PrePromptDisplayState.Available);
            m_Platform.Updated = updated;
            // 全球消息标记 GDPR 适用，首装尚无目的 1。业务预弹框的展示回执不能代替 ATT。
            m_Platform.Snapshot = new UmpSnapshot((UmpStatus)status, true, false, true, true, null, null);
            // 模拟用户尚未确认业务页。
            var close = new UniTaskCompletionSource();
            // 通过注册入口模拟可见通知，写回只发生在测试内存中。
            SetPresenter((shown, _) =>
            {
                state.SetValue(record, PrePromptDisplayState.Consumed);
                shown();
                return close.Task;
            });
            // UMP 无结果时也不能越过业务页等待。
            var startup = RunStartup();
            Assert.That(startup.Status, Is.EqualTo(UniTaskStatus.Pending));
            Assert.That(m_Plugin.CanRequestAds, Is.False);
            Assert.That(m_Platform.TrackingCount, Is.Zero);
            if (confirmed) close.TrySetResult();
            else close.TrySetCanceled();
            // 更新失败的设备仅等待业务提示，正常结束后允许广告启动。
            bool tracking = updated && allowed;
            if (tracking)
            {
                Assert.That(m_Plugin.CanRequestAds, Is.False);
                Assert.That(m_Platform.TrackingCount, Is.EqualTo(1));
                m_Platform.Tracking.TrySetResult(true);
            }
            startup.GetAwaiter().GetResult();
            Assert.That(m_Platform.PresentCount, Is.Zero);
            Assert.That(m_Platform.TrackingCount, Is.EqualTo(tracking ? 1 : 0));
            if (!updated) Assert.That(m_Platform.SnapshotReads, Is.Zero);
            Assert.That(m_Plugin.CanRequestAds, Is.EqualTo(allowed));
        }

        /// <summary>
        /// 全球消息在名单外返回 Required 时仍保留原始状态和设置入口，独立等待适用的 ATT。
        /// </summary>
        /// <param name="gdpr">本机 GDPR 适用标记。</param>
        /// <param name="purpose">本机目的 1 的选择。</param>
        /// <param name="request">是否应检查系统跟踪权限。</param>
        [TestCase(null, null, true)]
        [TestCase(null, false, false)]
        [TestCase(false, false, false)]
        [TestCase(false, null, true)]
        [TestCase(true, true, true)]
        [TestCase(true, false, false)]
        [TestCase(true, null, true)]
        public void OutsideTargetSkipsOnlyStartupForm(bool? gdpr, bool? purpose, bool request)
        {
            // 通过已校验的开发测试设备模拟美国州，避免依赖测试机网络或污染全局组件。
            var config = UnityEngine.JsonUtility.FromJson<AdPrivacyPluginConfig>(
                "{\"m_DebugGeography\":3,\"m_TestDeviceHashedId\":\"test\"}");
            m_Platform.EffectiveDebugGeography = config.GetDebugGeography(true, out _);
            typeof(AdPrivacyPlugin).GetField("m_Config", c_PrivateInstance).SetValue(m_Plugin, config);
            m_Platform.Snapshot = new UmpSnapshot(UmpStatus.Required, true, false, true, gdpr, purpose, "gpp");
            // 独立控制系统回调。
            var startup = RunStartup();
            Assert.That(m_Platform.UpdateCount, Is.EqualTo(1));
            Assert.That(m_Platform.PresentCount, Is.Zero);
            Assert.That(m_Platform.TrackingCount, Is.EqualTo(request ? 1 : 0));
            if (request)
            {
                Assert.That(m_Plugin.CanRequestAds, Is.False);
                m_Platform.Tracking.TrySetResult(true);
            }
            startup.GetAwaiter().GetResult();
            Assert.That(m_Platform.Snapshot.Status, Is.EqualTo(UmpStatus.Required));
            Assert.That(m_Platform.Snapshot.CanRequestAds, Is.False);
            Assert.That(m_Plugin.CanRequestAds, Is.True);
            Assert.That(m_Plugin.RequiresPrivacyOptions, Is.True);
            Assert.That(m_Plugin.ShowPrivacyOptionsAsync().GetAwaiter().GetResult(), Is.True);
            Assert.That(m_Platform.LastForm, Is.EqualTo(UmpForm.PrivacyOptions));
            Assert.That(m_Plugin.CanRequestAds, Is.True);
        }

        /// <summary>
        /// 已展示的业务页异常关闭时，前台补试和再次调用都不能跨过确认步骤。
        /// </summary>
        /// <param name="confirmed">业务页是否明确确认关闭。</param>
        [TestCase(true)]
        [TestCase(false)]
        public void OnlyConfirmedPromptCanContinueToGdprAndTracking(bool confirmed)
        {
            // 显式开启 GDPR 前置提示，验证关闭顺序。
            var config = typeof(AdPrivacyPlugin).GetField("m_Config", c_PrivateInstance).GetValue(m_Plugin);
            typeof(AdPrivacyPluginConfig).GetField("m_ShowPrePromptBeforeGdpr", c_PrivateInstance).SetValue(config, true);
            // 取得本用例独立的内存展示记录。
            var record = typeof(AdPrivacyPlugin).GetField("m_Record", c_PrivateInstance).GetValue(m_Plugin);
            // 仅在内存模拟展示成功，避免写入用户存档。
            var state = typeof(CmpDisplayRecord).GetProperty("State");
            state.SetValue(record, PrePromptDisplayState.Available);
            // 首次安装尚未写入 TCF 标记，业务页仍应先出现。
            m_Platform.Snapshot = new UmpSnapshot(UmpStatus.Required, true, true, false, null, null, null);
            // 由测试决定用户正常确认或意外关页。
            var close = new UniTaskCompletionSource();
            // 将实际可见和用户确认分成两个独立事件。
            SetPresenter((shown, _) =>
            {
                // 用已写入的内存状态隔离真实用户存档，保留可见回执与正常关闭的先后顺序。
                state.SetValue(record, PrePromptDisplayState.Consumed);
                shown();
                return close.Task;
            });
            // 在业务页等待期间检查后续原生界面尚未启动。
            var startup = RunStartup();
            Assert.That(startup.Status, Is.EqualTo(UniTaskStatus.Pending));
            Assert.That(m_Platform.PresentCount, Is.Zero);
            Assert.That(m_Platform.TrackingCount, Is.Zero);
            Assert.That(m_Plugin.CanRequestAds, Is.False);
            m_Platform.Snapshot = new UmpSnapshot(UmpStatus.Obtained, false, true, false, true, true, null);
            if (confirmed)
            {
                close.TrySetResult();
                Assert.That(m_Plugin.CanRequestAds, Is.False);
                m_Platform.Tracking.TrySetResult(true);
            }
            else close.TrySetCanceled();
            startup.GetAwaiter().GetResult();
            m_Plugin.OnFocus(true);
            Assert.That(m_Platform.PresentCount, Is.EqualTo(confirmed ? 1 : 0));
            Assert.That(m_Platform.TrackingCount, Is.EqualTo(confirmed ? 1 : 0));
            Assert.That(m_Plugin.CanRequestAds, Is.EqualTo(confirmed));
        }

        /// <summary>
        /// 明确的 UMP 错误允许广告启动，正常返回但尚无结果时继续等待。原生请求资格只用于诊断。
        /// </summary>
        /// <param name="updated">本轮更新是否成功。</param>
        /// <param name="status">本次读取的 UMP 同意状态。</param>
        /// <param name="eligible">Google 返回的独立请求资格。</param>
        /// <param name="expected">Nova 是否应唤醒广告渠道。</param>
        [TestCase(true, (int)UmpStatus.Obtained, true, true, TestName = "StartupAllowsAdsAfterPurposeOneDeclined")]
        [TestCase(false, (int)UmpStatus.Unknown, false, true, TestName = "FailedFirstUpdateAllowsAds")]
        [TestCase(false, (int)UmpStatus.Obtained, true, true, TestName = "FailedReturningUpdateAllowsAds")]
        [TestCase(true, (int)UmpStatus.Required, true, true, TestName = "RequiredFormErrorAllowsAds")]
        [TestCase(true, (int)UmpStatus.Unknown, true, false, TestName = "UnknownUmpStatusCannotUseCachedEligibility")]
        [TestCase(true, (int)UmpStatus.Obtained, false, true, TestName = "DeclinedPurposeOneStartsAdsEvenWhenUmpEligibilityIsFalse")]
        public void StartupDistinguishesUmpErrorsFromUnresolvedConsent(bool updated, int status, bool eligible, bool expected)
        {
            // 广告聚合在收到首次流程结果后仍需拿到同一轮的放行信号。
            var permission = m_Plugin.WaitForAdRequestsAsync();
            m_Platform.Updated = updated;
            m_Platform.FormCompleted = false;
            m_Platform.Snapshot = new UmpSnapshot((UmpStatus)status, false, eligible, true, true, false, null);
            RunStartup().GetAwaiter().GetResult();

            Assert.That(m_Platform.UpdateCount, Is.EqualTo(1));
            Assert.That(m_Platform.TrackingCount, Is.Zero);
            Assert.That(m_Plugin.CanRequestAds, Is.EqualTo(expected));
            Assert.That(permission.Status, Is.EqualTo(expected ? UniTaskStatus.Succeeded : UniTaskStatus.Pending));
            Assert.That(m_Plugin.WaitForFlowAsync().Status, Is.EqualTo(UniTaskStatus.Succeeded));
        }

        /// <summary>
        /// 本轮已经完成选择但缺少有效的目的 1 同意时跳过 ATT，广告正常启动。
        /// </summary>
        /// <param name="gdprApplies">是否明确适用 GDPR。</param>
        /// <param name="purposeOne">目的首位的同意标记。</param>
        [TestCase(true, null, TestName = "MissingApplicablePurposeDoesNotCountAsDecliningTracking")]
        [TestCase(null, false, TestName = "UnknownGdprApplicabilityCannotUseAStoredPurposeBit")]
        [TestCase(false, false, TestName = "ExplicitDenialOutsideGdprSkipsTracking")]
        public void MissingConsentSkipsTrackingWithoutBlockingAds(bool? gdprApplies, bool? purposeOne)
        {
            m_Platform.Snapshot = new UmpSnapshot(UmpStatus.Obtained, false, true, true, gdprApplies, purposeOne, null);
            RunStartup().GetAwaiter().GetResult();
            Assert.That(m_Plugin.CanRequestAds, Is.True);
            Assert.That(m_Platform.TrackingCount, Is.Zero);
        }

        /// <summary>
        /// 明确不适用 GDPR、无需表单且无 TCF、或明确同意 Purpose 1 时，必须等系统 ATT 返回。
        /// </summary>
        /// <param name="status">本轮官方状态。</param>
        /// <param name="gdprApplies">是否明确适用 GDPR。</param>
        /// <param name="purposeOne">目的首位的同意标记。</param>
        [TestCase((int)UmpStatus.Obtained, false, null, TestName = "CollectedOutsideGdprWithoutDenialWaitsForTracking")]
        [TestCase((int)UmpStatus.NotRequired, null, null, TestName = "NoConsentRequiredWithoutTcfStillWaitsForTracking")]
        [TestCase((int)UmpStatus.NotRequired, true, true, TestName = "NoFormWithApplicablePurposeConsentStillWaitsForTracking")]
        public void ApplicableTrackingCompletesBeforeAds(int status, bool? gdprApplies, bool? purposeOne)
        {
            m_Platform.Snapshot = new UmpSnapshot((UmpStatus)status, false, false, true, gdprApplies, purposeOne, null);
            // 系统仍未答复时保持本轮广告许可关闭。
            var startup = RunStartup();
            Assert.That(m_Platform.TrackingCount, Is.EqualTo(1));
            Assert.That(startup.Status, Is.EqualTo(UniTaskStatus.Pending));
            Assert.That(m_Plugin.CanRequestAds, Is.False);
            m_Platform.Tracking.TrySetResult(true);
            startup.GetAwaiter().GetResult();
            Assert.That(m_Plugin.CanRequestAds, Is.True);
        }

        /// <summary>
        /// 系统操作期间 TCF 变为未知，不影响已完成的启动步骤。
        /// </summary>
        [Test]
        public void TrackingReturnDoesNotRequireNewConsent()
        {
            m_Platform.Snapshot = new UmpSnapshot(UmpStatus.Obtained, false, true, true, false, null, null);
            // 启动时与系统回调时分别提供不同的适用性。
            var startup = RunStartup();
            m_Platform.Snapshot = new UmpSnapshot(UmpStatus.Obtained, false, true, true, null, null, null);
            m_Platform.Tracking.TrySetResult(true);
            startup.GetAwaiter().GetResult();
            Assert.That(m_Platform.TrackingCount, Is.EqualTo(1));
            Assert.That(m_Plugin.CanRequestAds, Is.True);
        }

        /// <summary>
        /// 应展示的业务界面在未报告可见时结束，后续官方授权与广告都必须等待。
        /// </summary>
        [Test]
        public void ReturningBeforeBusinessPromptIsShownKeepsAdsPaused()
        {
            // 恢复首次机会以模拟业务层没有报告展示。
            var record = typeof(AdPrivacyPlugin).GetField("m_Record", c_PrivateInstance).GetValue(m_Plugin);
            typeof(CmpDisplayRecord).GetProperty("State").SetValue(record, PrePromptDisplayState.Available);
            m_Platform.Snapshot = new UmpSnapshot(UmpStatus.NotRequired, false, true, false, null, null, null);
            // 统计业务回调次数，确认测试实际进入了提示分支。
            int calls = 0;
            SetPresenter((_, _) =>
            {
                calls++;
                return UniTask.CompletedTask;
            });
            RunStartup().GetAwaiter().GetResult();
            Assert.That(calls, Is.EqualTo(1));
            Assert.That(m_Plugin.CanRequestAds, Is.False);
            Assert.That(m_Platform.TrackingCount, Is.Zero);
        }

        /// <summary>
        /// 系统返回未决定后只在恢复前台时补请求一次，不重跑 UMP，也不撤回或重复放行广告。
        /// </summary>
        [Test]
        public void UndeterminedTrackingRetriesOnceWithoutRestartingAds()
        {
            // 已看过业务提示的名单外设备即使带有全球消息的 GDPR 标记，仍需检查系统权限。
            m_Platform.EffectiveDebugGeography = UmpDebugGeography.Other;
            m_Platform.Snapshot = new UmpSnapshot(UmpStatus.Required, true, false, true, true, null, "same");
            // 记录广告许可的全部变化，确保补请求没有再次启动渠道。
            var changes = new System.Collections.Generic.List<bool>();
            m_Plugin.AdRequestEligibilityChanged += changes.Add;
            // 首轮等待系统返回，恢复焦点时不能叠加请求。
            var first = RunStartup();
            m_Plugin.OnFocus(true);
            Assert.That(first.Status, Is.EqualTo(UniTaskStatus.Pending));
            Assert.That(m_Plugin.CanRequestAds, Is.False);
            m_Platform.Tracking.TrySetResult(false);
            first.GetAwaiter().GetResult();
            Assert.That(m_Plugin.CanRequestAds, Is.True);
            m_Platform.Tracking = new UniTaskCompletionSource<bool>();
            m_Plugin.OnFocus(false);
            Assert.That(m_Platform.TrackingCount, Is.EqualTo(1));
            m_Plugin.OnFocus(true);
            m_Plugin.OnFocus(true);
            Assert.That(m_Platform.TrackingCount, Is.EqualTo(2));
            Assert.That(m_Plugin.CanRequestAds, Is.True);
            Assert.That(m_Plugin.ShowPrivacyOptionsAsync().GetAwaiter().GetResult(), Is.False);
            m_Platform.Tracking.TrySetResult(false);
            m_Plugin.OnFocus(true);
            Assert.That(m_Platform.TrackingCount, Is.EqualTo(2));
            Assert.That(m_Platform.UpdateCount, Is.EqualTo(1));
            Assert.That(m_Platform.PresentCount, Is.Zero);
            Assert.That(changes, Is.EqualTo(new[] { true }));
            Assert.That(m_Plugin.ShowPrivacyOptionsAsync().GetAwaiter().GetResult(), Is.True);
        }

        /// <summary>
        /// 用户打开隐私选项时不能叠加 ATT，表单失败或已改选后也不能恢复旧的补请求机会。
        /// </summary>
        /// <param name="changed">是否成功提交了新的选择，否表示原生展示失败。</param>
        [TestCase(true)]
        [TestCase(false)]
        public void PrivacyOptionsCanInvalidateTrackingRetry(bool changed)
        {
            m_Platform.Snapshot = new UmpSnapshot(UmpStatus.NotRequired, false, true, true, false, null, "before");
            m_Platform.Tracking.TrySetResult(false);
            RunStartup().GetAwaiter().GetResult();
            m_Platform.PendingOptions = new UniTaskCompletionSource<bool>();
            // 系统表单占用入口期间，焦点变化不能发起补请求。
            var options = m_Plugin.ShowPrivacyOptionsAsync();
            m_Plugin.OnFocus(true);
            Assert.That(m_Platform.TrackingCount, Is.EqualTo(1));
            if (changed)
                m_Platform.Snapshot = new UmpSnapshot(UmpStatus.Obtained, false, true, true, true, false, "after");
            m_Platform.PendingOptions.TrySetResult(changed);
            Assert.That(options.GetAwaiter().GetResult(), Is.EqualTo(changed));
            m_Plugin.OnFocus(true);
            Assert.That(m_Platform.TrackingCount, Is.EqualTo(1));
            Assert.That(m_Plugin.CanRequestAds, Is.EqualTo(!changed));
        }

        /// <summary>
        /// 已取得系统决定或调用抛错时均结束本轮，不安排恢复前台补请求。
        /// </summary>
        /// <param name="throws">原生调用是否抛错。</param>
        [TestCase(true)]
        [TestCase(false)]
        public void SettledOrFailedTrackingDoesNotRetry(bool throws)
        {
            m_Platform.Snapshot = new UmpSnapshot(UmpStatus.Obtained, false, true, true, true, true, "same");
            // 系统回调到达前仍需保护广告和设置入口。
            var first = RunStartup();
            Assert.That(m_Plugin.CanRequestAds, Is.False);
            Assert.That(m_Plugin.ShowPrivacyOptionsAsync().GetAwaiter().GetResult(), Is.False);
            if (throws) m_Platform.Tracking.TrySetException(new System.InvalidOperationException());
            else m_Platform.Tracking.TrySetResult(true);
            first.GetAwaiter().GetResult();
            m_Plugin.OnFocus(true);
            Assert.That(m_Plugin.CanRequestAds, Is.True);
            Assert.That(m_Platform.UpdateCount, Is.EqualTo(1));
            Assert.That(m_Platform.TrackingCount, Is.EqualTo(1));
        }

        /// <summary>
        /// UMP 正常回调却仍未决定时，用户从设置补选即可恢复首次广告许可，不能依赖前台重试。
        /// </summary>
        /// <param name="purpose">目的 1 的最新选择。</param>
        [TestCase(false)]
        [TestCase(true)]
        [TestCase(null)]
        public void FirstValidChoiceInOptionsCanStartAds(bool? purpose)
        {
            m_Platform.Snapshot = new UmpSnapshot(UmpStatus.Unknown, false, false, true, true, null, null);
            // 用尽首次恢复前台的机会后，广告仍在等待。
            var permission = m_Plugin.WaitForAdRequestsAsync();
            RunStartup().GetAwaiter().GetResult();
            m_Plugin.OnFocus(true);
            Assert.That(permission.Status, Is.EqualTo(UniTaskStatus.Pending));
            m_Platform.PendingOptions = new UniTaskCompletionSource<bool>();
            // 在官方表单实际打开后再交付新的 TCF。
            var options = m_Plugin.ShowPrivacyOptionsAsync();
            m_Platform.Snapshot = new UmpSnapshot(UmpStatus.Obtained, false, false, true, true, purpose, "new");
            m_Platform.PendingOptions.TrySetResult(true);
            if (purpose == true)
            {
                Assert.That(permission.Status, Is.EqualTo(UniTaskStatus.Pending));
                m_Platform.Tracking.TrySetResult(false);
            }
            Assert.That(options.GetAwaiter().GetResult(), Is.True);
            Assert.That(m_Platform.TrackingCount, Is.EqualTo(purpose == true ? 1 : 0));
            Assert.That(permission.Status, Is.EqualTo(UniTaskStatus.Succeeded));
            Assert.That(m_Plugin.CanRequestAds, Is.True);
        }

        /// <summary>
        /// 更新出错时未知、无效或缺少目的 1 都不允许申请 ATT，旧的无需收集状态无效。
        /// </summary>
        /// <param name="applies">官方 GDPR 适用性。</param>
        /// <param name="purpose">目的 1 官方记录。</param>
        [TestCase(null, null)]
        [TestCase(null, true)]
        [TestCase(null, false)]
        [TestCase(true, null)]
        public void UpdateErrorCannotAssumeTrackingConsent(bool? applies, bool? purpose)
        {
            m_Platform.Updated = false;
            m_Platform.Snapshot = new UmpSnapshot(UmpStatus.NotRequired, false, true, true, applies, purpose, "old");
            RunStartup().GetAwaiter().GetResult();
            Assert.That(m_Platform.TrackingCount, Is.Zero);
            Assert.That(m_Plugin.RequiresPrivacyOptions, Is.False);
            Assert.That(m_Plugin.CanRequestAds, Is.True);
        }

        /// <summary>
        /// UMP 自身取消更新与插件释放分开处理，操作已终止且信号未知时允许启动广告。
        /// </summary>
        [Test]
        public void CancelledNativeUpdateDoesNotCancelPlugin()
        {
            m_Platform.PendingUpdate = new UniTaskCompletionSource<bool>();
            var startup = RunStartup();
            m_Platform.PendingUpdate.TrySetCanceled();
            startup.GetAwaiter().GetResult();
            Assert.That(m_Platform.TrackingCount, Is.Zero);
            Assert.That(m_Plugin.CanRequestAds, Is.True);
        }

        /// <summary>
        /// 已经进入原生表单后收到错误码，即使目的 1 允许也跳过 ATT。
        /// </summary>
        /// <param name="purpose">本轮官方同意位。</param>
        [TestCase(null)]
        [TestCase(false)]
        [TestCase(true)]
        public void DismissalErrorSkipsTracking(bool? purpose)
        {
            m_Platform.Snapshot = new UmpSnapshot(UmpStatus.Required, true, false, true, true, purpose, null);
            m_Platform.FormError = true;
            RunStartup().GetAwaiter().GetResult();
            m_Plugin.OnFocus(true);
            Assert.That(m_Platform.PresentCount, Is.EqualTo(1));
            Assert.That(m_Platform.TrackingCount, Is.Zero);
            Assert.That(m_Plugin.CanRequestAds, Is.True);
        }

        /// <summary>
        /// 只改变 Google 的请求资格不会使原有库存失效，设置页关闭后仍可继续请求。
        /// </summary>
        [Test]
        public void PrivacyOptionsIgnoreUmpEligibilityChangeWhenChoiceIsUnchanged()
        {
            m_Platform.Snapshot = new UmpSnapshot(UmpStatus.Obtained, false, true, true, true, false, "same");
            RunStartup().GetAwaiter().GetResult();
            Assert.That(m_Plugin.CanRequestAds, Is.True);
            m_Platform.PendingOptions = new UniTaskCompletionSource<bool>();
            // 先打开设置，再让原生回执返回与启动时不同的请求资格。
            var options = m_Plugin.ShowPrivacyOptionsAsync();
            Assert.That(options.Status, Is.EqualTo(UniTaskStatus.Pending));
            Assert.That(m_Plugin.CanRequestAds, Is.False);
            m_Platform.Snapshot = new UmpSnapshot(UmpStatus.Obtained, false, false, true, true, false, "same");
            m_Platform.PendingOptions.TrySetResult(true);
            Assert.That(options.GetAwaiter().GetResult(), Is.True);
            Assert.That(m_Platform.TrackingCount, Is.Zero);
            Assert.That(m_Plugin.CanRequestAds, Is.True);
        }

        /// <summary>
        /// 已放行后从设置改选，必须隔离旧库存。
        /// </summary>
        [Test]
        public void PrivacyOptionsIsolatePreviousAdsAfterChange()
        {
            m_Platform.Snapshot = new UmpSnapshot(UmpStatus.Obtained, false, true, true, true, false, "same");
            RunStartup().GetAwaiter().GetResult();
            Assert.That(m_Plugin.CanRequestAds, Is.True);
            m_Platform.PendingOptions = new UniTaskCompletionSource<bool>();
            var options = m_Plugin.ShowPrivacyOptionsAsync();
            m_Platform.Snapshot = new UmpSnapshot(UmpStatus.Obtained, false, true, true, null, null, "changed");
            m_Platform.PendingOptions.TrySetResult(true);
            Assert.That(options.GetAwaiter().GetResult(), Is.True);
            Assert.That(m_Plugin.CanRequestAds, Is.False);
            Assert.That(m_Platform.TrackingCount, Is.Zero);
        }

        /// <summary>
        /// 插件在 ATT 等待期间释放，迟到的原生回调不得重新开放已取消的渠道。
        /// </summary>
        [Test]
        public void LateTrackingCallbackCannotPublishPermissionAfterDisposal()
        {
            m_Platform.Snapshot = new UmpSnapshot(UmpStatus.Obtained, false, true, false, true, true, null);
            // 启动后故意将系统回调延迟到插件释放之后。
            var startup = RunStartup();
            Assert.That(startup.Status, Is.EqualTo(UniTaskStatus.Pending));
            // 释放时必须取消已有的广告等待。
            var permission = m_Plugin.WaitForAdRequestsAsync();
            m_Plugin.DisposeAsync(CancellationToken.None).GetAwaiter().GetResult();
            m_Platform.Tracking.TrySetResult(true);
            startup.GetAwaiter().GetResult();
            Assert.That(permission.Status, Is.EqualTo(UniTaskStatus.Canceled));
            Assert.That(m_Plugin.CanRequestAds, Is.False);
        }

        /// <summary>
        /// 首轮正常完成时，公开广告许可和完成信号在通知渠道前均可见。
        /// </summary>
        [Test]
        public void ChannelSeesCompletedFirstFlowWhenPermissionIsPublished()
        {
            m_Platform.Snapshot = new UmpSnapshot(UmpStatus.Obtained, false, true, false, true, false, null);
            // 在通知现场检查广告可用时首轮也已完成。
            bool observed = false;
            m_Plugin.AdRequestEligibilityChanged += allowed =>
            {
                if (allowed) observed = m_Plugin.CanRequestAds && m_Plugin.WaitForFlowAsync().Status == UniTaskStatus.Succeeded;
            };
            RunStartup().GetAwaiter().GetResult();
            Assert.That(observed, Is.True);
        }

        /// <summary>
        /// 为当前插件替换独立预弹框的展示方法，不影响其他插件或测试用例。
        /// </summary>
        /// <param name="presenter">模拟可见回执、关闭及取消的预弹框。</param>
        private void SetPresenter(PrePromptPresenter presenter)
            => typeof(AdPrivacyPlugin).GetField("m_Presenter", c_PrivateInstance).SetValue(m_Plugin, presenter);

        /// <summary>
        /// 发起当前用例的首轮授权，保留生命周期取消和正式编排路径。
        /// </summary>
        private UniTask RunStartup()
        {
            // 沿用插件自己的取消信号以验证释放行为。
            var lifetime = (CancellationTokenSource)typeof(AdPrivacyPlugin).GetField("m_Lifetime", c_PrivateInstance).GetValue(m_Plugin);
            // 跳过平台构造，直接运行替身驱动的启动流程。
            var method = typeof(AdPrivacyPlugin).GetMethod("RunStartupAsync", c_PrivateInstance);
            return (UniTask)method.Invoke(m_Plugin, new object[] { lifetime.Token });
        }

        /// <summary>
        /// 通过与 iOS 相同的能力接口接入替身的跟踪请求。
        /// </summary>
        private sealed class TrackingStartupPlatform : StartupPlatform, ITrackingAuthorizationPlatform
        {
        }

        /// <summary>
        /// 独立控制本轮 UMP 更新、官方表单和 ATT 答复。
        /// </summary>
        private class StartupPlatform : IAdPrivacyPlatform
        {
            /// <summary>
            /// 此平台可立刻展示用户界面。
            /// </summary>
            public bool IsFocused => true;

            /// <summary>
            /// 模拟平台验证通过的测试地区。
            /// </summary>
            public UmpDebugGeography EffectiveDebugGeography { get; set; }

            /// <summary>
            /// 本轮 UMP 是否成功更新。
            /// </summary>
            internal bool Updated { get; set; } = true;

            /// <summary>
            /// 模拟尚未结束的网络请求。
            /// </summary>
            internal UniTaskCompletionSource<bool> PendingUpdate { get; set; }

            /// <summary>
            /// 独立加载 GDPR 表单是否成功。
            /// </summary>
            internal bool Loaded { get; set; } = true;

            /// <summary>
            /// 读取 UMP 原生状态的次数。
            /// </summary>
            internal int SnapshotReads { get; private set; }

            /// <summary>
            /// 本次表单展示及关闭是否成功。
            /// </summary>
            internal bool FormCompleted { get; set; } = true;

            /// <summary>
            /// 已进入原生展示，关闭回调交付厂商错误。
            /// </summary>
            internal bool FormError { get; set; }

            /// <summary>
            /// 平台对业务返回的当前状态。
            /// </summary>
            internal UmpSnapshot Snapshot { get; set; }

            /// <summary>
            /// 测试控制的系统授权回执。
            /// </summary>
            internal UniTaskCompletionSource<bool> Tracking { get; set; } = new();

            /// <summary>
            /// 调用更新入口的次数。
            /// </summary>
            internal int UpdateCount { get; private set; }

            /// <summary>
            /// 调用系统跟踪权限入口的次数。
            /// </summary>
            internal int TrackingCount { get; private set; }

            /// <summary>
            /// 实际进入官方表单展示入口的次数。
            /// </summary>
            internal int PresentCount { get; private set; }

            /// <summary>
            /// 最近实际提交给平台的表单种类。
            /// </summary>
            internal UmpForm LastForm { get; private set; }

            /// <summary>
            /// 模拟用户正在阅读官方隐私选项，未设置时同步完成。
            /// </summary>
            internal UniTaskCompletionSource<bool> PendingOptions { get; set; }

            /// <summary>
            /// 记录本轮更新并交付预设结果。
            /// </summary>
            /// <param name="cancellationToken">本轮等待的取消信号。</param>
            public UniTask<bool> UpdateAsync(CancellationToken cancellationToken)
            {
                UpdateCount++;
                return PendingUpdate?.Task.AttachExternalCancellation(cancellationToken) ?? UniTask.FromResult(Updated);
            }

            /// <summary>
            /// 返回当前原生状态替身。
            /// </summary>
            public UmpSnapshot ReadSnapshot()
            {
                SnapshotReads++;
                return Snapshot;
            }

            /// <summary>
            /// 返回本次同意表单的加载结果。
            /// </summary>
            /// <param name="cancellationToken">本轮等待的取消信号。</param>
            public UniTask<bool> LoadFormAsync(CancellationToken cancellationToken) => UniTask.FromResult(Loaded);

            /// <summary>
            /// 按场景交付官方表单关闭或失败的回执。
            /// </summary>
            /// <param name="form">本次展示的官方表单类型。</param>
            /// <param name="cancellationToken">本轮等待的取消信号。</param>
            public UniTask<bool> PresentAsync(UmpForm form, CancellationToken cancellationToken)
            {
                PresentCount++;
                LastForm = form;
                if (FormError) throw new UmpOperationException(3);
                if (form == UmpForm.PrivacyOptions && PendingOptions != null) return PendingOptions.Task;
                return UniTask.FromResult(FormCompleted);
            }

            /// <summary>
            /// 保留待完成的 ATT 请求，直到测试返回系统结果或插件取消。
            /// </summary>
            /// <param name="cancellationToken">本轮等待的取消信号。</param>
            public UniTask<bool> RequestTrackingIfUndeterminedAsync(CancellationToken cancellationToken)
            {
                TrackingCount++;
                return Tracking.Task.AttachExternalCancellation(cancellationToken);
            }

            /// <summary>
            /// 当前替身未占用任何原生资源。
            /// </summary>
            public void Dispose() { }
        }
    }
}
