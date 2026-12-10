/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  Rank.cs
 * author:    leiqiu
 * created:   2026/11/30
 * descrip:   标准 App 排行榜的协议调用
 ***************************************************************/

using Cysharp.Threading.Tasks;
using NovaFramework.Runtime;

namespace NovaFramework.Kit.Network.GameRank.Runtime
{
    /// <summary>
    /// 标准 App 的排行榜业务入口，通过 Nova.Network.Kit&lt;Rank&gt;() 取得。
    /// </summary>
    public sealed class Rank
    {
        /// <summary>
        /// 读取排行榜指令配置。
        /// </summary>
        /// <returns>当前排行榜 Kit 配置。</returns>
        private static RankKitConfig ResolveConfig()
        {
            RankKitConfig rankKitConfig = Nova.Config.GetKitConfig<RankKitConfig>();
            if (rankKitConfig == null)
            {
                throw new KitConfigMissingException(typeof(RankKitConfig).FullName);
            }
            return rankKitConfig;
        }

        /// <summary>
        /// 创建或更新成绩。payload 为 null 时保留已有 Payload，空字符串表示清空。
        /// </summary>
        /// <param name="rankId">榜单定位，包含榜单标识、主体类型、期次和通用维度。</param>
        /// <param name="subjectId">上榜主体 ID。玩家榜传当前登录 UID。</param>
        /// <param name="sortValue1">第一排序条件的成绩。</param>
        /// <param name="sortValue2">第二排序条件的成绩，未启用时使用 0。</param>
        /// <param name="sortValue3">第三排序条件的成绩，未启用时使用 0。</param>
        /// <param name="payload">业务 JSON。null 保留已有数据，空字符串清空数据。</param>
        /// <returns>包含写入结果和榜单条目，失败时包含错误信息。</returns>
        public UniTask<NetResponse<PbNetRankUpsertResp>> UpsertAsync(
            PbRankID rankId, string subjectId, long sortValue1, long sortValue2 = 0, long sortValue3 = 0, string payload = null)
        {
            return SendUpsertAsync(rankId, subjectId, sortValue1, sortValue2, sortValue3, payload);
        }

        /// <summary>
        /// 触发公会榜计分。成员积分使用当前绝对分数，收到回执后可查询主体名次。
        /// </summary>
        /// <param name="rankId">榜单定位，包含榜单标识、主体类型、期次和通用维度。</param>
        /// <param name="playerScore">成员积分规则使用玩家当前绝对分数。公会详情总分规则由服务端读取积分。</param>
        /// <returns>包含计分状态和事件编号的回执，最终名次可通过查询取得。</returns>
        public UniTask<NetResponse<PbNetRankReportPlayerScoreResp>> ReportPlayerScoreAsync(PbRankID rankId, long playerScore)
        {
            return SendReportPlayerScoreAsync(rankId, playerScore);
        }

        /// <summary>
        /// 仅刷新 Payload。空字符串会清空已上榜主体的 Payload，回包 rank 为 0 表示未计算名次。
        /// </summary>
        /// <param name="rankId">榜单定位，包含榜单标识、主体类型、期次和通用维度。</param>
        /// <param name="payload">业务 JSON。传空字符串可清空，Protobuf 字符串不支持 null。</param>
        /// <param name="subjectId">上榜主体 ID。玩家榜传当前登录 UID。</param>
        /// <returns>包含业务数据或服务端错误信息的响应。</returns>
        public UniTask<NetResponse<PbNetRankRefreshPayloadResp>> UpdatePayloadAsync(
            PbRankID rankId, string payload, string subjectId)
        {
            return SendUpdatePayloadAsync(rankId, payload, subjectId);
        }

        /// <summary>
        /// 主动下榜。成功响应中的 deleted 为 false 表示主体原本就未上榜。
        /// </summary>
        /// <param name="rankId">榜单定位，包含榜单标识、主体类型、期次和通用维度。</param>
        /// <param name="subjectId">上榜主体 ID。玩家榜传当前登录 UID。</param>
        /// <returns>包含是否实际下榜或失败原因。</returns>
        public UniTask<NetResponse<PbNetRankDeleteResp>> RemoveAsync(PbRankID rankId, string subjectId)
        {
            return SendRemoveAsync(rankId, subjectId);
        }

        /// <summary>
        /// 查询主体名次。空 self 或 rank 为 0 表示未上榜。
        /// </summary>
        /// <param name="rankId">榜单定位，包含榜单标识、主体类型、期次和通用维度。</param>
        /// <param name="subjectId">上榜主体 ID。玩家榜传当前登录 UID。</param>
        /// <returns>包含主体条目或失败原因。空主体条目或名次为 0 表示未上榜。</returns>
        public UniTask<NetResponse<PbNetRankQueryResp>> QueryAsync(PbRankID rankId, string subjectId)
        {
            return SendQueryAsync(rankId, subjectId);
        }

