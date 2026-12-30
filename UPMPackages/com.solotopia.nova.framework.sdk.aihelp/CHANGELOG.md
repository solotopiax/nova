# Changelog

本文件记录 `com.solotopia.nova.framework.sdk.aihelp` 的版本变更。
格式遵循 [Keep a Changelog](https://keepachangelog.com/)，版本号遵循语义化版本。

## [Unreleased]

## [0.1.6] - 2026-12-30

### Changed

- 示例工程的域名表已更新，通用配置在「区域类型」填写 `Default`，也可按国家或地区配置域名，并用英文逗号分隔多个备用地址。

## [0.1.5] - 2026-12-28

### Added

- 随包提供「AIHelp」的运营物料规则。搭配支持「从运营物料导入」的 Framework 后，可在 Config 窗口核对并导入测试服和正式服配置。

### Fixed

- 修复 Unity 6 导出 iOS 工程时遗漏 `AIHelpSupportSDK.bundle`、导致客服页面缺少图片和语言文件的问题。升级后重新导出 Xcode 工程即可，无需调整项目配置。

## [0.1.4] - 2026-12-08

### Added

- AIHelp 服务地址的默认网络指令现随包提供。项目启用 Framework 的内置指令表后，可在 Network Inspector 打开表格调整路由，然后从内置指令表单独导出数据和类型。AIHelpDemo 已将这部分指令移入 `NetworkCmdsBuiltin.xlsx`。

### Changed

- 客服服务从内置指令 `AIHelpServerUrl` 解析域名，项目在配置中心开启服务并填写 AppId 即可。旧指令缺失或留空时升级后保持关闭，自定义路由请转入内置表同名行。

### Fixed

- 保留旧配置中保存的网络指令别名。选择稍后迁移时可继续使用原普通表，加载内置指令表后自动切换到包内标准名称。

## [0.1.3] - 2026-11-13

### Fixed

- AIHelpDemo 的八步预加载检查模块结果；AIHelp 未启用时阻断启动，Android/iOS Player 还须确认插件就绪，其他平台保留页面预览。加载失败时停留启动界面；重试从零进度开始，离开流程后忽略旧任务和旧弹窗回调。

### Changed

- 随包示例在网络配置加载后等待本次启动的同一轮 GM 应用配置，再继续后续步骤；拉取失败、超时或未配置时沿用当前配置，预加载重试不会重复发起拉取。示例需 Framework 0.7.9，安装本包时最低 Framework 依赖同步提升至 0.7.9。

- 完善客服接入说明、示例和第三方许可文档的包内链接，并按实际安装包位置定位相关框架文档。

## [0.1.2] - 2026-10-29

### Fixed

- 修复新导入示例在尚未生成平台 DLL 时因必要目录缺失而无法进行 Editor 演示的问题；发布保留生成目录骨架，导入后可重复恢复缺失目录，并保留已有文件。

## [0.1.1] - 2026-10-23

### Changed

- 对齐依赖版本：com.solotopia.nova.framework 0.7.0 → 0.7.3。

- 兼容声明调整为 Unity 6000.4.2f1，配合 Nova Framework 的 Unity 6000.4.x 支持范围。

## [0.1.0] - 2026-10-23

### Added

- AIHelpDemo 新增独立“退出账号并重置客服资料”入口，先结束统一 SDK 登录会话，再对已就绪 AIHelp 显式重置；关闭客服页面和 UIView 不触发全局登出。

### Changed

- 最低依赖对齐至Nova Framework 0.7.0，与本轮发布的框架及 SDK 接口配套。

### Fixed

- 修复 AIHelpDemo APK 流水线的旧输出参数，改用 OutputFolderPath。

- 纠正文档中的初始化失败、Ready 判断、登录接收、登出清理和事件退订说明。

### Breaking

- 最低支持 Unity 6000.6.7f1，与 Nova Framework 基线一致。

## [0.0.17] - 2026-10-10

### Fixed

- AIHelpDemo 将 YooAsset 内置与缓存目录从 yooasset 统一为 yoo，重新导出配置，保持示例资源路径一致。

## [0.0.16] - 2026-09-28

### Changed

- 登录 UID 由 SDKManager 补交，配置或域名缺失时明确保持不可用。

- Framework 依赖下界提升至 0.6.35，以匹配本包使用的 SDK 初始化与登录会话新接口。

## [0.0.15] - 2026-09-18

### Fixed

- WebGL 下保留配置类型所在 Runtime 程序集，避免 Config 资产中的 AIHelp 配置产生 Missing types 警告。

## [0.0.14] - 2026-09-04

### Changed

- AIHelpDemo 适配 Framework `0.6.26` 的 `IUIManager.OnOpenUIViewFail` 事件；最低 Framework 依赖同步提升至 `0.6.26`。

## [0.0.13] - 2026-09-02

### Changed

- 为 AIHelp 插件补充静态配置类型元数据，并收紧不支持平台的程序集编译边界。

## [0.0.12] - 2026-08-28

### Changed

- AIHelpDemo 移除 Launcher Prefab 上重复的 `TextLocalizing` 组件，统一由 Framework Launcher UI 文本渲染链处理。

## [0.0.11] - 2026-08-27

### Changed

- AIHelpDemo 在 Network 初始化前完成 Localization 加载与当前语言初始化。

## [0.0.10] - 2026-08-27

### Fixed

- 修复 AIHelpDemo 覆盖导入或包升级后路径重写遗漏的问题。

## [0.0.9] - 2026-08-20

### Changed

- AIHelpDemo 移除重复场景监听，改由 Framework `0.6.16` 的统一 `SceneRoute` 接管；最低 Framework 依赖同步提升至 `0.6.16`。

## [0.0.8] - 2026-08-18

### Changed

- 将 Framework 最低依赖提升至 `0.6.15`，使独立安装解析到本轮统一契约。

## [0.0.7] - 2026-08-13

### Changed

- 将 Framework 最低依赖提升至 `0.6.10`，使独立安装解析到本轮统一契约。

## [0.0.6] - 2026-08-12

### Added

- 新增 `Nova/Open SDK URL/AIHelp Console` 与 `AIHelp Readme`，可直接打开 AIHelp 官方后台和 Unity 接入文档。

## [0.0.5] - 2026-08-06

### Changed

- `coreVersion` 从 `1.0.0` 同步为 AIHelp Unity SDK `6.0.+`。

## [0.0.4] - 2026-08-03

### Changed

- AIHelpDemo 同步 Localization 支持语言表与 JSON / Binary 数据格式能力，并将 Framework 最低依赖提升至 `0.6.3`。

## [0.0.3] - 2026-07-29

### Changed

- 将 Nova Framework 最低依赖版本提升至 `0.6.0`。
- AIHelpDemo 同步启动应用配置网络命令、运行时配置与场景覆盖。

## [0.0.2] - 2026-07-13

### Changed

- 将 Nova Framework 的最低依赖版本提升至 `0.5.38`，使独立安装链通过 Framework 获取 `unitask@10.0.6`。

## [0.0.1] - 2026-07-09

### Added

- 首次封装 AIHelp Unity SDK 6.0 为 Nova SDK 插件包：`AIHelpPlugin` 继承 `SDKPluginBase`，由 `SDKManager` 统一编排初始化，提供智能客服会话、帮助中心 FAQ、用户信息同步、未读消息 / 工单数查询、语言切换、推送 token 设置等能力；登录事件自动同步用户身份。
- 随包 bundle AIHelp Unity SDK 6.0 官方原样代码：managed C#（`Core/AIHelp/`）与 iOS 原生库（`Core/Plugins/iOS/AIHelpSDK/`），业务无需额外安装原厂包。
- `AIHelpBuildProcessor`：Android 端构建期把 maven 依赖幂等注入导出的 `build.gradle`（含 androidx/jetifier 标志合并）；iOS 端构建期给 UnityFramework 与主 target 追加 `-ObjC` 链接标志，确保 AIHelp framework 的 Objective-C category 符号被正确链接。
- `AIHelpDemo` Sample：`DemoAIHelpView` 演示 View，覆盖 `Show` / `Login` / `FetchUnreadMessageCount` / `FetchUnreadTaskCount` / `Close` 等接口调用与事件回显。
- 落地包骨架：`package.json` / 文档三件套 / `THIRD_PARTY_NOTICES.md` / `nova-samples.json` / `Nova/Doc/` 三篇文档。

### Changed

- 将 Nova Framework 的最低依赖版本提升至 `0.5.37`，避免安装时解析到仍使用旧契约的框架版本。
