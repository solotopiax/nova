/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  EditorUtil.NovaIssues.Implementation.cs
 * author:    taoye
 * created:   2026/11/24
 * descrip:   记录消费工程已保存的实施状态及实际执行结果。
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Threading;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;
using NovaFramework.Runtime;
using SqlCipher4Unity3D;
using UnityEditor;
using UnityEditor.Build.Reporting;
using UnityEditor.Compilation;
using UnityEngine;
using PackageInfo = UnityEditor.PackageManager.PackageInfo;

namespace NovaFramework.Editor
{
    public static partial class EditorUtil
    {
        internal static partial class NovaIssues
        {
            private const string c_WorkspaceImplementation = "implementation_workspace";
            private const string c_UnityMcpPackage = "com.coplaydev.unity-mcp";
            private const string c_UnityMcpObservation = "unity_mcp_observation";
            private const double c_UnityMcpHeartbeatSeconds = 300;
            private const string c_StartupTrace = "Nova.Issues.EditorStartupTrace";
            private const string c_StartupReady = "Nova.Issues.EditorStartupReady";
            private const string c_StartupProblem = "Nova.Issues.EditorStartupProblem";
            // 待复验的问题和受影响程序集与当前工作区的账本一起跨域重载保存。
            private const string c_CompilationFollowup = "pending_editor_compilation_followup";
            // 旧队列可能带有无法确定程序集的补采记录，不能让它永久阻断新回调的复验。
            private const string c_LiveCompilationFollowup = "pending_live_compilation_followup";
            private const string c_SeenCompilerObservation = "seen_editor_compiler_observation.";
            private static readonly HashSet<string> s_CompiledAssemblies = new(StringComparer.Ordinal);
            private static object s_CompilationContext;
            private static long s_CompilationStartedMillis;
            private static bool s_CompilationHadErrors;
            private const string c_LastLoadedFramework = "last_registry_framework";
            private static readonly DateTime s_EditorStartedUtc = DateTime.UtcNow.AddSeconds(-EditorApplication.timeSinceStartup);
            private static DateTime s_LastBuildReportWrite;
            private static double s_NextBuildReportCheck;
            private static string s_LastUnityMcpState;
            private static string s_LastUnityMcpVersion;
            private static double s_NextUnityMcpHeartbeat;

            // 来源随本次调用传递，不能把整个 Editor 标成当前正在运行的某个任务。
            private static readonly AsyncLocal<UsageOrigin> s_UsageOrigin = new();

            /// <summary>一次工具执行的发起方及可选父 Action 摘要，可在延迟回调中恢复。</summary>
            internal sealed class UsageOrigin
            {
                internal static readonly UsageOrigin Unknown = new("unknown", null);
                internal static readonly UsageOrigin Editor = new("editor", null);
                internal readonly string Driver;
                internal readonly string ParentAction;

                /// <summary>旧检查点缺少来源时保留未知，父操作只接受本机产生的摘要。</summary>
                internal UsageOrigin(string driver, string parentAction)
                {
                    Driver = driver is "editor" or "codex" ? driver : "unknown";
                    ParentAction = Guid.TryParseExact(parentAction, "N", out _) ? parentAction : null;
                }

                /// <summary>为当前调用恢复已捕获的发起方，退出作用域后恢复外层来源。</summary>
                internal UsageDriverScope Enter() => new(this);
            }

            /// <summary>限制来源的生效范围。独立调度的 Job 和 Pipify 步骤在自己的入口恢复来源。</summary>
            internal readonly struct UsageDriverScope : IDisposable
            {
                private readonly UsageOrigin m_Previous;

                /// <summary>保存外层来源，并给当前执行链设置来源。</summary>
                internal UsageDriverScope(UsageOrigin origin)
                {
                    m_Previous = s_UsageOrigin.Value;
                    s_UsageOrigin.Value = origin;
                }

                /// <summary>恢复调用之前的来源。</summary>
                public void Dispose() => s_UsageOrigin.Value = m_Previous;
            }

