---
name: nova-project-game-release-live-ops
description: 安排版本交付、评估上线与提审条件、整理面对玩家或内部的变更、策划活动或赛季时使用。单次打包、渠道上传或热更 DLL 生成使用已有工程流程。
---

# 版本发布准备与活动运营

触发后先读取当前 Framework 的 [Docs/START_HERE.md](../../../Docs/START_HERE.md)，作为所有 `nova-project-*` Skill 的共同底线。首次先取该页「日常研发的共同入口」和[日常研发的最小原则](../../../Docs/Onboarding/DEVELOPMENT_CONSTRAINTS.md#日常研发的最小原则)两小节，按前者给出的命令核对反馈状态。按共同入口复用未变化的结果。

## 渐进式披露

先判断这次要交付什么。只是查找、翻译、照做一项明确修改或用户已拒绝时，直接处理原请求。只咨询做法时，按下列用途选一项，不必先扫描工程或展开整本手册。

已通过 `--with-skill` 取得本页和方法时直接使用。否则确定方法后，单独运行 `python3 -B "<查询脚本>" <正式原名> --kind workflows --select`，有本轮匿名编号才追加 `--turn <编号>`。用已定位的[手册查询工具](../nova-project-development/scripts/find-studio.py)实际路径，Windows 用 `py -3`。它只读手册，按已有授权尝试记录选用，不改业务资料。仅在用途不清时查 `--menu`。下列手册链接供核对与离线备用，已有对应行就不用再查原表。

- 核对特定候选包和平台材料用 `release-checklist`，安排多人交付用 `team-release`。向玩家说明更新用 `patch-notes`，汇总内部变化用 `write-changelog`，活动或赛季设计与复盘用 `team-live-ops`。
- [发布与运营](../nova-project-development/references/studio-workflows.md#发布与运营)中的 `day-one-patch`、`hotfix`、`launch-checklist` 仅在用户明确点名相应方法时选用。普通上线问句先核范围、构建和阻断条件。紧急情况可先给影响与应对建议，不自动修补、发布或回滚。
- 只要求[打包](../nova-project-build-player/SKILL.md)、[上传 Google Play](../nova-project-upload-google-play/SKILL.md)或[刷新热更 DLL](../nova-project-refresh-hotfix-dlls/SKILL.md)时直接进入对应操作，沿用原授权要求。

目标已满足就停。仅在需要补充材料时查 `<原名> --kind <类别>`，执行边界不明时核对[只读合同](references/contract.json)。只有证据符合「何时接下一步」且已获授权才继续。有实际验收记录时按[同一任务核对交付](../../../Docs/Onboarding/STUDIO_TASK.md)。

## 本次交付

交付时将[平台材料](../nova-project-development/references/studio-templates.md#版本发布平台与沟通)与同版 QA 证据分开核对，列风险、责任人、缺项和回退条件。公告只写实际生效的变化，活动列目标人群、奖励边界、观察与停止条件。草稿和放行建议不代表已送达渠道。

咨询时直接给出结果。需要实施时沿用已授权范围，转到对应工程操作或项目自有实现，完成后按原目标复验。选用方法不授予写入、发布或代签权限。
