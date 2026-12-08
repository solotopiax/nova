# BindKitConfig

在配置中心的「Kit 配置」中启用 **Bind 账号绑定** 并导出当前配置。账号绑定接口会使用包登记的内置网络指令。需要调整服务器或接口路径时，在 Network Inspector 打开 `NetworkCmdsBuiltin.xlsx`，修改对应行的 `HostKey` 或 `Path`，保存并导出内置表数据。

| 业务接口 | 固定指令名 | 公开只读属性 |
|---|---|---|
| `Bind.BindAsync` | `GameAccountBind` | `BindCmdName` |
| `Bind.QueryBindingAsync` | `GameAccountBindingQuery` | `BindingQueryCmdName` |
| `Bind.QueryConflictAsync` | `GameAccountBindConflict` | `BindConflictCmdName` |
| `Bind.ResolveAsync` | `GameAccountBindResolve` | `BindResolveCmdName` |

## 启用与兼容

`NovaFramework.Kit.Network.GameBind.Runtime.BindKitConfig` 保留 `[Serializable]`、`IKitConfig`、公开无参构造器和 `DisplayName`。配置中心创建各坐标的配置实例，导出时按启用的类型筛选。运行时通过 `Nova.Config.GetKitConfig<BindKitConfig>()` 取当前配置；未启用或未导出时，业务入口继续抛出 `KitConfigMissingException`。

仍使用普通指令表时，请求沿用旧配置中保存的自定义名称。迁移前将项目专用的主机和路径填到同用途的标准指令行并导出。运行时加载内置表后，上述只读属性自动使用表中列出的包内名称。

[业务入口](Bind.md) · [配置类型源码](../Scripts/Runtime/BindKitConfig.cs) · [包内指令登记](../NetworkCmds.json)
