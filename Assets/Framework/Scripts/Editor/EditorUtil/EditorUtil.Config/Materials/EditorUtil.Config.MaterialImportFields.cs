/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  EditorUtil.Config.MaterialImportFields.cs
 * author:    Nova
 * created:   2026/12/09
 * descrip:   在物理配置坐标内比对和合并已确认的运营物料
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Text.RegularExpressions;
using Newtonsoft.Json.Linq;
using NovaFramework.Runtime;
using UnityEditor;
using UnityEngine;

namespace NovaFramework.Editor
{
    public static partial class EditorUtil
    {
        public static partial class Config
        {
            /// <summary>
            /// 把已选中的运营物料合并到一个物理坐标的工作副本，按真实序列化值生成预览。
            /// </summary>
            internal static class MaterialImportFields
            {
                /// <summary>
                /// 报告实际比较的字段值；有序广告组允许预览进一步区分组内 ID 的增删。
                /// </summary>
                internal delegate void ReportField(string label, string before, string after, bool isAdIdGroup = false);

                private static readonly (string Key, string Path, string Label, SerializedPropertyType Type)[] ProductFields =
                {
                    ("tableId", "m_TableId", "表 ID", SerializedPropertyType.Integer),
                    ("name", "m_Name", "名称", SerializedPropertyType.String),
                    ("productId", "m_ProductID", "商店商品 ID", SerializedPropertyType.String),
                    ("thirdProductId", "m_ThirdProductID", "第三方商品 ID", SerializedPropertyType.String),
                    ("type", "m_ProductType", "商品类型", SerializedPropertyType.Enum),
                    ("subscriptionGroup", "m_SubGroupID", "订阅组", SerializedPropertyType.Integer),
                    ("price", "m_Price", "价格", SerializedPropertyType.String),
                    ("currency", "m_Currency", "币种", SerializedPropertyType.String),
                    ("remark", "m_EditorNote", "备注", SerializedPropertyType.String),
                };

                internal static readonly Regex PlacementKey = new Regex(
                    @"\A(RVPlacementGroups|InterPlacementGroups|AppOpenPlacementGroups|BannerPlacementIds)\[(0|[1-9][0-9]{0,3})\]\z",
                    RegexOptions.CultureInvariant);

                /// <summary>
                /// 只修改调用方传入的副本；附件交给同一预演登记，保存和确认由上层统一处理。
                /// </summary>
                internal static void Apply(string mid, SerializedProperty root, IReadOnlyList<MaterialRecord> rows,
                    MaterialImportFiles files, PlatformType platform, ReportField difference)
                {
                    if (rows.Count == 0) return;
                    if (root == null || (mid == "app" ? root.propertyType != SerializedPropertyType.Generic :
                        root.propertyType != SerializedPropertyType.ManagedReference || string.IsNullOrEmpty(root.managedReferenceFullTypename)))
                        throw new InvalidOperationException("目标坐标缺少对应的应用或 SDK 配置。");

                    switch (mid)
                    {
                        case "pay":
                            MergeProducts(root, rows, difference);
                            return;
                        case "max":
                        case "admob":
                            MergeAds(mid, root, rows, platform, difference);
                            return;
                        case "fire":
                            foreach (MaterialRecord row in rows)
                            {
                                if (row.Key != "google-services.json" && row.Key != "GoogleService-Info.plist")
                                    throw new InvalidOperationException("不支持此 Firebase 文件。");
                                files.Firebase(row.Key, row.Value);
                            }
                            return;
                    }

                    foreach (MaterialRecord row in rows)
                    {
                        if (mid == "dm" && row.Key == "DefaultConfig")
                        {
                            SerializedProperty field = Field(root, "m_DefaultConfig", SerializedPropertyType.ObjectReference);
                            var current = field.objectReferenceValue as TextAsset;
                            if (current == null && (field.objectReferenceValue != null || field.objectReferenceInstanceIDValue != 0))
                                throw new InvalidOperationException("默认实验配置的现有文本资产引用无效。");
                            TextAsset next = files.Experiment(row.Value, current);
                            if (next == null) throw new InvalidOperationException("无法确定默认实验配置的文本资产。");
                            string originalText = files.ExperimentText(current);
                            if (current != next)
                            {
                                field.objectReferenceValue = next;
                                if (field.objectReferenceValue != next) throw new InvalidOperationException("目标字段无法引用默认实验配置的文本资产。");
                            }
                            difference("默认实验配置文件", AssetLabel(current), AssetLabel(next));
                            difference("默认实验配置内容", originalText, row.Value);
                            continue;
                        }
                        WriteString(root, row, false, difference);
                    }
                }

