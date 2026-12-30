/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  NetworkBuiltinWorkbook.Migration.cs
 * author:    taoye
 * created:   2026/12/4
 * descrip:   对比旧指令表与已安装包默认值，在暂存区生成项目表和带覆盖备份的内置表
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Xml.Linq;
using Newtonsoft.Json;
using NovaFramework.Runtime;
using IOPath = System.IO.Path;

namespace NovaFramework.Editor
{
    internal static partial class NetworkBuiltinWorkbook
    {
        /// <summary>旧指令表固定四行表头后的首条数据行号（一基）。</summary>
        private const int c_FirstCmdDataRow = 5;

        /// <summary>只读预览的展示数据；提交时重新从原始快照推导实际写入内容。</summary>
        internal sealed class LegacyAnalysis
        {
            internal readonly List<LegacyRow> Rows = new();
            internal readonly List<string> Conflicts = new();
            internal readonly List<string> AddedNames = new();
            internal string SourcePath;
            internal byte[] Snapshot;
            internal string CatalogSignature;
        }

        /// <summary>项目旧表中的一条指令、对应的所有者和逐字段差异。</summary>
        internal sealed class LegacyRow
        {
            internal string Sheet, Name, Owner;
            internal int RowNumber;
            // Move 表示确认后从旧表移出；Dormant 表示所属包未安装，指令不进入有效表。
            internal bool Move, Dormant;
            internal readonly List<string> Differences = new();
            internal string Part;
            internal string[] Values;
        }

        /// <summary>冻结旧表内容、包声明及未安装包的迁移基准；错误直接列入预览，分析过程不会写入任何文件。</summary>
        internal static LegacyAnalysis AnalyzeLegacy(string sourcePath, IReadOnlyList<string> sourceFiles)
        {
            var result = new LegacyAnalysis();
            try
            {
                result.SourcePath = IOPath.GetFullPath(sourcePath);
                ThrowIfOpen(result.SourcePath);
                using var input = new FileStream(result.SourcePath, FileMode.Open, FileAccess.Read, FileShare.Read);
                result.Snapshot = ReadBytes(input);
                var defaults = ReadMigrationCatalog(sourceFiles);
                result.CatalogSignature = LegacyCatalogSignature(defaults);
                InspectLegacy(result, defaults);
            }
            catch (Exception exception)
            {
                result.Conflicts.Add($"无法分析旧指令表 {sourcePath}：{exception.Message}");
            }
            return result;
        }

        /// <summary>在两个全新暂存路径生成工作簿；原表、登记或字段冲突改变后必须重新预览。</summary>
        internal static void WriteLegacyMigration(LegacyAnalysis analysis, string legacySource, string stagedProject,
            string stagedBuiltin, string templatePath, IReadOnlyList<string> sourceFiles)
        {
            if (analysis == null || analysis.Conflicts.Count != 0 || analysis.Snapshot == null)
                throw new InvalidDataException("旧指令表迁移仍有冲突，请重新预览并处理。");
            if (!string.Equals(analysis.SourcePath, IOPath.GetFullPath(legacySource), StringComparison.Ordinal))
                throw new InvalidDataException("迁移来源与预览不一致，请重新预览。");
            string project = IOPath.GetFullPath(stagedProject), builtin = IOPath.GetFullPath(stagedBuiltin);
            if (string.Equals(project, builtin, StringComparison.OrdinalIgnoreCase) || File.Exists(project) || File.Exists(builtin))
                throw new IOException("迁移需要两个独立且不存在的暂存文件。");

            ThrowIfOpen(analysis.SourcePath);
            using var input = new FileStream(analysis.SourcePath, FileMode.Open, FileAccess.Read, FileShare.Read);
            var fresh = new LegacyAnalysis { Snapshot = ReadBytes(input) };
            var defaults = ReadMigrationCatalog(sourceFiles);
            if (!fresh.Snapshot.SequenceEqual(analysis.Snapshot) || analysis.CatalogSignature != LegacyCatalogSignature(defaults))
                throw new IOException("旧指令表、包安装状态或指令默认值已变更，请重新预览迁移。");
            InspectLegacy(fresh, defaults);
            if (fresh.Conflicts.Count != 0) throw new InvalidDataException(string.Join("\n", fresh.Conflicts));

            var commands = defaults.ToDictionary(e => e.Name, StringComparer.Ordinal);
            var moved = fresh.Rows.Where(r => r.Move).ToList();
            foreach (var row in moved)
            {
                Entry entry = commands[row.Name];
                for (int i = 0; i < s_Fields.Length; i++)
                    entry.Overrides[i] = row.Values[i] == entry.Defaults[i] ? null : row.Values[i];
            }
            GetOutputRows(defaults.Where(e => e.Active || e.Overrides.Any(value => value != null)), out var activeRows, out var backupRows);
            string projectTemp = null, builtinTemp = null;
            bool publishedProject = false;
            try
            {
                projectTemp = EditorUtil.FileSystem.WriteTemporarySibling(project, stream => WriteProjectCopy(fresh.Snapshot, moved, stream));
                builtinTemp = EditorUtil.FileSystem.WriteTemporarySibling(builtin, stream => WriteWorkbook(templatePath, stream, activeRows, backupRows));
                File.Move(projectTemp, project);
                projectTemp = null;
                publishedProject = true;
                File.Move(builtinTemp, builtin);
                builtinTemp = null;
            }
            catch
            {
                if (publishedProject) File.Delete(project);
                throw;
            }
            finally
            {
                if (File.Exists(projectTemp)) File.Delete(projectTemp);
                if (File.Exists(builtinTemp)) File.Delete(builtinTemp);
            }
        }

