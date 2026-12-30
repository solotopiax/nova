---
id: PAT-118-atomic-write-json-via-rename
title: 原子写 JSON 文件（临时文件 + rename）
summary: JSON 写入用临时文件+rename
category: workflow
type: pattern
status: active
date: 2026-05-28
aliases:
  - PAT-118-atomic-write-json-via-rename
  - PAT-118
keywords:
  - PAT-118-atomic-write-json
tags: [pattern, json, fileio, atomic]
related:
  - "[[ADR-047-editor-active-master-anchor]]"
---

# PAT-118：原子写 JSON 文件（临时文件 + rename）

## 适用场景（When）

任何"被多个进程或多次调用并发读"的 JSON / 配置文件，特别是：

- `ProjectSettings/Nova/Globals.json`（C# 写、Python 读）
- 任何"长期存在 + 被外部脚本读"的工程级配置 JSON

非典型场景：纯内存中转 JSON / 单进程内顺序写读 / 短生命期临时文件——这些场景直接 `File.WriteAllText` 即可，不必引入 rename 开销。

## 核心做法（What & How）

不直接 `File.WriteAllText(path, json)`，改用「写临时文件 → 原子 rename 覆盖」两步：

```csharp
public static void WriteAtomic(string path, string content)
{
    var dir = Path.GetDirectoryName(path);
    if (!string.IsNullOrEmpty(dir) && !Directory.Exists(dir))
        Directory.CreateDirectory(dir);

    var tmp = path + ".tmp";
    File.WriteAllText(tmp, content);
    File.Move(tmp, path, overwrite: true);   // POSIX rename / NTFS MoveFileEx 都是原子操作
}
```

**关键点：**
- 临时文件后缀 `.tmp` 与原文件同目录（`File.Move` 跨分区不是原子的，必须同目录）
- 运行环境缺少覆盖式 `File.Move` 时，可用 `File.Replace` 整体替换已有文件。首次创建用不覆盖的移动操作。先删除原件再移动会产生文件缺失的时间窗口，不能保证原子性。
- 可能有多个写入者时，每次操作使用独立的临时文件名，失败后只清理本次副本。清理失败应单独报告，保留首次失败原因。

### 替换失败时的判断

能写出临时文件，只能证明目录允许创建文件。替换还涉及旧文件的只读属性、删除权限和其他进程打开文件时允许的共享方式。按 [Windows 文件替换说明](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-replacefilew)，错误 1175 表示无法移除旧文件，两个文件保留原名。它无法指明哪个程序占用了文件，也不能用来推断其他替换错误发生后的文件状态。

对可能短暂恢复且原件仍在的冲突，只在提交文件这一步有限重试。每次等待后核对原始内容及依赖它的其他输入，发现变化就停止。只读或权限不足时直接告知处理办法。原子替换能避免读到半份内容，仍不能隔离并发写入者。

可参考 [PlugPals 的清单保存流程](../../../Docs/Editor/EditorUtil/EditorUtil.PlugPals/EditorUtil.PlugPals.md#保存项目包清单失败)。用临时目录分别验证冲突解除、持续失败和等待期间其他写入者更新原件。核对成功时只提交一次、冲突时保留其他人的改动、失败时不触发后续动作。模拟系统错误可验证重试逻辑，定位实际占用进程仍需原机文件访问记录。

## 为什么这么做（Why）

- **并发读安全：** 外部进程（如 nova-publish 的 Python 脚本）随时可能读这个文件；如果用直接写，读到"写半截的 JSON"会触发解析报错
- **崩溃恢复：** 写过程中 Editor 崩溃 / 强退 / 断电，原文件保持完整状态——临时文件可能残留但不影响读
- **POSIX/NTFS 原子语义：** `rename` / `MoveFileEx` 是 OS 层原子操作，文件系统保证读端要么看到旧版要么看到新版，不可能看到中间态

## 反模式（Anti-patterns）

1. **直接 `File.WriteAllText`：** 写半截被并发读 → JSON 解析报错；崩溃丢数据
2. **临时文件放别的目录：** `File.Move` 跨分区/卷会退化为"复制 + 删除"，不是原子操作；并发读端可能看到旧文件被删后新文件还没到位
3. **写完后 `AssetDatabase.Refresh`：** Editor 工具写 `ProjectSettings/` 下的文件**不需要** Refresh（Library/ProjectSettings 不在 AssetDatabase 管辖范围）；非必要的 Refresh 触发 import 风暴
4. **加文件锁（FileShare.None）替代 rename：** 写端持锁期间读端等待 → 拖慢外部脚本；崩溃时锁可能不释放
5. **JSON 序列化失败仍写入：** 必须先在内存里 `JsonUtility.ToJson` 验证不抛异常，再走 WriteAtomic；否则可能写入 partial JSON

## 跨项目复用提示

适用于任何 C# / Python / Node 多进程并发读写 JSON 的场景。各语言对应原生 API：

| 语言 | 原子 rename API |
|------|----------------|
| C# | `File.Move(src, dst, overwrite: true)` (.NET 5+) |
| Python | `os.replace(src, dst)` |
| Node | `fs.renameSync(src, dst)` |

**关键不变量：** 临时文件与目标文件**同目录**；不要跨分区。

