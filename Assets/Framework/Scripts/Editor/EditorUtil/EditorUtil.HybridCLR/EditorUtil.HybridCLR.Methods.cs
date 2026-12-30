/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  EditorUtil.HybridCLR.Methods.cs
 * author:    taoye
 * created:   2026/5/8
 * descrip:   HybridCLR Pipeline 自动化工具 —— 私有方法
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.IO;
using System.Text.RegularExpressions;
using System.Xml;
using global::HybridCLR.Editor;
using NovaFramework.Runtime;
using UnityEditor;
using Path = System.IO.Path;

namespace NovaFramework.Editor
{
    public static partial class EditorUtil
    {
        public static partial class HybridCLR
        {
            private const string DefaultWebGLTemplate = "APPLICATION:Default";
            private const string ProjectWebGLTemplatePrefix = "PROJECT:";

            /// <summary>
            /// HybridCLR 的 AOT 裁剪构建不消费网页模板。当前 WebGL 配置指向不存在的项目模板时，
            /// 临时使用 Unity 默认模板，避免 script-only BuildPlayer 在生成裁剪 DLL 前被模板校验阻断。
            /// </summary>
            /// <returns>释放时恢复进入前模板的事务范围。</returns>
            internal static IDisposable OverrideMissingWebGLTemplateForAotBuild()
            {
                return new WebGLTemplateOverrideScope();
            }

            /// <summary>
            /// 判断项目 WebGL 模板引用是否存在。
            /// </summary>
            /// <param name="template">PlayerSettings.WebGL.template。</param>
            /// <returns>仅当模板是缺失的 PROJECT 引用时返回 true。</returns>
            private static bool IsMissingProjectWebGLTemplate(string template)
            {
                if (string.IsNullOrWhiteSpace(template) ||
                    !template.StartsWith(ProjectWebGLTemplatePrefix, StringComparison.OrdinalIgnoreCase))
                {
                    return false;
                }

                string templateName = template.Substring(ProjectWebGLTemplatePrefix.Length).Trim();
                if (string.IsNullOrEmpty(templateName))
                {
                    return true;
                }

                string templatePath = Path.GetFullPath(Path.Combine(
                    UnityEngine.Application.dataPath,
                    "WebGLTemplates",
                    templateName));
                return !Directory.Exists(templatePath);
            }

            /// <summary>
            /// 缺失项目模板的临时覆盖范围。
            /// </summary>
            private sealed class WebGLTemplateOverrideScope : IDisposable
            {
                private readonly string m_OriginalTemplate;
                private readonly bool m_Overridden;

                internal WebGLTemplateOverrideScope()
                {
                    m_OriginalTemplate = PlayerSettings.WebGL.template;
                    if (EditorUserBuildSettings.activeBuildTarget != BuildTarget.WebGL ||
                        !IsMissingProjectWebGLTemplate(m_OriginalTemplate))
                    {
                        return;
                    }

                    PlayerSettings.WebGL.template = DefaultWebGLTemplate;
                    m_Overridden = true;
                    Log.Warning(
                        LogTag.Editor,
                        "[HybridCLR] WebGL 项目模板不存在，AOT 裁剪构建期间临时使用 Unity 默认模板：{0}",
                        m_OriginalTemplate);
                }

                public void Dispose()
                {
                    if (m_Overridden)
                    {
                        PlayerSettings.WebGL.template = m_OriginalTemplate;
                    }
                }
            }

