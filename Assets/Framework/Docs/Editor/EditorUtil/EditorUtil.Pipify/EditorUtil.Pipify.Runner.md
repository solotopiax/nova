# EditorUtil.Pipify.Runner

窗口、CLI 和异步 Job 共用[步骤结果接口](./PipifyContext.md#项目定制步骤)。每次进入执行循环新建结果表，每一步只获得本步有效的访问对象，结束后关闭。前序步骤抛错会终止执行。窗口上传检查点只恢复专用构建产物，不恢复项目自定义值。

## §1 文件头

| 项 | 值 |
|---|---|
| 类签名 | `internal static class EditorUtil.Pipify.Runner` |
| 命名空间 | `NovaFramework.Editor` |
| 全局访问 | 仅包内（`EditorUtil.Pipify` 命名空间），由 T7 public 入口间接暴露 |
| 功能描述 | Pipify 纯执行引擎：按 Batch Item 顺序执行，任一步 throw 即中断 |

## §2 文件表

| 文件 | 类 | 说明 |
|---|---|---|
| [EditorUtil.Pipify/EditorUtil.Pipify.Runner.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.Pipify/EditorUtil.Pipify.Runner.cs) | `EditorUtil.Pipify.Runner` | RunBatchAsync 主循环 |
| [EditorUtil.Pipify/EditorUtil.Pipify.Methods.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.Pipify/EditorUtil.Pipify.Methods.cs) | `EditorUtil.Pipify` | ApplyOverridesForItem / ConvertOverrideValue 私有工具方法 |

## §5 完整公开 API

### Runner（internal static class）

| 成员 | 签名 | 说明 |
|---|---|---|
| `RunBatchAsync` | `static async UniTask RunBatchAsync(Batch batch, IPipifyProgressReporter reporter, IReadOnlyDictionary<string, string> overrides, CancellationToken ct)` | 顺序执行 Batch 所有 Item；batch/reporter 为 null 抛 `ArgumentNullException`；任一步 throw 即中断 |

### 私有工具方法（Pipify 分部类，Methods.cs）

| 方法 | 说明 |
|---|---|
| `ApplyOverridesForItem(info, itemIndex, paramsInstance, overrides)` | 将 overrides 字典匹配当前 (stepId, itemIndex) 的键值写回 paramsInstance；支持精确索引格式与通配格式。随后统一同步平台字段到 Unity Active BuildTarget |
| `ConvertOverrideValue(raw, targetType)` | string → string / enum / 数字 / bool 类型转换 |

## §9 关键算法

### RunBatchAsync 执行流程

1. batch / reporter 为 null 抛 `ArgumentNullException`
2. 在读取工作区和执行任何 Step 前预检整个 Batch；存在未注册 Step 时一次性列出缺失 StepId 并抛 `InvalidOperationException`
3. 先用 `BatchRunGuard` 记录本次批次定义，再开始计时并通知 `reporter.BeginBatch`
4. 以启动时的步骤数为上限，按索引读取 `batch.Items`
   - `ct.ThrowIfCancellationRequested()` 响应外部取消
   - `Registry.FindById` 查元信息，未命中抛 `InvalidOperationException`
   - 有参 Step：ParamsJson 非空时 `Util.Json.Deserialize(json, type)` 反序列化，否则创建默认实例；随后 `ApplyOverridesForItem` 覆盖 CLI 参数，并以 Unity Active BuildTarget 覆盖所有平台字段
   - 构造 `PipifyContext` 并下发
   - `reporter.ReportStep` 返回 true 抛 `OperationCanceledException`
   - 反射调用 `info.Method.Invoke`，强转 `UniTask` 后 `await`
   - `TargetInvocationException` 解包为 `InnerException`，经 `ExceptionDispatchInfo.Capture().Throw()` 保留原始栈后再抛
   - Step 调用保护块内异常先 `reporter.EndStep(false)` 再 throw
5. 正常结束、取消或异常时由 `finally` 调用 `reporter.EndBatch`；Domain Reload 不保证执行旧异步链的 `finally`，窗口 Reporter 通过独立重载钩子清理进度并记录中断。

窗口构建后、上传开始前单独执行一次编译与重载交接，恢复仍走 `RunBatchCoreAsync` 共用循环。检查点只保存原存档位置、参数指纹和确切构建身份与文件指纹，恢复时拒绝工作区、参数、平台或文件变化；不重复执行前序步骤，已经开始的上传也不重放。CLI / Job 不进入该窗口交接。Runner 与 Step 均不使用程序集重载锁或 Asset Editing 批锁。

### ApplyOverridesForItem Key 匹配优先级

`stepId[itemIndex].fieldName` 只匹配指定位置，`stepId.fieldName` 匹配该 Step 的所有位置。二者都匹配同一可写字段时，按字典实际枚举顺序赋值，后写的值生效。字段不存在抛 `InvalidOperationException`。

`export.config.Platform`、`build.package.Target`、`bundlebuilder.build.Target`、`bundlebuilder.build_raw_file.Target` 属于只读同步字段：CLI 中即使保留这些旧 key 也会跳过值解析，并在参数解析的最后一步同步为 Unity 当前 Active BuildTarget。

### 独立热更

窗口、CLI 和 Job 共用同一检查。若当前 HybridCLR 步骤之后没有 `build.package`，却要构建资源或部署，则首次生成或拷贝时读取目标主包记录，在后续 HybridCLR、Bundle 与 CDN 步骤执行前复核。窗口若在独立热更过程中进入 Google Play 上传前的脚本重载，检查点会保留已核对的主包标识，恢复后在上传前复查。缺少该标识、开关或目标不一致时停止，保留编辑器原值。适用范围、存档与复验见[独立热更与主包匹配](PipifySteps.md#独立热更与主包匹配)。

### ConvertOverrideValue 类型转换顺序

`string` → enum（`Enum.Parse` 大小写敏感）→ `Convert.ChangeType`（数字 / bool）。

## §11 使用示例

Runner 为 internal，外部通过 T7 public 入口调用（落地后示例）：

```csharp
// （T7 public 入口落地后）
using var cts = new CancellationTokenSource();
await EditorUtil.Pipify.RunBatchAsync(batch, reporter, overrides: null, cts.Token);
```

包内直接调用（如 T7 实现内部）：

```csharp
await EditorUtil.Pipify.Runner.RunBatchAsync(batch, reporter, overrides, ct);
```

## §13 关联文档

- [EditorUtil.Pipify.md](./EditorUtil.Pipify.md)
- [IPipifyProgressReporter.md](./IPipifyProgressReporter.md)
- [PipifyContext.md](./PipifyContext.md)
- [Batch.md](./Batch.md)
- [BatchItem.md](./BatchItem.md)

## 运行态、覆盖与取消边界

Runner 每步前后核对活动 Master 与 Pipify 设置的 GUID。在 `BeginBatch` 返回后、每步解析前、`ReportStep` 返回后和成功的 `EndStep` 返回后，另查目标平台、批次归属、名称与描述、步骤顺序、`ParamsJson` 及覆盖键值顺序。已保存批次须仍是原位置的同一对象，临时日常批次须仍关联原设置。发现变化即终止，最后一步成功通知期间的变化也会使整批失败。旧版空 `export.config` 参数仅接纳按当前 Master 推导的初始化值。

这些检查只比较检查时可见的状态。它们不能保证同 GUID 下的其他内容、外部源文件和产物不变，也无法撤销已经执行的步骤。`BeginBatch` 在执行保护块之前，部分参数解析和取消路径不会触发 `EndStep`。Reporter 的结束或通知异常可能遮住原错。脚本重载后旧域的异步 `finally` 不保证执行，窗口重载钩子只清理进度并记录中断。

覆盖值转换使用当前 Culture。平台字段跳过覆盖解析后强制当前 ActiveBuildTarget，WebGL 不支持首包模式在 Pipify 归一为 ClearAndCopyAll。字符串占位只递归公开字段和 IList，不覆盖属性或 Dictionary 值，未知占位符保留。旧 Config 初始化可能保存所属 Settings。

HybridCLR 步骤只镜像第一个后续 build.package 的 DevelopmentBuild，finally 恢复；普通同步 Step 多数不消费 token，取消发生在 Runner/配合的异步点，不能强制中止引擎或回滚。AllExcel 固定19项且不含 Config、Proto、包扩展，前成功产物保留。Helpers FindAnyObjectByType 包含 inactive，未限制 Active Scene 或唯一 Nova，不能推广为严格源绑定。

窗口上传交接仅在请求发出前消费 checkpoint，核 GUID、Batch内容、平台和 AAB/输入文件 Hash；不核所有 Master 值、外部凭据正文或远端状态。恢复等稳定后先清 checkpoint 再继续，失败不重传，不跨 Editor 重启恢复。
