/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  EditorUtil.AgentSkills.ToolchainValidation.cs
 * author:    taoye
 * created:   2026/10/26
 * descrip:   安装、升级和重检共用的 AI 工具链自动安装调度
 ***************************************************************/

using System;
using System.IO;
using System.Linq;
using System.Threading;
using Cysharp.Threading.Tasks;
using Newtonsoft.Json.Linq;
using UnityEditor;
using UnityEngine;
using UnityEngine.SceneManagement;
using Log = NovaFramework.Runtime.Log;
using LogTag = NovaFramework.Runtime.LogTag;

namespace NovaFramework.Editor
{
    public static partial class EditorUtil
    {
        public static partial class AgentSkills
        {
            /// <summary>NovaSpark 与手动重试共用的固定入口，不依赖安装脚本引用 Framework 程序集。</summary>
            public const string ToolchainValidationMenuPath = "Nova/Check and Setup AI Toolchain";

            /// <summary>供独立 NovaSpark 查询的会话结果；pending/running/partial/blocked 均未完成。</summary>
            public const string ToolchainStateSessionKey = "Nova.AgentSkills.Toolchain.State.v1";

            /// <summary>仅立即排队或正在运行的安装阶段为 true；延时重试和人工等待不占用自动窗口门。</summary>
            internal const string ToolchainActiveSessionKey = "Nova.AgentSkills.Toolchain.Active.v1";
            /// <summary>当前安装调度阶段；独立引导脚本可只读该键，无需引用 Framework 程序集。</summary>
            internal const string ToolchainPhaseSessionKey = "Nova.AgentSkills.Toolchain.Phase.v1";
            /// <summary>当前阶段的中文等待原因；只用于观察，不授予继续执行或确认的权限。</summary>
            internal const string ToolchainWaitingReasonSessionKey = "Nova.AgentSkills.Toolchain.WaitingReason.v1";

            /// <summary>仅供当前会话去重，不能替代当前 Agent 的工具调用验收。</summary>
            private const string c_ToolchainCheckedIdentityKey = "Nova.AgentSkills.Toolchain.CheckedIdentity.v1";
            private const string c_ToolchainPendingKey = "Nova.AgentSkills.Toolchain.Pending.v1";
            private const string c_ToolchainLastMessageKey = "Nova.AgentSkills.Toolchain.LastMessage.v1";
            // 会话内跨重载保留不可恢复错误；值同时冻结目标工程与 Framework 来源/版本。
            private const string c_ToolchainRetryPausedIdentityKey = "Nova.AgentSkills.Toolchain.RetryPausedIdentity.v1";
            private static bool s_ToolchainValidationQueued;
            private static bool s_ForceToolchainValidation;
            private static bool s_ToolchainStopping;
            private static double s_ToolchainNextAttempt;
            private static int s_ToolchainRetryCount;
            private static CancellationTokenSource s_ToolchainCancellation;

            /// <summary>自动安装、绑定或后验检查仍在进行。</summary>
            public static bool IsToolchainSetupRunning { get; private set; }

            /// <summary>当前域最近一次实际结果；域重载后自动重新取得证据。</summary>
            public static ToolchainReport LastToolchainReport { get; private set; }

            // Pipeline 安装在后台线程修改本工程。计数只覆盖实际安装命令，域重载后由 UPM 注册状态接力。
            private static int s_ProjectPackageInstalls;
            /// <summary>当前域正在通过 Unity CLI 安装工程包时为真，主机插件清单查询可并行。</summary>
            internal static bool IsProjectPackageInstallActive => Volatile.Read(ref s_ProjectPackageInstalls) > 0;

            /// <summary>安排自动补齐、绑定和复核，立即显示等待状态，并确保本次结果不被相同日志去重。</summary>
            // 使用末尾独立分组，Unity 按优先级间隔自动在上方显示分隔线。
            [MenuItem(ToolchainValidationMenuPath, false, 20000)]
            public static void SetupAndCheckToolchain()
            {
                EditorApplication.ExecuteMenuItem("Window/General/Console");
                if (Application.isBatchMode || s_ToolchainStopping)
                {
                    Log.Warning(LogTag.Editor, "[Nova AI 工具链] 当前 Editor 正在重载、退出或以无界面模式运行，暂不能从菜单启动；未完成的安装会在下次交互式 Editor 就绪后接续。");
                    return;
                }

                // 自动重试仍按内容去重；明确点击菜单时，必须重新显示本次实际结果。
                SessionState.EraseString(c_ToolchainLastMessageKey);
                RequestToolchainSetup();
                string progress = IsToolchainSetupRunning
                    ? "当前检查正在进行，已追加一次完整重检请求；完成后会显示结果。"
                    : EditorApplication.isCompiling || EditorApplication.isUpdating
                        ? "已收到安装和检查请求，等待 Unity 编译、导入结束后自动开始。"
                        : EditorApplication.isPlayingOrWillChangePlaymode
                            ? "已收到安装和检查请求，等待退出运行模式后自动开始。"
                            : "已收到安装和检查请求，正在准备自动补齐、绑定和完整性验证；完成后会显示结果。";
                Log.Debug(LogTag.Editor, "[Nova AI 工具链] " + progress);
            }

