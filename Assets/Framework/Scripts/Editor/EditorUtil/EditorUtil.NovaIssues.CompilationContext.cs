/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  EditorUtil.NovaIssues.CompilationContext.cs
 * author:    taoye
 * created:   2026/12/09
 * descrip:   从同轮编译回调采集脱敏的首错、实际锁包和程序集引用。
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Security;
using System.Text;
using System.Text.RegularExpressions;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;
using UnityEditor.Compilation;
using UnityEngine;
using PackageInfo = UnityEditor.PackageManager.PackageInfo;

namespace NovaFramework.Editor
{
    public static partial class EditorUtil
    {
        internal static partial class NovaIssues
        {
            private const int c_MaxContextBytes = 48 * 1024;
            private const int c_MaxCompilerError = 4096;
            private const int c_MaxContextPackages = 24;
            private const int c_MaxContextDependencies = 32;
            private const int c_MaxCompilerReferences = 96;
            private const string c_OmittedCompilerError = "[message omitted: unrecognized compiler diagnostic]";
            private const string c_Symbol = @"[A-Za-z_][A-Za-z0-9_\.]{0,127}";
            private const string c_TypeSpec = @"[A-Za-z_][A-Za-z0-9_.<>,?\[\] ]{0,250}";
            private const string c_UsingHint = @"(?: \(are you missing a using directive or an assembly reference\?\))?";
            private static readonly Regex s_ContextName = new(@"\A[A-Za-z_][A-Za-z0-9_.+\-]{0,127}\z");
            private static readonly Regex s_ContextPackage = new(@"\A[a-z0-9][a-z0-9_-]*(?:\.[a-z0-9][a-z0-9_-]*)+\z");
            private const string c_VersionSuffix = @"(?:-[0-9A-Za-z]+(?:[.\-][0-9A-Za-z]+)*)?" +
                @"(?:\+[0-9A-Za-z]+(?:[.\-][0-9A-Za-z]+)*)?";
            private static readonly Regex s_ContextVersion = new(@"\A[0-9]+(?:\.[0-9]+){0,3}" + c_VersionSuffix + @"\z");
            private const string c_RangeVersion = @"(?:[0-9]+(?:\.(?:[0-9]+|[xX*])){0,3}" + c_VersionSuffix + @"|[xX*])";
            private const string c_Comparison = @"(?:<=|>=|[<>=~^])?" + c_RangeVersion;
            private const string c_ComparisonSet = c_Comparison + @"(?: +" + c_Comparison + @")*";
            private const string c_Range = "(?:" + c_ComparisonSet + "|" + c_RangeVersion + @" +\- +" + c_RangeVersion + ")";
            private static readonly Regex s_ContextConstraint = new(@"\A" + c_Range + @"(?: *\|\| *" + c_Range + @")*\z");
            private static readonly Regex s_ContextHash = new(@"\A[0-9a-fA-F]{7,128}\z");
            private static readonly Regex s_ContextCode = new(@"(?:\A|\berror\s+)(?<code>[A-Z]{2,8}[0-9]{3,6}):\s*");
            private static readonly Regex s_DiagnosticPosition = new(
                @"\((?<line>[0-9]{1,9}),(?<col>[0-9]{1,9})(?:,[0-9]+,[0-9]+)?\)\s*:\s*(?:fatal )?\z");
            private static readonly Regex s_DiagnosticBreak = new(
                @"\n[ \t]*(?:[^\n]*?\([0-9]+,[0-9]+(?:,[0-9]+,[0-9]+)?\):\s*(?:fatal )?(?:error|warning) " +
                @"|(?:fatal )?(?:error|warning) [A-Z]{2,8}[0-9]+:|at |---|Stack trace:)");
            private static readonly Regex s_FirstAssembly = new(@"\A\[assembly: (?<name>[^\r\n\]]{1,128})\]\r?\n");
            // 和接收端协议共用凭据边界。长十六进制串只允许出现在单独校验的 lock.hash。
            private static readonly Regex s_ContextSensitive = new(
                @"\b(?:glpat[-_]|gh[pousr]_|github_pat_|sk[-_](?:proj[-_]|live_|test_)?|rk_live_|xox[baprs][-_])[A-Za-z0-9_-]{8,}" +
                @"|\b(?:AKIA|ASIA)[0-9A-Z]{16}\b|\bAIza[0-9A-Za-z_-]{25}|\beyJ[A-Za-z0-9_-]{10}|[A-Fa-f0-9]{32}" +
                @"|\b(?:token|authorization|passwd|private[_-]?key)\s*[:=]\s*\S+" +
                @"|\b[A-Za-z0-9_.+\-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b", RegexOptions.IgnoreCase);
            private const string c_AssemblyIdentity = @"[A-Za-z_][A-Za-z0-9_.+\-]{0,127}" +
                @"(?:, Version=[0-9]+(?:\.[0-9]+){1,3}, Culture=(?:neutral|[a-zA-Z-]+), PublicKeyToken=(?:null|[a-fA-F0-9]{16}))?";
            private const string c_Signature = c_Symbol + @"\([A-Za-z0-9_.<>,?\[\] ]{0,3000}\)";
            private static readonly Regex s_MetadataOperand = new(@"'(?<path>[^'\r\n]+\.(?:dll|exe|winmd))'",
                RegexOptions.IgnoreCase);

