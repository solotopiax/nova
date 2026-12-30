/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  ProcedurePlaying.cs
 * author:    taoye
 * created:   2026/3/12
 * descrip:   游戏进行流程
 *            职责：游戏主逻辑运行阶段。
 *            当前为模拟实现，仅输出日志标记进入主循环。
 ***************************************************************/

using NovaFramework.Runtime;
using UnityEngine;
using ProcedureOwner = NovaFramework.Runtime.IFsm<NovaFramework.Runtime.IProcedureManager>;

namespace NovaFramework.Sdk.Ad.Samples.Runtime
{
    /// <summary>
    /// 游戏进行流程。游戏主逻辑运行阶段。
    /// </summary>
    public class ProcedurePlaying : ProcedureBase
    {
        /// <summary>
        /// 本次流程请求的广告首页序列号，离开时仅关闭对应页面。
        /// </summary>
        private int m_DemoAdViewSerialID = -1;

        /// <summary>
        /// 进入流程时调用。
        /// </summary>
        /// <param name="procedureOwner">流程持有者。</param>
        protected override void OnEnter(ProcedureOwner procedureOwner)
        {
            base.OnEnter(procedureOwner);

            Log.Debug(LogTag.Procedure, "ProcedurePlaying — 进入游戏主循环。");

            Nova.UI.OnOpenUIViewFail += OnOpenUIViewFail;
            m_DemoAdViewSerialID = Nova.UI.OpenUIViewAsync<DemoAdView>();
            if (m_DemoAdViewSerialID < 0)
            {
                Log.Error(LogTag.UI, "ProcedurePlaying — DemoAdView 打开请求失败。");
            }
        }

        private void OnOpenUIViewFail(int serialID, string assetLocation, string errorMessage)
        {
            if (serialID != m_DemoAdViewSerialID)
            {
                return;
            }

            m_DemoAdViewSerialID = -1;
            Log.Error(LogTag.UI, "ProcedurePlaying — DemoAdView 异步打开失败。Asset 地址 '{0}'：{1}", assetLocation, errorMessage);
        }

        /// <summary>
        /// 流程轮询时调用。
        /// </summary>
        /// <param name="procedureOwner">流程持有者。</param>
        protected override void OnUpdate(ProcedureOwner procedureOwner)
        {
            base.OnUpdate(procedureOwner);
        }

        /// <summary>
        /// 离开流程时关闭本次打开的广告首页，启动隐私流程由插件独立管理。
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
                    if (m_DemoAdViewSerialID >= 0 && (Nova.UI.IsLoadingUIView(m_DemoAdViewSerialID)
                        || Nova.UI.HasUIView(m_DemoAdViewSerialID)))
                    {
                        Nova.UI.CloseUIView(m_DemoAdViewSerialID);
                    }
                }
            }
            finally
            {
                m_DemoAdViewSerialID = -1;
                base.OnLeave(procedureOwner, isShutdown);
            }
        }
    }
}
