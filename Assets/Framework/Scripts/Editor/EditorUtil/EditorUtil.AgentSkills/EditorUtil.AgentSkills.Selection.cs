/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  EditorUtil.AgentSkills.Selection.cs
 * author:    taoye
 * created:   2026/12/22
 * descrip:   经项目明确选择的制作入口预览、迁移和停用
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;

namespace NovaFramework.Editor
{
    public static partial class EditorUtil
    {
        public static partial class AgentSkills
        {
            // 与全量投影分开版本化。旧版即使看不到项目选择，也不能把停用状态当作空白安装。
            private const int c_SelectionSchema = 2;

            /// <summary>预览只提供差量与复查凭据，执行时不采用调用者传来的路径或写入动作。</summary>
            internal sealed class SelectionPreview
            {
                internal readonly ReconcileResult Changes;
                internal readonly string Fingerprint;
                internal readonly bool Recovering;
                internal readonly bool RegistrationChanges;
                internal readonly bool SourceRebind;
                internal readonly string LegacyVersion;
                internal readonly long Revision;
                // 只供预览展示。应用时仍由当前包重新校验选择及依赖，不采信窗口传回的列表。
                internal readonly IReadOnlyList<(string Workflow, IReadOnlyList<string> Operations)> Dependencies;
                // 仅记录归属不明时可确认的目录现状。缺少记录表示未知，不参与写入授权和复查凭据。
                internal readonly IReadOnlyDictionary<string, bool> UnverifiedDirectories;

                /// <summary>冻结本次预览的可见变更、版本修订与复查凭据。</summary>
                internal SelectionPreview(ReconcileResult changes, string fingerprint, bool recovering, bool changed, long revision,
                    IReadOnlyList<(string Workflow, IReadOnlyList<string> Operations)> dependencies,
                    bool sourceRebind, string legacyVersion = null, IReadOnlyDictionary<string, bool> unverifiedDirectories = null)
                {
                    Changes = changes;
                    Fingerprint = fingerprint;
                    Recovering = recovering;
                    RegistrationChanges = changed;
                    SourceRebind = sourceRebind;
                    LegacyVersion = legacyVersion;
                    Revision = revision;
                    Dependencies = dependencies;
                    UnverifiedDirectories = unverifiedDirectories ?? new Dictionary<string, bool>(StringComparer.Ordinal);
                }
            }

            /// <summary>逐级检查项目选择的固定位置，拒绝链接与错误的文件类型。</summary>
            private static string ChoicePath(string project)
            {
                string path = project;
                foreach (string part in new[] { "ProjectSettings", "Nova" })
                {
                    path = Path.Combine(path, part);
                    EnsureNotReparsePoint(path, part);
                    EnsureExpectedDirectory(path, part);
                }
                path = Path.Combine(path, "Collaboration.json");
                EnsureNotReparsePoint(path, "Collaboration.json");
                EnsureExpectedFile(path, "Collaboration.json");
                return path;
            }

            /// <summary>只判断项目是否声明选择，选择内容有效性另行检查。</summary>
            internal static bool HasSelection(string project) => File.Exists(ChoicePath(project));

            /// <summary>只读获取版本确认所需的项目选择与登记。不会创建目录、同步入口或查询个人设置。</summary>
            /// <param name="project">与包清单同属的工程根目录。</param>
            /// <returns>原始选择、是否有待处理的登记差异、绑定本次选择和登记的摘要。</returns>
            internal static (string Text, bool Pending, string Fingerprint) ReadUpgradeSelection(string project)
            {
                var paths = GetManagedPaths(project);
                string choice = ChoicePath(project);
                if ((File.Exists(choice) && new FileInfo(choice).Length > 1024 * 1024) ||
                    (File.Exists(paths.StatePath) && new FileInfo(paths.StatePath).Length > 1024 * 1024))
                    throw new InvalidDataException("项目选择或登记超过可核对的大小。");
                bool transaction = File.Exists(paths.TransactionPath);
                bool staging = Directory.Exists(paths.StagingRoot);
                string choiceHash = File.Exists(choice) ? ComputeFileHash(choice) : null;
                string stateHash = File.Exists(paths.StatePath) ? ComputeFileHash(paths.StatePath) : null;
                string fingerprint = DigestText(new JArray(project, choiceHash, stateHash, transaction, staging)
                    .ToString(Formatting.None));
                if (transaction || staging) return (null, true, fingerprint);
                try
                {
                    var state = ReadJsonObjectIfExists(paths.StatePath);
                    var managed = ValidateTransactionState(state, "state", paths.StatePath, true);
                    bool selected = (int?)state?["schemaVersion"] == c_SelectionSchema;
                    if ((state != null && state["schemaVersion"]?.Type != JTokenType.Integer) ||
                        selected != (choiceHash != null) || (selected && (string)state["selectionHash"] != choiceHash))
                        return (null, true, fingerprint);
                    string text = selected ? new UTF8Encoding(false, true).GetString(File.ReadAllBytes(choice)) : null;
                    if (selected && PlugPals.SelectionMode(text, out _, out _) == "off" &&
                        (managed.Count != 0 || ClosedEntryConflicts(paths.TargetRoot, managed, ResolveAgentsRoot).Any()))
                        return (null, true, fingerprint);
                    if ((selected && DigestText(text) != choiceHash) ||
                        stateHash != (File.Exists(paths.StatePath) ? ComputeFileHash(paths.StatePath) : null))
                        return (null, true, fingerprint);
                    return (text, false, fingerprint);
                }
                catch (Exception) { return (null, true, fingerprint); }
            }

