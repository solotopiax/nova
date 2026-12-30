# Changelog

## [Unreleased]

## [0.2.2] - 2026-12-30

### Added

- 新增云存档请求前找不到配置的排查说明，区分启用、导出与运行时加载。

### Fixed

- 修正 SetGameVersion 的 XML 注释：GameVersion 仅写入后续 SetAsync/SetFullAsync 上传请求，Get 请求协议体不含该字段；与包内 Save.md 和请求协议保持一致。

### Changed

- 示例工程的域名表已更新，通用配置在「区域类型」填写 `Default`，也可按国家或地区配置域名，并用英文逗号分隔多个备用地址。

## [0.2.1] - 2026-12-08

### Added

- 云存档读取和保存的默认网络指令现随包提供。项目启用 Framework 的内置指令表后，可在 Network Inspector 打开表格调整路由，然后从内置指令表单独导出数据和类型。GameSaveDemo 已将这部分指令移入 `NetworkCmdsBuiltin.xlsx`。

### Breaking

- 云存档读取和写入固定使用 GameSaveGet 和 GameSaveSet。配置中心只需启用 Kit 并导出配置。旧项目使用过自定义指令名时，请将对应主机和路径填入 NetworkCmdsBuiltin.xlsx 的内置行，再导出内置表数据。

### Fixed

- 保留旧配置中保存的网络指令别名。选择稍后迁移时可继续使用原普通表，加载内置指令表后自动切换到包内标准名称。

## [0.2.0] - 2026-11-13

### Fixed

- GameSaveDemo 的八步预加载检查模块返回结果，不再把加载失败计作完成；加载失败时停留启动界面；重试从零进度开始，离开流程后忽略旧任务和旧弹窗回调。SDK 步骤只检查全局初始化调度，示例仍不强制安装统计 SDK。

### Changed

- 随包示例在网络配置加载后等待本次启动的同一轮 GM 应用配置，再继续后续步骤；拉取失败、超时或未配置时沿用当前配置，预加载重试不会重复发起拉取。示例需 Framework 0.7.9，安装本包时最低 Framework 依赖同步提升至 0.7.9。

- 完善云存档配置、接口与错误码文档的包内链接，并按实际安装包位置定位相关框架及登录文档。

## [0.1.16] - 2026-10-29

### Fixed

- 修复新导入示例在尚未生成平台 DLL 时因必要目录缺失而无法进行 Editor 演示的问题；发布保留生成目录骨架，导入后可重复恢复缺失目录，并保留已有文件。

## [0.1.15] - 2026-10-23

### Changed

- 对齐依赖版本：com.solotopia.nova.framework 0.7.0 → 0.7.3、com.solotopia.nova.framework.kit.network.gamelogin 0.1.8 → 0.1.18。

- 兼容声明调整为 Unity 6000.4.2f1，配合 Nova Framework 的 Unity 6000.4.x 支持范围。

## [0.1.14] - 2026-10-23

### Changed

- 最低依赖对齐至Nova Framework 0.7.0，与本轮发布的框架及 SDK 接口配套。

### Fixed

- 修复 GameSaveDemo APK 流水线的旧输出参数，改用 OutputFolderPath。

- 纠正文档中云存档与本地持久化职责及类型名称说明。

### Breaking

- 最低支持 Unity 6000.6.7f1，与 Nova Framework 基线一致。

## [0.1.13] - 2026-10-10

### Fixed

- GameSaveDemo 将 YooAsset 内置与缓存目录从 yooasset 统一为 yoo，重新导出配置，保持示例资源路径一致。

## [0.1.12] - 2026-09-04

### Changed

- GameSaveDemo 适配 Framework `0.6.26` 的 `IUIManager.OnOpenUIViewFail` 事件；最低 Framework 依赖同步提升至 `0.6.26`。

## [0.1.11] - 2026-09-02

### Changed

- GameSaveDemo 移除已废弃的 BestHTTP 热更程序集引用，并同步当前 Framework 配置快照。

## [0.1.10] - 2026-08-28

### Changed

- GameSaveDemo 移除 Launcher Prefab 上重复的 `TextLocalizing` 组件，统一由 Framework Launcher UI 文本渲染链处理。

## [0.1.9] - 2026-08-27

### Changed

- GameSaveDemo 在 Network 初始化前完成 Localization 加载与当前语言初始化。

## [0.1.8] - 2026-08-27

### Fixed

- 修复 GameSaveDemo 覆盖导入或包升级后路径重写遗漏的问题。

## [0.1.7] - 2026-08-20

### Changed

- 更新 GameSaveDemo 文档并移除重复场景监听，改由 Framework `0.6.16` 的统一 `SceneRoute` 接管；最低 Framework 依赖同步提升至 `0.6.16`。

