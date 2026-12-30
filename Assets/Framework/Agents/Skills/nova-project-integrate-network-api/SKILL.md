---
name: nova-project-integrate-network-api
description: Use when 项目组需要导出 HostKey、NetCmd 或已确认的 Proto，查询旧网络指令表的迁移预览与恢复方式，或接入 HTTP / WebSocket 并验证实际响应与退出生命周期。
---

# Nova 接入业务网络 API

触发后先读取当前 Framework 的 [Docs/START_HERE.md](../../../Docs/START_HERE.md)，作为所有 `nova-project-*` Skill 的共同底线。

## 渐进式披露

仅要求从官方模板新建配表时，选择合同 `source-template-copy` 分支，按 [Docs/Onboarding/RESOURCE_WORKFLOW.md](../../../Docs/Onboarding/RESOURCE_WORKFLOW.md) 的“配表模板与样式”使用同一 [nova_excel_template.py](../../Tools/nova_excel_template.py) 的 `mode=copy`（来源 `network-hostkeys/network-cmds`）。整书原样复制并核对 SHA，不套用 UI/Sound 行模型、不改多 Sheet、合并或示例值；此步只准备表源物料，不要求 Unity 或完整接入输入。随后按本领域既有入口编辑业务内容并保留样式；入口不支持时停止对应写入，不从空白工作簿重建。


