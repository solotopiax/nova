/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  StudioReadGuideAction.cs
 * author:    taoye
 * created:   2026/12/22
 * descrip:   按当前项目已启用的游戏制作职责只读查阅工作流
 ***************************************************************/

using System;
using System.Linq;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;
using PlugPals = NovaFramework.Editor.EditorUtil.PlugPals;

namespace NovaFramework.Editor
{
    [AgentAction("nova.project.studio.read-guide", "查阅游戏制作工作流", "studio", AgentActionOperationType.Inspect,
        Description = "skill 填当前已启用的游戏制作技能标识。省略 workflow 查本职责清单，指定工作流标识或别名查正文。仅执行时返回内容。",
        Effects = AgentActionEffect.WorkspaceRead | AgentActionEffect.UnityRead,
        RequiredEvidence = AgentActionEvidence.Static, Idempotency = AgentActionIdempotency.ReadOnly,
        RequiresEditMode = true, Locks = new[] { "unity-editor", "unity-package-manager" })]
    internal sealed class StudioReadGuideAction : AgentActionHandler<StudioReadGuideAction.Request>
    {
        private const string c_EntryUnavailable = "当前未核实该制作入口可用。请检查 PlugPals 的职责选择、个人停用项和同名冲突，刷新会话后重新规划。";

        /// <summary>只接受职责和工作流标识。显式空值不能把一次正文查询降级为清单查询。</summary>
        [Serializable]
        public sealed class Request
        {
            [AgentActionRequired] public string skill;
            [JsonProperty(Required = Required.DisallowNull)] public string workflow;
        }

        /// <summary>只允许短标识，不做大小写、空格、路径或转义归一化；实际归属由 PlugPals 核验。</summary>
        protected override bool TryValidateRequest(Request request, out string error)
        {
            bool valid = request?.skill != null && request.skill.Length <= 96 &&
                Regex.IsMatch(request.skill, @"\Anova-project-game-[a-z]+(?:-[a-z]+)*\z") &&
                (request.workflow == null || request.workflow.Length <= 80 &&
                    Regex.IsMatch(request.workflow, @"\A[a-z0-9]+(?:-[a-z0-9]+)*\z"));
            error = valid ? null : "请填写游戏制作技能标识和可选工作流标识，不接受路径或空值。";
            return valid;
        }

        /// <summary>只由当前安装版本选择框架固定的摘要，再核对登记、项目选择和实际可用入口。</summary>
        private static PlugPals.StudioPreview CurrentPreview()
        {
            string version = PlugPals.CurrentStudioInstallation().Version;
            if (version == "0.0.0-preview.1")
                throw new InvalidOperationException("此版本未声明公开查询操作。");
            return PlugPals.PreviewCurrentStudio(PlugPals.StudioPin(version));
        }

        /// <summary>冻结已核验的包与入口身份。计划和恢复记录均不携带正文或本机路径。</summary>
        public override Task<AgentActionHandlerPlan> PlanAsync(Request request, AgentActionExecutionContext context)
        {
            context.CancellationToken.ThrowIfCancellationRequested();
            if (!TryValidateRequest(request, out string error))
                return Task.FromResult(new AgentActionHandlerPlan { Status = "blocked", Summary = error });
            try
            {
                if (context.HookCheck?.HasStudioEntry(request.skill) != true)
                    return Task.FromResult(new AgentActionHandlerPlan { Status = "blocked", Summary = c_EntryUnavailable });
                return Task.FromResult(new Lookup(CurrentPreview(), request).Plan(context.HookCheck));
            }
            catch (OperationCanceledException) { throw; }
            catch
            {
                return Task.FromResult(new AgentActionHandlerPlan
                {
                    Status = "blocked", Summary = "无法核实当前游戏制作包或入口，请在 PlugPals 检查安装版本与职责启用状态。",
                });
            }
        }

        /// <summary>使用计划中的标识，交给 PlugPals 在读取前后重新核验来源、版本与入口。失败不返回旧内容。</summary>
        public override Task<AgentActionResult> ExecuteAsync(object state, AgentActionExecutionContext context)
        {
            context.CancellationToken.ThrowIfCancellationRequested();
            if (!(state is Lookup lookup))
                return Task.FromResult(AgentActionResult.Create(null, "blocked", "游戏制作查询计划无效，请重新规划。"));
            // 只用执行阶段刚取得的证据，不能复用计划时的个人设置或把核验回执当作读取许可。
            if (context.HookCheck?.AllowsStudio(lookup.Skill, lookup.Preview) != true)
                return Task.FromResult(AgentActionResult.Create(null, "blocked", c_EntryUnavailable));
            try
            {
                string content = lookup.Workflow == null
                    ? PlugPals.ReadStudioMenu(lookup.Preview, lookup.Skill)
                    : PlugPals.ReadStudioGuide(lookup.Preview, lookup.Skill, lookup.Workflow);
                context.CancellationToken.ThrowIfCancellationRequested();
                return Task.FromResult(lookup.Result(content));
            }
            catch (OperationCanceledException) { throw; }
            catch
            {
                return Task.FromResult(AgentActionResult.Create(null, "blocked",
                    "入口或版本已变化，或工作流不属于此职责。请重新检查入口并查阅本职责清单。"));
            }
        }

