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
| [EditorUtil.PlugPals.Studio.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.PlugPals/EditorUtil.PlugPals.Studio.cs) | `partial EditorUtil.PlugPals` | 协作包的只读预览、来源与内容校验 |
| [EditorUtil.PlugPals.RegistryCatalog.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.PlugPals/EditorUtil.PlugPals.RegistryCatalog.cs) | `partial EditorUtil.PlugPals` | 共享包清单查询、条件请求及各仓库重试时间 |
| [EditorUtil.PlugPals.ReleaseChannels.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.PlugPals/EditorUtil.PlugPals.ReleaseChannels.cs) | `partial EditorUtil.PlugPals` | 读取工程署名，按仓库标签选择版本和对应的依赖、说明与时间 |
| [EditorUtil.PlugPals.ReleaseGuard.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.PlugPals/EditorUtil.PlugPals.ReleaseGuard.cs) | `partial EditorUtil.PlugPals` | 在预览、提交项目清单和重试解析前检查目标及依赖 |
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

/// <summary>按需补充发布时间，版本可见性规则与三参数入口一致。</summary>
public static Task<VerdaccioPackageInfo[]> FetchRemotePackagesAsync(string registryUrl, string apiPath, CancellationToken token, bool includeReleaseTimes)

/// <summary>按编辑器本地时区生成独立展示的 24 小时制发布时间。</summary>
public static string FormatReleaseTime(string releaseTime)

