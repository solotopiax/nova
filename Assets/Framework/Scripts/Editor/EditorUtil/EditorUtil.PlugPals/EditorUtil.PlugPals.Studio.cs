/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  EditorUtil.PlugPals.Studio.cs
 * author:    taoye
 * created:   2026/12/22
 * descrip:   制作包来源与内容核验、项目选择预览及入口同步转发
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using Newtonsoft.Json.Linq;
using UnityEditor.PackageManager;
using UnityEngine;

namespace NovaFramework.Editor
{
    public static partial class EditorUtil
    {
        public static partial class PlugPals
        {
            private const string c_ProjectSelectionPath = "ProjectSettings/Nova/Collaboration.json";

            /// <summary>宿主完成本项目的状态核对后提供。任何停用、恢复、迁移或重新绑定都须换代。</summary>
            internal sealed class StudioAvailability
            {
                internal readonly string Project;
                internal readonly long Revision;
                internal readonly ISet<string> Skills;
                internal readonly int TotalEntries;

                /// <summary>冻结当前项目核实过的入口集合及修订，不保存成员授权。</summary>
                internal StudioAvailability(string project, long revision, IEnumerable<string> skills, int totalEntries)
                {
                    Project = project;
                    Revision = revision;
                    Skills = new HashSet<string>(skills, StringComparer.Ordinal);
                    TotalEntries = totalEntries;
                }
            }

            /// <summary>仅用于令旧计划和回执失效，不写入团队选择。重载后不复用前一个域的短期计划。</summary>
            internal static string StudioGeneration { get; private set; } = Guid.NewGuid().ToString("N");

            /// <summary>制作包或承载入口的 Framework 发生注册变更时使旧计划失效，不自动修改项目或触发安装。</summary>
            internal static void ObserveStudioRegistration(IEnumerable<PackageInfo> packages)
            {
                if (packages?.Any(package => package?.name == c_StudioPackageName || package?.name == c_FrameworkPackageName) == true)
                    StudioGeneration = Guid.NewGuid().ToString("N");
            }

            /// <summary>来源与选择均来自本轮核对。宿主另行提供已允许且未被手工移除的入口。</summary>
            internal sealed class StudioSource
            {
                internal long Revision;
                internal string Generation;
                internal string Project;
                internal string Root;
                internal string Version;
                internal string Registry;
                internal string FrameworkMinimum;
                internal string Selection;
                internal bool FrameworkOnly;
                internal bool IsDraft;
                internal string OriginalSelection;
                internal ISet<string> Available;
            }

            /// <summary>本地页只读信息。与可操作的仓库条目分离，不能据此启用入口或提交包变更。</summary>
            internal sealed class RoleModule
            {
                internal string Name;
                internal string Local;
                internal string Version;
                internal string Registry;

                /// <summary>只认已加载的同源、同一安装版本的唯一行，远端未知时不使用本地版本补位。</summary>
                internal string Latest(string loadedUrl, IReadOnlyList<PackageDisplayEntry> rows)
                {
                    if (Registry == null || loadedUrl?.TrimEnd('/') != Registry || rows == null) return null;
                    string latest = null;
                    foreach (var row in rows)
                    {
                        if (row?.Name != Name) continue;
                        if (latest != null || row.IsNonRegistry || row.LocalVersion != Version ||
                            (row.Status != PackageStatus.Installed && row.Status != PackageStatus.Upgradeable) ||
                            !IsStudioVersion(row.LatestVersion)) return null;
                        latest = row.LatestVersion;
                    }
                    return latest;
                }
            }

            /// <summary>只从本地安装记录、锁与清单核对两个协作模块，不发起仓库查询或包解析。</summary>
            internal static RoleModule[] ReadRoleModules()
            {
                if (IsInstallBusy) return null;
                var installed = ReadInstalledVersions();
                var versions = ReadLockedVersions(out var locked);
                var manifest = ReadManifest(GetProjectManifestPath());
                return new[]
                {
                    DescribeRoleModule(c_FrameworkPackageName, installed, versions, locked, manifest),
                    DescribeRoleModule(c_StudioPackageName, installed, versions, locked, manifest)
                };
            }

            /// <summary>区分未安装、非仓库引用和待核实。来源不明确时不推荐其他仓库的版本。</summary>
            internal static RoleModule DescribeRoleModule(string name, IReadOnlyDictionary<string, string> installed,
                IReadOnlyDictionary<string, string> versions, PackagesLockData locked, ManifestData manifest)
            {
                var module = new RoleModule { Name = name, Local = "本地状态待核实" };
                if (installed == null || versions == null || locked?.dependencies == null || manifest?.dependencies == null)
                    return module;
                bool declared = manifest.dependencies.ContainsKey(name);
                bool registered = installed.TryGetValue(name, out string version);
                bool resolved = locked.dependencies.TryGetValue(name, out var binding);
                if (!declared && !resolved && !registered)
                {
                    module.Local = "未安装";
                    return module;
                }
                if (!IsStudioVersion(version) || binding == null || !versions.TryGetValue(name, out string pinned) ||
                    pinned != version || !NovaDependenciesReady(binding, installed)) return module;
                if (IsNonRegistryReference(name, manifest, binding))
                {
                    if (binding.source == "local" || binding.source == "embedded" || binding.source == "git")
                        module.Local = "非仓库引用 " + version;
                    return module;
                }
                if (CollaborationSourceIssue(name, name, manifest, locked, installed, binding.url) != null) return module;
                module.Version = version;
                module.Local = "已安装 " + version;
                module.Registry = binding.url.TrimEnd('/');
                return module;
            }

            /// <summary>工程与制作两条入口均要求直接声明、注册来源、最长匹配作用域和锁定版本一致。</summary>
            internal static bool MatchesRoleFramework(ManifestData manifest, PackagesLockData locked, string registry, string version)
            {
                return IsRegistryUrl(registry) && IsStudioVersion(version) && manifest?.dependencies != null &&
                    manifest.dependencies.TryGetValue(c_FrameworkPackageName, out string requested) && requested == version &&
                    !HasRegistryConflict(manifest, c_FrameworkPackageName, registry) && locked?.dependencies != null &&
                    locked.dependencies.TryGetValue(c_FrameworkPackageName, out var binding) && binding?.source == "registry" &&
                    binding.depth == 0 && binding.version == version && binding.url?.TrimEnd('/') == registry.TrimEnd('/');
            }

