# VoucherStoreConfig

在 ConfigMaster 的 `IAPPluginConfig.StoreConfigs` 中添加 Voucher 配置，按需设置以下开关。保存并导出当前平台 Runtime 后，在下次商店初始化时生效。运行中可通过 `IAPPlugin.SetStoreEnabled` 启停商店，持久配置仍由 ConfigMaster 管理。

| 设置 | 默认值 | 作用 |
|---|---|---|
| `Enabled` | 开 | 启用礼券商店 |
| 允许测试发放（`TestGrantEnabled`） | 关 | 允许已登录账号请求发放测试礼券或赠币。服务端仍须验证环境及权限 |

刷新 Network Inspector 的「指令表格导出」，在 `NetworkCmdsBuiltin.xlsx` 核对下表指令的主机键及路径，导出指令数据和类型。原有只读属性仍可读取这些固定名称。[包内默认指令](../NetworkCmds.json)

| 只读属性 | 固定指令名 | 用途 |
|---|---|---|
| `GetVoucherListCmdName` | `ThirdGetVoucherInfo` | 查询礼券及赠币钱包 |
| `DeductVoucherCmdName` | `ThirdGiftVoucherDeduct` | 提交幂等扣减 |
| `TestGrantVoucherCmdName` | `ThirdGiftVoucherTestGrant` | 发放测试礼券及赠币 |

升级旧配置时，原测试发放指令已填写会自动开启「允许测试发放」，原值为空则保持关闭。仍使用普通表时，有自定义名称的钱包、扣减和测试发放请求沿用原路由。加载内置表后使用上表的固定名称。曾填写自定义别名的项目，应将原路由的主机键、路径等差异迁到相应用途的内置行，再导出。

已登录的账号在测试发放关闭时调用 `IIAPVoucherTestCapable.TestGrantAsync` 会立即收到 `TestGrantUnavailable`。钱包地址无法解析时刷新返回 `NetworkError`。扣减地址无法解析时，支付可能返回 `TransactionPending` 并保留已创建的原单，修复路由后恢复原单。[服务端契约](VoucherStore.md#5-服务端契约)
