/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  NetworkExcelPreFilter.cs
 * author:    taoye
 * created:   2026/4/17
 * descrip:   Network Excel 输入投影：HostKeys 按环境选择，每个正式指令表单独投影
 * input:     HostKeys/Cmds 源工作簿与 ConfigRuntimeSO.DevelopMode
 * output:    Luban 约定的 _temp/{工作簿名}/{基础 Sheet 名}.csv
 * boundary:  只解释 Network 表格结构，不执行 Luban 导出或发布正式产物
 * failure:   HostKeys 命名或 Debug/Release 配对不完整时先终止，不写任何临时输入
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.IO;
using NovaFramework.Runtime;
using IOPath = System.IO.Path;

namespace NovaFramework.Editor
{
    /// <summary>
    /// Network 专用 Excel 预处理器。
    /// HostKeys 必须为同一基础名提供 <c>-Debug</c> 与 <c>-Release</c> 两个 Sheet，
    /// 预处理时按当前 DevelopMode 选择一个并去掉后缀；NetCmds 保留独立单元与页名。
    /// </summary>
    internal static class NetworkExcelPreFilter
    {
        private const string c_SearchPattern = "*.xlsx";
        private const string c_ExcludePrefix = "~$";
        private const string c_ConfigsDirName = "_configs";
        private const string c_TempDirName = "_temp";
        private const string c_DebugSuffix = "-Debug";
        private const string c_ReleaseSuffix = "-Release";

        internal delegate Dictionary<string, List<IReadOnlyList<string>>> WorkbookReader(string filePath);
        internal delegate void WorkbookWriter(
            string outputDirPath,
            Dictionary<string, List<IReadOnlyList<string>>> sheets);

        /// <summary>
        /// 校验目录内全部 HostKeys 工作簿的环境 Sheet，并为当前模式生成 Luban 临时输入。
        /// 所有工作簿都验证通过后才开始写入，避免留下部分结果。
        /// </summary>
        internal static void FilterHostKeys(string sourceDirPath, string tempDirPath, DevelopMode mode)
        {
            FilterHostKeys(sourceDirPath, tempDirPath, mode, EditorUtil.Excel.ReadAllSheets, EditorUtil.Excel.Write);
        }

        internal static void FilterHostKeys(
            string sourceDirPath,
            string tempDirPath,
            DevelopMode mode,
            WorkbookReader reader,
            WorkbookWriter writer)
        {
            List<string> files = GetSourceFiles(sourceDirPath);
            var pending = new List<PendingOutput>(files.Count);
            foreach (string filePath in files)
            {
                Dictionary<string, List<IReadOnlyList<string>>> sheets =
                    ProjectHostKeySheets(filePath, reader(filePath), mode);
                pending.Add(new PendingOutput(GetOutputDir(tempDirPath, filePath), sheets));
            }

            WriteAll(pending, writer);
        }

        /// <summary>
        /// 按单元和页名分别生成 CSV；内置工作簿仅导出活动页。
        /// </summary>
        internal static void FilterNetCmds(NetCmdSettings settings, string tempDirPath, string builtinPath)
        {
            FilterNetCmds(settings, tempDirPath, builtinPath, EditorUtil.Excel.ReadAllSheets, EditorUtil.Excel.Write);
        }

