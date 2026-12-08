/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  NetworkBuiltinWorkbook.Xlsx.cs
 * author:    taoye
 * created:   2026/12/4
 * descrip:   保留指令模板的保护、样式与冻结窗格，生成主表和末页备份
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Xml.Linq;

namespace NovaFramework.Editor
{
    internal static partial class NetworkBuiltinWorkbook
    {
        private static readonly XNamespace s_Main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main";
        private static readonly XNamespace s_Rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships";
        // 与内置模板使用的 Excel 工作表密码验证值一致，不涉及文件内容加密。
        private const string c_TemplateProtectionHash = "CCA0";

        /// <summary>检查受保护工作簿的两张表及可编辑范围。未知 sheet 或公式会阻止覆盖，保护被手工撤销则须重新生成。</summary>
        private static bool CheckLayout(byte[] bytes)
        {
            using var stream = new MemoryStream(bytes, false);
            using var archive = new ZipArchive(stream, ZipArchiveMode.Read);
            var paths = GetSheetParts(archive);
            XElement styles = LoadPart(archive, "xl/styles.xml").Element(s_Main + "cellXfs");
            var locked = styles.Elements(s_Main + "xf")
                .Select(xf => !IsFalse((string)xf.Element(s_Main + "protection")?.Attribute("locked")))
                .ToArray();

            bool correct = true;
            for (int sheet = 0; sheet < paths.Length; sheet++)
            {
                XElement root = LoadPart(archive, paths[sheet]);
                XElement data = root.Element(s_Main + "sheetData");
                if (data.Descendants(s_Main + "f").Any() || data.Descendants(s_Main + "c").Any(c => (string)c.Attribute("t") == "e"))
                    throw new InvalidDataException("内置指令表只接受字段值。请先将公式或错误单元格改为实际文本，项目修改已保留。");
                XElement protection = root.Element(s_Main + "sheetProtection");
                correct &= ((string)protection?.Attribute("sheet") == "1" || (string)protection?.Attribute("sheet") == "true")
                           && string.Equals((string)protection?.Attribute("password"), c_TemplateProtectionHash, StringComparison.OrdinalIgnoreCase);
                var columns = root.Element(s_Main + "cols")?.Elements(s_Main + "col").ToArray() ?? Array.Empty<XElement>();
                int limit = sheet == 0 ? 6 : s_BackupHeader.Length;
                for (int column = 1; column <= limit; ++column)
                {
                    int style = ColumnStyle(columns, column);
                    correct &= locked[style] == (sheet != 0 || column <= 2);
                }
                foreach (XElement row in data.Elements(s_Main + "row"))
                {
                    int line = (int)row.Attribute("r");
                    for (int column = 1; column <= limit; ++column)
                    {
                        string address = ((char)('A' + column - 1)).ToString() + line;
                        XElement cell = row.Elements(s_Main + "c").FirstOrDefault(c => (string)c.Attribute("r") == address);
                        int style = (int?)cell?.Attribute("s") ?? (int?)row.Attribute("s") ?? ColumnStyle(columns, column);
                        bool expectedLocked = sheet != 0 || column <= 2 || line <= 4;
                        // 标题行中没有实际内容的格子不影响受保护的 Name 与项目字段。
                        if (cell != null || line > 4 || column == 2)
                            correct &= locked[style] == expectedLocked;
                    }
                }
            }
            return correct;
        }

        /// <summary>读取 OOXML 保护属性的两种 false 写法。</summary>
        private static bool IsFalse(string value) => value == "0" || value == "false";

        /// <summary>从列范围定义中取新行使用的列样式，没有定义时采用默认样式。</summary>
        private static int ColumnStyle(XElement[] columns, int index) =>
            (int?)columns.FirstOrDefault(c => (int)c.Attribute("min") <= index && index <= (int)c.Attribute("max"))?.Attribute("style") ?? 0;

