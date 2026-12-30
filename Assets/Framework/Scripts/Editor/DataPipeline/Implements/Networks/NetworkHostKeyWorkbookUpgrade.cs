/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  NetworkHostKeyWorkbookUpgrade.cs
 * author:    taoye
 * created:   2026/12/29
 * descrip:   为旧域名表补齐字段与批注，调整区域列顺序并保留项目数据
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Xml;
using System.Xml.Linq;
using static NovaFramework.Editor.NetworkBuiltinWorkbook;
using IOPath = System.IO.Path;

namespace NovaFramework.Editor
{
    /// <summary>只升级已登记的域名源表。旧主备地址迁为 Default 通用行，已升级的表不重复写入。</summary>
    internal static partial class NetworkHostKeyWorkbookUpgrade
    {
        private static readonly XNamespace s_Main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main";
        private static readonly XNamespace s_Rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships";

        /// <summary>检查源文件快照，全部工作页处理成功后再原子替换。已经是新结构时不写文件。</summary>
        internal static bool Ensure(string path)
        {
            string target = IOPath.GetFullPath(path);
            using var lease = EditorUtil.FileSystem.AcquireWorkspace(target);
            using var original = new FileStream(target, FileMode.Open, FileAccess.Read, FileShare.Read | FileShare.Delete);
            using var snapshot = new MemoryStream();
            original.CopyTo(snapshot);
            snapshot.Position = 0;
            using var source = new ZipArchive(snapshot, ZipArchiveMode.Read, true);
            var metadata = new Dictionary<string, XElement>();
            var changes = ReadChanges(source, metadata);
            if (changes.Count == 0) return false;

            CheckWritable(target);
            string staged = EditorUtil.FileSystem.WriteTemporarySibling(target, stream =>
            {
                using var result = new ZipArchive(stream, ZipArchiveMode.Create, true);
                foreach (var entry in source.Entries)
                {
                    if (metadata.ContainsKey(entry.FullName) || changes.ContainsKey(entry.FullName)) continue;
                    using var input = entry.Open();
                    using var output = result.CreateEntry(entry.FullName).Open();
                    input.CopyTo(output);
                }
                foreach (var part in metadata)
                {
                    using var output = result.CreateEntry(part.Key).Open();
                    part.Value.Save(output, SaveOptions.DisableFormatting);
                }
                foreach (var sheet in changes)
                {
                    using var input = source.GetEntry(sheet.Value.Source).Open();
                    using var output = result.CreateEntry(sheet.Key).Open();
                    WriteSheet(input, output, sheet.Value);
                }
            });
            try
            {
                CheckWritable(target);
                if (!File.ReadAllBytes(target).SequenceEqual(snapshot.ToArray()))
                    throw new IOException("域名表在升级期间发生变化，已保留最新内容。");
                File.Replace(staged, target, null);
                return true;
            }
            finally
            {
                if (File.Exists(staged)) File.Delete(staged);
            }
        }

        /// <summary>编辑器中的未保存内容优先。即使操作系统允许替换只读文件，也不得覆盖。</summary>
        private static void CheckWritable(string path)
        {
            ThrowIfOpen(path);
            if ((File.GetAttributes(path) & (FileAttributes.ReadOnly | FileAttributes.ReparsePoint)) != 0)
                throw new IOException("域名表为只读文件或链接，未自动修改。");
        }

