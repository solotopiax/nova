/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  PipifyRunBatchAction.cs
 * author:    taoye
 * created:   2026/9/4
 * descrip:   按已冻结 PipifySettings 与 Batch 启动流水线的 Project Action
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Security.Cryptography;
using System.Threading;
using System.Threading.Tasks;
using Newtonsoft.Json.Linq;
using NovaFramework.Runtime;
using UnityEditor;
using Daily = NovaFramework.Editor.EditorUtil.Pipify.DailyBatches;
using Path = System.IO.Path;

namespace NovaFramework.Editor
{
    [AgentAction(
        "nova.project.pipify.run-batch",
        "运行 Pipify Batch",
        "pipify",
        AgentActionOperationType.Build,
        Description = "按活动 PipifySettings GUID 和精确名称运行完整批次。省略 source 只查已保存批次，daily 只查本机日常导出。通过异步任务核验。",
        Effects = AgentActionEffect.WorkspaceRead |
                  AgentActionEffect.WorkspaceWrite |
                  AgentActionEffect.UnityRead |
                  AgentActionEffect.UnityWrite |
                  AgentActionEffect.ExternalRead |
                  AgentActionEffect.ExternalWrite |
                  AgentActionEffect.BuildArtifact |
                  AgentActionEffect.Destructive |
                  AgentActionEffect.Credential,
        RequiredEvidence = AgentActionEvidence.Static,
        Idempotency = AgentActionIdempotency.SubmitOnce,
        RequiresConfirmation = true,
        RequiresEditMode = true,
        Locks = new[] { "unity-editor", "pipify-batch", "Assets", "Packages", "ProjectSettings", "Build" },
        VerifyLocks = new string[0])]
    internal sealed class PipifyRunBatchAction : AgentActionHandler<PipifyRunBatchAction.Request>
    {
        private readonly EditorUtil.Pipify.BatchJobQueue m_Jobs;
        private EditorUtil.Pipify.BatchJobQueue Jobs => m_Jobs ?? EditorUtil.Pipify.JobQueue;

        /// <summary>由操作注册表创建。按需访问当前编辑器的共享队列。</summary>
        internal PipifyRunBatchAction() { }

        /// <summary>隔离运行时登记与查询只使用同一指定队列，不替换全局调度状态。</summary>
        internal PipifyRunBatchAction(EditorUtil.Pipify.BatchJobQueue jobs) =>
            m_Jobs = jobs ?? throw new ArgumentNullException(nameof(jobs));

        [Serializable]
        public sealed class Request
        {
            [AgentActionRequired] public string pipifySettingsGuid;
            [AgentActionRequired] public string batchName;
            public string source;
        }

        private sealed class State
        {
            public string SettingsGuid;
            public string SettingsPath;
            public string SettingsHash;
            // 只用于内存中的计划复核，不进入公开快照或任务文件。
            public string BatchFingerprint;
            public string ActiveBuildTarget;
            public PipifySettingsSO Owner;
            public Batch Batch;
            public BatchSnapshot Snapshot;
        }

        [Serializable]
        internal sealed class BatchSnapshot
        {
            public string pipifySettingsGuid;
            public string pipifySettingsPath;
            public string pipifySettingsHash;
            public string batchName;
            public string batchDescription;
            public string activeBuildTarget;
            public string source;
            public string masterGuid;
            public int savedBatchIndex;
            public string masterHash;
            public string scenePath;
            public int sceneHandle;
            public string workbookInputsHash;
            public StepSnapshot[] steps;

            /// <summary>与执行时冻结的公开快照绑定，不将步骤参数写入任务文件。</summary>
            internal string Binding() => GenerateActionCommon.ComputeTextHash(Util.Json.Serialize(this, Newtonsoft.Json.Formatting.None));
        }

        [Serializable]
        internal sealed class StepSnapshot
        {
            public int index;
            public string stepId;
            public string paramsJson;
        }

        [Serializable]
        private sealed class Receipt
        {
            public string jobId;
            public BatchSnapshot batch;
        }

