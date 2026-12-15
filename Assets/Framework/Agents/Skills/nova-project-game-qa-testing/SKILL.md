---
name: nova-project-game-qa-testing
description: 需要 QA 计划、冒烟回归、长稳与性能验证、缺陷复现与排序、测试设施、多人验收或复核测试结论时使用。玩家体验反馈走试玩分析。
---

# 测试计划与质量验收

触发后先读取当前 Framework 的 [Docs/START_HERE.md](../../../Docs/START_HERE.md)，作为所有 `nova-project-*` Skill 的共同底线。

## 渐进式披露

按[只读合同](references/contract.json)结合项目现状和上下文判断用户想得到什么。仅在确实需要时读命中方法和相关材料。

- 做计划用 `qa-plan`，多人验收用 `team-qa`，审查现有结果用 `test-evidence-review`。整理一个故障的复现信息用 `bug-report`，多项排序用 `bug-triage`。
- 最短主路径用 `smoke-check`，持续运行用 `soak-test`，掉帧、内存或耗时定位用 `perf-profile`。反复验证已有行为用 `regression-suite`，测试时过时败用 `test-flakiness`。
- 建立测试入口用 `test-setup`，复用准备步骤用 `test-helpers`。按[质量与试玩](../nova-project-development/references/studio-workflows.md#质量与试玩)取对应行。观察真人感受走[试玩](../nova-project-game-playtest-ux/SKILL.md)，已有手机报错要现场排查走[设备诊断](../nova-project-diagnose-device-runtime/SKILL.md)。

确定方法后，用[手册查询](../nova-project-development/scripts/find-studio.py)加 `<正式原名> --kind workflows --select --turn <本轮匿名编号>` 一次取得做法与完成条件。缺编号就省略 `--turn` 及其参数。只看用途用 `--menu`。均可离线使用。

达到当前目标就停。仅在证据符合「何时接下一步」且用户授权涵盖后续任务时继续。参考资料按需用 `<原名> --kind <类别>` 查阅，不批量选用。有实际验收记录时才按[同一任务核对交付](../../../Docs/Onboarding/STUDIO_TASK.md)。

## 本次交付

按[需求验收与放行](../nova-project-development/references/studio-checks.md#需求验收与放行)逐项列版本、环境、起点、操作和预期。只有实测才填实际结果。分清通过、失败、待验和不适用。提前失败时保留失败事实和未覆盖时长。说明最少还要补什么，由项目负责人决定是否放行。

咨询时直接给出结果。需要实施时沿用已授权范围，转到对应工程操作或项目自有实现，完成后按原目标复验。选用方法不授予写入、发布或代签权限。
