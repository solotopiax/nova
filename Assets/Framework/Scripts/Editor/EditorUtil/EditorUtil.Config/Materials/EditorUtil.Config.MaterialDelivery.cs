/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  EditorUtil.Config.MaterialDelivery.cs
 * author:    Codex
 * created:   2026/12/9
 * descrip:   正式运营物料校验与平台、渠道、环境匹配
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;
using System.Xml;
using System.Xml.Linq;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;
using NovaFramework.Runtime;

namespace NovaFramework.Editor
{
    public static partial class EditorUtil
    {
        public static partial class Config
        {
            /// <summary>
            /// 一条已确认的来源记录，保存原始文本。支付主键统一为无前缀的十进制商品表 ID。
            /// </summary>
            internal sealed class MaterialRecord
            {
                internal string Key { get; }
                internal string Value { get; }
                internal string Platform { get; }
                internal string Channel { get; }
                internal JObject Product { get; }
                internal JObject LocalField { get; }

                /// <summary>
                /// 从已按正式 Schema 校验的行读取字段；支付保留原行，附件值不转换换行、编码标记或日期文本。
                /// </summary>
                internal MaterialRecord(JObject row, string productKey, JObject localField = null)
                {
                    bool product = productKey != null;
                    Key = productKey ?? (string)row["key"];
                    Value = product ? string.Empty : (string)row["value"];
                    Platform = (string)row["platform"];
                    Channel = (string)row["channel"];
                    // 支付需要保留完整商品列。与响应树分离，避免复核时持有原始附件和其它模块的内容。
                    Product = product ? (JObject)row.DeepClone() : null;
                    LocalField = localField;
                }
            }

            /// <summary>
            /// 读取最新发布的双服物料，按当前物理坐标选择来源。此对象不持有或写入 Master。
            /// </summary>
            internal sealed class MaterialDelivery
            {
                private readonly Dictionary<(string, DevelopMode), (string decision, IReadOnlyList<MaterialRecord> rows)> m_Parts = new();
                private readonly Dictionary<string, string> m_Names = new(StringComparer.Ordinal);
                private MaterialRuleCatalog m_Catalog;
                private HashSet<string> m_Platforms, m_Channels;
                internal IReadOnlyList<string> Ids { get; private set; }
                internal IEnumerable<string> LocalIds => m_Catalog.Modules.Keys;

                /// <summary>
                /// 使用本次交付的模块清单取名，包括当前未安装的待确认项。
                /// </summary>
                internal string Label(string mid) => m_Names[mid];

                /// <summary>
                /// 从本地声明取得 SDK 类型，应用配置没有 SDK 类型。
                /// </summary>
                internal string ConfigType(string mid) => (string)m_Catalog.Modules[mid]["target"]["configType"];

                /// <summary>
                /// 确认前核对预览使用的本地规则，防止包更新后继续提交旧映射。
                /// </summary>
                internal void VerifyLocalRules()
                {
                    if (m_Catalog.Fingerprint != MaterialRuleCatalog.Load().Fingerprint)
                        throw new InvalidOperationException("本地物料规则已更新，请重新加载并比较。");
                }

