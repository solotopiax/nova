/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  NetworkCmdMigrationBackup.cs
 * author:    taoye
 * created:   2026/12/04
 * descrip:   持久记录指令迁移的原始文件、目录和身份，支持中断后按原范围恢复
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using Newtonsoft.Json;
using UnityEngine;
using IOPath = System.IO.Path;

namespace NovaFramework.Editor
{
    /// <summary>在 Library 下记录原文件和恢复边界，新事务用固定长度文件名保存备份。</summary>
    internal sealed class NetworkCmdMigrationBackup
    {
        private const int LegacyVersion = 1;
        private const int CurrentVersion = 2;
        private const int WindowsLegacyPathLength = 260;

        private sealed class FileRecord
        {
            [JsonProperty(Required = Required.Always)]
            public string path;
            [JsonProperty(Required = Required.AllowNull, NullValueHandling = NullValueHandling.Include)]
            public string sha256;
            [JsonProperty(NullValueHandling = NullValueHandling.Ignore)]
            public string backup;
        }

        private sealed class DirectoryRecord
        {
            [JsonProperty(Required = Required.Always)]
            public string path;
            [JsonProperty(Required = Required.Always)]
            public bool existed;
        }

        private sealed class Manifest
        {
            [JsonProperty(Required = Required.Always)]
            public int version = CurrentVersion;
            [JsonProperty(Required = Required.Always)]
            public string status = "capturing";
            [JsonProperty(Required = Required.Always)]
            public List<FileRecord> files = new List<FileRecord>();
            [JsonProperty(Required = Required.Always)]
            public List<DirectoryRecord> directories = new List<DirectoryRecord>();
            [JsonProperty(Required = Required.Always)]
            public List<string> trees = new List<string>();
        }

        private static readonly string s_Project = IOPath.GetFullPath(IOPath.Combine(Application.dataPath, ".."));
        private static readonly Lazy<bool> s_WindowsUsesLegacyPathLimit = new(ProbeWindowsLegacyPathLimit);
        private string ManifestPath => IOPath.Combine(Root, "manifest.json");
        internal string Root { get; }

        internal static string BatchesRoot => IOPath.Combine(s_Project, "Library", "Nova", "NetMig");

        /// <summary>先预检候选目录，再独占登记八位批次号。重名时另选号，旧备份保留原位。</summary>
        internal static NetworkCmdMigrationBackup CreateNew(Action<string> validate)
        {
            for (int attempt = 0; attempt < 16; attempt++)
            {
                string root = IOPath.Combine(BatchesRoot, Guid.NewGuid().ToString("N").Substring(0, 8));
                RejectLinks(root);
                if (Directory.Exists(root) || File.Exists(root)) continue;
                validate(root);
                Directory.CreateDirectory(root);
                string claim = IOPath.Combine(root, "manifest.lock");
                try
                {
                    // 两个进程同时选中同一目录时，只有创建首个锁文件的一方可初始化清单。
                    using var reservation = new FileStream(claim, FileMode.CreateNew, FileAccess.Write, FileShare.None);
                }
                catch (IOException) when (File.Exists(claim)) { continue; }
                return new NetworkCmdMigrationBackup(root);
            }
            throw new IOException("无法分配独立的迁移备份目录，请重新预览后重试。");
        }

        /// <summary>新建或重开当前项目 Library 内的独立备份目录；既有清单保留其原始记录。</summary>
        internal NetworkCmdMigrationBackup(string backupRoot)
        {
            string library = IOPath.Combine(s_Project, "Library");
            if (string.IsNullOrWhiteSpace(backupRoot) || !IOPath.IsPathRooted(backupRoot))
                throw new InvalidDataException("迁移备份目录必须是当前项目 Library 内的绝对路径。");
            Root = IOPath.GetFullPath(backupRoot).TrimEnd(IOPath.DirectorySeparatorChar, IOPath.AltDirectorySeparatorChar);
            if (!IsBelow(library, Root)) throw new InvalidDataException("迁移备份目录越出当前项目 Library。");
            RejectLinks(Root);
            Directory.CreateDirectory(Root);
            using var lease = Lock();
            RejectLinks(ManifestPath);
            if (File.Exists(ManifestPath)) ReadManifest();
            else
            {
                if (Directory.EnumerateFileSystemEntries(Root).Any(entry => entry != lease.Name))
                    throw new InvalidDataException("已有备份目录缺少清单，请保留该目录并选择新的备份位置。");
                WriteManifest(new Manifest());
            }
        }

