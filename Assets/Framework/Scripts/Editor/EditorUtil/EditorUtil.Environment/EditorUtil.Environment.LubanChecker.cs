/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  EditorUtil.Environment.LubanChecker.cs
 * author:    taoye
 * created:   2026/4/27
 * descrip:   Luban 运行环境检查器，检查 SDK 建议版本和导表工具实际启动情况
 ***************************************************************/

using SIO = System.IO;
using System.Text.RegularExpressions;
using NovaFramework.Runtime;
using UnityEditor;

namespace NovaFramework.Editor
{
    public static partial class EditorUtil
    {
        public static partial class Environment
        {
            /// <summary>
            /// 在实际导表使用的宿主上检查 SDK 和 Luban 的启动情况。
            /// </summary>
            [InitializeOnLoad]
            internal static class LubanChecker
            {
                /// <summary>
                /// SessionState 缓存键：是否已就绪。
                /// </summary>
                private const string c_SessionKeyReady = "Nova.Luban.EnvCheckReady";

                /// <summary>
                /// SessionState 缓存键：dotnet 路径。
                /// </summary>
                private const string c_SessionKeyDotnetPath = "Nova.Luban.EnvCheckDotnetPath";

                /// <summary>
                /// SessionState 缓存键：dotnet 版本号。
                /// </summary>
                private const string c_SessionKeyDotnetVersion = "Nova.Luban.EnvCheckDotnetVersion";

                /// <summary>
                /// SessionState 缓存键：错误信息。
                /// </summary>
                private const string c_SessionKeyErrorMessage = "Nova.Luban.EnvCheckErrorMessage";

                /// <summary>
                /// SessionState 缓存键：问题类型（int）。
                /// </summary>
                private const string c_SessionKeyIssue = "Nova.Luban.EnvCheckIssue";

                /// <summary>
                /// SessionState 缓存键：dotnet 独立问题类型（int）。
                /// </summary>
                private const string c_SessionKeyDotnetIssue = "Nova.Luban.EnvCheckDotnetIssue";

                /// <summary>
                /// SessionState 缓存键：Luban.dll 是否就绪。
                /// </summary>
                private const string c_SessionKeyLubanDllReady = "Nova.Luban.EnvCheckLubanDllReady";

                /// <summary>
                /// SessionState 缓存结构版本；独立状态字段加入后用于淘汰旧缓存。
                /// </summary>
                private const string c_SessionKeyCacheVersion = "Nova.Luban.EnvCheckCacheVersion";

                /// <summary>当前宿主、工具与运行时配置的缓存标识。</summary>
                private const string c_SessionKeyInputs = "Nova.Luban.EnvCheckInputs";

                /// <summary>每条环境检查命令的时限，单位为毫秒，不改变正式导出时限。</summary>
                private const int c_ProbeTimeoutMs = 5000;

                /// <summary>
                /// dotnet 建议版本下限（闭区间）。
                /// </summary>
                internal const string c_MinDotnetVersion = "8.0.127";

                /// <summary>
                /// dotnet 建议版本上限（闭区间）。
                /// </summary>
                internal const string c_MaxDotnetVersion = "10.0.203";

                /// <summary>
                /// 环境问题类型。
                /// </summary>
                public enum EnvironmentIssue
                {
                    /// <summary>
                    /// 无问题，环境就绪。
                    /// </summary>
                    None,

                    /// <summary>
                    /// 未找到 dotnet 可执行文件。
                    /// </summary>
                    DotnetNotFound,

                    /// <summary>
                    /// dotnet 版本低于建议下限。
                    /// </summary>
                    DotnetVersionTooLow,

                    /// <summary>
                    /// dotnet 版本高于建议上限。
                    /// </summary>
                    DotnetVersionTooHigh,

                    /// <summary>
                    /// dotnet 无法正常执行（进程失败/超时）。
                    /// </summary>
                    DotnetNotExecutable,

                    /// <summary>
                    /// 未找到 Luban.dll，UPM 包可能未安装。
                    /// </summary>
                    LubanDllNotFound,

                    /// <summary>已找到工具和宿主，但无法确认 Luban 启动。</summary>
                    LubanStartupFailed,
                }