            /// <summary>
            /// 校验 MethodBridge.cpp 中记录的开发构建标记与即将执行的 Player 构建一致。
            /// HybridCLR 开启时，二者不一致会使条件编译类型的 ABI 与最终 IL2CPP 不匹配。
            /// </summary>
            /// <param name="developmentBuild">即将传给 BuildPipeline 的 DevelopmentBuild。</param>
            internal static void ValidateMethodBridgeDevelopmentBuild(bool developmentBuild)
            {
                if (!SettingsUtil.Enable)
                {
                    return;
                }

                string methodBridgePath = Path.Combine(SettingsUtil.GeneratedCppDir, "MethodBridge.cpp");
                if (!File.Exists(methodBridgePath))
                {
                    throw new InvalidOperationException(
                        $"[HybridCLR] 未找到 MethodBridge.cpp：{methodBridgePath}。请先执行 HybridCLR Generate All。");
                }

                if (!TryReadMethodBridgeDevelopmentBuild(File.ReadAllText(methodBridgePath), out bool generatedDevelopmentBuild))
                {
                    throw new InvalidOperationException(
                        $"[HybridCLR] MethodBridge.cpp 缺少有效 DEVELOPMENT 标记：{methodBridgePath}。请先执行 HybridCLR Generate All。");
                }

                if (generatedDevelopmentBuild != developmentBuild)
                {
                    throw new InvalidOperationException(
                        $"[HybridCLR] MethodBridge.cpp DEVELOPMENT={generatedDevelopmentBuild} 与即将执行的 DevelopmentBuild={developmentBuild} 不一致。请先执行与目标构建档位一致的 HybridCLR Generate All。");
                }
            }

            /// <summary>
            /// 严格解析 HybridCLR 生成的 MethodBridge.cpp DEVELOPMENT 标记。
            /// </summary>
            /// <param name="source">MethodBridge.cpp 文件内容。</param>
            /// <param name="developmentBuild">解析得到的开发构建值。</param>
            /// <returns>仅当存在规范的 // DEVELOPMENT=0 或 // DEVELOPMENT=1 独立行时返回 true。</returns>
            internal static bool TryReadMethodBridgeDevelopmentBuild(string source, out bool developmentBuild)
            {
                developmentBuild = false;
                if (string.IsNullOrEmpty(source))
                {
                    return false;
                }

                Match match = Regex.Match(source, @"(?m)^// DEVELOPMENT=([01])\r?$");
                if (!match.Success)
                {
                    return false;
                }

                developmentBuild = match.Groups[1].Value == "1";
                return true;
            }

            /// <summary>
            /// 读取当前激活 ConfigMaster；未绑定时抛异常，提示用户先切到目标 sample 或在 ConfigWindow 绑定。
            /// </summary>
            /// <returns>当前激活的 ConfigMasterSO。</returns>
            private static ConfigMasterSO ResolveActiveMasterOrThrow()
            {
                ConfigMasterSO master = Config.WorkspaceActive.Get();
                if (master != null)
                {
                    return master;
                }

                throw new InvalidOperationException("[HybridCLR] 未找到激活 ConfigMasterSO。请先打开目标 Demo 场景，或在 ConfigWindow 绑定 ConfigMaster.asset。");
            }

            /// <summary>
            /// 按当前 ConfigMaster 坐标解析最终生效的 HybridCLR 配置。
            /// </summary>
            /// <param name="master">当前激活的 ConfigMasterSO。</param>
            /// <returns>当前坐标下生效的 HybridCLR 配置。</returns>
            private static Config.DimensionalResolver.HybridCLRResult ResolveHybridCLRForCurrentCoord(ConfigMasterSO master)
            {
                return Config.DimensionalResolver.ResolveHybridCLR(master, master.CurrentPlatform, master.CurrentChannel, master.CurrentDevelopMode);
            }

