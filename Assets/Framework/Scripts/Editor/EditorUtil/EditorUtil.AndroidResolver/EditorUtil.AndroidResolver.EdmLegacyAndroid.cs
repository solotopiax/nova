/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  EditorUtil.AndroidResolver.EdmLegacyAndroid.cs
 * author:    taoye
 * created:   2026/12/09
 * descrip:   将旧 Google EDM 直接下载的 Android 库交接给 Gradle 模板
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Threading;
using System.Xml.Linq;
using Newtonsoft.Json;
using UnityEditor;
using UnityEngine;
using Path = System.IO.Path;

namespace NovaFramework.Editor
{
    public static partial class EditorUtil
    {
        public static partial class AndroidResolver
        {
            private const string c_AndroidFolder = "Assets/Plugins/Android";
            private const string c_OldResolverState = "ProjectSettings/AndroidResolverDependencies.xml";
            private const string c_HandoffBackup = "UserSettings/NovaEdmMigration/Android";
            private const string c_HandoffPlan = c_HandoffBackup + "/plan.json";

            private sealed class LegacyAndroidPlan
            {
                public string[] packages;
                public Dictionary<string, string> files = new Dictionary<string, string>(StringComparer.Ordinal);
            }

            /// <summary>原厂状态记录的是路径和标签，不含字节摘要。这里只读核对能从磁盘确认的归属。</summary>
            internal static string InspectLegacyAndroidMigration()
            {
                try
                {
                    if (!File.Exists(c_HandoffPlan)) ReadLegacyAndroidState();
                    return null;
                }
                catch (Exception exception) { return exception.GetBaseException().Message; }
            }

            private static bool IsLooseAndroidArchive(string path) =>
                Path.GetDirectoryName(path)?.Replace('\\', '/') == c_AndroidFolder &&
                (path.EndsWith(".aar", StringComparison.OrdinalIgnoreCase) || path.EndsWith(".jar", StringComparison.OrdinalIgnoreCase));

            private static bool HasEdmLabel(string meta) => File.Exists(meta) && File.ReadLines(meta).Any(line => line.Trim() == "- gpsr");

            private static (string[] packages, string[] archives) ReadLegacyAndroidState()
            {
                XElement state = File.Exists(c_OldResolverState) ? XElement.Load(c_OldResolverState) : null;
                if (state != null && state.Name != "dependencies")
                    throw new InvalidDataException("旧 Android 依赖记录格式无法识别，请保留现有解析器。");
                string[] packages = state?.Element("packages")?.Elements("package").Select(item => item.Value).ToArray() ?? Array.Empty<string>();
                string[] files = state?.Element("files")?.Elements("file").Select(item => item.Value).ToArray() ?? Array.Empty<string>();
                string[] loose = files.Where(IsLooseAndroidArchive).ToArray();
                // 单独核对未被旧状态登记的 gpsr，不会把目录内普通、未标记的自有 AAR 当作下载产物。
                if (Directory.Exists(c_AndroidFolder))
                {
                    foreach (string meta in Directory.GetFiles(c_AndroidFolder, "*.meta"))
                    {
                        string asset = meta.Substring(0, meta.Length - 5).Replace('\\', '/');
                        if (!HasEdmLabel(meta)) continue;
                        if (!IsLooseAndroidArchive(asset) || !loose.Contains(asset, StringComparer.Ordinal))
                            throw new InvalidDataException("存在无法从旧 Android 依赖记录确认的受管库，请保留现场：" + asset);
                    }
                }
                if (files.Any(file => !IsLooseAndroidArchive(file) && !file.StartsWith("Assets/GeneratedLocalRepo/", StringComparison.Ordinal)) ||
                    loose.Length != 0 && (files.Length != loose.Length || packages.Length == 0))
                    throw new InvalidDataException("旧 Android 依赖包含混合、自定义或无法重建的输出，请保留现有解析器。");
                foreach (string asset in loose)
                {
                    RequireNoLinks(asset);
                    RequireNoLinks(asset + ".meta");
                    if (!File.Exists(asset) || !HasEdmLabel(asset + ".meta"))
                        throw new InvalidDataException("旧依赖记录、文件和 EDM 标签不一致：" + asset);
                }
                return (packages, loose);
            }

