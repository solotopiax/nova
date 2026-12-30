/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  INativeAppInfo.cs
 * author:    Solotopia
 * created:   2026/12/22
 * descrip:   可选的构建版本与系统广告追踪状态查询
 ***************************************************************/

using System.Threading;
using Cysharp.Threading.Tasks;

namespace NovaFramework.Runtime
{
    /// <summary>
    /// 可选的本机应用信息查询。旧版自定义 Native 管理器可继续使用原有接口。
    /// </summary>
    public interface INativeAppInfo
    {
        /// <summary>
        /// 读取已安装应用的构建版本号，保留平台原始格式。
        /// </summary>
        NativeReadResult<string> GetAppBuildNumber();

        /// <summary>
        /// 仅查询已有系统状态，不发起授权，不弹出 ATT 窗口。
        /// </summary>
        /// <param name="includeAdvertisingId">仅在应用已获用户明确许可时传 true。默认只查状态。</param>
        /// <param name="ct">取消本次查询的等待。</param>
        UniTask<AdvertisingTrackingInfo> GetAdvertisingTrackingStatus(bool includeAdvertisingId = false,
            CancellationToken ct = default);
    }
}
