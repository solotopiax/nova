/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  EditorUtil.AndroidResolver.EdmOwnership.cs
 * author:    taoye
 * created:   2026/12/09
 * descrip:   随 Framework 依赖收敛工程的 Android / iOS 解析器
 ***************************************************************/

using System;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using System.Text.RegularExpressions;
using System.Xml.Linq;
using Newtonsoft.Json.Linq;
using UnityEditor;
using UnityEditor.PackageManager;
using UnityEditor.PackageManager.Requests;
using UnityEngine;
using PackageInfo = UnityEditor.PackageManager.PackageInfo;
using Path = System.IO.Path;

namespace NovaFramework.Editor
{
    public static partial class EditorUtil
    {
        public static partial class AndroidResolver
        {
            private const string c_GoogleEdm = "com.google.external-dependency-manager";
            private const string c_UnityEdm = AndroidEdmCompatibilityContract.UnityPackageName;
            private const string c_VendorSelection = "Unity_Prompt_EDM_Selection";
            private const BindingFlags c_Static = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static;
            private const string c_EdmManifest = "Packages/manifest.json";
            private const string c_LegacyPreferences = "ProjectSettings/GvhProjectSettings.xml";
            private const string c_VendorState = "ProjectSettings/ExternalDependencyManagerSettings.json";
            private static readonly string[] s_UnityResolutionFields = { "enableAutoResolution", "autoResolveOnBuild", "promptBeforeAutoResolution" };
            private static readonly string[] s_EdmDlls = { "Google.JarResolver.dll", "Google.VersionHandler.dll", "Google.VersionHandlerImpl.dll", "Google.IOSResolver.dll", "Google.PackageManagerResolver.dll" };
            private static string EdmKey => "Nova.Framework.EdmOwnership." + Application.dataPath;
            private static string EdmGoogleDirectory => Path.Combine(Path.GetDirectoryName(Application.dataPath), "Packages", c_GoogleEdm);
            private static string Target => AndroidEdmCompatibilityContract.UnityPackageVersion;
            private static bool s_VendorDeferred;
            private static bool s_InitializingNewProject;
            private static ListRequest s_PackageList;
            private static long s_Started;
            private static double s_NextCheck;

            [Serializable]
            private sealed class Ownership
            {
                public string target;
                public bool preparedLegacy;
                public bool[] preferences;
                public bool overrideSubmitted;
            }

            /// <summary>工程首次加载及包图变化时接续；导入子进程不操作 UPM 或工程设置。</summary>
            [InitializeOnLoadMethod]
            private static void StartEdmOwnership()
            {
                if (AssetDatabase.IsAssetImportWorkerProcess()) return;
                Events.registeredPackages -= OnEdmPackagesRegistered;
                Events.registeredPackages += OnEdmPackagesRegistered;
                ArmEdmOwnership();
            }

            private static void OnEdmPackagesRegistered(PackageRegistrationEventArgs _) => ArmEdmOwnership();

            /// <summary>在厂商首次 delayCall/afterAssemblyReload 前加载设置、暂缓有冲突的选择流程。</summary>
            private static void ArmEdmOwnership()
            {
                if (string.IsNullOrEmpty(Target)) return;
                s_Started = DateTime.UtcNow.Ticks;
                s_NextCheck = 0;
                try
                {
                    var packages = PackageInfo.GetAllRegisteredPackages();
                    var google = Array.Find(packages, p => p.name == c_GoogleEdm);
                    bool legacy = google != null && !HasOfficialEdmPlaceholder(google);
                    bool hasLegacySettings = File.Exists(c_LegacyPreferences);
                    if (google == null && !hasLegacySettings && !File.Exists(c_VendorState) &&
                        !File.Exists("ProjectSettings/ExternalDependencyManagerResolverSettings.asset") &&
                        !HasLocalEdmPackageDirectory() && !HasCustomEdmAssemblies())
                        SetFirstInstallDefaults();
                    if (hasLegacySettings || google != null) GetUnityEdmSettings();
                    if (legacy || (google == null && !File.Exists(c_VendorState) && HasCustomEdmAssemblies()) || HasUnexpectedEdmDirectory(google) ||
                        SessionState.GetBool(c_VendorSelection, false) || (google != null && !VendorChoseUnity()))
                        DeferEdmChoice(packages);
                    EditorApplication.update -= ReconcileEdmOwnership;
                    EditorApplication.update += ReconcileEdmOwnership;
                }
                catch (Exception exception) { StopEdmOwnership(exception.GetBaseException().Message); }
            }

