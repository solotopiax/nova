# Changelog

## [Unreleased]

## [0.2.5] - 2026-12-30

### Changed

- 示例工程的域名表已更新，通用配置在「区域类型」填写 `Default`，也可按国家或地区配置域名，并用英文逗号分隔多个备用地址。

## [0.2.4] - 2026-12-28

### Added

- 随包提供「Firebase」的运营物料规则。搭配支持「从运营物料导入」的 Framework 后，可在 Config 窗口核对并导入测试服和正式服配置。

### Fixed

- 获取 Firebase Analytics 实例标识失败、被取消或返回空值时，插件会记录警告，本次及后续登录上报可使用空标识继续，避免一直等待。

- 等待分析实例标识和国家码期间若推送令牌刷新，登录上报会在发送前读取最新令牌，避免提交旧值。

- 修正默认推送 Topic 文档的英语示例。运行时语言标记为 `en-US`，对应 Topic 为 `top_debug_lang_en-US`，并补充说明语言标记保留地区、大小写与连字符。

- 切换语言时，如果旧 Topic 已退订而新 Topic 订阅失败，本地会按实际订阅结果更新记录。切回原语言时会重新订阅对应 Topic，避免漏收推送。

## [0.2.3] - 2026-12-10

### Changed

- Firebase 的原生依赖解析器由 Nova Framework 统一安装和升级，所需 Framework 版本为 `0.7.27` 或更高。

## [0.2.2] - 2026-12-08

### Added

- Firebase 推送与上报的默认网络指令现随包提供。项目启用 Framework 的内置指令表后，可在 Network Inspector 打开表格调整路由，然后从内置指令表单独导出数据和类型。FirebaseDemo 已将这部分指令移入 `NetworkCmdsBuiltin.xlsx`。

### Changed

- 标识上报和推送任务发送改用独立开关，分别使用 `FirebaseReport` 和 `FirebasePush`。旧指令缺失或留空的功能保持关闭，暂停发送仍会保留推送任务。自定义路由请转入内置表对应行。

- 分析事件和推送已有各自的排查步骤。可以在 DebugView 核对 MAX 广告展示收入，也可以单独追踪推送 Token 的生成与上报。[Firebase 手册](Nova/Doc/FirebasePlugin.md)

### Fixed

- 保留旧配置中保存的网络指令别名。选择稍后迁移时可继续使用原普通表，加载内置指令表后自动切换到包内标准名称。

## [0.2.1] - 2026-11-18

### Changed

- Firebase 示例补入 Google 登录、IAP 和 GameSave 配置项。场景显式指定 Google 渠道，并更新广告组重试、隐私扩展和 Pipify 产物目录配置。

## [0.2.0] - 2026-11-13

### Fixed

- FirebaseDemo 的八步预加载检查模块返回结果及 Firebase 插件的就绪状态，避免初始化等待结束但插件不可用时进入登录页面。加载失败时停留启动界面；重试从零进度开始，离开流程后忽略旧任务和旧弹窗回调。

### Changed

- 随包示例在网络配置加载后等待本次启动的同一轮 GM 应用配置，再继续后续步骤；拉取失败、超时或未配置时沿用当前配置，预加载重试不会重复发起拉取。示例需 Framework 0.7.9，安装本包时最低 Framework 依赖同步提升至 0.7.9。

- 完善 Firebase 安装说明和第三方许可文件的包内链接，并在示例文档中补充按实际安装包定位资料的方式。

## [0.1.23] - 2026-11-11

### Fixed

- Firebase 原厂初始化失败改为警告并正常返回，已完成框架接入的插件仍可正常获取；IsAvailable 沿用基类，原厂是否就绪由 IsInitialized 表示，未就绪时原厂调用安全跳过，取消语义与公共 SDK 层保持不变。

