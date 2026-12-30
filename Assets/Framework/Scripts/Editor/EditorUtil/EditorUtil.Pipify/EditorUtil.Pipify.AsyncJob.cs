/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  EditorUtil.Pipify.AsyncJob.cs
 * author:    taoye
 * created:   2026/8/14
 * descrip:   Pipify 外部异步任务启动与状态查询
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.IO;
using Cysharp.Threading.Tasks;
using Newtonsoft.Json;
using NovaFramework.Runtime;
using UnityEditor;
using UnityEngine;
using Path = System.IO.Path;

namespace NovaFramework.Editor
{
    public static partial class EditorUtil
    {
        public static partial class Pipify
        {
            /// <summary>
            /// Pipify 外部任务状态。
            /// </summary>
            public enum BatchJobState
            {
                Waiting,
                Running,
                Succeeded,
                Failed,
                Interrupted,
            }

            /// <summary>
            /// Pipify 外部任务状态快照。
            /// </summary>
            public sealed class BatchJobSnapshot
            {
                [JsonProperty]
                public string JobId { get; internal set; }
                [JsonProperty]
                public string BatchName { get; internal set; }
                /// <summary>受控 Action 的已脱敏批次快照摘要。直接调用与旧任务没有此字段。</summary>
                [JsonProperty(NullValueHandling = NullValueHandling.Ignore)]
                internal string ActionBatchHash { get; set; }
                [JsonProperty]
                public BatchJobState State { get; internal set; }
                [JsonIgnore]
                public string StateName => State.ToString();
                [JsonProperty]
                public string Error { get; internal set; }
                [JsonProperty]
                public string QueuedAtUtc { get; internal set; }
                [JsonProperty]
                public string StartedAtUtc { get; internal set; }
                [JsonProperty]
                public string CompletedAtUtc { get; internal set; }
            }

            private static readonly BatchJobQueue s_BatchQueue = new BatchJobQueue(Path.Combine(
                Directory.GetParent(Application.dataPath)?.FullName ?? Directory.GetCurrentDirectory(),
                "Library/Nova/Pipify/Jobs"));

            /// <summary>受控操作与外部调用共用当前编辑器的作业队列。</summary>
            internal static BatchJobQueue JobQueue => s_BatchQueue;

            /// <summary>
            /// 启动供 Editor 外部调用的 Pipify 任务。
            /// 本方法只登记任务并立即返回任务编号，Batch 会在下一次 Editor update 中开始执行。
            /// </summary>
            /// <param name="batch">待执行 Batch。</param>
            /// <param name="overrides">参数覆盖字典；null 表示不覆盖。</param>
            /// <returns>用于查询状态的任务编号。</returns>
            public static string StartBatchJob(
                Batch batch,
                IReadOnlyDictionary<string, string> overrides)
            {
                return StartBatchJob(batch, overrides, ScheduleOnNextEditorUpdate, RunBatchForCliAsync);
            }

            /// <summary>
            /// 查询 Pipify 外部任务状态；任务编号不存在时返回 null。
            /// </summary>
            public static BatchJobSnapshot GetBatchJob(string jobId)
            {
                return s_BatchQueue.Get(jobId);
            }

            internal static string StartBatchJob(
                Batch batch,
                IReadOnlyDictionary<string, string> overrides,
                Action<Action> scheduler,
                Func<Batch, IReadOnlyDictionary<string, string>, UniTask> runner)
            {
                return StartBatchJob(batch, overrides, scheduler, runner, null);
            }

            /// <summary>
            /// 启动可在真实运行期持有外部资源租约的 Pipify 任务，供受控 Action 适配器使用。
            /// </summary>
            internal static string StartBatchJob(
                Batch batch,
                IReadOnlyDictionary<string, string> overrides,
                Action<Action> scheduler,
                Func<Batch, IReadOnlyDictionary<string, string>, UniTask> runner,
                Func<IDisposable> leaseFactory) =>
                StartBatchJob(batch, overrides, scheduler, runner, leaseFactory, null);

            /// <summary>首次登记即绑定本次受控快照，排队、完成和重载读取共用同一摘要。</summary>
            internal static string StartBatchJob(
                Batch batch,
                IReadOnlyDictionary<string, string> overrides,
                Action<Action> scheduler,
                Func<Batch, IReadOnlyDictionary<string, string>, UniTask> runner,
                Func<IDisposable> leaseFactory,
                string actionBatchHash)
            {
                return s_BatchQueue.Start(batch, overrides, scheduler, runner, leaseFactory, actionBatchHash);
            }

