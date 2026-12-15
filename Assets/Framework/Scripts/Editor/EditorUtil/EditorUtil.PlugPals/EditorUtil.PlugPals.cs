/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  EditorUtil.PlugPals.cs
 * author:    taoye
 * created:   2026/4/21
 * descrip:   PlugPals 工具 —— 公有接口
 ***************************************************************/

using System;
using System.Collections.Generic;
using File = System.IO.File;
using IOPath = System.IO.Path;
using System.Linq;
using System.Net.Http;
using System.Threading;
using System.Threading.Tasks;
using Newtonsoft.Json.Linq;
using NovaFramework.Runtime;
using UnityEditor;
using UnityEditor.PackageManager.UI;
using UnityEngine;

namespace NovaFramework.Editor
{
    public static partial class EditorUtil
    {
        /// <summary>
        /// PlugPals 私有 Verdaccio 仓库 UPM 包管理工具。
        /// 提供远程包列表拉取、本地版本读取、manifest 读写以及包安装/卸载流程。
        /// </summary>
        public static partial class PlugPals
        {
            /// <summary>
            /// 异步从 Verdaccio 仓库拉取远程包信息列表。
            /// 包清单共用同仓库在途请求及条件缓存，取消仅结束当前调用的等待。
            /// </summary>
            /// <param name="registryUrl">Verdaccio 仓库根地址。</param>
            /// <param name="apiPath">包列表 API 路径（如 /-/verdaccio/data/packages）。</param>
            /// <param name="token">取消令牌。</param>
            /// <returns>远程包信息数组，解析失败返回 null。</returns>
            public static async Task<VerdaccioPackageInfo[]> FetchRemotePackagesAsync(string registryUrl, string apiPath, CancellationToken token)
            {
                return await FetchRemotePackagesAsync(registryUrl, apiPath, token, false);
            }

            /// <summary>
            /// 拉取包列表，并按需补充各版本的发布时间。关闭补充时只查询包清单。
            /// 时间查询失败只影响时间展示，不阻断包列表及既有安装判断。
            /// </summary>
            /// <param name="registryUrl">Verdaccio 仓库根地址。</param>
            /// <param name="apiPath">包列表 API 路径。</param>
            /// <param name="token">取消令牌。</param>
            /// <param name="includeReleaseTimes">是否并发补充详情需要的各版本发布时间。</param>
            /// <returns>远程包信息数组，时间缺失的版本保持未知。</returns>
            public static async Task<VerdaccioPackageInfo[]> FetchRemotePackagesAsync(string registryUrl, string apiPath, CancellationToken token, bool includeReleaseTimes)
            {
                string json;
                if (apiPath == c_RegistryApiPath)
                    json = await FetchRegistryCatalogAsync(registryUrl, token);
                else
                {
                    using var request = new HttpRequestMessage(HttpMethod.Get, registryUrl + apiPath);
                    using HttpResponseMessage response = await s_HttpClient.SendAsync(request, token);
                    response.EnsureSuccessStatusCode();
                    token.ThrowIfCancellationRequested();
                    json = await response.Content.ReadAsStringAsync();
                }
                token.ThrowIfCancellationRequested();

                VerdaccioPackageInfo[] packages = Util.Json.Deserialize<VerdaccioPackageInfo[]>(json);
                if (includeReleaseTimes && packages != null)
                {
                    using var concurrency = new SemaphoreSlim(4);
                    await Task.WhenAll(packages.Where(package => package != null && !string.IsNullOrEmpty(package.Name))
                        .Select(package => FetchPackageReleaseTimesAsync(package, registryUrl, concurrency, token)));
                }
                return packages;
            }

            /// <summary>
            /// 将发布时间转换为编辑器本地时区，采用精确到秒的 24 小时制。
            /// </summary>
            /// <param name="releaseTime">带时区的 ISO 8601 时间；无效或缺失时显示未知。</param>
            /// <returns>yyyy/MM/dd HH:mm:ss 格式的发布时间，缺失时返回未知。</returns>
            public static string FormatReleaseTime(string releaseTime)
            {
                string normalized = NormalizeReleaseTime(releaseTime);
                return normalized == null ? "未知" : DateTimeOffset.Parse(normalized,
                    System.Globalization.CultureInfo.InvariantCulture).ToLocalTime()
                    .ToString("yyyy/MM/dd HH:mm:ss", System.Globalization.CultureInfo.InvariantCulture);
            }

