/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  StartupPresentation.cs
 * author:    Solotopia
 * created:   2026/12/17
 * descrip:   区分启动展示结果及后续系统授权条件
 ***************************************************************/

namespace NovaFramework.SDK.AdPrivacy.Runtime
{
    /// <summary>
    /// 启动展示阶段的结果。UMP 失败时按阶段记录原因，统一跳过本轮 ATT。
    /// </summary>
    internal enum StartupPresentation
    {
        /// <summary>
        /// 业务提示中断，不能继续授权或启动广告。
        /// </summary>
        Interrupted,

        /// <summary>
        /// 本次需要的展示均已完成或无需展示。
        /// </summary>
        Completed,

        /// <summary>
        /// 更新、独立预加载或原生展示准备失败，尚未调用展示。
        /// </summary>
        FailedBeforePresentation,

        /// <summary>
        /// 已调用原生展示接口，发生错误时无法确认用户是否看过表单。
        /// </summary>
        PresentationFailed,
    }
}
