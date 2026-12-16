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
            private static readonly PlayCallBuffer[] s_PlayCallBatches = s_PlayModules.Select(_ => new PlayCallBuffer()).ToArray();
            // 只有当前域仍能追加调用。旧域意外中断时，下次打开工程可从最后一次落盘恢复。
            private const string c_PlayDraftPrefix = "play_draft.";
            private static readonly string s_PlayDraftOwner = Guid.NewGuid().ToString("N");
            private static bool s_PlayDraftsRestored;
            // 域重载后的首帧也能记录调用，框架包归属由已有工作区检查更新。
            private static volatile bool s_CollectPlayCalls = true;
            private static string s_PlayAttempt;
            private static double s_NextPlayCallsReport;

            /// <summary>一个模块独占一条按发生顺序排列的队列。每个分钟批次从首次保存到最终入队沿用同一编号。</summary>
            internal sealed class PlayCallBuffer
            {
                private sealed class Batch
                {
                    internal readonly List<long> Times = new();
                    internal string Id;
                    internal int Saved;
                    internal long ReadyAt;
                }

                private readonly LinkedList<Batch> _batches = new();

                /// <summary>按调用秒所属的自然分钟分批。时间回拨也不排序，不跨分钟拼接。</summary>
                internal void Add(long stamp)
                {
                    long readyAt = PlayReadyAt(stamp);
                    lock (_batches)
                    {
                        var batch = _batches.Last?.Value;
                        if (batch == null || batch.ReadyAt != readyAt || batch.Times.Count == c_PlayCallBatchSize)
                            batch = _batches.AddLast(new Batch { ReadyAt = readyAt }).Value;
                        batch.Times.Add(stamp);
                    }
                }

                /// <summary>定时保存当前分钟的累计副本。满批、跨分钟或强制收尾时才提交，失败后仍从原批重试。</summary>
                internal bool Flush(long now, bool finish, Func<string, List<long>, bool, bool> submit)
                {
                    while (true)
                    {
                        Batch batch;
                        List<long> times;
                        bool draft;
                        lock (_batches)
                        {
                            batch = _batches.First?.Value;
                            if (batch == null) return false;
                            draft = !finish && _batches.Count == 1 && batch.ReadyAt == PlayReadyAt(now) &&
                                    batch.Times.Count < c_PlayCallBatchSize;
                            if (draft && batch.Saved == batch.Times.Count) return false;
                            if (!draft) _batches.RemoveFirst();
                            times = draft ? new List<long>(batch.Times) : batch.Times;
                        }
                        // 调用方只在主线程提交；不在锁内查询包或写入后台队列。
                        batch.Id ??= Guid.NewGuid().ToString("N");
                        if (!submit(batch.Id, times, draft))
                        {
                            if (!draft) lock (_batches) _batches.AddFirst(batch);
                            return false;
                        }
                        if (draft)
                        {
                            batch.Saved = times.Count;
                            return false;
                        }
                        if (!finish)
                        {
                            lock (_batches) return _batches.Count != 0;
                        }
                    }
                }
            }

            /// <summary>只在消费工程的调用点记录秒级时间。高频入口仅写内存。</summary>
            private static void ObservePlayCall(EditorPlayModule module)
            {
                if (s_CollectPlayCalls) s_PlayCallBatches[(int)module].Add(Now());
            }

            /// <summary>每 15 秒保存进度，整分钟及时提交。积压时每帧每个模块最多处理一批。</summary>
            private static void PollPlayCalls(double editorTime)
            {
                if (editorTime < s_NextPlayCallsReport)
                    return;
                long now = Now();
                bool more = FlushPlayCalls(oneBatchPerModule: true);
                s_NextPlayCallsReport = more ? editorTime : editorTime + Math.Min(c_PlayCallsIntervalSeconds, PlayReadyAt(now) - now);
            }

            /// <summary>退出和重载前提交全部批次，定时收集只将未满的当前分钟保存到本地。</summary>
            private static bool FlushPlayCalls(bool oneBatchPerModule = false)
            {
                bool more = false;
                long now = Now();
                foreach (var module in s_PlayModules)
                {
                    more |= s_PlayCallBatches[(int)module].Flush(now, !oneBatchPerModule, (id, times, draft) =>
                        ObserveImplementation("editor-module", "success", step: module.ToString().ToLowerInvariant(),
                            reportId: id, callTimes: times, origin: UsageOrigin.Editor, playDraft: draft));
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

            /// <summary>在记录事件的事务内只更新累计草稿。生成正式报告后，重放旧进度也不能改写待发或已确认的正文。</summary>
            private static void RecordPlayBatch(SQLiteConnection db, string workspace, string id, long stamp,
                JObject data, string owner)
            {
                string key = c_PlayDraftPrefix + id;
                if (owner == null)
                {
                    AppendReport(db, workspace, id, stamp, "implementation", data);
                    db.Execute("DELETE FROM state WHERE key=?", key);
                    return;
                }
                if (db.ExecuteScalar<int>(@"SELECT EXISTS(SELECT 1 FROM outbox WHERE id=?
                    UNION ALL SELECT 1 FROM report_receipts WHERE id=?)", id, id) != 0)
                    return;
                // 重载和退出可能重放同一队列。用累计次数判断新旧，不能依赖可能回拨的时钟。
                if (ReadState(db, key) is JObject saved && (int)saved["data"]["calls"] >= (int)data["calls"])
                    return;
                SaveState(db, key, new JObject
                {
                    ["owner"] = owner, ["workspace"] = workspace, ["observed_at"] = stamp, ["data"] = data
                });
            }

            /// <summary>异常退出后按原编号补交最后一次保存的调用。跳过本域还在收集的批次，旧工作区和损坏的记录保持原样。</summary>
            internal static void RestorePlayDrafts(SQLiteConnection db)
            {
                string workspace = RawState(db, "workspace");
                if (workspace == null) return;
                foreach (string key in db.QueryScalars<string>("SELECT key FROM state WHERE key GLOB ?", c_PlayDraftPrefix + "*"))
                {
                    string id = key.Substring(c_PlayDraftPrefix.Length);
                    if (!Guid.TryParseExact(id, "N", out _)) continue;
                    db.RunInTransaction(() =>
                    {
                        string raw = RawState(db, key);
                        if (raw == null || ReadQueuedReport(raw) is not JObject saved ||
                            ReportText(saved, "owner") == s_PlayDraftOwner || ReportText(saved, "workspace") != workspace ||
                            saved["observed_at"]?.Type != JTokenType.Integer ||
                            saved["data"] is not JObject data || !IsPlayUsage(data)) return;
                        RecordPlayBatch(db, workspace, id, (long)saved["observed_at"], data, null);
                    });
                }
            }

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
