---
name: nova-project-game-onboarding-handoff
description: 首次用 Unity 做游戏、已有项目接入 Nova、成员换手、判断项目阶段、从中断处继续或确定下一步时使用。已有具体故障直接诊断。
---

# 开工与项目交接

触发后先读取当前 Framework 的 [Docs/START_HERE.md](../../../Docs/START_HERE.md)，作为所有 `nova-project-*` Skill 的共同底线。首次先取该页「日常研发的共同入口」和[日常研发的最小原则](../../../Docs/Onboarding/DEVELOPMENT_CONSTRAINTS.md#日常研发的最小原则)两小节，按前者给出的命令核对反馈状态。按共同入口复用未变化的结果。

## 渐进式披露

先判断这次要交付什么。只是查找、翻译、照做一项明确修改或用户已拒绝时，直接处理原请求。只咨询做法时，按下列用途选一项，不必先扫描工程或展开整本手册。

已通过 `--with-skill` 取得本页和方法时直接使用。否则确定方法后，单独运行 `python3 -B "<查询脚本>" <正式原名> --kind workflows --select`，有本轮匿名编号才追加 `--turn <编号>`。用已定位的[手册查询工具](../nova-project-development/scripts/find-studio.py)实际路径，Windows 用 `py -3`。它只读手册，按已有授权尝试记录选用，不改业务资料。仅在用途不清时查 `--menu`。下列手册链接供核对与离线备用，已有对应行就不用再查原表。

- 第一次开工用 `start`，带来已有游戏用 `adopt`，新成员接岗用 `onboard`。已明确要做能玩的一局时，直接进入[玩法原型](../nova-project-game-prototype/SKILL.md)。
- 续做时用 `next-step` 从最新可验证进度选一步。阶段不明用 `project-stage-detect`。核对制作约定的生效来源用 `project-settings`，准备引擎环境用 `setup-engine`。
- 从[接手项目](../nova-project-development/references/studio-workflows.md#接手项目)核对所选行。已知启动报错直接走[启动诊断](../nova-project-diagnose-startup/SKILL.md)，单独检查环境走[工程就绪](../nova-project-check-readiness/SKILL.md)。

目标已满足就停。仅在需要补充材料时查 `<原名> --kind <类别>`，执行边界不明时核对[只读合同](references/contract.json)。只有证据符合「何时接下一步」且已获授权才继续。有实际验收记录时按[同一任务核对交付](../../../Docs/Onboarding/STUDIO_TASK.md)。

## 本次交付

按[交接或恢复](../nova-project-development/references/task-templates.md#交接或恢复)只列当前版本、进入方式、已验证进度、阻塞与接手人的第一步。保留未完成事务的位置。团队交接让接收方独立复现，单人续做用现场事实校正旧记录。

咨询时直接给出结果。需要实施时沿用已授权范围，转到对应工程操作或项目自有实现，完成后按原目标复验。选用方法不授予写入、发布或代签权限。