            /// <summary>卸载前只读核对团队选择和受管登记。旧版内置制作技能不依赖独立包。</summary>
            internal static string StudioExitIssue(string project, out string fingerprint)
            {
                fingerprint = null;
                try
                {
                    project = NormalizeDirectory(project, "项目根目录");
                    var paths = GetManagedPaths(project);
                    if (File.Exists(paths.TransactionPath) || Directory.Exists(paths.StagingRoot))
                        return "项目入口仍有未完成的同步，请在 PlugPals 先检查并完成恢复。";
                    string choice = ChoicePath(project);
                    bool hasChoice = File.Exists(choice);
                    bool hasState = File.Exists(paths.StatePath);
                    if ((hasChoice && new FileInfo(choice).Length > 1024 * 1024) ||
                        (hasState && new FileInfo(paths.StatePath).Length > 1024 * 1024))
                        return "入口登记或项目选择过大，请先核对项目状态。";
                    string stateHash = hasState ? ComputeFileHash(paths.StatePath) : null;
                    string choiceHash = hasChoice ? ComputeFileHash(choice) : null;
                    var state = ReadJsonObjectIfExists(paths.StatePath);
                    var managed = ValidateTransactionState(state, "state", paths.StatePath, true);
                    bool selected = (int?)state?["schemaVersion"] == c_SelectionSchema;
                    if (selected != hasChoice || (selected && (string)state["selectionHash"] != choiceHash))
                        return "项目选择和入口登记不一致，请先在 PlugPals 检查项目。";
                    if (selected)
                    {
                        var text = new UTF8Encoding(false, true).GetString(File.ReadAllBytes(choice));
                        string mode = PlugPals.SelectionMode(text, out var enabled, out _);
                        if ((mode != "off" && (mode == "all" || enabled.Count != 0)) ||
                            managed.Properties().Any(p => p.Name.StartsWith("nova-project-game-", StringComparison.Ordinal)))
                            return "制作入口仍在使用。请先在 Game Studios 详情清空制作选择，保留所需工程入口，预览并应用。若不再需要任何入口，可选择关闭官方入口。";
                        if (mode == "off" && managed.Count != 0)
                            return "关闭尚未完成，请先检查入口同步。";
                        // 清空制作、保留工程时仍可能从备份恢复同名入口。卸载前和取得锁后均要检查。
                        var residual = ClosedEntryConflicts(paths.TargetRoot, managed, ResolveAgentsRoot,
                            prefix: "nova-project-game-").FirstOrDefault();
                        if (residual != null)
                            return $"仍有与制作技能 {residual.Id} 同名的入口或链接。请保留原件，核对归属后再卸载。";
                        if (state["studioVersion"].Type == JTokenType.Null)
                        {
                            PlugPals.FrameworkMode(text);
                            if (mode != "off" && !new HashSet<string>(managed.Properties().Select(p => p.Name), StringComparer.Ordinal)
                                .SetEquals(JObject.Parse(text)["frameworkSkills"].Values<string>()))
                                return "工程入口与选择不一致，请先检查项目。";
                        }
                        else if (mode != "off" || PlugPals.StudioPin((string)state["studioVersion"]) != (string)state["studioDigest"])
                            return "工程入口仍与制作包绑定，请先在 Game Studios 详情重新预览并应用工程选择。";
                        if (DigestText(text) != choiceHash) return "核对期间项目选择已变化，请重新检查。";
                    }
                    if (hasChoice != File.Exists(choice) || hasState != File.Exists(paths.StatePath) ||
                        (hasChoice && ComputeFileHash(choice) != choiceHash) ||
                        (hasState && ComputeFileHash(paths.StatePath) != stateHash) ||
                        File.Exists(paths.TransactionPath) || Directory.Exists(paths.StagingRoot))
                        return "核对期间项目入口发生变化，请重新检查。";
                    fingerprint = DigestText(new JArray(project, choiceHash, stateHash).ToString(Formatting.None));
                    return null;
                }
                catch (Exception)
                {
                    return "无法确认制作入口是否已停用。请先检查项目选择、登记与恢复状态，原文件已保留。";
                }
            }

            /// <summary>与职责同步共用互斥锁。只在正式卸载时持有，并在写清单前再次比对计划。</summary>
            internal static string TryLockStudioExit(string project, string expected, out IDisposable lease)
            {
                lease = null;
                if (string.IsNullOrEmpty(expected)) return "制作入口未完成卸载前的核对。";
                string issue = StudioExitIssue(project, out string actual);
                if (issue != null || actual != expected)
                    return issue ?? "项目选择或登记已变化，请重新计划卸载。";
                ProjectionLock gate;
                try { gate = AcquireProjectionLock(GetManagedPaths(NormalizeDirectory(project, "项目根目录"))); }
                catch (Exception) { return "无法锁定项目入口，请等待同步结束后重新检查。"; }
                issue = StudioExitIssue(project, out actual);
                if (issue == null && actual == expected)
                {
                    lease = gate;
                    return null;
                }
                gate.Dispose();
                return issue ?? "项目选择或登记已变化，请重新计划卸载。";
            }

            /// <summary>项目已声明选择时拒绝旧全量同步和自动续传。</summary>
            private static void RequireLegacyProjection(string project)
            {
                if (HasSelection(project))
                    throw new InvalidOperationException("项目已有协作选择，请在 PlugPals 检查，已停止全量同步。");
            }

            /// <summary>在移动每个入口及写入登记前检查团队选择是否仍对应本批计划。</summary>
            private static void CheckProjectionChoice(string project, ReconcilePlan selection)
            {
                if (selection == null)
                {
                    RequireLegacyProjection(project);
                    return;
                }
                if (ComputeFileHash(ChoicePath(project)) != (string)selection.FinalState["selectionHash"])
                    throw new InvalidOperationException("项目选择已变化，保留事务，请重新检查。");
            }

            /// <summary>按无字节序标记的 UTF-8 字节计算选择或预览摘要。</summary>
            private static string DigestText(string value)
            {
                using (var hash = SHA256.Create())
                    return BytesToLowerHex(hash.ComputeHash(Encoding.UTF8.GetBytes(value)));
            }

