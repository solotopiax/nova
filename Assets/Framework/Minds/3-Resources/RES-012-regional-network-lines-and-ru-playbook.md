---
id: RES-012
title: 分地区网络线路与俄罗斯区域落地方案
summary: 分地区双线路、俄区专用域名落地与框架待补能力
category: network
status: active
type: resource
date: 2026-12-08
source: 项目网络优化复盘、云端及客户端团队 2026-12-08 确认与 Nova 网络源码
author: Nova team
aliases:
  - RES-012-regional-network-lines-and-ru-playbook
  - 俄区网络方案
  - 双线路主备
  - 华为云腾讯云EO
keywords: [Cloudflare, AWS CloudFront, 华为云, 腾讯云 EdgeOne, anycast, 俄罗斯, 主备域名, country, 499, UnityWebRequest]
tags: [resource, nova, network, cdn, region, fallback, russia]
related:
  - "[[ADR-083-uwr-primary-fallback-network|ADR-083]]"
  - "[[PAT-134-intermittent-network-fail-diagnosis|PAT-134]]"
  - "[[ADR-080-asset-package-sticky-fallback-routing|ADR-080]]"
  - "[[RES-004-login-third-party-bind-server-contract|RES-004]]"
  - "[[MOC-Network]]"
---

# RES-012：分地区网络线路与俄罗斯区域落地方案

公司游戏全部走 HTTP 短连接，没有 WebSocket 长连接业务。线上按玩家所在地区使用两套不同的主备线路，域名写死在客户端、由客户端按服务端返回的国家自行选套并执行主备切换。本文记录中台服务端 2026-12-08 确认的现行线路模型、项目七轮网络优化的过程结论，以及 Nova 框架当前的能力缺口。

## 来源与可信度

云端服务器团队于 2026-12-08 说明了线路选择和地区判定，并提供七轮优化的项目复盘及 TGA、CDN 监控数据。客户端团队同日确认了第三方 SDK 在俄区的可达性。线上指标取自复盘和团队反馈，未独立重新采样。框架机制部分对照 Nova develop 源码核实：主备执行机制见 [[ADR-083-uwr-primary-fallback-network|ADR-083]]，域名行接口 `INetworkHostKeyRow` 包含 `Name`、`Value` 和 `FallbackValue`，登录响应 `PbNetLoginResp.country`（field 5）已存在。

## 当前线路模型

| 地区 | 主线路 | 备用线路 |
|---|---|---|
| 非俄罗斯 | Cloudflare | AWS CloudFront |
| 俄罗斯 | 华为云 CDN | 腾讯云 EdgeOne |

- 域名在客户端本地内置，不做服务端下发。
- 服务端按玩家请求的源 IP 解析国家/地区（ISO 3166-1 alpha-2），并返回给项目客户端，项目据此选择域名组，组内主备切换也由客户端执行。Nova 登录协议提供了 `PbNetLoginResp.country`；但首个可用的国家信息并非来自登录响应——冷启动时客户端先请求一个「获取配置」引导接口拿到国家，再据此选域名组（2026-12-08 与服务端确认，见下文「冷启动选线」）。
- 服务端不做测速、不做就近调度；就近接入依赖各家 CDN 自身的 anycast 选边缘节点。
- 截至 2026-12-08，俄罗斯地区登录成功率约 99%，已与欧美地区持平。

## 七轮优化的过程结论

1. **第一轮：单纯加大超时。** 各链路请求超时上调，协议超时最大放到 60 秒。TGA 数据显示整体失败率基本没变化。结论：弱网/线路问题上，加大超时不是有效手段。
2. **第二轮：加备用域名、主备互换。** 增加 AWS CloudFront 备用线路，并尝试把主域名调成 CloudFront、备用调成 Cloudflare。失败率没有大幅下降，主备互换后甚至有升高。
3. **第三轮（关键拐点）：废弃 BestHTTP + DoH，统一 UnityWebRequest + 系统 DNS，热更链路上主备域名切换。** 网络失败占比从 7.37% 降到灰度阶段的 2.04%，全量切换后为 0.68%（约 0.7%）；安卓登录失败率从 4%–9% 区间降到 2% 以下，iOS 登录失败率峰值从 18% 降到多数时段约 4%。Nova 侧的对应决策是 [[ADR-083-uwr-primary-fallback-network|ADR-083]]。
4. **第四轮（俄罗斯专项）：** 俄区失败集中在 CDN 资源下载 timeout，以及全量同步存档接口（上行约 16K）在 Cloudflare 侧产生大量 499。措施：俄区分档上调超时、压缩 guide 等资源文件、降低全量存档频率（以增量同步为主，仅玩家上下线和关键节点做一次全量）。CF 侧 499 下降约 50%。
5. **第五轮：俄罗斯专用域名，先走华为云 CDN。** 灰度 50% 时热更失败率下降约 10%，登录成功率上升约 5%。复盘未注明这两项为相对变化还是百分点。
6. **第六轮：俄罗斯动态 API 也全切华为云。** 根因是 Cloudflare 在俄罗斯地区网络包较大时会出现截断，导致失败率偏高；切换后还联合华为云专门调优了俄罗斯到美国源站的中间链路（调优前华为后台 5xx 偏高但表现仍优于 CF，调优后观测窗口内 API 的 2xx 占比为 99.98%）。
7. **第七轮：俄罗斯备用域名从 Cloudflare 改为腾讯云 EdgeOne。** 备用线路动态 API 的 HTTP 200 占比为 99.99%，动态和静态合计接近 100%，业务侧打点对比三个版本（无俄区专用域名 / 华为云主 / 华为云主+EO 备）验证备用线路确实有效。

