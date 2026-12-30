/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  FirebasePlugin.Methods.cs
 * author:    yingzheng
 * created:   2026/4/21
 * descrip:   FirebasePlugin私有方法
 ***************************************************************/

#if !UNITY_WEBGL
using System;
using System.Collections.Generic;
using System.Threading;
using Cysharp.Threading.Tasks;
using NovaFramework.Runtime;
using Firebase.Extensions;
using UnityEngine;

using Firebase.Messaging;

namespace NovaFramework.SDK.FirebasePlugin.Runtime
{
    public sealed partial class FirebasePlugin
    {
        private long m_LoginSessionId;
        /// <summary>
        /// 异步初始化 Firebase SDK。
        /// 检查并修复 Firebase 依赖，注册 FCM Token 与消息回调，获取 Analytics 实例 ID。
        /// Firebase 通过 FirebaseApp.DefaultInstance 自主初始化；config 仅提供初始化完成后的框架侧行为开关。
        /// 依赖不可用或普通初始化异常只记录警告，原厂就绪状态保持 false；插件仍可获取，不阻断预加载。
        /// 取消仍向上传播，不将取消视为完成框架接入。
        /// </summary>
        /// <param name="config">Firebase 插件运行时配置。</param>
        /// <param name="ct">取消令牌；Firebase 原生任务不可中断，但框架初始化等待会随组件销毁取消。</param>
        /// <returns>初始化完成的异步任务。</returns>
        protected override async UniTask OnInitializeAsync(ISDKPluginConfig config, CancellationToken ct)
        {
            try
            {
                m_IsDisposed = false;
                m_InitOver = false;
                m_FirebaseMessagingSubscribed = false;
                m_FcmTokenReadySource = new UniTaskCompletionSource<string>();
                if (!string.IsNullOrEmpty(m_TokenReceived))
                {
                    m_FcmTokenReadySource.TrySetResult(m_TokenReceived);
                }

                m_ReportNetService = new FirebaseReportNetService();
                m_RuntimeConfig = config as FirebasePluginConfig;
                if (m_RuntimeConfig == null)
                {
                    CleanupRuntimeState();
                    Log.Warning(LogTag.Firebase, "Firebase 配置缺失，已跳过 Firebase 功能。");
                    return;
                }
                InitializePushTaskServices();
                m_EventManager = FrameworkManagersGroup.GetManager<IEventManager>();
#if (UNITY_IOS || UNITY_ANDROID)
                Firebase.FirebaseApp.LogLevel = Firebase.LogLevel.Warning;
                Firebase.DependencyStatus dependencyStatus = await Firebase.FirebaseApp
                    .CheckAndFixDependenciesAsync()
                    .AsUniTask()
                    .AttachExternalCancellation(ct);

                await UniTask.SwitchToMainThread(ct);
                if (m_IsDisposed)
                {
                    throw new OperationCanceledException("Firebase 初始化已在插件释放后取消。");
                }

                if (dependencyStatus != Firebase.DependencyStatus.Available)
                {
                    CleanupRuntimeState();
                    Log.Warning(LogTag.Firebase, $"Firebase 初始化失败，依赖状态：{dependencyStatus}，已跳过 Firebase 功能。");
                    return;
                }

                FirebaseMessaging.TokenReceived += OnTokenReceived;
                m_FirebaseMessagingSubscribed = true;
                FirebaseMessaging.MessageReceived += OnMessageReceived;
                m_InitOver = true;
                m_PushTaskDispatcher?.SetFirebaseReady(true);
                ApplyPendingUserIdIfReady();
                ScheduleDefaultNotificationPermissionIfEnabled();
                StartDefaultTopicSync();

                _ = Firebase.Analytics.FirebaseAnalytics.GetAnalyticsInstanceIdAsync().ContinueWithOnMainThread(idTask =>
                {
                    if (m_IsDisposed || !m_InitOver)
                    {
                        return;
                    }

                    if (idTask.IsCompletedSuccessfully && !string.IsNullOrEmpty(idTask.Result))
                    {
                        m_AnalyticsInstanceId = idTask.Result;
                        PublishData(SDKDataKeys.FirebaseAnalyticsInstanceId, m_AnalyticsInstanceId);
                        Log.Debug(LogTag.Firebase, $"AnalyticsInstanceId : {m_AnalyticsInstanceId} 。");
                    }
                    else
                    {
                        // 失败、取消或空结果也必须结束数据槽等待，否则登录标识上报会永久挂起；
                        // 以空标识发布作为可观察的失败状态，后续登录直接取空值，不再无效等待。
                        string failureReason = idTask.Exception?.GetBaseException()?.Message;
                        Log.Warning(LogTag.Firebase, $"获取 AnalyticsInstanceId 失败、被取消或结果为空，本次登录上报将不带分析实例标识。{failureReason}");
                        PublishData(SDKDataKeys.FirebaseAnalyticsInstanceId, string.Empty);
                    }
                });
                Log.Debug(LogTag.Firebase, "初始化完成。");
#else
                CleanupRuntimeState();
                Log.Warning(LogTag.Firebase, "Firebase 插件仅支持 iOS 和 Android Player，已跳过 Firebase 功能。");
#endif
            }
            catch (OperationCanceledException)
            {
                CleanupRuntimeState();
                throw;
            }
            catch (Exception e)
            {
                CleanupRuntimeState();
                Log.Warning(LogTag.Firebase, $"OnInitializeAsync 初始化失败，已跳过 Firebase 功能：{e}");
            }
        }

#if (UNITY_IOS || UNITY_ANDROID)
        /// <summary>
        /// 等待 FCM Token 就绪，避免 iOS 尚未收到 APNs Token 时提前触发 Firebase Topic 操作。
        /// </summary>
        /// <param name="ct">取消令牌；插件释放或调用方取消时结束等待。</param>
        /// <returns>FCM Token 已就绪后完成的异步任务。</returns>
        private async UniTask WaitForFcmTokenAsync(CancellationToken ct)
        {
            if (!string.IsNullOrEmpty(m_TokenReceived))
            {
                return;
            }

            Log.Debug(LogTag.Firebase, "FCM Token 尚未就绪，等待 TokenReceived 后再执行推送 Topic 操作。");
            await m_FcmTokenReadySource.Task.AttachExternalCancellation(ct);
        }

