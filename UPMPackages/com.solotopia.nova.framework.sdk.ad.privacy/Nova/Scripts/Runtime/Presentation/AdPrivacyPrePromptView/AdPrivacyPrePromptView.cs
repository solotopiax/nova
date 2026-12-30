/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  AdPrivacyPrePromptView.cs
 * author:    Solotopia
 * created:   2026/12/14
 * descrip:   内置和项目自定义预弹框共用的交互组件
 ***************************************************************/

using TMPro;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.Scripting;

namespace NovaFramework.SDK.AdPrivacy.Runtime
{
    /// <summary>
    /// 在预弹框根节点绑定继续按钮及可选协议入口。具体展示、关闭和授权由插件接管。
    /// </summary>
    [Preserve]
    [DisallowMultipleComponent]
    public sealed partial class AdPrivacyPrePromptView : MonoBehaviour, IPointerClickHandler, IPointerDownHandler
    {
        /// <summary>
        /// 处理协议正文中的两种链接，链接标记只决定协议类型，网址始终取自当前配置。
        /// </summary>
        /// <param name="eventData">玩家点击正文时的指针和相机信息。</param>
        void IPointerClickHandler.OnPointerClick(PointerEventData eventData)
        {
            if (m_Config == null || m_Content == null || eventData.dragging ||
                eventData.button != PointerEventData.InputButton.Left) return;
            // 使用事件相机定位玩家实际点击的协议链接。
            int index = TMP_TextUtilities.FindIntersectingLink(m_Content, eventData.position, eventData.pressEventCamera);
            if (index < 0) return;
            switch (m_Content.textInfo.linkInfo[index].GetLinkID())
            {
                case "terms": OpenTerms(); break;
                case "privacy": OpenPrivacy(); break;
            }
        }

        /// <summary>
        /// 点击预弹框的空白区后将键盘焦点保留在继续按钮。
        /// </summary>
        /// <param name="eventData">本次按下的指针事件。</param>
        void IPointerDownHandler.OnPointerDown(PointerEventData eventData)
        {
            if (m_Config != null && m_ContinueButton != null) m_ContinueButton.Select();
        }

        /// <summary>
        /// 展示独立预弹框时响应横竖屏切换及系统安全区变化。
        /// </summary>
        private void LateUpdate()
        {
            if (m_Config != null) FitDefaultPanel();
        }

        /// <summary>
        /// 记录旁路隐藏，防止同帧重新启用旧界面被当作正常关闭。
        /// </summary>
        private void OnDisable() => m_Interrupted = true;
    }
}