            /// <summary>仅在无历史选择时参与厂商首次读取，保留厂商对新项目 AndroidManifest 的独立判定。</summary>
            private static void SetFirstInstallDefaults()
            {
                if (s_InitializingNewProject) return;
                var settings = GetUnityEdmSettings();
                var read = VendorType("EDMSetting")?.GetEvent("OnRead", c_Static);
                if (settings == null || read == null) return;
                s_InitializingNewProject = true;
                Action apply = null;
                apply = () =>
                {
                    read.GetRemoveMethod(true).Invoke(null, new object[] { apply });
                    using var serialized = new SerializedObject(settings);
                    serialized.FindProperty("android.enableAutoResolution.value").boolValue = true;
                    serialized.FindProperty("android.autoResolveOnBuild.value").boolValue = true;
                    serialized.FindProperty("android.promptBeforeAutoResolution.value").boolValue = false;
                    serialized.ApplyModifiedPropertiesWithoutUndo();
                    settings.GetType().GetMethod("Save", BindingFlags.Instance | BindingFlags.NonPublic,
                        null, Type.EmptyTypes, null).Invoke(settings, null);
                };
                read.GetAddMethod(true).Invoke(null, new object[] { apply });
            }

            private static bool HasCustomEdmAssemblies() => PluginImporter.GetAllImporters().Any(importer =>
                importer.assetPath.StartsWith("Assets/", StringComparison.Ordinal) && s_EdmDlls.Contains(Path.GetFileName(importer.assetPath), StringComparer.OrdinalIgnoreCase));

            private static bool HasUnexpectedEdmDirectory(PackageInfo google) =>
                Directory.EnumerateFileSystemEntries(Path.GetDirectoryName(EdmGoogleDirectory))
                    .Any(path => string.Equals(Path.GetFileName(path), c_GoogleEdm + "_backup_edm", StringComparison.OrdinalIgnoreCase)) ||
                HasLocalEdmPackageDirectory() && !HasOfficialEdmPlaceholder(google) &&
                    !(google?.source == PackageSource.Registry && IsValidEdmPlaceholderOnDisk());

            private static bool IsValidEdmPlaceholderOnDisk() =>
                IsOfficialEdmPlaceholderDirectory(EdmGoogleDirectory, "2.1.1") ||
                IsOfficialEdmPlaceholderDirectory(EdmGoogleDirectory, Target);

            private static bool VendorChoseUnity()
            {
                if (!File.Exists(c_VendorState)) return false;
                var state = JObject.Parse(File.ReadAllText(c_VendorState));
                return (bool?)state["edmEnabled"] == true && (bool?)state["selectionPresented"] == true;
            }

            private static Type VendorType(string name)
            {
                const string assembly = "Unity.ExternalDependencyManager.Editor";
                string asmdef = UnityEditor.Compilation.CompilationPipeline.GetAssemblyDefinitionFilePathFromAssemblyName(assembly);
                if (asmdef != "Packages/" + c_UnityEdm + "/Editor/" + assembly + ".asmdef" ||
                    !IsOfficialEdm(PackageInfo.FindForAssetPath(asmdef), "https://packages.unity.com")) return null;
                return Type.GetType(name + ", " + assembly, false);
            }

            private static void DeferEdmChoice(PackageInfo[] packages)
            {
                var installed = Array.Find(packages, p => p.name == c_UnityEdm);
                if (installed == null || !IsOfficialEdm(installed, "https://packages.unity.com")) return;
                Type manager = VendorType("EDMManager");
                if (manager == null) return; // 程序集正在由 UPM 注册，重载后再接管。
                var defer = manager.GetMethod("ResetCallbacks", c_Static) ?? throw new MissingMethodException("该版本 Unity EDM 未提供可安全暂缓的首次选择流程。");
                defer.Invoke(null, null);
                s_VendorDeferred = true;
                SessionState.EraseBool(c_VendorSelection);
                var choice = VendorType("EDMSelectionUIWindow");
                if (choice != null)
                    foreach (var window in Resources.FindObjectsOfTypeAll(choice).OfType<EditorWindow>()) window.Close();
            }

