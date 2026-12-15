# EditorUtil.PlugPals

**类签名**：`public static partial class EditorUtil.PlugPals`
**命名空间**：`NovaFramework.Editor`
**全局访问**：`EditorUtil.PlugPals`

私有 Verdaccio 仓库 UPM 包管理工具层，提供远程包列表拉取、本地版本读取、manifest 读写、包安装/卸载、CHANGELOG 拉取、安装前依赖预检与缺失库引导功能。

当前边界：

- `EditorUtil.PlugPals` 负责**消费侧**能力：registry 查询、manifest/scoped registry 维护、安装卸载、CHANGELOG 拉取。
- Nova 的**正式发布侧**已切换为“`UPM CLI` 先签名 tarball，再上传 Verdaccio”的链路；不再以包目录直发作为正式入口。
- 因此，本类不承担签名或发布动作，发布逻辑仍由 `.agents/skills/nova-publish/scripts/publish_packages.py` 统一处理。

---

## §2 文件表

| 文件 | 类 | 说明 |
|------|----|------|
| [EditorUtil.PlugPals.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.PlugPals/EditorUtil.PlugPals.cs) | `partial EditorUtil.PlugPals` | 公有接口：所有 public static 方法 |
| [EditorUtil.PlugPals.Visitors.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.PlugPals/EditorUtil.PlugPals.Visitors.cs) | `partial EditorUtil.PlugPals` | 常量声明：`s_HttpClient`、`c_ManifestRelativePath`、`c_ChangelogCacheRelDir`、`c_TarballCacheRelDir`、`c_ChangelogTarEntry` |
| [EditorUtil.PlugPals.Methods.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.PlugPals/EditorUtil.PlugPals.Methods.cs) | `partial EditorUtil.PlugPals` | 私有方法：`ResolveEntryVersion`、`GetCachedPackageVersion`、`IsNonRegistryReference`、`RunTarExtract`、`ExtractScope`、`EnsureScopedRegistry`、`CleanupScopedRegistry` |
| [EditorUtil.PlugPals.Definitions.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.PlugPals/EditorUtil.PlugPals.Definitions.cs) | `partial EditorUtil.PlugPals` | 包、registry、manifest 与 packages-lock 数据模型 |
| [EditorUtil.PlugPals.RegistryCatalog.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.PlugPals/EditorUtil.PlugPals.RegistryCatalog.cs) | `partial EditorUtil.PlugPals` | 共享包清单查询、条件请求及各仓库重试时间 |
| [EditorUtil.PlugPals.AgentOperations.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.PlugPals/EditorUtil.PlugPals.AgentOperations.cs) | `partial EditorUtil.PlugPals` | 消费项目 Agent 的单包 `Plan -> Confirm -> Execute -> Verify` Adapter |
| [EditorUtil.PlugPals.RequiredLibraries.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.PlugPals/EditorUtil.PlugPals.RequiredLibraries.cs) | `partial EditorUtil.PlugPals` | 安装前依赖预检查（`CheckDependencies`）：遍历目标包 `dependencies`，判定 registry 命中与缺失库，缺失时打开 `PlugPalsMissingRequiredLibrariesWindow` 引导并中止安装 |

---

## §3 继承关系

```
NovaFramework.Editor.EditorUtil (public static partial class)
  └── PlugPals (public static partial class)
```

---

## §4 关键字段表

| 字段 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `s_HttpClient` | `static readonly HttpClient` | `Timeout = 10s` | 全局复用的 HttpClient 实例，避免 socket 耗尽 |
| `c_ManifestRelativePath` | `const string` | `"Packages/manifest.json"` | manifest.json 相对工程根目录路径（private） |
| `c_ChangelogCacheRelDir` | `internal const string` | `"Library/Nova/Changelog"` | 更新日志本地缓存目录，相对工程根目录（永久缓存） |
| `c_TarballCacheRelDir` | `internal const string` | `"Library/Nova/Tarballs"` | tarball 临时下载目录，相对工程根目录（解压后删除） |
| `c_ChangelogTarEntry` | `internal const string` | `"package/CHANGELOG.md"` | tarball 内更新日志的固定路径 |

