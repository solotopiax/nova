---
title: Nova 知识层维护日志
date: 2026-06-05
---

# Nova 知识层维护日志

本文件只记录 `Docs / Minds` 的结构治理动作。  
它不是会话记录，不是实现说明，也不是工具运行日志。

旧版明细记录已归档到：

- [4-Archives/Records/0-Log-legacy-2026-06-05.md](../4-Archives/Records/0-Log-legacy-2026-06-05.md)

## 记录原则

- 只记结构变化
- 一条只说“改了什么、影响什么”
- 当前实现细节仍回到 `Docs + 源码`

相关入口：

- [Minds 总索引](0-Index.md)
- [审计归档索引](../4-Archives/Audits/INDEX.md)
- [Minds 全量治理审计（2026-06-08）](../4-Archives/Records/2026-06-08-minds-audit.md)

## 2026-06-05

### docs-minds-decouple

- `Docs` 收敛为当前代码事实层。
- `Minds` 收敛为长期知识层。
- 两层不再混写。

### active-layer-cleanup

- `2-Areas` 正文去除旧协作栈语义，回到 Nova 本体知识。
- 历史协作材料统一视为归档背景，不再作为默认入口。

### index-rewrite

- `0-Index` 全部改为极简导航页。
- `ADR / PAT / GLO / MOC / RES / Terms` 入口统一按“先缩范围，再读正文”的方式组织。

### keyword-index-rebuild

- `_keyword-index.json` 按当前活跃知识层重建。
- 索引关键词与现行 `2-Areas / 3-Resources` 对齐，减少旧术语残留对预查命中的干扰。

### moc-navigation-refactor

- `MOC-Pipify / App / Procedure / Config / Network / SDK` 重写为导航型图谱。
- 删除旧版说明书化正文、工具化叙述与过时接口描述，保留模块边界、入口与下钻关系。

### moc-runtime-systems-refactor

- `MOC-Persist / Prefab / Debug / Vibrate / ObjectPool / Sound / Localization` 继续重写为导航型图谱。
- 补齐与当前代码一致的公开入口、启动期旁路、停止/释放边界与运行时例外口径。

### moc-density-pass

- 对 `Config / Procedure / App / Manager / Pipify / ObjectPool / Localization` 再做一轮高密度压缩。
- 保留架构边界与真实公开入口，继续删除重复解释、旧心智和半份手册式正文。

### moc-final-alignment-pass

- 对 `UI / Table / HybridCLR / Inspector` 做代码对照式校正。
- 修正旧 API 名称、旧路径、旧启动流程、错误依赖口径与过时导出入口，统一收敛为“导航型图谱”。

### workflow-active-layer-pass

- 对 `workflow / publish / sample` 活跃条目做去个人化、去工具化与去脚本步骤化收敛。
- 保留长期规则，删除个人标记、旧协作栈指针、特定命令步骤和过重 SOP 细节。

## 2026-06-08

### redundant-content-cleanup

- 将 `PAT-63 / PAT-81 / ADR-038 / ADR-044` 从活跃区迁入 `4-Archives`，保留取代关系与历史背景。
- 将 Unity 学习资料迁入 [3-Resources/Unity](../3-Resources/Unity/)，将旧协作 Canvas 迁入 [4-Archives/Collaboration/Canvas](../4-Archives/Collaboration/Canvas/)。

## [2026-06-11 21:44] index-rebuild | 0-Index/0-Index-{ADR,PAT,GLO,RES}.md 重建

扫 `ADR=49 / PAT=97 / GLO=6 / RES=3`；`PAT-139` 已进入 Layer 1 索引。

### active-layer-governance-pass

- 将 `ADR-019`、`PAT-100`、`MOC-Workflow`、`ExternalLinks` 移出活跃层；其中 `keyword-rebuild-suggestions-2026-05-24.md` 作为一次性自动建议表直接删除。
- [0-Index-MOC.md](0-Index-MOC.md) 补入 `MOC-App`，同时移除已归档的 `MOC-Workflow` 入口。

### frontmatter-normalization

- 扩充 Layer-1 合法 `category` 枚举以覆盖 `config / governance / upm / methodology / demo`。
- 批量修正超长 `summary`、缺失 `type`、遗留 `PAT-DRAFT` alias 和错误 wikilink，降低索引噪音。
- 生成逐项审计结果 [4-Archives/Records/2026-06-08-minds-audit.md](../4-Archives/Records/2026-06-08-minds-audit.md)，固化当前 258 篇 Markdown 的保留/优化判定。

### index-rebuild

- 重建 Layer 1 索引与 `_keyword-index.json`；扫 176 篇笔记，`prelookup_keywords` 459 条，`moc_index` 21 条，待补 keywords 0 条。

### legacy-draft-normalization

- [4-Archives/Inbox-Legacy](../4-Archives/Inbox-Legacy/) 下 3 篇 PAT 草稿统一改为归档态，删除 `session_id`、hook 尾注与来源对话摘录。
- 保留可复用规则，避免归档层继续混入会话残留。

