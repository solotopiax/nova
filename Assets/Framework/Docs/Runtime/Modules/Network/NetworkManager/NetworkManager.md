# NetworkManager

类签名： internal sealed partial class NetworkManager : NetworkManagerBase  
命名空间： NovaFramework.Runtime  
对外入口： NetworkComponent / Nova.Network

Network 路由管理器加载 HostKey 与 NetCmd 两套 Luban 表，构建运行时缓存，并提供 URL 解析、网络状态和服务器时间能力。

启用内置网络指令后，普通指令表和内置指令表各自登记数据资源。管理器沿 `NetCmdUnits` 逐个加载，通过生成的 `NetworkTables` 取得 `TbNetworkCmds`、`TbNetworkCmdsBuiltin` 并建立现有路由索引。按指令名查询可以跨这两张表；直接取强类型表时，需选择该指令所属的表类型。[指令表设置](../Definitions/NetworkSettings.md)

## 文件组成

| 文件 | 作用 |
|---|---|
| [NetworkManager.cs](../../../../../Scripts/Runtime/Modules/Network/Managers/NetworkManager/Implements/NetworkManager.cs) | 初始化、同步/异步加载、URL 与网络工具 API |
| [NetworkManager.Visitors.cs](../../../../../Scripts/Runtime/Modules/Network/Managers/NetworkManager/Implements/NetworkManager.Visitors.cs) | 缓存字段与 CmdCacheEntry |
| [NetworkManager.Methods.cs](../../../../../Scripts/Runtime/Modules/Network/Managers/NetworkManager/Implements/NetworkManager.Methods.cs) | 从 LubanDataCache 构建 HostKey / NetCmd 缓存 |
| [NetworkManagerBase.cs](../../../../../Scripts/Runtime/Modules/Network/Managers/NetworkManager/Implements/NetworkManagerBase.cs) | 抽象基类，Priority = 10 |

## 路由数据

| 缓存 | 作用 |
|---|---|
| m_HostKeyCache | 通用及各国路由键到有序基础地址数组的映射 |
| m_CmdCache | 表类型名 + 指令行名到 HostKey、Path 的映射 |
| m_CmdRowIndex | 指令行 Name 到 INetworkCmdRow 的索引 |

HostKey 的 Value 是主域名，FallbackValue 是首个备用域名。加载时按顺序收集同一张表中该行的其余备用。运行时只接收 HTTP(S) 绝对基础地址，首尾不能有空格，末尾不能带 /；仅保留与首个有效地址协议相同的后续地址。这个检查保留原值，不规范化 URI，也未禁止 userinfo、query、fragment 或路径。NetCmd.Path 应为空或以 / 开头，此约束由配置/导出链维护，运行时缓存不重新校验，解析仍直接拼接字符串。

用逻辑名调用 `ResolveHostKeyRow(hostKeyName)` 时，先查当前国家，再查通用行。它返回原始行，区域行的 Name 含内部后缀，FallbackValue 仅含第一个备用。空名称、内部键或未命中时返回 null。查询忽略大小写，并按已加载表遍历顺序取最后一条同键记录，不加载表或改写路由缓存。`GetNetCmd<T>()` / `GetNetCmd(tbName)` 直接读取生成表，可见内部行。

## URL 解析

~~~text
ResolveNetCmdUrls(cmdRow)
  ├─ 主地址 + Path
  └─ 按表内顺序依次拼接各备用地址 + Path
~~~