---

## §5 完整公开 API

### 远程包数据

```csharp
/// <summary>
/// 异步从 Verdaccio 仓库拉取远程包信息列表。
/// </summary>
public static async Task<VerdaccioPackageInfo[]> FetchRemotePackagesAsync(string registryUrl, string apiPath, CancellationToken token)

/// <summary>按需补充各版本发布时间；原三参数入口不增加额外查询。</summary>
public static Task<VerdaccioPackageInfo[]> FetchRemotePackagesAsync(string registryUrl, string apiPath, CancellationToken token, bool includeReleaseTimes)

/// <summary>按编辑器本地时区生成独立展示的 24 小时制发布时间。</summary>
public static string FormatReleaseTime(string releaseTime)

/// <summary>
/// 根据远程包信息和本地已安装版本构建显示条目列表（按 DisplayName 排序）。
/// </summary>
public static List<PackageDisplayEntry> BuildDisplayEntries(VerdaccioPackageInfo[] remotePackages, string registryUrl)
```

包清单查询按仓库合并同时发起的请求，每个调用方可单独取消等待。清单带有 `ETag` 时，下次查询带上该标记，收到 `304` 后使用上次验证的正文。查询失败仍报告失败，保留的清单供下一次条件查询使用。

详情时间统一存为包内 `nova.releaseTime`（UTC ISO 8601，精确到秒，例如 `2026-10-26T08:09:10Z`）。正式发布器在公网、内网签名前记录；消费侧只读，不修改已发布包或用文件修改时间回填。

- `VerdaccioPackageInfo.VersionReleaseTimes`：按精确版本记录有效时间；包内字段优先，旧包回退仓库完整元数据的 `time[版本号]`。不使用 `created`、`modified` 或其他版本时间代替。
- `PackageDisplayEntry.LatestReleaseTime`：远端最新版本的时间，供详情独立的 `Release Time` 行显示；本地版本不展示时间。
- 四参数拉取入口仍保留原有语义：`includeReleaseTimes=true` 时等待全部时间查询后返回，最多并发 4 个元数据请求；调用方取消令牌照常传播，单包失败只使该包时间未知。现有三参数入口继续只查列表，窗口、自动更新和 Agent 包操作均可直接使用，不额外等待全部版本元数据。
- 窗口先通过三参数入口取得列表并调用 `BuildDisplayEntries`，再使用内部 `RefreshDisplayEntryReleaseTimesAsync` 原位补齐缺失的时间。该入口复用既有元数据读取与精确版本匹配，跳过已有有效时间的条目，最多并发 4 次；仅写 `LatestReleaseTime`，每个包补齐后回调界面刷新，不覆盖安装状态、依赖或其他字段，不新增消费端 Action。
- 后台批次绑定列表的原始仓库 URL 和取消令牌；刷新、改址或关闭窗口时取消。单包请求失败不影响已经展示的列表，结果按原包名和精确最新版本校验后才回填，版本漂移或取消时废弃。
- `FormatReleaseTime` 输出 `yyyy/MM/dd HH:mm:ss`，转换为编辑器本地时区；非法或缺失时间显示 `未知`。原始版本字段不包含时间，不改变比较、安装、缓存或依赖规则。

### 本地版本读取

```csharp
/// <summary>
/// 从 Unity 当前已注册包及其 resolvedPath/package.json 读取实际安装版本。
/// </summary>
/// <returns>包名到版本号的字典，读取失败返回 null。</returns>
public static Dictionary<string, string> ReadInstalledVersions()
```

`packages-lock.json` 只表示 UPM 期望解析图，不再作为“已安装”证据。PlugPals 会联合核对 `manifest.json`、lock、Unity Registered Packages、`resolvedPath` 与实际 `package.json`：声明或锁定版本未形成有效注册包、注册包带解析错误、路径或元数据缺失、实际版本与 lock 不一致时，条目标记为 `ResolutionFailed`，不会显示成“已安装”。开发仓通过 manifest 直接声明的 `file:` 包是明确例外：只有引用目录真实存在且 `package.json` 包名、版本有效时才视为已安装，以兼容 `file:../Assets/Framework` 这类源码开发形态。

