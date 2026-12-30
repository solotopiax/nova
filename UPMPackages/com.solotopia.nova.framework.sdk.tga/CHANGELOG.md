# Changelog

## [Unreleased]

## [0.2.4] - 2026-12-30

### Added

- 随包提供「TGA」的运营物料规则，在 Config 窗口可核对最新发布的双服配置并确认导入。

### Changed

- 示例工程的域名表已更新，通用配置在「区域类型」填写 `Default`，也可按国家或地区配置域名，并用英文逗号分隔多个备用地址。

## [0.2.3] - 2026-12-11

### Fixed

- Unity 编辑器不再启用 TGA AppCrash 自动采集，避免将编译、构建和 Pipify 错误作为应用崩溃上报；Player 仍保留崩溃采集，并在插件释放时对称注销全局 C# 异常监听，允许下次初始化重新注册。

## [0.2.2] - 2026-12-11

### Fixed

- 修复 Unity 编辑器和 PC 端在数数实例已失效时，切换焦点或退出会抛出异常的问题。有效实例仍正常记录并发送前后台事件。[原厂源码修改记录](./CORE_PATCHES.md)

## [0.2.1] - 2026-12-08

### Added

- TGA 服务地址与上报的默认网络指令现随包提供。项目启用 Framework 的内置指令表后，可在 Network Inspector 打开表格调整路由，然后从内置指令表单独导出数据和类型。TGADemo 已将这部分指令移入 `NetworkCmdsBuiltin.xlsx`。

### Changed

- 数数采集地址由 `TGAServerUrl` 解析，登录后的游戏服标识上报使用 `TGAReport`。配置中心分别提供服务与标识上报开关，旧指令缺失或留空的功能保持关闭。原有自定义路由请转入内置表对应行。

- 数数手册补上了按首启访客 ID 和登录账号追查事件的方法，也说明了如何核对 MAX 广告收入，以及查到验单成功后如何继续核对实际发货。[数数手册](Nova/Doc/TGAPlugin.md)

### Fixed

- 保留旧配置中保存的网络指令别名。选择稍后迁移时可继续使用原普通表，加载内置指令表后自动切换到包内标准名称。

## [0.2.0] - 2026-11-13

### Fixed

- TGADemo 的八步预加载检查模块返回结果及数数插件的就绪状态，避免初始化等待结束但插件不可用时进入登录页面。加载失败时停留启动界面；重试从零进度开始，离开流程后忽略旧任务和旧弹窗回调。

### Changed

- 随包示例在网络配置加载后等待本次启动的同一轮 GM 应用配置，再继续后续步骤；拉取失败、超时或未配置时沿用当前配置，预加载重试不会重复发起拉取。示例需 Framework 0.7.9，安装本包时最低 Framework 依赖同步提升至 0.7.9。

- 完善数数接入与第三方许可文件的包内链接，并在示例文档中补充按实际安装包定位资料的方式。

## [0.1.22] - 2026-10-29

### Fixed

- 修复新导入示例在尚未生成平台 DLL 时因必要目录缺失而无法进行 Editor 演示的问题；发布保留生成目录骨架，导入后可重复恢复缺失目录，并保留已有文件。

## [0.1.21] - 2026-10-23

### Changed

- 对齐依赖版本：com.solotopia.nova.framework 0.7.0 → 0.7.3、com.solotopia.nova.framework.kit.network.gamelogin 0.1.8 → 0.1.18。

- 兼容声明调整为 Unity 6000.4.2f1，配合 Nova Framework 的 Unity 6000.4.x 支持范围。

## [0.1.20] - 2026-10-23

### Changed

- 最低依赖对齐至Nova Framework 0.7.0，与本轮发布的框架及 SDK 接口配套。

### Fixed

- 修复 TGADemo APK 流水线的旧输出参数，改用 OutputFolderPath。

- 移除 TGADemo 在 GameLogin 成功后重复触发的 SDK 登录通知。

### Breaking

- 最低支持 Unity 6000.6.7f1，与 Nova Framework 基线一致。

## [0.1.19] - 2026-10-10

### Fixed

- TGADemo 将 YooAsset 内置与缓存目录从 yooasset 统一为 yoo，重新导出配置，保持示例资源路径一致。

## [0.1.18] - 2026-10-08

### Added

- 通过可选 IUserPropertyPlugin 暴露既有 UserSetOnce 能力，供微信引力归因写入用户属性，不增加微信包强制依赖。

### Changed