            /// <summary>获取当前执行链已确认的发起方，供跨帧调度捕获。</summary>
            internal static UsageOrigin CurrentUsageOrigin => s_UsageOrigin.Value ?? UsageOrigin.Unknown;

            /// <summary>绑定本次 Action 的发起方和执行摘要，供内层实际导出和构建沿用。</summary>
            internal static UsageDriverScope EnterUsageDriver(string driver, string actionId, string operationId) =>
                new UsageOrigin(driver, EventId("action", actionId, operationId)).Enter();

            private static string EditorStartupTrace()
            {
                string trace = SessionState.GetString(c_StartupTrace, string.Empty);
                if (trace.Length == 0)
                {
                    trace = Guid.NewGuid().ToString("N");
                    SessionState.SetString(c_StartupTrace, trace);
                }
                return trace;
            }

            /// <summary>同一 Editor 进程就绪一次，域重载仍保留原启动编号。</summary>
            private static void ObserveEditorStartup()
            {
                if (SessionState.GetBool(c_StartupReady, false))
                    return;
                SessionState.SetBool(c_StartupReady, true);
                ObserveWorkflow("startup", "editor-ready", "success", EditorStartupTrace());
            }

            /// <summary>启动就绪前收到的首个可归因编译错误。</summary>
            private static void ObserveEditorStartupProblem(string code)
            {
                if (SessionState.GetBool(c_StartupReady, false) || SessionState.GetBool(c_StartupProblem, false))
                    return;
                SessionState.SetBool(c_StartupProblem, true);
                ObserveWorkflow("startup", "editor-compilation", "failed", EditorStartupTrace(), reason: code);
            }

            /// <summary>只记录 Package Manager 实际替换 Framework 版本的前后通知，与已加载或编译结果分别保存。</summary>
            private static void ObserveFrameworkRegistration(UnityEditor.PackageManager.PackageRegistrationEventArgs changes, string operation)
            {
                var previous = changes?.changedFrom?.FirstOrDefault(package => package.name == c_Framework);
                var target = changes?.changedTo?.FirstOrDefault(package => package.name == c_Framework);
                if (previous == null || target == null ||
                    !Version.TryParse(previous.version, out var before) ||
                    !Version.TryParse(target.version, out var after) || after <= before || !BindFrameworkPackage())
                {
                    return;
                }

                Queue(new JObject
                {
                    ["event"] = "framework-registration",
                    ["workflow"] = new JObject
                    {
                        ["stage"] = "upgrade",
                        ["operation"] = operation,
                        ["outcome"] = "observed",
                        ["source"] = "editor",
                        ["framework"] = target.version,
                        ["previous_version"] = previous.version,
                        ["target_version"] = target.version
                    }
                });
            }

            /// <summary>从 Unity 的开始通知记录轮次令牌及起始时间，区分同一秒内连续发起的 Editor 编译。</summary>
            private static void OnDiagnosticCompilationStarted(object context)
            {
                s_CompilationContext = BuildPipeline.isBuildingPlayer ? null : context;
                s_CompilationStartedMillis = DateTimeOffset.UtcNow.ToUnixTimeMilliseconds();
                s_CompiledAssemblies.Clear();
                s_CompilationHadErrors = false;
                if (s_CompilationContext != null)
                {
                    BeginCompilerEvidenceRound();
                }
                else
                {
                    EndCompilerEvidenceRound();
                }
            }

            /// <summary>用实际回调的输出路径标记本轮编译过的程序集，项目自身的错误也会阻止成功回执。</summary>
            private static void ObserveCompilationAssembly(string assemblyPath, CompilerMessage[] messages)
            {
                if (s_CompilationContext == null || messages == null)
                {
                    return;
                }

                if (ReportAssembly(assemblyPath) is string name)
                {
                    s_CompiledAssemblies.Add(name);
                }
                s_CompilationHadErrors |= messages.Any(message => message.type == CompilerMessageType.Error);
            }

