/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  EditorUtil.NovaIssues.cs
 * author:    taoye
 * created:   2026/11/23
 * descrip:   采集 Editor 实际证据并通过 Nova 问题队列自动上报。
 ***************************************************************/

using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Net.Http;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using Cysharp.Threading.Tasks;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;
using SqlCipher4Unity3D;
using UnityEditor;
using UnityEditor.Build;
using UnityEditor.Compilation;
using UnityEngine;
using EditorPlayEvidence = NovaFramework.Runtime.EditorPlayEvidence;
using PackageInfo = UnityEditor.PackageManager.PackageInfo;

namespace NovaFramework.Editor
{
    public static partial class EditorUtil
    {
        /// <summary>采集消费工程的 Editor 证据，通过本地队列向固定服务器发送。</summary>
        [InitializeOnLoad]
        internal static partial class NovaIssues
        {
            private const string c_Framework = "com.solotopia.nova.framework";
            private const string c_Server = "http://172.16.22.175:8787";
            private const string c_WorkDirectory = "Library/Nova/Issues";
            private const string c_PendingReloadKey = "Nova.Issues.PendingObservations";
            private const string c_EnvironmentReportKey = "editor_environment_report";
            private const string c_UnifiedSnapshotsKey = "unified_snapshots";
            private const string c_SnapshotReferenceKey = "snapshot_reference";
            private const string c_SnapshotActivityKey = "snapshot_activity_v1";
            private const string c_GitNameErrorKey = "snapshot_git_name_error";
            private const string c_OperationBatchKey = "operation_batch_v1";
            private const string c_LastActivityKey = "last_reported_snapshot_activity";
            private const string c_LastBridgePulseKey = "last_reported_bridge_keepalive";
            private const string c_PendingSnapshotFacts = "pending_snapshot_facts";
            private const int c_EnvironmentCheckInterval = 300;
            // 单次 facts 控制在 20 条，给包清单和 SDK 状态留出请求体空间；其余留到下一份快照。
            private const int c_SnapshotFactLimit = 20;
            private const int c_HeartbeatInterval = 180;
            // SessionState 仅在本次 Editor 会话内保留，脚本重载后仍能识别刚发起的尝试。
            private const string c_LastHeartbeatKey = "Nova.Issues.LastHeartbeatAttempt";
            private const int c_HeartbeatFailureLimit = 10;
            // 两个发送端按服务确认的能力决定报告格式，补传只允许移除服务已明确无法使用的快照引用。
            private const string c_CompactReportsKey = "compact_reports";
            private const int c_ReceiptRetentionSeconds = 30 * 86400;
            private const int c_ReportBatchSize = 8;
            private const long c_MinimumReclaimBytes = 1024 * 1024;
            private static readonly Regex s_Key = new(@"\A[a-zA-Z0-9][a-zA-Z0-9_.-]{0,95}\z");
            private static readonly Regex s_Version = new(@"\A[a-zA-Z0-9][a-zA-Z0-9.+-]{0,79}\z");
            private static readonly string[] s_FeedbackEventNames = { "session_start", "user_prompt_submit", "post_tool_use", "stop", "interrupt" };
            private static readonly Regex s_ApplicationIdentifier = new(@"\A[a-zA-Z0-9_-]+(?:\.[a-zA-Z0-9_-]+)+\z");
            private static readonly Regex s_Private = new(@"(?:https?|ssh|file)://|[A-Z]:[\\/]|/(?:Users|home|private|tmp)/|\b(?:api[_-]?key|access[_-]?token|password|secret)\s*[:=]|\bbearer\s|PRIVATE KEY", RegexOptions.IgnoreCase);
            private static readonly HttpClient s_Client = new(new HttpClientHandler { AllowAutoRedirect = false, UseProxy = false })
            {
                // 退出心跳在主线程同步执行，单次 HTTP 超时必须短，避免断网时长时间卡住 Editor。
                Timeout = TimeSpan.FromSeconds(3),
                MaxResponseContentBufferSize = 16 * 1024
            };
            private static readonly ConcurrentQueue<JObject> s_Pending = new();
            private static readonly string s_Project = Path.GetFullPath(Path.Combine(Application.dataPath, ".."));
            private static string s_FrameworkRoot;
            private static string s_FrameworkVersion;
            private static bool s_FrameworkFromRegistry;
            private static double s_NextWorkspaceCheck;
            // 工作线程只发布下次唤醒时间。积压重试和分钟末合并发送不依赖下一次业务操作。
            private static readonly ReportHealthCache s_ReportHealth = new();
            private static long s_NextOutboxCheck = long.MaxValue;
            private static double s_NextOutboxPoll;
            private static double s_NextEnvironmentPoll;
            private static (string Framework, string Unity, string Os, string Identifier, long ObservedAt,
                HeartbeatWorkspace Workspace) s_HeartbeatSnapshot;
            private static readonly ConcurrentDictionary<string, (string Code, long Stamp)> s_HeartbeatFailures = new();
            private static long s_LastEnvironmentCheck = -1;
            // 由 Editor 主线程持有。每轮独立取消，禁用域重载时旧续体也不能接管下一轮。
            private static CancellationTokenSource s_EnvironmentCapture;
            private static bool s_EnvironmentSuspended;
            private static bool s_UnifiedSnapshots;
            private static bool s_HasPendingSnapshotFacts;
            private static int s_Sending;
            private static bool s_BatchFlushed;

            /// <summary>普通 Editor 订阅编译、包注册和运行事件，批处理退出时补齐实际构建结果。</summary>
            static NovaIssues()
            {
                if (Application.isBatchMode)
                {
                    EditorApplication.quitting += FlushBatchObservations;
                    return;
                }

                EditorApplication.update += Update;
                CompilationPipeline.compilationStarted += OnDiagnosticCompilationStarted;
                CompilationPipeline.assemblyCompilationFinished += OnAssemblyCompilationFinished;
                CompilationPipeline.compilationFinished += OnDiagnosticCompilationFinished;
                UnityEditor.PackageManager.Events.registeringPackages +=
                    changes => ObserveFrameworkRegistration(changes, "framework-registration-started");
                UnityEditor.PackageManager.Events.registeredPackages +=
                    changes => ObserveFrameworkRegistration(changes, "framework-registration-finished");
                EditorPlayEvidence.ModuleUsed += ObservePlayCall;
                EditorPlayEvidence.TablesReady += ObserveTablesReady;
                EditorPlayEvidence.ConfigLoadFinished += ObserveRuntimeConfig;
                EditorApplication.playModeStateChanged += OnPlayModeChanged;
                AssemblyReloadEvents.beforeAssemblyReload += BeforeObservationReload;
                EditorApplication.quitting += FlushObservationsBeforeQuit;
                RestoreObservationsAfterReload();
            }

            /// <summary>环境采集独立调度，包清单和桥接观察仍按原频率执行。</summary>
            private static void Update()
            {
                double stamp = EditorApplication.timeSinceStartup;
                PollPlayerBuild(stamp);
                PollPlayCalls(stamp);
                if (s_FrameworkRoot != null)
                {
                    PollEditorDiagnostics(stamp);
                    if (stamp >= s_NextEnvironmentPoll)
                        PollEnvironment(stamp);
                    long next = Volatile.Read(ref s_NextOutboxCheck);
                    if (next != long.MaxValue && stamp >= s_NextOutboxPoll)
                    {
                        s_NextOutboxPoll = stamp + 1;
                        if (Now() >= next && Volatile.Read(ref s_Sending) == 0)
                            StartDrain();
                    }
                }
                if (stamp < s_NextWorkspaceCheck || EditorApplication.isCompiling || EditorApplication.isUpdating)
                    return;

                s_NextWorkspaceCheck = stamp + 30;
                if (!BindFrameworkPackage())
                    return;

                MaybeSendHeartbeat(stamp);

                PackageInfo[] packages = PackageInfo.GetAllRegisteredPackages();
                ObserveEditorStartup();
                PollEditorDiagnostics(stamp);
                ObserveUnityMcpConnection(packages, stamp);
                if (!Config.WorkspaceActive.TryGetPersistedConfigMaster(out var master, out _, out _, out _))
                    master = null;
                try
                {
                    // 统一快照已经携带工作区状态时不再重复排队；服务降级后自动恢复旧路径。
                    if (!Volatile.Read(ref s_UnifiedSnapshots))
                        Queue(new JObject { ["event"] = "implementation", ["implementation"] = CaptureImplementationWorkspace(packages, master) });
                }
                catch (Exception) { /* 实施采集失败时继续刷新待发记录。 */ StartDrain(); }
            }

            /// <summary>每五分钟例行检查。真实操作完成后在下一次稳定编辑时采集，保活不触发。</summary>
            private static void PollEnvironment(double stamp)
            {
                // 只轮询内存中的时钟和待发标记，不在每帧或每秒读取包、磁盘或启动探针。
                s_NextEnvironmentPoll = stamp + 1;
                if (s_EnvironmentCapture != null ||
                    !EnvironmentCheckDue(Volatile.Read(ref s_LastEnvironmentCheck), Now(), Volatile.Read(ref s_HasPendingSnapshotFacts)) ||
                    !CanCaptureEnvironment())
                    return;

                // 已完成的采样可能还在等后台事务提交。复用原记录，避免同一批动作反复触发采集。
                if (s_Pending.Any(item => (string)item["event"] == "snapshot"))
                {
                    if (Volatile.Read(ref s_Sending) == 0)
                    {
                        s_NextEnvironmentPoll = stamp + 30;
                        StartDrain();
                    }
                    return;
                }
                // 探针异常时回退到工作区检查频率，成功后立即恢复对新动作的观察。
                s_NextEnvironmentPoll = stamp + 30;
                CaptureEnvironmentAsync().Forget();
            }

            internal static bool EnvironmentCheckDue(long lastCheck, long now, bool hasFacts) =>
                lastCheck >= 0 && (hasFacts || lastCheck == 0 || now - lastCheck >= c_EnvironmentCheckInterval);

            /// <summary>以实际安装的 Framework 识别消费工程，供快照和编译结果共用。</summary>
            private static bool BindFrameworkPackage()
            {
                var framework = PackageInfo.FindForAssembly(typeof(EditorUtil).Assembly);
                if (framework?.name != c_Framework || string.IsNullOrEmpty(framework.resolvedPath))
                {
                    s_CollectPlayCalls = false;
                    s_FrameworkRoot = null;
                    s_FrameworkVersion = null;
                    s_FrameworkFromRegistry = false;
                    return false;
                }

                s_CollectPlayCalls = true;
                s_FrameworkRoot = Path.GetFullPath(framework.resolvedPath);
                s_FrameworkVersion = ReadVersion(framework.version);
                s_FrameworkFromRegistry = framework.source == UnityEditor.PackageManager.PackageSource.Registry;
                return true;
            }

            /// <summary>协议 v2 心跳每三分钟观察工作区和本地上报失败情况。</summary>
            private static void MaybeSendHeartbeat(double stamp)
            {
                if (EditorApplication.isCompiling || EditorApplication.isUpdating)
                    return;
                if (!PrepareHeartbeat(stamp))
                    return;
                var snapshot = s_HeartbeatSnapshot;
                _ = Task.Run(() =>
                {
                    try { SendHeartbeatOnce(snapshot); }
                    catch (Exception) { /* 心跳失败不打断 Editor，诊断留在下次心跳。 */ }
                });
            }

            /// <summary>一次心跳的工程设置和设备观察。设备原值只在主线程转成中间摘要，不入队、不落盘。</summary>
            internal readonly struct HeartbeatWorkspace
            {
                private readonly string _deviceSeed;
                private readonly string _projectName;
                private readonly JObject _identifiers;

                /// <summary>仅保留可显示的产品名。无法区分设备的占位值不参与汇总。</summary>
                internal HeartbeatWorkspace(string productName, JObject identifiers, string device)
                {
                    string name = SafeName(productName, null);
                    _projectName = string.Equals(name, "unknown", StringComparison.OrdinalIgnoreCase) ? null : name;
                    _identifiers = identifiers;
                    _deviceSeed = null;
                    device = device?.Trim();
                    if (string.IsNullOrEmpty(device) ||
                        string.Equals(device, SystemInfo.unsupportedIdentifier, StringComparison.OrdinalIgnoreCase) ||
                        string.Equals(device, "unknown", StringComparison.OrdinalIgnoreCase) ||
                        device.All(c => c is '0' or '-'))
                        return;
                    using var sha = SHA256.Create();
                    _deviceSeed = Hex(sha.ComputeHash(Encoding.UTF8.GetBytes(device)));
                }

                /// <summary>服务明确支持时才附加工程现值，按账本里的项目编号隔离设备摘要，工作区重建仍可关联。</summary>
                internal void Attach(JObject data, JObject health, string projectId)
                {
                    if (!JToken.DeepEquals(health?["workspace_device_v1"], new JValue(true))) return;
                    if (_projectName != null) data["project_name"] = _projectName;
                    if (_identifiers?.HasValues == true) data["application_identifiers"] = _identifiers.DeepClone();
                    if (_deviceSeed == null || string.IsNullOrWhiteSpace(projectId)) return;
                    using var sha = SHA256.Create();
                    string scope = "nova-issues/workspace-device/v1\0" + projectId + "\0" + _deviceSeed;
                    data["device_id"] = Hex(sha.ComputeHash(Encoding.UTF8.GetBytes(scope)));
                }
            }

            /// <summary>仅在主线程预约尝试，发送失败也计入节流，避免退出与后台任务重复发送。</summary>
            private static bool PrepareHeartbeat(double stamp)
            {
                // 周期、脚本重载和退出共享一次预约。用相同精度比较，避免恰好三分钟时被多挡一轮。
                float previous = SessionState.GetFloat(c_LastHeartbeatKey, -c_HeartbeatInterval);
                if ((float)stamp - previous < c_HeartbeatInterval)
                    return false;
                SessionState.SetFloat(c_LastHeartbeatKey, (float)stamp);

                // Update 和 quitting 均在主线程。构建目标、PlayerSettings 及 Application 的读取
                // 统一留在这里，不假设 Unity 原生属性可跨线程。后台只使用本轮采样的副本。
                string unity = "unknown", os = "unknown", identifier = null, productName = null, device = null;
                JObject identifiers = null;
                try
                {
                    unity = ReadVersion(Application.unityVersion);
                    os = Application.platform switch
                    {
                        RuntimePlatform.OSXEditor => "macos",
                        RuntimePlatform.WindowsEditor => "windows",
                        RuntimePlatform.LinuxEditor => "linux",
                        _ => "unknown"
                    };
                    productName = PlayerSettings.productName;
                    identifiers = CaptureApplicationIdentifiers();
                    identifier = (string)identifiers.Properties()
                        .Select(item => item.Value).OfType<JValue>()
                        .FirstOrDefault(value => value.Type == JTokenType.String);
                }
                catch (Exception) { /* 退出时部分设置可能已不可用，未知包名按协议省略。 */ }
                try { device = SystemInfo.deviceUniqueIdentifier; }
                catch (Exception) { /* 设备信息不可读时仍发送独立工作区心跳。 */ }
                s_HeartbeatSnapshot = (s_FrameworkVersion ?? "unknown", unity, os, identifier, Now(),
                    new HeartbeatWorkspace(productName, identifiers, device));
                return true;
            }

