# FileFragmentManager

`FileFragmentManager` 是按业务分类拆文件的持久化存储实现。

它把每个 `classify` 对应成一个 `.dat` 二进制文件，可选 AES 加密。运行时核心不是“整库常驻”，而是“目录扫描 + 分类懒加载 + 脏片段写回”。

## 什么时候先看这页

- 你要做分业务、分模块的本地存档。
- 你在排查某个分类为什么第一次访问时才真正反序列化。
- 你需要一个比 PlayerPrefs 更适合分片存档、又比 SQLite 更轻的存储实现。

## 依赖与边界

### 它依赖什么

- `PersistManagerBase<FileFragmentManagerConfig>`
- `FileFragmentItemGroup`
- `Path.Persist.FileFragment.FolderFullPath`
- 文件系统读写与二进制序列化；对象值在公共扩展接口中先转成 JSON 字符串

### 它对外负责什么

- 以 `classify.dat` 为单位组织数据
- 首次访问某分类时懒加载该文件
- 对变更分类做脏追踪并在保存时序列化

### 它不负责什么

- 不做复杂查询
- 不做跨分类聚合事务
- 不保证每次改值都立刻写磁盘

## 核心流程

### 1. Initialize 只确定根目录并触发一次 Load

初始化阶段会：

1. 接入公共配置
2. 设定根目录为 `Path.Persist.FileFragment.FolderFullPath`
3. 执行 `Load()`

### 2. Load 负责“扫描目录并预热已存在分片”

`Load()` 有重入保护；若正在加载，直接返回 `false`。

真正的 `LoadInternal()` 会：

- 确保目录存在
- 找出所有 `.dat` 文件
- 同时发现缺少正式文件的 `.dat.bak`，用于恢复写入中断现场
- 过滤掉已加载分类
- Android、iOS 与 Editor 在线程池并行反序列化
- WebGL 在主线程逐个反序列化，并在每个文件之间让出一帧；不会把任务投递到 WebGL 不可用的线程池

### 3. 读写接口使用分类级懒加载

`HasItem / GetXxx / SetXxx / RemoveItem` 这类操作都会先 `EnsureLoaded(classify)`：

- 已加载则直接读写内存
- 未加载则尝试从对应 `.dat` 文件反序列化
- 文件不存在时创建空组

这意味着“模块可启动很快，分类按需进入内存”。

### 4. Save 先处理待删文件，再写脏分片

保存顺序是：

1. 物理删除 `m_PendingDeletes`
2. 遍历 `m_DirtyFragments`
3. 每个分类先写同目录临时文件并回读校验
4. 将上一版正式文件保留为 `.bak`，再提升新文件
5. 成功的分类才从脏集合移除

失败的分类会保留在脏集合里，等待后续重试。

WebGL 下文件先写入浏览器内存中的虚拟文件系统；正式文件完成替换后，框架请求 `FS.syncfs(false)` 将变更提交到 IndexedDB。底层会串行执行并合并重叠同步请求，失败时输出明确错误，避免连续文件操作并发触发多个 `syncfs`。受浏览器异步存储机制限制，同步 `Save()` 表示文件写入和校验完成且持久化请求已发起，不表示 IndexedDB 回调已经返回。

微信小游戏等不提供 IndexedDB 的 WebGL 宿主会跳过 `FS.syncfs`，避免宿主错误分支终止 Unity 主循环。此时 FileFragment 仍可在当前运行会话的虚拟文件系统中读写，但不保证关闭或重启小游戏后保留；需要跨启动持久化的数据应改用宿主支持的存储能力。

### 5. 空分类会被转成“待删文件”

删除最后一个条目后，如果该分类为空：

- 内存组被移除
- 脏标记被清掉
- 该分类加入 `m_PendingDeletes`

真正删文件发生在下一次 `Save()`。
删除时会同时清理正式文件、`.bak` 和残留 `.tmp`，避免后续启动从备份恢复已经明确删除的数据；删除失败的分类会保留在队列中等待下次保存重试。

## 输入与中间状态

