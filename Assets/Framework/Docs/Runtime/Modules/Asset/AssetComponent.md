# AssetComponent

`AssetComponent` 是资源系统的场景入口，也是 `Nova.Asset` 对应的 Unity 组件门面。  
它本身不做资源加载实现，主要负责两件事：

- 反射创建 `IAssetManager`
- 把 Inspector 上的资源系统配置下发给 Manager

真正的包注册、清单加载、句柄返回、下载器创建，都在 `AssetManager`。

## 什么时候先看这页

优先看这页的场景：

- 你要确认资源系统的 Inspector 配置是怎么进入运行时的。
- 你要区分 `BootstrapAsync`、`LoadManifestAsync`、`LoadAsync` 分别属于哪一层。
- 你要排查热更相关开关为什么会影响启动流程。
- 你要判断某个 API 是组件门面，还是 Manager 真正实现。

如果你要看资源系统真实运行逻辑，继续看 [AssetManager.md](AssetManager/Implements/AssetManager.md)。

## 依赖与边界

### 它依赖什么

- `IAssetManager`
- `AssetManagerConfig`
- `Util.TypeCreator`
- Inspector 序列化字段

### 它对外暴露什么

- 启动资源系统入口
- 清单加载与补丁检查入口
- 下载器创建入口
- 各类 `Load*` / `CreateWarmup*` / `Cleanup*` 门面

### 它不负责什么

- 不负责真正注册 YooAsset 包
- 不负责句柄生命周期管理
- 不负责资源下载执行
- 不负责资源实例化

## 核心流程

### Awake：反射创建 Manager

`Awake()` 会：

1. `base.Awake()`
2. `Util.TypeCreator.Create<IAssetManager>(m_CurAssetManagerTypeName)`

如果类型名无效，会直接抛 `InvalidOperationException`。

### Start：把 Inspector 配置打包成 `AssetManagerConfig`

`Start()` 不会触达底层资源框架，只会把这些配置注入到 `AssetManager`：

- PlayMode 与 WebGL 启动资源策略
- Packages / DefaultPackageName
- 热更总开关、启动白名单与下载参数
- 当前节点 `DevelopMode` 对应的 Host / Fallback URL 模板
- 启动期 Tag 配置与 WebGL 请求超时

也就是说，`Start()` 只是“配置注入”，不是“资源系统启动”。

### 运行时调用仍然是薄透传

这些 public API 都只是门面：

- `BootstrapAsync()`
- `LoadManifestAsync()`
- `TryIsDeviceInStartupWhitelist()`
- `HasPatchAsync()`
- `HasPatchByTagsAsync()`
- `CreateDownloader*()`
- `Load*()`
- `CreateWarmupAll()` / `CreateWarmupByTags()` / `CreateWarmupByLocations()`
- `CleanupAsync()`
- `RefreshManifestAsync()`
- `ClearUnusedCacheAsync()`

真正的时序、幂等、异常和句柄语义都由 `AssetManager` 决定。

使用内置 Manager 时，`ClearUnusedCacheAsync()` 会在清理前检查目标包实际 Manifest；未就绪或底层操作报告失败会抛异常，组件门面原样透传。已经取消的令牌不会启动清理；清理开始后的取消只停止等待，不代表磁盘删除已停止。正常返回仍需结合实际文件前后结果确认清理范围和释放空间。

## 按需选择资源包

原 `Load*Sync/Async` 继续使用默认包。需要同地址不同内容包或 DLC 时，使用 `LoadFromPackage*`、`LoadSubsFromPackage*`、`LoadAllFromPackage*`、`LoadRawFromPackage*`、`LoadSceneFromPackage*`，前两参为精确 `package, location`；不会切换默认包，也不会自动准备清单。完整方法族、兼容性、取消与释放示例见 [IAssetPackageLoader](AssetManager/Interfaces/IAssetPackageLoader.md)。

该能力通过独立可选接口探测；旧自定义 `IAssetManager` 无需新增成员，不支持新入口时明确抛 `NotSupportedException`。普通业务仍通过 `Nova.Asset` 调用。UI/Prefab 的既有打开与实例化入口不会因此自动选包。

给 `Image` / `SpriteRenderer` 反复异步换图时，可使用 [SpriteBinding](SpriteBinding.md) 管理过期请求和当前 Handle。它通过 `Nova.Asset` 加载默认包，页面关闭/回池时清理；原有直接 Handle 用法保持不变。

## 高价值配置面

### 1. 运行模式

- `m_EditorPlayMode`
- `m_RuntimePlayMode`
- `m_WebGLAssetStrategy`
- `m_Packages`
- `m_DefaultPackageName`

### 2. 启动热更策略

