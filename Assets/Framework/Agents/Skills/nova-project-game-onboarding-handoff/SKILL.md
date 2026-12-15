---
name: nova-project-game-onboarding-handoff
description: 首次用 Unity 做游戏、已有项目接入 Nova、成员换手、判断项目阶段、从中断处继续或确定下一步时使用。已有具体故障直接诊断。
---

# 开工与项目交接

触发后先读取当前 Framework 的 [Docs/START_HERE.md](../../../Docs/START_HERE.md)，作为所有 `nova-project-*` Skill 的共同底线。

## 渐进式披露

按[只读合同](references/contract.json)结合项目现状和上下文判断用户想得到什么。仅在确实需要时读命中方法和相关材料。

- 第一次开工用 `start`，带来已有游戏用 `adopt`，新成员接岗用 `onboard`。已明确要做能玩的一局时，直接进入[玩法原型](../nova-project-game-prototype/SKILL.md)。
- 续做时用 `next-step` 从最新可验证进度选一步。阶段不明用 `project-stage-detect`。核对制作约定的生效来源用 `project-settings`，准备引擎环境用 `setup-engine`。
- 从[接手项目](../nova-project-development/references/studio-workflows.md#接手项目)核对所选行。已知启动报错直接走[启动诊断](../nova-project-diagnose-startup/SKILL.md)，单独检查环境走[工程就绪](../nova-project-check-readiness/SKILL.md)。

已确定方法且本轮提供了匿名编号时，用[手册查询](../nova-project-development/scripts/find-studio.py)加 `<正式原名> --kind workflows --select --turn <匿名编号>` 一次取得正文并选用。只查候选时省略选用和轮次参数。也可直接离线读手册，无需开启观测。

## 本次交付

按[交接或恢复](../nova-project-development/references/task-templates.md#交接或恢复)只列当前版本、进入方式、已验证进度、阻塞与接手人的第一步。保留未完成事务的位置。团队交接让接收方独立复现，单人续做用现场事实校正旧记录。

咨询时直接给出结果。需要实施时沿用已授权范围，转到对应工程操作或项目自有实现，完成后按原目标复验。选用方法不授予写入、发布或代签权限。