            /// <summary>
            /// 编译与包解析稳定后自动安装缺失工具、同步 Skills 并绑定本项目。
            /// 未完成请求跨域重载接力；可恢复失败自动重试，响应协议或项目身份错误等待显式重检。
            /// </summary>
            /// <param name="force">为 true 时绕过当前会话相同 Framework 身份的成功记录。</param>
            public static void RequestToolchainSetup(bool force = true)
            {
                if (Application.isBatchMode || s_ToolchainStopping) return;
                s_ToolchainValidationQueued = true;
                s_ForceToolchainValidation |= force;
                if (force)
                {
                    s_ToolchainNextAttempt = 0;
                    s_ToolchainRetryCount = 0;
                    SessionState.SetBool(c_ToolchainPendingKey, true);
                    SessionState.SetString(ToolchainStateSessionKey, "pending");
                }
                AssemblyReloadEvents.beforeAssemblyReload -= CancelToolchainSetup;
                AssemblyReloadEvents.beforeAssemblyReload += CancelToolchainSetup;
                EditorApplication.quitting -= CancelToolchainSetup;
                EditorApplication.quitting += CancelToolchainSetup;
                EditorApplication.update -= TryStartToolchainValidation;
                EditorApplication.update += TryStartToolchainValidation;
                RefreshToolchainSchedulingPhase();
            }

            /// <summary>只在 Editor 空闲且重试间隔到达后启动，避免并发安装及包解析竞争。</summary>
            private static void TryStartToolchainValidation()
            {
                RefreshToolchainSchedulingPhase();
                if (!s_ToolchainValidationQueued)
                {
                    EditorApplication.update -= TryStartToolchainValidation;
                    return;
                }
                if (s_ToolchainStopping || IsToolchainSetupRunning || EditorApplication.isCompiling
                    || EditorApplication.isUpdating || EditorApplication.isPlayingOrWillChangePlaymode
                    || ImportantUpdates.IsPresentationShowing || EditorApplication.timeSinceStartup < s_ToolchainNextAttempt) return;

                string identity;
                try { identity = ResolveToolchainValidationIdentity(); }
                catch (Exception)
                {
                    SessionState.SetBool(c_ToolchainPendingKey, true);
                    SessionState.SetString(ToolchainStateSessionKey, "partial");
                    LogToolchainMessage("[Nova AI 工具链] 正在等待 Framework 包身份稳定，稍后自动重试。", false);
                    QueueToolchainRetry();
                    return;
                }
                bool explicitlyRequested = s_ForceToolchainValidation;
                bool force = explicitlyRequested || SessionState.GetBool(c_ToolchainPendingKey, false);
                s_ToolchainValidationQueued = false;
                s_ForceToolchainValidation = false;
                EditorApplication.update -= TryStartToolchainValidation;
                string projectRoot = ResolveProjectRoot();
                string retryIdentity = BuildToolchainRetryPauseIdentity(projectRoot, identity);
                if (!explicitlyRequested && SessionState.GetString(c_ToolchainRetryPausedIdentityKey, string.Empty) == retryIdentity)
                {
                    SetToolchainSchedulingPhase("blocked", "自动重试已暂停，等待处理报告中的原因后显式重检。", false);
                    return;
                }
                if (!force && SessionState.GetString(c_ToolchainCheckedIdentityKey, string.Empty) == identity)
                {
                    if (!VerifyCachedToolchainReadiness(projectRoot, identity)) return;
                    SetToolchainSchedulingPhase("complete", "本次会话已通过当前 Framework 身份的检查。", false);
                    string entryHandoff = GetNovaSparkEntrySceneHandoff();
                    if (!string.IsNullOrEmpty(entryHandoff))
                        LogToolchainMessage("[Nova AI 工具链] 本次会话已通过检查。" + entryHandoff, true);
                    QueueLegacyNovaSparkHandoff();
                    return;
                }

                SessionState.EraseString(c_ToolchainRetryPausedIdentityKey);
                SessionState.SetBool(c_ToolchainPendingKey, true);
                SessionState.SetString(ToolchainStateSessionKey, "running");
                IsToolchainSetupRunning = true;
                SetToolchainSchedulingPhase("running", "正在安装、绑定并核验当前项目的 AI 工具链。", true);
                s_ToolchainCancellation = new CancellationTokenSource();
                RunToolchainValidationAsync(identity, s_ToolchainCancellation.Token).Forget();
            }

