---
name: nova-project-game-playtest-ux
description: 准备真人试玩、整理玩家原话、找新手卡点、设计页面进退流程、评审现有界面是否容易误操作、安排美术和程序交接页面或打磨操作手感时使用。只按指定值改控件或导出界面数据时走对应工程操作。
---

# 真人试玩与交互复测

触发后先读取当前 Framework 的 [Docs/START_HERE.md](../../../Docs/START_HERE.md)，作为所有 `nova-project-*` Skill 的共同底线。首次先取该页「日常研发的共同入口」和[日常研发的最小原则](../../../Docs/Onboarding/DEVELOPMENT_CONSTRAINTS.md#日常研发的最小原则)两小节，按前者给出的命令核对反馈状态。按共同入口复用未变化的结果。

## 渐进式披露

先判断这次要交付什么。只是查找、翻译、照做一项明确修改或用户已拒绝时，直接处理原请求。只咨询做法时，按下列用途选一项，不必先扫描工程或展开整本手册。

已通过 `--with-skill` 取得本页和方法时直接使用。否则确定方法后，单独运行 `python3 -B "<查询脚本>" <正式原名> --kind workflows --select`，有本轮匿名编号才追加 `--turn <编号>`。用已定位的[手册查询工具](../nova-project-development/scripts/find-studio.py)实际路径，Windows 用 `py -3`。它只读手册，按已有授权尝试记录选用，不改业务资料。仅在用途不清时查 `--menu`。下列手册链接供核对与离线备用，已有对应行就不用再查原表。

- 准备试玩或已有玩家反馈用 `playtest-report`，参见[质量与试玩](../nova-project-development/references/studio-workflows.md#质量与试玩)。要新设计玩家路径用 `ux-design`，审查现有界面可用性用 `ux-review`，多人交付完整页面用 `team-ui`，打磨已有反馈用 `team-polish`，见[内容与表现](../nova-project-development/references/studio-workflows.md#内容与表现)。
- 只移动指定按钮走[已有界面更新](../nova-project-update-ui-view/SKILL.md)。要判断候选版测试证据是否充分，转[质量验收](../nova-project-game-qa-testing/SKILL.md)。

目标已满足就停。仅在需要补充材料时查 `<原名> --kind <类别>`，执行边界不明时核对[只读合同](references/contract.json)。只有证据符合「何时接下一步」且已获授权才继续。有实际验收记录时按[同一任务核对交付](../../../Docs/Onboarding/STUDIO_TASK.md)。

## 本次交付

交互设计给出正常操作和失败后如何返回。评审现有页面时，指出玩家在哪一步可能误操作、依据是什么、可以怎样复测。只有截图时标明推测，不推断玩家实际做过什么。多人交付页面时列明状态、各自交付物和验收动作。改善手感时先选一个动作，保留调整前后的同条件对比。

涉及真人试玩时，按[试玩与复测](../nova-project-development/references/task-templates.md#试玩与复测)分两种交付。还没有记录时，给玩家一句情境任务，把正确路径与观察标准单独留给主持人。已有笔记时，分开写行为、原话、可能原因与下一次观察。记录是否求助、首个动作和停顿，用相同初始状态复测，注明老玩家是否已学会操作。自测不能替代真人。

咨询时直接给出结果。需要实施时沿用已授权范围，转到对应工程操作或项目自有实现，完成后按原目标复验。选用方法不授予写入、发布或代签权限。
