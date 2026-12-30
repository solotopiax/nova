# Mobile、ThirdPay 与 Voucher 支付联调与逐笔对账

玩家反馈「已经扣款，礼包没到」时，先找原交易，分别核对商店扣款、游戏服验单、商店确认和游戏发货四个时间点。本文按 `cd16a4c13` 的客户端实现串起 Mobile、ThirdPay 与 Voucher 三个 Store。路由和配置入口见 [IAP 核心包架构](IAP-Architecture.md)。

## 支付未进入目标商店

适用于 IAP 核心包 `0.2.10`。点支付后没有弹出目标商店时，先按同一次操作的已有脱敏记录核对 `IAPResult` 的 `ErrorSource`、`ErrorCode` 和 `ErrorDesc`。

1. 若来源为 `PluginRouter` 且错误码为 `1`，先看描述。请求为空或未匹配渠道时，核对请求子类与目标商店的 `CanHandle`。再查渠道包是否已加载、`IAPPluginConfig.StoreConfigs` 是否漏配或重复。同一渠道只取首条配置，未配置时跳过构造。
2. 若描述为商店已禁用，说明已匹配渠道。错误码为 `2` 时，检查当时渠道是否已就绪。两种情况都可能在 `PayGuardAsync` 内停止。仅有 `StoreType` 不能证明请求已送到平台。
3. 已有同次平台回调时，转查对应渠道的处理结果。缺少回调证据时保留未知，不发起购买、查单或补单。

升级或回退后，从当前核心包和渠道包的索引重新核对上述分支。未找到对应版本时停止沿用旧说明。

## 先排除平台侧事故

玩家反馈扣款未到账，或支付、验单整体异常时，先确认不是平台侧故障，再进入逐笔对账：

| 平台 | 官方状态页 |
|---|---|
| App Store / StoreKit / 收据验证 | https://developer.apple.com/system-status/ |
| Google Play Billing / 订阅 / Integrity | https://status.play.google.com/ |

状态页标黄或标红期间按平台事故定性，同步业务方等待恢复，不在客户端做猜测性改动；恢复后对受影响时段订单按本文补单流程核对。推送、登录、广告等其他平台服务的状态页见 Minds [RES-016](../../../../Assets/Framework/Minds/3-Resources/RES-016-mobile-platform-status-pages.md)。

## 一笔钱走哪条路

