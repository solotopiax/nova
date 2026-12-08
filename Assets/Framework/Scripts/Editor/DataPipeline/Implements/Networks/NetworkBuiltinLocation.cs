/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  NetworkBuiltinLocation.cs
 * author:    taoye
 * created:   2026/12/04
 * descrip:   统一解析内置指令工作簿位置和已有项目的启用条件
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using NovaFramework.Runtime;
using IOPath = System.IO.Path;

namespace NovaFramework.Editor
{
    /// <summary>Inspector、导出器和自动化共用的内置指令表路径约定。</summary>
    internal static class NetworkBuiltinLocation
    {
        internal const string FileName = NetworkBuiltinWorkbook.FileName;

        /// <summary>识别内置工作簿，以便从其实际目录读取并登记独立的运行时单元。</summary>
        internal static bool IsReserved(string path)
        {
            return string.Equals(IOPath.GetFileName(path?.Replace('\\', '/')), FileName,
                StringComparison.OrdinalIgnoreCase);
        }

        /// <summary>返回内置表绝对路径。尚未指定普通表源目录时返回空；显式内置目录只能使用项目资产目录。</summary>
        internal static string GetWorkbookPath(NetCmdSettings settings)
        {
            if (string.IsNullOrWhiteSpace(settings?.SourceDirPath))
            {
                return null;
            }

            bool explicitDirectory = !string.IsNullOrWhiteSpace(settings.BuiltinSourceDirPath);
            string directory = explicitDirectory ? settings.BuiltinSourceDirPath : settings.SourceDirPath;
            string path = IOPath.Combine(directory.Replace('\\', '/'), FileName);
            if (explicitDirectory)
            {
                if (!EditorUtil.FileSystem.TryGetProjectAssetPath(path, out string assetPath) ||
                    Array.Exists(assetPath.Split('/'), part =>
                        string.Equals(part, "_configs", StringComparison.OrdinalIgnoreCase) ||
                        string.Equals(part, "_temp", StringComparison.OrdinalIgnoreCase)))
                {
                    throw new InvalidOperationException("内置指令表目录须位于项目 Assets 内，请选择 _configs 和 _temp 以外的目录。");
                }

                return IOPath.GetFullPath(IOPath.Combine(UnityEngine.Application.dataPath, "..", assetPath));
            }

            return IOPath.GetFullPath(path);
        }

        /// <summary>项目指定内置目录、已有工作簿或已登记内置单元时启用组装。</summary>
        internal static bool IsEnabled(NetCmdSettings settings)
        {
            string path = GetWorkbookPath(settings);
            return path != null && (!string.IsNullOrWhiteSpace(settings.BuiltinSourceDirPath) || File.Exists(path) ||
                settings.NetCmdUnits?.Exists(unit => IsReserved(unit?.SourcePath)) == true);
        }

        /// <summary>在项目设置中登记独立的内置指令表，修正旧文件树从普通单元复制的输出路径和地址。返回配置是否改变。</summary>
        internal static bool EnsureUnit(NetCmdSettings settings)
        {
            if (!IsEnabled(settings)) return false;
            var units = settings.NetCmdUnits ??= new List<NetCmdUnitSetting>();
            var matches = units.Where(unit => IsReserved(unit?.SourcePath)).ToList();
            if (matches.Count > 1)
            {
                throw new InvalidDataException("存在多个内置指令表单元，请检查这些表的配置并保留一个：" +
                    string.Join("、", matches.Select(unit => unit.SourcePath)));
            }
            var builtin = matches.FirstOrDefault();
            var ordinary = units.Where(unit => unit != null && unit != builtin).ToList();
            var reference = ordinary.Find(unit => string.Equals(IOPath.GetFileName(unit.SourcePath),
                "NetworkCmds.xlsx", StringComparison.OrdinalIgnoreCase)) ?? ordinary.FirstOrDefault();
            string stem = IOPath.GetFileNameWithoutExtension(FileName);
            string data = builtin?.DatasExportPath;
            string address = builtin?.AssetLocation;
            if (string.IsNullOrWhiteSpace(data) || ordinary.Exists(unit =>
                    string.Equals(unit.DatasExportPath, data, StringComparison.OrdinalIgnoreCase)))
            {
                string sourceData = reference?.DatasExportPath;
                if (!string.IsNullOrWhiteSpace(sourceData))
                {
                    data = IOPath.Combine(IOPath.GetDirectoryName(sourceData) ?? "",
                        stem + IOPath.GetExtension(sourceData)).Replace('\\', '/');
                }
            }
            if (string.IsNullOrWhiteSpace(address) || ordinary.Exists(unit =>
                    string.Equals(unit.AssetLocation, address, StringComparison.OrdinalIgnoreCase)))
                address = stem;

            string classes = string.IsNullOrWhiteSpace(builtin?.ClassesExportPath)
                ? reference?.ClassesExportPath : builtin.ClassesExportPath;
            if (builtin != null && builtin.SourcePath == FileName && builtin.DatasExportPath == data &&
                builtin.ClassesExportPath == classes && builtin.AssetLocation == address) return false;

            if (builtin == null)
            {
                builtin = new NetCmdUnitSetting();
                units.Add(builtin);
            }
            builtin.SourcePath = FileName;
            builtin.DatasExportPath = data;
            builtin.ClassesExportPath = classes;
            builtin.AssetLocation = address;
            return true;
        }
    }
}
