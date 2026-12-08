# Mobile IAP 工具类

> 本文档覆盖 `MobileReceiptParser`（内部票据解析）、`MobileStoreParameterCodec`（内部购买透传参数编解码），以及公开的 `MobileIapNetService`（查单与验单网络封装）。业务购买与恢复仍使用父包 `IAPPlugin`，无需直接调用内部工具。

---

## §1 MobileReceiptParser

**类签名**：`internal static class MobileReceiptParser`
**命名空间**：`NovaFramework.SDK.IAP.Mobile.Runtime`
**文件**：`Utils/MobileReceiptParser.cs`

Unity IAP 5.x 票据（`order.Info.Receipt`）JSON 解析工具，带 productId 级别的缓存，避免对相同票据重复反序列化。

### 关联数据结构

同文件中定义的三个 `internal sealed class`：

| 类 | 说明 |
|---|---|
| `MobileReceiptInfo` | 顶层票据：Store 类型、TransactionID、Payload 原始字符串；提供 `OrderId` / `GoogleToken` 计算属性 |
| `MobileGooglePlayload` | Google Payload 反序列化结构：`Json`（inappPurchaseData）/ `Signature`（inappDataSignature）/ 解析后的 `PayloadJson` |
| `MobileGooglePayloadJson` | Google Payload 内 json 字段：`OrderId` / `PackageName` / `ProductId` / `PurchaseToken` |

### §2 文件表

| 文件 | 类型 | 说明 |
|---|---|---|
| `Utils/MobileReceiptParser.cs` | `internal static class` | 解析工具（带缓存） |
| `Utils/MobileReceiptParser.cs` | `internal sealed class MobileReceiptInfo` | 顶层票据 DTO |
| `Utils/MobileReceiptParser.cs` | `internal sealed class MobileGooglePlayload` | Google Payload 反序列化结构 |
| `Utils/MobileReceiptParser.cs` | `internal sealed class MobileGooglePayloadJson` | Google Payload 内 json 字段 |

### §4 关键字段表

#### MobileReceiptInfo

| 字段 / 属性 | 类型 | 序列化 key | 说明 |
|---|---|---|---|
| `Store` | `string` | `"Store"` | 商店类型标识（`"GooglePlay"` 或 `"AppleAppStore"`） |
| `TransactionID` | `string` | `"TransactionID"` | 平台交易 ID |
| `Payload` | `string` | `"Payload"` | 平台原始 Payload 字符串 |
| `ReceiptJson` | `string` | — | 缓存用原始 JSON 字符串，用于 Parse 时比对是否需要重新解析 |
| `GooglePayload` | `MobileGooglePlayload` | — | Google Payload 解析结果；Apple 时为 null |
| `OrderId` | `string`（只读属性） | — | Google = `PayloadJson.OrderId`；Apple = `TransactionID` |
| `GoogleToken` | `string`（只读属性） | — | Google = `PayloadJson.PurchaseToken`；Apple = `string.Empty` |

#### MobileReceiptParser 常量

| 常量 | 值 | 说明 |
|---|---|---|
| `GoogleStore` | `"GooglePlay"` | Google Play 商店标识 |
| `AppleStore` | `"AppleAppStore"` | Apple App Store 商店标识 |

### §5 内部编解码接口

```csharp
// 空票据或反序列化结果为 null 时返回 null；JSON 格式异常会传播
internal static MobileReceiptInfo Parse(string productId, string receiptJson)

// 清除所有缓存（由 MobileStore.DisposeAsync 调用）
internal static void ClearCache()
```

### §9 关键算法

**缓存命中逻辑**：

```
Parse(productId, receiptJson):
  1. s_Cache.TryGetValue(productId, out cached)
  2. cached != null && cached.ReceiptJson == receiptJson → 命中，直接返回
  3. 未命中 → ParseInternal(receiptJson)
               → JsonConvert.DeserializeObject<MobileReceiptInfo>(receiptJson)
               → Google: 解析 Payload → MobileGooglePlayload
                          解析 GooglePayload.Json → MobileGooglePayloadJson
               → s_Cache[productId] = info
```

