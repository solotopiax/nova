---
name: nova-project-game-architecture-review
description: 游戏架构选型、决策和约束摘要、源码反推文档、实现一致性、代码审查、技术债、项目防护复核或制作方法评估。单点编译或设备错误走专项诊断。
---

# 游戏工程方案与审查

触发后先读取当前 Framework 的 [Docs/START_HERE.md](../../../Docs/START_HERE.md)，作为所有 `nova-project-*` Skill 的共同底线。

## 渐进式披露

按[只读合同](references/contract.json)结合项目现状和上下文判断用户想得到什么。仅在确实需要时读命中方法和相关材料。

- 新建架构用 `create-architecture`，记录选择用 `architecture-decision`，核对需求覆盖用 `architecture-review`。从已有实现补说明用 `reverse-document`，比对多处事实用 `consistency-check`。
- 审改动用 `code-review`，排技术债用 `tech-debt`，仅核对自有代码的防护与敏感数据处理用 `security-audit`，按[技术设计与审查](../nova-project-development/references/studio-workflows.md#技术设计与审查)取所需方法。
- 归纳已接受的[架构约束](../nova-project-development/references/studio-workflows.md#玩法与设计)用 `create-control-manifest`。验证制作方法用 `skill-test`，分析为何经常选错或多做用 `skill-improve`，见[方法维护](../nova-project-development/references/studio-workflows.md#方法维护)。单次构建失败走[构建诊断](../nova-project-diagnose-build/SKILL.md)。

已确定方法且本轮提供了匿名编号时，用[手册查询](../nova-project-development/scripts/find-studio.py)加 `<正式原名> --kind workflows --select --turn <匿名编号>` 一次取得正文并选用。只查候选时省略选用和轮次参数。也可直接离线读手册，无需开启观测。

## 本次交付

按[契约变更](../nova-project-development/references/task-templates.md#重构或契约变更)核对需求、真实调用、数据归属与失败路径。按影响排序，指出文件位置、依据、风险和验证步骤。未决方案标为候选。方法评估同时检查该触发和不该触发的请求，不自动修改工具。

咨询时直接给出结果。需要实施时沿用已授权范围，转到对应工程操作或项目自有实现，完成后按原目标复验。选用方法不授予写入、发布或代签权限。