            /// <summary>安全 update 中先保存可恢复的精确副本，仅对有 Android 依赖且需要转换的工程启用模板。</summary>
            internal static void PrepareLegacyAndroidMigration()
            {
                RequireProjectDirectory();
                RequireNoLinks(c_HandoffPlan);
                if (File.Exists(c_HandoffPlan))
                {
                    EnsureLegacyGradleTemplates();
                    return;
                }
                var old = ReadLegacyAndroidState();
                if (old.archives.Length == 0 && old.packages.Length == 0 &&
                    EditorUserBuildSettings.activeBuildTarget != BuildTarget.Android) return;
                if (old.archives.Length == 0 && MainTemplateIsEnabled()) return;
                Type resolver = FindLoadedType("Google.JarResolver", "GooglePlayServices.PlayServicesResolver");
                if (!AndroidEdmCompatibilityContract.TryVerifyType(resolver, "Google.JarResolver.dll", CancellationToken.None, out string error))
                    throw new InvalidOperationException(error);
                string[] live = ReadLegacyEdmKeys(resolver, "GetPackageSpecs");
                if (live.Length == 0 && old.archives.Length == 0 && old.packages.Length == 0) return;
                if (old.packages.Any(spec => !live.Contains(NormalizeLegacySpec(spec), StringComparer.Ordinal)))
                    throw new InvalidDataException("旧 Android 依赖仍在使用，但当前 SDK 已不能声明相同的 Maven 坐标，请保留原来的 Android 库。");
                if (old.archives.Length > 0)
                {
                    string[] labels = AssetDatabase.FindAssets("l:gpsr").Select(AssetDatabase.GUIDToAssetPath).ToArray();
                    if (!new HashSet<string>(labels, StringComparer.Ordinal).SetEquals(old.archives))
                        throw new InvalidDataException("旧 EDM 标签与记录的直接下载库不一致，无法安全自动转换。");
                }
                RequireExternalMavenArchives(resolver);
                var plan = new LegacyAndroidPlan { packages = live };
                string home = System.Environment.GetEnvironmentVariable("GRADLE_USER_HOME");
                if (string.IsNullOrEmpty(home)) home = Path.Combine(System.Environment.GetFolderPath(System.Environment.SpecialFolder.UserProfile), ".gradle");
                string cache = Path.Combine(home, "caches/modules-2/files-2.1");
                string[] repositories = old.archives.Length == 0 ? Array.Empty<string>() :
                    ReadLegacyEdmKeys(resolver, "GetRepos").Select(ResolveMigrationFileUri).Where(path => path != null).ToArray();
                foreach (string asset in old.archives)
                {
                    if (!HasOriginalMavenArchive(asset, cache, repositories))
                        throw new InvalidDataException("未找到字节相同的 Maven 原件，旧库可能由项目修改，已保留：" + asset);
                    plan.files.Add(asset, LegacyHash(asset));
                    plan.files.Add(asset + ".meta", LegacyHash(asset + ".meta"));
                }
                ValidateTemplateArchiveReferences(old.archives);
                // 先完整复制并验证，再以原子重命名提交计划。此时旧库仍可供原解析器使用。
                Directory.CreateDirectory(c_HandoffBackup);
                foreach (var file in plan.files) SaveLegacyCopy(file.Key, file.Value);
                if (File.Exists(c_OldResolverState)) SaveLegacyCopy(c_OldResolverState, LegacyHash(c_OldResolverState));
                string temporary = c_HandoffPlan + "." + Guid.NewGuid().ToString("N");
                try { File.WriteAllText(temporary, JsonConvert.SerializeObject(plan, Formatting.Indented)); File.Move(temporary, c_HandoffPlan); }
                finally { if (File.Exists(temporary)) File.Delete(temporary); }
                EnsureLegacyGradleTemplates();
            }

            private static string NormalizeLegacySpec(string spec) => spec.EndsWith(":LATEST", StringComparison.Ordinal)
                ? spec.Substring(0, spec.Length - "LATEST".Length) + "+" : spec;

            private static string[] ReadLegacyEdmKeys(Type resolver, string method) =>
                ((IList<KeyValuePair<string, string>>)resolver.GetMethod(method, BindingFlags.Public | BindingFlags.Static)
                    .Invoke(null, new object[] { null })).Select(pair => pair.Key).ToArray();

            private static string ResolveMigrationFileUri(string value)
            {
                if (!Uri.TryCreate(value, UriKind.Absolute, out Uri uri) || !uri.IsFile) return null;
                return value.StartsWith("file:////", StringComparison.OrdinalIgnoreCase) && Path.DirectorySeparatorChar == '/'
                    ? Uri.UnescapeDataString(value.Substring("file:///".Length)) : uri.LocalPath;
            }