            /// <summary>为仅含一份技能说明的目录计算与受管目录相同的摘要。</summary>
            private static string EntryHash(byte[] entry)
            {
                // 与完整目录的排序及分隔符完全相同，仅允许一个 SKILL.md。
                using (var hash = SHA256.Create())
                {
                    AppendHashBytes(hash, Encoding.UTF8.GetBytes("SKILL.md\0"));
                    AppendHashBytes(hash, entry);
                    hash.TransformFinalBlock(new byte[] { 0 }, 0, 1);
                    return BytesToLowerHex(hash.Hash);
                }
            }

            /// <summary>校验版本 2 的固定字段、包身份、摘要及修订号。</summary>
            private static void ValidateSelectionHeader(JObject state, string path)
            {
                var fields = new HashSet<string>(s_StateFields, StringComparer.Ordinal)
                    { "selectionHash", "studioVersion", "studioDigest", "revision" };
                // 早期预览没有来源摘要，只能用来规划重新绑定，不能据此取用正文。
                if (state["studioSourceHash"] != null)
                {
                    fields.Add("studioSourceHash");
                    if (state["studioSourceHash"].Type != JTokenType.String || state["studioVersion"]?.Type != JTokenType.String ||
                        !(state["managed"] is JObject records) ||
                        !records.Properties().Any(entry => entry.Name.StartsWith("nova-project-game-", StringComparison.Ordinal)))
                        throw new InvalidOperationException("制作来源与登记范围不一致。");
                    ValidateHash((string)state["studioSourceHash"], "studioSourceHash");
                }
                ValidateObjectFields(state, fields, fields, "职责选择登记");
                ValidateStateHeader(state, c_SelectionSchema, path);
                ValidateHash((string)state["selectionHash"], "selectionHash");
                bool engineeringOnly = state["studioVersion"].Type == JTokenType.Null &&
                    state["studioDigest"].Type == JTokenType.Null;
                if (!engineeringOnly) ValidateHash((string)state["studioDigest"], "studioDigest");
                if (engineeringOnly && state["managed"] is JObject owned &&
                    owned.Properties().Any(entry => entry.Name.StartsWith("nova-project-game-", StringComparison.Ordinal)))
                    throw new InvalidOperationException("工程登记中含制作入口，保留原选择。");
                if (state["schemaVersion"].Type != JTokenType.Integer || state["revision"].Type != JTokenType.Integer ||
                    (long)state["revision"] < 1 || (!engineeringOnly && (state["studioVersion"].Type != JTokenType.String ||
                    string.IsNullOrEmpty((string)state["studioVersion"]))))
                    throw new InvalidOperationException("协作选择的修订或版本无效。");
            }

            /// <summary>
            /// 留存包按原始完整登记核对，过渡版另核对实际副本与固定缓存坐标下的完整摘要。不能从工程学习基线。
            /// 依次对包名、版本、目录摘要及按编号排序的每项编号、原文摘要、副本摘要按 UTF-8 逐行计算。
            /// 匹配只证明本次预览所需的旧内容身份，实际目录仍须逐项检查并由用户确认整批操作。
            /// </summary>
            private static bool KnownFullProjection(JObject previous, JObject managed, string currentVersion,
                ManagedPaths paths, JObject transaction)
            {
                if (previous["schemaVersion"]?.Type != JTokenType.Integer || (int?)previous["schemaVersion"] != c_StateSchemaVersion ||
                    previous["package"]?.Type != JTokenType.String || managed.Count != 44 ||
                    previous["packageVersion"]?.Type != JTokenType.String || previous["catalogHash"]?.Type != JTokenType.String)
                    return false;
                string version = (string)previous["packageVersion"];
                string expected = version switch
                {
                    "0.7.36" => "8f23618039ffd0f4e4f02c063a088a2279352997ef37aaeb4888619466e50937",
                    "0.7.37" => "0ab5d1143513a6e3f37d2b2848e4064cccbe5a3004297e4979d8a5b78b490127",
                    "0.7.38" => "ade9cc283bc6e3a021f181c202d7fa879e000af529007dafaf676e67bb597a17",
                    _ => null
                };
                if (expected == null || !PlugPals.IsNewerFrameworkRelease(currentVersion, version)) return false;
                bool transition = version == "0.7.38";
                string cacheId = null;
                var fields = new List<string> { (string)previous["package"], version, (string)previous["catalogHash"] };
                foreach (var item in managed.Properties().OrderBy(p => p.Name, StringComparer.Ordinal))
                {
                    fields.Add(item.Name);
                    fields.Add(ReadManagedHash(item.Value, "sourceHash", item.Name));
                    string targetHash = ReadManagedHash(item.Value, "targetHash", item.Name);
                    if (transition)
                    {
                        string target = Path.Combine(paths.TargetRoot, item.Name);
                        string original = PreviousDirectory(target, paths.StagingRoot, transaction);
                        if (original == null || IsReparsePoint(original) || !Directory.Exists(original)) return false;
                        string normalized = ComputeDirectoryDigests(original, null, null, true, out string actual,
                            normalizeProjection: NormalizeLinks);
                        if (actual != targetHash || HasEmptySkillFolder(original)) return false;
                        targetHash = normalized;
                    }
                    fields.Add(targetHash);
                }
                return (!transition || cacheId != null) && DigestText(string.Join("\n", fields) + "\n") == expected;

                // 包归档的摘要决定 UPM 目录名，不能在该包中预写自身摘要。只归一化全批唯一的缓存编号。
                byte[] NormalizeLinks(string relative, byte[] bytes)
                {
                    string extension = Path.GetExtension(relative);
                    if (!string.Equals(extension, ".md", StringComparison.OrdinalIgnoreCase) &&
                        !string.Equals(extension, ".markdown", StringComparison.OrdinalIgnoreCase)) return bytes;
                    var utf8 = new UTF8Encoding(false, true);
                    string prefix = "../Library/PackageCache/" + c_FrameworkPackageName + "%40";
                    string text = Regex.Replace(utf8.GetString(bytes), Regex.Escape(prefix) + "([0-9a-f]{12})/", match =>
                    {
                        string id = match.Groups[1].Value;
                        if (cacheId != null && cacheId != id)
                            throw new InvalidOperationException("旧版入口指向不同 Framework 缓存，保留原件并核对原版本。");
                        cacheId = id;
                        return prefix + "000000000000/";
                    });
                    return utf8.GetBytes(text);
                }
            }

