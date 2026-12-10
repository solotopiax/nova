/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  DemoGameMailView.Visitors.cs
 * author:    nova-create-sample
 * created:   2026/12/01
 * descrip:   GameMail Kit 演示 View — 字段与属性
 ***************************************************************/

using System.Collections.Generic;
using TMPro;
using UnityEngine;
using UnityEngine.UI;

namespace NovaFramework.Kit.Network.GameMail.Samples.Runtime
{
    /// <summary>
    /// GameMail Kit 演示 View 的字段声明。
    /// </summary>
    public sealed partial class DemoGameMailView
    {
        /// <summary>
        /// uid 输入框；为空时按设备登录游客，非空时作为候选 UID 登录。
        /// </summary>
        [SerializeField] private TMP_InputField m_UidInput;

        /// <summary>
        /// 邮件 ID 输入框；详情、已读、领取、删除使用此值，为空时取最近一次摘要列表的第一封。
        /// </summary>
        [SerializeField] private TMP_InputField m_MailIdInput;

        /// <summary>
        /// 登录按钮；邮件接口依赖已登录身份，先调 Login 取得 UID。
        /// </summary>
        [SerializeField] private Button m_LoginButton;

        /// <summary>
        /// 刷新摘要按钮；触发 Mail.RefreshSummariesAsync，并打印未读数与摘要列表。
        /// </summary>
        [SerializeField] private Button m_RefreshSummariesButton;

        /// <summary>
        /// 查询所有邮件的详情按钮；触发 Mail.GetAllDetailsAsync。
        /// </summary>
        [SerializeField] private Button m_GetAllDetailsButton;

        /// <summary>
        /// 查看详情按钮；触发 Mail.GetDetailAsync(mailId)。
        /// </summary>
        [SerializeField] private Button m_GetDetailButton;

        /// <summary>
        /// 单封已读按钮；触发 Mail.MarkAsReadAsync(mailId)。
        /// </summary>
        [SerializeField] private Button m_MarkAsReadButton;

        /// <summary>
        /// 批量已读按钮；把最近一次摘要中无奖励且未读的邮件一起标记已读。
        /// </summary>
        [SerializeField] private Button m_MarkAsReadBatchButton;

        /// <summary>
        /// 领取按钮；触发 Mail.ClaimAsync(mailId)，成功后按响应 rewards 演示入账。
        /// </summary>
        [SerializeField] private Button m_ClaimButton;

        /// <summary>
        /// 一键领取按钮；触发 Mail.ClaimAllAsync()。
        /// </summary>
        [SerializeField] private Button m_ClaimAllButton;

        /// <summary>
        /// 删除按钮；触发 Mail.DeleteReadAsync(mailId)。
        /// </summary>
        [SerializeField] private Button m_DeleteReadButton;

        /// <summary>
        /// 删除全部已读按钮；触发 Mail.DeleteAllReadAsync()。
        /// </summary>
        [SerializeField] private Button m_DeleteAllReadButton;

        /// <summary>
        /// 模拟丢包按钮；切换后领取请求照常发出，但客户端丢弃回包并走对账。
        /// </summary>
        [SerializeField] private Button m_SimulateLossButton;

        /// <summary>
        /// 最近一次摘要列表中的邮件，供“邮件 ID 为空时取第一封”和批量已读使用；只属于 <see cref="m_LastPreviewsUid"/>。
        /// </summary>
        private readonly List<PreviewEntry> m_LastPreviews = new List<PreviewEntry>();

        /// <summary>
        /// 摘要缓存所属的 UID；与当前登录 UID 不一致时视为没有缓存。
        /// </summary>
        private string m_LastPreviewsUid = string.Empty;

        /// <summary>
        /// 页面代次；登录和关闭界面时加 1，发起时代次不同的回包一律丢弃。
        /// </summary>
        private int m_Generation;

        /// <summary>
        /// 界面是否处于打开状态；关闭后作废的回包只写日志、不写反馈区。
        /// </summary>
        private bool m_IsOpen;

        /// <summary>
        /// 模拟丢包开关。
        /// </summary>
        private bool m_SimulateLostResponse;

        /// <summary>
        /// 领取、对账或删除进行中标记；演示同一邮箱的这些操作串行执行，避免重复入账或误清待对账记录。
        /// 放在静态字段里，同时打开多个邮箱页、或关页后旧页面的请求还没返回时，也只有一个操作在跑。
        /// </summary>
        private static bool s_IsClaiming;

        /// <summary>
        /// 登录成功后还没完成对账的 UID；登录时上一个账号的操作未返回，等它结束或界面重新打开后补跑。
        /// 对账完成并保存后才清除，中途关页或失败时保留。关闭邮箱页会销毁页面实例，所以放在静态字段里，
        /// 新打开的页面按当前 UID 接着补跑。
        /// </summary>
        private static string s_PendingReconcileUid;

        /// <summary>
        /// 最近打开、仍处于打开状态的邮箱页；旧页面的登录或操作在关页后才返回时，由它接着补跑对账。
        /// </summary>
        private static DemoGameMailView s_OpenView;

        /// <summary>
        /// 最近一次对账是否覆盖了整个邮箱（返回数少于上限）；未覆盖时不允许删除全部已读。
        /// </summary>
        private bool m_ReconcileCoversAll;

        /// <summary>
        /// 进入 Play 时重置跨页面的静态状态；关闭“域重载”时静态字段会保留上一次 Play 的值。
        /// </summary>
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        private static void ResetStaticState()
        {
            s_IsClaiming = false;
            s_PendingReconcileUid = null;
            s_OpenView = null;
        }
    }
}
