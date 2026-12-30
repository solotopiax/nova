/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  AdPrivacyPlugin.Methods.cs
 * author:    Solotopia
 * created:   2026/12/11
 * descrip:   移动广告隐私插件的生命周期和内部流程
 ***************************************************************/

using System;
using System.Threading;
using Cysharp.Threading.Tasks;
using NovaFramework.Runtime;

namespace NovaFramework.SDK.AdPrivacy.Runtime
{
    /// <summary>
    /// 实现移动广告隐私插件的初始化、授权展示和释放。
    /// </summary>
    public sealed partial class AdPrivacyPlugin
    {
        /// <summary>
        /// 依次更新 UMP、完成本次展示并判断 iOS 跟踪授权，最后同步广告请求许可。
        /// </summary>
        /// <param name="ct">当前插件生命周期的取消令牌。</param>
        /// <returns>本轮流程清理完成时结束的任务。</returns>
        private async UniTask RunStartupAsync(CancellationToken ct)
        {
            m_Running = true;
            m_MayRetryOnFocus = false;
            m_RetryTrackingOnFocus = false;
            m_StartupCompleted = false;
            m_OutsideTargetStatus = null;
            m_BusinessPromptInterrupted = false;
            // 启动表单和 ATT 结算后再通知页面，避免用户点击时仍有其他原生流程占用入口。
            bool? optionsRequired = null;
            try
            {
                m_Record.Load();
                // 更新失败不恢复旧 UMP 快照。名单外仍应等待本次业务页正常关闭。
                bool updated = await RunStartupUmpAsync("更新同意信息", m_Platform.UpdateAsync, ct);
                ct.ThrowIfCancellationRequested();
                // 缺少本轮快照时只有明确的名单外地区有普通提示资格。
                UmpSnapshot? initial = updated ? ReadStartupSnapshot() : null;
                optionsRequired = initial?.RequiresPrivacyOptions;
                var presentation = await PresentStartupAsync(initial, ct);
                ct.ThrowIfCancellationRequested();
                if (presentation == StartupPresentation.Interrupted) return;

                // 读取失败也属于明确错误。不能用上次的 UMP 状态恢复设置入口或广告资格。
                UmpSnapshot? result = presentation == StartupPresentation.Completed ? ReadStartupSnapshot() : null;
                if (result.HasValue)
                {
                    optionsRequired = result.Value.RequiresPrivacyOptions;
                    // 按需入口只有确实取得选择时才消耗尚未使用的展示机会。
                    if (result.Value.Status == UmpStatus.Obtained && m_Record.State == PrePromptDisplayState.Available)
                        m_Record.Set(PrePromptDisplayState.Consumed);
                }
                m_StartupCompleted = await CompleteAuthorizationAsync(result, ct);
                m_MayRetryOnFocus = !m_StartupCompleted;
            }
            catch (OperationCanceledException) when (ct.IsCancellationRequested)
            {
                // 生命周期已结束，旧回调没有资格打开广告入口。
            }
            catch (Exception ex)
            {
                Log.Warning(LogTag.AD, $"广告隐私启动本轮结束：{ex.GetType().Name}。");
            }
            finally
            {
                SetPrivacyOptionsRequirement(optionsRequired);
                SetAdPermission(m_StartupCompleted, finishStartup: true);
            }
        }

        /// <summary>
        /// 读取本次更新或展示后的官方状态。原生读取错误与成功返回 Unknown 分开处理。
        /// </summary>
        /// <returns>读取失败时为空，不使用历史快照补全。</returns>
        private UmpSnapshot? ReadStartupSnapshot()
        {
            try { return m_Platform.ReadSnapshot(); }
            catch (Exception ex)
            {
                Log.Warning(LogTag.AD, $"UMP 读取失败，按操作错误结束本轮。{ex.GetType().Name}。");
                return null;
            }
        }

