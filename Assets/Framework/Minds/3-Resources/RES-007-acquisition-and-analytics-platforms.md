---
id: RES-007
title: AppsFlyer 安装归因、数数数据验收与 Google Ads 转化
summary: 安装归因如何进入数数、内购转化如何回传广告平台
category: external
type: resource
status: active
date: 2026-12-08
source: 平台官方文档、投放接入团队 2026-12-07 确认与 Nova SDK 源码
author: Nova team
aliases: [投放归因与转化对账, TE 后台验收]
keywords: [AppsFlyer, lookback, 再营销, ThinkingData, OpenAPI, GA4, Google Ads, 关键事件, 受众, Push API, te_ads_object, user_setOnce, SRN, SKAN, 付费出价, report-tga, tga_distinct_id, user.bind, 支付服务端事件, 客户端直报为准, custom_data, Custom Data, setAdditionalData, 消息字段勾选, Select All, sdk-v3-event, afpush_install, S2S空数据, 历史回填, organic空media_source]
tags: [resource, sdk, analytics, attribution]
related:
  - "[[MOC-SDK]]"
  - "[[RES-010-taiji-v2-server-revenue-reporting|RES-010]]"
  - "[[ADR-063-tga-dual-cmd-channel-separation|ADR-063]]"
  - "[[PAT-148-ad-revenue-track-callback-boundary|PAT-148]]"
---

# RES-007 · AppsFlyer 安装归因、数数数据验收与 Google Ads 转化

## 同一天的安装数为什么不同

