/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  EditorUtil.Config.MaterialPreviewSession.cs
 * author:    Nova
 * created:   2026/12/17
 * descrip:   在编辑器内存中保留已经核对的双服物料预览，供确认时使用
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using UnityEditor;
using Coord = NovaFramework.Editor.EditorUtil.Config.DimensionProjector.Coord;

namespace NovaFramework.Editor
{
    public static partial class EditorUtil
    {
        public static partial class Config
        {
            /// <summary>
            /// 每个目标只保留最近一次在线预览。对外只传随机编号，原始字段和附件不进入收据。
            /// </summary>
            internal sealed class MaterialPreviewSession : IDisposable
            {
                /// <summary>
                /// 仅由 Unity 主线程访问，按资产 GUID 隔离不同项目。
                /// </summary>
                private static readonly Dictionary<string, MaterialPreviewSession> s_Current = new();

                /// <summary>
                /// 取得物料时已经核对的响应头信息，提交前重新核对移动端包标识。
                /// </summary>
                private readonly MaterialService.Receipt m_Source;

                /// <summary>
                /// 当前服务及令牌绑定的摘要，不对外返回。
                /// </summary>
                private readonly string m_Binding;

                /// <summary>
                /// 预览时使用的服务设置只在当前编辑器进程有效。
                /// </summary>
                private readonly MaterialServiceSettings m_Settings;

                /// <summary>
                /// 不允许把同一份预览应用到导入设置已变化的资产。
                /// </summary>
                private readonly string m_MetaHash;

                /// <summary>
                /// 生成预览的 Master 及其一次性预览编号。
                /// </summary>
                internal readonly string MasterGuid, PreviewId;

                /// <summary>
                /// 使用单调时间限制未确认副本的存活时间。
                /// </summary>
                private readonly double m_Deadline;

                /// <summary>
                /// 确认时使用原预览，不按发布时间再次下载。
                /// </summary>
                internal readonly MaterialImportPlan Plan;

                /// <summary>
                /// 运营后台的实际发布时间。
                /// </summary>
                internal DateTimeOffset PublishedAt => m_Source.PublishedAt;

                /// <summary>
                /// 离开编辑状态、关闭编辑器或重载程序集前释放隐藏的工作副本和附件。
                /// </summary>
                static MaterialPreviewSession()
                {
                    AssemblyReloadEvents.beforeAssemblyReload += Clear;
                    EditorApplication.quitting += Clear;
                    EditorApplication.playModeStateChanged += state =>
                    {
                        if (state == PlayModeStateChange.ExitingEditMode) Clear();
                    };
                }

                /// <summary>
                /// 使用当前 Master 选中的坐标作为保存锚点，实际写入范围由交付决定。
                /// </summary>
                private MaterialPreviewSession(ConfigMasterSO master, MaterialServiceSettings settings,
                    MaterialService.Receipt source, string binding)
                {
                    MasterGuid = AssetDatabase.AssetPathToGUID(AssetDatabase.GetAssetPath(master));
                    m_MetaHash = MetaHash(AssetDatabase.GetAssetPath(master));
                    PreviewId = Guid.NewGuid().ToString("N");
                    m_Settings = settings;
                    m_Source = source;
                    m_Binding = binding;
                    m_Deadline = EditorApplication.timeSinceStartup + 300;
                    var anchor = new Coord(master.CurrentPlatform, master.CurrentChannel, master.CurrentDevelopMode);
                    Plan = MaterialImportPlan.PreviewOnline(master, source.Materials, anchor);
                    source.Materials = null;
                }

                /// <summary>
                /// 元数据身份单独复核，不把摘要传出编辑器。
                /// </summary>
                private static string MetaHash(string path)
                {
                    if (!GenerateActionCommon.TryResolveProjectPath(path + ".meta", "配置元数据", out var absolute, out _))
                        throw new InvalidDataException();
                    return GenerateActionCommon.ComputeFileHash(absolute, default);
                }