            /// <summary>只允许标准 registry 数字版本；file、Git 及自定义包保留。</summary>
            internal static bool IsNumericOrAbsent(JToken value) => value == null || value.Type == JTokenType.String &&
                Regex.IsMatch((string)value, @"^[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.\-]+)?(?:\+[0-9A-Za-z.\-]+)?$");

            private static string ValidateSources(JObject manifest, PackageInfo google, PackageInfo unity)
            {
                if (!CanUseUnityEdmRegistry(manifest) || unity != null && !IsOfficialEdm(unity, "https://packages.unity.com"))
                    return "Unity EDM 使用工程自定义来源，保留该包和项目配置。";
                if (!IsNumericOrAbsent(manifest["dependencies"]?[c_GoogleEdm]) || HasCustomEdmAssemblies() || HasUnexpectedEdmDirectory(google))
                    return "发现自定义 EDM 插件、嵌入包或旧备份，已保留项目文件。";
                if (google != null && !HasOfficialEdmPlaceholder(google) && !IsOfficialEdm(google, "https://package.openupm.com"))
                    return "Google EDM 来自自定义来源，已保留项目文件。";
                return null;
            }

            private static void ReconcileEdmOwnership()
            {
                if (EditorApplication.isCompiling || EditorApplication.isUpdating || EditorApplication.isPlayingOrWillChangePlaymode ||
                    BuildPipeline.isBuildingPlayer || EditorApplication.timeSinceStartup < s_NextCheck) return;
                s_NextCheck = EditorApplication.timeSinceStartup + 0.5;
                try
                {
                    if (DateTime.UtcNow.Ticks - s_Started > TimeSpan.FromMinutes(3).Ticks)
                        throw new TimeoutException("包注册、解析器或原来的项目偏好未能收敛，请检查 Package Manager 和 Console。");
                    if (s_PackageList != null)
                    {
                        if (!s_PackageList.IsCompleted) return;
                        if (s_PackageList.Status == StatusCode.Failure) throw new InvalidOperationException(s_PackageList.Error.message);
                        s_PackageList = null;
                    }
                    var packages = PackageInfo.GetAllRegisteredPackages();
                    var google = Array.Find(packages, p => p.name == c_GoogleEdm);
                    var unity = Array.Find(packages, p => p.name == c_UnityEdm);
                    string original = File.ReadAllText(c_EdmManifest);
                    var manifest = JObject.Parse(original);
                    string error = ValidateSources(manifest, google, unity);
                    if (error != null) throw new InvalidOperationException(error);
                    bool registryGoogle = IsOfficialEdm(google, "https://package.openupm.com");
                    var state = LoadEdmOwnership();
                    bool alreadyUsingUnity = File.Exists(c_VendorState) && (bool?)JObject.Parse(File.ReadAllText(c_VendorState))["edmEnabled"] == true;
                    if (registryGoogle && !alreadyUsingUnity && !state.preparedLegacy)
                    {
                        if (!EditorPrefs.GetBool("GooglePlayServices.UseProjectSettings", true) || !EditorPrefs.GetBool("UseProjectSettings", true) ||
                            !EditorPrefs.GetBool("Google.IOSResolver.UseProjectSettings", true) || !EditorPrefs.GetBool("Google.VersionHandler.UseProjectSettings", true))
                            throw new InvalidOperationException("旧 EDM 正使用本机共享配置，无法确认工程自身的设置，已保留现场。");
                        error = InspectLegacyAndroidMigration();
                        if (!string.IsNullOrEmpty(error)) throw new InvalidOperationException(error);
                        state.preferences = ReadLegacyEdmPreferences();
                        PrepareLegacyAndroidMigration();
                        state.preparedLegacy = true;
                        SaveEdmOwnership(state);
                    }
                    var deps = (JObject)manifest["dependencies"];
                    string graph = CompetingEdmDependencies(packages, original);
                    bool keepOverride = !string.IsNullOrEmpty(graph) && (GraphNeedsDirectOverride(Target) ||
                        EditorPrefs.GetString(EdmKey + ".override", "") == graph);
                    bool removedGoogle = deps.Property(c_GoogleEdm) != null && (registryGoogle || HasOfficialEdmPlaceholder(google));
                    bool removedUnity = ShouldReleaseEdmPin((string)deps[c_UnityEdm], Target, keepOverride);
                    if (removedGoogle || removedUnity)
                    {
                        if (removedGoogle) deps.Remove(c_GoogleEdm);
                        if (removedUnity) deps.Remove(c_UnityEdm);
                        CaptureUnityPreferences(state);
                        SaveEdmOwnership(state);
                        UpdateEdmPins(original, manifest);
                        return;
                    }
                    if (unity?.version != Target)
                    {
                        if (state.overrideSubmitted) return;
                        if (unity == null) { s_PackageList = Client.List(true, true); return; }
                        if (string.IsNullOrEmpty(graph))
                            throw new InvalidOperationException("UPM 实际选择了 Unity EDM " + unity.version + "，与 Framework 声明的 " + Target + " 不一致。");
                        CaptureUnityPreferences(state);
                        deps[c_UnityEdm] = Target;
                        EditorPrefs.SetString(EdmKey + ".override", graph);
                        state.overrideSubmitted = true;
                        SaveEdmOwnership(state);
                        UpdateEdmPins(original, manifest);
                        return;
                    }
                    if (s_VendorDeferred)
                    {
                        ResumeEdmChoice(google != null);
                        return;
                    }
                    if (!FrameworkEdmOwnershipReady()) return;
                    if (state.preferences != null && !state.preferences.SequenceEqual(ReadUnityEdmPreferences() ?? Array.Empty<bool>())) return;
                    if (state.preparedLegacy) VerifyLegacyAndroidMigration();
                    EditorApplication.update -= ReconcileEdmOwnership;
                    EditorPrefs.DeleteKey(EdmKey + ".pending");
                    EditorPrefs.DeleteKey(EdmKey + ".error");
                    AgentSkills.QueueLegacyNovaSparkHandoff();
                }
                catch (Exception exception) { StopEdmOwnership(exception.GetBaseException().Message); }
            }

