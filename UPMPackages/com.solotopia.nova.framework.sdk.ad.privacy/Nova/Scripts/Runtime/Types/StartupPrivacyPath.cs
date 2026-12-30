/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  StartupPrivacyPath.cs
 * author:    Solotopia
 * created:   2026/12/11
 * descrip:   启动隐私流程的展示分支
 ***************************************************************/

namespace NovaFramework.SDK.AdPrivacy.Runtime
{
    /// <summary>
    /// 启动隐私流程的表单分支。
    /// </summary>
    internal enum StartupPrivacyPath
    {
        /// <summary>
        /// 本次启动没有必需的 UMP 表单。
        /// </summary>
        NoForm,

        /// <summary>
        /// UMP 明确无需收集同意，允许检查普通首次提示。
        /// </summary>
        OutsideGdpr,

        /// <summary>
        /// 本轮在投放范围内或国家未知，且 UMP 的必需表单可供加载。
        /// </summary>
        GdprForm,

        /// <summary>
        /// UMP 要求收集同意，但表单还不可加载，仍执行原生按需展示。
        /// </summary>
        OtherForm,

        /// <summary>
        /// 已知位于普通表单投放范围外。保留原始 UMP 状态，普通首次提示照常判断。
        /// </summary>
        OutsideTarget,
    }
}
