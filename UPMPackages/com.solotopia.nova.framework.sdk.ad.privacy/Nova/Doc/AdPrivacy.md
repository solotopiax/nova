# 广告隐私接口与启动流程

[返回接入索引](INDEX.md) · [配置字段](AdPrivacyPluginConfig.md) · [默认页和自定义页](PrePromptExample.md)

在启动场景中先加载 Nova Persist，再按标准流程初始化 SDK。启用并导出广告隐私配置后，插件会自动开始授权。首页无需登记回调或主动发起授权。业务只在设置界面使用 [AdPrivacy](../Scripts/Runtime/AdPrivacy.cs) 提供的入口。

| 设置页入口 | 调用约定 |
|---|---|
| `RequiresPrivacyOptions` | 根据本轮更新决定是否显示设置入口 |
| `PrivacyOptionsRequirementChanged` | 打开页面时订阅，关闭时退订 |
| `ShowPrivacyOptionsAsync` | 只在玩家主动点击后调用。返回值表示表单是否正常结束 |

## 自动启动与展示

AdDemo 预加载第 4 步检查配置并等待 SDK 调度。移动端在广告隐私插件初始化时发起 UMP 更新，其他模块可以继续加载。应用处于前台时才展示所需界面。启动授权由插件持有，进入首页或离开首页不会中断或重复启动。插件释放时取消等待并回收预弹框。

「SDK 配置 → 广告隐私授权」顶部的 **显示业务预弹框** 默认勾选。符合下表条件时加载[配置的独立预制体](PrePromptExample.md)。关闭总开关后，默认面板、自定义面板和编辑器预览都会跳过，Google UMP、适用的系统 ATT 和广告初始化等待照常执行。只跳过业务页不会消耗首次机会，期间若已展示 GDPR 表单，重新勾选后仍沿用共享记录。