            /// <summary>核实实际编译 EditorUtil 的来源。安装列表中的本地开发版本不能补位。</summary>
            private static PackageInfo RoleFrameworkOwner(PackageInfo[] packages, ManifestData manifest, PackagesLockData locked)
            {
                var owner = PackageInfo.FindForAssembly(typeof(EditorUtil).Assembly);
                var providers = packages?.Where(p => p?.name == c_FrameworkPackageName).ToArray();
                if (owner?.name != c_FrameworkPackageName || providers == null || providers.Length != 1 ||
                    owner.errors?.Length > 0 || providers[0].errors?.Length > 0 ||
                    !owner.isDirectDependency || !providers[0].isDirectDependency ||
                    owner.source != PackageSource.Registry || providers[0].source != owner.source ||
                    providers[0].resolvedPath != owner.resolvedPath || providers[0].version != owner.version ||
                    !MatchesRoleFramework(manifest, locked, owner.registry?.url, owner.version) ||
                    providers[0].registry?.url?.TrimEnd('/') != owner.registry.url.TrimEnd('/') ||
                    !TryReadResolvedPackageVersion(c_FrameworkPackageName, owner.resolvedPath, out string disk) || disk != owner.version)
                    throw new InvalidOperationException("当前 Framework 与已安装的仓库版本不一致，请完成包解析后重新检查。");
                return owner;
            }

            /// <summary>工程选择只绑定当前程序集所属的 Framework。未安装制作包也可单独启用。</summary>
            internal static StudioSource CurrentFrameworkInstallation()
            {
                if (IsInstallBusy) throw new InvalidOperationException("Unity 正在解析包，请稍后刷新。");
                var project = Path.GetFullPath(Path.Combine(Application.dataPath, ".."));
                var owner = RoleFrameworkOwner(PackageInfo.GetAllRegisteredPackages(), ReadManifest(GetProjectManifestPath()),
                    ReadPackagesLock(GetProjectLockPath()));
                return new StudioSource
                {
                    Project = project, Root = owner.resolvedPath, Version = owner.version, Registry = owner.registry.url,
                    Generation = StudioGeneration,
                    Revision = 1, FrameworkOnly = true, Selection = AgentSkills.HasSelection(project) ?
                        StudioText(StudioBytes(project, c_ProjectSelectionPath)) : null
                };
            }

            /// <summary>制作包的唯一直接依赖必须与 UPM 记录相符，且实际宿主满足该下限。</summary>
            internal static bool MatchesRoleDependency(PackagesLockEntry binding, string dependency, string minimum, string loaded)
            {
                return dependency == c_FrameworkPackageName && binding?.dependencies?.Count == 1 &&
                    binding.dependencies.TryGetValue(c_FrameworkPackageName, out string locked) && locked == minimum &&
                    IsStudioVersion(minimum) && IsStudioVersion(loaded) && CompareSemVer(loaded, minimum) >= 0;
            }

            /// <summary>只取 Editor 当前注册的唯一仓库包。开发目录和其它缓存不能补位。</summary>
            internal static StudioSource CurrentStudioInstallation()
            {
                if (IsInstallBusy) throw new InvalidOperationException("Unity 正在解析包，请稍后刷新。");
                var project = Path.GetFullPath(Path.Combine(Application.dataPath, ".."));
                var packages = PackageInfo.GetAllRegisteredPackages();
                var providers = packages?.Where(p => p?.name == c_StudioPackageName).ToArray();
                if (providers == null || providers.Length != 1)
                    throw new InvalidOperationException("未找到唯一可用的 Game Studios 安装位置。");
                var package = providers[0];
                var locked = ReadPackagesLock(GetProjectLockPath());
                var manifest = ReadManifest(GetProjectManifestPath());
                var owner = RoleFrameworkOwner(packages, manifest, locked);
                var installed = new Dictionary<string, string>(StringComparer.Ordinal) { [c_StudioPackageName] = package.version };
                string registry = package.registry?.url;
                string issue = StudioStateIssue(manifest, locked, installed, registry);
                if (issue != null) throw new InvalidOperationException(issue);
                if (!manifest.dependencies.ContainsKey(c_StudioPackageName) ||
                    !locked.dependencies.TryGetValue(c_StudioPackageName, out var binding) ||
                    !package.isDirectDependency || package.errors?.Length > 0 || package.source != PackageSource.Registry ||
                    !MatchesStudioRegistration(binding, package.source, registry, package.version, package.resolvedPath) ||
                    package.dependencies?.Length != 1 || !MatchesRoleDependency(binding, package.dependencies[0].name,
                        package.dependencies[0].version, owner.version))
                    throw new InvalidOperationException("Game Studios 尚未按计划加载，不能读取制作资料。");
                return new StudioSource
                {
                    Project = project, Root = package.resolvedPath, Version = package.version, Registry = registry,
                    FrameworkMinimum = package.dependencies[0].version,
                    Generation = StudioDigest(Encoding.UTF8.GetBytes(new JArray(StudioGeneration, owner.resolvedPath,
                        owner.registry.url.TrimEnd('/'), owner.version).ToString(Newtonsoft.Json.Formatting.None))),
                    Selection = AgentSkills.HasSelection(project) ?
                        StudioText(StudioBytes(project, c_ProjectSelectionPath)) : null,
                    Revision = 1, Available = new HashSet<string>(StringComparer.Ordinal)
                };
            }

            /// <summary>未完成登记的安装只能用于规划。实际读取必须重新确认入口和本次选择的修订。</summary>
            private static StudioSource CurrentStudioSource(string digest)
            {
                var source = CurrentStudioInstallation();
                if (StudioPin(source.Version) != digest) throw new InvalidOperationException("制作包版本或内容摘要已变化。");
                var availability = AgentSkills.VerifiedAvailability(source, digest, AgentSkills.ResolveAgentsRoot());
                if (availability.Project != source.Project || availability.Revision < 1)
                    throw new InvalidOperationException("无法确认本项目当前的制作入口，请重新检查。");
                source.Revision = availability.Revision;
                source.Available = availability.Skills;
                return source;
            }

