/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  AdPrivacy.cs
 * author:    Solotopia
 * created:   2026/12/11
 * descrip:   提供广告隐私选项及入口状态通知
 ***************************************************************/

using System;
using System.Threading;
using Cysharp.Threading.Tasks;
using NovaFramework.Runtime;
using UnityEngine;

namespace NovaFramework.SDK.AdPrivacy.Runtime
{
    /// <summary>
    /// 插件会自动处理启动授权。业务页面通过此入口响应玩家对隐私选项的操作。
    /// </summary>
    public static class AdPrivacy
    {
        /// <summary>
        /// 主线程查询当前是否需要显示隐私选项按钮。插件未就绪或 UMP 尚未确定时返回 false。
        /// </summary>
        public static bool RequiresPrivacyOptions =>
            Nova.SDK != null && Nova.SDK.TryGet<AdPrivacyPlugin>(out var plugin) && plugin.RequiresPrivacyOptions;

        /// <summary>
        /// UMP 更新、前台重试或用户改选后，入口可见性变化时在主线程通知当前页面。
        /// </summary>
        public static event Action<bool> PrivacyOptionsRequirementChanged;

        /// <summary>
        /// 仅在用户主动点击时打开 UMP 隐私选项。具体显示哪种法规页面由 Google 决定。
        /// </summary>
        /// <param name="cancellationToken">仅取消当前页面的等待，不中断已经打开的原生表单。</param>
        /// <returns>表单正常关闭时返回 true，未就绪、无需入口、重复点击或展示失败时返回 false。</returns>
        public static async UniTask<bool> ShowPrivacyOptionsAsync(CancellationToken cancellationToken = default)
        {
            await UniTask.SwitchToMainThread(cancellationToken);
            cancellationToken.ThrowIfCancellationRequested();
            if (Nova.SDK == null || !Nova.SDK.TryGet<AdPrivacyPlugin>(out var plugin)) return false;
            return await plugin.ShowPrivacyOptionsAsync(cancellationToken);
        }

        /// <summary>
        /// 逐个通知已注册的页面，页面回调异常不能打断授权流程或广告许可结算。
        /// </summary>
        /// <param name="required">当前是否需要展示入口。</param>
        internal static void NotifyPrivacyOptionsRequirement(bool required)
        {
            if (PrivacyOptionsRequirementChanged == null) return;
            foreach (Action<bool> listener in PrivacyOptionsRequirementChanged.GetInvocationList())
            {
                try { listener(required); }
                catch (Exception ex) { Log.Warning(LogTag.AD, $"隐私选项入口刷新异常：{ex.GetType().Name}。"); }
            }
        }

        /// <summary>
        /// 兼容禁用 Domain Reload 的编辑器运行方式。
        /// </summary>
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        private static void ResetListeners() => PrivacyOptionsRequirementChanged = null;
    }
}