                /// <summary>
                /// 环境检查结果（只读值类型）。
                /// </summary>
                public readonly struct EnvironmentCheckResult
                {
                    /// <summary>
                    /// 环境是否就绪。
                    /// </summary>
                    public readonly bool IsReady;

                    /// <summary>
                    /// dotnet 可执行文件路径（未找到时为 null）。
                    /// </summary>
                    public readonly string DotnetPath;

                    /// <summary>
                    /// dotnet 版本号字符串（如 "8.0.100"，失败时为 null）。
                    /// </summary>
                    public readonly string DotnetVersion;

                    /// <summary>
                    /// 错误信息（就绪时为 null）。
                    /// </summary>
                    public readonly string ErrorMessage;

                    /// <summary>
                    /// 环境问题类型。
                    /// </summary>
                    public readonly EnvironmentIssue Issue;

                    /// <summary>
                    /// dotnet 独立检查结果；即使 Luban.dll 同时缺失也不会被覆盖。
                    /// </summary>
                    public readonly EnvironmentIssue DotnetIssue;

                    /// <summary>
                    /// Luban.dll 是否存在。
                    /// </summary>
                    public readonly bool IsLubanDllReady;

                    /// <summary>SDK 版本与工具启动分开判断，直调 CLI 的路径只要求工具确实能启动。</summary>
                    public bool CanStartLuban => IsLubanDllReady && !string.IsNullOrEmpty(DotnetPath) &&
                        Issue != EnvironmentIssue.LubanStartupFailed && Issue != EnvironmentIssue.DotnetNotFound;

                    /// <summary>
                    /// 构造环境检查结果。
                    /// </summary>
                    /// <param name="isReady">是否就绪。</param>
                    /// <param name="dotnetPath">dotnet 路径。</param>
                    /// <param name="dotnetVersion">dotnet 版本。</param>
                    /// <param name="errorMessage">错误信息。</param>
                    /// <param name="issue">问题类型。</param>
                    public EnvironmentCheckResult(bool isReady, string dotnetPath, string dotnetVersion, string errorMessage, EnvironmentIssue issue)
                        : this(
                            isReady,
                            dotnetPath,
                            dotnetVersion,
                            errorMessage,
                            issue,
                            issue == EnvironmentIssue.LubanDllNotFound ? EnvironmentIssue.None : issue,
                            issue != EnvironmentIssue.LubanDllNotFound)
                    {
                    }

                    /// <summary>
                    /// 构造包含 dotnet 与 Luban.dll 独立状态的环境检查结果。
                    /// </summary>
                    public EnvironmentCheckResult(
                        bool isReady,
                        string dotnetPath,
                        string dotnetVersion,
                        string errorMessage,
                        EnvironmentIssue issue,
                        EnvironmentIssue dotnetIssue,
                        bool isLubanDllReady)
                    {
                        IsReady = isReady;
                        DotnetPath = dotnetPath;
                        DotnetVersion = dotnetVersion;
                        ErrorMessage = errorMessage;
                        Issue = issue;
                        DotnetIssue = dotnetIssue;
                        IsLubanDllReady = isLubanDllReady;
                    }
                }

                /// <summary>
                /// 静态构造方法，在编辑器启动后执行静默环境检测。
                /// </summary>
                static LubanChecker()
                {
                    // 延迟到首次 update 再检测，避免 InitializeOnLoad 阶段过早执行影响启动
                    EditorApplication.delayCall += RunSilentCheck;
                }

                /// <summary>
                /// 检查实际导出环境，供 Config 和通用导出流水线使用。
                /// </summary>
                /// <returns>环境检查结果。</returns>
                public static EnvironmentCheckResult Check() => CheckCurrent(out _);

                /// <summary>支持语言、协议和 Table 等直接调用也要使用已探测的宿主和工具路径。</summary>
                /// <param name="dotnetPath">本次实际检查的 dotnet 可执行文件。</param>
                /// <param name="dllPath">本次实际检查的 Luban.dll。</param>
                /// <returns>确认工具启动后才可使用这对路径。失败只记录原因，不从 CLI 打开窗口。</returns>
                internal static bool TryGetLaunchPaths(out string dotnetPath, out string dllPath)
                {
                    EnvironmentCheckResult result = CheckCurrent(out dllPath);
                    dotnetPath = result.DotnetPath;
                    if (result.CanStartLuban) return true;
                    Log.Error(LogTag.Editor, "Luban 导出前检查未通过：{0}", result.ErrorMessage);
                    return false;
                }

