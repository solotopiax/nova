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

广告接入团队确认，该批线上项目只启用 MAX。MAX 内部可接入多家广告网络。Nova 还支持启用 MAX 和 AdMob 后，通过 `EnableBidding` 在已就绪渠道中选加载报价最高的一条展示；线上项目未开启这种跨渠道比价。

## 如何核对 MAX 竞价网络

客户端适配器以已安装的 `com.solotopia.nova.framework.sdk.max` 的 `package.json` 和实际解析结果为准。后台按应用、平台和广告单元分别核对启用状态与收入。`AdChannelType.IronSource` 是 Nova 独立渠道的历史枚举占位，不能用来判断 MAX 内部是否接入 ironSource Ads。

[Unity 停服公告](https://unity.com/products/ironsource-ads-sunset)确认 iSX 和 ironSource Ads SDK 于 2026 年 12 月 31 日停止投放。Nova MAX 包已移除双端 ironSource 适配器并保留 Unity Ads。若线上仍有 ironSource Bidding 收入，应在发版前验证 Unity Ads 已参与竞价，发版后按版本观察填充率、eCPM 和总收入。包内操作见 `Nova/Doc/MaxAdPlugin.md` 的「广告网络迁移」。[定位已安装的 MAX 包](../../Docs/Runtime/Modules/SDK/INDEX.md#sdk--kit-包文档发现)

## 同一展示机会为什么配置多个 Ad Unit

同一个逻辑版位为各档配置不同的 MAX Ad Unit，并在各 bidder 侧准备对应广告单元。底价设在 MAX Ad Unit 层，对参与该单元竞价的所有 bidder 生效。High、Mid、Low 依次降低门槛，提高高报价优先成交的机会；Default 不设底价，争取填充。方案材料记载的 **ARPU 提升约 10%** 来自 AppLovin 提供的案例，未给出本项目独立对照实验。

| 来源 | 请求顺序 | 取舍 |
|---|---|---|
| AppLovin 向接入团队提供的方案 | High → Mid → Default 串行尝试。整组无填充时只对 Default 按 2、4、8、16、32 秒退避重试。 | 先尝试高档，再逐步放宽底价。 |
| 项目采用的方案 | High → Mid → Low 组内串行，同时请求独立的无底价 Default 组。展示时取已就绪单元中报价最高者。 | 紧急展示可以使用已就绪的 Default，减少逐档等待造成的超时。 |

项目方案要求对所有相关 Ad Unit 关闭 MAX 自带的连续预载（B2B）和自动重试，避免 SDK 与业务调度同时请求。原厂方案使用初始化参数 `disable_b2b_ad_unit_ids` 指定全部相关 ID，单元级 `disable_auto_retries` 控制重试。接入后用 MAX 日志核对两个开关实际生效，并按应用、Ad Unit 观察插屏（INTER）和激励视频（RV）的全局填充率。该方案的监控目标为 **至少 30%**。

## 配置如何下发，弱网时播哪条

广告接入团队于 2026-12-08 确认下发服务已上线。业务客户端请求 `POST /api/v1/ad/config`，传入 `app_key`、`platform`、`placement_key`、`app_version`。服务端匹配应用、平台、版位和版本范围，返回按加载顺序排列的 `units`，各项含 `max_ad_unit_id`、`tier`、`sort_order`。结果用 Redis 缓存，后台保存配置后使对应版位缓存失效。弱网取不到配置时，使用客户端内置的 Default 单元。

**证据与适用范围。** 后台发布状态和项目策略来自广告接入团队。各档底价、串行方案和监控指标来自该团队提供的 AppLovin 方案。Nova 的 `com.solotopia.nova.framework.sdk.ad` 包内 `Nova/Doc/AdPlugin.md`、`Nova/Doc/AdChannelPluginBase.md` 可核对就绪报价、组间并行和组内串行。当前广告包中未核实上述下发接口的通用调用、业务内置 Default 的配置位置或两个原厂参数的自动设置。展示后的实际收入及奖励回调见 [[PAT-148-ad-revenue-track-callback-boundary|PAT-148]]。

## 2026-12-25 代码复核补记

Solar `develop@384aa17b4` 的 `MAXManager` 已在初始化前从本地 `AdRequestInfo` 汇总广告位 ID，并设置 `disable_b2b_ad_unit_ids`；自动重试使用 `disable_auto_retry_ad_formats=LEADER,MREC,INTER,REWARDED`。当前本地 Nova 广告包、Solar/Water/Girl 客户端，以及 `tiny_game_admin`、`tiny-game-api-web_recharge`、`tools-admin`、`solo-api-game`、`solo-payment-v3` 的测试/现网分支，均未检索到 `POST /api/v1/ad/config` 的客户端调用或服务端路由。动态下发服务归属、初始化后新增 Ad Unit 是否能补 B2B 名单、format 级与单元级重试参数口径、弱网 Default 配置位置已在框架群向嬴政确认；回复前不把该接口视为已在上述仓库或 Nova 通用包落地。[定位已安装的广告包](../../Docs/Runtime/Modules/SDK/INDEX.md#sdk--kit-包文档发现)

## 2026-12-14 · 新接广告网络的分工与放行口径

- MAX 后台开通网络、建 ad unit/placement、报表/API 凭证与底价配置由**广告运营**操作；客户端负责添加 Android/iOS 双平台 adapter 版本、处理 EDM4U/CocoaPods 依赖与通过 Mediation Debugger 验证。
- 没有特别高发的“最坑一步”：adapter 与 MAX core 版本不兼容、依赖冲突、iOS 双 target、SKAdNetwork 漏配等通常在编译导出阶段就暴露，“编译通过才发布”本身就是卡口。客户端放行标准可定为：双平台编译导出通过 + Mediation Debugger 能拉到该网络。
