/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  EditorUtil.Config.MaterialImportPlan.cs
 * author:    Nova
 * created:   2026/12/09
 * descrip:   在独立配置副本预演运营物料，确认后核对目标、保存并读回
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using Newtonsoft.Json.Linq;
using NovaFramework.Runtime;
using UnityEditor;
using UnityEngine;
using Coord = NovaFramework.Editor.EditorUtil.Config.DimensionProjector.Coord;
using Projector = NovaFramework.Editor.EditorUtil.Config.DimensionProjector;
using Panels = NovaFramework.Editor.EditorUtil.Config.PanelEditing;

namespace NovaFramework.Editor
{
    public static partial class EditorUtil
    {
        public static partial class Config
        {
            /// <summary>
            /// 当前配置与预演结果之间的变化，每个比较项只属于其中一类。
            /// </summary>
            internal enum MaterialImportChange { Unchanged, Added, Removed, Modified }

            /// <summary>
            /// 已比较的字段；相同项只保留名称和适用范围，不重复保存原值。
            /// </summary>
            internal sealed class MaterialImportRow
            {
                internal readonly string Module, Field, Before, After;
                internal readonly MaterialImportChange Change;
                internal readonly bool IsAdIdMembershipChange;
                internal string PreviousScope;
                internal readonly List<string> Scopes = new();
                internal readonly HashSet<Coord> Coordinates = new();

                internal MaterialImportRow(string module, string field, string before, string after, bool isAdIdGroup = false)
                {
                    Module = module;
                    Field = field;
                    if (string.Equals(before, after, StringComparison.Ordinal))
                    {
                        Change = MaterialImportChange.Unchanged;
                        return;
                    }
                    Before = before;
                    After = after;
                    bool hadValue = !string.IsNullOrWhiteSpace(before);
                    bool hasValue = !string.IsNullOrWhiteSpace(after);
                    if (hadValue != hasValue)
                        Change = hasValue ? MaterialImportChange.Added : MaterialImportChange.Removed;
                    else if (isAdIdGroup && hadValue)
                    {
                        Change = CompareAdIds(before, after);
                        IsAdIdMembershipChange = Change == MaterialImportChange.Added || Change == MaterialImportChange.Removed;
                    }
                    else Change = MaterialImportChange.Modified;
                }

                /// <summary>
                /// 组内按顺序尝试 ID。仅插入或移除成员时标注增删，替换、调序和仅改分隔符均标注修改。
                /// </summary>
                private static MaterialImportChange CompareAdIds(string before, string after)
                {
                    string[] previous = before.Split(',', '|');
                    string[] proposed = after.Split(',', '|');
                    if (previous.Length == proposed.Length || previous.Any(string.IsNullOrWhiteSpace) || proposed.Any(string.IsNullOrWhiteSpace))
                        return MaterialImportChange.Modified;
                    bool adding = proposed.Length > previous.Length;
                    var shorter = adding ? previous : proposed;
                    var longer = adding ? proposed : previous;
                    int matched = 0;
                    foreach (var id in longer)
                    {
                        if (!string.Equals(id.Trim(), shorter[matched].Trim(), StringComparison.Ordinal)) continue;
                        if (++matched == shorter.Length) return adding ? MaterialImportChange.Added : MaterialImportChange.Removed;
                    }
                    return MaterialImportChange.Modified;
                }
            }

            /// <summary>
            /// 一个物料模块的可写差异和参与比较的相同项。
            /// </summary>
            internal sealed class MaterialImportModule
            {
                internal string Name, ComparedModes, CurrentDimensions, ProposedDimensions;
                internal bool HasIncludedFields;
                internal readonly MaterialImportRow[] Changes, Matches;
                internal readonly int AddedCount, RemovedCount;
                internal int ModifiedCount => Changes.Length - AddedCount - RemovedCount;
                internal int DifferenceCount => Changes.Length;

                internal MaterialImportModule(MaterialImportRow[] rows)
                {
                    Changes = rows.Where(row => row.Change != MaterialImportChange.Unchanged).ToArray();
                    Matches = rows.Where(row => row.Change == MaterialImportChange.Unchanged).ToArray();
                    AddedCount = Changes.Count(row => row.Change == MaterialImportChange.Added);
                    RemovedCount = Changes.Count(row => row.Change == MaterialImportChange.Removed);
                }
            }

            /// <summary>
            /// 一服的交付决定。保留模块标识，供预演和窗口共用同一份比较范围。
            /// </summary>
            internal sealed class MaterialImportCoverage
            {
                internal readonly DevelopMode Mode;
                internal readonly string[] Included, Pending, Blocked, Skipped;
                private readonly MaterialDelivery m_Delivery;
                internal int Total => m_Delivery.Ids.Count;

                /// <summary>
                /// 获取本交付模块的显示名，包括未安装且本期未接入的模块。
                /// </summary>
                internal string DisplayName(string id) => m_Delivery.Label(id);

