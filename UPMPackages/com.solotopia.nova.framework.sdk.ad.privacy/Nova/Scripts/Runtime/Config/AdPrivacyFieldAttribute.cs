/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  AdPrivacyFieldAttribute.cs
 * author:    Solotopia
 * created:   2026/12/17
 * descrip:   标记预弹框关联开关与协议网址的编辑器展示规则
 ***************************************************************/

using UnityEngine;

namespace NovaFramework.SDK.AdPrivacy.Runtime
{
    /// <summary>
    /// 在配置面板联动预弹框开关并提示无效的协议网址，保留旧配置的字段名称和类型。
    /// </summary>
    internal sealed class AdPrivacyFieldAttribute : PropertyAttribute
    {
        /// <summary>
        /// 当前字段依赖的同级开关名称。网址字段无需指定。
        /// </summary>
        internal string Toggle { get; }

        /// <summary>
        /// 指定控制当前字段可编辑状态的开关。
        /// </summary>
        /// <param name="toggle">同级控制字段名称。</param>
        public AdPrivacyFieldAttribute(string toggle = null) => Toggle = toggle;
    }
}
