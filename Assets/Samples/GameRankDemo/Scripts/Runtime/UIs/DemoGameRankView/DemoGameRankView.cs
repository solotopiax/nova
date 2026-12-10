/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  DemoGameRankView.cs
 * author:    leiqiu
 * created:   2026/11/30
 * descrip:   GameRank Kit 演示 View — 生命周期与公开接口
 *            演示登录取得 UID 后读取榜单配置、查询排名和更新成绩。
 ***************************************************************/

namespace NovaFramework.Kit.Network.GameRank.Samples.Runtime
{
    /// <summary>
    /// GameRank Kit 演示 View，派生自 BaseDemoView，使用标题栏、操作区和反馈区。
    /// 演示登录取得 UID 后调用七个排行榜接口。
    /// </summary>
    public sealed partial class DemoGameRankView : BaseDemoView
    {
        /// <summary>
        /// 视图初始化钩子，仅在首次创建实例时触发。
        /// 注册按钮点击与排名对象切换事件，设置标题与各按钮 API 副标题。
        /// 子类重写须调用 base.OnInit(userData)。
        /// </summary>
        /// <param name="userData">用户自定义数据。</param>
        protected override void OnInit(object userData)
        {
            base.OnInit(userData);

            SetTitle("GameRank 排行榜演示");

            if (m_LoginButton != null)
            {
                m_LoginButton.onClick.AddListener(OnLoginButtonClick);
                SetButtonApiHint(m_LoginButton, "Nova.Network.Kit<Login>().Async(uid, openId, forceNewAccount)");
            }

            if (m_ConfigButton != null)
            {
                m_ConfigButton.onClick.AddListener(OnConfigButtonClick);
                SetButtonApiHint(m_ConfigButton, "Nova.Network.Kit<Rank>().GetConfigAsync(rankType, subjectType)");
            }

            if (m_QueryButton != null)
            {
                m_QueryButton.onClick.AddListener(OnQueryButtonClick);
                SetButtonApiHint(m_QueryButton, "Nova.Network.Kit<Rank>().QueryAsync(rankId, subjectId)");
            }

            if (m_SelectNButton != null)
            {
                m_SelectNButton.onClick.AddListener(OnSelectNButtonClick);
                SetButtonApiHint(m_SelectNButton, "Nova.Network.Kit<Rank>().SelectRangeAsync(rankId, startRank, count, querySubjectId)");
            }

            if (m_UpsertButton != null)
            {
                m_UpsertButton.onClick.AddListener(OnUpsertButtonClick);
                SetButtonApiHint(m_UpsertButton, "Nova.Network.Kit<Rank>().UpsertAsync(rankId, subjectId, sortValue1, sortValue2, sortValue3, payload)");
            }

            if (m_RefreshButton != null)
            {
                m_RefreshButton.onClick.AddListener(OnRefreshButtonClick);
                SetButtonApiHint(m_RefreshButton, "Nova.Network.Kit<Rank>().UpdatePayloadAsync(rankId, payload, subjectId)");
            }

            if (m_DeleteButton != null)
            {
                m_DeleteButton.onClick.AddListener(OnDeleteButtonClick);
                SetButtonApiHint(m_DeleteButton, "Nova.Network.Kit<Rank>().RemoveAsync(rankId, subjectId)");
            }

            if (m_GuildReportButton != null)
            {
                m_GuildReportButton.onClick.AddListener(OnGuildReportButtonClick);
                SetButtonApiHint(m_GuildReportButton, "Nova.Network.Kit<Rank>().ReportPlayerScoreAsync(rankId, playerScore)");
            }

            m_DimensionRows.Add(m_FirstDimension);
            m_FirstDimension.ActionButton.onClick.AddListener(OnAddDimensionButtonClick);
            m_SubjectTypeDropdown.onValueChanged.AddListener(OnSubjectTypeChanged);
            ShowSubject(m_SubjectTypeDropdown.value);
        }

        /// <summary>
        /// 视图打开钩子，每次打开时显示操作提示。
        /// 子类重写须调用 base.OnOpen(userData)。
        /// </summary>
        /// <param name="userData">用户自定义数据。</param>
        public override void OnOpen(object userData)
        {
            base.OnOpen(userData);

            AppendFeedback("GameRank 排行榜演示已打开，请先点击登录取得 UID，再选择排名对象类型、填写榜单标识并调用接口。");
        }

        /// <summary>
        /// 视图关闭钩子，关闭时由基类清空反馈区。
        /// 子类重写须调用 base.OnClose(isShutdown, userData)。
        /// </summary>
        /// <param name="isShutdown">是否因视图管理器关闭而触发。</param>
        /// <param name="userData">用户自定义数据。</param>
        public override void OnClose(bool isShutdown, object userData)
        {
            base.OnClose(isShutdown, userData);
        }
    }
}
