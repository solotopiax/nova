/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  EditorUtil.ProcessRunner.cs
 * author:    taoye
 * created:   2026/4/24
 * descrip:   统一外部进程调用器
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using Log = NovaFramework.Runtime.Log;
using LogTag = NovaFramework.Runtime.LogTag;

namespace NovaFramework.Editor
{
    public static partial class EditorUtil
    {
        /// <summary>
        /// 统一外部进程调用器。
        /// 同步命令在调用线程限时收集输出，异步命令沿用逐行回调。
        /// </summary>
        public static class ProcessRunner
        {
            /// <summary>
            /// 默认超时时间（毫秒）。
            /// </summary>
            private const int c_DefaultTimeoutMs = 120000;

            /// <summary>在 Windows 和 macOS 上完整传递包含空格的工程目录。</summary>
            internal static string QuoteArgument(string value)
            {
                return "\"" + System.Text.RegularExpressions.Regex.Replace(value, "(\\\\*)(\"|$)",
                    match => match.Groups[1].Value + match.Groups[1].Value +
                        (match.Groups[2].Value == "\"" ? "\\\"" : "")) + "\"";
            }

            /// <summary>通过仓库已有进程工具在目标工程执行固定的 Git 查询。</summary>
            internal static ProcessResult RunProjectGit(string project, string arguments, CancellationToken cancellation,
                int timeoutMs = 1000)
            {
                string command = $"--no-optional-locks -C {QuoteArgument(project)} {arguments}";
                var result = RunCancellable("git", command, timeoutMs, cancellation);
                if (result.ExitCode != -1 || result.TimedOut) return result;
                // 从桌面启动的 Unity 可能未继承终端 PATH。账本检查与署名读取使用同一套 Git。
                foreach (string path in GitFallbackPaths(Path.DirectorySeparatorChar == '\\', System.Environment.GetEnvironmentVariable))
                {
                    if (!File.Exists(path)) continue;
                    result = RunCancellable(path, command, timeoutMs, cancellation);
                    if (result.ExitCode != -1 || result.TimedOut) break;
                }
                return result;
            }

            /// <summary>桌面启动环境中可定位的常见 Git 安装位置。仅使用绝对目录。</summary>
            internal static IEnumerable<string> GitFallbackPaths(bool windows, Func<string, string> environment)
            {
                if (!windows)
                    return new[] { "/opt/homebrew/bin/git", "/usr/local/bin/git", "/usr/bin/git" };

                return new[] { "ProgramW6432", "ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA" }
                    .Select(key =>
                    {
                        string root = environment(key);
                        if (string.IsNullOrEmpty(root) || !Path.IsPathRooted(root)) return null;
                        return key == "LOCALAPPDATA" ? Path.Combine(root, "Programs", "Git", "cmd", "git.exe")
                            : Path.Combine(root, "Git", "cmd", "git.exe");
                    }).Where(path => path != null).Distinct(StringComparer.OrdinalIgnoreCase);
            }

            /// <summary>读取未经展示处理的项目 Git 署名。用 NUL 终止，保留名称的空白，不读取邮箱。</summary>
            internal static string ReadExactGitUserName(string project, CancellationToken cancellation)
            {
                var result = RunProjectGit(project, "config --null --get user.name", cancellation, timeoutMs: 1000);
                // 管道按平台为尾行补换行符。只剥掉 NUL 后的换行，不裁剪署名本身。
                string suffix = "\0" + System.Environment.NewLine;
                return result.Success && result.Stdout.EndsWith(suffix, StringComparison.Ordinal)
                    ? result.Stdout.Substring(0, result.Stdout.Length - suffix.Length) : null;
            }

            /// <summary>
            /// 同步执行命令，进程退出及标准输出、错误输出读完共用一个时限。
            /// 超时时尝试终止直接子进程，保留已读取的输出。
            /// </summary>
            /// <param name="fileName">可执行文件路径。</param>
            /// <param name="arguments">命令行参数。</param>
            /// <param name="timeoutMs">毫秒，默认 120 秒，-1 表示调用方明确要求无限等待。</param>
            /// <returns>两个输出流均已结束才采用实际退出码。</returns>
            public static ProcessResult RunSync(string fileName, string arguments, int timeoutMs = c_DefaultTimeoutMs)
                => RunCancellable(fileName, arguments, timeoutMs, CancellationToken.None);

