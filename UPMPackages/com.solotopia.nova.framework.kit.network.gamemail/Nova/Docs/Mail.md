# Mail

## 1. 简介

`Mail` 是游戏邮件业务网络 Service，封装玩家邮箱的摘要刷新、所有邮件详情、单封详情、标记已读、领取、一键领取、删除已读和删除全部已读协议。

**所在文件：** [Nova/Scripts/Runtime/Mail.cs](../Scripts/Runtime/Mail.cs)、[Mail.Methods.cs](../Scripts/Runtime/Mail.Methods.cs)
**命名空间：** `NovaFramework.Kit.Network.GameMail.Runtime`
**类签名：** `public sealed partial class Mail`

> 通过 `Nova.Network.Kit<Mail>()` 获取实例，不继承任何基类，无参构造即可使用。
>
> **边界提示：** 本类只负责协议收发与客户端参数校验，不缓存邮箱、不维护红点、不替业务入账。身份由请求头的当前登录 UID 识别，调用前须已完成登录。

---

## 2. 公开 API

### 前置配置

在 ConfigWindow「Kit 配置」中启用 `MailKitConfig` 并导出配置后，各接口直接使用包登记的 8 条固定网络指令（如 `GameMailClaim`）。项目可在内置指令表中调整主机和路径。指令名与服务端路径对照见 [MailKitConfig.md](./MailKitConfig.md)。

> 若 `MailKitConfig` 未在 ConfigWindow 启用，调用任何入口将抛出 `KitConfigMissingException`（开发期 fail-fast）。

### 方法

#### 拉取邮箱

| 签名 | 说明 |
|---|---|
| `UniTask<NetResponse<PbNetMailPreviewsResp>> RefreshSummariesAsync(int limit = 0, int skip = 0, PbRealTimeUserInfo userInfo = null)` | 分页刷新邮件摘要（不含正文与奖励），同时返回 `total`、`total_unread`（红点数）与 `nearest_expire_at`。邮箱界面推荐使用 |
| `UniTask<NetResponse<PbNetMailListResp>> GetAllDetailsAsync(int limit = 0, PbRealTimeUserInfo userInfo = null)` | 查询当前玩家邮箱中**所有邮件**的详情（含正文与奖励明细）；不分页，单次最多 100 封，超出部分本次不返回。主要用于对账 |
| `UniTask<NetResponse<PbNetMailDetailResp>> GetDetailAsync(string mailId)` | 按 ID 查看一封邮件的详情；**查看后已读状态保持原值** |

- `limit <= 0` 时使用服务端默认值 50，服务端最大 100。
- `skip` 从 0 开始；下一页 `skip = 当前 skip + 本页条数`，达到 `total` 或收到空页时结束。邮件状态变化会改变排序，**已读、领取、删除后从 `skip = 0` 重新拉取**。
- `/previews` 最多纳入 100 封邮件，`total` 与 `total_unread` 都按这 100 封统计。
- 服务端在查询前会把当前生效且符合玩家条件的配置邮件投递进邮箱；已投递的邮件保留原有内容和状态。

**玩家快照 `userInfo`：** 用于后台按等级、累计付费、登录/注册时间筛选条件邮件，由业务从当前存档构造后传入；传 `null` 时各项按 0 参与筛选，只会命中无条件或允许 0 的邮件。

| 字段 | 单位 | 说明 |
|---|---|---|
| `PlayerLevel` | — | 当前等级 |
| `TotalPayment` | 分 | 累计付费 |
| `LastLoginAt` | Unix 秒 | 最近一次登录 |
| `RegisterAt` | Unix 秒 | 注册时间 |
| `ClientVersion` | — | 预留；版本条件优先使用请求头的客户端版本 |

快照只用于筛选尚未投递的条件邮件，不能作为高价值权益的可信凭据。

**条件邮件的服务端投递约定（2026-12-15 服务端确认）：**

- **资格只按上送快照判定，服务端不二次复核**：累计付费、等级、注册/登录时间等直接使用 `userInfo` 的值与后台配置比较，不用服务端订单或账号数据重算。条件邮件因此定位为运营粗粒度触达，不是权益裁决；高价值奖励不应只挂可被本地存档改变的付费/等级门槛，确需按真实付费身份发放时走服务端可独立判定的链路。
- **不回溯、不补投**：每次拉取都按“配置当前生效 + 玩家当前符合条件”现判；玩家在配置生效窗口内未拉取、窗口结束后才首次拉邮箱的，不补投窗口内邮件。
- **过期时间按投递时刻计算**：`ExpireAt = 实际投递时刻 + 后台保留天数`（现网默认 30 天，具体以后台配置为准），不是活动配置的固定截止时刻。
- **没有主动推送**：游戏服不维护在线状态，不会因新邮件发送 FCM 或其他实时通知；红点与 `total_unread` 只在客户端拉取预览/列表后更新。客户端在登录、回到前台、手动刷新等时机主动拉取即可。

