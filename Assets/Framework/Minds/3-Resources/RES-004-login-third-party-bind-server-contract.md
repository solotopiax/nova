---
id: RES-004
title: 登录与三方绑定服务端业务契约
summary: 登录绑定、顶号、裁决验证码与两种删号的数据去向
category: network
status: active
type: resource
date: 2026-12-08
source: 云端服务器团队 2026-07-31 流程文档及 2026-12-07 至 08 确认
author: Nova cloud server team
aliases:
  - RES-004-login-third-party-bind-server-contract
  - 登录绑定服务端流程
tags: [resource, nova, network, login, bind, openid, uid, device]
keywords: [GameLogin, GameBind, OpenID, UID, device_id, Header, 10400, 10402, 10404, 10407, final_uid, abandoned_uid, verify_code, DeleteAsync, 注销, 软删, 存档找回]
related:
  - "[[ADR-067-login-bind-save-separation|ADR-067]]"
  - "[[ADR-068-netresponse-fail-carries-data|ADR-068]]"
  - "[[RES-013-gamesave-server-boundaries|RES-013]]"
---

# RES-004：登录与三方绑定服务端业务契约

## 来源

2026-07-31 由云端服务器团队提供的《账号登录与三方绑定业务流程》。该材料详细描述当前服务端中间件、登录、绑定、冲突裁决和最新设备校验的实际执行顺序，是客户端 Login/Bind 接入的服务端事实来源。

面向接入方的完整操作手册已整理到 GameBind package：

`Nova/Docs/AccountLoginAndThirdPartyBindFlow.md`

## 稳定契约

### Header 是当前身份声明

- 请求 Header 的 UID/OpenID 表示客户端当前会话已经拥有的身份。
- Bind、冲突查询和裁决的目标 OpenID 只属于业务 Body，不能覆盖 Header OpenID。
- Header 同时携带渠道和 OpenID 时，服务端先验证 OpenID 绑定 UID 是否等于 `head.uid`；不一致返回 `10407`，不会进入后续业务。
- 响应 Header 的 OpenID 是请求身份回显，不是绑定成功或裁决后的权威归属查询结果。

### 业务响应决定身份变化

- Login 成功后，客户端使用登录业务响应 UID 建立会话。
- Bind 成功后，目标 OpenID 已归属当前 UID，客户端可写入进程内 OpenID。
- Resolve 成功后，客户端必须用业务响应 `final_uid` 覆盖当前 UID，并把目标 OpenID 作为当前身份。
- `abandoned_uid` 的游戏数据保留，但不再持有目标 OpenID；本地会话和临时数据应隔离。

### 最新设备与顶号

- 每次成功登录都会把 UID 的最新 `device_id` 更新为当前设备。
- 登录本身是成为最新设备的入口，不会因为设备变化而拒绝本次登录。
- 旧设备在之后访问受保护接口时收到 `10400 ErrKicked`。
- Resolve 成功后，服务端也会把当前设备设为 `final_uid` 的最新设备。

### Bind 与 Save 边界

- 服务端只裁决 OpenID 归属，不自动合并、迁移或删除两个 UID 的游戏数据。
- `choice=guest` 后，业务层上传本地存档覆盖云端。
- `choice=existing` 后，客户端身份已切到 `final_uid`，业务层拉云端存档覆盖本地。

## 适用范围

- Nova Framework 的 GameLogin、GameBind、GameSave 客户端编排。
- `PbNetReqHeader.openid` 与 `PbNetRespHeader.openid` 的业务语义解释。
- `10400`、`10402`、`10407` 的客户端动作与测试设计。

不覆盖第三方 token 真伪校验；该能力由上层第三方授权流程负责。

## 可信度与验证

- 可信度：高，来源为当前云端服务器流程说明。
- 客户端验证：Bind 三段请求不再把目标 OpenID 写入 Header；Login/Bind/Resolve 按业务成功结果更新 `NetService` 身份。
- 顶号验收序列：A 登录 → B 登录同 UID → A 不重登访问受保护接口应得 `10400`。

## 关联

- 架构职责：[[ADR-067-login-bind-save-separation|ADR-067]]
- 失败响应业务体：[[ADR-068-netresponse-fail-carries-data|ADR-068]]

## 2026-12-08 · 裁决验证码与注销后的数据

**绑定裁决。** 云端服务器团队确认，`PbNetBindResolveReq.verify_code` 属于预留字段，当前尚未启用二次验证码。现有接入没有发码通道、有效期或缺码、错码专用错误码，业务界面无需提供收码与重发流程。GameBind 的 `Bind.Methods.cs` 将可选值透传；`Bind.Track.cs` 只记录是否填写。

| 入口 | 数据处置 | 玩家或客服会看到什么 |
|---|---|---|
| 客户端注销 | `DeleteAsync` 以当前确认 UID 发起请求。服务端软删 OpenID 与 UID 的绑定，原 UID 的云存档和订单、支付流水按当前策略持续保留，没有定期物理清理。 | 同一 OpenID 再登录返回 `10404`（三方号未注册）。以新游客绑定后取得新 UID；旧 UID 不会自动恢复。找回原号须由服务端人工修复绑定，当前没有自助入口或冷静期恢复。 |
| GM 后台删号 | 存档物理删除，账号绑定关系软删。 | 客户端注销后的人工恢复方式无法找回已物理删除的存档。 |

服务端处置和保留期限由云端服务器团队于 2026-12-07 确认，验证码状态于 12-08 确认。客户端身份约束可核对 GameLogin 的 `Login.DeleteAsync`。客服还应区分账号绑定恢复和历史版本回滚。[[RES-013-gamesave-server-boundaries|云存档写入与回档边界]]

## 2026-12-08 · 登录后何时发现换设备、锁定和封禁

据服务端同事确认，当前公司游戏的玩家登录不签发游戏服会话令牌，也没有按这种令牌维护会话表或有效期。游戏服结合请求中的 UID、OpenID、设备标识与数据库记录识别当前玩家。登录流程依据数据库记录是否存在区分新老账号，没有独立的账号归属核验步骤。三方登录仍沿用上文的绑定契约：未绑定的 OpenID 返回 `10404`。第三方授权凭据与游戏服会话是两个不同环节。

| 玩家操作 | 下一次受保护请求会发生什么 |
|---|---|
| 同一账号换设备登录 | 除登录本身外，大部分玩家协议先经过公共中间件。它比较本次设备标识（协议字段 `devid`）与数据库记录的当前设备，不一致便返回 `10400`，请求在进入业务逻辑前结束。 |
| 在线时账号被锁定或封禁 | 同一中间件逐请求检查最新账号状态。锁定返回 `10007`，封禁返回 `10008`；在线玩家在下一个受保护请求即可收到结果，无需重新登录。 |

以上中间件行为来自服务端确认。客户端能核对的是请求头字段及返回码。协议 AES 用于保护报文内容；账号归属要依据登录、绑定及数据库检查另行判断。[公共请求头](../../Protos/pb_net_header.proto) · [业务网络协议收发](../../Docs/Runtime/Modules/Network/NetService.md)