            /// <summary>只在项目自身的标准 UPM 目录中使用已核准的迁移和链接更新规则。</summary>
            private static bool IsFrameworkCache(string project, string agents)
            {
                string cache = Path.Combine(project, "Library", "PackageCache");
                string root = Directory.GetParent(agents).FullName;
                return Path.GetDirectoryName(root) == cache && !IsReparsePoint(cache) && !IsReparsePoint(root) &&
                    Regex.IsMatch(Path.GetFileName(root), @"\A" + Regex.Escape(c_FrameworkPackageName) + @"@[0-9a-f]{12}\z");
            }

            /// <summary>再次从已核验的包推导原有目录归属。锁文件中的任意哈希不能单独授予删除权。</summary>
            private static bool MatchesPreviousEntry(string id, JToken entry, string previousStudio,
                Dictionary<string, byte[]> entries, string agents, string target, Dictionary<string, CatalogSkill> catalog,
                out string relocated)
            {
                relocated = null;
                string source = ReadManagedHash(entry, "sourceHash", id);
                string projected = ReadManagedHash(entry, "targetHash", id);
                if (previousStudio != null && entries.TryGetValue(id, out byte[] bytes))
                {
                    if (source != projected) return false;
                    string text = Encoding.UTF8.GetString(bytes);
                    int end = text.IndexOf("\n---\n", StringComparison.Ordinal);
                    return end >= 0 && EntryHash(PlugPals.StudioEntry(text.Substring(0, end + 5), previousStudio)) == projected;
                }

                if (!catalog.TryGetValue(id, out var row)) return false;
                string directory = GetSafeChild(agents, row.RelativePath, id);
                if (source == projected) return ComputeTreeHash(directory) == source;
                string actual = ComputeDirectoryDigests(directory, target, agents, true, out string original);
                if (original == source && actual != projected) relocated = actual;
                return original == source && actual == projected;
            }

            /// <summary>中断更新已移走旧目录时，只使用本次事务的备份。调用方仍须核对内容。</summary>
            private static string PreviousDirectory(string target, string staging, JObject transaction)
            {
                string original = target;
                if (transaction != null)
                {
                    string tx = (string)transaction["transactionId"];
                    if (tx == null || !Regex.IsMatch(tx, @"\A[0-9a-f]{32}\z")) return null;
                    string batch = Path.Combine(staging, tx);
                    string backups = Path.Combine(batch, "backup");
                    if (IsReparsePoint(batch) || IsReparsePoint(backups)) return null;
                    string backup = Path.Combine(backups, Path.GetFileName(target));
                    if (IsReparsePoint(backup)) return null;
                    if (Directory.Exists(backup)) original = backup;
                }
                return original;
            }

            /// <summary>仅从内容完整的原入口提取固定格式的缓存标识。</summary>
            private static string PreviousCacheId(string target, string staging, JObject transaction, string expected)
            {
                string original = PreviousDirectory(target, staging, transaction);
                if (original == null || !DirectoryHashEquals(original, expected)) return null;
                string skill = Path.Combine(original, "SKILL.md");
                if (!File.Exists(skill) || IsReparsePoint(skill) || new FileInfo(skill).Length > 1024 * 1024) return null;
                string prefix = "../Library/PackageCache/" + c_FrameworkPackageName + "%40";
                var ids = Regex.Matches(File.ReadAllText(skill), Regex.Escape(prefix) + "([0-9a-f]{12})/")
                    .Cast<Match>().Select(m => m.Groups[1].Value).Distinct(StringComparer.Ordinal).Take(2).ToArray();
                return ids.Length == 1 ? ids[0] : null;
            }

            /// <summary>同一工程的 UPM 缓存换位时，从当前包重新生成整个旧副本。旧路径只参与相对链接计算。</summary>
            private static bool ReproducesPreviousProjection(string project, string agents, string directory,
                string target, string staging, JObject transaction, string expected, string sourceHash)
            {
                string cache = Path.Combine(project, "Library", "PackageCache");
                string root = Directory.GetParent(agents).FullName;
                if (!IsFrameworkCache(project, agents)) return false;
                string id = PreviousCacheId(target, staging, transaction, expected);
                if (id == null) return false;
                string previous = Path.Combine(cache, c_FrameworkPackageName + "@" + id);
                if (previous == root) return false;
                string digest = ComputeDirectoryDigests(directory, target, agents, true, out string original, previous);
                return original == sourceHash && digest == expected;
            }