            private static string LegacyHash(string path) => GenerateActionCommon.ComputeFileHash(path, CancellationToken.None);

            /// <summary>原厂将 group:artifact:version 重命名为 group.artifact-version.ext；同时核实原制品的实际字节。</summary>
            internal static bool HasOriginalMavenArchive(string asset, string cache, IEnumerable<string> repositories)
            {
                string name = Path.GetFileNameWithoutExtension(asset), extension = Path.GetExtension(asset);
                string expected = LegacyHash(asset);
                for (int dot = name.IndexOf('.'); dot > 0; dot = name.IndexOf('.', dot + 1))
                {
                    string group = name.Substring(0, dot);
                    for (int dash = name.IndexOf('-', dot + 1); dash > dot; dash = name.IndexOf('-', dash + 1))
                    {
                        string artifact = name.Substring(dot + 1, dash - dot - 1), version = name.Substring(dash + 1);
                        if (artifact.Length == 0 || version.Length == 0) continue;
                        string filename = name.Substring(dot + 1) + extension;
                        string cached = Path.Combine(cache, group, artifact, version);
                        if (Directory.Exists(cached) && Directory.EnumerateDirectories(cached)
                            .Any(dir => SameOriginal(Path.Combine(dir, filename), expected))) return true;
                        foreach (string repository in repositories)
                        {
                            string original = Path.Combine(repository, group.Replace('.', Path.DirectorySeparatorChar), artifact, version, filename);
                            if (SameOriginal(original, expected) || extension.Equals(".aar", StringComparison.OrdinalIgnoreCase) &&
                                SameOriginal(Path.ChangeExtension(original, ".srcaar"), expected)) return true;
                        }
                    }
                }
                return false;
            }

            private static bool SameOriginal(string path, string expected) => File.Exists(path) && LegacyHash(path) == expected;

            private static void SaveLegacyCopy(string asset, string hash)
            {
                string destination = Path.Combine(c_HandoffBackup, asset);
                RequireNoLinks(destination);
                Directory.CreateDirectory(Path.GetDirectoryName(destination));
                if (!File.Exists(destination)) CopyLegacyFileAtomically(asset, destination, hash);
                if (!SameOriginal(destination, hash))
                    throw new IOException("旧 Android 库备份与当前字节不一致，已保留现场：" + asset);
            }

            private static void CopyLegacyFileAtomically(string source, string destination, string hash)
            {
                string pending = destination + "." + Guid.NewGuid().ToString("N");
                try
                {
                    File.Copy(source, pending);
                    if (!SameOriginal(pending, hash)) throw new IOException("复制期间文件内容发生变化：" + source);
                    File.Move(pending, destination);
                }
                finally { if (File.Exists(pending)) File.Delete(pending); }
            }

            private static void ValidateTemplateArchiveReferences(string[] archives)
            {
                if (archives.Length == 0 || !Directory.Exists(c_AndroidFolder)) return;
                foreach (string template in Directory.GetFiles(c_AndroidFolder, "*.gradle*"))
                {
                    string text = File.ReadAllText(template);
                    if (archives.Any(asset => text.IndexOf(Path.GetFileNameWithoutExtension(asset), StringComparison.OrdinalIgnoreCase) >= 0))
                        throw new InvalidDataException("自定义 Gradle 模板直接引用旧 Android 库，请保留现有配置：" + template);
                }
            }

            private static bool MainTemplateIsEnabled()
            {
                var settings = AssetDatabase.LoadAllAssetsAtPath("ProjectSettings/ProjectSettings.asset").FirstOrDefault();
                if (settings == null) throw new InvalidDataException("无法读取 Android Player Settings。");
                using (var serialized = new SerializedObject(settings))
                    return serialized.FindProperty("useCustomMainGradleTemplate")?.boolValue == true && File.Exists(c_AndroidFolder + "/mainTemplate.gradle");
            }

