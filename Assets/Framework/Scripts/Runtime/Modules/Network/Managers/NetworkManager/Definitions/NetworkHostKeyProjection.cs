/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  NetworkHostKeyProjection.cs
 * author:    taoye
 * created:   2026/12/29
 * descrip:   域名表的兼容键约定
 ***************************************************************/

using System;
using System.Globalization;

namespace NovaFramework.Runtime
{
    /// <summary>
    /// 保留旧 Luban Map 的三列布局和通用行主键。额外地址使用独立的内部键，
    /// 让旧读取器仍能按 Name 取得原主备，且不会为内部键生成 C# 快捷属性。
    /// </summary>
    internal static class NetworkHostKeyProjection
    {
        private const string Marker = "@nova:";
        private const string BackupMarker = Marker + "backup:";

        /// <summary>项目的逻辑名称不能占用内部键，也不能通过 NetCmd 指向另一地区的内部行。</summary>
        internal static bool IsReserved(string name) =>
            name?.IndexOf(Marker, StringComparison.OrdinalIgnoreCase) >= 0;

        /// <summary>识别第二个及之后的备用地址行，避免将它们当成独立的业务域名。</summary>
        internal static bool IsBackup(string name) =>
            name.IndexOf(BackupMarker, StringComparison.OrdinalIgnoreCase) >= 0;

        /// <summary>空国家码保留原名，已规范的国家码各自占用一个不冲突的键。</summary>
        internal static string RouteKey(string name, string country) =>
            string.IsNullOrEmpty(country) ? name : name + Marker + country;

        /// <summary>首个备用保留在原行，第二个起按配置顺序从 2 连续编号。</summary>
        internal static string BackupKey(string routeKey, int number) =>
            routeKey + BackupMarker + number.ToString(CultureInfo.InvariantCulture);
    }
}