        /// <summary>
        /// 按本轮展示路径和最新选择判断 ATT，首次请求和恢复前台时共用同一规则。
        /// </summary>
        /// <param name="snapshot">最新读取的 UMP 和 TCF 状态。</param>
        /// <returns>是否检查系统权限。仍需等待表单时为空。</returns>
        private bool? EvaluateTrackingRequest(UmpSnapshot snapshot)
        {
            // 只有支持 ATT 的平台需要记录系统授权判定，不输出同意串或设备标识。
            bool? request = AdPrivacyRules.ShouldRequestTracking(snapshot, m_OutsideTargetStatus);
            if (m_Platform is not ITrackingAuthorizationPlatform) return request;

            // 这里尚未调用苹果接口，不能以此判断系统是否实际弹窗。
            string decision = request switch
            {
                null => "等待 UMP 选择",
                true => "检查系统权限",
                false when snapshot.PurposeOne == false => "跳过，目的 1 明确拒绝",
                _ => "跳过，缺少有效的目的 1 同意",
            };
            Log.Debug(LogTag.AD, $"广告隐私 ATT 判定：UMP={snapshot.Status}，名单外路径={m_OutsideTargetStatus.HasValue}，" +
                $"GDPR 标记={snapshot.GdprApplies?.ToString() ?? "未知"}，结果={decision}。");
            return request;
        }

        /// <summary>
        /// 等待适用的系统授权操作结束。ATT 结果只影响跟踪，不决定是否可以启动广告。
        /// </summary>
        /// <param name="snapshot">本轮 UMP 结果，操作明确失败或超时时为空。</param>
        /// <param name="ct">取消时禁止放行广告。</param>
        /// <returns>只有 UMP 正常返回但仍待选择时才需要继续等待。</returns>
        private async UniTask<bool> CompleteAuthorizationAsync(UmpSnapshot? snapshot, CancellationToken ct)
        {
            ct.ThrowIfCancellationRequested();
            // 明确错误直接结束本轮。不能根据旧的 TCF 记录发起 ATT，正常返回但仍待选择时继续等待。
            if (!snapshot.HasValue)
            {
                if (m_Platform is ITrackingAuthorizationPlatform)
                    Log.Debug(LogTag.AD, "UMP 操作失败，本轮跳过 ATT，继续启动广告。");
                return true;
            }

            // 正常回包仍需区分等待表单、跳过 ATT 和进入系统权限检查。
            bool? request = EvaluateTrackingRequest(snapshot.Value);
            if (!request.HasValue) return false;
            if (!request.Value || m_Platform is not ITrackingAuthorizationPlatform tracking) return true;

            try
            {
                await WaitForPresentationAsync(ct);
                if (!await tracking.RequestTrackingIfUndeterminedAsync(ct))
                {
                    ct.ThrowIfCancellationRequested();
                    m_RetryTrackingOnFocus = true;
                    Log.Debug(LogTag.AD, "ATT 仍未决定，继续启动广告，恢复前台时再检查一次。");
                }
            }
            catch (Exception ex) when (!ct.IsCancellationRequested)
            {
                Log.Warning(LogTag.AD, $"系统跟踪授权检查未完成，继续启动广告。{ex.GetType().Name}。");
            }
            ct.ThrowIfCancellationRequested();
            return true;
        }