            /// <summary>为后台采集绑定取消信号。需要通过启动器执行的探针可在中止时一并清理后代。</summary>
            internal static ProcessResult RunCancellable(string fileName, string arguments, int timeoutMs,
                CancellationToken cancellation, bool killTree = false)
            {
                var startInfo = new ProcessStartInfo
                {
                    FileName = fileName,
                    Arguments = arguments,
                    UseShellExecute = false,
                    RedirectStandardOutput = true,
                    RedirectStandardError = true,
                    CreateNoWindow = true,
                    StandardOutputEncoding = Encoding.UTF8,
                    StandardErrorEncoding = Encoding.UTF8,
                };
                return RunRedirected(startInfo, timeoutMs, cancellation, killTree, int.MaxValue, out _);
            }

            /// <summary>
            /// 在调用线程交替读取两个管道。只读就绪数据，不创建 Mono 异步读取器，
            /// 避免重载时 WaitForExit 和 Dispose 依赖旧域中的线程池回调。
            /// </summary>
            /// <param name="startInfo">已配置好输出重定向的命令，重定向的标准输入启动后立即关闭。</param>
            /// <param name="timeoutMs">进程与两条管道共享的等待时限，单位毫秒。</param>
            /// <param name="cancellation">只在执行线程处理取消，发出取消的一方无需等待进程退出。</param>
            /// <param name="killTree">中止时是否尝试终止仍在运行的根进程及其后代。</param>
            /// <param name="outputLimit">每条流允许保留的最大字符数，超出部分继续读取并丢弃。</param>
            /// <param name="truncated">输出是否超限或未读完。</param>
            internal static ProcessResult RunRedirected(ProcessStartInfo startInfo, int timeoutMs,
                CancellationToken cancellation, bool killTree, int outputLimit, out bool truncated)
            {
                truncated = false;
                try
                {
                    cancellation.ThrowIfCancellationRequested();
                    if (timeoutMs < Timeout.Infinite) throw new ArgumentOutOfRangeException(nameof(timeoutMs));
                    var timer = Stopwatch.StartNew();
                    using Process process = Process.Start(startInfo);
                    if (process == null) return new ProcessResult(-1, string.Empty, "进程启动返回 null。", true);
                    bool completed = false;
                    try
                    {
                        using var output = process.StandardOutput;
                        using var error = process.StandardError;
                        if (startInfo.RedirectStandardInput) process.StandardInput.Close();
                        var stdout = new PipeOutput(output, outputLimit);
                        var stderr = new PipeOutput(error, outputLimit);
                        byte[] bytes = new byte[8192];
                        char[] chars = new char[Encoding.UTF8.GetMaxCharCount(bytes.Length)];
                        while (true)
                        {
                            cancellation.ThrowIfCancellationRequested();
                            // 两路每次各取一块，持续输出也不能饿死另一路或跳过时限检查。
                            bool read = stdout.ReadAvailable(bytes, chars) | stderr.ReadAvailable(bytes, chars);
                            if (stdout.Closed && stderr.Closed && process.HasExited)
                            {
                                completed = true;
                                break;
                            }
                            long remaining = timeoutMs == Timeout.Infinite ? long.MaxValue : timeoutMs - timer.ElapsedMilliseconds;
                            if (remaining <= 0) break;
                            if (!read) Thread.Sleep((int)Math.Min(10, remaining));
                        }
                        cancellation.ThrowIfCancellationRequested();
                        string outputText = stdout.Text();
                        string errorText = stderr.Text();
                        truncated = !completed || stdout.Truncated || stderr.Truncated;
                        return new ProcessResult(completed ? process.ExitCode : -1, outputText, errorText, !completed);
                    }
                    finally
                    {
                        // 域卸载也可能直接中断工作线程。清理不依赖续体、主线程或输出结束事件。
                        if (!completed) StopProcess(process, killTree);
                    }
                }
                catch (OperationCanceledException) { throw; }
                catch (Exception e)
                {
                    return new ProcessResult(-1, string.Empty, e.Message, false);
                }
            }

