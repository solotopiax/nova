# LocalizationSettings

`LocalizationSettings` 是 `LocalizationComponent` 持有的序列化设置对象。

它管理的是“本地化数据源怎么组织”，而不是运行时语言切换本身。

## 什么时候先看这页

优先看这页的场景：

- 你要确认文本和字体数据源分别怎么配置。
- 你要排查为什么某个 Excel 没进入本地化构建链。
- 你要看 `LocalizationComponent` 是怎样把 Inspector 配置传给 Manager 的。

## 结构定位

### 1. `LocalizationSettings`

它保存三类设置：

- 模块统一数据格式 `DataFormat`，默认 `Json`，可选 `Binary`
- 保存文本数据单元列表 `TextUnitsSettings`
- 保存字体数据单元列表 `FontUnitsSettings`

在 Editor 下还会额外记录：

- `TextSourceDirPath`
- `FontSourceDirPath`

### 2. `LocalizationTextUnitSetting`

文本单元的固定规则是：

- `DataTableMode.Map`
- `IndexField = "Name"`
- Editor 下 `GetLubanInputPath()` 使用 `_temp/` 前缀

这说明文本本地化表按键名聚合，适合切语言后重建整表。

### 3. `LocalizationFontUnitSetting`

字体单元的固定规则是：

- `DataTableMode.List`
- 不使用索引字段

这符合“一个语言对应多条字体配置”的读取方式。

## 调用方可依赖的边界

- 这层负责描述数据源组织方式，不负责语言解析或文本切换。
- `LocalizationComponent.Start()` 会把 `DataFormat` 和两组单元列表传入 `LocalizationManagerConfig`。

## 风险点 / 易错点

- 文本单元和字体单元是两条不同的数据链，不要把它们当成同一张表的两种视图。
- 文本单元固定走 `Map` 模式；如果底层生成链改成别的模式，会直接影响文本查找与扁平化逻辑。
- Editor 下的数据源目录字段只服务编辑期，不是运行时加载地址。
- 文本、字体和支持语言列表必须保持相同格式，路径后缀分别使用 `.json` 或 `.bytes`。

## 继续阅读

关键源码：

- [LocalizationSettings.cs](../../../../Scripts/Runtime/Modules/Localization/Managers/Definitions/LocalizationSettings.cs)

相关文档：

- [LocalizationComponent.md](LocalizationComponent.md)
- [LocalizationManagerConfig.md](LocalizationManagerConfig.md)
- [LocalizationManager.md](LocalizationManager.md)

## 导出与运行时边界

IDataTableSettings 的 SourceDirPath/Units 只暴露文本源目录和 TextUnitsSettings 原列表；字体列表另有入口，不包含在该接口视图中。文本 GetLubanInputPath 取 SourcePath 的文件名拼 `_temp/`，不保留原目录；同名源文件的组织须由正式导出配置处理。这里的设置与 getter 不执行导出、加载或生成校验。

正式链应分别核对文本/字体/SupportedLanguages 表源、导出格式及访问代码，再确认 Config.Namespace 中三个 Tables 或 Binary Binding 与运行时地址一致。首次接入或重建预加载时，在第一次 Play 前使用[本地化首启检查](../../../Editor/EditorUtil/EditorUtil.Build/EditorUtil.Build.md#本地化首启检查)定位缺少的数据文件、生成脚本或已编译类型。数据表导出成功只证明配置数据，字体与可选材质还须作为有效资源部署，TMP 字体覆盖、RTL 字形、实际字号及显示仍需在目标 UI/Player 验证。