        /// <summary>
        /// 校验 PipifySettings GUID 与 Batch 名称的基础传输格式，领域存在性在 Plan 中核对。
        /// </summary>
        protected override bool TryValidateRequest(Request request, out string error)
        {
            if (request == null || !Guid.TryParseExact(request.pipifySettingsGuid, "N", out _))
            {
                error = "pipifySettingsGuid 必须是 32 位 Unity Asset GUID。";
                return false;
            }
            if (string.IsNullOrWhiteSpace(request.batchName) || request.batchName.Length > 256)
            {
                error = "batchName 必须是 1 至 256 个字符的非空名称。";
                return false;
            }

            if (request.source != null && request.source != Daily.Source)
            {
                error = "source 仅可省略或指定 daily。";
                return false;
            }
            error = null;
            return true;
        }

        /// <summary>
        /// 只读冻结 PipifySettings 文件、Batch 步骤参数、活动构建目标与可见写入摘要。
        /// </summary>
        public override Task<AgentActionHandlerPlan> PlanAsync(Request request, AgentActionExecutionContext context)
        {
            if (!TryCaptureState(request.pipifySettingsGuid, request.batchName, request.source,
                    context.CancellationToken, out State state, out string error))
            {
                return Task.FromResult(new AgentActionHandlerPlan { Status = "blocked", Summary = error });
            }

            var receipt = new Receipt { batch = state.Snapshot };
            return Task.FromResult(new AgentActionHandlerPlan
            {
                Status = "ready",
                Summary = $"将启动 Pipify Batch“{state.Batch.Name}”，共 {state.Batch.Items.Count} 个步骤。" +
                    (state.Snapshot.workbookInputsHash == null ? string.Empty :
                        "已记录所选 UI 或声音导出的组件设置和源表摘要。排队后若有变化，将停止并要求重新计划。"),
                State = state,
                DataJson = Util.Json.Serialize(state.Snapshot),
                WriteSet = BuildWriteSet(state),
                Evidence = new[]
                {
                    $"已冻结 PipifySettings={state.SettingsPath}（SHA-256={state.SettingsHash}）。",
                    $"已冻结 activeBuildTarget={state.ActiveBuildTarget} 与 {state.Batch.Items.Count} 个 StepId/ParamsJson。",
                    "具体领域写入与外部副作用由 Batch 中的已注册 Step 定义；Runner 任一步失败都会终止后续步骤。",
                },
                RecoveryPayloadJson = Util.Json.Serialize(receipt),
            });
        }

        /// <summary>
        /// 复核冻结快照后登记异步 Pipify 任务；不在 MCP 请求内阻塞等待完整构建。
        /// </summary>
        public override Task<AgentActionResult> ExecuteAsync(object state, AgentActionExecutionContext context)
        {
            if (!(state is State frozen))
            {
                return Task.FromResult(AgentActionResult.Create(null, "blocked", "Pipify Batch 冻结状态无效。"));
            }
            context.CancellationToken.ThrowIfCancellationRequested();

            if (!TryCaptureState(frozen.SettingsGuid, frozen.Snapshot.batchName, frozen.Snapshot.source,
                    context.CancellationToken, out State current, out string error) ||
                !SnapshotsEqual(frozen, current))
            {
                return Task.FromResult(AgentActionResult.Create(null, "blocked", "批次、导出输入或执行环境已变化，请重新计划。" + error));
            }

            // 两类批次都要在下一帧取得租约后复核。登记后不能沿用可变的资产引用直接执行。
            string binding = current.Snapshot.Binding();
            context.CancellationToken.ThrowIfCancellationRequested();
            string jobId = Jobs.Start(
                current.Batch,
                null,
                EditorUtil.Pipify.ScheduleOnNextEditorUpdate,
                (_, _) => StartVerified(current),
                AcquireBatchLease, binding);
            var receipt = new Receipt { jobId = jobId, batch = current.Snapshot };
            AgentActionResult result = AgentActionResult.Create(
                null,
                "partial",
                $"Pipify 批次“{current.Batch.Name}”已登记为异步任务 {jobId}。取消本次请求不会停止已登记的作业，请用原回执轮询 Verify。");
            result.ReceiptJson = Util.Json.Serialize(receipt);
            result.DataJson = result.ReceiptJson;
            result.Evidence.Add("Execute 仅登记一次异步任务；失败、断线或 domain reload 后不会自动重放 Batch。" );
            return Task.FromResult(result);
        }