                /// <summary>
                /// 校验双服交付并以安装包内规则解释已确认的字段。线上名称、修订和范围均不能指定序列化路径。
                /// </summary>
                internal static MaterialDelivery ParseModules(JObject document, MaterialRuleCatalog catalog)
                {
                    string issue = SchemaIssue(document, catalog.DeliverySchema, "运营物料");
                    Require(issue == null, issue ?? "运营物料", "不符合正式 v4 交付结构");
                    var result = new MaterialDelivery { m_Catalog = catalog };
                    foreach (var local in catalog.Modules)
                        result.m_Names.Add(local.Key, (string)local.Value["displayName"]);
                    result.m_Platforms = ReadAxis<PlatformType>(document["scope"]["platforms"], "平台");
                    result.m_Channels = ReadAxis<ChannelType>(document["scope"]["channels"], "渠道");
                    var manifests = document["environments"];
                    var declared = new Dictionary<string, int>(StringComparer.Ordinal);
                    foreach (DevelopMode mode in new[] { DevelopMode.Debug, DevelopMode.Release })
                    {
                        var data = (JObject)manifests[mode.ToString()];
                        var list = (JArray)data["modules"];
                        var seen = new HashSet<string>(StringComparer.Ordinal);
                        Require((int)data["moduleCount"] == list.Count, mode.ToString(), "模块数与清单不一致");
                        foreach (JObject module in list)
                        {
                            string mid = (string)module["id"];
                            Require(Regex.IsMatch(mid, @"^[a-z][a-z0-9_-]{0,63}\z") && seen.Add(mid), mode.ToString(), "模块标识无效或重复");
                            int revision = (int)module["contractRevision"];
                            Require(revision > 0, mid, "模块修订无效");
                            if (mode == DevelopMode.Debug)
                            {
                                declared.Add(mid, revision);
                                // 未安装的模块展示稳定 ID，日志和差异标签使用本地已验证的名字。
                                if (!result.m_Names.ContainsKey(mid)) result.m_Names.Add(mid, mid);
                            }
                            else Require(declared.TryGetValue(mid, out int prior) && prior == revision, mid, "双服的模块或修订不一致");
                        }
                        Require(seen.Count == declared.Count, mode.ToString(), "双服的模块清单不一致");
                        result.ReadEnvironment(data, mode);
                    }
                    result.Ids = ((JArray)manifests["Debug"]["modules"]).Select(m => (string)m["id"]).ToArray();
                    // 同名业务模块仍分别拥有独立的差异列表。
                    foreach (var group in result.m_Names.Keys.GroupBy(id => result.m_Names[id]).Where(g => g.Count() > 1).ToArray())
                        foreach (var id in group) result.m_Names[id] += " (" + id + ")";
                    result.CheckGlobalFields();
                    return result;
                }

                /// <summary>
                /// 仅接受项目明确列出的本地平台或渠道枚举名，通用行只能覆盖这些真实坐标。
                /// </summary>
                private static HashSet<string> ReadAxis<T>(JToken array, string caption) where T : Enum
                {
                    var known = new HashSet<string>(Enum.GetNames(typeof(T)), StringComparer.Ordinal);
                    var values = new HashSet<string>(StringComparer.Ordinal);
                    foreach (string token in array.Values<string>())
                        Require(known.Contains(token) && values.Add(token), "项目" + caption, "含本地无法识别或重复的范围");
                    Require(values.Count > 0, "项目" + caption, "范围不能为空");
                    return values;
                }

                /// <summary>
                /// 全局模块两服共用的同一配置项必须一致，防止额外拆分维度改变本地契约。
                /// </summary>
                private void CheckGlobalFields()
                {
                    foreach (string id in Ids)
                    {
                        if (!m_Catalog.Modules.TryGetValue(id, out var rule) || (bool?)rule["global"] != true) continue;
                        var all = SourceRows(id, DevelopMode.Debug).Concat(SourceRows(id, DevelopMode.Release));
                        foreach (var group in all.GroupBy(r => (r.Key, Platform: IsAny(r.Platform) ? "*" : r.Platform)))
                            Require(group.All(r => r.Value == group.First().Value), Label(id) + " / " + group.Key.Key, "双服共用字段出现不同值");
                    }
                }