                /// <summary>
                /// 按本次交付实际声明的模块整理一服的确认决定，保留缺包且未接入的条目。
                /// </summary>
                internal MaterialImportCoverage(MaterialDelivery delivery, DevelopMode mode)
                {
                    m_Delivery = delivery;
                    Mode = mode;
                    var groups = delivery.Ids.ToLookup(mid => delivery.Decision(mid, mode));
                    Included = groups["included"].ToArray();
                    Pending = groups["pending"].ToArray();
                    Blocked = groups["blocked"].ToArray();
                    Skipped = groups["skipped"].ToArray();
                }
            }

            /// <summary>
            /// 冻结本次交付来源、设计态资产与预览副本，只有 Confirm 入口会写入。
            /// </summary>
            internal sealed class MaterialImportPlan : IDisposable
            {
                internal readonly ConfigMasterSO Master;
                internal readonly string TargetPath;
                internal readonly List<MaterialImportRow> Differences = new();
                internal readonly List<MaterialImportModule> Modules = new();
                internal readonly List<MaterialImportCoverage> Coverage = new();
                internal readonly List<string> Notices = new();
                internal readonly MaterialImportFiles Files;
                internal bool HasChanges => Differences.Count != 0;

                /// <summary>
                /// 预览与实际保存使用相同条件，只有附件变化时不把 Master 误报为必写目标。
                /// </summary>
                internal bool WritesMaster => Files.Entries.Any(file => file.Preview != null) || Panels.StateHash(m_Working) != m_MasterState;
                private readonly Dictionary<(string, string, string, string), MaterialImportRow> m_Distinct = new();
                private readonly Coord m_SaveCoordinate;
                private readonly string m_Guid, m_FileHash, m_MasterState;
                private ConfigMasterSO m_Working;
                private MaterialDelivery m_Delivery;
                private string[] m_SaveWarnings;
                private bool m_Consumed;

                /// <summary>
                /// 冻结目标 GUID、磁盘内容摘要和内存状态，用于确认前的变更检查。
                /// </summary>
                private MaterialImportPlan(ConfigMasterSO master, Coord coordinate)
                {
                    Master = master;
                    TargetPath = AssetDatabase.GetAssetPath(master);
                    Files = new MaterialImportFiles(TargetPath);
                    m_Guid = AssetDatabase.AssetPathToGUID(TargetPath);
                    m_FileHash = Hash(File.ReadAllBytes(TargetPath));
                    m_MasterState = Panels.StateHash(master);
                    m_SaveCoordinate = coordinate;
                }

                /// <summary>
                /// 使用本次已取得的在线正文预演。确认保存同一工作副本，期间不再次请求后台。
                /// </summary>
                internal static MaterialImportPlan PreviewOnline(ConfigMasterSO master, JObject materials, Coord coordinate)
                {
                    ValidateTarget(master);
                    return PreviewDelivery(master, MaterialDelivery.ParseModules(materials, MaterialRuleCatalog.Load()), coordinate);
                }

                /// <summary>
                /// 用确认时的同一份交付和坐标重新核对已保存的配置。结果仅供查看，保留保存回调的警告。
                /// </summary>
                internal MaterialImportPlan RecompareSaved()
                {
                    if (m_SaveWarnings == null || m_Working == null)
                        throw new InvalidOperationException("请先完成本次导入再核对保存结果。");
                    ValidateTarget(Master);
                    var result = PreviewDelivery(Master, m_Delivery, m_SaveCoordinate);
                    result.m_Consumed = true;
                    result.Notices.AddRange(m_SaveWarnings);
                    return result;
                }

                /// <summary>
                /// 优先核对目标设计态资产及未保存草稿，避免无效目标参与预览。
                /// </summary>
                private static void ValidateTarget(ConfigMasterSO master)
                {
                    if (master == null || !AssetDatabase.GetAssetPath(master).StartsWith("Assets/", StringComparison.Ordinal))
                        throw new InvalidOperationException("请先在 Config 窗口选择项目 Assets 内的 ConfigMaster。");
                    if (!Config.SchemaGuard.Validate(master, out string reason)) throw new InvalidOperationException(reason);
                    RequireClean(master);
                }

                /// <summary>
                /// 构建当前交付的差异计划，预演失败时释放隔离副本和附件。
                /// </summary>
                private static MaterialImportPlan PreviewDelivery(ConfigMasterSO master, MaterialDelivery delivery, Coord coordinate)
                {
                    var plan = new MaterialImportPlan(master, coordinate);
                    try
                    {
                        plan.Build(delivery);
                        plan.CheckIdentity();
                        return plan;
                    }
                    catch { plan.Dispose(); throw; }
                }