        /// <summary>通过工作簿关系取实际路径，兼容共享字符串与内联文本。只有早期官方单页布局需要改工作簿登记。</summary>
        private static Dictionary<string, Header> ReadChanges(ZipArchive zip, Dictionary<string, XElement> metadata)
        {
            var result = new Dictionary<string, Header>();
            var relationships = LoadPart(zip, "xl/_rels/workbook.xml.rels");
            var relations = relationships.Elements().ToDictionary(r => (string)r.Attribute("Id"));
            var strings = relations.Values.SingleOrDefault(r => ((string)r.Attribute("Type")).EndsWith("/sharedStrings", StringComparison.Ordinal));
            var shared = strings == null ? Array.Empty<XElement>() :
                LoadPart(zip, LegacyPartPath((string)strings.Attribute("Target"))).Elements(s_Main + "si").ToArray();
            var workbook = LoadPart(zip, "xl/workbook.xml");
            var sheets = workbook.Element(s_Main + "sheets").Elements(s_Main + "sheet")
                .Where(s => !((string)s.Attribute("name")).StartsWith("#", StringComparison.Ordinal))
                .ToDictionary(s => (string)s.Attribute("name"), s => relations[(string)s.Attribute(s_Rel + "id")]);
            foreach (var pair in sheets)
            {
                string name = pair.Key;
                bool single = sheets.Count == 1 && (name == "NetworkHostKeys" || name == "NetworkHostKeysTemplate");
                if (!single)
                {
                    int split = name.LastIndexOf('-');
                    if (split <= 0) continue;
                    string suffix = name.Substring(split);
                    if (suffix != "-Debug" && suffix != "-Release") continue;
                    if (!sheets.ContainsKey(name.Substring(0, split) + (suffix == "-Debug" ? "-Release" : "-Debug"))) continue;
                }
                if (!((string)pair.Value.Attribute("Type")).EndsWith("/worksheet", StringComparison.Ordinal))
                    throw new InvalidDataException($"无法识别域名工作页 {name}。");
                string part = LegacyPartPath((string)pair.Value.Attribute("Target"));
                using var stream = (zip.GetEntry(part) ?? throw new InvalidDataException($"缺少域名工作页 {name}。")).Open();
                using var reader = XmlReader.Create(stream);
                if (!reader.ReadToFollowing("sheetData", s_Main.NamespaceName))
                    throw new InvalidDataException($"域名工作页 {name} 缺少数据区。");
                var header = new Header { Single = single, Source = part, Shared = shared };
                reader.Read();
                while (reader.MoveToContent() == XmlNodeType.Element && reader.LocalName == "row")
                {
                    int number = int.Parse(reader.GetAttribute("r"));
                    if (number > 4) break;
                    header.Rows.Add(number, (XElement)XNode.ReadFrom(reader));
                }
                header.Prepare(name, shared);
                if (single)
                {
                    PairLegacySheet(zip, workbook, relationships, pair.Value, part, name, metadata);
                    const string release = "xl/worksheets/sheet2.xml";
                    EnsureNotes(zip, release, header, metadata);
                    result.Add(release, header);
                }
                if (EnsureNotes(zip, part, header, metadata) || header.Upgrade) result.Add(part, header);
            }
            return result;
        }

        /// <summary>为未分环境的旧版标准表保留同一基础页名，生成内容相同的双页。存在跨页引用或附件时不自动复制。</summary>
        private static void PairLegacySheet(ZipArchive zip, XElement workbook, XElement relationships, XElement relation,
            string part, string name, Dictionary<string, XElement> metadata)
        {
            var sheets = workbook.Element(s_Main + "sheets");
            const string id = "rIdNovaHostRelease";
            if (sheets.Elements().Count() != 1 || part != "xl/worksheets/sheet1.xml" ||
                zip.GetEntry("xl/worksheets/_rels/sheet1.xml.rels") != null || zip.GetEntry("xl/worksheets/sheet2.xml") != null ||
                workbook.Descendants(s_Main + "definedName").Any() ||
                relationships.Elements().Any(r => (string)r.Attribute("Id") == id))
                throw new InvalidDataException("旧版域名表有额外引用或自定义工作页，请先手动分为 -Debug 和 -Release 两页。");
            var first = sheets.Elements().Single();
            first.SetAttributeValue("name", name + "-Debug");
            sheets.Add(new XElement(s_Main + "sheet", new XAttribute("name", name + "-Release"),
                new XAttribute("sheetId", (int)first.Attribute("sheetId") + 1), new XAttribute(s_Rel + "id", id)));
            relationships.Add(new XElement(relation.Name, new XAttribute("Id", id), relation.Attribute("Type"),
                new XAttribute("Target", "worksheets/sheet2.xml")));
            var types = LoadPart(zip, "[Content_Types].xml");
            var type = types.Elements().Single(c => (string)c.Attribute("PartName") == "/" + part);
            types.Add(new XElement(type.Name, new XAttribute("PartName", "/xl/worksheets/sheet2.xml"), type.Attribute("ContentType")));
            metadata.Add("xl/workbook.xml", workbook);
            metadata.Add("xl/_rels/workbook.xml.rels", relationships);
            metadata.Add("[Content_Types].xml", types);
            // 单页复制后共享字符串的引用次数加倍，字符串本身与索引保持原样。
            if (zip.GetEntry("xl/sharedStrings.xml") != null)
            {
                var strings = LoadPart(zip, "xl/sharedStrings.xml");
                if (strings.Attribute("count") != null) strings.SetAttributeValue("count", (long)strings.Attribute("count") * 2);
                metadata.Add("xl/sharedStrings.xml", strings);
            }
        }