            /// <summary>只有本轮实际补齐与绑定通过才标记成功；升级期间的旧结果会被丢弃。</summary>
            private static async UniTaskVoid RunToolchainValidationAsync(string identity, CancellationToken cancellationToken)
            {
                try
                {
                    ToolchainReport report = await EnsureToolchainAsync(cancellationToken);
                    await UniTask.SwitchToMainThread(cancellationToken);
                    if (EditorApplication.isCompiling || EditorApplication.isUpdating
                        || !string.Equals(identity, ResolveToolchainValidationIdentity(), StringComparison.Ordinal))
                    {
                        RequestToolchainSetup();
                        return;
                    }
                    // 主机查询期间可能发生包重载或改选。标记本轮成功前，只读复核当前注册与选择。
                    if (report.Status == "success")
                        report = RecheckToolchainReadiness(ResolveProjectRoot(), report, CaptureToolchainPackages());
                    LastToolchainReport = report;
                    bool complete = report.Status == "success";
                    if (!complete && !report.CanAutomaticallyRetry)
                    {
                        SessionState.SetString(c_ToolchainRetryPausedIdentityKey, BuildToolchainRetryPauseIdentity(ResolveProjectRoot(), identity));
                        // 运行中的显式重检请求仍有效；普通重载和自动请求不能循环执行同一协议错误。
                        if (!s_ForceToolchainValidation)
                        {
                            s_ToolchainValidationQueued = false;
                            EditorApplication.update -= TryStartToolchainValidation;
                        }
                    }
                    SessionState.SetString(ToolchainStateSessionKey,
                        s_ToolchainValidationQueued ? "pending" : report.Status);
                    if (complete)
                    {
                        SessionState.SetString(c_ToolchainCheckedIdentityKey, identity);
                        if (!s_ToolchainValidationQueued) SessionState.EraseBool(c_ToolchainPendingKey);
                        s_ToolchainRetryCount = 0;
                        SetToolchainSchedulingPhase("complete", "自动安装、绑定与本地复核已完成。", false);
                        QueueLegacyNovaSparkHandoff();
                    }
                    else if (report.CanAutomaticallyRetry) QueueToolchainRetry();
                    else SetToolchainSchedulingPhase("blocked", "自动重试已暂停；未完成状态保留，等待处理报告中的原因后显式重检。", false);
                    LogToolchainMessage("[Nova AI 工具链] " + report.FormatMessage()
                        + (complete ? "\n自动安装、绑定与本地复核已完成。" + GetNovaSparkEntrySceneHandoff()
                            : report.CanAutomaticallyRetry
                                ? "\n缺失项继续自动安装与绑定，未完成状态将自动重试；不会把补装工作交给项目组。"
                                : "\n自动重试已暂停，未完成状态与引导接力均保留；处理所报原因后可从 Nova 菜单显式重检。"), complete);
                }
                catch (OperationCanceledException)
                {
                    // 重载/退出中断安装时保留接力状态，下一域会自动恢复。
                    SessionState.SetString(ToolchainStateSessionKey, "pending");
                    SetToolchainSchedulingPhase("waiting-editor", "本轮被重载或退出中断，保留接力状态。", false);
                }
                catch (Exception)
                {
                    SessionState.SetString(ToolchainStateSessionKey, "partial");
                    QueueToolchainRetry();
                    LogToolchainMessage("[Nova AI 工具链] 自动安装或绑定尚未完成，将自动重试；未记录为通过。", false);
                }
                finally
                {
                    IsToolchainSetupRunning = false;
                    s_ToolchainCancellation?.Dispose();
                    s_ToolchainCancellation = null;
                    if (s_ToolchainValidationQueued) RefreshToolchainSchedulingPhase();
                }
            }

            /// <summary>在主线程复核成功结果对应的技能入口。关闭项只核对选择和登记，不要求可选包就绪。</summary>
            /// <param name="project">已确定的当前工程根目录。</param>
            /// <param name="report">实际工具链结果。会话仅保留成功身份时传空，不据此合成完整成功报告。</param>
            /// <param name="resolve">按需获取当前注册的制作包及其绑定。</param>
            /// <param name="agents">按需定位 Framework 技能来源。</param>
            /// <returns>已有失败原样保留。缓存检查通过时仍返回空，失败时提供可恢复的选择诊断。</returns>
            internal static ToolchainReport RecheckToolchainSelection(string project, ToolchainReport report,
                Func<PlugPals.StudioSource> resolve, Func<string> agents)
            {
                if (report != null && report.Status != "success") return report;
                try
                {
                    // 首次迁移完成前仍可能只有旧登记。即便选择文件丢失，也须先排除未完成的同步。
                    if (!HasSelection(project))
                    {
                        var paths = GetManagedPaths(project);
                        if (!File.Exists(paths.TransactionPath) && !Directory.Exists(paths.StagingRoot))
                        {
                            string state = paths.StatePath;
                            if (!File.Exists(state)) return report;
                            if (new FileInfo(state).Length <= 1024 * 1024)
                            {
                                // 不能把被改成版本 1 的职责登记或只剩版本号的损坏文件当作正常旧工程。
                                ReadManagedStateForReconcile(state, out var previous);
                                if (previous?["schemaVersion"]?.Type == JTokenType.Integer) return report;
                            }
                        }
                    }
                }
                catch (Exception)
                {
                    // 路径异常或登记损坏时继续走统一诊断，不能因未找到有效选择而沿用缓存。
                }
                ToolchainItem current = InspectSelectionSkills(project, resolve, agents);
                if (report == null) return current.Status == "success" ? null : new ToolchainReport(new[] { current });
                var items = report.Items.ToList();
                int index = items.FindIndex(item => item.Id == current.Id);
                if (index < 0) items.Add(current);
                else items[index] = current;
                return new ToolchainReport(items);
            }