                /// <summary>
                /// 先推导满足每个物理坐标的最小维度，再在最终副本按框架维度与保存算法重放、核对。
                /// </summary>
                private void Build(MaterialDelivery delivery)
                {
                    m_Delivery = delivery;
                    m_Working = Clone(Master);
                    using (var so = new SerializedObject(m_Working))
                        Config.DesignTimeEditing.NormalizeWorkingCopy(m_Working, so, m_SaveCoordinate);
                    if (Panels.StateHash(m_Working) != m_MasterState)
                        throw new InvalidOperationException("当前配置需要先在 Config 中整理并保存，然后重新获取物料。");
                    var coordinates = m_Working.EditorEntries.SelectMany(row => new[] {
                        new Coord(row.Platform, row.Channel, DevelopMode.Debug), new Coord(row.Platform, row.Channel, DevelopMode.Release)
                    }).ToList();
                    if (!coordinates.Any(c => delivery.ContainsCoordinate(c.Platform, c.Channel)))
                        throw new InvalidOperationException("交付范围与当前配置没有共同的平台和渠道，无法同步接入开关。");
                    var modes = new[] { DevelopMode.Debug, DevelopMode.Release };
                    foreach (var mode in modes)
                    {
                        var coverage = new MaterialImportCoverage(delivery, mode);
                        Coverage.Add(coverage);
                        foreach (string mid in coverage.Included)
                            foreach (var row in delivery.SourceRows(mid, mode))
                                if (!coordinates.Any(c => c.Mode == mode && delivery.MatchesScope(mid, row, c.Platform, c.Channel)))
                                    throw new InvalidOperationException($"{m_Delivery.Label(mid)} · {ModeName(mode)} 有物料行在当前配置中找不到适用的平台和渠道。");
                    }
                    // 显式不接入也要比较开关；未安装的跳过项只显示在交付清单中。
                    var modules = delivery.Ids.Intersect(delivery.LocalIds)
                        .Where(mid => Coverage.Any(env => env.Included.Contains(mid) || env.Skipped.Contains(mid))).ToArray();
                    DetachSharedSdkInstances(modules);
                    var types = Config.SDKPluginScanner.ScanAll().ToLookup(entry => entry.ConfigType.FullName, entry => entry.ConfigType);
                    ConfigMasterSO probe = Clone(m_Working);
                    try
                    {
                        var panelsWithRows = ApplyRows(probe, delivery, modules, coordinates, types, false);
                        JObject desired = PreviewSnapshot(probe, coordinates);
                        using (var so = new SerializedObject(m_Working))
                        {
                            foreach (var panel in modules.GroupBy(mid => delivery.ConfigType(mid) ?? string.Empty))
                            {
                                // 单纯停用 SDK 不创建实例或无关的维度配置。
                                if (panelsWithRows.Contains(panel.Key))
                                    PrepareDimensions(so, desired, coordinates, panel.Key, string.Join(" / ", panel.Select(delivery.Label)));
                            }
                        }
                        ApplyRows(m_Working, delivery, modules, coordinates, types, true);
                        ApplySdkDecisions(delivery, modules);
                        JObject proposed = PreviewSnapshot(m_Working, coordinates);
                        foreach (string type in modules.Select(mid => m_Delivery.ConfigType(mid) ?? string.Empty).Distinct())
                            if (coordinates.Any(c => !JToken.DeepEquals(PanelValue(desired, c, type), PanelValue(proposed, c, type))))
                                throw new InvalidOperationException("维度调整后的结果与逐坐标预演不同，请核对已有面板配置。");
                        using (var so = new SerializedObject(m_Working))
                            Config.DesignTimeEditing.NormalizeWorkingCopy(m_Working, so, m_SaveCoordinate);
                        if (!JToken.DeepEquals(proposed, PreviewSnapshot(m_Working, coordinates)))
                            throw new InvalidOperationException("保存整理会改变已比较的配置，请检查该配置中的共享维度或缺失实例。");
                    }
                    finally { UnityEngine.Object.DestroyImmediate(probe); }
                    // 实验文件已在引用它的模块字段比较过路径和原文；Firebase 两个原件分别按其平台比较。
                    foreach (var file in Files.Entries.Where(item => item.FirebaseKey != null))
                    {
                        string name = file.FirebaseKey;
                        if (file.Changed && modes.Any(mode =>
                            !delivery.SourceRows("fire", mode).Any(row => row.Key == name)))
                            throw new InvalidOperationException($"两服共用 {name}，请核对并确认两服的文件后重新导入。");
                        var platform = name == "google-services.json" ? PlatformType.Android : PlatformType.iOS;
                        if (file.Changed && coordinates.Any(c => c.Platform == platform && !delivery.ContainsCoordinate(c.Platform, c.Channel)))
                            throw new InvalidOperationException($"{name} 由该平台所有渠道共用。项目交付缺少部分目标渠道，请核对范围后重新比较。");
                        Add(m_Delivery.Label("fire"), file.Path, file.Before, file.After,
                            scope: name == "google-services.json" ? "Android 文件" : "iOS 文件");
                    }
                    BuildModuleComparisons(delivery, modules, coordinates);
                }

