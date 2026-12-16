/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  PipifySteps.Export.Selection.cs
 * author:    Codex
 * created:   2026/12/16
 * descrip:   复用各模块正式选区和导出器，支持单表及单描述
 ***************************************************************/

using System;
using System.Linq;
using Cysharp.Threading.Tasks;
using NovaFramework.Runtime;
using UnityEngine;
using IOPath = System.IO.Path;

namespace NovaFramework.Editor
{
    internal static partial class PipifySteps
    {
        /// <summary>按组件当前配置中的精确相对路径选取一个 Excel 单元。</summary>
        [Serializable]
        public sealed class UnitParams
        {
            [Tooltip("填写组件中已配置的单个 Excel 相对路径，含扩展名。留空会停止。")]
            public string SourcePath = "";
        }

        /// <summary>按项目与描述的稳定编号定位一条 Luban 导出任务。</summary>
        [Serializable]
        public sealed class DescriptionParams
        {
            [Tooltip("Luban 项目的稳定 ID，不是显示名。")]
            public string ProjectId = "";
            [Tooltip("该项目下的导出描述 ID，只填写描述本身。")]
            public string DescriptionId = "";
        }

        /// <summary>仅导出指定数据表描述的数据，选区无效时停止。</summary>
        [PipifyStep("export.table.description.data", "导出单个数据表描述的数据", "导出资源/指定范围", ParamsType = typeof(DescriptionParams))]
        internal static UniTask RunTableUnitData(PipifyContext ctx, DescriptionParams p) =>
            ExportTableUnit(ctx, p, false);

        /// <summary>仅导出指定数据表描述的类型，选区无效时停止。</summary>
        [PipifyStep("export.table.description.code", "导出单个数据表描述的类型", "导出资源/指定范围", ParamsType = typeof(DescriptionParams))]
        internal static UniTask RunTableUnitCode(PipifyContext ctx, DescriptionParams p) =>
            ExportTableUnit(ctx, p, true);

        /// <summary>仅导出指定UI 表的数据，选区无效时停止。</summary>
        [PipifyStep("export.ui.unit.data", "导出单张 UI 表的数据", "导出资源/指定范围", ParamsType = typeof(UnitParams))]
        internal static UniTask RunUIUnitData(PipifyContext ctx, UnitParams p) =>
            ExportUIUnit(ctx, p, false);

        /// <summary>仅导出指定UI 表的类型，选区无效时停止。</summary>
        [PipifyStep("export.ui.unit.code", "导出单张 UI 表的类型", "导出资源/指定范围", ParamsType = typeof(UnitParams))]
        internal static UniTask RunUIUnitCode(PipifyContext ctx, UnitParams p) =>
            ExportUIUnit(ctx, p, true);

        /// <summary>仅导出指定声音表的数据，选区无效时停止。</summary>
        [PipifyStep("export.sound.unit.data", "导出单张声音表的数据", "导出资源/指定范围", ParamsType = typeof(UnitParams))]
        internal static UniTask RunSoundUnitData(PipifyContext ctx, UnitParams p) =>
            ExportSoundUnit(ctx, p, false);

        /// <summary>仅导出指定声音表的类型，选区无效时停止。</summary>
        [PipifyStep("export.sound.unit.code", "导出单张声音表的类型", "导出资源/指定范围", ParamsType = typeof(UnitParams))]
        internal static UniTask RunSoundUnitCode(PipifyContext ctx, UnitParams p) =>
            ExportSoundUnit(ctx, p, true);

        /// <summary>仅导出指定预设震动表的数据，选区无效时停止。</summary>
        [PipifyStep("export.vibrate.emphasis.unit.data", "导出单张预设震动表的数据", "导出资源/指定范围", ParamsType = typeof(UnitParams))]
        internal static UniTask RunEmphasisUnitData(PipifyContext ctx, UnitParams p) =>
            ExportVibrationUnit(ctx, p, true, false);

