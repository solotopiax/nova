# AdDemo

AdDemo 默认使用 MAX，可在 Android 或 iOS 上测试加载、就绪、全屏展示及 Banner 控制。独立 AdMob 可按下文步骤选装。登录后在「广告渠道」中选择渠道，默认选择 MAX。启用独立 AdMob 后，可选中 **AdMob** 请求插屏或激励，等该渠道就绪再播放。切换广告渠道时页面会销毁旧渠道的 Banner。[渠道选择](Scripts/Runtime/UIs/DemoAdView/DemoAdView.cs) · [按钮实现](Scripts/Runtime/UIs/DemoAdView/DemoAdView.Methods.cs)

登录后，「广告渠道」和「广告调试器」并排显示。左侧选择广告渠道，右侧打开调试器，调试器默认是「无」。在 Android 或 iOS 真机上，渠道初始化成功后，选 **AdMob** 打开 Google Ad Inspector，选 **MAX** 打开 AppLovin Mediation Debugger。AdMob 需要先将设备设为测试设备。选完后调试器下拉框自动回到「无」，关闭弹窗后可再次选择同一项。打开调试器时，当前广告渠道和 Banner 均保留。AdDemo 已关闭 MAX 初始化时自动打开调试器的配置。[Google Ad Inspector 测试设备说明](https://developers.google.com/admob/unity/ad-inspector)

Android 和 iOS 共用示例内的 `GoogleMobileAds/Resources/GoogleMobileAdsSettings.asset`。通过 Unity 移动它可保留 GUID，文件名须保持为 `GoogleMobileAdsSettings.asset`，并直接放在某个 `Resources` 目录下。Google SDK 构建前会检查项目根下的 `Assets/GoogleMobileAds/link.xml`，缺失时复制。Nova 开发仓已将这个自动生成目录和目录的 `.meta` 加入 Git 忽略规则。示例随附的两份资产可在这里查看。[Settings](GoogleMobileAds/Resources/GoogleMobileAdsSettings.asset) · [示例裁剪规则](GoogleMobileAds/link.xml)

## 加载时自动处理广告隐私授权

新建广告隐私配置时，默认勾选「显示业务预弹框」，不勾选「显示 GDPR 页面前先弹出业务预弹框」。按此配置运行 AdDemo 时，需要展示 GDPR 表单的用户直接看到官方表单，范围外的用户仍可看到首次业务提示。已有配置会保留上次保存的选择，修改后请按目标平台、渠道和模式重新导出。

取消勾选顶部的总开关并重新导出后，AdDemo 跳过默认页、自定义页和编辑器预览。插件继续按规则处理 UMP、ATT 和广告初始化等待。

在 Nova Config 的「SDK 配置 → 广告隐私授权」填写「用户协议网址」和「隐私政策网址」，保存并按目标平台、渠道和模式导出。使用 MAX 时，先保存原协议链接及各语言的 iOS 跟踪用途说明，再到 MAX Integration Manager 关闭 `Enable MAX Terms and Privacy Policy Flow`。这是工程级开关，双开时 Android 和 iOS 构建均会中止。使用项目自己的 AdMob App ID 和已发布的欧洲法规消息。iOS 在同一插件内填写实际的跟踪用途说明，并停用由 Google 消息触发的重复 ATT 请求。广告隐私包的 `Nova/Doc/INDEX.md` 提供迁移步骤。

预加载第 4 步检查配置并等待 SDK 调度。广告隐私插件在初始化时自动更新 UMP，同时继续加载数据表、UI 等模块。开启「显示业务预弹框」且满足展示条件时，插件按「业务预弹框预制体路径」加载独立面板。默认路径为 `NovaAdPrivacy/AdPrivacyPrePromptView`，项目可填自己的 Resources 相对路径，如 `Privacy/StudioPanel`。无需 UI 表、手动注册或首页调用。面板可覆盖后打开的首页，玩家确认继续后才进入适用的官方表单和 ATT。勾选「显示 GDPR 页面前先弹出业务预弹框」时，符合首次展示条件的玩家先看业务提示，再看 GDPR 页。直接看过 GDPR 页也会消耗首次机会。

**打包后未看到预弹框**　若直接出现 Google 表单，先检查两个业务预弹开关是否都已勾选并导出到本次构建的配置。首次安装无需已有 TCF 标记。若之前已经展示业务页、展示过 Google 表单或 UMP 已收集选择，覆盖安装不会再次预弹。编辑器的预览记录与手机独立。启用 Nova Debug 日志后，搜索 `广告隐私预弹判定` 核对实际路径、表单可用性及展示记录。若未取得国家码且 UMP 更新失败，或表单预加载失败，本轮不会预弹。

全球投放时，隐私插件用 `Nova.Network.CountryCode` 判断普通表单范围。EEA、英国、瑞士、巴西和国家未知时由 UMP 决定。已知在名单外时，普通首次提示只看总开关和首次记录，即使 UMP 更新失败或返回 `Unknown` 也可显示。返回 `Required` 时跳过普通表单，保留原状态和隐私选项。无 Cloudflare 响应头且本轮没有其他有效回包时按未知处理。详见广告隐私包 `Nova/Doc/INDEX.md` 的「普通启动表单与国家范围」。

每次冷启动都更新 UMP，Nova 只保存预弹框展示记录。用 iOS 澳大利亚网络测试 AdMob 全球消息时，先核对 `网络国家=AU`、`更新成功=True`、`UMP=Required`、`路径=OutsideTarget`。首次启动尚无目的 1 选择时，关闭业务提示后应跳过普通表单，在「广告隐私 ATT 判定」看到 `结果=检查系统权限`，即使 `GDPR 标记=True`。已看过或关闭业务提示的用户无需清档。目的 1 明确拒绝时仍跳过 ATT，系统权限已决定时不会重复弹窗。

手机端的广告渠道等待业务提示确认、必要的 UMP 表单和首次适用的 ATT 请求结束。用户拒绝也算结束。UMP 更新、预加载或展示失败时跳过 ATT，仍等适用的业务提示确认后尝试启动广告。断网时无法保证填充。若 iOS 返回未决定，下一次恢复前台时最多再检查一次，广告不会重复初始化。[设置页入口](Scripts/Runtime/UIs/DemoAdView/DemoAdView.cs) · [启动调用](Scripts/Runtime/UIs/DemoAdView/DemoAdView.Methods.cs)

### iOS 跟踪授权的多语言说明

在 **Nova → Open Config** 选择 iOS，进入 **SDK 配置 → 广告隐私授权**。协议网址下方的「覆盖默认用户跟踪用途说明」控制默认文案。AdDemo 沿用原中文说明，取消覆盖后使用英语参考文案。下方 8 种语言始终可见，默认灰显。勾选「本地化用户跟踪用途说明」后均可编辑，不需要的语言留空。保存并导出目标渠道和模式的 iOS 配置后重新构建。

在归档的应用中核对各语言的 `InfoPlist.strings`，再用系统尚未记录 ATT 决定的设备检查弹框。编辑器的「条款与隐私」只预览业务页面。迁移已有翻译及处理冲突见广告隐私包 `Nova/Doc/INDEX.md` 的「iOS ATT 多语言」。

### 美国州级消息与隐私选项

首页交互列表中的「隐私选项」按 `AdPrivacy.RequiresPrivacyOptions` 显示，登录前后都可使用。每次打开页面时读取一次，前台重试或选择变化时通过 `AdPrivacy.PrivacyOptionsRequirementChanged` 刷新，退出页面时解除订阅。点击后由 `AdPrivacy.ShowPrivacyOptionsAsync(scope.Token)` 打开适用的官方页面。用户可以多次修改选择，首次业务预弹框存档不会隐藏入口。[按钮绑定](Prefabs/UIs/DemoAdView/DemoAdView.prefab) · [页面逻辑](Scripts/Runtime/UIs/DemoAdView/DemoAdView.Methods.cs)

1. 在 AdMob 为当前应用发布[美国州级法规消息](https://support.google.com/admob/answer/10860309?hl=zh-Hans)。美国州级表单从玩家主动点击的入口打开。欧洲消息如定向全球，也可能在美国启动时显示。
2. 需要模拟时，在测试用的「SDK 配置 → 广告隐私授权」填写 UMP 日志提供的测试设备哈希，选择「美国受监管州」，保存并导出当前平台的配置。开启 Unity Development Build 后在对应设备冷启动。Android 仅在 Google 确认测试设备后同步本地范围。iOS 的模拟参数只交给 Google，Nova 仍按网络国家筛选普通表单。请对照检查同包的未登记真机。测试完成后选「关闭（真实地区）」并清空哈希，发布配置中不保留测试设备数据。
3. 核对未登录也能打开官方隐私选项、重复点击不会叠加、返回后按 UMP 最新结果刷新。不要用隐私选项按钮是否可见判断所在国家或广告许可。编辑器没有真实 UMP 地区判定，默认不显示该按钮。

### 编辑器首次预览与重看

打开 AdDemo 场景并点击 Play。隐私包在「条款与隐私」首次可见时保存预览记录，再次 Play 或重启 Unity 会跳过。配置自定义预制体时共用这条记录。预览期间广告渠道保持关闭，UMP 和系统 ATT 的实际流程在手机上验证。

要重看默认面板或切换到自定义页预览，可以清除这一条预览记录。

1. 停止 Play，在 AdDemo 场景的 Hierarchy 中选中 `Nova/Persist`。
2. 在 Inspector 展开「FileFragment（Editor）」和 `AdDemoEditorPreview` 分类，点击 **`PrivacyPromptShown` 条目行**右侧的「清除」。
3. 再次 Play，插件初始化时即可重看。默认预制体位于广告隐私包的 `Nova/Resources/NovaAdPrivacy/AdPrivacyPrePromptView.prefab`。项目改文案时使用自己的字体，组件绑定见该包的 `Nova/Doc/PrePromptExample.md`。

这条记录只表示在编辑器看过业务面板。手机使用独立的 CMP 展示记录，广告启动取决于本轮隐私流程是否完成。

## 先登录，再操作广告

页面打开时只显示交互区的“登录”按钮，广告渠道、请求、就绪检查、展示及 Banner 控件全部隐藏。点击登录会调用 `Nova.Network.Kit<Login>().Async(string.Empty, string.Empty, false)`；成功后隐藏登录按钮并显示广告控件，失败时保留登录按钮供重试。标题栏与反馈区仍可使用。关闭再打开页面需要重新点击登录；关闭页面不会取消 GameLogin 的身份请求，旧页面的迟到结果不会修改新页面。

登录成功后开放页面广告操作。广告隐私流程与登录各自独立。放行后，MAX 和独立 AdMob 在各自初始化成功时预加载已配置的全屏广告。 [业务调用与参数](#业务调用与参数)

导入 AdDemo 前，打开 **Nova → Open PlugPals**。按原样使用示例时，在外网仓库的「SDK」分类安装广告隐私授权（`com.solotopia.nova.framework.sdk.ad.privacy`）、MAX（`com.solotopia.nova.framework.sdk.max`）、TGA（`com.solotopia.nova.framework.sdk.tga`）、AppsFlyer（`com.solotopia.nova.framework.sdk.appsflyer`）和 Firebase（`com.solotopia.nova.framework.sdk.firebase`），在「业务核心」分类安装 GameLogin（`com.solotopia.nova.framework.kit.network.gamelogin`）。示例的默认配置启用了广告聚合、广告隐私、TGA、AppsFlyer 和 Firebase，GameLogin 用于页面登录；正式构建还会按示例清单复制 MAX、TGA 和 GameLogin 的 AOT 元数据。GameLogin 固定使用内置指令 `GameAccountLogin`。示例通过 `GameServer` 向 `/v1/user/loginV1` 发送 POST 请求，项目可以在 `NetworkCmdsBuiltin.xlsx` 调整该指令的路由。Prefab 的 `m_LoginButton` 已绑定 `LoginButton`，广告交互区默认隐藏。原生广告初始化由隐私插件放行。维护预制体时，登录按钮须正确赋给 `m_LoginButton`，且为 `m_InteractionRoot` 的直接子节点；代码以这个关系互斥显示登录按钮和其他广告控件，不能只新增脚本字段而漏掉 Prefab 绑定。

## 广告组配置

在广告聚合面板的 MAX 中，`RVPlacementGroups`（激励）、`InterPlacementGroups`（插屏）、`AppOpenPlacementGroups`（开屏）都是 List，每项是一组，项内用英文逗号 `,` 或竖线 `|` 分隔串行尝试的真实 ID，两种分隔符同义。没有广告组选择模式。

例如列表 `["A1,A2,A3", "B1|B2"]` 表示两个组，Inspector 中分别填写 `A1,A2,A3` 和 `B1|B2`；首次 A1 / B1 并发请求。A1 失败推进 A2，A2 失败推进 A3，任一项成功停止本组后项并归零该组间隔下标；B 组独立运行。整个组本轮全部 ID 失败后，才按 `AdPluginConfig.ChannelConfigs.GroupRetryIntervalsSeconds` 等待并从首项开始下一轮。全部渠道与格式共用同一序列，各组独立计数，到末项后循环回首项，默认等待 `2、4、8、16、32、2……` 秒；空序列或任意非有限正数使整个序列回退默认值。

示例名称需要替换成后台真实 ID，不把示例 ID 或整个 JSON 数组填入正式配置。解析时 Trim 并过滤空项；同一格式内重复 ID、分号、中文分隔符和 JSON 结构会报错，不自动去重。旧 Sample 单 ID 列表每项自然成为单 ID 组；`BannerPlacementIds` 仍是每项一个真实 ID，并沿用 MAX 原厂自动刷新，不使用全屏组串行策略。

配置源为 [Editor/ConfigMaster.asset](./Editor/ConfigMaster.asset)，正式 Config 导出物为 [Configs/ConfigRuntime.asset](./Configs/ConfigRuntime.asset)。旧序列化字段由 `FormerlySerializedAs` 迁移。编辑时选择目标 Platform / Channel / DevelopMode 坐标，保存 Master，再正式导出该坐标的 Runtime 配置，核对原始组串、展开真实 ID 与全局间隔秒数；配置导出受 Unity Active BuildTarget 门禁约束。

示例默认启用 MAX。Android、iOS 的独立 AdMob 渠道配置保留，默认关闭。导入后先在目标平台填写自己项目的应用 ID、SDK Key 和广告位，再从 Config 导出运行配置。

在 Android 上查应用 ID 时，先核对本次导出的运行配置。构建预处理会把已启用的 MAX 配置写入 AppLovin Settings；启用独立 AdMob 后，它的处理器还会把 `AppIdAndroid` 写入 Google Settings。仅启用 MAX 时，独立 AdMob 处理器跳过这项写入，因此导入的两份 Settings 中可以保留先前的值。[运行配置](Configs/ConfigRuntime.asset) · [AppLovin Settings](Resources/AppLovinSettings.asset) · [Google Settings](GoogleMobileAds/Resources/GoogleMobileAdsSettings.asset)

要测试独立 AdMob，先安装下文说明的渠道包，在 Config 的「广告聚合」中启用该平台的 AdMob 并填写 ID。使用 HybridCLR 补充该程序集元数据时，在 Config 的 HybridCLR 面板添加 `NovaFramework.SDK.AdMobAdPlugin.Runtime.dll`，源为 `HybridCLRData/AssembliesPostIl2CppStrip/{ActiveBuildTarget}/NovaFramework.SDK.AdMobAdPlugin.Runtime.dll`，目标为导入后示例的 `Dlls/AOTMetas/NovaFramework.SDK.AdMobAdPlugin.Runtime.dll.bytes`，资源地址为 DLL 文件名。保存配置并重新导出该平台的 Runtime 后，再生成并复制 AOT 元数据、构建资源并测试广告。[示例 Runtime 配置](Configs/ConfigRuntime.asset)

iOS 同时测试这两个渠道时，在独立 AdMob 填写 `AppIdIOS`。MAX 如也填写 `AdMobAppIdIOS`，两者须相同。重新导出该坐标的配置并构建后，可在 Xcode 工程的 `Info.plist` 中核对 `GADApplicationIdentifier`。[构建配置说明](#跨包文档定位)

## 查询 AdMob 应用和广告位

在 Google Cloud 项目启用 **AdMob API** 并创建 OAuth 客户端。用可访问目标 AdMob 账号的 Google 用户授权 `https://www.googleapis.com/auth/admob.readonly`，将授权码换成 Access Token。只查一次可使用 Google OAuth Playground，在配置中选择自有的 Web OAuth 客户端，并将 `https://developers.google.com/oauthplayground` 加入该客户端的授权重定向 URI。本机脚本可用桌面应用 OAuth 客户端，首次浏览器授权后用加密保存的 Refresh Token 换取新的 Access Token。 [AdMob API 接入](https://developers.google.com/admob/api/v1/getting-started) · [OAuth Playground](https://developers.google.com/oauthplayground/) · [桌面应用授权](https://developers.google.com/identity/protocols/oauth2/native-app)

使用 `Authorization: Bearer <access_token>` 请求 `https://admob.googleapis.com`。

1. `GET /v1/accounts` 获取授权账号的资源名，格式为 `accounts/pub-…`。 [账号列表](https://developers.google.com/admob/api/reference/rest/v1/accounts/list)
2. `GET /v1/{账号资源名}/apps` 结合 `platform` 和 `linkedAppInfo.displayName` 或 `manualAppInfo.displayName` 找到 `appId`，格式为 `ca-app-pub-…~…`。 [应用列表](https://developers.google.com/admob/api/reference/rest/v1/accounts.apps/list)
3. `GET /v1/{账号资源名}/adUnits` 列出该账号的广告位。在返回的 `adUnits` 列表中按上一步的 `appId` 筛选，读取 `displayName`、`adFormat` 和 `adUnitId`。广告位 ID 格式为 `ca-app-pub-…/…`。三个列表接口返回 `nextPageToken` 时，用 `pageToken` 继续读取下一页。 [广告位列表](https://developers.google.com/admob/api/reference/rest/v1/accounts.adUnits/list)

维护 AdDemo 的 Android 配置时，在 Config 的「广告聚合」中把后台查到的 Android 应用 ID 同步到 MAX 和独立 AdMob 的 Android App ID 字段。将查到的广告位 ID 按格式填入独立 AdMob 的对应广告位配置。保存后重新导出目标坐标的 Runtime，并核对导出值。 [配置源](Editor/ConfigMaster.asset) · [运行配置](Configs/ConfigRuntime.asset)

## 广告收益上报

在 Android Logcat 或 iOS 控制台筛选 `AD_OBJ_PRICE`，可查看 AdMob 插屏或激励加载时的单次展示价格。例如 `valueMicros=192` 对应 `revenueUSD=0.000192`、`ecpmUSD=0.192`。取不到价格时加载结果填 0。播放后筛选 `原厂收益回调`，用相同的 `format`、`placement`、`loadTicks` 对照 Google 给出的展示收益。两条日志都需要移动端 Player 启用 Nova Debug 日志。[AdMob 加载价与展示收益](README.md#跨包文档定位)（`com.solotopia.nova.framework.sdk.admob` 包内 `Nova/Doc/AdMobAdPlugin.md#插屏和激励的加载价格`）

MAX Banner 的 `ad_ilrd` 和后台收益协议共用一份累计。当前阈值为 5，前四笔保存，第五笔在 ILRD 派发时用同一批总金额及最后一笔的广告位上报。打点目标全部不可用时保留累计，恢复后随一次 ILRD 派发。派发后清批，网络失败会记录警告。独立 AdMob 收到 Google `OnAdPaid` 后，在本渠道累计 Banner 收益，全屏收益按笔上报。`RevenuePaid` 逐笔通知业务，协议条数按发送批次计算。

示例已在广告全局配置中启用收益上报，固定使用内置指令 `AdRevenueReport`。渠道在自己的收益派发入口显式调用基类 `StartRevenueReport`：MAX 为 `TrackMaxAdIlrd`，AdMob 为 `TrackAdMobRevenue`。基类生成稳定的 `report_id`，由 `Services/AdRevenueReportNetService.cs` 发送 `PbNetIAAReportReq`；业务页面无需直接调用网络接口。`RaiseRevenue` / `RaiseRevenueImmediately` 只通知原始收益。

请求的 `iaa.ad_type` 和 `ad_channel` 分别记录广告格式和渠道名，`iaa.ad_id` 记录实际广告位，`iaa.price_usd` 记录本次上报的美元金额。示例导出的 `AdRevenueReport` 路径是 `/v1/taijiv2/report`。项目调整服务端地址时，在内置网络指令表修改对应行并重新导出，再核对设备加载的路由。[示例指令表](Excels/Networks/Cmds/NetworkCmdsBuiltin.xlsx) · [已导出的路由](Jsons/NetworkCmdsBuiltin.json)

`AdPlugin.Events.RevenuePaid` 只是 Unity 主线程收益业务通知，表示收益事件已经进入广告聚合层，不表示网络请求已成功或服务端已经计入。网络失败、业务 `error_code`、`duplicate` 等结果以收益上报 Service 日志和响应为准。升级前未填写收益上报指令的项目会保留关闭状态，需要上报时可在广告全局配置中开启。

安装包按实际日志顺序核对：“广告收益上报配置 / 未启用”（Info）→“收到广告收益 / 已跳过”（Debug）→“广告收益上报参数”（Debug）→“广告收益上报网络结果”（Debug）。当前没有单独的 Info“准备发送”日志；关闭 Debug 时只看到初始化 Info 和异常 Warning，并不意味着协议一定没有发出。响应 JSON 可能省略 false / 0，外层状态和 `data.iaa_report_id / utc_day / duplicate / error_code` 需分开核对。MAX 原厂日志开关不能替代 Nova Debug 与 Player 日志配置。旧字段自动迁移；更新 Runtime 后还须更新设备实际使用的配置 Bundle、首包或热更新版本。完整发送与错误边界见[收益协议与日志](README.md#跨包文档定位)（`com.solotopia.nova.framework.sdk.ad` 包内 `Nova/Doc/INDEX.md#广告收益上报-proto-协议层`）。

要对账一笔收益，从设备的“广告收益上报参数”取出 `report_id`，用同一 ID 查“广告收益上报网络结果”，核对响应回显的 `iaa_report_id`、业务码和重复标记，再对照服务端记录。MAX Banner 达到阈值后按这一批的 ID 和累计金额对账。[收益协议与日志](#跨包文档定位)

## 入口与依赖

[AdDemo.unity](./AdDemo.unity) 是本地演示场景。`ProcedurePreload` 按顺序加载 Persist、Localization、Network，等待 `Nova.SDK.InitializeTask`，再加载 Table、UI、Sound、Vibrate，之后进入 `ProcedurePlaying` 并通过 `Nova.UI.OpenUIViewAsync<DemoAdView>()` 打开页面。

页面通过 `Nova.SDK.TryGet(out AdPlugin adPlugin)` 获取聚合插件。反馈区会提示插件不可用、所选渠道的请求结果和就绪状态。[Demo 广告调用](Scripts/Runtime/UIs/DemoAdView/DemoAdView.Methods.cs)

示例使用广告聚合包 `com.solotopia.nova.framework.sdk.ad`。测试独立 AdMob 需要 `com.solotopia.nova.framework.sdk.admob`，该包通过 OpenUPM 引入 `com.google.ads.mobile` 11.7.0。Nova 开发工程使用本地 UPM 包，其他项目可从持有的包源码安装，或在有访问权限的 PlugPals 内部云仓库选择已分发版本。测试 MAX 使用 `com.solotopia.nova.framework.sdk.max` 和其适配器。请在 Android 或 iOS Player 验证广告，Sample 的 Runtime 程序集排除了 WebGL。[渠道包与 iOS 构建说明](#跨包文档定位)

## 业务调用与参数

页面登录成功后，选择 MAX 或 AdMob。以插屏为例，点击 `IsReady(Interstitial)` 查询缓存，就绪后可直接点击 `ShowAsync(Interstitial)`。暂未就绪时，可等广告加载事件后再查一次，或点击 `RequestAsync(Interstitial)` 主动加载或等待当前一轮。Banner 首次加载使用 `RequestAsync(Banner)` 按钮。

页面按钮采用以下调用；请求和展示都使用页面本次打开期间的 `m_AdViewCts.Token`：

| 操作 | 当前调用 | 反馈含义 |
|---|---|---|
| 打开广告调试器 | `TryOpenChannelDebugger(channel, onError)` | `true` 表示已向所选渠道发出打开请求。AdMob 打开失败时在反馈区显示原厂原因 |
| 请求激励 / 插屏 / 开屏 | `RequestChannelAsync(channel, format, customProps, token)` | 可复用正在加载的首轮或已就绪的缓存，返回所选渠道的 `AdLoadResult` |
| 查询激励 / 插屏 / 开屏就绪 | `IsChannelReady(channel, format)` | 查询所选渠道该格式是否可播 |
| 展示激励 / 插屏 / 开屏 | `ShowChannelAsync(channel, format, customProps, token)` | 就绪后直接展示所选渠道的缓存，展示和奖励结果见事件 |
| 请求 Banner | `RequestBannerAsync(channel, customProps: customProps, ct: token)` | 加载所选渠道的首个 Banner 广告位，成功后自动显示 |
| 显示 / 隐藏 / 销毁 Banner | `TryShowChannelBanner(channel)` / `HideChannelBanner(channel)` / `DestroyChannelBanner(channel)` | 显示、隐藏或销毁所选渠道的 Banner |

`BuildAdCustomProps` 每次构造新的 `Dictionary<string, object>`，字段如下：

| key | value |
|---|---|
| `debug_ui` | `true` |
| `debug_ad_channel` | 「广告渠道」下拉框所选的 `"MAX"` 或 `"AdMob"` |
| `debug_format` | `format.ToString()`，如 `"Rewarded"`、`"Interstitial"`、`"Banner"`、`"AppOpen"` |
| `debug_custom_data` | 对应格式输入框的非空原始文本；空文本或输入框缺失时不写此 key |

页面将所选渠道作为 `channel` 参数传入请求、就绪查询和展示。选中 AdMob 后，即使 MAX 已有就绪广告，该次操作也只会使用 AdMob。`debug_ad_channel` 和 `debug_custom_data` 是打点的附加属性。业务需要跨渠道选择时可使用聚合接口 `IAdPlugin.RequestAsync` 和 `ShowAsync`。

本轮所观察的全部有效广告组失败会返回失败，已启动的组继续后台重试；配置错误、格式未配置或渠道不可用不代表存在正在运行的组。单次 `AdLoadFailed` 只代表某个 ID 的尝试失败，后续 ID 仍可能继续成功。

任一全屏广告仍在原生展示时，新的定向展示也受全局占用限制，触发 `ShowFailed`（`Busy(-12)`）。所选渠道没有就绪广告时，页面会提示并跳过播放。

点一次「请求 Banner」，所选渠道的首个 Banner 加载成功后会自动显示。可以用下面的顺序验证按钮行为。

- 首次加载中点「隐藏」，随后在就绪前点「显示」，反馈区会提示「当前没有可显示的 Banner，请先请求并等待加载成功。」加载成功后横幅仍然隐藏，此时再点一次「显示」即可显示已加载的广告。
- 加载中点「销毁」会结束当前请求并释放视图。再点「请求 Banner」会创建新视图，等待新视图自己的加载结果。

## 事件与生命周期

页面 `OnOpen` 建立等待令牌并订阅以下 `AdPlugin.Events`；`OnClose` 取消、释放令牌并成对注销订阅：

| 事件 | payload | 页面观察的实际语义 |
|---|---|---|
| `InitResult` | `bool` | 渠道初始化结果的全局通知；Sticky 补发最近结果 |
| `AdLoaded` | `AdLoadResult` | 启动预加载和业务请求的单广告位加载成功都会进入该事件，Sticky 补发最近结果 |
| `AdLoadFailed` | `AdLoadResult` | 一个真实 ID 尝试失败；Sticky 补发最近失败 |
| `ShowCompleted` | `AdResult` | 原厂 displayed 成功；不表示广告已关闭或激励已完成 |
| `ShowFailed` | `AdResult` | 展示失败，包括全屏 Busy |
| `AdClosed` | `AdResult` | 原厂关闭终态，包含渠道设置的 `RewardGranted` |
| `RevenuePaid` | `AdEvent` | 广告收益业务通知，反馈格式、真实广告位 ID 与收益 |

后四项使用容量 32 的 Replay 事件，重新打开页面可能补收到历史通知；前三项使用 Sticky 事件，不能把补发记录当作本次按钮操作的新结果。全局事件并非本次请求专属，也没有用 `debug_ad_channel` 过滤。

在 AdMob 和 MAX 的日志中，插屏和开屏的 `ShowCompleted` 与 `AdClosed` 都显示 `rewardGranted=True`、`Completed=False`。激励视频展示时两个值均为 `False`，收到本次渠道奖励回调后，关闭日志才显示两者均为 `True`。Demo 展示回调结果，实际发奖由业务处理。

关闭 Demo 页面只取消业务等待和事件订阅，不取消已经发出的原生 Load / Show，也不释放聚合插件或终止渠道后台重试。全屏占用保持到真实关闭或展示失败终态，不能通过取消页面等待立即释放。

请求和展示在开始时固定本次打开的会话与令牌，等待返回或进入异常反馈前检查页面仍可用、令牌未取消且会话未被替换。关闭后立即重开时，旧任务不会向新页面追加成功、失败或取消反馈。请求失败反馈只报告本轮结果，不将配置缺失或渠道不可用误写为后台重试已运行。

聚合插件和渠道由 SDKManager 统一持有，每个实例只服务一轮生命周期。完整释放后，新的 Manager 初始化周期创建新的聚合与渠道；业务重新获取插件并订阅事件，不对已释放对象再次初始化。当前 Demo 页面关闭、重开复用的是仍存活的聚合插件，不会重启整个 SDK 生命周期。

## 验证边界与相关文档

真实填充、展示、收益和奖励结果需要用有效的后台配置在 Android 或 iOS 设备上验证。测试开屏时，启用 AdMob 并填写有效开屏广告位，再在页面选择 AdMob。MAX 的开屏列表为空。[示例 Runtime 配置](Configs/ConfigRuntime.asset)

验证启动预加载时，在启用 Nova Debug 日志的 Player 上冷启动，查看所选渠道是否有 `reason=StartupPreload` 的全屏请求。登录并执行就绪查询，就绪后直接播放，整个过程可跳过全屏广告的 `RequestAsync` 按钮。检查启动时没有 Banner 请求，再点击 `RequestAsync(Banner)` 核对该次加载和显示。

- [广告聚合文档索引](README.md#跨包文档定位)（`com.solotopia.nova.framework.sdk.ad` 包内 `Nova/Doc/INDEX.md`）
- [广告聚合配置与统一间隔](README.md#跨包文档定位)（`com.solotopia.nova.framework.sdk.ad` 包内 `Nova/Doc/AdPluginConfig.md`）
- [全局广告事件](README.md#跨包文档定位)（`com.solotopia.nova.framework.sdk.ad` 包内 `Nova/Doc/AdPluginEvents.md`）
- [MAX 渠道文档](README.md#跨包文档定位)（`com.solotopia.nova.framework.sdk.max` 包内 `Nova/Doc/MaxAdPlugin.md`）
- [MAX 构建处理器](README.md#跨包文档定位)（`com.solotopia.nova.framework.sdk.max` 包内 `Nova/Doc/MaxAdPluginBuildProcessor.md`）
- [独立 AdMob 当前状态](README.md#跨包文档定位)（`com.solotopia.nova.framework.sdk.admob` 包内 `Nova/Doc/INDEX.md`）
- [Demo 业务调用源码](./Scripts/Runtime/UIs/DemoAdView/DemoAdView.Methods.cs)

导入路径重写、旧版本目录清理、Sample 基类与启动流程的共同边界，见已安装 Framework 的 [Docs/Onboarding/PROJECT_STRUCTURE.md](README.md#跨包文档定位)（`com.solotopia.nova.framework` 包内 `Docs/Onboarding/PROJECT_STRUCTURE.md`） 中“Sample 的导入、辅助工具与页面边界”；本页只补充当前示例的差异。

## 启动配置等待

`ProcedurePreload` 在网络表加载成功后，等待本次启动的同一轮 GM 应用配置拉取，再继续 SDK 等后续步骤；拉取失败、超时或未配置时继续使用当前配置。仍保留原有八步顺序，预加载重试和重复等待不会重新发起启动拉取。Network Inspector 的“启动时GM配置请求超时时间（秒）”默认每次请求 5 秒，主备请求和重试分别计时，整轮总耗时可能超过 5 秒。

## 跨包文档定位

本页链接相对于当前文件；独立包之间不假定相邻安装。先用 `UnityEditor.PackageManager.PackageInfo.GetAllRegisteredPackages()` 按下表精确包名查找，以该包的 `resolvedPath` 为根读取文档入口，再按包内相对链接进入目标。无 Editor 通道时使用当前有效 manifest 或解析工具给出的实际包位置。

| 包名 | 包内文档入口 | 本文引用的包内位置 |
|---|---|---|
| `com.solotopia.nova.framework` | `Docs/INDEX.md` | `Docs/Onboarding/PROJECT_STRUCTURE.md` |
| `com.solotopia.nova.framework.sdk.ad` | `Nova/Doc/INDEX.md` | `Nova/Doc/AdPluginConfig.md`<br>`Nova/Doc/AdPluginEvents.md`<br>`Nova/Doc/INDEX.md`<br>`Nova/Doc/INDEX.md#广告收益上报-proto-协议层` |
| `com.solotopia.nova.framework.sdk.ad.privacy` | `Nova/Doc/INDEX.md` | `Nova/Doc/AdRequestEligibility.md`<br>`Nova/Doc/PrePromptExample.md`<br>`Nova/Resources/NovaAdPrivacy/AdPrivacyPrePromptView.prefab` |
| `com.solotopia.nova.framework.sdk.admob` | `Nova/Doc/INDEX.md` | `README.md`<br>`Nova/Doc/AdMobAdPlugin.md#插屏和激励的加载价格` |
| `com.solotopia.nova.framework.sdk.max` | `Nova/Doc/INDEX.md` | `Nova/Doc/MaxAdPlugin.md`<br>`Nova/Doc/MaxAdPluginBuildProcessor.md` |