                /// <summary>同一批导出复用结果。工具或运行时配置变化时失效，系统运行时的外部变动由短有效期兜底。</summary>
                /// <param name="dllPath">当前注册包内的工具路径，缺失时为空。</param>
                /// <returns>同一对宿主和工具的实际结果或可复用的最近一次结果。</returns>
                private static EnvironmentCheckResult CheckCurrent(out string dllPath)
                {
                    dllPath = Luban.CliRunner.GetLubanDllPath();
                    string dotnetPath = Luban.CliRunner.ResolveDotnetPath();
                    string inputs = GetInputKey(dotnetPath, dllPath);
                    bool cached = SessionState.GetBool(c_SessionKeyReady + "_cached", false) &&
                                  SessionState.GetInt(c_SessionKeyCacheVersion, 0) == 3 &&
                                  SessionState.GetString(c_SessionKeyInputs, "") == inputs;
                    if (cached)
                    {
                        return ReadFromSession();
                    }

                    EnvironmentCheckResult result = CheckSdk(dotnetPath, dllPath != null);
                    if (dotnetPath != null && dllPath != null)
                    {
                        var probe = ProcessRunner.RunSync(dotnetPath, $"\"{dllPath}\" --version", c_ProbeTimeoutMs);
                        result = WithStartupCheck(result, probe);
                    }
                    WriteToSession(result, inputs);
                    return result;
                }

                /// <summary>用宿主、工具及相邻运行时配置的路径和写入时间构造当前分钟的缓存标识。</summary>
                private static string GetInputKey(string dotnetPath, string dllPath)
                {
                    // runtimeconfig.json 由 dotnet 自行读取，不按运行时列表猜测跨版本选择策略。
                    static long Stamp(string path) => string.IsNullOrEmpty(path) ? 0 : SIO.File.GetLastWriteTimeUtc(path).Ticks;
                    return $"{dotnetPath}|{Stamp(dotnetPath)}|{dllPath}|{Stamp(dllPath)}|" +
                           $"{Stamp(SIO.Path.ChangeExtension(dllPath, ".runtimeconfig.json"))}|" +
                           $"{System.Environment.GetEnvironmentVariable("DOTNET_ROLL_FORWARD")}|" +
                           $"{System.DateTime.UtcNow.Ticks / System.TimeSpan.TicksPerMinute}";
                }

                /// <summary>
                /// 强制重新检查（忽略缓存）。
                /// </summary>
                /// <returns>最新的环境检查结果。</returns>
                [EnvironmentCheck]
                public static EnvironmentCheckResult Recheck()
                {
                    SessionState.SetBool(c_SessionKeyReady + "_cached", false);
                    return Check();
                }

                /// <summary>
                /// 静默检测：结果不就绪时输出 Warning 日志，不弹窗。
                /// </summary>
                private static void RunSilentCheck()
                {
                    EnvironmentCheckResult result = Check();
                    if (!result.IsReady)
                    {
                        Log.Warning(LogTag.Editor, "Luban 环境提示：{0}\n请打开 Nova/Open Config → 环境检测 → Luban 环境检测。", result.ErrorMessage);
                    }
                }

                /// <summary>
                /// 只识别版本查询的有效输出。正式导出仍要求零退出码。
                /// </summary>
                /// <param name="sdk">同一宿主的 SDK 版本与工具文件检查结果。</param>
                /// <param name="probe">宿主实际启动 Luban 并查询版本的退出状态与输出。</param>
                /// <returns>成功时保留 SDK 判断，失败时将启动问题列为主因，并保留 SDK 独立状态。</returns>
                internal static EnvironmentCheckResult WithStartupCheck(EnvironmentCheckResult sdk, ProcessRunner.ProcessResult probe)
                {
                    // 当前 Luban 4.11.0 的 --version 把版本写入 stderr 并返回 1，普通参数错误也会返回 1。
                    string output = (probe.Stdout + "\n" + probe.Stderr).Trim();
                    if (!probe.TimedOut && (probe.ExitCode == 0 || probe.ExitCode == 1) &&
                        Regex.IsMatch(output, @"\ALuban \d+\.\d+\.\d+(?:[-+][\w.+-]+)?\z"))
                    {
                        return sdk;
                    }

                    string reason = probe.TimedOut ? "Luban 启动检测超时，请稍后重新检测。"
                        : output.Contains("Microsoft.NETCore.App") && output.Contains("framework_version=")
                            ? "当前 dotnet 未找到 Luban 所需的 .NET 运行时。请核对下方版本、架构和安装位置，使用兼容的导表环境后重新检测。"
                            : $"未能确认 Luban 启动（退出码 {probe.ExitCode}）。请检查工具包和运行时后重新检测。";
                    // 保留主机诊断中的实际架构、目标框架和已发现版本，避免把官网链接和冗长异常堆栈塞入面板。
                    int link = output.IndexOf("Learn more:", System.StringComparison.Ordinal);
                    if (link >= 0) output = output.Substring(0, link).TrimEnd();
                    if (output.Length > 800) output = output.Substring(0, 800) + "…";
                    string message = $"{reason}\ndotnet：{sdk.DotnetPath}\n{output}".TrimEnd();
                    return new EnvironmentCheckResult(false, sdk.DotnetPath, sdk.DotnetVersion, message,
                        EnvironmentIssue.LubanStartupFailed, sdk.DotnetIssue, sdk.IsLubanDllReady);
                }