- Framework 最低依赖提升至 0.6.37，确保 IUserPropertyPlugin 接口可用；README 当前版本与安装示例同步为 0.1.17。

## [0.1.17] - 2026-09-28

### Changed

- 登录 UID 由 SDKManager 在就绪后交付；异步标识上报检查会话，避免旧账号等待结果发出。

- Framework 依赖下界提升至 0.6.35，以匹配本包使用的 SDK 初始化与登录会话新接口。

## [0.1.16] - 2026-09-23

### Fixed

- TGADemo 的 Runtime 与 Editor 程序集移除遗留的 WebGL 禁用约束，与 TGA 0.1.15 已支持 WebGL 的包装层和示例能力保持一致。

## [0.1.15] - 2026-09-18

### Changed

- 移除 Nova TGA 包装层的 WebGL 编译禁用；WebGL 现在可初始化 TGA，并通过 `IDeviceIdProvider` 返回 ThinkingAnalytics 持久化的随机设备 ID。
- WebGL 调用 `CalibrateTimeWithNtp` 时安全跳过并记录提示，避免浏览器进入不支持的 NTP 网络路径；可继续使用 `CalibrateTime(long)` 传入服务端时间戳。

## [0.1.14] - 2026-09-04

### Changed

- TGADemo 适配 Framework `0.6.26` 的 `IUIManager.OnOpenUIViewFail` 事件；最低 Framework 依赖同步提升至 `0.6.26`。

## [0.1.13] - 2026-09-02

### Changed

- 为 TGA 插件补充静态配置类型元数据；配置 DTO 使用 Nova 自有枚举，避免序列化层直接依赖厂商 API。

## [0.1.12] - 2026-09-01

### Changed

- TGA 属性校验告警补充非法属性的 key 与 value，便于定位上报数据问题。

## [0.1.11] - 2026-08-28

### Changed

- TGADemo 移除 Launcher Prefab 上重复的 `TextLocalizing` 组件，统一由 Framework Launcher UI 文本渲染链处理。

## [0.1.10] - 2026-08-27

### Changed

- TGADemo 在 Network 初始化前完成 Localization 加载与当前语言初始化。

## [0.1.9] - 2026-08-27

### Fixed

- 修复 TGADemo 覆盖导入或包升级后路径重写遗漏的问题。

## [0.1.8] - 2026-08-20

### Changed

- TGADemo 移除重复场景监听，改由 Framework `0.6.16` 的统一 `SceneRoute` 接管；最低 Framework 依赖同步提升至 `0.6.16`。

## [0.1.7] - 2026-08-18

### Changed

- 将 Framework 与 GameLogin 最低依赖同步至 `0.6.15`、`0.1.8`；TGADemo 同步序列化新增配置字段的默认值。

## [0.1.6] - 2026-08-13

### Breaking

- 移除 TGA 上报请求的明文调试开关；埋点通信固定使用标准 Protobuf 与 AES 加密链路。

### Changed

- 将 Framework 与 GameLogin 最低依赖同步至本轮发布版本。

## [0.1.5] - 2026-08-12

### Added

- 通过包内 Editor assembly 新增 TGA Console / Readme 官方快捷入口。

## [0.1.4] - 2026-08-03

### Breaking

- 第三方登录提供方用户属性由 `nova_third_platform` 更名为 `nova_third_login_provider`，并与 Framework 的 `SDKDataKeys.ThirdLoginProvider` 数据槽语义对齐。

### Changed

- Framework 与 GameLogin 最低依赖分别提升至 `0.6.4` 与 `0.1.3`。

## [0.1.3] - 2026-08-03

### Changed

- TGADemo 同步 Localization 支持语言表与 JSON / Binary 数据格式能力，并将 Framework 最低依赖提升至 `0.6.3`。

## [0.1.2] - 2026-07-31

### Fixed

- AppsFlyer 与第三方登录数据桥接共享一次 SDK 初始化等待，避免并发等待同一初始化任务触发 `Already continuation registered`。

## [0.1.1] - 2026-07-31

### Changed

- 将 `TGAPlugin` 初始化优先级调整为 `10`，作为当前 SDK 依赖链的首个初始化分桶。
- `TGAPluginConfig.Mode` 与构造参数改用 `TDMode`，新增时区配置与可选的 DeviceId-to-DistinctId 初始化行为。

## [0.1.0] - 2026-07-29

### Changed

- 将 Framework 与 GameLogin 最低依赖分别提升至 `0.6.0` 与 `0.1.0`。
- TGADemo 同步启动应用配置网络命令、运行时配置与场景覆盖。

