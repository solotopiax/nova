/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  FacebookReportDevice.Android.cs
 * author:    Solotopia
 * created:   2026/12/22
 * descrip:   读取 Android 系统版本与 Meta 匿名安装标识
 ***************************************************************/

#if UNITY_ANDROID && !UNITY_EDITOR
using NovaFramework.Runtime;
using NovaFramework.SDK.Facebook.Runtime;
using UnityEngine;

namespace NovaFramework.SDK.Facebook
{
    internal static partial class FacebookReportDevice
    {
        /// <summary>
        /// 读取 Android 系统版本，调用 Meta SDK 的原生方法取得当前匿名安装标识。
        /// </summary>
        private static void ReadAndroid(PbNetReportFacebookReq request)
        {
            using var unity = new AndroidJavaClass("com.unity3d.player.UnityPlayer");
            using var activity = unity.GetStatic<AndroidJavaObject>("currentActivity");
            using var context = activity.Call<AndroidJavaObject>("getApplicationContext");
            using var os = new AndroidJavaClass("android.os.Build$VERSION");
            request.OsVersion = os.GetStatic<string>("RELEASE") ?? string.Empty;

            try
            {
                using var logger = new AndroidJavaClass("com.facebook.appevents.AppEventsLogger");
                request.AnonId = logger.CallStatic<string>("getAnonymousAppDeviceGUID", context) ?? string.Empty;
            }
            catch (AndroidJavaException)
            {
                Log.Warning(LogTag.Facebook, "未取得 Facebook 匿名安装标识。");
            }
        }
    }
}
#endif