                /// <summary>
                /// 在副本上按服补齐启用所需的配置实例，只在交付范围内写字段，返回需要重新计算维度的面板。
                /// </summary>
                private HashSet<string> ApplyRows(ConfigMasterSO copy, MaterialDelivery delivery, string[] modules, List<Coord> coordinates,
                    ILookup<string, Type> types, bool record)
                {
                    var panels = new HashSet<string>();
                    using var so = new SerializedObject(copy);
                    foreach (string mid in modules)
                    {
                        string typeName = delivery.ConfigType(mid);
                        string module = delivery.Label(mid);
                        bool adChannel = mid == "max" || mid == "admob";
                        var batches = new List<(Coord Coord, IReadOnlyList<MaterialRecord> Rows)>();
                        Type configType = null;
                        if (typeName != null && Coverage.Any(env => env.Included.Contains(mid)))
                        {
                            var candidates = types[typeName].ToArray();
                            if (candidates.Length == 0)
                                throw new InvalidOperationException($"{module} 所需 SDK 尚未安装到当前项目。请在 PlugPals 核对该模块后重新预览。");
                            if (candidates.Length > 1) throw new InvalidOperationException($"{module} 对应多个同名 SDK，请核对项目中安装的包。");
                            configType = candidates[0];
                        }
                        foreach (var c in coordinates)
                        {
                            string decision = delivery.Decision(mid, c.Mode);
                            if (decision != "included" && !(adChannel && decision == "skipped")) continue;
                            var entry = copy.EditorEntries.First(row => row.Platform == c.Platform && row.Channel == c.Channel);
                            if (decision == "skipped")
                            {
                                if (delivery.ContainsCoordinate(c.Platform, c.Channel) && HasAdChannel(copy, so, entry, c, typeName, mid, true))
                                    batches.Add((c, Array.Empty<MaterialRecord>()));
                                continue;
                            }
                            bool hasMax = mid == "max" && HasAdChannel(copy, so, entry, c, typeName, mid, false);
                            // 与配置树手动勾选一致，开关作用于整服。范围外只补缺失的默认实例，不复制交付字段。
                            if (configType != null && Config.SDKPluginScanner.EnsureInstance(entry, c.Mode, configType) && record)
                                Add(module, "SDK 配置实例", null, "添加", c);
                            var rows = delivery.Rows(mid, c.Platform, c.Channel, c.Mode, hasMax);
                            if (rows.Count == 0) continue;
                            if (mid == "max" && !hasMax && !rows.Any(row => MaterialImportFields.LocalAdRow(row, c.Platform))) continue;
                            batches.Add((c, rows));
                        }
                        if (batches.Count == 0) continue;
                        panels.Add(typeName ?? string.Empty);
                        so.Update();
                        foreach (var (c, rows) in batches)
                        {
                            var target = new Panels.Target { panel = mid == "app" ? "AppConfigs" : "SDK", configType = typeName,
                                platform = c.Platform.ToString(), channel = c.Channel.ToString(), developMode = c.Mode.ToString() };
                            SerializedProperty root = Panels.Locate(copy, so, target);
                            MaterialImportFields.ReportField report = (field, before, after, isAdIdGroup) =>
                            {
                                if (record) Add(module, field, before, after, c, isAdIdGroup: isAdIdGroup);
                            };
                            if (delivery.Decision(mid, c.Mode) == "skipped")
                                MaterialImportFields.DisableAdChannel(mid, root, report);
                            else MaterialImportFields.Apply(mid, root, rows, Files, c.Platform, report);
                        }
                        so.ApplyModifiedPropertiesWithoutUndo();
                    }
                    return panels;
                }

                /// <summary>
                /// 旧版资产可能跨坐标复用同一个托管对象。先在内存中解开这种引用，保证逐格预演不会串改其他服。
                /// </summary>
                private void DetachSharedSdkInstances(string[] modules)
                {
                    var delivered = new HashSet<string>(modules.Select(m_Delivery.ConfigType).Where(type => type != null));
                    if (delivered.Count == 0) return;
                    var seen = new HashSet<long>();
                    var raw = JObject.Parse(Config.CoordinatePatchService.Snapshot(m_Working));
                    bool aliases = raw.Descendants().OfType<JObject>().Any(node => node.Count == 1 && node["rid"]?.Type == JTokenType.Integer &&
                        (long)node["rid"] >= 0 && !seen.Add((long)node["rid"]));
                    if (!aliases) return;
                    foreach (var slot in m_Working.EditorEntries.SelectMany(entry => entry.SDKConfigsByMode))
                    {
                        for (int i = 0; i < slot.SDKConfigs.Count; i++)
                        {
                            var config = slot.SDKConfigs[i];
                            if (config != null && delivered.Contains(config.GetType().FullName))
                                slot.SDKConfigs[i] = (ISDKPluginConfig)Projector.DeepCloneManagedRef(config);
                        }
                    }
                    if (Panels.StateHash(m_Working) != m_MasterState)
                        throw new InvalidOperationException("无法在保留现有配置值的情况下拆分共享 SDK 实例。");
                }

                /// <summary>
                /// 读取指定坐标的广告渠道实例，按用途区分已配置和已启用。
                /// </summary>
                private static bool HasAdChannel(ConfigMasterSO copy, SerializedObject so, PlatformChannelEntry entry, Coord c,
                    string type, string mid, bool requireEnabled)
                {
                    if (entry.SDKConfigsByMode.FirstOrDefault(slot => slot.Mode == c.Mode)?.SDKConfigs
                            .Any(item => item?.GetType().FullName == type) != true) return false;
                    var target = new Panels.Target { panel = "SDK", configType = type, platform = c.Platform.ToString(),
                        channel = c.Channel.ToString(), developMode = c.Mode.ToString() };
                    var channels = Panels.Locate(copy, so, target).FindPropertyRelative("m_ChannelConfigs.m_Items");
                    var (assembly, typeName) = MaterialImportFields.AdChannelType(mid);
                    string serializedType = assembly + " " + typeName;
                    for (int i = 0; channels != null && i < channels.arraySize; i++)
                    {
                        var channel = channels.GetArrayElementAtIndex(i);
                        if (channel.managedReferenceValue?.GetType().FullName != typeName) continue;
                        if (!requireEnabled || (channel.managedReferenceFullTypename == serializedType &&
                            channel.FindPropertyRelative("m_Enabled")?.boolValue == true)) return true;
                    }
                    return false;
                }

