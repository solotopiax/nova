# GameMailDemo

示例使用 `DemoGameMailView` 演示 GameMail 的 9 个公开接口：先用 GameLogin 登录取得 UID，再刷新摘要、查看详情、标记已读、领取、删除。领取的奖励写入按 UID 保存的演示背包（Nova.Persist），以邮件 ID 防止重复入账，并演示回包丢失后的对账。[按钮实现](Scripts/Runtime/UIs/DemoGameMailView/DemoGameMailView.Methods.cs) · [入账与对账](Scripts/Runtime/UIs/DemoGameMailView/DemoGameMailView.Credit.cs)

示例会请求真实的测试服。领取、一键领取和删除会改变当前测试账号在服务端的邮箱状态，请只用测试账号操作。

## 安装与导入顺序

打开 **Nova → Open PlugPals**，在外网仓库按下列顺序安装。没有外网仓库访问权限时，向 Nova 框架组申请。

1. 主框架 `com.solotopia.nova.framework`（新工程按框架接入流程先装好）。
2. 「SDK」分类：TGA `com.solotopia.nova.framework.sdk.tga`。示例默认启用 TGA，由它把设备 ID 写入请求头。不装或不启用时请求头没有设备 ID，游客登录和填写 UID 登录都会返回 `10006`（device_id 不能为空）。要在不启用 TGA 的情况下运行，需要项目另外提供设备 ID。
3. 「业务核心」分类：GameLogin `com.solotopia.nova.framework.kit.network.gamelogin`。示例的登录按钮使用它的 `Login` 服务，不装时示例脚本无法编译。
4. 「业务核心」分类：GameMail `com.solotopia.nova.framework.kit.network.gamemail`。
5. 在 Unity Package Manager 的 GameMail 包页面，从 Samples 导入 `GameMailDemo`。导入目录形如 `Assets/Samples/Nova Framework - Kit - Network - GameMail/<版本>/GameMailDemo/`，下文的示例目录都指这里。
6. 新工程还没导入过 TextMeshPro 基础资源时，执行 **Window → TextMeshPro → Import TMP Essential Resources**，否则运行时 Console 会报缺少 TMP Essential Resources。

示例按 Framework `0.7.26`、GameLogin `0.2.2`、TGA `0.2.1` 验证。GameLogin 和 TGA 只是示例的依赖。GameMail 运行时包依赖主框架、`com.solotopia.unitask` 和 `com.solotopia.luban`，不依赖 GameLogin 和 TGA。

## 配置并导出

示例连接 Nova 框架组的测试应用 **NovaSamples**，默认配置坐标为 Android / Official / Debug。发布的示例会把下列字段替换成 `YOUR_...` 占位值，运行前需要填回：

| 位置 | 字段 | 取值 |
|---|---|---|
| Config 窗口 → 应用配置 | `AppID` | NovaSamples 的应用 ID，向 Nova 框架组索取 |
| Config 窗口 → 应用配置 | `AppAesKey` / `AppAesIV` | NovaSamples 的协议密钥，向 Nova 框架组索取 |
| Config 窗口 → SDK 配置 → TGA | `AppID` | NovaSamples 的 TGA 项目 ID，向 Nova 框架组索取 |

隐私配置的 AES-Key / AES-IV 是项目自己生成的本地密钥，不是上表的协议密钥，按框架文档 `Docs/Onboarding/PROJECT_STRUCTURE.md` 的 Sample 小节准备。

1. 打开 **Nova → Open Config**。新工程第一次打开时没有加载任何存档，在“编辑器存档文件”一栏点“选择”，选示例目录下的 `Editor/ConfigMaster.asset`。
2. 平台类型、渠道类型、开发模式选 Android / Official / Debug，与 Unity 当前 Build Target 一致。
3. 确认“Kit 配置”只勾了 Login 和 Mail，“SDK 配置”只勾了 TGA，再按上表填参数，点“保存”。如果提示检测到失效的 SDK / Kit 配置，选“清理（推荐）”后再保存。
4. 点“导出”，生成示例目录下的 `Configs/ConfigRuntime.asset`。