            /// <summary>
            /// 从 Unity 当前已注册包及其 resolvedPath/package.json 读取实际安装版本。
            /// lock 文件只描述期望解析图，不能作为安装成功证据。
            /// </summary>
            /// <returns>包名到实际版本号的字典；Unity 注册状态不可用时返回 null。</returns>
            public static Dictionary<string, string> ReadInstalledVersions()
            {
                try
                {
                    UnityEditor.PackageManager.PackageInfo[] packages = UnityEditor.PackageManager.PackageInfo.GetAllRegisteredPackages();
                    if (packages == null)
                    {
                        return null;
                    }

                    var versions = new Dictionary<string, string>(packages.Length, StringComparer.Ordinal);
                    for (int i = 0; i < packages.Length; i++)
                    {
                        UnityEditor.PackageManager.PackageInfo package = packages[i];
                        if (package == null || (package.errors != null && package.errors.Length > 0) ||
                            !TryReadResolvedPackageVersion(package.name, package.resolvedPath, out string version))
                        {
                            continue;
                        }

                        versions[package.name] = version;
                    }

                    AddManifestLocalPackageVersions(versions);

                    return versions;
                }
                catch (Exception e)
                {
                    Log.Warning(LogTag.Editor, "PlugPals.ReadInstalledVersions 读取 Unity 已注册包失败: {0}", e.Message);
                    return null;
                }
            }

            /// <summary>
            /// 从 packages-lock.json 读取期望解析版本；该结果只用于识别解析图与实际注册状态不一致。
            /// </summary>
            /// <param name="lockData">同次读取的来源与依赖信息，供展示链核对内嵌等非仓库来源。</param>
            /// <returns>包名到锁定版本的字典；目录引用无法读取时保留原引用用于报错，锁文件读取失败返回 null。</returns>
            private static Dictionary<string, string> ReadLockedVersions(out PackagesLockData lockData)
            {
                lockData = null;
                string lockPath = Util.SysIO.Path.Combine(Application.dataPath, "../", "Packages/packages-lock.json");
                string fullLockPath = Util.SysIO.Path.GetFullPath(lockPath);

                if (!Util.SysIO.File.Exists(fullLockPath))
                {
                    return null;
                }

                try
                {
                    string json = Util.SysIO.File.ReadAllTextSync(fullLockPath);
                    lockData = Util.Json.Deserialize<PackagesLockData>(json);
                }
                catch (Exception e)
                {
                    Log.Warning(LogTag.Editor, "PlugPals.ReadLockedVersions 读取 packages-lock.json 失败: {0}", e.Message);
                    return null;
                }

                if (lockData?.dependencies == null)
                {
                    return null;
                }

                var versions = new Dictionary<string, string>(lockData.dependencies.Count);
                foreach (var kvp in lockData.dependencies)
                {
                    string packageName = kvp.Key;
                    PackagesLockEntry entry = kvp.Value;
                    if (entry == null || string.IsNullOrEmpty(entry.version))
                    {
                        continue;
                    }

                    string version = ResolveEntryVersion(packageName, entry);
                    versions[packageName] = string.IsNullOrEmpty(version) ? entry.version : version;
                }

                return versions;
            }

            /// <summary>
            /// 根据远程包信息和本地已安装版本构建显示条目列表。
            /// </summary>
            /// <param name="remotePackages">Verdaccio 返回的远程包信息数组。</param>
            /// <param name="registryUrl">Verdaccio 仓库地址，用于判断非仓库引用。</param>
            /// <returns>按显示名称排序的包条目列表。</returns>
            public static List<PackageDisplayEntry> BuildDisplayEntries(VerdaccioPackageInfo[] remotePackages, string registryUrl)
            {
                Dictionary<string, string> installedVersions = ReadInstalledVersions();
                Dictionary<string, string> lockedVersions = ReadLockedVersions(out PackagesLockData lockData);
                ManifestData manifest = ReadManifest(Util.SysIO.Path.GetFullPath(Util.SysIO.Path.Combine(Application.dataPath, "../", c_ManifestRelativePath)));
                if (installedVersions == null || lockedVersions == null || manifest == null)
                {
                    throw new InvalidOperationException("无法核验 Unity 已注册包、packages-lock.json 与 manifest.json 的一致性，请等待 Package Manager 就绪后刷新。");
                }

                var entries = new List<PackageDisplayEntry>(remotePackages.Length);
                for (int i = 0; i < remotePackages.Length; i++)
                {
                    VerdaccioPackageInfo remote = remotePackages[i];
                    if (string.IsNullOrEmpty(remote.Name) || string.IsNullOrEmpty(remote.Version))
                    {
                        continue;
                    }

                    string localVersion = null;
                    installedVersions.TryGetValue(remote.Name, out localVersion);
                    string lockedVersion = null;
                    lockedVersions.TryGetValue(remote.Name, out lockedVersion);
                    bool isDirectDependency = manifest.dependencies?.ContainsKey(remote.Name) == true;
                    lockData.dependencies.TryGetValue(remote.Name, out PackagesLockEntry lockEntry);
                    bool isNonRegistry = IsNonRegistryReference(remote.Name, manifest, lockEntry);
                    PackageStatus status = ResolvePackageStatus(localVersion, lockedVersion, isDirectDependency, remote.Version, isNonRegistry);
                    if (localVersion != null && !NovaDependenciesReady(lockEntry, installedVersions))
                        status = PackageStatus.ResolutionFailed;

                    entries.Add(new PackageDisplayEntry
                    {
                        Name = remote.Name,
                        DisplayName = string.IsNullOrEmpty(remote.DisplayName) ? remote.Name : remote.DisplayName,
                        Description = remote.Description,
                        LocalVersion = localVersion,
                        LockedVersion = lockedVersion,
                        IsDirectDependency = isDirectDependency,
                        IsNonRegistry = isNonRegistry,
                        LatestVersion = remote.Version,
                        LatestReleaseTime = GetVersionReleaseTime(remote, remote.Version),
                        Status = status,
                        Category = CategorizePackage(remote.Name),
                        CoreVersion = remote.CoreVersion,
                        Dependencies = remote.Dependencies,
                        Nova = remote.Nova
                    });
                }

                entries.Sort((a, b) => string.Compare(a.DisplayName, b.DisplayName, StringComparison.OrdinalIgnoreCase));
                return entries;
            }

