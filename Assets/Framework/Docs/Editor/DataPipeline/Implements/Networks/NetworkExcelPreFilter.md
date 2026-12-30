# NetworkExcelPreFilter

**类签名**：`internal static class NetworkExcelPreFilter`

**命名空间**：`NovaFramework.Editor`

`NetworkExcelPreFilter` 把 Network 专用 Excel 转成 Luban 当前约定的 `_temp` CSV 输入。HostKeys 与 NetCmds 使用不同规则，不能当作通用表格预处理。

## HostKeys 规则

每个有效 Sheet 都必须严格使用以下名称之一：

```text
xxxxx-Debug
xxxxx-Release
```

相同 `xxxxx` 的 Debug 与 Release 必须同时存在。导出器从当前已导出的 `ConfigRuntimeSO.DevelopMode` 取得模式，预处理器只选择对应 Sheet，并在临时 CSV 名中去掉模式后缀：

```text
NetworkHostKeys-Debug   --DevelopMode.Debug-->   _temp/NetworkHostKeys/NetworkHostKeys.csv
NetworkHostKeys-Release --DevelopMode.Release--> _temp/NetworkHostKeys/NetworkHostKeys.csv
```

所有工作簿完成命名与配对校验后才开始写 `_temp`。任一工作簿缺少配对、没有基础名或存在无模式后缀的有效 Sheet，整次导出都会终止。

### HostKey 字段输入约束

- `RegionType` 位于 `Value` 前面，有效行必填。通用行填 `Default`。专用行复用相同的 `Name`，填写 `RU` 或 `RU, KZ` 等两位国家码。每页同名的通用行最多一条，每个国家最多匹配一条。不能混填 `Default` 和国家码。`Name` 不得含保留标记 `@nova:`。
- `Value` 表示主域名，列必须存在且有效数据行必须填写。缺列时在写 `_temp` 前报告工作簿、Sheet 与表头行。
- `FallbackValue` 留空表示没有备用。多个完整地址按尝试顺序填写，例如 `https://alt1.example.com, https://alt2.example.com`。国家码和备用地址都用英文逗号分隔，逗号后可加空格。旧表的备用地址仍可用竖线分隔。
- 旧表没有区域列时按通用行读取，缺少备用列时仍校验主域名。只要声明了区域列就不能留空。
- 非空地址必须是有效的 HTTP 或 HTTPS 绝对地址，首尾不能有空格，末尾不能有斜杠。
- 主、备用域名同时填写时，必须使用相同协议。

[Templates/NetworkHostKeysTemplate.xlsx](../../../../../Templates/NetworkHostKeysTemplate.xlsx) 的 Debug/Release 两个 Sheet 的第 4 行均提供区域和备用地址的填写批注。模板行区域默认为 `Default`，备用地址默认为空。`XXXXX` 是模板占位符，使用前必须将主域名替换为实际 HTTP(S) 地址。编辑器会为场景已登记的标准项目源表更新列序、通用行和批注，详见[设置区域专用域名和多个备用地址](../../../Inspectors/NetworkComponentInspector/NetworkComponentInspector.md#设置区域专用域名和多个备用地址)。模板本身没有项目导出配置；复制为项目正式表源并接入 `HostKeySettings` 后，才执行正式导出与运行时验证。

## NetCmds 规则

普通 NetCmd 表沿用自身的 Sheet 名称和字段。启用内置表时，`NetworkCmdsBuiltin.xlsx` 的主表单独投影到 `_temp/NetworkCmdsBuiltin/NetworkCmdsBuiltin.csv`。不同单元各自保留正式数据和表类型，普通指令表只剩四行有效表头时导出空集合。内置指令之间、内置指令与已登记的项目指令之间按忽略大小写的 `Name` 判重。不同项目表之间仍可通过表名和指令名组成的复合键区分同名指令。末页 `#项目覆盖` 保存项目字段覆盖及对应默认值，导出时跳过该页。

Framework 与提供内置指令的每个扩展包分别在包根目录的 `Nova/NetworkCmds.json` 声明默认值。包名取自该包的 `package.json`。消费项目只读取 Unity 当前已解析的包；磁盘上另存的包目录不会使指令生效。每条指令在 `commands` 数组中提供稳定的 `Name` 和四项文本 `Desc`、`Way`、`HostKey`、`Path`。例如 [Framework 的默认指令](../../../../../Nova/NetworkCmds.json) 声明了 `AppCustomConfig`；项目中的修改保存于工作簿，包升级时可以逐字段保留。

旧表迁移还会读取随包的[未安装包指令索引](../../../../../Nova/NetworkCmdsMigrationIndex.json)，以包名、指令名及四个默认字段识别历史行和项目改值。索引由框架维护者从各包声明生成。日常组装和导出只采用当前已安装包提供的有效行。

`Path` 可以为空；非空时必须以 `/` 开头。这样 HostKey 基础地址与 Path 可以直接且唯一地拼接。

## 内部入口

```csharp
internal static void FilterHostKeys(string sourceDirPath, string tempDirPath, DevelopMode mode);
internal static void FilterNetCmds(NetCmdSettings settings, string tempDirPath, string builtinPath);
```

`FilterHostKeyFile`、`FilterNetCmdFile` 及可替换 reader/writer 的重载仅用于内部投影和定向测试。

## 职责边界

- 负责 Network Sheet 命名、配对、模式选择和 `_temp` 输入生成。
- 不读取 ConfigRuntime；DevelopMode 由 `NetworkExporter` 提供。
- 不调用 Luban，也不替换正式数据/C# 产物。
- `_temp` 位于对应 Network Excel 源目录下，只在单次导出期间存在。

## 关联文档

- [NetworkExporter.md](NetworkExporter.md)
- [DataPipeline.md](../../DataPipeline.md)
- [NetworkSettings.md](../../../../Runtime/Modules/Network/Definitions/NetworkSettings.md)

## 发现与字段解析的精度

普通表按源目录递归发现，排除 `_temp`、`_configs` 和 Excel 锁文件。内置表按实际配置的工作簿位置读取一次，单独指定目录时也能导出。其他改名的备份工作簿仍可能被发现，备份文件应放在源目录外。临时目录根据工作簿名建立。

第 2 行按字段名精确匹配。新版域名表声明 Name、RegionType 和 Value，跳过空标识和首格以 # 开头的注释行。两个环境均在写入临时输入前校验。NetCmd 缺 Path 列时跳过该校验，空 Path 合法。

区域列只在源表中使用。标准 JSON 和 Binary 仍逐行写入 `Name / Value / FallbackValue`。通用行保留原名和首个备用，国家专用行用 `名称@nova:RU` 这样的内部键，第二个起的备用按 `行键@nova:backup:2` 依次存储。不要在业务指令中引用内部键。旧客户端仍按原名取得通用行，兼容旧客户端时应保留该行。生成表遍历会看到额外记录，按当前地区发请求应使用 Network 路由。
