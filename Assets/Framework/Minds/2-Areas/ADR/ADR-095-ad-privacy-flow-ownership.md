---
id: ADR-095
title: 广告隐私由可选插件编排并在渠道初始化前放行
status: accepted
date: 2026-12-11
summary: 只记预弹展示，按地区、UMP 和 ATT 决定广告启动
category: module
aliases:
  - 广告隐私流程归属
keywords: [ADR-095, 广告隐私, CMP, UMP, GDPR, ATT, MAX, 业务预弹框, Purpose 1, 美国州级法规, GPP, 隐私选项, CountryCode, 国家范围]
tags: [adr, nova, sdk, ad]
related:
  - "[[ADR-088-sdk-dependency-and-login-delivery|ADR-088]]"
  - "[[ADR-089-ios-privacy-usage-descriptions-project-owned|ADR-089]]"
  - "[[ADR-096-network-country-code-sources|ADR-096]]"
  - "[[MOC-SDK]]"
---

# ADR-095：广告隐私流程的唯一拥有者

## 背景

广告聚合在渠道初始化成功后会自动预加载。项目若要替换 MAX 预弹框，必须同步接管原开关捆绑的 UMP、ATT 以及广告启动时序。授权曾由业务首页发起，首页前的加载时间会占用已启动归因 SDK 的 ATT 等待时间。

## 决策

