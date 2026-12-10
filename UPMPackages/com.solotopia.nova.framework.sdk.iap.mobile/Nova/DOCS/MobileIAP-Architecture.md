# Mobile IAP 内部架构文档

> 包名：`com.solotopia.nova.framework.sdk.iap.mobile`
> 最后更新：2026-08-17
> 适用版本：Unity IAP 5.x（`UnityEngine.Purchasing`）

## 1. 整体架构

`MobileStore` 是 Google Play 与 iOS App Store 官方内购商店，通过 `[IAPStore]` 被父包 `IAPPlugin` 反射发现。商店自身只保留对外接口和生命周期入口，具体职责拆到 `MobileServiceHub` 管理的服务中。

```
IAPPlugin（父包）
  └── MobileStore : IAPStoreBase,
                    IIAPMobileQueryCapable,
                    IIAPMobileSubscriptionCapable,
                    IIAPStorePauseListener,
                    IIAPStoreFocusListener
        └── MobileServiceHub
              ├── MobileIapNetService
              ├── MobileExtendedService
              ├── MobileStoreService
              ├── MobileInitService
              ├── MobileProductService
              ├── MobileSubscriptionService
              ├── MobileValidationService
              ├── MobileRestoreService
              └── MobilePurchaseService
```

辅助结构：

- `MobileStorePersistData`：统一存档容器。
- `MobileOrderRecord` / `MobileOrderStatus`：本地订单状态机。
- `MobileOrderKey`：`tableId + ReceiptParam` 未完成订单键工具。
- `MobileRestoreCoordinator`：Restore 双路计数器。
- `MobileRuntimeContext`：初始化连接态与失败态。
- `MobileProductFetchCoordinator`：`Services/Init` 内部商品拉取状态机，不是独立 service。
- `MobileProductFetchFailureSnapshot` / `MobileProductFetchState`：商品拉取失败回调快照与状态枚举，随 Init 内部状态机使用。
- `MobileValidationQueueCoordinator`：`Services/Validation` 内部验单队列协调器，负责订单键入队去重和队列单次执行保护。
- `MobileValidationLocalOrderScanner`：`Services/Validation` 内部本地订单扫描器，负责把存档订单按状态筛选为待验单订单键。
- `MobileReceiptParser`：Unity IAP Receipt 解析缓存。
- `MobileStoreParameterCodec`：UID + tableId + receiptParam 编码为平台透传 UUID。

上述 Init 内部辅助结构不拆到 `Services/ProductFetch` 目录；源码成员级 XML 注释、运行期日志与测试断言消息遵循全仓 OPS 中文口径，简单表达式体、短三元表达式和短属性 getter 在不牺牲可读性时保持一行，C# 文件头继续沿用仓库英文模板标签。

## 2. MobileServiceHub

`MobileServiceHub` 构造时写入共享依赖：

| 属性 | 说明 |
|---|---|
| `Context` | 父包注入的 `IIAPStoreContext` |
| `Config` | `MobileStoreConfig` |
| `Table` | 父包构建的 `IIAPProductTable` |
| `Store` | 所属 `MobileStore` |
| `RuntimeTaskToken` | 移动端官方内购商店运行期后台任务取消令牌，Dispose 时统一取消 |
| `RunBackgroundTask` | 统一启动不等待完成的后台任务，并捕获取消与异常日志；入口委托固定为 `Func<CancellationToken, UniTask>` |

服务引用由 `MobileStore.InitializeAsync` 按序创建并写入，运行期通过 Hub 访问兄弟服务，避免构造期循环依赖。

## 3. 服务职责