                /// <summary>
                /// 按环境核对确认数、状态及每行来源身份。未接入或待确认模块已由 Schema 保证没有物料行。
                /// </summary>
                private void ReadEnvironment(JObject environment, DevelopMode mode)
                {
                    var modules = (JArray)environment["modules"];
                    int confirmed = modules.Count(module => (bool)module["confirmed"]);
                    string status = (string)environment["status"];
                    Require(confirmed == (int)environment["confirmedCount"] && (status == "complete") == (confirmed == modules.Count)
                        && (confirmed == 0 || status != "empty" && status != "unavailable"), mode.ToString(), "确认进度与模块清单不一致");
                    foreach (JObject module in modules)
                    {
                        string mid = (string)module["id"];
                        JObject rule = ValidateDeclaredModule(mid, module, mode);
                        var rows = new List<MaterialRecord>();
                        var seen = new HashSet<(string, string, string)>();
                        foreach (JObject row in (JArray)module["rows"])
                        {
                            string location = $"{mode} / {Label(mid)} 第 {rows.Count + 1} 行";
                            JObject field = ValidateDeclaredRow(mid, mode, rule, row, location);
                            string product = mid == "pay" ? ValidateProduct(row, rule["paymentPlatforms"], location) : null;
                            var record = new MaterialRecord(row, product, field);
                            var identity = (record.Key, IsAny(record.Platform) ? "*" : record.Platform, IsAny(record.Channel) ? "*" : record.Channel);
                            Require(seen.Add(identity), location, "同一范围重复填写了该项");
                            rows.Add(record);
                        }
                        if (rule != null)
                        {
                            foreach (var f in rule["fields"].Where(t => (bool?)t["required"] == true &&
                                (t["platform"] == null || m_Platforms.Contains((string)t["platform"]))))
                                Require(rows.Any(r => r.Key == (string)f["key"]), mid + " / " + (string)f["key"], "缺少本地规则要求的必填字段");
                            if ((string)rule["kind"] == "ads")
                                Require(rows.Any(r => MaterialImportFields.PlacementKey.IsMatch(r.Key)) && (mid != "admob" || rows.Any(r => r.Key == "AppIdAndroid" || r.Key == "AppIdIOS")),
                                    mid, "缺少广告位或 AdMob 应用标识");
                        }
                        m_Parts.Add((mid, mode), ((string)module["decision"], rows.AsReadOnly()));
                    }
                }

                /// <summary>
                /// 只有已确认接入的模块需要可执行的本地合同，其余状态须为空行清单。
                /// </summary>
                private JObject ValidateDeclaredModule(string id, JObject module, DevelopMode mode)
                {
                    string decision = (string)module["decision"], location = mode + " / " + id;
                    bool selected = decision == "included", skipped = decision == "skipped", enabled = (bool)module["enabled"];
                    Require((selected || skipped || decision == "pending" || decision == "blocked") &&
                        (bool)module["confirmed"] == (selected || skipped) && (!selected || enabled) && (!skipped || !enabled) &&
                        (id != "app" || enabled) && (module["rows"].HasValues == selected), location, "确认状态、接入决定或行数不一致");
                    if (!selected) return null;
                    Require(m_Catalog.Modules.TryGetValue(id, out var rule), location, "未安装声明此物料的包，请先核对项目依赖");
                    int incoming = (int)module["contractRevision"], installed = (int)rule["contractRevision"];
                    if (incoming != installed)
                    {
                        var known = new HashSet<string>(rule["fields"].Select(f => (string)f["key"]), StringComparer.Ordinal);
                        var missing = module["rows"].Select(r => r["key"]).Where(k => k?.Type == JTokenType.String).Values<string>()
                            .Where(k => Regex.IsMatch(k, @"^[A-Za-z][A-Za-z0-9_.-]{0,95}\z") && !known.Contains(k)).Distinct().Take(5).ToArray();
                        string detail = missing.Length > 0 ? "，未识别字段 " + string.Join("、", missing) : string.Empty;
                        throw new InvalidDataException($"{location} 的交付修订为 {incoming}，本地包修订为 {installed}{detail}。请更新对应包后重新比较。");
                    }
                    return rule;
                }

