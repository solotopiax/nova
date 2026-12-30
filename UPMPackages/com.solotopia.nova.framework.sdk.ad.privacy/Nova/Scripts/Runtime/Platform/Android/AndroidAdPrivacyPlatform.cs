/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  AndroidAdPrivacyPlatform.cs
 * author:    Solotopia
 * created:   2026/12/11
 * descrip:   通过 JNI 调用 Android 原生 Google UMP
 ***************************************************************/

#if UNITY_ANDROID && !UNITY_EDITOR
using System;
using System.Threading;
using Cysharp.Threading.Tasks;
using UnityEngine;
using UnityEngine.Scripting;

namespace NovaFramework.SDK.AdPrivacy.Runtime
{
    /// <summary>
    /// 复用官方 UMP 原生库，所有弹窗提交到 Android Activity 的 UI 线程。
    /// </summary>
    internal sealed class AndroidAdPrivacyPlatform : IAdPrivacyPlatform
    {
        /// <summary>
        /// Java UMP 类型的包名前缀，包括通过 JNI 绑定的嵌套监听器。
        /// </summary>
        private const string c_UmpClassPrefix = "com.google.android.ump.";

        /// <summary>
        /// 给更新和展示分配的递增请求编号，用于区分迟到的原生回调。
        /// </summary>
        private static long s_NextOperation;

        /// <summary>
        /// 当前占用展示入口的请求编号，零表示没有原生表单正在展示。
        /// </summary>
        private static long s_Presenting;

        /// <summary>
        /// 当前占用同意信息更新入口的请求编号，零表示可以开始下一次更新。
        /// </summary>
        private static long s_Updating;

        /// <summary>
        /// 当前实例持有的已加载 Java 表单，展示、替换或释放插件时转移或释放引用。
        /// </summary>
        private AndroidJavaObject m_LoadedForm;

        /// <summary>
        /// 当前开发构建允许指定的测试地区，正式构建为关闭。
        /// </summary>
        private readonly UmpDebugGeography m_DebugGeography;

        /// <summary>
        /// 由 Google 识别的测试设备哈希，仅交给 UMP。
        /// </summary>
        private readonly string m_TestDeviceId;

        /// <summary>
        /// 在 Unity 主线程确定本次启动的调试设置，后续更新复用同一配置。
        /// </summary>
        /// <param name="config">当前已导出的广告隐私配置。</param>
        internal AndroidAdPrivacyPlatform(AdPrivacyPluginConfig config)
        {
            m_DebugGeography = config.GetDebugGeography(Debug.isDebugBuild, out m_TestDeviceId);
        }

        /// <summary>
        /// Unity 是否已恢复前台并能接收交互。
        /// </summary>
        public bool IsFocused => Application.isFocused;

        /// <summary>
        /// 本次原生请求确认的测试地区，非测试设备始终按真实网络国家处理。
        /// </summary>
        public UmpDebugGeography EffectiveDebugGeography { get; private set; }

