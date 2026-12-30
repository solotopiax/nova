/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  EditorUtil.PlugPals.Methods.cs
 * author:    taoye
 * created:   2026/4/21
 * descrip:   PlugPals 工具 —— 私有实现方法
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Net.Http;
using System.Threading;
using System.Threading.Tasks;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;
using NovaFramework.Runtime;
using UnityEngine;

namespace NovaFramework.Editor
{
    public static partial class EditorUtil
    {
        public static partial class PlugPals
        {
            /// <summary>只检查清单本身的只读属性，不修改版本管理或用户设置的文件权限。</summary>
            private static void CheckManifestWritable(string path)
            {
                if ((File.GetAttributes(path) & FileAttributes.ReadOnly) != 0)
                    throw new InvalidOperationException("Packages/manifest.json 为只读。请先签出文件或取消只读，再刷新列表重试。");
            }

            /// <summary>只接受系统错误码及其 Win32 HRESULT 表示，不按本地化异常文本或任意低位猜测原因。</summary>
            private static int ManifestFileErrorCode(Exception error)
            {
                int value = error.HResult;
                return (uint)value >> 16 == 0x8007 ? value & 0xffff : value;
            }

            /// <summary>共享冲突、文件锁冲突和无法移除旧文件可能是暂时的，其他错误立即交给调用方。</summary>
            private static bool CanRetryManifestWrite(IOException error) =>
                ManifestFileErrorCode(error) is 32 or 33 or 1175;

            /// <summary>
            /// 每次替换都核对首次读取的原文，等待后重新检查只读属性和安装、卸载时的锁文件。
            /// 同步提交最多额外等待 20、40、80 毫秒。失败时绝不删除原件或退回直接覆盖。
            /// </summary>
            private static void ReplaceManifestWithRetry(string temporary, string path, string original,
                string packageFingerprint, Action<string, string, string> replaceFile)
            {
                const int maxRetries = 3;
                for (int retry = 0; ; retry++)
                {
                    try
                    {
                        if (retry > 0)
                        {
                            CheckManifestWritable(path);
                            if (packageFingerprint != null && ComputePackageStateFingerprint(path,
                                System.IO.Path.Combine(System.IO.Path.GetDirectoryName(path), "packages-lock.json")) != packageFingerprint)
                                throw new InvalidOperationException("项目包清单或锁文件已变化，请刷新列表后重新确认。");
                        }
                        if (File.ReadAllText(path) != original)
                            throw new InvalidOperationException("项目包清单已变化，请刷新列表后重新确认。");
                        replaceFile(temporary, path, null);
                        return;
                    }
                    catch (IOException e) when (CanRetryManifestWrite(e))
                    {
                        if (retry == maxRetries)
                        {
                            string reason = ManifestFileErrorCode(e) == 1175
                                ? "系统无法移除旧清单，请检查文件占用和删除权限。"
                                : "文件仍被占用，请关闭占用它的程序后重试。";
                            throw new InvalidOperationException(
                                $"Packages/manifest.json 重试 {maxRetries} 次后仍无法保存（错误 {ManifestFileErrorCode(e)}）。{reason}", e);
                        }
                        Thread.Sleep(20 << retry);
                    }
                }
            }

            /// <summary>窗口只展示操作建议，具体系统错误及完整路径保留在 Console。</summary>
            private static string DescribeManifestFailure(Exception error)
            {
                if (error is UnauthorizedAccessException || ManifestFileErrorCode(error) == 5)
                    return "保存 Packages/manifest.json 时访问被拒绝。请检查文件和 Packages 目录的写入、删除权限。";
                if (error is FileNotFoundException || error is DirectoryNotFoundException)
                    return "保存 Packages/manifest.json 时找不到文件或目录。请检查项目清单并刷新列表。";
                if (ManifestFileErrorCode(error) is 39 or 112)
                    return "保存 Packages/manifest.json 时磁盘空间不足。请释放空间后重试。";
                return $"无法保存 Packages/manifest.json（错误 0x{error.HResult:X8}）。请查看 Console 中的系统错误。";
            }

