/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  EditorUtil.NovaIssues.Compilation.cs
 * author:    taoye
 * created:   2026/11/24
 * descrip:   从消费端 Unity 编译结果和包导入日志确认 Nova 问题。
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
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
            private const string c_InvalidGuid = "invalid-meta-guid";
            private const string c_CompilerCodePattern = @"[A-Z]{2,8}[0-9]{3,6}";

            /// <summary>Unity 编译回调，可核对当前程序集和磁盘文件。</summary>
            private const string c_Callback = "callback";
            /// <summary>当前 Editor 的日志，按日志中当时的包清单归因。</summary>
            private const string c_EditorLog = "editor-log";
            /// <summary>同一工程上一轮 Editor 的日志。</summary>
            private const string c_PreviousLog = "previous-editor-log";

            /// <summary>允许采集的单段标识符语法和长度上限。</summary>
            private const string c_Identifier = @"[A-Za-z_][A-Za-z0-9_]{0,63}";
            /// <summary>带命名空间或声明类型的名称最多保留八段。</summary>
            private const string c_QualifiedName = c_Identifier + @"(?:\." + c_Identifier + @"){0,7}";
            /// <summary>从 CS0246 的已知文案提取缺失的类型名。</summary>
            private static readonly Regex s_MissingType = new(
                $@"\AThe type or namespace name '(?<type>{c_QualifiedName})' could not be found\b");
            /// <summary>从 CS0117 或 CS1061 的已知文案提取类型和成员名。</summary>
            private static readonly Regex s_MissingMember = new(
                $@"\A'(?<type>{c_QualifiedName})' does not contain a definition for '(?<member>{c_Identifier})'(?:\s|\z)");
            /// <summary>从 CS7036 提取缺参名、方法名以及可进一步筛选的参数类型。</summary>
            private static readonly Regex s_MissingParameter = new(
                @"\AThere is no argument given that corresponds to the required formal parameter " +
                $@"'(?<parameter>{c_Identifier})' of '(?<member>{c_QualifiedName})\((?:(?<parameters>[a-z, ]{{1,180}})\)')?");

            /// <summary>签名中的所有参数都属于此集合时才允许上报参数类型列表。</summary>
            private static readonly HashSet<string> s_PredefinedTypes = new(StringComparer.Ordinal)
            {
                "bool", "byte", "sbyte", "char", "decimal", "double", "float", "int",
                "uint", "long", "ulong", "short", "ushort", "object", "string"
            };
            /// <summary>程序集短名允许点号和连字符，以便保留 Unity 的 Assembly-CSharp 等默认名称。</summary>
            private static readonly Regex s_AssemblyName = new(@"\A[A-Za-z_][A-Za-z0-9_-]{0,63}(?:\.[A-Za-z_][A-Za-z0-9_-]{0,63}){0,7}\z");
            /// <summary>排除可能符合标识符语法的已知凭据前缀及长十六进制串。</summary>
            private static readonly Regex s_CredentialIdentifier = new(
                @"(?:\A|\.)(?:gh[pousr]_|github_pat_|glpat_|sk_(?:live|test)_|rk_live_|xox[baprs]_|" +
                @"AIza[0-9A-Za-z_-]{25}|(?:AKIA|ASIA)[A-Z0-9]{16}|eyJ[A-Za-z0-9_]{10})|[A-Fa-f0-9]{32}",
                RegexOptions.IgnoreCase);
            private static readonly Regex s_CompilerCode = new($@"(?:\A|\berror[ \t]+)(?<code>{c_CompilerCodePattern}):");
            private static readonly Regex s_CompilerLine = new(
                $@"\A[ \t]*(?<path>.+?)\((?<line>[0-9]+),(?<column>[0-9]+)(?:,[0-9]+,[0-9]+)?\):[ \t]+(?:fatal )?error (?<code>{c_CompilerCodePattern}):");
            private static readonly Regex s_InvalidGuidLine = new(
                @"\AThe \.meta file (?<path>.+?\.meta['""]?) does not have a valid GUID and its corresponding Asset file will be ignored\b");
            private static readonly Regex s_LoggedPackage = new(
                @"\A[ \t]+(?<id>com\.solotopia\.nova\.framework(?:\.[a-z0-9_.-]+)?)@(?<version>[a-zA-Z0-9.+-]+)(?: \(location: (?<root>.+)\))?\z");
            private static readonly Regex s_LoggedProject = new(
                @"^(?:-projectpath[ \t]*\r?\n|Successfully changed project path to:[ \t]*(?:\r?\n)?)(?<path>[^\r\n]+)",
                RegexOptions.Multiline | RegexOptions.IgnoreCase);
            private static readonly StringComparison s_PathComparison =
                Path.DirectorySeparatorChar == '\\' ? StringComparison.OrdinalIgnoreCase : StringComparison.Ordinal;
            /// <summary>记录当前会话的回放进度和 Unity 明确开始的 Editor 编译轮次。</summary>
            private static readonly CompilerEvidenceTracker s_CompilerEvidence = new();
            private static EditorDiagnosticLog[] s_DiagnosticLogs;
            private static Task<EditorDiagnostic[]> s_DiagnosticScan;
            private static double s_NextDiagnosticScan;

            /// <summary>由 Editor 编译开始通知开启取证轮次，前一轮的首错与程序集快照随即失效。</summary>
            private static void BeginCompilerEvidenceRound() => s_CompilerEvidence.BeginRound();

            /// <summary>由同一 Editor 编译的结束通知释放首错及包锁、程序集引用快照。</summary>
            private static void EndCompilerEvidenceRound() => s_CompilerEvidence.EndRound();

            /// <summary>先记录本轮所有程序集的编译结果，再从错误消息中提取可归因到 Nova 包的诊断。</summary>
            private static void OnAssemblyCompilationFinished(string assemblyPath, CompilerMessage[] messages)
            {
                // 未收到开始通知时同样区分 Player 构建，不能将 Player 的失败登记为 Editor 编译回执。
                if (UnityEditor.BuildPipeline.isBuildingPlayer)
                    return;
                ObserveCompilationAssembly(assemblyPath, messages);
                s_CompilerEvidence.ObserveAssembly(assemblyPath, messages);
                try
                {
                    QueueAssemblyDiagnostics(assemblyPath, messages);
                }
                finally
                {
                    s_CompilerEvidence.EndAssembly();
                }
            }

            /// <summary>从同一程序集返回的错误中筛出 Nova 包问题，登记各自的位置与脱敏正文。</summary>
            private static void QueueAssemblyDiagnostics(string assemblyPath, CompilerMessage[] messages)
            {
                if (messages == null || !messages.Any(message => message.type == CompilerMessageType.Error))
                    return;
                if (!BindFrameworkPackage())
                    return;

                var packages = s_CompilerEvidence.PackagesFor(s_Project).DiagnosticPackages;
                bool needsAssemblyDefinition = messages.Any(message =>
                    message.type == CompilerMessageType.Error && string.IsNullOrEmpty(message.file));
                string assemblyDefinition = null;
                if (needsAssemblyDefinition)
                {
                    string assemblyName = Path.GetFileNameWithoutExtension(assemblyPath);
                    assemblyDefinition = CompilationPipeline.GetAssemblyDefinitionFilePathFromAssemblyName(assemblyName);
                }
                foreach (var message in messages)
                {
                    var diagnostic = FromCompilerMessage(message, assemblyDefinition, s_Project, packages, assemblyPath);
                    QueueDiagnostic(diagnostic, fromCompilation: true, assemblyPath: assemblyPath);
                    if (diagnostic != null)
                        ObserveEditorStartupProblem(diagnostic.Code);
                }
            }

            /// <summary>后台追踪同工程日志，补齐托管监听就绪前的错误。</summary>
            private static void PollEditorDiagnostics(double now)
            {
                // 当前编译回调有程序集与现场文件证据，优先于同一轮写入的原生日志。
                if (UnityEditor.EditorApplication.isCompiling)
                    return;
                if (s_DiagnosticScan != null)
                {
                    if (!s_DiagnosticScan.IsCompleted)
                        return;
                    if (s_DiagnosticScan.Status == TaskStatus.RanToCompletion)
                    {
                        var diagnostics = s_DiagnosticScan.Result;
                        string scan = diagnostics.Length == 0 ? null : Guid.NewGuid().ToString("N");
                        foreach (var diagnostic in diagnostics)
                            QueueDiagnostic(diagnostic, scan: scan);
                    }
                    else
                        _ = s_DiagnosticScan.Exception;
                    s_DiagnosticScan = null;
                }

                if (now < s_NextDiagnosticScan)
                    return;
                s_NextDiagnosticScan = now + 2;
                string log = Application.consoleLogPath;
                if (string.IsNullOrEmpty(log))
                    return;
                s_DiagnosticLogs ??= Path.GetFileName(log) == "Editor.log"
                    ? new[]
                    {
                        new EditorDiagnosticLog(log, s_Project),
                        new EditorDiagnosticLog(Path.Combine(Path.GetDirectoryName(log), "Editor-prev.log"), s_Project)
                    }
                    : new[] { new EditorDiagnosticLog(log, s_Project) };
                s_DiagnosticScan = Task.Run(() => s_DiagnosticLogs.SelectMany(reader => reader.Read(now)).ToArray());
            }

            /// <summary>按工作区和轮次登记同一位置的错误。日志回放沿用旧编号，真实失败携带当轮的第一条错误。</summary>
            private static void QueueDiagnostic(EditorDiagnostic diagnostic, bool fromCompilation = false,
                string assemblyPath = null, string scan = null)
            {
                if (diagnostic == null)
                    return;
                string inputId = s_CompilerEvidence.ReserveObservation(diagnostic.ObservationId, fromCompilation);
                if (inputId == null)
                    return;

                JObject context = fromCompilation ? s_CompilerEvidence.AssemblyContext(s_Project, assemblyPath) : null;
                var issue = diagnostic.ToIssue(context, fromCompilation ? s_CompilerEvidence : null, scan);
                if (fromCompilation && diagnostic.RegisteredCollectorDependency(s_Project) is string dependency)
                    ((JArray)issue["evidence"]).Add(DiagnosticEvidence("unity.compiler.dependency", dependency));
                var input = new JObject
                {
                    ["event"] = "editor-diagnostic",
                    ["id"] = inputId,
                    ["observation_id"] = diagnostic.ObservationId,
                    ["issue"] = issue
                };
                if (fromCompilation && diagnostic.Framework == s_FrameworkVersion)
                    input["compiler_error"] = diagnostic.Code;
                Queue(input);
            }

            /// <summary>只合并有明确编译轮次的回调问题。日志补录和不同轮次的错误保持各自的证据边界。</summary>
            private static string CompilerBatchRound(JObject data)
            {
                if (ReportText(data, "area") != "editor-compilation" || ReportText(data, "source") != "editor" ||
                    data["compiler_context"] is not JObject context || ReportText(context, "origin") != "callback" ||
                    data["evidence"] is not JArray evidence)
                    return null;
                var rounds = evidence.OfType<JObject>().Where(item => ReportText(item, "source") == "unity.compilation.round").ToList();
                string id = rounds.Count == 1 ? ReportText(rounds[0], "detail") : null;
                return Guid.TryParseExact(id, "N", out _) ? id : null;
            }

            /// <summary>同轮相同的首错、包锁和程序集信息只传一次。逐字段复用，保留不同程序集自己的引用。</summary>
            internal static JObject ShareCompilerContext(JObject report, JArray shared)
            {
                var copy = (JObject)report.DeepClone();
                var context = (JObject)copy["data"]["compiler_context"];
                foreach (var field in context.Properties().ToArray())
                {
                    int index = 0;
                    while (index < shared.Count && !JToken.DeepEquals(shared[index], field.Value)) index++;
                    if (index == shared.Count) shared.Add(field.Value);
                    field.Value = new JValue(index);
                }
                return copy;
            }

            /// <summary>把同轮所有程序集的首错、各失败程序集的现场和重启后回读日志的编号分别归档。</summary>
            internal sealed class CompilerEvidenceTracker
            {
                /// <summary>已登记的版本化观察编号。仅阻止日志回放，后到的真实回调仍可补充现场。</summary>
                private readonly HashSet<string> _observed = new(StringComparer.Ordinal);
                /// <summary>本轮已入队的位置，下一次相同位置的真实编译失败可以重新上报。</summary>
                private readonly HashSet<string> _roundObservations = new(StringComparer.Ordinal);
                /// <summary>按失败程序集缓存上下文。键是仅在本机使用的 Unity 输出路径。</summary>
                private readonly Dictionary<string, JObject> _contexts = new(StringComparer.Ordinal);
                /// <summary>同一注册包的同一文件复用首次读取结果，包括缺失和不可用状态。</summary>
                private readonly Dictionary<(string Root, string Asset), string> _fingerprints = new();
                private readonly Func<Assembly[]> _readAssemblies;
                /// <summary>本轮首次需要引用时才读取 Unity 编译图，结束时连同源文件指纹释放。</summary>
                private Lazy<Assembly[]> _assemblyGraph;
                /// <summary>本轮用于错误归属及锁版本核对的包现场，在首个需要归因的错误出现时建立。</summary>
                private CompilerPackageSnapshot _packages;
                /// <summary>仅在收到编译开始通知后生成；中途挂接无法证明看到了整轮首错。</summary>
                private string _roundToken;
                /// <summary>没有收到轮次开始时，只对当前确有错误的程序集回调创建回执标识。</summary>
                private string _assemblyToken;
                /// <summary>中途挂接时能确认的程序集输出位置，仅在该回调期间有效。</summary>
                private string _partialAssemblyPath;
                /// <summary>本轮按程序集回调顺序收到的第一条错误，尚未脱敏的内容仅暂存在内存。</summary>
                private CompilerMessage? _firstError;

                /// <summary>默认从当前 Editor 读取编译图。查询函数仅在确有 Nova 错误且需要解析程序集引用时执行。</summary>
                internal CompilerEvidenceTracker(Func<Assembly[]> readAssemblies = null)
                {
                    _readAssemblies = readAssemblies ?? CompilationPipeline.GetAssemblies;
                }

                /// <summary>为新轮次创建独立标识，清除上一轮尚未结束的临时数据。</summary>
                internal void BeginRound()
                {
                    EndRound();
                    _roundToken = Guid.NewGuid().ToString("N");
                }

                /// <summary>释放本轮上下文；保留会话内对日志回放的去重结果。</summary>
                internal void EndRound()
                {
                    _roundToken = null;
                    _assemblyToken = null;
                    _partialAssemblyPath = null;
                    _firstError = null;
                    _assemblyGraph = null;
                    _packages = null;
                    _fingerprints.Clear();
                    _contexts.Clear();
                    _roundObservations.Clear();
                }

                /// <summary>短生命周期的程序集回调结束时释放现场，完整轮次继续保留首错。</summary>
                internal void EndAssembly()
                {
                    if (_roundToken == null)
                        EndRound();
                }

                /// <summary>完整轮次保留跨程序集的首错，中途挂接仅保留这次程序集回调的第一条 Error。</summary>
                internal void ObserveAssembly(string assemblyPath, CompilerMessage[] messages)
                {
                    EndAssembly();
                    if (_firstError.HasValue || messages == null)
                        return;
                    foreach (var message in messages)
                    {
                        if (message.type != CompilerMessageType.Error)
                            continue;
                        var first = message;
                        string assembly = ReportAssembly(assemblyPath) ?? "unknown";
                        first.message = $"[assembly: {assembly}]\n{message.message}";
                        _firstError = first;
                        if (_roundToken == null)
                        {
                            _assemblyToken = Guid.NewGuid().ToString("N");
                            _partialAssemblyPath = assemblyPath ?? string.Empty;
                        }
                        break;
                    }
                }

                /// <summary>仅完整监听时标记编译轮次。中途挂接的编号只能关联同一程序集回调。</summary>
                internal void AddBatchEvidence(JArray evidence)
                {
                    if (_roundToken != null)
                        evidence.Add(DiagnosticEvidence("unity.compilation.round", _roundToken));
                    else if (_assemblyToken != null)
                        evidence.Add(DiagnosticEvidence("unity.compilation.callback", _assemblyToken));
                }

                /// <summary>真实轮次或中途挂接的程序集回调分别去重；日志回放始终沿用稳定编号。</summary>
                internal string ReserveObservation(string observationId, bool callback)
                {
                    if (callback)
                    {
                        string token = _roundToken ?? _assemblyToken;
                        if (token == null)
                            return null;
                        if (!_roundObservations.Add(observationId))
                            return null;
                        _observed.Add(observationId);
                        string scope = _roundToken == null ? "compiler-assembly" : "compiler-round";
                        return EventId(scope, token, observationId);
                    }
                    return _observed.Add(observationId) ? observationId : null;
                }

                /// <summary>同一工程的错误复用当轮包现场；中途挂接时由 EndAssembly 释放。</summary>
                internal CompilerPackageSnapshot PackagesFor(string project)
                {
                    if (_packages == null || !string.Equals(_packages.Project, project, s_PathComparison))
                    {
                        _packages = new CompilerPackageSnapshot(project);
                    }

                    return _packages;
                }

                /// <summary>各失败程序集独立记录引用并共用当轮包现场。中途挂接只接受本次回调的程序集。</summary>
                internal JObject AssemblyContext(string project, string assemblyPath)
                {
                    if (!_firstError.HasValue)
                        return null;
                    string key = assemblyPath ?? string.Empty;
                    if (_roundToken == null && !string.Equals(key, _partialAssemblyPath, StringComparison.Ordinal))
                        return null;
                    if (!_contexts.TryGetValue(key, out var context))
                    {
                        _assemblyGraph ??= new Lazy<Assembly[]>(_readAssemblies);
                        context = CaptureCompilerContext(project, assemblyPath, _firstError.Value, c_Callback,
                            _assemblyGraph, PackagesFor(project));
                        if (_roundToken == null && context != null)
                            context["first_in_round"] = false;
                        _contexts[key] = context;
                    }
                    return context;
                }

                /// <summary>按注册包根和包内路径复用本轮的源文件指纹，避免多个报错位置反复打开和散列同一文件。</summary>
                internal string SourceFingerprint(string root, string asset)
                {
                    if (string.IsNullOrEmpty(root))
                    {
                        return "unavailable";
                    }

                    var key = (root, asset);
                    if (!_fingerprints.TryGetValue(key, out string fingerprint))
                    {
                        fingerprint = PackageFileFingerprint(root, asset);
                        _fingerprints.Add(key, fingerprint);
                    }
                    return fingerprint;
                }
            }

            /// <summary>将已筛选的证据来源和详情编码为现有协议约定的两个字段。</summary>
            private static JObject DiagnosticEvidence(string source, string detail)
            {
                return new JObject
                {
                    ["source"] = source,
                    ["detail"] = detail
                };
            }

            /// <summary>为实时回调建立已注册 Nova 包的查找表，解析路径仅在本机使用。</summary>
            private static Dictionary<string, DiagnosticPackage> GetDiagnosticPackages(PackageInfo[] packages)
            {
                var result = new Dictionary<string, DiagnosticPackage>(StringComparer.Ordinal);
                foreach (var package in packages ?? Array.Empty<PackageInfo>())
                {
                    if (package != null && IsNovaPackage(package.name))
                        result[package.name] = new DiagnosticPackage(package.version, package.resolvedPath, package.source.ToString());
                }
                return result;
            }

            private static bool IsNovaPackage(string name) => IsKey(name) &&
                (name == c_Framework || name.StartsWith(c_Framework + ".", StringComparison.Ordinal));

            /// <summary>从已加载的 Runtime 类型元数据读取版本，避开 Editor 编译时内联的常量值。</summary>
            private static string ReadLoadedFrameworkVersion()
            {
                var runtimeType = typeof(global::NovaFramework.Runtime.Nova);
                var field = runtimeType.GetField(nameof(global::NovaFramework.Runtime.Nova.Version));
                return field?.IsLiteral == true ? ReadVersion(field.GetRawConstantValue() as string) : "unknown";
            }

            /// <summary>用当前编译消息的文件归属确认问题，只在无文件时使用程序集定义。</summary>
            internal static EditorDiagnostic FromCompilerMessage(CompilerMessage message, string assemblyDefinition, string project,
                IReadOnlyDictionary<string, DiagnosticPackage> packages, string assemblyPath = null)
            {
                if (message.type != CompilerMessageType.Error)
                    return null;
                bool hasFile = !string.IsNullOrEmpty(message.file);
                string path = hasFile ? message.file : assemblyDefinition;
                string text = message.message ?? string.Empty;
                Match code = s_CompilerCode.Match(text);
                return CreateDiagnostic(path, code.Success ? code.Groups["code"].Value : "compiler-error",
                    hasFile ? message.line : 0, hasFile ? message.column : 0, project, packages, c_Callback,
                    code.Success ? CompilerSymbols(code, text) : null, ReportAssembly(assemblyPath), text);
            }

            /// <summary>识别 Unity 原始单行诊断，正文、栈和绝对路径均不进入报告。</summary>
            internal static EditorDiagnostic FromEditorLogLine(string line, string project,
                IReadOnlyDictionary<string, DiagnosticPackage> packages, bool previous = false)
            {
                string origin = previous ? c_PreviousLog : c_EditorLog;
                Match guid = s_InvalidGuidLine.Match(line);
                if (guid.Success)
                    return CreateDiagnostic(guid.Groups["path"].Value, c_InvalidGuid, 0, 0, project, packages, origin);
                Match compiler = s_CompilerLine.Match(line);
                return compiler.Success
                    ? CreateDiagnostic(compiler.Groups["path"].Value, compiler.Groups["code"].Value,
                        ParsePosition(compiler.Groups["line"].Value), ParsePosition(compiler.Groups["column"].Value), project,
                        packages, origin, CompilerSymbols(compiler, line), errorText: line)
                    : null;
            }

            /// <summary>从已知 Roslyn 模板提取类型、成员或缺参名。只有预定义参数类型可组成签名，其余正文留在本机。</summary>
            private static string CompilerSymbols(Match code, string text)
            {
                Regex template = code.Groups["code"].Value switch
                {
                    "CS0246" => s_MissingType,
                    "CS0117" or "CS1061" => s_MissingMember,
                    "CS7036" => s_MissingParameter,
                    _ => null
                };
                if (template == null)
                    return null;
                int start = code.Index + code.Length;
                string diagnostic = text.Substring(start, Math.Min(1024, text.Length - start)).TrimStart(' ', '\t');
                Match match = template.Match(diagnostic);
                if (!match.Success)
                    return null;
                var symbols = new List<string>();
                foreach (string field in new[] { "type", "member", "parameter" })
                {
                    string value = match.Groups[field].Value;
                    if (value.Length is > 0 and <= 128 && !s_CredentialIdentifier.IsMatch(value))
                        symbols.Add(field + "=" + value);
                }
                if (match.Groups["parameters"].Success)
                {
                    string[] types = match.Groups["parameters"].Value.Split(',').Select(type => type.Trim()).ToArray();
                    if (types.All(s_PredefinedTypes.Contains))
                        symbols.Add("parameter-types=" + string.Join(",", types));
                }
                return symbols.Count == 0 ? null : string.Join(" ", symbols);
            }

            /// <summary>只取实际编译输出 DLL 的受限程序集名，不保留输出路径。</summary>
            private static string ReportAssembly(string path)
            {
                if (string.IsNullOrEmpty(path))
                    return null;
                string file = NormalizePath(path).Split('/').Last();
                if (!file.EndsWith(".dll", StringComparison.OrdinalIgnoreCase))
                    return null;
                string name = file.Substring(0, file.Length - 4);
                bool canReport = name.Length <= 128 && s_AssemblyName.IsMatch(name) && !s_CredentialIdentifier.IsMatch(name);
                return canReport ? name : null;
            }

            private static int ParsePosition(string value) =>
                int.TryParse(value, NumberStyles.None, CultureInfo.InvariantCulture, out int position) ? position : 0;

            /// <summary>将编译位置归入已知 Nova 包，仅保留合法的包内相对位置。物理路径需匹配注册根才可核对指纹。</summary>
            private static EditorDiagnostic CreateDiagnostic(string file, string code, int line, int column, string project,
                IReadOnlyDictionary<string, DiagnosticPackage> packages, string origin, string symbols = null,
                string assembly = null, string errorText = null)
            {
                if (string.IsNullOrWhiteSpace(file))
                    return null;
                string path = NormalizePath(file.Trim().Trim('\'', '"'));
                string projectPrefix = NormalizePath(project) + "/";
                string relative = path;
                if (path.StartsWith(projectPrefix, s_PathComparison))
                    relative = path.Substring(projectPrefix.Length);
                else if (path.StartsWith("./", StringComparison.Ordinal))
                    relative = path.Substring(2);
                string packageName = null;
                string asset = null;
                if (relative.StartsWith("Packages/", StringComparison.Ordinal))
                    SplitPackageAsset(relative.Substring("Packages/".Length), false, out packageName, out asset);
                else if (relative.StartsWith("Library/PackageCache/", StringComparison.Ordinal))
                    SplitPackageAsset(relative.Substring("Library/PackageCache/".Length), true, out packageName, out asset);
                else
                {
                    foreach (var entry in packages)
                    {
                        if (string.IsNullOrEmpty(entry.Value.Root) || !path.StartsWith(entry.Value.Root + "/", s_PathComparison))
                            continue;
                        packageName = entry.Key;
                        asset = path.Substring(entry.Value.Root.Length + 1);
                        break;
                    }
                }
                if (!IsNovaPackage(packageName) || string.IsNullOrEmpty(asset) || asset.Length > 350 ||
                    asset.Split('/').Any(segment => segment is "" or "." or "..") ||
                    asset.Any(char.IsControl) || s_Private.IsMatch(asset))
                    return null;

                // Unity 的虚拟 Packages 路径由注册包解析；物理缓存路径必须属于同一份已注册的包。
                packages.TryGetValue(packageName, out var package);
                bool virtualPath = !Path.IsPathRooted(path) && relative.StartsWith("Packages/", StringComparison.Ordinal);
                string physical = Path.IsPathRooted(path) ? path : projectPrefix + relative;
                bool matchesRoot = !string.IsNullOrEmpty(package.Root) && (virtualPath ||
                    string.Equals(physical, package.Root + "/" + asset, s_PathComparison));
                // 与首错共用正文脱敏规则。这里仅提取本条诊断的文字，无需再次读取包锁或程序集引用。
                JObject ownError = null;
                if (errorText != null)
                {
                    ownError = origin == c_Callback
                        ? CompilerContextError(errorText, file, line, column, origin)
                        : CaptureLoggedCompilerError(errorText, origin);
                }
                return new EditorDiagnostic(code, packageName, asset, Math.Max(0, line), Math.Max(0, column),
                    packages.TryGetValue(c_Framework, out var framework) ? framework.Version : "unknown",
                    package, projectPrefix, origin, symbols, assembly, matchesRoot, ownError);
            }

            /// <summary>把本条已脱敏的错误写入实际现象，超出协议长度或采集时已截断则保留明确提示。</summary>
            private static string CompilerIssueActual(JObject ownError)
            {
                const int maxLength = 1400;
                const string truncated = "…（已截断）";
                string text = (string)ownError?["error"];
                if (string.IsNullOrEmpty(text))
                    return null;
                if (text.Length <= maxLength && (bool?)ownError["error_truncated"] != true)
                    return text;
                return text.Substring(0, Math.Min(text.Length, maxLength - truncated.Length)) + truncated;
            }

            private static void SplitPackageAsset(string path, bool cached, out string package, out string asset)
            {
                int slash = path.IndexOf('/');
                package = slash > 0 ? path.Substring(0, slash) : null;
                asset = slash > 0 ? path.Substring(slash + 1) : null;
                if (cached && package != null)
                {
                    int separator = package.IndexOf('@');
                    package = separator > 0 ? package.Substring(0, separator) : null;
                }
            }

            private static string NormalizePath(string path) => path.Replace('\\', '/').TrimEnd('/');

            /// <summary>一次 UPM 回调或一段 Editor 日志中的包注册记录。</summary>
            internal readonly struct DiagnosticPackage
            {
                /// <summary>保留已注册的版本、根目录与 UPM 来源。根目录仅用于本机归因。</summary>
                internal DiagnosticPackage(string version, string root, string source = "unknown")
                {
                    Version = ReadVersion(version);
                    Root = string.IsNullOrEmpty(root) ? null : NormalizePath(root);
                    Source = PackageSourceName(source);
                }

                internal string Version { get; }
                /// <summary>本机注册根用于归因和指纹核对，绝对路径不写入证据。</summary>
                internal string Root { get; }
                /// <summary>注册表或日志分组确认的 UPM 来源，缺失时为 unknown。</summary>
                private string Source { get; }

                /// <summary>区分包管理器的来源和包在工程中的实际存放位置，只上传分类。</summary>
                internal string DescribeOrigin(string projectPrefix, string package)
                {
                    string storage = "unknown";
                    if (!string.IsNullOrEmpty(Root))
                    {
                        if (Root.StartsWith(projectPrefix + "Library/PackageCache/", s_PathComparison))
                            storage = "package-cache";
                        else if (string.Equals(Root, projectPrefix + "Packages/" + package, s_PathComparison))
                            storage = "embedded";
                        else if (Path.IsPathRooted(Root))
                            storage = "other";
                    }
                    return $"source={Source ?? "unknown"} storage={storage}";
                }
            }

            /// <summary>同一问题按错误代码和包内位置归并，单次版本化观察再区分 Framework 与所属包版本。</summary>
            internal sealed class EditorDiagnostic
            {
                private readonly string _code;
                private readonly string _location;
                private readonly string _framework;
                private readonly string _version;
                private readonly bool _import;
                private readonly string _issueCode;

                /// <summary>标明取证来自回调、当前日志还是上一轮日志，不参与问题编号。</summary>
                private readonly string _origin;
                /// <summary>从已知编译器模板提取的符号，缺少可报告的符号时为空。</summary>
                private readonly string _symbols;
                /// <summary>通过校验的目标程序集名，只有实时回调提供此值。</summary>
                private readonly string _assembly;
                /// <summary>诊断当时注册包的 UPM 来源和存储位置分类。</summary>
                private readonly string _packageOrigin;
                /// <summary>物理文件匹配注册包时保存的本机根目录，仅供计算指纹。</summary>
                private readonly string _root;
                /// <summary>经过路径检查的包内相对位置，用于在边界内查找源文件。</summary>
                private readonly string _asset;
                /// <summary>从已确认属于该工程的日志实际读到的脱敏错误行，日志不能证明它是全轮第一条。</summary>
                private readonly JObject _loggedContext;
                /// <summary>该代码位置自己的脱敏错误正文，即使整轮首错发生在其他程序集也保留。</summary>
                private readonly string _actual;

                /// <summary>锁定这次观察的来源和归属，日志记录仅使用当时日志中登记的包。</summary>
                internal EditorDiagnostic(string code, string package, string asset, int line, int column, string framework,
                    DiagnosticPackage installed, string projectPrefix, string origin, string symbols, string assembly,
                    bool matchesRoot, JObject ownError)
                {
                    _code = code;
                    _location = $"Packages/{package}/{asset}" +
                                (line > 0 ? FormattableString.Invariant($"({line},{column})") : string.Empty);
                    _framework = framework;
                    _version = installed.Version ?? "unknown";
                    _import = code == c_InvalidGuid;
                    _issueCode = "unity." + code + "." + EventId(_location);
                    _origin = origin;
                    _symbols = symbols;
                    _assembly = assembly;
                    _packageOrigin = installed.DescribeOrigin(projectPrefix, package);
                    _root = matchesRoot ? installed.Root : null;
                    _asset = asset;
                    _loggedContext = origin == c_Callback ? null : ownError;
                    _actual = CompilerIssueActual(ownError);
                }

                internal string Code => _code;
                internal string Framework => _framework;
                /// <summary>回调与日志共用既有编号，新增证据不会令同一版本的问题重复入库。</summary>
                internal string ObservationId => EventId(_issueCode, _framework, _version);

                /// <summary>表收集器缺参时，从已加载的声明程序集查询其实际注册包，不把当前依赖套用到历史日志。</summary>
                internal string RegisteredCollectorDependency(string project)
                {
                    const string caller = "Packages/" + c_Framework +
                        "/Scripts/Editor/EditorUtil/EditorUtil.Table/EditorUtil.Table.ProjectModel.cs(";
                    if (_origin != c_Callback || _code != "CS7036" || _symbols == null ||
                        !_location.StartsWith(caller, StringComparison.Ordinal))
                        return null;
                    // 必须同时匹配已知调用文件和编译器给出的方法名，才能关联声明程序集。
                    bool isCollectorMethod =
                        _symbols.StartsWith("member=BundleCollectorSetting.BeginCollect ", StringComparison.Ordinal) ||
                        _symbols.StartsWith("member=YooAsset.Editor.BundleCollectorSetting.BeginCollect ", StringComparison.Ordinal);
                    if (!isCollectorMethod)
                        return null;
                    var assembly = typeof(global::YooAsset.Editor.BundleCollectorSetting).Assembly;
                    var package = PackageInfo.FindForAssembly(assembly);
                    if (package == null || !IsKey(package.name))
                        return null;
                    var registered = new DiagnosticPackage(package.version, package.resolvedPath, package.source.ToString());
                    return $"package={package.name} version={registered.Version} assembly={assembly.GetName().Name} " +
                           registered.DescribeOrigin(NormalizePath(project) + "/", package.name);
                }

                /// <summary>实时回调复用本轮现场和文件指纹，独立诊断单次取样，日志仅附原先读到的错误行。</summary>
                internal JObject ToIssue(JObject liveContext = null, CompilerEvidenceTracker round = null, string scan = null)
                {
                    string title = _import ? "Nova 包资源 GUID 无效" : $"Nova 编译错误 {_code}";
                    string actual = _actual ?? (_import ? "Unity 忽略了对应资源。" : $"Unity 编译器报告 {_code}。");
                    var evidence = new JArray
                    {
                        DiagnosticEvidence(_import ? "unity.package-import" : "unity.compiler", $"包版本 {_version}。"),
                        DiagnosticEvidence("unity.diagnostic.origin", _origin),
                        DiagnosticEvidence("unity.package.origin", _packageOrigin)
                    };
                    if (_symbols != null)
                        evidence.Add(DiagnosticEvidence("unity.compiler.symbols", _symbols));
                    if (_assembly != null)
                        evidence.Add(DiagnosticEvidence("unity.compiler.assembly", _assembly));
                    if (_origin == c_Callback)
                    {
                        // UPM 注册版本和当时已加载的 Runtime 分别取值，保留现场差异供维护者核对。
                        string versions = $"registered={_framework} loaded={ReadLoadedFrameworkVersion()}";
                        evidence.Add(DiagnosticEvidence("unity.compiler.framework", versions));
                        string fingerprint = round == null ? PackageFileFingerprint(_root, _asset) : round.SourceFingerprint(_root, _asset);
                        evidence.Add(DiagnosticEvidence("unity.package.file", fingerprint));
                        round?.AddBatchEvidence(evidence);
                    }
                    else if (!_import && scan != null)
                        evidence.Add(DiagnosticEvidence("unity.compilation.scan", scan));
                    var issue = new JObject
                    {
                        ["code"] = _issueCode,
                        ["area"] = _import ? "package-import" : "editor-compilation",
                        ["title"] = title,
                        ["summary"] = _location,
                        ["expected"] = _import ? "Nova 包资源应正常导入。" : "Nova 包代码应正常编译。",
                        ["actual"] = actual,
                        ["source"] = "editor",
                        ["framework"] = _framework,
                        ["evidence"] = evidence
                    };
                    JObject context = _origin == c_Callback ? liveContext : _loggedContext;
                    if (context != null)
                        issue["compiler_context"] = context.DeepClone();
                    return issue;
                }
            }

            /// <summary>实时回调只对已注册包内不超过 1 MiB 的 C# 或 asmdef 文件计算 SHA-256，报告只包含摘要或读取状态。</summary>
            private static string PackageFileFingerprint(string root, string asset)
            {
                const int maxBytes = 1024 * 1024;
                bool supportedFile = asset.EndsWith(".cs", StringComparison.OrdinalIgnoreCase) ||
                                     asset.EndsWith(".asmdef", StringComparison.OrdinalIgnoreCase);
                if (string.IsNullOrEmpty(root) || !Path.IsPathRooted(root) || asset.Contains(':') || !supportedFile)
                    return "unavailable";
                try
                {
                    if (!Directory.Exists(root) || (File.GetAttributes(root) & FileAttributes.ReparsePoint) != 0)
                        return "unavailable";
                    string file = root;
                    // 检查每一层目录和文件，符号链接可能将一个看似合法的包内路径引到包外。
                    foreach (string segment in asset.Split('/'))
                    {
                        file = Path.Combine(file, segment);
                        if ((File.GetAttributes(file) & FileAttributes.ReparsePoint) != 0)
                            return "unavailable";
                    }
                    using var stream = new FileStream(file, FileMode.Open, FileAccess.Read, FileShare.Read);
                    if (stream.Length > maxBytes)
                        return "unavailable";
                    using var reader = new BinaryReader(stream);
                    byte[] contents = reader.ReadBytes((int)stream.Length);
                    if (contents.Length != stream.Length || stream.ReadByte() >= 0)
                        return "unavailable";
                    using var sha = SHA256.Create();
                    return "sha256=" + Hex(sha.ComputeHash(contents));
                }
                catch (FileNotFoundException) { return "missing"; }
                catch (DirectoryNotFoundException) { return "missing"; }
                catch (IOException) { return "unavailable"; }
                catch (UnauthorizedAccessException) { return "unavailable"; }
                catch (ArgumentException) { return "unavailable"; }
                catch (NotSupportedException) { return "unavailable"; }
            }

            /// <summary>分段读取单一工程的原生日志，并按当时登记的版本归因。</summary>
            internal sealed class EditorDiagnosticLog
            {
                /// <summary>日志已检查至末尾时，仍定期核对文件头以识别保留大小和时间戳的轮换。</summary>
                private const double c_HeaderRecheckSeconds = 60;
                private readonly string _path;
                private readonly string _project;
                private readonly byte[] _buffer = new byte[1024 * 1024];
                private readonly Dictionary<string, DiagnosticPackage> _packages = new(StringComparer.Ordinal);
                private long _offset;
                private string _headerIdentity;
                private long _checkedLength = -1;
                private DateTime _checkedWriteTime;
                private double _nextHeaderCheck;
                /// <summary>当前这段日志登记的来源分组，只保存分类，不保存仓库地址。</summary>
                private string _packageSource = "unknown";
                /// <summary>读取 Editor-prev.log 时标记上一轮来源，避免误作本次编译。</summary>
                private readonly bool _previous;
                private bool _skipLine;

                /// <summary>记录所属工作区和日志种类，历史文件不使用当前 UPM 注册表。</summary>
                internal EditorDiagnosticLog(string path, string project)
                {
                    _path = path;
                    _project = NormalizePath(project);
                    _previous = string.Equals(Path.GetFileName(path), "Editor-prev.log", StringComparison.OrdinalIgnoreCase);
                }

                /// <summary>从上次偏移继续读取完整行。已检查至末尾的静止日志跳过读盘，轮换时重新核对工程和包表。</summary>
                /// <param name="now">调度该次读取时的 Editor 启动秒数，在主线程取得。</param>
                internal List<EditorDiagnostic> Read(double now)
                {
                    var captured = new List<EditorDiagnostic>();
                    try
                    {
                        var file = new FileInfo(_path);
                        if (!file.Exists)
                        {
                            _checkedLength = -1;
                            _headerIdentity = null;
                            return captured;
                        }
                        long length = file.Length;
                        DateTime writeTime = file.LastWriteTimeUtc;
                        if (_checkedLength == length && _checkedWriteTime == writeTime && now < _nextHeaderCheck)
                        {
                            return captured;
                        }

                        // 同尺寸重写可能沿用同一段启动头；重新从包注册行开始归因。
                        bool rewritten = _checkedLength == length && _checkedWriteTime != writeTime;
                        // 尚有积压或文件暂时读不到时，下一次轮询继续读取。
                        _checkedLength = -1;
                        using var stream = new FileStream(_path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete);
                        int headerLength = stream.Read(_buffer, 0, 8192);
                        string header = Encoding.UTF8.GetString(_buffer, 0, headerLength);
                        Match owner = s_LoggedProject.Match(header);
                        if (!owner.Success || !string.Equals(NormalizePath(owner.Groups["path"].Value.Trim().Trim('"')),
                                _project, s_PathComparison))
                        {
                            _headerIdentity = null;
                            RememberCheckedFile(length, writeTime, now);
                            return captured;
                        }

                        string identity = EventId(header.Substring(0, owner.Index + owner.Length));
                        if (rewritten || _headerIdentity != identity || stream.Length < _offset)
                        {
                            _headerIdentity = identity;
                            _offset = 0;
                            _skipLine = false;
                            _packages.Clear();
                            _packageSource = "unknown";
                        }
                        stream.Position = _offset;
                        int count = stream.Read(_buffer, 0, _buffer.Length);
                        if (stream.Position >= length)
                        {
                            RememberCheckedFile(length, writeTime, now);
                        }
                        if (count == 0)
                            return captured;
                        int end = Array.LastIndexOf(_buffer, (byte)'\n', count - 1, count);
                        if (end < 0)
                        {
                            if (count == _buffer.Length)
                            {
                                _offset += count;
                                _skipLine = true;
                            }
                            return captured;
                        }
                        int start = _skipLine ? Array.IndexOf(_buffer, (byte)'\n', 0, end + 1) + 1 : 0;
                        _skipLine = false;
                        foreach (string line in Encoding.UTF8.GetString(_buffer, start, end + 1 - start).Split('\n'))
                        {
                            string text = line.TrimEnd('\r');
                            if (text.StartsWith("[Package Manager] Registered ", StringComparison.Ordinal))
                            {
                                // 新一轮 UPM 列表可能已移除包，不能沿用上一次列表中的归属。
                                _packages.Clear();
                                _packageSource = "unknown";
                            }
                            else if (text.StartsWith("  ", StringComparison.Ordinal) && text.Length > 2 && text[2] != ' ' &&
                                     text.EndsWith(":", StringComparison.Ordinal))
                            {
                                _packageSource = text switch
                                {
                                    "  Local packages:" => "local",
                                    "  Git packages:" => "git",
                                    "  Built-in packages:" => "builtin",
                                    "  Embedded packages:" => "embedded",
                                    _ when text.StartsWith("  Packages from [", StringComparison.Ordinal) => "registry",
                                    _ => "unknown"
                                };
                            }
                            Match package = s_LoggedPackage.Match(text);
                            if (package.Success)
                            {
                                _packages[package.Groups["id"].Value] =
                                    new DiagnosticPackage(package.Groups["version"].Value, package.Groups["root"].Value, _packageSource);
                                continue;
                            }
                            if (text.StartsWith("The .meta file ", StringComparison.Ordinal) ||
                                (text.Contains("):") && text.Contains("error ")))
                            {
                                var diagnostic = FromEditorLogLine(text, _project, _packages, _previous);
                                if (diagnostic != null)
                                    captured.Add(diagnostic);
                            }
                        }
                        _offset += end + 1;
                    }
                    catch (IOException) { }
                    catch (UnauthorizedAccessException) { }
                    return captured;
                }

                /// <summary>只在已核对文件归属且无需再读现有字节时记录；下一次追加或替换仍会触发检查。</summary>
                private void RememberCheckedFile(long length, DateTime writeTime, double now)
                {
                    _checkedLength = length;
                    _checkedWriteTime = writeTime;
                    _nextHeaderCheck = now + c_HeaderRecheckSeconds;
                }
            }
        }
    }
}
