/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  PipifyContext.cs
 * author:    taoye
 * created:   2026/5/10
 * descrip:   Runner 下行给每个 Step 的运行时上下文
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.Threading;
using UnityEditor;

namespace NovaFramework.Editor
{
    /// <summary>同批步骤的具名、强类型结果交接。只在本次运行有效，不序列化、不做字符串替换。</summary>
    public interface IPipifyValues
    {
        /// <summary>发布一个非空结果，名称在本批中只能写入一次。调用方应传入不可变快照。</summary>
        void Publish<T>(string key, T value);

        /// <summary>获取之前成功步骤按同一类型发布的结果。名称缺失、同一步读取或类型不一致立即停止。</summary>
        T Require<T>(string key);
    }

    /// <summary>每次调用只借出当前步骤的读写权限。运行期不从历史批次或磁盘猜测缺失输入。</summary>
    internal sealed class PipifyStepValues : IPipifyValues
    {
        internal readonly struct Value
        {
            internal readonly int Producer;
            internal readonly Type Type;
            internal readonly object Result;

            /// <summary>固定发布时的泛型合同，读取时不进行隐式转换。</summary>
            internal Value(int producer, Type type, object result)
            {
                Producer = producer;
                Type = type;
                Result = result;
            }
        }

        private Dictionary<string, Value> m_Results;
        private readonly int m_Index;

        /// <summary>Runner 为本步传入本次批次的独立结果表。</summary>
        internal PipifyStepValues(Dictionary<string, Value> results, int index)
        {
            m_Results = results;
            m_Index = index;
        }

        /// <summary>拒绝步骤返回后由延迟回调继续使用上下文。</summary>
        internal void Close() => m_Results = null;

        /// <summary>只接受精确的非空名称，避免空格导致意外重名。</summary>
        private void Check(string key)
        {
            if (m_Results == null) throw new InvalidOperationException("该步骤已结束，不能继续使用其结果接口。");
            if (string.IsNullOrWhiteSpace(key) || key != key.Trim() || key.Length > 128)
                throw new ArgumentException("步骤结果名称必须为 1 至 128 个字符，首尾不能有空格。");
        }

        /// <summary>首次发布结果。重复发布显式失败，不覆盖上游。</summary>
        public void Publish<T>(string key, T value)
        {
            Check(key);
            if (value is null) throw new ArgumentNullException(nameof(value));
            if (!m_Results.TryAdd(key, new Value(m_Index, typeof(T), value)))
                throw new InvalidOperationException($"结果名 {key} 已使用，请为各输出指定不同名称。");
        }

        /// <summary>只读取前序步骤已经发布的同类型结果。</summary>
        public T Require<T>(string key)
        {
            Check(key);
            if (!m_Results.TryGetValue(key, out var entry) || entry.Producer >= m_Index)
                throw new InvalidOperationException($"缺少前序步骤的结果 {key}，请核对名称和步骤顺序。");
            if (entry.Type != typeof(T))
                throw new InvalidOperationException($"结果 {key} 的类型为 {entry.Type.Name}，当前步骤需要 {typeof(T).Name}。");
            return (T)entry.Result;
        }
    }

    /// <summary>
    /// Runner 在调用每个 Step 前构造并下发的运行时上下文。
    /// Step 只读取、不修改；承载环境信息（Batch 名 / 步索引 / 进度汇报 / 取消令牌）。
    /// 属性 setter 全部 internal，仅 Runner 所在程序集可写。
    /// </summary>
    public sealed class PipifyContext
    {
        /// <summary>
        /// 当前执行的 Batch 名称。
        /// </summary>
        public string BatchName { get; internal set; }

        /// <summary>
        /// 当前 Step 在 Batch 中的索引（从 0 起）。
        /// </summary>
        public int CurrentStepIndex { get; internal set; }

        /// <summary>
        /// 当前 Batch 的步骤总数。
        /// </summary>
        public int TotalSteps { get; internal set; }

        /// <summary>
        /// 进度汇报接口（Window/CLI 各一实现）。
        /// </summary>
        public IPipifyProgressReporter Reporter { get; internal set; }

        /// <summary>
        /// 取消令牌，供长耗时 Step 内部响应取消。
        /// </summary>
        public CancellationToken CancellationToken { get; internal set; }

        /// <summary>本次批次的步骤结果。只能在当前步骤执行期间使用，不跨域重载。</summary>
        public IPipifyValues Values { get; internal set; }

        /// <summary>
        /// 本次 Batch 独有的构建产物记录；窗口上传前可跨同次 Editor 会话的重载交接，不跨 Batch 复用。
        /// </summary>
        internal PipifyBuildState BuildState { get; set; } = new PipifyBuildState();
    }

    /// <summary>
    /// 本次 Batch 的最新成功 Player 构建结果；新构建开始时清空，避免沿用旧产物。
    /// </summary>
    internal sealed class PipifyBuildState
    {
        internal PipifyBuildArtifact LatestArtifact;
    }

    /// <summary>
    /// 成功构建的产物与构建时身份快照，供后续上传步骤核对，不读取可变的当前 PlayerSettings。
    /// </summary>
    internal sealed class PipifyBuildArtifact
    {
        internal string OutputPath;
        internal BuildTarget Target;
        internal bool DevelopmentBuild;
        internal string PackageName;
    }
}