### resource-pass-finalization

- `RES-01` 改写为方法摘要页，删除旧协作栈逐条映射。
- `Unity_Addressables_教程` 与 `Unity_YooAsset_教程` 补入使用说明与速览，清理正文顶部的会话化表述。

### final-verification

- 重新执行 `rebuild_index.py --check-bloat`，Layer-1 frontmatter 与索引体量均通过。
- 重新执行 `rebuild_keyword_index.py --write --quiet`，当前 `_keyword-index.json` 为 `450` 条关键词。
- 执行 [.agents/skills/nova-obs/tests](../../../../.agents/skills/nova-obs/tests/) 共 `19` 项单测，全部通过。

### zero-link-scan

- 扫描 `Minds` 全部 Markdown 的双链关系后，零关联文件由 `15` 收口到 `4`。
- 新增 [4-Archives/Audits/INDEX.md](../4-Archives/Audits/INDEX.md)，并给 [0-Index.md](0-Index.md) / [0-Log.md](0-Log.md) 补历史入口，减少纯结构性孤点。
- 剩余 `4` 篇均为归档层孤岛：`PAT-100` 与 `Inbox-Legacy` 三篇历史草稿。

### zero-link-prune

- 删除零关联且已无现实检索价值的 `4-Archives/Collaboration/Patterns/PAT-100-base-filter-prefix-whitelist.md`。
- 当前零关联文件收口为 `3` 篇，均为 `Inbox-Legacy` 历史草稿，继续保留留底。

### glossary-moc-tightening

- 收紧 `GLO-04 / GLO-06 / MOC-App / MOC-Debug`，删除阶段性实现口吻，回到长期术语定义与导航边界。
- 活跃层继续保持“知识入口页”职责，不在 MOC / Glossary 中混入当前完成度和临时状态描述。

### moc-runtime-tightening

- 收紧 `MOC-Event / MOC-Table / MOC-Sound / MOC-Vibrate`，将半手册化表述收回为“入口 + 边界 + 去哪里继续看”。
- 统一把旧 `ADR-019` 的资源释放口径替换为当前 `ADR-042` 的 handle 语义入口。

### ui-pattern-tightening

- 收紧 `PAT-102 / PAT-103 / PAT-105 / PAT-117`，删除现场复盘口吻，改回通用 UI 规则表述。
- 同时将分类从 `inspector` 调整到更贴近实际的 `demo / runtime`，减少索引噪音。

### workflow-pattern-tightening

- 将 `PAT-119` 改名为去个人化的 `PAT-119-upm-private-fork-local-diff-marking`，主 ID 回到标准 `PAT-119`，旧别名继续兼容。
- 收紧 `PAT-120`，移除对归档协作规则的依赖，回到样例脚手架命名规则本体。

### review-pattern-tightening

- 收紧 `PAT-128 / PAT-129 / PAT-134`，补齐重置策略、判定输出和验证顺序，减少“只记事故不记方法”的风险。
- `PAT-125` 暂保留在 `optimize`，后续再按参考稿方式继续压缩。

### resource-doc-tightening

- 收紧 `MOC-Localization / MOC-ObjectPool / MOC-Persist / MOC-Asset / MOC-Prefab`，统一切到当前 `ADR-042` 句柄语义。
- 收紧 `PAT-28 / PAT-109 / PAT-111`，删除重复说明和未落地的演进注释。

### sop-tightening

- 收紧 `PAT-31 / PAT-32 / PAT-33`，去掉文档落点与来源说明里的重复语句，保留 SOP 本体。

### pattern-compact-pass-2

- 继续收紧 `PAT-30 / PAT-58 / PAT-59 / PAT-69 / PAT-70 / PAT-77 / PAT-79 / PAT-84 / PAT-87 / PAT-88`，删除重复适用场景、长篇复盘与迁移背景，保留可执行规则与反模式。
- 这一轮以 `redline`、`demo`、`review` 三类高噪音条目为主，进一步压缩长期知识层的说明性段落。

### adr-tightening-pass-1

- 收紧 `ADR-014 / ADR-015`，删除重复背景和过长后果说明，保留字段拆分、启动序列和接管契约。

### pattern-compact-pass-3

- 继续收紧 `PAT-109 / PAT-111`，把 UPM 文档目录与命名规则压成规则本体，删掉重复背景铺陈。

### adr-obsolete-background-pass-1

- 收紧 `ADR-020 / ADR-021 / ADR-022 / ADR-023 / ADR-024 / ADR-025`，删去大段背景、替代方案与验证描述，保留契约本体。
- 收紧 `PAT-16 / PAT-17 / PAT-23 / PAT-125`，把旧协作通道、归档守卫和增量下载模式压成规则本体。

### adr-workflow-tightening-pass-1

- 收紧 `ADR-026 / ADR-027 / ADR-028`，删除批锁复盘与 AOT 实验日志，保留运行时批处理、规则层禁用和 BuildPlayer 顺序契约。

