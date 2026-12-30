# GoogleSignInPluginConfig

`GoogleSignInPluginConfig` 保存安卓谷歌登录运行时配置：谷歌网页客户端编号和登录行为开关。

## 在线获取物料

1. 在云端选中目标项目，打开 **在线获取物料**，找到 **Google 登录**，选择自动创建。已有网页客户端 ID 时先核对并复用，避免重复创建。
2. 物料发布后，在 Unity 的 **Nova → Open Config** 打开目标 ConfigMaster，点击 **从运营物料导入**。首次使用时，按窗口提示获取客户端令牌，填入 **项目读取令牌**，再点击 **获取最新物料**。
3. 核对测试服和正式服的 Google 登录开关及 Android **网页客户端 ID**。检查本次预览中的全部可写差异后，点击 **确认导入可写差异**。此操作会一并保存其他模块的可写差异。
4. 确认 `ClientId` 与云端的网页客户端 ID 一致，再导出当前配置。真机登录前，核对实际安装包的包名和签名证书 SHA-1。

## Public API

```csharp
public sealed class GoogleSignInPluginConfig : ISDKPluginConfig
{
    public string ClientId { get; }
    public bool RequestEmail { get; }
    public bool FilterByAuthorizedAccounts { get; }
    public bool AutoSelectEnabled { get; }
    public bool AutoRestoreOnInitialize { get; }
    public string DisplayName { get; }
}
```

## Config Fields

| Field | Notes |
|---|---|
| `ClientId` | 谷歌网页客户端编号，用于身份令牌请求。 |
| `RequestEmail` | 登录时请求邮箱。 |
| `FilterByAuthorizedAccounts` | 优先使用已授权账号。 |
| `AutoSelectEnabled` | 允许系统自动选择账号。 |
| `AutoRestoreOnInitialize` | 初始化时恢复上次登录。 |
| `DisplayName => "Google 登录"` | 配置界面显示名。 |

## Usage

```csharp
var config = new GoogleSignInPluginConfig(
    clientId: "xxx.apps.googleusercontent.com",
    requestEmail: true,
    filterByAuthorizedAccounts: true,
    autoSelectEnabled: true,
    autoRestoreOnInitialize: false);
```

`GoogleSignInPlugin` 通过 `ConfigType` 声明该配置。配置在 ConfigMaster 中启用后，由 SDKManager 在初始化阶段自动解析并注入；业务代码不需要调用独立的手工注入 API。初始化后修改配置，不会自动重建原生登录状态。

## Android Credential Manager Flow

安卓使用 `ClientId` 构建谷歌身份令牌请求。
`FilterByAuthorizedAccounts == true` 时先请求已授权账号；平台返回错误后，桥接层会去掉账号过滤并重试一次。
`AutoSelectEnabled` 传给 Credential Manager，用于控制自动选择资格。

## Data Handling Expectations

`ClientId` 是平台配置标识，不是客户端密钥。除非明确作为发版决策，不要在正式包复用测试项目标识。
不要随包或示例配置发布 OAuth 客户端密钥、私钥、签名证书、描述文件或环境专属服务文件。
发版前重新核对谷歌和安卓平台要求。

## Related

- [GoogleSignInPlugin.md](./GoogleSignInPlugin.md)
- [OpenSourceCompliance.md](./OpenSourceCompliance.md)
