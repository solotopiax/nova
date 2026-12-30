# NetworkSettings

**类签名**：`[Serializable] public class NetworkSettings`
**命名空间**：`NovaFramework.Runtime`

网络设置，包含域名表（HostKey）和指令表（NetCmd）两套独立 Luban 构建单元。`NetworkComponent` 持有单个 `NetworkSettings` 实例，通过同一份域名表的「区域类型」列为不同国家配置地址。配置方式见[区域专用域名和多个备用地址](../../../../Editor/Inspectors/NetworkComponentInspector/NetworkComponentInspector.md#设置区域专用域名和多个备用地址)。命名空间由 `IConfigManager.Namespace` 统一提供，不在此类存储。

---

## §2 文件表

| 文件 | 类 | 说明 |
|------|----|------|
| [Runtime/Modules/Network/Definitions/NetworkSettings.cs](../../../../../Scripts/Runtime/Modules/Network/Definitions/NetworkSettings.cs) | `NetworkSettings` | 顶层容器（持有 HostKeySettings + NetCmdSettings） |
| [Runtime/Modules/Network/Definitions/NetworkSettings.cs](../../../../../Scripts/Runtime/Modules/Network/Definitions/NetworkSettings.cs) | `HostKeySettings` | 域名表设置，实现 `IDataTableSettings` |
| [Runtime/Modules/Network/Definitions/NetworkSettings.cs](../../../../../Scripts/Runtime/Modules/Network/Definitions/NetworkSettings.cs) | `HostKeyUnitSetting` | 单个域名表单元设置，继承 `DataTableUnitSettingBase` |
| [Runtime/Modules/Network/Definitions/NetworkSettings.cs](../../../../../Scripts/Runtime/Modules/Network/Definitions/NetworkSettings.cs) | `NetCmdSettings` | 指令表设置，实现 `IDataTableSettings` |
| [Runtime/Modules/Network/Definitions/NetworkSettings.cs](../../../../../Scripts/Runtime/Modules/Network/Definitions/NetworkSettings.cs) | `NetCmdUnitSetting` | 单个指令表单元设置，继承 `DataTableUnitSettingBase` |

---

## §3 继承关系

```
NetworkSettings（[Serializable] class，无继承）
  ├── HostKeySettings : IDataTableSettings
  │     └── List<HostKeyUnitSetting : DataTableUnitSettingBase> HostKeyUnits
  └── NetCmdSettings : IDataTableSettings
        └── List<NetCmdUnitSetting : DataTableUnitSettingBase> NetCmdUnits
```

---

## §4 关键字段表

### NetworkSettings

| 字段 | 类型 | 说明 |
|---|---|---|
| `DataFormat` | `LubanDataFormat` | HostKey 与 NetCmd 共用的表格数据格式，默认 `Json` |
| `HostKeySettings` | `HostKeySettings` | 域名表设置（单套单元列表） |
| `NetCmdSettings` | `NetCmdSettings` | 指令表设置（单套单元列表） |

> `Namespace` 字段已移除，运行时通过 `FrameworkManagersGroup.GetManager<IConfigManager>()?.Namespace` 现取。

### HostKeySettings（`IDataTableSettings` 实现）

**仅 Editor 可见（`#if UNITY_EDITOR`）**

| 字段 | 类型 | 默认值 | 说明 |
|---|---|---|---|
| `SourceDirPath` | `string` | `null` | 数据源目录路径；`IDataTableSettings.SourceDirPath` 返回 `SourceDirPath ?? ""` |
| `DatasExportPath` | `string` | `null` | Luban 数据导出目录 |
| `ClassesExportPath` | `string` | `null` | Luban 类型代码导出目录 |

**运行时可见**

| 字段 | 类型 | 默认值 | 说明 |
|---|---|---|---|
| `HostKeyUnits` | `List<HostKeyUnitSetting>` | `new List<>()` | 域名表单元设置列表；`IDataTableSettings.Units` 返回此列表 |

### HostKeyUnitSetting（继承 `DataTableUnitSettingBase`）

**仅 Editor 可见（`#if UNITY_EDITOR`）**

| 字段 | 类型 | 说明 |
|---|---|---|
| `SourcePath` | `string` | 相对域名表目录的数据源文件相对路径 |
| `DatasExportPath` | `string` | 该单元数据导出目录 |
| `ClassesExportPath` | `string` | 该单元类型代码导出目录 |

**运行时可见**

| 字段 | 类型 | 说明 |
|---|---|---|
| `AssetLocation` | `string` | 域名表资源的 Asset 地址 |

以上字段均由 `DataTableUnitSettingBase` 统一声明。`AssetLocation` 是 Player 运行时字段；前一表格中的字段仅用于编辑器导出。

**接口固定值**

| 接口属性 | 值 | 说明 |
|---|---|---|
| `IDataTableUnitSetting.Mode` | `DataTableMode.Map` | Map 模式，以 "Name" 为主键 |
| `IDataTableUnitSetting.IndexField` | `"Name"` | 主键字段 |
| `IDataTableUnitSetting.LubanInputPath` | `"_temp/" + FileName` | Luban 输入临时路径 |

### NetCmdSettings / NetCmdUnitSetting

`NetCmdSettings` 的源目录、数据与类型导出路径、`NetCmdUnits` 列表和单元字段与 HostKey 对应。另外，编辑器字段 `BuiltinSourceDirPath` 可指定内置指令工作簿的目录。留空时沿用普通指令源目录。如果已指定内置目录、已有该工作簿，或已在列表中登记内置表单元，导出时都会刷新内置表。三项均未配置的旧工程沿用普通表导出。

内置表在 `NetCmdUnits` 中独立登记，使用自己的数据路径和 `AssetLocation`。Sample 中普通表、内置表的资源地址分别为 `NetworkCmds` 和 `NetworkCmdsBuiltin`。运行时依照已有单元列表加载两份资源，然后将两张表的有效行加入按指令名称查询的索引。项目组调整包内置指令的入口见 [Network Inspector 使用说明](../../../../Editor/Inspectors/NetworkComponentInspector/NetworkComponentInspector.md#使用内置网络指令)。

---

## §5 完整公开 API

```csharp
// NetworkSettings（数据容器，无方法）
public HostKeySettings HostKeySettings;
public NetCmdSettings NetCmdSettings;
public LubanDataFormat DataFormat = LubanDataFormat.Json;

// HostKeySettings 接口实现（IDataTableSettings）
string IDataTableSettings.SourceDirPath          // #if UNITY_EDITOR，返回 SourceDirPath ?? ""
IReadOnlyList<IDataTableUnitSetting> IDataTableSettings.Units   // → HostKeyUnits

// HostKeyUnitSetting 接口实现（IDataTableUnitSetting）
string IDataTableUnitSetting.SourcePath          // #if UNITY_EDITOR
string IDataTableUnitSetting.DatasExportPath     // #if UNITY_EDITOR
string IDataTableUnitSetting.ClassesExportPath   // #if UNITY_EDITOR
string IDataTableUnitSetting.LubanInputPath      // #if UNITY_EDITOR，"_temp/" + Path.GetFileNameWithoutExtension(SourcePath)
string IDataTableUnitSetting.AssetLocation
DataTableMode IDataTableUnitSetting.Mode         // 固定 Map
string IDataTableUnitSetting.IndexField          // 固定 "Name"
```

Excel Sheet 结构由 Network 导出器预过滤后交给 Pipeline 扫描，并保存在本次 Editor-only schema manifest 快照中；不进入该 Runtime 接口或单元序列化字段。

Units 返回原列表的只读接口，并非复制或冻结；字段为 null 时每次返回新的空列表，不写回字段。Map/Name 是接口固定元数据，不验证表中 Name 真实存在或唯一；LubanInputPath 只去目录和扩展名，同名源文件仍可能撞临时名，getter 不核文件存在。

HostKey 与 NetCmd 必须使用同一个 `DataFormat`。JSON 产物使用 `.json`，Binary 产物使用 `.bytes`；发布选中格式时会在同一事务中删除同名反格式文件及其 `.meta`。

---

## §8 命名空间获取

Network 模块不持有 `Namespace` 字段。`NetworkManager.BuildTablesFromCache` 在 Load 阶段通过以下方式现取：

```csharp
IConfigManager configManager = FrameworkManagersGroup.GetManager<IConfigManager>();
if (configManager == null) return false;
string namespace_ = configManager.Namespace;
```

含 null 保护：ConfigManager 未注册时 return false。

---

## §11 使用示例

```csharp
// NetworkComponent.Start() 中直接取单套单元列表传给 NetworkManagerConfig
m_NetworkManager.Initialize(new NetworkManagerConfig
{
    HostKeyUnitSettings = m_Settings.HostKeySettings.HostKeyUnits,
    NetCmdUnitSettings  = m_Settings.NetCmdSettings.NetCmdUnits
});

// Load 阶段 NetworkManager 内部现取 IConfigManager.Namespace
IConfigManager cm = FrameworkManagersGroup.GetManager<IConfigManager>();
string ns = cm?.Namespace;
```

---

## §13 关联文档

- [NetworkComponent.md](../NetworkComponent.md)
- [NetworkManagerConfig.md](../NetworkManager/Definitions/NetworkManagerConfig.md)
- [IDataTableSettings.md](../../../Core/Table/IDataTableSettings.md)
- [IDataTableUnitSetting.md](../../../Core/Table/IDataTableUnitSetting.md)
- [NetworkExcelPreFilter.md](../../../../Editor/DataPipeline/Implements/Networks/NetworkExcelPreFilter.md)
