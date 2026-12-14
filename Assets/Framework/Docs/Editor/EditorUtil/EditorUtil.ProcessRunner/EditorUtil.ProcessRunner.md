# EditorUtil.ProcessRunner

**类签名**：`public static class EditorUtil.ProcessRunner`
**命名空间**：`NovaFramework.Editor`

同步命令在调用线程收集标准输出和错误输出，进程与输出共用等待时限。流式命令通过后台回调逐行交付。

---

## §2 文件表

| 文件 | 类 | 说明 |
|------|------|------|
| [EditorUtil.ProcessRunner.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.ProcessRunner/EditorUtil.ProcessRunner.cs) | `EditorUtil.ProcessRunner` | RunSync（阻塞等待）、RunAsync（非阻塞流式）、ProcessResult 结构体 |

---

## §3 继承关系

```
EditorUtil (public static partial class)
  └── ProcessRunner (public static class)
```

---

## §4 关键字段

| 字段 | 类型 | 修饰符 | 默认值 | 说明 |
|------|------|--------|--------|------|
| `c_DefaultTimeoutMs` | `int` | `private const` | `120000` | 默认超时时间（毫秒，即 120 秒） |

### ProcessResult 结构体字段

| 字段 | 类型 | 修饰符 | 说明 |
|------|------|--------|------|
| `ExitCode` | `int` | `public readonly` | 进程退出码 |
| `Stdout` | `string` | `public readonly` | 标准输出内容 |
| `Stderr` | `string` | `public readonly` | 标准错误内容 |
| `TimedOut` | `bool` | `public readonly` | 是否因超时而终止 |
| `Success` | `bool` | `public` (computed) | 退出码为 0 且未超时时为 true |

---

## §5 完整公开 API

```csharp
/// <summary>
/// 同步执行命令，进程退出及标准输出、错误输出读完共用一个时限。
/// 超时时尝试终止直接子进程，保留已读取的输出。
/// </summary>
/// <param name="fileName">可执行文件路径。</param>
/// <param name="arguments">命令行参数。</param>
/// <param name="timeoutMs">毫秒，默认 120 秒，-1 表示调用方明确要求无限等待。</param>
/// <returns>两个输出流均已结束才采用实际退出码。</returns>
public static ProcessResult RunSync(string fileName, string arguments, int timeoutMs = c_DefaultTimeoutMs)

/// <summary>
/// 启动外部进程（非阻塞），输出实时流式重定向到指定回调。
/// 进程退出后自动 Dispose。
/// </summary>
/// <param name="fileName">可执行文件路径。</param>
/// <param name="arguments">命令行参数。</param>
/// <param name="onStdout">标准输出回调（每行一次，可选）。</param>
/// <param name="onStderr">标准错误回调（每行一次，可选）。</param>
/// <param name="workingDirectory">工作目录（可选）。</param>
/// <returns>启动成功返回 true。</returns>
public static bool RunAsync(string fileName, string arguments, Action<string> onStdout = null, Action<string> onStderr = null, string workingDirectory = null)
```

### ProcessResult 构造

```csharp
/// <summary>
/// 构造进程执行结果。
/// </summary>
public ProcessResult(int exitCode, string stdout, string stderr, bool timedOut)
```

---

## §7 线程模型

- `RunSync` 阻塞调用线程，交替读取两个管道中已就绪的数据。每条管道单独解码 UTF-8，保留跨块字符和没有换行符的末行。释放时无须等待 Mono 的异步输出回调。
- `RunAsync` 立即返回，进程输出回调（`onStdout` / `onStderr`）在**线程池线程**触发，调用方需自行处理线程安全问题（不得在回调中直接调用 Unity API）
- `RunAsync` 的 `Exited` 事件先调 `p.WaitForExit()` 确保异步输出全部排干后再 `Dispose`，防止丢失最后几行或触发 `ObjectDisposedException`

---

## §9 关键算法

### RunSync 超时处理