/// <summary>
/// 根据远程包信息和本地已安装版本构建显示条目列表（按 DisplayName 排序）。
/// </summary>
public static List<PackageDisplayEntry> BuildDisplayEntries(VerdaccioPackageInfo[] remotePackages, string registryUrl)
```

包清单查询按仓库合并同时发起的请求，每个调用方可单独取消等待。清单带有 `ETag` 时，下次查询带上该标记，收到 `304` 后使用上次验证的正文。查询失败仍报告失败，保留的清单供下一次条件查询使用。

**同一仓库中的版本选择**

- 包列表、自动提醒、手动检查和自动化安装都按当前工程生效的 Git `user.name` 选版。仅指定维护成员可见更高的 `rc` 候选版。读取失败、超时、缺失或不匹配时按普通成员处理。原有 `preview.N` 版本沿用原规则。
- 对同一包只展示一个目标。维护成员比较 `latest` 和 `rc` 指向的有效版本。候选版必须形如 `X.Y.Z-rc.N`，取同一仓库、同一包名、同一版本的完整记录。正式版追平后优先采用正式版。移除候选标签后不再推荐历史候选。
- 条件缓存只复用原始清单。切换成员后不能沿用上一次筛选的结果。普通成员看不到候选目标，正式目标也不能直接依赖候选。已安装版本保留，仍可卸载或升级到更高的正式版。选择安装、批量升级或重试解析时再次检查。
- 这项筛选只影响框架入口。直接查询仓库、查看项目清单或使用其他包管理工具仍可能看到候选记录。Git 署名可在本机更改，不能用于保护保密内容。

详情时间统一存为包内 `nova.releaseTime`（UTC ISO 8601，精确到秒，例如 `2026-10-26T08:09:10Z`）。正式发布器在公网、内网签名前记录；消费侧只读，不修改已发布包或用文件修改时间回填。

- `VerdaccioPackageInfo.VersionReleaseTimes`：按精确版本记录有效时间；包内字段优先，旧包回退仓库完整元数据的 `time[版本号]`。不使用 `created`、`modified` 或其他版本时间代替。
- `PackageDisplayEntry.LatestReleaseTime`：远端最新版本的时间，供详情独立的 `Release Time` 行显示；本地版本不展示时间。
- 三参数入口通常只读取聚合目录。维护成员或目录误列候选时会补查相应版本标签。四参数入口传入 `includeReleaseTimes=true` 时也会补查发布时间。每个仓库最多并发 4 个详情请求，共用 10 秒查询预算。单包详情失败时保留安全的普通目录行，无可用记录则不展示。调用方取消仍会终止查询。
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

[本地项目职责](../../Windows/PlugPalsWindow.md) 复用相同的版本读取逻辑。`ReadRoleModules` 在进入本地页、检测到注册换代或主动检查时读取本地记录，`DescribeRoleModule` 分别整理 Framework 与 Game Studios 的概况，不构造可安装条目。窗口只从已获取的同源列表取最新版本，无法核实时显示「未知」。本地概况不会更新清单、请求远端、触发包解析或恢复旧计划。当前程序集来源、制作包内容和职责是否可用仍由职责检查独立核对。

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

窗口启用期间监听 `UnityEditor.PackageManager.Events.registeredPackages`。回调只合并包名并撤销旧确认。窗口空闲后调用 `RefreshRegisteredPackages`，两仓共用同一组注册、锁与清单记录，按各自已加载的地址复核。首次展示和本地复核共用 `ApplyRegistrationState`，只更新行的本地字段，不发起额外仓库请求。无关包的注册通知不能结束目标包的「解析中」。若无法读取项目状态，窗口会撤下旧列表并提示重试。关闭窗口后取消监听。

列表按同一组注册版本、锁定版本和项目声明生成。窗口在排队时记录包名、起始版本和目标版本，在确认前后重新核对。`CommitInstall` 对每个目标检查 `MatchesInstalledVersions`，包括不涉及协作包的单个目标。原来未安装的包如果已出现，或原版本已变化，也必须刷新后重新确认。通过检查后才登记一次升级批次并替换清单。提交成功仍需等待 UPM 解析、Unity 注册和编译分别完成。

窗口和消费端 Agent 的 Game Studios 安装及升级计划共用 [UpgradeImpact](../../../../Scripts/Editor/EditorUtil/EditorUtil.PlugPals/EditorUtil.PlugPals.UpgradeImpact.cs) 的只读摘要。涉及 Framework 或 Game Studios 时，确认绑定批次、版本、来源、依赖、包元数据、项目选择与登记、清单和锁文件，以及当前包注册代次。提交前复查，旧版本已经变化、原本未安装的包已出现或计划与新列表不符时须重新确认。消费端 Agent 不接受直接修改 Framework 的计划。普通包不额外读取项目职责。仅重试解析时不进入安装流程。

**窗口卸载确认**　[折叠行和展开卡片](../../Windows/PlugPalsWindow.md)进入 `UninstallPackageCore`。窗口的 `ConfirmWindowUninstall` 在弹窗前记录目标名称、本地版本、清单和锁文件摘要，确认后检查当前行和摘要。Game Studios 另核对注册变化，复用弹窗前的职责检查结果，在取得同步锁前后比对项目选择和登记。等待确认时不持锁。取消或状态变化不会提交卸载。公开的 `UninstallPackage` 保持原调用方式，不代替调用方弹窗。

**已关闭却提示入口尚未核实**　若本地登记丢失，或仅恢复了空登记，原有文件可能仍被宿主发现。请保留文件，从「本地项目职责」检查[同名入口和恢复步骤](../EditorUtil.AgentSkills/EditorUtil.AgentSkills.md#已关闭为什么还能看到技能)。预览后出现同名入口会使原先的关闭确认失效。确认状态变化后重新预览，仍可升级至支持职责选择的版本。关闭时发现同名制作入口或链接，会暂停卸载 Game Studios。仅有同名工程入口时，单独核对工程冲突。

Framework 和 Game Studios 都要核对目标仓库、最长匹配作用域、锁定记录和实际安装版本。Framework 解析到高于清单声明的版本时，升级目标仍须高于已解析版本。整批合并作用域后再核对，其他包的附加声明也不能覆盖协作包已生效的仓库。卸载其他包时，保留协作包自己的直接声明和仍在使用的精确作用域。

**同版本仍提示来源不一致**　对每个包分别检查完整包名或点分段前缀，优先采用最长匹配。若同样长的匹配指向不同仓库，先解决歧义。没有匹配时，核对项目清单顶层 `registry`。未显式配置默认仓库时，职责检查仍可对照原锁定仓库和 Unity 注册。核对锁文件的来源、版本、直接或传递层级，以及 Unity 注册和磁盘元数据。制作包自身作用域正确时仍需核实 Framework 的有效仓库，两者可以不同。等解析完成后重新预览，不手改锁文件或清空缓存。

首次安装尚无已生效的绑定时，原流程可以为所选包添加精确作用域，保留项目默认仓库。若已有匹配范围指向其他仓库，先停止。SDK 和 Kit 专项资料仍要求明确声明的仓库来源，缺少时保留通用指引。

Framework 的可选 `nova.hookImpact` 包含 `schemaVersion`（整数 1）、`fromVersion`、`toVersion`、`scripts` 和 `configuration`。最后两个数组只接受已知事件名。直接依赖、锁定来源及版本与目标仓库相符时，按五项自动反馈的事件并集计数，`UnityMcp` 统计另列。旧包、跨版本、不能确定来源或数据不完整时显示待核实。首装提示成员自行审查。版本说明不代表本机信任、回调成功或实际弹窗次数。

对目标直接依赖的 Nova 包，同批目标按拟安装版本检查。未参与升级的仓库依赖若实际版本高于项目清单要求，只有锁定版本与实际注册版本一致才采信。目录覆盖沿用本地包校验规则。未固定的传递依赖仍交给 UPM 解析。

预检通过后，[ImportantUpdates](../EditorUtil.ImportantUpdates/EditorUtil.ImportantUpdates.md) 一次记录本批目标。工具层整体提交清单，成功后只安排一次 Resolve。[保存清单失败](#保存项目包清单失败)会撤销本批记录。清单提交后 UPM 下载或解析失败不会自动回滚。安装稳定后，从实际安装包的 CHANGELOG 提取重要声明，单包只显示当前包，一键升级合并展示。普通更新的“跳过版本”不会确认重要声明。

### 升级中出现编译错误或缺少功能

升级 SDK 或 Kit 时，受保护的程序集会等依赖达到要求后再编译。发布包按自身声明检查 Framework 版本，跨子包的运行时、编辑器和测试程序集也可分别等待对应依赖。已发布的旧版本沿用原有条件。只升级 Framework 不会改写旧包的编译规则。

如果出现成组的 `CS0234` 或 `CS0246`，或升级后找不到渠道，先在“已安装”页检查“解析失败”。核对消费包的 `package.json`、项目锁定版本和 Unity 实际注册版本。仓库包可在 PlugPals 中更新或重试，本地目录与 Git 引用需从原来源修复。版本满足后仍报错时，检查被引用程序集的第一条编译错误、平台条件和实际引用。请保留 Console 的完整记录，复验从提交到重载结束的每一轮编译及功能是否恢复。

构建时还会在发现 SDK 处理器之前[检查 SDK 和 Kit 的直接依赖](../EditorUtil.Build/EditorUtil.Build.md#sdk-和-kit-依赖检查)。该检查独立于窗口和渠道程序集。

### 清理前核对依赖

清理前可以直接问“哪些包依赖 GameLogin？先别卸载”，也可以用完整包名，例如“清理 UPM 包前，单独核对 `com.solotopia.nova.framework.kit.network.gamelogin` 的依赖影响”。只想先看入口时，可以说“只查包依赖”。

入口提示不会执行查询或卸载。简称只用于引导，不能据此确定安装的是哪个包。完成[当前工程的启动和入口检查](../../../START_HERE.md#日常研发的共同入口)后，按[只读就绪检查](../../../../Agents/Skills/nova-project-check-readiness/SKILL.md#只查包依赖)核实当前包。仅查依赖时无需打开 Editor、查询线上版本或执行卸载计划。

在项目根目录，用本次实际解析的 Framework 路径替换 `<FrameworkRoot>`。Windows 将 `python3` 换成 `py -3`。

```sh
python3 -B "<FrameworkRoot>/Agents/Tools/nova_capabilities.py" --root . package-impact com.solotopia.nova.framework.kit.network.gamelogin
```

命令只读本项目中已配置仓库的 Nova 包。核对项目声明、锁定来源、安装目录和元数据，列出每个直接依赖的要求与实际锁定版本，以及锁文件中直接引用目标的包 `requiredBy`。间接依赖的项目声明可为空。`index` 只表示可核实的包内文档入口。没有找到引用仍需另外检查业务代码、场景和配置，不能据此判断可以卸载。

只有 `success` 表示本次静态核对完成。目标名不合法返回 `blocked`，未在当前依赖图中找到返回 `not_applicable`。`partial` 时按 `reason` 说明缺口。文件正变化时等解析稳定再查。出现多个候选或声明冲突时保留现场。本地引用、嵌入包、Git 来源或当前安装版本未提供该命令时，在授权范围内按[框架位置与文档入口](../../../START_HERE.md#先确定框架位置与文档入口)核对实际绑定。无法确认的项保持未知，不改清单、缓存或信任设置。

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
/// 精确识别 Collaboration，其余按原有 SDK / Kit / Framework / Other 规则分类。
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

按工程使用 `Library/Nova/Changelog/by-source/<摘要>.md`。`ChangelogKey` 去掉仓库根地址末尾的斜杠，将地址、完整包名和版本用换行分隔，再对 UTF-8 字节计算 SHA-256，使用小写十六进制文件名。摘要只用于区分请求目标，不能验证包的内容或签名。仅按包名和版本保存的旧文件缺少来源，原地保留，首次查看会重新下载。

命中时直接返回绝对路径。未命中时只从该仓下载并提取 `package/CHANGELOG.md`，不会改查另一个仓库。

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

1. 先检查目标和取消状态。若来源、包名和目标版本对应的文件已存在，直接复用。同一地址同一版本的内容更新不会自动刷新缓存。
2. 构造 tarball URL：`<registryUrl>/<packageName>/-/<pkgBaseName>-<version>.tgz`。
3. 每个请求使用独立的 `Library/Nova/Tarballs/<请求标识>.tgz` 和相邻的 `extract-<请求标识>` 临时目录。
4. 调用系统 `tar -xzf <tarball> -C <extractDir> package/CHANGELOG.md` 仅解压单文件（`RunTarExtract`，超时 15 秒）。
5. 移动完整文件到缓存目录。同一目标已有另一请求先完成时复用已有文件。`finally` 只清理该请求的下载和临时目录。

### 包状态判定（CompareVersions）

1. `local == null` 时：仓库包记为 `NotInstalled`，非仓库引用记为 `NonRegistry`。
2. `isNonRegistry == true` 时：只要本地已存在，一律返回 `NonRegistry`，不因为远端版本变化转成 `Upgradeable`。
3. 普通仓库包仅在 `remote > local` 时返回 `Upgradeable`。
4. `local == remote` 与 `local > remote` 都返回 `Installed`。

### manifest.json 局部更新（SaveManifest）

使用 `JObject` 局部合并：读取原始 JSON → 仅覆盖 `scopedRegistries` 和 `dependencies` 两个字段 → 保留 `testables`、`enableLockFile` 等未建模字段。`scopedRegistries` 为空时从根对象删除该字段（避免空数组残留）。

### 保存项目包清单失败

安装、升级、卸载和同步仓库地址都要保存 `Packages/manifest.json`。PlugPals 在同目录写好临时文件，核对原文后再整体替换已有清单。替换阶段遇到共享冲突、文件锁冲突或无法移除旧文件（系统错误 32、33、1175）时，依次等待 20、40、80 毫秒，最多重试 3 次。每次重试都重新检查只读属性和原文，安装、升级及卸载还会核对 `packages-lock.json`。清单或锁文件已变化时，刷新列表并重新确认目标版本。

| 提示 | 处理方法 |
|---|---|
| 清单为只读 | 按项目的版本管理流程签出文件，或确认可编辑后取消只读。PlugPals 会保留原属性。 |
| 文件仍被占用，或系统无法移除旧清单 | 等待其他包操作结束，检查占用该文件的程序。错误 1175 也需要核对删除权限，仅凭错误码无法确定占用者。 |
| 访问被拒绝 | 核对清单和 `Packages` 目录的写入、删除权限。能创建临时文件也可能无法替换旧文件。 |
| 磁盘空间不足或其他系统错误 | 释放空间，或在 Console 中搜索 `PlugPals.SaveManifest`，按路径及错误码排查。 |

排除原因后再提交原操作，无需删除清单。安装或升级后，等待 Unity 完成解析，核对清单、锁文件和实际安装版本。卸载后核对直接依赖是否移除，修改仓库地址后核对同名仓库的 URL。整体替换的适用范围见 [PAT-118](../../../../Minds/2-Areas/Patterns/PAT-118-atomic-write-json-via-rename.md)。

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

## 协作包的验证范围

`com.solotopia.nova.collaboration.studio` 是隔离预览包，尚未发布。类别按包名精确匹配，不能凭相似前缀成为内容提供方。真实安装、单包和整批升级仍通过原有清单预检和 UPM 解析。包只声明对 Framework 的依赖，禁止夹带其他库、改写项目仓库、隐式降级或切换来源。检查旧版时使用旧版的要求，检查目标组合时使用本次选定的版本。普通项目不会自动安装。

读取资料与安装分开核对。该包没有 `file:` 目录补位，安装状态核对 Unity 注册目录、磁盘版本与锁定来源。实际取用只接受唯一注册的直接仓库包。内部 `PreviewStudio` 和 `ReadStudioGuide` 需要包外核实的内容摘要、本轮项目选择与可用入口。预览按已保存的职责集合展开，共用手册不增加对外入口。读取前后复核，来源不明、内容变化或入口被撤销时停止。诊断和安装均不批准个体权限。

制作包仅在隔离预览版本中使用宿主随附的确定摘要。`InspectRoles` 读取职责标签，`DraftSelection` 校验原选择和草稿，`PreviewRoles` 与 `ApplyRoles` 重新解析实际包后交给 [AgentSkills](../EditorUtil.AgentSkills/EditorUtil.AgentSkills.md) 规划、保存和复核。选择不会修改 UPM 清单。实际查阅前再次核对已应用的入口和修订。生产摘要分发、真实仓库安装以及日常会话按需取用仍待验证。包内自校验不能证明发布者身份，内容检查也不能在 Unity 导入前拦截脚本。

`StudioRelease` 为 `0.0.0-preview.1` 和 `0.0.0-preview.2` 分别记录内容摘要，两者都只声明 Framework `0.7.37` 为依赖下限。该版本号本身不能证明当前加载的 Framework 含有这些预览功能。`StudioTargetIssue` 在窗口确认和助手计划时检查目标，`PrepareInstall` 写清单前再次核对。未核准版本、依赖下限与记录不符、附带其他依赖或声明额外仓库时停止。整批操作也以当前已加载的 Framework 为准。需要新宿主时先单独更新并等其生效，再重新计划制作包。

助手的 `VerifyProjectPackageOperation` 核实声明、锁定与实际注册后，调用 `VerifyStudioInstall` 复核来源、依赖、包内文件清单与正文。尚未核实或内容损坏时返回 `partial` 并保留回执。通过后由 `StudioEntryStatus` 单独说明项目入口是否需要核对。包操作成功只说明包已核实。项目职责、个人设置和当前对话的发现结果需分开验证。`0.0.0-preview.1` 没有公开查阅操作，不能从另一版缓存补读。

如果归档检查通过，安装后却提示“制作包文件与已核对的内容不一致”，先核对实际注册目录、锁定来源和版本，再逐项比较归档和安装副本。UPM 9.21.3 会在安装副本 `package.json` 末尾追加 `_fingerprint`。`StudioPackageBytes` 仅在本工程 `Library/PackageCache` 中接受已验证的追加格式，并要求 40 位小写十六进制值的前 12 位与该包目录后缀一致。该字段不证明发布者身份。原始归档不需要指纹。

检查只在内存还原原件，仍按外部固定的清单摘要核验全部文件。其他差异会阻止查阅。保留项目选择和旧回执，核对原始包后再从「本地项目职责」检查 Game Studios，分别复核入口和实际查阅结果。不要手改缓存或重新生成摘要来消除提示。

仅使用基础和工程职责时从 Framework 本体行进入，也可从窗口的「本地项目职责」先检查本机已装包。当前有制作选择时不能仅因制作包缺失就改用纯工程。纯工程登记不提供制作查阅凭据。

`CurrentFrameworkInstallation` 和 `CurrentStudioInstallation` 均通过 `RoleFrameworkOwner` 核对当前 `EditorUtil` 所在程序集的所属包。Framework 必须是直接仓库依赖，声明、锁定来源、最长匹配作用域、唯一注册、实际位置与磁盘版本均须一致。开发仓的本地源码仍可在安装列表中显示，不能用作消费项目的职责凭据。纯工程入口不解析制作资料。

制作入口还核对 Game Studios 注册时声明的唯一依赖、锁文件和已验证的包内 `package.json`。三者对 Framework 的最低版本须一致，已加载版本须满足该下限。两包可以来自不同仓库，各自按有效作用域核对。任一包重新注册后，先重新检查，再预览或查阅。出现来源不一致时先保留团队选择和个人设置，等待 UPM 解析完成，再检查相应包及其来源。安装列表仍可浏览。

### 独立制作包的工作流查阅

`0.0.0-preview.2` 的技能合同声明只读操作 `nova.project.studio.read-guide`。通过 `nova_project_action` 的 `describe` 核对当前操作。经任务检查后确认本项目和当前会话已启用对应入口。先用 `{"skill":"nova-project-game-qa-testing"}` 查本职责目录，再用 `{"skill":"nova-project-game-qa-testing","workflow":"qa-plan"}` 查指定方法。每次分别计划、执行和验证。只有本次成功执行的 `data.payload.data.content` 携带资料，计划与回执不能回放正文。

先核对同步返回的 `data.action_id`、`data.operation` 和 `data.status`。外层 `success` 仅表示请求已处理。只采信本次 `execute` 且状态为 `success` 的正文，随后重新核验。后台计划与验证任务可能按 `request_id` 返回历史结果。核实当前状态时发起新的同步请求，或使用新的任务标识。旧任务的成功状态不能证明当前仍可查阅。

命中方法后会附带该行直接引用的角色、模板、评审、品类和指定章节。资料取自本次核验的相同内容，不跟随外部链接或加载整本资料。未安装、入口撤销、变更版本、跨职责和旧版未声明查询时均停止。不得改用旧缓存、任意 C# 或反射绕过。旧预览的入口按原版摘要核实后才可转换。

计划和执行各用当次[任务检查](../../../Onboarding/NOVA_ISSUES.md#在-codex-任务开始时检查审查状态)的 `skillDiscovery` 结果核对项目修订、制作入口集合和指定职责。个人停用、缺失或同名冲突只阻止本次涉及的入口。没有可靠的扫描结果或项目登记已变化时，暂停查阅，核实后重新规划。验证旧回执只核对包与项目登记，不会重新提供正文或证明当前个人可用。独立扫描不会刷新聊天，请另行核对当前会话与实际任务目录。

制作包的注册发生增删或替换时，即便版本、位置和内容相同，旧草稿、查询计划及查阅回执也要作废。域重载后同样需要重新计划。安装来源或位置改变时还需重新核实本地登记。重新计划不会自动授权。

## 来源、解析状态与后验的实际范围

列表和安装后验均以 `ReadInstalledVersions` 核对 Unity 注册状态。依赖要求来自当前锁定包，不能用仓库最新版要求判断旧安装。单独调用 `ResolveInstalledVersion` 对仓库包只提供锁定版本。安装核验通过后仍须按任务验证实际编译和运行。卸载后必须确认项目清单、锁文件和 Unity 注册表均可读，且三处都已移除目标包。状态未知时保留 `partial`，不自动重试。

安装、升级在 Plan 和 Execute 查询仓库前后核对忙碌状态和 manifest / lock 指纹，变化时须重新计划。涉及协作的版本操作还对照本次取得的目标元数据。仓库目录可能来自缓存，此检查不保证识别未返回的同版本改动，也不验证包内实际文件。确认、资源锁和 Play Mode 限制由 Action 组合。

版本预检限于 Nova 直接依赖，完整递归图和第三方版本由 UPM 解析。一般自动 scope 取包名前两段，同 URL 的声明可能覆盖已有 scopes。协作包优先复用已有正确范围，确需补充时只添加完整包名。卸载时只移除制作包直接声明，保留仓库范围。窗口与 Agent 都会检查直接声明及反向依赖。其他包的窗口卸载仍可能兼容清理旧版顶层依赖，Agent 则保留来源不明的旧声明。

制作包卸载还要核对已加载版本和锁定来源。若仓库范围覆盖同名本地或 Git 依赖，以实际锁定来源和项目声明为准。嵌入包不能仅靠去掉直接依赖完成卸载。制作入口仍启用时先按[窗口说明](../../Windows/PlugPalsWindow.md)停用并应用。写清单前与职责同步共用互斥锁，再校验项目选择、登记、清单和依赖锁。任一变化均须重新计划。解析后若包已移除而职责状态异常，保留 `partial` 并诊断，不重放卸载。

保存时保留未知顶层字段，在同目录准备临时文件，复核原文后整体替换。安装以预检开始时读取的原文为准，未提供跨进程互斥。仓库存档失败可能只告警。版本比较支持同一版本的数字 `preview.N` 先后顺序，未覆盖完整 SemVer 规则。Git 缓存目录也不能证明实际加载的 revision。

CHANGELOG 缓存按包名/版本，不含 registry，跨源同名同版本可能复用旧日志。tar 先同步 ReadToEnd 再进入15秒等待，stdout未排干，不能承诺总耗时15秒；token不终止 tar。下载/解压错误通常 null，但 finally 清理仍可外抛、并发同名临时路径可冲突。Sample Import 覆盖旧导入，不提供整批事务。
