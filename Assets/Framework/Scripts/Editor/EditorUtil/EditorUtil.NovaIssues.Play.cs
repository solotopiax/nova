/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename: EditorUtil.NovaIssues.Play.cs
 * descrip:  归集 Editor Play 阶段的框架运行证据。
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.Linq;
using Newtonsoft.Json.Linq;
using NovaFramework.Runtime;
using SqlCipher4Unity3D;
using UnityEditor;

namespace NovaFramework.Editor
{
    public static partial class EditorUtil
    {
        internal static partial class NovaIssues
        {
            private const string c_PlayAttemptKey = "Nova.Issues.EditorPlay";
            private const double c_PlayCallsIntervalSeconds = 15;
            private static readonly EditorPlayModule[] s_PlayModules =
                (EditorPlayModule[])Enum.GetValues(typeof(EditorPlayModule));
            private const int c_PlayCallBatchSize = 500;
            private const int c_PlayReportLimit = 20;
            private const int c_PlayWindowSeconds = 60;
            private static readonly LinkedList<List<long>>[] s_PlayCallBatches = new LinkedList<List<long>>[s_PlayModules.Length];
            // 域重载后的首帧也能记录调用，框架包归属由已有工作区检查更新。
            private static volatile bool s_CollectPlayCalls = true;
            private static string s_PlayAttempt;
            private static double s_NextPlayCallsReport;

            /// <summary>只在消费工程的调用点记录秒级时间。高频入口仅写内存。</summary>
            private static void ObservePlayCall(EditorPlayModule module)
            {
                if (!s_CollectPlayCalls)
                    return;
                long stamp = Now();
                lock (s_PlayCallBatches)
                {
                    var batches = s_PlayCallBatches[(int)module] ??= new LinkedList<List<long>>();
                    if (batches.Last == null || batches.Last.Value.Count == c_PlayCallBatchSize)
                        batches.AddLast(new List<long>());
                    batches.Last.Value.Add(stamp);
                }
            }

            /// <summary>定时提交。积压时逐帧提交每个模块的一批，避免在一帧处理整段高频调用。</summary>
            private static void PollPlayCalls(double editorTime)
            {
                if (editorTime < s_NextPlayCallsReport)
                    return;
                bool more = FlushPlayCalls(oneBatchPerModule: true);
                s_NextPlayCallsReport = more ? editorTime : editorTime + c_PlayCallsIntervalSeconds;
            }

            /// <summary>退出和重载前提交全部批次，入队失败的批次保留原时间等待重试。</summary>
            private static bool FlushPlayCalls(bool oneBatchPerModule = false)
            {
                bool more = false;
                foreach (var module in s_PlayModules)
                {
                    while (true)
                    {
                        List<long> times;
                        lock (s_PlayCallBatches)
                        {
                            var batches = s_PlayCallBatches[(int)module];
                            if (batches?.First == null)
                                break;
                            times = batches.First.Value;
                            batches.RemoveFirst();
                        }
                        if (!ObserveImplementation("editor-module", "success", step: module.ToString().ToLowerInvariant(),
                                callTimes: times, origin: UsageOrigin.Editor))
                        {
                            lock (s_PlayCallBatches)
                                s_PlayCallBatches[(int)module].AddFirst(times);
                            break;
                        }
                        if (oneBatchPerModule)
                        {
                            lock (s_PlayCallBatches)
                                more |= s_PlayCallBatches[(int)module].Count != 0;
                            break;
                        }
                    }
                }
                return more;
            }

            /// <summary>只合并带逐次时间的成功模块调用，旧版场次和关键操作沿用原入口。</summary>
            private static bool IsPlayUsage(JObject data) =>
                ReportText(data, "stage") == "editor-module" && ReportText(data, "outcome") == "success" &&
                data["call_times"] is JArray { Count: > 0 and <= c_PlayCallBatchSize } times &&
                JToken.DeepEquals(data["calls"], new JValue(times.Count));