            /// <summary>主线程提交或复用成功结果前，按当前必需依赖和职责选择复核。不得重新安装或代为授权。</summary>
            /// <param name="project">当前工程根目录。</param>
            /// <param name="report">已取得的检查结果。重载后可能只剩会话身份，此时传空。</param>
            /// <param name="packages">本次重新取得的包注册快照，不接受上次安装时的包列表。</param>
            /// <returns>未通过的原报告保持原样。只剩身份且复核通过时仍返回空，不合成完整成功报告。</returns>
            private static ToolchainReport RecheckToolchainReadiness(string project, ToolchainReport report, ToolchainPackageSnapshot[] packages)
            {
                if (report != null && report.Status != "success") return report;
                // 关闭可选入口也需要两个 MCP 包。Framework 路径和版本不变时，传递依赖仍可能已失效。
                var required = InspectToolchainPackages(packages);
                if (required.Any(item => item.Status != "success"))
                {
                    if (report == null) return new ToolchainReport(required);
                    var items = report.Items.Where(item => !required.Any(package => package.Id == item.Id)).ToList();
                    items.AddRange(required);
                    return new ToolchainReport(items);
                }
                return RecheckToolchainSelection(project, report, PlugPals.CurrentStudioInstallation, ResolveAgentsRoot);
            }

            /// <summary>仅在复用原成功身份或实际接力前检查一次。依赖或选择未就绪时保留现场，等待处理后显式重检。</summary>
            /// <param name="project">当前工程根目录。</param>
            /// <param name="identity">已匹配的原始 Framework 身份，保持与引导脚本的约定一致。</param>
            /// <returns>必需依赖和当前选择均允许复用时为真，不授予安装或清理权限。</returns>
            private static bool VerifyCachedToolchainReadiness(string project, string identity)
            {
                var prior = LastToolchainReport?.Status == "success" ? LastToolchainReport : null;
                var verified = RecheckToolchainReadiness(project, prior, CaptureToolchainPackages());
                if (verified == null) return true;
                LastToolchainReport = verified;
                if (verified.Status == "success") return true;
                SessionState.EraseString(c_ToolchainCheckedIdentityKey);
                SessionState.SetBool(c_ToolchainPendingKey, true);
                SessionState.SetString(ToolchainStateSessionKey, "blocked");
                SessionState.SetString(c_ToolchainRetryPausedIdentityKey, BuildToolchainRetryPauseIdentity(project, identity));
                SetToolchainSchedulingPhase("blocked", verified.Items.First(item => item.Status != "success").Remediation, false);
                LogToolchainMessage("[Nova AI 工具链] " + verified.FormatMessage() + "\n处理后请从 Nova/Check and Setup AI Toolchain 重新检查。", false);
                return false;
            }

            /// <summary>供独立引导脚本在交接时复核。不得借用同一会话里上次安装或上次选择的成功结果。</summary>
            /// <param name="identity">引导脚本从当前实际注册的 Framework 取到的 Agents 路径和版本。</param>
            /// <returns>当前安装与入口登记仍可交接时返回真。此检查不安装、授权或清理文件。</returns>
            internal static bool VerifyNovaSparkHandoff(string identity)
            {
                if (string.IsNullOrEmpty(identity) || s_ToolchainStopping || s_ToolchainValidationQueued ||
                    IsToolchainSetupRunning || EditorApplication.isCompiling || EditorApplication.isUpdating ||
                    EditorUtility.scriptCompilationFailed || EditorApplication.isPlayingOrWillChangePlaymode ||
                    ImportantUpdates.IsPresentationShowing || SessionState.GetBool("Nova.ImportantUpdates.PendingPresentation.v1", false) ||
                    SessionState.GetBool(c_ToolchainPendingKey, false) || SessionState.GetBool(ToolchainActiveSessionKey, false) ||
                    SessionState.GetString(ToolchainStateSessionKey, string.Empty) != "success" ||
                    SessionState.GetString(c_ToolchainCheckedIdentityKey, string.Empty) != identity ||
                    ResolveToolchainValidationIdentity() != identity) return false;
                return VerifyCachedToolchainReadiness(ResolveProjectRoot(), identity);
            }

            /// <summary>自动重试仅补齐尚缺项，已安装的工具不反复升级。</summary>
            private static void QueueToolchainRetry()
            {
                if (s_ToolchainStopping) return;
                int delay = s_ToolchainRetryCount == 0 ? 30 : s_ToolchainRetryCount == 1 ? 120 : 300;
                s_ToolchainRetryCount++;
                s_ToolchainNextAttempt = EditorApplication.timeSinceStartup + delay;
                s_ToolchainValidationQueued = true;
                SessionState.SetBool(c_ToolchainPendingKey, true);
                EditorApplication.update -= TryStartToolchainValidation;
                EditorApplication.update += TryStartToolchainValidation;
                SetToolchainSchedulingPhase("waiting-retry", $"本轮尚未完成，等待 {delay} 秒后重试；当前没有正在运行的安装。", false);
            }

            /// <summary>同样的失败只显示一次，持续重试不刷屏，不输出外部命令或账户原文。</summary>
            private static void LogToolchainMessage(string message, bool success)
            {
                if (SessionState.GetString(c_ToolchainLastMessageKey, string.Empty) == message) return;
                SessionState.SetString(c_ToolchainLastMessageKey, message);
                if (success) Log.Debug(LogTag.Editor, message); else Log.Warning(LogTag.Editor, message);
            }

