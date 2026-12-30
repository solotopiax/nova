/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  AssetManagerConfig.cs
 * author:    taoye
 * created:   2026/5/14
 * descrip:   AssetManager 配置
 ***************************************************************/

namespace NovaFramework.Runtime
{
    /// <summary>
    /// AssetManager 启动配置。
    /// </summary>
    public sealed class AssetManagerConfig
    {
        /// <summary>
        /// 编辑器下资源加载模式。
        /// 仅在 Application.isEditor 时生效；3 个枚举值均允许选择。
        /// 默认 EditorSimulateMode（直接读 Editor 资源，零网络开销）。
        /// </summary>
        public AssetPlayMode EditorPlayMode = AssetPlayMode.EditorSimulateMode;

        /// <summary>
        /// 终端下资源加载模式。
        /// 在 Player（非 Editor）时生效；不允许 EditorSimulateMode（仅限 OfflinePlayMode/HostPlayMode）。
        /// 默认 HostPlayMode（联机热更模式）。
        /// 与 EnableHotfix 双向联动：EnableHotfix=false ⇔ RuntimePlayMode=OfflinePlayMode；EnableHotfix=true ⇔ RuntimePlayMode=HostPlayMode。
        /// </summary>
        public AssetPlayMode RuntimePlayMode = AssetPlayMode.HostPlayMode;

        /// <summary>
        /// WebGL 启动阶段的资源加载策略；默认按 LaunchHotfixTags 预热。
        /// 该配置与 OfflinePlayMode / HostPlayMode 及 EnableHotfix 相互独立。
        /// </summary>
        public WebGLAssetStrategy WebGLAssetStrategy = WebGLAssetStrategy.TagsOnLaunch;

        /// <summary>
        /// 需要 CreatePackage 的包名列表，至少包含一个默认包（Inspector 下沉字段）。
        /// </summary>
        public System.Collections.Generic.List<string> Packages;

        /// <summary>
        /// 默认包名；为空时取 Packages[0]。
        /// </summary>
        public string DefaultPackageName;

        /// <summary>
        /// 是否在场景卸载后自动 CleanupAsync 默认包；默认 false，由业务决定时机。
        /// </summary>
        public bool AutoCleanupOnSceneUnload;

        /// <summary>
        /// 资源热更新总开关。
        /// 默认 true，关闭时跳过资源补丁检查与下载，但不跳过 App 大版本检查；
        /// WebGL TagsOnLaunch / AllOnLaunch 的启动预热不受该开关影响；
        /// 与 RuntimePlayMode 在 Inspector 编辑期双向联动：关闭时 RuntimePlayMode 强制为 OfflinePlayMode；
        /// 开启时 RuntimePlayMode 限制为 HostPlayMode（详见 AssetComponentInspector 联动逻辑）。
        /// </summary>
        public bool EnableHotfix = true;

        /// <summary>
        /// 是否启用启动设备白名单；默认关闭。
        /// </summary>
        public bool EnableStartupWhitelist;

        /// <summary>
        /// 当前 DevelopMode 对应的启动白名单文件主 URL。
        /// </summary>
        public string StartupWhitelistUrl;

        /// <summary>
        /// 当前 DevelopMode 对应的启动白名单文件备用 URL。
        /// </summary>
        public string StartupWhitelistUrlFallback;

        /// <summary>启动白名单文件的有序备用地址。旧版调用方只传单地址时仍可使用原字段。</summary>
        public string[] StartupWhitelistUrlFallbacks;

        /// <summary>
        /// 当前 DevelopMode 对应的白名单版本元数据根主 URL。
        /// </summary>
        public string StartupWhitelistMetadataRootUrl;

        /// <summary>
        /// 当前 DevelopMode 对应的白名单版本元数据根备用 URL。
        /// </summary>
        public string StartupWhitelistMetadataRootUrlFallback;

        /// <summary>白名单版本元数据根的有序备用地址。旧版调用方只传单地址时仍可使用原字段。</summary>
        public string[] StartupWhitelistMetadataRootUrlFallbacks;

        /// <summary>
        /// 启动白名单文件请求每个重试周期内的主备完整轮数，最小为 1。
        /// </summary>
        public int StartupWhitelistFallbackRoundCount = 1;

