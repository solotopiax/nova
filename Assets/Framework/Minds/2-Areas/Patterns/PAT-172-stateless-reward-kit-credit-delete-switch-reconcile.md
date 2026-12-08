---
id: PAT-172
title: 无状态发奖类 Kit：客户端幂等入账、删除前核对与切号对账
summary: 业务按奖励标识幂等入账，删除前对账，切号隔离回包
category: module
type: pattern
status: active
date: 2026-12-08
source: GameMail Kit（MR !94，分支 shanmao/gamemail_kit @78ee2737，截至 2026-12-08 尚未合入 develop）源码、包内 Nova/Docs/Mail.md、GameMailDemo；2026-12-08 与服务端 Kite、陶冶确认
author: Nova team
aliases: [邮件奖励没到账, 删邮件丢奖励, 切号对账被跳过, 一键领取对账, 邮件超过100封]
keywords: [邮件, GameMail, 发奖, 幂等, 对账, 补偿, 删除前核对, 切号, 代次, 100封上限, 无状态Kit]
tags: [pattern, network, kit, reward, reconcile, mail]
related:
  - "[[PAT-171-payment-fulfillment-reconciliation|PAT-171]]"
  - "[[RES-013-gamesave-server-boundaries|RES-013]]"
  - "[[PAT-162-public-package-boundary-and-staged-lfs-validation|PAT-162]]"
  - "[[PAT-62-readme-changelog-dual-sync|PAT-62]]"
  - "[[MOC-Network]]"
  - "[[MOC-Persist]]"
---

# PAT-172 · 无状态发奖类 Kit：客户端幂等入账、删除前核对与切号对账

> 首个实例是游戏邮件 Kit `com.solotopia.nova.framework.kit.network.gamemail`。**该 Kit 随 MR !94 在分支 `shanmao/gamemail_kit` 上，截至 2026-12-08 尚未合入 develop**；本文描述分支当前实现与已确认设计，合入后才成为主干事实。包文档 `Nova/Docs/Mail.md` 第 3 节是权威业务契约。

## 适用场景

对接「服务端只记录领取状态、真正发道具在客户端」的网络业务 Kit（游戏内邮件、运营补偿、活动奖励等纯游戏服协议，不涉及平台扣款/验单）。排查奖励没到账、删邮件把奖励删没了、邮箱超过百封漏补发、A 账号领取途中切 B 后对账被顶掉等问题时使用。支付/平台侧的漏单与补单走 [[PAT-171-payment-fulfillment-reconciliation|PAT-171]]，两者都幂等、都靠对账补偿，但原单与凭据来源不同。

## 分层边界（先认清谁负责什么）

- **Kit 层无状态**：`Mail` 只封装协议收发与客户端参数校验，**不缓存邮箱、不维护红点、不对领取防重入、不替业务入账**；身份一律取请求头当前登录 UID，调用前须已登录。
- **业务层负责编排**：领取与对账串行、以业务 ID 幂等入账、删除前核对、切号时隔离在途回包。GameMailDemo 是这套编排的参考实现。
- 因此「删前先查、补入账、失败不删」「切号补对账」不是 Kit 接口内建行为，而是业务按 `Mail.md` 第 3 节必须实现的规则。

## 幂等入账与对账

1. **幂等键是业务 ID**：邮件以全局唯一的邮件 ID 防重。业务在存档里维护「已入账 ID 集合」，并和道具数据在**同一次保存**中写入，保证「道具到账」与「已记录」同时成立（存档边界见 [[RES-013-gamesave-server-boundaries|RES-013]]）。演示背包按 UID 隔离保存。
2. **单领成功**：`ClaimAsync` 成功后用响应 `Rewards` 入账、记录 ID、再保存。
3. **下列情况一律对账（幂等，失败就稍后再对，期间不删邮件）**：
   - `ClaimAsync` 失败/超时/结果未知，含 10052（上次已处理但回包丢，重试返回已领取）、网络失败、5001；
   - 调用 `ClaimAllAsync` 之后（无论成败）——它的 `Rewards` 已按道具 ID 合并、无法对应到具体邮件，只用于展示弹窗，入账以对账为准；
   - 登录后首次打开邮箱，补「入账后、保存前退出」的缺口。
