# PipifySteps

## 把小步骤组合成项目流程

在 Unity 的 `Nova/Open Pipify` 选中目标批次，用步骤列表的加号按分类添加，设置参数、排序后保存。也可以告诉 Codex “创建一个批次，确认当前是 Android，导出 UI 表 UIs.xlsx 的数据，再检查生成的 JSON 有 UI1 字段”。只要求配置时到保存为止，要求运行时再核对实际产物。

| 想做什么 | 步骤 | 输入和边界 |
|---|---|---|
| 全部表只导数据、只导类型 | `export.excel.data`、`export.excel.code` | 复用全量清单中的 10 个数据步骤（含支持语言）或 9 个类型步骤。均不含 Config、Proto。仅导类型时，依赖既有数据的导出器仍要求数据已就绪 |
| 只跑一条 Luban 输出描述 | `export.table.description.data`、`export.table.description.code` | 同时填 `ProjectId`、`DescriptionId`。按该描述的目标导出，可能产生多个文件 |
| 只跑一张界面表 | `export.ui.unit.data`、`export.ui.unit.code` | 填 `SourcePath`，使用正式预演和单文件导出，保留共享配置及生成文件归属检查 |
| 只跑一张声音表 | `export.sound.unit.data`、`export.sound.unit.code` | 按 `SourcePath` 匹配已配置单元，从该单元读取输出路径 |
| 只跑一张预设或自定义震动表 | `export.vibrate.emphasis.unit.data`、`export.vibrate.emphasis.unit.code`、`export.vibrate.custom.unit.data`、`export.vibrate.custom.unit.code` | 各自在对应源目录查找精确 `SourcePath` |
| 运行前检查 | `check.platform`、`check.scene`、`check.package` | 分别核对 `Target`、已保存的活动场景 `ScenePath`、已注册包 `PackageName` 与可选精确 `Version`。不会切平台、打开场景或安装包 |
| 选取文件 | `artifact.asset`、`artifact.player` | 前者按 `AssetPath` 读取项目 Assets 文件，拒绝链接。后者只接本批最近成功打包报告的文件，导出目录不适用。结果名填 `Output` |
| 检查体积和结构 | `check.file_size`、`check.json` | 用 `Input` 指向上游文件。前者按字节检查 `MinBytes` 和 `MaxBytes`，默认非空且不限上限。后者检查 16 MiB 以内 UTF-8 JSON 的对象或数组，可用 `RequiredField` 检查根对象字段是否存在，不检查业务值 |
| 检查文件是否改变 | `artifact.sha256`、`check.sha256` | 计算步骤读取 `Input` 并将摘要字符串发布到 `Output`。比对步骤重新读取 `Input`，与 `Expected` 指定的上游摘要比较 |

单元的 `SourcePath` 是组件源目录下已配置的精确相对路径，含扩展名。缺失、重名或范围不支持时停止，不回退整表。单个源也可能更新共享配置或类型，先核对原模块的写入和删除清单。生成代码后仍需验证实际编译。某一步失败会中断后续步骤，已完成的写入不会自动撤销。

### 组合例子

1. 把 `check.platform` 的 `Target` 设为 `Android`，接 `check.scene`，填本项目启动场景路径。
2. 加 `export.ui.unit.data`，填组件中确实存在的 `UIs.xlsx`。加 `artifact.asset`，填该单元实际的 JSON 输出路径，`Output` 设为 `ui`。
3. 加 `check.file_size` 和 `check.json`，两步的 `Input` 均填 `ui`。按正式数据结构填写必需字段。
4. 如需验证后续步骤没有改动这个文件，在它们之前用 `artifact.sha256` 读取 `ui`，输出 `ui-before`。在它们之后用 `check.sha256` 读取 `ui`，`Expected` 填 `ui-before`。