- Framework 只表达已启用的广告隐私配置和共享许可。可选包 `com.solotopia.nova.framework.sdk.ad.privacy` 编排官方 UMP、业务界面和系统 ATT。广告聚合通过显式能力依赖取得提供者，再按许可启动各渠道。
- 广告隐私插件初始化时直接发起 UMP 更新，不等待全局 SDK 初始化任务或业务首页。启动场景在 SDK 之前加载 Persist。业务提示按配置的 Resources 路径独立加载，默认取包内中文面板。插件负责展示生命周期，场景切换时保留面板，确认关闭后继续，插件释放时取消。
- AdDemo 在预加载第 4 步检查配置并等待 SDK 调度，首页仅提供隐私选项。自动启动不阻塞其余加载，也没有提前到热更新或业务预加载之前。编辑器按配置预览，沿用已有的独立记录。[编辑器预览与重看](../../../Docs/Runtime/Modules/SDK/Plugins/Ad/IAdPrivacyFlow.md#addemo-编辑器预览)
- 仅在 Nova Persist 的 `AdPrivacyCMP/PrePromptState` 保存预弹框展示状态。应用不另存 UMP 结果或同意字符串。每次冷启动由插件向官方 SDK 更新，避免使用过期状态。见 [Google UMP 更新同意信息的建议](https://developers.google.com/admob/unity/privacy?hl=zh-cn)。
- 保留所有地区的 UMP 更新。启动时必须处理的表单与用户主动管理隐私的入口相互独立。用户可能无需启动同意页却仍需美国州级法规入口。地区名单、登录和首次提示存档均不能阻止该入口，广告许可也不能以用户点击入口为前提。只在开发构建向 UMP 测试设备传递地区模拟参数，不将测试地区、GPP 记录或入口状态当成定位结果。
- 本轮 UMP 更新结束后，选择普通启动表单时只读取一次 [Nova.Network.CountryCode](../../../Docs/Runtime/Modules/Network/NetworkComponent.md#读取本次运行的国家码)。[[ADR-096-network-country-code-sources|Network 负责查询和更新国家码]]。隐私插件不发起查询、不等待结果，也不为获取地区提前初始化广告渠道。国家未知时按 UMP 处理，迟到的国家码不改变本轮决定。
- 明确在产品投放名单外时跳过普通表单，保留 UMP 的真实状态，业务首次提示、系统 ATT 和设置入口独立判断。名单外的普通提示只依赖总开关和首次记录，不受 GDPR 前置开关或 UMP 更新失败影响。
- UMP 首次选择、系统跟踪权限与渠道启动分开处理。正常返回但仍待选择时等待。UMP 明确失败或超时时，本轮跳过 ATT，不使用设备上留存的 TCF 推断本轮同意。适用的业务页仍需确认关闭，之后允许广告尝试启动。插件释放或业务提示中断时不得放行。
- 业务页展示记录只控制业务页。AdMob 全球消息下，名单外设备也可能收到 `Required`。受控测试确认，旧规则在 GDPR 标记为适用且目的 1 缺失时会漏请求 ATT。选中 `OutsideTarget` 后保留本轮选路径时的状态，业务页结束后再读最新选择。已按地区跳过 `Required` 或最新状态为 `NotRequired` 时，缺少目的 1 仍检查 ATT。后来才出现的 `Required` 不能当作已跳过。
- 目的 1 明确拒绝时优先跳过 ATT，不能用名单外或不适用标记覆盖拒绝。最新状态为 `Obtained` 且 GDPR 适用或适用性未知时，仍须目的 1 明确同意。国家码、业务提示和缺失的标记均不能代表跟踪同意。用 `AU`、`FR` 和未知国家对照，分别核对启动路径、ATT 判定和系统权限，不能仅凭预弹日志推断 TCF 选择或系统弹窗结果。
- 首次系统授权进行中广告保持等待。拒绝、受限、仍未决定或抛错都结束本次等待。只有返回未决定时，恢复前台可单独补查一次。补查沿用原地区路径，重新核对当前选择和系统状态，不更新 UMP 或重新放行渠道。这样既不会因临时无法展示而丢掉本次会话的机会，也不会要求玩家切换前后台才能启动广告。
- 尚未启动广告时，玩家在设置中补全首次选择后用最新结果继续启动。已经放行过的会话如改选，仍隔离旧库存。原生网络操作超时后按请求编号使旧回调失效，不能套用同一时限关闭用户正在阅读的界面。
- 配置页和移动端构建复用启动时的资源与按钮校验。开启业务提示时对已导出的路径进行检查，避免无效资源在玩家首次安装时中断授权。关闭时跳过检查，协议网址错误仅警告。
- 用户协议和隐私政策由项目配置提供。项目可以独立关闭业务预弹框，包括内置页、自定义页、编辑器预览。业务页的展示开关不改变官方授权、隐私选项和广告放行条件。仅跳过业务页不会写入展示记录，实际展示的 GDPR 页仍会消耗同一次机会。
- MAX 自动流程与 Nova 自管只能选择一个。MAX 适配包 Editor 基于当前启用配置提示冲突，并在正式移动端构建阶段中止双开。原厂设置读取保留在 MAX 一侧。
- ATT 用途说明由 iOS 从主应用读取。协议网址、默认用途说明和翻译均随广告隐私授权插件配置保存、导出，避免项目在不同配置页维护同一项权限。新建配置默认使用英语参考文案，构建以插件默认说明优先，兼容应用已有说明。启用插件后单语和多语言构建都检查有效的默认用途说明。开启多语言时，把各语言的 `InfoPlist.strings` 随 `.lproj` 目录加入主应用资源。每种语言只保留一处生成。参考文案无需调用 MAX，系统语言和授权状态也不依赖游戏内语言或业务预弹框存档。见 [[ADR-089-ios-privacy-usage-descriptions-project-owned|ADR-089]]。

## 后果与取舍

MAX 允许按用户拒绝个性化的选择初始化和请求广告，Google 也允许 ATT 被拒后省略 IDFA 继续请求。Google 建议请求广告前检查 `CanRequestAds()`。Nova 只将原生请求资格用于诊断。即使首次安装尚无同意记录且更新失败，也会尝试请求广告。该处理与 Google 在出错后核对请求资格的建议有差异，需按目标地区和实际广告渠道确认合规性。设置页改变已有选择时暂停本会话广告，是为避免使用旧全屏库存的本地取舍。见 [MAX 隐私说明](https://support.applovin.com/en/max/unity/overview/privacy)、[Google UMP 请求资格](https://developers.google.com/admob/unity/privacy) 和 [iOS 拒绝 ATT 后的请求](https://developers.google.com/admob/ios/privacy/idfa)。

把隐私等待放在展示请求之前仍会落后于渠道初始化后的预加载，因此等待点设在原生初始化前。Google UMP 的公开接口缺少消息类型，首装时也可能还没有 TCF 标记。因此在投放范围内或国家未知时，前置开关依据本次必需且可用的表单生效。TCF 信号仍用于判断跟踪授权。已加载的 MAX 全屏库存缺统一清除入口，设置页确认修改官方记录后暂停当前会话的旧库存使用，下一次启动按新状态初始化。

## 来源与验证边界

- [MAX 官方说明](https://support.applovin.com/zh/max/ios/overview/terms-and-privacy-policy-flow)给出未看到 UMP 时的 ATT 规则，[iOS SDK 更新记录](https://github.com/AppLovin/AppLovin-MAX-SDK-iOS/releases/tag/release_12_2_0)明确 Purpose 1 拒绝的例外。官方未逐类说明错误路径。Nova 保留各阶段的错误诊断，启动时 UMP 出错后统一跳过 ATT 属于项目策略。参见 [Google 的选择读取与 ATT 展示顺序](https://developers.google.com/admob/ios/privacy/gdpr)与 [Apple 对独立同意界面的说明](https://developer.apple.com/support/user-privacy-and-data-use/)。
- 模拟地区只在可核实设备身份时覆盖本地表单范围。[Android UMP](https://developers.google.com/admob/android/reference/privacy/com/google/android/ump/ConsentDebugSettings)可判断本机是否为测试设备，[iOS 调试设置](https://developers.google.com/admob/ios/privacy/api/reference/Classes/UMPDebugSettings)仅将哈希与地区交给 Google，Nova 保留网络国家。

- [iOS 构建说明](../../../Docs/Editor/EditorUtil/EditorUtil.Build/EditorUtil.Build.md)记录生成条件。Unity 的 Xcode 主目标模板可验证重复导出、清空单种语言和停用时的资源引用，最终语言选择和展示内容仍须通过归档与真机验证。

- [Google 美国州级消息](https://developers.google.com/admob/unity/privacy/us-iab-support?hl=zh-cn)与[各类消息的展示时机](https://support.google.com/admob/answer/10114020?hl=zh-Hans)说明隐私入口的独立性。回归覆盖入口变化、关闭退订、广告许可和配置默认值，实际州级消息由目标应用的发布配置与原生 UMP 决定。

- [Framework 广告隐私接口](../../../Docs/Runtime/Modules/SDK/Plugins/Ad/IAdPrivacyFlow.md)记录可调用边界，目标包的接入规则见 `com.solotopia.nova.framework.sdk.ad.privacy` 的 `Nova/Doc/INDEX.md`。[定位实际包](../../../Docs/Runtime/Modules/SDK/INDEX.md#sdk--kit-包文档发现)
- [MAX Terms and Privacy Policy Flow](https://support.axon.ai/en/max/unity/overview/terms-and-privacy-policy-flow)确立自管流程先于 MAX 初始化的接法。[Google UMP 表单接口](https://developers.google.com/admob/unity/reference/class/google-mobile-ads/ump/api/consent-form) · [Google TCF 字段](https://developers.google.com/admob/unity/privacy/gdpr)
- 包内定向用例覆盖自动启动、预制体路径、公开 UMP 信号、展示机会、预弹框构建拦截、名单外全球消息与目的 1 缺失、业务提示结束后的 UMP 状态变化、目的 1 拒绝、UMP 操作失败、设置页补选及 ATT 补请求与释放。旧包的地区触发、实际原生回调、覆盖安装及 MAX 网络转发以目标项目双端真机的验收为准。