## [2026-06-16 12:11] ingest | ADR-064 PlugPals 依赖检测与可选库三原则
起草并入库 ADR-064（editor）。确立可选库三原则：dependencies 权威不遗漏 / requiredLibraries 仅展示 / 宏交 asmdef versionDefines；PlugPals 改 registry 内存命中判缺库、命中自动配 scope 安装、未命中购买引导并中止、废弃宏注入机制。重建 0-Index-ADR + _keyword-index.json（461 keywords）。无 supersedes、无 MOC 精确匹配。

## [2026-06-17 18:40] direct-ingest | ADR-066 EDM 公共依赖与 OpenUPM 工程固定策略
直接入库 1 份 ADR-066（workflow）：EDM 经 OpenUPM 工程固定供给、scoped-registry 链须完整覆盖传递依赖、AppLovin 正确 registry（unity.packages.applovin.com/）、PlugPals 安装写顶层。跳过 Inbox 中转；rebuild-index + keyword（463 keywords）已收口。

## [2026-07-02 23:58] direct-ingest | ADR-067 登录/绑定/云存档三端职责分离
直接入库 1 份 ADR-067（arch）：login 只鉴权取 uid、bind 新建独立包只裁决归属（BindAsync/QueryConflictAsync/ResolveAsync）、数据覆盖交 save 业务层编排；删 login 的 BindResolveAsync/summary 字段/绑定错误码。跳过 Inbox 中转；rebuild-index 已收口。

## [2026-07-03 04:30] direct-ingest | ADR-068 + PAT-140 绑定分离后续
直接入库 2 份：ADR-068（runtime，网络业务失败响应也解析并携带业务体）、PAT-140（module，UPM 包依赖 vs sample 依赖边界）。跳过 Inbox；rebuild-index + keyword 已收口。

## [2026-07-03 05:10] direct-ingest | ADR-069 云存档跨用户查询
直接入库 1 份：ADR-069（module，PbNetGetGameDataReq 加 target_uid 支持按指定 uid 查存档，为空查自身，跨用户鉴权归服务端）。跳过 Inbox；rebuild-index + keyword 已收口。

## [2026-07-05 14:30] direct-ingest | cur-session 直接入库 2 份 + 补强 1 份
入库 ADR-070（EnabledSDKs 驱动非族 SDK 实例化）、PAT-141（第三方源目录只读），补强 PAT-33（启用口径演进 + 第三方只读指针）；跳过 Inbox；rebuild-index 已收口。

## [2026-07-06 16:30] direct-ingest | PAT-142 社交登录 Sample 接入 GameBind 配置闭环
直接入库 1 份：PAT-142（workflow），沉淀 Google/Apple/Facebook 等社交登录 Sample 接入 GameBind 时的独立绑定按钮、缓存第三方 ID、ConfigMaster/ConfigRuntime、EnabledKits、AOT metadata DLL、link.xml、Network JSON、Excel 源表和生成表属性同步清单；关联 ADR-067 与 PAT-140，跳过 Inbox，rebuild-index 收口。

## [2026-07-07 16:24] direct-ingest | cur-session 直接入库 4 份
入库 4 份（ADR-071 / PAT-143 / PAT-144 / GLO-08，DataMaster 二级标识错位 + 接入层补口 + 反射权宜 + 分流属性口径），跳过 Inbox 中转；rebuild-index 已收口。

## [2026-07-08 15:20] lint | obs-health 全量体检通过
跑 --validate-frontmatter + --rebuild-index + --check-bloat + 健康检查节；frontmatter 5 处 summary 超长已修（ADR-069/070/071、PAT-140、GLO-08 收敛到 ≤30 字）；Inbox 空、superseded 0、DRAFT 残留 0、短链 dangling 0、幽灵 stub 0；规模 ADR57/PAT102/GLO7/RES3/Archive77。

## [2026-07-13 19:47] direct-ingest | cur-session 直接入库 1 份
入库 PAT-145（UPM 发布先审真实安装链再判级联），明确 API 契约级联与安装兼容性级联必须分别审计，NovaSpark/Bootstrap → 顶层包 → 远端传递依赖须闭环验证；关联 PAT-13，跳过 Inbox 中转；rebuild-index + keyword 已收口。

## [2026-07-16 16:32] direct-ingest | cur-session 直接入库 1 份
入库 PAT-146（缓存 UniTask 完成结果保障启动重试），明确原始 UniTask 不可完成后重复消费、Preserve 只承诺完成后重复等待、并发等待需独立共享完成源与测试；关联 ADR-022，跳过 Inbox 中转；rebuild-index + keyword 已完成，既有 ADR-072 summary 超长待处理。

## [2026-08-05 10:55] direct-ingest | $nova-obs 体检后补 6 份 GLO
入库 6 份（GLO-10 YooAsset / GLO-11 HybridCLR / GLO-12 UniTask / GLO-13 ObjectPool / GLO-14 ReferencePool / GLO-15 Fsm，补充 lint data-gap-2.1 中的 6 项高频术语候选），编号自 GLO-09 续编，防重未命中；跳过 Inbox；rebuild-index + keyword 已收口。

