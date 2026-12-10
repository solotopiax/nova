---
id: RES-021
title: 排行榜 GameRank 的服务端处理边界
summary: 固定加密 IV、限流语义与 channel 不消费的服务端约定
category: network
status: active
type: resource
date: 2026-12-10
source: 中台服务器团队（Kite）2026-12-10 私聊确认与 GameRank 协议
author: Nova team
aliases:
  - RES-021-gamerank-server-boundaries
  - 排行榜服务端边界
  - GameRank 服务端约定
keywords: [GameRank, AppAesIV, 固定 IV, Encoding-Aes, 限流, 1600, Retry-After, channel, 渠道榜, 排行榜]
tags: [resource, nova, network, gamerank, rank, encrypt, ratelimit]
related:
  - "[[RES-018-server-client-api-collaboration|RES-018]]"
  - "[[RES-013-gamesave-server-boundaries|RES-013]]"
  - "[[ADR-078-privacy-aes-and-app-aes-separation|ADR-078]]"
---

# RES-021：排行榜 GameRank 的服务端处理边界

GameRank 是无状态网络 Kit：客户端按后台配置的榜单、期次与主体类型读写成绩，服务端负责计分、排名与限流。本文记录 2026-12-10 与中台服务器确认的加密 IV 粒度、限流返回语义和 channel 字段处理边界，作为客户端实现与验收的依据。

## 来源与可信度

中台服务器团队（Kite）于 2026-12-10 逐条确认以下三点（私聊留痕）。客户端依据见 `com.solotopia.nova.framework.kit.network.gamerank` 包内的 `Nova/Docs/INDEX.md` 与 `Nova/Protos/pb_net_rank.proto`。[定位已安装的 Kit](../../Docs/Runtime/Modules/SDK/INDEX.md#sdk--kit-包文档发现)

## 服务端事实

### 固定 IV：每个 App 一套，管理后台生成

- 排行榜请求加密使用应用配置中的固定 `AppAesIV`：**每个 App 一套固定值，在管理后台生成**，既不是每次请求随机生成，也不是全公司全局一套。
- 公共 Network 用该值加密请求、解密响应，并把 16 字节 UTF-8 值以 Base64 编码写入请求头 `Encoding-Aes`。
- 该 IV 与 `AppAesKey` 同属服务端协议约定的应用配置，分域规则见 [[ADR-078-privacy-aes-and-app-aes-separation|ADR-078]]（不与隐私本地数据默认 AES 混用）。

### 限流：HTTP 200 + 业务码 1600，不是 429

- 排行榜接口触发限流时，服务端返回 **HTTP 200**，在响应体内给**业务错误码 `1600`**，不使用 HTTP `429`。
- 调用方从 `NetResponse<T>.ErrorCode` 读取业务码判断限流；重试由业务侧自行用固定间隔或指数退避，**不需要、也不应读取 `Retry-After` 头**。

### channel：保留协议字段，服务端不消费

- 公共 Network 仍按 Nova 配置在请求头填写 `channel`，Protobuf 中也保留该字段定义，但排行榜服务端处理请求时**不使用 channel**，**不按渠道分榜或过滤**。
- 榜单维度只由后台配置的榜单、期次和主体类型（玩家榜 / 公会榜）决定。
- 抖音（`5`）、支付宝（`6`）是 Nova 的渠道编号，当前排行榜服务端枚举未定义这两个值。

## 客户端启示

- 加密侧不要为每次请求生成随机 IV，也不要在多 App 间复用同一套协议密钥；以管理后台按 App 下发的 `AppAesKey/AppAesIV` 为准。
- 限流判断必须看业务码 `1600`，不能只看 HTTP 状态码；不要依赖 `Retry-After`。
- 不要期望传不同 `channel` 得到分渠道榜单；需要分榜应在后台榜单/期次配置上解决。
- 新增网络 Kit 的协议协作、号段分配与字段追加规则见 [[RES-018-server-client-api-collaboration|RES-018]]。

## 关联

- 新增前后端接口（新网络 Kit）的协作约定：[[RES-018-server-client-api-collaboration|RES-018]]
- 隐私 AES 与应用协议 AES 分域：[[ADR-078-privacy-aes-and-app-aes-separation|ADR-078]]
- 同类「服务端处理边界」资源：[[RES-013-gamesave-server-boundaries|RES-013]]