            /// <summary>
            /// 联合实际注册版本、锁定版本与 direct 声明判断展示状态。
            /// 任何声明或锁定状态与实际注册状态不一致的包都必须显式标为解析失败。
            /// </summary>
            /// <param name="localVersion">Unity 已注册且 resolvedPath 可用的实际版本。</param>
            /// <param name="lockedVersion">packages-lock.json 中的期望版本。</param>
            /// <param name="isDirectDependency">是否由 manifest.json 直接声明。</param>
            /// <param name="remoteVersion">仓库最新版本。</param>
            /// <param name="isNonRegistry">是否为非 registry 来源。</param>
            /// <returns>用于窗口展示与操作门禁的包状态。</returns>
            internal static PackageStatus ResolvePackageStatus(
                string localVersion,
                string lockedVersion,
                bool isDirectDependency,
                string remoteVersion,
                bool isNonRegistry)
            {
                bool expectedByProject = isDirectDependency || !string.IsNullOrEmpty(lockedVersion);
                bool resolvedMatchesLock = string.IsNullOrEmpty(lockedVersion) ||
                                           string.Equals(localVersion, lockedVersion, StringComparison.Ordinal);
                if (expectedByProject && (string.IsNullOrEmpty(localVersion) || !resolvedMatchesLock))
                {
                    return PackageStatus.ResolutionFailed;
                }

                return CompareVersions(localVersion, remoteVersion, isNonRegistry);
            }

            /// <summary>
            /// 比较本地版本与远程版本，确定包安装状态。
            /// </summary>
            /// <param name="local">本地版本（null 表示未安装）。</param>
            /// <param name="remote">远程最新版本。</param>
            /// <param name="isNonRegistry">是否为非仓库来源（含 local/git/embedded）。</param>
            /// <returns>包安装状态。</returns>
            public static PackageStatus CompareVersions(string local, string remote, bool isNonRegistry)
            {
                if (local == null)
                {
                    return isNonRegistry ? PackageStatus.NonRegistry : PackageStatus.NotInstalled;
                }

                if (isNonRegistry)
                {
                    return PackageStatus.NonRegistry;
                }

                if (CompareSemVer(remote, local) > 0)
                {
                    return PackageStatus.Upgradeable;
                }

                return PackageStatus.Installed;
            }

            /// <summary>
            /// 根据包名前缀判定包分类。
            /// sdk 开头 → SDK；kit 开头 → Kit；framework 开头且不含 .sdk. 和 .kit. → Framework；其余 → Other。
            /// </summary>
            /// <param name="packageName">UPM 包名。</param>
            /// <returns>对应的 PackageCategory 枚举值。</returns>
            public static PackageCategory CategorizePackage(string packageName)
            {
                if (string.IsNullOrEmpty(packageName))
                {
                    return PackageCategory.Other;
                }

                if (packageName.StartsWith("com.solotopia.nova.framework.sdk", StringComparison.Ordinal))
                {
                    return PackageCategory.SDK;
                }

                if (packageName.StartsWith("com.solotopia.nova.framework.kit", StringComparison.Ordinal))
                {
                    return PackageCategory.Kit;
                }

                if (packageName.StartsWith("com.solotopia.nova.framework", StringComparison.Ordinal))
                {
                    return PackageCategory.Framework;
                }

                return PackageCategory.Other;
            }