| 服务 | 访问性 | 核心职责 |
|---|---|---|
| `MobileIapNetService` | `public sealed` | 查询服务端未完成订单、发送 Google / Apple 普通与订阅批量验单 |
| `MobileExtendedService` | `internal sealed partial` | `StoreController` 平台调用与事件注册的统一入口；Init 的 RuntimeContext 另保留控制器状态引用 |
| `MobileStoreService` | `internal sealed partial` | Unity IAP `On*` 回调统一入口，只做路由 |
| `MobileInitService` | `internal sealed partial` | Unity IAP 初始化、连接状态、初始化结果上报、商品拉取协调器委托入口 |
| `MobileProductService` | `internal sealed partial` | Receipt 缓存、Product 查询、平台商品信息查询、权益状态辅助 |
| `MobileSubscriptionService` | `internal sealed partial` | 订阅到期时间持久化、订阅倒计时、到期后触发 FetchPurchases 与权益刷新 |
| `MobileValidationService` | `internal sealed partial` | 本地订单状态机、服务端查单、批量验单、发货结果派发；验单队列与本地订单扫描规则委托给内部协调类 |
| `MobileRestoreService` | `internal sealed partial` | Restore 流程、权益检查聚合、Restore 结果事件 |
| `MobilePurchaseService` | `internal sealed partial` | 发起平台购买、订阅有效期拦截、订阅升降级、处理 Pending / Confirmed / Failed 回调 |

## 4. Unity IAP 5.x 初始化

```
MobileStore.InitializeAsync
  ├── base.InitializeAsync(table, config, ctx, ct)
  ├── 创建 MobileServiceHub 和各服务
  ├── m_PersistData = CreateEmptyPersistData()
  ├── RunBackgroundTask(runtimeCt => MobileInitService.InitializeAsync(table, runtimeCt))
  └── 返回，游戏主 Loading 继续
        └── 后台初始化
              ├── UnityIAPServices.StoreController()
              ├── ExtendedService.SetController(controller)
              ├── ExtendedService.RegisterStoreCallbacks()
              ├── 构建 ProductDefinition 列表
              ├── await ExtendedService.Connect().AttachExternalCancellation(runtimeCt)
              └── 等待 OnStoreConnected / FailInitialization
```

连接成功后：

1. `MobileStoreService.OnStoreConnected`
2. `ExtendedService.RegisterProductCallbacks`
3. `MobileInitService.OnStoreConnected`
4. `MarkReady`、`IAPInitResult.Success`、`m_InitTcs.TrySetResult(true)`
5. `FetchProducts` 后台拉取商品
6. `OnProductsFetched` 后清理旧失败 SKU，并按 Controller 状态恢复仍缺失的 pending SKU，再由 RestoreService 标记拉取状态并调用 `FetchPurchases`；启动期不调用平台 `RestoreTransactions`
7. `OnPurchasesFetched` 将 `ConfirmedOrder` 票据按商品缓存，将 `PendingOrder` 交给购买服务核对购买 UID，再按登录状态补跑延后的权益刷新或完整补单。

