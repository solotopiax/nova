/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  FirebaseDefaultTopicBuilderTests.cs
 * author:    Codex
 * created:   2026/8/13
 * descrip:   Firebase 默认推送 Topic 构建规则测试
 ***************************************************************/

using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using NUnit.Framework;
using NovaFramework.Runtime;
using NovaFramework.SDK.FirebasePlugin.Runtime;

namespace NovaFramework.SDK.FirebasePlugin.Tests
{
    /// <summary>
    /// Firebase 默认推送 Topic 构建器测试。
    /// 覆盖业务要求的 top_debug_ / top_release_ 环境前缀、语言、平台、时区、国家和差异计算规则。
    /// </summary>
    public sealed class FirebaseDefaultTopicBuilderTests
    {
        private const string c_FirebasePluginSourcePath = "UPMPackages/com.solotopia.nova.framework.sdk.firebase/Nova/Scripts/Runtime/FirebasePlugin.cs";

        private const string c_FirebaseDefaultTopicsSourcePath = "UPMPackages/com.solotopia.nova.framework.sdk.firebase/Nova/Scripts/Runtime/Topics/FirebasePlugin.DefaultTopics.cs";

        private const string c_FirebasePluginMethodsSourcePath = "UPMPackages/com.solotopia.nova.framework.sdk.firebase/Nova/Scripts/Runtime/FirebasePlugin.Methods.cs";

        private const string c_FirebasePluginVisitorsSourcePath = "UPMPackages/com.solotopia.nova.framework.sdk.firebase/Nova/Scripts/Runtime/FirebasePlugin.Visitors.cs";

        private const string c_FirebasePluginConfigSourcePath = "UPMPackages/com.solotopia.nova.framework.sdk.firebase/Nova/Scripts/Runtime/FirebasePluginConfig.cs";

        private const string c_FirebaseReportNetServiceSourcePath = "UPMPackages/com.solotopia.nova.framework.sdk.firebase/Nova/Scripts/Runtime/Services/FirebaseReportNetService.cs";

        private const string c_NovaFacadePrefix = "Nova" + ".";

        /// <summary>
        /// Firebase 推送主题公开入口应只保留 SetTopicSubscribed，避免订阅和退订暴露三套同义 API。
        /// </summary>
        [Test]
        public void FirebasePluginOnlyExposesUnifiedTopicSubscriptionApi()
        {
            string source = File.ReadAllText(c_FirebasePluginSourcePath);

            StringAssert.Contains("public void SetTopicSubscribed(string topic, bool subscribed)", source);
            StringAssert.DoesNotContain("public void SubscribeAsync(string topic)", source);
            StringAssert.DoesNotContain("public void UnsubscribeAsync(string topic)", source);
        }

        /// <summary>
        /// Firebase 配置不再承载国家码等待超时，国家码等待与缓存兜底统一收口到 AdPlugin。
        /// </summary>
        [Test]
        public void FirebasePluginConfig_DoesNotExposeCountryTopicAdWaitTimeout()
        {
            string source = File.ReadAllText(c_FirebasePluginConfigSourcePath);

            StringAssert.DoesNotContain("DefaultCountryTopicAdWaitTimeoutSeconds", source);
            StringAssert.DoesNotContain("m_DefaultCountryTopicAdWaitTimeoutSeconds", source);
            StringAssert.DoesNotContain("RegionInfo.CurrentRegion", source);
        }

        /// <summary>
        /// 国家 Topic 等待链路应只调用 IAdPlugin.GetCountryCodeAsync，不再在 Firebase 内部做 RegionInfo 或数据槽等待兜底。
        /// </summary>
        [Test]
        public void CountryTopicSync_UsesAdPluginAsyncCountryCodeOnly()
        {
            string source = File.ReadAllText(c_FirebaseDefaultTopicsSourcePath);

            StringAssert.Contains("FrameworkManagersGroup.GetManager<ISDKManager>()", source);
            StringAssert.DoesNotContain(c_NovaFacadePrefix + "SDK", source);
            StringAssert.Contains("GetCountryCodeAsync(ct)", source);
            StringAssert.DoesNotContain("RegionInfo.CurrentRegion.TwoLetterISORegionName", source);
            StringAssert.DoesNotContain("WaitForValidAdCountryCodeAsync", source);
            StringAssert.DoesNotContain("WaitForAdPluginAsync", source);
            StringAssert.DoesNotContain("FetchDataAsync(SDKDataKeys.AdCountryCode", source);
            StringAssert.DoesNotContain("DefaultCountryTopicAdWaitTimeoutSeconds", source);
        }

