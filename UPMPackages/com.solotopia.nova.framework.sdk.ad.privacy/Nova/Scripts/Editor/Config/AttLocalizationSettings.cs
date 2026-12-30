/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  AttLocalizationSettings.cs
 * author:    Solotopia
 * created:   2026/12/15
 * descrip:   iOS 跟踪用途说明的语言模板与构建数据
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.IO;
using NovaFramework.SDK.AdPrivacy.Runtime;

namespace NovaFramework.SDK.AdPrivacy.Editor
{
    /// <summary>
    /// 将正式导出的广告隐私配置映射到 iOS 语言目录。参考文案只在编辑器主动启用时写入。
    /// </summary>
    internal sealed class AttLocalizationSettings
    {
        /// <summary>
        /// 主应用和各语言权限表共用的跟踪用途说明键。
        /// </summary>
        internal const string UsageKey = "NSUserTrackingUsageDescription";

        /// <summary>
        /// 取消覆盖默认跟踪说明时，面板和主应用 Info.plist 使用同一份英语参考文字。
        /// </summary>
        internal const string ReferenceDescription = "This uses device info for more personalized ads and content";

        /// <summary>
        /// 面板和构建共用的语言表。固定语言代码限制输出路径，字段名对应插件内的序列化配置。
        /// </summary>
        internal static readonly (string Code, string Label, string Field, string Example, Func<AttUsageConfig, string> Read)[] Languages =
        {
            ("en", "英语", nameof(AttUsageConfig.English), ReferenceDescription, value => value.English),
            ("zh-Hans", "简体中文", nameof(AttUsageConfig.SimplifiedChinese), "我们使用设备信息来提供个性化的广告和内容。", value => value.SimplifiedChinese),
            ("zh-Hant", "繁体中文", nameof(AttUsageConfig.TraditionalChinese), "我們使用設備信息來提供個性化的廣告和內容。", value => value.TraditionalChinese),
            ("fr", "法语", nameof(AttUsageConfig.French), "Cela permet d'utiliser les informations du téléphone pour afficher des contenus publicitaires plus pertinents.", value => value.French),
            ("de", "德语", nameof(AttUsageConfig.German), "Dies benutzt Gerätinformationen für relevantere Werbeinhalte", value => value.German),
            ("ja", "日语", nameof(AttUsageConfig.Japanese), "これはユーザーデータをもとに、より関連性の高い広告コンテンツをお客様に提供します", value => value.Japanese),
            ("ko", "韩语", nameof(AttUsageConfig.Korean), "보다 개인화된 광고 및 콘텐츠를 위해 기기 정보를 사용합니다.", value => value.Korean),
            ("es", "西班牙语", nameof(AttUsageConfig.Spanish), "Esto utiliza la información del dispositivo para anuncios y contenido más personalizados", value => value.Spanish),
        };

        /// <summary>
        /// 当前导出的广告隐私授权配置是否开启多语言。
        /// </summary>
        internal readonly bool Enabled;

        /// <summary>
        /// 实际写入对应语言资源的文本，空白表示不生成该语言。
        /// </summary>
        internal readonly Dictionary<string, string> Texts = new(StringComparer.Ordinal);

        /// <summary>
        /// 广告隐私授权模块配置的主应用默认跟踪用途说明。
        /// </summary>
        private readonly string m_DefaultDescription;

        /// <summary>
        /// 仅使用当前启用的广告隐私插件配置，不读取通用隐私扩展或原厂 SDK 设置。
        /// </summary>
        /// <param name="config">广告隐私模块中的 iOS 授权设置，旧资产可能为空。</param>
        internal AttLocalizationSettings(AttUsageConfig config)
        {
            Enabled = config?.Enabled == true;
            m_DefaultDescription = config?.UseReferenceDescription == true ? ReferenceDescription : config?.DefaultDescription;
            foreach (var language in Languages)
                Texts[language.Code] = config == null ? string.Empty : language.Read(config);
        }

        /// <summary>
        /// 优先采用模块内默认说明，旧工程沿用已写入应用的说明。启用多语言且都未填写时采用英语文案。
        /// </summary>
        /// <param name="existing">本次导出主应用 Info.plist 中已有的用途说明。</param>
        /// <returns>最终使用的默认说明，未配置时可能为空。</returns>
        internal string ResolveDefault(string existing)
        {
            if (!string.IsNullOrWhiteSpace(m_DefaultDescription)) return m_DefaultDescription.Trim();
            if (!string.IsNullOrWhiteSpace(existing)) return existing;
            return Enabled ? Texts["en"]?.Trim() : null;
        }

        /// <summary>
        /// 启用广告隐私后，单语和多语言构建都必须能从主应用读取有效用途说明。
        /// </summary>
        /// <param name="existing">项目已经写入主应用的用途说明。</param>
        /// <returns>最终要写入 Info.plist 的非空说明。</returns>
        internal string RequireDefault(string existing)
        {
            // 使用与面板一致的优先级，保留旧版项目通过其他渠道提供的说明。
            string description = ResolveDefault(existing);
            if (string.IsNullOrWhiteSpace(description))
                throw new InvalidDataException("缺少 iOS 跟踪用途说明。请在「SDK 配置 → 广告隐私授权」填写 ATT 默认用途说明或取消覆盖，重新导出后再构建。");
            return description;
        }
    }
}