            /// <summary>在下一次更新前先注销回调，确保只调度一次。</summary>
            internal static void ScheduleOnNextEditorUpdate(Action callback)
            {
                EditorApplication.CallbackFunction scheduled = null;
                scheduled = () =>
                {
                    EditorApplication.update -= scheduled;
                    callback();
                };
                EditorApplication.update += scheduled;
            }

            /// <summary>只保留恢复所需的作业信息。批次参数与输入文件不随作业状态落盘。</summary>
            internal static string SerializeJob(BatchJobSnapshot snapshot, bool includeError)
            {
                var persisted = new BatchJobSnapshot
                {
                    JobId = snapshot.JobId,
                    BatchName = snapshot.BatchName,
                    ActionBatchHash = snapshot.ActionBatchHash,
                    State = snapshot.State,
                    Error = includeError ? snapshot.Error : "Batch 执行失败；详情请查看 Unity Console。",
                    QueuedAtUtc = snapshot.QueuedAtUtc,
                    StartedAtUtc = snapshot.StartedAtUtc,
                    CompletedAtUtc = snapshot.CompletedAtUtc,
                };
                return Util.Json.Serialize(persisted);
            }

            /// <summary>丢失内存后只恢复已知状态。未结束的任务标记中断，不能重新排队。</summary>
            internal static BatchJobSnapshot RestoreJob(string jobId, string json, out bool interrupted)
            {
                interrupted = false;
                var snapshot = Util.Json.Deserialize<BatchJobSnapshot>(json);
                if (snapshot == null || snapshot.JobId != jobId || !Enum.IsDefined(typeof(BatchJobState), snapshot.State))
                    return null;
                if (snapshot.State == BatchJobState.Waiting || snapshot.State == BatchJobState.Running)
                {
                    interrupted = true;
                    snapshot.State = BatchJobState.Interrupted;
                    snapshot.Error = "Unity 域重载或进程中断导致任务状态丢失，不会自动重放。";
                    snapshot.CompletedAtUtc = DateTime.UtcNow.ToString("O");
                }
                return snapshot;
            }

            /// <summary>活动任务和持久化目录归同一队列所有。重载后只恢复记录，不恢复调度。</summary>
            internal sealed class BatchJobQueue
            {
                private readonly Dictionary<string, BatchJobSnapshot> m_Jobs = new(StringComparer.Ordinal);
                private readonly string m_Directory;
                private readonly Action<string> m_ReportError;
                private string m_ActiveId;

                internal BatchJobQueue(string directory, Action<string> reportError = null)
                {
                    m_Directory = directory;
                    m_ReportError = reportError ?? (message => Log.Error(LogTag.Editor, "{0}{1}", c_LogPrefix, message));
                }

                /// <summary>首次写入排队记录前固定批次，实际运行前仍要检查等待期间的编辑。</summary>
                internal string Start(Batch batch, IReadOnlyDictionary<string, string> overrides,
                    Action<Action> scheduler, Func<Batch, IReadOnlyDictionary<string, string>, UniTask> runner,
                    Func<IDisposable> leaseFactory, string actionBatchHash)
                {
                    if (batch == null) throw new ArgumentNullException(nameof(batch));
                    if (scheduler == null) throw new ArgumentNullException(nameof(scheduler));
                    if (runner == null) throw new ArgumentNullException(nameof(runner));
                    if (m_ActiveId != null)
                        throw new InvalidOperationException($"{c_LogPrefix} 已有 Pipify 任务正在等待或执行：{m_ActiveId}");
                    Registry.EnsureAllStepsRegistered(batch);
                    var definition = new BatchRunGuard(batch, overrides);

                    var origin = NovaIssues.CurrentUsageOrigin;
                    var job = new BatchJobSnapshot
                    {
                        JobId = Guid.NewGuid().ToString("N"),
                        BatchName = batch.Name,
                        ActionBatchHash = actionBatchHash,
                        State = BatchJobState.Waiting,
                        QueuedAtUtc = DateTime.UtcNow.ToString("O"),
                    };
                    // 先取得可恢复的排队记录。首次保存失败时既不占用活动位置，也不调度。
                    Persist(job);
                    m_Jobs.Add(job.JobId, job);
                    m_ActiveId = job.JobId;
                    try
                    {
                        scheduler(() =>
                        {
                            // 调度者可能先登记回调再抛错，迟到或重复的回调不得再次执行。
                            if (m_ActiveId != job.JobId || job.State != BatchJobState.Waiting) return;
                            ExecuteAsync(job, batch, overrides, runner, leaseFactory, origin, definition).Forget();
                        });
                    }
                    catch (Exception ex)
                    {
                        if (job.State == BatchJobState.Waiting)
                        {
                            job.State = BatchJobState.Failed;
                            job.Error = ex.ToString();
                            Finish(job);
                        }
                        throw;
                    }
                    return job.JobId;
                }

