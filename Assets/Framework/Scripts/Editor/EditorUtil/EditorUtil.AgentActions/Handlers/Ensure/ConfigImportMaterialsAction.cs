/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  ConfigImportMaterialsAction.cs
 * author:    Nova
 * created:   2026/12/17
 * descrip:   按用户确认的物料预览保存并独立核验 ConfigMaster 和附件
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Threading;
using System.Threading.Tasks;
using Newtonsoft.Json;
using UnityEditor;
using Session = NovaFramework.Editor.EditorUtil.Config.MaterialPreviewSession;
using Panels = NovaFramework.Editor.EditorUtil.Config.PanelEditing;

namespace NovaFramework.Editor
{
    /// <summary>
    /// 按同一发布的预览提交一次。只保存设计态配置和已列出的附件，不导出运行配置。
    /// </summary>
    [AgentAction("nova.project.config.import-materials", "确认导入线上运营物料", "config", AgentActionOperationType.Ensure,
        Description = "复核预览、Master、绑定、规则和附件，确认保存后对同一发布重新比较。不再请求后台。",
        Effects = AgentActionEffect.WorkspaceRead | AgentActionEffect.WorkspaceWrite | AgentActionEffect.UnityRead |
            AgentActionEffect.UnityWrite | AgentActionEffect.Credential,
        RequiredEvidence = AgentActionEvidence.Static | AgentActionEvidence.Artifact, Idempotency = AgentActionIdempotency.EnsureState,
        RequiresConfirmation = true, RequiresEditMode = true, Locks = new[] { "unity-editor", "configmaster-assets" })]
    internal sealed class ConfigImportMaterialsAction : AgentActionHandler<ConfigImportMaterialsAction.Request>
    {
        /// <summary>
        /// 请求只携带目标和当前预览编号，不能替换交付内容。
        /// </summary>
        [Serializable]
        public sealed class Request
        {
            /// <summary>
            /// 预览时使用的 Master。
            /// </summary>
            [AgentActionRequired] public string masterGuid;

            /// <summary>
            /// 由已成功执行的 preview-materials 返回。
            /// </summary>
            [AgentActionRequired] public string previewId;
        }

        /// <summary>
        /// 核对文件所需的路径与摘要。未完成提交时不能仅凭文件存在判成功。
        /// </summary>
        private sealed class Receipt
        {
            /// <summary>
            /// 目标与预览的稳定标识。
            /// </summary>
            public Request request;

            /// <summary>
            /// ConfigMaster 与本次涉及的附件路径。
            /// </summary>
            public string[] files;

            /// <summary>
            /// 向用户列明的文件、目录和元数据范围。
            /// </summary>
            public string[] writeSet;

            /// <summary>
            /// 正式提交且比较通过后，按顺序记录内存状态、文件和元数据的摘要。
            /// </summary>
            public string[] savedHashes;
        }

        /// <summary>
        /// 只接受同一目标的会话标识。
        /// </summary>
        protected override bool TryValidateRequest(Request request, out string error)
        {
            error = Guid.TryParseExact(request?.masterGuid, "N", out _) && Guid.TryParseExact(request.previewId, "N", out _)
                ? null : "需要有效的 ConfigMaster GUID 和预览编号。";
            return error == null;
        }

        /// <summary>
        /// 确认范围包含实际安装文件及 Unity 可能创建的元数据。
        /// </summary>
        private static string[] WriteSet(Session preview)
        {
            var paths = new SortedSet<string>(StringComparer.Ordinal);
            if (preview.Plan.WritesMaster) paths.Add(preview.Plan.TargetPath);
            foreach (var item in preview.Plan.Files.Entries.Where(e => e.Changed || e.Preview != null))
            {
                if (item.Changed) paths.Add(item.Path);
                if (!File.Exists(item.Path + ".meta")) paths.Add(item.Path + ".meta");
                string parent = item.Path;
                while ((parent = parent.Substring(0, parent.LastIndexOf('/'))) != "Assets")
                {
                    if (!Directory.Exists(parent)) paths.Add(parent);
                    if (!File.Exists(parent + ".meta")) paths.Add(parent + ".meta");
                }
            }
            return paths.ToArray();
        }

        /// <summary>
        /// 冻结确认前的文件清单，不在计划或恢复材料中保存原始配置。
        /// </summary>
        public override Task<AgentActionHandlerPlan> PlanAsync(Request request, AgentActionExecutionContext context)
        {
            try
            {
                if (!TryValidateRequest(request, out string error)) return BlockedPlan(error);
                var preview = Session.Find(request.masterGuid, request.previewId);
                if (preview == null) return BlockedPlan("目标与预览不匹配、已过期或已使用，请重新预览。");
                if (!preview.Plan.HasChanges) return BlockedPlan("没有可写差异，无需导入。");
                var receipt = new Receipt
                {
                    request = request, writeSet = WriteSet(preview),
                    files = new[] { preview.Plan.TargetPath }.Concat(preview.Plan.Files.Entries.Select(e => e.Path))
                        .Distinct(StringComparer.Ordinal).ToArray()
                };
                return Task.FromResult(new AgentActionHandlerPlan
                {
                    Status = "ready", Summary = $"确认将 {preview.Plan.Differences.Count} 项差异导入 {preview.Plan.TargetPath} 及所列附件。",
                    WriteSet = receipt.writeSet, DataJson = ConfigPreviewMaterialsAction.SummaryJson(preview),
                    State = receipt, RecoveryPayloadJson = JsonConvert.SerializeObject(receipt)
                });
            }
            catch (Exception) { return BlockedPlan("配置、草稿、规则或附件已变化，请重新预览。"); }
        }

