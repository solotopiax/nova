# EditorUtil.Pipify

按项目目标[选择小步骤](./PipifySteps.md#把小步骤组合成项目流程)，可从[多个已保存批次复用条目](./EditorUtil.Pipify.ConfigurationEditing.md#从不同批次提取步骤)，也可让[项目定制步骤](./PipifyContext.md#项目定制步骤)通过同一批次的结果接口交接数据。

用 Codex 重复导出配置和数据、复用已保存的本地构建时，先查[日常批次的匹配和执行](EditorUtil.Pipify.ConfigurationEditing.md#codex-日常批次)。自动整理出的导出批次只在对应 Job 执行期间关联其工作区，沿用同一 Runner，不修改项目流水线资产。

**排队或执行时改了批次，接下来怎么办？** 先按原作业编号查状态。检测到步骤增删、重排、参数或覆盖值变化时，Pipify 会停止执行后续步骤。即使刚刚看到最后一步完成，也要核对批次终态。先查已经写出的文件、已开始的上传和实际缺少的结果，再为剩余工作重新计划。取消 Codex 请求不会停止已登记的作业，切勿因暂时没有结果就重复提交。

## §1 文件头

| 项 | 值 |
|---|---|
| 类签名 | `public static partial class EditorUtil.Pipify` |
| 命名空间 | `NovaFramework.Editor` |
| 全局访问 | `EditorUtil.Pipify` |
| 功能描述 | Pipify 自动化流水线执行引擎入口，UI 与 CLI 共享同一 Runner |

## §2 文件表

| 文件 | 类 | 说明 |
|---|---|---|
| [EditorUtil.Pipify/EditorUtil.Pipify.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.Pipify/EditorUtil.Pipify.cs) | `EditorUtil.Pipify` | 主类骨架 |
| [EditorUtil.Pipify/EditorUtil.Pipify.Visitors.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.Pipify/EditorUtil.Pipify.Visitors.cs) | `EditorUtil.Pipify` | 常量（`c_LogPrefix`） |
| [EditorUtil.Pipify/EditorUtil.Pipify.Registry.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.Pipify/EditorUtil.Pipify.Registry.cs) | `EditorUtil.Pipify.Registry` | TypeCache 扫描注册表 |
| [EditorUtil.Pipify/Definitions/PipifyStepAttribute.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.Pipify/Definitions/PipifyStepAttribute.cs) | `PipifyStepAttribute` | Step 标注特性 |
| [EditorUtil.Pipify/Definitions/PipifyStepInfo.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.Pipify/Definitions/PipifyStepInfo.cs) | `PipifyStepInfo` | Step 元信息记录 |
| [EditorUtil.Pipify/Definitions/PipifyContext.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.Pipify/Definitions/PipifyContext.cs) | `PipifyContext` | Runner 下行上下文 |
| [EditorUtil.Pipify/Definitions/IPipifyProgressReporter.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.Pipify/Definitions/IPipifyProgressReporter.cs) | `IPipifyProgressReporter` | 进度汇报接口 |
| [EditorUtil.Pipify/Definitions/Batch.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.Pipify/Definitions/Batch.cs) | `Batch` | 批次数据 |
| [EditorUtil.Pipify/Definitions/BatchItem.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.Pipify/Definitions/BatchItem.cs) | `BatchItem` | 批次条目 |
| [EditorUtil.Pipify/Definitions/PipifySettingsSO.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.Pipify/Definitions/PipifySettingsSO.cs) | `PipifySettingsSO` | 持久化 SO 存档 |
| [EditorUtil.Pipify/EditorUtil.Pipify.Methods.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.Pipify/EditorUtil.Pipify.Methods.cs) | `EditorUtil.Pipify` | 参数默认值、旧 Config 参数迁移、CLI 覆盖、Active BuildTarget 平台同步与类型转换工具方法 |
| [EditorUtil.Pipify/EditorUtil.Pipify.Runner.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.Pipify/EditorUtil.Pipify.Runner.cs) | `EditorUtil.Pipify.Runner` | 纯执行引擎（internal static class） |
| [EditorUtil.Pipify/EditorUtil.Pipify.AsyncJob.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.Pipify/EditorUtil.Pipify.AsyncJob.cs) | `EditorUtil.Pipify` | Editor 外部调用的异步任务启动、状态保存与查询 |
| [EditorUtil.Pipify/EditorUtil.Pipify.WindowReporter.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.Pipify/EditorUtil.Pipify.WindowReporter.cs) | `EditorUtil.Pipify.WindowReporter` | Window 宿主进度 Reporter（EditorUtility 模态进度条） |
| [EditorUtil.Pipify/EditorUtil.Pipify.WindowUpload.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.Pipify/EditorUtil.Pipify.WindowUpload.cs) | `EditorUtil.Pipify` | 窗口构建后、上传尚未开始时的程序集重载交接 |
| [EditorUtil.Pipify/EditorUtil.Pipify.CliReporter.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.Pipify/EditorUtil.Pipify.CliReporter.cs) | `EditorUtil.Pipify.CliReporter` | CLI 宿主进度 Reporter（纯日志，恒返回 false） |
| [EditorUtil.Pipify/Steps/PipifySteps.HybridCLR.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.Pipify/Steps/PipifySteps.HybridCLR.cs) | `PipifySteps` | 内置 Step：HybridCLR 分组 10 个 Step（3 个主流程：`hybridclr.validate_linkxml` / `hybridclr.copy_aot_dll` / `hybridclr.copy_game_dll`；仅编译 DLL 入口：`hybridclr.compile_dll_active_build_target`；对齐 HybridCLR/Generate 子菜单的 6 个细粒度入口：`hybridclr.generate_all` / `hybridclr.generate_linkxml` / `hybridclr.generate_method_bridge` / `hybridclr.generate_aot_generic_reference` / `hybridclr.generate_il2cpp_def` / `hybridclr.generate_aot_dlls`） |
| [EditorUtil.Pipify/Steps/PipifySteps.BundleBuilder.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.Pipify/Steps/PipifySteps.BundleBuilder.cs) | `PipifySteps` | 内置 Step：构建资源分组 2 个独立入口（`bundlebuilder.build` / DisplayName=Bundles：标准 ScriptableBuildPipeline + AssetBundle；`bundlebuilder.build_raw_file` / DisplayName=Raw Files：PackRawFile 对应 RawFileBuildPipeline + RawBundle）；WebGL 支持纯 CDN、按 Tag 首包和全量首包三种布局 |
| [EditorUtil.Pipify/Definitions/PipifyDropdownAttribute.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.Pipify/Definitions/PipifyDropdownAttribute.cs) | `PipifyDropdownAttribute` | string 字段渲染特性：以接口实现类下拉框形式编辑（存储 FullName） |
| [EditorUtil.Pipify/Definitions/PipifyDynamicDropdownAttribute.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.Pipify/Definitions/PipifyDynamicDropdownAttribute.cs) | `PipifyDynamicDropdownAttribute` | string 字段渲染特性：动态选项下拉框（每帧调用 Provider 取 string[]） |
| [EditorUtil.Pipify/Definitions/PipifyDynamicDefaultAttribute.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.Pipify/Definitions/PipifyDynamicDefaultAttribute.cs) | `PipifyDynamicDefaultAttribute` | string 字段渲染特性：值为空时显示动态默认值占位（不写回字段） |
| [EditorUtil.Pipify/Definitions/PipifyPasswordAttribute.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.Pipify/Definitions/PipifyPasswordAttribute.cs) | `PipifyPasswordAttribute` | string 字段渲染特性：PipifyWindow 使用 PasswordField，存储仍为普通字符串 |
| [EditorUtil.Pipify/Definitions/PipifyReadOnlyAttribute.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.Pipify/Definitions/PipifyReadOnlyAttribute.cs) | `PipifyReadOnlyAttribute` | 字段渲染特性：PipifyWindow 禁用该字段编辑；当前用于随 Unity Active BuildTarget 同步的平台字段 |
| [EditorUtil.Pipify/Definitions/PipifyVisibleWhenAttribute.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.Pipify/Definitions/PipifyVisibleWhenAttribute.cs) | `PipifyVisibleWhenAttribute` | 字段显隐特性：依赖另一字段当前整型化值匹配 AnyOf 时才显示 |
| [EditorUtil.Pipify/Steps/PipifySteps.Build.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.Pipify/Steps/PipifySteps.Build.cs) | `PipifySteps` | 内置 Step：打包分组 1 个 Step |
| [EditorUtil.Pipify/Steps/PipifySteps.GooglePlay.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.Pipify/Steps/PipifySteps.GooglePlay.cs) | `PipifySteps` | `googleplay.upload_aab`：同批次成功 AAB 或显式路径上传，默认内部测试草稿，凭据仅填写项目根相对路径，执行时转换为绝对路径 |
| [EditorUtil.Pipify/Steps/PipifySteps.Export.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.Pipify/Steps/PipifySteps.Export.cs) | `PipifySteps` | 内置 Step：Config 导出 |
| [EditorUtil.Pipify/Steps/PipifySteps.Export.All.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.Pipify/Steps/PipifySteps.Export.All.cs) | `PipifySteps` | 内置 Step：`export.excel.all`，顺序聚合所有 Excel 派生导出，排除 Config 与 Proto |
| [EditorUtil.Pipify/Steps/PipifySteps.Notification.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.Pipify/Steps/PipifySteps.Notification.cs) | `PipifySteps` | 内置 Step：`notification.feishu_webhook`，发送飞书机器人文本消息 |
| [EditorUtil.Pipify/Steps/PipifySteps.Definitions.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.Pipify/Steps/PipifySteps.Definitions.cs) | `PipifySteps` | 内置 Step 嵌套参数类集中定义（Config 导出、打包、外壳、飞书 Webhook） |

## §5 完整公开 API

### EditorUtil.Pipify（主入口）

| 成员 | 签名 | 说明 |
|---|---|---|
| `RunBatchAsync` | `static UniTask RunBatchAsync(Batch, EditorWindow host)` | UI 宿主入口：使用模态进度条 WindowReporter 执行 Batch；host 用于 Batch 末尾 `ShowNotification` 弹结果浮窗，传 null 时只写日志 |
| `RunBatchForCliAsync` | `static UniTask RunBatchForCliAsync(Batch, IReadOnlyDictionary<string, string>)` | CLI 宿主入口：使用纯日志 CliReporter 执行 Batch，支持参数覆盖；overrides 为 null 表示不覆盖 |
| `StartBatchJob` | `static string StartBatchJob(Batch, IReadOnlyDictionary<string, string>)` | Editor 外部调用入口：只登记任务并立即返回任务编号，下一次 Editor update 才开始执行 Batch；同一时间只允许一条等待或运行中的任务 |
| `GetBatchJob` | `static BatchJobSnapshot GetBatchJob(string)` | 按任务编号查询状态；不存在时返回 null。`StateName` 为 Waiting / Running / Succeeded / Failed / Interrupted，失败或中断详情见 `Error`；内存状态丢失后会从 `Library/Nova/Pipify/Jobs` 读取持久化快照，未完成任务在 domain reload 后标记为 Interrupted |
| `Registry` | — | Step 元信息注册表（嵌套静态类） |

通过受控操作 `nova.project.pipify.run-batch` 登记的作业另存 `ActionBatchHash`，用于核对脱敏后的批次快照。直接调用和历史任务可以没有该字段。未识别的持久化状态不能恢复为成功。内存丢失后，等待或执行中的作业只标记一次中断，保留原摘要，不自动继续。作业记录不能替代产物或授权。详细规则见[批次执行与核验](../EditorUtil.AgentActions/EditorUtil.AgentActions.md)。

### EditorUtil.Pipify.Registry（注册表）

| 成员 | 签名 | 说明 |
|---|---|---|
| `Rebuild()` | `static void` | 重新扫描全工程 `[PipifyStep]` 静态方法，刷新注册表；域重载时静态构造自动调用 |
| `GetAll()` | `static IReadOnlyCollection<PipifyStepInfo>` | 获取全部已注册 Step |
| `FindById(id)` | `static PipifyStepInfo` | 按 ID 查找 Step，未命中或 id 为空返回 null |
| `GroupByCategory()` | `static IEnumerable<IGrouping<string, PipifyStepInfo>>` | 按 Category 分组，组内按 DisplayName 升序 |

Registry 还会在内部统一收集 Batch 中未注册的 StepId。Window 用该结果禁用运行并显示原因，Runner 在 UI、CLI 和外部任务入口真正执行前再次预检，防止缺失 Step 位于中间时前序步骤已经产生副作用。

### EditorUtil.Pipify.Runner（执行引擎，internal）

| 成员 | 签名 | 说明 |
|---|---|---|
| `RunBatchAsync` | `static async UniTask RunBatchAsync(Batch, IPipifyProgressReporter, IReadOnlyDictionary<string, string>, CancellationToken)` | 顺序执行 Batch 所有 Item；batch/reporter 为 null 抛 ArgumentNullException；任一步 throw 即中断并向 reporter 汇报失败 |

### 关键常量（内部）

| 常量 | 值 | 说明 |
|---|---|---|
| `c_LogPrefix` | `"[Pipify]"` | 所有日志消息的统一前缀 |

## §9 关键算法

### Registry 签名校验（ValidateSignature）

合法签名必须同时满足：
1. 方法为 `static`
2. 返回类型为 `UniTask`
3. 首参为 `PipifyContext`
4. 参数个数为 1（无参 Step）或 2（有参 Step，第二参须为 `[Serializable] class`）

任一条件不满足均 `Log.Error` 并跳过，不影响其他 Step 的注册。

### 可选 Package Step 生命周期

- Package 内的静态方法使用 `[PipifyStep]` 声明后，由 Registry 通过 `TypeCache` 自动发现，不需要 Framework 中央注册表硬编码。
- Package 安装并完成域重载后，对应 Step 自动出现在新增菜单；Package 卸载并完成域重载后，对应新增入口自动消失。
- 已保存的 `BatchItem` 只持有稳定 `StepId + ParamsJson`，Package 卸载时不会形成 Missing Script，也不会自动删除配置。
- Batch 中存在未注册 Step 时，窗口以红色 `[Missing] StepId` 标记条目、禁用运行按钮并说明原因；Runner 同时在任何步骤执行前拦截 UI、CLI 与外部任务入口。
- 重新安装提供该 Step 的 Package 后，只要 StepId 未变化，原条目和参数会自动恢复；Package 升级时应保持 StepId 与参数 JSON 的兼容性。

### Runner 执行循环（RunBatchAsync）

1. batch / reporter 为 null 立即抛 `ArgumentNullException`
2. 预检整个 Batch 的 StepId；存在未注册 Step 时，在任何 Step 执行和 Reporter 开始前一次性抛错
3. 在 `reporter.BeginBatch(name, count)` 前记下批次定义，按原始步数运行。开始通知返回后、每步开始时、进度通知返回后以及每步成功通知返回后都[复核批次](EditorUtil.Pipify.Runner.md#运行态覆盖与取消边界)
4. 对每个 `BatchItem`：
   - `ct.ThrowIfCancellationRequested()` 响应外部取消
   - `Registry.FindById(stepId)` 查找元信息，未命中抛 `InvalidOperationException`
   - 若为旧版空参数 `export.config`：从当前激活 ConfigMaster 初始化 Platform / Channel / DevelopMode，先写入条目并保存所属 PipifySettingsSO；Platform 只是兼容快照，执行期会再次同步 Active BuildTarget
   - 其他有参 Step：ParamsJson 非空则反序列化，否则创建默认参数实例
   - 调用 `ApplyOverridesForItem` 应用仅本次执行有效的 CLI 参数；标记 `[PipifyReadOnly]` 的平台字段会直接跳过 CLI 值解析，随后统一同步到 Unity 当前 Active BuildTarget。故 `export.config.Platform`、`build.package.Target`、`bundlebuilder.build.Target`、`bundlebuilder.build_raw_file.Target` 的旧 ParamsJson 或 CLI override 不会改变实际平台；其他字段仍按既有规则覆盖且不回写
   - 在 Step 调用前递归解析参数对象全部公开字符串字段及列表元素中的 `{Platform}` / `{Channel}` / `{Package}` / `{Version}` / `{Time}`；上下文来自当前激活 ConfigMaster、canonical [Nova.prefab](../../../../Prefabs/Nova.prefab) 默认包、`Application.version` 与该 Step 的统一解析时刻。替换只作用于本次参数快照，不回写 ParamsJson 或 Config 资产；未知占位符保持原样
   - `hybridclr.*` Step 若后续存在 `build.package`：先按同一套参数解析规则（含 CLI override）取得该 Player 构建的 `DevelopmentBuild`，仅在该 HybridCLR Step 执行期间临时镜像到 `EditorUserBuildSettings.development`，并在成功、失败或取消后还原；没有后续 Player 构建的纯热更 Batch 不改全局设置
   - 没有后续 Player 且会将 HybridCLR 产物用于 Bundle 或 CDN 时，按[独立热更与主包匹配](PipifySteps.md#独立热更与主包匹配)复核成功构建的主包记录。记录只供兼容性检查，不是可上传的 Player 产物
   - 构造 `PipifyContext` 并下发
   - `reporter.ReportStep(i, name, 0f)` 返回 true 时抛 `OperationCanceledException`（Window 取消按钮）
   - `info.Method.Invoke(null, args)` 反射调用，得 `UniTask` 后 `await`
   - `TargetInvocationException` 解包为 `InnerException`，经 `ExceptionDispatchInfo.Capture().Throw()` 保留原始栈后重新抛出
   - Step 调用保护块内异常先调 `reporter.EndStep(i, false, elapsed, ex)` 再 throw；前置参数解析和取消不在此保证内
5. 全部成功后 `reporter.EndBatch(true, total)`；已开始执行后的异常在 `finally` 中以 `success=false` 调用

### ApplyOverridesForItem 覆盖规则

两个键都匹配同一可写字段时，按传入字典的枚举顺序依次赋值，最后一次赋值生效。建议为同一字段只传一个有效值。

- `stepId[itemIndex].fieldName`：精确匹配当前 Item 索引
- `stepId.fieldName`（不含 `[`）：匹配该 Step 所有 Item

字段类型转换顺序：`string` → enum（`Enum.Parse` 大小写敏感）→ `Convert.ChangeType`（数字 / bool）。字段不存在时抛 `InvalidOperationException`。

平台字段的 key 仍会按上述格式被解析，以兼容已有 CI 参数；但值在覆盖后由 `SynchronizeActivePlatform` 覆盖，不能用于跨平台执行同一 Unity Editor 会话。

### Editor 外部异步任务

`StartBatchJob` 用于 Unity Pipeline `/api/exec` 等必须快速返回的 Editor 外部调用：

1. 空批次可以保留为草稿。运行前必须至少有一个步骤且所有步骤已注册。`StartBatchJob` 先保存 `Waiting` 再登记活动任务并安排执行，成功登记后返回 `JobId`。
2. 默认在下一次 `EditorApplication.update` 解除回调。只有仍处于 `Waiting` 的活动任务可执行。写入 `Running` 和开始时间前先比对登记时的批次及覆盖参数，取得执行租约后再次比对。任一处发现变化，作业记为 `Failed`，不调用 Runner。
3. Runner 正常返回且租约正常释放后才尝试保存 `Succeeded`。保存 `Running`、获取或释放租约、运行时发生异常（包括取消）均记为 `Failed`。内存和 Console 可保留详情，失败快照只写通用说明。
4. 外部调用方使用 `GetBatchJob(jobId)` 查询最终结果。未知任务编号返回 null。
5. 任务状态另保存在 `Library/Nova/Pipify/Jobs/`；Domain Reload 后可查询旧任务编号，未结束的任务会标为 `Interrupted`，不会自动重放。

生产环境共用一个 `BatchJobQueue`。首次保存失败时不占用队列，也不调度。调度器登记回调后若在执行前抛错，任务按失败收尾。迟到或重复的回调会核对作业编号和状态，不能重放任务。

状态先写同目录的临时文件，再移动或替换目标文件。收尾时尝试保存完成时间与终态，即使保存失败也清除匹配的活动作业编号。若成功记录未能保存，内存状态降为 `Interrupted`。此时先核对原作业和产物，不要直接重跑。队列空闲只说明可登记作业。取消和失败都不会撤销已完成的步骤或外部写入。

默认两参入口延迟调度，内部注入的 `scheduler` 也可同步调度。队列保留原对象引用，在内存中比对名称、描述、步骤及参数和覆盖键值顺序。直接调用不会在排队时锁定整个工作区。受控操作另有[计划与执行复核](../EditorUtil.AgentActions/EditorUtil.AgentActions.md)。重载后第一次用 `GetBatchJob` 读取旧 `Waiting / Running` 记录时会写回 `Interrupted`。

该入口不改变 Runner 顺序、Step 行为、参数覆盖或 Reporter 语义。正式 batchmode CLI 使用 `Cli.Run()` 异步等待并根据结果退出进程，调用命令须省略 `-quit`。

Runner 为每个 Batch 创建独立的构建记录，不跨 Batch 复用。窗口已有成功产物并即将调用 `googleplay.upload_aab` 时，通过 `SessionState` 保存尚未执行的游标、工作区 GUID、配置与产物指纹、构建时身份，完成编译和重载后从同一 Runner 继续；不重复构建，不保存签名密码或参数正文。上传开始前消费检查点，已经开始的上传不会自动重试。CLI / Job 保留中断后不重放语义。上传配置见 [Google Play 上传](PipifySteps.GooglePlay.md)。

## §11 使用示例

```csharp
// 查询所有 Step 并按分组展示
foreach (var group in EditorUtil.Pipify.Registry.GroupByCategory())
{
    Debug.Log($"[{group.Key}]");
    foreach (PipifyStepInfo info in group)
        Debug.Log($"  {info.Id} -> {info.DisplayName}");
}

// 按 ID 查找
PipifyStepInfo step = EditorUtil.Pipify.Registry.FindById("export.config");
if (step != null)
    Debug.Log($"找到 Step：{step.DisplayName}");

// 强制刷新（热重载后）
EditorUtil.Pipify.Registry.Rebuild();
```

Runner 由 public 入口间接调用，不对外直接暴露。

```csharp
// UI 宿主：模态进度条 + 宿主窗口右下角浮窗
await EditorUtil.Pipify.RunBatchAsync(batch, hostWindow);

// CLI 宿主：纯日志，带参数覆盖
var overrides = new Dictionary<string, string> { ["build.package.OutputFolderPath"] = "/tmp/out" };
await EditorUtil.Pipify.RunBatchForCliAsync(batch, overrides);

// CLI 宿主：不覆盖参数
await EditorUtil.Pipify.RunBatchForCliAsync(batch, null);

// Unity Pipeline / 其他 Editor 外部调用：立即取得任务编号，再轮询状态
string jobId = EditorUtil.Pipify.StartBatchJob(batch, overrides: null);
EditorUtil.Pipify.BatchJobSnapshot job = EditorUtil.Pipify.GetBatchJob(jobId);
Debug.Log($"{job.StateName}: {job.Error}");
```

## §13 关联文档

按需生产主图集时使用 [SpriteAtlasGeneration](../EditorUtil.SpriteAtlasGeneration.md) 的 `spriteatlas.generate` / `spriteatlas.recover`，由项目显式配置顺序；默认不改旧 Batch。新增参数是精确路径与预演布尔值，仍通过原配置 Action、窗口或 CLI 运行，不注册自动构建回调。

- [PipifyStepAttribute.md](./PipifyStepAttribute.md)
- [PipifyStepInfo.md](./PipifyStepInfo.md)
- [PipifyContext.md](./PipifyContext.md)
- [PipifyDropdownAttribute.md](./PipifyDropdownAttribute.md)
- [PipifyDynamicDropdownAttribute.md](./PipifyDynamicDropdownAttribute.md)
- [PipifyDynamicDefaultAttribute.md](./PipifyDynamicDefaultAttribute.md)
- [PipifyPasswordAttribute.md](./PipifyPasswordAttribute.md)
- [PipifyVisibleWhenAttribute.md](./PipifyVisibleWhenAttribute.md)
- [IPipifyProgressReporter.md](./IPipifyProgressReporter.md)
- [Batch.md](./Batch.md)
- [BatchItem.md](./BatchItem.md)
- [PipifySettingsSO.md](./PipifySettingsSO.md)
- [EditorUtil.Pipify.Runner.md](./EditorUtil.Pipify.Runner.md)
- [Editor.md](../../Editor.md)
