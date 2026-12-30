/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  AdPrivacyPrePromptView.Visitors.cs
 * author:    Solotopia
 * created:   2026/12/14
 * descrip:   业务预弹框的序列化引用和单次交互状态
 ***************************************************************/

using TMPro;
using UnityEngine;
using UnityEngine.UI;

namespace NovaFramework.SDK.AdPrivacy.Runtime
{
    /// <summary>
    /// 内置面板和项目预制体共用的按钮与协议正文绑定。
    /// </summary>
    public sealed partial class AdPrivacyPrePromptView
    {
        /// <summary>
        /// 需要自动适配安全区的居中内容区。使用项目自己的布局规则时留空。
        /// </summary>
        [SerializeField, InspectorName("安全区内容面板（可选）")]
        private RectTransform m_DefaultContentRoot;

        /// <summary>
        /// 唯一能正常结束当前业务预弹框的按钮。
        /// </summary>
        [SerializeField, InspectorName("继续按钮（必填）")]
        private Button m_ContinueButton;

        /// <summary>
        /// 可选的协议正文，支持中文协议名称及 terms、privacy 两种链接标记。
        /// </summary>
        [SerializeField, InspectorName("协议正文（可选）")]
        private TMP_Text m_Content;

        /// <summary>
        /// 自定义布局中的独立用户协议按钮。
        /// </summary>
        [SerializeField, InspectorName("用户协议按钮（可选）")]
        private Button m_TermsButton;

        /// <summary>
        /// 自定义布局中的独立隐私政策按钮。
        /// </summary>
        [SerializeField, InspectorName("隐私政策按钮（可选）")]
        private Button m_PrivacyButton;

        /// <summary>
        /// 本次展示的协议配置，关闭时释放。
        /// </summary>
        private AdPrivacyPluginConfig m_Config;

        /// <summary>
        /// 本次显示过程中是否发生禁用或隐藏。
        /// </summary>
        private bool m_Interrupted;

        /// <summary>
        /// 继续按钮是否已在本次展示中被明确点击。
        /// </summary>
        private bool m_Confirmed;
    }
}