        /// <summary>读取已启用的内置表及普通指令表，在写入各自的 CSV 之前校验运行时键与投影路径。</summary>
        internal static void FilterNetCmds(
            NetCmdSettings settings,
            string tempDirPath,
            string builtinPath,
            WorkbookReader reader,
            WorkbookWriter writer)
        {
            List<string> files = GetSourceFiles(settings.SourceDirPath);
            files.RemoveAll(NetworkBuiltinLocation.IsReserved);
            if (builtinPath != null) files.Insert(0, builtinPath);

            var registeredPaths = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            foreach (var unit in settings.NetCmdUnits)
            {
                if (!NetworkBuiltinLocation.IsReserved(unit.SourcePath))
                    registeredPaths.Add(IOPath.GetFullPath(IOPath.Combine(settings.SourceDirPath, unit.SourcePath.Replace('\\', '/'))));
            }
            var pending = new List<PendingOutput>(files.Count);
            var builtinNames = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
            var outputDirs = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            foreach (string filePath in files)
            {
                var sheets = GetExportableSheets(reader(filePath), allowEmptyCmds: true);
                bool isBuiltin = NetworkBuiltinLocation.IsReserved(filePath);
                if (isBuiltin)
                {
                    if (!sheets.TryGetValue(NetworkBuiltinWorkbook.SheetName, out var activeRows))
                        throw new InvalidDataException($"内置指令表 '{filePath}' 缺少有效的活动页 '{NetworkBuiltinWorkbook.SheetName}'。");
                    sheets = new Dictionary<string, List<IReadOnlyList<string>>> { { NetworkBuiltinWorkbook.SheetName, activeRows } };
                }
                if (builtinPath != null && (isBuiltin || registeredPaths.Contains(IOPath.GetFullPath(filePath))))
                {
                    foreach (var sheet in sheets)
                    {
                        if (!isBuiltin && string.Equals(sheet.Key, NetworkBuiltinWorkbook.SheetName, StringComparison.OrdinalIgnoreCase))
                            throw new InvalidDataException($"'{filePath}' 的工作表 '{sheet.Key}' 占用了内置表的类型名，请重命名项目工作表。");
                        CheckBuiltinNames(filePath, sheet.Key, sheet.Value, builtinNames, isBuiltin);
                    }
                }
                ValidateNetCmdSheets(filePath, sheets);
                if (sheets.Count == 0) continue;

                string outputDir = GetOutputDir(tempDirPath, filePath);
                if (!outputDirs.Add(outputDir))
                    throw new InvalidDataException($"同名指令工作簿会覆盖同一 CSV 目录，请检查：{filePath}");
                pending.Add(new PendingOutput(outputDir, sheets));
            }
            WriteAll(pending, writer);
        }

        /// <summary>先登记内置 Name，阻止项目指令覆盖 SDK 的单名查询；项目表间的复合键查询仍沿用原有语义。</summary>
        private static void CheckBuiltinNames(string filePath, string sheetName, List<IReadOnlyList<string>> rows,
            Dictionary<string, string> builtinNames, bool isBuiltin)
        {
            if (!TryFindColumn(rows, "Name", out int column)) return;
            for (int index = 4; index < rows.Count; index++)
            {
                string name = GetCell(rows[index], column);
                if (string.IsNullOrWhiteSpace(name) || GetCell(rows[index], 0).StartsWith("#", StringComparison.Ordinal)) continue;
                string source = $"{filePath} / {sheetName} 第 {index + 1} 行";
                if (builtinNames.TryGetValue(name, out string first))
                {
                    if (isBuiltin)
                        throw new InvalidDataException($"内置指令名 '{name}' 重复：{first}；{source}。请检查提供该指令的包登记。");
                    throw new InvalidDataException($"指令名 '{name}' 重复。内置表：{first}。普通表：{source}。" +
                        "分批升级后，如果普通表中是同一条旧指令，请先将需保留的字段值（包括留空值）填入内置表对应行并保存关闭，" +
                        "核对按表名或生成类型访问该行的代码，再删除普通表中的旧行并重新导出。" +
                        "如果这是用途不同的项目指令，请修改普通表中的 Name 并更新调用处。");
                }
                if (isBuiltin) builtinNames.Add(name, source);
            }
        }

        internal static void FilterHostKeyFile(
            string excelFilePath,
            string tempDirPath,
            DevelopMode mode,
            WorkbookReader reader,
            WorkbookWriter writer)
        {
            Dictionary<string, List<IReadOnlyList<string>>> sheets =
                ProjectHostKeySheets(excelFilePath, reader(excelFilePath), mode);
            writer(GetOutputDir(tempDirPath, excelFilePath), sheets);
        }

