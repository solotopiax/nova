/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  ConfigPreviewMaterialsAction.cs
 * author:    Nova
 * created:   2026/12/17
 * descrip:   读取已发布的双服物料，向项目组返回脱敏预览
 ***************************************************************/

using System;
using System.Linq;
using System.Threading.Tasks;
using Newtonsoft.Json;
using UnityEditor;
using Session = NovaFramework.Editor.EditorUtil.Config.MaterialPreviewSession;
using Service = NovaFramework.Editor.EditorUtil.Config.MaterialService;
using Settings = NovaFramework.Editor.EditorUtil.Config.MaterialServiceSettings;
using Panels = NovaFramework.Editor.EditorUtil.Config.PanelEditing;

namespace NovaFramework.Editor
{
    /// <summary>
    /// 由 Unity 使用项目已有绑定。只有确认执行才访问物料服务。
    /// </summary>
    [AgentAction("nova.project.config.preview-materials", "预览线上运营物料", "config", AgentActionOperationType.Inspect,
        Description = "先检查当前 ConfigMaster 的本地令牌绑定。缺失时引导至 Nova Admin 项目配置，已绑定时经确认获取双服物料并预览。",
        Effects = AgentActionEffect.UnityRead | AgentActionEffect.WorkspaceRead | AgentActionEffect.ExternalRead | AgentActionEffect.Credential,
        RequiredEvidence = AgentActionEvidence.Static | AgentActionEvidence.External, Idempotency = AgentActionIdempotency.ReadOnly,
        RequiresConfirmation = true, RequiresEditMode = true, Locks = new[] { "unity-editor", "configmaster-assets" })]
    internal sealed class ConfigPreviewMaterialsAction : AgentActionHandler<ConfigPreviewMaterialsAction.Request>
    {
        /// <summary>
        /// 凭据和服务地址只由当前项目提供。
        /// </summary>
        [Serializable]
        public sealed class Request
        {
            /// <summary>
            /// 已保存的 ConfigMaster 资产 GUID。
            /// </summary>
            [AgentActionRequired] public string masterGuid;
        }

        /// <summary>
        /// 冻结读取目标，等待异步响应期间不能切换到另一份配置。
        /// </summary>
        private sealed class Target
        {
            /// <summary>
            /// 本次读取的目标身份、路径和配置摘要。
            /// </summary>
            internal string Guid, Path, Hash;

            /// <summary>
            /// 仅保留在内存中，用于防止确认后把请求发给已更换的项目绑定。
            /// </summary>
            internal string Binding;
        }

        /// <summary>
        /// 仅接受 Unity 资产 GUID，拒绝任意路径和凭据。
        /// </summary>
        protected override bool TryValidateRequest(Request request, out string error)
        {
            error = Guid.TryParseExact(request?.masterGuid, "N", out _) ? null : "需要有效的 ConfigMaster GUID。";
            return error == null;
        }

        /// <summary>
        /// 先由编辑器核对本地绑定，缺少令牌时不创建可执行计划。
        /// </summary>
        public override Task<AgentActionHandlerPlan> PlanAsync(Request request, AgentActionExecutionContext context)
            => Task.FromResult(Prepare(request, Settings.Load()));

        /// <summary>
        /// 同步前只读检查当前 Master 和服务的绑定，不联网、不保存令牌或明文摘要。
        /// </summary>
        internal AgentActionHandlerPlan Prepare(Request request, Settings settings)
        {
            if (!TryValidateRequest(request, out string error) ||
                !ConfigPatchPanelsAction.TryLoad(request.masterGuid, true, out var master, out var path, out error))
                return new AgentActionHandlerPlan { Status = "blocked", Summary = error };
            var issue = CheckBinding(settings, master, out string token);
            if (issue != null)
                return new AgentActionHandlerPlan { Status = "blocked", Summary = issue.Message, DataJson = issue.DataJson };
            return new AgentActionHandlerPlan
            {
                Status = "ready",
                Summary = $"使用 {path} 已绑定的只读令牌获取最新双服物料并预览。不会保存配置或附件。",
                State = new Target { Guid = request.masterGuid, Path = path, Hash = Panels.StateHash(master),
                    Binding = Session.Binding(settings, token) },
                DataJson = JsonConvert.SerializeObject(new { request.masterGuid, assetPath = path, bindingStatus = "bound" })
            };
        }