        /// <summary>对实际参与组装的包名、指令名和全部默认值作稳定比较，保留显式空值和空白。</summary>
        private static string LegacyCatalogSignature(IEnumerable<Entry> entries) => JsonConvert.SerializeObject(
            entries.OrderBy(e => e.Name, StringComparer.Ordinal).Select(e => new { e.Owner, e.Name, e.Defaults, e.Active }));

        /// <summary>读取 OOXML 的实际行号与单元格形态；注释页和非工作表部件不参与匹配。</summary>
        private static void InspectLegacy(LegacyAnalysis analysis, List<Entry> defaults)
        {
            var catalog = defaults.ToDictionary(e => e.Name, StringComparer.OrdinalIgnoreCase);
            var seen = new Dictionary<string, LegacyRow>(StringComparer.OrdinalIgnoreCase);
            using var input = new MemoryStream(analysis.Snapshot, false);
            using var zip = new ZipArchive(input, ZipArchiveMode.Read);
            var workbook = LoadPart(zip, "xl/workbook.xml");
            var relations = LoadPart(zip, "xl/_rels/workbook.xml.rels").Elements().ToDictionary(r => (string)r.Attribute("Id"));
            var sharedRel = relations.Values.SingleOrDefault(r => ((string)r.Attribute("Type")).EndsWith("/sharedStrings", StringComparison.Ordinal));
            var shared = sharedRel == null ? Array.Empty<XElement>() :
                LoadPart(zip, LegacyPartPath((string)sharedRel.Attribute("Target"))).Elements(s_Main + "si").ToArray();
            foreach (var sheet in workbook.Element(s_Main + "sheets").Elements(s_Main + "sheet"))
            {
                string name = (string)sheet.Attribute("name");
                var relation = relations[(string)sheet.Attribute(s_Rel + "id")];
                if (name.StartsWith("#", StringComparison.Ordinal) ||
                    !((string)relation.Attribute("Type")).EndsWith("/worksheet", StringComparison.Ordinal)) continue;
                string part = LegacyPartPath((string)relation.Attribute("Target"));
                XElement xml = LoadPart(zip, part);
                InspectLegacySheet(analysis, name, part, xml, shared, catalog, seen, LegacyAnnotatedRanges(zip, part, xml));
            }
            analysis.AddedNames.AddRange(defaults.Where(e => e.Active && !seen.ContainsKey(e.Name)).Select(e => e.Name).OrderBy(n => n, StringComparer.Ordinal));
        }

        /// <summary>将工作簿关系中的相对或包内绝对路径归一到实际 worksheet / sharedStrings 成员。</summary>
        internal static string LegacyPartPath(string target, string relativeTo = "xl/workbook.xml") =>
            Uri.UnescapeDataString(new Uri(new Uri("http://package/" + relativeTo), target).AbsolutePath.TrimStart('/'));