            private static Ownership LoadEdmOwnership()
            {
                var json = EditorPrefs.GetString(EdmKey + ".pending", "");
                var state = string.IsNullOrEmpty(json) ? null : JsonUtility.FromJson<Ownership>(json);
                return state?.target == Target ? state : new Ownership { target = Target };
            }

            private static void SaveEdmOwnership(Ownership state) =>
                EditorPrefs.SetString(EdmKey + ".pending", JsonUtility.ToJson(state));

            private static void CaptureUnityPreferences(Ownership state)
            {
                if (state.preferences == null) state.preferences = ReadUnityEdmPreferences();
            }

            internal static bool ShouldReleaseEdmPin(string declaration, string requiredVersion, bool needsOverride) =>
                declaration != null && IsNumericOrAbsent(declaration) && (!needsOverride || declaration != requiredVersion);

            /// <summary>从当前锁图识别比 Framework 更近或同深度更高的声明，干净检出也可保留必要的精确覆盖。</summary>
            private static bool GraphNeedsDirectOverride(string target)
            {
                const string path = "Packages/packages-lock.json";
                return File.Exists(path) && GraphNeedsDirectOverride(JObject.Parse(File.ReadAllText(path)), target);
            }

            internal static bool GraphNeedsDirectOverride(JObject projectLock, string target)
            {
                if (!(projectLock["dependencies"] is JObject packages) ||
                    !(packages["com.solotopia.nova.framework"]?["depth"] is JValue depth)) return false;
                int frameworkDepth = (int)depth;
                return packages.Properties().Any(p => p.Value["dependencies"]?[c_UnityEdm] is JValue requested &&
                    (string)requested != target && p.Value["depth"] is JValue d &&
                    ((int)d < frameworkDepth || (int)d == frameworkDepth && PlugPals.CompareSemVer((string)requested, target) > 0));
            }

            private static bool[] ReadLegacyEdmPreferences()
            {
                var values = File.Exists(c_LegacyPreferences) ? XDocument.Load(c_LegacyPreferences).Root : null;
                return new[] { "AutoResolverEnabled", "AutoResolveOnBuild", "PromptBeforeAutoResolution" }.Select(key =>
                {
                    string value = (string)values?.Elements("projectSetting").SingleOrDefault(element => (string)element.Attribute("name") == "GooglePlayServices." + key)?.Attribute("value");
                    return value == null || bool.Parse(value);
                }).ToArray();
            }