        /// <summary>
        /// 根据 Firebase 配置调度通知权限请求；默认开启，业务可在 ConfigMaster 关闭该行为。
        /// 实际请求会等待 SDK 全部插件初始化完成，并延迟到启动前景稳定后执行。
        /// </summary>
        private void ScheduleDefaultNotificationPermissionIfEnabled()
        {
            if (m_RuntimeConfig == null || !m_RuntimeConfig.AutoRequestNotificationPermission)
            {
                return;
            }

            CancelDefaultNotificationPermissionRequest();
            m_NotificationPermissionRequestCts = new CancellationTokenSource();
            RequestDefaultNotificationPermissionAfterSdkInitializedAsync(m_NotificationPermissionRequestCts.Token).Forget();
        }

        /// <summary>
        /// 取消默认通知权限请求后台任务。
        /// </summary>
        private void CancelDefaultNotificationPermissionRequest()
        {
            if (m_NotificationPermissionRequestCts == null)
            {
                return;
            }

            m_NotificationPermissionRequestCts.Cancel();
            m_NotificationPermissionRequestCts.Dispose();
            m_NotificationPermissionRequestCts = null;
        }

        /// <summary>
        /// 等待 SDK 全部初始化完成后请求通知权限，避免启动早期系统权限 Activity 打断 Unity 初始化窗口。
        /// </summary>
        /// <param name="ct">插件释放时取消的令牌。</param>
        private async UniTaskVoid RequestDefaultNotificationPermissionAfterSdkInitializedAsync(CancellationToken ct)
        {
            if (m_RuntimeConfig == null || !m_RuntimeConfig.AutoRequestNotificationPermission)
            {
                return;
            }

            try
            {
                ISDKManager sdkManager = FrameworkManagersGroup.GetManager<ISDKManager>();
                if (sdkManager == null)
                {
                    Log.Warning(LogTag.Firebase, "Firebase 默认请求通知权限失败，SDK Manager 不可用。");
                    return;
                }

                await sdkManager.WaitForInitializedAsync(ct);
                await UniTask.SwitchToMainThread(ct);
                await UniTask.Yield(PlayerLoopTiming.LastPostLateUpdate, ct);
                await UniTask.DelayFrame(1, PlayerLoopTiming.LastPostLateUpdate, ct);

                if (m_IsDisposed || !m_InitOver || !Application.isFocused)
                {
                    return;
                }

                INativeManager nativeManager = FrameworkManagersGroup.GetManager<INativeManager>();
                if (nativeManager == null)
                {
                    Log.Warning(LogTag.Firebase, "Firebase 默认请求通知权限失败，Native Manager 不可用。");
                    return;
                }

                NotificationPermissionResult result =
                    await nativeManager.RequestNotificationPermissionAsync(ct: ct);
                if (result.IsOperationSuccessful)
                {
                    Log.Debug(LogTag.Firebase, $"Firebase 默认通知权限请求完成，系统状态：{result.Status}。");
                }
                else
                {
                    Log.Warning(LogTag.Firebase, $"Firebase 默认通知权限请求失败，系统状态：{result.Status}，错误：{result.ErrorMessage}。");
                }
            }
            catch (OperationCanceledException)
            {
            }
            catch (Exception e)
            {
                Log.Error(LogTag.Firebase, $"Firebase 默认请求通知权限异常：{e}");
            }
        }
#endif

