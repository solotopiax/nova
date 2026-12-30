/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  MaxAdPluginBuildProcessor.cs
 * author:    yingzheng
 * created:   2026/5/18
 * descrip:   构建预处理：把 MaxAdChannelConfig 的 SdkKey 与 AdMob AppId 写入 AppLovinSettings.asset
 ***************************************************************/

using System.Collections.Generic;
using System.Linq;
using NovaFramework.Editor;
using NovaFramework.Runtime;
#if NOVA_MAX_AD_DEPENDENCY
using NovaFramework.SDK.AdPlugin.Runtime;
using NovaFramework.SDK.MaxAdPlugin.Runtime;
#endif
using UnityEditor;
using UnityEditor.Build;
using UnityEditor.Build.Reporting;
#if NOVA_APPLOVIN_MAX
using AppLovinMax.Scripts.IntegrationManager.Editor;
#endif

namespace NovaFramework.SDK.MaxAdPlugin.Editor
{
    /// <summary>
    /// MAX SDK 构建预处理器。
    /// 从 ConfigRuntimeSO -> AdPluginConfig -> MaxAdChannelConfig 读取 SdkKey 与 AdMob AppId，
    /// 在 Android / iOS 预处理时写入 AppLovinSettings.asset 并保存刷新。
    /// iOS 后处理由基类 NovaSDKBuildProcessor 通过 GetEmbedXcframeworkNames 名单托管，自动 Embed MAX 依赖的 xcframework。
    /// </summary>
    public sealed class MaxAdPluginBuildProcessor : NovaSDKBuildProcessor, ISDKConfigWarningProvider
    {
#if !NOVA_MAX_AD_DEPENDENCY
        private const string c_MissingAd = "MAX 正在等待广告基础包 com.solotopia.nova.framework.sdk.ad 1.2.6 或更高版本。" +
            "如包解析完成后仍有提示，请在 Nova → Open PlugPals 的外网 SDK 列表安装或升级广告基础包。";

        /// <summary>保留编辑器诊断和构建拦截，防止依赖丢失时发布缺少 MAX 的安装包。</summary>
        [InitializeOnLoadMethod]
        private static void ReportMissingAd()
        {
            Log.Warning(LogTag.Editor, c_MissingAd);
        }
#endif

        /// <summary>
        /// 预处理优先级，沿用 Solar 老实现的 600；值越小越早执行。
        /// </summary>
        public override int PreprocessPriority => 600;

        /// <summary>
        /// 后处理优先级，与预处理保持一致。
        /// </summary>
        public override int PostprocessPriority => 600;

        /// <summary>
        /// MAX Android 聚合适配器可能会将 AndroidX Startup / WorkManager / Room 带入构建。
        /// Android 开启 minify 时必须保留这些启动期反射入口。
        /// </summary>
        private const string c_AndroidProguardRules =
            "-keep class androidx.startup.** { *; }\n" +
            "-keep class androidx.work.** { *; }\n" +
            "-keep class * extends androidx.room.RoomDatabase { *; }\n" +
            "-keep class **_Impl { *; }\n" +
            "-dontwarn androidx.room.paging.**";

        /// <summary>
        /// Android 平台预处理：注册 MAX ProGuard 规则，并写入 SdkKey 与 AdMobAndroidAppId。
        /// </summary>
        /// <param name="report">Unity 构建报告。</param>
        /// <param name="context">Nova 构建上下文。</param>
        public override void OnPreprocessBuildOnAndroid(BuildReport report, NovaBuildContext context)
        {
            CheckPrivacyFlowBeforeBuild(PlatformType.Android);
            context.AddProguardRules("MaxAdPlugin", c_AndroidProguardRules);
            ApplyMaxSettings(isAndroid: true);
        }

        /// <summary>
        /// iOS 平台预处理：写入 SdkKey 与 AdMobIosAppId。
        /// </summary>
        /// <param name="report">Unity 构建报告。</param>
        /// <param name="context">Nova 构建上下文。</param>
        public override void OnPreprocessBuildOniOS(BuildReport report, NovaBuildContext context)
        {
            CheckPrivacyFlowBeforeBuild(PlatformType.iOS);
            ApplyMaxSettings(isAndroid: false);
        }

        /// <summary>对启用了 MAX 和 Nova 广告隐私的移动配置检查原厂自动流程。</summary>
        public string GetConfigWarning(PlatformType platform, IReadOnlyList<ISDKPluginConfig> enabledConfigs)
        {
            if (enabledConfigs == null || (platform != PlatformType.Android && platform != PlatformType.iOS)) return null;
            if (!enabledConfigs.OfType<IAdPrivacyPluginConfig>().Any()) return null;

#if !NOVA_MAX_AD_DEPENDENCY
            return null;
#else
            AdPluginConfig ads = enabledConfigs.OfType<AdPluginConfig>().FirstOrDefault();
            if (ads == null || !ads.ChannelConfigs.Items.OfType<MaxAdChannelConfig>().Any(channel => channel.Enabled))
                return null;

#if NOVA_APPLOVIN_MAX
            return AppLovinInternalSettings.Instance.ConsentFlowEnabled
                ? "当前启用了 Nova 广告隐私和 MAX 自动隐私流程。请迁移原配置，再到 MAX Integration Manager 取消勾选 Enable MAX Terms and Privacy Policy Flow。"
                : null;
#else
            return "当前启用了 MAX 和 Nova 广告隐私。请安装与 Nova MAX 适配包匹配的 AppLovin MAX Unity 包，以完成隐私流程互斥检查。";
#endif
#endif
        }