            /// <summary>仅记忆实际竞争的包图，下一次 Framework 声明或竞争关系改变时重新释放覆盖。</summary>
            private static string CompetingEdmDependencies(PackageInfo[] packages, string manifest)
            {
                string[] conflicts = packages.Where(p => p.dependencies != null && p.dependencies.Any(d => d.name == c_UnityEdm && d.version != Target))
                    .Select(p => p.packageId + ":" + p.dependencies.First(d => d.name == c_UnityEdm).version).OrderBy(s => s, StringComparer.Ordinal).ToArray();
                if (conflicts.Length == 0) return null;
                var direct = (JObject)JObject.Parse(manifest)["dependencies"];
                direct.Remove(c_GoogleEdm);
                direct.Remove(c_UnityEdm);
                return GenerateActionCommon.ComputeTextHash(Target + "|" + direct + "|" + string.Join("|", conflicts));
            }

            /// <summary>只替换已核对的直接 EDM 声明，用完整的原始内容防止覆盖同时发生的 manifest 改动。</summary>
            private static void UpdateEdmPins(string original, JObject manifest)
            {
                string path = Path.GetFullPath(c_EdmManifest);
                string temp = path + "." + Guid.NewGuid().ToString("N") + ".tmp";
                try
                {
                    string updated = FormatEdmManifest(manifest, original.Contains("\r\n"));
                    File.WriteAllText(temp, updated, new UTF8Encoding(false));
                    if (File.ReadAllText(path) != original) throw new IOException("项目包清单同时发生修改，将在下一次包注册时重新读取。");
                    File.Replace(temp, path, null);
                }
                finally { if (File.Exists(temp)) File.Delete(temp); }
                Client.Resolve();
                s_PackageList = Client.List(true, true);
            }

            /// <summary>把 JSON 序列化结果的换行统一为 LF，再按原文件风格输出，避免 Windows 上二次替换成 CRCRLF。</summary>
            internal static string FormatEdmManifest(JObject manifest, bool crlf)
            {
                string updated = manifest.ToString(Newtonsoft.Json.Formatting.Indented)
                    .Replace("\r\n", "\n")
                    .Replace("\r", "\n")
                    .TrimEnd('\n');
                return updated + (crlf ? "\r\n" : "\n");
            }

            /// <summary>由厂商自身维护项目选择、切换 DLL、生成旧包名占位；没有额外 Nova 弹窗。</summary>
            private static void ResumeEdmChoice(bool hasGoogle)
            {
                Type manager = VendorType("EDMManager") ?? throw new InvalidOperationException("尚未加载 Framework 声明的官方 Unity EDM。");
                var init = manager.GetMethod("Init", c_Static) ?? throw new MissingMethodException("已选定的 Unity EDM 缺少已核对的初始化入口。");
                GetUnityEdmSettings();
                if (hasGoogle)
                {
                    var state = VendorType("EDMInstancesHandling")?.GetProperty("Settings", c_Static)?.GetValue(null)
                        ?? throw new MissingMemberException("Unity EDM 解析器选择设置无法读取。");
                    state.GetType().GetProperty("SelectionPresented").SetValue(state, true);
                    state.GetType().GetProperty("EdmEnabled").SetValue(state, true);
                }
                SessionState.EraseBool(c_VendorSelection);
                s_VendorDeferred = false;
                init.Invoke(null, null);
            }

            /// <summary>供安装引导核对当前真实注册、唯一活动 DLL 及旧 SDK 占位，不触发任何包操作。</summary>
            internal static bool FrameworkEdmOwnershipReady()
            {
                if (string.IsNullOrEmpty(Target)) return false;
                var packages = PackageInfo.GetAllRegisteredPackages();
                var unity = Array.Find(packages, p => p.name == c_UnityEdm);
                var google = Array.Find(packages, p => p.name == c_GoogleEdm);
                var resolver = Type.GetType("GooglePlayServices.PlayServicesResolver, Google.JarResolver", false);
                return IsOfficialEdm(unity, "https://packages.unity.com") && unity.version == Target && IsUnityEdmLoaded(unity, resolver) &&
                    (google == null ? !HasLocalEdmPackageDirectory() : HasOfficialEdmPlaceholder(google));
            }

