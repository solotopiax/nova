# IAdPrivacyFlow

`IAdPrivacyFlow` 为已启用的移动广告隐私插件提供流程等待、广告许可与设置入口。Google UMP、ATT 和预弹框的接入条件由 `com.solotopia.nova.framework.sdk.ad.privacy` 的 `Nova/Doc/INDEX.md` 说明。[定位包文档](../../INDEX.md#sdk--kit-包文档发现)

- 等待 `Nova.SDK.InitializeTask` 后用 `Nova.SDK.TryGet<IAdPrivacyFlow>(out var privacy)` 获取实例。正式导出中的 `IAdPrivacyPluginConfig` 表示当前项目已选择自管广告隐私。
- 启动场景先加载 Persist，再执行 SDK 初始化。隐私插件自动更新 UMP，等待用户选择期间不阻塞其他模块加载。首页无需调用或注册。
- 在「SDK 配置 → 广告隐私授权」填写「业务预弹框预制体路径」。默认使用 `NovaAdPrivacy/AdPrivacyPrePromptView`。自定义面板填 Resources 相对路径，在独立画布根节点挂 `AdPrivacyPrePromptView` 并绑定继续按钮。实际展示规则和迁移步骤见隐私包 `Nova/Doc/PrePromptExample.md`。
- `WaitForFlowAsync(ct)` 等待第一轮结算，包括失败和无须显示。广告聚合在该模式下把 `IAdPlugin.WaitForPrivacyFlowAsync` 委托到这里。
- `IAdPrivacyFlow.CanRequestAds` 表示 Nova 当前是否允许广告渠道启动、请求和展示。适用的业务提示必须确认关闭。UMP 已取得选择、明确无需收集或按地区跳过普通表单后，渠道等待首次适用的 ATT 尝试结束。用户拒绝也算完成。UMP 更新、读取、预加载或展示明确失败时跳过 ATT，仍允许尝试启动广告。Google UMP 的同名方法只用于诊断。
- 若首次仍在等待 UMP 结果，在官方隐私选项完成选择后会重新判断首次放行条件。已放行后改选会暂停当前会话的广告。首次 ATT 返回未决定后，单独的前台补请求不会再次触发广告许可。渠道通过 `WaitForAdRequestsAsync(ct)` 等许可，界面应查询实际广告就绪状态。许可变化由 `AdRequestEligibilityChanged` 在主线程通知。等待者通过自己的取消令牌结束等待。
- 安装广告隐私包后，设置页通过 `AdPrivacy.RequiresPrivacyOptions` 确定入口是否可见，使用 `AdPrivacy.PrivacyOptionsRequirementChanged` 监听变化并在关页时退订。仅在用户点击时调用 `await AdPrivacy.ShowPrivacyOptionsAsync(ct);`。已有的 `IAdPrivacyFlow` 查询和展示方法仍可使用。取消本次等待时，插件继续结算已经显示的原生表单。
- 每次冷启动由插件自动发起 UMP 更新。Nova 只保存预弹框展示记录，不另存授权结果。等待首轮结束或允许尝试请求广告，都不能用来判断用户是否同意。
- UMP 更新结束后，隐私包只读取一次 [Nova.Network.CountryCode](../../../Network/NetworkComponent.md#读取本次运行的国家码) 来筛选普通启动表单。不等待网络查询，不提前初始化广告渠道。国家未知时按 UMP 处理，迟到的国家码不会改变本轮展示路径。已知名单外仍收到 `Required` 时保留该状态，只跳过普通表单。
- iOS 设备确认在名单外、本轮跳过 `Required` 或无需收集，且尚无目的 1 选择时，首次启动仍检查 ATT，即使 AdMob 全球消息带有 GDPR 适用标记。关闭业务提示或已经看过业务页不影响检查。目的 1 明确拒绝，或最新状态为 `Obtained` 且 GDPR 适用但缺少目的 1 同意时跳过。广告许可不能作为用户已授权的证据。
- 隐私选项入口要求不代表国家、具体法规或广告许可。美国州级消息从该入口打开，无需先点击才能启动广告。入口与登录、业务预弹框首次记录无关。测试地区和设备哈希配置见隐私包 `Nova/Doc/INDEX.md` 的「测试地区」。

公共声明见 [IAdPrivacyFlow.cs](../../../../../../Scripts/Runtime/Modules/SDK/Plugins/Ad/IAdPrivacyFlow.cs)。

在「SDK 配置 → 广告隐私授权」顶部可关闭「显示业务预弹框」。默认开启。关闭后跳过业务预弹框和编辑器预览，官方授权和广告初始化等待照常执行。实际展示的 GDPR 页仍会消耗首次机会。

选择 iOS 后，在协议网址下方通过「覆盖默认用户跟踪用途说明」控制默认文案。8 种语言一直可见，勾选「本地化用户跟踪用途说明」即可编辑。保存并导出后重新构建。详见 [iOS 构建说明](../../../../../Editor/EditorUtil/EditorUtil.Build/EditorUtil.Build.md)。

## AdDemo 编辑器预览

隐私包在默认「条款与隐私」或自定义页首次可见时保存同一条本地预览记录。以后打开首页、再次 Play 或重启 Unity 都会跳过。需要重看时，停止 Play，选中示例场景的 `Nova/Persist`，在「FileFragment（Editor）」的 `AdDemoEditorPreview` 分类中，点击 **`PrivacyPromptShown` 条目行**右侧的「清除」。[Persist Inspector](../../../../../Editor/Inspectors/PersistComponentInspector/PersistComponentInspector.md)

编辑器按配置的预制体路径预览，广告渠道保持关闭。移动端按本次启动的广告许可自动启动渠道。
