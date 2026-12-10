/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  NetworkCmdMigration.cs
 * author:    taoye
 * created:   2026/12/04
 * descrip:   在 Network Inspector 只读预览旧项目的指令表迁移，确认后备份、分表并正式导出
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using NovaFramework.Runtime;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using IOPath = System.IO.Path;

namespace NovaFramework.Editor
{
    /// <summary>一个旧 Network 组件的一次性迁移；包安装、普通导出和 Inspector 刷新均不提交迁移。</summary>
    internal static partial class NetworkCmdMigration
    {
        private const string LegacyFile = "NetworkCmds.xlsx";

        /// <summary>供 Inspector 展示的影响范围和确认时重新核验的来源、目标字节。</summary>
        internal sealed class Plan
        {
            internal NetworkBuiltinWorkbook.LegacyAnalysis Analysis;
            internal readonly List<string> Files = new(), References = new(), Conflicts = new(), Notices = new();
            internal readonly SortedDictionary<string, string> Digests = new(StringComparer.Ordinal);
            internal readonly HashSet<string> Targets = new(StringComparer.OrdinalIgnoreCase);
            internal readonly HashSet<string> PublishTargets = new(StringComparer.OrdinalIgnoreCase);
            internal readonly HashSet<string> TableNames = new(StringComparer.OrdinalIgnoreCase);
            internal NetworkComponent Component;
            internal NetCmdSettings Projected;
            internal string Legacy, Builtin, Container, Code, Identity;
        }

        /// <summary>只识别已经登记且存在于磁盘的旧表；全新工程仍可使用原有的创建入口。</summary>
        internal static bool IsCandidate(NetworkComponent component)
        {
            var settings = component?.NetworkSettings?.NetCmdSettings;
            if (settings?.NetCmdUnits == null || string.IsNullOrWhiteSpace(settings.SourceDirPath) ||
                NetworkBuiltinLocation.IsEnabled(settings)) return false;
            return settings.NetCmdUnits.Any(u => IsLegacy(u) && File.Exists(IOPath.Combine(settings.SourceDirPath, u.SourcePath)));
        }

        /// <summary>按文件名识别旧工作簿，包括普通表目录中的子目录。</summary>
        private static bool IsLegacy(NetCmdUnitSetting unit) => string.Equals(
            IOPath.GetFileName(unit?.SourcePath?.Replace('\\', '/')), LegacyFile, StringComparison.OrdinalIgnoreCase);

        /// <summary>只读扫描当前组件、包、旧表与调用点。任何无法确认的来源或写入目标都在面板内说明。</summary>
        internal static Plan Preview(NetworkComponent component)
        {
            var plan = new Plan { Component = component };
            try
            {
                if (!IsCandidate(component)) throw new InvalidOperationException("当前组件已启用内置表，或未登记可迁移的 NetworkCmds.xlsx。");
                var settings = component.NetworkSettings.NetCmdSettings;
                var legacy = settings.NetCmdUnits.Where(IsLegacy).ToArray();
                if (legacy.Length != 1) throw new InvalidDataException("检测到多个 NetworkCmds.xlsx，请先明确唯一的旧表。");
                plan.Legacy = Asset(IOPath.Combine(settings.SourceDirPath, legacy[0].SourcePath));
                plan.Builtin = Asset(NetworkBuiltinLocation.GetWorkbookPath(settings));
                plan.Container = OwnerPath(component);
                var sourceFiles = NetworkBuiltinWorkbook.GetMigrationSourceFiles();
                plan.Analysis = NetworkBuiltinWorkbook.AnalyzeLegacy(plan.Legacy, sourceFiles);
                plan.Conflicts.AddRange(plan.Analysis.Conflicts);
                foreach (string source in sourceFiles) Freeze(plan, source);

                // 复制序列化设置，确保预览与取消均不追加真实单元。
                plan.Projected = JsonUtility.FromJson<NetCmdSettings>(JsonUtility.ToJson(settings));
                plan.Projected.NetCmdUnits.Add(new NetCmdUnitSetting { SourcePath = NetworkBuiltinLocation.FileName });
                NetworkBuiltinLocation.EnsureUnit(plan.Projected);
                NetworkExporter.ValidateCmdUnits(plan.Projected, true);
                plan.Code = Asset(legacy[0].ClassesExportPath);
                var master = GetMaster(plan);
                plan.Identity = JsonUtility.ToJson(component.NetworkSettings) + "\n" + plan.Container + "\n" + master;
                DescribeOutputs(plan, component.NetworkSettings.DataFormat);
                plan.References.AddRange(NetworkCmdMigrationReferences.Find(plan.Code, plan.Analysis.Rows));
                if (plan.References.Count > 0)
                    plan.Conflicts.Add("发现引用旧表内置指令的业务代码。请先核对调用，未安装包的指令迁移后也无法按名称查询。");
                plan.Notices.Add("确认后会备份并保存上述配置，使用当前格式导出。请确认资源收集规则包含两份数据；自定义地址须与运行时资源地址一致。");
                plan.Notices.Add("若多个场景共用同一份旧表，请在共用的项目 Prefab 上迁移，或同步其它场景的指令表单元；反射和动态拼接的指令查询请人工核对。");
            }
            catch (Exception e) { plan.Conflicts.Add(e.Message); }
            return plan;
        }