            /// <summary>关闭时只报告官方清单内未登记的同名入口，不读取正文、不沿链接探查或认领目录。</summary>
            /// <param name="root">已经核过路径的项目技能目录。</param>
            /// <param name="managed">原登记内的入口由正常迁移计划逐项验证和处理。</param>
            /// <param name="agents">仅在存在候选目录且计划尚未提供清单时解析 Framework。</param>
            /// <param name="official">本次计划已验证的工程与制作技能编号。</param>
            /// <param name="prefix">只筛选本次退出检查涉及的候选目录。归属仍由完整的官方编号判断。</param>
            /// <returns>不能据此宣布关闭完成的冲突。</returns>
            private static IEnumerable<ReconcileConflict> ClosedEntryConflicts(string root, JObject managed,
                Func<string> agents, IEnumerable<string> official = null, string prefix = c_ProjectSkillIdPrefix)
            {
                if (!Directory.Exists(root)) yield break;
                // 前缀仅用于避免无关项目加载清单。最终由官方编号与文件系统实际路径共同判断。
                var candidates = new HashSet<string>(Directory.EnumerateFileSystemEntries(root)
                    .Select(path => Path.GetFileName(path))
                    .Where(name => name.StartsWith(prefix, StringComparison.OrdinalIgnoreCase)),
                    StringComparer.OrdinalIgnoreCase);
                if (candidates.Count == 0) yield break;
                var ids = official ?? LoadAndValidateCatalog(agents(), out _, out _).Select(item => item.Id);
                foreach (string id in ids.Where(candidates.Contains).OrderBy(name => name, StringComparer.Ordinal))
                {
                    if (managed[id] != null) continue;
                    string directory = Path.Combine(root, id);
                    string marker = Path.Combine(directory, "SKILL.md");
                    if (IsReparsePoint(directory) || (Directory.Exists(directory) && IsReparsePoint(marker)))
                        yield return new ReconcileConflict(id, "unsafe-link");
                    else if (File.Exists(marker))
                        yield return new ReconcileConflict(id, "unowned-collision");
                }
            }

            /// <summary>只检查已校验入口路径本身的属性。链接、同名文件与访问失败均无法证明目录存在或缺失。</summary>
            private static bool? ObserveEntryDirectory(string target)
            {
                try
                {
                    var attributes = File.GetAttributes(target);
                    if ((attributes & (FileAttributes.ReparsePoint | FileAttributes.Directory)) == FileAttributes.Directory)
                        return true;
                }
                catch (FileNotFoundException) { return false; }
                catch (DirectoryNotFoundException) { return false; }
                catch (Exception error) when (error is IOException || error is UnauthorizedAccessException ||
                    error is System.Security.SecurityException)
                {
                    // 补充提示失败仍须保留原来的归属冲突。
                    return null;
                }
                return null;
            }

