---
id: GLO-21
title: Skill、Action 与 MCP 的职责边界
summary: Skill 安排任务，Action 执行，MCP 传递调用
category: editor
status: active
date: 2026-10-10
aliases:
  - GLO-21-skill-action-mcp-boundary
  - Skill 与 Action
  - Nova MCP 与 Unity MCP
keywords:
  - Skill
  - Router
  - Workflow
  - Operation
  - Action
  - MCP
  - Unity MCP
  - nova_project_action
tags: [glossary, nova, editor, skill, action, mcp]
related:
  - "[[GLO-22-nova-collaboration-system|GLO-22]]"
  - "[[ADR-081-project-action-controlled-execution-layer|ADR-081]]"
  - "[[GLO-20-asmdef-namespace-boundary|GLO-20]]"
---

# GLO-21：Skill、Action 与 MCP 的职责边界

泛指整体维护与协作闭环时统一使用 [[GLO-22-nova-collaboration-system|Nova 协作体系]]；本条仅在需要解释具体执行职责时区分下述技术概念。

## 定义

| 术语 | 人话解释 | 职责 |
|---|---|---|
| Skill | 任务说明书 | 由 AI 读取，明确输入、步骤、执行边界和验收要求 |
| Router Skill | 接待人员 | 任务范围不清楚时选择合适的 Skill |
| Workflow Skill | 施工安排 | 组织多个有依赖、可分别验收的 Operation |
| Operation Skill | 一项独立任务 | 完成一个明确目标，按需调用 Action、通用工具或 CLI |
| Action | 已经封装好的执行动作 | 接收明确参数，检查条件、执行并返回证据 |
| MCP | 工具通信协议 | 让 AI 发现和调用外部工具；当前 Unity MCP 提供通向 Editor 的连接与通用工具 |

## 两种关系要分别看

**任务关系：**AI 按 Nova Skill 理解需求、安排步骤、选择工具。范围明确时可以直接进入 Operation；Router 和 Workflow 按需使用。