            /// <summary>仅匹配同一令牌的结束通知，保留实际编译范围供账本复验。</summary>
            private static void OnDiagnosticCompilationFinished(object context)
            {
                if (s_CompilationContext == null || !Equals(s_CompilationContext, context))
                {
                    return;
                }

                s_CompilationContext = null;
                EndCompilerEvidenceRound();
                if (s_CompiledAssemblies.Count == 0 || BuildPipeline.isBuildingPlayer || !BindFrameworkPackage())
                {
                    return;
                }

                Queue(new JObject
                {
                    ["event"] = "compiler-round",
                    ["started_ms"] = s_CompilationStartedMillis,
                    ["assemblies"] = new JArray(s_CompiledAssemblies.OrderBy(name => name, StringComparer.Ordinal)),
                    ["outcome"] = s_CompilationHadErrors || EditorUtility.scriptCompilationFailed ? "failed" : "success"
                });
            }

            /// <summary>将实际发生与复验编号关联。后续真实编译可以重新发生，重启后补读同一日志保持幂等。</summary>
            private static void RecordEditorDiagnostic(SQLiteConnection db, string workspace, JObject input, long stamp)
            {
                var issue = (JObject)input["issue"].DeepClone();
                string id = (string)input["id"];
                string reportId = EventId("editor-diagnostic", workspace, id);
                if (ReportText(issue, "area") != "editor-compilation")
                {
                    AppendReport(db, workspace, reportId, stamp, "issue", issue);
                    return;
                }

                string observation = ReportText(input, "observation_id") ?? id;
                string seenKey = c_SeenCompilerObservation + observation;
                if (id == observation && RawState(db, seenKey) != null)
                {
                    return;
                }

                var evidence = (JArray)issue["evidence"];
                if (evidence.OfType<JObject>().Any(entry => ReportText(entry, "source") == "unity.compilation.scan"))
                {
                    // 日志没有原编译轮次和目标程序集。保留补采记录与去重进度，不借用下一次编译证明恢复。
                    if (AppendReport(db, workspace, reportId, stamp, "issue", issue))
                        SaveState(db, seenKey, new JValue(true));
                    return;
                }

                bool live = evidence.OfType<JObject>().Any(entry =>
                    ReportText(entry, "source") is "unity.compilation.round" or "unity.compilation.callback");
                string stateKey = live ? c_LiveCompilationFollowup : c_CompilationFollowup;
                var pending = ReadState(db, stateKey) as JObject;
                string trace = ReportText(pending, "trace") ?? reportId;
                evidence.Add(new JObject
                {
                    ["source"] = "unity.compilation.followup",
                    ["detail"] = trace
                });
                if (!AppendReport(db, workspace, reportId, stamp, "issue", issue))
                {
                    return;
                }

                // 只在实际入队的同一事务内标记，发送重试及旧日志都不会覆盖现场取证。
                SaveState(db, seenKey, new JValue(true));
                var targets = pending?["targets"] as JObject ?? new JObject();
                JObject assemblyEvidence = evidence.OfType<JObject>()
                    .FirstOrDefault(entry => ReportText(entry, "source") == "unity.compiler.assembly");
                string assembly = ReportText(assemblyEvidence, "detail");
                targets[observation] = assembly ?? (string)targets[observation];
                long observedMillis = (long?)input["observed_ms"] ?? stamp * 1000 + 999;
                SaveState(db, stateKey, new JObject
                {
                    ["trace"] = trace,
                    ["targets"] = targets,
                    ["last_observed_ms"] = Math.Max(observedMillis, (long?)pending?["last_observed_ms"] ?? 0)
                });
            }

            /// <summary>继续处理升级前已经排队的复验。新回调单独核对，和旧日志互不影响。</summary>
            private static void RecordCompilationFollowup(SQLiteConnection db, string workspace, JObject input, long stamp)
            {
                VerifyCompilationTargets(db, workspace, input, stamp, c_CompilationFollowup);
                VerifyCompilationTargets(db, workspace, input, stamp, c_LiveCompilationFollowup);
            }