        /// <summary>
        /// 异步释放 Firebase SDK 资源。
        /// 反注册 FCM Token 与消息回调，防止释放后的悬挂引用。
        /// </summary>
        /// <param name="ct">取消令牌，Firebase 反注册为同步操作，此参数不使用。</param>
        /// <returns>释放完成的异步任务。</returns>
        protected override UniTask OnDisposeAsync(CancellationToken ct)
        {
            m_IsDisposed = true;
            CleanupRuntimeState();
            return UniTask.CompletedTask;
        }

        /// <summary>
        /// 清理 Firebase 插件运行期状态。
        /// 初始化失败时立即清理，Manager 后续失败释放可重复调用；正常释放也复用此路径。
        /// </summary>
        private void CleanupRuntimeState()
        {
            m_InitOver = false;
            CancelPushTaskFlush();
            CancelDefaultTopicSync();
#if (UNITY_IOS || UNITY_ANDROID)
            CancelDefaultNotificationPermissionRequest();
#endif
            m_FcmTokenReadySource.TrySetCanceled();
            if (m_EventManager != null)
            {
                m_EventManager = null;
            }
#if (UNITY_IOS || UNITY_ANDROID)
            if (m_FirebaseMessagingSubscribed)
            {
                FirebaseMessaging.TokenReceived -= OnTokenReceived;
                FirebaseMessaging.MessageReceived -= OnMessageReceived;
                m_FirebaseMessagingSubscribed = false;
            }
#endif
        }

#if (UNITY_IOS || UNITY_ANDROID)
        /// <summary>
        /// FCM Token 接收回调，切换到主线程后更新 Token 缓存并触发 OnTokenRefreshed 事件。
        /// </summary>
        /// <param name="sender">事件发送者。</param>
        /// <param name="token">Token 接收事件参数。</param>
        private void OnTokenReceived(object sender, TokenReceivedEventArgs token)
        {
            RunMainThread(() =>
            {
                m_TokenReceived = token.Token;
                if (!string.IsNullOrEmpty(m_TokenReceived))
                {
                    m_FcmTokenReadySource.TrySetResult(m_TokenReceived);
                }
                PublishData(SDKDataKeys.FirebasePushToken, m_TokenReceived);
                Log.Debug(LogTag.Firebase, $"收到推送Token：{token.Token}。");
                m_OnTokenRefreshed?.Invoke(new PushToken { Value = m_TokenReceived, Provider = "FCM" });
            });
        }