        /// <summary>首次备份指定项目文件的字节，或记录其原先不存在。普通文件的 meta 由调用者显式登记。</summary>
        internal void Capture(string path)
        {
            using var lease = Lock();
            var manifest = ReadManifest();
            string relative = AssetRelative(path);
            // 已冻结的整棵配置树决定了初始成员，之后导出生成的新成员不能再登记为原件。
            if (manifest.trees.Any(tree => relative.StartsWith(tree + "/", StringComparison.OrdinalIgnoreCase))) return;
            CaptureParents(manifest, relative);
            CaptureFile(manifest, relative);
            WriteManifest(manifest);
        }

        /// <summary>完整登记模块专属 _configs、目录 meta 和原有子目录。再次登记同一目录保留首次快照。</summary>
        internal void CaptureTree(string directory)
        {
            using var lease = Lock();
            var manifest = ReadManifest();
            string relative = AssetRelative(directory);
            CheckConfigRoot(relative);
            if (manifest.trees.Contains(relative)) return;
            CaptureParents(manifest, relative);
            string absolute = AssetFile(relative);
            if (File.Exists(absolute)) throw new InvalidDataException("配置目录被同名文件占用：" + relative);
            RecordDirectory(manifest, relative, Directory.Exists(absolute));
            CaptureFile(manifest, relative + ".meta");
            foreach (string child in TreeEntries(absolute))
            {
                string key = AssetRelative(child);
                if (Directory.Exists(child)) RecordDirectory(manifest, key, true);
                else CaptureFile(manifest, key);
            }
            manifest.trees.Add(relative);
            WriteManifest(manifest);
        }

        /// <summary>原子更新事务阶段。工作簿和导出文件写入前，调用者可持久化当前阶段供中断后定位。</summary>
        internal void SetStatus(string status)
        {
            if (string.IsNullOrWhiteSpace(status)) throw new ArgumentException("迁移状态不能为空。", nameof(status));
            using var lease = Lock();
            var manifest = ReadManifest();
            manifest.status = status;
            WriteManifest(manifest);
        }

        /// <summary>先校验全部原件和目标，再恢复其字节及 GUID。只在完整登记的 _configs 中递归清理新增成员。</summary>
        internal void Restore()
        {
            using var lease = Lock();
            var manifest = ReadManifest();
            var existingFiles = new HashSet<string>(StringComparer.Ordinal);
            var originalDirs = new HashSet<string>(manifest.directories.Where(item => item.existed).Select(item => item.path), StringComparer.Ordinal);
            var removeDirs = new HashSet<string>(manifest.directories.Where(item => !item.existed).Select(item => item.path), StringComparer.Ordinal);
            var removeFiles = new HashSet<string>(StringComparer.Ordinal);
            foreach (var file in manifest.files)
            {
                string target = AssetFile(file.path);
                if (Directory.Exists(target)) throw new InvalidDataException("原文件位置已变为目录：" + file.path);
                if (file.sha256 == null) removeFiles.Add(file.path);
                else
                {
                    if (Digest(BackupFile(manifest.version, file)) != file.sha256)
                        throw new InvalidDataException("迁移备份原件校验失败：" + file.path);
                    existingFiles.Add(file.path);
                }
            }
            foreach (var dir in manifest.directories)
                if (File.Exists(AssetFile(dir.path))) throw new InvalidDataException("原目录位置已变为文件：" + dir.path);
            foreach (string tree in manifest.trees)
            {
                foreach (string current in TreeEntries(AssetFile(tree)))
                {
                    string key = AssetRelative(current);
                    if (Directory.Exists(current))
                    {
                        if (!originalDirs.Contains(key)) removeDirs.Add(key);
                    }
                    else if (!existingFiles.Contains(key)) removeFiles.Add(key);
                }
            }
            manifest.status = "restoring";
            WriteManifest(manifest);
            foreach (string dir in originalDirs) Directory.CreateDirectory(AssetFile(dir));
            foreach (var file in manifest.files.Where(item => item.sha256 != null))
            {
                string target = AssetFile(file.path);
                if (!File.Exists(target) || Digest(target) != file.sha256)
                    AtomicWrite(target, stream => CopyTo(BackupFile(manifest.version, file), stream));
            }
            // 创建文件夹的旁车在目录清理之后处理。若有无关文件留下，连同该文件夹身份一起保留。
            var deferredMetas = new HashSet<string>(removeDirs.Select(dir => dir + ".meta"), StringComparer.Ordinal);
            foreach (string path in removeFiles.Where(file => !deferredMetas.Contains(file))) File.Delete(AssetFile(path));
            foreach (string path in removeDirs.OrderByDescending(dir => dir.Length))
            {
                string dir = AssetFile(path);
                if (Directory.Exists(dir) && !Directory.EnumerateFileSystemEntries(dir).Any()) Directory.Delete(dir);
                if (!Directory.Exists(dir) && removeFiles.Contains(path + ".meta")) File.Delete(AssetFile(path + ".meta"));
            }
            manifest.status = "restored";
            WriteManifest(manifest);
        }