            /// <summary>同组问题只记录首次失败、覆盖不足和实际覆盖全部已知失败程序集的成功编译。</summary>
            private static void VerifyCompilationTargets(SQLiteConnection db, string workspace, JObject input, long stamp, string stateKey)
            {
                if (ReadState(db, stateKey) is not JObject pending)
                {
                    return;
                }

                string trace = (string)pending["trace"];
                string outcome = (string)input["outcome"];
                long lastObservation = (long?)pending["last_observed_ms"] ?? 0;
                if (stamp < lastObservation / 1000 ||
                    (outcome == "success" && ((long?)input["started_ms"] ?? 0) <= lastObservation))
                {
                    return;
                }

                // 域重载、补读旧日志或局部编译都可能缺少失败程序集；这时只能确认本轮局部通过。
                if (outcome == "success")
                {
                    var compiled = new HashSet<string>(input["assemblies"]?.Values<string>() ?? Enumerable.Empty<string>(),
                        StringComparer.Ordinal);
                    var targets = pending["targets"] as JObject;
                    bool covered = targets != null && targets.HasValues &&
                        targets.Properties().All(target => compiled.Contains((string)target.Value));
                    if (!covered)
                    {
                        outcome = "partial";
                    }
                }

                var result = new JObject
                {
                    ["source"] = "editor",
                    ["stage"] = "verify",
                    ["operation"] = "editor-compilation",
                    ["framework"] = input["framework"].DeepClone(),
                    ["trace"] = trace,
                    ["outcome"] = outcome
                };
                if (outcome == "partial")
                {
                    result["reason"] = "assembly-coverage-incomplete";
                }
                AppendReport(db, workspace, EventId("compiler-followup", trace, outcome), stamp, "workflow", result);
                if (outcome == "success")
                {
                    db.Execute("DELETE FROM state WHERE key=?", stateKey);
                }
            }

            /// <summary>记录已加载的版本变更，或同一升级目标最早看到的编译故障。</summary>
            private static void RecordFrameworkUpgrade(SQLiteConnection db, JObject input, string workspace, long stamp,
                string loaded, string compilerError = null)
            {
                if ((bool?)input["framework_registry"] != true)
                    return;
                string registered = ReportText(input, "framework");
                if (!Version.TryParse(registered, out Version target) || (loaded != registered && compilerError == null))
                    return;
                string previous = (string)ReadState(db, c_LastLoadedFramework);
                if (previous == null && ReadState(db, "editor") is JObject snapshot && snapshot["packages"] is JArray packages)
                {
                    string lastLoaded = ReportText(snapshot, "editor_framework");
                    if (packages.OfType<JObject>().Any(package => ReportText(package, "id") == c_Framework &&
                            ReportText(package, "version") == lastLoaded && ReportText(package, "source") == "registry"))
                        previous = lastLoaded;
                }

                if (Version.TryParse(previous, out Version previousVersion) && target > previousVersion)
                {
                    string trace = EventId("framework-upgrade", workspace, previous, registered);
                    bool succeeded = compilerError == null;
                    var data = new JObject
                    {
                        ["stage"] = "upgrade", ["operation"] = succeeded ? "framework-loaded" : "framework-compilation",
                        ["framework"] = registered, ["source"] = "editor", ["trace"] = trace,
                        ["outcome"] = succeeded ? "success" : "failed",
                        ["previous_version"] = previous, ["target_version"] = registered
                    };
                    if (!succeeded)
                        data["reason"] = compilerError;
                    AppendReport(db, workspace, EventId(trace, succeeded ? "loaded" : "compilation"), stamp, "workflow", data);
                }
                if (loaded == registered && previous != loaded)
                    SaveState(db, c_LastLoadedFramework, new JValue(loaded));
            }