                /// <summary>
                /// 仅按已安装模块的本地声明写入字符串，保留 ID 前导零和原文。
                /// </summary>
                private static void WriteString(SerializedProperty root, MaterialRecord row, bool added, ReportField difference)
                {
                    var field = row.LocalField;
                    if ((string)field?["binding"]?["kind"] != "property")
                        throw new InvalidOperationException("当前配置缺少可写的本地字段绑定。");
                    string path = (string)field["binding"]["path"];
                    WriteValue(Field(root, path, SerializedPropertyType.String), new JValue(row.Value), (string)field["label"], added, difference);
                }

                /// <summary>
                /// 按数值表 ID 就地合并商品；保留旧顺序和未交付的可选字段，只在末尾追加新商品。
                /// </summary>
                private static void MergeProducts(SerializedProperty root, IReadOnlyList<MaterialRecord> rows,
                    ReportField difference)
                {
                    SerializedProperty items = ListField(root, "m_Products.m_Items");
                    var existing = new Dictionary<long, int>();
                    if (items.arraySize > 0) ValidateProductShape(items.GetArrayElementAtIndex(0));
                    for (int index = 0; index < items.arraySize; index++)
                    {
                        SerializedProperty entry = items.GetArrayElementAtIndex(index);
                        long id = Field(entry, "m_TableId", SerializedPropertyType.Integer).longValue;
                        if (!existing.TryAdd(id, index)) throw new InvalidOperationException($"现有商品表中包含重复的表 ID {id}。");
                        SerializedProperty type = Field(entry, "m_ProductType", SerializedPropertyType.Enum);
                        if (type.enumValueIndex < 0 || type.enumValueIndex >= type.enumNames.Length)
                            throw new InvalidOperationException($"商品 {id} 的现有商品类型无法识别。");
                    }

                    var selected = new HashSet<long>();
                    foreach (MaterialRecord row in rows)
                    {
                        JObject product = row.Product;
                        if (!uint.TryParse((string)product?["tableId"], NumberStyles.AllowLeadingSign,
                                CultureInfo.InvariantCulture, out uint id) || id == 0 || !selected.Add(id))
                            throw new InvalidOperationException("适用物料中的商品表 ID 无效或重复。");
                        bool added = !existing.TryGetValue(id, out int index);
                        if (added)
                        {
                            index = items.arraySize;
                            items.arraySize = index + 1;
                        }
                        SerializedProperty entry = items.GetArrayElementAtIndex(index);
                        if (added && index == 0) ValidateProductShape(entry);
                        foreach (var spec in ProductFields)
                        {
                            JToken token = product[spec.Key];
                            if (token?.Type != JTokenType.String) throw new InvalidOperationException($"商品 {id} 缺少有效的{spec.Label}。");
                            string raw = token.Value<string>();
                            if (!added && raw.Length == 0) continue;

                            // Unity 增长列表时可能复制上一项。新增商品的所有字段（含空值）均使用本行值覆盖。
                            if (spec.Key == "tableId") token = new JValue((long)id);
                            if (spec.Key == "subscriptionGroup")
                            {
                                int group = 0;
                                if (raw.Length > 0 && (!int.TryParse(raw, NumberStyles.AllowLeadingSign,
                                        CultureInfo.InvariantCulture, out group) || group < 0))
                                    throw new InvalidOperationException($"商品 {id} 的订阅组无效。");
                                token = new JValue((long)group);
                            }
                            WriteValue(Field(entry, spec.Path, spec.Type), token, $"商品 {id} · {spec.Label}", added, difference);
                        }
                        SerializedProperty productType = Field(entry, "m_ProductType", SerializedPropertyType.Enum);
                        if (Field(entry, "m_SubGroupID", SerializedPropertyType.Integer).intValue != 0 &&
                            productType.enumNames[productType.enumValueIndex] != "Subscription")
                            throw new InvalidOperationException($"商品 {id} 合并后为非订阅商品，须在物料中将订阅组明确设为 0。");
                    }
                }

