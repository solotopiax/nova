# 游戏制作检查与试玩交接

项目已有游戏需求、试玩反馈或待交接版本时，挑一项能改变本次决定的检查。新功能先写玩家目标和可观察结果。接手时核对同一构建、同一入口和未验条件。作品目录、命名、平台、模型和授权沿用当前项目。试玩记录可用[交接记录检查](#交接记录检查)，阶段验收可按[需求验收与放行](#需求验收与放行)逐条核对。[Nova 研发验收](../../../../Docs/Onboarding/AI_DEVELOPMENT_WORKFLOW.md#5-用与目标相称的证据验收) · [交接模板](task-templates.md#交接或恢复)

## 按改动类型检查

左列是上游 1.3.0 的规则文件名，按命中的改动读对应行。验收信号由项目根据玩家、目标设备和已有合同选择。表中的外部文件均可从[固定版本的 14 份规则](https://github.com/Donchitos/Claude-Code-Game-Studios/tree/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/rules)复核。

| 规则 | Nova 项目要回答的问题和可用证据 |
| --- | --- |
| `design-docs.md` | 玩家做什么、怎样得到反馈、何种输入会失败？用一条动作、一条边界和预期结果核对；有数值规则时补单位与算例。[功能模板](task-templates.md#功能开发) |
| `prototype-code.md` | 灰盒要验证哪个假设，什么结果值得继续？一个循环从游戏入口走到结果。浏览器交互草图只证明该草图的表现，Unity 体验取目标项目证据。 |
| `gameplay-code.md` | 奖励、状态变化和可调值分别由谁拥有？按玩家动作推演一次重复或打断，再用运行值验证；需要表驱动时查[表接入](../../nova-project-integrate-table/SKILL.md)。 |
| `data-files.md` | 修改落在哪张权威表或项目配置，哪个消费者读到哪个版本？正式导出后，用真实行键和运行读值对齐。 |
| `ui-code.md` | 页面出现、禁用、重试、退出后分别能做什么？按目标设备核对真实输入、适配、语言和重复触发。[既有页面更新](../../nova-project-update-ui-view/SKILL.md) |
| `scene-files.md` | 场景和 Prefab 引用能否在 Editor 保存、重开并从真实入口加载？沿项目既有 Unity 编辑链修改。[场景与资源检查](../../../../Docs/Onboarding/VALIDATION.md#场景与资源检查) |
| `engine-code.md` | 接口的使用方、资源释放和性能热点在哪里？针对本次变化核对运行依赖与调用方，性能结论附前后同场景测量。 |
| `ai-code.md` | 玩家能否读懂游戏中敌人或 NPC 的意图？固定场景记录其决策条件、动作和反馈；帧预算从目标设备取得。 |
| `network-code.md` | 谁对状态负责？一次请求在断线、重发和恢复后怎样收口？核对双方真实响应、重复回调和退出。[网络业务接入](../../nova-project-integrate-network-api/SKILL.md) |
| `shader-code.md` | 效果在目标设备、画质与渲染路径上是否正确？视觉差异用截图，性能差异用同条件测量。 |
| `narrative.md` | 已确认的世界或角色设定是否与新对白冲突？区分已有设定、试写和玩家实际读到的文字，由项目负责人决定取舍。 |
| `test-standards.md` | 哪条玩家要求由哪种证据支持？标明实际执行的环境、输入、预期和结果；手感和易懂程度补玩者观察。[Unity 测试证据](../../../../Docs/Onboarding/VALIDATION.md#unity-测试前置与证据) |
| `skill-authoring.md` | 能否区分本次通过、实际失败和缺条件待验？维护者用通过、反例各一项走实际入口，记录未覆盖的层级。 |
| `agent-memory.md` | 哪些是该版本的临时状态，哪些是长期有效的设计依据？交接放项目原有资料，需要公开的框架知识按[知识边界](../../../../Docs/START_HERE.md#设计依据与历史知识)处理。 |

## 哪些检查由谁执行

表中名称分别来自 Claude Code 1.3.0 **直接配置的 15 项脚本**和 hongyuanc 独立版本配置的 **10 个 Python 动作**。同一事件可以注册多项；表列的是触发时机与意图，不表示两个宿主的输入和拦截能力等价。当前项目的 Codex 自动反馈与审查状态从 [Nova 自动反馈](../../../../Docs/Onboarding/NOVA_ISSUES.md#在-codex-任务开始时检查审查状态)读取，本文与离线检查器均不安装或注册钩子。[原版注册](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/settings.json) · [独立版注册](https://github.com/hongyuanc/codex-game-studios/blob/9ee0fe3f6cd3da20589193ad27d914389b53008a/.codex/hooks.json)

| 工作时机 | 原版直接注册脚本 | 独立版 Python 动作 | Nova 项目执行点 |
| --- | --- | --- | --- |
| 接手或恢复 | `session-start.sh`、`detect-gaps.sh` | `session-start`、`detect-gaps` | 打开项目已有简报和上次交接，先对版本、入口、未做的验证与下一位负责人。 |
| 提交或推送前 | `validate-commit.sh`、`validate-push.sh` | `validate-command` | 确有目标 Git 操作时，核对本次授权、目标和差异；工作室检查结果不授予 Git 或发布权限。 |
| 读写设计资料 | `validate-registry.sh`、`validate-write.sh`、`validate-read.sh` | 无专门对应动作 | 核对当前项目的权威正文、关联需求和实际文件范围；涉及 Unity 引用时走编辑器。 |
| 改完资源或工作流 | `validate-assets.sh`、`validate-skill-change.sh` | `validate-assets`、`validate-skill-change` | 项目组验收导出和实际加载，框架维护者核对工作流发现、调用和结果；资源格式检查覆盖不到运行表现。 |
| 等待操作人 | `notify.sh` | 无对应动作 | 在当前对话说明具体缺项；沿用项目自己的通知渠道和授权。 |
| 压缩上下文或收尾 | `pre-compact.sh`、`session-stop.sh` | `pre-compact`、`post-compact`、`session-stop` | 跨人或跨版本时由接手人回读构建号和未验条件；需要在 Codex 会话收尾时自动核对同版结果的项目，可[为指定会话启用交付检查](../../../../Docs/Onboarding/NOVA_ISSUES.md#在指定会话收尾时检查交付)。 |
| 委派和收回 | `log-agent.sh`、`log-agent-stop.sh`、`validate-agent-artifact.sh` | `subagent-start`、`subagent-stop` | 主责人可按原需求[逐件核对承诺交付的文件](#核对承诺交付的文件)，并复看证据内容。自审、独立评审、真人试玩分别注明。 |

JuckZ 的 1.3 适配只注册了可选的 `SessionStart`；hongyuanc 的插件清单声明 Skills，另外保有项目级钩子配置。确认当前宿主已经处理某个事件时，应有该次触发结果。Unity 编译、Play、构建和设备结论继续取自相应执行工具。[JuckZ 的注册](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.codex/hooks.json) · [独立版的插件清单](https://github.com/hongyuanc/codex-game-studios/blob/9ee0fe3f6cd3da20589193ad27d914389b53008a/plugins/codex-game-studios/.codex-plugin/plugin.json)

## 交接记录检查

需要向另一人或另一次会话交付试玩结论时，可用 [check-playtest.py](../scripts/check-playtest.py) 复核已有记录。人工验收可直接使用前述模板。需要机器检查时才整理 JSON；记录由项目持有，参与者用代号，无需上传。

在测试构建旁记录构建号、实际入口和目标任务。若玩家认知是待验证项，先给一个不透露解法的任务，记下玩家首次动作、求助或停顿和原话，再写设计解释。只有实施者自己走通时可记录一条 `runtime` 观察；独立试玩那一项仍为 `pending`。试玩确实发生但未达到条件时，保留实际观察并写 `missed`。较早版本的证据仍归原版本，当前版本待验。

由项目决定要观察哪类玩家、要验证的行为和判断条件。目标人群或可观察行为还没确定时，先填待验证的假设，在 `reason` 说明需要补的选择。多人或多轮可以重复同一条件，各写一条观察和匿名代号；一位玩家通过、另一位未达时，脚本保留两条结果，是否需要调整设计由项目判断。

下面是虚构的格式样例。将给定 JSON 保存为项目自有的 `handoff.json`，旁边放实际的非空文件 `play-note.txt`。复核真实任务时应使用本次构建的原始笔记、运行记录或已有截图。

```json
{
  "build": "demo-42",
  "checks": [
    {
      "criterion": "新玩家能从结算页自行重试",
      "kind": "independent-play",
      "result": "met",
      "build": "demo-42",
      "participant": "P1",
      "tester": "independent",
      "unaided": true,
      "observation": "首次操作的 P1 在结算页找到重试入口并重新开局，无人提示。",
      "evidence": "play-note.txt"
    },
    {
      "criterion": "退出重进后奖励仍为一份",
      "kind": "runtime",
      "result": "pending",
      "reason": "本次尚未在目标构建执行重进。"
    }
  ]
}
```

从当前已解析的 Framework 包中定位本 Skill 的 `scripts` 目录，使用 Python 3 标准库运行，不需要安装第三方库。命令中的记录路径换成项目实际文件路径。加上 `--build` 可核对接手人实际打开的版本。

```sh
python3 -B check-playtest.py /path/to/handoff.json --build demo-42
```

Windows 可使用 `py -3 -B check-playtest.py "C:\项目\handoff.json" --build demo-42`。离线脚本只读取显式记录并检查附件路径、类型和文件大小。附件使用记录所在目录及其子目录中的相对路径，需与记录一起移交。实际结算结果要查对应的运行记录，体验结论要回看本次玩家观察。

| 条件 | 记录要求 |
| --- | --- |
| 每条检查 | `criterion` 写需要判断的具体条件。`kind` 为 `runtime` 或 `independent-play`。`result` 为 `met`（已达）、`missed`（未达）或 `pending`（待验）。 |
| 已达或未达 | 行内 `build` 与顶层一致，`observation` 描述实际发生的事，`evidence` 指向可供人打开的非空文件。 |
| 独立试玩的已达或未达 | `participant` 是匿名代号。`tester: "independent"` 是记录人对试玩家独立于该项实现的声明。`unaided` 明确是否未获提示；靠提示完成不能作为独立完成。 |
| 待验 | 填具体的 `reason`。没有参与者或没有运行时，可以直接交接这个状态。 |

退出码 **0** 表示全部已列条目记为已达，字段、版本与附件引用通过检查。**1** 表示记录有效，仍有待验或未达项，上述示例应得到 1。**2** 表示输入无效、附件缺失或版本/结论矛盾。交接人对照原需求核实条目是否列全、类型是否填对。全部填成 `runtime` 只能交付运行观察。脚本无法鉴定附件真伪、核实人的身份或替代复看实际片段；向项目声明完成时由相应责任人复核原始证据。

## 需求验收与放行

要判断这一版能否交给下一阶段，先从项目原有需求单或验收表确定构建、范围和必须达成的条件，再找同一版本的 QA 结果。每条可以独立判断的条件使用一个稳定编号，注明它是否阻断当前阶段。项目没有任何可验需求时，指出查过的范围和缺失的输入。单人可以填写两份材料，团队可由需求负责人定范围、QA 记录观察、接手人复核附件。

人工复核可以沿用已有看板或文档。需要批量核对时，用 [check-qa.py](../scripts/check-qa.py) 读取两份显式提供的 UTF-8 JSON。第一份保留已确定的验收范围，第二份提供实际取得的结果。判定要求发生变化时为新条件分配可区分的编号或修订号，使旧观察仍可追溯。

下面是虚构的长稳测试。将第一段保存为 `scope.json`。

```json
{
  "build": "rc-08",
  "requirements": [
    {"id": "STAB-1", "criterion": "大厅连续运行 120 分钟且无崩溃", "blocking": true, "minMinutes": 120},
    {"id": "SAVE-1", "criterion": "重启后恢复已选语言", "blocking": true},
    {"id": "HUD-1", "criterion": "新旧两套提示图标的对比已整理", "blocking": false}
  ]
}
```

将第二段保存为 `results.json`。

```json
{
  "checks": [
    {"id": "STAB-1", "build": "rc-08", "result": "missed", "elapsedMinutes": 15,
     "observation": "第 15 分钟游戏崩溃，未能继续运行", "evidence": "soak.log"},
    {"id": "HUD-1", "build": "rc-08", "result": "pending", "reason": "尚缺旧版对比图"}
  ]
}
```

要演练这个例子，在结果文件同目录保存一个 `soak.log`，内容为 `演练样例 rc-08，第 15 分钟发生崩溃，记录在此结束。`。项目验收使用实际日志、录制或其他可复查的证据。从当前已解析 Framework 包内的本 Skill 脚本目录运行，将两个路径换成项目实际文件路径。

```sh
python3 -B check-qa.py /path/to/scope.json /path/to/results.json --build rc-08
```

Windows 可使用 `py -3 -B check-qa.py "C:\项目\scope.json" "C:\项目\results.json" --build rc-08`。本例会得到 `failed` 和退出码 1。输出同时列出 `STAB-1` 已失败、105 分钟未覆盖、`SAVE-1` 缺观察，以及建议项 `HUD-1` 待验。即使暂缺 `soak.log`，已报告的崩溃仍然阻断放行，并单独显示 `evidenceAvailable` 为 `false` 及 105 分钟未覆盖。

| 输入 | 填写与判断 |
| --- | --- |
| 验收清单 | `build` 用字符串保存构建号。`requirements` 可为空。每条填写唯一的 `id`、可观察的 `criterion` 和布尔值 `blocking`。只列建议项时仍缺放行依据。 |
| QA 结果 | `checks` 可为空。每条写清单中的 `id`、实际 `build` 和 `result`。`met` 或 `missed` 填写实际发生的 `observation`，用 `evidence` 指向附件。`pending` 填写 `reason`。同一编号可保留不同构建的记录，工具只核对目标构建的结果与附件。一个构建内保留一份结论。需独立验收多种设备或路径时，在清单中分别编号。 |
| 长稳条件 | 清单上的 `minMinutes` 是大于零的目标分钟数。结果的 `elapsedMinutes` 是实际连续观察的非负分钟数。提前结束且没有观察到故障时仍有未覆盖时长。若已观察到崩溃则记 `missed`，不足或未知的时长另列。 |
| 附件 | 结果文件旁或子目录里的非空普通文件，以相对路径填写。尚未取到附件时可暂不填路径，也可以填随后要补交的文件名。缺附件或空文件的 `met` 转为待验，`missed` 仍保留已报告的失败，均显示 `evidenceAvailable` 为 `false`。不同操作系统间的正斜杠和反斜杠都可作目录分隔符。指向上级目录、引用输入文件本身或其文件别名会报错。 |

| 输出 `status` | 退出码 | 接手人怎样处理 |
| --- | ---: | --- |
| `ready` | 0 | 同版记录中所有阻断条件均标为已达，附件引用有效，该条件约定的交付物也已逐件核对。建议项的结果仍逐条保留。接手人打开附件，核对原始内容和范围，由项目负责人作实际放行决定。 |
| `failed` | 1 | 至少一个阻断条件已有同版失败观察，或交付文件的实测摘要与记录不符。先处理具体失败项，缺附件和其他待验项逐项保留。 |
| `not_assessed` | 1 | 缺输入文件、范围为空、只有建议项、指定构建与清单不同，或仍缺同版阻断项观察。按具体原因补证。 |
| `invalid` | 2 | JSON 结构、编号、字段或附件路径约束有误。根据返回的原因修正本次输入。 |

脚本只读本机材料。附件是否真实支持该条件要由接手人复看。涉及真人体验的结论，继续沿用[试玩交接检查](#交接记录检查)并保留观察者与实际参与者的记录。

## 核对承诺交付的文件

当一条需求承诺交出多件文件时，在这条需求的 `deliverables` 里逐件写下名称。比如关卡负责人承诺交出关卡路线图和数值表，可在 `scope.json` 写入以下范围。

```json
{
  "build": "rc-08",
  "requirements": [
    {"id": "LEVEL-1", "criterion": "已交付首关路线图和数值表", "blocking": true,
     "deliverables": [{"path": "level/map.png"}, {"path": "level/balance.csv"}]}
  ]
}
```

交付方在本次构建的 `results.json` 逐件回报。下例只交回路线图，复制同名旧表到交接目录仍会显示数值表缺少同版回报。要验收文件确切版本，可在承诺或回报的文件条目中加入 `sha256` 字段，填写交付时取得的 64 位十六进制 SHA-256。

```json
{
  "checks": [
    {"id": "LEVEL-1", "build": "rc-08", "result": "met",
     "observation": "从本版工程导出首关路线图，已核对开局和终点",
     "evidence": "level-review.log", "deliverables": [{"path": "level/map.png"}]}
  ]
}
```

用上节同一条命令复核。两份清单的交付路径都相对**结果文件所在目录**，统一用具体文件名。每个文件条目只填 `path` 及可选的 `sha256`，构建号取自所属清单或结果。每个需求内，同一文件只能列一次。填了范围外文件、目录、输入清单自身、指向目录外的链接或重复别名会得到 `invalid`。没有文件交付约定时可省略整个字段。

逐件结果位于 `items[].deliverables`。`reported` 表示本次构建是否回报该路径。`verified` 表示已回报、文件非空且已填写的摘要全部相符。`missing`、`empty` 和 `unreported` 分别代表磁盘缺件、零字节和有文件但没有同版回报，对应条件仍待验。已观察到的故障继续保留。填写了摘要时，工具读取实际文件计算 SHA-256；`hash_mismatch` 表示文件与承诺或回报不符，对应条件按失败处理。只提供路径时能核对收到的文件及其同版回报，接手人仍需检查文件内容和质量。
