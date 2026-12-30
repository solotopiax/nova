# NetworkComponentInspector

类签名： [CustomEditor(typeof(NetworkComponent))] internal sealed partial class NetworkComponentInspector : BaseComponentInspector  
命名空间： NovaFramework.Editor  
目标组件： NovaFramework.Runtime.NetworkComponent

Network 组件的 Inspector。它提供三个管理器实现类选择器、HostKey / NetCmd 导出、Proto 协议管理，以及 HTTP 和 WebSocket 设置。

## 文件表

| 文件 | 说明 |
|---|---|
| [NetworkComponentInspector.cs](../../../../Scripts/Editor/Inspectors/NetworkComponentInspector/NetworkComponentInspector.cs) | OnEnable 属性绑定、OnDisable 清理 FileWatcher、OnInspectorGUI 绘制调度 |
| [NetworkComponentInspector.Visitors.cs](../../../../Scripts/Editor/Inspectors/NetworkComponentInspector/NetworkComponentInspector.Visitors.cs) | SerializedProperty、类型名列表、导出与 FileWatcher 状态 |
| [NetworkComponentInspector.Methods.cs](../../../../Scripts/Editor/Inspectors/NetworkComponentInspector/NetworkComponentInspector.Methods.cs) | 管理器选择、表格导出、Proto、HTTP 和 WebSocket 绘制方法 |
| [NetworkCmdMigrationPrompt.cs](../../../../Scripts/Editor/Inspectors/NetworkComponentInspector/NetworkCmdMigrationPrompt.cs) | 查找场景中登记的域名表，并单独判断是否提示迁移旧指令表 |
| [NetworkHostKeyWorkbookUpgrade.cs](../../../../Scripts/Editor/DataPipeline/Implements/Networks/NetworkHostKeyWorkbookUpgrade.cs) | 自动补齐域名工作簿缺列，保留已有值和额外工作页 |

## 关键绑定

| 字段 | 类型 | 说明 |
|---|---|---|
| m_CurNetworkManagerTypeName | SerializedProperty | Network 管理器实现类选择 |
| m_CurHttpManagerTypeName | SerializedProperty | HTTP 管理器实现类选择 |
| m_CurWebSocketManagerTypeName | SerializedProperty | WebSocket 管理器实现类选择 |
| m_NetworkManagerTypeNames | List<string> | INetworkManager 实现类名列表 |
| m_HttpManagerTypeNames | List<string> | IHttpManager 实现类名列表 |
| m_WebSocketManagerTypeNames | List<string> | IWebSocketManager 实现类名列表 |
| m_Settings | SerializedProperty | NetworkSettings 配置对象 |
| m_HttpSettings | SerializedProperty | UWR 埋点、业务主备策略与 HTTP 请求超时配置 |
| m_WebSocketSettings | SerializedProperty | WebSocket 配置对象 |
| m_ProtoSettings | SerializedProperty | ProtoSettings 配置对象 |

HostKey 和 NetCmd 各自维护源目录、UnitSetting 列表、文件树折叠状态与 _configs 目录 FileWatcher。OnDisable 必须注销两个 FileWatcher，避免已销毁 Inspector 的回调继续执行。

## 绘制顺序

~~~text
OnInspectorGUI()
  ├─ DrawManagerSelectors()
  ├─ DrawDataFormat()
  ├─ DrawHostKeyExport()
  ├─ DrawNetCmdExport()
  ├─ DrawProtoManagement()
  ├─ DrawHttpSettings()
  ├─ DrawWebSocketSettings()
  └─ FinalRefreshInspectorGUI()
~~~

管理器区域只显示 Network、HTTP 与 WebSocket 三个类型选择器。类型列表来自对应接口的实现类型缓存。

## HTTP 设置

HTTP Foldout 按顺序展示“启用 UWR 网络埋点”、“业务请求优先最近成功域名”、“业务主备候选轮数”、“业务请求重试次数”、“业务请求超时时间（秒）”和“启动时GM配置请求超时时间（秒）”。默认分别为 `true`、`true`、`1`、`1`、`60` 和 `5`。同组标签按最长文案加当前缩进及留白计算统一宽度，每个配置项下方都有独立的简短 HelpBox。

