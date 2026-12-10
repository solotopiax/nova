/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  DemoGameRankView.Methods.cs
 * author:    leiqiu
 * created:   2026/11/30
 * descrip:   GameRank Kit 演示 View — 私有方法
 *            登录、排行榜请求和页面反馈。
 ***************************************************************/

using System;
using System.Globalization;
using Cysharp.Threading.Tasks;
using NovaFramework.Kit.Network.GameLogin.Runtime;
using NovaFramework.Kit.Network.GameRank.Runtime;
using NovaFramework.Runtime;
using TMPro;

namespace NovaFramework.Kit.Network.GameRank.Samples.Runtime
{
    /// <summary>
    /// GameRank Kit 演示 View 的私有方法。
    /// 仅在发起请求的页面仍打开时显示返回结果。
    /// </summary>
    public sealed partial class DemoGameRankView
    {
        /// <summary>
        /// 一次区间查询在演示日志中最多展示的条目数。
        /// </summary>
        private const int c_MaxDisplayedRankEntries = 50;

        /// <summary>
        /// 选项顺序与排名对象类型下拉框一致。
        /// </summary>
        private static readonly string[] s_SubjectTypes = { "PLAYER", "GUILD", "NATION" };

        /// <summary>
        /// 登录按钮点击回调，启动异步登录流程。
        /// </summary>
        private void OnLoginButtonClick()
        {
            LoginAsync().Forget();
        }

        /// <summary>
        /// 查询当前榜单配置按钮点击回调。
        /// </summary>
        private void OnConfigButtonClick()
        {
            GetConfigAsync().Forget();
        }

        /// <summary>
        /// 查询主体名次按钮点击回调。
        /// </summary>
        private void OnQueryButtonClick()
        {
            QueryAsync().Forget();
        }

        /// <summary>
        /// 查询榜单区间按钮点击回调。
        /// </summary>
        private void OnSelectNButtonClick()
        {
            SelectRangeAsync().Forget();
        }

        /// <summary>
        /// 创建或更新成绩按钮点击回调。
        /// </summary>
        private void OnUpsertButtonClick()
        {
            UpsertAsync().Forget();
        }

        /// <summary>
        /// 仅刷新 Payload 按钮点击回调。
        /// </summary>
        private void OnRefreshButtonClick()
        {
            UpdatePayloadAsync().Forget();
        }

        /// <summary>
        /// 主动下榜按钮点击回调。
        /// </summary>
        private void OnDeleteButtonClick()
        {
            RemoveAsync().Forget();
        }

        /// <summary>
        /// 触发公会榜计分按钮点击回调。
        /// </summary>
        private void OnGuildReportButtonClick()
        {
            ReportPlayerScoreAsync().Forget();
        }

        /// <summary>
        /// 新增维度按钮点击回调，在表单中追加一组 Key / Value。
        /// </summary>
        private void OnAddDimensionButtonClick()
        {
            DemoRankDimensionRow row = Instantiate(m_FirstDimension, m_FirstDimension.transform.parent);
            row.ConfigureExtraRow(() =>
            {
                m_DimensionRows.Remove(row);
                row.gameObject.SetActive(false);
                Destroy(row.gameObject);
            });
            m_DimensionRows.Add(row);
        }

        /// <summary>
        /// 切换排名对象类型时分别记住公会和国家的上榜主体 ID。
        /// </summary>
        /// <param name="index">切换后的下拉框选项索引。</param>
        private void OnSubjectTypeChanged(int index)
        {
            m_SubjectIds[m_SubjectIndex] = m_SubjectIdInput.text;
            ShowSubject(index);
        }

        /// <summary>
        /// 使用填写的 UID 和 openId 登录，两项都留空时按设备登录。
        /// </summary>
        private async UniTaskVoid LoginAsync()
        {
            UIViewScope scope = OpenScope;
            string uid = m_UidInput.text.Trim();
            string openId = m_OpenIdInput.text.Trim();
            const bool forceNewAccount = false;
            AppendFeedback($"Nova.Network.Kit<Login>().Async(\"{uid}\", \"{openId}\", forceNewAccount={forceNewAccount}) → 登录中...");

            NetResponse<PbNetLoginResp> resp = await Nova.Network.Kit<Login>().Async(uid, openId, forceNewAccount);
            if (scope.IsDisposed)
            {
                return;
            }

            if (resp.IsSuccess)
            {
                string responseUid = resp.Data != null ? resp.Data.Uid : string.Empty;
                AppendFeedback($"登录成功，UID={responseUid}，可继续演示排行榜。", FeedbackLevel.Success);
            }
            else
            {
                AppendFeedback($"登录失败，ErrorCode={resp.ErrorCode}, ErrorMessage={resp.ErrorMessage}", FeedbackLevel.Error);
            }
        }

