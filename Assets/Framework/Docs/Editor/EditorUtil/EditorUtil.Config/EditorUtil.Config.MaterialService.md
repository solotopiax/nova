# Unity 获取双服运营物料接口需求

## 1. 对接目标

研发在 **Nova → Open Config → 从运营物料导入** 中填写一次项目只读令牌。窗口和 [AI 预览](../../../../Agents/Skills/nova-project-configure-runtime/SKILL.md#线上物料)复用同一个读取接口。Unity 通过一次 GET 获取该项目最近发布的测试服和正式服配置，先与当前 ConfigMaster 比较。用户确认后才保存配置和附件。

| 参与方 | 需要完成的工作 |
| --- | --- |
| 研发 | 在编辑器中统一设置服务根地址，确保 Player Settings 的包标识与服务端登记一致。 |
| 服务端 | 通过 Token 定位唯一项目，返回同一次发布的项目身份和双服物料。未发布的草稿不能进入响应。 |
| 使用者 | 在 [Nova Admin 项目配置](https://t-nova-admin.ahameet.com/#/project/settings) 选择对应项目，复制「客户端令牌」到 Unity 的「项目读取令牌」。核对项目、发布时间、目标资产和差异，再决定是否导入。 |

### 服务连接

研发在 [MaterialServiceSettings](../../../../Scripts/Editor/EditorUtil/EditorUtil.Config/Materials/EditorUtil.Config.MaterialServiceSettings.cs) 的 `ServiceRoot` 填写 HTTPS 根地址，可带端口。客户端追加接口路径并直接发起请求。项目令牌文件不能指定服务器，窗口只显示令牌输入框和获取操作。

- 使用系统信任的 HTTPS 证书时保留 `PinnedCertificateSha256 = null`。需要固定证书时，填写叶证书 DER 数据的 64 位十六进制 SHA-256 指纹。证书轮换时同步更新。主机名、有效期和证书用途仍须通过核验。HTTP 仅供本机回环测试。
- `ServiceRoot` 留空时，窗口允许输入和清除令牌。点击获取才提示当前版本尚未接入，不联网、不读写令牌文件。配置后重新编译并从 Config 重新打开窗口。
- 更换服务后首次使用需重新输入令牌。旧服务的凭据不会自动发给新服务。真实令牌不得写入代码、ConfigMaster 资产、游戏包或日志。

### 项目令牌的存储

通过服务鉴权并核对项目后，编辑器在工程的 `ProjectSettings/Nova/MaterialTokens/MaterialsService.json` 中更新当前绑定。全工程使用一份文件，`bindings` 数组中的每条记录含以下字段。

| 字段 | 用途 |
| --- | --- |
| `masterGuid` | 当前 ConfigMaster 的资产 GUID，随资产的 `.meta` 文件保持稳定。 |
| `serviceHash` | 固定服务根地址的 SHA-256 摘要，用于隔离服务。 |
| `token` | 该项目的明文只读令牌，测试服与正式服共用。 |
| `autoFetchPaused` | 已保存的令牌被拒绝后暂停自动获取，手动验证成功后恢复。 |

每次打开只读取与当前资产及服务同时匹配的绑定。点击 **清除** 只移除这一条，清空最后一条时才删除文件。多条记录匹配或文件损坏时，窗口停止自动获取并允许本次手动使用，保存时不会覆盖损坏的文件。移动工程时保留 ConfigMaster 的 `.meta` 和私有目录即可继续使用。

令牌放在 Assets 之外，不影响资产差异比较、撤销、保存或运行配置导出。目录首次写入时生成 Git 忽略规则。任何可读取该目录的人都能获取令牌，请限制目录访问并在打包、备份或共享工程前排除该目录。通过 Git 拉取的工程需要单独填写令牌。

## 2. 读取接口

```http
GET /api/nova-materials/v1/deliveries/latest HTTP/1.1
Authorization: Bearer <项目只读令牌>
Accept: application/json
```

| 项目 | 约定 |
| --- | --- |
| 项目标识 | 由服务端验证 Bearer Token 并定位唯一项目。客户端不传项目 ID、应用 ID、平台、渠道、环境或发布版本。 |
| 读取范围 | 无查询参数、无请求体。每次读取最新已发布快照，两服、各模块、商品和文件原文一起返回。无分页、逐行请求或二次附件下载。 |
| 令牌格式 | 输入时去掉首尾空白。长度 1 至 4096，只接受可见 ASCII 字符且排除英文逗号。窗口只填令牌本身，客户端添加 `Bearer ` 前缀。 |
| 传输 | 禁用 Cookie 和自动重定向。请求与读取正文共用 15 秒截止时间，不自动重试。支持 gzip、deflate。 |
| 成功响应 | HTTP 200，建议使用 `Content-Type: application/json; charset=utf-8` 和 `Cache-Control: no-store`。正文为 UTF-8 JSON 对象。请直接返回下方结构，勿增加 `data` 包装或返回登录 HTML。 |
| 容量 | 客户端对可见的 Content-Length 和实际读取的正文均检查 10 MiB 上限，即 10,485,760 字节。压缩传输后仍检查解压后的字节数。 |
| 日志 | Unity 成功解析 JSON 对象后仅记录 `[Nova物料回包] 总大小 N 字节`。这表示已读到正文，后续还要校验项目和字段。服务端应对 Authorization、密钥、文件和配置正文禁记或脱敏。 |

路径中的 `v1` 标识接口，响应中的 `nova-materials-wizard/v4` 标识物料结构，模块中的 `contractRevision` 须与已确认接入模块的本地规则修订一致。三者均不用于选择历史发布。服务端可在外层返回 `revision` 供追踪，当前窗口不依赖它。

## 3. HTTP 200 完整示例

示例只含应用配置一个模块，使用合成数据。联调时把 Android 包名换成测试工程 Player Settings 中的真实值，并确保目标 ConfigMaster 有 Android 的 Official 渠道。示例中的两组 AES 值仅用于测试。

```json
{
  "projectId": "demo-01",
  "projectName": "示例项目",
  "applicationIdentifiers": { "Android": "com.example.demo" },
  "publishedAt": "2026-12-16T08:30:00Z",
  "materials": {
    "format": "nova-materials-wizard/v4",
    "kind": "materials",
    "classification": "内部受限 · 含完整配置",
    "scope": { "platforms": ["Android"], "channels": ["Official"] },
    "environments": {
      "Debug": {
        "status": "complete",
        "confirmedCount": 1,
        "moduleCount": 1,
        "modules": [
          {
            "id": "app",
            "name": "应用配置",
            "contractRevision": 1,
            "decision": "included",
            "enabled": true,
            "confirmed": true,
            "rows": [
              { "key": "AppID", "desc": "应用 ID", "platform": "共用", "channel": "all", "mode": "Debug", "value": "0021" },
              { "key": "AppAesKey", "desc": "应用 AES Key", "platform": "共用", "channel": "all", "mode": "Debug", "value": "0123456789abcdef" },
              { "key": "AppAesIV", "desc": "应用 AES IV", "platform": "共用", "channel": "all", "mode": "Debug", "value": "fedcba9876543210" }
            ]
          }
        ]
      },
      "Release": {
        "status": "complete",
        "confirmedCount": 1,
        "moduleCount": 1,
        "modules": [
          {
            "id": "app",
            "name": "应用配置",
            "contractRevision": 1,
            "decision": "included",
            "enabled": true,
            "confirmed": true,
            "rows": [
              { "key": "AppID", "desc": "应用 ID", "platform": "共用", "channel": "all", "mode": "Release", "value": "0022" },
              { "key": "AppAesKey", "desc": "应用 AES Key", "platform": "共用", "channel": "all", "mode": "Release", "value": "abcdefghijklmnop" },
              { "key": "AppAesIV", "desc": "应用 AES IV", "platform": "共用", "channel": "all", "mode": "Release", "value": "ponmlkjihgfedcba" }
            ]
          }
        ]
      }
    }
  }
}
```

### 外层必填字段

| 字段 | 类型 | Unity 的处理 |
| --- | --- | --- |
| `projectId` | string | 长度 1 至 101。首字符为英文字母或数字，其余可含英文字母、数字、下划线、点、短横线。 |
| `projectName` | string | 非空白名称，与项目 ID、按本机时区显示的发布时间一起供用户核对。 |
| `applicationIdentifiers` | object | 以 `Android`、`iOS` 为键，值为对应包名、Bundle ID 字符串。纯 WebGL 可传空对象。 |
| `publishedAt` | string | 可解析的发布时间，推荐 ISO 8601 UTC，携带时区。 |
| `materials` | object | 按 [v4 双服物料结构](../../../../Scripts/Editor/EditorUtil/EditorUtil.Config/Materials/material-delivery-v4.schema.json) 校验。直接嵌套对象，不能序列化成字符串。 |

客户端先求交付平台与目标 ConfigMaster 的交集。交集为空即拒绝。交集中每个移动平台的登记标识均须与 Unity Player Settings 完全一致，区分大小写。纯 WebGL 依靠令牌定位项目。确认写入前再次核对目标。

## 4. 双服与模块规则

`scope.platforms` 从 `Android`、`iOS`、`WebGL` 选择，`scope.channels` 从 `Official`、`Google`、`Apple`、`WeChat`、`TikTok`、`Alipay` 选择。两个数组都要非空且去重，填写实际范围。通配值只用于行内。

两服必须同时存在。每服的 `moduleCount` 等于清单长度，至少一个模块。`confirmedCount` 等于 `confirmed=true` 的模块数，包含已明确不接入的模块。全部确认时用 `complete`，部分确认用 `partial`，没有确认项时可用 `empty` 或 `unavailable`。

同一服内 `id` 唯一且符合 `^[a-z][a-z0-9_-]{0,63}$`。双服的模块 ID 集合和同名模块的正整数 `contractRevision` 必须一致。允许两服的决定和值不同。建议返回完整项目清单，让研发知道哪些模块尚未处理。

| decision | confirmed | enabled | rows | 导入含义 |
| --- | --- | --- | --- | --- |
| `included` | true | true | 至少一行 | 校验模块和字段，启用该服的 SDK，按交付范围写入字段。 |
| `skipped` | true | false | 空数组 | 该服明确不接入，取消 SDK 勾选并保留已存在的字段。 |
| `pending` | false | 按草稿意向 | 空数组 | 尚未确认，保留本地配置。 |
| `blocked` | false | 按草稿意向 | 空数组 | 校验未通过，保留本地配置。 |

应用模块 `app` 始终要求 `enabled=true`。未交付的模块、商品或广告组不会因省略而被删除。若测试服不接入 Facebook、正式服接入，两服仍要同时列出 `fb`，分别使用 `skipped` 和 `included`。

SDK 接入决定以服为单位，字段以平台、渠道和服为单位。交付范围与项目必须有交集。只有部分渠道收到物料时，仍同步该服的 SDK 勾选状态，像手动勾选一样为缺少实例的坐标补齐默认配置，不向范围外复制物料字段。只有开关不同时也生成可写差异。未声明、未确认或未通过校验的模块不提供新的接入决定。

同一服的多个模块共用 SDK 时，任一模块接入就启用总开关，所有本地模块均明确不接入才停用，其他情况保留原值。MAX 或 AdMob 明确不接入时，只关闭交付范围内该渠道已有的开关，保留广告位和应用参数。

### 普通行

每行恰好包含 `key`、`desc`、`platform`、`channel`、`mode`、`value` 六个字符串，ID 也用字符串保留前导零。字段键区分大小写。空白值和已脱敏值不能导入。

- `all` 和 `共用` 表示通用。行只作用于交付范围、模块支持范围与目标工程的交集。具体指定平台、渠道各提高一级优先级。同一键同一范围重复，或最高优先级相同却取值不同，均应阻止导入。
- `mode` 必须与所在环境一致或按规则使用通配值。全局字段两服共用，两边都接入时相同字段和平台的值必须一致。
- 本地从 [应用规则](../../../../Scripts/Editor/EditorUtil/EditorUtil.Config/Materials/app.rules.json) 和已注册包内的 `Nova/Materials/<moduleId>.rules.json` 读取字段与写入映射。已确认接入的模块缺少本地规则、修订不匹配、必填字段缺失或字段无法识别时，停止预览并提示核对。服务端不能下发 Unity 序列化路径或执行代码。

### 当前模块字段速查

以下为当前规则修订 1。新增 SDK 或改字段时按[模块声明格式](../../../../Scripts/Editor/EditorUtil/EditorUtil.Config/Materials/material-rules.schema.json)维护对应包的规则。

| 模块 ID | 字段键 | 主要约束 |
| --- | --- | --- |
| `app` | `AppID`、`AppAesKey`、`AppAesIV` | 按环境分别填写，平台与渠道通用。应用 ID 可解析为 Int32，两个 AES 参数分别为 16 个 UTF-8 字节。 |
| `max` | `AppKey`、`AdMobAppIdAndroid`、`AdMobAppIdIOS`、广告组 | AppKey 必填，应用 ID 分平台。 |
| `admob` | `AppIdAndroid`、`AppIdIOS`、广告组 | 至少有一个平台应用 ID，应用 ID 和广告位 ID 分开。 |
| `help` | `AppID` | AIHelp 应用标识。 |
| `af` | `DevKey`、`AppID`、`OneLinkHost`、`OneLinkFallbackName`、`OneLinkPathPrefix` | 全局共用，DevKey 必填。 |
| `fb` | `AppID`、`ClientToken` | 全局共用，AppID 为纯数字字符串。 |
| `fire` | `google-services.json`、`GoogleService-Info.plist` | 分别指定 Android 和 iOS，渠道和模式通用。传文件原文，核对项目与应用标识。 |
| `google` | `ClientID` | Android，须符合 Google OAuth 客户端 ID 格式。 |
| `pay` | 每行一个商品 | 见下方专用行。 |
| `dm` | `AppID`、`AesKey`、`DefaultConfig` | 前两项必填。实验配置按 JSON 对象或数组的原文传输。 |
| `tga` | `AppID` | 只区分测试服和正式服，平台与渠道通用。 |

**广告组**　MAX 和 AdMob 都至少需要一个广告位。键名使用 `RVPlacementGroups[0]`、`InterPlacementGroups[0]`、`AppOpenPlacementGroups[0]` 或 `BannerPlacementIds[0]`。索引从 0 到 1023。指定 Android 或 iOS，渠道通用。组内多个 ID 可用英文逗号或竖线分隔，保留原顺序。横幅每行只允许一个 ID。

**文件**　Firebase 和 DataMaster 的 `value` 是经过 JSON 字符串转义的文件原文。不得传本地路径、下载链接或 Base64。客户端在确认时按本地规则写文件，预览阶段不落盘。

**支付商品**　按所属环境分组，商品行不另带 `mode`。安装的 `com.solotopia.nova.framework.sdk.iap` 包在 `Nova/Materials/pay.rules.json` 中声明 `productSchema` 和 `paymentPlatforms`，分别校验商品列和各支付方式支持的平台。以下是单行示例，使用时须将对应平台和渠道列入项目范围。

```json
{
  "platform": "Android", "channel": "Google", "tableId": "101", "name": "金币包",
  "productId": "coins.100", "thirdProductId": "", "type": "Consumable",
  "subscriptionGroup": "", "price": "0.99", "currency": "USD", "remark": "", "store": "mobile"
}
```

`tableId` 为正 UInt32 的字符串，价格为正十进制字符串，币种按商品结构的枚举。类型为 `Consumable`、`NonConsumable` 或 `Subscription`。非零订阅组只用于订阅。支付方式 `mobile` 需要平台商品 ID，`thirdpay` 需要第三方商品 ID，`both` 两者都要，`channel` 至少提供一个，`auto` 由渠道和现有 ID 推导。

## 5. 失败处理和保存边界

客户端按 HTTP 状态码处理错误，不依赖错误正文。失败时不能用 HTTP 200 包装错误对象。建议只返回稳定错误码和请求追踪号。

| 结果 | 窗口行为 |
| --- | --- |
| 401 | 提示令牌过期或无效。 |
| 403 | 提示需要唯一项目的只读令牌，拒绝运营写令牌或跨项目令牌。 |
| 404 | 项目不存在或尚未首次发布，不自动改读草稿。 |
| 406 | 当前交付不能由客户端支持，提示更新模块。 |
| 409 | 项目登记变化，请运营核对包标识并重新发布。 |
| 3xx、其他非 200、超时、证书失败 | 终止本次请求，禁止自动跳转和转发令牌，用户可手动重试。 |
| 无效 JSON、结构错误、超限、身份不匹配 | 不得导入。只显示安全的本地原因，不展示响应正文。 |

1. 没有保存的令牌时不自动请求。成功解析响应外层并核对项目后，才将令牌写入工程私有目录。此步骤早于模块预览，令牌验证成功不代表所有字段都可导入。工程目录不可写时，允许本次手动使用。
2. 下次从 Config 打开时自动获取一次。已保存令牌遇到 401 或 403，暂停自动获取，手动验证成功后恢复。新输入验证失败时保留上次有效凭据。
3. 切换 Token、关闭窗口或切换目标时取消在途请求并废弃旧预览，迟到响应不得覆盖当前项目。比较在工作副本上进行，选择左侧模块只改变阅读位置。
4. 用户确认时复核同一目标、工作副本、规则和预览。保存后按本次交付重新比较，期间不再 GET。若操作期间发布了新数据，用户可手动重新获取。ConfigRuntime 仍须单独导出。

## 6. 联调验收

| 操作 | 应观察到的结果 |
| --- | --- |
| 无令牌打开，输入后点获取，关闭再打开 | 依次产生 0、1、1 次请求。切换焦点或重绘不增加请求。 |
| 同一工程切换 ConfigMaster，再切回原资产 | 各自只加载匹配的令牌。验证另一份令牌后，目录内仍只有一个 JSON 文件。清除其中一项后，另一项仍能自动获取。 |
| 两个项目用不同令牌请求同一路径 | 各自只返回所属项目。移动端包标识故意改错时，窗口拒绝预览且不替换已保存令牌。 |
| 返回上面的完整回包 | 可看到两服不同的应用 ID。取消后目标资产不变，确认后重新核对已保存值。 |
| 只编辑草稿，再正式发布 | 发布前读取上一次快照，发布后读取新快照。预览和确认之间的发布不能改变当前写入内容。 |
| 只交付 Google、Apple 渠道，AIHelp 等模块的字段已一致但开关未勾选 | 预览列出 SDK 接入变化，确认后两服按各自决定更新，重新比较不再出现相同差异。 |
| 一服待确认，另一服确认接入 | 仅已确认内容进入可写差异。显式不接入与遗漏模块有不同展示。 |
| 在请求未返回时切换 Token 或清除 | 旧请求失效，旧差异不可提交。 |
| 模拟 401、403、404、重定向、超时和异常正文 | 对照错误表处理，无凭据或回包正文泄露。 |
| 双服大支付表和附件一起交付 | 用实际 JSON 字节数和响应时间验收。测试约 8,000 条商品及超过 10 MiB 的反例。超限应明确失败，不截断、不静默漏商品。 |

## 通过 AI 预览与导入

| 操作 | 输入 | 返回与边界 |
| --- | --- | --- |
| `nova.project.config.preview-materials` | `masterGuid` | Plan 先检查目标和本地令牌绑定，不联网。已有绑定时只在内存中保留绑定摘要。确认 Execute 后再次核对，只有绑定未变化时才向固定服务发起一次请求。返回发布时间、双服模块范围、字段和开关变化、附件路径及 `previewId`。不写入资产或令牌。 |
| `nova.project.config.import-materials` | 同一个 `masterGuid` 和 `previewId` | Plan 列出本次会改动的文件及目录。确认 Execute 后复核目标、草稿、绑定、规则和附件，按预览保存一次，读回并用原交付重新比较。无须第二次 GET。 |

预览在当前编辑器内按 Master 隔离，5 分钟到期，再次获取会替换旧预览。进入运行模式、重载或关闭编辑器时释放工作副本。过期或不匹配时重新预览。保存后 Verify 只核对原回执与产物，不自动导出、回滚或重放。只有明确要求导出时再选择目标平台、渠道和开发模式。

预览返回的 `bindingStatus` 为 `missing` 时，当前项目还没有绑定。为 `paused` 或 `rejected` 时，令牌需要重新验证。请到 [Nova Admin 项目配置](https://t-nova-admin.ahameet.com/#/project/settings) 获取当前项目的 **客户端令牌**，在 Unity 导入窗口填写并验证。完成后重新发起预览。`bound` 只代表本地已有绑定，是否有读取权限以服务返回为准。

AI 只接触脱敏结果。原始响应、字段值、附件正文和读取令牌不进入回执。AI 操作不会改写绑定或解除暂停。

## 实现定位

[从运营物料导入](../../Windows/ConfigWindow.md#从运营物料导入) 的窗口交互由 [ConfigWindow](../../../../Scripts/Editor/Windows/ConfigWindow/) 负责。读取、校验、比较和保存集中在 [EditorUtil.Config/Materials](../../../../Scripts/Editor/EditorUtil/EditorUtil.Config/Materials/)。

| 脚本 | 职责 |
| --- | --- |
| [MaterialServiceSettings](../../../../Scripts/Editor/EditorUtil/EditorUtil.Config/Materials/EditorUtil.Config.MaterialServiceSettings.cs) | 配置服务根地址、证书指纹和项目令牌的适用范围。 |
| [MaterialTokenStore](../../../../Scripts/Editor/EditorUtil/EditorUtil.Config/Materials/EditorUtil.Config.MaterialTokenStore.cs) | 按 ConfigMaster 和服务保存或清除令牌，记录自动获取是否暂停。 |
| [MaterialService](../../../../Scripts/Editor/EditorUtil/EditorUtil.Config/Materials/EditorUtil.Config.MaterialService.cs) | 请求最新发布的物料，核对响应中的项目身份和移动端包标识。 |
| [MaterialRuleCatalog](../../../../Scripts/Editor/EditorUtil/EditorUtil.Config/Materials/EditorUtil.Config.MaterialRuleCatalog.cs) | 查找已注册包的模块规则，检查模块归属、重复声明和字段绑定。 |
| [MaterialDelivery](../../../../Scripts/Editor/EditorUtil/EditorUtil.Config/Materials/EditorUtil.Config.MaterialDelivery.cs) | 校验双服清单，按平台、渠道和开发模式选择适用的物料行。 |
| [MaterialImportPlan](../../../../Scripts/Editor/EditorUtil/EditorUtil.Config/Materials/EditorUtil.Config.MaterialImportPlan.cs) | 按服比较 SDK 开关，在工作副本上预览差异，确认保存后读回并重新比较。 |
| [MaterialPreviewSession](../../../../Scripts/Editor/EditorUtil/EditorUtil.Config/Materials/EditorUtil.Config.MaterialPreviewSession.cs) | 在编辑器内保留一次性预览并校验目标、有效期和绑定。 |
| [ConfigPreviewMaterialsAction](../../../../Scripts/Editor/EditorUtil/EditorUtil.AgentActions/Handlers/Inspect/ConfigPreviewMaterialsAction.cs) / [ConfigImportMaterialsAction](../../../../Scripts/Editor/EditorUtil/EditorUtil.AgentActions/Handlers/Ensure/ConfigImportMaterialsAction.cs) | 通过项目操作提供脱敏预览、确认写入与只读复核。 |
| [MaterialImportFields](../../../../Scripts/Editor/EditorUtil/EditorUtil.Config/Materials/EditorUtil.Config.MaterialImportFields.cs) | 合并普通字段、支付商品和广告位，处理 MAX 与 AdMob 各自的渠道开关。 |
| [MaterialImportFiles](../../../../Scripts/Editor/EditorUtil/EditorUtil.Config/Materials/EditorUtil.Config.MaterialImportFiles.cs) | 比较 Firebase 和 DataMaster 附件原文，确认后写入文件，失败时恢复。 |

### 规则文件放在哪里

Framework 的 `Materials` 目录同时包含 [应用配置规则](../../../../Scripts/Editor/EditorUtil/EditorUtil.Config/Materials/app.rules.json)、[模块声明格式](../../../../Scripts/Editor/EditorUtil/EditorUtil.Config/Materials/material-rules.schema.json) 和 [双服交付格式](../../../../Scripts/Editor/EditorUtil/EditorUtil.Config/Materials/material-delivery-v4.schema.json)。编辑器通过双服交付格式文件的 Unity GUID 和包内相对路径定位当前 Framework，维护时要保留该文件的位置和原有 `.meta`。

SDK 的模块规则放在各自包的 `Nova/Materials/<moduleId>.rules.json`。编辑器只扫描规则目录第一层的 `*.rules.json`，文件名必须与 `moduleId` 对应。排查模块缺失时，先确认 Unity 已注册该包，再检查文件位置、文件名和声明中的 `packageName`。