            // 采用 Roslyn 的标准原文。编译器生成的程序集身份可以包含版本，分析器和自定义消息不使用该规则。
            private static readonly Dictionary<string, Regex> s_CompilerTemplates = new(StringComparer.Ordinal)
            {
                ["CS0006"] = DiagnosticTemplate(@"Metadata file '[A-Za-z_][A-Za-z0-9_.+\-]{0,127}' could not be found"),
                ["CS0012"] = DiagnosticTemplate($@"The type '{c_TypeSpec}' is defined in an assembly that is not referenced\. " +
                    $@"You must add a reference to assembly '{c_AssemblyIdentity}'\."),
                ["CS0103"] = DiagnosticTemplate($@"The name '{c_Symbol}' does not exist in the current context"),
                ["CS0104"] = DiagnosticTemplate($@"'{c_Symbol}' is an ambiguous reference between '{c_Symbol}' and '{c_Symbol}'"),
                ["CS0117"] = DiagnosticTemplate($@"'{c_TypeSpec}' does not contain a definition for '{c_Symbol}'"),
                ["CS0121"] = DiagnosticTemplate($@"The call is ambiguous between the following methods or properties: " +
                    $@"'{c_Signature}' and '{c_Signature}'"),
                ["CS0122"] = DiagnosticTemplate($@"'{c_Symbol}' is inaccessible due to its protection level"),
                ["CS0234"] = DiagnosticTemplate($@"The type or namespace name '{c_Symbol}' does not exist in the namespace " +
                    $@"'{c_Symbol}'(?: \(are you missing an assembly reference\?\))?"),
                ["CS0246"] = DiagnosticTemplate($@"The type or namespace name '{c_Symbol}' could not be found{c_UsingHint}"),
                ["CS0433"] = DiagnosticTemplate(
                    $@"The type '{c_TypeSpec}' exists in both '{c_AssemblyIdentity}' and '{c_AssemblyIdentity}'"),
                ["CS0535"] = DiagnosticTemplate($@"'{c_TypeSpec}' does not implement interface member '(?:{c_Symbol}|{c_Signature})'"),
                ["CS1002"] = DiagnosticTemplate(@"; expected"),
                ["CS1061"] = DiagnosticTemplate($@"'{c_TypeSpec}' does not contain a definition for '{c_Symbol}'" +
                    $@"(?: and no accessible extension method '{c_Symbol}' accepting a first argument of type " +
                    $@"'{c_TypeSpec}' could be found{c_UsingHint})?"),
                ["CS1501"] = DiagnosticTemplate($@"No overload for method '{c_Symbol}' takes [0-9]+ arguments?"),
                ["CS1503"] = DiagnosticTemplate($@"Argument [0-9]+: cannot convert from '{c_TypeSpec}' to '{c_TypeSpec}'"),
                ["CS1513"] = DiagnosticTemplate(@"\} expected"),
                ["CS1704"] = DiagnosticTemplate($@"An assembly with the same simple name '{c_AssemblyIdentity}' has already " +
                    $@"been imported\. Try removing one of the references \(e\.g\. '{c_AssemblyIdentity}'\) " +
                    @"or sign them to enable side-by-side\."),
                ["CS1705"] = DiagnosticTemplate($@"Assembly '{c_AssemblyIdentity}' with identity '{c_AssemblyIdentity}' uses " +
                    $@"'{c_AssemblyIdentity}' which has a higher version than referenced assembly '{c_AssemblyIdentity}' " +
                    $@"with identity '{c_AssemblyIdentity}'"),
                ["CS7036"] = DiagnosticTemplate($@"There is no argument given that corresponds to the required (?:formal )?parameter " +
                    $@"'{c_Symbol}' of '{c_Signature}'")
            };

