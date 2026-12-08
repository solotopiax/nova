---
id: PAT-121-publish-sample-rewrite-symmetric
title: 发版自动化主/子包路径重写逻辑必须对称
summary: 主包与子包的 Sample 发布处理必须对称
category: workflow
type: pattern
status: active
date: 2026-05-29
aliases:
  - PAT-121-publish-sample-rewrite-symmetric
  - PAT-121
keywords:
  - PAT-121-publish-sample-rewrite-symmetric
  - 发版自动化主/子包路径重写逻辑必须对称
  - PAT-121
tags: [pattern, workflow, publish, sample, asset, yooasset, upm]
related:
  - "[[ADR-060-yooasset-settings-global-resources-copy|ADR-060]]"
  - "[[PAT-13-publish-no-cascade|PAT-13]]"
  - "[[PAT-63-upm-sample-readonly-prefab-path-override|PAT-63]]"
  - "[[PAT-78-sample-demo-full-flow-sop|PAT-78]]"
---

# PAT-121：发版自动化主/子包路径重写逻辑必须对称

## 适用场景（When）

- Nova 发版脚本维护时
- 新增 sample 路径重写字段、扫描扩展名或构建期资产生命周期策略
- 主框架（com.solotopia.nova.framework）与子包（kit.* / sdk.*）共享同一套 Sample 出包思路

## 核心做法（What & How）

主框架和子包现由 `process_pkg_samples_for_publish` 处理 Sample。下表记录两套发布实现并存时需要对齐的历史检查点，仍可用于审查共享流程的变更。

| 维度 | 主框架代码 | 子包代码 | 对齐铁律 |
|---|---|---|---|
| 扫描扩展名集合 | `populate_sample_path_manifest` 的 `SAMPLE_PATH_SCAN_EXTS` | `_populate_pkg_sample_manifest` 的 `scan_exts` | 必须完全一致（`.prefab/.asset/.unity/.json`） |
| YooAssetSettings 生命周期 | 发布产物只保留 `Editor/YooAssetSettings.asset` 权威源 | 发布产物只保留 `Editor/YooAssetSettings.asset` 权威源 | 两侧都禁止生成常驻 Resources 副本；消费工程正式 Player 构建时统一临时 staging |
| ConfigRuntime 字段防呆 | （MainDemo 编辑期由 ConfigWindow 守门） | `_copy_sample_to_pkg` 内 Namespace + EntranceProcedure 校验 | 子包要有等价校验，主包靠 ConfigWindow 守门 |
| Prefab override 注入 | `inject_overrides_into_maindemo`（NovaPrefab 业务字段脱敏 + 还原） | 子包按需复用同一函数族，禁自造分叉 | 同一字段集走同一注入函数 |
| Sample 导入期重写器 | `MainDemo/Scripts/Editor/SamplePathRewriter.cs` | 各 SDK/Kit Demo 的同名独立副本 | 实现、注释与完成标记语义必须同版本演进 |

实施 checklist：

1. 任何"先在 MainDemo 实现一版"的 sample 处理函数，落地 review 时 reviewer 必须问"子包 sample 是否需要等价处理？"
2. 共享的常量（扫描扩展名、跳过目录）必须抽到模块顶层常量；子包代码引用同一常量，禁字面量再写一遍
3. 新增字段到 manifest 时，主/子包扫描入口必须在同一个 PR 内同步改
4. 改变 YooAssetSettings 等构建期资产的生命周期时，发布链主包与子包必须同步采用同一策略；当前统一遵循 [[ADR-060-yooasset-settings-global-resources-copy|ADR-060]] 的构建期 staging，不得在任一发布分支恢复永久复制
5. 修改 Sample 内共享的 Editor 基础脚本时，必须先全量枚举同名副本，再同步修改并校验关键方法一致；不得只修 MainDemo 后便结束。
6. 一个 Sample 包含多个可独立启动的入口时，通过描述符的 `additionalEntryScenes` 显式指定附加场景。主包和子包共用同一份 Nova.prefab 路径缓存和导入清单。验收时核对每个入口实例上的实际覆写，再从全新工程导入，逐项比对重定位后的值。只在清单中找到场景文件，仍无法证明该场景拥有启动所需的路径。

## 为什么这么做（Why）

过去主包和子包各自实现路径重写。在两条发布路径上只改一处，会出现下列问题。

- 主包扫 `.json` 子包不扫 → MainDemo 没事，子包 Luban 导出的 `Jsons/UIs.json` 在外部工程里仍指向 `Assets/Samples/MainDemo/...` 旧前缀，运行时 LoadAsync 直接找不到资源
- 任一发布分支重新生成 `Resources/YooAssetSettings.asset` → 导入消费工程后出现常驻副本，与当前 ConfigMaster 三维解析结果漂移，并在多 Sample 共存时重新引入 `Resources.Load` 歧义
- 子包加了 ConfigRuntime 字段防呆，主包没加 → 主包出错时无早期告警，发版后才在外部工程暴露

这类问题**本地 dev 工程跑不出来**（dev 路径还是对的），只在外部工程 import sample 后才暴露，调试链路极长。

## 反模式（Anti-patterns）

- 写新主包专属逻辑时不在 module 顶部 TODO 标注"子包等价点"
- 子包同款逻辑用字面量复读主包常量，导致只改一边
- reviewer 只看主包改动，子包流水放过审
- 修复 MainDemo 的 `SamplePathRewriter` 后没有检索各 SDK/Kit Demo 中的同名独立副本
- 只从主框架或某个子包移除永久 YooAssetSettings 副本，另一条发布路径仍继续复制

## 跨项目复用提示

任何 monorepo + 多包共出 Sample/Demo 的发版工具（不限 Unity），都适用本铁律：把"主仓专属"与"子包同款"的处理函数和资产生命周期视作"双胞胎契约"，参数集与生成策略必须共版本演进。