#### 已读、领取、删除

| 签名 | 说明 |
|---|---|
| `UniTask<NetResponse<PbNetMailOperationResp>> MarkAsReadAsync(string mailId)` | 把单封**无奖励**邮件标记为已读 |
| `UniTask<NetResponse<PbNetMailOperationResp>> MarkAsReadAsync(IReadOnlyList<string> mailIds)` | 批量标记已读，数量 1~100；服务端去除首尾空白并去重 |
| `UniTask<NetResponse<PbNetMailOperationResp>> ClaimAsync(string mailId)` | 手动领取单封奖励；成功时同时置为已读 + 已领取，`Data.Rewards` 为本次领取的奖励 |
| `UniTask<NetResponse<PbNetMailClaimAllResp>> ClaimAllAsync()` | 一键领取：每次最多处理 100 封有奖励、未领取且 `no_auto_claim=false` 的邮件；`Data.Rewards` 已按道具 id 合并，`Data.UnclaimableMailIds` 为因并发变化被跳过的邮件 |
| `UniTask<NetResponse<PbNetMailOperationResp>> DeleteReadAsync(string mailId)` | 按 ID 删除指定的一封**已读**邮件，删除前先确认这封邮件的奖励已入账；删除未读邮件返回 1500 |
| `UniTask<NetResponse<PbNetMailDeleteAllReadResp>> DeleteAllReadAsync()` | 删除所有有效的已读邮件，删除范围可能超过本次查到的邮件；`Data.DeletedCount` 为实际删除数，可为 0 |

**邮件状态与可用操作：**

| 邮件状态 | `HasReward` | `Read` | `Claimed` | 操作 |
|---|---|---|---|---|
| 无奖励，未读 | false | false | true | 打开详情后调用 `MarkAsReadAsync` |
| 有奖励，未领取 | true | false | false | `GetDetailAsync` 展示奖励，玩家确认后 `ClaimAsync` |
| 无奖励，已读 | false | true | true | 可删除 |
| 有奖励，已领取 | true | true | true | 可删除 |

- 有奖励的邮件调用 `MarkAsReadAsync` 会成功返回但被跳过，仍为未读；只有领取成功才会变成已读。
- `no_auto_claim=true` 的邮件不参与一键领取，但可以手动 `ClaimAsync`。
- 邮箱界面只对 `HasReward && !Claimed` 的邮件显示领取按钮。无奖励邮件投递时 `Claimed` 即为 `true`，不需要领取；对它调用 `ClaimAsync` 与重复领取一样返回 `MailErrorCode.ErrMailAlreadyReceived`（21003）。

**客户端参数校验**（不通过时返回 `NetErrorCode.PARAM_ERROR`，不发起请求）：

- `mailId` 去除首尾空白后不能为空，且不超过 128 字节（UTF-8）。
- `mailIds` 数量为 1~100，每项按 `mailId` 规则校验。
- `skip` 不能为负数；`userInfo` 的等级、付费、时间字段不能为负数。

### 协议数据结构

| 类型 | 说明 |
|---|---|
| `PbMailPreview` | 邮件摘要：`Id`、`Title`、`FromName`、`CustomData`、`HasReward`、`Read`、`Claimed`、`Special`、`NoAutoClaim`、`CreateAt`、`ExpireAt` |
| `PbMailItem` | 邮件详情：在摘要字段基础上增加 `Content`（正文）与 `Rewards`（奖励列表） |
| `PbMailReward` | 一项奖励：`Id`（客户端道具 ID）、`Count`（数量） |
| `PbRealTimeUserInfo` | 玩家快照，见上文 |

- 时间字段 `CreateAt`、`ExpireAt`、`NearestExpireAt` 单位为 **Unix 秒**；响应头 `Head.Timestamp` 是服务端为当前玩家计算的游戏时间，单位为 **Unix 毫秒**。
- 标题和正文已按请求头语言回退（请求语言 → 基础语言 → 邮件默认语言 → 首条可用文案）；`FromName` 与 `Content` 可以为空。
- `CustomData` 是运营填写的原始 JSON 字符串（最多 64 KiB），由业务自行解析。
- 服务端排序：未领取优先 → 未读优先 → `Special=true` 优先 → `CreateAt` 新的优先。