        /// <summary>
        /// 查询榜单配置，按后台的字段名称和选项显示结果。
        /// </summary>
        private async UniTaskVoid GetConfigAsync()
        {
            UIViewScope scope = OpenScope;
            string rankType = m_RankTypeInput.text.Trim();
            string subjectType = s_SubjectTypes[m_SubjectIndex];
            AppendFeedback($"Rank.GetConfigAsync → 请求  rank_type={rankType}，subject_type={subjectType}");

            NetResponse<PbNetRankConfigResp> resp = await Nova.Network.Kit<Rank>().GetConfigAsync(rankType, subjectType);
            if (scope.IsDisposed)
            {
                return;
            }

            if (!resp.IsSuccess)
            {
                AppendFeedback($"Rank.GetConfigAsync → IsSuccess=false，ErrorCode={resp.ErrorCode}，ErrorMessage={resp.ErrorMessage}", FeedbackLevel.Error);
                return;
            }

            PbRankClientConfig config = resp.Data.Config;
            if (config == null)
            {
                AppendFeedback("Rank.GetConfigAsync → 响应缺少榜单配置。", FeedbackLevel.Error);
                return;
            }

            int typeIndex = Array.IndexOf(s_SubjectTypes, config.SubjectType);
            string subject = typeIndex < 0 ? config.SubjectType : m_SubjectTypeDropdown.options[typeIndex].text;
            string updateRule = config.ScoreUpdateRule switch
            {
                "best_result" => "保留更优成绩",
                "latest_result" => "接受最新成绩",
                _ => config.ScoreUpdateRule
            };
            AppendFeedback($"Rank.GetConfigAsync → IsSuccess=true，榜单展示名称={config.DisplayName}", FeedbackLevel.Success);
            AppendFeedback($"榜单标识={config.RankType}，排名对象类型={subject}，启用榜单={config.Enabled}");
            AppendFeedback($"成绩更新方式={updateRule}，最多保留名次={config.MaxRetainedEntries}");
            AppendFeedback($"单次查询上限={config.MaxDisplayEntries} 条，附加展示数据上限={config.MaxPayloadBytes} 字节");
            for (int i = 0; i < config.RankingMetrics.Count; i++)
            {
                PbRankConfigMetric metric = config.RankingMetrics[i];
                string condition = $"条件 {i + 1}（{metric.Slot.ToUpperInvariant()}）";
                string direction = metric.SortOrder switch
                {
                    "higher_first" => "数值越高排名越前",
                    "lower_first" => "数值越低排名越前",
                    _ => metric.SortOrder
                };
                AppendFeedback(metric.Enabled
                    ? $"{condition} · 运营展示名称={metric.DisplayName}，排序方向={direction}"
                    : $"{condition} · 未启用");
            }
        }

        /// <summary>
        /// 查询当前玩家或指定主体在榜单中的名次。
        /// </summary>
        private async UniTaskVoid QueryAsync()
        {
            UIViewScope scope = OpenScope;
            PbRankID rankId = ReadRankId();
            string subjectId = ReadSubjectId();
            AppendFeedback($"Rank.QueryAsync → 请求  {Describe(rankId)}，subject_id={DisplayValue(subjectId)}");

            NetResponse<PbNetRankQueryResp> resp = await Nova.Network.Kit<Rank>().QueryAsync(rankId, subjectId);
            if (scope.IsDisposed)
            {
                return;
            }

            if (!resp.IsSuccess)
            {
                AppendFeedback($"Rank.QueryAsync → IsSuccess=false，ErrorCode={resp.ErrorCode}，ErrorMessage={resp.ErrorMessage}", FeedbackLevel.Error);
                return;
            }

            AppendFeedback($"Rank.QueryAsync → IsSuccess=true，{FormatEntry(resp.Data.Self)}", FeedbackLevel.Success);
        }

