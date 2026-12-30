---
id: MOC-SDK
title: SDK 第三方接入图谱
summary: SDK 插件容器、配置注入与生命周期边界速查
category: module
status: active
date: 2026-06-05
aliases:
  - MOC-SDK
  - SDK图谱
  - 第三方接入图谱
tags: [moc, nova, sdk, plugin, runtime]
keywords: [SDKComponent, SDKManager, ISDKManager, ISDKPlugin, SDKPluginBase, SDKPluginEntry, InitializeTask, Get, GetAll]
related:
  - "[[ADR-001-component-manager-three-layer|ADR-001]]"
  - "[[ADR-002-manager-priority-system|ADR-002]]"
  - "[[ADR-008-managerbase-internal-abstract|ADR-008]]"
  - "[[ADR-012-third-party-info-isolation|ADR-012]]"
  - "[[ADR-022-sdk-plugin-architecture|ADR-022]]"
  - "[[ADR-088-sdk-dependency-and-login-delivery|ADR-088]]"
  - "[[ADR-095-ad-privacy-flow-ownership|ADR-095]]"
  - "[[ADR-072-iap-mobile-passthrough-param-layout|ADR-072]]"
  - "[[PAT-33-sdk-plugin-sop|PAT-33]]"
  - "[[RES-007-acquisition-and-analytics-platforms|RES-007]]"
  - "[[RES-008-store-billing-and-release|RES-008]]"
  - "[[RES-010-taiji-v2-server-revenue-reporting|RES-010]]"
  - "[[PAT-171-payment-fulfillment-reconciliation|PAT-171]]"
  - "[[ADR-077-mobile-iap-order-key-tableid-receiptparam|ADR-077]]"
  - "[[PAT-148-ad-revenue-track-callback-boundary|PAT-148]]"
---

# MOC-SDK：SDK 第三方接入图谱

## 一句话

SDK 模块是“插件容器 + 生命周期编排层”：业务通过 `Nova.SDK` 使用抽象插件，不直接把第三方 SDK 类型扩散到框架外。

## 何时查这页

- 要接入或下线某个第三方 SDK
- 要判断配置注入、初始化和查询入口应该放在哪里
- 要确认插件边界，而不是去找某一家厂商的具体实现细节

## 当前结构

```text
Nova.SDK
  -> SDKComponent
  -> ISDKManager
  -> SDKManagerBase
  -> SDKManager

插件侧：
ISDKPlugin
  -> SDKPluginBase
  -> 各业务接口（IAuthPlugin / IAdPlugin / IPushPlugin / ITrackPlugin ...）
```

## 当前使用面

- `await Nova.SDK.InitializeTask`
- `Nova.SDK.Get<TPlugin>()`
- `Nova.SDK.TryGet<TPlugin>(out plugin)`
- `Nova.SDK.GetAll<TInterface>()`
- `Nova.SDK.GetPluginInitializationState<TPlugin>()`
- `Nova.SDK.WaitForPluginAsync<TPlugin>(ct)`
- `Nova.SDK.Login(userId)`

## 配置注入的真实边界

当前代码不是“业务侧手工注入配置”的模型，而是：

1. `SDKComponent` 在 `Start()` 把 `SDKPluginEntry` 列表交给 `SDKManager.Initialize`
2. `SDKManager.InitializeAsync()` 按启用配置发现插件，再按显式能力依赖调度；无依赖插件并发初始化
3. `SDKManager` 根据 `SDKPluginBase.RequiredConfigType`
4. 通过 `IConfigManager.GetSDKPluginConfig(type)` 自动拉取对应配置
5. 把配置传给插件 `InitializeAsync`

这意味着：

- SDK 配置来源在 `Config`
- SDK 模块负责装配与调度
- 业务层不应再维护一套独立的手工配置注入协议

## 插件侧应该长什么样

- 纯 C# 类，不挂 `MonoBehaviour`
- 继承 `SDKPluginBase`
- 通过 `ISDKInitializationDependencies` 声明初始化依赖；`Priority` 只维持稳定遍历与释放顺序
- 需要配置时声明 `RequiredConfigType`
- 初始化成功后由基类管理 `IsAvailable`

## 与其他模块的关系

- `Config`：提供插件配置
- `Event`：`Login` 会向事件系统发送 `SDKEventData.UserLogin`
- `Procedure / 业务入口`：`InitializeTask` 表示所有启用插件得到终态，必需插件另查 `Ready`；`Get` / `TryGet` / `GetAll` 只提供已就绪且可用的插件

## 常见误区

- 继续按旧认知保留一套业务侧手工配置注入协议
- 在业务代码里直接 `using` 第三方 SDK 命名空间
- 把插件写成 `MonoBehaviour` 或挂到场景对象上
- 在目标插件进入 Ready 前直接调用 `Get<T>()`。业务可等该插件，或等整体初始化后检查其状态。
- 让子包之间互相耦合，而不是只依赖核心 SDK 抽象

## 先往哪看

- 改 SDK 架构边界：[[ADR-022-sdk-plugin-architecture]]
- 改第三方信息隔离：[[ADR-012-third-party-info-isolation]]
- 接入 SOP：[[PAT-33-sdk-plugin-sop]]

## 归因、数据验收与支付

- 首启归因、数数实时数据、GA4 转化与受众 → [[RES-007-acquisition-and-analytics-platforms|三个平台的记录口径]]。一次曝光如何派发给各接收方，见[通用埋点接口的派发示例](../../../Docs/Runtime/Modules/SDK/Plugins/Tracking/ITrackPlugin.md#一次事件的多个接收方)。
- 玩家扣款未到账、重复发奖或错单 → [[PAT-171-payment-fulfillment-reconciliation|原单归属与持久发货]]。三家 Store 的恢复与对账见支付父包 `com.solotopia.nova.framework.sdk.iap` 内的 `Nova/Doc/PaymentTroubleshooting.md`（[按包定位](../../../Docs/Runtime/Modules/SDK/INDEX.md#sdk--kit-包文档发现)）。
- 切换游戏账号后收到商店的待确认单 → [[ADR-077-mobile-iap-order-key-tableid-receiptparam|按购买 UID 找存档、按商品表 ID 和透传值找订单]]。
- 网络国家未知、业务预弹框未出现或广告尚未初始化 → [[ADR-095-ad-privacy-flow-ownership|广告隐私流程与启动许可]]。
- 广告有加载报价，如何核对曝光收入或判断激励发奖 → [[PAT-148-ad-revenue-track-callback-boundary|加载报价、收益回调与奖励资格]]。
- 商店确认期限、沙盒查货与上架 → [[RES-008-store-billing-and-release|Google Play 与 App Store 验收]]。
- 广告或内购收入已记录，目标平台仍查不到 → [[RES-010-taiji-v2-server-revenue-reporting|太极收入规则、区间取值与打点流水]]。

## 关联

- 图谱：[[MOC-Config]]、[[MOC-Manager]]
