---
id: PAT-175
title: 活动 Build Profile 的临时开关恢复
summary: 分别核对编辑器开关、配置内存和磁盘文件
category: editor
type: pattern
status: active
date: 2026-12-30
source: Unity 6000.4.2f1 临时 Android Build Profile 对照实验及 AndroidBuildProfileTests
aliases: [构建后开发模式残留]
keywords: [Build Profile, EditorUserBuildSettings, development, buildAppBundle, SaveAssetIfDirty]
tags: [pattern, editor, build]
related:
  - "[[PAT-49-pipify-step-no-batch-lock-assumption|PAT-49]]"
---

# PAT-175 活动 Build Profile 的临时开关恢复

## 适用场景

编辑器工具临时切换开发构建或 Android App Bundle 开关，期间可能保存活动配置。直接构建和经 Pipify 打包都需对照配置文件。没有活动配置时无需查找或修改其他 Profile。

## 对照方法

在 Unity 6000.4.2f1 中激活临时 Android 配置，先记录路径、文件和脏状态。打开开发构建后，内存中的 `m_PlatformBuildProfile.m_Development` 同步变化。用 `AssetDatabase.SaveAssetIfDirty` 保存配置，再还原全局开关，内存已恢复，文件仍为 `m_Development: 1`。再次单独保存后，文件才与原始字节一致。切换 AAB 时也可观察到 `m_BuildAppBundle` 残留。该实验验证保存与恢复的先后关系，具体项目还需独立核对构建前后文件。

## 处理与误判

- 在写入第一个开关前记录基线。重复设置相同的 AAB 值也可能把配置标脏。
- 恢复开关之前检查构建期间是否出现新草稿。活动对象已切换时，避免把旧配置的值赋给新配置。
- 仅当文件差异完全归属于临时开关、内存恢复后与原快照一致时，才单独保存并回读。全局保存会连带提交其他草稿。只检查编辑器开关或构建成功状态会漏掉磁盘差异。

参见 [Player 构建与故障核对](../../../Docs/Editor/EditorUtil/EditorUtil.Build/EditorUtil.Build.md) 及[临时开关的恢复实现](../../../Scripts/Editor/EditorUtil/EditorUtil.Build/EditorUtil.Build.TemporaryBuildSettings.cs)。
