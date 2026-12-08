/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  ProtobufVoucherGateway.Visitors.cs
 * author:    yingzheng
 * created:   2026/8/3
 * descrip:   ProtobufVoucherGateway 字段与属性
 ***************************************************************/

namespace NovaFramework.SDK.IAP.Voucher.Runtime
{
    /// <summary>
    /// ProtobufVoucherGateway 字段与属性。
    /// </summary>
    internal sealed partial class ProtobufVoucherGateway
    {
        /// <summary>
        /// Voucher 网络发送服务。
        /// </summary>
        private readonly VoucherIapNetService m_NetService;

        /// <summary>发送时读取指令表对应的配置名称。</summary>
        private readonly VoucherStoreConfig m_Config;
    }
}