## [2026-08-05 17:34] direct-ingest | PAT-150 Editor 多仓库渐进加载与变更就绪门
入库 PAT-150（editor），沉淀多仓库并发请求、按完成顺序渐进展示、半份数据期间禁用变更操作、保存时取消旧请求，以及“无存档填默认 / 有存档保留空值”的配置语义；双链关联 PAT-18、ADR-064 与 MOC-Inspector，跳过 Inbox，rebuild-index + keyword 已收口。

## [2026-12-08 11:48] direct-ingest | RES-012~015 服务端事实批量入库
直接入库 4 份 RES（network/external）：RES-012 分地区双线路与俄罗斯落地方案（CF/AWS 与华为云/腾讯云 EO、按登录响应 country 选组、七轮优化复盘、框架缺口与待确认冷启动选线）、RES-013 云存档服务端边界（顶号+先到先更新、full 整体替换不判版本、无快照、OSS 备份计划）、RES-014 ThirdPay 服务端契约（取价不锁价、渠道通知去重、最大验单次数、资金口径与客诉补单）、RES-015 MAX 多档广告单元配置下发；补强 RES-004（裁决 verify_code 预留未启用、客户端注销/GM 删号两套数据处置）、RES-008（订单永久留存与无扫单补单边界）、RES-007/010 与 PAT-148/167/171，ADR-083 回链 RES-012，MOC-Network 补 RES-012/013；0-Index-RES 重建至 15 条。来源为 2026-12-07/08 与中台服务端、网页支付及广告接入团队的确认与过程文档。

## [2026-12-09 09:45] direct-ingest | RES-016 移动平台官方服务状态页入库
入库 RES-016（external）：Apple 开发者系统状态页与 Google Play/Firebase/GCP/Ads 四个官方状态页，确立「线上支付、推送、登录、广告异常先核实平台侧事故，再查客户端与服务端」的排查顺序；支付排障手册 PaymentTroubleshooting.md 新增「先排除平台侧事故」小节并回链；0-Index-RES 更新至 16 条。来源为陶冶 2026-12-09 指定，链接经实测或官方支持页核实。

## [2026-12-09 15:05] direct-ingest | RES-017 Starlus DataMaster 后台操作与实验对接入库
入库 RES-017（external）：AB 平台模型、账号授权与 A 操作 B 审核、topic/参数/默认配置/受众分组/集成测试（min build 必须等于测试集最低版本）/发布/报表全流程、进组粘性（重测须换 uid+ClearRuntimeCache）、install_time/platform 口径、19 个标准事件与常见坑；公开条目严格脱敏，控制台地址、API 域名、AppId/AesKey 与平台方联系人只写进内部包手册。DataMaster 内部包 Nova/Doc 新增《DataMaster后台操作手册.md》并登记包 Doc/INDEX 表格与读法建议；双链 GLO-08、ADR-071、RES-012；0-Index-RES 更新至 17 条。来源为 2026-07～12 与平台方 Starlus 对接群 462 条记录及两份在线资料（L 组 AB 测试配置文档、平台标准事件表）。

## [2026-12-09 15:35] direct-ingest | RES-018 新增前后端接口协作约定入库
入库 RES-018（network）：新接口 proto 契约基本由服务端先起、现有测试环境可联调、pb 向前兼容只追加字段号且废弃号 reserved 永不复用、新模块错误码号段由服务端在前后端协议中统一分配；附客户端落地清单与三项未确认（服务端路由登记位置、正式上线次序、破坏性变更是否按 version 分版）。MOC-Network 补「先往哪看」指引；0-Index-RES 更新至 18 条。来源为 2026-12-09 与云端服务器团队在框架前后端对接群的确认。

## [2026-12-09 16:40] direct-ingest | RES-007/010 数数与太极两条服务端确认补强
补强两条 external 条目：①RES-010 新增「2026-12-09」小节并把跨链路去重从待确认改为已确认——太极 S2S=运营后台自配事件的独立通道，与客户端 AF/Firebase 插件直报不做跨链路去重、取数各看各的不相加，report_id 只管本链路重试幂等；Docs ITrackPlugin.md §13 同步翻转。②RES-007 新增「2026-12-09」小节——report-tga 的 tga_distinct_id/tga_account_id 用于服务端 S2S 身份对齐（user.bind/account_id），游戏服向数数只补支付类服务端事件（太极收入通道除外），普通业务事件完全以客户端 SDK 直报为准、无校正补报，核对只信客户端一路。均不新增 RES 编号，0-Index-RES 维持 18 条。来源为 2026-12-09 10:33/15:41 与云端服务器团队在框架前后端对接群的确认。