        /// <summary>只保存前四行。旧模板可能包含上百万条空白格式行，不能把整张表载入内存。</summary>
        private sealed class Header
        {
            internal readonly Dictionary<int, XElement> Rows = new();
            internal readonly HashSet<int> Added = new();
            internal bool Single;

            internal string Source;
            internal string DrawingId;
            internal XElement[] Shared;
            internal int Name, Primary, Region, Fallback, Width;

            // 补列后先沿用旧坐标，写入时将区域列移至主域名前面，其余字段保持相对顺序。
            internal int Target => Region < Primary ? Primary - 1 : Primary;
            internal bool Upgrade => Region != Target || Added.Count != 0;

            internal int Map(int column)
            {
                if (column == Region) return Target;
                if (column >= Target && column < Region) return column + 1;
                if (column > Region && column <= Target) return column - 1;
                return column;
            }

            /// <summary>按表头寻找列。缺列先在最后一个有名字段之后预留，碰到未命名的数据时放弃整本更新。</summary>
            internal void Prepare(string name, XElement[] shared)
            {
                if (!Rows.TryGetValue(2, out XElement vars) || !Rows.ContainsKey(3) || !Rows.ContainsKey(4))
                    throw new InvalidDataException($"请检查域名工作页 {name} 的四行表头。");
                var fields = vars.Elements(s_Main + "c")
                    .ToDictionary(c => Column((string)c.Attribute("r")), c => LegacyText(c, shared));
                var names = fields.Where(kv => !string.IsNullOrEmpty(kv.Value)).ToArray();
                if (!fields.TryGetValue(1, out string marker) || marker != "##var" ||
                    LegacyText(Rows[3].Elements(s_Main + "c").FirstOrDefault(), shared) != "##type" ||
                    LegacyText(Rows[4].Elements(s_Main + "c").FirstOrDefault(), shared) != "##comment" ||
                    names.Count(kv => kv.Value == "Name") != 1 || names.Count(kv => kv.Value == "Value") != 1 ||
                    names.Count(kv => kv.Value == "RegionType") > 1 || names.Count(kv => kv.Value == "FallbackValue") > 1)
                    throw new InvalidDataException($"域名工作页 {name} 的表头标记、字段名称或数量不符合标准。");
                if (Single && (!names.OrderBy(kv => kv.Key).Select(kv => kv.Value).SequenceEqual(new[] { "##var", "Name", "#Desc", "Value" }) ||
                    Rows.Values.Any(r => r.Descendants(s_Main + "f").Any()) ||
                    !Rows.TryGetValue(1, out var title) || !title.Elements(s_Main + "c")
                        .Any(c => LegacyText(c, shared).StartsWith("网络域名", StringComparison.Ordinal))))
                    throw new InvalidDataException("无法识别早期单页域名模板，请手动分为 -Debug 和 -Release 两页。");
                Primary = names.Single(kv => kv.Value == "Value").Key;
                Name = names.Single(kv => kv.Value == "Name").Key;
                int index = names.Max(kv => kv.Key);
                foreach (string key in new[] { "FallbackValue", "RegionType" })
                {
                    if (fields.ContainsValue(key)) continue;
                    if (++index > 16384) throw new InvalidDataException($"域名工作页 {name} 已无可用列。");
                    Added.Add(index);
                    fields[index] = key;
                    SetCell(Rows[2], index, Primary, key);
                    SetCell(Rows[3], index, Primary, "string");
                    SetCell(Rows[4], index, Primary, key == "RegionType" ? "区域类型" : "备用域名");
                }
                Width = index;
                Region = fields.Single(kv => kv.Value == "RegionType").Key;
                Fallback = fields.Single(kv => kv.Value == "FallbackValue").Key;
            }
        }

