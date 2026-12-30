---
id: RES-027
title: 第三方登录的 openID 轻量信任模型、凭据边界与 GameBind 分离
summary: 当前账号服务直接信任客户端上送 openID、不二次校验平台票据；登录凭据在开放平台与客户端，GM 不录登录密钥；测试/正式一套为当前口径；登录与 GameBind 分离
category: network
type: resource
status: active
date: 2026-12-21
source: 账号服务与 SDK 负责人 2026-12-21 确认，结合 Nova 登录插件配置与旧框架接入手册
author: Nova team
aliases: [openID 信任模型, Google Facebook 登录, 第三方登录凭据, 登录票据不校验, serverClientID]
tags: [resource, network, login, google, facebook, openid, trust-boundary, gamebind]
keywords: [openID, idToken, authCode, accessToken, 二次校验, Web Client, App Secret, ClientToken, SHA-1, Key Hash, GameBind, 测试正式一套]
related:
  - "[[ADR-067-login-bind-save-separation]]"
  - "[[PAT-142-social-signin-bind-sample-checklist]]"
  - "[[RES-026-conditional-mail-delivery-and-eligibility-trust]]"
---

# RES-027 · 第三方登录：openID 客户端本地获取、服务端当前不验票

## 服务端信任模型（2026-12-21 确认）

1. **openID 由客户端通过 Google/Facebook 官方 SDK 在本地统一获取**；上行登录请求只给 `openID` 字段赋值，账号服务按 `openid` 查号或建号。
2. **当前框架直接信任客户端上送的 openID，不做二次校验**：不校验 Google `idToken/authCode`，也不校验 Facebook `accessToken`。
3. 因此当前登录链路**不依赖服务端保存 Google Web Client Secret、Facebook App Secret 等票据校验凭据**；GM/运营后台不需要为第三方登录单独录入这类密钥。新游戏仍要做 GM 应用基础开通（`app_id`、AES Key/IV、包名/BundleID、数据与归因配置等），但那是应用接入配置，不是第三方登录票据校验。
4. 传输层仍有 AES 等保护；客户端必须只从官方 SDK 登录成功回调读取 openID，不得手填、伪造或复用其他账号缓存，切号时清理当前账号数据，避免串号。
5. **未来开关**：若账号服务改为校验平台票据，需要补服务端凭据、登录协议字段、错误码、缓存与刷新策略；在服务端明确启用前，客户端不提前实现 token 校验，也不把 Web Client/Secret 当作当前必填后台项。

这与 [[RES-026-conditional-mail-delivery-and-eligibility-trust|RES-026]] 的“客户端上送身份/资格字段、服务端当前不二次复核”同属轻量信任边界；涉及高价值账号操作前应意识到该前提，后续以服务端票据校验或风控收敛。

## 开放平台物料与 Nova 配置

- **Google**：配置 OAuth 同意屏、Android/iOS Client 与 **Web 类型 Client ID（`serverClientID`，最易漏）**；Android 填包名与本地/Play 二次签名 SHA-1，iOS 填 BundleID 与 URL Scheme。新实现为 Credential Manager，旧 GSI 已废弃。
- **Facebook**：App ID、Client Token、Key Hash（覆盖本地与 Play 二次签名证书）、iOS URL Scheme；默认 email/public_profile，额外权限需审核，应用需上线。App Secret 主要用于服务端校验/部分开放平台接口，当前游戏登录服务不使用。
- **Nova 字段映射**：Google 为 `GoogleSignInPluginConfig.ClientId`，Facebook 为 `FacebookAppId` + `FacebookClientToken`；不要照搬旧框架 Config 表名。旧 Solar 手册的 Facebook、Google 登录章节可作为平台侧历史 SOP，字段与流程以当前插件包文档为准。

## 环境与凭据区分

- 截至 2026-12-21，后台自动化配置能力在建设中；**常规测试与正式使用同一套平台应用配置**，除非项目包名、商店主体或发行策略要求隔离，才单独申请。“一套”不是强制所有项目共用同一客户端 ID。
- **登录与绑定是两条链路**：登录只建立账号会话；游客升级/第三方绑定走 GameBind，绑定关系以 `uid + openid` 为准、provider 仅作记录，交互与配置闭环见 [[PAT-142-social-signin-bind-sample-checklist|PAT-142]] 与 [[ADR-067-login-bind-save-separation|ADR-067]]。
- Google Play 服务账号 JSON（IAP 查单/验单）、Firebase Admin JSON（FCM 等服务端能力）与 Google 登录 OAuth Client 是**不同凭据**，不能混填；App Secret、服务账号私钥等不得发群或写入公开知识库，通过后台私密渠道录入。


## 2026-12-24 · 查号优先级、强制注册字段与设备关联兜底

账号服务同学在框架对接群给出的登录查号顺序（术语已校正）：

1. **强制注册新号字段（最高优先级）**：登录上行命中后直接创建新账号；新 uid 与当前 `device_id` 建立关联，并清理该设备此前的当前关联。
2. **`openid`**：第三方（Google/Facebook 等）绑定生成的 ID；传了 `openid` 时按绑定关系查找 `uid`。
3. **`uid`**：游客/游戏账号 ID；没有可命中的 `openid` 时按上行 `uid` 查。
4. **`device_id`**：`openid`、`uid` 均缺失时，按设备当前关联的 `uid` 返回。

协议与客户端入口（Nova develop 代码自查）：`PbNetLoginReq.force_new_account`（bool，字段号 3；消息字段顺序 head=1、openid=2、uid=4），入口 `Nova.Network.Kit<Login>().Async(string uid, string openid, bool forceNewAccount = false)`；构造请求时 `forceNewAccount=true` 会清空 body 中的 `uid/openid`、只保留强制标记。框架不替业务判断何时强制，由具体登录入口决定。

边界与客服表述：

- 强制注册清理的是**设备到当前 uid 的关联**，不等同删除账号、存档或第三方绑定；旧账号仍可用同一第三方登录（按 `openid` 找回）并进入存档选择。proto 注释中“软删旧号”的服务端内部语义未单独确认，不对客诉外推为账号注销。
- 普通设备/游客登录（不带强制标记、`openid/uid` 为空）才走 `device_id` 兜底；卸载后本地游客身份是否保留取决于业务客户端的持久化与登录入口实现：只传 `device_id` 时返回设备当前关联 uid，若入口带强制注册标记则直接建新号。纯游客本地身份丢失、设备关联又被后续新号覆盖时，没有玩家自助找回路径，只能走客服/服务端核实。
- 业务接入提示：需要“重装找回上个游客号”时，不能只依赖 `device_id` 稳定兜底，应引导游客尽早绑定第三方（GameBind），并核对自身登录入口是否传 `force_new_account=true`（抓包看 `force_new_account` 字段即可定位）。
