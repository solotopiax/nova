/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  EditorUtil.Config.MaterialImportFiles.cs
 * author:    Nova
 * created:   2026/12/09
 * descrip:   运营物料附件的原文预览、确认安装与失败恢复。
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using UnityEditor;
using UnityEditor.Build;
using UnityEngine;
using Object = UnityEngine.Object;
using Path = System.IO.Path;

namespace NovaFramework.Editor
{
    public static partial class EditorUtil
    {
        public static partial class Config
        {
            /// <summary>
            /// 一份物理附件的比较结果。原文保留 UTF-8 BOM 和换行，文件不存在时当前值为 null。
            /// </summary>
            internal sealed class MaterialImportFile
            {
                internal string Path { get; }
                internal string Before { get; }
                internal string After { get; }
                internal bool Changed => !string.Equals(Before, After, StringComparison.Ordinal);

                internal readonly byte[] OriginalMeta;
                internal string FirebaseKey;
                internal string ApplicationId;
                internal TextAsset Preview;
                internal TextAsset Asset;
                internal string OriginalGuid;
                internal long OriginalLocalId;
                internal bool Written;
                internal bool ImportStarted;
                internal byte[] ImportedMeta;

                /// <summary>
                /// 冻结已读取的原文件和元数据，后续预览与回滚共用这一次的快照。
                /// </summary>
                internal MaterialImportFile(string path, string before, string after, byte[] originalMeta)
                {
                    Path = path;
                    Before = before;
                    After = after;
                    OriginalMeta = originalMeta;
                }
            }

            /// <summary>
            /// 在内存中准备附件，只在确认时写入已预览的文件，并把临时引用换成真实资产。
            /// </summary>
            internal sealed class MaterialImportFiles : IDisposable
            {
                private const string AndroidFile = "google-services.json";
                private const string IosFile = "GoogleService-Info.plist";
                private static readonly UTF8Encoding Utf8 = new(false, true);
                private readonly string m_ExperimentStem;
                private readonly List<MaterialImportFile> m_Entries = new();
                private readonly List<FolderChange> m_Folders = new();
                private readonly Dictionary<TextAsset, TextSource> m_TextSources = new();

                internal IReadOnlyList<MaterialImportFile> Entries => m_Entries;

                /// <summary>
                /// 实验 JSON 归当前 Master 的业务目录。Sample 的 Editor 和项目的 Editor/Settings 都对应同级 Jsons。
                /// </summary>
                internal MaterialImportFiles(string masterPath)
                {
                    if (string.IsNullOrEmpty(masterPath) || !masterPath.StartsWith("Assets/", StringComparison.Ordinal))
                        throw new InvalidOperationException("无法从 ConfigMaster 的资产位置确定实验配置目录。");
                    int editor = masterPath.IndexOf("/Editor/", StringComparison.OrdinalIgnoreCase);
                    string root = editor >= 0 ? masterPath.Substring(0, editor) : Parent(masterPath);
                    if (editor < 0 && (root.EndsWith("/Settings", StringComparison.OrdinalIgnoreCase) ||
                        root.EndsWith("/Configs", StringComparison.OrdinalIgnoreCase))) root = Parent(root);
                    m_ExperimentStem = (root == "Assets" ? "Assets/Game" : root) + "/Jsons/DataMasterDefaultConfig";
                }

                /// <summary>
                /// 记录本次创建的目录，或导入既有目录时由 Unity 第一次生成的元数据。
                /// </summary>
                private sealed class FolderChange
                {
                    internal string Path;
                    internal bool Created;
                    internal byte[] BeforeMeta;
                    internal byte[] AfterMeta;
                }

                /// <summary>
                /// 旧引用的显示文本和文件快照。子资产比较自身的文本，同时冻结其所在的源文件。
                /// </summary>
                private sealed class TextSource
                {
                    internal string Path, Guid, Text;
                    internal long LocalId;
                    internal byte[] File, Meta, Content;
                }