        /// <summary>
        /// 启动白名单文件全部轮次失败后的重试次数；首次执行不计入该值。
        /// </summary>
        public int StartupWhitelistRetryRequestCount = 1;

        /// <summary>
        /// 启动白名单文件的新请求是否优先使用当前进程内最近成功的域名。
        /// </summary>
        public bool StartupWhitelistPreferLastSuccessfulHost = true;

        /// <summary>
        /// 是否启用启动白名单文件 UWR 请求链埋点；仅控制上报。
        /// </summary>
        public bool StartupWhitelistEnableUWRTracks = true;

        /// <summary>
        /// 启动白名单文件单次物理请求超时秒数；主备候选分别计时。
        /// </summary>
        public int StartupWhitelistCheckTimeout = 5;

        /// <summary>
        /// 资源补丁下载失败或取消时是否强制退出应用。
        /// </summary>
        public bool QuitOnFailedOrCancel;

        /// <summary>
        /// 资源请求最大并发数；非 WebGL 用于补丁下载，WebGL 用于限制 Bundle Warmup，推荐 3-8。
        /// </summary>
        public int MaxDownloadConcurrency = 5;

        /// <summary>
        /// 每个文件的单个逻辑执行周期内，完整遍历全部有效且去重主备候选的轮数，最小为 1。
        /// </summary>
        public int FallbackRoundCount = 1;

        /// <summary>
        /// 单文件下载重试次数；首次执行不计入该值，每次重试重新执行全部主备轮次，0 表示只执行首次组合。
        /// </summary>
        public int RetryDownloadCount = 3;

        /// <summary>
        /// 新文件建立独立下载计划时，是否优先使用当前进程内最近成功的 Asset 域名；不会删除其他候选。
        /// </summary>
        public bool PreferLastSuccessfulHost = true;

        /// <summary>
        /// 是否启用 Asset UnityWebRequest 链路埋点；仅控制上报，不影响下载执行。
        /// </summary>
        public bool EnableUWRTracks = true;

        /// <summary>
        /// .version 的单次物理请求超时秒数；每个主备候选独立使用。
        /// 主备轮次、下载重试次数、最近成功域名优先和 UWR 埋点仍使用 Asset 公共配置。
        /// </summary>
        public int CheckTimeout = 5;

        /// <summary>
        /// .hash/.bytes Manifest 的单次物理请求总超时秒数；每个主备候选独立使用。
        /// 主备轮次、下载重试次数、最近成功域名优先和 UWR 埋点仍使用 Asset 公共配置。
        /// </summary>
        public int ManifestRequestTimeout = 60;

        /// <summary>
        /// WebGL 远端 Bundle 单次物理请求的总超时秒数；非 WebGL 平台不使用。
        /// </summary>
        public int WebGLBundleRequestTimeout = 300;

        /// <summary>
        /// 非 WebGL 单文件字节流入超时秒数（连续无新字节流入时中止下载）。
        /// </summary>
        public int IdleTimeout = 20;

        /// <summary>
        /// 主下载地址 URL。
        /// </summary>
        public string HostServerUrl;

        /// <summary>
        /// 备用下载地址 URL，主地址失败后回退使用。
        /// </summary>
        public string HostServerUrlFallback;

        /// <summary>主机服务器的有序备用地址。旧版调用方只传单地址时仍可使用原字段。</summary>
        public string[] HostServerUrlFallbacks;

        /// <summary>
        /// Config 导出时同步的渠道快照，用于启动期 URL 占位符解析。
        /// </summary>
        public ChannelType Channel;

        /// <summary>
        /// 启动期资源 Tag 列表。
        /// 非 WebGL 下用于限制补丁检查与下载范围，空列表表示整包；
        /// WebGL 下仅供 TagsOnLaunch 预热使用，清理空白与重复项后为空时降级为 OnDemand。
        /// </summary>
        public System.Collections.Generic.List<string> LaunchHotfixTags;

        /// <summary>
        /// 热更完成后是否自动执行 ClearUnusedCacheAsync 清理冗余磁盘缓存。
        /// 默认 false，由业务或 Procedure 根据时机决定是否开启。
        /// </summary>
        public bool AutoClearUnusedCacheOnHotfix;
    }
}
