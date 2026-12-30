/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  EditorUtil.Build.TemporaryBuildSettings.cs
 * author:    Nova
 * created:   2026/12/30
 * descrip:   Player 构建临时开关与活动构建配置的安全恢复
 ***************************************************************/

using System;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;
using UnityEditor;
using UnityEditor.Build.Profile;
using UnityEngine;

namespace NovaFramework.Editor
{
    public static partial class EditorUtil
    {
        public static partial class Build
        {
            /// <summary>在同一份活动配置上成对应用和恢复开关，只有本次临时值落盘时才保存该资产。</summary>
            internal sealed class TemporaryBuildSettings
            {
                private readonly bool m_PreviousDevelopment = EditorUserBuildSettings.development;
                private readonly bool m_ChangeDevelopment;
                private readonly bool? m_PreviousBundle;
                private readonly BuildProfile m_Profile;
                private readonly string m_Path;
                private readonly string m_Guid;
                private readonly string m_Memory;
                private readonly string m_Disk;
                private readonly string m_TemporaryDisk;

                /// <summary>在任何临时写入前核对活动配置。只读快照失败不阻断原有打包流程。</summary>
                internal TemporaryBuildSettings(bool development, bool? buildAppBundle)
                {
                    m_ChangeDevelopment = development != m_PreviousDevelopment;
                    if (buildAppBundle.HasValue)
                    {
                        bool previous = EditorUserBuildSettings.buildAppBundle;
                        if (previous != buildAppBundle.Value) m_PreviousBundle = previous;
                    }
                    if (!m_ChangeDevelopment && !m_PreviousBundle.HasValue) return;

                    m_Profile = BuildProfile.GetActiveBuildProfile();
                    if (m_Profile == null) return;
                    m_Path = AssetDatabase.GetAssetPath(m_Profile);
                    try
                    {
                        if (!m_Path.StartsWith("Assets/", StringComparison.Ordinal) ||
                            !AssetDatabase.IsMainAsset(m_Profile) || EditorUtility.IsDirty(m_Profile)) return;
                        m_Guid = AssetDatabase.AssetPathToGUID(m_Path);
                        m_Memory = EditorJsonUtility.ToJson(m_Profile);
                        m_Disk = ReadProfile();
                        // 保存主资产也会保存同文件的子资产，只接受单一对象的文本配置。
                        if (!m_Disk.StartsWith("%YAML ", StringComparison.Ordinal) ||
                            Regex.Matches(m_Disk, @"(?m)^--- !u!").Count != 1) return;
                        using var serialized = new SerializedObject(m_Profile);
                        string expected = m_Disk;
                        if (m_ChangeDevelopment)
                            expected = ExpectSwitch(serialized, expected, "m_Development", m_PreviousDevelopment);
                        if (m_PreviousBundle.HasValue)
                            expected = ExpectSwitch(serialized, expected, "m_BuildAppBundle", m_PreviousBundle.Value);
                        m_TemporaryDisk = expected;
                    }
                    catch (Exception)
                    {
                        // 不支持的序列化格式或不可读的资产，恢复时统一给出路径。
                        m_TemporaryDisk = null;
                    }
                }

                /// <summary>相同值不重复写入，避免 Unity 将未改动的活动配置标脏。</summary>
                internal void Apply()
                {
                    if (m_PreviousBundle.HasValue) EditorUserBuildSettings.buildAppBundle = !m_PreviousBundle.Value;
                    if (m_ChangeDevelopment) EditorUserBuildSettings.development = !m_PreviousDevelopment;
                }

                /// <summary>先核实当前开关仍归本次构建，再恢复内存。保存失败只告警，不遮蔽构建异常。</summary>
                internal void Restore()
                {
                    if (!m_ChangeDevelopment && !m_PreviousBundle.HasValue) return;
                    var active = BuildProfile.GetActiveBuildProfile();
                    if (active != m_Profile || (active == null && !ReferenceEquals(m_Profile, null)))
                    {
                        Warn("活动配置已切换或移除");
                        return;
                    }

                    // 恢复开关本身就会标脏，因此必须在恢复前判断是否存在构建期间留下的草稿。
                    bool clean = active != null && !EditorUtility.IsDirty(active);
                    bool ownsDevelopment = m_ChangeDevelopment && EditorUserBuildSettings.development != m_PreviousDevelopment;
                    bool ownsBundle = m_PreviousBundle.HasValue && EditorUserBuildSettings.buildAppBundle != m_PreviousBundle.Value;
                    if (ownsDevelopment) EditorUserBuildSettings.development = m_PreviousDevelopment;
                    if (ownsBundle) EditorUserBuildSettings.buildAppBundle = m_PreviousBundle.Value;
                    if (active == null) return;

                    try
                    {
                        if (m_TemporaryDisk == null || string.IsNullOrEmpty(m_Guid) ||
                            AssetDatabase.GetAssetPath(active) != m_Path || AssetDatabase.AssetPathToGUID(m_Path) != m_Guid)
                        {
                            Warn("构建前有未保存的修改，或无法核实配置文件");
                            return;
                        }

                        string current = ReadProfile();
                        if (current == m_Disk) return;
                        if (!clean || ownsDevelopment != m_ChangeDevelopment || ownsBundle != m_PreviousBundle.HasValue ||
                            current != m_TemporaryDisk || !AssetDatabase.IsOpenForEdit(active) ||
                            EditorJsonUtility.ToJson(active) != m_Memory || ReadProfile() != current)
                        {
                            Warn("配置存在其他修改或不可写");
                            return;
                        }

                        // 仅由 Unity 保存已核实的单个配置，不全局保存，也不直接改写资产文本。
                        EditorUtility.SetDirty(active);
                        AssetDatabase.SaveAssetIfDirty(active);
                        if (ReadProfile() != m_Disk) Warn("保存后文件与构建前不一致");
                    }
                    catch (Exception error)
                    {
                        Warn("无法核对或保存配置，" + error.GetType().Name);
                    }
                }

                /// <summary>按完整 UTF-8 字节读取文本，保留字节序标记与换行差异。二进制配置不自动保存。</summary>
                private string ReadProfile()
                {
                    string file = Path.Combine(Application.dataPath, m_Path.Substring("Assets/".Length));
                    return new UTF8Encoding(false, true).GetString(File.ReadAllBytes(file));
                }

                /// <summary>仅构造比对用文本。字段须唯一且与原开关吻合，任何其他字节差异都会拒绝保存。</summary>
                private static string ExpectSwitch(SerializedObject profile, string text, string field, bool previous)
                {
                    var property = profile.FindProperty("m_PlatformBuildProfile." + field);
                    if (text == null || property == null || property.propertyType != SerializedPropertyType.Boolean ||
                        property.boolValue != previous) return null;
                    var matches = Regex.Matches(text, @"(?m)^ +" + field + @": ([01])\r?$");
                    if (matches.Count != 1) return null;
                    Group value = matches[0].Groups[1];
                    if (value.Value != (previous ? "1" : "0")) return null;
                    return text.Remove(value.Index, 1).Insert(value.Index, previous ? "0" : "1");
                }

                /// <summary>保留草稿和磁盘差异，提示按原资产路径人工复核。</summary>
                private void Warn(string reason)
                {
                    string path = string.IsNullOrEmpty(m_Path) ? "无持久化路径" : m_Path;
                    Debug.LogWarning($"{c_LogPrefix} 活动 Build Profile（{path}）{reason}，磁盘可能仍保留临时开发模式或 AAB 设置，请人工核对并保存。");
                }
            }
        }
    }
}