        /// <summary>收集合并、超链接、跨格公式与批注关联的区域；遇到相交的待迁格时提示项目先保留这些附加信息。</summary>
        private static List<string> LegacyAnnotatedRanges(ZipArchive zip, string part, XElement sheet)
        {
            var refs = sheet.Descendants().Where(e => e.Name == s_Main + "mergeCell" || e.Name == s_Main + "hyperlink" || e.Name == s_Main + "f")
                .Select(e => (string)e.Attribute("ref")).Where(r => !string.IsNullOrWhiteSpace(r)).ToList();
            int split = part.LastIndexOf('/') + 1;
            string rels = part.Substring(0, split) + "_rels/" + part.Substring(split) + ".rels";
            if (zip.GetEntry(rels) == null) return refs;
            foreach (var rel in LoadPart(zip, rels).Elements())
            {
                string type = (string)rel.Attribute("Type") ?? "";
                if (!type.EndsWith("/comments", StringComparison.Ordinal) && !type.EndsWith("/threadedComment", StringComparison.Ordinal)) continue;
                var comments = LoadPart(zip, LegacyPartPath((string)rel.Attribute("Target"), part));
                refs.AddRange(comments.Descendants().Where(n => n.Name.LocalName == "comment" || n.Name.LocalName == "threadedComment")
                    .Select(n => (string)n.Attribute("ref")).Where(r => !string.IsNullOrWhiteSpace(r)));
            }
            return refs;
        }

        /// <summary>按旧工作页的实际字段顺序匹配，重复 Name、冲突的大小写及承载额外数据的待迁行均阻止提交。</summary>
        private static void InspectLegacySheet(LegacyAnalysis analysis, string sheet, string part, XElement xml,
            XElement[] shared, Dictionary<string, Entry> catalog, Dictionary<string, LegacyRow> seen, List<string> annotated)
        {
            var cells = xml.Element(s_Main + "sheetData").Elements(s_Main + "row").ToList();
            XElement headerRow = cells.SingleOrDefault(r => (int?)r.Attribute("r") == 2);
            if (!cells.Any(r => (int?)r.Attribute("r") >= 5)) return;
            var columns = headerRow?.Elements(s_Main + "c").ToDictionary(CellColumn, c => LegacyText(c, shared)) ??
                          new Dictionary<string, string>();
            string[] names = { "Name", "#Desc", "Way", "HostKey", "Path" };
            string[] keys = names.Select(n => columns.Where(kv => kv.Value == n).Select(kv => kv.Key).FirstOrDefault()).ToArray();
            if (!columns.TryGetValue("A", out string marker) || marker != "##var" || keys[0] == null ||
                names.Any(n => columns.Count(kv => kv.Value == n) > 1) ||
                headerRow.Elements(s_Main + "c").Any(c => c.Element(s_Main + "f") != null || (string)c.Attribute("t") == "e"))
            {
                analysis.Conflicts.Add($"{sheet} 第 2 行表头无法匹配。请核对 ##var、Name 及字段重名；说明页可用 # 开头。");
                return;
            }
            var sheetNames = new Dictionary<string, LegacyRow>(StringComparer.OrdinalIgnoreCase);
            foreach (var sourceRow in cells.Where(r => (int?)r.Attribute("r") >= 5))
            {
                var byColumn = sourceRow.Elements(s_Main + "c").ToDictionary(CellColumn);
                byColumn.TryGetValue("A", out var markerCell);
                if (LegacyText(markerCell, shared).StartsWith("#", StringComparison.Ordinal)) continue;
                if (!byColumn.TryGetValue(keys[0], out var keyCell)) continue;
                int line = (int)sourceRow.Attribute("r");
                string location = $"{sheet} 第 {line} 行";
                if (keyCell.Element(s_Main + "f") != null || (string)keyCell.Attribute("t") == "e")
                {
                    analysis.Conflicts.Add($"{location}：Name 是公式或错误值，无法确定指令归属。");
                    continue;
                }
                string name = LegacyText(keyCell, shared);
                if (string.IsNullOrWhiteSpace(name)) continue;
                var row = new LegacyRow { Sheet = sheet, Part = part, Name = name, RowNumber = line, Owner = "" };
                analysis.Rows.Add(row);
                bool provided = catalog.TryGetValue(name.Trim(), out var command);
                // 普通表之间允许按表名区分同名的项目指令，只有移入同一内置表的行需要跨页唯一。
                if (sheetNames.TryGetValue(name, out var previous) || (provided && seen.TryGetValue(name, out previous)))
                {
                    analysis.Conflicts.Add($"{location}：{name} 与 {previous.Sheet} 第 {previous.RowNumber} 行重名（含大小写差异）。");
                }
                else sheetNames.Add(name, row);
                if (!provided) continue;
                seen.TryAdd(name, row);
                row.Owner = command.Owner;
                row.Dormant = !command.Active;
                if (name != command.Name)
                {
                    analysis.Conflicts.Add($"{location}：旧 Name「{name}」与包登记「{command.Name}」的大小写或首尾空白不一致。");
                    continue;
                }
                if (keys.Any(k => k == null))
                {
                    analysis.Conflicts.Add($"{location} {name}：缺少 {string.Join("、", names.Where((n, i) => keys[i] == null))}，无法区分未提供字段与显式空值。");
                    continue;
                }
                if (byColumn.Any(kv => LegacyCellIsComplex(kv.Value, shared) ||
                    (!keys.Contains(kv.Key) && LegacyText(kv.Value, shared).Length != 0)))
                {
                    analysis.Conflicts.Add($"{location} {name}：含公式、非文本值、富文本或额外字段。请先整理该行并保留项目专属信息。");
                    continue;
                }
                if (annotated.Any(range => LegacyRangeIntersects(range, line, keys)))
                {
                    analysis.Conflicts.Add($"{location} {name}：待迁字段涉及合并、超链接、跨格公式或批注。请先移出这些内容。");
                    continue;
                }
                row.Move = true;
                row.Values = keys.Skip(1).Select(k => byColumn.TryGetValue(k, out var c) ? LegacyText(c, shared) : "").ToArray();
                for (int i = 0; i < s_Fields.Length; ++i)
                {
                    if (row.Values[i] != command.Defaults[i])
                        row.Differences.Add($"{s_Fields[i]}：项目 {DescribeLegacyValue(row.Values[i])}，包默认 {DescribeLegacyValue(command.Defaults[i])}");
                }
            }
        }

