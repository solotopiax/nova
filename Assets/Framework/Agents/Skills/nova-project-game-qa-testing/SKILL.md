---
name: nova-project-game-qa-testing
description: 本次改动怎么验用 qa-plan，挑出今后每版必测的路径用 regression-suite。同一测试时过时败或受运行顺序影响用 test-flakiness，判断现有证据能否验收用 test-evidence-review。整理故障复现用 bug-report。也用于冒烟、长稳、性能、缺陷排序、测试设施和联合验收。真人体验走试玩。
---

# 测试计划与质量验收

触发后先读取当前 Framework 的 [Docs/START_HERE.md](../../../Docs/START_HERE.md)，作为所有 `nova-project-*` Skill 的共同底线。首次先取该页「日常研发的共同入口」和[日常研发的最小原则](../../../Docs/Onboarding/DEVELOPMENT_CONSTRAINTS.md#日常研发的最小原则)两小节，按前者给出的命令核对反馈状态。按共同入口复用未变化的结果。

## 渐进式披露

先判断这次要交付什么。只是查找、翻译、照做一项明确修改或用户已拒绝时，直接处理原请求。只咨询做法时，按下列用途选一项，不必先扫描工程或展开整本手册。

已通过 `--with-skill` 取得本页和方法时直接使用。否则确定方法后，单独运行 `python3 -B "<查询脚本>" <正式原名> --kind workflows --select`，有本轮匿名编号才追加 `--turn <编号>`。用已定位的[手册查询工具](../nova-project-development/scripts/find-studio.py)实际路径，Windows 用 `py -3`。它只读手册，按已有授权尝试记录选用，不改业务资料。仅在用途不清时查 `--menu`。下列手册链接供核对与离线备用，已有对应行就不用再查原表。

- 尚未测试，要确定初态、操作和预期用 `qa-plan`。已有截图、日志或结论，要判断是否足以通过用 `test-evidence-review`。多人验收用 `team-qa`。整理一个故障的复现信息用 `bug-report`，多项排序用 `bug-triage`。
- 最短主路径用 `smoke-check`，持续运行用 `soak-test`，掉帧、内存或耗时定位用 `perf-profile`。反复验证已有行为用 `regression-suite`，测试时过时败用 `test-flakiness`。
- 建立测试入口用 `test-setup`，复用准备步骤用 `test-helpers`。按[质量与试玩](../nova-project-development/references/studio-workflows.md#质量与试玩)取对应行。观察真人感受走[试玩](../nova-project-game-playtest-ux/SKILL.md)，已有手机报错要现场排查走[设备诊断](../nova-project-diagnose-device-runtime/SKILL.md)。

目标已满足就停。仅在需要补充材料时查 `<原名> --kind <类别>`，执行边界不明时核对[只读合同](references/contract.json)。只有证据符合「何时接下一步」且已获授权才继续。有实际验收记录时按[同一任务核对交付](../../../Docs/Onboarding/STUDIO_TASK.md)。

涉及编辑器自动录屏时，按[自动录制游戏画面](../../../Docs/Onboarding/VALIDATION.md#自动录制游戏画面)先短测焦点切换，区分游戏暂停与采集停止。交接录制时附上回放和退出恢复的核对项。复现失焦故障时保留真实暂停行为。

## 本次交付

按[需求验收与放行](../nova-project-development/references/studio-checks.md#需求验收与放行)逐项列版本、环境、起点、操作和预期。只有实测才填实际结果。分清通过、失败、待验和不适用。提前失败时保留失败事实和未覆盖时长。说明最少还要补什么，由项目负责人决定是否放行。

咨询时直接给出结果。需要实施时沿用已授权范围，转到对应工程操作或项目自有实现，完成后按原目标复验。选用方法不授予写入、发布或代签权限。
