---
name: nova-project-game-design-balance
description: 反推玩家达标要多久、资源够玩几次或奖励、掉率、保底、消耗和难度该怎么设，比较不同数值对玩家的影响，用 balance-check。也用于玩法、关卡与战斗设计，评审规则和改动影响。只算给定数字的合计、查原值或导出现成表格时直接处理。
---

# 玩法、关卡与数值平衡

触发后先读取当前 Framework 的 [Docs/START_HERE.md](../../../Docs/START_HERE.md)，作为所有 `nova-project-*` Skill 的共同底线。首次先取该页「日常研发的共同入口」和[日常研发的最小原则](../../../Docs/Onboarding/DEVELOPMENT_CONSTRAINTS.md#日常研发的最小原则)两小节，按前者给出的命令核对反馈状态。按共同入口复用未变化的结果。

## 渐进式披露

先判断这次要交付什么。只是查找、翻译、照做一项明确修改或用户已拒绝时，直接处理原请求。只咨询做法时，按下列用途选一项，不必先扫描工程或展开整本手册。

已通过 `--with-skill` 取得本页和方法时直接使用。否则确定方法后，单独运行 `python3 -B "<查询脚本>" <正式原名> --kind workflows --select`，有本轮匿名编号才追加 `--turn <编号>`。用已定位的[手册查询工具](../nova-project-development/scripts/find-studio.py)实际路径，Windows 用 `py -3`。它只读手册，按已有授权尝试记录选用，不改业务资料。仅在用途不清时查 `--menu`。下列手册链接供核对与离线备用，已有对应行就不用再查原表。

- 改一处规则用 `quick-design`，形成系统规格用 `design-system`，查系统依赖用 `map-systems`。评一份设计用 `design-review`，交叉检查多份用 `review-all-gdds`，已有修改需追踪影响用 `propagate-design-change`。
- 收支、保底、强度与难度用 `balance-check`，按[玩法与设计](../nova-project-development/references/studio-workflows.md#玩法与设计)核对口径。求最少局数时验证少一局不够，求最多次数时验证再来一次会超出。按实际结算时刻检查恢复、上限和取整。战斗遭遇用 `team-combat`，一段可玩关卡用 `team-level`，对应[内容与表现](../nova-project-development/references/studio-workflows.md#内容与表现)。
- 只导出现有配置表走[数据表导出](../nova-project-export-tables/SKILL.md)。只接已有场景走[内容场景接入](../nova-project-integrate-content-scene/SKILL.md)。

目标已满足就停。仅在需要补充材料时查 `<原名> --kind <类别>`，执行边界不明时核对[只读合同](references/contract.json)。只有证据符合「何时接下一步」且已获授权才继续。有实际验收记录时按[同一任务核对交付](../../../Docs/Onboarding/STUDIO_TASK.md)。

## 本次交付

把玩家动作、状态变化、反馈和失败重试写到同一个例子里。数值问题给公式、单位、正常值与边界值。[掉落与保底算例](../nova-project-development/references/studio-templates.md#掉落与保底算例)只作方法参考。分开写平均耗时和能保证的上限，缺概率或重置规则时给参数式，不编造数据。

咨询时直接给出结果。需要实施时沿用已授权范围，转到对应工程操作或项目自有实现，完成后按原目标复验。选用方法不授予写入、发布或代签权限。
