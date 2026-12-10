---
id: RES-020
title: GM 后台 AppCustomConfig 远端自定义配置下发契约
summary: 一个 appid+key 一份 value、服务端原样透传不校验，只支持版本/平台/渠道/国家四维条件下发，不支持 UID 白名单或比例灰度，后台改完约 1 分钟生效、玩家还要下次冷启动才拿到
category: network
status: active
type: resource
date: 2026-12-10
source: 云端服务器团队 2026-12-10 在框架前后端对接群的确认
author: Nova team
aliases:
  - RES-020-appcustomconfig-remote-delivery
  - AppCustomConfig 远端配置
  - GM 自定义配置下发
  - 运营配置灰度
keywords: [AppCustomConfig, CustomName, 远端配置, 运营配置, GM 后台, 原样下发, 不校验, 灰度, 版本, 平台, 渠道, 国家, UID 白名单, 比例灰度, 1 分钟, 冷启动, 缓存快照]
tags: [resource, nova, network, config, backend, remote-config, ops]
related:
  - "[[ADR-075-config-startup-remote-refresh-after-network-ready|ADR-075]]"
  - "[[RES-019-server-entry-and-web-tools-service|RES-019]]"
  - "[[RES-009-tools-admin-private-api-authentication|RES-009]]"
---

# RES-020：GM 后台 AppCustomConfig 远端自定义配置下发契约

2026-12-10 就「GM 后台运营自定义配置怎么存、怎么灰度、改完多久到玩家」与云端服务器团队确认。这是框架**唯一的通用远端 KV 配置通道**，区别于构建期本地三维格的 Kit 配置。

## 客户端侧事实（自查，无需服务端确认）

- 协议 `pb_net_app_custom_config.proto`：`PbNetAppCustomConfigReq{ head(PbNetReqHeader), key }` → `PbNetAppCustomConfigResp{ head, value }`，按一个配置 key 拉取，value 是字符串。
- 启动在网络就绪后按 key 自动拉取一次（见 [[ADR-075-config-startup-remote-refresh-after-network-ready|ADR-075]]），另只公开一个手动刷新接口，**不做定时轮询**。
- 客户端把 value 当**完整 JSON** 使用；请求失败或 value 不是合法 JSON 时，沿用上一份内存 / 磁盘快照（AppConfigDiskCache），从没有过快照才退回本地默认值；迟到响应不覆盖更新生命周期里的新值。
- 注意区分：`IKitConfig` / `KitConfigScanner` 是**构建期**按 Platform×Channel×DevelopMode 打进包的本地三维格资产，没有服务端下发这回事；远端运营配置走的就是本文件的 AppCustomConfig。

## 来源与可信度

云端服务器团队 Kite 2026-12-10 14:50、14:53 在框架层前后端对接群答复（om_x100b7e90f54568b4cfdbad2045027d5、om_x100b7e908a2f3cb4cfdb066a8f36025），当场复述并收口。

## 已确认：服务端下发模型

1. **一个 appid + key 对应一份 value，服务端不做内容校验、原样下发。** value 合不合法、JSON 结构对不对，服务端不管，由配置方与客户端自负。
2. **支持按请求头条件过滤下发，维度固定为四个：app 版本 / 平台 / 渠道 / 国家。** 同一个 key 可针对这四类人群下发不同 value，天然支持这四维灰度。
3. **不支持按 UID 白名单下发，也不支持按比例（百分比）灰度。** 「先给某几个玩家试」「先放 5%」这类需求，AppCustomConfig 这条路做不到，只能改按渠道 / 版本等固定维度切，或另走别的开关 / 分桶系统。
4. **后台改完有约 1 分钟的服务端延迟生效**（服务端侧缓存 / 发布窗口），不是点保存下一秒全员生效。

## 对运营 / 业务讲清的真实生效口径

> 后台改完**最多约 1 分钟在服务端生效；但客户端只在启动时自动拉一次、不轮询，所以玩家实际看到新值要等他下次冷启动**——一直不杀进程重进的在线老玩家不会立刻变。

即「**服务端约 1 分钟 + 玩家下次冷启动**」两段时延，紧急配置也无法即时触达在线玩家。

## 客户端启示与边界

- 运营配置的人群定向只能落到版本 / 平台 / 渠道 / 国家四类；定向账号或百分比分桶要另找通道，别在 AppCustomConfig 上等这个能力。
- 服务端不校验内容：发布方要自己保证 value 是合法、结构符合客户端预期的 JSON，否则客户端只会静默沿用上一份快照（不崩，但配置也不更新），排查时容易误判成「没生效」。
- 配置时效按「分钟级服务端生效 + 重启到达」规划，不要把它当实时开关。

## 仍未确认（暂不追问，需要时再问）

- 单个 value 大小上限、单 appid 的 key 数量上限，以及多 key 时启动是否各发一次请求。
- 配置修改是否有历史版本 / 一键回滚 / 审计记录；配错灰度条件导致全员拉不到时的兜底。

## 关联

- 客户端启动拉取时机：[[ADR-075-config-startup-remote-refresh-after-network-ready|ADR-075]]
- 后台 / 内部工具服务形态：[[RES-019-server-entry-and-web-tools-service|RES-019]]、[[RES-009-tools-admin-private-api-authentication|RES-009]]