                /// <summary>
                /// 按 Android 或 iOS 的真实应用标识选择唯一目标，合并多坐标提供的相同原文。
                /// </summary>
                internal string Firebase(string key, string content)
                {
                    if (key != AndroidFile && key != IosFile)
                        throw new InvalidDataException("Firebase 附件文件名无效。");
                    var previous = m_Entries.Find(entry => entry.FirebaseKey == key);
                    if (previous != null)
                    {
                        RequireSameSource(previous, content);
                        return previous.Path;
                    }
                    string bundle = ApplicationId(key);
                    if (string.IsNullOrWhiteSpace(bundle) || !MaterialDelivery.FirebaseBundles(key, content).Contains(bundle))
                        throw new InvalidDataException(key + " 与项目的平台应用标识不匹配。");
                    string path = FindFirebasePath(key, bundle);
                    var entry = Schedule(path, content);
                    entry.FirebaseKey = key;
                    entry.ApplicationId = bundle;
                    return path;
                }

                /// <summary>
                /// 保留原文相同的真实引用。首份使用项目默认文件名，其他原文使用独立文件，保护已绑定的配置。
                /// </summary>
                internal TextAsset Experiment(string content, TextAsset current)
                {
                    MaterialDelivery.ValidateExperiment(content);
                    byte[] bytes = Utf8.GetBytes(content);
                    if (current != null && ExperimentText(current) == content)
                    {
                        if (!m_TextSources.TryGetValue(current, out var source)) return current;
                        if (Same(source.Content, bytes))
                        {
                            if (Same(source.File, bytes))
                            {
                                var matched = Schedule(source.Path, content);
                                if (matched.Changed) throw Stale(source.Path);
                                RememberReference(matched, current);
                            }
                            return current;
                        }
                    }
                    string path = ExperimentPath(content, bytes);
                    var entry = Schedule(path, content);
                    if (entry.Before != null && entry.Changed)
                        throw new InvalidDataException("DataMaster 目标文件已被其他内容占用，请重新预览：" + path);
                    if (entry.Asset != null) return entry.Asset;
                    if (entry.Preview != null) return entry.Preview;
                    if (entry.Before != null)
                    {
                        TextAsset existing = AssetDatabase.LoadAssetAtPath<TextAsset>(path);
                        if (existing != null)
                        {
                            RememberReference(entry, existing);
                            return existing;
                        }
                    }
                    entry.Preview = new TextAsset(content) { name = path, hideFlags = HideFlags.HideAndDontSave };
                    return entry.Preview;
                }

                /// <summary>
                /// 同时考虑磁盘与本次待写入的内容，两服即使在同次导入也各自保留原文。
                /// </summary>
                private string ExperimentPath(string content, byte[] bytes)
                {
                    string primary = m_ExperimentStem + ".json";
                    var planned = m_Entries.Find(entry => entry.Path == primary);
                    if (planned != null)
                    {
                        if (planned.After == content) return primary;
                    }
                    else
                    {
                        byte[] existing = ReadBytes(Physical(primary));
                        if (existing == null || Same(existing, bytes)) return primary;
                    }
                    return m_ExperimentStem + "-" + GenerateActionCommon.ComputeTextHash(content) + ".json";
                }

                /// <summary>
                /// 获取现有引用的完整原文并冻结磁盘来源；本计划的临时引用直接返回待安装的原文。
                /// </summary>
                internal string ExperimentText(TextAsset current)
                {
                    if (current == null) return null;
                    var planned = m_Entries.Find(entry => entry.Preview == current);
                    if (planned != null) return planned.After;
                    if (m_TextSources.TryGetValue(current, out var source)) return source.Text;
                    string path = AssetDatabase.GetAssetPath(current);
                    if (string.IsNullOrEmpty(path) || !AssetDatabase.TryGetGUIDAndLocalFileIdentifier(current, out string guid, out long id) ||
                        id == 0 || string.IsNullOrEmpty(guid) || AssetDatabase.GUIDToAssetPath(guid) != path)
                        throw new InvalidOperationException("DataMaster 当前引用不是可核实的项目文本资产。");
                    string absolute = Physical(path);
                    byte[] file = ReadBytes(absolute) ?? throw Stale(path);
                    byte[] content = AssetDatabase.IsMainAsset(current) && AssetDatabase.IsForeignAsset(current) ? file : current.bytes;
                    string text;
                    try { text = Utf8.GetString(content); }
                    catch (DecoderFallbackException) { text = current.text; }
                    m_TextSources.Add(current, new TextSource { Path = path, Guid = guid, LocalId = id, Text = text,
                        File = file, Meta = ReadBytes(absolute + ".meta"), Content = content });
                    return text;
                }