        internal static void FilterNetCmdFile(
            string excelFilePath,
            string tempDirPath,
            WorkbookReader reader,
            WorkbookWriter writer)
        {
            Dictionary<string, List<IReadOnlyList<string>>> sheets = GetExportableSheets(reader(excelFilePath), allowEmptyCmds: true);
            ValidateNetCmdSheets(excelFilePath, sheets);
            if (sheets.Count > 0)
            {
                writer(GetOutputDir(tempDirPath, excelFilePath), sheets);
            }
        }

        /// <summary>验证每张环境页后，仅向导出器提交当前模式的兼容行。</summary>
        private static Dictionary<string, List<IReadOnlyList<string>>> ProjectHostKeySheets(
            string filePath,
            Dictionary<string, List<IReadOnlyList<string>>> allSheets,
            DevelopMode mode)
        {
            Dictionary<string, List<IReadOnlyList<string>>> exportable = GetExportableSheets(allSheets);
            if (exportable.Count == 0)
            {
                throw Error(filePath, "没有可导出的 Sheet；至少需要一组 xxxxx-Debug 与 xxxxx-Release。");
            }

            var pairs = new Dictionary<string, SheetPair>(StringComparer.Ordinal);
            foreach (KeyValuePair<string, List<IReadOnlyList<string>>> pair in exportable)
            {
                var projected = ProjectHostKeyRows(filePath, pair.Key, pair.Value);
                string suffix;
                bool isDebug;
                if (pair.Key.EndsWith(c_DebugSuffix, StringComparison.Ordinal))
                {
                    suffix = c_DebugSuffix;
                    isDebug = true;
                }
                else if (pair.Key.EndsWith(c_ReleaseSuffix, StringComparison.Ordinal))
                {
                    suffix = c_ReleaseSuffix;
                    isDebug = false;
                }
                else
                {
                    throw Error(filePath, $"Sheet '{pair.Key}' 必须以 -Debug 或 -Release 结尾。");
                }

                string baseName = pair.Key.Substring(0, pair.Key.Length - suffix.Length);
                if (string.IsNullOrWhiteSpace(baseName))
                {
                    throw Error(filePath, $"Sheet '{pair.Key}' 的模式后缀前必须包含基础名称。");
                }

                if (!pairs.TryGetValue(baseName, out SheetPair sheetPair))
                {
                    sheetPair = new SheetPair();
                    pairs.Add(baseName, sheetPair);
                }

                if (isDebug)
                {
                    sheetPair.Debug = projected;
                }
                else
                {
                    sheetPair.Release = projected;
                }
            }

            var result = new Dictionary<string, List<IReadOnlyList<string>>>(StringComparer.Ordinal);
            foreach (KeyValuePair<string, SheetPair> pair in pairs)
            {
                if (pair.Value.Debug == null)
                {
                    throw Error(filePath, $"缺少配对 Sheet '{pair.Key}-Debug'。");
                }
                if (pair.Value.Release == null)
                {
                    throw Error(filePath, $"缺少配对 Sheet '{pair.Key}-Release'。");
                }

                result.Add(pair.Key, mode == DevelopMode.Debug ? pair.Value.Debug : pair.Value.Release);
            }

            return result;
        }