| 启动场景 | 开启「显示业务预弹框」后的行为 |
|---|---|
| 名单内或国家未知，UMP 返回 `Required` 且表单可用 | 「显示 GDPR 页面前先弹出业务预弹框」开启且还有首次展示机会时，先展示业务界面。点击继续并关闭后再展示官方表单 |
| 名单内或国家未知，表单必需，前置开关关闭或展示机会已使用 | 直接展示 UMP 表单 |
| 名单内或国家未知，`Required` 但表单暂不可用 | 不预弹，交给 UMP 按需加载和展示 |
| UMP 返回 `NotRequired` | 有首次机会时展示一次普通业务提示，不受 GDPR 前置开关影响 |
| 已知在名单外，UMP 仍返回 `Required` | 有首次机会时展示一次普通业务提示，跳过 Google 普通启动表单，保留真实状态 |
| 已知在名单外，UMP 更新失败或超时 | 有首次机会时先显示普通业务提示，确认关闭后跳过 ATT，再尝试启动广告 |
| 名单内或国家未知，UMP 更新失败或超时 | 跳过业务提示和 ATT，再尝试启动广告。详见[失败处理](#ump-失败与-att) |
| UMP 成功返回 `Unknown` | 只有已知名单外且还有首次机会时显示普通提示。授权状态未确定，广告仍等待 |
| UMP 返回 `Obtained` | 已收集过选择，补记首次记录，不重复预弹 |
| 从设置页重新打开隐私选项 | 直接展示 UMP 官方表单 |

**普通首次提示由总开关控制。** 明确在普通表单范围外时，GDPR 前置开关不参与判断。总开关开启、页面有效且尚有首次机会就会显示业务页，连本次 UMP 更新失败也会显示。曾经弹过业务页或已完成 UMP 的用户沿用一次性记录。

**「显示 GDPR 页面前先弹出业务预弹框」默认不勾选。** 需要展示 GDPR 表单时，默认直接展示官方表单。已有配置保留上次保存的选择。要先展示业务页，请同时勾选两个开关，保存并导出目标平台、渠道和模式的配置。

UMP 没有公开当前消息的类型，插件用本轮 `Required` 和表单可用性选择前置路径，先成功加载表单，再打开业务页。首次安装时不要求已有 `IABTCF_gdprApplies` 标记。若同时发布其他启动消息，需核对实际展示的消息。[Google 消息规则](https://support.google.com/admob/answer/10114020?hl=en) · [表单接口](https://developers.google.com/admob/unity/reference/class/google-mobile-ads/ump/api/consent-form)

### 普通启动表单与国家范围

所有地区都更新 UMP。更新结束后、选择普通启动表单前，插件只读取一次 `Nova.Network.CountryCode`。未取得国家码时按未知地区处理。插件不会等待查询或提前初始化 MAX，稍后取得国家码也不会重新弹出本轮页面。

请配套使用提供该属性的 Framework。内置 Network 在启动时异步查询 Cloudflare Trace，有效的业务响应头 `X-Country-Code` 优先。Trace 的超时和重试由 Network 管理，不增加广告隐私流程的等待时间。业务域名可在 Cloudflare 响应头转换规则中将该头设为 `ip.src.country`。具体配置和排查见[配套包](INDEX.md#定位配套包) `com.solotopia.nova.framework` 的 `Docs/Runtime/Modules/Network/NetworkComponent.md` 中「读取本次运行的国家码」。

普通启动表单覆盖 EEA、英国、瑞士和巴西，共 33 国。名单为 `AT BE BG HR CY CZ DK EE FI FR DE GR HU IE IT LV LT LU MT NL PL PT RO SK SI ES SE IS LI NO GB CH BR`。国家未知也按 UMP 处理，后台发布到所有地区时，名单外设备仍可能在国家未知时看到表单。该名单是项目投放策略，不能代替当地法规适用性判断。美国州级隐私选项和其他用户主动打开的官方入口不受这份名单限制。

以澳大利亚（`AU`）为例，AdMob 消息投放到所有国家时，UMP 可能返回 `Required` 且表单可用。若本轮已选中 `OutsideTarget`，插件保留 `Required`，跳过普通表单。首次启动时即使 GDPR 标记为适用，只要尚无目的 1 选择，仍在业务提示确认关闭后检查 iOS ATT。关闭业务提示或已展示过时直接检查，无需清档。目的 1 明确为 `0` 时仍跳过 ATT。[完整判定](#ios-att-与广告就绪) · [规则源码](../Scripts/Runtime/Consent/AdPrivacyRules.cs) · [与 Google 建议的差异](AdRequestEligibility.md)

### 打包后未看到业务页

在开启 Nova Debug 日志的设备包中搜索 `广告隐私预弹判定`。例如两个开关都开启、模拟地区为 `Disabled` 时，以下字段可以解释为什么页面没有出现。

| 日志字段 | 含义与排查方向 |
|---|---|
| `网络国家=未知` | 选择路径时还没有可用国家码。查询可能尚未完成，单凭此项无法判断 Trace 请求失败 |
| `更新成功=False`、`UMP=Unknown` | 本轮 Google UMP 更新没有取得新结果。查看前面的 UMP 错误或超时日志。这里的「更新成功」只描述 UMP |
| `路径=NoForm`、`展示记录=Available`、`计划预弹=False` | 若同时更新失败且国家未知，本轮不展示业务页，也[跳过 ATT](#ump-失败与-att)。首次展示机会保留 |

若没有判定日志，先核对日志级别、广告隐私插件是否启用及 SDK 是否已初始化。若记录为 `Consumed` 或 `UmpPresentationPending`，业务页不会重复显示。若 `计划预弹=True` 却没有界面，再查页面加载失败、提前关闭或中断日志。

玩家阅读协议后点击绑定的继续按钮，包会关闭当前面板再进入后续授权。自行关闭、销毁或取消都不会当作确认。页面可见后发生异常时，当前会话的广告保持暂停。

失败日志按更新、预加载、展示、按需加载并展示、隐私选项区分阶段，并注明平台、原生错误码或超时。按对应平台查阅 [Android 错误码](https://developers.google.com/admob/android/reference/privacy/com/google/android/ump/FormError) 或 [iOS UMP 接口](https://developers.google.com/admob/ios/privacy)。排查时不要上传设备哈希或原始同意串。

### AdDemo 编辑器预览

开启「显示业务预弹框」并导出后，在编辑器中运行[广告聚合包](INDEX.md#定位配套包) `com.solotopia.nova.framework.sdk.ad` 的 AdDemo，会在预加载时按 Resources 路径预览内置或自定义预弹框。两者沿用同一份本地记录，首次可见后即使直接停止 Play，再次 Play 或重启 Unity 也会跳过。

需要重看时，停止 Play，在 AdDemo 的 Hierarchy 中选中 `Nova/Persist`。在 Inspector 展开「FileFragment（Editor）」和 `AdDemoEditorPreview`，点击 **`PrivacyPromptShown` 条目行**右侧的「清除」，再运行 AdDemo。编辑器预览期间广告渠道保持关闭。Google UMP、iOS ATT 和广告启动时序在对应真机上验收。

### CMP 展示存档

在 Android 和 iOS 上，插件通过 Nova Persist 同步写入应用级 `AdPrivacyCMP/PrePromptState`。业务界面实际可见，或 UMP 的 GDPR 表单实际完成展示，都会用掉同一次预弹机会。开关关闭时直接展示 GDPR 页也会记录，重启后再勾选仍直接展示 Google 表单。

发起已加载的 GDPR 界面之前先写入待确认记录，以覆盖关闭回调前的强退。明确展示失败会撤销待确认记录。异常退出后优先跳过业务预弹框，UMP 仍根据当前状态决定是否展示。本次 UMP 返回 `Obtained`（包括拒绝）也会补记，无需读取旧同意串判断是否预弹。记录按 App 安装使用，覆盖升级和切换账号沿用。

Nova 只保存上述展示记录。插件不另存 UMP 授权结果、同意字符串或 ATT 状态，也不设置本地有效期。每次冷启动仍由插件发起 UMP 更新，已有的展示记录不会跳过 UMP 更新或必须展示的表单。

### iOS ATT 与广告就绪

关于拒绝个性化、拒绝 ATT、更新失败与设置页改选的处理，见[广告请求资格与官方依据](AdRequestEligibility.md)。

启动时先等适用的业务页和 UMP 表单正常结束。插件读取 `IABTCF_gdprApplies` 和 `IABTCF_PurposeConsents` 首位（索引 0）。Purpose 1 表示在设备上存储或访问信息的许可。仅拒绝其他目的不会改变该位。下表按顺序判断，前面的条件优先。

| 本轮状态 | iOS 行为 |
|---|---|
| UMP 更新、读取、预加载或展示失败 | [跳过 ATT](#ump-失败与-att)，不使用上次的选择 |
| UMP 正常返回 `Unknown` 或仍需处理的 `Required` | 等待选择，暂不检查 ATT，也不启动广告 |
| Purpose 1 为 `0` | 跳过 ATT，名单外或 GDPR 不适用时同样遵循 |
| Purpose 1 为 `1` | 检查 ATT |
| 已确认在名单外，按地区跳过 `Required` 或当前为 `NotRequired`，缺少有效的 Purpose 1 | 检查 ATT，即使全球消息带有 GDPR 适用标记。若最新状态已变为 `Obtained`，按已收集的选择判断 |
| 其他情况缺少有效的 Purpose 1，GDPR 明确适用 | 跳过 ATT |
| 缺少有效的 Purpose 1，GDPR 明确不适用 | 检查 ATT |
| 其他情况下，GDPR 和 Purpose 1 均未确定 | `NotRequired` 时检查 ATT。已收集选择的 `Obtained` 仍跳过 |

**检查 ATT 时没有看到弹框**　先从「广告隐私预弹判定」核对国家、UMP 更新结果和启动路径。业务页的 `Consumed` 仅表示已使用展示机会。再看「广告隐私 ATT 判定」里的最新 UMP 状态和结果。`名单外路径=True` 表示本轮选中了 `OutsideTarget`。已有选择的设备会直接走 `NoForm`，不能用 `名单外路径=False` 推断所在国家。`检查系统权限` 表示即将检查 iOS 权限，不能证明系统已弹窗。若仍未显示，核对系统的跟踪权限和主应用的 [ATT 用途说明](AdPrivacyPluginConfig.md#ios-att-多语言)。[原生桥](../../Plugins/iOS/NovaAdPrivacy.mm)只在系统仍未决定、应用可展示并且用途说明有效时请求。已同意、已拒绝或受限时不会重复申请。

**首次请求和补请求**　首次系统提示正在展示时，广告等待回调。用户拒绝、系统受限、调用抛错或返回未决定都允许启动广告。只有返回未决定时，插件才在下次恢复前台且没有其他隐私界面占用时再检查一次。补请求前重新读取当前选择，沿用本轮地区判定，由 iOS 再核对系统状态。隐私选项展示失败或改选导致本次会话暂停广告时取消补请求。补请求不重跑 UMP、不再弹业务页，也不撤回广告许可或重复启动渠道。

未获系统跟踪授权时不得使用 IDFA 或进行需要此权限的跟踪。[Google 的同意读取与 ATT 建议](https://developers.google.com/admob/ios/privacy/gdpr) · [Apple 对多种授权的说明](https://developer.apple.com/support/user-privacy-and-data-use/)

本轮 UMP 返回 `Obtained`（已收集选择，包括拒绝）、`NotRequired`（无需收集）或按上述国家范围跳过必需表单，且首次适用的 ATT 尝试结束后，Nova 自动启动广告渠道并预加载。Google 的 `CanRequestAds()` 只作为诊断信息。此策略与 Google 的请求前检查建议存在差异，详见[请求时机与官方依据](AdRequestEligibility.md)。

#### UMP 失败与 ATT

更新和独立预加载各等待最多 15 秒。超时或释放时仅让对应的请求编号失效。原生 SDK 仍可能完成请求，迟到回调不能重新放行广告或替换新一轮的表单。网络时限不包含业务页、原生表单和系统提示的阅读时间。

启动时 UMP 更新、读取状态、预加载或展示明确失败，或网络操作超时，iOS 本轮跳过 ATT，即使本机有旧的同意标记也不补请求。适用的业务提示仍须确认关闭，随后允许尝试启动广告。更新失败时不恢复旧的隐私选项入口。更新成功后预加载或展示失败，保留本轮更新已确认的入口。日志区分原生界面未就绪和展示调用报错。

Android 无需 ATT。两端都在适用步骤结束后才允许渠道尝试启动。恢复前台不会重复初始化已放行的渠道。下次冷启动再次更新 UMP。该处理不能证明用户同意或保证广告填充。[官方说明与项目策略](AdRequestEligibility.md#nova-的实现决定)

**仍需等待的情况**　用户阅读页面不计入网络超时。UMP 正常返回但状态仍为 `Unknown` 或未按地区跳过的 `Required`、首次适用的 ATT 尚未返回、业务预弹框没有确认关闭时，广告继续等待。业务预弹框意外关闭或插件释放后，迟到的失败回调不能启动广告。

SDK 初始化后，其他模块可通过现有 `IAdPlugin.WaitForPrivacyFlowAsync` 等待首轮结算。表单是否结束、是否允许请求广告和广告是否已加载分别由对应接口报告。独立 AdMob 与 MAX 同时启用时共用一次流程。启用了读取 IDFA 的归因 SDK 时，在真机核对它的初始化与归因等待设置。

### 设置页隐私选项

插件每次初始化时自动更新 UMP，美国用户也会更新。无需按国家或登录状态调用，也不用提前初始化广告获取国家码。

在 AdMob「隐私权和消息 → 美国州级法规」选择当前构建的 AdMob 应用，选择「当前和未来支持的所有美国州」或指定州，设置语言和样式后发布。对适用用户，Google 在玩家点击隐私选项时展示美国州级法规消息。若欧洲法规消息配置为「所有国家/地区」，已知美国地区会跳过普通启动表单，未取得国家码时仍可能遇到欧洲表单。请分别核对两种消息的定位。[创建美国州级法规消息](https://support.google.com/admob/answer/10860309?hl=zh-Hans) · [展示时机](https://support.google.com/admob/answer/10114020?hl=zh-Hans)

使用 `NovaFramework.SDK.AdPrivacy.Runtime` 命名空间。在设置页打开时读取当前状态，并在本次页面作用域内订阅更新。以下示例的 `button` 是页面已绑定的 Unity 按钮，`scope` 是本次打开的 `OpenScope`。

```csharp
button.gameObject.SetActive(AdPrivacy.RequiresPrivacyOptions);
AdPrivacy.PrivacyOptionsRequirementChanged += button.gameObject.SetActive;
scope.AddCleanup(() => AdPrivacy.PrivacyOptionsRequirementChanged -= button.gameObject.SetActive);
```

在按钮的异步点击处理方法中调用 `bool closed = await AdPrivacy.ShowPrivacyOptionsAsync(scope.Token);`。返回 true 表示表单正常关闭。返回 false 时先检查本次是否要求入口、应用是否在前台、是否还有其他弹框正在处理。取消页面令牌只取消该页面的等待，插件继续处理已经打开的原生表单。已有项目可继续使用 `IAdPrivacyFlow` 的同名属性和方法。

- **入口状态**　只有 UMP 明确要求时才展示按钮。更新失败或尚未确定时先隐藏。更新成功但表单失败时，保留本次更新确认的入口要求。该状态不区分欧洲、美国或具体州。隐私政策网页不能替代此入口。
- **用户点击**　入口不受首次业务弹框记录约束，可重复打开。插件直接调用官方隐私选项，无需重新显示业务预弹框。Google 决定展示适用的消息。只要求提供入口时，无需等待玩家点击才能初始化广告。
- **美国隐私选择**　双端读取 `IABGPP_GppSID` 和 `IABGPP_HDR_GppString` 参与改选前后比对。它们不用于判断地区，也不会代替 TCF Purpose 1 或系统 ATT。广告合作伙伴如何接收 GPP 信号需单独确认。[Google 美国用户披露指南](https://developers.google.com/admob/unity/privacy/us-iab-support?hl=zh-cn)

展示设置选项期间暂停广告请求并关闭已有 Banner。官方同意记录变化后，本次已初始化过广告的会话暂停继续使用库存，下一次冷启动应用新状态。该处理覆盖 MAX 全屏缓存没有统一清除入口的情形。尚未放行过广告且首次仍在等待 UMP 结果时，玩家在设置页完成选择后立即按新结果判断 ATT 和首次启动资格，无需重启。未确认的业务预弹框不能通过设置页绕过。
