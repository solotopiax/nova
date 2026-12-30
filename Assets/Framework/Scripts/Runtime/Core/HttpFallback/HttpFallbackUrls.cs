/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  HttpFallbackUrls.cs
 * author:    taoye
 * created:   2026/12/29
 * descrip:   备用地址序列化迁移与请求快照
 ***************************************************************/

using System;
using System.Collections.Generic;

namespace NovaFramework.Runtime
{
    /// <summary>统一处理 App 与 Asset 的旧单地址和有序备用列表，地址解析仍由所属模块负责。</summary>
    internal static class HttpFallbackUrls
    {
        /// <summary>
        /// 仅在反序列化时消费旧值。场景实例的旧覆盖优先于预制体继承的首项，
        /// 清除旧值后，用户将列表删空也不会再次迁入。此处不能调用 Unity API。
        /// </summary>
        internal static void Migrate(ref string legacy, ref List<string> urls)
        {
            urls ??= new List<string>();
            if (!string.IsNullOrWhiteSpace(legacy))
            {
                if (urls.Count == 0) urls.Add(legacy);
                else urls[0] = legacy;
            }
            legacy = string.Empty;
        }

        /// <summary>从列表读取首个非空地址；旧代码只设置单值时仍可直接使用。</summary>
        internal static string First(IReadOnlyList<string> urls, string legacy)
        {
            for (int i = 0; i < (urls?.Count ?? 0); i++)
            {
                if (!string.IsNullOrWhiteSpace(urls[i])) return urls[i];
            }
            return urls?.Count > 0 || string.IsNullOrWhiteSpace(legacy) ? string.Empty : legacy;
        }

        /// <summary>按配置顺序复制有效输入，不改变地址中的路径、占位符或签名。</summary>
        internal static string[] Values(IReadOnlyList<string> urls, string legacy)
        {
            if (urls == null || urls.Count == 0)
                return string.IsNullOrWhiteSpace(legacy) ? Array.Empty<string>() : new[] { legacy };

            var result = new List<string>(urls.Count);
            for (int i = 0; i < urls.Count; i++)
            {
                if (!string.IsNullOrWhiteSpace(urls[i])) result.Add(urls[i]);
            }
            return result.ToArray();
        }

        /// <summary>保留主地址在第零项的位置，供执行计划去重及标识原始主备角色。</summary>
        internal static string[] Combine(string primary, IReadOnlyList<string> urls, string legacy)
        {
            string[] backups = Values(urls, legacy);
            var result = new string[backups.Length + 1];
            result[0] = primary;
            Array.Copy(backups, 0, result, 1, backups.Length);
            return result;
        }
    }
}