        /// <summary>
        /// 校验两种模式下的原始配置。区域列只在源表使用，输出仍遵循旧 Luban 主键和二进制布局。
        /// </summary>
        private static List<IReadOnlyList<string>> ProjectHostKeyRows(
            string filePath, string sheetName, List<IReadOnlyList<string>> rows)
        {
            if (!TryFindColumn(rows, "Value", out int primaryColumn))
                throw SheetError(filePath, sheetName, 1, "缺少必需的 Value 主域名列。");
            if (!TryFindColumn(rows, "Name", out int nameColumn))
                throw SheetError(filePath, sheetName, 1, "缺少必需的 Name 域名标识列。");

            TryFindColumn(rows, "FallbackValue", out int fallbackColumn);
            TryFindColumn(rows, "RegionType", out int regionColumn);
            var routes = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            var projected = new List<IReadOnlyList<string>>(rows.Count);
            for (int index = 0; index < rows.Count; index++)
            {
                IReadOnlyList<string> row = rows[index];
                string name = GetCell(row, nameColumn);
                if (index < 4 || string.IsNullOrWhiteSpace(name) || GetCell(row, 0).StartsWith("#", StringComparison.Ordinal))
                {
                    projected.Add(WithoutRegion(row, regionColumn));
                    continue;
                }

                if (NetworkHostKeyProjection.IsReserved(name))
                    throw SheetError(filePath, sheetName, index, $"域名标识 {name} 包含保留字 @nova:。");
                string primary = GetCell(row, primaryColumn);
                string fallback = GetCell(row, fallbackColumn);
                if (string.IsNullOrWhiteSpace(primary) && string.IsNullOrWhiteSpace(fallback))
                    throw SheetError(filePath, sheetName, index, "主域名和备用域名不能同时为空。");

                Uri primaryUri = ValidateBaseUrl(filePath, sheetName, index, primary, "主域名");
                // 新表用英文逗号，竖线仅兼容旧表。只去除分隔符后的空白，单个 URL 仍按原规则校验。
                string[] backups = string.IsNullOrWhiteSpace(fallback) ? Array.Empty<string>() : fallback.Split(',', '|');
                for (int i = 0; i < backups.Length; i++)
                {
                    if (i > 0) backups[i] = backups[i].TrimStart();
                    Uri uri = ValidateBaseUrl(filePath, sheetName, index, backups[i], "备用域名");
                    if (primaryUri.Scheme != uri.Scheme)
                        throw SheetError(filePath, sheetName, index, "主域名与备用域名必须使用相同协议。");
                }

                // 只有尚未升级、完全没有区域列的旧表才隐式使用通用行。
                string region = regionColumn < 0 ? "Default" : GetCell(row, regionColumn).Trim();
                if (region.Length == 0)
                    throw SheetError(filePath, sheetName, index, "区域类型 RegionType 必填。通用行请填 Default，专用行请填国家码，例如 RU, KZ。");
                bool common = string.Equals(region, "Default", StringComparison.OrdinalIgnoreCase);
                foreach (string token in common ? new[] { string.Empty } : region.Split(',', '，'))
                {
                    string country = NetworkManager.NormalizeCountryCode(token);
                    if (!common && country.Length == 0)
                        throw SheetError(filePath, sheetName, index, $"区域类型“{region}”无效。请单独填写 Default 或两位国家码，多个国家码用英文逗号分隔。");
                    string key = NetworkHostKeyProjection.RouteKey(name, country);
                    if (!routes.Add(key))
                        throw SheetError(filePath, sheetName, index, $"域名 {name} 的区域 {(common ? "通用" : country)} 重复。");

                    var cells = new List<string>(row);
                    while (cells.Count < rows[1].Count) cells.Add(string.Empty);
                    cells[nameColumn] = key;
                    if (fallbackColumn >= 0) cells[fallbackColumn] = backups.Length > 0 ? backups[0] : string.Empty;
                    projected.Add(WithoutRegion(cells, regionColumn));
                    // 旧客户端按原名只会取得主地址与第一备用，额外地址也保持为有效的单个 URL。
                    for (int i = 1; i < backups.Length; i++)
                    {
                        cells[nameColumn] = NetworkHostKeyProjection.BackupKey(key, i + 1);
                        cells[primaryColumn] = backups[i];
                        cells[fallbackColumn] = string.Empty;
                        projected.Add(WithoutRegion(cells, regionColumn));
                    }
                }
            }
            return projected;
        }