## [2026-12-10 10:35] direct-ingest | RES-019 服务端入口与内部 Web 工具接入决定入库
入库 RES-019（network）：网页物料配置工具等内部 Web 工具走新二级域名 + 独立新服务、做简单认证，不复用 Game 业务入口、不搬 10400/10007/10008 中间件与协议 AES；服务端路由/错误码总表暂无、项目尚未进入开发，新服务号段仍按 RES-018 由服务端统一下发。现网 Game 入口是否统一网关、入口层限流/熔断/灰度仍未确认，约定待网页物料专题会一起对齐。MOC-Network 补一条指引；0-Index-RES 更新至 19 条。来源为 2026-12-09 16:43 与云端服务器团队在框架前后端对接群的确认（om_x100b7ea504c460b4b07c221116eb7d5）。

## [2026-12-10 14:40] direct-ingest | RES-007/014 两条服务端确认补强
①RES-007 新增「2026-12-10 · report-tga 只存不绑」小节并回拨 12-09 小节第 1 条：服务端收到 tga_distinct_id/tga_account_id 仅写入该 UID 记录对应字段、不调数数 user.bind，无绑定时机/失败重试/访客一对多问题；支付类 S2S 事件身份直读存储字段的尾点待确认、不催。②RES-014 新增「2026-12-10 · payment_config 的 country 完全以客户端上送为准」小节并补 keywords：服务端不拿请求 IP/登录国家复核覆盖，IP 与商店地区不一致不判异常、不关 availability，国家一致性闸完全在客户端（Debug>登录锁定>商店地区>广告国家）。均不新增 RES 编号，0-Index-RES 维持 19 条。来源为 2026-12-10 10:39/11:38-11:43 框架前后端对接群 Kite、凌治确认。

## [2026-12-10 15:35] direct-ingest | RES-020 GM AppCustomConfig 远端配置下发契约入库
入库 RES-020（network）：一个 appid+key 一份 value、服务端原样透传不校验内容；只支持按请求头 app 版本/平台/渠道/国家四个固定维度条件下发（四维灰度），不支持 UID 白名单、不支持比例百分比灰度；后台改完约 1 分钟服务端生效，叠加客户端只启动拉一次、不轮询，玩家实际下次冷启动才拿到。区分构建期本地三维格 IKitConfig（无服务端下发）。MOC-Config「先往哪看」补一条；0-Index-RES 更新至 20 条。来源为 2026-12-10 14:50/14:53 框架前后端对接群 Kite 确认（om_x100b7e90f54568b4cfdbad2045027d5、om_x100b7e908a2f3cb4cfdb066a8f36025）。

## [2026-12-10 15:50] direct-ingest | RES-021 排行榜 GameRank 服务端处理边界入库
入库 RES-021（network）：GameRank 验收三点由 Kite 私聊逐条确认——①加密用固定 `AppAesIV`，**每个 App 一套固定值、在管理后台生成**，非每次随机、非全局一套，公共 Network 以 16 字节 UTF-8 Base64 写入 `Encoding-Aes` 头；②限流返回 **HTTP 200 + 业务码 1600**（非 HTTP 429），从 `NetResponse<T>.ErrorCode` 读，重试不读 `Retry-After`；③`channel` 仍由公共 Network 填、proto 保留字段，但排行榜服务端**不消费、不分渠道榜**，榜单维度只看后台榜单/期次/主体类型（玩家榜/公会榜），抖音 5/支付宝 6 服务端枚举未定义。MOC-Network「先往哪看」补一条；0-Index-RES 更新至 21 条；GameRank 包 `Nova/Docs/INDEX.md` 加密段补「每 App 一套后台生成」。与 [[ADR-078-privacy-aes-and-app-aes-separation|ADR-078]] 应用协议 AES 分域一致。来源为 2026-12-10 15:47 与中台服务器 Kite 的私聊确认。

## [2026-12-10 16:35] direct-ingest | RES-022 服务器时间口径与防改本地时间责任边界入库
入库 RES-022（network）：①每个业务响应都回填 `PbNetRespHeader.timestamp`（服务端权威钟毫秒），客户端直接用最近响应头 timestamp 即可、无需专门校时请求；②公司游戏绝大部分逻辑在客户端、活动服务器只下发配置，服务端只管"每条活动配置的时间比较以服务器时间为准"，不做未开始/已结束/跨日回跳等逐点裁决；③客户端拿服务器时间自行比对活动配置，业务若改用本机 DateTime.Now 就能被改本地时间钻空子——防改时间责任在客户端正确使用服务器时间，框架不强制消费、服务端不兜底；④验单/配置/加密层不校验客户端与服务器钟偏，钟偏离谱也不拦。MOC-Network「先往哪看」补一条；0-Index-RES 更新至 22 条。来源为 2026-12-10 15:39/15:42 框架前后端对接群 Kite 确认（om_x100b7e913addc8b8b0990c3e063868c、om_x100b7e9130771888cf5d22b507fe097）。

