# ITrackPlugin

**类签名**：`public interface ITrackPlugin : ISDKPlugin`
**命名空间**：`NovaFramework.Runtime`
**源码文件**：[Scripts/Runtime/Modules/SDK/Plugins/Tracking/ITrackPlugin.cs](../../../../../../Scripts/Runtime/Modules/SDK/Plugins/Tracking/ITrackPlugin.cs)

通用事件埋点接口，抽象用户属性设置与自定义事件上报能力。

---

## §1 文件头

| 属性 | 值 |
|---|---|
| 类签名 | `public interface ITrackPlugin : ISDKPlugin` |
| 命名空间 | `NovaFramework.Runtime` |
| 职责 | 定义通用分析埋点契约：设置用户 ID、设置用户属性、上报自定义事件 |

数数的 `TGAPlugin` 实现此接口。Firebase 的 `FirebasePlugin` 通过 [IMonetizeTrackPlugin](IMonetizeTrackPlugin.md) 接收变现事件。

---

## §2 文件表

| 文件 | 类型 | 说明 |
|---|---|---|
| [Plugins/Tracking/ITrackPlugin.cs](../../../../../../Scripts/Runtime/Modules/SDK/Plugins/Tracking/ITrackPlugin.cs) | `ITrackPlugin` | 接口全部定义 |

---

## §3 继承关系

```
ISDKPlugin
  └── ITrackPlugin
```

---

## §5 完整公开 API

```csharp
public interface ITrackPlugin : ISDKPlugin
{
    void SetUserId(string userId);
    void SetUserProperty(string key, string value);
    void TrackEvent(TrackEvent evt);
    void TrackEvent(string eventName, Dictionary<string, object> parameters);
}
```

---

## §11 使用示例

```csharp
// 登录后设置用户 ID（扇出到所有通用埋点插件）
foreach (var tracker in Nova.SDK.GetAll<ITrackPlugin>())
{
    tracker.SetUserId(loginResult.UserId);
}

// 两种上报方式都可用
foreach (var tracker in Nova.SDK.GetAll<ITrackPlugin>())
{
    tracker.TrackEvent("level_complete", new Dictionary<string, object>
    {
        { "level", 5 },
        { "score", 3200 }
    });
}
```

---

## 一次事件的多个接收方

接收方由发送事件的代码选择。`TryGet<ITrackPlugin>` 取一个可用的通用埋点实现；`GetAll<ITrackPlugin>()` 枚举该接口的所有可用实现。[变现埋点](IMonetizeTrackPlugin.md)、[归因埋点](IAttributionPlugin.md)和[买量转化埋点](IAcquisitionTrackPlugin.md)是独立接口。插件发现、启用配置与 `Ready` 的含义见 [SDKComponent](../../SDKComponent.md)。

| 发送位置 | 实际派发 | 如何对账 |
|---|---|---|
| MAX 的一次广告收益回调 | `TrackMaxAdImpression` 构造 `ad_impression`。`DispatchToAllTrackers` 分别尝试变现、归因、通用三个接口；缺失的接收方跳过。返回 true 表示至少尝试了一路。 | 用同一曝光的时间、广告位、`value` 和 `currency` 对照各接收方。有关联标识时一并匹配。三路记录属于同一笔曝光收益，不能相加。 |
| 独立 AdMob 的 `OnAdPaid` | Nova 将有效的美元金额逐笔通知 `AdPlugin.Events.RevenuePaid`。开启游戏服收益上报后，全屏按次尝试上报，Banner 按渠道配置累计上报。 | 核对同一广告位的原厂回调、业务通知和游戏服收件。独立 AdMob 的这条 Nova 回调没有派发 MAX 的 `ad_impression` 或 `ad_ilrd` 分析事件。 |
| IAP 的 `nova_iap_*` 事件 | `BuildStoreContext` 用 `TryGet<ITrackPlugin>` 取得通用埋点接收方。此链路没有调用变现接口。 | 对照事件名、订单及当前实现核对接收方。一条通用支付埋点不能证明 Firebase Analytics 收到了购买收入。 |

查其他事件时，从产生它的回调找到具体的 `TrackEvent` 调用，再查看该能力在当前配置中的实现与就绪状态。埋点表的“目标”列记录预期去向。各接收方的实际记录用同一次动作分别比对。[Tracks 维护规范](../../../../../TRACKS.md) · [平台统计口径](../../../../../../Minds/3-Resources/RES-007-acquisition-and-analytics-platforms.md)

## §13 关联文档

- 广告与内购收入也可由太极统一上报。太极 S2S（运营后台自配事件）与客户端插件直报是两条独立链路，不做跨链路去重，取数各看各的、不能相加（2026-12-09 服务端确认）。[太极服务端统一收入上报](../../../../../../Minds/3-Resources/RES-010-taiji-v2-server-revenue-reporting.md)
- [ISDKPlugin.md](../../Definitions/ISDKPlugin.md) — 根接口
- [IMonetizeTrackPlugin.md](./IMonetizeTrackPlugin.md) — 变现事件埋点接口
- [../../Definitions/Data.md](../../Definitions/Data.md) — TrackEvent 数据类
