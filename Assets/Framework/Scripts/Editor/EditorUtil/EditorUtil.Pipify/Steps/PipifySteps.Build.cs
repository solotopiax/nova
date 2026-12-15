/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  PipifySteps.Build.cs
 * author:    taoye
 * created:   2026/5/10
 * descrip:   Pipify 内置 Step 合集 —— 打包分组（1 个 Step）
 ***************************************************************/

using System;
using System.IO;
using Cysharp.Threading.Tasks;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;
using NovaFramework.Runtime;
using UnityEditor;
using UnityEditor.Build;
using UnityEditor.Build.Reporting;
using Path = System.IO.Path;

namespace NovaFramework.Editor
{
    /// <summary>
    /// Pipify 内置 Step 合集（partial）。
    /// 本文件收录打包分组的 1 个原子操作：一键打包 Player。
    /// 调用 EditorUtil.Build.BuildPackage，并为后续独立热更保存主包构建依据。
    /// </summary>
    internal static partial class PipifySteps
    {
        /// <summary>
        /// Step：按 PackageParams 执行 Unity Player 打包。
        /// 产物文件名由 BuildPackage 按固定格式自动生成，输出到 OutputFolderPath 指定的文件夹。
        /// 启用 HybridCLR 的工作区仅在构建成功且未取消后保存主包基线；打包或保存失败时中断流水线。
        /// </summary>
        /// <param name="ctx">Runner 下发的运行时上下文。</param>
        /// <param name="p">打包参数。</param>
        /// <returns>完成的 UniTask。</returns>
        [PipifyStep("build.package", "安装包|工程", "构建打包", ParamsType = typeof(PackageParams))]
        internal static UniTask RunPackage(PipifyContext ctx, PackageParams p)
        {
            if (ctx == null) throw new ArgumentNullException(nameof(ctx));
            if (p == null) throw new ArgumentNullException(nameof(p));
            ctx.BuildState.LatestArtifact = null;
            ctx.CancellationToken.ThrowIfCancellationRequested();
            EditorUtil.Config.ActivePlatform.RequireCurrent("[Pipify] Player 构建");
            p.Target = EditorUserBuildSettings.activeBuildTarget;
            ConfigRuntimeSO runtime = EditorUtil.Config.RuntimeProvider.GetCurrent();
            DevelopMode developMode = runtime != null ? runtime.DevelopMode : DevelopMode.Debug;
            if (runtime == null)
            {
                Log.Warning(LogTag.Editor, "[Pipify] 未找到激活 ConfigRuntimeSO，文件名开发模式段降级为 Debug，请先导出 Config。");
            }
            AndroidSigningSettingsSnapshot signingSnapshot = ApplyAndroidSigningSettings(p);
            try
            {
                string packageName = PlayerSettings.GetApplicationIdentifier(NamedBuildTarget.Android);
                // 导出的配置可能与窗口当前选择不同，必须与实际打包使用的配置一致。
                var baseline = HotUpdateBaseline.ForPlayer(runtime);
                BuildReport report = EditorUtil.Build.BuildPackage(
                    p.Target, p.OutputFolderPath, p.DevelopmentBuild,
                    p.BuildMode, p.BuildAppBundle, p.SplitApplicationBinary, developMode);
                // Build 的公共薄封装仍可能返回 Cancelled/Unknown；流水线只接受明确成功的报告。
                if (report == null || report.summary.result != BuildResult.Succeeded)
                    throw new InvalidOperationException("[Pipify] Player 构建未成功，已停止流水线，不记录上传产物。");
                ctx.CancellationToken.ThrowIfCancellationRequested();
                baseline?.Save(report.summary.platform, report.summary.options, report.summary.guid.ToString());
                ctx.BuildState.LatestArtifact = new PipifyBuildArtifact
                {
                    OutputPath = report.summary.outputPath,
                    Target = p.Target,
                    DevelopmentBuild = p.DevelopmentBuild,
                    PackageName = packageName
                };
                return UniTask.CompletedTask;
            }
            finally
            {
                RestoreAndroidSigningSettings(signingSnapshot);
            }
        }

        /// <summary>
        /// Pipify 主包与独立热更之间共享的编译依据。仅保存身份和实际开发开关，不保存签名、路径或上传凭据。
        /// </summary>
        internal sealed class HotUpdateBaseline
        {
            private readonly string m_Path;
            private readonly JObject m_Player;