            /// <summary>
            /// 读取 manifest.json 并反序列化为 ManifestData（仅解析 scopedRegistries 和 dependencies）。
            /// </summary>
            /// <param name="manifestPath">manifest.json 绝对路径。</param>
            /// <returns>manifest 数据，读取失败返回 null。</returns>
            public static ManifestData ReadManifest(string manifestPath)
            {
                if (!Util.SysIO.File.Exists(manifestPath))
                {
                    Log.Error(LogTag.Editor, "PlugPals.ReadManifest manifest.json 不存在: {0}", manifestPath);
                    return null;
                }

                try
                {
                    string json = Util.SysIO.File.ReadAllTextSync(manifestPath);
                    return Util.Json.Deserialize<ManifestData>(json);
                }
                catch (Exception e)
                {
                    Log.Error(LogTag.Editor, "PlugPals.ReadManifest 读取或解析 manifest.json 失败: {0}", e.Message);
                    return null;
                }
            }

            /// <summary>
            /// 将 ManifestData 的变更合并回原始 manifest.json（保留未建模的字段如 testables 等）。
            /// 使用 JObject 局部更新策略，避免丢失未知字段。
            /// </summary>
            /// <param name="manifestPath">manifest.json 绝对路径。</param>
            /// <param name="manifest">manifest 数据。</param>
            public static void SaveManifest(string manifestPath, ManifestData manifest)
            {
                SaveManifestSnapshot(manifestPath, manifest, File.Exists(manifestPath) ? File.ReadAllText(manifestPath) : null);
            }

            /// <summary>同目录准备完整 JSON，复核原文后一次替换，避免 UPM 读到截断或部分升级的清单。</summary>
            internal static void SaveManifestSnapshot(string manifestPath, ManifestData manifest, string original)
            {
                string temporary = manifestPath + "." + Guid.NewGuid().ToString("N") + ".tmp";
                try
                {
                    JObject root = original == null ? new JObject() : JObject.Parse(original);

                    if (manifest.scopedRegistries != null && manifest.scopedRegistries.Count > 0)
                    {
                        // 确保 scopedRegistries 出现在 dependencies 之前
                        if (root.Property("scopedRegistries") == null && root.Property("dependencies") != null)
                        {
                            root.Property("dependencies").AddBeforeSelf(new JProperty("scopedRegistries", JToken.FromObject(manifest.scopedRegistries)));
                        }
                        else
                        {
                            root["scopedRegistries"] = JToken.FromObject(manifest.scopedRegistries);
                        }
                    }
                    else
                    {
                        root.Remove("scopedRegistries");
                    }

                    if (manifest.dependencies != null)
                    {
                        root["dependencies"] = JToken.FromObject(manifest.dependencies);
                    }

                    string json = root.ToString(Newtonsoft.Json.Formatting.Indented);
                    File.WriteAllText(temporary, json, new System.Text.UTF8Encoding(false));
                    if (original == null)
                    {
                        File.Move(temporary, manifestPath);
                        return;
                    }
                    if (File.ReadAllText(manifestPath) != original)
                    {
                        throw new InvalidOperationException("项目包清单已变化，请刷新列表后重试。");
                    }
                    File.Replace(temporary, manifestPath, null);
                }
                catch (Exception e)
                {
                    Log.Error(LogTag.Editor, "PlugPals.SaveManifest 保存 manifest.json 失败: {0}", e.Message);
                    throw;
                }
                finally
                {
                    if (File.Exists(temporary)) File.Delete(temporary);
                }
            }

            /// <summary>
            /// 按 name 同步 manifest 中已存在 registry 的 url（改名/改址迁移用）。
            /// 仅当 manifest 中存在同名 registry 且其 url 与 newUrl 不同时，更新 url 并回写 manifest；
            /// 不存在同名 registry 时视为未配置，不做任何写入（避免凭空创建空域）。
            /// </summary>
            /// <param name="manifestPath">manifest.json 绝对路径。</param>
            /// <param name="registryName">目标 registry 名称（如 Solotopia / Solotopia Internal）。</param>
            /// <param name="newUrl">新仓库地址。</param>
            /// <returns>是否实际发生了 url 更新。</returns>
            public static bool SyncScopedRegistryUrl(string manifestPath, string registryName, string newUrl)
            {
                if (string.IsNullOrEmpty(registryName) || string.IsNullOrEmpty(newUrl))
                {
                    return false;
                }

                ManifestData manifest = ReadManifest(manifestPath);
                if (manifest?.scopedRegistries == null)
                {
                    return false;
                }

                ScopedRegistry registry = manifest.scopedRegistries.FirstOrDefault(r => r.name == registryName);
                if (registry == null || registry.url == newUrl)
                {
                    return false;
                }

                registry.url = newUrl;
                SaveManifest(manifestPath, manifest);
                return true;
            }

