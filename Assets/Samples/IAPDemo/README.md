# IAPDemo

Android 第三方支付现支持重复点击补单查询，默认开启且窗口为三十分钟。查询到已支付未验订单后只补单，查询失败不会继续创建新订单。查询开关和窗口位于 ThirdPay Store 配置，也可通过 `IIAPThirdPayOrderRecoveryCapable` 修改。多笔补单仍按订单事件展示结果，`PayAsync` 批次完成结果不代表新增一笔可发货订单；详见 [ThirdPay 购买前查询规则](README.md#跨包文档定位)（`com.solotopia.nova.framework.sdk.iap.thirdpay` 包内 `Nova/Doc/ThirdPayStore.md#android-重复点击补单查询`）。Editor 的始终成功模拟开关会跳过真实查询链路，不能据此验收补单。

示例通过 `DemoIAPView` 登录后展示当前工程已安装的支付商店：移动官方支付、第三方支付和金券支付。入口场景为 [IAPDemo.unity](IAPDemo.unity)，入口流程为 `ProcedurePreload`。

进入支付面板前可以选择「登录」或「强制登录」。「登录」按默认游客规则登录。「强制登录」通过 GameLogin 发送 `forceNewAccount=true`，请求服务端新建游客账号。服务端可能软删除同设备的旧游客账号，请在测试环境中使用。任一请求发出后两个按钮都会暂时禁用，登录成功后进入支付面板并触发补单检查。

## 接入与复用

- 保留 IAP Core 与 GameLogin 等 Sample 依赖，按业务需要安装 `com.solotopia.nova.framework.sdk.iap.mobile`、`com.solotopia.nova.framework.sdk.iap.thirdpay` 或 `com.solotopia.nova.framework.sdk.iap.voucher`。可选模块由各自程序集的包版本宏控制；Mobile 与 ThirdPay 不在 WebGL 编译。未安装的商店不会被发现，全部缺失时页面显示占位提示。
- 在 ConfigWindow 配置 `IAPPluginConfig.Products/StoreConfigs`，保存 Master 并导出目标 Runtime。商品维护使用 IAP 的 SKU Excel 模板与导入；网络指令、验单与商户配置请按[对应商店的文档入口](#跨包文档定位)核对。
- 通过 Codex 接入时复用 `nova-project-onboard-sdk-kit` 的支付 reference、配置和网络操作；页面绑定复用已有 UI 操作。各商店统一调用 `IAPPlugin.PayAsync<T>`，专属查询通过 `TryGetCapability` 获取，不为每个 Demo 按钮新增 Skill 或直接反射调用私有方法。
- ThirdPay Panel 只展示消耗品 `1、2`，不会生成非消耗品 `5` 或订阅 `3、4` 的 Demo 支付卡；该约束只作用于示例展示，不限制 ThirdPay Runtime。额外的 `ID1 [首充+额外赠送]` 测试卡会携带首充物品 `1001 × 1` 和额外赠送物品 `1002 × 2`，普通支付卡不携带奖励参数。

用户只需描述“给商品配置价格和商店”“做一个购买页面”“检查为什么验单失败”。Codex 从实际安装 Framework 的 [Docs/START_HERE.md](README.md#跨包文档定位)（`com.solotopia.nova.framework` 包内 `Docs/START_HERE.md`）、[Agents/INDEX.md](README.md#跨包文档定位)（`com.solotopia.nova.framework` 包内 `Agents/INDEX.md`） 读取共享底线与路由，再读取任务需要的支付 reference；商品 Excel 与内联配置复用确定性准备、配置保存和验证链，不需记住 Skill ID。查阅、模拟和实际下单、恢复、金券变更的授权与证据分别核对。

## 页面关闭与异步结果

每次页面会话持有一个 `DemoIAPBridge`。关闭时先使页面会话失效、释放 Bridge 并取消绑定到它的异步等待，再清理商店模块。重新打开会创建另一 Bridge；登录、查询、支付、恢复购买和金券刷新在等待后核对原 Bridge，旧任务不会改新页面的登录状态、商品缓存、余额、按钮或反馈。

应用退出时，`DemoIAPView.OnApplicationQuit` 会先标记页面失效并释放 Bridge，退订 IAP 全局事件。随后 SDK 清理期间产生的支付失败、恢复购买事件或补单结果不会再向正在销毁的反馈区创建 UI 节点；商店订单和验单仍由 IAP 核心按原有流程处理。

GameLogin 当前没有页面取消参数，关闭页面不会取消其身份请求，只会丢弃旧页面的展示结果。关闭也不等于撤销商店订单或支付；交易、验单、补单与履约仍由既有 IAP 核心和业务服务处理。取消后不向关闭页面写提示；非取消异常仍保留在当前反馈或 Console，不因页面已关闭而静默丢失。

当前 IAP 通过 SDKManager 接收 UID，不直接订阅旧的登录事件；它未消费 SDK 登录 `sessionId`，也没有登出接收接口。结束 SDK 登录会话不等于清空 Store UID 或取消旧交易，业务退出账号时还须按项目现有会话规则限制购买入口并处理在途结果。

## 验证边界

核对 Android 购买前补单时，在 Android 测试设备上使用已确认的测试账号、商品和服务端环境；Editor 仅提供“始终支付成功”模拟，关闭后真实第三方购买在建单前明确失败：首次没有时间记录时正常进入支付；窗口内重复点击应先查询，服务端命中后只补单，查询失败时不得继续新建订单。业务执行授权仍按接入流程确认，不能为了查看配置自动发起真实支付。

若界面显示本次调用成功但没有新的可发货订单，先检查是否为历史订单批次完成；`CanDeliver=false` 的汇总不能追加奖励。关闭购买前查询后仍可能收到独立后台补单事件，这两项行为分别验收。运行时设置与错误码见 [ThirdPay 配置能力](README.md#跨包文档定位)（`com.solotopia.nova.framework.sdk.iap.thirdpay` 包内 `Nova/Doc/ThirdPayStoreConfig.md#运行时调整购买前查询`） 和 [返回与失败处理](README.md#跨包文档定位)（`com.solotopia.nova.framework.sdk.iap.thirdpay` 包内 `Nova/Doc/ThirdPayStore.md#购买前补单的返回与失败处理`）。

各模块的 Refresh 含义不同：Mobile 更新平台商品信息，ThirdPay 查询当前支付快照，Voucher 拉取远端钱包，不能把统一按钮当作统一商店就绪证明。Bridge 展示的 InitResult、PaySuccess、PayFailed、SubscriptionRestored、NonConsumeRestored 是可重放事件，订阅时可能立即收到缓存；展示回调不负责给玩家发货。错误应同时保留 ErrorSource 与 ErrorCode，避免把不同域的同值错误码混为一类。

Demo 在 GameLogin 成功后主动调用 `CheckLocalOrdersAsync`。接入支持切号的项目时，每次换到已登录账号后也要调用一次。官方内购收到可识别的待确认订单时，如果购买人是其他账号，或 IAP 尚未收到登录 UID，就把订单保存到购买人的本地存档。购买人重新登录后，扫描会继续处理还需验单的订单。

### 启动后看哪条恢复反馈

| Mobile 商品 | 查看 Demo 反馈 |
|---|---|
| 消耗品 | 有待办订单、验单允许发货且本轮尚未通知该单时，查看 `PaySuccess`。已消费并处理完的商品不会在每次启动时再返回。 |
| 有效订阅 | 查看 `SubscriptionRestored` 及逐笔结果。平台持有记录还需结合订阅到期时间和服务端验单判断。 |
| 非消耗品 | 查看 `NonConsumeRestored` 及逐笔结果。部分已补发订单也会列出，发货前检查 `IsSuccess && CanDeliver`。 |

登录后的补单扫描会刷新订阅和非消耗品权益；面板上的「恢复订阅」按钮还会请求平台恢复交易，并返回这两类商品的结果。一次权益刷新结束时两类事件各有一条汇总，`count=0` 表示该次事件没有收集到该类结果。页面没有出现对应事件时，先确认已登录并订阅事件，再核对本次启动日志中的「平台已有购买拉取完成」、权益刷新延后原因和「权益查询回调」。重新打开页面时可能先看到重放的历史反馈。[反馈区事件实现](Scripts/Runtime/UIs/DemoIAPView/DemoIAPBridge/DemoIAPBridge.Event.cs)

正式业务按真实订单号幂等发货。Mobile 的 UID 与 Receipt 参数编码保留输入大小写，平台 UUID 往返可能规范大小写。Voucher 按当前账号的交易日志和服务端结果恢复，结果不回填 `ReceiptParam`。

### 请求与测试环境

自定义 Receipt 参数原样交给编码链，输入框的占位文字不构成校验或可信订单信息；订单号、回执参数和钱包调试输出应脱敏。模块只从当前已加载程序集发现实现，缺失模板或模块实例创建失败可能留下部分面板，不提供安装、资源加载或跨模块初始化的事务保证。

示例价格按 invariant decimal 读取并要求大于零，再乘 1000、以 AwayFromZero 取整为 long；此处 mills 表示千分之一货币单位，不是“分”。溢出或取整后非正会拒绝。取得 IAPPlugin 或显示平台名称也不代表对应商店已连接；可选模块发现只反映已编译程序集，不自动安装缺失包。导入和辅助工具的共同边界见 Framework [Docs/Onboarding/PROJECT_STRUCTURE.md](README.md#跨包文档定位)（`com.solotopia.nova.framework` 包内 `Docs/Onboarding/PROJECT_STRUCTURE.md`） 的 Sample 小节。

编译和 Editor 模拟只能验证本地调用与展示，真实支付、Restore、服务端验单、幂等发货和商户资格仍需相应平台及业务服务验收。金券测试发放会修改服务端测试资产，仅在明确授权的测试环境使用。生命周期验收需实际覆盖请求进行中关闭、立即重开及旧任务结束三个阶段。

## 启动配置等待

`ProcedurePreload` 在网络表加载成功后，等待本次启动的同一轮 GM 应用配置拉取，再继续 SDK 等后续步骤；拉取失败、超时或未配置时继续使用当前配置。仍保留原有八步顺序，预加载重试和重复等待不会重新发起启动拉取。Network Inspector 的“启动时GM配置请求超时时间（秒）”默认每次请求 5 秒，主备请求和重试分别计时，整轮总耗时可能超过 5 秒。

## 第三方支付页验证

ThirdPay 无需安装 UniWebView。iOS Safe Browsing 使用系统 `SFSafariViewController`；包内构建处理器只链接 `SafariServices.framework`，回跳由项目实际配置接入，不自动注册 `uniwebview`。Android 保留现有 Auth Tab / Custom Tabs / 系统浏览器链。Editor 打开 IAP 的“始终支付成功”可验证界面反馈；关闭后真实第三方购买在建单前明确失败，真实页面、回跳和验单在对应测试设备验证。

升级与配置说明见 [ThirdPay 文档定位](README.md#跨包文档定位)（`com.solotopia.nova.framework.sdk.iap.thirdpay` 包内 `Nova/Doc/ThirdPayStore.md#自有系统浏览器与升级说明`）。

## 跨包文档定位

本页链接相对于当前文件；独立包之间不假定相邻安装。先用 `UnityEditor.PackageManager.PackageInfo.GetAllRegisteredPackages()` 按下表精确包名查找，以该包的 `resolvedPath` 为根读取文档入口，再按包内相对链接进入目标。无 Editor 通道时使用当前有效 manifest 或解析工具给出的实际包位置。

| 包名 | 包内文档入口 | 本文引用的包内位置 |
|---|---|---|
| `com.solotopia.nova.framework` | `Docs/INDEX.md` | `Agents/INDEX.md`<br>`Docs/Onboarding/PROJECT_STRUCTURE.md`<br>`Docs/START_HERE.md` |
| `com.solotopia.nova.framework.sdk.iap` | `Nova/Doc/INDEX.md` | `Nova/Doc/PaymentTroubleshooting.md` |
| `com.solotopia.nova.framework.sdk.iap.mobile` | `Nova/DOCS/INDEX.md` | `Nova/DOCS/MobileStore.md#平台待确认订单的账号归属` |
| `com.solotopia.nova.framework.sdk.iap.thirdpay` | `Nova/Doc/INDEX.md` | `Nova/Doc/ThirdPayStore.md#android-重复点击补单查询`<br>`Nova/Doc/ThirdPayStore.md#购买前补单的返回与失败处理`<br>`Nova/Doc/ThirdPayStoreConfig.md#运行时调整购买前查询`<br>`Nova/Doc/ThirdPayStore.md#自有系统浏览器与升级说明` |
| `com.solotopia.nova.framework.sdk.iap.voucher` | `Nova/Doc/INDEX.md` | `Nova/Doc/VoucherStore.md#4-journal-与恢复` |
