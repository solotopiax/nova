/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  NetworkBuiltinWorkbook.MigrationCatalog.cs
 * author:    taoye
 * created:   2026/12/07
 * descrip:   为旧指令表迁移识别未安装扩展包的指令及字段默认值
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEditor.PackageManager;

namespace NovaFramework.Editor
{
    internal static partial class NetworkBuiltinWorkbook
    {
        internal const string MigrationIndexFile = "NetworkCmdsMigrationIndex.json";

        /// <summary>仅旧项目迁移冻结离线索引，以及索引涉及的实际已安装包身份，包括没有指令声明的旧版本。</summary>
        internal static IReadOnlyList<string> GetMigrationSourceFiles()
        {
            var sources = new HashSet<string>(GetSourceFiles(), StringComparer.Ordinal);
            string index = Path.Combine(FrameworkRoot, "Nova", MigrationIndexFile);
            var owners = ReadIndexPackages(index);
            sources.Add(index);
            foreach (var package in PackageInfo.GetAllRegisteredPackages())
            {
                if (owners.Property(package.name) != null)
                    sources.Add(Path.Combine(package.resolvedPath, "package.json"));
            }
            return sources.OrderBy(path => path, StringComparer.Ordinal).ToArray();
        }

        /// <summary>安装包声明决定有效行。已安装但未声明该指令的旧包沿用普通表；未安装包的索引只用于判断旧行和改值。</summary>
        private static List<Entry> ReadMigrationCatalog(IReadOnlyList<string> sources)
        {
            var active = ReadCatalogs(sources);
            string index = sources.SingleOrDefault(path => Path.GetFileName(path) == MigrationIndexFile);
            if (index == null) return active;
            var installed = new HashSet<string>(active.Select(e => e.Owner), StringComparer.Ordinal);
            foreach (string file in sources.Where(path => Path.GetFileName(path) == "package.json"))
                installed.Add((string)JObject.Parse(File.ReadAllText(file))["name"]);

            var liveNames = active.ToDictionary(e => e.Name, StringComparer.OrdinalIgnoreCase);
            var indexNames = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
            foreach (var package in ReadIndexPackages(index).Properties())
            {
                foreach (var entry in ReadCommands(index, package.Name, package.Value as JArray, indexNames, false))
                {
                    if (liveNames.TryGetValue(entry.Name, out var live))
                    {
                        if (live.Owner != entry.Owner || live.Name != entry.Name)
                            throw new InvalidDataException($"旧表指令 {entry.Name} 的归属或大小写不一致：索引为 {entry.Owner}/{entry.Name}，安装包为 {live.Owner}/{live.Name}。");
                    }
                    else if (!installed.Contains(entry.Owner)) active.Add(entry);
                }
            }
            return active;
        }

        /// <summary>读取随 Framework 分发的迁移基准；内容缺失或有重复包键时终止预览。</summary>
        private static JObject ReadIndexPackages(string path)
        {
            var json = JObject.Parse(File.ReadAllText(path), new JsonLoadSettings { DuplicatePropertyNameHandling = DuplicatePropertyNameHandling.Error });
            return json["packages"] as JObject ?? throw new InvalidDataException($"旧指令迁移索引缺少 packages：{path}");
        }
    }
}
