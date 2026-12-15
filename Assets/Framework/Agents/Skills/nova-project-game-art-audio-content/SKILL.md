---
name: nova-project-game-art-audio-content
description: 制定游戏视觉规范、素材清单、场景音频反馈、任务对白、逐语言验收或盘点内容与资产时使用。已定音效接入、单句翻译和单次资源导出走对应操作。
---

# 美术、音频与内容制作

触发后先读取当前 Framework 的 [Docs/START_HERE.md](../../../Docs/START_HERE.md)，作为所有 `nova-project-*` Skill 的共同底线。

## 渐进式披露

按[只读合同](references/contract.json)结合项目现状和上下文判断用户想得到什么。仅在确实需要时读命中方法和相关材料。

- 统一画面方向用 `art-bible`，下发素材规格用 `asset-spec`。审查资源预算和引用用 `asset-audit`，对照承诺范围盘点完成度用 `content-audit`。
- 成套声音反馈用 `team-audio`，分支、任务和对白用 `team-narrative`，多语言制作与验收用 `localize`。从[内容与表现](../nova-project-development/references/studio-workflows.md#内容与表现)取命中行。
- 只给按钮接入已定音效走[声音接入](../nova-project-integrate-sound/SKILL.md)，改已有译文走[本地化更新](../nova-project-update-localization/SKILL.md)，只接现成素材走[资源接入](../nova-project-integrate-resource/SKILL.md)。

确定方法后，用[手册查询](../nova-project-development/scripts/find-studio.py)加 `<正式原名> --kind workflows --select --turn <本轮匿名编号>` 一次取得做法与完成条件。缺编号就省略 `--turn` 及其参数。只看用途用 `--menu`。均可离线使用。

达到当前目标就停。仅在证据符合「何时接下一步」且用户授权涵盖后续任务时继续。参考资料按需用 `<原名> --kind <类别>` 查阅，不批量选用。有实际验收记录时才按[同一任务核对交付](../../../Docs/Onboarding/STUDIO_TASK.md)。

## 本次交付

按[交接职责](../nova-project-development/references/studio-roles.md#怎样交接)列出内容编号、触发情景、预算或规格、交付人、验收入口与缺项。声音核重复和打断，分支对白核条件和回退，语言按[逐语言验收](../nova-project-development/references/studio-templates.md#本地化制作与逐语言验收)核缺字、混排与方向。只保留任务涉及的部分。

咨询时直接给出结果。需要实施时沿用已授权范围，转到对应工程操作或项目自有实现，完成后按原目标复验。选用方法不授予写入、发布或代签权限。
