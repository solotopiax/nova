---
name: nova-project-game-architecture-review
description: 游戏里多个系统该怎么拆、状态归谁、谁依赖谁。比较技术方案用 architecture-decision，判断现有结构能否满足需求用 architecture-review，审具体改动用 code-review。也用于架构约束、从源码补文档、核对一致性、安排技术债、项目防护复核与制作方法评估。单点报错直接诊断。
---

# 游戏工程方案与审查

触发后先读取当前 Framework 的 [Docs/START_HERE.md](../../../Docs/START_HERE.md)，作为所有 `nova-project-*` Skill 的共同底线。首次先取该页「日常研发的共同入口」和[日常研发的最小原则](../../../Docs/Onboarding/DEVELOPMENT_CONSTRAINTS.md#日常研发的最小原则)两小节，按前者给出的命令核对反馈状态。按共同入口复用未变化的结果。

## 渐进式披露

先判断这次要交付什么。只是查找、翻译、照做一项明确修改或用户已拒绝时，直接处理原请求。只咨询做法时，按下列用途选一项，不必先扫描工程或展开整本手册。

已通过 `--with-skill` 取得本页和方法时直接使用。否则确定方法后，单独运行 `python3 -B "<查询脚本>" <正式原名> --kind workflows --select`，有本轮匿名编号才追加 `--turn <编号>`。用已定位的[手册查询工具](../nova-project-development/scripts/find-studio.py)实际路径，Windows 用 `py -3`。它只读手册，按已有授权尝试记录选用，不改业务资料。仅在用途不清时查 `--menu`。下列手册链接供核对与离线备用，已有对应行就不用再查原表。

- 开工前划分职责用 `create-architecture`，在几种实现中取舍并留下理由用 `architecture-decision`，检查既有分工或方案能否支撑需求用 `architecture-review`。从已有实现补说明用 `reverse-document`，比对多处事实用 `consistency-check`。
- 审改动用 `code-review`，排技术债用 `tech-debt`，仅核对自有代码的防护与敏感数据处理用 `security-audit`，按[技术设计与审查](../nova-project-development/references/studio-workflows.md#技术设计与审查)取所需方法。
- 归纳已接受的[架构约束](../nova-project-development/references/studio-workflows.md#玩法与设计)用 `create-control-manifest`。验证制作方法用 `skill-test`，分析为何经常选错或多做用 `skill-improve`，见[方法维护](../nova-project-development/references/studio-workflows.md#方法维护)。单次构建失败走[构建诊断](../nova-project-diagnose-build/SKILL.md)。

目标已满足就停。仅在需要补充材料时查 `<原名> --kind <类别>`，执行边界不明时核对[只读合同](references/contract.json)。只有证据符合「何时接下一步」且已获授权才继续。有实际验收记录时按[同一任务核对交付](../../../Docs/Onboarding/STUDIO_TASK.md)。

## 本次交付

按[契约变更](../nova-project-development/references/task-templates.md#重构或契约变更)核对需求、真实调用、数据归属与失败路径。按影响排序，指出文件位置、依据、风险和验证步骤。未决方案标为候选。方法评估同时检查该触发和不该触发的请求，不自动修改工具。

咨询时直接给出结果。需要实施时沿用已授权范围，转到对应工程操作或项目自有实现，完成后按原目标复验。选用方法不授予写入、发布或代签权限。