            // 共用标准诊断句型，省去逐个登记错误码。引号内只接受程序标识符和类型。
            private static readonly Regex s_CompilerStockPhrase = DiagnosticTemplate(
                $@"(?:Cannot implicitly convert type '{c_TypeSpec}' to '{c_TypeSpec}'(?:\. An explicit conversion exists " +
                @"\(are you missing a cast\?\))?|The (?:type|namespace|variable|member|parameter) " +
                $@"'{c_Symbol}' (?:is already defined|is declared but never used|is assigned but its value is never used)|" +
                $@"'{c_Symbol}' is (?:a type|a variable|a namespace|a method), which is not valid in the given context|" +
                @"(?:Identifier|Type|Expression|Syntax error, ','|;|\}|\)|\]) expected)");

            /// <summary>要求整条诊断匹配已知语法，防止在安全的编译器前缀后附加源码或凭据。</summary>
            private static Regex DiagnosticTemplate(string pattern) => new(@"\A(?:" + pattern + @")\z");

            /// <summary>为同轮编译的首个错误和当前失败程序集采集上下文，只在当前工程的实时回调读取 Unity 编译图。</summary>
            /// <param name="project">本次编译的工程根目录，路径只在本机用于查找锁文件。</param>
            /// <param name="assemblyPath">当前失败程序集在该轮编译中的输出路径。</param>
            /// <param name="firstError">已从本轮编译回调选出的首条错误。</param>
            /// <param name="origin">实时回调的来源标识 callback。</param>
            /// <param name="assemblyGraph">本轮共用的延迟查询。独立采样时使用当前 Editor 的编译图。</param>
            /// <param name="packages">本轮共用的包快照。独立采样时按所给工程读取。</param>
            /// <returns>脱敏的诊断和现场状态，错误类型或来源不符时返回空。</returns>
            internal static JObject CaptureCompilerContext(string project, string assemblyPath, CompilerMessage firstError, string origin,
                Lazy<Assembly[]> assemblyGraph = null, CompilerPackageSnapshot packages = null)
            {
                if (origin != c_Callback || firstError.type != CompilerMessageType.Error)
                    return null;

                JObject result = CompilerContextError(firstError.message, firstError.file, firstError.line, firstError.column, origin);
                string owner = null;
                packages ??= new CompilerPackageSnapshot(project);
                if (packages.IsActiveProject && !string.IsNullOrEmpty(assemblyPath))
                {
                    try
                    {
                        assemblyGraph ??= new Lazy<Assembly[]>(CompilationPipeline.GetAssemblies);
                        result["assembly"] = ReadCompilationReferences(project, assemblyPath, assemblyGraph, out owner);
                    }
                    catch (Exception exception) when (
                        exception is InvalidOperationException or ArgumentException or IOException or UnityException)
                    {
                        // 脚本重载过程中可能拿不到当轮编译图，此时保留 unavailable。
                    }
                }
                result["lock"] = packages.CopyLockFor(owner, PackageInCompilerPath(firstError.file));
                var rows = (JArray)result["lock"]["packages"];
                while (Encoding.UTF8.GetByteCount(result.ToString(Formatting.None)) > c_MaxContextBytes && rows.Count > 0)
                {
                    rows.Last.Remove();
                    result["lock"]["status"] = "partial";
                }
                return result;
            }