## [0.1.6] - 2026-08-18

### Changed

- 将 Framework 最低依赖提升至 `0.6.15`，并保持 Luban `10.1.0` 与 GameLogin `0.1.8` 的最低依赖，保证独立安装时解析到同一依赖闭环。

## [0.1.5] - 2026-08-18

### Changed

- 将 Luban 最低依赖提升至 `10.0.7`，并将 GameLogin 最低依赖提升至 `0.1.7`，保证独立安装时解析到同一依赖闭环。

## [0.1.4] - 2026-08-13

### Breaking

- 移除云存档请求的明文调试开关；存档通信固定使用标准 Protobuf 与 AES 加密链路。

### Changed

- 将 Framework 与 GameLogin 最低依赖同步至本轮发布版本。

## [0.1.3] - 2026-08-06

### Changed

- `coreVersion` 从 `0.0.2` 同步为 `1.0.0`。

## [0.1.2] - 2026-08-04

### Breaking

- Proto `last_device_id` 统一改为 `last_devid`，生成属性改为 `LastDevid`；字段号不变，不保留旧属性别名。

### Changed

- GameSaveDemo 支持显式 UID 登录，并按 GameLogin 新身份语义构造请求参数。
- GameLogin 最低依赖提升至 `0.1.4`。

## [0.1.1] - 2026-08-03

### Changed

- GameSaveDemo 同步 Localization 支持语言表与 JSON / Binary 数据格式能力，并将 Framework 最低依赖提升至 `0.6.3`。

## [0.1.0] - 2026-07-29

### Changed

- 将 Framework 与 GameLogin 最低依赖分别提升至 `0.6.0` 与 `0.1.0`。
- GameSaveDemo 同步启动应用配置网络命令、运行时配置与场景覆盖。

## [0.0.18] - 2026-07-13

### Changed

- 提升 Framework、UniTask 与 GameLogin 的依赖下界，保证独立安装时完整解析到本轮 Unity 6000.5 兼容版本。

## [0.0.17] - 2026-07-13

### Changed

- 将 Nova Framework 的最低依赖版本提升至 `0.5.37`，避免安装时解析到仍使用旧契约的框架版本。

## [0.0.16] - 2026-07-08

### Fixed

- 清理 sample asmdef 克隆残留引用：删除代码未使用的 tga / appsflyer / ad 跨包程序集引用（从 MainDemo 模板克隆时带入，GameSaveDemo 实际未调用），避免消费工程未安装这些无关包时编译报 CS0234。
- 补全 sample 依赖声明：package.json dependencies 增加 com.solotopia.nova.framework.kit.network.gamelogin（GameSaveDemo 的登录/绑定/存档演示实际使用），修复消费工程 import sample 后缺对应程序集的编译失败。

## [0.0.15] - 2026-07-03

### Added

- `Save.GetFullAsync(string targetUid)` 重载，支持跨用户存档查询（ADR-069）：`targetUid` 为空时等价拉取当前登录用户自身存档，有值时拉取该 uid 的全部存档；跨用户查询权限由服务端校验，客户端仅透传目标 uid。

### Changed

- `PbNetGetGameDataReq` 新增 `target_uid` 字段，protobuf 重新生成；`SendGetFullAsync` 内部携带 `TargetUid` 透传。

## [0.0.14] - 2026-06-30

### Changed

- 依赖对齐：`com.solotopia.nova.framework`→`0.5.32`，修复公网 registry 仅有 0.5.32 而旧声明 0.5.31 缺失导致安装 404 的问题。

## [0.0.13] - 2026-06-19

### Changed

- 依赖对齐：`com.solotopia.nova.framework`→`0.5.31`、`com.solotopia.unitask`→`10.0.5`、`com.solotopia.luban`→`10.0.6`。

## [0.0.12] - 2026-06-18

### Changed

- 例行版本升级。

