# EditorUtil.Environment.LubanChecker

**类签名**：`[InitializeOnLoad] internal static class LubanChecker`（嵌套于 `EditorUtil.Environment`）
**命名空间**：`NovaFramework.Editor`

Luban 包的实际根目录按 [包发现规则](../../../Runtime/Modules/SDK/INDEX.md#sdk--kit-包文档发现) 核对。在 Unity 打开 **Nova → Open Config → 环境检测 → Luban 环境检测**，可以分别查看 .NET SDK 和导表工具是否可用。检测使用本工程的实际工具和导表进程使用的同一份 dotnet，只查询版本，不写入正式产物。

---

## §2 文件表

| 文件 | 类 | 说明 |
|------|----|------|
| [EditorUtil/EditorUtil.Environment/EditorUtil.Environment.LubanChecker.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.Environment/EditorUtil.Environment.LubanChecker.cs) | `EditorUtil.Environment.LubanChecker` | 检查器主体（含 `EnvironmentIssue` 枚举 + `EnvironmentCheckResult` readonly struct） |

---

## §3 继承关系

```
EditorUtil (public static partial class)
  └── EditorUtil.Environment (public static partial class)
        └── LubanChecker (internal static class, [InitializeOnLoad])
              ├── EnvironmentIssue (public enum，嵌套)
              └── EnvironmentCheckResult (public readonly struct，嵌套)
```

---

## §4 关键字段表

### 私有常量

| 字段 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `c_SessionKeyReady` | `string` | `"Nova.Luban.EnvCheckReady"` | SessionState 缓存键：是否就绪 |
| `c_SessionKeyDotnetPath` | `string` | `"Nova.Luban.EnvCheckDotnetPath"` | SessionState 缓存键：dotnet 路径 |
| `c_SessionKeyDotnetVersion` | `string` | `"Nova.Luban.EnvCheckDotnetVersion"` | SessionState 缓存键：dotnet 版本号 |
| `c_SessionKeyErrorMessage` | `string` | `"Nova.Luban.EnvCheckErrorMessage"` | SessionState 缓存键：错误信息 |
| `c_SessionKeyIssue` | `string` | `"Nova.Luban.EnvCheckIssue"` | SessionState 缓存键：问题类型（int） |
| `c_SessionKeyDotnetIssue` | `string` | `"Nova.Luban.EnvCheckDotnetIssue"` | SessionState 缓存键：dotnet 独立问题类型 |
| `c_SessionKeyLubanDllReady` | `string` | `"Nova.Luban.EnvCheckLubanDllReady"` | SessionState 缓存键：Luban.dll 是否就绪 |
| `c_SessionKeyCacheVersion` | `string` | `"Nova.Luban.EnvCheckCacheVersion"` | 缓存结构版本；自动淘汰旧的单状态缓存 |
| `c_SessionKeyInputs` | `string` | `"Nova.Luban.EnvCheckInputs"` | 宿主与工具的缓存标识 |
| `c_ProbeTimeoutMs` | `int` | 5000 | 每次版本查询的超时毫秒数 |
| `c_MinDotnetVersion` | `internal string` | `"8.0.127"` | dotnet 建议版本下限（闭区间） |
| `c_MaxDotnetVersion` | `internal string` | `"10.0.203"` | dotnet 建议版本上限（闭区间） |

### EnvironmentIssue 枚举值

| 值 | 含义 |
|----|------|
| `None` | 无问题，环境就绪 |
| `DotnetNotFound` | 未找到 dotnet 可执行文件 |
| `DotnetVersionTooLow` | dotnet 版本低于建议下限 |
| `DotnetVersionTooHigh` | dotnet 版本高于建议上限 |
| `DotnetNotExecutable` | dotnet 无法正常执行（进程失败/超时） |
| `LubanDllNotFound` | 未找到 Luban.dll，UPM 包可能未安装 |
| `LubanStartupFailed` | 工具启动检测未通过，请检查提示中的运行时、超时或工具异常 |

### EnvironmentCheckResult（公开 readonly struct，嵌套）

| 字段 | 类型 | 说明 |
|------|------|------|
| `IsReady` | `readonly bool` | 环境是否就绪 |
| `DotnetPath` | `readonly string` | dotnet 可执行文件路径（未找到时为 null） |
| `DotnetVersion` | `readonly string` | dotnet 版本号字符串（如 `"8.0.100"`，失败时为 null） |
| `ErrorMessage` | `readonly string` | 错误信息（就绪时为 null） |
| `Issue` | `readonly EnvironmentIssue` | 环境问题类型 |
| `DotnetIssue` | `readonly EnvironmentIssue` | dotnet 独立问题类型；不会被同时发生的 Luban.dll 缺失覆盖 |
| `IsLubanDllReady` | `readonly bool` | Luban.dll 是否存在 |
| `CanStartLuban` | `bool` | 当前检测能否确认工具启动，SDK 版本建议单独保留 |

---

## §5 完整公开 API

```csharp
// 检查 Luban 运行环境；结果缓存到 SessionState，同一环境在当前分钟内可复用
// 返回值：最新或缓存的环境检查结果
public static EnvironmentCheckResult Check()

// 强制重新检测，忽略 SessionState 缓存；返回最新结果
public static EnvironmentCheckResult Recheck()
```

---

## §6 生命周期状态机

```
[InitializeOnLoad] 静态构造
  └── EditorApplication.delayCall += RunSilentCheck（延迟到首次 update 后执行）

RunSilentCheck
  └── Check() → 未就绪时 Log.Warning 提示用户打开引导窗口

Check()
  ├── 检查实际宿主、工具和缓存标识 → 命中则 ReadFromSession()
  └── 未命中 → CheckSdk() → 有宿主和工具时查询 Luban 版本 → WriteToSession()

Recheck()
  └── 清除 _cached → Check()
```

---

## §8 初始化时序

1. `CheckCurrent` 通过 [CliRunner](../EditorUtil.Luban/EditorUtil.Luban.CliRunner.md) 找到本工程的工具文件与实际 dotnet 主机。保留 SDK 和工具文件的独立状态。
2. `CheckSdk` 运行 `dotnet --version`，按 8.0.127 到 10.0.203 的闭区间给出 SDK 建议。
3. 宿主和 DLL 存在时运行 `dotnet "<实际 Luban.dll 路径>" --version`。由宿主按工具同目录的运行时配置选择版本。当前工具的版本信息会写入标准错误并返回 1。只有在未超时、退出码为 0 或 1 且合并输出仅含有效 Luban 版本行时才通过。正式导出仍要求退出码为 0，并由上层核对产物。
4. 启动探测失败时，保留 SDK 的独立状态，主问题为 `LubanStartupFailed`。即使 SDK 仅有建议区间警告，也不得继续导出。直调 CLI 的入口保留只要求工具能启动的条件。

### 缺少运行时怎么处理

若 SDK 已就绪，Luban 仍提示缺少运行时，先核对提示中的 dotnet 位置、架构、要求的版本和该宿主找到的版本。使用同一路径执行 `dotnet --list-runtimes` 可进一步确认。旧工具可能要求与 SDK 不同的运行时主版本。使用团队验证过的兼容环境后点击「重新检测」，确认工具启动正常，再执行原导出并核对结果。不要修改包缓存或全局放宽运行时选择策略。若已能启动而正式导出失败，继续检查表源、配置与正式导出错误。

---

## §11 使用示例

```csharp
// 查看工具启动情况。完整 SDK 判断由 Pipeline 统一执行。
EditorUtil.Environment.LubanChecker.EnvironmentCheckResult envResult =
    EditorUtil.Environment.LubanChecker.Check();
if (!envResult.CanStartLuban)
{
    ConfigWindow.OpenLubanSection(envResult);
    return false;
}

// 环境窗口中手动触发重检（"重新检测"按钮回调）
EditorUtil.Environment.LubanChecker.EnvironmentCheckResult result =
    EditorUtil.Environment.LubanChecker.Recheck();
if (result.IsReady)
{
    Log.Debug(LogTag.Editor, "Luban 环境就绪，dotnet {0}", result.DotnetVersion);
}
else
{
    Log.Warning(LogTag.Editor, "Luban 环境问题：{0}", result.ErrorMessage);
}
```

---

## §12 注意事项

| 场景 | 说明 |
|------|------|
| 缓存有效期 | 同一分钟内复用同一宿主与工具的结果。dotnet、DLL 路径或修改时间、运行时配置修改时间、DOTNET_ROLL_FORWARD 变化会使缓存失效。系统运行时变更等未关联到文件的变化可点击「重新检测」立即刷新 |
| `internal` 可见性 | 本类对外不公开，由 `Pipeline` 和 `ConfigWindow` 内部调用 |
| dotnet 路径复用 | 检测 dotnet 路径调用 `EditorUtil.Luban.CliRunner.ResolveDotnetPath()`，避免重复实现探测逻辑 |
| SessionState 缓存版本 | 版本 3 使没有实际启动结果的旧缓存失效 |

---

## §13 关联文档

- [EditorUtil.Environment.md](EditorUtil.Environment.md)
- [EditorUtil.Environment.Python3.md](EditorUtil.Environment.Python3.md)
- [EditorUtil.Luban.Pipeline.md](../EditorUtil.Luban/EditorUtil.Luban.Pipeline.md)
- [ConfigWindow.md](../../Windows/ConfigWindow.md)
- [EditorUtil.Luban.CliRunner.md](../EditorUtil.Luban/EditorUtil.Luban.CliRunner.md)
- [EditorUtil.ProcessRunner.md](../EditorUtil.ProcessRunner/EditorUtil.ProcessRunner.md)