lock 中 `local` / `embedded` 来源的 `file:` 值是目录引用，比较前会读取该目录的 `package.json` 并核对包名与版本。读取失败时保留原引用作为失败依据，不把有锁定记录的包当成未安装。有效内嵌包显示实际版本，并按 `NonRegistry` 处理；即使 manifest 仍声明仓库版本，也不提供仓库升级或加入一键升级。lock 中的 `local` / `git` 来源同样保留非仓库身份；真正的缺包、无效元数据与版本不一致仍显示解析失败。

### manifest 操作

```csharp
/// <summary>
/// 读取 manifest.json 并反序列化（仅解析 scopedRegistries 和 dependencies）。
/// </summary>
public static ManifestData ReadManifest(string manifestPath)

/// <summary>
/// 将 ManifestData 变更合并回原始 manifest.json（保留未建模字段，JObject 局部更新）。
/// </summary>
public static void SaveManifest(string manifestPath, ManifestData manifest)
```

### 包安装/卸载

```csharp
/// <summary>
/// 安装指定包到 manifest.json 并触发 UPM 解析；安装前执行 CheckDependencies 做依赖预检（零额外联网），缺失库时中止并弹引导窗口。
/// </summary>
public static bool InstallPackage(string manifestPath, string registryUrl, string registryName, PackageDisplayEntry entry, IReadOnlyDictionary<string, RegistrySource> knownRegistryPackages)

/// <summary>
/// 从 manifest.json 中卸载指定包并触发 UPM 解析。
/// </summary>
public static void UninstallPackage(string manifestPath, string registryUrl, PackageDisplayEntry entry, ISet<string> registryUrlsNeededByOthers)

/// <summary>
/// 延迟触发 UPM 包解析，优先使用 Client.Resolve（Unity 2020.1+），不可用时回退 AssetDatabase.Refresh。
/// </summary>
public static void ResolvePackages()
```

### 安装与一键升级

单包 `InstallPackage` 和一键升级共用 `InstallPackages`。先在内存中收齐各来源的目标版本，再按整批结果检查库与依赖。重复包名、非仓库目标或缺库会阻止整批提交。

对目标直接依赖的 Nova 包，同批目标按拟安装版本检查。未参与升级的仓库依赖若实际版本高于项目清单要求，只有锁定版本与实际注册版本一致才采信。目录覆盖沿用本地包校验规则。未固定的传递依赖仍交给 UPM 解析。

预检通过后，[ImportantUpdates](../EditorUtil.ImportantUpdates/EditorUtil.ImportantUpdates.md) 一次记录本批目标，工具层一次替换清单并安排一次 Resolve。替换失败会撤销本批记录。清单提交后 UPM 下载或解析失败不会自动回滚。安装稳定后，从实际安装包的 CHANGELOG 提取重要声明，单包只显示当前包，一键升级合并展示。普通更新的“跳过版本”不会确认重要声明。

### 升级中出现编译错误或缺少功能

升级 SDK 或 Kit 时，受保护的程序集会等依赖达到要求后再编译。发布包按自身声明检查 Framework 版本，跨子包的运行时、编辑器和测试程序集也可分别等待对应依赖。已发布的旧版本沿用原有条件。只升级 Framework 不会改写旧包的编译规则。

如果出现成组的 `CS0234` 或 `CS0246`，或升级后找不到渠道，先在“已安装”页检查“解析失败”。核对消费包的 `package.json`、项目锁定版本和 Unity 实际注册版本。仓库包可在 PlugPals 中更新或重试，本地目录与 Git 引用需从原来源修复。版本满足后仍报错时，检查被引用程序集的第一条编译错误、平台条件和实际引用。请保留 Console 的完整记录，复验从提交到重载结束的每一轮编译及功能是否恢复。

