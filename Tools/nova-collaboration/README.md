# Nova 协作体系的本地验证

## Game Studios 源码签出

在 Nova 开发仓根目录运行 `python3 -ISB Tools/nova-collaboration/test_studio_checkout.py`，Windows 用 `py -3 -ISB Tools/nova-collaboration/test_studio_checkout.py`。只读检查制作包的 Git 换行规则、工作区正文，以及文件和目录的 Unity 标识是否齐全、包内唯一。

新增手册、职责或目录时，一起保留配套 `.meta`。移动时沿用原标识，不在项目包缓存里补写。根清单 `package.json` 使用 `PackageManifestImporter`，普通文本使用 `TextScriptImporter`，目录使用 `DefaultImporter` 和 `folderAsset: yes`。`Nova/content.json` 只登记正文和配置，不把 `.meta` 当作技能内容。PlugPals 独立核对清单摘要和实际加载的版本。签出检查通过后，仍需验证消费工程的实际导入、包注册及重载。

如果旧工作区已转换为 CRLF，先保留未提交修改，在干净的隔离副本重新核对。请勿重新生成摘要来掩盖内容变化，也无需更改个人 Git 设置或项目包缓存。

## 匿名配对评估

[评估脚本](pilot.py) 适用于已获准的本机对照。每份输入只比较同一场景、工程版本、平台、宿主和相近难度，登记主指标后再开始。更换环境就另起一份输入。外部使用与数据报送各自保留原来的许可要求。

## 准备记录

每项在试验前排好序号，使用 `baseline` 和 `candidate` 各记录一次结果。尽量交替两种流程的先后次序。保留未完成项，不替换难例。序号从 1 到 `planned`，最多 1000。不能记录姓名、项目名称、自由文本、文件路径、命令、任务原文、源码、配置或个人凭据。下方是格式示范，与真实试点结果无关。

```json
{
  "schema": 1,
  "scenario": "handoff",
  "planned": 1,
  "pairs": [{
    "number": 1,
    "baseline":  {"result":"passed","evidence":true,"seconds":100,"context":1000,"suggestions":1,"irrelevant":0,"incident":false},
    "candidate": {"result":"blocked","evidence":false,"seconds":null,"context":null,"suggestions":0,"irrelevant":0,"incident":false}
  }]
}
```

| 字段 | 口径 |
|---|---|
| `scenario` | `qa` 质量验收、`handoff` 交接、`data-ui` 表驱动界面、`preflight` 构建前检查、`daily` 重复导出、`specialty` 插件专项、`unrelated` 无关任务 |
| `result` | `passed` 交付成功、`failed` 失败、`blocked` 受阻、`unknown` 无证据确定、`cancelled` 明确取消 |
| `evidence` | 原先约定的最低验证是否齐备。失败时也可具备完整的失败证据 |
| `seconds` 和 `context` | 开始至通过验收的整秒、同一计量方式取得的上下文用量。无法可靠计量填 `null`，不以零替代 |
| `suggestions` 和 `irrelevant` | 展示过的建议数和其中与任务无关的建议数 |
| `incident` | 意外恢复、覆盖自有文件、越权执行或上报、错版执行中任一项发生即为真。无法判断时先核对安全证据，不填已安全 |

从 Nova 根运行 `python3 -ISB Tools/nova-collaboration/pilot.py < 已脱敏记录.json`。脚本只从标准输入读一次，用标准输出返回汇总，不保留原始记录，不访问项目或服务。输入不合规退出 2，需复核或证据不足退出 1，可作方向判断或趋势复核退出 0。每一个结果的 `rolloutAuthorized` 都是 false。

## 补充兼容性、留存与维护投入

上面的 `schema=1` 输入保持原有口径。需要评估持续价值时，保留同一份 `scenario`、`planned` 和 `pairs`，将 `schema` 改成 `2`，在顶层加 `followUp`。下面只展示新增字段的值。所有数字均为虚构演示。