                /// <summary>
                /// 按项目范围和本地声明查找字段，校验输入文法，并只向写入器传递安装包内的绑定信息。
                /// </summary>
                private JObject ValidateDeclaredRow(string mid, DevelopMode mode, JObject rule, JObject row, string location)
                {
                    bool product = mid == "pay";
                    bool shape = product ? SchemaIssue(row, rule["productSchema"], location) == null :
                        row.Count == 6 && new[] { "key", "desc", "platform", "channel", "mode", "value" }.All(k => row[k]?.Type == JTokenType.String);
                    Require(shape, location, "配置行结构、枚举或类型无效");
                    string platform = (string)row["platform"], channel = (string)row["channel"];
                    Require((IsAny(platform) || m_Platforms.Contains(platform) && Includes(rule["platforms"], platform))
                        && (IsAny(channel) || m_Channels.Contains(channel)), location, "来源超出项目或模块的范围");
                    if (product) return null;
                    string key = (string)row["key"], value = (string)row["value"], sourceMode = (string)row["mode"];
                    Require(IsAny(sourceMode) || sourceMode == mode.ToString(), location, "行的开发模式与所在环境不同");
                    Require(!string.IsNullOrWhiteSpace(value) && value != "【已脱敏】", location, "配置值为空或已脱敏");
                    if ((bool?)rule["global"] == true)
                        Require((mid == "fire" || IsAny(platform)) && IsAny(channel) && IsAny(sourceMode), location, "该模块共用同一份配置");
                    if (mid == "app" || mid == "tga")
                        Require(IsAny(platform) && IsAny(channel) && sourceMode == mode.ToString(), location, "该模块按环境填写");
                    Match group = MaterialImportFields.PlacementKey.Match(key);
                    if ((string)rule["kind"] == "ads" && group.Success)
                    {
                        Require(Includes(rule["placements"], group.Groups[1].Value) && IsAny(channel) &&
                            (platform == "Android" || platform == "iOS") && int.Parse(group.Groups[2].Value, CultureInfo.InvariantCulture) < 1024,
                            location, "广告类型、平台、渠道或组序号无效");
                        Require(Regex.IsMatch(value, @"^[a-zA-Z0-9._~/\-]+(?:[,|][a-zA-Z0-9._~/\-]+)*\z") &&
                            (group.Groups[1].Value != "BannerPlacementIds" || value.IndexOfAny(new[] { ',', '|' }) < 0),
                            location, "广告位内容或分隔符无效");
                        return null;
                    }
                    Require(Regex.IsMatch(key, @"^[A-Za-z][A-Za-z0-9_.-]{0,95}\z"), location, "字段键格式无效");
                    var field = rule["fields"].OfType<JObject>().SingleOrDefault(f => (string)f["key"] == key);
                    Require(field != null, location + " / " + key, "当前安装包缺少此字段规则，请先核对包版本");
                    Require(field["platform"] == null || (string)field["platform"] == platform, location, "字段的专属平台不匹配");
                    bool valid = ((string)field["format"] ?? "text") switch
                    {
                        "text" => true,
                        "firebaseAndroid" or "firebaseIos" => FirebaseBundles(key, value).Count > 0,
                        "digits" => Regex.IsMatch(value, @"^[0-9]+\z"),
                        "int32" => int.TryParse(value, NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture, out _),
                        "aes16" => Encoding.UTF8.GetByteCount(value) == 16,
                        "googleClientId" => Regex.IsMatch(value, @"^[A-Za-z0-9_-]+\.apps\.googleusercontent\.com\z"),
                        "admobAppId" => Regex.IsMatch(value, @"^ca-app-pub-[0-9]{16}~[0-9]{10}\z"),
                        "json" => ReadJson(value, location) is JObject or JArray,
                        _ => false,
                    };
                    Require(valid, location + " / " + key, "格式与本地规则不符");
                    if ((bool?)field["sensitive"] == true && !new[] {"json", "firebaseAndroid", "firebaseIos"}.Contains((string)field["format"]))
                        Require(value.Trim() == value && !Regex.IsMatch(value, @"^(YOUR_|https?://)", RegexOptions.IgnoreCase), location, "凭据含有占位符、网址或首尾空白");
                    return field;
                }

