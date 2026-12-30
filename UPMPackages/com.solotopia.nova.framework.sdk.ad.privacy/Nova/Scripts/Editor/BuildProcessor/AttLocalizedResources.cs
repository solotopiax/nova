/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  AttLocalizedResources.cs
 * author:    Solotopia
 * created:   2026/12/15
 * descrip:   生成并维护应用主包的 ATT 本地化资源
 ***************************************************************/

using System;
using System.IO;
using System.Linq;
using System.Text;

namespace NovaFramework.SDK.AdPrivacy.Editor
{
    /// <summary>
    /// 管理本包专属的语言目录。先检查所有目标，再写入文件和更新工程引用。
    /// </summary>
    internal static class AttLocalizedResources
    {
        /// <summary>
        /// 仅在导出的 Xcode 工程内维护该目录，与项目自有资源分开。
        /// </summary>
        private const string c_Folder = "NovaAdPrivacy";

        /// <summary>
        /// iOS 识别的权限用途说明资源名。
        /// </summary>
        private const string c_FileName = "InfoPlist.strings";

        /// <summary>
        /// 用于识别本包生成的单键文件，禁止覆盖手工添加的其他权限。
        /// </summary>
        private const string c_Header = "/* Nova AdPrivacy ATT */";

        /// <summary>
        /// 在当前构建目录同步启用的语言，关闭时只清理本包之前生成的资源。
        /// </summary>
        /// <param name="buildPath">Unity 导出的 Xcode 根目录。</param>
        /// <param name="settings">已导出的翻译配置，未启用隐私包时传入 null。</param>
        /// <param name="fallback">本次构建使用的主应用默认跟踪用途说明。</param>
        /// <param name="setResource">接收相对语言目录及是否加入应用主目标。</param>
        internal static void Sync(string buildPath, AttLocalizationSettings settings, string fallback, Action<string, bool> setResource)
        {
            // 将正式配置与开关同时纳入判断，禁用时不能使用旧翻译。
            bool enabled = settings?.Enabled == true;
            if (enabled && string.IsNullOrWhiteSpace(fallback))
                throw new InvalidDataException("请在「SDK 配置 → 广告隐私授权」填写 ATT 默认用途说明并重新导出。");
            if (enabled && !settings.Texts.Values.Any(text => !string.IsNullOrWhiteSpace(text)))
                throw new InvalidDataException("ATT 多语言已开启，请至少填写一种语言或关闭开关。");

            // 老包未使用本目录时，关闭开关不改变任何 Xcode 资源。
            string root = Path.Combine(buildPath, c_Folder);
            if (!enabled && !Directory.Exists(root)) return;
            RejectLink(root);
            foreach (var language in AttLocalizationSettings.Languages)
            {
                // 目录名来自本包固定的语言表，不使用配置输入拼接路径。
                string directory = Path.Combine(root, language.Code + ".lproj");
                RejectLink(directory);
                CheckOwnership(directory);
                if (enabled && !string.IsNullOrWhiteSpace(settings.Texts[language.Code]))
                    CheckExistingResources(buildPath, language.Code);
            }

            foreach (var language in AttLocalizationSettings.Languages)
            {
                // Xcode 工程路径始终使用正斜杠。
                string relative = $"{c_Folder}/{language.Code}.lproj";
                // 此目录作为整体被复制到主应用的资源中。
                string directory = Path.Combine(buildPath, relative);
                // 当前语言唯一的生成文件。
                string path = Path.Combine(directory, c_FileName);
                // 留空表示本语言由系统选择其他可用翻译或默认说明。
                string text = enabled ? settings.Texts[language.Code]?.Trim() : null;
                if (string.IsNullOrEmpty(text))
                {
                    setResource(relative, false);
                    if (File.Exists(path)) File.Delete(path);
                    if (Directory.Exists(directory)) Directory.Delete(directory, false);
                    continue;
                }

                Directory.CreateDirectory(directory);
                // 按 Apple strings 语法转义，保留中文、日文和韩文的原始字符。
                string escaped = text.Replace("\\", "\\\\").Replace("\"", "\\\"")
                    .Replace("\r", "\\r").Replace("\n", "\\n").Replace("\t", "\\t");
                File.WriteAllText(path, $"{c_Header}\n\"{AttLocalizationSettings.UsageKey}\" = \"{escaped}\";\n", new UTF8Encoding(false));
                setResource(relative, true);
            }
        }

        /// <summary>
        /// 拒绝通过已有链接修改构建目录外的文件。
        /// </summary>
        /// <param name="path">即将检查或写入的本包目录或文件。</param>
        private static void RejectLink(string path)
        {
            if ((Directory.Exists(path) || File.Exists(path)) && (File.GetAttributes(path) & FileAttributes.ReparsePoint) != 0)
                throw new InvalidDataException($"ATT 资源路径指向链接，已停止写入：{path}");
        }

        /// <summary>
        /// 仅接受空目录或本包生成的单条 ATT 说明，防止追加构建覆盖项目资源。
        /// </summary>
        /// <param name="directory">本包某语言的资源目录。</param>
        private static void CheckOwnership(string directory)
        {
            if (!Directory.Exists(directory)) return;
            // 苹果的本地化目录会整体进入应用，不能混入其他文件。
            string path = Path.Combine(directory, c_FileName);
            if (Directory.EnumerateFileSystemEntries(directory).Any(entry => Path.GetFileName(entry) != c_FileName || Directory.Exists(entry)))
                throw new InvalidDataException($"ATT 专用目录存在其他资源，请先迁移项目文件：{directory}");
            RejectLink(path);
            if (!File.Exists(path)) return;
            // 对修改过的文件保留原件，并明确提醒项目选择唯一来源。
            string[] lines = File.ReadAllLines(path);
            if (lines.Length != 2 || lines[0] != c_Header ||
                !System.Text.RegularExpressions.Regex.IsMatch(lines[1], "^\"NSUserTrackingUsageDescription\" = \"(?:[^\"\\\\]|\\\\.)*\";$"))
                throw new InvalidDataException($"ATT 语言文件包含项目自有内容，未覆盖：{path}");
        }

        /// <summary>
        /// 避免项目或其他插件为同一语言重复打包 InfoPlist.strings，不修改外部文件。
        /// </summary>
        /// <param name="buildPath">Xcode 导出目录。</param>
        /// <param name="code">当前要生成的语言代码。</param>
        private static void CheckExistingResources(string buildPath, string code)
        {
            // 限定应用常用资源位置，不扫描 Pods、框架包和测试目标。
            foreach (string folder in new[] { "", "Resources", "Unity-iPhone", "AppLovinMAXResources" })
            {
                // 应用已有的本地化表或字符串目录必须由项目统一管理。
                string root = Path.Combine(buildPath, folder);
                if (File.Exists(Path.Combine(root, code + ".lproj", c_FileName)) || File.Exists(Path.Combine(root, "InfoPlist.xcstrings")))
                    throw new InvalidDataException($"应用已有 {code} 的 InfoPlist 本地化资源（{root}），请清空对应翻译或关闭 ATT 多语言并由项目统一维护。");
            }
        }
    }
}
