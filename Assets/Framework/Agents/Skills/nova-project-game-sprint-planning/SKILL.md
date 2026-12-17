---
name: nova-project-game-sprint-planning
description: 按人力和期限判断工期、能否按时交付用 estimate。已有工作量，要排先后、分到人或留出验收时间用 sprint-plan。也用于个人或团队拆需求、查进度、砍范围、判断开工和阶段条件、复盘。只整理已有排期表或执行已定改动时直接处理。
---

# 需求拆分、排期与里程碑

触发后先读取当前 Framework 的 [Docs/START_HERE.md](../../../Docs/START_HERE.md)，作为所有 `nova-project-*` Skill 的共同底线。首次先取该页「日常研发的共同入口」和[日常研发的最小原则](../../../Docs/Onboarding/DEVELOPMENT_CONSTRAINTS.md#日常研发的最小原则)两小节，按前者给出的命令核对反馈状态。按共同入口复用未变化的结果。

## 渐进式披露

先判断这次要交付什么。只是查找、翻译、照做一项明确修改或用户已拒绝时，直接处理原请求。只咨询做法时，按下列用途选一项，不必先扫描工程或展开整本手册。

已通过 `--with-skill` 取得本页和方法时直接使用。否则确定方法后，单独运行 `python3 -B "<查询脚本>" <正式原名> --kind workflows --select`，有本轮匿名编号才追加 `--turn <编号>`。用已定位的[手册查询工具](../nova-project-development/scripts/find-studio.py)实际路径，Windows 用 `py -3`。它只读手册，按已有授权尝试记录选用，不改业务资料。仅在用途不清时查 `--menu`。下列手册链接供核对与离线备用，已有对应行就不用再查原表。

- 分解大目标用 `create-epics`，拆出能单验的小步用 `create-stories`，检查开工条件用 `story-readiness`。估工期用 `estimate`，排迭代用 `sprint-plan`，核进度用 `sprint-status`。
- 里程碑评审用 `milestone-review`，核阶段转换条件用 `gate-check`，复盘用 `retrospective`。查原承诺是否偏离用 `scope-check`，要做删减取舍用 `cut`，见[范围取舍](../nova-project-development/references/studio-workflows.md#玩法与设计)。
- 查[排期与交接](../nova-project-development/references/studio-workflows.md#排期与交接)时，`dev-story`、`story-done` 仅在用户明确点名相应方法时选用。普通开发要求转对应工程操作，询问能否关闭时先[检查验收证据](../nova-project-game-qa-testing/SKILL.md)，不自行关闭需求。

目标已满足就停。仅在需要补充材料时查 `<原名> --kind <类别>`，执行边界不明时核对[只读合同](references/contract.json)。只有证据符合「何时接下一步」且已获授权才继续。有实际验收记录时按[同一任务核对交付](../../../Docs/Onboarding/STUDIO_TASK.md)。

## 本次交付

先扣掉已知等待和支持成本。单人按依赖安排顺序，多人按[交接条件](../nova-project-development/references/studio-roles.md#怎样交接)定接收人，同一场景或源表只安排一名写入者。给出能独立验收的最小交付、延期项及理由。保留缺少的决定，不把排期当完成进度。

咨询时直接给出结果。需要实施时沿用已授权范围，转到对应工程操作或项目自有实现，完成后按原目标复验。选用方法不授予写入、发布或代签权限。