                /// <summary>
                /// 读取向导的确认决定；pending、blocked、skipped 均保留其原有含义。
                /// </summary>
                internal string Decision(string mid, DevelopMode mode) => m_Parts[(mid, mode)].decision;

                /// <summary>
                /// 返回该环境全部已纳入交付的原始行，供调用方核实每一行是否具有适用的目标坐标。
                /// </summary>
                internal IReadOnlyList<MaterialRecord> SourceRows(string mid, DevelopMode mode) => m_Parts[(mid, mode)].rows;

                /// <summary>
                /// 为当前坐标选取每个键最具体的来源；移动端 MAX 的每个实例同时保存两端的应用 ID。
                /// </summary>
                internal IReadOnlyList<MaterialRecord> Rows(string mid, PlatformType platform, ChannelType channel, DevelopMode mode)
                    => Rows(mid, platform, channel, mode, false);

                /// <summary>
                /// 额外平台只有已存在 MAX 渠道实例时，调用方才传入镜像许可；其它字段始终按原平台匹配。
                /// </summary>
                internal IReadOnlyList<MaterialRecord> Rows(string mid, PlatformType platform, ChannelType channel, DevelopMode mode, bool mirrorMaxAppIds)
                {
                    var matching = new List<MaterialRecord>();
                    if (!ContainsCoordinate(platform, channel)) return matching;
                    foreach (var row in SourceRows(mid, mode))
                    {
                        PlatformType source = platform;
                        if (mid == "max" && (mirrorMaxAppIds || platform == PlatformType.Android || platform == PlatformType.iOS))
                        {
                            if (row.Key == "AdMobAppIdAndroid") source = PlatformType.Android;
                            if (row.Key == "AdMobAppIdIOS") source = PlatformType.iOS;
                        }
                        if (MatchesScope(mid, row, source, channel)) matching.Add(row);
                    }

                    var selected = new List<MaterialRecord>();
                    foreach (var group in matching.GroupBy(row => row.Key, StringComparer.Ordinal))
                    {
                        // 比较最终最高优先级，后出现的具体范围也能覆盖前面两个相交的通用范围。
                        int priority = group.Max(Specificity);
                        var top = group.Where(row => Specificity(row) == priority).ToArray();
                        Require(top.All(row => SamePayload(row, top[0])), $"{mode} / {Label(mid)} / {platform} / {channel}",
                            "同等具体的来源范围命中了不同值");
                        selected.Add(top[0]);
                    }
                    return selected;
                }

                /// <summary>
                /// 通用值与镜像都只能写入项目交付所声明的平台和渠道。
                /// </summary>
                internal bool ContainsCoordinate(PlatformType platform, ChannelType channel) =>
                    m_Platforms.Contains(platform.ToString()) && m_Channels.Contains(channel.ToString());

                /// <summary>
                /// 取交付范围与本地规则的交集，支付再按结算方式和商店筛选。
                /// </summary>
                internal bool MatchesScope(string mid, MaterialRecord row, PlatformType platform, ChannelType channel)
                {
                    string p = platform.ToString(), c = channel.ToString();
                    var rule = m_Catalog.Modules[mid];
                    if (!ContainsCoordinate(platform, channel) || !Includes(rule["platforms"], p) ||
                        (!IsAny(row.Platform) && row.Platform != p) || (!IsAny(row.Channel) && row.Channel != c)) return false;
                    return mid != "pay" || Includes(rule["paymentPlatforms"][ProductRoute(row.Product)], p) && StoreMatchesPlatform(c, p);
                }

                /// <summary>
                /// 向导允许的两种通用范围记号在匹配和去重时等价。
                /// </summary>
                private static bool IsAny(string scope) => scope == "all" || scope == "共用";

