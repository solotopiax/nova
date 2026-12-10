---
id: RES-010
title: 太极 Taiji v2 服务端统一收入上报
summary: 广告和内购收入的上报分工、规则版本与流水排查
category: external
type: resource
status: active
date: 2026-12-08
source: 云端服务器团队 2026-12-04 说明与《Taiji v2 收入规则 2.5/3.0 约定》
author: Nova team
aliases: [太极收入规则, Taiji v2 统一收入上报]
keywords: [IAA, IAP, Firebase, AppsFlyer, TGA, S2S, ad_ilrd, pay_success, nova_price, 阈值, 金额精度, 打点流水, 跨链路去重, 运营自配事件]
tags: [resource, sdk, analytics, revenue]
related:
  - "[[RES-007-acquisition-and-analytics-platforms|RES-007]]"
  - "[[RES-008-store-billing-and-release|RES-008]]"
  - "[[MOC-SDK]]"
---

# RES-010 · 太极 Taiji v2 服务端统一收入上报

太极汇总广告变现（IAA）和应用内购买（IAP）两类收入。客户端在取得广告收益回调或内购成功时，把原始收入事实交给业务服务端。运营在管理后台的太极配置页设置「收入规则计划」，服务端按生效规则生成事件，通过服务端到服务端（S2S）的方式发往计划选定的平台，可选 Firebase、AppsFlyer 和 TGA（数数）。接入这条链路时，客户端只需提交一次收入事实。按云端服务器团队的说明，后续 Firebase 的收入事件主要由太极上报。

**来源与可信度。** 云端服务器团队于 2026-12-04 说明了上述分工，并提供《Taiji v2 收入规则 2.5/3.0 约定》。下述规则与流水语义来自服务端说明。Nova 仓可核对 IAA 请求的构造与广告示例配置，太极规则的服务端执行和第三方实际入库仍缺联调证据。

## 收入事件和单位

| 收入事实 | 太极事件 | 收入属性 |
|---|---|---|
| 广告产生收益 | `ad_ilrd` | `publisher_revenue` |
| 内购成功 | `pay_success` | `nova_price` |

同一条规则向三个平台发送相同的 `value`，单位也一致。金额以美元计，服务端按微美元定点整数保存和计算，1 美元等于 1,000,000 微美元，最多保留 6 位小数。按次数触发时，`value` 的单位为次，取整数。

IAA 计划可按广告类型筛选，包括 `rewarded`（激励视频）、`interstitial`（插屏）、`banner`（横幅）、`app_open`（开屏）和 `native`（原生）。这些名称是后台筛选值。客户端协议里的广告类型如何映射到筛选值，联调时需单独核对。

## 规则命中后会报几条，每条报多少

每个区间独立累计。`once` 计划触发后封存，`multiple` 计划可持续触发。以下以 `multiple` 计划的一个金额区间为例，阈值为 1 美元，本次计入后累计为 2.40 美元。

| 收入规则版本 | 触发和取值 | 本例的上报与余额 |
|---|---|---|
| 2.5 | 每凑满一份阈值，上报一条，每条 `value` 等于阈值。余数留到下次。 | 上报两条，每条 1 美元，区间剩余 0.40 美元。 |
| 3.0 | 达到阈值时上报一条，`value` 取清零前的累计值，然后将该区间清零。 | 上报一条，金额为 2.40 美元，区间归零。 |

计划可使用五个由服务端计算的指标。客户端无法通过自报数值改写这些指标。

| 指标 | 统计口径 |
|---|---|
| `login_days` | 登录天数。由服务端登录事件驱动，同一玩家同一 UTC 日计一次。 |
| `iaa_revenue_usd`、`iaa_ad_count` | 广告收入（美元）、广告次数。 |
| `iap_revenue_usd`、`iap_purchase_count` | 内购收入（美元）、购买次数。 |

## 收入接口成功后，平台后台仍查不到

