---
id: RES-014
title: ThirdPay 网页支付服务端业务契约
summary: 下单取价、渠道通知、验单发货窗口与客诉补单
category: external
status: active
type: resource
date: 2026-12-08
source: 网页支付服务端团队 2026-12-07 至 08 确认及 ThirdPay 客户端协议与实现
author: Nova team
aliases: [网页支付服务端状态机, ThirdPay 实收金额与补单]
tags: [resource, sdk, iap, thirdpay]
keywords: [ThirdPay, notify, request.id, local_price, PAID, DELIVERED, query_pending_order, CanDeliver, 对账]
related:
  - "[[PAT-167-thirdpay-payment-terminal-and-validation-tracking|PAT-167]]"
  - "[[PAT-171-payment-fulfillment-reconciliation|PAT-171]]"
---

# RES-014 · ThirdPay 网页支付服务端业务契约

## 显示价与实收价

支付页的 `local_price` 和 `local_currency` 用于展示。向渠道下单时，服务端按应用（`app_id`）、国家和商品重新取价。改变页面展示值不会改变扣款。提前打开页面也不会锁价，若后台随后改价，按下单时的新价放行，没有旧价保护或再次确认价格的步骤。

## 从渠道收款到客户端发货

| 环节 | 服务端确认的行为 | 对客户端或客服的含义 |
|---|---|---|
| 渠道通知 | 按渠道规范验签，用渠道报文的 `request.id` 去重。收到有效的成功通知后置为 `PAID`。对接团队确认现有渠道没有成功、失败通知乱序覆盖的情形。 | 支付页的返回只说明页面结果，发货资格取自逐单验单。[[PAT-167-thirdpay-payment-terminal-and-validation-tracking|支付页打点]] |
| 客户端验单 | 已成功的订单按验单窗口返回状态。仍处于下单成功或支付失败状态时，服务端向渠道实时反查。后台没有定时扫单任务。 | 玩家上线后按当前 UID 查询待验订单，再逐单确认。本地保存的在途原单也应按原订单号核对。 |
| 成功单重验 | 服务端配置的窗口为 N 次时，前 N 次成功验单返回 `PAID`，第 N+1 次返回 `DELIVERED`。推进状态无需客户端另发发货确认。 | 首次收到 `PAID` 即可按原单发货。重复收到时，业务持久账本只允许一次权益变更。服务端计数不能证明道具已到账。 |

**已核实的两端差异。** 服务端对接材料认为，收到 `DELIVERED` 时仍应核对账本，未发过的原单可补发。当前 Nova 的 `ThirdPayOrderResolution.FromStatus` 对 `Paid` 给出 `CanDeliver=true`，对 `Delivered` 给出成功且 `CanDeliver=false`。因此后一状态没有客户端自动补发资格。遇到权益缺失时凭原单查支付和业务发货流水，交由人工核实。两端对自动补发的预期仍待对齐。[[PAT-171-payment-fulfillment-reconciliation|原单及持久发货账本]]

## 资金核对与漏单

财务按我方状态为支付成功或通知成功的订单金额汇总。当前没有按渠道账单周期性逐笔核差的流程。渠道已扣款而本方未记成功时，客诉是发现漏单的入口，核实后人工补单并履约。此类漏单按补发处理，不走退款。ThirdPay 的订单留存期限尚未单独确认。

## 退款与拒付

退款按发起方分两条路径。玩家在渠道后台或银行侧发起的，由渠道完成退款后再经异步通知（notify）告知服务端，订单从已支付改为退款。运营主动发起的，需服务端调用渠道退款接口；该接口于 2026-12-08 当周接入，接入后可在运营后台直接发起退款。线上存在各类拒付（chargeback）订单，当前走人工审核，没有自动风控或自动拦单。退款或拒付成立后，已发放的虚拟道具与货币均不追回。`third_pay` 协议没有退款端点，退款是纯服务端与渠道侧链路，客户端不参与。

**来源与适用范围。** 渠道、安全校验、定价、资金统计与人工补单来自网页支付服务端团队在 2026-12-07 至 08 的确认，仅适用于该网页支付服务。客户端依据为 `com.solotopia.nova.framework.sdk.iap.thirdpay` 包内的 `Nova/Protos/pb_net_third_pay.proto` 和 `Nova/Scripts/Runtime/Data/ThirdPayOrderStatus.cs`。未以真实交易复测服务端。[定位已安装的支付包](../../Docs/Runtime/Modules/SDK/INDEX.md#sdk--kit-包文档发现)

**2026-12-08 退款状态核对。** 服务端同事确认，上文运营主动退款接口在当日尚未接入，「当周」是预计接入时间；运营后台实际可用日期待上线记录确认。玩家退款、运营退款或经人工审核成立的拒付，最终均将原订单从已支付改为退款。发起申请时尚不能据此认定退款完成。
