/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  EditorUtil.CheckUpdate.Automatic.cs
 * author:    taoye
 * created:   2026/11/16
 * descrip:   启动更新提示的安全排队与跨重载恢复
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;
using Newtonsoft.Json.Linq;
using UnityEditor;
using UnityEditorInternal;
using UnityEngine;
using Log = NovaFramework.Runtime.Log;
using LogTag = NovaFramework.Runtime.LogTag;

namespace NovaFramework.Editor
{
    public static partial class EditorUtil
    {
        public static partial class CheckUpdate
        {
            // 仅保存尚未展示的会话结果，展示后立即删除；不写入用户的跳过配置或长期验收文件。
            private const string c_AutomaticSnapshotSessionKey = "Nova.CheckUpdate.Automatic.PendingSnapshot.v1";
            private const string c_AutomaticPhaseSessionKey = "Nova.CheckUpdate.Automatic.Phase.v1";
            private const string c_AutomaticWaitingReasonSessionKey = "Nova.CheckUpdate.Automatic.WaitingReason.v1";
            private const double c_AutomaticDayPollIntervalSeconds = 60d;
            private static bool s_AutomaticCheckQueued;
            private static bool s_AutomaticQueryRunning;
            private static bool s_AutomaticStopping;
            private static DateTime s_LastAutomaticCheckDay;
            private static double s_NextAutomaticDayPoll;
            // UPM 尚未提供注册包时，限制本地状态探测频率。
            private static double s_NextPackageReadAttempt;
            private static AutomaticUpdateSnapshot s_AutomaticSnapshot;
            // 当前用户不再能看见快照中的目标时，至多重查一次，避免 Git 不稳定时反复请求。
            private static bool s_RetriedVisibility;

            /// <summary>已经查询但尚未展示的两来源列表；来源分开保留，避免改变跳过配置的归属。</summary>
            private sealed class AutomaticUpdateSnapshot
            {
                public List<UpdateInfo> External = new List<UpdateInfo>();
                public List<UpdateInfo> Internal = new List<UpdateInfo>();
                public bool Supplemental;
                public string ExternalUrl;
                public string InternalUrl;
                // 只在真正可以展示时异步核验，绝不把用户身份或可见性判定写入跨重载快照。
                public Task<bool> VisibilityCheck;
            }

            /// <summary>恢复会话中的待展示结果；没有已完成结果时才安排一次只读网络查询。</summary>
            private static void QueueAutomaticStartupCheck()
            {
                if (Application.isBatchMode || s_AutomaticStopping) return;
                string cached = SessionState.GetString(c_AutomaticSnapshotSessionKey, string.Empty);
                if (!string.IsNullOrEmpty(cached))
                {
                    try { s_AutomaticSnapshot = DeserializeAutomaticUpdateSnapshot(cached); }
                    catch (Exception)
                    {
                        // 缓存不是用户跳过记录；无法恢复时可重新只读查询，但不能假称已展示或已确认。
                        SessionState.EraseString(c_AutomaticSnapshotSessionKey);
                        Log.Warning(LogTag.Editor, "自动更新提示的待展示结果无法恢复，将重新查询；未修改已跳过版本。");
                    }
                }
                AssemblyReloadEvents.beforeAssemblyReload -= StopAutomaticStartupCheck;
                AssemblyReloadEvents.beforeAssemblyReload += StopAutomaticStartupCheck;
                EditorApplication.quitting -= StopAutomaticStartupCheck;
                EditorApplication.quitting += StopAutomaticStartupCheck;
                EditorApplication.focusChanged -= OnAutomaticFocusChanged;
                EditorApplication.focusChanged += OnAutomaticFocusChanged;
                AttachAutomaticStartupCheck();
                SetAutomaticCheckState("queued", s_AutomaticSnapshot == null
                    ? "已安排启动更新检查，等待 Unity 和工程包就绪。"
                    : "已恢复待展示的更新列表，无需重新查询仓库。");
            }

            /// <summary>合并展示请求，持续使用 update 等待，不依赖单帧 delayCall 恰好空闲。</summary>
            private static void AttachAutomaticStartupCheck()
            {
                s_AutomaticCheckQueued = true;
                EditorApplication.update -= TryRunAutomaticStartupCheck;
                EditorApplication.update += TryRunAutomaticStartupCheck;
            }

