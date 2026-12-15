---
name: nova-project-game-design-balance
description: 设计玩法、关卡与战斗，推算奖励、资源收支、抽取保底、进度或难度，评审玩法文档和联动影响时使用。只导出现成表格时无需分析。
---

# 玩法、关卡与数值平衡

触发后先读取当前 Framework 的 [Docs/START_HERE.md](../../../Docs/START_HERE.md)，作为所有 `nova-project-*` Skill 的共同底线。

## 渐进式披露

按[只读合同](references/contract.json)结合项目现状和上下文判断用户想得到什么。仅在确实需要时读命中方法和相关材料。

- 改一处规则用 `quick-design`，形成系统规格用 `design-system`，查系统依赖用 `map-systems`。评一份设计用 `design-review`，交叉检查多份用 `review-all-gdds`，已有修改需追踪影响用 `propagate-design-change`。
- 收支、保底、强度与难度用 `balance-check`，按[玩法与设计](../nova-project-development/references/studio-workflows.md#玩法与设计)核对口径。战斗遭遇用 `team-combat`，一段可玩关卡用 `team-level`，对应[内容与表现](../nova-project-development/references/studio-workflows.md#内容与表现)。
- 只导出现有配置表走[数据表导出](../nova-project-export-tables/SKILL.md)。只接已有场景走[内容场景接入](../nova-project-integrate-content-scene/SKILL.md)。

确定方法后，用[手册查询](../nova-project-development/scripts/find-studio.py)加 `<正式原名> --kind workflows --select --turn <本轮匿名编号>` 一次取得做法与完成条件。缺编号就省略 `--turn` 及其参数。只看用途用 `--menu`。均可离线使用。

达到当前目标就停。仅在证据符合「何时接下一步」且用户授权涵盖后续任务时继续。参考资料按需用 `<原名> --kind <类别>` 查阅，不批量选用。有实际验收记录时才按[同一任务核对交付](../../../Docs/Onboarding/STUDIO_TASK.md)。

## 本次交付

把玩家动作、状态变化、反馈和失败重试写到同一个例子里。数值问题给公式、单位、正常值与边界值。[掉落与保底算例](../nova-project-development/references/studio-templates.md#掉落与保底算例)只作方法参考。分开写平均耗时和能保证的上限，缺概率或重置规则时给参数式，不编造数据。

咨询时直接给出结果。需要实施时沿用已授权范围，转到对应工程操作或项目自有实现，完成后按原目标复验。选用方法不授予写入、发布或代签权限。