            /// <summary>
            /// 按 AOT 元数据 DLL 列表补齐当前坐标的 link.xml，仅在写回后刷新资源供后续裁剪使用。
            /// </summary>
            /// <param name="aotEntries">AOT 元数据 DLL 条目列表（主配置视图，使用 AssetLocation 生成 link.xml 保留名）。</param>
            private static void ValidateAndPatchLinkXml(IReadOnlyList<DllMasterAssetEntry> aotEntries)
            {
                string fullPath = Path.GetFullPath(Path.Combine(SettingsUtil.ProjectDir, ResolveLinkXmlPath()));

                XmlDocument doc = new XmlDocument();
                XmlElement linker;
                bool justCreated = false;

                if (!File.Exists(fullPath))
                {
                    // 自动创建空的 link.xml 骨架：<?xml?> + 根节点 <linker>
                    Directory.CreateDirectory(Path.GetDirectoryName(fullPath));
                    doc.AppendChild(doc.CreateXmlDeclaration("1.0", "utf-8", null));
                    linker = doc.CreateElement("linker");
                    doc.AppendChild(linker);
                    justCreated = true;
                    Log.Debug(LogTag.Editor, "[HybridCLR Pipeline][link.xml] 未找到，已自动创建：{0}", fullPath);
                }
                else
                {
                    doc.Load(fullPath);
                    linker = doc.DocumentElement;
                    if (linker == null || linker.Name != "linker")
                    {
                        throw new InvalidOperationException($"link.xml 格式错误：根节点不是 <linker>，路径：{fullPath}");
                    }
                }

                // 收集已有的 fullname 集合
                HashSet<string> existing = new HashSet<string>(StringComparer.Ordinal);
                foreach (XmlNode child in linker.ChildNodes)
                {
                    if (child is XmlElement elem && elem.Name == "assembly")
                    {
                        string fullname = elem.GetAttribute("fullname");
                        if (!string.IsNullOrEmpty(fullname)) existing.Add(fullname);
                    }
                }

                // 缺失项追加。Unity link.xml 规范：fullname 是 assembly 逻辑名，严禁带 .dll 后缀。
                // 面板填写的 AssetLocation 可能已带 .dll（与磁盘文件名一致），写入前统一剥离。
                bool patched = false;
                foreach (DllMasterAssetEntry entry in aotEntries)
                {
                    string fullname = StripDllSuffix(entry.AssetLocation);
                    if (existing.Contains(fullname)) continue;

                    XmlElement newElem = doc.CreateElement("assembly");
                    newElem.SetAttribute("fullname", fullname);
                    newElem.SetAttribute("preserve", "all");
                    linker.AppendChild(newElem);
                    existing.Add(fullname);
                    patched = true;
                    Log.Debug(LogTag.Editor, "[HybridCLR Pipeline][link.xml] 追加保留项：{0}", fullname);
                }

                if (patched || justCreated)
                {
                    XmlWriterSettings writerSettings = new XmlWriterSettings { Indent = true, IndentChars = "  ", OmitXmlDeclaration = false };
                    using (XmlWriter writer = XmlWriter.Create(fullPath, writerSettings))
                    {
                        doc.Save(writer);
                    }

                    AssetDatabase.Refresh();
                    Log.Debug(LogTag.Editor, "[HybridCLR Pipeline][link.xml] 已写回：{0}", fullPath);
                }
                else
                {
                    Log.Debug(LogTag.Editor, "[HybridCLR Pipeline][link.xml] 无需修改，所有 AOT 条目已存在。");
                }
            }

