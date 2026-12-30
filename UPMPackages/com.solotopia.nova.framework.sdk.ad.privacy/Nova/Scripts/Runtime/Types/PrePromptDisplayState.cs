/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  PrePromptDisplayState.cs
 * author:    Solotopia
 * created:   2026/12/11
 * descrip:   安装级业务预弹框的展示记录
 ***************************************************************/

namespace NovaFramework.SDK.AdPrivacy.Runtime
{
    /// <summary>
    /// 持久化的业务预弹机会状态，已分配的值用于跨版本读回。
    /// </summary>
    internal enum PrePromptDisplayState
    {
        /// <summary>
        /// 仍可在符合条件时展示一次业务预弹框。
        /// </summary>
        Available = 0,

        /// <summary>
        /// 已准备展示 GDPR 表单，等待原生回执确认结果。
        /// </summary>
        UmpPresentationPending = 1,

        /// <summary>
        /// 已显示业务预弹框或已确认用户走过 GDPR 同意流程。
        /// </summary>
        Consumed = 2,
    }
}