            /// <summary>桥接变化时立即记录。只有连接或监听中的桥接需要定期保活。</summary>
            private static void ObserveUnityMcpConnection(PackageInfo[] packages, double editorTime)
            {
                try
                {
                    var package = packages?.FirstOrDefault(item => item?.name == c_UnityMcpPackage
                        && (item.errors == null || item.errors.Length == 0));
                    if (package == null)
                    {
                        s_LastUnityMcpState = null;
                        return;
                    }
                    string status = ReadUnityMcpTransport();
                    string version = ReadVersion(package.version);
                    if (status == s_LastUnityMcpState && version == s_LastUnityMcpVersion &&
                        (!IsActiveConnection(status) || editorTime < s_NextUnityMcpHeartbeat))
                        return;
                    var data = ImplementationData("unity-mcp-connection", null, null, null);
                    data["state"] = status;
                    data["provider_version"] = version;
                    Queue(new JObject { ["event"] = "implementation", ["implementation"] = data });
                    s_LastUnityMcpState = status;
                    s_LastUnityMcpVersion = version;
                    s_NextUnityMcpHeartbeat = editorTime + c_UnityMcpHeartbeatSeconds;
                }
                catch (Exception) { /* 状态观察不影响 Editor 或 MCP 的连接。 */ }
            }

            private static bool IsActiveConnection(string status) => status is "connected" or "listening";

            /// <summary>在记录事件的同一事务内区分状态变化与保活。域重载不会把相同状态误当作首次连接。</summary>
            private static void RecordUnityMcpConnection(SqlCipher4Unity3D.SQLiteConnection db, JObject data,
                string workspace, string id, long stamp)
            {
                string status = (string)data["state"];
                string signature = EventId(workspace, status, (string)data["provider_version"],
                    (string)data["framework"], (string)data["unity"]);
                var previous = ReadState(db, c_UnityMcpObservation) as JObject;
                bool changed = (string)previous?["hash"] != signature;
                long last = (long?)previous?["at"] ?? 0;
                if (!changed && (!IsActiveConnection(status) || (stamp >= last && stamp - last < c_UnityMcpHeartbeatSeconds)))
                    return;

                // 连接和断开保留独立证据。已确认的在线状态仅把本次实际观察时间附在下一次心跳中。
                var observation = new JObject { ["hash"] = signature, ["at"] = stamp };
                string previousId = ReportText(previous, "report_id");
                if (!changed && (bool?)ReadState(db, c_SnapshotActivityKey) == true &&
                    Guid.TryParseExact(previousId, "N", out _))
                {
                    observation["report_id"] = previousId;
                    observation["keepalive"] = new JObject { ["report_id"] = previousId, ["observed_at"] = stamp };
                }
                else if (changed && SupportsUnifiedSnapshots(db))
                {
                    QueueSnapshotFact(db, workspace, id, stamp, data);
                    observation["report_id"] = EventId("snapshot-fact", workspace, id);
                }
                else
                {
                    RecordImplementation(db, data, workspace, id, stamp);
                    observation["report_id"] = EventId("implementation", workspace, id);
                }
                SaveState(db, c_UnityMcpObservation, observation);
            }

            /// <summary>直接读取本次桥接状态，Provider 不可用时返回未知。</summary>
            private static string ReadUnityMcpTransport()
            {
                try { return NovaFramework.Mcp.Editor.NovaToolchainBinding.ReadEditorTransport(c_UnityMcpPackage).ToString().ToLowerInvariant(); }
                catch (Exception) { return "unknown"; }
            }