            /// <summary>重新解析已安装的内容与可用入口，只生成当前项目的只读预览。</summary>
            internal static StudioPreview PreviewCurrentStudio(string digest) => PreviewStudio(CurrentStudioSource(digest), digest);

            /// <summary>隔离版本的宿主记录。预检和取用核对同一组数据，不接受包自报的摘要或依赖下限。</summary>
            private static (string Digest, string Minimum) StudioRelease(string version)
            {
                if (version == "0.0.0-preview.1")
                    return ("22e9f93967da0b4250d1d3a994c1886d79a70974516de74d70ff278b0b055d34", "0.7.37");
                if (version == "0.0.0-preview.2")
                    return ("9dc2a5c0f6ef6feb0836673cda5f70f8d71376ed77c8d1452b6859535a021c15", "0.7.37");
                return default;
            }

            /// <summary>只有随宿主核准的版本才能读取内容。未核准时先保留原有选择和已验证的版本。</summary>
            internal static string StudioPin(string version) => StudioRelease(version).Digest ??
                throw new InvalidOperationException("当前 Framework 尚未核准此制作包版本，原选择已保留。");

            /// <summary>在窗口确认、助手计划和整批清单提交前检查。新宿主尚未加载时不提前采信它的能力。</summary>
            internal static string StudioTargetIssue(PackageDisplayEntry entry)
            {
                if (entry?.Name != c_StudioPackageName) return null;
                var release = StudioRelease(entry.LatestVersion);
                if (release.Digest == null)
                    return "当前 Framework 尚未核准该 Game Studios 版本。请先单独核对或更新 Framework，加载后再检查制作包。";
                if (entry.Dependencies?.Count != 1 || !entry.Dependencies.TryGetValue(c_FrameworkPackageName, out string minimum) ||
                    minimum != release.Minimum || entry.Nova?.scopedRegistries?.Count > 0)
                    return "Game Studios 的依赖或仓库声明与已核准版本不一致，已停止安装。请核对仓库和版本。";
                return null;
            }

            /// <summary>内容验证通过后，单独说明本地入口和当前会话的边界，不代替宿主发现或个人信任。</summary>
            internal static string StudioEntryStatus(StudioSource source, Func<string> agents)
            {
                if (source.Version == "0.0.0-preview.1")
                    return "此旧版不支持当前的只读查阅操作。请保留原选择，核对支持查阅的制作包版本。";
                const string pending = "项目入口仍需核对。请到「本地项目职责」预览变更，保留原选择，不要重复安装。";
                try
                {
                    var selection = AgentSkills.ReadUpgradeSelection(source.Project);
                    if (selection.Pending || selection.Text != source.Selection) return pending;
                    if (source.Selection == null) return "尚未迁移项目职责，已有入口保持不变。";
                    var entries = AgentSkills.VerifiedAvailability(source, StudioPin(source.Version), agents());
                    if (entries.Skills.Count == 0) return "当前未启用制作入口。项目选择和个人设置保持不变。";
                    return $"本地已核对 {entries.Skills.Count} 项制作入口。请刷新当前会话并核对可用技能。";
                }
                catch (Exception) { return pending; }
            }

            /// <summary>清单、锁和注册表匹配后复核实际包内容。损坏不能报告成功，项目未选择职责不影响包本身的安装结论。</summary>
            internal static ProjectPackageOperationResult VerifyStudioInstall(ProjectPackageOperationReceipt receipt,
                Func<StudioSource> resolve, Func<string> agents)
            {
                StudioSource source;
                try
                {
                    source = resolve();
                    if (source == null || source.IsDraft || source.Version != receipt.expectedVersion ||
                        !IsRegistryUrl(source.Registry) || source.Registry.TrimEnd('/') != receipt.expectedRegistryUrl?.TrimEnd('/') ||
                        source.FrameworkMinimum != StudioRelease(source.Version).Minimum)
                        return CreateResult("partial", "Game Studios 的来源、版本或依赖与计划不一致，请核对解析结果。", receipt);
                    StudioContent(source, StudioPin(source.Version));
                }
                catch (Exception)
                {
                    return CreateResult("partial", "尚未核实 Game Studios 的实际注册和包内资料，请检查来源与内容，不要重复安装。", receipt);
                }
                return CreateResult("success", $"已核实 Game Studios {source.Version} 的注册和包内资料。" +
                    StudioEntryStatus(source, agents), receipt);
            }

            /// <summary>包详情读取的快照。选择以稳定模块编号保存，标签仅用于展示。</summary>
            internal sealed class StudioChoices
            {
                internal string Version, Mode, Original, Project, Registry, Root, Generation;
                internal bool FrameworkOnly;
                internal readonly Dictionary<string, string> Roles = new Dictionary<string, string>(StringComparer.Ordinal);
                internal readonly HashSet<string> Enabled = new HashSet<string>(StringComparer.Ordinal);
                internal readonly Dictionary<string, IReadOnlyList<string>> Groups = new Dictionary<string, IReadOnlyList<string>>(StringComparer.Ordinal);
                internal readonly Dictionary<string, string> Titles = new Dictionary<string, string>(StringComparer.Ordinal);
                internal readonly HashSet<string> Framework = new HashSet<string>(StringComparer.Ordinal);
            }

