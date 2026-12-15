---
name: nova-project-game-sprint-planning
description: 一个人或团队要拆需求、估工期、排迭代、查进度、砍范围、判断能否开工或进入下一阶段、复盘时使用。请求已明确的一项工程改动可直接完成。
---

# 需求拆分、排期与里程碑

触发后先读取当前 Framework 的 [Docs/START_HERE.md](../../../Docs/START_HERE.md)，作为所有 `nova-project-*` Skill 的共同底线。

## 渐进式披露

按[只读合同](references/contract.json)结合项目现状和上下文判断用户想得到什么。仅在确实需要时读命中方法和相关材料。

- 分解大目标用 `create-epics`，拆出能单验的小步用 `create-stories`，检查开工条件用 `story-readiness`。估工期用 `estimate`，排迭代用 `sprint-plan`，核进度用 `sprint-status`。
- 里程碑评审用 `milestone-review`，核阶段转换条件用 `gate-check`，复盘用 `retrospective`。查原承诺是否偏离用 `scope-check`，要做删减取舍用 `cut`，见[范围取舍](../nova-project-development/references/studio-workflows.md#玩法与设计)。
- 查[排期与交接](../nova-project-development/references/studio-workflows.md#排期与交接)时，`dev-story`、`story-done` 仅在用户明确点名相应方法时选用。普通开发要求转对应工程操作，询问能否关闭时先[检查验收证据](../nova-project-game-qa-testing/SKILL.md)，不自行关闭需求。

确定方法后，用[手册查询](../nova-project-development/scripts/find-studio.py)加 `<正式原名> --kind workflows --select --turn <本轮匿名编号>` 一次取得做法与完成条件。缺编号就省略 `--turn` 及其参数。只看用途用 `--menu`。均可离线使用。

达到当前目标就停。仅在证据符合「何时接下一步」且用户授权涵盖后续任务时继续。参考资料按需用 `<原名> --kind <类别>` 查阅，不批量选用。有实际验收记录时才按[同一任务核对交付](../../../Docs/Onboarding/STUDIO_TASK.md)。

## 本次交付

先扣掉已知等待和支持成本。单人按依赖安排顺序，多人按[交接条件](../nova-project-development/references/studio-roles.md#怎样交接)定接收人，同一场景或源表只安排一名写入者。给出能独立验收的最小交付、延期项及理由。保留缺少的决定，不把排期当完成进度。

咨询时直接给出结果。需要实施时沿用已授权范围，转到对应工程操作或项目自有实现，完成后按原目标复验。选用方法不授予写入、发布或代签权限。
