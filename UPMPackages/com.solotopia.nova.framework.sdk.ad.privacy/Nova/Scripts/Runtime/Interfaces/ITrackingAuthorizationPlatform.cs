/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  ITrackingAuthorizationPlatform.cs
 * author:    Solotopia
 * created:   2026/12/17
 * descrip:   系统跟踪授权的原生平台契约
 ***************************************************************/

using System.Threading;
using Cysharp.Threading.Tasks;

namespace NovaFramework.SDK.AdPrivacy.Runtime
{
    /// <summary>
    /// 支持系统 ATT 的平台报告本次尝试结果，未决定也不触发新一轮 UMP。
    /// </summary>
    internal interface ITrackingAuthorizationPlatform
    {
        /// <summary>
        /// 目标系统允许本次尝试请求 ATT 时调用官方入口。
        /// </summary>
        /// <param name="cancellationToken">用于取消本次托管等待的令牌。</param>
        /// <returns>系统已决定跟踪权限或系统版本无需 ATT 时为 true，仍未决定时为 false。</returns>
        UniTask<bool> RequestTrackingIfUndeterminedAsync(CancellationToken cancellationToken);
    }
}