---

## 3. 奖励入账规则（重要）

邮件服务只记录领取状态，不替玩家入账。**奖励由客户端入账，以邮件 ID 作为幂等键**（邮件 ID 全局唯一）：

1. 业务在玩家存档中维护“已入账邮件 ID”记录，并和道具数据在同一次保存中写入，保证“道具到账”和“已记录”同时成立。
2. 调 `ClaimAsync` 前，先把邮件 ID 记为“待对账”并保存（保存失败就不领取）。成功时用 `Data.Rewards` 入账，记录该邮件 ID、清掉待对账记录，然后保存。
3. 以下情况做一次**对账**：
   - `ClaimAsync` 失败，包括 21003（例如上次服务端已处理但回包丢失，重试时返回已领取）、超时、网络失败、5001 等结果未知的情况，以及调用本身抛出异常。对账是幂等的，失败时一律对账即可；此时已知邮件 ID，**按 ID 对账这一封**；
   - 调用 `ClaimAllAsync` 之后，无论成功与否、是否抛出异常。它的 `Rewards` 已按道具合并，无法对应到具体邮件，只用于展示本次领取结果；
   - 登录后首次打开邮箱时，用于补上“入账后、保存前退出”的情况。这次对账**完成并保存后**才算结束；登录或对账在途时关闭邮箱、请求失败或保存失败时保留待对账标记，下次打开邮箱再补跑。待对账标记和“操作进行中”标记要放在比邮箱界面活得久的地方（账号或会话层），按 UID 区分，否则重新打开邮箱时接不上上次的对账。**前提是同一账号同一时间只打开一个邮箱界面**：多个邮箱界面同时存在时，谁执行对账、关闭当前页面后由哪个页面接替，要业务自己协调，Demo 不覆盖这种情况。
4. 对账方法：
   - 单封（已知邮件 ID）：`GetDetailAsync(mailId)` 查这一封，`HasReward && Claimed` 且 ID 未记录时按其 `Rewards` 入账、记录并保存。不受列表 100 封上限影响。确认不需要入账（未领取、无奖励、21001 已删除、21002 已过期）时清掉待对账记录；查询或保存失败时保留，下次对账再按 ID 核对。
   - 整体（一键领取后、登录后、删除全部已读前）：`GetAllDetailsAsync(limit: 100)` 查询所有邮件的详情，对 `HasReward && Claimed` 且 ID 未记录的邮件按其 `Rewards` 入账并记录，最后统一保存。之后对列表里没有出现的待对账邮件逐封按 ID 核对，全部核对完才算对账完成。返回数达到 100 时只核对了前 100 封，见第 7 条。
   - 邮件投递后内容不再变化，查到的 `Rewards` 与领取时发放的一致。**保存失败**时对账不算完成，不要删除邮件，稍后再对账。
5. 领取和对账串行执行，不要并发。
6. 入账并保存之前**不要删除**这封邮件，删除后就查不到它的奖励。`DeleteReadAsync` 删除前先用 `GetDetailAsync(mailId)` 核对这一封：有奖励且已领取时先入账并保存，再删除；查询失败时不删除。`DeleteAllReadAsync` 会删除所有有效的已读邮件，范围可能超过本次查到的邮件，只在第 7 条确认已覆盖整个邮箱时由玩家主动触发。
7. `GetAllDetailsAsync` 单次最多返回 100 封，未领取的排在前面。`ClaimAllAsync` 的回包没有逐封邮件 ID，如果邮箱里的邮件可能超过 100 封，一键领取成功但排在前 100 封之外的邮件，要等它进入前 100 封后才能补入账；大邮箱建议逐封领取。对账返回的邮件数**少于** `limit` 时，说明整个邮箱都已核对，可以放行 `DeleteAllReadAsync`；返回数等于 `limit` 时，只证明达到了返回上限，后面可能还有未核对的已领取邮件，此时**不要**调用 `DeleteAllReadAsync`，改为逐封 `DeleteReadAsync`（每封删除前按第 6 条核对）。
8. 已领取邮件在服务端保留到过期（后台按投递后保留天数配置，默认 30 天）。过期后邮件和奖励都查不到，服务端不提供补发，按游戏常规处理为过期作废。已入账记录可以连同 `ExpireAt` 一起保存，过期后清理。
9. 首次接入时，接入前没有可领取的邮件，新老账号都从空的“已入账邮件 ID”开始。之后迁移存档或更换存档系统时，“已入账邮件 ID”要和道具一起迁移；无法迁移时，只能保证迁移后领取的邮件不重复入账。

---

## 4. 使用示例