            /// <summary>核对包清单与现有选择，提供可编辑的职责列表，不自动选中新增项。</summary>
            internal static StudioChoices InspectRoles(StudioSource source)
            {
                var choices = new StudioChoices
                {
                    Version = source.Version, Original = source.Selection, Project = source.Project,
                    Registry = source.Registry, Root = source.Root, Mode = "selected", FrameworkOnly = source.FrameworkOnly,
                    Generation = source.Generation
                };
                if (source.FrameworkOnly)
                {
                    if (source.Selection != null) choices.Mode = FrameworkMode(source.Selection);
                }
                else
                {
                    var files = StudioContent(source, StudioPin(source.Version));
                    var modules = StudioObject(files["Agents/collaboration-modules.json"]);
                    foreach (var row in modules["modules"])
                        choices.Roles.Add((string)row["id"], (string)row["label"]);
                    if (source.Selection != null)
                    {
                        StudioSelection(source, modules, true);
                        var policy = StudioObject(source.Selection);
                        choices.Mode = (string)policy["projection"]["mode"];
                        choices.Enabled.UnionWith(StudioIds(policy["enabledModules"]));
                    }
                }
                AgentSkills.PopulateFrameworkChoices(choices, AgentSkills.ResolveAgentsRoot());
                return choices;
            }

            /// <summary>禁止在工程行覆盖已保存的制作意图，包括关闭后保留的制作选择。</summary>
            internal static string FrameworkMode(string selection)
            {
                string mode = SelectionMode(selection, out var enabled, out var disabled);
                if (mode == "all" || enabled.Count != 0 ||
                    disabled.Any(id => !id.StartsWith("nova.studio.", StringComparison.Ordinal)) ||
                    !(StudioObject(selection)["frameworkSkills"] is JArray skills) || (mode != "off" && skills.Count == 0))
                    throw new InvalidOperationException("项目已保存制作选择或范围不完整，请从 Game Studios 包详情核对。");
                return mode;
            }

            /// <summary>从实际包和原始选择构建草稿。全选仅包含本次逐项展示过的职责。</summary>
            internal static StudioSource DraftSelection(StudioSource source, StudioChoices draft)
            {
                if (source == null || draft == null || source.IsDraft || source.Project != draft.Project ||
                    source.Version != draft.Version || source.Root != draft.Root || source.Registry != draft.Registry ||
                    source.Selection != draft.Original || source.FrameworkOnly != draft.FrameworkOnly || source.Generation != draft.Generation ||
                    (draft.FrameworkOnly && draft.Mode == "all"))
                    throw new InvalidOperationException("项目选择或制作包已切换，请重新检查。");
                var live = InspectRoles(source);
                if (!draft.Enabled.IsSubsetOf(live.Roles.Keys) || !draft.Framework.IsSubsetOf(live.Titles.Keys) ||
                    (draft.Mode != "off" && draft.Mode != "selected" && draft.Mode != "all") ||
                    (draft.Mode == "selected" && draft.Enabled.Count == 0 && draft.Framework.Count == 0))
                    throw new InvalidOperationException("请选择有效的制作或工程入口，或明确选择关闭官方入口。");
                if (live.Original != null && live.Mode == draft.Mode && live.Enabled.SetEquals(draft.Enabled) &&
                    live.Framework.SetEquals(draft.Framework))
                    return source;
                if (draft.Mode == "all" && !draft.Enabled.SetEquals(live.Roles.Keys))
                    throw new InvalidOperationException("全选范围已变化，请重新核对职责。");
                var proposed = new JObject
                {
                    ["schemaVersion"] = 1, ["profile"] = "custom",
                    ["projection"] = new JObject
                    {
                        ["mode"] = draft.Mode, ["newModules"] = "disabled", ["respectManualDeletion"] = true
                    },
                    ["enabledModules"] = new JArray(draft.Enabled.OrderBy(id => id, StringComparer.Ordinal)),
                    ["frameworkSkills"] = new JArray(draft.Framework.OrderBy(id => id, StringComparer.Ordinal)),
                    ["disabledModules"] = source.FrameworkOnly && source.Selection != null ?
                        StudioObject(source.Selection)["disabledModules"].DeepClone() :
                        new JArray(live.Roles.Keys.Except(draft.Enabled).OrderBy(id => id, StringComparer.Ordinal))
                };
                return new StudioSource
                {
                    Revision = source.Revision, Project = source.Project, Registry = source.Registry, FrameworkOnly = source.FrameworkOnly,
                    Generation = source.Generation, FrameworkMinimum = source.FrameworkMinimum,
                    Version = source.Version, Root = source.Root, IsDraft = true, OriginalSelection = source.Selection,
                    Selection = AgentSkills.FormatSelectionDraft(proposed)
                };
            }

            /// <summary>预览和确认均按当前 Editor 重新解析。草稿和差量不经由公共动作或自动更新写入。</summary>
            internal static AgentSkills.SelectionPreview PreviewRoles(StudioChoices draft)
            {
                var source = DraftSelection(draft.FrameworkOnly ? CurrentFrameworkInstallation() : CurrentStudioInstallation(), draft);
                return AgentSkills.PreviewSelection(source, source.FrameworkOnly ? null : StudioPin(source.Version), AgentSkills.ResolveAgentsRoot());
            }

            /// <summary>重新解析当前注册与草稿，只有与已确认预览一致时才执行写入。</summary>
            internal static AgentSkills.ReconcileResult ApplyRoles(StudioChoices draft, AgentSkills.SelectionPreview approved)
            {
                return AgentSkills.ApplySelection(approved,
                    () => DraftSelection(draft.FrameworkOnly ? CurrentFrameworkInstallation() : CurrentStudioInstallation(), draft),
                    draft.FrameworkOnly ? null : StudioPin(draft.Version), AgentSkills.ResolveAgentsRoot());
            }

            private static readonly JsonLoadSettings s_StudioSettings = new JsonLoadSettings
            {
                DuplicatePropertyNameHandling = DuplicatePropertyNameHandling.Error
            };

            /// <summary>严格按 UTF-8 解码，避免损坏内容被替换后继续使用。</summary>
            private static string StudioText(byte[] bytes) => new UTF8Encoding(false, true).GetString(bytes);

            /// <summary>计算已读取的原始字节摘要，用于比对包外凭据与内容清单。</summary>
            private static string StudioDigest(byte[] bytes)
            {
                using (var hash = SHA256.Create())
                    return BitConverter.ToString(hash.ComputeHash(bytes)).Replace("-", "").ToLowerInvariant();
            }