            /// <summary>
            /// 安装指定包：先按 dependencies + registry 命中检测缺库，缺失则引导并中止；
            /// 全命中则先记录重要声明的单包或批量范围，再写 manifest 触发 UPM 解析安装；返回 true 仅表示已提交。
            /// </summary>
            public static bool InstallPackage(string manifestPath, string registryUrl, string registryName, PackageDisplayEntry entry, IReadOnlyDictionary<string, RegistrySource> knownRegistryPackages)
            {
                var target = new RegistryPackageCandidate
                {
                    entry = entry,
                    source = new RegistrySource { Url = registryUrl, Name = registryName }
                };
                return InstallPackages(manifestPath, new[] { target }, knownRegistryPackages);
            }

            /// <summary>单包与一键升级共用一次预检、一次清单替换和一次延迟 Resolve。</summary>
            internal static bool InstallPackages(string manifestPath, IReadOnlyList<RegistryPackageCandidate> targets,
                IReadOnlyDictionary<string, RegistrySource> knownRegistryPackages)
            {
                if (targets == null || targets.Count == 0) return false;
                if (IsInstallBusy)
                    throw new InvalidOperationException("Unity 正在编译或更新包，请等待完成后重试。");

                string original = File.ReadAllText(manifestPath);
                ManifestData manifest = Util.Json.Deserialize<ManifestData>(original);
                var installed = ReadInstalledVersions() ?? throw new InvalidOperationException("无法核对已安装的包，请稍后刷新重试。");
                var locked = ReadPackagesLock(IOPath.Combine(IOPath.GetDirectoryName(manifestPath), "packages-lock.json"));
                var missing = PrepareInstall(manifest, targets, knownRegistryPackages, installed, locked);
                if (missing.Count > 0)
                {
                    PlugPalsMissingRequiredLibrariesWindow.Open(missing);
                    return false;
                }

                ImportantUpdates.CommitUpgrade(ImportantUpdates.GetStatePath(), targets.Select(target => target.entry),
                    () => SaveManifestSnapshot(manifestPath, manifest, original));
                ResolvePackages();
                ImportantUpdates.UpgradeSubmitted();
                foreach (var target in targets)
                {
                    var entry = target.entry;
                    entry.LockedVersion = entry.LatestVersion;
                    entry.IsDirectDependency = true;
                    entry.Status = PackageStatus.ResolutionPending;
                }
                return true;
            }

            private static bool IsInstallBusy => EditorApplication.isCompiling || EditorApplication.isUpdating ||
                IsResolvePackagesQueued || AgentSkills.IsProjectPackageInstallActive;

            /// <summary>只修改本次读取的清单副本。先收齐所有目标版本，再核对依赖，结果不受列表顺序影响。</summary>
            internal static List<MissingRequiredLibraryInfo> PrepareInstall(ManifestData manifest,
                IReadOnlyList<RegistryPackageCandidate> targets, IReadOnlyDictionary<string, RegistrySource> knownRegistryPackages,
                IReadOnlyDictionary<string, string> installed, PackagesLockData locked)
            {
                if (manifest == null) throw new InvalidOperationException("无法读取项目包清单。");
                manifest.dependencies ??= new Dictionary<string, string>();
                var selected = new HashSet<string>(StringComparer.Ordinal);
                foreach (var target in targets)
                {
                    var entry = target?.entry;
                    if (string.IsNullOrEmpty(entry?.Name) || string.IsNullOrEmpty(entry.LatestVersion) ||
                        string.IsNullOrEmpty(target.source?.Url))
                        throw new InvalidOperationException("升级目标缺少包名、版本或来源，请刷新列表。");
                    if (!selected.Add(entry.Name))
                        throw new InvalidOperationException($"多个来源包含 {entry.Name}，请在对应仓库单独升级。");
                    PackagesLockEntry current = null;
                    locked?.dependencies?.TryGetValue(entry.Name, out current);
                    if (entry.IsNonRegistry || IsNonRegistryReference(entry.Name, manifest, current))
                        throw new InvalidOperationException($"{entry.Name} 使用非仓库来源，不能直接替换。");
                    manifest.dependencies[entry.Name] = entry.LatestVersion;
                }

                var names = new HashSet<string>(installed.Keys, StringComparer.Ordinal);
                names.UnionWith(manifest.dependencies.Keys);
                var missing = new List<MissingRequiredLibraryInfo>();
                foreach (var target in targets)
                {
                    var entry = target.entry;
                    string conflict = FindDependencyConflict(entry, manifest, installed, locked, selected);
                    if (conflict != null) throw new InvalidOperationException(conflict);
                    var check = CheckDependencies(entry.Dependencies, names, knownRegistryPackages, entry.Nova,
                        manifest.scopedRegistries, entry.Name, entry.DisplayName);
                    missing.AddRange(check.Missing);
                    ApplyInstallManifestChanges(manifest, target.source.Url, target.source.Name, entry, check);
                }
                return missing;
            }

