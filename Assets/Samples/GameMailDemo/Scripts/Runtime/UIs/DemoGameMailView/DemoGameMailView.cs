/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  DemoGameMailView.cs
 * author:    nova-create-sample
 * created:   2026/12/01
 * descrip:   GameMail Kit 演示 View — 生命周期与公开接口
 *            职责：演示 GameMail 邮箱全套 API（摘要/所有邮件详情/单封详情/已读/领取/删除）。
 *            邮件依赖已登录身份，先调 Login 取 UID。
 ***************************************************************/

using UnityEngine.UI;

namespace NovaFramework.Kit.Network.GameMail.Samples.Runtime
{
    /// <summary>
    /// GameMail Kit 演示 View，派生自 BaseDemoView，遵循三段式骨架（TitleBar / InteractionArea / FeedbackArea）。
    /// 演示登录取得 UID 后调用 GameMail 的 9 个公开接口。
    /// </summary>
    public sealed partial class DemoGameMailView : BaseDemoView
    {
        /// <summary>
        /// 视图初始化钩子，仅在首次创建实例时触发。
        /// 注册登录与邮件操作按钮事件，设置标题与各按钮 API 副标题。
        /// 子类重写须调用 base.OnInit(userData)。
        /// </summary>
        /// <param name="userData">用户自定义数据。</param>
        protected override void OnInit(object userData)
        {
            base.OnInit(userData);

            SetTitle("GameMail 邮件演示");

            Bind(m_LoginButton, OnLoginButtonClick, "Kit<Login>().Async(...)");
            Bind(m_RefreshSummariesButton, OnRefreshSummariesButtonClick, "Kit<Mail>().RefreshSummariesAsync(limit, skip, userInfo)");
            Bind(m_GetAllDetailsButton, OnGetAllDetailsButtonClick, "Kit<Mail>().GetAllDetailsAsync(limit, userInfo)");
            Bind(m_GetDetailButton, OnGetDetailButtonClick, "Kit<Mail>().GetDetailAsync(mailId)");
            Bind(m_MarkAsReadButton, OnMarkAsReadButtonClick, "Kit<Mail>().MarkAsReadAsync(mailId)");
            Bind(m_MarkAsReadBatchButton, OnMarkAsReadBatchButtonClick, "Kit<Mail>().MarkAsReadAsync(mailIds)");
            Bind(m_ClaimButton, OnClaimButtonClick, "Kit<Mail>().ClaimAsync(mailId)");
            Bind(m_ClaimAllButton, OnClaimAllButtonClick, "Kit<Mail>().ClaimAllAsync()");
            Bind(m_DeleteReadButton, OnDeleteReadButtonClick, "Kit<Mail>().DeleteReadAsync(mailId)");
            Bind(m_DeleteAllReadButton, OnDeleteAllReadButtonClick, "Kit<Mail>().DeleteAllReadAsync()");
            Bind(m_SimulateLossButton, OnSimulateLossButtonClick, "调试：丢弃领取回包后对账");
            RefreshSimulateLossLabel();
        }

        /// <summary>
        /// 视图打开钩子，每次 OpenUIViewAsync 调用时触发。
        /// 子类重写须调用 base.OnOpen(userData)。
        /// </summary>
        /// <param name="userData">用户自定义数据。</param>
        public override void OnOpen(object userData)
        {
            base.OnOpen(userData);

            m_IsOpen = true;
            s_OpenView = this;
            AppendFeedback("GameMail 邮件演示已打开：先登录取得 UID，再刷新摘要；邮件 ID 为空时默认操作当前账号最近一次摘要的第一封。");
            AppendFeedback("领取的奖励写入按 UID 保存的演示背包，以邮件 ID 防重复入账；“模拟丢包”可验证回包丢失后的对账。");
            RunPendingReconcileAsync().Forget();
        }

        /// <summary>
        /// 视图关闭钩子，关闭时由基类清空反馈区；清掉本页缓存的摘要列表，并让关闭前发出的请求回包作废。
        /// 子类重写须调用 base.OnClose(isShutdown, userData)。
        /// </summary>
        /// <param name="isShutdown">是否因视图管理器关闭而触发。</param>
        /// <param name="userData">用户自定义数据。</param>
        public override void OnClose(bool isShutdown, object userData)
        {
            m_IsOpen = false;
            if (s_OpenView == this)
            {
                s_OpenView = null;
            }
            ResetPreviewCache();
            base.OnClose(isShutdown, userData);
        }

        /// <summary>
        /// 注册按钮点击事件并设置 API 副标题；按钮未绑定时跳过。
        /// </summary>
        /// <param name="button">目标按钮。</param>
        /// <param name="onClick">点击回调。</param>
        /// <param name="apiHint">按钮下方展示的 API 签名。</param>
        private void Bind(Button button, UnityEngine.Events.UnityAction onClick, string apiHint)
        {
            if (button == null)
            {
                return;
            }
            button.onClick.AddListener(onClick);
            SetButtonApiHint(button, apiHint);
        }
    }
}