            /// <summary>启动和跨日检查优先；后台查版本，回到前台再复核安装状态和窗口优先级。</summary>
            private static void TryRunAutomaticStartupCheck()
            {
                if (Application.isBatchMode || s_AutomaticStopping)
                {
                    EditorApplication.update -= TryRunAutomaticStartupCheck;
                    return;
                }
                if (s_AutomaticQueryRunning) return;
                if (s_AutomaticSnapshot?.Supplemental == true && s_LastAutomaticCheckDay != DateTime.Today)
                    ClearSupplementalSnapshot();
                if (!s_AutomaticCheckQueued)
                {
                    double now = EditorApplication.timeSinceStartup;
                    if (now >= s_NextAutomaticDayPoll)
                    {
                        s_NextAutomaticDayPoll = now + c_AutomaticDayPollIntervalSeconds;
                        if (s_LastAutomaticCheckDay != DateTime.Today)
                        {
                            s_AutomaticCheckQueued = true;
                            SetAutomaticCheckState("queued", "已安排新一天的更新检查，等待编辑器就绪。");
                        }
                    }
                    if (!s_AutomaticCheckQueued)
                    {
                        TryRunSupplementalCheck(now);
                        return;
                    }
                }
                if (s_AutomaticSnapshot?.VisibilityCheck?.IsCompleted == false) return;
                if (s_AutomaticSnapshot?.Supplemental == true && s_AutomaticSnapshot.VisibilityCheck == null &&
                    !CanAttemptSupplementalPresentation()) return;
                string reason = AutomaticWindowGate.ReadWaitReason(s_AutomaticSnapshot == null
                    ? AutomaticWindowGate.Stage.RegistryQuery : AutomaticWindowGate.Stage.UpdateWindow);
                if (!string.IsNullOrEmpty(reason))
                {
                    if (s_AutomaticSnapshot != null) s_AutomaticSnapshot.VisibilityCheck = null;
                    SetAutomaticCheckState("waiting", reason);
                    return;
                }
                if (EditorApplication.timeSinceStartup < s_NextPackageReadAttempt) return;
                if (s_AutomaticSnapshot == null)
                {
                    _ = CheckOnStartupAsync();
                    return;
                }
                // 后台也能查版本。已有候选项时保留结果，回到 Unity 再读取本地状态并展示。
                if ((s_AutomaticSnapshot.External.Count > 0 || s_AutomaticSnapshot.Internal.Count > 0)
                    && !InternalEditorUtility.isApplicationActive)
                {
                    s_AutomaticSnapshot.VisibilityCheck = null;
                    SetAutomaticCheckState("waiting", "已保留更新检查结果，等待切回 Unity 后显示。");
                    return;
                }

                DateTime presentationDay = DateTime.Today;
                try
                {
                    IReadOnlyDictionary<string, string> installed = PlugPals.ReadInstalledVersions();
                    if (installed == null || installed.Count == 0)
                    {
                        s_AutomaticSnapshot.VisibilityCheck = null;
                        s_NextPackageReadAttempt = EditorApplication.timeSinceStartup + 1d;
                        SetAutomaticCheckState("waiting", "等待 Unity 提供当前已安装包状态；已查询的更新列表仍保留。");
                        return;
                    }
                    List<UpdateInfo> external = RefreshAutomaticUpdateInfos(s_AutomaticSnapshot.External, installed);
                    List<UpdateInfo> internalItems = RefreshAutomaticUpdateInfos(s_AutomaticSnapshot.Internal, installed);
                    if (!TryGetPresentationVisibility(external, internalItems, out bool allowCandidates)) return;
                    SkipConfig config = LoadConfigForDay(presentationDay);
                    external = FilterSkippedUpdates(external, false, config);
                    internalItems = FilterSkippedUpdates(internalItems, true, config);
                    if (s_AutomaticSnapshot.Supplemental)
                    {
                        PlugPals.RegistriesConfig registries = PlugPals.LoadRegistries();
                        IReadOnlyDictionary<string, string> presented = PresentedVersionsForDay(presentationDay);
                        external = FilterSupplementalUpdates(external, false, s_AutomaticSnapshot.ExternalUrl, registries.externalUrl, presented);
                        internalItems = FilterSupplementalUpdates(internalItems, true, s_AutomaticSnapshot.InternalUrl, registries.internalUrl, presented);
                    }
                    // 安装和人工窗口状态可能在查询、恢复或本地过滤期间改变，真正展示前最后读取一次。
                    reason = AutomaticWindowGate.ReadWaitReason(AutomaticWindowGate.Stage.UpdateWindow);
                    if (!string.IsNullOrEmpty(reason))
                    {
                        s_AutomaticSnapshot.VisibilityCheck = null;
                        SetAutomaticCheckState("waiting", reason);
                        return;
                    }
                    external = VisibleUpdates(external, allowCandidates);
                    internalItems = VisibleUpdates(internalItems, allowCandidates);
                    if (external.Count > 0 || internalItems.Count > 0)
                    {
                        if (!CheckUpdateWindow.TryOpenAutomatic(external, internalItems))
                        {
                            SetAutomaticCheckState("waiting", "已有更新窗口正在使用；保留查询结果，等待关闭后再展示，未覆盖窗口中的用户选择。");
                            return;
                        }
                        RememberAutomaticPresentation(presentationDay, external, internalItems);
                    }
                    CompleteAutomaticPresentation(presentationDay);
                }
                catch (Exception exception)
                {
                    if (s_AutomaticSnapshot?.Supplemental == true) ClearSupplementalSnapshot();
                    else FinishAutomaticCheckForDay(presentationDay);
                    SetAutomaticCheckState("blocked", "更新结果尚未展示；待修复后可重载恢复或从菜单手动检查，未写入跳过记录。");
                    Log.Warning(LogTag.Editor, "自动更新提示尚未展示：{0}", exception.Message);
                }
            }

