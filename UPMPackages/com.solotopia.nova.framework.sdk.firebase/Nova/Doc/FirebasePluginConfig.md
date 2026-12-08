# FirebasePluginConfig

## 1. 简介

`FirebasePluginConfig` 是 Firebase 插件的运行时配置，实现 `ISDKPluginConfig`。

和 TGA / AppsFlyer 不同，Firebase SDK 自身的大部分初始化信息并不从 Nova 配置系统注入；当前配置对象承载框架侧需要的可选初始化行为、业务标识上报开关和 push task 批量发送策略。默认国家 topic 的国家码等待和超时已经收口到 AD 模块的 `IAdPlugin.GetCountryCodeAsync(...)`；AD 不保存国家码缓存。

## 2. 配置字段

| 字段 | 说明 |
|---|---|
| `AutoRequestNotificationPermission` | SDK 全部插件初始化完成且应用仍在前台后是否自动通过 Native Manager 请求 `Alert | Sound | Badge` 通知能力，默认 `true`；关闭后不自动请求，业务可自行在合适交互时机显式调用 Native 门面 |
| `EnableIdentifierReport` | 开启后通过 `FirebaseReport` 向业务服务器上报 Firebase Push Token / Analytics Instance ID |
| `EnablePushTasks` | 开启后通过 `FirebasePush` 批量创建或取消服务端推送任务。关闭时保留本地缓存 |
| `PushFlushIntervalSeconds` | push task 本地缓存后的批量发送间隔，默认 `100` 秒；小于等于 `0` 时写入后立即尝试发送 |
| `PushFlushBatchSize` | push task 本地缓存达到该数量时立即发送，默认 `5` 条；小于 `1` 时运行时按 `1` 处理 |
| `DisplayName` | ConfigWindow 中的显示名称，固定为 `Firebase` |

## 3. 使用位置

两个开关在新配置中默认开启。升级旧配置时分别读取原先的指令，旧指令缺失或留空的功能继续关闭。仍使用普通表时，已保存的自定义名称继续生效。迁移时把原路由写到 `NetworkCmdsBuiltin.xlsx` 中对应的内置行，再导出并加载。

- `SDKManager` 按 `ConfigType` 自动把本配置注入 `FirebasePlugin.OnInitializeAsync(...)`。
- `FirebasePlugin` 会缓存该配置，并在用户登录后调用 `FirebaseReportNetService.Async(...)`。
- `AutoRequestNotificationPermission` 默认为开启；会在 Firebase 依赖初始化成功后调度一次通知权限请求，实际请求等待 SDK 全部插件初始化完成并延迟到启动前景稳定后执行，不会阻塞 SDK 初始化任务；关闭后由业务自行决定是否以及何时请求。
- `FirebasePlugin` 会读取 `EnablePushTasks`、`PushFlushIntervalSeconds` 和 `PushFlushBatchSize` 控制 push task 缓存后的批量发送开关、时间阈值与数量阈值；应用从后台恢复前台也会主动请求发送缓存，但仍复用 Firebase 初始化和用户身份就绪门槛。
- 默认国家 topic 和登录上报的国家码通过 `IAdPlugin.GetCountryCodeAsync(...)` 获取；最终国家码为空或为 `IV` 时不会订阅国家 topic，也不会覆盖旧国家 topic 存档。

## 4. Push Task 协议注意事项

- 发送协议前必须满足 Firebase 初始化完成和 `SetUserId(...)` 已成功同步用户身份。
- 推送任务发送已关闭、协议失败或响应不成功时，本地缓存不会删除，会等待后续时间阈值、数量阈值、恢复前台或重新登录后的触发。
- `FirebasePushTask.Cancel == true` 时，协议层只发送 `task_key` 和 `cancel`，不会携带 `trigger_time` 或 `template_id`。

## 5. 关联

- 插件本体：[FirebasePlugin.md](./FirebasePlugin.md)
