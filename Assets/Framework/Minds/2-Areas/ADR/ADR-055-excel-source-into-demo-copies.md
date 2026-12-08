---
id: ADR-055
title: Excel 源数据迁入各 Demo 独立副本，路径生命周期收敛单链
summary: Excel 源移进各 Demo 副本，删 Docs 搬运
category: asset
status: accepted
date: 2026-05-31
aliases:
  - ADR-055-excel-source-into-demo-copies
keywords:
  - ADR-055
  - Excel 源数据迁入各 Demo 独立副本，路径生命周期收敛单链
  - ADR-055-excel-source-into-demo-copies
tags: [adr, nova, sample, publish, asset]
supersedes: []
superseded-by: []
related:
  - "[[ADR-033-maindemo-isolated-topology|ADR-033]]"
  - "[[ADR-048-nova-prefab-follow-framework|ADR-048]]"
  - "[[PAT-121-publish-sample-rewrite-symmetric|PAT-121]]"
  - "[[PAT-63-upm-sample-readonly-prefab-path-override|PAT-63]]"
---

# ADR-055：Excel 源数据迁入各 Demo 独立副本，路径生命周期收敛单链

## 背景

Excel 源数据过去放在 repo-root 的 Docs 目录，发版链路里还要再搬运到 sample 包，路径层级太长。

## 决策

- Excel 源数据迁到各 Demo 的私有 `Assets/Samples/<Demo>/Excels/` 副本。
- `Docs/Designs` 和旧的 Proto 源目录删除。
- Nova.prefab 默认值直接指向 MainDemo 副本，其他 Demo 用 scene override。
- 发版时只保留一条路径生命周期：默认值 -> override -> import 重写。
- 独立副本不仅隔离路径，也必须隔离业务表内容。单主题 Demo 的 UI Excel、导出数据、生成表属性、场景分组与入口 Prefab 保持一致；不能仅修正 JSON 而保留 MainDemo 的 Excel 条目。
- 独立业务内容不意味着重新设计工作簿。新表应复制当前官方模板或项目既有同类表，在保留样式与备注结构的基础上扩展；通用表格工具的默认美化不能替换 Nova 风格。当前保真入口和验收边界见 [配表模板与样式](../../../Docs/Onboarding/RESOURCE_WORKFLOW.md#配表模板与样式)，数据导出成功不能替代工作簿保真验收。
- 对于随扩展包安装、卸载而变化的网络指令，各包代码按本包声明的稳定名称查询指令，项目工作簿维护实际通信方式、主机和路径。这样安装包和业务调用共用同一指令，无需再在 Config 保存一份可改名的副本。各 Demo 保留自己的工作簿。重新组装先读取已保存的项目修改，再应用当前包默认值。若包默认值追平已记录的项目改值，继续保留覆盖，直到项目主动改回默认。旧配置中已有的指令别名可用于尚未切换的普通表，加载内置表后由包选择标准名称。卸载后只移除有效行，项目曾修改的字段留待同一包重装时恢复。
- 旧指令表可能同时存有项目自定义行和包默认行。迁移在编辑器内先预览再确认。当前安装包声明的行进入有效内置表。各包声明生成的随包索引用于识别未安装包的旧行；这些行停止导出，项目改过的字段（包括有效的空值）留待同一包安装时恢复。尚无来源依据的行及当前已安装旧包尚未声明的行继续由普通表持有。分表后的工作簿、导出单元和运行时数据应能由同一次备份回到迁移前状态。

## 影响

- 各 Demo 可以独立编辑自己的表数据。
- 发版链路从双机制收敛成单链。
- 多 Demo 共享同一份表时会出现有意冗余。

## 来源与验证依据

- [Docs/Onboarding/RESOURCE_WORKFLOW.md](../../../Docs/Onboarding/RESOURCE_WORKFLOW.md) 的 Sample UI 表源与导出约定。
- AppsflyerDemo 的历史错配说明了边界：源表长期保留 MainDemo 条目，即使初始 JSON 正确，后续正式导出仍会覆盖它。修复须从 `Assets/Samples/AppsflyerDemo/Excels/UIs/UIs.xlsx` 向下同步正式数据和生成代码。
- UI 专用正式导出入口：[Scripts/Editor/EditorUtil/EditorUtil.UI/EditorUtil.UI.Exporter.cs](../../../Scripts/Editor/EditorUtil/EditorUtil.UI/EditorUtil.UI.Exporter.cs)。
- 网络指令的编辑、恢复与正式导出入口见 [Network Inspector 使用说明](../../../Docs/Editor/Inspectors/NetworkComponentInspector/NetworkComponentInspector.md#使用内置网络指令)。内置表与项目表分别持有数据资源和访问类型，由 Network 按已登记单元加载，沿用 [[ADR-073-excel-export-business-boundary|模块专用导出边界]]。
