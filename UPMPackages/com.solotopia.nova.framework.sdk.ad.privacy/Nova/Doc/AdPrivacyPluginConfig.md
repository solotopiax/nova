# 广告隐私授权配置

[返回接入索引](INDEX.md) · [配置源码](../Scripts/Runtime/Config/AdPrivacyPluginConfig.cs) · [启动流程](AdPrivacy.md)

在 **Nova → Open Config → SDK 配置 → 广告隐私授权** 选择目标平台、渠道和模式。保存后正式导出并检查本次构建使用的运行配置。已有配置沿用已保存的选择。

| 配置项 | 新建默认值 | 作用 |
|---|---|---|
| 显示业务预弹框 | 开启 | 控制所有业务页和编辑器预览。关闭后 UMP 和适用的 ATT 仍会自动执行 |
| 业务预弹框预制体路径 | `NovaAdPrivacy/AdPrivacyPrePromptView` | 填写 [Resources 相对路径](PrePromptExample.md)，例如 `Privacy/StudioPanel`，不含扩展名。留空用内置面板。资源或组件无效会警告并阻止移动端构建。关闭总开关后灰显、保留原值并跳过资源检查 |
| 显示 GDPR 页面前先弹出业务预弹框 | 关闭 | 仅在总开关开启、首次机会可用且必需表单预加载成功时生效。关闭总开关后灰显，保留原值 |
| 用户协议网址、隐私政策网址 | 空 | 填完整 HTTP 或 HTTPS 地址。无效地址会提示，玩家无法打开对应链接 |
| 覆盖默认用户跟踪用途说明 | 关闭 | 仅 iOS。勾选可编辑项目文案，取消后保留输入并使用英语参考说明 |
| 本地化用户跟踪用途说明 | 关闭 | 仅 iOS。8 种语言始终可见，开启后可编辑 |
| UMP 测试地区、UMP 测试设备哈希 | 关闭、空 | 仅供开发构建，发布配置应清空 |

## iOS ATT 多语言

可为 iOS 系统跟踪授权弹框提供不同语言的用途说明。标题、按钮和语言选择由 iOS 控制。游戏内切换语言不会主动重新弹出 ATT，业务预弹框和 Google 表单的文字也不受这个开关影响。

1. 在 **Nova → Open Config** 选择 iOS、目标渠道和开发模式，进入 **SDK 配置 → 广告隐私授权**。两份协议网址下方的 **iOS 广告跟踪授权（ATT）** 有两个独立开关。顶部的「显示业务预弹框」不影响此处的设置。
2. **覆盖默认用户跟踪用途说明** 控制「ATT 默认用途说明」。新建配置默认不勾选，使用英语参考文案。勾选后可编辑项目文案。取消勾选时显示并使用英语参考说明，原文保留。旧项目沿用原有设置。勾选但留空时优先沿用应用已有的 `NSUserTrackingUsageDescription`，仍缺失时可使用已启用的英语翻译。单语和多语言构建均检查最终默认用途说明。若所有来源均为空，构建中止。
3. **本地化用户跟踪用途说明** 默认关闭。英语、简体中文、繁体中文、法语、德语、日语、韩语和西班牙语始终显示。未勾选时灰显只读，未填写过的项目可直接预览 MAX 8.6.6 风格的参考文案。勾选后 8 行均可编辑。清空某种语言即可跳过该语言，启用时至少保留一种。请按实际用途核对文字，已有 MAX 自定义文案需复制到对应语言。
4. 保存并正式导出对应的 iOS 配置，再构建应用。无需修改首页代码。构建时由本包把非空翻译写入 Xcode 工程的 `NovaAdPrivacy/<语言代码>.lproj/InfoPlist.strings` 并加入主应用资源。例如简体中文对应 `zh-Hans.lproj`。归档后核对应用中的各语言文件和主 `Info.plist` 默认说明。

**已有本地化资源时**，如果项目统一管理 `InfoPlist.xcstrings`，请保持开关关闭。已有某语言的 `InfoPlist.strings` 时，可将本包对应语言留空，并在原文件中维护 ATT。构建会检查导出根目录、`Resources`、`Unity-iPhone` 和 `AppLovinMAXResources` 中的冲突，发现冲突会停止构建。其他自定义路径也请在主应用资源中核对。不要直接编辑生成文件。

**更新或回退时**，清空某种语言或关闭本地化后重新保存、导出并构建。追加构建会移除本包对应的旧资源和工程引用。关闭本地化会保留已编辑的翻译和默认说明，重新勾选即可继续编辑。

**真机验收时**，先选择目标语言，再用 ATT 状态尚未决定且满足[系统授权条件](AdPrivacy.md#ios-att-与广告就绪)的设备触发授权。核对系统弹框中的用途说明。语言切换、清除业务预弹记录或模拟 UMP 地区都不会重置系统授权。

排查构建结果时，依次核对[广告隐私插件配置](../Scripts/Runtime/Config/AdPrivacyPluginConfig.cs)、[ATT 字段](../Scripts/Runtime/Config/AttUsageConfig.cs)、[配置面板](../Scripts/Editor/Config/AttUsageConfigDrawer.cs)和 [iOS 构建处理器](../Scripts/Editor/BuildProcessor/AdPrivacyBuildProcessor.cs)。

## 测试地区

1. 用开发包启动一次，在 Google UMP 的设备日志中找到本机测试设备哈希。使用对应平台的值，保留大小写，不要填写广告 ID 或原始设备号。
2. 在 Nova Config「SDK 配置 → 广告隐私授权」的测试用配置中填写「UMP 测试设备哈希」，选择「UMP 测试地区」并保存、导出对应平台和模式的配置。每个配置支持一台测试设备。构建时开启 Unity **Development Build**。只在本地测试配置保留哈希，发布前从发布配置移除并重新导出。
3. 用同一个开发包在目标设备和未登记的另一台真机冷启动。切换地区不会改写网络属性、清除 UMP 选择和首次展示记录，也不会重置 ATT。请先关联正确的 App ID 并发布消息。

Android 使用 [Google 的设备判断](https://developers.google.com/admob/android/reference/privacy/com/google/android/ump/ConsentDebugSettings)。仅被识别为测试设备时，Nova 才同步模拟本地表单范围。欧洲经济区走名单内，美国受监管州和其他地区走名单外。

[iOS UMP 调试设置](https://developers.google.com/admob/ios/privacy/api/reference/Classes/UMPDebugSettings)没有公开本机是否命中哈希。iOS 只把地区和哈希交给 Google，本地范围始终使用网络国家。测试欧洲表单时请使用名单内的网络出口，名单外即使 Google 返回必需也会跳过普通表单。日志中的“模拟地区”指 Nova 本地实际采用的值，iOS 为 Disabled。

| 测试地区 | 应核对的结果 |
|---|---|
| 关闭（真实地区） | 默认值。正式构建、测试哈希留空或配置值无效时不传调试参数 |
| 欧洲经济区 | 在欧洲消息适用且需重新征求意见时检查启动表单和隐私入口 |
| 美国受监管州 | 在美国消息适用时检查入口，点击后确认出现退出出售或共享个人信息的官方表单 |
| 其他地区 | 核对跳过普通启动表单，隐私入口继续按 Google 的要求刷新 |

双端通过原生 UMP 的测试设备机制校验，模拟器可能被 Google 自动视为测试设备。[Android 调试地区](https://developers.google.com/admob/android/reference/privacy/com/google/android/ump/ConsentDebugSettings.DebugGeography) · [iOS 调试地区](https://developers.google.com/admob/ios/privacy/api/reference/Enums/UMPDebugGeography)
