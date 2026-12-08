---
id: RES-015
title: 广告聚合与 MAX 多档广告单元配置下发
summary: 同一版位如何分档竞价、兼顾填充并在线下发顺序
category: external
status: active
type: resource
date: 2026-12-08
source: 广告接入团队 2026-12-07 至 08 确认、AppLovin 方案转述及 Nova 广告包
author: Nova team
aliases: [MAX 多广告位提升 eCPM, 广告配置下发, 阶梯底价]
tags: [resource, sdk, ad, max, mediation]
keywords: [AppLovin MAX, AdMob, EnableBidding, Ad Unit, floor, Default, eCPM, ARPU, 填充率, Redis]
related:
  - "[[PAT-148-ad-revenue-track-callback-boundary|PAT-148]]"
---

# RES-015 · 广告聚合与 MAX 多档广告单元配置下发

## 线上启用哪一层竞价

广告接入团队确认，该批线上项目只启用 MAX。MAX 内部可接入多家广告网络。Nova 还支持启用 MAX 和 AdMob 后，通过 `EnableBidding` 在已就绪渠道中选加载报价最高的一条展示；线上项目未开启这种跨渠道比价。`AdChannelType.IronSource` 是枚举占位，当前没有对应的适配包。开发仓的 `Assets/MaxSdk` 中没有各变现网络的 mediated adapter；具体网络名单需核对业务工程与 MAX 后台。

## 同一展示机会为什么配置多个 Ad Unit

同一个逻辑版位为各档配置不同的 MAX Ad Unit，并在各 bidder 侧准备对应广告单元。底价设在 MAX Ad Unit 层，对参与该单元竞价的所有 bidder 生效。High、Mid、Low 依次降低门槛，提高高报价优先成交的机会；Default 不设底价，争取填充。方案材料记载的 **ARPU 提升约 10%** 来自 AppLovin 提供的案例，未给出本项目独立对照实验。

| 来源 | 请求顺序 | 取舍 |
|---|---|---|
| AppLovin 向接入团队提供的方案 | High → Mid → Default 串行尝试。整组无填充时只对 Default 按 2、4、8、16、32 秒退避重试。 | 先尝试高档，再逐步放宽底价。 |
| 项目采用的方案 | High → Mid → Low 组内串行，同时请求独立的无底价 Default 组。展示时取已就绪单元中报价最高者。 | 紧急展示可以使用已就绪的 Default，减少逐档等待造成的超时。 |

项目方案要求对所有相关 Ad Unit 关闭 MAX 自带的连续预载（B2B）和自动重试，避免 SDK 与业务调度同时请求。原厂方案使用初始化参数 `disable_b2b_ad_unit_ids` 指定全部相关 ID，单元级 `disable_auto_retries` 控制重试。接入后用 MAX 日志核对两个开关实际生效，并按应用、Ad Unit 观察插屏（INTER）和激励视频（RV）的全局填充率。该方案的监控目标为 **至少 30%**。

## 配置如何下发，弱网时播哪条

广告接入团队于 2026-12-08 确认下发服务已上线。业务客户端请求 `POST /api/v1/ad/config`，传入 `app_key`、`platform`、`placement_key`、`app_version`。服务端匹配应用、平台、版位和版本范围，返回按加载顺序排列的 `units`，各项含 `max_ad_unit_id`、`tier`、`sort_order`。结果用 Redis 缓存，后台保存配置后使对应版位缓存失效。弱网取不到配置时，使用客户端内置的 Default 单元。

**证据与适用范围。** 后台发布状态和项目策略来自广告接入团队。各档底价、串行方案和监控指标来自该团队提供的 AppLovin 方案。Nova 的 `com.solotopia.nova.framework.sdk.ad` 包内 `Nova/Doc/AdPlugin.md`、`Nova/Doc/AdChannelPluginBase.md` 可核对就绪报价、组间并行和组内串行。当前广告包中未核实上述下发接口的通用调用、业务内置 Default 的配置位置或两个原厂参数的自动设置。展示后的实际收入及奖励回调见 [[PAT-148-ad-revenue-track-callback-boundary|PAT-148]]。[定位已安装的广告包](../../Docs/Runtime/Modules/SDK/INDEX.md#sdk--kit-包文档发现)