            /// <summary>同轮错误按需共用 UPM 注册列表及锁文件，以出错程序集所属包和首错包筛选证据。</summary>
            internal sealed class CompilerPackageSnapshot
            {
                private readonly Lazy<JObject> _lockEntries;
                private readonly Dictionary<(string Owner, string FirstPackage), JObject> _locks = new();
                private readonly Lazy<PackageInfo[]> _registered = new(ReadRegisteredPackages);
                private Dictionary<string, DiagnosticPackage> _diagnosticPackages;

                internal string Project { get; }
                internal bool IsActiveProject { get; }

                /// <summary>只用 Nova 包做问题归属，其他已注册包仍可用于核对依赖版本。</summary>
                internal IReadOnlyDictionary<string, DiagnosticPackage> DiagnosticPackages =>
                    _diagnosticPackages ??= GetDiagnosticPackages(_registered.Value);

                internal CompilerPackageSnapshot(string project)
                {
                    Project = project;
                    IsActiveProject = !string.IsNullOrEmpty(project) && string.Equals(
                        NormalizePath(project), NormalizePath(Path.GetDirectoryName(Application.dataPath)), s_PathComparison);
                    _lockEntries = new Lazy<JObject>(() => ReadCompilerLockEntries(project));
                }

                /// <summary>锁版本核对和错误归属使用同一次 Unity 查询；重载期间的缺失仅在本轮有效。</summary>
                private static PackageInfo[] ReadRegisteredPackages()
                {
                    try
                    {
                        return PackageInfo.GetAllRegisteredPackages() ?? Array.Empty<PackageInfo>();
                    }
                    catch (Exception exception) when (exception is InvalidOperationException or UnityException)
                    {
                        return Array.Empty<PackageInfo>();
                    }
                }

                /// <summary>返回筛选结果的副本，各程序集可按自身剩余字节预算裁剪，避免改动共用快照。</summary>
                internal JObject CopyLockFor(string owner, string firstPackage)
                {
                    var key = (owner, firstPackage);
                    if (!_locks.TryGetValue(key, out var result))
                    {
                        result = SelectCompilerLock(_lockEntries.Value, owner, firstPackage);
                        var rows = (JArray)result["packages"];
                        if (IsActiveProject && rows.Count > 0)
                        {
                            AddRegisteredCompilerVersions(rows, _registered.Value);
                        }
                        _locks.Add(key, result);
                    }

                    return (JObject)result.DeepClone();
                }
            }

            /// <summary>为锁记录的本地来源或版本差异附加已注册版本，锁文件本身的 version 字段保留原义。</summary>
            private static void AddRegisteredCompilerVersions(JArray packages, PackageInfo[] registered)
            {
                var selected = packages.OfType<JObject>().ToDictionary(row => (string)row["name"], StringComparer.Ordinal);
                foreach (var package in registered)
                {
                    if (package?.name == null || !selected.TryGetValue(package.name, out JObject row))
                        continue;
                    string version = package.version;
                    if (string.IsNullOrEmpty(version) || version.Length > 128 || !s_ContextVersion.IsMatch(version) ||
                        s_ContextSensitive.IsMatch(version))
                        continue;
                    if ((string)row["source"] is "local" or "embedded" or "git" or "local-tarball" || (string)row["version"] != version)
                        row["registered_version"] = version;
                }
            }

            /// <summary>历史日志仅采集已归因的单条编译器诊断，不用当前锁文件或编译图补写历史现场。</summary>
            /// <param name="line">单条已归因的历史诊断。</param>
            /// <param name="origin">本次或上次 Editor 日志的来源标识。</param>
            /// <returns>历史诊断和现场不可回溯标记，来源无效时返回空。</returns>
            internal static JObject CaptureLoggedCompilerError(string line, string origin)
            {
                return origin == c_EditorLog || origin == c_PreviousLog
                    ? CompilerContextError(line, null, 0, 0, origin)
                    : null;
            }