            /// <summary>
            /// UPM 9.21.3 在已解析的 package.json 末尾追加指纹。只还原这一种已验证的字节差异。
            /// 指纹只用于核对缓存位置，不能代替原包的外部摘要。不得重排 JSON 或改写实际缓存。
            /// </summary>
            private static byte[] StudioPackageBytes(StudioSource source, byte[] bytes)
            {
                string text = StudioText(bytes);
                Match tail = Regex.Match(text, @",\n  ""_fingerprint"": ""([0-9a-f]{40})""\n}\n\z");
                if (!tail.Success) return bytes;
                string folder = c_StudioPackageName + "@" + tail.Groups[1].Value.Substring(0, 12);
                string expected = Path.GetFullPath(Path.Combine(source.Project, "Library", "PackageCache", folder));
                if (!string.Equals(Path.GetFullPath(source.Root), expected, StringComparison.Ordinal))
                    throw new InvalidDataException("制作包的安装指纹与当前项目缓存位置不一致。");
                return Encoding.UTF8.GetBytes(text.Substring(0, tail.Index) + "\n}\n");
            }

            /// <summary>每段路径均需为普通文件或目录，限制读取大小，不跟随缓存中的链接。</summary>
            private static byte[] StudioBytes(string root, string relative)
            {
                if (string.IsNullOrEmpty(root) || !Path.IsPathRooted(root) || Path.GetFullPath(root) != root ||
                    (File.GetAttributes(root) & FileAttributes.ReparsePoint) != 0)
                    throw new InvalidDataException("制作资料的根目录无效。");
                string path = root;
                foreach (string segment in relative.Split('/'))
                {
                    if (!Regex.IsMatch(segment, @"\A[a-zA-Z0-9][a-zA-Z0-9_.-]*\z"))
                        throw new InvalidDataException("制作资料路径不安全。");
                    path = Path.Combine(path, segment);
                    if ((File.GetAttributes(path) & FileAttributes.ReparsePoint) != 0)
                        throw new InvalidDataException("制作资料不能通过链接转向其他位置。");
                }
                using (var file = File.OpenRead(path))
                {
                    if (file.Length < 1 || file.Length > 1024 * 1024)
                        throw new InvalidDataException("制作资料大小异常。");
                    var bytes = new byte[(int)file.Length];
                    int offset = 0;
                    while (offset < bytes.Length)
                    {
                        int read = file.Read(bytes, offset, bytes.Length - offset);
                        if (read == 0) throw new EndOfStreamException();
                        offset += read;
                    }
                    if (file.ReadByte() != -1) throw new InvalidDataException("读取期间制作资料发生变化。");
                    return bytes;
                }
            }

            /// <summary>拒绝重复字段及当前宿主尚不能识别的协议版本。</summary>
            private static JObject StudioObject(string text)
            {
                JObject value = JObject.Parse(text, s_StudioSettings);
                if (value["schemaVersion"]?.Type != JTokenType.Integer || (int)value["schemaVersion"] != 1)
                    throw new InvalidDataException("无法识别制作资料格式。");
                return value;
            }

            /// <summary>校验标识符集合，拒绝重复、空白及非法类型。</summary>
            private static HashSet<string> StudioIds(JToken value)
            {
                if (!(value is JArray ids)) throw new InvalidDataException("缺少制作职责列表。");
                var result = new HashSet<string>(StringComparer.Ordinal);
                foreach (var id in ids)
                    if (id.Type != JTokenType.String || string.IsNullOrWhiteSpace((string)id) || !result.Add((string)id))
                        throw new InvalidDataException("制作职责重复或名称无效。");
                return result;
            }

            /// <summary>沿用严格的格式检查，单独说明项目选择文件的恢复方式，不将解析器读到的原文带入窗口。</summary>
            private static JObject ReadSelectionPolicy(string selection)
            {
                try
                {
                    return StudioObject(selection);
                }
                catch (Newtonsoft.Json.JsonException)
                {
                    throw new InvalidDataException($"无法解析项目选择文件 {c_ProjectSelectionPath}。请先备份原件，从可信备份恢复后重新检查。");
                }
                catch (Exception error) when (error is InvalidDataException || error is OverflowException)
                {
                    throw new InvalidDataException($"无法识别项目选择文件 {c_ProjectSelectionPath} 的格式版本。请保留原件，使用兼容的 Framework 重新检查。");
                }
            }

            /// <summary>仅接受已展开并确认的选择。旧工程、未知策略和个人状态未知时都不增加入口。</summary>
            internal static string SelectionMode(string selection, out HashSet<string> enabled, out HashSet<string> disabled)
            {
                var policy = ReadSelectionPolicy(selection);
                var projection = policy["projection"] as JObject;
                var fields = new HashSet<string>(StringComparer.Ordinal)
                    { "schemaVersion", "profile", "projection", "enabledModules", "disabledModules" };
                if (policy["frameworkSkills"] != null)
                {
                    fields.Add("frameworkSkills");
                    StudioIds(policy["frameworkSkills"]);
                }
                if ((string)policy["profile"] != "custom" || projection == null ||
                    !fields.SetEquals(policy.Properties().Select(p => p.Name)) ||
                    !new HashSet<string>(projection.Properties().Select(p => p.Name)).SetEquals(new[]
                        { "mode", "newModules", "respectManualDeletion" }) ||
                    (string)projection["newModules"] != "disabled" ||
                    !JToken.DeepEquals(projection["respectManualDeletion"], new JValue(true)))
                    throw new InvalidDataException("当前选择规则不受支持，保留原状态。");
                enabled = StudioIds(policy["enabledModules"]);
                disabled = StudioIds(policy["disabledModules"]);
                string mode = (string)projection["mode"];
                if ((mode != "selected" && mode != "all" && mode != "off") || enabled.Overlaps(disabled))
                    throw new InvalidDataException("职责选择冲突或模式无效。");
                return mode;
            }

