/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  NetworkHostKeyWorkbookUpgrade.Notes.cs
 * author:    taoye
 * created:   2026/12/29
 * descrip:   域名表第 4 行的 Excel 单元格批注
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Xml.Linq;
using static NovaFramework.Editor.NetworkBuiltinWorkbook;

namespace NovaFramework.Editor
{
    internal static partial class NetworkHostKeyWorkbookUpgrade
    {
        private const string RegionNote = "必填。通用行填 Default，不能与国家码混填。专用行填两位国家码，例如 RU。多个国家码用英文逗号分隔，逗号后可加空格，例如 RU, KZ。";
        private const string BackupNote = "可选。填写与主域名协议相同的完整地址，末尾不加 /。多个地址按尝试顺序用英文逗号分隔，逗号后可加空格，例如 https://a.example.com, https://b.example.com。";
        private static readonly XNamespace s_PackageRel = "http://schemas.openxmlformats.org/package/2006/relationships";
        private static readonly XNamespace s_Vml = "urn:schemas-microsoft-com:vml";
        private static readonly XNamespace s_Excel = "urn:schemas-microsoft-com:office:excel";

        /// <summary>传统 Excel 批注由正文、VML 形状及工作页关系共同组成。沿用已有部件，保留其他批注和超链接。</summary>
        private static bool EnsureNotes(ZipArchive zip, string part, Header header, Dictionary<string, XElement> metadata)
        {
            int split = part.LastIndexOf('/') + 1;
            string file = part.Substring(split);
            string relPath = part.Substring(0, split) + "_rels/" + file + ".rels";
            var rels = zip.GetEntry(relPath) != null ? LoadPart(zip, relPath) : new XElement(s_PackageRel + "Relationships");
            string Resolve(string kind, string target, out string id)
            {
                var rel = rels.Elements().SingleOrDefault(r => (string)r.Attribute("Type") == s_Rel.NamespaceName + "/" + kind);
                if (rel != null)
                {
                    id = (string)rel.Attribute("Id");
                    return LegacyPartPath((string)rel.Attribute("Target"), part);
                }
                string path = LegacyPartPath(target, part);
                string newId = "rIdNova" + kind;
                if (zip.GetEntry(path) != null || rels.Elements().Any(r => (string)r.Attribute("Id") == newId))
                    throw new InvalidDataException($"域名表的批注位置已被占用：{path}。");
                id = newId;
                rels.Add(new XElement(s_PackageRel + "Relationship", new XAttribute("Id", id),
                    new XAttribute("Type", s_Rel.NamespaceName + "/" + kind), new XAttribute("Target", target)));
                return path;
            }

            string stem = Path.GetFileNameWithoutExtension(file);
            string commentsPath = Resolve("comments", $"../comments/nova-{stem}.xml", out _);
            string vmlPath = Resolve("vmlDrawing", $"../drawings/nova-{stem}.vml", out string drawingId);
            bool newDrawing = zip.GetEntry(vmlPath) == null;
            if (newDrawing) header.DrawingId = drawingId;
            var comments = zip.GetEntry(commentsPath) != null ? LoadPart(zip, commentsPath) :
                new XElement(s_Main + "comments", new XElement(s_Main + "authors"), new XElement(s_Main + "commentList"));
            var drawing = newDrawing ? CreateDrawing() : LoadPart(zip, vmlPath);
            var list = comments.Element(s_Main + "commentList") ?? throw new InvalidDataException("域名表的批注列表无效。");
            var authors = comments.Element(s_Main + "authors") ?? throw new InvalidDataException("域名表的批注作者列表无效。");
            foreach (var note in list.Elements(s_Main + "comment"))
                note.SetAttributeValue("ref", MapAddress((string)note.Attribute("ref"), header));
            var columns = new HashSet<int>();
            foreach (var data in drawing.Descendants(s_Excel + "ClientData").Where(n => (string)n.Attribute("ObjectType") == "Note"))
            {
                var col = data.Element(s_Excel + "Column");
                if (col == null) throw new InvalidDataException("域名表的批注缺少列位置。");
                int mapped = header.Map((int)col + 1);
                col.SetValue(mapped - 1);
                if ((int?)data.Element(s_Excel + "Row") == 3) columns.Add(mapped);
            }

            bool changed = newDrawing;
            void Add(int column, string hint)
            {
                string address = ColumnName(column) + "4";
                var note = list.Elements(s_Main + "comment").SingleOrDefault(c => (string)c.Attribute("ref") == address);
                if (note == null)
                {
                    var names = authors.Elements(s_Main + "author").Select(a => a.Value).ToList();
                    int author = names.IndexOf("Nova");
                    if (author < 0)
                    {
                        author = names.Count;
                        authors.Add(new XElement(s_Main + "author", "Nova"));
                    }
                    list.Add(new XElement(s_Main + "comment", new XAttribute("ref", address), new XAttribute("authorId", author),
                        new XElement(s_Main + "text", new XElement(s_Main + "t", hint))));
                    changed = true;
                }
                else if (!note.Value.Contains(hint))
                {
                    // 项目自有说明保留在前面，不替换作者和富文本。
                    var text = note.Element(s_Main + "text") ?? throw new InvalidDataException($"批注 {address} 缺少正文。");
                    if (text.Element(s_Main + "t") is XElement plain) plain.Value += "\n" + hint;
                    else text.Add(new XElement(s_Main + "r", new XElement(s_Main + "t", new XAttribute(XNamespace.Xml + "space", "preserve"), "\n" + hint)));
                    changed = true;
                }
                if (columns.Contains(column)) return;
                AddShape(drawing, column);
                changed = true;
            }
            Add(header.Target, RegionNote);
            Add(header.Map(header.Fallback), BackupNote);
            if (!changed && !header.Upgrade) return false;
            metadata[relPath] = rels;
            metadata[commentsPath] = comments;
            metadata[vmlPath] = drawing;

            const string typesPath = "[Content_Types].xml";
            if (!metadata.TryGetValue(typesPath, out var types)) metadata[typesPath] = types = LoadPart(zip, typesPath);
            if (!types.Elements().Any(t => (string)t.Attribute("Extension") == "vml"))
                types.AddFirst(new XElement(types.Name.Namespace + "Default", new XAttribute("Extension", "vml"),
                    new XAttribute("ContentType", "application/vnd.openxmlformats-officedocument.vmlDrawing")));
            if (!types.Elements().Any(t => (string)t.Attribute("PartName") == "/" + commentsPath))
                types.Add(new XElement(types.Name.Namespace + "Override", new XAttribute("PartName", "/" + commentsPath),
                    new XAttribute("ContentType", "application/vnd.openxmlformats-officedocument.spreadsheetml.comments+xml")));
            return true;
        }

