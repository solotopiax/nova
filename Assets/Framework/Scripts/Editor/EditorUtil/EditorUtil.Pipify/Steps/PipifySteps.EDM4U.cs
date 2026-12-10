/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  PipifySteps.EDM4U.cs
 * author:    taoye
 * created:   2026/5/11
 * descrip:   Pipify 内置 Step 合集 —— EDM4U 分组（1 个 Step）
 ***************************************************************/

using Cysharp.Threading.Tasks;

namespace NovaFramework.Editor
{
    /// <summary>
    /// Pipify 内置 Step 合集（partial）。
    /// 使用当前项目的解析器准备 Android 依赖，保留已有 Batch 的步骤标识与分组。
    /// </summary>
    internal static partial class PipifySteps
    {
        /// <summary>
        /// 同步解析 Android 依赖，按当前配置更新 Gradle 模板或旧版解析器的依赖输出。
        /// 使用 HybridCLR 时应排在 Generate All 之前。
        /// </summary>
        /// <param name="ctx">Runner 下发的运行时上下文。</param>
        /// <returns>完成的 UniTask。</returns>
        [PipifyStep("edm4u.android_resolve", "解析 Android 依赖", "EDM4U")]
        internal static UniTask RunResolveAndroidDependencies(PipifyContext ctx)
        {
            EditorUtil.AndroidResolver.Resolve();
            return UniTask.CompletedTask;
        }
    }
}
