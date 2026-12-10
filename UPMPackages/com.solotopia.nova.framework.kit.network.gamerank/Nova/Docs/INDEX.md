# 排行榜接口

`Rank` 和生成的请求、响应位于 `NovaFramework.Kit.Network.GameRank.Runtime`。全部调用返回 `UniTask<NetResponse<T>>`，成功后从 `Data` 读取正式响应。

在 Config 的「Kit 配置」中启用「Rank 排行榜」并导出运行配置。七条排行榜协议使用固定指令名，默认主机为 `GameServer`。项目可在内置指令表里调整对应行的 `HostKey` 和 `Path`，再导出网络表。[包内指令清单](../NetworkCmds.json)

| 游戏操作 | 方法 | 内置指令名 | HTTP_POST 路径 |
| --- | --- | --- | --- |
| 创建或更新成绩 | `UpsertAsync` | `GameRankUpsert` | `/v1/rank/upsert` |
| 触发公会榜计分 | `ReportPlayerScoreAsync` | `GameRankReportPlayerScore` | `/v1/rank/report-player-score` |
| 仅刷新 Payload | `UpdatePayloadAsync` | `GameRankRefreshPayload` | `/v1/rank/refresh-payload` |
| 主动下榜 | `RemoveAsync` | `GameRankDelete` | `/v1/rank/delete` |
| 查询主体名次 | `QueryAsync` | `GameRankQuery` | `/v1/rank/query` |
| 查询榜单区间 | `SelectRangeAsync`、`SelectGuildEntriesAsync` | `GameRankSelectN` | `/v1/rank/select-n` |
| 查询当前榜单配置 | `GetConfigAsync` | `GameRankConfig` | `/v1/rank/config` |

## 定位榜单与主体

查询当前榜单配置时，传入后台的榜单标识（`RankType`）和排名对象类型（`SubjectType`）。读写成绩和名次时，`PbRankID` 还可以用 `InstanceId` 区分期次，用 `Dimensions` 区分同一期内的区服或国家。期次留空时服务端使用 `default`，维度留空时使用该期次的无维度榜。

创建或更新成绩、刷新业务 JSON、主动下榜和查询主体名次都需要传入 `subjectId`。玩家（`PLAYER`）榜传当前登录 UID（`NetService.UID`），公会（`GUILD`）榜传公会 ID，国家（`NATION`）榜传国家代码。例如，只有一个排序条件的玩家榜可调用 `UpsertAsync(rankId, NetService.UID, sortValue1)`。

查询区间和自己的名次时，`SelectRangeAsync` 要求显式传入 `querySubjectId`。玩家榜传当前登录 UID，公会榜传公会 ID，国家榜传国家代码。只查看公会榜区间条目时，可调用 `SelectGuildEntriesAsync(guildRankId, startRank, count)`。两个方法使用同一条区间查询协议。服务端校验登录身份，调用方从失败响应的 `ErrorCode` 和 `ErrorMessage` 读取原因。

`country` 维度用于在同一期内按国家分榜。公会榜使用这个维度查询区间时，传入公会 ID 会按团长所属国家选榜，省略公会 ID 会按请求 IP 所在国家选榜。区间回包的 `Country` 有值时表示本次查询使用的国家码。例如玩家榜按 `country=CN` 查询时，`Country` 可以是 `CN`，每条记录的 `SubjectId` 仍是玩家 UID。国家榜查询省略这个维度时，`Country` 也可以为空。

## 处理回包

- **成绩与 Payload**。分数和名次为 64 位整数。创建或更新成绩时，省略 `payload` 会保留已有的 Payload，空字符串会清空，其余值须是合法业务 JSON。附加展示数据上限取自榜单配置的 `MaxPayloadBytes`，按 UTF-8 字节计数。`Outcome` 描述服务端处理结果，容量裁切可能返回空条目。
- **名次与分页**。`startRank` 从 1 开始，`count` 是 1～1000 之间的条数。`Entries` 已按实际名次排序，自身可能在区间以外。`Query` 的空 `Self` 或零名次表示未上榜。有效公会的零名次条目可能带有当前积分。`RefreshPayload` 回包里的零名次表示没有计算排名。下榜成功且 `Deleted == false` 表示原本就不在榜。
- **触发公会榜计分**。根据后台的公会计分规则选择直接写榜或触发计分。成员总分和成员 Top-N 总分使用 `playerScore` 传入玩家当前绝对分，包括零分。公会详情总分规则在业务更新完成后触发，由服务端读取真实分数。保留 `EventId`，再查询主体名次确认最终排名。
- **响应处理**。先判断 `IsSuccess`。请求失败时，从 `ErrorCode` 和 `ErrorMessage` 读取错误码和消息。

## 协议维护

请求头由公共 Network 的 `NetBuilder.BuildHeader()` 填写，外层响应沿用 Framework 协议。[客户端协议](../Protos/pb_net_rank.proto)

公共 Network 按 Nova 配置填写请求头中的 `channel`。排行榜服务端目前保留该字段的 Protobuf 定义，实际处理排行榜请求时不使用该字段。抖音（`5`）和支付宝（`6`）是 Nova 的渠道编号，当前排行榜服务端枚举未定义这两个值。

排行榜使用应用配置中的固定 `AppAesIV`：每个 App 一套固定值，在管理后台生成，既不是每次请求随机，也不是多 App 共用一套。公共 Network 用该值加密请求和解密响应，并把其 16 字节的 UTF-8 值以 Base64 编码写入 HTTP 请求头 `Encoding-Aes`。

排行榜限流时返回 HTTP `200` 和业务码 `1600`。调用方从 `NetResponse<T>.ErrorCode` 读取业务码。如需重试，可由业务侧采用固定间隔或指数退避，无需读取 `Retry-After`。

排行榜查询和写入均沿用公共 Network 的主备切换和重试策略。服务端按后台配置的成绩更新规则处理写入。
