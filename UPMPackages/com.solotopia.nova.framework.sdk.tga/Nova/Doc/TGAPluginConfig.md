# TGAPluginConfig

## 1. 简介

`TGAPluginConfig` 是 TGA 插件的运行时配置，实现 `ISDKPluginConfig`，由 `SDKManager` 自动注入到 `TGAPlugin.OnInitializeAsync(...)`。

## 2. 配置字段

| 字段 | 说明 |
|---|---|
| `AppID` | ThinkingAnalytics 后台分配的应用 ID |
| `Mode` | TGA SDK 上报模式，类型为包内 `TGAReportMode`，默认 `TGAReportMode.Normal` |
| `TimeZone` | TGA SDK 时区，类型为包内 `TGATimeZone`，默认 `TGATimeZone.Local` |
| `LogEnable` | 是否输出调试日志 |
| `EnableService` | 是否初始化数数采集服务，默认开启 |
| `EnableIdentifierReport` | 登录后是否向游戏服上报数数标识，默认开启 |
| `IsTestUser` | 是否按测试用户打点 |
| `AssignDeviceIdToDistinctId` | 是否在 TGA 初始化后将 DeviceId 设置为 DistinctId，默认关闭 |
| `DisplayName` | ConfigWindow 显示名，固定为 `TGA 数据分析` |

### 对应的内置网络指令

本包使用两条固定指令。采集服务使用 `TGAServerUrl`，通过 `TGAServer` 取得埋点服务地址。登录后的标识上报使用 `TGAReport`，默认向 `GameServer` 的 `/v1/user/report-tga` 发送 HTTP POST。包维护者在指令清单中更新通用默认值，项目组在自己的 `NetworkCmdsBuiltin.xlsx` 中调整路由。升级时，旧指令缺失或留空的功能保持关闭。仍使用普通表时，已保存的自定义名称继续生效。迁移时请把原路由设置转到对应的内置行。[TGA 默认指令清单](../NetworkCmds.json)

以当前版本为例，项目只额外安装 TGA 时，Unity 会自动安装登录 Kit。刷新后的内置表共有 5 行，包括 TGA 的上述两行、登录 Kit 的 `GameAccountLogin` 和 `GameAccountDelete`，以及 Framework 的 `AppCustomConfig`。[TGA 包依赖](../../package.json)

## 3. 枚举配置

`Mode` 使用不依赖厂商程序集的 `TGAReportMode`：

- `TGAReportMode.Normal`：正式上报模式，默认值。
- `TGAReportMode.Debug`：调试模式。
- `TGAReportMode.DebugOnly`：仅调试模式。

`TimeZone` 使用不依赖厂商程序集的 `TGATimeZone`：

- 默认值为 `TGATimeZone.Local`。
- 其他可选值为 `UTC`、`Asia_Shanghai`、`Asia_Tokyo`、`America_Los_Angeles`、`America_New_York` 和 `Other`。
- 两组包内枚举的整数值与当前 ThinkingAnalytics SDK 枚举保持一致，原有序列化整数无需迁移；仅在原生插件初始化时转换为厂商枚举。

## 4. 初始化影响

- `AppID` 为空：跳过 TGA 初始化
- 采集服务已关闭或 `TGAServerUrl` 无法解析有效地址时，跳过 TGA 初始化。
- `Mode` / `TimeZone` 会在原生插件初始化时转换后写入 `TDConfig.mode` / `TDConfig.timeZone`
- 关闭 `EnableIdentifierReport` 后停止向游戏服发送登录标识。数数采集服务可继续运行。
- `AssignDeviceIdToDistinctId` 开启后，会在 `TDAnalytics.Init(...)` 后、发布 `TGADistinctId` 前调用 `TDAnalytics.SetDistinctId(TDAnalytics.GetDeviceId())`

## 5. 关联

- 插件本体：[TGAPlugin.md](./TGAPlugin.md)