            /// <summary>校验模块归属。规划依据团队意图，读取还要求实际入口可用。</summary>
            private static HashSet<string> StudioSelection(StudioSource source, JObject modules, bool planning)
            {
                if (string.IsNullOrEmpty(source.Selection) || (!planning && source.IsDraft))
                    throw new InvalidOperationException("项目尚未应用职责选择。");
                string mode = SelectionMode(source.Selection, out var enabled, out var disabled);
                var known = new HashSet<string>(StringComparer.Ordinal);
                var skills = new HashSet<string>(StringComparer.Ordinal);
                var visible = new HashSet<string>(StringComparer.Ordinal);
                if ((string)modules["package"] != c_StudioPackageName || !(modules["modules"] is JArray items))
                    throw new InvalidDataException("制作职责目录无效。");
                foreach (var module in items)
                {
                    string id = (string)module["id"];
                    var provided = StudioIds(module["skills"]);
                    if (id == null || !id.StartsWith("nova.studio.", StringComparison.Ordinal) || !known.Add(id) ||
                        provided.Count != 1 || !skills.Add(provided.Single()) || StudioIds(module["requires"]).Count != 0 ||
                        StudioIds(module["aliases"]).Count != 0)
                        throw new InvalidDataException("制作职责归属重复或包含尚不支持的依赖。");
                    if (mode != "off" && enabled.Contains(id) && (planning || source.Available?.Contains(provided.Single()) == true))
                        visible.Add(provided.Single());
                }
                if (!enabled.IsSubsetOf(known) || !disabled.IsSubsetOf(known))
                    throw new InvalidDataException("存在尚未识别的职责，保留上次选择。");
                return visible;
            }

            /// <summary>预览凭据来自已核实的外部版本和宿主，不从待查目录自行接受新摘要。</summary>
            internal sealed class StudioPreview
            {
                internal readonly string Project, Root, Version, Registry, Selection, Digest, Generation;
                internal readonly long Revision;
                internal readonly IReadOnlyList<string> Skills;

                /// <summary>冻结来源、版本和有序入口，后续使用时必须再次核验。</summary>
                internal StudioPreview(StudioSource source, string digest, IEnumerable<string> skills)
                {
                    Project = source.Project;
                    Revision = source.Revision;
                    Generation = source.Generation;
                    Root = source.Root;
                    Version = source.Version;
                    Registry = source.Registry;
                    Selection = source.Selection;
                    Digest = digest;
                    Skills = Array.AsReadOnly(skills.OrderBy(id => id, StringComparer.Ordinal).ToArray());
                }
            }

            /// <summary>只检查白名单中的目录和文件，未知目录不递归展开，遇到链接或多出的代码立即拒绝。</summary>
            private static void CheckStudioFiles(string root, JObject entries)
            {
                var paths = new HashSet<string>(entries.Properties().Select(item => item.Name), StringComparer.Ordinal)
                    { "Nova/content.json" };
                var directories = new HashSet<string>(StringComparer.Ordinal);
                foreach (string path in paths)
                {
                    if (!Regex.IsMatch(path, @"\A(?:package\.json|(?:README|CHANGELOG|LICENSE)\.md|Core/studio-license\.txt|Nova/content\.json|Agents/(?:(?:catalog|studio-catalog|collaboration-modules)\.json|Handbook/[a-z-]+\.md|Skills/nova-project-game-[a-z-]+/(?:SKILL\.md|references/contract\.json)))\z"))
                        throw new InvalidDataException("制作包清单包含未支持的文件类型或路径。");
                    for (int slash = path.IndexOf('/'); slash >= 0; slash = path.IndexOf('/', slash + 1))
                        directories.Add(path.Substring(0, slash));
                }
                var queue = new Queue<string>();
                queue.Enqueue(string.Empty);
                while (queue.Count != 0)
                {
                    string directory = queue.Dequeue();
                    foreach (string child in Directory.EnumerateFileSystemEntries(Path.Combine(root, directory)))
                    {
                        string relative = directory + Path.GetFileName(child);
                        var attributes = File.GetAttributes(child);
                        if ((attributes & FileAttributes.ReparsePoint) != 0)
                            throw new InvalidDataException("制作包包含链接，不能核实来源。");
                        if ((attributes & FileAttributes.Directory) != 0)
                        {
                            if (!directories.Contains(relative)) throw new InvalidDataException("制作包出现未登记目录。");
                            queue.Enqueue(relative + "/");
                            continue;
                        }
                        if (relative.EndsWith(".meta", StringComparison.Ordinal))
                            relative = relative.Substring(0, relative.Length - 5);
                        if (!paths.Contains(relative) && !directories.Contains(relative))
                            throw new InvalidDataException("制作包出现未登记文件。");
                    }
                }
            }

            /// <summary>在明确的检查动作中调用。读取核验过的同一批字节，不在窗口重绘中扫描文件。</summary>
            private static Dictionary<string, string> StudioContent(StudioSource source, string trustedDigest)
            {
                if (source == null || source.FrameworkOnly || source.Revision < 1 || string.IsNullOrEmpty(source.Project) || !IsRegistryUrl(source.Registry) ||
                    !IsStudioVersion(source.Version) || string.IsNullOrEmpty(trustedDigest))
                    throw new InvalidDataException("制作包缺少可信的来源或版本。");
                byte[] index = StudioBytes(source.Root, "Nova/content.json");
                if (StudioDigest(index) != trustedDigest)
                    throw new InvalidDataException("制作包内容清单已变化，请重新核对来源。");
                if (!(StudioObject(StudioText(index))["files"] is JObject entries) || entries.Count > 128)
                    throw new InvalidDataException("制作包内容清单不完整。");
                CheckStudioFiles(source.Root, entries);
                var files = new Dictionary<string, string>(StringComparer.Ordinal);
                foreach (var item in entries.Properties())
                {
                    byte[] bytes = StudioBytes(source.Root, item.Name);
                    if (item.Name == "package.json") bytes = StudioPackageBytes(source, bytes);
                    if (item.Value.Type != JTokenType.String || StudioDigest(bytes) != (string)item.Value)
                        throw new InvalidDataException("制作包文件与已核对的内容不一致。");
                    files.Add(item.Name, StudioText(bytes));
                }
                var metadata = JObject.Parse(files["package.json"], s_StudioSettings);
                if ((string)metadata["name"] != c_StudioPackageName || (string)metadata["version"] != source.Version ||
                    !(metadata["dependencies"] is JObject required) || required.Count != 1 ||
                    !IsStudioVersion((string)required[c_FrameworkPackageName]) ||
                    (source.FrameworkMinimum != null && source.FrameworkMinimum != (string)required[c_FrameworkPackageName]))
                    throw new InvalidDataException("制作包已切换，请重新检查版本。");
                return files;
            }

