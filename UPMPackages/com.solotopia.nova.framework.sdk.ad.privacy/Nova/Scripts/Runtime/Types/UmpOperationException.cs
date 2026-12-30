/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  UmpOperationException.cs
 * author:    Solotopia
 * created:   2026/12/17
 * descrip:   仅携带原生 UMP 错误码的异常
 ***************************************************************/

using System;

namespace NovaFramework.SDK.AdPrivacy.Runtime
{
    /// <summary>
    /// 在平台回调与主线程间传递 UMP 错误码，避免将原始消息中的应用或设备信息写入日志。
    /// </summary>
    internal sealed class UmpOperationException : Exception
    {
        /// <summary>
        /// 保留原始数字，含义由平台和操作阶段共同决定。
        /// </summary>
        internal int Code { get; }

        /// <summary>
        /// 保存厂商上报的数字错误码。
        /// </summary>
        /// <param name="code">原生 UMP 返回的错误码。</param>
        internal UmpOperationException(int code) => Code = code;
    }
}