- `EnableHotfix`
- `m_EnableStartupWhitelist`
- `m_StartupWhitelistUrlDebug` / `m_StartupWhitelistUrlFallbacksDebug`
- `m_StartupWhitelistUrlRelease` / `m_StartupWhitelistUrlFallbacksRelease`
- `m_StartupWhitelistMetadataRootUrlDebug` / `m_StartupWhitelistMetadataRootUrlFallbacksDebug`
- `m_StartupWhitelistMetadataRootUrlRelease` / `m_StartupWhitelistMetadataRootUrlFallbacksRelease`
- `m_StartupWhitelistFallbackRoundCount`
- `m_StartupWhitelistRetryRequestCount`
- `m_StartupWhitelistPreferLastSuccessfulHost`
- `m_StartupWhitelistEnableUWRTracks`
- `m_StartupWhitelistCheckTimeout`
- `QuitOnFailedOrCancel`（WebGL 固定为 `false`，Android/iOS 使用序列化配置）
- `MaxDownloadConcurrency`
- `FallbackRoundCount`
- `RetryDownloadCount`
- `PreferLastSuccessfulHost`
- `EnableUWRTracks`
- `m_CheckTimeout`
- `m_ManifestRequestTimeout`
- `m_WebGLBundleRequestTimeout`
- `m_IdleTimeout`
- `LaunchHotfixTags`
- `AutoClearUnusedCacheOnHotfix`

### 3. WebGL 启动策略

`m_WebGLAssetStrategy` 只在浏览器 WebGL Player 生效，默认 `TagsOnLaunch`。它不替代 `m_RuntimePlayMode`：PlayMode 决定 YooAsset 文件系统组合，策略决定何时预热、是否临时持有 Bundle 内存。

- `TagsOnLaunch`：按 `LaunchHotfixTags` 创建启动 WarmupGroup，成功后框架自动 Release，并在启动 DLL 消费完成后 Cleanup。
- `OnDemand`：不创建启动 WarmupGroup；业务使用异步加载时才请求资源。
- `AllOnLaunch`：预热默认 Package 全部资源，并由 AssetManager 持有到关闭。

WebGL 构建可在 Pipify 中选择 `None`、`ClearAndCopyByTags` 或 `ClearAndCopyAll`。`LaunchHotfixTags` 仅是 `TagsOnLaunch` 的预热范围，不是首包拷贝范围；空白和重复 Tag 会被清理，没有有效 Tag 时默认策略会降级为 `OnDemand`。`OfflinePlayMode` 必须配套 `ClearAndCopyAll`；`HostPlayMode` 可使用三种首包布局，其中 `None` 要求 CDN 已部署当前版本的完整资源。

### 4. 远端地址

资源主机、白名单文件、白名单元数据各自维护有序备用列表。反序列化旧场景或预制体时，原单地址移入对应列表的首项，旧值随后清空。新建组件没有额外的默认备用主机。启动时按当前环境复制备用列表，旧自定义管理器仍可通过单地址字段读取第一个非空备用地址。配置方法见 [Asset 组件面板](../../../Editor/Inspectors/AssetComponentInspector/AssetComponentInspector.md)。

- `m_HostServerUrlDebug`
- `m_HostServerUrlFallbacksDebug`
- `m_HostServerUrlRelease`
- `m_HostServerUrlFallbacksRelease`

## 风险点 / 易错点