            /// <summary>采集三工具的持久绑定、实际载入的 Framework 版本及 SDK 清单。</summary>
            private static JObject CaptureImplementationWorkspace(PackageInfo[] packages, ConfigMasterSO master)
            {
                var data = ImplementationData("workspace", EditorUserBuildSettings.activeBuildTarget.ToString(),
                    master?.CurrentChannel.ToString(), master?.CurrentDevelopMode.ToString());
                bool hasBatch = Config.WorkspaceActive.TryGetPersistedPipifySettings(out var settings, out _, out _, out _) &&
                                settings.Batches?.Any(batch => batch?.Items?.Count > 0) == true;
                data["tools"] = new JObject
                {
                    ["config"] = master != null ? "configured" : "pending",
                    ["pipify"] = hasBatch ? "configured" : "pending",
                    ["plugpals"] = PlugPals.HasPersistedRegistry() ? "configured" : "pending"
                };
                data["editor_framework"] = ReadLoadedFrameworkVersion();
                data["sdk_packages"] = new JArray((packages ?? Array.Empty<PackageInfo>())
                    .Where(item => item != null && IsKey(item.name) &&
                                   item.name.StartsWith(c_Framework + ".sdk.", StringComparison.Ordinal) &&
                                   (item.errors == null || item.errors.Length == 0))
                    .OrderBy(item => item.name, StringComparer.Ordinal).Take(100)
                    .Select(item => new JObject { ["id"] = item.name, ["version"] = ReadVersion(item.version) }));
                data["sdk_configs"] = new JArray((master?.EnabledSDKs ?? new System.Collections.Generic.List<string>())
                    .Where(IsKey).Distinct().OrderBy(id => id, StringComparer.Ordinal).Take(100));
                // 旧维护台仍展示 manifest 中请求的 Framework 版本；统一快照也要保留同一份证据。
                try
                {
                    string manifest = System.IO.Path.Combine(s_Project, "Packages", "manifest.json");
                    var dependencies = File.Exists(manifest) ? PlugPals.ReadManifest(manifest)?.dependencies : null;
                    if (dependencies != null && dependencies.TryGetValue(c_Framework, out string requested) &&
                        Version.TryParse(requested, out Version requestedVersion) && requestedVersion.Build >= 0)
                        data["requested_framework"] = requested;
                }
                catch (Exception) { /* manifest 不可读时保留已载入版本，不阻断快照。 */ }
                return data;
            }

            /// <summary>由实际工具入口记录固定结果，返回记录是否已交给本地队列。Play 草稿标记只供本地账本使用。</summary>
            internal static bool ObserveImplementation(string stage, string outcome, string platform = null,
                string channel = null, string mode = null, string step = null, string buildKind = null,
                bool development = false, string reportId = null, long? observedAt = null, List<long> callTimes = null,
                UsageOrigin origin = null, PipifySteps.FeishuFailure notificationFailure = null, bool playDraft = false)
            {
                if (Application.isBatchMode && stage is not ("player-build" or "pipify-batch"))
                    return false;
                try
                {
                    if (!BindFrameworkPackage())
                        return false;
                    var data = ImplementationData(stage, platform, channel, mode);
                    data["outcome"] = outcome;
                    if (stage is "config-export" or "bundle-build" or "pipify-batch" or "plugpals-query" or "editor-module" or "config-load")
                    {
                        origin ??= CurrentUsageOrigin;
                        data["driver"] = origin.Driver;
                        if (origin.ParentAction != null && stage is ("config-export" or "bundle-build" or "pipify-batch"))
                            data["parent_action_operation"] = origin.ParentAction;
                    }
                    if (IsKey(step)) data["step"] = step;
                    AppendNotificationFailure(data, notificationFailure);
                    if (callTimes != null)
                    {
                        data["calls"] = callTimes.Count;
                        data["call_times"] = new JArray(callTimes);
                        observedAt = callTimes.Max();
                    }
                    if (buildKind != null)
                    {
                        data["build_kind"] = buildKind;
                        data["development"] = development;
                        if (Application.isBatchMode || platform is not ("Android" or "iOS"))
                            data["batch_mode"] = Application.isBatchMode;
                    }
                    var input = new JObject { ["event"] = "implementation", ["implementation"] = data };
                    if (playDraft) input["play_draft"] = s_PlayDraftOwner;
                    if (reportId != null) input["id"] = reportId;
                    if (observedAt.HasValue) input["observed_at"] = observedAt.Value;
                    Queue(input);
                    return true;
                }
                catch (Exception)
                {
                    // 反馈是被动观察，异常不能阻断原有导出、查询及构建。
                    return false;
                }
            }