                /// <summary>
                /// 重新定位 Firebase、核对平台包名、磁盘原文、元数据以及计划复用的真实引用。
                /// </summary>
                internal void VerifyUnchanged()
                {
                    foreach (var pair in m_TextSources)
                    {
                        var source = pair.Value;
                        string absolute = Physical(source.Path);
                        if (pair.Key == null || !AssetDatabase.TryGetGUIDAndLocalFileIdentifier(pair.Key, out string guid, out long id) ||
                            guid != source.Guid || id != source.LocalId || AssetDatabase.GetAssetPath(pair.Key) != source.Path ||
                            !Same(ReadBytes(absolute), source.File) || !Same(ReadBytes(absolute + ".meta"), source.Meta))
                            throw Stale(source.Path);
                    }
                    foreach (var entry in m_Entries)
                    {
                        VerifyFirebaseRoute(entry);
                        string absolute = Physical(entry.Path);
                        if (ReadText(absolute) != entry.Before || !Same(ReadBytes(absolute + ".meta"), entry.OriginalMeta))
                            throw Stale(entry.Path);
                        if (entry.OriginalGuid != null) CheckReference(entry, entry.Asset);
                    }
                }

                /// <summary>
                /// 确认后安装文件、读回字节和 Unity 身份，并仅替换工作副本中本计划生成的临时引用。
                /// </summary>
                internal void InstallAndBind(ConfigMasterSO workingCopy)
                {
                    if (workingCopy == null || EditorUtility.IsPersistent(workingCopy))
                        throw new InvalidOperationException("附件只能绑定到 ConfigMaster 的临时工作副本。");
                    VerifyUnchanged();
                    try
                    {
                        foreach (var entry in m_Entries)
                        {
                            if (!entry.Changed && entry.Preview == null) continue;
                            string absolute = Physical(entry.Path);
                            EnsureFolder(Parent(entry.Path));
                            if (!Same(ReadBytes(absolute + ".meta"), entry.OriginalMeta)) throw Stale(entry.Path);
                            if (entry.Changed)
                            {
                                WriteAtomic(absolute, Bytes(entry.Before), Bytes(entry.After));
                                entry.Written = true;
                            }
                            else if (ReadText(absolute) != entry.Before) throw Stale(entry.Path);
                            entry.ImportStarted = true;
                            try { AssetDatabase.ImportAsset(entry.Path, ImportAssetOptions.ForceSynchronousImport | ImportAssetOptions.ForceUpdate); }
                            finally { entry.ImportedMeta = ReadBytes(Physical(entry.Path) + ".meta"); }
                        }
                        foreach (var entry in m_Entries)
                        {
                            string absolute = Physical(entry.Path);
                            var meta = ReadBytes(absolute + ".meta");
                            if (ReadText(absolute) != entry.After || entry.OriginalMeta != null && !Same(meta, entry.OriginalMeta) ||
                                entry.ImportStarted && (meta == null || !Same(meta, entry.ImportedMeta))) throw Stale(entry.Path);
                            if (entry.ImportStarted && AssetDatabase.GUIDToAssetPath(AssetDatabase.AssetPathToGUID(entry.Path)) != entry.Path)
                                throw new IOException("Unity 未登记已写入的附件：" + entry.Path);
                            VerifyFirebaseRoute(entry);
                            if (entry.Preview != null) entry.Asset = AssetDatabase.LoadAssetAtPath<TextAsset>(entry.Path);
                            if (entry.Preview != null || entry.OriginalGuid != null) CheckReference(entry, entry.Asset);
                        }
                        BindPreviewReferences(workingCopy);
                    }
                    catch (Exception failure)
                    {
                        try { Rollback(); }
                        catch (Exception recovery) { throw new AggregateException("附件安装失败，部分文件需要复核。", failure, recovery); }
                        throw;
                    }
                }