        /// <summary>
        /// 恢复前台时核对最新选择并补请求 ATT。此时首轮已结束，不更改广告许可或重跑 UMP。
        /// </summary>
        /// <param name="tracking">负责在展示前检查 iOS 实际授权状态的原生平台。</param>
        /// <param name="ct">插件释放时取消本次等待。</param>
        /// <returns>完成本次检查或系统回调后结束的任务。</returns>
        private async UniTask RetryTrackingAsync(ITrackingAuthorizationPlatform tracking, CancellationToken ct)
        {
            m_Running = true;
            try
            {
                // 沿用本轮地区判定，但不复用首次申请时的选择，防止改选后再次申请。
                UmpSnapshot current = m_Platform.ReadSnapshot();
                if (EvaluateTrackingRequest(current) != true) return;
                await tracking.RequestTrackingIfUndeterminedAsync(ct);
            }
            catch (OperationCanceledException) when (ct.IsCancellationRequested)
            {
                // 插件释放后不再处理系统回调。
            }
            catch (Exception ex)
            {
                Log.Warning(LogTag.AD, $"恢复前台时补请求 ATT 失败：{ex.GetType().Name}。");
            }
            finally
            {
                m_Running = false;
            }
        }

        /// <summary>
        /// 按 UMP 状态展示本次所需的业务预弹框和官方表单，并维护共用的展示记录。
        /// </summary>
        /// <param name="initial">本次更新成功后读取的 UMP 状态，更新失败时为空。</param>
        /// <param name="ct">当前插件生命周期的取消令牌。</param>
        /// <returns>本次是否完成展示，或在哪个阶段中断。</returns>
        private async UniTask<StartupPresentation> PresentStartupAsync(UmpSnapshot? initial, CancellationToken ct)
        {
            // 未取得新快照时按未知处理，禁止使用上一轮用户数据推断是否已同意。
            UmpSnapshot snapshot = initial.GetValueOrDefault();
            if (m_Record.State == PrePromptDisplayState.Available && snapshot.Status == UmpStatus.Obtained)
                m_Record.Set(PrePromptDisplayState.Consumed);

            // 只读取一次本轮网络国家码。迟到的启动查询或业务回包不会改变已选路径。
            string country = Nova.Network != null ? Nova.Network.CountryCode : string.Empty;
            // 仅使用原生平台已确认对本机生效的模拟地区。
            var debug = m_Platform.EffectiveDebugGeography;
            // 本轮展示路径与 UMP 原始状态分开保存。
            StartupPrivacyPath path = AdPrivacyRules.SelectStartupPath(snapshot, country, debug);
            m_OutsideTargetStatus = path == StartupPrivacyPath.OutsideTarget ? initial?.Status : null;
            // 日志只记录展示条件，不输出设备标识或原始同意数据。
            bool showPrompt = AdPrivacyRules.ShouldShowPrePrompt(path, m_Config.ShowPrePrompt,
                m_Config.ShowPrePromptBeforeGdpr, m_Record.State);
            Log.Debug(LogTag.AD, $"广告隐私预弹判定：网络国家={(string.IsNullOrEmpty(country) ? "未知" : country)}，模拟地区={debug}，" +
                $"更新成功={initial.HasValue}，UMP={snapshot.Status}，表单可用={snapshot.FormAvailable}，路径={path}，总开关={m_Config.ShowPrePrompt}，" +
                $"GDPR 前置={m_Config.ShowPrePromptBeforeGdpr}，展示记录={m_Record.State}，计划预弹={showPrompt}。");
            if (path == StartupPrivacyPath.GdprForm && !await RunStartupUmpAsync("预加载表单", m_Platform.LoadFormAsync, ct))
                return StartupPresentation.FailedBeforePresentation;

            // 关闭业务页仍须处理官方表单，实际展示的 GDPR 页照常消耗首次机会。
            if (showPrompt)
            {
                await WaitForPresentationAsync(ct);
                if (!await PresentBusinessPromptAsync(ct)) return StartupPresentation.Interrupted;
            }

            if (path != StartupPrivacyPath.GdprForm && path != StartupPrivacyPath.OtherForm)
                return initial.HasValue ? StartupPresentation.Completed : StartupPresentation.FailedBeforePresentation;

            await WaitForPresentationAsync(ct);
            if (path == StartupPrivacyPath.OtherForm)
            {
                return await PresentStartupFormAsync(UmpForm.Required, ct);
            }

            // 只有尚未展示过的安装才写入待确认记录，覆盖表单打开后的异常退出。
            bool pending = m_Record.State == PrePromptDisplayState.Available;
            if (pending) m_Record.Set(PrePromptDisplayState.UmpPresentationPending);
            // 根据已加载表单的关闭结果确认或撤销待确认记录。
            var result = await PresentStartupFormAsync(UmpForm.Loaded, ct);
            if (result == StartupPresentation.Completed)
                m_Record.Set(PrePromptDisplayState.Consumed);
            else if (pending)
                m_Record.Set(PrePromptDisplayState.Available);
            return result;
        }

