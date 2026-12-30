/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  EditorUtil.Config.MaterialTokenStore.cs
 * author:    Nova
 * created:   2026/12/14
 * descrip:   按 ConfigMaster 和服务隔离项目目录中的运营物料只读令牌
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;

namespace NovaFramework.Editor
{
    public static partial class EditorUtil
    {
        public static partial class Config
        {
            /// <summary>
            /// 将项目只读令牌和自动获取状态保存在工程私有目录，独立于配置资产和游戏导出。
            /// </summary>
            internal sealed class MaterialTokenStore
            {
                private readonly string m_Directory;
                // 所有绑定共用一份工程私有文件，读改写期间不能覆盖其它窗口刚保存的记录。
                private static readonly object FileLock = new();
                private const int MaxFileBytes = 1024 * 1024;
                private readonly string m_Path, m_MasterGuid, m_ServiceHash;
                private static readonly UTF8Encoding Utf8 = new(false, true);

                /// <summary>
                /// 以资产 GUID 和服务摘要定位同一份工程文件中的独立记录。
                /// </summary>
                internal MaterialTokenStore(string projectRoot, string masterGuid, Uri origin)
                {
                    if (!Guid.TryParseExact(masterGuid, "N", out var id) || id == Guid.Empty)
                        throw new InvalidOperationException("请先保存当前 ConfigMaster，再打开物料导入窗口。");
                    m_Directory = Path.Combine(Path.GetFullPath(projectRoot), "ProjectSettings", "Nova", "MaterialTokens");
                    m_MasterGuid = id.ToString("N");
                    m_ServiceHash = GenerateActionCommon.ComputeTextHash(origin.AbsoluteUri);
                    m_Path = Path.Combine(m_Directory, "MaterialsService.json");
                }

                /// <summary>
                /// 只读取当前配置和服务的记录。首次打开不创建目录，损坏或重复的绑定不自动发出。
                /// </summary>
                internal (string Token, bool AutoFetchPaused) Read()
                {
                    lock (FileLock)
                    {
                        var (_, binding) = Load();
                        return binding == null ? default : ((string)binding["token"], (bool)binding["autoFetchPaused"]);
                    }
                }

                /// <summary>
                /// 更新验证通过的令牌并恢复自动获取，保留同一工程中的其它绑定。
                /// </summary>
                internal void Save(string token)
                {
                    MaterialService.ValidateToken(token);
                    lock (FileLock)
                    {
                        var (bindings, binding) = Load();
                        if (binding == null)
                        {
                            binding = new JObject { ["masterGuid"] = m_MasterGuid, ["serviceHash"] = m_ServiceHash };
                            bindings.Add(binding);
                        }
                        binding["token"] = token;
                        binding["autoFetchPaused"] = false;
                        Write(bindings);
                    }
                }

                /// <summary>
                /// 只暂停服务明确拒绝的原令牌，迟到的响应不能影响已替换、清除或属于其它配置的记录。
                /// </summary>
                internal void PauseAutoFetch(string rejectedToken)
                {
                    lock (FileLock)
                    {
                        var (bindings, binding) = Load();
                        if (binding == null || (string)binding["token"] != rejectedToken || (bool)binding["autoFetchPaused"]) return;
                        binding["autoFetchPaused"] = true;
                        Write(bindings);
                    }
                }

                /// <summary>
                /// 仅清除当前绑定。最后一条记录被清除后移除空文件。
                /// </summary>
                internal void Clear()
                {
                    lock (FileLock)
                    {
                        var (bindings, binding) = Load();
                        if (binding == null) return;
                        binding.Remove();
                        if (bindings.Count == 0) File.Delete(m_Path);
                        else Write(bindings);
                    }
                }

                /// <summary>
                /// 每次从磁盘读取完整的绑定列表，拒绝异常内容，防止保存一个项目时覆盖其他项目。
                /// </summary>
                private (JArray Bindings, JObject Current) Load()
                {
                    CheckPaths();
                    if (!File.Exists(m_Path)) return (new JArray(), null);
                    if (new FileInfo(m_Path).Length > MaxFileBytes ||
                        SerializedPropertyValues.ParseDocument(File.ReadAllText(m_Path, Utf8)) is not JObject data ||
                        data.Count != 1 || data["bindings"] is not JArray bindings)
                        throw new InvalidDataException("项目令牌配置无效。");

                    var seen = new HashSet<(string, string)>();
                    JObject current = null;
                    foreach (var item in bindings)
                    {
                        if (item is not JObject binding || binding.Count != 4 ||
                            binding["masterGuid"]?.Type != JTokenType.String || binding["serviceHash"]?.Type != JTokenType.String ||
                            binding["token"]?.Type != JTokenType.String || binding["autoFetchPaused"]?.Type != JTokenType.Boolean)
                            throw new InvalidDataException("项目令牌记录无效。");
                        string master = (string)binding["masterGuid"], service = (string)binding["serviceHash"];
                        if (!Guid.TryParseExact(master, "N", out var id) || id == Guid.Empty || master != id.ToString("N") ||
                            service.Length != 64 || !Array.TrueForAll(service.ToCharArray(), Uri.IsHexDigit) || !seen.Add((master, service)))
                            throw new InvalidDataException("项目令牌绑定无效或重复。");
                        MaterialService.ValidateToken((string)binding["token"]);
                        if (master == m_MasterGuid && service == m_ServiceHash) current = binding;
                    }
                    return (bindings, current);
                }

                /// <summary>
                /// 先保护整个私有目录，再在同一目录内原子替换文件。失败时保留原绑定。
                /// </summary>
                private void Write(JArray bindings)
                {
                    var json = new JObject { ["bindings"] = bindings }.ToString(Formatting.Indented);
                    if (Utf8.GetByteCount(json) > MaxFileBytes) throw new InvalidDataException("项目令牌配置过大。");
                    CheckPaths();
                    Directory.CreateDirectory(m_Directory);
                    string ignore = Path.Combine(m_Directory, ".gitignore");
                    if (!File.Exists(ignore))
                    {
                        using var file = new FileStream(ignore, FileMode.CreateNew, FileAccess.Write, FileShare.None);
                        using var writer = new StreamWriter(file, Utf8);
                        writer.WriteLine("*");
                    }

                    string temp = Path.Combine(m_Directory, Guid.NewGuid().ToString("N") + ".tmp");
                    try
                    {
                        using (var file = new FileStream(temp, FileMode.CreateNew, FileAccess.Write, FileShare.None))
                        using (var writer = new StreamWriter(file, Utf8))
                            writer.Write(json);
                        if (File.Exists(m_Path)) File.Replace(temp, m_Path, null);
                        else File.Move(temp, m_Path);
                    }
                    finally
                    {
                        if (File.Exists(temp)) File.Delete(temp);
                    }
                }

                /// <summary>
                /// 拒绝沿工程内的符号链接或目录联接读取、写入或删除项目外的令牌。
                /// </summary>
                private void CheckPaths()
                {
                    string nova = Path.GetDirectoryName(m_Directory);
                    foreach (string path in new[] { Path.GetDirectoryName(nova), nova, m_Directory, m_Path })
                    {
                        try
                        {
                            if ((File.GetAttributes(path) & FileAttributes.ReparsePoint) != 0)
                                throw new IOException("项目令牌存储路径不能使用链接。");
                        }
                        catch (FileNotFoundException) { return; }
                        catch (DirectoryNotFoundException) { return; }
                    }
                }
            }
        }
    }
}
