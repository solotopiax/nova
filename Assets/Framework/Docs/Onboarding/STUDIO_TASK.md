# 按已有任务确认制作交付

想知道某次制作任务完成了哪些评审、哪些职责已经交接时，可以在项目已有的 [QA 清单和结果](../../Agents/Skills/nova-project-development/references/studio-checks.md#需求验收与放行)中绑定制作条目。项目仍用原有方式验收、放行和发布。没有绑定的项目无需调整材料。

[任务核对工具](../../Agents/Tools/nova_studio_task.py)默认只在本机预览。只有本机已经授权[制作体系观测](NOVA_ISSUES.md)、运行的是当前已解析的仓库包、能匹配本工作区同版本的真实任务，且显式传入 `--record`，才会尝试记录。清单、构建号、文件、填写内容、评审意见和人员信息都留在本地。结果只按任务和条目汇总，不能用于评价个人。

## 从两项评审开始

1. 在项目根目录，按[当前包位置](../START_HERE.md#先确定框架位置与文档入口)替换 `<FrameworkRoot>`。用[本机反馈工具](../../Agents/Tools/nova_issues_agent.py)查看最近的任务，核对时间和操作，再取目标任务的 `turns[].id`。Windows 终端可将 `python3` 换成 `py -3`。

   ```sh
   python3 -B "<FrameworkRoot>/Agents/Tools/nova_issues_agent.py" --project "$PWD" status
   ```

2. 在同一任务的清单和结果中填入相同的 `studioTurn`。只有已由任务反馈钩子登记的编号可供记录。找不到任务或无法区分时，只做本地核对。下例里的编号仅用于演练。在项目自己的 QA 目录内，下面两段分别是 `scope.json` 和 `results.json`。

```json
{
  "studioTurn": "66666666666666666666666666666666",
  "build": "rc-08",
  "requirements": [
    {"id": "R1", "criterion": "需求包含可复现的验收步骤", "blocking": true,
     "studio": {"category": "review", "id": "QL-STORY-READY", "applicable": true}},
    {"id": "R2", "criterion": "关键分支都已有测试范围", "blocking": true,
     "studio": {"category": "review", "id": "QL-TEST-COVERAGE", "applicable": true}}
  ]
}
```

```json
{
  "studioTurn": "66666666666666666666666666666666",
  "checks": [
    {"id": "R1", "build": "rc-08", "result": "missed", "studioDecision": "returned",
     "observation": "退出后再进入的前置条件缺失", "evidence": "observation.log"}
  ]
}
```

3. 将实际评审依据放在结果文件旁的非空 `observation.log`，或修改 `evidence` 指向同目录或子目录中的实际凭据。先在项目根目录预览，核对条目和阶段。示例会显示两项应评、一项退回。另一项尚未评审，执行率为 1/2。重放示例不要带 `--record`。

```sh
python3 -B "<FrameworkRoot>/Agents/Tools/nova_studio_task.py" QA/scope.json QA/results.json
```

4. 真实任务确定范围后，可先用下方第一条命令登记应评项、必需职责、已启动的工作流或明确选中的品类卡。取得结果后再用第二条命令补充证据。重复运行保留同一次回执。若任务没有事先约定应评项或必需职责，在对应条目的 `studio` 中设置 `"required": false`，避免事后添加分母。

```sh
python3 -B "<FrameworkRoot>/Agents/Tools/nova_studio_task.py" QA/scope.json --record
python3 -B "<FrameworkRoot>/Agents/Tools/nova_studio_task.py" QA/scope.json QA/results.json --record
```

## 按结果交接

上面的预览和登记命令都会返回本机建议 `followUp`。同一条目取本次清单中最后一次核对。缺少同版结果时会列出工作流的验收要求，最新复验缺证时也保留待验。已有结果时按本版手册列出衔接条件，只有符合条件且仍属本次目标时才继续。评审退回时先修正再复评，职责交接缺接收单时保留待确认。建议不会启动下一项、代替接收人签收或批准上线。

例如，原型首次验收通过，后来又约定复验。保留首次凭据并追加复验条件后，用 `--record` 登记。如果新结果还没到，本轮收尾会提醒原型仍待验。补齐同版结果后再登记即可。只预览不会改变收尾状态，重交旧清单也不会覆盖更新的复验。待验不产生失败或交付上报。后台累计交付记录仍保留过去确认过的里程碑，当前能否放行要看最新验收材料。

例如，可玩的原型缺少真实玩家观察时，可按 `playtest-report` 安排试玩。能稳定复现的问题转到 `bug-report` 记录，尚不能复现的只列待补观察。确认本次里程碑还需要同版有效结果和接手人的明确决定。一项达标不能替其他项放行。

工作区已开启制作观测、当前轮已选用方法时，普通 [QA 检查](../../Agents/Skills/nova-project-development/scripts/check-qa.py)也可以沿用本轮编号。清单与结果须填写相同的 `studioTurn`，清单中全部条件都绑定同一个已选工作流，并且每条有同版观察及有效附件，整体结论为达标或失败。其他情况仍按独立检查处理。此关联仅复用一次检查回执，不增加执行或交付次数。只有显式使用上面的 `--record` 才登记制作条目结果。

## 不同条目的证据

每个验收条件只绑定一个 `studio` 对象。用 `category` 指明类别，`id` 填[随包目录](../../Agents/studio-catalog.json)中的准确编号。同名跨类分开核对，兼容旧名归到正式编号。沿用同版 QA 观察、非空附件和[逐件交付核对](../../Agents/Skills/nova-project-development/references/studio-checks.md#核对承诺交付的文件)。只有 `met` 或 `missed` 且有实际观察和附件时才识别执行。缺证或待验不计入交付。

| 类别 | 清单中的约定 | 结果与凭据 |
| --- | --- | --- |
| [专业评审](../../Agents/Skills/nova-project-development/references/studio-reviews.md) `review` | 明确填写 `applicable`，不适用填 `false`。 | 在对应的 `checks[]` 中写 `studioDecision`。通过用 `passed` 配合 `met`，退回用 `returned` 配合 `missed`，有依据但仍存疑用 `uncertain` 并保留实际观察。只有普通 QA 结果时不计评审结论。 |
| [工作流](../../Agents/Skills/nova-project-development/references/studio-workflows.md) `workflow` | 确定已经启动，并用 `criterion` 定义本次里程碑。 | 取得同版实际结果后记执行。已达且接手人确认约定目标时加 `"studioDecision": "milestone"` 记录交付。 |
| [品类卡](../../Agents/Skills/nova-project-development/references/studio-genres.md) `genre` | 填 `method` 为 `experiment` 或 `playtest`，指明已选卡的验证方式。 | 实验附观察证据。试玩的 `evidence` 指向[试玩交接记录](../../Agents/Skills/nova-project-development/references/studio-checks.md#交接记录检查)，在记录顶层另填 `genre` 为同卡编号。已作判断时，`studioDecision` 用 `validated` 配合 `met` 或 `rejected` 配合 `missed`。构建和试玩均不能证明已上线。 |
| [职责](../../Agents/Skills/nova-project-development/references/studio-roles.md) `role` | 通过 `deliverables` 约定实物，结果中逐件回报。 | 已达时，`evidence` 指向接收方的 JSON 确认单。填写同一 `studioTurn`、`build`、验收项 `id`、职责编号 `role` 和 `"accepted": true`。接收单须与实物分开，只能证明记录了交接，无法证明独立复核。 |
| [模板](../../Agents/Skills/nova-project-development/references/studio-templates.md) `template` | 例如选用 `story`，在 `studio` 中填入 `"fields": ["goal", "result"]`，用 `deliverables` 约定一份填写后的 JSON。 | 同版回报且实际交付。产物如 `{"template":"story","goal":"选择入口","result":"显示步骤"}`，必填栏须为有内容的文本。另附本次核对凭据。填写质量由接手人复核。 |

复评或复验工作流时，保留首次条件、观察和附件，在同一清单后面追加同条目、新验收编号的条件，在该条件的 `studio` 中加 `"recheck": true`，并追加相应的同版结果。首次结论和复核分开记录，复核不增加应评项。试点按同一已登记任务关联，不把跨工作区、跨轮次的记录合并成一次发布。

`preview` 表示只核对本机材料。`recorded` 表示本机已登记或已识别同一次记录，送达以服务端回执为准。`skipped` 表示本次无可登记结果，或任务、授权、包和队列条件不满足。输入无效时命令返回 2，修正材料后可重试。监测状态不改变原有 QA 结论。