                /// <summary>
                /// 核实实际商品列及类型，防止新增行时把未知版本的列从上一条商品复制过来。
                /// </summary>
                private static void ValidateProductShape(SerializedProperty entry)
                {
                    if (entry.propertyType != SerializedPropertyType.Generic)
                        throw new InvalidOperationException("目标商品列表的元素类型与当前物料不兼容。");
                    int columns = 0;
                    using (SerializedProperty cursor = entry.Copy())
                    {
                        if (cursor.Next(true))
                        {
                            do
                            {
                                if (cursor.depth != entry.depth + 1) break;
                                columns++;
                            } while (cursor.Next(false));
                        }
                    }
                    if (columns != ProductFields.Length) throw new InvalidOperationException("目标商品表的列结构与当前物料不兼容。");
                    foreach (var spec in ProductFields) Field(entry, spec.Path, spec.Type);
                    if (!Field(entry, "m_ProductType", SerializedPropertyType.Enum).enumNames.SequenceEqual(
                            new[] { "Consumable", "NonConsumable", "Subscription" }))
                        throw new InvalidOperationException("目标支付包的商品类型与当前物料不兼容。");
                }

                /// <summary>
                /// 根据真实广告渠道类型合并应用和广告位信息，只有本平台的适用物料才触发渠道启用。
                /// </summary>
                private static void MergeAds(string mid, SerializedProperty root, IReadOnlyList<MaterialRecord> rows,
                    PlatformType platform, ReportField difference)
                {
                    string brand = mid == "max" ? "MAX" : "AdMob";
                    bool local = rows.Any(row => LocalAdRow(row, platform));
                    var applicable = rows.Where(row => LocalAdRow(row, platform) || mid == "max" &&
                        (row.Key == "AdMobAppIdAndroid" || row.Key == "AdMobAppIdIOS")).ToArray();
                    if (applicable.Length == 0) return;
                    SerializedProperty channel = AdChannel(root, mid, brand, local, difference, out bool added);
                    if (channel == null) return;
                    if (local)
                    {
                        SerializedProperty enabled = Field(channel, "m_Enabled", SerializedPropertyType.Boolean);
                        WriteValue(enabled, new JValue(true), brand + " 渠道启用", added, difference);
                    }

                    var placements = new Dictionary<string, SortedDictionary<int, string>>(StringComparer.Ordinal);
                    foreach (MaterialRecord row in applicable)
                    {
                        Match match = PlacementKey.Match(row.Key);
                        if (!match.Success)
                        {
                            WriteString(channel, row, added, difference);
                            continue;
                        }
                        string format = match.Groups[1].Value;
                        int index = int.Parse(match.Groups[2].Value, CultureInfo.InvariantCulture);
                        if (!placements.TryGetValue(format, out var groups))
                            placements.Add(format, groups = new SortedDictionary<int, string>());
                        if (index >= 1024 || groups.ContainsKey(index)) throw new InvalidOperationException("广告组索引重复或超出范围。");
                        groups.Add(index, row.Value);
                    }
                    foreach (var format in placements)
                        MergePlacements(channel, brand, format.Key, format.Value, added, difference);
                }