            private static bool IsNovaDependency(string name) => name == "com.solotopia.nova.framework" ||
                name.StartsWith("com.solotopia.nova.framework.", StringComparison.Ordinal);

            /// <summary>独立于 SDK 处理器核对依赖，避免程序集因依赖未就绪而未加载时仍能出包。</summary>
            internal static string GetBuildDependencyIssue()
            {
                var packages = UnityEditor.PackageManager.PackageInfo.GetAllRegisteredPackages();
                if (packages == null) return "Unity 包注册信息尚未就绪，请等待包解析完成。";
                var versions = new Dictionary<string, string>(StringComparer.Ordinal);
                foreach (var package in packages)
                {
                    if (package != null && IsNovaDependency(package.name) && (package.errors == null || package.errors.Length == 0))
                        versions[package.name] = package.version;
                }

                // 开发仓的 Assets/Framework 由 Unity 作为项目源码编译，不能把其它未注册的目录当作已加载包。
                const string framework = "com.solotopia.nova.framework";
                if (!versions.ContainsKey(framework) &&
                    TryReadResolvedPackageVersion(framework, IOPath.Combine(Application.dataPath, "Framework"), out string sourceVersion))
                    versions[framework] = sourceVersion;

                foreach (var package in packages)
                {
                    if (package == null || !IsSdkOrKit(package.name)) continue;
                    foreach (var dependency in package.dependencies)
                    {
                        if (!IsNovaDependency(dependency.name)) continue;
                        string issue = GetDependencyIssue(package.name, dependency.name, dependency.version, versions);
                        if (issue != null) return issue;
                    }
                }
                return null;
            }

            private static bool IsSdkOrKit(string name) =>
                name.StartsWith("com.solotopia.nova.framework.sdk.", StringComparison.Ordinal) ||
                name.StartsWith("com.solotopia.nova.framework.kit.", StringComparison.Ordinal);

            /// <summary>使用安装包自身声明的最低版本，不以远端最新版要求判断当前项目。</summary>
            internal static string GetDependencyIssue(string consumer, string dependency, string minimum,
                IReadOnlyDictionary<string, string> installed)
            {
                if (installed.TryGetValue(dependency, out string version) && CompareSemVer(version, minimum) >= 0)
                    return null;
                return $"{consumer} 需要 {dependency} {minimum} 或更高版本，当前为 {version ?? "未就绪"}。请等待包解析完成或更新依赖。";
            }

            /// <summary>安装后按当前锁定包声明的依赖核对实际注册版本，不能拿远端新版本要求评价旧包。</summary>
            internal static bool NovaDependenciesReady(PackagesLockEntry entry, IReadOnlyDictionary<string, string> installed)
            {
                if (entry?.dependencies == null) return true;
                foreach (var dependency in entry.dependencies)
                {
                    if (IsNovaDependency(dependency.Key) &&
                        (!installed.TryGetValue(dependency.Key, out string version) || CompareSemVer(version, dependency.Value) < 0))
                        return false;
                }
                return true;
            }

            /// <summary>未固定的传递依赖交给 UPM。显式固定或本地覆盖的 Nova 依赖必须满足这次目标的最低版本。</summary>
            internal static string FindDependencyConflict(PackageDisplayEntry entry, ManifestData manifest,
                IReadOnlyDictionary<string, string> installed, PackagesLockData locked, ISet<string> selected = null)
            {
                if (entry.Dependencies == null) return null;
                foreach (var dependency in entry.Dependencies)
                {
                    string name = dependency.Key;
                    if (!IsNovaDependency(name)) continue;
                    PackagesLockEntry current = null;
                    locked?.dependencies?.TryGetValue(name, out current);
                    bool overridden = IsNonRegistryReference(name, manifest, current);
                    bool pinned = manifest.dependencies.TryGetValue(name, out string version);
                    if (!overridden && !pinned) continue;
                    installed.TryGetValue(name, out string actual);
                    bool inBatch = selected?.Contains(name) == true;
                    // UPM 可能按其它包的要求解析到更高版本。仅在锁与实际注册一致时接受这个结果。
                    if (overridden || (!inBatch && current?.source == "registry" && current.version == actual &&
                        CompareSemVer(actual, version) > 0))
                        version = actual;
                    if (string.IsNullOrEmpty(version) || CompareSemVer(version, dependency.Value) < 0)
                        return $"{entry.Name} 需要 {name} {dependency.Value} 或更高版本，当前为 {version ?? "未就绪"}。请先更新依赖或一起升级。";
                    if (!inBatch && actual != version)
                        return $"{name} 尚未解析到 {version}，请等待包解析完成或将它一起升级。";
                }
                return null;
            }

