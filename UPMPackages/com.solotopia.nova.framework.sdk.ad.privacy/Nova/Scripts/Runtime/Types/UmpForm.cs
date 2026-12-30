/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  UmpForm.cs
 * author:    Solotopia
 * created:   2026/12/11
 * descrip:   原生 UMP 表单展示入口
 ***************************************************************/

namespace NovaFramework.SDK.AdPrivacy.Runtime
{
    /// <summary>
    /// 官方 UMP 的三种展示入口。
    /// </summary>
    internal enum UmpForm
    {
        /// <summary>
        /// 展示先前通过原生 UMP 加载的表单。
        /// </summary>
        Loaded,

        /// <summary>
        /// 调用 UMP 的按需加载并展示入口。
        /// </summary>
        Required,

        /// <summary>
        /// 打开由设置页触发的 UMP 隐私选项。
        /// </summary>
        PrivacyOptions,
    }
}