        /// <summary>
        /// 读取当前 Activity 上 UMP 提供的广告请求状态、表单状态，以及本机保存的 TCF 选择。
        /// </summary>
        /// <returns>本次读取的跨平台同意快照。</returns>
        public UmpSnapshot ReadSnapshot()
        {
            // 从当前 Activity 取得本次 UMP 和默认偏好实例。
            using AndroidJavaObject activity = GetActivity();
            // 通过原生 UMP 入口获取官方状态。
            using var messaging = new AndroidJavaClass(c_UmpClassPrefix + "UserMessagingPlatform");
            // 官方同意信息提供表单状态和原始广告请求资格。
            using AndroidJavaObject consent = messaging.CallStatic<AndroidJavaObject>("getConsentInformation", activity);
            // 只有官方标记为必需时才显示设置入口。
            using AndroidJavaObject privacyOptions = consent.Call<AndroidJavaObject>("getPrivacyOptionsRequirementStatus");
            // 获取应用默认偏好所需的 Android 系统类。
            using var preferencesClass = new AndroidJavaClass("android.preference.PreferenceManager");
            // 读取 Google 与其他 CMP 共用的应用级偏好。
            using AndroidJavaObject preferences = preferencesClass.CallStatic<AndroidJavaObject>("getDefaultSharedPreferences", activity);
            // 一次读取全部偏好以兼容同意字段的多种存储类型。
            using AndroidJavaObject consentValues = preferences.Call<AndroidJavaObject>("getAll");

            // 区分明确适用、不适用以及没有 GDPR 标记。
            string applies = ReadValue(consentValues, "IABTCF_gdprApplies");
            // 保存同意目的首位，供设置页比对改选前后的隐私状态。
            string purposes = ReadValue(consentValues, "IABTCF_PurposeConsents");
            // 同意串仅用于内存比对，禁止记录到日志。
            string tc = ReadValue(consentValues, "IABTCF_TCString");
            // 额外供应商的同意串参与设置页改选比对。
            string additional = ReadValue(consentValues, "IABTCF_AddtlConsent");
            // 美国州级法规选择也参与本次会话的改选比对。
            string gpp = ReadValue(consentValues, "IABGPP_HDR_GppString");
            // GPP 节编号只参与改选前后的比对，不作为美国地区判断。
            string sections = ReadValue(consentValues, "IABGPP_GppSID");
            // 同时兼容旧版美国隐私选择字段。
            string us = ReadValue(consentValues, "IABUSPrivacy_String");
            // 比较设置页打开前后的选择时，同时考虑 TCF、额外供应商同意、GPP 和美国隐私记录。
            string fingerprint = tc == null && additional == null && gpp == null && sections == null && us == null
                ? null
                : string.Join("|", tc, additional, gpp, sections, us);
            return new UmpSnapshot((UmpStatus)consent.Call<int>("getConsentStatus"),
                consent.Call<bool>("isConsentFormAvailable"), consent.Call<bool>("canRequestAds"),
                privacyOptions?.Call<string>("name") switch { "REQUIRED" => true, "NOT_REQUIRED" => false, _ => null },
                applies switch { "0" => false, "1" => true, _ => null }, ReadBit(purposes), fingerprint);
        }

        /// <summary>
        /// 在 Activity 的 UI 线程请求 UMP 刷新同意信息，同一时间只提交一次更新。
        /// </summary>
        /// <param name="cancellationToken">取消本次托管等待的令牌；原生回调仍可稍后到达。</param>
        /// <returns>原生更新成功时为 true，已有更新或收到失败回调时为 false。</returns>
        public async UniTask<bool> UpdateAsync(CancellationToken cancellationToken)
        {
            cancellationToken.ThrowIfCancellationRequested();
            EffectiveDebugGeography = UmpDebugGeography.Disabled;
            // 先占用再调度，保证取消发生在 UI 线程启动前时也能释放本轮编号。
            long ticket = Interlocked.Increment(ref s_NextOperation);
            if (Interlocked.CompareExchange(ref s_Updating, ticket, 0) != 0) return false;
            try
            {
                return await RunUiAsync<bool>((activity, completion) =>
                {
                    if (cancellationToken.IsCancellationRequested) return;
                    // 使用当前 Activity 对应的 UMP 服务。
                    using var messaging = new AndroidJavaClass(c_UmpClassPrefix + "UserMessagingPlatform");
                    // 在 Android 主线程发起本次更新。
                    using AndroidJavaObject consent = messaging.CallStatic<AndroidJavaObject>("getConsentInformation", activity);
                    // 构建本次更新参数，正式包不添加测试设置。
                    using var builder = new AndroidJavaObject(c_UmpClassPrefix + "ConsentRequestParameters$Builder");
#if DEVELOPMENT_BUILD
                    if (m_DebugGeography != UmpDebugGeography.Disabled)
                    {
                        // 交给 UMP 对照设备哈希，未匹配的真机仍使用正常定位。
                        using var debug = new AndroidJavaObject(c_UmpClassPrefix + "ConsentDebugSettings$Builder", activity);
                        // 登记本次测试的设备哈希，不使用强制开启所有设备调试的选项。
                        using var device = debug.Call<AndroidJavaObject>("addTestDeviceHashedId", m_TestDeviceId);
                        // 使用双端原生 SDK 约定的地区编号。
                        using var region = device.Call<AndroidJavaObject>("setDebugGeography", (int)m_DebugGeography);
                        // 构建只用于本轮更新的 Google 调试设置。
                        using var settings = region.Call<AndroidJavaObject>("build");
                        // 同一个开发包可能分发给多台手机。由 Google 判定本机是否可模拟地区。
                        if (settings.Call<bool>("isTestDevice")) EffectiveDebugGeography = m_DebugGeography;
                        // 调用返回同一构造器的 JNI 包装对象，随当前作用域释放。
                        using var request = builder.Call<AndroidJavaObject>("setConsentDebugSettings", settings);
                    }
#endif
                    // 参数在调用原生更新后即可释放本地引用。
                    using AndroidJavaObject parameters = builder.Call<AndroidJavaObject>("build");
                    consent.Call("requestConsentInfoUpdate", activity, parameters,
                        new UpdateSuccess(() =>
                        {
                            if (Interlocked.Read(ref s_Updating) != ticket) return;
                            completion.TrySetResult(true);
                        }),
                        new FormListener("ConsentInformation$OnConsentInfoUpdateFailureListener", error =>
                        {
                            if (Interlocked.Read(ref s_Updating) != ticket) return;
                            completion.TrySetException(ReadFormError(error));
                        }));
                }, cancellationToken);
            }
            finally
            {
                // 原生 SDK 不提供取消，迟到回调只能访问旧的等待对象。
                Interlocked.CompareExchange(ref s_Updating, 0, ticket);
            }
        }