            private static void EnsureLegacyGradleTemplates()
            {
                string playback = BuildPipeline.GetPlaybackEngineDirectory(BuildTarget.Android, BuildOptions.None, false);
                if (string.IsNullOrEmpty(playback) || !Directory.Exists(playback))
                    throw new InvalidOperationException("需安装当前 Unity 的 Android Build Support，原 Android 库仍保留。");
                // Unity 6 将 Maven 仓写入 settingsTemplate；不创建 Launcher、Manifest 或其它无关模板。
                var entries = GetTemplateEntries(playback).Where(entry => entry.Name == "mainTemplate.gradle" || entry.Name == "settingsTemplate.gradle").ToArray();
                var asset = AssetDatabase.LoadAllAssetsAtPath("ProjectSettings/ProjectSettings.asset").First();
                using (var settings = new SerializedObject(asset))
                {
                    var flags = entries.Select(entry => settings.FindProperty(entry.Field)).ToArray();
                    if (flags.Any(flag => flag == null || flag.propertyType != SerializedPropertyType.Boolean))
                        throw new InvalidDataException("当前 Unity 的 Android 模板开关无法识别。");
                    bool[] previous = flags.Select(flag => flag.boolValue).ToArray();
                    bool changeFlags = previous.Any(value => !value);
                    if (!changeFlags && entries.All(entry => File.Exists(Path.Combine(c_AndroidFolder, entry.Name)))) return;
                    bool alreadyDirty = EditorUtility.IsDirty(asset);
                    void SaveFlags(bool enable)
                    {
                        if (!changeFlags) return;
                        for (int i = 0; i < flags.Length; i++) flags[i].boolValue = enable || previous[i];
                        settings.ApplyModifiedPropertiesWithoutUndo();
                        // UPM 导入也会标记 Player Settings。已有编辑由 Unity 正常保存，避免本次替用户一并提交。
                        if (!alreadyDirty) AssetDatabase.SaveAssetIfDirty(asset);
                    }
                    bool changed = PrepareTemplateFiles(Path.GetFullPath(c_AndroidFolder), entries, () => SaveFlags(true), () => SaveFlags(false),
                        (source, target) => AssetDatabase.MoveAsset(ToProjectAssetPath(source), ToProjectAssetPath(target)));
                    if (changed || previous.Any(value => !value)) AssetDatabase.Refresh(ImportAssetOptions.ForceSynchronousImport);
                }
            }

            /// <summary>Unity 正式接管后，仅移走已备份且字节仍匹配的旧文件，核对 Gradle 中所有旧依赖。</summary>
            internal static void VerifyLegacyAndroidMigration()
            {
                RequireNoLinks(c_HandoffPlan);
                if (!File.Exists(c_HandoffPlan)) return;
                var plan = JsonConvert.DeserializeObject<LegacyAndroidPlan>(File.ReadAllText(c_HandoffPlan));
                if (plan?.packages == null || plan.files == null || plan.packages.Length == 0)
                    throw new InvalidDataException("旧 Android 库交接记录不完整。");
                foreach (var file in plan.files)
                {
                    string asset = file.Key.EndsWith(".meta", StringComparison.Ordinal) ? file.Key.Substring(0, file.Key.Length - 5) : file.Key;
                    if (!IsLooseAndroidArchive(asset) || !plan.files.ContainsKey(asset) || !plan.files.ContainsKey(asset + ".meta"))
                        throw new InvalidDataException("旧 Android 库交接记录含有异常路径。");
                    RequireNoLinks(file.Key);
                    RequireNoLinks(Path.Combine(c_HandoffBackup, file.Key));
                    if (!SameOriginal(Path.Combine(c_HandoffBackup, file.Key), file.Value) || File.Exists(file.Key) && !SameOriginal(file.Key, file.Value))
                        throw new InvalidDataException("交接期间 Android 库已变化，保留当前文件和备份：" + file.Key);
                }
                Type resolver = FindLoadedType("Google.JarResolver", "GooglePlayServices.PlayServicesResolver");
                if (!AndroidEdmCompatibilityContract.TryGetUnityIdentity(resolver, "Google.JarResolver.dll", CancellationToken.None, out _, out string error))
                    throw new InvalidOperationException(error);
                string[] current = ReadLegacyEdmKeys(resolver, "GetPackageSpecs");
                if (plan.packages.Except(current, StringComparer.Ordinal).Any()) throw new InvalidDataException("切换后 SDK 未提供完整的原 Android 依赖。");
                RequireExternalMavenArchives(resolver);
                bool hasOldFiles = plan.files.Keys.Any(File.Exists);
                if (hasOldFiles || !HasMigratedGradleDependencies(plan.packages))
                {
                    string[] labels = AssetDatabase.FindAssets("l:gpsr").Select(AssetDatabase.GUIDToAssetPath).ToArray();
                    if (labels.Any(asset => !plan.files.ContainsKey(asset)))
                        throw new InvalidDataException("依赖标签在交接时已变化，保留现有文件和备份。");
                    ValidateTemplateArchiveReferences(plan.files.Keys.Where(IsLooseAndroidArchive).ToArray());
                    try
                    {
                        RunLegacyArchiveHandoff(Directory.GetCurrentDirectory(), c_HandoffBackup, plan.files, () =>
                        {
                            if (hasOldFiles) AssetDatabase.Refresh(ImportAssetOptions.ForceSynchronousImport);
                            Resolve();
                            if (!HasMigratedGradleDependencies(plan.packages))
                                throw new InvalidDataException("Unity EDM 未把全部旧依赖写入主 Gradle 模板。");
                        });
                    }
                    catch
                    {
                        if (plan.files.Count != 0) AssetDatabase.Refresh(ImportAssetOptions.ForceSynchronousImport);
                        throw;
                    }
                }
                if (plan.files.Keys.Any(File.Exists) || !HasMigratedGradleDependencies(plan.packages))
                    throw new InvalidDataException("Unity EDM 尚未把全部旧依赖写入主 Gradle 模板，可恢复副本位于 " + c_HandoffBackup + "。");
                // 成功记录与备份一起归档，不再作为活动计划。项目此后重新引入 Google/新 AAR 时总是重新取证。
                Directory.Move(c_HandoffBackup, c_HandoffBackup + "-completed-" + Guid.NewGuid().ToString("N"));
            }