            /// <summary>每条管道只有当前线程读取，按块解码，保留跨块的 UTF-8 字符及末行。</summary>
            private sealed class PipeOutput
            {
                private readonly FileStream m_Stream;
                private readonly int m_Limit;
                private readonly Decoder m_Decoder = Encoding.UTF8.GetDecoder();
                private readonly StringBuilder m_Text = new();
                public bool Closed { get; private set; }
                public bool Truncated { get; private set; }

                /// <summary>借用进程的标准流，由外层执行方法统一释放。</summary>
                public PipeOutput(StreamReader reader, int limit)
                {
                    m_Stream = (FileStream)reader.BaseStream;
                    m_Limit = limit;
                }

                /// <summary>有数据时最多读一个缓冲区，管道暂时为空时立即返回，写端关闭时刷新解码器。</summary>
                public bool ReadAvailable(byte[] bytes, char[] chars)
                {
                    if (Closed) return false;
                    var handle = m_Stream.SafeFileHandle;
                    if (Path.DirectorySeparatorChar == '\\')
                    {
                        if (PeekNamedPipe(handle, IntPtr.Zero, 0, IntPtr.Zero, out uint available, IntPtr.Zero))
                        {
                            if (available == 0) return false;
                        }
                        else
                        {
                            int code = Marshal.GetLastWin32Error();
                            if (code != 109) throw new System.ComponentModel.Win32Exception(code); // ERROR_BROKEN_PIPE
                            Closed = true;
                        }
                    }
                    else
                    {
                        // POLLIN 或写端关闭都要读，直到缓冲区中的最后一批字节取完。
                        var descriptor = new PollDescriptor { File = handle.DangerousGetHandle().ToInt32(), Events = 1 };
                        int ready = Poll(ref descriptor, (UIntPtr)1, 0);
                        if (ready < 0)
                        {
                            int code = Marshal.GetLastWin32Error();
                            if (code == 4) return false; // EINTR，下一轮先检查取消与超时。
                            throw new IOException($"输出管道检查失败（{code}）。");
                        }
                        if (ready == 0) return false;
                    }
                    int count = Closed ? 0 : m_Stream.Read(bytes, 0, bytes.Length);
                    Closed = count == 0;
                    int length = m_Decoder.GetChars(bytes, 0, count, chars, 0, Closed);
                    int keep = Math.Min(length, m_Limit - m_Text.Length);
                    m_Text.Append(chars, 0, keep);
                    if (keep < length) Truncated = true;
                    return count != 0;
                }

                /// <summary>延续原有按行收集的换行约定，包括没有换行符的尾行。</summary>
                public string Text()
                {
                    string value = m_Text.ToString().Replace("\r\n", "\n").Replace('\r', '\n');
                    if (value.Length > 0 && !value.EndsWith("\n", StringComparison.Ordinal)) value += "\n";
                    if (System.Environment.NewLine != "\n") value = value.Replace("\n", System.Environment.NewLine);
                    if (value.Length <= m_Limit) return value;
                    Truncated = true;
                    return value.Substring(0, m_Limit);
                }
            }

            [StructLayout(LayoutKind.Sequential)]
            private struct PollDescriptor
            {
                public int File;
                public short Events;
                public short ReturnedEvents;
            }

            /// <summary>在 macOS 和 Linux 检查单条管道，零超时仅查询当前可读状态。</summary>
            [DllImport("libc", EntryPoint = "poll", SetLastError = true)]
            private static extern int Poll(ref PollDescriptor descriptor, UIntPtr count, int timeout);

            /// <summary>在 Windows 查询匿名管道已经可读的字节数，不发起挂起的异步读取。</summary>
            [DllImport("kernel32.dll", SetLastError = true)]
            private static extern bool PeekNamedPipe(Microsoft.Win32.SafeHandles.SafeFileHandle pipe, IntPtr buffer,
                uint bufferSize, IntPtr bytesRead, out uint available, IntPtr remaining);

