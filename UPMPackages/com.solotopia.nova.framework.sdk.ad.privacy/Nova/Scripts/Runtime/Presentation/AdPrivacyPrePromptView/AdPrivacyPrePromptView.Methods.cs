/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  AdPrivacyPrePromptView.Methods.cs
 * author:    Solotopia
 * created:   2026/12/14
 * descrip:   处理预弹框链接、可见回执及明确关闭
 ***************************************************************/

using System;
using System.Threading;
using Cysharp.Threading.Tasks;
using UnityEngine;

namespace NovaFramework.SDK.AdPrivacy.Runtime
{
    /// <summary>
    /// 为单次页面打开绑定交互，结束时恢复预制体原始状态。
    /// </summary>
    public sealed partial class AdPrivacyPrePromptView
    {
        /// <summary>
        /// 将系统安全区换算为 Canvas 中的中心锚点和最大缩放比例。留出边距，避免标题或按钮被裁切。
        /// </summary>
        /// <param name="screen">当前屏幕像素尺寸。</param>
        /// <param name="safeArea">系统报告的安全区域，原点在左下。</param>
        /// <param name="canvasSize">独立 Canvas 缩放后的逻辑尺寸。</param>
        /// <param name="panelSize">内置内容区的原始逻辑尺寸。</param>
        /// <returns>内容中心锚点与等比缩放系数。</returns>
        internal static (Vector2 anchor, float scale) CalculateLayout(Vector2 screen, Rect safeArea, Vector2 canvasSize, Vector2 panelSize)
        {
            if (screen.x <= 0f || screen.y <= 0f || canvasSize.x <= 0f || canvasSize.y <= 0f ||
                panelSize.x <= 0f || panelSize.y <= 0f) return (Vector2.one * 0.5f, 1f);
            if (safeArea.width <= 0f || safeArea.height <= 0f) safeArea = new Rect(Vector2.zero, screen);
            // 锚点用屏幕比例表达，独立 Canvas 覆盖整屏，无需重复换算父节点缩放。
            Vector2 center = safeArea.center / screen;
            // 两侧各预留 16 个逻辑单位，只在空间不足时缩小。
            Vector2 available = safeArea.size / screen * canvasSize;
            // 面板中标题与按钮一起等比缩放。
            float scale = Mathf.Min(available.x / (panelSize.x + 32f), available.y / (panelSize.y + 32f));
            return (center, Mathf.Min(1f, scale));
        }

        /// <summary>
        /// 仅调整独立面板的内容区，按变化写回，避免每帧重新标记布局。
        /// </summary>
        private void FitDefaultPanel()
        {
            if (m_DefaultContentRoot == null || transform is not RectTransform canvas) return;
            // 使用当前帧 Canvas 实际尺寸，兼容窗口变化与旋转后缩放器的重算。
            var layout = CalculateLayout(new Vector2(Screen.width, Screen.height), Screen.safeArea, canvas.rect.size, m_DefaultContentRoot.rect.size);
            if (m_DefaultContentRoot.anchorMin != layout.anchor) m_DefaultContentRoot.anchorMin = layout.anchor;
            if (m_DefaultContentRoot.anchorMax != layout.anchor) m_DefaultContentRoot.anchorMax = layout.anchor;
            if (!Mathf.Approximately(m_DefaultContentRoot.localScale.x, layout.scale))
                m_DefaultContentRoot.localScale = new Vector3(layout.scale, layout.scale, 1f);
        }

        /// <summary>
        /// 在资源加载、配置和构建时共用同一套根节点与按钮检查，不要求预制体实例已进入场景。
        /// </summary>
        /// <returns>无法显示或交互的具体原因，空值表示绑定有效。</returns>
        internal string GetSetupError()
        {
            if (!enabled || !gameObject.activeSelf) return "请启用预弹框根节点和 AdPrivacyPrePromptView。";
            if (!TryGetComponent<Canvas>(out var root) || !root.enabled || root.renderMode != RenderMode.ScreenSpaceOverlay)
                return "请在根节点启用 Screen Space - Overlay 模式的 Canvas。";
            if (!TryGetComponent<UnityEngine.UI.GraphicRaycaster>(out var raycaster) || !raycaster.enabled)
                return "请在根节点添加并启用 GraphicRaycaster。";
            if (m_ContinueButton == null || !m_ContinueButton.transform.IsChildOf(transform) || !m_ContinueButton.enabled)
                return "请绑定预弹框内已启用的继续按钮。";
            if (m_ContinueButton == m_TermsButton || m_ContinueButton == m_PrivacyButton ||
                (m_TermsButton != null && m_TermsButton == m_PrivacyButton))
                return "继续、用户协议和隐私政策必须使用不同的按钮。";
            // 资源本身不在场景中，逐级检查主动隐藏的节点。
            for (var node = m_ContinueButton.transform; node != transform; node = node.parent)
                if (!node.gameObject.activeSelf) return "请启用继续按钮及其上级节点。";
            return null;
        }