                /// <summary>
                /// 决定最少需开启哪些轴，使同一共享组里的结果真正一致，并用原有维度投影复制旧值。
                /// </summary>
                private void PrepareDimensions(SerializedObject so, JObject desired, List<Coord> coordinates, string type, string module)
                {
                    var mask = type.Length == 0 ? m_Working.AppConfigsMask : m_Working.SDKMasks.SingleOrDefault(m => m.TypeName == type)?.Mask;
                    int current = (mask?.ByPlatform == true ? 1 : 0) | (mask?.ByChannel == true ? 2 : 0) | (mask?.ByDevelopMode == true ? 4 : 0);
                    var values = coordinates.Select(c => (Coord: c, Value: PanelValue(desired, c, type))).ToList();
                    int resolved = new[] { 0, 1, 2, 4, 3, 5, 6, 7 }.First(bits => (bits & current) == current &&
                        values.GroupBy(v => ((bits & 1) == 0 ? 0 : (int)v.Coord.Platform, (bits & 2) == 0 ? 0 : (int)v.Coord.Channel,
                            (bits & 4) == 0 ? 0 : (int)v.Coord.Mode)).All(g => g.All(v => JToken.DeepEquals(v.Value, g.First().Value))));
                    if (type.Length != 0 && mask == null)
                    {
                        mask = m_Working.GetSDKMask(type);
                        so.Update();
                        Add(module, "SDK 配置范围", null, "建立配置范围", scope: "整个模块");
                    }
                    if (resolved == current) return;
                    // 稀疏 SDK 的旧逻辑组可以没有实例。已归一的物理格值相同，打开轴时保留这些空组。
                    bool sparse = type.Length != 0 && m_Working.EditorEntries.SelectMany(row => row.SDKConfigsByMode)
                        .Any(slot => !slot.SDKConfigs.Any(sdk => sdk?.GetType().FullName == type));
                    foreach (var (bit, axis, label) in new[] { (1, Projector.DimensionAxis.Platform, "平台"),
                        (2, Projector.DimensionAxis.Channel, "渠道"), (4, Projector.DimensionAxis.DevelopMode, "开发模式") })
                    {
                        if ((resolved & bit) == 0 || (current & bit) != 0) continue;
                        if (sparse)
                        {
                            if (axis == Projector.DimensionAxis.Platform) mask.ByPlatform = true;
                            else if (axis == Projector.DimensionAxis.Channel) mask.ByChannel = true;
                            else mask.ByDevelopMode = true;
                            so.Update();
                        }
                        else Projector.OnDimensionEnabled(m_Working, so, type.Length == 0 ? Projector.PanelKind.AppConfigs : Projector.PanelKind.SDK,
                            type, m_SaveCoordinate, axis);
                        Add(module, label + "维度", "共用", "分别配置", scope: "整个模块");
                    }
                }

                /// <summary>
                /// Unity 将未落盘的 TextAsset 序列化为相同的零引用。比较预演和归一结果时，以本次计划的目标路径区分原文。
                /// </summary>
                private JObject PreviewSnapshot(ConfigMasterSO copy, List<Coord> coordinates)
                {
                    var state = JObject.Parse(Panels.Snapshot(copy));
                    var pending = Files.Entries.Where(file => file.Preview != null).ToDictionary(file => file.Preview, file => file.Path);
                    if (pending.Count == 0) return state;
                    string type = m_Delivery.ConfigType("dm");
                    using var serialized = new SerializedObject(copy);
                    foreach (var c in coordinates)
                    {
                        if (PanelValue(state, c, type) is not JObject panel) continue;
                        var target = new Panels.Target { panel = "SDK", configType = type, platform = c.Platform.ToString(),
                            channel = c.Channel.ToString(), developMode = c.Mode.ToString() };
                        var field = Panels.Locate(copy, serialized, target).FindPropertyRelative("m_DefaultConfig");
                        if (field?.objectReferenceValue is TextAsset text && pending.TryGetValue(text, out string path))
                            panel["m_DefaultConfig"] = path;
                    }
                    return state;
                }

                /// <summary>
                /// 取得完整物理面板值以判断维度，展开的托管引用不依赖 Unity 的临时引用编号。
                /// </summary>
                private static JToken PanelValue(JObject state, Coord c, string type)
                {
                    var row = state["m_Entries"].Single(r => (int)r["Platform"] == (int)c.Platform && (int)r["Channel"] == (int)c.Channel);
                    if (type.Length == 0) return row["AppConfigsByMode"].Single(s => (int)s["Mode"] == (int)c.Mode)["Config"];
                    var configs = row["SDKConfigsByMode"].Single(s => (int)s["Mode"] == (int)c.Mode)["SDKConfigs"];
                    return configs.OfType<JObject>().SingleOrDefault(s => s["_managedType"] is JObject t && (string)t["ns"] + "." + (string)t["class"] == type);
                }