        /// <summary>
        /// Language topic sync must wait for Localization to publish a real current language.
        /// </summary>
        [Test]
        public void BaseTopicSync_WaitsForLocalizationRefreshBeforeChangingLanguageTopic()
        {
            string source = File.ReadAllText(c_FirebaseDefaultTopicsSourcePath);

            StringAssert.Contains("Subscribe<LocalizationRefreshEventData>", source);
            StringAssert.Contains("Unsubscribe<LocalizationRefreshEventData>", source);
            StringAssert.Contains("Language.Unspecified", source);
            StringAssert.Contains("oldState?.Language", source);
            StringAssert.Contains("SyncDefaultBaseTopicsAsync(ct, Language.Unspecified)", source);
        }

        /// <summary>
        /// Older startup syncs could persist the Unspecified language flag as unknown; do not preserve it.
        /// </summary>
        [Test]
        public void BaseTopicSync_DoesNotPreserveUnspecifiedLanguageFlag()
        {
            string source = File.ReadAllText(c_FirebaseDefaultTopicsSourcePath);

            StringAssert.Contains("LanguageMetadata.GetFlag(Language.Unspecified)", source);
            StringAssert.Contains("string.Equals(persistedLanguage, s_UnspecifiedLanguageTopicFlag, StringComparison.Ordinal)", source);
        }

        /// <summary>
        /// Localization refresh is synchronous and pooled, so the handler should only copy the language value.
        /// </summary>
        [Test]
        public void LocalizationRefreshHandler_CopiesLanguageAndSchedulesAsyncTopicSync()
        {
            string source = File.ReadAllText(c_FirebaseDefaultTopicsSourcePath);

            StringAssert.Contains("Language newLanguage = localizationRefresh.NewLanguage", source);
            StringAssert.Contains("SyncDefaultBaseTopicsAsync(ct, newLanguage).Forget()", source);
        }

        /// <summary>
        /// Startup sync and Localization refresh sync may overlap, so base topic persistence must be serialized.
        /// </summary>
        [Test]
        public void BaseTopicSync_SerializesBaseStateWrites()
        {
            string source = File.ReadAllText(c_FirebaseDefaultTopicsSourcePath);

            StringAssert.Contains("m_DefaultBaseTopicSyncLock.WaitAsync(ct)", source);
            StringAssert.Contains("m_DefaultBaseTopicSyncLock.Release()", source);
        }

        /// <summary>
        /// 默认 Topic 分群前缀必须通过 IConfigManager 读取 DevelopMode，Config 未就绪时只允许落到 Debug。
        /// </summary>
        [Test]
        public void DefaultTopicSync_UsesConfigManagerDevelopModeForTopicPrefix()
        {
            string source = File.ReadAllText(c_FirebaseDefaultTopicsSourcePath);

            StringAssert.Contains("ResolveDefaultTopicDevelopMode()", source);
            StringAssert.Contains("FrameworkManagersGroup.GetManager<IConfigManager>()", source);
            StringAssert.Contains("configManager == null || !configManager.IsLoadOver", source);
            StringAssert.Contains("configManager.DevelopMode", source);
            StringAssert.Contains("DevelopMode.Debug", source);
            StringAssert.DoesNotContain(c_NovaFacadePrefix + "Config.DevelopMode", source);
            StringAssert.Contains("FrameworkManagersGroup.GetManager<ILocalizationManager>()", source);
            StringAssert.DoesNotContain(c_NovaFacadePrefix + "Localization", source);
        }