        /// <summary>
        /// 等待首帧显示和继续按钮点击。页面的销毁、旁路关闭和取消均不代表确认。
        /// </summary>
        /// <param name="config">当前启用的广告隐私配置。</param>
        /// <param name="shown">首帧可见后记录展示的回调。</param>
        /// <param name="ct">当前展示的取消令牌。</param>
        /// <returns>继续按钮生效且本次视图仍有效时完成。</returns>
        internal async UniTask WaitForContinueAsync(AdPrivacyPluginConfig config, Action shown, CancellationToken ct)
        {
            ct.ThrowIfCancellationRequested();
            // 直接使用实例的测试和运行时入口也需验证最终绑定。
            string error = GetSetupError();
            if (error != null) throw new InvalidOperationException(error);
            // 保留业务原文，关闭时撤销本轮插入的协议链接。
            var originalText = m_Content != null ? m_Content.text : null;
            // 保留用户协议按钮原有交互设置。
            bool termsEnabled = m_TermsButton != null && m_TermsButton.interactable;
            // 保留隐私政策按钮原有交互设置。
            bool privacyEnabled = m_PrivacyButton != null && m_PrivacyButton.interactable;
            // 离开页面时恢复继续按钮原有交互设置。
            bool continueEnabled = m_ContinueButton.interactable;
            m_Config = config;
            m_Interrupted = false;
            m_Confirmed = false;
            try
            {
                FitDefaultPanel();
                m_ContinueButton.interactable = false;
                if (m_Content != null)
                {
                    // 隐私政策链接在已经处理过的用户协议正文上追加。
                    string terms = Link(originalText, "《用户协议》", "terms", config.TermsOfServiceUrl);
                    m_Content.text = Link(terms, "《隐私政策》", "privacy", config.PrivacyPolicyUrl);
                }
                if (m_TermsButton != null)
                {
                    m_TermsButton.interactable = !string.IsNullOrEmpty(config.TermsOfServiceUrl);
                    m_TermsButton.onClick.AddListener(OpenTerms);
                }
                if (m_PrivacyButton != null)
                {
                    m_PrivacyButton.interactable = !string.IsNullOrEmpty(config.PrivacyPolicyUrl);
                    m_PrivacyButton.onClick.AddListener(OpenPrivacy);
                }

                await UniTask.NextFrame(PlayerLoopTiming.LastPostLateUpdate, ct, cancelImmediately: true);
                ct.ThrowIfCancellationRequested();
                if (!IsDisplayed()) throw new InvalidOperationException("预弹框或继续按钮未能显示。");
                m_ContinueButton.interactable = true;
                if (!m_ContinueButton.IsInteractable()) throw new InvalidOperationException("预弹框的继续按钮无法交互。");
                m_ContinueButton.Select();
                m_ContinueButton.onClick.AddListener(Confirm);
                shown();

                // 让同一点击上的其他监听器先执行，外部关闭后不再确认本次展示。
                await UniTask.WaitUntil(() => m_Confirmed || !IsDisplayed(), cancellationToken: ct, cancelImmediately: true);
                ct.ThrowIfCancellationRequested();
                if (!m_Confirmed || !IsDisplayed()) throw new OperationCanceledException("预弹框在确认前被关闭。");
            }
            finally
            {
                await UniTask.SwitchToMainThread();
                if (m_ContinueButton != null)
                {
                    m_ContinueButton.onClick.RemoveListener(Confirm);
                    m_ContinueButton.interactable = continueEnabled;
                }
                if (m_TermsButton != null)
                {
                    m_TermsButton.onClick.RemoveListener(OpenTerms);
                    m_TermsButton.interactable = termsEnabled;
                }
                if (m_PrivacyButton != null)
                {
                    m_PrivacyButton.onClick.RemoveListener(OpenPrivacy);
                    m_PrivacyButton.interactable = privacyEnabled;
                }
                if (m_Content != null) m_Content.text = originalText;
                m_Config = null;
            }
        }

        /// <summary>
        /// 检查本次页面、按钮和所在画布是否仍在显示。
        /// </summary>
        /// <returns>当前面板可见且没有被旁路关闭时返回真。</returns>
        private bool IsDisplayed()
        {
            if (this == null || !isActiveAndEnabled || m_Interrupted || m_ContinueButton == null ||
                !m_ContinueButton.isActiveAndEnabled) return false;
            // 使用按钮的目标图形判断透明遮挡和隐藏状态。
            var graphic = m_ContinueButton.targetGraphic;
            // 检查按钮所在画布以及最外层画布是否同时可见。
            var canvas = graphic != null ? graphic.canvas : m_ContinueButton.GetComponentInParent<Canvas>();
            return canvas != null && canvas.isActiveAndEnabled && canvas.rootCanvas.isActiveAndEnabled &&
                (graphic == null || (graphic.isActiveAndEnabled && graphic.canvasRenderer.GetInheritedAlpha() > 0f));
        }

        /// <summary>
        /// 只接收当前可交互按钮发出的确认。
        /// </summary>
        private void Confirm()
        {
            if (m_ContinueButton.IsInteractable()) m_Confirmed = true;
        }

        /// <summary>
        /// 打开配置中经过校验的用户协议，保留当前面板。
        /// </summary>
        private void OpenTerms()
        {
            // 仅使用本次配置中校验通过的用户协议网址。
            string url = m_Config?.TermsOfServiceUrl;
            if (!string.IsNullOrEmpty(url)) Application.OpenURL(url);
        }

        /// <summary>
        /// 打开配置中经过校验的隐私政策，保留当前面板。
        /// </summary>
        private void OpenPrivacy()
        {
            // 仅使用本次配置中校验通过的隐私政策网址。
            string url = m_Config?.PrivacyPolicyUrl;
            if (!string.IsNullOrEmpty(url)) Application.OpenURL(url);
        }

        /// <summary>
        /// 对可访问的中文协议名称添加链接，保留项目自行设置的富文本标记。
        /// </summary>
        /// <param name="text">协议正文原文。</param>
        /// <param name="title">需要转换的协议名称。</param>
        /// <param name="id">对应的协议标记。</param>
        /// <param name="url">已校验的配置地址。</param>
        /// <returns>本次显示的正文。</returns>
        private static string Link(string text, string title, string id, string url)
            => string.IsNullOrEmpty(url) || string.IsNullOrEmpty(text) || text.Contains($"<link=\"{id}\">")
                ? text : text.Replace(title, $"<link=\"{id}\"><color=#93C5FD><u>{title}</u></color></link>");
    }
}