        /// <summary>通过 JSON 引号清楚显示空值、首尾空格和换行。</summary>
        private static string DescribeLegacyValue(string value) => JsonConvert.ToString(value);

        /// <summary>返回实际 Excel 列字母，与稀疏单元格的序号无关。</summary>
        private static string CellColumn(XElement cell) => new string(((string)cell.Attribute("r")).TakeWhile(char.IsLetter).ToArray());

        /// <summary>解析文本格或共享字符串，公式缓存仅用于保留行展示，待迁格会另行拒绝公式。</summary>
        internal static string LegacyText(XElement cell, XElement[] shared)
        {
            if (cell == null) return "";
            string type = (string)cell.Attribute("t");
            string raw = (string)cell.Element(s_Main + "v") ?? "";
            XElement text = type == "s" ? shared[int.Parse(raw, CultureInfo.InvariantCulture)] : cell.Element(s_Main + "is");
            return text == null ? raw : string.Concat(text.Elements().Select(n => n.Name == s_Main + "r"
                ? (string)n.Element(s_Main + "t") : n.Name == s_Main + "t" ? n.Value : ""));
        }

        /// <summary>只允许可无损迁移的普通文本或空格子，保住公式、富文本、错误和单元格扩展数据。</summary>
        private static bool LegacyCellIsComplex(XElement cell, XElement[] shared)
        {
            string type = (string)cell.Attribute("t");
            if (cell.Elements().Any(e => e.Name != s_Main + "v" && e.Name != s_Main + "is") ||
                cell.Attributes().Any(a => a.Name != "r" && a.Name != "s" && a.Name != "t" && !a.IsNamespaceDeclaration))
                return true;
            if (type == "s" || type == "inlineStr")
            {
                XElement text = type == "s" ? shared[(int)cell.Element(s_Main + "v")] : cell.Element(s_Main + "is");
                return text?.Elements().Any(n => n.Name != s_Main + "t") == true;
            }
            return type != "str" && !string.IsNullOrEmpty((string)cell.Element(s_Main + "v"));
        }