                /// <summary>
                /// 按服同步已确认的 SDK 开关。字段投放范围不改变开关的作用域，停用时保留已有字段。
                /// </summary>
                private void ApplySdkDecisions(MaterialDelivery delivery, string[] modules)
                {
                    foreach (var group in delivery.LocalIds.GroupBy(delivery.ConfigType))
                    {
                        if (group.Key == null) continue;
                        var declared = modules.Where(group.Contains).ToArray();
                        if (declared.Length == 0) continue;
                        string label = string.Join(" / ", declared.Select(delivery.Label));
                        bool oldDebug = m_Working.IsSDKEnabled(group.Key, DevelopMode.Debug);
                        bool oldRelease = m_Working.IsSDKEnabled(group.Key, DevelopMode.Release);
                        bool debug = DesiredSdkState(group, DevelopMode.Debug, oldDebug);
                        bool release = DesiredSdkState(group, DevelopMode.Release, oldRelease);
                        if (oldDebug == debug && oldRelease == release) continue;
                        bool wasSplit = ReadMask(m_Working, group.Key)?.ByDevelopMode == true;
                        if (debug == release) m_Working.SetSDKEnabledGlobally(group.Key, debug);
                        else
                        {
                            if (oldDebug != debug) m_Working.SetSDKEnabled(group.Key, DevelopMode.Debug, debug);
                            if (oldRelease != release) m_Working.SetSDKEnabled(group.Key, DevelopMode.Release, release);
                        }
                        if (!wasSplit && ReadMask(m_Working, group.Key)?.ByDevelopMode == true)
                            Add(label, "开发模式维度", "共用", "分别配置", scope: "整个模块");
                        if (oldDebug != debug) AddSdkState(label, DevelopMode.Debug, oldDebug, debug);
                        if (oldRelease != release) AddSdkState(label, DevelopMode.Release, oldRelease, release);
                    }
                }

                /// <summary>
                /// 同一服中，任一模块接入即开启共用 SDK，所有本地模块都明确不接入才关闭。
                /// 没有明确决定时保留原值，避免一个广告渠道停用时误关另一个渠道。
                /// </summary>
                private bool DesiredSdkState(IEnumerable<string> members, DevelopMode mode, bool current)
                {
                    var coverage = Coverage.Single(env => env.Mode == mode);
                    if (members.Any(coverage.Included.Contains)) return true;
                    return members.All(coverage.Skipped.Contains) ? false : current;
                }

                /// <summary>
                /// 按真实开发模式标注可写的接入变更，操作范围独立于物料字段的维度标签。
                /// </summary>
                private void AddSdkState(string label, DevelopMode mode, bool before, bool after) =>
                    Add(label, "SDK 接入状态", before ? "已启用" : "已停用", after ? "已启用" : "已停用", scope: ModeName(mode));

                /// <summary>
                /// 合并具有相同前后值的变化；相等字段按名称合并，避免在报告中保留其密钥或原文。
                /// </summary>
                private void Add(string module, string field, string before, string after, Coord? coordinate = null, string scope = null,
                    bool isAdIdGroup = false)
                {
                    // 新增商品的未填写可选列没有物料值；商品本身已由表 ID 和已填写的字段列出。
                    if (before == null && after == string.Empty) return;
                    if (string.Equals(before, after, StringComparison.Ordinal)) { before = null; after = null; }
                    var key = (module, field, before, after);
                    if (!m_Distinct.TryGetValue(key, out var row))
                    {
                        row = new MaterialImportRow(module, field, before, after, isAdIdGroup);
                        m_Distinct.Add(key, row);
                        if (row.Change != MaterialImportChange.Unchanged) Differences.Add(row);
                    }
                    if (coordinate.HasValue) row.Coordinates.Add(coordinate.Value);
                    if (scope != null && !row.Scopes.Contains(scope)) row.Scopes.Add(scope);
                }

                /// <summary>
                /// 按交付模块组织比较。共享 SDK 的开关和维度变化关联到受影响的每个渠道模块。
                /// </summary>
                private void BuildModuleComparisons(MaterialDelivery delivery, string[] modules, List<Coord> coordinates)
                {
                    var owners = modules.ToLookup(mid => m_Delivery.ConfigType(mid));
                    int platformCount = coordinates.Select(c => c.Platform).Distinct().Count();
                    int channelCount = coordinates.Select(c => c.Channel).Distinct().Count();
                    foreach (string mid in modules)
                    {
                        string name = delivery.Label(mid);
                        string type = delivery.ConfigType(mid);
                        var modes = Coverage.Where(env => env.Included.Contains(mid)).Select(env => env.Mode).ToArray();
                        string panel = string.Join(" / ", owners[type].Select(m_Delivery.Label));
                        var before = ReadMask(Master, type);
                        var after = ReadMask(m_Working, type);
                        string currentDimensions = DescribeMask(before);
                        string proposedDimensions = DescribeMask(after);
                        // 在字段首次出现的位置集中其所有范围，测试服与正式服的应用 ID 等变化相邻展示。
                        var rows = m_Distinct.Values.Where(row => row.Module == name || row.Module == panel)
                            .GroupBy(row => row.Field, StringComparer.Ordinal).SelectMany(field => field).ToArray();
                        if (modes.Length == 0 && rows.Length == 0) continue;
                        foreach (var row in rows.Where(row => row.Coordinates.Count > 0))
                        {
                            row.Scopes.AddRange(DescribeScopes(row.Coordinates, after, platformCount, channelCount));
                            if (row.Change != MaterialImportChange.Unchanged && currentDimensions != proposedDimensions)
                            {
                                var previous = DescribeScopes(row.Coordinates, before, platformCount, channelCount).ToArray();
                                if (!previous.SequenceEqual(row.Scopes)) row.PreviousScope = string.Join("；", previous);
                            }
                            row.Coordinates.Clear();
                        }
                        Modules.Add(new MaterialImportModule(rows) { Name = name, ComparedModes = modes.Length == 1 ? ModeName(modes[0]) : string.Empty,
                            HasIncludedFields = modes.Length > 0, CurrentDimensions = currentDimensions, ProposedDimensions = proposedDimensions });
                    }
                }

