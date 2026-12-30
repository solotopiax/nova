/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  IosAdPrivacyPlatform.cs
 * author:    Solotopia
 * created:   2026/12/11
 * descrip:   iOS 原生 UMP 和系统 ATT 的 C# 桥接
 ***************************************************************/

#if UNITY_IOS && !UNITY_EDITOR
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Threading;
using AOT;
using Cysharp.Threading.Tasks;

namespace NovaFramework.SDK.AdPrivacy.Runtime
{
    /// <summary>
    /// 用请求身份隔离原生回调与已取消的 Unity 生命周期。
    /// </summary>
    internal sealed class IosAdPrivacyPlatform : IAdPrivacyPlatform, ITrackingAuthorizationPlatform
    {
        /// <summary>
        /// 当前开发构建允许指定的 UMP 测试地区。
        /// </summary>
        private readonly UmpDebugGeography m_DebugGeography;

        /// <summary>
        /// 测试设备哈希，正式构建及未启用模拟时为空。
        /// </summary>
        private readonly string m_TestDeviceId;

        /// <summary>
        /// 在 Unity 主线程读取本次启动的 UMP 调试参数。
        /// </summary>
        /// <param name="config">当前已导出的广告隐私配置。</param>
        internal IosAdPrivacyPlatform(AdPrivacyPluginConfig config)
        {
            m_DebugGeography = config.GetDebugGeography(UnityEngine.Debug.isDebugBuild, out m_TestDeviceId);
        }

        /// <summary>
        /// Unity 是否处于前台，实际展示时由原生桥再核对 UIKit 宿主。
        /// </summary>
        public bool IsFocused => UnityEngine.Application.isFocused;

        /// <summary>
        /// iOS UMP 未公开本机是否命中测试哈希，测试参数只交给 Google，本地沿用网络国家。
        /// </summary>
        public UmpDebugGeography EffectiveDebugGeography => UmpDebugGeography.Disabled;

        /// <summary>
        /// 与 NovaAdPrivacy.mm 按相同顺序定义的原生操作编号。
        /// </summary>
        private enum Operation
        {
            /// <summary>
            /// 更新 UMP 同意信息。
            /// </summary>
            Update,

            /// <summary>
            /// 单独加载同意表单供后续展示。
            /// </summary>
            Load,

            /// <summary>
            /// 展示当前保留的已加载表单。
            /// </summary>
            PresentLoaded,

            /// <summary>
            /// 在 UMP 判定需要时加载并展示表单。
            /// </summary>
            PresentRequired,

            /// <summary>
            /// 展示应用设置页的 UMP 隐私选项。
            /// </summary>
            PresentOptions,

            /// <summary>
            /// 在系统 ATT 状态未决定时请求授权。
            /// </summary>
            RequestTracking,
        }

        /// <summary>
        /// 与 Objective-C++ 快照按字段类型及顺序对齐的原生传输结构。
        /// </summary>
        [StructLayout(LayoutKind.Sequential)]
        private struct NativeSnapshot
        {
            /// <summary>
            /// 统一的 UMP 状态编号。
            /// </summary>
            public int Status;

            /// <summary>
            /// 非零表示 UMP 报告有表单可加载。
            /// </summary>
            public int FormAvailable;

            /// <summary>
            /// 非零表示 UMP 报告可以请求广告。
            /// </summary>
            public int CanRequest;

            /// <summary>
            /// 入口要求为 1，明确无需为 0，尚未确定为负数。
            /// </summary>
            public int PrivacyOptions;

            /// <summary>
            /// GDPR 适用标记，0 为否，1 为是，负数为未知。
            /// </summary>
            public int GdprApplies;

            /// <summary>
            /// TCF 目的 1 的同意标记，0 为拒绝，1 为同意，负数为未知。
            /// </summary>
            public int PurposeOne;

            /// <summary>
            /// 当前原生同意记录的比较值，零值在托管端按未知处理。
            /// </summary>
            public ulong Fingerprint;
        }

        /// <summary>
        /// 接收 iOS 原生层按 C 调用约定返回的结算结果。
        /// </summary>
        /// <param name="ticket">原生操作的请求编号。</param>
        /// <param name="succeeded">非零表示原生操作成功。</param>
        /// <param name="errorCode">Google 原生错误码，未提供错误时为 int.MinValue。</param>
        [UnmanagedFunctionPointer(CallingConvention.Cdecl)]
        private delegate void NativeCompletion(long ticket, int succeeded, int errorCode);

