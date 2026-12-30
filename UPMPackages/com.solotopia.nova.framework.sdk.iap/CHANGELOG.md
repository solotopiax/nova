# Changelog

## [Unreleased]

## [0.2.11] - 2026-12-30

### Added

- 随包提供「支付配置」的运营物料规则，在 Config 窗口可按商品表 ID 核对双服配置，校验商品字段、币种和支付方式支持的平台后确认导入。

- 补充支付未进入目标商店时的排查说明，区分请求匹配、渠道启用与就绪状态。

### Changed

- 示例工程的域名表已更新，通用配置在「区域类型」填写 `Default`，也可按国家或地区配置域名，并用英文逗号分隔多个备用地址。

## [0.2.10] - 2026-12-11

### Added

- IAPDemo 登录区增加独立的「强制登录」按钮，可请求服务端新建游客账号后进入支付测试。

## [0.2.9] - 2026-12-08

### Changed

- IAPDemo 的内置网络指令移至 `NetworkCmdsBuiltin.xlsx`。使用支持内置指令表的 Framework 从 Network Inspector 刷新并导出，项目自定义指令仍填在 `NetworkCmds.xlsx`。

### Added

- 新增跨商店支付对账手册。遇到玩家扣款未到账，可用原交易逐项核对商店扣款、游戏服验单、商店确认和游戏发货，找到中断环节，再按商店和错误码继续排查。[支付排障手册](Nova/Doc/PaymentTroubleshooting.md)

## [0.2.8] - 2026-11-18

### Changed

- 更新 IAP 文档与 IAPDemo 的 ThirdPay 接入和验证说明。Editor 可验证模拟支付反馈，真实支付页、回跳和 Android 购买前补单使用测试真机验证。

## [0.2.7] - 2026-11-13

### Fixed

- IAPDemo 的八步预加载检查模块返回结果及支付聚合插件的就绪状态，避免初始化等待结束但插件不可用时进入演示页面。加载失败时停留启动界面；重试从零进度开始，离开流程后忽略旧任务和旧弹窗回调。

### Changed

- 随包示例在网络配置加载后等待本次启动的同一轮 GM 应用配置，再继续后续步骤；拉取失败、超时或未配置时沿用当前配置，预加载重试不会重复发起拉取。示例需 Framework 0.7.9，安装本包时最低 Framework 依赖同步提升至 0.7.9。

- 完善支付架构、商品目录和示例文档的包内链接与安装定位说明，明确消费项目无需开发仓知识目录。

## [0.2.6] - 2026-11-11

### Changed

- 支付打点统一补齐运行平台、运营渠道与支付商店类型，属性使用对应枚举名称字符串；nova_channel 不再承载商店类型或小写平台别名。覆盖初始化、购买、验单与路由失败，集中打点表同步更新；原渠道筛选需按新口径调整。

- 支付打点三维属性在商店初始化时缓存为枚举名称，后续构造和发送事件不再逐次查询配置；路由失败复用插件初始化缓存的平台与渠道，商店类型仍取当次请求。

## [0.2.5] - 2026-11-11

### Changed

- IAPDemo 更新第三方支付示例商品配置，并在配置源和运行时配置中启用 Android 购买前订单检查及默认 30 分钟触发窗口；同步说明批次结果与实际发货资格的区别。

## [0.2.4] - 2026-10-29

### Fixed

- 修复新导入示例在尚未生成平台 DLL 时因必要目录缺失而无法进行 Editor 演示的问题；发布保留生成目录骨架，导入后可重复恢复缺失目录，并保留已有文件。

## [0.2.3] - 2026-10-26

### Fixed

- 修复 IAPStoreBase.GetNetCmdUrl 按行名称查询时错误拼接空表名前缀的问题，改为按已加载 NetCmd 行的 Name 解析地址；缺少行或 Host 配置仍返回 null。

### Important

自定义支付渠道请检查 `IAPStoreBase.GetNetCmdUrl(dtName)`：参数应传 NetCmd 表内名称，不带表名前缀。此方法现在能正确解析地址，原来可能一直返回 null；请检查依赖空结果跳过处理的旧逻辑。缺少配置时仍返回 null，方法本身不发送请求。

## [0.2.2] - 2026-10-23

### Changed

- 对齐依赖版本：com.solotopia.nova.framework 0.7.0 → 0.7.3、com.solotopia.nova.framework.kit.network.gamelogin 0.1.8 → 0.1.18。

- 兼容声明调整为 Unity 6000.4.2f1，配合 Nova Framework 的 Unity 6000.4.x 支持范围。

## [0.2.1] - 2026-10-23

### Fixed

- 修复 IAPDemo 退出应用时支付、恢复购买或补单回调仍向正在销毁的反馈区创建 UI 的问题；关闭或退出后停止写入页面，并在退出时释放页面会话、退订 IAP 事件。