            /// <summary>
            /// 将安装成功前的 manifest 变更集中到可测 helper：写入主包、补齐所需 scoped registry。
            /// 第三方包自身 dependencies 保持传递依赖，不再展开写入项目 manifest 顶层。
            /// </summary>
            internal static void ApplyInstallManifestChanges(
                ManifestData manifest,
                string registryUrl,
                string registryName,
                PackageDisplayEntry entry,
                DependencyCheckResult check)
            {
                if (manifest == null || entry == null)
                {
                    return;
                }

                manifest.dependencies ??= new Dictionary<string, string>();

                if (check?.ToAutoScope != null)
                {
                    foreach (KeyValuePair<string, RegistrySource> hit in check.ToAutoScope)
                    {
                        EnsureScopedRegistry(manifest, hit.Value.Url, hit.Value.Name, hit.Key);
                    }
                }

                EnsureScopedRegistry(manifest, registryUrl, registryName, entry.Name);

                if (entry.Nova?.scopedRegistries != null)
                {
                    foreach (ScopedRegistry declared in entry.Nova.scopedRegistries)
                    {
                        UpsertDeclaredScopedRegistry(manifest, declared);
                    }
                }

                manifest.dependencies[entry.Name] = entry.LatestVersion;
            }

            /// <summary>
            /// 从 manifest.json 中卸载指定包并触发 UPM 解析。
            /// </summary>
            /// <param name="manifestPath">manifest.json 绝对路径。</param>
            /// <param name="registryUrl">Verdaccio 仓库地址（用于清理 ScopedRegistry）。</param>
            /// <param name="entry">要卸载的包条目。</param>
            /// <param name="registryUrlsNeededByOthers">仍被其它已安装包声明共用的 registry url 集合；命中则保留该私有仓库不删。</param>
            public static void UninstallPackage(string manifestPath, string registryUrl, PackageDisplayEntry entry, ISet<string> registryUrlsNeededByOthers)
            {
                ManifestData manifest = ReadManifest(manifestPath);
                if (manifest == null)
                {
                    return;
                }

                ApplyUninstallManifestChanges(manifest, registryUrl, entry, registryUrlsNeededByOthers, true);

                SaveManifest(manifestPath, manifest);
                ResolvePackages();

                entry.LockedVersion = null;
                entry.IsDirectDependency = false;
                entry.Status = PackageStatus.ResolutionPending;
            }

            /// <summary>
            /// 延迟触发 UPM 包解析，优先使用 Client.Resolve（Unity 2020.1+），不可用时回退 AssetDatabase.Refresh。
            /// </summary>
            public static void ResolvePackages()
            {
                if (s_IsResolvePackagesQueued)
                {
                    return;
                }

                s_IsResolvePackagesQueued = true;
                EditorApplication.delayCall += ExecuteResolvePackages;
            }

            /// <summary>
            /// 执行已排队的 UPM 包解析。
            /// </summary>
            private static void ExecuteResolvePackages()
            {
                s_IsResolvePackagesQueued = false;

                // Client.Resolve 是 Unity 2020.1+ API，通过反射调用以兼容低版本
                Type clientType = typeof(UnityEditor.PackageManager.Client);
                System.Reflection.MethodInfo resolveMethod = clientType.GetMethod("Resolve", System.Reflection.BindingFlags.Public | System.Reflection.BindingFlags.Static, null, Type.EmptyTypes, null);
                if (resolveMethod != null)
                {
                    resolveMethod.Invoke(null, null);
                }
                else
                {
                    AssetDatabase.Refresh();
                }
            }