业务统一使用 `Nova.Network` / `NetworkComponent` 当前已提供的入口；下文 Manager 接口文档仅用于核对底层契约与实现能力，不授权业务取得、持有、传递或转换 Manager。缺少合规门面时按 [NA-001：正常业务通过 Component 使用框架](../../../Docs/Onboarding/DEVELOPMENT_CONSTRAINTS.md#na-001正常业务通过-component-使用框架) 与 [NA-002：先核对当前能力，再选择接口或提出补充](../../../Docs/Onboarding/DEVELOPMENT_CONSTRAINTS.md#na-002先核对当前能力再选择接口或提出补充) 报告具体缺口，保留不依赖它的已授权工作。

查询网络出口 IP 所在国家时，先读 [NetworkComponent.CountryCode](../../../Docs/Runtime/Modules/Network/NetworkComponent.md#读取本次运行的国家码)。内置 Network 在游戏启动时自动查询 Cloudflare Trace，业务响应头 `X-Country-Code` 优先。两者均无有效结果时按未知处理。核对请求时机、主备域名和编辑器、真机响应，不在调用方重复查询，不用设备地区或广告渠道默认值替代。

涉及启动 GM 配置等待时，按 [HttpSettings](../../../Docs/Runtime/Modules/Network/Definitions/HttpSettings.md) 区分两项超时：普通业务与启动专属配置均约束每次物理请求，启动专属配置默认 5 秒，主备请求与重试分别计时，整轮总耗时可能超过该值。新字段通过现有 Inspector 设置入口维护，不为缩短启动而修改全局业务超时或新增平行网络加载链。

再读取 [references/contract.json](references/contract.json)。执行确定性导出时先通过 `nova_project_action` 对 `nova.project.network.export` 执行 `describe`；只有 Action 报告配置问题时才读取对应 Exporter 文档。仅在检查 HostKey、NetCmd 源和导出边界时读 [Docs/Editor/DataPipeline/Implements/Networks/NetworkExporter.md](../../../Docs/Editor/DataPipeline/Implements/Networks/NetworkExporter.md)；更新 Inspector 设置时读 [Docs/Editor/Inspectors/NetworkComponentInspector/NetworkComponentInspector.md](../../../Docs/Editor/Inspectors/NetworkComponentInspector/NetworkComponentInspector.md)；运行时加载、路由和 HTTP 验证时读 [Docs/Runtime/Modules/Network/NetworkComponent.md](../../../Docs/Runtime/Modules/Network/NetworkComponent.md) 与 [Docs/Runtime/Modules/Network/NetworkManager/NetworkManager.md](../../../Docs/Runtime/Modules/Network/NetworkManager/NetworkManager.md)。不要递归加载全部 Network、Proto 或 Pipify 文档。

先从用户目标选择仅导出或业务接入。业务接入再从现有调用确认HTTP或WebSocket。仅在目标是长连接、推送消息、认证/心跳/重连时读取 [WebSocket业务接入](references/websocket-integration.md)，直接在授权项目业务源中复用`Nova.Network`公开长连接接口；下列HostKey/NetCmd、HTTP方法和主备规则仅适用于HTTP及确实使用这些表的业务。WebSocket按精确`ws/wss`地址、通道类型和消息协议冻结，不套用HTTP路由，不为每个transport新建Skill。

## 仅导出已有配置和代码

已安装包的标准指令名由各包代码选取。收到“改 SDK 接口地址”时，定位该标准行并修改项目的路由值。旧项目曾使用自定义别名时先核对旧值，按[迁移示例](../../../Docs/Runtime/Modules/Config/AppConfigs.md#升级曾自定义指令名的项目)处理。项目自定义指令维护在 `NetworkCmds.xlsx`。迁移后普通表可能只有表头，新增业务指令可在 Excel 填入第一条数据行。启用内置表的项目通过 Network Inspector 的内置指令区域打开或刷新 `NetworkCmdsBuiltin.xlsx`。只按已有 `Name` 修改主表的备注、通信方式、主机或路径，最后的 `#项目覆盖` 页由 Nova 维护。普通表和内置表各自导出数据、各用独立的运行时资源地址，生成的表类型在同一个代码目录内。普通模板复制工具仅适用于业务表。

核对某条内置指令的来源时，查 Unity 实际解析的包及其 `Nova/NetworkCmds.json`。核对项目修改时，查 Inspector「内置表格目录位置」中的工作簿。安装依赖和 Config 勾选的区别见[使用内置网络指令](../../../Docs/Editor/Inspectors/NetworkComponentInspector/NetworkComponentInspector.md#使用内置网络指令)。

项目组问及从旧单表迁移时，先区分继续沿用普通表与迁入内置表两种意图。升级提醒里点「前往 Network 面板」会在 Hierarchy 选中对应对象。也可手动选中 Network 组件，在现有 Inspector 点绿色「迁移预览」。请区分已安装包的有效指令、已知但未安装包的停用指令，以及继续留在普通表的项目或旧包指令。停用指令只保留项目改过的字段，重装并刷新、导出后恢复。点「稍后处理」可继续使用旧表和旧配置中已有的指令别名。切换到内置表前应核对别名指向的项目路由，发布前将改值写入对应标准行并正式导出。分批升级遇到两表同名时，先保留项目改值，再清理普通表重复行。逐字段保留、冲突处理与恢复说明见[旧项目指令迁移](../../../Docs/Editor/Inspectors/NetworkComponentInspector/NetworkComponentInspector.md#迁移旧项目的网络指令)。协助核对当前包、预览和迁移结果后，由项目组在同一 Inspector 确认所见计划。`nova.project.network.export` 的导出授权只涵盖原导出合同；不要据此移动旧表行、重写业务源码或代点迁移确认。

选择 `netcmd` 且已启用内置表时，Action 的 Plan 同时冻结已解析包提供的默认指令清单、包身份、模板和当前项目工作簿，写入集列出可能更新的内置表及其元文件。Execute 后的 Receipt 保存重组后的工作簿摘要。Excel 正在保存、包集发生变化或项目改值时，以新计划重新核对，Verify 仅读取结果。

用户只要求导出已有网络配置的 `all` / `code` 产物时，选择合同中的 `taskProfiles[id=export-code-data]`，对应 `network.export`。冻结项目根、已保存活动场景、唯一 `Nova` / `NetworkComponent`、现有 `NetworkSettings` / `ProtoSettings`、非空明确的 `targets`（`hostkey`、`netcmd`、`proto`）、对应真实源与正式输出范围；选中 `hostkey` 时另核有效 `ConfigRuntime` 的 `DevelopMode`，未选中时不强制该前置。`proto` 必须已有明确 Schema 与生成工具。不要求业务 Owner、HTTP/WebSocket 运行入口、账号、测试端点或实际响应；`data` 单独导出不属于此 profile。

追加冻结 `activeConfigMasterAndGeneratedNamespace`：选中 `hostkey` / `netcmd` 时，从 [ProjectSettings/Nova/Globals.json（定位）](../../../Docs/Editor/EditorUtil/EditorUtil.Config/EditorUtil.Config.WorkspaceActive.md) 读取 `configMasterGuid` / `configMasterPathHint`，经当前 Action 的 `describe/plan` 与 Unity Editor / MCP 只读配置查阅核对实际可加载 `ConfigMasterSO` 的 GUID、资产路径和顶层 `Namespace`。Luban 的 `RuntimeProvider.GetNamespace()` 读取这个顶层值，不读取 `ConfigRuntimeSO.Namespace`，也不调用 `DimensionalResolver.ResolveNamespace`；可按需读取 [Docs/Editor/EditorUtil/EditorUtil.Luban/EditorUtil.Luban.ExportHelper.md](../../../Docs/Editor/EditorUtil/EditorUtil.Luban/EditorUtil.Luban.ExportHelper.md) 核对来源。缺少绑定或身份不一致时 `blocked`，不得依据场景、第一个候选 Master 或旧生成代码补猜。已绑定 Master 明确空值时允许 global namespace，并冻结该预期。 仅选 `proto` 时记录 Master 前置不适用，从已确认 Schema 和实际 protoc 生成配置冻结命名空间与类型全名；Proto 不经过此 Luban 来源。该输入不额外要求 `ConfigRuntime`、Collector、账号或端点，选中 `hostkey` 的原 `DevelopMode` 前置仍保留。

Plan 必须记录上述身份与命名空间期望，Execute 在任何写入前复核；身份、值或适用目标漂移时重新计划，不能沿用旧 `PlanId`。以当前 live Action 返回的字段和已发布实现为准；当前宿主若未提供相应冻结或复核门，代码导出为 `blocked`，不得称该防护已实现或已验证。验收同时核对生成命名空间、完整类型名和既有消费者与冻结预期一致；SHA 与编译分别保留，不能替代类型身份兼容性检查。

复用 `nova.project.network.export`，live `describe → plan → execute` 冻结 `scope/targets` 和完整写入集。业务接入的全链确认输入适用于集成分支；本分支只冻结 `profile.requiredInputs`、当前 Action 的 `PlanId/writeSet`，危险副作用的原确认门、全部禁止范围、锁和幂等规则仍继承，不能由 profile 降低。等待此次 Unity 编译和脚本重载后，以 Core 的 `recovery_token` 只读 `verify`，核版本 2 Receipt 的完整输出、路径、类型与 SHA；写入已开始或重载导致 `partial` 时不重放 Execute。全部计划产物、范围外状态、真实编译及本轮清场均符合冻结范围，才报告“所选网络配置/代码导出成功”；缺产物或编译证据仍为 `partial`，不承诺协议可用、实际响应或完整网络接入。本分支验收后结束，下面仅适用于业务接入。

## 业务接入的冻结输入与阻断门

HTTP先区分既有请求生命周期维护与新协议接入，并确认是否实际使用HostKey / NetCmd。既有单URL请求只补页面退出取消时，冻结当前 `NetworkComponent` 与管理器、原URL/方法/编码/响应处理、请求拥有者/退出代际、允许写入的业务入口和受控延迟取消探针；从当前源码复核既有协议，保留认证与请求体，不要求新路由表、表导出或新账号，不修改协议或发出未经授权的外部请求。新协议接入才冻结协议、请求字段、认证方式（可明确为无认证）、响应成功/业务失败和重放语义、测试端点与所需账号；使用路由表的请求再冻结HostKey / NetCmd唯一源、行、Path与主备。Agent先从项目事实取得已有路径、类型和配置，用户只补无法读取的协议或业务决策。适用分支的必要输入不明时返回 `blocked`；仅有域名与 Path 时不能声称新协议已接入。

HostKey 表的 `Value` 主域名列必须存在且有效行必须填写，官方模板的 `XXXXX` 必须替换。`RegionType` 在 `Value` 前，有效行必填。保留 `Default` 通用行供未知地区及旧客户端使用，另增同名行填 `RU` 或 `RU, KZ`。多个国家码或 `FallbackValue` 中的多个备用地址用英文逗号分隔，逗号后可加空格。第 4 行有示例批注。同一标识的区域不能重叠。命中区域后只尝试该行的主备地址。旧表缺少区域列时按通用行读取。编辑器会为场景已登记的标准旧表更新列序、补齐批注并将旧通用行改为 `Default`。核对[区域与多备用示例](../../../Docs/Editor/Inspectors/NetworkComponentInspector/NetworkComponentInspector.md#设置区域专用域名和多个备用地址)，不要猜测项目地址或把模板读取当作正式导出。

按表内名称读取时，NetCmd 使用 `Nova.Network.ResolveNetCmdRow(cmdName)`，HostKey 使用 `ResolveHostKeyRow(hostKeyName)`；二者的名称都对应各自行的 `Name`。HostKey 查询优先返回当前区域的原始行，其次返回通用行，缺失返回 null。区域行名称含内部后缀，备用字段只含首个备用，不自动加载、校验或改写路由；发送继续复用原路由链。旧 `GetNetCmd<T>()` / `GetNetCmd(tbName)` 同时支持 HostKey 与 NetCmd 生成表；`GetNetCmdUrl(tbName, dtName)` 的 `tbName` 是表类型短名，`dtName` 是指令行 Name，不能以空表名代替单行名查询。标准 Proto 仍先解析行再传入 `SendProtoAsync`。

- 不猜测协议：Proto + AES、JSON、form、raw body 与既有业务 Kit 是不同路径。Proto Schema、生成范围或服务端字段不明确时不导出、不改写业务代码。
- 业务代码复用已有适用 Service；缺少 Service 时可在已授权项目源中创建业务入口，使用已确认的 `Nova.Network` 公开 API。缺协议、认证、成功定义或重放语义仍阻断；没有现成 Service 不构成永久阻断。不得直接调用面向 Sibling Kit 的隐藏 `NetService` / `NetBuilder` 或身份写入接口。
- 标准 Proto + AES 使用 `Nova.Network.SendProtoAsync`：传入正式 `HTTP_POST` NetCmd 行、仅一次且无副作用的 `Header → 正式请求` 工厂和正式响应 Parser。先完成 Start 绑定、Config 与 Network 加载；工厂显式绑定协议 Head。门面复用原主备、最近成功优先、轮数、重试、AES、解析和取消链，不自行选域名、续签、登录或重发业务错误；登录、绑定和存档优先使用已有 Kit。取消不能撤销服务端已执行状态；新增热更泛型调用还须核对 AOT 泛型、link 与业务 DLL。
- 普通 JSON/form/raw 使用适用的 `GetAsync / PostAsync / PostRawDataAsync / PostFileAsync`，按服务端契约显式编码 Content-Type 与请求体。单 URL 不自动主备或框架重试；旧无令牌签名保留，新令牌末位重载在全部原参数必填时提供物理取消。需页面/Service生命周期取消时读取 [Docs/Runtime/Modules/Network/HttpManager/IHttpManager.md](../../../Docs/Runtime/Modules/Network/HttpManager/IHttpManager.md) 的取消与响应所有权契约，核对当前管理器支持 `ICancellableHttpManager`：不支持时新入口发送前抛 `NotSupportedException`，不能回退后声称已取消。预取消不发送、返回 `NotReachedServer` 失败响应；在飞取消于Update轮询Abort，返回失败 `HttpResponse` 而非取消异常。每次最终响应仍在 `finally` 中 `ReferencePool.Put` 且仅一次，先复制所需内容；退出主动取消令牌后继续等待响应，拒绝迟到业务结果，令牌源Dispose或Manager Shutdown不等于取消。不要用 `AttachExternalCancellation` 丢弃仍运行的底层请求及其池响应。项目 Service 可按已确认的幂等、错误分类、次数和退避实现有限业务重试及签名续期；不得把交付状态未知的副作用请求直接重发。旧入口取消只能停止后续尝试或拒绝迟到结果；确需跨 URL 通信策略且现接口不能满足时保持 blocked 并明确缺项。
- 主备验证只以受控的通信失败为证据。正式 HTTP `4xx / 5xx` 是业务响应，不得被包装成“备域接管成功”。会产生服务端状态的登录、领奖或下单请求还必须确认重放语义和测试环境。

## Input → Action Adapter → Artifact → Evidence

| Input | 现有 Action Adapter | Artifact | Evidence |
|---|---|---|---|
| 已冻结的 HostKey / NetCmd 源、行与路径 | 项目已确认的源编辑入口；仅定向修改允许的行 | 指定的主备域名与指令路由 | 源、行、HTTP 方法、HostKey、Path 与确认记录一致 |
| 已确认的 NetworkComponent、数据格式和导出范围 | `nova.project.network.export` | 正式 HostKey / NetCmd / Proto 数据与类型产物 | Action Verify 成功，且 ConfigRuntime 的 DevelopMode 与导出事实一致 |
| 已确认协议与业务调用入口 | 复用或创建项目自有 Service；标准协议使用 `Nova.Network.SendProtoAsync`，普通 HTTP 使用适用的公开单 URL API | 可调用的目标业务请求 | 原主备/AES/Proto链复用，普通响应逐次finally回池；业务代码不直接依赖隐藏内部实现 |
| 既有单URL请求、页面/Service拥有者和退出取消目标 | 在已授权业务源中传入原参数与拥有者令牌，退出主动Cancel并保留await/finally | 既有请求的生命周期取消 | 受控端点收到请求后取消，真实连接断开、最终失败response仅归池一次、迟到业务结果不进入已退出页面；不因没有路由表或登录账号阻断 |
| 已确认测试端点、账号与成功探针 | `Nova.Network.LoadAsync`、`GetNetCmdUrl()`、`ResolveNetCmdRow()` 与适用的请求 API | 运行时路由与目标响应 | Play Mode 中加载、路由、请求和响应符合冻结的成功定义 |

## 业务接入的实施与验证边界

以下步骤用于HTTP分支；WebSocket完整输入、源码实现、消息所有权、生命周期及验证按对应引用执行。公共C#调用通过项目业务`workspace-edit`落地，不声称新增了稳定可调度MCP Action；固定导出与配置复用已有Action，不重新生成同义Runner。

1. 先核实际管理器初始化与业务入口。既有单URL取消维护按原协议核URL、拥有者/退出、当前管理器支持、新重载参数和最终响应归池；缺取消探针或确实缺初始化时保留相应验证缺项。新协议接入核已确认协议、认证、响应/重放与适用测试端点；认证可明确无认证，账号仅在协议要求时必需。使用HostKey/NetCmd的分支才检查Config/Network加载与唯一路由，适用必要输入缺失时返回 `blocked`。
2. 只修改冻结的源行和业务调用入口。NetworkComponent、配置资产、Prefab 与 Scene 引用只能经 Unity Editor / MCP 修改；禁止手写 YAML，禁止手改导出产物。
3. 仅在本轮修改路由表或Proto源时通过 `nova.project.network.export` 定向导出 HostKey / NetCmd / Proto；既有单URL取消维护以及不使用这些源的普通请求跳过此步。scope规范化后Proto不支持data；适用导出的Verify核版本2 Receipt完整输出、路径/类型与Hash，旧/缺项证据保持partial。适用导出前置Config缺失、导出或校验失败时停止，不清理其他网络输出，不退化为任意C#、反射或临时Pipify。
4. 使用路由表时在Play Mode先 `Nova.Network.LoadAsync()` 并验证URL。新协议接入再向精确授权测试端点发可审计请求并核正式响应；既有取消维护从实际业务入口用已授权受控延迟端点验证请求已到达后Cancel、物理连接终止、最终失败响应/唯一归池、退出代际和迟到结果，不要求新增表加载或登录账号。不能用Mock或仅取消包装等待证明物理Abort。
5. 既有取消维护在真实请求、退出取消/终态、响应归池与迟到拒绝均成立后按该范围报告 `success`；不声称服务端回滚或新业务接口验收。新协议接入只有适用路由、请求与预期响应都成立才报告 `success`；需要这些输入的分支无测试端点、账号或成功探针时返回 `blocked`。输入已确认且已执行允许步骤，但因当前运行环境无法完成Play证据（包括仅能取得导出或编译证据）时报告 `partial`；未执行允许步骤时不得报告 `partial`；适用协议或主备语义不明时返回 `blocked`。

不默认修改服务端、凭据、生产数据、Framework 包、其他 NetCmd、其他 HostKey 或 Git。删除、外部写入、凭据使用、生产请求、Git commit / push 均需要本 Skill 之外的精确确认。