## [2026-12-10 18:15] append | RES-007 增补 AF Push API 漏勾 Custom Data 致 S2S 归因空（Pets 案例）
在 RES-007（external，不新增编号、计数仍 22 条）追加「2026-12-10」小节：Pets Harbor 安卓(server_app_id 90)业务归因接口长期返 `{}`、服务端归因表全年无记录，根因是 AppsFlyer 后台该应用 Push API 端点「消息必须包含的字段」漏勾 **Custom Data**（Customer User ID/App Version/SDK Version 同理）——Push API 只回传勾选字段，客户端 startSDK 前 setCustomerUserId+setAdditionalData 经 AFHelper.cs 实证正确、客户端无责，接收服务解析不到 custom_data 写库前丢弃。沉淀三条接入硬规范（新建应用端点 Select All／startSDK 前 setAdditionalData／新设备端到端验证落库再放量）、`AF回调→sdk-v3-event→afpush_install_<appid>→tiny-game-lable` 逆向排查法、两个易混点（Organic 的 media_source 官方本就为空看 te_ads_object；补勾只对新安装回调生效不回补历史，老设备需重装或 AF 后台导出回填）；安卓/iOS/测试服 server_app_id 端点须分别勾。keywords 补 custom_data/setAdditionalData/sdk-v3-event/afpush_install/历史回填等。来源 2026-12-10「AF归因问题」群嬴政/凌治/陶侃/沐月联合排查。

## [2026-12-11 04:50] append | RES-008/014 凌晨复盘补登 12-10 五条服务端/商店确认
每日静默复盘把 12-10 框架前后端对接群已确认、当时只落到云端知识库、尚未进 Minds 的五条补登（external，均不新增 RES 编号、计数仍 22 条）：RES-014 三节——①本币逐国手配+JPY/KRW RoundType=3「取整到百」（四舍五入后尾数归零、非向下抹零）、无营销价；②服务端不判超时不主动关单、订单状态跟随渠道、无诈尸单窗口，FAILED_OR_EXPIRED(4) 来自渠道/验单侧；③Voucher「选择归端/计价归服务端」、无冻结 deduct 即消耗、game_order_id 重试返 status=3，并发非整单原子——仅赠币带余额条件不超扣，兑换券有理论竞态（凌治确认线上没出过，勿写强一致）。RES-008 两节——④同组订阅升降级当前是未接通占位、线上无项目使用，框架注释 0=ImmediateWithTimeProration 与 Unity IAP 5.4.4 枚举（0=Unknown、1=WithTimeProration）不符需勘误；⑤恢复靠商店全量枚举待确认单+token 自带身份兜底，本地凭据槽非唯一来源，多计费点透传不同 ReceiptParam 线上真有用法。两文件补 keywords。来源凌治 11:01/14:58/17:00-17:07、嬴政 10:17-10:18/16:17-16:21 框架前后端对接群确认；客户端部分自查 iap.mobile/thirdpay。

## [2026-12-11 15:00] direct-ingest | RES-023/024 两条服务端确认入库（平台化与 Rank 双返回码）
入库两条 network：①RES-023——GameRank 两套返回码根因为服务端通用模块双兼容 solar/nova 两套框架协议，非 Rank 特例；Tiny(app_id<1000) 业务 PB 直出读内层 error_code、独立 salt 无设备顶号，对应 solar 老应用；Nova 新游戏 app_id≥1000 走标准 AES+设备顶号+`PbNetBaseResponse` 外层 code，框架 Rank.cs 只取外层 code、忽略 error_code=100（Tiny 兼容字段）对 Nova 完备正确（Kite 11:03/11:07 确认，雷丘转交标准接入指南）。②RES-024——后台自动化按对象分层：管理后台配置自动化靠运营/策划结合业务给规则、重度核心配置走导表；游戏服/玩家数据操作正规形态是 CLI 但当前阶段不提前建，读走带鉴权 GM、写操作绝不对外暴露、清单案期一批+使用中增量；重度配置链路=提交→导表→校验→多环境分发→文件变更通知→各模块订阅 reload，配置中心兜底，中小定时 reload，检查进 CI/CD；客户端现状只有 AppCustomConfig 等少量运行时配置、玩家数据基本在客户端；接口同源（HTTP+鉴权）≠适合外部工具直接编排。MOC-Network「先往哪看」补两条；0-Index-RES 更新至 24 条。内部环境/入口/鉴权信息只在云端 knowledge，未入公开 Minds。来源 2026-12-11 10:40/10:48/11:00/11:03/11:07 框架前后端对接群 Kite 确认。

