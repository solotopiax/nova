/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  NetworkBuiltinWorkbook.cs
 * author:    taoye
 * created:   2026/12/4
 * descrip:   按已安装包的指令默认值与项目逐字段覆盖组装内置指令表
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEditor.PackageManager;
using UnityEngine;
using IOPath = System.IO.Path;

namespace NovaFramework.Editor
{
    /// <summary>维护项目内的内置网络指令表。默认值由当前 Framework 与实际安装包提供，覆盖值随工作簿保存。</summary>
    internal static partial class NetworkBuiltinWorkbook
    {
        internal const string FileName = "NetworkCmdsBuiltin.xlsx";
        internal const string SheetName = "NetworkCmdsBuiltin";
        internal const string BackupSheetName = "#项目覆盖";
        private const string c_CatalogFile = "NetworkCmds.json";
        private static readonly string[] s_Fields = { "Desc", "Way", "HostKey", "Path" };
        private static readonly string[] s_Header = { "##var", "Name", "#Desc", "Way", "HostKey", "Path" };
        private static readonly string[] s_BackupHeader = { "Owner", "Name", "Field", "Default", "HasOverride", "Override", "Active" };

        /// <summary>已加载的 Framework 自身模板物理路径，支持本地开发、registry 和 file 包。</summary>
        internal static string TemplatePath => IOPath.Combine(FrameworkRoot, "Templates", "NetworkCmdsBuiltinTemplate.xlsx");

        /// <summary>包消费时用程序集实际所属包根，开发仓的同一程序集位于 Assets/Framework。</summary>
        private static string FrameworkRoot => PackageInfo.FindForAssembly(typeof(NetworkBuiltinWorkbook).Assembly)?.resolvedPath
                                               ?? IOPath.Combine(Application.dataPath, "Framework");

        /// <summary>枚举生成所读的模板、默认指令登记与对应 package.json，供自动化冻结输入。</summary>
        internal static IReadOnlyList<string> GetSourceFiles()
        {
            var packages = PackageInfo.GetAllRegisteredPackages();
            if (packages == null || packages.Length == 0)
                throw new InvalidOperationException("Unity 尚未提供已解析包列表，请等待包解析结束后刷新内置指令表。");

            string frameworkRoot = IOPath.GetFullPath(FrameworkRoot);
            var roots = new HashSet<string>(StringComparer.Ordinal) { frameworkRoot };
            foreach (var package in packages)
            {
                if (!string.IsNullOrWhiteSpace(package.resolvedPath))
                    roots.Add(IOPath.GetFullPath(package.resolvedPath));
            }
            var files = new List<string> { TemplatePath };
            foreach (string root in roots)
            {
                string catalog = IOPath.Combine(root, "Nova", c_CatalogFile);
                if (!File.Exists(catalog) && root != frameworkRoot) continue;
                if (!File.Exists(catalog))
                    throw new FileNotFoundException("Framework 缺少内置网络指令登记文件。", catalog);
                files.Add(catalog);
                files.Add(IOPath.Combine(root, "package.json"));
            }
            files.Sort(StringComparer.Ordinal);
            return files;
        }

        /// <summary>组装或刷新内置表，内容和保护均有效时保留原文件与修改时间。失败时保留原表。</summary>
        internal static bool Ensure(string workbookPath) => Ensure(workbookPath, TemplatePath, GetSourceFiles());