每次解析用当前 `CountryCode` 优先选择同名专用行。国家未知或没有专用行时选择通用行。命中专用行后，即使地址全部无效或请求全部失败，也不会改走其他行。国家变化只影响新请求，已创建的请求保留本次地址列表。表格填写示例见[区域专用域名和多个备用地址](../../../../Editor/Inspectors/NetworkComponentInspector/NetworkComponentInspector.md#设置区域专用域名和多个备用地址)。

运行时忽略无效或重复的地址，主域名无效时从首个有效备用开始。`GetNetCmdUrl` 和 `ResolveNetCmdUrl` 只返回首项。启用最近成功优先时，发送计划只会把当前地址列表中的成功地址提前。

NetService 使用 ResolveNetCmdUrls 的完整顺序发送业务请求。每次请求仍由 HTTP 管理器用系统 DNS 解析，服务器给出任意正式 HTTP 响应后不再切换备用域名。

## 加载流程

1. 对所有有效 HostKeyUnitSetting 与 NetCmdUnitSetting 加载 Luban 数据资源。
2. 先在局部 LubanDataCache 中汇总读取结果。
3. 构造 HostKey 表、NetCmd 表与三份运行时索引。
4. 构造成功后标记 Network Ready。

同步逐项读取，异步并行读取；资源加载代理取得 TextAsset 后立即 Release 句柄，再供数据接收器处理。Manager 层没有并发合流、取消 token 或加载代际校验；构建域名表时先清空域名地址缓存再逐表填充，指令缓存和生成表字典仍逐项写入，失败不回滚。HostKey 错误不一定阻止整体 Ready。ConfigManager 不存在时失败，Namespace 为空时则跳过构表仍可能返回成功；成功标志不能替代预期表和路由存在性检查。

HostKey、复合指令键与单 Name 索引用 OrdinalIgnoreCase；表对象字典用默认大小写比较，并以类型短名为键。不同 namespace 同短名或跨表同 Name 可能覆盖。候选 URL 也忽略大小写去重，连 Path 大小写一起比较；它不执行 URI 路径规范化。空 HostKey 或保留的内部键不会产生请求地址。

## 使用示例

~~~csharp
if (!await Nova.Network.LoadAsync())
{
    return;
}

string url = Nova.Network.GetNetCmdUrl("TbUserCmd", "Login");
INetworkCmdRow row = Nova.Network.ResolveNetCmdRow("Login");
~~~

## 国家码的生命周期

- **启动**。运行时 `Initialize` 取得 HTTP 管理器后即启动后台查询。`LoadAsync` 加载路由表，不负责启动查询，也不保证国家码已就绪。内置 HTTP 使用独立的单次 GET，不走业务主备重试链。重试按真实时间等待，每轮结束先归还池化响应。请求次数及超时见 [NetworkComponent.CountryCode](../NetworkComponent.md#查询与更新顺序)。
- **写入**。Trace 的 `loc` 只补空值。[成功业务回包](../NetService.md#业务响应中的可选国家码)的 `X-Country-Code` 优先，头名忽略大小写。两种来源均去除首尾空白、转成大写、将 `UK` 归一为 `GB`，再按 ISO 3166-1 两位国家和地区代码校验。无效值不覆盖已有结果。
- **取消**。收到有效业务国家码时取消查询及重试等待。重新初始化或释放时还会清空国家码并使旧会话失效。仅支持普通 GET 的自定义 HTTP 管理器可能继续执行已发送的请求，迟到结果会被丢弃。
- **兼容性**。原有 `INetworkManager` 实现无需增加成员。自定义 Network 管理器未提供国家码能力时，组件返回空字符串。

## 注意事项

- GetNetCmdUrl 的复合键是 表类型名 + "." + 指令行名，不是单独的行名。
- `GetNetCmdUrl` 的既有形参 `dtName` 指 `INetworkCmdRow.Name`，不是生成的数据类型名；参数名保留以兼容命名实参。
- ResolveNetCmdRow 按行名建立单键索引；跨表同名时后写入项覆盖先写入项。
- QueryPublicIPAddressAsync 使用 HTTP 管理器；业务代码通常通过 Nova.Network 使用公开能力，不直接依赖此 internal 实现。

`WaitUntilReadyAsync` 只在未 Ready 时附加调用方取消；已经 Ready 时立即完成。Shutdown 取消原共享 TCS、清缓存，但 Initialize 不重建该信号，也不取消在飞加载/时间请求；迟到加载仍可重新 MarkReady。旧等待者收到取消后，新调用者看到 Ready 的行为可能不同，不能据此复用同一实例跨生命周期。

ServerTime 是委托返回的 UTC0 毫秒快照，Update 不推进时钟；无取消或请求版本保护，旧请求可能后写覆盖。Manager 允许 null 清除 fetcher，组件门面却拒绝 null。CheckNetworkActive 只检查 Unity 接口可达性，不证明 DNS、互联网或后端可用；本地 IP 取首个 Up 的 Wi-Fi/Ethernet IPv4，枚举异常可传播。公网查询使用 `http://api.ipify.org`，复制正文后在 finally 归还响应，失败通常为空串；它无取消参数，也不校验正文是否真为 IP。UrlEncode 编码字符串片段，不是完整 URL 校验；组件会拒绝 null，Manager 则将 null/空串转为空串。

## 关联文档

- [INetworkManager.md](INetworkManager.md)
- [NetworkComponent.md](../NetworkComponent.md)
- [NetworkManagerConfig.md](Definitions/NetworkManagerConfig.md)