        /// <summary>
        /// 只读查询异步任务状态；成功仅证明 Runner 完整结束，具体产物仍由各 Step 或后续检查核验。
        /// </summary>
        public override Task<AgentActionResult> VerifyAsync(string receiptJson, AgentActionExecutionContext context)
        {
            return Task.FromResult(VerifyReceipt(receiptJson, Jobs.Get));
        }

        /// <summary>只核对原作业。未知状态、旧版未绑定作业或批次不匹配均不能生成成功证据。</summary>
        internal static AgentActionResult VerifyReceipt(string receiptJson, Func<string, EditorUtil.Pipify.BatchJobSnapshot> readJob)
        {
            if (string.IsNullOrWhiteSpace(receiptJson))
                return AgentActionResult.Create(null, "blocked", "Pipify 批次回执为空。");
            Receipt receipt;
            try
            {
                receipt = Util.Json.Deserialize<Receipt>(receiptJson);
            }
            catch (Newtonsoft.Json.JsonException)
            {
                return AgentActionResult.Create(null, "blocked", "无法解析 Pipify 批次回执，请核对原记录。");
            }

            if (receipt?.batch == null || string.IsNullOrWhiteSpace(receipt.batch.batchName))
                return AgentActionResult.Create(null, "blocked", "Pipify 批次回执不完整。");
            if (string.IsNullOrWhiteSpace(receipt.jobId))
                return AgentActionResult.Create(null, "partial", "尚未确认启动，不会自动恢复或重放批次。");
            if (!Guid.TryParseExact(receipt.jobId, "N", out _))
                return AgentActionResult.Create(null, "blocked", "Pipify 任务编号无效。");

            var job = readJob(receipt.jobId);
            if (job == null)
                return AgentActionResult.Create(null, "partial", "尚未找到原任务状态，请核对执行记录，不要重复运行。");
            if (job.JobId != receipt.jobId || job.BatchName != receipt.batch.batchName ||
                job.ActionBatchHash != receipt.batch.Binding())
                return AgentActionResult.Create(null, "partial", "无法确认任务与原批次一致。请核对原记录和实际产物，不要重复运行。");

            AgentActionResult result;
            switch (job.State)
            {
                case EditorUtil.Pipify.BatchJobState.Waiting:
                case EditorUtil.Pipify.BatchJobState.Running:
                    result = AgentActionResult.Create(null, "partial", $"Pipify 批次当前状态为 {job.StateName}。");
                    break;
                case EditorUtil.Pipify.BatchJobState.Failed:
                    result = AgentActionResult.Create(null, "partial", "Pipify 批次执行失败，请检查本机日志。不会自动重放。");
                    break;
                case EditorUtil.Pipify.BatchJobState.Interrupted:
                    result = AgentActionResult.Create(null, "partial", "Pipify 批次已中断，请核对已执行步骤。不会自动重放。");
                    break;
                case EditorUtil.Pipify.BatchJobState.Succeeded:
                    if (receipt.batch.steps == null || receipt.batch.steps.Length == 0 ||
                        receipt.batch.steps.Where((step, index) => step == null || step.index != index ||
                            string.IsNullOrWhiteSpace(step.stepId)).Any())
                        return AgentActionResult.Create(null, "partial", "缺少完整的执行步骤，请核对原批次与产物，不要重复执行。");
                    if (!string.IsNullOrEmpty(job.Error) || !RecordedUtc(job.StartedAtUtc) || !RecordedUtc(job.CompletedAtUtc))
                        return AgentActionResult.Create(null, "partial", "任务的完成记录不完整或存在冲突，请核对原始产物。");
                    result = AgentActionResult.Create(null, "success", $"Pipify 批次“{job.BatchName}”已完整执行。");
                    result.EvidenceKinds = AgentActionEvidence.Static;
                    result.Evidence.Add("作业与本次批次快照一致，Runner 状态为 Succeeded。");
                    result.Warnings.Add("该通用证据不替代具体 Player、Bundle、设备、CDN 或浏览器运行验证。");
                    break;
                default:
                    return AgentActionResult.Create(null, "partial", "无法识别 Pipify 任务状态，请核对原记录。不会自动重放。");
            }
            result.DataJson = Util.Json.Serialize(new { receipt.jobId, state = job.StateName, receipt.batch });
            return result;
        }