        /// <summary>按本次实际使用的正式配置拒绝两个隐私流程同时开启。</summary>
        private void CheckPrivacyFlowBeforeBuild(PlatformType platform)
        {
            ConfigRuntimeSO runtime = EditorUtil.Config.RuntimeProvider.GetCurrent();
            if (runtime?.EnabledSDKConfigs == null) return;

            string warning = GetConfigWarning(platform, runtime.EnabledSDKConfigs);
            if (string.IsNullOrEmpty(warning)) return;

            Log.Warning(LogTag.Editor, warning);
            throw new BuildFailedException(warning);
        }

        /// <summary>
        /// 将本次启用的首项 MAX 渠道写入 AppLovinSettings，跳过已禁用配置。
        /// </summary>
        /// <param name="isAndroid">true 写入 AdMobAndroidAppId；false 写入 AdMobIosAppId。</param>
        private void ApplyMaxSettings(bool isAndroid)
        {
#if !NOVA_MAX_AD_DEPENDENCY
            throw new UnityEditor.Build.BuildFailedException(c_MissingAd);
#else
            AdPluginConfig adConfig = GetSDKConfig<AdPluginConfig>();
            if (adConfig == null) return;

            MaxAdChannelConfig maxConfig = null;
            foreach (IAdChannelConfig channelConfig in adConfig.ChannelConfigs.Items)
            {
                if (channelConfig is MaxAdChannelConfig hit && hit.Enabled)
                {
                    maxConfig = hit;
                    break;
                }
            }
            if (maxConfig == null)
            {
                Log.Debug(LogTag.Editor, "[MaxAdPluginBuildProcessor] 当前没有启用的 MAX 渠道，跳过 AppLovinSettings 注入。");
                return;
            }

#if NOVA_APPLOVIN_MAX
            AppLovinSettings settings = AppLovinSettings.Instance;
            if (settings == null)
            {
                Log.Warning(LogTag.Editor, "[MaxAdPluginBuildProcessor] AppLovinSettings.Instance 为空，跳过 AppLovinSettings 注入。");
                return;
            }

            settings.SdkKey = maxConfig.AppKey;
            if (isAndroid)
            {
                settings.AdMobAndroidAppId = maxConfig.AdMobAppIdAndroid;
            }
            else
            {
                settings.AdMobIosAppId = maxConfig.AdMobAppIdIOS;
            }

            settings.SaveAsync();
            AssetDatabase.SaveAssetIfDirty(settings);

            string platform = isAndroid ? "Android" : "iOS";
            Log.Debug(LogTag.Editor, $"[MaxAdPluginBuildProcessor] {platform} AppLovinSettings 已注入：SdkKey 与 AdMob AppId 已写入 AppLovinSettings.asset。");
#else
            Log.Warning(LogTag.Editor, "[MaxAdPluginBuildProcessor] AppLovin MAX（com.applovin.mediation.ads）未安装，跳过 AppLovinSettings 注入。");
#endif
#endif
        }

#if UNITY_IOS
        /// <summary>
        /// MAX SDK 依赖的 xcframework 列表，构建后处理时由基类 EmbedDynamicLibraries 在 Pods 目录递归搜索并 Embed 到 Unity-iPhone target。
        /// 列表对齐 Solar BuildProcessorMax 老实现。
        /// </summary>
        private static readonly string[] s_DynamicLibrariesToEmbed =
        {
            "DTBiOSSDK.xcframework",
            "IASDKCore.xcframework",
            "OMSDK_Pubmatic.xcframework",
            "OMSDK_Pubnativenet.xcframework",
            "OMSDK_Smaato.xcframework",
        };

        /// <summary>
        /// 返回 MAX SDK 依赖的 xcframework 名单，由基类 OnPostprocessBuildOniOS 默认实现负责 Embed。
        /// </summary>
        /// <returns>xcframework 名称数组。</returns>
        protected override string[] GetEmbedXcframeworkNames() => s_DynamicLibrariesToEmbed;

        /// <summary>
        /// iOS 后处理：先执行基类的 xcframework Embed，再补全 SKAdNetworkItems。
        /// 本处理器由 NovaBuildPostprocessor（callbackOrder=int.MaxValue）在 AppLovin 的 plist 写入
        /// （int.MaxValue-10）之后调用，此时 context.XPlistDict 已含 AppLovin 写入内容；
        /// 补全逻辑离线重算完整网络列表以绕开 AppLovin Client.List() 超时导致的 SKAdNetworkItems 残缺。
        /// </summary>
        /// <param name="report">Unity 构建报告。</param>
        /// <param name="context">Nova 构建上下文，提供已加载的 XPlistDict。</param>
        public override void OnPostprocessBuildOniOS(BuildReport report, NovaBuildContext context)
        {
            base.OnPostprocessBuildOniOS(report, context);

#if NOVA_APPLOVIN_MAX
            MaxSkAdNetworkPlistCompleter.Complete(context.XPlistDict);
#endif
        }
#endif
    }
}
