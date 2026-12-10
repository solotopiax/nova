/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  RankKitConfig.cs
 * author:    leiqiu
 * created:   2026/11/30
 * descrip:   排行榜 Kit 的启用标记与内置网络指令名
 ***************************************************************/

using System;
using NovaFramework.Runtime;

namespace NovaFramework.Kit.Network.GameRank.Runtime
{
    /// <summary>
    /// 配置中心按此类型记录排行榜 Kit 的启用状态，协议调用使用包内登记的指令名。
    /// </summary>
    [Serializable]
    public sealed class RankKitConfig : IKitConfig
    {
        /// <summary>
        /// 创建或更新成绩的指令名。
        /// </summary>
        public string UpsertCmdName => "GameRankUpsert";

        /// <summary>
        /// 触发公会榜计分的指令名。
        /// </summary>
        public string ReportPlayerScoreCmdName => "GameRankReportPlayerScore";

        /// <summary>
        /// 仅刷新 Payload 的指令名。
        /// </summary>
        public string RefreshPayloadCmdName => "GameRankRefreshPayload";

        /// <summary>
        /// 主动下榜的指令名。
        /// </summary>
        public string DeleteCmdName => "GameRankDelete";

        /// <summary>
        /// 查询主体名次的指令名。
        /// </summary>
        public string QueryCmdName => "GameRankQuery";

        /// <summary>
        /// 查询榜单区间的指令名。
        /// </summary>
        public string SelectNCmdName => "GameRankSelectN";

        /// <summary>
        /// 查询当前榜单配置的指令名。
        /// </summary>
        public string ConfigCmdName => "GameRankConfig";

        /// <summary>
        /// 配置窗口中显示的 Kit 名称。
        /// </summary>
        public string DisplayName => "Rank 排行榜";

        /// <summary>
        /// 供配置窗口创建排行榜 Kit 配置实例。
        /// </summary>
        public RankKitConfig() { }
    }
}
