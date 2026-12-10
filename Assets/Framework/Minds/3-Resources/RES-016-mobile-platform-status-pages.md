---
id: RES-016
title: Apple 与 Google 移动平台官方服务状态页
summary: 线上支付、推送、登录、广告异常先核实平台侧事故，再查客户端与服务端
category: external
status: active
type: resource
date: 2026-12-09
source: 陶冶 2026-12-09 指定，各页为厂商官方状态页
author: Nova team
aliases: [Apple System Status, Google Play Status, Firebase Status, 平台故障排查, 系统状态页]
tags: [resource, sdk, iap, push, firebase, platform, troubleshooting]
keywords: [Apple Developer System Status, Google Play Status Dashboard, Firebase Status, APNs, FCM, Play Billing, App Store Connect, Sign in with Apple, 平台事故, 状态页]
related:
  - "[[RES-008-store-billing-and-release|RES-008]]"
  - "[[PAT-171-payment-fulfillment-reconciliation|PAT-171]]"
---

# RES-016 · Apple 与 Google 移动平台官方服务状态页

## 排查顺序：先排除平台侧事故

苹果或安卓项目出现线上异常时（支付/内购、推送通知、登录、配置拉取、广告变现等），**先打开对应平台官方状态页核实是否平台侧服务事故，再查客户端与服务端链路**。状态页对应服务标黄或标红时，按平台事故定性：同步业务方等待恢复、记录影响面，不在客户端做猜测性改动；平台显示正常后，再按各自排障手册深入。

## Apple

| 状态页 | 覆盖范围 |
|---|---|
| https://developer.apple.com/system-status/ | 开发者系统：App Store Connect、APNs 推送、Sign in with Apple、StoreKit/收据验证等 |
| https://www.apple.com/support/systemstatus/ | 消费者侧服务：App Store、Apple ID、iCloud 等 |

典型场景：iOS 内购拉不到商品/下单失败/验单超时、推送整体收不到、Sign in with Apple 失败。

## Google

| 状态页 | 覆盖范围 |
|---|---|
| https://status.play.google.com/ | Google Play 开发者服务：Play Billing 购买、订阅与 IAP API、Play Integrity、Voided Purchases API、Publishing API |
| https://status.firebase.google.com/ | Firebase：FCM 推送、Authentication、Remote Config、Hosting 等 |
| https://status.cloud.google.com/ | Google Cloud：Firestore、Cloud Functions、Cloud Storage（Firebase 底层依赖事故在此公布） |
| https://ads.google.com/status | Google Ads / AdMob / Analytics：广告变现与投放、Google Analytics（含 Firebase Analytics 数据）事故 |

典型场景：安卓内购/订阅异常先查 Play 状态页；推送、Auth、Remote Config 异常查 Firebase 状态页；广告填充或收益数据异常查 Ads 状态页。

## 使用注意

- 状态页只反映平台侧整体可用性；个别账号、个别订单问题即使页面全绿仍可能存在，需结合订单明细排查。
- 状态页有时效性，事故期间刷新看官方更新时间与影响范围；恢复后对受影响时段的订单按 [[PAT-171-payment-fulfillment-reconciliation|PAT-171]] 与支付排障手册做补单对账。
- 2026-12-09 实测 Apple 开发者状态页 HTTP 200；Google 状态页为官方页（Play 页提供 atom feed，Firebase 官方支持页指向该 dashboard），部分网络环境直连 google.com 域名可能被拦截，本地浏览器打开即可。

## 框架文档对应

- 支付排障第一步与三家 Store 对账：`com.solotopia.nova.framework.sdk.iap` 包内 `Nova/Doc/PaymentTroubleshooting.md`。
- 商店交易确认、沙盒与上架：[[RES-008-store-billing-and-release|RES-008]]。