业务请求超时和启动 GM 请求超时均按每个物理请求分别计时；主备切换与重试的每次发送都获得完整的独立时限。启动项 HelpBox 仅说明“单次启动 GM 配置请求的超时时间；主备请求分别计时。”，整轮总耗时可能超过该值。独立手动刷新及其他业务请求仍使用业务请求超时；并发刷新合流时沿用先发起请求的设置，详见 [ConfigComponent](../../../Runtime/Modules/Config/ConfigComponent.md)。修改后在下一次初始化生效。

普通 HTTP API 只使用调用方给出的 URL；该 HelpBox 描述的是 HostKey + NetCmd 业务路由，不为单 URL 请求自动增加备用地址。

## HostKey、NetCmd 与 Proto 导出

HostKey / NetCmd 区共享数据格式选项。导出时由 NetworkExporter 使用暂存目录完成数据与 C# 验证，再经 OutputApplier 发布正式产物；切换标准 JSON / Binary 格式会同步单元后缀并清理同名反格式产物。

### 设置区域专用域名和多个备用地址

在 `NetworkComponent` 的「域名表格导出」中打开域名表。每个环境各有一页，`-Debug` 和 `-Release` 分别维护。要为部分国家指定专线，保留原来的通用行，再新增同名行，在「区域类型」填两位国家码。表格示例中的地址仅演示格式，请换成项目的实际地址。

| 标识 `Name` | 区域类型 `RegionType` | 主域名 `Value` | 备用域名 `FallbackValue` |
|---|---|---|---|
| GameServer | `Default` | `https://api.example.com` | `https://alt.example.com` |
| GameServer | `RU, KZ` | `https://group.example.com` | `https://alt1.example.com, https://alt2.example.com` |
| GameServer | `AM` | `https://am.example.com` | |

- 区域类型必填，默认填 `Default`。国家未知或未匹配专线时使用这条通用行。专线填两位国家码，同一标识下每个国家只能出现一次，不能把 `Default` 和国家码写在一起。命中专线后只尝试该行的主备地址。
- 国家码和备用地址都用英文逗号分隔，逗号后可加空格。第 4 行「区域类型」和「备用域名」的批注中有填写示例。
- 备用域名可留空。请按尝试顺序填写完整 HTTP(S) 地址，同一行协议一致，末尾不加 `/`。开启「业务请求优先最近成功域名」时，仍在当前行的最近成功地址会优先尝试，剩余地址按原顺序去重尝试。
- 保存并关闭工作簿，点击「导出所有域名表数据和类型」。旧客户端按原名称取得通用行的主地址和第一个备用地址。要兼容旧客户端，请保留 `Default` 行。新客户端也能读取原有的单备用配置。

**旧工程自动升级**　更新 Framework 后，Unity 编辑器会检查已打开的项目场景和构建设置中第一个启用的入口场景。其他场景在打开时检查。只更新这些场景中登记在项目 `Assets` 下的标准域名工作簿。升级会补齐缺列，把「区域类型」移到主域名前，并补上第 4 行批注。旧表中缺少区域、区域留空或填 `All` 的通用行会改为 `Default`，旧版备用地址间的竖线会转为英文逗号，已有地址、顺序和备注保留。升级后新增行漏填区域会在导出时提示具体行号。

早期未区分环境的标准单页表会复制成内容一致的 `-Debug` 和 `-Release` 两页。无法安全移动的公式或额外引用会阻止自动升级，请按提示核对原表。工作簿占用或只读时，保存关闭、解除只读后切回 Unity 重试。升级只处理源表，无需确认旧指令表迁移。批处理和导入子进程不会自动改表，修改域名后仍需导出。

### 使用内置网络指令

在 `NetworkComponent` 的「指令表格导出」中，普通表用于添加项目自己的指令，内置表用于调整 Framework 和已安装扩展包提供的指令。两组模板和表格目录分别显示。内置工作簿名固定为 `NetworkCmdsBuiltin.xlsx`，默认与 `NetworkCmds.xlsx` 同目录，也可选择单独的项目目录。