- 默认根目录在初始化时确定；内部带路径构造器也允许显式覆盖根目录，但只拒绝 null/空路径。`classify` 只接受基础非 null/非空校验，随后直接拼成 `Util.SysIO.Path.Combine(root, classify + ".dat")`；框架内部调用需提供可信分类名。普通业务使用[组件字符串读写入口](PersistComponent.md)，其分类校验在访问该实现前执行。
- `SetString(..., null)` 保存为空串；已存空串会被 `GetString()` 原样返回。数值、字节和对象的默认值与解析边界见 [PersistManagerBase.md](PersistManagerBase.md#扩展类型默认实现)。
- `Count()` 返回该分类内存条目数；`GetAllClassifyNames()` 只复制当前已注册的缓存分类，不重新扫描磁盘。条目数组来自排序字典，列表重载追加、不清空；这些条目查询可能先触发磁盘加载与恢复。
- `RemoveAll()` 或删除最后一个条目后，该分类从缓存和已加载集合移除，但磁盘删除仍在队列中。此时再 Get/Set 同名分类可能重新加载旧文件，且写入不会取消原待删记录。需要完成删除边界时先检查无参 `Save()` 成功，再进行后续访问；`Save(classify)` 不处理删除队列。
- `Save(classify)` 仅保存已缓存分类，不存在返回 false，序列化异常直接抛出；无参 Save 按分类隔离序列化异常并汇总 false，成功分类清脏、失败分类保留。删除阶段的文件操作异常仍可能直接传播。
- `Shutdown()` 尝试保存并记录抛出的异常，finally 会清空缓存、脏集合和删除队列；Save 返回 false 不会阻止清理，因此关闭后不能依赖原内存状态继续重试。

目录加载的重入 false 不表示共享正在进行的任务。坏内容可恢复为空容器，内部 `DeserializeFragment` 的成功标记仍为 true；Load 成功不等于原有每个分类均无损。文件访问异常与损坏内容的区别见 [FileFragmentItemGroup.md](FileFragmentItemGroup.md)。

## 适合它的场景

- 本地存档天然可以按章节、关卡、角色或系统分片
- 需要直接按文件隔离，而不是全部挤进同一键空间
- 需要比 SQLite 更轻、更直观的落盘方式

## 风险点 / 易错点

- `Load()` 虽然会扫描目录，但后续很多操作仍然依赖分类级懒加载，不要误解成“所有文件都完整常驻解析”。
- `RemoveAll(classify)` 只是标记待删；物理删除要等 `Save()`。
- 如果正式分片损坏，系统会先尝试 `.bak`；恢复成功会重建正式文件，恢复失败则把坏文件隔离为 `.corrupt.<UTC 时间>` 并以空数据运行。
- 解密或格式损坏不会阻断其他分类和 Persist 初始化；文件系统不可读、无权限等运行环境错误仍会向上抛出，避免伪装成新存档。
- 文件分片并不意味着跨分类一致性事务；多个分类的保存是逐片段处理的。
- WebGL 首次没有分片文件时会立即完成；已有分片时按文件逐帧恢复，文件数量或单文件体积过大仍会延长启动时间。
- WebGL 关闭页面时浏览器不保证尚未完成的异步 IndexedDB 操作继续执行；关键数据应在状态变化时及时 `Save()`，不要只依赖页面关闭阶段保存。
- 微信小游戏等无 IndexedDB 的 WebGL 宿主只提供会话内 FileFragment 语义；当前降级不等同于已接入微信本地文件存储。

## 继续阅读

关键源码：

- [FileFragmentManager.cs](../../../../Scripts/Runtime/Modules/Persist/Managers/FileFragment/FileFragmentManager.cs)
- [FileFragmentManager.Methods.cs](../../../../Scripts/Runtime/Modules/Persist/Managers/FileFragment/FileFragmentManager.Methods.cs)
- [FileFragmentItemGroup.cs](../../../../Scripts/Runtime/Modules/Persist/Managers/FileFragment/FileFragmentItemGroup.cs)

相关文档：

- [PersistComponent.md](PersistComponent.md)
- [IFileFragmentManager.md](IFileFragmentManager.md)
- [FileFragmentManagerConfig.md](FileFragmentManagerConfig.md)
- [FileFragmentItemGroup.md](FileFragmentItemGroup.md)
