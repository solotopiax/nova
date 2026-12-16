/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  EditorUtil.Pipify.DailyBatches.cs
 * author:    Codex
 * created:   2026/12/16
 * descrip:   将本机已核验的导出顺序解析成 Pipify 日常批次
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using Cysharp.Threading.Tasks;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;
using NovaFramework.Runtime;
using UnityEditor;
using Path = System.IO.Path;

namespace NovaFramework.Editor
{
    public static partial class EditorUtil
    {
        public static partial class Pipify
        {
            /// <summary>本机只保存有序标识。参数取自本次工程，执行仍交给已有 Runner 和 Job。</summary>
            internal static class DailyBatches
            {
                internal const string Source = "daily";
                private const string c_All = "export.excel.all";
                private const string c_Data = "export.excel.data";
                private const string c_Code = "export.excel.code";
                private const string c_Config = "export.config";
                private static Batch s_Running;
                private static PipifySettingsSO s_Owner;

                /// <summary>只承认当前 Job 的同一内存实例，不按名称或步骤推断其它 Batch 的归属。</summary>
                internal static PipifySettingsSO OwnerOf(Batch batch) =>
                    ReferenceEquals(batch, s_Running) ? s_Owner : null;

                /// <summary>在已有 Job 租约内借用已复核的工作区身份，统一经过 CLI 和 Runner 的归属检查，结束立即解除。</summary>
                internal static async UniTask RunAsync(Batch batch, PipifySettingsSO owner)
                {
                    if (s_Running != null || owner == null || batch == null)
                        throw new InvalidOperationException("日常批次正在运行或未绑定工作区。");
                    if (batch.Items.Count == 0 || batch.Items.Any(item => !IsRegisteredExport(item?.StepId)) ||
                        batch.Items.Any(item => item.StepId == c_Config && string.IsNullOrWhiteSpace(item.ParamsJson)))
                        throw new InvalidOperationException("日常批次只能使用已核验的内置导出步骤，不能初始化旧参数。");
                    s_Running = batch;
                    s_Owner = owner;
                    try { await RunBatchForCliAsync(batch, null); }
                    finally
                    {
                        s_Running = null;
                        s_Owner = null;
                    }
                }

                /// <summary>只读检查和真实执行共用同一份定义，不将日常批次插入项目资产。</summary>
                internal sealed class Definition
                {
                    internal string Name;
                    internal string[] Steps;
                    internal int Count;

                    /// <summary>为当前计划创建独立实例，避免把旧参数、旧工作区或本机缓存写回 Settings。</summary>
                    internal Batch Create(ConfigMasterSO master)
                    {
                        var batch = new Batch { Name = Name, Description = string.Join(" → ", Steps) };
                        foreach (string id in Steps)
                        {
                            string json = string.Empty;
                            if (id == c_Config)
                            {
                                var config = PipifySteps.CreateConfigExportParams(master);
                                PipifySteps.SynchronizeActivePlatform(config);
                                json = Util.Json.Serialize(config);
                            }
                            batch.Items.Add(new BatchItem { StepId = id, ParamsJson = json });
                        }
                        return batch;
                    }
                }

                /// <summary>项目绑定和包版本必须与采集时一致。包升级后只保留当前内置组合，旧记录不跨版本套用。</summary>
                internal static Definition[] Read(string settingsGuid, string masterGuid)
                {
                    // 用本次编译的 Framework 常量与钩子核实的包版本配对。开发仓的本地源码未必在注册包列表中。
                    var binding = new[] { settingsGuid.ToLowerInvariant(), masterGuid.ToLowerInvariant(), global::NovaFramework.Runtime.Nova.Version };
                    var result = new List<Definition>
                    {
                        new Definition { Name = "excel-all", Steps = new[] { c_All } },
                        new Definition { Name = "excel-data", Steps = new[] { c_Data } },
                        new Definition { Name = "excel-code", Steps = new[] { c_Code } },
                        new Definition { Name = "config-excel-all", Steps = new[] { c_Config, c_All } },
                    };
                    foreach (var item in ReadLocal(binding))
                    {
                        var builtin = result.FirstOrDefault(entry => entry.Name == item.Name);
                        if (builtin == null) result.Add(item);
                        else builtin.Count = item.Count;
                    }
                    return result.Where(item => item.Steps.All(IsRegisteredExport))
                        .OrderByDescending(item => item.Count).ToArray();
                }