            /// <summary>退出或域重载前终止尚未结束的安装进程，保留待处理标记。</summary>
            private static void CancelToolchainSetup()
            {
                s_ToolchainStopping = true;
                s_ToolchainCancellation?.Cancel();
                EditorApplication.update -= TryStartToolchainValidation;
                SetToolchainSchedulingPhase("waiting-editor", "等待脚本重载或下次交互式 Editor 接续安装。", false);
            }

            /// <summary>按真实运行、排队和退避状态更新观察键，重要声明人工等待与安装活跃阶段分别表达。</summary>
            private static void RefreshToolchainSchedulingPhase()
            {
                if (s_ToolchainStopping)
                    SetToolchainSchedulingPhase("waiting-editor", "等待脚本重载或下次交互式 Editor 接续安装。", false);
                else if (IsToolchainSetupRunning)
                    SetToolchainSchedulingPhase("running", "正在安装、绑定并核验当前项目的 AI 工具链。", true);
                else if (!s_ToolchainValidationQueued)
                    SessionState.SetBool(ToolchainActiveSessionKey, false);
                else if (ImportantUpdates.IsPresentationShowing)
                    SetToolchainSchedulingPhase("waiting-important-updates", "等待当前重要升级说明的人工确认，尚未开始新一轮安装。", false);
                else if (EditorApplication.timeSinceStartup < s_ToolchainNextAttempt)
                    SetToolchainSchedulingPhase("waiting-retry", "等待自动重试间隔；当前没有正在运行的安装。", false);
                else if (EditorApplication.isCompiling || EditorApplication.isUpdating || EditorApplication.isPlayingOrWillChangePlaymode)
                    SetToolchainSchedulingPhase("waiting-editor", "安装请求已排队，等待 Unity 编译、导入或运行模式切换结束。", true);
                else
                    SetToolchainSchedulingPhase("queued", "本轮安装请求已排队，等待 Editor 调度。", true);
            }

            /// <summary>只写会话内观察状态，不改最终验收状态、成功身份或恢复标记。</summary>
            /// <param name="phase">queued、running、waiting-editor、waiting-retry、waiting-important-updates、blocked 或 complete。</param>
            /// <param name="reason">本阶段的中文说明。</param>
            /// <param name="active">当前是否有立即排队或正在运行的安装。</param>
            private static void SetToolchainSchedulingPhase(string phase, string reason, bool active)
            {
                SessionState.SetBool(ToolchainActiveSessionKey, active);
                SessionState.SetString(ToolchainPhaseSessionKey, phase);
                SessionState.SetString(ToolchainWaitingReasonSessionKey, reason);
            }

            /// <summary>把暂停范围同时绑定当前工程和 Framework 身份，避免共享包来源影响其他工程。</summary>
            /// <param name="projectRoot">当前实际工程绝对路径。</param>
            /// <param name="frameworkIdentity">已经解析的 Framework 来源及版本。</param>
            /// <returns>仅用于会话内自动重试控制的复合身份，不代表安装通过。</returns>
            private static string BuildToolchainRetryPauseIdentity(string projectRoot, string frameworkIdentity)
            {
                return Path.GetFullPath(projectRoot).TrimEnd(Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar) + "|" + frameworkIdentity;
            }

            /// <summary>引导接力期间补充入口场景交接。观察失败只标记待核验，不影响工具链成功或旧脚本收尾。</summary>
            /// <returns>给项目组的当前场景观察与接续入口，无引导任务时返回空字符串。</returns>
            private static string GetNovaSparkEntrySceneHandoff()
            {
                const string nextStep = "\n用 nova-project-check-readiness 核对引导退出、采集配置、Unity 默认设置和本地启动准备。确认需要接入的场景后，使用 nova-project-setup-entry-scene。";
                try
                {
                    string projectRoot = ResolveProjectRoot();
                    if (!EditorPrefs.GetBool("NovaSpark.PendingOpenPlugPals." + projectRoot, false)
                        && !EditorPrefs.GetBool("NovaSpark.PendingToolchainValidation." + projectRoot, false))
                        return string.Empty;

                    return "\n" + DescribeEntrySceneHandoff(EditorBuildSettings.scenes) + nextStep;
                }
                catch (Exception)
                {
                    return "\n入口场景待核验，暂时无法读取当前场景状态。" + nextStep;
                }
            }