                /// <summary>
                /// 只恢复本次写入且仍与安装回执一致的文件及目录，其他改动保留并报告。
                /// </summary>
                internal void Rollback()
                {
                    var affected = m_Entries.Where(entry => entry.Written || entry.ImportStarted).Reverse().ToList();
                    if (affected.Count == 0 && m_Folders.Count == 0) return;
                    var failures = new List<Exception>();
                    foreach (var entry in affected)
                    {
                        try
                        {
                            string absolute = Physical(entry.Path);
                            var now = ReadBytes(absolute);
                            var meta = ReadBytes(absolute + ".meta");
                            if (!Same(now, Bytes(entry.Before)) && (!entry.Written || !Same(now, Bytes(entry.After))) ||
                                !Same(meta, entry.OriginalMeta) && (!entry.ImportStarted || !Same(meta, entry.ImportedMeta)))
                                throw Stale(entry.Path);
                            if (!Same(now, Bytes(entry.Before))) WriteAtomic(absolute, now, Bytes(entry.Before));
                            if (!Same(meta, entry.OriginalMeta)) WriteAtomic(absolute + ".meta", meta, entry.OriginalMeta);
                        }
                        catch (Exception error) { failures.Add(error); }
                    }
                    foreach (var folder in m_Folders.AsEnumerable().Reverse())
                    {
                        try
                        {
                            string absolute = Physical(folder.Path);
                            var meta = ReadBytes(absolute + ".meta");
                            if (!Same(meta, folder.AfterMeta) && !Same(meta, folder.BeforeMeta)) throw Stale(folder.Path);
                            if (folder.Created && Directory.Exists(absolute))
                            {
                                if (meta == null || !Same(meta, folder.AfterMeta)) throw Stale(folder.Path);
                                Directory.Delete(absolute, false);
                            }
                            if (!Same(meta, folder.BeforeMeta)) WriteAtomic(absolute + ".meta", meta, folder.BeforeMeta);
                        }
                        catch (Exception error) { failures.Add(error); }
                    }
                    // 移除文件与目录后，刷新数据库以撤销其资产身份，并按磁盘原文再次核对恢复结果。
                    try { AssetDatabase.Refresh(ImportAssetOptions.ForceSynchronousImport); }
                    catch (Exception error) { failures.Add(error); }
                    foreach (var entry in affected)
                    {
                        try
                        {
                            string absolute = Physical(entry.Path);
                            if (ReadText(absolute) != entry.Before || !Same(ReadBytes(absolute + ".meta"), entry.OriginalMeta))
                                throw Stale(entry.Path);
                            entry.Written = entry.ImportStarted = false;
                            if (entry.Preview != null) entry.Asset = null;
                        }
                        catch (Exception error) { failures.Add(error); }
                    }
                    for (int i = m_Folders.Count - 1; i >= 0; i--)
                    {
                        try
                        {
                            var folder = m_Folders[i];
                            string absolute = Physical(folder.Path);
                            if (Directory.Exists(absolute) == folder.Created || !Same(ReadBytes(absolute + ".meta"), folder.BeforeMeta))
                                throw Stale(folder.Path);
                            m_Folders.RemoveAt(i);
                        }
                        catch (Exception error) { failures.Add(error); }
                    }
                    if (failures.Count > 0) throw new AggregateException("附件未完全恢复，请复核发生变化的路径。", failures);
                }

                /// <summary>
                /// 取消或结束预览时只销毁本计划创建的内存对象，保留所有持久化资产。
                /// </summary>
                public void Dispose()
                {
                    foreach (var entry in m_Entries)
                        if (entry.Preview != null) Object.DestroyImmediate(entry.Preview);
                }