### Changed

- 调整 IAPDemo 反馈区的位置与布局高度约束，配合页面内容布局。

## [0.2.0] - 2026-10-23

### Added

- 新增 Editor 商品目录快照和上传入口：按 Debug/Release 选择固定测试/正式地址，确定性生成明文 head 及含 catalog_hash、product_count、完整 products 的 AES body；SKU Excel 工具栏手动按钮与 Pipify“导出IAP数据到服务器”共用实现。

- 新增固定目录 Action 桥，复用投影、规范 Hash、App AES 和单次 HTTP；Prepared 原子消费，共享发送门拒并发、不重试，仅返回有限脱敏响应，保持 Inspector/Pipify 的精确版本冲突兼容。

### Changed

- 目录上传 head 的 develop_mode 使用 Debug/Release，body 使用当前 ConfigRuntimeSO 的 AppAesKey/AppAesIV。

- IAPDemo ThirdPay Panel 仅展示消耗品，首充和额外赠送奖励使用独立测试卡，普通支付不默认携带奖励。

- 最低依赖对齐至Nova Framework 0.7.0，与本轮发布的框架及 SDK 接口配套。

### Fixed

- 修复 IAPDemo 关闭重开后旧登录、查询、支付、恢复和钱包任务回写，保留核心交易；校正初始化失败说明，补齐可选商店接入、配置引用和自然语言入口。

- 修正 JCS 对 U+0085/U+2028/U+2029 的额外转义，避免 catalog_hash 不一致；仅 HTTP 409 且业务码 CATALOG_VERSION_CONFLICT 时报警告并允许 Pipify 继续，其他上传失败仍中断。

### Breaking

- 最低支持 Unity 6000.6.7f1，与 Nova Framework 基线一致。

### Important

新增支付商品目录上传，可从配置窗口或打包流水线中，将已导出的商品配置提交后台，并区分测试与正式环境，减少手工录入商品信息的工作。

## [0.1.18] - 2026-10-10

### Fixed

- 修正 Tracks 商品表 ID 为 64 位整数，明确价格来自支付表、测试标记对应 DevelopMode.Debug，并补充失败枚举及预留、客户端与服务端事件边界；运行时事件名称与上报目标保持不变。

## [0.1.17] - 2026-09-28

### Changed

- 登录 UID 由 SDKManager 补交，初始化只等待已启用的埋点能力，配置缺失时明确失败。

- Framework 依赖下界提升至 0.6.35，以匹配本包使用的 SDK 初始化与登录会话新接口。

## [0.1.16] - 2026-09-23

### Added

- IAP 支付打点支持渠道补充上下文；ThirdPay 现在可在保留既有事件语义的同时记录支付页、验单和本地订单删除结果。
- 新增可选 Store Pause/Focus 生命周期接口，`IAPPlugin` 统一接收 SDK 生命周期并按能力转发给各 Store。

### Changed

- 打点基类收口为初始化、购买、默认 guard 失败和通用属性工具；订单号、验单状态及渠道失败枚举改由各 Store 自己构造，避免父包混入渠道语义。
- IAPDemo 的 ThirdPay 状态区精简为支付是否开启、关闭失败原因和已获取商品 SKU 数量，不再展示商店、名单及 Google Policy 等内部诊断信息。

### Breaking

- 删除 `IAPStoreBase` 面向派生 Store 的旧订单、验单、发货与 ThirdPay 专属 protected 打点方法；自定义 Store 必须改为自行构造渠道属性，并复用新的通用属性与事件发送入口。

## [0.1.15] - 2026-09-18

### Added

- `IAPResult` 新增 `StoreType`，全局支付成功/失败与 Restore 事件可直接区分结果来自 Mobile、ThirdPay 或 Voucher。

### Changed

- IAPDemo 全局支付事件与 Restore 反馈中的结果文本补充 `StoreType`，方便日志直接区分商店来源。
- `RetryValidateMaxNum` 文档补充 Store 可按验单来源覆盖重试次数；ThirdPay 明确支付成功会覆盖完整重试间隔序列，关闭/返回等不明确场景仍按短验单处理。

## [0.1.14] - 2026-09-14

### Changed

- IAPDemo 补齐缺失坐标的 IAP 配置，并完善支付等待面板的加载动画显示。
- IAPDemo 的 ThirdPay 刷新入口改为读取 Store 自动预取的商品快照，不再由业务 Sample 主动发起商品列表请求。

## [0.1.13] - 2026-09-04

### Changed

- IAPDemo 适配 Framework `0.6.26` 的 `IUIManager.OnOpenUIViewFail` 事件；最低 Framework 依赖同步提升至 `0.6.26`。

## [0.1.12] - 2026-09-02

### Changed