- Firebase 未就绪或已释放时获取 Token 返回空值，等待 Token 期间释放也能结束；未就绪时登录标识上报直接跳过，避免预加载及业务等待挂起。调用方须检查空 Token；本地 Push Task 缓存及发送就绪条件保持不变。

## [0.1.22] - 2026-10-29

### Fixed

- 修复新导入示例在尚未生成平台 DLL 时因必要目录缺失而无法进行 Editor 演示的问题；发布保留生成目录骨架，导入后可重复恢复缺失目录，并保留已有文件。

## [0.1.21] - 2026-10-23

### Changed

- 对齐依赖版本：com.solotopia.nova.framework 0.7.0 → 0.7.3、com.google.external-dependency-manager 1.2.186 → 1.2.190、com.solotopia.nova.framework.kit.network.gamelogin 0.1.8 → 0.1.18。

- 兼容声明调整为 Unity 6000.4.2f1，配合 Nova Framework 的 Unity 6000.4.x 支持范围。

## [0.1.20] - 2026-10-23

### Added

- FirebaseDemo 新增默认空的 Topic 输入框及独立订阅、退订按钮，显式点击调用 FirebasePlugin.SetTopicSubscribed；页面打开和关闭仅接线或解绑，不自动改变订阅，请求已派发不代表 SDK 回执成功。

### Changed

- Android Manifest 规则构造供构建回调和受控预测共用，保持原有 Activity 注册和配置分支行为。

- 最低依赖对齐至Nova Framework 0.7.0，与本轮发布的框架及 SDK 接口配套。

### Fixed

- 修复 FirebaseDemo APK 流水线的旧输出参数，改用 OutputFolderPath。

- 移除 FirebaseDemo 在 GameLogin 成功后重复触发的 SDK 登录通知。

### Breaking

- 最低支持 Unity 6000.6.7f1，与 Nova Framework 基线一致。

## [0.1.19] - 2026-10-10

### Fixed

- FirebaseDemo 按当前坐标整理广告与全局应用配置，保留独立维度数据并重新导出运行时配置。

## [0.1.18] - 2026-09-28

### Fixed

- 补回 Firebase 插件事件管理器字段，修复 0.1.17 中初始化及默认 Topic 本地化事件订阅的 CS0103 编译错误。

## [0.1.17] - 2026-09-28

### Changed

- 独立初始化并在就绪后接收登录 UID；异步标识上报检查账号会话，配置或依赖失败时保持不可用。

- Framework 依赖下界提升至 0.6.35，以匹配本包使用的 SDK 初始化与登录会话新接口。

## [0.1.16] - 2026-09-18

### Changed

- 默认国家 Topic 只等待广告模块当前运行时国家码，不再依赖已移除的广告国家码本地缓存兜底。

## [0.1.15] - 2026-09-14

### Fixed

- Firebase Topic 订阅与退订将 FCM `INTERNAL_SERVER_ERROR` 作为可恢复的注册服务异常执行有界重试，并复用默认 Topic 的延迟及前台补偿同步。

## [0.1.14] - 2026-09-14

### Changed

- Firebase 插件内部访问 SDK、Native、Network、Localization 模块时改为通过 Manager 接口获取，避免 SDK 包运行时代码依赖 Nova 静态门面。

- Firebase push task 运行时过程日志从 `Info` 降为 `Debug`，避免包内产生常规信息级日志。

### Fixed

- Firebase topic 订阅/退订在 iOS APNs Token 尚未就绪时改为对当前 topic 操作做有界延迟重试，并在默认 topic 同步失败时保留旧存档等待后续补偿同步，避免启动早期退订旧 `top_*` topic 直接上报异常。

- `AutoRequestNotificationPermission` 自动权限请求改为等待 SDK 全部插件初始化完成并延迟到启动前景稳定后执行，避免启动早期系统权限 Activity 打断 Unity 窗口生命周期导致游戏卡住。

