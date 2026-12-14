---
id: PAT-171
title: 支付原单归属、持久发货与断点对账
summary: 按原交易对照扣款、验单、商店确认与权益变更
category: module
type: pattern
status: active
date: 2026-12-08
source: Nova 支付包源码与文档、网页支付服务端团队 2026-12 确认
author: Nova team
aliases: [付了钱没到账, 补单重复发奖, 同 SKU 错单]
keywords: [支付, 漏单, 重发, 幂等, 切号, SKU, 原始交易, 发货流水, 重放]
tags: [pattern, sdk, iap, recovery]
related:
  - "[[ADR-072-iap-mobile-passthrough-param-layout|ADR-072]]"
  - "[[ADR-077-mobile-iap-order-key-tableid-receiptparam|ADR-077]]"
  - "[[PAT-165-mobile-iap-pay-failure-track-boundary|PAT-165]]"
  - "[[PAT-167-thirdpay-payment-terminal-and-validation-tracking|PAT-167]]"
  - "[[RES-008-store-billing-and-release|RES-008]]"
  - "[[RES-014-thirdpay-server-order-lifecycle|RES-014]]"
  - "[[MOC-SDK]]"
---

# PAT-171 · 支付原单归属、持久发货与断点对账

## 适用场景

排查已扣款未到账、同一笔支付多次通知、切号后交易归属不清时，先分别找出原始交易和游戏权益记录。一次购买可能触发主动返回、事件及恢复回调，通知次数和交易笔数应分开统计。

## 原单与接收账号

| 渠道 | 从哪条记录开始 | 对照什么 |
|---|---|---|
| Mobile | 购买时的游戏 UID、本地 `TableId + ReceiptParam`、Google purchase token 或 Apple transaction ID | 同一 SKU 可能有多笔交易；按每笔平台凭据和验单响应匹配，尤其留意用商品缓存凭据合并待验单的分支。[[ADR-072-iap-mobile-passthrough-param-layout|平台透传]] · [[ADR-077-mobile-iap-order-key-tableid-receiptparam|本地订单键]] |
| ThirdPay | 支付页对应的 `client_order_id` 和验单返回的 `server_order_id` | 支付页回调、逐单验单与整批恢复各有结果。整批返回成功时，已派发的单笔交易按原单统计。[[PAT-167-thirdpay-payment-terminal-and-validation-tracking|ThirdPay 回流与验单]] |
| Voucher | `game_order_id`、该次冻结的券或赠币明细 | 网络结果未知时沿用原号与原明细重放；结果派发后、删除日志前中断，可能再次收到同一结果。 |

## 从扣款查到权益变更

1. 按同一应用、环境和游戏 UID 取商店扣款或钱包扣减记录，再以原单匹配验单结果。排查 Mobile 切号时，比对平台 `PendingOrder` 的票据 UID 和回调时的登录 UID。两者不同或尚未登录时，到购买账号的 `data_{uid}` 查同键记录。Google Play 消耗品可在原账号登录前确认。对账时分别核对平台回执和原账号的待验记录，清档后查服务端按原 UID 返回的待验列表。
2. 分开记录验单响应、商店确认请求、确认回调和游戏发货。Mobile 持有待确认平台订单时，先保存 `AwaitingConfirm`，请求商店确认，然后派发业务结果。框架没有等待项目发货持久化回执的步骤。
3. 判定发货资格时同时读 `StoreType` 和 `CanDeliver`。Mobile 的 `Delivered` 允许发货，ThirdPay 的 `Delivered` 禁止再次发货；恢复批次完成也可能没有可发货订单。主动返回、成功事件和重放交给同一订单消费者，逐笔比较权益实际变更的次数与数量。
4. 若在商店确认和发货之间退出，已消费商品可能从商店恢复结果中消失。用原交易号比对已有发货流水与权益变更；恢复列表为空不能证明没有扣款。单次失败打点的统计边界见 [[PAT-165-mobile-iap-pay-failure-track-boundary|PAT-165]]。

## 反例与依据

只按商品 ID 统计会把同价礼包的不同订单混在一起；只按成功回调次数统计也会把重复通知计成多笔。查同 SKU 多单、重启或切号时，应在同一原单下重建时间顺序。上述情形描述实现允许的中断或重放条件。

