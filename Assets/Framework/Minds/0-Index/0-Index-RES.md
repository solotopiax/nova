---
title: Nova RES 索引（Layer 1）
auto_generated: true
---

# Nova Knowledge Base — RES 索引

> **本索引由 Nova 开发仓生成。** 标题、摘要和分类来自各条目的 Markdown。维护入口见 [Minds 工作指引](../AGENTS.md#默认写入策略)。

按问题查找相关标题或摘要，再打开命中的 Markdown 正文。

## ai-collab

- [RES-01-karpathy-llm-wiki Karpathy LLM Wiki — 持久复利知识库范式](../3-Resources/RES-01-karpathy-llm-wiki.md) — Karpathy 的 LLM wiki 方法摘要与 Nova 借鉴点

## external

- [RES-002-unity-addressables-tutorial Unity Addressables 教程](../3-Resources/Unity/RES-002-unity-addressables-tutorial.md) — Addressables 入门与 Nova 对照整理稿
- [RES-003-unity-yooasset-tutorial Unity YooAsset 教程](../3-Resources/Unity/RES-003-unity-yooasset-tutorial.md) — YooAsset 3.0.5 热更与 Host 模式指南
- [RES-005-psd2ugui-internal-upm-migration PSD2UGUI 商业插件内部 UPM 改造与升级重放记录](../3-Resources/RES-005-psd2ugui-internal-upm-migration.md) — PSD2UGUI 内部 UPM 改造与升级重放依据
- [RES-006-tengine-source-comparison TEngine 源码对比与 Nova 借鉴评估](../3-Resources/RES-006-tengine-source-comparison.md) — TEngine 借鉴取舍、可选落地与原生能力纠偏
- [RES-007-acquisition-and-analytics-platforms AppsFlyer 安装归因、数数数据验收与 Google Ads 转化](../3-Resources/RES-007-acquisition-and-analytics-platforms.md) — 安装归因如何进入数数、内购转化如何回传广告平台
- [RES-008-store-billing-and-release Google Play 与 App Store 的交易确认和上架验收](../3-Resources/RES-008-store-billing-and-release.md) — 交易确认、沙盒与首审，退款和订阅通知仅更新订单、不收回权益
- [RES-009-tools-admin-private-api-authentication Tools-Admin 私有接口鉴权与脚本长期调用](../3-Resources/RES-009-tools-admin-private-api-authentication.md) — 私有接口的登录、会话续期、授权边界与脚本接入
- [RES-010-taiji-v2-server-revenue-reporting 太极 Taiji v2 服务端统一收入上报](../3-Resources/RES-010-taiji-v2-server-revenue-reporting.md) — 广告和内购收入的上报分工、规则版本与流水排查
- [RES-011-game-studios-gameplay-validation Claude Code Game Studios 的 Codex 兼容性与玩法验证方法](../3-Resources/RES-011-game-studios-gameplay-validation.md) — 工作流移植、69 张品类卡、需求验收与实际覆盖边界
- [RES-014-thirdpay-server-order-lifecycle ThirdPay 网页支付服务端业务契约](../3-Resources/RES-014-thirdpay-server-order-lifecycle.md) — 下单取价、渠道通知、验单发货窗口与客诉补单
- [RES-015-max-mediation-and-ad-unit-delivery 广告聚合与 MAX 多档广告单元配置下发](../3-Resources/RES-015-max-mediation-and-ad-unit-delivery.md) — 同一版位如何分档竞价、兼顾填充并在线下发顺序
- [RES-016-mobile-platform-status-pages Apple 与 Google 移动平台官方服务状态页](../3-Resources/RES-016-mobile-platform-status-pages.md) — 支付、推送、登录或广告异常先核实平台事故，再查自身链路
- [RES-017-starlus-datamaster-console Starlus DataMaster 后台操作与实验对接](../3-Resources/RES-017-starlus-datamaster-console.md) — AB 平台后台、审核发布、集成测试与事件报表规则

## network

- [RES-004-login-third-party-bind-server-contract 登录与三方绑定服务端业务契约](../3-Resources/RES-004-login-third-party-bind-server-contract.md) — 登录绑定、顶号、裁决验证码与两种删号的数据去向
- [RES-012-regional-network-lines-and-ru-playbook 分地区网络线路与俄罗斯区域落地方案](../3-Resources/RES-012-regional-network-lines-and-ru-playbook.md) — 分地区双线路、俄区专用域名落地与框架待补能力
- [RES-013-gamesave-server-boundaries 云存档 GameSave 的服务端处理边界](../3-Resources/RES-013-gamesave-server-boundaries.md) — 存档并发裁决、全量替换与备份能力的服务端边界
- [RES-018-server-client-api-collaboration 新增前后端接口（新网络 Kit）的协作约定](../3-Resources/RES-018-server-client-api-collaboration.md) — 服务端约定 proto 契约、联调、字段兼容与错误码号段
- [RES-019-server-entry-and-web-tools-service 服务端入口形态与内部 Web 工具的新服务接入决定](../3-Resources/RES-019-server-entry-and-web-tools-service.md) — 网页工具用独立子域名与服务，Game 入口网关待确认
- [RES-020-appcustomconfig-remote-delivery GM 后台 AppCustomConfig 远端自定义配置下发契约](../3-Resources/RES-020-appcustomconfig-remote-delivery.md) — 一份 key 一份 value 原样透传不校验、仅版本/平台/渠道/国家四维灰度、无 UID/比例灰度、改动约 1 分钟加下次冷启动到达
- [RES-021-gamerank-server-boundaries 排行榜 GameRank 的服务端处理边界](../3-Resources/RES-021-gamerank-server-boundaries.md) — 固定 AppAesIV 每 App 一套后台生成、限流走 HTTP200+业务码1600 非 429、channel 保留协议字段但服务端不分渠道榜
- [RES-022-server-time-and-clock-responsibility 服务器时间口径与防改本地时间的责任边界](../3-Resources/RES-022-server-time-and-clock-responsibility.md) — timestamp 每响应回填可直接当权威钟；活动时间以服务器钟为准但裁决全在客户端业务侧，服务端不兜底、不校验钟偏
- [RES-023-gamerank-dual-response-code 排行榜两套返回码与 solar/nova 协议兼容](../3-Resources/RES-023-gamerank-dual-response-code.md) — 服务端通用模块双兼容 solar/nova；Nova(app_id≥1000) 只取外层 code，error_code=100 是 Tiny(<1000) 兼容字段必须忽略
- [RES-024-backend-automation-forms-gm-cli-config-pipeline 后台运营与研发自动化的形态分层](../3-Resources/RES-024-backend-automation-forms-gm-cli-config-pipeline.md) — 配置自动化走业务规则/导表、玩家数据现阶段走鉴权 GM 且写不对外、通用 CLI 不提前建；重度配置才上导表-CI/CD-分发-reload 链路
- [RES-025-fcm-push-token-delivery-boundary FCM 推送 token 生命周期、UID 绑定与跨账号内容边界](../3-Resources/RES-025-fcm-push-token-delivery-boundary.md) — 登录上报一次即可；多设备顶号、同机切号旧绑定残留，当前 payload 无个人信息暂不改造，放账号特定内容前先补解绑
- [RES-026-conditional-mail-delivery-and-eligibility-trust 条件邮件的上送资格信任边界、投递窗口与无推送语义](../3-Resources/RES-026-conditional-mail-delivery-and-eligibility-trust.md) — 门槛只信客户端上送值不复核、不回溯不补投、过期按投递+保留天数、无主动推送；高价值奖励不得只挂可伪造门槛
- [RES-027-third-party-login-openid-trust-boundary 第三方登录 openID 轻量信任模型与凭据边界](../3-Resources/RES-027-third-party-login-openid-trust-boundary.md) — 服务端当前只认客户端上送 openID、不二次校验平台票据，GM 不录登录密钥；平台物料/Nova 字段、测试正式一套口径、登录与 GameBind 分离


---
_共 27 条，分布于 3 个 category。_
