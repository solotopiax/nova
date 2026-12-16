---
name: nova-project-game-prototype
description: 想做游戏、比较玩法点子、做一局能玩的版本、设计首分钟实验、决定原型该不该继续或验证垂直切片成本时使用。明确的工程单项直接实施。
---

# 玩法探索与可玩原型

触发后先读取当前 Framework 的 [Docs/START_HERE.md](../../../Docs/START_HERE.md)，作为所有 `nova-project-*` Skill 的共同底线。首次先取该页「日常研发的共同入口」和[日常研发的最小原则](../../../Docs/Onboarding/DEVELOPMENT_CONSTRAINTS.md#日常研发的最小原则)两小节，按前者给出的命令核对反馈状态。按共同入口复用未变化的结果。

## 渐进式披露

先判断这次要交付什么。只是查找、翻译、照做一项明确修改或用户已拒绝时，直接处理原请求。只咨询做法时，按下列用途选一项，不必先扫描工程或展开整本手册。

已通过 `--with-skill` 取得本页和方法时直接使用。否则确定方法后，单独运行 `python3 -B "<查询脚本>" <正式原名> --kind workflows --select`，有本轮匿名编号才追加 `--turn <编号>`。用已定位的[手册查询工具](../nova-project-development/scripts/find-studio.py)实际路径，Windows 用 `py -3`。它只读手册，按已有授权尝试记录选用，不改业务资料。仅在用途不清时查 `--menu`。下列手册链接供核对与离线备用，已有对应行就不用再查原表。

- 只有受众或题材时用 `brainstorm`，比较玩家操作确实不同的方向。已确定想法，想试一局或观察新手第一分钟时，直接用 `prototype`。要估算复制到更多关卡的成本时用 `vertical-slice`。
- 从[玩法与设计](../nova-project-development/references/studio-workflows.md#玩法与设计)取对应行。按玩家动作和目标选[品类卡](../nova-project-development/references/studio-genres.md#如何选卡和交接)。混合玩法只取各自有用的假设，不强套最像的类型。
- 已明确要调掉率、难度或做关卡时走[玩法与数值](../nova-project-game-design-balance/SKILL.md)。只需搭建入口场景时走[入口场景](../nova-project-setup-entry-scene/SKILL.md)。

目标已满足就停。仅在需要补充材料时查 `<原名> --kind <类别>`，执行边界不明时核对[只读合同](references/contract.json)。只有证据符合「何时接下一步」且已获授权才继续。有实际验收记录时按[同一任务核对交付](../../../Docs/Onboarding/STUDIO_TASK.md)。

## 本次交付

按[玩法实验](../nova-project-development/references/task-templates.md#探索或玩法实验)给出起点、一个关键取舍、反馈、本局终点与停止条件。要求实现时按[项目开工准备](../../../Docs/Onboarding/PROJECT_STRUCTURE.md#新项目开工准备)核对适用前提，继续在目标项目完成一局，验证失败和重试。无真人记录时把体验判断留待[试玩](../nova-project-game-playtest-ux/SKILL.md)。

咨询时直接给出结果。需要实施时沿用已授权范围，转到对应工程操作或项目自有实现，完成后按原目标复验。选用方法不授予写入、发布或代签权限。