            /// <summary>
            /// 为已展示且缺少有效发布时间的条目补查元数据；仅更新时间字段，不重建安装状态或依赖数据。
            /// 已有时间的条目不发起请求，单仓库最多并发四次；调用方负责取消过期批次及刷新界面。
            /// </summary>
            /// <param name="registryUrl">生成这些条目时使用的仓库地址，不使用尚未保存的地址输入。</param>
            /// <param name="entries">本轮已展示的条目实例。</param>
            /// <param name="token">刷新或关闭窗口时取消的批次令牌。</param>
            /// <param name="onUpdated">单个条目的时间补齐后调用；不应在回调中修改包操作状态。</param>
            internal static async Task RefreshDisplayEntryReleaseTimesAsync(string registryUrl, IReadOnlyList<PackageDisplayEntry> entries, CancellationToken token, Action onUpdated)
            {
                if (entries == null || string.IsNullOrEmpty(registryUrl))
                {
                    return;
                }

                token.ThrowIfCancellationRequested();
                using var concurrency = new SemaphoreSlim(4);
                await Task.WhenAll(entries
                    .Where(entry => entry != null && !string.IsNullOrEmpty(entry.Name) && !string.IsNullOrEmpty(entry.LatestVersion)
                        && NormalizeReleaseTime(entry.LatestReleaseTime) == null)
                    .Select(entry => RefreshDisplayEntryReleaseTimeAsync(entry, registryUrl, concurrency, token, onUpdated)));
            }

            /// <summary>
            /// 补齐单个条目精确最新版本的时间；请求期间条目身份或版本变化时废弃结果。
            /// </summary>
            /// <param name="entry">待补齐的条目，只允许更新其 LatestReleaseTime。</param>
            /// <param name="registryUrl">本轮列表所属仓库地址。</param>
            /// <param name="concurrency">当前仓库批次共用的并发限制。</param>
            /// <param name="token">本轮批次取消令牌。</param>
            /// <param name="onUpdated">有效时间写入后的界面刷新回调。</param>
            private static async Task RefreshDisplayEntryReleaseTimeAsync(PackageDisplayEntry entry, string registryUrl, SemaphoreSlim concurrency, CancellationToken token, Action onUpdated)
            {
                var package = new VerdaccioPackageInfo { Name = entry.Name, Version = entry.LatestVersion };
                await FetchPackageReleaseTimesAsync(package, registryUrl, concurrency, token);
                token.ThrowIfCancellationRequested();
                if (!string.Equals(entry.Name, package.Name, StringComparison.Ordinal)
                    || !string.Equals(entry.LatestVersion, package.Version, StringComparison.Ordinal))
                {
                    return;
                }

                string releaseTime = GetVersionReleaseTime(package, package.Version);
                if (releaseTime != null)
                {
                    entry.LatestReleaseTime = releaseTime;
                    onUpdated?.Invoke();
                }
            }

            /// <summary>
            /// 有限并发读取一个包的版本元数据；取消沿用调用方令牌，单包失败不影响列表。
            /// </summary>
            /// <param name="package">需要补充时间的远端包。</param>
            /// <param name="registryUrl">该包所属的仓库地址。</param>
            /// <param name="concurrency">当前仓库请求共用的并发限制。</param>
            /// <param name="token">窗口请求的取消令牌。</param>
            private static async Task FetchPackageReleaseTimesAsync(VerdaccioPackageInfo package, string registryUrl, SemaphoreSlim concurrency, CancellationToken token)
            {
                await concurrency.WaitAsync(token);
                try
                {
                    var metadata = await ReadPackageMetadataAsync(package.Name, registryUrl, token);
                    if (metadata != null) package.VersionReleaseTimes = ParsePackageReleaseTimes(metadata);
                }
                catch (OperationCanceledException) when (token.IsCancellationRequested)
                {
                    throw;
                }
                catch (Exception e)
                {
                    Log.Warning(LogTag.Editor, "PlugPals 发布时间读取失败 {0}: {1}", package.Name, e.Message);
                }
                finally
                {
                    concurrency.Release();
                }
            }