商店连接和商品拉取都不再占用游戏主 Loading。`MobileStore.InitializeAsync` 创建服务后立即把 `MobileInitService.InitializeAsync` 交给 `MobileServiceHub.RunBackgroundTask`；连接成功前 `IsStoreReady` 保持 false，支付由 `PayGuardAsync` 拦截。连接等待通过 `AttachExternalCancellation(runtimeCt)` 接入 Store 生命周期，Dispose 时可退出等待。商品拉取成功或失败不改变已经完成的商店连接结果；`MobileInitService` 只保留初始化生命周期，商品拉取状态、重试、部分成功、迟到失败和不可用 SKU 校正收口在 `Services/Init` 内部 `MobileProductFetchCoordinator`。商品整体拉取失败后会按 `MobileStoreConfig.ProductFetchRetryDelaysMs` 自动重试，默认 2s / 5s / 10s 共 3 次；配置为空或包含非正数时回落默认值并打印中文警告日志。重试发起前会清理上一轮失败 SKU 缓存；任一轮收到 `OnProductsFetched`，或失败数量小于本轮请求数量时，即认为至少有商品信息已可用并停止后续重试。完整成功回调会清理旧失败 SKU，并按 StoreController 状态恢复仍缺失的 pending SKU；失败回调先物化为内部 snapshot，再只把 StoreController 当前仍缺失的 SKU 标记为不可用。因此 14 个商品成功、1 个 SKU 找不到时，只会保留该缺失 SKU 的拦截，不会污染已成功商品。登录补单早于商店连接时，服务端查单和具备凭据的本地订单仍立即执行，平台权益刷新登记为延后请求。商品成功后先异步拉取平台已有购买；拉取完成前权益刷新继续保持延后，成功回调先缓存已确认订单的票据，并按购买 UID 处理待确认订单，再补跑权益刷新，避免 `FullyEntitled` 生成缺少 Google token 或 Apple order id 的占位记录。`Entitlement.Order.Info.Receipt` 也会在权益汇总前作为就地兜底写入票据缓存。启动期不会调用 `RestoreTransactions`，该入口仅由用户主动恢复购买调用。`FetchPurchases` 失败回调优先消费已登记的权益刷新；没有延后请求时，已登录账号从统一入口重跑服务端、本地和权益检查。订阅倒计时到期同样经 RestoreService 发起 `FetchPurchases`，票据缓存完成后再执行权益刷新。

商品拉取与补单的边界如下：

- `MobileProductFetchCoordinator.CancelRetry` 可以在成功、部分成功、成功态迟到失败、初始化失败和 Dispose 路径被多次调用；它是幂等清理，不会清空业务订单或触发补单。
- `FetchPurchases` 在商品链路首次进入成功态时自动触发；拉取期间权益刷新只登记延后请求，不生成无票据恢复记录。成功回调先合并平台票据，再补跑延后权益或触发完整补单；失败回调优先补跑延后权益，没有延后请求时再执行完整补单兜底。订阅倒计时也复用该顺序。Unity IAP 只保留最后一次 `FetchPurchases` 的回调，Google 平台回到前台时其内部 `OnFocusChanged` 重拉会覆盖本模块回调；因此 `MobileStore` 实现 `IIAPStorePauseListener` / `IIAPStoreFocusListener`，Android 下拉取期间回到前台时由 `MobileRestoreService.OnAppForegroundChanged` 延迟 3 秒重新发起一次（代码标记 `[UnityIAP-FocusRefetch-Workaround]`，官方修复后删除）。`RestoreTransactions` 不在启动期或订阅倒计时触发，只保留给用户主动恢复购买。
- `m_UnavailableSkus` 是 `HashSet<string>`，重复写同一缺失 SKU 不会无限增长；写入前仍会检查 `StoreController.GetProductById`，避免已成功商品被失败列表污染。
- 查询、购买和 Restore 权益刷新都会尊重不可用 SKU 拦截；真实缺失 SKU 会被阻断，已进入 Controller 的商品继续可买可查。
- 商店连接、后台补单扫描、权益刷新、订阅倒计时和支付验单桥接都经 Hub 后台任务入口启动；Dispose 会先取消这些任务，再释放服务，避免释放后回调继续访问旧 Hub。支付验单桥接被取消时返回 `StoreNotAvailable` 失败结果，不向业务层抛取消异常。
- Hub 后台任务入口只接受 `Func<CancellationToken, UniTask>`。`RefreshEntitlementsAsync` 这类返回 `UniTask<IReadOnlyList<IAPResult>>` 的方法作为后台补跑动作接入时，必须使用 lambda 或无返回包装方法显式 `await` 并丢弃结果，不能直接以方法组传入 `RunBackgroundTask`。

## 5. 初始化失败原因

`MobileStoreInitFailureReason` 是移动端官方内购商店自定义初始化失败码，并通过 `IAPInitResult.FailReason` 以 int 透传。