        /// <summary>只验证本次查询绑定的来源和入口是否仍然有效。恢复时不重取或回放资料。</summary>
        public override Task<AgentActionResult> VerifyAsync(string receiptJson, AgentActionExecutionContext context)
        {
            context.CancellationToken.ThrowIfCancellationRequested();
            try
            {
                var receipt = JObject.Parse(receiptJson, new JsonLoadSettings
                {
                    DuplicatePropertyNameHandling = DuplicatePropertyNameHandling.Error,
                });
                if (receipt["binding"]?.Type == JTokenType.String)
                {
                    string binding = (string)receipt["binding"];
                    receipt.Remove("binding");
                    if (TryParseRequest(receipt.ToString(Formatting.None), out object request, out _))
                        return Task.FromResult(new Lookup(CurrentPreview(), (Request)request).Verify(binding));
                }
            }
            catch (OperationCanceledException) { throw; }
            catch { /* 不向调用方转发安装目录、项目选择或解析错误原文。 */ }
            return Task.FromResult(AgentActionResult.Create(null, "blocked", "无法核实查询回执与当前入口，请重新规划。"));
        }

        /// <summary>冻结不可变标识和预览，不保存调用方可再次修改的请求，也不缓存返回的内容。</summary>
        internal sealed class Lookup
        {
            internal readonly PlugPals.StudioPreview Preview;
            internal readonly string Skill;
            internal readonly string Workflow;

            /// <summary>预览必须明确列出本职责，缺失时禁止改查其他入口。</summary>
            internal Lookup(PlugPals.StudioPreview preview, Request request)
            {
                if (!preview.Skills.Contains(request.skill, StringComparer.Ordinal))
                    throw new InvalidOperationException("此职责没有可用的制作入口。");
                Preview = preview;
                Skill = request.skill;
                Workflow = request.workflow;
            }

            /// <summary>仅保留可公开的查询条件，清单请求省略工作流。</summary>
            private JObject Parameters()
            {
                var data = new JObject { ["skill"] = Skill };
                if (Workflow != null) data["workflow"] = Workflow;
                return data;
            }

            /// <summary>计划和执行共享同一组可见元数据，避免暴露选择文件和安装目录。</summary>
            private JObject Metadata()
            {
                var data = Parameters();
                data["kind"] = Workflow == null ? "menu" : "guide";
                data["version"] = Preview.Version;
                data["revision"] = Preview.Revision;
                return data;
            }

            /// <summary>回执摘要绑定查询和来源，仅用于检测变化。读取权限始终由实时入口核验决定。</summary>
            private string Binding() => GenerateActionCommon.ComputeTextHash(JsonConvert.SerializeObject(new
            {
                Skill, Workflow, Preview.Project, Preview.Root, Preview.Registry, Preview.Version,
                Preview.Selection, Preview.Revision, Preview.Digest, Preview.Generation,
            }));

            /// <summary>本次发现与预览一致才能计划。不保存个人开关、发现结果或制作资料。</summary>
            internal AgentActionHandlerPlan Plan(EditorUtil.NovaIssues.TaskHookCheck check)
            {
                if (check?.AllowsStudio(Skill, Preview) != true)
                    return new AgentActionHandlerPlan { Status = "blocked", Summary = c_EntryUnavailable };
                return new AgentActionHandlerPlan
                {
                    Status = "ready", Summary = "已核实当前游戏制作入口，执行时重新核对并读取本职责资料。",
                    State = this, DataJson = Metadata().ToString(Formatting.None),
                    Evidence = new[] { "已核对安装来源、版本摘要、项目职责和本机发现的入口。" },
                };
            }

            /// <summary>只在执行结果中附带资料。可持久化回执只含查询标识和来源摘要。</summary>
            internal AgentActionResult Result(string content)
            {
                if (string.IsNullOrWhiteSpace(content))
                    return AgentActionResult.Create(null, "blocked", "没有可核实的游戏制作资料。");
                var data = Metadata();
                data["content"] = content;
                var receipt = Parameters();
                receipt["binding"] = Binding();
                var result = AgentActionResult.Create(null, "success", "已只读查阅当前职责的游戏制作资料。");
                result.DataJson = data.ToString(Formatting.None);
                result.ReceiptJson = receipt.ToString(Formatting.None);
                result.EvidenceKinds = AgentActionEvidence.Static;
                result.Evidence.Add("读取前后均已核对当前入口和包身份。");
                return result;
            }

            /// <summary>比对重新核验的身份与回执摘要。成功也不返回资料，重新查阅必须从新计划开始。</summary>
            internal AgentActionResult Verify(string binding)
            {
                if (Binding() != binding)
                    return AgentActionResult.Create(null, "blocked", "回执与当前游戏制作入口不一致，请重新规划。");
                var result = AgentActionResult.Create(null, "success", "回执对应的包与项目登记仍相符。未核对当前个人启用状态，未重放资料。");
                result.EvidenceKinds = AgentActionEvidence.Static;
                result.Evidence.Add("当前项目、包来源、版本摘要、选择与入口修订均与回执一致。");
                return result;
            }
        }
    }
}