## [2026-12-14 11:35] append | RES-010 太极 IAA 入库三关确认
RES-010（external，不新增编号、计数仍 24 条）追加「2026-12-14」小节：①IAA 完整幂等键=app_id+uid+UTC 日+IAA+report_id，按 UTC 日窗口去重、report_id 非永久唯一；跨北京 08:00（UTC 零点）且当天未入库的重试 duplicate=false 计新一天、可能再触发事件，累计总量不失真；②入库非裸信客户端 price_usd——单笔上限默认 100 美元（taijiv2.max-iaa-price-usd 可调）+单日容量上限，超标不入库、污染不到阈值与三平台，合法范围忠实入库；③事实落库后 S2S 失败/skipped 不重投，三平台展示缺一笔，但太极「落库即计入累计」、规则阈值自动化不受影响，可由运维基于库内事实人工/脚本补报；对账以太极库内事实为准，三平台=尽力一次+可人工补。keywords 补按日幂等/金额上限/单日容量/S2S 补报/落库即计入。来源 2026-12-14 11:07/11:11 框架前后端对接群 Kite 确认（om_x100b7ec1967decacb31b91c03c47536、om_x100b7ec1ab78bca8ce1a57cbecab1df），11:12 群里复述闭环。

## 2026-12-14 新增 PAT-173

将 [Unity 域重载卡死与外部命令的输出管道](../2-Areas/Patterns/PAT-173-editor-domain-reload-process-pipes.md) 纳入编辑器模式索引，与自动反馈排障和进程超时验证互链。

## [2026-12-15 05:00] direct-ingest | RES-025 推送绑定边界入库，RES-008/013/014/015/018 补 12-14 下午确认

凌晨静默复盘把 12-14 下午对接群已确认、当时只落云端 knowledge 的口径补入 Minds（新增 1 条，计数 24→25）：①RES-025（network）——FCM token 非运行期轮换、登录上报一次即可；同 uid 多设备被 10400 顶号；同机切号旧 uid 绑定可能残留，但当前各产品 payload 不带个人信息、不构成泄露，暂不做解绑/token 唯一改造，未来放账号特定内容前必须先补 token–uid 生命周期；topic 订阅无需应用层回执，抵达由系统通道 best-effort 保证。②RES-008——票据游戏 UID 归属只保护 consumable 消耗品；订阅与一次性买断是商店账号系统属性、允许跨 uid 恢复验单，服务端全局 UID 校验确认不做；Family Sharing 现网未开、框架暂不支持，记已知空心点。③RES-013——正常链路靠业务客户端存档 version 单调、只上传更大 version，服务端与 gamesave 通道不判版本；绕过客户端重放旧密文属高门槛自攻、仅理论风险。④RES-014——同一 client_order_id 多行返回且无固定排序，最坏排列是欠发货而非重复发货；Solar/Nova 的 H5 支付服务端与后台配置分代两套，渠道商户号待新服务启用时再核。⑤RES-015——新接广告网络的后台/凭证由广告运营配置，客户端放行标准为双平台编译导出通过 + Mediation Debugger 拉得到。⑥RES-018——服务端直接全量外发、无灰度、无最低版本/强制升级，proto 只追加是兼容主防线；传输层无防重放/nonce，幂等按接口逐个接入；发布快速回滚能力仍待确认。细节与消息回链存云端 knowledge，内部域名/人名/凭据不入公开库。

## [2026-12-16 05:10] direct-ingest | RES-026 新增，RES-014 补 12-15 人工补单与单号检索

凌晨静默复盘把 12-15 对接群已确认、当时只落云端 knowledge 的邮件与支付口径补入 Minds（新增 1 条，计数 25→26）：①RES-026（network）——条件邮件资格只信客户端 `realtime_user_info`、服务端不复核，定位运营粗粒度触达而非权益裁决，高价值奖励不得只挂可伪造的付费/等级门槛；不回溯漏投、按每次拉取当下判定，`expire_at=投递时刻+保留天数`；无在线状态与主动推送，靠登录/回前台/手动刷新拉取。GameMail 包文档 `Docs/Mail.md` 同步补“服务端投递约定”。②RES-014（external，不新增编号）追加 2026-12-15 节：人工补单＝后台推 PAID、玩家上线验单后由客户端发货，内部留痕/审批邮件而非玩家邮件，迟到渠道回调不冲突；纠正客诉模型（长期不上线者不会投诉，真实工单是回归但未验单）；`out_trade_no`/商户单号即 `pay_order_id`，支持服务端单号/客户端单号/渠道交易号/uid 四维检索，先统一下单才有扣款。细节与消息回链存云端 knowledge，人名/内部地址不入公开库。

## [2026-12-16 11:36] append | RES-010 补 IAP 收入金额口径与退款不冲减

RES-010（external，不新增编号、计数仍 26 条）追加「2026-12-16」小节：①太极 IAP 收入以验签通过后的订单价格为准，当前商品统一美元配价，`pay_success.nova_price`/`iap_revenue_usd` 即美元口径、无非美元实时换汇，本币逐国定价属三方支付收款/展示侧（RES-014）；②退款/撤销不冲减累计收入、不回滚已触发或已上报的运营事件，收入事实落库只追加，退款仅体现在订单状态侧；③未覆盖：订单价是上送配表价还是商店回查实收、H5 三方本币单是否入同一美元字段及折算汇率时点。keywords 补收入金额口径/验签后订单价/美元配价/退款不冲减/汇率。来源 2026-12-16 上午框架前后端对接群服务端确认、当日群里复述闭环；原话、消息 ID 与未覆盖子点存团队云端请教题库与太极 knowledge 归档。