            /// <summary>中止未完成的命令，可选清理后代，兼容 Unity Mono 未提供 Kill(bool) 的运行时。</summary>
            /// <param name="process">本工具启动且尚未释放的根进程。</param>
            /// <param name="killTree">是否尝试连同后代一起终止。</param>
            private static void StopProcess(Process process, bool killTree)
            {
                try
                {
                    if (process.HasExited) return;
                    if (!killTree) return;
                    var killWithChildren = typeof(Process).GetMethod("Kill", new[] { typeof(bool) });
                    if (killWithChildren != null)
                    {
                        try { killWithChildren.Invoke(process, new object[] { true }); return; }
                        catch (Exception) { }
                    }
                    if (Path.DirectorySeparatorChar == '\\')
                    {
                        string systemDirectory = System.Environment.GetFolderPath(System.Environment.SpecialFolder.System);
                        using var killer = Process.Start(new ProcessStartInfo
                        {
                            FileName = Path.Combine(systemDirectory, "taskkill.exe"),
                            Arguments = "/PID " + process.Id.ToString(System.Globalization.CultureInfo.InvariantCulture) + " /T /F",
                            UseShellExecute = false,
                            CreateNoWindow = true,
                        });
                        if (killer != null && !killer.WaitForExit(2000)) killer.Kill();
                    }
                    else
                    {
                        KillUnixChildren(process.Id);
                    }
                }
                catch (Exception) { /* 平台不支持进程树或命令已退出时仍尝试终止根进程。 */ }
                finally
                {
                    try { if (!process.HasExited) process.Kill(); }
                    catch (Exception) { /* 进程可能已退出或失去访问权限。 */ }
                }
            }

            /// <summary>用系统进程父子表结束命令的 Unix 后代，避免安装脚本退出后下载器继续运行。</summary>
            /// <param name="parentId">本工具直接启动的安装根进程编号。</param>
            private static void KillUnixChildren(int parentId)
            {
                try
                {
                    var listing = RunSync(File.Exists("/bin/ps") ? "/bin/ps" : "/usr/bin/ps", "-axo pid=,ppid=", 1000);
                    if (!listing.Success) return;
                    var children = new Dictionary<int, List<int>>();
                    foreach (string line in listing.Stdout.Split('\n'))
                    {
                        string[] columns = line.Split((char[])null, StringSplitOptions.RemoveEmptyEntries);
                        if (columns.Length != 2 || !int.TryParse(columns[0], out int pid) || !int.TryParse(columns[1], out int ppid)) continue;
                        if (!children.TryGetValue(ppid, out List<int> group)) children.Add(ppid, group = new List<int>());
                        group.Add(pid);
                    }
                    var descendants = new List<int> { parentId };
                    for (int index = 0; index < descendants.Count && index < 10000; index++)
                    {
                        if (children.TryGetValue(descendants[index], out List<int> group)) descendants.AddRange(group.Where(pid => !descendants.Contains(pid)));
                    }
                    for (int index = descendants.Count - 1; index > 0; index--)
                    {
                        try { using Process child = Process.GetProcessById(descendants[index]); if (!child.HasExited) child.Kill(); }
                        catch (Exception) { }
                    }
                }
                catch (Exception) { }
            }