- 为 IAP 插件补充静态配置类型元数据；Store 通过 `IAPStoreAttribute` 声明类型，未配置的可选 Store 在构造前即被跳过。

## [0.1.11] - 2026-09-01

### Changed

- IAP 日志统一收口到 `IAPLog`，由 `IAPPluginConfig.EnableIAPLog` 控制核心与各 Store 的 Debug、Warning、Error 输出，默认开启。
- `IAPStoreBase` 的日志标签扩展点由 `StoreLogTag` 更名为 `LogTag`，自定义 Store 需同步更新 override。

## [0.1.10] - 2026-08-28

### Changed

- IAPDemo 移除 Launcher Prefab 上重复的 `TextLocalizing` 组件，统一由 Framework Launcher UI 文本渲染链处理。

## [0.1.9] - 2026-08-27

### Changed

- IAPDemo 在 Network 初始化前完成 Localization 加载与当前语言初始化。

## [0.1.8] - 2026-08-27

### Fixed

- 修复 IAPDemo 覆盖导入或包升级后路径重写遗漏的问题。

## [0.1.7] - 2026-08-26

### Changed

- 优化 SKU Excel 导入、导出目录记忆、覆盖确认与商品列表检索布局。

## [0.1.6] - 2026-08-20

### Changed

- IAPDemo 移除重复场景监听，改由 Framework `0.6.16` 的统一 `SceneRoute` 接管；最低 Framework 依赖同步提升至 `0.6.16`。

## [0.1.5] - 2026-08-18

### Fixed

- `PayAsync` 路由层和 `IAPStoreBase.PayGuardAsync` 公共 guard 失败现在也会补齐 `nova_iap_local_pay_fail`，未命中具体 Store 时通过 `nova_channel` 和 `nova_reason_detail` 保留路由失败来源，便于排查未找到支付渠道、Store 禁用、未初始化、重入和商品表缺失等早期失败。

### Changed

- 将 Framework 与 GameLogin 最低依赖同步至 `0.6.15`、`0.1.8`。

## [0.1.4] - 2026-08-13

### Changed

- 将 Framework 与 GameLogin 最低依赖同步至本轮发布版本。

## [0.1.3] - 2026-08-12

### Breaking

- `IAPResult.FailReason` 改为 `ErrorDesc`；失败构造路径要求提供 `IAPErrorSource`，业务应以 `(ErrorSource, ErrorCode)` 解码失败类型。

### Added

- 失败结果可保留已生成的 `OrderId` 与补单标记，便于服务端拒绝后的订单定位。

### Fixed

- IAPPlugin 发现已安装但未配置 StoreConfig 的可选 Store 时直接跳过初始化，避免 ThirdPay/Voucher 等可选渠道因 null 配置误初始化并报错。
- IAPDemo 的 HybridCLR AOT 元数据列表补充 ThirdPay 与 Voucher 可选支付包 DLL，避免安装对应包后缺少补充元数据配置。
- IAPDemo 的 ConfigRuntime 快照不再序列化 ThirdPay 可选包 Store 配置，避免未加载 `NovaFramework.SDK.IAP.ThirdPay.Runtime` 时 ConfigRuntimeSO 整体反序列化失败。
- 登录后自动补单后台任务会在插件释放时取消，避免继续访问已释放的 Store。

## [0.1.2] - 2026-08-03

### Changed

- IAPDemo 同步 Localization 支持语言表与 JSON / Binary 数据格式能力，并将 Framework 最低依赖提升至 `0.6.3`。

## [0.1.1] - 2026-07-31

### Changed

- 将 `IAPPlugin` 初始化优先级调整为 `70`，避免与其依赖的打点插件处于同一并行分桶。

## [0.1.0] - 2026-07-29

### Changed

- 将 Framework 与 GameLogin 最低依赖分别提升至 `0.6.0` 与 `0.1.0`。
- IAPDemo 同步启动应用配置网络命令、运行时配置与场景覆盖。

## [0.0.20] - 2026-07-23

### Added

- 商品列表编辑器新增 Excel 工作簿导入与模板导出，支持校验表头、商品字段、`TableId` 范围及重复项后一次性写入配置。

## [0.0.19] - 2026-07-23

### Changed

- `EnableAlwaysPaySucceed` 限定为 Editor 调试开关，非 Editor 编译态构造 Store 上下文时强制关闭。

## [0.0.18] - 2026-07-21

### Added

- 新增 IAP 埋点表，统一记录支付、补单、恢复与商品查询的事件契约。

### Changed

- 商品列表编辑器的重复高亮语义明确为 `TableId`，允许不同 `TableId` 复用同一 `ProductID`。
- Registry 中 `0.0.17` 已存在，本次发布直接升至 `0.0.18`。

## [0.0.16] - 2026-07-14

### Changed

