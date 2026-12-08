---
id: ADR-063
title: TGA 插件 ServerCmdName 与 ReportCmdName 双通道不可合并
status: accepted
summary: TGA 埋点上报与账号绑定双通道禁合并
category: module
date: 2026-06-03
aliases:
  - ADR-063-tga-dual-cmd-channel-separation
keywords:
  - ADR-063
  - TGA 插件 ServerCmdName 与 ReportCmdName 双通道不可合并
  - ADR-063-tga-dual-cmd-channel-separation
tags:
  - nova
  - tga
  - sdk
  - network
---

# ADR-063：TGA 插件 ServerCmdName 与 ReportCmdName 双通道不可合并

## 背景

TGA 同时有“埋点上报地址”和“账号绑定上报协议名”两条链路，字段名又都长得像 `xxxCmdName`，容易误判成同一条配置。

## 决策

- 埋点地址按包内固定指令 `TGAServerUrl` 解析，账号绑定上报使用另一条指令 `TGAReport`。最初的 `ServerCmdName`、`ReportCmdName` 可填写名称已经收敛为包代码中的固定值。
- 项目通过 Network 指令表分别维护两个目的地。

## 影响

- 埋点上报和账号绑定彻底分流。
- 命名更贴近实际调用链。
- 曾用自定义指令名的项目应按原字段区分用途，把旧路由值分别填到两条标准指令并正式导出。[内置指令与旧名称迁移](../../../Docs/Editor/Inspectors/NetworkComponentInspector/NetworkComponentInspector.md#使用内置网络指令)
