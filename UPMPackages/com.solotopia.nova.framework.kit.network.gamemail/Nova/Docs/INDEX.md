# Nova Framework - Kit - Network - GameMail 文档索引

> 本包为 Nova 框架游戏邮件业务 Kit，在主框架包 `com.solotopia.nova.framework` 的 Network Kit 公共编排层基础上，封装玩家邮箱的摘要、详情、已读、领取与删除协议。
> 业务侧通过 `Nova.Network.Kit<Mail>()` 获取实例，无需关心协议细节。
>
> **边界提示：** 本包只负责协议收发与客户端参数校验，不缓存邮箱、不维护红点、不替业务入账。邮件奖励的实际入账、红点刷新和界面编排由业务层按响应自行处理；本包不依赖 GameLogin，调用前须由宿主完成登录。

---

## 业务侧公开 API

| 类型 | 说明 | 文档 |
|---|---|---|
| `Mail` | 邮件业务 Service（刷新摘要、所有邮件详情、单封详情、单封/批量标记已读、单封领取、一键领取、删除已读、删除全部已读共 9 个入口） | [Mail.md](./Mail.md) |
| `MailKitConfig` | 邮件 Kit 的启用状态和 8 个固定指令名 | [MailKitConfig.md](./MailKitConfig.md) |
| `MailErrorCode` | 邮件业务错误码（21001~21004、1500、1600 等） | [MailErrorCode.md](./MailErrorCode.md) |

## 错误码

- [MailErrorCode.md](./MailErrorCode.md) — 邮件业务错误码
- 通用网络错误码由底层公共网络层返回（`NetErrorCode`）；账号类错误码（玩家不存在、顶号等）交给现有登录流程处理。

## 埋点

- 领取、一键领取、删除已读、删除全部已读的请求结果埋点，说明见 [Mail.md](./Mail.md) 第 5 节；事件与字段登记在 [Tracks.xlsx](../Tracks/Tracks.xlsx)（“打点表-GameMail”）。

## 相关

- [Mail.md](./Mail.md) — 邮件业务 Service
- [MailKitConfig.md](./MailKitConfig.md) — 邮件 Kit 配置
- [MailErrorCode.md](./MailErrorCode.md) — 邮件业务错误码