        /// <summary>
        /// 按起始名次和查询条数读取榜单区间。公会榜可省略主体 ID。
        /// </summary>
        private async UniTaskVoid SelectRangeAsync()
        {
            if (!long.TryParse(m_BeginRankInput.text, NumberStyles.Integer, CultureInfo.InvariantCulture, out long startRank))
            {
                AppendFeedback("请在「起始名次」填写整数。", FeedbackLevel.Warn);
                return;
            }

            if (!long.TryParse(m_QueryCountInput.text, NumberStyles.Integer, CultureInfo.InvariantCulture, out long count))
            {
                AppendFeedback("请在「查询条数」填写整数。", FeedbackLevel.Warn);
                return;
            }

            UIViewScope scope = OpenScope;
            PbRankID rankId = ReadRankId();
            string querySubjectId = ReadSubjectId();
            AppendFeedback(
                $"Rank.SelectRangeAsync → 请求  {Describe(rankId)}，begin_rank={startRank}，n={count}，self_subject_id={DisplayValue(querySubjectId)}");

            NetResponse<PbNetRankSelectNResp> resp = await Nova.Network.Kit<Rank>().SelectRangeAsync(
                rankId, startRank, count, querySubjectId);
            if (scope.IsDisposed)
            {
                return;
            }

            if (!resp.IsSuccess)
            {
                AppendFeedback($"Rank.SelectRangeAsync → IsSuccess=false，ErrorCode={resp.ErrorCode}，ErrorMessage={resp.ErrorMessage}", FeedbackLevel.Error);
                return;
            }

            PbNetRankSelectNResp page = resp.Data;
            AppendFeedback($"Rank.SelectRangeAsync → IsSuccess=true，从第 {startRank} 名起查询最多 {count} 条，返回 {page.Entries.Count} 条",
                FeedbackLevel.Success);
            int shown = Math.Min(page.Entries.Count, c_MaxDisplayedRankEntries);
            for (int i = 0; i < shown; i++)
            {
                AppendFeedback(FormatEntry(page.Entries[i]));
            }

            if (shown < page.Entries.Count)
            {
                AppendFeedback($"演示日志显示前 {shown} 条，另有 {page.Entries.Count - shown} 条未显示。");
            }

            if (querySubjectId.Length > 0)
            {
                AppendFeedback("self · " + FormatEntry(page.Self));
            }

            if (page.Country.Length > 0)
            {
                AppendFeedback("country=" + page.Country);
            }
        }

        /// <summary>
        /// 使用三个排序条件创建或更新成绩，业务 JSON 留空时保留原有 Payload。
        /// </summary>
        private async UniTaskVoid UpsertAsync()
        {
            if (!TryReadScore(m_W1Input.text, 1, out long sortValue1)
                || !TryReadScore(m_W2Input.text, 2, out long sortValue2)
                || !TryReadScore(m_W3Input.text, 3, out long sortValue3))
            {
                return;
            }

            UIViewScope scope = OpenScope;
            PbRankID rankId = ReadRankId();
            string subjectId = ReadSubjectId();
            string payload = string.IsNullOrEmpty(m_PayloadInput.text) ? null : m_PayloadInput.text;
            string payloadFields = payload == null ? "update_payload=false" : $"update_payload=true，payload={payload}";
            AppendFeedback(
                $"Rank.UpsertAsync → 请求  {Describe(rankId)}，subject_id={DisplayValue(subjectId)}，w1={sortValue1}，w2={sortValue2}，w3={sortValue3}，{payloadFields}");

            NetResponse<PbNetRankUpsertResp> resp = await Nova.Network.Kit<Rank>().UpsertAsync(
                rankId, subjectId, sortValue1, sortValue2, sortValue3, payload);
            if (scope.IsDisposed)
            {
                return;
            }

            if (!resp.IsSuccess)
            {
                AppendFeedback($"Rank.UpsertAsync → IsSuccess=false，ErrorCode={resp.ErrorCode}，ErrorMessage={resp.ErrorMessage}", FeedbackLevel.Error);
                return;
            }

            PbNetRankUpsertResp result = resp.Data;
            AppendFeedback($"Rank.UpsertAsync → IsSuccess=true，outcome={result.Outcome}，{FormatEntry(result.Entry)}",
                FeedbackLevel.Success);
        }