- Firebase 初始化现在会等待依赖检查完成后才进入可用状态，并且释放时仅在 Messaging 事件已订阅后退订，避免快速启动/杀进程时触发 Firebase 依赖检查竞态异常。

## [0.1.13] - 2026-09-04

### Changed

- FirebaseDemo 适配 Framework `0.6.26` 的 `IUIManager.OnOpenUIViewFail` 事件；最低 Framework 依赖同步提升至 `0.6.26`。

## [0.1.12] - 2026-09-02

### Changed

- 为 Firebase 插件补充静态配置类型元数据，并明确 WebGL 下仅保留可序列化配置定义。

## [0.1.11] - 2026-09-01

### Changed

- Firebase 默认 FCM topic 前缀改为按 `IConfigManager.DevelopMode` 区分 Debug / Release：Debug 使用 `top_debug_*`，Release 使用 `top_release_*`，Config Manager 未就绪时只落 Debug，旧 `top_*` 存档会通过既有差异同步退订并迁移到当前环境分群。

## [0.1.10] - 2026-08-28

### Changed

- FirebaseDemo 移除 Launcher Prefab 上重复的 `TextLocalizing` 组件，统一由 Framework Launcher UI 文本渲染链处理。

## [0.1.9] - 2026-08-27

### Changed

- FirebaseDemo 在 Network 初始化前完成 Localization 加载与当前语言初始化。

## [0.1.8] - 2026-08-27

### Fixed

- 修复 FirebaseDemo 覆盖导入或包升级后路径重写遗漏的问题。

## [0.1.7] - 2026-08-26

### Changed

- 默认 Topic 和显式 Topic 订阅在调用 Firebase 前等待 FCM Token 就绪，避免 iOS 首次安装时 APNs / FCM Token 尚未准备好就发起 Topic 操作。
- `AutoRequestNotificationPermission` 继续保持默认开启，并补充 Native 模块自身不自动弹窗与 Firebase 插件配置自动请求之间的文档边界。
- README 版本号对齐 `package.json` 的 `0.1.7`，并补充 FirebaseDemo 的 GameLogin 示例依赖说明。

### Fixed

- 修复 `FirebaseEditorDestroyFix` 未在域重载后自动注册，导致退出 Play Mode 清理钩子可能不生效的问题。
- 修正 Firebase 推送点击埋点测试仍断言旧字段名的问题。

## [0.1.6] - 2026-08-20

### Changed

- FirebaseDemo 移除重复场景监听，改由 Framework `0.6.16` 的统一 `SceneRoute` 接管；最低 Framework 依赖同步提升至 `0.6.16`。

## [0.1.5] - 2026-08-18

### Added

- 新增 `IFirebasePushTaskPlugin.QueuePushTaskAsync(...)` 业务 push task 接口；任务会先写入 `IFileFragmentManager` 本地缓存，按 `PushFlushIntervalSeconds`（默认 100 秒）或 `PushFlushBatchSize`（默认 5 条）批量发送，发送成功后按 `task_key + int CacheVersion` 精确删除，避免发送过程中同 key 覆盖的新任务被误删。
- `FirebasePlugin` 在 Firebase 真实初始化完成后自动同步 `top_all`、语言、平台、时区和国家默认 FCM topic；国家码通过 AD 模块统一获取，同步状态会持久化，并在变化时先退订旧 topic 再订阅新 topic。

### Changed