        /// <summary>
        /// 计划与执行均按实际资产和服务读取，区分未绑定、已暂停和损坏的本地配置。
        /// </summary>
        private static AgentActionResult CheckBinding(Settings settings, ConfigMasterSO master, out string token)
        {
            token = null;
            if (settings.Origin == null) return Blocked("当前版本未配置物料服务。");
            try
            {
                var saved = settings.TokensFor(master).Read();
                if (string.IsNullOrEmpty(saved.Token)) return Guide("missing", "当前 ConfigMaster 尚未填写项目读取令牌。");
                if (saved.AutoFetchPaused) return Guide("paused", "已保存的令牌上次未通过验证，已暂停自动获取。");
                token = saved.Token;
                return null;
            }
            catch (Exception)
            {
                return Blocked("无法读取当前项目的令牌配置，请在 Config 窗口检查本地配置和目录权限。");
            }
        }

        /// <summary>
        /// 只反馈绑定状态和操作路径。随包技能提供完整后台链接，避免 MCP 清理 URL 片段后丢失页面路由。
        /// </summary>
        private static AgentActionResult Guide(string status, string message)
        {
            var result = Blocked(message + "请在 Nova Admin 选择对应项目，进入「项目管理 → 项目配置」复制「客户端令牌」。" +
                "在 Unity 的 Nova → Open Config → 从运营物料导入 中粘贴到「项目读取令牌」，点击「获取最新物料」。请勿发到聊天中。");
            result.DataJson = JsonConvert.SerializeObject(new { bindingStatus = status });
            return result;
        }

        /// <summary>
        /// 所有线上请求都使用编辑器内置服务。
        /// </summary>
        public override Task<AgentActionResult> ExecuteAsync(object state, AgentActionExecutionContext context)
        {
            return FetchAsync(state, context, Settings.Load());
        }

        /// <summary>
        /// 核对项目身份及本地规则。连接参数仅在编辑器内部传递，便于使用回环服务验证。
        /// </summary>
        internal static async Task<AgentActionResult> FetchAsync(object state, AgentActionExecutionContext context, Settings settings)
        {
            if (!(state is Target target)) return Blocked("预览计划已失效。");
            string failure = "请在 Config 窗口检查项目读取令牌的绑定。";
            try
            {
                if (!ConfigPatchPanelsAction.TryLoad(target.Guid, true, out var master, out var path, out var error))
                    return Blocked(error);
                if (path != target.Path || Panels.StateHash(master) != target.Hash) return Blocked("配置已变化，请重新预览。");
                Session.Discard(target.Guid);
                var issue = CheckBinding(settings, master, out string token);
                if (issue != null) return issue;
                string binding = Session.Binding(settings, token);
                if (binding != target.Binding) return Blocked("项目令牌绑定已变化，请重新发起预览。");
                failure = "读取物料失败，请检查服务连接和后台是否已发布双服配置。";
                var source = await Service.LatestAsync(settings.Origin, token, context.CancellationToken, settings.CertificateSha256);
                context.CancellationToken.ThrowIfCancellationRequested();
                if (master == null || AssetDatabase.GetAssetPath(master) != path ||
                    AssetDatabase.AssetPathToGUID(path) != target.Guid || Panels.StateHash(master) != target.Hash)
                    return Blocked("获取期间配置发生变化，请重新预览。");
                failure = "物料比较失败，请核对移动端包标识、交付范围、已安装模块及本地配置。";
                var preview = Session.Create(master, settings, source, binding);
                return Report(preview);
            }
            catch (Service.TokenRejectedException) { return Guide("rejected", "物料服务未接受当前项目的令牌。"); }
            catch (OperationCanceledException) when (context.CancellationToken.IsCancellationRequested) { throw; }
            catch (OperationCanceledException) { return Blocked("读取物料超时，请检查网络。"); }
            catch (Exception) { return Blocked(failure); }
        }