1. **核对统计。** 收入接口成功表示服务端已记录该笔收入。先核对这笔收入对应的计划、区间、阈值和广告类型，判断它是否应产生打点。
2. **按 UID 查流水。** 测试环境可开启太极打点流水。请服务端在管理后台「游戏基础 → 太极 → 打点流水」按玩家 UID、目标平台、事件和状态查询。流水有保留时限，应一并提供发生时间。
3. **核对投递结果。** 太极先记录收入，再用有容量上限的队列异步投递。`queued` 表示已排队，`http_success` 表示 HTTP 请求成功，`sdk_accepted` 表示 SDK 已受理。是否最终入库，要在目标平台核对。同一笔收入还可能出现 `failed`（失败）、`skipped`（跳过）或 `dropped`（丢弃）。队列已满时丢弃的任务，以及进程退出时尚未发出的任务，都没有持久化补发机制。

## 客户端已有依据与待确认项

1. **收入协议。** Nova 广告包 `com.solotopia.nova.framework.sdk.ad` 已提供 `pb_net_iaa_report.proto`。发送端用 `PbNetIAAReportReq` 构造请求，`iaa.price_usd` 传美元金额，广告示例配置的命令名为 `AdRevenueReport`。IAP 包文档也将 `pay_success` 列为服务端事件。仍需服务端核对线上 IAA 接收协议与包内版本、字段映射是否一致，以及 IAP 收入从哪一步进入太极、使用哪些消息和字段。[按已安装的 SDK 包定位文档](../../Docs/Runtime/Modules/SDK/INDEX.md#sdk--kit-包文档发现)
2. **跨链路关系（2026-12-09 已确认）。** 太极 S2S 与客户端 Track 插件直报是两条独立链路：太极上报的是运营在管理后台自配的事件，客户端广告 ILRD、IAP 通用埋点走插件另一路。不存在同一笔收入双报后由平台按 transaction_id、订单号或 report_id 跨链路去重的机制，也没有「接太极即关客户端收入直报」的约定；取数各看各的，不混算、不相加。广告协议的 `report_id` 只用于本链路请求重试的按日幂等，不承担跨链路对齐。[客户端一次事件的多个接收方](../../Docs/Runtime/Modules/SDK/Plugins/Tracking/ITrackPlugin.md#一次事件的多个接收方)

平台侧如何验收事件，见 [[RES-007-acquisition-and-analytics-platforms|归因与分析平台]]。核对扣款、履约和商店确认，见 [[RES-008-store-billing-and-release|商店交易确认与上架验收]]。相关接入入口见 [[MOC-SDK|SDK 第三方接入图谱]]。

## 2026-12-08 · 两种规则在平台流水中如何读数

按服务端规则文档，2.5 金额事件发送该区间的美元阈值，保留 6 位小数；3.0 金额事件发送清零前的累计快照，沿用 4 位小数格式。金额事件的 `currency` 为 `USD`，次数事件的 `currency` 为 `count` 且值为整数。值和单位在规则命中时确定，异步投递时不会重新读取配置。同笔输入若在 2.5 的 `once` 计划中首次跨过数个阈值，会先生成当次全部整倍数事件，再封存计划。

## 2026-12-09 · 太极通道与客户端直报各看各的，不做跨链路去重

云端服务器团队确认，太极 S2S 与客户端 SDK 直报「是两码事，不是一个东西」：

1. 太极事件由运营在管理后台自行配置，属独立的运营数据通道；客户端经 AppsFlyer/Firebase 插件直报的广告 ILRD 与内购事件是另一条链路。
2. 不存在同一笔收入两路都报、由 Firebase/AppsFlyer 按 transaction_id、订单号或 report_id 自动跨链路去重的机制；接入太极也不要求关闭客户端的收入直报。
3. 核对数据按用途选通道：运营配置事件看太极后台，广告与内购看客户端插件对应的平台，AppsFlyer 内购付费另走游戏服 S2S（见 [[RES-007-acquisition-and-analytics-platforms|RES-007]]）；两路数字不混算、不相加。
4. IAA 上报协议的 report_id 仅保证同一上报请求重试的按日幂等，不是跨链路对齐键。