> **前提：** 已完成登录；在 ConfigWindow「Kit 配置」中启用 `MailKitConfig` 并导出配置和内置指令表。

```csharp
var mail = Nova.Network.Kit<Mail>();

// 1. 刷新第一页摘要，并用 total_unread 刷新红点
var userInfo = new PbRealTimeUserInfo
{
    PlayerLevel = 15,
    TotalPayment = 199,          // 单位：分
    LastLoginAt = lastLoginSec,  // Unix 秒
    RegisterAt = registerSec,
};
var summaries = await mail.RefreshSummariesAsync(limit: 20, skip: 0, userInfo: userInfo);
if (summaries.IsSuccess)
{
    bool showRedDot = summaries.Data.TotalUnread > 0;
}

// 2. 打开一封邮件
var detail = await mail.GetDetailAsync(mailId);
if (detail.IsSuccess && !detail.Data.Mail.HasReward && !detail.Data.Mail.Read)
{
    await mail.MarkAsReadAsync(mailId);
}

// 3. 领取单封：只对有奖励且未领取的邮件显示领取按钮（无奖励邮件投递时即为已领取，领取会返回 21003）
//    成功时直接入账；失败或抛出异常一律按这封邮件的 ID 对账（含 21003 和结果未知）
if (detail.IsSuccess && detail.Data.Mail.HasReward && !detail.Data.Mail.Claimed
    && MarkPendingAndSave(mailId))      // 先记为待对账并保存，保存失败就不领取
{
    NetResponse<PbNetMailOperationResp> claim = null;
    try
    {
        claim = await mail.ClaimAsync(mailId);
    }
    catch (Exception)
    {
        // 请求可能已经到达服务端，按结果未知处理
    }
    if (claim != null && claim.IsSuccess)
    {
        GrantOnce(mailId, claim.Data.Rewards);   // 入账时同时清掉待对账记录
        if (!SaveGame())
        {
            // 保存失败：稍后按 ID 再对账，期间不要删除这封邮件
        }
    }
    else
    {
        await ReconcileMailAsync(mail, mailId);
    }
}

// 4. 一键领取：Rewards 只用于展示，入账以对账为准；抛出异常时同样对账
try
{
    var claimAll = await mail.ClaimAllAsync();
    if (claimAll.IsSuccess)
    {
        ShowRewardPopup(claimAll.Data.Rewards);
    }
}
catch (Exception)
{
    // 结果未知，交给下面的对账
}
ReconcileResult reconciled = await ReconcileAsync(mail);

// 5. 清理已读是独立操作：对账覆盖整个邮箱（返回数少于 limit）后由玩家主动触发；对账返回数达到 limit 时改为逐封 DeleteReadAsync
if (reconciled == ReconcileResult.Complete && playerConfirmedCleanup)
{
    var cleaned = await mail.DeleteAllReadAsync();
}

// 6. 操作后从第一页重新拉取
summaries = await mail.RefreshSummariesAsync(limit: 20, skip: 0, userInfo: userInfo);

// 整体对账：已领取但未记录的邮件补入账。
// Failed：请求失败或保存失败，稍后再对账，期间不要删除邮件；Partial：返回数达到上限，邮箱可能还有未核对的邮件，不能批量删除
enum ReconcileResult { Failed, Partial, Complete }

async UniTask<ReconcileResult> ReconcileAsync(Mail mail)
{
    const int limit = 100;
    NetResponse<PbNetMailListResp> list;
    try
    {
        list = await mail.GetAllDetailsAsync(limit: limit);
    }
    catch (Exception)
    {
        return ReconcileResult.Failed;
    }
    if (!list.IsSuccess)
    {
        return ReconcileResult.Failed;
    }
    foreach (PbMailItem item in list.Data.Mails)
    {
        if (item.HasReward && item.Claimed)
        {
            GrantOnce(item.Id, item.Rewards);              // 同时清掉待对账记录
        }
        else
        {
            playerSave.PendingMailIds.Remove(item.Id);     // 未领取或无奖励：不需要入账
        }
    }
    if (!SaveGame())
    {
        return ReconcileResult.Failed;
    }
    bool allResolved = true;
    foreach (string pendingId in playerSave.PendingMailIds.ToArray())   // 列表里没出现的待对账邮件逐封按 ID 核对
    {
        if (!await ReconcileMailAsync(mail, pendingId))
        {
            allResolved = false;                           // 记下失败，继续核对其余邮件
        }
    }
    if (!allResolved)
    {
        return ReconcileResult.Failed;
    }
    return list.Data.Mails.Count < limit ? ReconcileResult.Complete : ReconcileResult.Partial;
}

// 单封对账：已知邮件 ID 时按 ID 查这一封，不受 100 封上限影响。
// 失败时待对账记录留在存档里；整体对账结束后，对列表里没出现的待对账邮件也逐封调用这里
async UniTask<bool> ReconcileMailAsync(Mail mail, string mailId)
{
    NetResponse<PbNetMailDetailResp> one;
    try
    {
        one = await mail.GetDetailAsync(mailId);
    }
    catch (Exception)
    {
        return false;                                      // 待对账记录保留，下次再查
    }
    if (!one.IsSuccess)
    {
        if (one.ErrorCode == MailErrorCode.ErrMailNotFound || one.ErrorCode == MailErrorCode.ErrMailExpired)
        {
            return ClearPendingAndSave(mailId);   // 已删除或已过期，查不到奖励，不再跟踪
        }
        return false;
    }
    PbMailItem item = one.Data.Mail;
    if (item.HasReward && item.Claimed)
    {
        GrantOnce(item.Id, item.Rewards);
        return SaveGame();
    }
    return ClearPendingAndSave(mailId);           // 未领取或无奖励：不需要入账
}

// SaveGame()：把道具、已入账记录和待对账记录一次写入存档，成功返回 true
// MarkPendingAndSave / ClearPendingAndSave：在 playerSave.PendingMailIds 里加入 / 移除邮件 ID 后 SaveGame()。
// 即使内存里已经有（或已经没有）这个 ID 也要保存并检查结果：Nova.Persist 先更新缓存再写盘，缓存不能证明上次已经落盘。
// SaveGame 内部捕获存储异常并返回 false。
// 同一邮件 ID 只入账一次；已入账记录与道具写在同一份存档里
void GrantOnce(string mailId, IEnumerable<PbMailReward> rewards)
{
    playerSave.PendingMailIds.Remove(mailId);
    if (!playerSave.CreditedMailIds.Add(mailId))
    {
        return;
    }
    foreach (PbMailReward reward in rewards)
    {
        // 业务道具系统入账：reward.Id / reward.Count
    }
}
```