        /// <summary>与异步任务保存的 UTC 往返格式一致，不用本机时钟推算是否完成。</summary>
        private static bool RecordedUtc(string value) =>
            DateTime.TryParseExact(value, "O", System.Globalization.CultureInfo.InvariantCulture,
                System.Globalization.DateTimeStyles.RoundtripKind, out var time) && time.Kind == DateTimeKind.Utc;

        /// <summary>
        /// 只运行刚刚复核的批次。日常批次仍走临时关联，项目批次仍走已保存的 Runner。
        /// </summary>
        private static Cysharp.Threading.Tasks.UniTask StartVerified(State frozen)
        {
            if (!TryCaptureState(frozen.SettingsGuid, frozen.Snapshot.batchName, frozen.Snapshot.source,
                    CancellationToken.None, out var current, out string error) ||
                !SnapshotsEqual(frozen, current))
                throw new InvalidOperationException("批次、导出输入或工作区已变化，未启动。请重新计划。" + error);
            return current.Snapshot.source == Daily.Source
                ? Daily.RunAsync(current.Batch, current.Owner)
                : EditorUtil.Pipify.RunBatchForCliAsync(current.Batch, null);
        }

        /// <summary>
        /// 从活动工作区及指定来源精确解析唯一批次。日常批次同时冻结当前 Master、场景和有效参数。
        /// </summary>
        private static bool TryCaptureState(string settingsGuid, string batchName, string source,
            CancellationToken cancellationToken, out State state, out string error)
        {
            state = null;
            error = null;
            string settingsPath = AssetDatabase.GUIDToAssetPath(settingsGuid);
            PipifySettingsSO settings = string.IsNullOrWhiteSpace(settingsPath)
                ? null
                : AssetDatabase.LoadAssetAtPath<PipifySettingsSO>(settingsPath);
            if (settings == null)
            {
                error = "pipifySettingsGuid 未解析到 PipifySettingsSO。";
                return false;
            }
            if (!EditorUtil.Config.WorkspaceActive.TryGetPersistedPipifySettings(
                    out PipifySettingsSO activeSettings, out string activeGuid, out _, out string workspaceError))
            {
                error = workspaceError;
                return false;
            }
            if (!ReferenceEquals(settings, activeSettings) ||
                !string.Equals(settingsGuid, activeGuid, StringComparison.OrdinalIgnoreCase))
            {
                error = "请求的 PipifySettings 不是 Globals 当前活动工作区。";
                return false;
            }
            if (!EditorUtil.Config.WorkspaceActive.TryGetPersistedConfigMaster(out var master, out string masterGuid, out string masterPath, out string masterError))
            {
                error = masterError;
                return false;
            }

            Batch batch;
            bool daily = source == Daily.Source;
            var scene = UnityEngine.SceneManagement.SceneManager.GetActiveScene();
            if (daily)
            {
                if (EditorUtility.IsDirty(settings) || EditorUtil.Pipify.ConfigurationEditing.HasUnsavedDraft(settings) ||
                    EditorUtility.IsDirty(master) || EditorUtil.Config.DesignTimeEditing.HasUnsavedDraft(master) ||
                    !scene.IsValid() || scene.isDirty || string.IsNullOrEmpty(scene.path))
                {
                    error = "日常导出需要已保存的活动场景、PipifySettings 和 ConfigMaster，不能自动覆盖草稿。";
                    return false;
                }
                var definition = Daily.Read(settingsGuid, masterGuid).SingleOrDefault(item => item.Name == batchName);
                if (definition == null)
                {
                    error = "当前工作区无此可用日常批次，请重新检查步骤、版本和目标范围。";
                    return false;
                }
                batch = definition.Create(master);
            }
            else
            {
                Batch[] matches = settings.Batches
                    .Where(item => item != null && string.Equals(item.Name, batchName, StringComparison.Ordinal))
                    .ToArray();
                if (matches.Length != 1)
                {
                    error = matches.Length == 0
                        ? $"PipifySettings 中不存在 Batch：{batchName}。"
                        : $"PipifySettings 中存在多个同名 Batch：{batchName}。";
                    return false;
                }
                batch = matches[0];
            }

            if (batch.Items == null || batch.Items.Count == 0)
            {
                error = EditorUtil.Pipify.Registry.EmptyBatchReason;
                return false;
            }
            var steps = new StepSnapshot[batch.Items.Count];
            for (int index = 0; index < batch.Items.Count; index++)
            {
                BatchItem item = batch.Items[index];
                PipifyStepInfo stepInfo = item == null || string.IsNullOrWhiteSpace(item.StepId)
                    ? null
                    : EditorUtil.Pipify.Registry.FindById(item.StepId);
                if (stepInfo == null)
                {
                    error = $"Batch 第 {index + 1} 步未配置有效的已注册 StepId。";
                    return false;
                }
                steps[index] = new StepSnapshot
                {
                    index = index,
                    stepId = item.StepId,
                    paramsJson = RedactParamsJson(stepInfo, item.ParamsJson),
                };
            }

            string settingsHash;
            string masterHash = null;
            string workbookInputsHash;
            try
            {
                workbookInputsHash = CaptureWorkbookInputs(batch.Items, cancellationToken);
                if (workbookInputsHash != null && !daily &&
                    (EditorUtility.IsDirty(settings) || EditorUtil.Pipify.ConfigurationEditing.HasUnsavedDraft(settings) ||
                     EditorUtility.IsDirty(master) || EditorUtil.Config.DesignTimeEditing.HasUnsavedDraft(master)))
                {
                    error = "导出前请先核对并保存流水线和配置草稿。";
                    return false;
                }
                settingsHash = ComputeFileSha256(Path.GetFullPath(settingsPath));
                if (daily || workbookInputsHash != null) masterHash = ComputeFileSha256(Path.GetFullPath(masterPath));
            }
            catch (OperationCanceledException) { throw; }
            catch (InvalidDataException invalid)
            {
                error = invalid.Message;
                return false;
            }
            catch (Exception)
            {
                error = "无法核对批次工作区、组件设置或导出源表，请检查文件与参数后重新计划。";
                return false;
            }

            state = new State
            {
                SettingsGuid = settingsGuid.ToLowerInvariant(),
                Owner = settings,
                SettingsPath = settingsPath,
                SettingsHash = settingsHash,
                BatchFingerprint = EditorUtil.Pipify.GetBatchFingerprint(batch),
                ActiveBuildTarget = EditorUserBuildSettings.activeBuildTarget.ToString(),
                Batch = batch,
                Snapshot = new BatchSnapshot
                {
                    pipifySettingsGuid = settingsGuid.ToLowerInvariant(),
                    pipifySettingsPath = settingsPath,
                    pipifySettingsHash = settingsHash,
                    batchName = batch.Name,
                    batchDescription = batch.Description ?? string.Empty,
                    activeBuildTarget = EditorUserBuildSettings.activeBuildTarget.ToString(),
                    source = source,
                    masterGuid = masterGuid,
                    savedBatchIndex = daily ? -1 : settings.Batches.IndexOf(batch),
                    masterHash = masterHash,
                    scenePath = daily || workbookInputsHash != null ? scene.path : null,
                    sceneHandle = daily || workbookInputsHash != null ? scene.handle : 0,
                    workbookInputsHash = workbookInputsHash,
                    steps = steps,
                },
            };
            return true;
        }

