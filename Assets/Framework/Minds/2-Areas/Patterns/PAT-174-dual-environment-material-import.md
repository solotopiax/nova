---
id: PAT-174
title: 双服运营物料按模块确认后导入 ConfigMaster
summary: 逐服确定交付范围，预览全部差异后统一保存
category: editor
type: pattern
status: active
date: 2026-12-09
aliases: [双服物料导入, 从运营物料导入]
keywords: [ConfigMaster, 运营物料, 测试服, 正式服, 部分交付, 差异预览, 线上配置, 一键同步]
tags: [pattern, editor, config]
related:
  - "[[ADR-058-per-panel-dimension-mask|ADR-058]]"
  - "[[PAT-161-configwindow-new-panel-dimension-header|PAT-161]]"
---

# PAT-174 · 双服运营物料按模块确认后导入 ConfigMaster

## 适用场景

运营一次交付测试服和正式服的配置，各模块可以分批确认。研发需要看清本次交付覆盖了哪些模块，以及同一个字段在什么平台、渠道和开发模式下会改变。

## 核心做法

1. **先确定项目和比较范围。** 编辑器按 ConfigMaster 资产 GUID 和服务摘要从工程私有文件中取出对应令牌，服务从只读令牌确定唯一项目，Unity 核对返回的移动端包标识。项目归属匹配后，每服单独读取模块的交付决定。明确接入与不接入都参与开关比较。仅接入的模块比较物料字段。未给出有效决定时保留本地状态。
2. **按配置的实际结构合并。** SDK 勾选按服生效，字段由面板维度和交付范围决定。交付仅覆盖部分平台或渠道时也应同步该服开关，只在范围内填入物料。多个模块共用一个开关时，任一模块接入就启用，所有本地模块都明确不接入才停用。支付商品按表 ID 定位，广告按聚合平台、设备平台、广告类型和组号定位。交付省略的字段、商品和广告组沿用项目配置。把省略项当成删除指令，会误改本次交付范围以外的数据。
3. **让确认对应同一份预览。** 获取时固定本次发布的物料，在所选 ConfigMaster 的工作副本上计算差异。浏览模块只切换详情。确认时复核目标资产和草稿状态，统一提交已展示的差异及相关附件，重新读取保存结果。游戏运行配置由项目按目标坐标另行导出。

4. **把读取授权和写入确认分开。** 项目接入发现缺配时只推荐线上物料。同步前先按目标资产和服务检查本机绑定，其他项目已有令牌不能代替当前项目。缺少绑定时引导用户在后台选择对应项目、复制客户端令牌并在编辑器验证。发起请求前再次核对绑定，防止在等待确认时切换项目。调用方只取得脱敏差异与短期预览编号。预览绑定目标和当前发布，保存前再次核对绑定、本地规则、配置和附件。同一目标重新预览时，旧编号不能写入。这样既能从项目组的自然语言请求进入，也能避免把完整物料或读取令牌交给外部调用方。

## 验收示例

只看差异时，配置和附件保持原状。确认前更换令牌或修改 Master 时，原预览不得写入。正常确认只保存本次展示的范围，使用同一份物料读回，无须重新下载或导出运行配置。

让测试服只改 Android 的一个 MAX 激励视频广告组，正式服的 MAX 保持待确认。预览应列出测试服该组的新旧值，并把正式服 MAX 列在「未比较」中。同一发布下，取消后重新获取仍应看到原差异。确认后再次获取，测试服该项应显示「一致」，正式服仍显示待确认。

本地两服都启用了 Facebook，仅覆盖 Google 和 Apple 渠道的在线发布确认测试服「本期不接入」、正式服继续接入。即使正式服字段完全一致，预览仍须列出测试服的停用和开发模式的拆分。确认后分别导出两服，只有正式服运行配置包含 Facebook；再次获取同一发布应显示一致。缺少模块声明与明确不接入分别处理，缺失声明保留原有决定。只有勾选状态不同时，仍需在确认前显示开关变化，保存后不再把它列为差异。

## 维护位置

窗口负责触发请求和展示预览。读取、比较和保存逻辑集中在 [EditorUtil.Config/Materials](../../../Scripts/Editor/EditorUtil/EditorUtil.Config/Materials/)。排查「字段未比较却有开关差异」时，先看该服是否明确不接入，再分别检查 SDK 开关和物料字段的比较范围。具体入口见 [Materials 脚本分工与规则位置](../../../Docs/Editor/EditorUtil/EditorUtil.Config/EditorUtil.Config.MaterialService.md#实现定位)。

SDK 模块的字段声明随各自的包发布。这样编辑器可以按当前工程实际注册的包加载规则，预览和确认也能核对同一份字段映射。

## 来源

- 项目组操作和附件规则见 [Config 窗口的运营物料导入说明](../../../Docs/Editor/Windows/ConfigWindow.md#从运营物料导入)。
- 读取授权、预览生命周期和写入复核见[双服物料操作说明](../../../Docs/Editor/EditorUtil/EditorUtil.Config/EditorUtil.Config.MaterialService.md#通过-ai-预览与导入)。
- 获取项目最近发布的物料、核对本工程移动端包标识的实现见[物料服务客户端](../../../Scripts/Editor/EditorUtil/EditorUtil.Config/Materials/EditorUtil.Config.MaterialService.cs)。
- 各服的交付决定和模块清单见 [v4 正式交付格式](../../../Scripts/Editor/EditorUtil/EditorUtil.Config/Materials/material-delivery-v4.schema.json)。支付商品列和结算方式支持的平台由 IAP 包的 `Nova/Materials/pay.rules.json` 声明。预览、确认及保存后核对见[物料导入实现](../../../Scripts/Editor/EditorUtil/EditorUtil.Config/Materials/EditorUtil.Config.MaterialImportPlan.cs)。
- 每个面板如何决定共享范围见 [[ADR-058-per-panel-dimension-mask|ADR-058]]。新增面板的维度、保存和消费约定见 [[PAT-161-configwindow-new-panel-dimension-header|PAT-161]]。