        /// <summary>记录缺失父目录及其可能生成的 meta，恢复时不递归删除这些父目录。</summary>
        private void CaptureParents(Manifest manifest, string path)
        {
            string parent = IOPath.GetDirectoryName(path)?.Replace('\\', '/');
            while (parent != null && parent != "Assets")
            {
                string absolute = AssetFile(parent);
                if (File.Exists(absolute)) throw new InvalidDataException("上级目录被文件占用：" + parent);
                if (!Directory.Exists(absolute))
                {
                    RecordDirectory(manifest, parent, false);
                    CaptureFile(manifest, parent + ".meta");
                }
                else if (!File.Exists(AssetFile(parent + ".meta")))
                    CaptureFile(manifest, parent + ".meta");
                parent = IOPath.GetDirectoryName(parent)?.Replace('\\', '/');
            }
        }

        /// <summary>按清单版本保存原件及 SHA-256；缺失的原件只登记路径，供恢复时清理。</summary>
        private void CaptureFile(Manifest manifest, string relative)
        {
            if (manifest.files.Any(item => item.path == relative)) return;
            if (manifest.files.Any(item => string.Equals(item.path, relative, StringComparison.OrdinalIgnoreCase)) ||
                manifest.directories.Any(item => string.Equals(item.path, relative, StringComparison.OrdinalIgnoreCase)))
                throw new InvalidDataException("迁移备份中存在大小写冲突或文件类型变化：" + relative);
            string source = AssetFile(relative);
            if (Directory.Exists(source)) throw new InvalidDataException("迁移文件位置指向目录：" + relative);
            var record = new FileRecord { path = relative };
            if (File.Exists(source))
            {
                if (manifest.version == CurrentVersion) record.backup = BackupName(manifest.files.Count);
                string copy = BackupFile(manifest.version, record);
                AtomicWrite(copy, stream => CopyTo(source, stream));
                record.sha256 = Digest(copy);
                if (record.sha256 != Digest(source)) throw new IOException("备份期间文件发生变化：" + relative);
            }
            manifest.files.Add(record);
        }

        /// <summary>记录目录初始存在性，重叠文件和目录捕获均保留首次记录。</summary>
        private static void RecordDirectory(Manifest manifest, string path, bool existed)
        {
            if (manifest.directories.Any(item => item.path == path)) return;
            if (manifest.directories.Any(item => string.Equals(item.path, path, StringComparison.OrdinalIgnoreCase)) ||
                manifest.files.Any(item => string.Equals(item.path, path, StringComparison.OrdinalIgnoreCase)))
                throw new InvalidDataException("迁移备份中存在大小写冲突或目录类型变化：" + path);
            manifest.directories.Add(new DirectoryRecord { path = path, existed = existed });
        }

        /// <summary>枚举每个真实子项后再进入子目录，避免目录链接将恢复范围引到登记目录之外。</summary>
        internal static IEnumerable<string> TreeEntries(string directory)
        {
            RejectLinks(directory);
            if (!Directory.Exists(directory)) yield break;
            foreach (string path in Directory.EnumerateFileSystemEntries(directory).OrderBy(name => name, StringComparer.Ordinal))
            {
                RejectLinks(path);
                yield return path;
                if (Directory.Exists(path))
                    foreach (string child in TreeEntries(path)) yield return child;
            }
        }