        /// <summary>
        /// Topic 操作必须先等待 FCM Token，再调用 Firebase 订阅或退订接口。
        /// </summary>
        [Test]
        public void TopicSubscription_WaitsForFcmTokenBeforeCallingFirebase()
        {
            string topicsSource = File.ReadAllText(c_FirebaseDefaultTopicsSourcePath);
            string methodsSource = File.ReadAllText(c_FirebasePluginMethodsSourcePath);

            int waitIndex = topicsSource.IndexOf("await WaitForFcmTokenAsync(ct);", StringComparison.Ordinal);
            Assert.GreaterOrEqual(waitIndex, 0);

            int subscribeIndex = topicsSource.IndexOf("await FirebaseMessaging.SubscribeAsync(topic);", waitIndex, StringComparison.Ordinal);
            int unsubscribeIndex = topicsSource.IndexOf("await FirebaseMessaging.UnsubscribeAsync(topic);", waitIndex, StringComparison.Ordinal);

            Assert.Greater(subscribeIndex, waitIndex);
            Assert.Greater(unsubscribeIndex, waitIndex);
            StringAssert.Contains("m_FcmTokenReadySource", methodsSource);
            StringAssert.Contains("m_FcmTokenReadySource.TrySetResult(m_TokenReceived)", methodsSource);
        }

        /// <summary>
        /// 已知可恢复错误应重试 Topic 操作本身，不能只依赖下一次 TokenReceived 回调。
        /// </summary>
        [Test]
        public void TopicSubscription_RetriesKnownTransientErrorsAtTopicOperationLevel()
        {
            string topicsSource = File.ReadAllText(c_FirebaseDefaultTopicsSourcePath);
            string visitorsSource = File.ReadAllText(c_FirebasePluginVisitorsSourcePath);

            StringAssert.Contains("c_ApnsTokenNotReadyExceptionMessage", visitorsSource);
            StringAssert.Contains("No APNS token specified before fetching FCM Token", visitorsSource);
            StringAssert.Contains("IsRetryableTopicException(ex)", topicsSource);
            StringAssert.Contains("s_TopicSubscriptionRetryDelays", topicsSource);
            StringAssert.Contains("await UniTask.Delay(delay, cancellationToken: ct);", topicsSource);
            StringAssert.Contains("TopicSubscriptionOperationResult.RetryableTransient", topicsSource);
            StringAssert.Contains("await FirebaseMessaging.SubscribeAsync(topic);", topicsSource);
            StringAssert.Contains("await FirebaseMessaging.UnsubscribeAsync(topic);", topicsSource);
            StringAssert.Contains("遇到可恢复错误，准备重试", topicsSource);
            StringAssert.Contains("c_FirebaseInternalServerErrorMessage", visitorsSource);
            StringAssert.Contains("INTERNAL_SERVER_ERROR", visitorsSource);
        }

        /// <summary>
        /// Topic 瞬时错误分类必须覆盖 APNs 未就绪和 Firebase 注册服务内部错误，且不能误判永久参数错误。
        /// </summary>
        [TestCase("No APNS token specified before fetching FCM Token", true)]
        [TestCase("Invalid registration response :'Error=INTERNAL_SERVER_ERROR'. It is missing 'token' field.", true)]
        [TestCase("Invalid topic name", false)]
        public void TopicSubscription_ClassifiesKnownRetryableErrors(string message, bool expected)
        {
            MethodInfo method = typeof(NovaFramework.SDK.FirebasePlugin.Runtime.FirebasePlugin).GetMethod(
                "IsRetryableTopicException",
                BindingFlags.Static | BindingFlags.NonPublic);
            Assert.That(method, Is.Not.Null);

            var wrapped = new AggregateException(new InvalidOperationException(message));
            Assert.That((bool)method.Invoke(null, new object[] { wrapped }), Is.EqualTo(expected));
        }

        /// <summary>
        /// 默认 Topic 因可恢复错误失败时应保留存档并安排后续补偿同步。
        /// </summary>
        [Test]
        public void DefaultTopicSync_SchedulesTransientRetryAndForegroundCompensation()
        {
            string pluginSource = File.ReadAllText(c_FirebasePluginSourcePath);
            string topicsSource = File.ReadAllText(c_FirebaseDefaultTopicsSourcePath);
            string visitorsSource = File.ReadAllText(c_FirebasePluginVisitorsSourcePath);

            StringAssert.Contains("m_DefaultBaseTopicRetryScheduled", visitorsSource);
            StringAssert.Contains("m_DefaultCountryTopicRetryScheduled", visitorsSource);
            StringAssert.Contains("ScheduleDefaultBaseTopicRetry(preferredLanguage, ct);", topicsSource);
            StringAssert.Contains("ScheduleDefaultCountryTopicRetry(ct);", topicsSource);
            StringAssert.Contains("await UniTask.Delay(s_DefaultTopicRetryDelay, cancellationToken: ct);", topicsSource);
            StringAssert.Contains("RequestDefaultTopicSyncOnForeground();", pluginSource);
        }