            /// <summary>从当前仓库读取同名包的完整版本信息，保留时间字符串的时区。</summary>
            private static async Task<JObject> ReadPackageMetadataAsync(string name, string registryUrl, CancellationToken token)
            {
                string url = registryUrl.TrimEnd('/') + "/" + Uri.EscapeDataString(name);
                using var request = new HttpRequestMessage(HttpMethod.Get, url);
                using var response = await s_HttpClient.SendAsync(request, token).ConfigureAwait(false);
                response.EnsureSuccessStatusCode();
                string json = await response.Content.ReadAsStringAsync().ConfigureAwait(false);
                token.ThrowIfCancellationRequested();
                var metadata = JsonConvert.DeserializeObject<JObject>(json,
                    new JsonSerializerSettings { DateParseHandling = DateParseHandling.None });
                return string.Equals((string)metadata?["name"], name, StringComparison.Ordinal) ? metadata : null;
            }

            /// <summary>
            /// 按版本提取发布时间：包内 nova.releaseTime 优先，旧包使用该版本的仓库上传时间。
            /// 不采用 modified、created 或其他版本的时间，避免把仓库维护时间误认为版本发布时间。
            /// </summary>
            /// <param name="metadata">单包的完整仓库元数据。</param>
            /// <returns>版本号到有效 UTC 时间的映射。</returns>
            private static Dictionary<string, string> ParsePackageReleaseTimes(JObject metadata)
            {
                var result = new Dictionary<string, string>(StringComparer.Ordinal);
                if (!(metadata?["versions"] is JObject versions))
                {
                    return result;
                }

                foreach (JProperty version in versions.Properties())
                {
                    string releaseTime = NormalizeReleaseTime((string)version.Value["nova"]?["releaseTime"])
                        ?? NormalizeReleaseTime((string)metadata["time"]?[version.Name]);
                    if (releaseTime != null)
                    {
                        result[version.Name] = releaseTime;
                    }
                }
                return result;
            }

            /// <summary>
            /// 读取指定版本的时间；只有确为远端最新版本时才使用列表中的最新包元数据。
            /// </summary>
            /// <param name="package">当前仓库中的远端包。</param>
            /// <param name="version">需要查询的精确版本号。</param>
            /// <returns>有效 UTC 时间，无法确定时为空。</returns>
            private static string GetVersionReleaseTime(VerdaccioPackageInfo package, string version)
            {
                if (string.IsNullOrEmpty(version))
                {
                    return null;
                }
                if (string.Equals(package.Version, version, StringComparison.Ordinal))
                {
                    string recorded = NormalizeReleaseTime(package.Nova?.releaseTime);
                    if (recorded != null)
                    {
                        return recorded;
                    }
                }
                return package.VersionReleaseTimes != null && package.VersionReleaseTimes.TryGetValue(version, out string time)
                    ? NormalizeReleaseTime(time) : null;
            }

            /// <summary>
            /// 校验带时区、精确到秒的 ISO 8601 时间，并统一转换为 UTC，拒绝只有日期的伪时间。
            /// </summary>
            /// <param name="value">包内记录或仓库返回的时间字符串。</param>
            /// <returns>规范 UTC 字符串，无效时为空。</returns>
            private static string NormalizeReleaseTime(string value)
            {
                string[] formats = { "yyyy-MM-dd'T'HH:mm:ss'Z'", "yyyy-MM-dd'T'HH:mm:ss.FFFFFFF'Z'",
                    "yyyy-MM-dd'T'HH:mm:sszzz", "yyyy-MM-dd'T'HH:mm:ss.FFFFFFFzzz" };
                return DateTimeOffset.TryParseExact(value, formats, CultureInfo.InvariantCulture,
                    DateTimeStyles.AssumeUniversal | DateTimeStyles.AdjustToUniversal, out DateTimeOffset time)
                    ? time.ToString("yyyy-MM-dd'T'HH:mm:ss'Z'", CultureInfo.InvariantCulture) : null;
            }

