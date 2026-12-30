/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  NativeManager.AppInfo.cs
 * author:    Solotopia
 * created:   2026/12/22
 * descrip:   按需读取当前构建版本和系统广告追踪状态
 ***************************************************************/

using System;
using System.Threading;
using Cysharp.Threading.Tasks;
#if UNITY_ANDROID && !UNITY_EDITOR
using System.Globalization;
using UnityEngine;
#elif UNITY_IOS && !UNITY_EDITOR
using System.Runtime.InteropServices;
using UnityEngine.iOS;
#endif

namespace NovaFramework.Runtime
{
    internal sealed partial class NativeManager : INativeAppInfo
    {
#if UNITY_ANDROID && !UNITY_EDITOR
        private CancellationTokenSource m_TrackingLifetime;
#elif UNITY_IOS && !UNITY_EDITOR
        /// <summary>
        /// 获取主应用的构建版本字符串，返回的独立副本由 IL2CPP 释放。
        /// </summary>
        [DllImport("__Internal", CallingConvention = CallingConvention.Cdecl)]
        private static extern string NovaNative_GetAppBuildNumber();

        /// <summary>
        /// 获取 ATT 当前状态的原始枚举值，不触发权限请求。
        /// </summary>
        [DllImport("__Internal", CallingConvention = CallingConvention.Cdecl)]
        private static extern int NovaNative_GetAdvertisingTrackingStatus();
#endif

        /// <summary>
        /// 从已安装的应用读取构建版本。读取失败时不以显示版本代替。
        /// </summary>
        public NativeReadResult<string> GetAppBuildNumber()
        {
            EnsureInitialized();
#if (UNITY_ANDROID || UNITY_IOS) && !UNITY_EDITOR
            try
            {
#if UNITY_ANDROID
                using var activity = GetCurrentActivity();
                using var packages = activity.Call<AndroidJavaObject>("getPackageManager");
                using var info = packages.Call<AndroidJavaObject>("getPackageInfo", Application.identifier, 0);
                using var os = new AndroidJavaClass("android.os.Build$VERSION");
                long code = os.GetStatic<int>("SDK_INT") >= 28
                    ? info.Call<long>("getLongVersionCode") : info.Get<int>("versionCode");
                string number = code.ToString(CultureInfo.InvariantCulture);
#else
                string number = NovaNative_GetAppBuildNumber();
#endif
                if (!string.IsNullOrEmpty(number)) return NativeReadResult<string>.FromValue(number);
            }
            catch (Exception e)
            {
                Log.Warning(LogTag.Base, "应用构建版本读取失败（{0}）。", e.GetType().Name);
            }
            return new NativeReadResult<string>(NativeReadStatus.Unavailable);
#else
            return new NativeReadResult<string>(NativeReadStatus.Unsupported);
#endif
        }

        /// <summary>
        /// 查询当前授权。仅在系统允许且调用方明确需要时，同一次查询附带广告标识。
        /// </summary>
        /// <param name="includeAdvertisingId">应用已取得用户明确许可时才允许传 true。</param>
        /// <param name="ct">取消本次等待，不影响其他调用方。</param>
        public UniTask<AdvertisingTrackingInfo> GetAdvertisingTrackingStatus(bool includeAdvertisingId = false,
            CancellationToken ct = default)
        {
            EnsureInitialized();
            ct.ThrowIfCancellationRequested();
#if UNITY_ANDROID && !UNITY_EDITOR
            m_TrackingLifetime ??= new CancellationTokenSource();
            return ReadAndroidTrackingAsync(includeAdvertisingId, m_TrackingLifetime.Token, ct);
#elif UNITY_IOS && !UNITY_EDITOR
            var status = AdvertisingTrackingStatus.Unavailable;
            string id = null;
            try
            {
                status = MapTrackingAuthorization(NovaNative_GetAdvertisingTrackingStatus());
                if (includeAdvertisingId && status == AdvertisingTrackingStatus.Authorized)
                    id = Device.advertisingIdentifier;
            }
            catch (Exception e)
            {
                Log.Warning(LogTag.Base, "iOS 广告追踪信息读取失败（{0}）。", e.GetType().Name);
            }
            return UniTask.FromResult(new AdvertisingTrackingInfo(status, id));
#else
            return UniTask.FromResult(new AdvertisingTrackingInfo(AdvertisingTrackingStatus.Unsupported));
#endif
        }

        /// <summary>
        /// 映射 ATTrackingManager.AuthorizationStatus。仅明确的 authorized 允许读取标识。
        /// </summary>
        internal static AdvertisingTrackingStatus MapTrackingAuthorization(int value) => value switch
        {
            -1 => AdvertisingTrackingStatus.Unsupported,
            0 => AdvertisingTrackingStatus.NotDetermined,
            1 => AdvertisingTrackingStatus.Restricted,
            2 => AdvertisingTrackingStatus.Denied,
            3 => AdvertisingTrackingStatus.Authorized,
            _ => AdvertisingTrackingStatus.Unavailable
        };

        /// <summary>
        /// 关闭或重新初始化时取消旧生命周期中的所有等待，迟到的系统返回值不再交付。
        /// </summary>
        private void CancelTrackingQueries()
        {
#if UNITY_ANDROID && !UNITY_EDITOR
            var previous = m_TrackingLifetime;
            m_TrackingLifetime = null;
            previous?.Cancel();
            previous?.Dispose();
#endif
        }

#if UNITY_ANDROID && !UNITY_EDITOR
        /// <summary>
        /// Google Play 服务禁止在主线程查询。取消时立即停止等待，工作线程自行释放 JNI 对象。
        /// </summary>
        private static async UniTask<AdvertisingTrackingInfo> ReadAndroidTrackingAsync(bool includeAdvertisingId,
            CancellationToken lifetime, CancellationToken ct)
        {
            using var linked = CancellationTokenSource.CreateLinkedTokenSource(lifetime, ct);
            var token = linked.Token;
            return await UniTask.RunOnThreadPool(() => ReadGoogleTracking(includeAdvertisingId, token),
                cancellationToken: token).AttachExternalCancellation(token);
        }

        /// <summary>
        /// 在工作线程读取限制广告追踪开关，缺少 Google 库或服务时返回不可用。
        /// </summary>
        private static AdvertisingTrackingInfo ReadGoogleTracking(bool includeAdvertisingId, CancellationToken ct)
        {
            if (AndroidJNI.AttachCurrentThread() != 0) return default;
            var status = AdvertisingTrackingStatus.Unavailable;
            try
            {
                ct.ThrowIfCancellationRequested();
                using var activity = GetCurrentActivity();
                using var context = activity.Call<AndroidJavaObject>("getApplicationContext");
                using var client = new AndroidJavaClass("com.google.android.gms.ads.identifier.AdvertisingIdClient");
                using var info = client.CallStatic<AndroidJavaObject>("getAdvertisingIdInfo", context);
                ct.ThrowIfCancellationRequested();
                if (info == null) return default;
                status = info.Call<bool>("isLimitAdTrackingEnabled")
                    ? AdvertisingTrackingStatus.Denied : AdvertisingTrackingStatus.Authorized;
                string id = includeAdvertisingId && status == AdvertisingTrackingStatus.Authorized
                    ? info.Call<string>("getId") : null;
                return new AdvertisingTrackingInfo(status, id);
            }
            catch (AndroidJavaException)
            {
                return new AdvertisingTrackingInfo(status);
            }
            finally
            {
                AndroidJNI.DetachCurrentThread();
            }
        }
#endif
    }
}