        /// <summary>以指定包来源组装，所有读取与比对完成后才原子替换；不存在的目标仅通过不覆盖的移动创建。</summary>
        internal static bool Ensure(string workbookPath, string templatePath, IReadOnlyList<string> sourceFiles)
        {
            string target = IOPath.GetFullPath(workbookPath);
            if (!string.Equals(IOPath.GetFileName(target), FileName, StringComparison.Ordinal))
                throw new ArgumentException($"内置指令表必须命名为 {FileName}：{target}");
            using var lease = EditorUtil.FileSystem.AcquireWorkspace(target);
            ThrowIfOpen(target);
            var defaults = ReadCatalogs(sourceFiles);
            bool exists = File.Exists(target);
            // 允许本进程替换，拒绝并发写入；另有编辑器用 rename 保存时，再核对完整原始内容。
            using var original = exists ? new FileStream(target, FileMode.Open, FileAccess.Read, FileShare.Read | FileShare.Delete) : null;
            byte[] previous = exists ? ReadBytes(original) : null;
            var sheets = EditorUtil.Excel.ReadAllSheets(exists ? target : templatePath);
            if (sheets.Count != 2 || !sheets.TryGetValue(SheetName, out var main) || !sheets.TryGetValue(BackupSheetName, out var backup))
                throw new InvalidDataException($"无法识别 {target}：需要 {SheetName} 与 {BackupSheetName} 两页，原文件已保留。");
            if (main.Count < 4 || !EqualRow(main[1], s_Header) || backup.Count == 0 || !EqualRow(backup[0], s_BackupHeader))
                throw new InvalidDataException($"内置指令表的字段或备份页表头不匹配：{target}");

            var entries = ReadBackup(backup);
            CaptureEdits(entries.Values, main);
            MergeDefaults(entries, defaults);
            GetOutputRows(entries.Values, out var activeRows, out var backupRows);
            bool protectedLayout = exists && CheckLayout(previous);
            if (protectedLayout && EqualRows(main, 4, activeRows) && EqualRows(backup, 1, backupRows)) return false;

            Directory.CreateDirectory(IOPath.GetDirectoryName(target));
            string temp = IOPath.Combine(IOPath.GetDirectoryName(target), "." + Guid.NewGuid().ToString("N") + ".tmp");
            try
            {
                WriteWorkbook(templatePath, temp, activeRows, backupRows);
                ThrowIfOpen(target);
                if (exists)
                {
                    if (!File.Exists(target) || !File.ReadAllBytes(target).SequenceEqual(previous))
                        throw new IOException($"生成期间文件发生变化，请保存并关闭后重新刷新：{target}");
                    File.Replace(temp, target, null);
                }
                else File.Move(temp, target);
                return true;
            }
            finally
            {
                if (File.Exists(temp)) File.Delete(temp);
            }
        }

        /// <summary>将初次迁移或日常刷新得到的指令生成同一布局，统一主表顺序与逐字段备份格式。</summary>
        private static void GetOutputRows(IEnumerable<Entry> entries, out List<string[]> activeRows, out List<string[]> backupRows)
        {
            activeRows = entries.Where(v => v.Active).OrderBy(v => v.Name, StringComparer.Ordinal)
                .Select(row => new[] { "", row.Name }.Concat(row.EffectiveValues()).ToArray()).ToList();
            backupRows = new List<string[]>();
            foreach (var row in entries.OrderBy(v => v.Owner, StringComparer.Ordinal).ThenBy(v => v.Name, StringComparer.Ordinal))
            {
                for (int i = 0; i < s_Fields.Length; ++i)
                    backupRows.Add(new[] { row.Owner, row.Name, s_Fields[i], row.Defaults[i], row.Overrides[i] != null ? "1" : "0", row.Overrides[i] ?? "", row.Active ? "1" : "0" });
            }
        }

        /// <summary>读取已保持共享约束的文件快照，用于最终替换前校验。</summary>
        private static byte[] ReadBytes(Stream source)
        {
            using var copy = new MemoryStream();
            source.CopyTo(copy);
            return copy.ToArray();
        }

        /// <summary>识别 Excel/WPS 与 LibreOffice 的工作簿占用标记，保护尚未保存的修改。</summary>
        internal static void ThrowIfOpen(string path)
        {
            string directory = IOPath.GetDirectoryName(path);
            string name = IOPath.GetFileName(path);
            if (File.Exists(IOPath.Combine(directory, "~$" + name)) || File.Exists(IOPath.Combine(directory, ".~lock." + name + "#")))
                throw new IOException($"请先保存并关闭正在编辑的指令表：{path}");
        }

