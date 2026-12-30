# Changelog

## [Unreleased]

## [0.0.2] - 2026-12-30

### Changed

- 示例工程的域名表已更新，通用配置在「区域类型」填写 `Default`，也可按国家或地区配置域名，并用英文逗号分隔多个备用地址。

- 补充条件邮件的投递说明，明确资格按上送快照判断、活动结束后不补发、过期时间从实际投递起算，以及如何刷新未读数。

## [0.0.1] - 2026-12-10

### Added

- 新增游戏邮件 Kit：业务通过 `Nova.Network.Kit<Mail>()` 刷新邮箱摘要（含未读数）、查询所有邮件的详情和单封详情，并支持单封或批量标记已读、领取奖励、一键领取、删除已读和删除全部已读。8 条网络指令随包提供（`GameMailRefreshSummaries` 等，见 `Nova/NetworkCmds.json`），在 ConfigWindow「Kit 配置」启用「Mail 邮件」并导出配置后即可使用，需要调整路由时在 Network Inspector 的内置指令表中修改；奖励由业务以邮件 ID 为幂等键入账，单封领取失败或结果未知时按邮件 ID 查询这一封对账，一键领取后查询所有邮件的详情对账补入账（见 `Mail.md` 第 3 节）。

- 新增领取、一键领取、删除已读和删除全部已读的请求结果埋点（`nova_gamemail_claim` 等 4 个事件），通过 `ITrackPlugin` 上报结果、错误码和耗时，未装统计插件时不影响邮件操作；事件与字段登记在包内 `Nova/Tracks/Tracks.xlsx`。

- 新增 GameMailDemo 示例：界面按“账号、拉取邮箱、单封操作、批量操作”分组，登录后可依次演示刷新摘要与未读数、查看详情、标记已读、领取、一键领取、删除已读和删除全部已读，邮件 ID 留空时默认操作摘要列表第一封。示例依赖 GameLogin 完成登录、TGA 提供设备 ID，导入前需安装 `com.solotopia.nova.framework.kit.network.gamelogin` 和 `com.solotopia.nova.framework.sdk.tga`，导入顺序、测试参数和配置导出见示例内 `README.md`；示例会对测试账号发起真实的领取和删除请求；领取的奖励写入按 UID 通过 Nova.Persist 保存在本机的演示背包，以邮件 ID 防止重复入账，并可用“模拟丢包”验证回包丢失后的对账；切换账号或关闭界面后，旧请求的回包会被丢弃。

### Changed

- GameMail 的安装说明现指向 PlugPals 外网仓库，最低 Nova Framework 依赖更新为 0.7.27，以提供与本包配置相匹配的接入指导。