1. 先设置普通指令表的目录。首次使用时，在「内置模板文件位置」点「创建」。如果此处显示「迁移预览」，请按[旧项目迁移步骤](#迁移旧项目的网络指令)处理。启用后，在下方文件列表的 `NetworkCmdsBuiltin.xlsx` 行点「打开」。如要单独存放工作簿，在「内置表格目录位置」选择项目目录。安装或移除提供网络指令的 SDK、Kit 后，可重新选中组件或点「刷新」查看当前指令。直接从 Finder 或文件资源管理器双击 Excel，只会打开上次保存的内容。
2. 在 `NetworkCmdsBuiltin` 页编辑备注、通信方式、主机 Key 或路径。例如项目使用自己的登录地址时，只改相应指令的 `Path`，保存并关闭 Excel。指令名称 `Name` 已锁定，新增项目指令写入普通表。
3. 刷新或正式导出时，Nova 先读取已保存的修改，逐字段应用到最新包默认值。上例中，自定义路径会保留，其他字段继续跟随包升级。包的新默认值即使一度与项目改值相同，后续升级仍保留项目选择。要重新跟随包默认值，在末页查该字段的 `Default`，将主表字段改回此值，保存、关闭并刷新。如果主表值已经与默认值相同且仍有覆盖，先临时填入不同值，保存、关闭并刷新一次，再填回默认值并重复刷新。两次刷新之间请勿导出。允许留空的字段可以明确清空。
4. 末页 `#项目覆盖` 由 Nova 维护，随工作簿一起纳入项目版本管理。卸载扩展包后，主表和下次导出都会移除对应指令。曾修改的字段仍在备份页，重新安装同一包后可以恢复。这一页不参与导出。
5. 在下方文件列表，两张表各有「数据导出位置」「类型导出位置」「Asset 地址」和对应的「导出」按钮。要同步全部数据和 C# 类型，点击「导出所有指令表数据和类型」。使用 JSON 时，Sample 的普通表生成 `NetworkCmds.json` 和 `TbNetworkCmds`，内置表生成 `NetworkCmdsBuiltin.json` 和 `TbNetworkCmdsBuiltin`。两份数据分别使用 `NetworkCmds` 和 `NetworkCmdsBuiltin` 资源地址；按指令名查询时可找到两张表中的行。

刷新时，Nova 读取 Framework 和 Unity 已解析包中的 `Nova/NetworkCmds.json`，包括因依赖关系自动安装的包。Config 窗口的「Kit 配置」「SDK 配置」勾选项控制哪些配置写入 `ConfigRuntimeSO`。仅取消勾选时，包仍然安装，它提供的指令仍会出现在内置表中。[包内默认指令的文件格式](../../DataPipeline/Implements/Networks/NetworkExcelPreFilter.md#netcmds-规则)

Sample 附带的是上次导出时的包组合。导入到自己的项目后，在此处刷新并点击「导出所有指令表数据和类型」，即可让工作簿、运行时数据和访问类型都匹配当前项目。

Framework、SDK 和 Kit 的内置请求由各包代码选定固定的 `Name`，Config 无需再填写同一指令名称。要更换服务地址，在对应指令行设置 `HostKey`、`Path` 和适用的 `Way`，核对 HostKey 表并正式导出。旧项目若使用自定义别名，选择「稍后处理」后，仍可用旧配置里保存的名称访问普通表。运行时加载内置表后，包改用标准名称。迁移预览按包声明识别指令，项目自取的别名需手动对应。请把该别名原有的路由值复制到标准名称行，核对依赖别名的其他调用后再决定是否保留原行。业务仍可通过 `Nova.Network.ResolveNetCmdRow(name)` 按名称查询内置或项目自有指令。[应用配置的旧名称迁移示例](../../../Runtime/Modules/Config/AppConfigs.md#升级曾自定义指令名的项目)

旧 Inspector 如果把普通表的数据文件或资源地址复制给了内置表，刷新后会为内置单元补上独立的默认值。已设好的独立配置会保留。需要把上一版普通表中的包指令移入内置表时，按下方迁移流程操作。

### 迁移旧项目的网络指令

升级 Framework 后，项目可以继续使用原来的单表。迁移适用于这种情况：以前在普通指令表里手工填写了 Framework、SDK 或 Kit 的指令，现在希望它们随包安装或卸载，同时保留项目已经调整过的路由。

**升级提醒。** 升级后，Unity 会检查已打开的项目场景。若没有找到旧表，还会检查构建设置中第一个启用的入口场景。检测到已登记的旧表时，会弹出「检测到旧版网络指令表」。点「前往 Network 面板」会在 Hierarchy 选中 Network 对象，并在现有 Inspector 中展开「指令表格导出」。Inspector 已锁定其他对象时，先解除锁定即可跟随选择。如果入口场景尚未打开，会一并打开，当前场景会保留。点「稍后处理」可继续使用旧表，同一用户、同一工程在当前 Framework 版本只提示一次。之后也可手动进入面板。已启用内置表的组件会跳过提醒。

**先预览。** 保存并关闭 Excel。选择已保存场景中的 Network 组件或项目中可编辑的 Prefab。如果场景或 Prefab 有其他未保存的修改，请先处理。几个场景共用同一份指令表时，优先选择它们共用的项目 Prefab。若各场景独立保存 Network 设置，迁移后还需逐一核对其他场景的表单元。展开「指令表格导出」，在「内置模板文件位置」一行点绿色的「迁移预览」。预览读取当前设置中已登记的 `NetworkCmds.xlsx`、其他指令单元以及相关的包、配置和代码，支持旧工作簿中的多个数据页。在「迁移明细」逐组看哪些行移动、哪些字段保留项目值、哪些文件会受影响。有冲突时会列出原因并停用「确认迁移」。预览底部从左到右依次是绿色「确认迁移」、黄色「重新预览」、红色「取消」。点「取消」可继续使用原表。

| 旧项目中的情况 | 迁移时如何处理 |
| --- | --- |
| 指令由当前包提供，项目值与默认值一致 | 移入内置表。后续随包升级使用新默认值。 |
| 指令由当前包提供，项目改过个别字段 | 逐字段保留项目值。例如 `AppCustomConfig` 的 `Path` 是项目专用路径时，新表继续使用该路径。其他与默认值相同的字段仍跟随包更新。 |
| 允许为空的字段原本就是空值，而包默认值非空 | 保留这个空值。不能仅凭空白推断项目希望采用包默认值。 |
| 已识别所属 SDK 或 Kit，但项目未安装这个包 | 从普通表移除，停止导出。项目改过的字段（含显式空值）记入内置表的 `#项目覆盖`。安装对应包并刷新、导出后，指令会生效并恢复改值。 |
| 已安装旧版包，当前版本还未声明这条指令 | 保留在普通表，现有调用可继续使用。若准备升级该包，先升级并重新预览，可直接采用该版本的声明。 |
| 项目自定义或没有归属记录的指令 | 保留在普通表。 |
| 同一设置中的其他普通工作簿定义了与内置表同名的指令 | 预览标出来源并阻止确认。项目组先在相应工作簿处理名称和业务归属；迁移只移动 `NetworkCmds.xlsx` 中能确认来源的行。 |
| 已安装的包提供了旧表从未填写的新指令 | 预览列为「补充的内置指令」，内置表采用该包的默认值。 |

预览按工作表和 Excel 行号列出去向。对待迁移的行，大小写或前后空格与包内 `Name` 不一致、缺少待比较的字段、含公式或有额外业务字段，都会要求项目先处理。这样可以分清「字段存在且值为空」与「旧表根本没有这一列」。

以 TGA 为例，在 Unity 的 Project 窗口找到已安装的 `com.solotopia.nova.framework.sdk.tga`，包内 `Nova/NetworkCmds.json` 提供 `TGAReport` 和 `TGAServerUrl`。其中 `TGAReport` 的默认路径是 `/v1/user/report-tga`。假设旧表中项目把路径改成了 `/analytics/tga`，预览会列出两个值。确认后，内置表沿用 `/analytics/tga`，最后一页 `#项目覆盖` 记住这项改动，普通表继续保存项目自定义的指令。卸载 TGA 包并刷新后，这两条指令会从内置表的活动页移除。重新安装并刷新后，项目路径会回来。每次正式导出后，运行时数据才会跟上工作簿的变化。

例如旧表有 `AppCustomConfig` 和 `TGAServerUrl`，项目未安装 TGA。前者归入 Framework 的内置表，后者显示「所属包未安装，从普通表移除并停止导出」。如果项目曾修改 `TGAServerUrl` 的主机，只有这个改值会保留在备份页。安装 TGA 并刷新、导出后可以再次按名查询。对于当时无法识别而留在普通表的行，将来有包声明同名指令时，导出会报告重名；请按提示打开两处记录，把普通表的项目改值逐字段复制到内置表同名行（含有意清空的字段），核对其他业务引用后移除普通表重复行，保存、关闭并重新导出。

**检查旧类型引用。** 如果项目代码直接读取旧表生成的指令属性，或查询时指定了旧表名称或类型，相关行移走后原调用可能失效。预览中已识别的明确引用须先处理，再点「重新预览」。例如只需读取指令行时，可在网络配置加载完成后使用 `Nova.Network.ResolveNetCmdRow("AppCustomConfig")`，迁移前后均按同一名称查询。如果业务需要 URL，请继续按 [NetworkComponent 的 URL 查询约定](../../../Runtime/Modules/Network/NetworkComponent.md) 处理结果。由反射、字符串拼接或外部程序集构造的调用需要项目组自行核对。迁移工具不会替项目改写业务源码。

**确认后再写入。** 在「涉及的文件」核对工作簿、目标场景或 Prefab、Luban 配置目录、各单元的数据文件和资源地址，以及生成类型的共享目录。类型沿用当前已保存的 ConfigMaster 命名空间。处理完阻塞项后，点「确认迁移」。Nova 先备份，再更新工作簿和单元设置，按当前 Network 导出格式分别生成普通表与内置表的数据和访问类型。已有其他登记单元时，它们也参与这次全量导出。若预览后又保存了工作簿或变更了包或配置，先点「重新预览」，核对最新计划。成功后可点「打开备份目录」，组件进入内置表的日常刷新流程。

迁出的行会从普通表删除，后续数据行上移，不再保留迁出位置的空行。若工作表在这些行附近有合并单元格、批注、筛选、图形或公式，Nova 会保留原行号并只清空迁出行的值，以免破坏引用；Console 会给出提示，按提示清理这些格式后重新迁移即可得到紧凑的表。

**失败或中断后恢复。** 新迁移单独使用项目的 `Library/Nova/NetMig/<8位批次号>/`。此前生成的备份仍在 `Library/Nova/NetworkCmdMigrations/<本次目录>/`，可从原位置恢复。其中 `manifest.json` 记录执行阶段和涉及的文件。新清单的 `version` 为 `2`，每份原文件（包括被登记的 `.meta`）在 `files/` 下使用固定长度的备份名。清单里的 `path` 对应原资产路径，`backup` 对应备份文件名。旧版 `version: 1` 清单的备份仍在 `files/Assets/` 下，按原资产路径排列。长期保存或换机时，请复制整个备份目录。清理 `Library` 会同时清除本机备份。

1. 确认时会再次检查看到的预览是否仍有效。若源表、包、设置或正式目标发生变化，请点「重新预览」。Windows 编辑器仍受路径长度限制时，Nova 会在替换工作簿前指出已知的超长写入路径。若报错附有备份路径，请保留它，查看错误详情和清单的 `status`。
2. 执行遇错时，Nova 会尝试恢复已经改动的项目文件。`cancelled` 表示在写入正式文件之前停止，`rolled-back` 表示自动恢复已完成。核对旧工作簿、组件和导出文件后，处理原始错误，再点「重新预览」。成功迁移的清单标记为 `completed`，以后用「刷新」更新这张表。
3. 如果 Unity 在执行中退出、恢复失败，或希望撤销已完成的迁移，先保留当前文件以免覆盖迁移后的其他工作。关闭正在编辑的工作簿及 Unity，按清单核对每条路径。对原有文件，按清单版本找到备份，核对 `sha256`，再恢复到 `path` 指向的项目位置。资产和原 `.meta` 各按自己的条目恢复。对 `sha256` 为 `null` 的文件，确认确实由本次生成后再清除。按清单核对本次导出的 `_configs` 及新建目录，保留之后添加的项目文件。重新打开 Unity，核对原 Network 组件单元、指令行以及旧数据与类型是否对应，再决定是否重新预览。

**核对运行时接线。** 内置表使用独立的数据路径、类型和资源地址。按指令名查找的业务可以沿用原名称。需要逐表访问时，迁移后可从 `TbNetworkCmdsBuiltin` 读取已移入的行。若使用自定义 Asset 地址，请在 Inspector 核对两份数据各自的地址，并检查项目的资源收集规则能用这些地址找到对应文件。按项目流程等待 Unity 编译，构建资源，然后在网络配置加载完成后分别读取一条内置指令和一条保留下来的项目指令（如有），检查项目修改过的字段。将两张工作簿、正式数据与类型、组件所在的场景或 Prefab 及相关 `.meta` 一同纳入版本管理。

### 导出设置与文件监听

Proto 文件树在 Layout 事件预建 ProtoUnitSetting，但行绘制仍调用可按需追加的 `GetOrCreateProtoUnitSetting`，后者没有 Layout 门，不能保证 Repaint 分支完全无序列化修改。新增元素只赋 SourcePath，没有统一清空继承的 CSharpExportPath；单文件 `CompileSingle` 返回值也没有在该按钮处检查，随后仍会 Refresh。全量导出则委托 ProtoExporter。

HostKey/NetCmd 的 watcher 只在 OnEnable 按当时路径注册；修改目录或首次导出才创建 `_configs` 不自动重新绑定，删除通知也会把“配置存在”标志设为 true。OnDisable 顺序注销两路 watcher，没有 finally 保证第一路失败后仍清第二路；不能把标志或按钮返回当作 watcher 与产物均有效的证据。

单文件数据/代码导出的非空路径参数只作按钮门禁，正式输出位置仍从当前 NetworkSettings 中按 SourcePath 匹配的 Unit 读取，不会以按钮参数覆盖目标。区域名称仅接受 HostKeySettings/NetCmdSettings，实际为直接属性读取；HTTP/WS 参数编辑不重新注入已经启动的 Manager。目录可选、参数可编辑和 HelpBox 不验证超时范围、协议编译器、Collector 或运行连接。

HostKey 模板的 `-Debug / -Release` 只表示开发模式配对。地区和备用顺序见[区域专用域名和多个备用地址](#设置区域专用域名和多个备用地址)。NetCmd 的 Name/Way/HostKey/Path 组成指令路由，非空 Path 须以 `/` 开头；模板中的占位名、重复样例和 GameLogin 行不证明业务 HostKey、协议或接口真实存在。

## Inspector 布局

~~~text
[Network 管理器]       INetworkManager 实现类
[HTTP 管理器]          IHttpManager 实现类
[WebSocket 管理器]     IWebSocketManager 实现类
─────────────────────────────────────────────────
域名表与指令表导出
Proto 协议导出
─────────────────────────────────────────────────
HTTP 设置              UWR 埋点、最近成功、候选轮数、超时与 HelpBox
─────────────────────────────────────────────────
WebSocket 设置         连接、认证、心跳、重连与运行时通道列表
~~~

WebSocket 设置保留独立的连接超时、认证超时、心跳与自动重连配置；它不属于 HTTP 请求超时配置。

## 关联文档

- [NetworkComponent.md](../../../Runtime/Modules/Network/NetworkComponent.md)
- [HttpSettings.md](../../../Runtime/Modules/Network/Definitions/HttpSettings.md)
- [WebSocketSettings.md](../../../Runtime/Modules/Network/Definitions/WebSocketSettings.md)
- [ProtoSettings.md](../../../Runtime/Modules/Network/Definitions/ProtoSettings.md)
- [EditorUtil.Luban.ConfigSyncer.md](../../EditorUtil/EditorUtil.Luban/EditorUtil.Luban.ConfigSyncer.md)