        /// <summary>
        /// 仅查原会话，不重新访问服务。重载或过期后须重新发起预览。
        /// </summary>
        public override Task<AgentActionResult> VerifyAsync(string receiptJson, AgentActionExecutionContext context)
        {
            try
            {
                var receipt = JsonConvert.DeserializeObject<ConfigImportMaterialsAction.Request>(receiptJson);
                var preview = Session.Find(receipt.masterGuid, receipt.previewId);
                if (preview != null) return Task.FromResult(Report(preview));
            }
            catch (Exception) { /* 收据解析和复核失败统一脱敏。 */ }
            return Task.FromResult(Blocked("预览已失效或已使用，请重新获取物料。"));
        }

        /// <summary>
        /// 仅允许 SDK 和广告渠道的开关方向出现在结果中。
        /// </summary>
        private static bool? SwitchState(EditorUtil.Config.MaterialImportRow row)
        {
            if (row.Field == "SDK 接入状态" || row.Field == "MAX 渠道启用" || row.Field == "AdMob 渠道启用")
            {
                if (row.After == "已启用") return true;
                if (row.After == "已停用" || row.After == "已关闭") return false;
            }
            return null;
        }

        /// <summary>
        /// 保留范围和开关方向，排除字段原值、新值、附件正文和服务返回的自由文本。
        /// </summary>
        internal static string SummaryJson(Session preview)
        {
            var plan = preview.Plan;
            return JsonConvert.SerializeObject(new
            {
                masterGuid = preview.MasterGuid, previewId = preview.PreviewId, assetPath = plan.TargetPath,
                publishedAt = preview.PublishedAt, hasChanges = plan.HasChanges, changeCount = plan.Differences.Count,
                environments = plan.Coverage.Select(c => new
                {
                    mode = c.Mode.ToString(), included = c.Included, skipped = c.Skipped, pending = c.Pending, blocked = c.Blocked
                }),
                modules = plan.Modules.Select(m => new
                {
                    module = m.Name, added = m.AddedCount, modified = m.ModifiedCount, removed = m.RemovedCount,
                    currentDimensions = m.CurrentDimensions, proposedDimensions = m.ProposedDimensions,
                    changes = m.Changes.GroupBy(row => new
                    {
                        field = row.Field.StartsWith("商品 ", StringComparison.Ordinal) ? "商品字段" : row.Field,
                        scope = string.Join("、", row.Scopes), previousScope = row.PreviousScope, change = row.Change.ToString(),
                        enabled = SwitchState(row)
                    }).Select(g => new { g.Key.field, g.Key.scope, g.Key.previousScope, g.Key.change, g.Key.enabled, count = g.Count() })
                }),
                files = plan.Files.Entries.Where(e => e.Changed || e.Preview != null).Select(e => e.Path)
            });
        }

        /// <summary>
        /// 仅记录会话定位信息，避免原始回包写入恢复文件。
        /// </summary>
        private static AgentActionResult Report(Session preview)
        {
            var result = AgentActionResult.Create(null, "success", preview.Plan.HasChanges
                ? "预览完成，请核对双服差异及附件后确认导入。" : "本次没有可写差异，无需导入。");
            result.DataJson = SummaryJson(preview);
            result.ReceiptJson = JsonConvert.SerializeObject(new { masterGuid = preview.MasterGuid, previewId = preview.PreviewId });
            result.EvidenceKinds = AgentActionEvidence.Static | AgentActionEvidence.External;
            result.Evidence.Add("已核对最新发布、项目身份、双服范围及本地规则。预览在同一编辑器中最多保留 5 分钟。");
            return result;
        }

        /// <summary>
        /// 输出可安全转交的诊断，不透传异常正文。
        /// </summary>
        private static AgentActionResult Blocked(string reason) => AgentActionResult.Create(null, "blocked", reason);
    }
}