                /// <summary>
                /// 只读取得应用或 SDK 的面板勾选状态；旧资产没有登记时沿用全局共用语义。
                /// </summary>
                private static PanelDimensionMask ReadMask(ConfigMasterSO master, string type) =>
                    type == null ? master.AppConfigsMask : master.SDKMasks.FirstOrDefault(item => item.TypeName == type)?.Mask;

                /// <summary>
                /// 用配置面板相同的三个维度名称说明当前或拟导入的设置。
                /// </summary>
                private static string DescribeMask(PanelDimensionMask mask)
                {
                    if (mask == null || mask.IsGlobal) return "全局共用";
                    var axes = new List<string>();
                    if (mask.ByPlatform) axes.Add("平台类型");
                    if (mask.ByChannel) axes.Add("渠道类型");
                    if (mask.ByDevelopMode) axes.Add("开发模式");
                    return string.Join(" / ", axes);
                }

                /// <summary>
                /// 仅投影已勾选的轴，合并后续取值完全一致的分支，保留平台、渠道和环境之间的真实对应关系。
                /// </summary>
                internal static IEnumerable<string> DescribeScopes(IEnumerable<Coord> coordinates, PanelDimensionMask mask, int platformCount, int channelCount)
                {
                    if (mask == null || mask.IsGlobal) return new[] { "全局共用" };
                    var branches = coordinates.OrderBy(c => c.Platform).ThenBy(c => c.Channel)
                        .GroupBy(c => mask.ByPlatform ? c.Platform : PlatformType.None)
                        .Select(group => (Platform: group.Key, Tails: string.Join("\n", ChannelScopes(group, mask, channelCount))));
                    var result = new List<string>();
                    foreach (var same in branches.GroupBy(branch => branch.Tails))
                    {
                        string platforms = mask.ByPlatform ? AxisValues(same.Select(b => b.Platform), platformCount, "全部平台") : "";
                        foreach (string tail in same.Key.Split('\n')) result.Add(JoinScope(platforms, tail));
                    }
                    return result;
                }

                /// <summary>
                /// 只有覆盖相同开发模式的渠道才合并，避免把两个交叉范围显示为任意组合。
                /// </summary>
                private static IEnumerable<string> ChannelScopes(IEnumerable<Coord> platform, PanelDimensionMask mask, int channelCount)
                {
                    var channels = platform.GroupBy(c => mask.ByChannel ? c.Channel : ChannelType.None)
                        .Select(group => (Channel: group.Key, Modes: mask.ByDevelopMode
                            ? string.Join("、", group.Select(c => c.Mode).Distinct().OrderBy(mode => mode).Select(ModeName)) : ""));
                    foreach (var modes in channels.GroupBy(channel => channel.Modes))
                    {
                        string names = mask.ByChannel ? AxisValues(modes.Select(channel => channel.Channel), channelCount, "全部渠道") : "";
                        yield return JoinScope(names, modes.Key);
                    }
                }

                /// <summary>
                /// 完整覆盖项目可用取值时使用“全部”，其余按枚举顺序列出以便核对。
                /// </summary>
                private static string AxisValues<T>(IEnumerable<T> selected, int available, string all)
                {
                    var values = selected.Distinct().OrderBy(value => value).ToArray();
                    return values.Length > 1 && values.Length == available ? all : string.Join("、", values);
                }

                /// <summary>
                /// 只连接启用的轴，不给未勾选的维度预留空列。
                /// </summary>
                private static string JoinScope(string first, string second) =>
                    first.Length == 0 ? second : second.Length == 0 ? first : first + " · " + second;