各 Store 的源码文件、行号与排查分支见 支付父包 `com.solotopia.nova.framework.sdk.iap` 内的 `Nova/Doc/PaymentTroubleshooting.md`（[按包定位](../../../Docs/Runtime/Modules/SDK/INDEX.md#sdk--kit-包文档发现)）。平台的确认及恢复条件见 [[RES-008-store-billing-and-release|RES-008]]，商品拉取与恢复触发见 [[PAT-160-mobile-iap-product-fetch-background-task-boundary|PAT-160]]。

## 2026-12-08 · ThirdPay 已结束验单，权益流水仍为空

先核对原单的 `PAID` 响应与业务发货流水。服务端可按成功验单次数推进为 `DELIVERED`，该状态本身不足以证明玩家已收到权益。当前 ThirdPay 客户端此时给出 `CanDeliver=false`。两端的补发口径和人工核查路径见 [[RES-014-thirdpay-server-order-lifecycle|ThirdPay 服务端契约]]。

## 2026-12-08 · 怎样判定漏单，怎样验证恢复

先查平台文档，确定这一状态的原单是否仍可查询、何时需要确认，再回到 Nova 源码看平台回调、恢复查询、游戏服验单和业务发货分别落在哪一步。Google Play 从 `PURCHASED` 开始计算通常三天的确认期限，非消耗品可用 `acknowledgePurchase`，消耗品成功消费也满足确认要求；恢复连接后可用 `queryPurchasesAsync` 异步发现购买。Apple StoreKit 要在持久记录并交付后结束交易（finish），未结束的交易仍可再处理。某条即时回调中断时，先核查平台恢复路径，再用同一原单的商店记录、服务端验单和权益流水判断是否真有漏发。只有静态代码推演时，将结论保留为待验证，拿到原单证据后再提交缺陷。[Google Play 购买生命周期](https://developer.android.com/google/play/billing/integrate) · [Apple 结束交易](https://developer.apple.com/documentation/storekit/finishing-a-transaction)

## 2026-12-14 · ThirdPay 同一 client_order_id 多笔并存时，客户端按首行收敛（代码已核实，服务端排序待确认）

- 本地待发存档以 client_order_id 为唯一键（`ThirdPayOrderRecord` 不存 pay_order_id）；验单上送 client_order_id 列表，`ThirdPayOrderValidationService.FindResponse` 顺序取响应中第一个同 id 行，**不优先选 Paid**；补单 `MergeRecoverableOrders`、Android 购前 `SelectOrdersForProduct` 同样用 HashSet 按 client_order_id 去重，同 id 多行只留第一。
- **单轮不会重复发货**：一个本地槽位至多产出一个结果；Paid 发货后即删本地单，Delivered/失败/NotFound 终态也删；成功事件 `IAPResult.OrderId` 取服务端 server_order_id（pay_order_id，空才回退 client_order_id），但业务发奖幂等仍由项目侧记账保证（ThirdPayStore.md：重复发奖幂等须在目标环境联调）。
- **理论弱点是漏发/卡单，不是重发或资损**：绕过前置预检重放造成同 id 一空一真付时，若验单响应空单行排在前，客户端按非付终态删单且不发货，真付那笔被忽略。query_pending_order 只查「支付成功未验」订单，恢复窗内（AndroidOrderRecoveryWindowMinutes，按 tableId+receiptParam 的 OrderRecoveryCreateTimes）大概率把真付单捞回补发；窗口外才落客诉人工补单。
- 待网页支付服务端确认（2026-12-14 已问）：验单对同一 client_order_id 多笔是多行返回还是一行、有无排序；若服务端只回/优先回成功行，此弱点不可达，直接关闭。服务端事实见 [[RES-014-thirdpay-server-order-lifecycle|RES-014]]。

**Google 真机回归的中断点。** 用许可测试账号购买一次性商品。确认商店交易已成功，且 Unity IAP 已将这笔交易交给 `OnPurchasePending`；在游戏服的 `VerifyGoogleIap` 请求发出之前断网并结束 App 进程。保留原单标识，恢复联网并重启后，对照该单是否重新进入验单、商店确认和发货流程，以及权益是否只增加一次。若在购买回调之前就中断，仅凭回调缺失无法证明已经扣款或订单未成立。若验单已经发出，则要核实服务端是否收到，不能将该次样本计为「已购未验」。回调入口和验单发送分别可在 `com.solotopia.nova.framework.sdk.iap.mobile` 包内的 `Nova/Scripts/Runtime/Services/Purchase/MobilePurchaseService.cs`、`Nova/Scripts/Runtime/Services/Net/MobileIapNetService.cs` 核对。[定位已安装的支付包](../../../Docs/Runtime/Modules/SDK/INDEX.md#sdk--kit-包文档发现)
