# AppComponentInspector

**类签名**：`internal sealed partial class AppComponentInspector : BaseComponentInspector`
**命名空间**：`NovaFramework.Editor`

在 App 组件面板开启 App 更新后，展开「版本检查」，在 Debug 和 Release 各自的备用列表中增删、拖动地址。「更新下载」选择 Apk 后可单独维护 APK 的备用 HTTPS 地址。列表都可留空，升级旧场景或预制体时，原有备用地址会自动成为对应列表的第一项。

当 Active BuildTarget 为 WebGL 时，“启用 App 更新”固定显示为关闭且不可编辑，下方三组配置同步禁用；切换回 Android 或 iOS 后继续显示并使用原有序列化配置。
配置项因平台、总开关、子选项或 Play Mode 禁用时，其对应 HelpBox 同步灰显。
所有字段上方会先显示一条只读 `DevelopMode` 场景快照标签，由 `BaseComponentInspector` 统一绘制。

---

## §2 文件表

| 文件 | 类 | 说明 |
|---|---|---|
| [Editor/Inspectors/AppComponentInspector/AppComponentInspector.cs](../../../../Scripts/Editor/Inspectors/AppComponentInspector/AppComponentInspector.cs) | `AppComponentInspector` | OnEnable（属性绑定）+ OnInspectorGUI |
| [Editor/Inspectors/AppComponentInspector/AppComponentInspector.Visitors.cs](../../../../Scripts/Editor/Inspectors/AppComponentInspector/AppComponentInspector.Visitors.cs) | `AppComponentInspector` | SerializedProperty 字段 + 类型列表 |
| [Editor/Inspectors/AppComponentInspector/AppComponentInspector.Methods.cs](../../../../Scripts/Editor/Inspectors/AppComponentInspector/AppComponentInspector.Methods.cs) | `AppComponentInspector` | DrawConfigs（三 Foldout 绘制） |

---

## §3 继承关系

```
UnityEditor.Editor
  └── BaseComponentInspector (abstract)
        └── AppComponentInspector (internal sealed partial)
```

---

## §4 关键字段表

| 字段 | 类型 | 说明 |
|---|---|---|
| `m_CurManagerTypeName` | `SerializedProperty` | IAppManager 实现类全名 |
| `m_EnableAppUpdate` | `SerializedProperty` | App 更新功能总开关，默认关闭 |
| `m_AppDownloadCheckUrlDebug` | `SerializedProperty` | Debug 主版本检查地址 |
| `m_AppDownloadCheckUrlFallbacksDebug` | `SerializedProperty` | Debug 备用版本检查地址列表 |
| `m_AppDownloadCheckUrlRelease` | `SerializedProperty` | Release 主版本检查地址 |
| `m_AppDownloadCheckUrlFallbacksRelease` | `SerializedProperty` | Release 备用版本检查地址列表 |
| `m_TimeoutSeconds` | `SerializedProperty` | 超时秒数（默认 5） |
| `m_VersionCheckFallbackRoundCount` | `SerializedProperty` | 一个执行周期内的完整主备轮数（默认 1） |
| `m_RetryRequestCount` | `SerializedProperty` | 首个周期耗尽后的额外完整执行周期次数（默认 1） |
| `m_PreferLastSuccessfulHost` | `SerializedProperty` | 是否优先当前进程内最近成功域名（默认开启） |
| `m_EnableUWRTracks` | `SerializedProperty` | 是否上报 App 版本检查统一 UWR 链路（默认开启） |
| `m_DownloadRoute` | `SerializedProperty` | 更新下载路由（Store/Apk） |
| `m_AndroidStoreUrl` | `SerializedProperty` | Android 商店地址 |
| `m_AppStoreUrl` | `SerializedProperty` | iOS 商店地址 |
| `m_PrimaryDownloadUrl` | `SerializedProperty` | APK 主下载地址（当前启动期必填项） |
| `m_FallbackDownloadUrls` | `SerializedProperty` | APK 备用下载地址列表（可选，开始下载前校验） |
| `m_UseRecommendedDownloadRule` | `SerializedProperty` | 推荐更新规则开关 |
| `m_UseForcedDownloadRule` | `SerializedProperty` | 强制更新规则开关 |
| `m_AppManagerTypeNames` | `List<string>` | OnEnable 时扫描 IAppManager 所有实现类名称 |

---

## §5 完整公开 API

```csharp
// 注册 CustomEditor 绑定到 AppComponent
[CustomEditor(typeof(AppComponent))]

// 启用：绑定所有 SerializedProperty + 扫描 IAppManager 实现类型
protected override void OnEnable()

// 绘制：base.OnInspectorGUI() → DrawConfigs() → FinalRefreshInspectorGUI()
public override void OnInspectorGUI()
```

---

## §6 Inspector 布局

