# 身份、绑定、云存档、排行榜与邮箱

用于游客账号、第三方身份、账号绑定、云进度、排行榜及游戏邮箱任务。路径都相对于实际已解析包，不依赖 Nova 主仓；先读各包 INDEX，以下名称只作定向导航，实际版本的声明与文档冲突时记录漂移再核对，不调用不存在的 API。

## 路由与实际配置

精确 package id 前缀为 `com.solotopia.nova.framework.`。

| 包后缀 / 用户目标 | 启用的配置类型、业务字段或内置指令 | INDEX 后按需页面 |
|---|---|---|
| `kit.network.gamelogin` / 游戏账号登录 | `LoginKitConfig`；包固定使用 `GameAccountLogin`、`GameAccountDelete` | [Nova/Docs/Login.md（包内定位）](../../../../Docs/Runtime/Modules/SDK/INDEX.md#sdk--kit-包文档发现)、[LoginKitConfig.md（包内定位）](../../../../Docs/Runtime/Modules/SDK/INDEX.md#sdk--kit-包文档发现) |
| `kit.network.gamebind` / 绑定、查询和冲突裁决 | `BindKitConfig`；包固定使用 `GameAccountBindingQuery`、`GameAccountBind`、`GameAccountBindConflict`、`GameAccountBindResolve` | [Nova/Docs/Bind.md（包内定位）](../../../../Docs/Runtime/Modules/SDK/INDEX.md#sdk--kit-包文档发现)、[BindKitConfig.md（包内定位）](../../../../Docs/Runtime/Modules/SDK/INDEX.md#sdk--kit-包文档发现)、[AccountLoginAndThirdPartyBindFlow.md（包内定位）](../../../../Docs/Runtime/Modules/SDK/INDEX.md#sdk--kit-包文档发现) |
| `kit.network.gamesave` / 云进度读取与上传 | `SaveKitConfig`；包固定使用 `GameSaveGet`、`GameSaveSet` | [Nova/Docs/Save.md（包内定位）](../../../../Docs/Runtime/Modules/SDK/INDEX.md#sdk--kit-包文档发现)、[SaveKitConfig.md（包内定位）](../../../../Docs/Runtime/Modules/SDK/INDEX.md#sdk--kit-包文档发现) |
| `kit.network.gamerank` / 排行榜成绩与名次 | `RankKitConfig` 启用排行榜，包内 `Nova/NetworkCmds.json` 登记七条固定指令 | [Nova/Docs/INDEX.md（包内定位）](../../../../Docs/Runtime/Modules/SDK/INDEX.md#sdk--kit-包文档发现) 列出七条 HTTP_POST 路由、参数和回包说明 |
| `kit.network.gamemail` / 邮箱摘要、红点、详情、已读、领取与删除 | `MailKitConfig`；包固定使用 `GameMailRefreshSummaries`、`GameMailGetAllDetails`、`GameMailGetDetail`、`GameMailMarkAsRead`、`GameMailClaim`、`GameMailClaimAll`、`GameMailDeleteRead`、`GameMailDeleteAllRead` | [Nova/Docs/Mail.md（包内定位）](../../../../Docs/Runtime/Modules/SDK/INDEX.md#sdk--kit-包文档发现)、[MailKitConfig.md（包内定位）](../../../../Docs/Runtime/Modules/SDK/INDEX.md#sdk--kit-包文档发现)、[MailErrorCode.md（包内定位）](../../../../Docs/Runtime/Modules/SDK/INDEX.md#sdk--kit-包文档发现) |
| `sdk.googlesignin` / Google 身份 | `GoogleSignInPluginConfig`：`ClientId/RequestEmail/FilterByAuthorizedAccounts/AutoSelectEnabled/AutoRestoreOnInitialize` | [Nova/Docs/GoogleSignInPluginConfig.md（包内定位）](../../../../Docs/Runtime/Modules/SDK/INDEX.md#sdk--kit-包文档发现)、[GoogleSignInPlugin.md（包内定位）](../../../../Docs/Runtime/Modules/SDK/INDEX.md#sdk--kit-包文档发现) |
| `sdk.applesignin` / Apple 身份 | `AppleSignInPluginConfig.RequestFullName` | [Nova/Docs/AppleSignInPluginConfig.md（包内定位）](../../../../Docs/Runtime/Modules/SDK/INDEX.md#sdk--kit-包文档发现)、[AppleSignInPlugin.md（包内定位）](../../../../Docs/Runtime/Modules/SDK/INDEX.md#sdk--kit-包文档发现) |
| `sdk.facebook` / Facebook 身份及资料 | `FacebookPluginConfig`：`FacebookAppId/FacebookClientToken/AutoDownloadAvatarOnLogin/AvatarSize` | [Nova/Doc/FacebookPlugin.md（包内定位）](../../../../Docs/Runtime/Modules/SDK/INDEX.md#sdk--kit-包文档发现) |
| `sdk.wechat.minigame` / 微信身份 | `WeChatMiniGamePluginConfig.AppId`；验证身份使用内置指令 `WeChatMiniGameVerifyLogin` | [微信平台](wechat-platform.md)，目标包 [RUNTIME_API.md/SERVER_CONTRACT.md（包内定位）](../../../../Docs/Runtime/Modules/SDK/INDEX.md#sdk--kit-包文档发现) |

Config 管理各 Kit 的启用状态。登录、绑定、云存档、排行榜、邮箱和微信验证按包内固定名称读取项目正式导出的指令行。用 Network Operation 核对项目 HostKey 和指令表中的实际路由，确认加载后的数据再验证接入。调整登录地址时编辑 `GameAccountLogin` 的路由，绑定请求使用 GameBind 提供的独立指令。

Google `ClientId` 是网页客户端编号而非客户端秘密；初始化默认 `RequestEmail/FilterByAuthorizedAccounts/AutoSelectEnabled=true`、`AutoRestoreOnInitialize=false`。Apple `RequestFullName=true`，姓名可能仅首次授权返回。Facebook 头像自动下载默认开启、尺寸默认 100；实际已有值保持不变。平台服务标识、安全凭据与商店物料分别管理，不把证书、私钥或服务端密钥写进配置或测试脚本。

## 接入与已有业务复用

1. 按共用路径安装已确认包，扫描精确 Config FullName，再经 Config Operation 启用、编辑并导出。Google/Apple/Facebook 是 SDK；Login/Bind/Save/Rank 是 Network Kit。不因为安装登录 SDK 就重新实现整个账号系统。
2. 从 [目标包的实际根目录](../../../../Docs/Runtime/Modules/SDK/INDEX.md#sdk--kit-包文档发现) 定位该版本的 `Scripts/Runtime` 平台服务和构建文档，确认目标支持。Google Android 使用 Credential Manager；Apple 原生登录由 iOS 路径执行。非目标平台或 Editor 的可编译/可初始化不能证明授权弹窗成功。Android Manifest/ProGuard、iOS capability 等复用包文档化构建入口，不手写原生文件。
3. 已有账号入口优先复用。三方 `IAuthPlugin.LoginAsync(provider, ct)` 返回 `AuthResult`，目标平台身份还需游戏服按当前协议确认；UID 与 OpenID 分别处理。微信 `LoginAndVerifyAsync` 校验微信身份但不直接建立游戏 UID。
4. Login/Bind/Save 的公开 Service 分别由 `Nova.Network.Kit<Login/Bind/Save>()` 获取；按文档对应的 `Async`、`QueryBindingAsync/BindAsync/QueryConflictAsync/ResolveAsync`、`GetAsync/GetFullAsync/SetAsync/SetFullAsync` 使用。Header 只保留已确认的会话 UID/OpenID，候选登录或绑定目标只放业务 Body，不直接写内部 `NetService`。
5. 排行榜通过 `Nova.Network.Kit<Rank>()` 获取，沿用项目的登录身份和设备标识。用后台启用的榜单标识和排名对象类型调用 `GetConfigAsync(rankType, subjectType)` 查询当前榜单配置。查玩家榜时，`PbRankID` 的期次和维度按需填写。`SelectRangeAsync(rankId, 1, 10, NetService.UID)` 成功后，`Data.Entries` 最多返回十条，`Data.Self?.Rank ?? 0` 给出自己的名次，0 表示未上榜。示例依赖和首次登录配置见 GameRank 的 [README.md（包内定位）](../../../../Docs/Runtime/Modules/SDK/INDEX.md#sdk--kit-包文档发现)。

5. 邮箱由 `Nova.Network.Kit<Mail>()` 获取，按文档使用 `RefreshSummariesAsync/GetAllDetailsAsync/GetDetailAsync/MarkAsReadAsync/ClaimAsync/ClaimAllAsync/DeleteReadAsync/DeleteAllReadAsync`。Mail 不依赖 GameLogin、不缓存邮箱或红点，调用前由宿主完成登录；红点取摘要响应的 `total_unread`，玩家快照（等级、付费、登录/注册时间）由业务从当前存档构造。奖励由业务以邮件 ID 为幂等键入账：“已入账邮件 ID”和道具写在同一份存档里；`ClaimAsync` 成功按响应 `rewards` 入账，领取失败、抛出异常或结果未知时用 `GetDetailAsync` 按这封邮件的 ID 对账，调用 `ClaimAllAsync` 后和登录后用 `GetAllDetailsAsync` 对账，对已领取且未记录的邮件补入账；对账完成并保存后才算结束；领取与对账串行，入账保存前不删除邮件。

本 Workflow 保留现有业务调用；增加按钮、回调、流程或存档绑定时路由到 UI、Procedure、Event、Persistence 或 Network Operation，明确业务 source 写入范围后继续执行。

## 登录、冲突与存档语义

三方未绑定错误 `10404` 才可按文档走 `Login.Async(string.Empty, string.Empty, false)`，以 DeviceID 优先登录已有游客、不存在才创建，再进行 Bind。其他网络/服务端失败不得自动注册；`forceNewAccount=true` 的强制新账号行为不用于这条回退。

绑定冲突 `10402` 后查询双方摘要，由玩家选择保留当前或已有进度；时间更晚不构成自动覆盖依据。Resolve 负责账号归属，Save 负责云传输，业务决定本地/云覆盖并使用 Persist 管理本地进度。沿 GameBind 的完整流程文档验收，不能只做一次 Bind 调用就声称云进度闭环。

GameLogin 当前成功路径会通知 SDK 账号；核对已有路径后避免再调一次 `Nova.SDK.Login` 或重复注册。仅在项目自有登录流程需要时复用统一账号 API，注册判断以游戏服真实响应为依据。

## 最小探针与外部条件

- 本地接入：Config/Runtime 坐标、上表所列指令的路由解析、编译与现有启动入口中的目标 SDK 状态/Kit 配置读取；不会发业务请求的只读观察优先。
- 真实身份：已授权测试账号与平台设备上的授权回调、游戏服响应和最终 UID；隐藏 code、身份令牌、OpenID/UID 原值。
- 云存档：测试 UID 下已确认可重放请求，读/写与回读一致，并核对本地持久化与账号切换隔离。写云数据、删账号、冲突裁决和覆盖本地进度不用于默认接入探针。
- 排行榜先查询当前榜单配置和榜单区间。验证成绩写入时，在独立测试期次创建或更新成绩，再用相同的榜单、期次和主体查询名次。触发公会榜计分还需要有效的公会成员身份。
- 邮箱：默认检查只做本地路由解析（`MailKitConfig` 已启用、8 条内置指令能解析到地址），不发真实请求。`RefreshSummariesAsync` 不是只读：服务端查询前会按玩家快照把符合条件的邮件投递进邮箱，执行前写清测试账号、传入的玩家快照和可能投递的邮件，再核对 `total_unread` 与红点一致；领取、一键领取和删除会改变服务端邮箱状态并触发入账，需另行精确授权，并在后台准备好对应测试邮件后验收。

未获测试账号、设备、后台协议或权限时保留本地完成证据并返回 `partial`；未定义成功探针或协议而尚未执行时 `blocked`。平台授权成功不证明绑定、发货、云进度或其他 SDK 已收到游戏账号。
