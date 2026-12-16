---
id: RES-026
title: 条件邮件的上送资格信任边界、投递窗口与无推送语义
summary: 条件邮件门槛只信客户端 realtime_user_info、服务端不复核，定位运营粗粒度触达而非权益裁决；不回溯漏投、过期按投递时刻+保留天数、无主动推送
category: network
type: resource
status: active
date: 2026-12-15
source: 邮件服务端同学 2026-12-15 确认，结合 GameMail 客户端协议与包文档
author: Nova team
aliases: [GameMail 条件邮件, realtime_user_info 信任边界, 邮件补投, 邮件过期时间, 邮件主动推送]
tags: [resource, network, gamemail, mail, trust-boundary, operations]
keywords: [条件邮件, realtime_user_info, total_payment, 付费等级门槛, 不回溯, 不补投, 投递时刻, 保留天数, expire_at, 无状态推送, 主动拉取, 红点]
related:
  - "[[RES-013-gamesave-server-boundaries|RES-013]]"
  - "[[RES-025-fcm-push-token-delivery-boundary|RES-025]]"
  - "[[PAT-172-stateless-reward-kit-credit-delete-switch-reconcile|PAT-172]]"
---

# RES-026 · 条件邮件：上送资格不复核、不回溯漏投、无主动提醒

## 三条服务端语义（2026-12-15 确认）

1. **门槛只信客户端上送值，服务端不复核**：`realtime_user_info` 中的累计付费 `total_payment`、等级、注册/登录时间等直接用于和后台条件比较，服务端不会用自己的订单或账号数据二次校验。
2. **不回溯、不补投，资格按每次拉取的当下判定**：玩家在配置生效窗口内没有上线/拉取，窗口结束后才首次拉邮箱的，不会补投该活动邮件；每次 previews/list 都按“配置当前是否生效 + 玩家当前是否符合”现判。`expire_at` 不是活动固定截止时间，而是**实际投递时刻 + 后台保留天数**（现网默认 30 天，以后台配置为准）。
3. **没有服务端主动提醒**：游戏服无状态、不维护在线长连，不会因新邮件发送 FCM 或其他推送；新邮件、红点和 `total_unread` 只在玩家主动拉取 previews/list 后更新。客户端应在登录、回前台、手动刷新等时机主动拉取。

## 框架接入红线：条件邮件不是权益裁决

- 条件邮件的筛选字段来自客户端存档构造，理论上可被改本地存档伪造；因此它的正确定位是**运营粗粒度触达**（公告、召回、活动引导），不是付费/身份权益的可信裁决。
- **高价值奖励不得只挂“可被客户端伪造的付费、等级、注册时间门槛”**：否则改本地存档满足条件即可让邮件被投递并领取附件。若业务确需按真实付费身份发放高价值权益，必须走服务端能用独立数据（订单、账号）判定的发放/验签链路，或由业务方明确书面接受该伪造风险。
- 伪造面在“让本不符合条件的邮件被投递”；邮件附件能否领取、领取状态仍由服务端按 `mail_id` 与领取记录控制，领取回执不是客户端可任意伪造的。

## 运营配置与客户端实现含义

- 配置活动窗口时必须把“玩家在窗口内上线并拉取邮箱”的覆盖率算进去：错过拉取即无补投；长保留天数只延长已投递邮件的可领取时间，不能找回未投递的邮件。
- 投递后邮件正文与附件配置不再变化；已领取邮件按保留期保留至过期。
- 客户端不需要为邮件接入 FCM/在线通道提醒；与 [[RES-025-fcm-push-token-delivery-boundary|RES-025]] 的结论一致，邮件事件不触发 UID 推送。
- 奖励入账、删除前核对、切号在途回包隔离等客户端可靠性规则见 [[PAT-172-stateless-reward-kit-credit-delete-switch-reconcile|PAT-172]]；存档字段客户端权威性的同类边界见 [[RES-013-gamesave-server-boundaries|RES-013]]。

## 事实位置

- 客户端 API、`PbRealTimeUserInfo` 字段与拉取时机：GameMail 包文档 `Docs/Mail.md`。
- 完整问答与原话时间线存于团队内部知识库（不随公开仓分发）；本条已对内部人名、域名脱敏。