                /// <summary>
                /// 每个物理目标只保留一份原文快照，拒绝不同来源对同一路径提出不同内容。
                /// </summary>
                private MaterialImportFile Schedule(string path, string content)
                {
                    var comparison = Path.DirectorySeparatorChar == '\\' ? StringComparison.OrdinalIgnoreCase : StringComparison.Ordinal;
                    var previous = m_Entries.Find(entry => string.Equals(entry.Path, path, comparison));
                    if (previous != null) { RequireSameSource(previous, content); return previous; }
                    try { Utf8.GetByteCount(content); }
                    catch (EncoderFallbackException) { throw new InvalidDataException("附件原文不是可保存的 UTF-8 文本。"); }
                    string absolute = Physical(path);
                    if (Directory.Exists(absolute)) throw new IOException("附件路径已被目录占用：" + path);
                    var entry = new MaterialImportFile(path, ReadText(absolute), content, ReadBytes(absolute + ".meta"));
                    if (entry.Before == null && entry.OriginalMeta != null)
                        throw new InvalidDataException("附件文件缺失但已有 Unity 元数据，请先核实该路径：" + path);
                    m_Entries.Add(entry);
                    return entry;
                }

                /// <summary>
                /// 确认同一目标来自不同坐标时原文逐字相同。
                /// </summary>
                private static void RequireSameSource(MaterialImportFile entry, string content)
                {
                    if (entry.After != content) throw new InvalidDataException("不同来源指向同一附件，但原文不同：" + entry.Path);
                }

                /// <summary>
                /// 记录匹配文本的真实 GUID 和本地编号，避免确认时误认同路径上的其他资产。
                /// </summary>
                private static void RememberReference(MaterialImportFile entry, TextAsset asset)
                {
                    CheckReference(entry, asset);
                    AssetDatabase.TryGetGUIDAndLocalFileIdentifier(asset, out entry.OriginalGuid, out entry.OriginalLocalId);
                    entry.Asset = asset;
                }

                /// <summary>
                /// 确认资产身份能往返解析到预览路径，已有引用也须保持原来的本地编号。
                /// </summary>
                private static void CheckReference(MaterialImportFile entry, TextAsset asset)
                {
                    if (asset == null || !AssetDatabase.TryGetGUIDAndLocalFileIdentifier(asset, out string guid, out long id) ||
                        string.IsNullOrEmpty(guid) || id == 0 || AssetDatabase.GetAssetPath(asset) != entry.Path ||
                        AssetDatabase.GUIDToAssetPath(guid) != entry.Path ||
                        entry.OriginalGuid != null && (guid != entry.OriginalGuid || id != entry.OriginalLocalId))
                        throw new InvalidOperationException("无法核实 DataMaster 文本资产的身份：" + entry.Path);
                    if (!Same(asset.bytes, Bytes(entry.After)) && asset.text != entry.After.TrimStart('\uFEFF'))
                        throw new InvalidOperationException("DataMaster 导入后的文本与文件原文不一致：" + entry.Path);
                }

                /// <summary>
                /// 遍历临时 Master 的序列化树，按实例身份替换引用；共享或循环的托管对象只进入一次。
                /// </summary>
                private void BindPreviewReferences(ConfigMasterSO copy)
                {
                    var replacements = m_Entries.Where(entry => entry.Preview != null).ToDictionary(entry => entry.Preview);
                    if (replacements.Count == 0) return;
                    var found = new HashSet<TextAsset>();
                    var bindings = new Dictionary<string, TextAsset>(StringComparer.Ordinal);
                    var managed = new HashSet<long>();
                    using var serialized = new SerializedObject(copy);
                    var property = serialized.GetIterator();
                    bool children = true;
                    while (property.Next(children))
                    {
                        children = property.propertyType == SerializedPropertyType.Generic ||
                            property.propertyType == SerializedPropertyType.ManagedReference && managed.Add(property.managedReferenceId);
                        if (property.propertyType != SerializedPropertyType.ObjectReference ||
                            property.objectReferenceValue is not TextAsset preview || !replacements.TryGetValue(preview, out var replacement)) continue;
                        property.objectReferenceValue = replacement.Asset;
                        bindings.Add(property.propertyPath, replacement.Asset);
                        found.Add(preview);
                    }
                    if (found.Count != replacements.Count) throw new InvalidOperationException("工作副本缺少已预览的 DataMaster 附件引用。");
                    serialized.ApplyModifiedPropertiesWithoutUndo();
                    serialized.Update();
                    foreach (var binding in bindings)
                        if (serialized.FindProperty(binding.Key)?.objectReferenceValue != binding.Value)
                            throw new InvalidOperationException("DataMaster 工作副本未保存预览指定的文本引用。");
                }

