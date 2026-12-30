/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  EditorUtil.PlugPals.ReleaseGuard.cs
 * author:    taoye
 * created:   2026/12/30
 * descrip:   安装、升级和重试解析时复核版本范围
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.Linq;
using Newtonsoft.Json.Linq;

namespace NovaFramework.Editor
{
    public static partial class EditorUtil
    {
        public static partial class PlugPals
        {
            private const string c_ReleaseUnavailable = "所选版本或其依赖当前不可用，请刷新列表后重新选择。";

            /// <summary>仓库筛选与写入前检查共用相同的依赖判定，不把普通预览包当作候选版。</summary>
            internal static bool HasReleaseCandidateDependency(IReadOnlyDictionary<string, string> dependencies) =>
                dependencies?.Values.Any(IsReleaseCandidate) == true;

            /// <summary>对外展示时隐藏无权查看的本地版本。真实版本仍用于比较、锁定与升级确认。</summary>
            internal static string VisibleInstalledVersion(string version) =>
                IsReleaseCandidate(version) && !CanViewReleaseCandidates() ? null : version;

            /// <summary>同批只核对一次当前身份。正式包不得借依赖引入候选版，普通包无需查询 Git。</summary>
            private static bool CanPreviewReleaseTargets(IReadOnlyList<RegistryPackageCandidate> targets)
            {
                bool needsAccess = false;
                foreach (var target in targets)
                {
                    var entry = target?.entry;
                    if (IsReleaseCandidate(entry?.LatestVersion))
                    {
                        if (!IsStudioVersion(entry.LatestVersion)) return false;
                        needsAccess = true;
                    }
                    else if (HasReleaseCandidateDependency(entry?.Dependencies)) return false;
                }
                return !needsAccess || CanViewReleaseCandidates();
            }

            /// <summary>清单落盘前只复核新增或改版的仓库候选项，保留原有声明、非仓库引用及卸载能力。</summary>
            private static void EnsureVisibleManifestVersions(ManifestData manifest, JObject original)
            {
                if (manifest?.dependencies == null) return;
                var previous = original["dependencies"] as JObject;
                bool needsAccess = false;
                foreach (var pair in manifest.dependencies)
                {
                    if (!IsReleaseCandidate(pair.Value) || IsNonRegistryReference(pair.Key, manifest, null) ||
                        JToken.DeepEquals(previous?[pair.Key], new JValue(pair.Value))) continue;
                    if (!IsStudioVersion(pair.Value)) throw new InvalidOperationException(c_ReleaseUnavailable);
                    needsAccess = true;
                }
                if (needsAccess && !CanViewReleaseCandidates()) throw new InvalidOperationException(c_ReleaseUnavailable);
            }

            /// <summary>确认后重读项目声明、锁和注册版本。已装候选版可升级至更高正式版，不能随身份变化降级。</summary>
            private static void EnsureVisibleInstallTargets(IReadOnlyList<RegistryPackageCandidate> targets,
                IReadOnlyDictionary<string, string> installed, ManifestData manifest, PackagesLockData locked)
            {
                if (!CanPreviewReleaseTargets(targets)) throw new InvalidOperationException(c_ReleaseUnavailable);
                foreach (var target in targets)
                {
                    var entry = target?.entry;
                    if (string.IsNullOrEmpty(entry?.Name) || string.IsNullOrEmpty(entry.LatestVersion)) continue;
                    bool Regression(string current) => !string.IsNullOrEmpty(current) &&
                        (IsReleaseCandidate(current) || IsReleaseCandidate(entry.LatestVersion)) &&
                        CompareSemVer(entry.LatestVersion, current) < 0;
                    if ((installed.TryGetValue(entry.Name, out var actual) && Regression(actual)) ||
                        (manifest.dependencies?.TryGetValue(entry.Name, out var direct) == true && Regression(direct)) ||
                        (locked?.dependencies?.TryGetValue(entry.Name, out var binding) == true &&
                            binding?.source == "registry" && Regression(binding.version)))
                        throw new InvalidOperationException("目标版本低于项目已有版本，请刷新列表后重新选择。");
                }
            }

            /// <summary>仅核对本次涉及的依赖。同批目标已在写入清单副本前核对，允许整批切回更高正式版。</summary>
            private static string ReleaseDependencyIssue(PackageDisplayEntry entry, ManifestData manifest,
                IReadOnlyDictionary<string, string> installed, PackagesLockData locked, ISet<string> selected) =>
                CheckReleaseDependencies(entry.LatestVersion, entry.Dependencies, manifest, installed, locked, selected);

            /// <summary>提交前与解析后都检查实际依赖。只向项目返回需处理的包名，不带出不可见的版本号。</summary>
            private static string CheckReleaseDependencies(string version, IReadOnlyDictionary<string, string> dependencies,
                ManifestData manifest, IReadOnlyDictionary<string, string> installed, PackagesLockData locked, ISet<string> selected)
            {
                if (dependencies == null) return null;
                if (!IsReleaseCandidate(version) && HasReleaseCandidateDependency(dependencies)) return c_ReleaseUnavailable;
                foreach (var name in dependencies.Keys)
                {
                    if (!IsNovaDependency(name) || selected?.Contains(name) == true) continue;
                    if ((manifest.dependencies?.TryGetValue(name, out var direct) == true && IsReleaseCandidate(direct)) ||
                        (installed.TryGetValue(name, out var actual) && IsReleaseCandidate(actual)) ||
                        (locked?.dependencies?.TryGetValue(name, out var binding) == true && IsReleaseCandidate(binding?.version)))
                        return CanViewReleaseCandidates() ? null : $"请先更新依赖 {name} 或将它一起升级。";
                }
                return null;
            }

            /// <summary>解析失败时锁文件可能尚未生成，重试前还需核对当前项目清单中的真实声明。</summary>
            private static void EnsureVisibleResolution(PackageDisplayEntry entry)
            {
                var manifest = ReadManifest(GetProjectManifestPath());
                if (manifest?.dependencies == null) throw new InvalidOperationException("无法核对项目包清单，请刷新后重试。");
                manifest.dependencies.TryGetValue(entry.Name, out var direct);
                if ((IsReleaseCandidate(direct) || IsReleaseCandidate(entry.LockedVersion) ||
                     IsReleaseCandidate(entry.LatestVersion)) && !CanViewReleaseCandidates())
                    throw new InvalidOperationException(c_ReleaseUnavailable);
            }
        }
    }
}