                /// <summary>
                /// 显式确认一次后才安装附件、保存工作副本、核对已落盘配置并刷新窗口。
                /// </summary>
                internal void Confirm(ConfigMasterSO current)
                {
                    if (m_Consumed || m_Working == null || !HasChanges) throw new InvalidOperationException("请重新获取物料并核对差异。");
                    m_Consumed = true;
                    if (current != Master) throw new InvalidOperationException("Config 当前绑定的目标已切换，请重新预览。");
                    CheckIdentity();
                    if (WritesMaster &&
                        ((File.GetAttributes(TargetPath) & FileAttributes.ReadOnly) != 0 || !AssetDatabase.IsOpenForEdit(TargetPath)))
                        throw new InvalidOperationException("目标 ConfigMaster 当前只读，请取得写入权限后重新比较。");
                    bool masterWriteStarted = false;
                    try
                    {
                        Files.InstallAndBind(m_Working);
                        string expected = Panels.StateHash(m_Working);
                        if (expected == m_MasterState) CheckIdentity();
                        else
                        {
                            using var so = new SerializedObject(m_Working);
                            Config.DesignTimeEditing.SaveWorkingCopy(Master, m_Working, so, m_SaveCoordinate,
                                new Config.DesignTimeEditing.SaveOptions { CopyManagedFieldsOnly = true }, prepared =>
                                {
                                    CheckIdentity();
                                    if (Panels.StateHash(prepared) != expected) throw new InvalidOperationException("保存结果与预览不一致。");
                                });
                            masterWriteStarted = true;
                            AssetDatabase.ImportAsset(TargetPath, ImportAssetOptions.ForceSynchronousImport | ImportAssetOptions.ForceUpdate);
                            if (EditorUtility.IsDirty(Master) || Panels.StateHash(AssetDatabase.LoadAssetAtPath<ConfigMasterSO>(TargetPath)) != expected)
                                throw new InvalidOperationException("配置已经提交，但读回核对失败。请重新打开对比页核对当前结果。");
                        }
                        m_SaveWarnings = Config.DesignTimeEditing.NotifyMasterSaved(Master);
                        Notices.AddRange(m_SaveWarnings);
                    }
                    catch (Exception ex)
                    {
                        if (ex is Config.DesignTimeEditing.DesignTimeSaveException save && save.WriteStarted) masterWriteStarted = true;
                        if (!masterWriteStarted) Files.Rollback();
                        if (masterWriteStarted) throw new InvalidOperationException("配置保存已经开始，请重新预览并核对已写入的配置和附件。", ex);
                        throw;
                    }
                }

                /// <summary>
                /// 在对外展示写入范围前核对同一份预览的配置、规则、草稿和附件。
                /// </summary>
                internal void VerifyPreview()
                {
                    if (m_Consumed || m_Working == null) throw new InvalidOperationException("物料预览已失效。");
                    CheckIdentity();
                    Files.VerifyUnchanged();
                }

                /// <summary>
                /// 核对绑定身份、规则和资产摘要，同时保护新产生的编辑草稿。
                /// </summary>
                private void CheckIdentity()
                {
                    RequireClean(Master);
                    m_Delivery.VerifyLocalRules();
                    if (AssetDatabase.GUIDToAssetPath(m_Guid) != TargetPath || AssetDatabase.LoadAssetAtPath<ConfigMasterSO>(TargetPath) != Master ||
                        Hash(File.ReadAllBytes(TargetPath)) != m_FileHash ||
                        Panels.StateHash(Master) != m_MasterState)
                        throw new InvalidOperationException("ConfigMaster 已变化，请重新获取物料并比较。");
                }

                /// <summary>
                /// 编辑器运行、编译或目标有未保存草稿时不参与导入。
                /// </summary>
                private static void RequireClean(ConfigMasterSO master)
                {
                    if (EditorApplication.isPlayingOrWillChangePlaymode) throw new InvalidOperationException("请退出运行模式后再导入。");
                    if (EditorApplication.isCompiling) throw new InvalidOperationException("Unity 正在编译，请编译完成后重新比较。");
                    if (EditorApplication.isUpdating) throw new InvalidOperationException("Unity 正在导入资源，请刷新完成后重新比较。");
                    if (master == null || EditorUtility.IsDirty(master) || Config.DesignTimeEditing.HasUnsavedDraft(master))
                        throw new InvalidOperationException("当前 ConfigMaster 有未保存修改，请先保存或处理草稿，再重新预览。");
                }

                /// <summary>
                /// 创建仅存于内存的隔离副本。
                /// </summary>
                private static ConfigMasterSO Clone(ConfigMasterSO master)
                {
                    var copy = UnityEngine.Object.Instantiate(master);
                    copy.hideFlags = HideFlags.HideAndDontSave;
                    return copy;
                }

                /// <summary>
                /// 计算整个文件的摘要，只用于当前预览的变更检测。
                /// </summary>
                private static string Hash(byte[] bytes)
                {
                    using var sha = SHA256.Create();
                    return Convert.ToBase64String(sha.ComputeHash(bytes));
                }

                /// <summary>
                /// 显示测试服或正式服。
                /// </summary>
                internal static string ModeName(DevelopMode mode) => mode == DevelopMode.Debug ? "测试服" : "正式服";

                /// <summary>
                /// 取消、关窗及重载时销毁所有预览对象。
                /// </summary>
                public void Dispose()
                {
                    if (m_Working != null) UnityEngine.Object.DestroyImmediate(m_Working);
                    m_Working = null;
                    Files.Dispose();
                    Differences.Clear();
                    Modules.Clear();
                    m_Distinct.Clear();
                }
            }
        }
    }
}