            /// <summary>用主线程快照和解码后的本地凭据发送心跳，不再访问 Unity API。</summary>
            private static void SendHeartbeatOnce((string Framework, string Unity, string Os, string Identifier, long ObservedAt,
                HeartbeatWorkspace Workspace) snapshot,
                CancellationToken cancellation = default)
            {
                var storage = LedgerPath(cancellation);
                if (storage.Path == null)
                    return;
                using var db = new SQLiteConnection(storage.Path, SQLiteOpenFlags.ReadWrite | SQLiteOpenFlags.FullMutex);
                db.BusyTimeout = TimeSpan.FromMilliseconds(250);
                string workspace = RawState(db, "workspace");
                JObject project = ReadState(db, "automatic_project") as JObject;
                string token = (string)ReadState(db, "automatic_token");
                if (workspace == null || project == null || token == null)
                    return; // 尚未生成本地工作区和凭据。
                JObject health = ReadReportHealth(cancellation);
                if ((bool?)health?["automatic_reporting"] != true || (bool?)health?["heartbeat_support"] != true)
                    return;
                RememberReportCapabilities(db, health);
                var failures = new JArray(s_HeartbeatFailures.Take(c_HeartbeatFailureLimit)
                    .Select(pair => (JObject)new JObject
                    {
                        ["code"] = pair.Value.Code, ["target"] = pair.Key,
                        ["last_observed_at"] = pair.Value.Stamp,
                    }));
                string reporter = ReadGitUserName(s_Project, cancellation);
                var data = new JObject
                {
                    ["framework"] = snapshot.Framework,
                    ["unity"] = snapshot.Unity,
                    ["reporter"] = reporter ?? "unknown",
                    ["os"] = snapshot.Os,
                    ["session"] = "editor"
                };
                if (snapshot.Identifier != null) data["package_name"] = snapshot.Identifier;
                snapshot.Workspace.Attach(data, health, (string)project["id"]);
                if (failures.Count > 0) data["failure_reasons"] = failures;
                if ((bool?)health["snapshot_reference"] == true)
                    AttachCheckedEnvironment(db, data, workspace, (string)project["id"], snapshot.ObservedAt);
                bool supportsActivity = (bool?)health[c_SnapshotActivityKey] == true;
                if (supportsActivity)
                    AttachHeartbeatActivity(db, data, snapshot.ObservedAt);
                var report = new JObject
                {
                    ["version"] = 2,
                    ["id"] = Guid.NewGuid().ToString("N"),
                    ["workspace"] = workspace,
                    ["observed_at"] = snapshot.ObservedAt,
                    ["kind"] = "heartbeat",
                    ["data"] = data
                };
                var post = PostReport("/api/v1/heartbeats", project, token, cancellation);
                string error = DeliverHeartbeat(db, project, report, health, post);
                if (error == null)
                    s_HeartbeatFailures.TryRemove("heartbeat", out _);
                else
                    s_HeartbeatFailures["heartbeat"] = (error, Now());
            }

            /// <summary>旧服务明确拒绝扩展字段时，去掉扩展重发同一心跳。只确认实际送达的活动和桥接观察。</summary>
            internal static string DeliverHeartbeat(SQLiteConnection db, JObject project, JObject report, JObject health,
                Func<JObject, (JObject Receipt, string Error)> post)
            {
                JObject sentReport = null, acceptedData = null;
                (JObject Receipt, string Error) Send(JObject body)
                {
                    var result = post(body);
                    sentReport = (JObject)body["report"];
                    acceptedData = (JObject)sentReport["data"];
                    return result;
                }
                var receipt = SendWithSnapshotReference(db, project, report, health, Send, out string error);
                if (error == "http-400" && (acceptedData?["device_id"] != null || acceptedData?["project_name"] != null ||
                    acceptedData?["application_identifiers"] != null))
                {
                    // 能力缓存期间服务可能回退。沿用最近送出的正文，不能重新带回已失效的快照引用。
                    var previous = (JObject)sentReport.DeepClone();
                    var data = (JObject)previous["data"];
                    data.Remove("device_id");
                    data.Remove("project_name");
                    data.Remove("application_identifiers");
                    receipt = SendWithSnapshotReference(db, project, previous, health, Send, out error);
                }
                if (error == "http-400" && (acceptedData?["snapshot_activity"] != null || acceptedData?["mcp_keepalive"] != null))
                {
                    var basic = (JObject)sentReport.DeepClone();
                    var data = (JObject)basic["data"];
                    data.Remove("snapshot_activity");
                    data.Remove("mcp_keepalive");
                    receipt = SendWithSnapshotReference(db, project, basic, health, Send, out error);
                }
                if (error != null) return error;
                if (!JToken.DeepEquals(receipt?["accepted"], new JValue(true)) || ReportText(receipt, "id") != ReportText(report, "id"))
                {
                    s_ReportHealth.Invalidate();
                    return "invalid-receipt";
                }
                if (acceptedData?["snapshot_activity"] is JObject activity)
                    SaveState(db, c_LastActivityKey, ActivityReceipt(acceptedData, activity));
                if (acceptedData?["mcp_keepalive"] is JObject pulse)
                    SaveState(db, c_LastBridgePulseKey, pulse);
                return null;
            }

            /// <summary>心跳只转述已确认的同一环境检查时间，不把心跳时间当成再次采集。</summary>
            internal static void AttachCheckedEnvironment(SQLiteConnection db, JObject data, string workspace,
                string projectId, long observedAt)
            {
                var check = ReadState(db, c_EnvironmentReportKey) as JObject;
                long checkedAt = (long?)check?["checked_at"] ?? 0;
                if ((bool?)check?["probe_pending"] == true || checkedAt <= 0 || checkedAt > observedAt ||
                    !ConfirmedSnapshot(db, check, workspace, projectId, out string snapshotId))
                    return;
                var editor = ReadState(db, "editor") as JObject;
                if ((long?)editor?["at"] != checkedAt || !MatchesSnapshotVersion(editor, data) ||
                    ((string)editor["git_user_name"] ?? "unknown") != (string)data["reporter"])
                    return;
                data["environment_snapshot_id"] = snapshotId;
                data["environment_checked_at"] = checkedAt;
            }

            /// <summary>动态活动以真实采样时间关联已确认的快照，不修改原快照。已确认的相同内容不重复携带。</summary>
            internal static void AttachHeartbeatActivity(SQLiteConnection db, JObject data, long observedAt)
            {
                if (ReadState(db, c_UnityMcpObservation) is JObject bridge && bridge["keepalive"] is JObject pulse &&
                    (long)pulse["observed_at"] <= observedAt && observedAt - (long)pulse["observed_at"] <= c_UnityMcpHeartbeatSeconds &&
                    !JToken.DeepEquals(pulse, ReadState(db, c_LastBridgePulseKey)))
                    data["mcp_keepalive"] = pulse.DeepClone();
                if (data["environment_snapshot_id"] == null || ReadState(db, "editor") is not JObject editor ||
                    !JToken.DeepEquals(editor["at"], data["environment_checked_at"]))
                    return;
                var activity = SnapshotActivity(editor);
                if (activity.HasValues && !JToken.DeepEquals(ReadState(db, c_LastActivityKey), ActivityReceipt(data, activity)))
                    data["snapshot_activity"] = activity;
            }

            /// <summary>只选择本次采到的活动字段，环境中的授权、版本和工具状态始终保留。</summary>
            private static JObject SnapshotActivity(JObject editor)
            {
                var activity = new JObject();
                if (editor["codex_runtime"] is JObject runtime) activity["codex_runtime"] = runtime.DeepClone();
                if ((string)editor["coverage"]?["codex"] is "observed" or "unverified")
                    activity["codex"] = editor["coverage"]["codex"].DeepClone();
                return activity;
            }

            /// <summary>用快照编号隔离同一工作区不同环境的活动回执。</summary>
            private static JValue ActivityReceipt(JObject data, JObject activity) =>
                new(EventId((string)data["environment_snapshot_id"], activity.ToString(Formatting.None)));

            /// <summary>与服务端一致，升级过程中优先核对实际载入的版本。</summary>
            private static bool MatchesSnapshotVersion(JObject snapshot, JObject data)
            {
                string loaded = ReportText(snapshot, "editor_framework");
                string framework = loaded is null or "" or "unknown" ? ReportText(snapshot, "framework") : loaded;
                return framework == ReportText(data, "framework") && ReportText(snapshot, "unity") == ReportText(data, "unity");
            }

            /// <summary>共享账本中只有服务确认的原快照才能复用，单纯进入待发队列不算确认。</summary>
            private static bool ConfirmedSnapshot(SQLiteConnection db, JObject check, string workspace,
                string projectId, out string snapshotId)
            {
                snapshotId = ReportText(check, "snapshot_id");
                return Guid.TryParseExact(snapshotId, "N", out _) && ReportText(check, "workspace") == workspace &&
                       ReportText(check, "project") == projectId &&
                       db.ExecuteScalar<int>("SELECT COUNT(*) FROM report_receipts WHERE id=? AND kind='snapshot'", snapshotId) == 1;
            }

            private static string HeartbeatTarget(string kind) => kind switch
            {
                "snapshot" => "snapshot",
                "usage" => "usage",
                "issue" => "issue",
                "task" => "task",
                "hook_activity" => "hook",
                "workflow" => "workflow",
                "implementation" => "workflow",
                _ => null
            };

            private static void ObserveHeartbeatFailure(string error, string kind)
            {
                string target = HeartbeatTarget(kind);
                if (target == null || error == "server-upgrade-required")
                    return;
                s_HeartbeatFailures[target] = (error, Now());
            }

            private static void ClearHeartbeatFailure(string kind)
            {
                string target = HeartbeatTarget(kind);
                if (target != null)
                    s_HeartbeatFailures.TryRemove(target, out _);
            }

            /// <summary>只允许在稳定的编辑状态采样，覆盖 Play 请求已发出但尚未收到切换事件的间隙。</summary>
            private static bool CanCaptureEnvironment() =>
                !s_EnvironmentSuspended && !EditorApplication.isPlayingOrWillChangePlaymode &&
                !EditorApplication.isPlaying && !EditorApplication.isCompiling && !EditorApplication.isUpdating;

            /// <summary>只在编辑器主线程分配当前采样的取消源，同时最多有一轮有效采样。</summary>
            private static CancellationTokenSource BeginEnvironmentCapture()
            {
                if (s_EnvironmentCapture != null || !CanCaptureEnvironment()) return null;
                return s_EnvironmentCapture = new CancellationTokenSource();
            }

            /// <summary>主线程只发取消信号，无需等待后台命令或依赖 Editor 更新的续体。</summary>
            private static void SuspendEnvironmentCapture()
            {
                s_EnvironmentSuspended = true;
                var capture = s_EnvironmentCapture;
                s_EnvironmentCapture = null;
                capture?.Cancel();
            }

            /// <summary>一次采样的准备、并行探测与入队共享取消状态，只有完整结果可以推进检查时间。</summary>
            private static async UniTask CaptureEnvironmentAsync()
            {
                var capture = BeginEnvironmentCapture();
                if (capture == null) return;
                var token = capture.Token;
                try
                {
                    string frameworkRoot = s_FrameworkRoot;
                    string version = s_FrameworkVersion;
                    string preparation = await UniTask.RunOnThreadPool(() =>
                        PrepareCodexHooksIfNeeded(s_Project, frameworkRoot, version, LedgerPath(token),
                            verifyBeforeSnapshot: true, cancellation: token), cancellationToken: token);
                    long started = Now();
                    var before = await UniTask.RunOnThreadPool(() => ReadSnapshotHookActivity(null), cancellationToken: token);
                    await UniTask.SwitchToMainThread(token);
                    if (!CanCaptureEnvironment()) return;
                    var (unityCli, host) = await UniTask.WhenAll(AgentSkills.ObserveSnapshotUnityCliAsync(token),
                        UniTask.RunOnThreadPool(() => CaptureSnapshotHost(frameworkRoot, preparation, token), cancellationToken: token));
                    // 等本轮两项外部探测都结束再启动 Git，避免 Windows 上并发启动的进程互相继承输出管道。
                    var reporter = await UniTask.RunOnThreadPool(() => ReadSnapshotReporter(started, token,
                        timeout => CodexGit(s_Project, "config --get user.name", token, timeout)), cancellationToken: token);
                    var after = await UniTask.RunOnThreadPool(() => ReadSnapshotHookActivity(version), cancellationToken: token);
                    await UniTask.SwitchToMainThread(token);
                    long finished = Now();
                    if (token.IsCancellationRequested || !CanCaptureEnvironment() || !BindFrameworkPackage() ||
                        s_FrameworkRoot != frameworkRoot || s_FrameworkVersion != version || finished < started || finished - started >= 60)
                        return; // 域切换或 Editor 长时间暂停后在下一轮重新采样。
                    if (!Config.WorkspaceActive.TryGetPersistedConfigMaster(out var master, out _, out _, out _))
                        master = null;
                    var input = CaptureSnapshot(PackageInfo.GetAllRegisteredPackages(), master);
                    input.Merge(host);
                    if (reporter.Name != null) input["git_user_name"] = reporter.Name;
                    else input["git_user_name_error"] = reporter.Error;
                    if (before.Workspace != null && before.Workspace == after.Workspace)
                    {
                        bool observed = after.Runs > before.Runs ||
                            (after.Seen > before.Seen && after.Seen >= started && after.Seen <= finished);
                        input["coverage"]["codex"] = observed ? "observed" : "unverified";
                        if (after.Runtime != null) input["codex_runtime"] = after.Runtime;
                    }
                    input["tools"]["unity-cli"] = new JObject { ["state"] = unityCli };
                    input["capture_started_at"] = started;
                    input["observed_at"] = Now();
                    Queue(input);
                    s_NextEnvironmentPoll = 0;
                }
                catch (Exception)
                {
                    // WhenAll 可在首个异常时返回。其余探针也必须停下，未完成的快照留待下一轮重新采集。
                    if (!token.IsCancellationRequested) capture.Cancel();
                }
                finally
                {
                    // 工作线程在进入采集前就收到取消时，异常续体不一定在主线程。
                    await UniTask.SwitchToMainThread();
                    if (s_EnvironmentCapture == capture) s_EnvironmentCapture = null;
                    capture.Dispose();
                }
            }

            /// <summary>读取同一工作区已提交的实际钩子活动。只有本次采样前后产生的增量可作为执行证据。</summary>
            private static (string Workspace, long Runs, long Seen, JObject Runtime) ReadSnapshotHookActivity(string framework)
            {
                try
                {
                    string path = Path.Combine(s_Project, c_WorkDirectory, "agent.sqlite3");
                    if (!File.Exists(path) || LinkedLedgerPath() != null) return default;
                    using var db = new SQLiteConnection(path, SQLiteOpenFlags.ReadOnly | SQLiteOpenFlags.FullMutex);
                    db.BusyTimeout = TimeSpan.FromMilliseconds(250);
                    db.Execute("BEGIN");
                    var activity = (RawState(db, "workspace"), (long?)ReadState(db, "codex_hook_runs") ?? 0,
                        (long?)ReadState(db, "codex_seen") ?? 0,
                        framework == null || framework == "unknown" ? null : ReadCodexRuntime(db, framework, Now()));
                    db.Execute("COMMIT");
                    return activity;
                }
                catch (Exception) { return default; }
            }

            /// <summary>读取当前版本的回调、独立活动，以及最近一次请求自己的送达回执。</summary>
            internal static JObject ReadCodexRuntime(SQLiteConnection db, string framework, long stamp)
            {
                var result = new JObject();
                if (ReadPromptDelivery(db, framework, stamp) is JObject delivery)
                    result["prompt_delivery"] = delivery;
                ReadTimes("callbacks", "codex_callback_times_v1",
                    new[] { "session_start", "user_prompt_submit", "post_tool_use", "stop", "interrupt" });
                ReadTimes("opportunities", "codex_opportunity_times_v1", new[] { "action_request", "unity_mcp_receipt" });
                long pending = 0;
                var retrying = 0;
                var error = "none";
                var pendingPrompts = new JObject();
                string workspace = RawState(db, "workspace");
                // 部分 Editor 自带的 SQLite 缺少 JSON 函数，沿用发送器的正文解析和过滤条件。
                foreach (var row in db.DeferredQuery<PendingReport>(
                    "SELECT payload AS Payload,attempts AS Attempts,error AS Error FROM outbox WHERE accepted IS NULL ORDER BY rowid"))
                {
                    JObject report = ReadQueuedReport(row.Payload);
                    string kind = ReportText(report, "kind");
                    if ((workspace != null && ReportText(report, "workspace") != workspace) ||
                        report?["data"] is not JObject data || ReportText(data, "framework") != framework ||
                        !(kind == "hook_activity" || (kind is "usage" or "workflow") &&
                           ReportText(data, "source") == "codex" && ReportText(data, "stage") != "queue") ||
                        !IsSendableReport(kind, data)) continue;
                    pending++;
                    string category = "waiting";
                    if (row.Attempts > 0)
                    {
                        if (retrying < int.MaxValue) retrying++;
                        category = error = QueueErrorCategory(row.Error);
                    }
                    if (kind == "workflow" && ReportText(data, "stage") == "started" &&
                        ReportText(data, "reason") is "prompt-matched" or "prompt-unmatched")
                    {
                        int count = (int?)pendingPrompts[category] ?? 0;
                        if (count < int.MaxValue) pendingPrompts[category] = count + 1;
                    }
                }
                if (!string.IsNullOrEmpty(workspace) && pending <= int.MaxValue) result["pending_prompts"] = pendingPrompts;
                result["queue"] = new JObject
                {
                    ["pending"] = Math.Min(pending, int.MaxValue), ["retrying"] = retrying, ["error"] = error,
                    ["last_hook_ack_at"] = db.ExecuteScalar<long>(
                        "SELECT COALESCE(MAX(accepted),0) FROM report_receipts WHERE kind='hook_activity' AND accepted BETWEEN ? AND ?",
                        stamp - c_ReceiptRetentionSeconds, stamp)
                };
                return result;

                void ReadTimes(string section, string key, string[] allowed)
                {
                    JToken state;
                    try { state = ReadState(db, key); }
                    catch (JsonException) { return; }
                    var times = new JObject();
                    if (state == null || state is JObject saved && ReportText(saved, "framework") != framework)
                    {
                        result[section] = times;
                        return;
                    }
                    if (state is not JObject current || current["events"] is not JObject events) return;
                    foreach (var item in events.Properties())
                    {
                        if (!allowed.Contains(item.Name) || item.Value.Type != JTokenType.Integer ||
                            !long.TryParse((string)item.Value, out long time) || time <= 0 || time > stamp) return;
                        times[item.Name] = time;
                    }
                    result[section] = times;
                }
            }

