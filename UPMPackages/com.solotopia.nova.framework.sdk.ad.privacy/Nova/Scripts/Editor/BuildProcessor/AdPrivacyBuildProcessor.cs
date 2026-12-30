/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  AdPrivacyBuildProcessor.cs
 * author:    Solotopia
 * created:   2026/12/11
 * descrip:   保护 Android UMP 接口并为 iOS 主应用生成 ATT 多语言资源
 ***************************************************************/

using NovaFramework.Editor;
using NovaFramework.Runtime;
using UnityEditor.Build.Reporting;
using NovaFramework.SDK.AdPrivacy.Runtime;
using UnityEditor.Build;
#if UNITY_IOS
using System.IO;
using UnityEditor.iOS.Xcode;
#endif

namespace NovaFramework.SDK.AdPrivacy.Editor
{
    /// <summary>
    /// 将广告隐私需要的移动端规则并入 Nova 构建。
    /// </summary>
    public sealed class AdPrivacyBuildProcessor : NovaSDKBuildProcessor
    {
        /// <summary>
        /// 构建使用正式导出的配置。预制体错误会中断授权，网址问题只警告，不阻止发布。
        /// </summary>
        /// <param name="plugin">当前构建坐标启用的广告隐私配置，未启用时为空。</param>
        internal static void ValidatePrePrompt(AdPrivacyPluginConfig plugin)
        {
            if (plugin == null || !plugin.ShowPrePrompt) return;
            string error = AdPrivacyFieldDrawer.GetPrefabWarning(plugin.PrePromptPrefab);
            if (error != null)
                throw new BuildFailedException($"广告隐私授权的预弹框配置有误。Resources/{plugin.PrePromptPrefab}。{error}");
            if (string.IsNullOrEmpty(plugin.TermsOfServiceUrl) || string.IsNullOrEmpty(plugin.PrivacyPolicyUrl))
                Log.Warning(LogTag.Editor, "广告隐私授权的协议网址不完整，请在 SDK 配置中检查用户协议和隐私政策网址。");
        }

        /// <summary>
        /// 在生成 iOS 工程前检查已启用的业务预弹框。
        /// </summary>
        /// <param name="report">当前 iOS 构建报告。</param>
        /// <param name="context">本次 Nova 构建上下文。</param>
        public override void OnPreprocessBuildOniOS(BuildReport report, NovaBuildContext context)
        {
            ConfigRuntimeSO runtime = EditorUtil.Config.RuntimeProvider.GetCurrent();
            ValidatePrePrompt(runtime?.GetSDKPluginConfig<AdPrivacyPluginConfig>());
        }

#if UNITY_IOS
        /// <summary>
        /// 等待应用其他用途说明写入后，再应用广告隐私授权中的默认文案和翻译。
        /// </summary>
        public override int PostprocessPriority => 1010;

        /// <summary>
        /// 根据当前 iOS 坐标的正式导出，在主应用目标中添加或移除本包的语言资源。
        /// </summary>
        /// <param name="report">本次 Unity 导出的 Xcode 路径。</param>
        /// <param name="context">由 Nova 统一加载和保存的 Xcode 工程及应用 Info.plist。</param>
        public override void OnPostprocessBuildOniOS(BuildReport report, NovaBuildContext context)
        {
            base.OnPostprocessBuildOniOS(report, context);
            // 只读取本次正式导出，禁止从当前窗口或原厂插件设置取值。
            ConfigRuntimeSO runtime = EditorUtil.Config.RuntimeProvider.GetCurrent();
            if (runtime == null || runtime.Platform != PlatformType.iOS) return;
            try
            {
                // 关闭自管插件时仅清理本包已生成的语言资源。
                var plugin = runtime.GetSDKPluginConfig<AdPrivacyPluginConfig>();
                // 旧项目若未填写插件默认值，允许继续使用应用已有用途说明。
                var settings = plugin == null ? null : new AttLocalizationSettings(plugin.Att);
                context.XPlistDict.values.TryGetValue(AttLocalizationSettings.UsageKey, out var existing);
                // 按插件、已有主应用说明和英语翻译的顺序解析最终用途。
                string description = settings?.RequireDefault(existing?.AsString());
                AttLocalizedResources.Sync(report.summary.outputPath, settings, description,
                    (path, include) => SetLanguageFolder(context.XProj, context.TargetGuid, path, include));
                if (!string.IsNullOrWhiteSpace(description))
                    context.XPlistDict.SetString(AttLocalizationSettings.UsageKey, description);
            }
            catch (IOException ex)
            {
                throw new BuildFailedException($"ATT 多语言资源写入失败：{ex.Message}");
            }
            catch (InvalidDataException ex)
            {
                throw new BuildFailedException(ex.Message);
            }
        }

        /// <summary>
        /// 将语言目录本身加入主应用的资源拷贝阶段，保留 .lproj 层级并复用已有引用。
        /// </summary>
        /// <param name="project">本次导出的 Xcode 工程。</param>
        /// <param name="target">应用主目标，不能使用 UnityFramework 目标。</param>
        /// <param name="path">本包管理的相对语言目录。</param>
        /// <param name="include">语言有内容时加入，清空或关闭时移除。</param>
        internal static void SetLanguageFolder(PBXProject project, string target, string path, bool include)
        {
            // 追加导出时复用相同路径的文件引用，保持重复构建幂等。
            string guid = project.FindFileGuidByProjectPath(path);
            if (include)
            {
                if (string.IsNullOrEmpty(guid)) guid = project.AddFolderReference(path, path);
                project.AddFileToBuild(target, guid);
            }
            else if (!string.IsNullOrEmpty(guid))
            {
                project.RemoveFileFromBuild(target, guid);
                project.RemoveFile(guid);
            }
        }
#endif

        /// <summary>
        /// 对已启用的广告隐私配置保留 JNI 调用和代理回调需要的公开入口。
        /// </summary>
        /// <param name="report">本次 Android Player 的构建报告。</param>
        /// <param name="context">用于追加本包 ProGuard 保留规则的 Nova 构建上下文。</param>
        public override void OnPreprocessBuildOnAndroid(BuildReport report, NovaBuildContext context)
        {
            // 仅为当前构建实际启用的隐私插件保留反射入口。
            ConfigRuntimeSO runtime = EditorUtil.Config.RuntimeProvider.GetCurrent();
            if (runtime?.GetSDKPluginConfig<IAdPrivacyPluginConfig>() == null) return;
            ValidatePrePrompt(runtime.GetSDKPluginConfig<AdPrivacyPluginConfig>());

            // 入口判断依赖原生枚举的名称，混淆后仍须能识别 REQUIRED 与 NOT_REQUIRED。
            context.AddProguardRules("NovaAdPrivacy",
                "-keep class com.google.android.ump.UserMessagingPlatform { public *; }\n" +
                "-keep enum com.google.android.ump.ConsentInformation$PrivacyOptionsRequirementStatus { *; }\n" +
                "-keep class com.google.android.ump.ConsentRequestParameters$Builder { public *; }\n" +
                "-keep class com.google.android.ump.ConsentRequestParameters { public *; }\n" +
                "-keep class com.google.android.ump.ConsentDebugSettings$Builder { public *; }\n" +
                "-keep class com.google.android.ump.ConsentDebugSettings { public *; }\n" +
                "-keep class com.google.android.ump.FormError { public *; }\n" +
                "-keep interface com.google.android.ump.** { *; }\n");
        }
    }
}
