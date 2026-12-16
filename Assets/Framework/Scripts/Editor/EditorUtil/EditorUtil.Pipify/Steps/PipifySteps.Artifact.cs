/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  PipifySteps.Artifact.cs
 * author:    Codex
 * created:   2026/12/16
 * descrip:   工程前置条件与同一批次内的产物交接及校验
 ***************************************************************/

using System;
using System.IO;
using System.Linq;
using System.Text;
using Cysharp.Threading.Tasks;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;
using UnityEditor;
using UnityEngine;
using UnityEngine.SceneManagement;
using PackageInfo = UnityEditor.PackageManager.PackageInfo;

namespace NovaFramework.Editor
{
    /// <summary>供项目步骤读取的文件位置。它不缓存文件内容，校验时重新读取磁盘。</summary>
    public sealed class PipifyFile
    {
        /// <summary>本机实际文件的绝对路径，只用于本次运行。</summary>
        public string FullPath { get; }

        /// <summary>从明确来源创建文件引用，拒绝目录和缺失产物。</summary>
        internal PipifyFile(string path)
        {
            if (string.IsNullOrWhiteSpace(path) || !File.Exists(path))
                throw new InvalidOperationException("没有找到目标文件。文件步骤不接受目录或缺失的产物。");
            FullPath = Path.GetFullPath(path);
        }

        /// <summary>从规范 Assets 相对路径取得文件，不接受绝对路径、父级跳转和链接。</summary>
        public static PipifyFile FromAsset(string assetPath)
        {
            if (string.IsNullOrEmpty(assetPath) || !assetPath.StartsWith("Assets/", StringComparison.Ordinal) ||
                assetPath.Contains('\\') || assetPath.Contains(':') || assetPath.Split('/').Any(s => s == "" || s == "." || s == ".."))
                throw new ArgumentException("请填写 Assets/ 开头的规范相对文件路径。");
            string current = Path.GetDirectoryName(Application.dataPath);
            foreach (string part in assetPath.Split('/'))
            {
                current = Path.Combine(current, part);
                if ((File.GetAttributes(current) & FileAttributes.ReparsePoint) != 0)
                    throw new InvalidOperationException("文件路径不允许经过符号链接。");
            }
            return new PipifyFile(current);
        }
    }

    internal static partial class PipifySteps
    {
        [Serializable]
        public sealed class PlatformCheckParams
        {
            [Tooltip("Unity 当前构建目标的精确名称，如 Android、iOS、WebGL。只检查，不切换平台。")]
            public string Target = "";
        }

        [Serializable]
        public sealed class SceneCheckParams
        {
            [Tooltip("已保存的活动场景路径，如 Assets/Game/Scenes/Main.unity。")]
            public string ScenePath = "";
        }

        [Serializable]
        public sealed class PackageCheckParams
        {
            [Tooltip("完整的 UPM 包名，按当前 Editor 实际注册结果检查。")]
            public string PackageName = "";
            [Tooltip("可选。填写时精确匹配版本。")]
            public string Version = "";
        }

        [Serializable]
        public sealed class AssetFileParams
        {
            [Tooltip("已存在的文件，如 Assets/Game/Jsons/UIs.json。")]
            public string AssetPath = "";
            [Tooltip("提供给下一步的文件名称，同一批次内不可重复。")]
            public string Output = "file";
        }

        [Serializable]
        public sealed class PlayerFileParams
        {
            [Tooltip("提供给后续步骤的本批次构建文件名称。")]
            public string Output = "player";
        }

        [Serializable]
        public sealed class FileSizeParams
        {
            public string Input = "file";
            [Tooltip("最小字节数，默认要求非空。")]
            public int MinBytes = 1;
            [Tooltip("最大字节数，0 表示不限制。")]
            public int MaxBytes;
        }

        [Serializable]
        public sealed class JsonCheckParams
        {
            public string Input = "file";
            [Tooltip("可选。精确检查根对象上的一个字段，不解析表达式或子路径。")]
            public string RequiredField = "";
        }

        [Serializable]
        public sealed class HashParams
        {
            public string Input = "file";
            public string Output = "sha256";
        }

        [Serializable]
        public sealed class CompareParams
        {
            public string Input = "file";
            [Tooltip("先前步骤发布的 SHA-256 结果名。可用于确认文件在两步之间没有变化。")]
            public string Expected = "sha256";
        }

        /// <summary>核对当前构建目标，不切换平台或改写构建配置。</summary>
        [PipifyStep("check.platform", "检查当前构建平台", "执行条件", ParamsType = typeof(PlatformCheckParams))]
        internal static UniTask CheckPlatform(PipifyContext ctx, PlatformCheckParams p)
        {
            var actual = EditorUserBuildSettings.activeBuildTarget;
            if (actual.ToString() != p.Target)
                throw new InvalidOperationException($"需要平台 {p.Target}，当前为 {actual}。");
            return UniTask.CompletedTask;
        }

        /// <summary>确保使用预期且无未保存修改的活动场景。</summary>
        [PipifyStep("check.scene", "检查已保存的活动场景", "执行条件", ParamsType = typeof(SceneCheckParams))]
        internal static UniTask CheckScene(PipifyContext ctx, SceneCheckParams p)
        {
            var scene = SceneManager.GetActiveScene();
            if (!scene.IsValid() || !scene.isLoaded || scene.isDirty || string.IsNullOrEmpty(scene.path) || scene.path != p.ScenePath)
                throw new InvalidOperationException($"请确认活动场景为 {p.ScenePath} 且已保存。");
            return UniTask.CompletedTask;
        }