        /// <summary>确定将要保存的场景或 Prefab，避免把未保存的其它编辑一并提交。</summary>
        private static string OwnerPath(NetworkComponent component)
        {
            var stage = PrefabStageUtility.GetPrefabStage(component.gameObject);
            if (stage != null)
            {
                if (stage.scene.isDirty) throw new InvalidOperationException("请先保存当前 Prefab 的编辑，再预览迁移。");
                return Asset(stage.assetPath);
            }
            if (EditorUtility.IsPersistent(component))
            {
                string path = Asset(AssetDatabase.GetAssetPath(component));
                var openStage = PrefabStageUtility.GetCurrentPrefabStage();
                var members = component.transform.root.GetComponentsInChildren<Component>(true);
                if ((openStage != null && openStage.assetPath == path && openStage.scene.isDirty) ||
                    members.Any(c => c && (EditorUtility.IsDirty(c) || EditorUtility.IsDirty(c.gameObject))))
                    throw new InvalidOperationException("请先保存当前 Prefab 的编辑。");
                return path;
            }
            var scene = component.gameObject.scene;
            if (!scene.IsValid() || scene.isDirty || string.IsNullOrWhiteSpace(scene.path))
                throw new InvalidOperationException("请先保存此 Network 组件所在的场景，再预览迁移。");
            return Asset(scene.path);
        }

        /// <summary>只读取得正式导出器使用的命名空间及其来源；避免将另一个项目的类型写进现有代码目录。</summary>
        private static string GetMaster(Plan plan)
        {
            if (!EditorUtil.Config.WorkspaceActive.TryGetPersistedConfigMaster(out var master, out _, out string path, out string error))
                throw new InvalidOperationException(error);
            if (EditorUtility.IsDirty(master)) throw new InvalidOperationException("请先保存当前 ConfigMaster，再预览迁移。");
            Freeze(plan, path);
            Freeze(plan, "ProjectSettings/Nova/Globals.json");
            string ns = master.Namespace ?? "";
            string manager = IOPath.Combine(plan.Code, "NetworkTables.cs");
            if (File.Exists(manager))
            {
                var match = System.Text.RegularExpressions.Regex.Match(File.ReadAllText(manager),
                    @"^\s*namespace\s+([\w.]+)", System.Text.RegularExpressions.RegexOptions.Multiline);
                if (match.Groups[1].Value != ns)
                    throw new InvalidOperationException($"旧 NetworkTables 的命名空间为「{match.Groups[1].Value}」，请激活对应的 ConfigMaster 后重新预览。");
            }
            plan.Notices.Add($"类型导出采用 {path} 的命名空间「{ns}」。");
            return ns;
        }

        /// <summary>将输出限制在项目可维护的 Assets 下，拒绝相对路径逃逸及与包缓存混用。</summary>
        private static string Asset(string path)
        {
            if (string.IsNullOrWhiteSpace(path) || !EditorUtil.FileSystem.TryGetProjectAssetPath(path, out string relative))
                throw new InvalidDataException($"迁移路径必须位于项目 Assets 内：{path}");
            return relative;
        }

        /// <summary>冻结路径（包括原先不存在的目标），确认时再次逐项比对，防止覆盖预览后的编辑。</summary>
        private static void Freeze(Plan plan, string path)
        {
            string full = IOPath.GetFullPath(path);
            plan.Digests[full] = File.Exists(full) ? GenerateActionCommon.ComputeFileHash(full, default) : null;
        }

        /// <summary>读取导出配置及其资产标识，确认时同时检测成员增删和内容变化。</summary>
        private static void FreezeConfig(Plan plan, string directory)
        {
            Freeze(plan, directory + ".meta");
            foreach (var path in NetworkCmdMigrationBackup.TreeEntries(IOPath.GetFullPath(directory)))
                if (File.Exists(path)) Freeze(plan, path);
        }

        /// <summary>登记目标及其 meta 的初始状态，并区分经暂存发布的目标与只删除或直接保存的目标。</summary>
        private static void Target(Plan plan, string path, bool show = true, bool publish = false)
        {
            path = Asset(path);
            if (publish) plan.PublishTargets.Add(path);
            if (!plan.Targets.Add(path)) return;
            Freeze(plan, path);
            Freeze(plan, path + ".meta");
            if (show) plan.Files.Add(path);
        }