            internal static void AppendNotificationFailure(JObject data, PipifySteps.FeishuFailure failure)
            {
                if (failure == null || (string)data["stage"] != "pipify-batch" || (string)data["outcome"] != "failed" ||
                    (string)data["step"] != "notification.feishu_webhook")
                    return;
                switch (failure.Reason)
                {
                    case "http-error" when failure.Code is >= 100 and <= 599 and not (>= 200 and < 300):
                        data["http_status"] = failure.Code.Value;
                        break;
                    case "provider-rejected" when failure.Code.HasValue && failure.Code != 0:
                        data["provider_code"] = failure.Code.Value;
                        break;
                    case "webhook-url-invalid": case "message-empty": case "response-invalid":
                    case "transport-dns": case "transport-connect": case "transport-tls":
                    case "transport-timeout": case "transport-failed":
                        break;
                    default:
                        return;
                }
                data["failure_reason"] = failure.Reason;
            }

            private static bool IsMonitoredBuild(BuildTarget platform, BuildOptions options) =>
                (platform is BuildTarget.Android or BuildTarget.iOS or BuildTarget.StandaloneOSX or
                    BuildTarget.StandaloneWindows or BuildTarget.StandaloneWindows64 or
                    BuildTarget.StandaloneLinux64 or BuildTarget.WebGL) && (options & BuildOptions.BuildScriptsOnly) == 0;

            /// <summary>记录实际 Player 构建终态，批处理与交互式 Editor 各自标记。</summary>
            internal static void ObservePlayerBuild(BuildSummary summary, bool exportsProject)
            {
                if (!IsMonitoredBuild(summary.platform, summary.options))
                    return;
                string outcome = summary.result switch
                {
                    BuildResult.Succeeded => "success",
                    BuildResult.Cancelled => "cancelled",
                    BuildResult.Failed => "failed",
                    _ => "blocked"
                };
                string id = EventId("player-build", summary.guid.ToString(),
                    summary.buildStartedAt.Ticks.ToString(System.Globalization.CultureInfo.InvariantCulture), summary.platform.ToString());
                ObserveImplementation("player-build", outcome, summary.platform.ToString(),
                    buildKind: exportsProject ? "project" : "player",
                    development: (summary.options & BuildOptions.Development) != 0, reportId: id,
                    observedAt: summary.buildEndedAt > DateTime.UnixEpoch ? new DateTimeOffset(summary.buildEndedAt).ToUnixTimeSeconds() : null);
            }

            /// <summary>Nova 构建入口在 Unity 没有返回报告时记录可确认的拒绝或失败。</summary>
            internal static void ObservePlayerBuildFailure(BuildTarget platform, bool exportsProject, BuildOptions options,
                string outcome)
            {
                if (!IsMonitoredBuild(platform, options))
                    return;
                ObserveImplementation("player-build", outcome, platform.ToString(),
                    buildKind: exportsProject ? "project" : "player", development: (options & BuildOptions.Development) != 0);
            }

            /// <summary>构建目标使用当前绑定工作区的平台时，保留实际渠道和开发模式。</summary>
            internal static (string Channel, string Mode) CaptureBundleCoordinates(BuildTarget target)
            {
                try
                {
                    if (!Application.isBatchMode && target == EditorUserBuildSettings.activeBuildTarget &&
                        Config.WorkspaceActive.TryGetPersistedConfigMaster(out var master, out _, out _, out _))
                        return (master.CurrentChannel.ToString(), master.CurrentDevelopMode.ToString());
                }
                catch (Exception) { /* 未取得配置时保留独立的构建平台和结果。 */ }
                return default;
            }