## [0.0.22] - 2026-07-21

### Added

- 自动消费账号插件发布的 `OpenId` / `ThirdLoginProvider` 数据，通过 TGA `UserSet` 更新 `nova_openid` 与第三方登录提供方属性。
- 自动同步 AppsFlyer ID 与 Facebook ID 到 TGA `UserSetOnce` 用户属性。

### Fixed

- `nova_first_version` 改为持久化的首次安装版本，避免升级后被当前版本覆盖。
- 移除冗余的 `nova_uid` 自定义用户属性，继续使用 TGA 预置账号 ID。

### Changed

- 将 Nova Framework 最低依赖版本提升至 `0.5.42`。

## [0.0.21] - 2026-07-13

### Changed

- 提升 Framework 与 GameLogin 的依赖下界，保证独立安装链最终解析到 `unitask@10.0.6`。

## [0.0.20] - 2026-07-13

### Changed

- 将 Nova Framework 的最低依赖版本提升至 `0.5.37`，避免安装时解析到仍使用旧契约的框架版本。

## [0.0.19] - 2026-07-08

### Fixed

- 清理 sample asmdef 克隆残留引用：删除代码未使用的 gamesave / appsflyer / ad 跨包程序集引用（从 MainDemo 模板克隆时带入，TGADemo 实际未调用），避免消费工程未安装这些无关包时编译报 CS0234。
- 补全 sample 依赖声明：package.json dependencies 增加 com.solotopia.nova.framework.kit.network.gamelogin（TGADemo 的登录/绑定/存档演示实际使用），修复消费工程 import sample 后缺对应程序集的编译失败。
- 移除断链程序集引用（GUID 09050f5d… 在项目中已无归属，Unity 报 Missing Reference）。
- 补全包级依赖：package.json 此前无 dependencies 字段，新增 com.solotopia.nova.framework（本包 Runtime 与 sample 均依赖框架），修复独立安装时缺框架程序集。

## [0.0.18] - 2026-07-08

### Changed

- TGA 协议 / FPS 相关调整；物料配置对齐（日常主仓保留真值，发版时自动脱敏）。

## [0.0.17] - 2026-06-18

### Changed

- 例行版本升级。

本文件记录该 UPM 包各版本的变更内容，遵循 [Keep a Changelog](https://keepachangelog.com/) 格式。

---

## [0.0.16] - 2026-06-15

### Changed
- 补发上次 release 后的包内变更，并对齐本轮 UPM 发布版本。

## [0.0.15] - 2026-06-10

### Changed
- 批量执行签名 UPM 重新发布，刷新包版本并对齐内网仓库分发批次。

---

## [0.0.14] - 2026-06-09

### Changed
- 优化 `TGAPluginConfig` 的 Inspector 提示文案，并同步刷新包内文档说明，明确关键协议与参数字段的用途。

## [0.0.13] - 2026-06-04

### Fixed
- 修复发布产物中 SamplePathManifest 未填充重写目标的问题：发布描述符 `nova-samples.json` 的 `sampleManifestRelative` 误指向 `Configs/`（实际在 `Editor/`），导致外部工程 import 后场景 / Prefab 内资产路径仍为开发工程目录 `Assets/Samples/<Demo>/...` 而未替换为真实 import 路径。

---

## [0.0.12] - 2026-06-03

### Changed
- TGA 上报地址改为填网络指令名（ServerCmdName），由 Network 模块在运行时解析出真实 URL；旧 ServerUrl 字段已移除，需在 Config 面板重填指令名并配套设置 NetworkCmds 表。

---

## [0.0.11] - 2026-05-26

### Added
- `TGAPlugin` 实现 `IDeviceIdProvider` 接口，新增显式接口方法 `string IDeviceIdProvider.GetDeviceID()`，复用 `TDAnalytics.GetDeviceId()`，返回值 null 安全兜底为空串。
- 保留原有 `public string GetDeviceId()`（驼峰小 d），业务侧既有调用方不受影响。

---

## [0.0.10] - 2026-05-22

### Changed
- `TGAPlugin` / `TGAPlugin.Methods` / `TGAPlugin.UserProperty` 接口与内部实现同步刷新。

---

## [0.0.9] - 2026-05-21

### Changed
- 包内结构调整与冗余资源优化。

---

## [0.0.8] - 2026-05-21

### Added
- 补齐 `CHANGELOG.md` / `LICENSE.md` / `README.md` 三件套，纳入发版强制校验。

### Changed
- 跟随主框架 0.5.0 升版。