        /// <summary>列出完整导出的数据、类型、反格式清理和其他普通表的冲突位置。</summary>
        private static void DescribeOutputs(Plan p, LubanDataFormat format)
        {
            Target(p, p.Container);
            Target(p, p.Legacy, publish: true);
            Target(p, p.Builtin, publish: true);
            string source = Asset(p.Projected.SourceDirPath);
            string config = EditorUtil.Luban.ConfigSyncer.GetConfigDirPath(source);
            p.Files.Add(config + "/ （Luban 导出配置）");
            FreezeConfig(p, config);
            if (File.Exists(p.Builtin + ".meta")) p.Conflicts.Add($"内置表的位置有遗留资产标识：{p.Builtin}.meta");
            var builtins = new HashSet<string>(p.Analysis.AddedNames, StringComparer.OrdinalIgnoreCase);
            builtins.UnionWith(p.Analysis.Rows.Where(r => !r.Dormant && !string.IsNullOrEmpty(r.Owner)).Select(r => r.Name));
            string extension = format == LubanDataFormat.Binary ? ".bytes" : ".json";
            var generated = new HashSet<string>(StringComparer.OrdinalIgnoreCase) { "NetworkTables" };
            void RegisterType(string name)
            {
                string table = "Tb" + name;
                generated.Add(name);
                generated.Add(table);
                p.TableNames.Add(table);
            }
            foreach (var unit in p.Projected.NetCmdUnits)
            {
                bool builtin = NetworkBuiltinLocation.IsReserved(unit.SourcePath);
                if (!string.IsNullOrWhiteSpace(unit.ClassesExportPath) && Asset(unit.ClassesExportPath) != p.Code)
                    throw new InvalidDataException("各指令表的类型需导出到同一个目录。");
                string data = Asset(unit.DatasExportPath);
                if (!string.Equals(IOPath.GetExtension(data), extension, StringComparison.OrdinalIgnoreCase))
                    throw new InvalidDataException($"当前格式要求数据文件使用 {extension} 后缀：{data}");
                string opposite = IOPath.ChangeExtension(data, format == LubanDataFormat.Binary ? ".json" : ".bytes");
                Target(p, data, publish: true);
                Target(p, opposite, File.Exists(opposite) || File.Exists(opposite + ".meta"));
                p.Files.Add($"资源地址 {unit.AssetLocation} → {data}");
                if (builtin)
                {
                    foreach (var name in new[] { data, opposite, IOPath.Combine(p.Code, "NetworkCmdsBuiltin.cs"), IOPath.Combine(p.Code, "TbNetworkCmdsBuiltin.cs") })
                        if (File.Exists(name) || File.Exists(name + ".meta")) p.Conflicts.Add($"内置表的目标已被占用，请先核对：{name}");
                    RegisterType(NetworkBuiltinWorkbook.SheetName);
                    continue;
                }
                string workbook = Asset(IOPath.Combine(source, unit.SourcePath));
                if (!workbook.StartsWith(source.TrimEnd('/') + "/", StringComparison.Ordinal) || !File.Exists(workbook))
                    throw new InvalidDataException($"找不到登记在普通表目录中的工作簿：{workbook}");
                Freeze(p, workbook);
                var sheets = NetworkExcelPreFilter.GetExportableSheets(EditorUtil.Excel.ReadAllSheets(workbook), true);
                foreach (var sheet in sheets)
                {
                    string name = sheet.Key.Split('.').Last();
                    if (string.Equals(name, NetworkBuiltinWorkbook.SheetName, StringComparison.OrdinalIgnoreCase))
                        p.Conflicts.Add($"{workbook} / {sheet.Key} 占用了内置表的类型名。");
                    RegisterType(name);
                    if (workbook == p.Legacy) continue;
                    var headers = sheet.Value[1];
                    int col = headers.ToList().IndexOf("Name");
                    if (col < 0) continue;
                    for (int i = 4; i < sheet.Value.Count; i++)
                    {
                        var row = sheet.Value[i];
                        if (col < row.Count && row.Count > 0 && !(row[0] ?? "").StartsWith("#") && builtins.Contains(row[col]))
                            p.Conflicts.Add($"{workbook} / {sheet.Key} 第 {i + 1} 行的 {row[col]} 与内置指令重名，请核对后重新预览。");
                    }
                }
            }
            foreach (var type in generated.OrderBy(x => x, StringComparer.Ordinal))
                Target(p, IOPath.Combine(p.Code, type + ".cs"), publish: true);
            if (Directory.Exists(p.Code))
                foreach (var file in Directory.GetFiles(p.Code, "*.cs").OrderBy(x => x, StringComparer.Ordinal))
                    if (EditorUtil.Luban.GeneratedOutput.IsOwnedAndUnmodified(file, "network-cmd", source)) Target(p, file);
        }
    }
}
