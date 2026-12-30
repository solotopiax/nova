# Nova Framework - SDK - IAP - Mobile 文档索引

> 本包是 Nova IAP 的移动端官方内购商店，实现 Google Play 与 iOS App Store 支付链路。
> 当前事实以 [Nova/Scripts/Runtime/**](../Scripts/Runtime/) 与本目录活跃文档为准。

[只读排障：移动商店商品不可用](./MobileInitService.md#移动商店商品不可用)

## 业务侧公开 API

| 类型 | 命名空间 | 说明 | 文档 |
|---|---|---|---|
| `MobileStore` | `NovaFramework.SDK.IAP.Mobile.Runtime` | Mobile IAP Store，通过父包 `IAPPlugin` 反射发现并初始化 | [MobileStore.md](./MobileStore.md) |
| `IAPMobileRequest` | `NovaFramework.SDK.IAP.Runtime` | Mobile 渠道支付请求，继承 `IAPRequest` | [MobileStore.md](./MobileStore.md) |
| `MobileStoreConfig` | `NovaFramework.SDK.IAP.Mobile.Runtime` | 设置商店启用状态和商品拉取重试间隔；Google / Apple 查单、验单路由由包内指令表提供 | [MobileStore 配置与旧路由迁移](./MobileStore.md#2-配置) |
| `IIAPMobileQueryCapable` | `NovaFramework.SDK.IAP.Runtime` | 平台商品信息查询能力 | [MobileStore.md](./MobileStore.md) |
| `IIAPMobileSubscriptionCapable` | `NovaFramework.SDK.IAP.Runtime` | 订阅到期、非消耗品持有、订阅有效期查询能力 | [MobileStore.md](./MobileStore.md) |
| `IAPMobileErrorCode` | `NovaFramework.SDK.IAP.Mobile.Runtime` | 移动端官方内购商店支付过程失败原因；通过 `IAPResult.ErrorCode` 返回，也写入失败打点 `nova_reason` | [MobileStore.md](./MobileStore.md) |
| `MobileIapNetService` | `NovaFramework.SDK.IAP.Mobile.Runtime` | 查单与批量验单协议封装 | [MobileUtils.md](./MobileUtils.md) |

## 架构文档

- [MobileIAP-Architecture.md](./MobileIAP-Architecture.md) — Mobile IAP 服务拆分、Unity IAP 5.x 初始化、回调路由、存档与验单链路。

## 类规格文档

- [MobileStore.md](./MobileStore.md) — `MobileStore` 对外 API、配置、订单状态机、支付与补单流程。
- [MobileInitService.md](./MobileInitService.md) — Unity IAP 初始化服务和初始化失败原因。
- [MobileUtils.md](./MobileUtils.md) — 票据解析、购买透传参数编解码和公开查单/验单网络接口。

## 商品拉取与不可用 SKU 口径

- 移动端官方内购商店连接由 `MobileServiceHub.RunBackgroundTask` 启动，不占用游戏主 Loading；连接成功前支付由 `IsStoreReady` 拦截，商品信息随后在后台 `FetchProducts`。
- 商品拉取状态、自动重试、部分成功、迟到失败和不可用 SKU 校正收口在 `Services/Init` 内部 `MobileProductFetchCoordinator`，`MobileInitService` 只保留初始化生命周期和回调委托。
- `MobileProductFetchCoordinator` 是 Init 内部协调器，不是独立 service；相关成员级 XML 注释、运行期日志和测试断言消息遵循全仓 OPS 中文口径，简单表达式体、短三元表达式和短属性 getter 在不牺牲可读性时保持一行，文件头继续沿用仓库英文模板标签。
- 商品整体拉取失败后按 `MobileStoreConfig.ProductFetchRetryDelaysMs` 自动重试；默认值为 `2s / 5s / 10s` 共 3 次。配置为空或包含非正数时回落默认值并打印中文警告日志；成功、部分成功或 Dispose 会取消悬空重试并重置重试序号。
- 任一轮收到 `OnProductsFetched`，或 `OnProductsFetchFailed` 的失败数量小于本轮请求数量时，即认为至少存在成功商品，停止后续商品拉取重试。
- `OnProductsFetched` 会清理旧失败 SKU，并按 `StoreController` 当前状态恢复仍缺失的 pending SKU。
- `OnProductsFetchFailed` 先物化为内部失败快照，再只把 `StoreController` 当前仍查不到的 SKU 写入 `m_UnavailableSkus`；成功态下迟到失败不会回退状态、不会重试、不会重复触发商品成功后置流程。
- 14 个商品成功、1 个 SKU 找不到时，只保留该缺失 SKU 的查询/购买拦截，不会污染其他已成功商品。

## 回调诊断口径

- `MobileExtendedService.RegisterProductCallbacks` 会分别记录 Controller 尚未挂载、已经注册和注册完成，便于确认商品级回调是否已经接入 Unity IAP。
- `MobileProductFetchCoordinator` 记录商品定义数量、首次成功、失败与重试；成功态下再次收到成功回调时记录 `AlreadySucceeded` 和商品数量，不重复触发已有购买拉取。
- `MobileRestoreService.OnExistingPurchasesFetched` 即使收到空订单集合，也会记录 ConfirmedOrder 与 PendingOrder 数量；因此可以区分“已有购买回调未到达”和“回调到达但没有历史订单”。
- “非当前用户待确认订单已保存”表示待验凭据已写到票据 UID 的存档。Google Play 消耗品还可看到发起提前确认及平台回执。已有 `AwaitingConfirm` 的记录保留给购买账号继续确认。玩家是否补单成功要在原账号登录后核对。
- `MobileStoreService` 继续只负责回调路由，不额外打印 `OnProductsFetched` 到达日志。

## 当前契约重点

- 切号和登录前收到的平台 `PendingOrder` 按票据 UID 分流。账号存档合并、缺失 UID 和平台确认的条件见[平台待确认订单的账号归属](./MobileStore.md#平台待确认订单的账号归属)。
- `QueryPendingOrder` 响应里的 `table_id` 是 `long`，客户端优先用它确定商品行，再结合 `parameter` 解码出的 `ReceiptParam` 合并到 `OrderRecordsByKey`；`parameter` 解码不到 `ReceiptParam` 时按空透传兼容旧协议。
- 购买编码保留 UID / `ReceiptParam` 原字母大小写，订单键及主动支付匹配仍对 `ReceiptParam` 转大写；iOS `AppAccountToken` 经 `Guid` 与平台格式化后不保证保留原大小写，不能据此建立区分大小写的两笔业务订单。
- 消耗品补单仍走 `PaySuccess`；订阅与非消耗品补单/恢复分别走 `SubscriptionRestored` / `NonConsumeRestored`。没有协调 Restore 正在执行时，也会按类型派发单条恢复通知；不要只订阅 `PaySuccess`。
- `MobileOrderRecord.TransactionId` 是平台订单 ID；Android 可在运行期写入 Google `OrderId`，但通过条件编译禁止持久化；iOS 会写入本地存档供重启后补单验单使用。
- 订阅商品在自身有效期内重复支付会本地返回 `IAPMobileErrorCode.SubscriptionIsReady`，不会再发起 Unity IAP 平台购买。
- Google 验单与本地支付成功打点去重使用 `GoogleToken`，不是 `TransactionId`。
- `nova_iap_local_pay_success.nova_order_id` 优先使用 Unity IAP receipt 解析出的平台 `OrderId`；缺失时回退当前运行期 `TransactionId`。
- `nova_iap_validate_success` 按当前 UID 持久化平台订单号键去重：Apple 使用 transaction id，Google 使用订单号；持久化和运行期兜底缓存最多保留 300 条，新键超限时淘汰最老记录，旧版 Google token 键在同一订单再次成功时迁移。
- `nova_iap_validate_success.nova_order_id` 优先使用服务端验单响应 `OrderId`；缺失时回退当前运行期 `TransactionId`。
- `nova_iap_local_pay_fail` 覆盖所有 `MobileStore.PayAsync` 返回失败 `IAPResult` 的场景；活跃支付的 `OnPurchaseFailed` 由返回边界统一上报，没有返回链路的迟到回调才直接兜底，`OnPurchaseConfirmed(FailedOrder)` 作为独立确认失败通知直接上报。`nova_reason` 统一写入 `IAPMobileErrorCode` 的 int 值，`PluginRouter` guard 失败会映射到 Mobile 错误码并在 `nova_reason_detail` 保留原始 `ErrorSource:ErrorCode`。
- `nova_iap_validate_fail` / `nova_iap_validate_fail_finish` 的 `nova_reason` 统一写入 `IAPMobileErrorCode` 的 int 值；补充描述写入 `nova_reason_detail`。
- Mobile 打点 `Debug` 字段来自父包注入的 `DevelopMode == Debug`，不再使用 `EnableAlwaysPaySucceed`；`EnableAlwaysPaySucceed` 只在 Editor 调试支付时生效。
- 商品拉取成功后只自动触发启动期平台 `FetchPurchases` 和延迟权益刷新；订阅倒计时到期会再次 `FetchPurchases` 刷新平台已有购买与票据缓存，再执行权益刷新；`RestoreTransactions` 仅由用户主动恢复购买入口调用，完整补单扫描仍由统一补单入口串行执行。
- Mobile 商店连接及其他后台任务统一经 `MobileServiceHub.RunBackgroundTask` 启动并接入移动端官方内购商店运行期取消令牌；`DisposeAsync` 会先取消后台任务，再释放各内部服务。入口委托固定为 `Func<CancellationToken, UniTask>`，返回 `UniTask<T>` 的动作需要用 lambda 或包装方法显式 `await` 后丢弃返回值。支付验单桥接被取消时返回 `StoreNotAvailable` 失败结果，不向业务层抛取消异常。
- `MobileValidationService` 已把验单队列单次执行保护拆到 `MobileValidationQueueCoordinator`，本地订单扫描规则拆到 `MobileValidationLocalOrderScanner`；对外补单、支付和 Restore API 不变。

## 最新实现快照

- 初始化失败原因只有一套：`MobileStoreInitFailureReason`，用于 `IAPInitResult.FailReason` 和 `nova_iap_init.nova_init_failure_reason`。
- 支付过程失败原因只有一套：`IAPMobileErrorCode`，其中 0-9 是业务返回粗粒度错误，1000-1010 是 Unity IAP 本地购买失败映射，2000+ 是验单打点细分原因；`PluginRouter` 层 guard 失败在 Mobile 本地支付失败打点中映射到该枚举域，原始来源保留在 `nova_reason_detail`。
- 本地未完成订单仓库以 `tableId + ReceiptParam` 订单键合并订单；不传 `ReceiptParam` 时保持旧 tableId-only 语义。`TransactionId` 可承载平台订单号，但 Android 不持久化，iOS 随本地存档保留。
- Google 使用 `GoogleToken` 作为验单凭据和本地支付成功打点去重 key；Apple 使用 `TransactionId`。
- `nova_iap_validate_success` 的平台订单键去重按当前 UID 持久化，最多保存 300 条；新增第 301 条时删除最老记录，防止存档和运行期缓存无限增长。
- Mobile 所有支付打点统一使用商店初始化时缓存的 `PlatformType` / `ChannelType` 名称写入 `nova_platform` / `nova_channel`，`nova_store_type` 固定为 `Mobile`；不再发送 `google` / `ios` / `mobile` 别名。

## 相关

- [接入与验收顺序](./MobileStore.md#接入与验收顺序)
- [父包文档索引](../../README.md#跨包文档定位)（`com.solotopia.nova.framework.sdk.iap` 包内 `Nova/Doc/INDEX.md`）
- [父包类规格](../../README.md#跨包文档定位)（`com.solotopia.nova.framework.sdk.iap` 包内 `Nova/Doc/IAPPlugin.md`）
- [父包架构](../../README.md#跨包文档定位)（`com.solotopia.nova.framework.sdk.iap` 包内 `Nova/Doc/IAP-Architecture.md`）
