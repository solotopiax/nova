# Nova Framework - SDK - IAP 文档索引

> 本包是 Nova IAP 核心包，负责调度多渠道 Store、提供通用契约和运行期上下文。
> 当前事实以 [Nova/Scripts/Runtime/**](../Scripts/Runtime/) 与本目录活跃文档为准。

[只读排障：支付未进入目标商店](./PaymentTroubleshooting.md#支付未进入目标商店)

## 业务侧公开 API

| 类型 | 命名空间 | 说明 | 文档 |
|---|---|---|---|
| `IAPPlugin` | `NovaFramework.SDK.IAP.Runtime` | SDK 插件入口；提供支付、恢复购买、补单扫描、Store 启停与能力查询 | [IAPPlugin.md](./IAPPlugin.md) |
| `IAPPluginConfig` | `NovaFramework.SDK.IAP.Runtime` | 插件序列化配置；保存调试开关、Loading 面板路径、Store 配置列表和内联商品表 | [IAPPlugin.md](./IAPPlugin.md) |
| `IAPStoreBase` | `NovaFramework.SDK.IAP.Runtime` | Store 抽象基类；封装防重入、Loading、账号、持久化、SKU 过滤和打点 | [IAP-Architecture.md](./IAP-Architecture.md) |
| `IIAPInternalStore` | `NovaFramework.SDK.IAP.Runtime` | 子 Store 内部统一接口，由 `IAPPlugin` 反射发现和路由 | [IAP-Architecture.md](./IAP-Architecture.md) |
| `IIAPProductTable` | `NovaFramework.SDK.IAP.Runtime` | 运行期商品表查询契约，由 `IAPProductTableService` 实现 | [IAPPlugin.md](./IAPPlugin.md) |
| `IAPResult` / `IAPInitResult` | `NovaFramework.SDK.IAP.Runtime` | 支付结果与初始化结果；失败码以 `int` 透传，具体含义由核心层或 Store 层枚举定义 | [IAPPlugin.md](./IAPPlugin.md) |

## 架构文档

- [三家 Store 支付联调与逐笔对账](PaymentTroubleshooting.md) — 购买时序、发货资格、恢复路径和分域错误码。

- [IAPPlugin.md](./IAPPlugin.md) — `IAPPlugin` 类规格、配置、公开 API、生命周期和用法。
- [IAP-Architecture.md](./IAP-Architecture.md) — IAP 核心包架构、Store 扩展规则、错误码分层和数据流。
- [IAPProductCatalogProtocol.md](./IAPProductCatalogProtocol.md) — Editor 商品目录快照、开发/正式上传地址、App AES、一次提交 Action 与脱敏回执；HTTP 接受和后台应用分开验收。

## 当前契约重点

- `IAPResult.ErrorCode` 和 `IAPInitResult.FailReason` 都是 `int` 透传；核心层只定义通用调度错误，渠道 Store 使用自己的错误码枚举。
- `IAPPlugin` 实现 `ISDKLoginReceiver`，由 SDKManager 在就绪及账号变化后交付 UID，不自行订阅 `SDKEventData.UserLogin`；通过 `ISDKInitializationDependencies` 可选等待已启用的 `ITrackPlugin`。
- 支付调用成功与可发货分别由 `IsSuccess`、`CanDeliver` 表示。Android ThirdPay 购买前补单的批次完成结果为成功但不可再次发货，历史订单沿原事件逐笔返回；见 [支付返回值与发货资格](IAPPlugin.md#支付返回值与发货资格)。
- 打点字段 `nova_reason` 由具体 Store 把自身明确枚举转成 `int` 后写入，补充描述写入 `nova_reason_detail`；父包不解释渠道失败枚举和订单号语义。
- 父包不定义跨 Store 的打点失败原因枚举；`nova_reason` 只要求 Store 侧传入明确 `Enum`，具体枚举下沉到各 Store，上报载荷使用枚举整数值。
- `IAPStoreBase` partial 布局固定：无后缀文件保留 public/abstract 调用面，`.Visitors.cs` 放字段和状态属性，`.Methods.cs` 放 protected/private/internal 模板与辅助方法，`.Track.cs` / `.Net.cs` 分别承载打点与网络能力。
- 支付打点统一包含 `nova_platform`、`nova_channel`、`nova_store_type`，分别使用初始化时缓存的平台、运营渠道及实际商店的枚举名称字符串；发送时只复制缓存。路由失败复用插件缓存的平台和渠道，商店类型取当次请求，详见 [三维属性](IAP-Architecture.md#支付打点三维属性)。
- Store 打点 Debug 字段应读取 `IIAPStoreContext.DevelopMode == DevelopMode.Debug`；`EnableAlwaysPaySucceed` 只控制 Editor 调试支付是否跳过真实平台调用，非 Editor 编译态固定关闭。
- Mobile 官方内购的 Unity IAP 购买失败已纳入 `IAPMobileErrorCode` 的 1000+ 专用号段，避免与 Mobile 通用错误码 0-9 冲突。
- 父包不解释渠道订单号语义；例如 Mobile 的 Google 验单和本地支付成功打点使用 purchase token，Apple 才使用 `TransactionId`。
- IAP Products 支持 Inspector 内导出 SKU Excel 模板并导入 Excel，全量覆盖当前 `IAPPluginConfig.Products`；该能力是 Editor 专用导入工具，不接入 Luban，也不改变运行时商品表读取链路。
- Inspector 按钮和 Pipify 的 `iap.product_catalog.upload` Step 保留 `IAPProductCatalogUploader.UploadCurrentAsync` 兼容入口；受控 `nova.project.iap.upload-product-catalog` 通过固定 `IAPProductCatalogActionBridge` 冻结显式导出物并复用同一协议/一次发送核心。精确409仍表示新目录未应用，2xx也不单独证明后台落库；目录提交不等支付、验单或发货完成。
- 登录后自动补单等父包后台任务统一经 IAPPlugin 后台任务入口启动；插件 Dispose 时会先取消后台任务，再释放 Store。后台入口只接受 `Func<CancellationToken, UniTask>`，有返回值的 `UniTask<T>` 方法需要包装后接入。

## 最新支付代码口径

- 父包只负责 Store 发现、商品表、账号同步、支付路由、补单调度、Loading、持久化，以及初始化、购买、默认 guard 失败和通用打点属性工具。
- 初始化失败原因由具体 Store 定义；Mobile 使用 `MobileStoreInitFailureReason`，通过 `IAPInitResult.FailReason` 以 int 透传。
- 支付过程失败原因由具体 Store 定义；Mobile 统一使用 `IAPMobileErrorCode`，本地支付失败和验单失败都按其整数值写入同一个 `nova_reason` 数值域。
- `nova_reason_detail` 只放补充说明，例如协议错误信息、服务端状态、Google token 缺失等，不再承载主失败分类。
- 业务判断不要依赖 `nova_reason`；业务结果仍以 `IAPResult` / `IAPInitResult` 为准。

## 子包

- [`com.solotopia.nova.framework.sdk.iap.mobile`](../../README.md#跨包文档定位)（`com.solotopia.nova.framework.sdk.iap.mobile` 包内 `Nova/DOCS/INDEX.md`）：Google Play + iOS App Store 官方内购 Store。
- [`com.solotopia.nova.framework.sdk.iap.thirdpay`](../../README.md#跨包文档定位)（`com.solotopia.nova.framework.sdk.iap.thirdpay` 包内 `Nova/Doc/INDEX.md`）：第三方支付 Store，含自有系统浏览器、项目回跳配置、Editor 模拟边界、Android 重复点击补单及升级说明。
- [`com.solotopia.nova.framework.sdk.iap.voucher`](../../README.md#跨包文档定位)（`com.solotopia.nova.framework.sdk.iap.voucher` 包内 `Nova/Doc/INDEX.md`）：代金券 Store。

## SDK 初始化与账号规则

本插件由 ConfigMaster 启用。初始化是否等待其他 SDK 由插件的 `ISDKInitializationDependencies` 能力声明决定，`Priority` 不控制启动先后；业务只需目标能力时使用 `Nova.SDK.WaitForPluginAsync<T>()` 并检查 `Ready`。游戏后端登录成功后调用 `Nova.SDK.Login(uid, userProperties)`，框架会在插件就绪后补交最新账号；切换账号再次调用，登出调用 `EndLoginSession()`。新接入 SDK 应按框架 SDK 插件契约 实现。

IAP 当前的 `OnSDKLogin(userId, sessionId)` 只转调 `SetUserId(userId)`，未使用会话编号，也未实现 `ISDKLoginSessionEndReceiver`。`EndLoginSession()` 不会自动清除各 Store 的旧 UID 或取消在途交易；账号隔离和退场边界见 [IAPPlugin.md](./IAPPlugin.md#调度完成不保证所有-store-完成) 及各 Store 文档。

首次登录及切换账号后的补单调用顺序见 [登录后补单](IAPPlugin.md#登录后补单)。