        /// <summary>
        /// 异步加载并持有一个 UMP 同意表单，重复加载时释放先前的引用。
        /// </summary>
        /// <param name="cancellationToken">取消本次托管等待的令牌；原生回调仍可稍后到达。</param>
        /// <returns>成功取得可供展示的表单时为 true。</returns>
        public async UniTask<bool> LoadFormAsync(CancellationToken cancellationToken)
        {
            // 加载结果在回到 Unity 主线程后才交给本次会话。
            AndroidJavaObject loaded = await RunUiAsync<AndroidJavaObject>((activity, completion) =>
            {
                // 在 Android UI 线程按需预加载官方表单。
                using var messaging = new AndroidJavaClass(c_UmpClassPrefix + "UserMessagingPlatform");
                messaging.CallStatic("loadConsentForm", activity,
                    new LoadSuccess(form =>
                    {
                        if (!completion.TrySetResult(form)) form?.Dispose();
                    }),
                    new FormListener("UserMessagingPlatform$OnConsentFormLoadFailureListener", error => completion.TrySetException(ReadFormError(error))));
            }, cancellationToken);

            if (cancellationToken.IsCancellationRequested)
            {
                loaded?.Dispose();
                cancellationToken.ThrowIfCancellationRequested();
            }
            m_LoadedForm?.Dispose();
            m_LoadedForm = loaded;
            return loaded != null;
        }

        /// <summary>
        /// 按指定入口在 Android UI 线程打开 UMP 表单，等待本次原生回执。
        /// </summary>
        /// <param name="form">预先加载的表单、按需表单或设置页隐私选项。</param>
        /// <param name="cancellationToken">取消本次托管等待的令牌；原生回调仍可稍后到达。</param>
        /// <returns>原生回执无错误时为 true，入口忙碌或所需表单不存在时为 false。</returns>
        public async UniTask<bool> PresentAsync(UmpForm form, CancellationToken cancellationToken)
        {
            // 取走预加载表单的所有权，避免被重复展示。
            AndroidJavaObject loaded = null;
            if (form == UmpForm.Loaded)
            {
                loaded = m_LoadedForm;
                m_LoadedForm = null;
                if (loaded == null) return false;
            }

            try
            {
                return await RunUiAsync<bool>((activity, completion) =>
                {
                    // UI 线程取得引用后负责释放；还未取得时，外层 finally 保留清理责任。
                    using AndroidJavaObject owned = Interlocked.Exchange(ref loaded, null);
                    // 通过唯一编号防止迟到回调释放新表单的展示权。
                    long ticket = Interlocked.Increment(ref s_NextOperation);
                    if ((form == UmpForm.Loaded && owned == null) || Interlocked.CompareExchange(ref s_Presenting, ticket, 0) != 0)
                    {
                        completion.TrySetResult(false);
                        return;
                    }

                    // 关闭时归还原生展示权并传递脱敏错误码。
                    var listener = new FormListener("ConsentForm$OnConsentFormDismissedListener", error =>
                    {
                        Interlocked.CompareExchange(ref s_Presenting, 0, ticket);
                        if (error == null) completion.TrySetResult(true);
                        else completion.TrySetException(ReadFormError(error));
                    });
                    try
                    {
                        if (form == UmpForm.Loaded)
                            owned.Call("show", activity, listener);
                        else
                        {
                            // 隐私选项和按需启动表单共用原生静态入口。
                            using var messaging = new AndroidJavaClass(c_UmpClassPrefix + "UserMessagingPlatform");
                            // 根据用途选择原生入口，设置页不重走首次启动。
                            string method = form == UmpForm.Required ? "loadAndShowConsentFormIfRequired" : "showPrivacyOptionsForm";
                            messaging.CallStatic(method, activity, listener);
                        }
                    }
                    catch (Exception)
                    {
                        Interlocked.CompareExchange(ref s_Presenting, 0, ticket);
                        throw;
                    }
                }, cancellationToken);
            }
            finally
            {
                Interlocked.Exchange(ref loaded, null)?.Dispose();
            }
        }