        /// <summary>
        /// 更新已上榜主体的业务 JSON，留空时清空 Payload。
        /// </summary>
        private async UniTaskVoid UpdatePayloadAsync()
        {
            UIViewScope scope = OpenScope;
            PbRankID rankId = ReadRankId();
            string subjectId = ReadSubjectId();
            string payload = m_PayloadInput.text;
            AppendFeedback(
                $"Rank.UpdatePayloadAsync → 请求  {Describe(rankId)}，subject_id={DisplayValue(subjectId)}，payload={DisplayValue(payload)}");

            NetResponse<PbNetRankRefreshPayloadResp> resp = await Nova.Network.Kit<Rank>().UpdatePayloadAsync(
                rankId, payload, subjectId);
            if (scope.IsDisposed)
            {
                return;
            }

            if (!resp.IsSuccess)
            {
                AppendFeedback($"Rank.UpdatePayloadAsync → IsSuccess=false，ErrorCode={resp.ErrorCode}，ErrorMessage={resp.ErrorMessage}", FeedbackLevel.Error);
                return;
            }

            PbNetRankRefreshPayloadResp result = resp.Data;
            AppendFeedback(
                $"Rank.UpdatePayloadAsync → IsSuccess=true，idempotent={result.Idempotent}，{FormatEntry(result.Entry, ranked: false)}",
                FeedbackLevel.Success);
        }

        /// <summary>
        /// 将指定主体从当前榜单移除。
        /// </summary>
        private async UniTaskVoid RemoveAsync()
        {
            UIViewScope scope = OpenScope;
            PbRankID rankId = ReadRankId();
            string subjectId = ReadSubjectId();
            AppendFeedback($"Rank.RemoveAsync → 请求  {Describe(rankId)}，subject_id={DisplayValue(subjectId)}");

            NetResponse<PbNetRankDeleteResp> resp = await Nova.Network.Kit<Rank>().RemoveAsync(rankId, subjectId);
            if (scope.IsDisposed)
            {
                return;
            }

            if (!resp.IsSuccess)
            {
                AppendFeedback($"Rank.RemoveAsync → IsSuccess=false，ErrorCode={resp.ErrorCode}，ErrorMessage={resp.ErrorMessage}", FeedbackLevel.Error);
                return;
            }

            bool deleted = resp.Data.Deleted;
            AppendFeedback($"Rank.RemoveAsync → IsSuccess=true，deleted={deleted}，{(deleted ? "已下榜" : "原本就未上榜")}", FeedbackLevel.Success);
        }

        /// <summary>
        /// 按当前玩家的成员关系触发公会榜计分，显示服务端回执。
        /// </summary>
        private async UniTaskVoid ReportPlayerScoreAsync()
        {
            if (!TryReadScore(m_W1Input.text, 1, out long playerScore))
            {
                return;
            }

            UIViewScope scope = OpenScope;
            PbRankID rankId = ReadRankId();
            AppendFeedback($"Rank.ReportPlayerScoreAsync → 请求  {Describe(rankId)}，w1={playerScore}");

            NetResponse<PbNetRankReportPlayerScoreResp> resp = await Nova.Network.Kit<Rank>().ReportPlayerScoreAsync(
                rankId, playerScore);
            if (scope.IsDisposed)
            {
                return;
            }

            if (!resp.IsSuccess)
            {
                AppendFeedback($"Rank.ReportPlayerScoreAsync → IsSuccess=false，ErrorCode={resp.ErrorCode}，ErrorMessage={resp.ErrorMessage}", FeedbackLevel.Error);
                return;
            }

            PbNetRankReportPlayerScoreResp result = resp.Data;
            AppendFeedback(
                $"Rank.ReportPlayerScoreAsync → IsSuccess=true，disposition={result.Disposition}，event_id={result.EventId}。可用「查询主体名次」查看公会成绩。",
                FeedbackLevel.Success);
        }

