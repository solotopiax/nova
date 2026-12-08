---
id: RES-009
title: Tools-Admin 私有接口鉴权与脚本长期调用
summary: 私有接口的登录、会话续期、授权边界与脚本接入
category: external
type: resource
status: active
date: 2026-12-04
source: "中台服务器 Kite，2026-12-04 11:00、11:05，框架层-前后端对接群口述"
aliases: [Tools-Admin 后台鉴权, 后台脚本会话续期]
keywords: [Tools-Admin, JWT, 会话续期, 接口权限, 固定账号, 开放 API, IAP 商品目录]
tags: [resource, authentication, integration]
related:
  - "[[MOC-Pipify]]"
---

# RES-009 · Tools-Admin 私有接口鉴权与脚本长期调用

**来源与适用范围。** 中台服务器 Kite 于 2026-12-04 11:00、11:05 在「框架层-前后端对接群」口述了后台会话机制与脚本接入方向。鉴权细节据此次口述记录，未经 Nova 仓内源码或线上请求验证。当时尚无统一接口清单，按业务实际使用的接口逐项整理。**待接口清单/开放 API 落地后更新。**

## 登录与会话

| 情况 | Kite 描述的后台行为 |
|---|---|
| 登录成功 | 账号密码登录和飞书登录都会签发使用 HS256 签名的 JWT。载荷含用户 ID、角色 ID、项目 ID。 |
| 调用私有接口 | 优先从 `x-token` 请求头读取凭证，也支持同名 Cookie。缺少凭证、签名无效、已过期或命中黑名单，均返回 HTTP 401。 |
| 临近到期 | Token 有效期为 7 天。剩余不足 1 天时，正常的私有接口请求会触发续签。服务端通过 `new-token` 响应头下发新凭证，新凭证的 7 天有效期从续签时刻起算。 |
| 会话结束 | 到期前没有续签，需要重新登录。主动退出会将当前 Token 加入黑名单。按此次口述，生产配置允许多端同时登录。 |

## 登录身份与接口授权

据 Kite 口述，私有路由挂有 `CasbinHandler`，可从 JWT 解析用户信息。载荷中的用户、角色和项目描述本次会话的身份上下文。后台菜单按用户和项目加载；具体操作的授权由服务端判断，部分业务另有专项权限检查。**菜单不可见不足以证明对应 API 会拒绝访问。** 脚本只调用该账号在该项目内已获授权的业务操作，收到 401 时先处理登录会话。

## 脚本长期调用

Kite 提出的近期方向是使用获授权的固定账号登录，在正常业务调用触发续签时接收新凭证，供后续调用使用。首个拟对接场景是框架发版已使用的 IAP 商品目录上传。开放 API 是后续候选，待正式可用后再依据其契约切换。此次口述没有报告固定账号脚本已跑通。

脚本凭证使用仓库外的本机受控配置。使用文件时，可沿用 Nova Issues 创建本机账号配置时的 `0600` 权限，仅允许文件所有者读写。凭证值及续签响应不得写入仓库、日志或上传回执。

## 与 Nova 现有上传流程的关系

已接入 IAP 包的工程可使用 `iap.product_catalog.upload` 步骤。受控 Action `nova.project.iap.upload-product-catalog` 接受 `runtimeGuid`、`developMode`，复用 IAP 包自身的上传协议。现有入口有独立的参数与回执契约，不能据 Kite 的会话说明推断它已经使用后台登录 JWT。[Pipify 商品目录步骤](../../Docs/Editor/EditorUtil/EditorUtil.Pipify/PipifySteps.md#iap-商品目录上传) · [IAP 商品目录一次提交](../../Docs/Editor/EditorUtil/EditorUtil.AgentActions/EditorUtil.AgentActions.md#iap-商品目录一次提交) · [SDK/Kit 接入工作流的商品目录说明](../../Agents/Skills/nova-project-onboard-sdk-kit/references/product-catalog-upload.md) · [[MOC-Pipify]]
