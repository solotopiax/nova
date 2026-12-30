# Pipify Batch 配置自动化

`EditorUtil.Pipify.ConfigurationEditing` 是窗口与 Project Action 共用的设计态配置服务。它管理 Batch 和参数，保存后不运行流水线；实际执行继续使用已有 `nova.project.pipify.run-batch`。

## 可用入口

| Action | 用途 | 最少输入 | 产物 |
|---|---|---|---|
| `nova.project.pipify.inspect-settings` | 检查 Batch、注册状态、当前参数及可编辑字段 Schema | `settingsGuid`，可选 `batchName`、`stepId`，或单独加 `listSteps=true` | 脱敏只读视图或已注册步骤目录，无文件写入 |
| `nova.project.pipify.configure-batch` | 创建、克隆、重命名或编辑 Batch，增删/复制/排序 Steps，配置基础参数 | `settingsGuid`、`mode`、`batchName`；克隆另需 `sourceBatchName` | 只保存指定 `PipifySettingsSO` |

GUID 应由项目现存资产定位，用户不必记忆。两个 Action 共用现有 `describe → plan → execute → verify` 协议；配置 Action 必须确认 Plan，保存成功不表示 Step、构建、服务器或真机已验证。

## Codex 日常批次

采用[项目职责选择](../EditorUtil.AgentSkills/EditorUtil.AgentSkills.md)的预览工程，仅在 `nova-project-configure-pipeline` 已选且当前包与本地副本均通过检查时提供日常批次和保存批次建议。关闭后不再推荐。已有本地记录和团队保存的 Batch 不会被删除。项目选择不授予执行权限。

直接说“帮我导出 UI 数据和音效数据”。第一次用各自的正式导出入口，收尾自动记住核验成功的步骤和顺序。下次说“刷新界面和声音数据”，Codex 可以直接按同一组步骤发起一次 Pipify 计划。项目组无需命名、抄参数或专门说“用 Pipify”。只要其中一项时，只用该项对应的操作。

| 目标 | 如何复用 |
|---|---|
| 导出所有表格、全量导表 | 内置 `excel-all`，只执行 `export.excel.all`，不带 Config 和 Network Proto |
| 只导出全部 Excel 的数据、只导出全部表格代码 | 分别命中 `excel-data` 和 `excel-code`。数据包含支持语言列表，代码不含数据 |
| 重复导出已指定的单表或描述 | 例如“导出 UI 表 UIs.xlsx 数据和声音表 Sounds.xlsx 数据”。从已成功的保存批次中按文件名或项目/描述 ID、模块、数据或类型、先后顺序的摘要定位。只允许这些局部导出和只读检查组合，只有一个候选时才提示。核对原批次的全部前置条件、输出和检查项后运行 |
| 导出当前配置和全部 Excel | 内置 `config-excel-all`，按活动平台、当前渠道和开发模式先执行 `export.config`，再导出全部 Excel |
| 重复导出几个模块 | 按完整、有序且无重复的步骤查本机批次。支持 Table、UI、Sound、本地化文本、字体、支持语言、HostKey、NetCmd 和两类震动的适用全模块范围，分别区分数据、代码和全部。文本全量包含支持语言数据 |
| 之前已跑过的本地打包、资源构建、HybridCLR 生成、业务 DLL 更新、Android 依赖解析 | 收尾记录已保存整批的位置、工作区、平台、设置摘要及已知步骤。同文件唯一候选可缩短查找。先按提示的 `savedBatchIndex` 核对无筛选检查结果，仍按真实名称、当前参数及原领域预检执行。含远端部署、通知、上传、图集、未知步骤的批次不自动推荐 |

### 从任务到下一次执行