            /// <summary>以工作区、目标平台和已导出的环境分开保存，避免不同渠道和测试包互相覆盖。</summary>
            internal HotUpdateBaseline(string root, string masterGuid, BuildTarget target, string channel,
                string mode, string applicationId, string version, string buildNumber, bool hybridEnabled)
            {
                m_Path = Path.Combine(root, masterGuid, $"{target}-{channel}-{mode}.json");
                m_Player = new JObject
                {
                    ["master"] = masterGuid, ["target"] = target.ToString(), ["channel"] = channel,
                    ["mode"] = mode, ["applicationId"] = applicationId, ["version"] = version,
                    ["buildNumber"] = buildNumber, ["hybridEnabled"] = hybridEnabled
                };
            }

            /// <summary>只为启用 HybridCLR 的持久化工作区留存依据，普通打包不新增配置或落盘要求。</summary>
            internal static HotUpdateBaseline ForPlayer(ConfigRuntimeSO runtime)
            {
                if (!global::HybridCLR.Editor.SettingsUtil.Enable ||
                    !EditorUtil.Config.WorkspaceActive.TryGetPersistedConfigMaster(out _, out string masterGuid, out _, out _))
                    return null;
                return Capture(masterGuid, runtime);
            }

            /// <summary>冻结当前工作区和主包版本。渠道与环境取已导出配置，不用环境名推断 Unity 开发开关。</summary>
            internal static HotUpdateBaseline Capture(string masterGuid, ConfigRuntimeSO runtime)
            {
                BuildTarget target = EditorUserBuildSettings.activeBuildTarget;
                string number = target == BuildTarget.Android
                    ? PlayerSettings.Android.bundleVersionCode.ToString(System.Globalization.CultureInfo.InvariantCulture)
                    : target == BuildTarget.iOS ? PlayerSettings.iOS.buildNumber : string.Empty;
                return new HotUpdateBaseline(
                    Path.Combine(Path.GetDirectoryName(UnityEngine.Application.dataPath), "Library/Nova/Pipify/PlayerBaselines"),
                    masterGuid, target, runtime == null ? "None" : runtime.Channel.ToString(),
                    runtime == null ? "None" : runtime.DevelopMode.ToString(), PlayerSettings.applicationIdentifier,
                    PlayerSettings.bundleVersion, number, global::HybridCLR.Editor.SettingsUtil.Enable);
            }

            /// <summary>按成功构建报告的真实开发选项写入。先写同目录临时文件，防止留下半份 JSON。</summary>
            internal void Save(BuildTarget target, BuildOptions options, string reportGuid)
            {
                if ((string)m_Player["target"] != target.ToString() || string.IsNullOrWhiteSpace(reportGuid))
                    throw new InvalidOperationException("[Pipify] 实际主包平台或构建标识异常，无法记录热更基线。");
                var record = new JObject
                {
                    ["player"] = m_Player, ["reportGuid"] = reportGuid,
                    ["developmentBuild"] = (options & BuildOptions.Development) != 0
                };
                Directory.CreateDirectory(Path.GetDirectoryName(m_Path));
                string temp = m_Path + "." + Guid.NewGuid().ToString("N") + ".tmp";
                try
                {
                    File.WriteAllText(temp, record.ToString(Formatting.Indented));
                    if (File.Exists(m_Path)) File.Replace(temp, m_Path, null);
                    else File.Move(temp, m_Path);
                    Log.Debug(LogTag.Editor, "[Pipify] 主包基线已保存：{0}，构建标识 {1}", m_Path, reportGuid);
                }
                finally
                {
                    if (File.Exists(temp)) File.Delete(temp);
                }
            }

