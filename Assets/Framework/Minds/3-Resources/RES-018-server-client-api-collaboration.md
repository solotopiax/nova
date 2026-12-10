---
id: RES-018
title: 新增前后端接口（新网络 Kit）的协作约定
summary: proto 契约、测试环境联调、字段兼容与错误码号段的服务端约定
category: network
status: active
type: resource
date: 2026-12-09
source: 云端服务器团队 2026-12-09 确认与网络 Kit 包内协议
author: Nova team
aliases:
  - RES-018-server-client-api-collaboration
  - 新 Kit 接口协作约定
  - proto 兼容与错误码号段
keywords: [新 Kit, 新接口, proto, reserved, 字段号, 向前兼容, 错误码, 号段, NetCmd, 测试环境, 联调]
tags: [resource, nova, network, proto, collaboration, error-code]
related:
  - "[[RES-004-login-third-party-bind-server-contract|RES-004]]"
  - "[[RES-012-regional-network-lines-and-ru-playbook|RES-012]]"
  - "[[RES-013-gamesave-server-boundaries|RES-013]]"
  - "[[RES-009-tools-admin-private-api-authentication|RES-009]]"
---

# RES-018：新增前后端接口（新网络 Kit）的协作约定

记录 2026-12-09 与云端服务器团队确认的「新做一个需要新接口的 Kit」时前后端协作规矩：谁起契约、在哪联调、协议怎么演进、错误码号段找谁要。客户端侧现有网络 Kit 为 gamelogin / gamebind / gamesave 三个 UPM 包。

## 来源与可信度

云端服务器团队 2026-12-09 在框架前后端对接群确认，要点归纳自答复原文：

1. 新接口 proto 契约「基本都是服务器起」；「目前就有一个测试环境」可联调。
2. pb 协议向前兼容「都是建议追加序号，废弃序号直接 reserved，防止被误占用」。
3. 「新模块号段都是在前后端协议中由服务器一起给」。

客户端依据：各网络 Kit 包 `Nova/Protos/*.proto` 与 protoc 生成链路；接口地址走 Luban NetCmd 配表（`INetworkCmdRow`：Name / Way / HostKey / Path），客户端不写死 URL。

## 服务端事实

### 1. 契约与联调

- 新接口的 proto 契约基本由服务端先起；客户端拿到契约后在 NetCmd 表配 Name / Way / HostKey / Path，不自行发明接口。
- 现有一个测试环境可供联调：先在测试环境把链路跑通，再上正式。
- 标准配合顺序：服务端起 proto + 分配错误码号段 → 客户端生成消息、配 NetCmd → 测试环境联调 → 各自兼容发版。

### 2. proto 演进（向前兼容）

- 只追加新字段号；不改老字段语义、不复用老字段号。
- 废弃字段号直接 `reserved` 占位、永不复用，防止后人误占老序号导致旧客户端读出乱码。
- 客户端侧改 proto 同守此规矩。

### 3. 错误码号段

- 新模块错误码号段由服务端在前后端协议中统一下发分配；客户端不私自挑号，从根上避免两个业务撞号。
- 客户端各包文档现存段位（仅客户端可见约定）：NetErrorCode 服务端通用段 1000 / 5000 / 5011 / 6000 / 6001 + 客户端负数段；LoginErrorCode 服务端段 10000~10499（Bind 10400 起）、客户端 7000~7999；SaveErrorCode 8000~8999 待填充。新 Kit 一律走服务端分配，不按旧段自行外推。

## 客户端落地清单

1. 先向服务端要 proto 契约与错误码号段，不先占号、不先改老字段语义。
2. proto 放进新 Kit 包 `Nova/Protos/`，走 EditorUtil.Proto（protoc，Luban→protoc 闭环）生成 C#。
3. Luban NetCmd 配新指令行（Name / Way / HostKey / Path），项目侧在自己的 `NetworkCmdsBuiltin` 调整路由。
4. 测试环境先联调整条链路（含 AES 协议层、主备域名）再发版。
5. 后续加字段只追加；废弃字段号立即 `reserved`。

## 未确认

- 服务端路由 / Path 的内部登记位置未展开；客户端只需拿到契约与 Path 约定。
- 正式上线次序（服务端先部署还是客户端先发版）未逐条确认；实操为「测试环境联调通过后各自兼容发版」，老客户端在网靠 proto 只追加的兼容规矩兜底。
- 无法用追加字段表达的破坏性变更是否按请求头 version 分版本处理，服务端尚无定论；真遇到时单独对接。