        internal sealed class WorkbookScope
        {
            internal bool All;
            internal readonly HashSet<string> Units = new HashSet<string>(StringComparer.Ordinal);
        }

        /// <summary>只跟踪内置 UI 和声音导出。精确匹配步骤名称，不推断项目自定义步骤。</summary>
        internal static WorkbookScope WorkbookRequests(IEnumerable<BatchItem> steps, string module)
        {
            var scope = new WorkbookScope();
            string prefix = "export." + module + ".";
            foreach (BatchItem step in steps)
            {
                string id = step.StepId;
                if (id == "export.excel.all" || id == "export.excel.data" || id == "export.excel.code" ||
                    id == prefix + "data" || id == prefix + "code")
                    scope.All = true;
                if (id != prefix + "unit.data" && id != prefix + "unit.code") continue;
                var value = Util.Json.Deserialize<PipifySteps.UnitParams>(step.ParamsJson)?.SourcePath;
                if (!UIExportAction.IsSourcePath(value) || value.Trim() != value ||
                    EditorUtil.Pipify.ContainsStandardPlaceholder(value))
                    throw new InvalidDataException("单表导出必须指定组件中已配置的 Excel 相对路径。");
                scope.Units.Add(value);
            }
            return scope.All || scope.Units.Count != 0 ? scope : null;
        }

