/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  IAdPrivacyFlow.cs
 * author:    Solotopia
 * created:   2026/12/11
 * descrip:   广告隐私配置标记、启动等待与设置页入口
 ***************************************************************/

using System;
using System.Threading;
using Cysharp.Threading.Tasks;

namespace NovaFramework.Runtime
{
    /// <summary>
    /// 标记正式导出中已启用的自管广告隐私配置。
    /// </summary>
    public interface IAdPrivacyPluginConfig : ISDKPluginConfig
    {
    }

    /// <summary>
    /// 提供当前广告隐私配置中的协议网址，供业务预弹框展示项目自己的协议。
    /// </summary>
    public interface IAdPrivacyPolicyLinksConfig : IAdPrivacyPluginConfig
    {
        /// <summary>
        /// 用户协议的 HTTP 或 HTTPS 网址，未配置有效网址时返回空字符串。
        /// </summary>
        string TermsOfServiceUrl { get; }

        /// <summary>
        /// 隐私政策的 HTTP 或 HTTPS 网址，未配置有效网址时返回空字符串。
        /// </summary>
        string PrivacyPolicyUrl { get; }
    }

    /// <summary>
    /// 共享移动广告隐私流程，可通过 Nova.SDK 获取用于启动等待和设置页交互。
    /// </summary>
    public interface IAdPrivacyFlow : ISDKPlugin
    {
        /// <summary>
        /// Nova 当前是否允许启动、加载或展示广告。由本轮隐私流程完成状态和会话保护共同决定。
        /// </summary>
        bool CanRequestAds { get; }

        /// <summary>
        /// 官方 CMP 是否要求设置页提供隐私选项入口。
        /// </summary>
        bool RequiresPrivacyOptions { get; }

        /// <summary>
        /// 在 Unity 主线程发布广告许可变化。
        /// </summary>
        event Action<bool> AdRequestEligibilityChanged;

        /// <summary>
        /// 等待首轮隐私流程结算，包括失败或无需显示的情形。
        /// </summary>
        /// <param name="cancellationToken">只取消本次等待。</param>
        UniTask WaitForFlowAsync(CancellationToken cancellationToken = default);

        /// <summary>
        /// 等待首次有效的广告许可，调用方负责限制本次等待的生命周期。
        /// </summary>
        /// <param name="cancellationToken">只取消本次等待。</param>
        UniTask WaitForAdRequestsAsync(CancellationToken cancellationToken = default);

        /// <summary>
        /// 展示官方隐私选项。返回 true 表示本次表单正常关闭。
        /// </summary>
        /// <param name="cancellationToken">只取消调用方等待，已打开的原生表单继续由插件收尾。</param>
        UniTask<bool> ShowPrivacyOptionsAsync(CancellationToken cancellationToken = default);
    }
}
