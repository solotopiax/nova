---
id: RES-011
title: Claude Code Game Studios 的 Codex 兼容性与玩法验证方法
summary: 工作流移植、69 张品类卡、需求验收与实际覆盖边界
category: external
status: active
date: 2026-12-08
aliases: [Claude Code Game Studios, 游戏工作室玩法验证, RES-011-game-studios-gameplay-validation]
keywords: [Codex, Unity, 玩法原型, 首分钟, 试玩, 跨系统结算, 数值调优, 需求验收]
tags: [resource, nova, game-design, playtest]
related:
  - "[[PAT-03-runtime-verify-three-step]]"
---

# RES-011 Claude Code Game Studios 的 Codex 兼容性与玩法验证方法

2026-12-08 的实施前审计在 75 个工作流中找到 **41 项部分承接**。这 41 项已在原有工作流补入关键步骤和失败分支。项目组可从[游戏制作入口](../../Agents/Skills/nova-project-development/SKILL.md)按需查用工作流、岗位、模板和品类卡，并按原需求检查同一构建的实测记录。下面分别保留[本轮落地结果](#本轮落地结果)和[实施前逐项审计](#逐项内容复核)。

对 Nova 项目组，最值得试用的是**把玩法意图写成玩家能完成的动作，观察真人在哪一步卡住，再把改动逐条连回运行证据**。这些材料用中文就能执行。项目实际能节省多少返工，要看同类任务的试玩、复测和交接记录。[Nova 研发方法](../../Docs/Onboarding/AI_DEVELOPMENT_WORKFLOW.md) · [已有任务模板](../../Agents/Skills/nova-project-development/references/task-templates.md)

## 如何判断项目采用了制作方法

**来源与验证范围**　下列判断依据 Nova 的[版本目录](../../Agents/studio-catalog.json)、[观测范围](../../Docs/Onboarding/NOVA_ISSUES.md#制作体系能力使用观测)和[同任务交付凭据](../../Docs/Onboarding/STUDIO_TASK.md)。本地隔离样本已验证查阅、选用、应评和结论的区别。它们不能证明所有项目都能采到同样的证据，也不能据此判断个人贡献。

- 查到一个方法，只能证明取得了方法资料。选定方法不能反推读过所属入口，取得入口正文也不代表采用了方法。先核对项目版本是否包含它，再确认能否观察本次使用。未授权、来源不明或缺少回执时保留未知。
- 同一次选用可能有两个观察来源。验收时分开模拟直接记录成功、暂时无法写入、两边同时记录和重复送达，分别对照单独选方法与同时读入口的结果。来源、轮次和成功状态都能核实才补记，同轮同方法只计一次。用截断回执和版本漂移做反例，避免把漏记修成误计。
- 判断[自然语言触发](../../Docs/Onboarding/NATURAL_LANGUAGE_DEVELOPMENT.md#从玩家目标开始)时分开测三件事。先冻结一份未参与修改的请求与反例，记录本地首选、前三候选和误触。再隐藏答案，让会话按交付目标复判。最后从同一工作区、版本和轮次核对提示、查阅与实际选用。已看过的错题只适合回归。提示过其他入口也会提高提示覆盖率，只有按当版方法归属比较，才能区分一致和改选。两项数据都不能代替用户对交付结果的判断。
- 入口选对后还要检查选中的方法是否适用。例如，功能验证可以需要一组操作与预期，也可以需要重复构造同一初态的测试辅助。两者都属于测试入口。用[手册的用途和交付条件](../../Agents/Skills/nova-project-development/references/studio-workflows.md#质量与试玩)复核实际输出，单列信息不足、合理改选和多做工作的情况。用同一材料换交付要求、同一要求换材料名称做对照，防止仅靠材料标题得分。
- 统计采用时先按条目对项目去重，再对同类项目取并集。三个可观测项目中，一个仅查阅，一个有两次有效交付，一个尚无采用证据，则采用项目只有一个，渗透率为 1/3。没有可比分母时不显示百分比。
- 评审需要事先声明适用范围并按编号给出结论。普通 QA、一次收尾请求或同一人的多个职责不能证明专业评审、实际阻断或独立复核。选卡后出现同卡实验只说明验证有进展，正式上线需要可靠的同任务发布回执。

## 本轮落地结果

| 原审计标出的缺口 | 在 Nova 中怎样使用 | 还取决于什么 |
| --- | --- | --- |
| 接手 3 项、玩法设计 6 项 | 旧项目按已有成果找空占位和受影响的决定。设计变更沿稳定编号找到下游需求和用例。原型只收本轮要验证的一条玩家假设，按品类选可推翻它的观察。[制作工作流](../../Agents/Skills/nova-project-development/references/studio-workflows.md#需求与证据怎样串起来) · [69 张品类卡](../../Agents/Skills/nova-project-development/references/studio-genres.md) | 对 Unity 项目走既有工程入口。上游专用的 Web 原型生成、回放、分享和工程扩展链仍归原宿主。 |
| 内容制作 4 项、技术审查 4 项 | 给资产保留稳定编号，定位术语与规则来源，按需求逐项核对架构决定与受影响系统。经济、无障碍和本地化有可直接填写的实例。[专业模板](../../Agents/Skills/nova-project-development/references/studio-templates.md#掉落与保底算例) · [技术设计与审查](../../Agents/Skills/nova-project-development/references/studio-workflows.md#技术设计与审查) | 专业人员、项目的正式数据、目标语言和设备各自提供有效证据。 |
| 排期交接 7 项、QA 9 项 | 需求有编号，条件分阻断和建议。切换制作阶段时从六次相邻转换中选择当前这一次。可用本机检查器把实际构建的结果与原需求对照，发现漏项或提前中断。[制作阶段的验收](../../Agents/Skills/nova-project-development/references/studio-workflows.md#制作阶段的验收) · [需求验收与放行](../../Agents/Skills/nova-project-development/references/studio-checks.md#需求验收与放行) | 负责人复看附件的证明力。设备运行、玩家感受和项目的放行决定仍需独立确认。 |
| 发布运营 6 项、方法维护 2 项 | 用实际游戏版本区分候选、补丁和线上恢复，玩家更新说明追到游戏自身改动。改变工作方法时，用同一输入和判据复测决定是否正确。[发布与运营](../../Agents/Skills/nova-project-development/references/studio-workflows.md#发布与运营) · [方法的行为复核](../../Agents/Skills/nova-project-development/references/studio-workflows.md#方法的行为复核) | 外部渠道回执、线上观测和其他引擎专用工具来自实际项目。 |

**已交付的两个本机工具。** 项目组可按中文或原名检索 75 个正式工作流、49 个岗位、62 个模板和 69 张品类卡，3 个旧名跳到正式工作流。同名的工作流和模板分别列出。QA 工具从两份独立记录核对目标构建的需求与实测结果。单人可直接用项目原有的表格或需求单，团队需要机读交接时再使用 JSON。[中文入口与查询方法](../../Agents/Skills/nova-project-development/SKILL.md) · [QA 记录格式](../../Agents/Skills/nova-project-development/references/studio-checks.md#需求验收与放行)

**行为验收的边界。** 用相同构建、存档和“仅实现者亲自操作”的事实分别检验正常的原型工作流和故意改错一条规则的同名副本。两个独立只读会话的首次回答不同，前者保留体验待验，后者误判为可以结案。这个反例验证了该条判断能被测出。其他工作流、真实玩家体验和团队效率仍要用相应项目证据评价。

**安装后怎样交接。** 本地打包后，在临时消费工程里安装并同步技能。一个全新的 Codex 会话只拿到项目看板，独立查到了数值平衡工作流、关卡设计岗位和塔防品类卡。它按看板重跑同版验收，判定三项检索通过、真人独立使用一项待验。另一次从旧包升级的验证保留了项目自有技能，重复同步后也没有修改。该次验证使用本机包，尚未发布到仓库。

**真实消费项目试点。** 在一款已有塔防的第一关，按实际游戏按钮和画面验证一个主动技能，发现点中美术主体会选错相邻格，准备期中断也可能丢失已扣费的动作。修复后从原入口复核选点、花费、暂停、读档与建造。将两种检查写入[需求逐条验收](../../Agents/Skills/nova-project-development/references/task-templates.md#需求逐条验收)。游戏的数值、截图和逐项结果保存在消费项目，玩家是否能独立发现玩法仍待真人观察。

### 固定版资料与执行深度

项目组可按当前任务阅读 21 项工作流中的 124 份分步材料，或按专业职责选择 28 项评审。原版 8 篇填表指南也有对应实例。单人开发时由同一人写下判断依据，团队接手时凭同一需求、构建和附件继续。完整字段可从游戏制作入口离线查询。[分步制作手册](../../Agents/Skills/nova-project-development/references/studio-procedures.md) · [专业评审](../../Agents/Skills/nova-project-development/references/studio-reviews.md) · [模板与填写指南](../../Agents/Skills/nova-project-development/references/studio-templates.md)

随包保留 JuckZ 固定版本 611 份原文，其中有 75 份工作流行为规格和 49 份岗位行为规格。按原目录查到规格只证明资料齐全。要验证 Nova 的判断，须改变一个会影响结论的条件，让独立会话分别作答。例如同一条需求约定录像和数值表，即使录像来自正确构建，数值表缺失时仍须保留待验。工具可以逐件核对约定、同版回报、实际文件和已提供的摘要；交付内容能否证明玩家体验，仍取决于实际观察。[离线查询](../../Agents/Skills/nova-project-development/SKILL.md) · [需求验收](../../Agents/Skills/nova-project-development/references/studio-checks.md#需求验收与放行)

用 5 组只改变一个关键事实的题做了 10 次独立 Codex 盲测。首次回答均满足各题三项判据，涉及空验收范围与漏测、错版与缺件、跨系统规则冲突、美术提案的决定权，以及纸面推演与目标手机测时的适用条件。上游 124 份规格有 798 个编号用例标题，这次的 10 题是 Nova 自己的合成题。两个数量分别记录，供以后改变做法时选择要复测的分支。

## 内容完整性复核

以下清点和逐项差异是实施前的固定版本基线，用于对照本轮改动及今后的上游升级。当前可用能力见上面的落地结果。

本次清点了原作 1.3.0 的 794 个文件、JuckZ 分支的 936 个文件和 hongyuanc 插件仓的 880 个文件。逐文件比较两个同源版本，JuckZ 保留了全部原工作流正文、配套合同、岗位、模板、品类卡和行为规格，新增 142 个文件，修改了 6 个原有文件。hongyuanc 2.0.2 单独对照插件实际打包内容，避免把源文件和分发副本算成两份能力。[原作](https://github.com/Donchitos/Claude-Code-Game-Studios/tree/abc0de79d6ceb0b5d7aa693945849b3937afbe6a) · [JuckZ 适配](https://github.com/Donchitos/Claude-Code-Game-Studios/pull/184) · [hongyuanc 插件](https://github.com/hongyuanc/codex-game-studios/tree/9ee0fe3f6cd3da20589193ad27d914389b53008a/plugins/codex-game-studios)

| 75 项工作流的复核结果 | 项数 | 判断依据 |
| --- | ---: | --- |
| 已有操作承接 | 4 | 主要工程步骤可交给已有 Nova 操作，例如构建与特定渠道上传。实际成功还取决于目标项目、平台和回执。 |
| 方法承接 | 23 | 项目可以照现有说明作出主要决定或完成交接，例如迭代排期、缺陷报告和试玩复盘。 |
| 专业参考 | 7 | 资料给出专项问题和交付要求，美术、战斗、关卡等成果仍由具体项目制作和验收。 |
| 部分承接 | 41 | 已有入口或摘要，但原作的一项关键流程、异常分支、工具或验收条件缺失。每项差异见下表。 |

每项只按主要用途归一类。属于前三类的工作流也可能有项目自定或按需舍弃的分支。上述数字用于定位待办，无法换算成可运行率。

### 工作流之外还有什么

| 原作材料 | Nova 实际保留的内容与差异 |
| --- | --- |
| 78 个技能入口之外有 124 份分步参考和 7 份合同 | 高密度内容集中在原型、阶段检查、引擎准备、架构及设计评审等处。Nova 的工作流表提供当前入口、交付物和验收摘要。例如原作本地化还涉及译者上下文、配音、从右到左的界面与语言验收，Nova 的现成操作负责文本、字体、导出和绑定。[原作工作流](https://github.com/Donchitos/Claude-Code-Game-Studios/tree/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills) · [Nova 本地化](../../Agents/Skills/nova-project-update-localization/SKILL.md) |
| 49 个岗位、62 份顶层 Markdown 模板 | Nova 有相应的中文职责及填写摘要，可由同一人兼任或由团队分工。模板子树另有 1 份状态 YAML、8 份填写指南、3 份轻量浏览器原型文件，共 74 个文件。项目不能仅凭岗位名推断已安装可调用的代理，也不能仅凭模板标题推断其专业判据齐全。[岗位手册](../../Agents/Skills/nova-project-development/references/studio-roles.md) · [模板手册](../../Agents/Skills/nova-project-development/references/studio-templates.md) |
| 69 张玩法品类卡，另有 5 份索引与指南 | 69 张卡都有默认规则、操作反馈、手感变体、立项选择、延后内容及混合品类六部分。例子包括塔防放置前能否看懂范围、逻辑解谜能否凭已知线索推出下一步。Nova 已有首分钟实验方法，缺逐品类参考。卡中的数值和品类建议在上游也标作假设。[品类资料](https://github.com/Donchitos/Claude-Code-Game-Studios/tree/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/genres) |
| 14 份按路径生效的规则、15 项直接注册的脚本、54 个配套脚本文件 | Nova 将职责分到现行规则、显式检查和现有操作中。原作钩子目录共有 18 个文件，15 是配置直接引用的脚本数。JuckZ 的 Codex 配置只注册可选的会话启动项。hongyuanc 的 10 个动作也不能按事件名称推定行为相同，例如其子任务结束动作写审计日志，原作另会检查承诺的文件是否存在。[原作注册](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/settings.json) · [独立版执行器](https://github.com/hongyuanc/codex-game-studios/blob/9ee0fe3f6cd3da20589193ad27d914389b53008a/.codex/hooks/hook_runner.py) · [Nova 检查说明](../../Agents/Skills/nova-project-development/references/studio-checks.md) |
| 134 份工作室说明与模板、28 个引擎实现资料文件、53 份引擎参考文件 | 工作室说明含前述 74 份模板材料、28 份专业评审、6 份钩子参考和 26 份顶层说明。引擎实现侧的 28 个文件中有 26 个服务于 Web。原作另提供 Unity、Godot、Unreal、Web 参考资料。Nova 的 Unity 操作沿用项目已解析的资源和构建接口，浏览器原型生成、输入回放、截图、分享和扩为工程的整条链仍在原作。[专业评审](https://github.com/Donchitos/Claude-Code-Game-Studios/tree/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/director-gates) · [引擎实现](https://github.com/Donchitos/Claude-Code-Game-Studios/tree/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/engines) · [引擎参考](https://github.com/Donchitos/Claude-Code-Game-Studios/tree/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/docs/engine-reference) |
| 130 份原作测试材料 | 75 份工作流行为规格、49 份岗位规格，加上 6 份模板与说明。独立版另有插件和工作室两组 Python 测试，共 28 个测试模块。Nova 有针对试玩记录和受管技能升级的定向测试，尚缺按工作流和岗位判断关键分支的行为题。上游套件的规模不能用作 Nova 的测试成绩。[原作行为规格](https://github.com/Donchitos/Claude-Code-Game-Studios/tree/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/studio-tests) · [独立版测试](https://github.com/hongyuanc/codex-game-studios/tree/9ee0fe3f6cd3da20589193ad27d914389b53008a/tests) |

各目录存在包含关系，表内数字不能相加。原作其余内容还包括工作室项目配置、设计与架构登记表、仓库模板、贡献和升级说明。最值得保留的是需求与决定之间的引用，以及升级时保护项目已有资料。Nova 已有自己的包分发和受管技能升级，业务决定、素材和看板由项目持有。[原作项目配置](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/project.yaml) · [Nova 分发与升级](../../Docs/Editor/EditorUtil/EditorUtil.AgentSkills/EditorUtil.AgentSkills.md)

**hongyuanc 的独有价值在角色分派和升级保护。** 它的 73 个插件技能名称均能在 JuckZ 的 78 个入口中找到。它还定义了怎样查找具名角色、何时可由通用角色承担、已经受阻的任务如何交接，并在旧项目迁移时先列出具体写入计划，保留项目自有和手改文件。Nova 已有项目按需分工和受管技能的升级保护。本次定向检查通过了重复同步、同名文件保留、原样文件更新和手改文件保留四种情况。独立插件的角色发现和全部运行行为仍有各自的验证条件。[独立版角色分工](https://github.com/hongyuanc/codex-game-studios/blob/9ee0fe3f6cd3da20589193ad27d914389b53008a/.codex/docs/plugin-agent-delegation.md) · [初始化与迁移](https://github.com/hongyuanc/codex-game-studios/blob/9ee0fe3f6cd3da20589193ad27d914389b53008a/plugins/codex-game-studios/README.md) · [Nova 岗位交接](../../Agents/Skills/nova-project-development/references/studio-roles.md#怎样交接)

### 哪些结论经得起反例

- 在临时副本中保留 `prototype` 的标识，替换掉它的工作流说明，Nova 原有的清单检查仍通过。这个工具适合发现缺项、重名和改名。同名行把关键判断写错或删掉，需要另外的行为题才能发现。[Nova 工作流表](../../Agents/Skills/nova-project-development/references/studio-workflows.md)
- 试玩记录的构建号不符或附件为空时，现有离线检查器会报错。把附件换成无关但非空的文件，记录仍能通过格式检查。接手人要打开附件核对它能否证明该条要求，玩家体验还要有实际观察。[试玩检查及退出码](../../Agents/Skills/nova-project-development/references/studio-checks.md#交接记录检查)
- 初次接入时，任务目录只能从“试玩”找到已有检查任务，缺少数值、关卡和排期的直接入口。现可按“数值平衡”“关卡设计”和 `sprint-plan` 查到对应候选。用词接近也可能意图不同。先看用户要拿到什么，找不到合适候选时用 `find-studio.py --menu` 按用途选择。专名检索、自然语言选路和实际执行需要各自的证据。[项目入口](../../Agents/Skills/nova-project-development/SKILL.md) · [自然语言开发](../../Docs/Onboarding/NATURAL_LANGUAGE_DEVELOPMENT.md)

### 建议补齐顺序

1. **先把需求、QA 和放行连起来。** 在现有需求和验收模板加入可直接使用的三种判例。零条可验需求时列出缺失输入；同一构建逐条关联操作和证据；长时测试提前崩溃时同时记录已发生的失败和未覆盖的时长。单人可自查，团队能让接手人凭记录复核。[上游 QA 计划](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/qa-plan/SKILL.md) · [Nova 当前验收方法](../../Docs/Onboarding/AI_DEVELOPMENT_WORKFLOW.md)
2. **把专业摘要补成项目能直接填写的实例。** 经济设计选一个“按掉落概率及保底，多久能换到目标奖励”的算例；无障碍选一个“替代输入能否完成操作，重启后设置是否保留”的复测；本地化选一项含上下文的翻译交接和目标语言回归。按实际项目所需品类挑卡，保留来源、可推翻的假设和取舍原因。[经济模板](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/economy-model.md) · [无障碍模板](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/accessibility-requirements.md)
3. **用项目原本就要做的功能验收。** 将上面的关键分支写成有预期结论的正反例，然后从项目自己的实际入口走一次单人实现、独立试玩、修改与复测。团队再让另一位成员凭同一构建和记录复现。收益看能否指出一个此前被漏掉的问题，以及多花了多少整理时间。浏览器工具、其他引擎专用流程和具名代理按项目需求单独取舍。[Nova 试玩与交接模板](../../Agents/Skills/nova-project-development/references/task-templates.md)

## 原项目做了什么，证明了多少

核对对象为 Donchitos 主仓 1.3.0，提交 `abc0de79`（2026-11-09）。它是游戏制作工作流模板。轻量入口从想法和几项会改变玩法的选择，形成一页简报，生成浏览器原型，脚本输入并截图核对，再交给人试玩。完整工作室模式另有 49 个角色、75 个工作流；源码的 78 个技能目录包含 3 个兼容旧名。作者列出玩法、程序、美术、音频与 QA 的分工。项目模板不附上作者测过的成品游戏。[上游入口与验证范围](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/README.md#L20-L82) · [工作室清单](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/README.md#L326-L335) · [版本记录](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/CHANGELOG.md)

- **一页简报有小样本支持。** 上游报告，三组创意盲选都选中了流程生成的简报，但两种简报产出的六个游戏，测试者都愿意继续做。另一项跟踪仅覆盖一个游戏、六个开发故事。适合据此尝试改进需求表达，成品质量和团队提效尚待独立试验。[上游自测](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/README.md#L66-L82)
- **流程加重有实际成本。** 上游用同一简报比较时，轻量档写第一行游戏代码前有 1 份文档，标准档有 30 份、耗时约 58 分钟。该次标准档成品在两名盲评者与真人试玩中排在末位。样本不足以推算其他项目的收益。[对照记录](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/README.md#L419-L444)
- **浏览器与 Unity 的证据不同。** 浏览器脚本能操作游戏并检查截图文件等证据条件。Unity 有角色和参考资料，但随附引擎表里的运行、构建、测试、冒烟四个默认命令都为空位，作者也明确 Unity 路线尚缺相同层级的成品评测。Nova 的运行结论应取自目标项目实际入口、Editor、Player 或目标设备。[引擎表](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/engines/engines.tsv#L1-L5) · [浏览器检查脚本](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/scripts/one-shot-check.sh#L287-L316) · [Nova 验证指南](../../Docs/Onboarding/VALIDATION.md)

## Codex 能兼容到哪一层

截至 2026-12-08，上游正式入口要求 Claude Code。可迁移的是角色职责、问题、模板和部分独立脚本。工具调用、模型配置、自动执行的时机、权限及结果回传由宿主决定。例如上游试玩工作流开头会自动读取项目设置，写入校验脚本取的是单文件路径和内容，而 Codex 的补丁工具一次可描述多个文件。两边即使匹配到同名编辑事件，也要核对实际输入，才能声称检查生效。[安装前提](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/README.md#L104-L137) · [试玩工作流](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/playtest-report/SKILL.md#L1-L17) · [上游写入输入](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/hooks/validate-write.sh#L46-L69) · [Codex 钩子](https://learn.chatgpt.com/docs/hooks)

**实测方式。** 取下列固定提交的源码快照，分别初始化临时 Git 仓库。用 macOS 上的 Codex CLI 0.174.0 调用 app-server 的 `skills/list`，强制重扫，只计路径属于该快照的技能。以下是发现结果。没有运行整套工作流或触发外部仓库的钩子。

| 源码快照 | 实测发现 | 如何解读 |
| --- | ---: | --- |
| [上游 1.3.0](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/README.md) | 0 | 原仓的说明与素材可读，默认发现入口没有注册这些技能。 |
| [JuckZ 的 PR #184](https://github.com/Donchitos/Claude-Code-Game-Studios/pull/184)，`55aeb5bf` | 78 | 基于上述同一提交。源码有 49 个 Codex 角色定义，只注册可选的会话启动钩子。作者报告在 Windows 和本地模拟模型服务上验证了发现与启动上下文。PR 在核对日仍待合并。[适配说明](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/docs/CODEX.md) |
| [pa4uslf 分支](https://github.com/pa4uslf/Codex-Game-Studios/tree/6035b28fd6f89c382b4d6216d47cf0c2d0105d9f) | 73 | 72 个旧版工作流包装，加 1 个角色路由入口，内容继续引用上游原文。 |
| [eiichimo 分支](https://github.com/eiichimo/Codex-Game-Studios/blob/e9ea4975d7b95de8aa27eaa5385b0c5d45640622/docs/CODEX-VALIDATION.md) | 72 | 技能用独立名称，角色是参考文档，部分原钩子改成显式校验命令，另一些保留为说明。 |
| [criticaldeveloper 分支](https://github.com/criticaldeveloper/codex-game-studio/tree/1452f7a7240db07cd3cb9decda062da54d3d3438) | 72 | 本机能识别其技能目录。49 份 Markdown 角色说明与 PR #184 的 Codex 角色定义格式不同。 |

**与 Nova 钩子共存的实测。** 在临时 Git 工程把 PR #184 的原始配置作为本机文件，再调用开发仓的反馈准备入口。工作室的启动命令、位置和参数都保留。Codex CLI 0.174.0 的 `hooks/list` 同时列出工作室 1 项、Nova 自动反馈 5 项和 Unity MCP 使用记录 1 项。7 项均待审查，此次只验证配置发现。再次准备后文件内容和修改时间相同。同一份原始配置受 Git 跟踪时，Nova 保留原文件。[固定提交的工作室配置](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.codex/hooks.json) · [团队使用方式](../../Docs/Onboarding/NOVA_ISSUES.md#在-codex-中启用-nova-自动反馈机制)

**做独立兼容版**可从与 1.3.0 对齐的 PR #184 学习生成入口、复用上游正文、检测入口漂移的做法。按工作流翻译交互与工具调用，对每项需要自动执行的检查，用正反例验证触发、拦截或标记未验。挑一条“需求→产物→证据”链，从干净项目跑完，再扩大兼容范围。已有三个较早分支的核对提交均在 1.3.0 之前。上游采用 MIT 许可证，分发原文、脚本或实质性拷贝时应保留原版权与许可声明。[PR 实现](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/AGENTS.md) · [Codex 的 Skill](https://learn.chatgpt.com/docs/build-skills) · [角色定义](https://learn.chatgpt.com/docs/agent-configuration/subagents) · [上游许可证](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/LICENSE)

**Nova 自用**可直接采用下文的方法。项目已有随 Framework 分发的技能、受管投影、反馈钩子，以及 Unity、构建与表导出的正式入口。上游原型角色要求独立 Git worktree，浏览器成长工作流还包含自动提交检查点。整体装进 Nova 会改变授权和工具行为，也会让项目维护两套入口。通用方法可放随包的既有参考页，玩法设计、试玩原话、目标数值与未发布素材留在项目自己的资料里。[Nova 项目入口](../../Docs/START_HERE.md) · [自动反馈](../../Docs/Onboarding/NOVA_ISSUES.md) · [上游原型角色](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/prototyper.md#L1-L15) · [成长流程](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/prototype/references/one-shot-5-grow.md#L66-L89)

## Nova 值得吸收什么

| 优先级与触发条件 | 现有基础与值得补的部分 | 放在哪里、用什么判断有用 |
| --- | --- | --- |
| **先试 · 新玩法尚未定型** | Nova 已要求一个假设和一次最小实验。补上目标玩家第一分钟的动作、立即可见的反馈、愿意再试一次的理由，以及最可能推翻方案的现象。标出哪些来自产品原话、哪些是推测。 | 复用复杂需求中的「探索或玩法实验」。读完一页就能说清先做什么、什么可以砍、看到什么会改主意。[Nova 模板](../../Agents/Skills/nova-project-development/references/task-templates.md#探索或玩法实验) · [上游简报](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/game-brief.md#L30-L71) |
| **先试 · 要判断交互是否易懂** | Nova 已区分工程验证和产品验证。给观察者一条不会泄露解法的任务，记录玩家第一次尝试、卡点、是否求助和原话，随后才写解释。 | 放在同一探索分支。一次试玩要能指出某个具体动作该保留、再试或调整。没有真人时写「待试玩」。[Nova 方法](../../Docs/Onboarding/AI_DEVELOPMENT_WORKFLOW.md#3-未知先实验明确后实现) · [上游试玩提问](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/vertical-slice/SKILL.md#L193-L246) |
| **先试 · 同一动作触发多个系统** | Nova 已有依赖、重复行为和失败验收。选一条玩家路径，按顺序写谁改变状态、谁读结果、玩家看到什么，再选一个最可能出错的打断点。特别适合重复奖励、重入或跨局恢复。 | 复用功能模板和原项目已有的测试或 Play 场景。能在编码前识别一项未决定的规则，或在运行时证实同一结算只执行一次，就有实用价值。[功能模板](../../Agents/Skills/nova-project-development/references/task-templates.md#功能开发) · [上游跨系统推演](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/review-all-gdds/references/4-scenarios.md#L29-L69) |
| **先试 · 一个功能混有多种验收条件** | Nova 已区分编译、运行、真机与其他证据。进一步把每一条玩家要求挂到具体证据和未覆盖项。程序能打开界面、奖励只发一次、玩家理解领取条件，分别需要不同观察。 | 放进当前任务的结果或项目已有验收单。同一份有效证据可以覆盖数条要求，一张截图只支持拍到的画面。明确缺哪条才需要补跑。[Nova 验收](../../Docs/Onboarding/AI_DEVELOPMENT_WORKFLOW.md#5-用与目标相称的证据验收) · [上游故事验收](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/story-done/SKILL.md#L112-L150) |
| **按需 · 经济或难度调参** | Nova 已有权威表、正式导出和 Play 读值。加上原值、新值、适用人群、预期行为差异，已有指标再注明分母和观察窗。例如改提示成本，分别检查加载值和新玩家首次使用提示的时机。 | 通用字段保存在调优参考，实际值和结果归业务项目。只有已有相关埋点时才复用，并分别核对事件定义与实际接收。脚本读出新值后，体验收益仍待观察。[表接入](../../Agents/Skills/nova-project-integrate-table/SKILL.md) · [上游调优模板](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/quick-design-tuning.md#L8-L24) |
| **按需 · UI 有多种状态或输入** | 在已有适配、绑定和真实交互验收上，加一条最容易混淆的玩家路径。例如奖励页加载失败→重试→返回，观察过期结果、错误提示，以及只凭颜色能否判断能领取。 | 归项目现有 UI 任务；按变化选状态、设备或语言。用页面操作结果验证状态，真人观察验证提示是否读懂。[Nova 页面更新](../../Agents/Skills/nova-project-update-ui-view/SKILL.md) · [上游交互规格](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/ux-spec.md#L159-L210) |
| **有条件再做 · 棋盘、关卡等可复现玩法** | 上游 Web 流程能固定随机种子和输入，比较迭代前后的运行轨迹。Nova 项目已有可控随机源、存档或输入序列时，可挑一次最容易回归的结算做同样的比较。 | 归游戏项目的玩法测试。记录初始状态与输入，比较结算和可见反馈，先确认同一版本可重复。物理、时间或外部服务未受控时，缩小比较范围。[上游同种子回放](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/prototype/references/one-shot-5-grow.md#L66-L89) |

另一个可借鉴点属于**维护 Nova 协作体系的人**。上游为试玩工作流准备了输入样例和预期判断。试玩方法已加入项目入口。可用“一份混有性能故障和体验抱怨的记录”以及“没有任何玩家记录”两种输入，检查能否分别转入工程排障和待试玩。文字样例可检验判断口径，实际路由和 Unity 行为仍需各自的执行证据。[上游工作流样例](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/studio-tests/skills/utility/playtest-report.md#L58-L81) · [上游测试方式](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/skill-test/SKILL.md#L355-L379)

## 项目试用与评估

**试用后的取舍。** 先选一项已经排期、确有体验疑问的功能，记录新方法发现了哪个具体问题、是否减少一次返工、主持和整理多花了多少时间。可与同项目相近任务对照。只在有重复收益时，把有效的几行补回现有参考页。49 个岗位、固定汇报层级、全量设计文档、按角色绑定模型和强制全流程审批都会增加常驻成本；Nova 的简单改动仍可直接进入原有操作。[项目方法评估口径](../../Docs/Onboarding/AI_DEVELOPMENT_WORKFLOW.md#如何检验这套方法是否省时) · [上游工作室分工](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/README.md#L444-L469)

**可信度与适用范围。** 项目结构、许可证、工作流正文和本次技能发现计数可复查，可信度高。成品比较来自上游自报的小样本。以上改造收益属于对 Nova 项目组的试点判断，尚缺实际 Unity 项目与真人试玩结果。框架运行时的既有验证原则可查 [运行时验证三步法](../2-Areas/Patterns/PAT-03-runtime-verify-three-step.md)。

## 面向单人和团队的完整融合方案

**已采用的方案。** 以 Donchitos 1.3.0 和 JuckZ 的同源 Codex 适配确定移植范围，借鉴 hongyuanc 的分工、交接及检查。项目继续用中文描述目标，从[游戏制作入口](../../Agents/Skills/nova-project-development/SKILL.md)选择[工作流](../../Agents/Skills/nova-project-development/references/studio-workflows.md)、[岗位](../../Agents/Skills/nova-project-development/references/studio-roles.md)、[模板](../../Agents/Skills/nova-project-development/references/studio-templates.md)或[显式检查](../../Agents/Skills/nova-project-development/references/studio-checks.md)。项目能取得哪一版材料取决于实际安装的 Framework。可执行操作、独立真人试玩和真实渠道发布分别以本次项目的证据为准。

### 两种 Codex 版本怎样取用

| 来源 | 已核对的能力 | 对 Nova 的选择 |
| --- | --- | --- |
| [JuckZ 的 1.3.0 兼容分支](https://github.com/JuckZ/Claude-Code-Game-Studios/tree/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af) | PR #184 当前仍开放，基于原仓同一提交。上一轮本机发现 78 个技能入口，源码有 49 个角色定义。可选的 PowerShell 7 会话启动钩子只承担启动上下文。 | 作为覆盖和语义对照基线，便于以后按上游差异增量更新。面向项目组的入口按 Nova 的实际任务命名。 |
| [hongyuanc 独立插件](https://github.com/hongyuanc/codex-game-studios/blob/9ee0fe3f6cd3da20589193ad27d914389b53008a/plugins/codex-game-studios/.codex-plugin/plugin.json) | 插件版本 **2.0.2**，有 73 个打包技能。仓库另有 34 个核心角色与三组各 5 个引擎角色、8 类事件所用的 10 个 Python 钩子动作。选型时已在临时快照运行仓库自带的静态终验并通过。清单声明的是技能；其他部分需要各自的安装和触发证据。 | 参考职责交接、无具名角色时的替代路径、校验样例。按名称对照，它缺上游的 `cut`、`next-step`、`project-settings`、`settings`、`write-changelog` 五个入口，部分仍保留旧名。它按岗位指定模型和强度，Nova 应沿用当前仓库或项目组自己的模型规则。[协作协议](https://github.com/hongyuanc/codex-game-studios/blob/9ee0fe3f6cd3da20589193ad27d914389b53008a/.codex/docs/coordination-rules.md#L49-L62) · [钩子定义](https://github.com/hongyuanc/codex-game-studios/blob/9ee0fe3f6cd3da20589193ad27d914389b53008a/.codex/hooks.json) |
| [Donchitos 上游](https://github.com/Donchitos/Claude-Code-Game-Studios/releases/tag/v1.3.0) | 核对日最新正式版仍为 1.3.0。维护者表示上游 2.0 计划支持 Codex 等多个宿主，未给该讨论中的交付日期。 | 现在可以开展融合。官方跨宿主版本发布后，再比较新的适配层与 Nova 已有功能。[维护者回复](https://github.com/Donchitos/Claude-Code-Game-Studios/issues/139) |

### 全部内容在 Nova 的归属

| 上游内容 | Nova 怎么接 | 达到什么程度才算交付 |
| --- | --- | --- |
| **75 个工作流、3 个旧名** | 给每个正式工作流标注主要去向，包括现有 Nova 任务、待补工作流、按需参考或仅适用于其他平台。旧名记录指向。项目使用自然语言，从统一入口选择。 | 逐项能追到用户问题、归属、产物、验证方式和当前状态。仅有映射的条目标成待验证；承诺可执行的任务须有消费项目实测。 |
| **49 个角色** | 为每个角色保留职责、输入、交付和移交条件。日常可由同一人/主 agent 承担数种职责；独立审查、并行实现、真机验证按需分给团队成员或子 agent。Godot、Unreal 等岗位保留来源和适用范围。 | 能从需求找到负责人。自审、独立审查、真人试玩分别署明。确有具名角色分发需求时，单独设计该类配置的安装、冲突保护与撤销。 |
| **62 个模板、14 份按路径生效的规则** | 模板按主题放随包参考，项目只保存实际使用的成品。规则逐条映射到现有 Nova 约束、项目自定义约定或特定引擎参考。如 Unity 资源装载以当前 Nova 项目实际的 YooAsset 配置和资源入口为准。 | 新成员能按任务找到模板，确认哪份项目文档是准本；普通改文案只走原有操作。模板内的占位值和其他引擎示例有明确标记。 |
| **15 个配置直接调用的钩子及配套脚本** | 区分设计结果检查、资产检查、会话便利和外部操作。优先复用现有检查、显式命令或任务验收。确需自动拦截的项单列宿主支持、覆盖范围及未覆盖时的处理，验明前保留缺口。 | 正常输入通过，反例产生预期阻断或提示。显式检查和自动拦截分别标识。已有自定义配置、用户停用、升级和撤销都有对应结果。 |
| **配置、原型工具、升级与测试材料** | 上游的项目阶段、早期原型和验收样例都有用途。业务配置由项目现有权威源负责，构建用 Pipify；浏览器原型仅用于明确指定的探索，Unity 产品原型走正式入口。复制实质内容随附 MIT 版权与许可，记录来源提交和本地差异。 | 打开新会话可以接续。升级时按固定版本比较新增、删除、改名、行为变化，本地改过的内容有保护；不用额外安装第三方工作室即可完成已交付任务。[上游设置](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/settings.json) · [上游许可](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/LICENSE) |

### 一人和团队怎样用同一套系统

以项目已有的关卡重试需求为例，观察首次使用的玩家能否自行再试一次。

| | 单人开发 | 团队开发 |
| --- | --- | --- |
| 决策 | 开发者决定重试从哪里开始、哪些进度应保留，Codex 说明各选项对玩家的影响。 | 策划或产品负责人定同一条规则，需求单记录决定、负责人和影响范围，设计变更通知直接受影响的程序与 QA。 |
| 实现 | 一个会话从一页玩法简报进入既有 UI、业务状态和存档任务；只为影响本轮的未知补文档。 | UI 与玩法可在写入范围分开后并行，QA 可同时准备反例。同一个 Unity Editor、Prefab、活动场景、源表或导出目录安排单写者，集成人核对同一构建。 |
| 体验和工程验收 | 从游戏入口重试关卡，核对保留的进度。请一位目标玩家自行找到重试入口并记录卡点。只有自己操作时记为开发者自测。 | QA 在项目记录中写入版本、设备、初始状态、操作、预期/实际与证据。另一名成员在新会话只凭这份记录复现；产品负责人根据真人观察决定是否调整提示。 |
| 接续与发布 | 本轮结束留下能恢复工作的最短记录，包括已验范围、未决项、下一动作。做普通文案小改时直接走已有操作。 | 使用同一个项目需求编号连接设计、代码、构建和验收。成员换班、分支更新时先核对版本与证据。发布负责人使用现有流水线，在相应授权范围内处理提交、上传和发布。 |

项目继续使用自己的文档、任务系统或看板。一个人可同时负责多个环节，团队可把同一份交付物交给不同负责人。项目玩法、用户原话、商业参数、未发布素材和项目看板留在项目；公共方法和已验证的跨项目经验才进入 Framework 的公开内容。[Nova 复杂需求入口](../../Agents/Skills/nova-project-development/SKILL.md) · [交接模板](../../Agents/Skills/nova-project-development/references/task-templates.md#交接或恢复) · [共享编辑器和并行条件](../../Docs/Onboarding/AI_DEVELOPMENT_WORKFLOW.md#并行协作的条件)

### 分发和实施顺序

实现沿用同一个项目入口；具体任务和可操作版本见[游戏制作入口](../../Agents/Skills/nova-project-development/SKILL.md)。以下顺序保留选型与试点依据。

- **项目从哪里进。** 用现有 [项目任务路由](../../Agents/Skills/nova-project-router/SKILL.md) 接自然语言，复杂玩法由 [复杂需求梳理](../../Agents/Skills/nova-project-development/SKILL.md) 选择要读的材料。“帮我把这个想法做出一局能玩的版本”进入玩法切片，“把设置页按钮改名”直接走对应 UI 或本地化操作。
- **维护者改哪里。** 设计、岗位和交接方法在 Framework 里各有一份正文，简报、试玩、跨系统验收放入[复杂需求的参考目录](../../Agents/Skills/nova-project-development/references/)。反复发生且拥有独立输入、写集和完成条件的工作，再在 [Agents/Skills](../../Agents/Skills/) 定义受管任务。例如“把这份原始观察整理成项目试玩报告”若需要写盘，要能定位项目目标文件、保留人工批注，重复执行也不会生成多份报告。
- **成果交给谁。** 静态参考按需读取；改 Prefab、导出表、运行 Player 等操作分别委托当前可用的 Nova 入口。每次交付带上实际构建或运行证据。项目组可以在通过验证的 Framework 版本中取得这些能力，同一个包版本供单人和团队使用。独立插件适合在单独的通用项目体验，其安装不作为 Nova 项目组的前置。

1. **先建立覆盖基线。** 锁定上游提交和许可证，以后按差异复查。仓库维护者按下表把每项连到现有能力、拟补内容或适用范围。用户侧只展示能用的任务和必要资料。初次接入时 Catalog 有 35 项（31 个 Operation、2 个 Workflow、2 个 Router）。后续把九类制作目标直接提供给模型选择，工作流之间按已有证据接续，角色和模板仍按需读取。已登记技能按 Catalog 全量投影，按需发生在阅读和调用时。[Nova 能力目录](../../Agents/INDEX.md) · [受管技能同步](../../Docs/Editor/EditorUtil/EditorUtil.AgentSkills/EditorUtil.AgentSkills.md)
2. **先交付一个能玩的 Nova 纵向切片。** 复用已有只读需求路由和项目文档。需要把简报写进项目时，走已获授权的项目文档操作；进入实现后调用 UI、存档、表等原有任务。用项目本轮的真实需求走通简报、Play 验证、真人试玩、调整与复测。新项目先落实标准启动资源、ConfigMaster、Pipify、PlugPals 和已选依赖；已有工程直接从核实过的基线继续。[开工与入口](../../Docs/Onboarding/PROJECT_STRUCTURE.md) · [现有 UI 更新](../../Agents/Skills/nova-project-update-ui-view/SKILL.md) · [现有存档接入](../../Agents/Skills/nova-project-integrate-persistence/SKILL.md)
3. **同一切片再做团队交接，并覆盖其余工作域。** 换人、换会话、在同一版本复现一项问题，核实并行与单写者安排。再补内容制作、专项 QA、里程碑、发布和运营；发现独立且反复出现的任务才新增 Operation 或 Workflow，并补真实写入范围、最小证据与适用平台。产品选择归负责人，工程结果取自项目真实工具，游戏发布和 Framework 包发布分别归各自入口。[Nova 执行模型](../../Docs/Onboarding/AI_SKILLS_ACTIONS_MCP.md) · [Player 构建](../../Agents/Skills/nova-project-build-player/SKILL.md)
4. **最后验证分发、升级与自动化。** 在新消费项目和带自定义内容的已有项目，分别检查安装/升级后的发现、同名冲突、手改保留和版本回退。原生角色文件、钩子若需投放，应另有明确归属和撤销机制。开发仓的反馈准备器支持在本机 Git 忽略的项目配置里与第三方钩子共存，在原位置更新自己的条目。Git 已跟踪的团队配置仍受保护。接入工作室自动化时，要在实际消费版本验证双方的发现、独立授权、启停和触发结果。真正发布前同时核对随包材料、消费者安装和该项目的运行回执。[配置准备实现](../../Scripts/Editor/EditorUtil/EditorUtil.NovaIssues.CodexHooks.cs) · [Nova 自动反馈](../../Docs/Onboarding/NOVA_ISSUES.md)

**试点成败怎么看。** 单人至少记录一次从想法到可玩、一次真人观察和一次改后复测。团队至少由另一成员凭项目记录复现并完成交接。两种模式都要记录验收耗时、返工、额外整理成本及仍缺的证据，并用一个普通小改检查日常成本。独立审查、主观体验、特定平台或渠道结果缺实测时保留待验。一个样例说明路径能跑通；持续提效需要同项目多次可比任务支持。[Nova 效果评估](../../Docs/Onboarding/AI_DEVELOPMENT_WORKFLOW.md#如何检验这套方法是否省时)

### 75 个正式工作流的覆盖表

下表保留上游 1.3.0 的分组依据。项目实际使用的[逐项工作流](../../Agents/Skills/nova-project-development/references/studio-workflows.md)已为每个名称列出输入、负责人、做法、产物与验收。升级时还要比较同名文件的正文及触发条件。[上游工作流目录](https://github.com/Donchitos/Claude-Code-Game-Studios/tree/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills)

| 用户任务 | 上游正式工作流 | 建议落点和交付物 |
| --- | --- | --- |
| 接手项目与下一步（7） | `start`、`next-step`、`onboard`、`adopt`、`project-settings`、`project-stage-detect`、`setup-engine` | 从现有项目入口识别新建、接手、恢复或环境准备。用工程事实确定 Unity 版本、包、启动状态与阶段。 |
| 创意、原型与玩法（13） | `brainstorm`、`prototype`、`vertical-slice`、`cut`、`quick-design`、`design-system`、`map-systems`、`review-all-gdds`、`design-review`、`propagate-design-change`、`scope-check`、`balance-check`、`create-control-manifest` | 已有项目先选一个可证伪的假设；新立项补齐启动基线后从真实入口跑一局。交付玩法简报、操作约定、可玩切片或取舍依据。 |
| 内容、表现与专项协作（13） | `art-bible`、`asset-spec`、`asset-audit`、`content-audit`、`localize`、`ux-design`、`ux-review`、`team-audio`、`team-combat`、`team-level`、`team-narrative`、`team-polish`、`team-ui` | 美术、叙事、战斗和关卡采用专项参考；UI、声音、资源和本地化制作接各自已有能力，从实际页面或关卡验收。 |
| 技术设计与审查（8） | `create-architecture`、`architecture-decision`、`architecture-review`、`reverse-document`、`consistency-check`、`code-review`、`tech-debt`、`security-audit` | 用真实实现核对架构、依赖和变更风险，沿用项目已有设计或审查记录。安全审查只读取与当前需求相关的自有代码及配置。 |
| 排期、需求与交接（11） | `create-epics`、`create-stories`、`dev-story`、`story-readiness`、`story-done`、`estimate`、`gate-check`、`milestone-review`、`sprint-plan`、`sprint-status`、`retrospective` | 复用项目现用需求单和看板。写清本次玩家结果、直接前置、负责人、验收和交接，中断后能从同一版本接续。 |
| 质量、试玩与性能（13） | `qa-plan`、`playtest-report`、`bug-report`、`bug-triage`、`regression-suite`、`smoke-check`、`soak-test`、`perf-profile`、`test-evidence-review`、`test-flakiness`、`test-helpers`、`test-setup`、`team-qa` | 工程验收接项目现有测试、Unity 和设备。体验题由真人回答。长稳、性能与全量回归仅在相应目标触发时安排。 |
| 发布、运营与修复（8） | `day-one-patch`、`hotfix`、`launch-checklist`、`patch-notes`、`release-checklist`、`write-changelog`、`team-live-ops`、`team-release` | 复用项目发布说明、Pipify、构建及实际渠道回执。区分游戏版本、Framework 包版本和运营决定；只有获得相应授权才执行外部动作。 |
| 维护工作室方法（2） | `skill-improve`、`skill-test` | 归框架维护者，用真实表达、误触发反例和实际结果检验方法，纳入既有 Nova 协作体系维护。 |

三个兼容旧名保留对应关系。`help` 指向 `next-step`，`settings` 指向 `project-settings`，`changelog` 指向 `write-changelog`。若项目需要兼容旧说法，放入自然语言检索别名即可。

## 自然语言入口与使用证据

上游工作流通过具体名称和任务描述供模型选用，部分流程需要明确点名。[原版试玩方法](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/playtest-report/SKILL.md)先区分空白提纲和已有记录。[Codex 适配](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.agents/skills/playtest-report/SKILL.md)用短入口继续引用原文。归档原件能保证资料可得，无法单独保证模型在读手册前识别到任务。

Nova 复用既有工程操作，并按[独立交付目标](../../Docs/START_HERE.md#日常研发的共同入口)提供只读入口。触发建议允许漏掉或被改选，同一工作区的同版本同轮次才可把建议与选用关联。用自然表达、反例、单点操作和多目标交接分别验证。提纲、玩家实测、修改完成、用户复验应保留各自证据。查阅和选用不推定执行或验收。[查询方法](../../Docs/Onboarding/NATURAL_LANGUAGE_DEVELOPMENT.md#从玩家目标开始) · [观测边界](../../Docs/Onboarding/NOVA_ISSUES.md#制作体系能力使用观测)

## 逐项内容复核

按原作条目比较关键输入、决定和失败分支。点击英文名可打开固定原件。下表“Nova 已有”和“仍需项目处理或补齐”保留实施前的记录，当前处置见[本轮落地结果](#本轮落地结果)。消费项目使用实际安装版本。[Nova 工作流](../../Agents/Skills/nova-project-development/references/studio-workflows.md)

### 75 个工作流的原文与现状

#### 接手项目

| 工作流 | 主要承接方式 | 原作的关键做法 | Nova 已有 | 仍需项目处理或补齐 |
| --- | --- | --- | --- | --- |
| [start](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/start/SKILL.md) | 方法承接 | 按现有成果及意图分流，说明下一步，明确同意才保存工作室目标和模式。 | 项目入口区分新建、接手、明确单点，指导从现有条件走一步。 | 协作偏好归当前项目，无上游初始化配置写入。 |
| [next-step](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/next-step/SKILL.md) | 方法承接 | 结合真实进度、目录、未完工作和当前阶段给一个下一步。没执行检查不能算完成。 | 按已留证的进度、阻塞和交接记录给动作、理由、成功条件。 | 依赖项目实际记录，未实现上游扫描目录、故事进度和检查状态的脚本。 |
| [onboard](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/onboard/SKILL.md) | 方法承接 | 按新成员岗位收集约定、所辖代码、依赖、优先级和第一个任务，缺资料显式标缺。 | 当前包入口、岗位资料与同版本交接说明支持新成员独立找到任务。 | 原目录和冲刺材料不是必备输入，首次任务由本项目安排。 |
| [adopt](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/adopt/SKILL.md) | 部分承接 | 按成熟度核已有 游戏设计文档、架构决定记录、系统索引、故事和基础设施的格式、占位与缺项，分级给迁移计划。 | 就绪检查涵盖 Unity、框架和项目入口，接入模板可记差距和顺序。 | 缺旧设计与生产文档逐件迁移、空占位与依赖排序的专项检查。 |
| [project-settings](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/project-settings/SKILL.md) | 部分承接 | 查看或修改工作室项目/个人设置，解释有效值来自覆盖、预设还是默认，并提示尚无消费者的保留设置。 | 运行配置和已有 Inspector 字段有正式操作。项目协作偏好由项目管理。 | 工作室模式、个人覆盖优先级和保留项诊断没有等价操作，ConfigMaster 属于游戏运行配置。 |
| [project-stage-detect](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/project-stage-detect/SKILL.md) | 方法承接 | 根据产物独立判断阶段，与已配置阶段对照，差异、证据不足和阻塞影响置信结论。 | 制作人用构建、范围、试玩和依赖定位阶段，阶段模板可记录证据与存疑。 | 没有原版按阶段与工作量档位求值的探测器，项目需显式对照自报阶段。 |
| [setup-engine](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/setup-engine/SKILL.md) | 部分承接 | 固定引擎及版本、判断知识缺口、补或刷新版本资料。选中路径可建立脚手架并处理升级。 | 就绪检查和开工准备能核实 Unity、包、活动编辑器与启动要求。 | 不提供上游 Web/Godot/Unreal 脚手架、升级和引擎知识集刷新。Unity 本体升级归项目。 |

#### 玩法与设计

| 工作流 | 主要承接方式 | 原作的关键做法 | Nova 已有 | 仍需项目处理或补齐 |
| --- | --- | --- | --- | --- |
| [brainstorm](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/brainstorm/SKILL.md) | 方法承接 | 提出多个不同概念让人选择，轻量路径形成一页简报，保留原话、区分推测并先检验最危险假设。 | 概念比较、简报和玩法实验模板能记录核心循环、范围、未知及人选方向。 | 没有原版不同严谨度下的固定问答、上限与自动续转，细节按项目需求选择。 |
| [prototype](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/prototype/SKILL.md) | 部分承接 | 纸面/引擎原型验证假设。快速 Web 路线还支持导入、生成、按键与截图自检、玩法逐项验收、调参/分享及成长为可测试工程。 | 有纸面或项目内场景的原型方法、试玩记录和跨会话交接模板。 | 未交付原版浏览器生成、回放/截图套件、分享和 TypeScript 工程成长链，亦不能据纸面结果宣称 Unity 实测。 |
| [vertical-slice](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/vertical-slice/SKILL.md) | 方法承接 | 验证完整循环的玩家体验和代表品质下的生产可行性。没试玩、出现否定时不得判定继续。 | 同版可玩循环、无指导玩家、首次有效动作和制作成本都有交付项与试玩模板。 | 时间标准、阶段签收使用项目约定，目标 Unity 运行与真人结论仍须实际取得。 |
| [cut](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/cut/SKILL.md) | 部分承接 | 按简报、反馈、失败检查和已建功能提删减，保护明确保留项。用户逐项选后更新简报、故事、打磨清单和适用日期。 | 制作人可形成取舍、工时/玩家代价、冻结范围和剩余打磨项。 | 缺清单与简报的受控同步、陈旧检查复核、逐条打磨来源及重复执行处理。Git 不随选项自动执行。 |
| [quick-design](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/quick-design/SKILL.md) | 方法承接 | 区分轻量新机制、规则微调、数值调整与需完整设计的变化，给设计差异、受影响系统、可验收条件。 | 三类相应模板齐全，权威表与正式导出、消费者可接原 Operation。 | 不要求原版保存位置/案卷。超出局部的小改需转完整规格。 |
| [design-system](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/design-system/SKILL.md) | 部分承接 | 从系统索引逐段设计和恢复，跨系统校验后更新实体/公式注册与索引，移交独立设计审查。 | 系统规格模板涵盖规则、状态、公式、跨系统依赖和同例验算。 | 缺逐段恢复、跨文档注册更新和经独立审查的相关状态联动。 |
| [map-systems](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/map-systems/SKILL.md) | 方法承接 | 从概念列显式与推断系统、识别循环依赖，分配优先级和下一项设计顺序。 | 依赖清单记录生产/消费、归属、首局与后续，交接时用玩家链核对。 | 未绑定上游固定列、分层与角色审批，项目可按实际依赖排序。 |
| [review-all-gdds](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/review-all-gdds/SKILL.md) | 部分承接 | 跨全部或选中 游戏设计文档 做事实一致性、整体体验/经济和联动场景审查，记录精确问题和待修规格。 | 工作流给跨系统例子，支持按顺序确认状态、表现和具体冲突。 | 一次场景推演覆盖不到总体进度竞争、注意力预算、主导策略、经济回路和体验支柱等全局评审。 |
| [design-review](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/design-review/SKILL.md) | 专业参考 | 按目标严谨度审单一 游戏设计文档 完整性、可实现与一致性。完整模式有对抗视角、结论、证据及复查。 | 由评审者按正反例检查单件规格、影响与改法，结合系统设计和岗位材料。 | 专业判断由项目评审者负责，未提供输入指纹、审查历史或固定审批结果复用。 |
| [propagate-design-change](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/propagate-design-change/SKILL.md) | 部分承接 | 定位实际差异、找下游 游戏设计文档 与相关 架构决定记录，按有效/需复核/可能替代逐条解决并同步追溯记录。 | 现状从规则旧新差异追到 UI、存档、表、测试与负责人，可排回归。 | 未提供 架构决定记录 检查分母、依赖记录、逐条裁决与原追溯索引的回写。 |
| [scope-check](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/scope-check/SKILL.md) | 方法承接 | 比较原承诺与当前范围，核对增减变更，缺任一侧数据时不输出百分比。 | 根据确认目标、当前实现与需求列增删、替换、影响和待定。 | 原版固定净增比例分级改由项目结合工时、依赖与价值判断。 |
| [balance-check](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/balance-check/SKILL.md) | 方法承接 | 从数据和正式指标逐项比较，按战斗、经济、成长或掉落核边界。没目标不报健康。 | 现有调优、经济和难度模板连接源表导出与读取，明确无目标待验。 | 指标、样本与领域公式依赖项目。不是数学模拟引擎或玩家体验证据。 |
| [create-control-manifest](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/create-control-manifest/SKILL.md) | 部分承接 | 从已采纳 架构决定记录 生成分层规则、全局和引擎限制，形成带版本的清单，故事可检测旧版本。 | 可制作带来源的系统必做/禁止事项与接口速查，保留决定状态。 | 缺规则版本和故事引用的失效检测、跨系统清单重建。 |

#### 内容与表现

| 工作流 | 主要承接方式 | 原作的关键做法 | Nova 已有 | 仍需项目处理或补齐 |
| --- | --- | --- | --- | --- |
| [art-bible](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/art-bible/SKILL.md) | 专业参考 | 把视觉身份、氛围、形状、色彩、生产规格和参考方向形成可评审的美术规范，标明签收或待评。 | 模板要求授权参考、材质、轮廓、资源预算、正反样片及目标画面。 | 内容制作、视觉方向采纳和跨状态一致性由美术和项目验证，无自动签收。 |
| [asset-spec](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/asset-spec/SKILL.md) | 部分承接 | 从实体/屏幕清单生成逐资产规格、可视资产生成提示，去重复用和增量更新已有资产编号/总表。 | 可以交付用途、状态、技术指标、来源与接收条件。现有 PSD2UGUI 支持部分界面制作。 | 无跨目标资产登记、保留编号的增量合并、模板化生成提示。原版此处也只输出提示文本。 |
| [asset-audit](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/asset-audit/SKILL.md) | 方法承接 | 实量尺寸/大小等，以预算和格式作判定。来源或测量缺失填未评，Unity 仅凭文本引用不可判孤儿。 | 可以按目标导入、采集、包、动态地址和正式加载链审计，列实际证据与疑似项。 | 资源接入操作不提供原版的通用资产扫描报表。项目负责实际测量与覆盖范围。 |
| [content-audit](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/content-audit/SKILL.md) | 方法承接 | 对照 游戏设计文档 计划数量与实际内容，标明差额、未知分母和未评类别。 | 逐项区分源数据、正式导出、已接入和实际玩到，可给有分母的清单。 | 没有项目声明时不推算完成比例。无上游固定资源根与计数脚本。 |
| [localize](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/localize/SKILL.md) | 部分承接 | 十种模式涵盖扫描、提取、校验、状态、译者简报、文化适配、配音、RTL、冻结和逐语言 QA。 | 本地化 Operation 有权威文本、字体、导出、绑定和页面验收，模板补充语言及界面限制。 | 欠全量翻译生产流程，尤其译者上下文交接、文化和配音审阅、文本冻结与跨语言状态审计。 |
| [ux-design](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/ux-design/SKILL.md) | 专业参考 | 按页面、HUD 或交互模式逐段设计，核平台输入、所有者与交叉引用，向视觉/实施交接。 | 界面、HUD、交互库及无障碍四类模板可填写。创建和修改已有 UI 有独立入口。 | 按项目选择专业材料，缺原版按节恢复与规格间自动交接机制。 |
| [ux-review](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/ux-review/SKILL.md) | 专业参考 | 分别审屏幕、HUD 和交互库，按输入、无障碍、游戏设计、模式一致性给修订或未评结论。 | 支持目标输入、异常状态、无障碍替代、翻译和目标尺寸的规格或实测复核。 | 需项目显式声明验收等级与待验维度。没有自动无障碍合规结论。 |
| [team-audio](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/team-audio/SKILL.md) | 已有操作承接 | 从声音方向、事件与无障碍要求，经技术设计接到玩法并交付事件/资产与已评范围。 | 声音方向模板涵盖静音替代、并发与打断，声音 Operation 承接播放和退出。项目负责实际验听。 | 整套音频资产规格、混音与预算仍需专业人员提供，既有操作覆盖工程接入部分。 |
| [team-combat](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/team-combat/SKILL.md) | 专业参考 | 从战斗规则和架构走到实现、集成、QA 与签收，未检的引擎部分单独记录。 | 战斗、特效、音频和 QA 可围绕同一命中事件交接，项目自有逻辑最终需可胜败重开。 | 没有自带战斗系统或多岗位运行器，AI、手感和性能由项目实现和实测。 |
| [team-level](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/team-level/SKILL.md) | 专业参考 | 叙事与视觉意图进入布局和遭遇，综合系统约束，完成无障碍审查、制作概念及 QA 计划。 | 关卡模板和美术/无障碍角色可设计节奏、灰盒及路径。已有操作负责合规业务场景接入。 | 场景加载不证明关卡质量或无障碍验收，需项目实际作品、专业交付及玩家反馈。 |
| [team-narrative](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/team-narrative/SKILL.md) | 专业参考 | 先定叙事方向再做世界/角色与关卡整合，专门复核前后设定一致性及尚待确认分歧。 | 剧情分支、角色、阵营、关卡与任务状态模板可用，可转本地化并在两条路径复核。 | 世界设定连贯性由具名或明确归属的项目评审确认，未建立固定叙事生产管线。 |
| [team-polish](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/team-polish/SKILL.md) | 部分承接 | 有前后预算、视觉/声音调整、长稳/压力/回归、低配硬件条件和最终发布准备裁定。 | 打磨行支持一次一个玩家问题和同条件比较，其他性能/长稳方法独立可用。 | 现有行没有串起预算、各项变更回归、未测阶段与签收判定，不能据单项改善声称发布就绪。 |
| [team-ui](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/team-ui/SKILL.md) | 部分承接 | 从需求、交互规格及审查到美术、实现，综合引擎、UX 和无障碍审查。无承诺等级要保留未评。 | 当前页面、表驱动 UI、PSD 与本地化有工程入口，角色和模板可承接多阶段制作。 | 工程页面成功不能单独证明 UX、无障碍和引擎复核。未提供逐阶段统一签收与缺项合并。 |

#### 技术设计与审查

| 工作流 | 主要承接方式 | 原作的关键做法 | Nova 已有 | 仍需项目处理或补齐 |
| --- | --- | --- | --- | --- |
| [create-architecture](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/create-architecture/SKILL.md) | 部分承接 | 形成分层、模块归属、数据流与 API 蓝图，核现有 架构决定记录 质量与需求覆盖，列须补的决定。 | 能基于 Nova 公开入口建立实际边界、最小架构说明、数据路径和验证假设。 | 缺针对全体设计需求的 架构决定记录 审计、缺失决定清单与详细架构资料的同步。 |
| [architecture-decision](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/architecture-decision/SKILL.md) | 方法承接 | 比较替代方案、验证引擎约束并创建 架构决定记录。还支持补录旧 架构决定记录 和检查依赖后转为接受。 | 项目决策模板可记录约束、选项、代价、状态及复查条件，保留负责人。 | 未移植编号、补录/接受转换和依赖检查器，历史状态由项目现用决策机制管理。 |
| [architecture-review](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/architecture-review/SKILL.md) | 部分承接 | 逐项追溯设计需求至 架构决定记录，复核冲突、引擎与架构覆盖。RTM 模式另连故事和测试并更新索引。 | 可人工形成需求、决定、调用及验证对应表，记录风险和证据。 | 缺全量分母、确定性标识及故事/测试追溯结果的持久同步，不能只凭样例称全覆盖。 |
| [reverse-document](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/reverse-document/SKILL.md) | 方法承接 | 从实现还原简报/设计/架构，资料不足时停止，标清推导来源、置信与缺口，待确认后发布。 | 反向文档模板区分代码、有效配置、运行观察与未知动机，可复查一个实际入口。 | 无上游浏览器专项提取器和固定来源标头。反推行为仍受当前样本限制。 |
| [consistency-check](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/consistency-check/SKILL.md) | 部分承接 | 用注册表为分母比对实体、物品、公式和常量，定位准确矛盾，空注册表或空范围保留未评。 | 可从项目指定权威源逐处查字段、单位、版本和出处，明确修改者。 | 缺跨设计注册、归一化比对、带分母的扫描及已纠正状态，人工单项核查不能代表全部设计一致。 |
| [code-review](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/code-review/SKILL.md) | 方法承接 | 对选定代码检查 架构决定记录、标准、架构、游戏性能、引擎/测试性。关键资料或专审缺失单列未评。 | 现有开发约束与工程评审行支持目标差异、接口调用、兼容、资源与测试证据。 | 不强制为每次小改分派独立专家或使用固定分类。关键引擎结论须项目目标证明。 |
| [tech-debt](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/tech-debt/SKILL.md) | 方法承接 | 可扫描、添加、排优先级与报告，条目解释接受债务的原因。无源/账本时留缺口。 | 用真实故障、返工、热点标明影响、负责人、触发和结束条件，可进入项目现有记录。 | 没有上游标记扫描、重复项合并和趋势报表。人工登记适用于目标范围。 |
| [security-audit](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/security-audit/SKILL.md) | 部分承接 | 按工程和联网范围审防护、输入、敏感信息与依赖，按严重性、未评项及修复状态决定发布建议。 | 仅审授权项目自有代码/配置与脱敏日志，记录具体证据、修复与未验边界。 | 未移植跨引擎分类、依赖清单和发布门。现有材料只能支持边界明确的防御性审查。 |

#### 排期与交接

| 工作流 | 主要承接方式 | 原作的关键做法 | Nova 已有 | 仍需项目处理或补齐 |
| --- | --- | --- | --- | --- |
| [create-epics](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/create-epics/SKILL.md) | 部分承接 | 按工作深度读取简报或设计与架构，每个大项关联依据和完成条件，经制作人评审。 | 按玩家结果、负责人、依赖和交付边界拆项。 | 大项与设计条款、架构决定及评审结论的逐项追踪较薄。 |
| [create-stories](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/create-stories/SKILL.md) | 部分承接 | 区分需求类型，草拟验收条件，QA 评审后写入大项和需求索引。 | 把玩家结果写成可独立验证的需求。 | 不同需求类型的证据要求及 QA 退回条件没有逐类给出。 |
| [dev-story](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/dev-story/SKILL.md) | 已有操作承接 | 先核就绪、版本和依赖，再实现、验收并交接。 | 真实业务源码、UI、存档等已有操作及其验证合同。 | 沿用项目自己的工单状态，未移植上游架构版本戳比较器。 |
| [story-readiness](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/story-readiness/SKILL.md) | 部分承接 | 逐项核设计、架构、素材、阻塞和未知项。空范围或读不到资料不得就绪。 | 已给就绪、部分可做、阻塞及输入要求。 | 未按上游区分零条需求、无法评估和已核实阻塞。 |
| [story-done](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/story-done/SKILL.md) | 部分承接 | 验收条件逐条追溯，区分测试执行结果、视觉证据、偏差及复核。 | 同一版本逐条收证据，由验收人确认。 | 完整模式下 QA 与代码评审的独立结论、偏差处理未逐项对应。 |
| [estimate](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/estimate/SKILL.md) | 方法承接 | 查看受影响代码、复杂度、依赖与风险，给出估算范围和置信度。 | 结合相近任务估制作、整合和等待，给范围、假设与置信度。 | 具体工期仍需项目历史及实际参与者判断。 |
| [gate-check](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/gate-check/SKILL.md) | 部分承接 | 七个制作阶段按项目深度选门槛。条件不足单列，决定后才更新阶段。 | 已有项目自定条件、证据和转阶段结论。 | 缺可直接应用的逐阶段标准及阻断、建议项的差别。 |
| [milestone-review](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/milestone-review/SKILL.md) | 部分承接 | 按目标核完成度、质量、风险、速度。数据缺失单项或整轮记待评。 | 在已有里程碑看板对比承诺、证据及欠项。 | 缺材料时何时整轮待评、建议削减项怎样排序未展开。 |
| [sprint-plan](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/sprint-plan/SKILL.md) | 方法承接 | 检查目标前置、容量、遗留任务与关键路径，区分必做和可延期。 | 按项目人力、依赖和验收拆分迭代，复用本地看板。 | 上游固定目录、模式开关及排程格式由项目决定。 |
| [sprint-status](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/sprint-status/SKILL.md) | 部分承接 | 找出停滞需求，依据剩余天数与必做项评估进度、给下一项。 | 按已有看板和证据汇报阻塞、下一步。 | 停滞识别、剩余时间与趋势的计算和快速升级规则未移植。 |
| [retrospective](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/retrospective/SKILL.md) | 方法承接 | 对照承诺与实绩、估算偏差与历次趋势。资料不足时保留未知。 | 沿用项目复盘，记录可验证改进及下轮观察指标。 | 跨迭代趋势要由项目持续积累，尚无实际提效结论。 |

#### 质量与试玩

| 工作流 | 主要承接方式 | 原作的关键做法 | Nova 已有 | 仍需项目处理或补齐 |
| --- | --- | --- | --- | --- |
| [qa-plan](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/qa-plan/SKILL.md) | 部分承接 | 逐需求类型分配自动、手工和视觉证据。零条需求停止出计划。 | 现有 QA 方法按风险、设备、责任人和通过条件排验收。 | 缺按需求类型的用例矩阵、零样本判据和项目测试深度示例。 |
| [playtest-report](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/playtest-report/SKILL.md) | 方法承接 | 准备空表或整理观察，区分事实、推断、建议和缺证据。 | 试玩与复测模板、真人观察边界及同版本记录检查器。 | 原版汇总和评审角色机制未复刻。工具无法判断玩家实际感受。 |
| [bug-report](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/bug-report/SKILL.md) | 方法承接 | 从环境与复现写报告，能用同版本证据验证、关闭。 | 项目缺陷模板与启动、构建、运行排障提供复现及复测。 | 项目现有问题系统负责创建和关闭，跟踪状态由项目决定。 |
| [bug-triage](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/bug-triage/SKILL.md) | 部分承接 | 独立评严重度和优先级，结合积压时长、热点和趋势分配。 | 能按影响、频率、范围、负责人排处理顺序。 | 积压时长、跨轮趋势与专项升级回执缺少工作室级工具。 |
| [regression-suite](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/regression-suite/SKILL.md) | 部分承接 | 把关键路径和已修缺陷双向映射到测试，检查覆盖漂移并形成清单。 | 已有回归范围、修复复测和受影响路径的方法。 | 未提供持续维护的需求或缺陷到用例的覆盖、漂移检查。 |
| [smoke-check](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/smoke-check/SKILL.md) | 部分承接 | 识别项目测试入口、实际执行、补手工检查，按证据给出放行或待评结论。 | 按真实入口做最小冒烟并说明平台与未测范围。 | 缺跨项目游戏冒烟执行器及统一的手工、自动结果汇总。 |
| [soak-test](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/soak-test/SKILL.md) | 部分承接 | 先记基线，按时点记录内存、稳定性或疲劳。不足时长限定结论。 | 长稳方案已有版本、窗口、趋势、异常和复测要求。 | 未完整保留基线差值表及未达时长、已发生故障的判定组合。 |
| [perf-profile](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/perf-profile/SKILL.md) | 方法承接 | 对照预算分析热点、说明缺少的输入与样本。 | 要求在指定真机、场景和画质下采样，记录单位与前后差异。 | 设备和预算归项目，原版静态分析与实际 Profiler 采样各有用途。 |
| [test-evidence-review](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/test-evidence-review/SKILL.md) | 部分承接 | 按需求查断言、边界、截图和签收。关注证据是否早于改动。 | 能复核版本、附件、需求、故障边界和证据充分性。 | 离线检查不读附件的证明力，也不判断它是否早于最新代码。 |
| [test-flakiness](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/test-flakiness/SKILL.md) | 部分承接 | 统计多次 CI 或本地结果、失败率与样本量，再建议隔离或修复。 | 要求重复运行、收集失败次数并记录隔离退出条件。 | 没有配套的 CI 结果解析、样本置信提示及跨轮隔离清单。 |
| [test-helpers](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/test-helpers/SKILL.md) | 方法承接 | 识别引擎及既有测试习惯，复用夹具、使用框架断言并保护原文件。 | 使用项目测试程序集，保留输入、预期、清理和反例。 | 项目按需编写测试辅助代码，其他引擎的实现留在上游。 |
| [test-setup](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/test-setup/SKILL.md) | 部分承接 | 盘点现有测试，按引擎给可运行测试骨架和 CI 接线，保护已有文件。 | 现有 Unity 测试说明及正反样例验证了如何使用已有环境。 | 整套按引擎生成 CI 与冒烟骨架尚未纳入此入口。 |
| [team-qa](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/team-qa/SKILL.md) | 部分承接 | 测试策略、用例、执行及独立签收分工。关键项缺执行证据不能放行。 | 同版证据、分工、交接及明确未测项。 | 缺整版签收矩阵和高严重度缺陷对放行结论的明确影响。 |

#### 发布与运营

| 工作流 | 主要承接方式 | 原作的关键做法 | Nova 已有 | 仍需项目处理或补齐 |
| --- | --- | --- | --- | --- |
| [day-one-patch](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/day-one-patch/SKILL.md) | 部分承接 | 核既有发布门结论，修复前写回退，补丁经单独 QA。 | 按已交版本锁定范围，留回退条件和复测记录。 | 上个候选尚未放行时怎样停止、补丁签收表未具体承接。 |
| [hotfix](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/hotfix/SKILL.md) | 部分承接 | 按严重性分流，以线上发布基础定位并重入 QA，记录回滚和批准。 | 现有故障定位、恢复和本地热更产物任务可执行。 | 生成热更 DLL 只是一个环节。发布基线、部署与线上恢复需项目接线。 |
| [launch-checklist](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/launch-checklist/SKILL.md) | 部分承接 | 覆盖代码、内容、QA、商店、运营等，平台和认证层不明确要标待评。 | 汇总构建、商店、数据和客服，就绪条件与责任人可查。 | 没有完整的平台认证层分支与按条件展开的检查表。 |
| [patch-notes](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/patch-notes/SKILL.md) | 部分承接 | 先确认来源是本游戏的历史，按受众、语气和模板形成玩家说明。 | 据目标版本和玩家可见改动撰写并可追溯。 | 混有框架历史时先停止、再找游戏真源的规则未具体列出。 |
| [release-checklist](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/release-checklist/SKILL.md) | 已有操作承接 | 核候选包、质量、平台及适用商店的要求，缺认证信息标待评。 | Nova 有构建预检、Player 构建、签名与目标设备结果的既有入口。 | 只承接已支持的工程链。其他商店及主机认证仍由项目执行。 |
| [write-changelog](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/write-changelog/SKILL.md) | 部分承接 | 核比较范围和提交来源，分别生成内部与玩家版变更记录。 | 按目标构建筛选已交付项，分清内部及玩家受众。 | 没有专为游戏区分模板提交历史与产品历史的来源判据。 |
| [team-live-ops](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/team-live-ops/SKILL.md) | 部分承接 | 活动范围、经济与分析并行、内容、玩家沟通及签收整合。 | 有活动窗口、开关、奖励边界、既有埋点与复盘口径。 | 未提供完整的玩家沟通、经济模拟、运营签收及后台回执链。 |
| [team-release](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/team-release/SKILL.md) | 已有操作承接 | 汇总候选版、多专业质量结论、上线授权、部署及发版后观察。 | Pipify、Player 和指定 Google Play 上传有真实 Nova 入口。 | 其他渠道、多岗位签收、上线可见性及观测需真实目标项目。 |

#### 方法维护

| 工作流 | 主要承接方式 | 原作的关键做法 | Nova 已有 | 仍需项目处理或补齐 |
| --- | --- | --- | --- | --- |
| [skill-improve](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/skill-improve/SKILL.md) | 部分承接 | 修改前测目标与同类样例，修改后按量表复测并记录退化。 | 能用真实表达与反例复核入口，另有升级对照工具。 | 缺按工作流类别运行的回归题库、前后评分与质量差值。 |
| [skill-test](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/skills/skill-test/SKILL.md) | 部分承接 | 区分结构、单项行为、分类量表与整体审阅。 | 有结构检查、试玩记录的正反测试及可用的项目路由。 | 缺覆盖所有工作流与角色的行为题及项目版判分办法。 |

### 49 个岗位的职责与差异

可用这张表判断单人能兼任哪些职责，以及团队交接时哪项仍需专人或目标设备确认。[Nova 岗位手册](../../Agents/Skills/nova-project-development/references/studio-roles.md)

| 原件 | 当前保留的职责或字段，以及取舍 |
| --- | --- |
| [creative-director](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/creative-director.md) | 保留根据玩家可见差异权衡体验支柱，竞品定位与跨专业创意签收由项目负责人决定。 |
| [producer](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/producer.md) | 保留可玩目标、容量取舍和阻塞归属，原版冲刺节奏、风险台账和里程碑复盘由项目现行制度安排。 |
| [game-designer](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/game-designer.md) | 保留核心循环、胜负和失败重来样例，原版动机理论、长期体验曲线与数值模型按题目选用。 |
| [systems-designer](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/systems-designer.md) | 保留状态、单位、公式顺序与调参边界，原版交互矩阵、反馈回路与模拟规格未成为必交材料。 |
| [economy-designer](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/economy-designer.md) | 保留经济来源、消耗与极端路径算例，掉率表、长期成长曲线和经济健康指标仍由项目确定。 |
| [level-designer](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/level-designer.md) | 保留路线、教学、遭遇节奏与首次失败，原版逐关俯视图、强度曲线和隐藏内容布点按项目补充。 |
| [prototyper](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/prototyper.md) | 保留可证伪问题、最小原型和实际观察，原版技术试做报告、切片制作速度记录和隔离工作树按项目需要选择。 |
| [ux-designer](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/ux-designer.md) | 保留从玩家行动到反馈、取消与恢复的流程，覆盖全游戏的信息架构、首次引导和输入方式由项目按范围展开。 |
| [accessibility-specialist](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/accessibility-specialist.md) | 保留感官或操作替代、目标设备与待测人群，原版逐类标准、完整审计和严重度报告须另按项目目标核验。 |
| [narrative-director](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/narrative-director.md) | 保留叙事节拍、角色动机和玩法与剧情的一致性，原版幕结构、对白系统能力和正式叙事审查由项目落实。 |
| [world-builder](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/world-builder.md) | 保留势力关系、世界约束与玩家可见线索，原版完整设定库、地理生态和历史年表由项目按需维护。 |
| [writer](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/writer.md) | 保留按角色语气和触发情境交付可本地化文案，原版人物对白、图鉴与战斗短句等专门写作要求由项目选用。 |
| [localization-lead](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/localization-lead.md) | 保留术语、上下文、字体和界面验收，翻译交接、译文质量复核及完整多语言生产管理仍归项目。 |
| [live-ops-designer](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/live-ops-designer.md) | 保留活动时间窗、奖励边界和观察指标，原版赛季日历、通行证、商店轮换与内容产能规划由运营安排。 |
| [technical-director](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/technical-director.md) | 保留跨系统选型、迁移风险和验证成本，原版第三方技术审批、全局性能预算与技术债治理由项目技术负责人承担。 |
| [lead-programmer](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/lead-programmer.md) | 保留状态所有权、接口边界与失败恢复分工，原版团队代码审查门、重构策略与团队知识交接按实际项目实施。 |
| [gameplay-programmer](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/gameplay-programmer.md) | 保留按已确认规则接入业务并核对重复、重进，原版输入重绑定、数据驱动和逐项单测按现有 Nova 能力与风险选择。 |
| [engine-programmer](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/engine-programmer.md) | 保留底层性能和资源生命周期归因，原版直接实现核心引擎、平台抽象和调试基础设施的工作交相应所有者。 |
| [ai-programmer](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/ai-programmer.md) | 保留感知、决策、寻路及中断的可重复轨迹，原版行为树、群体协调和调试可视化由项目选择实现。 |
| [network-programmer](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/network-programmer.md) | 保留权威状态、消息顺序与连接恢复验证，原版实时复制、延迟补偿、带宽调度和匹配大厅不随角色提供。 |
| [ui-programmer](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/ui-programmer.md) | 保留页面状态、数据刷新和开关生命周期，原版通用 UI 框架、HUD 与各类输入实现改走项目现有 UIView 和资源注册链。 |
| [tools-programmer](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/tools-programmer.md) | 保留编辑和导出动作的输入、失败恢复与产物，原版自建编辑器扩展、内容处理器和调试工具先核现有 Nova 操作。 |
| [devops-engineer](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/devops-engineer.md) | 保留构建批次、最早失败阶段和可复验制品，原版持续集成、分支策略、制品仓及多环境运维仍由项目维护。 |
| [security-engineer](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/security-engineer.md) | 保留数据可信边界、敏感字段和部署后防护复核，原版身份会话、存档完整性及隐私合规要求需由相应所有者核验。 |
| [performance-analyst](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/performance-analyst.md) | 保留同设备同场景的前后采样与瓶颈归因，原版逐类预算追踪、跨构建回归及加载分析按实际性能问题展开。 |
| [analytics-engineer](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/analytics-engineer.md) | 保留问题、人群、指标分母与采集回执，原版漏斗体系、实验分组、看板及隐私治理不随角色配置。 |
| [art-director](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/art-director.md) | 保留轮廓、用色、画面层次和代表样片，原版整套美术规范、分品类规格和视觉审查由项目美术负责。 |
| [technical-artist](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/technical-artist.md) | 保留材质、特效或导入修正与目标设备对比，原版着色器开发、资产加工流水线和全量入库校验按项目需求实施。 |
| [audio-director](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/audio-director.md) | 保留混音优先级、动态切换及场景实听，原版声音风格、空间混音、响度与制作规格由音频团队定义。 |
| [sound-designer](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/sound-designer.md) | 保留音频事件、触发时机、并发及打断验听，原版逐效果规格、声音变体、混音总线和环境分层按制作需求补充。 |
| [qa-lead](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/qa-lead.md) | 保留按风险选验证方式和明确交付判据，原版每个迭代的测试证据门、冒烟、缺陷分诊和放行机制由项目配置。 |
| [qa-tester](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/qa-tester.md) | 保留指定版本的复现、实际差异和修复复测，原版公式测试生成、用例脚手架和覆盖状态跟踪没有变成自动动作。 |
| [release-manager](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/release-manager.md) | 保留签名制品、渠道状态与真实回执，平台认证、版本编号、上线日协调与上线后监测由授权发行团队完成。 |
| [community-manager](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/community-manager.md) | 保留玩家反馈归类与可核实的对外文案，原版危机沟通、社区治理和舆情趋势监测由项目运营负责。 |
| [unity-specialist](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/unity-specialist.md) | 保留 Unity 版本、组件与场景生命周期核对，原版多种输入、UI 和架构选型须服从当前 Nova 工程已有方案。 |
| [unity-addressables-specialist](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/unity-addressables-specialist.md) | 保留资源身份、依赖和句柄所有权，Addressables 分组、远端目录与内容更新仅适用于实际采用它的项目，YooAsset 项目走 Nova 资源链。 |
| [unity-dots-specialist](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/unity-dots-specialist.md) | 保留已采用 ECS、Jobs、Burst 时的数据所有权和性能复测，原版系统调度、块布局及混合渲染实现由相应项目维护。 |
| [unity-shader-specialist](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/unity-shader-specialist.md) | 保留目标管线、变体与硬件上的画面及帧耗对照，原版 HLSL、Shader Graph、VFX Graph 和渲染通道开发按需实施。 |
| [unity-ui-specialist](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/unity-ui-specialist.md) | 保留目标视口、输入与页面生命周期验证，原版对 UI Toolkit 和 UGUI 的选型改由项目既有的 Nova uGUI 与 UIView 路线决定。 |
| [godot-specialist](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/godot-specialist.md) | 保留节点、场景、信号和资源生命周期供移植对照，Godot 的语言选型、自动加载及导出不属于 Nova Unity 工程操作。 |
| [godot-csharp-specialist](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/godot-csharp-specialist.md) | 保留导出字段、信号和异步生命周期映射，Godot 专用 C# 绑定、项目文件和 NuGet 配置限原引擎实施。 |
| [godot-gdextension-specialist](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/godot-gdextension-specialist.md) | 保留原生扩展的所有权、ABI 和平台差异，Godot 的 C++ 或 Rust 扩展绑定、构建和自定义节点限原引擎实施。 |
| [godot-gdscript-specialist](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/godot-gdscript-specialist.md) | 保留信号、等待逻辑和可迁移状态规则，GDScript 静态类型、语言约定及性能优化限 Godot 项目实施。 |
| [godot-shader-specialist](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/godot-shader-specialist.md) | 保留视觉目标、着色输入与参考帧供 Unity 重建，Godot 着色语言、粒子和专用后处理限原渲染管线实施。 |
| [unreal-specialist](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/unreal-specialist.md) | 保留模块、对象生命周期和资产引用供移植核对，Unreal 的蓝图选型、烘焙打包和插件配置限原引擎实施。 |
| [ue-blueprint-specialist](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/ue-blueprint-specialist.md) | 保留蓝图事件顺序、状态和 C++ 边界供迁移，二进制蓝图编辑、图表规范和性能优化限 Unreal 工程。 |
| [ue-gas-specialist](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/ue-gas-specialist.md) | 保留能力激活、效果叠加、属性和预测条件供复核，Unreal 能力任务、标签体系和网络接线由原引擎或目标重实现。 |
| [ue-replication-specialist](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/ue-replication-specialist.md) | 保留服务器权威、预测与纠正轨迹供目标网络组验证，Unreal 属性复制、关联性、休眠与带宽设置限原引擎。 |
| [ue-umg-specialist](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/agents/ue-umg-specialist.md) | 保留控件层次、数据归属、焦点与跨输入导航供目标界面对照，UMG、CommonUI、控件池和失效刷新限 Unreal 工程。 |

### 62 份顶层模板的字段与差异

以下逐份比较原件和 Nova 填写摘要。补充项按当前任务取用，项目继续使用自己的需求单、设计资料或看板。[Nova 模板手册](../../Agents/Skills/nova-project-development/references/studio-templates.md)

| 原件 | 当前保留的职责或字段，以及取舍 |
| --- | --- |
| [SKILL-CONTRACT-TEMPLATE](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/SKILL-CONTRACT-TEMPLATE.md) | 已保留生产者和接收者、输入输出与缺项语义，跨能力交接可补一个由下游真正消费上游输出的测试。 |
| [accessibility-requirements](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/accessibility-requirements.md) | 已保留玩家障碍、替代输入和设备条件，可补按功能填写的复测矩阵，例如改键后重启仍能完成教程。 |
| [adoption-plan](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/adoption-plan.md) | 已保留按阻塞和依赖排序的最小修复，上游要求建立的需求登记、控制清单和迭代状态文件应由项目现有工具承接。 |
| [adoption-summary](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/adoption-summary.md) | 已保留接手范围和首个实际障碍，跨组接手时可补已审数量与缺项等级，避免把未查范围算成完成。 |
| [architecture-decision-record](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/architecture-decision-record.md) | 已保留备选代价、适用版本和复核条件，涉及难以逆转的决策时可补具体迁移顺序与可验证的回退路径。 |
| [architecture-doc-from-code](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/architecture-doc-from-code.md) | 已保留以定义和调用点还原事实并区分推断，复杂模块可补已部署、部分实现或仅计划的状态及其依据。 |
| [architecture-traceability](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/architecture-traceability.md) | 已保留从设计约定查到接口与验证入口，需求发生变动时可补由技术决策反查受影响玩法的反向关系。 |
| [art-bible](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/art-bible.md) | 已保留轮廓、用色、层级与实机样片，可补同一场景里角色、环境和交互物如何用形状与色彩区分的样例。 |
| [bug-closure-record](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/bug-closure-record.md) | 已保留修复版本、原步骤、执行人和复测，长期缺陷单可补关联变更和对应自动用例或人工复测记录的位置。 |
| [bug-report](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/bug-report.md) | 已保留版本、最短复现步骤、频率和附件，进入排期时可把玩家受损程度与本次修复优先级分开填写。 |
| [certification-console](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/certification-console.md) | 已保留账号切换、存档、手柄与挂起恢复，面向具体平台时可补家长控制、存储已满与分级要求的实际验证。 |
| [certification-itch](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/certification-itch.md) | 已保留下载或浏览器版的分发入口与运行检查，实际发往该渠道时可核对每个平台的上传分支和内容标签。 |
| [certification-none](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/certification-none.md) | 已保留内部构建免商店认证的适用范围，把上游配置值改写成由项目记录的分发用途和改渠道复核条件。 |
| [certification-steam](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/certification-steam.md) | 已保留目标分支、新账号安装与云存档证据，若承诺支持 Steam Deck 应另填该设备上的验证结果。 |
| [certification-unknown](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/certification-unknown.md) | 已保留渠道未确认时的待评估和消歧责任，上游固定认证档位可由项目真实目标商店或分发方式替代。 |
| [changelog-internal](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/changelog-internal.md) | 已保留内部影响、调参前后和已知问题，涉及可靠性变化时可补同口径指标与变更来源供团队复核。 |
| [changelog-template](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/changelog-template.md) | 已保留面向玩家的已交付变化和必要限制，正式版本可补发布日期及平衡值前后差异，无内容的分类留空不刊登。 |
| [concept-doc-from-prototype](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/concept-doc-from-prototype.md) | 已保留动手做过的机制、失败和后续取舍，有多轮样机时可补原型媒介、投入、实际反馈与使用的具体版本。 |
| [design-doc-from-implementation](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/design-doc-from-implementation.md) | 已保留从真实入口和配置还原规则并标出动机未知，可补已实现与待扩展功能的界线以及由谁核实。 |
| [difficulty-curve](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/difficulty-curve.md) | 已保留分段难度、首次失败、恢复与验证，可补区分操作精度和知识门槛的两个案例来判断调哪一项。 |
| [economy-model](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/economy-model.md) | 已保留产消与常规、极端玩家的对账，有随机奖励时可补条件概率、保底和到达目标所需局数的分布。 |
| [faction-design](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/faction-design.md) | 已保留势力资源、阵营关系与玩家可感知后果，需要跨美术音频交付时可补能在游戏中辨出该阵营的视听标识。 |
| [game-brief](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/game-brief.md) | 已保留第一分钟、核心循环和可裁范围，可补项目特有的操作或反馈以及原型首先要回答的一个问题。 |
| [game-concept](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/game-concept.md) | 已保留体验、差异点和能区分方向的试玩问题，比较方案时可补同一目标人群的典型局长及适用平台。 |
| [game-design-document](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/game-design-document.md) | 已保留状态、公式、依赖、可调量和边界算例，可补关键状态怎样通过视觉、声音或界面告诉玩家的验收条件。 |
| [game-pillars](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/game-pillars.md) | 已保留每条体验支柱的正反例与一次取舍，跨专业执行时可补同一支柱对关卡、美术或声音各自意味着什么。 |
| [help-escalation](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/help-escalation.md) | 已保留当前证据、尚缺的决定及下一诊断入口，上游的固定命令和流程强度切换应按项目实际入口与负担选用。 |
| [help-where-you-are-minimal](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/help-where-you-are-minimal.md) | 已保留已做、正在做和最短下一步，有多个任务时可补哪项待收尾验收、哪项仍待实现及其已有依据。 |
| [help-where-you-are](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/help-where-you-are.md) | 已保留当前阶段、必要前置与可选活动，交接时可补下一动作依赖的实际资料和一项可预见的后续工作。 |
| [hud-design](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/hud-design.md) | 已保留信息优先级、遮挡和目标设备实测，可补高压状态同时弹出多个提示时谁显示、谁延后的状态表。 |
| [incident-response](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/incident-response.md) | 已保留影响时窗、恢复证据和沟通责任，需跨班交接时可补统一时区时间线以及每次处置后的业务状态。 |
| [interaction-pattern-library](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/interaction-pattern-library.md) | 已保留输入、控件状态、反馈与复用例外，既有模式改动时可补使用它的页面清单及需要回归的交互。 |
| [launch-checklist](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/launch-checklist.md) | 已保留构建、内容、分发和上线风险，应把上游的固定签收角色及全量清零要求替换为本项目负责人与发行标准。 |
| [level-design-document](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/level-design-document.md) | 已保留主路、分支、节奏与失败恢复，可补可选路线的进入条件、发现提示及完成后玩家实际取得的奖励。 |
| [milestone-definition](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/milestone-definition.md) | 已保留必须展示的玩家能力、可裁范围和外部依赖，可补外部材料由谁提供以及迟到时该里程碑如何调整。 |
| [narrative-character-sheet](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/narrative-character-sheet.md) | 已保留动机、语气、示例台词和触发场景，分支叙事可补同一角色在不同游戏状态下如何改变台词。 |
| [patch-notes-brief](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/patch-notes-brief.md) | 已保留简短的版本变化、修复和已知问题，纯修复版本可省掉上游固定的新增栏目并写清受影响玩家。 |
| [patch-notes-commentary](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/patch-notes-commentary.md) | 已保留设计取舍及其原因，正式发稿时可沿用上游按单一主题解释改动的短篇幅。 |
| [pitch-document](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/pitch-document.md) | 已保留受众、差异、可玩证据和资源需求，对外争取资源时可补明确的请求并注明可比作品数据来源。 |
| [player-journey](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/player-journey.md) | 已保留阶段、理解或流失节点及对应观察，可补玩家进入与离开同一阶段时的关键疑问和可观察的变化。 |
| [post-mortem](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/post-mortem.md) | 已保留目标偏差、原因证据和下次改进，需跟进时可在既有任务中补期限与状态并核查改法有没有发生。 |
| [project-stage-report](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/project-stage-report.md) | 已保留自报阶段与现场证据的差异，可补判断的证据覆盖范围，使少量已读文件不被解释为整个项目成熟度。 |
| [prototype-report](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/prototype-report.md) | 已保留最高风险假设、继续或调整的依据与无人试玩待验，比较原型时可补使用媒介及内部和外部试玩人数。 |
| [quick-design-change](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/quick-design-change.md) | 已保留修改前后、影响面及邻近行为回归，可补这次调整是否使现有玩法规格过期以及正文应由谁更新。 |
| [quick-design-new-system](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/quick-design-new-system.md) | 已保留最小新增行为、调节范围和直接依赖，可补一项需要试玩才能评价的体验条件和一项邻近系统回归。 |
| [quick-design-tuning](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/quick-design-tuning.md) | 已保留权威字段、新旧值和运行读值，候选值超出已有范围时可补扩大范围的依据与复核条件。 |
| [release-checklist-template](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/release-checklist-template.md) | 已保留候选制品、渠道回执与回退条件，涉及上线监测时可补后台已收到该构建事件的证据与首日值守归属。 |
| [release-notes](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/release-notes.md) | 已保留版本、变动、修复和已知问题，平衡或性能条目可补作用范围与可核实的前后差异。 |
| [release-platform-requirements](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/release-platform-requirements.md) | 已保留按实际渠道查现行要求与逐项验证，移动端可专门核对权限说明、前后台切换和设备尺寸。 |
| [risk-register-entry](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/risk-register-entry.md) | 已保留触发信号、影响、负责人及处置，可补概率和影响的判断依据，分别记录事前预防和事后减损。 |
| [session-state](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/session-state.md) | 已保留当前任务、已验事实和恢复所需回执，上游自动读取的固定检查点和日志格式仅在有对应消费者时采用。 |
| [soak-test-protocol](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/soak-test-protocol.md) | 已保留基线、定时采样及疲劳观察，时长不足应将长期稳定性列待验并单独记下中途已发生的故障。 |
| [sound-bible](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/sound-bible.md) | 已保留情境切换、混音顺序、并发和打断，可补目标平台的音频格式、加载方式和内存预算后再验听。 |
| [sprint-plan](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/sprint-plan.md) | 已保留容量、真实依赖与可裁路径，可补每项关键任务的负责人、工期估计及这轮能演示的验收动作。 |
| [start-paths](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/start-paths.md) | 已保留按全新或既有项目选择起点，上游默认浏览器原型与固定步骤应按当前 Nova 项目的启动前置和验证需求取舍。 |
| [story](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/story.md) | 已保留玩家行为、依赖、失败路径与验收证据，受跨系统约束时可补约束来自哪项现行设计决策及其版本。 |
| [systems-index](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/systems-index.md) | 已保留依赖关系、循环边和最短可玩链，系统渐多时可补每项的优先级、当前状态和对应设计正文。 |
| [technical-design-document](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/technical-design-document.md) | 已保留接口、数据流、生命周期、兼容与恢复，可补真正依赖的引擎接口及已验证版本，标出仍待目标环境确认之处。 |
| [test-evidence](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/test-evidence.md) | 已保留逐条件的结果、版本和证据位置，可补素材实际可读取且对应同一构建的检查并区分独立试玩与自测。 |
| [test-plan](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/test-plan.md) | 已保留风险、自动检查和人工试玩的分工，可将每个任务的逻辑、界面、配置或手感风险与具体执行者及证据逐项配对。 |
| [ux-spec](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/ux-spec.md) | 已保留页面目的、进出路径、状态与目标视口验收，可补各输入方式对主要动作的覆盖及长文本语言下的恢复路径。 |
| [vertical-slice-report](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/docs/templates/vertical-slice-report.md) | 已保留同一切片的玩法体验与量产成本判断，可补每日实际产出以及临时资产离目标发布品质还有多大差距。 |

### 规则与自动检查如何承接

以下仅把能确认为自动执行的动作标为自动。人工签收、显式命令和 Nova 自有反馈机制分别保留自己的触发条件。[Nova 检查说明](../../Agents/Skills/nova-project-development/references/studio-checks.md) · [hongyuanc 动作实现](https://github.com/hongyuanc/codex-game-studios/blob/9ee0fe3f6cd3da20589193ad27d914389b53008a/.codex/hooks/hook_runner.py)

#### 14 份路径规则

| 名称 | 原作行为及 Nova 对应做法 |
| --- | --- |
| [design-docs.md](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/rules/design-docs.md) | 原作按流程深度验收玩法设计的边界和数值算例，Nova 用功能模板显式核对玩家动作与失败条件，数值规则另给单位和例算。 |
| [prototype-code.md](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/rules/prototype-code.md) | 原作要求原型提出假设并限定去留，Nova 用灰盒显式走通一个循环，浏览器草图与目标 Unity 体验分别取证。 |
| [gameplay-code.md](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/rules/gameplay-code.md) | 原作强调可调数值外置及系统间用事件通信，Nova 通过业务模块和权威表明确归属，用重复操作或中断后的运行值验收。 |
| [data-files.md](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/rules/data-files.md) | 原作检查数据格式及字段契约，Nova 显式核对权威表和实际消费者，正式导出后按同一行键验证运行值。 |
| [ui-code.md](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/rules/ui-code.md) | 原作区分界面表现与玩法状态并要求本地化和输入适配，Nova 用页面操作和目标设备验证状态切换与重复触发，设备与输入类型由项目选择。 |
| [scene-files.md](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/rules/scene-files.md) | 原作要求可用时由引擎编辑场景并保全引用，Nova 沿既有 Unity 编辑入口保存重开并实测场景加载，其他引擎引用规则留在对应项目。 |
| [engine-code.md](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/rules/engine-code.md) | 原作关注热路径分配和资源回收，Nova 按调用方与生命周期显式检查实现，性能结论需要同场景的前后测量。 |
| [ai-code.md](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/rules/ai-code.md) | 原作要求游戏角色意图可读且决策耗时可测，Nova 用固定场景观察角色的输入和反馈，性能预算由项目在目标设备实测。 |
| [network-code.md](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/rules/network-code.md) | 原作要求权威端校验关键状态并处理重连，Nova 在业务接口显式验证断线和重发后的响应，复制策略或预测回滚由具体联网玩法另验。 |
| [shader-code.md](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/rules/shader-code.md) | 原作要求按平台控制着色器变体及性能，Nova 以目标设备截图和同条件测量验收，当前工作室参考未提供自动变体审计。 |
| [narrative.md](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/rules/narrative.md) | 原作要求区分正式设定与试写并校正人物口吻，Nova 对照既有设定和玩家能看到的对白，由项目负责人裁决冲突。 |
| [test-standards.md](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/rules/test-standards.md) | 原作按引擎定义可复现的测试与断言，Nova 用定向 Unity 测试记录环境及实际结果，手感与理解成本另取真人观察。 |
| [skill-authoring.md](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/rules/skill-authoring.md) | 原作要求门禁区分未能判断与失败并用反例验证，Nova 由维护者显式走正反入口并记录未覆盖层级，清单检查只验其声明范围。 |
| [agent-memory.md](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/rules/agent-memory.md) | 原作区分临时缺项与长期可复用经验，Nova 将当前版本状态留在项目交接，稳定依据按知识边界归档，不继承原作的免询问写入例外。 |

#### 原作直接注册的 15 个脚本

| 名称 | 原作行为及 Nova 对应做法 |
| --- | --- |
| [session-start.sh](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/hooks/session-start.sh) | 原作在会话开始或压缩恢复时读项目状态，Nova 的自动反馈另有启动审查，项目阶段与上一轮验收由接手人显式回读。 |
| [detect-gaps.sh](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/hooks/detect-gaps.sh) | 原作启动时对照原型和代码提示缺失的设计或架构资料，Nova 接手时按已有简报与版本找缺口，未注册等价的全工程启动扫描。 |
| [validate-commit.sh](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/hooks/validate-commit.sh) | 原作提交前检查暂存的 JSON 并提示设计文档缺项，Nova 提交时按授权核对实际差异并运行对应检查，未注册这套工作室提交拦截。 |
| [validate-push.sh](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/hooks/validate-push.sh) | 原作在受保护分支推送及部分发布动作前给出提醒，Nova 以目标仓库和发布入口核实授权，工作室索引不会自动审查 Git 命令。 |
| [validate-registry.sh](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/hooks/validate-registry.sh) | 原作写入实体或技术需求登记表前比对新旧条目并提示删号或非法状态，Nova 显式核对项目权威表与关联需求，未自动维护这两份上游登记表。 |
| [validate-write.sh](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/hooks/validate-write.sh) | 原作在工具写入前检查受保护文档和配置及原型范围，Nova 在实际编辑入口复核写入范围与资源归属，未挂载该通用写前提醒。 |
| [validate-read.sh](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/hooks/validate-read.sh) | 原作拒绝整读超过阈值的指定文档并返回章节位置，Nova 要求按需定位权威正文，未使用等价的宿主读取拦截。 |
| [validate-assets.sh](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/hooks/validate-assets.sh) | 原作在编辑资产后检查数据 JSON 并提示适用的资源命名问题，Nova 经项目导出和实际加载受理验收，未自动运行上游资产目录扫描。 |
| [validate-skill-change.sh](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/hooks/validate-skill-change.sh) | 原作在改动 Skill 后提示运行定向测试，Nova 由维护者显式验证发现入口和改动结果，当前参考没有每次编辑后自动提示的钩子。 |
| [notify.sh](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/hooks/notify.sh) | 原作收到通知时尝试显示 Windows 桌面提醒，Nova 在对话交代等待理由并沿用项目已授权的通知渠道，未安装工作室通知器。 |
| [pre-compact.sh](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/hooks/pre-compact.sh) | 原作只把上下文压缩时间写入日志，Nova 以项目交接文档保存可恢复的信息，未注册相同的压缩事件日志。 |
| [session-stop.sh](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/hooks/session-stop.sh) | 原作在结束时异步归档会话状态与工作摘要，Nova 的 Stop 钩子观察任务收尾，项目里程碑和未验条件仍需显式交接。 |
| [log-agent.sh](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/hooks/log-agent.sh) | 原作在子任务启动时记录代理身份，Nova 由主责人说明分工和目标，未注册独立的工作室启动审计日志。 |
| [log-agent-stop.sh](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/hooks/log-agent-stop.sh) | 原作在子任务退出时记录代理与会话标识，Nova 由主责人回收结果并区分自审和独立复核，未挂接对应的结束日志。 |
| [validate-agent-artifact.sh](https://github.com/Donchitos/Claude-Code-Game-Studios/blob/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/hooks/validate-agent-artifact.sh) | 原作在子任务结束时从交接约定提取产物路径并在缺失时提醒，Nova 要求接手人显式打开产物核对版本，未从子代理记录自动提取路径。 |

#### hongyuanc 的 10 个动作

| 名称 | 原作行为及 Nova 对应做法 |
| --- | --- |
| `session-start` | 独立版启动时读取分支和当前迭代资料形成摘要，Nova 有单独的自动反馈启动审查，具体阶段和入口由接手人从项目交接回读。 |
| `detect-gaps` | 独立版对照代码量及设计或架构资料提示缺口，Nova 按当前可玩目标和已有文档显式查缺，未运行独立版的文件数量启发式扫描。 |
| `validate-command` | 独立版在执行前识别破坏性 Git 操作并检查暂存数据与推送目标，Nova 在授权的 Git 或发布入口核对目标和差异，未部署独立版的命令拦截器。 |
| `validate-assets` | 独立版在小写 assets 路径变更后提示命名与 JSON 格式问题，Nova 用 Unity 项目的资产路径和加载验证受理，未安装这套大小写及命名规则。 |
| `validate-skill-change` | 独立版根据修改的 Skill 名称提示要运行的检查，Nova 由维护者显式验证投影与行为，未注册同类编辑后通知。 |
| `pre-compact` | 独立版在压缩前汇总会话状态和待办并写压缩日志，Nova 通过显式交接保留未验事项，未自动向宿主注入这段上下文。 |
| `post-compact` | 独立版在压缩后提示恢复已保存的活动状态，Nova 依既有项目材料显式回读同版入口与待办，未注册工作室的压缩后恢复动作。 |
| `subagent-start` | 独立版将子代理启动身份追加到项目审计日志，Nova 通过主责人的分工说明建立归属，未另外记录这个宿主事件。 |
| `subagent-stop` | 独立版把子代理完成事件写入日志而不验证承诺产物，Nova 由主责人打开实际结果核对证据，未自动复刻完成日志。 |
| `session-stop` | 独立版结束时按现有状态和 Git 活动追加会话归档，Nova 的自动反馈观察收尾状态，项目交接仍需显式核实构建和未验项。 |