                /// <summary>
                /// 执行宿主的 SDK 版本查询，独立保留建议区间与工具文件存在性。
                /// </summary>
                /// <param name="dotnetPath">导表宿主路径，未找到时为 null。</param>
                /// <param name="isLubanDllReady">当前已定位 Luban.dll 时为 true。</param>
                /// <returns>仅包含 SDK 和文件检测结果，尚需通过工具启动检测。</returns>
                private static EnvironmentCheckResult CheckSdk(string dotnetPath, bool isLubanDllReady)
                {
                    // 步骤 1：检测 dotnet 路径
                    if (dotnetPath == null)
                    {
                        return new EnvironmentCheckResult(false, null, null, $"未找到 dotnet 可执行文件，请安装 .NET SDK {c_MinDotnetVersion} ~ {c_MaxDotnetVersion}。", EnvironmentIssue.DotnetNotFound, EnvironmentIssue.DotnetNotFound, isLubanDllReady);
                    }

                    // 步骤 2：执行 dotnet --version 获取版本号
                    ProcessRunner.ProcessResult versionResult = ProcessRunner.RunSync(dotnetPath, "--version", c_ProbeTimeoutMs);
                    if (versionResult.TimedOut || !versionResult.Success)
                    {
                        string errMsg = versionResult.TimedOut
                            ? $"dotnet --version 执行超时。\n输出：\n{ProcessRunner.FormatOutput(versionResult)}"
                            : $"dotnet --version 执行失败（ExitCode={versionResult.ExitCode}）。\n输出：\n{ProcessRunner.FormatOutput(versionResult)}";
                        return new EnvironmentCheckResult(false, dotnetPath, null, errMsg, EnvironmentIssue.DotnetNotExecutable, EnvironmentIssue.DotnetNotExecutable, isLubanDllReady);
                    }

                    string versionStr = versionResult.Stdout.Trim();

                    // 步骤 3：解析版本并做区间校验
                    System.Version version = ParseVersion(versionStr);
                    if (version == null)
                    {
                        string errMsg = $"dotnet --version 输出无法解析为版本号（输出：{versionStr}）。";
                        return new EnvironmentCheckResult(false, dotnetPath, versionStr, errMsg, EnvironmentIssue.DotnetNotExecutable, EnvironmentIssue.DotnetNotExecutable, isLubanDllReady);
                    }

                    System.Version minVersion = System.Version.Parse(c_MinDotnetVersion);
                    System.Version maxVersion = System.Version.Parse(c_MaxDotnetVersion);
                    EnvironmentIssue dotnetIssue = EnvironmentIssue.None;
                    if (version < minVersion)
                    {
                        dotnetIssue = EnvironmentIssue.DotnetVersionTooLow;
                    }
                    else if (version > maxVersion)
                    {
                        dotnetIssue = EnvironmentIssue.DotnetVersionTooHigh;
                    }

                    return BuildCompletedCheckResult(dotnetPath, versionStr, dotnetIssue, isLubanDllReady);
                }

