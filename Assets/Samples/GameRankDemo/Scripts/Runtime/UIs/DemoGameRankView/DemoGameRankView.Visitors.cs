/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  DemoGameRankView.Visitors.cs
 * author:    leiqiu
 * created:   2026/11/30
 * descrip:   GameRank Kit 演示 View — 字段与属性
 ***************************************************************/

using System.Collections.Generic;
using TMPro;
using UnityEngine;
using UnityEngine.UI;

namespace NovaFramework.Kit.Network.GameRank.Samples.Runtime
{
    /// <summary>
    /// GameRank Kit 演示 View 的字段声明。
    /// </summary>
    public sealed partial class DemoGameRankView
    {
        /// <summary>
        /// UID 输入框，留空时按设备或 openId 登录。
        /// </summary>

        [SerializeField] private TMP_InputField m_UidInput;

        /// <summary>
        /// openId 输入框，可填写已绑定账号的 openId。
        /// </summary>

        [SerializeField] private TMP_InputField m_OpenIdInput;

        /// <summary>
        /// 登录按钮，点击后取得后续排行榜操作使用的 UID。
        /// </summary>

        [SerializeField] private Button m_LoginButton;

        /// <summary>
        /// 选择玩家、公会或国家作为排名对象。
        /// </summary>

        [SerializeField] private TMP_Dropdown m_SubjectTypeDropdown;

        /// <summary>
        /// 填写后台已启用的榜单标识。
        /// </summary>

        [SerializeField] private TMP_InputField m_RankTypeInput;

        /// <summary>
        /// 填写当前期次，留空时使用服务端默认期次。
        /// </summary>

        [SerializeField] private TMP_InputField m_InstanceIdInput;

        /// <summary>
        /// 首组通用维度输入行，也是新增维度的模板。
        /// </summary>

        [SerializeField] private DemoRankDimensionRow m_FirstDimension;

        /// <summary>
        /// 填写公会 ID 或国家代码。玩家榜从登录状态取 UID。
        /// </summary>

        [SerializeField] private TMP_InputField m_SubjectIdInput;

        /// <summary>
        /// 填写第一排序条件的 64 位整数值。
        /// </summary>

        [SerializeField] private TMP_InputField m_W1Input;

        /// <summary>
        /// 填写第二排序条件，留空使用 0。
        /// </summary>

        [SerializeField] private TMP_InputField m_W2Input;

        /// <summary>
        /// 填写第三排序条件，留空使用 0。
        /// </summary>

        [SerializeField] private TMP_InputField m_W3Input;

        /// <summary>
        /// 填写随成绩提交或单独更新的业务 JSON。
        /// </summary>

        [SerializeField] private TMP_InputField m_PayloadInput;

        /// <summary>
        /// 查询当前榜单的排序规则和容量等配置。
        /// </summary>

        [SerializeField] private Button m_ConfigButton;

        /// <summary>
        /// 查询指定主体在当前榜单中的名次。
        /// </summary>

        [SerializeField] private Button m_QueryButton;

        /// <summary>
        /// 填写区间查询的起始名次，从 1 开始。
        /// </summary>

        [SerializeField] private TMP_InputField m_BeginRankInput;

        /// <summary>
        /// 填写区间查询最多返回的条数，范围为 1～1000。
        /// </summary>

        [SerializeField] private TMP_InputField m_QueryCountInput;

        /// <summary>
        /// 使用起始名次和查询条数读取榜单区间。
        /// </summary>

        [SerializeField] private Button m_SelectNButton;

        /// <summary>
        /// 创建或更新当前主体的成绩和业务 JSON。
        /// </summary>

        [SerializeField] private Button m_UpsertButton;

        /// <summary>
        /// 单独更新或清空已上榜主体的业务 JSON。
        /// </summary>

        [SerializeField] private Button m_RefreshButton;

        /// <summary>
        /// 将指定主体从当前榜单移除。
        /// </summary>

        [SerializeField] private Button m_DeleteButton;

        /// <summary>
        /// 按公会榜配置触发成员计分。
        /// </summary>

        [SerializeField] private Button m_GuildReportButton;

        /// <summary>
        /// 按下拉框的选项顺序保留各排名对象的主体 ID。
        /// </summary>
        private readonly string[] m_SubjectIds = { "", "", "CN" };

        /// <summary>
        /// 页面上当前显示的通用维度输入行。
        /// </summary>
        private readonly List<DemoRankDimensionRow> m_DimensionRows = new List<DemoRankDimensionRow>();

        /// <summary>
        /// 当前选中的排名对象类型索引。
        /// </summary>
        private int m_SubjectIndex;
    }
}