本文件记录该 UPM 包各版本的变更内容，遵循 [Keep a Changelog](https://keepachangelog.com/) 格式。

---

## [0.0.11] - 2026-06-15

### Changed
- 补发上次 release 后的包内变更，并对齐本轮 UPM 发布版本。

## [0.0.10] - 2026-06-10

### Changed
- 批量执行签名 UPM 重新发布，刷新包版本并对齐内网仓库分发批次。

---

## [0.0.9] - 2026-06-09

### Changed
- 优化 `SaveKitConfig` 的 Inspector 提示文案，并同步刷新包内文档说明，明确存档读取 / 写入协议名的填写语义。

## [0.0.8] - 2026-06-04

### Fixed
- 修复发布产物中 SamplePathManifest 未填充重写目标的问题：发布描述符 `nova-samples.json` 的 `sampleManifestRelative` 误指向 `Configs/`（实际在 `Editor/`），导致外部工程 import 后场景 / Prefab 内资产路径仍为开发工程目录 `Assets/Samples/<Demo>/...` 而未替换为真实 import 路径。

---

## [0.0.7] - 2026-06-04

### Changed
- 同步存档协议（PbNetGamesave）与错误码文档；清理 asmdef 与 GameSave 冗余引用。

---

## [0.0.6] - 2026-06-01

### Changed
- 更新 GameSaveDemo 演示示例：刷新登录指令名配置（适配 Login Kit 拆分的 LoginCmdName/DeleteCmdName）与网络指令表数据，演示工程开箱即用。

---

## [0.0.5] - 2026-06-01

### Breaking Changes

- 删除 `Save` 全部 12 个 `cmdName`/`cmdRow` 重载，存取接口收口为 6 个零 cmd 参数极简入口（`GetAsync(key)` / `GetAsync(keys)` / `GetFullAsync()` / `SetAsync(key, value)` / `SetAsync(keys, values)` / `SetFullAsync(value)`），指令名由 ConfigWindow「Kit 配置」统一管理，业务侧不再感知底层协议参数。

### Added

- 新增 `SaveKitConfig`（实现 `IKitConfig`），在 ConfigWindow「Kit 配置」面板填写 Get Cmd Name 与 Set Cmd Name 后，6 个极简入口直接可用，Get 系共用 `GetCmdName`，Set 系共用 `SetCmdName`。

---

## [0.0.4] - 2026-05-28

### Added
- 上传存档请求新增游戏存档版本号、应用版本号、最近设备 ID 三项元数据，应用版本号与设备 ID 由框架自动取值；游戏存档版本号通过新增的 `SetGameVersion` 实例方法注入，登录初始化阶段调用一次后续请求自动携带。
- 拉取存档响应新增最近一次存档的版本号、应用版本号、设备 ID、时间戳元数据，业务侧可用于校验存档来源是否一致。

---

## [0.0.3] - 2026-05-27

### Breaking Changes
- 全量与非全量存档接口拆分为独立入口，全量改走 `GetFullAsync` / `SetFullAsync`，旧版"keys 为空即全量"的隐式回退不再支持。
- 非全量存取强校验入参：key 不可空、value 不可为 null、批量长度必须一致，校验失败直接返回参数错误，不再静默剔除。

### Added
- 存取接口新增「按命令名调用」重载，业务侧可直接传 NetCmd 名称发起请求，无需先查表取 row。
- 新增全量拉取与全量上传接口，整包载荷直接传入即可，无需自拼 keys/values。

---

## [0.0.2] - 2026-05-27

### Added
- 新增 GameSaveDemo 演示 Sample，覆盖 Get 全量 / Get 单 key / Get 批量 keys / Set 单条 / Set 批量五个 Save 业务 Service 调用，打开 GameSaveDemo.unity 直接 Play 即可运行。

---

## [0.0.1] - 2026-05-27

### Added
- 新建 `com.solotopia.nova.framework.kit.network.gamesave` 包，沿用 `kit.network.login` 包结构，定位为云存档业务 Kit，与本机 `PersistManager` 持久化体系不重叠。
- 新增 `Save` 业务 Service（`sealed class`），通过 `Nova.Network.Kit<Save>()` 获取实例；提供 `SetDebugMode(bool)` 实例方法及完整业务接口。
- 新增 `SaveErrorCode` 静态类，占位游戏存档业务错误码段位（8000~8999），与 `NetErrorCode` 通用段、`LoginErrorCode`（7000~7999）错开。
- 新增 `pb_net_save.proto` 协议文件，定义 `PbNetGameDataNode` 通用键值节点，以及 `PbNetGetGameDataReq/Resp` 与 `PbNetSetGameDataReq/Resp` 消息。

### API
- `GetAsync(cmdRow)`：全量拉取存档（不传 keys 即全量）。
- `GetAsync(cmdRow, string key)`：单 key 拉取。
- `GetAsync(cmdRow, string[] keys)`：批量拉取；keys 为 null 或空时退化为全量。
- `SetAsync(cmdRow, string key, string value)`：单条上传。
- `SetAsync(cmdRow, string[] keys, string[] values)`：批量上传；keys/values 必须同时非 null 且长度一致，否则直接返回 `NetErrorCode.PARAM_ERROR`。
- 所有重载统一返回 `NetResponse<PbNetGetGameDataResp>` / `NetResponse<PbNetSetGameDataResp>`，业务侧自行从 `Datas` 取值并 `Util.Json.Parse` 解析 `Value`。