                /// <summary>
                /// 仅关闭物料明确跳过的已有广告渠道，不创建渠道或删除广告位和应用参数。
                /// </summary>
                internal static void DisableAdChannel(string mid, SerializedProperty root, ReportField difference)
                {
                    string brand = mid == "max" ? "MAX" : "AdMob";
                    SerializedProperty channel = AdChannel(root, mid, brand, false, difference, out _);
                    if (channel == null) return;
                    var enabled = Field(channel, "m_Enabled", SerializedPropertyType.Boolean);
                    WriteValue(enabled, new JValue(false), brand + " 渠道启用", false, difference);
                }

                /// <summary>
                /// 核对来源平台和平台专属应用 ID；跨平台备用 ID 只补参数。
                /// </summary>
                internal static bool LocalAdRow(MaterialRecord row, PlatformType platform)
                {
                    if (platform != PlatformType.Android && platform != PlatformType.iOS) return false;
                    if (row.Platform != "all" && row.Platform != "共用" && row.Platform != platform.ToString()) return false;
                    if (row.Key == "AdMobAppIdAndroid" || row.Key == "AppIdAndroid") return platform == PlatformType.Android;
                    if (row.Key == "AdMobAppIdIOS" || row.Key == "AppIdIOS") return platform == PlatformType.iOS;
                    return true;
                }

                /// <summary>
                /// 取得广告渠道的真实程序集和配置类，供读写两侧定位同一渠道。
                /// </summary>
                internal static (string assembly, string typeName) AdChannelType(string mid)
                {
                    string assembly = mid == "max" ? "NovaFramework.SDK.MaxAdPlugin.Runtime" : "NovaFramework.SDK.AdMobAdPlugin.Runtime";
                    return (assembly, assembly + (mid == "max" ? ".MaxAdChannelConfig" : ".AdMobAdChannelConfig"));
                }

                /// <summary>
                /// 按已登记的程序集和完整类名定位唯一渠道，必要时在工作副本末尾添加独立实例。
                /// </summary>
                private static SerializedProperty AdChannel(SerializedProperty root, string mid, string brand, bool create,
                    ReportField difference, out bool added)
                {
                    var (assembly, typeName) = AdChannelType(mid);
                    string serializedType = assembly + " " + typeName;
                    SerializedProperty items = ListField(root, "m_ChannelConfigs.m_Items");
                    var types = new HashSet<string>(StringComparer.Ordinal);
                    SerializedProperty match = null;
                    added = false;
                    for (int index = 0; index < items.arraySize; index++)
                    {
                        SerializedProperty item = items.GetArrayElementAtIndex(index);
                        if (item.propertyType != SerializedPropertyType.ManagedReference || string.IsNullOrEmpty(item.managedReferenceFullTypename))
                            throw new InvalidOperationException("现有广告渠道含有缺失的配置类型。");
                        string name = item.managedReferenceFullTypename;
                        if (!types.Add(name)) throw new InvalidOperationException("现有广告渠道中包含重复的配置类型。");
                        if (name == serializedType) match = item;
                        else if (name.EndsWith(" " + typeName, StringComparison.Ordinal))
                            throw new InvalidOperationException(brand + " 广告渠道配置来自无法识别的程序集。");
                    }
                    if (match != null || !create) return match;

                    Type type = Type.GetType(typeName + ", " + assembly, false);
                    if (type == null || !type.IsSerializable || type.IsAbstract || type.GetConstructor(Type.EmptyTypes) == null)
                        throw new InvalidOperationException("项目缺少可实例化的 " + brand + " 广告渠道包。");
                    int last = items.arraySize;
                    items.arraySize = last + 1;
                    SerializedProperty next = items.GetArrayElementAtIndex(last);
                    if (next.propertyType != SerializedPropertyType.ManagedReference)
                        throw new InvalidOperationException("目标广告渠道列表不支持多态配置。");
                    next.managedReferenceValue = Activator.CreateInstance(type);
                    difference(brand + " 广告渠道", null, brand);
                    added = true;
                    return next;
                }