        /// <summary>将 A1 地址转为一基列号，保留稀疏单元格间的空白。</summary>
        private static int Column(string address)
        {
            int index = 0;
            foreach (char c in address)
            {
                if (c < 'A' || c > 'Z') break;
                index = checked(index * 26 + c - 'A' + 1);
            }
            return index;
        }

        /// <summary>复用现有空格式格或复制主域名列样式；遇到已有值或公式时放弃整本更新。</summary>
        private static void SetCell(XElement row, int index, int prototype, string value)
        {
            var cells = row.Elements(s_Main + "c").ToDictionary(c => Column((string)c.Attribute("r")));
            if (!cells.TryGetValue(index, out var cell))
            {
                cell = new XElement(s_Main + "c", new XAttribute("r", ColumnName(index) + row.Attribute("r").Value));
                if (cells.TryGetValue(prototype, out var sample)) cell.SetAttributeValue("s", (string)sample.Attribute("s"));
                var next = row.Elements(s_Main + "c").FirstOrDefault(c => Column((string)c.Attribute("r")) > index);
                if (next != null) next.AddBeforeSelf(cell);
                else row.Add(cell);
                row.Attribute("spans")?.Remove();
            }
            if (cell.HasElements) throw Occupied(cell);
            cell.SetAttributeValue("t", "inlineStr");
            cell.Add(new XElement(s_Main + "is", new XElement(s_Main + "t", value)));
        }

        /// <summary>未命名的列也可能包含项目数据，禁止将它意外作为备用地址或国家码导出。</summary>
        private static InvalidDataException Occupied(XElement cell) =>
            new InvalidDataException($"域名表待补列的 {cell.Attribute("r")?.Value} 已有内容，请先检查该列。");

        /// <summary>移动实际单元格与样式。仅对升级前就存在的业务行回填 Default，不把后续漏填的行自动当通用行。</summary>
        private static void UpgradeRow(XElement row, Header header)
        {
            int number = (int)row.Attribute("r");
            var cells = row.Elements(s_Main + "c").ToDictionary(c => Column((string)c.Attribute("r")));
            if (number > 4)
            {
                foreach (int added in header.Added)
                    if (cells.TryGetValue(added, out var occupied) && occupied.HasElements) throw Occupied(occupied);
                if (row.Descendants(s_Main + "f").Any())
                    throw new InvalidDataException($"域名表第 {number} 行含公式，无法安全调整引用，请先核对原表。");

                string Text(int index) => cells.TryGetValue(index, out var c) ? LegacyText(c, header.Shared) : "";
                if (!string.IsNullOrWhiteSpace(Text(header.Name)) && !Text(1).StartsWith("#", StringComparison.Ordinal))
                {
                    string old = Text(header.Region);
                    if (string.IsNullOrWhiteSpace(old) || string.Equals(old.Trim(), "All", StringComparison.OrdinalIgnoreCase))
                    {
                        if (cells.TryGetValue(header.Region, out var region)) region.RemoveNodes();
                        SetCell(row, header.Region, header.Primary, "Default");
                    }
                    string backups = Text(header.Fallback);
                    if (backups.Contains('|'))
                    {
                        cells[header.Fallback].RemoveNodes();
                        SetCell(row, header.Fallback, header.Primary, backups.Replace('|', ','));
                    }
                }
            }

            var sorted = row.Elements(s_Main + "c").ToArray();
            foreach (var cell in sorted)
            {
                int index = Column((string)cell.Attribute("r"));
                cell.SetAttributeValue("r", ColumnName(header.Map(index)) + number);
                cell.Remove();
            }
            row.AddFirst(sorted.OrderBy(c => Column((string)c.Attribute("r"))));
            row.Attribute("spans")?.Remove();
        }

        /// <summary>按列移动宽度、样式及隐藏状态。仅拆分与移动区间相交的列组。</summary>
        private static void MoveColumns(XElement cols, Header header)
        {
            int low = Math.Min(header.Target, header.Region);
            int high = Math.Max(header.Target, header.Region);
            var ranges = new List<XElement>();
            foreach (var col in cols.Elements(s_Main + "col"))
            {
                int min = (int)col.Attribute("min"), max = (int)col.Attribute("max");
                if (max < low || min > high || (min <= low && max >= high))
                {
                    ranges.Add(col);
                    continue;
                }
                void Add(int first, int last)
                {
                    var range = new XElement(col);
                    range.SetAttributeValue("min", first);
                    range.SetAttributeValue("max", last);
                    ranges.Add(range);
                }
                if (min < low) Add(min, low - 1);
                for (int i = Math.Max(low, min); i <= Math.Min(high, max); i++) Add(header.Map(i), header.Map(i));
                if (max > high) Add(high + 1, max);
            }
            cols.ReplaceNodes(ranges.OrderBy(c => (int)c.Attribute("min")));
        }

