# NetService

## 1. 简介

`NetService` 是网络请求静态编排器，封装固定的 Protobuf + AES-128-CBC 请求全流程（URL 解析 → 序列化 → 使用 `Nova.Config.AppConfigs.AppAesKey/AppAesIV` 加密 → HTTP POST → 使用同一配置解密 → BaseResponse 解析 → 业务 Proto 解析），并持有全局 UID、OpenID。

发送前按当前国家码选择域名行，冻结该行的完整地址列表、请求字节和请求头。底层使用 UnityWebRequest 与系统 DNS。默认依次尝试主域名和各个备用域名，开启最近成功优先时只在当前行内调整顺序。业务 Service 无需自行切换。

**所在文件：** [Scripts/Runtime/Modules/Network/Kit/NetService.cs](../../../../Scripts/Runtime/Modules/Network/Kit/NetService.cs)
**命名空间：** `NovaFramework.Runtime`

> 此类的 C# 可见性是 public，但 SendAsync、身份写入、清理与互斥 API 面向 Sibling Kit 包并带 `[EditorBrowsable(Never)]`，业务不能直接绕过门面。项目新增标准 Proto 请求通过 [Nova.Network.SendProtoAsync](NetworkComponent.md#项目标准-proto-请求) 复用本链；登录、绑定和存档仍使用已有 Kit 专属入口。

---

## 2. 公开 API

### 业务侧可读属性

| 签名 | 说明 |
|---|---|
| `public static string UID { get; }` | 当前 UID；与 OpenID 共用同一身份锁，进程重启归空 |
| `public static string OpenID { get; }` | 当前 OpenID；与 UID 共用同一身份锁，进程重启归空 |

### Sibling Kit 包内部 API（`[EditorBrowsable(Never)]`，业务侧勿直接调用）

| 签名 | 说明 |
|---|---|
| `[EditorBrowsable(Never)] public static void SetUID(string uid)` | 写回当前 UID；`null` 时写空串；Kit 处理权威业务结果或清理登录态时使用 |
| `[EditorBrowsable(Never)] public static void SetOpenID(string openid)` | 写回当前 OpenID；`null` 时写空串；Kit 处理权威业务结果或清理登录态时使用 |
| `[EditorBrowsable(Never)] public static void SetIdentity(string uid, string openid)` | 原子写入 UID/OpenID 身份对；Nova 内部调用方统一使用此方法 |
| `[EditorBrowsable(Never)] public static void GetIdentity(out string uid, out string openid)` | 原子读取同一份 UID/OpenID 身份快照 |
| `[EditorBrowsable(Never)] public static void ClearIdentity()` | 原子清空 UID/OpenID |
| `[EditorBrowsable(Never)] public static IDisposable TryBeginIdentityOperation()` | 非排队获取全局身份操作租约；已有 Login/Delete/Bind/Resolve 时返回 `null` |
| `[EditorBrowsable(Never)] public static UniTask<NetResponse<TResp>> SendAsync<TReq, TResp>(INetworkCmdRow cmdRow, TReq request, MessageParser<TResp> parser)` | 完整请求链路；由各业务 Service（如 `Login`）调用；`TReq : IMessage<TReq>`，`TResp : IMessage<TResp>` |
| `[EditorBrowsable(Never)] public static UniTask<NetResponse<TResp>> SendAsync<TReq, TResp>(INetworkCmdRow cmdRow, TReq request, MessageParser<TResp> parser, CancellationToken cancellationToken)` | 支持取消的同一请求链；取消会终止整条主备链 |

---

## 3. 使用示例

> 以下示例演示 Sibling Kit 包（如 `Login`）如何调用 `SendAsync`；业务侧不应直接使用此 API。

```csharp
// Login.cs (kit.network.login)
var resp = await NetService.SendAsync(
    cmdRow,
    body,              // 已填充 Head 的 PbNetLoginReq
    PbNetLoginResp.Parser
);
// SendAsync 只解析并返回响应；Login/Bind 再按业务结果同步 UID/OpenID。
```

---

## 4. 内部约束