                /// <summary>
                /// 按原索引比较完整广告 ID 表达式；新增的空位显式留空，保留未交付的所有广告组。
                /// </summary>
                private static void MergePlacements(SerializedProperty channel, string brand, string format,
                    SortedDictionary<int, string> groups, bool channelAdded, ReportField difference)
                {
                    string name = format switch
                    {
                        "RVPlacementGroups" => "激励视频广告组",
                        "InterPlacementGroups" => "插屏广告组",
                        "AppOpenPlacementGroups" => "开屏广告组",
                        "BannerPlacementIds" => "横幅广告位",
                        _ => throw new InvalidOperationException("无法识别广告组格式。"),
                    };
                    string label = brand + " · " + name;
                    SerializedProperty list = ListField(channel, "m_" + format);
                    int oldLength = list.arraySize;
                    int length = Math.Max(oldLength, groups.Keys.Last() + 1);
                    if (length > oldLength) list.arraySize = length;
                    if (list.GetArrayElementAtIndex(0).propertyType != SerializedPropertyType.String)
                        throw new InvalidOperationException(label + "不是字符串列表。");
                    if (length > oldLength)
                    {
                        for (int index = oldLength; index < length; index++)
                            list.GetArrayElementAtIndex(index).stringValue = string.Empty;
                        difference(label + "数量", channelAdded ? null : oldLength.ToString(CultureInfo.InvariantCulture),
                            length.ToString(CultureInfo.InvariantCulture));
                    }
                    foreach (var group in groups)
                        WriteValue(list.GetArrayElementAtIndex(group.Key), new JValue(group.Value),
                            $"{label} [{group.Key}]", channelAdded || group.Key >= oldLength, difference, isAdIdGroup: format != "BannerPlacementIds");
                }

                /// <summary>
                /// 只接受实际类型与已登记绑定相同的序列化字段。
                /// </summary>
                private static SerializedProperty Field(SerializedProperty root, string path, SerializedPropertyType expected)
                {
                    SerializedProperty field = root.FindPropertyRelative(path);
                    if (field == null || field.propertyType != expected)
                        throw new InvalidOperationException($"目标配置字段 {path} 缺失或类型不匹配，请核对当前包版本。");
                    return field;
                }

                /// <summary>
                /// 核对序列化集合形状，避免将同名的普通结构当成列表。
                /// </summary>
                private static SerializedProperty ListField(SerializedProperty root, string path)
                {
                    SerializedProperty field = Field(root, path, SerializedPropertyType.Generic);
                    if (!field.isArray) throw new InvalidOperationException($"目标配置字段 {path} 不是列表。");
                    return field;
                }

                /// <summary>
                /// 复用面板的严格值转换，展示已有值与实际写入值；新增元素的旧值为空缺。
                /// </summary>
                private static void WriteValue(SerializedProperty field, JToken wanted, string label, bool added,
                    ReportField difference, bool isAdIdGroup = false)
                {
                    JToken previous = SerializedPropertyValues.Read(field);
                    if (JToken.DeepEquals(previous, wanted))
                    {
                        string value = Display(previous);
                        difference(label, added ? null : value, value, isAdIdGroup);
                        return;
                    }
                    SerializedPropertyValues.Set(field, wanted);
                    difference(label, added ? null : Display(previous), Display(SerializedPropertyValues.Read(field)), isAdIdGroup);
                }

                /// <summary>
                /// 保留原始字符串、金额和枚举标识；布尔开关显示为启用状态。
                /// </summary>
                private static string Display(JToken value)
                {
                    if (value.Type == JTokenType.Boolean) return value.Value<bool>() ? "已启用" : "已关闭";
                    return Convert.ToString(((JValue)value).Value, CultureInfo.InvariantCulture);
                }

                /// <summary>
                /// 持久文本资产显示真实路径，预演中新建的文本资产使用登记的名称。
                /// </summary>
                private static string AssetLabel(TextAsset asset)
                {
                    if (asset == null) return null;
                    string path = AssetDatabase.GetAssetPath(asset);
                    return string.IsNullOrEmpty(path) ? asset.name : path;
                }
            }
        }
    }
}
