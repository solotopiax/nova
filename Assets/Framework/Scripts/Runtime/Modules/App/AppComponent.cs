/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  AppComponent.cs
 * author:    taoye
 * created:   2026/5/19
 * descrip:   App 组件
 ***************************************************************/

using System;
using System.Threading;
using Cysharp.Threading.Tasks;
using UnityEngine;

namespace NovaFramework.Runtime
{
    /// <summary>
    /// App 组件。
    /// 桥接 IAppManager，向 Procedure 层暴露大版本检查、APK 下载、跳商店与启动配置加载能力。
    /// </summary>
    [DisallowMultipleComponent]
    public sealed partial class AppComponent : FrameworkComponent, ISerializationCallbackReceiver
    {
        /// <summary>序列化时保留当前列表，不回填已消费的旧字段，允许用户清空列表。</summary>
        void ISerializationCallbackReceiver.OnBeforeSerialize() { }

        /// <summary>将旧预制体和场景中的三个单值分别迁入列表，不在序列化线程访问 Unity API。</summary>
        void ISerializationCallbackReceiver.OnAfterDeserialize()
        {
            HttpFallbackUrls.Migrate(ref m_AppDownloadCheckUrlFallbackDebug, ref m_AppDownloadCheckUrlFallbacksDebug);
            HttpFallbackUrls.Migrate(ref m_AppDownloadCheckUrlFallbackRelease, ref m_AppDownloadCheckUrlFallbacksRelease);
            HttpFallbackUrls.Migrate(ref m_FallbackDownloadUrl, ref m_FallbackDownloadUrls);
        }

        /// <summary>
        /// 唤醒：反射创建 IAppManager。
        /// </summary>
        protected override void Awake()
        {
            base.Awake();
            m_AppManager = Util.TypeCreator.Create<IAppManager>(m_CurManagerTypeName);
            if (m_AppManager == null)
            {
                throw new InvalidOperationException("AppManager 无效。");
            }
        }

        /// <summary>
        /// Start：初始化 Manager（Awake 已完成，可安全获取跨组件依赖）。
        /// </summary>
        private void Start()
        {
            string[] checkFallbacks = ResolveFallbackCheckUrls();
            string[] downloadFallbacks = FallbackDownloadUrls;
            m_AppManager.Initialize(new AppManagerConfig
            {
                EnableAppUpdate = EnableAppUpdate,
                AppDownloadCheckUrl = ResolvePrimaryCheckUrl(),
                AppDownloadCheckUrlFallback = HttpFallbackUrls.First(checkFallbacks, null),
                AppDownloadCheckUrlFallbacks = checkFallbacks,
                TimeoutSeconds = m_TimeoutSeconds,
                VersionCheckFallbackRoundCount = m_VersionCheckFallbackRoundCount,
                RetryRequestCount = m_RetryRequestCount,
                PreferLastSuccessfulHost = m_PreferLastSuccessfulHost,
                EnableUWRTracks = m_EnableUWRTracks,
                DownloadRoute = m_DownloadRoute,
                PrimaryDownloadUrl = m_PrimaryDownloadUrl,
                FallbackDownloadUrl = HttpFallbackUrls.First(downloadFallbacks, null),
                FallbackDownloadUrls = downloadFallbacks,
                AndroidStoreUrl = m_AndroidStoreUrl,
                AppStoreUrl = m_AppStoreUrl,
                UseRecommendedDownloadRule = m_UseRecommendedDownloadRule,
                UseForcedDownloadRule = m_UseForcedDownloadRule,
            });
        }

        /// <summary>
        /// 根据当前场景快照中的开发模式，解析当前应使用的主版本检查地址。
        /// </summary>
        private string ResolvePrimaryCheckUrl()
        {
            string template = DevelopMode == DevelopMode.Debug
                ? m_AppDownloadCheckUrlDebug
                : m_AppDownloadCheckUrlRelease;
            return ResolveCheckUrlTemplate(template);
        }

        /// <summary>
        /// 保留单值读取入口，返回当前模式下的首个备用版本检查地址。
        /// </summary>
        private string ResolveFallbackCheckUrl()
        {
            return HttpFallbackUrls.First(ResolveFallbackCheckUrls(), null);
        }

        /// <summary>仅解析当前模式的备用地址快照，不改写序列化的模板内容。</summary>
        private string[] ResolveFallbackCheckUrls()
        {
            string[] urls = DevelopMode == DevelopMode.Debug
                ? HttpFallbackUrls.Values(m_AppDownloadCheckUrlFallbacksDebug, m_AppDownloadCheckUrlFallbackDebug)
                : HttpFallbackUrls.Values(m_AppDownloadCheckUrlFallbacksRelease, m_AppDownloadCheckUrlFallbackRelease);
            for (int i = 0; i < urls.Length; i++)
                urls[i] = ResolveCheckUrlTemplate(urls[i]);
            return urls;
        }

        /// <summary>
        /// 按启动期快照替换版本检查 URL 中的平台、渠道、包名与应用版本占位符。
        /// </summary>
        private string ResolveCheckUrlTemplate(string template)
        {
            return Util.UrlTemplate.Resolve(
                template,
                Util.UrlTemplate.ResolveRuntimePlatform(),
                m_Channel,
                m_DefaultPackageName,
                Application.version);
        }

        /// <summary>
        /// 检查 App 大版本，转发至 IAppManager.CheckAsync。
        /// </summary>
        /// <param name="ct">取消令牌。</param>
        /// <returns>App 版本检查结果。</returns>
        public UniTask<AppVersionResult> CheckAsync(CancellationToken ct = default)
        {
            return m_AppManager.CheckAsync(ct);
        }

        /// <summary>
        /// 记录用户主动放弃推荐更新。
        /// 内置 AppManager 会持久化当前时间；未实现可选扩展接口的自定义 Manager 保持兼容并跳过记录。
        /// </summary>
        public void RecordRecommendedDownloadDismissed()
        {
            if (m_AppManager is IRecommendedDownloadDismissalRecorder recorder)
            {
                recorder.RecordRecommendedDownloadDismissed();
                return;
            }

            Log.Warning(LogTag.App, "当前 IAppManager 未实现推荐更新放弃状态记录能力，后续启动仍会按原行为提示。");
        }

        /// <summary>
        /// 触发 APK 下载，转发至 IAppManager.DownloadAsync。
        /// </summary>
        /// <param name="ct">取消令牌。</param>
        /// <returns>下载完成的 APK 文件本地绝对路径；失败时 throw。</returns>
        public UniTask<string> DownloadAsync(CancellationToken ct = default)
        {
            return m_AppManager.DownloadAsync(ct);
        }

        /// <summary>
        /// 跳转应用商店，转发至 IAppManager.OpenStoreAsync。
        /// </summary>
        /// <param name="ct">取消令牌。</param>
        /// <returns>true 表示已成功打开商店；false 表示跳转失败。</returns>
        public UniTask<bool> OpenStoreAsync(CancellationToken ct = default)
        {
            return m_AppManager.OpenStoreAsync(ct);
        }
    }
}