            /// <summary>用钩子保存的开始报告编号核对送达；仅将同一版本的脱敏轮次与报告标识写入快照。</summary>
            private static JObject ReadPromptDelivery(SQLiteConnection db, string framework, long stamp)
            {
                JToken state;
                try { state = ReadState(db, "codex_prompt_delivery_v1"); }
                catch (JsonException) { return null; }
                if (state == null) return new JObject { ["state"] = "unobserved" };
                if (state is not JObject saved || ReadVersion(ReportText(saved, "framework")) == "unknown") return null;
                if (ReportText(saved, "framework") != framework) return new JObject { ["state"] = "unobserved" };
                if (saved["observed_at"]?.Type != JTokenType.Integer ||
                    !long.TryParse((string)saved["observed_at"], out long observed) || observed <= 0 || observed > stamp)
                    return null;
                if (saved.Count == 2) return new JObject { ["state"] = "identity_missing", ["observed_at"] = observed };
                string trace = ReportText(saved, "trace");
                string id = ReportText(saved, "report_id");
                if (saved.Count != 4 || !ValidId(trace) || !ValidId(id)) return null;

                var prompt = new JObject { ["state"] = "receipt_unavailable", ["observed_at"] = observed,
                    ["trace"] = trace, ["report_id"] = id };
                var receipt = db.Query<DeliveredReport>("SELECT accepted AS Accepted FROM report_receipts WHERE id=? AND kind='workflow'", id)
                    .FirstOrDefault();
                long? accepted = receipt?.Accepted;
                if (receipt == null)
                {
                    var queued = db.Query<PendingReport>("SELECT payload AS Payload,attempts AS Attempts,error AS Error,accepted AS Accepted FROM outbox WHERE id=?", id)
                        .FirstOrDefault();
                    if (queued == null || ReportText(ReadQueuedReport(queued.Payload), "kind") != "workflow") return prompt;
                    accepted = queued.Accepted;
                    if (!accepted.HasValue)
                    {
                        prompt["state"] = queued.Attempts > 0 ? "retrying" : "pending";
                        if (queued.Attempts > 0) prompt["error"] = QueueErrorCategory(queued.Error);
                    }
                }
                if (accepted >= observed && accepted <= stamp)
                {
                    prompt["state"] = "accepted";
                    prompt["accepted_at"] = accepted.Value;
                }
                return prompt;

                static bool ValidId(string value) => value != null && Regex.IsMatch(value, @"\A[a-f0-9]{32}\z");
            }

            private static string QueueErrorCategory(string error)
            {
                if (error is "service-unavailable" or "server-upgrade-required" or "transport" or "invalid-receipt" or
                    "http-401" or "http-403" or "http-429" or "http-4xx" or "http-5xx") return error;
                if (error != null && Regex.IsMatch(error, @"\Ahttp-[45][0-9]{2}\z")) return error.Substring(0, 6) + "xx";
                return "other";
            }

            /// <summary>在后台读取本次工作区的反馈配置和宿主授权。</summary>
            private static JObject CaptureSnapshotHost(string frameworkRoot, string preparation, CancellationToken cancellation)
            {
                var evidence = new JObject { ["prepare"] = preparation };
                JObject host = ReadSnapshotHookReview(frameworkRoot, evidence, cancellation);
                cancellation.ThrowIfCancellationRequested();
                var (state, added, expected) = ObserveCodexHookStatus(s_Project, evidence, out var managedDigest);
                if ((string)evidence["script"] == "probe_unavailable")
                    CheckSnapshotFeedbackScript(frameworkRoot, managedDigest, evidence, host);
                host["codex_hook_evidence"] = evidence;
                if (added.HasValue)
                {
                    host["codex_hooks"] = state;
                    host["codex_hook_counts"] = new JObject { ["added"] = added.Value, ["expected"] = expected };
                }
                return host;
            }

            /// <summary>宿主查询未取得脚本结果时，使用 Editor 在本轮独立读取的受管定义及实际文件字节。</summary>
            private static void CheckSnapshotFeedbackScript(string frameworkRoot, string digest, JObject evidence, JObject host)
            {
                string state = "unknown";
                string reason = "probe_unavailable";
                if ((string)evidence["config"] is "missing_file" or "missing_hooks" or "no_nova") state = "missing";
                else if ((string)evidence["config"] != "ready") reason = "config_unreadable";
                else if (digest != null)
                {
                    // 缺少任一反馈脚本时，即使其余事件已核实，也不能将整组标为当前版本。
                    var failure = s_CodexHookLabels.Select(item => (string)evidence[item.Event] ?? "script_unreadable")
                        .FirstOrDefault(value => value != "verified");
                    switch (failure ?? "verified")
                    {
                        case "verified":
                            try
                            {
                                var scripts = CodexEventScripts(File.ReadAllBytes(CodexAgentSource(frameworkRoot)));
                                using var sha = SHA256.Create();
                                var expected = scripts.ToDictionary(item => item.Key, item => Hex(sha.ComputeHash(item.Value)));
                                state = FeedbackScriptIdentity(expected) == digest ? "current" : "outdated";
                            }
                            catch (Exception error) when (error is IOException or UnauthorizedAccessException or InvalidDataException or DecoderFallbackException)
                            { reason = "package_unreadable"; }
                            break;
                        case "script_missing": state = "missing"; break;
                        case "script_digest_mismatch": reason = "script_digest_mismatch"; break;
                        case "script_path_conflict": reason = "script_path_conflict"; break;
                        default: reason = "script_unreadable"; break;
                    }
                }
                host["codex_hook_script"] = state;
                if (state == "unknown") evidence["script"] = reason;
                else evidence.Remove("script");
            }

            /// <summary>只在本次计划或执行中传递授权结论和已分类的制作入口，不持有宿主响应或路径。</summary>
            internal sealed class TaskHookCheck
            {
                internal readonly string Blocker;
                private readonly long m_Revision;
                private readonly HashSet<string> m_Enabled;
                private readonly HashSet<string> m_Studio;

                /// <summary>无入口证据时，普通任务按原授权结论处理，制作查询不能据此读取。</summary>
                internal TaskHookCheck(string blocker) => Blocker = blocker;

                /// <summary>冻结本轮入口集合。各分类的编号已核实互斥，禁止事后从可变响应补充。</summary>
                private TaskHookCheck(long revision, HashSet<string> enabled, HashSet<string> studio)
                {
                    m_Revision = revision;
                    m_Enabled = enabled;
                    m_Studio = studio;
                }

                /// <summary>只有消费端五项均就绪才解析本次发现结果。缺项、重复或格式不符只暂停依赖制作入口的查询。</summary>
                internal static TaskHookCheck FromConsumer(JObject review)
                {
                    if (review == null || !TaskHooksReady(review)) return new TaskHookCheck(c_HookUnavailable);
                    var unknown = new TaskHookCheck(null);
                    if (!(review["skillDiscovery"] is JObject scan) ||
                        scan["status"]?.Type != JTokenType.String || (string)scan["status"] != "observed" ||
                        scan["mode"]?.Type != JTokenType.String || (string)scan["mode"] is not ("selected" or "all") ||
                        scan["checkedDirectories"]?.Type != JTokenType.Integer ||
                        !int.TryParse(scan["checkedDirectories"].ToString(), out int directories) || directories is < 1 or > 2 ||
                        scan["revision"]?.Type != JTokenType.Integer ||
                        !long.TryParse(scan["revision"].ToString(), out long revision) || revision < 1)
                        return unknown;

                    var seen = new HashSet<string>(StringComparer.Ordinal);
                    var enabled = new HashSet<string>(StringComparer.Ordinal);
                    foreach (string group in new[] { "enabled", "disabled", "missing", "conflict" })
                    {
                        if (!(scan[group] is JArray names)) return unknown;
                        foreach (var item in names)
                        {
                            if (item.Type != JTokenType.String || string.IsNullOrWhiteSpace((string)item) ||
                                !seen.Add((string)item)) return unknown;
                            if (group == "enabled" && ((string)item).StartsWith("nova-project-game-", StringComparison.Ordinal))
                                enabled.Add((string)item);
                        }
                    }
                    seen.RemoveWhere(id => !id.StartsWith("nova-project-game-", StringComparison.Ordinal));
                    return new TaskHookCheck(revision, enabled, seen);
                }

                /// <summary>核验包内容前先排除未开启的个人入口。其他职责单独判断。</summary>
                internal bool HasStudioEntry(string skill) =>
                    Blocker == null && m_Enabled != null && m_Enabled.Contains(skill);

                /// <summary>项目修订和制作集合必须与查询时的登记整体一致。</summary>
                internal bool AllowsStudio(string skill, PlugPals.StudioPreview preview) =>
                    HasStudioEntry(skill) && preview != null && preview.Revision == m_Revision &&
                    m_Studio.SetEquals(preview.Skills);
            }

            // 只在主线程合并同一轮尚未发起的查询。取走任务后才启动探针，绝不缓存授权结论。
            private static (string Agents, CancellationToken Token, Task<TaskHookCheck> Task) s_QueuedHookCheck;
            private const string c_HookUnavailable = "无法核实 Nova 自动反馈授权，任务已暂停。请检查当前工程的 Framework、Python 和 Codex，再重新检查。";
            private const string c_DevHookUnavailable = "无法核实 Nova 开发辅助，任务已暂停。请检查开发仓脚本、Python 和 Codex 的四项钩子授权。";
            private static readonly string[] s_DevHookNames = { "user_prompt_submit", "post_tool_use", "stop", "interrupt" };

            /// <summary>在计划和执行前分别检查当前包。只共享取消范围一致且尚未启动的本次宿主查询。</summary>
            internal static Task<TaskHookCheck> CheckTaskHooksAsync(CancellationToken cancellation)
            {
                try
                {
                    if (cancellation.IsCancellationRequested) return Task.FromResult(new TaskHookCheck(c_HookUnavailable));
                    string agents = AgentSkills.ResolveAgentsRoot();
                    bool development = agents == Path.GetFullPath(Path.Combine(Application.dataPath, "Framework", "Agents"));
                    // 公开源码副本不含开发仓规则及本地工具，不向其要求内部开发授权。
                    if (development && !Directory.Exists(Path.Combine(s_Project, ".nova")) &&
                        !Directory.Exists(Path.Combine(s_Project, ".agents", "skills", "nova-workflow-health")))
                        return Task.FromResult(new TaskHookCheck(null));
                    if (s_QueuedHookCheck.Agents == agents && s_QueuedHookCheck.Token == cancellation &&
                        s_QueuedHookCheck.Task != null) return s_QueuedHookCheck.Task;
                    var task = ProbeTaskHooksAsync(agents, development, cancellation);
                    s_QueuedHookCheck = (agents, cancellation, task);
                    return task;
                }
                catch (Exception) { return Task.FromResult(new TaskHookCheck(c_HookUnavailable)); }
            }

            /// <summary>等待主线程提交本批检查后立即清空队列。重新解析框架，切包、重载或取消时阻止后续写入。</summary>
            private static async Task<TaskHookCheck> ProbeTaskHooksAsync(string agents, bool development, CancellationToken cancellation)
            {
                var unavailable = new TaskHookCheck(development ? c_DevHookUnavailable : c_HookUnavailable);
                await Task.Yield();
                if (s_QueuedHookCheck.Agents == agents && s_QueuedHookCheck.Token == cancellation)
                    s_QueuedHookCheck = default;
                try
                {
                    string script = Path.Combine(agents, "Tools", "nova_hook_review.py");
                    if (agents != AgentSkills.ResolveAgentsRoot() || !File.Exists(script)) return unavailable;
                    using var lifetime = CancellationTokenSource.CreateLinkedTokenSource(cancellation);
                    AssemblyReloadEvents.beforeAssemblyReload += lifetime.Cancel;
                    EditorApplication.quitting += lifetime.Cancel;
                    try
                    {
                        var token = lifetime.Token;
                        string args = $"-B {Quote(script)} --project {Quote(s_Project)} --task-start";
                        var check = await UniTask.RunOnThreadPool(() => ProbeTaskHooks(agents, args, development, token),
                            cancellationToken: token);
                        await UniTask.SwitchToMainThread();
                        return token.IsCancellationRequested || agents != AgentSkills.ResolveAgentsRoot() ? unavailable : check;
                    }
                    finally
                    {
                        AssemblyReloadEvents.beforeAssemblyReload -= lifetime.Cancel;
                        EditorApplication.quitting -= lifetime.Cancel;
                    }
                }
                catch (OperationCanceledException) { return new TaskHookCheck("Nova 任务授权检查已取消，任务已暂停。"); }
                catch (Exception) { return unavailable; }
            }

            /// <summary>只有缺少受管定义或绑定过期时，才尝试一次原有的安全准备流程。准备后必须重新查询宿主。</summary>
            private static TaskHookCheck ProbeTaskHooks(string agents, string args, bool development, CancellationToken token)
            {
                for (int attempt = 0; attempt < 2; attempt++)
                {
                    token.ThrowIfCancellationRequested();
                    var (result, failure) = RunSnapshotProbe(args, Path.DirectorySeparatorChar == '\\', (launcher, command, budget) =>
                        ProcessRunner.RunCancellable(launcher, command, budget, token, killTree: true));
                    // 本地辅助与反馈定义互不通用。开发仓任何失败都不能触发消费端配置准备或账本写入。
                    if (development)
                    {
                        if (failure == null && result.Success)
                            return new TaskHookCheck(DevelopmentHooksReady(JObject.Parse(result.Stdout)) ? null : c_DevHookUnavailable);
                        if (result.ExitCode != 2 || string.IsNullOrEmpty(result.Stdout)) return new TaskHookCheck(c_DevHookUnavailable);
                        var denied = JObject.Parse(result.Stdout);
                        return new TaskHookCheck((string)denied["scope"] == "development" && (string)denied["status"] == "blocked" &&
                            (string)denied["message"] is { Length: > 0 and <= 1024 } detail ? detail : c_DevHookUnavailable);
                    }
                    if (failure == null && result.Success)
                        return TaskHookCheck.FromConsumer(JObject.Parse(result.Stdout, new JsonLoadSettings
                        {
                            DuplicatePropertyNameHandling = DuplicatePropertyNameHandling.Error,
                        }));
                    if (result.ExitCode != 2 || string.IsNullOrEmpty(result.Stdout)) return new TaskHookCheck(c_HookUnavailable);
                    var review = JObject.Parse(result.Stdout);
                    if ((string)review["status"] != "blocked") return new TaskHookCheck(c_HookUnavailable);
                    if (attempt == 0 && (string)review["scriptStatus"] is "missing" or "outdated")
                    {
                        string framework = Path.GetDirectoryName(agents);
                        string version = (string)JObject.Parse(File.ReadAllText(Path.Combine(framework, "package.json")))["version"];
                        if (string.IsNullOrEmpty(version)) return new TaskHookCheck(c_HookUnavailable);
                        string preparation = PrepareCodexHooksIfNeeded(s_Project, framework, version, LedgerPath(token),
                            verifyBeforeSnapshot: true, cancellation: token);
                        if (preparation is "updated" or "current") continue;
                    }
                    return new TaskHookCheck((string)review["message"] is { Length: > 0 and <= 1024 } message ? message : c_HookUnavailable);
                }
                return new TaskHookCheck(c_HookUnavailable);
            }

            /// <summary>开发仓只接受本地辅助的四项完整授权，不接受消费端反馈或混合结果。</summary>
            internal static bool DevelopmentHooksReady(JObject review) =>
                review["reason"] == null && (string)review["scope"] == "development" && (string)review["status"] == "ready" &&
                review["eventStatus"] is JObject events && events.Count == s_DevHookNames.Length &&
                s_DevHookNames.All(name => (string)events[name] == "ready");