            /// <summary>同一分钟内完成的批次一起就绪。仅延迟发送，原编号、发生时间和落盘时机不变。</summary>
            internal static long PlayReadyAt(long stamp) => stamp - stamp % c_PlayWindowSeconds + c_PlayWindowSeconds;

            /// <summary>将旧版尚未打包的 Play 记录按原编号原子移出快照队列，返回是否还有需要采样的操作。</summary>
            internal static bool RestorePendingFacts(SQLiteConnection db)
            {
                if (ReadState(db, c_PendingSnapshotFacts) is not JArray { Count: > 0 } pending)
                    return false;
                if (!pending.OfType<JObject>().Any(IsPlayUsage) || RawState(db, "workspace") is not string workspace)
                    return true;
                db.RunInTransaction(() =>
                {
                    pending = ReadState(db, c_PendingSnapshotFacts) as JArray ?? new JArray();
                    var remaining = new JArray();
                    foreach (JToken item in pending)
                    {
                        if (item is not JObject fact || !IsPlayUsage(fact) ||
                            ReportText(fact, "id") is not string id || !Guid.TryParseExact(id, "N", out _) ||
                            fact["observed_at"]?.Type != JTokenType.Integer)
                        {
                            remaining.Add(item);
                            continue;
                        }
                        long at = (long)fact["observed_at"];
                        fact.Remove("id");
                        fact.Remove("observed_at");
                        // outbox 和已确认回执均以原编号去重，升级或重载后重复执行不会加倍。
                        AppendReport(db, workspace, id, at, "implementation", fact);
                    }
                    SaveState(db, c_PendingSnapshotFacts, remaining);
                    pending = remaining;
                });
                return pending.Count > 0;
            }

            /// <summary>仅压缩传输副本。同秒相邻的调用合并为次数，时钟回拨时仍保留原顺序，兼容单报摘要。</summary>
            internal static JObject CompactPlayReport(JObject report)
            {
                var copy = (JObject)report.DeepClone();
                var data = (JObject)copy["data"];
                var times = (JArray)data["call_times"];
                var counts = new JArray();
                for (int i = 0; i < times.Count;)
                {
                    int start = i++;
                    while (i < times.Count && JToken.DeepEquals(times[i], times[start])) i++;
                    counts.Add(new JArray(times[start], i - start));
                }
                data.Remove("call_times");
                data["call_counts"] = counts;
                return copy;
            }

            /// <summary>仅成功的配置加载和表注册可一起传输，失败和导出始终按原规则单独取证。</summary>
            private static bool IsPreparation(JObject data) =>
                ReportText(data, "stage") is "config-load" or "table-ready" && ReportText(data, "outcome") == "success";

            /// <summary>同一工作区相邻的准备记录共享首条发生后五秒的发送时间，不推迟已就绪的旧记录。</summary>
            private static long PreparationReadyAt(SQLiteConnection db, long stamp)
            {
                const string key = "preparation_ready_at";
                long next = (long?)ReadState(db, key) ?? 0;
                if (stamp < next && next <= stamp + 5) return next;
                next = stamp + 5;
                SaveState(db, key, new JValue(next));
                return next;
            }

            /// <summary>表注册成功属于准备情况，与业务取表使用不同。</summary>
            private static void ObserveTablesReady()
            {
                ObserveImplementation("table-ready", "success",
                    reportId: EventId("editor-play-table-ready", CurrentPlayAttempt()));
            }

            /// <summary>同一 Play 在脚本重载前后沿用同一会话编号。</summary>
            private static string CurrentPlayAttempt()
            {
                if (s_PlayAttempt != null)
                    return s_PlayAttempt;
                s_PlayAttempt = SessionState.GetString(c_PlayAttemptKey, string.Empty);
                if (s_PlayAttempt.Length == 0)
                {
                    s_PlayAttempt = Guid.NewGuid().ToString("N");
                    SessionState.SetString(c_PlayAttemptKey, s_PlayAttempt);
                }
                return s_PlayAttempt;
            }
        }
    }
}