        /// <summary>
        /// 保护原生回执和托管取消跨线程访问待完成请求表的锁。
        /// </summary>
        private static readonly object s_Lock = new();

        /// <summary>
        /// 按请求编号保存仍有调用方等待的原生操作。
        /// </summary>
        private static readonly Dictionary<long, UniTaskCompletionSource<bool>> s_Pending = new();

        /// <summary>
        /// 固定托管委托的生命周期，供原生代码回调同一入口。
        /// </summary>
        private static readonly NativeCompletion s_NativeCompletion = Complete;

        /// <summary>
        /// 用于区分本次操作与过期回执的递增编号。
        /// </summary>
        private static long s_NextTicket;

        /// <summary>
        /// 从 iOS 原生桥读取当前 UMP 与 TCF 状态。
        /// </summary>
        /// <param name="snapshot">由原生层按布局写入的同意快照。</param>
        [DllImport("__Internal")]
        private static extern void NovaAdPrivacyRead(out NativeSnapshot snapshot);

        /// <summary>
        /// 取消网络等待时仅使同一编号的原生更新或加载失效，不关闭正在阅读的表单。
        /// </summary>
        /// <param name="ticket">取消的网络请求编号。</param>
        [DllImport("__Internal")]
        private static extern void NovaAdPrivacyExpireNetworkRequest(long ticket);

        /// <summary>
        /// 向 iOS 主队列提交 UMP 或 ATT 操作。
        /// </summary>
        /// <param name="operation">与原生实现对应的操作编号。</param>
        /// <param name="ticket">当前调用的唯一请求编号。</param>
        /// <param name="completion">原生操作结束时回交结果的托管入口。</param>
        [DllImport("__Internal")]
        private static extern void NovaAdPrivacyRun(int operation, long ticket, NativeCompletion completion);

#if DEVELOPMENT_BUILD
        /// <summary>
        /// 将单次更新的测试配置交给原生 UMP，其他操作沿用正常调用。
        /// </summary>
        /// <param name="ticket">本轮更新编号。</param>
        /// <param name="completion">更新完成后的托管回执。</param>
        /// <param name="geography">原生调试地区枚举值。</param>
        /// <param name="deviceId">Google 提供的测试设备哈希。</param>
        [DllImport("__Internal")]
        private static extern void NovaAdPrivacyUpdateForTesting(long ticket, NativeCompletion completion, int geography, string deviceId);
#endif

        /// <summary>
        /// 通知 iOS 原生桥释放缓存的表单并使旧加载回执失效。
        /// </summary>
        [DllImport("__Internal")]
        private static extern void NovaAdPrivacyDropLoadedForm();

        /// <summary>
        /// 读取 iOS 原生状态，并将三态标记与同意记录比较值转换为托管快照。
        /// </summary>
        /// <returns>来自本机 UMP 与偏好存储的最新快照。</returns>
        public UmpSnapshot ReadSnapshot()
        {
            NovaAdPrivacyRead(out NativeSnapshot snapshot);
            return new UmpSnapshot((UmpStatus)snapshot.Status, snapshot.FormAvailable != 0, snapshot.CanRequest != 0,
                ToBit(snapshot.PrivacyOptions), ToBit(snapshot.GdprApplies), ToBit(snapshot.PurposeOne),
                snapshot.Fingerprint == 0 ? null : snapshot.Fingerprint.ToString("X"));
        }

        /// <summary>
        /// 向 iOS UMP 请求刷新同意信息。
        /// </summary>
        /// <param name="cancellationToken">取消本次托管等待的令牌；已发起的原生操作继续由系统结算。</param>
        /// <returns>原生更新成功时为 true。</returns>
        public UniTask<bool> UpdateAsync(CancellationToken cancellationToken)
            => RunAsync(Operation.Update, cancellationToken);

        /// <summary>
        /// 请求 iOS UMP 加载同意表单并保留供下一次展示使用。
        /// </summary>
        /// <param name="cancellationToken">取消本次托管等待的令牌；已发起的原生操作继续由系统结算。</param>
        /// <returns>原生桥取得并保留表单时为 true。</returns>
        public UniTask<bool> LoadFormAsync(CancellationToken cancellationToken)
            => RunAsync(Operation.Load, cancellationToken);