            /// <summary>一次性计算整组增删和冲突。不允许从部分成功的迁移推断已经停用。</summary>
            private static ReconcilePlan PlanSelection(PlugPals.StudioSource current, string trustedDigest, string agents,
                bool dryRun, out SelectionPreview preview)
            {
                string project = NormalizeDirectory(current.Project, "项目根目录");
                agents = NormalizeDirectory(agents, "Framework Agents");
                if (project != current.Project || File.Exists(Path.Combine(project, ".nova", "WORKFLOW.md")))
                    throw new InvalidOperationException("不能向开发仓写入消费项目的协作入口。");
                var paths = GetManagedPaths(project);
                string choice = ChoicePath(project);
                string beforeChoice = current.IsDraft ? current.OriginalSelection : current.Selection;
                if (string.IsNullOrEmpty(current.Selection) || (beforeChoice == null ?
                    File.Exists(choice) : DigestText(beforeChoice) != ComputeFileHash(choice)))
                    throw new InvalidOperationException("项目选择已变化，请重新预览。");
                if (current.IsDraft && current.Selection != FormatSelectionDraft(JObject.Parse(current.Selection)))
                    throw new InvalidOperationException("项目选择草稿格式无效。");

                var entries = new Dictionary<string, byte[]>(StringComparer.Ordinal);
                var wanted = new HashSet<string>(StringComparer.Ordinal);
                if (current.FrameworkOnly)
                {
                    if (trustedDigest != null || current.Revision < 1 || string.IsNullOrEmpty(current.Root) ||
                        Path.GetFullPath(Path.Combine(current.Root, "Agents")) != agents)
                        throw new InvalidOperationException("无法核对工程入口来源，请重新检查 Framework。");
                    PlugPals.FrameworkMode(current.Selection);
                    if (current.IsDraft && beforeChoice != null) PlugPals.FrameworkMode(beforeChoice);
                }
                else wanted.UnionWith(PlugPals.InspectStudio(current, trustedDigest, entries).Skills);
                var catalog = LoadAndValidateCatalog(agents, out JObject definition, out JObject package)
                    .ToDictionary(row => row.Id, StringComparer.Ordinal);
                var framework = ReadFrameworkGroups(agents, definition, catalog);
                if (framework.Overlaps(entries.Keys))
                    throw new InvalidOperationException("有多个包提供相同入口，请先核对版本。");
                string version = ReadRequiredString(package, "version", "Framework package.json");
                if (current.FrameworkOnly && current.Version != version)
                    throw new InvalidOperationException("Framework 版本已变化，请重新检查工程入口。");
                string catalogHash = ComputeFileHash(Path.Combine(agents, c_CatalogFileName));
                var transaction = ReadJsonObjectIfExists(paths.TransactionPath);
                bool recovering = transaction != null;
                if (current.IsDraft && recovering)
                    throw new InvalidOperationException("请先按已保存的项目选择完成入口恢复。");
                if (recovering && ((int?)transaction["schemaVersion"] != c_SelectionSchema ||
                    !(transaction["pending"] is JArray)))
                    throw new InvalidOperationException("存在其他版本的技能事务。请先恢复原同步现场。");
                if (!recovering && Directory.Exists(paths.StagingRoot))
                    throw new InvalidOperationException("存在未登记的技能暂存目录，保留原状。");

                var state = ReadJsonObjectIfExists(paths.StatePath);
                var previous = recovering ? transaction["previousState"] as JObject : state;
                var old = ValidateTransactionState(previous, "previousState", paths.StatePath, true);
                var engineering = FrameworkSelection(current.Selection, old, framework, catalog, agents);
                bool lightweight = (int?)previous?["schemaVersion"] == c_SelectionSchema;
                string previousStudio = lightweight ? (string)previous["studioVersion"] : null;
                if (previousStudio != null && PlugPals.StudioPin(previousStudio) != (string)previous["studioDigest"])
                    throw new InvalidOperationException("原制作包与受管登记不匹配，请核对旧版来源。");
                if (lightweight && current.FrameworkOnly && old.Properties().Any(p => !framework.Contains(p.Name)))
                    throw new InvalidOperationException("尚有制作入口，请从 Game Studios 包详情完成核对。");
                bool legacyUpgrade = !lightweight && previous != null && ((string)previous["catalogHash"] != catalogHash ||
                    (string)previous["packageVersion"] != version);
                if (legacyUpgrade && (!IsFrameworkCache(project, agents) ||
                    !new HashSet<string>(old.Properties().Select(p => p.Name), StringComparer.Ordinal).SetEquals(catalog.Keys) ||
                    !KnownFullProjection(previous, old, version, paths, transaction)))
                    throw new InvalidOperationException("旧项目登记与当前 Framework 不一致，且无法核实完整旧版入口。请保留原件并核对原版本。");

                var added = new List<string>();
                var updated = new List<string>();
                var removed = new List<string>();
                var unchanged = new List<string>();
                var conflicts = new List<ReconcileConflict>();
                var unverifiedDirectories = new Dictionary<string, bool>(StringComparer.Ordinal);
                if (PlugPals.SelectionMode(current.Selection, out _, out _) == "off")
                    conflicts.AddRange(ClosedEntryConflicts(paths.TargetRoot, old, () => agents,
                        catalog.Keys.Union(entries.Keys, StringComparer.Ordinal)));
                var actions = new List<PlannedAction>();
                var managed = new JObject();
                foreach (string id in old.Properties().Select(p => p.Name).Union(wanted, StringComparer.Ordinal)
                             .Union(engineering, StringComparer.Ordinal)
                             .OrderBy(id => id, StringComparer.Ordinal))
                {
                    string target = Path.Combine(paths.TargetRoot, id);
                    JToken record = old[id];
                    string before = record == null ? null : ReadManagedHash(record, "targetHash", id);
                    bool studio = wanted.Contains(id);
                    bool keep = studio || engineering.Contains(id);
                    byte[] bytes = studio ? entries[id] : null;
                    string relocated = null;
                    if (record != null && !legacyUpgrade && !MatchesPreviousEntry(id, record, previousStudio, entries, agents, target, catalog,
                            out relocated) &&
                        (relocated == null || !lightweight || !engineering.Contains(id) ||
                         !ReproducesPreviousProjection(project, agents, GetSafeChild(agents, catalog[id].RelativePath, id),
                             target, paths.StagingRoot, transaction, before, ReadManagedHash(record, "sourceHash", id))))
                    {
                        conflicts.Add(new ReconcileConflict(id, "unverified-owner"));
                        // 中断恢复期间目录可能暂存在备份区，不把中间状态当作缺失报告。
                        if (dryRun && !recovering && (catalog.ContainsKey(id) || entries.ContainsKey(id)) &&
                            ObserveEntryDirectory(target) is bool present)
                            unverifiedDirectories[id] = present;
                        continue;
                    }

                    // 已核准的旧全量包按新版本重算正文与链接。职责模式的同内容换位仍只更新链接。
                    string directory = null;
                    string after = studio ? EntryHash(bytes) : null;
                    string sourceHash = after;
                    if (engineering.Contains(id))
                    {
                        directory = GetSafeChild(agents, catalog[id].RelativePath, id);
                        if (record == null || legacyUpgrade)
                            after = ComputeDirectoryDigests(directory, target, agents, true, out sourceHash);
                        else
                        {
                            sourceHash = ReadManagedHash(record, "sourceHash", id);
                            after = relocated ?? before;
                        }
                    }

                    if (!recovering || before == after)
                    {
                        string conflict = null;
                        if (IsReparsePoint(target)) conflict = "unsafe-link";
                        else if (record == null)
                        {
                            if (File.Exists(target) || Directory.Exists(target)) conflict = "unowned-collision";
                        }
                        else if (File.Exists(target)) conflict = "modified-managed";
                        else if (!Directory.Exists(target)) conflict = "missing-managed";
                        else if (lightweight && entries.ContainsKey(id) && (Directory.GetFileSystemEntries(target).Length != 1 ||
                            !File.Exists(Path.Combine(target, "SKILL.md")))) conflict = "modified-managed";
                        else if (!DirectoryHashEquals(target, before) || HasEmptySkillFolder(target)) conflict = "modified-managed";
                        if (conflict != null)
                        {
                            conflicts.Add(new ReconcileConflict(id, conflict));
                            continue;
                        }
                    }

                    if (keep) managed[id] = CreateManagedEntry(sourceHash, after);
                    if (before == after)
                    {
                        unchanged.Add(id);
                        continue;
                    }
                    string operation = !keep ? "remove" : before == null ? "add" : "update";
                    (!keep ? removed : before == null ? added : updated).Add(id);
                    actions.Add(new PlannedAction(operation, id, directory, sourceHash, before, after, agents) { EntryBytes = bytes });
                }

                var final = CreateState(version, catalogHash, managed);
                final["schemaVersion"] = c_SelectionSchema;
                final["selectionHash"] = DigestText(current.Selection);
                // 显式使用 JSON null，避免空字符串类型的 JValue 在事务落盘再读取后发生类型变化。
                bool engineeringOnly = current.FrameworkOnly || (wanted.Count == 0 && engineering.Count != 0);
                final["studioVersion"] = engineeringOnly ? JValue.CreateNull() : new JValue(current.Version);
                final["studioDigest"] = engineeringOnly ? JValue.CreateNull() : new JValue(trustedDigest);
                bool sourceRebind = false;
                if (wanted.Count != 0)
                {
                    // 只记录项目本地绑定的摘要。缓存移动或换仓后，即使同版本、同字节，也须显式复核。
                    string sourceHash = DigestText(new JArray(project, PlugPals.c_StudioPackageName,
                        current.Registry.TrimEnd('/'), Path.GetFullPath(current.Root), current.Version, trustedDigest)
                        .ToString(Formatting.None));
                    final["studioSourceHash"] = sourceHash;
                    sourceRebind = previousStudio != null && old.Properties().Any(p =>
                        p.Name.StartsWith("nova-project-game-", StringComparison.Ordinal)) &&
                        (string)previous["studioSourceHash"] != sourceHash;
                }
                long revision = lightweight ? (long)previous["revision"] : 0;
                final["revision"] = revision;
                bool changed = !JToken.DeepEquals(previous, final);
                if (changed) final["revision"] = checked(++revision);
                var result = new ReconcileResult(agents, version, added.AsReadOnly(), updated.AsReadOnly(),
                    removed.AsReadOnly(), unchanged.AsReadOnly(), conflicts.AsReadOnly(), dryRun);
                var plan = new ReconcilePlan(paths.TargetRoot, paths.StatePath, previous, final, actions, result);
                if (recovering)
                {
                    ValidateTransaction(transaction, paths.TransactionPath, out string tx, out _, out _, out _,
                        out JArray pending, plan);
                    EnsureStateUnchanged(state, previous, final, "选择恢复前");
                    VerifyRecoveryFiles(paths.TargetRoot, Path.Combine(paths.StagingRoot, tx), pending, false, true);
                }
                var proof = new JArray(project, agents, current.Registry, current.Root, current.Generation, beforeChoice, previous, final, transaction,
                    ComputeFileHash(Path.Combine(agents, "collaboration-modules.json")));
                // 只在显式预览时整理展示信息，实际同步和可用性检查沿用原有校验。
                IReadOnlyList<(string Workflow, IReadOnlyList<string> Operations)> dependencies = dryRun
                    ? engineering.Where(id => catalog[id].Requires.Count != 0).OrderBy(id => id, StringComparer.Ordinal)
                        .Select(id => (id, catalog[id].Requires)).ToList().AsReadOnly()
                    : Array.Empty<(string, IReadOnlyList<string>)>();
                preview = new SelectionPreview(result, DigestText(proof.ToString(Formatting.None)), recovering, changed, revision,
                    dependencies, sourceRebind, legacyUpgrade ? (string)previous["packageVersion"] : null, unverifiedDirectories);
                return plan;
            }