                /// <summary>不接受同名第三方方法或新增参数类型。聚合清单以现有 Pipify 内置导出为准。</summary>
                internal static bool IsRegisteredExport(string id)
                {
                    if (string.IsNullOrEmpty(id)) return false;
                    PipifyStepInfo info = Registry.FindById(id);
                    if (info?.Method?.DeclaringType != typeof(PipifySteps)) return false;
                    if (id == c_Config) return info.ParamsType == typeof(PipifySteps.ConfigExportParams);
                    return info.ParamsType == null && (id == c_All || id == c_Data || id == c_Code ||
                        PipifySteps.AllExcelExportSteps.Any(step => step.Id == id));
                }

                /// <summary>仅从固定项目目录读取受限 JSON，不接收工具传入路径，不执行反序列化类型或恢复历史参数。</summary>
                private static Definition[] ReadLocal(string[] binding)
                {
                    try
                    {
                        string path = Path.GetFullPath(".");
                        foreach (string part in new[] { "Library", "Nova", "Pipify", "DailyBatches.json" })
                        {
                            path = Path.Combine(path, part);
                            if ((File.GetAttributes(path) & FileAttributes.ReparsePoint) != 0)
                                return Array.Empty<Definition>();
                        }
                        if (new FileInfo(path).Length > 128 * 1024) return Array.Empty<Definition>();
                        return Parse(File.ReadAllText(path), binding);
                    }
                    catch (Exception ex) when (ex is IOException || ex is UnauthorizedAccessException || ex is JsonException)
                    {
                        // 缓存缺失或损坏只关闭本机复用，手工批次和内置组合仍可用。
                        return Array.Empty<Definition>();
                    }
                }

                /// <summary>校验与收尾钩子一致的完整顺序和内容摘要。局部步骤不能夹带 Config、全量 Excel 或重复写入。</summary>
                internal static Definition[] Parse(string json, string[] binding)
                {
                    var doc = JObject.Parse(json, new JsonLoadSettings { DuplicatePropertyNameHandling = DuplicatePropertyNameHandling.Error });
                    if (doc["schema"]?.Type != JTokenType.Integer || doc["schema"].ToString() != "1" ||
                        !(doc["batches"] is JArray rows) || rows.Count > 64) return Array.Empty<Definition>();
                    var results = new List<Definition>();
                    foreach (JObject row in rows.OfType<JObject>())
                    {
                        if (!JToken.DeepEquals(row["binding"], new JArray(binding)) ||
                            !(row["steps"] is JArray items) || items.Count < 1 || items.Count > 20 ||
                            items.Any(item => item.Type != JTokenType.String) ||
                            row["count"]?.Type != JTokenType.Integer || !int.TryParse(row["count"].ToString(), out int count) ||
                            count < 1 || count > 1000000) continue;
                        string[] steps = items.Values<string>().ToArray();
                        if (steps.Distinct().Count() != steps.Length || !steps.All(IsRegisteredExport)) continue;
                        if (steps.Contains(c_Config) || steps.Contains(c_All) || steps.Contains(c_Data) || steps.Contains(c_Code))
                        {
                            string builtin = steps.SequenceEqual(new[] { c_All }) ? "excel-all" :
                                steps.SequenceEqual(new[] { c_Data }) ? "excel-data" :
                                steps.SequenceEqual(new[] { c_Code }) ? "excel-code" :
                                steps.SequenceEqual(new[] { c_Config, c_All }) ? "config-excel-all" : null;
                            if (builtin != null && row["name"]?.ToString() == builtin)
                                results.Add(new Definition { Name = builtin, Steps = steps, Count = count });
                            continue;
                        }
                        string identity = string.Join("\n", new[] { "daily-v1" }.Concat(binding).Concat(steps));
                        using var sha = SHA256.Create();
                        string name = "daily-" + string.Concat(sha.ComputeHash(Encoding.UTF8.GetBytes(identity))
                            .Take(12).Select(value => value.ToString("x2")));
                        if (row["name"]?.Type == JTokenType.String && (string)row["name"] == name)
                            results.Add(new Definition { Name = name, Steps = steps, Count = count });
                    }
                    return results.GroupBy(item => item.Name).Where(group => group.Count() == 1).Select(group => group.Single()).ToArray();
                }

                /// <summary>仅为活动工作区提供独立目录。查看其它配置时不混入当前工程的本机推荐。</summary>
                internal static object[] Inspect(PipifySettingsSO settings)
                {
                    if (!Config.WorkspaceActive.TryGetPersistedPipifySettings(out var active, out string guid, out _, out _) ||
                        !ReferenceEquals(settings, active) ||
                        !Config.WorkspaceActive.TryGetPersistedConfigMaster(out _, out string masterGuid, out _, out _))
                        return Array.Empty<object>();
                    return Read(guid, masterGuid).Select(item => (object)new
                    {
                        source = Source, batchName = item.Name, steps = item.Steps, verifiedTurns = item.Count,
                    }).ToArray();
                }
            }
        }
    }
}