**缓存粒度**：per-productId，同一商品的 Receipt 变化（如补单后重新拉取）会触发重新解析。

缓存是进程静态字典，每个 SKU 仅一份最新票据，不按 UID 或交易号分区；命中时返回同一个可变 DTO，不是深复制。非空票据配 null productId 会在字典操作时抛错；外层或 Google 嵌套 JSON 格式错误会传播，解析得到 null 不会主动删除旧缓存。Store 标识按精确 `GooglePlay` / `AppleAppStore` 比较，其他值仍可解析成 DTO，但计算出的订单号/token 为空。解析器不验证签名、包名、SKU、账号或支付状态，保存 Signature 字段不等于验签；缓存访问也没有多线程同步保证。

### §10 常见误区

**误区 1：MobileReceiptParser 是 MobileStore 级别缓存**

`s_Cache` 是 `static readonly` 字段，生命周期等同于进程。`MobileStore.DisposeAsync` 时会调用 `MobileReceiptParser.ClearCache()` 清除，确保新的 store 生命周期不会读到上轮缓存的旧数据。若忘记清除，多次初始化时可能读到过期票据。

**误区 2：Apple Receipt 有 GoogleToken**

Apple 票据中 `GoogleToken` 属性恒为 `string.Empty`（计算属性判断 `Store != GoogleStore`）。验单代码中若未按平台分支处理，会将空 token 发往服务端。

**误区 3：Google OrderId 会持久化到 MobileOrderRecord.TransactionId**

Android 运行期可以把 Google `OrderId` 写入 `MobileOrderRecord.TransactionId`，用于结果和打点回填；但该字段在 Android 下不会序列化进本地存档。Google 验单凭据和本地支付成功打点去重仍使用 `GoogleToken`。

---

## §1 MobileStoreParameterCodec

**类签名**：`internal static class MobileStoreParameterCodec`
**命名空间**：`NovaFramework.SDK.IAP.Mobile.Runtime`
**文件**：`Utils/MobileStoreParameterCodec.cs`

uid + tableId + receiptParam 三值与 GUID 字符串互转工具，用于购买时把三者编码为 UUID 写入平台账号字段（Android: `ObfuscatedAccountId` / `ObfuscatedProfileId`；iOS: `AppAccountToken`）。有效平台回调或服务端未完成订单响应可按该布局解析商品及透传参数，透传参数随未完成订单存档保留；缺失或旧布局数据仍依赖调用方兼容处理，不保证任意历史票据都能完整还原。

编码和解码本身保留槽位字母大小写；订单键、队列和当前支付匹配继续把 `ReceiptParam` 转大写。大小写保留不会改变原订单身份，只差大小写的透传参数仍会合并；iOS 平台 UUID 往返也不保证原字符串大小写。

### §2 文件表

| 文件 | 类型 | 说明 |
|---|---|---|
| `Utils/MobileStoreParameterCodec.cs` | `internal static class` | 编解码工具，无状态 |

### §3 GUID 布局（32 hex = 16 字节，8/8/16）

| 段 | hex 范围 | 字节 | 内容 | 编码方式 |
|---|---|---|---|---|
| uid | `[0,8)` | 4 | 用户 UID | **保留原大小写并左补 0**（ASCII 十六进制，业务约束 ≤8 字符） |
| tableId | `[8,16)` | 4 | 商品配置表行 ID | **数值左补 0**（业务约束 ≤8 位十进制） |
| receiptParam | `[16,32)` | 8 | 业务票据透传参数 | **保留原大小写并左补 0**（ASCII 十六进制，业务约束 ≤16 字符） |

> uid / receiptParam 允许包含字母，不再要求能解析为 long；编码保留原字符串大小写，tableId 仍按数值写入。三段组合后正好是标准 `8-4-4-4-12` GUID 字符串。

### §5 完整公开 API

