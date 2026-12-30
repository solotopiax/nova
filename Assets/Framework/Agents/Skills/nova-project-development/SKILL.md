---
name: nova-project-development
description: 在 Nova 项目设计玩法、关卡或数值，组织内容制作、真人试玩、需求验收和团队交接，或按 Game Studios 原名查找方法时使用。也用于比较方案、梳理复杂需求和阶段依赖。明确的单点操作直接进入已有 Operation。
---

# 游戏制作与复杂需求梳理

触发后先读取当前 Framework 的 [Docs/START_HERE.md](../../../Docs/START_HERE.md)，作为所有 `nova-project-*` Skill 的共同底线。

有具体制作目标时从[共同入口](../../../Docs/START_HERE.md#日常研发的共同入口)选相应方法。本入口也接受一句话的制作需求、原名查询和多阶段协作，无需先证明需求复杂。日常原则由上述共同入口读取，完整做法维护在[方法手册](../../../Docs/Onboarding/AI_DEVELOPMENT_WORKFLOW.md)，无需先调用本 Skill 才遵循。机器分类仍为 Router，自身只读，不建立固定 Operation DAG。以下相对链接以当前已解析包内的本 Skill 真源为基准，项目投影仅供发现。

## 渐进式披露

新项目准备时发现 App 或 SDK 外部配置缺失，主动推荐[从运营后台预览并导入 ConfigMaster](../nova-project-configure-runtime/SKILL.md#线上物料)。仅作推荐，不自行读取凭据或发起同步。没有已发布物料时继续本地准备。

- 先读 [contract.json](references/contract.json)，确认本次需要梳理的问题及已有事实。
- 按[阅读导航](../../../Docs/Onboarding/AI_DEVELOPMENT_WORKFLOW.md#按需阅读导航)只读当前决策分支。需要设计、制作、试玩或交接时，从下表进入对应小节。
- 仅在用户分析方法依据或评估取舍时读取[来源分析](references/source-analysis.md)。
- 明确的单点小改和已有固定操作直接进入相应任务，不经过本 Skill，也不展开方法全文。

| 项目组的说法 | 本次取用的材料和产物 |
| --- | --- |
| “把这个玩法做成能玩一局的版本” | 用[玩法实验](references/task-templates.md#探索或玩法实验)定一个玩家动作、一个关键取舍和可观察的结束条件。实现交给对应的项目代码、UI、存档等入口。 |
| “想做逻辑解谜，新手第一分钟试什么” | 从[玩法品类卡](references/studio-genres.md)挑符合本项目的一项假设，交出可观察的玩家动作和会让你改变决定的结果。 |
| “算一下保底后多久能换到奖励”“改键和阿拉伯语怎么验” | 取用[掉落与保底算例](references/studio-templates.md#掉落与保底算例)、[无障碍功能复测](references/studio-templates.md#无障碍功能复测)或[本地化制作与逐语言验收](references/studio-templates.md#本地化制作与逐语言验收)。执行时使用项目自己的规则、数据和目标设备。 |
| “准备一次试玩”“玩家说撤销难找，怎么复测” | 用[试玩与复测](references/task-templates.md#试玩与复测)写不提示解法的任务，按观察和版本决定是否调整。已有结构化记录时可用[显式检查](references/studio-checks.md)核对。 |
| “关卡、美术和音频各交什么”“下周能不能上” | 从[制作工作流](references/studio-workflows.md)选本次工作，按需使用[对应模板](references/studio-templates.md)。实施与渠道回执交回项目已有工具。 |
| “原型做到哪一步该停”“这个版本谁签字，缺什么要退回” | 在[分步制作手册](references/studio-procedures.md)查当前步骤、失败后如何继续，在[专业评审](references/studio-reviews.md)查所需证据和谁来决定。 |
| “我一人怎么做”“另一名成员怎么接手” | 从[岗位与交付](references/studio-roles.md)确定谁决策、谁制作、谁复核；把同一版本的入口、复现和待办填入[交接记录](references/task-templates.md#交接或恢复)。 |
| “QA 说测完了，这一版能放行吗” | 用[需求验收与放行](references/studio-checks.md#需求验收与放行)对照原需求和同版结果。列明已观察到的失败、漏测的阻断项和可后续处理的建议。项目负责人决定放行。 |

消费项目从工程根目录执行以下命令。每次开始或恢复任务都先按共同入口完成五项检查。速查、选用和 `--local-only` 都要核对当前包及受管入口。无法确认时保留现场，按[同步诊断](../../../Docs/Editor/EditorUtil/EditorUtil.AgentSkills/EditorUtil.AgentSkills.md#制作入口缺失或仍显示旧候选)处理。不要切换到包目录重试或沿用旧会话命令。

用户描述了场景但没说方法名时，先按要交付的结果选择。候选可能有误或遗漏。知道方向但不确定方法时，用 `python3 -B "<FrameworkRoot>/Agents/Skills/nova-project-development/scripts/find-studio.py" --menu qa-testing playtest-ux` 对照功能测试和真人试玩。可换成任一入口的短名或完整技能名。方向未定才用 `--menu` 看可用方法。只在不同理解会影响交付时问一个关键问题。

首次查阅可用 `python3 -B "<FrameworkRoot>/Agents/Skills/nova-project-development/scripts/find-studio.py" --menu qa-testing playtest-ux --with-basics` 同时取得当前包的两段共同说明与所选方向的用途。省略分组名可以对照全部自然入口。已读过且未变化时只查需要的部分。速查始终只读，可以保留提示中的 `--local-only`，不登记选用，也不替代共同入口中的授权检查。

用原名、短词或一句需求定位材料时，可使用随包的[游戏制作手册查询](scripts/find-studio.py)。例如从当前工程根目录运行 `python3 -B "<FrameworkRoot>/Agents/Skills/nova-project-development/scripts/find-studio.py" sprint-plan` 或 `python3 -B "<FrameworkRoot>/Agents/Skills/nova-project-development/scripts/find-studio.py" 数值平衡 --kind workflows`。Windows 将 `python3` 换成 `py -3`。同名条目可按岗位、工作流、模板、品类或专业评审区分。结果给出相应手册和行号，项目组也可直接使用上表。

整句检索没有找到条目时，命令仍返回退出码 `1`。若出现分组短名，助手按目标自行用 `--menu` 查用途，无需让用户改写需求。只查清单里有没有某一项时直接查原表。要判断已有证据能否证明需求达成时再查验收方法。

项目已确定本次要用的方法时，指定类别和精确原名，另外加 `--select`。例如 `python3 -B "<FrameworkRoot>/Agents/Skills/nova-project-development/scripts/find-studio.py" sprint-plan --kind workflows --with-skill --select` 一次取得排期入口全文、做法和完成条件，已读过入口时可省略 `--with-skill`。用 `python3 -B "<FrameworkRoot>/Agents/Skills/nova-project-development/scripts/find-studio.py" QL-STORY-READY --kind reviews --select` 选用评审。若提交提示已给出本轮匿名编号，使用正式原名并加 `--turn <本轮编号>`，不要猜测编号或串用其他轮次。选用只确认本次选择，不修改项目资料，也不表示已执行或通过。查找候选时省略 `--select`。

提示给出唯一方法时，先核对用途。已知局数求合计或余额就直接回答。反推玩家达标要多久、资源够玩几次或参数该设多少时，用 `balance-check` 验证临界值。选用工作流时可加 `--local-only`，仅接受正式编号，命令只读本地手册。提示已带此选项时保留它，不为查阅而开启观测。

要查看原版的完整字段或对照判断条件，可在工程根目录运行 `python3 -B "<FrameworkRoot>/Agents/Skills/nova-project-development/scripts/find-studio.py" --sources accessibility` 搜索随包原文，再用 `python3 -B "<FrameworkRoot>/Agents/Skills/nova-project-development/scripts/find-studio.py" --source .claude/docs/templates/accessibility-requirements.md` 打印整份原表。两步都可离线使用。原文中的模型、路径和命令属于原作者的项目，Nova 项目的执行方式按本项目规则决定。

团队约定了一版必须交哪些文件时，在[需求验收](references/studio-checks.md#需求验收与放行)中逐件列出，单人项目也可用同一份记录自查。希望 Codex 收尾时自动核对的项目可按[会话交付检查](../../../Docs/Onboarding/NOVA_ISSUES.md#在指定会话收尾时检查交付)启用，未启用时可以直接运行验收脚本。

查询、选用和检查都可离线运行。启用交付检查不会同时授权上报。仅在工程另行授权且服务支持时，[Nova 自动反馈](../../../Docs/Onboarding/NOVA_ISSUES.md)才会记录可唯一定位的查阅、显式选用和检查状态。使用关键词、列出原件或生成检查配置不会计为采用。要把项目已有的 QA 记录和交付证据关联到具体方法时，按需使用[按已有任务确认制作交付](../../../Docs/Onboarding/STUDIO_TASK.md)。

## 选用与接续

- 对照「何时接下一步」，用已有证据判断继续还是停止。当前交付已满足用户目标就停。只在授权范围内处理必要的下一项，避免在方法之间循环。按需参考中的 `类别:原名` 可用 `<原名> --kind <类别>` 单独查阅，不批量选用。
- 选用后按「执行步骤」处理本轮目标，用「交付与验收」核对实际结果。只需方案就说明初态、步骤和预期，不预设测试服、管理员权限或调时条件。已有任务记录时可复用[本机核对建议](../../../Docs/Onboarding/STUDIO_TASK.md#按结果交接)，未验项如实保留，不能代替接手人确认。
- 先识别想得到的结果，再看[工作流](references/studio-workflows.md)中对应的用途、做法和完成条件。没提示、同名或有多个候选时按上下文判断，允许改选或跳过。用户只是在引用用法、明确拒绝或已有具体工程操作时不展开制作流程。
- 只有一个建议也要核对它能否回答用户的问题。例如“报告上勾选了吗”直接查表，“这些记录能证明需求达成吗”要核对证据。需要专业判断但候选用途不符时，用 `--menu` 比对全部用途后再选。
- `dev-story`、`story-done`、`hotfix`、`day-one-patch`、`launch-checklist` 仅在明确点名时选用。出现相似词不代表同意实施、关闭、补丁或发布。普通上线咨询先核对版本、平台、证据与风险。
- 只需试玩提纲就给可执行的观察任务。已有玩家笔记时，分开记录看到的行为和待证实的原因，决定是否要改。已经授权修改时沿对应工程操作继续，用原目标和新版本实测，带上版本、结果和待办再交接。单人自查不充当独立复核。

## 梳理与交接

1. 从当前项目和用户目标中提取关键未知、可比较方案及真实依赖，区分需要先实验的问题和已有事实能直接决定的问题。只补问会改变方案的业务选择。
2. 按手册的命中分支形成最小实验，或排列可独立验收的小步。每步指明目标、已有能力、必要输入和验收信号；不预先展开未选操作的全部合同，不另建长期计划账本。
3. 目标明确后直接转入已有领域 Skill 或项目源码编辑路径继续已授权工作。仅领域入口不清时使用[项目任务路由](../nova-project-router/SKILL.md)，明确目标后不再在两个 Router 间循环。各操作仍满足其原写集、确认、锁、恢复和证据门，本 Skill 不授予这些权限。

用户要求把简报或试玩结论写进项目时，先定位项目已有需求单或指定文件，结束只读梳理，再按项目文档编辑规则更新该记录。用同一需求和构建标识找到已有小节，保留人工批注和原始观察；同一批材料重复整理时更新原处。未要求落盘时直接在对话交付。外部看板与发布沿用各自授权。

## 输出与完成边界

只要求分析或安排时，交付关键问题、取舍依据、下一步及必要输入；`success` 只表示梳理完成。要求实现时继续所选任务，最终按完整目标报告实际效果、证据、缺项和清场，不能用 Router 的静态成功代替功能交付。状态沿用 `success / partial / blocked / not_applicable`。
