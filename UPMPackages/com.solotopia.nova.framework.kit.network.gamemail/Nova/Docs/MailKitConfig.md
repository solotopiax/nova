# MailKitConfig

在配置中心的「Kit 配置」中启用 **Mail 邮件** 并导出当前配置。邮件接口会使用包登记的内置网络指令，无需填写指令名。需要调整服务器或接口路径时，在 Network Inspector 打开 `NetworkCmdsBuiltin.xlsx`，修改对应行的 `HostKey` 或 `Path`，保存并导出内置表数据。

| 业务接口 | 固定指令名 | 默认服务端路径 | 公开只读属性 |
|---|---|---|---|
| `Mail.RefreshSummariesAsync` | `GameMailRefreshSummaries` | `/v1/mail/previews` | `RefreshSummariesCmdName` |
| `Mail.GetAllDetailsAsync` | `GameMailGetAllDetails` | `/v1/mail/list` | `GetAllDetailsCmdName` |
| `Mail.GetDetailAsync` | `GameMailGetDetail` | `/v1/mail/detail` | `GetDetailCmdName` |
| `Mail.MarkAsReadAsync`（单封与批量共用） | `GameMailMarkAsRead` | `/v1/mail/read` | `MarkAsReadCmdName` |
| `Mail.ClaimAsync` | `GameMailClaim` | `/v1/mail/claim` | `ClaimCmdName` |
| `Mail.ClaimAllAsync` | `GameMailClaimAll` | `/v1/mail/claim-all` | `ClaimAllCmdName` |
| `Mail.DeleteReadAsync` | `GameMailDeleteRead` | `/v1/mail/delete` | `DeleteReadCmdName` |
| `Mail.DeleteAllReadAsync` | `GameMailDeleteAllRead` | `/v1/mail/delete-all-read` | `DeleteAllReadCmdName` |

8 条指令的默认通信方式均为 `HTTP_POST`，主机 Key 为 `GameServer`，登记在[包内指令登记](../NetworkCmds.json)中。

## 启用

`NovaFramework.Kit.Network.GameMail.Runtime.MailKitConfig` 标注 `[Serializable]`、实现 `IKitConfig`，提供公开无参构造器和 `DisplayName`（`"Mail 邮件"`）。配置中心创建各坐标的配置实例，导出时按启用的类型筛选。运行时通过 `Nova.Config.GetKitConfig<MailKitConfig>()` 取当前配置；未启用或未导出时，业务入口抛出 `KitConfigMissingException`（开发期 fail-fast）。

[业务入口](Mail.md) · [配置类型源码](../Scripts/Runtime/MailKitConfig.cs) · [包内指令登记](../NetworkCmds.json)
