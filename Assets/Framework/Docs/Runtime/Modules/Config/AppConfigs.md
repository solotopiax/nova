# AppConfigs

`AppConfigs` 是 Runtime 应用配置，位于 `NovaFramework.Runtime`。

```csharp
// AppConfigs 中项目可设置的字段
public string AppID;
public string AppAesKey;
public string AppAesIV;
public bool EnableRemoteCustomConfig = true;
public string CustomName;
```

ConfigWindow 在 Editor 的三维矩阵中维护它，导出时按当前 `Platform × Channel × DevelopMode` 单值化到 `ConfigRuntimeSO.AppConfigs`。运行时通过 `IConfigManager.AppConfigs` 或 `Nova.Config.AppConfigs` 读取。

## 取值来源与格式

字段业务来源见 [AppConfigs 的字段提示](../../../../Scripts/Runtime/Modules/Config/Definitions/AppConfigs.cs)，协议约束见 [NetService：参数与失败语义](../Network/NetService.md)。

当前字段 Tooltip 还声明了 Nova Demo 展示专用的应用参数来源。Sample 资产中的占位值不代表整个公开包没有其他已声明来源；使用前仍须核对配套关系，本文不复制凭据，也不把存在或格式合法视为后台已验证。新项目启动不依赖取得这套 Demo 参数。

| 字段 | 真实来源与用途 | 填写前核对 |
| --- | --- | --- |
| `AppID` | 公司 GM 后台登记的项目应用 ID | 不是 Android 包名、Bundle ID 或游戏名；当前网络协议按 `int32` 解析 |
| `AppAesKey / AppAesIV` | GM 后台登记并与服务端对应的应用协议参数 | UTF-8 编码后各 16 字节；十六进制编码后的字符数不等于原始随机字节数；本地生成或长度合法均不能证明后台匹配 |
| `EnableRemoteCustomConfig` | 是否启用远端应用配置，默认开启 | 关闭时可以保留后台项名称，运行时跳过远端拉取与对应的磁盘缓存 |
| `CustomName` | GM 后台 Custom 配置项的键，发送到 `PbNetAppCustomConfigReq.key` | 不是应用显示名称；使用后台实际配置项 |

从零到一尚无项目专有物料时，按 [NA-014：授权范围、实时合同和恢复回执约束实际执行](../../../Onboarding/DEVELOPMENT_CONSTRAINTS.md#na-014授权范围实时合同和恢复回执约束实际执行) 保留外部参数未配置/占位状态，不随机分配应用编号或协议密钥。真实可用且已获使用授权的 Demo 应用物料可以临时复用，但取得它们不是本地启动前提；使用时保持 AppID、Key/IV、Host/命令及配置项配套，记录临时来源和替换位置，不能改称产品正式登记。后续替换须重新导出并验证受影响消费者。

`AppAesKey / AppAesIV` 是应用配置字段，页面显示名分别为 `App Aes Key / App Aes IV`。它们必须原样保留，不用于 `Util.Encrypt.AES` 默认密钥或 Persist 本地数据，也不会迁移到 `PrivacyConfigs`。

Framework 使用固定的 `AppCustomConfig` 指令请求远端应用配置。在 Config 窗口的「应用配置」勾选「启用远端应用配置」，填入 GM 后台配置项名称 `CustomName`，请求会原样发送这个键。关闭开关或将名称留空，都会跳过远端拉取和对应缓存，使用本地默认值。远端启用时，实际请求还需要可用的应用参数和已加载的指令行。

### 升级曾自定义指令名的项目

如果以前把 `CustomConfigCmdName` 设为项目自定义名称，例如 `StudioAppConfig`，选择稍后迁移时，旧配置中保存的别名继续指向普通表里的原服务。准备切换到内置表时，请先记录各配置坐标对应的旧路由，再按以下步骤处理。

1. 从原指令行取出实际使用的 `Way`、`HostKey` 和 `Path`，填到 `AppCustomConfig` 行。确认迁移后在内置表编辑该行，并在发布游戏或资源前完成正式导出。
2. 例如原来以 `HTTP_POST` 请求 `StudioServer` 下的 `/api/app-config`，就把这三个值填在 `AppCustomConfig` 上。旧名称仍有其他业务调用时，可以保留原行。
3. 保存并正式导出网络表，确认游戏加载的新表和 HostKey 后，再用实际的 `CustomName` 验证返回值。

如果不同平台或渠道原先填了不同别名，逐个坐标记录各自的实际终点。多个坐标共用一套网络数据时，一条标准指令只能保留一组通信方式、主机 Key 和路径。确认项目现有的 HostKey 选择或分环境导出能覆盖这些差异后，再替换旧路由。

升级旧资产时，如果旧版本还没有指令名字段，或资产里的值为空、全为空白，都会保留关闭状态及原 `CustomName`。旧资产填过非空白指令名时转换为开启，旧表模式保留原名，成功加载内置表后查询标准指令。若原配置已被中间版本重存且丢失了别名，可从升级前的配置备份核对。全新创建的配置默认开启。核对当前坐标的开关与后台项名称，按正常流程保存并导出 Config。[Network Inspector 的编辑与迁移步骤](../../../Editor/Inspectors/NetworkComponentInspector/NetworkComponentInspector.md#使用内置网络指令)

## 应用参数校验与运行时加载

App 参数需按实际业务配置，公开包的 `YOUR_` 占位符不能用于业务请求。配置保存后需重新导出，并核对运行时实际使用的 `ConfigRuntimeSO`。Nova 不再通过 Project Guard 在进入 Play 前校验或拦截这些字段；参数约束与失败行为以当前调用方实现为准。

当前 [配置 Validator](../../../../Scripts/Editor/EditorUtil/EditorUtil.Config/EditorUtil.Config.Validator.cs) 与 Runtime 请求入口共用 [AppConfigValidation](../../../../Scripts/Runtime/Modules/Config/Managers/Definitions/AppConfigValidation.cs) 的本地格式判定：AppID 必须可解析为 int32，协议 Key/IV 必须为 UTF-8 各 16 字节，空白及 `YOUR_` 公开占位均视为未配置。设计态为各问题给出字段级 Warning，不阻断本地正式导出；本地 Privacy、序列化结构、资源等基础错误仍按各自契约处理。

启用远端应用配置后，启动自动拉取还要求应用参数与配置项名称就绪；否则立即结束本轮远端等待，保留本地默认值，不等待 Network 来补外部物料。真正发起 Proto 请求时，无效 AES 参数仍返回 `AES_ENCRYPT_FAILED`，无效 AppID 现在返回客户端 `APP_CONFIG_INVALID`，不再把错误编号回退为 0 发出请求。合法参数与完整服务端匹配仍须独立验收。按 [NA-002：先核对当前能力，再选择接口或提出补充](../../../Onboarding/DEVELOPMENT_CONSTRAINTS.md#na-002先核对当前能力再选择接口或提出补充) 保留 Network 节点，分别验证[本地启动](../../../Onboarding/VALIDATION.md#缺外部物料的启动验收)与外部服务可用。

关联文档：[ConfigRuntimeSO.md](ConfigRuntimeSO.md)、[ConfigMasterSO.md](../../../Editor/Config/ConfigMasterSO.md)。