        /// <summary>
        /// 在业务界面实际可见时保存首次展示记录，并等待项目关闭界面。
        /// </summary>
        /// <param name="ct">当前插件生命周期的取消令牌。</param>
        /// <returns>项目已报告界面可见且正常关闭时返回 true。</returns>
        private async UniTask<bool> PresentBusinessPromptAsync(CancellationToken ct)
        {
            // 异步调用结束后拒绝迟到的可见通知。
            m_BusinessPromptInterrupted = true;
            bool active = true;
            // 同一次界面只记录一次可见回执。
            bool shown = false;
            try
            {
                await m_Presenter(() =>
                {
                    if (!active || shown || ct.IsCancellationRequested) return;
                    if (!PlayerLoopHelper.IsMainThread)
                        throw new InvalidOperationException("业务预弹框必须在 Unity 主线程报告展示。");
                    shown = true;
                    m_Record.Set(PrePromptDisplayState.Consumed);
                }, ct).AttachExternalCancellation(ct);
                await UniTask.SwitchToMainThread(ct);
                m_BusinessPromptInterrupted = !shown;
                return shown;
            }
            catch (OperationCanceledException) when (ct.IsCancellationRequested)
            {
                await UniTask.SwitchToMainThread();
                throw;
            }
            catch (Exception ex)
            {
                await UniTask.SwitchToMainThread();
                Log.Warning(LogTag.AD, $"广告隐私业务预弹框中断，广告保持等待。{ex.Message}");
                return false;
            }
            finally
            {
                active = false;
                m_MayRetryOnFocus = !shown && !ct.IsCancellationRequested;
            }
        }

        /// <summary>
        /// 只在界面可见性实际变化时通知页面，避免把入口要求当成广告许可或国家标记。
        /// </summary>
        /// <param name="required">需要、无需或尚无法确认入口。</param>
        private void SetPrivacyOptionsRequirement(bool? required)
        {
            // 保留修改前的可见性，用于抑制重复刷新。
            bool previous = RequiresPrivacyOptions;
            m_PrivacyOptionsRequired = m_Disposed ? null : required;
            if (previous != RequiresPrivacyOptions)
                AdPrivacy.NotifyPrivacyOptionsRequirement(RequiresPrivacyOptions);
        }