## 对 Nova 的落点

Cloudflare 的公开说明将俄区部分大响应中断归因于当地运营商限流，描述的是下载方向。项目也观察到上行存档超时，两种观测应分开解释。[Cloudflare 对俄区流量受限的说明](https://blog.cloudflare.com/russian-internet-users-are-unable-to-access-the-open-internet/)

**已具备。** UWR + 共享主备执行机制（[[ADR-083-uwr-primary-fallback-network|ADR-083]]）：业务请求按 HostKey 的 `Value`/`FallbackValue` 走主备，App 版本检查、Asset 热更各自有主备语义；请求体首次发送前冻结、全链重放；进程内最近成功域名优先。双线路的容灾执行层已经齐备。

**框架缺口（2026-12-08 对照 develop 自查）。**

1. 域名行只有主、备两个槽位，没有「按地区分组的域名组」模型，无法在同一份配置里表达非俄 CF/AWS 与俄区华为云/EO 两套候选。
2. `PbNetLoginResp.country` 字段协议已就位，但在域名解析及主备执行链中未发现用国家选择线路组的接线。[域名行接口](../../Scripts/Runtime/Modules/Network/Managers/NetworkManager/Definitions/INetworkHostKeyRow.cs) · [候选计划实现](../../Scripts/Runtime/Core/HttpFallback/HttpFallbackPlanner.cs)
3. App 版本检查和 Asset 热更发生在登录之前，首请求拿不到 `country`。发行项目的实际做法已确认（2026-12-08）：冷启动先走默认 CF 主 / AWS 备请求「获取配置」引导接口，用返回的国家再选正式域名组。框架尚缺「默认引导第一跳 + 按国家选组」的接线，需在不打断现有 UWR 主备的前提下设计。

**已明确不用框架做的事。**

- 超时维持客户端现有静态配置，不做按国家动态门控；服务端明确建议先保留客户端自己的配置，业务侧确有需要再单独调整。
- 存档 body 压缩由业务项目自行实现，框架网络层不统一加 gzip；降低全量存档频率同样属于业务侧的存档节奏。
- AF、Firebase、TGA、MAX、Google Play 等第三方 SDK 使用各自的域名，不在框架主备链范围内；线上俄罗斯地区这些域名基本可达，未配置替代域名或代理，按现状接受降级，不额外兜底。

## 冷启动选线（2026-12-08 确认）

- 客户端冷启动**先请求一个「获取配置」引导接口拿到国家信息，拿到之后才选择域名组**；不是客户端本地做 IP 地理判定，也不是靠首个响应重定向。
- 这第一跳走哪套域名由业务侧决定；N 组的实际落地是**默认 Cloudflare 主 / AWS CloudFront 备兜底**。该引导接口包体小，不存在俄区大包被 CF 截断的问题，CF/AWS 在俄区完成这一跳也够用；拿到 `RU` 后即切到华为云主 / 腾讯云 EO 备，其他地区维持 CF/AWS。
- 复用到 Nova 的模型：本地内置两组线路 + 一个全球可达的配置引导接口（默认 CF/AWS 第一跳）+ 按返回国家选组。客户端框架的 Config 模块在配置网络就绪后刷新，可评估能否直接承担这一引导跳。**属框架代码改动，落地前先按框架代码评审流程报批，未批准不动代码。**

## 待确认

- 两条线路都不通时是否还有第三兜底（引导/公告/IP 直连），以及主备域名在接口、鉴权、数据与 TLS 证书上如何保证等价——低优先，下次顺带向服务端确认。

## 关联

- 客户端主备机制：[[ADR-083-uwr-primary-fallback-network|ADR-083]]
- 热更文件级主备：[[ADR-080-asset-package-sticky-fallback-routing|ADR-080]]
- 登录响应与服务端契约：[[RES-004-login-third-party-bind-server-contract|RES-004]]
- 云存档服务端边界：[[RES-013-gamesave-server-boundaries|RES-013]]
- 网络模块图谱：[[MOC-Network]]

## 2026-12-08 · 选线与版本检查的先后顺序

服务端同事确认，发行项目先完成上文的独立配置请求，用返回的国家选定本地线路组，**然后才发起 App 版本检查和 Asset 热更新**。引导请求走默认主备即可，响应只需给出国家，客户端已内置两组域名。这也解释了为什么俄区首跳仍可走 Cloudflare，而随后的资源下载走华为云。

**框架复用仍待确认。** 现有 Config 可在本地配置加载后异步刷新应用配置，但启动刷新要等 Network 建好 HostKey 和 NetCmd 路由。标准示例在预加载阶段加载网络表后才等待该刷新。当前没有证据表明 `AppCustomConfig` 就是发行项目的引导接口，或它会在版本检查前完成选线。若复用，需要确认默认路由何时可用、响应是否按本次请求返回国家，以及 App 和 Asset 是否都在选线后才启动。[[ADR-075-config-startup-remote-refresh-after-network-ready|Config 启动刷新决策]] · [启动刷新实现](../../Scripts/Runtime/Modules/Config/Managers/Implements/ConfigManager.cs)
