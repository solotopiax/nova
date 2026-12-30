/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  AttUsageConfig.cs
 * author:    Solotopia
 * created:   2026/12/15
 * descrip:   广告隐私授权模块的 iOS 跟踪用途说明
 ***************************************************************/

using System;
using UnityEngine;

namespace NovaFramework.SDK.AdPrivacy.Runtime
{
    /// <summary>
    /// 跟随广告隐私 SDK 保存和导出的系统弹框文案。语言采用固定字段，避免按列表下标错配。
    /// </summary>
    [Serializable]
    internal sealed class AttUsageConfig
    {
        /// <summary>
        /// 项目明确取消覆盖时改用英语参考说明，保留已填写的自定义值。旧资产默认继续使用原说明。
        /// </summary>
        [SerializeField] internal bool UseReferenceDescription;

        /// <summary>
        /// 主应用 Info.plist 中的默认用途说明。旧配置留空时保留应用已有说明。
        /// </summary>
        [SerializeField] internal string DefaultDescription = string.Empty;

        /// <summary>
        /// 勾选后为有内容的语言生成 InfoPlist.strings，取消勾选仍保留翻译。
        /// </summary>
        [SerializeField] internal bool Enabled;

        /// <summary>
        /// 英语（en）跟踪用途说明。
        /// </summary>
        [SerializeField] internal string English = string.Empty;

        /// <summary>
        /// 简体中文（zh-Hans）跟踪用途说明。
        /// </summary>
        [SerializeField] internal string SimplifiedChinese = string.Empty;

        /// <summary>
        /// 繁体中文（zh-Hant）跟踪用途说明。
        /// </summary>
        [SerializeField] internal string TraditionalChinese = string.Empty;

        /// <summary>
        /// 法语（fr）跟踪用途说明。
        /// </summary>
        [SerializeField] internal string French = string.Empty;

        /// <summary>
        /// 德语（de）跟踪用途说明。
        /// </summary>
        [SerializeField] internal string German = string.Empty;

        /// <summary>
        /// 日语（ja）跟踪用途说明。
        /// </summary>
        [SerializeField] internal string Japanese = string.Empty;

        /// <summary>
        /// 韩语（ko）跟踪用途说明。
        /// </summary>
        [SerializeField] internal string Korean = string.Empty;

        /// <summary>
        /// 西班牙语（es）跟踪用途说明。
        /// </summary>
        [SerializeField] internal string Spanish = string.Empty;
    }
}