            /// <summary>待展示结果含候选版本时才异步复核。核验未完成或需要重查时由原队列继续，不阻塞编辑器。</summary>
            private static bool TryGetPresentationVisibility(List<UpdateInfo> external, List<UpdateInfo> internalItems,
                out bool allowCandidates)
            {
                allowCandidates = false;
                if (!ContainsReleaseCandidates(external) && !ContainsReleaseCandidates(internalItems)) return true;
                if (UnityEngine.Resources.FindObjectsOfTypeAll<CheckUpdateWindow>().Length != 0)
                {
                    s_AutomaticSnapshot.VisibilityCheck = null;
                    s_NextPackageReadAttempt = EditorApplication.timeSinceStartup + 1d;
                    return false;
                }
                Task<bool> check = s_AutomaticSnapshot.VisibilityCheck ??= PlugPals.CanViewReleaseCandidatesAsync();
                if (!check.IsCompleted) return false;
                s_AutomaticSnapshot.VisibilityCheck = null;
                allowCandidates = check.Status == TaskStatus.RanToCompletion && check.Result;
                if (allowCandidates || s_RetriedVisibility ||
                    (!external.Exists(item => PlugPals.IsReleaseCandidate(item.LatestVersion)) &&
                     !internalItems.Exists(item => PlugPals.IsReleaseCandidate(item.LatestVersion)))) return true;

                // 快照每个包只有一个目标。换人后重查才能找回被候选版本替代的正式更新。
                s_RetriedVisibility = true;
                bool supplemental = s_AutomaticSnapshot.Supplemental;
                s_AutomaticSnapshot = null;
                if (supplemental)
                {
                    s_AutomaticCheckQueued = false;
                    var sources = PlugPals.LoadRegistries();
                    _ = CheckSupplementalAsync(sources.externalUrl, sources.internalUrl);
                }
                else SessionState.EraseString(c_AutomaticSnapshotSessionKey);
                return false;
            }

            /// <summary>保存已经取得的只读结果，等待安全展示；不提前过滤或写入跳过记录。</summary>
            /// <param name="external">公网仓库查询结果。</param>
            /// <param name="internalItems">内部仓库查询结果。</param>
            private static void QueueAutomaticPresentation(IReadOnlyList<UpdateInfo> external, IReadOnlyList<UpdateInfo> internalItems)
            {
                if (s_AutomaticStopping) return;
                string snapshot = SerializeAutomaticUpdateSnapshot(external, internalItems);
                SessionState.SetString(c_AutomaticSnapshotSessionKey, snapshot);
                s_AutomaticSnapshot = DeserializeAutomaticUpdateSnapshot(snapshot);
                AttachAutomaticStartupCheck();
                SetAutomaticCheckState("queued", "更新查询已结束，等待安全展示；不会因等待而重复请求仓库。");
            }

            /// <summary>按来源保留包名、版本和日志目标摘要，避免把仓库地址或网络原文写入会话。</summary>
            /// <param name="external">公网结果。</param>
            /// <param name="internalItems">内部结果。</param>
            /// <returns>供同一 Editor 会话跨重载恢复的短期 JSON。</returns>
            private static string SerializeAutomaticUpdateSnapshot(IReadOnlyList<UpdateInfo> external, IReadOnlyList<UpdateInfo> internalItems)
            {
                // 仅扩展本地快照，公开 UpdateInfo 的序列化结果保持原样。
                JArray Capture(IReadOnlyList<UpdateInfo> rows)
                {
                    var result = JArray.FromObject(rows ?? Array.Empty<UpdateInfo>());
                    for (int i = 0; i < result.Count; i++)
                        if (rows[i]?.ChangelogKey != null) result[i]["changelogKey"] = rows[i].ChangelogKey;
                    return result;
                }
                return new JObject
                {
                    ["schemaVersion"] = 1,
                    ["external"] = Capture(external),
                    ["internal"] = Capture(internalItems),
                }.ToString(Newtonsoft.Json.Formatting.None);
            }