                /// <summary>
                /// 服务或本地令牌变化后，旧发布必须重新预览。
                /// </summary>
                internal static string Binding(MaterialServiceSettings settings, string token)
                {
                    using var sha = SHA256.Create();
                    return Convert.ToBase64String(sha.ComputeHash(Encoding.UTF8.GetBytes(settings.Origin.AbsoluteUri + "\n" + token)));
                }

                /// <summary>
                /// 只使用已验证的绑定，不写入、覆盖或恢复被暂停的令牌。
                /// </summary>
                internal static string ReadToken(MaterialServiceSettings settings, ConfigMasterSO master)
                {
                    var store = settings.TokensFor(master);
                    if (store == null) return null;
                    var saved = store.Read();
                    return saved.AutoFetchPaused ? null : saved.Token;
                }

                /// <summary>
                /// 回包和凭据均与目标匹配时才登记预览。
                /// </summary>
                internal static MaterialPreviewSession Create(ConfigMasterSO master, MaterialServiceSettings settings,
                    MaterialService.Receipt source, string binding)
                {
                    MaterialService.VerifyTarget(master, source);
                    string token = ReadToken(settings, master);
                    if (string.IsNullOrEmpty(token) || Binding(settings, token) != binding)
                        throw new InvalidOperationException("物料绑定已变化。");
                    var preview = new MaterialPreviewSession(master, settings, source, binding);
                    Discard(preview.MasterGuid);
                    if (s_Current.Count == 0) EditorApplication.update += Expire;
                    s_Current.Add(preview.MasterGuid, preview);
                    return preview;
                }

                /// <summary>
                /// 只读核对已保留的预览。领取写入计划时和实际执行时都必须检查。
                /// </summary>
                internal static MaterialPreviewSession Find(string guid, string previewId)
                {
                    if (!s_Current.TryGetValue(guid, out var preview) || preview.PreviewId != previewId ||
                        EditorApplication.timeSinceStartup >= preview.m_Deadline) return null;
                    preview.Plan.VerifyPreview();
                    if (MetaHash(preview.Plan.TargetPath) != preview.m_MetaHash) return null;
                    MaterialService.VerifyTarget(preview.Plan.Master, preview.m_Source);
                    return preview;
                }

                /// <summary>
                /// 写入前再次检查凭据绑定，并从可用预览中移除，调用方负责释放。
                /// </summary>
                internal void Take()
                {
                    if (!s_Current.TryGetValue(MasterGuid, out var current) || current != this)
                        throw new InvalidOperationException("物料预览已替换。");
                    Detach();
                    if (Binding(m_Settings, ReadToken(m_Settings, Plan.Master)) != m_Binding)
                        throw new InvalidOperationException("物料绑定已变化。");
                }

                /// <summary>
                /// 同一目标重新获取时先作废旧副本。
                /// </summary>
                internal static void Discard(string guid)
                {
                    if (s_Current.TryGetValue(guid, out var old)) old.Dispose();
                }

                /// <summary>
                /// 到期后移除副本，平时不分配集合。
                /// </summary>
                private static void Expire()
                {
                    double now = EditorApplication.timeSinceStartup;
                    foreach (var item in s_Current.Values)
                    {
                        if (now < item.m_Deadline) continue;
                        item.Dispose();
                        break;
                    }
                }

                /// <summary>
                /// 释放所有尚未确认的预览。
                /// </summary>
                private static void Clear()
                {
                    foreach (var item in s_Current.Values.ToArray()) item.Dispose();
                }

                /// <summary>
                /// 仅移除当前实例，避免较早的请求清除新版预览。
                /// </summary>
                private void Detach()
                {
                    if (s_Current.TryGetValue(MasterGuid, out var current) && current == this) s_Current.Remove(MasterGuid);
                    if (s_Current.Count == 0) EditorApplication.update -= Expire;
                }

                /// <summary>
                /// 删除临时对象，不改变持久化资产。
                /// </summary>
                public void Dispose()
                {
                    Detach();
                    Plan.Dispose();
                }
            }
        }
    }
}