            /// <summary>
            /// 把 manifest 中可验证的 file: 直连开发包补入实际安装版本。
            /// Unity 不一定把位于 Assets 下的本地包返回给 GetAllRegisteredPackages，因此需独立校验其真实目录与 package.json。
            /// </summary>
            /// <param name="versions">待补充的实际安装版本字典。</param>
            private static void AddManifestLocalPackageVersions(IDictionary<string, string> versions)
            {
                if (versions == null)
                {
                    return;
                }

                string packagesDirectory = Util.SysIO.Path.GetFullPath(
                    Util.SysIO.Path.Combine(Application.dataPath, "../", "Packages"));
                string manifestPath = Util.SysIO.Path.Combine(packagesDirectory, "manifest.json");
                ManifestData manifest = ReadManifest(manifestPath);
                if (manifest?.dependencies == null)
                {
                    return;
                }

                foreach (KeyValuePair<string, string> dependency in manifest.dependencies)
                {
                    if (dependency.Key == c_StudioPackageName || string.IsNullOrEmpty(dependency.Value) ||
                        !dependency.Value.StartsWith("file:", StringComparison.Ordinal))
                    {
                        continue;
                    }

                    string localReference = dependency.Value.Substring("file:".Length);
                    string resolvedPath = Util.SysIO.Path.GetFullPath(
                        Util.SysIO.Path.Combine(packagesDirectory, localReference));
                    if (TryReadResolvedPackageVersion(dependency.Key, resolvedPath, out string version))
                    {
                        versions[dependency.Key] = version;
                    }
                }
            }

            /// <summary>
            /// 校验 Unity 注册包的 resolvedPath，并从实际 package.json 读取包名与版本。
            /// 只有目录、元数据和包名全部匹配时才视为真实安装成功。
            /// </summary>
            /// <param name="expectedPackageName">Unity 注册表中的包名。</param>
            /// <param name="resolvedPath">Unity 返回的包实际解析路径。</param>
            /// <param name="version">成功时返回 package.json 中的实际版本。</param>
            /// <returns>包实际落盘且元数据有效时返回 true。</returns>
            private static bool TryReadResolvedPackageVersion(string expectedPackageName, string resolvedPath, out string version)
            {
                version = null;
                if (string.IsNullOrEmpty(expectedPackageName) || string.IsNullOrEmpty(resolvedPath) ||
                    !Util.SysIO.Directory.Exists(resolvedPath))
                {
                    return false;
                }

                string packageJsonPath = Util.SysIO.Path.Combine(resolvedPath, "package.json");
                if (!Util.SysIO.File.Exists(packageJsonPath))
                {
                    return false;
                }

                try
                {
                    string json = Util.SysIO.File.ReadAllTextSync(packageJsonPath);
                    PackageJsonData packageJson = Util.Json.Deserialize<PackageJsonData>(json);
                    if (packageJson == null ||
                        !string.Equals(packageJson.name, expectedPackageName, StringComparison.Ordinal) ||
                        string.IsNullOrEmpty(packageJson.version))
                    {
                        return false;
                    }

                    version = packageJson.version;
                    return true;
                }
                catch (Exception e)
                {
                    Log.Warning(LogTag.Editor, "PlugPals.TryReadResolvedPackageVersion 读取包元数据失败 {0}: {1}", packageJsonPath, e.Message);
                    return false;
                }
            }

            /// <summary>
            /// 根据 packages-lock.json 条目的来源类型解析版本号；local/embedded 的 file: 引用校验对应包的名称与版本。
            /// </summary>
            /// <param name="packageName">包名。</param>
            /// <param name="entry">lock 文件条目。</param>
            /// <returns>实际版本号字符串，无法解析返回 null。</returns>
            private static string ResolveEntryVersion(string packageName, PackagesLockEntry entry)
            {
                if ((entry.source == "local" || entry.source == "embedded") &&
                    entry.version.StartsWith("file:", StringComparison.Ordinal))
                {
                    string relativePath = entry.version.Substring(5);
                    string packagesDir = Util.SysIO.Path.Combine(Application.dataPath, "../", "Packages");
                    string resolvedPath = Util.SysIO.Path.GetFullPath(Util.SysIO.Path.Combine(packagesDir, relativePath));
                    return TryReadResolvedPackageVersion(packageName, resolvedPath, out string version) ? version : null;
                }

                if (entry.source == "git")
                {
                    if (packageName == c_StudioPackageName)
                    {
                        var installed = ReadInstalledVersions();
                        return installed != null && installed.TryGetValue(packageName, out string actual) ? actual : null;
                    }
                    return GetCachedPackageVersion(packageName);
                }

                // registry / builtin 等已记录版本号的来源直接返回。
                return entry.version;
            }