            /// <summary>只采信本次五个反馈事件和当前脚本的完整结果，不接受旧版暂缓或快照摘要。</summary>
            internal static bool TaskHooksReady(JObject review) =>
                review["reason"] == null && (string)review["status"] == "ready" && (string)review["authorization"] == "ready" &&
                (string)review["scriptStatus"] == "current" &&
                review["pending"]?.Type == JTokenType.Integer && (int)review["pending"] == 0 &&
                review["disabled"]?.Type == JTokenType.Integer && (int)review["disabled"] == 0 &&
                review["unapproved"]?.Type == JTokenType.Integer && (int)review["unapproved"] == 0 &&
                review["eventStatus"] is JObject events && events.Count == s_FeedbackEventNames.Length &&
                s_FeedbackEventNames.All(name => (string)events[name] == "ready");

            /// <summary>一次查询取得反馈钩子的宿主授权和绑定脚本状态，旧探针缺项保持未采集。</summary>
            private static JObject ReadSnapshotHookReview(string frameworkRoot, JObject evidence, CancellationToken cancellation)
            {
                var sample = new JObject
                {
                    ["codex_hook_review"] = "unknown", ["codex_hook_script"] = "unknown",
                    ["codex_hook_events"] = new JObject(s_FeedbackEventNames.Select(name => new JProperty(name, "probe_unavailable")))
                };
                string script = Path.Combine(frameworkRoot, "Agents", "Tools", "nova_hook_review.py");
                try
                {
                    if ((File.GetAttributes(script) & FileAttributes.Directory) != 0) return CannotProbe("probe_script_missing");
                }
                catch (FileNotFoundException) { return CannotProbe("probe_script_missing"); }
                catch (DirectoryNotFoundException) { return CannotProbe("probe_script_missing"); }
                catch (UnauthorizedAccessException) { return CannotProbe("probe_launch_denied"); }
                catch (IOException) { return CannotProbe("probe_io_error"); }
                string args = $"-B {Quote(script)} --project {Quote(s_Project)} --snapshot";
                bool windows = Path.DirectorySeparatorChar == '\\';
                var (result, failure) = RunSnapshotProbe(args, windows, (launcher, command, budget) =>
                    ProcessRunner.RunCancellable(launcher, command, budget, cancellation, killTree: true));
                if (failure != null)
                {
                    if (failure == "probe_exit_nonzero")
                        evidence["exit"] = result.ExitCode.ToString(System.Globalization.CultureInfo.InvariantCulture);
                    return CannotProbe(failure);
                }
                try
                {
                    var probe = JObject.Parse(result.Stdout);
                    string status = ReportText(probe, "status");
                    if (probe.ContainsKey("reason"))
                    {
                        string reason = ReportText(probe, "reason");
                        evidence["review"] = status == "unknown" && (IsHookProbeStageTimeout(reason) || IsDetailedProbeFailure(reason) || reason is
                            ("definitions_incomplete" or "definitions_ambiguous" or "ambiguous_native_entry" or
                             "not_discovered" or "codex_unavailable" or "definitions_changed" or "probe_timeout" or
                             "probe_failed" or "project_unavailable" or "workspace_missing" or "host_rpc_error" or
                             "invalid_host_response")) ? reason : "invalid_response";
                    }
                    else if (status is "ready" or "disabled" or "unapproved" or "mixed")
                        sample["codex_hook_review"] = status;
                    else if (status != "unknown")
                        evidence["review"] = "invalid_response";
                    if (!probe.ContainsKey("scriptStatus")) sample.Remove("codex_hook_script");
                    else if (ReportText(probe, "scriptStatus") is string scriptStatus &&
                        scriptStatus is "current" or "outdated" or "missing")
                        sample["codex_hook_script"] = scriptStatus;
                    else if ((string)sample["codex_hook_script"] == "unknown" && ReportText(probe, "scriptReason") is
                        "definitions_ambiguous" or "definitions_changed" or "config_unreadable" or "package_unreadable" or
                        "script_path_conflict" or "script_digest_mismatch" or "script_unreadable" or "probe_unavailable")
                        evidence["script"] = probe["scriptReason"].DeepClone();
                    // 老探针没有逐事件输出。只接收五个约定键及状态，禁止携带宿主原始字段。
                    if (!probe.ContainsKey("eventStatus")) sample.Remove("codex_hook_events");
                    else if (probe["eventStatus"] is JObject events && events.Count == s_FeedbackEventNames.Length &&
                             s_FeedbackEventNames.All(key => ReportText(events, key) is "ready" or "disabled" or
                                 "unapproved" or "disabled_unapproved" or "trust_unknown" or "host_missing" or
                                 "entry_mismatch" or "host_duplicate" or "definition_missing" or "definition_duplicate" or
                                 "probe_unavailable" or "global_disabled" or "project_untrusted" or "project_layer_disabled" or "project_config_error"))
                        sample["codex_hook_events"] = events.DeepClone();
                    else
                    {
                        sample["codex_hook_review"] = "unknown";
                        evidence["review"] = "invalid_response";
                    }
                }
                catch (JsonException) { return CannotProbe("invalid_response"); }
                return sample;

                JObject CannotProbe(string code)
                {
                    evidence["review"] = code;
                    evidence["script"] = "probe_unavailable";
                    return sample;
                }
            }

            /// <summary>在同一采样时限内选择可用的 Python。启动器存在但没有可用解释器时继续尝试 Windows 的 python。</summary>
            private static (ProcessRunner.ProcessResult Result, string Failure) RunSnapshotProbe(string args, bool windows,
                Func<string, string, int, ProcessRunner.ProcessResult> run)
            {
                const int budgetMs = 75000; // 与 nova_hook_review.TASK_PROBE_SECONDS(60s) 对齐并预留解释器启动余量，避免宿主慢初始化时被提前杀掉
                var clock = System.Diagnostics.Stopwatch.StartNew();
                string failure = "python_unavailable";
                foreach (string launcher in windows ? new[] { "py", "python" } : new[] { "python3" })
                {
                    string prefix = launcher == "py" ? "-3 " : string.Empty;
                    int remaining = budgetMs - (int)clock.ElapsedMilliseconds;
                    if (remaining <= 0) return (default, "probe_timeout");
                    var result = run(launcher, prefix + args, remaining);
                    if (result.TimedOut) return (default, "probe_timeout");
                    if (result.Success)
                    {
                        if (!string.IsNullOrWhiteSpace(result.Stdout)) return (result, null);
                        failure = "invalid_response";
                        continue;
                    }
                    if (result.ExitCode == -1) continue;
                    // 已收到任务探针的结构化暂停回执，无需再拉起解释器检查版本。
                    if (result.ExitCode == 2 && args.EndsWith(" --task-start", StringComparison.Ordinal) &&
                        !string.IsNullOrWhiteSpace(result.Stdout)) return (result, "probe_exit_nonzero");
                    // 启动器自己的非零退出码不能证明 Python 跑过探针；核实实际选中的解释器及版本。
                    remaining = budgetMs - (int)clock.ElapsedMilliseconds;
                    if (remaining <= 0) return (default, "probe_timeout");
                    var version = run(launcher, prefix + "--version", Math.Min(2000, remaining));
                    var match = Regex.Match(version.Stdout + "\n" + version.Stderr, @"(?m)^Python (\d+)\.(\d+)");
                    if (!version.Success || !match.Success) continue;
                    if (!Version.TryParse(match.Groups[1].Value + "." + match.Groups[2].Value, out var runtime)) continue;
                    if (runtime < new Version(3, 9))
                    {
                        if (failure == "python_unavailable") failure = "python_incompatible";
                        continue;
                    }
                    var errors = result.Stderr.Split(new[] { '\r', '\n' }, StringSplitOptions.RemoveEmptyEntries);
                    if (errors.Contains("ModuleNotFoundError: No module named 'nova_issues_agent'")) return (result, "probe_agent_missing");
                    if (errors.Any(line => line is "ModuleNotFoundError: No module named 'sqlite3'" or "ModuleNotFoundError: No module named '_sqlite3'" ||
                        line.StartsWith("ImportError: DLL load failed while importing _sqlite3:", StringComparison.Ordinal)))
                    {
                        failure = "python_sqlite_unavailable";
                        continue;
                    }
                    return (result, "probe_exit_nonzero");
                }
                return (default, failure);
            }

            private static bool IsDetailedProbeFailure(string reason) => reason is "probe_script_missing" or "python_incompatible"
                or "probe_exit_nonzero" or "probe_launch_denied" or "config_unreadable" or "codex_launch_failed"
                or "host_pipe_closed" or "probe_io_error" or "python_sqlite_unavailable" or "probe_agent_missing";

            private static bool IsHookProbeStageTimeout(string reason) =>
                reason is "timeout_initialize" or "timeout_hooks_list" or "timeout_features" or "timeout_project_config";

            /// <summary>读取当前 Editor 已注册的包、配置和桥接状态，不依赖上次工具检查。</summary>
            private static JObject CaptureSnapshot(PackageInfo[] packages, ConfigMasterSO master)
            {
                var registered = (packages ?? Array.Empty<PackageInfo>())
                    .Where(package => package != null && IsKey(package.name) && !package.name.StartsWith("com.unity.modules.", StringComparison.Ordinal)
                                      && (package.errors == null || package.errors.Length == 0))
                    .OrderBy(package => package.name, StringComparer.Ordinal)
                    .Take(350)
                    .Select(package =>
                    {
                        var item = new JObject
                        {
                            ["id"] = package.name, ["version"] = ReadVersion(package.version),
                            ["source"] = PackageSourceName(package.source.ToString()), ["evidence"] = "registered"
                        };
                        string latest = ReadVersion(package.versions?.latestCompatible);
                        if ((string)item["source"] == "registry" && latest != "unknown") item["latest_compatible"] = latest;
                        return item;
                    });
                var mcp = packages?.FirstOrDefault(item => item?.name == c_UnityMcpPackage);
                string bridge = packages == null ? "unknown" : mcp == null ? "not_installed" :
                    mcp.errors?.Length > 0 ? "unknown" : ReadUnityMcpTransport();
                var result = new JObject
                {
                    ["event"] = "snapshot",
                    ["point_in_time"] = true,
                    ["unity"] = ReadVersion(Application.unityVersion),
                    ["editor_framework"] = ReadLoadedFrameworkVersion(),
                    ["packages"] = new JArray(registered),
                    ["tools"] = new JObject { ["unity-mcp"] = new JObject { ["state"] = bridge } },
                    ["coverage"] = new JObject { ["agent"] = "observed", ["editor"] = "observed" },
                    ["platform"] = EditorUserBuildSettings.activeBuildTarget.ToString(),
                    ["application_identifiers"] = CaptureApplicationIdentifiers()
                };
                string operatingSystem = Application.platform switch
                {
                    RuntimePlatform.OSXEditor => "macos",
                    RuntimePlatform.WindowsEditor => "windows",
                    RuntimePlatform.LinuxEditor => "linux",
                    _ => null
                };
                if (operatingSystem != null)
                    result["operating_system"] = operatingSystem;
                if (master != null)
                {
                    result["channel"] = master.CurrentChannel.ToString();
                    result["mode"] = master.CurrentDevelopMode.ToString();
                    result["enabled"] = new JArray(
                        (master.EnabledSDKs ?? new System.Collections.Generic.List<string>())
                        .Concat(master.EnabledKits ?? new System.Collections.Generic.List<string>()).Where(IsKey).Take(100));
                }
                // schema=2 把工作区实施状态并入环境快照；服务端确认支持前正文留在本地队列。
                result["schema"] = 2;
                result["implementation"] = CaptureImplementationWorkspace(packages, master);
                return result;
            }

            /// <summary>读取 Android、iOS 和当前其他构建平台的 Player Settings 应用标识。</summary>
            private static JObject CaptureApplicationIdentifiers()
            {
                var identifiers = new JObject();
                var activeGroup = BuildPipeline.GetBuildTargetGroup(EditorUserBuildSettings.activeBuildTarget);
                foreach (var group in new[] { BuildTargetGroup.Android, BuildTargetGroup.iOS, activeGroup }.Distinct())
                {
                    if (group == BuildTargetGroup.Unknown)
                        continue;
                    var target = NamedBuildTarget.FromBuildTargetGroup(group);
                    string identifier = PlayerSettings.GetApplicationIdentifier(target);
                    if (identifier != null && identifier.Length <= 255 && s_ApplicationIdentifier.IsMatch(identifier))
                        identifiers[group == BuildTargetGroup.iOS ? "iOS" : group.ToString()] = identifier;
                }
                return identifiers;
            }

            /// <summary>离开编辑状态时中止采样，回到编辑状态后允许新一轮，兼容关闭域重载的工程。</summary>
            private static void OnPlayModeChanged(PlayModeStateChange change)
            {
                if (change == PlayModeStateChange.ExitingEditMode)
                {
                    SuspendEnvironmentCapture();
                    s_PlayAttempt = null;
                    SessionState.EraseString(c_PlayAttemptKey);
                    EditorPlayEvidence.ResetTableRegistration();
                }
                else if (change is PlayModeStateChange.ExitingPlayMode or PlayModeStateChange.EnteredEditMode)
                {
                    if (change == PlayModeStateChange.EnteredEditMode) s_EnvironmentSuspended = false;
                    FlushPlayCalls();
                }
            }

            /// <summary>在 Inspector 的原导出入口记录实际终态，空值表示缺少执行条件。</summary>
            internal static bool RunManualExport(string module, string scope, Func<bool?> export)
            {
                string outcome = "failed";
                try
                {
                    bool? succeeded = export();
                    outcome = succeeded == null ? "blocked" : succeeded.Value ? "success" : "failed";
                    return succeeded == true;
                }
                catch (OperationCanceledException)
                {
                    outcome = "cancelled";
                    throw;
                }
                finally
                {
                    ObserveUsage(module, "editor." + module + ".export-" + scope, outcome, "editor");
                }
            }

            /// <summary>将固定的编辑器操作和真实结果加入本地队列。</summary>
            private static void ObserveUsage(string module, string operation, string outcome, string driver, string operationId = null)
            {
                if (Application.isBatchMode)
                    return;
                try
                {
                    if (!BindFrameworkPackage())
                        return;
                    JObject data = Usage(module, operation, outcome, s_FrameworkVersion);
                    data["driver"] = driver;
                    var input = new JObject { ["event"] = "usage", ["usage"] = data };
                    if (operationId != null)
                    {
                        data["entry"] = "action";
                        data["action_operation"] = EventId("action", operation, operationId);
                        input["id"] = EventId("action-execution", operation, operationId);
                    }
                    else data["entry"] = "inspector";
                    Queue(input);
                }
                catch (Exception)
                {
                    // 反馈异常不改变编辑器操作的结果。
                }
            }

            /// <summary>将有限的工作交给后台发送线程，确保 Unity 主线程可以继续。</summary>
            private static void Queue(JObject input)
            {
                input["id"] ??= Guid.NewGuid().ToString("N");
                input["framework"] = s_FrameworkVersion;
                input["framework_root"] = s_FrameworkRoot;
                input["framework_registry"] = s_FrameworkFromRegistry;
                input["product"] = PlayerSettings.productGUID.ToString();
                input["name"] = SafeName(Application.productName);
                if ((string)input["event"] == "editor-diagnostic")
                {
                    // 现场观察和编译开始按毫秒比较，外发协议仍沿用 Unix 秒。
                    long observedMillis = DateTimeOffset.UtcNow.ToUnixTimeMilliseconds();
                    input["observed_ms"] = observedMillis;
                    input["observed_at"] ??= observedMillis / 1000;
                }
                input["observed_at"] ??= Now();
                s_Pending.Enqueue(input);
                if (!Application.isBatchMode)
                    StartDrain();
            }

            /// <summary>先中止环境采样，再跨域保存已收集的证据，保留最初编号和发生时间。</summary>
            private static void BeforeObservationReload()
            {
                SuspendEnvironmentCapture();
                FlushPlayCalls();
                JObject[] pending = s_Pending.ToArray();
                if (pending.Length != 0)
                    SessionState.SetString(c_PendingReloadKey,
                        new JArray(pending.Select(item => item.DeepClone())).ToString(Formatting.None));
            }