        /// <summary>
        /// 构建 Debug 基础订阅状态时应包含 all、语言、平台和小写 utc 时区 Topic。
        /// </summary>
        [Test]
        public void BuildBaseState_UsesDebugPrefixAndRequestedSegments()
        {
            object state = InvokeBuildBaseState(DevelopMode.Debug, "zh-CN", "Android", TimeSpan.FromHours(8));

            Assert.AreEqual("zh-CN", GetStringProperty(state, "Language"));
            Assert.AreEqual("Android", GetStringProperty(state, "Platform"));
            Assert.AreEqual("utc_plus_08", GetStringProperty(state, "Timezone"));
            CollectionAssert.AreEqual(
                new[]
                {
                    "top_debug_all",
                    "top_debug_lang_zh-CN",
                    "top_debug_platform_Android",
                    "top_debug_timezone_utc_plus_08",
                },
                GetStringListProperty(state, "Topics"));
        }

        /// <summary>
        /// 构建 Release 基础订阅状态时应使用正式分群前缀。
        /// </summary>
        [Test]
        public void BuildBaseState_UsesReleasePrefixAndRequestedSegments()
        {
            object state = InvokeBuildBaseState(DevelopMode.Release, "zh-CN", "Android", TimeSpan.FromHours(8));

            CollectionAssert.AreEqual(
                new[]
                {
                    "top_release_all",
                    "top_release_lang_zh-CN",
                    "top_release_platform_Android",
                    "top_release_timezone_utc_plus_08",
                },
                GetStringListProperty(state, "Topics"));
        }

        /// <summary>
        /// 时区格式化应使用小写 utc，并在存在分钟偏移时保留分钟字段。
        /// </summary>
        [Test]
        public void FormatUtcOffset_KeepsLowercaseUtcAndMinutesWhenNeeded()
        {
            Assert.AreEqual("utc_plus_08", InvokeFormatUtcOffset(TimeSpan.FromHours(8)));
            Assert.AreEqual("utc_plus_05_30", InvokeFormatUtcOffset(new TimeSpan(5, 30, 0)));
            Assert.AreEqual("utc_minus_03_30", InvokeFormatUtcOffset(new TimeSpan(-3, -30, 0)));
        }

        /// <summary>
        /// Firebase 上报协议使用服务端可读时区格式，不能复用 Topic 的 utc_plus_08 安全字符格式。
        /// </summary>
        [Test]
        public void FormatReportTimezoneOffset_UsesSignAndColonProtocolFormat()
        {
            Assert.AreEqual("+08:00", InvokeFormatReportTimezoneOffset(TimeSpan.FromHours(8)));
            Assert.AreEqual("+05:30", InvokeFormatReportTimezoneOffset(new TimeSpan(5, 30, 0)));
            Assert.AreEqual("-03:30", InvokeFormatReportTimezoneOffset(new TimeSpan(-3, -30, 0)));
            Assert.AreEqual("+00:00", InvokeFormatReportTimezoneOffset(TimeSpan.Zero));
        }

        /// <summary>
        /// Firebase 标识上报请求应把国家和服务端可读时区写入新增协议字段。
        /// </summary>
        [Test]
        public void FirebaseReportNetService_PopulatesCountryAndTimezoneOffset()
        {
            string source = File.ReadAllText(c_FirebaseReportNetServiceSourcePath);

            StringAssert.Contains("Async(string cmdName, string firebasePushToken, string firebaseAnalyticsInstanceId, string country, string timezoneOffset)", source);
            StringAssert.Contains("Country = country ?? string.Empty", source);
            StringAssert.Contains("TimezoneOffset = timezoneOffset ?? string.Empty", source);
            StringAssert.Contains("FrameworkManagersGroup.GetManager<INetworkManager>()", source);
        }