        /// <summary>
        /// 显示榜单条目的名次、主体、排序条件和业务 JSON。仅刷新 Payload 时不计算名次。
        /// </summary>
        /// <param name="entry">服务端返回的榜单条目。</param>
        /// <param name="ranked">本次操作是否计算名次。</param>
        /// <returns>反馈区展示的榜单条目或未上榜提示。</returns>
        private static string FormatEntry(PbRankEntry entry, bool ranked = true)
        {
            if (entry == null)
            {
                return "未上榜";
            }

            string rank = ranked
                ? (entry.Rank > 0 ? $"第 {entry.Rank} 名" : "未上榜")
                : "本次未计算名次";
            string text = $"{rank} · 上榜主体 ID={entry.SubjectId}，条件 1（W1）={entry.W1}，" +
                $"条件 2（W2）={entry.W2}，条件 3（W3）={entry.W3}，payload={DisplayValue(entry.Payload)}";
            return entry.GuildInfo == null ? text : $"{text}，guild_info={entry.GuildInfo}";
        }

        /// <summary>
        /// 按协议字段显示本次请求的榜单参数。
        /// </summary>
        /// <param name="rankId">本次请求的榜单定位。</param>
        /// <returns>反馈区展示的榜单参数。</returns>
        private static string Describe(PbRankID rankId)
        {
            return $"rank_type={rankId.RankType}，subject_type={rankId.SubjectType}，instance_id={DisplayValue(rankId.InstanceId)}，dimensions={rankId.Dimensions}";
        }

        /// <summary>
        /// 用引号显示空字符串，便于区分清空、未指定与零值。
        /// </summary>
        /// <param name="value">待显示的协议字段值。</param>
        /// <returns>非空时显示原值，空值显示为空引号。</returns>
        private static string DisplayValue(string value)
        {
            return string.IsNullOrEmpty(value) ? "\"\"" : value;
        }

        /// <summary>
        /// 玩家使用登录身份，公会和国家显示对应的主体 ID 输入框。
        /// </summary>
        /// <param name="index">当前的排名对象类型索引。</param>
        private void ShowSubject(int index)
        {
            m_SubjectIndex = index;
            string subject = s_SubjectTypes[index];
            m_SubjectIdInput.transform.parent.gameObject.SetActive(subject != "PLAYER");
            ((TMP_Text)m_SubjectIdInput.placeholder).text = subject == "GUILD" ? "填写公会 ID，查询榜单区间时可留空" : "填写国家 ID";
            m_SubjectIdInput.SetTextWithoutNotify(m_SubjectIds[index]);
        }

        /// <summary>
        /// 从表单读取榜单标识、排名对象类型、期次和通用维度。
        /// </summary>
        /// <returns>按表单组装的榜单定位。</returns>
        private PbRankID ReadRankId()
        {
            var rankId = new PbRankID
            {
                RankType = m_RankTypeInput.text.Trim(),
                SubjectType = s_SubjectTypes[m_SubjectIndex],
                InstanceId = m_InstanceIdInput.text.Trim(),
            };
            foreach (DemoRankDimensionRow row in m_DimensionRows)
            {
                PbRankDimension dimension = row.ReadDimension();
                if (dimension != null)
                {
                    rankId.Dimensions.Add(dimension);
                }
            }

            return rankId;
        }

        /// <summary>
        /// 玩家使用当前 UID，公会和国家使用表单中的上榜主体 ID。
        /// </summary>
        /// <returns>当前 UID 或手填的上榜主体 ID。</returns>
        private string ReadSubjectId()
        {
            return s_SubjectTypes[m_SubjectIndex] == "PLAYER" ? NetService.UID : m_SubjectIdInput.text.Trim();
        }

        /// <summary>
        /// 读取排序条件的 64 位整数值，W2、W3 留空时使用 0。
        /// </summary>
        /// <param name="text">排序条件的输入文本。</param>
        /// <param name="slot">排序条件序号，从 1 开始。</param>
        /// <param name="score">填写的整数或可省略条件的默认值 0。</param>
        /// <returns>输入有效时返回 true。</returns>
        private bool TryReadScore(string text, int slot, out long score)
        {
            score = 0;
            if (slot > 1 && string.IsNullOrWhiteSpace(text))
            {
                return true;
            }

            if (long.TryParse(text, NumberStyles.Integer, CultureInfo.InvariantCulture, out score))
            {
                return true;
            }

            AppendFeedback($"请在「条件 {slot}（W{slot}）」填写整数。", FeedbackLevel.Warn);
            return false;
        }
    }
}
