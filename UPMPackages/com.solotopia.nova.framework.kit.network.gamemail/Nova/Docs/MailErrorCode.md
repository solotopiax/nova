# MailErrorCode

## 1. 简介

`MailErrorCode` 收录邮件业务相关的服务端错误码。`21000`～`21999` 是服务端邮件模块专用号段；“来源”一列标明错误由谁处理。服务端原样返回，经 `NetService` 透传到 `NetResponse<T>.ErrorCode`，业务侧用本类常量比对后决定刷新、提示或重试。

**所在文件：** [Nova/Scripts/Runtime/MailErrorCode.cs](../Scripts/Runtime/MailErrorCode.cs)
**命名空间：** `NovaFramework.Kit.Network.GameMail.Runtime`
**类签名：** `public static class MailErrorCode`

---

## 2. 公开 API

| 常量 | 值 | 来源 | 含义 | 客户端处理 |
|---|---|---|---|---|
| `OK` | 0 | 公共协议 | 成功 | 解析业务响应 |
| `ErrInvalidParam` | 1003 | 公共协议 | 业务参数不合法，例如 mail_ids 数量或长度超限 | 检查调用参数；`Mail` 已在客户端先行校验常见情况 |
| `ErrIdentityMismatch` | 1004 | 公共协议 | 请求头身份与当前登录身份不一致 | 检查登录态与 App 身份 |
| `ErrOperationNotAllowed` | 1500 | 公共协议 | 操作不符合业务规则，例如删除未读邮件 | 按最新状态更新按钮 |
| `ErrRateLimited` | 1600 | 公共协议 | 接口限流或存储熔断 | 固定间隔或指数退避后重试；领取操作按结果未知处理，先按 Mail.md 第 3 节对账 |
| `ErrKicked` | 10400 | 账号会话 | 设备已被顶号 | 交给登录流程处理 |
| `ErrMailNotFound` | 21001 | 邮件业务 | 邮件不存在、已删除或不属于当前玩家 | 从列表首页刷新 |
| `ErrMailExpired` | 21002 | 邮件业务 | 邮件已过期 | 从列表首页刷新；过期记录被清理后也可能返回 21001 |
| `ErrMailAlreadyReceived` | 21003 | 邮件业务 | 奖励已领取：重复领取，或领取无奖励邮件（无奖励邮件投递时 `claimed` 即为 `true`） | 按邮件 ID 对账：已入账的不再入账，未入账的补入账（见 Mail.md 第 3 节） |
| `ErrMailAlreadyRead` | 21004 | 邮件业务 | 邮件已读，服务端预留，当前接口不返回 | 无需处理；标记已读会跳过已读邮件并返回成功 |

其他错误码：

- `1000`、`1001`、`5001` 等通用错误码见主框架 `NetErrorCode`；`5001`（数据库或依赖错误）发生在领取操作上时，按结果未知处理，先对账。
- `10000`、`10003`、`10011` 等账号类错误码见 GameLogin 的 `LoginErrorCode`，交给现有账号与登录流程处理。
- 客户端参数校验失败时返回 `NetErrorCode.PARAM_ERROR`（1000），不会发起请求。

---

## 3. 使用示例

```csharp
var resp = await Nova.Network.Kit<Mail>().ClaimAsync(mailId);
if (!resp.IsSuccess)
{
    switch (resp.ErrorCode)
    {
        case MailErrorCode.ErrMailNotFound:
        case MailErrorCode.ErrMailExpired:
            // 邮件已不存在，刷新邮箱
            break;
        case MailErrorCode.ErrRateLimited:
            // 固定间隔或指数退避后重试（如 1s、2s、4s，设上限）
            break;
        default:
            // 21003、5001、网络失败等：按邮件 ID 对账，见 Mail.md 第 3 节
            break;
    }
}
```

---

## 4. 关联

- 同包：[Mail.md](./Mail.md) — 邮件业务 Service