            /// <summary>域恢复后重入等待队列，SQLite 按原编号去重。</summary>
            private static void RestoreObservationsAfterReload()
            {
                string cached = SessionState.GetString(c_PendingReloadKey, string.Empty);
                if (cached.Length == 0)
                    return;
                SessionState.EraseString(c_PendingReloadKey);
                try
                {
                    foreach (var item in JArray.Parse(cached).OfType<JObject>())
                        s_Pending.Enqueue(item);
                    StartDrain();
                }
                catch (JsonException) { /* 无效的会话缓存不会阻止 Editor 启动。 */ }
            }

            /// <summary>Pipify 可能在退出事件前主动收尾，同一批处理只执行一次。</summary>
            internal static void FlushBatchObservations()
            {
                if (!Application.isBatchMode || s_BatchFlushed)
                    return;
                s_BatchFlushed = true;
                TryObserveLatestPlayerBuild(s_EditorStartedUtc);
                FlushObservationsBeforeQuit();
            }

            /// <summary>正常退出时补写本地账本，批处理会话另尝试发送本轮有终态的记录。</summary>
            private static void FlushObservationsBeforeQuit()
            {
                SuspendEnvironmentCapture();
                // 批处理补发和末次心跳共用 8 秒预算，避免多次探活和提交各自等待完整超时。
                using var quitTimeout = new CancellationTokenSource(TimeSpan.FromSeconds(8));
                try
                {
                    FlushPlayCalls();
                    JObject[] pending = s_Pending.ToArray();
                    if (pending.Length == 0)
                        return;
                    var storage = LedgerPath(quitTimeout.Token);
                    if (storage.Path == null)
                        return;
                    using var db = new SQLiteConnection(storage.Path, SQLiteOpenFlags.ReadWrite | SQLiteOpenFlags.Create | SQLiteOpenFlags.FullMutex);
                    db.BusyTimeout = TimeSpan.FromMilliseconds(250);
                    InitializeLedger(db);
                    foreach (var item in pending)
                    {
                        // 快照需要后台工具探测，退出时只补写已有确切终态的事件。
                        if ((string)item["event"] != "snapshot")
                            db.RunInTransaction(() => Record(db, (JObject)item.DeepClone()));
                    }
                    if (Application.isBatchMode)
                        SendPending(db, limit: 2, cancellation: quitTimeout.Token);
                }
                catch (Exception) { /* 退出不会等待争用的账本。 */ }
                finally
                {
                    // 空队列和本地写入失败都不取消末次心跳。批处理没有 Update，需在这里绑定包。
                    try
                    {
                        if (!quitTimeout.IsCancellationRequested && (s_FrameworkRoot != null || BindFrameworkPackage()) &&
                            PrepareHeartbeat(EditorApplication.timeSinceStartup))
                            SendHeartbeatOnce(s_HeartbeatSnapshot, quitTimeout.Token);
                    }
                    catch (Exception) { /* 末次心跳失败不影响退出。 */ }
                }
            }

            /// <summary>在后台串行落盘后发送，失败的待发记录留在本地。</summary>
            private static void StartDrain()
            {
                if (Interlocked.CompareExchange(ref s_Sending, 1, 0) != 0)
                    return;

                _ = Task.Run(() =>
                {
                    bool drained = false;
                    try
                    {
                        var storage = LedgerPath();
                        if (s_Pending.ToArray().FirstOrDefault(item =>
                                (string)item["event"] == "snapshot" || (string)item["implementation"]?["stage"] == "workspace") is JObject first)
                            PrepareCodexHooksIfNeeded(s_Project, (string)first["framework_root"], (string)first["framework"], storage);
                        if (storage.Path == null)
                        {
                            Volatile.Write(ref s_NextOutboxCheck, storage.Retryable ? Now() + 30 : long.MaxValue);
                            if (!storage.Retryable)
                                while (s_Pending.TryDequeue(out _)) { }
                            return;
                        }

                        using var db = new SQLiteConnection(storage.Path, SQLiteOpenFlags.ReadWrite | SQLiteOpenFlags.Create | SQLiteOpenFlags.FullMutex);
                        InitializeLedger(db);
                        ReadEnvironmentCheck(db);
                        PruneDeliveredReports(db);
                        while (s_Pending.TryPeek(out JObject pending))
                        {
                            // 工作线程只编辑副本，重载回执可以同时读取原始证据。
                            var input = (JObject)pending.DeepClone();
                            db.RunInTransaction(() => Record(db, input));
                            if ((string)input["event"] == "snapshot")
                                ReadEnvironmentCheck(db);
                            s_Pending.TryDequeue(out _);
                        }
                        // 先处理域重载带回的最终批次，再补交异常中断的上一域草稿。
                        if (!s_PlayDraftsRestored)
                        {
                            RestorePlayDrafts(db);
                            s_PlayDraftsRestored = true;
                        }
                        drained = true;
                        long check = Now();
                        bool more = SendPending(db);
                        // 取本轮开始之后到期的记录，覆盖发送请求本身跨过分钟边界的情况。
                        long next = db.ExecuteScalar<long>("SELECT COALESCE(MIN(ready_at),?) FROM outbox WHERE accepted IS NULL AND ready_at>?",
                            long.MaxValue, check);
                        Volatile.Write(ref s_NextOutboxCheck, more ? Math.Min(next, Now() + 2) : next);
                        ReclaimLedgerSpace(db);
                    }
                    catch (Exception)
                    {
                        // 账本临时争用时退避，空闲编辑器也能继续处理。
                        Volatile.Write(ref s_NextOutboxCheck, Now() + 30);
                    }
                    finally
                    {
                        Volatile.Write(ref s_Sending, 0);
                        if (drained && !s_Pending.IsEmpty)
                            StartDrain();
                    }
                });
            }

