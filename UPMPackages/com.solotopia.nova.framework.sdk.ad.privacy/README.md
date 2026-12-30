# Nova 广告隐私授权

`com.solotopia.nova.framework.sdk.ad.privacy` 为 Android 和 iOS 提供 Google UMP、iOS 系统 ATT、可自定义的业务预弹框和隐私选项。本轮 UMP 已取得选择、明确无需收集或已按地区跳过普通表单，且适用的 ATT 完成后，Nova 自动初始化广告渠道并预加载。用户拒绝也算完成。

在 **Nova → Open PlugPals** 的外网仓库「SDK」分类安装广告隐私授权。请使用 Nova Framework `0.7.38` 或更高版本。需要广告渠道等待授权时，请同时使用广告聚合包 `1.2.8` 或更高版本。进入 **Nova → Open Config → SDK 配置 → 广告隐私授权**，填写两份协议网址并导出目标配置。确保启动场景有可用的 EventSystem，并按标准预加载顺序先加载 Persist 再初始化 SDK。

**插件初始化时自动更新 UMP**，加载可以继续，首页无需注册或调用启动方法。业务预弹框默认使用包内的中文面板，换用项目预制体时将「业务预弹框预制体路径」改为 Resources 下的相对路径，例如 `Privacy/StudioPanel`。预弹框、官方表单和 ATT 按适用条件依次处理。启用后，预制体缺失或组件绑定错误会阻止 Android 和 iOS 构建。详见[预制体要求和迁移步骤](Nova/Doc/PrePromptExample.md)。

每次冷启动都更新 UMP，Nova 只记录预弹框展示情况。AdMob 消息投放到所有国家时，确认在 33 国名单外且本轮更新成功的设备会跳过普通表单。首次启动或仅看过业务页的用户尚无目的 1 选择时，即使 GDPR 标记为适用也会检查 iOS ATT。目的 1 明确拒绝或 UMP 操作失败时跳过 ATT。若已经收集选择且 GDPR 适用，仍需目的 1 明确同意才检查 ATT。首次 ATT 返回未决定后允许广告启动，恢复前台时最多再检查一次。[ATT 判定与补请求](Nova/Doc/AdPrivacy.md#ios-att-与广告就绪) · [错误处理与官方建议](Nova/Doc/AdRequestEligibility.md)

普通启动表单覆盖 EEA、英国、瑞士、巴西和国家未知的用户。请配套使用提供 `Nova.Network.CountryCode` 的 Framework。名单外仍更新 UMP，跳过普通表单，保留原始状态。普通首次提示只受总开关和展示记录控制，即使名单外设备更新失败也会先显示。要在 Google 必需表单之前显示业务提示，需同时开启「显示业务预弹框」和「显示 GDPR 页面前先弹出业务预弹框」，并且本次安装尚未使用展示机会。[国家范围与打包排查](Nova/Doc/INDEX.md#普通启动表单与国家范围)

设置页根据 `AdPrivacy.RequiresPrivacyOptions` 显示「隐私选项」，只在用户点击时调用 `await AdPrivacy.ShowPrivacyOptionsAsync();`。美国州级法规消息从此入口打开。入口可反复使用，与首次预弹框记录、登录和广告是否就绪无关。[地区配置与按钮接入](Nova/Doc/INDEX.md#设置页隐私选项) · [模拟受监管州](Nova/Doc/INDEX.md#测试地区)

在「SDK 配置 → 广告隐私授权」顶部取消勾选「显示业务预弹框」，即可跳过默认页、自定义页和编辑器预览。默认开启。关闭后官方授权与广告初始化等待不变。

新建 iOS 配置默认使用英语参考说明，在两份协议网址下方通过「覆盖默认用户跟踪用途说明」编辑默认文案。8 种语言始终可见，勾选「本地化用户跟踪用途说明」后均可编辑。关闭时灰显并保留原文。保存并导出后重新构建。最终没有可用的默认说明时，构建会中止。[配置多语言与处理已有翻译](Nova/Doc/INDEX.md#ios-att-多语言)

[安装、MAX 迁移与真机验收](Nova/Doc/INDEX.md) · [默认面板与自定义页面](Nova/Doc/PrePromptExample.md) · [重看编辑器预览](Nova/Doc/INDEX.md#addemo-编辑器预览)

[配置字段](Nova/Doc/AdPrivacyPluginConfig.md) · [接口与调用时机](Nova/Doc/AdPrivacy.md) · [Google AdMob 后台](https://apps.admob.com/) · [Google UMP 接入文档](https://developers.google.com/admob/unity/privacy?hl=zh-cn) · [内置字体授权说明](LICENSE.md#内置字体)
