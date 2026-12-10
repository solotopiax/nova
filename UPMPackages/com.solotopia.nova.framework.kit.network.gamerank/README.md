# GameRank 排行榜

游戏可以在玩家结算时创建或更新成绩，在榜单页查询榜单区间和自己的名次，也可以触发公会榜计分。适用于已登录且 App ID 至少为 1000 的标准 App。

## 安装与启用

正式发布后，在 Unity 打开 **Nova → Open PlugPals**，在 **全部** 页签搜索 `com.solotopia.nova.framework.kit.network.gamerank`，点击外网仓库中 GameRank 的 **安装**。

从本地安装时，在 Unity Package Manager 选择 **Install package from disk**，打开 GameRank 的 `package.json`。项目配置 Nova 公共 UPM 注册表（`https://upm.solotopiax.com`，作用域 `com.solotopia`）后，UPM 会自动解析依赖。最低版本为 Framework `0.7.27`、UniTask `10.0.7` 和 Luban `10.1.2`。

1. 在 **Nova → Open Config** 选择游戏使用的平台、渠道和开发模式。在 **通用配置 → 应用配置** 填入游戏后台分配的 **App ID**、**App AES Key** 和 **App AES IV**（Key 和 IV 各为 16 个 UTF-8 字节）。在 **Kit 配置** 启用 **Rank 排行榜**，保存并导出运行配置。
2. 为 `GameServer` 配置该 App 的游戏 API Host 并导出域名表。在 Network 组件的「指令表格导出」中创建或刷新内置指令表，加载 GameRank 随包提供的七条指令。点击「导出所有指令表数据和类型」，启动时加载配置与网络表。[包内指令清单](Nova/NetworkCmds.json) · [路由与参数](Nova/Docs/INDEX.md)
3. 完成项目登录，并确保设备标识提供方与登录时一致。使用 `Nova.Network.Kit<Rank>()` 获取实例。请求头使用当前登录身份。读写单个榜单条目时需要传入主体 ID，玩家榜传 `NetService.UID`。

排行榜通过公共 Network 发送请求，使用当前 App 配置中的固定 AES IV。收到限流业务码 `1600` 时，如需重试，由业务侧退避后再发起请求。[渠道与传输说明](Nova/Docs/INDEX.md#协议维护)

```csharp
using NovaFramework.Kit.Network.GameRank.Runtime;
using NovaFramework.Runtime;

// 假设当前 App 在后台启用了榜单标识为 player_fc 的玩家榜。
var rankId = new PbRankID { RankType = "player_fc", SubjectType = "PLAYER", InstanceId = "season_01" };
var rank = Nova.Network.Kit<Rank>();
var result = await rank.SelectRangeAsync(rankId, 1, 20, NetService.UID);
if (result.IsSuccess)
{
    var entries = result.Data.Entries;
    var myRank = result.Data.Self?.Rank ?? 0;
}
```

## 运行示例

`GameRankDemo` 使用 GameLogin 登录，由 TGA 提供设备 ID。导入示例前安装 `com.solotopia.nova.framework.kit.network.gamelogin` 和 `com.solotopia.nova.framework.sdk.tga`。在 Package Manager 的 **In Project** 中选中 GameRank，打开 **Samples**，点击 **GameRankDemo** 旁的 **Import**。打开导入目录下的 `GameRankDemo.unity`。在开发仓可直接打开该场景。

首次运行分发包时，以下路径均相对于导入的 `GameRankDemo` 目录。

1. 在 **Nova → Open Config** 顶部选择 `Editor/ConfigMaster.asset` 及本次运行的平台、渠道和开发模式。按上节填写游戏凭据，在 **Kit 配置** 启用 **Login 登录** 和 **Rank 排行榜**。
2. 在 **通用配置 → 隐私配置** 为当前配置首次设置项目本地的 **AES-Key** 和 **AES-IV**，各用独立值，UTF-8 编码均为 16 字节。已有有效本地值时沿用。游戏后台分配的协议密钥填写在 **应用配置**。
3. 在 **SDK 配置** 勾选 **TGA 数据分析**，将该项的 App ID 从 `YOUR_TGA_APP_ID` 换成数数后台为当前项目分配的 ID。点击 **保存**，再将运行配置 **导出** 到 `Configs/ConfigRuntime.asset`。
4. 打开 `Excels/Networks/HostKeys/NetworkHostKeys.xlsx`，按开发模式选择 `NetworkHostKeys-Debug` 或 `NetworkHostKeys-Release` 页。在 `Value` 列分别填写 `GameServer` 的游戏 API 地址和 `TGAServer` 的数数采集地址。保存表格，在场景的 Network 组件展开 **域名表格导出**，点击 **导出所有域名表数据和类型**。

运行场景，保持 **UID** 和 **openId** 为空，点击 **登录（取得 UID）**。底部日志显示「登录成功」并返回非空 UID，即已完成设备登录。也可填写候选 UID 或已绑定的 openId 登录。

如需在登录前确认设备 ID，可在榜单页调试时检查 `Nova.SDK.TryGet<IDeviceIdProvider>(out var provider)`。返回 `true` 且 `provider.GetDeviceID()` 非空，表示登录请求已能取得设备 ID。

取得 UID 后，在 **排名对象类型** 选择 **玩家（PLAYER）**、**公会（GUILD）** 或 **国家（NATION）**。**榜单标识** 预填 `player_fc`，可改为当前 App 后台已启用的对应标识。

以玩家榜为例，沿用预填的 **期次** `nova_rank_demo`，将 **通用维度** 留空。在 **条件 1**（`w1`）右侧填写成绩，**条件 2**（`w2`）和 **条件 3**（`w3`）在后台未启用时保持 `0`。点击 **创建或更新成绩**，再点 **查询主体名次**。在测试榜点击 **主动下榜** 后，再查同一条目应显示「未上榜」。要按区服分别排名，可在通用维度的 Key 填 `zone`、Value 填 `1`。清空期次时服务端使用 `default`。

**业务 JSON**（`payload`）预填 `{"title":"新秀"}`，可以直接提交或自行修改。点击 **创建或更新成绩** 时，框内的 JSON 会随成绩原样提交。清空输入框后更新成绩会保留已有 Payload。后台的附加展示数据上限为 `0` 时，请在提交成绩前清空输入框。**仅刷新 Payload** 可单独更新已上榜主体的业务 JSON，留空点击可清空。底部日志显示每次请求和结果。

**查询榜单区间** 的按钮上方可填写 **起始名次**（`begin_rank`）和 **查询条数**（`n`），默认从第 1 名起最多查 5 条。起始名次从 1 开始，查询条数可填 1～1000，并受榜单配置中的单次查询上限约束。Demo 日志显示实际返回条数和前 50 条明细，并提示省略条数。
