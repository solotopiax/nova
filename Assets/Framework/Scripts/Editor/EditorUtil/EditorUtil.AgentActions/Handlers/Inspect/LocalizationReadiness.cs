/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  LocalizationReadiness.cs
 * author:    taoye
 * created:   2026/12/21
 * descrip:   首次运行前按当前场景和目标语言检查本地化数据与读表类型
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Newtonsoft.Json.Linq;
using NovaFramework.Runtime;
using UnityEditor;
using UnityEditor.Compilation;
using UnityEngine.SceneManagement;
using Profiles = NovaFramework.Editor.EditorUtil.Luban.LubanExportProfiles;
using IOPath = System.IO.Path;

namespace NovaFramework.Editor
{
    /// <summary>已保存活动场景的静态检查，不实例化业务类型、不读取存档、不改变编辑器状态。</summary>
    internal sealed class LocalizationReadiness
    {
        public string language;
        public string scenePath;
        public string namespaceValue;
        public string format;
        public readonly List<string> issues = new();
        public readonly List<string> files = new();
        public readonly List<string> types = new();
        public bool ready => issues.Count == 0;

        /// <summary>读取稳定编辑态、活动场景和实际绑定的配置。缺少依据时明确指出未核验项。</summary>
        internal static LocalizationReadiness Inspect(string language)
        {
            var check = new LocalizationReadiness { language = language };
            try
            {
                if (EditorApplication.isCompiling || EditorApplication.isUpdating ||
                    EditorApplication.isPlayingOrWillChangePlaymode || EditorUtility.scriptCompilationFailed)
                    check.issues.Add("请在编辑模式等待编译、重载和导入完成，解决编译错误后重新检查。");
                else if (SceneManager.GetActiveScene().isDirty)
                    check.issues.Add("入口场景有未保存修改，请保存后重新检查。");
                else if (!LocalizationSettingsResolver.TryResolve(out var current, out string error))
                    check.issues.Add(error);
                else if (current.ManagerTypeName != typeof(LocalizationManager).FullName)
                    check.issues.Add("项目使用自定义本地化实现，请按项目实际读表方式核验。");
                else if (!EditorUtil.Config.WorkspaceActive.TryGetPersistedConfigMaster(
                             out ConfigMasterSO master, out _, out _, out error))
                    check.issues.Add(error);
                else if (EditorUtility.IsDirty(master) || master.ExportTarget == null ||
                         !EditorUtility.IsPersistent(master.ExportTarget) || EditorUtility.IsDirty(master.ExportTarget) ||
                         (master.ExportTarget.Namespace ?? string.Empty) != (master.Namespace ?? string.Empty))
                    check.issues.Add("请保存当前配置并重新导出运行时配置，确保 ConfigMaster 与 ConfigRuntime 的命名空间一致。");
                else
                    check.CheckSettings(current, master.ExportTarget.Namespace ?? string.Empty);
            }
            catch (Exception exception) when (!(exception is OperationCanceledException))
            {
                check.issues.Add("未能读取当前本地化设置或产物，请检查活动场景和文件权限（" + exception.GetType().Name + "）。");
            }
            return check;
        }

        /// <summary>支持语言和文本使用同一代码目录，字体只检查已配置的单元。路径来源与正式导出一致。</summary>
        internal void CheckSettings(LocalizationSettingsResolver.Resolved current, string runtimeNamespace)
        {
            scenePath = current.ScenePath;
            namespaceValue = runtimeNamespace;
            LocalizationSettings settings = current.Settings;
            format = settings.DataFormat.ToString();
            if (settings.DataFormat != LubanDataFormat.Json && settings.DataFormat != LubanDataFormat.Binary)
            {
                issues.Add("不支持当前本地化数据格式，请检查 Localization 组件的设置。");
                return;
            }
            bool binary = settings.DataFormat == LubanDataFormat.Binary;
            CheckData("支持语言", current.SupportedLanguagesPath, current.SupportedLanguagesLocation, binary, true);
            if (settings.TextUnitsSettings == null || settings.TextUnitsSettings.Count == 0)
                issues.Add("缺少文本单元设置，请先配置并完整导出本地化文本。");
            else
            {
                string directory = LocalizationExportAction.FirstClassPath(settings.TextUnitsSettings);
                CheckTypes(directory, Profiles.LocalizationSupportedLanguages.ManagerName, binary, "文本");
                CheckTypes(directory, Profiles.LocalizationText.ManagerName, binary, "文本");
                foreach (var unit in settings.TextUnitsSettings)
                    CheckData("文本", unit?.DatasExportPath?.Replace("{0}", language),
                        unit?.AssetLocation?.Replace("{0}", language), binary);
            }
            if (settings.FontUnitsSettings == null || settings.FontUnitsSettings.Count == 0) return;
            CheckTypes(LocalizationExportAction.FirstClassPath(settings.FontUnitsSettings),
                Profiles.LocalizationFont.ManagerName, binary, "字体");
            foreach (var unit in settings.FontUnitsSettings)
                CheckData("字体", unit?.DatasExportPath, unit?.AssetLocation, binary);
        }

