/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  PrePromptPresenter.cs
 * author:    Solotopia
 * created:   2026/12/11
 * descrip:   插件内预弹框的显示和关闭回调
 ***************************************************************/

using System;
using System.Threading;
using Cysharp.Threading.Tasks;

namespace NovaFramework.SDK.AdPrivacy.Runtime
{
    /// <summary>
    /// 展示业务预弹框。界面实际可见时调用 <paramref name="notifyShown"/>，实际关闭时完成任务。
    /// </summary>
    /// <param name="notifyShown">通知包同步记录首次展示。重复或晚到通知会被忽略。</param>
    /// <param name="cancellationToken">作用域结束时关闭本次界面并完成清理。</param>
    /// <returns>在业务界面关闭并收尾后完成的任务。</returns>
    internal delegate UniTask PrePromptPresenter(Action notifyShown, CancellationToken cancellationToken);
}