        /// <summary>获得同一备份清单的独占读写权，包括中断后的新实例；进程退出即释放。</summary>
        private FileStream Lock()
        {
            string file = IOPath.Combine(Root, "manifest.lock");
            RejectLinks(file);
            return new FileStream(file, FileMode.OpenOrCreate, FileAccess.ReadWrite, FileShare.None);
        }

        /// <summary>从持久清单恢复状态并复核路径和条目唯一性，拒绝损坏或越界的恢复材料。</summary>
        private Manifest ReadManifest()
        {
            RejectLinks(ManifestPath);
            var manifest = JsonConvert.DeserializeObject<Manifest>(File.ReadAllText(ManifestPath));
            if (manifest == null || (manifest.version != LegacyVersion && manifest.version != CurrentVersion) ||
                manifest.files == null || manifest.directories == null ||
                manifest.trees == null || string.IsNullOrWhiteSpace(manifest.status))
                throw new InvalidDataException("迁移备份清单无效：" + ManifestPath);
            var entries = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            for (int i = 0; i < manifest.files.Count; i++)
            {
                var file = manifest.files[i];
                if (file == null || !entries.Add(file.path) || AssetRelative(file.path) != file.path ||
                    (file.sha256 != null && (file.sha256.Length != 64 || !file.sha256.All(Uri.IsHexDigit))))
                    throw new InvalidDataException("迁移备份文件条目无效。");
                if (manifest.version == CurrentVersion && file.backup != (file.sha256 == null ? null : BackupName(i)))
                    throw new InvalidDataException("迁移备份文件名无效：" + file.path);
            }
            foreach (var dir in manifest.directories)
                if (dir == null || !entries.Add(dir.path) || AssetRelative(dir.path) != dir.path)
                    throw new InvalidDataException("迁移备份目录条目无效。");
            foreach (string tree in manifest.trees)
            {
                CheckConfigRoot(tree);
                if (!manifest.directories.Any(dir => dir.path == tree)) throw new InvalidDataException("配置目录缺少初始记录。");
            }
            return manifest;
        }

        /// <summary>写入临时文件并原子发布清单，防止中断产生半份 JSON。</summary>
        private void WriteManifest(Manifest manifest)
        {
            byte[] bytes = new UTF8Encoding(false).GetBytes(JsonConvert.SerializeObject(manifest, Formatting.Indented));
            RejectLinks(ManifestPath);
            AtomicWrite(ManifestPath, stream => stream.Write(bytes, 0, bytes.Length));
        }

        /// <summary>返回 Assets 内规范相对路径，拒绝根目录本身、目录穿越和链接。</summary>
        private string AssetRelative(string path)
        {
            if (string.IsNullOrWhiteSpace(path)) throw new InvalidDataException("迁移源路径为空。");
            string full = IOPath.GetFullPath(IOPath.IsPathRooted(path) ? path : IOPath.Combine(s_Project, path));
            if (!IsBelow(IOPath.Combine(s_Project, "Assets"), full)) throw new InvalidDataException("迁移路径越出 Assets：" + path);
            RejectLinks(full);
            return full.Substring(s_Project.Length + 1).Replace('\\', '/');
        }

        /// <summary>解析项目路径；每次恢复写入前重新检查已有的路径段。</summary>
        private string AssetFile(string relative) => IOPath.Combine(s_Project, AssetRelative(relative));

        /// <summary>用清单中的零基序号得到固定长度的备份名。记录只追加，未提交的副本可在重试时替换。</summary>
        private static string BackupName(int index) => (index + 1).ToString("X8") + ".bak";

        /// <summary>解析已校验的备份记录。旧版本保留原有镜像布局，新版本只使用清单的固定长度名称。</summary>
        private string BackupFile(int version, FileRecord file)
        {
            string name = version == LegacyVersion ? AssetRelative(file.path) : file.backup;
            string backup = IOPath.Combine(Root, "files", name);
            RejectLinks(backup);
            return backup;
        }

        /// <summary>仅允许对声明为 _configs 的专用目录恢复其成员集合。</summary>
        private static void CheckConfigRoot(string relative)
        {
            if (IOPath.GetFileName(relative) != "_configs") throw new InvalidDataException("只能完整捕获模块的 _configs 目录。");
        }