1. 按[自动反馈检查](../../../Onboarding/NOVA_ISSUES.md#在-codex-任务开始时检查审查状态)确认项目钩子已就绪。明确的导出请求命中时，`UserPromptSubmit` 给 Codex 当前请求和预期步骤。只有要求执行、目标和写集一致、已有授权时，Codex 才自动进入执行流程。提问、只读检查、撤回、仅配置均不运行。复杂开发任务按当前阶段核对具体需导出的模块，不把整段业务需求当作执行指令。
2. 按[流水线操作](../../../../Agents/Skills/nova-project-configure-pipeline/SKILL.md)实时 describe。直接命中可用提示中的 `pipifySettingsGuid`、`batchName` 和 `source="daily"` 调用 `nova.project.pipify.run-batch` 的 Plan。需要找组合时，用 `nova.project.pipify.inspect-settings` 只传 `settingsGuid`，检查 `dailyBatches` 中的名称、有序步骤和已核验轮数。省略 `source` 只查原有 `batches`，二者即使同名也不互相回退。日常批次不进入窗口资产、CLI 已保存列表或可编辑索引。需要团队共享时，另按配置合同把选定步骤保存为项目 Batch。
3. 对照本次正式来源、当前场景及组件、输出和删除范围、平台与有效参数。局部文件、指定描述、额外参数和不同顺序不能套用更大的批次。无法证明范围一致或原操作还要求批次无法提供的验证时，使用原领域操作。计划通过后按当前令牌单次 Execute，Verify 至 Job 终态；按原模块分别检查真实产物、编译和必要的加载结果。失败或断线不自动重跑。钩子自身不会调用 Unity。
4. `PostToolUse` 按轮次和操作回执关联计划、执行与核验。异步计划和核验按同一请求编号关联登记与查询，排队或查询完成都不能单独证明操作成功。`Stop` 只整理能确认成功的连续步骤，保留单独可用的模块及组合。钩子观察到文件编辑工具或其他写入操作时会断开组合。重复回执不增加轮数，未核验、取消、仅有计划、只在文字中自报成功均不建立匹配。Pipify 自身要求同一 Job 为 `Succeeded`，只代表步骤执行结果。

### UI 与声音导出的输入核对

通过 `nova.project.pipify.run-batch` 运行内置 UI 或声音导出时，日常批次和已保存批次在计划、提交、任务真正开始前三次核对。计划提供 `workbookInputsHash`。它取决于组件身份、配置、相应源表路径和文件内容。只改文件内容、沿用原日期和大小，也需要重新计划。必须使用已保存的场景和配置，且能唯一确定 Nova。单表必须明确指定真实相对路径，不能用执行时才替换的路径占位符。

- UI 单表预演要检查公用表结构，所以也核对同组件其余工作簿。输出仍限原步骤指定的范围。声音单表只核对选中工作簿的内容。全部 Excel 的数据、类型和完整步骤都包含这两类输入检查。
- 这项摘要没有覆盖其他模块的源表、模板、已有输出、运行中外部修改或项目自定义 Step。动作开始前重检不能替代产物验收。原有窗口和 CLI 直接运行路径保持原行为。
- 「导出 UI 表和声音表的数据」只匹配两个数据步骤。仅点名单表或单模块时不扩大批次。源表变化后按原范围生成新计划，先处理已登记任务的终态，不能直接重放。

学习单项导出要求提交回执与验证结果中的产物路径、存在性、数量和摘要相符。只有删除、空结果、错误的证据类型或更换回执均不采纳。学到一个批次还要求同一工作区、平台、有序步骤、选区、输入摘要和成功任务。只有任务成功仍需分开核验实际产物。缺少新工作簿摘要的旧 UI 或声音批次回执不会新增推荐。既有学习目录没有被改写或追溯重审。

若任务已结束但助手仍提示无法确认，先核对批次名称、作业编号、实际产物和已有执行记录。已保存和日常批次都要匹配原始快照。旧作业缺少摘要时只保留原记录，不补写成功，不重新运行批次。队列中断时先确认哪些步骤已经产生输出或外部影响。

### 存储与失效

本机导出目录为项目 `Library/Nova/Pipify/DailyBatches.json`，由[已授权脚本](../../../../Agents/Tools/nova_issues_agent.py)在收尾原子更新，最多 64 项，按近期使用保留，检查时按成功轮数优先展示。已保存批次的定位记录最多 32 项，留在同一项目的本机反馈账本。复用记录不保存对话、代码、任意命令、签名、凭据、历史参数或恢复令牌，不随反馈上传。清理项目 Library 会重置本机记录，不影响已保存配置。绑定变更或 Framework 版本变化后，旧组合不再匹配。

[日常批次解析](../../../../Scripts/Editor/EditorUtil/EditorUtil.Pipify/EditorUtil.Pipify.DailyBatches.cs)按完整步骤和工作区摘要校验身份，再核对真实 Registry 方法和参数类型。草稿、未保存场景、缺失步骤、编号不符或执行前漂移时停止。缓存损坏时保留现场，可继续用内置或手工批次。未命中时先检查本轮回执、实际安装版本、两个工作区绑定和步骤范围，再走原操作，不手改索引。

### 交付记录模板

按目标单列已完成和待验内容。可以把下表复制到项目现有的交付记录里。不要写个人标识、私有地址、凭据或历史操作参数。

| 项目 | 填写内容 |
|---|---|
| 本次范围 | 目标平台、当前包版本、已有工作区是否一致、只要数据还是同时要代码 |
| 计划 | 本轮核实的任务、已选步骤和顺序、明确排除的步骤及输出范围 |
| 实际执行 | 各步结果、原回执核验结论、仍在进行的作业。执行状态不明时先核实，不能重新提交 |
| 产物 | 逐项列出预期结果、实际结果与证据位置。数据须能加载，代码须通过对应编译。未执行的验收单列待验 |
| 异常与恢复 | 哪个步骤开始失败、已改变的文件、是否可按原备份恢复、还有哪些人工修改必须保留 |
| 后续复用 | 允许重复的最小范围、失效条件、是否保留为个人建议。团队采用另行决定 |

例如先请求“导出 UI 数据和声音代码”，核对 `export.ui.data`、`export.sound.code` 两步。下次只请求 UI 数据时只选第一步。步骤顺序、平台、版本、工作区、目标或输入发生变化时，按新目标重新规划。没有同轮成功核验，不能把历史成功当作本次交付。

## 从不同批次提取步骤

先用 `settingsGuid` 加 `listSteps=true` 读取 `registeredSteps`。此模式只列当前注册的 ID、名称、分类、是否带参数和是否由 Framework 内置步骤类提供，不构造参数实例。不要同时传 `batchName` 或 `stepId`。需要看参数时再按 `stepId` 查询。项目和可选包的步骤也会在注册成功后出现。

按目标设置中每个来源批次的原始步骤索引和 ID，组合成一条独立的新批次。在 `configure-batch` 的 `steps` 中逐个写出目标顺序。假设“资源检查”的第一个步骤检查平台，“更新界面”的第三个步骤导出一张界面表，可以使用下列列表。

```json
[
  { "fromBatch": "资源检查", "sourceIndex": 0, "stepId": "check.platform" },
  { "fromBatch": "更新界面", "sourceIndex": 2, "stepId": "export.ui.unit.data",
    "edits": [{ "fieldName": "SourcePath", "valueJson": "\"Shop.xlsx\"" }] }
]
```

确认计划的 `copiedSteps` 和 `targetStepIds`。复制后在目标条目调参，原批次不变。来源后续修改不会自动传播。只允许同一设置资产中唯一的已保存批次，不能引用本机日常目录。跨批提取拒绝未注册或带公开密码字段的步骤。复用完整参数时也要核对路径、授权和副作用，不能仅凭步骤同名判定适用。

## 新项目的 Batch 参考

创建新项目的 Pipify Batch 时，先按当前包 [Sample 声明](../../../../package.json) 和 [Sample 定位规则](../../../Onboarding/PROJECT_STRUCTURE.md#sample-的导入辅助工具与页面边界) 找到 MainDemo 的实际来源或导入根，只读查找其 `PipifySettingsSO`，选择与本次目标相关的 Batch。包内 Sample 源可读时不为参考强制导入；受控 inspect 仍遵守资产范围，不能为读取示例改绑持久化工作区。来源不可获得时说明参考缺项，继续依据当前 Step 文档与 Registry 核实方案，不凭记忆重建示例。

- 参考步骤的职责、相互依赖、顺序和参数含义，再判断当前项目的配置/表导出、DLL/AOT、资源构建及其它前置是在 Batch 外已完成，还是需纳入本次 Batch。示例的单项构建任务不自动成为新项目的完整构建链，也不要求把所有准备步骤重复塞进每个 Batch。
- 按项目有效平台、渠道/开发模式、HybridCLR 策略、已安装 Step、Package/Collector、首包方式、版本/缓存、输出路径、签名及外部部署目标逐项适配。保留、调整或不采用影响本次结果的步骤/参数时说明依据，不照抄示例的环境、路径、固定版本或凭据；Demo 临时物料按 [NA-014：授权范围、实时合同和恢复回执约束实际执行](../../../Onboarding/DEVELOPMENT_CONSTRAINTS.md#na-014授权范围实时合同和恢复回执约束实际执行) 处理。
- 示例资产的保存 token 不代表本次有效平台。检查 `valueJson` 与 `effectiveValueJson`；只读的 Target/Platform 由当前 Unity Active BuildTarget 同步，需切平台时使用对应入口，不把示例保存值当作可写参数照搬。
- 由当前 Registry 和 live Schema 确认 Step 与字段，通过既有配置 Skill 的 inspect → configure → verify 保存项目自己的 Batch。参考不等于克隆整个 Settings；目标资产、工作区绑定和参数分别核实，Demo 源保持原样。
- 上传、CDN、通知、删除及其它外部/破坏性步骤按本次目标和原合同判断，不因参考 Batch 含有这些步骤就获得运行授权。保存配置、实际运行及产物/设备验收仍分别完成；不运行 MainDemo Batch 来“试一下”。

## 请求语义

| 字段 | 作用与默认 |
|---|---|
| `mode` | 精确值 `create` / `clone` / `edit` |
| `batchName` | 目标名称，非空且不带首尾空格；区分大小写 |
| `sourceBatchName` | `clone` 必填且不同于目标；`edit` 省略时来源为 `batchName`，提供其它来源名可重命名；`create` 不可提供 |
| `description` | 省略保留描述；`{"value":""}` 明确清空 |
| `steps` | 省略保留目标来源原顺序；存在时表示**完整目标列表**；`[]` 明确移除全部 Steps |
| `steps[].sourceIndex` | 指向编辑前来源 Batch 的零基索引。省略表示新增。相同来源索引可重复使用，形成独立参数条目 |
| `steps[].fromBatch` | 仅配合 `sourceIndex` 使用，指定本条步骤的已保存来源，允许在创建时从多个批次分别提取。省略沿用原语义 |
| `steps[].stepId` | 新条目必须来自当前 Registry；来源条目必须与该索引的 ID 精确一致 |
| `steps[].edits` | 省略或空数组保留保存参数；每个字段最多出现一次 |
| `edits[].fieldName` | 真实 `ParamsType` 的公开实例字段名，不接受属性路径、类型或方法名 |
| `edits[].valueJson` | 一个标准 JSON 基础值的**字符串**。例如布尔为 `"true"`、整数为 `"10"`、字符串为 `"\"文字\""`、枚举为 `"\"LZ4\""` |

`valueJson` 拒绝对象、数组、null、注释、单引号、非标准数字、多个值、隐式类型转换及未定义枚举。空字符串字段使用 `"\"\""`，省略编辑则保留；布尔不能用字符串 `"\"true\""` 替代。

以下请求把来源条目 1 放到第一位，并新增一个导出步骤。完整 `steps` 列表未列出的来源条目会被移除，因此 Agent 应先 inspect，再生成可审阅的目标顺序。

```json
{
  "settingsGuid": "从实际资产读取的32位GUID",
  "mode": "edit",
  "batchName": "日常开发",
  "steps": [
    { "sourceIndex": 1, "stepId": "export.config" },
    { "stepId": "export.excel.all", "edits": [] }
  ]
}
```

Step ID 必须以当前 Registry 检查结果为准；示例不代表所有消费项目均安装了相同 Step。

## 参数、默认值和状态

- 基础参数覆盖与现有窗口一致：`string`、`bool`、`int`、`float`、枚举。字符串支持正文和多行文本，格式仍由真实 Step 执行时处理。
- Registry 参数类型以方法的实际第二参数为准，不依特性的 `ParamsType`。可编辑字段以当前 Registry 和 inspect 返回的 Schema 为准；Array/List、复杂 DTO 与自定义序列化模型仍受下方边界限制，平台只读和条件显示按既有 Policy 判断。
- 新条目复用 `CreateDefaultParams`。框架已核实的参数 DTO 构造默认只在 Plan 生成一次，Execute 使用冻结结果；Config 默认通过只读持久化身份入口解析，在独立 Master 副本读取，并拒绝身份漂移或 Master 草稿；不会修复 Globals 的路径提示。不会读取 Runner 的旧参数迁移入口。
- `[PipifyDynamicDefault]` 仍是动态占位语义：保存空字符串，运行时生成实际版本，不在配置时冻结时间版本号。
- `[PipifyReadOnly]` 字段不可写。当前平台显示与判断取 Unity Active BuildTarget，改变平台需使用平台切换入口。
- `[PipifyVisibleWhen]` 使用传递显隐与防环规则；一次 edits 按最终目标状态判断，因此可以同时打开开关并填写依赖字段。最终隐藏或只读的字段拒绝修改。
- Google Play 审核选项、Config 渠道候选、WebGL 首包候选、CDN 自动关联派生路径与窗口共用规则。开启自动关联时路径字段不可编辑；要改锚点可先显式关闭自动关联，再编辑路径。
- 接口实现候选复用现有类型扫描，不实例化候选。动态包名选项仅执行源码固定的 `AssetBundleBuildArgs.GetPackageNameOptions`；未知 Package 动态提供者不通过 Action 反射执行。
- 首次进入 Android `DevelopmentBuild + BuildAppBundle` 组合时，Plan 明确给出上传签名风险；确认保存后实际构建仍需按构建入口验收。
- `inspect-settings` 的 `valueJson` 表示保存 JSON token，`effectiveValueJson` 另表示当前 Runner 平台同步后的值；显隐、候选按有效实例判断，读取不表示有效值已保存。检查建立无构造器的字段状态；不运行 Step、参数构造器或动态版本默认值。缺失/非法保存参数导致状态不确定时标记 `stateKnown=false`，不伪造默认值。
- 密码特性及凭据、Token、Webhook、Secret 等字段仅显示 `sensitive / hasValue`，不输出原文、完整 ParamsJson 或单值摘要。Plan 与 Receipt 不携带任何字段输入值。

## 保存和失败保护

Plan 在独立 `PipifySettingsSO` 副本预演，冻结 GUID、资产路径、整体文件/序列化摘要、Registry 参数模型、Active BuildTarget 及 Android 工程导出开关。执行前与复制前再次核对，任何漂移要求重新 Plan。

PipifyWindow 注册草稿 guard，包括未提交的 `SerializedProperty` 与等待下一帧模态交互的 Batch 编辑。真实资产脏态或任意匹配窗口草稿会阻止 Action 覆盖。Plan 展示目标 Batch 索引、完整 Step ID 顺序和无值字段地址；执行前再次核对。保存后仅刷新干净窗口的参数缓存、展开态和列表；领域服务不引用窗口类型。

只用 `SaveAssetIfDirty` 保存目标；不保存其它资产。相同 `edit` 请求为 no-op；`create/clone` 的目标已经存在且完整配置相同时也不写。已有同名但不同配置会阻塞，需要显式 `edit`。

写入开始前失败返回 blocked；复制真实资产开始后失败返回 `partial + Receipt`，不自动回滚或重放。Verify 只核对文件和整体状态，不构造参数、保存或恢复执行。跨 domain reload 可做 Verify，不能重放旧 Plan。

## 当前边界

1. Array/List、复杂参数对象、私有字段和属性当前没有窗口编辑能力，本服务也不开放；这些保存 token 在未编辑时保持原样。Steps 列表本身支持结构编辑。
2. 未核实 Package 参数构造器不用于自动创建默认值；可先在窗口创建保存，再检查、保留、复制、排序或编辑其受支持的保存字段。未知动态提供者字段拒绝自动编辑。
3. 旧空参数、缺失非字符串字段或非法枚举需要先在窗口按实际版本整理并保存，Action 不隐式迁移或猜测构造默认。
4. 本入口不创建 Settings 资产、不切换 Workspace 绑定、不删除或重排 Batch 列表、不运行流水线、不修改其它 Config/Scene/Prefab。
5. 固定字段 token 编辑保留未请求值，不自动实施构建校验、网络测试或外部服务验收。接口选项配对、路径存在性等执行条件仍由对应 Step 检查。
6. 自定义 JSON 转换器、opt-in/字段序列化模型、重命名 JSON 字段、`JsonIgnore` 和不可序列化字段不开放通用写入，需要对应领域封装；不会把反射字段名错误当作实际 JSON 字段。

## 代码导航与验证

- [共享配置服务](../../../../Scripts/Editor/EditorUtil/EditorUtil.Pipify/EditorUtil.Pipify.ConfigurationEditing.cs)：预演、完整资产保护、参数 token、inspect、单资产保存。
- [共享参数规则](../../../../Scripts/Editor/EditorUtil/EditorUtil.Pipify/EditorUtil.Pipify.ConfigurationEditing.ParameterPolicy.cs)：基础类型、显隐、只读、候选、固定动态提供者及签名风险。
- [配置 Action](../../../../Scripts/Editor/EditorUtil/EditorUtil.AgentActions/Handlers/Ensure/PipifyConfigureBatchAction.cs)：冻结、单次执行、Receipt 与只读 Verify。
- [检查 Action](../../../../Scripts/Editor/EditorUtil/EditorUtil.AgentActions/Handlers/Inspect/PipifyInspectSettingsAction.cs)：当前资产和 Schema 只读查询。
- [Pipify 主文档](EditorUtil.Pipify.md)、[窗口](../../Windows/PipifyWindow.md)。

每次执行仍须验证真实资产保存、窗口草稿/刷新、domain reload 与 MCP 调用链；源码和静态编译检查不能替代本次操作的运行证据。

## 保存 token 与窗口候选的区别

Inspect 用保存 token 建立不调用构造器的可信规则实例，平台同步只供 effective/显隐/候选，不自动保存；未知 DTO 可 stateKnown=false。Action 新默认只用固定已审工厂并冻结结果，窗口仍保留 Package 默认构造器和动态 provider 反射。ReadValue 对单基础值严格校型；旧 ParamsJson 的 JObject 读取器仍可接受 Newtonsoft 的部分扩展语法，不能混称所有入口都严格标准 JSON。

可见性依赖缺失/循环/转换异常有保可见回退，只是候选 UI 规则，不是权限门；最终状态下只读与枚举/下拉才校请求字段。动态 placeholder 不落盘，新默认与已有保存值分开；敏感字段隐藏依命名/属性，不是任意秘密内容识别。BuildPreview 只改独立 clone，非目标 Batch 全树保留；SavePreview Copy 开始后无回滚，保存通知不重试。