            /// <summary>
            /// 启动外部进程（非阻塞），输出实时流式重定向到指定回调。
            /// 进程退出后自动 Dispose。
            /// </summary>
            /// <param name="fileName">可执行文件路径。</param>
            /// <param name="arguments">命令行参数。</param>
            /// <param name="onStdout">标准输出回调（每行一次，可选）。</param>
            /// <param name="onStderr">标准错误回调（每行一次，可选）。</param>
            /// <param name="workingDirectory">工作目录（可选）。</param>
            /// <returns>启动成功返回 true。</returns>
            public static bool RunAsync(string fileName, string arguments, Action<string> onStdout = null, Action<string> onStderr = null, string workingDirectory = null)
            {
                try
                {
                    ProcessStartInfo startInfo = new ProcessStartInfo
                    {
                        FileName = fileName,
                        Arguments = arguments,
                        UseShellExecute = false,
                        RedirectStandardOutput = true,
                        RedirectStandardError = true,
                        CreateNoWindow = true,
                    };

                    if (!string.IsNullOrEmpty(workingDirectory))
                    {
                        startInfo.WorkingDirectory = workingDirectory;
                    }

                    Process process = Process.Start(startInfo);
                    if (process == null)
                    {
                        return false;
                    }

                    process.EnableRaisingEvents = true;
                    process.OutputDataReceived += (_, e) => { if (e.Data != null) { onStdout?.Invoke(e.Data); } };
                    process.ErrorDataReceived += (_, e) => { if (e.Data != null) { onStderr?.Invoke(e.Data); } };
                    process.Exited += (sender, _) =>
                    {
                        // WaitForExit() 确保异步 OutputDataReceived/ErrorDataReceived 回调全部排干后再 Dispose，
                        // 避免丢失最后几行输出或触发 ObjectDisposedException。
                        Process p = (Process)sender;
                        p.WaitForExit();
                        p.Dispose();
                    };
                    process.BeginOutputReadLine();
                    process.BeginErrorReadLine();
                    return true;
                }
                catch (Exception e)
                {
                    Log.Warning(LogTag.Editor, "ProcessRunner.RunAsync 启动失败: {0}", e.Message);
                    return false;
                }
            }

            /// <summary>
            /// 拼接进程输出诊断文本：合并 stdout 与 stderr，去除多余空白，便于失败时一次性输出可定位的现场。
            /// <para>许多 CLI（如 Luban）将错误信息打到 stdout 而非 stderr，仅看 stderr 会丢掉根因。</para>
            /// </summary>
            /// <param name="result">进程执行结果。</param>
            /// <returns>合并后的诊断文本，全为空时返回 "(no output)"。</returns>
            public static string FormatOutput(ProcessResult result)
            {
                string stdout = (result.Stdout ?? string.Empty).TrimEnd('\r', '\n');
                string stderr = (result.Stderr ?? string.Empty).TrimEnd('\r', '\n');

                bool hasStdout = !string.IsNullOrEmpty(stdout);
                bool hasStderr = !string.IsNullOrEmpty(stderr);
                if (!hasStdout && !hasStderr)
                {
                    return "(no output)";
                }

                StringBuilder sb = new StringBuilder();
                if (hasStdout)
                {
                    sb.Append("[stdout]").Append('\n').Append(stdout);
                }
                if (hasStderr)
                {
                    if (sb.Length > 0)
                    {
                        sb.Append('\n');
                    }
                    sb.Append("[stderr]").Append('\n').Append(stderr);
                }

                return sb.ToString();
            }

            /// <summary>
            /// 外部进程执行结果。
            /// </summary>
            public readonly struct ProcessResult
            {
                /// <summary>
                /// 进程退出码。
                /// </summary>
                public int ExitCode { get; }

                /// <summary>
                /// 标准输出内容。
                /// </summary>
                public string Stdout { get; }

                /// <summary>
                /// 标准错误内容。
                /// </summary>
                public string Stderr { get; }

                /// <summary>
                /// 是否因超时而终止。
                /// </summary>
                public bool TimedOut { get; }

                /// <summary>
                /// 是否执行成功（退出码为 0 且未超时）。
                /// </summary>
                public bool Success => ExitCode == 0 && !TimedOut;

                /// <summary>
                /// 构造进程执行结果。
                /// </summary>
                /// <param name="exitCode">退出码。</param>
                /// <param name="stdout">标准输出。</param>
                /// <param name="stderr">标准错误。</param>
                /// <param name="timedOut">是否超时。</param>
                public ProcessResult(int exitCode, string stdout, string stderr, bool timedOut)
                {
                    ExitCode = exitCode;
                    Stdout = stdout ?? string.Empty;
                    Stderr = stderr ?? string.Empty;
                    TimedOut = timedOut;
                }
            }
        }
    }
}
