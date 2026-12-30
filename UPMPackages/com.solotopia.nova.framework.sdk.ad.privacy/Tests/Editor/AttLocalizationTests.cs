/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  AttLocalizationTests.cs
 * author:    Solotopia
 * created:   2026/12/15
 * descrip:   检查跟踪用途说明的配置兼容与本地化资源生命周期
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.IO;
using NovaFramework.Runtime;
using NovaFramework.SDK.AdPrivacy.Editor;
using NovaFramework.SDK.AdPrivacy.Runtime;
using UnityEditor;
using UnityEngine;
using Path = System.IO.Path;
using NUnit.Framework;

namespace NovaFramework.SDK.AdPrivacy.Tests.Editor
{
    /// <summary>
    /// 在独立临时目录验证资源，不访问项目正式构建目录或真实玩家数据。
    /// </summary>
    public sealed class AttLocalizationTests
    {
        /// <summary>
        /// 每个测试独占的模拟 Xcode 工程目录。
        /// </summary>
        private string m_Path;

        /// <summary>
        /// 本次测试要求挂到应用主目标的目录。
        /// </summary>
        private readonly HashSet<string> m_Resources = new();

        /// <summary>
        /// 测试前创建独立输出目录。
        /// </summary>
        [SetUp]
        public void SetUp()
        {
            m_Path = Path.Combine(Path.GetTempPath(), "NovaAtt-" + Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(m_Path);
            m_Resources.Clear();
        }

        /// <summary>
        /// 测试后移除本次创建的资源和目录。
        /// </summary>
        [TearDown]
        public void TearDown()
        {
            if (Directory.Exists(m_Path)) Directory.Delete(m_Path, true);
        }

        /// <summary>
        /// 旧项目不自动启用翻译。默认值先取广告隐私授权，再沿用已有用途说明，最后使用已启用的英语文案。
        /// </summary>
        [Test]
        public void PluginDefaultTakesPriorityAndLegacyPlistStillWorks()
        {
            // 没有 ATT 字段的旧配置不主动生成任何语言资源。
            var legacy = new AttLocalizationSettings(null);
            Assert.That(legacy.Enabled, Is.False);
            Assert.That(legacy.ResolveDefault("旧说明"), Is.EqualTo("旧说明"));
            AttLocalizedResources.Sync(m_Path, legacy, null, SetResource);
            Assert.That(Directory.GetFileSystemEntries(m_Path), Is.Empty);
            // 单语和多语言采用同一条插件默认说明。
            var config = new AttUsageConfig { DefaultDescription = " 新说明 ", English = "Sample" };
            Assert.That(new AttLocalizationSettings(config).ResolveDefault("旧说明"), Is.EqualTo("新说明"));
            config.Enabled = true;
            Assert.That(new AttLocalizationSettings(config).ResolveDefault(null), Is.EqualTo("新说明"));
            config.DefaultDescription = string.Empty;
            Assert.That(new AttLocalizationSettings(config).ResolveDefault("旧说明"), Is.EqualTo("旧说明"));
            Assert.That(new AttLocalizationSettings(config).ResolveDefault(null), Is.EqualTo("Sample"));
        }

        /// <summary>
        /// 取消默认说明覆盖只切换生效的文字，不改动已填的默认值、英语翻译或本地化开关。
        /// </summary>
        [Test]
        public void ReferenceTextDoesNotOverwriteProjectTranslations()
        {
            // 默认说明和英语翻译是两个可独立配置的值。
            var config = new AttUsageConfig { DefaultDescription = "自定义", UseReferenceDescription = true, Enabled = true, English = "Custom" };
            // 参考默认文案不应覆盖项目自定义翻译。
            var reference = new AttLocalizationSettings(config);
            Assert.That(reference.ResolveDefault("旧说明"), Is.EqualTo(AttLocalizationSettings.ReferenceDescription));
            Assert.That(reference.Texts["en"], Is.EqualTo("Custom"));
            config.UseReferenceDescription = false;
            Assert.That(new AttLocalizationSettings(config).ResolveDefault(null), Is.EqualTo("自定义"));
        }

        /// <summary>
        /// 新配置默认有参考说明，旧配置支持从主应用读取，用户清空且没有其他来源时单语构建也应失败。
        /// </summary>
        [Test]
        public void SingleLanguageRequiresEffectiveDescription()
        {
            // 全新项目的默认行为。
            var config = new AdPrivacyPluginConfig();
            Assert.That(new AttLocalizationSettings(config.Att).RequireDefault(null), Is.EqualTo(AttLocalizationSettings.ReferenceDescription));
            // 已保存的旧项目仍然优先采用用户设置。
            var legacy = new AttLocalizationSettings(new AttUsageConfig { UseReferenceDescription = false });
            Assert.That(legacy.RequireDefault("原有说明"), Is.EqualTo("原有说明"));
            Assert.Throws<InvalidDataException>(() => legacy.RequireDefault(" "));
        }

        /// <summary>
        /// 两个移动端构建入口共用导出配置检查。关闭时忽略无效资源，开启时无效资源不能发布。
        /// </summary>
        [Test]
        public void BuildRejectsOnlyEnabledInvalidPrePrompt()
        {
            var missing = JsonUtility.FromJson<AdPrivacyPluginConfig>("{\"m_ShowPrePrompt\":true,\"m_PrePromptPrefab\":\"Missing/StudioPanel\"}");
            var disabled = JsonUtility.FromJson<AdPrivacyPluginConfig>("{\"m_ShowPrePrompt\":false,\"m_PrePromptPrefab\":\"Missing/StudioPanel\"}");
            var blank = JsonUtility.FromJson<AdPrivacyPluginConfig>("{\"m_ShowPrePrompt\":true,\"m_PrePromptPrefab\":\"  \"}");
            Assert.DoesNotThrow(() => AdPrivacyBuildProcessor.ValidatePrePrompt(null));
            Assert.DoesNotThrow(() => AdPrivacyBuildProcessor.ValidatePrePrompt(disabled));
            Assert.DoesNotThrow(() => AdPrivacyBuildProcessor.ValidatePrePrompt(blank));
            var failure = Assert.Throws<UnityEditor.Build.BuildFailedException>(() => AdPrivacyBuildProcessor.ValidatePrePrompt(missing));
            Assert.That(failure.Message, Does.Contain("Missing/StudioPanel"));
        }

        /// <summary>
        /// 在实际 SDK 配置的序列化字段上验证面板可见性、首次模板、重新启用及通用配置隔离。
        /// </summary>
        [Test]
        public void AttFieldsBelongToAdPrivacyAndSurviveSerialization()
        {
            // 用临时运行时配置模拟在各平台间切换，保留与 ATT 无关的原有权限。
            var runtime = ScriptableObject.CreateInstance<ConfigRuntimeSO>();
            try
            {
                runtime.PrivacyConfigs = new PrivacyConfigs { ExtensionConfigsJson = "{}", InfoPlistUsageDescriptions = "{}" };
                runtime.Platform = PlatformType.Android;
                runtime.EnabledSDKConfigs.Add(new AdPrivacyPluginConfig());
                // 在真实序列化结构上模拟项目配置窗口。
                using var serialized = new SerializedObject(runtime);
                // 通过 ConfigWindow 实际访问的插件子字段完成编辑。
                // 校验总开关禁用时保留 GDPR 选项，以及与实际协议跳转一致的网址校验。
                var entry = serialized.FindProperty("EnabledSDKConfigs").GetArrayElementAtIndex(0);
                // 以真实的序列化路径验证控制字段不会跨配置格。
                var gdpr = entry.FindPropertyRelative("m_ShowPrePromptBeforeGdpr");
                // 路径与 GDPR 前置选项同属总开关，预制体资源键不使用网址规则。
                var prefab = entry.FindPropertyRelative("m_PrePromptPrefab");
                Assert.That(prefab.stringValue, Is.EqualTo(AdPrivacyPrompt.PrefabKey));
                Assert.That(AdPrivacyFieldDrawer.NeedsWarning(prefab), Is.False);
                Assert.That(AdPrivacyFieldDrawer.IsEditable(prefab, "m_ShowPrePrompt"), Is.True);
                prefab.stringValue = "Assets/Resources/MyPanel.prefab";
                Assert.That(AdPrivacyFieldDrawer.NeedsWarning(prefab), Is.True);
                prefab.stringValue = "Missing/StudioPanel";
                Assert.That(AdPrivacyFieldDrawer.NeedsWarning(prefab), Is.True);
                prefab.stringValue = "Privacy/StudioPanel";
                gdpr.boolValue = true;
                Assert.That(AdPrivacyFieldDrawer.IsEditable(gdpr, "m_ShowPrePrompt"), Is.True);
                entry.FindPropertyRelative("m_ShowPrePrompt").boolValue = false;
                Assert.That(AdPrivacyFieldDrawer.IsEditable(gdpr, "m_ShowPrePrompt"), Is.False);
                Assert.That(gdpr.boolValue, Is.True);
                Assert.That(AdPrivacyFieldDrawer.IsEditable(prefab, "m_ShowPrePrompt"), Is.False);
                Assert.That(AdPrivacyFieldDrawer.NeedsWarning(prefab), Is.False);
                // 不可打开的网址需要在配置页中提示。
                var url = entry.FindPropertyRelative("m_PrivacyPolicyUrl");
                url.stringValue = "file:///private";
                Assert.That(AdPrivacyFieldDrawer.NeedsWarning(url), Is.True);
                url.stringValue = "https://example.org/privacy";
                Assert.That(AdPrivacyFieldDrawer.NeedsWarning(url), Is.False);
                // iOS 场景下再验证 ATT 文案。
                var field = entry.FindPropertyRelative("m_Att");
                // 使用项目配置窗口同一个属性绘制器判断平台可见性。
                var drawer = new AttUsageConfigDrawer();
                Assert.That(drawer.GetPropertyHeight(field, GUIContent.none), Is.Zero);
                Assert.That(AttUsageConfigDrawer.IsIosEntry(field), Is.False);
                serialized.FindProperty("Platform").intValue = (int)PlatformType.iOS;
                Assert.That(AttUsageConfigDrawer.IsIosEntry(field), Is.True);
                // 关闭时八行参考文字只用于预览，检查面板不会改写保存值。
                float disabledHeight = drawer.GetPropertyHeight(field, GUIContent.none);
                Assert.That(disabledHeight, Is.GreaterThanOrEqualTo(12 * EditorGUIUtility.singleLineHeight));
                Assert.That(AttUsageConfigDrawer.NeedsExamples(field), Is.True);
                foreach (var language in AttLocalizationSettings.Languages)
                    Assert.That(field.FindPropertyRelative(language.Field).stringValue, Is.Empty);
                Assert.That(field.FindPropertyRelative(nameof(AttUsageConfig.UseReferenceDescription)).boolValue, Is.True);
                field.FindPropertyRelative(nameof(AttUsageConfig.UseReferenceDescription)).boolValue = false;
                field.FindPropertyRelative(nameof(AttUsageConfig.DefaultDescription)).stringValue = "应用说明";
                field.FindPropertyRelative(nameof(AttUsageConfig.Enabled)).boolValue = true;
                AttUsageConfigDrawer.InitializeTranslations(field);
                Assert.That(drawer.GetPropertyHeight(field, GUIContent.none), Is.EqualTo(disabledHeight));
                foreach (var language in AttLocalizationSettings.Languages)
                    Assert.That(field.FindPropertyRelative(language.Field).stringValue, Is.EqualTo(language.Example));
                field.FindPropertyRelative(nameof(AttUsageConfig.Japanese)).stringValue = "カスタム";
                field.FindPropertyRelative(nameof(AttUsageConfig.French)).stringValue = "";
                field.FindPropertyRelative(nameof(AttUsageConfig.Enabled)).boolValue = false;
                Assert.That(AttUsageConfigDrawer.NeedsExamples(field), Is.False);
                Assert.That(drawer.GetPropertyHeight(field, GUIContent.none), Is.EqualTo(disabledHeight));
                field.FindPropertyRelative(nameof(AttUsageConfig.Enabled)).boolValue = true;
                AttUsageConfigDrawer.InitializeTranslations(field);
                serialized.ApplyModifiedPropertiesWithoutUndo();
                // 对导出使用的插件类型执行一次实际 Unity 序列化往返。
                var plugin = runtime.GetSDKPluginConfig<AdPrivacyPluginConfig>();
                // 读取序列化后的实际 ATT 配置。
                var copy = JsonUtility.FromJson<AdPrivacyPluginConfig>(JsonUtility.ToJson(plugin));
                // 按正式构建规则解析保存后的语言设置。
                var settings = new AttLocalizationSettings(copy.Att);
                Assert.That(copy.PrePromptPrefab, Is.EqualTo("Privacy/StudioPanel"));
                Assert.That(settings.Enabled, Is.True);
                Assert.That(settings.ResolveDefault(null), Is.EqualTo("应用说明"));
                Assert.That(settings.Texts["ja"], Is.EqualTo("カスタム"));
                Assert.That(settings.Texts["fr"], Is.Empty);
                Assert.That(runtime.PrivacyConfigs.ExtensionConfigsJson, Is.EqualTo("{}"));
                Assert.That(runtime.PrivacyConfigs.InfoPlistUsageDescriptions, Is.EqualTo("{}"));
            }
            finally
            {
                UnityEngine.Object.DestroyImmediate(runtime);
            }
        }

        /// <summary>
        /// 生成八种参考文案作为独立的导出测试输入。
        /// </summary>
        /// <returns>已开启多语言的测试配置。</returns>
        private static AttLocalizationSettings CreateLocalizedSettings()
        {
            // 资源测试不依赖编辑器打开配置面板。
            var settings = new AttLocalizationSettings(new AttUsageConfig { Enabled = true });
            foreach (var language in AttLocalizationSettings.Languages)
                settings.Texts[language.Code] = language.Example;
            return settings;
        }

        /// <summary>
        /// 核对多语言、转义、重复构建、删除单个语言和整体关闭后的资源与引用。
        /// </summary>
        [Test]
        public void EightLanguagesSupportAppendAndRemoval()
        {
            // 配置中的特殊字符不得形成第二个 plist 键。
            var settings = CreateLocalizedSettings();
            settings.Texts["fr"] = "deux \"mots\"\\test\nsuite";
            AttLocalizedResources.Sync(m_Path, settings, "default", SetResource);
            Assert.That(m_Resources.Count, Is.EqualTo(8));
            foreach (string code in new[] { "en", "zh-Hans", "zh-Hant", "fr", "de", "ja", "ko", "es" })
            {
                Assert.That(m_Resources.Contains($"NovaAdPrivacy/{code}.lproj"), Is.True);
                Assert.That(File.ReadAllText(ResourcePath(code)), Does.Contain("\"NSUserTrackingUsageDescription\" = "));
            }
            Assert.That(File.ReadAllText(ResourcePath("fr")), Does.Contain("deux \\\"mots\\\"\\\\test\\nsuite"));
            settings.Texts["fr"] = " ";
            settings.Texts["zh-Hans"] = "更新后的描述";
            AttLocalizedResources.Sync(m_Path, settings, "default", SetResource);
            Assert.That(m_Resources.Count, Is.EqualTo(7));
            Assert.That(File.Exists(ResourcePath("fr")), Is.False);
            Assert.That(File.ReadAllText(ResourcePath("zh-Hans")), Does.Contain("更新后的描述"));
            settings = new AttLocalizationSettings(new AttUsageConfig());
            AttLocalizedResources.Sync(m_Path, settings, null, SetResource);
            Assert.That(m_Resources, Is.Empty);
            Assert.That(Directory.GetFiles(m_Path, "*", SearchOption.AllDirectories), Is.Empty);
        }

        /// <summary>
        /// 项目已有表、空默认说明或空翻译应当在写入前报告，避免部分覆盖。
        /// </summary>
        [Test]
        public void ExistingResourcesAndInvalidConfigurationAreNotOverwritten()
        {
            // 使用最后一种语言制造冲突，以检查其他语言是否提前写入。
            var settings = CreateLocalizedSettings();
            Assert.Throws<InvalidDataException>(() => AttLocalizedResources.Sync(m_Path, settings, "", SetResource));
            // 模拟项目自己管理的同名权限资源。
            string file = Path.Combine(m_Path, "Resources", "es.lproj", "InfoPlist.strings");
            Directory.CreateDirectory(Path.GetDirectoryName(file));
            File.WriteAllText(file, "project-owned");
            Assert.Throws<InvalidDataException>(() => AttLocalizedResources.Sync(m_Path, settings, "base", SetResource));
            Assert.That(m_Resources, Is.Empty);
            Assert.That(File.ReadAllText(file), Is.EqualTo("project-owned"));
            Assert.That(File.Exists(ResourcePath("en")), Is.False);
            foreach (var language in AttLocalizationSettings.Languages) settings.Texts[language.Code] = "";
            Assert.Throws<InvalidDataException>(() => AttLocalizedResources.Sync(m_Path, settings, "base", SetResource));
        }

        /// <summary>
        /// 关闭本包时，编辑过的生成文件不能作为旧文件直接清理。
        /// </summary>
        [Test]
        public void ManualAdditionsInGeneratedFilesArePreserved()
        {
            // 模拟正常导出后人工追加权限说明。
            var settings = CreateLocalizedSettings();
            AttLocalizedResources.Sync(m_Path, settings, "default", SetResource);
            File.AppendAllText(ResourcePath("ja"), "\"NSCameraUsageDescription\" = \"Camera\";");
            Assert.Throws<InvalidDataException>(() => AttLocalizedResources.Sync(m_Path, null, null, SetResource));
            Assert.That(File.ReadAllText(ResourcePath("ja")), Does.Contain("NSCameraUsageDescription"));
            Assert.That(m_Resources.Count, Is.EqualTo(8));
        }

        /// <summary>
        /// 模拟主目标资源集合中的添加和删除。
        /// </summary>
        /// <param name="path">相对于当前工程的本地化目录。</param>
        /// <param name="include">是否加入主应用。</param>
        private void SetResource(string path, bool include)
        {
            if (include) m_Resources.Add(path);
            else m_Resources.Remove(path);
        }

        /// <summary>
        /// 定位本次测试输出的本地化权限表。
        /// </summary>
        /// <param name="code">语言代码。</param>
        /// <returns>本次测试文件的完整路径。</returns>
        private string ResourcePath(string code) => Path.Combine(m_Path, "NovaAdPrivacy", code + ".lproj", "InfoPlist.strings");
    }
}