                /// <summary>
                /// 具体指定平台、渠道各提高一级优先级；环境已在取行前确定。
                /// </summary>
                private static int Specificity(MaterialRecord row) => (IsAny(row.Platform) ? 0 : 1) + (IsAny(row.Channel) ? 0 : 1);

                /// <summary>
                /// 同级重叠来源只合并相同载荷。支付主键已规范化，范围与购买方式只决定投放位置。
                /// </summary>
                private static bool SamePayload(MaterialRecord left, MaterialRecord right)
                {
                    if (left.Product == null) return left.Value == right.Value;
                    return left.Product.Properties().All(p => p.Name == "platform" || p.Name == "channel" || p.Name == "tableId" || p.Name == "store"
                        || JToken.DeepEquals(p.Value, right.Product[p.Name]));
                }

                /// <summary>
                /// 从支付方式、渠道与已提供的商品编号推导该商品可投放的平台。
                /// </summary>
                private static string ProductRoute(JObject row)
                {
                    string store = (string)row["store"], channel = (string)row["channel"];
                    if (store != "auto") return store;
                    if (channel == "WeChat" || channel == "TikTok" || channel == "Alipay") return "channel";
                    bool third = !string.IsNullOrEmpty((string)row["thirdProductId"]);
                    if (third && !string.IsNullOrEmpty((string)row["productId"])) return "both";
                    if (channel == "Google" || channel == "Apple") return "mobile";
                    return third ? "thirdpay" : "mobile";
                }

                /// <summary>
                /// 官方 Google 与 Apple 商店分别只适用于 Android 与 iOS；其它渠道按支付方式选平台。
                /// </summary>
                private static bool StoreMatchesPlatform(string channel, string platform) =>
                    (channel != "Google" || platform == "Android") && (channel != "Apple" || platform == "iOS");

                /// <summary>
                /// 检查商品边界和对应购买方式的必要字段，返回 uint 主键的十进制表示；价格继续保留来源精度。
                /// </summary>
                private static string ValidateProduct(JObject row, JToken routes, string location)
                {
                    string route = ProductRoute(row), platform = (string)row["platform"], channel = (string)row["channel"];
                    string product = (string)row["productId"], third = (string)row["thirdProductId"], group = (string)row["subscriptionGroup"];
                    Require(uint.TryParse((string)row["tableId"], NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture, out uint key) && key > 0,
                        location, "商品表 ID 超出有效范围");
                    string price = (string)row["price"];
                    Require(price.Any(c => c >= '1' && c <= '9') && double.TryParse(price, NumberStyles.AllowDecimalPoint, CultureInfo.InvariantCulture,
                        out double amount) && !double.IsInfinity(amount), location, "价格必须为大于零的十进制金额");
                    Require(group.Length == 0 || Regex.IsMatch(group, @"^\+?[0-9]+\z") && int.TryParse(group, NumberStyles.AllowLeadingSign,
                        CultureInfo.InvariantCulture, out int groupId) && (groupId == 0 || (string)row["type"] == "Subscription"), location, "订阅组与商品类型不匹配");
                    Require(IsAny(platform) || Includes(routes[route], platform) && StoreMatchesPlatform(channel, platform),
                        location, "支付方式、商店与平台不匹配");
                    Require((route != "both" && route != "mobile" || product.Length > 0) && (route != "both" && route != "thirdpay" || third.Length > 0)
                        && (route != "channel" || product.Length + third.Length > 0), location, "缺少该支付方式要求的商品 ID");
                    Require(!product.Any(char.IsWhiteSpace) && !third.Any(char.IsWhiteSpace), location, "商品 ID 含有空白");
                    if (product.Length > 0 && (channel == "Google" || platform == "Android" && route != "channel"))
                        Require(Regex.IsMatch(product, @"^[a-z0-9][a-z0-9._]*\z"), location, "Google 商品 ID 格式无效");
                    if (product.Length > 0 && (channel == "Apple" || platform == "iOS" && route != "channel"))
                        Require(Regex.IsMatch(product, @"^[A-Za-z0-9._-]+\z"), location, "Apple 商品 ID 格式无效");
                    return key.ToString(CultureInfo.InvariantCulture);
                }