            /// <summary>
            /// 按 AOT 与业务两组独立同步当前 Sample 的 DLL 副本。
            /// 导入目录由 SamplePathRewriter 准备；没有源产物时只说明跳过，不把空目录当作 DLL 就绪。
            /// 配置与复制错误仅记 Warning，不能中断普通 Editor 启动或连带阻止另一组同步。
            /// </summary>
            /// <param name="master">当前激活的 ConfigMasterSO。</param>
            private static void TryAutoSyncSampleDlls(ConfigMasterSO master)
            {
                string masterPath = AssetDatabase.GetAssetPath(master);
                if (string.IsNullOrEmpty(masterPath) || !masterPath.StartsWith("Assets/Samples/", StringComparison.Ordinal))
                {
                    return;
                }

                try
                {
                    var hybrid = ResolveHybridCLRForCurrentCoord(master);
                    TryAutoSyncDllGroup(hybrid.AotMetadataDlls, "AOT 元数据", masterPath);

                    // 业务两份列表仍按同一批校验与复制，保留显式 CopyGameDlls 的跨列表冲突语义。
                    ValidateGameDllLists(hybrid.StartupGameDlls, hybrid.RunningGameDlls);
                    var gameEntries = new List<DllMasterAssetEntry>();
                    gameEntries.AddRange(hybrid.StartupGameDlls);
                    gameEntries.AddRange(hybrid.RunningGameDlls);
                    TryAutoSyncDllGroup(gameEntries, "业务热更新 DLL", masterPath);
                }
                catch (Exception e)
                {
                    Log.Warning(LogTag.Editor, "[HybridCLR AutoSync] Sample 配置错误，自动同步未完成：{0}\n{1}", masterPath, e.Message);
                }
            }

            /// <summary>
            /// 自动同步单组 DLL：源缺失时跳过整组，配置错误与真实复制失败单独告警。
            /// 本方法只用于 Sample 自动处理；正式 CopyAotDlls/CopyGameDlls 继续使用严格整批检查。
            /// </summary>
            /// <param name="entries">当前组完整的源到目标映射。</param>
            /// <param name="tag">用于区分 AOT 与业务组的日志标识。</param>
            /// <param name="masterPath">当前 Sample 的 ConfigMaster 资产路径。</param>
            private static void TryAutoSyncDllGroup(
                IReadOnlyList<DllMasterAssetEntry> entries,
                string tag,
                string masterPath)
            {
                try
                {
                    var missingSources = new List<string>();
                    foreach (DllMasterAssetEntry entry in entries)
                    {
                        if (string.IsNullOrWhiteSpace(entry.SourceLocation) || string.IsNullOrWhiteSpace(entry.TargetLocation))
                        {
                            throw new InvalidOperationException(
                                $"DLL 映射缺少源或目标路径：SourceLocation='{entry.SourceLocation}' TargetLocation='{entry.TargetLocation}'。");
                        }

                        string source = Path.GetFullPath(Path.Combine(SettingsUtil.ProjectDir, ResolvePathPlaceholders(entry.SourceLocation)));
                        // 即便源不存在，也先校验目标路径格式，避免把真实配置错误误报成缺少构建产物。
                        Path.GetFullPath(Path.Combine(SettingsUtil.ProjectDir, ResolvePathPlaceholders(entry.TargetLocation)));
                        if (!File.Exists(source))
                        {
                            missingSources.Add(source);
                        }
                    }

                    if (missingSources.Count > 0)
                    {
                        Log.Debug(LogTag.Editor,
                            "[HybridCLR AutoSync][{0}] 跳过同步：缺少 {1} 个源产物，DLL 尚未就绪；普通 Editor 演示可继续。ConfigMaster={2}\n{3}",
                            tag, missingSources.Count, masterPath, string.Join("\n", missingSources));
                        return;
                    }

                    if (!NeedsCopy(entries))
                    {
                        return;
                    }

                    CopyDllEntries(entries, tag);
                    Log.Debug(LogTag.Editor, "[HybridCLR AutoSync][{0}] 已同步 {1} 个 DLL：{2}", tag, entries.Count, masterPath);
                }
                catch (Exception e)
                {
                    Log.Warning(LogTag.Editor,
                        "[HybridCLR AutoSync][{0}] 配置或复制错误，本组未完成：{1}\n{2}", tag, masterPath, e.Message);
                }
            }