---

## 5. 内部约束

- **固定传输加密**：所有请求由 `NetService` 使用 `Nova.Config.AppConfigs.AppAesKey` 加密发送并解密响应；服务端要求目标 App 已配置 `aes_key`。
- **`Head` 自动填充**：所有入口内部调用 `NetBuilder.BuildHeader()` 填充请求头（App、UID、设备、语言、版本、平台），业务侧无需手动构建。请求头的语言决定邮件文案的语言，平台决定平台定向邮件。
- **先校验参数，再读配置**：参数不合法时直接返回 `PARAM_ERROR`；参数合法但缺少 `MailKitConfig` 时抛 `KitConfigMissingException`；传输或下层依赖异常继续向上传播。
- **无状态**：`Mail` 不缓存邮箱、红点或领取结果，也不对领取做防重入；业务层按第 3 节自行保证串行，并以邮件 ID 幂等入账。
- **错误日志**：请求失败时按错误码输出可读的 Warning 日志（含指令名），不影响返回值。
- **埋点**：`ClaimAsync`、`ClaimAllAsync`、`DeleteReadAsync`、`DeleteAllReadAsync` 在取得最终结果或抛出异常时，通过主框架 `ITrackPlugin` 各上报一次请求结果（`nova_gamemail_claim`、`nova_gamemail_claim_all`、`nova_gamemail_delete_read`、`nova_gamemail_delete_all_read`），字段含结果、错误码和耗时；直接调用 Kit 的项目也会上报。未安装统计插件时不上报，单个插件异常只记 Warning，不影响邮件操作。查询和标记已读不埋点。埋点只表示服务端请求结果，道具是否入账由业务在入账处自行记录。事件与字段登记在包内 [Tracks.xlsx](../Tracks/Tracks.xlsx) 的“打点表-GameMail”，SDK Inspector 的“打开打点表”会汇总显示。
- **依赖主框架公共网络编排层**：`NetService.SendAsync` / `NetBuilder.BuildHeader` / `NetResponse<T>` / `INetworkCmdRow` 均来自主框架包 `com.solotopia.nova.framework` 的 Network Kit 公共层。协议文件 [pb_net_mail.proto](../Protos/pb_net_mail.proto) 的字段号与服务端邮件协议保持一致。

---

## 6. 关联

- 同包：[MailKitConfig.md](./MailKitConfig.md) — 邮件 Kit 配置
- 同包：[MailErrorCode.md](./MailErrorCode.md) — 邮件业务错误码