            /// <summary>受控解析、Pipify 和移动构建在写入前共同核对迁移及本版已审的四个真实 DLL。</summary>
            internal static bool TryGetFrameworkEdmReadiness(out string reason)
            {
                reason = EditorPrefs.GetString(EdmKey + ".error", "");
                if (reason.Length != 0) return false;
                if (s_VendorDeferred || EditorPrefs.HasKey(EdmKey + ".pending") || !FrameworkEdmOwnershipReady())
                {
                    reason = "Framework 正在核对并统一工程的 Unity EDM，请等待包注册与脚本重载完成。";
                    return false;
                }
                return TryVerifyUnityEdmAssemblies(out reason);
            }

            private static void StopEdmOwnership(string reason)
            {
                EditorApplication.update -= ReconcileEdmOwnership;
                s_PackageList = null;
                string error = Target + "：" + reason;
                if (EditorPrefs.GetString(EdmKey + ".error", "") == error) return;
                EditorPrefs.SetString(EdmKey + ".error", error);
                Debug.LogError("[Nova] Android 依赖管理器尚未按 Framework 配置完成。 " + error);
            }

            /// <summary>只识别当前正式 registry 包及其无错误注册结果。</summary>
            private static bool IsOfficialEdm(PackageInfo package, string registry)
                => package != null && package.source == PackageSource.Registry && (package.errors == null || package.errors.Length == 0)
                    && string.Equals(package.registry?.url?.TrimEnd('/'), registry, StringComparison.OrdinalIgnoreCase);

            /// <summary>只枚举工程 Packages 目录实际内容，避免 Unity 将不存在的本地包路径映射至注册表缓存。</summary>
            internal static bool HasLocalEdmPackageDirectory() =>
                Directory.EnumerateFileSystemEntries(Path.GetDirectoryName(EdmGoogleDirectory)).Any(path =>
                    string.Equals(Path.GetFileName(path), c_GoogleEdm, StringComparison.OrdinalIgnoreCase) ||
                    string.Equals(Path.GetFileName(path), c_GoogleEdm + "_backup_edm", StringComparison.OrdinalIgnoreCase));

            /// <summary>在 UPM 发起请求前排除自定义包引用、未完成注册的旧声明和接管 Unity 包名的其他 registry。</summary>
            internal static bool CanUseUnityEdmRegistry(JObject manifest)
            {
                if (!(manifest?["dependencies"] is JObject dependencies)) return false;
                if (!IsNumericOrAbsent(dependencies[c_UnityEdm])) return false;
                const string official = "https://packages.unity.com";
                string selected = (string)manifest["registry"] ?? official;
                int longest = -1;
                foreach (JToken registry in (JArray)manifest["scopedRegistries"] ?? new JArray())
                {
                    if (!(registry["scopes"] is JArray scopes)) return false;
                    foreach (string scope in scopes.Values<string>())
                    {
                        if (string.IsNullOrEmpty(scope) || scope.Length < longest ||
                            scope != c_UnityEdm && !c_UnityEdm.StartsWith(scope + ".", StringComparison.Ordinal)) continue;
                        string url = ((string)registry["url"])?.TrimEnd('/');
                        if (scope.Length == longest && !string.Equals(selected, url, StringComparison.OrdinalIgnoreCase)) return false;
                        selected = url;
                        longest = scope.Length;
                    }
                }
                return string.Equals(selected?.TrimEnd('/'), official, StringComparison.OrdinalIgnoreCase);
            }

            /// <summary>核验唯一 JarResolver 的实际路径，区分 Unity 原版和同名 Google 实现。</summary>
            private static bool IsUnityEdmLoaded(PackageInfo unity, Type resolver)
                => !string.IsNullOrEmpty(unity?.resolvedPath) && AndroidEdmCompatibilityContract.GetLoadedUnityPackage(resolver, "Google.JarResolver.dll")?.resolvedPath == unity.resolvedPath
                    && AppDomain.CurrentDomain.GetAssemblies().Count(assembly => assembly.GetName().Name == "Google.JarResolver") == 1;

            /// <summary>厂商占位包应由 UPM 注册在标准 embedded 路径，包含标志文件且不含解析器 DLL。</summary>
            private static bool HasOfficialEdmPlaceholder(PackageInfo google)
                => google != null && google.source == PackageSource.Embedded && Path.GetFullPath(google.resolvedPath) == EdmGoogleDirectory
                    && IsOfficialEdmPlaceholderDirectory(EdmGoogleDirectory, google.version);