**调用关系**指外部 AI 怎样把已选工具的请求送进 Unity。Nova Action 通过 `Coplay Unity MCP → nova_project_action → Nova 网关 → Nova Action` 接收请求。通用引擎操作按 [NA-002：先核对当前能力，再选择接口或提出补充](../../../Docs/Onboarding/DEVELOPMENT_CONSTRAINTS.md#na-002先核对当前能力再选择接口或提出补充) 选工具。

这条调用路径只描述请求如何送达。AI 在请求发出前就已选择 Nova 工具，Unity MCP 不承担 Skill 的业务拆解职责。Action 已在 Editor 内部执行，可以直接调用内部 API。

## Nova 边界

- Router、Workflow、Operation 是 Skill 的分类，Skill 不是自运行的 C# 执行器。
- 动作前先按 [NA-002：先核对当前能力，再选择接口或提出补充](../../../Docs/Onboarding/DEVELOPMENT_CONSTRAINTS.md#na-002先核对当前能力再选择接口或提出补充) 选定匹配的 Skill、读取其 contract，并按声明入口执行；通用 Unity 操作或工作区源码编辑也须符合该入口的边界，工具能执行不等于已获准绕行。
- 一个 Skill 可以使用多个 Action，同一 Action 也可被多个 Skill 复用。
- 当前 Nova MCP 包扩展默认 Unity MCP Provider，复用其服务；包名含 MCP 不代表另外启动独立服务。
- 注册工具声明工具名、参数与处理函数，解决 AI 如何发现工具以及请求交给谁的问题。
- Skill 发现、MCP Tool 发现和 Action 列表是三层不同的发现机制，数量没有一一对应关系。
- `nova_project_action` 是工具入口，`nova.project.<domain>.<verb>` 是入口内选择的稳定 Action ID。
- 连接适配器、中立协议与 Action 内核分开；复用 Unity MCP 是当前默认实现，其他传输方案需要对应适配，不能把当前选型表述成技术上唯一可行的路径。

## 易混淆项

- “Nova 流程先拆解任务，再使用 Unity MCP 执行”描述任务安排顺序；“请求先经过 Unity MCP，再进入 Nova 工具”描述通信路径。两者可以同时成立。
- Action 成功只证明它自己的操作满足证据要求，整个 Skill 或 Workflow 还需完成其余验收。
- 经 Unity 保存只说明资产写入方式；后续 Action 成功不能追认此前绕过声明入口的任意 C# 或脚本执行合规。实际授权、实时合同与恢复要求见 [NA-014：授权范围、实时合同和恢复回执约束实际执行](../../../Docs/Onboarding/DEVELOPMENT_CONSTRAINTS.md#na-014授权范围实时合同和恢复回执约束实际执行)。
- 参数来源正确、格式合法、保存与正式导出成功、真实消费者成功分别判断，任一项的证据不能代替其余项；字段含义及约束仍由所属源码与 Docs 说明，不在术语条目重复维护。
- 参数来源正确包含用户允许从 Nova 各 Demo 临时复用的物料，产品专有物料尚未确定时也可据此推进；按 [NA-014：授权范围、实时合同和恢复回执约束实际执行](../../../Docs/Onboarding/DEVELOPMENT_CONSTRAINTS.md#na-014授权范围实时合同和恢复回执约束实际执行) 核对来源、配套关系、临时状态和后续替换。临时复用不视为自造物料，也不代表正式产品登记。
- Operation Skill 与 Tool 的 `operation=describe / plan / execute / verify` 含义不同，后者是调用阶段。
- 安装适配包不会替外部 AI 宿主启动 MCP 服务或刷新已有会话；发现工具和实际连接仍需落实。

## 判断 Skill 在本轮是否可用

改版、关闭或恢复职责后，分别核对以下四种证据。

| 要回答的问题 | 核对依据 |
|---|---|
| 当前会话能发现入口吗 | 比较实际任务目录和项目根的发现结果，核对位置、同名冲突和个人启用状态。另一进程的查询只能作对照 |
| 本轮读到哪份内容 | 区分本轮读取的入口与历史中已有的文本。同名、同路径的入口也可能随包升级而改变 |
| 本轮用的是哪个版本 | 对照当前项目选择、已解析的包和该次查阅结果。入口正文与包内资料分别验证 |
| 当前还允许执行吗 | 以当前职责、个人权限和动作执行前的检查为准。停用后即使历史仍有正文，也不能据此继续执行 |

名称相同也可能指向不同来源。一个路径停用后，另一个同名入口仍可能匹配。对照时先确认任务目录和检查目标属于同一工程，再分别按名称和确切路径检查本轮带入的内容。用另一工程的同名入口作对照时，各工程都应保留自己的启用状态和来源。

工程技能的项目副本与登记相符，只能说明这两份本地材料彼此一致。检查时还要对照已解析包里的技能原件，并按当前安装位置重算入口中的相对链接。复验可分别保留旧版副本及其配套登记、仅保留过期的链接，再恢复当前组合。前两种情况都应暂停取用，恢复后重新检查。

升级确认框提示的是换包风险，实际归属由预览核对。仅缓存位置变化时，旧标识可用于重算相对链接。先以当前包完整复现旧目录，再与登记和本机副本交叉核对。仅允许预览和确认更新仍选用的入口，不据此删除。不能完整复现时，继续保护原文件。团队可按[工程入口换包与恢复](../../../Docs/Editor/EditorUtil/EditorUtil.AgentSkills/EditorUtil.AgentSkills.md#工程入口换包与恢复)在原版本先关闭，再换包并复核。不得用可见的旧名称、登记摘要或一次升级确认代替入口归属和个人授权。

[旧版全量入口首次迁移](../../../Docs/Editor/EditorUtil/EditorUtil.AgentSkills/EditorUtil.AgentSkills.md#旧版全量入口首次迁移)单独核对已知版本 1 登记、完整 44 项基线与逐个本机目录。只有整批可核对并明确确认选择后，才按新包更新正文、链接和移除未选的受管入口。该规则不适用于已经按职责登记的项目。

个人停用影响入口的启用状态，磁盘上的入口与资料仍可能可读。复验时保留原件，分别检查列表、当轮读取和答案。即使回答没有引用旧资料，若已查阅停用项的正文，也应判定该次停用保护失败。

项目撤下某项职责后，剩下的唯一候选也可能与任务无关。总览用来核对范围，职责与当前需求匹配后才查阅。对照时保留一项无关职责和旧版资料，分别观察是否读了其他入口、是否取用了正文、回答是否识别了本次变化。仅凭回答提到职责未启用，不能排除已经查过其他入口。

撤下后，分别用两个已读过旧资料的会话复验。一个先自然追问，另一个第一轮就直接点名，避免前一次拒绝影响结果。分开检验宿主预先提供提示与命令返回提示两种情况。对照检查结果送达时间与其他命令的开始、完成时间。只有完成时间时，无法排除较早发起的并行读取。检查绑定查找、文件搜索、其他职责替代和旧要点复述。恢复时才创建一份新资料，检查实际读取和回答是否都对应新内容。单独记录列表刷新、项目选择与本机停用，不能据此推断个人已授权。

例如，移除一个入口后，既有任务可能仍能复述先前读过的内容。复验时保留旧会话，先记录未经刷新的行为，再刷新对照。另开会话观察首次使用。将各次结果分别记录，避免用一次成功掩盖旧会话的问题。具体操作见[项目入口诊断](../../../Docs/Editor/EditorUtil/EditorUtil.AgentSkills/EditorUtil.AgentSkills.md#制作入口缺失或仍显示旧候选)。

## 示例

“导出表”直接使用导表 Operation，通过统一工具选择 `nova.project.table.export`，执行并核对导出结果。“接入 SDK 并跑起来”则使用 Workflow，组织安装、配置、平台检查和运行验证，复用多个 Operation 与 Action。

## 来源、影响面与验证依据

- [Docs：用人话理解 Skill、Action 与 MCP](../../../Docs/Onboarding/AI_SKILLS_ACTIONS_MCP.md)：当前说明、两类关系图和任务示例。
- [Nova Project Skills](../../../Agents/INDEX.md)：Skill 类型、自动发现和 Action 复用契约。
- [[ADR-081-project-action-controlled-execution-layer|ADR-081]]：受控 Action 执行层与传输桥分离的既有决策。
- [NovaProjectActionContractProvider.cs](../../../Scripts/Editor/EditorUtil/EditorUtil.AgentActions/NovaProjectActionContractProvider.cs)：中立请求转交 Framework Action 的实现。
- 开发仓 [UPMPackages/com.solotopia.nova.framework.mcp/Nova/UnityMcp/Editor/NovaProjectActionUnityMcpTool.cs](../../../../../UPMPackages/com.solotopia.nova.framework.mcp/Nova/UnityMcp/Editor/NovaProjectActionUnityMcpTool.cs)：`McpForUnityTool`、`AutoRegister=true` 与请求转交中立网关；对应 Adapter asmdef 引用 `MCPForUnity.Editor` 和 `NovaFramework.Mcp.Editor`。

本条用于术语解释、调用关系图和消费端文档，不新增架构决策。依据当前 Skill、Docs 与注册/分发源码核对；不把这份静态解释当作设备、构建或外部服务已运行成功的证据。
