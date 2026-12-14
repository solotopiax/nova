---
id: PAT-173
title: Unity 域重载卡死与外部命令的输出管道
summary: 进程退出后管道可能仍未关闭，读取和释放也要有界
category: editor
type: pattern
status: active
date: 2026-12-14
source: 2026-12-14 Windows 现场线程采样、Framework 0.7.29 与 0.7.30 源码及 Unity Mono 对照实验
aliases:
  - Reloading Domain 卡死
  - 进程退出后仍在等待输出
keywords: [Reloading Domain, Mono, NovaIssues, ProcessRunner, WaitForExit, AsyncStreamReader, WaitUtilEOF, Dispose, EOF, 域卸载, 管道继承]
tags: [pattern, editor, lifecycle, process]
related:
  - "[[PAT-136-symptom-driven-debug-trap|PAT-136]]"
  - "[[PAT-166-editor-reload-scriptableobject-lazy-initialization|PAT-166]]"
---

# PAT-173 Unity 域重载卡死与外部命令的输出管道

**被启动的进程退出、两路输出读完、执行命令的线程退出，是三个需要分别确认的条件。** 后台任务即使平时不占用主线程，卸载旧脚本域时也可能让整个编辑器一直等待。

## 适用场景

编辑器在后台调用外部命令并重定向标准输出和错误输出，例如检查环境、查询工具版本或执行安装。进入 Play、重新编译或退出编辑器时，命令可能仍在运行或清理。

## 为什么进程已退出还会卡住

进程启动的后代可以继承管道写端。只要还有写端打开，即使没人再写数据，读取端也可能一直等不到流结束信号（EOF）。使用事件读取时，等待输出回调完成或释放读取器也可能阻塞。给进程退出设置超时，只保护了其中一步。

在启用域重载的工程里，主线程等待 Mono 卸载旧域，卸载线程又可能等待工作线程退出。若工作线程还在等待输出结束，编辑器就停在 `Reloading Domain`。此时进程列表里可能已经找不到最初启动的命令。

## 如何确认是哪一段等待

1. 从主线程向下查到域卸载线程，再把它等待的退出事件与工作线程对应起来。沿工作线程调用栈找到发起命令的业务入口。只有重载进度条或日志末行时，先保留其他可能性。
2. 区分工作线程正在等进程退出、等输出结束，还是在释放读取器。记录两路输出各自结束的时刻，避免把一条流结束当成两条都结束。
3. 做单变量对照。让直接进程打印标记、启动一个静默后代后立即退出。两组后代存活时间相同，只有一组继承输出管道。若只有继承组的耗时随之延长，就验证了管道写端能拖住等待。要判断原现场是否也是这个触发条件，还需现场的句柄归属或回调证据。

## 核心做法与反模式

| 容易遗漏的做法 | 可靠的处理 |
|---|---|
| 限时等待进程后，再无期限等待输出或在释放时等待回调 | 同时读取两路输出，按同一截止时间判断是否完成。到期时释放本端资源，明确区分部分输出与命令成功。 |
| 只停止派发，或只取消等待命令结果的上层任务 | 过渡期先停止派发，把取消传到实际执行命令的线程。该线程自行收尾，重载回调不阻塞等待。 |
| 只测试正常退出，或把编辑器恢复一次当作全部验证 | 分开覆盖正常输出、直接进程超时、写端延迟关闭和重载中断。另查旧任务是否仍会提交过期结果。 |

## 案例与证据边界

2026 年 12 月的 Windows 10、Unity 6000.4.3f1、Framework 0.7.29 现场，Mono 等待的两个退出事件分别对应自动反馈的 Python 环境探测和 Git 用户名读取。前者停在 `AsyncStreamReader.WaitUtilEOF`，后者停在 `AsyncStreamReader.Dispose`。现场可以确认这两个工作线程阻塞了卸载，无法判定是后代持有写端、重载打断异步回调，还是其他原因导致输出没有结束。

取自发布标签 `upm-release-2026.12.11-02` 和 `upm-release-2026.12.14-01` 的 [ProcessRunner](../../../Scripts/Editor/EditorUtil/EditorUtil.ProcessRunner/EditorUtil.ProcessRunner.cs) 可用于两层对照。

- **命令等待**。在 macOS、Unity 6000.4.2f1 自带的 Mono 下，控制写端继承可以重现 0.7.29 超出时限后仍返回成功的缺陷。0.7.30 的同步路径会按超时返回。
- **域卸载**。在同一运行时的独立进程中，确认直接进程已退出、持有写端的后代仍存活，再调用 `AppDomain.Unload`。两版均完成了卸载。这个条件能拖长命令等待，但实验没有复现 Windows 编辑器的持续卡死。不要据此认定管道继承是原现场的唯一原因。

当前处理和复验方法见[自动反馈排障](../../../Docs/Onboarding/NOVA_ISSUES.md#进入-play-或重新编译时卡在-reloading-domain)与[同步命令的超时验证](../../../Docs/Editor/EditorUtil/EditorUtil.ProcessRunner/EditorUtil.ProcessRunner.md#验证进程退出后的输出等待)。沿等待关系定位可参考 [[PAT-136-symptom-driven-debug-trap|PAT-136]]。若重载已经完成、随后出现配置加载异常，另查 [[PAT-166-editor-reload-scriptableobject-lazy-initialization|PAT-166]]。