            /// <summary>
            /// 校验并复制启动时与运行时业务 DLL；两份列表共享同一套 Editor 复制流程。
            /// </summary>
            /// <param name="hybrid">当前坐标解析出的 HybridCLR 编辑配置。</param>
            private static void CopyGameDllEntries(Config.DimensionalResolver.HybridCLRResult hybrid)
            {
                ValidateGameDllLists(hybrid.StartupGameDlls, hybrid.RunningGameDlls);

                var entries = new List<DllMasterAssetEntry>(hybrid.StartupGameDlls.Count + hybrid.RunningGameDlls.Count);
                entries.AddRange(hybrid.StartupGameDlls);
                entries.AddRange(hybrid.RunningGameDlls);
                CopyDllEntries(entries, "HybridCLR 热更新 DLL 同步");
            }

            /// <summary>
            /// 校验同一业务 DLL 不会同时进入启动时与运行时列表，避免重复加载或目标文件互相覆盖。
            /// </summary>
            /// <param name="startupEntries">启动时业务 DLL 列表。</param>
            /// <param name="runningEntries">运行时业务 DLL 列表。</param>
            internal static void ValidateGameDllLists(
                IReadOnlyList<DllMasterAssetEntry> startupEntries,
                IReadOnlyList<DllMasterAssetEntry> runningEntries)
            {
                var startupAssetLocations = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
                var startupTargetLocations = new HashSet<string>(StringComparer.OrdinalIgnoreCase);

                CollectDllIdentity(startupEntries, startupAssetLocations, startupTargetLocations);
                if (runningEntries == null)
                {
                    return;
                }

                foreach (DllMasterAssetEntry entry in runningEntries)
                {
                    string assetLocation = NormalizeDllAssetIdentity(entry.AssetLocation);
                    if (!string.IsNullOrEmpty(assetLocation) && startupAssetLocations.Contains(assetLocation))
                    {
                        throw new InvalidOperationException(
                            $"[HybridCLR] DLL '{entry.AssetLocation}' 同时配置在 StartupGameDlls 与 RunningGameDlls 中，请仅保留一处。");
                    }

                    string targetLocation = NormalizeDllTargetIdentity(entry.TargetLocation);
                    if (!string.IsNullOrEmpty(targetLocation) && startupTargetLocations.Contains(targetLocation))
                    {
                        throw new InvalidOperationException(
                            $"[HybridCLR] 目标文件 '{entry.TargetLocation}' 同时被 StartupGameDlls 与 RunningGameDlls 使用，请仅保留一处。");
                    }
                }
            }

            /// <summary>
            /// 收集 DLL 的运行时地址与目标文件路径，供跨列表重复检查使用。
            /// </summary>
            /// <param name="entries">待收集的 DLL 条目。</param>
            /// <param name="assetLocations">运行时地址集合。</param>
            /// <param name="targetLocations">目标文件路径集合。</param>
            private static void CollectDllIdentity(
                IReadOnlyList<DllMasterAssetEntry> entries,
                ISet<string> assetLocations,
                ISet<string> targetLocations)
            {
                if (entries == null)
                {
                    return;
                }

                foreach (DllMasterAssetEntry entry in entries)
                {
                    string assetLocation = NormalizeDllAssetIdentity(entry.AssetLocation);
                    if (!string.IsNullOrEmpty(assetLocation))
                    {
                        assetLocations.Add(assetLocation);
                    }

                    string targetLocation = NormalizeDllTargetIdentity(entry.TargetLocation);
                    if (!string.IsNullOrEmpty(targetLocation))
                    {
                        targetLocations.Add(targetLocation);
                    }
                }
            }

            /// <summary>
            /// 将 DLL Asset 地址归一化为程序集身份，统一处理空白与可选的 .dll 后缀。
            /// </summary>
            /// <param name="value">DLL Asset 地址。</param>
            /// <returns>归一化后的标识；空值返回空字符串。</returns>
            private static string NormalizeDllAssetIdentity(string value)
            {
                return string.IsNullOrWhiteSpace(value) ? string.Empty : StripDllSuffix(value.Trim());
            }

