# Nova Framework - Kit - Network - GameMail

> 包名：`com.solotopia.nova.framework.kit.network.gamemail`
> 当前版本：`0.0.1`

游戏邮件业务网络模块，封装邮箱摘要、详情、已读、领取与删除协议及类型。

## 安装

正式发布后，在 Unity 打开 **Nova → Open PlugPals**，在 **全部** 页签搜索 `com.solotopia.nova.framework.kit.network.gamemail`，点击外网仓库中 GameMail 的 **安装**。

也可在 Unity Package Manager 选择 **Install package from disk**，打开 GameMail 的 `package.json`；或在 `Packages/manifest.json` 中添加：

```json
"dependencies": {
  "com.solotopia.nova.framework.kit.network.gamemail": "0.0.1"
}
```

项目需配置 Nova 公共 UPM 注册表 `https://upm.solotopiax.com`（作用域 `com.solotopia`），UPM 会自动解析依赖。本包依赖 Nova Framework `0.7.27`、UniTask `10.0.7` 和 Luban `10.1.1`，不依赖 GameLogin；调用邮件接口前须由宿主完成登录。Framework `0.7.27` 提供本包对应的完整配置接入说明。

> **示例前置依赖**：导入 `GameMailDemo` 前须安装 `com.solotopia.nova.framework.kit.network.gamelogin`（登录按钮使用其 `Login` 服务，缺少时示例脚本编译失败）和 `com.solotopia.nova.framework.sdk.tga`（示例默认启用，由它把设备 ID 写入请求头，缺少时游客登录返回 `10006`）。
>
> 这两个依赖仅存在于**示例工程**层面；`gamemail` 运行时包本身不依赖它们。

## 示例

`GameMailDemo` 的操作顺序：登录 → 刷新摘要（查看未读数）→ 选择邮件查看详情 → 标记已读 / 领取 / 删除已读。邮件 ID 输入框留空时，默认操作最近一次摘要列表的第一封。示例会发起真实请求：领取、一键领取和删除会改变测试账号的服务端邮箱状态。领取的奖励写入按 UID 通过 Nova.Persist 保存的演示背包，以邮件 ID 防重复入账，并提供“模拟丢包”开关演示回包丢失后的对账。测试邮件需要先在运营后台给当前 UID 发送。

导入顺序、测试应用参数、ConfigMaster 导出和各按钮的影响见示例目录内的 `README.md`。

## 维护

公开 API 与配置入口见 [Nova/Docs/INDEX.md](./Nova/Docs/INDEX.md)。

变更记录见 [CHANGELOG.md](./CHANGELOG.md)。每次发版必须在 CHANGELOG 中追加对应版本节，否则发布脚本会中断。