| 值 | 名称 | 含义 |
|---|---|---|
| 0 | `None` | 未失败 |
| 1 | `PurchasingUnavailable` | 平台内购服务不可用的通用兜底 |
| 2 | `StoreControllerUnavailable` | Unity IAP `StoreController` 创建失败 |
| 3 | `StoreConnectException` | `StoreController.Connect` 抛出异常 |
| 4 | `StoreDisconnected` | 初始化期间商店连接断开 |
| 5 | `InitializationCanceled` | 初始化流程被取消 |

## 6. 回调路由

```
StoreController 事件
  └── MobileStoreService
        ├── OnStoreConnected         → ExtendedService.RegisterProductCallbacks + InitService.OnStoreConnected
        ├── OnStoreDisconnected      → InitService.OnStoreDisconnected
        ├── OnProductsFetched        → InitService.OnProductsFetched
        ├── OnProductsFetchFailed    → InitService.OnProductsFetchFailed
        ├── OnPurchasesFetched       → RestoreService.OnExistingPurchasesFetched
        ├── OnPurchasesFetchFailed   → RestoreService.OnExistingPurchasesFetchFailed
        ├── OnPurchasePending        → PurchaseService.OnPurchasePending
        ├── OnPurchaseDeferred       → PurchaseService.OnPurchaseDeferred
        ├── OnPurchaseConfirmed      → PurchaseService.OnPurchaseConfirmed
        ├── OnPurchaseFailed         → PurchaseService.OnPurchaseFailed
        └── OnCheckEntitlement       → RestoreService.OnCheckEntitlement
```

`MobileStoreService` 不做业务判断，业务处理集中在目标服务中。

回调链诊断由实际持有状态的服务输出：`MobileExtendedService` 记录商品级回调注册被跳过或完成，`MobileProductFetchCoordinator` 记录商品首次成功、失败、重试以及成功态重复回调，`MobileRestoreService` 在 `OnPurchasesFetched` 后汇总 ConfirmedOrder 与 PendingOrder 数量。`MobileStoreService` 保持纯路由职责，不为 `OnProductsFetched` 追加独立日志。看到“商品级回调注册完成”但没有商品成功或失败日志，说明回调尚未进入商品拉取协调器；看到商品成功但没有已有购买汇总或失败日志，说明 `FetchPurchases` 回调尚未收口。

## 7. StoreController 收口

`MobileExtendedService` 是 `StoreController` 平台调用与事件注册的统一入口。初始化阶段 `MobileRuntimeContext.Controller` 也保留同一个控制器引用；其他服务通过 ExtendedService 操作平台，不绕过它直接调用 Controller。

| 操作 | 方法 |
|---|---|
| 注入 / 清空 Controller | `SetController` / `DetachController` |
| 注册事件 | `RegisterStoreCallbacks` / `RegisterProductCallbacks` |
| 连接商店 | `Connect` |
| 发起购买 | `PurchaseProduct` |
| 查询商品 | `GetProductById` / `GetProducts` |
| 确认订单 | `ConfirmPurchase` |
| 权益检查 | `CheckEntitlement` |
| 用户主动恢复购买 | `RestoreTransactions` |
| 商品拉取 | `FetchProducts` |
| 平台已有购买拉取 | `FetchPurchases`；用于启动期和订阅倒计时刷新平台已有购买与票据缓存，不触发 Apple ID 验证框 |
| Android / iOS 透传账号 | `SetObfuscatedAccountId`、`SetObfuscatedProfileId`、`SetAppAccountToken` |

## 8. 持久化模型

`MobileStorePersistData` 通过基类 `LoadPersistData<T>` / `SavePersistData<T>` 以 `classify=iap_mobile`、`item=data_{uid}` 持久化。