        /// <summary>
        /// 在写入前作废预览。已开始写入而无法核实结果时，保留部分完成状态。
        /// </summary>
        public override Task<AgentActionResult> ExecuteAsync(object state, AgentActionExecutionContext context)
        {
            if (!(state is Receipt receipt)) return Result("blocked", "导入计划无效。");
            bool started = false;
            try
            {
                context.CancellationToken.ThrowIfCancellationRequested();
                using var preview = Session.Find(receipt.request.masterGuid, receipt.request.previewId);
                if (preview == null) return Result("blocked", "预览已过期、替换或使用，请重新预览。");
                if (!receipt.writeSet.SequenceEqual(WriteSet(preview))) return Result("blocked", "写入范围已变化，请重新预览。");
                preview.Take();
                var master = preview.Plan.Master;
                started = true;
                preview.Plan.Confirm(master);
                using var check = preview.Plan.RecompareSaved();
                if (check.HasChanges) return Result("partial", "配置已保存，重新比较后仍有差异，请核对。", receipt);
                receipt.savedHashes = Hashes(master, receipt.files);
                return Result("success", "已保存并读回核对，当前发布没有剩余差异。未导出运行配置。", receipt, check.Notices.Count > 0);
            }
            catch (OperationCanceledException) when (!started) { throw; }
            catch (Exception)
            {
                return started ? Result("partial", "未能完整核验写入结果，请只读复核，切勿重放。", receipt) :
                    Result("blocked", "绑定、配置、规则或附件已变化，请重新预览。");
            }
        }

        /// <summary>
        /// 仅验证既有收据。不会重新提交、联网或尝试恢复原预览。
        /// </summary>
        public override Task<AgentActionResult> VerifyAsync(string receiptJson, AgentActionExecutionContext context)
        {
            try
            {
                var receipt = JsonConvert.DeserializeObject<Receipt>(receiptJson);
                if (receipt?.savedHashes == null || !TryValidateRequest(receipt.request, out _) || receipt.files == null ||
                    receipt.files.Length == 0 || receipt.savedHashes.Length != 1 + 2 * receipt.files.Length)
                    return Result("partial", "缺少已保存的核验结果，请核对当前配置，禁止重放。");
                if (ConfigPatchPanelsAction.TryLoad(receipt.request.masterGuid, true, out var master, out var path, out _) &&
                    receipt.files[0] == path && receipt.savedHashes.SequenceEqual(Hashes(master, receipt.files)))
                    return Result("success", "已核对原发布的目标配置、附件和元数据。", receipt);
            }
            catch (Exception) { /* 收据或磁盘状态无效时只报告无法核对。 */ }
            return Result("partial", "收据或保存结果已变化，请重新预览核对。");
        }

        /// <summary>
        /// 只核对工程 Assets 内的物料产物，完整检查文件与 Unity 身份。
        /// </summary>
        private static string[] Hashes(ConfigMasterSO master, string[] files)
        {
            var hashes = new List<string> { Panels.StateHash(master) };
            foreach (string file in files)
            {
                if (!file.StartsWith("Assets/", StringComparison.Ordinal) || file.Split('/').Any(part => part == ".." || part == ".") || file.Contains('\\'))
                    throw new InvalidDataException();
                foreach (string path in new[] { file, file + ".meta" })
                {
                    if (!GenerateActionCommon.TryResolveProjectPath(path, "物料", out string absolute, out _) || !File.Exists(absolute))
                        throw new InvalidDataException();
                    hashes.Add(GenerateActionCommon.ComputeFileHash(absolute, CancellationToken.None));
                }
            }
            return hashes.ToArray();
        }

        /// <summary>
        /// 仅返回领域允许展示的阻断原因。
        /// </summary>
        private static Task<AgentActionHandlerPlan> BlockedPlan(string reason) =>
            Task.FromResult(new AgentActionHandlerPlan { Status = "blocked", Summary = reason });

        /// <summary>
        /// 恢复载荷独立于对外摘要，避免输出原始配置和摘要列表。
        /// </summary>
        private static Task<AgentActionResult> Result(string status, string message, Receipt receipt = null, bool hasNotices = false)
        {
            var result = AgentActionResult.Create(null, status, message);
            if (hasNotices) result.Warnings.Add("保存后有提示，请在 Config 窗口核对。");
            if (receipt != null)
            {
                result.ReceiptJson = JsonConvert.SerializeObject(receipt);
                result.DataJson = JsonConvert.SerializeObject(new { receipt.request.masterGuid, receipt.request.previewId, receipt.files });
            }
            if (status == "success")
            {
                result.EvidenceKinds = AgentActionEvidence.Static | AgentActionEvidence.Artifact;
                result.Evidence.Add("同一份物料读回无差异，已核对 Master、附件和对应的 .meta。");
            }
            return Task.FromResult(result);
        }
    }
}
