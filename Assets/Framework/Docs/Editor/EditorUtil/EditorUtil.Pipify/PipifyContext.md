# PipifyContext

## §1 文件头

| 项 | 值 |
|---|---|
| 类签名 | `public sealed class PipifyContext` |
| 命名空间 | `NovaFramework.Editor` |
| 功能描述 | Runner 下行给每个 Step 的运行时上下文，Step 只读取不修改 |

## §2 文件表

| 文件 | 类 | 说明 |
|---|---|---|
| [EditorUtil.Pipify/Definitions/PipifyContext.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.Pipify/Definitions/PipifyContext.cs) | `PipifyContext` | 完整实现 |

## §5 公开 API

| 成员 | 类型 | 说明 |
|---|---|---|
| `BatchName` | `string` { get; internal set; } | 当前执行的 Batch 名称 |
| `CurrentStepIndex` | `int` { get; internal set; } | 当前 Step 在 Batch 中的索引（从 0 起） |
| `TotalSteps` | `int` { get; internal set; } | 当前 Batch 的步骤总数 |
| `Reporter` | `IPipifyProgressReporter` { get; internal set; } | 进度汇报接口（Window/CLI 各一实现） |
| `CancellationToken` | `CancellationToken` { get; internal set; } | 取消令牌，供长耗时 Step 内部响应取消 |
| `Values` | `IPipifyValues` { get; internal set; } | 让本次执行中的项目步骤和内置步骤按名字交接结果 |

所有 setter 均为 `internal`，Step 实现侧不得修改上下文字段；Runner 在每次调用前赋值。

内部 `BuildState` 在同一 Batch 共享，Batch 之间独立，不属于新增公开 API。`build.package` 开始时清空旧产物，明确成功后记录报告路径、平台、DevelopmentBuild 与构建时包名，供 `googleplay.upload_aab` 使用。

窗口上传尚未开始时可将构建身份交接到同一次 Editor 会话重载后的 Runner；以原存档指纹、平台和产物文件指纹校验，不从当前 PlayerSettings 猜包名，不跨 Batch 复用。

## 项目定制步骤

在项目自有 Editor 程序集里编写静态方法，引用 `NovaFramework.Editor` 和 `UniTask` 程序集。给它一个全工程唯一的稳定 ID。编译完成后可在 `Nova/Open Pipify` 的步骤列表按分类找到，Codex 也可通过 `listSteps=true` 发现。不要修改随包源码。下面的项目步骤要求上游 `artifact.asset` 以 `ui` 为名交付文件，检查项目的扩展名约定，并把文件大小交给下一步。

```csharp
using System;
using System.IO;
using Cysharp.Threading.Tasks;
using NovaFramework.Editor;

public static class ProjectContentSteps
{
    /// <summary>按本项目约定确认 UI 文件类型，将字节数交给后续项目步骤。</summary>
    [PipifyStep("project.ui.measure", "核对界面文件并记录大小", "项目检查")]
    public static UniTask Measure(PipifyContext ctx)
    {
        ctx.CancellationToken.ThrowIfCancellationRequested();
        var file = new FileInfo(ctx.Values.Require<PipifyFile>("ui").FullPath);
        if (!string.Equals(file.Extension, ".json", StringComparison.OrdinalIgnoreCase))
            throw new InvalidDataException("本项目的界面数据应为 JSON 文件。");
        ctx.Values.Publish("ui-bytes", file.Length);
        return UniTask.CompletedTask;
    }
}
```

后续项目步骤用 `ctx.Values.Require<long>("ui-bytes")` 读取。项目代码也能用 `PipifyFile.FromAsset` 创建文件引用，交给内置文件检查。参数化方法的第二个参数为标注 `[Serializable]` 的类，沿用[现有注册合同](./PipifyStepAttribute.md)。未经框架核实的自定义参数类型先在窗口创建并保存一个模板，再按字段合同复制和调整。

每个结果名 1 至 128 个字符，首尾无空格，区分大小写。只能发布一次非空值，只能用相同泛型类型读取前序步骤的结果。传递不可变快照，不交接凭据，不保留上下文给异步回调。结果仅在本次运行的内存里有效，窗口上传检查点的专用恢复不会恢复通用结果。文件引用只表示位置，若要验证内容一致性，请另用摘要检查。

## §11 使用示例

```csharp
// Step 实现内部使用 ctx
[PipifyStep("bundlebuilder.build", "Bundles", "构建资源")]
public static async UniTask BuildBundlesAsync(PipifyContext ctx)
{
    ctx.Reporter.ReportStep(ctx.CurrentStepIndex, "Bundles", 0f);
    // 响应取消
    ctx.CancellationToken.ThrowIfCancellationRequested();
    await DoHeavyWorkAsync(ctx.CancellationToken);
}
```

## §13 关联文档

- [PipifyStepAttribute.md](./PipifyStepAttribute.md)
- [PipifyStepInfo.md](./PipifyStepInfo.md)
- [IPipifyProgressReporter.md](./IPipifyProgressReporter.md)
- [Editor.md](../../Editor.md)