1. 进程退出和两条管道结束使用同一个计时器。每轮读取后检查剩余时间，只有进程退出且两个写端都已关闭、数据都已读完才返回实际退出码。
2. 到期时即使直接进程已退出，只要后代仍持有输出写端，也返回 `ExitCode = -1`、`TimedOut = true`，保留已读取的内容。释放时关闭读取端，不再无限等待输出结束。
3. [自动反馈](../../../Onboarding/NOVA_ISSUES.md)和 [AI 工具链](../EditorUtil.AgentSkills/EditorUtil.AgentSkills.md)在框架内部复用可取消的执行路径。取消由执行线程处理，命令会抛出 `OperationCanceledException`。使用启动器的探针与安装工具会尝试一并终止仍可定位的后代，系统辅助命令有单独的清理时限。已脱离根进程的后代不保证被终止。

---

## §10 常见误区

| 误区 | 正确理解 |
|------|---------|
| 在 `RunAsync` 回调中调用 Unity API | 回调在线程池线程执行，不可直接调用 Unity API；需通过 `EditorApplication.delayCall` 转主线程 |
| 只检查进程退出就使用输出 | 先检查 `TimedOut` 和 `Success`，避免把不完整的输出当成有效结果 |
| `ProcessResult.Success = false` 但没有 `Stderr` | 可能是进程启动失败（`Stderr` 为空时查看 `ExitCode`） |

---

## §11 使用示例

```csharp
// 同步调用（阻塞等待结果）
EditorUtil.ProcessRunner.ProcessResult result = EditorUtil.ProcessRunner.RunSync("dotnet", "--version");
if (result.Success)
{
    Log.Debug(LogTag.Editor, "dotnet 版本：{0}", result.Stdout.Trim());
}
else if (result.TimedOut)
{
    Log.Error(LogTag.Editor, "dotnet --version 执行超时。");
}
else
{
    Log.Error(LogTag.Editor, "dotnet --version 失败（ExitCode={0}）：{1}", result.ExitCode, result.Stderr);
}

// 非阻塞调用（流式输出到 Console）
EditorUtil.ProcessRunner.RunAsync(
    "python",
    "\"install_aab.py\" \"aab_path\" \"apks_path\"",
    onStdout: line => { if (!string.IsNullOrEmpty(line)) Log.Debug(LogTag.Editor, line); },
    onStderr: line => { if (!string.IsNullOrEmpty(line)) Log.Warning(LogTag.Editor, line); });
```

---

## §13 关联文档

- [EditorUtil.md](../EditorUtil.md)
- [EditorUtil.Luban.CliRunner.md](../EditorUtil.Luban/EditorUtil.Luban.CliRunner.md)
- [EditorUtil.Proto.CliRunner.md](../EditorUtil.Proto/EditorUtil.Proto.CliRunner.md)
- [EditorUtil.FileSystem.md](../EditorUtil.FileSystem/EditorUtil.FileSystem.md)

## 结果、参数与调用责任

`RunSync` 仍阻塞调用线程；默认 120000 毫秒，`-1` 表示无限等待。公开入口在超时时只尝试终止直接子进程。Start 返回 null 也使用 `ExitCode=-1, TimedOut=true`，普通异常使用 `-1/false`；不能仅凭 TimedOut 推断一定经过完整超时时间。公开的同步接口没有工作目录或取消参数。

`RunAsync` 的 true 仅表示进程获准启动，输出委托可在后台线程执行且其异常没有统一保护；它没有等待完成、超时、取消和成功收据。可选 workingDirectory 为空时继承进程默认目录。退出回调等待输出排干再释放进程。命令行参数由调用方构造，本工具不转义业务参数或限制可执行文件。

`ProcessResult` 原样保存退出码、超时标记和输出（null 转空串），不检查这些值互相一致；Success 只等于退出码 0 且未超时，仍需调用方核产物。`FormatOutput` 添加输出标签并裁剪换行，不脱敏、不截断。Luban、Proto、环境探测、安装脚本和数据库工具各自决定程序、参数与成功条件；其日志不可直接当成业务完成或设备验收。