            /// <summary>只预览当前包提供且已核实可见的入口。</summary>
            internal static StudioPreview PreviewStudio(StudioSource source, string trustedDigest)
            {
                return InspectStudio(source, trustedDigest, null);
            }

            /// <summary>只为声明了公开查询操作的版本写入调用说明，旧版仍使用当时的固定正文。</summary>
            internal static byte[] StudioEntry(string header, string version) => Encoding.UTF8.GetBytes(header +
                (version == "0.0.0-preview.1" ?
                    "\n由 Nova 核对当前项目的职责选择、入口和已注册包，只在收到当前版本的正文后使用。无法核实时停止专项查阅。\n" :
                    "\n只在当前项目和本次会话已启用此技能、任务检查通过后，通过 nova_project_action 调用 nova.project.studio.read-guide。skill 填本入口的 name，省略 workflow 先查本职责目录，再以对应 workflow 查正文。每次按计划和执行结果核对，只读本次返回的资料。入口停用、包变更或无法核实时停止，不回退到旧版或缓存。\n"));

            /// <summary>从通过外部摘要核验的同一份内容获取入口。选择只影响计划，不能作为已安装或可执行的证据。</summary>
            internal static StudioPreview InspectStudio(StudioSource source, string trustedDigest, IDictionary<string, byte[]> entriesById)
            {
                var files = StudioContent(source, trustedDigest);
                var catalog = StudioObject(files["Agents/catalog.json"]);
                var visible = StudioSelection(source, StudioObject(files["Agents/collaboration-modules.json"]), entriesById != null);
                if ((string)catalog["package"] != c_StudioPackageName || !(catalog["skills"] is JArray entries))
                    throw new InvalidDataException("制作入口目录无效。");
                var known = new HashSet<string>(StringComparer.Ordinal);
                foreach (var item in entries)
                {
                    string id = (string)item["id"];
                    string relative = "Skills/" + id;
                    if (!Regex.IsMatch(id ?? "", @"\Anova-project-game-[a-z0-9-]+\z") || !known.Add(id) ||
                        (string)item["path"] != relative || !files.ContainsKey("Agents/" + relative + "/SKILL.md"))
                        throw new InvalidDataException("制作入口路径或归属无效。");
                    var contract = StudioObject(files["Agents/" + relative + "/references/contract.json"]);
                    if ((string)contract["id"] != id || !StudioIds(contract["effects"]).SetEquals(new[] { "read" }) ||
                        StudioIds(contract["requires"]).Count != 0)
                        throw new InvalidDataException("制作入口不符合只读合同。");
                    if (source.Version != "0.0.0-preview.1" && (!(contract["actionAdapters"] is JArray adapters) ||
                        adapters.Count != 1 || (string)adapters[0]["kind"] != "agent-action" ||
                        (string)adapters[0]["entry"] != "nova.project.studio.read-guide"))
                        throw new InvalidDataException("制作入口未声明当前只读查阅操作。");
                    if (entriesById != null)
                    {
                        string body = files["Agents/" + relative + "/SKILL.md"];
                        var header = Regex.Match(body, @"\A---\nname: ([a-z0-9-]+)\ndescription: [^\r\n]+\n---\n");
                        if (!header.Success || header.Groups[1].Value != id || header.Length > 2048)
                            throw new InvalidDataException("制作技能名称、说明或头部格式无效。");
                        entriesById.Add(id, StudioEntry(header.Value, source.Version));
                    }
                }
                if (!visible.IsSubsetOf(known)) throw new InvalidDataException("已选制作入口不在当前目录内。");
                return new StudioPreview(source, trustedDigest, visible);
            }

            /// <summary>宿主读取时重新获取 Editor 注册和入口状态，不接受历史预览携带的目录作为读取源。</summary>
            internal static string ReadStudioGuide(StudioPreview preview, string skill, string workflow)
            {
                if (preview == null) throw new InvalidOperationException("无法确认当前可用的制作入口。");
                var current = CurrentStudioSource(preview.Digest);
                string text = ReadStudioSnapshot(preview, current, skill, workflow);
                RequireStudioEntry(preview, CurrentStudioSource(preview.Digest), skill);
                return text;
            }

            /// <summary>只返回本项的工作流索引。读取前后都要求实时安装与入口证据。</summary>
            internal static string ReadStudioMenu(StudioPreview preview, string skill)
            {
                if (preview == null) throw new InvalidOperationException("无法确认当前可用的制作入口。");
                string menu = StudioMenuSnapshot(preview, CurrentStudioSource(preview.Digest), skill);
                RequireStudioEntry(preview, CurrentStudioSource(preview.Digest), skill);
                return menu;
            }

            /// <summary>从相同核验批次读取工作流名称、别名和用途，不向其他职责展开。</summary>
            internal static string StudioMenuSnapshot(StudioPreview preview, StudioSource current, string skill)
            {
                RequireStudioEntry(preview, current, skill);
                var files = StudioContent(current, preview.Digest);
                var guide = StudioObject(files["Agents/studio-catalog.json"]);
                var lines = files["Agents/Handbook/studio-workflows.md"].Split('\n');
                var result = new List<string>();
                var taken = new HashSet<string>(StringComparer.Ordinal);
                foreach (var row in (JArray)guide["items"])
                {
                    if ((string)row["category"] != "workflow") continue;
                    var names = new List<string> { (string)row["id"] };
                    names.AddRange(StudioIds(row["aliases"]).OrderBy(id => id, StringComparer.Ordinal));
                    if (names.Any(name => !Regex.IsMatch(name ?? "", @"\A[a-z0-9-]+\z") || !taken.Add(name)))
                        throw new InvalidDataException("工作流名字或别名重复。");
                    if ((string)row["skill"] != skill) continue;
                    string[] cells = StudioWorkflowLine(row, lines).Split('|');
                    if (cells.Length < 4 || string.IsNullOrWhiteSpace(cells[2]))
                        throw new InvalidDataException("工作流用途缺失。");
                    result.Add(string.Join(" / ", names) + "  " + cells[2].Trim());
                }
                if (result.Count == 0) throw new InvalidOperationException("此职责暂无可核实的工作流。");
                return string.Join("\n", result);
            }