```csharp
// 将 uid + tableId + receiptParam 编码为 GUID（8-4-4-4-12）
// uid / receiptParam 保留原大小写写入定长槽；tableId 按数值写入 8 hex
internal static string Encode(string uid, long tableId, string receiptParam)

// PendingOrder 一次读取三个槽，格式无效时返回默认元组
internal static (string Uid, long TableId, string ReceiptParam) DecodePurchaseContext(string guid)

// 解码 tableId（hex [8,16) 数值）；失败返回 0
internal static long DecodeTableId(string guid)

// 解码 receiptParam（hex [16,32) 字符串槽位）；无透传/失败返回 null
internal static string DecodeReceiptParam(string guid)

// 单独读取 UID 槽，供失败订单诊断使用
internal static string DecodeUid(string guid)
```

### §9 关键算法

**编码（Encode）**：

```
uidHex     = uid.PadLeft(8, '0') → 8 字符
tableHex   = Convert.ToString(tableId, 16).PadLeft(8, '0') → 8 hex
receiptHex = receiptParam.PadLeft(16, '0') → 16 字符
raw    = uidHex + tableHex + receiptHex（共 32 字符）
result = raw[0..8]-raw[8..12]-raw[12..16]-raw[16..20]-raw[20..32]
```

`PendingOrder` 使用 `DecodePurchaseContext`。它移除连字符，校验剩余 32 位均为十六进制字符，再按当前布局读取三个槽。透传没有布局版本字段。缺少 UID 时结束此次回调。账号比较区分大小写，存档使用平台实际回传的 UID 拼写。iOS 回传的 UID 若和游戏登录 UID 仅大小写不同，也会进入异号分支。详见[平台待确认订单的账号归属](./MobileStore.md#平台待确认订单的账号归属)。

**单槽解码**：`DecodeTableId` 取 `raw[8..16]` 按 hex 解析；`DecodeReceiptParam` / `DecodeUid` 取对应字符串槽位，去掉左侧补 0，全 0 返回 null。`ReceiptParam` 会参与 Mobile 未完成订单键，空值保持旧 tableId-only 语义，非空值由 MobileOrderKey 单独转大写后参与匹配，不依赖 codec 改写大小写。

**iOS `AppAccountToken`**：iOS 要求 UUID 格式的 `Guid`，`Encode` 结果恰好是标准 GUID 字符串，`PurchaseService.ApplyPurchaseContext` 中直接 `Guid.TryParse(uuid, out Guid)` 后写入。UUID 不携带字符大小写信息，平台回传时可能重新格式化，因此不能保证平台往返后保留原字符串大小写。

**校验**：范围/格式校验在 `MobilePurchaseService.TryValidatePassthroughParams`，由 `PayAsync` 入口调用——tableId 超 8 位、uid 超 8 位或 receiptParam 超 16 位、uid / receiptParam 含非十六进制字符、或非空值以 `0` 开头时，都直接拒绝支付（`IAPMobileErrorCode.InvalidPassthroughParam`），不会发起平台购买。后两项避免 iOS `AppAccountToken` 不是合法 GUID，或固定槽位解码去除补零后丢失原值。空值仍表示不透传。`ApplyPurchaseContext` 只做纯编码，不再重复校验；codec 自身同样只做纯编解码。

调用方的 tableId 编码上限是 `99,999,999`，与 SKU Excel 允许的 `4,294,967,295` 是不同边界；codec 直接调用不会重复执行该校验，过长字符串不会先截断到各槽宽，最终取前 32 字符会丢失或错移字段。三个单槽解码方法只移除连字符、检查总长度并取槽，tableId 槽按十六进制解析；uid/ReceiptParam 槽不独立验证十六进制或调用方身份，去前导 0 会丢失真实前导零。解码非空不是认证通过。失败回调可用当前 InPay 或 SKU 反查兜底，也不构成 UID/交易号归属校验。

### §10 常见误区

**误区 1：receiptParam / uid 需要能解析为数字**

二者是**十六进制字符串槽位**，不做 `long.TryParse`，因此支持 `A-F` 与数字混合；只有 tableId 是数值。为区分真实值和左侧补零，非空值不能以 `0` 开头。业务传参超字符上限、包含非十六进制字符或以 `0` 开头都会被拒绝支付。

**误区 2：uid 完整 64 位会进透传参数**

uid 槽只有 8 个字符；真实购买入口对超长 UID 直接返回透传参数错误，不会自动截取或转换完整 64 位 UID。客户端使用票据 UID 判断 `PendingOrder` 的账号归属。最终验单仍由服务端处理。

**误区 3：解码结果为 0 / null 但不判断**

`DecodeTableId` 返回 0 表示解码失败或无效，`PurchaseService.TryParseTableId` 检查 `> 0` 才继续；`DecodeReceiptParam` 返回 null 表示无透传。直接使用会导致路由或业务数据错误。

**误区 4：旧格式（uid16+tableId16）在途单**

历史布局为 uid(16)+tableId(16)。平台回传的 UUID 没有版本标识，当前解码器一律按 8/8/16 读取。处理 `PendingOrder` 时，客户端先检查解出的 UID，仅在有 UID 且解出的 tableId 小于等于 0 时才按商品 ID 反查。服务端待验清单是另一条入口，优先采用响应中的正 `table_id`。这两处商品查询都无法还原旧布局中的购买 UID。[待确认订单的账号归属](MobileStore.md#平台待确认订单的账号归属)

---

## MobileIapNetService

**类签名**：`public sealed class MobileIapNetService : MobileLogOwner`

**命名空间**：`NovaFramework.SDK.IAP.Mobile.Runtime`

**文件**：`Services/Net/MobileIapNetService.cs`

由 Mobile 的服务中心创建，封装服务端未完成订单查询及普通/订阅验单；不创建平台购买、不直接发货，也不自行初始化 Network。所有调用从 `Nova.Network.ResolveNetCmdRow(cmdName)` 解析已加载的命令，再经 `NetService.SendAsync` 使用公共协议头、Protobuf 和现有加密网络链路发送。

```csharp
public UniTask<NetResponse<PbNetGoogleQueryPendingOrderResp>> QueryGooglePendingOrderAsync(string cmdName)
public UniTask<NetResponse<PbNetAppleQueryPendingOrderResp>> QueryApplePendingOrderAsync(string cmdName)
public UniTask<NetResponse<PbNetMobileVerifyResp>> VerifyGoogleAsync(string cmdName, string productId, string token, float price, bool isSubscription)
public UniTask<NetResponse<PbNetMobileVerifyResp>> VerifyGoogleAsync(string cmdName, IReadOnlyList<PbNetGoogleVerifyIapOrderItem> items, bool isSubscription)
public UniTask<NetResponse<PbNetMobileVerifyResp>> VerifyAppleAsync(string cmdName, string orderId, float price, bool isSubscription)
public UniTask<NetResponse<PbNetMobileVerifyResp>> VerifyAppleAsync(string cmdName, IReadOnlyList<PbNetAppleVerifyIapOrderItem> items, bool isSubscription)
```

Google 验单项为 `product_id/token/float price`，Apple 为 `order_id/float price`，不发送完整 Receipt；`price` 由上层读取支付表配置，不能用平台本地化展示价格替换。`isSubscription` 选择独立的普通/订阅请求类型，Mobile 验单服务按平台和订阅状态从商店配置读取指令名。加载内置指令表后使用包内标准名称，仍沿用普通表的旧项目可以继续使用已保存的别名。协议源见 [pb_net_mobile_pay.proto](../Protos/pb_net_mobile_pay.proto)。

这些方法没有 `CancellationToken` 参数，也不在本层实现重试或验证平台签名。批次列表为 null/空时返回失败 `NetResponse`；空订单项、Protobuf 字符串 null、协议构造及解析异常仍可能抛出。`NetResponse.IsSuccess` 不能替代每笔订单 `Status` 的处理；服务端终态、重试与确认顺序由 ValidationService 管理。完整请求和响应会进入 IAP Debug 日志，分享前需脱敏；接口存在和静态检查不证明服务端可用或真实验单成功。

---

## §13 关联文档

- [MobileStore 类规格](./MobileStore.md)
- [内部服务架构总览](./MobileIAP-Architecture.md)