- 为 `IAPRequest` / `IAPResult` 增加平台票据透传字段 `ReceiptParam`，支付、补单与恢复结果可统一回传该值。
- 收敛补单扫描并发与登录前延迟请求，当前扫描结束后可按需补跑一轮，避免重复触发或漏扫。

## [0.0.15] - 2026-07-13

### Changed

- 提升 Framework、UniTask 与 GameLogin 的依赖下界，保证独立安装时完整解析到本轮 Unity 6000.5 兼容版本。

## [0.0.14] - 2026-07-13

### Changed

- 将 Nova Framework 的最低依赖版本提升至 `0.5.37`，避免安装时解析到仍使用旧契约的框架版本。

## [0.0.13] - 2026-07-08

### Fixed

- 清理 sample asmdef 克隆残留引用：删除代码未使用的 gamesave / tga / appsflyer / ad 跨包程序集引用（从 MainDemo 模板克隆时带入，IAPDemo 实际未调用），避免消费工程未安装这些无关包时编译报 CS0234。
- 补全 sample 依赖声明：package.json dependencies 增加 com.solotopia.nova.framework.kit.network.gamelogin（IAPDemo 的登录演示实际使用），修复消费工程 import sample 后缺对应程序集的编译失败。
- 保留 iap.mobile 程序集引用：IAPDemo 的移动端订阅演示（`DemoIAPBridge.Mobile.cs`）使用 `NovaFramework.SDK.IAP.Runtime` 命名空间下、由 iap.mobile 程序集实现的 `IIAPMobileSubscriptionCapable` 等能力，故 asmdef 保留该引用（该演示需搭配安装 `com.solotopia.nova.framework.sdk.iap.mobile`；因 iap.mobile 反向依赖本包，无法在本包 dependencies 声明，属伴生包软要求）。

## [0.0.12] - 2026-06-30

### Changed

- 依赖对齐：`com.solotopia.nova.framework`→`0.5.32`，修复公网 registry 仅有 0.5.32 而旧声明 0.5.31 缺失导致安装 404 的问题。

### Removed

- `IIAPStoreContext` 移除 `IUIManager UIManager` 成员，`IAPStoreContext` 构造器同步移除 `IUIManager` 参数（破坏性变更）。全仓 grep 确认无消费方引用该成员，消费方 store 实现仅透传 context，编译不受影响；`iap.mobile` 对本包依赖下界已提升至 0.0.12。

## [0.0.11] - 2026-06-19

### Changed

- 依赖对齐：`com.solotopia.nova.framework`→`0.5.31`、`com.solotopia.unitask`→`10.0.5`。

## [0.0.10] - 2026-06-18

### Changed

- 例行版本升级。

本文件记录该 UPM 包各版本的变更内容，遵循 [Keep a Changelog](https://keepachangelog.com/) 格式。

---

## [0.0.9] - 2026-06-15

### Changed
- IAPDemo sample 字体资源随包发布同步刷新。

## [0.0.8] - 2026-06-15

### Changed
- Store 上下文新增当前 `DevelopMode`，支付打点 Debug 字段改为按 `DevelopMode.Debug` 判断，不再复用 `EnableAlwaysPaySucceed`。

---

## [0.0.7] - 2026-06-10

### Changed
- 批量执行签名 UPM 重新发布，刷新包版本并对齐内网仓库分发批次。

---

## [0.0.6] - 2026-06-09

### Changed
- 刷新 IAP 主包文档索引与接入说明，统一术语与使用描述，便于 store 侧能力检索。

## [0.0.5] - 2026-06-04

### Fixed
- 修复发布产物中 SamplePathManifest 未填充重写目标的问题：发布描述符 `nova-samples.json` 的 `sampleManifestRelative` 误指向 `Configs/`（实际在 `Editor/`），导致外部工程 import 后场景 / Prefab 内资产路径仍为开发工程目录 `Assets/Samples/<Demo>/...` 而未替换为真实 import 路径。

---

## [0.0.4] - 2026-06-04

### Changed
- 重构 IAP 多包结构：渠道专属 Request / Capability / DeductPlan 下沉至各子包，启用状态与懒初始化内聚至 IAPStoreBase。
- 所有商店存储统一为 baseStore；优化支付表配置页面卡顿。

### Removed
- 删除死代码 PendingOrderQueue 与 IAPPlugin 集中管控的 m_RuntimeDisabledStores。

### Fixed
- 修正若干支付逻辑与打点报错。

---

## [0.0.3] - 2026-05-21

### Changed
- 包内结构调整与冗余资源优化。

---

## [0.0.2] - 2026-05-21

### Added
- 补齐 `CHANGELOG.md` / `LICENSE.md` / `README.md` 三件套，纳入发版强制校验。

### Changed
- 跟随主框架 0.5.0 升版。
