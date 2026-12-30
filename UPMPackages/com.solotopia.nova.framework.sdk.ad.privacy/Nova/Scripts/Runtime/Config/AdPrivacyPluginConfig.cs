/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  AdPrivacyPluginConfig.cs
 * author:    Solotopia
 * created:   2026/12/11
 * descrip:   广告隐私配置及业务预弹框展示时机
 ***************************************************************/

using System;
using NovaFramework.Runtime;
using UnityEngine;
using UnityEngine.Scripting;

namespace NovaFramework.SDK.AdPrivacy.Runtime
{
    /// <summary>
    /// 在 Nova 配置中启用广告隐私，设置业务预弹框、协议网址和 iOS 跟踪授权说明。
    /// </summary>
    [Serializable]
    [Preserve]
    public sealed class AdPrivacyPluginConfig : IAdPrivacyPolicyLinksConfig
    {
        /// <summary>
        /// 控制首次业务预弹框和编辑器预览。已有项目默认沿用原展示规则。
        /// </summary>
        [SerializeField]
        [InspectorName("显示业务预弹框")]
        [Tooltip("开启后，明确在 GDPR 表单范围外且尚未展示过的用户会先看到业务页。关闭后跳过所有业务页和编辑器预览，UMP 和 ATT 仍按条件执行。")]
        private bool m_ShowPrePrompt = true;

        /// <summary>
        /// 启动时按需加载的独立预弹框，使用 Resources 下不含扩展名的相对路径。
        /// </summary>
        [SerializeField]
        [AdPrivacyField(nameof(m_ShowPrePrompt))]
        [InspectorName("业务预弹框预制体路径")]
        [Tooltip("填写 Resources 下的相对路径，不含扩展名。例如 Privacy/MyPanel。留空使用包内默认预制体。")]
        private string m_PrePromptPrefab = AdPrivacyPrompt.PrefabKey;

        /// <summary>
        /// 项目是否在 UMP 要求显示 GDPR 表单时先展示业务预弹框。
        /// </summary>
        [SerializeField]
        [AdPrivacyField(nameof(m_ShowPrePrompt))]
        [InspectorName("显示 GDPR 页面前先弹出业务预弹框")]
        [Tooltip("总开关开启且还有首次展示机会时，勾选可在必需且可用的 GDPR 表单前展示业务页。取消勾选不影响范围外的首次提示。")]
        private bool m_ShowPrePromptBeforeGdpr = false;

        /// <summary>
        /// 项目用户协议页面的完整网址。
        /// </summary>
        [SerializeField]
        [AdPrivacyField]
        [InspectorName("用户协议网址")]
        [Tooltip("玩家点击业务预弹框中的《用户协议》时打开的完整 HTTP 或 HTTPS 网址。")]
        private string m_TermsOfServiceUrl = string.Empty;

        /// <summary>
        /// 项目隐私政策页面的完整网址。
        /// </summary>
        [SerializeField]
        [AdPrivacyField]
        [InspectorName("隐私政策网址")]
        [Tooltip("玩家点击业务预弹框中的《隐私政策》时打开的完整 HTTP 或 HTTPS 网址。")]
        private string m_PrivacyPolicyUrl = string.Empty;

        /// <summary>
        /// iOS 构建使用的跟踪授权默认说明和各语言文案，随广告隐私插件配置导出。
        /// </summary>
        [SerializeField]
        [InspectorName("iOS 广告跟踪授权（ATT）")]
        private AttUsageConfig m_Att = new() { UseReferenceDescription = true };

        /// <summary>
        /// 仅用于开发构建的 UMP 地区测试，默认不改变真实地区判断。
        /// </summary>
        [SerializeField]
        [Header("开发构建专用 · Google UMP 测试")]
        [InspectorName("UMP 测试地区")]
        [Tooltip("仅限开发构建。Android 在 Google 确认测试设备后同步模拟表单范围，iOS 只向 Google 传入测试参数，本地按网络国家筛选。切换地区不会清除同意记录或重置 ATT。")]
        private UmpDebugGeography m_DebugGeography = UmpDebugGeography.Disabled;

