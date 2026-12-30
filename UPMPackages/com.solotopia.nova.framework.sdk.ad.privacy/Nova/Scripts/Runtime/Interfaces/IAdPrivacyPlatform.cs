/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  IAdPrivacyPlatform.cs
 * author:    Solotopia
 * created:   2026/12/11
 * descrip:   UMP 表单与设备状态的平台桥接契约
 ***************************************************************/

using System;
using System.Threading;
using Cysharp.Threading.Tasks;

namespace NovaFramework.SDK.AdPrivacy.Runtime
{
    /// <summary>
    /// 读取官方状态并在系统 UI 线程执行平台交互。
    /// </summary>
    internal interface IAdPrivacyPlatform : IDisposable
    {
        /// <summary>
        /// 当前应用是否处于可以展示隐私页面的前台。
        /// </summary>
        bool IsFocused { get; }

        /// <summary>
        /// 平台已确认本机属于测试设备时才覆盖本地表单范围。
        /// </summary>
        UmpDebugGeography EffectiveDebugGeography { get; }

        /// <summary>
        /// 读取 UMP 和 TCF 快照。
        /// </summary>
        /// <returns>本机 UMP 与 TCF 字段的快照。</returns>
        UmpSnapshot ReadSnapshot();

        /// <summary>
        /// 从 Google 更新本次启动的同意信息。
        /// </summary>
        /// <param name="cancellationToken">用于取消本次托管等待的令牌。</param>
        /// <returns>UMP 完成更新且未报告错误时为 true。</returns>
        UniTask<bool> UpdateAsync(CancellationToken cancellationToken);

        /// <summary>
        /// 只加载表单，以便业务界面关闭后才展示。
        /// </summary>
        /// <param name="cancellationToken">用于取消本次托管等待的令牌。</param>
        /// <returns>已保存可供随后展示的原生表单时为 true。</returns>
        UniTask<bool> LoadFormAsync(CancellationToken cancellationToken);

        /// <summary>
        /// 展示并等待关闭。入口未就绪时返回 false，厂商回调报错时抛出 UmpOperationException。
        /// </summary>
        /// <param name="form">要调用的 UMP 表单入口。</param>
        /// <param name="cancellationToken">用于取消本次托管等待的令牌。</param>
        /// <returns>原生入口正常完成时为 true；按需入口也可能无需展示表单。</returns>
        UniTask<bool> PresentAsync(UmpForm form, CancellationToken cancellationToken);
    }
}
