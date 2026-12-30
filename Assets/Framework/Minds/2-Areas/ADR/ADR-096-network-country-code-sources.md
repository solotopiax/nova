---
id: ADR-096
title: 网络出口国家码由 Network 异步获取并优先采用业务响应头
summary: 启动时用 Trace 补空，有效业务国家码优先
category: module
status: accepted
date: 2026-12-16
aliases:
  - 网络出口国家码来源
  - 启动时查询 Cloudflare Trace
keywords: [ADR-096, Nova.Network.CountryCode, CountryCode, X-Country-Code, Cloudflare Trace, loc, 网络国家未知, UMP, 预弹框]
tags: [adr, nova, network, http]
related:
  - "[[MOC-Network]]"
  - "[[ADR-095-ad-privacy-flow-ownership|ADR-095]]"
---

# ADR-096：网络出口国家码由 Network 异步获取并优先采用业务响应头

## 背景

游戏启动时可能还没有业务回包。项目的主备域名也可能只有一部分经过 Cloudflare 代理，不能保证每个响应都有国家码。广告隐私流程在渠道初始化前就要选择展示路径，不能依赖 MAX 初始化后的国家信息。

## 决策

1. 内置 Network 在运行时初始化后独立发起 [Cloudflare Trace](https://www.cloudflare.com/cdn-cgi/trace) 查询。只接受 HTTP 200 且恰有一行有效的 `loc=`。失败后依次等待 0.2、0.5、1 秒，最多发 4 次。为给慢网络上的重试留出更多时间，首次请求及后续请求按 `[3, 5, 8]` 秒取超时值，第 4 次沿用 8 秒。查询不阻塞路由加载、首屏或隐私流程。
2. 通过 `Nova.Network.CountryCode` 读取当前内存值。Trace 只补空值，成功业务回包中的有效 `X-Country-Code` 可覆盖已有结果并停止查询。缺头或无效值保留原值。即使 Trace 已耗尽重试，后续业务回包仍可更新国家码。
3. 未获取时返回空字符串。释放或重新初始化管理器时清空结果并取消等待，旧请求不得写入新会话。属性读取不发请求，不跨启动保存结果。
4. 业务指令按每次请求开始时的国家码优先匹配同名区域行，国家未知或未配置该国家时使用通用行。已命中区域的请求只使用本行地址，避免失败后把流量发到区域外。国家码变化只影响后续请求，详见 [[ADR-083-uwr-primary-fallback-network|ADR-083]]。

## 后果

- 同一会话不同时刻可能读到不同值。[[ADR-095-ad-privacy-flow-ownership|广告隐私流程]]在 UMP 更新结束后读取一次。国家未知时按 UMP 处理，稍后取得国家码不会再次触发本轮展示。
- 国家码反映网络出口，可能受 VPN 或代理影响，不能证明用户同意。Cloudflare 能看到请求的出口 IP，内置实现不记录 IP 或原始响应。发布前应核对隐私披露及目标地区可达性。

## 被排除方案

- 仅靠业务响应头会遗漏未接入的域名。提前初始化广告渠道获取地区可能触发预加载，破坏隐私流程的启动顺序。
- 系统地区、SIM 归属地和 Trace 的边缘节点字段 `colo` 各有独立含义。缺少有效来源时保留未知，避免用这些值推断当前出口。
- Trace 有独立的重试次数。将其交给业务主备路由会叠加重试，也会使查询依赖路由表加载。

## 验证依据与来源

- `NetworkTableNameTests` 的 `CountryCode_*` 用例覆盖每次请求的超时与重试间隔、无效响应与有限重试、业务头抢先或迟到、路由加载不受阻、释放后拒绝旧回包。业务头与 Trace 均失败时应保持空值，后续有效业务回包仍可写入。
- [初始化与释放](../../../Scripts/Runtime/Modules/Network/Managers/NetworkManager/Implements/NetworkManager.cs) · [结果校验、重试和取消](../../../Scripts/Runtime/Modules/Network/Managers/NetworkManager/Implements/NetworkManager.Methods.cs) · [成功业务回包的写入条件](../../../Docs/Runtime/Modules/Network/NetService.md#业务响应中的可选国家码)
- [国家码读取与项目验收](../../../Docs/Runtime/Modules/Network/NetworkComponent.md#读取本次运行的国家码) · [Cloudflare 诊断端点说明](https://developers.cloudflare.com/fundamentals/reference/cdn-cgi-endpoint/)