            /// <summary>
            /// 将目标位置解析占位符并转换为绝对规范路径，避免等价路径绕过跨列表覆盖检查。
            /// </summary>
            /// <param name="value">项目根相对目标文件路径。</param>
            /// <returns>规范绝对路径；空值返回空字符串。</returns>
            private static string NormalizeDllTargetIdentity(string value)
            {
                if (string.IsNullOrWhiteSpace(value))
                {
                    return string.Empty;
                }

                string resolved = ResolvePathPlaceholders(value.Trim());
                return Path.GetFullPath(Path.Combine(SettingsUtil.ProjectDir, resolved)).Replace('\\', '/');
            }

            /// <summary>
            /// 通用 DLL 条目拷贝逻辑。
            /// 源路径 = SettingsUtil.ProjectDir + 解析占位符(entry.SourceLocation)（项目根相对的具体文件路径，含文件名与扩展名；支持 {ActiveBuildTarget} 占位符）。
            /// 目标路径 = SettingsUtil.ProjectDir + 解析占位符(entry.TargetLocation)（项目根相对的具体文件路径，含文件名与扩展名，如 .dll.bytes）。
            /// 源/目标字段为空字符串时，视为配置缺失，收集到 missing 列表后统一抛 FileNotFoundException。
            /// </summary>
            /// <param name="entries">DLL 主配置条目列表（含源/目标路径）。</param>
            /// <param name="tag">日志标识（如"AOT 元数据"）。</param>
            private static void CopyDllEntries(IReadOnlyList<DllMasterAssetEntry> entries, string tag)
            {
                string projectRoot = SettingsUtil.ProjectDir;
                List<string> missing = new List<string>();

                foreach (DllMasterAssetEntry entry in entries)
                {
                    if (string.IsNullOrEmpty(entry.SourceLocation) || string.IsNullOrEmpty(entry.TargetLocation))
                    {
                        missing.Add($"[配置缺失] SourceLocation='{entry.SourceLocation}' TargetLocation='{entry.TargetLocation}'");
                        continue;
                    }
                    string srcFile = Path.GetFullPath(Path.Combine(projectRoot, ResolvePathPlaceholders(entry.SourceLocation)));
                    if (!File.Exists(srcFile)) missing.Add(srcFile);
                }

                if (missing.Count > 0)
                {
                    string list = string.Join("\n  ", missing);
                    throw new FileNotFoundException(
                        $"[HybridCLR Pipeline][{tag}] 以下已配置的源产物不存在或路径配置缺失。" +
                        "Config 中的 DLL 列表只声明复制与加载映射，不会生成源产物；" +
                        $"请先执行当前 ActiveBuildTarget 对应的 HybridCLR 生成或编译步骤：\n  {list}");
                }

                foreach (DllMasterAssetEntry entry in entries)
                {
                    string srcFile = Path.GetFullPath(Path.Combine(projectRoot, ResolvePathPlaceholders(entry.SourceLocation)));
                    string dstFile = Path.GetFullPath(Path.Combine(projectRoot, ResolvePathPlaceholders(entry.TargetLocation)));
                    string dstDir = Path.GetDirectoryName(dstFile);
                    Directory.CreateDirectory(dstDir);
                    File.Copy(srcFile, dstFile, overwrite: true);
                    Log.Debug(LogTag.Editor, "[HybridCLR Pipeline][{0}] 已拷贝：{1} → {2}", tag, srcFile, dstFile);

                    // 逐文件同步重导：路径分隔符统一成 /，仅 Assets/ 下的目标路径触发 ImportAsset
                    string assetRelative = ResolvePathPlaceholders(entry.TargetLocation).Replace('\\', '/');
                    if (assetRelative.StartsWith("Assets/", System.StringComparison.Ordinal))
                    {
                        AssetDatabase.ImportAsset(assetRelative, ImportAssetOptions.ForceSynchronousImport);
                        Log.Debug(LogTag.Editor, "[HybridCLR Pipeline][{0}] 已同步重导：{1}", tag, assetRelative);
                    }
                }
            }