        /// <summary>
        /// Firebase 上报国家码应在发协议前归一化，空值和 IV 占位值统一发空字符串。
        /// </summary>
        [Test]
        public void NormalizeReportCountryCode_ReturnsEmptyForMissingOrIv()
        {
            Assert.AreEqual(string.Empty, InvokeNormalizeReportCountryCode(null));
            Assert.AreEqual(string.Empty, InvokeNormalizeReportCountryCode(""));
            Assert.AreEqual(string.Empty, InvokeNormalizeReportCountryCode(" IV "));
            Assert.AreEqual(string.Empty, InvokeNormalizeReportCountryCode("iv"));
            Assert.AreEqual("US", InvokeNormalizeReportCountryCode(" us "));
        }

        /// <summary>
        /// 登录后 Firebase 上报应解析国家和时区，并传入新版上报 Service。
        /// </summary>
        [Test]
        public void ReportOnLoginAsync_PassesCountryAndTimezoneOffsetToReportService()
        {
            string source = File.ReadAllText(c_FirebaseDefaultTopicsSourcePath)
                            + File.ReadAllText(c_FirebasePluginSourcePath)
                            + File.ReadAllText("UPMPackages/com.solotopia.nova.framework.sdk.firebase/Nova/Scripts/Runtime/FirebasePlugin.Methods.cs");

            StringAssert.Contains("ResolveFirebaseCountryCodeAsync", source);
            StringAssert.Contains("FirebaseDefaultTopicBuilder.NormalizeReportCountryCode", source);
            StringAssert.Contains("FirebaseDefaultTopicBuilder.FormatReportTimezoneOffset", source);
            StringAssert.Contains("TimeZoneInfo.Local.GetUtcOffset(DateTime.Now)", source);
            StringAssert.Contains("m_ReportNetService.Async(m_RuntimeConfig.ReportCmdName, pushToken, instanceId, country, timezoneOffset)", source);
        }

        /// <summary>
        /// 国家 Topic 应跳过空值和广告 SDK 返回的 IV 占位值。
        /// </summary>
        [Test]
        public void TryBuildCountryState_SkipsEmptyAndIvCountry()
        {
            Assert.IsFalse(InvokeTryBuildCountryState(DevelopMode.Debug, null, out _));
            Assert.IsFalse(InvokeTryBuildCountryState(DevelopMode.Debug, "", out _));
            Assert.IsFalse(InvokeTryBuildCountryState(DevelopMode.Debug, " IV ", out _));
            Assert.IsFalse(InvokeTryBuildCountryState(DevelopMode.Debug, "iv", out _));
        }

        /// <summary>
        /// 国家 Topic 应统一保存大写国家码，并使用 Debug 环境前缀。
        /// </summary>
        [Test]
        public void TryBuildCountryState_NormalizesCountryAndDebugTopic()
        {
            bool built = InvokeTryBuildCountryState(DevelopMode.Debug, " cn ", out object state);

            Assert.IsTrue(built);
            Assert.AreEqual("CN", GetStringProperty(state, "Country"));
            Assert.AreEqual("top_debug_country_CN", GetStringProperty(state, "Topic"));
        }

        /// <summary>
        /// 国家 Topic 在 Release 模式下应使用正式分群前缀。
        /// </summary>
        [Test]
        public void TryBuildCountryState_UsesReleaseTopicPrefix()
        {
            bool built = InvokeTryBuildCountryState(DevelopMode.Release, " cn ", out object state);

            Assert.IsTrue(built);
            Assert.AreEqual("CN", GetStringProperty(state, "Country"));
            Assert.AreEqual("top_release_country_CN", GetStringProperty(state, "Topic"));
        }

