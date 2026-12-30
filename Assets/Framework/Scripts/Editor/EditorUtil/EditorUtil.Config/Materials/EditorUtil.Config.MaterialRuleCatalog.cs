/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  EditorUtil.Config.MaterialRuleCatalog.cs
 * author:    Codex
 * created:   2026/12/10
 * descrip:   从当前工程实际安装的包发现运营物料规则
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using Newtonsoft.Json.Linq;
using UnityEditor;
using PackageInfo = UnityEditor.PackageManager.PackageInfo;

namespace NovaFramework.Editor
{
    public static partial class EditorUtil
    {
        public static partial class Config
        {
            /// <summary>
            /// 每次预览读取当前安装包的本地绑定，保存前可通过指纹复核同一份规则。
            /// </summary>
            internal sealed class MaterialRuleCatalog
            {
                private const string FrameworkName = "com.solotopia.nova.framework";
                // 由随包交付规则定位当前 Framework，兼容 Assets 源码和 UPM 安装目录。
                private const string DeliverySchemaGuid = "c0a6debe99b64031836e521a569c03e7";
                internal JObject DeliverySchema { get; private set; }
                private const string CommonDirectory = "Scripts/Editor/EditorUtil/EditorUtil.Config/Materials";
                private readonly SortedDictionary<string, JObject> m_Modules = new(StringComparer.Ordinal);
                internal IReadOnlyDictionary<string, JObject> Modules => m_Modules;
                internal string Fingerprint { get; private set; }

                /// <summary>
                /// 定位实际加载的 Framework 及各已注册模块。未安装的源码目录不会参与解析。
                /// </summary>
                internal static MaterialRuleCatalog Load()
                {
                    string schemaPath = AssetDatabase.GUIDToAssetPath(DeliverySchemaGuid);
                    const string suffix = "/" + CommonDirectory + "/material-delivery-v4.schema.json";
                    if (!schemaPath.EndsWith(suffix, StringComparison.Ordinal))
                        throw new InvalidDataException("找不到当前工程使用的 Nova 双服物料规则。");
                    var packageInfo = PackageInfo.FindForAssetPath(schemaPath);
                    string frameworkRoot = packageInfo == null
                        ? Path.GetFullPath(schemaPath.Substring(0, schemaPath.Length - suffix.Length))
                        : packageInfo.resolvedPath;
                    string manifest = Path.Combine(frameworkRoot, "package.json");
                    if (!File.Exists(manifest) || (string)JObject.Parse(File.ReadAllText(manifest))["name"] != FrameworkName)
                        throw new InvalidDataException("找不到当前工程使用的 Nova Framework 物料规则。");
                    string directory = Path.Combine(frameworkRoot, CommonDirectory);
                    var catalog = new MaterialRuleCatalog
                    {
                        DeliverySchema = ReadRule(Path.Combine(directory, Path.GetFileName(schemaPath)))
                    };
                    catalog.Collect(FrameworkName, directory, true);
                    foreach (var package in PackageInfo.GetAllRegisteredPackages())
                    {
                        if (package.name != FrameworkName && !string.IsNullOrEmpty(package.resolvedPath))
                            catalog.Collect(package.name, Path.Combine(package.resolvedPath, "Nova", "Materials"), false);
                    }
                    if (!catalog.m_Modules.ContainsKey("app"))
                        throw new InvalidDataException("当前 Framework 缺少应用配置物料规则。");
                    using var hash = SHA256.Create();
                    string content = string.Join("\n", catalog.m_Modules.Values.Prepend(catalog.DeliverySchema).Select(rule => rule.ToString(Newtonsoft.Json.Formatting.None)));
                    catalog.Fingerprint = Convert.ToBase64String(hash.ComputeHash(Encoding.UTF8.GetBytes(content)));
                    return catalog;
                }

                /// <summary>
                /// 读取本地声明并拒绝同名字段，保证预览和保存按相同规则解释。
                /// </summary>
                private static JObject ReadRule(string file) =>
                    JObject.Parse(File.ReadAllText(file), new JsonLoadSettings { DuplicatePropertyNameHandling = DuplicatePropertyNameHandling.Error });

                /// <summary>
                /// 只接收固定目录内的模块声明。重复模块、错误归属或无效绑定会中止预览。
                /// </summary>
                private void Collect(string packageName, string directory, bool common)
                {
                    if (!Directory.Exists(directory)) return;
                    foreach (string file in Directory.GetFiles(directory, "*.rules.json", SearchOption.TopDirectoryOnly))
                    {
                        JObject rule = ReadRule(file);
                        string id = (string)rule["moduleId"];
                        bool Valid(string name, string pattern) => name != null && Regex.IsMatch(name, pattern, RegexOptions.CultureInvariant)
                            && name != "constructor" && name != "prototype" && name != "__proto__";
                        bool correctOwner = common ? id == "app" && (string)rule["target"]?["kind"] == "app" :
                            id != "app" && (string)rule["target"]?["kind"] == "sdkPanel" && !string.IsNullOrWhiteSpace((string)rule["target"]?["configType"]);
                        if (!Valid(id, @"^[a-z][a-z0-9_-]{0,63}\z") || Path.GetFileName(file) != id + ".rules.json" ||
                            (string)rule["packageName"] != packageName || (int?)rule["ruleFormat"] != 1 || !correctOwner ||
                            !((int?)rule["contractRevision"] > 0) || !(rule["fields"] is JArray fields) ||
                            !(rule["platforms"] is JArray platforms) || platforms.Count == 0 || m_Modules.ContainsKey(id))
                            throw new InvalidDataException(packageName + " 的物料声明无效或模块冲突：" + Path.GetFileName(file));
                        if (id == "pay" || (string)rule["kind"] == "pay") ValidatePaymentRule(rule);
                        var keys = new HashSet<string>(StringComparer.Ordinal);
                        foreach (var field in fields)
                        {
                            string key = (string)field["key"];
                            string kind = (string)field["binding"]?["kind"];
                            if (!Valid(key, @"^[A-Za-z][A-Za-z0-9_.-]{0,95}\z") || !keys.Add(key) ||
                                (string)field["type"] != "string" || (kind != "handler" && kind != "property") ||
                                (kind == "property" && !Valid((string)field["binding"]["path"], @"^[A-Za-z_][A-Za-z0-9_]*\z")))
                                throw new InvalidDataException(packageName + " 的物料字段绑定无效：" + key);
                        }
                        m_Modules.Add(id, rule);
                    }
                }

                /// <summary>
                /// 支付包须同时提供完整商品列和每种结算方式的平台范围，缺失时停止预览。
                /// </summary>
                private static void ValidatePaymentRule(JObject rule)
                {
                    if ((string)rule["moduleId"] != "pay" || (string)rule["kind"] != "pay" ||
                        rule["productSchema"] is not JObject schema || (string)schema["type"] != "object" ||
                        (bool?)schema["additionalProperties"] != false || schema["properties"] is not JObject columns ||
                        schema["required"] is not JArray required || !required.Values<string>().ToHashSet().SetEquals(columns.Properties().Select(p => p.Name)) ||
                        columns["store"]?["enum"] is not JArray stores || !stores.Values<string>().Contains("auto") ||
                        rule["paymentPlatforms"] is not JObject routes || !routes.HasValues ||
                        stores.Values<string>().Where(s => s != "auto").Any(s => routes[s] is not JArray platforms ||
                            !platforms.HasValues || platforms.Values<string>().Except(rule["platforms"].Values<string>()).Any()))
                        throw new InvalidDataException("支付包缺少有效的商品规则或支付平台范围。");
                }
            }
        }
    }
}