        /// <summary>Excel 传统批注使用 202 号文本框，坐标按零基行列填写。</summary>
        private static XElement CreateDrawing() => XElement.Parse(
            @"<xml xmlns:v='urn:schemas-microsoft-com:vml' xmlns:o='urn:schemas-microsoft-com:office:office'
                   xmlns:x='urn:schemas-microsoft-com:office:excel'>
                <o:shapelayout v:ext='edit'><o:idmap v:ext='edit' data='1'/></o:shapelayout>
                <v:shapetype id='_x0000_t202' coordsize='21600,21600' o:spt='202' path='m,l,21600r21600,l21600,xe'>
                    <v:stroke joinstyle='miter'/><v:path gradientshapeok='t' o:connecttype='rect'/>
                </v:shapetype>
              </xml>");

        /// <summary>仅为缺少标记的单元格增加隐藏的批注框，不替换已有图形。</summary>
        private static void AddShape(XElement drawing, int column)
        {
            if (!drawing.Elements(s_Vml + "shapetype").Any(t => (string)t.Attribute("id") == "_x0000_t202"))
                drawing.AddFirst(CreateDrawing().Element(s_Vml + "shapetype"));
            int number = 1025;
            while (drawing.Elements(s_Vml + "shape").Any(s => (string)s.Attribute("id") == "_x0000_s" + number)) number++;
            drawing.Add(XElement.Parse($@"<v:shape xmlns:v='urn:schemas-microsoft-com:vml' xmlns:x='urn:schemas-microsoft-com:office:excel'
                    id='_x0000_s{number}' type='#_x0000_t202' fillcolor='#ffffe1'
                    style='position:absolute;margin-left:60pt;margin-top:2pt;width:280pt;height:110pt;visibility:hidden'>
                <v:shadow on='t' color='black' obscured='t'/><v:textbox><div style='text-align:left'/></v:textbox>
                <x:ClientData ObjectType='Note'><x:MoveWithCells/><x:SizeWithCells/><x:AutoFill>False</x:AutoFill>
                    <x:Row>3</x:Row><x:Column>{column - 1}</x:Column>
                </x:ClientData></v:shape>"));
        }
    }
}