        /// <summary>
        /// 查询榜单区间和指定主体的名次。从 startRank（起始于 1）读取最多 count 条，count 为 1～1000。
        /// </summary>
        /// <param name="rankId">榜单定位，包含榜单标识、主体类型、期次和通用维度。</param>
        /// <param name="startRank">要读取的起始名次，从 1 开始。</param>
        /// <param name="count">最多返回的条数，范围为 1～1000。</param>
        /// <param name="querySubjectId">玩家榜传当前登录 UID，公会榜传公会 ID，国家榜传国家代码。</param>
        /// <returns>包含区间条目、指定主体及所用国家，失败时包含错误信息。</returns>
        public UniTask<NetResponse<PbNetRankSelectNResp>> SelectRangeAsync(
            PbRankID rankId, long startRank, long count, string querySubjectId)
        {
            return SendSelectRangeAsync(rankId, startRank, count, querySubjectId);
        }

        /// <summary>
        /// 只查询公会榜的区间条目。
        /// </summary>
        /// <param name="guildRankId">排名对象类型为 GUILD 的榜单定位。</param>
        /// <param name="startRank">要读取的起始名次，从 1 开始。</param>
        /// <param name="count">最多返回的条数，范围为 1～1000。</param>
        /// <returns>包含区间条目及所用国家，失败时包含错误信息。</returns>
        public UniTask<NetResponse<PbNetRankSelectNResp>> SelectGuildEntriesAsync(
            PbRankID guildRankId, long startRank, long count)
        {
            return SendSelectRangeAsync(guildRankId, startRank, count, string.Empty);
        }

        /// <summary>
        /// 查询当前榜单配置，包括排序条件、最多保留名次和附加展示数据上限。
        /// </summary>
        /// <param name="rankType">当前 App 后台启用的榜单标识。</param>
        /// <param name="subjectType">排名对象类型。</param>
        /// <returns>包含业务数据或服务端错误信息的响应。</returns>
        public UniTask<NetResponse<PbNetRankConfigResp>> GetConfigAsync(string rankType, string subjectType)
        {
            return SendGetConfigAsync(rankType, subjectType);
        }

        /// <summary>
        /// 创建或更新指定主体的成绩和业务数据。
        /// </summary>
        /// <param name="rankId">榜单定位，包含榜单标识、主体类型、期次和通用维度。</param>
        /// <param name="subjectId">上榜主体 ID。玩家榜传当前登录 UID。</param>
        /// <param name="sortValue1">第一排序条件的成绩。</param>
        /// <param name="sortValue2">第二排序条件的成绩，未启用时使用 0。</param>
        /// <param name="sortValue3">第三排序条件的成绩，未启用时使用 0。</param>
        /// <param name="payload">业务 JSON。null 保留已有数据，空字符串清空数据。</param>
        /// <returns>包含写入结果和榜单条目，失败时包含错误信息。</returns>
        private async UniTask<NetResponse<PbNetRankUpsertResp>> SendUpsertAsync(
            PbRankID rankId, string subjectId, long sortValue1, long sortValue2, long sortValue3, string payload)
        {
            RankKitConfig rankKitConfig = ResolveConfig();

            var body = new PbNetRankUpsertReq
            {
                Head = NetBuilder.BuildHeader(),
                RankId = rankId,
                SubjectId = subjectId ?? string.Empty,
                W1 = sortValue1,
                W2 = sortValue2,
                W3 = sortValue3,
                UpdatePayload = payload != null,
                Payload = payload ?? string.Empty,
            };
            INetworkCmdRow cmdRow = Nova.Network.ResolveNetCmdRow(rankKitConfig.UpsertCmdName);
            return await NetService.SendAsync(cmdRow, body, PbNetRankUpsertResp.Parser);
        }

        /// <summary>
        /// 按玩家当前分数触发公会榜计分。
        /// </summary>
        /// <param name="rankId">榜单定位，包含榜单标识、主体类型、期次和通用维度。</param>
        /// <param name="playerScore">成员积分规则使用玩家当前绝对分数。公会详情总分规则由服务端读取积分。</param>
        /// <returns>包含计分状态和事件编号的回执，最终名次可通过查询取得。</returns>
        private async UniTask<NetResponse<PbNetRankReportPlayerScoreResp>> SendReportPlayerScoreAsync(
            PbRankID rankId, long playerScore)
        {
            RankKitConfig rankKitConfig = ResolveConfig();

            var body = new PbNetRankReportPlayerScoreReq
            {
                Head = NetBuilder.BuildHeader(),
                RankId = rankId,
                W1 = playerScore,
            };
            INetworkCmdRow cmdRow = Nova.Network.ResolveNetCmdRow(rankKitConfig.ReportPlayerScoreCmdName);
            return await NetService.SendAsync(cmdRow, body, PbNetRankReportPlayerScoreResp.Parser);
        }