        /// <summary>
        /// 官方 UMP 日志提供的当前平台测试设备哈希值，禁止填入原始设备标识。
        /// </summary>
        [SerializeField]
        [InspectorName("UMP 测试设备哈希")]
        [Tooltip("仅在开发配置中填写一台测试设备的 UMP 哈希值，保留原始大小写。留空时关闭地区模拟。")]
        private string m_TestDeviceHashedId = string.Empty;

        /// <summary>
        /// Nova 配置窗口显示的中文名称。
        /// </summary>
        public string DisplayName => "广告隐私授权";

        /// <summary>
        /// 是否允许展示业务预弹框和编辑器预览，不影响 UMP 与 ATT。
        /// </summary>
        internal bool ShowPrePrompt => m_ShowPrePrompt;

        /// <summary>
        /// 本次授权使用的 Resources 路径。未配置或旧配置缺少字段时使用包内预制体。
        /// </summary>
        public string PrePromptPrefab => string.IsNullOrWhiteSpace(m_PrePromptPrefab) ? AdPrivacyPrompt.PrefabKey : m_PrePromptPrefab.Trim();

        /// <summary>
        /// 在符合条件的 GDPR 表单前展示业务预弹框。
        /// </summary>
        public bool ShowPrePromptBeforeGdpr => m_ShowPrePromptBeforeGdpr;

        /// <summary>
        /// 可在浏览器中打开的用户协议网址，未配置有效网址时返回空字符串。
        /// </summary>
        public string TermsOfServiceUrl => GetWebUrl(m_TermsOfServiceUrl);

        /// <summary>
        /// 可在浏览器中打开的隐私政策网址，未配置有效网址时返回空字符串。
        /// </summary>
        public string PrivacyPolicyUrl => GetWebUrl(m_PrivacyPolicyUrl);

        /// <summary>
        /// 供同包 iOS 构建处理器读取正式导出的授权文案。
        /// </summary>
        internal AttUsageConfig Att => m_Att;

        /// <summary>
        /// 生成本轮更新的调试参数，正式构建和不完整的配置始终按真实地区运行。
        /// </summary>
        /// <param name="developmentBuild">当前 Player 是否为 Unity 开发构建。</param>
        /// <param name="testDeviceId">仅在允许测试时向原生桥传递去掉首尾空白的哈希值。</param>
        /// <returns>双端通用的测试地区，禁用时不创建原生调试设置。</returns>
        internal UmpDebugGeography GetDebugGeography(bool developmentBuild, out string testDeviceId)
        {
            testDeviceId = null;
            if (!developmentBuild || string.IsNullOrWhiteSpace(m_TestDeviceHashedId) ||
                m_DebugGeography is not (UmpDebugGeography.Eea or UmpDebugGeography.RegulatedUSState or UmpDebugGeography.Other))
                return UmpDebugGeography.Disabled;

            testDeviceId = m_TestDeviceHashedId.Trim();
            return m_DebugGeography;
        }

        /// <summary>
        /// 将配置值解析为可用于打开协议网页的绝对网址。
        /// </summary>
        /// <param name="value">项目填写的协议网址。</param>
        /// <returns>HTTP 或 HTTPS 网址，留空或格式无效时返回空字符串。</returns>
        internal static string GetWebUrl(string value)
        {
            if (!Uri.TryCreate(value?.Trim(), UriKind.Absolute, out var uri) ||
                (uri.Scheme != Uri.UriSchemeHttps && uri.Scheme != Uri.UriSchemeHttp) ||
                string.IsNullOrEmpty(uri.Host))
                return string.Empty;

            return uri.AbsoluteUri;
        }
    }
}