        /// <summary>
        /// 按指定类型选择原生 UMP 展示入口。
        /// </summary>
        /// <param name="form">已加载表单、按需表单或隐私选项。</param>
        /// <param name="cancellationToken">取消本次托管等待的令牌；已发起的原生操作继续由系统结算。</param>
        /// <returns>原生操作成功时为 true；按需入口可在无需展示时正常完成。</returns>
        public UniTask<bool> PresentAsync(UmpForm form, CancellationToken cancellationToken)
        {
            // 区分预加载表单、按需入口与用户主动打开的设置页。
            Operation operation = form switch
            {
                UmpForm.Loaded => Operation.PresentLoaded,
                UmpForm.Required => Operation.PresentRequired,
                _ => Operation.PresentOptions,
            };
            return RunAsync(operation, cancellationToken);
        }

        /// <summary>
        /// 调用原生桥检查系统状态，满足条件时请求 iOS ATT。
        /// </summary>
        /// <param name="cancellationToken">取消本次托管等待的令牌；已发起的原生操作继续由系统结算。</param>
        /// <returns>系统已给出授权、拒绝或受限结果，或当前系统无需 ATT 时为 true。</returns>
        public UniTask<bool> RequestTrackingIfUndeterminedAsync(CancellationToken cancellationToken)
            => RunAsync(Operation.RequestTracking, cancellationToken);

        /// <summary>
        /// 释放未展示的原生表单。
        /// </summary>
        public void Dispose() => NovaAdPrivacyDropLoadedForm();

        /// <summary>
        /// 提交一次原生请求，取消时移除等待身份并统一回到 Unity 主线程。
        /// </summary>
        /// <param name="operation">要在原生层执行的操作。</param>
        /// <param name="ct">取消托管等待并移除该请求的令牌。</param>
        /// <returns>原生回调报告的成功标记。</returns>
        private async UniTask<bool> RunAsync(Operation operation, CancellationToken ct)
        {
            ct.ThrowIfCancellationRequested();
            // 单调递增的编号用于隔离取消或超时后的迟到回调。
            long ticket = Interlocked.Increment(ref s_NextTicket);
            // 将原生回调与当前托管等待绑定。
            var completion = new UniTaskCompletionSource<bool>();
            lock (s_Lock) s_Pending.Add(ticket, completion);

            try
            {
#if DEVELOPMENT_BUILD
                if (operation == Operation.Update && m_DebugGeography != UmpDebugGeography.Disabled)
                    NovaAdPrivacyUpdateForTesting(ticket, s_NativeCompletion, (int)m_DebugGeography, m_TestDeviceId);
                else
#endif
                    NovaAdPrivacyRun((int)operation, ticket, s_NativeCompletion);
                return await completion.Task.AttachExternalCancellation(ct);
            }
            finally
            {
                lock (s_Lock) s_Pending.Remove(ticket);
                if (ct.IsCancellationRequested && (operation == Operation.Update || operation == Operation.Load))
                    NovaAdPrivacyExpireNetworkRequest(ticket);
                await UniTask.SwitchToMainThread();
            }
        }

        /// <summary>
        /// 实际回调只完成仍有所有者的请求。
        /// </summary>
        /// <param name="ticket">由原生层原样返回的请求编号。</param>
        /// <param name="succeeded">非零表示原生操作成功。</param>
        /// <param name="errorCode">Google 原生错误码，未提供错误时为 int.MinValue。</param>
        [MonoPInvokeCallback(typeof(NativeCompletion))]
        private static void Complete(long ticket, int succeeded, int errorCode)
        {
            // 仅向仍然存活的对应请求交付结果。
            UniTaskCompletionSource<bool> completion;
            lock (s_Lock) s_Pending.TryGetValue(ticket, out completion);
            if (errorCode != int.MinValue) completion?.TrySetException(new UmpOperationException(errorCode));
            else completion?.TrySetResult(succeeded != 0);
        }

        /// <summary>
        /// 保留原生缺失和非法状态的未知语义。
        /// </summary>
        /// <param name="value">原生桥传回的状态整数。</param>
        /// <returns>0 和 1 分别转换为 false 和 true，其余值为 null。</returns>
        private static bool? ToBit(int value) => value switch { 0 => false, 1 => true, _ => null };
    }
}
#endif