        /// <summary>复制单行并去除源表专用列，保留项目其他列的顺序，不改写读取器的原始数据。</summary>
        private static IReadOnlyList<string> WithoutRegion(IReadOnlyList<string> row, int regionColumn)
        {
            var copy = row == null ? new List<string>() : new List<string>(row);
            if (regionColumn >= 0 && regionColumn < copy.Count) copy.RemoveAt(regionColumn);
            return copy;
        }

        /// <summary>
        /// 校验全部 NetCmd Sheet 的 Path；空值允许，非空值必须以斜杠开头。
        /// </summary>
        /// <param name="filePath">工作簿路径。</param>
        /// <param name="sheets">待导出的 Sheet。</param>
        private static void ValidateNetCmdSheets(
            string filePath,
            IReadOnlyDictionary<string, List<IReadOnlyList<string>>> sheets)
        {
            foreach (KeyValuePair<string, List<IReadOnlyList<string>>> pair in sheets)
            {
                ValidateNetCmdSheet(filePath, pair.Key, pair.Value);
            }
        }

        /// <summary>在行合并之前校验原工作表的 Path，以便项目组直接定位出错的源文件和行号。</summary>
        private static void ValidateNetCmdSheet(string filePath, string sheetName, List<IReadOnlyList<string>> rows)
        {
            if (!TryFindColumn(rows, "Path", out int pathColumn)) return;
            TryFindColumn(rows, "Name", out int nameColumn);
            for (int rowIndex = 4; rowIndex < rows.Count; rowIndex++)
            {
                if (nameColumn >= 0 && string.IsNullOrWhiteSpace(GetCell(rows[rowIndex], nameColumn)))
                {
                    continue;
                }

                string value = GetCell(rows[rowIndex], pathColumn);
                if (!string.IsNullOrEmpty(value) && !value.StartsWith("/", StringComparison.Ordinal))
                {
                    throw SheetError(filePath, sheetName, rowIndex, "Path 非空时必须以斜杠开头。");
                }
            }
        }

        /// <summary>
        /// 校验主地址及每个已填写的备用地址，禁止空列表项、尾斜杠和首尾空格。
        /// </summary>
        /// <returns>有效的 HTTP(S) 绝对地址。</returns>
        private static Uri ValidateBaseUrl(
            string filePath,
            string sheetName,
            int rowIndex,
            string value,
            string label)
        {
            if (string.IsNullOrWhiteSpace(value))
            {
                throw SheetError(filePath, sheetName, rowIndex, $"{label}不能为空。");
            }

            if (!string.Equals(value, value.Trim(), StringComparison.Ordinal) ||
                value.EndsWith("/", StringComparison.Ordinal))
            {
                throw SheetError(filePath, sheetName, rowIndex, $"{label}末尾不能包含斜杠或空格。");
            }

            if (!Uri.TryCreate(value, UriKind.Absolute, out Uri uri) ||
                (uri.Scheme != Uri.UriSchemeHttp && uri.Scheme != Uri.UriSchemeHttps) ||
                string.IsNullOrWhiteSpace(uri.Host))
            {
                throw SheetError(filePath, sheetName, rowIndex, $"{label}必须是有效的 HTTP 或 HTTPS 绝对地址。");
            }

            return uri;
        }

        /// <summary>
        /// 在 ##var 行中查找指定列名。
        /// </summary>
        private static bool TryFindColumn(
            IReadOnlyList<IReadOnlyList<string>> rows,
            string columnName,
            out int columnIndex)
        {
            columnIndex = -1;
            if (rows == null || rows.Count < 2 || rows[1] == null)
            {
                return false;
            }

            IReadOnlyList<string> headers = rows[1];
            for (int i = 0; i < headers.Count; i++)
            {
                if (string.Equals(headers[i], columnName, StringComparison.Ordinal))
                {
                    columnIndex = i;
                    return true;
                }
            }

            return false;
        }