            /// <summary>
            /// 从 Library/PackageCache 中读取指定包的实际安装版本（适用于 git/http 引用）。
            /// </summary>
            /// <param name="packageName">包名。</param>
            /// <returns>实际版本号，未找到返回 null。</returns>
            private static string GetCachedPackageVersion(string packageName)
            {
                string cacheDir = Util.SysIO.Path.Combine(Application.dataPath, "../", "Library/PackageCache");
                string fullCacheDir = Util.SysIO.Path.GetFullPath(cacheDir);

                if (!Util.SysIO.Directory.Exists(fullCacheDir))
                {
                    return null;
                }

                try
                {
                    string[] dirs = Util.SysIO.Directory.GetDirectories(fullCacheDir, packageName + "@*", System.IO.SearchOption.TopDirectoryOnly);
                    if (dirs.Length == 0)
                    {
                        return null;
                    }

                    string packageJsonPath = Util.SysIO.Path.Combine(dirs[0], "package.json");
                    if (Util.SysIO.File.Exists(packageJsonPath))
                    {
                        string json = Util.SysIO.File.ReadAllTextSync(packageJsonPath);
                        LocalPackageJson pkgJson = Util.Json.Deserialize<LocalPackageJson>(json);
                        return pkgJson?.version;
                    }
                }
                catch (Exception e)
                {
                    Log.Warning(LogTag.Editor, "PlugPals.GetCachedPackageVersion 读取缓存包版本失败: {0}", e.Message);
                }

                return null;
            }

            /// <summary>
            /// 联合 lock 来源与 manifest 引用判断非仓库包；内嵌包即使覆盖了仓库版本声明也不能作为仓库包升级。
            /// </summary>
            /// <param name="packageName">包名。</param>
            /// <param name="manifest">manifest 数据。</param>
            /// <param name="lockEntry">当前包的 lock 条目，可为空。</param>
            /// <returns>若为 local/git/embedded 来源或 git/http/file: 引用返回 true。</returns>
            private static bool IsNonRegistryReference(string packageName, ManifestData manifest, PackagesLockEntry lockEntry)
            {
                if (lockEntry != null &&
                    (lockEntry.source == "local" || lockEntry.source == "git" || lockEntry.source == "embedded"))
                {
                    return true;
                }

                if (manifest?.dependencies == null || !manifest.dependencies.TryGetValue(packageName, out string value))
                {
                    return false;
                }

                if (string.IsNullOrEmpty(value))
                {
                    return false;
                }

                return value.StartsWith("file:") || value.StartsWith("http") || value.StartsWith("git");
            }