        /// <summary>
        /// 释放尚未展示的 Java 表单引用，已经显示的原生表单由关闭回调结算。
        /// </summary>
        public void Dispose()
        {
            m_LoadedForm?.Dispose();
            m_LoadedForm = null;
        }

        /// <summary>
        /// 在 Java 回调释放错误对象之前提取错误码。即使读取失败也要结束本次等待。
        /// </summary>
        /// <param name="error">Google 返回的表单错误。</param>
        /// <returns>只传递数字错误码或读取异常，日志层不会输出厂商原始消息。</returns>
        private static Exception ReadFormError(AndroidJavaObject error)
        {
            try { return new UmpOperationException(error.Call<int>("getErrorCode")); }
            catch (Exception ex) { return ex; }
        }

        /// <summary>
        /// 获取当前 Unity Android Activity，调用方持有 Java 引用。
        /// </summary>
        /// <returns>UnityPlayer 当前 Activity 的 Java 引用，使用完由调用方释放。</returns>
        private static AndroidJavaObject GetActivity()
        {
            // 使用 Unity 提供的当前 Activity 访问入口。
            using var unity = new AndroidJavaClass("com.unity3d.player.UnityPlayer");
            return unity.GetStatic<AndroidJavaObject>("currentActivity");
        }

        /// <summary>
        /// 在 UI 线程提交一次操作，并统一回到 Unity 线程交付结果或异常。
        /// </summary>
        /// <typeparam name="T">原生操作回交的结果类型。</typeparam>
        /// <param name="start">接收当前 Activity 并在原生回调中完成结果的操作。</param>
        /// <param name="ct">取消本次托管等待的令牌。</param>
        /// <returns>原生回调交付的结果。</returns>
        private static async UniTask<T> RunUiAsync<T>(Action<AndroidJavaObject, UniTaskCompletionSource<T>> start, CancellationToken ct)
        {
            // 接收 Android 原生异步操作的单次回调。
            var completion = new UniTaskCompletionSource<T>();
            // 取消只终止托管等待，迟到回调不能重新完成任务。
            using var registration = ct.Register(() => completion.TrySetCanceled(ct));
            try
            {
                ct.ThrowIfCancellationRequested();
                // 使用当前 Activity 将操作调度到 Android UI 线程。
                using AndroidJavaObject scheduler = GetActivity();
                scheduler.Call("runOnUiThread", new AndroidJavaRunnable(() =>
                {
                    if (ct.IsCancellationRequested) return;
                    try
                    {
                        // 切换到 Android UI 线程后重新获取可能已变化的 Activity。
                        using AndroidJavaObject activity = GetActivity();
                        start(activity, completion);
                    }
                    catch (Exception ex) { completion.TrySetException(ex); }
                }));
                return await completion.Task;
            }
            finally
            {
                await UniTask.SwitchToMainThread();
            }
        }

        /// <summary>
        /// 读取官方 SharedPreferences 中的整数或字符串，不改写 CMP 键。
        /// </summary>
        /// <param name="preferences">来自 SharedPreferences 的键值映射。</param>
        /// <param name="key">要读取的 IAB 同意记录键。</param>
        /// <returns>键值的文本形式，未写入时为 null。</returns>
        private static string ReadValue(AndroidJavaObject preferences, string key)
        {
            // 偏好值可能是数字或文本，统一由 Java 对象转换。
            using AndroidJavaObject value = preferences.Call<AndroidJavaObject>("get", key);
            return value?.Call<string>("toString");
        }