        /// <summary>
        /// 安全读取一行中的单元格文本。
        /// </summary>
        private static string GetCell(IReadOnlyList<string> row, int columnIndex)
        {
            return row != null && columnIndex >= 0 && columnIndex < row.Count
                ? row[columnIndex] ?? string.Empty
                : string.Empty;
        }

        /// <summary>
        /// 创建包含 Sheet 与一基 Excel 行号的导出错误。
        /// </summary>
        private static InvalidDataException SheetError(
            string filePath,
            string sheetName,
            int zeroBasedRowIndex,
            string message)
        {
            return Error(filePath, $"Sheet '{sheetName}' 第 {zeroBasedRowIndex + 1} 行：{message}");
        }

        internal static Dictionary<string, List<IReadOnlyList<string>>> GetExportableSheets(
            Dictionary<string, List<IReadOnlyList<string>>> allSheets, bool allowEmptyCmds = false)
        {
            var result = new Dictionary<string, List<IReadOnlyList<string>>>(StringComparer.Ordinal);
            if (allSheets == null)
            {
                return result;
            }

            foreach (KeyValuePair<string, List<IReadOnlyList<string>>> pair in allSheets)
            {
                if (string.IsNullOrWhiteSpace(pair.Key) ||
                    pair.Key.StartsWith("#", StringComparison.Ordinal) ||
                    pair.Value == null || pair.Value.Count < 4 ||
                    (pair.Value.Count == 4 && (!allowEmptyCmds || !TryFindColumn(pair.Value, "Name", out _) ||
                                               GetCell(pair.Value[2], 0) != "##type")))
                {
                    continue;
                }

                result.Add(pair.Key, pair.Value);
            }
            return result;
        }

        /// <summary>枚举参与 Network 投影的工作簿，排除配置和临时目录。</summary>
        internal static List<string> GetSourceFiles(string sourceDirPath)
        {
            if (string.IsNullOrWhiteSpace(sourceDirPath) || !Directory.Exists(sourceDirPath))
            {
                throw new DirectoryNotFoundException($"Network 数据源目录不存在：{sourceDirPath ?? "null"}");
            }

            string[] files = EditorUtil.FileSystem.GetFiles(sourceDirPath, c_SearchPattern, c_ExcludePrefix);
            var result = new List<string>();
            string configsDirPath = IOPath.Combine(sourceDirPath, c_ConfigsDirName);
            string tempDirPath = IOPath.Combine(sourceDirPath, c_TempDirName);
            if (files == null)
            {
                return result;
            }

            foreach (string filePath in files)
            {
                if (!EditorUtil.FileSystem.IsSubPathOf(filePath, configsDirPath) &&
                    !EditorUtil.FileSystem.IsSubPathOf(filePath, tempDirPath))
                {
                    result.Add(filePath);
                }
            }
            return result;
        }

        /// <summary>返回工作簿投影 CSV 的目录。</summary>
        internal static string GetOutputDir(string tempDirPath, string filePath)
        {
            return IOPath.Combine(tempDirPath, IOPath.GetFileNameWithoutExtension(filePath));
        }

        private static void WriteAll(IReadOnlyList<PendingOutput> outputs, WorkbookWriter writer)
        {
            foreach (PendingOutput output in outputs)
            {
                writer(output.DirectoryPath, output.Sheets);
            }
        }

        private static InvalidDataException Error(string filePath, string message)
        {
            return new InvalidDataException($"Network Excel '{filePath}'：{message}");
        }

        private sealed class SheetPair
        {
            internal List<IReadOnlyList<string>> Debug;
            internal List<IReadOnlyList<string>> Release;
        }

        private readonly struct PendingOutput
        {
            internal PendingOutput(string directoryPath, Dictionary<string, List<IReadOnlyList<string>>> sheets)
            {
                DirectoryPath = directoryPath;
                Sheets = sheets;
            }

            internal string DirectoryPath { get; }
            internal Dictionary<string, List<IReadOnlyList<string>>> Sheets { get; }
        }
    }
}