            /// <summary>显式预览。只使用本轮已核验的来源，不默认从项目选择推断安装许可。</summary>
            internal static SelectionPreview PreviewSelection(PlugPals.StudioSource current, string trustedDigest, string agents)
            {
                PlanSelection(current, trustedDigest, agents, true, out SelectionPreview snapshot);
                return snapshot;
            }

            /// <summary>在跨语言互斥锁内重算预览，整组无冲突才允许迁移或续传。</summary>
            internal static ReconcileResult ApplySelection(SelectionPreview approved, Func<PlugPals.StudioSource> resolve,
                string trustedDigest, string agents)
            {
                if (approved == null || approved.Changes.Conflicts.Count != 0 || resolve == null)
                    throw new InvalidOperationException("请先核对入口冲突并重新预览。");
                string project = NormalizeDirectory(resolve().Project, "项目根目录");
                if (File.Exists(Path.Combine(project, ".nova", "WORKFLOW.md")))
                    throw new InvalidOperationException("开发仓不能应用消费项目的职责选择。");
                if (!approved.RegistrationChanges && !approved.Recovering)
                {
                    // 幂等复核不取得写锁，连 Library 中的锁元数据也保持不变。
                    var check = PlanSelection(resolve(), trustedDigest, agents, false, out SelectionPreview fresh);
                    if (fresh.Fingerprint != approved.Fingerprint || fresh.Changes.Conflicts.Count != 0 ||
                        fresh.RegistrationChanges || fresh.Recovering || check.Actions.Count != 0)
                        throw new InvalidOperationException("入口或选择已变化，请重新核对。");
                    return check.Result;
                }
                using (AcquireProjectionLock(GetManagedPaths(project)))
                {
                    var source = resolve();
                    if (source.Project != project) throw new InvalidOperationException("当前项目已切换。");
                    var plan = PlanSelection(source, trustedDigest, agents, false, out SelectionPreview live);
                    if (approved.Fingerprint != live.Fingerprint || live.Changes.Conflicts.Count != 0)
                        throw new InvalidOperationException("入口、项目或包信息已变动，请重新预览。");
                    var paths = GetManagedPaths(project);
                    if (!live.Recovering)
                    {
                        if (!JToken.DeepEquals(ReadJsonObjectIfExists(paths.StatePath), plan.PreviousState) ||
                            File.Exists(paths.TransactionPath) || Directory.Exists(paths.StagingRoot))
                            throw new InvalidOperationException("协作登记已变化，保留现场。");
                        if (source.IsDraft)
                        {
                            // 先保存明确的团队意图。中断时旧入口会立即停止供稿，不能由全量桥擅自恢复。
                            string choice = ChoicePath(project);
                            if (source.OriginalSelection == null ? File.Exists(choice) :
                                ComputeFileHash(choice) != DigestText(source.OriginalSelection))
                                throw new InvalidOperationException("项目选择已由其他成员修改。");
                            try
                            {
                                // 原样写入已核验并计算摘要的草稿，避免平台再次序列化改变换行。
                                WriteTextAtomically(choice, source.Selection);
                            }
                            catch (Exception error) when (error is IOException || error is UnauthorizedAccessException)
                            {
                                throw new InvalidOperationException("未能确认项目选择已保存，本次未开始同步入口。" +
                                    "请检查 ProjectSettings/Nova 的写入权限和可用空间，再重新检查项目选择。", error);
                            }
                        }
                        CheckProjectionChoice(project, plan);
                    }
                    try
                    {
                        if (!live.Recovering)
                        {
                            if (plan.Actions.Count == 0)
                            {
                                if (live.RegistrationChanges) WriteJsonAtomically(paths.StatePath, plan.FinalState);
                                return plan.Result;
                            }
                            BeginTransaction(project, plan);
                        }
                        if (!ResumeTransaction(project, GetManagedPaths(project), selection: plan))
                            throw new InvalidOperationException("未找到已登记的选择事务。");
                        return plan.Result;
                    }
                    catch (Exception error) when (error is IOException || error is UnauthorizedAccessException)
                    {
                        string next = File.Exists(paths.TransactionPath)
                            ? "请保留事务和暂存文件，按原选择重新预览，核对后恢复入口同步。"
                            : Directory.Exists(paths.StagingRoot)
                                ? "请保留暂存文件，核对备份和登记，暂勿重试。"
                                : "请重新检查项目，按已保存的选择预览并核对变更。";
                        throw new InvalidOperationException("项目选择已保存，本机入口同步未完成。请暂停使用旧入口，" +
                            "检查 .agents 与 .agents/skills 的写入权限和可用空间。" + next, error);
                    }
                }
            }

