/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  NetworkManager.Methods.cs
 * author:    taoye
 * created:   2026/3/11
 * descrip:   Network管理器 —— 私有方法
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.IO;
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
        /// 仅采纳当前会话的有效响应头。无 Cloudflare 的域名不会清空已有值。
        /// </summary>
        /// <param name="generation">请求所属的管理器生命周期编号。</param>
        /// <param name="headers">成功业务请求的响应头。</param>
        void INetworkCountrySource.UpdateCountryCode(int generation, Dictionary<string, string> headers)
        {
            if (generation != CountryGeneration || headers == null) return;
            // 自定义传输层的字典可能区分大小写，HTTP 头名始终忽略大小写。
            foreach (var header in headers)
            {
                if (!string.Equals(header.Key, "X-Country-Code", StringComparison.OrdinalIgnoreCase)) continue;
                // 较晚的业务回包可以覆盖 Trace，较早的业务回包直接结束后台查询。
                string code = NormalizeCountryCode(header.Value);
                if (code.Length == 0) return;
                CountryCode = code;
                m_CountryLookup?.Cancel();
                return;
            }
        }

        /// <summary>
        /// 导表与网络回包使用相同的 ISO 国家码，未知地区、代理标记和多值均返回空串。
        /// </summary>
        /// <param name="value">响应头或 Trace 的 loc 值。</param>
        /// <returns>规范化的国家码，无法识别时为空。</returns>
        internal static string NormalizeCountryCode(string value)
        {
            // 在大小写转换前排除非 ASCII 字符。
            string code = value?.Trim();
            if (code == null || code.Length != 2 || code[0] > 127 || code[1] > 127) return string.Empty;
            code = code.ToUpperInvariant();
            if (code == "UK") code = "GB";
            return c_CountryCodes.IndexOf(" " + code + " ", StringComparison.Ordinal) >= 0 ? code : string.Empty;
        }

        /// <summary>
        /// 只接受唯一的 loc 行。忽略节点、IP 和其他字段，不保存或输出原始响应。
        /// </summary>
        /// <param name="body">Cloudflare Trace 返回的多行文本。</param>
        /// <returns>有效国家码，字段缺失或重复时为空。</returns>
        private static string ParseTraceCountry(string body)
        {
            if (string.IsNullOrEmpty(body)) return string.Empty;
            // 按行兼容 LF 和 CRLF，避免将其他字段中的 loc 文本误识别为国家码。
            using var reader = new StringReader(body);
            // 首次匹配前为 null，空值同样计入重复检测。
            string code = null;
            while (reader.ReadLine() is string line)
            {
                if (!line.StartsWith("loc=", StringComparison.Ordinal)) continue;
                if (code != null) return string.Empty;
                code = NormalizeCountryCode(line.Substring(4));
            }
            return code ?? string.Empty;
        }

        /// <summary>
        /// 切换或释放会话时先作废旧请求，再取消在途请求和重试等待。
        /// </summary>
        private void ResetCountryLookup()
        {
            CountryGeneration++;
            CountryCode = string.Empty;
            // 取消可能同步触发旧查询的收尾，不能清除后续会话的取消源。
            CancellationTokenSource previous = m_CountryLookup;
            m_CountryLookup = null;
            previous?.Cancel();
        }

        /// <summary>
        /// 发送一次可取消的 HTTPS 请求，内置传输不使用业务路由、埋点或主备重试。
        /// </summary>
        /// <param name="timeoutSeconds">本次 Trace 请求的超时秒数。</param>
        /// <param name="ct">当前启动查询的取消令牌。</param>
        /// <returns>调用方负责归还的池化响应。</returns>
        private UniTask<HttpResponse> RequestCountryTraceAsync(float timeoutSeconds, CancellationToken ct)
        {
            if (m_HttpManager is IPhysicalHttpManager physical)
                return physical.GetPhysicalAsync(c_CountryTraceUrl, timeoutSeconds, null, ct);
            if (m_HttpManager is ICancellableHttpManager cancellable)
                return cancellable.GetAsync(c_CountryTraceUrl, timeoutSeconds, null, ct);
            // 兼容仅支持普通 GET 的自定义管理器，取消后仍由调用方丢弃迟到结果并归还响应。
            ct.ThrowIfCancellationRequested();
            return m_HttpManager.GetAsync(c_CountryTraceUrl, timeoutSeconds);
        }

        /// <summary>
        /// 按真实时间等待下次请求，游戏暂停或改变时间缩放不改变重试间隔。
        /// </summary>
        /// <param name="milliseconds">本次重试前的间隔，单位为毫秒。</param>
        /// <param name="ct">当前启动查询的取消令牌。</param>
        /// <returns>可取消的等待任务。</returns>
        private static UniTask WaitForCountryRetryAsync(int milliseconds, CancellationToken ct)
            => UniTask.Delay(milliseconds, DelayType.Realtime, cancellationToken: ct);

        /// <summary>
        /// 首次立即查询，失败后按固定间隔串行重试。仅在本轮仍缺少国家码时写回。
        /// </summary>
        /// <param name="request">按本次超时秒数和取消令牌执行请求，并交出响应所有权。</param>
        /// <param name="delay">失败后等待指定毫秒数，支持随会话取消。</param>
        /// <returns>成功、取消或重试耗尽后结束的后台任务。</returns>
        internal async UniTask QueryStartupCountryAsync(Func<float, CancellationToken, UniTask<HttpResponse>> request,
            Func<int, CancellationToken, UniTask> delay)
        {
            if (m_CountryLookup != null || CountryCode.Length != 0) return;
            // 同一时间只允许一条查询链，过期回包仍要归还响应。
            using var lookup = new CancellationTokenSource();
            m_CountryLookup = lookup;
            // 请求和等待共享同一取消令牌。
            CancellationToken ct = lookup.Token;
            try
            {
                for (int attempt = 0; attempt <= s_CountryRetryDelays.Length; attempt++)
                {
                    if (attempt > 0) await delay(s_CountryRetryDelays[attempt - 1], ct);
                    if (ct.IsCancellationRequested) return;
                    // 等待间隔决定重试次数，最后一次重试仍使用最长的超时时间。
                    float timeoutSeconds = s_CountryRequestTimeouts[Math.Min(attempt, s_CountryRequestTimeouts.Length - 1)];
                    // 无论成功、失败或取消，池化响应都只持有到本次尝试结束。
                    HttpResponse response;
                    try
                    {
                        response = await request(timeoutSeconds, ct);
                    }
                    catch (Exception)
                    {
                        // 自定义传输可能用异常报告失败或取消，不输出可能含 IP 的异常正文。
                        if (ct.IsCancellationRequested) return;
                        continue;
                    }
                    try
                    {
                        if (ct.IsCancellationRequested || CountryCode.Length != 0) return;
                        if (response is { IsSuccess: true, StatusCode: 200 })
                        {
                            CountryCode = ParseTraceCountry(response.Body);
                            if (CountryCode.Length != 0) return;
                        }
                    }
                    finally
                    {
                        if (response != null) ReferencePool.Put(response);
                    }
                }
                Log.Debug(LogTag.Network, "启动国家码查询已结束，未取得有效值，后续仍可接收业务响应头。");
            }
            catch (OperationCanceledException) when (ct.IsCancellationRequested)
            {
                // 已经取得业务国家码或会话已结束，不再重试。
            }
            finally
            {
                if (m_CountryLookup == lookup) m_CountryLookup = null;
            }
        }

        /// <summary>
        /// 从数据缓存构建运行时缓存与 Luban Tables 对象。
        /// 通过 <see cref="ITable{INetworkHostKeyRow}"/> 和 <see cref="ITable{INetworkCmdRow}"/> 协变直接访问 DataList，彻底消除 JArray 手动解析。
        /// </summary>
        /// <param name="dataCache">本轮资源读取汇总的局部数据缓存；用于构表，不在此入口主动清空。</param>
        /// <returns>构建成功返回 true。</returns>
        private bool BuildTablesFromCache(LubanDataCache dataCache)
        {
            if (dataCache == null)
            {
                Log.Error(LogTag.Network, "数据缓存为 null，无法构建 Tables。");
                return false;
            }

            IConfigManager configManager = FrameworkManagersGroup.GetManager<IConfigManager>();
            if (configManager == null)
            {
                Log.Error(LogTag.Network, "IConfigManager 未注册，无法加载 Network 数据，请确认场景中存在 ConfigComponent。");
                return false;
            }
            string namespace_ = configManager.Namespace;
            if (!string.IsNullOrEmpty(namespace_))
            {
                Dictionary<Type, ITable> hostKeyTables = LubanRuntimeData.LoadTables(
                    m_DataFormat, c_HostKeyTablesClassName, namespace_, dataCache, LogTag.Network, "HostKey");
                if (hostKeyTables == null)
                {
                    return false;
                }

                m_HostKeyCache.Clear();
                foreach (var kv in hostKeyTables)
                {
                    m_NetworkDatas[kv.Key.Name] = kv.Value;
                    BuildHostKeyCacheFromTable(kv.Value);
                }

                Dictionary<Type, ITable> networkTables = LubanRuntimeData.LoadTables(
                    m_DataFormat, c_NetworkTablesClassName, namespace_, dataCache, LogTag.Network, "NetCmd");
                if (networkTables == null)
                {
                    return false;
                }

                foreach (var kv in networkTables)
                {
                    m_NetworkDatas[kv.Key.Name] = kv.Value;
                    BuildCmdCacheFromTable(kv.Value);
                }
            }

            Log.Debug(LogTag.Network, "Network 成功加载了 {0} 个数据文件，共计 {1} 个表格数据。", m_HostKeyUnitSettings.Count + m_NetCmdUnitSettings.Count, m_NetworkDatas.Count);
            return true;
        }

        /// <summary>
        /// 从单个 ITable 中通过 <see cref="ITable{INetworkHostKeyRow}"/> 协变提取域名数据到 m_HostKeyCache。
        /// </summary>
        /// <param name="table">Luban 表实例。</param>
        private void BuildHostKeyCacheFromTable(ITable table)
        {
            if (!(table is ITable<INetworkHostKeyRow> typedTable))
            {
                Log.Warning(LogTag.Network, "表类型 '{0}' 未实现 ITable<INetworkHostKeyRow>，已跳过。请确认 Luban bean 已实现 INetworkHostKeyRow 接口。", table.GetType().Name);
                return;
            }

            IReadOnlyList<INetworkHostKeyRow> dataList = typedTable.DataList;
            // 额外备用仅与本表的原行组合，表间同名覆盖不能串入上一张表的地址。
            var extra = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
            foreach (INetworkHostKeyRow row in dataList)
            {
                if (!string.IsNullOrEmpty(row?.Name) && NetworkHostKeyProjection.IsBackup(row.Name))
                    extra[row.Name] = row.Value;
            }

            foreach (INetworkHostKeyRow row in dataList)
            {
                if (string.IsNullOrEmpty(row?.Name) || NetworkHostKeyProjection.IsBackup(row.Name)) continue;
                var addresses = new List<string>();
                AddHostAddress(addresses, row.Name, row.Value);
                AddHostAddress(addresses, row.Name, row.FallbackValue);
                for (int i = 2; extra.Count > 0 && extra.TryGetValue(
                         NetworkHostKeyProjection.BackupKey(row.Name, i), out string url); i++)
                {
                    AddHostAddress(addresses, row.Name, url);
                }

                // 即使区域行损坏也要保留其存在性，避免专线误用通用地址。
                m_HostKeyCache[row.Name] = addresses.ToArray();
                if (addresses.Count == 0)
                    Log.Error(LogTag.Network, "HostKey [{0}] 的主域名和备用域名均无效，相关请求将不会发出。", row.Name);
            }
        }

        /// <summary>按顺序收集同协议的有效地址。主地址无效时由首个有效备用顶替。</summary>
        private static void AddHostAddress(List<string> addresses, string name, string value)
        {
            if (string.IsNullOrWhiteSpace(value)) return;
            if (!TryNormalizeBaseUrl(value, out string url) ||
                (addresses.Count > 0 && !HasSameScheme(addresses[0], url)))
            {
                Log.Warning(LogTag.Network, "HostKey [{0}] 的地址格式或协议无效，已跳过。", name);
                return;
            }

            foreach (string address in addresses)
            {
                if (string.Equals(address, url, StringComparison.OrdinalIgnoreCase)) return;
            }
            addresses.Add(url);
        }

        /// <summary>每次新请求按当前国家码选一组地址，命中专线后不再拼接通用候选。</summary>
        private bool TryGetHostAddresses(string name, out string[] addresses)
        {
            addresses = null;
            if (string.IsNullOrEmpty(name) || NetworkHostKeyProjection.IsReserved(name)) return false;
            if (CountryCode.Length > 0 &&
                m_HostKeyCache.TryGetValue(NetworkHostKeyProjection.RouteKey(name, CountryCode), out addresses))
                return addresses.Length > 0;
            return m_HostKeyCache.TryGetValue(name, out addresses) && addresses.Length > 0;
        }

        /// <summary>
        /// 校验并保留 HostKey 基础地址；运行时不主动修剪非法尾空格或尾斜杠。
        /// </summary>
        /// <param name="value">原始基础地址。</param>
        /// <param name="normalized">有效时返回原值，否则返回空字符串。</param>
        /// <returns>是否为有效的 HTTP(S) 绝对地址。</returns>
        private static bool TryNormalizeBaseUrl(string value, out string normalized)
        {
            normalized = string.Empty;
            if (string.IsNullOrWhiteSpace(value) ||
                !string.Equals(value, value.Trim(), StringComparison.Ordinal) ||
                value.EndsWith("/", StringComparison.Ordinal) ||
                !Uri.TryCreate(value, UriKind.Absolute, out Uri uri) ||
                (uri.Scheme != Uri.UriSchemeHttp && uri.Scheme != Uri.UriSchemeHttps) ||
                string.IsNullOrWhiteSpace(uri.Host))
            {
                return false;
            }

            normalized = value;
            return true;
        }

        /// <summary>
        /// 判断两个有效基础地址是否使用相同协议。
        /// </summary>
        private static bool HasSameScheme(string left, string right)
        {
            return Uri.TryCreate(left, UriKind.Absolute, out Uri leftUri) &&
                   Uri.TryCreate(right, UriKind.Absolute, out Uri rightUri) &&
                   string.Equals(leftUri.Scheme, rightUri.Scheme, StringComparison.OrdinalIgnoreCase);
        }

        /// <summary>
        /// 从单个 ITable 中通过 <see cref="ITable{INetworkCmdRow}"/> 协变提取指令数据到 m_CmdCache。
        /// 缓存键使用 "表类型名.行Name" 复合格式，避免不同表中同名行互相覆盖。
        /// </summary>
        /// <param name="table">Luban 表实例。</param>
        private void BuildCmdCacheFromTable(ITable table)
        {
            if (!(table is ITable<INetworkCmdRow> typedTable))
            {
                Log.Warning(LogTag.Network, "表类型 '{0}' 未实现 ITable<INetworkCmdRow>，已跳过。请确认 Luban bean 已实现 INetworkCmdRow 接口。", table.GetType().Name);
                return;
            }

            string tableTypeName = table.GetType().Name;
            IReadOnlyList<INetworkCmdRow> dataList = typedTable.DataList;
            for (int i = 0; i < dataList.Count; i++)
            {
                INetworkCmdRow row = dataList[i];
                if (row == null || string.IsNullOrEmpty(row.Name))
                {
                    continue;
                }

                string compositeKey = tableTypeName + "." + row.Name;
                m_CmdCache[compositeKey] = new CmdCacheEntry
                {
                    Way = row.Way ?? string.Empty,
                    HostKey = row.HostKey ?? string.Empty,
                    Path = row.Path ?? string.Empty
                };
                m_CmdRowIndex[row.Name] = row;
            }
        }

    }
}