        /// <summary>
        /// FCM消息接收回调，切换到主线程后处理消息数据。
        /// </summary>
        /// <param name="sender">事件发送者。</param>
        /// <param name="e">消息接收事件参数。</param>
        private void OnMessageReceived(object sender, MessageReceivedEventArgs e)
        {
            RunMainThread(() => DoOnMessageClickedDatas(e.Message));
        }

        /// <summary>
        /// 处理推送消息点击数据，标记冷启动状态并对MessageId去重。
        /// </summary>
        /// <param name="message">Firebase推送消息对象。</param>
        private void DoOnMessageClickedDatas(FirebaseMessage message)
        {
            if (message == null || !message.NotificationOpened)
            {
                return;
            }
            m_IsNotificationLaunch = true;
            if (!m_RuntimeReceivedMessageIDs.Contains(message.MessageId))
            {
                m_RuntimeReceivedMessageIDs.Add(message.MessageId);

     
                // GM 后台创建的任务 ID
                string pushTaskId = string.Empty;
                if (message.Data != null && message.Data.Count > 0 && message.Data.TryGetValue("push_task_id", out string messagePushTaskId))
                {
                    pushTaskId = messagePushTaskId;
                }

                // 对应协议上传的 task_key 
                string pushTaskKey = string.Empty;
                if (message.Data != null && message.Data.Count > 0 && message.Data.TryGetValue("task_key", out string messagePushTaskKey))
                {
                    pushTaskKey = messagePushTaskKey;
                }

                // GM 后台创建的模版 ID
                string templateId = string.Empty;
                if (message.Data != null && message.Data.Count > 0 && message.Data.TryGetValue("template_id", out string messageTemplateId))
                {
                    templateId = messageTemplateId;
                }
                 
                ISDKManager sdkManager = FrameworkManagersGroup.GetManager<ISDKManager>();
                if (sdkManager != null && sdkManager.TryGet<ITrackPlugin>(out ITrackPlugin trackPlugin))
                {
                    trackPlugin.TrackEvent("nova_firebase_fcm_click", new Dictionary<string, object>
                    {
                        { "nova_firebase_fcm_message_id", message.MessageId },
                        { "nova_firebase_push_task_id", pushTaskId },
                        { "nova_firebase_push_task_key", pushTaskKey },
                        { "nova_firebase_template_id", templateId },
                    });
                }
                Log.Debug(LogTag.Firebase, $"推送点击，MessageId：{message.MessageId}。");
            }
        }

        /// <summary>
        /// 将指定Action切换到Unity主线程执行。
        /// </summary>
        /// <param name="action">要在主线程执行的委托。</param>
        private void RunMainThread(Action action)
        {
            UniTask.Post(action);
        }
#endif

#if !UNITY_WEBGL
        /// <summary>
        /// 在 Firebase 初始化完成后应用已记录的用户 ID，并通知 push task 调度器用户身份是否就绪。
        /// </summary>
        private void ApplyPendingUserIdIfReady()
        {
            if (!m_InitOver)
            {
                return;
            }

            if (string.IsNullOrWhiteSpace(m_PendingUserId))
            {
                return;
            }

#if (UNITY_IOS || UNITY_ANDROID)
            Firebase.Analytics.FirebaseAnalytics.SetUserId(m_PendingUserId);
            if (Firebase.Crashlytics.Crashlytics.IsCrashlyticsCollectionEnabled)
            {
                Firebase.Crashlytics.Crashlytics.SetUserId(m_PendingUserId);
            }
#endif
            m_PushTaskDispatcher?.SetUserReady();
        }

