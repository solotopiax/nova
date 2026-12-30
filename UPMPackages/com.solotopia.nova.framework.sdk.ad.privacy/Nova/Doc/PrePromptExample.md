# 默认面板与自定义预制体

## 使用默认中文面板

1. 在 **Nova → Open Config → SDK 配置 → 广告隐私授权** 中启用插件，填写项目的用户协议、隐私政策网址。
2. 保持「显示业务预弹框」开启。「业务预弹框预制体路径」默认填写 `NovaAdPrivacy/AdPrivacyPrePromptView`，留空也使用[包内中文面板](../Resources/NovaAdPrivacy/AdPrivacyPrePromptView.prefab)。要在符合条件的 GDPR 页面前显示，还需开启「显示 GDPR 页面前先弹出业务预弹框」。
3. 保存并导出目标平台、渠道和模式的配置。启动场景保留可用的 EventSystem 并导入 TMP Essential Resources。按标准预加载顺序先加载 Persist，再初始化 SDK。插件自动更新 UMP，符合[展示规则](AdPrivacy.md#自动启动与展示)时才会加载预制体。无需等待 UI 表或业务首页。

关闭总开关会跳过预制体和编辑器预览，仍会执行适用的 UMP、ATT 和广告初始化等待。

启用后，配置页会检查实际资源。Android 和 iOS 构建读取已导出的当前配置，找不到预制体、根节点组件不可用或按钮绑定有误都会中止构建。修复后请保存并重新导出相应配置。协议网址无效会看到警告，仍可构建。

## 使用自定义预制体

| 项目 | 示例 |
|---|---|
| 项目资源文件 | `Assets/Resources/Privacy/StudioPanel.prefab` |
| 配置中填写 | `Privacy/StudioPanel` |

路径使用正斜线，不含 Resources 目录及文件扩展名。使用唯一的路径，避免与包内资源重名。建议复制包内预制体到项目自己的 Resources 目录后再修改。

- 根节点保持激活，使用 Screen Space - Overlay 的 Canvas、启用的 GraphicRaycaster 和 [AdPrivacyPrePromptView](../Scripts/Runtime/Presentation/AdPrivacyPrePromptView/AdPrivacyPrePromptView.cs)。不要依赖业务 UIView、页面分组或尚未加载的热更资源。
- 绑定可交互的 **继续按钮**。玩家点继续后插件关闭面板并推进后续授权，不需要另接关页、UMP 或 ATT。继续按钮不代表同意个性化广告或跟踪。
- 将 TMP 文本拖入 **协议正文**，保留《用户协议》和《隐私政策》，或使用 `<link="terms">用户协议</link>` 和 `<link="privacy">隐私政策</link>`。正文应接收点击并将事件传递到根组件。也可绑定两个独立的协议按钮。点击链接使用配置中的有效 HTTP 或 HTTPS 地址，不关闭面板。
- 默认画布按 768 × 432、Expand 适配。绑定「安全区内容面板」时，插件按安全区调整锚点和缩放。自有布局可留空并自行适配。内置静态字体只包含原文案字形，改写文案时请使用项目字体。发布前核对[内置字体授权范围](../../LICENSE.md#内置字体)。

## 关闭与异常处理

面板由插件持有，加载结束或首页切换不会提前关闭。首次可见时即写入展示记录。明确指定的地址加载失败、组件缺失或交互中断时，插件记录警告并暂停广告，不会悄悄换成另一份内容。可见前失败保留首次展示机会。已显示但未经确认即关闭时，本次启动不放行广告。插件释放后会回收面板。

编辑器在插件初始化时预览配置的预制体，沿用同一条[一次性预览记录](INDEX.md#addemo-编辑器预览)。手机使用单独的 [CMP 展示记录](INDEX.md#cmp-展示存档)。

## 从旧接法迁移

移除首页的 `AdPrivacy.ShowAsync`、预弹框登记和页面就绪通知。已有项目界面改为独立的 Resources 预制体并配置路径。首页仍可根据[隐私选项要求](AdPrivacy.md#设置页隐私选项)显示设置入口。