构建时还会在发现 SDK 处理器之前[检查 SDK 和 Kit 的直接依赖](../EditorUtil.Build/EditorUtil.Build.md#sdk-和-kit-依赖检查)。该检查独立于窗口和渠道程序集。

### Agent 单包 Adapter

消费端 Skill 的稳定入口为安装/升级 Action `nova.project.upm.manage-latest` 与独立卸载 Action `nova.project.upm.uninstall-direct`，由 `EditorUtil.AgentActions` 提供统一 Registry、一次性计划、确认令牌、资源锁与结果协议；这些 Handler 复用以下 PlugPals 领域实现，不复制 UPM 业务逻辑。

任务所需 package 的自主选择与安装遵循 [NA-014：授权范围、实时合同和恢复回执约束实际执行](../../../Onboarding/DEVELOPMENT_CONSTRAINTS.md#na-014授权范围实时合同和恢复回执约束实际执行)。已有长期安装授权覆盖精确计划时，不重复要求用户逐包批准；每次执行仍绑定实时 Plan/token，漂移后重新计划，Resolve 后独立 Verify。授权成立、机器计划确认和安装成功是三个不同判断，重要声明的人工阅读确认仍按原规则处理。

```csharp
public static Task<ProjectPackageOperationPlan> PlanProjectPackageOperationAsync(
    ProjectPackageOperationRequest request,
    CancellationToken token)

public static Task<ProjectPackageOperationResult> ExecutePlannedProjectPackageOperationAsync(
    string planId,
    bool confirmed,
    CancellationToken token)

public static ProjectPackageOperationResult VerifyProjectPackageOperation(
    ProjectPackageOperationReceipt receipt)
```

领域适配支持 `install-latest`、`upgrade-latest` 与 `uninstall`，卸载使用独立 Action。不接受指定版本、降级、任意 registry、来源切换或 Framework 自身。Plan 要求完整读取全部已配置 registry。Execute 只消费一次授权已覆盖、token 匹配且未漂移的计划，提交后返回 `partial`。安装和升级须等 Unity 稳定，由 Verify 同时核对 manifest、packages-lock 精确版本、锁定来源 URL、目标包的实际注册版本及 Nova 直接依赖是否就绪。卸载前遍历 packages-lock 依赖图并检查共享 registry。

### 版本比较

```csharp
/// <summary>
/// 比较本地版本与远程版本，确定包安装状态。
/// </summary>
public static PackageStatus CompareVersions(string local, string remote, bool isNonRegistry)

/// <summary>
/// 根据包名前缀判定包分类（SDK / Kit / Framework / Other）。
/// </summary>
public static PackageCategory CategorizePackage(string packageName)
```

### Samples

```csharp
/// <summary>
/// 读取已安装包的 Samples 列表（基于 UPM 标准 Sample.FindByPackage）。
/// </summary>
/// <returns>Samples 列表，无声明时返回空数组（不返回 null）。</returns>
public static IReadOnlyList<Sample> GetPackageSamples(string packageName, string version)
```

### CHANGELOG 拉取

```csharp
/// <summary>
/// 异步获取指定包版本的更新日志，优先命中本地缓存（永久缓存）；
/// 缓存缺失时从 Verdaccio 下载 tarball 解出 CHANGELOG.md 并缓存。
/// </summary>
/// <param name="registryUrl">Verdaccio 仓库地址（如 https://upm.solotopiax.com）。</param>
/// <param name="packageName">UPM 包名。</param>
/// <param name="version">目标版本号。</param>
/// <param name="token">取消令牌。</param>
/// <returns>缓存后的 CHANGELOG.md 绝对路径；失败返回 null。</returns>
public static async Task<string> FetchChangelogAsync(string registryUrl, string packageName, string version, CancellationToken token)
```

缓存路径：`Library/Nova/Changelog/<packageName>/<version>.md`（相对工程根目录，永久缓存）。

缓存命中直接返回绝对路径；未命中时流程：下载 tarball → 调用系统 `tar` 解压 `package/CHANGELOG.md` → 移动到缓存目录，tarball 和临时解压目录在 `finally` 块中清理。

失败情形（HTTP 错误 / 包内无 `CHANGELOG.md` / tar 解压失败 / 操作取消）均返回 `null`，调用方负责向用户给出提示。

---

## §9 关键算法

### 安装前依赖预检与缺失库引导（CheckDependencies）

触发时机：点击某包的「安装/更新」按钮时，`CheckDependencies` 立即执行，使用 `PlugPalsWindow` 打开时已 fetch 到内存的外网（upm.solotopiax.com）与内部云（4874）包列表做判定，**零额外联网**。

判定数据源：目标包的 `dependencies` 字段（必须完整声明，不遗漏）。`nova.requiredLibraries` 仅作展示/提醒元数据（`displayName`、`purchaseUrl`），不参与命中判定。

每个依赖按以下顺序短路判定，命中任一即跳过（不进入缺失集）：

1. **`com.solotopia.` 前缀**（`IsSolotopiaPackageName`）：主包本身及同源包，安装时 scope 已配，UPM 可自动解析。
2. **`com.unity.` 前缀**（`IsUnityPackageName`）：Unity 官方默认 registry 兜底，无需额外配置。
3. **被包自带 `nova.scopedRegistries` scope 前缀覆盖**（`IsCoveredByDeclaredRegistries`）：依赖由包声明的私有仓库提供（如 MAX 包声明的 AppLovin 仓库），安装时写入该私有仓库的 scoped registry，但依赖本身保持为主包 `package.json` 的传递依赖，不展开写入项目顶层 `manifest.dependencies`。
4. **被项目 `manifest.json` 已配 `scopedRegistries` scope 前缀覆盖**（`IsCoveredByProjectScopedRegistries`）：用户已为该依赖手工配置好私有仓库（典型场景：OpenUPM 提供 `com.google.external-dependency-manager`），不再误判缺库、也不再尝试自动配 scope，交由 UPM 解析拉取。
5. **本地已安装**：Unity Registered Packages 中存在该包，且 `resolvedPath/package.json` 可读取、包名与版本有效、注册信息不含解析错误。
6. **命中内存 registry 包列表**：依赖名存在于已 fetch 的外网或内部云包列表中 → 记为「待自动配 scope 安装」（进 `ToAutoScope`），并记录来源（`RegistrySource`：外网/内部云）。

以上均不命中 → 判为**缺失库**（进 `Missing`）。

**有缺失库时**：打开 `PlugPalsMissingRequiredLibrariesWindow`，展示各缺失库的 `displayName`（取自 `nova.requiredLibraries`）与 `purchaseUrl`（购买地址），并附「Solotopia 成员请到内部云仓库自行安装」提示。**本次安装中止，不写 manifest**。

**无缺失库时**：对每个 `ToAutoScope` 依赖按其 `RegistrySource`（外网/内部云）调用 `EnsureScopedRegistry` 自动配 scope；再为主包配 scope、写主包到 `manifest.dependencies`、触发 UPM Resolve。被包自带 `nova.scopedRegistries` 覆盖的依赖不写顶层，随主包 package.json dependencies 由 UPM 作为传递依赖解析；旧版 PlugPals 曾写入顶层的同类依赖仍会在卸载主包时兼容清理。

宏机制说明：PlugPals **不再注入或管理任何宏**。旧的 `requiredLibraries.defineSymbols` 注入、`PlugPalsInjectedDefines.json` 账本、后台审计弹窗、会话级抑制、以及「scope 已注册」判据均已移除。可选库的宏改由各 asmdef 的 `versionDefines` / `defineConstraints`（Unity 原生「某包存在→自动定义某宏」机制）自行处理。

### CHANGELOG 缓存与下载策略（FetchChangelogAsync）

1. 计算缓存路径 `Library/Nova/Changelog/<packageName>/<version>.md`，命中直接返回绝对路径（永久缓存，不校验内容）。
2. 构造 tarball URL：`<registryUrl>/<packageName>/-/<pkgBaseName>-<version>.tgz`。
3. 下载 tarball 字节写入 `Library/Nova/Tarballs/<pkgBaseName>-<version>.tgz`。
4. 调用系统 `tar -xzf <tarball> -C <extractDir> package/CHANGELOG.md` 仅解压单文件（`RunTarExtract`，超时 15 秒）。
5. 将解压出的文件移动到缓存目录，`finally` 块删除 tarball 和临时解压目录。

### 包状态判定（CompareVersions）

1. `local == null` 时：仓库包记为 `NotInstalled`，非仓库引用记为 `NonRegistry`。
2. `isNonRegistry == true` 时：只要本地已存在，一律返回 `NonRegistry`，不因为远端版本变化转成 `Upgradeable`。
3. 普通仓库包仅在 `remote > local` 时返回 `Upgradeable`。
4. `local == remote` 与 `local > remote` 都返回 `Installed`。

### manifest.json 局部更新（SaveManifest）

使用 `JObject` 局部合并：读取原始 JSON → 仅覆盖 `scopedRegistries` 和 `dependencies` 两个字段 → 保留 `testables`、`enableLockFile` 等未建模字段。`scopedRegistries` 为空时从根对象删除该字段（避免空数组残留）。

---

## §11 使用示例

### 拉取远程包列表并构建显示条目

```csharp
// CheckUpdate 内部用法示例
VerdaccioPackageInfo[] remotePackages = await EditorUtil.PlugPals.FetchRemotePackagesAsync(
    "https://upm.solotopiax.com",
    "/-/verdaccio/data/packages",
    CancellationToken.None);

List<EditorUtil.PlugPals.PackageDisplayEntry> entries =
    EditorUtil.PlugPals.BuildDisplayEntries(remotePackages, "https://upm.solotopiax.com");
```

### 拉取 CHANGELOG

```csharp
string changelogPath = await EditorUtil.PlugPals.FetchChangelogAsync(
    "https://upm.solotopiax.com",
    "com.solotopia.nova.framework",
    "1.2.0",
    cancellationToken);

if (changelogPath != null)
{
    // 读取文件内容展示到窗口
    string content = Util.SysIO.File.ReadAllTextSync(changelogPath);
}
else
{
    Log.Warning("未能获取 CHANGELOG，请检查网络或确认包内含 CHANGELOG.md。");
}
```

---

## §13 关联文档

- [EditorUtil.md](../EditorUtil.md) — EditorUtil 工具集概览
- [EditorUtil.CheckUpdate.md](../EditorUtil.CheckUpdate/EditorUtil.CheckUpdate.md) — 版本检查工具（依赖本类 `FetchRemotePackagesAsync` / `ReadInstalledVersions`）
- [PlugPalsWindow.md](../../Windows/PlugPalsWindow.md) — UPM 包管理窗口（依赖本类所有公有接口）
- [Editor.md](../../Editor.md) — Editor 层级总览

## 来源、解析状态与后验的实际范围

列表和安装后验均以 `ReadInstalledVersions` 核对 Unity 注册状态。依赖要求来自当前锁定包，不能用仓库最新版要求判断旧安装。单独调用 `ResolveInstalledVersion` 对仓库包只提供锁定版本。安装核验通过后仍须按任务验证实际编译和运行。卸载核验还需确认 manifest 与 lock 可读，避免误把读取失败当作两个文件都无此包。

安装、升级在 Plan 和 Execute 查询仓库前后核对忙碌状态和 manifest / lock 指纹，变化时须重新计划。指纹不含实际包内容和仓库存档，远端同版本的元数据变化仍可能遗漏。确认、资源锁和 Play Mode 限制由 Action 组合。

版本预检限于 Nova 直接依赖，完整递归图和第三方版本由 UPM 解析。自动 scope 取包名前两段，同 URL 的声明可能覆盖已有 scopes。窗口卸载时对主 scope 和旧版顶层依赖的清理缺少完整归属记录，不能套用 Agent 卸载的消费者保护。

保存时保留未知顶层字段，在同目录准备临时文件，复核原文后整体替换。安装以预检开始时读取的原文为准，未提供跨进程互斥。仓库存档失败可能只告警。版本比较会剥离预发布部分，未覆盖完整 SemVer 规则。Git 缓存目录也不能证明实际加载的 revision。

CHANGELOG 缓存按包名/版本，不含 registry，跨源同名同版本可能复用旧日志。tar 先同步 ReadToEnd 再进入15秒等待，stdout未排干，不能承诺总耗时15秒；token不终止 tar。下载/解压错误通常 null，但 finally 清理仍可外抛、并发同名临时路径可冲突。Sample Import 覆盖旧导入，不提供整批事务。