        /// <summary>
        /// Topic 差异计算应只退订旧集合独有项，只订阅新集合独有项。
        /// </summary>
        [Test]
        public void BuildTopicDiff_OnlyMovesChangedTopics()
        {
            object diff = InvokeBuildTopicDiff(
                new[]
                {
                    "top_debug_all",
                    "top_debug_lang_en-US",
                    "top_debug_platform_Android",
                    "top_debug_timezone_utc_plus_08",
                },
                new[]
                {
                    "top_debug_all",
                    "top_debug_lang_zh-CN",
                    "top_debug_platform_Android",
                    "top_debug_timezone_utc_plus_08",
                });

            CollectionAssert.AreEqual(new[] { "top_debug_lang_en-US" }, GetStringListProperty(diff, "UnsubscribeTopics"));
            CollectionAssert.AreEqual(new[] { "top_debug_lang_zh-CN" }, GetStringListProperty(diff, "SubscribeTopics"));
            Assert.IsFalse(GetBoolProperty(diff, "IsEmpty"));
        }

        /// <summary>
        /// 旧 top_ 存档和新环境前缀状态不一致时，应通过差异同步完成退订与订阅迁移。
        /// </summary>
        [Test]
        public void BuildTopicDiff_MigratesLegacyTopPrefixTopics()
        {
            object diff = InvokeBuildTopicDiff(
                new[] { "top_all", "top_lang_zh-CN" },
                new[] { "top_debug_all", "top_debug_lang_zh-CN" });

            CollectionAssert.AreEqual(new[] { "top_all", "top_lang_zh-CN" }, GetStringListProperty(diff, "UnsubscribeTopics"));
            CollectionAssert.AreEqual(new[] { "top_debug_all", "top_debug_lang_zh-CN" }, GetStringListProperty(diff, "SubscribeTopics"));
            Assert.IsFalse(GetBoolProperty(diff, "IsEmpty"));
        }

        /// <summary>
        /// Topic 差异为空时表示无需进行订阅或退订操作。
        /// </summary>
        [Test]
        public void BuildTopicDiff_ReturnsEmptyWhenTopicsAreEqual()
        {
            object diff = InvokeBuildTopicDiff(
                new[] { "top_debug_all", "top_debug_lang_zh-CN" },
                new[] { "top_debug_lang_zh-CN", "top_debug_all" });

            Assert.IsTrue(GetBoolProperty(diff, "IsEmpty"));
            CollectionAssert.IsEmpty(GetStringListProperty(diff, "UnsubscribeTopics"));
            CollectionAssert.IsEmpty(GetStringListProperty(diff, "SubscribeTopics"));
        }

        /// <summary>
        /// #931：语言切换时旧 Topic 已退订、新 Topic 订阅失败，存档基线必须移除已退订 Topic；
        /// 之后切回原语言，差异需包含重新订阅，不能因空差异跳过恢复。
        /// </summary>
        [Test]
        public void BuildReconciledTopics_AllowsResubscribeAfterRevertFollowingPartialFailure()
        {
            string[] oldTopics =
            {
                "top_debug_all",
                "top_debug_lang_zh-CN",
                "top_debug_platform_iOS",
                "top_debug_timezone_utc_plus_08",
            };
            string[] completedUnsubscribes = { "top_debug_lang_zh-CN" };
            string[] completedSubscribes = Array.Empty<string>();

            List<string> reconciled = InvokeBuildReconciledTopics(oldTopics, completedUnsubscribes, completedSubscribes);

            CollectionAssert.DoesNotContain(reconciled, "top_debug_lang_zh-CN");

            object desiredState = InvokeBuildBaseState(DevelopMode.Debug, "zh-CN", "iOS", TimeSpan.FromHours(8));
            List<string> desiredTopics = GetStringListProperty(desiredState, "Topics");
            object diff = InvokeBuildTopicDiff(reconciled.ToArray(), desiredTopics.ToArray());

            CollectionAssert.Contains(GetStringListProperty(diff, "SubscribeTopics"), "top_debug_lang_zh-CN");
            CollectionAssert.IsEmpty(GetStringListProperty(diff, "UnsubscribeTopics"));
        }

        /// <summary>
        /// 部分订阅成功时，已完成的新 Topic 应进入修正基线。
        /// </summary>
        [Test]
        public void BuildReconciledTopics_IncludesCompletedSubscriptions()
        {
            string[] oldTopics = { "top_debug_all", "top_debug_lang_zh-CN" };
            string[] completedUnsubscribes = { "top_debug_lang_zh-CN" };
            string[] completedSubscribes = { "top_debug_lang_en-US" };

            List<string> reconciled = InvokeBuildReconciledTopics(oldTopics, completedUnsubscribes, completedSubscribes);

            CollectionAssert.AreEquivalent(
                new[] { "top_debug_all", "top_debug_lang_en-US" },
                reconciled);
        }

