---
name: nova-project-game-playtest-ux
description: 准备试玩、整理玩家笔记、定位新手卡点、复测操作是否易发现、设计或评审 UI 流程、打磨手感时使用。只改明确控件时走界面更新。
---

# 真人试玩与交互复测

触发后先读取当前 Framework 的 [Docs/START_HERE.md](../../../Docs/START_HERE.md)，作为所有 `nova-project-*` Skill 的共同底线。

## 渐进式披露

按[只读合同](references/contract.json)结合项目现状和上下文判断用户想得到什么。仅在确实需要时读命中方法和相关材料。

- 准备试玩或已有玩家反馈用 `playtest-report`，参见[质量与试玩](../nova-project-development/references/studio-workflows.md#质量与试玩)。要新设计玩家路径用 `ux-design`，审查现有界面可用性用 `ux-review`，多人交付完整页面用 `team-ui`，打磨已有反馈用 `team-polish`，见[内容与表现](../nova-project-development/references/studio-workflows.md#内容与表现)。
- 只移动指定按钮走[已有界面更新](../nova-project-update-ui-view/SKILL.md)。要判断候选版测试证据是否充分，转[质量验收](../nova-project-game-qa-testing/SKILL.md)。

确定方法后，用[手册查询](../nova-project-development/scripts/find-studio.py)加 `<正式原名> --kind workflows --select --turn <本轮匿名编号>` 一次取得做法与完成条件。缺编号就省略 `--turn` 及其参数。只看用途用 `--menu`。均可离线使用。

达到当前目标就停。仅在证据符合「何时接下一步」且用户授权涵盖后续任务时继续。参考资料按需用 `<原名> --kind <类别>` 查阅，不批量选用。有实际验收记录时才按[同一任务核对交付](../../../Docs/Onboarding/STUDIO_TASK.md)。

## 本次交付

按[试玩与复测](../nova-project-development/references/task-templates.md#试玩与复测)分两种交付。还没有记录时，给玩家一句情境任务，把正确路径与观察标准单独留给主持人。已有笔记时，分开写行为、原话、可能原因与下一次观察。记录是否求助、首个动作和停顿，用相同初始状态复测，注明老玩家是否已学会操作。自测不能替代真人。

咨询时直接给出结果。需要实施时沿用已授权范围，转到对应工程操作或项目自有实现，完成后按原目标复验。选用方法不授予写入、发布或代签权限。