AppsFlyer 把首次启动记为安装时点；商店下载、广告互动与首次启动可以跨天。先固定应用、平台、时区和统计对象，再比较媒体触点、安装或安装后的事件。无合格触点可归为自然量。Android Install Referrer、设备标识匹配、受限制的概率建模和自归因媒体的回传各有适用条件。iOS 的聚合归因报告也不能直接逐行拼到玩家身份上。[AppsFlyer 归因模型](https://support.appsflyer.com/hc/en-us/articles/207447053-AppsFlyer-attribution-model)

检查某次触点时，按媒体源区分点击、曝光和互动类型，再读该伙伴生效的回溯窗口。常规 referrer/ID 点击默认 7 天，适用的普通曝光 ID 匹配默认 24 小时；指定非自归因伙伴的深度互动点击或观看另有窗口。超过某次触点的窗口后，还需查有无其他合格触点。[AppsFlyer 回溯窗口](https://support.appsflyer.com/hc/en-us/articles/208338403-Set-up-lookback-windows)

同一设备卸载后再装，先查再归因窗口（默认 90 天）和是否有合格再营销互动。已安装应用被唤回是再互动；卸载后通过再营销重装可构成再归因。窗口内普通重装可能没有一条新安装。[再归因窗口](https://support.appsflyer.com/hc/en-us/articles/115002587066-Set-up-re-attribution-window) · [再营销归因](https://support.appsflyer.com/hc/en-us/articles/207033786-Retargeting-attribution-guide)

## 数数的实时数据、验收与看板

1. **埋点方案**先写清触发动作、上报端、事件名以及属性类型。一次行为查事件记录，玩家当前或首次状态查用户属性；未登录样本可按访客 ID 查，登录后用账号绑定核对同一玩家。Nova 的数数采集与游戏服绑定分别取证。[[ADR-063-tga-dual-cmd-channel-separation|数数双通道设计]] · [TE 埋点方案](https://docs.thinkingdata.cn/ta-manual/v4.0/user_guide/data/plan/plan.html)
2. **数据调试与验收**先用一次可复述的动作，在正确项目的「实时数据」按事件与身份查单条 JSON。TE v4.2 的实时入库仅保留最近 1000 条展示，错误统计另有页面和采样口径。随后把已入库数据与埋点方案比对，查漏报、属性类型和覆盖率；再到上报统计、漏斗或看板查量级。[实时数据](https://docs.thinkingdata.cn/ta-manual/v4.2/user_guide/data/realtime.html) · [数据验收](https://docs.thinkingdata.cn/ta-manual/v4.0/user_guide/data/validation.html)
3. **角色与 Open API**看不到看板或分群时先核项目成员身份、角色与资产共享范围。需要复核跨天趋势时，在有权限的目标项目用只读查询，固定项目时区、日期分区、事件及账号或访客维度。官方异步 SQL 流程依次提交查询、轮询任务状态、按页取结果。[角色管理](https://docs.thinkingdata.cn/ta-manual/v4.2/user_guide/project_settings/project_permissions/project_role.html) · [数据自定义查询 API](https://docs.thinkingdata.cn/ta-manual/v4.0/technical_document/open_api/data_api.html)

## Firebase 事件怎样用于 Google Ads

- **采集事件。** Analytics DebugView 可按调试设备查看上报的事件及参数。广告曝光收益使用 `ad_impression`，价值与币种分别看 `value`、`currency`。[DebugView](https://firebase.google.com/docs/analytics/debugview) · [广告收益采集](https://firebase.google.com/docs/analytics/measure-ad-revenue)
- **创建转化。** 关联 GA4 媒体资源与 Google Ads 后，可从 Analytics 关键事件创建 Ads 转化动作。支持从普通事件创建的入口会同时将其标为关键事件。采集到事件、创建转化动作和选择广告系列的出价目标是不同操作。[Firebase 与 Google Ads](https://firebase.google.com/docs/ads) · [从 Analytics 建立 Ads 转化](https://support.google.com/analytics/answer/10632359)
- **受众。** GA4 依据事件和用户属性定义受众。向关联的 Ads 账号提供受众还受个性化广告设置影响。[GA4 受众](https://support.google.com/analytics/answer/9267572) · [广告个性化设置](https://support.google.com/analytics/answer/9626162)

## 范围与 Nova 接口

上述定义来自 AppsFlyer、ThinkingData、Firebase 和 Google Analytics 官方文档。客户端多目标上报见[一次事件的多个接收方](../../Docs/Runtime/Modules/SDK/Plugins/Tracking/ITrackPlugin.md#一次事件的多个接收方)。各适配包按[已安装包定位方法](../../Docs/Runtime/Modules/SDK/INDEX.md#sdk--kit-包文档发现)读取。

| 包名 | 包内排查入口 |
|---|---|
| `com.solotopia.nova.framework.sdk.appsflyer` | `Nova/Doc/AppsFlyerPlugin.md#首启没有归因或账号对不上` |
| `com.solotopia.nova.framework.sdk.tga` | `Nova/Doc/TGAPlugin.md#采集事件与登录绑定分别排查` |
| `com.solotopia.nova.framework.sdk.firebase` | `Nova/Doc/FirebasePlugin.md#分析事件与推送分别排查` |

[[MOC-SDK]] · [[PAT-148-ad-revenue-track-callback-boundary|广告收益回调口径]]

项目通过太极上报收入时，先按 UID 查服务端打点流水，再到目标平台核对入库。[[RES-010-taiji-v2-server-revenue-reporting|太极收入规则与投递状态]]

## 2026-12-08 · 归因入库与内购出价分别走哪条链

**AppsFlyer → 数数。** 接入团队确认，AppsFlyer 完成归因后，通过 Push API 2.0 向数数 TE 的项目数据源推送。AppsFlyer 后台启用 Push、勾选 Install 和约定的消息字段是项目接入规范。客户端收到首次归因回调和 TE 后台收到同一次安装是两个观察点。Nova 在 AppsFlyer 启动前设置数数访客 ID 为 Customer User ID；核对账号关联时另看 `custom_data.ta_account_id`。[数数 AppsFlyer Push API 配置](https://docs.thinkingdata.cn/ta-manual/latest/user_guide/data/thirdparty/thirdparty_appsflyer/thirdparty_appsflyer_push_api.html)

数数把媒体、推广活动等归因字段映射到独立的 `te_ads_object.*` 属性，例如 `te_ads_object.media_source`。业务普通自定义属性与它们分别存储。项目将来源事件限定为 `install`，使用 `user_setOnce` 保留首个归因值。遇到报表暂时对不上，先核对发生和入库时间：自归因渠道（SRN）的回传可能晚到，iOS SKAdNetwork（SKAN）的聚合结果也有延迟和粒度限制。持续缺失再沿 TE 接收记录、用户识别和属性映射核对。

**AppsFlyer → Google Ads。** 投放接入团队确认，这批项目的大部分内购付费转化由 AppsFlyer 通过服务端渠道事件回传给 Google Ads 用于出价。该路径未另行使用 GA4 的购买关键事件做付费出价。团队所称「2.5 买」和「3.0 买」对应太极两种收入规则，分别上报阈值整倍数和本轮累计快照。具体广告系列的事件映射仍以对应后台配置为准。[[RES-010-taiji-v2-server-revenue-reporting|太极收入规则及金额]]

**客户端核对。** 当前 IAP 的 `nova_iap_*` 经通用埋点接口交给数数；在这里对照的两条客户端链路中，Firebase 接收 MAX 的 `ad_impression`，没有从 IAP 通用事件接收购买收入。这一结论限于客户端发送链，太极可另行从服务端向选定平台上报。[一次事件的多个接收方](../../Docs/Runtime/Modules/SDK/Plugins/Tracking/ITrackPlugin.md#一次事件的多个接收方)

## 2026-12-08 · AppsFlyer 的购买事件由谁上报

服务端同事确认，线上 AppsFlyer 后台的内购付费事件由游戏服通过 AppsFlyer S2S API 上报。客户端接收归因回调，支付流程把 `nova_iap_*` 发给数数，业务发货后不再直接发送 `af_purchase`。沿用这套买量链路的新游戏应保留服务端单一购买事件来源，避免同一笔内购在两端各计一次。

Nova 的 AppsFlyer 适配器也提供通用 `TrackEvent` 能力。核对当前 IAP 与归因接线，没有发现购买流程调用 `validateAndSendInAppPurchase` 或启用原厂 6.18.1 随附的 Purchase Connector。**待服务端配置确认**的是购买金额和币种：`af_revenue`、`af_currency` 使用商店本地币还是先折算为美元。太极收入规则中的美元口径不能回答这个问题。[[RES-010-taiji-v2-server-revenue-reporting|太极收入规则]] · [客户端埋点接收方](../../Docs/Runtime/Modules/SDK/Plugins/Tracking/ITrackPlugin.md#一次事件的多个接收方)

## 2026-12-09 · 普通业务事件只信客户端直报，服务端仅补支付事件

云端服务器团队确认了数数（TGA）普通业务事件的服务端边界：

1. 客户端登录成功后经 `/v1/user/report-tga` 上报的 `tga_distinct_id`、`tga_account_id`，用于服务端 S2S 打点时的身份对齐（数数 user.bind / account_id 体系），让服务端事件能并到同一个人。（**2026-12-10 更正**：服务端实际并不调用数数 user.bind，收到后仅把两个标识存到该 UID 记录的对应字段，详见下文「2026-12-10」小节）
2. 游戏服自己向数数上报的业务事件，除太极收入这条独立通道（见 [[RES-010-taiji-v2-server-revenue-reporting|RES-010]]）外，**只有「支付」类会产生服务端事件**；其余业务事件一律没有服务端补报。
3. 普通业务事件完全以客户端 ThinkingAnalytics SDK 直报为准，服务端不做任何校正或补报：客户端丢包、打错数就是错了，没有服务端兜底。
4. 数据核对口径：只有支付类事件可能在服务端还有一份可交叉验证；其他普通事件只信客户端一路。普通事件数据异常时，排查方向放在客户端（埋点触发、网络、distinct_id 关联），不要到服务端找补报。

## 2026-12-10 · report-tga 只存不绑，服务端不调数数 user.bind

云端服务器团队进一步明确了 `/v1/user/report-tga` 的服务端处理（同时是对上一节第 1 条「身份对齐」说法的更正）：

1. 服务端收到 `tga_distinct_id`、`tga_account_id` 后，**只是把值写进数据库中该 UID 记录对应的字段，其余什么都不做**——根本不调用数数 user.bind，也不维护访客 ID 与游戏 UID 的绑定/映射关系。
2. 因此「每次登录都绑还是仅首次绑」「绑定失败如何重试补报」「一个访客 ID 先后对应多个 UID 怎么处理」这些问题都不存在；客户端每次登录成功上报一次，服务端按最新值覆盖存储，空串不更新由客户端 `EnableIdentifierReport` 开关与空值逻辑保证。
3. 服务端补支付类服务器事件（见上一节）时，身份字段应是直接读取该 UID 记录里存下的两个标识随事件带给数数，没有额外的绑定动作；这一尾点已请服务端顺手确认，未回复前不据此扩展结论。

排查含义：数数后台看不到账号与访客的绑定关系时，不是绑定失败或时机不对，而是这条链路本来就只做字段存储；身份关联以客户端 SDK 的账号设置和服务端支付事件携带的标识为准。

## 2026-12-10 · Push API 漏勾 Custom Data 让 S2S 归因全年空（Pets 案例）

**案例事实。** Pets Harbor 安卓（AppsFlyer server_app_id 90）业务归因查询接口长期返回空 `{}`，服务端归因写入表全年无记录。客户端在 `AppsFlyer.startSDK()` 之前已正确调用 `setCustomerUserId` 与 `setAdditionalData(ta_distinct_id / ta_devices_id / app_id)`，时序和字段都对，客户端无责。根因在 AppsFlyer 后台该应用的 Push API 端点：「消息必须包含的字段」只留了必选项，**漏勾 Custom Data（Customer User ID、App Version、SDK Version 同理）**。Push API 只回传端点里勾选的字段，没勾 Custom Data，安装回调里就不带 `custom_data`；自研接收服务解析不到关联字段，写库前直接丢弃，下游归因查询因此恒为空。其他应用端点勾了这些字段所以正常——这是「新建应用时就该勾、漏勾了」的后台配置问题，不是 SDK、客户端或归因延迟。

**接入硬规范（每个应用都要；安卓 / iOS / 测试服各自的 server_app_id 端点分别配置）。**

1. 新建 AppsFlyer 应用先在 Push API 端点把消息字段 Select All，至少含 Custom Data、Customer User ID、AppsFlyer ID、App Version、SDK Version；
2. 客户端在 startSDK 前 `setCustomerUserId` + `setAdditionalData`（ta_distinct_id / ta_devices_id / app_id；需要服务端账号关联时再带 ta_account_id）；
3. 上线后用一台全新设备走一次安装，确认接收服务落库、归因查询接口非空，再放量。

**排查路径。** 归因接口返回空时，先分清是请求报错还是查无数据；再沿 `AF 安装回调 → 接收服务（sdk-v3-event 解析 custom_data）→ 归因写入表（afpush_install_<server_app_id>）→ 读取服务（tiny-game-lable，/en/user/attribute）` 逆向定位，并与一个正常应用的原始回调对比是否带 custom_data，可快速区分「单应用后台漏配」与「代码缺陷」。

**两个易混点。**

- 自然量（Organic）时 AppsFlyer 官方返回的 media_source 本就是空字符串，属正常，归一口径看 `te_ads_object.media_source`，不要误判成故障；业务自定义的 `af_media_source` 与官方 `te_ads_object.media_source` 两套字段口径要和数据侧统一。
- 补勾字段**只对生效后新产生的安装回调有效、不回补历史**；老设备要恢复归因只能卸载重装触发新安装回调，或从 AppsFlyer 后台导出安装数据做历史回填。AF 不区分测试与正式环境，多个 server_app_id（如安卓 90 / iOS 91 / 测试 124）端点要分别勾，容易只勾一个漏其他。

来源：2026-12-10「AF归因问题」群嬴政、凌治、陶侃、沐月联合排查（客户端 AFHelper.cs、AF 后台 Push 字段配置截图、勾选后回调与写库验证）。

## 2026-12-16 · `nova_test` 只是用户属性、与 TGA SDK 模式解耦；标签客户端接口暂不预留

1. **测试标记与 SDK 上报模式是两层相互独立的机制。** `nova_test` 来自 TGA 配置 `IsTestUser`，初始化时作为普通用户属性上报，供 TGA 后台过滤、分群与看板使用；它不会改变 TDA SDK 的 `Normal / Debug / DebugOnly` 工作模式，二者没有联动：置 `nova_test=true` 不会自动切到 Debug 测试数据流，Debug 模式也不必然带上 `nova_test`。看板混入测试数据时，应分别核查端上 SDK `Mode`、`nova_test` 属性取值与后台看板/分群过滤条件。框架配置字段默认值与是否存在构建期卡口以当前代码和项目出包流程为准：框架仓不做构建期自动改写，已见在研业务工程正式配置为关闭，但是否有统一发布检查项尚未确认，不能假设发版必被自动拦截。
2. **标签/人群客户端接口现阶段不预留。** 自研统一标签系统尚未立项，未来做多深（含现有标签后台使用 UI 是否优化）未定；在方案定型前，Nova 不提前抽象标签拉取或按标签控制功能/展示的接口，避免过度设计。客户端维持 TGA 用户属性与事件上报现状（框架属性加业务自定义属性），人群计算、分群与消费在 TGA + 服务端/运营侧闭环。触发重评的时点是标签系统正式立项，且明确需要端上拉取标签/人群或按标签驱动功能、展示或新增专门上报字段；届时走框架方案评审。


## 2026-12-24 · AF 购买 S2S 金额、幂等与退款口径

服务端与数据同学在对接群确认：

1. AF 购买事件的收入金额统一折算为 **USD** 上报（`af_revenue`/`af_currency` 口径），不上报玩家本地币或渠道结算币种。
2. 支付回调重试、主动补报等场景，服务端按**渠道订单号**做幂等去重，避免同一笔购买在 AF 重复计收入。
3. **拒付（chargeback）没有回调**，上报的购买事件均来自支付成功；**退款/撤销不补传负数 `af_revenue`，也不另发撤回事件**，AF 侧购买事件保留为正向收入。数据仓库或投放看板是否另行做退款/ROI 冲正未在本次确认，不归到客户端或支付 S2S 事件链路上处理。
