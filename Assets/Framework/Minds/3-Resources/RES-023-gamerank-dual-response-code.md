---
id: RES-023
title: 排行榜 GameRank 的两套返回码与 solar/nova 协议兼容
summary: 标准 App 只取外层 PbNetBaseResponse.code；内层 error_code 属 solar(Tiny) 老应用兼容路径，Nova 不实现
category: network
status: active
type: resource
date: 2026-12-11
source: 中台服务器团队（Kite）2026-12-11 框架前后端对接群确认；雷丘提供《Rank 客户端接入与联调指南（app_id>=1000）》
author: Nova team
aliases:
  - RES-023-gamerank-dual-response-code
  - Rank 两套返回码
  - Tiny 内层 error_code
keywords: [GameRank, Rank, 返回码, error_code, PbNetBaseResponse, Tiny, app_id, solar, nova, 外层 code, 兼容, 协议]
tags: [resource, nova, network, gamerank, rank, error-code, compatibility]
related:
  - "[[RES-021-gamerank-server-boundaries|RES-021]]"
  - "[[RES-018-server-client-api-collaboration|RES-018]]"
  - "[[RES-013-gamesave-server-boundaries|RES-013]]"
---

# RES-023：排行榜 GameRank 的两套返回码与 solar/nova 协议兼容

同一个排行榜服务存在两种响应结构：部分 App 业务 PB 直出、读业务体内的 `error_code`；标准 App 包一层 `PbNetBaseResponse{code,message,data}`、读外层 `code`。2026-12-11 已向中台服务器确认两套结构并存的根因与 Nova 的唯一判法。

## 来源与可信度

中台服务器团队（Kite）2026-12-11 11:03/11:07 在「框架层-前后端对接群」逐条确认（om_x100b7e8230262884b4a609a4b749c46；对映射的确认 om_x100b7e82deacbca4cefb667638cf200）。标准 App 侧判法以 GameRank 作者（雷丘）转交的服务端《Rank 客户端接入与联调指南（app_id>=1000）》为准，框架 `Rank.cs` 实现与该指南一致。

## 根因：solar / nova 两套框架协议被服务端通用模块双兼容

- 公司游戏分 **solar**（老框架）与 **nova** 两套框架，两者协议格式略有不同；服务端通用模块**同时兼容了两套框架的协议处理**。
- 因此 Tiny 业务 PB 直出（读内层 `error_code`）与标准 `PbNetBaseResponse` 外层 `code` 两种响应并存——**不是 GameRank 单模块搞特殊**，其他通用模块出现同类双层结构时同理先按框架归属判断。

## 映射关系（Kite 已确认）

| | solar 老应用（Tiny） | Nova 新游戏（标准 App） |
| --- | --- | --- |
| app_id | `< 1000` | `≥ 1000` |
| 响应结构 | 业务 PB 直出 | `PbNetBaseResponse{code,message,data}` 包裹 |
| 成败判据 | 业务体内层 `error_code` | **只看外层 `code`，`code==0` 才解 data** |
| 加密/身份 | 独立 salt、无设备顶号 | 标准 AES + 设备顶号（见 [[RES-021-gamerank-server-boundaries|RES-021]]） |

`app_id < 1000` 的 Tiny 直出基本对应 solar 那批老应用；Nova 框架新游戏 app_id 都 ≥ 1000。

## 客户端结论（Nova）

1. **唯一准绳是外层 `code`**：框架 `Rank.cs` 只取 `PbNetBaseResponse.code`、忽略业务响应里的 `error_code`，对 Nova 项目**完备且正确**，不需要补内层分支。
2. 业务响应中的 **`error_code = 100` 是 Tiny 兼容字段，标准 App 必须忽略**，不得当成失败。
3. 外层 `code != 0` 时 `data` 可能是空壳，不得据此更新 UI；业务错误多为 **HTTP 200 + 加密 PB**，不能只看 HTTP 状态判成败；限流为业务码 `1600` 并带 `Retry-After`，须退避（详见 [[RES-021-gamerank-server-boundaries|RES-021]]）。
4. Nova 不实现 Tiny（solar）路径；只有在需要兼容 solar 老应用接入 Rank 时才需要另一套适配（独立 salt、读内层 error_code），新项目不涉及。

## 易踩的坑

- “两层 code 都看一眼更保险”是错的：标准 App 读内层 `error_code=100` 会把成功误判成失败。
- 反过来，用只取外层 `code` 的 Nova 实现去接 Tiny（app_id<1000）应用会读不到成败——接入前先确认 app_id 段位。
- 排查“失败被判成功/成功被判失败”先问：当前 app_id 落在哪套框架，而不是先怀疑加密或 UI。