        /// <summary>仅导出指定预设震动表的类型，选区无效时停止。</summary>
        [PipifyStep("export.vibrate.emphasis.unit.code", "导出单张预设震动表的类型", "导出资源/指定范围", ParamsType = typeof(UnitParams))]
        internal static UniTask RunEmphasisUnitCode(PipifyContext ctx, UnitParams p) =>
            ExportVibrationUnit(ctx, p, true, true);

        /// <summary>仅导出指定自定义震动表的数据，选区无效时停止。</summary>
        [PipifyStep("export.vibrate.custom.unit.data", "导出单张自定义震动表的数据", "导出资源/指定范围", ParamsType = typeof(UnitParams))]
        internal static UniTask RunCustomUnitData(PipifyContext ctx, UnitParams p) =>
            ExportVibrationUnit(ctx, p, false, false);

        /// <summary>仅导出指定自定义震动表的类型，选区无效时停止。</summary>
        [PipifyStep("export.vibrate.custom.unit.code", "导出单张自定义震动表的类型", "导出资源/指定范围", ParamsType = typeof(UnitParams))]
        internal static UniTask RunCustomUnitCode(PipifyContext ctx, UnitParams p) =>
            ExportVibrationUnit(ctx, p, false, true);

        /// <summary>先拒绝空选区，防止各导出器把缺省值解释为全量。</summary>
        private static string RequireUnit(PipifyContext ctx, UnitParams p)
        {
            ctx.CancellationToken.ThrowIfCancellationRequested();
            if (string.IsNullOrWhiteSpace(p?.SourcePath) || p.SourcePath.Trim() != p.SourcePath ||
                p.SourcePath.Contains('\\') || p.SourcePath.Contains(':') ||
                p.SourcePath.Split('/').Any(part => part == "" || part == "." || part == ".."))
                throw new InvalidOperationException("必须明确填写已配置的 Excel 相对路径。");
            if (!DataModuleExportActionCommon.TryValidateSourcePaths(new[] { p.SourcePath }, out string error))
                throw new InvalidOperationException(error);
            return p.SourcePath;
        }

        /// <summary>只选同一项目下的一条描述，拒绝没有目标的空跑。</summary>
        private static UniTask ExportTableUnit(PipifyContext ctx, DescriptionParams p, bool code)
        {
            ctx.CancellationToken.ThrowIfCancellationRequested();
            if (string.IsNullOrWhiteSpace(p?.ProjectId) || string.IsNullOrWhiteSpace(p.DescriptionId) ||
                p.ProjectId.Contains("/") || p.DescriptionId.Contains("/"))
                throw new InvalidOperationException("需要分别填写 Luban 项目 ID 和描述 ID。");
            string id = p.ProjectId + "/" + p.DescriptionId;
            var request = new TableExportAction.Request { projectId = p.ProjectId, descriptionIds = new[] { id }, scope = code ? "code" : "data" };
            if (!TableSettingsResolver.TryResolve(out var resolved, out string error) ||
                !TableExportAction.TryBuildSelection(resolved.Settings, request, out var selected, out var jobs, out error))
                throw new InvalidOperationException(error);
            if (jobs.Length != 1 || jobs[0].qualifiedDescriptionId != id || !(code ? jobs[0].exportsCode : jobs[0].exportsData))
                throw new InvalidOperationException("导出描述没有唯一匹配的目标，请核对 ID 和导出类型。");
            if (!DataModuleExportActionCommon.TryValidateOutputPaths(new[] { code ? jobs[0].codeOutputPath : jobs[0].dataOutputPath }, out error))
                throw new InvalidOperationException(error);
            bool ok = code ? EditorUtil.Table.Exporter.ExportCode(selected, id) : EditorUtil.Table.Exporter.ExportData(selected, id);
            if (!ok) throw new InvalidOperationException($"Luban 描述 {id} 导出失败。");
            return UniTask.CompletedTask;
        }