GameMail 的 8 条网络指令（`GameMailRefreshSummaries` 等）是内置指令，已写入本示例的 `Jsons/NetworkCmdsBuiltin.json`，不需要另配路由。需要重新导出时，在 Network Inspector 的内置指令表入口对本示例执行“数据和类型”导出。

## 运行

打开示例目录下的 `GameMailDemo.unity` 并运行，UID 留空点“登录”，再点“刷新摘要 + 未读数”。摘要成功（ErrorCode=0）就说明登录和邮件接口都已接通；邮箱为空时 `total=0`，也算成功。

留空登录按设备找账号，同一台设备每次得到同一个 UID，UID 显示在反馈区“登录成功，UID=…”这一行。

## 准备测试邮件（可选）

要验证邮件内容、领取和删除时，需要先给当前 UID 发邮件。邮件只能由运营后台发给指定 UID，示例本身不会生成邮件。

1. 在测试服运营后台为 NovaSamples 新建邮件配置，投递对象选“指定玩家”并填当前 UID，再配好奖励和投递时间窗口。后台地址和权限向服务端同学申请。
2. 回到示例点“刷新摘要”，邮件会在这次查询前投递到邮箱。

## 按钮与影响

| 按钮 | 接口 | 影响 |
|---|---|---|
| 登录 | `Kit<Login>().Async(uid, "", false)` | UID 留空按设备登录游客。填了与当前不同的 UID 时，先 `Clear()` 再登录，否则服务端返回 `10012`。登录成功后清空摘要缓存，再自动对账一次；上一个账号的领取、对账或删除还没返回时，等它结束后再对账。对账完成前关闭邮箱页，下次打开时按当前账号补跑 |
| 刷新摘要 | `RefreshSummariesAsync` | 会先投递符合条件的配置邮件，不是纯只读操作 |
| 查询所有邮件的详情 | `GetAllDetailsAsync` | 同上，返回正文和奖励 |
| 查看详情 | `GetDetailAsync` | 不改变已读状态 |
| 标记已读、批量已读 | `MarkAsReadAsync` | 把无奖励邮件标记为已读 |
| 领取奖励 | `ClaimAsync` | 服务端标记已领取。发请求前先把邮件 ID 记为待对账并保存；成功时按回包奖励写入演示背包；失败、抛出异常或结果未知时，用 `GetDetailAsync` 按这封邮件的 ID 对账，没核对成功的留在待对账记录里，下次对账再查。摘要显示没有奖励的邮件不发请求，提示改用标记已读 |
| 一键领取 | `ClaimAllAsync` | 回包奖励按道具合并，只用于展示；无论成功、失败还是抛出异常，入账都以随后的对账为准 |
| 删除已读 | `DeleteReadAsync` | 先用 `GetDetailAsync` 核对这一封，已领取未入账的先补入账，再从服务端永久删除；奖励未领取或查询失败时不删除 |
| 删除全部已读 | `DeleteAllReadAsync` | 先对账，再从服务端永久删除全部已读邮件；对账返回 100 封（邮箱可能还有未核对的邮件）时不删除，改用单封删除 |
| 模拟丢包 | 无 | 调试开关。领取请求照常发出，客户端丢弃回包，用来验证对账能补上奖励 |

邮件 ID 输入框留空时，默认操作当前账号最近一次摘要的第一封。切换账号或关闭页面后，这份缓存失效，之前发出的请求回包也会被丢弃。

演示背包通过 `Nova.Persist` 的 FileFragment 保存，分类为 `NovaGameMailDemo`，条目为 `Inventory.<UID>`，记录道具数量、已入账的邮件 ID 和待对账的邮件 ID；保存失败时示例不会删除邮件。清掉这个条目只清空本机的演示背包，不影响服务端邮件。

## 相关文档

接口、错误码和入账规则以已安装的 GameMail 包内 `Nova/Docs/Mail.md`、`Nova/Docs/MailErrorCode.md` 为准。