            /// <summary>
            /// 比较两个 SemVer 版本号，返回正数表示 a > b，0 表示相等，负数表示 a < b。
            /// pre-release 后缀（如 -rc1）视为小于无后缀的同版本号；解析失败走字符串 Ordinal 兜底。
            /// </summary>
            /// <param name="a">版本号 a。</param>
            /// <param name="b">版本号 b。</param>
            /// <returns>比较结果（正数/0/负数）。</returns>
            internal static int CompareSemVer(string a, string b)
            {
                if (string.IsNullOrEmpty(a) && string.IsNullOrEmpty(b))
                {
                    return 0;
                }

                if (string.IsNullOrEmpty(a))
                {
                    return -1;
                }

                if (string.IsNullOrEmpty(b))
                {
                    return 1;
                }

                // 与重要更新共用完整 SemVer 顺序，例如 rc.2 < rc.10 < 正式版。旧式短版本走原逻辑。
                if (a.Contains('-') || b.Contains('-') || a.Contains('+') || b.Contains('+'))
                {
                    try { return ImportantUpdates.CompareReleaseVersions(a, b); }
                    catch (FormatException) { /* 旧目录允许非三段式版本。 */ }
                }

                string coreA = StripPreRelease(a, out bool hasPreA);
                string coreB = StripPreRelease(b, out bool hasPreB);

                int[] partsA = ParseVersionParts(coreA);
                int[] partsB = ParseVersionParts(coreB);

                if (partsA == null || partsB == null)
                {
                    return string.Compare(a, b, StringComparison.Ordinal);
                }

                int len = Math.Max(partsA.Length, partsB.Length);
                for (int i = 0; i < len; i++)
                {
                    int va = i < partsA.Length ? partsA[i] : 0;
                    int vb = i < partsB.Length ? partsB[i] : 0;
                    if (va != vb)
                    {
                        return va.CompareTo(vb);
                    }
                }

                if (hasPreA && !hasPreB)
                {
                    return -1;
                }

                if (!hasPreA && hasPreB)
                {
                    return 1;
                }

                return 0;
            }

            /// <summary>
            /// 从版本字符串中剥离 pre-release 后缀，返回核心版本号。
            /// </summary>
            /// <param name="version">原始版本字符串。</param>
            /// <param name="hasPreRelease">是否包含 pre-release 后缀。</param>
            /// <returns>核心版本号字符串（major.minor.patch）。</returns>
            private static string StripPreRelease(string version, out bool hasPreRelease)
            {
                int idx = version.IndexOf('-');
                if (idx >= 0)
                {
                    hasPreRelease = true;
                    return version.Substring(0, idx);
                }

                hasPreRelease = false;
                return version;
            }

            /// <summary>
            /// 将 major.minor.patch 格式字符串解析为整数数组。
            /// </summary>
            /// <param name="core">核心版本字符串。</param>
            /// <returns>整数数组，解析失败返回 null。</returns>
            private static int[] ParseVersionParts(string core)
            {
                string[] segments = core.Split('.');
                int[] parts = new int[segments.Length];
                for (int i = 0; i < segments.Length; i++)
                {
                    if (!int.TryParse(segments[i], out parts[i]))
                    {
                        return null;
                    }
                }

                return parts;
            }

            /// <summary>
            /// 调用系统 tar 解压 tarball，仅提取指定单个文件路径（如 package/CHANGELOG.md）。
            /// 超时 15 秒；tar 退非零或目标文件不存在均返回 false。
            /// </summary>
            /// <param name="tarballPath">tarball 绝对路径。</param>
            /// <param name="extractDir">解压输出目录绝对路径。</param>
            /// <param name="entryPath">tarball 内目标文件路径（如 package/CHANGELOG.md）。</param>
            /// <returns>解压成功且目标文件存在返回 true，否则 false。</returns>
            private static bool RunTarExtract(string tarballPath, string extractDir, string entryPath)
            {
                ProcessStartInfo psi = new ProcessStartInfo
                {
                    FileName = "tar",
                    Arguments = "-xzf \"" + tarballPath + "\" -C \"" + extractDir + "\" " + entryPath,
                    UseShellExecute = false,
                    RedirectStandardOutput = true,
                    RedirectStandardError = true,
                    CreateNoWindow = true
                };

                try
                {
                    using (Process process = Process.Start(psi))
                    {
                        string stderr = process.StandardError.ReadToEnd();
                        bool exited = process.WaitForExit(15000);
                        if (!exited)
                        {
                            try { process.Kill(); } catch (InvalidOperationException) { }
                            Log.Warning(LogTag.Editor, "PlugPals.RunTarExtract 超时 Kill: {0}", tarballPath);
                            return false;
                        }

                        if (process.ExitCode != 0)
                        {
                            if (!string.IsNullOrEmpty(stderr))
                            {
                                Log.Warning(LogTag.Editor, "PlugPals.RunTarExtract tar stderr: {0}", stderr);
                            }
                            return false;
                        }
                    }

                    return true;
                }
                catch (Exception e)
                {
                    Log.Warning(LogTag.Editor, "PlugPals.RunTarExtract 启动 tar 进程失败: {0}", e.Message);
                    return false;
                }
            }

