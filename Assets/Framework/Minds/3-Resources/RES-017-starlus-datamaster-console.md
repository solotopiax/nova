---
id: RES-017
title: Starlus DataMaster 后台操作与实验对接
summary: AB 平台后台、审核发布、集成测试与事件报表规则
category: external
status: active
type: resource
date: 2026-12-09
source: 2026-07～2026-12 与平台方 Starlus 的对接记录，经平台方对接人确认
author: Nova team
aliases: [DataMaster后台操作, Starlus Console, AB实验后台, DataMaster集成测试, DataMaster标准事件]
tags: [resource, sdk, datamaster, abtest, backend-ops, analytics]
keywords: [Starlus, DataMaster, ABTest, topic, 测试集, 目标受众, 集成测试, min build, enter_time_ms, ClearRuntimeCache, 标准事件, 实验审核, 曝光]
related:
  - "[[GLO-08-datamaster-user-properties|GLO-08]]"
  - "[[ADR-071-datamaster-topicid-is-params-key|ADR-071]]"
  - "[[RES-012-regional-network-lines-and-ru-playbook|RES-012]]"
---

# RES-017 · Starlus DataMaster 后台操作与实验对接

> 具体控制台地址、API 域名、AppId/AesKey 与平台方联系人属内部接入信息，见 DataMaster 内部包手册 `com.solotopia.nova.framework.sdk.datamaster.abtest/Nova/Doc/DataMaster后台操作手册.md`（该包不进公开仓），本条只沉淀平台规则与对接知识。

## 平台模型

DataMaster 是平台方 Starlus 提供的「客户端配置 + A/B 实验分流 + 报表」平台：策划在 Web 控制台建主题（topic）、参数、实验和分组并发布；客户端启动先跑包内默认配置，登录后拉取本玩家被分到的方案，真实曝光时打点、行为事件上报；服务端负责正交分桶，客户端只消费自己拿到的值。

- 测试、正式两套独立环境（独立控制台与 API 域名），由客户端 `DevelopMode` 选择；正式控制台有显著环境标识，操作前先确认环境。
- API 配置拉取与事件上报均有主备两个域名（主域 CloudFlare DNS、备域 AWS 托管），弱网地区 DNS 故障时主备轮换兜底；两域同一套服务，按 app_id 去重。域名写死在原厂 SDK 内，非服务端下发。
- 每个游戏一个 app；app_id 测试/正式相同，AesKey 测试通用、正式独立，由平台方提供，禁止写入文档或外发。

## 账号、权限与审核

- 控制台用公司邮箱登录，首次登录后由平台方按「app + 环境」授权才能看到工作台；新增成员需提供中文名、邮箱、目标 app 与环境。
- 重要配置有内部审核机制：A 操作、B 审核；2 人以上有权限时任意另一人审核即可，1 人可自审，平台方不参与审核。
- 已面向用户的配置不可撤销：可停止测试、让用户出组，但 topic 与参数永久保留。

## 实验配置与发布流程

1. **用户属性 Schema**：`app_version`、`install_time`、`country_code` 为内置属性（实验/切片绑定），其余按项目自定义，优先复用既有命名。
2. **建 topic 与参数**：命名带功能与默认语义（如 `sfx_default_open`）；经验上开关类参数用数字（浮点）而非 bool 建模，便于扩展；没实现的参数不要混进交付给程序的配置。
3. **导出默认配置 JSON** 给程序打进包；无实验时取值优先级为「线上默认值 > 包内默认值」。
4. **建实验**：测试集 + 目标受众（如 DNU、版本区间、国家）+ 各 case 流量比例。受众命中只是「可能进组」；不同 topic 之间交叉进组、互不影响，同一 topic 的多个测试才争抢用户。
5. **集成测试**：在「实验设备」页签按客户端上报的 device_id 加设备，强制下发指定 case 值。**测试集最低版本（min build）规则：必须用等于最低版本的包来测**，用更高版本的包会判无效（无法保证低版本包含该功能）；高版本用户符合受众仍正常进组，不受影响。正式链路用正式包测。
6. **审核 → 发布**：所有配置必须点「发布」才对客户端生效，草稿/未发布实验下玩家只拿 topic 默认值。已发布测试可编辑项有限（流量占比、人数、天数、名称、描述）。
7. 只发布、不开测试/不全量时，线上玩家不受影响。测试环境没有报表，报表仅正式环境提供；测试设备在报表中自动排除。
8. 排查「某设备为什么拿到这个值」：控制台「实验设备」页签可查看每次请求的配置记录与每个 topic 的返回原因（默认/实验/切片）。

## 客户端关键规则

- 分流推荐用 uid（支持账号迁移），device_id 用于集成测试；同一设备换 uid 在 uid 分流下算不同用户。
- 必传 `install_time`（首次安装毫秒时间戳），缺失会导致留存等报表错乱；`app_version`（`major*1_000_000 + minor*1_000 + patch`）同为拉取必传；`platform` 报表维度传字符串 `"Ios"`/`"Google"`，不传数字（口径见 [[GLO-08-datamaster-user-properties|GLO-08]]）。
- 读参 topic 名取服务端 `response.Params` 的字典 key，不是 `experiment.topicId`（见 [[ADR-071-datamaster-topicid-is-params-key|ADR-071]]）。
- **进组粘性**：服务端返回 `enter_time_ms` 后客户端后续请求会声明已进组，组存在即留在原 case。模拟新设备/重新分桶必须「换新 uid + `ClearRuntimeCache()` 清运行缓存」同时做，只换 uid 会被旧进组信息钉在原组。
- 曝光必须打在玩家真正接触实验功能处，通常每实验一次；曝光时点错误会使实验数据失效。
- 主备重试只覆盖当次逻辑请求，不是离线队列；进程退出不保留待发事件。

## 事件与报表

- 事件必须先在后台定义，未定义事件服务端不接收；建议用 DM 专用事件而非全量业务埋点，**每个事件最多 1 个参数**（指标按 sum/avg 计算）。
- 平台方默认标准事件 19 个：dm_app_launch / dm_app_close / dm_heartbeat（建议 30s，参数在线秒数）/ dm_level_start / dm_level_win / dm_level_fail / dm_lv_reveive / dm_fail_window / dm_item_got / dm_item_use / dm_ad_reward_imp / dm_ad_inter_imp / dm_ad_banner_imp / dm_rev_ad_reward / dm_rev_ad_inter / dm_rev_ad_banner / ad_reward_ecpm / ad_inter_ecpm / rev_iap；收入与 eCPM 参数单位为美元。
- 首个 dm_app_launch 通常发生在登录前、没有 player_id，属正常；要看 LTV 必须上报广告收入与内购收入事件。

## 常见坑

| 现象 | 处理 |
|---|---|
| 发布后仍一直拿到默认值 | 确认实验已发布；受众字段齐全（install_time/app_version/country_code）；清旧进组信息（换 uid + ClearRuntimeCache） |
| 集成测试提示无效 | 实机包版本必须正好覆盖测试集最低版本，或修改测试集版本条件 |
| 配置改了客户端不变 | 必须发布；客户端下次拉取才生效 |
| 收不到事件 | 事件未先定义；测试环境无报表；app_id 是否用成了联调样板 app |
| Cannot resolve destination host 高发 | 弱网 DNS 失败，确认使用含 AWS 备用域名的原厂 SDK 1.0.2 及以上（参见 [[RES-012-regional-network-lines-and-ru-playbook|RES-012]] 主备线路思路） |
