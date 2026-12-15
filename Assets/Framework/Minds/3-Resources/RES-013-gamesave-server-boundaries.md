---
id: RES-013
title: 云存档 GameSave 的服务端处理边界
summary: 存档并发裁决、全量替换与备份能力的服务端边界
category: network
status: active
type: resource
date: 2026-12-08
source: 云端服务器团队 2026-12-07 确认与 GameSave 存档协议
author: Nova team
aliases:
  - RES-013-gamesave-server-boundaries
  - 云存档服务端边界
  - gamesave 并发
keywords: [GameSave, SetGameData, GetGameData, full, last_timestamp, 顶号, 整体替换, 快照, OSS 备份]
tags: [resource, nova, network, gamesave, save, concurrency]
related:
  - "[[RES-004-login-third-party-bind-server-contract|RES-004]]"
  - "[[ADR-043-gamesave-full-explicit-flag|ADR-043]]"
  - "[[ADR-067-login-bind-save-separation|ADR-067]]"
  - "[[ADR-069-gamesave-cross-user-query|ADR-069]]"
  - "[[RES-012-regional-network-lines-and-ru-playbook|RES-012]]"
---

# RES-013：云存档 GameSave 的服务端处理边界

GameSave 是存档型小游戏的核心 Kit：道具与经济数据都在客户端存档里，服务端只承担 KV 存取。本文记录 2026-12-07 与中台服务器确认的并发裁决、版本替换和备份边界，用于界定哪些防护必须由客户端/业务层自己做。

## 来源与可信度

云端服务器团队于 2026-12-07 确认并发写入、版本处理和历史回档边界。客户端依据见 `com.solotopia.nova.framework.kit.network.gamesave` 包内的 `Nova/Protos/pb_net_save.proto`。[定位已安装的 Kit](../../Docs/Runtime/Modules/SDK/INDEX.md#sdk--kit-包文档发现)

`Get/SetGameData` 为 KV 节点，Set 携带 `full`（true 表示整体替换）、`game_version`、`app_version`、`last_devid`，Get 回传服务端记录的 `last_timestamp`、`last_devid`。

## 服务端事实

### 并发：顶号拦截 + 先到先更新

- 多端同时在线时靠顶号拦截：被顶下线一方发出的请求不生效。
- 通过顶号校验后的在途请求，按到达顺序「先到先更新」：不按 `last_timestamp` 做新盖旧裁决，也不做 key 级合并。
- 因此旧请求晚到仍可能覆盖新存档，乱序重试的防护在客户端侧：避免对同一存档并发全量写，重试要保证顺序。

### full=true：整体替换，不做版本保护

- 服务端对 `game_version`、`app_version` 不做任何判断，`full=true` 即整体替换。
- 玩家装回旧版包、用旧结构存档全量覆盖，可能抹掉高版本写入的新 key；这个风险由业务客户端自行防护（存档结构版本迁移、拒旧版写入等）。
- 云端保存客户端提交的内容，业务数值的真实性未经过服务端核验。

### 没有历史版本与回档能力

- 目前服务端不留历史版本或快照，现网全量存档日志隐藏请求内容。
- 出现客诉时无法从现网日志追溯历史存档，也没有服务端回档能力。
- 后续计划增加 OSS 存档上报做备份（截至 2026-12-07 为计划项，未上线）。

## 客户端启示

- 存档结构必须向前兼容，并自行设计降级保护：旧版本包不应能整包覆盖高版本数据。
- 关键存档在本地留底。误覆盖或物理删除后，客服无法从服务端历史快照还原。注销后人工恢复原 UID 的绑定，找回的是仍在的存档。
- 全量写控制频率与并发：俄区弱网优化的经验同样是「以增量为主，上下线和关键节点才全量」（见 [[RES-012-regional-network-lines-and-ru-playbook|RES-012]] 第四轮）。
- 跨用户查询存档（`target_uid`）的鉴权在服务端，对应决策为 [[ADR-069-gamesave-cross-user-query|ADR-069]]。

## 关联

- 登录/绑定服务端契约与 Bind/Save 边界：[[RES-004-login-third-party-bind-server-contract|RES-004]]
- Login/Bind/Save 职责分离：[[ADR-067-login-bind-save-separation|ADR-067]]
- 弱网下的存档频率与压缩：[[RES-012-regional-network-lines-and-ru-playbook|RES-012]]

## 2026-12-14 · 正常链路靠业务客户端存档 version 单调比较，服务端与 gamesave 通道不判版本

- 服务端对覆盖写仍不比较 version（见上文 `full=true` 整体替换）；但**各业务客户端自己的存档层**在上传前比较本地存档 version，**只上传更大的 version**，旧版本存档在正常流程根本不会发出。因此“重放旧包把新存档覆盖”在正常客户端链路不成立；version 比较不归框架 gamesave 通道、也不归服务端。
- 残留仅理论情形：绕过客户端、抓本设备自己的包直接重放旧密文，且会话/devid 仍有效；门槛是先攻破 HTTPS 抓自己的包，最多影响本人账号、无利可图，不为此增加传输层防护。
- 同一 version 的并发/乱序全量写仍受“先到先更新”约束：客户端应避免并发全量写、保证重试顺序（见上文并发小节）。