        /// <summary>单表 UI 也会校验整个配置的共享 Schema。声音单表只核对此次明确选择的工作簿。</summary>
        internal static string[] WorkbookFiles(string module, WorkbookScope requests, IEnumerable<string> configured)
        {
            var units = configured?.ToArray();
            if (units == null || units.Length == 0 || units.Any(string.IsNullOrWhiteSpace) ||
                units.Distinct(StringComparer.OrdinalIgnoreCase).Count() != units.Length ||
                !requests.Units.IsSubsetOf(units))
                throw new InvalidDataException("请核对 " + module + " 组件中的 Excel 来源和单表选择。");
            string[] files = module == "ui" || requests.All ? units : units.Where(requests.Units.Contains).ToArray();
            if (files.Any(path => !UIExportAction.IsSourcePath(path)))
                throw new InvalidDataException("请为 " + module + " 配置有效的相对 Excel 路径。");
            return files;
        }

        /// <summary>复用导出动作的文件快照，收据只增加合并摘要，不带工作簿正文和绝对路径列表。</summary>
        internal static string WorkbookDigest(string component, string settings, IEnumerable<string> paths,
            CancellationToken cancellationToken)
        {
            cancellationToken.ThrowIfCancellationRequested();
            var snapshot = DataModuleExportActionCommon.CaptureInputs(paths, null, cancellationToken);
            if (snapshot.files.Length == 0 || snapshot.files.Any(file => !file.exists || string.IsNullOrEmpty(file.sha256)))
                throw new InvalidDataException("导出工作簿缺失，请检查源表后重新计划。");
            return GenerateActionCommon.ComputeTextHash(Util.Json.Serialize(new { component, settings, snapshot.files }));
        }

        /// <summary>计划、执行和实际启动分别读取当前配置与源表，UI 和声音各读一次。</summary>
        private static string CaptureWorkbookInputs(List<BatchItem> steps, CancellationToken cancellationToken)
        {
            var ui = WorkbookRequests(steps, "ui");
            var sound = WorkbookRequests(steps, "sound");
            if (ui == null && sound == null) return null;
            // 全量 Step 查找已加载的 Nova，领域解析器只看活动场景。多场景下不能冻结一个实例再运行另一个。
            if (UnityEngine.Object.FindObjectsByType<Nova>(UnityEngine.FindObjectsInactive.Include,
                    UnityEngine.FindObjectsSortMode.None).Length != 1)
                throw new InvalidDataException("请确认已加载的场景中只有一个 Nova，再计划 UI 或声音导出。");
            string Capture(string module, WorkbookScope selections, IDataTableSettings settings, string id, string hash)
            {
                var files = WorkbookFiles(module, selections, settings.Units?.Select(unit => unit?.SourcePath));
                foreach (string file in files)
                    if (!DataModuleExportActionCommon.TryValidateSourceFile(settings.SourceDirPath, file, out _))
                        throw new InvalidDataException("无法确认 " + module + " 的项目内 Excel 源文件，请核对组件设置。");
                return WorkbookDigest(id, hash, files.Select(file => Path.Combine(settings.SourceDirPath, file)), cancellationToken);
            }
            string uiHash = null, soundHash = null;
            if (ui != null)
            {
                if (!UISettingsResolver.TryResolve(out var value, out string error)) throw new InvalidDataException(error);
                uiHash = Capture("ui", ui, value.Settings, value.ComponentId, value.SettingsHash);
            }
            if (sound != null)
            {
                if (!SoundSettingsResolver.TryResolve(out var value, out string error)) throw new InvalidDataException(error);
                soundHash = Capture("sound", sound, value.Settings, value.ComponentId, value.SettingsHash);
            }
            return GenerateActionCommon.ComputeTextHash("ui=" + uiHash + "|sound=" + soundHash);
        }