        /// <summary>
        /// 更新指定条目的业务 JSON。
        /// </summary>
        /// <param name="rankId">榜单定位，包含榜单标识、主体类型、期次和通用维度。</param>
        /// <param name="payload">业务 JSON，传空字符串可清空。</param>
        /// <param name="subjectId">上榜主体 ID。玩家榜传当前登录 UID。</param>
        /// <returns>包含业务数据或服务端错误信息的响应。</returns>
        private async UniTask<NetResponse<PbNetRankRefreshPayloadResp>> SendUpdatePayloadAsync(
            PbRankID rankId, string payload, string subjectId)
        {
            RankKitConfig rankKitConfig = ResolveConfig();

            var body = new PbNetRankRefreshPayloadReq
            {
                Head = NetBuilder.BuildHeader(),
                RankId = rankId,
                SubjectId = subjectId ?? string.Empty,
                Payload = payload,
            };
            INetworkCmdRow cmdRow = Nova.Network.ResolveNetCmdRow(rankKitConfig.RefreshPayloadCmdName);
            return await NetService.SendAsync(cmdRow, body, PbNetRankRefreshPayloadResp.Parser);
        }

        /// <summary>
        /// 移除指定榜单条目。
        /// </summary>
        /// <param name="rankId">榜单定位，包含榜单标识、主体类型、期次和通用维度。</param>
        /// <param name="subjectId">上榜主体 ID。玩家榜传当前登录 UID。</param>
        /// <returns>包含是否实际下榜或失败原因。</returns>
        private async UniTask<NetResponse<PbNetRankDeleteResp>> SendRemoveAsync(PbRankID rankId, string subjectId)
        {
            RankKitConfig rankKitConfig = ResolveConfig();

            var body = new PbNetRankDeleteReq
            {
                Head = NetBuilder.BuildHeader(),
                RankId = rankId,
                SubjectId = subjectId ?? string.Empty,
            };
            INetworkCmdRow cmdRow = Nova.Network.ResolveNetCmdRow(rankKitConfig.DeleteCmdName);
            return await NetService.SendAsync(cmdRow, body, PbNetRankDeleteResp.Parser);
        }

        /// <summary>
        /// 读取指定主体的榜单条目。
        /// </summary>
        /// <param name="rankId">榜单定位，包含榜单标识、主体类型、期次和通用维度。</param>
        /// <param name="subjectId">上榜主体 ID。玩家榜传当前登录 UID。</param>
        /// <returns>包含主体条目或失败原因。空主体条目或名次为 0 表示未上榜。</returns>
        private async UniTask<NetResponse<PbNetRankQueryResp>> SendQueryAsync(PbRankID rankId, string subjectId)
        {
            RankKitConfig rankKitConfig = ResolveConfig();

            var body = new PbNetRankQueryReq
            {
                Head = NetBuilder.BuildHeader(),
                RankId = rankId,
                SubjectId = subjectId ?? string.Empty,
            };
            INetworkCmdRow cmdRow = Nova.Network.ResolveNetCmdRow(rankKitConfig.QueryCmdName);
            return await NetService.SendAsync(cmdRow, body, PbNetRankQueryResp.Parser);
        }

        /// <summary>
        /// 读取指定区间和自身的榜单条目。
        /// </summary>
        /// <param name="rankId">榜单定位，包含榜单标识、主体类型、期次和通用维度。</param>
        /// <param name="startRank">要读取的起始名次，从 1 开始。</param>
        /// <param name="count">最多返回的条数，范围为 1～1000。</param>
        /// <param name="querySubjectId">要查询名次的主体 ID。公会榜只查区间条目时传空字符串。</param>
        /// <returns>包含区间条目、指定主体及所用国家，失败时包含错误信息。</returns>
        private async UniTask<NetResponse<PbNetRankSelectNResp>> SendSelectRangeAsync(
            PbRankID rankId, long startRank, long count, string querySubjectId)
        {
            RankKitConfig rankKitConfig = ResolveConfig();

            var body = new PbNetRankSelectNReq
            {
                Head = NetBuilder.BuildHeader(),
                RankId = rankId,
                BeginRank = startRank,
                N = count,
                SelfSubjectId = querySubjectId ?? string.Empty,
            };
            INetworkCmdRow cmdRow = Nova.Network.ResolveNetCmdRow(rankKitConfig.SelectNCmdName);
            return await NetService.SendAsync(cmdRow, body, PbNetRankSelectNResp.Parser);
        }

        /// <summary>
        /// 读取榜单标识和排名对象类型对应的配置。
        /// </summary>
        /// <param name="rankType">当前 App 后台启用的榜单标识。</param>
        /// <param name="subjectType">排名对象类型。</param>
        /// <returns>包含业务数据或服务端错误信息的响应。</returns>
        private async UniTask<NetResponse<PbNetRankConfigResp>> SendGetConfigAsync(string rankType, string subjectType)
        {
            RankKitConfig rankKitConfig = ResolveConfig();

            var body = new PbNetRankConfigReq
            {
                Head = NetBuilder.BuildHeader(),
                RankType = rankType ?? string.Empty,
                SubjectType = subjectType ?? string.Empty,
            };
            INetworkCmdRow cmdRow = Nova.Network.ResolveNetCmdRow(rankKitConfig.ConfigCmdName);
            return await NetService.SendAsync(cmdRow, body, PbNetRankConfigResp.Parser);
        }
    }
}