        /// <summary>解析合并或超链接的矩形引用，判断是否覆盖待迁行的任一业务字段。</summary>
        private static bool LegacyRangeIntersects(string reference, int row, string[] keys)
        {
            string[] bounds = reference.Replace("$", "").Split(':');
            (int col, int line) Parse(string address)
            {
                int column = 0, index = 0;
                while (index < address.Length && char.IsLetter(address[index]))
                    column = column * 26 + char.ToUpperInvariant(address[index++]) - 'A' + 1;
                return (column, index == address.Length ? 0 : int.Parse(address.Substring(index), CultureInfo.InvariantCulture));
            }
            var start = Parse(bounds[0]);
            var end = Parse(bounds[bounds.Length - 1]);
            return row >= start.line && row <= end.line && keys.Any(k => Parse(k).col >= start.col && Parse(k).col <= end.col);
        }

        /// <summary>
        /// 只有已确认归属并迁出的行会从项目表删除；数据行随后上移，避免留下成片空行。
        /// 工作表含跨数据行的合并、批注、筛选、图形或公式时，保留原行号并只清空迁出行的值，防止引用错位。
        /// 零迁移时字节级拷贝原表。
        /// </summary>
        private static void WriteProjectCopy(byte[] bytes, List<LegacyRow> moved, Stream file)
        {
            file.Write(bytes, 0, bytes.Length);
            if (moved.Count == 0) return;
            file.Position = 0;
            using var zip = new ZipArchive(file, ZipArchiveMode.Update, leaveOpen: true);
            foreach (var sheet in moved.GroupBy(r => r.Part))
            {
                ZipArchiveEntry entry = zip.GetEntry(sheet.Key);
                XDocument document;
                using (var reader = entry.Open()) document = XDocument.Load(reader, LoadOptions.PreserveWhitespace);
                RemoveMovedRows(document, sheet.First().Sheet, new HashSet<int>(sheet.Select(r => r.RowNumber)));
                using var writer = entry.Open();
                writer.SetLength(0);
                document.Save(writer, SaveOptions.DisableFormatting);
            }
        }

        /// <summary>删除迁出的物理行并上移后续数据行；无法安全重排时退回清空值并提示。</summary>
        private static void RemoveMovedRows(XDocument document, string sheetName, HashSet<int> moved)
        {
            XElement data = document.Root.Element(s_Main + "sheetData");
            List<XElement> rows = data?.Elements(s_Main + "row").ToList();
            if (rows == null || rows.Count == 0 || moved.Count == 0) return;
            if (rows.Any(row => row.Attribute("r") == null) || HasDataRowReferences(document, data))
            {
                ClearMovedRows(rows, moved);
                Log.Warning(LogTag.Editor,
                    "网络指令表 {0} 含跨数据行的合并、批注、筛选、图形或公式，迁移后保留迁出行的空位以保护引用；请清理这些格式或手动删除空行。",
                    sheetName);
                return;
            }

            foreach (XElement row in rows) row.Remove();
            int next = c_FirstCmdDataRow;
            foreach (XElement row in rows.OrderBy(row => (int)row.Attribute("r")))
            {
                int line = (int)row.Attribute("r");
                if (line >= c_FirstCmdDataRow && moved.Contains(line)) continue;
                int target = line < c_FirstCmdDataRow ? line : next++;
                RenumberRow(row, target);
                data.Add(row);
            }
            UpdateDimension(document.Root, data);
        }

        /// <summary>保留原行号时只清空迁出行的值，样式、批注和行高保持不动。</summary>
        private static void ClearMovedRows(IEnumerable<XElement> rows, HashSet<int> moved)
        {
            foreach (XElement row in rows)
            {
                if ((int?)row.Attribute("r") is not int line || !moved.Contains(line)) continue;
                foreach (XElement cell in row.Elements(s_Main + "c"))
                {
                    cell.Element(s_Main + "v")?.Remove();
                    cell.Element(s_Main + "is")?.Remove();
                    cell.Attribute("t")?.Remove();
                }
            }
        }

