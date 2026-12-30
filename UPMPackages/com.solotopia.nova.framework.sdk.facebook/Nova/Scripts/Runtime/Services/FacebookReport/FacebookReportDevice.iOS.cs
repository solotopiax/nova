/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  FacebookReportDevice.iOS.cs
 * author:    Solotopia
 * created:   2026/12/22
 * descrip:   读取 iOS 系统版本与 Meta 匿名安装标识
 ***************************************************************/

#if UNITY_IOS && !UNITY_EDITOR
using System.Runtime.InteropServices;
using NovaFramework.SDK.Facebook.Runtime;
using UnityEngine.iOS;

namespace NovaFramework.SDK.Facebook
{
    internal static partial class FacebookReportDevice
    {
        /// <summary>
        /// 读取 Facebook SDK 当前安装的匿名标识，原生返回独立 UTF-8 副本。
        /// </summary>
        [DllImport("__Internal")]
        private static extern string NovaFacebookReportAnonymousId();

        /// <summary>
        /// 获取 Meta SDK 已生成的匿名安装标识和当前 iOS 版本。
        /// </summary>
        private static void ReadIos(PbNetReportFacebookReq request)
        {
            request.AnonId = NovaFacebookReportAnonymousId() ?? string.Empty;
            request.OsVersion = Device.systemVersion ?? string.Empty;
        }
    }
}
#endif