## [2026-12-17 04:50] append | RES-010/014/007 与 PAT-148 补 12-16 下午口径

凌晨静默复盘把 12-16 下午对接群已确认、白天只落云端 knowledge 的口径补入既有条目（不新增 RES 编号，计数仍 26）：①RES-010——太极 IAP 仅统计 Google/Apple 原生商店订单，三方 H5 本币单不进 `iap_revenue_usd`，关闭“H5 是否折算”悬置项；②RES-014——支付配置约两分钟定时刷新，在途待支付单与已打开 H5 收银台不拦截、新发起下单在渠道路由/下单层按新配置校验；订单长期可查，渠道原始 notify 报文不留存，拒付/争议以渠道后台、账单与邮件为准；③RES-007——`nova_test` 仅为用户属性、与 TGA SDK `Normal/Debug/DebugOnly` 模式不联动，标签系统未立项前端上不预留拉取/控功能接口；④PAT-148——广告展示量与收入以 ILRD/MAX 后台为权威口径，show result 仅用于调试漏斗。人名、内部域名、消息 ID 与凭据不入公开库，原话与回链存团队云端 knowledge。

## [2026-12-22 04:47] direct-ingest | RES-027 新增，RES-014 补 12-21 客诉后台与失败码

凌晨静默复盘把 12-21 对接群已确认、白天只落云端 knowledge 的登录与支付客诉口径补入 Minds（新增 1 条，计数 26→27）：①RES-027（network）——第三方登录当前由客户端经官方 SDK 本地取 openID，账号服务直接信任上送值、不二次校验 idToken/authCode/accessToken，GM 不录登录票据密钥；平台物料（Web Client、SHA-1、Key Hash、Client Token）与 Nova 字段映射、测试/正式一套的当前口径、登录与 GameBind 分离、登录凭据与 IAP/FCM 凭据区分。②RES-014（external，不新增编号）追加 2026-12-21 节：充值订单查询页与运营/超管/客服权限分工，`error_code`/`error_res`/`error_msg` 为渠道原始失败码、不做跨渠道统一翻译。同日越南测试多单与批量补验讨论因来源项目客户端框架未确认（疑似旧框架/业务层），仅保留在团队云端 knowledge，不写成 Nova 结论或缺陷。人名、内部域名、消息 ID 与凭据不入公开库。

## [2026-12-23 04:55] append | RES-010/RES-014 补 12-22 支付与收入口径

凌晨静默复盘把 12-22 对接群已确认、白天只落云端 knowledge 的口径补入既有条目（不新增 RES 编号，计数仍 27）：①RES-014——待验列表只含 PAID 且无时间/条数边界、DELIVERED 可回退 PAID 重验发货、人工重复/并发推单不重复推进、客诉工单归运营而研发被动接升级；②RES-010——`nova_price` 统一取客户端上送价、不做差价校验或商店实收覆盖，关闭 12-16 悬置项。人名、内部域名、消息 ID 与凭据不入公开库，原话与回链存团队云端 knowledge。

## [2026-12-24 04:50] append | RES-014 补 12-23 客诉改单/重复扣款/区服字段与接入节奏

凌晨静默复盘把 12-23 对接群已确认、白天已落团队云 knowledge 的支付客诉口径补入 RES-014（不新增编号，计数仍 27）：订单建成后不改 uid/档位且无标准转移流程；重复扣款一般对应两笔订单、核实后由运营退一笔；支付订单不存区服角色、大中小 R 为付费分层，角色区服去游戏侧按 uid 查；Nova 新游戏首年仅接原生 Google/Apple、三方支付延后；AIHelp 由客诉运营先接单、需要研发时走固定客诉/工单群而非系统一键转单。人名、内部域名、消息 ID 与凭据不入公开库，原话与回链存团队云端 knowledge。


## [2026-12-25 04:55] append | RES-027/RES-014/RES-007 补 12-24 登录查号、税费订单与 AF S2S 口径

凌晨静默复盘把 12-24 对接群已确认、白天已落团队云 knowledge 的口径补入既有条目（不新增 RES 编号，计数仍 27）：①RES-027——登录查号优先级（强制注册字段 > openid > uid > device_id）、`PbNetLoginReq.force_new_account` 字段与客户端入口、设备关联清理不等同删号/解绑、device_id 兜底与游客找回边界；②RES-014——下单传税前原价、渠道支付页加税、订单表只记原价，后台支持筛选导出但不做金额汇总，周期统计走运营后台/TGA；③RES-007——AF 购买 S2S 统一 USD、按渠道订单号幂等、拒付无回调、退款不做负数收入或撤回事件。人名、内部域名、消息 ID 与凭据不入公开库，原话与回链存团队云端 knowledge。