            /// <summary>仅读取启用的构建场景及已打开、已保存的单一场景，不装载或修改场景资产。</summary>
            /// <param name="buildScenes">Unity 当前提供的构建场景列表。</param>
            /// <returns>按实际读取范围给出的入口状态和 Prefab 来源。</returns>
            private static string DescribeEntrySceneHandoff(EditorBuildSettingsScene[] buildScenes)
            {
                string[] paths = buildScenes.Where(scene => scene.enabled).Select(scene => scene.path).ToArray();
                if (paths.Length == 0)
                    return "入口场景待接入，当前构建列表没有启用场景。";

                string buildList = "已启用的构建场景为 " + string.Join("、", paths) + "。";
                if (paths.Length > 1)
                    return buildList + "入口拓扑待确认，请核对哪个场景承载 Nova。";

                Scene scene = SceneManager.GetSceneByPath(paths[0]);
                if (EditorApplication.isPlayingOrWillChangePlaymode || !scene.IsValid() || !scene.isLoaded || scene.isDirty)
                    return buildList + "Nova 实例待核验，请在编辑状态下核对已保存的场景。";

                var instances = scene.GetRootGameObjects()
                    .SelectMany(root => root.GetComponentsInChildren<NovaFramework.Runtime.Nova>(true)).ToArray();
                if (instances.Length == 0)
                    return buildList + "该场景尚无 Nova 实例，请先确认它是否为承载 Nova 的入口。";
                if (instances.Length > 1)
                    return buildList + "入口拓扑待确认，该场景存在多个 Nova 实例。";

                var instance = instances[0];
                var source = PrefabUtility.GetCorrespondingObjectFromSource(instance);
                string sourcePath = source != null ? AssetDatabase.GetAssetPath(source) : string.Empty;
                var framework = UnityEditor.PackageManager.PackageInfo.FindForAssembly(typeof(EditorUtil).Assembly);
                string canonicalPath = framework == null ? "Assets/Framework/Prefabs/Nova.prefab"
                    : framework.name == c_FrameworkPackageName ? framework.assetPath + "/Prefabs/Nova.prefab" : null;
                if (instance.isActiveAndEnabled && PrefabUtility.GetPrefabInstanceStatus(instance) == PrefabInstanceStatus.Connected
                    && sourcePath == canonicalPath)
                    return buildList + "入口场景已接入 Nova，实例来自 " + sourcePath + "。";

                return buildList + "Nova 实例待核验，请检查启用状态和预制体连接。"
                    + (string.IsNullOrEmpty(sourcePath) ? string.Empty : "当前实例来源为 " + sourcePath + "。");
            }

            /// <summary>在真实工具链成功后接续已知旧版引导器；不改写旧目标，也不伪造旧版本成功身份。</summary>
            internal static void QueueLegacyNovaSparkHandoff()
            {
                EditorApplication.update -= TryCompleteLegacyNovaSparkHandoff;
                EditorApplication.update += TryCompleteLegacyNovaSparkHandoff;
            }