同一个输入可以给多步使用。处理下一张表时改用另一个结果名。接入项目代码见[定制步骤和结果交接](./PipifyContext.md#项目定制步骤)，从不同批次抽取步骤见[配置自动化](./EditorUtil.Pipify.ConfigurationEditing.md#从不同批次提取步骤)。

可选主图集步骤为 `spriteatlas.generate`（默认 `PreviewOnly=true`）与 `spriteatlas.recover`。仅项目主动加入的 Batch 会执行；实际生成应显式放在 Bundle 之前，旧 Batch 和直接 Bundle 入口不变。配置、输出归属、失败与恢复见 [图集生产](../EditorUtil.SpriteAtlasGeneration.md)。

`PipifySteps` 是 Pipify 的内置步骤目录。  
这页不再试图充当“所有 Step 参数字典总表”，而是回答三个更关键的问题：

- Pipify 现在到底能编排哪些流程？
- 常见批处理应该怎么组合这些 Step？
- 每一类 Step 的前置条件和失败点在哪里？

## 什么时候先看这页

优先看这页的场景：

- 你准备组一个新的 Batch，但不知道先后顺序。
- 你要判断某个能力应该走 `Pipify`，还是直接走菜单 / 独立工具。
- 你要查某个 Step 的职责，而不是想看所有参数细节。

如果你已经确定具体参数怎么写，继续看：

- [PipifyStepAttribute.md](./PipifyStepAttribute.md)
- [PipifyContext.md](./PipifyContext.md)
- 具体工具页，比如 `EditorUtil.BundleBuilder`、`EditorUtil.HybridCLR`、各导出器文档

## Pipify 当前覆盖的能力

### 1. HybridCLR 流程

目标：

- 生成或补齐 HybridCLR 产物
- 编译业务 DLL
- 拷贝 AOT / Game DLL

高频 Step：

- `hybridclr.validate_linkxml`
- `hybridclr.compile_dll_active_build_target`
- `hybridclr.generate_all`
- `hybridclr.copy_aot_dll`
- `hybridclr.copy_game_dll`

`hybridclr.generate_all` 正常返回后会调用现有 `ValidateLinkXml()`，按激活 ConfigMaster 当前坐标补全生成文件中的 AOT 保留条目；生成失败时直接终止，不补写、不重放。该后补只约束 Step 返回后的 XML；Generate 内部已完成的 AOT 裁剪，以及最终 Player 后的 AOT 拷贝仍分别验收，不能追溯认定已使用后补内容。

适合场景：

- 热更 DLL 产物刷新
- HybridCLR 完整预构建

### 2. Android 依赖准备

目标：

- 在 HybridCLR 或打包前解析 Android SDK 依赖。Unity EDM 2.2.0 和已支持的 Google EDM4U 使用同一个步骤。

高频 Step：

- `edm4u.android_resolve`

适合场景：

- Android 构建链起点
- 避免 `GeneratedLocalRepo` 缺失导致后续构建失败

### 3. 资源导出

目标：

- 从当前工程状态导出 Config / Table / UI / Localization / Network / Sound / Vibrate

高频 Step 族：

- `export.config`
- `export.table.data` / `export.table.code`
- `export.ui.data` / `export.ui.code`
- `export.localization.*`
- `export.network.*`
- `export.sound.*`
- `export.vibrate.*`

适合场景：

- 构建前统一刷新资源导出物
- 只重导某一模块的数据或代码

`export.config` 的参数区按 `Platform`、`Channel`、`DevelopMode` 顺序显示。`Platform` 是只读字段，每次显示和执行都同步为 Unity 当前 Active BuildTarget 映射的 `PlatformType`；新建条目与历史空参数条目的首次初始化会写入这一时刻的平台值以及当前激活 `ConfigMasterSO` 的 Channel / DevelopMode。历史 `ParamsJson` 中的平台值仍可读取以保持兼容，但不会成为执行真相。

`Channel` 下拉只显示可用于 Config 坐标的实际渠道，不显示 `None`；旧参数若仍保存 `None`，打开参数区后会归一为 `Official` 并将 Batch 标记为待保存。`Channel` 与 `DevelopMode` 仍可保存和按本次运行的 CLI 参数覆盖。`Platform` CLI override 会在覆盖完成后被 Active BuildTarget 再次同步而失效。执行时 Step 用“Active BuildTarget Platform + Step Channel + Step DevelopMode”显式调用 `EditorUtil.Config.Exporter.Export`，只更新目标 `ConfigRuntimeSO`，不会修改、标脏或保存 `ConfigMasterSO`；Unity 当前目标未映射为 Android / iOS / WebGL 时明确中断。

### 4. Bundle 构建

目标：

- 按目标资源类型选择标准 AssetBundle 或 RawFile 构建

高频 Step：

- `bundlebuilder.build`：`ScriptableBuildPipeline` + `AssetBundle`
- `bundlebuilder.build_raw_file`：仅针对 `PackRawFile` 资源，使用 `RawFileBuildPipeline` + `RawBundle`

适合场景：

- 资源包构建阶段

两个 Step 是独立的可选构建入口，不要求在同一 Batch 中连续运行。

两个 Step 的 `Target` 在 PipifyWindow 中均为只读字段，执行前强制同步 Unity 当前 `EditorUserBuildSettings.activeBuildTarget`；旧 `ParamsJson` 与 CLI 的 `Target` 值不生效。当前 BuildTarget 未映射为 Nova Android / iOS / WebGL 时，Step 会在构建前中断。`EditorUtil.BundleBuilder.BuildAssetBundle` / `BuildRawFileBundle` 的直接 API 仍允许调用方显式传 `Target`，该兼容语义不适用于 Pipify。

当当前目标为 WebGL 时，两个 Step 的 `BundledCopyOption` 只显示 `None`、`ClearAndCopyByTags`、`ClearAndCopyAll`；选择按 Tag 拷贝时显示 `BundledCopyParams`。选项下方会按当前选择提示适用的 `OfflinePlayMode` / `HostPlayMode`、需要随网页或 CDN 部署的资源，以及选错后的加载影响。`OnlyCopyAll` / `OnlyCopyByTags` 会被拒绝，因为它们可能残留旧首包文件。`ClearAndCopyAll` / `ClearAndCopyByTags` 的先清后拷由 YooAsset 构建管线负责；`None` 构建成功后由 Nova 精确清理 `Assets/StreamingAssets/yoo/<PackageName>` 及其 `.meta`，不会清空整个 `StreamingAssets`。Player 构建后处理根据官方 `BuiltinCatalog.bytes` 生成 `StreamingAssets/nova-webgl-layout.txt`，运行时读取该清单选择纯 CDN 或 StreamingAssets + CDN 文件系统组合。

### 5. Player 打包

目标：

- 生成安装包或工程导出产物

高频 Step：

- `build.package`

适合场景：

- 资源导出与 Bundle 构建之后的最终打包

`build.package.Target` 同样在 PipifyWindow 中只读展示并在执行前强制同步 Unity 当前 Active BuildTarget；旧 `ParamsJson` 或 CLI `Target` override 不会改变实际 Player 目标。当前 BuildTarget 未映射为 Nova PlatformType 时，在打包前中断。

### Google Play 上传

Google Play 发布使用独立 Step `googleplay.upload_aab`，添加在 `build.package` 之后即可自动接收本次成功构建的 AAB；默认内部测试草稿。一次性凭据、签名、轨道、更新说明与 CI 配置见 [Google Play 上传](PipifySteps.GooglePlay.md)。

### IAP 商品目录上传

安装 `com.solotopia.nova.framework.sdk.iap` 后会自动注册 `iap.product_catalog.upload`，分类为 `IAP`，显示名为“导出IAP数据到服务器”。该步骤没有参数配置项，也不会显示参数配置区域。

该 Step 读取当前激活且已导出的 `ConfigRuntimeSO`，与 IAP Config 商品列表中的“上传支付表到服务器”按钮共用 IAP 包内的静态上传入口。请求外层由明文 `head` 和 Base64 AES 密文 `body` 组成；Body 使用同一份导出物的 `AppAesKey/AppAesIV` 加密，两个值按 UTF-8 编码必须分别为 16 字节。Debug 上传测试服务器，Release 上传正式服务器；配置校验、取消、超时、网络异常或其他非 2xx 响应会抛错并中断 Batch。仅 HTTP 409 且业务码准确为 `CATALOG_VERSION_CONFLICT` 时，IAP 上传入口记 Warning 并让 Step 继续；该次商品表未生效，须核对表并使用新客户端版本重传。Framework 只提供通用注册和执行能力，不依赖 IAP 包。完整字段与失败条件见 IAP 包的 [按包定位：Nova/Doc/IAPProductCatalogProtocol.md](../../../Runtime/Modules/SDK/INDEX.md#sdk--kit-包文档发现)。

后台脚本接入的会话约定和来源见 [RES-009](../../../../Minds/3-Resources/RES-009-tools-admin-private-api-authentication.md)。当前 Step 的调用方式仍以上述 IAP 包内协议为准。

### 6. 系统外壳辅助

目标：

- 在批处理中打开目标目录，便于人工接力

高频 Step：

- `shell.open_folder`


适合场景：

- 构建产物落地后直接打开目录
- 导出完成后快速跳到目标位置检查结果

### 7. 批量 Excel 导出

目标：

- 用单个 `export.excel.all` Step 刷新所有 Excel 派生的数据、类型和辅助清单

固定顺序：

1. Table 数据 / 类型
2. UI 数据 / 类型
3. Localization 文本数据 / 类型、语言列表、字体数据 / 类型
4. Network HostKey 数据 / 类型、NetCmd 数据 / 类型
5. Sound 数据 / 类型
6. Vibrate Emphasis 数据 / 类型、Custom 数据 / 类型

该 Step 明确不执行 `export.config` 与 `export.network.proto`。它直接复用现有原子 Step，每个原子步骤前响应取消，首个失败即中断。

### 8. 飞书机器人通知

目标：

- 通过 `notification.feishu_webhook` 在 Batch 任意位置发送自定义文本通知

参数：

- `WebhookUrl`：窗口标签为 `Webhook URL`，使用密码框遮罩，但仍以明文保存在 PipifySettingsSO
- `MessageText`：窗口标签为“文案”，使用 3–8 行自适应 TextArea，可直接输入并保留换行排版

所有 Pipify Step 的字符串参数均由 Runner 在调用前统一解析 `{Platform}` / `{Channel}` / `{Package}` / `{Version}` / `{Time}`。其中 `{Platform}` 取 Unity 当前 Active BuildTarget 映射的 `PlatformType`（即当前激活 `ConfigMasterSO.CurrentPlatform`），`{Channel}` 取当前激活 `ConfigMasterSO.CurrentChannel`，从 canonical [Nova.prefab](../../../../Prefabs/Nova.prefab) 读取 YooAsset 默认资源包名，
Version 使用 `Application.version`，Time 使用该 Step 的统一解析时刻并格式化为 `yyyy-MM-dd-HH-mm-ss`。替换发生在 CLI 临时覆盖之后，只修改本次调用参数，不回写 ParamsJson。
参数区 HelpBox 会直接展示这些规则；未知占位符保持原样。

Step 发送飞书标准 `msg_type=text` 请求。参数为空、URL 无效、HTTP 失败、响应缺少业务码或业务码非 0 时均抛错中断；日志不会输出完整 Webhook URL。

### 9. CDN 资源部署

目标：

- 使用当前激活 `ConfigMasterSO` 已配置的 OSS Endpoint、密钥与固定路径前缀
- 在 Pipify Batch 中单独指定版本检查文件位置与热更资源目录位置

Step：

- `cdn.deploy`：显示名“批量部署资源到 CDN”，分类“CDN”

参数：

- `VersionCheckLocalFilePath`：窗口标签为“版本检查-本地文件位置”
- `VersionCheckRemoteFilePath`：窗口标签为“版本检查-云端文件位置”；当前维度 Config 的 `PresetOSSPath` 以前缀只读框显示
- `AutoLinkLatestVersion`：窗口标签为“自动关联最新版本”，默认 `true`；开启时 `LocalDirectory` 作为包根或版本目录锚点，参数面板实时显示最新完整版本目录并将输入框置为只读，执行前仍按 Config 相同的完整性与写入时间规则重新解析；失败时显示红色路径和错误说明
- `LocalDirectory`：窗口标签为“热更资源-本地目录位置”；自动关联开启时作为可编辑锚点，关闭时必须手工指向待部署目录
- `RemoteDirectory`：窗口标签为“热更资源-云端目录位置”；当前维度 Config 的 `PresetOSSPath` 以前缀只读框显示

四个路径都支持大小写敏感的 `{Platform}` / `{Channel}` / `{Package}` / `{Version}`，其中 `{Platform}` 取 Unity 当前 Active BuildTarget 映射的 `PlatformType`。执行时按当前 `Platform / Channel / DevelopMode` Resolve CDN 配置快照；其中 Platform 始终来自同一 Active BuildTarget，仅在快照中覆盖这四个路径和自动关联开关，不回写 `ConfigMasterSO`。自动关联的 `PackageFilePrefix` 取当前 ConfigMaster 当前维度的 YooAsset 配置，不读取 `YooAssetSettings.asset`。
随后直接调用 `EditorUtil.CDN.DeployAsync`，只上传计划内文件并由 OSS 覆盖同 Key；配置、目录或上传失败时抛错并中断 Batch。
版本检查本地与云端文件位置都非空时，该单文件会与热更资源目录合并进入同一上传计划。
参数区不提供独立部署按钮，部署只由 Pipify Runner 执行该 Step 时触发。

### 10. CDN 白名单部署

目标：

- 使用当前激活 `ConfigMasterSO` 已配置的 OSS Endpoint、密钥与固定路径前缀
- 在 Pipify Batch 中配置设备 ID、配置文件云端文件位置、三个 YooAsset 版本文件及其远端目录

Step：

- `cdn.whitelist.deploy`：显示名“白名单批量部署到 CDN”，分类“CDN”

参数：

- `DeviceIDs`：窗口标签为“配置文件-设备ID（每行一个设备ID）”，使用 3–8 行自适应 TextArea
- `WhitelistRemoteFilePath`：窗口标签为“配置文件云端文件位置”；填写包含 `.json` 文件名的完整对象位置
- `AutoLinkLatestVersion`：窗口标签为“自动关联最新版本”，默认 `true`；开启时以 `ManifestBytesLocalFilePath` 为锚点，参数面板实时显示同一最新完整版本的 `.bytes/.hash/.version` 并将三项置为只读，执行前再次解析；失败时显示红色路径和错误说明
- `ManifestBytesLocalFilePath`：窗口标签为“版本文件(.bytes)-本地文件位置”；自动关联开启时作为可编辑锚点
- `ManifestHashLocalFilePath`：窗口标签为“版本文件(.hash)-本地文件位置”
- `PackageVersionLocalFilePath`：窗口标签为“版本文件(.version)-本地文件位置”
- `RemoteDirectory`：窗口标签为“版本文件云端目录位置”；当前维度 Config 的 `PresetOSSPath` 以前缀只读框显示

执行时按当前 `Platform / Channel / DevelopMode` Resolve CDN 配置快照，其中 Platform 实时映射 Unity Active BuildTarget；仅覆盖上述七个内容参数，不回写 `ConfigMasterSO`。自动关联的三个文件名取当前 ConfigMaster 当前维度的 YooAsset 配置，不读取 `YooAssetSettings.asset`。设备 ID 按行解析，生成 `VersionsCheckWhiteList.json` 时统一去空、Trim 和去重；配置文件上传到
`WhitelistRemoteFilePath` 指定的完整对象位置，`.bytes/.hash/.version` 三个文件上传到 `RemoteDirectory`。配置文件位置为空或非法时仅跳过
配置文件，不回退到版本文件目录。五个路径支持大小写敏感的 `{Platform}` / `{Channel}` / `{Package}` / `{Version}`，其中 `{Platform}` 取同一 Active BuildTarget 映射值。部署只上传计划内文件并由 OSS 覆盖同 Key；任一实际上传失败时抛错并中断 Batch。

### 11. CDN 缓存清理

目标：

- 在 Pipify Batch 中按 Cloudflare Zone 批量清除指定 CDN 缓存 URL
- 参数只覆盖本次执行快照，不回写当前 `ConfigMasterSO`

Step：

- `cdn.purge`：显示名“批量清除 CDN 缓存”，分类“CDN”

参数：

- `ZoneID`：窗口标签为“Zone ID”
- `Token`：窗口标签为“API Token”，使用密码框遮罩，但仍以明文保存在 `PipifySettingsSO`
- `CachePaths`：窗口标签为“缓存路径”，使用 3–8 行自适应 TextArea；支持英文逗号、英文分号或换行分隔

执行时按当前 `Platform / Channel / DevelopMode` Resolve CDN 配置快照，其中 Platform 实时映射 Unity Active BuildTarget；仅覆盖上述三个 Cloudflare 字段，
随后调用 `EditorUtil.CDN.PurgeAsync`。URL 会去重并按每批最多 100 条顺序提交；参数非法、请求失败或
Cloudflare 返回业务失败时抛错并中断 Batch。

## 常见组合方式

### 1. HybridCLR 完整链

推荐顺序：

1. `edm4u.android_resolve`（Android 时）
2. `hybridclr.validate_linkxml`
3. `hybridclr.generate_all`
4. `hybridclr.copy_aot_dll`
5. `hybridclr.copy_game_dll`

适合：

- 要一次性拿到可用于运行时加载的完整 DLL 产物

### 2. 构建前资源刷新链

推荐顺序：

1. `export.config`
2. `export.table.data` / `export.table.code`
3. `export.ui.data` / `export.ui.code`
4. 按需追加 `localization / network / sound / vibrate`

适合：

- 正式构建前刷新所有高价值导出物

### 3. 完整打包链

典型顺序：

1. `export.config`
2. 按需追加其他资源导出 Step
3. 按目标资源选择 `bundlebuilder.build` 或 `bundlebuilder.build_raw_file`
4. `build.package`
5. `shell.open_folder`

适合：

- 一条龙产出资源包 + Player 包体

## 关键前置条件

### Config 导出

- 必须能通过 `EditorUtil.Config.WorkspaceActive` 定位当前激活 `ConfigMasterSO`
- `ConfigMasterSO.ExportTarget` 不能为空
- Unity 当前 Active BuildTarget 必须映射为 Android / iOS / WebGL 的 Nova `PlatformType`；该 Platform 为只读，且 ConfigMaster 中必须存在其与指定 Channel 对应的矩阵配置
- `PlatformType.None` 与 `ChannelType.None` 都不是有效 Config 坐标，`export.config` 会拒绝两者

### 组件型导出 Step

`Table / UI / Localization / Network / Sound / Vibrate` 这些 Step 都依赖：

- 当前活动场景里能找到 `Nova`
- 对应组件挂在 `Nova` 层级上

这类 Step 不是纯资产导出器，它们依赖“当前场景上下文”。

### HybridCLR

- 相关菜单链和 `EditorUtil.HybridCLR` 必须可用
- `copy_aot_dll / copy_game_dll` 之前必须先有 DLL 产物

### Bundle / Build

- 构建类 Batch 应先跑 `export.config`，再按目标资源选择 `bundlebuilder.build`（标准 AssetBundle）或 `bundlebuilder.build_raw_file`（`PackRawFile`）；需要 Player 产物时再运行 `build.package`
- `bundlebuilder.build`、`bundlebuilder.build_raw_file` 与 `build.package` 的 `Target` 均只读并随 Unity Active BuildTarget 同步；切换目标必须在 Unity Build Settings 完成
- WebGL Bundle Step 可选择 `None`、`ClearAndCopyByTags` 或 `ClearAndCopyAll`，分别生成纯 CDN、按 Tag 首包或全量首包布局；运行时何时请求资源仍由 `WebGLAssetStrategy` 独立决定
- 其他前置导出物必须已就绪
- `build.package` 的产物命名还依赖当前激活 `ConfigRuntimeSO` 的 `DevelopMode`
- `build.package` 的 `OutputFolderPath` 不做特殊字符清洗；相对路径基于项目根解析，绝对路径直接使用

## 常见失败点

- 当前场景没有 `Nova`：组件型导出 Step 会直接失败。
- UI Excel 校验、Luban 或暂存发布失败：`export.ui.data` / `export.ui.code` 会抛出异常并中断流水线，不再以完成任务返回。
- Sound/Vibrate 数据或类型批次返回 `false`：对应 Step 立即抛出异常并中断流水线，不会继续执行后续 Step；每个 Sound 或 Vibrate 区域只建立一次发布事务。
- `ConfigMasterSO.ExportTarget` 没配：`export.config` 会中断流水线。
- Unity 当前 Active BuildTarget 没有 Nova PlatformType 映射、或其与指定 Channel 的矩阵不存在：`export.config` 会携带实际 Platform / Channel / DevelopMode 坐标中断流水线；旧 ParamsJson 或 CLI 不可借由覆盖 Platform 绕过该门。
- HybridCLR 只跑了拷贝，没先生成 DLL：拷贝类 Step 会失去输入产物。
- Android 没先 `edm4u.android_resolve`：后续构建链可能在依赖目录上失败。
- 手动移除或跳过 `export.config` 后直接跑 `build.package`：文件名开发模式段会降级为 `Debug`，并输出 Warning。
- `PlayerSettings.bundleVersion` 或 `OutputFolderPath` 写入路径敏感字符：`BuildPackage` 不会替它们清洗，可能生成不适合 Xcode / shell / 文件系统的路径。

## 关键源码入口

关键源码：

- [PipifySteps.HybridCLR.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.Pipify/Steps/PipifySteps.HybridCLR.cs)
- [PipifySteps.Export.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.Pipify/Steps/PipifySteps.Export.cs)
- [PipifySteps.Export.All.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.Pipify/Steps/PipifySteps.Export.All.cs)
- [PipifySteps.Export.Helpers.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.Pipify/Steps/PipifySteps.Export.Helpers.cs)
- [PipifySteps.BundleBuilder.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.Pipify/Steps/PipifySteps.BundleBuilder.cs)
- [PipifySteps.Build.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.Pipify/Steps/PipifySteps.Build.cs)
- [PipifySteps.Shell.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.Pipify/Steps/PipifySteps.Shell.cs)
- [PipifySteps.Notification.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.Pipify/Steps/PipifySteps.Notification.cs)
- [PipifySteps.CDN.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.Pipify/Steps/PipifySteps.CDN.cs)

关键入口：

- `[PipifyStep(...)]` 特性声明
- `Helpers.ResolveConfigMaster()`
- `Helpers.ResolveComponentOnNova<T>()`

## 相关文档

- [EditorUtil.Pipify.md](./EditorUtil.Pipify.md)
- [PipifyContext.md](./PipifyContext.md)
- [PipifyStepAttribute.md](./PipifyStepAttribute.md)
- [EditorUtil.BundleBuilder.md](../EditorUtil.BundleBuilder/EditorUtil.BundleBuilder.md)
- [Editor.md](../../Editor.md)

## Output Naming In `build.package`

`build.package` 调用 `EditorUtil.Build.BuildPackage` 自动生成产物名，格式与清洗规则以 [EditorUtil.Build.md](../EditorUtil.Build/EditorUtil.Build.md) 为准。

当前关键规则：

- `PlayerSettings.productName` 只保留英文字母和数字；冒号、空格、引号、浪线、中文等都会被删除。
- `ConfigRuntimeSO.DevelopMode` 决定文件名中的 `Debug` / `Release` 段；找不到激活 ConfigRuntimeSO 时降级为 `Debug`。
- `PlayerSettings.bundleVersion` 原样拼入产物名，不做特殊字符清洗。
- `PackageParams.OutputFolderPath` 只负责定位输出文件夹；相对路径基于项目根解析，绝对路径直接使用，`~` 不会展开为用户 Home。
- iOS 后处理里的 entitlements 文件名当前只对 `Application.productName` 去空格，不复用产物名的字母数字白名单；启用 iOS capability 的工程仍应避免在 productName 中使用 Xcode / 文件系统敏感字符。

## Android Output Options In `build.package`

`build.package` exposes Android output options on `PackageParams`:

- `SplitApplicationBinary`
- `BuildAppBundle`

`SplitApplicationBinary` is declared above `BuildAppBundle`, so PipifyWindow draws it above the AAB switch. Both fields are Android-only output options: `BuildAppBundle` controls `EditorUserBuildSettings.buildAppBundle`, while `SplitApplicationBinary` controls `PlayerSettings.Android.splitApplicationBinary`. The Step passes both values to `EditorUtil.Build.BuildPackage`, which temporarily writes both settings, then restores them in `finally`.

### Android DevelopmentBuild AAB Signing Risk

When the PipifyWindow parameter Drawer first enters the following `build.package` combination, it immediately writes a Warning and displays a confirmation dialog:

```text
Target == Android
&& DevelopmentBuild == true
&& BuildAppBundle == true
&& !EditorUserBuildSettings.exportAsGoogleAndroidProject
```

In the current Unity build chain, this combination produces an AAB without an upload signature even when a keystore is configured. Choosing **取消并恢复** restores the entire `PackageParams` snapshot and does not write `ParamsJson` or mark the Batch dirty; choosing **仍要保留** persists the edited parameters normally. The dialog belongs to parameter editing and is not deferred until the Batch runs. To upload an AAB to Google Play Console, turn off `DevelopmentBuild` before packaging.

## Android Signing In `build.package`

`build.package` exposes Android signing parameters on `PackageParams`:

- `UseAndroidKeystore`
- `AndroidKeystorePath`
- `AndroidKeystorePass`
- `AndroidKeyalias`
- `AndroidKeyaliasPass`

These fields are visible only for Android builds, and the four value fields are visible only when `UseAndroidKeystore` is enabled. Password fields use `PipifyPasswordAttribute`, so `PipifyWindow` renders them with `PasswordField`; the stored value is still a normal string for `PipifySettingsSO` and CLI overrides.

When enabled, the Step temporarily writes `PlayerSettings.Android.useCustomKeystore`, `keystoreName`, `keystorePass`, `keyaliasName`, and `keyaliasPass`, calls `EditorUtil.Build.BuildPackage`, then restores the previous PlayerSettings values in `finally`. Missing signing fields fail before `BuildPlayer` runs.

## 独立热更与主包匹配

主包能启动，更新 DLL 后才出现 `MissingMethodException` 时，先核对设备实际安装的包和实际下载的资源版本，再对照下列记录。仅凭异常名无法确认是开发构建开关导致的。

1. **制作主包。** 在 Pipify 中让 HybridCLR 步骤、资源构建和 `build.package` 按顺序执行。生成时临时对齐后续 Player 的 `DevelopmentBuild`，含 CLI 覆盖。启用 HybridCLR 的工作区在打包成功且未取消时，按 Unity 构建报告保存真实开发开关和构建标识。文件名里的 Debug / Release 表示配置环境，不能判断开发开关。
2. **保留构建记录。** 每个工作区、平台、已导出渠道及环境只保留最近一次成功记录。随目标主包归档项目内 `Library/Nova/Pipify/PlayerBaselines/<ConfigMaster GUID>/<平台>-<渠道>-<环境>.json`。仅保存标识和构建选项，不含签名凭据。没有导出配置时，渠道和环境记为 `None`。更换机器、清空 Library 或切回旧主包时，从对应构建存档原样恢复同一路径的文件，并核实报告标识。旧版没有可信记录时，用同批完整构建生成新主包，确认目标设备已切换后，再为它发布热更。
3. **独立更新。** 例如 `hybridclr.compile_dll_active_build_target` → `hybridclr.copy_game_dll` → `bundlebuilder.build` → `cdn.deploy`。无后续主包的组合在首次生成或拷贝前检查，后续 HybridCLR、Bundle 和 CDN 步骤前复查同一构建标识。基线缺失、损坏，工作区、平台、应用标识、应用版本、Android 版本号或 iOS 构建号、渠道、环境、HybridCLR 启用情况或开发开关不匹配，均中断流水线。需要调整开关时，在 Unity Build Profiles 里按主包勾选或取消 Development Build，重新编译、拷贝业务 DLL，核对该主包配套的 AOT 补充元数据后再构建资源。生成失败时检查此前已完成的步骤，避免重复部署。
4. **复验。** 分别用开发和非开发主包对照，反向设置应在生成前被拦截。匹配后核对实际使用的 DLL、AOT 元数据、资源清单和设备下载版本，再复测原调用。该检查只核对当前编译条件，无法证明手工复制的旧 DLL、指定的外部资源目录、线上主包或设备内容匹配。

只做本地 DLL 调试、只补全 link.xml、纯资源构建或单独上传现成目录不触发此检查。入口由 [Pipify Runner](EditorUtil.Pipify.Runner.md) 统一执行，原生 Unity 直接打包、单独执行底层构建函数不写入这份 Pipify 记录。

### Bundle 加解密字段

AssetBundle 与 RawFile 构建 Step 沿用 `BundleEncryptorClassName`、`ManifestEncryptorClassName`、`ManifestDecryptorClassName`，候选与排序和 YooAsset Bundle Builder 一致；不增加另一套方案配置。三个字段共用一个简短 HelpBox，只说明密钥在 Config → 通用配置 → 资源加解密配置中配置，以及清单 AES 对 AES、XOR 对 XOR。

Editor 构建按 PackageName 从激活且已保存的 `ConfigMaster.ResourceEncryption` 读取密钥，不写入 Step JSON，不从独立 JSON 或环境变量覆盖。顶部保存只保存配置；顶部导出或 `export.config` 生成客户端密钥源码。配置与生成文件共同纳入项目私有仓库，客户端解密由 Nova 自动接入。详见 [资源加解密](../../../Runtime/Modules/Asset/ResourceEncryption.md)。

## 各类 Step 的真实完成边界

Build Step 先清本 Batch 最新产物，只接受 Succeeded 报告，随后取消也不记录为可上传成功；文件名 DevelopMode 来自 Runtime，DevelopmentBuild 是独立参数，Android 签名临时覆盖 finally 恢复但不校凭据有效，恢复异常可遮结果。Bundle/HybridCLR/EDM4U 薄 Step 不提供额外事务或强制取消。

领域导出调用内部全量 bool 入口，false 转异常停止；代码路径有时只是首个非空预检，真实发布由 Exporter/settings 决定。export.config 使用 active 平台和明确 channel/mode，不改 Master 当前坐标，但可生成密钥追踪路径；GenerateAll 成功后另 ValidateLinkXml，后补失败会保留已生成物，并非同一 Master/坐标原子读取。

CDN Step 用当前配置快照覆路径/凭据，不回写 Master；回调取消可能在远端已写后停止，无远端回滚。飞书 Step 会真实发消息，格式门只要求 HTTP(S)，未限定厂商 host；成功业务码不证明人已阅读，存在发送接口不产生自动发送授权。Shell 只 Reveal 本地路径，允许工程外路径；不存在时可回父目录/工程根，不执行 shell 命令。
