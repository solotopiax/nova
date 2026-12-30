---
id: RES-025
title: FCM 推送 token 生命周期、服务端绑定与跨账号内容边界
summary: 登录上报一次即可，无需补 OnTokenRefreshed；多设备被顶号、同机切号旧绑定会残留，但当前 payload 不含个人信息故不改造；将来放账号特定内容前必须先补解绑
category: network
type: resource
status: active
date: 2026-12-14
source: Nova 推送客户端自查、Firebase 官方文档与中台服务端/SDK 同学 2026-12-14 确认
author: Nova team
aliases: [FCM token 绑定, 切号推送串号, UID 单播边界, topic 订阅回执, 推送隐私]
tags: [resource, sdk, push, fcm, firebase, binding, privacy]
keywords: [FCM, registration token, OnTokenRefreshed, report-firebase, uid-token, 顶号, 10400, 切号, 解绑, topic, APNs, POST_NOTIFICATIONS, payload]
related:
  - "[[RES-004-login-third-party-bind-server-contract|RES-004]]"
  - "[[RES-013-gamesave-server-boundaries|RES-013]]"
---

# RES-025 · FCM 推送 token 生命周期、UID 绑定与跨账号内容边界

## token 生命周期：登录时上报一次足够

- Firebase registration token **不会周期性轮换，也不会在一次正常登录会话中途过期**；只在卸载重装、清除 App 数据、恢复到新设备时变化（Android 另含旧 token 安全性受损的罕见情况）。这些事件都伴随 App 重启并重新走登录。
- Nova 客户端在登录成功后经 `report-firebase`（push_token / analytics_instance_id / country / 时区，服务端只更新非空字段）上报一次；`OnTokenRefreshed` 只刷新本地缓存、不自动重报。结论：**不需要补“刷新即上报”**，现状即正确设计；卸载重装后到下次登录前的短暂落空由下次登录自愈。

## 服务端绑定模型（2026-12-14 确认）

- uid 与 token 对应；**没有独立解绑接口**，绑定随 `report-firebase` 上报记录做 update；token 失效（FCM 返回 `UNREGISTERED_TOKEN` 等）也不按发送回流主动剔除，只等下次上报覆盖。
- **同一 uid 不允许手机与平板同时在线**：后登录设备经顶号（业务错误码 10400）顶掉前者，因此 UID 单播不存在“多台设备都发”，只有当前在线设备。
- **同一台设备先后切换游戏账号**（A 登出、B 登录）时，token 可能仍残留在 A 的记录上：推送按 token 投递、Google/FCM 不区分业务 uid，登出又无解绑，因此给 A 的 UID 单播可能到达此刻正由 B 使用的设备。

## 风险定级与关闭条件

- 该路径触发需要共用/借用设备并在切换窗口内发送 UID 单播，影响是信息错投，不涉及扣费。
- **当前各产品的推送 payload 都不含个人信息**，只有不区分账号的中性提醒，错投不构成跨账号内容泄露；据此确认**暂不做** token 维度唯一、登出解绑等改造。
- **前瞻约束**：这一结论的前提是 payload 无账号特定内容。未来任一产品要在 UID 单播中放置具体消息、资料、订单等隐私内容前，必须先补齐 token–uid 生命周期管理（服务端按 token 维度迁移/唯一，或增加登出解绑并由客户端配合上报），否则跨账号内容泄露风险成立，需重新立项评审。

## Topic 群发

- topic 订阅是设备维度（all/语言/平台/时区/国家 diff 订阅，带指数退避重试与回前台补偿），与 UID 绑定无关。
- 订阅不需要应用层回执：客户端完成标准是订阅/退订请求被 FCM/APNs 受理；最终抵达由系统通道负责（best-effort，非 100% 必达，国产 ROM 保活/离线等仍可能漏）。“该在分群却没收到”默认先查通知权限（iOS APNs 授权、Android 13 `POST_NOTIFICATIONS`）、系统通知开关与分群条件，不先怀疑 topic 订阅。

## 未确认（另线跟进，不作为本文结论）

- 服务端发送 FCM 走 HTTP v1 还是 legacy、鉴权方式；Firebase 项目/实例归属；运营后台如何圈选人群与分群。
- 服务端发送单播时是否实时查 uid→token 表未进一步确认；在“payload 无个人信息”前提下不影响本次关闭结论。

## 2026-12-18 · topic 条件表达式、消息有效期与非满血海外机保活（O 组真实排查）

来源：O 组中台沟通群 11:28–13:27，嬴政/Kite/Edmond 联调 Smashfolks 时区推送；消息 ID om_x100b7d7ec70c5884b37f6a76f680e27 等。

- **topic 条件最多 5 个**：服务端发送时可用 Firebase topic 条件表达式，单条消息最多支持 5 个 topic 条件；该产品本地时区推送按「语言 + 时区」两个 topic 取与（客户端只订阅 `top_debug_timezone_utc_plus_08` 这类本地条件 topic）。
- **服务端可代订阅**：排查中出现客户端从未订阅的 `top_debug_push_app_1018_tz_utc`，Kite 确认是**服务端订阅**（服务端按 token 调订阅/条件发送），不是客户端漏订或异常；排查 topic 不符时先区分「客户端订阅的 topic」与「服务端条件表达式/服务端代订」两套命名。
- **消息有效期 4 小时**：服务端发送时设置 FCM 消息 lifespan（Android TTL）为 **4 小时**（FCM 官方 message lifespan 文档）；超过有效期的离线消息不再投递。判断「昨天的推送今天启动才收到」时先核对发送时间、TTL 与设备上线时间。
- **非满血海外测试机需后台保活**：案例设备为三星、后装谷歌套件（非谷歌认证/满血海外机），App 进程被完全杀死后 FCM 可能收不到；退到后台保留进程（保活）时可正常收到，Edmond 13:27 确认「后台保活可以正常收到」。重新启动 App 后，TTL 内仍有效的消息会被补投。
- **排查顺序（本次实际路径）**：① 设备是否改过系统时区（直接影响时区 topic 匹配）；② 客户端订阅 topic 与服务端条件表达式是否一致（语言/时区取值、AND 条件、服务端代订 topic）；③ 设备 GMS 完整性、厂商后台杀进程与保活；④ 通知权限/通道；⑤ 服务端发送记录与 TTL。结论：本次是测试机通道与进程存活限制，**不是服务端 topic/条件配置故障**；正式海外用户仍按系统通道 best-effort 口径，不承诺必达。
- **测试方法沉淀**：FCM 联调优先用谷歌认证的海外真机；用国产/后装 GMS 机器时明确「杀进程收不到、后台保活可收」是测试环境限制，不能据此直接判定线上推送 bug；测试反馈「昨天没收到、今天打开才收到」时，先问清进程状态、系统时区是否变更、消息是否在 4h TTL 内。