                /// <summary>
                /// 从 PlayerSettings 读取对应平台的应用标识，不依赖当前构建平台。
                /// </summary>
                private static string ApplicationId(string key) =>
                    PlayerSettings.GetApplicationIdentifier(key == AndroidFile ? NamedBuildTarget.Android : NamedBuildTarget.iOS);

                /// <summary>
                /// 提交前后都检查应用标识及文件唯一性，发现包名、位置或候选数量变化时要求重新预览。
                /// </summary>
                private static void VerifyFirebaseRoute(MaterialImportFile entry)
                {
                    if (entry.FirebaseKey != null && (ApplicationId(entry.FirebaseKey) != entry.ApplicationId ||
                        FindFirebasePath(entry.FirebaseKey, entry.ApplicationId) != entry.Path)) throw Stale(entry.Path);
                }

                /// <summary>
                /// 在项目 Assets 中找该包名的原件；只有没有匹配且默认路径空闲时才采用平台默认目录。
                /// </summary>
                private static string FindFirebasePath(string key, string bundle)
                {
                    string selected = null;
                    var pending = new Stack<string>();
                    pending.Push(Physical("Assets"));
                    while (pending.Count != 0)
                    {
                        string directory = pending.Pop();
                        foreach (string child in Directory.EnumerateDirectories(directory))
                            if ((File.GetAttributes(child) & FileAttributes.ReparsePoint) == 0) pending.Push(child);
                        foreach (string candidate in Directory.EnumerateFiles(directory, key))
                        {
                            string path = GenerateActionCommon.ToProjectRelative(candidate);
                            if (!MaterialDelivery.FirebaseBundles(key, ReadText(Physical(path))).Contains(bundle)) continue;
                            if (selected != null) throw new InvalidDataException("项目中有多份匹配当前应用的 " + key + "，请先明确目标。");
                            selected = path;
                        }
                    }
                    if (selected != null) return selected;
                    string fallback = "Assets/Plugins/" + (key == AndroidFile ? "Android/" : "iOS/") + key;
                    if (File.Exists(Physical(fallback))) throw new InvalidDataException("Firebase 默认文件已归属另一应用：" + fallback);
                    return fallback;
                }

                /// <summary>
                /// 只创建目标所缺的目录；Unity 返回的真实路径和元数据用于失败后的所有权核对。
                /// </summary>
                private void EnsureFolder(string path)
                {
                    if (path == "Assets") return;
                    string absolute = Physical(path);
                    if (Directory.Exists(absolute) && AssetDatabase.IsValidFolder(path)) return;
                    string parent = Parent(path);
                    EnsureFolder(parent);
                    bool exists = Directory.Exists(absolute);
                    var change = new FolderChange { Path = path, Created = !exists, BeforeMeta = ReadBytes(absolute + ".meta") };
                    if (exists)
                    {
                        m_Folders.Add(change);
                        try { AssetDatabase.ImportAsset(path, ImportAssetOptions.ForceSynchronousImport); }
                        finally { change.AfterMeta = ReadBytes(absolute + ".meta"); }
                    }
                    else
                    {
                        if (File.Exists(absolute) || change.BeforeMeta != null) throw Stale(path);
                        string guid = AssetDatabase.CreateFolder(parent, Path.GetFileName(path));
                        string actual = AssetDatabase.GUIDToAssetPath(guid);
                        if (string.IsNullOrEmpty(guid) || string.IsNullOrEmpty(actual)) throw new IOException("无法创建附件目录：" + path);
                        change.Path = actual;
                        m_Folders.Add(change);
                        change.AfterMeta = ReadBytes(Physical(actual) + ".meta");
                        if (actual != path) throw Stale(path);
                    }
                    if (change.AfterMeta == null || !AssetDatabase.IsValidFolder(path)) throw new IOException("附件目录未正确导入：" + path);
                }