        /// <summary>核对已注册的包及可选精确版本，不下载、不安装。</summary>
        [PipifyStep("check.package", "检查已加载的 UPM 包", "执行条件", ParamsType = typeof(PackageCheckParams))]
        internal static UniTask CheckPackage(PipifyContext ctx, PackageCheckParams p)
        {
            var info = PackageInfo.GetAllRegisteredPackages().SingleOrDefault(entry => entry.name == p.PackageName);
            if (info == null || !string.IsNullOrEmpty(p.Version) && info.version != p.Version)
                throw new InvalidOperationException($"包 {p.PackageName} 需要版本 {p.Version}，当前为 {info?.version ?? "未注册"}。");
            return UniTask.CompletedTask;
        }

        /// <summary>把明确指定的 Assets 文件交给同一批次的其它步骤，不触发导入。</summary>
        [PipifyStep("artifact.asset", "选取项目文件", "产物", ParamsType = typeof(AssetFileParams))]
        internal static UniTask SelectAsset(PipifyContext ctx, AssetFileParams p)
        {
            ctx.Values.Publish(p.Output, PipifyFile.FromAsset(p.AssetPath));
            return UniTask.CompletedTask;
        }

        /// <summary>只取本批最近一次明确成功的 Player 构建报告，不扫描历史目录。</summary>
        [PipifyStep("artifact.player", "选取本次打包文件", "产物", ParamsType = typeof(PlayerFileParams))]
        internal static UniTask SelectPlayer(PipifyContext ctx, PlayerFileParams p)
        {
            ctx.Values.Publish(p.Output, new PipifyFile(ctx.BuildState.LatestArtifact?.OutputPath));
            return UniTask.CompletedTask;
        }

        /// <summary>核对最新文件大小，适用于空产物和体积超限拦截。</summary>
        [PipifyStep("check.file_size", "检查文件大小", "产物", ParamsType = typeof(FileSizeParams))]
        internal static UniTask CheckFileSize(PipifyContext ctx, FileSizeParams p)
        {
            long size = new FileInfo(ctx.Values.Require<PipifyFile>(p.Input).FullPath).Length;
            if (p.MinBytes < 0 || p.MaxBytes < 0 || size < p.MinBytes || p.MaxBytes != 0 && size > p.MaxBytes)
                throw new InvalidOperationException($"文件 {p.Input} 实际为 {size} 字节，不符合设置的范围。");
            return UniTask.CompletedTask;
        }

        /// <summary>检查 UTF-8 JSON 对象或数组，并可要求根字段存在。不执行类型转换，不将文件内容放入日志。</summary>
        [PipifyStep("check.json", "检查 JSON 结构和必需字段", "产物", ParamsType = typeof(JsonCheckParams))]
        internal static UniTask CheckJson(PipifyContext ctx, JsonCheckParams p)
        {
            var file = ctx.Values.Require<PipifyFile>(p.Input);
            using var stream = File.OpenRead(file.FullPath);
            if (stream.Length > 16 * 1024 * 1024) throw new InvalidOperationException("JSON 快速检查仅适用于 16 MiB 以内的文件。");
            try
            {
                using var text = new StreamReader(stream, new UTF8Encoding(false, true), false);
                if (text.Peek() == 0xfeff) text.Read();
                using var reader = new JsonTextReader(text) { DateParseHandling = DateParseHandling.None, MaxDepth = 64 };
                var root = JToken.Load(reader, new JsonLoadSettings { DuplicatePropertyNameHandling = DuplicatePropertyNameHandling.Error });
                if (reader.Read() || !(root is JObject || root is JArray) ||
                    !string.IsNullOrEmpty(p.RequiredField) && (!(root is JObject obj) || obj.Property(p.RequiredField, StringComparison.Ordinal) == null))
                    throw new InvalidOperationException($"文件 {p.Input} 的根结构或必需字段不符合要求。");
            }
            catch (Exception e) when (e is JsonException || e is DecoderFallbackException)
            {
                throw new InvalidOperationException($"文件 {p.Input} 无法解析为 UTF-8 JSON。");
            }
            return UniTask.CompletedTask;
        }

        /// <summary>分块读取真实文件，发布可被项目步骤复用的摘要字符串。</summary>
        [PipifyStep("artifact.sha256", "计算文件 SHA-256", "产物", ParamsType = typeof(HashParams))]
        internal static UniTask ComputeHash(PipifyContext ctx, HashParams p)
        {
            var file = ctx.Values.Require<PipifyFile>(p.Input);
            ctx.Values.Publish(p.Output, GenerateActionCommon.ComputeFileHash(file.FullPath, ctx.CancellationToken));
            return UniTask.CompletedTask;
        }

        /// <summary>重新读取文件，与前序步骤提供的 SHA-256 比较，避免错误使用变化后的文件。</summary>
        [PipifyStep("check.sha256", "比对文件 SHA-256", "产物", ParamsType = typeof(CompareParams))]
        internal static UniTask CheckHash(PipifyContext ctx, CompareParams p)
        {
            var file = ctx.Values.Require<PipifyFile>(p.Input);
            string expected = ctx.Values.Require<string>(p.Expected);
            if (!string.Equals(expected, GenerateActionCommon.ComputeFileHash(file.FullPath, ctx.CancellationToken), StringComparison.OrdinalIgnoreCase))
                throw new InvalidOperationException($"文件 {p.Input} 与预期 SHA-256 不一致。");
            return UniTask.CompletedTask;
        }
    }
}
