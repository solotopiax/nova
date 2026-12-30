# 拒绝隐私授权后能否请求广告

**用户拒绝个性化广告或拒绝 ATT，仍可能获得广告。** MAX 明确说明，用户拒绝基于兴趣的广告时，应按其选择设置同意状态，随后初始化 SDK 并开始请求。使用自管 CMP 时，先完成 CMP 流程，再初始化 MAX。Google UMP 会写入 TCF 和 Additional Consent 信号；支持的 MAX 版本和适配器读取并转发相应信号。项目还需要在 AdMob 消息中配置实际使用的广告合作伙伴。[MAX 隐私说明](https://support.applovin.com/en/max/unity/overview/privacy) · [MAX 自管 CMP 接入与网络配置](https://support.applovin.com/en/max/unity/overview/terms-and-privacy-policy-flow)

## 按用户场景判断

| 场景 | 本包如何处理 |
|---|---|
| 新安装，尚无可用的 UMP 决定 | 隐私插件初始化时自动更新同意信息，按需展示表单。状态仍为 `Unknown` 或未按地区跳过的 `Required` 时继续等待。AdDemo 可以先进入首页。 |
| UMP 判定无需收集同意 | 本轮更新成功且适用的 ATT 已结束后，放行广告渠道。项目无需伪造“用户同意”的标记。 |
| 确认在 33 国之外，UMP 更新成功仍为 `Required` | 跳过普通表单，保留原始状态。首次安装或只看过业务提示，尚无目的 1 选择时，即使 GDPR 标记为适用也会检查 ATT。等业务提示和适用的首次 ATT 尝试结束后启动渠道。[判定规则](AdPrivacy.md#ios-att-与广告就绪) |
| 美国州级消息仅要求提供隐私选项 | 入口可见与广告许可分开判断。无需等用户点击，适用的启动步骤结束即可启动广告。用户主动改选后重新读取许可。[入口与测试地区](INDEX.md#设置页隐私选项) |
| Purpose 1 明确拒绝 | `Obtained` 表示已收集选择，其中可以包含拒绝。目的 1 为 `0` 时跳过 ATT，即使 GDPR 标记为不适用。其余启动步骤完成后允许广告启动。 |
| iOS 用户拒绝 ATT | Google Mobile Ads SDK 可继续请求广告，省略 IDFA。系统拒绝跟踪的选择持续有效。其他需求方的实际可用性由各自适配器决定。 |
| 已收集选择（`Obtained`），GDPR 适用但 Purpose 1 缺失或无效 | 跳过 ATT，仍允许渠道启动。不把缺失记作用户拒绝或同意。 |
| UMP 更新或预加载超时、读取失败、表单展示失败 | [本轮跳过 ATT](AdPrivacy.md#ump-失败与-att)。等适用的业务页确认后尝试启动广告。 |
| ATT 返回未决定或抛出异常 | 首次系统提示等待回调期间广告继续等待。操作结束后允许广告启动。仅返回未决定时，在恢复前台后再检查一次，不影响已放行的渠道。 |
| 尚未放行过广告，玩家从隐私选项补全首次选择 | 按最新状态继续适用的 ATT 和渠道初始化。业务提示中断时仍不能放行。 |
| 从设置页改变已有选择 | 展示设置表单期间暂停广告并销毁已有 Banner。若本次会话曾放行广告，随后检测到选择变化，或表单正常退出但缺少可比对的同意记录，Nova 将本会话的广告请求与展示一并暂停。下次冷启动按最新选择重新初始化。 |

Google 建议在请求广告前检查 [Unity 的 `CanRequestAds()`](https://developers.google.com/admob/unity/reference/class/google-mobile-ads/ump/api/consent-information)。该接口表示是否已按应用配置的消息完成必要的同意流程并可以请求广告。调用更新前它返回 `false`。更新发起后，可能立即取得上一轮的结果。Android 明确说明 `NOT_REQUIRED` 或 `OBTAINED` 对应 `true`。`OBTAINED` 不区分个性化与非个性化。iOS 同样按照应用配置的消息判断请求资格。[iOS 请求资格](https://developers.google.com/admob/ios/privacy/api/reference/Classes/UMPConsentInformation) · [UMP 请求时机与错误处理](https://developers.google.com/admob/unity/privacy) · [Android 请求资格](https://developers.google.com/admob/android/reference/privacy/com/google/android/ump/ConsentInformation) · [状态枚举](https://developers.google.com/admob/android/reference/privacy/com/google/android/ump/ConsentInformation.ConsentStatus)

[Google 的 Unity 指南](https://developers.google.com/admob/unity/privacy?hl=zh-cn)提醒应用自行缓存的同意状态可能过期，并建议遇到收集错误时检查 SDK 的请求资格，先前的同意可能仍可用。[GDPR 说明](https://developers.google.com/admob/unity/privacy/gdpr?hl=en)提到 TC 字符串会过期或失效。这些指南没有给出适用于所有地区和消息的统一期限。Nova 每次冷启动都向 UMP 更新信息，应用只保存[预弹框展示记录](INDEX.md#cmp-展示存档)。授权结果由原生 SDK 和系统管理。

Apple ATT 管理跨应用或网站跟踪及其相关标识符。Google 明确说明用户拒绝 ATT 后可以继续请求广告，SDK 会省略 IDFA。能否获得非个性化广告、有限广告或任何填充，还取决于用户的具体选择、地区、供应商与库存资格。[Apple 跟踪与用户隐私](https://developer.apple.com/app-store/user-privacy-and-data-use/) · [Google 的 ATT 接入说明](https://developers.google.com/admob/ios/privacy/idfa) · [AdMob 有限广告](https://support.google.com/admob/answer/10105530?hl=en)

## Nova 的实现决定

[MAX 官方自动流程](https://support.applovin.com/zh/max/ios/overview/terms-and-privacy-policy-flow)说明用户未看到 UMP 时由 MAX 提示 ATT。[iOS SDK 12.2.0 更新记录](https://github.com/AppLovin/AppLovin-MAX-SDK-iOS/releases/tag/release_12_2_0)说明 Purpose 1 被拒绝时不展示 ATT。官方没有逐项说明网络超时和原生展示失败。启动时 UMP 明确失败后跳过 ATT 是 Nova 的项目策略，见 [UMP 失败与 ATT](AdPrivacy.md#ump-失败与-att)。

本次对照的项目版本为 MAX Unity 8.6.6、Android UMP 4.0.0，iOS 使用 CocoaPods 约束 `GoogleUserMessagingPlatform ~> 3.1`。目标构建的实际版本以其 Gradle 依赖解析结果和 `Podfile.lock` 为准。

- **保留广告聚合层的等待。** 启用自管隐私后，渠道原生初始化可能立即触发预加载，因此先等待隐私插件放行。Nova 在本轮更新成功、必需表单完成、UMP 返回 `Obtained` 或 `NotRequired` 且适用的 ATT 已结束后启动 MAX 和独立 AdMob。Google 的原生请求资格仅供诊断，单独变化不会暂停本会话。

- **地区过滤属于项目策略。** 明确在投放名单外时，即使 Google 返回 `Required` 且 `CanRequestAds()` 为 false，本项目仍在完成其他适用步骤后允许发起请求。该行为与 Google 建议的请求前检查有差异，不能视为已获同意或可投放个性化广告。上线前请核对各地消息、供应商要求和实际填充。

- **项目的失败处理与官方建议有差异。** 启动 UMP 报错时，即使没有可用的历史选择或 Google 的 `CanRequestAds()` 为 false，Nova 也会尝试初始化并请求广告。业务预弹框中断、插件释放和首次系统 ATT 仍在等待用户操作不适用此规则。插件不会把错误写成同意，也不强制切换到非个性化或有限广告。接入方需核对目标地区的同意要求和各广告供应商的实际行为。广告请求可能失败或无填充。
- **区分暂缓请求与用户拒绝。** 加载返回 `-13` 与“当前隐私状态暂不可请求广告”时，说明这次请求被 Nova 的隐私流程拦下。可能仍在等待业务页面确认或 UMP、设置页处于打开状态，也可能是本会话正在隔离旧库存，或业务预弹框已显示但异常结束。诊断时分别核对首轮流程是否结束、当前 `IAdPrivacyFlow.CanRequestAds`、设置页改选和预弹框错误日志。等待首轮结束本身不能保证广告已加载。
- **保留设置变更后的会话保护。** 当前 MAX 适配没有可统一丢弃所有全屏旧库存并验证按新状态重载的入口。这段暂停属于 Nova 的实现取舍，可能影响本会话的填充。首次启动时在表单上点拒绝，与运行中改选后隔离旧库存，是两个不同场景。

Nova 控制广告渠道初始化 API 和广告请求的调用时机。Android 会在应用启动时创建合并清单声明的原厂 ContentProvider，其中 AppLovin 可以提前读取 App Set ID。需要核对进程启动阶段的数据收集时，请结合最终合并清单、实际 SDK 版本和设备观测单独验收。

隐私插件在编辑器为默认面板与自定义页共用一次预览记录，广告渠道保持关闭。验证请求资格时，在目标手机上分别记录是否发送请求、网络实际收到的隐私信号及是否填充，并用 MAX Mediation Debugger 核对已接入的网络。[编辑器预览与重看](INDEX.md#addemo-编辑器预览) · [真机验收步骤](INDEX.md#验收与回退)