- `Start()` 之后资源系统并没有真正启动；如果没显式调用 `BootstrapAsync()`，包还没注册好。
- 所有 `Load*` 方法返回的 Handle 都需要调用方显式释放；这不是组件层自动兜底的事。
- `EnableHotfix`、`RuntimePlayMode`、热更地址 URL 这些配置不会在运行时二次推导；进入 `AssetManagerConfig` 的就是当前节点 `DevelopMode` 已选定的那一组事实。
- `EnableHotfix` 现在只控制资源热更检查 / 下载链路，不再决定 App 大版本检测是否执行。
- WebGL 的启动 Warmup 独立于 `EnableHotfix`：选择 `TagsOnLaunch` 或 `AllOnLaunch` 时，为完成预热所需的 Bootstrap 和 Manifest 加载仍会发生。
- `CreateWarmup*()` 创建的是有所有权的 `IAssetWarmupGroup`，不会自动开始。调用方需要 `await group.RunAsync()`，并在完成、失败或取消后 `Release()`；如果要回收引用归零的运行时 Bundle，再显式 `CleanupAsync()`。
- `IAssetWarmupGroup.Cancel()` 会停止等待并释放 Group 的 Handle，但不能承诺已开始的浏览器 HTTP 请求立刻中止。
- WebGL 下不应调用任何同步 `Load*Sync` API；YooAsset Web 文件系统会报 `WebGL platform does not support synchronous loading.`。
- `WebGLBundleRequestTimeout` 同时适用于 WebServer（StreamingAssets）和 WebNetwork（CDN）的 Bundle 单次请求；WebGL 下 `IdleTimeout` 显示为不可编辑且不参与请求。
- 启动白名单还受 `EnableHotfix` 和有效 `HostPlayMode` 约束；默认关闭，当前 DevelopMode 没有可用白名单文件或元数据根 URL 时自动跳过。
- `TryIsDeviceInStartupWhitelist(deviceId, out matched)` 只同步查询本次启动已成功拉取并解析的默认包白名单，不发起网络请求。返回 `false` 表示白名单尚不可用、DeviceID 无效或自定义 AssetManager 不支持该能力；返回 `true` 时通过 `matched` 区分命中与未命中。
- 下载启动白名单文件时使用独立的主备完整轮数、请求重试次数、最近成功域名优先、UWR 埋点和请求超时配置；这些选项位于“启用白名单”折叠区的 URL 配置之后，不复用普通 Asset 下载的对应字段。
- 首次正常启动没有 DeviceID 缓存时不会请求白名单；SDK 初始化后写入 `persistentDataPath/Asset/asset-check-device-id.dat`，后续启动才参与当次判断。
- URL 中若包含 `{Platform}` / `{Channel}` / `{Package}` / `{Version}`，仍由 Asset 模块在运行时替换；其中 `{Platform}` = Player 编译宏对应的 `PlatformType` 枚举名（不读取 Editor Active BuildTarget 或 ConfigMaster），`{Channel}` = Config 导出时同步到 `AssetComponent` 的渠道快照，`{Package}` = 当前资源包名，`{Version}` = `Application.version`。
- `{Channel}` 快照与同次导出的 `ConfigRuntimeSO.Channel` 同源，但在资源 Bootstrap 前即可读取，避免 Asset 反向依赖尚未加载的运行时配置。
- `OnDestroy()` 这里只是把 `m_AssetManager` 置空，不是底层资源系统真正销毁点；真正销毁在 `AssetManager.Shutdown()`。
- `AssetComponent` 只负责资源系统，不负责 Prefab / UI / Config 等上层消费模块。
- `RetryDownloadCount` 是 HostPlayMode 下 CDN 资源完整走完所有候选和 `FallbackRoundCount` 后的请求重试次数；每次重试重新执行全部轮次，最大物理尝试数为 `C × R × (K + 1)`，不是每个域名单独只试 K 次。
- 每个文件独立冻结候选计划；最近成功域名只调整后续新文件的起点，整条失败链不会清除已有偏好。

## 继续阅读

关键源码：

- [AssetComponent.cs](../../../../Scripts/Runtime/Modules/Asset/AssetComponent.cs)
- [AssetComponent.Visitors.cs](../../../../Scripts/Runtime/Modules/Asset/AssetComponent.Visitors.cs)

相关文档：

- [AssetManager.md](AssetManager/Implements/AssetManager.md)
- [IAssetManager.md](AssetManager/Interfaces/IAssetManager.md)
- [AssetManagerConfig.md](AssetManager/Definitions/AssetManagerConfig.md)
- [IAssetHandle.md](AssetManager/Interfaces/IAssetHandle.md)
- [IAssetDownloader.md](AssetManager/Interfaces/IAssetDownloader.md)
- [IAssetWarmupGroup.md](AssetManager/Interfaces/IAssetWarmupGroup.md)
- [WebGLAssetStrategies.md](WebGLAssetStrategies.md)

## 配置引用与代理行为

Awake 通过配置的精确类型名创建 IAssetManager；失败会抛异常。Start 一次构造 AssetManagerConfig，Packages 与 LaunchHotfixTags 传原 List 引用，Manager 也保存 config 引用，不是深拷贝快照。运行时修改组件标量字段不会重新注入，而修改这些共享 List 可能影响后续读取。访问器 RetryDownloadCount/FallbackRoundCount 分别做至少 0/1 的裁剪，但 Start 直接传原字段，实际约束以消费分支为准。

组件的 Load、下载器、Warmup、Manifest、清理等 API 原样转发，没有额外 null、状态或范围校验，Manager 不可用时可空引用；异常、取消和 handle 所有权按内置实现处理。`QuitOnFailedOrCancel` 在 UNITY_WEBGL 编译分支固定 false；其他读取字段。`EnableUWRTracks` 只控制记录，`EnableHotfix` 不会在 getter 中改写运行模式。所有源码默认值均不代表当前 Prefab 已保存值。
