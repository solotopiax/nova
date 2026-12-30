---
name: nova-project-configure-pipeline
description: 用户说全量导表、全部表只导数据或类型、重复导出指定表、再次运行本地批次时，查找并复用 Pipify。也用于列举项目自定义步骤、提取不同批次的步骤、编排检查和产物交接，以及创建、克隆、调整 Batch 和真实参数。
---

# Nova 配置日常流水线

触发后先读取当前 Framework 的 [Docs/START_HERE.md](../../../Docs/START_HERE.md)，作为所有 `nova-project-*` Skill 的共同底线。

## 渐进式披露

读取 [references/contract.json](references/contract.json)。仅在配置参数或完整目标列表时读 [配置参考](references/configuration.md)；具体字段含义不清时才读 [Docs/Editor/EditorUtil/EditorUtil.Pipify/EditorUtil.Pipify.ConfigurationEditing.md](../../../Docs/Editor/EditorUtil/EditorUtil.Pipify/EditorUtil.Pipify.ConfigurationEditing.md) 与目标 Step 的 Docs。不要展开全部 Step 或其它 SDK 文档。平台构建、CDN 部署或缓存清理组合才读取 [平台交付](references/platform-deployment.md)。

新项目创建 Batch 前读取 [新项目的 Batch 参考](../../../Docs/Editor/EditorUtil/EditorUtil.Pipify/EditorUtil.Pipify.ConfigurationEditing.md#新项目的-batch-参考)，只读查看当前 MainDemo 中与目标相关的 Batch，核对示例前置和项目差异；只作参考，不直接复制整套流程或假定同名任务适用。

涉及图集生产选型、批量规则、在 Bundle 前更新图集或恢复其事务时读取 [可选图集参考](references/sprite-atlas.md)，先比较 Unity 原生文件夹图集。确需增强才复用 `spriteatlas.generate` / `spriteatlas.recover` 的真实 Step，前者默认只预演；旧配置、图集和 Batch 不迁移，也不因准备构建而自动启用。

Android / iOS / WebGL 完整打包 Batch 必须落实[三平台构建与 HybridCLR 基线](../../../Docs/Onboarding/PROJECT_STRUCTURE.md#三平台构建与-hybridclr-基线)，不能按小游戏或离线产品省掉 Network 导出、HybridCLR 配置/生成、DLL 部署和资源构建；已有前置及特殊平台限制按该基线核实。保存 Batch 不代表已启用 HybridCLR、配置齐全或生成成功，纯配置任务仍不自动运行三平台。

单纯配置默认只保存。用户要实际产物时，先按下节复用对应操作。构建、通知、外部部署等副作用按实际 Batch 逐项判断，配置授权不能代替运行授权。

## 直接复用日常批次

- 全部表只要数据用 `excel-data`，只要类型用 `excel-code`。局部文件或指定描述只能复用选区、顺序、检查项完全吻合的已保存批次，找不到时用原模块操作。不要用整表替代单元。

- 用户只要结果，无需指定 Pipify 名称。命中[日常批次](../../../Docs/Editor/EditorUtil/EditorUtil.Pipify/EditorUtil.Pipify.ConfigurationEditing.md#codex-日常批次)后，用本轮提示的请求直接 describe 和 plan。没有提示但要重复组合多个模块时，只传 `settingsGuid` 检查已保存的 `batches` 和本机 `dailyBatches`。全量导表只选 `excel-all`。明确要当前配置和全量表时才选 `config-excel-all`。
- 核对本次原模块的源、选区、数据或代码、输出及删除范围、顺序、场景和有效参数。只有与完整需求一致才运行，保留当前任务原有前置和验收。已保存构建批次的历史位置只用于定位，按对应领域合同复核所有 Step 和平台。局部文件、描述或参数不符时直接走原操作。执行结果未知时只 Verify。
- 每个正式操作都使用同一轮的完整回执完成 Verify。收尾由钩子自动提炼可复用步骤，按实际结果报告批次和产物。无需另写复盘、手改缓存、重新执行或为复用创建项目资产。未观察到收尾结果时不要宣称已入库。

## 组合现有步骤和定制步骤

1. 用户要求列出可用步骤或跨系统组合时，先用 `nova.project.pipify.inspect-settings` 传 `settingsGuid` 和 `listSteps=true`。只询问目录到此结束。配置时再按 `stepId` 读字段，按 `batchName` 读需要提取的原条目。
2. 先找[已有小步骤](../../../Docs/Editor/EditorUtil/EditorUtil.Pipify/PipifySteps.md#把小步骤组合成项目流程)。可按同一 Settings 内各自的 `fromBatch`、`sourceIndex` 和 `stepId` 复制快照。把条件检查放到依赖它的写入之前。核对 `Input`、`Output`、`Expected` 的名字、类型、顺序与唯一性，禁止依赖上一次执行的内存值。
3. 需要项目专有逻辑时，先查已注册项目步骤。缺失且本轮允许开发时，按[项目定制步骤](../../../Docs/Editor/EditorUtil/EditorUtil.Pipify/PipifyContext.md#项目定制步骤)在项目自有 Editor 程序集接入，编译后重新查目录。新增源码与配置不是同一种授权。不能把任意脚本、类名或命令作为参数执行。

## 从需求得到可审阅配置

从当前项目资产和持久化工作区定位真实 `PipifySettingsSO`、已有 Batch 与注册 Step，读取资产 GUID、当前平台和已保存参数，不要求新手抄写技术字段。多个合理工作区或业务结果需要选择时，只收集最少决策。

先用 `nova_project_action(operation="describe", action_id="nova.project.pipify.inspect-settings")` 读取 live Schema，再检查目标配置。可选 `stepId` 查询真实字段声明；凭据只看 `hasValue`。未知默认值、Missing Step 或未支持字段应明确说明，不从相邻配置猜值。

把用户结果转换为 `create / clone / edit` 及目标 Batch。复用已有 Step 和参数；调整顺序或删除时生成完整目标 `steps` 列表，使用编辑前 `sourceIndex` 精确保留/复制条目。同一 StepId 可重复，不能仅按 ID 合并。保留未请求字段，空字符串需明确清空。

参考 MainDemo 后，按当前项目需求说明步骤/参数的保留、调整和不采用依据，以及前置在 Batch 内或外的实际完成状态；创建与保存继续走本 Skill。参考缺项、Missing Step 或未支持字段按实际边界报告，不改 Demo、不为查看参考切换工作区，也不通过自写 Runner 或手写资产完成复制。

## 固定执行入口

| 操作 | Action | 请求身份 |
|---|---|---|
| 只读检查与参数 Schema | `nova.project.pipify.inspect-settings` | `settingsGuid`，可选 `batchName`、`stepId` |
| 配置并只保存目标 Batch | `nova.project.pipify.configure-batch` | `settingsGuid`、`mode`、`batchName`，以及实际变更 |
| 运行已获授权的准确批次 | `nova.project.pipify.run-batch` | **`pipifySettingsGuid`**、`batchName`，仅日常批次加 `source="daily"` |

三个入口各自先 `describe`，按当前 Schema `plan`。配置 Plan 展示目标资产、完整步骤顺序、字段地址、删除条目与风险，密码不回显。已有授权持续有效；仍按协议用当前 `plan_id` 作为确认 token，`execute` 同时绑定 `action_id`。输入或资产漂移后重新 Plan，断线/重载只用 `recovery_token` Verify，不能重放 Execute。

参数值采用 `edits[{fieldName,valueJson}]`，只接受与当前窗口一致的字符串、布尔、整数、浮点、枚举。步骤列表支持结构编辑；Array/List/复杂参数和属性没有受控编辑入口，报告具体字段边界，不写任意 ParamsJson、不传 Type.Method 或 C# 字符串。动态版本空值保留为运行时占位；只读平台字段不写。

窗口草稿或脏资产阻塞时，说明需要先保存或放弃草稿，不自动覆盖。保存仅目标 Settings；相同配置无需写入。配置后的 Verify 成功只证明 Batch 已保存；可再 inspect 复核目标步骤与脱敏字段。

## 结果和证据

只配置任务的 `success` 要求目标文件和完整状态通过 configure-batch Verify，并对应已审阅的 Batch/步骤/字段；未保存、漂移、字段未支持或状态未知返回 `partial` / `blocked`。无适用 Pipify 目标返回 `not_applicable`，不创建全局工作区旁路。

要求运行时，先确认批次至少包含一个步骤。按原 Job 编号核对终态、步骤清单和真实产物或日志。回执缺失、步骤不完整或任务中断时先核对已有产物，不补记成功，不自动重跑。Job 成功不自动证明 Player、真机或外部部署成功。已保存的固定 Batch 可直接复用。

请求取消或断线后，已登记的 Job 仍可能继续。先用原回执 Verify，勿重复 Execute。排队或执行期间若批次改变，即使最后一个步骤显示完成也要核对整批终态。保留已有产物和现场，确认哪些操作尚未发生后再为剩余工作重新计划。

最后报告已保存内容、实际运行边界与尚未支持字段。临时验证配置、对象、脚本和产物按本轮归属清理；用户要求交付的 Batch 保留，并明确清场结果。