                /// <summary>
                /// 验证实验默认配置是 JSON 容器，解析时容许开头的 BOM，实际写入继续使用交付原文。
                /// </summary>
                internal static void ValidateExperiment(string content)
                {
                    JToken data = ReadJson(content, "DataMaster 默认配置文件");
                    Require(data is JObject || data is JArray, "DataMaster 默认配置文件", "需要完整的 JSON 对象或数组");
                }

                /// <summary>
                /// 读取 Firebase 源文件中注册的平台应用标识，用于校验交付和定位已有原件；不访问工程设置或外部实体。
                /// </summary>
                internal static HashSet<string> FirebaseBundles(string key, string content)
                {
                    var bundles = new HashSet<string>(StringComparer.Ordinal);
                    if (key == "google-services.json")
                    {
                        const string location = "Firebase Android 配置文件";
                        var json = ReadJson(content, location) as JObject;
                        var project = json?["project_info"] as JObject;
                        var clients = json?["client"] as JArray;
                        Require(project?["project_id"]?.Type == JTokenType.String && !string.IsNullOrWhiteSpace((string)project["project_id"])
                            && clients != null, location, "缺少项目或客户端信息");
                        foreach (var client in clients.OfType<JObject>())
                        {
                            var android = (client["client_info"] as JObject)?["android_client_info"] as JObject;
                            if (android?["package_name"]?.Type == JTokenType.String && !string.IsNullOrWhiteSpace((string)android["package_name"]))
                                bundles.Add((string)android["package_name"]);
                        }
                        Require(bundles.Count > 0, location, "缺少 Android 应用标识");
                        return bundles;
                    }
                    const string plist = "Firebase iOS 配置文件";
                    Require(key == "GoogleService-Info.plist", "Firebase", "不支持此附件名称");
                    Require(!string.IsNullOrWhiteSpace(content), plist, "缺少文件原文");
                    try
                    {
                        // Apple 原厂文件带标准 DOCTYPE。忽略 DTD 且关闭解析器，既能读取原件，也不会访问外部文件。
                        using var input = new StringReader(content.TrimStart('\uFEFF'));
                        using var reader = XmlReader.Create(input, new XmlReaderSettings { DtdProcessing = DtdProcessing.Ignore, XmlResolver = null });
                        var root = XDocument.Load(reader).Root;
                        var fields = root?.Name == "plist" ? root.Element("dict")?.Elements().ToArray() : null;
                        Require(fields != null && fields.Length % 2 == 0, plist, "缺少有效的 plist 字典");
                        var values = new Dictionary<string, string>(StringComparer.Ordinal);
                        for (int i = 0; i < fields.Length; i += 2)
                        {
                            Require(fields[i].Name == "key", plist, "plist 字典格式无效");
                            string name = fields[i].Value;
                            if (name != "BUNDLE_ID" && name != "GOOGLE_APP_ID" && name != "PROJECT_ID") continue;
                            Require(fields[i + 1].Name == "string" && !string.IsNullOrWhiteSpace(fields[i + 1].Value)
                                && !values.ContainsKey(name), plist, "项目或应用标识重复或无效");
                            values.Add(name, fields[i + 1].Value);
                        }
                        Require(values.Count == 3, plist, "缺少项目或应用标识");
                        bundles.Add(values["BUNDLE_ID"]);
                    }
                    catch (XmlException) { throw new InvalidDataException("Firebase iOS 配置文件的 plist 格式无效。"); }
                    return bundles;
                }