            /// <summary>严格恢复本工具写入的待展示列表，错误缓存不被当作已经展示或已经跳过。</summary>
            /// <param name="json">会话中的短期结果。</param>
            /// <returns>保留两来源身份和原查询版本的列表。</returns>
            private static AutomaticUpdateSnapshot DeserializeAutomaticUpdateSnapshot(string json)
            {
                JObject document = JObject.Parse(json);
                if ((int?)document["schemaVersion"] != 1 || !(document["external"] is JArray external) || !(document["internal"] is JArray internalItems))
                    throw new InvalidOperationException("自动更新提示缓存结构无效。");
                // 旧快照仍能显示版本，不凭当前配置猜测当时的日志来源。
                List<UpdateInfo> Restore(JArray rows) => rows.Select(row => new UpdateInfo(
                    (string)row[nameof(UpdateInfo.PackageName)], (string)row[nameof(UpdateInfo.CurrentVersion)],
                    (string)row[nameof(UpdateInfo.LatestVersion)], (string)row["changelogKey"] ?? string.Empty)).ToList();
                var result = new AutomaticUpdateSnapshot
                {
                    External = Restore(external),
                    Internal = Restore(internalItems),
                };
                if (result.External.Concat(result.Internal).Any(item => item == null || string.IsNullOrEmpty(item.PackageName)
                    || string.IsNullOrEmpty(item.CurrentVersion) || string.IsNullOrEmpty(item.LatestVersion)))
                    throw new InvalidOperationException("自动更新提示缓存缺少包名或版本。");
                return result;
            }

            /// <summary>展示前重新读取的本地版本拥有优先权，等待期间已升级或已卸载的包不再提示旧更新。</summary>
            /// <param name="updates">已经查询的某一来源结果。</param>
            /// <param name="installed">当前实际安装版本。</param>
            /// <returns>仍有升级可用的结果；不访问网络、不改变远端最新版本。</returns>
            private static List<UpdateInfo> RefreshAutomaticUpdateInfos(IReadOnlyList<UpdateInfo> updates, IReadOnlyDictionary<string, string> installed)
            {
                var result = new List<UpdateInfo>();
                foreach (UpdateInfo item in updates)
                {
                    if (!installed.TryGetValue(item.PackageName, out string current) || PlugPals.CompareSemVer(item.LatestVersion, current) <= 0) continue;
                    result.Add(new UpdateInfo(item.PackageName, current, item.LatestVersion, item.ChangelogKey));
                }
                return result;
            }

            /// <summary>实际展示或确定无需提示后结束本轮队列，并清除已消费的待展示列表。</summary>
            /// <param name="day">本轮判定是否展示时所用的本地自然日。</param>
            private static void CompleteAutomaticPresentation(DateTime day)
            {
                if (s_AutomaticSnapshot?.Supplemental == true) ClearSupplementalSnapshot();
                else
                {
                    s_AutomaticSnapshot = null;
                    SessionState.EraseString(c_AutomaticSnapshotSessionKey);
                    FinishAutomaticCheckForDay(day);
                }
                SetAutomaticCheckState("complete", "本轮自动更新提示处理结束；更新检查不执行包升级。");
            }

            /// <summary>结束当天这轮自动检查，留下轻量日期检查供常开的编辑器跨日再次提醒。</summary>
            /// <param name="day">本轮实际处理的本地自然日。</param>
            private static void FinishAutomaticCheckForDay(DateTime day)
            {
                s_AutomaticCheckQueued = false;
                s_RetriedVisibility = false;
                s_LastAutomaticCheckDay = day;
            }

            /// <summary>域重载或退出时停止当前域回调，保留尚未展示的会话结果供重载恢复。</summary>
            private static void StopAutomaticStartupCheck()
            {
                s_AutomaticStopping = true;
                EditorApplication.update -= TryRunAutomaticStartupCheck;
                EditorApplication.focusChanged -= OnAutomaticFocusChanged;
                SetAutomaticCheckState("waiting-editor", "等待脚本重载；已完成查询的待展示结果会恢复。");
            }

            /// <summary>记录只读阶段和中文等待原因，不把普通查询完成当作包升级成功。</summary>
            /// <param name="phase">queued、waiting、querying、blocked、waiting-editor 或 complete。</param>
            /// <param name="reason">当前阶段的说明。</param>
            private static void SetAutomaticCheckState(string phase, string reason)
            {
                SessionState.SetString(c_AutomaticPhaseSessionKey, phase);
                SessionState.SetString(c_AutomaticWaitingReasonSessionKey, reason);
            }
        }
    }
}