        /// <summary>
        /// SDKManager 登录回调；调用 Firebase 的 SetUserId 同步用户身份，
        /// 然后以 Fire-and-Forget 方式触发 ReportOnLoginAsync 走异步上报流程。
        /// SetUserId 会记录用户 ID；若 Firebase 尚未初始化完成，会在初始化成功后补同步。
        /// </summary>
        /// <param name="userId">本次登录的用户 ID。</param>
        /// <param name="sessionId">本次登录会话 ID，用于隔离迟到的异步上报结果。</param>
        public void OnSDKLogin(string userId, long sessionId)
        {
            m_LoginSessionId = sessionId;
            SetUserId(userId);
            ReportOnLoginAsync(sessionId).Forget();
        }

        public void OnSDKLoginSessionEnded(long sessionId) => m_LoginSessionId = sessionId;

        /// <summary>
        /// 登录后异步上报 Firebase 标识至服务端：先 await FetchDataAsync 等待 FirebasePushToken / FirebaseAnalyticsInstanceId
        /// 数据槽位就绪，再解析国家码和当前时区作为协议参数，与 AppsFlyerPlugin / TGAPlugin 的 ReportOnLoginAsync 同构。
        /// 把"初始化结果"与"登录结果"统一为"先 await 拿值、再用值"的可等待过程。
        /// 数据槽位由本插件自身发布（FirebasePushToken 在 OnTokenReceived 主线程回调，
        /// FirebaseAnalyticsInstanceId 在 GetAnalyticsInstanceIdAsync 主线程回调）；
        /// Firebase 未就绪或已释放时直接跳过，不创建无法完成的标识等待。
        /// 标识上报关闭或服务、配置缺失时跳过；
        /// CancellationToken 暂用 default；OperationCanceledException 静默吞，其他异常仅记日志不上抛。
        /// </summary>
        /// <returns>UniTaskVoid，专用于 Fire-and-Forget 调用。</returns>
        private async UniTaskVoid ReportOnLoginAsync(long sessionId)
        {
            if (!m_InitOver || m_IsDisposed || m_RuntimeConfig == null || !m_RuntimeConfig.EnableIdentifierReport || m_ReportNetService == null)
            {
                return;
            }

            try
            {
                // 先等待两个标识槽位完成首次发布（获取失败时也会发布空值）。
                await FetchDataAsync(SDKDataKeys.FirebasePushToken, default);
                await FetchDataAsync(SDKDataKeys.FirebaseAnalyticsInstanceId, default);
                if (!m_InitOver || m_IsDisposed || sessionId != m_LoginSessionId) return;
                string resolvedCountryCode = await ResolveFirebaseCountryCodeAsync(default);
                if (!m_InitOver || m_IsDisposed || sessionId != m_LoginSessionId) return;
                string country = FirebaseDefaultTopicBuilder.NormalizeReportCountryCode(resolvedCountryCode);
                TimeSpan utcOffset = TimeZoneInfo.Local.GetUtcOffset(DateTime.Now);
                string timezoneOffset = FirebaseDefaultTopicBuilder.FormatReportTimezoneOffset(utcOffset);
                // 等待国家码期间推送令牌可能刷新；发送前重新读取槽位最新值，避免提交等待前的旧令牌覆盖设备绑定。
                string pushToken = (await FetchDataAsync(SDKDataKeys.FirebasePushToken, default)) as string ?? string.Empty;
                string instanceId = (await FetchDataAsync(SDKDataKeys.FirebaseAnalyticsInstanceId, default)) as string ?? string.Empty;
                m_ReportNetService.Async(m_RuntimeConfig.ReportCmdName, pushToken, instanceId, country, timezoneOffset).Forget();
            }
            catch (OperationCanceledException)
            {
            }
            catch (Exception ex)
            {
                Log.Error(LogTag.Firebase, $"ReportOnLoginAsync 上报异常：{ex}");
            }
        }
#endif
    }
}
#endif
