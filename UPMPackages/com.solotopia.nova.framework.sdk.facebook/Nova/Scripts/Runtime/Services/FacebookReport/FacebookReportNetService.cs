/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  FacebookReportNetService.cs
 * author:    Solotopia
 * created:   2026/12/22
 * descrip:   游戏登录会话内独立同步 Facebook 转化资料
 ***************************************************************/

using System;
using System.Threading;
using Cysharp.Threading.Tasks;
using NovaFramework.Runtime;
using NovaFramework.SDK.Facebook.Runtime;
using UnityEngine;

#if UNITY_EDITOR
[assembly: System.Runtime.CompilerServices.InternalsVisibleTo("NovaFramework.Runtime.Tests.Editor")]
#endif

namespace NovaFramework.SDK.Facebook
{
    /// <summary>
    /// 按游戏会话串行同步安装资料。上报失败不影响登录，也不触发广告收益事件。
    /// </summary>
    internal sealed class FacebookReportNetService : IDisposable
    {
        private readonly Func<bool?, CancellationToken, UniTask<PbNetReportFacebookReq>> m_Read;
        private readonly Func<PbNetReportFacebookReq, CancellationToken, UniTask<bool>> m_Send;
        private CancellationTokenSource m_Session;
        private long m_SessionId;
        private string m_UserId;
        private bool? m_GameChoice;
        private PbNetReportFacebookReq m_LastSent;
        private bool m_Reporting;
        private bool m_RefreshPending;

        /// <summary>
        /// 沿用游戏服公共请求头、指令路由及现有网络发送流程。
        /// </summary>
        internal FacebookReportNetService(string command)
            : this((choice, ct) => FacebookReportDevice.ReadAsync(command, choice, ct), (request, ct) => SendAsync(command, request, ct)) { }

        /// <summary>
        /// 分别接收设备采集和网络发送操作，所有会话检查在二者之间执行。
        /// </summary>
        internal FacebookReportNetService(Func<bool?, CancellationToken, UniTask<PbNetReportFacebookReq>> read,
            Func<PbNetReportFacebookReq, CancellationToken, UniTask<bool>> send)
        {
            m_Read = read;
            m_Send = send;
        }

        /// <summary>
        /// 每次游戏登录独立上报，切号先终止旧会话，避免旧资料配上新账号。
        /// </summary>
        internal void Login(string userId, long sessionId)
        {
            if (m_Session != null && m_SessionId == sessionId && m_UserId == userId) return;
            if (m_Session != null)
            {
                // 同一用户刷新游戏登录会话时保留其明确选择，切号或登出必须丢弃。
                bool? choice = m_UserId == userId ? m_GameChoice : null;
                EndSession();
                m_GameChoice = choice;
            }
            if (string.IsNullOrWhiteSpace(userId)) return;
            m_Session = new CancellationTokenSource();
            m_UserId = userId;
            m_SessionId = sessionId;
            Application.focusChanged += OnFocusChanged;
            Refresh();
        }

        /// <summary>
        /// 游戏可在登录前提供当前选择，或在用户修改隐私设置时立即同步。
        /// </summary>
        internal void SetApplicationTrackingEnabled(bool enabled)
        {
            m_GameChoice = enabled;
            Refresh();
        }

        /// <summary>
        /// 从系统设置返回后重新读取隐私状态，只发送有变化的资料。
        /// </summary>
        private void OnFocusChanged(bool focused)
        {
            if (focused) Refresh();
        }

        /// <summary>
        /// 合并采集期间的连续通知，发送中的请求结束后再更新，防止旧授权覆盖新授权。
        /// </summary>
        internal void Refresh()
        {
            if (m_Session == null) return;
            m_RefreshPending = true;
            if (!m_Reporting) ReportAsync(m_Session.Token).Forget();
        }

        /// <summary>
        /// 采集结束时复核当前身份，只有游戏服确认成功才记为已同步。
        /// </summary>
        private async UniTask ReportAsync(CancellationToken ct)
        {
            m_Reporting = true;
            try
            {
                while (m_RefreshPending && !ct.IsCancellationRequested)
                {
                    m_RefreshPending = false;
                    var request = await m_Read(m_GameChoice, ct);
                    ct.ThrowIfCancellationRequested();
                    if (m_RefreshPending || request == null) continue;
                    if (request.Head?.Uid != m_UserId)
                    {
                        Log.Warning(LogTag.Facebook, "游戏服账号与当前登录会话不一致，已跳过转化资料上报。");
                        continue;
                    }
                    // 生成的 Equals 对可选布尔值不区分缺失与显式 false。
                    if (request.Equals(m_LastSent) &&
                        request.HasApplicationTrackingEnabled == m_LastSent.HasApplicationTrackingEnabled) continue;
                    if (await m_Send(request, ct) && !ct.IsCancellationRequested)
                        m_LastSent = request;
                }
            }
            catch (OperationCanceledException) when (ct.IsCancellationRequested) { }
            catch (Exception ex)
            {
                // 原生异常和请求详情可能含设备标识，不写入日志。
                Log.Warning(LogTag.Facebook, $"转化资料未同步，异常类型为 {ex.GetType().Name}。");
            }
            finally
            {
                if (!ct.IsCancellationRequested)
                {
                    m_Reporting = false;
                    // 异常结束时也处理期间收到的授权变更，避免一直保留旧授权。
                    if (m_RefreshPending) Refresh();
                }
            }
        }

        /// <summary>
        /// 通过包声明的独立指令发送完整快照，响应只使用公共头。
        /// </summary>
        private static async UniTask<bool> SendAsync(string command, PbNetReportFacebookReq request, CancellationToken ct)
        {
            var row = Nova.Network?.ResolveNetCmdRow(command);
            if (row == null) return false;
            var response = await NetService.SendAsync(row, request, PbNetReportFacebookResp.Parser, ct);
            if (response?.IsSuccess == true) return true;
            Log.Warning(LogTag.Facebook, $"转化资料上报失败，错误码为 {response?.ErrorCode}。");
            return false;
        }

        /// <summary>
        /// 登出时停止监听、取消旧请求并释放当前用户的设备快照。
        /// </summary>
        internal void EndSession()
        {
            Application.focusChanged -= OnFocusChanged;
            var old = m_Session;
            m_Session = null;
            m_UserId = null;
            m_GameChoice = null;
            m_LastSent = null;
            m_RefreshPending = false;
            m_Reporting = false;
            old?.Cancel();
            old?.Dispose();
        }

        /// <summary>
        /// 随 Facebook 插件释放，停止未完成的上报。
        /// </summary>
        public void Dispose() => EndSession();
    }
}