        /// <summary>用 UI 正式预演复核生成文件归属和共享类型目录，单文件模式不做全目录清理。</summary>
        private static UniTask ExportUIUnit(PipifyContext ctx, UnitParams p, bool code)
        {
            string path = RequireUnit(ctx, p);
            var request = new UIExportAction.Request { sourcePath = path, scope = code ? "code" : "data" };
            if (!UISettingsResolver.TryResolve(out var resolved, out string error) ||
                !UIExportAction.TryBuildPreview(resolved.Settings, request, out var preview, out error))
                throw new InvalidOperationException(error);
            var settings = preview.Settings;
            string root = settings.SourceDirPath;
            string file = IOPath.Combine(root, path);
            EnsureUIExportSucceeded(code
                ? EditorUtil.UI.Exporter.ExportCodeForFile(settings, root, file, preview.CodeDirectory)
                : EditorUtil.UI.Exporter.ExportDataForFile(settings, root, file), code ? "类型" : "数据");
            return UniTask.CompletedTask;
        }

        /// <summary>在声音组件副本上取唯一源和对应输出路径，不修改原列表。</summary>
        private static UniTask ExportSoundUnit(PipifyContext ctx, UnitParams p, bool code)
        {
            string path = RequireUnit(ctx, p);
            var request = new SoundExportAction.Request { sourcePaths = new[] { path }, scope = code ? "code" : "data" };
            if (!SoundSettingsResolver.TryResolve(out var resolved, out string error) ||
                !SoundExportAction.TryBuildSelection(resolved.Settings, request, out var selected, out _, out error))
                throw new InvalidOperationException(error);
            var unit = selected.SoundUnitsSettings.Single();
            if (!DataModuleExportActionCommon.TryValidateOutputPaths(new[] { code ? unit.ClassesExportPath : unit.DatasExportPath }, out error))
                throw new InvalidOperationException(error);
            var operations = new EditorUtil.Sound.Exporter.ExportOperations();
            EnsureSoundExportSucceeded(code
                ? EditorUtil.Sound.Exporter.ExportCode(selected.SourceDirPath, selected, unit, unit.ClassesExportPath, null, operations)
                : EditorUtil.Sound.Exporter.ExportData(selected.SourceDirPath, selected, unit, operations), code ? "类型" : "数据");
            return UniTask.CompletedTask;
        }

        /// <summary>严格分开预设、自定义两类震动源目录及其单元，失败原样中止。</summary>
        private static UniTask ExportVibrationUnit(PipifyContext ctx, UnitParams p, bool emphasis, bool code)
        {
            string path = RequireUnit(ctx, p);
            var request = new VibrationExportAction.Request
                { area = emphasis ? "emphasis" : "custom", sourcePaths = new[] { path }, scope = code ? "code" : "data" };
            if (!VibrationSettingsResolver.TryResolve(out var resolved, out string error) ||
                !VibrationExportAction.TryBuildSelection(resolved.Settings, request, out var selected, out _, out error))
                throw new InvalidOperationException(error);
            var unit = (emphasis ? selected.EmphasisUnitsSettings : selected.CustomUnitsSettings).Single();
            string file = IOPath.Combine(emphasis ? selected.EmphasisSourceDirPath : selected.CustomSourceDirPath, path);
            string output = code ? unit.ClassesExportPath : unit.DatasExportPath;
            if (!DataModuleExportActionCommon.TryValidateOutputPaths(new[] { output }, out error))
                throw new InvalidOperationException(error);
            var ops = new EditorUtil.Vibrate.ExportOperations();
            bool ok = emphasis
                ? code ? EditorUtil.Vibrate.ExportEmphasisCode(file, output, selected, ops) : EditorUtil.Vibrate.ExportEmphasisData(file, output, selected, ops)
                : code ? EditorUtil.Vibrate.ExportCustomCode(file, output, selected, ops) : EditorUtil.Vibrate.ExportCustomData(file, output, selected, ops);
            EnsureVibrateExportSucceeded(ok, request.area, code ? "类型" : "数据");
            return UniTask.CompletedTask;
        }
    }
}
