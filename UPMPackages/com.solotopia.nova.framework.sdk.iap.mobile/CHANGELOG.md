# Changelog

## [Unreleased]

## [0.2.8] - 2026-12-30

### Added

- 补充移动商店商品不可用时的排查说明，区分商店连接、部分商品拉取失败与平台返回的错误。

## [0.2.7] - 2026-12-15

### Fixed

- 升级期间若支付基础包尚未就绪，渠道会等待 IAP 0.2.6 或更高版本，再自动恢复编译。

## [0.2.6] - 2026-12-11

### Fixed

- Google Play 消耗品的待确认订单在登录前或切号后会先归档到购买账号，保存成功后可提前确认，购买账号登录后仍按原单补验。

## [0.2.5] - 2026-12-08

### Added

- Apple 和 Google 支付补单、验单与订阅验证的默认网络指令现随包提供。项目启用 Framework 的内置指令表后，可在 Network Inspector 打开表格调整路由，然后从内置指令表单独导出数据和类型。

### Breaking

- Google 和 Apple 的查单、普通验单和订阅验单改用包内固定指令，ConfigMaster 移除了六个指令名称输入框。曾使用自定义名称的项目，请将原路由的主机键、路径等差异迁到内置指令表中同用途的行，再导出数据和类型。

### Fixed

- 保留旧配置中保存的网络指令别名。选择稍后迁移时可继续使用原普通表，加载内置指令表后自动切换到包内标准名称。

- 修复切换游戏账号后恢复购买可能把待确认订单发给当前账号的问题。登录前或切号后收到的待确认订单可凭票据中的游戏账号写回原账号存档，供该账号登录后补单。

### Changed

- 移动支付手册补充了补单和发货判断。切换账号、平台重投待确认订单或同一商品有多笔交易时，可以按购买账号和原始凭据逐笔核对，区分等待验单、允许发货和已经补发的结果。[移动商店手册](Nova/DOCS/MobileStore.md)

## [0.2.4] - 2026-11-13

### Changed

- 修正移动内购文档与父支付包架构、商品目录协议的查找方式，按实际安装包定位，并补齐本包协议与源码链接。

## [0.2.3] - 2026-11-11

### Changed

- 官方内购打点统一使用运行配置的平台与运营渠道，新增 nova_store_type=Mobile；nova_channel 不再按平台发送 google、ios 或 mobile。

- 最低 IAP 依赖提升至 0.2.6，配套新版支付统计功能，避免消费项目因安装旧版依赖而编译失败。

## [0.2.2] - 2026-11-11

### Fixed

- 购买透传编码保留 uid 和 receiptParam 的原始字母大小写，数值 tableId 使用小写十六进制，不再把整段编码强制转为大写；平台 UUID 回传仍可能规范大小写，订单匹配规则保持不变。

## [0.2.1] - 2026-10-23

### Changed

- 对齐依赖版本：com.solotopia.nova.framework 0.7.0 → 0.7.3、com.solotopia.nova.framework.sdk.iap 0.2.0 → 0.2.2、com.unity.purchasing 5.3.1 → 5.4.4。

- 兼容声明调整为 Unity 6000.4.2f1，配合 Nova Framework 的 Unity 6000.4.x 支持范围。

- Unity Purchasing 5.4.4 的 Android 原生依赖升级至 Google Play Billing 9.0.0；需在目标商店环境验证购买链路。

## [0.2.0] - 2026-10-23

### Fixed

- 修正 README 中过期的安装版本与 IAP Core 依赖说明，使其与包清单一致。

## [0.1.15] - 2026-10-23

### Changed

- 补充商品级回调注册、重复成功忽略及平台已有购买结果汇总日志，便于定位商品与恢复链路的回调停点。

- 最低依赖对齐至Nova Framework 0.7.0、IAP Core 0.2.0，与本轮发布的框架及 SDK 接口配套。

### Fixed

- `MobileStore` 实现 `IIAPStorePauseListener` 与 `IIAPStoreFocusListener`：Android 下平台已有购买拉取期间回到前台时，延迟 3 秒重新调用 `FetchPurchases`。Unity IAP（5.3.0 至最新 5.4.4 均未修复）只保留最后一次 `FetchPurchases` 的回调，Google 平台回到前台时其内部 `OnFocusChanged` 重拉会覆盖本模块回调，导致"已有购买拉取中"永不结束、登录后的权益刷新一直延后，订阅与去广告权益不再发送验单协议。相关代码以 `[UnityIAP-FocusRefetch-Workaround]` 标记，官方修复后可整体删除。

### Breaking

- 最低支持 Unity 6000.6.7f1，与 Nova Framework 基线一致。

## [0.1.14] - 2026-09-23

### Changed

- Mobile 的订单号、验单状态和失败原因字段改由 `MobileStore.Track.cs` 直接构造，继续保持既有 `nova_order_id` 语义。
- 最低 IAP Core 依赖提升至 `0.1.16`，使用新的通用打点属性与事件发送入口。