- 将随包分发的 Firebase Unity SDK 官方载荷从 `12.10.1` 升级到 `13.14.0`，同步更新 Analytics、App、Crashlytics、Messaging 与 Remote Config 的 Editor 依赖描述、桌面库、iOS/tvOS 原生库和 Android m2repository 产物。
- Firebase 登录后上报 `PbNetReportFirebaseReq` 时同步携带国家码与 `+08:00` 这类服务端可读时区偏移；默认时区 topic 仍保持 `utc_plus_08` 等 Firebase 安全格式。
- Firebase 默认国家 topic 和登录上报改为通过 AD 模块获取国家码；Firebase 不再配置国家码等待超时、不再直接等待广告数据槽位，也不再使用系统区域作为国家码兜底。
- Firebase push task 在应用从后台恢复前台时会主动请求发送当前本地缓存；实际发送仍受 Firebase 初始化完成和 `SetUserId` 就绪门槛保护。
- Firebase push task 取消任务时协议层只发送 `task_key` 与 `cancel`，不再携带 `trigger_time` 或 `template_id`。
- 收口 FCM topic 订阅公开入口，移除 `SubscribeAsync` / `UnsubscribeAsync` 包装方法，统一通过 `SetTopicSubscribed(topic, subscribed)` 订阅或退订。
- 默认语言 topic 等待 `LocalizationRefreshEventData` 提供真实当前语言后再同步；`Nova.Localization.Language` 仍为 `Unspecified` 时仅同步全量、平台和时区 topic，并保留旧语言 topic 直到新语言就绪后再按差异退订/订阅。
- 将 Framework 与 GameLogin 最低依赖同步至 `0.6.15`、`0.1.8`，并将新增 Firebase push 默认值投影到 Sample ConfigMaster。

## [0.1.4] - 2026-08-13

### Changed

- 将随包分发的 Firebase Unity SDK 官方载荷从 `12.10.1` 升级到 `13.14.0`，同步更新 Analytics、App、Crashlytics、Messaging 与 Remote Config 的各平台产物。
- 将 Framework 与 GameLogin 最低依赖同步至本轮发布版本。


## [0.1.3] - 2026-08-12

### Added

- 新增 Firebase Console / Readme 官方快捷入口。


## [0.1.2] - 2026-08-03

### Changed

- FirebaseDemo 同步 Localization 支持语言表与 JSON / Binary 数据格式能力，并将 Framework 最低依赖提升至 `0.6.3`。

## [0.1.1] - 2026-07-31

### Changed

- 将 `FirebasePlugin` 初始化优先级调整为 `30`。

## [0.1.0] - 2026-07-29

### Changed

- 将 Framework 与 GameLogin 最低依赖分别提升至 `0.6.0` 与 `0.1.0`。
- FirebaseDemo 同步启动应用配置网络命令、运行时配置与场景覆盖。

## [0.0.24] - 2026-07-16

### Fixed

- 将 Firebase Android Library 的 Manifest package 与 Gradle namespace 改为 Nova 独立命名空间，避免 AGP 8 下与原厂 Firebase 资源库发生命名冲突。

## [0.0.23] - 2026-07-13

### Changed

- 提升 Framework 与 GameLogin 的依赖下界，保证独立安装链最终解析到 `unitask@10.0.6`。

## [0.0.22] - 2026-07-13

### Changed

- 将 Nova Framework 的最低依赖版本提升至 `0.5.37`，避免安装时解析到仍使用旧契约的框架版本。

## [0.0.21] - 2026-07-08

### Fixed

- 清理 sample asmdef 克隆残留引用：删除代码未使用的 gamesave / tga / appsflyer / ad 跨包程序集引用（从 MainDemo 模板克隆时带入，FirebaseDemo 实际未调用），避免消费工程未安装这些无关包时编译报 CS0234。
- 补全 sample 依赖声明：package.json dependencies 增加 com.solotopia.nova.framework.kit.network.gamelogin（FirebaseDemo 的登录/绑定/存档演示实际使用），修复消费工程 import sample 后缺对应程序集的编译失败。
- 移除断链程序集引用（GUID 09050f5d… 在项目中已无归属，Unity 报 Missing Reference）。

## [0.0.20] - 2026-07-08

### Changed

- 例行发布；物料配置对齐（日常主仓保留真值，发版时自动脱敏为占位后进 npm/github 公开侧）。

## [0.0.19] - 2026-06-29

### Changed