            /// <summary>还原可验证的一条编译器诊断，移除绝对路径，仅保留安全的文件名、坐标、首错程序集和标准错误正文。</summary>
            private static JObject CompilerContextError(string raw, string file, int row, int col, string origin)
            {
                raw ??= string.Empty;
                bool truncated = raw.Length > 64 * 1024;
                string text = (truncated ? raw.Substring(0, 64 * 1024) : raw).Replace("\r\n", "\n").Replace('\r', '\n');
                Match assembly = s_FirstAssembly.Match(text);
                string assemblyPrefix = string.Empty;
                if (assembly.Success)
                {
                    string name = assembly.Groups["name"].Value;
                    if (SafeContextName(name))
                        assemblyPrefix = "[assembly: " + name + "]\n";
                    text = text.Substring(assembly.Length);
                }

                Match boundary = s_DiagnosticBreak.Match(text);
                bool redacted = boundary.Success;
                if (boundary.Success)
                    text = text.Substring(0, boundary.Index);
                truncated |= text.Length > c_MaxCompilerError;
                Match match = s_ContextCode.Match(text);
                string code = match.Success ? match.Groups["code"].Value : string.Empty;
                string location = string.Empty;
                if (match.Success)
                {
                    string prefix = text.Substring(0, match.Index).TrimEnd();
                    Match position = s_DiagnosticPosition.Match(prefix);
                    if (position.Success)
                    {
                        file = prefix.Substring(0, position.Index).Trim('"', ' ');
                        int.TryParse(position.Groups["line"].Value, out row);
                        int.TryParse(position.Groups["col"].Value, out col);
                    }
                    string filename = (file ?? string.Empty).Replace('\\', '/').Split('/').Last();
                    if (filename.EndsWith(".cs", StringComparison.OrdinalIgnoreCase) && SafeContextName(filename) && row > 0)
                        location = filename + "(" + row.ToString(CultureInfo.InvariantCulture) + "," +
                            Math.Max(0, col).ToString(CultureInfo.InvariantCulture) + "): ";
                    redacted |= !string.IsNullOrEmpty(file) && filename != file;
                }

                string body = match.Success ? text.Substring(match.Index + match.Length).Trim() : string.Empty;
                string normalized = Regex.Replace(body, @"\s+", " ");
                if (code is "CS0006" or "CS1704")
                {
                    string safeBody = s_MetadataOperand.Replace(normalized, operand =>
                    {
                        string path = operand.Groups["path"].Value;
                        string name = path.Replace('\\', '/').Split('/').Last();
                        return SafeContextName(name) ? "'" + name + "'" : string.Empty;
                    });
                    redacted |= safeBody != normalized;
                    normalized = safeBody;
                }
                s_CompilerTemplates.TryGetValue(code, out Regex template);
                if (template == null && code.StartsWith("CS", StringComparison.Ordinal) && code is not ("CS1029" or "CS1030"))
                    template = s_CompilerStockPhrase;
                if (template == null || !template.IsMatch(normalized) || s_ContextSensitive.IsMatch(normalized))
                {
                    // 如果编译器诊断后还附带源码或其他日志，只取完整匹配模板的第一行。
                    string firstLine = body.Split('\n')[0].Trim();
                    if (template != null && template.IsMatch(firstLine) && !s_ContextSensitive.IsMatch(firstLine))
                        normalized = firstLine;
                    else
                        normalized = c_OmittedCompilerError;
                    redacted = true;
                }
                string error = assemblyPrefix + location + (code.Length > 0 ? "error " + code + ": " : string.Empty) + normalized;
                if (error.Length > c_MaxCompilerError)
                {
                    truncated = true;
                    error = error.Substring(0, c_MaxCompilerError);
                }
                string state = origin == c_Callback ? "unavailable" : "historical";
                return new JObject
                {
                    ["origin"] = origin, ["error"] = error, ["error_redacted"] = redacted, ["error_truncated"] = truncated,
                    ["lock"] = new JObject { ["status"] = state, ["packages"] = new JArray() },
                    ["assembly"] = new JObject { ["status"] = state, ["references"] = new JArray() }
                };
            }