        /// <summary>同步改写行号与单元格引用，列字母保持不变。</summary>
        private static void RenumberRow(XElement row, int line)
        {
            row.SetAttributeValue("r", line);
            foreach (XElement cell in row.Elements(s_Main + "c"))
            {
                string reference = (string)cell.Attribute("r");
                if (string.IsNullOrEmpty(reference)) continue;
                int split = 0;
                while (split < reference.Length && char.IsLetter(reference[split])) split++;
                if (split == 0) continue;
                cell.SetAttributeValue("r", reference.Substring(0, split) + line.ToString(CultureInfo.InvariantCulture));
            }
        }

        /// <summary>按重排后的实际单元格更新工作表使用范围。</summary>
        private static void UpdateDimension(XElement root, XElement data)
        {
            int lastColumn = 0, lastRow = 1;
            foreach (XElement row in data.Elements(s_Main + "row"))
            {
                lastRow = Math.Max(lastRow, (int)row.Attribute("r"));
                foreach (XElement cell in row.Elements(s_Main + "c"))
                {
                    string reference = (string)cell.Attribute("r");
                    if (string.IsNullOrEmpty(reference)) continue;
                    int column = 0, index = 0;
                    while (index < reference.Length && char.IsLetter(reference[index]))
                        column = column * 26 + char.ToUpperInvariant(reference[index++]) - 'A' + 1;
                    lastColumn = Math.Max(lastColumn, column);
                }
            }
            XElement dimension = root.Element(s_Main + "dimension");
            if (dimension != null && lastColumn > 0)
                dimension.SetAttributeValue("ref", $"A1:{ColumnName(lastColumn)}{lastRow.ToString(CultureInfo.InvariantCulture)}");
        }

        /// <summary>把一基列序号转成 Excel 列字母。</summary>
        internal static string ColumnName(int column)
        {
            var name = new Stack<char>();
            while (column > 0)
            {
                column--;
                name.Push((char)('A' + column % 26));
                column /= 26;
            }
            return new string(name.ToArray());
        }

        /// <summary>判断工作表是否有会随数据行上移而错位的引用；仅覆盖表头区域时仍可安全重排。</summary>
        private static bool HasDataRowReferences(XDocument document, XElement data)
        {
            if (data.Descendants(s_Main + "f").Any()) return true;
            foreach (XElement element in document.Root.Descendants())
            {
                switch (element.Name.LocalName)
                {
                    case "mergeCell":
                    case "hyperlink":
                    case "autoFilter":
                    case "dataValidation":
                    case "conditionalFormatting":
                        if (IntersectsDataRows((string)element.Attribute("ref") ?? (string)element.Attribute("sqref"))) return true;
                        break;
                    case "tablePart":
                    case "drawing":
                    case "legacyDrawing":
                    case "oleObject":
                    case "control":
                        return true;
                    case "brk":
                        if (int.TryParse((string)element.Attribute("id"), NumberStyles.Integer, CultureInfo.InvariantCulture, out int row) &&
                            row >= c_FirstCmdDataRow)
                            return true;
                        break;
                }
            }
            return false;
        }

        /// <summary>解析单元格或区域引用，判断是否覆盖数据行；整列引用按覆盖处理。</summary>
        private static bool IntersectsDataRows(string reference)
        {
            if (string.IsNullOrWhiteSpace(reference)) return false;
            foreach (string area in reference.Split(new[] { ' ', ',' }, StringSplitOptions.RemoveEmptyEntries))
            {
                string[] ends = area.Replace("$", "").Split(':');
                bool lettersOnly = true;
                int first = int.MaxValue, last = int.MinValue;
                foreach (string end in ends)
                {
                    int index = 0;
                    while (index < end.Length && char.IsLetter(end[index])) index++;
                    if (index == end.Length) continue;
                    lettersOnly = false;
                    if (int.TryParse(end.Substring(index), NumberStyles.Integer, CultureInfo.InvariantCulture, out int line))
                    {
                        first = Math.Min(first, line);
                        last = Math.Max(last, line);
                    }
                }
                if (lettersOnly && ends.Length > 1) return true;
                if (first != int.MaxValue && last >= c_FirstCmdDataRow) return true;
            }
            return false;
        }
    }
}