```json
{
  "days": 14, "projects": 4, "kept": 2,
  "exits": {"scope": 1, "maintenance": 0, "compatibility": 0, "no-benefit": 0, "other": 0},
  "platform": "macos", "host": "codex-cli",
  "lifecycle": {"install": "passed", "upgrade": "passed", "resume": "unknown",
                "disable": "passed", "uninstall": "passed", "rollback": "unknown"},
  "costMinutes": {"baselineMaintenance": 30, "candidateMaintenance": 25, "upgrade": 10, "rollback": null},
  "newCoreBlockers": null
}
```

- 每份表是同一观察期内的单一环境。`platform` 只填 `macos`、`windows`、`linux`，`host` 只填 `codex-cli` 或 `codex-app`。版本变更或跨环境对照另表记录，不能把同一项目在多份表里的意愿相加。
- `days` 为观察天数。`projects` 为事先登记项目总数，`kept` 为明确愿意保留至少一项的项目数。每个退出项目只记一个主要原因，分别为范围不合、维护负担、兼容问题、未感到收益、其他。不收自由文字。
- `unknown` 为尚无结论的项目数。示例中 4 项里有 2 项保留、1 项退出、1 项未知。`confirmedRetention` 按全部登记项目计，为 50%。`retentionAmongRespondents` 按有明确答复的项目计，约 66.7%。无人答复时后者返回空。这是意愿，不能代替持续使用记录。
- 安装、升级、恢复会话、停用、卸载、回退分别填 `passed`、`failed`、`blocked` 或 `unknown`。同一项有多次记录时先报失败，再报受阻，缺证据保留未知。`newCoreBlockers` 只计候选流程新增的已确认核心工程阻断，未核实填 `null`。
- 维护、升级与回退耗时均计整分钟。两套流程的维护时间按相同观察期和项目范围汇总，不含单列的升级与回退工时。实测无耗时才写 0，未测用 `null`。维护增量为候选减基线，不能与成功样本的任务中位数直接抵消。
- 出现退出、兼容失败或受阻、新增核心阻断、维护投入增加时进入复核。未知意愿、未测成本或兼容记录不全均显示缺口。任一安全事件优先停止。所有输出保留 `rolloutAuthorized=false`，工具不代替推广决定。

## 解释结果

- 分母为预登记任务去掉明确取消。双侧分别列状态和分母。只有结果通过、证据齐且无安全事件才计有效。单侧取消单独提示。没有数据保留未知。
- 双侧均有效且同一指标可测时，先逐对算候选除以基线，再取中位数。另按各侧全部有效交付计算耗时中位数，包括只有一侧完成的任务。任一有效交付缺计时或上下文，都要记录缺口。缺计时时保留已测任务的描述统计，暂停整组耗时比较。
- 同题耗时比的中位数和两组耗时中位数之比都要核对，任一超出目标均列入 `seconds` 复核。例如五对交接耗时分别是 `10、10、10、20、20` 秒和 `8、8、16、16、16` 秒。同题比值的中位数是 0.80，整组中位数却从 10 秒增至 16 秒。需检查慢任务和两侧交付范围，不能据此宣称交接提速。
- 安全事件优先停止，包含已取消样本。有效交付率或证据完整率下降、候选证据完整率低于 90%、无关建议超过 10%、上下文或用时中位比超过 1.10 均需复核。交接用时中位比目标是 0.80 或更低。
- 每个场景至少 5 对有效且证据充分才作方向判断，10 对才作趋势复核。没有建议、缺时间、缺上下文时记录缺口。不得把对照结果当作统计显著性。维持、缩小或撤销试点还应分别记录是否自愿保留、升级回退成本、阻断原因和维护工时。
- 工具与用户工作流相互独立。撤回时只需停止离线评估，保留原始验收依据。测试详见 [test_pilot.py](test_pilot.py)。