                /// <summary>排队期间发生编辑时，保留失败记录。取得任务租约后仍须核对原计划才可运行。</summary>
                private async UniTask ExecuteAsync(BatchJobSnapshot job, Batch batch,
                    IReadOnlyDictionary<string, string> overrides,
                    Func<Batch, IReadOnlyDictionary<string, string>, UniTask> runner,
                    Func<IDisposable> leaseFactory, NovaIssues.UsageOrigin origin, BatchRunGuard definition)
                {
                    try
                    {
                        definition.RequireMatch(batch, overrides);
                        job.State = BatchJobState.Running;
                        job.StartedAtUtc = DateTime.UtcNow.ToString("O");
                        Persist(job);
                        using (origin.Enter())
                        using (leaseFactory?.Invoke())
                        {
                            definition.RequireMatch(batch, overrides);
                            await runner(batch, overrides);
                        }
                        job.State = BatchJobState.Succeeded;
                    }
                    catch (Exception ex)
                    {
                        job.State = BatchJobState.Failed;
                        job.Error = ex.ToString();
                        m_ReportError($"[Job {job.JobId}] Batch {job.BatchName} 执行失败：{ex}");
                    }
                    finally
                    {
                        Finish(job);
                    }
                }

                private void Finish(BatchJobSnapshot job)
                {
                    try
                    {
                        job.CompletedAtUtc = DateTime.UtcNow.ToString("O");
                        Persist(job);
                    }
                    catch (Exception ex)
                    {
                        // 最后一次持久化未确认时，不能用内存中的成功状态证明交付。
                        if (job.State == BatchJobState.Succeeded)
                        {
                            job.State = BatchJobState.Interrupted;
                            job.Error = "未能保存完成记录，请核对原始产物，不要重复执行。";
                        }
                        m_ReportError($"[Job {job.JobId}] 无法保存最终状态，请核对原始产物。{ex.GetType().Name}");
                    }
                    finally
                    {
                        if (m_ActiveId == job.JobId) m_ActiveId = null;
                    }
                }

                internal BatchJobSnapshot Get(string jobId)
                {
                    if (!Guid.TryParseExact(jobId, "N", out _)) return null;
                    if (m_Jobs.TryGetValue(jobId, out BatchJobSnapshot job)) return job;
                    string path = Path.Combine(m_Directory, jobId + ".json");
                    if (!File.Exists(path)) return null;
                    try
                    {
                        job = RestoreJob(jobId, File.ReadAllText(path), out bool interrupted);
                        if (job == null) return null;
                        if (interrupted) Persist(job);
                        m_Jobs.Add(jobId, job);
                        return job;
                    }
                    catch (Exception ex)
                    {
                        Log.Warning(LogTag.Editor, "{0} 无法读取 Pipify Job {1}：{2}", c_LogPrefix, jobId, ex.Message);
                        return null;
                    }
                }

                /// <summary>用同目录临时文件替换快照。不能替换时保留上一次完整记录。</summary>
                private void Persist(BatchJobSnapshot job)
                {
                    Directory.CreateDirectory(m_Directory);
                    string path = Path.Combine(m_Directory, job.JobId + ".json");
                    string temp = path + "." + Guid.NewGuid().ToString("N") + ".tmp";
                    try
                    {
                        File.WriteAllText(temp, SerializeJob(job, job.State != BatchJobState.Failed));
                        if (File.Exists(path)) File.Replace(temp, path, null);
                        else File.Move(temp, path);
                    }
                    finally
                    {
                        if (File.Exists(temp)) File.Delete(temp);
                    }
                }
            }
        }
    }
}
