---
id: RES-022
title: 服务器时间口径与防改本地时间的责任边界
summary: 响应头 timestamp 权威可用，但活动时间裁决全在客户端业务侧、服务端不兜底
category: network
status: active
type: resource
date: 2026-12-10
source: 中台服务器团队（Kite）2026-12-10 框架前后端对接群确认
author: Nova team
aliases:
  - RES-022-server-time-and-local-clock-manipulation
  - 服务器时间口径
  - 防改本地时间
keywords: [timestamp, PbNetRespHeader, 服务器时间, 校时, 本地时间, 改时间, 活动配置, 强时效, NTP, ServerTime]
tags: [resource, nova, network, time, config, anti-cheat]
related:
  - "[[RES-020-appcustomconfig-remote-delivery|RES-020]]"
  - "[[RES-004-login-third-party-bind-server-contract|RES-004]]"
  - "[[ADR-075-config-startup-remote-refresh-after-network-ready|ADR-075]]"
---

# RES-022：服务器时间口径与防改本地时间的责任边界

强时效玩法（活动开始/结束、限时礼包、每日重置）以谁的钟为准、玩家改本机时间在哪一层被挡住，2026-12-10 与中台服务器确认完毕。结论一句话：**服务器只负责在每个响应里给出权威时间、并保证下发的活动配置里的时间口径以服务器钟为准；配置到手之后怎么比、怎么挡，全部是客户端业务侧的责任，服务端不做二次裁决兜底。**

## 来源与可信度

中台服务器团队（Kite）于 2026-12-10 15:39–15:42 在「框架层-前后端对接群」逐条确认（om_x100b7e913addc8b8b0990c3e063868c、om_x100b7e9130771888cf5d22b507fe097）。客户端协议依据：`PbNetRespHeader.timestamp`（int64 毫秒，注释"服务端时间戳，用于客户端校时与日志追踪"），每个业务响应都带；`PbNetReqHeader` 无任何客户端时间字段。

## 服务端事实

1. **timestamp 每个业务响应都回填**，取自服务端一套权威钟；客户端做"以服务器时间为准"时，直接用最近一个业务响应头上的 `timestamp` 即可，不需要专门为校时发一次请求。
2. **公司内游戏绝大部分逻辑在客户端处理，活动服务器只下发配置。** 时间上服务端只管一件事：**每条活动配置里的时间比较以服务器时间为准，其他时间服务器一概不参与。**
3. 因此不存在"服务端在未开始不能进 / 结束不能领 / 跨日防回跳等领奖点逐一强裁决"——实际形态是**客户端拿服务器时间去比对活动配置**：业务老实使用响应头 `timestamp`（而非本机钟）做开始/结束/跨日判断，玩家改本地时间就动不了这些活动。
4. 验单、配置、加密各层**不会专门校验客户端时间与服务器时间的偏差**；客户端钟偏得再离谱，也不会在这些点被服务端判异常拦截。

## 客户端启示与责任边界

- **防改本机时间的责任在客户端"是否正确使用服务器时间"**：框架给了 `PbNetRespHeader.timestamp` 这个权威基准，但框架不强制业务消费（当前 `NetworkManager.ServerTime` 只是被动槽位，需业务层注入 fetcher，框架内无消费方、不自动算偏移）。
- 业务若图省事直接用 `DateTime.Now` 比对活动配置，改本机钟就能钻；这类活动的时间判断必须走服务器时间基准。框架侧后续可考虑把响应头 timestamp 自动接入 ServerTime，降低业务漏用概率（属框架改动，需评审报批）。
- 服务端既然不兜底，QA 与接入评审应把"活动/礼包/重置类玩法是否使用服务器时间"列为必检项。
- 日志追踪同样可以复用该 timestamp 做端到端时间对齐。

## 关联

- GM 后台自定义配置的下发形态（活动配置的下发通道）：[[RES-020-appcustomconfig-remote-delivery|RES-020]]
- 登录态中间件与服务端统一行为边界：[[RES-004-login-third-party-bind-server-contract|RES-004]]
- 启动后网络就绪才拉远端配置：[[ADR-075-config-startup-remote-refresh-after-network-ready|ADR-075]]