        /// <summary>
        /// 读取第一位布尔信号，空值和非法字符保持未知。
        /// </summary>
        /// <param name="value">TCF 目的同意字符串。</param>
        /// <returns>第一位为 1 或 0 时返回对应布尔值，其余情况返回 null。</returns>
        private static bool? ReadBit(string value)
        {
            if (string.IsNullOrEmpty(value)) return null;
            return value[0] switch { '0' => false, '1' => true, _ => null };
        }

        /// <summary>
        /// 将 UMP 的同意信息更新成功通知转发给发起更新的操作。
        /// </summary>
        private sealed class UpdateSuccess : AndroidJavaProxy
        {
            /// <summary>
            /// 收到更新成功通知后完成托管等待的回调。
            /// </summary>
            private readonly Action m_Complete;

            /// <summary>
            /// 持有本次更新成功回调。
            /// </summary>
            /// <param name="complete">收到原生更新成功回执时执行的回调。</param>
            public UpdateSuccess(Action complete) : base(c_UmpClassPrefix + "ConsentInformation$OnConsentInfoUpdateSuccessListener")
                => m_Complete = complete;

            /// <summary>
            /// 由 Android UMP 调用。
            /// </summary>
            [Preserve]
            public void onConsentInfoUpdateSuccess() => m_Complete();
        }

        /// <summary>
        /// 将加载成功的原生表单交给发起加载的操作。
        /// </summary>
        private sealed class LoadSuccess : AndroidJavaProxy
        {
            /// <summary>
            /// 接收已加载 Java 表单的回调，接收者负责管理该引用。
            /// </summary>
            private readonly Action<AndroidJavaObject> m_Complete;

            /// <summary>
            /// 持有本次成功加载的接收回调。
            /// </summary>
            /// <param name="complete">接收原生表单的回调。</param>
            public LoadSuccess(Action<AndroidJavaObject> complete) : base(c_UmpClassPrefix + "UserMessagingPlatform$OnConsentFormLoadSuccessListener")
                => m_Complete = complete;

            /// <summary>
            /// 由 Android UMP 交付已加载的表单。
            /// </summary>
            /// <param name="form">UMP 成功加载的 Java 表单引用。</param>
            [Preserve]
            public void onConsentFormLoadSuccess(AndroidJavaObject form) => m_Complete(form);
        }

        /// <summary>
        /// 接收 UMP 更新失败、加载失败或界面关闭时携带的错误对象。
        /// </summary>
        private sealed class FormListener : AndroidJavaProxy
        {
            /// <summary>
            /// 接收错误对象的回调，回调返回后由监听器释放该引用。
            /// </summary>
            private readonly Action<AndroidJavaObject> m_Complete;

            /// <summary>
            /// 绑定对应 UMP Java 接口和结果接收者。
            /// </summary>
            /// <param name="interfaceName">相对于 UMP 包名的 Java 监听器接口名。</param>
            /// <param name="complete">在收到原生回执时同步接收错误对象的回调。</param>
            public FormListener(string interfaceName, Action<AndroidJavaObject> complete) : base(c_UmpClassPrefix + interfaceName)
                => m_Complete = complete;

            /// <summary>
            /// 由 Android UMP 通知更新失败。
            /// </summary>
            /// <param name="error">原生同意信息更新错误。</param>
            [Preserve]
            public void onConsentInfoUpdateFailure(AndroidJavaObject error) => Complete(error);

            /// <summary>
            /// 由 Android UMP 通知加载失败。
            /// </summary>
            /// <param name="error">原生表单加载错误。</param>
            [Preserve]
            public void onConsentFormLoadFailure(AndroidJavaObject error) => Complete(error);

            /// <summary>
            /// 由 Android UMP 通知表单关闭或展示失败。
            /// </summary>
            /// <param name="error">UMP 报告的错误，正常结束时为 null。</param>
            [Preserve]
            public void onConsentFormDismissed(AndroidJavaObject error) => Complete(error);

            /// <summary>
            /// 传递错误是否存在并释放临时 Java 引用。
            /// </summary>
            /// <param name="error">仅在回调期间可读的 Java 错误引用，正常关闭时可为空。</param>
            private void Complete(AndroidJavaObject error)
            {
                using (error) m_Complete(error);
            }
        }
    }
}
#endif