        /// <summary>
        /// 展示官方隐私选项并重新读取 UMP 状态，按本次选择更新广告许可。
        /// </summary>
        /// <param name="ct">当前插件生命周期的取消令牌。</param>
        /// <returns>官方表单正常关闭时返回 true。</returns>
        private async UniTask<bool> ShowPrivacyOptionsCoreAsync(CancellationToken ct)
        {
            // 保存进入设置页前的广告许可，供表单打开失败时恢复。
            bool wasAllowed = CanRequestAds;
            // 标记官方表单是否已正常关闭，再据此处理后续异常。
            bool completed = false;
            try
            {
                // 保留调整前的同意状态，用于识别已有广告库存是否受影响。
                UmpSnapshot before = m_Platform.ReadSnapshot();
                SetAdPermission(false);
                try
                {
                    completed = await m_Platform.PresentAsync(UmpForm.PrivacyOptions, ct);
                }
                catch (UmpOperationException error)
                {
                    // 展示失败仍要重新比对用户选择，避免因报告厂商错误码而恢复旧库存。
                    Log.Warning(LogTag.AD, $"UMP 隐私选项失败，平台={UnityEngine.Application.platform}，原生错误码={error.Code}。");
                }
                ct.ThrowIfCancellationRequested();
                // 以官方表单关闭后的最新状态判断设置入口和广告许可。
                UmpSnapshot after = m_Platform.ReadSnapshot();
                SetPrivacyOptionsRequirement(after.RequiresPrivacyOptions);
                if (completed && after.Status == UmpStatus.Obtained)
                    m_Record.Set(PrePromptDisplayState.Consumed);

                // MAX 的全屏缓存没有统一丢弃入口，选择变化后让下一次启动重新建立库存。
                if (m_StartupCompleted &&
                    ((completed && string.IsNullOrEmpty(after.ConsentFingerprint)) ||
                     !string.Equals(before.ConsentFingerprint, after.ConsentFingerprint, StringComparison.Ordinal) ||
                     before.GdprApplies != after.GdprApplies || before.PurposeOne != after.PurposeOne))
                {
                    m_AdsSuspendedForThisSession = true;
                }

                // 首次仍在等 UMP 的用户可通过设置页完成选择。已启动过的渠道保留库存隔离，不重跑授权。
                if (completed && !m_StartupCompleted && m_MayRetryOnFocus && !m_BusinessPromptInterrupted &&
                    !m_AdsSuspendedForThisSession)
                {
                    m_StartupCompleted = await CompleteAuthorizationAsync(after, ct);
                    m_MayRetryOnFocus = !m_StartupCompleted;
                }
                SetAdPermission(completed || wasAllowed);
                return completed;
            }
            catch (OperationCanceledException) when (ct.IsCancellationRequested)
            {
                return false;
            }
            catch (Exception ex)
            {
                Log.Warning(LogTag.AD, $"广告隐私选项结束异常：{ex.GetType().Name}。");
                if (!completed) SetAdPermission(wasAllowed);
                return false;
            }
            finally
            {
                // 设置表单失败或用户改选后，不能沿用此前的 ATT 补请求机会。
                if (!completed || m_AdsSuspendedForThisSession) m_RetryTrackingOnFocus = false;
                m_OptionsOpen = false;
            }
        }

        /// <summary>
        /// 区分原生展示前拒绝执行与展示调用报错。用户阅读时间不受网络超时限制。
        /// </summary>
        /// <param name="form">已预加载或按需展示的表单。</param>
        /// <param name="ct">插件生命周期令牌。</param>
        /// <returns>原生入口未就绪、展示失败或成功结束。</returns>
        private async UniTask<StartupPresentation> PresentStartupFormAsync(UmpForm form, CancellationToken ct)
        {
            try
            {
                bool completed = await m_Platform.PresentAsync(form, ct);
                ct.ThrowIfCancellationRequested();
                if (completed) return StartupPresentation.Completed;
                Log.Warning(LogTag.AD, $"UMP 表单未进入原生展示，平台={UnityEngine.Application.platform}，类型={form}。");
                return StartupPresentation.FailedBeforePresentation;
            }
            catch (Exception ex) when (!ct.IsCancellationRequested)
            {
                string reason = ex is UmpOperationException error ? $"原生错误码={error.Code}" : ex.GetType().Name;
                Log.Warning(LogTag.AD, $"UMP 原生表单调用失败，平台={UnityEngine.Application.platform}，类型={form}，原因={reason}。");
                return StartupPresentation.PresentationFailed;
            }
        }

