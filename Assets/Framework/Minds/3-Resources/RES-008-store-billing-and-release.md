---
id: RES-008
title: Google Play 与 App Store 的交易确认和上架验收
summary: 交易确认、沙盒与首审，退款和订阅通知仅更新订单、不收回权益
category: external
type: resource
status: active
date: 2026-12-08
source: 商店官方文档、移动支付服务端对接口径与 Nova Mobile IAP 源码
author: Nova team
aliases: [内购平台确认规则, 沙盒商品不可见, 新增计费点上架]
keywords: [Google Play Billing, acknowledge, PENDING, StoreKit, Paid Apps Agreement, Sandbox, RTDN, query_pending_order, VERIFIED, OnPurchaseDeferred, 补单, 订单留存, 计费商品目录, product-catalogs, catalog_hash, 后台发布审核, 订阅升降级, UpgradeDowngradeSubscription, 替换模式, 待确认单枚举兜底, 多计费点ReceiptParam, StoreKit2, App Store Server API, transactionId, verifyReceipt弃用, JWS不上送, 订阅零流量待验, miniOS15, IAP4弃用邮件]
tags: [resource, sdk, iap, store]
related:
  - "[[MOC-SDK]]"
  - "[[RES-010-taiji-v2-server-revenue-reporting|RES-010]]"
  - "[[PAT-171-payment-fulfillment-reconciliation|PAT-171]]"
---

# RES-008 · Google Play 与 App Store 的交易确认和上架验收

## 商店已经扣了款，何时确认完成