        /// <summary>解析已登记包的默认字段，指令名按运行时忽略大小写的规则跨包判重。</summary>
        private static List<Entry> ReadCatalogs(IReadOnlyList<string> sources)
        {
            var result = new List<Entry>();
            var names = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
            foreach (string path in sources.Where(p => IOPath.GetFileName(p) == c_CatalogFile))
            {
                string manifest = IOPath.Combine(Directory.GetParent(IOPath.GetDirectoryName(path)).FullName, "package.json");
                string owner = (string)JObject.Parse(File.ReadAllText(manifest))["name"];
                var commands = JObject.Parse(File.ReadAllText(path))["commands"] as JArray;
                result.AddRange(ReadCommands(path, owner, commands, names, true));
            }
            return result;
        }

        /// <summary>按相同的字段、大小写和名称唯一性约定读取包声明或离线索引。</summary>
        private static IEnumerable<Entry> ReadCommands(string path, string owner, JArray commands,
            Dictionary<string, string> names, bool active)
        {
            if (string.IsNullOrWhiteSpace(owner) || commands == null)
                throw new InvalidDataException($"内置指令包缺少包名或 commands 数组：{path}");
            foreach (JToken token in commands)
            {
                var command = token as JObject;
                JToken key = command?["Name"];
                string name = key?.Type == JTokenType.String ? (string)key : null;
                if (string.IsNullOrWhiteSpace(name) || name != name.Trim())
                    throw new InvalidDataException($"内置指令 Name 缺失或含首尾空白：{path}");
                if (names.TryGetValue(name, out string other))
                    throw new InvalidDataException($"内置指令 {name} 重名，请检查 {other} 和 {path}。");
                names.Add(name, path);
                var entry = new Entry { Owner = owner, Name = name, Active = active };
                for (int i = 0; i < s_Fields.Length; i++)
                {
                    JToken field = command[s_Fields[i]];
                    if (field?.Type != JTokenType.String)
                        throw new InvalidDataException($"{path} 中 {name} 的 {s_Fields[i]} 必须是字符串；空值请填写空字符串。");
                    entry.Defaults[i] = (string)field;
                }
                yield return entry;
            }
        }

        /// <summary>读取各字段上次默认值与覆盖标记；损坏、缺项或重复的历史会阻止覆写工作簿。</summary>
        private static Dictionary<(string, string), Entry> ReadBackup(List<IReadOnlyList<string>> rows)
        {
            var entries = new Dictionary<(string, string), Entry>();
            foreach (var row in rows.Skip(1).Where(HasValues))
            {
                string owner = Cell(row, 0), name = Cell(row, 1), field = Cell(row, 2);
                string hasOverride = Cell(row, 4), active = Cell(row, 6);
                int index = Array.IndexOf(s_Fields, field);
                if (owner.Length == 0 || name.Length == 0 || index < 0 || (active != "0" && active != "1") ||
                    (hasOverride != "0" && hasOverride != "1") || (hasOverride == "0" && Cell(row, 5).Length > 0) ||
                    row.Skip(s_BackupHeader.Length).Any(v => !string.IsNullOrEmpty(v)))
                    throw new InvalidDataException($"内置指令备份记录无效：{owner} / {name} / {field}。");
                if (!entries.TryGetValue((owner, name), out var entry))
                    entries.Add((owner, name), entry = new Entry { Owner = owner, Name = name, Active = active == "1" });
                if (entry.Defaults[index] != null || entry.Active != (active == "1"))
                    throw new InvalidDataException($"内置指令备份重复或状态不一致：{owner} / {name} / {field}。");
                entry.Defaults[index] = Cell(row, 3);
                entry.Overrides[index] = hasOverride == "1" ? Cell(row, 5) : null;
            }
            if (entries.Values.Any(row => row.Defaults.Any(value => value == null)))
                throw new InvalidDataException("内置指令备份页缺少字段，无法确定项目覆盖，请恢复完整备份。");
            return entries;
        }

