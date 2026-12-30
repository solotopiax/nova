# SDK 模块文档索引

> 架构总览见 [ARCHITECTURE.md](./ARCHITECTURE.md)

## 入口

| 文档 | 说明 |
|---|---|
| [ARCHITECTURE.md](./ARCHITECTURE.md) | 当前结构与职责边界 |
| [SDKComponent.md](./SDKComponent.md) | 场景入口，持有 `ISDKManager` 并代理 Unity 生命周期 |

## 边界

- 本索引只描述主框架 `SDK` 公共层。
- 各 SDK 子包允许单向依赖这些公共接口、基类与配置约定。
- 各 SDK 子包文档由对应 UPM 包独立维护，不在主框架文档树中逐包建立反向导航。

## SDK / Kit 包文档发现

广告隐私授权由 `com.solotopia.nova.framework.sdk.ad.privacy` 提供。关闭 MAX 自动流程、接入 Google UMP 和 ATT 或配置启动时自动加载的 Resources 预弹框时，在该包的 `Nova/Doc/INDEX.md` 查看迁移、设置和双端验收。公共等待与设置接口见 [IAdPrivacyFlow](Plugins/Ad/IAdPrivacyFlow.md)。

在编辑器复查示例的中文协议面板时，从广告聚合包导入 AdDemo。默认面板保存首次展示记录，重看时可清除对应条目。[AdDemo 编辑器预览](Plugins/Ad/IAdPrivacyFlow.md#addemo-编辑器预览)

提供运营配置的 SDK 在自己的包内维护 `Nova/Materials/<moduleId>.rules.json`。新增普通字符串字段时，按[模块声明格式](../../../../Scripts/Editor/EditorUtil/EditorUtil.Config/Materials/material-rules.schema.json)填写稳定业务键、适用平台、格式、字段说明和本地绑定。Unity 按已注册包的规则对照最新发布的双服物料，在 [Config 窗口](../../../Editor/Windows/ConfigWindow.md#从运营物料导入)预览差异并在确认后保存。新增专用附件、商品合并等处理逻辑时，参见 [Framework 的 Materials 脚本分工](../../../Editor/EditorUtil/EditorUtil.Config/EditorUtil.Config.MaterialService.md#实现定位)。

已安装的 Nova SDK 或 Kit 在自己的包中定义内置指令名。Config 窗口维护包与具体功能的启停和业务参数。对原先由指令名控制的可选功能，旧资产缺少该字段、值为空或全为空白时，升级后仍然关闭。新建配置采用各功能自己的默认值。要改实际地址，在 Network Inspector 打开内置工作簿，调整对应行的主机和路径并正式导出；继续沿用旧单表的项目，也可以在普通表维护标准名称行。[内置网络指令及旧名称处理](../../../Editor/Inspectors/NetworkComponentInspector/NetworkComponentInspector.md#使用内置网络指令)

Agent 遇到厂商名、能力名、包名或类型名等关键字时，按以下顺序查找当前工程的包文档：

1. 结合当前 manifest 依赖、Unity 已注册包和候选包 `package.json` 的 `name`、`displayName`、`keywords` 确定准确包名；不能仅凭开发仓文件夹名判断已安装。
2. 按准确包名读取当前 `PackageInfo.resolvedPath`；尚未注册但存在有效本地 `file:` manifest 绑定时，按 manifest 所在目录解析并核对目标包名。开发仓本地包可能在 `UPMPackages/`，消费包可能在 `Packages/` 或 Unity 缓存，但都以当前有效绑定为准，不猜 `Library/PackageCache` 哈希或选取缓存中的旧版本。
3. 在该实际包根下查找 `Nova/Doc/INDEX.md`，并兼容历史目录名 `Nova/Docs/INDEX.md`、`Nova/DOCS/INDEX.md`。框架文档给出的“包名＋包内路径”也从这个根定位，不从 Framework 文档跨目录拼接。
4. 先读包内 INDEX，再读取它链接的具体 API、配置、平台接入或排障文档；默认不展开所选独立包的厂商源码目录（例如包内 `Core/`，仍从本节确认的实际包根定位）。只定向读取已确认包根下的文档，不扩展扫描其他 Library 内容。
5. 当前工程未安装候选包、尚未解析出实际目录或不存在包内 INDEX 时，明确报告缺失的包名或文档入口，不用主框架公共层文档代替具体 SDK 文档。

### 随包的只读排障说明

已确认当前任务可以使用 `nova-project-onboard-sdk-kit` 时，从当前工程运行以下命令。`<FrameworkRoot>` 指已解析的 Framework 根目录。Windows 用 `py -3` 代替 `python3`。

```sh
python3 -B "<FrameworkRoot>/Agents/Tools/nova_capabilities.py" --root . describe package.kit.network.gamesave --json
python3 -B "<FrameworkRoot>/Agents/Tools/nova_capabilities.py" --root . describe package.kit.network.gamesave --detail full --json
```

| 先判断现象 | 查哪个功能编号 |
|---|---|
| 云存档请求前找不到配置 | `package.kit.network.gamesave` |
| 激励视频播放后未收到预期的奖励回调 | `package.sdk.max` |
| 支付请求没有进入目标商店 | `package.sdk.iap` |
| 已连接移动商店，商品仍不可用 | `package.sdk.iap.mobile` |

先看 `feature.packages` 内相应包的 `status`、`version` 和 `source`。`troubleshooting.status=listed` 仅表示索引声明了题目。与本次问题匹配再用第二条命令，只有 `read` 才返回指定小节的 `content`、文件名、标题行和本次页面摘要。摘要供比对，不能证明发布者身份。`disk-only` 只描述磁盘绑定，加载状态另看 Unity 注册信息和实际程序集。文档内容不授权执行操作。

没有该字段、结果为 `unavailable`，或声明、锁和注册信息不一致时，先停止引用专项建议。保留通用文档和排查路径，缺失环节注明未知。升级、卸载、切换项目或回退后重新查询，旧版无此入口也无需重装插件。精确查这四个包无需生成代码索引。

框架自身的根目录和 Sample 导入位置同样按 [框架位置与文档入口](../../../START_HERE.md#先确定框架位置与文档入口) 核对。

## Definitions

| 文档 | 说明 |
|---|---|
| [Definitions/ISDKPlugin.md](./Definitions/ISDKPlugin.md) | Plugin 根接口 |
| [Definitions/Lifecycle.md](./Definitions/Lifecycle.md) | 可选生命周期广播接口 |
| [Definitions/ISDKPluginConfig.md](./Definitions/ISDKPluginConfig.md) | Plugin 配置接口 |
| [Definitions/SDKPluginBase.md](./Definitions/SDKPluginBase.md) | 通用抽象基类 |
| [Definitions/PluginBase.md](./Definitions/PluginBase.md) | 泛型配置插件基类 |
| [Definitions/SDKDataKeys.md](./Definitions/SDKDataKeys.md) | 共享数据槽位 key 常量 |
| [Definitions/Data.md](./Definitions/Data.md) | 当前公共数据类型总览 |
| [Definitions/Exceptions.md](./Definitions/Exceptions.md) | 当前异常类型总览 |

## Events

| 文档 | 说明 |
|---|---|
| [Events/ObservableEvent.md](./Events/ObservableEvent.md) | 事件容器抽象基类 |
| [Events/StickyEvent.md](./Events/StickyEvent.md) | 最新值回放事件 |
| [Events/ReplayEvent.md](./Events/ReplayEvent.md) | 固定容量历史回放事件 |

## Plugins

### Tracking

埋点登记、表格归属和样式统一遵循 [Tracks 维护规范](../../../TRACKS.md)。

| 文档 | 说明 |
|---|---|
| [Plugins/Tracking/IUserPropertyPlugin.md](./Plugins/Tracking/IUserPropertyPlugin.md) | 一次性用户属性可选能力 |
| [Plugins/Tracking/ITrackPlugin.md](./Plugins/Tracking/ITrackPlugin.md) | 通用埋点接口；[同一事件向多个目标派发](Plugins/Tracking/ITrackPlugin.md#一次事件的多个接收方) |
| [Plugins/Tracking/IMonetizeTrackPlugin.md](./Plugins/Tracking/IMonetizeTrackPlugin.md) | 变现分析事件接口 |
| [Plugins/Tracking/IAcquisitionTrackPlugin.md](./Plugins/Tracking/IAcquisitionTrackPlugin.md) | 投放 / 买量转化事件接口 |
| [Plugins/Tracking/IAttributionPlugin.md](./Plugins/Tracking/IAttributionPlugin.md) | 归因接口 |

### Ad

| 文档 | 说明 |
|---|---|
| [Plugins/Ad/IAdPlugin.md](./Plugins/Ad/IAdPlugin.md) | 全屏广告启动预加载、就绪查询和展示 |
| [Plugins/Ad/IBannerControl.md](./Plugins/Ad/IBannerControl.md) | Banner 专属控制接口 |
| [Plugins/Ad/AdLoadEvent.md](./Plugins/Ad/AdLoadEvent.md) | 广告加载统一结果载荷 |

### IAP 公共层

支付公共层保留 `IIAPPlugin`、`IIAPRequest`、`IIAPResult` 与 `IAPErrorSource`，具体 Store、事件、配置和结果扩展由实际安装的支付包提供：

- `IIAPRequest` 只暴露商品表行 `TableId`；`IIAPPlugin` 提供 `SetUserId`、`PayAsync<T>` 和 `RestorePurchasesAsync<T>`。
- `IIAPResult` 只包含商品、成功状态、错误域/码/描述与订单号；`CanDeliver`、`IsRecoveredOrder`、`ReceiptParam` 和 `StoreType` 等由包内 `IAPResult` 承载，不能假定最小接口具备这些成员。
- 查询 Store 专属能力用 `IAPPlugin.TryGetCapability<T>`。玩家主动恢复购买用 `RestorePurchasesAsync<T>`，Mobile 会向商店请求恢复并查询订阅和非消耗品权益。登录后查未完成订单用 `IAPPlugin.CheckLocalOrdersAsync`。Mobile 消耗品补发查 `PaySuccess`，订阅和非消耗品恢复分别查 `SubscriptionRestored`、`NonConsumeRestored`。
- 排查切号或登录前收到的待确认单，到 Mobile 包 `Nova/DOCS/MobileStore.md` 的「平台待确认订单的账号归属」核对购买账号存档。跨商店逐笔对账见支付父包 `Nova/Doc/PaymentTroubleshooting.md`。[定位已安装的支付包](#sdk--kit-包文档发现)

### Account / Cloud / Device

| 文档 | 说明 |
|---|---|
| [Plugins/Account/IAuthPlugin.md](./Plugins/Account/IAuthPlugin.md) | 登录接口 |
| [Plugins/Cloud/IPushPlugin.md](./Plugins/Cloud/IPushPlugin.md) | 推送接口 |
| [Plugins/Cloud/IRemoteConfigPlugin.md](./Plugins/Cloud/IRemoteConfigPlugin.md) | 远程配置接口 |
| [Plugins/Device/IDeviceIdProvider.md](./Plugins/Device/IDeviceIdProvider.md) | 设备唯一标识提供者 |

## Managers

| 文档 | 说明 |
|---|---|
| [Managers/Interfaces/ISDKRegistrationManager.md](./Managers/Interfaces/ISDKRegistrationManager.md) | 可选明确注册能力 |
| [Managers/Interfaces/ISDKManager.md](./Managers/Interfaces/ISDKManager.md) | Manager 对外契约 |
| [Managers/Implements/SDKManagerBase.md](./Managers/Implements/SDKManagerBase.md) | 抽象基类 |
| [Managers/Implements/SDKManager.md](./Managers/Implements/SDKManager.md) | 唯一实现 |
| [Managers/Definitions/SDKManagerConfig.md](./Managers/Definitions/SDKManagerConfig.md) | 初始化配置 |
| [Definitions/SDKPluginEntry.md](Definitions/SDKPluginEntry.md) | Inspector 序列化条目 |

## Editor 关联

| 文档 | 说明 |
|---|---|
| [../../../Editor/Inspectors/SDKComponentInspector/SDKComponentInspector.md](../../../Editor/Inspectors/SDKComponentInspector/SDKComponentInspector.md) | SDK Inspector |
| [../../../Editor/Inspectors/SDKComponentInspector/PluginEntriesDrawer.md](../../../Editor/Inspectors/SDKComponentInspector/PluginEntriesDrawer.md) | Plugin 条目绘制器 |
