/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  UmpStatus.cs
 * author:    Solotopia
 * created:   2026/12/11
 * descrip:   统一双端 UMP 同意状态
 ***************************************************************/

namespace NovaFramework.SDK.AdPrivacy.Runtime
{
    /// <summary>
    /// 统一 Android 和 iOS UMP 的同意状态。
    /// </summary>
    internal enum UmpStatus
    {
        /// <summary>
        /// 尚未取得可用的 UMP 同意状态。
        /// </summary>
        Unknown = 0,

        /// <summary>
        /// UMP 报告当前无需收集同意。
        /// </summary>
        NotRequired = 1,

        /// <summary>
        /// UMP 报告当前需要收集或更新同意。
        /// </summary>
        Required = 2,

        /// <summary>
        /// UMP 已取得所需的选择，具体授权范围由各同意字段表示。
        /// </summary>
        Obtained = 3,
    }
}
