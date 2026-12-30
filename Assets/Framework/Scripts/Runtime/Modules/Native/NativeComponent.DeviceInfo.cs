/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  NativeComponent.DeviceInfo.cs
 * author:    taoye
 * created:   2026/11/30
 * descrip:   读取应用构建版本、广告追踪状态、本机地区与指定外部应用状态
 ***************************************************************/

using System.Threading;
using Cysharp.Threading.Tasks;

namespace NovaFramework.Runtime
{
    public sealed partial class NativeComponent
    {
        /// <summary>
        /// 读取 Android versionCode 或 iOS CFBundleVersion，保留构建号的原始格式。
        /// </summary>
        public NativeReadResult<string> GetAppBuildNumber() =>
            m_NativeManager is INativeAppInfo reader ? reader.GetAppBuildNumber()
                : new NativeReadResult<string>(NativeReadStatus.Unsupported);

        /// <summary>
        /// 在主线程查询系统广告追踪状态。不会申请权限或弹出 ATT 窗口。
        /// </summary>
        /// <param name="includeAdvertisingId">默认只读状态。应用已取得明确许可时可同时读取有效广告标识。</param>
        /// <param name="ct">取消本次等待，不修改系统状态。</param>
        public UniTask<AdvertisingTrackingInfo> GetAdvertisingTrackingStatus(bool includeAdvertisingId = false,
            CancellationToken ct = default)
        {
            ct.ThrowIfCancellationRequested();
            return m_NativeManager is INativeAppInfo reader
                ? reader.GetAdvertisingTrackingStatus(includeAdvertisingId, ct)
                : UniTask.FromResult(new AdvertisingTrackingInfo(AdvertisingTrackingStatus.Unsupported));
        }

        /// <summary>在主线程按需读取当前设备信息，不请求权限或网络，不提供国家分组结论。</summary>
        public DeviceRegionInfo ReadDeviceRegionInfo(DeviceRegionFields fields)
        {
            DeviceRegionInfo.ValidateFields(fields);
            return m_NativeManager is INativeDeviceInfo reader
                ? reader.ReadDeviceRegionInfo(fields)
                : DeviceRegionInfo.Decode(fields, DeviceRegionFields.None, DeviceRegionFields.None, null);
        }

        /// <summary>在主线程按包名查询 Android 可见性。未显式声明的合法包名也会查询。</summary>
        public NativeReadResult<bool> QueryPackageAvailability(string packageName) =>
            m_NativeManager is INativeDeviceInfo reader ? reader.QueryPackageAvailability(packageName)
                : new NativeReadResult<bool>(NativeReadStatus.Unsupported);

        /// <summary>在主线程检查 iOS 是否可打开指定 URL，不打开应用。</summary>
        public NativeReadResult<bool> CanOpenUrl(string url) =>
            m_NativeManager is INativeDeviceInfo reader ? reader.CanOpenUrl(url)
                : new NativeReadResult<bool>(NativeReadStatus.Unsupported);
    }
}