            /// <summary>
            /// 从包名中提取作用域（前两段），例如 com.solotopia.nova.framework 返回 com.solotopia。
            /// </summary>
            /// <param name="packageName">完整包名。</param>
            /// <returns>作用域字符串。</returns>
            private static string ExtractScope(string packageName)
            {
                if (packageName == c_StudioPackageName)
                    return packageName;
                if (string.IsNullOrEmpty(packageName))
                {
                    return packageName;
                }

                string[] parts = packageName.Split('.');
                if (parts.Length >= 2)
                {
                    return parts[0] + "." + parts[1];
                }

                return packageName;
            }

            /// <summary>
            /// 确保 manifest 中存在当前包所需的 ScopedRegistry 配置。
            /// </summary>
            /// <param name="manifest">manifest 数据。</param>
            /// <param name="registryUrl">仓库地址。</param>
            /// <param name="registryName">仓库名称。</param>
            /// <param name="packageName">包名。</param>
            private static void EnsureScopedRegistry(ManifestData manifest, string registryUrl, string registryName, string packageName)
            {
                if (manifest.scopedRegistries == null)
                {
                    manifest.scopedRegistries = new List<ScopedRegistry>();
                }

                ScopedRegistry registry = manifest.scopedRegistries.FirstOrDefault(r => r.url == registryUrl);
                if (registry == null)
                {
                    registry = new ScopedRegistry
                    {
                        name = registryName,
                        url = registryUrl,
                        scopes = new List<string>()
                    };
                    manifest.scopedRegistries.Add(registry);
                }

                if (registry.scopes == null)
                {
                    registry.scopes = new List<string>();
                }

                string scope = ExtractScope(packageName);
                if (!registry.scopes.Contains(scope))
                {
                    registry.scopes.Add(scope);
                }
            }

            /// <summary>
            /// 清理 ScopedRegistry 中不再使用的 scope，移除空的 registry。
            /// </summary>
            /// <param name="manifest">manifest 数据。</param>
            /// <param name="registryUrl">仓库地址。</param>
            private static void CleanupScopedRegistry(ManifestData manifest, string registryUrl)
            {
                if (manifest.scopedRegistries == null)
                {
                    return;
                }

                ScopedRegistry registry = manifest.scopedRegistries.FirstOrDefault(r => r.url == registryUrl);
                if (registry == null)
                {
                    return;
                }

                var usedScopes = new HashSet<string>();
                if (manifest.dependencies != null)
                {
                    foreach (string packageName in manifest.dependencies.Keys)
                    {
                        usedScopes.Add(ExtractScope(packageName));
                        if ((packageName == c_StudioPackageName || packageName == c_FrameworkPackageName) && registry.scopes != null)
                            usedScopes.UnionWith(registry.scopes.Where(scope => MatchesPackageScope(scope, packageName)));
                    }
                }

                if (registry.scopes != null)
                {
                    registry.scopes.RemoveAll(scope => !usedScopes.Contains(scope));
                }

                if (registry.scopes == null || registry.scopes.Count == 0)
                {
                    manifest.scopedRegistries.Remove(registry);
                }

                if (manifest.scopedRegistries.Count == 0)
                {
                    manifest.scopedRegistries = null;
                }
            }

            /// <summary>
            /// 按 url 将包自带声明的 ScopedRegistry upsert 到 manifest：
            /// 不存在则整条新增（scopes 深拷贝避免与声明源共享引用）；
            /// 已存在则仅替换该条 name 与 scopes（完全覆盖），不触碰其它 registry。
            /// </summary>
            /// <param name="manifest">manifest 数据。</param>
            /// <param name="declared">包 nova.scopedRegistries 中声明的仓库条目。</param>
            internal static void UpsertDeclaredScopedRegistry(ManifestData manifest, ScopedRegistry declared)
            {
                if (manifest == null || declared == null || string.IsNullOrEmpty(declared.url))
                {
                    return;
                }

                if (manifest.scopedRegistries == null)
                {
                    manifest.scopedRegistries = new List<ScopedRegistry>();
                }

                List<string> scopesCopy = declared.scopes != null ? new List<string>(declared.scopes) : new List<string>();

                ScopedRegistry existing = manifest.scopedRegistries.FirstOrDefault(r => r.url == declared.url);
                if (existing == null)
                {
                    manifest.scopedRegistries.Add(new ScopedRegistry
                    {
                        name = declared.name,
                        url = declared.url,
                        scopes = scopesCopy
                    });
                    return;
                }

                existing.name = declared.name;
                existing.scopes = scopesCopy;
            }

