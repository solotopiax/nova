/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  AssetComponent.cs
 * author:    taoye
 * created:   2025/12/9
 * descrip:   资源组件
 ***************************************************************/

using System.Threading;
using Cysharp.Threading.Tasks;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace NovaFramework.Runtime
{
    /// <summary>
    /// 资源组件，对业务侧暴露 IAssetManager 的薄代理。
    /// </summary>
    [DisallowMultipleComponent]
    public sealed partial class AssetComponent : FrameworkComponent, ISerializationCallbackReceiver
    {
        /// <summary>保存时只持久化当前列表，不向旧字段回填已移除的地址。</summary>
        void ISerializationCallbackReceiver.OnBeforeSerialize() { }

        /// <summary>按用途和环境分别接收旧场景、预制体的备用地址，只操作本组件序列化数据。</summary>
        void ISerializationCallbackReceiver.OnAfterDeserialize()
        {
            HttpFallbackUrls.Migrate(ref m_StartupWhitelistUrlFallbackDebug, ref m_StartupWhitelistUrlFallbacksDebug);
            HttpFallbackUrls.Migrate(ref m_StartupWhitelistUrlFallbackRelease, ref m_StartupWhitelistUrlFallbacksRelease);
            HttpFallbackUrls.Migrate(ref m_StartupWhitelistMetadataRootUrlFallbackDebug, ref m_StartupWhitelistMetadataRootUrlFallbacksDebug);
            HttpFallbackUrls.Migrate(ref m_StartupWhitelistMetadataRootUrlFallbackRelease, ref m_StartupWhitelistMetadataRootUrlFallbacksRelease);
            HttpFallbackUrls.Migrate(ref m_HostServerUrlFallbackDebug, ref m_HostServerUrlFallbacksDebug);
            HttpFallbackUrls.Migrate(ref m_HostServerUrlFallbackRelease, ref m_HostServerUrlFallbacksRelease);
        }

        /// <summary>
        /// 唤醒：反射创建 IAssetManager。
        /// </summary>
        protected override void Awake()
        {
            base.Awake();

            m_AssetManager = Util.TypeCreator.Create<IAssetManager>(m_CurAssetManagerTypeName);
            if (m_AssetManager == null)
            {
                throw new System.InvalidOperationException("AssetManager 无效。");
            }
        }

        /// <summary>
        /// 开始：注入 Inspector 配置。
        /// </summary>
        private void Start()
        {
            m_AssetManager.Initialize(new AssetManagerConfig
            {
                EditorPlayMode = m_EditorPlayMode,
                RuntimePlayMode = m_RuntimePlayMode,
                WebGLAssetStrategy = m_WebGLAssetStrategy,
                Packages = m_Packages,
                DefaultPackageName = m_DefaultPackageName,
                AutoCleanupOnSceneUnload = m_AutoCleanupOnSceneUnload,
                EnableHotfix = m_EnableHotfix,
                EnableStartupWhitelist = m_EnableStartupWhitelist,
                StartupWhitelistUrl = ResolveStartupWhitelistUrl(),
                StartupWhitelistUrlFallback = ResolveStartupWhitelistUrlFallback(),
                StartupWhitelistUrlFallbacks = DevelopMode == DevelopMode.Debug
                    ? HttpFallbackUrls.Values(m_StartupWhitelistUrlFallbacksDebug, m_StartupWhitelistUrlFallbackDebug)
                    : HttpFallbackUrls.Values(m_StartupWhitelistUrlFallbacksRelease, m_StartupWhitelistUrlFallbackRelease),
                StartupWhitelistMetadataRootUrl = ResolveStartupWhitelistMetadataRootUrl(),
                StartupWhitelistMetadataRootUrlFallback = ResolveStartupWhitelistMetadataRootUrlFallback(),
                StartupWhitelistMetadataRootUrlFallbacks = DevelopMode == DevelopMode.Debug
                    ? HttpFallbackUrls.Values(m_StartupWhitelistMetadataRootUrlFallbacksDebug, m_StartupWhitelistMetadataRootUrlFallbackDebug)
                    : HttpFallbackUrls.Values(m_StartupWhitelistMetadataRootUrlFallbacksRelease, m_StartupWhitelistMetadataRootUrlFallbackRelease),
                StartupWhitelistFallbackRoundCount = m_StartupWhitelistFallbackRoundCount,
                StartupWhitelistRetryRequestCount = m_StartupWhitelistRetryRequestCount,
                StartupWhitelistPreferLastSuccessfulHost = m_StartupWhitelistPreferLastSuccessfulHost,
                StartupWhitelistEnableUWRTracks = m_StartupWhitelistEnableUWRTracks,
                StartupWhitelistCheckTimeout = m_StartupWhitelistCheckTimeout,
                QuitOnFailedOrCancel = QuitOnFailedOrCancel,
                MaxDownloadConcurrency = m_MaxDownloadConcurrency,
                FallbackRoundCount = m_FallbackRoundCount,
                RetryDownloadCount = m_RetryDownloadCount,
                PreferLastSuccessfulHost = m_PreferLastSuccessfulHost,
                EnableUWRTracks = m_EnableUWRTracks,
                CheckTimeout = m_CheckTimeout,
                ManifestRequestTimeout = m_ManifestRequestTimeout,
                WebGLBundleRequestTimeout = m_WebGLBundleRequestTimeout,
                IdleTimeout = m_IdleTimeout,
                HostServerUrl = ResolveHostServerUrl(),
                HostServerUrlFallback = ResolveHostServerUrlFallback(),
                HostServerUrlFallbacks = DevelopMode == DevelopMode.Debug
                    ? HttpFallbackUrls.Values(m_HostServerUrlFallbacksDebug, m_HostServerUrlFallbackDebug)
                    : HttpFallbackUrls.Values(m_HostServerUrlFallbacksRelease, m_HostServerUrlFallbackRelease),
                Channel = m_Channel,
                LaunchHotfixTags = m_LaunchHotfixTags,
                AutoClearUnusedCacheOnHotfix = m_AutoClearUnusedCacheOnHotfix,
            });
        }

        /// <summary>
        /// 根据当前场景快照中的开发模式，解析当前应使用的主机服务器地址。
        /// </summary>
        private string ResolveHostServerUrl()
        {
            return DevelopMode == DevelopMode.Debug
                ? m_HostServerUrlDebug
                : m_HostServerUrlRelease;
        }

        /// <summary>
        /// 根据当前场景快照中的开发模式，为旧版管理器保留首个备用主机服务器地址。
        /// </summary>
        private string ResolveHostServerUrlFallback()
        {
            return DevelopMode == DevelopMode.Debug
                ? HttpFallbackUrls.First(m_HostServerUrlFallbacksDebug, m_HostServerUrlFallbackDebug)
                : HttpFallbackUrls.First(m_HostServerUrlFallbacksRelease, m_HostServerUrlFallbackRelease);
        }

        /// <summary>
        /// 根据当前场景快照中的开发模式，解析启动白名单文件主地址。
        /// </summary>
        private string ResolveStartupWhitelistUrl()
        {
            return DevelopMode == DevelopMode.Debug
                ? m_StartupWhitelistUrlDebug
                : m_StartupWhitelistUrlRelease;
        }

        /// <summary>
        /// 根据当前场景快照中的开发模式，为旧版管理器保留首个启动白名单备用地址。
        /// </summary>
        private string ResolveStartupWhitelistUrlFallback()
        {
            return DevelopMode == DevelopMode.Debug
                ? HttpFallbackUrls.First(m_StartupWhitelistUrlFallbacksDebug, m_StartupWhitelistUrlFallbackDebug)
                : HttpFallbackUrls.First(m_StartupWhitelistUrlFallbacksRelease, m_StartupWhitelistUrlFallbackRelease);
        }

        /// <summary>
        /// 根据当前场景快照中的开发模式，解析白名单版本元数据根主地址。
        /// </summary>
        private string ResolveStartupWhitelistMetadataRootUrl()
        {
            return DevelopMode == DevelopMode.Debug
                ? m_StartupWhitelistMetadataRootUrlDebug
                : m_StartupWhitelistMetadataRootUrlRelease;
        }

        /// <summary>
        /// 根据当前场景快照中的开发模式，为旧版管理器保留首个白名单元数据备用根地址。
        /// </summary>
        private string ResolveStartupWhitelistMetadataRootUrlFallback()
        {
            return DevelopMode == DevelopMode.Debug
                ? HttpFallbackUrls.First(m_StartupWhitelistMetadataRootUrlFallbacksDebug, m_StartupWhitelistMetadataRootUrlFallbackDebug)
                : HttpFallbackUrls.First(m_StartupWhitelistMetadataRootUrlFallbacksRelease, m_StartupWhitelistMetadataRootUrlFallbackRelease);
        }

        /// <summary>
        /// 销毁：释放管理器引用。
        /// </summary>
        private void OnDestroy()
        {
            m_AssetManager = null;
        }

        /// <summary>
        /// 启动资源框架：注册包并初始化底层资源系统。
        /// 由 Procedure 编排时调用；包名与 URL 模板均已由 Inspector 字段通过 AssetManagerConfig 注入。
        /// </summary>
        /// <param name="ct">取消令牌。</param>
        public UniTask BootstrapAsync(CancellationToken ct = default)
        {
            return m_AssetManager.BootstrapAsync(ct);
        }

        /// <summary>
        /// 加载指定包清单：版本请求 + 清单加载，幂等。
        /// </summary>
        /// <param name="package">包名，null 走默认包。</param>
        /// <param name="ct">取消令牌。</param>
        public UniTask LoadManifestAsync(string package = null, CancellationToken ct = default)
        {
            return m_AssetManager.LoadManifestAsync(package, ct);
        }

        /// <summary>
        /// 获取指定包当前已激活 Manifest 的资源版本；尚未加载清单时返回 null。
        /// </summary>
        /// <param name="package">包名，null 走默认包。</param>
        /// <returns>当前已激活 Manifest 的资源版本；尚未激活时为 null。</returns>
        public string GetCurrentPackageVersion(string package = null)
        {
            return m_AssetManager.GetCurrentPackageVersion(package);
        }

        /// <summary>
        /// 仅在 HostPlayMode 请求指定包远端 .version 文件中的最新资源版本，不加载或切换 Manifest。
        /// Offline/EditorSimulate 模式及已离线回退的包返回 null。
        /// </summary>
        /// <param name="package">包名，null 走默认包。</param>
        /// <param name="ct">取消令牌。</param>
        /// <returns>远端 .version 文件声明的最新资源版本；不支持远端请求时为 null。</returns>
        public UniTask<string> RequestLatestPackageVersionAsync(string package = null, CancellationToken ct = default)
        {
            return m_AssetManager.RequestLatestPackageVersionAsync(package, ct);
        }

        /// <summary>
        /// 从本次启动已成功拉取并解析的默认包白名单中查询指定设备 ID。
        /// 不触发网络请求；白名单尚不可用或设备 ID 无效时返回 false。
        /// </summary>
        /// <param name="deviceId">待查询的稳定设备 ID。</param>
        /// <param name="matched">白名单可用时，返回指定设备 ID 是否命中。</param>
        /// <returns>true 表示白名单数据可用且已完成查询；false 表示当前无法查询。</returns>
        public bool TryIsDeviceInStartupWhitelist(string deviceId, out bool matched)
        {
            if (m_AssetManager is IAssetStartupWhitelistLookup lookup)
            {
                return lookup.TryIsDeviceInStartupWhitelist(deviceId, out matched);
            }

            matched = false;
            return false;
        }

        /// <summary>
        /// 检查指定包是否有补丁需要下载。
        /// </summary>
        /// <param name="package">包名，null 走默认包。</param>
        /// <param name="ct">取消令牌。</param>
        /// <returns>true 表示有补丁需要下载。</returns>
        public UniTask<bool> HasPatchAsync(string package = null, CancellationToken ct = default)
        {
            return m_AssetManager.HasPatchAsync(package, ct);
        }

        /// <summary>
        /// 按 tag 列表检查指定包是否有补丁需要下载。
        /// tags 为 null 或空数组时等价整包检查。
        /// </summary>
        /// <param name="tags">tag 列表；null 或空表示检查全部资源。</param>
        /// <param name="package">包名，null 走默认包。</param>
        /// <param name="ct">取消令牌。</param>
        /// <returns>true 表示指定 tag 范围有补丁需要下载。</returns>
        public UniTask<bool> HasPatchByTagsAsync(string[] tags, string package = null, CancellationToken ct = default)
        {
            return m_AssetManager.HasPatchByTagsAsync(tags, package, ct);
        }

        /// <summary>
        /// 创建下载器，业务持有后调 RunAsync 触发实际下载。
        /// </summary>
        /// <param name="package">包名，null 走默认包。</param>
        /// <param name="concurrency">并发下载数。</param>
        /// <param name="retry">单文件失败重试次数。</param>
        /// <returns>下载器实例。</returns>
        public IAssetDownloader CreateDownloader(string package = null, int concurrency = 10, int retry = 3)
        {
            return m_AssetManager.CreateDownloader(package, concurrency, retry);
        }

        /// <summary>
        /// 同步加载主资源句柄（泛型），返回中性 IAssetHandle，调用方负责 Release。
        /// </summary>
        /// <typeparam name="T">资源类型。</typeparam>
        /// <param name="location">Asset 地址。</param>
        /// <returns>资源句柄，调用方负责 Release。</returns>
        public IAssetHandle<T> LoadSync<T>(string location) where T : UnityEngine.Object
        {
            return m_AssetManager.LoadSync<T>(location);
        }

        /// <summary>
        /// 异步加载主资源句柄（泛型），正常完成时调用方负责 Release。
        /// </summary>
        /// <typeparam name="T">资源类型。</typeparam>
        /// <param name="location">Asset 地址。</param>
        /// <param name="ct">取消令牌。</param>
        /// <returns>资源句柄，调用方负责 Release。</returns>
        public UniTask<IAssetHandle<T>> LoadAsync<T>(string location, CancellationToken ct = default) where T : UnityEngine.Object
        {
            return m_AssetManager.LoadAsync<T>(location, ct);
        }

        /// <summary>
        /// 同步加载子资源批量句柄（泛型），整批同生共死，调用方负责 Release。
        /// </summary>
        /// <typeparam name="T">子资源类型。</typeparam>
        /// <param name="location">主资源 Asset 地址。</param>
        /// <returns>子资源批量句柄，调用方负责 Release。</returns>
        public ISubAssetsHandle<T> LoadSubsSync<T>(string location) where T : UnityEngine.Object
        {
            return m_AssetManager.LoadSubsSync<T>(location);
        }

        /// <summary>
        /// 异步加载子资源批量句柄（泛型），整批同生共死，调用方负责 Release。
        /// </summary>
        /// <typeparam name="T">子资源类型。</typeparam>
        /// <param name="location">主资源 Asset 地址。</param>
        /// <param name="ct">取消令牌。</param>
        /// <returns>子资源批量句柄，调用方负责 Release。</returns>
        public UniTask<ISubAssetsHandle<T>> LoadSubsAsync<T>(string location, CancellationToken ct = default) where T : UnityEngine.Object
        {
            return m_AssetManager.LoadSubsAsync<T>(location, ct);
        }

        /// <summary>
        /// 同步加载全资源批量句柄（泛型），整批同生共死，调用方负责 Release。
        /// </summary>
        /// <typeparam name="T">资源类型。</typeparam>
        /// <param name="location">Asset 地址。</param>
        /// <returns>全资源批量句柄，调用方负责 Release。</returns>
        public IAllAssetsHandle<T> LoadAllSync<T>(string location) where T : UnityEngine.Object
        {
            return m_AssetManager.LoadAllSync<T>(location);
        }

        /// <summary>
        /// 异步加载全资源批量句柄（泛型），整批同生共死，调用方负责 Release。
        /// </summary>
        /// <typeparam name="T">资源类型。</typeparam>
        /// <param name="location">Asset 地址。</param>
        /// <param name="ct">取消令牌。</param>
        /// <returns>全资源批量句柄，调用方负责 Release。</returns>
        public UniTask<IAllAssetsHandle<T>> LoadAllAsync<T>(string location, CancellationToken ct = default) where T : UnityEngine.Object
        {
            return m_AssetManager.LoadAllAsync<T>(location, ct);
        }

        /// <summary>
        /// 同步加载原始文件句柄（RawFile 通道），调用方负责 Release 归还引用计数。
        /// </summary>
        /// <param name="location">Asset 地址。</param>
        /// <returns>原始文件句柄，调用方负责 Release。</returns>
        public IRawFileHandle LoadRawSync(string location)
        {
            return m_AssetManager.LoadRawSync(location);
        }

        /// <summary>
        /// 异步加载原始文件句柄（RawFile 通道），调用方负责 Release 归还引用计数。
        /// </summary>
        /// <param name="location">Asset 地址。</param>
        /// <param name="ct">取消令牌。</param>
        /// <returns>原始文件句柄，调用方负责 Release。</returns>
        public UniTask<IRawFileHandle> LoadRawAsync(string location, CancellationToken ct = default)
        {
            return m_AssetManager.LoadRawAsync(location, ct);
        }

        /// <summary>
        /// 同步加载场景并返回场景句柄，调用方负责调用 UnloadAsync 卸载场景并归还引用计数。
        /// </summary>
        /// <param name="location">场景 Asset 地址。</param>
        /// <param name="mode">场景加载模式。</param>
        /// <returns>场景句柄，调用方负责 UnloadAsync。</returns>
        public ISceneHandle LoadSceneSync(string location, LoadSceneMode mode = LoadSceneMode.Single)
        {
            return m_AssetManager.LoadSceneSync(location, mode);
        }

        /// <summary>
        /// 异步加载场景并返回场景句柄，调用方负责调用 UnloadAsync 卸载场景并归还引用计数。
        /// </summary>
        /// <param name="location">场景 Asset 地址。</param>
        /// <param name="mode">场景加载模式。</param>
        /// <param name="ct">取消令牌。</param>
        /// <returns>场景句柄，调用方负责 UnloadAsync。</returns>
        public UniTask<ISceneHandle> LoadSceneAsync(string location, LoadSceneMode mode = LoadSceneMode.Single, CancellationToken ct = default)
        {
            return m_AssetManager.LoadSceneAsync(location, mode, ct);
        }

        /// <summary>
        /// 同步加载指定包的主资源句柄，不自动注册包或加载清单。
        /// 调用方持有成功返回的句柄，并负责在使用结束后 Release。
        /// 沿用默认包入口的完成判定；完成不保证资源非空或底层加载成功。
        /// </summary>
        /// <typeparam name="T">资源类型。</typeparam>
        /// <param name="package">精确包名，必填且不得为 null、空串或空白；不会回退默认包。</param>
        /// <param name="location">该包内的资源地址。</param>
        /// <returns>由调用方持有并负责释放的资源句柄。</returns>
        /// <exception cref="System.NotSupportedException">当前资源管理器不支持显式包加载。</exception>
        /// <exception cref="System.ArgumentException">内置实现收到空白包名。</exception>
        /// <exception cref="System.InvalidOperationException">内置实现中目标包未注册。</exception>
        public IAssetHandle<T> LoadFromPackageSync<T>(string package, string location) where T : UnityEngine.Object
        {
            return GetPackageLoader().LoadFromPackageSync<T>(package, location);
        }

        /// <summary>
        /// 异步加载指定包的主资源句柄，不自动注册包或加载清单。
        /// 调用方持有成功返回的句柄，并负责在使用结束后 Release。
        /// 沿用默认包入口的完成判定；完成不保证资源非空或底层加载成功。
        /// </summary>
        /// <typeparam name="T">资源类型。</typeparam>
        /// <param name="package">精确包名，必填且不得为 null、空串或空白；不会回退默认包。</param>
        /// <param name="location">该包内的资源地址。</param>
        /// <param name="ct">取消令牌；显式包入口在调度前检查取消，加载中取消沿用原清理流程。</param>
        /// <returns>由调用方持有并负责释放的资源句柄。</returns>
        /// <exception cref="System.NotSupportedException">当前资源管理器不支持显式包加载。</exception>
        /// <exception cref="System.ArgumentException">内置实现收到空白包名。</exception>
        /// <exception cref="System.InvalidOperationException">内置实现中目标包未注册。</exception>
        public UniTask<IAssetHandle<T>> LoadFromPackageAsync<T>(string package, string location, CancellationToken ct = default) where T : UnityEngine.Object
        {
            return GetPackageLoader().LoadFromPackageAsync<T>(package, location, ct);
        }

        /// <summary>
        /// 同步加载指定包的子资源批量句柄，不自动注册包或加载清单。
        /// 调用方持有成功返回的句柄并负责 Release；批量句柄中的资源必须整批使用和释放。
        /// 沿用默认包入口的完成判定；完成不保证资源非空或底层加载成功。
        /// </summary>
        /// <typeparam name="T">资源类型。</typeparam>
        /// <param name="package">精确包名，必填且不得为 null、空串或空白；不会回退默认包。</param>
        /// <param name="location">该包内的资源地址。</param>
        /// <returns>由调用方持有并负责释放的资源句柄。</returns>
        /// <exception cref="System.NotSupportedException">当前资源管理器不支持显式包加载。</exception>
        /// <exception cref="System.ArgumentException">内置实现收到空白包名。</exception>
        /// <exception cref="System.InvalidOperationException">内置实现中目标包未注册。</exception>
        public ISubAssetsHandle<T> LoadSubsFromPackageSync<T>(string package, string location) where T : UnityEngine.Object
        {
            return GetPackageLoader().LoadSubsFromPackageSync<T>(package, location);
        }

        /// <summary>
        /// 异步加载指定包的子资源批量句柄，不自动注册包或加载清单。
        /// 调用方持有成功返回的句柄并负责 Release；批量句柄中的资源必须整批使用和释放。
        /// 沿用默认包入口的完成判定；完成不保证资源非空或底层加载成功。
        /// </summary>
        /// <typeparam name="T">资源类型。</typeparam>
        /// <param name="package">精确包名，必填且不得为 null、空串或空白；不会回退默认包。</param>
        /// <param name="location">该包内的资源地址。</param>
        /// <param name="ct">取消令牌；显式包入口在调度前检查取消，加载中取消沿用原清理流程。</param>
        /// <returns>由调用方持有并负责释放的资源句柄。</returns>
        /// <exception cref="System.NotSupportedException">当前资源管理器不支持显式包加载。</exception>
        /// <exception cref="System.ArgumentException">内置实现收到空白包名。</exception>
        /// <exception cref="System.InvalidOperationException">内置实现中目标包未注册。</exception>
        public UniTask<ISubAssetsHandle<T>> LoadSubsFromPackageAsync<T>(string package, string location, CancellationToken ct = default) where T : UnityEngine.Object
        {
            return GetPackageLoader().LoadSubsFromPackageAsync<T>(package, location, ct);
        }

        /// <summary>
        /// 同步加载指定包的全资源批量句柄，不自动注册包或加载清单。
        /// 调用方持有成功返回的句柄并负责 Release；批量句柄中的资源必须整批使用和释放。
        /// 沿用默认包入口的完成判定；完成不保证资源非空或底层加载成功。
        /// </summary>
        /// <typeparam name="T">资源类型。</typeparam>
        /// <param name="package">精确包名，必填且不得为 null、空串或空白；不会回退默认包。</param>
        /// <param name="location">该包内的资源地址。</param>
        /// <returns>由调用方持有并负责释放的资源句柄。</returns>
        /// <exception cref="System.NotSupportedException">当前资源管理器不支持显式包加载。</exception>
        /// <exception cref="System.ArgumentException">内置实现收到空白包名。</exception>
        /// <exception cref="System.InvalidOperationException">内置实现中目标包未注册。</exception>
        public IAllAssetsHandle<T> LoadAllFromPackageSync<T>(string package, string location) where T : UnityEngine.Object
        {
            return GetPackageLoader().LoadAllFromPackageSync<T>(package, location);
        }

        /// <summary>
        /// 异步加载指定包的全资源批量句柄，不自动注册包或加载清单。
        /// 调用方持有成功返回的句柄并负责 Release；批量句柄中的资源必须整批使用和释放。
        /// 沿用默认包入口的完成判定；完成不保证资源非空或底层加载成功。
        /// </summary>
        /// <typeparam name="T">资源类型。</typeparam>
        /// <param name="package">精确包名，必填且不得为 null、空串或空白；不会回退默认包。</param>
        /// <param name="location">该包内的资源地址。</param>
        /// <param name="ct">取消令牌；显式包入口在调度前检查取消，加载中取消沿用原清理流程。</param>
        /// <returns>由调用方持有并负责释放的资源句柄。</returns>
        /// <exception cref="System.NotSupportedException">当前资源管理器不支持显式包加载。</exception>
        /// <exception cref="System.ArgumentException">内置实现收到空白包名。</exception>
        /// <exception cref="System.InvalidOperationException">内置实现中目标包未注册。</exception>
        public UniTask<IAllAssetsHandle<T>> LoadAllFromPackageAsync<T>(string package, string location, CancellationToken ct = default) where T : UnityEngine.Object
        {
            return GetPackageLoader().LoadAllFromPackageAsync<T>(package, location, ct);
        }

        /// <summary>
        /// 同步加载指定包的原始文件句柄，不自动注册包或加载清单。
        /// 调用方持有成功返回的句柄，并负责在使用结束后 Release。
        /// </summary>
        /// <param name="package">精确包名，必填且不得为 null、空串或空白；不会回退默认包。</param>
        /// <param name="location">该包内的资源地址。</param>
        /// <returns>由调用方持有并负责释放的资源句柄。</returns>
        /// <exception cref="System.NotSupportedException">当前资源管理器不支持显式包加载。</exception>
        /// <exception cref="System.ArgumentException">内置实现收到空白包名。</exception>
        /// <exception cref="System.InvalidOperationException">内置实现中目标包未注册。</exception>
        public IRawFileHandle LoadRawFromPackageSync(string package, string location)
        {
            return GetPackageLoader().LoadRawFromPackageSync(package, location);
        }

        /// <summary>
        /// 异步加载指定包的原始文件句柄，不自动注册包或加载清单。
        /// 调用方持有成功返回的句柄，并负责在使用结束后 Release。
        /// </summary>
        /// <param name="package">精确包名，必填且不得为 null、空串或空白；不会回退默认包。</param>
        /// <param name="location">该包内的资源地址。</param>
        /// <param name="ct">取消令牌；显式包入口在调度前检查取消，加载中取消沿用原清理流程。</param>
        /// <returns>由调用方持有并负责释放的资源句柄。</returns>
        /// <exception cref="System.NotSupportedException">当前资源管理器不支持显式包加载。</exception>
        /// <exception cref="System.ArgumentException">内置实现收到空白包名。</exception>
        /// <exception cref="System.InvalidOperationException">内置实现中目标包未注册。</exception>
        public UniTask<IRawFileHandle> LoadRawFromPackageAsync(string package, string location, CancellationToken ct = default)
        {
            return GetPackageLoader().LoadRawFromPackageAsync(package, location, ct);
        }

        /// <summary>
        /// 同步加载指定包的场景句柄，不自动注册包或加载清单。
        /// 调用方持有成功返回的句柄，并负责调用 UnloadAsync；不提供普通 Release。
        /// 沿用默认包入口的完成判定；完成不保证资源非空或底层加载成功。
        /// </summary>
        /// <param name="package">精确包名，必填且不得为 null、空串或空白；不会回退默认包。</param>
        /// <param name="location">该包内的资源地址。</param>
        /// <param name="mode">场景加载模式；Single 会替换已有场景。</param>
        /// <returns>由调用方持有并负责卸载的场景句柄。</returns>
        /// <exception cref="System.NotSupportedException">当前资源管理器不支持显式包加载。</exception>
        /// <exception cref="System.ArgumentException">内置实现收到空白包名。</exception>
        /// <exception cref="System.InvalidOperationException">内置实现中目标包未注册。</exception>
        public ISceneHandle LoadSceneFromPackageSync(string package, string location, LoadSceneMode mode = LoadSceneMode.Single)
        {
            return GetPackageLoader().LoadSceneFromPackageSync(package, location, mode);
        }

        /// <summary>
        /// 异步加载指定包的场景句柄，不自动注册包或加载清单。
        /// 调用方持有成功返回的句柄，并负责调用 UnloadAsync；不提供普通 Release。
        /// 沿用默认包入口的完成判定；完成不保证资源非空或底层加载成功。
        /// </summary>
        /// <param name="package">精确包名，必填且不得为 null、空串或空白；不会回退默认包。</param>
        /// <param name="location">该包内的资源地址。</param>
        /// <param name="mode">场景加载模式；Single 会替换已有场景。</param>
        /// <param name="ct">取消令牌；显式包入口在调度前检查取消，加载中取消沿用原清理流程。</param>
        /// <returns>由调用方持有并负责卸载的场景句柄。</returns>
        /// <exception cref="System.NotSupportedException">当前资源管理器不支持显式包加载。</exception>
        /// <exception cref="System.ArgumentException">内置实现收到空白包名。</exception>
        /// <exception cref="System.InvalidOperationException">内置实现中目标包未注册。</exception>
        public UniTask<ISceneHandle> LoadSceneFromPackageAsync(string package, string location, LoadSceneMode mode = LoadSceneMode.Single, CancellationToken ct = default)
        {
            return GetPackageLoader().LoadSceneFromPackageAsync(package, location, mode, ct);
        }

        /// <summary>
        /// 取得当前管理器声明的可选包加载能力；旧自定义管理器未实现时明确失败，不能悄悄改用默认包。
        /// </summary>
        /// <returns>当前管理器的显式包加载能力。</returns>
        /// <exception cref="System.NotSupportedException">当前管理器不支持显式包加载。</exception>
        private IAssetPackageLoader GetPackageLoader()
        {
            if (m_AssetManager is IAssetPackageLoader loader)
                return loader;
            throw new System.NotSupportedException("当前资源管理器未实现显式包加载能力。");
        }

        /// <summary>
        /// 创建默认包全部资源的 Bundle 预热组；调用方负责 RunAsync 与 Release。
        /// </summary>
        /// <param name="package">包名，null 走默认包。</param>
        /// <returns>尚未启动的预热组。</returns>
        public IAssetWarmupGroup CreateWarmupAll(string package = null)
        {
            return m_AssetManager.CreateWarmupAll(package);
        }

        /// <summary>
        /// 创建指定 Tag 并集对应资源的 Bundle 预热组。
        /// </summary>
        /// <param name="tags">Tag 列表；空白与重复项会被忽略。</param>
        /// <param name="package">包名，null 走默认包。</param>
        /// <returns>尚未启动的预热组。</returns>
        public IAssetWarmupGroup CreateWarmupByTags(string[] tags, string package = null)
        {
            return m_AssetManager.CreateWarmupByTags(tags, package);
        }

        /// <summary>
        /// 创建指定 Asset 地址对应资源的 Bundle 预热组。
        /// </summary>
        /// <param name="locations">Asset 地址列表；空白、重复和无效地址会被忽略。</param>
        /// <param name="package">包名，null 走默认包。</param>
        /// <returns>尚未启动的预热组。</returns>
        public IAssetWarmupGroup CreateWarmupByLocations(string[] locations, string package = null)
        {
            return m_AssetManager.CreateWarmupByLocations(locations, package);
        }

        /// <summary>
        /// 通过 tag 查询 Asset 地址列表。
        /// </summary>
        /// <param name="tag">tag 名。</param>
        /// <param name="package">包名，null 走默认包。</param>
        /// <returns>命中 Asset 地址数组。</returns>
        public string[] GetLocationsByTag(string tag, string package = null)
        {
            return m_AssetManager.GetLocationsByTag(tag, package);
        }

        /// <summary>
        /// 通过多 tag 求并集查询 Asset 地址列表。
        /// </summary>
        /// <param name="tags">tag 名列表。</param>
        /// <param name="package">包名，null 走默认包。</param>
        /// <returns>命中 Asset 地址数组。</returns>
        public string[] GetLocationsByTag(string[] tags, string package = null)
        {
            return m_AssetManager.GetLocationsByTag(tags, package);
        }

        /// <summary>
        /// 批量回收：扫描所有 RefCount=0 的 Provider 与 BundleLoader 并销毁。
        /// </summary>
        /// <param name="package">包名，null 走默认包。</param>
        /// <param name="ct">取消令牌。</param>
        public UniTask CleanupAsync(string package = null, CancellationToken ct = default)
        {
            return m_AssetManager.CleanupAsync(package, ct);
        }

        /// <summary>
        /// 按 tag 列表创建下载器，业务持有后调 RunAsync 触发实际下载。
        /// tags 为 null 或空数组时等价整包下载（等同 CreateDownloader）。
        /// </summary>
        /// <param name="tags">tag 列表；null 或空表示下载全部资源。</param>
        /// <param name="package">包名，null 走默认包。</param>
        /// <param name="concurrency">并发下载数。</param>
        /// <param name="retry">单文件失败重试次数。</param>
        /// <returns>下载器实例，Scope 为 "all" 或 "tags:a,b,..."。</returns>
        public IAssetDownloader CreateDownloaderByTags(string[] tags, string package = null, int concurrency = 10, int retry = 3)
        {
            return m_AssetManager.CreateDownloaderByTags(tags, package, concurrency, retry);
        }

        /// <summary>
        /// 按 Asset 地址列表创建下载器，下载指定 Asset 地址所属 Bundle 及其依赖。
        /// locations 为空时抛 ArgumentException（整包请用 CreateDownloader）。
        /// </summary>
        /// <param name="locations">Asset 地址列表，不允许为 null 或空。</param>
        /// <param name="package">包名，null 走默认包。</param>
        /// <param name="concurrency">并发下载数。</param>
        /// <param name="retry">单文件失败重试次数。</param>
        /// <returns>下载器实例，Scope 为 "locations:N"。</returns>
        public IAssetDownloader CreateDownloaderByLocations(string[] locations, string package = null, int concurrency = 10, int retry = 3)
        {
            return m_AssetManager.CreateDownloaderByLocations(locations, package, concurrency, retry);
        }

        /// <summary>
        /// 强制刷新指定包的资源清单：清除幂等缓存后重新执行 LoadManifestAsync。
        /// 用于热更下载完成后通知资源系统切换到新版本清单。
        /// </summary>
        /// <param name="package">包名，null 走默认包。</param>
        /// <param name="ct">取消令牌。</param>
        public UniTask RefreshManifestAsync(string package = null, CancellationToken ct = default)
        {
            return m_AssetManager.RefreshManifestAsync(package, ct);
        }

        /// <summary>
        /// 清理磁盘缓存中未被当前清单引用的冗余 Bundle 文件，释放磁盘空间。
        /// 调用前须已完成 LoadManifestAsync；内置实现检查实际清单及底层操作失败，正常返回仍须按需核验磁盘结果。
        /// </summary>
        /// <param name="package">包名，null 或空串走默认包。</param>
        /// <param name="ct">取消令牌；开始前取消不调度，开始后仅停止等待，不中止或回滚底层清理。</param>
        /// <exception cref="System.InvalidOperationException">内置实现的目标包未注册、实际清单未就绪或底层清理操作报告失败。</exception>
        /// <exception cref="System.OperationCanceledException">调用前或等待过程中取消；已开始的底层清理可能继续。</exception>
        public UniTask ClearUnusedCacheAsync(string package = null, CancellationToken ct = default)
        {
            return m_AssetManager.ClearUnusedCacheAsync(package, ct);
        }
    }
}