        /// <summary>只检查项目内的正式文件、格式和资源地址。JSON 支持列表可直接核对目标语言，不调用项目加载器。</summary>
        private void CheckData(string label, string path, string location, bool binary, bool supported = false)
        {
            if (string.IsNullOrWhiteSpace(location) || location.Contains("{") || location.Contains("}"))
                issues.Add($"{label}资源地址为空或含未解析的占位符，请核对 Localization 组件。");
            if (!GenerateActionCommon.TryResolveProjectPath(path, label, out string full, out string error))
            {
                issues.Add(error);
                return;
            }
            string file = GenerateActionCommon.ToProjectRelative(full);
            if (!file.EndsWith(binary ? ".bytes" : ".json", StringComparison.OrdinalIgnoreCase) ||
                !File.Exists(full) || new FileInfo(full).Length == 0)
            {
                issues.Add($"{label}数据缺失、为空或格式不符，请按 {format} 重新导出 {file}。");
                return;
            }
            files.Add(file);
            if (!supported || binary) return;
            try
            {
                var rows = JObject.Parse(File.ReadAllText(full))["LocalizationSupportedLanguages"] as JArray;
                if (rows == null || !rows.OfType<JObject>().Any(row =>
                        string.Equals((string)row["Name"], language, StringComparison.OrdinalIgnoreCase)))
                    issues.Add($"支持语言列表未找到 {language}，请检查语言列并完整导出本地化文本。");
            }
            catch (Newtonsoft.Json.JsonException)
            {
                issues.Add($"支持语言列表无法解析，请重新导出 {file}。");
            }
        }

        /// <summary>按生成脚本的实际程序集精确查找 Tables。Binary 的 Binding 在同一脚本中，JSON 需要匹配构造参数。</summary>
        private void CheckTypes(string directory, string name, bool binary, string target)
        {
            string fullName = string.IsNullOrEmpty(namespaceValue) ? name : namespaceValue + "." + name;
            string guidance = $"请完整导出本地化{target}，待编译完成后核对命名空间和程序集。";
            if (string.IsNullOrWhiteSpace(directory) ||
                !GenerateActionCommon.TryResolveProjectPath(IOPath.Combine(directory, name + ".cs"), name, out string path, out _) ||
                !File.Exists(path))
            {
                issues.Add($"缺少 {fullName} 生成脚本或代码目录无效。{guidance}");
                return;
            }
            string owner = CompilationPipeline.GetAssemblyNameFromScriptPath(GenerateActionCommon.ToProjectRelative(path));
            if (owner != null && owner.EndsWith(".dll", StringComparison.OrdinalIgnoreCase))
                owner = IOPath.GetFileNameWithoutExtension(owner);
            var matches = AppDomain.CurrentDomain.GetAssemblies().Where(a => a.GetName().Name == owner).ToArray();
            var assembly = matches.Length == 1 ? matches[0] : null;
            Type tables = assembly?.GetType(fullName, false, false);
            if (tables == null || tables.Assembly != assembly || tables.IsAbstract ||
                !typeof(ILubanTables).IsAssignableFrom(tables) ||
                (!binary && tables.GetConstructor(new[] { typeof(Func<string, JArray>) }) == null))
            {
                issues.Add($"未找到有效的 {format} 读表类型 {fullName}。{guidance}");
                return;
            }
            types.Add(owner + " / " + fullName);
            if (!binary) return;
            Type binding = assembly.GetType(fullName + "Binding", false, false);
            if (binding == null || binding.Assembly != assembly || binding.IsAbstract ||
                !typeof(ILubanTableBinding).IsAssignableFrom(binding) || binding.GetConstructor(Type.EmptyTypes) == null)
                issues.Add($"未找到有效的二进制读表类型 {fullName}Binding。{guidance}");
            else
                types.Add(owner + " / " + binding.FullName);
        }
    }
}
