---
name: nova-project-game-prototype
description: 想做游戏、比较玩法点子、做一局能玩的版本、设计首分钟实验、决定原型该不该继续或验证垂直切片成本时使用。明确的工程单项直接实施。
---

# 玩法探索与可玩原型

触发后先读取当前 Framework 的 [Docs/START_HERE.md](../../../Docs/START_HERE.md)，作为所有 `nova-project-*` Skill 的共同底线。

## 渐进式披露

按[只读合同](references/contract.json)结合项目现状和上下文判断用户想得到什么。仅在确实需要时读命中方法和相关材料。

- 只有受众或题材时用 `brainstorm`，比较玩家操作确实不同的方向。已确定想法，想试一局或观察新手第一分钟时，直接用 `prototype`。要估算复制到更多关卡的成本时用 `vertical-slice`。
- 从[玩法与设计](../nova-project-development/references/studio-workflows.md#玩法与设计)取对应行。按玩家动作和目标选[品类卡](../nova-project-development/references/studio-genres.md#如何选卡和交接)。混合玩法只取各自有用的假设，不强套最像的类型。
- 已明确要调掉率、难度或做关卡时走[玩法与数值](../nova-project-game-design-balance/SKILL.md)。只需搭建入口场景时走[入口场景](../nova-project-setup-entry-scene/SKILL.md)。

已确定方法且本轮提供了匿名编号时，用[手册查询](../nova-project-development/scripts/find-studio.py)加 `<正式原名> --kind workflows --select --turn <匿名编号>` 一次取得正文并选用。只查候选时省略选用和轮次参数。也可直接离线读手册，无需开启观测。

## 本次交付

按[玩法实验](../nova-project-development/references/task-templates.md#探索或玩法实验)给出起点、一个关键取舍、反馈、本局终点与停止条件。要求实现时按[项目开工准备](../../../Docs/Onboarding/PROJECT_STRUCTURE.md#新项目开工准备)核对适用前提，继续在目标项目完成一局，验证失败和重试。无真人记录时把体验判断留待[试玩](../nova-project-game-playtest-ux/SKILL.md)。

咨询时直接给出结果。需要实施时沿用已授权范围，转到对应工程操作或项目自有实现，完成后按原目标复验。选用方法不授予写入、发布或代签权限。