            /// <summary>只清理仍有接力标记、全文与已核实原厂快照一致的旧引导文件；未知或用户修改的脚本保持原样。</summary>
            private static void TryCompleteLegacyNovaSparkHandoff()
            {
                if (EditorApplication.isCompiling || EditorApplication.isUpdating || EditorUtility.scriptCompilationFailed
                    || EditorApplication.isPlayingOrWillChangePlaymode
                    || ImportantUpdates.IsPresentationShowing || SessionState.GetBool("Nova.ImportantUpdates.PendingPresentation.v1", false)) return;
                EditorApplication.update -= TryCompleteLegacyNovaSparkHandoff;
                if (s_ToolchainStopping || SessionState.GetString(ToolchainStateSessionKey, string.Empty) != "success") return;
                try
                {
                    string identity = ResolveToolchainValidationIdentity();
                    if (SessionState.GetString(c_ToolchainCheckedIdentityKey, string.Empty) != identity) return;
                    string projectRoot = ResolveProjectRoot();
                    string openKey = "NovaSpark.PendingOpenPlugPals." + projectRoot;
                    string validationKey = "NovaSpark.PendingToolchainValidation." + projectRoot;
                    string removedKey = "NovaSpark.LegacyRemovalPending." + projectRoot;

                    const string assetPath = "Assets/Editor/NovaSpark.cs";
                    string scriptPath = Path.Combine(projectRoot, assetPath);
                    if (!File.Exists(scriptPath))
                    {
                        // 旧脚本在域重载前仍可执行已排队的回调。保留原接力状态，直到旧类型已卸载。
                        if (!EditorPrefs.GetBool(removedKey, false) || File.Exists(scriptPath + ".meta")
                            || AppDomain.CurrentDomain.GetAssemblies().Any(assembly => assembly.GetType("NovaBootstrap.NovaSpark", false) != null)) return;
                        if (!VerifyNovaSparkHandoff(identity)) return;
                        EditorPrefs.DeleteKey(openKey);
                        EditorPrefs.DeleteKey(validationKey);
                        EditorPrefs.DeleteKey(removedKey);
                        SessionState.SetString("NovaSpark.Phase.v1", "complete");
                        SessionState.EraseString("NovaSpark.WaitingReason.v1");
                        Log.Debug(LogTag.Editor, "[NovaSpark] 当前正式版本及 AI 工具链已通过本地复核，旧版原厂引导文件和接力标记已清理。");
                        return;
                    }

                    EditorPrefs.DeleteKey(removedKey);
                    if (!EditorPrefs.GetBool(openKey, false) && !EditorPrefs.GetBool(validationKey, false)) return;
                    if (IsReparsePoint(Path.Combine(projectRoot, "Assets"))
                        || IsReparsePoint(Path.GetDirectoryName(scriptPath)) || IsReparsePoint(scriptPath)
                        || IsReparsePoint(scriptPath + ".meta")) return;
                    string scriptHash = ComputeFileHash(scriptPath);
                    var targets = GetLegacyNovaSparkTargets(scriptHash);
                    if (targets.Framework == null) return;

                    // 三个 Nova 包遵守该脚本自己的安装下限。当前 Framework 已接管 EDM 时，旧 Google 直钉可已清除。
                    JObject dependencies = (JObject)JObject.Parse(File.ReadAllText(Path.Combine(projectRoot, "Packages/manifest.json")))["dependencies"];
                    UnityEditor.PackageManager.PackageInfo[] packages = UnityEditor.PackageManager.PackageInfo.GetAllRegisteredPackages();
                    UnityEditor.PackageManager.PackageInfo framework = UnityEditor.PackageManager.PackageInfo.FindForAssembly(typeof(EditorUtil).Assembly);
                    if (packages == null || dependencies == null || framework == null
                        || identity != Path.GetFullPath(Path.Combine(framework.resolvedPath, "Agents")) + "|" + framework.version) return;
                    var required = new[]
                    {
                        (Name: c_FrameworkPackageName, Version: targets.Framework, Registry: "https://upm.solotopiax.com"),
                        (Name: "com.solotopia.nova.framework.memory.protection", Version: targets.Memory, Registry: "https://upm.solotopiax.com"),
                        (Name: "com.solotopia.nova.framework.mcp", Version: targets.Mcp, Registry: "https://upm.solotopiax.com"),
                    };
                    foreach (var target in required)
                    {
                        UnityEditor.PackageManager.PackageInfo package = Array.Find(packages, item => item.name == target.Name);
                        string declared = (string)dependencies[target.Name];
                        if (package == null || (package.errors != null && package.errors.Length > 0)
                            || !IsBootstrapReleaseAtLeast(declared, target.Version)
                            || !IsBootstrapRegistryRelease(package.version, declared, package.source, package.registry?.url, target.Registry)) return;
                        if (target.Name == c_FrameworkPackageName && (package.version != framework.version
                            || package.resolvedPath != framework.resolvedPath)) return;
                    }
                    if (!LegacyEdmOrFrameworkOwnershipReady(framework, dependencies, packages)) return;
                    if (!VerifyNovaSparkHandoff(identity)) return;
                    if (EditorPrefs.GetBool(openKey, false) && !EditorApplication.ExecuteMenuItem("Nova/Open PlugPals"))
                    {
                        Log.Warning(LogTag.Editor, "[NovaSpark] 工具链已通过，但 PlugPals 入口尚未就绪，已保留引导文件；可从 Nova/Check and Setup AI Toolchain 重检接续。");
                        return;
                    }
                    // 删除前再次核对全文，避免等待窗口或打开菜单期间的本地编辑被清理。
                    if (!VerifyNovaSparkHandoff(identity) || ComputeFileHash(scriptPath) != scriptHash
                        || !AssetDatabase.DeleteAsset(assetPath)) return;
                    EditorPrefs.SetBool(removedKey, true);
                    AssetDatabase.Refresh();
                    QueueLegacyNovaSparkHandoff();
                }
                catch (Exception)
                {
                    Log.Warning(LogTag.Editor, "[NovaSpark] 旧版引导收尾尚未完成，已保留剩余文件和标记；可从 Nova/Check and Setup AI Toolchain 重检接续。");
                }
            }

            /// <summary>复核原脚本的 Google 直依赖；新版 Framework 声明的 Unity EDM 完成接管后，使用 Framework 的同一份实际归属检查。</summary>
            private static bool LegacyEdmOrFrameworkOwnershipReady(UnityEditor.PackageManager.PackageInfo framework,
                JObject dependencies, UnityEditor.PackageManager.PackageInfo[] packages)
            {
                if (framework.dependencies?.Any(item => item.name == AndroidEdmCompatibilityContract.UnityPackageName) == true &&
                    AndroidResolver.FrameworkEdmOwnershipReady()) return true;
                const string google = "com.google.external-dependency-manager";
                var package = Array.Find(packages, item => item.name == google);
                string declared = (string)dependencies[google];
                return package != null && (package.errors == null || package.errors.Length == 0) &&
                    IsBootstrapReleaseAtLeast(declared, "1.2.190") &&
                    IsBootstrapRegistryRelease(package.version, declared, package.source, package.registry?.url, "https://package.openupm.com");
            }