- Firebase 桌面核心原生库（`Firebase/Plugins/x86_64/FirebaseCppApp-*.bundle/.so/.dll`）改由 **Git LFS** 承载、随开源仓分发：正常 `git clone` 自动 smudge 还原，clone 即用，不再需要手动从官方 SDK 补齐。
- `FirebaseDesktopLibraryGuard` 由「缺库即引导下载」改为「LFS 兜底」：仅在用户未安装 Git LFS 客户端（拿到指针文件）或手动删除该库时提示，引导首选 `git lfs pull`，次选官方 SDK 补齐。
- 同步刷新 README 桌面库章节（中英双语）与本包 `.gitignore`/`.gitattributes` 注释，移除「未随开源仓分发 / 超 GitHub 100MB 限制」等已不成立的措辞。

## [0.0.18] - 2026-06-18
- 依赖对齐：`com.solotopia.nova.framework`→`0.5.32`，修复公网 registry 仅有 0.5.32 而旧声明 0.5.31 缺失导致安装 404 的问题。

### Changed

- Firebase 桌面调试原生库（`Firebase/Plugins/x86_64/FirebaseCppApp-*.bundle/.so/.dll`，单文件超 100MB、仅 Editor 桌面播放态使用）不再随**开源仓（git/GitHub）**分发，以符合公开仓库单文件体积限制；**UPM 包（npm tarball）仍正常包含桌面库**，真机 Android/iOS 构建不依赖该库。
- 依赖对齐：`com.solotopia.nova.framework` 依赖下界提升至 `0.5.31`。

### Added

- 新增 `FirebaseDesktopLibraryGuard` 编辑器检查：当从 git 拉取源码、当前平台缺失对应桌面库时，在 Console 与弹窗中引导从 Firebase 官方页面（https://firebase.google.com/download/unity）下载补全；真机构建不依赖该桌面库。

## [0.0.17] - 2026-06-18

### Changed

- 例行版本升级。

本文件记录该 UPM 包各版本的变更内容，遵循 [Keep a Changelog](https://keepachangelog.com/) 格式。

---

## [0.0.16] - 2026-06-15

### Changed
- 补发上次 release 后的 Firebase SDK 包内变更，并对齐本轮 UPM 发布版本。

## [0.0.15] - 2026-06-10

### Changed
- 批量执行签名 UPM 重新发布，刷新包版本并对齐内网仓库分发批次。

---

## [0.0.14] - 2026-06-09

### Changed
- 优化 `FirebasePluginConfig` 的 Inspector 提示文案，并同步刷新包内文档说明，明确上报协议名的配置语义。

## [0.0.13] - 2026-06-04

### Fixed
- 修复发布产物中 SamplePathManifest 未填充重写目标的问题：发布描述符 `nova-samples.json` 的 `sampleManifestRelative` 误指向 `Configs/`（实际在 `Editor/`），导致外部工程 import 后场景 / Prefab 内资产路径仍为开发工程目录 `Assets/Samples/<Demo>/...` 而未替换为真实 import 路径。

---

## [0.0.12] - 2026-06-04

### Added
- 新增 Firebase 第三方数据上报 cmd 与登录、注册接口对接。
- 新增 Firebase 示例工程。

### Changed
- 将原分散的 analytics / crashlytics / messaging / remote-config 等子模块统一归并至 sdk.firebase 主包。

### Fixed
- 修复 SDK 配置面板若干 bug。

---

## [0.0.11] - 2026-05-22

### Changed
- `FirebasePlugin` / `FirebasePlugin.Methods` 接口与内部实现同步刷新。

---

## [0.0.10] - 2026-05-21

### Changed
- 包内结构调整与冗余资源优化。

---

## [0.0.9] - 2026-05-21

### Added
- 补齐 `CHANGELOG.md` / `LICENSE.md` / `README.md` 三件套，纳入发版强制校验。

### Changed
- 跟随主框架 0.5.0 升版，对齐 Firebase 子包依赖。