            /// <summary>
            /// 异步获取指定包版本的更新日志，优先命中本地缓存（永久缓存）；
            /// 缓存缺失时从 Verdaccio 下载 tarball 解出 CHANGELOG.md 并缓存。
            /// </summary>
            /// <param name="registryUrl">Verdaccio 仓库根地址。</param>
            /// <param name="packageName">UPM 包名。</param>
            /// <param name="version">目标版本号。</param>
            /// <param name="token">取消令牌。</param>
            /// <returns>缓存后的 CHANGELOG.md 绝对路径；失败返回 null。</returns>
            public static async Task<string> FetchChangelogAsync(string registryUrl, string packageName, string version, CancellationToken token)
            {
                string projectRoot = Util.SysIO.Path.GetFullPath(Util.SysIO.Path.Combine(Application.dataPath, ".."));
                string cacheDir = Util.SysIO.Path.Combine(projectRoot, c_ChangelogCacheRelDir, packageName);
                string cachePath = Util.SysIO.Path.Combine(cacheDir, version + ".md");

                if (Util.SysIO.File.Exists(cachePath))
                {
                    return cachePath;
                }

                string pkgBaseName = packageName.Contains("/") ? packageName.Substring(packageName.LastIndexOf('/') + 1) : packageName;
                string tarballUrl = registryUrl + "/" + packageName + "/-/" + pkgBaseName + "-" + version + ".tgz";
                string tarballsDir = Util.SysIO.Path.Combine(projectRoot, c_TarballCacheRelDir);
                string tarballPath = Util.SysIO.Path.Combine(tarballsDir, pkgBaseName + "-" + version + ".tgz");
                string extractDir = Util.SysIO.Path.Combine(tarballsDir, "extract-" + pkgBaseName + "-" + version);

                try
                {
                    Util.SysIO.Directory.CreateIfNotExist(tarballsDir);

                    HttpResponseMessage response = await s_ChangelogHttpClient.GetAsync(tarballUrl, token);
                    if (!response.IsSuccessStatusCode)
                    {
                        Log.Warning(LogTag.Editor, "PlugPals.FetchChangelogAsync 下载 tarball 失败 [{0}]: {1}", (int)response.StatusCode, tarballUrl);
                        return null;
                    }

                    byte[] tarballBytes = await response.Content.ReadAsByteArrayAsync();
                    token.ThrowIfCancellationRequested();
                    Util.SysIO.File.WriteAllBytesSync(tarballPath, tarballBytes);

                    Util.SysIO.Directory.CreateIfNotExist(extractDir);

                    bool tarSuccess = RunTarExtract(tarballPath, extractDir, c_ChangelogTarEntry);
                    if (!tarSuccess)
                    {
                        Log.Warning(LogTag.Editor, "PlugPals.FetchChangelogAsync tar 解压失败或包内无 CHANGELOG.md: {0}@{1}", packageName, version);
                        return null;
                    }

                    string extractedChangelog = Util.SysIO.Path.Combine(extractDir, "package", "CHANGELOG.md");
                    if (!Util.SysIO.File.Exists(extractedChangelog))
                    {
                        Log.Warning(LogTag.Editor, "PlugPals.FetchChangelogAsync 解压后未找到 CHANGELOG.md: {0}@{1}", packageName, version);
                        return null;
                    }

                    Util.SysIO.Directory.CreateIfNotExist(cacheDir);
                    Util.SysIO.File.Move(extractedChangelog, cachePath);
                    return cachePath;
                }
                catch (OperationCanceledException)
                {
                    return null;
                }
                catch (Exception e)
                {
                    Log.Warning(LogTag.Editor, "PlugPals.FetchChangelogAsync 异常: {0}@{1} - {2}", packageName, version, e.Message);
                    return null;
                }
                finally
                {
                    if (Util.SysIO.File.Exists(tarballPath))
                    {
                        Util.SysIO.File.Delete(tarballPath);
                    }
                    if (Util.SysIO.Directory.Exists(extractDir))
                    {
                        Util.SysIO.Directory.Delete(extractDir, true);
                    }
                }
            }

            /// <summary>
            /// 读取已安装包的 Samples 列表（基于 UPM 标准 Sample.FindByPackage）。
            /// 只看 package.json 的 samples 声明，不校验磁盘 resolvedPath 是否真实存在；
            /// 源目录缺失的检测交给 Import 调用方在用户点击时给出明确提示。
            /// </summary>
            /// <param name="packageName">包名（如 com.solotopia.nova.framework）。</param>
            /// <param name="version">本地已安装版本号；空或包未安装时返回空数组。</param>
            /// <returns>Samples 列表，无声明时返回空数组（不返回 null）。</returns>
            public static IReadOnlyList<Sample> GetPackageSamples(string packageName, string version)
            {
                if (string.IsNullOrEmpty(packageName) || string.IsNullOrEmpty(version))
                {
                    return Array.Empty<Sample>();
                }

                try
                {
                    IEnumerable<Sample> samples = Sample.FindByPackage(packageName, version);
                    if (samples == null)
                    {
                        return Array.Empty<Sample>();
                    }
                    return new List<Sample>(samples);
                }
                catch (Exception e)
                {
                    Log.Warning(LogTag.Editor, "PlugPals.GetPackageSamples 读取 {0}@{1} 的 samples 失败: {2}", packageName, version, e.Message);
                    return Array.Empty<Sample>();
                }
            }
        }
    }
}