            /// <summary>按已核实原厂文件的全文 SHA256 识别旧脚本及其三个包的原始下限；未知或修改过的脚本不授权清理。</summary>
            private static (string Framework, string Memory, string Mcp) GetLegacyNovaSparkTargets(string scriptHash)
            {
                switch (scriptHash)
                {
                    case "f850d97bc19e4702e89915b05577f2194394deb67a53b6ee73da73ba5053c233":
                    case "c8420260d1e2a125c4502b44d8d8cbd274ddfc7698e5bd4c6af6b083a4d3a9f1": return ("0.7.10", "0.1.4", "0.1.9");
                    case "747265b62caeb9834829abf2e786eee990bb36bd886422665d6fcd7ff276d085": return ("0.7.11", "0.1.4", "0.1.9");
                    case "0a8caeb056381854280c8e869096f1216e294ca4123680cc0213bb9e21232c5a": return ("0.7.12", "0.1.4", "0.1.9");
                    case "ca49b99073744c16b73c4676021a7729aabf90796b2aef8feca7a50ac92aacb6": return ("0.7.13", "0.1.4", "0.1.9");
                    case "bbe6a85d808eb8b09c008ff5e244cd74037524c092783797eac87a9dc36fb0ff": return ("0.7.14", "0.1.4", "0.1.9");
                    case "5402f9552f213bc6ae73eef7e1efbb7e0e2152c5e356509274a5424fa62b669b": return ("0.7.15", "0.1.4", "0.1.9");
                    case "21b5597e06e23486b273e410ac82180cbae993cb43d1c9c0f89d11dd355cdf55": return ("0.7.16", "0.1.4", "0.1.9");
                    case "0bf8ec1396d1b79d1493ef74812aac559e123f7f6bf2e3ccd9c76a9371c11c5e": return ("0.7.17", "0.1.4", "0.1.9");
                    case "0a18df2f45d2cc97b5e007e7681d606cf7ff2f720447654012400778bc7a803c": return ("0.7.18", "0.1.4", "0.1.9");
                    case "d8109e8052b0ed025bb6ac81981f2076e54f2c97728cc1f8f1af80d4fa112d21": return ("0.7.19", "0.1.4", "0.1.10");
                    case "123f102d53c1a21030f72c3457d094257c133711ebe21aff2ab2450dd5327f02": return ("0.7.20", "0.1.4", "0.1.10");
                    case "a261a9dc25c487a4044699349cacf677356451c6790859a4471652aab1d6f967": return ("0.7.21", "0.1.4", "0.1.11");
                    case "1a8fd351c1f5a32d7b1dd1759d20201e7ab52eae0d242eb254a04fd40ed156c5": return ("0.7.22", "0.1.5", "0.1.11");
                    case "744adbe4226938f6560b428068bea505fe99a31f49bcea2cb0e22c409df9a3d0": return ("0.7.23", "0.1.5", "0.1.11");
                    case "0ce46dcf4dbaa1b8c1dc0c28bdf19bcc7b68df145653884eced2b9c19d0fd745": return ("0.7.24", "0.1.5", "0.1.11");
                    case "133fe47d9b30a21d2c32d43de3b66366ebc8c475a6afe6ec278866a295ce5553": return ("0.7.25", "0.1.6", "0.1.11");
                    case "a92e2e65b52abd4297bbe89f94b6c6a6e8140e3c3a5b051388f4e9381cf5a3f6": return ("0.7.26", "0.1.6", "0.1.11");
                    default: return default;
                }
            }

            /// <summary>旧引导收尾只接受预期 registry 中达到最低目标的正式版本。</summary>
            /// <param name="version">实际已注册包版本。</param>
            /// <param name="minimum">最低正式版本。</param>
            /// <param name="source">实际已注册的 UPM 来源类型。</param>
            /// <param name="registryUrl">实际来源 registry。</param>
            /// <param name="expectedRegistryUrl">原脚本声明的正式 registry。</param>
            /// <returns>来源和版本均符合时返回 true。</returns>
            private static bool IsBootstrapRegistryRelease(string version, string minimum, UnityEditor.PackageManager.PackageSource source,
                string registryUrl, string expectedRegistryUrl)
            {
                return source == UnityEditor.PackageManager.PackageSource.Registry
                    && string.Equals(registryUrl?.TrimEnd('/'), expectedRegistryUrl.TrimEnd('/'), StringComparison.Ordinal)
                    && IsBootstrapReleaseAtLeast(version, minimum);
            }

            /// <summary>比较三段正式包版本；预发行、来源表达式和非法版本不能满足引导下限。</summary>
            /// <param name="version">待核对的正式版本。</param>
            /// <param name="minimum">最低正式版本。</param>
            /// <returns>两者均为三段正式版本且前者不低于后者时返回 true。</returns>
            private static bool IsBootstrapReleaseAtLeast(string version, string minimum)
            {
                const string pattern = @"\A(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)\z";
                return System.Text.RegularExpressions.Regex.IsMatch(version ?? string.Empty, pattern)
                    && System.Text.RegularExpressions.Regex.IsMatch(minimum ?? string.Empty, pattern)
                    && Version.TryParse(version, out Version actual) && Version.TryParse(minimum, out Version target)
                    && actual.CompareTo(target) >= 0;
            }

            /// <summary>按真实来源与版本识别手动升级，不依赖安装时的旧 manifest 或缓存目录。</summary>
            private static string ResolveToolchainValidationIdentity()
            {
                string agentsRoot = ResolveAgentsRoot();
                string packageJson = Path.Combine(Path.GetDirectoryName(agentsRoot) ?? string.Empty, "package.json");
                JObject package = JObject.Parse(File.ReadAllText(packageJson));
                string version = (string)package["version"];
                if ((string)package["name"] != c_FrameworkPackageName || string.IsNullOrWhiteSpace(version))
                    throw new InvalidOperationException("Framework 包身份不完整。");
                return agentsRoot + "|" + version;
            }
        }
    }
}