            /// <summary>只允许短且无凭据特征的 ASCII 程序集名、文件名或标识符。</summary>
            private static bool SafeContextName(string value) =>
                !string.IsNullOrEmpty(value) && value.Length <= 128 && s_ContextName.IsMatch(value) &&
                !value.Contains("..") && !s_ContextSensitive.IsMatch(value);

            /// <summary>提取 Unity 包路径中的包名，移除缓存后缀，不复制本机路径。</summary>
            private static string PackageInCompilerPath(string path)
            {
                string value = "/" + (path ?? string.Empty).Replace('\\', '/');
                foreach (string marker in new[] { "/Packages/", "/UPMPackages/", "/Library/PackageCache/" })
                {
                    int at = value.LastIndexOf(marker, StringComparison.Ordinal);
                    if (at < 0)
                        continue;
                    string name = value.Substring(at + marker.Length).Split('/', '@')[0];
                    if (SafeCompilerPackage(name))
                        return name;
                }
                return null;
            }

            /// <summary>校验锁文件的包名，排除自由文本、路径及已知凭据特征。</summary>
            private static bool SafeCompilerPackage(string name) =>
                !string.IsNullOrEmpty(name) && name.Length <= 128 && s_ContextPackage.IsMatch(name) && !s_ContextSensitive.IsMatch(name);

            /// <summary>从本轮编译图匹配实际输出路径，采集该程序集的项目及预编译引用，并返回所属包。</summary>
            private static JObject ReadCompilationReferences(string project, string output, Lazy<Assembly[]> assemblyGraph, out string owner)
            {
                owner = null;
                var result = new JObject { ["status"] = "unavailable", ["references"] = new JArray() };
                if (!output.EndsWith(".dll", StringComparison.OrdinalIgnoreCase))
                    return result;
                string name = Path.GetFileNameWithoutExtension(output.Replace('\\', '/'));
                if (!SafeContextName(name))
                    return result;
                result["name"] = name;
                string absolute = Path.GetFullPath(Path.Combine(project, output));
                var assembly = assemblyGraph.Value.FirstOrDefault(item => item.name == name &&
                    string.Equals(Path.GetFullPath(Path.Combine(project, item.outputPath)), absolute, s_PathComparison));
                if (assembly == null)
                    return result;
                string asmdef = CompilationPipeline.GetAssemblyDefinitionFilePathFromAssemblyName(name);
                if (!string.IsNullOrEmpty(asmdef))
                    owner = PackageInfo.FindForAssetPath(asmdef)?.name ?? PackageInCompilerPath(asmdef);
                var references = new SortedDictionary<string, int>(StringComparer.Ordinal);
                bool partial = false;
                foreach (string path in assembly.allReferences)
                {
                    string reference = Path.GetFileNameWithoutExtension(path.Replace('\\', '/'));
                    if (!SafeContextName(reference))
                    {
                        partial = true;
                        continue;
                    }
                    references[reference] = reference.StartsWith("Unity", StringComparison.Ordinal) ||
                        reference.StartsWith("System", StringComparison.Ordinal) ? 2 : 1;
                }
                foreach (var dependency in assembly.assemblyReferences)
                {
                    if (SafeContextName(dependency.name))
                        references[dependency.name] = 0;
                    else
                        partial = true;
                }
                result["references"] = JArray.FromObject(references.OrderBy(pair => pair.Value)
                    .ThenBy(pair => pair.Key, StringComparer.Ordinal).Take(c_MaxCompilerReferences).Select(pair => pair.Key));
                result["status"] = partial || references.Count > c_MaxCompilerReferences ? "partial" : "captured";
                return result;
            }