            /// <summary>比对固定手册路径、行号与正式工作流标识，避免索引错位。</summary>
            private static string StudioWorkflowLine(JToken row, string[] lines)
            {
                int line = (int)row["line"];
                if ((string)row["path"] != "Handbook/studio-workflows.md" || line < 1 || line > lines.Length ||
                    !lines[line - 1].StartsWith("| `" + (string)row["id"] + "` |", StringComparison.Ordinal))
                    throw new InvalidDataException("工作流目录与正文不一致。");
                return lines[line - 1];
            }

            /// <summary>核对当前项目、版本、修订、选择与可用性，拒绝旧会话延用过期预览。</summary>
            private static void RequireStudioEntry(StudioPreview preview, StudioSource current, string skill)
            {
                if (preview == null || current == null || preview.Revision != current.Revision || preview.Generation != current.Generation ||
                    preview.Project != current.Project || preview.Root != current.Root ||
                    preview.Version != current.Version || preview.Registry != current.Registry || preview.Selection != current.Selection ||
                    !preview.Skills.Contains(skill) || current.Available?.Contains(skill) != true)
                    throw new InvalidOperationException("制作入口已停用或预览已过期，请重新检查。");
            }

            /// <summary>仅展开命中行直接引用的模板、评审、角色、品类及指定章节，不接受调用者传入路径或递归扩展。</summary>
            private static string StudioReferences(string workflow, JArray items, Dictionary<string, string> files)
            {
                var result = new StringBuilder();
                var seen = new HashSet<string>(StringComparer.Ordinal);
                foreach (Match link in Regex.Matches(workflow, @"`(templates|roles|reviews|genres):([a-zA-Z0-9-]+)`"))
                {
                    if (!seen.Add(link.Value)) continue;
                    string plural = link.Groups[1].Value;
                    string id = link.Groups[2].Value;
                    string filename = "Handbook/studio-" + plural + ".md";
                    var rows = items.Where(row => (string)row["category"] + "s" == plural && (string)row["id"] == id).ToList();
                    if (rows.Count != 1 || (string)rows[0]["path"] != filename)
                        throw new InvalidDataException("工作流引用归属不唯一。");
                    string[] lines = files["Agents/" + filename].Split('\n');
                    int index = (int)rows[0]["line"] - 1;
                    if (index < 0 || index >= lines.Length || !lines[index].StartsWith("| ", StringComparison.Ordinal) ||
                        (!lines[index].Contains("`" + id + "`") && !lines[index].Contains("[" + id + "]")))
                        throw new InvalidDataException("引用与索引行不匹配。");
                    result.Append("\n\n").Append(link.Value).Append('\n').Append(lines[index]);
                }

                foreach (Match link in Regex.Matches(workflow, @"\]\(([a-z.-]*)#([^)]+)\)"))
                {
                    string filename = link.Groups[1].Value;
                    string title = link.Groups[2].Value;
                    if (!seen.Add(filename + "#" + title)) continue;
                    if (filename.Length == 0)
                    {
                        if (title != "需求与证据怎样串起来" && title != "制作阶段的验收" && title != "方法的行为复核")
                            throw new InvalidDataException("不支持的跨职责章节。");
                        filename = "studio-workflows.md";
                    }
                    else if (filename != "studio-checks.md" && filename != "studio-procedures.md" && filename != "task-templates.md")
                        throw new InvalidDataException("工作流引用范围未登记。");
                    string[] lines = files["Agents/Handbook/" + filename].Split('\n');
                    int line = Array.IndexOf(lines, "## " + title);
                    if (line < 0 || line != Array.LastIndexOf(lines, "## " + title))
                        throw new InvalidDataException("指定章节缺失或不唯一。");
                    int end = line + 1;
                    while (end < lines.Length && !lines[end].StartsWith("## ", StringComparison.Ordinal)) end++;
                    result.Append("\n\n").Append(string.Join("\n", lines, line, end - line).TrimEnd());
                }
                if (Encoding.UTF8.GetByteCount(result.ToString()) > 12 * 1024)
                    throw new InvalidDataException("本次工作流引用过大，需要拆分查阅范围。");
                return result.ToString();
            }

            /// <summary>同一批已核验字节只返回本项正文及一条匹配的工作流。</summary>
            internal static string ReadStudioSnapshot(StudioPreview preview, StudioSource current, string skill, string workflow)
            {
                RequireStudioEntry(preview, current, skill);
                if (string.IsNullOrWhiteSpace(workflow)) throw new InvalidOperationException("请选择要查阅的工作流。");
                var files = StudioContent(current, preview.Digest);
                var guide = StudioObject(files["Agents/studio-catalog.json"]);
                var matches = ((JArray)guide["items"]).Where(row => (string)row["category"] == "workflow" &&
                    ((string)row["id"] == workflow || StudioIds(row["aliases"]).Contains(workflow))).ToList();
                if (matches.Count != 1 || (string)matches[0]["skill"] != skill ||
                    (string)matches[0]["path"] != "Handbook/studio-workflows.md")
                    throw new InvalidOperationException("未找到此职责唯一对应的工作流。");
                var lines = files["Agents/Handbook/studio-workflows.md"].Split('\n');
                string method = StudioWorkflowLine(matches[0], lines);
                return files["Agents/Skills/" + skill + "/SKILL.md"] + "\n" + method +
                    StudioReferences(method, (JArray)guide["items"], files);
            }
        }
    }
}