                /// <summary>
                /// 合并已完成的 dotnet 版本检查与 Luban.dll 检查。
                /// </summary>
                private static EnvironmentCheckResult BuildCompletedCheckResult(
                    string dotnetPath,
                    string versionStr,
                    EnvironmentIssue dotnetIssue,
                    bool isLubanDllReady)
                {
                    if (!isLubanDllReady)
                    {
                        return new EnvironmentCheckResult(false, dotnetPath, versionStr, "未找到 Luban.dll，请确认 com.solotopia.luban UPM 包已安装。", EnvironmentIssue.LubanDllNotFound, dotnetIssue, false);
                    }

                    if (dotnetIssue == EnvironmentIssue.DotnetVersionTooLow || dotnetIssue == EnvironmentIssue.DotnetVersionTooHigh)
                    {
                        string level = dotnetIssue == EnvironmentIssue.DotnetVersionTooLow ? "过低" : "过高";
                        string errMsg = $"dotnet 版本{level}（当前 {versionStr}，建议 {c_MinDotnetVersion} ~ {c_MaxDotnetVersion}）。";
                        return new EnvironmentCheckResult(false, dotnetPath, versionStr, errMsg, dotnetIssue, dotnetIssue, true);
                    }

                    return new EnvironmentCheckResult(true, dotnetPath, versionStr, null, EnvironmentIssue.None, EnvironmentIssue.None, true);
                }

                /// <summary>
                /// 将检查结果写入 SessionState 缓存。
                /// </summary>
                /// <param name="result">检查结果。</param>
                /// <param name="inputs">本次实际使用的宿主与工具标识。</param>
                private static void WriteToSession(EnvironmentCheckResult result, string inputs)
                {
                    SessionState.SetBool(c_SessionKeyReady, result.IsReady);
                    SessionState.SetString(c_SessionKeyDotnetPath, result.DotnetPath ?? "");
                    SessionState.SetString(c_SessionKeyDotnetVersion, result.DotnetVersion ?? "");
                    SessionState.SetString(c_SessionKeyErrorMessage, result.ErrorMessage ?? "");
                    SessionState.SetInt(c_SessionKeyIssue, (int)result.Issue);
                    SessionState.SetInt(c_SessionKeyDotnetIssue, (int)result.DotnetIssue);
                    SessionState.SetBool(c_SessionKeyLubanDllReady, result.IsLubanDllReady);
                    SessionState.SetString(c_SessionKeyInputs, inputs);
                    SessionState.SetInt(c_SessionKeyCacheVersion, 3);
                    SessionState.SetBool(c_SessionKeyReady + "_cached", true);
                }

                /// <summary>
                /// 从 SessionState 缓存读取检查结果。
                /// </summary>
                /// <returns>缓存的检查结果。</returns>
                private static EnvironmentCheckResult ReadFromSession()
                {
                    bool isReady = SessionState.GetBool(c_SessionKeyReady, false);
                    string dotnetPath = SessionState.GetString(c_SessionKeyDotnetPath, "");
                    string dotnetVersion = SessionState.GetString(c_SessionKeyDotnetVersion, "");
                    string errorMessage = SessionState.GetString(c_SessionKeyErrorMessage, "");
                    EnvironmentIssue issue = (EnvironmentIssue)SessionState.GetInt(c_SessionKeyIssue, 0);
                    EnvironmentIssue dotnetIssue = (EnvironmentIssue)SessionState.GetInt(c_SessionKeyDotnetIssue, (int)(issue == EnvironmentIssue.LubanDllNotFound ? EnvironmentIssue.None : issue));
                    bool isLubanDllReady = SessionState.GetBool(c_SessionKeyLubanDllReady, issue != EnvironmentIssue.LubanDllNotFound);
                    return new EnvironmentCheckResult(isReady, string.IsNullOrEmpty(dotnetPath) ? null : dotnetPath, string.IsNullOrEmpty(dotnetVersion) ? null : dotnetVersion, string.IsNullOrEmpty(errorMessage) ? null : errorMessage, issue, dotnetIssue, isLubanDllReady);
                }

                /// <summary>
                /// 解析版本字符串为 System.Version，解析失败返回 null。
                /// </summary>
                /// <param name="versionStr">版本字符串（如 "8.0.100" 或 "8.0.100-preview.1"）。</param>
                /// <returns>解析成功的 System.Version，失败时返回 null。</returns>
                private static System.Version ParseVersion(string versionStr)
                {
                    if (string.IsNullOrEmpty(versionStr))
                    {
                        return null;
                    }

                    // 剥离 preview/rc 后缀（"-" 之前的部分才是标准 semver 数字段）
                    int dashIndex = versionStr.IndexOf('-');
                    string cleanStr = dashIndex > 0 ? versionStr.Substring(0, dashIndex) : versionStr;
                    if (System.Version.TryParse(cleanStr, out System.Version result))
                    {
                        return result;
                    }

                    return null;
                }
            }
        }
    }
}