        /// <summary>只记录相对上次显示值的实际编辑。把不同的项目值改回上次默认值，即恢复跟随包更新。</summary>
        private static void CaptureEdits(IEnumerable<Entry> entries, List<IReadOnlyList<string>> visible)
        {
            var active = entries.Where(e => e.Active).ToDictionary(e => e.Name, StringComparer.Ordinal);
            foreach (var row in visible.Skip(4).Where(HasValues))
            {
                string name = Cell(row, 1);
                if (!active.TryGetValue(name, out var entry) || Cell(row, 0).Length != 0 || row.Skip(6).Any(v => !string.IsNullOrEmpty(v)))
                    throw new InvalidDataException($"内置指令主表有未登记或重复记录、额外字段：{name}。请将自定义指令放在项目指令表中。");
                active.Remove(name);
                for (int i = 0; i < s_Fields.Length; ++i)
                {
                    string value = Cell(row, i + 2);
                    if (value != (entry.Overrides[i] ?? entry.Defaults[i]))
                        entry.Overrides[i] = value == entry.Defaults[i] ? null : value;
                }
            }
            if (active.Count != 0)
                throw new InvalidDataException($"内置指令主表缺失备份记录对应的行：{string.Join(", ", active.Keys)}。请恢复完整主表后重试。");
        }

        /// <summary>合并当前默认值并保留停用指令的项目覆盖；同名指令更换来源时不会串用历史。</summary>
        private static void MergeDefaults(Dictionary<(string, string), Entry> entries, List<Entry> defaults)
        {
            var identity = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
            foreach (var row in entries.Values)
            {
                row.Active = false;
                identity.Add(row.Owner + "/" + row.Name, row.Name);
            }
            foreach (var current in defaults)
            {
                if (!entries.TryGetValue((current.Owner, current.Name), out var saved))
                {
                    if (identity.TryGetValue(current.Owner + "/" + current.Name, out string prior))
                        throw new InvalidDataException($"包 {current.Owner} 将指令 {prior} 仅修改了大小写。请保持原 Name 并重试。");
                    entries.Add((current.Owner, current.Name), current);
                    continue;
                }
                saved.Active = true;
                // 包默认值可以追上并再次偏离项目值，更新登记时始终保留项目原先的选择。
                saved.Defaults = current.Defaults;
            }
            foreach (var key in entries.Where(e => !e.Value.Active && e.Value.Overrides.All(v => v == null)).Select(e => e.Key).ToArray())
                entries.Remove(key);
        }

        /// <summary>逐行逐字段比较，忽略模板预留空行及 Excel 的尾部空格子。</summary>
        private static bool EqualRows(List<IReadOnlyList<string>> source, int start, List<string[]> expected)
        {
            var rows = source.Skip(start).Where(HasValues).ToList();
            return rows.Count == expected.Count && rows.Select((row, i) => EqualRow(row, expected[i])).All(equal => equal);
        }

        /// <summary>比较逻辑行，缺失单元格等同空字符串，保留非空文本中的空白。</summary>
        private static bool EqualRow(IReadOnlyList<string> row, string[] expected) =>
            expected.Select((v, i) => v == Cell(row, i)).All(equal => equal) && row.Skip(expected.Length).All(string.IsNullOrEmpty);

        /// <summary>判断工作簿行是否包含实际数据。</summary>
        private static bool HasValues(IReadOnlyList<string> row) => row.Any(v => !string.IsNullOrEmpty(v));

        /// <summary>读取位置缺失或空白的单元格为空串。</summary>
        private static string Cell(IReadOnlyList<string> row, int index) => index < row.Count ? row[index] ?? "" : "";

        /// <summary>一条指令上次默认值与四个独立的可空覆盖值，null 表示跟随包默认。</summary>
        private sealed class Entry
        {
            internal string Owner;
            internal string Name;
            internal bool Active;
            internal string[] Defaults = new string[4];
            internal readonly string[] Overrides = new string[4];

            /// <summary>返回各字段生效值，显式空字符串仍是项目覆盖。</summary>
            internal IEnumerable<string> EffectiveValues() => Overrides.Select((v, i) => v ?? Defaults[i]);
        }
    }
}

