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
            internal const string c_StudioPackageName = "com.solotopia.nova.collaboration.studio";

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
            /// 拉取包列表，并按需补充各版本的发布时间。开发者或目录误列候选版时，另查同源版本标签。
            /// 时间查询失败只影响时间展示，不阻断包列表及既有安装判断。
            /// </summary>
            /// <param name="registryUrl">Verdaccio 仓库根地址。</param>
            /// <param name="apiPath">包列表 API 路径。</param>
            /// <param name="token">取消令牌。</param>
            /// <param name="includeReleaseTimes">是否并发补充详情需要的各版本发布时间。</param>
            /// <returns>远程包信息数组，时间缺失的版本保持未知。</returns>
            public static async Task<VerdaccioPackageInfo[]> FetchRemotePackagesAsync(string registryUrl, string apiPath, CancellationToken token, bool includeReleaseTimes)
            {
                string project = IOPath.GetDirectoryName(Application.dataPath);
                return await FetchProjectPackagesAsync(registryUrl, apiPath, token, includeReleaseTimes, project);
            }

            /// <summary>在同一工程的上下文中读取原始目录，按本轮的实际署名选版，跨请求只缓存原始响应。</summary>
            internal static async Task<VerdaccioPackageInfo[]> FetchProjectPackagesAsync(string registryUrl, string apiPath,
                CancellationToken token, bool includeReleaseTimes, string project)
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
                if (packages == null || packages.Length == 0) return packages;
                bool developer = await Task.Run(() => CheckReleaseIdentity(project, token), token);
                var selected = await SelectChannelPackagesAsync(packages, registryUrl, developer, includeReleaseTimes, token);
                // 详情查询期间切换了项目署名时，只采用当前身份重新筛选的原始目录。
                if (developer && !await Task.Run(() => CheckReleaseIdentity(project, token), token))
                    return await SelectChannelPackagesAsync(packages, registryUrl, false, includeReleaseTimes, token);
                return selected;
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
                    PackagesLockData graph = null;
                    for (int i = 0; i < packages.Length; i++)
                    {
                        UnityEditor.PackageManager.PackageInfo package = packages[i];
                        if (package == null) continue;
                        if (package.name == c_StudioPackageName || package.name == c_FrameworkPackageName)
                        {
                            graph ??= ReadPackagesLock(GetProjectLockPath());
                            PackagesLockEntry binding = null;
                            graph?.dependencies?.TryGetValue(package.name, out binding);
                            if (package.source == UnityEditor.PackageManager.PackageSource.Registry || binding?.source == "registry")
                            {
                                // 不能让已加载的同版本异源包通过升级前检查，也不能把冲突误报成首次安装。
                                bool valid = !versions.ContainsKey(package.name) &&
                                    MatchesRegisteredDependency(package, binding);
                                versions[package.name] = valid ? package.version : null;
                                continue;
                            }
                            if (package.name == c_StudioPackageName)
                            {
                                bool valid = !versions.ContainsKey(package.name) && !(package.errors?.Length > 0) &&
                                    MatchesStudioRegistration(binding, package.source, package.registry?.url, package.version, package.resolvedPath);
                                versions[package.name] = valid ? package.version : null;
                                continue;
                            }
                        }
                        if ((package.errors != null && package.errors.Length > 0) ||
                            !TryReadResolvedPackageVersion(package.name, package.resolvedPath, out string version)) continue;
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
                if (remotePackages.Any(row => IsReleaseCandidate(row?.Version)) && !CanViewReleaseCandidates())
                    remotePackages = remotePackages.Where(IsOrdinaryRelease).ToArray();
                Dictionary<string, string> installedVersions = ReadInstalledVersions();
                Dictionary<string, string> lockedVersions = ReadLockedVersions(out PackagesLockData lockData);
                ManifestData manifest = ReadManifest(Util.SysIO.Path.GetFullPath(Util.SysIO.Path.Combine(Application.dataPath, "../", c_ManifestRelativePath)));
                return BuildPackageRows(remotePackages, registryUrl, installedVersions, lockedVersions, lockData, manifest);
            }

            /// <summary>按同一组安装记录、锁与声明生成列表，不在遍历期间重新读取项目。</summary>
            private static List<PackageDisplayEntry> BuildPackageRows(VerdaccioPackageInfo[] remotePackages, string registryUrl,
                IReadOnlyDictionary<string, string> installedVersions, IReadOnlyDictionary<string, string> lockedVersions,
                PackagesLockData lockData, ManifestData manifest)
            {
                var entries = new List<PackageDisplayEntry>(remotePackages.Length);
                for (int i = 0; i < remotePackages.Length; i++)
                {
                    VerdaccioPackageInfo remote = remotePackages[i];
                    if (string.IsNullOrEmpty(remote?.Name) || string.IsNullOrEmpty(remote.Version) ||
                        (!IsReleaseCandidate(remote.Version) && HasReleaseCandidateDependency(remote.Dependencies)))
                    {
                        continue;
                    }

                    entries.Add(new PackageDisplayEntry
                    {
                        Name = remote.Name,
                        DisplayName = string.IsNullOrEmpty(remote.DisplayName) ? remote.Name : remote.DisplayName,
                        Description = remote.Description,
                        LatestVersion = remote.Version,
                        LatestReleaseTime = GetVersionReleaseTime(remote, remote.Version),
                        Category = CategorizePackage(remote.Name),
                        CoreVersion = remote.CoreVersion,
                        Dependencies = remote.Dependencies,
                        Nova = remote.Nova
                    });
                }

                ApplyRegistrationState(entries, registryUrl, installedVersions, lockedVersions, lockData, manifest, null);
                entries.Sort((a, b) => string.Compare(a.DisplayName, b.DisplayName, StringComparison.OrdinalIgnoreCase));
                return entries;
            }

            /// <summary>用同一份项目快照核对两仓的现有行，保留远端信息与后台补查发布时间的对象引用。</summary>
            internal static void RefreshRegisteredPackages(IReadOnlyList<PackageDisplayEntry> external, string externalUrl,
                IReadOnlyList<PackageDisplayEntry> internalEntries, string internalUrl, ISet<string> changed)
            {
                var installed = ReadInstalledVersions();
                var locked = ReadLockedVersions(out PackagesLockData lockData);
                var manifest = ReadManifest(IOPath.GetFullPath(IOPath.Combine(Application.dataPath, "../", c_ManifestRelativePath)));
                ApplyRegistrationState(external, externalUrl, installed, locked, lockData, manifest, changed);
                ApplyRegistrationState(internalEntries, internalUrl, installed, locked, lockData, manifest, changed);
            }

            /// <summary>首次展示与注册后复核共用来源、版本和依赖判定。其他包的事件不能提前结束目标的解析中状态。</summary>
            private static void ApplyRegistrationState(IReadOnlyList<PackageDisplayEntry> entries, string registryUrl,
                IReadOnlyDictionary<string, string> installedVersions, IReadOnlyDictionary<string, string> lockedVersions,
                PackagesLockData lockData, ManifestData manifest, ISet<string> changed)
            {
                if (entries == null) return;
                if (installedVersions == null || lockedVersions == null || lockData?.dependencies == null || manifest == null)
                    throw new InvalidOperationException("无法核验 Unity 已注册包、packages-lock.json 与 manifest.json 的一致性，请等待 Package Manager 就绪后刷新。");

                foreach (var entry in entries)
                {
                    if (entry.Status == PackageStatus.ResolutionPending && changed != null && !changed.Contains(entry.Name)) continue;
                    installedVersions.TryGetValue(entry.Name, out string localVersion);
                    lockedVersions.TryGetValue(entry.Name, out string lockedVersion);
                    lockData.dependencies.TryGetValue(entry.Name, out PackagesLockEntry lockEntry);
                    entry.LocalVersion = localVersion;
                    entry.LockedVersion = lockedVersion;
                    entry.IsDirectDependency = manifest.dependencies?.ContainsKey(entry.Name) == true;
                    entry.IsNonRegistry = IsNonRegistryReference(entry.Name, manifest, lockEntry);
                    entry.Status = ResolvePackageStatus(localVersion, lockedVersion, entry.IsDirectDependency, entry.LatestVersion, entry.IsNonRegistry);
                    if (entry.Name == c_StudioPackageName && !entry.IsNonRegistry && (localVersion != null || lockEntry != null || entry.IsDirectDependency) &&
                        StudioStateIssue(manifest, lockData, installedVersions, registryUrl) != null)
                        entry.Status = PackageStatus.ResolutionFailed;
                    if (localVersion != null && !NovaDependenciesReady(lockEntry, installedVersions))
                        entry.Status = PackageStatus.ResolutionFailed;
                }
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
            /// 先精确识别协作包，其余根据包名前缀判定包分类。
            /// sdk 开头 → SDK；kit 开头 → Kit；framework 开头且不含 .sdk. 和 .kit. → Framework；其余 → Other。
            /// </summary>
            /// <param name="packageName">UPM 包名。</param>
            /// <returns>对应的 PackageCategory 枚举值。</returns>
            public static PackageCategory CategorizePackage(string packageName)
            {
                if (packageName == c_StudioPackageName)
                    return PackageCategory.Collaboration;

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
            /// 读取 manifest.json 中的依赖、作用域仓库和默认仓库。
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
            /// 使用 JObject 局部更新，保留未知字段。已有清单只允许整体替换，不自动解除只读。
            /// </summary>
            /// <param name="manifestPath">manifest.json 绝对路径。</param>
            /// <param name="manifest">manifest 数据。</param>
            public static void SaveManifest(string manifestPath, ManifestData manifest)
            {
                SaveManifestSnapshot(manifestPath, manifest, File.Exists(manifestPath) ? File.ReadAllText(manifestPath) : null);
            }

            /// <summary>
            /// 在同目录准备一次完整清单。仅重试文件提交，不重放升级登记或解析。
            /// 安装和卸载传入已确认的包状态指纹。替换委托供隔离测试模拟系统错误，默认使用 File.Replace。
            /// </summary>
            internal static void SaveManifestSnapshot(string manifestPath, ManifestData manifest, string original,
                string packageFingerprint = null, Action<string, string, string> replaceFile = null)
            {
                string temporary = manifestPath + "." + Guid.NewGuid().ToString("N") + ".tmp";
                try
                {
                    if (original != null) CheckManifestWritable(manifestPath);
                    JObject root = original == null ? new JObject() : JObject.Parse(original);
                    EnsureVisibleManifestVersions(manifest, root);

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
                    ReplaceManifestWithRetry(temporary, manifestPath, original, packageFingerprint, replaceFile ?? File.Replace);
                }
                catch (Exception e) when (e is System.IO.IOException || e is UnauthorizedAccessException)
                {
                    string message = DescribeManifestFailure(e);
                    Log.Error(LogTag.Editor, "PlugPals.SaveManifest {0} 路径：{1}（0x{2:X8}）{3}", message, manifestPath, e.HResult, e.Message);
                    throw new InvalidOperationException(message, e);
                }
                catch (Exception e)
                {
                    Log.Error(LogTag.Editor, "PlugPals.SaveManifest 保存清单失败：{0} 路径：{1}", e.Message, manifestPath);
                    throw;
                }
                finally
                {
                    // 临时文件也可能被短暂占用，清理异常不能掩盖导致提交失败的原因。
                    try { File.Delete(temporary); }
                    catch (Exception e) when (e is System.IO.IOException || e is UnauthorizedAccessException)
                    {
                        Log.Warning(LogTag.Editor, "PlugPals 未能清理清单临时文件 {0}：{1}", temporary, e.Message);
                    }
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
                var targets = new[] { target };
                return InstallPackages(manifestPath, targets, knownRegistryPackages, PreviewUpgrade(manifestPath, targets));
            }

            /// <summary>单包与一键升级共用一次预检、一次清单替换和一次延迟 Resolve。</summary>
            internal static bool InstallPackages(string manifestPath, IReadOnlyList<RegistryPackageCandidate> targets,
                IReadOnlyDictionary<string, RegistrySource> knownRegistryPackages, UpgradeImpact approved)
            {
                if (targets == null || targets.Count == 0) return false;
                if (IsInstallBusy)
                    throw new InvalidOperationException("Unity 正在编译或更新包，请等待完成后重试。");

                string lockPath = IOPath.Combine(IOPath.GetDirectoryName(manifestPath), "packages-lock.json");
                string fingerprint = ComputePackageStateFingerprint(manifestPath, lockPath);
                var installed = ReadInstalledVersions() ?? throw new InvalidOperationException("无法核对已安装的包，请稍后刷新重试。");
                var missing = CommitInstall(manifestPath, targets, knownRegistryPackages, approved,
                    installed, fingerprint, ImportantUpdates.GetStatePath());
                if (missing.Count > 0)
                {
                    PlugPalsMissingRequiredLibrariesWindow.Open(missing);
                    return false;
                }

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

            /// <summary>整批复核与清单替换。缺库不写入，成功后由调用方安排一次 Unity 解析。</summary>
            private static List<MissingRequiredLibraryInfo> CommitInstall(string manifestPath,
                IReadOnlyList<RegistryPackageCandidate> targets, IReadOnlyDictionary<string, RegistrySource> knownRegistryPackages,
                UpgradeImpact approved, IReadOnlyDictionary<string, string> installed, string fingerprint, string updateStatePath)
            {
                string lockPath = IOPath.Combine(IOPath.GetDirectoryName(manifestPath), "packages-lock.json");
                string original = File.ReadAllText(manifestPath);
                ManifestData manifest = Util.Json.Deserialize<ManifestData>(original);
                var locked = ReadPackagesLock(lockPath);
                // 筛选后可能只剩一个普通包，没有协作预告也必须核对用户刚确认的起始版本。
                if (!MatchesUpgrade(approved, manifestPath, targets) || !MatchesInstalledVersions(targets, installed))
                    throw new InvalidOperationException("包版本、来源、项目职责或钩子说明已变化，请重新预览。");
                var missing = PrepareInstall(manifest, targets, knownRegistryPackages, installed, locked);
                if (missing.Count > 0) return missing;
                if (IsInstallBusy || ComputePackageStateFingerprint(manifestPath, lockPath) != fingerprint ||
                    !MatchesUpgrade(approved, manifestPath, targets))
                    throw new InvalidOperationException("检查期间项目包已变化，请刷新后重试。");
                ImportantUpdates.CommitUpgrade(updateStatePath, targets.Select(target => target.entry),
                    () => SaveManifestSnapshot(manifestPath, manifest, original, fingerprint));
                return missing;
            }

            private static bool IsInstallBusy => EditorApplication.isCompiling || EditorApplication.isUpdating ||
                IsResolvePackagesQueued || AgentSkills.IsProjectPackageInstallActive;

            /// <summary>重试只请求 Unity 按现有清单重新解析，不选择远端最新版，也不登记升级。</summary>
            internal static void RetryResolution(PackageDisplayEntry entry)
            {
                if (entry?.Status != PackageStatus.ResolutionFailed || entry.IsNonRegistry ||
                    entry.Name == c_StudioPackageName || IsInstallBusy)
                    throw new InvalidOperationException("当前包无法重新解析，请核对来源并刷新。");
                EnsureVisibleResolution(entry);
                ResolvePackages();
            }

            /// <summary>只修改本次读取的清单副本。先收齐所有目标版本，再核对依赖，结果不受列表顺序影响。</summary>
            internal static List<MissingRequiredLibraryInfo> PrepareInstall(ManifestData manifest,
                IReadOnlyList<RegistryPackageCandidate> targets, IReadOnlyDictionary<string, RegistrySource> knownRegistryPackages,
                IReadOnlyDictionary<string, string> installed, PackagesLockData locked)
            {
                if (manifest == null) throw new InvalidOperationException("无法读取项目包清单。");
                EnsureVisibleInstallTargets(targets, installed, manifest, locked);
                manifest.dependencies ??= new Dictionary<string, string>();
                var selected = new HashSet<string>(StringComparer.Ordinal);
                // 可选依赖和其他包的仓库声明也可能改变协作包的最长作用域。整批合并后再复查。
                var protectedSources = CaptureUpgradeSources(manifest, locked);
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
                    string issue = StudioInstallIssue(target, manifest, installed, locked);
                    if (entry.Name == c_FrameworkPackageName)
                    {
                        issue = CollaborationSourceIssue(c_FrameworkPackageName, "Framework", manifest,
                            locked, installed, target.source.Url);
                        if (issue == null && installed.TryGetValue(entry.Name, out var version) &&
                            CompareSemVer(entry.LatestVersion, version) <= 0)
                            issue = "Framework 目标版本未高于已加载版本，请刷新列表。";
                    }
                    if (issue != null) throw new InvalidOperationException(issue);
                    if (entry.Name == c_FrameworkPackageName || entry.Name == c_StudioPackageName)
                        protectedSources[entry.Name] = (target.source.Url, true);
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
                foreach (var pair in protectedSources)
                    if (HasRegistryConflict(manifest, pair.Key, pair.Value.Url, pair.Value.RequireScope))
                        throw new InvalidOperationException($"整批依赖合并后 {pair.Key} 的仓库来源已变化，请核对作用域。");
                return missing;
            }

            /// <summary>以当前注册对象为准，连同锁定来源、依赖层级和实际包文件一起核对。</summary>
            internal static bool MatchesRegisteredDependency(UnityEditor.PackageManager.PackageInfo package, PackagesLockEntry binding)
            {
                return package != null && package.source == UnityEditor.PackageManager.PackageSource.Registry &&
                    (package.name != c_StudioPackageName || IsStudioVersion(package.version)) &&
                    !(package.errors?.Length > 0) && binding?.source == "registry" && binding.depth >= 0 &&
                    (binding.depth == 0) == package.isDirectDependency && binding.version == package.version &&
                    IsRegistryUrl(package.registry?.url) && binding.url?.TrimEnd('/') == package.registry.url.TrimEnd('/') &&
                    TryReadResolvedPackageVersion(package.name, package.resolvedPath, out string disk) && disk == package.version;
            }

            /// <summary>只信任 Unity 已注册的目录。区分仓库、本地开发、内嵌和 Git 引用。</summary>
            internal static bool MatchesStudioRegistration(PackagesLockEntry binding, UnityEditor.PackageManager.PackageSource source,
                string registry, string version, string resolvedPath)
            {
                if (binding == null || !IsStudioVersion(version) ||
                    !TryReadResolvedPackageVersion(c_StudioPackageName, resolvedPath, out string disk) || version != disk)
                    return false;
                switch (source)
                {
                    case UnityEditor.PackageManager.PackageSource.Registry:
                        return binding.source == "registry" && binding.version == version && IsRegistryUrl(registry) &&
                            registry.TrimEnd('/') == binding.url?.TrimEnd('/');
                    case UnityEditor.PackageManager.PackageSource.Embedded:
                    case UnityEditor.PackageManager.PackageSource.Local:
                        if (binding.source != (source == UnityEditor.PackageManager.PackageSource.Local ? "local" : "embedded") ||
                            binding.version?.StartsWith("file:", StringComparison.Ordinal) != true) return false;
                        string expected = IOPath.Combine(Application.dataPath, "../Packages", binding.version.Substring(5));
                        return IOPath.GetFullPath(expected).TrimEnd('/', '\\') == IOPath.GetFullPath(resolvedPath).TrimEnd('/', '\\');
                    case UnityEditor.PackageManager.PackageSource.Git:
                        return binding.source == "git";
                    default:
                        return false;
                }
            }

            /// <summary>资料的安装状态与实际生效状态分开。单包、批量和 Agent 计划使用相同提示。</summary>
            internal static string StudioImpact(PackageDisplayEntry entry)
            {
                if (entry?.Name != c_StudioPackageName) return string.Empty;
                string change = string.IsNullOrEmpty(entry.LocalVersion) ? $"安装 {entry.LatestVersion}" :
                    $"从 {VisibleInstalledVersion(entry.LocalVersion) ?? "当前版本"} 升级到 {entry.LatestVersion}";
                return $"Game Studios 将{change}。新版资料需重新核对，当前会话可能仍显示旧入口。";
            }

            private static bool MatchesStudioScope(string scope) => MatchesPackageScope(scope, c_StudioPackageName);

            private static bool MatchesPackageScope(string scope, string package) => !string.IsNullOrEmpty(scope) &&
                (scope == package || package.StartsWith(scope + ".", StringComparison.Ordinal));

            /// <summary>只看最长的完整分段前缀。没有命中时，已解析的包还需核对显式默认仓库。</summary>
            private static bool HasRegistryConflict(ManifestData manifest, string package, string registryUrl,
                bool requireScope = false, bool checkDefault = true)
            {
                int longest = -1;
                bool conflict = false;
                if (manifest.scopedRegistries != null)
                {
                    foreach (var registry in manifest.scopedRegistries)
                    {
                        if (registry?.scopes == null) continue;
                        foreach (string scope in registry.scopes)
                        {
                            if (!MatchesPackageScope(scope, package) || scope.Length < longest) continue;
                            if (scope.Length > longest) conflict = false;
                            longest = scope.Length;
                            conflict |= registry.url?.TrimEnd('/') != registryUrl.TrimEnd('/');
                        }
                    }
                }
                if (longest >= 0) return conflict;
                return requireScope || (checkDefault && manifest.registry != null &&
                    (!IsRegistryUrl(manifest.registry) || manifest.registry.TrimEnd('/') != registryUrl.TrimEnd('/')));
            }

            /// <summary>已生效的来源不得被同批的其他声明覆盖。未显式声明作用域时允许沿用原锁定来源。</summary>
            private static Dictionary<string, (string Url, bool RequireScope)> CaptureUpgradeSources(
                ManifestData manifest, PackagesLockData locked)
            {
                var sources = new Dictionary<string, (string Url, bool RequireScope)>(StringComparer.Ordinal);
                if (locked?.dependencies == null) return sources;
                foreach (string id in new[] { c_FrameworkPackageName, c_StudioPackageName })
                {
                    if (!locked.dependencies.TryGetValue(id, out var binding) || binding?.source != "registry" ||
                        !IsRegistryUrl(binding.url) || HasRegistryConflict(manifest, id, binding.url)) continue;
                    sources[id] = (binding.url, !HasRegistryConflict(manifest, id, binding.url, true));
                }
                return sources;
            }

            /// <summary>从当前清单、锁和 Unity 已注册版本判断目标来源。不能借安装或升级切换已生效的仓库。</summary>
            internal static string StudioStateIssue(ManifestData manifest, PackagesLockData locked,
                IReadOnlyDictionary<string, string> installed, string registryUrl) =>
                CollaborationSourceIssue(c_StudioPackageName, "Game Studios", manifest, locked, installed, registryUrl);

            private static string CollaborationSourceIssue(string name, string label, ManifestData manifest,
                PackagesLockData locked, IReadOnlyDictionary<string, string> installed, string registryUrl)
            {
                if (manifest?.dependencies == null || locked?.dependencies == null || installed == null ||
                    !IsRegistryUrl(registryUrl))
                    return $"暂时无法核对 {label} 的包来源，请等待包解析完成后刷新。";
                bool direct = manifest.dependencies.TryGetValue(name, out string requested);
                bool registered = installed.TryGetValue(name, out string actual);
                bool resolved = locked.dependencies.TryGetValue(name, out PackagesLockEntry current);
                // 首装尚无已解析来源，允许为所选仓库增加独立作用域，仍不得覆盖既有匹配范围。
                bool firstInstall = !direct && !registered && !resolved;
                if (HasRegistryConflict(manifest, name, registryUrl, checkDefault: !firstInstall))
                    return $"{label} 的仓库与项目配置不一致，请核对包来源。";
                if (firstInstall) return null;
                // UPM 可以把 Framework 实际解析到高于直接声明的版本，仍须与锁和注册信息完全吻合。
                bool matchesRequest = requested == actual || (name == c_FrameworkPackageName &&
                    IsStudioVersion(requested) && IsStudioVersion(actual) && CompareSemVer(requested, actual) < 0);
                if (!registered || string.IsNullOrEmpty(actual) || current?.source != "registry" ||
                    current.url?.TrimEnd('/') != registryUrl.TrimEnd('/') || current.version != actual ||
                    (direct && (current.depth != 0 || !matchesRequest)) || (!direct && current.depth <= 0))
                    return $"{label} 的项目声明、锁定来源或已加载版本不一致，请待解析完成后刷新。";
                return null;
            }

            /// <summary>制作资料仅依赖 Framework，不得由远端内容包添加其它库或改写仓库配置。</summary>
            internal static string StudioInstallIssue(RegistryPackageCandidate target, ManifestData manifest,
                IReadOnlyDictionary<string, string> installed, PackagesLockData locked)
            {
                var entry = target.entry;
                if (entry.Name != c_StudioPackageName) return null;
                string issue = StudioStateIssue(manifest, locked, installed, target.source?.Url);
                if (issue != null) return issue;
                issue = StudioTargetIssue(entry);
                if (issue != null) return issue;
                if (installed.TryGetValue(entry.Name, out string actual) &&
                    (!IsStudioVersion(actual) || CompareSemVer(entry.LatestVersion, actual) <= 0))
                    return "Game Studios 的目标版本未高于已加载版本，请刷新列表。";
                if (entry.LocalVersion != actual)
                    return "Game Studios 的已加载版本与当前列表不一致，请刷新列表。";
                return null;
            }

            private static bool IsStudioVersion(string value) => !string.IsNullOrEmpty(value) &&
                System.Text.RegularExpressions.Regex.IsMatch(value, @"\A(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})(-(?:preview|rc)\.[1-9][0-9]{0,8})?\z");

            private static bool IsNovaDependency(string name) => name == c_StudioPackageName || name == c_FrameworkPackageName ||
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
                string channelIssue = ReleaseDependencyIssue(entry, manifest, installed, locked, selected);
                if (channelIssue != null) return channelIssue;
                if (entry.Dependencies == null) return null;
                foreach (var dependency in entry.Dependencies)
                {
                    string name = dependency.Key;
                    if (!IsNovaDependency(name)) continue;
                    PackagesLockEntry current = null;
                    locked?.dependencies?.TryGetValue(name, out current);
                    bool overridden = IsNonRegistryReference(name, manifest, current);
                    bool pinned = manifest.dependencies.TryGetValue(name, out string version);
                    bool inBatch = selected?.Contains(name) == true;
                    // 仅升级制作包时，Framework 可能由另一个作用域或默认仓库提供。
                    // 同批升级的 Framework 已按变更前的清单单独核对，不能拿新目标版本与旧锁比较。
                    if (entry.Name == c_StudioPackageName && name == c_FrameworkPackageName &&
                        !inBatch && !overridden && current?.source == "registry")
                    {
                        string issue = CollaborationSourceIssue(name, "Framework", manifest, locked, installed, current.url);
                        if (issue != null) return issue;
                    }
                    if (!overridden && !pinned)
                    {
                        if (entry.Name == c_StudioPackageName &&
                            (current?.source != "registry" || !installed.TryGetValue(name, out string loaded) ||
                             current.version != loaded || CompareSemVer(loaded, dependency.Value) < 0))
                            return "请先安装并核对制作包需要的 Nova Framework，或将它一起升级。";
                        continue;
                    }
                    installed.TryGetValue(name, out string actual);
                    if (entry.Name == c_StudioPackageName && !inBatch && !overridden &&
                        (current?.source != "registry" || current.version != actual))
                        return "Nova Framework 的锁定版本和已加载版本尚未对齐，请等待解析完成。";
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

                if ((entry.Name != c_StudioPackageName && entry.Name != c_FrameworkPackageName) ||
                    manifest.scopedRegistries?.Any(registry =>
                    registry?.url?.TrimEnd('/') == registryUrl.TrimEnd('/') &&
                    registry.scopes?.Any(scope => MatchesPackageScope(scope, entry.Name)) == true) != true)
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
            /// 两处窗口入口只允许卸载已加载的直接依赖。点击后仍须复核现场。
            /// </summary>
            internal static bool CanRequestUninstall(PackageDisplayEntry entry) =>
                !string.IsNullOrEmpty(entry?.LocalVersion) && entry.IsDirectDependency &&
                entry.Status != PackageStatus.ResolutionPending && entry.Status != PackageStatus.ResolutionFailed;

            /// <summary>卸载按锁里的真实来源核对。项目的仓库范围可能也覆盖本地或 Git 包。</summary>
            internal static string StudioRemovalSourceIssue(ManifestData manifest, PackagesLockData locked,
                IReadOnlyDictionary<string, string> installed, string expectedVersion, string registry)
            {
                if (manifest?.dependencies == null || locked?.dependencies == null || installed == null ||
                    !manifest.dependencies.TryGetValue(c_StudioPackageName, out var request) || string.IsNullOrEmpty(request) ||
                    !locked.dependencies.TryGetValue(c_StudioPackageName, out var binding) || binding == null ||
                    binding.depth != 0 || string.IsNullOrEmpty(binding.version) || !IsStudioVersion(expectedVersion) ||
                    !installed.TryGetValue(c_StudioPackageName, out var loaded) || loaded != expectedVersion)
                    return "当前制作包的来源或已加载版本无法确认，请重新检查。";
                if (binding.source == "registry")
                    return StudioStateIssue(manifest, locked, installed, registry);
                if (binding.version == request &&
                    ((binding.source == "local" && request.StartsWith("file:", StringComparison.Ordinal)) ||
                     (binding.source == "git" && !request.StartsWith("file:", StringComparison.Ordinal) &&
                      !IsStudioVersion(request))))
                    return null;
                return "制作包的项目声明和锁定来源不一致，或当前来源不能通过移除直接依赖卸载。";
            }

            /// <summary>窗口与 Agent 的制作包卸载共享入口检查，其他包不读写项目职责。</summary>
            internal static string CheckStudioUninstall(string name, string manifestPath, out string fingerprint)
            {
                fingerprint = null;
                if (name != c_StudioPackageName) return null;
                if (IOPath.GetFullPath(manifestPath) != GetProjectManifestPath())
                    return "当前工程与卸载目标不一致，请重新检查。";
                return AgentSkills.StudioExitIssue(IOPath.GetDirectoryName(IOPath.GetDirectoryName(GetProjectManifestPath())),
                    out fingerprint);
            }

            /// <summary>取得共享锁后再次比对包清单及职责，避免在卸载计划与落盘之间重启制作入口。</summary>
            private static string SaveUninstall(string name, string manifestPath, string lockPath, ManifestData manifest,
                string original, string packageFingerprint, string exitFingerprint)
            {
                IDisposable lease = null;
                if (name == c_StudioPackageName)
                {
                    if (IOPath.GetFullPath(manifestPath) != GetProjectManifestPath()) return "当前工程已变化，请重新计划。";
                    string issue = AgentSkills.TryLockStudioExit(IOPath.GetDirectoryName(IOPath.GetDirectoryName(GetProjectManifestPath())),
                        exitFingerprint, out lease);
                    if (issue != null) return issue;
                }
                using (lease)
                {
                    if (ComputePackageStateFingerprint(manifestPath, lockPath) != packageFingerprint)
                        return "卸载前项目包已变化，请重新计划。";
                    SaveManifestSnapshot(manifestPath, manifest, original, packageFingerprint);
                }
                return null;
            }

            /// <summary>卸载计划与窗口共用反向依赖检查，缺少解析图不能按空图处理。</summary>
            internal static string UninstallIssue(string name, ManifestData manifest, PackagesLockData locked, List<string> consumers)
            {
                if (manifest?.dependencies == null || !manifest.dependencies.TryGetValue(name, out string direct) ||
                    string.IsNullOrEmpty(direct)) return "只能卸载项目直接安装的包。";
                if (locked?.dependencies == null || !locked.dependencies.TryGetValue(name, out var current) ||
                    current == null || current.depth != 0 || locked.dependencies.Values.Any(item => item == null))
                    return "无法确认直接依赖及解析结果，请等待包解析完成后刷新。";
                consumers.AddRange(CollectLockConsumers(locked, name));
                return consumers.Count == 0 ? null : "以下包仍在使用目标包，无法卸载。" + string.Join("、", consumers);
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
                UninstallPackageCore(manifestPath, registryUrl, entry, registryUrlsNeededByOthers, null);
            }

            /// <summary>窗口弹窗前固定清单、包锁和所选行。取消不提交，同版本换源或重新注册也须重新确认。</summary>
            internal static bool ConfirmWindowUninstall(string manifestPath, PackageDisplayEntry entry, Func<bool> confirm,
                out string fingerprint)
            {
                string lockPath = IOPath.Combine(IOPath.GetDirectoryName(manifestPath), "packages-lock.json");
                string name = entry.Name;
                string version = entry.LocalVersion;
                string generation = StudioGeneration;
                fingerprint = ComputePackageStateFingerprint(manifestPath, lockPath);
                if (!confirm()) return false;
                if (IsInstallBusy || !CanRequestUninstall(entry) || entry.Name != name || entry.LocalVersion != version ||
                    (name == c_StudioPackageName && StudioGeneration != generation) ||
                    ComputePackageStateFingerprint(manifestPath, lockPath) != fingerprint)
                    throw new InvalidOperationException("确认期间包状态已变化，未卸载。请刷新列表后重新确认。");
                return true;
            }

            /// <summary>窗口传入确认回调，原有直接调用不弹窗。确认期间不持锁，写入时复核弹窗前的项目选择和包状态。</summary>
            internal static void UninstallPackageCore(string manifestPath, string registryUrl, PackageDisplayEntry entry,
                ISet<string> registryUrlsNeededByOthers, Func<bool> confirm)
            {
                if (IsInstallBusy || !CanRequestUninstall(entry))
                    throw new InvalidOperationException("包状态尚未就绪或不是直接依赖，请刷新列表。");
                string issue = CheckStudioUninstall(entry.Name, manifestPath, out string exitFingerprint);
                if (issue != null) throw new InvalidOperationException(issue);
                string lockPath = IOPath.Combine(IOPath.GetDirectoryName(manifestPath), "packages-lock.json");
                string fingerprint;
                if (confirm == null)
                    fingerprint = ComputePackageStateFingerprint(manifestPath, lockPath);
                else if (!ConfirmWindowUninstall(manifestPath, entry, confirm, out fingerprint))
                    return;
                string original = File.ReadAllText(manifestPath);
                var manifest = Util.Json.Deserialize<ManifestData>(original);
                var locked = ReadPackagesLock(lockPath);
                issue = UninstallIssue(entry.Name, manifest, locked, new List<string>());
                if (issue != null) throw new InvalidOperationException(issue);
                var installed = ReadInstalledVersions();
                if (entry.Name == c_StudioPackageName)
                {
                    issue = StudioRemovalSourceIssue(manifest, locked, installed, entry.LocalVersion, registryUrl);
                    if (issue != null) throw new InvalidOperationException(issue);
                }
                else if (installed == null || !installed.TryGetValue(entry.Name, out string version) || version != entry.LocalVersion ||
                    ResolveInstalledVersion(entry.Name, locked.dependencies[entry.Name]) != version)
                    throw new InvalidOperationException("当前安装版本已变化，请刷新列表后重新选择。");
                ApplyUninstallManifestChanges(manifest, registryUrl, entry, registryUrlsNeededByOthers, true);
                issue = SaveUninstall(entry.Name, manifestPath, lockPath, manifest, original, fingerprint, exitFingerprint);
                if (issue != null) throw new InvalidOperationException(issue);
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

            /// <summary>将仓库、完整包名和目标版本绑定为日志标识。只折叠末尾斜杠，不把地址写入文件名或会话。</summary>
            internal static string ChangelogKey(string registryUrl, string packageName, string version)
            {
                if (string.IsNullOrWhiteSpace(registryUrl) || string.IsNullOrWhiteSpace(packageName) ||
                    string.IsNullOrWhiteSpace(version)) return null;
                string source = registryUrl.TrimEnd('/');
                if (source.Length == 0 || source.Contains('\n') || packageName.Contains('\n') || version.Contains('\n')) return null;
                using var hash = System.Security.Cryptography.SHA256.Create();
                byte[] bytes = System.Text.Encoding.UTF8.GetBytes(source + "\n" + packageName + "\n" + version);
                return BitConverter.ToString(hash.ComputeHash(bytes)).Replace("-", "").ToLowerInvariant();
            }

            /// <summary>
            /// 异步获取指定仓库与包版本的更新日志，优先命中本地缓存。旧缓存没有来源信息，保留但不复用。
            /// 缓存缺失时从 Verdaccio 下载 tarball 解出 CHANGELOG.md 并缓存。
            /// </summary>
            /// <param name="registryUrl">Verdaccio 仓库根地址。</param>
            /// <param name="packageName">UPM 包名。</param>
            /// <param name="version">目标版本号。</param>
            /// <param name="token">取消令牌。</param>
            /// <returns>缓存后的 CHANGELOG.md 绝对路径；失败返回 null。</returns>
            public static async Task<string> FetchChangelogAsync(string registryUrl, string packageName, string version, CancellationToken token)
            {
                if (IsReleaseCandidate(version) && !await CanViewReleaseCandidatesAsync(token)) return null;
                string key = ChangelogKey(registryUrl, packageName, version);
                if (key == null || token.IsCancellationRequested) return null;
                string projectRoot = Util.SysIO.Path.GetFullPath(Util.SysIO.Path.Combine(Application.dataPath, ".."));
                string cacheDir = Util.SysIO.Path.Combine(projectRoot, c_ChangelogCacheRelDir, "by-source");
                string cachePath = Util.SysIO.Path.Combine(cacheDir, key + ".md");

                if (Util.SysIO.File.Exists(cachePath))
                {
                    return cachePath;
                }

                string pkgBaseName = packageName.Contains("/") ? packageName.Substring(packageName.LastIndexOf('/') + 1) : packageName;
                string tarballUrl = registryUrl.TrimEnd('/') + "/" + packageName + "/-/" + pkgBaseName + "-" + version + ".tgz";
                string tarballsDir = Util.SysIO.Path.Combine(projectRoot, c_TarballCacheRelDir);
                // 两个窗口可以同时查看同名包。每次只清理本次下载和解压的临时文件。
                string request = Guid.NewGuid().ToString("N");
                string tarballPath = Util.SysIO.Path.Combine(tarballsDir, request + ".tgz");
                string extractDir = Util.SysIO.Path.Combine(tarballsDir, "extract-" + request);

                try
                {
                    Util.SysIO.Directory.CreateIfNotExist(tarballsDir);

                    using HttpResponseMessage response = await s_ChangelogHttpClient.GetAsync(tarballUrl, token);
                    if (!response.IsSuccessStatusCode)
                    {
                        Log.Warning(LogTag.Editor, "PlugPals.FetchChangelogAsync 下载更新日志失败 [{0}]: {1}@{2}", (int)response.StatusCode, packageName, version);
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

                    token.ThrowIfCancellationRequested();
                    Util.SysIO.Directory.CreateIfNotExist(cacheDir);
                    // 同一来源已由另一个请求完成时，直接使用先到达的完整文件。
                    try { File.Move(extractedChangelog, cachePath); }
                    catch (System.IO.IOException) when (File.Exists(cachePath)) { }
                    return !IsReleaseCandidate(version) || await CanViewReleaseCandidatesAsync(token) ? cachePath : null;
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