        /// <summary>
        /// 仅对 UMP 更新和独立加载限制网络等待时间。
        /// </summary>
        /// <param name="stage">可在设备日志中检索的操作阶段。</param>
        /// <param name="operation">本次要执行的原生 UMP 操作。</param>
        /// <param name="ct">插件生命周期令牌。</param>
        /// <returns>原生操作是否成功，调用方根据展示阶段处理后续授权。</returns>
        private async UniTask<bool> RunStartupUmpAsync(string stage, Func<CancellationToken, UniTask<bool>> operation, CancellationToken ct)
        {
            // 仅对更新和独立预加载限制网络等待时间。
            using var network = CancellationTokenSource.CreateLinkedTokenSource(ct);
            // 原生回调可能晚于超时，取消后的回执不能覆盖本轮结果。
            using var timeout = network.CancelAfterSlim(c_UmpNetworkTimeoutMs, DelayType.Realtime);
            // 原生未提供错误码时，只记录可确定的失败类别。
            string reason = "原生操作未完成";
            try
            {
                // 平台可能在收到取消后仍交付回调。
                bool succeeded = await operation(network.Token);
                ct.ThrowIfCancellationRequested();
                if (succeeded && !network.IsCancellationRequested) return true;
            }
            catch (OperationCanceledException) when (network.IsCancellationRequested && !ct.IsCancellationRequested)
            {
                // 网络超时统一在主线程报告，生命周期取消由外层处理。
            }
            catch (Exception ex) when (!ct.IsCancellationRequested)
            {
                reason = ex is UmpOperationException error ? $"原生错误码={error.Code}" : ex.GetType().Name;
            }

            await UniTask.SwitchToMainThread();
            ct.ThrowIfCancellationRequested();
            if (!m_Disposed)
            {
                if (network.IsCancellationRequested) reason = $"超时（{c_UmpNetworkTimeoutMs / 1000} 秒）";
                Log.Warning(LogTag.AD, $"UMP {stage}失败，平台={UnityEngine.Application.platform}，原因={reason}。");
            }
            return false;
        }

        /// <summary>
        /// 等待应用处于前台，再进入预弹框、官方表单或 ATT。
        /// </summary>
        /// <param name="ct">当前插件生命周期的取消令牌。</param>
        /// <returns>满足当前展示条件时完成的任务。</returns>
        private async UniTask WaitForPresentationAsync(CancellationToken ct)
        {
            if (!m_Platform.IsFocused)
                await UniTask.WaitUntil(() => m_Platform.IsFocused, cancellationToken: ct);
            ct.ThrowIfCancellationRequested();
        }

        /// <summary>
        /// 更新广告许可，唤醒正在等待的请求方，并通知已订阅的渠道。
        /// </summary>
        /// <param name="allowed">当前步骤是否允许恢复广告，仍须满足本轮启动结算与会话保护条件。</param>
        /// <param name="finishStartup">本次是否同时结算启动流程并唤醒首轮等待方。</param>
        private void SetAdPermission(bool allowed, bool finishStartup = false)
        {
            allowed = allowed && m_StartupCompleted && !m_Disposed && !m_AdsSuspendedForThisSession && !m_BusinessPromptInterrupted;
            // 只有实际发生变化时才通知广告渠道。
            bool changed = CanRequestAds != allowed;
            // 完成源可能同步进入设置页或释放插件，先发布属性并保留本批等待者的身份。
            var waiters = m_AdPermission;
            CanRequestAds = allowed;
            if (changed && !allowed) m_AdPermission = new UniTaskCompletionSource();
            if (finishStartup)
            {
                m_Running = false;
                m_FirstFlow.TrySetResult();
            }

            if (!changed) return;
            if (allowed) waiters.TrySetResult();
            if (CanRequestAds != allowed || AdRequestEligibilityChanged == null) return;
            // 逐个通知渠道，单个订阅方的异常不会打断其余回调。
            foreach (Delegate listener in AdRequestEligibilityChanged.GetInvocationList())
            {
                if (CanRequestAds != allowed) break;
                try { ((Action<bool>)listener)(allowed); }
                catch (Exception ex) { Log.Warning(LogTag.AD, $"广告隐私通知异常：{ex.GetType().Name}。"); }
            }
        }
    }
}