            /// <summary>读取报错当时的依赖对象，原始内容只在本机使用，读取失败也保留为这一轮的结果。</summary>
            private static JObject ReadCompilerLockEntries(string project)
            {
                if (string.IsNullOrEmpty(project))
                    return null;
                try
                {
                    using var stream = File.OpenRead(Path.Combine(project, "Packages", "packages-lock.json"));
                    if (stream.Length > 4 * 1024 * 1024)
                        return null;
                    using var reader = new StreamReader(stream);
                    using var json = new JsonTextReader(reader) { MaxDepth = 16, DateParseHandling = DateParseHandling.None };
                    return JObject.Load(json)["dependencies"] as JObject;
                }
                catch (Exception exception) when (
                    exception is IOException or UnauthorizedAccessException or SecurityException or JsonException or ArgumentException)
                {
                    return null;
                }
            }

            /// <summary>优先保留出错包、Framework 和直接依赖，再补其他 Nova 扩展。只允许脱敏条目进入报告。</summary>
            private static JObject SelectCompilerLock(JObject entries, string owner, string firstPackage)
            {
                var result = new JObject { ["status"] = "unavailable", ["packages"] = new JArray() };
                if (entries == null)
                    return result;
                var seeds = new[] { owner, firstPackage, c_Framework }.Where(SafeCompilerPackage).Distinct().ToList();
                var candidates = new List<string>(seeds);
                foreach (string seed in seeds)
                {
                    if (entries[seed] is JObject locked && locked["dependencies"] is JObject dependencies)
                        candidates.AddRange(dependencies.Properties().Select(item => item.Name).Where(SafeCompilerPackage));
                }
                candidates.AddRange(entries.Properties().Select(item => item.Name)
                    .Where(name => IsNovaPackage(name) && SafeCompilerPackage(name)));
                var rows = (JArray)result["packages"];
                bool partial = false;
                foreach (string id in candidates.Distinct(StringComparer.Ordinal))
                {
                    if (entries[id] is not JObject entry)
                    {
                        partial = true;
                        continue;
                    }
                    if (rows.Count == c_MaxContextPackages)
                    {
                        partial = true;
                        break;
                    }
                    rows.Add(CompilerLockEntry(id, entry, ref partial));
                }
                result["status"] = rows.Count == 0 ? "unavailable" : partial ? "partial" : "captured";
                return result;
            }

            /// <summary>序列化一个锁条目，仅保留可信数字版本、已知来源、深度、十六进制哈希及有界依赖约束。</summary>
            private static JObject CompilerLockEntry(string name, JObject entry, ref bool partial)
            {
                string source = entry["source"]?.Type == JTokenType.String ? (string)entry["source"] : null;
                if (source is not ("registry" or "builtin" or "embedded" or "local" or "local-tarball" or "git"))
                {
                    source = "unknown";
                    partial = true;
                }
                string version = entry["version"]?.Type == JTokenType.String ? (string)entry["version"] : null;
                bool numeric = version?.Length <= 128 && s_ContextVersion.IsMatch(version) && !s_ContextSensitive.IsMatch(version);
                var row = new JObject { ["name"] = name, ["source"] = source, ["version"] = numeric ? version : "unknown" };
                if (!numeric)
                    partial = true;
                if (entry["depth"]?.Type == JTokenType.Integer && int.TryParse(entry["depth"].ToString(), out int depth) && depth >= 0)
                    row["depth"] = depth;
                string hash = entry["hash"]?.Type == JTokenType.String ? (string)entry["hash"] : null;
                if (hash != null && s_ContextHash.IsMatch(hash))
                    row["hash"] = hash;
                if (entry["dependencies"] is JObject deps)
                {
                    var kept = new JObject();
                    foreach (var dep in deps.Properties())
                    {
                        string constraint = dep.Value.Type == JTokenType.String ? (string)dep.Value : null;
                        if (kept.Count >= c_MaxContextDependencies || !SafeCompilerPackage(dep.Name) ||
                            string.IsNullOrEmpty(constraint) || constraint.Length > 128 ||
                            !(s_ContextVersion.IsMatch(constraint) || s_ContextConstraint.IsMatch(constraint)) ||
                            s_ContextSensitive.IsMatch(constraint))
                        {
                            partial = true;
                            continue;
                        }
                        kept[dep.Name] = constraint;
                    }
                    row["dependencies"] = kept;
                }
                return row;
            }
        }
    }
}
