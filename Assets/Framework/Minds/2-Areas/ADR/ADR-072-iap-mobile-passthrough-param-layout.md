---
id: ADR-072
title: Mobile IAP 平台透传参数编码 uid+tableId+receiptParam（8/8/16 布局）
status: accepted
summary: IAP透传参数采用8/8/16布局
category: arch
date: 2026-07-14
aliases:
  - ADR-072-iap-mobile-passthrough-param-layout
keywords:
  - ADR-072
  - MobileStoreParameterCodec
  - ReceiptParam
  - IAPThirdPayRewardItem
  - ObfuscatedAccountId
  - AppAccountToken
tags:
  - nova
  - sdk
  - iap
  - mobile
related:
  - "[[ADR-022-sdk-plugin-architecture|ADR-022]]"
  - "[[ADR-062-proto-header-namespace-convention|ADR-062]]"
---

# ADR-072：Mobile IAP 平台透传参数编码 uid+tableId+receiptParam（8/8/16 布局）

## 背景

Mobile 内购把上下文编码进平台账号字段（Android `ObfuscatedAccountId`/`ObfuscatedProfileId`、iOS `AppAccountToken`），随平台票据回传，用于回调 / 补单 / 恢复时精确路由订单。原布局只打包 `uid + tableId`（各 16 hex），且 uid 从不解回。

新增业务诉求：需要一个能随票据往返、跨重启不丢的业务透传参数（`ReceiptParam`）。`CustomData` 只走本地存档，补单 / 恢复场景可能丢失或为 null，无法满足该诉求。平台字段是 128 位 GUID（16 字节），容量固定。

## 决策

- 平台参数 GUID（32 hex = 16 字节）按 **8/8/16** 定长打包三值：
  - `[0,8)` **uid**：8 位十六进制字符串，原文左补 0（业务约束：空值或 1-8 位十六进制，非空不能以 0 开头）。
  - `[8,16)` **tableId**：4 字节，数值左补 0（业务约束正数、≤8 位十进制）。
  - `[16,32)` **receiptParam**：16 位十六进制字符串，原文左补 0（业务约束：空值或 1-16 位十六进制，非空不能以 0 开头）。
- uid / receiptParam 不要求能解析为 `long`，但必须是合法十六进制，以保证整体是 iOS 可接受的 GUID；非空前导 `0` 会与补位零混淆，因此直接拒绝。tableId 仍按数值编码。
- `ReceiptParam` 作为独立字段新增在 `IAPRequest` / `IAPResult`（`string` 类型），与自由格式、仅本地往返的 `CustomData` 分离；`IAPResult.ReceiptParam` 为只读、经构造函数回填。
- 范围 / 格式校验统一在 `MobilePurchaseService.TryValidatePassthroughParams`，由 `PayAsync` 入口调用。tableId 越界、uid / receiptParam 超槽位长度、含非十六进制字符或以 `0` 开头的非空值都直接拒绝支付（`IAPMobileErrorCode.InvalidPassthroughParam`）。`ApplyPurchaseContext` / codec 只做纯编码，不重复校验。
- 完整 uid 仍由服务端另行同步。客户端用透传参数中的有效 uid 判断平台 `PendingOrder` 的账号归属。当前会话与票据 uid 不匹配或尚未登录时，待验凭据写入票据所属账号的存档。Google Play 消耗品的确认和后续补验见 [[ADR-077-mobile-iap-order-key-tableid-receiptparam|未完成订单身份]]。

## 影响

- `ReceiptParam` 在支付 / 补单 / 恢复的 `IAPResult` 中均可带回业务（跨重启不丢），补齐了 `CustomData` 的短板。
- 这是破坏性 on-wire 变更：布局由旧 `uid16+tableId16` 改为 8/8/16，升级前发起、升级后回来的在途单可能解错 tableId；靠 `ResolveTableIdFromTable`（productId 反查）+ 服务端优先 `serverTableId` 兜底，灰度期需关注在途单。
- 字段容量上限为：uid 为 1-8 位十六进制、tableId ≤8 位十进制、receiptParam 为 1-16 位十六进制；uid / receiptParam 非空值不能以 `0` 开头。业务侧如需自由格式、更长的值或保留前导零，需要另开版本化编码并配合服务端映射。
- 其余 Store（ThirdPay / Voucher）不参与本编码。ThirdPay 独立使用自由字符串 `ReceiptParam` 完成服务端验单往返；可选的 `FirstRechargeReward` 与 `ExtraBonusReward` 仅进入当前加密支付 URL，不写入订单、不参与验单或回填 `IAPResult`。这些字段不受 Mobile 的 8/8/16 编码约束。
- 实现事实见 `com.solotopia.nova.framework.sdk.iap.mobile/Nova/DOCS/MobileUtils.md` 的 `MobileStoreParameterCodec` 段。
