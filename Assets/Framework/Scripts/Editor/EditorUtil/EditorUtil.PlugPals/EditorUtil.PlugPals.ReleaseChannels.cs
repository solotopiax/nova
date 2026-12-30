/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  EditorUtil.PlugPals.ReleaseChannels.cs
 * author:    taoye
 * created:   2026/12/30
 * descrip:   单仓库版本选择。身份只用于本机展示和操作复核，不发给仓库。
 ***************************************************************/

using System;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using Newtonsoft.Json.Linq;
using UnityEngine;

namespace NovaFramework.Editor
{
    public static partial class EditorUtil
    {
        public static partial class PlugPals
        {
            /// <summary>隐藏范围比可发布格式宽，旧式 -rc、-rc1 或损坏的 -rc.* 都不能落入普通列表。</summary>
            internal static bool IsReleaseCandidate(string version) =>
                version?.IndexOf("-rc", StringComparison.OrdinalIgnoreCase) >= 0 ||
                string.Equals(version?.Trim(), "rc", StringComparison.OrdinalIgnoreCase);

            /// <summary>迁移只接受严格升序的正式版或规范 RC。版本先后与候选版的可见权限分别校验。</summary>
            internal static bool IsNewerFrameworkRelease(string current, string previous) =>
                IsStudioVersion(previous) && !previous.Contains("-") &&
                IsStudioVersion(current) && (!current.Contains("-") || IsReleaseCandidate(current)) &&
                CompareSemVer(current, previous) > 0;

            /// <summary>只精确匹配当前工程生效的 Git 署名，不采用邮箱、系统账户或模糊匹配。</summary>
            internal static bool IsReleaseDeveloper(string name) => name == "taoye" || name == "yingzheng";

            /// <summary>写入或使用旧计划前即时复核。不要在界面绘制循环中调用。</summary>
            internal static bool CanViewReleaseCandidates() =>
                CheckReleaseIdentity(Path.GetDirectoryName(Application.dataPath), CancellationToken.None);

            /// <summary>主线程捕获当前工程路径，在后台限时读取署名。</summary>
            internal static Task<bool> CanViewReleaseCandidatesAsync(CancellationToken token = default)
            {
                string project = Path.GetDirectoryName(Application.dataPath);
                return Task.Run(() => CheckReleaseIdentity(project, token), token);
            }

            /// <summary>查询失败时仅允许普通版本，调用方取消不转换为成功。</summary>
            internal static bool CheckReleaseIdentity(string project, CancellationToken token)
            {
                if (string.IsNullOrEmpty(project)) return false;
                try { return IsReleaseDeveloper(ProcessRunner.ReadExactGitUserName(project, token)); }
                catch (OperationCanceledException) when (token.IsCancellationRequested) { throw; }
                catch (Exception) { return false; }
            }

            /// <summary>保留原有非 RC 版本，排除以候选版为直接依赖的正式包。</summary>
            private static bool IsOrdinaryRelease(VerdaccioPackageInfo package) =>
                !string.IsNullOrEmpty(package?.Name) && !string.IsNullOrEmpty(package.Version) &&
                !IsReleaseCandidate(package.Version) && !HasReleaseCandidateDependency(package.Dependencies);

            /// <summary>只选择同名、版本键与正文一致的完整记录。标签回退或移除后，不从历史版本复活旧候选。</summary>
            internal static VerdaccioPackageInfo SelectChannelPackage(VerdaccioPackageInfo row, JObject metadata, bool developer)
            {
                VerdaccioPackageInfo normal = IsOrdinaryRelease(row) ? row : null;
                if (string.IsNullOrEmpty(row?.Name) || metadata?["name"]?.Type != JTokenType.String ||
                    (string)metadata["name"] != row.Name || !(metadata["versions"] is JObject versions) ||
                    !(metadata["dist-tags"] is JObject tags)) return normal;

                // 标签、版本键、包名和正文的版本号须完全对应。
                VerdaccioPackageInfo Tagged(string tag)
                {
                    if (tags[tag]?.Type != JTokenType.String) return null;
                    string version = (string)tags[tag];
                    if (string.IsNullOrEmpty(version) || !(versions[version] is JObject data) ||
                        !JToken.DeepEquals(data["version"], new JValue(version)) ||
                        !JToken.DeepEquals(data["name"], new JValue(row.Name))) return null;
                    return data.ToObject<VerdaccioPackageInfo>();
                }

                VerdaccioPackageInfo latest = Tagged("latest");
                if (IsOrdinaryRelease(latest)) normal = latest;
                if (!developer) return normal;
                VerdaccioPackageInfo candidate = Tagged("rc");
                return candidate != null && IsReleaseCandidate(candidate.Version) && IsStudioVersion(candidate.Version) &&
                    (normal == null || CompareSemVer(candidate.Version, normal.Version) > 0) ? candidate : normal;
            }

            /// <summary>普通列表不逐包查详情，只有聚合目录异常返回 RC 时才查回正式版。
            /// 开发者使用同源单包元数据，复用发布时间。单包失败回落到安全的目录行。</summary>
            internal static async Task<VerdaccioPackageInfo[]> SelectChannelPackagesAsync(VerdaccioPackageInfo[] rows,
                string registryUrl, bool developer, bool includeTimes, CancellationToken token)
            {
                if (rows == null) return null;
                using var limit = new SemaphoreSlim(4);
                using var budget = CancellationTokenSource.CreateLinkedTokenSource(token);
                budget.CancelAfter(TimeSpan.FromSeconds(10));
                async Task<VerdaccioPackageInfo> Select(VerdaccioPackageInfo row)
                {
                    if (string.IsNullOrEmpty(row?.Name)) return null;
                    VerdaccioPackageInfo fallback = IsOrdinaryRelease(row) ? row : null;
                    if (!developer && !includeTimes && !IsReleaseCandidate(row.Version)) return fallback;
                    try
                    {
                        await limit.WaitAsync(budget.Token).ConfigureAwait(false);
                        try
                        {
                            JObject metadata = await ReadPackageMetadataAsync(row.Name, registryUrl, budget.Token).ConfigureAwait(false);
                            var selected = SelectChannelPackage(row, metadata, developer);
                            if (selected != null && metadata != null)
                            {
                                var times = ParsePackageReleaseTimes(metadata);
                                if (!developer)
                                    foreach (string version in times.Keys.Where(IsReleaseCandidate).ToArray()) times.Remove(version);
                                return selected.WithReleaseTimes(times);
                            }
                            return selected;
                        }
                        finally { limit.Release(); }
                    }
                    catch (OperationCanceledException) when (token.IsCancellationRequested) { throw; }
                    catch (Exception) { return fallback; }
                }
                var results = await Task.WhenAll(rows.Select(Select));
                token.ThrowIfCancellationRequested();
                return results.Where(row => row != null).ToArray();
            }

            /// <summary>仅遮盖展示字符串中的本地版本，不修改比较和升级确认依据。</summary>
            internal static string DisplayReleaseText(string text, bool developer) =>
                developer || !IsReleaseCandidate(text) ? text :
                Regex.Replace(text, @"v?[0-9]+\.[0-9]+\.[0-9]+-rc[0-9A-Za-z.+-]*", "当前版本",
                    RegexOptions.IgnoreCase | RegexOptions.CultureInvariant);
        }
    }
}