        /// <summary>超链接和批注跟随对应数据格移动，链接关系及目标地址保持不变。</summary>
        private static string MapAddress(string address, Header header)
        {
            int column = Column(address);
            if (column <= 0) throw new InvalidDataException($"无法识别域名表单元格 {address}。");
            return ColumnName(header.Map(column)) + address.Substring(ColumnName(column).Length);
        }

        /// <summary>按行处理旧表。保留百万行模板中的空格式行，不在内存展开整张工作页。</summary>
        private static void WriteSheet(Stream input, Stream output, Header header)
        {
            using var reader = XmlReader.Create(input);
            using var writer = XmlWriter.Create(output);
            reader.MoveToContent();
            bool addDrawing = header.DrawingId != null;
            while (!reader.EOF)
            {
                // legacyDrawing 在页边距及 drawing 之后，在页眉图、对象、表和扩展之前。
                if (addDrawing && (reader.Depth == 1 && reader.NodeType == XmlNodeType.Element &&
                    (reader.LocalName is "legacyDrawingHF" or "picture" or "oleObjects" or "controls" or "webPublishItems" or "tableParts" or "extLst")
                    || reader.Depth == 0 && reader.NodeType == XmlNodeType.EndElement))
                {
                    new XElement(s_Main + "legacyDrawing", new XAttribute(s_Rel + "id", header.DrawingId)).WriteTo(writer);
                    addDrawing = false;
                }
                if (reader.NodeType == XmlNodeType.EndElement)
                {
                    writer.WriteEndElement();
                    reader.Read();
                }
                else if (reader.NodeType != XmlNodeType.Element || reader.NamespaceURI != s_Main.NamespaceName)
                    writer.WriteNode(reader, true);
                else if (reader.LocalName == "dimension")
                {
                    var dimension = (XElement)XNode.ReadFrom(reader);
                    var bounds = dimension.Attribute("ref").Value.Split(':');
                    string last = bounds.Last();
                    if (Column(last) < header.Width)
                        dimension.SetAttributeValue("ref", bounds[0] + ":" + ColumnName(header.Width) + last.Substring(ColumnName(Column(last)).Length));
                    dimension.WriteTo(writer);
                }
                else if (reader.LocalName == "worksheet" || reader.LocalName == "sheetData")
                {
                    writer.WriteStartElement(reader.Prefix, reader.LocalName, reader.NamespaceURI);
                    writer.WriteAttributes(reader, true);
                    reader.Read();
                }
                else if (header.Upgrade && reader.LocalName == "row" && !reader.IsEmptyElement)
                {
                    int number = int.Parse(reader.GetAttribute("r"));
                    XElement row;
                    if (header.Rows.TryGetValue(number, out var original))
                    {
                        row = new XElement(original);
                        reader.Skip();
                    }
                    else row = (XElement)XNode.ReadFrom(reader);
                    UpgradeRow(row, header);
                    row.WriteTo(writer);
                }
                else if (header.Upgrade && reader.LocalName == "cols")
                {
                    var cols = (XElement)XNode.ReadFrom(reader);
                    MoveColumns(cols, header);
                    cols.WriteTo(writer);
                }
                else if (header.Upgrade && reader.LocalName == "hyperlinks")
                {
                    var links = (XElement)XNode.ReadFrom(reader);
                    foreach (var link in links.Elements(s_Main + "hyperlink"))
                    {
                        string address = (string)link.Attribute("ref");
                        if (address.Contains(':')) throw new InvalidDataException($"域名表含跨格超链接 {address}，请先核对原表。");
                        link.SetAttributeValue("ref", MapAddress(address, header));
                    }
                    links.WriteTo(writer);
                }
                else writer.WriteNode(reader, true);
            }
        }
    }
}
