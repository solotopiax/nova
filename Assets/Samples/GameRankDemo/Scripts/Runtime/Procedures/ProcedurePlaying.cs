/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  ProcedurePlaying.cs
 * author:    taoye
 * created:   2026/3/12
 * descrip:   游戏进行流程
 *            职责：游戏主逻辑运行阶段。
 *            打开排行榜演示页面，离开时关闭本次打开的视图。
 ***************************************************************/

using NovaFramework.Runtime;
using ProcedureOwner = NovaFramework.Runtime.IFsm<NovaFramework.Runtime.IProcedureManager>;

namespace NovaFramework.Kit.Network.GameRank.Samples.Runtime
{
    /// <summary>
    /// 游戏进行流程。游戏主逻辑运行阶段。
    /// </summary>
    public class ProcedurePlaying : ProcedureBase
    {
        /// <summary>
        /// 本次打开的排行榜示例页面序列编号。
        /// </summary>
        private int m_DemoGameRankViewSerialID = -1;

        /// <summary>
        /// 进入流程时订阅打开失败事件，并打开排行榜示例页面。
        /// </summary>
        /// <param name="procedureOwner">流程持有者。</param>
        protected override void OnEnter(ProcedureOwner procedureOwner)
        {
            base.OnEnter(procedureOwner);

            Log.Debug(LogTag.Procedure, "ProcedurePlaying — 进入游戏主循环。");

            if (Nova.UI == null)
            {
                Log.Error(LogTag.UI, "ProcedurePlaying — UI 组件不可用，无法打开导航。");
                return;
            }

            Nova.UI.OnOpenUIViewFail += OnOpenUIViewFail;
            m_DemoGameRankViewSerialID = Nova.UI.OpenUIViewAsync<DemoGameRankView>();
            if (m_DemoGameRankViewSerialID < 0)
            {
                Log.Error(LogTag.UI, "ProcedurePlaying — DemoGameRankView 打开请求失败。");
            }
        }

        /// <summary>
        /// 本次示例页面打开失败时清除序列编号并记录原因。
        /// </summary>
        /// <param name="serialID">失败请求的视图序列编号。</param>
        /// <param name="assetLocation">失败请求的资源地址。</param>
        /// <param name="errorMessage">打开失败的原因。</param>
        private void OnOpenUIViewFail(int serialID, string assetLocation, string errorMessage)
        {
            if (serialID != m_DemoGameRankViewSerialID)
            {
                return;
            }

            m_DemoGameRankViewSerialID = -1;
            Log.Error(LogTag.UI, "ProcedurePlaying — DemoGameRankView 异步打开失败。Asset 地址 '{0}'：{1}", assetLocation, errorMessage);
        }

        /// <summary>
        /// 离开流程时退订事件，并关闭正在加载或已打开的排行榜示例页面。
        /// </summary>
        /// <param name="procedureOwner">流程持有者。</param>
        /// <param name="isShutdown">是否因流程管理器关闭而离开。</param>
        protected override void OnLeave(ProcedureOwner procedureOwner, bool isShutdown)
        {
            try
            {
                if (Nova.UI != null)
                {
                    Nova.UI.OnOpenUIViewFail -= OnOpenUIViewFail;
                    if (m_DemoGameRankViewSerialID >= 0
                        && (Nova.UI.IsLoadingUIView(m_DemoGameRankViewSerialID)
                            || Nova.UI.GetUIView(m_DemoGameRankViewSerialID) != null))
                    {
                        Nova.UI.CloseUIView(m_DemoGameRankViewSerialID);
                    }
                }
            }
            finally
            {
                m_DemoGameRankViewSerialID = -1;
                base.OnLeave(procedureOwner, isShutdown);
            }
        }
    }
}