            /// <summary>以当前 Unity 官方包的空包模板为准，兼容此前升级保留下来的历史空包。</summary>
            internal static bool IsOfficialEdmPlaceholderDirectory(string directory, string version)
            {
                if (string.IsNullOrEmpty(version) || !Directory.Exists(directory) ||
                    (File.GetAttributes(directory) & FileAttributes.ReparsePoint) != 0) return false;
                string expected = version switch {
                    "2.1.1" => "e2788f295a580be3e7d47fec80e33b67453dc40c0999121d9649e153ee6d1da1",
                    "2.2.0" => "e28c9eb3b0e198517227eee88d4485cdfe7140e0b34e1315d87b25b3c8738689",
                    _ => null
                };
                string manifest = Path.Combine(directory, "package.json");
                string marker = Path.Combine(directory, ".edm_dummy");
                if (!File.Exists(manifest) || !File.Exists(marker) || new FileInfo(marker).Length != 0) return false;
                var installed = PackageInfo.FindForAssetPath("Packages/" + c_UnityEdm + "/package.json");
                if (IsOfficialEdm(installed, "https://packages.unity.com") && installed.version == version)
                {
                    string source = Path.Combine(installed.resolvedPath, "Resources~", c_GoogleEdm);
                    string template = Path.Combine(source, "package.json");
                    string sourceMarker = Path.Combine(source, ".edm_dummy");
                    if (File.Exists(template) && File.Exists(sourceMarker) && new FileInfo(sourceMarker).Length == 0)
                        expected = GenerateActionCommon.ComputeTextHash(File.ReadAllText(template).Replace("\r\n", "\n"));
                }
                if (expected == null) return false;
                string[] permitted = { ".edm_dummy", ".edm_dummy.meta", "README.txt", "README.txt.meta", "package.json", "package.json.meta", ".DS_Store" };
                return Directory.EnumerateFileSystemEntries(directory).All(path => permitted.Contains(Path.GetFileName(path)) &&
                        (File.GetAttributes(path) & (FileAttributes.ReparsePoint | FileAttributes.Directory)) == 0)
                    && GenerateActionCommon.ComputeTextHash(File.ReadAllText(manifest).Replace("\r\n", "\n")) == expected;
            }

            /// <summary>加载正式包中的设置单例，使其各项设置订阅厂商的首次旧配置读取事件。</summary>
            private static UnityEngine.Object GetUnityEdmSettings()
            {
                Type type = VendorType("EDMResolverSettings");
                Type singleton = type?.BaseType;
                if (singleton?.IsGenericType != true || singleton.GetGenericTypeDefinition() != typeof(ScriptableSingleton<>) ||
                    singleton.GetGenericArguments()[0] != type) return null;
                return singleton.GetProperty("instance", BindingFlags.Public | BindingFlags.Static)
                    ?.GetValue(null) as UnityEngine.Object;
            }

            /// <summary>核验 Unity EDM 使用并实际保存到工程的三项偏好。</summary>
            private static bool[] ReadUnityEdmPreferences()
            {
                const string settingsPath = "ProjectSettings/ExternalDependencyManagerResolverSettings.asset";
                if (!File.Exists(settingsPath)) return null;
                var settings = GetUnityEdmSettings();
                if (settings == null) return null;
                using var serialized = new SerializedObject(settings);
                bool[] active = s_UnityResolutionFields.Select(name => {
                    var field = serialized.FindProperty("android." + name + ".value");
                    if (field == null || field.propertyType != SerializedPropertyType.Boolean)
                        throw new InvalidDataException("Unity EDM 缺少设置项 " + name);
                    return field.boolValue;
                }).ToArray();
                return HasSavedEdmPreferences(File.ReadAllText(settingsPath), active) ? active : null;
            }

            /// <summary>核对厂商使用 Save(true) 保存的 Android 三个布尔值，排除内存已改、磁盘未保存的中间态。</summary>
            internal static bool HasSavedEdmPreferences(string text, bool[] active)
            {
                if (active == null || active.Length != s_UnityResolutionFields.Length) return false;
                for (int i = 0; i < active.Length; i++)
                {
                    MatchCollection entries = Regex.Matches(text, "(?m)^    " + s_UnityResolutionFields[i] + @":\r?\n      value: ([01])\r?$");
                    if (entries.Count != 1 || (entries[0].Groups[1].Value == "1") != active[i]) return false;
                }
                return true;
            }

        }
    }
}