            /// <summary>
            /// 按 url 从 manifest 移除整条 ScopedRegistry；移除后列表为空则置 null。
            /// </summary>
            /// <param name="manifest">manifest 数据。</param>
            /// <param name="url">要移除的仓库 url。</param>
            internal static void RemoveDeclaredScopedRegistryByUrl(ManifestData manifest, string url)
            {
                if (manifest?.scopedRegistries == null || string.IsNullOrEmpty(url))
                {
                    return;
                }

                manifest.scopedRegistries.RemoveAll(r => r.url == url);

                if (manifest.scopedRegistries.Count == 0)
                {
                    manifest.scopedRegistries = null;
                }
            }

            /// <summary>
            /// 收集「除待卸载包外、其它已安装包」通过 nova.scopedRegistries 声明的仓库 url 集合。
            /// 卸载时若待移除的 registry url 命中此集合，说明仍有其它已装包共用该私有仓库，应保留不删，避免误伤。
            /// 仅统计已安装条目（LocalVersion 非空）；待卸载包自身及其同名副本（外网/内部云）一律排除。
            /// </summary>
            /// <param name="allEntries">全部远程包条目（外网 + 内部云），含本地安装态与 nova 声明。</param>
            /// <param name="uninstallingPackageName">正在卸载的包名。</param>
            /// <returns>仍被其它已安装包需要的 registry url 集合。</returns>
            internal static HashSet<string> CollectRegistryUrlsDeclaredByOtherInstalled(
                IEnumerable<PackageDisplayEntry> allEntries,
                string uninstallingPackageName)
            {
                var urls = new HashSet<string>(StringComparer.Ordinal);
                if (allEntries == null)
                {
                    return urls;
                }

                foreach (PackageDisplayEntry entry in allEntries)
                {
                    if (entry == null ||
                        entry.Name == uninstallingPackageName ||
                        string.IsNullOrEmpty(entry.LocalVersion) ||
                        entry.Nova?.scopedRegistries == null)
                    {
                        continue;
                    }

                    foreach (ScopedRegistry registry in entry.Nova.scopedRegistries)
                    {
                        if (registry != null && !string.IsNullOrEmpty(registry.url))
                        {
                            urls.Add(registry.url);
                        }
                    }
                }

                return urls;
            }

            /// <summary>
            /// 收集待装包 dependencies 中被其自身 nova.scopedRegistries 声明 scope 覆盖的依赖（依赖名 -> 版本）。
            /// 这些依赖由声明的私有仓库提供；当前安装流程保持其为主包 package.json 的传递依赖，
            /// 本方法仅用于卸载时兼容清理旧版 PlugPals 曾写入 manifest.dependencies 顶层的残留。
            /// </summary>
            /// <param name="entry">待装/待卸载包条目。</param>
            /// <returns>被声明 scope 覆盖的依赖（依赖名 -> 版本）。</returns>
            internal static Dictionary<string, string> CollectDeclaredRegistryDependencies(PackageDisplayEntry entry)
            {
                var result = new Dictionary<string, string>(StringComparer.Ordinal);
                if (entry?.Dependencies == null || entry.Nova?.scopedRegistries == null)
                {
                    return result;
                }

                foreach (KeyValuePair<string, string> dependency in entry.Dependencies)
                {
                    if (!string.IsNullOrEmpty(dependency.Key) && IsCoveredByDeclaredRegistries(dependency.Key, entry.Nova))
                    {
                        result[dependency.Key] = dependency.Value;
                    }
                }

                return result;
            }
        }
    }
}
