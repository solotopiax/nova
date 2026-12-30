/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  FacebookPlugin.Methods.cs
 * author:    yingzheng
 * created:   2026/4/20
 * descrip:   FacebookPlugin 非公开方法
 ***************************************************************/

using System;
using System.Threading;
using Cysharp.Threading.Tasks;
using NovaFramework.Runtime;

namespace NovaFramework.SDK.Facebook
{
    /// <summary>
    /// FacebookPlugin 非公开方法分部类。
    /// </summary>
    public sealed partial class FacebookPlugin
    {
        /// <summary>
        /// 异步初始化 Facebook SDK。
        /// </summary>
        /// <param name="config">SDK 配置。</param>
        /// <param name="ct">取消令牌。</param>
        protected override async UniTask OnInitializeAsync(ISDKPluginConfig config, CancellationToken ct)
        {
            m_RuntimeConfig = config as FacebookPluginConfig ?? new FacebookPluginConfig();
            int avatarSize = m_RuntimeConfig.AvatarSize > 0 ? m_RuntimeConfig.AvatarSize : FacebookPluginConfig.DefaultAvatarSize;

            m_GraphService = new FacebookGraphService();
            m_ProfileService = new FacebookProfileService(this, m_GraphService, avatarSize);
            m_FriendsService = new FacebookFriendsService(m_ProfileService, m_GraphService);
            m_ShareService = new FacebookShareService();
            m_AuthService = new FacebookAuthService();

            await m_AuthService.InitializeAsync(ct);
            ct.ThrowIfCancellationRequested();

            SetLoginState(new FacebookUserData(m_AuthService.CurrentUserId, m_AuthService.CurrentAccessToken));
#if (UNITY_ANDROID || UNITY_IOS) && !UNITY_EDITOR
            if (m_RuntimeConfig.EnableIdentifierReport)
                m_ReportNetService = new FacebookReportNetService(m_RuntimeConfig.ReportCmdName);
#endif
            Log.Debug(LogTag.Facebook, $"插件初始化完成：恢复登录态={IsLoggedIn}，自动下载头像={m_RuntimeConfig.AutoDownloadAvatarOnLogin}，头像尺寸={avatarSize}。");
        }

        /// <summary>
        /// 异步释放 Facebook SDK 插件。
        /// </summary>
        /// <param name="ct">取消令牌。</param>
        protected override UniTask OnDisposeAsync(CancellationToken ct)
        {
            Log.Debug(LogTag.Facebook, "释放插件：清除本地服务与登录缓存，不执行原厂登出。");
            m_ReportNetService?.Dispose();
            m_ReportNetService = null;
            SetLoginState(null);
            m_AuthService = null;
            m_ProfileService = null;
            m_FriendsService = null;
            m_ShareService = null;
            m_GraphService = null;
            m_RuntimeConfig = null;
            return UniTask.CompletedTask;
        }

        /// <summary>
        /// 构造失败登录结果。
        /// </summary>
        /// <param name="provider">登录提供方。</param>
        /// <param name="errorMessage">错误信息。</param>
        /// <returns>失败结果。</returns>
        private static AuthResult BuildFailedAuthResult(string provider, string errorMessage)
        {
            return new AuthResult
            {
                Success = false,
                Provider = string.IsNullOrEmpty(provider) ? ProviderName : provider,
                ErrorMessage = errorMessage
            };
        }

        /// <summary>
        /// 更新登录状态。
        /// </summary>
        /// <param name="userData">用户数据。</param>
        /// <param name="provider">第三方登录提供方名称。</param>
        private void SetLoginState(FacebookUserData userData, string provider = null)
        {
            m_CurrentUserData = userData;
            if (!string.IsNullOrEmpty(userData?.UserId))
            {
                PublishData(SDKDataKeys.OpenId, userData.UserId);
                PublishData(SDKDataKeys.ThirdLoginProvider, string.IsNullOrEmpty(provider) ? ProviderName : provider);
            }
        }

        /// <summary>
        /// 尝试下载头像。
        /// </summary>
        /// <param name="ct">取消令牌。</param>
        private async UniTask TryDownloadCurrentAvatarAsync(CancellationToken ct)
        {
            if (m_ProfileService == null || string.IsNullOrEmpty(m_CurrentUserData?.UserId))
            {
                return;
            }

            try
            {
                string avatarPath = await m_ProfileService.DownloadAvatarAsync(m_CurrentUserData.UserId, ct);
                m_CurrentUserData = m_CurrentUserData?.WithAvatarPath(avatarPath);
                if (string.IsNullOrEmpty(avatarPath))
                    Log.Warning(LogTag.Facebook, "登录后自动下载头像未取得文件，请查看 Graph 请求日志。");
            }
            catch (Exception ex)
            {
                Log.Warning(LogTag.Facebook, $"头像自动下载未完成：error={(ex.Message.Length > 240 ? ex.Message.Substring(0, 237) + "..." : ex.Message)}。");
            }
        }

        /// <summary>
        /// 游戏账号就绪后同步 App Events 用户并独立上报游戏服，无需玩家登录 Facebook。
        /// </summary>
        /// <param name="userId">游戏服确认的用户标识。</param>
        /// <param name="sessionId">当前登录会话，用于取消切号前的采集和发送。</param>
        public void OnSDKLogin(string userId, long sessionId)
        {
            m_ReportNetService?.Login(userId, sessionId);
            SetUserId(userId);
        }

        /// <summary>
        /// 游戏登出或换号时终止当前账号的待发请求。
        /// </summary>
        public void OnSDKLoginSessionEnded(long sessionId) => m_ReportNetService?.EndSession();
    }
}