**Google Play。** `PENDING` 可能表示付款仍在进行，等待进入 `PURCHASED` 后才发放权益并确认。通常三天的确认期限从进入 `PURCHASED` 起算；到期仍未确认时，Google Play 会自动退款并撤回权益。按平台流程先核验购买，发放权益，再完成确认。消耗型商品成功 consume 即满足确认要求；非消耗品和订阅的首次购买需 acknowledge，正常订阅续费无需逐次 acknowledge。许可测试使用加速时钟。[Play Billing 集成与待处理交易](https://developer.android.com/google/play/billing/integrate) · [许可测试](https://developer.android.com/google/play/billing/test)

**App Store。** 对成功交易，先验证并持久保存购买，交付内容或解锁权益，再完成交易。未结束的交易可在之后再次交给应用处理；已经结束并消耗掉的商品，需要业务账本证明是否到账。Unity IAP 同样建议在持久履约成功后确认。项目验收要用同一原始交易号对照实际发货与商店确认时点。[[PAT-171-payment-fulfillment-reconciliation|断点与重放]] · [Apple 交易完成条件](https://developer.apple.com/documentation/storekit/finishing-a-transaction) · [Unity IAP 购买与确认](https://docs.unity.com/en-us/iap/purchases)

## 商品、沙盒与首次提审

| 场景 | 平台规则 |
|---|---|
| Google Play 商品与测试 | 一次性商品和订阅分别在 Play Console 配置，订阅以基础方案描述销售条件。许可测试支持批准、拒绝及延迟付款场景，可观察 `PENDING` 转为成功或取消后的行为。[Google Play 准备工作](https://developer.android.com/google/play/billing/getting-ready) · [Play 测试轨道与账号](https://developer.android.com/google/play/billing/test) |
| Apple 沙盒查货 | Paid Apps Agreement 需生效；Apple 还列出银行与税务信息、Bundle ID、内购能力及商品标识等影响沙盒商品可见性的条件。设备沙盒与 TestFlight 可使用 App Store 的测试环境，本地 StoreKit 配置测试覆盖应用内的购买流程。[Apple 沙盒商品不可见排查](https://developer.apple.com/documentation/technotes/tn3186-troubleshooting-in-app-purchases-availability-in-the-sandbox) · [Apple 沙盒测试](https://developer.apple.com/help/app-store-connect/test-in-app-purchases/overview-of-testing-in-sandbox/) |
| Apple 首次提审 | 每种内购类型的首项须随新的 App 版本提交。同类型首项获批且应用已有获批版本时，后续项目可单独提交。[Apple 提交内购](https://developer.apple.com/help/app-store-connect/manage-submissions-to-app-review/submit-an-in-app-purchase/) |

## 商店状态通知

Google 实时开发者通知（RTDN）提示购买状态发生变化；完整状态通过 Google Play Developer API 查询。Apple 的 App Store Server Notifications V2 可报告续费、退款等事件。[Google RTDN](https://developer.android.com/google/play/billing/rtdn-reference) · [Apple 服务端通知](https://developer.apple.com/documentation/appstoreservernotifications)

### Nova 服务端处理边界（2026-12-04 与中台服务端确认）

- 退款等商店通知由服务端接收，处理范围**限于订单状态**：服务端不回收、不扣减已发放的道具或权益。本框架对接的是存档型小游戏，道具与经济数据保存在客户端存档，服务端没有回滚道具的能力，这与服务端托管账本的重度后台游戏不同。
- 订阅续费、过期、续费失败等生命周期事件同理：服务端只落订单状态，不触发权益动作。
- 客户端要判断订阅是否仍有效，重新走订阅验单；服务端会实时向商店重新查询该订单信息，而不是只返回本地记录的状态。
- 因此客户端在退款 / 撤销场景没有强制的权益回收协议要接，订阅状态以重验单时服务端代查商店的结果为准。Google RTDN 与 Apple 通知 V2 **两家均已接入**（2026-12-14 与系统中台服务端 Kite 确认，凌治转办）；但 Apple 订阅近 30 天零线上流量，续费/退款/撤销等通知事件的处理从未被真实事件跑过，首个订阅项目上线前须连同通知一起全链路验证，排查具体事件先与服务端核对。原单归属与断点重放见 [[PAT-171-payment-fulfillment-reconciliation|PAT-171]]

## 范围与 Nova 实现

商店交易已确认后，若要追查这笔内购收入何时上报到分析平台，可按玩家 UID 查太极打点流水。[[RES-010-taiji-v2-server-revenue-reporting|太极内购收入上报与流水排查]]

本文依据 Android Developers、Apple Developer 与 Unity IAP 的公开文档，说明官方移动商店的交易确认、商品测试与提审规则。Nova 的实际确认时序见 支付父包 `com.solotopia.nova.framework.sdk.iap` 内的 `Nova/Doc/PaymentTroubleshooting.md`（[按包定位](../../Docs/Runtime/Modules/SDK/INDEX.md#sdk--kit-包文档发现)）。[[PAT-171-payment-fulfillment-reconciliation|原单归属与对账]] · [[MOC-SDK]]

## 2026-12-08 · 玩家再次上线后如何补单

移动支付服务端按当前策略永久保留已落库的订单，没有定时扫单任务。客户端上线后通过 `query_pending_order` 按当前登录 UID 拉取待处理原单。对接口径将待恢复的已验单订单称为 `VERIFIED`。Google 和 Apple 的查询列表都带有整型 `status`；客户端登记返回的原单后另行验单，按验单结果决定能否发货。商店重投待确认交易是另一路来源。退款后已经写入存档的一次性消耗道具，沿用上文的订单状态处理边界。

Google Play 的 `PENDING` 表示付款尚未完成。据项目接入口径，家长审批、家庭支付、便利店现金和分享链接四种延期场景均未作为专门业务流程接入。这四项尚缺逐项的后台配置记录。客户端可直接核实的行为是 `MobilePurchaseService.OnPurchaseDeferred` 仅记延期日志，该回调不会触发发货。

订单保留、不扫单及按 UID 拉单来自 2026-12 移动支付对接资料及渠道对照。可在 `com.solotopia.nova.framework.sdk.iap.mobile` 包内核对 `Nova/Protos/pb_net_mobile_pay.proto` 和延期回调。当前 Mobile 源码按平台待确认交易的票据 UID 判断归属。尚未登录或 UID 不匹配时，客户端把待验凭据补到购买账号的存档，保留已有的待确认记录。缺少有效 UID 时，交易继续在平台等待确认。客户端判断见 [[ADR-077-mobile-iap-order-key-tableid-receiptparam|未完成订单归属]]。两端上线情况仍需对应发布及验收记录核实。[[PAT-171-payment-fulfillment-reconciliation|原单归属与断点对账]]

## 2026-12-08 · 发版计费目录上传后的后台把关

- 客户端发版把冻结的全量 IAP 商品目录 POST 到 tools-admin 的 `/api/admin/v1/iap/product-catalogs/upload`（Debug/Release 两套环境、SubmitOnce）。HTTP 2xx 只表示后台**收妥**，不代表生效：还要在后台走一次发布审核才生效；Debug 与 Release 两套环境的生效时机一致。409 仍是目录版本冲突、本次不应用。
- 上传当场只做目录自身的结构与自洽校验：应用与解密配置、请求格式、平台/渠道枚举、版本、商品条数与实际条数一致、服务端重算 `catalog_hash`、`table_id` 为正整数且不重复、商品类型枚举、非空价格的数字格式。任一项不通过都在上传时直接拒绝。
- 上传与验单都**不与商店后台交叉核对**：不校验 `product_id` 是否已在 Google Play Console / App Store Connect 配置，也不比对价格、币种或商品类型。价格由客户端本地维护，服务端不维护价格目录；`verify_iap` 不查价格，不会因「缺计费点 / 价格与商店不一致」拒单。
- 信任边界：移动支付服务端只与 Google、Apple 交互，订单数据一律以商店侧返回为准。商品漏配、配错的坑由商店在玩家下单那一步直接挡掉（Apple 首个内购项还需随版本提审）。
- 发版顺序：先在 Play Console / App Store Connect 配好商品（Apple 首项随版本提审）→ 上传冻结目录 → 后台发布审核生效。目录先传后传不影响上传本身，但未在商店配好的商品玩家下不了单。

**两套环境分别验收。** 按 2026-12-08 服务端确认的发版流程，Debug、Release 各上传一次，各自留存本环境的收妥回执及发布审核结果。客户端每次提交只对应一个环境；Debug 的 2xx 不能用来确认 Release 已收件。可在 `com.solotopia.nova.framework.sdk.iap` 包内的 `Nova/Doc/IAPProductCatalogProtocol.md` 核对环境与单次提交规则。[定位已安装的 IAP 包](../../Docs/Runtime/Modules/SDK/INDEX.md#sdk--kit-包文档发现)

## 2026-12-10 · 同组订阅升降级当前是未接通占位（线上无项目使用）

- 现网没有项目使用「同一订阅组多档商品」的 Android 升降级购买（嬴政：「这个没人用」）。框架升降级分支发起购买仍走普通 `PurchaseProduct(新商品)`，旧订阅 token 与 `SetSubscriptionReplaceMode` 都没带进 Google 换订阅接口，Unity IAP 5.4.4 的正规入口 `UpgradeDowngradeSubscription(旧商品, 新商品, 替换模式)` 未被调用；包内 `MobileStore.md` 也注明不能据设置成功声称升降级策略已生效。
- 因此该路径按「**未实战、未真机验**的能力」对待：以后真有业务做多档升降级，需显式传旧订阅订单 + 替换模式走换订阅接口，并补真机验证。
- **注释勘误**：默认替换模式注释写 `0=ImmediateWithTimeProration`，与 Unity IAP 5.4.4 枚举不符（`0=UnknownReplacementMode`、`1=WithTimeProration`）。真接时以 5.4.4 枚举为准。（嬴政 2026-12-10 10:17/10:18 确认线上无人用；代码与枚举为我侧自查）

## 2026-12-10 · 待确认单靠商店全量枚举兜底，本地凭据槽不是唯一来源

- 恢复购买 / 补单时 `QueryPendingOrder` 会向商店枚举该账号所有未确认、未 ack 的平台单，每笔自带 purchaseToken，并带着当初编码进 `ObfuscatedAccountId`（iOS `AppAccountToken`）的身份，解 GUID 即可还原 `(uid, tableId, ReceiptParam)` 逐笔验单发货。即使同键的本地凭据槽被后一笔覆盖，前一笔仍会被商店全量拉回——本地存档只是第二条路，不靠本地槽兜底。嬴政确认 Google、Apple 等**所有商店都有这套机制，正常不会丢单**。
- 线上**确实存在**「同一商店 SKU 对应多个礼包/计费点、靠业务透传不同 ReceiptParam 区分并发在途单」的真实用法，不是纯防御性设计。业务接入硬规矩：同一商品行对应多个计费点必须传不同 ReceiptParam，详见 [[ADR-077-mobile-iap-order-key-tableid-receiptparam|ADR-077]] 与 [[ADR-072-iap-mobile-passthrough-param-layout|ADR-072]]。（嬴政 2026-12-10 16:17/16:21）

## 2026-12-11 · Apple StoreKit2 服务端验单现状（一次性内购免改，订阅零流量待验）

- 背景：Unity 发来「IAP 4 即将弃用、需迁移」的批量提醒邮件。核实后可归档：主干与所有已发布包均为 Unity Purchasing **5.4.4**（`iap.mobile`/`iap.thirdpay` package.json、工程 manifest、packages-lock 四处一致），Google 侧已用 IAP5 的 `GooglePlayReplacementMode`，客户端不直接解析 Apple 票据，Amazon/UWP 用不到；Unity 6000.4.2f1 将来升 6.7 也能正常构建。
- 与中台原生 IAP 支付服务端（凌治）确认 Nova 对应的 Apple 验单链路：
  1. 服务端**已迁移到「客户端上送 transactionId + App Store Server API」**方案，不再用旧 `appStoreReceipt`（PKCS7 整体票据）调 `verifyReceipt`。
  2. StoreKit2 交易：客户端**只上送 `Transaction.id`**，服务端即兼容；**不支持**把客户端 JWS 编码交易（`Transaction.jsonRepresentation` / JWS 签名串）直接当验单请求上送。Unity IAP 5.4.4 取 transactionId 上送正好对上该契约。
  3. **一次性（消耗型/非消耗型）内购线上运行正常**。
- 唯一空心点：**近 30 天线上没有 Apple 订阅验单流量**，订阅链路目前只有代码支持、没有真实样本背书。首个订阅项目上线前，必须在沙盒 / TestFlight 用真实订阅交易把 **购买 / 续费 / 恢复 / 退款（含 App Store Server Notifications V2）** 全链路验一遍，不能仅凭「代码支持」判定稳定。Apple 通知 V2 与 Google RTDN 两家服务端均已接入（2026-12-14 Kite 确认，见上文「商店状态通知」），结合订阅零流量，通知的续费/退款/撤销处理同样无真实样本，与首个订阅项目一起在沙盒/TestFlight 全链路验。
- 客户端前瞻：StoreKit2 要求 **min iOS 15**，框架不强制该下限，以各业务工程 Player Settings 为准；若还有项目卡 iOS 14 及以下需单独评估。
- 结论：**不需要为 StoreKit2 改动 Nova 对应服务端或客户端**；Unity IAP4 弃用邮件对本项目无行动项。内部原生 IAP 验单后端按框架代际分多套（solar 两套、nova 一套），Nova 只对应最新这套，旧代际与 Nova 无关（内部服务拓扑见云端 knowledge `payment/payment-server-topology.md`，不入公开库）。

## 2026-12-14 · 票据 UID 归属只保护消耗品；订阅与买断允许跨 UID 验单（服务端全局校验不做）

- 平台账户模型（商店接入同学确认）：**消耗品 consumable**（金币/药水，consume/acknowledge 后商店不再返回）的权益只属于付款当次游戏账号，是唯一需要按票据内写死的游戏 UID（Google `obfuscatedAccountId` / Apple `appAccountToken`）做归属拦截的类型；`iap.mobile` 0.2.6 的待确认单归档修复覆盖此口。
- **订阅 subscription 与一次性买断 non-consumable**（去广告/永久解锁；口语中的“一次性消耗品”常指此类）是 Apple/Google **商店账号的系统账户属性**，平台要求随商店账号跨设备、跨游戏 UID 恢复验单，本就允许“请求 UID ≠ 购买时 UID”，**不能按游戏 UID 拦截**，否则会误伤平台规定的合法恢复。
- 最终结论：服务端曾评估的“票据 UID 与请求头 UID 不一致即拒绝/新增错误状态”全局校验**确认不做**（会误伤订阅/买断，且历史旧单可能无透传 UID）；归属主防线在客户端消耗品待确认单处理，服务端排期的统一校验撤回。
- 遗留客户端自检（不改变上述结论）：①0.2.6 的 UID 归档/拦截只作用于消耗品待确认单，不影响订阅/买断的正常恢复；②消耗品“A 扣款未确认杀进程 → 切 B 恢复不发货 → 切回 A 补验发货”端到端联验。
- Family Sharing（家庭共享）：现网与在研项目均未开通，业务侧明确暂不支持（连同延期支付场景延后）；框架当前不读 `OwnershipType`、未接撤销回调，与现状对齐，记为**已知空心点而非缺陷**。真要启用的前置：ASC 按商品开启（不可逆）→ 客户端补 `OnEntitlementRevoked` 收权 → 服务端 ASSN 的 REVOKE 处理 → 家庭测试账号验证“获得/退款或停共享/回收”。