        /// <summary>
        /// 按 Step 参数类型上的 PipifyPassword 标记脱敏公开快照，避免凭据进入 Plan、Receipt 与日志。
        /// 原始参数仍保留在 PipifySettings 中，并由文件哈希负责执行前漂移校验。
        /// </summary>
        internal static string RedactParamsJson(PipifyStepInfo stepInfo, string paramsJson)
        {
            string source = paramsJson ?? string.Empty;
            if (stepInfo?.ParamsType == null || string.IsNullOrWhiteSpace(source)) return source;

            FieldInfo[] passwordFields = stepInfo.ParamsType
                .GetFields(BindingFlags.Public | BindingFlags.Instance)
                .Where(field => field.GetCustomAttribute<PipifyPasswordAttribute>() != null)
                .ToArray();
            if (passwordFields.Length == 0) return source;

            try
            {
                JObject jsonObject = JObject.Parse(source);
                foreach (FieldInfo field in passwordFields)
                {
                    JProperty property = jsonObject.Property(field.Name, StringComparison.Ordinal);
                    if (property != null) property.Value = "***";
                }
                return jsonObject.ToString(Newtonsoft.Json.Formatting.None);
            }
            catch
            {
                return "{\"redacted\":true}";
            }
        }

        /// <summary>
        /// 比较 Plan 与 Execute 两次捕获的设置文件、构建目标和 Batch 步骤快照。
        /// </summary>
        private static bool SnapshotsEqual(State left, State right)
        {
            return left != null && right != null &&
                   string.Equals(left.SettingsGuid, right.SettingsGuid, StringComparison.OrdinalIgnoreCase) &&
                   string.Equals(left.SettingsPath, right.SettingsPath, StringComparison.Ordinal) &&
                   string.Equals(left.SettingsHash, right.SettingsHash, StringComparison.Ordinal) &&
                   string.Equals(left.BatchFingerprint, right.BatchFingerprint, StringComparison.Ordinal) &&
                   string.Equals(left.ActiveBuildTarget, right.ActiveBuildTarget, StringComparison.Ordinal) &&
                   string.Equals(Util.Json.Serialize(left.Snapshot), Util.Json.Serialize(right.Snapshot), StringComparison.Ordinal);
        }

        /// <summary>
        /// 生成可审阅的保守写入摘要；精确领域路径仍由每个已配置 Step 的参数契约决定。
        /// </summary>
        private static string[] BuildWriteSet(State state)
        {
            var writeSet = new List<string>
            {
                state.SettingsPath + " (read-only configuration)",
                "Pipify configured workspace/build/external outputs",
            };
            writeSet.AddRange(state.Snapshot.steps.Select(step => $"Step[{step.index}] {step.stepId}"));
            return writeSet.ToArray();
        }

        /// <summary>
        /// 在异步 Batch 的真实运行期重新取得资源锁，避免 Execute 返回后其它 Project Action 并发写入。
        /// </summary>
        private static IDisposable AcquireBatchLease()
        {
            string[] locks = { "unity-editor", "pipify-batch", "Assets", "Packages", "ProjectSettings", "Build" };
            if (!AgentActionLockManager.TryAcquire(locks, out IDisposable lease))
            {
                throw new InvalidOperationException("Pipify Batch 所需资源正被其它 Action 使用。" );
            }
            return lease;
        }

        /// <summary>
        /// 计算指定设置资产文件的 SHA-256，防止 Plan 后配置被静默替换。
        /// </summary>
        private static string ComputeFileSha256(string fullPath)
        {
            using (FileStream stream = File.OpenRead(fullPath))
            using (SHA256 sha256 = SHA256.Create())
            {
                return string.Concat(sha256.ComputeHash(stream).Select(item => item.ToString("x2")));
            }
        }
    }
}
