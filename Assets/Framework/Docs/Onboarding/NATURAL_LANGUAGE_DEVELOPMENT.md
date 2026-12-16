# 用自然语言驱动 Nova 开发

用户只需描述希望游戏发生什么变化，例如“给大厅加设置页”“把这批关卡数据接入”“解释并调整请求超时”。Codex 先读取当前项目事实，复用 Nova 已有 Skill 与执行接口，完成源数据、配置、资源、业务调用和验证链。只有确实需要用户决定的规则、素材、协议或外部账号才补问；不要求用户记忆类型名、菜单路径或导出顺序。

即使用户只提 Unity 或功能名称，也先按 [NA-002：先核对当前能力，再选择接口或提出补充](DEVELOPMENT_CONSTRAINTS.md#na-002先核对当前能力再选择接口或提出补充) 识别 Nova；明确任务直接选 Operation，首次识别或范围不明进入 [项目任务路由](../../Agents/Skills/nova-project-router/SKILL.md)。通用 Unity Skill 在已选路径内补充引擎操作。

当前能力由 [任务与功能导航](../../Agents/coverage.json)、所属源码/XML、Docs 与 Skill/Action 契约共同给出。自动生成的符号索引只定位身份、位置与文档，不保存第二份人工语义。导航与结构通过不能代表人工已审或运行完成；任务须在本次执行验收。实际计数使用下面的只读命令查询，不另存进度或历史验收摘要。

## 从玩家目标开始

直接说明要得到什么。例如“保底后多久能换到奖励”可以拿到计算条件和估算，“帮我整理试玩笔记”先整理玩家实际做了什么。“只导出数值表”直接导表。已有任务的追问沿用上文，指向不清时先确认对象。无需用户记忆命令、改工程根规则或开启制作观测。

需要制作判断时，首次可直接从工程根目录运行 `python3 -B "<FrameworkRoot>/Agents/Skills/nova-project-development/scripts/find-studio.py" --menu --with-basics`。它会一起返回当前安装包的「日常研发的共同入口」「日常研发的最小原则」和全部可自然选用的方法用途。完整读到两节原文就无需重复打开文档。消费项目仍须按共同入口单独核对钩子授权。速查不登记选用，也不加载制作观测。

已知方向时可在 `--menu` 后列出一个或多个分组。已读过共同说明时省略 `--with-basics`。分组内找不到合适的方法时，用 `--menu` 看全部用途。旧包缺少合并查阅选项，或返回的共同说明不全时，分别读取两段原文。只替换文件清单里的路径前缀或按每关时长算合计时，直接按共同入口处理，无需查制作手册。

只说“把试玩录屏剪在一起转成 MP4”就按媒体处理。要求依据录屏列出故障的回归用例和预期结果时，优先核对回归用例。明确选用后，按工具返回的目标、做法和完成条件执行，再根据[已有结果决定是否交接](STUDIO_TASK.md#按结果交接)。

多个交付目标可分行编号。完整匹配当前手册用途时，优先按目标顺序给出建议。提示最多列三项，仍要按原请求核对所有交付。

例如，“重跑已有用例”按现成步骤操作，“从现有用例里挑出每版要重跑的项目”要确定回归范围。“报告里断线重连打勾了吗”只查原表，“这些记录能证明玩家回到原桌了吗”要对照验收条件检查证据。只问十次中失败两次的通过率，直接回答 80% 即可。

没有明确建议或几种方法接近时，提示会再看你要处理的对象和希望得到的结果。例如，同样是棋局回放，比较几种存法并写下选择理由，适合做技术取舍。要验证回放中断后能否继续，需要列出验证步骤和预期。即使只有一个建议，也要核对它能否回答原问题。需要专业判断且建议不合适时，用下文的 `--menu` 查看全部用途后再选。

[制作入口](../START_HERE.md#日常研发的共同入口)由当前包随技能同步。提交提示、任务查询和[制作手册](../../Agents/Skills/nova-project-development/scripts/find-studio.py)共用[制作意图清单](../../Agents/Skills/nova-project-development/references/studio-intents.json)。按任务查询时，`workflowCandidates` 只提供相应工作流的候选编号。查询与推荐不授权执行。选择不明确时，从已解析包的手册脚本目录运行 `python3 -B find-studio.py --menu qa-testing playtest-ux`（Windows 用 `py -3`），只看功能测试和真人试玩的用途。可以给一个或多个入口短名，也可用完整技能名，例如 `nova-project-game-qa-testing`。入口未知时用 `--menu` 看全部。速查只列自然入口，不会上报为逐项查阅或选用。宿主未提供提示时，直接按目标和当前对话选用。已启动的会话若未发现新增技能，先核对当前包与受管同步结果，再在新会话确认。

**先分清用户要解决的问题，再看推荐。**例如，别人递来一份玩法说明，可能要你逐条核对技术方案，也可能只想把标题复制到周报。前者按架构评审处理，后者直接复制。 “首关第三波才引入新机制，怎么教”侧重关卡设计，“找几个新人试试，看他们能否自己发现”侧重试玩，“确认前两波不会触发”侧重测试。多任务按各自的交付物拆分。已经做完或取消的事项只提供背景。询问某个命令的参数或用法时直接解释，不启动工作流。

可以直接改口。例如“准备回归用例，另外安排真人试玩。试玩先放一放”，只需准备回归用例。“测试用例要覆盖订单取消”仍然需要测试。宿主在同一轮再次送来文字时，建议会按这次收到的内容更新。只收到“人数改成三人”这类补充时，要结合前文保留原来的任务，不能只凭最新建议放弃其他交付。

同一份录像，说“按读写代码还原录像格式”会整理实现说明，只问文件头的版本号就直接读数。[资料操作与交付条件](../../Agents/Skills/nova-project-development/references/studio-operations.json)帮助区分直接操作和专业判断。“把现成的测试计划导出 PDF”只处理文档，“写个测试计划导出 PDF”还需要先完成测试计划。

给出同一份材料，问法不同，做法也会不同。例如，关卡做完了不一定已经能从游戏里进入。问“答应的六关，玩家实际能玩到几关”时，要逐关核对入口和实测记录。问“哪些旧贴图能清掉”时，要查引用和实际加载情况。只要把录像按关卡号排序，直接整理文件名即可。

可以先问，再补条件。例如“这几张贴图能直接删吗？表里有旧版体积。结算页会临时加载。”要先查实际引用和加载情况。即使候选里出现美术规格，也别按尺寸决定能不能删。需要的是新图的交付尺寸和格式时，再看美术规格。

测试记录中的“2 次跳过”保留为次数。问“为什么单跑能过，接着上条跑就会挂”时，要对照运行顺序和初始状态。问“这段录像能证明手柄操作通过吗”时，要看录像实际用了哪种设备、哪个版本，是否验证了要求的操作。

先看这次需要决定什么。比如“重跑现有的读档测试”可以直接操作，“让新同事拿到工程就能自动检查旧存档”需要搭建测试入口。“把录像链接贴到回归表里”只需整理资料，接着问“能证明断线后回到了原来的房间吗”时，还要对照验收条件检查证据。若推荐只匹配了材料标题，按实际要求改选或跳过。

提交提示会先列出制作方向，帮助核对实际目标，再给出候选方法和[制作手册](../../Agents/Skills/nova-project-development/references/studio-workflows.md)中的用途。只有一个候选也可能选错。例如，“新功能的说明已写好，挑出最少要测的情况”应按功能验证处理。即使提示先推荐玩法设计，也可改选测试方法。方向清单只作对照，不代表需要逐项查阅。

遇到容易混淆的要求，提示可能列出“用途对照（未选用）”。例如“工时都填好了，按人手重新排一遍”要排任务，无需重新估时。可用 `--menu sprint-planning --with-basics` 只看这个方向。方向不符时，去掉分组名就能查看全部用途。

只看用途即可排除的候选无需打开。都不合适时，按交付目标另选或直接完成单项操作。查不到可靠的用途说明时按编号复核。速查始终只读，使用 `--menu --with-basics` 时也能保留提示中的 `--local-only`。

| 直接这样说 | 应优先考虑的结果 |
|---|---|
| 对照 DailyGift.md 列出断线重登和连点时应该看到的结果 | 准备功能验收步骤，写清初始状态、操作与预期 |
| 把测试用例标题加粗 | 只改排版，不启动测试 |
| 代班同事需要独立跑通工程，给他留一份说明 | 写明入口、当前进度、首项任务和怎样确认能接手 |
| 给外包画师列一份能估价的素材清单 | 列出要交哪些素材、各几份、尺寸和验收要求 |

“每关给 8 枚，过 9 关一共拿多少”直接算出 72 枚即可。“开局有 15 枚，过 9 关要攒到 90 枚，每关最少给多少”要按目标反推。用 `balance-check` 验证相邻整数，每关 8 枚时共有 87 枚，9 枚时共有 96 枚，所以最少给 9 枚。

接着说“比较这两种方案的利弊”，通常仍在问奖励设置。另有“同时比较两套存档方案的利弊”这样的技术目标时，再单独核对技术选型。每项建议都应能对应到用户实际要求的结果。

只要求翻译一句话、执行已明确的单项操作，或明确拒绝制作流程时，直接处理原请求。提交提示过滤掉全部目标时不再附加制作菜单。对“再按刚才的方向来一份”这样的追问，即便没有具体候选，仍结合当前对话选方法。

本轮确定要使用具体制作方法时，从工程根目录单独运行 `python3 -B "<FrameworkRoot>/Agents/Skills/nova-project-development/scripts/find-studio.py" <正式原名> --kind workflows --with-skill --select --turn <本轮匿名编号>`，一次读取所属入口全文、做法和完成条件。已读过入口时可省略 `--with-skill`。没有本轮编号时省略 `--turn` 及其参数，不能沿用上一轮的编号。只查用途用 `--menu`。只有一个候选、与当前入口和手册一致且没有其他用途需要对照时，提示才会预填方法名。核对用途后再决定是否采用，也可改选。提示带 `--local-only` 时保留它，命令只读本地资料，不登记制作观测。详见[记录条件](NOVA_ISSUES.md#制作体系能力使用观测)。选用方法不会代替工程实施、验收或发布授权。

查到具体方法后，对照「何时接下一步」决定是否继续。例如，核算后发现获取时间已经符合目标，若只问耗时就直接回答。若还想查清玩家为什么中途放弃，再结合实际试玩记录分析。读到下一步的名字不表示已经选用。需要参考资料时，将 `templates:economy-model` 这样的标注拆成原名和类别，用 `python3 -B find-studio.py economy-model --kind templates` 单独查看即可。

## 查询、解释和固定操作

安装包中的 [Agents/Tools/nova_capabilities.py](../../Agents/Tools/nova_capabilities.py) 提供确定性查询，Python 标准库即可执行，不加载 Unity、不修改业务文件、不执行任意源码；查询缓存仅写项目 Library。开发仓例子：

```sh
python3 -B Assets/Framework/Agents/Tools/nova_capabilities.py --root . inventory --kind tasks --query '配置' --detail summary --limit 5 --json
python3 -B Assets/Framework/Agents/Tools/nova_capabilities.py --root . inventory --kind features --detail summary --json
python3 -B Assets/Framework/Agents/Tools/nova_capabilities.py --root . inventory --kind functions --query 'AppComponent.CheckAsync' --detail summary --json
python3 -B Assets/Framework/Agents/Tools/nova_capabilities.py --root . describe runtime.App --detail summary --json
python3 -B Assets/Framework/Agents/Tools/nova_capabilities.py --root . describe '<精确任务或函数 id>' --detail full --json
```

消费项目把脚本路径替换成已核实的 [Agents/Tools/nova_capabilities.py](../../Agents/Tools/nova_capabilities.py)，`--root` 为消费项目根；需要显式包位置时，`--agents-root` 指向上文已核实的 [Agents 目录](../../Agents)。Windows 使用 `py -3 -B`。`inventory` 支持 `functions / fields / files / inputs / entries / features / tasks`，默认25条、最多200条，按 `nextOffset` 分页。默认 `summary`；锁定精确函数或任务 ID 后用 `describe <id> --detail full` 展开。同名和重载存在歧义时返回候选，不猜选。

查询任务可直接输入“给按钮加个点击音效”或“能不能打包”。`queryStatus=matched` 表示词句匹配；`related` 给出可能相关的业务目标；`no_match` 表示这次没有搜到，可以缩短为领域词或改查准确任务 ID。确认目标后从对应 Skill 读取执行合同。

查询云存档、客服、广告等独立包任务时，可用 `inventory --kind tasks --query 云存档` 或按准确包名搜索。支持独立包导航的 Framework 会在任务的 `packages` 中给出候选包和本机状态。打开 `resolved` 对应的 `index` 阅读实际安装包的说明。`unresolved` 表示工程已声明或锁定依赖，当前仍缺唯一可核实的包根；`missing_index` 表示已找到包而文档入口缺失；`not_installed` 表示当前依赖中未找到该包。候选包按业务需要选择。Framework 的便携函数索引仅覆盖本次分发的文件，独立包的具体接口和启用情况需在当前工程核实。早期版本未提供这些字段时，沿[独立包文档发现入口](../Runtime/Modules/SDK/INDEX.md#sdk--kit-包文档发现)读取当前安装包。

日常函数查询只取命中的索引条目、所属导航和实际来源文件，不加载全库 Docs/知识/源文件。首次使用便携快照时在项目 `Library/Nova/AgentIndex/` 建立 SQLite 派生缓存；后续按键读取。快照变化则重建缓存，缓存可删除，不入 Git。安装包已携带便携索引，查询只需 Python 标准库，无需 .NET。

Windows 上首次查询或快照变化后若出现 `[Errno 9] Bad file descriptor`，先核对报错是否在 [nova_api_index.py](../../Agents/Tools/nova_api_index.py) 的 `_build` 同步临时库时出现。旧版在此处使用了只读句柄。升级到包含修复的 Framework 后，直接重试原查询，再查一次确认可复用缓存。新版仅对临时库使用可写句柄，磁盘同步成功后才替换原缓存。同步失败会保留原缓存，下一次查询仍会按当前快照重新检查。

输出的 `sourceStatus` 区分 `current / stale / unavailable / not_applicable`，只说明当前位置是否可用；`semanticReview=not-performed` 明确工具没有进行人工语义审查。`full` 只在文件和 span 指纹均匹配时返回正文及附近 XML。参数含义与来源在 XML/Docs 查阅；声明默认值不能当作当前资产值。读取源码不授予执行任意 C# 的权限。

固定的导出、构建、包管理等操作复用已声明的 Action 或已有 CLI/Pipify。Project Action 使用 `nova_project_action` 的 live `describe → plan → execute → verify`；确认与目标绑定，重复调用、domain reload、取消和失败按当前契约处理。开放式页面设计与业务代码仍由 Operation Skill 编排，通过 Unity Editor 修改资产并验证，不能用万能反射入口代替。

## 每个业务任务的执行闭环

例如第一次说“导出 UI 数据和音效数据”，完成两个模块各自的核验后，Codex 会在本机整理步骤。下次说“帮我刷新界面数据和声音数据”时，可直接复用[同一条日常批次](../../Agents/Skills/nova-project-configure-pipeline/SKILL.md#直接复用日常批次)。包含修改表源的任务先完成并核验源修改，到导出阶段再匹配，不能把修改源和验证效果也算成已自动完成。

所有 Nova 研发任务先从[共同入口](../START_HERE.md#日常研发的共同入口)读取[最小原则](DEVELOPMENT_CONSTRAINTS.md#日常研发的最小原则)。项目组可以说“把这个想法做成可玩的版本”或“把这轮试玩交给下一位成员复测”，从[复杂需求梳理](../../Agents/Skills/nova-project-development/SKILL.md)选择所需材料。其他方法按[手册导航](AI_DEVELOPMENT_WORKFLOW.md#按需阅读导航)读取；明确单点操作直接执行已有任务。

业务调用、状态与副作用的判断依据见 [开发与 Agent 执行约束](DEVELOPMENT_CONSTRAINTS.md)。以下“公开领域 API”须先符合其中的消费边界；旧示例、可见接口或 Component 返回的 Manager 不单独构成许可，能力缺口只阻断依赖它的分支。

实参从当前项目的源、配置、对象和已加载运行状态取得，并分清声明默认值和当前有效值；技术名称及路径由 Agent 查阅，业务规则和真实素材由本次目标确定。先冻结唯一目标、源码/资产写集和实际入口，再读取命中 Skill 的必要引用，不为一个目标加载所有任务契约。

已有业务 Owner/Service 优先复用；缺少现成实现时，若创建它属于已授权业务开发目标，可以在项目自有程序集内补明确输入/结果/错误的最小业务胶水。调用当前 Skill 声明的公开领域 API，保留加载时序、身份、重复/并发、取消和退出清理；资产绑定、表源/正式导出、配置和 DLL 链仍由已有 Operation 完成。没有真实素材、协议或规则时推进独立部分并明确缺项，不创建框架 Manager、注册器、万能 C# 执行入口或假成功探针。

最终从已保存的真实入口验证目标效果与失败/退出分支，按各层实际证据报告状态。所有任务共用 [Agent 快速入口的执行与清场规则](../START_HERE.md#执行任务与清场的共同约束)：恢复本轮测试态，清理临时 runner、脚本/meta、日志、marker 和产物，必要 Refresh 后核对目标与工作树，保留正式交付和原有工作。证据缺失或清场残留不能改成完整成功。

## 从需求到可运行功能

| 用户目标 | 复用任务入口 | 必须完成的链路 |
|---|---|---|
| 新项目首次运行 | readiness、entry scene、runtime configuration | 环境/包 → 当前场景与 Nova 根 → 配置 → 编译 → Play |
| PSD/PSB 制作界面 | psd2ugui，再按目标接 UI create/update | 当前设计源/配置 → 编辑树与来源 → 生成或导图 → 资源/视觉证据；AI按本轮识别→应用→检查，业务页面另接注册/导出/入口 |
| 大厅或设置页 | UI create/update、event、persistence | View/Prefab → 表注册 → 导出 → 资源地址与绑定 → 入口/交互 → 保存恢复 → Play |
| 关卡或列表数据 | integrate table、data-driven UI | 权威表源 → 正式导出 → 生成访问代码 → Config/组件引用 → 页面/关卡消费 |
| 声音、多语言、振动 | 各领域已有 Operation | 源表与真实资源 → 导出 → Collector/绑定 → 触发/停止或切换 → 实际效果 |
| 登录、云存档、支付、广告 | onboard SDK/Kit、network、runtime configuration | 包/依赖 → 配置/协议 → 初始化 → 业务调用 → 响应/回调 → Play/真机/后台证据 |
| 构建试玩版本 | preflight、hotfix、bundle、player | 配置/导出 → 所需 DLL/AOT → Bundle → Player → BuildReport/产物；部署另按目标明确执行 |
| 排查失败 | startup/build/device diagnosis | 当前日志/时间窗 → 最早失败函数与阶段 → 直接证据 → 最小修复 → 对应验证 |

这些是复用方向，具体动作和平台限制以当前 Skill 契约和 live MCP 为准，不把尚未封装的任务当成现成可执行功能。

## 新功能如何保持生态闭环

框架维护要求由开发仓工作流门禁定义；消费项目无需访问主仓 `.nova` 或 `Minds`。参数与局部行为保存在源码/XML，流程、配置来源与生命周期保存在已有 Docs，Skill 任务与执行契约真源保存在 Agents，固定行为留在现有领域实现与 Action/CLI/Pipify。新增函数、重载、参数和绑定改变后，必须更新对应文档、功能映射、相邻 XML 和必要执行契约；仅内部等价变化按风险最小复核，不机械制造 Skill。

复用顺序为：现有领域 API → 现有确定性 Action/CLI/Pipify → 现有 Operation 的参数或按需引用 → 有真实跨操作依赖时才新增 Workflow。只有独立用户任务、现有边界不能承载且维护收益明确时，才新增顶层 Skill。函数级审查与任务级封装分别管理，避免“一函数/一参数/一包一个 Skill”。

每个可执行任务说明输入、默认与实际值、写入范围、失败/恢复语义以及最低成功证据。任务 `validation` 统一为 `verify-at-execution`，保留 `required` 要求并使用 `retention=ephemeral`；结果在当次对话报告，不读取旧验收文件。导出成功不证明运行消费成功，请求或 serialID 创建不证明行为完成，编译不证明 Play/真机/后台成功。必要绑定或产物缺失时必须保留未完成状态。

## 维护检查与完整验收

以下命令仅用于 Nova 开发仓维护；消费项目按前文从当前 [Agents/Tools/](../../Agents/Tools/) 定位脚本，不照抄开发路径。

```sh
python3 -B Assets/Framework/Agents/Tools/nova_capabilities.py --root . index --json
python3 -B Assets/Framework/Agents/Tools/nova_capabilities.py --root . check --json
```

`index` 使用 .NET SDK/Roslyn 只读解析当前 C#/Python，临时编译器自动清场，开发快照只写 `Library/Nova/AgentIndex/api-index.jsonl`。完整 AST/XML/调用片段不写第二份长期索引。发布器在独立副本脱敏后生成 `Agents/api-index.jsonl`，以实际分发字节计算指纹和位置；不以私有原文的摘要续签公开副本。

开发/发布入口可显式使用 `check --rebuild --json`，临时解析当前源并在内存检查，退出清理编译器和定位临时文件；首次 Git 检出不必先生成永久 Library 快照。消费项目使用随包快照，不使用 rebuild。

`check` 是显式全量入口，核当前源与输入的新增/删除/字节指纹、文档引用、任务映射、Skill 与 Action 契约。它不标记任何函数 `reviewed`，不维护历史审查完成率，也不代表 Unity、设备或外部验收。任务的确认、写集、锁、幂等、恢复与最低证据要求仍由既有执行契约控制。

### 变更只复核实际影响

修改说明、导航或路径时，修正链接并重建定位索引即可，不需要重新审核全部历史函数。整文件指纹只防止旧偏移读取新源码，不是语义失效判断。

改变行为、参数、权限、失败或恢复方式时，审查实际受影响的函数、共享常量/基类/依赖及跨文件调用方；把新事实更新到相邻 XML、已有模块 Docs 和必要执行契约。不再创建函数九维 JSON、变更桥链或历史审查摘要。自动生成、链接存在及指纹匹配都不能替代这次代码审查。

当次验证在对话中报告，临时材料和未完成事务的恢复状态按 [执行与清场约束](../START_HERE.md#执行任务与清场的共同约束)分别处理。