            /// <summary>独立热更只接受相同主包、相同开发开关；开始编译后也不能临时切换目标主包。</summary>
            internal string RequireMatch(bool development, string expectedReport)
            {
                const string recover = "请从目标主包的构建存档恢复基线，或通过 Pipify 完整构建并使用新主包后再制作热更。";
                if (!File.Exists(m_Path))
                    throw new InvalidOperationException($"[Pipify] 缺少独立热更所需的主包记录。{recover} 文件位置 {m_Path}");
                JObject record;
                try
                {
                    record = JObject.Parse(File.ReadAllText(m_Path));
                }
                catch (JsonException error)
                {
                    throw new InvalidOperationException($"[Pipify] 主包记录损坏。{recover} 文件位置 {m_Path}", error);
                }

                string report = record["reportGuid"]?.Type == JTokenType.String ? (string)record["reportGuid"] : null;
                if (string.IsNullOrWhiteSpace(report) || (expectedReport != null && expectedReport != report) ||
                    record["developmentBuild"]?.Type != JTokenType.Boolean ||
                    !JToken.DeepEquals(m_Player, record["player"]) || !(bool)m_Player["hybridEnabled"] ||
                    string.IsNullOrWhiteSpace((string)m_Player["applicationId"]) ||
                    string.IsNullOrWhiteSpace((string)m_Player["version"]))
                    throw new InvalidOperationException(
                        $"[Pipify] 热更与目标主包不匹配。请核对工作区、平台、应用标识、版本及构建号、渠道、环境和 HybridCLR。{recover} 文件位置 {m_Path}");

                bool required = (bool)record["developmentBuild"];
                if (required != development)
                    throw new InvalidOperationException(
                        $"[Pipify] 主包 {report} 的 Development Build 为 {required}，当前热更为 {development}。" +
                        $"请在 Unity Build Profiles 中{(required ? "勾选" : "取消勾选")} Development Build，按主包配置重新生成热更 DLL，并核对配套的 AOT 补充元数据。");
                return report;
            }
        }

        private static AndroidSigningSettingsSnapshot ApplyAndroidSigningSettings(PackageParams p)
        {
            if (p == null || p.Target != BuildTarget.Android || !p.UseAndroidKeystore)
            {
                return null;
            }

            ValidateAndroidSigningSettings(p);

            AndroidSigningSettingsSnapshot snapshot = new AndroidSigningSettingsSnapshot
            {
                UseCustomKeystore = PlayerSettings.Android.useCustomKeystore,
                KeystoreName = PlayerSettings.Android.keystoreName,
                KeystorePass = PlayerSettings.Android.keystorePass,
                KeyaliasName = PlayerSettings.Android.keyaliasName,
                KeyaliasPass = PlayerSettings.Android.keyaliasPass
            };

            PlayerSettings.Android.useCustomKeystore = true;
            PlayerSettings.Android.keystoreName = p.AndroidKeystorePath;
            PlayerSettings.Android.keystorePass = p.AndroidKeystorePass;
            PlayerSettings.Android.keyaliasName = p.AndroidKeyalias;
            PlayerSettings.Android.keyaliasPass = p.AndroidKeyaliasPass;
            return snapshot;
        }

        private static void RestoreAndroidSigningSettings(AndroidSigningSettingsSnapshot snapshot)
        {
            if (snapshot == null)
            {
                return;
            }

            PlayerSettings.Android.useCustomKeystore = snapshot.UseCustomKeystore;
            PlayerSettings.Android.keystoreName = snapshot.KeystoreName;
            PlayerSettings.Android.keystorePass = snapshot.KeystorePass;
            PlayerSettings.Android.keyaliasName = snapshot.KeyaliasName;
            PlayerSettings.Android.keyaliasPass = snapshot.KeyaliasPass;
        }

        private static void ValidateAndroidSigningSettings(PackageParams p)
        {
            if (string.IsNullOrWhiteSpace(p.AndroidKeystorePath))
            {
                throw new InvalidOperationException("[Pipify] 启用 UseAndroidKeystore 时必须填写 Android keystore 路径。");
            }
            if (string.IsNullOrWhiteSpace(p.AndroidKeystorePass))
            {
                throw new InvalidOperationException("[Pipify] 启用 UseAndroidKeystore 时必须填写 Android keystore 密码。");
            }
            if (string.IsNullOrWhiteSpace(p.AndroidKeyalias))
            {
                throw new InvalidOperationException("[Pipify] 启用 UseAndroidKeystore 时必须填写 Android key alias 名称。");
            }
            if (string.IsNullOrWhiteSpace(p.AndroidKeyaliasPass))
            {
                throw new InvalidOperationException("[Pipify] 启用 UseAndroidKeystore 时必须填写 Android key alias 密码。");
            }
        }

        private sealed class AndroidSigningSettingsSnapshot
        {
            public bool UseCustomKeystore;
            public string KeystoreName;
            public string KeystorePass;
            public string KeyaliasName;
            public string KeyaliasPass;
        }
    }
}