### Fixed

- 平台已有购买与权益查询并发时，权益恢复会等待 receipt 缓存完成再生成验单记录，并从 `Entitlement.Order` 兜底缓存票据，避免已拥有的非消耗品因缺少 Google token 跳过验单并派发空恢复事件。
- 登录补单早于 Unity IAP 商店连接完成时会保留待刷新权益，并在商店和商品就绪后自动补跑；平台已有购买拉取失败时也会通过统一入口执行服务端、本地和权益兜底，避免后台连接时序造成启动补单缺口。
- Unity IAP 商店连接改由 Store 运行期后台任务等待，并接入 Dispose 取消令牌，避免平台连接长期无回调时阻塞游戏主 Loading。
- 用户取消或平台拒绝活跃支付时，失败回调改为交给 `PayAsync` 返回边界统一打点，避免同一次失败重复发送 `nova_iap_local_pay_fail`；无返回链路的迟到回调仍保留一次兜底记录。
- Android 验单成功打点改用 Google 订单号持久化去重，并在再次遇到历史订单时迁移旧版 purchase token 记录，避免存档继续保存 token 作为打点身份。

## [0.1.13] - 2026-09-18

### Fixed

- WebGL 下保留配置类型所在 Runtime 程序集，避免 Config 资产中的 Mobile Store 配置产生 Missing types 警告；非移动平台验单分支不再产生无 `await` 编译警告。

### Changed

- Mobile 支付成功与验单结果显式标记为 `IAPStoreType.Mobile`，使 IAP 全局事件可识别结果来源。

## [0.1.12] - 2026-09-02

### Changed

- Mobile Store 显式声明 `IAPStoreType.Mobile`，并在 WebGL 下排除移动商店程序集。

## [0.1.11] - 2026-09-01

### Changed

- Mobile Store 与内部服务统一通过 IAP 日志网关输出日志，并适配 `IAPStoreBase.LogTag` 扩展契约。

## [0.1.10] - 2026-08-26

### Fixed

- 验单队列处理期间同步占用订单键，避免同一订单被重复加入队列。
- 合并重复平台订单并限制仅对可恢复状态重新验单，避免重复回调覆盖有效订单状态。

### Changed

- `nova_iap_validate_success` 按当前 UID 持久化平台注册订单键去重，历史与运行期缓存最多保留 300 条。

## [0.1.9] - 2026-08-18

### Fixed

- `MobileStore.PayAsync` 返回失败 `IAPResult` 时统一补齐 `nova_iap_local_pay_fail`，覆盖商品未获取、商品不可用、透传参数非法、Store guard、平台失败与主动支付后的验单失败；平台失败回调不再直接上报该事件，避免同一次失败重复打点。

### Changed

- 将 Framework 与 IAP 最低依赖同步至 `0.6.15`、`0.1.5`，并将商品拉取重试默认值投影到 Sample ConfigMaster。

## [0.1.8] - 2026-08-14

### Fixed

- 启动期商品拉取成功后不再自动调用 `RestoreTransactions`，避免 iOS 进游戏弹出 Apple ID 验证框；订阅和非消耗品恢复仍通过 `FetchPurchases`、服务端查单、本地补单和权益刷新链路兜底。
- 订阅到期倒计时不再复用手动 `RestoreAsync`，改为先 `FetchPurchases` 刷新平台已有购买与票据缓存，再执行权益刷新，避免后台到期检查触发 iOS 恢复购买弹框。

## [0.1.7] - 2026-08-13

### Breaking

- 移除移动内购网络请求的明文调试开关；支付通信固定使用标准 Protobuf 与 AES 加密链路。

### Changed

- 将 Framework 与 IAP 最低依赖同步至本轮发布版本。

## [0.1.6] - 2026-08-12

### Fixed

- Google / Apple 验单请求的 `price` 改为支付表 `IAPProductEntry.Price`，并按不受地区影响的格式解析；不再使用 Unity IAP 的 Storefront 本地化价格，避免服务端验单金额漂移。

## [0.1.5] - 2026-08-12

### Fixed

- `ReceiptParam` 与 uid 在发起支付前改为校验可逆 GUID 槽位：拒绝非十六进制和前导 `0` 的非空值，避免 iOS 未写入 `AppAccountToken` 或回调解码后把业务订单误判为补单。
- 商品信息整体拉取失败后会自动按 2s / 5s / 10s 最多重试 3 次；任一轮收到成功商品，或失败数量小于请求数量时即停止重试，并在重试前清理上一轮失败 SKU 缓存，避免网络抖动导致商品永久不可用。
- 商品拉取成功后会清理旧失败 SKU，并按 StoreController 当前状态恢复仍缺失的 pending SKU；失败回调也只把当前仍缺失的 SKU 标记为不可用，避免迟到失败回调污染已成功商品。
- 未完成订单改以 `tableId + ReceiptParam` 识别并迁移旧存档，修复多个礼包共用 SKU 时错认订单。
- 释放 Store 时统一取消商品、补单、验单与权益刷新后台任务，避免迟到回调访问已释放对象。