        /// <summary>
        /// 基础 Topic 同步部分失败时，调用方必须按已完成操作修正存档，而不是保留完全旧基线。
        /// </summary>
        [Test]
        public void BaseTopicSync_PersistsReconciledBaselineAfterPartialFailure()
        {
            string source = File.ReadAllText(c_FirebaseDefaultTopicsSourcePath);

            StringAssert.Contains("SaveReconciledBaseStateAfterPartialFailure", source);
            StringAssert.Contains("BuildReconciledTopics", source);
        }

        private static object InvokeBuildBaseState(DevelopMode developMode, string language, string platform, TimeSpan utcOffset)
        {
            return InvokeBuilderMethod("BuildBaseState", developMode, language, platform, utcOffset);
        }

        private static string InvokeFormatUtcOffset(TimeSpan utcOffset)
        {
            return (string)InvokeBuilderMethod("FormatUtcOffset", utcOffset);
        }

        private static string InvokeFormatReportTimezoneOffset(TimeSpan utcOffset)
        {
            return (string)InvokeBuilderMethod("FormatReportTimezoneOffset", utcOffset);
        }

        private static string InvokeNormalizeReportCountryCode(string countryCode)
        {
            return (string)InvokeBuilderMethod("NormalizeReportCountryCode", countryCode);
        }

        private static bool InvokeTryBuildCountryState(DevelopMode developMode, string countryCode, out object state)
        {
            MethodInfo method = GetBuilderMethod("TryBuildCountryState");
            object[] args = { developMode, countryCode, null };
            bool result = (bool)method.Invoke(null, args);
            state = args[1];
            return result;
        }

        private static object InvokeBuildTopicDiff(string[] oldTopics, string[] currentTopics)
        {
            return InvokeBuilderMethod("BuildTopicDiff", oldTopics, currentTopics);
        }

        private static List<string> InvokeBuildReconciledTopics(
            string[] oldTopics,
            string[] completedUnsubscribeTopics,
            string[] completedSubscribeTopics)
        {
            object result = InvokeBuilderMethod(
                "BuildReconciledTopics", oldTopics, completedUnsubscribeTopics, completedSubscribeTopics);
            List<string> topics = new List<string>();
            foreach (object item in (IEnumerable)result)
            {
                topics.Add((string)item);
            }

            return topics;
        }

        private static object InvokeBuilderMethod(string methodName, params object[] args)
        {
            return GetBuilderMethod(methodName).Invoke(null, args);
        }

        private static MethodInfo GetBuilderMethod(string methodName)
        {
            MethodInfo method = GetBuilderType().GetMethod(methodName, BindingFlags.Public | BindingFlags.Static);
            Assert.IsNotNull(method, methodName + " should exist.");
            return method;
        }

        private static Type GetBuilderType()
        {
            Type type = typeof(NovaFramework.SDK.FirebasePlugin.Runtime.FirebasePlugin).Assembly.GetType("NovaFramework.SDK.FirebasePlugin.Runtime.FirebaseDefaultTopicBuilder", false);
            Assert.IsNotNull(type, "FirebaseDefaultTopicBuilder should exist.");
            return type;
        }

        private static string GetStringProperty(object instance, string propertyName)
        {
            return (string)GetPropertyValue(instance, propertyName);
        }

        private static bool GetBoolProperty(object instance, string propertyName)
        {
            return (bool)GetPropertyValue(instance, propertyName);
        }

        private static List<string> GetStringListProperty(object instance, string propertyName)
        {
            List<string> result = new List<string>();
            foreach (object item in (IEnumerable)GetPropertyValue(instance, propertyName))
            {
                result.Add((string)item);
            }

            return result;
        }

        private static object GetPropertyValue(object instance, string propertyName)
        {
            Assert.IsNotNull(instance, propertyName + " owner should not be null.");
            PropertyInfo property = instance.GetType().GetProperty(propertyName, BindingFlags.Public | BindingFlags.Instance);
            Assert.IsNotNull(property, propertyName + " should exist.");
            return property.GetValue(instance);
        }
    }
}
