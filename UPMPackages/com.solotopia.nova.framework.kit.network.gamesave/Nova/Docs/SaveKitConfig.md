# SaveKitConfig

在配置中心的「Kit 配置」中启用 **Save 云存储** 并导出当前配置。云存档接口会使用包登记的内置网络指令。需要调整服务器或接口路径时，在 Network Inspector 打开 `NetworkCmdsBuiltin.xlsx`，修改对应行的 `HostKey` 或 `Path`，保存并导出内置表数据。

| 业务接口 | 固定指令名 | 公开只读属性 |
|---|---|---|
| `Save.GetAsync`、`Save.GetFullAsync` | `GameSaveGet` | `GetCmdName` |
| `Save.SetAsync`、`Save.SetFullAsync` | `GameSaveSet` | `SetCmdName` |

## 启用与兼容

`NovaFramework.Kit.Network.GameSave.Runtime.SaveKitConfig` 保留 `[Serializable]`、`IKitConfig`、公开无参构造器和 `DisplayName`。配置中心创建各坐标的配置实例，导出时按启用的类型筛选。

仍使用普通指令表时，请求沿用旧配置中保存的自定义名称。迁移前将项目专用的主机和路径填到同用途的标准指令行并导出。运行时加载内置表后，上述只读属性自动使用表中列出的包内名称。

## 云存档在请求前找不到配置

适用于 GameSave `0.2.1`。若 `KitConfigMissingException` 指向 `SaveKitConfig`，先看调用栈。读取走 `Save.ResolveGetCmdRow`，上传走 `Save.ResolveSetCmdRow`。两处在 `Nova.Config.GetKitConfig<SaveKitConfig>()` 返回空时抛错，此时尚未解析网络指令。

1. 核对报错时的平台、渠道和开发模式。在配置中心「Kit 配置」查看「Save 云存储」是否启用，目标组合是否有配置实例。
2. 若已启用，对照现有导出记录与启动记录。仅保存配置不会更新 `ConfigRuntime.asset`。若导出记录正确，再查调用时是否已加载对应运行配置。
3. 若调用已进入 `Nova.Network.ResolveNetCmdRow`，转查上表中的指令及旧名称兼容规则。若缺少记录，注明待核实的环节并停止。

只记录异常类型、失败步骤和版本。不要导出配置、请求远端、读取存档或粘贴账号与配置内容。升级或回退后，从实际加载版本的包内索引重新核对。

## 相关资料

[业务入口](Save.md) · [配置类型源码](../Scripts/Runtime/SaveKitConfig.cs) · [包内指令登记](../NetworkCmds.json)