            /// <summary>先复核所有副本；解析/后验失败时恢复文件与 GUID，对同时发生的外部编辑只反馈、不覆盖。</summary>
            internal static void RunLegacyArchiveHandoff(string project, string backup, IDictionary<string, string> files, Action resolveAndVerify)
            {
                foreach (var file in files)
                {
                    string target = Path.Combine(project, file.Key), copy = Path.Combine(backup, file.Key);
                    RequireNoLinks(target);
                    RequireNoLinks(copy);
                    if (!SameOriginal(copy, file.Value) || File.Exists(target) && !SameOriginal(target, file.Value))
                        throw new IOException("Android 库或备份在交接时已变化：" + target);
                }
                try
                {
                    foreach (var file in files)
                    {
                        string target = Path.Combine(project, file.Key);
                        if (!File.Exists(target)) continue;
                        if (!SameOriginal(target, file.Value)) throw new IOException("Android 库在交接时已变化：" + target);
                        File.Delete(target);
                    }
                    resolveAndVerify();
                    if (files.Keys.Any(file => File.Exists(Path.Combine(project, file))))
                        throw new IOException("旧 Android 库仍被导入，交接未完成。");
                }
                catch (Exception failure)
                {
                    var conflicts = new List<string>();
                    foreach (var file in files)
                    {
                        string target = Path.Combine(project, file.Key), copy = Path.Combine(backup, file.Key);
                        try
                        {
                            RequireNoLinks(target);
                            RequireNoLinks(copy);
                            if (File.Exists(target))
                            {
                                if (!SameOriginal(target, file.Value)) conflicts.Add(target);
                            }
                            else CopyLegacyFileAtomically(copy, target, file.Value);
                        }
                        catch (Exception error) { conflicts.Add(target + " (" + error.Message + ")"); }
                    }
                    if (conflicts.Count > 0) throw new IOException("Android 回滚时保留了同时变化的文件：" +
                        string.Join("、", conflicts) + "。原件备份在 " + Path.GetFullPath(backup) + "。", failure);
                    throw;
                }
            }

            private static bool HasMigratedGradleDependencies(IEnumerable<string> packages)
            {
                string path = c_AndroidFolder + "/mainTemplate.gradle";
                if (!File.Exists(path)) return false;
                string[] lines = File.ReadAllLines(path);
                int start = Array.FindIndex(lines, line => line.Trim() == "// Android Resolver Dependencies Start");
                int end = Array.FindIndex(lines, line => line.Trim() == "// Android Resolver Dependencies End");
                if (start < 0 || end <= start) return false;
                var declarations = lines.Skip(start + 1).Take(end - start - 1).Select(line => line.TrimStart()).ToArray();
                var active = declarations.Where(line => line.StartsWith("implementation ", StringComparison.Ordinal) ||
                    line.StartsWith("api ", StringComparison.Ordinal)).ToArray();
                // 同模块声明多个版本时，原厂将较低版本保留为注释，同时保留一个实际生效的版本。
                return packages.All(spec => active.Any(line => line.Contains("'" + spec + "'")) ||
                    spec.LastIndexOf(':') > 0 && declarations.Any(line => line.StartsWith("// implementation '" + spec + "'", StringComparison.Ordinal)) &&
                    active.Any(line => line.Contains("'" + spec.Substring(0, spec.LastIndexOf(':') + 1))));
            }
        }
    }
}