                /// <summary>
                /// 复用编辑器的标准 JSON 文法，拒绝重复键、注释和尾随内容；隐藏第三方异常中的原始文本。
                /// </summary>
                private static JToken ReadJson(string json, string location)
                {
                    try { return SerializedPropertyValues.ParseDocument(json?.TrimStart('\uFEFF')); }
                    catch (Exception e) when (e is JsonException || e is InvalidOperationException || e is FormatException || e is OverflowException)
                    {
                        throw new InvalidDataException(location + " 的 JSON 语法无效、含重复字段或嵌套过深。");
                    }
                }

                /// <summary>
                /// 校验随包交付结构与支付商品行，只在错误中返回本地规则声明的字段和行号。
                /// </summary>
                private static string SchemaIssue(JToken value, JToken rule, string path)
                {
                    if (rule["const"] != null && !JToken.DeepEquals(rule["const"], value)) return path;
                    if (rule["enum"] is JArray options && !options.Any(option => JToken.DeepEquals(option, value))) return path;
                    switch ((string)rule["type"])
                    {
                        case "object" when value is not JObject:
                        case "array" when value is not JArray:
                        case "boolean" when value.Type != JTokenType.Boolean:
                        case "string" when value.Type != JTokenType.String:
                        case "integer" when value.Type != JTokenType.Integer:
                            return path;
                    }
                    if (value.Type == JTokenType.String)
                    {
                        string s = (string)value;
                        // JSON Schema 按 Unicode 码点计长；每个合法代理对在 C# 字符串中占两位。
                        if (rule["minLength"] != null || rule["maxLength"] != null)
                        {
                            int length = s.Length - s.Count(char.IsLowSurrogate);
                            if (length < (int?)rule["minLength"] || length > (int?)rule["maxLength"]) return path;
                        }
                        string pattern = (string)rule["pattern"];
                        if (pattern != null && !Regex.IsMatch(s, pattern.TrimEnd('$') + @"\z", RegexOptions.CultureInvariant)) return path;
                    }
                    if (value.Type == JTokenType.Integer && (rule["minimum"] != null || rule["maximum"] != null))
                    {
                        if (!int.TryParse(value.ToString(), NumberStyles.Integer, CultureInfo.InvariantCulture, out int n)
                            || n < (int?)rule["minimum"] || n > (int?)rule["maximum"]) return path;
                    }
                    if (value is JObject obj)
                    {
                        if (rule["required"] is JArray required)
                            foreach (string name in required.Values<string>())
                                if (!obj.ContainsKey(name)) return path + "." + name;
                        if (rule["properties"] is JObject properties)
                        {
                            if ((bool?)rule["additionalProperties"] == false && obj.Properties().Any(p => !properties.ContainsKey(p.Name))) return path;
                            foreach (JProperty property in properties.Properties())
                                if (obj.TryGetValue(property.Name, out JToken data))
                                {
                                    string issue = SchemaIssue(data, property.Value, path + "." + property.Name);
                                    if (issue != null) return issue;
                                }
                        }
                    }
                    if (value is JArray list)
                    {
                        if (list.Count < (int?)rule["minItems"] || list.Count > (int?)rule["maxItems"]) return path;
                        if (rule["items"] != null)
                            for (int i = 0; i < list.Count; i++)
                            {
                                string issue = SchemaIssue(list[i], rule["items"], $"{path}[{i + 1}]");
                                if (issue != null) return issue;
                            }
                        if ((bool?)rule["uniqueItems"] == true && list.Distinct(JToken.EqualityComparer).Count() != list.Count) return path;
                    }
                    return null;
                }

                /// <summary>
                /// 读取随包规则内的字符串选项，缺失的可选声明表示无匹配。
                /// </summary>
                private static bool Includes(JToken options, string value) => options is JArray array && array.Any(item => (string)item == value);

                /// <summary>
                /// 以受信任的模块、行号及固定原因说明问题，避免原文、凭据和商品详情进入日志。
                /// </summary>
                private static void Require(bool condition, string location, string reason)
                {
                    if (!condition) throw new InvalidDataException(location + "：" + reason + "。");
                }
            }
        }
    }
}