`com.solotopia.nova.framework.sdk.iap` 0.2.8 是路由父包。`IIAPPlugin.PayAsync<T>` 按请求类型选择已配置的 Store；Google Play 和 App Store 共用 Mobile。登录时向 Store 交付游戏 UID。插件进入 Ready 后，还需确认目标 Store、商品和当前账号各自就绪。[购买与发货资格](IAPPlugin.md#支付返回值与发货资格) · [框架 SDK 公共接口的包内位置](#框架文档与知识条目)

| 付款路径 | 发起、验单与返回 | 按哪笔交易追 |
|---|---|---|
| Mobile（Google Play / App Store） | `IAPMobileRequest` → 检查同一业务键的未验旧单 → 找到平台商品并调用 `PurchaseProduct` → `OnPurchasePending` 核对票据中的购买 UID → 同账号按平台和商品类型送游戏服验单。`Verified`、`Delivered` 允许发货；`Reissued` 可成功返回，但禁止再发；`Invalid` 失败。 | 用 `TableId + ReceiptParam` 找本地业务单。Google 核 purchase token，Apple 核 transaction ID，再核响应的 `order_id`。SKU 可被多笔交易共用。 |
| ThirdPay（外部支付页） | `IAPThirdPayRequest` → 按账号、地区检查服务端可售配置和 `ThirdProductID` → 生成并保存 `ClientOrderId` → 打开页面 → 成功回调或页面返回后向游戏服查验。`Paid` 允许发，`Delivered` 成功但禁止再发，`Processing` 留单。 | 同时取 `client_order_id` 和 `server_order_id`。页面打开、关闭、付款回调及服务端验单各有记录。 |
| Voucher（钱包抵扣） | 刷新当前账号钱包 → 以千分之一货币单位报价 → `IAPVoucherRequest` 固定扣减内容 → 持久化 `game_order_id` 后发扣减请求。`Success` 与 `Shipped` 均可产生允许发货的结果。 | 用游戏 UID、`game_order_id`、冻结的券或赠币明细追扣减与发奖，重放沿用同一订单号和明细。 |

**Mobile 的确认顺序影响掉单排查。** 验单可接受后，若持有平台 `PendingOrder`，Mobile 先存 `AwaitingConfirm` 并请求 `ConfirmPurchase`，再派发适用的成功或恢复事件、完成主动支付等待。无待确认平台对象时，先删本地已验记录。业务返回时既可能尚未收到平台确认回调，也没有一个由框架等待的「奖励已持久化」回执。对这类消耗品，按同一原交易比对平台确认与实际权益变更。对应实现为下表 Mobile 的 `ConfirmAndFinish` 和 `FinalizeVerifiedOrderRecord`。[Mobile 源码坐标](#三家-store-的包内文档) · [PAT-171 交易归属与对账](#框架文档与知识条目)

最小接口 `IIAPResult` 只保证商品、成功状态、错误来源、错误码、描述及订单号。发货方读取包内 `IAPResult.CanDeliver` 和 `StoreType`，把主动返回、`PaySuccess` 和恢复回调交给同一订单消费者。Android ThirdPay 购买前补单可逐单发事件；整批成功的返回值可同时满足 `OrderId` 为空、`CanDeliver=false`。一次批次返回不增加发货笔数。

## 工单如何查到断点

| 玩家现场 | 从哪里接着查 | 可对照的记录 |
|---|---|---|
| 点击后没有支付页 | 查目标导出的 Store 配置、UID、平台查货结果、透传参数及是否已有进行中订单。Mobile 同业务键旧单、ThirdPay 窗口内旧单都可在购买前先恢复。 | 原单已扣款时记录原交易号，先验原单。Editor 模拟成功仅能验证界面。 |
| 扣款时断网、杀进程或重启 | Mobile 的补单扫描读取本地和服务端未完成单；登录前已请求的扫描可在登录后补跑。平台也可重投 Pending 交易。纯 `Purchasing` 占位不含扣款证明；Google 缺 token 可留单，Apple 缺 `order_id` 的相关记录会被清理。 | 平台在登录前重投时，按票据 UID 查购买账号的本地存档。卸载后再用平台原始凭据与服务端待验列表对账。 |
| 已验单但仍显示处理中 | `AwaitingConfirm` 在购买账号下收到匹配的 `PendingOrder` 时可重试确认。普通本地验单扫描跳过这一状态。若确认回调丢失，查商店最终状态、游戏服未完成列表和发货流水。 | 区分「已经发出确认」「平台已确认」和「玩家已到账」。 |
| 重装后要求恢复 | Mobile 手动恢复重点查非消耗品和有效订阅权益；查挂单用 `CheckLocalOrdersAsync`。ThirdPay 和 Voucher 的手动 Restore 沿用空结果，前者另查服务端待处理单，后者重放当前账号的本地交易日志。 | 平台恢复列表通常不含已消费商品；清除本机数据会丢失本地钱包日志。核对原交易与已有发货流水。 |
| 支付页已关或钱包已扣 | ThirdPay 用原 `ClientOrderId` 查服务端，核支付页回流与查单时点。Voucher 结果未知时重送原交易，已标待派发时只重放结果。 | 对照支付服务回执或钱包扣减流水，再核同一原单的权益变更。 |
| 同 SKU 有多笔、或购买期间换号 | 尚未登录或账号不同时，Mobile 按票据 UID 和 `TableId + ReceiptParam` 把凭据写到购买账号存档。Google Play 消耗品的待验记录落盘后可提前确认。已有的 `AwaitingConfirm` 保留给购买账号处理。 | 分别核对原账号存档、提前确认回执、原账号的 `QueryPendingOrder` 与最终验单。清除本地数据后要验证游戏服仍按购买 UID 返回已支付未验单。逐笔比对平台凭据、服务端单号和实际收奖账号。 |

工单先固定应用、版本、平台、渠道、环境、交易时间和商品。用原单在受控系统比对商店交易、验单响应与业务发货账，记录交易号、余额或权益变更、平台确认时间。工单引用可检索的脱敏指纹。`nova_iap_buy`、`nova_iap_local_pay_success`、`nova_iap_validate_success` 分别定位购买发起、本地流程和验单；验单成功事件可包含 `Reissued`。这些埋点经可用的 `ITrackPlugin` 上报，玩家到账另看同一原单的权益记录。[框架 Tracks 与事件派发文档](#框架文档与知识条目)

## 错误码按来源检索

保留 `ErrorSource + ErrorCode + ErrorDesc`，如有原厂失败详情也一并核对。以下为四个枚举共 56 个已声明值（含各自的 0、辅助诊断及保留值）。查某个整数时先选来源；埋点中的验单细码和 `PayAsync` 返回的错误可不同。

| 来源与枚举 | 按数值查 | 现场处置 |
|---|---|---|
| PluginRouter · `IAPPluginErrorCode` | 0 无错，1 商店不可用，2 初始化失败，3 正在购买，4 缺商品 | 查请求子类、已启用 Store、连接和配置行。 |
| Mobile · `IAPMobileErrorCode` | 0 无错，1 缺商品，2 已有订阅，3 通用取消，4 商店不可用，5 正在购买，6 网络错误，7 服务端判验单失败，8 初始化失败，9 透传非法 | 区分 UID、查货、平台和验单阶段。4 的具体原因看描述；6 先复验原单。 |
| Mobile · 平台购买失败 | 1000 购买不可用，1001 已有待处理购买，1002 商品不可用，1003 签名无效，1004 用户取消，1005 支付被拒，1006 重复交易，1007 平台校验失败，1008 商店未连接，1009 找不到购买，1010 未知 | 保留原厂 `Details`。待处理或重复交易应先查原单；确认阶段失败另查 `AwaitingConfirm`。 |
| Mobile · 验单诊断 | 2000 网络不可用，2001 请求失败，2002 响应缺项，2003 待验，2004 缺凭据，2005 无效，2999 未知（保留） | 查每笔响应和本地记录，例如 2005 可对应业务返回 Mobile 7。 |
| ThirdPay · `IAPThirdPayErrorCode` | 0 无错，1 初始化失败，2 取消，3 网络错误，4 验单失败，5 商店不可用，6 页面关闭，7 外部结算未就绪，8 人工发货标识，9 订单未决，10 补单失败 | 用原单对照地区配置、页面回流和服务端验单响应。8 的枚举名不能证明人工已发。 |
| Voucher · `IAPVoucherErrorCode` | 0 无错，1 钱包未就绪，2 价格无效，3 余额不足，4 报价过期，5 交易未决，6 网络错误，7 服务端拒绝，8 交易日志错误，9 协议错误，10 账号过期，11 测试发放不可用 | 过期报价重取当前钱包。未决扣减重放原单。10、11 等辅助能力错误要连同调用入口解释。 |

## 新增计费点的配置与测试

1. 导入 SKU 表后，比对本次改动的 `TableId`、`ProductID`、商品类型及旧行。Mobile 接受不超过 99,999,999 的正数 `TableId`；ThirdPay 另用 `ThirdProductID` 匹配。旧挂单恢复还会用到原商品行。
2. 核对目标平台、渠道和模式导出的商品、Store 配置及验单命令。Nova 目录上传读取已导出配置，HTTP 2xx 表示请求获接收。该操作不会在 Google Play 或 App Store 创建商品。[商品目录上传协议](IAPProductCatalogProtocol.md)
3. 用目标签名包读取平台返回的商品及本地化价格。按同一原单记录购买、验单、确认和发货；取消、扣款后断网、重启重放、同 SKU 多单和切号可分别复现各分支。[官方商店测试与提审规则](#框架文档与知识条目)

## 三家 Store 的包内文档

本包的 [IAPPlugin](IAPPlugin.md) 说明结果字段与路由；[IAP 核心包架构](IAP-Architecture.md) 说明 Store 扩展规则。[IAPPlugin.cs](../Scripts/Runtime/IAPPlugin.cs) 第 199 行是购买入口，第 308 行是补单入口。下表行号基于 `cd16a4c13`。子包按[已解析包定位方法](../../README.md#跨包文档定位)打开，路径相对于该行的包根。

| 子包与版本 | 包内权威文档 | 核对实现 |
|---|---|---|
| `com.solotopia.nova.framework.sdk.iap.mobile` 0.2.4 | `Nova/DOCS/MobileStore.md`、`Nova/DOCS/MobileIAP-Architecture.md` | `Nova/Scripts/Runtime/Services/Purchase/MobilePurchaseService.Methods.cs:376` 判断待确认单归属。`Nova/Scripts/Runtime/Services/Validation/MobileValidationService.Methods.cs:259` 合并服务端待验单，`822` 行 `ConfirmAndFinish`，`893` 行 `FinalizeVerifiedOrderRecord`。 |
| `com.solotopia.nova.framework.sdk.iap.thirdpay` 0.1.6 | `Nova/Doc/ThirdPayStore.md`、`Nova/Doc/PlatformPaymentPolicy.md` | `Nova/Scripts/Runtime/Services/Order/ThirdPayOrderValidationService.cs:354` 生成逐单结果。 |
| `com.solotopia.nova.framework.sdk.iap.voucher` 0.0.1 | `Nova/Doc/VoucherStore.md` | `Nova/Scripts/Runtime/Services/Net/ProtobufVoucherGateway.Methods.cs:150` 映射扣减状态。 |

## 框架文档与知识条目

按[跨包文档定位](../../README.md#跨包文档定位)找到 `com.solotopia.nova.framework` 的 `PackageInfo.resolvedPath`。以下路径均相对于该包根。

| 主题 | Framework 包内路径 |
|---|---|
| IAP 公共接口 | `Docs/Runtime/Modules/SDK/INDEX.md#iap-公共层` |
| 支付埋点的登记与派发 | `Docs/TRACKS.md`、`Docs/Runtime/Modules/SDK/Plugins/Tracking/ITrackPlugin.md#一次事件的多个接收方` |
| PAT-171 原单归属与对账 | `Minds/2-Areas/Patterns/PAT-171-payment-fulfillment-reconciliation.md` |
| RES-008 商店确认、沙盒与提审 | `Minds/3-Resources/RES-008-store-billing-and-release.md` |
| RES-016 平台官方服务状态页（支付/推送/登录/广告） | `Minds/3-Resources/RES-016-mobile-platform-status-pages.md` |
