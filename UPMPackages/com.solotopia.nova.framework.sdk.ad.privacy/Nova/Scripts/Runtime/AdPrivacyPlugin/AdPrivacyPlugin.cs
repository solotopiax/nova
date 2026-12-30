/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  AdPrivacyPlugin.cs
 * author:    Solotopia
 * created:   2026/12/11
 * descrip:   移动广告隐私流程的公共接口和生命周期入口
 ***************************************************************/

using System.Threading;
using Cysharp.Threading.Tasks;
using NovaFramework.Runtime;
using UnityEngine.Scripting;

namespace NovaFramework.SDK.AdPrivacy.Runtime
{
    /// <summary>
    /// 编排一个 Nova SDK 生命周期内的 UMP、业务预弹框和 iOS 跟踪授权。
    /// </summary>
    [SDKPluginConfigType(typeof(AdPrivacyPluginConfig))]
    [Preserve]
    public sealed partial class AdPrivacyPlugin : SDKPluginBase, IAdPrivacyFlow, ISDKFocusListener
    {
        /// <summary>
        /// 准备平台并立即发起本轮 UMP 更新，预弹和系统授权不阻塞其他插件初始化。
        /// </summary>
        /// <param name="config">SDK 管理器按当前平台和渠道注入的广告隐私配置。</param>
        /// <param name="ct">本次 SDK 初始化的取消令牌。</param>
        /// <returns>完成平台选择与流程调度后返回的任务。</returns>
        protected override UniTask OnInitializeAsync(ISDKPluginConfig config, CancellationToken ct)
        {
            ct.ThrowIfCancellationRequested();
            if (m_Disposed) throw new System.ObjectDisposedException(nameof(AdPrivacyPlugin));
            if (m_Presenter != null) return UniTask.CompletedTask;
            m_Config = (AdPrivacyPluginConfig)config;
#if UNITY_ANDROID && !UNITY_EDITOR
            m_Platform = new AndroidAdPrivacyPlatform(m_Config);
#elif UNITY_IOS && !UNITY_EDITOR
            m_Platform = new IosAdPrivacyPlatform(m_Config);
#endif
            // 启动页可能在授权中途切换。展示和取消由插件负责，业务无需登记首页。
            var prompt = new AdPrivacyPrompt(m_Config);
            m_Presenter = prompt.ShowAsync;
            if (m_Platform != null)
                RunStartupAsync(m_Lifetime.Token).Forget();
            else
            {
                m_FirstFlow.TrySetResult();
#if UNITY_EDITOR
                if (m_Config.ShowPrePrompt) prompt.PreviewOnceAsync(m_Lifetime.Token).Forget();
#endif
            }
            return UniTask.CompletedTask;
        }

        /// <summary>
        /// 释放平台适配器，取消本插件的等待并尝试写回展示记录。
        /// </summary>
        /// <param name="ct">SDK 管理器传入的释放令牌。插件通过自身生命周期令牌结束在途任务。</param>
        /// <returns>清理当前插件状态后完成的任务。</returns>
        protected override UniTask OnDisposeAsync(CancellationToken ct)
        {
            if (m_Disposed) return UniTask.CompletedTask;

            m_Disposed = true;
            SetPrivacyOptionsRequirement(null);
            SetAdPermission(false);
            m_Lifetime.Cancel();
            m_FirstFlow.TrySetResult();
            m_AdPermission.TrySetCanceled(m_Lifetime.Token);
            m_Platform?.Dispose();
            m_Record.Flush();
            AdRequestEligibilityChanged = null;
            m_Lifetime.Dispose();
            return UniTask.CompletedTask;
        }

        /// <summary>
        /// 等待首轮隐私流程结束，包括无需展示和流程失败的情形。
        /// </summary>
        /// <param name="cancellationToken">调用方等待的取消令牌。</param>
        /// <returns>首轮流程结束时完成的任务。</returns>
        public UniTask WaitForFlowAsync(CancellationToken cancellationToken = default)
            => m_FirstFlow.Task.AttachExternalCancellation(cancellationToken);

        /// <summary>
        /// 等待广告请求获得许可。
        /// </summary>
        /// <param name="cancellationToken">调用方等待的取消令牌。</param>
        /// <returns>当前已有许可或随后首次获得许可时完成的任务。</returns>
        public UniTask WaitForAdRequestsAsync(CancellationToken cancellationToken = default)
            => m_AdPermission.Task.AttachExternalCancellation(cancellationToken);

        /// <summary>
        /// 在应用前台打开 UMP 要求提供的隐私设置页，同一时间只处理一个界面。
        /// </summary>
        /// <param name="cancellationToken">调用方的取消令牌，已打开的原生界面由插件继续收尾。</param>
        /// <returns>官方表单正常关闭时返回 true。</returns>
        public async UniTask<bool> ShowPrivacyOptionsAsync(CancellationToken cancellationToken = default)
        {
            await UniTask.SwitchToMainThread(cancellationToken);
            cancellationToken.ThrowIfCancellationRequested();
            // 预弹框异常仍阻止广告放行，用户主动管理隐私的入口独立于该限制。
            if (m_Disposed || m_Running || m_OptionsOpen || !RequiresPrivacyOptions || !m_Platform.IsFocused)
                return false;

            m_OptionsOpen = true;
            return await ShowPrivacyOptionsCoreAsync(m_Lifetime.Token).AttachExternalCancellation(cancellationToken);
        }

        /// <summary>
        /// 恢复前台时补写展示记录。已放行广告后只补一次未决定的 ATT，不重跑启动流程。
        /// </summary>
        /// <param name="hasFocus">当前应用是否获得焦点。</param>
        public void OnFocus(bool hasFocus)
        {
            if (!hasFocus || m_Disposed || m_Platform == null) return;
            m_Record.Flush();
            if (m_Running || m_OptionsOpen) return;
            if (m_RetryTrackingOnFocus && CanRequestAds && m_Platform is ITrackingAuthorizationPlatform tracking)
            {
                // 先消耗机会，避免系统界面引起的焦点变化再次触发请求。
                m_RetryTrackingOnFocus = false;
                RetryTrackingAsync(tracking, m_Lifetime.Token).Forget();
                return;
            }

            if (!m_MayRetryOnFocus || m_Retried) return;
            m_Retried = true;
            RunStartupAsync(m_Lifetime.Token).Forget();
        }
    }
}