            /// <summary>关闭的项目不依赖可选包。主机、必需依赖和个人授权仍走各自的检查。</summary>
            internal static ToolchainItem InspectSelectionSkills(string project, Func<PlugPals.StudioSource> resolve, Func<string> agents,
                Func<PlugPals.StudioSource> resolveFramework = null)
            {
                const string label = "Nova Skills 项目选择";
                try
                {
                    var paths = GetManagedPaths(project);
                    string choice = ChoicePath(project);
                    if (File.Exists(paths.TransactionPath) || Directory.Exists(paths.StagingRoot) ||
                        !File.Exists(choice) || new FileInfo(choice).Length > 1024 * 1024)
                        throw new InvalidOperationException("项目选择或同步未完成。");
                    var text = new UTF8Encoding(false, true).GetString(File.ReadAllBytes(choice));
                    if (PlugPals.SelectionMode(text, out _, out _) == "off")
                    {
                        var state = ReadJsonObject(paths.StatePath);
                        var managed = ValidateTransactionState(state, "state", paths.StatePath, true);
                        if (state["studioVersion"]?.Type == JTokenType.Null) PlugPals.FrameworkMode(text);
                        if ((int)state["schemaVersion"] != c_SelectionSchema || managed.Count != 0 ||
                            DigestText(text) != (string)state["selectionHash"] || ComputeFileHash(choice) != DigestText(text))
                            throw new InvalidOperationException("关闭选择尚未完成。");
                        var conflict = ClosedEntryConflicts(paths.TargetRoot, managed, agents).FirstOrDefault();
                        if (conflict != null)
                            return new ToolchainItem("nova-skills", label, "blocked",
                                $"已选择关闭，仍有与 {conflict.Id} 同名的入口或链接。",
                                "保留原件，到 PlugPals「本地项目职责」核对归属。勿按名称删除或运行旧版全量同步。", false);
                        return new ToolchainItem("nova-skills", label, "success", "项目已关闭官方技能入口。未检查可选制作包或当前会话的发现状态。");
                    }
                    bool onlyFramework = ReadJsonObject(paths.StatePath)["studioVersion"]?.Type == JTokenType.Null;
                    var source = onlyFramework ? (resolveFramework ?? PlugPals.CurrentFrameworkInstallation)() : resolve();
                    if (source.FrameworkOnly != onlyFramework || source.Project != project || source.Selection != text)
                        throw new InvalidOperationException("项目发生变化。");
                    var verified = VerifiedAvailability(source, onlyFramework ? null : PlugPals.StudioPin(source.Version), agents());
                    return new ToolchainItem("nova-skills", label, "success",
                        $"按项目选择核实了 {verified.TotalEntries} 个入口，其中 {verified.Skills.Count} 个制作入口。当前会话是否已刷新需另行检查。");
                }
                catch (Exception)
                {
                    return new ToolchainItem("nova-skills", label, "blocked", "未能核实项目选择、包来源或入口状态。保留现有文件。",
                        "在 PlugPals 的 Framework 或 Game Studios 包详情检查入口变更，再重新检查 AI 工具链。", false);
                }
            }

            /// <summary>团队选择的新草稿统一使用 LF。已保存的原文及其摘要仍逐字节核对。</summary>
            internal static string FormatSelectionDraft(JObject choice) =>
                choice.ToString(Formatting.Indented).Replace("\r\n", "\n") + "\n";

            /// <summary>从实际入口、选择、登记及可信包重新推导可读项，禁止缓存或调用方自行补齐清单。</summary>
            internal static PlugPals.StudioAvailability VerifiedAvailability(PlugPals.StudioSource source,
                string trustedDigest, string agents)
            {
                var paths = GetManagedPaths(source.Project);
                if (source.IsDraft || File.Exists(paths.TransactionPath) || Directory.Exists(paths.StagingRoot))
                    throw new InvalidOperationException("入口同步未完成。");
                var plan = PlanSelection(source, trustedDigest, agents, true, out SelectionPreview live);
                if (live.RegistrationChanges || live.Recovering || plan.Actions.Count != 0 || plan.Result.Conflicts.Count != 0 ||
                    !JToken.DeepEquals(ReadJsonObjectIfExists(paths.StatePath), plan.FinalState))
                    throw new InvalidOperationException("制作入口与当前包或项目选择不一致，请重新检查。");
                return new PlugPals.StudioAvailability(source.Project, live.Revision,
                    plan.Result.Unchanged.Where(id => id.StartsWith("nova-project-game-", StringComparison.Ordinal)),
                    plan.Result.Unchanged.Count);
            }
        }
    }
}
