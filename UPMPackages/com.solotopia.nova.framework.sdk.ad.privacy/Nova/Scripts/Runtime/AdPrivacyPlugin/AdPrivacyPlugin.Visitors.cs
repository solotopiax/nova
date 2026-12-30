/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  AdPrivacyPlugin.Visitors.cs
 * author:    Solotopia
 * created:   2026/12/11
 * descrip:   移动广告隐私插件的字段、属性和事件
 ***************************************************************/

using System;
using System.Threading;
using Cysharp.Threading.Tasks;

namespace NovaFramework.SDK.AdPrivacy.Runtime
{
    /// <summary>
    /// 保存本次隐私流程的状态，并提供广告许可与设置入口的查询。
    /// </summary>
    public sealed partial class AdPrivacyPlugin
    {
        /// <summary>
        /// UMP 更新同意信息或加载表单时，每次网络操作的超时时间，单位为毫秒。
        /// </summary>
        private const int c_UmpNetworkTimeoutMs = 15000;

        /// <summary>
        /// 仅用于业务预弹框去重的应用级展示记录。
        /// </summary>
        private readonly CmpDisplayRecord m_Record = new();

        /// <summary>
        /// 插件生命周期的取消源。释放插件时结束其持有的异步操作。
        /// </summary>
        private readonly CancellationTokenSource m_Lifetime = new();

        /// <summary>
        /// 首轮隐私流程的完成信号，供启动方等待本次流程结束。
        /// </summary>
        private readonly UniTaskCompletionSource m_FirstFlow = new();

        /// <summary>
        /// 当前一轮广告许可的等待信号。许可撤回时为下次放行建立新信号。
        /// </summary>
        private UniTaskCompletionSource m_AdPermission = new();

        /// <summary>
        /// 当前设备使用的 UMP 与跟踪授权适配器。编辑器和不支持的平台为空。
        /// </summary>
        private IAdPrivacyPlatform m_Platform;

        /// <summary>
        /// SDK 初始化时从当前项目注入的广告隐私配置。
        /// </summary>
        private AdPrivacyPluginConfig m_Config;

        /// <summary>
        /// 当前插件实例持有的 Resources 预弹框展示方法，首次需要时才加载预制体。
        /// </summary>
        private PrePromptPresenter m_Presenter;

        /// <summary>
        /// 启动隐私流程或单独的 ATT 补请求是否正在占用展示入口。
        /// </summary>
        private bool m_Running;

        /// <summary>
        /// 本轮选中名单外路径时的 UMP 状态，其他路径为空。仅用于核对本轮是否跳过普通表单。
        /// </summary>
        private UmpStatus? m_OutsideTargetStatus;

        /// <summary>
        /// 本轮已完成适用的界面与授权尝试，包括明确错误后的处理。仅表示广告曾获准启动。
        /// </summary>
        private bool m_StartupCompleted;

        /// <summary>
        /// 用户从设置页打开的官方隐私选项是否仍在处理。
        /// </summary>
        private bool m_OptionsOpen;

        /// <summary>
        /// 首次选择尚未完成或业务提示未能显示时，是否允许恢复前台后重跑启动流程。
        /// </summary>
        private bool m_MayRetryOnFocus;

        /// <summary>
        /// 此插件生命周期内是否已在恢复前台后重跑过启动流程。
        /// </summary>
        private bool m_Retried;

        /// <summary>
        /// 本轮首次 ATT 尝试返回未决定后，保留一次恢复前台时单独检查 ATT 的机会。
        /// </summary>
        private bool m_RetryTrackingOnFocus;

        /// <summary>
        /// 修改隐私选择后，当前会话是否暂停广告以避免继续使用已有库存。
        /// </summary>
        private bool m_AdsSuspendedForThisSession;

        /// <summary>
        /// 业务提示未确认时，设置页不能越过提示启动广告。
        /// </summary>
        private bool m_BusinessPromptInterrupted;

        /// <summary>
        /// 插件是否已进入释放阶段，用于阻止后续回调恢复广告许可。
        /// </summary>
        private bool m_Disposed;

        /// <summary>
        /// Nova SDK 向项目组展示的插件名称。
        /// </summary>
        public override string Name => "广告隐私授权";

        /// <summary>
        /// SDK 管理器为此插件查找并注入的广告隐私配置类型。
        /// </summary>
        protected override Type ConfigType => typeof(AdPrivacyPluginConfig);

        /// <summary>
        /// 广告渠道当前是否可以初始化、请求和展示广告。
        /// </summary>
        public bool CanRequestAds { get; private set; }

        /// <summary>
        /// UMP 当前是否要求项目在设置页提供官方隐私选项入口。
        /// </summary>
        public bool RequiresPrivacyOptions => m_PrivacyOptionsRequired == true;

        /// <summary>
        /// 最近一次有效更新的入口要求。未知和明确无需入口分开保存，均不推断地区。
        /// </summary>
        private bool? m_PrivacyOptionsRequired;

        /// <summary>
        /// 广告许可发生变化时通知已订阅的渠道，参数为最新的许可状态。
        /// </summary>
        public event Action<bool> AdRequestEligibilityChanged;
    }
}