### Changed

- 最低依赖提升至 Framework `0.6.9` 与 IAP `0.1.3`。

## [0.1.4] - 2026-08-07

### Changed

- 平台订单成功、待确认与失败日志补充交易 ID、Apple Original Transaction ID、App Account Token、Google Obfuscated Account ID、透传 UUID、失败详情及 tableId 解析来源，便于定位订单归属与确认失败。

## [0.1.3] - 2026-08-06

### Changed

- `coreVersion` 与 `com.unity.purchasing` 依赖同步为 `5.3.1`。

## [0.1.2] - 2026-07-31

### Fixed

- 商品信息正在拉取或已成功拉取时忽略重复请求；失败状态仍允许后续商店连接回调重试。

## [0.1.1] - 2026-07-31

### Changed

- 更新 Mobile IAP 架构、商店接入与维护说明，使包内文档与当前实现保持一致。

## [0.1.0] - 2026-07-29

### Changed

- 将 Framework 与 IAP 最低依赖版本统一提升至 `0.6.0` 与 `0.1.0`。

## [0.0.14] - 2026-07-23

### Changed

- 合并并精简 Mobile IAP 架构、初始化与工具说明，以当前实现文档作为包内维护入口。

## [0.0.13] - 2026-07-23

### Changed

- `EnableAlwaysPaySucceed` 调试支付成功分支仅在 Editor 编译态保留，移动端产物不再包含 `MOCK_ORDER_MOBILE` 路径。

## [0.0.12] - 2026-07-21

### Fixed

- 注册 Unity IAP 商品前过滤空 `ProductID` 并去除重复平台商品 ID，避免无效商品导致商店初始化异常。

### Changed

- 商品拉取前输出实际注册数量，便于定位商店配置问题。
- Registry 中 `0.0.11` 已存在，本次发布直接升至 `0.0.12`。

## [0.0.10] - 2026-07-14

### Changed

- 平台账号字段改为 `uid8 + tableId8 + receiptParam16` 布局，支付前严格校验透传参数容量，并在支付、补单与恢复结果中回填 `ReceiptParam`。
- 非消耗品与订阅权益刷新改为等待商品拉取完成后执行，恢复购买期间统一接入 Loading 引用计数。

### Fixed

- 修复部分商品拉取失败后权益刷新被永久阻塞、补单扫描并发漏跑，以及服务端发货成功但平台确认失败时订单记录过早删除的问题。

## [0.0.9] - 2026-07-13

### Changed

- 提升 Framework、IAP 与 UniTask 的依赖下界，保证独立安装时完整解析到本轮 Unity 6000.5 兼容版本。

## [0.0.8] - 2026-07-13

### Changed

- 将 Nova Framework 的最低依赖版本提升至 `0.5.37`，避免安装时解析到仍使用旧契约的框架版本。

## [0.0.7] - 2026-06-30

### Changed

- 依赖对齐：`com.solotopia.nova.framework`→`0.5.32`、`com.solotopia.nova.framework.sdk.iap`→`0.0.12`（适配 iap 0.0.12 移除 `IIAPStoreContext.UIManager` 的破坏性变更），修复公网 registry 仅有 0.5.32 而旧声明 0.5.31 缺失导致安装 404 的问题。

## [0.0.6] - 2026-06-19

### Changed

- 依赖对齐：`com.solotopia.nova.framework`→`0.5.31`、`com.solotopia.nova.framework.sdk.iap`→`0.0.11`、`com.solotopia.unitask`→`10.0.5`。

## [0.0.5] - 2026-06-18

### Changed

- 例行版本升级。

本文件记录该 UPM 包各版本的变更内容，遵循 [Keep a Changelog](https://keepachangelog.com/) 格式。

---

## [0.0.4] - 2026-06-15

### Changed
- Mobile 打点 Debug 字段改为按父包注入的 `DevelopMode.Debug` 判断，不再使用 `EnableAlwaysPaySucceed`。

---

## [0.0.3] - 2026-06-10

### Changed
- 批量执行签名 UPM 重新发布，刷新包版本并对齐内网仓库分发批次。

---

## [0.0.2] - 2026-06-09

### Changed
- 订阅商品在自身有效期内重复支付时，本地直接返回 `IAPMobileErrorCode.SubscriptionIsReady`，不再继续调用 Unity IAP 平台购买。
- 调整启动补单顺序：首次 UID 会先等待服务端未完成订单查询返回，再统一执行本地补单扫描；远端成功但列表为空也会记录为已查询。
- Apple 订单的 `TransactionId` 现在会写入本地订单存档，重启后补单验单不再丢失商店订单号。

## [0.0.1] - 2026-06-03

### Added
- 首个版本：Google Play + iOS App Store 官方内购 store。
- 补齐 `CHANGELOG.md` / `LICENSE.md` / `README.md` 三件套，纳入发版强制校验。