- **结果日志边界**：`NetService` 不输出请求或响应的通用 JSON 包装；成功结果由具体业务层按业务语义输出。HTTP、解密、协议解析及服务端业务错误继续使用明确的 Warning/Error 表达，不再额外打印 `source/stage/name/httpStatusCode/rawDataLength` 等包装字段。
- **固定加解密链路**：每个业务请求均从 `Nova.Config.AppConfigs.AppAesKey/AppAesIV` 取 AES Key/IV，发送前加密、收到响应后解密。
- **无需手动注入**：`UID`、`OpenID` 有默认值；AES Key/IV 由运行时的 `Nova.Config.AppConfigs.AppAesKey/AppAesIV` 自动读取。
- **仅进程内身份**：`UID` 与 `OpenID` 都不写 PlayerPrefs、FileFragment 或 SQLite；进程重启后均为空，必须重新登录恢复。
- **身份对不可撕裂**：UID/OpenID 使用同一把锁成对读写；旧 `SetUID/SetOpenID` 仅保留兼容入口，Nova 内部不得继续分步更新。
- **身份变更互斥**：Login、Delete、Bind、Resolve 共用一个非排队租约；竞争调用立即返回 `IDENTITY_OPERATION_IN_PROGRESS(-6)`，QueryConflict 不修改身份，因此不占租约。
- **业务结果为身份真相源**：响应 Header 仅作请求身份回显，`NetService.SendAsync` 不用它覆盖缓存；Login 使用登录响应 UID，Bind/Resolve 使用各自成功结果同步身份。
- **AES Key/IV 校验**：`SendAsync` 先确认 `Nova.Config.LoadAsync()` 已完成，并与设计态共用 `AppConfigValidation`，检查 `AppAesKey / AppAesIV` 不是空白/公开占位且 UTF-8 各 16 字节；不满足时给出配置 Warning，返回 `NetErrorCode.AES_ENCRYPT_FAILED` 且不发出 HTTP 请求。配置路径为 `Nova/Open Config → 通用配置 → 应用配置 → App Aes Key / App Aes IV`。这是服务请求前置，本地 Config 导出/加载不要求后台物料就绪。
- **配置分域**：Network 只使用 `AppConfigs.AppAesKey / AppAesIV` 作为应用协议凭据，绝不回退到隐私配置的默认 AES Key/IV。
- **`AppID` 解析**：`Nova.Config.AppConfigs.AppID` 必须可解析为 `int32`，缺配、公开占位、非数字或溢出时记录 Warning 并返回客户端 `NetErrorCode.APP_CONFIG_INVALID`（-7），不发送请求。旧版将解析失败回退为 0 的行为已移除；合法 int32 范围和成功请求格式保持。
- **`HttpResponse` 池化**：`SendAsync` 内部使用 `ReferencePool.Put(httpResponse)` 在 `finally` 块归还，调用方无需手动释放。
- **通信层终止条件**：服务器返回任意正式 HTTP 响应（包括 4xx/5xx）后立即结束候选链，业务成功和业务失败都不再触发主备切换；只有未获得正式 HTTP 响应的传输失败才继续尝试。
- **失败返回与异常的边界**：拿到响应但 `IsSuccess=false` 或正文为 `null` 时返回 `NETWORK_ERROR`；解密失败返回 `AES_DECRYPT_FAILED`；BaseResponse 或成功业务体解析失败返回 `PROTO_PARSE_FAILED`。服务端已有业务错误码时，附带业务体解析失败只丢弃 `data`，仍透传原错误码和描述。底层 POST 自身抛异常不在这里转换为上述错误码，而是经过 `finally` 后继续传播；调用尚未取得响应时没有可归还对象，已经取得的响应始终由此处唯一归池。协议解析失败也不会重放已结束的 HTTP 候选链。
- 三参数 SendAsync 转交 `CancellationToken.None`；四参数重载先检查预取消。它始终 POST，不根据 `INetworkCmdRow.Way` 分派，不自动给请求补 Head；Nova.Network 缺失、序列化或 POST 本身异常可直接传播，不能将所有失败等同返回 Fail。
- 三参数和四参数重载均使用普通业务单次请求超时。框架内部五参数重载额外接收 `float requestTimeout`，用于启动 GM 拉取覆盖每次物理请求的时限；该值原样传入业务 POST 主备链，主地址、备用地址和重试分别计时，不增加整轮总计时器，也不新增公开重载。
- 身份锁只保证 SetIdentity/GetIdentity 的成对快照；分开读 UID 与 OpenID 可能跨越一次写入。SetUID/SetOpenID 仍是独立兼容写，未做服务端校验或持久化。ClearIdentity 不归还身份操作租约，也不取消请求；租约必须由取得者在 using/finally 中 Dispose，遗失会使后续竞争持续失败。
- UTF-8 16 字节不是 16 个字符，也不限定 ASCII；本地长度合法不能证明服务器使用相同凭据。

---

### 业务响应中的可选国家码

`SendAsync` 在 HTTP 成功、解密成功、外层业务码为成功且响应 Proto 解析完成后，归还响应对象之前，从本次业务回包的 `X-Country-Code` 更新 [NetworkComponent.CountryCode](NetworkComponent.md#读取本次运行的国家码)。应用配置中的 `value` 由上层稍后解析，空配置或损坏的 JSON 不影响已收到的有效国家码。有效业务国家码优先于启动时的 Cloudflare Trace 结果，无需增加 Proto 字段。

取消、管理器切换、旧会话回包和业务失败均不更新国家码。空响应仍走原网络错误路径。成功回包缺少有效国家头时，业务照常成功，保留已有国家码，不重发请求。普通 HTTP 和第三方请求不经过此入口。主备域名可分别核对[响应头配置与验收](NetworkComponent.md#cloudflare-侧配置与验收)。

## 5. 关联

- 同包：[NetBuilder.md](./NetBuilder.md) — 序列化、加密、Header JSON 构建
- 同包：[NetResponse.md](./NetResponse.md) — 返回值结构
- 同包：[NetErrorCode.md](./NetErrorCode.md) — 错误码定义
- 同包：[NetworkComponent.md](./NetworkComponent.md) — `Kit<T>()` 入口
