/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  NetworkManager.Visitors.cs
 * author:    taoye
 * created:   2026/3/9
 * descrip:   Network管理器 —— 属性与字段
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.Threading;
using Cysharp.Threading.Tasks;

namespace NovaFramework.Runtime
{
    /// <summary>
    /// Network 管理器。
    /// </summary>
    internal sealed partial class NetworkManager : NetworkManagerBase
    {
        /// <summary>
        /// ISO 3166-1 的两位国家和地区代码，使用空格边界排除保留码和非标准值。
        /// </summary>
        private const string c_CountryCodes =
            " AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ " +
            "BR BS BT BV BW BY BZ CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ DE DJ DK DM " +
            "DO DZ EC EE EG EH ER ES ET FI FJ FK FM FO FR GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GS " +
            "GT GU GW GY HK HM HN HR HT HU ID IE IL IM IN IO IQ IR IS IT JE JM JO JP KE KG KH KI KM KN " +
            "KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ " +
            "MR MS MT MU MV MW MX MY MZ NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM " +
            "PN PR PS PT PW PY QA RE RO RS RU RW SA SB SC SD SE SG SH SI SJ SK SL SM SN SO SR SS ST SV " +
            "SX SY SZ TC TD TF TG TH TJ TK TL TM TN TO TR TT TV TW TZ UA UG UM US UY UZ VA VC VE VG VI " +
            "VN VU WF WS YE YT ZA ZM ZW ";

        /// <summary>
        /// 启动时向 Cloudflare 查询当前网络出口的国家码，不携带业务参数。
        /// </summary>
        private const string c_CountryTraceUrl = "https://www.cloudflare.com/cdn-cgi/trace";

        /// <summary>
        /// 从首次 Trace 请求起依次使用的超时秒数，超出数组长度后沿用最后一项。
        /// </summary>
        private static readonly float[] s_CountryRequestTimeouts = { 3f, 5f, 8f };

        /// <summary>
        /// 首次请求失败后的三次等待时间，单位为毫秒。
        /// </summary>
        private static readonly int[] s_CountryRetryDelays = { 200, 500, 1000 };

        /// <summary>
        /// 当前启动查询的取消源。收到有效业务国家码或结束本轮时取消，由查询自身释放。
        /// </summary>
        private CancellationTokenSource m_CountryLookup;

        /// <summary>
        /// 当前会话的出口国家码，优先采用有效的业务响应头，启动查询只补空值。
        /// </summary>
        public string CountryCode { get; private set; } = string.Empty;

        /// <summary>
        /// 初始化或释放时递增，防止上轮尚未完成的请求写回本轮。
        /// </summary>
        public int CountryGeneration { get; private set; }

        /// <summary>
        /// HostKeyTables 类短名称，反射构造时使用。
        /// </summary>
        private const string c_HostKeyTablesClassName = "HostKeyTables";

        /// <summary>
        /// NetworkTables 类短名称，反射构造时使用。
        /// </summary>
        private const string c_NetworkTablesClassName = "NetworkTables";

        /// <summary>
        /// 资源管理器，在 Initialize 中获取并缓存，供 DataReceiver 委托使用。
        /// </summary>
        private IAssetManager m_AssetManager;

        /// <summary>
        /// HTTP 管理器，在 Initialize 中获取并缓存，供 QueryPublicIPAddressAsync 使用。
        /// </summary>
        private IHttpManager m_HttpManager;

        /// <summary>
        /// 服务器时间获取委托，由业务层通过 SetServerTimeFetcher 注入，返回 UTC0 毫秒时间戳。
        /// </summary>
        private Func<UniTask<long>> m_ServerTimeFetcher;

        /// <summary>
        /// 域名表单元设置列表。
        /// </summary>
        private List<HostKeyUnitSetting> m_HostKeyUnitSettings;

        /// <summary>
        /// 指令表单元设置列表。
        /// </summary>
        private List<NetCmdUnitSetting> m_NetCmdUnitSettings;

        /// <summary>
        /// HostKey 与 NetCmd 共用的表格数据格式。
        /// </summary>
        private LubanDataFormat m_DataFormat = LubanDataFormat.Json;

        /// <summary>
        /// Luban 表实例存储，<类型名, ITable 实例>。
        /// </summary>
        private Dictionary<string, ITable> m_NetworkDatas;

        /// <summary>
        /// 通用及区域路由分别缓存主备基础地址，空数组表示已配置但不可用。
        /// </summary>
        private Dictionary<string, string[]> m_HostKeyCache;

        /// <summary>
        /// 指令运行时缓存，<"表类型名.Cmd名称", CmdCacheEntry>，复合键避免跨表同名冲突。
        /// </summary>
        private Dictionary<string, CmdCacheEntry> m_CmdCache;

        /// <summary>
        /// 指令行索引，<INetworkCmdRow.Name, INetworkCmdRow>，供 ResolveNetCmdRow 按名称单键查找；同名后写覆盖前写。
        /// </summary>
        private Dictionary<string, INetworkCmdRow> m_CmdRowIndex;

        /// <summary>
        /// 路由首次成功构建的共享完成源；失败加载不完成，以允许后续重试。
        /// </summary>
        private readonly UniTaskCompletionSource m_ReadyTcs = new();

        /// <summary>
        /// HostKey 与 NetCmd 路由是否已成功构建。
        /// </summary>
        private bool m_IsReady;

        /// <summary>
        /// 启动 GM 应用配置每次物理请求的超时时间（秒），由 HttpSettings 经初始化配置注入。
        /// </summary>
        private float m_StartupAppConfigRequestTimeout = 5f;

        /// <summary>
        /// 向框架内部启动等待者提供单次请求超时，不改变 Network.LoadAsync 的加载职责。
        /// </summary>
        public float StartupAppConfigRequestTimeout => m_StartupAppConfigRequestTimeout;

        /// <summary>
        /// 服务器时间戳（UTC0，毫秒），由 FetchServerTimeAsync 写入。
        /// </summary>
        private long m_ServerTime;
        public override long ServerTime => m_ServerTime;

        /// <summary>
        /// 指令缓存条目，存储从 Luban JSON 中提取的指令运行时数据。
        /// </summary>
        private struct CmdCacheEntry
        {
            /// <summary>
            /// 网络方式（"HTTP_GET" / "HTTP_POST" / "HTTP_URL" / "WS"）。
            /// </summary>
            public string Way;

            /// <summary>
            /// Host 唯一标识，对应域名表的 Key。
            /// </summary>
            public string HostKey;

            /// <summary>
            /// 接口路径，与 HostKey URL 拼接成完整 URL。
            /// </summary>
            public string Path;
        }
    }
}
