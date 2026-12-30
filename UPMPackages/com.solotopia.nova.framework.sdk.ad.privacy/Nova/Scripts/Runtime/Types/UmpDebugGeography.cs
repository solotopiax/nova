/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  UmpDebugGeography.cs
 * author:    Solotopia
 * created:   2026/12/15
 * descrip:   对齐双端 Google UMP 的测试地区
 ***************************************************************/

using UnityEngine;

namespace NovaFramework.SDK.AdPrivacy.Runtime
{
    /// <summary>
    /// 数值对应 Google 原生调试枚举，跳过已弃用的非欧洲选项 2。
    /// </summary>
    internal enum UmpDebugGeography
    {
        /// <summary>
        /// 不指定测试地区，沿用 UMP 正常判断。
        /// </summary>
        [InspectorName("关闭（真实地区）")]
        Disabled = 0,

        /// <summary>
        /// 模拟欧洲经济区的同意流程。
        /// </summary>
        [InspectorName("欧洲经济区")]
        Eea = 1,

        /// <summary>
        /// 模拟适用美国州级法规的地区。
        /// </summary>
        [InspectorName("美国受监管州")]
        RegulatedUSState = 3,

        /// <summary>
        /// 模拟无适用地区法规的测试设备。
        /// </summary>
        [InspectorName("其他地区")]
        Other = 4,
    }
}
