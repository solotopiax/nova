/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  FacebookReportDevice.cs
 * author:    Solotopia
 * created:   2026/12/22
 * descrip:   采集 Facebook 游戏服上报所需的安装资料和授权状态
 ***************************************************************/

using System.Threading;
using Cysharp.Threading.Tasks;
using NovaFramework.Runtime;
using NovaFramework.SDK.Facebook.Runtime;
using UnityEngine;

namespace NovaFramework.SDK.Facebook
{
    /// <summary>
    /// 只读取设备和现有隐私选择，不申请权限、不触发 Facebook 登录。
    /// </summary>
    internal static partial class FacebookReportDevice
    {
        /// <summary>
        /// 等待本轮隐私流程后采集资料，最后读取公共头，调用方还需复核登录会话。
        /// </summary>
        internal static async UniTask<PbNetReportFacebookReq> ReadAsync(string command, bool? gameChoice, CancellationToken ct)
        {
            if (Nova.Network?.ResolveNetCmdRow(command) == null)
            {
                Log.Warning(LogTag.Facebook, "未找到 FacebookReport，请刷新并导出内置网络指令表。");
                return null;
            }

            // 广告插件可选，统一等待接口兼容自管隐私流程和渠道流程。允许请求广告不代表同意跟踪。
            var sdk = Nova.SDK;
            await sdk.WaitForPluginAsync<IAdPlugin>(ct);
            if (sdk.TryGet<IAdPlugin>(out var ads)) await ads.WaitForPrivacyFlowAsync(ct);
            ct.ThrowIfCancellationRequested();

            bool? adChoice = ads != null && ads.IsUserConsentSet() ? ads.HasUserConsent() : (bool?)null;
            bool? choice = ResolveApplicationTracking(gameChoice, adChoice);
            var region = Nova.Native?.ReadDeviceRegionInfo(DeviceRegionFields.LanguageCode |
                DeviceRegionFields.RegionCode | DeviceRegionFields.TimeZoneId);
            var request = new PbNetReportFacebookReq
            {
                VersionCode = Nova.Native?.GetAppBuildNumber().Value ?? string.Empty,
                DeviceModel = SystemInfo.deviceModel ?? string.Empty,
                Locale = FormatLocale(region?.LanguageCode.Value, region?.RegionCode.Value),
                Timezone = region?.TimeZoneId.Value ?? string.Empty,
                ScreenWidth = Screen.width,
                ScreenHeight = Screen.height
            };
#if UNITY_ANDROID && !UNITY_EDITOR
            ReadAndroid(request);
#elif UNITY_IOS && !UNITY_EDITOR
            ReadIos(request);
#endif
            var tracking = Nova.Native == null ? default
                : await Nova.Native.GetAdvertisingTrackingStatus(includeAdvertisingId: choice == true, ct: ct);
            ct.ThrowIfCancellationRequested();
            ApplyTracking(request, tracking, choice);
            request.Head = NetBuilder.BuildHeader();
            return request;
        }

        /// <summary>
        /// 组合设备语言和地区，缺失地区时保留语言，不使用游戏内切换的语言。
        /// </summary>
        internal static string FormatLocale(string language, string region)
        {
            if (string.IsNullOrEmpty(language)) return string.Empty;
            return string.IsNullOrEmpty(region) ? language : language + "_" + region;
        }

        /// <summary>
        /// 游戏或广告渠道明确拒绝时关闭跟踪，两方都没有选择时保持未知。
        /// </summary>
        internal static bool? ResolveApplicationTracking(bool? gameChoice, bool? adChoice) =>
            gameChoice == false || adChoice == false ? false : gameChoice ?? adChoice;

        /// <summary>
        /// 系统授权必传，未确认时按未开启处理。应用未选择时省略，任何一项未开启都清空广告标识。
        /// </summary>
        internal static void ApplyTracking(PbNetReportFacebookReq request, AdvertisingTrackingInfo tracking, bool? application)
        {
            request.AdvertiserTrackingEnabled = tracking.Status == AdvertisingTrackingStatus.Authorized;
            if (application.HasValue) request.ApplicationTrackingEnabled = application.Value;
            else request.ClearApplicationTrackingEnabled();
            request.Madid = request.AdvertiserTrackingEnabled && application == true ? tracking.AdvertisingId : string.Empty;
        }
    }
}