        /// <summary>按系统文件名约定检查严格子路径，排除同前缀的相邻目录。</summary>
        private static bool IsBelow(string root, string full) => full.StartsWith(root + IOPath.DirectorySeparatorChar,
            IOPath.DirectorySeparatorChar == '\\' ? StringComparison.OrdinalIgnoreCase : StringComparison.Ordinal);

        /// <summary>逐级检查项目及目标路径已有节点，包含文件和文件夹的符号链接。</summary>
        private static void RejectLinks(string full)
        {
            string current = s_Project;
            foreach (var part in full.Substring(s_Project.Length + 1).Split(IOPath.DirectorySeparatorChar, IOPath.AltDirectorySeparatorChar))
            {
                current = IOPath.Combine(current, part);
                try
                {
                    if ((File.GetAttributes(current) & FileAttributes.ReparsePoint) != 0)
                        throw new IOException("迁移路径包含符号链接或重解析点：" + current);
                }
                catch (FileNotFoundException) { }
                catch (DirectoryNotFoundException) { }
            }
        }

        /// <summary>按字节流复制原件，完成后释放源文件句柄。</summary>
        private static void CopyTo(string source, Stream destination)
        {
            using var stream = new FileStream(source, FileMode.Open, FileAccess.Read, FileShare.Read);
            stream.CopyTo(destination);
        }

        /// <summary>计算文件 SHA-256，恢复前可识别被修改或不完整的备份。</summary>
        private static string Digest(string file)
        {
            using var sha = SHA256.Create();
            using var stream = File.OpenRead(file);
            return BitConverter.ToString(sha.ComputeHash(stream)).Replace("-", "").ToLowerInvariant();
        }

        /// <summary>在 Windows 旧路径限制生效时提前报告不可写的目标，预留原子写入的同目录临时文件。</summary>
        internal static void CheckWindowsWritePath(string path, string operation, bool atomic = false)
        {
            if (IOPath.DirectorySeparatorChar != '\\') return;
            string fullPath = IOPath.GetFullPath(path);
            int length = fullPath.Length;
            if (atomic)
                length = Math.Max(length, IOPath.Combine(IOPath.GetDirectoryName(fullPath), "00000000.tmp").Length);
            if (ExceedsWindowsLimit(length))
                throw new PathTooLongException($"当前 Windows Unity 无法{operation}，所需路径长度为 {length} 字符。请缩短项目或相关目录后重试。\n{fullPath}");
        }

        /// <summary>仅在路径达到传统上限时探测当前 Windows 编辑器的实际能力。</summary>
        internal static bool ExceedsWindowsLimit(int length) => IOPath.DirectorySeparatorChar == '\\' &&
            length >= WindowsLegacyPathLength && s_WindowsUsesLegacyPathLimit.Value;

        /// <summary>用当前 Editor 的 FileStream 探测 260 字符路径；探测文件由系统在句柄关闭时删除。</summary>
        private static bool ProbeWindowsLegacyPathLimit()
        {
            string directory = IOPath.GetFullPath(IOPath.GetTempPath()).TrimEnd(IOPath.DirectorySeparatorChar);
            string stem = IOPath.GetRandomFileName();
            int nameLength = WindowsLegacyPathLength - directory.Length - 1;
            if (nameLength < stem.Length || !Directory.Exists(directory)) return false;
            string sample = IOPath.Combine(directory, stem.PadRight(nameLength, '0'));
            try
            {
                using var probe = new FileStream(sample, FileMode.CreateNew, FileAccess.Write, FileShare.None,
                    4096, FileOptions.DeleteOnClose);
                return false;
            }
            catch (PathTooLongException) { return true; }
            catch (DirectoryNotFoundException) when (Directory.Exists(directory)) { return true; }
            catch (IOException) { return false; }
            catch (UnauthorizedAccessException) { return false; }
        }

        /// <summary>把数据刷入同目录短临时文件，再以替换或移动发布；只清理由本次创建的临时文件。</summary>
        private static void AtomicWrite(string path, Action<Stream> write)
        {
            string temp = EditorUtil.FileSystem.WriteTemporarySibling(path, write);
            try
            {
                if (File.Exists(path)) File.Replace(temp, path, null);
                else File.Move(temp, path);
                temp = null;
            }
            finally { if (temp != null && File.Exists(temp)) File.Delete(temp); }
        }
    }
}
