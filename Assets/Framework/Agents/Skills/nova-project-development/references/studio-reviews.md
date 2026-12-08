# 游戏制作专业评审

从当前要做的决定选一项评审。例如，排进迭代前选 QL-STORY-READY，功能做完选 QL-TEST-COVERAGE。28 项分别对应上游的一份评审。项目的需求、构建、看板和已有说明都可以当输入，评审结果写回原任务。[制作角色与交接](studio-roles.md) · [制作模板](studio-templates.md) · [需求验收与放行](studio-checks.md#需求验收与放行)

在当前安装包的 `Agents/Skills/nova-project-development` 目录，可执行 `python3 scripts/find-studio.py --sources .claude/docs/director-gates` 查看全部来源，或用 `python3 scripts/find-studio.py --source .claude/docs/director-gates/ql-story-ready.md` 离线读一项原文。

## 怎样记录结论

| 本轮决定与评审编号 | 版本、材料和可重现的观察 | 结论与理由 | 下一动作、负责人和复核条件 |
| --- | --- | --- | --- |
| 〔要不要开始哪项工作〕 | 〔链接或项目内位置，具体段落、构建或操作〕 | 〔通过／有疑问／退回／未评／不适用，指出哪条证据决定了结论〕 | 〔缺什么、谁负责、在什么版本或条件下复评〕 |

- **通过**表示证据满足当前决定。**有疑问**写明待澄清项以及它会影响的工作。**退回**指出必须修正的矛盾或缺失，并给出复核方法。例如阶段明确要求的交付件已确认缺失，足以退回。**未评**用于还没见到输入、没运行相应测试或缺席的独立评审。**不适用**写明当前平台、阶段或已确认的范围依据。
- 单人可在同一张需求单上以负责人与复核者两个视角记录自己的检查，标注同一执行者。团队把需要决定的具体问题和证据交给相应岗位，写明接手人。阶段放行、范围调整和美术方向选定由项目有权决定的人确认。
- 阶段评审沿用项目选定的深度。对照上游，轻量（minimal）由制作人核对，标准（standard）另核技术，完整（full）再核创意和美术。先取该阶段、该深度的必需项与建议项。后续阶段才需要的材料写明何时再看。项目可沿用现有计划记录各项判断。

## 体验与叙事

下列创意评审由创意负责人承担，ND-CONSISTENCY 由叙事负责人承担。常规评审原文以 APPROVE／CONCERNS／REJECT 记录，阶段评审以 READY／CONCERNS／NOT READY 记录。

| 何时用 | 带来的材料与要检查的证据 | 交回什么，何时退回 |
| --- | --- | --- |
| 体验支柱确定或修订后 [CD-PILLARS](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/docs/director-gates/cd-pillars.md) | 给出各支柱的定义、检验问题、应避开的体验、核心幻想和独特卖点。让两个真实设计选择各试一次，看是否有选项会违反支柱、两条支柱冲突时能否取舍，以及跟相近作品有何区别。 | 每条支柱写一个正例、反例或需改写的地方。无法排除任何选择，或无法指导主要取舍时退回。 |
| 系统拆解完、开始写系统设计前 [CD-SYSTEMS](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/docs/director-gates/cd-systems.md) | 给系统清单、依赖瓶颈、最小可玩至完整版的优先级和支柱。简报尚无支柱时，使用其核心玩法与目标感受并注明。串起最小可玩层的一轮操作，为每项关键感受找到负责的系统。 | 列“缺少承接的感受／无明确用途的系统／缺少的核心动作”。最小层可以支撑核心体验则通过，关键环节缺失则退回重拆。 |
| 一份系统设计写完 [CD-GDD-ALIGN](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/docs/director-gates/cd-gdd-align.md) | 对照系统设计、支柱或简报、目标审美体验和文中承诺的玩家感受。逐节找出促进或削弱支柱的具体规则。 | 交回“条款→受影响的感受→保留或修改建议”。核心规则抵触支柱时退回该设计。 |
| 故事、设定或对话稿需检查整体方向 [CD-NARRATIVE](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/docs/director-gates/cd-narrative.md) | 直接对读稿件、体验支柱、语气说明和引用的既有设定。指出一句台词或一个事件会让玩家形成什么理解。 | 给创意方向意见和冲突出处。能服务目标体验且语气、世界规则一致则通过，破坏世界连贯性则退回。 |
| 对话、物品文案或剧情变动影响人物、阵营 [ND-CONSISTENCY](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/docs/director-gates/nd-consistency.md) | 对照角色与阵营档案、世界规则、语气指南和新增原句。检查角色在该时刻能否知道这件事、是否会这样说，前后事件能否同时成立。 | 给编剧“原句／已有事实／建议改法”。影响叙事基础的矛盾退回，局部用词待改可逐句标疑。 |
| 收到真实试玩观察后 [CD-PLAYTEST](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/docs/director-gates/cd-playtest.md) | 给试玩报告或原记录、具体假设、目标感受和支柱。逐项对照玩家实际选择、原话与相同条件下的反例，找出反复偏离体验的机制组合。 | 写明哪项体验得到支持、哪处存在差距。观察显示核心体验缺失则退回设计。缺玩家观察填未评，并保存可复用的试玩问题。 |
| 完整深度转阶段 [CD-PHASE-GATE](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/docs/director-gates/cd-phase-gate.md) | 给目标阶段必需件、已有设计与构建、支柱与核心体验。找出当前设计、架构或可玩版本中会改变玩家选择的决定，逐项回到相应支柱。 | 写“可进入／需澄清的设计分歧／必须解决的体验阻塞”及影响。指出该阶段应有的材料和复核入口。 |

## 美术方向

| 何时用 | 带来的材料与要检查的证据 | 交回什么，何时退回 |
| --- | --- | --- |
| 体验支柱确定，选择视觉方向 [AD-CONCEPT-VISUAL](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/docs/director-gates/ad-concept-visual.md) | 给一句玩法、独特卖点、支柱及检验方法、已知平台与参考画面。并排拟 2～3 个有名称的方向，每个写一条画面规则、情绪、形状语言及配色含义。 | 多个可行填 CONCEPTS，交决定人选择。一个明显更适合首要支柱填 STRONG 并给理由。支柱无法区分方案填 CONCERNS，标出缺少的维度。尚未选定时保留候选。 |
| 美术规范草案完成、开始成批制作前 [AD-ART-BIBLE](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/docs/director-gates/ad-art-bible.md) | 给美术规范、目标感受、已选方向、平台与性能约束。对照配色与情绪、造型与视觉规则、角色自由度、资产规格。试着让接手人仅凭规范列出做一件资产所需的信息。 | 列可开工资产及需澄清的章节。跨章节规则冲突或规格超出目标平台能力时退回。 |
| 新资产类别或技术美术决策影响画风 [AD-VISUAL](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/docs/director-gates/ad-visual.md) | 给参考图或风格描述、对应规范、资产样片、目标平台和预算。放进目标画面对照，并查制作管线能否稳定产出。 | 写“样片位置／偏差／改法或平台验证”。样式吻合且成本可承担则通过，违反关键风格或产生阻断性制作风险则退回。 |
| 完整深度转阶段 [AD-PHASE-GATE](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/docs/director-gates/ad-phase-gate.md) | 给当前阶段清单、已有视觉材料、选定方向及现有美术规范。请接手人据此指出下一批资产如何开工、哪个视觉决定再晚会导致返工。 | 列该阶段已满足的视觉要求及延期决定的影响。缺当期必需视觉依据、导致无法开工时退回并点名缺件。 |

## 制作计划

| 何时用 | 带来的材料与要检查的证据 | 交回什么，何时退回 |
| --- | --- | --- |
| 明确最小范围和时间后 [PR-SCOPE](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/docs/director-gates/pr-scope.md) | 给完整愿景、逐层可裁范围、最小可玩版本、可用人数与时间。逐层删去最后一层，检验余下是否仍能完整游玩、最可能在哪一层截断。 | 现实可交付填 REALISTIC，需要收窄估算填 OPTIMISTIC，最小版仍超容量填 UNREALISTIC，给出改范围或改日期的选项。 |
| 大任务刚拆好、尚未细分小任务 [PR-EPIC](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/docs/director-gates/pr-epic.md) | 给每项范围及约束它的架构决策数、所在层、顺序、团队容量和里程碑日期。可直接使用草案。检查前置输出何时可用，基础层完成后核心层下一迭代能否启动。 | 给出应合并、拆小或换序的具体大任务。按期可做为 REALISTIC，有调整项为 CONCERNS，当前结构无法交付为 UNREALISTIC，先改再细分。 |
| 迭代定稿前或中途加需求 [PR-SPRINT](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/docs/director-gates/pr-sprint.md) | 给任务、估算、依赖、实际可用工时、上期余项和里程碑。把隐藏前置和低估工作量的项摆回时间线。 | 填 REALISTIC／CONCERNS／UNREALISTIC，列可保留的最短成果、该推迟的具体任务和接手人。仍超容量时退回重排。 |
| 评估里程碑或变更交付范围 [PR-MILESTONE](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/docs/director-gates/pr-milestone.md) | 给目标和日期、完成比例的计算依据、阻塞数、可用历史速度。估算剩余时间，列三项主要风险、不可裁目标和可裁范围。依据不足时注明。 | 填 ON TRACK／AT RISK／OFF TRACK。每个风险附缓解办法。预期失期时同时给出保日期需裁什么、保范围要延多久及估算依据。 |
| 任一深度转阶段 [PR-PHASE-GATE](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/docs/director-gates/pr-phase-gate.md) | 核对当期必需件、人数、阻塞任务及顺序。进入生产前按当前阶段要求判断。进入生产及以后，轻量核简报中的制作顺序，标准或完整核迭代计划及头两轮的依赖与容量。 | 给 READY／CONCERNS／NOT READY 并注明影响开工的交付或依赖。已知当期必需件缺失可直接退回。未来阶段所需材料注明到期再查。 |

## 技术方向与程序

技术负责人核技术方向，主程序核具体实施。可行性评审要回答“以现有引擎和人手能否做出”，架构决策记录（ADR）评审要回答“为何这样做、在哪些条件下仍成立”。

| 何时用 | 带来的材料与要检查的证据 | 交回什么，何时退回 |
| --- | --- | --- |
| 早期概念遇技术未知项 [TD-FEASIBILITY](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/docs/director-gates/td-feasibility.md) | 给核心循环、目标平台、引擎或待选引擎、已知风险。为可能推翻概念的风险、影响引擎选择的风险、单人容易低估的工作分别列验证办法。 | 填 VIABLE／CONCERNS／HIGH RISK。交最小验证、缓解办法和触发收缩范围的结果。核心循环依赖不可满足的条件时退回。 |
| 系统依赖图初步达成一致 [TD-SYSTEM-BOUNDARY](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/docs/director-gates/td-system-boundary.md) | 给各层、完整依赖边、瓶颈和环。圈出重复所有权、共享可写状态、基础层反向依赖功能层、职责过大的系统，推演一次按依赖开工的顺序。 | 交“哪条边／谁改／改后如何断开”。能在设计中澄清的接口列疑问，改变分层或所有权才可消除的环退回重拆。 |
| 单份 ADR 待接受 [TD-ADR](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/docs/director-gates/td-adr.md) | 给决策问题、采纳和放弃的选项、代价、关联需求与 ADR、实际引擎版本。定位依赖记忆而尚未按版验证的 API 假设。 | 给可接受的理由或要补的试验。问题含混、替代方案缺依据、关键假设错误时退回。 |
| 架构初稿或重大修订完成 [TD-ARCHITECTURE](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/docs/director-gates/td-architecture.md) | 给架构、技术需求编号及总数、ADR 状态、引擎知识缺口。逐项反查需求，检查高风险领域是否有处理或待解问题、接口能否实现、基础层开工决策是否齐备。 | 交“需求→决策→未解项”。基础层欠缺关键决定或架构违反已知约束时退回，并点名被阻业务。 |
| 架构初稿交程序或拟采用新模式 [LP-FEASIBILITY](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/docs/director-gates/lp-feasibility.md) | 给架构、技术需求基线及 ADR 状态，从一名实施者角度推演一条真实调用。在项目所用语言、引擎和框架中查接口、缺失合同、难以维护或难以实现的做法。 | 填 FEASIBLE／CONCERNS／INFEASIBLE。交首个须补定义的接口、替代做法与验证入口，关键路径无法按设计实现时退回。 |
| 技术选型依赖具体引擎 API [TD-ENGINE-RISK](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/docs/director-gates/td-engine-risk.md) | 给 API、精确引擎及包版本，查此版本的签名、命名空间、行为和弃用记录。版本文档、解析后的代码或最小复现优先，当知识时间界限已知时一并注明。 | 能在目标版本取证则通过，出处或行为待核列疑问。发生不兼容时退回，给经该版本核实的替代方案或补查方式。 |
| 架构约束已提取、准备发布给实施者 [TD-MANIFEST](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/docs/director-gates/td-manifest.md) | 给分层的规则预览及数量、来源 ADR、引擎版本与技术偏好依据。抽出每条强制、禁止或性能阈值与出处对照，也从每个已接受 ADR 反查遗漏。 | 逐条列遗漏、误引、超出来源的新增限制。错误或无来源的硬约束退回，修正后重新核对。 |
| 设计影响报告出炉、尚未改 ADR [TD-CHANGE-IMPACT](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/docs/director-gates/td-change-impact.md) | 给完整报告与变更，为受影响 ADR 标“仍有效／需复核／可能被替代”，沿引用关系追到相关系统。重点找已标有效但前提已经变化的决定。 | 交误分等级、遗漏依赖和建议动作。重要的连锁影响漏查或方案破坏约束时退回重评。 |
| 标准或完整深度转阶段 [TD-PHASE-GATE](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/docs/director-gates/td-phase-gate.md) | 给当期必需件、系统设计、当前 ADR、引擎版本依据和可用构建。进系统设计看概念能否实现。进技术准备看系统描述能否定架构。进预生产看基础决策。进生产及以后在构建核对架构、风险与本阶段性能预算。 | 给 READY／CONCERNS／NOT READY。指出当期无法开工的具体风险和所需验证，后续阶段的要求记录适用时间。 |
| 开发任务实现后、合入前 [LP-CODE-REVIEW](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/docs/director-gates/lp-code-review.md) | 给实际变更、需求验收条款、系统规则、约束该实现的 ADR。检查正常与失败调用、接口职责、代码规范、公开 API 可测试性与文档，并用一个反例走设计规则。 | 给定位到代码或复现条件的意见。验收和边界满足则通过，违背规则或影响正确性必须修改的项退回。 |

## 测试与验收

| 何时用 | 带来的材料与要检查的证据 | 交回什么，何时退回 |
| --- | --- | --- |
| 小任务进入迭代前 [QL-STORY-READY](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/docs/director-gates/ql-story-ready.md) | 给需求原文与编号、任务类型、逐条验收标准。逻辑项找可验证的输入输出，集成项找可控环境，画面、交互或配置项指定可观察结果。需整包才能测的项记 DEFERRED，约定版本与后续入口。 | 填 ADEQUATE／GAPS／INADEQUATE。给每条缺口的改写，例如把“流畅”改成指定设备、操作和可测目标。无法据此判断完成的需求退回。 |
| 实现完成、标记需求完成前 [QL-TEST-COVERAGE](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/docs/director-gates/ql-test-coverage.md) | 给各类任务、实际测试及结果、设计中的验收条款与边界。逻辑看已通过的测试，集成看集成测试或有记录的试玩，逐条标出覆盖它的证据、失败或未执行项。 | 填 ADEQUATE／GAPS／INADEQUATE。交未覆盖的需求和最小补测用例，关键逻辑未测退回。无测试记录的项保留未评，玩家观察另记其来源。 |

**填写示例（假设）**。评审 QL-STORY-READY，目标是判断“结算后可以重试”能否排入迭代。已知输入是结算页连续点击两次，设计写明只开一局。现在仍缺“启动失败时停在哪一页”的预期，结论填“有疑问”。策划补上失败状态，QA 随后核对两条预期是否均可观察。日后构建通过的记录再交 QL-TEST-COVERAGE。

上述评审经 Nova 改写。上游专岗或模型名仅用于追溯。项目采用自己的人员分工与模型设置。[上游评审目录](https://github.com/JuckZ/Claude-Code-Game-Studios/tree/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/docs/director-gates) · [许可](studio-license.txt)