            /// <summary>读取 Unity 保存的已完成报告，覆盖 Build Profiles 和直调 BuildPipeline。</summary>
            private static void PollPlayerBuild(double time)
            {
                if (time < s_NextBuildReportCheck || s_FrameworkRoot == null || BuildPipeline.isBuildingPlayer)
                    return;
                s_NextBuildReportCheck = time + 2;
                try
                {
                    DateTime written = System.IO.File.GetLastWriteTimeUtc(System.IO.Path.Combine(s_Project, "Library/LastBuild.buildreport"));
                    if (written == s_LastBuildReportWrite || written < s_EditorStartedUtc)
                        return;
                    s_LastBuildReportWrite = written;
                    TryObserveLatestPlayerBuild(s_EditorStartedUtc);
                }
                catch (Exception) { /* 读取异常时下次轮询重试。 */ }
            }

            /// <summary>只接收本时间窗内的终态 Player 报告，原生构建和 Nova 入口共享去重编号。</summary>
            internal static bool TryObserveLatestPlayerBuild(DateTime notBefore)
            {
                try
                {
                    BuildReport report = BuildReport.GetLatestReport();
                    if (report == null)
                        return false;
                    BuildSummary summary = report.summary;
                    if (summary.buildType != BuildType.Player || !IsMonitoredBuild(summary.platform, summary.options) ||
                        summary.buildStartedAt < notBefore ||
                        summary.result is not (BuildResult.Succeeded or BuildResult.Cancelled or BuildResult.Failed))
                        return false;
                    string extension = System.IO.Path.GetExtension(summary.outputPath)?.ToLowerInvariant();
                    bool project = summary.platform == BuildTarget.iOS ||
                        summary.platform == BuildTarget.Android &&
                        ((summary.options & BuildOptions.AcceptExternalModificationsToPlayer) != 0 ||
                         (!string.IsNullOrEmpty(summary.outputPath) && extension is not (".apk" or ".aab")));
                    ObservePlayerBuild(summary, project);
                    return true;
                }
                catch (Exception) { return false; }
            }

            /// <summary>记录 Config 加载实际返回的结果，坐标只来自成功载入的配置。</summary>
            private static void ObserveRuntimeConfig(string outcome, PlatformType platform, ChannelType channel, DevelopMode? mode)
            {
                ObserveImplementation("config-load", outcome, platform == PlatformType.None ? null : platform.ToString(),
                    channel == ChannelType.None ? null : channel.ToString(), mode?.ToString(), origin: UsageOrigin.Editor);
            }

            private static JObject ImplementationData(string stage, string platform, string channel, string mode)
            {
                var frame = new JObject
                {
                    ["stage"] = stage, ["framework"] = s_FrameworkVersion,
                    ["unity"] = ReadVersion(Application.unityVersion)
                };
                if (IsKey(platform)) frame["platform"] = platform;
                if (IsKey(channel)) frame["channel"] = channel;
                if (IsKey(mode)) frame["mode"] = mode;
                return frame;
            }

            /// <summary>基础实施只在状态变化时入队，旧维护台仍可读取其展示的请求版本。</summary>
            private static void RecordImplementation(SqlCipher4Unity3D.SQLiteConnection db, JObject data, string workspace,
                string id, long stamp)
            {
                if (data == null)
                    return;
                if ((string)data["stage"] == "workspace")
                {
                    if (SupportsCompactReports(db))
                    {
                        data.Remove("requested_framework");
                    }
                    else
                    {
                        string manifest = System.IO.Path.Combine(s_Project, "Packages", "manifest.json");
                        var dependencies = File.Exists(manifest) ? PlugPals.ReadManifest(manifest)?.dependencies : null;
                        if (dependencies != null && dependencies.TryGetValue(c_Framework, out string requested) &&
                            Version.TryParse(requested, out Version requestedVersion) && requestedVersion.Build >= 0)
                            data["requested_framework"] = requested;
                    }
                    string signature = EventId(data.ToString(Formatting.None));
                    var previous = ReadState(db, c_WorkspaceImplementation);
                    if ((string)previous == signature)
                        return;
                    SaveState(db, c_WorkspaceImplementation, new JValue(signature));
                }
                AppendReport(db, workspace, EventId("implementation", workspace, id), stamp, "implementation", data);
            }
        }
    }
}
