# 广告隐私授权

广告隐私插件初始化时自动处理业务提示、Google UMP 和适用的 iOS ATT。广告渠道等待插件放行。设置页可以反复打开官方隐私选项。

- [配置字段、默认值、iOS 用途说明与测试地区](AdPrivacyPluginConfig.md)
- [自动启动、展示时机与设置页](AdPrivacy.md)
- [内置中文面板与项目自定义 UI](PrePromptExample.md)
- [广告请求资格与官方建议](AdRequestEligibility.md)
- [Google AdMob 后台](https://apps.admob.com/) · [Google UMP Unity 官方说明](https://developers.google.com/admob/unity/privacy?hl=zh-cn)

## 安装与迁移

1. 在 **Nova → Open PlugPals** 的外网仓库「SDK」分类安装广告隐私授权 `com.solotopia.nova.framework.sdk.ad.privacy` 和配套 Framework、广告聚合及 MAX 适配版本。支持 Unity 6000.4.x，最低 6000.4.2f1。
2. 在 Nova 配置中启用 `AdPrivacyPluginConfig`（广告隐私授权），按实际 Platform、Channel、DevelopMode 保存并正式导出。配置生效的依据是 `ConfigRuntimeSO.EnabledSDKConfigs`。
3. 复用现有广告渠道中的 AdMob App ID。MAX 8.6.6 关闭开关时会清空部分原设置，迁移前请先复制协议链接和各语言的 iOS 跟踪用途说明。在 Nova Config 的「SDK 配置 → 广告隐私授权」填写「用户协议网址」和「隐私政策网址」。选择 iOS 后核对跟踪用途说明，保存并导出。已有翻译可继续由项目维护，或按 [iOS ATT 多语言](AdPrivacyPluginConfig.md#ios-att-多语言) 迁到本包，同一语言只保留一处生成。
4. 在 MAX Integration Manager 关闭 `Enable MAX Terms and Privacy Policy Flow`。配置校验会提示双开，Android 和 iOS Player 构建会中止。MAX 开关由 `com.solotopia.nova.framework.sdk.max` 的 Editor 构建处理器读取。
5. 保留同一 AdMob App ID 下已发布的 Google 欧洲法规消息。iOS 由本包请求系统 ATT，需停用该 App ID 的 Google IDFA 说明页，避免 UMP 自行发起 ATT。若新旧版本共用 App ID，先检查该后台设置对旧版本的实际影响。

原生依赖通过项目统一的 EDM 解析。Android 使用 `com.google.android.ump:user-messaging-platform:4.0.0`，iOS 使用 `GoogleUserMessagingPlatform ~> 3.1`。MAX 聚合 Google 需求的项目可以仅使用现有 MAX 渠道。本包调用 UMP，无需启用独立 AdMob 渠道。

[MAX 原厂流程](https://support.axon.ai/en/max/unity/overview/terms-and-privacy-policy-flow) · [Google UMP Android](https://developers.google.com/admob/android/privacy) · [Google UMP iOS](https://developers.google.com/admob/ios/privacy)

## 定位配套包

从 Unity Package Manager 的 **In Project** 列表选中已安装包，在文件管理器打开包目录，或通过 [PackageInfo.FindForAssetPath](https://docs.unity3d.com/6000.4/Documentation/ScriptReference/PackageManager.PackageInfo.FindForAssetPath.html) 取得该包的 `resolvedPath`。以下路径从各自包根开始。

| 包名 | 接入资料 |
|---|---|
| `com.solotopia.nova.framework` | `Docs/START_HERE.md` 与 `Docs/Runtime/Modules/SDK/Plugins/Ad/IAdPrivacyFlow.md` |
| `com.solotopia.nova.framework.sdk.ad` | `Nova/Doc/INDEX.md` 与包清单声明的 AdDemo |
| `com.solotopia.nova.framework.sdk.max` | `Nova/Doc/INDEX.md` 中的原厂流程和构建检查 |

启动由[隐私插件](../Scripts/Runtime/AdPrivacyPlugin/AdPrivacyPlugin.cs)负责，业务只接入[设置页入口](../Scripts/Runtime/AdPrivacy.cs)。排查触发条件时，先查[同意规则和 CMP 存档](../Scripts/Runtime/Consent/)，再查[插件编排](../Scripts/Runtime/AdPrivacyPlugin/)和[平台实现](../Scripts/Runtime/Platform/)。[配置](../Scripts/Runtime/Config/)、[状态与回调定义](../Scripts/Runtime/Types/)及[平台接口](../Scripts/Runtime/Interfaces/)按职责维护。

## 自动启动与展示

「显示业务预弹框」默认开启，「显示 GDPR 页面前先弹出业务预弹框」默认关闭。升级项目沿用已保存的值。[查看全部展示条件](AdPrivacy.md#自动启动与展示)

### 普通启动表单与国家范围

[核对 33 国名单、未知国家和网络国家来源](AdPrivacy.md#普通启动表单与国家范围)

### 打包后未看到业务页

[根据国家、表单、首次记录和错误阶段排查](AdPrivacy.md#打包后未看到业务页)

### AdDemo 编辑器预览

[查看一次性预览和重看步骤](AdPrivacy.md#addemo-编辑器预览)

### CMP 展示存档

[核对首次机会、升级和异常退出](AdPrivacy.md#cmp-展示存档)

### iOS ATT 多语言

[配置默认说明、翻译和构建检查](AdPrivacyPluginConfig.md#ios-att-多语言)

### iOS ATT 与广告就绪

[排查名单外首次启动或升级后未见 ATT、明确拒绝、UMP 失败和恢复前台补请求](AdPrivacy.md#ios-att-与广告就绪)

### 设置页隐私选项

[接入美国州级消息和隐私管理按钮](AdPrivacy.md#设置页隐私选项)

### 测试地区

[验证开发包中 Android 与 iOS 的设备范围](AdPrivacyPluginConfig.md#测试地区)

## 验收与回退

- 用同一 App ID 对比旧包和候选包，覆盖 Android／iOS 新装、覆盖升级、GDPR／其他地区、默认页和自定义页、同意／拒绝和弱网。确认默认配置直接展示适用的 GDPR 表单。开启前置开关且有首次机会时，确认业务页关闭后再展示表单。重复启动和强退恢复时按展示记录去重。
- 使用已配置全球消息的测试应用，在澳大利亚（`AU`）等名单外网络分别验证首次安装、已看过业务页以及关闭业务预弹框。本轮更新成功且选中 `OutsideTarget` 时，即使 `Required`、表单可用、GDPR 标记为适用，只要目的 1 缺失，也应跳过普通表单。确认适用的业务页关闭后，日志「广告隐私 ATT 判定」显示 `结果=检查系统权限`。用名单内和未知国家作对照，确认不会跳过必需表单。
- 首次和再次冷启动都要更新 UMP。分别模拟更新与预加载超时、原生表单未就绪和展示报错。即使旧记录允许目的 1，也应跳过 ATT，等适用的业务提示确认后只尝试启动一次广告。对照检查正常返回 `Unknown` 时仍等待。
- 让首次 ATT 尝试返回未决定，检查下次恢复前台仅补查一次，期间不重复启动广告或更新 UMP。系统已有决定或调用抛错时不补查。首次等待 UMP 时从设置补选，确认无需重启即可继续。已经放行后改选应暂停本次会话的广告。
- 开启预弹框时用错误路径、缺少继续按钮的预制体分别检查配置警告和双端构建拦截。关闭时应跳过检查，留空时验证内置面板。协议网址无效只警告。
- iOS 分别验证目的 1 明确拒绝（包括 GDPR 标记为不适用）、已收集选择（`Obtained`）且 GDPR 适用但目的 1 缺失、有效选择且目的 1 允许。前两种跳过 ATT，最后一种检查系统状态。记录 UMP 原生请求资格、Nova 放行时点和实际投放结果。补测系统已授权、已拒绝、受限和设置页撤回。
- 双开时验证项目配置告警及 Android／iOS 构建失败。单开时验证最终 Android Manifest 和 iOS Info.plist 的 App ID、iOS 跟踪用途和实际 UMP 依赖。用 MAX Mediation Debugger 核对网络收到的隐私状态和首次广告请求时点。
- 回退时使用原厂流程的构建配置及已迁移保存的 MAX 文字和链接。覆盖升级保留由 UMP 和系统管理的授权结果。
- 在竖屏、横屏、平板和带安全区域的设备上检查两份协议、继续按钮和旋转后的可见性。用同一个开发包对比已登记和未登记的真机，见[测试地区](AdPrivacyPluginConfig.md#测试地区)。