```
[顶层] App 管理器（TypesSelector，GUILayout.Width(180f)）
       HelpBox：自定义 IAppManager 说明
       启用 App 更新（总开关）
       HelpBox：关闭后跳过 App 大版本检查；Asset 热更新不受影响
───────────────────────────────────────────────────────────
[DisabledScope: 总开关关闭时以下三组整体灰显]
  Foldout "版本检查"（SessionState key: AppVersionCheckGroup）
  ├── 版本检查-模板文件位置（DrawTemplatePathHintReadOnlyOpenFolderOnly，缩进 16f）
  ├── 版本检查URL-Debug（Property，缩进 16f）
  ├── 版本检查URL-Debug（备用）
  ├── 版本检查URL-Release
  ├── 版本检查URL-Release（备用）
  └── HelpBox：按模板生成 JSON 并上传 CDN；DevelopMode 决定用哪一组；支持四项 URL 占位符；候选耗尽时返回 NoDownload

  ├── 版本检查超时（秒）（Property，缩进 16f）
  └── HelpBox：弱网说明 + 推荐值 5
  ├── 主备完整轮数（Property，最小 1）
  ├── 额外请求重试次数（Property，最小 0）
  ├── 最近成功域名优先（Property）
  └── 启用 UWR 埋点（Property）

───────────────────────────────────────────────────────────
  Foldout "更新规则"（SessionState key: AppUpdateRuleGroup）
  ├── 启用推荐更新规则（Toggle，缩进 16f，各带 HelpBox）
  └── 启用强制更新规则（Toggle，缩进 16f，各带 HelpBox）

───────────────────────────────────────────────────────────
  Foldout "更新下载"（SessionState key: AppDownloadGroup）
  ├── 更新下载方式（Property EnumPopup）
  ├── [DisabledScope: Apk 时灰] Android/iOS 商店地址
  │   └── 仅当前平台对应的商店地址需要配置
  └── [DisabledScope: Store 时灰] 主/备下载地址
      └── APK 下载地址仍独立于版本检查主备 URL

```

---

## §8 CDN 热更版本检查流程

App 模块的大版本检查依赖 CDN 上的一份 JSON 配置，整个链路在 Inspector 内完成配置：

```
[1] 模板：DrawTemplatePathHintReadOnlyOpenFolderOnly(c_AppDownloadRulesTemplateFileName)
    模板文件名 = AppDownloadRulesTemplate.json
    业务侧按模板生成版本检查 JSON（含推荐版本号 / 强制版本号 / 下载地址等字段）

[2] 上传：将生成的 JSON 上传到 CDN，分别得到 Debug / Release 两组可访问 URL；可通过「Config全局配置中心 - CDN 内容分发网络部署」或「Pipify 自动化管线编排中心 - 添加步骤」自动上传
    填入 m_AppDownloadCheckUrl{Debug,Release}（主）与 m_AppDownloadCheckUrlFallbacks{Debug,Release}（备用列表）

[3] 启动：运行时按当前 DevelopMode 选择对应组的主、备地址并构造共享候选计划
    主备 URL 均支持 `{Platform}` / `{Channel}` / `{Package}` / `{Version}`
    四项语义与 Asset 主机服务器 URL 一致：Player 编译宏对应平台 / Config 导出渠道 / 默认资源包名 / Application.version；Runtime 不读取 Editor Active BuildTarget 或 ConfigMaster
    设去重候选数为 C、完整轮数为 R、重试次数为 K，最多发送 C × R × (K + 1) 次
    顺序为“首次执行/重试 → 完整轮次 → 当前候选”；有两个备用且 R=1、K=1 时，持续可重试失败的顺序为 主→备1→备2→主→备1→备2
    传输/客户端数据处理失败、404/408/429/5xx、空正文、无效 JSON/版本规则会推进；其他正式 HTTP 状态（如 401）停止
    合法 JSON（包括 NoDownload）停止；调用方取消会中止当前内置 UWR 且不再进入下一候选
    候选耗尽时本次大版本检查返回 NoDownload

[4] 超时：m_TimeoutSeconds（秒）作用于版本检查请求
    每次物理请求独享该超时；推荐值 5，过短易在弱网环境下误判失败

[5] 偏好与埋点：m_PreferLastSuccessfulHost 仅在当前进程内把最近有效规则域名排到下一条链的首位
    候选全部失败不会清空偏好；配置候选变更或 Manager 重置时才失效
    m_EnableUWRTracks 只控制 App 版本检查统一链路埋点，同一次物理发送不会与底层重复上报

[6] 规则命中：比对本地版本号与 CDN JSON 中的推荐 / 强制版本号
    启用推荐更新规则（m_UseRecommendedDownloadRule）
      本地版本号 < CDN 推荐版本号 → 弹推荐更新提示，用户取消后继续热更检查与后续启动
    启用强制更新规则（m_UseForcedDownloadRule）
      本地版本号 < CDN 强制版本号 → 弹强制更新提示，用户操作被锁定无法跳过
    两规则可任意组合启用，同时命中时优先级：强制 > 推荐

[7] 下载：命中任一规则后统一走 m_DownloadRoute 指定的下载方式
    Store：跳转应用商店（m_AndroidStoreUrl / m_AppStoreUrl，仅当前平台对应字段必填）
    Apk：App 内下载 APK 文件（m_PrimaryDownloadUrl 启动期必填，m_FallbackDownloadUrls 可选）
    Apk 模式下版本检查命中规则时会校验 m_PrimaryDownloadUrl 非空
    上述版本规则候选轮次不会改写 APK 下载主/备地址或现有 APK 下载骨架
```

---

## §11 使用示例

```csharp
// 无需手动操作，[CustomEditor] 属性自动挂载到 AppComponent Inspector
// Inspector 中选择 Manager 实现类，填写配置即可
```

---

## §13 关联文档

面板只编辑序列化配置、显示规则说明并打开模板目录，不在绘制时请求 CDN、验证规则内容或安装包地址，也不执行版本检查。WebGL 的关闭显示不覆盖切回其它平台后的原配置。模板只是业务规则的数据入口；当前下载/安装支持与结果须按 `IAppManager` 和对应运行链验证，不能从 Inspector 上出现选项或旧静态说明推定运行效果。

- [../BaseComponentInspector.md](../BaseComponentInspector.md)
- [../../../Runtime/Modules/App/AppComponent.md](../../../Runtime/Modules/App/AppComponent.md)
- [../../../Runtime/Modules/App/AppManager/IAppManager.md](../../../Runtime/Modules/App/AppManager/IAppManager.md)
- [../../../Runtime/Modules/App/Definitions/AppDownloadRoute.md](../../../Runtime/Modules/App/Definitions/AppDownloadRoute.md)