4. **对账方法**：`GetListAsync(limit: 100)` 拉完整邮件，对 `HasReward && Claimed` 且 ID 未记录的邮件按其 `Rewards` 补入账，最后统一保存。单封也可用 `GetDetailAsync(id)` 对账。领取与对账**串行不并发**。
5. **首次启用先垫底**：玩家邮箱里可能已有历史上入账过的已领取邮件。先把当前所有已领取邮件 ID 标为已入账（**不发奖**），再开始对账，避免重复发放。
6. 已领取邮件服务端保留到过期；可连同 `ExpireAt` 记录，过期后再清理本地 ID。

## 100 封上限是真实边界

- `GetListAsync` / `GetPreviewsAsync` 服务端单次最多 **100** 封（默认 50）；`/previews` 的 `total`、`total_unread` 也只按这 100 封统计。
- 排序：未领取优先 → 未读优先 → `Special` 优先 → `CreateAt` 新者优先。
- 邮箱超过 100 封时，**排在尾部的已领取邮件暂时进不了对账范围**，要等前面的邮件被处理（领取/删除）后才会进入。排查「老邮件奖励怎么没补到」时先看是否被 100 封截断，而不是判定漏发。
- 邮件状态变化会改变排序，已读/领取/删除后从 `skip=0` 重新拉取。

## 删除安全规则

- **入账并保存之前绝不删除**——删后服务端查不到这封邮件的奖励。
- **单封删除**：业务先 `GetDetailAsync(id)` 核对这一封（不是跑一遍全量列表对账）：
  - 有奖励且已领取 → 先 `GrantOnce` 补入账并保存，再调 `DeleteAsync`；
  - 有奖励但**未领取** → 本次不删，提示先领取；
  - 查询失败或回包已作废 → **不删**。
  - Kit 的 `DeleteAsync` 本身只发删除协议；删未读邮件服务端返回 `ErrOperationNotAllowed`（1500）。
- **删除全部已读** `DeleteAllReadAsync` 由服务端清掉当前全部有效已读邮件，**客户端无法指定子集**；只在对账成功后由玩家主动触发，`DeletedCount` 可为 0。
- **不提供「按 ID 批量删」接口**：2026-12-08 Kite 确认游戏里极少有「勾选其中几封删除」的诉求，要么全删、要么等邮件自然过期；后续真有业务提出再补，不提前做。

## 切号与在途请求

- **代次（generation）隔离回包**：界面在登录、关闭时让代次 +1。每个异步操作发起时捕获 `generation` 与当前 `uid`，回包到达时若代次变化或 UID 不同（`IsStale`），一律丢弃，防止 A 账号的领取结果写进 B 的背包/界面。
- **登录后对账不能被在途旧操作永久顶掉（2026-12-08 修复的缺陷）**：旧逻辑里 A 的领取/对账/删除还在途时切到 B，B 登录触发的自动对账被跳过，A 回包结束后也不补。修复方式是引入「待对账」标记：登录成功置 `m_ReconcileAfterLogin=true` 并尝试补跑；若上一账号操作尚未返回（`m_IsClaiming`）则本次跳过但**保留标记**，由该操作结束（`EndClaim`）时再触发；界面当时未开就留到下次打开（`OnEnable`）。
- **切号先清登录态**：切换账号前先 `Kit<Login>().Clear()` 清掉当前 UID，否则请求头仍带旧 UID，服务端返回 **10012**。

## 发布卫生

待发布包的 README / 文档**不得残留内部测试 AppID**。GameMail 已把 README 中的测试 AppID（已隐去）移除，UPM 注册表地址与 AppID 同密钥口径，统一写「向 Nova 框架组索取」。公开物料边界见 [[PAT-162-public-package-boundary-and-staged-lfs-validation|PAT-162]]，README/CHANGELOG 双层同步见 [[PAT-62-readme-changelog-dual-sync|PAT-62]]。

## 决策与验证状态

- 删除/对账取舍：2026-12-08 经服务端 Kite 确认「单封删前按 ID 查、状态无误再删；全删保持现状」，陶冶定调「先这样，等具体业务接入该模块后再按反馈演进」。
- 上述删前核对、切号待对账补跑、README 去 AppID 已由山猫在分支实现，并在 Unity 编辑器以测试号 已隐去 / 已隐去 自测切号与删除通过（作者自述）；MR !94 合入前的评审与真机/断账双向复验仍待完成，不能以 Demo 自测替代。