                /// <summary>
                /// 同目录临时文件完整写入后再交换；删除与覆盖都必须仍匹配预期字节。
                /// </summary>
                private static void WriteAtomic(string path, byte[] expected, byte[] desired)
                {
                    if (!Same(ReadBytes(path), expected)) throw new IOException("附件写入前已发生变化：" + Path.GetFileName(path));
                    if (desired == null) { File.Delete(path); return; }
                    // 同目录保证原子交换，独立短文件名给带摘要的实验配置保留 Windows 路径空间。
                    string stage = Path.Combine(Path.GetDirectoryName(path), Path.GetRandomFileName() + "~");
                    bool created = false;
                    try
                    {
                        using (var stream = new FileStream(stage, FileMode.CreateNew, FileAccess.Write, FileShare.None))
                        {
                            created = true;
                            stream.Write(desired, 0, desired.Length);
                            stream.Flush(true);
                        }
                        if (!Same(ReadBytes(path), expected)) throw new IOException("附件交换前已发生变化：" + Path.GetFileName(path));
                        if (expected == null) File.Move(stage, path);
                        else File.Replace(stage, path, null);
                        created = false;
                    }
                    finally { if (created) File.Delete(stage); }
                }

                /// <summary>
                /// 项目附件沿每一层检查链接。仅允许只读复用由 Unity 定位的已安装包文本。
                /// </summary>
                private static string Physical(string path)
                {
                    if (path.StartsWith("Packages/", StringComparison.Ordinal)) return FileUtil.GetPhysicalPath(path);
                    if (path != "Assets" && !path.StartsWith("Assets/", StringComparison.Ordinal)) throw Stale(path);
                    if (!GenerateActionCommon.TryResolveProjectPath(path, "附件", out string absolute, out string error) ||
                        !GenerateActionCommon.TryResolveProjectPath(path + ".meta", "附件元数据", out _, out error))
                        throw new IOException(error);
                    return absolute;
                }

                /// <summary>
                /// 取得 Unity 相对路径的父目录，保留正斜线形式。
                /// </summary>
                private static string Parent(string path) => path.Substring(0, path.LastIndexOf('/'));

                /// <summary>
                /// 用固定 UTF-8 编码保留 BOM 字符和换行，空引用表示文件不存在。
                /// </summary>
                private static byte[] Bytes(string value) => value == null ? null : Utf8.GetBytes(value);

                /// <summary>
                /// 按字节读取已有文件，缺失与零长度分别表示。
                /// </summary>
                private static byte[] ReadBytes(string path)
                {
                    if (Directory.Exists(path)) throw new IOException("附件文件路径已被目录占用：" + Path.GetFileName(path));
                    return File.Exists(path) ? File.ReadAllBytes(path) : null;
                }

                /// <summary>
                /// 按原始 UTF-8 解码，包括开头的 BOM；错误消息不回显附件内容。
                /// </summary>
                private static string ReadText(string path)
                {
                    byte[] bytes = ReadBytes(path);
                    try { return bytes == null ? null : Utf8.GetString(bytes); }
                    catch (DecoderFallbackException) { throw new InvalidDataException("附件不是可读取的 UTF-8 原文：" + Path.GetFileName(path)); }
                }

                /// <summary>
                /// 精确比较两次读取的文件，文件不存在仅与同样不存在匹配。
                /// </summary>
                private static bool Same(byte[] a, byte[] b) => a == b || a != null && b != null && a.SequenceEqual(b);

                /// <summary>
                /// 仅报告失效目标的位置，供使用者重新预览。
                /// </summary>
                private static InvalidOperationException Stale(string path) => new("附件位置、身份或内容已变化，请重新预览：" + path);
            }
        }
    }
}