            /// <summary>
            /// 判断给定 DLL 条目集合是否存在缺失或过期目标文件。
            /// 任一条目源/目标路径缺失、源文件不存在、目标文件不存在或源时间晚于目标时间，都视为需要重拷贝。
            /// </summary>
            /// <param name="entries">待检查的 DLL 条目集合。</param>
            /// <returns>存在任一待同步条目时返回 true。</returns>
            private static bool NeedsCopy(IReadOnlyList<DllMasterAssetEntry> entries)
            {
                if (entries == null || entries.Count == 0)
                {
                    return false;
                }

                string projectRoot = SettingsUtil.ProjectDir;
                foreach (DllMasterAssetEntry entry in entries)
                {
                    if (string.IsNullOrEmpty(entry.SourceLocation) || string.IsNullOrEmpty(entry.TargetLocation))
                    {
                        return true;
                    }

                    string srcFile = Path.GetFullPath(Path.Combine(projectRoot, ResolvePathPlaceholders(entry.SourceLocation)));
                    string dstFile = Path.GetFullPath(Path.Combine(projectRoot, ResolvePathPlaceholders(entry.TargetLocation)));

                    if (!File.Exists(srcFile) || !File.Exists(dstFile))
                    {
                        return true;
                    }

                    if (File.GetLastWriteTimeUtc(srcFile) > File.GetLastWriteTimeUtc(dstFile))
                    {
                        return true;
                    }
                }

                return false;
            }

            /// <summary>
            /// 解析路径占位符。
            /// 当前支持的占位符：
            /// {ActiveBuildTarget} → EditorUserBuildSettings.activeBuildTarget 的字符串名称（如 Android、iOS、StandaloneOSX）。
            /// 输入为 null/空时原样返回。
            /// </summary>
            /// <param name="raw">原始相对路径（可能含占位符）。</param>
            /// <returns>占位符替换后的相对路径。</returns>
            internal static string ResolvePathPlaceholders(string raw)
            {
                if (string.IsNullOrEmpty(raw))
                {
                    return raw;
                }

                string activeBuildTarget = EditorUserBuildSettings.activeBuildTarget.ToString();
                return raw.Replace("{ActiveBuildTarget}", activeBuildTarget);
            }

            /// <summary>
            /// 剥离 AssetLocation 末尾的 ".dll" 后缀（大小写不敏感）。
            /// Unity link.xml 规范要求 fullname 是 assembly 逻辑名，不能带文件扩展名。
            /// </summary>
            /// <param name="assetLocation">原始 AssetLocation。</param>
            /// <returns>去除 .dll 后缀后的逻辑名。</returns>
            private static string StripDllSuffix(string assetLocation)
            {
                if (string.IsNullOrEmpty(assetLocation)) return assetLocation;
                if (assetLocation.EndsWith(".dll", StringComparison.OrdinalIgnoreCase))
                {
                    return assetLocation.Substring(0, assetLocation.Length - ".dll".Length);
                }
                return assetLocation;
            }

            /// <summary>
            /// 解析 link.xml 目标路径：优先读取 ConfigMasterSO.LinkXmlTargetPath，
            /// 字段为空或找不到 ConfigMasterSO 时回退默认值 "Assets/link.xml"。
            /// </summary>
            /// <returns>项目根相对的 link.xml 文件路径。</returns>
            private static string ResolveLinkXmlPath()
            {
                ConfigMasterSO master = Config.WorkspaceActive.Get();
                if (master != null)
                {
                    var hybrid = ResolveHybridCLRForCurrentCoord(master);
                    if (!string.IsNullOrEmpty(hybrid.LinkXmlTargetPath))
                    {
                        return hybrid.LinkXmlTargetPath;
                    }
                }
                return "Assets/link.xml";
            }

        }
    }
}