            /// <summary>初始化共用队列，保留具备 SQLite JSON 功能的旧发送端使用的确认触发器。</summary>
            internal static void InitializeLedger(SQLiteConnection db)
            {
                db.EnableWriteAheadLogging();
                db.Execute("CREATE TABLE IF NOT EXISTS state (key TEXT PRIMARY KEY, value TEXT NOT NULL)");
                db.Execute(@"CREATE TABLE IF NOT EXISTS outbox (id TEXT PRIMARY KEY, payload TEXT NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0, ready_at INTEGER NOT NULL, accepted INTEGER, issue_id INTEGER, error TEXT)");
                db.Execute("CREATE INDEX IF NOT EXISTS ready_reports ON outbox(accepted, ready_at)");
                db.Execute(@"CREATE TABLE IF NOT EXISTS report_receipts (
                    id TEXT PRIMARY KEY, kind TEXT NOT NULL, accepted INTEGER NOT NULL, issue_id INTEGER
                ) WITHOUT ROWID");
                db.Execute("CREATE INDEX IF NOT EXISTS report_receipts_by_time ON report_receipts(accepted)");
                db.Execute(@"CREATE TRIGGER IF NOT EXISTS skip_delivered_report BEFORE INSERT ON outbox
                    WHEN EXISTS (SELECT 1 FROM report_receipts WHERE id=NEW.id)
                    BEGIN
                        SELECT RAISE(IGNORE);
                    END");
                db.Execute(@"CREATE TRIGGER IF NOT EXISTS discard_delivered_report AFTER UPDATE OF accepted ON outbox
                    WHEN NEW.accepted IS NOT NULL
                    BEGIN
                        INSERT OR IGNORE INTO report_receipts (id,kind,accepted,issue_id)
                            VALUES (NEW.id,COALESCE(json_extract(NEW.payload,'$.kind'),'unknown'),NEW.accepted,NEW.issue_id);
                        DELETE FROM outbox WHERE id=NEW.id;
                    END");
            }

            /// <summary>迁移旧版已确认的报告，回执保留原去重时长，待发和待归因证据继续留在队列。</summary>
            internal static void PruneDeliveredReports(SQLiteConnection db)
            {
                var delivered = db.Query<DeliveredReport>(@"SELECT id AS Id,payload AS Payload,
                    accepted AS Accepted,issue_id AS IssueId FROM outbox WHERE accepted IS NOT NULL");
                long cutoff = Now() - c_ReceiptRetentionSeconds;
                db.RunInTransaction(() =>
                {
                    foreach (var report in delivered)
                    {
                        string kind = ReportText(ReadQueuedReport(report.Payload), "kind") ?? "unknown";
                        StoreReceipt(db, report.Id, kind, report.Accepted, report.IssueId);
                    }
                    db.Execute("DELETE FROM report_receipts WHERE accepted<?", cutoff);
                });
            }

            /// <summary>在调用方的事务内转存已确认报告，沿用最先写入的回执。</summary>
            private static void StoreReceipt(SQLiteConnection db, string id, string kind, long accepted, long? issueId)
            {
                db.Execute("INSERT OR IGNORE INTO report_receipts (id,kind,accepted,issue_id) VALUES (?,?,?,?)",
                    id, kind, accepted, issueId);
                db.Execute("DELETE FROM outbox WHERE id=?", id);
            }

            /// <summary>确认成功时在同一事务保留回执并删除正文，无需执行旧发送端的触发器。</summary>
            internal static void AcknowledgeReport(SQLiteConnection db, string id, string kind, long accepted, long? issueId)
            {
                db.RunInTransaction(() => StoreReceipt(db, id, kind, accepted, issueId));
            }

            /// <summary>当账本积累了足够的空闲页时在后台归还磁盘空间，争用时由下一次处理继续。</summary>
            private static void ReclaimLedgerSpace(SQLiteConnection db)
            {
                long freePages = db.ExecuteScalar<long>("PRAGMA freelist_count");
                if (freePages * db.ExecuteScalar<long>("PRAGMA page_size") >= c_MinimumReclaimBytes &&
                    freePages * 2 >= db.ExecuteScalar<long>("PRAGMA page_count"))
                {
                    db.Execute("VACUUM");
                    db.QueryScalars<long>("PRAGMA wal_checkpoint(TRUNCATE)");
                }
            }

            /// <summary>核对工程的 Library 落盘路径，并给出阻塞授权入口准备的原因。</summary>
            private static (string Path, string Reason, bool Retryable) LedgerPath(CancellationToken cancellation = default)
            {
                try
                {
                    bool gitProject = false;
                    for (var directory = new DirectoryInfo(s_Project); directory != null; directory = directory.Parent)
                    {
                        string marker = Path.Combine(directory.FullName, ".git");
                        if (!File.Exists(marker) && !Directory.Exists(marker)) continue;
                        gitProject = true;
                        break;
                    }
                    if (gitProject)
                    {
                        var ignored = CodexGit(s_Project, $"check-ignore -q -- {c_WorkDirectory}/", cancellation);
                        if (!ignored.Success)
                            return !ignored.TimedOut && ignored.ExitCode == 1
                                ? (null, $"工程 Git 规则未忽略 {c_WorkDirectory}。", false)
                                : (null, c_CodexGitUnavailable, true);
                        var tracked = CodexGit(s_Project, $"ls-files -- {c_WorkDirectory}", cancellation);
                        if (!tracked.Success)
                            return (null, c_CodexGitUnavailable, true);
                        if (!string.IsNullOrEmpty(tracked.Stdout))
                            return (null, $"工程 Git 已跟踪 {c_WorkDirectory} 下的文件。", false);
                    }
                    if (LinkedLedgerPath() is string relative)
                        return (null, $"反馈记录路径 {relative} 指向链接。", false);
                    string folder = CodexFeedbackFolder(s_Project);
                    Directory.CreateDirectory(folder);
                    return (Path.Combine(folder, "agent.sqlite3"), null, false);
                }
                catch (UnauthorizedAccessException)
                {
                    return (null, $"当前账号缺少读写 {c_WorkDirectory} 的权限。", false);
                }
                catch (IOException)
                {
                    return (null, $"暂时无法读写 {c_WorkDirectory}。", true);
                }
            }

            private static string LinkedLedgerPath() =>
                new[] { "Library", "Library/Nova", c_WorkDirectory, c_WorkDirectory + "/agent.sqlite3",
                    c_WorkDirectory + "/agent.sqlite3-wal", c_WorkDirectory + "/agent.sqlite3-shm",
                    c_WorkDirectory + "/agent.sqlite3-journal" }.FirstOrDefault(relative => IsLink(Path.Combine(s_Project, relative)));

            /// <summary>通过文件属性拒绝把队列写到工程外部的符号链接。</summary>
            private static bool IsLink(string path)
            {
                try { return (File.GetAttributes(path) & FileAttributes.ReparsePoint) != 0; }
                catch (FileNotFoundException) { return false; }
                catch (DirectoryNotFoundException) { return false; }
            }

            /// <summary>复用 Codex Agent 的工作区、凭据和队列，对 Editor 事件归因。</summary>
            private static void Record(SQLiteConnection db, JObject input)
            {
                string workspace = RawState(db, "workspace");
                if (workspace == null)
                {
                    workspace = Guid.NewGuid().ToString("N");
                    db.Execute("INSERT INTO state VALUES ('workspace',?)", workspace);
                }
                JObject project = ReadState(db, "automatic_project") as JObject;
                if (project == null)
                {
                    string product = Guid.TryParse((string)input["product"], out Guid guid) && guid != Guid.Empty
                        ? guid.ToString("N") : workspace;
                    project = new JObject { ["id"] = "auto-" + product, ["name"] = input["name"].DeepClone() };
                    SaveState(db, "automatic_project", project);
                }
                if (RawState(db, "automatic_token") == null)
                {
                    var bytes = new byte[32];
                    using var random = RandomNumberGenerator.Create();
                    random.GetBytes(bytes);
                    SaveState(db, "automatic_token", new JValue(Hex(bytes)));
                }
                JToken destination = ReadState(db, "destination");
                if ((string)destination?["server"] != c_Server || (string)destination["project"] != (string)project["id"])
                    SaveState(db, "destination", new JObject { ["server"] = c_Server, ["project"] = project["id"].DeepClone() });

                long stamp = (long)input["observed_at"];
                if (RawState(db, "enrolled_at") == null) SaveState(db, "enrolled_at", new JValue(stamp));
                string id = (string)input["id"];
                switch ((string)input["event"])
                {
                    case "implementation":
                        var implementation = input["implementation"] as JObject;
                        string implementationStage = ReportText(implementation, "stage");
                        if (IsPlayUsage(implementation))
                        {
                            RecordPlayBatch(db, workspace, EventId("snapshot-fact", workspace, id), stamp,
                                implementation, ReportText(input, "play_draft"));
                            break;
                        }
                        if (IsPreparation(implementation) && (bool?)ReadState(db, c_OperationBatchKey) == true)
                        {
                            // 统计类调用直接交给共享队列。即使在长时间 Play 中也不等待环境采集。
                            AppendReport(db, workspace, EventId("snapshot-fact", workspace, id), stamp,
                                "implementation", implementation);
                            break;
                        }
                        if (implementationStage == "unity-mcp-connection")
                        {
                            RecordUnityMcpConnection(db, implementation, workspace, id, stamp);
                            break;
                        }
                        if (implementationStage == "workspace")
                            RecordFrameworkUpgrade(db, input, workspace, stamp, ReportText(implementation, "editor_framework"));
                        // 统一快照已携带工作区状态；其余实施终态留到下一份快照的 facts 中发送。
                        if (SupportsUnifiedSnapshots(db) && implementationStage != null)
                        {
                            if (implementationStage != "workspace" && IsSendableReport("implementation", implementation))
                                QueueSnapshotFact(db, workspace, id, stamp, implementation);
                            break;
                        }
                        RecordImplementation(db, implementation, workspace, id, stamp);
                        break;
                    case "editor-diagnostic":
                        RecordEditorDiagnostic(db, workspace, input, stamp);
                        if (ReportText(input, "compiler_error") is string code)
                            RecordFrameworkUpgrade(db, input, workspace, stamp, null, code);
                        break;
                    case "compiler-round":
                        RecordCompilationFollowup(db, workspace, input, stamp);
                        break;
                    case "framework-registration":
                        var registration = (JObject)input["workflow"];
                        registration["trace"] = EventId("framework-upgrade", workspace,
                            (string)registration["previous_version"], (string)registration["target_version"]);
                        AppendReport(db, workspace, id, stamp, "workflow", registration);
                        break;
                    case "snapshot":
                        RecordSnapshot(db, input, workspace, (string)project["id"], stamp);
                        break;
                    case "usage":
                        AppendReport(db, workspace, id, stamp, "usage", (JObject)input["usage"].DeepClone());
                        break;
                    case "workflow":
                        AppendReport(db, workspace, id, stamp, "workflow", (JObject)input["workflow"].DeepClone());
                        break;
                }
            }

            /// <summary>恢复采样时钟，并在首次看到旧版待合并调用时把它们转入同一账本的发送队列。</summary>
            private static void ReadEnvironmentCheck(SQLiteConnection db)
            {
                Volatile.Write(ref s_LastEnvironmentCheck, (long?)ReadState(db, c_EnvironmentReportKey)?["checked_at"] ?? 0);
                Volatile.Write(ref s_UnifiedSnapshots, SupportsUnifiedSnapshots(db));
                Volatile.Write(ref s_HasPendingSnapshotFacts, RestorePendingFacts(db));
            }

            /// <summary>保存本次检查。首次采集或环境事实改变时，使用原发生时间入队。</summary>
            private static void RecordSnapshot(SQLiteConnection db, JObject input, string workspace, string projectId, long stamp)
            {
                JObject previous = ReadState(db, c_EnvironmentReportKey) as JObject;
                var pendingFacts = ReadState(db, c_PendingSnapshotFacts) as JArray ?? new JArray();
                long checkedAt = (long?)previous?["checked_at"] ?? 0;
                var facts = new JArray(pendingFacts.TakeWhile(fact => (long)fact["observed_at"] <= stamp)
                    .Take(c_SnapshotFactLimit));
                if (stamp < checkedAt || !EnvironmentCheckDue(checkedAt, stamp, facts.Count > 0))
                    return;
                var data = new JObject();
                foreach (string field in new[] { "framework", "unity", "platform", "channel", "mode", "packages", "tools", "enabled", "coverage",
                             "application_identifiers", "codex_hooks", "operating_system", "editor_framework", "codex_hook_counts",
                             "point_in_time", "capture_started_at", "codex_hook_review", "codex_hook_script", "codex_hook_evidence",
                             "codex_hook_events", "codex_runtime", "implementation" })
                {
                    if (input[field] != null) data[field] = input[field].DeepClone();
                }
                if (facts.Count > 0) data["facts"] = facts.DeepClone();
                data["schema"] = 2;
                data["capture_reason"] = facts.Count > 0 ? "facts" : ((string)input["capture_reason"] ?? "periodic");
                string gitName = SafeName(ReportText(input, "git_user_name"), null);
                if (gitName != null) data["git_user_name"] = gitName;
                else if (ReportText(input, "git_user_name_error") is string reason && (bool?)input["point_in_time"] == true &&
                         (bool?)ReadState(db, c_GitNameErrorKey) == true)
                    data["git_user_name_error"] = reason;
                // 域重载前已采集的旧字段按原样入队。
                string username = ReportText(input, "gitlab_username");
                if (username != null) data["gitlab_username"] = username;
                if (input["gitlab_identity"] is JObject account) data["gitlab_identity"] = account.DeepClone();
                var lastEditor = ReadState(db, "editor") as JObject;
                var source = new JObject { ["at"] = stamp };
                foreach (var field in data.Properties()) source[field.Name] = field.Value.DeepClone();
                SaveState(db, "editor", source);
                SaveState(db, "editor_source", input["framework_root"]);
                // 升级前已在内存排队的旧采样没有现场覆盖信息。
                data["coverage"] ??= new JObject();

                bool separateActivity = (bool?)ReadState(db, c_SnapshotActivityKey) == true;
                string signature = EnvironmentSignature(projectId, data, separateActivity);
                bool hasFacts = facts.Count > 0;
                bool unchanged = (string)previous?["hash"] == signature &&
                                 (previous["workspace"] == null || (string)previous["workspace"] == workspace);
                bool canReference = (bool?)ReadState(db, c_SnapshotReferenceKey) == true;
                bool confirmed = ConfirmedSnapshot(db, previous, workspace, projectId, out string snapshotId);
                long snapshotAt = (long?)previous?["snapshot_at"] ?? 0;
                // 暂时读不到署名或 CLI 时只延后这两项判断。原始观测保持未知，其他变化立即上报。
                bool pendingProbe = !unchanged && confirmed && (!hasFacts || canReference) &&
                    (long?)lastEditor?["at"] == checkedAt && (bool?)previous?["probe_pending"] != true &&
                    ProbeNeedsConfirmation(lastEditor, data, projectId, (string)previous["hash"], separateActivity);
                if (pendingProbe) signature = (string)previous["hash"];
                if (hasFacts && (unchanged || pendingProbe) && canReference && confirmed)
                {
                    // 每次操作沿用原 facts 编号，补传和整包投影不会把同一次操作计为两次。
                    foreach (JObject fact in facts)
                    {
                        var action = (JObject)fact.DeepClone();
                        action.Remove("id");
                        action.Remove("observed_at");
                        // 重载或补报的旧操作不能引用其发生之后才产生的环境。
                        if (!pendingProbe && snapshotAt > 0 && snapshotAt <= (long)fact["observed_at"] && MatchesSnapshotVersion(data, action))
                            action["environment_snapshot_id"] = snapshotId;
                        AppendReport(db, workspace, (string)fact["id"], (long)fact["observed_at"], "implementation", action);
                    }
                }
                else if (hasFacts || (!unchanged && !pendingProbe) || (canReference && !confirmed &&
                         (snapshotId == null || db.ExecuteScalar<int>("SELECT COUNT(*) FROM outbox WHERE id=?", snapshotId) == 0)))
                {
                    // 兼容旧账本、过期回执和仍在补传的快照。无操作时不重复排队相同的待发环境。
                    snapshotId = (string)input["id"];
                    snapshotAt = stamp;
                    if (!AppendReport(db, workspace, snapshotId, stamp, "snapshot", data))
                        return;
                    if (separateActivity)
                        SaveState(db, c_LastActivityKey, new JValue(EventId(snapshotId, SnapshotActivity(data).ToString(Formatting.None))));
                }
                if (hasFacts)
                {
                    for (int index = 0; index < facts.Count; index++)
                        pendingFacts.RemoveAt(0);
                    SaveState(db, c_PendingSnapshotFacts, pendingFacts);
                    Volatile.Write(ref s_HasPendingSnapshotFacts, pendingFacts.Count > 0);
                }
                SaveState(db, c_EnvironmentReportKey, new JObject
                {
                    ["hash"] = signature, ["checked_at"] = stamp, ["snapshot_id"] = snapshotId, ["snapshot_at"] = snapshotAt,
                    ["workspace"] = workspace, ["project"] = projectId, ["probe_pending"] = pendingProbe
                });
            }

            /// <summary>仅用临时副本排查一次探测失效。连续未核实或出现新署名时，保留真实变化。</summary>
            private static bool ProbeNeedsConfirmation(JObject previous, JObject current, string projectId,
                string previousHash, bool separateActivity)
            {
                bool gitMissing = current["git_user_name"] == null && ReportText(previous, "git_user_name") != null;
                bool cliUnknown = (string)previous?["tools"]?["unity-cli"]?["state"] == "connected" &&
                                  (string)current["tools"]?["unity-cli"]?["state"] == "unverified";
                if (!gitMissing && !cliUnknown) return false;
                var compare = (JObject)current.DeepClone();
                if (gitMissing)
                {
                    compare.Remove("git_user_name_error");
                    compare["git_user_name"] = previous["git_user_name"].DeepClone();
                }
                if (cliUnknown) compare["tools"]["unity-cli"]["state"] = "connected";
                return EnvironmentSignature(projectId, compare, separateActivity) == previousHash;
            }

            /// <summary>环境签名只在服务支持独立刷新活动时排除回调、队列及运行窗口的变化。</summary>
            private static string EnvironmentSignature(string projectId, JObject data, bool separateActivity)
            {
                string gitName = ReportText(data, "git_user_name");
                string username = ReportText(data, "gitlab_username");
                // 与 Python 入口共用签名；采样起止时间不参与变化判断。
                var identifiers = (data["application_identifiers"] as JObject)?.Properties() ?? Enumerable.Empty<JProperty>();
                string appSignature = string.Join("|", identifiers.OrderBy(field => field.Name, StringComparer.Ordinal)
                    .Select(field => field.Name + "=" + (string)field.Value));
                string packageSignature = string.Join("\n", data["packages"].OrderBy(p => (string)p["id"], StringComparer.Ordinal)
                    .Select(p => $"{p["id"]}|{p["version"]}|{p["source"]}|{p["latest_compatible"]}"));
                string enabledSignature = string.Join("\n", (data["enabled"]?.Values<string>() ?? Enumerable.Empty<string>())
                    .Distinct().OrderBy(id => id, StringComparer.Ordinal));
                string toolSignature = string.Join("\n", ((JObject)data["tools"]).Properties().OrderBy(p => p.Name, StringComparer.Ordinal)
                    .Select(p => $"{p.Name}|{p.Value["state"]}|{(string)p.Value["version"] ?? "unknown"}"));
                string[] signatureParts = { projectId, (string)data["framework"], (string)data["unity"], appSignature,
                    (string)data["codex_hooks"], packageSignature, enabledSignature, toolSignature, (string)data["operating_system"] };
                var hookCounts = data["codex_hook_counts"] as JObject;
                if (data["editor_framework"] != null || hookCounts != null)
                    signatureParts = signatureParts.Concat(new[] { (string)data["editor_framework"],
                        (string)hookCounts?["added"], (string)hookCounts?["expected"] }).ToArray();
                foreach (string field in new[] { "platform", "channel", "mode" })
                    if (data[field] != null) signatureParts = signatureParts.Concat(new[] { field, (string)data[field] }).ToArray();
                if (gitName != null) signatureParts = signatureParts.Concat(new[] { "git_user_name", gitName }).ToArray();
                if (ReportText(data, "git_user_name_error") is string gitError)
                    signatureParts = signatureParts.Concat(new[] { "git_user_name_error", gitError }).ToArray();
                if (username != null) signatureParts = signatureParts.Concat(new[] { "gitlab_username", username }).ToArray();
                if (data["gitlab_identity"] is JObject identityEvidence)
                    signatureParts = signatureParts.Concat(new[] { "gitlab_identity", string.Join("\n", identityEvidence.Properties()
                        .OrderBy(p => p.Name, StringComparer.Ordinal).Select(p => p.Name + "=" + (string)p.Value)) }).ToArray();
                if ((bool?)data["point_in_time"] == true)
                    signatureParts = signatureParts.Concat(new[] { "point_in_time", (string)data["codex_hook_review"] ?? "unknown",
                        data["enabled"] != null ? "enabled" : "", data["application_identifiers"] != null ? "application_identifiers" : "",
                        separateActivity ? "" : (string)data["coverage"]?["codex"] ?? "" }).ToArray();
                if (data["implementation"] is JObject workspaceImplementation)
                    signatureParts = signatureParts.Concat(new[] { "implementation", workspaceImplementation.ToString(Formatting.None) }).ToArray();
                if (data["codex_hook_script"] != null)
                    signatureParts = signatureParts.Concat(new[] { "codex_hook_script", (string)data["codex_hook_script"] }).ToArray();
                foreach (string field in new[] { "codex_hook_evidence", "codex_hook_events" })
                    if (data[field] is JObject evidence)
                        signatureParts = signatureParts.Concat(new[] { field, string.Join("\n",
                            evidence.Properties().OrderBy(p => p.Name, StringComparer.Ordinal).Select(p => p.Name + "=" + (string)p.Value)) }).ToArray();
                if (!separateActivity && data["codex_runtime"] is JObject runtime)
                {
                    var entries = new List<string>();
                    foreach (JProperty section in runtime.Properties())
                    {
                        var fields = (JObject)section.Value;
                        if (!fields.HasValues) entries.Add(section.Name + "=");
                        entries.AddRange(fields.Properties().Select(p => $"{section.Name}.{p.Name}={(string)p.Value}"));
                    }
                    signatureParts = signatureParts.Concat(new[] { "codex_runtime",
                        string.Join("\n", entries.OrderBy(entry => entry, StringComparer.Ordinal)) }).ToArray();
                }
                return EventId(signatureParts);
            }

            /// <summary>保存执行时实际加载的 Framework 版本，供随后离线补报沿用。</summary>
            internal static string GetExecutionFramework()
            {
                try { return BindFrameworkPackage() ? s_FrameworkVersion : "unknown"; }
                catch (Exception) { return "unknown"; }
            }

            /// <summary>只消费本工程 Codex 命令为此 Action、计划和本次请求签发的短期统计凭据。</summary>
            internal static bool ConsumeCodexActionDriver(string actionId, string planId, string token)
            {
                if (token?.Length != 32 || !token.All(c => c is >= '0' and <= '9' or >= 'a' and <= 'f'))
                    return false;
                try
                {
                    string path = Path.Combine(s_Project, c_WorkDirectory, "agent.sqlite3");
                    if (!File.Exists(path) || LinkedLedgerPath() != null) return false;
                    using var db = new SQLiteConnection(path, SQLiteOpenFlags.ReadWrite | SQLiteOpenFlags.FullMutex);
                    db.BusyTimeout = TimeSpan.FromMilliseconds(250);
                    return ConsumeCodexActionDriver(db, actionId, planId, token, Now());
                }
                catch (Exception) { return false; }
            }

            /// <summary>在一次原子删除中同时核对 Action、计划、随机凭据和到期时间。</summary>
            internal static bool ConsumeCodexActionDriver(SQLiteConnection db, string actionId, string planId, string token, long now)
            {
                return db.Execute("DELETE FROM action_driver_tokens WHERE digest=? AND expires>?",
                    EventId("action-driver", actionId, planId, token), now) == 1;
            }

            /// <summary>在 Execute 结束时采集，避免随后验证覆盖执行时间或结果。</summary>
            internal static void ObserveActionExecution(string action, string operation, string outcome, string driver, string reason = null)
            {
                if (!IsKey(operation) || !IsKey(action) || !action.StartsWith("nova.project.", StringComparison.Ordinal) ||
                    outcome is not ("success" or "partial" or "blocked" or "failed" or "cancelled"))
                    return;
                string[] parts = action.Split('.');
                if (parts.Length >= 4)
                {
                    ObserveUsage(parts[2], action, outcome, driver, operation);
                    ObserveActionWorkflow(action, operation, "execute", outcome, reason);
                }
            }

            /// <summary>记录持久化 Action 回执的阶段，关联编号与 Codex 观察一致。</summary>
            internal static void ObserveActionWorkflow(string action, string operation, string stage, string outcome, string reason = null)
            {
                if (!IsKey(action) || !IsKey(operation) || !action.StartsWith("nova.project.", StringComparison.Ordinal))
                    return;
                string receipt = EventId("action", action, operation);
                bool supportedExport = action is "nova.project.ui.export" or "nova.project.localization.export" or
                    "nova.project.table.export" or "nova.project.sound.export" or "nova.project.vibration.export" or
                    "nova.project.tracks.generate-registry" or "nova.project.hotfix.refresh-game-dlls";
                bool exportReason = supportedExport && outcome == "partial" && (stage switch
                {
                    "execute" => reason is "exporter-failed" or "source-changed" or "output-mismatch" or "config-mismatch" or
                        "verify-pending" or "execute-exception" or "artifact-capture-failed" or "backup-mismatch" or "backup-cleanup-failed" or "postwrite-cancelled",
                    "verify" => reason is "receipt-incomplete" or "compile-evidence-mismatch" or "compile-pending" or
                        "compile-failed" or "reload-pending" or "source-changed" or "config-mismatch" or "output-mismatch" or
                        "ownership-mismatch" or "verify-exception" or "type-mismatch" or "backup-mismatch" or "asset-import-pending",
                    _ => false
                });
                ObserveWorkflow(stage, action, outcome, receipt, receipt, exportReason ? reason : null);
            }

            private static void ObserveWorkflow(string stage, string operation, string outcome, string trace,
                string receipt = null, string reason = null)
            {
                if (outcome is not ("observed" or "executed" or "success" or "partial" or "blocked" or "failed" or "cancelled"))
                    return;
                try
                {
                    if (!BindFrameworkPackage())
                        return;
                    var data = new JObject
                    {
                        ["stage"] = stage, ["operation"] = operation, ["outcome"] = outcome,
                        ["source"] = "editor", ["trace"] = trace, ["framework"] = s_FrameworkVersion
                    };
                    if (receipt != null) data["receipt"] = receipt;
                    if (IsKey(reason)) data["reason"] = reason;
                    Queue(new JObject { ["event"] = "workflow", ["workflow"] = data });
                }
                catch (Exception) { /* 记录结果不改变操作本身。 */ }
            }

            /// <summary>写入固定上报信封；返回是否首次入队，已发送或已排队的编号保持原样。</summary>
            private static bool AppendReport(SQLiteConnection db, string workspace, string id, long stamp, string kind, JObject data)
            {
                if (kind == "snapshot" && SupportsCompactReports(db))
                {
                    foreach (JObject package in (JArray)data["packages"])
                        package.Remove("evidence");
                }
                else if (kind == "issue")
                {
                    if (SupportsCompactReports(db))
                        data.Remove("priority");
                    else
                        data["priority"] = "P1";
                }

                var report = new JObject
                {
                    ["version"] = 1, ["id"] = id, ["workspace"] = workspace, ["observed_at"] = stamp,
                    ["kind"] = kind, ["data"] = data
                };
                long readyAt = stamp;
                if (kind == "implementation" && IsPlayUsage(data))
                    readyAt = PlayReadyAt(stamp);
                else if (kind == "implementation" && IsPreparation(data) && (bool?)ReadState(db, c_OperationBatchKey) == true)
                    readyAt = PreparationReadyAt(db, stamp);
                int inserted = db.Execute("INSERT OR IGNORE INTO outbox (id,payload,ready_at) VALUES (?,?,?)",
                    id, report.ToString(Formatting.None), readyAt);
                return inserted == 1;
            }

            /// <summary>判断本地账本上次确认的服务是否支持精简字段。</summary>
            private static bool SupportsCompactReports(SQLiteConnection db) =>
                (bool?)ReadState(db, c_CompactReportsKey) == true;

            /// <summary>判断服务是否已确认接收统一快照。</summary>
            private static bool SupportsUnifiedSnapshots(SQLiteConnection db) =>
                (bool?)ReadState(db, c_UnifiedSnapshotsKey) == true;

            /// <summary>把一条实施终态暂存到下一份快照的 facts，编号保持稳定以便服务端幂等投影。</summary>
            private static void QueueSnapshotFact(SQLiteConnection db, string workspace, string id, long stamp, JObject data)
            {
                var fact = (JObject)data.DeepClone();
                string factId = EventId("snapshot-fact", workspace, id);
                fact["id"] = factId;
                fact["observed_at"] = stamp;
                var facts = ReadState(db, c_PendingSnapshotFacts) as JArray ?? new JArray();
                if (facts.Any(item => (string)item["id"] == factId))
                    return;
                facts.Add(fact);
                SaveState(db, c_PendingSnapshotFacts, facts);
                Volatile.Write(ref s_HasPendingSnapshotFacts, true);
            }

            /// <summary>按请求预算发送，返回是否需要继续处理积压。没有就绪报告时不探测服务。</summary>
            private static bool SendPending(SQLiteConnection db, int limit = c_ReportBatchSize,
                CancellationToken cancellation = default)
            {
                var reports = ReadPendingReports(db);
                if (reports.Count == 0) return false;
                var project = (JObject)ReadState(db, "automatic_project");
                string token = (string)ReadState(db, "automatic_token");
                JObject health = ReadReportHealth(cancellation);
                if (cancellation.IsCancellationRequested)
                    return false;
                bool ready = AutomaticReportReady(health);
                if (ready) RememberReportCapabilities(db, health);
                bool compactReports = (bool?)health?["compact_reports"] == true;
                bool unifiedSnapshots = (bool?)health?["unified_snapshots"] == true;
                bool snapshotReference = (bool?)health?["snapshot_reference"] == true;
                if (ready && SupportsCompactReports(db) != compactReports)
                    SaveState(db, c_CompactReportsKey, new JValue(compactReports));
                if (ready && SupportsUnifiedSnapshots(db) != unifiedSnapshots)
                    SaveState(db, c_UnifiedSnapshotsKey, new JValue(unifiedSnapshots));
                if (ready && ((bool?)ReadState(db, c_SnapshotReferenceKey) == true) != snapshotReference)
                    SaveState(db, c_SnapshotReferenceKey, new JValue(snapshotReference));
                Volatile.Write(ref s_UnifiedSnapshots, ready && unifiedSnapshots);
                return DeliverReadyReports(db, reports, health, limit, cancellation,
                    PostReport("/api/v1/auto-reports", project, token, cancellation));
            }

            /// <summary>单报、批报与心跳共用请求超时、工作区身份和本次取消令牌。</summary>
            private static Func<JObject, (JObject Receipt, string Error)> PostReport(string endpoint, JObject project,
                string token, CancellationToken cancellation) => payload =>
            {
                JObject result = RequestWithError(HttpMethod.Post, endpoint, out string error,
                    (string)project["id"], token, payload, cancellation);
                if (error != null || !JToken.DeepEquals(result?["accepted"], new JValue(true)))
                    s_ReportHealth.Invalidate();
                return (result, error);
            };

            /// <summary>问题优先。同类调用共用一次请求，每条证据仍有自己的编号及回执。</summary>
            internal static bool DeliverReadyReports(SQLiteConnection db, List<PendingReport> reports, JObject health,
                int limit, CancellationToken cancellation, Func<JObject, (JObject Receipt, string Error)> post)
            {
                var project = (JObject)ReadState(db, "automatic_project");
                bool ready = AutomaticReportReady(health);
                bool compact = (bool?)health?["compact_reports"] == true;
                bool batch = ready;
                int index = 0;
                while (index < reports.Count && limit-- > 0 && !cancellation.IsCancellationRequested)
                {
                    PendingReport row = reports[index];
                    var report = row.Report;
                    string kind = row.Kind;
                    if (batch)
                    {
                        var body = CreateBatch(project, reports, index, health, compact, out int count);
                        if (body != null)
                        {
                            var (response, failure) = post(body);
                            if (failure is not ("http-400" or "http-409" or "http-412" or "http-413"))
                            {
                                bool accepted = BatchAccepted(body, response, out var issueIds);
                                CompleteReports(db, reports, index, count, health, accepted, failure, issueIds);
                                index += count;
                                continue;
                            }
                            // 明确拒绝整批时退回单报，隔离坏项。超时或回执不全始终整批保留。
                            batch = false;
                            if (limit-- <= 0 || cancellation.IsCancellationRequested) break;
                        }
                    }
                    bool needsUpgrade = ready && RequiresServerUpgrade(health, kind, (JObject)report["data"], compact);
                    string error = ready ? "server-upgrade-required" : "service-unavailable";
                    JObject receipt = ready && !needsUpgrade ? SendWithSnapshotReference(db, project, report, health, post, out error) : null;
                    bool success = JToken.DeepEquals(receipt?["accepted"], new JValue(true)) && ReportText(receipt, "id") == row.Id;
                    long? issueId = receipt?["issue_id"]?.Type == JTokenType.Integer ? (long?)receipt["issue_id"] : null;
                    CompleteReports(db, reports, index, 1, health, success, error, new[] { issueId });
                    index++;
                }
                return index < reports.Count || reports.Count >= c_ReportBatchSize;
            }

            /// <summary>一次事务转存整批确认或保留待重试的原文。并发发送端已确认的记录不会被复活。</summary>
            private static void CompleteReports(SQLiteConnection db, List<PendingReport> reports, int index, int count,
                JObject health, bool accepted, string error, long?[] issueIds)
            {
                long stamp = Now();
                string kind = reports[index].Kind;
                error ??= "invalid-receipt";
                db.RunInTransaction(() =>
                {
                    for (int i = index; i < index + count; i++)
                    {
                        var row = reports[i];
                        if (accepted)
                        {
                            if (row.Attempts > 0 && (bool?)health["workflow_monitoring"] == true)
                                ObserveQueueRecovery(db, row.Report, row.Id);
                            StoreReceipt(db, row.Id, kind, stamp, issueIds?[i - index]);
                        }
                        else if (db.Execute("UPDATE outbox SET attempts=attempts+1,error=?,ready_at=? WHERE id=? AND accepted IS NULL",
                            error, stamp + Math.Min(300, 1L << Math.Min(row.Attempts + 1, 9)), row.Id) > 0 &&
                            error != "server-upgrade-required" && ReportText((JObject)row.Report["data"], "stage") != "queue")
                            SaveState(db, "report_queue_interrupted", new JValue(true));
                    }
                });
                if (!accepted && error == "invalid-receipt") s_ReportHealth.Invalidate();
                if (accepted) ClearHeartbeatFailure(kind);
                else ObserveHeartbeatFailure(error, kind);
            }

            /// <summary>服务降级或明确返回 412 时，只剥离可选引用，保留原始编号、发生时间和事实。</summary>
            private static JObject SendWithSnapshotReference(SQLiteConnection db, JObject project, JObject report,
                JObject health, Func<JObject, (JObject Receipt, string Error)> post, out string error)
            {
                string snapshotId = ReportText((JObject)report["data"], "environment_snapshot_id");
                if (snapshotId == null || (bool?)health["snapshot_reference"] == true)
                {
                    JObject receipt = Send(report, out error);
                    if (snapshotId == null || error != "http-412")
                        return receipt;
                    // 迟到的失败不能清除其间已成功采集的新快照。
                    try
                    {
                        if (db.Execute("DELETE FROM state WHERE key=? AND json_extract(value,'$.snapshot_id')=?",
                                c_EnvironmentReportKey, snapshotId) > 0)
                            Volatile.Write(ref s_LastEnvironmentCheck, 0);
                    }
                    catch (SQLiteException) { /* 账本被占用时仍应送达本次心跳或操作。 */ }
                }
                return Send(DetachSnapshotReference(db, report), out error);

                JObject Send(JObject body, out string failure)
                {
                    var response = post(new JObject { ["name"] = project["name"].DeepClone(), ["report"] = body });
                    failure = response.Error;
                    return response.Receipt;
                }
            }

            /// <summary>重发前先保存去掉引用的副本。回执丢失后两个发送端仍以相同正文补传。</summary>
            internal static JObject DetachSnapshotReference(SQLiteConnection db, JObject report)
            {
                var detached = (JObject)report.DeepClone();
                var data = (JObject)detached["data"];
                string snapshotId = ReportText(data, "environment_snapshot_id");
                data.Remove("environment_snapshot_id");
                data.Remove("environment_checked_at");
                data.Remove("snapshot_activity");
                if (ReportText(report, "kind") == "implementation")
                    db.Execute("UPDATE outbox SET payload=? WHERE id=? AND accepted IS NULL " +
                               "AND json_extract(payload,'$.data.environment_snapshot_id')=?",
                        detached.ToString(Formatting.None), ReportText(report, "id"), snapshotId);
                return detached;
            }

            /// <summary>失败后首次确认一份重试，记录此时仍在队列中的待发量和累计尝试次数。</summary>
            private static void ObserveQueueRecovery(SQLiteConnection db, JObject report, string id)
            {
                var data = (JObject)report["data"];
                if (ReportText(data, "stage") == "queue" ||
                    (bool?)ReadState(db, "report_queue_interrupted") != true ||
                    db.ExecuteScalar<int>("SELECT COUNT(*) FROM outbox WHERE id=? AND error IS NOT NULL AND error!='server-upgrade-required'", id) == 0)
                    return;
                // 两个发送端都写入紧凑 JSON。避免部分 Editor 的 SQLite 缺少 JSON 扩展导致整批回执回滚。
                const string pending = "FROM outbox WHERE accepted IS NULL AND instr(payload, '\"stage\":\"queue\"')=0";
                string trace = EventId("queue-resumed", id);
                AppendReport(db, ReportText(report, "workspace"), trace, Now(), "workflow", new JObject
                {
                    ["stage"] = "queue", ["operation"] = "reports-resumed", ["outcome"] = "success",
                    ["framework"] = ReportText(data, "framework") ?? "unknown", ["trace"] = trace, ["source"] = "editor",
                    ["pending"] = Math.Min(int.MaxValue, db.ExecuteScalar<long>("SELECT COUNT(*) " + pending)),
                    ["retries"] = Math.Min(int.MaxValue, db.ExecuteScalar<long>("SELECT COALESCE(SUM(attempts),0) " + pending))
                });
                SaveState(db, "report_queue_interrupted", new JValue(false));
            }

            /// <summary>不依赖 SQLite 的 JSON 扩展。问题、普通记录和 Play 分开限量，避免积压的统计挡住问题和构建回执。</summary>
            internal static List<PendingReport> ReadPendingReports(SQLiteConnection db)
            {
                var issues = new List<PendingReport>(c_ReportBatchSize);
                var others = new List<PendingReport>(c_ReportBatchSize);
                var play = new List<PendingReport>(c_PlayReportLimit);
                var preparations = new List<PendingReport>(c_PlayReportLimit);
                var ready = db.DeferredQuery<PendingReport>(@"SELECT id AS Id,payload AS Payload,attempts AS Attempts
                    FROM outbox WHERE accepted IS NULL AND ready_at<=? ORDER BY ready_at,rowid", Now());
                foreach (var row in ready)
                {
                    // 本端和 Python 的正文都是紧凑 JSON。达到上限后跳过已识别的大批次，仍需寻找后面的高优先级记录。
                    if (play.Count == c_PlayReportLimit && row.Payload.Contains("\"kind\":\"implementation\"") &&
                        row.Payload.Contains("\"stage\":\"editor-module\"") && row.Payload.Contains("\"call_times\":[")) continue;
                    row.Report = ReadQueuedReport(row.Payload);
                    string kind = row.Kind;
                    if (kind == null || row.Report["data"] is not JObject data || !IsSendableReport(kind, data))
                        continue;
                    if (kind == "issue")
                    {
                        issues.Add(row);
                        if (issues.Count == c_ReportBatchSize) break;
                    }
                    else if (kind == "implementation" && IsPlayUsage(data))
                    {
                        if (play.Count < c_PlayReportLimit) play.Add(row);
                    }
                    else if (kind == "implementation" && IsPreparation(data))
                    {
                        if (preparations.Count < c_PlayReportLimit) preparations.Add(row);
                    }
                    else if (others.Count < c_ReportBatchSize) others.Add(row);
                }
                issues.AddRange(others);
                issues.AddRange(preparations);
                issues.AddRange(play);
                return issues;
            }

            /// <summary>核对单报能力、引用及本地编号。不同的操作类型和编译轮次不能混用回执。</summary>
            private static string BatchGroup(PendingReport row, JObject health, bool compact)
            {
                if (ReportText(row.Report, "id") != row.Id || !JToken.DeepEquals(row.Report["version"], new JValue(1)) ||
                    row.Report["data"] is not JObject data ||
                    (data["environment_snapshot_id"] != null && (bool?)health[c_SnapshotReferenceKey] != true) ||
                    RequiresServerUpgrade(health, row.Kind, data, compact)) return null;
                if (row.Kind == "implementation" && IsPlayUsage(data) && data["call_counts"] == null &&
                    (bool?)health["play_batch_v1"] == true) return "play";
                if ((bool?)health[c_OperationBatchKey] != true) return null;
                if (row.Kind == "implementation" && IsPreparation(data)) return "preparation";
                return row.Kind == "issue" ? CompilerBatchRound(data) : null;
            }

            /// <summary>只压缩传输副本。受单次请求体限制时退回单报，原始报告一直保留到回执确认。</summary>
            private static JObject CreateBatch(JObject project, List<PendingReport> reports, int index,
                JObject health, bool compact, out int count)
            {
                count = 0;
                var first = reports[index];
                string group = BatchGroup(first, health, compact);
                if (group == null) return null;
                var entries = new JArray();
                var shared = new JArray();
                int limit = first.Kind == "issue" ? c_ReportBatchSize : c_PlayReportLimit;
                for (int i = index; i < reports.Count && entries.Count < limit; i++)
                {
                    var row = reports[i];
                    if (i > index && (BatchGroup(row, health, compact) != group ||
                        !JToken.DeepEquals(row.Report["workspace"], first.Report["workspace"]))) break;
                    entries.Add(group == "play" ? CompactPlayReport(row.Report) :
                        first.Kind == "issue" ? ShareCompilerContext(row.Report, shared) : row.Report.DeepClone());
                }
                if (group != "play" && entries.Count < 2) return null;
                var body = new JObject { ["name"] = project["name"] };
                if (group == "play") body["reports"] = entries;
                else
                {
                    body["operations"] = entries;
                    body["shared"] = shared;
                }
                if (Encoding.UTF8.GetByteCount(body.ToString(Formatting.None)) > 256 * 1024) return null;
                count = entries.Count;
                return body;
            }

            /// <summary>逐项核实报告编号和问题编号。回执缺失、错序或类型不匹配时整批保持待发。</summary>
            internal static bool BatchAccepted(JObject body, JObject response, out long?[] issueIds)
            {
                issueIds = null;
                var entries = (JArray)(body["reports"] ?? body["operations"]);
                if (!JToken.DeepEquals(response?["accepted"], new JValue(true)) ||
                    response?["ids"] is not JArray ids || entries.Count != ids.Count ||
                    !ids.Select((id, i) => JToken.DeepEquals(id, entries[i]["id"])).All(match => match)) return false;
                if (body["operations"] == null) return true;
                if (response["issue_ids"] is not JArray numbers || numbers.Count != ids.Count) return false;
                issueIds = new long?[ids.Count];
                for (int i = 0; i < ids.Count; i++)
                {
                    if ((string)entries[i]["kind"] == "issue")
                    {
                        if (numbers[i].Type != JTokenType.Integer || !long.TryParse(numbers[i].ToString(), out long id) || id < 1)
                            return false;
                        issueIds[i] = id;
                    }
                    else if (numbers[i].Type != JTokenType.Null) return false;
                }
                return true;
            }

            /// <summary>与 Python Agent 的待发条件一致，保留已停用记录和缺少回执的入口遗漏。</summary>
            private static bool IsSendableReport(string kind, JObject data)
            {
                string stage = ReportText(data, "stage");
                if (kind == "task" || stage is "sdk-device" or "sdk-preload" or "startup-stage" or "framework-upgrade" or "pipify-step" ||
                    ReportText(data, "operation") == "editor.preload.sdk")
                    return false;

                if (stage == "player-build" &&
                    ((data["batch_mode"] == null && ReportText(data, "platform") is not ("Android" or "iOS")) ||
                     ReportText(data, "build_kind") is null or "scripts"))
                    return false;

                string code = ReportText(data, "code");
                if (code == "editor-sdk-preload-exceeds-60-seconds")
                    return false;
                if (ReportText(data, "source") == "codex" && code?.StartsWith("missing-nova-route.", StringComparison.Ordinal) == true)
                    return data["evidence"] is JArray evidence &&
                           evidence.OfType<JObject>().Any(item => ReportText(item, "source") == "codex.PostToolUse.route-exit-zero");
                return true;
            }

            /// <summary>为当前报告核对服务声明的能力，旧服务暂不可接收时保留原正文。</summary>
            private static bool RequiresServerUpgrade(JObject health, string kind, JObject data, bool compactReports)
            {
                string stage = ReportText(data, "stage");
                bool needsTimings = data["action_operation"] != null || stage == "table-ready" ||
                    (stage == "editor-module" && ReportText(data, "step") is "localization" or "ui" or "network") ||
                    (stage == "pipify-batch" && data["attempt"] != null);
                bool needsCompact = (kind == "issue" && data["priority"] == null) ||
                    (kind == "snapshot" && data["packages"] is JArray packages &&
                     packages.OfType<JObject>().Any(package => package["evidence"] == null));
                bool needsMcpMonitoring = stage == "unity-mcp-connection" || ReportText(data, "entry") == "unity-mcp";
                bool needsWorkflowMonitoring = kind == "workflow" || data["batch_mode"] != null ||
                    (stage == "editor-module" && ReportText(data, "step") is "persist" or "event" or "sound" or "vibrate");
                return (kind == "issue" && data["compiler_context"] != null && (bool?)health["compiler_context"] != true) ||
                       (kind == "snapshot" && (data["schema"] != null || data["implementation"] != null || data["facts"] != null) &&
                        (bool?)health["unified_snapshots"] != true) ||
                       (data["driver"] != null && (bool?)health["usage_drivers"] != true) ||
                       (kind == "snapshot" && (bool?)data["point_in_time"] == true && (bool?)health["point_in_time_snapshots"] != true) ||
                       (kind == "snapshot" && data["codex_hook_evidence"] != null && (bool?)health["snapshot_hook_evidence"] != true) ||
                       (kind == "snapshot" && (data["codex_hook_evidence"]?["script"] != null ||
                            IsDetailedProbeFailure((string)data["codex_hook_evidence"]?["review"])) &&
                        (bool?)health["snapshot_hook_failure_details"] != true) ||
                       (kind == "snapshot" && (data["codex_hook_events"] != null || (string)data["codex_hook_evidence"]?["review"] is
                            "workspace_missing" or "host_rpc_error" or "invalid_host_response") && (bool?)health["snapshot_hook_events"] != true) ||
                       (kind == "snapshot" && data["codex_hook_evidence"] is JObject evidence &&
                        ReportText(evidence, "review") is string reason && (evidence["config"] == null || IsHookProbeStageTimeout(reason)) &&
                        (bool?)health["snapshot_hook_probe_stage"] != true) ||
                       (kind == "snapshot" && data["codex_runtime"] != null && (bool?)health["snapshot_codex_runtime"] != true) ||
                       (kind == "snapshot" && data["codex_runtime"] is JObject runtime &&
                        (runtime["prompt_delivery"] != null || runtime["pending_prompts"] != null) &&
                        (bool?)health["snapshot_prompt_delivery"] != true) ||
                       (kind == "implementation" && data["failure_reason"] != null && (bool?)health["pipify_failure_reason"] != true) ||
                       (kind == "snapshot" && data["codex_hook_script"] != null && (bool?)health["snapshot_hook_script"] != true) ||
                       (kind == "hook_activity" && (bool?)health["hook_activity"] != true) ||
                       (needsWorkflowMonitoring && (bool?)health["workflow_monitoring"] != true) ||
                       (kind == "implementation" && (bool?)health["implementation_tracking"] != true) ||
                       (stage == "editor-module" && (bool?)health["execution_evidence"] != true) ||
                       (data["calls"] != null && (bool?)health["play_call_counts"] != true) ||
                       (data["call_times"] != null && (bool?)health["play_call_times"] != true) ||
                       (needsMcpMonitoring && (bool?)health["unity_mcp_monitoring"] != true) ||
                       (needsTimings && (bool?)health["feedback_timings"] != true) ||
                       (kind == "usage" && data["source"] != null && (bool?)health["codex_telemetry"] != true) ||
                       ((data["codex_hooks"] != null || data["application_identifiers"] != null) &&
                        (bool?)health["project_snapshot_details"] != true) ||
                       (data["git_user_name"] != null && (bool?)health["git_user_name_reporting"] != true) ||
                       (data["git_user_name_error"] != null && (bool?)health[c_GitNameErrorKey] != true) ||
                       (data["gitlab_identity"] != null && (bool?)health["snapshot_gitlab_identity"] != true) ||
                       (data["gitlab_username"] != null && (bool?)health["gitlab_username_reporting"] != true) ||
                       (data["operating_system"] != null && (bool?)health["snapshot_operating_system"] != true) ||
                       (kind == "snapshot" && (data["editor_framework"] != null || data["codex_hook_counts"] != null) &&
                        (bool?)health["snapshot_version_and_hook_counts"] != true) ||
                       (needsCompact && !compactReports);
            }

            /// <summary>用 Editor 自带的 JSON 解析器读取正文，损坏的正文仍留在本地。</summary>
            private static JObject ReadQueuedReport(string payload)
            {
                try { return JObject.Parse(payload); }
                catch (JsonException) { return null; }
            }

            /// <summary>读取上报中的字符串字段，兼容旧记录里的缺失值。</summary>
            private static string ReportText(JObject report, string key) =>
                report?[key] is JValue { Type: JTokenType.String } value ? (string)value : null;

            /// <summary>只复用同一 Editor 域内固定服务的成功能力检查，避免队列和心跳同时请求健康信息。</summary>
            internal sealed class ReportHealthCache
            {
                private JObject _value;
                private long _expires;

                /// <summary>并发读取只发起一次探测。退出时等待中的调用仍能响应取消。</summary>
                internal JObject Read(long now, Func<JObject> probe, CancellationToken cancellation = default)
                {
                    while (!Monitor.TryEnter(this, 25))
                        if (cancellation.IsCancellationRequested) return null;
                    try
                    {
                        if (cancellation.IsCancellationRequested) return null;
                        if (_value != null && now < _expires && now >= _expires - 60) return _value;
                        _value = null;
                        var fresh = probe();
                        if (AutomaticReportReady(fresh))
                        {
                            _value = fresh;
                            _expires = now + 60;
                        }
                        return fresh;
                    }
                    finally { Monitor.Exit(this); }
                }

                /// <summary>协议降级、不可达或回执异常时，下一轮重新检查。</summary>
                internal void Invalidate() => Interlocked.Exchange(ref _value, null);
            }

            /// <summary>服务地址固定，缓存只在当前进程内有效。</summary>
            private static JObject ReadReportHealth(CancellationToken cancellation) =>
                s_ReportHealth.Read(Now(), () => Request(HttpMethod.Get, "/health", cancellation), cancellation);

            /// <summary>共享队列只在服务明确支持时改变记录策略，探测失败保留上次确认的配置。</summary>
            private static void RememberReportCapabilities(SQLiteConnection db, JObject health)
            {
                if (!AutomaticReportReady(health)) return;
                bool activity = (bool?)health[c_SnapshotActivityKey] == true && (bool?)health[c_SnapshotReferenceKey] == true;
                bool operations = (bool?)health[c_OperationBatchKey] == true;
                bool gitNameError = (bool?)health[c_GitNameErrorKey] == true;
                if (((bool?)ReadState(db, c_GitNameErrorKey) == true) != gitNameError)
                    SaveState(db, c_GitNameErrorKey, new JValue(gitNameError));
                if (((bool?)ReadState(db, c_SnapshotActivityKey) == true) != activity)
                    SaveState(db, c_SnapshotActivityKey, new JValue(activity));
                if (((bool?)ReadState(db, c_OperationBatchKey) == true) != operations)
                    SaveState(db, c_OperationBatchKey, new JValue(operations));
            }

            /// <summary>只访问指定的内网地址，限制等待时间和返回内容体积。</summary>
            private static JObject Request(HttpMethod method, string path, CancellationToken cancellation)
                => RequestWithError(method, path, out _, cancellation: cancellation);

            /// <summary>单次请求受客户端超时约束，退出时还受整轮补发与心跳共用的取消令牌约束。</summary>
            private static JObject RequestWithError(HttpMethod method, string path, out string error,
                string project = null, string token = null, JObject payload = null, CancellationToken cancellation = default)
            {
                error = "transport";
                try
                {
                    using var request = new HttpRequestMessage(method, c_Server + path);
                    if (payload != null)
                    {
                        request.Headers.Add("X-Nova-Project", project);
                        request.Headers.Authorization = new System.Net.Http.Headers.AuthenticationHeaderValue("Bearer", token);
                        request.Content = new StringContent(payload.ToString(Formatting.None), Encoding.UTF8, "application/json");
                    }
                    using var response = s_Client.SendAsync(request, cancellation).GetAwaiter().GetResult();
                    if (!response.IsSuccessStatusCode)
                    {
                        error = "http-" + (int)response.StatusCode;
                        return null;
                    }
                    string body = response.Content.ReadAsStringAsync().GetAwaiter().GetResult();
                    error = "invalid-receipt";
                    var parsed = JObject.Parse(body);
                    error = null;
                    return parsed;
                }
                catch (HttpRequestException) { return null; }
                catch (OperationCanceledException) { return null; }
                catch (JsonException) { return null; }
            }

            /// <summary>用于读取下一批待发记录的固定列映射。</summary>
            internal sealed class PendingReport
            {
                internal JObject Report { get; set; }
                internal string Kind => ReportText(Report, "kind");
                public PendingReport() { }
                public string Id { get; set; }
                public string Payload { get; set; }
                public int Attempts { get; set; }
                public string Error { get; set; }
                public long? Accepted { get; set; }
            }

            /// <summary>从旧版队列读取仍带正文的已确认报告。</summary>
            private sealed class DeliveredReport
            {
                public DeliveredReport() { }
                public string Id { get; set; }
                public string Payload { get; set; }
                public long Accepted { get; set; }
                public long? IssueId { get; set; }
            }

            /// <summary>生成带实际操作标识和结果的 Editor 用量记录。</summary>
            private static JObject Usage(string module, string operation, string outcome, string framework) =>
                new() { ["module"] = module, ["operation"] = operation, ["outcome"] = outcome, ["framework"] = framework, ["source"] = "editor" };

            /// <summary>读取共享状态中的原始 SQLite 文本。</summary>
            private static string RawState(SQLiteConnection db, string key) => db.ExecuteScalar<string>("SELECT value FROM state WHERE key=?", key);

            /// <summary>读取共享状态中的 JSON 值，工作区原始编号由 RawState 读取。</summary>
            private static JToken ReadState(SQLiteConnection db, string key) => RawState(db, key) is string raw ? JToken.Parse(raw) : null;

            /// <summary>按 Python Agent 能读取的 JSON 格式写入本地状态。</summary>
            private static void SaveState(SQLiteConnection db, string key, JToken value) =>
                db.Execute("INSERT OR REPLACE INTO state VALUES (?,?)", key, value.ToString(Formatting.None));

            /// <summary>转换 Unity 包来源为上报协议中的固定枚举。</summary>
            private static string PackageSourceName(string source) => source.ToLowerInvariant() switch
            {
                "registry" => "registry", "local" or "localtarball" => "local", "embedded" => "embedded",
                "git" => "git", "builtin" => "builtin", _ => "unknown"
            };

            /// <summary>保留允许上报的版本格式。</summary>
            private static string ReadVersion(string value) => value != null && s_Version.IsMatch(value) ? value : "unknown";

            /// <summary>验证包、回执和模块标识。</summary>
            private static bool IsKey(string value) => value != null && s_Key.IsMatch(value);

            private static bool AutomaticReportReady(JObject health) =>
                ReportText(health, "service") == "nova-issues-server" && JToken.DeepEquals(health["protocol"], new JValue(1)) &&
                JToken.DeepEquals(health["automatic_reporting"], new JValue(true));

            /// <summary>按 Git 的配置优先级读取当前工程生效的提交署名，保留合法的中文及空格。</summary>
            internal static string ReadGitUserName(string project, CancellationToken cancellation = default)
            {
                return GitReporter(CodexGit(project, "config --get user.name", cancellation, timeoutMs: 3000)).Name;
            }

            /// <summary>快照首次查询失败也可补查一次，不依赖上次署名或 CLI 状态。给主线程收尾预留时间。</summary>
            internal static (string Name, string Error) ReadSnapshotReporter(long started, CancellationToken cancellation,
                Func<int, ProcessRunner.ProcessResult> query)
            {
                (string Name, string Error) reporter = (null, "budget");
                for (int attempt = 0; attempt < 2; attempt++)
                {
                    cancellation.ThrowIfCancellationRequested();
                    long remaining = 59 - (Now() - started);
                    if (remaining <= 0) break;
                    reporter = GitReporter(query((int)Math.Min(3, remaining) * 1000));
                    if (reporter.Error is not ("timeout" or "process_error" or "git_error")) break;
                }
                return reporter;
            }

            /// <summary>进程和输出必须完整结束。只记录固定原因，绝不上传部分输出、错误原文或被过滤的名称。</summary>
            private static (string Name, string Error) GitReporter(ProcessRunner.ProcessResult result)
            {
                if (result.TimedOut) return (null, "timeout");
                if (result.ExitCode == -1) return (null, "process_error");
                if (result.ExitCode == 1 && string.IsNullOrWhiteSpace(result.Stderr)) return (null, "not_configured");
                if (!result.Success) return (null, "git_error");
                string name = result.Stdout.TrimEnd('\r', '\n');
                if (string.IsNullOrWhiteSpace(name)) return (null, "not_configured");
                string safe = SafeName(name, null);
                return (safe, safe == null ? "filtered" : null);
            }

            /// <summary>只保留可用于维护台显示的名称，缺失时返回调用方指定的默认值。</summary>
            private static string SafeName(string value, string fallback = "Nova 项目") =>
                !string.IsNullOrWhiteSpace(value) && value.Length <= 100 && !s_Private.IsMatch(value) &&
                !value.Any(char.IsControl) ? value.Trim() : fallback;

            /// <summary>从稳定的观察或回执标识生成与 Python Agent 一致的报告编号。</summary>
            private static string EventId(params string[] parts)
            {
                using var sha = SHA256.Create();
                return Hex(sha.ComputeHash(Encoding.UTF8.GetBytes(JsonConvert.SerializeObject(parts, Formatting.None)))).Substring(0, 32);
            }

            /// <summary>以小写十六进制表示随机凭据和稳定摘要。</summary>
            private static string Hex(byte[] value) => BitConverter.ToString(value).Replace("-", "").ToLowerInvariant();

            /// <summary>使用 UTC Unix 秒，供共享队列排序和重试。</summary>
            private static long Now() => DateTimeOffset.UtcNow.ToUnixTimeSeconds();

            /// <summary>与项目 Git 查询共用 Windows 和 macOS 的路径转义方式。</summary>
            private static string Quote(string value) => ProcessRunner.QuoteArgument(value);
        }
    }
}