        /// <summary>通过工作簿关系查找两张表的真实 ZIP 路径，拒绝覆盖多出来的项目工作页。</summary>
        private static string[] GetSheetParts(ZipArchive zip)
        {
            var sheets = LoadPart(zip, "xl/workbook.xml").Element(s_Main + "sheets").Elements(s_Main + "sheet").ToArray();
            if (!sheets.Select(s => (string)s.Attribute("name")).SequenceEqual(new[] { SheetName, BackupSheetName }))
                throw new InvalidDataException($"内置工作簿必须按序包含 {SheetName}、{BackupSheetName} 两页。请先移出额外工作页。");
            var targets = LoadPart(zip, "xl/_rels/workbook.xml.rels").Elements()
                .ToDictionary(rel => (string)rel.Attribute("Id"), rel => (string)rel.Attribute("Target"));
            return sheets.Select(sheet =>
            {
                string part = targets[(string)sheet.Attribute(s_Rel + "id")];
                return new Uri(new Uri("http://package/xl/workbook.xml"), part).AbsolutePath.TrimStart('/');
            }).ToArray();
        }

        /// <summary>读取模板或已有工作簿内的指定 XML 部件，缺失时停止生成。</summary>
        private static XElement LoadPart(ZipArchive zip, string path)
        {
            var entry = zip.GetEntry(path) ?? throw new InvalidDataException($"Excel 缺少部件 {path}。");
            using var stream = entry.Open();
            return XElement.Load(stream);
        }

        /// <summary>基于权威模板生成文件，仅替换两个 sheet 的数据区，其余模板部件原样复制。</summary>
        private static void WriteWorkbook(string template, string path, List<string[]> main, List<string[]> backup)
        {
            byte[] bytes = File.ReadAllBytes(template);
            if (!CheckLayout(bytes))
                throw new InvalidDataException($"内置模板缺少正确的工作表保护或可编辑列设置：{template}");
            using var input = new MemoryStream(bytes, false);
            using var source = new ZipArchive(input, ZipArchiveMode.Read);
            string[] parts = GetSheetParts(source);
            using var file = new FileStream(path, FileMode.CreateNew, FileAccess.Write, FileShare.None);
            using var result = new ZipArchive(file, ZipArchiveMode.Create);
            foreach (ZipArchiveEntry entry in source.Entries)
            {
                using var output = result.CreateEntry(entry.FullName, CompressionLevel.Optimal).Open();
                if (entry.FullName == parts[0] || entry.FullName == parts[1])
                {
                    XElement root = LoadPart(source, entry.FullName);
                    bool isMain = entry.FullName == parts[0];
                    ReplaceRows(root, isMain ? 5 : 2, isMain ? 6 : 7, isMain ? main : backup);
                    root.Save(output, SaveOptions.DisableFormatting);
                }
                else
                {
                    using var contents = entry.Open();
                    contents.CopyTo(output);
                }
            }
        }

        /// <summary>复制模板的空数据行并回填文本；显式空格子仍保留原保护样式，避免 Name 可被改写。</summary>
        private static void ReplaceRows(XElement root, int first, int width, List<string[]> values)
        {
            XElement data = root.Element(s_Main + "sheetData");
            var prototypes = data.Elements(s_Main + "row").Where(r => (int)r.Attribute("r") >= first).ToList();
            XElement prototype = prototypes.FirstOrDefault(r => (int)r.Attribute("r") == first);
            if (prototype == null || prototype.Elements(s_Main + "c").Count() != width)
                throw new InvalidDataException($"内置模板第 {first} 行缺少 {width} 个格式单元格。");
            foreach (var row in prototypes) row.Remove();
            for (int n = 0; n < Math.Max(1, values.Count); ++n)
            {
                int line = first + n;
                XElement row = new XElement(prototype);
                row.SetAttributeValue("r", line);
                int column = 0;
                foreach (XElement cell in row.Elements(s_Main + "c"))
                {
                    cell.SetAttributeValue("r", ((char)('A' + column)).ToString() + line);
                    cell.RemoveNodes();
                    cell.SetAttributeValue("t", null);
                    string value = n < values.Count ? values[n][column] : "";
                    if (value.Length != 0)
                    {
                        cell.SetAttributeValue("t", "inlineStr");
                        cell.Add(new XElement(s_Main + "is",
                            new XElement(s_Main + "t", new XAttribute(XNamespace.Xml + "space", "preserve"), value)));
                    }
                    column++;
                }
                data.Add(row);
            }
            int lastRow = first + Math.Max(1, values.Count) - 1;
            root.Element(s_Main + "dimension")?.SetAttributeValue("ref", $"A1:{(char)('A' + width - 1)}{lastRow}");
        }
    }
}
