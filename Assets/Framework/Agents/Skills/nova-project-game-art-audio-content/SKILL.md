---
name: nova-project-game-art-audio-content
description: 查资源占用、重复打包、引用或闲置用 asset-audit。核对承诺内容有多少在游戏里实际可见、可玩用 content-audit。统一画风用 art-bible，拆美术规格用 asset-spec，设计声音用 team-audio，剧情对白用 team-narrative。也用于多语言验收。单句翻译、接入现成音效或导出文件直接处理。
---

# 美术、音频与内容制作

触发后先读取当前 Framework 的 [Docs/START_HERE.md](../../../Docs/START_HERE.md)，作为所有 `nova-project-*` Skill 的共同底线。首次先取该页「日常研发的共同入口」和[日常研发的最小原则](../../../Docs/Onboarding/DEVELOPMENT_CONSTRAINTS.md#日常研发的最小原则)两小节，按前者给出的命令核对反馈状态。按共同入口复用未变化的结果。

## 渐进式披露

先判断这次要交付什么。只是查找、翻译、照做一项明确修改或用户已拒绝时，直接处理原请求。只咨询做法时，按下列用途选一项，不必先扫描工程或展开整本手册。

已通过 `--with-skill` 取得本页和方法时直接使用。否则确定方法后，单独运行 `python3 -B "<查询脚本>" <正式原名> --kind workflows --select`，有本轮匿名编号才追加 `--turn <编号>`。用已定位的[手册查询工具](../nova-project-development/scripts/find-studio.py)实际路径，Windows 用 `py -3`。它只读手册，按已有授权尝试记录选用，不改业务资料。仅在用途不清时查 `--menu`。下列手册链接供核对与离线备用，已有对应行就不用再查原表。

- 统一画面方向用 `art-bible`，给出逐件清单、尺寸、状态或关键姿势用 `asset-spec`。同一批素材，查预算和引用用 `asset-audit`，对照承诺范围查还缺什么用 `content-audit`。
- 成套声音反馈用 `team-audio`，分支、任务和对白用 `team-narrative`，多语言制作与验收用 `localize`。从[内容与表现](../nova-project-development/references/studio-workflows.md#内容与表现)取命中行。
- 只给按钮接入已定音效走[声音接入](../nova-project-integrate-sound/SKILL.md)，改已有译文走[本地化更新](../nova-project-update-localization/SKILL.md)，只接现成素材走[资源接入](../nova-project-integrate-resource/SKILL.md)。

目标已满足就停。仅在需要补充材料时查 `<原名> --kind <类别>`，执行边界不明时核对[只读合同](references/contract.json)。只有证据符合「何时接下一步」且已获授权才继续。有实际验收记录时按[同一任务核对交付](../../../Docs/Onboarding/STUDIO_TASK.md)。

## 本次交付

按[交接职责](../nova-project-development/references/studio-roles.md#怎样交接)列出内容编号、触发情景、预算或规格、交付人、验收入口与缺项。声音核重复和打断，分支对白核条件和回退，语言按[逐语言验收](../nova-project-development/references/studio-templates.md#本地化制作与逐语言验收)核缺字、混排与方向。只保留任务涉及的部分。

咨询时直接给出结果。需要实施时沿用已授权范围，转到对应工程操作或项目自有实现，完成后按原目标复验。选用方法不授予写入、发布或代签权限。