| 字段 | 说明 |
|---|---|
| `OrderRecordsByKey` | 待处理订单记录，key = `tableId + ReceiptParam`；Android 不持久化 `TransactionId`，iOS 持久化 `TransactionId` 供补单验单使用 |
| `OrderRecords` | 旧版 tableId 字典迁移字段，仅用于读取旧存档后迁移到 `OrderRecordsByKey` |
| `SubscriptionExpireMs` | 订阅到期 Unix 毫秒，key = tableId |
| `NonConsumeOwnership` | 非消耗品持有标记，key = tableId |
| `ValidateSuccessOrderKeys` | 当前账号已上报验单成功的平台订单号键；Apple 使用 transaction id，Google 使用订单号；最多 300 条，新增超限时淘汰最老记录；旧版 Google token 键在同一订单再次成功时迁移 |
| `HasQueriedPendingFromServer` | 当前 UID 是否曾成功向服务端同步过未完成订单；仅作兼容和诊断标记，不阻止后续 QueryPendingOrder |

UID 切换由 `MobileStore.SetUserId` 触发，重新加载整包存档。

补单扫描在登录后执行。平台 `PendingOrder` 的票据 UID 与当前账号一致时沿用现有流程。尚未登录或账号不同时，购买服务先将凭据合并到购买账号 `data_{uid}` 的同键记录。Google Play 消耗品写入待验记录成功后可发起平台确认。购买服务按 Google 购买令牌隔离确认回执和重复 Pending，确认结果保留待验记录，验单由购买账号的补单扫描发起。已有 `AwaitingConfirm` 的记录保留给购买账号继续确认。缺少可解析 UID 时，订单留在平台待确认。详见[平台待确认订单的账号归属](./MobileStore.md#平台待确认订单的账号归属)。

原账号登录后，业务调用 `CheckLocalOrdersAsync` 查询服务端未完成订单，优先用响应的 `table_id`（long）确定商品行，结合 `parameter` 解出的 `ReceiptParam` 合并到本地 `OrderRecordsByKey`，随后扫描本地待验订单。`parameter` 缺失或无法解出 `ReceiptParam` 时按空透传兼容旧协议。完整补单流程使用单次执行保护；扫描中再次触发只标记当前轮结束后补跑一轮，避免服务端查单、存档合并、验单队列和权益刷新并发交错。

Google 订单必须具备 purchase token 才会发送验单协议；本地 `Purchasing` 占位记录缺少 token 时保留等待下次平台回调或服务端 QueryPendingOrder 补齐。`OrderRecordsByKey` 是未完成订单仓库，不是订单历史；正常支付在验单和平台确认完成后会删除记录。Restore / 权益刷新准备订单时会用最新 receipt 回填已有记录缺失的 token / orderId，避免 CheckEntitlement 早于 FetchPurchases 到达时把空凭据固化到本地记录。iOS Apple 验单协议必须具备 `order_id`（本地 `TransactionId`），缺失时不能发送空订单验单请求，客户端会删除本地待验订单记录并落盘，避免后续启动重复发送无效协议。验单请求中的 `price` 固定来自支付表 `IAPProductEntry.Price`，不使用 Unity IAP 平台本地化价格，避免 Storefront / 账号地区导致客户端验单金额漂移。`TransactionId` 承载平台订单 ID：Android 运行期可写入 Google `OrderId` 供结果和打点回填，但不写入本地存档；iOS 写入 Apple transaction id 并随本地存档保留。它不作为本地存档合并、验单响应匹配或 PaySuccess 去重判断。每次登录后的补单扫描结束后，还会触发一次 `CheckEntitlement` 权益刷新，刷新订阅和非消耗品权益，确保订阅状态不是只依赖倒计时触发；该刷新不重复触发平台 `RestoreTransactions`。连接尚未完成时，这次权益刷新会登记为延后请求，商品成功回调后自动补跑。订阅倒计时到期会先 `FetchPurchases` 刷新平台已有购买与票据缓存，再执行权益刷新，也不会调用 `RestoreTransactions`。Unity IAP 的 `FullyEntitled` 只说明平台侧仍返回持有记录；订阅权益回调会从 `Entitlement.Order.Info.PurchasedProductInfo[*]` 中筛选与当前 `Entitlement.Product` 匹配的条目，读取匹配项 `subscriptionInfo.GetExpireDate()` 的最晚到期时间。当当前商品到期时间明确已过期时，本次状态按 `NotEntitled` 缓存并跳过 Restore 验单；读取不到当前商品匹配的到期时间时仍交由服务端确认。如果商品信息尚未拉取成功，权益刷新同样会延后，避免把“平台商品未进入 StoreController”误判为“没有待查询项”。

订阅商品发起购买前会先检查当前 tableId 是否仍在有效期内；命中时本地直接返回 `IAPMobileErrorCode.SubscriptionIsReady`，不写入 `Purchasing` 订单，也不再调用 Unity IAP 平台购买。只有当前商品未订阅时，才继续判断同订阅组内其他有效订阅并进入 Android 升降级或非 Android 已订阅失败分支。

## 9. 验单状态

服务端 `PbNetMobileVerifyOrderStatus` 当前含义：

| 值 | 名称 | 客户端处理 |
|---|---|---|
| 1 | `PendingVerify` | 服务端仍将订单标记为待验，客户端保留记录等待重试 |
| 2 | `Verified` | 校验完毕；删除订单，按可发货成功处理 |
| 3 | `Reissued` | 奖励已通过其他渠道补发；删除订单，成功但 `CanDeliver=false` |
| 4 | `Delivered` | 服务端已处理过订单；删除订单，成功且 `CanDeliver=true`，客户端仍按本地幂等规则补发奖 |
| 5 | `Invalid` | 无效订单；删除订单并派发失败 |

上表 `Verified` / `Reissued` / `Delivered` 的「删除订单」经 `FinalizeVerifiedOrderRecord` 收尾：验单成功后先更新本地权益；若该订单仍持有平台 `PendingOrder`，先把本地记录置为 `AwaitingConfirm`（本地状态 4）并落盘，再发起 `ConfirmPurchase`，待平台 ack（`OnPurchaseConfirmed → ConfirmedOrder`）到达后由 `TryCompleteAwaitingConfirm` 删除记录；ack 失败（`FailedOrder`）则保留 `AwaitingConfirm` 记录，等待下次 `FetchPurchases` 重新拉取到 `PendingOrder`，经 `TryReconfirmAwaitingOrder` 直接重试确认、跳过重复验单。无待确认平台订单（token 补单 / 历史单）时验单成功后直接删除。启动本地扫描跳过 `AwaitingConfirm`，不重发服务端验单。正常路径随后派发业务结果，不等待平台 ack；客户端不执行项目实际发货，状态写入、平台确认与业务履约也不构成事务。

`PaySuccess` 是可交给业务履约的成功通知，不证明奖励已实际到账。`CanDeliver=true` 且当前运行期尚未派发过同一订单键时，消耗品主动购买和补单均可触发；非消耗品只在主动购买时触发；订阅还要求当前主动支付等待点存在。订阅和非消耗品补单/恢复分别使用 `SubscriptionRestored` / `NonConsumeRestored`，没有协调 Restore 正在执行时也会就地派发单条恢复通知。订阅只收集 `Verified` / `Delivered`，`Reissued` 仅更新本地终态和完成计数；非消耗品恢复可包含 `CanDeliver=false` 的 `Reissued`，业务仍须检查发货资格。如果服务端 QueryPendingOrder 先完成，随后 Unity IAP 又回调同一笔 PendingOrder，客户端按 `tableId + ReceiptParam` 合并本地订单并继续走验单终态处理，避免把平台交易号作为业务判断依据。当前服务端验单响应主要按 tableId 匹配；当同一批次存在重复 tableId 时，客户端会拆成单笔验单，避免同 SKU 多 ReceiptParam 订单响应错配。

透传编码保留 UID 和 `ReceiptParam` 原字母大小写；存档键、队列及主动支付匹配仍统一使用 `ReceiptParam.ToUpperInvariant()`，不含 UID，也不比较平台交易号。iOS 使用 `Guid` 写入 `AppAccountToken`，平台往返可能重新格式化大小写。该编码调整没有改变订单身份：只差字母大小写的透传参数仍视为同一业务键。格式限制与旧布局边界见 [MobileUtils.md](./MobileUtils.md)。

## 10. 埋点边界

移动端官方内购商店在 `MobileStore.Track.cs` 中直接构造订单号、验单状态和失败原因等渠道字段，并复用父包的通用属性构造与发送能力。当前覆盖初始化、用户发起购买、平台本地支付成功/失败、服务端验单失败/最终失败/成功，以及当前主动支付订单的首次验单失败。`nova_iap_local_pay_success` 的运行期打点去重按平台订单 key 执行：Apple 使用 `TransactionId`，Google 使用 `GoogleToken`；`nova_order_id` 优先使用 Unity IAP receipt 解析出的平台 `OrderId`，缺失时回退当前运行期 `TransactionId`。支付过程失败打点的 `nova_reason` 统一写入 `IAPMobileErrorCode` 的 int 值：本地支付失败使用 0-9 与 1000-1010 号段，验单失败使用 2000+ 细分号段，`nova_reason_detail` 记录网络错误、协议错误、订单状态或凭据缺失等可读描述。活跃支付的 `OnPurchaseFailed` 只完成失败结果，由 `MobileStore.PayAsync` 返回边界统一上报一次 `nova_iap_local_pay_fail`；没有返回链路的迟到回调才直接兜底上报，`OnPurchaseConfirmed(FailedOrder)` 作为独立确认失败通知仍直接上报。`nova_iap_validate_success` 覆盖 `Verified`、`Delivered`、`Reissued` 三类服务端终态，并按当前 UID 持久化平台订单号键去重：Apple 使用 transaction id，Google 使用该事件的 `nova_order_id`；持久化列表和运行期兜底缓存最多各保留 300 条，新增超限时淘汰最老记录。其 `nova_order_id` 优先使用服务端验单响应 `OrderId`，缺失时回退当前运行期 `TransactionId`；旧版 Google token 键在同一订单再次成功时迁移。

所有 Mobile IAP 打点的渠道字段 `nova_channel`（TGA 侧对应 `solar_channel`）按编译平台区分：Android 上报 `google`，iOS 上报 `ios`，其他平台或非移动环境兜底 `mobile`。

移动端官方内购没有第三方订单创建和第三方收银台关闭流程，因此不触发 `nova_iap_create_order_success`、`nova_iap_create_order_fail`、`nova_iap_third_pay_close_order`。业务发奖不由移动端官方内购商店执行，因此当前也不触发 `nova_iap_deliver_fail`。

## 11. IAP 4.x 过时概念

`IStoreController`、`IExtensionProvider`、`UnityPurchasing.Initialize(listener, builder)`、`IDetailedStoreListener`、`ProcessPurchase` 等 IAP 4.x 概念均不是当前实现事实。当前以 Unity IAP 5.x `StoreController` 事件模型为准。

## 12. 相关文档

- [MobileStore.md](./MobileStore.md)
- [MobileInitService.md](./MobileInitService.md)
- [MobileUtils.md](./MobileUtils.md)
- 父包架构：[IAP-Architecture.md](../../README.md#跨包文档定位)（`com.solotopia.nova.framework.sdk.iap` 包内 `Nova/Doc/IAP-Architecture.md`）

## 13. 队列、验单与恢复的失败语义

`MobileValidationQueueCoordinator` 只提供当前运行期订单键去重和单处理器标志，不是线程锁。已有处理器时再次 Process 立即返回，不等待同一任务完成；每批先把当前队列全部 drain 为处理中键，再 await 批委托，finally 释放处理中集合。异常或取消不会把已 drain 的键重新入队，后续需由订单扫描重新收集；Clear 不取消、等待既有委托。扫描器把具备凭据的 Purchasing 改为 PendingValidate，把候选标成补单，并删除 null/LocalPayFailed；这些内存变化本身不保存，由外层 Save 后入队，失败不回滚。

Mobile 验单把普通商品组和订阅组串行发送；存在重复非零 tableId 时拆成单笔，响应按 tableId 首个匹配项选择，单项响应兜底可接受唯一项而不再次核对其 tableId。当前协议不使用 transaction id 做响应关联。主动订单按 `attempt=0..RetryValidateMaxNum` 尝试，纯补单组只尝试一次；此循环没有重试 Delay，负重试配置没有在该层夹紧。取消只在每轮前检查，`MobileIapNetService` 的查单和验单接口没有 ct，不能据上层取消断定已发 HTTP 已中止。

协议源 [Nova/Protos/pb_net_mobile_pay.proto](../Protos/pb_net_mobile_pay.proto) 的 protobuf `package` 是 `NovaFramework.IAP.Mobile.Runtime`，`csharp_namespace` 才是 `NovaFramework.SDK.IAP.Mobile.Runtime`，两者都不能用来推定实际加载的程序集。Google 验单项发送 `product_id/token/float price`，Apple 发送 `order_id/float price`，均不发送完整 receipt；订阅各有独立请求类型与命令，复用对应平台订单项。响应 `expire_time` / `purchase_type` 是 optional 字段，缺失与显式 0 的 presence 不能仅按数值混同。当前网络包装器读取调用时的标准 Header 与命令路由；Protobuf 字符串不接受 null，批次空列表返回失败而空元素可抛错，包装器不提供统一 SKU/token 格式、去重或服务端真实性校验。

凭据策略分平台：Android 缺 token 保留，iOS 缺空白检查后的 order id 可删除并保存；恢复时只回填缺失凭据。服务端查单先捕获当前存档并可能合并结果，队列与后续保存又会读取当前 Store，当前实现没有账号 generation 校验。已存在的 AwaitingConfirm 记录通常由 ack 路径处理，但服务端 pending 合并可重新设为 PendingValidate，不能把本地状态字段当作不可逆锁。业务成功派发按运行期业务键去重，字段标记先于事件，不提供跨进程发货幂等。

验单成功先更新订阅/非消耗品权益和本地订单终态，再按场景发事件并完成结果；有 PendingOrder 时先保存 AwaitingConfirm，再取出运行期 PendingOrder 引用发 ConfirmPurchase。Confirm 抛错时该引用已移除，需重新 FetchPurchases 才能重确认；无 PendingOrder 的历史/token 补单直接删单。保存、事件、确认与 TCS 完成不共享事务，抛错可能保留部分内存/磁盘进展，不能只看某一回调是否到达推断整条链已完成。

Restore 计数器按订阅/非消耗品两路完成数量收口，不内建订单级去重或 generation。FinishRestore 先摘完成源并清本轮状态，再派两路恢复事件、最后完成结果；监听异常可打断最后一步。`FullyEntitled`、客户端到期缓存和已恢复通知分别是平台状态、存档状态与通知，只有验单结果和 `CanDeliver` 决定本次能否发货。

订阅服务整个实例只有一个 `m_CountdownCts`：任意 tableId 启动新倒计时都会替换上一次，写入非正到期值只保存 0，不主动取消已经存在的计时。延迟由 UTC 到期差额加 30 秒计算，已过期按 1 秒等待；实际 `UniTask.Delay(TimeSpan, cancellationToken)` 使用默认缩放时间，30 秒只是客户端缓冲，不保证固定墙钟期限或服务端已更新。它与 Android 前台重拉的 `3000ms Realtime` 延迟属于不同时间域。
