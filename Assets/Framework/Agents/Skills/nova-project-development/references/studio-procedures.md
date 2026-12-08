# 游戏工作流的分步做法

在[制作工作流](studio-workflows.md)中找到本次任务，再从该行的“分步做法”进入相应小节。遇到同节的不同分支，只选当前项目和阶段适用的一条。项目自己的需求单、构建和验收记录承接结果。一个人可以兼任各项职责，团队在同一记录上交接版本、决定和证据。

本页对应固定基线下 21 项工作流的 124 份分步参考。每条末尾链接到对应原文件。查看随包原文时，先在本 Skill 目录运行 `python3 scripts/find-studio.py --sources prototype` 查路径，再运行 `python3 scripts/find-studio.py --source .claude/skills/prototype/references/1-question.md`。Windows 将 `python3` 换成 `py -3`。原文里的命令、目录、岗位和默认阈值属于来源项目。Nova 的实际操作从[项目入口](../../../../Docs/START_HERE.md)选择。

## adopt

接手一个已有工程。交付一张能按顺序处理的接入清单，并说明第一项修好后如何复查。

- 定现状。读项目当前认可的阶段、引擎、简报、设计、架构决定、需求和最近构建。找不到阶段记录时，用已有材料推定并标明依据。区分文件缺失、空白和已有有效内容。 [1-detect](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/adopt/references/1-detect.md)
- 试着用原件做一次下游工作。例如能否从系统索引找到设计、从某个决定读出采纳状态、从需求找到验收用例。核对旧格式和现用工具的真实读取方，列出会读错或漏读的字段。 [2-format-audit](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/adopt/references/2-format-audit.md)
- 按影响排序。会使后续输出错误的列阻断。会漏掉验收或令准备工作失败的列高。信息缺失但仍可推进的列中。整理和便利性改进列低。每项附一个受影响的动作。 [3-classify](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/adopt/references/3-classify.md)
- 逐项写原件、目标、处理人、依赖、复核办法。先消除阻断，再补基础配置，然后按设计、架构决定、需求单的依赖顺序处理。可独立完成的低优先事项放后面。 [4-migration-plan](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/adopt/references/4-migration-plan.md)
- 先给出范围和分母，例如审了几份设计、决定和需求，各有几件要修。列前三项对项目的影响，确定本次要处理的范围。 [5-summary](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/adopt/references/5-summary.md)
- 需要保存时，把计划记入项目原接入记录，标明哪些旧需求尚缺编号、决定或用例。保留负责人意见和已有原文，复跑按原编号更新，并记下本项目采用的自审或独立复核方式。 [6-write](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/adopt/references/6-write.md)
- 从清单取第一项真正妨碍后续工作的缺口。旧格式迁移先看预览，引擎身份不明先从工程核实，已有决定读不出状态先补其依据。完成后重跑原先读错的那一步。 [7-first-action](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/adopt/references/7-first-action.md)

## setup-engine

准备引擎环境。已有 Nova 项目从实际的 Unity 版本、启动场景、依赖与已解析 Framework 开始。仅在对应引擎的工程采用下列专属分支。[项目就绪检查](../../nova-project-check-readiness/SKILL.md)

- 先识别已有工程和开发工具，再问目标平台、输入设备、2D 或 3D 及团队经验。已存在可运行工程就沿用，出现候选方案时写选它的依据。 [2-guided-mode](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/setup-engine/references/2-guided-mode.md)
- 对照工程声明、实际安装和本次打开的 Editor 版本。指定升级时再核目标版本的发布说明。找不到相应安装时，把“已声明”和“已实跑”分别记下。 [3-version](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/setup-engine/references/3-version.md)
- 在项目已有技术说明登记引擎、主语言、精确版本和对应参考。核对断开的引用。原项目的 Claude 技术栈段在 Nova 由已有项目规则和包入口承担。 [4-claude-md-stack](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/setup-engine/references/4-claude-md-stack.md)
- 从现有源码核命名、主语言、平台、输入方式及性能预算。给代码、着色器、UI 等指定相应的审查职责。预算未知写待测值和负责人。 [5-technical-preferences](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/setup-engine/references/5-technical-preferences.md)
- 逐项核对引擎、专业分工、命名、运行命令的权威配置及其读取方，迁移时保留项目自定义项。若说明与配置有两个副本，改后从两处读回比对。Nova 继续使用现有配置源。 [5.5-project-yaml](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/setup-engine/references/5.5-project-yaml.md)
- 把当前版本与手头参考支持的版本比较，列出发生变化、影响当前开发的领域。例如渲染管线升级会影响着色器，优先核当前 API、迁移说明和受影响调用。 [6-knowledge-gap](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/setup-engine/references/6-knowledge-gap.md)
- 复用与精准版本匹配的官方手册或包内说明，只补待决问题需要的页。记下版本、出处和仍未验证的细节。无法取得资料时留下待测项。 [7-reference-docs](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/setup-engine/references/7-reference-docs.md)
- 已有工程先核本来就有的文件和手工改动。新 Unity 工程沿项目正式创建和启动流程准备并验证，Unreal 走其编辑器，Web 或 Godot 才取用相应脚手架。 [7.5-scaffold](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/setup-engine/references/7.5-scaffold.md)
- Godot 专用。先定 GDScript、C# 或混合，分别记录脚本命名、目录、两种语言的互调边界以及各文件由谁复查。 [godot-language-config](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/setup-engine/references/godot-language-config.md)
- Web 专用。先辨已有浏览器工程，保留现有依赖锁与脚本。新工程才取 Vite 和 TypeScript 起点。核 Node 和锁定依赖，运行测试与构建，在浏览器打开、操作并看报错。 [web](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/setup-engine/references/web.md)
- 从写入后的文件重新读取版本、语言、运行命令及文档入口，再用工程实际执行入口核对。条目读回不一致时只修对应项并重查。 [8-verify](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/setup-engine/references/8-verify.md)
- 升级分支。列当前版和目标版，查官方迁移说明，对照已用 API、插件及依赖预估改动。变更后重新启动并运行受影响用例，把仍未运行的目标单列。 [11-upgrade](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/setup-engine/references/11-upgrade.md)
- 交出引擎和语言版本、受影响配置、可用的启动或测试入口、已取得的运行证据、资料缺口和下一项动作。接手者能用所列入口复查。 [12-output-summary](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/setup-engine/references/12-output-summary.md)

## brainstorm

从灵感形成值得验证的概念。最后交给原型的应是一个可能被推翻的问题。

- 先写目标玩家与要带来的感受，发散出操作和选择真正不同的方向。为选出的一个串起动作、反馈和再次行动的理由，定体验原则、视觉线索和明确舍弃项。按人力和平台缩小首版，把最大未知交给原型。 [full-concept](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/brainstorm/references/full-concept.md)

## prototype

从一个可证伪的问题开始。常规原型、浏览器小样和短实验是三条可选路径。已有项目功能直接沿用原入口，不另留展示玩法。[玩法实验](task-templates.md#探索或玩法实验)

- 把“好不好玩”改成一句可以观察的问题，写什么现象会推翻假设。若上次决定改方向，先读当时留下的新假设。已有生产任务的单个技术疑问可直接走短实验。 [1-question](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/prototype/references/1-question.md)
- 在简报中找到承诺给玩家的体验和要验证的循环，核引擎、输入设备和已有素材，只带入影响本次问题的约束。 [2-load-context](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/prototype/references/2-load-context.md)
- 验证行动顺序、资源取舍可以先用纸面与逐回合记录。验证输入时序、触感或帧表现应在目标引擎。只需快速试交互时可选浏览器，结论标平台。 [3-choose-path](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/prototype/references/3-choose-path.md)
- 写下最高风险假设、一个动作、判据、时间上限和明确舍弃的功能。若一次成败无法判断哪个机制起作用，先拆成两个问题。 [4-plan](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/prototype/references/4-plan.md)
- 引擎版从入口跑首个操作，逐轮记录错误、修改和可重试输入。纸面版写初始局面、合法行动、结算和结束条件，按规则走几轮并留行动记录。项目代码按项目规范落地。 [5-implement](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/prototype/references/5-implement.md)
- 先让试玩者自己操作，再问做了什么、哪里犹豫、哪种反馈改变了选择、还想重复什么。保留原话和可观察事件，无法获得玩家时只登记工程运行的结果。 [6-debrief](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/prototype/references/6-debrief.md)
- 把假设、版本、操作、观察、限制与继续／调整／停止的建议放在同一记录。没有得到足以判断的现象时，写明哪项输入或观察还缺。 [7-report](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/prototype/references/7-report.md)
- 需要创意复核时，拿简报中一条体验原则与试玩记录逐句比对。记录证据支持、相悖或未触及哪点及复核人。单人自审与独立判断分别署名。 [8-cd-review](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/prototype/references/8-cd-review.md)
- 继续就把已验证的规则交设计和需求。改方向就留下新的可证伪问题，供下一次直接接手。停止就记录触发判据和作品版本，避免重复投入。 [9-summary](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/prototype/references/9-summary.md)
- 浏览器小样已有作品时，先识别可玩入口和来源、资源缺失以及是否仅为引擎导出。保留原件作可回查基线，运行观察后再从它提炼简报。缺浏览器就保留未验证原因。 [one-shot-0-door](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/prototype/references/one-shot-0-door.md)
- 新浏览器小样先写一张卡，定控制方式、玩家目标、一轮何时结束、关键视觉线索和不能改掉的设计。品类参考只用来补关键问题，把玩家明确给出的答案保留下来。 [one-shot-1-card](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/prototype/references/one-shot-1-card.md)
- 将小样的规则、可调数值、来源与手工笔记分别维护。固定随机种子和输入以便重放，参数改动可独立比对。待替换素材和分享时应排除的调试文件列清楚。 [one-shot-files](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/prototype/references/one-shot-files.md)
- 按卡做首屏、主要动作、可见反馈和结束或重开。从一次真实浏览器运行留首屏与关键状态。记录实现范围、采用素材和已知限制，画面或运行失败就记实际错误。 [one-shot-2-build](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/prototype/references/one-shot-2-build.md)
- 从全新开局按卡上操作重放，与无输入对照确认游戏会响应。核首屏文字越界、重叠、低对比，检查白屏、卡死、无退出、重开失败及未测项。修一个明确问题再用相同输入重试，保留前后结果。 [one-shot-2c-self-check](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/prototype/references/one-shot-2c-self-check.md)
- 给可打开入口、实际截图、操作、已验状态和限制。让试玩者操作后决定保留、改向或停。需要留版本标记时按项目约定记录同一份作品。 [one-shot-3-handover](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/prototype/references/one-shot-3-handover.md)
- 先确认正在改的版本、试玩者手调过的文件和本轮只改哪件事。保留其他手工修改，重玩同一段并核受影响画面。不接受时只撤本轮改动。分享沿项目既有交付方式。 [one-shot-4-change](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/prototype/references/one-shot-4-change.md)
- 浏览器小样成长为 Web 工程时，先保存输入、种子和结束状态作基线，再迁 TypeScript、拆纯规则和显示输入，把规则纳入测试。相同种子和输入比对迁移前后，不能重放时保留不确定项。 [one-shot-5-grow](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/prototype/references/one-shot-5-grow.md)
- 生产中的短实验只回答一个技术或机制问题，最多列两三项工作，按原方法以四小时为上限，超出就拆小。交付能否做到、一条证据和下一步。实验自身不推动项目换阶段。 [spike-mode](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/prototype/references/spike-mode.md)

## design-system

从一项玩法写到程序和 QA 能独立推导结果的规格。较小需求只取涉及的小节，续写从首个未决点开始。

- 按项目系统索引锁定唯一系统，核对简报和已有规格。无指定系统就选尚未设计且前置齐全的一项。已有稿只补缺项，保留已定内容。 [1-parse-arguments](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/design-system/references/1-parse-arguments.md)
- 先读相关体验目标、依赖系统、共享实体、已有决定，再核当前引擎和 Nova 能力是否支持所需表现。把可行、受限和需试验的部分交还给设计者。 [2-gather-context](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/design-system/references/2-gather-context.md)
- 在项目原设计单建立相应栏目，先留摘要位置，再写玩家想做什么、核心规则、状态、跨系统交互、公式、边界、可调参数、依赖和验收。空栏目保留为待定。 [3-file-skeleton](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/design-system/references/3-file-skeleton.md)
- 逐节推进。每节先从已知约束提出具体选项，拿一次实际玩家操作推导结果，确认重要取舍后再填本节。未确认的数值、事件顺序、错误恢复和视觉反馈单列。 [4-section-design](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/design-system/references/4-section-design.md)
- 玩家感受难以描述时，拿简报中一条体验原则，写两三个具体玩家时刻来比较。选定后检查规则是否真的能产生那个时刻，记下相悖之处。 [lens-creative-director](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/design-system/references/lens-creative-director.md)
- 只请与该条规则有关的职责复查。例如程序核状态与实现预算，美术核轮廓与材质，音频核触发和重复播放，交互核页面状态与反馈。每个意见落到会改变的那条规则。 [lens-specialists](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/design-system/references/lens-specialists.md)
- 列公式中变量及单位，用最低、常用、最高、越界值算结果。再试两条规则同时触发。找可无限获益的循环和永远占优的选项，为可调参数注明范围、默认值和增减影响。 [lens-systems-designer](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/design-system/references/lens-systems-designer.md)
- 每条核心规则、公式和高风险边界各配一个独立用例，写给定条件、玩家操作、数值或可见状态。“是否有趣”留给试玩问题。仅看规格能否复现，用来发现隐含设置。 [lens-qa-lead](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/design-system/references/lens-qa-lead.md)
- 用一个正常输入和一个边界输入通算，回查体验原则、共享实体和上下游。更新原系统索引与摘要，明确哪些结论已采纳、哪些仍需专人审查或实测。 [5-post-design](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/design-system/references/5-post-design.md)

## review-all-gdds

多项设计放在一起后，核对规则、资源和玩家目标是否仍相容。交付可复现的冲突和覆盖范围。

- 列出本次全部系统和资料版本，先读摘要、依赖和上次遗留项，再读互有关联或变化的章节。缺摘要回到正文。输入变化或上次只做抽查时说明本次分母。 [1-load](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/review-all-gdds/references/1-load.md)
- 双向核依赖是否同时登记，比较共享参数、公式单位、奖励归属、触发顺序和验收条件。每个矛盾给出两处确切规则及相同输入下算出的两个结果。 [2-consistency](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/review-all-gdds/references/2-consistency.md)
- 推演目标玩家一段游戏，检查成长目标争抢时间、同屏提示超负荷、同价最优项、资源空转获益和难度跳变。说明哪个体验原则受到影响。 [3-design-holism](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/review-all-gdds/references/3-design-holism.md)
- 选同时涉及多个系统的时刻，例如结算奖励刚好触发升级。依事件先后写发起方、读写状态、另一系统收到什么、玩家看到什么。无法决定顺序就是一个待决项。 [4-scenarios](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/review-all-gdds/references/4-scenarios.md)
- 汇总已对比的系统组合、缺失资料、阻断、改进和情境复现。未能比较任何一组记未评。实际矛盾注明它是否足以阻断下一阶段。 [5-report](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/review-all-gdds/references/5-report.md)
- 将结果写入已有评审记录时带日期和输入版本，给相关设计标注同一问题编号及需修的小节。保留原规则与审核意见，后续可按编号复核。 [6-write](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/review-all-gdds/references/6-write.md)
- 把可立即修订的文本与需设计者裁决的取舍分别交负责人。待双方规格更新，再用原先冲突的输入重算。仍有高影响矛盾就保留未关闭。 [7-handoff](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/review-all-gdds/references/7-handoff.md)

## art-bible

用同一代表场景并排审美术方向、可用性与技术预算。三种意见分别保留依据。

- 给角色、环境、色彩、光照、UI 和动效写可照着画的约束、正反例以及理由。拿一张实际画面对照形状语言和视觉优先级，说明采用、需改或待补哪一条。 [lens-art-director](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/art-bible/references/lens-art-director.md)
- 在最小目标屏幕和实际游戏状态下检查重要信息先后、文字可读、色觉辨识和可操作目标。例如战斗中读不清血量时指出当时的背景、遮挡和影响，请美术调整后复查。 [lens-ux-designer](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/art-bible/references/lens-ux-designer.md)
- 按平台读现有纹理内存、面数、材质、粒子与过度绘制预算。把风格偏好与实际预算逐项对照，给能落地的替代及代价。没有测量或预算就登记缺项。 [lens-technical-artist](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/art-bible/references/lens-technical-artist.md)

## ux-design

先选屏幕流程、常驻 HUD 或可复用模式。交接时要能从玩家动作追到页面状态和验收。

- 列玩家从哪里来、当前目标、上一个页面、支持的输入与可访问性要求。对照已有页面、玩法规格、模式库和美术规则。遇到已有草稿只补缺口。 [2-gather-context](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/ux-design/references/2-gather-context.md)
- 页面规格开导航、布局、状态、交互、数据和验收栏目。HUD 开信息优先级、区域和显示情境。模式库开触发、行为、变体、禁用情形。选与本次产物相符的一种。 [3-file-skeleton](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/ux-design/references/3-file-skeleton.md)
- 按区块从已有约束画草图和状态变化，比较会改变玩家操作的选项，记录已决定的动作和恢复方式。逐节留未决项，避免默认值被误当产品决定。 [4-authoring](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/ux-design/references/4-authoring.md)
- 沿进入、主要操作、成功或失败、退出走一遍。逐控件填数据来源、刷新、触发事件和输入方式，覆盖加载、空、错误、焦点、返回、长文本及辅助显示。 [sections-ux-spec](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/ux-design/references/sections-ux-spec.md)
- 把信息分成持续可见、情境才需要和可隐藏三类，分配屏幕区域。核同屏提示抢位、关键内容被遮、触控安全区、缩放与非颜色提示，给一个真实状态的布局示意。 [sections-hud](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/ux-design/references/sections-hud.md)
- 从已有屏幕抽取重复交互，例如确认、撤销或返回。每项写触发、默认焦点、操作、取消、错误恢复以及不宜使用的场景。列出哪些页面还缺共同模式。 [sections-patterns](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/ux-design/references/sections-patterns.md)
- 把规格与玩法要求、已有模式、相邻页面、视觉及无障碍要求双向比对。交给 UI 实现者页面入口、状态表和验收动作。数据或事件没人负责就明确登记。 [5-crossref-handoff](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/ux-design/references/5-crossref-handoff.md)

## create-architecture

从当前玩法和引擎事实形成架构说明，能指出谁拥有状态、谁可调用以及如何验证。

- 冻结本轮系统与版本，摘出需支持的数据、平台、时序和性能要求。把现有架构决定与本版引擎资料对照，新版变化或缺证的领域优先核实。 [0-load-context](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/create-architecture/references/0-load-context.md)
- 将范围内系统分到基础设施、核心规则、玩法功能或表现，画允许的依赖方向。遇到上下层互调先注明原因，再决定改变接口还是改归属。 [1-layers](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/create-architecture/references/1-layers.md)
- 按模块列唯一可写状态、对外可读内容、公开调用、依赖及引擎 API。多人同时要写同一状态时先定负责方，消费方改经已约定入口取用。 [2-module-ownership](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/create-architecture/references/2-module-ownership.md)
- 分别追一帧输入到反馈、一次跨系统事件、一次保存与恢复、一次启动初始化。标每步调用者、被调用者、读写数据及先后，检查依赖是否早于就绪。 [3-data-flow](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/create-architecture/references/3-data-flow.md)
- 对每个实际边界写调用者前置、参数、返回、失败后状态及实现方保证。Nova 业务从已公开的组件能力核对签名，列出确需框架补充的缺口。 [4-api-boundaries](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/create-architecture/references/4-api-boundaries.md)
- 把每项技术要求连到对应架构决定，核附带版本、依赖、采纳状态和当前适用范围。记录已有、部分覆盖、相互冲突或没有决定的数量及编号。 [5-adr-audit](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/create-architecture/references/5-adr-audit.md)
- 按对工作的实际阻塞排列缺失决定。基础或核心依赖先解决，具体玩法决定排在该系统开工前，能在实现期决定的保留负责人和触发条件。 [6-missing-adrs](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/create-architecture/references/6-missing-adrs.md)
- 在同一份架构说明汇集层次、状态所有权、数据流、接口、已有决定和未决项。请技术负责人核方向、实施负责人核可执行性，记录实际意见和待验证假设。 [7-write](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/create-architecture/references/7-write.md)
- 把最先要定的事项按依赖顺序交接，每项附要求编号、负责人和验证办法。阶段准备度凭已核实的材料填写，后续问题列明在何时重查。 [8-handoff](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/create-architecture/references/8-handoff.md)

## architecture-decision

为一项会约束后续开发的选择保留可核对的理由。新提案、补旧记录和正式采纳分别处理。

- 从项目声明和实际工具核引擎版本，定位决定涉及的领域，例如输入、渲染或存档。标出当前 API、可用版本和需要实测之处。 [1-engine-context](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/architecture-decision/references/1-engine-context.md)
- 先查现有的状态所有者、接口、禁止做法及关联决定，再找本次涉及的需求。与已接受决定冲突时写明二者，交原负责人判断是沿用还是提出取代。 [3-gather-context](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/architecture-decision/references/3-gather-context.md)
- 提出两三个目前真的可行的选项，逐项对照性能、兼容、迁移、工期和不确定性。让决策人只裁决会改变选择的取舍，同时记录什么结果会推翻它。 [4-decide](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/architecture-decision/references/4-decide.md)
- 生成带稳定编号的新提案，列背景、选择、替代、后果、引擎兼容、前置决定、迁移和可验证判据。按工程边界复核受影响需求。只有正式采纳的约束才作为实施依据。 [5-generate](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/architecture-decision/references/5-generate.md)
- 补旧记录时先通读原文，保留原状态、结论和责任人，识别缺少的依赖、兼容或验证信息。已知内容从现有证据补回，推测留待原负责人确认。 [0-retrofit](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/architecture-decision/references/0-retrofit.md)
- 正式采纳前核有效提案和已采纳的前置决定，列出确实因该决定而阻塞的需求，供决策人确认。已采纳则回报原状态，已废弃或被取代则另提新决定。接受后记录时间和受影响的需求，保留原始决定日期。 [0-accept](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/architecture-decision/references/0-accept.md)

## architecture-review

核对需求能否从架构决定追到实施和验证。每个结论都附覆盖范围及可定位的证据。

- 先列全部输入和版本，再抽有关章节。旧报告只有在本轮范围、全部相关输入和检查方式一致时才复用。缺摘要仍查正文，缺一类输入就登记哪部分无法评。 [1-load](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/architecture-review/references/1-load.md)
- 逐份设计摘需架构承诺的约束，例如状态持久化、时序、吞吐、输入设备。用已有编号，文字相近时先确定是否同一要求，已废弃的保留历史。 [2-extract-requirements](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/architecture-review/references/2-extract-requirements.md)
- 逐条串起要求、决定、需求单和测试路径，核真实存在。分别标明无决定、无需求、没有证据、文件缺失和未运行。复跑结论另附运行记录。 [3-traceability](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/architecture-review/references/3-traceability.md)
- 比对各决定对同一状态、接口与时序的约束，按依赖边排出顺序。分别指出成环、被环阻塞和依赖未填写的节点，标明需要修改哪条关系。 [4-conflicts](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/architecture-review/references/4-conflicts.md)
- 对照实际版本核 API、弃用点和平台限制。由技术约束倒推到受影响的设计条款。如无引擎资料，标出哪些兼容项待验。 [5-engine](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/architecture-review/references/5-engine.md)
- 按引擎加一轮复核。Unity 核生命周期、对象与序列化及渲染管线。Godot 核节点关系和信号。Unreal 核对象所有权、反射与复制。Web 核浏览器 API 和平台运行条件。只记录能定位的疑点。 [lens-engine](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/architecture-review/references/lens-engine.md)
- 用架构总说明对照设计中的系统、数据流和接口。找不到总说明就把这项记未评。现有说明落后于已采纳决定时列具体段落。 [6-document-coverage](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/architecture-review/references/6-document-coverage.md)
- 按相同分母报覆盖数、冲突、遗漏、引擎风险、需回改的设计与阻断。发现失败优先给修复目标。仍有未评部分就写原因和影响范围。 [7-report](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/architecture-review/references/7-report.md)
- 保存时按项目原记录稳定编号更新矩阵、未覆盖项和已废弃要求。可追到本版输入及检查范围。关键材料写完并核实后再留下本次检查回执。 [8-write](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/architecture-review/references/8-write.md)
- 优先交会挡住最多工作的基础决定，同时列当前测试入口、阶段前置与缺件。接手人可用同一要求、同一版本和相同输入重查。 [9-handoff](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/architecture-review/references/9-handoff.md)

## reverse-document

只有成品、原型或运行记录时，从可观察行为反推出一页可核实的说明。

- 先辨可运行文件、可读规则代码、已有图片及资源来源，试运行并把观察与代码分别标注。遇到压缩代码或不能打开的作品只描述能看到的行为。列出游戏目标、操作、反馈、输赢及未知意图，请原作者纠正。 [from-a-game](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/reverse-document/references/from-a-game.md)

## code-review

审改动前固定目标、版本和实际涉及的文件类型，以可触发的用户后果决定优先级。

- 代码查生命周期、内存或资源释放、线程与帧循环。着色器查目标管线、指令与资源预算。界面查焦点、缩放和刷新。场景查引用与初始化。每个问题给文件位置、触发条件及复查办法。 [lens-engine](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/code-review/references/lens-engine.md)

## create-epics

把里程碑拆成多个能交付的阶段目标，先核团队容量和关键依赖。

- 制作负责人按当前阶段、已采纳决定、团队人力及期限审所有大项。范围过大就沿可展示结果拆开，过碎且共享同一验收则合并，再评容量。缺估算或依赖时记录未评和所需输入。 [pr-epic-gate](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/create-epics/references/pr-epic-gate.md)

## create-stories

为每项可独立交付的需求写实现者和 QA 能共用的验收条件。

- 先查同一大项的现用 QA 计划，再逐条核需求编号及预期。逻辑／集成写给定、操作、可测结果和边界。视觉／UI 写到达状态、查看什么、怎样算通过。条件不清退回修改，仅对已可验的项留下正式用例。 [qa-lead-gate](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/create-stories/references/qa-lead-gate.md)

## story-readiness

开工前复核单个需求和它现在实际具备的前置条件。

- 将需求类型、原验收条件、需求编号及依赖状态交复核人。标明充足、缺细节、不足以实施或输入不足。缺少条件写具体补什么才能开工。负责人选择承担风险时仍保留原结论。 [qa-lead-gate](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/story-readiness/references/qa-lead-gate.md)

## dev-story

实现前核需求引用的决定版本，完成后回到实际运行的引擎验证。

- 决定或架构约束摘要变版时，对照原需求和新旧决定的适用范围、依赖、引擎版本。确认受影响的条件后只刷新对应引用，尚待决定的范围保留影响与负责人。 [version-mismatch](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/dev-story/references/version-mismatch.md)
- Unity 从本项目取编译结果，再从业务入口观察该需求的画面或行为。Unreal 用当前目标的编译与运行入口。给执行方式、版本、错误或观察证据。只有编译结果时仍列运行待验。 [engine-checks](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/dev-story/references/engine-checks.md)

## story-done

依据原验收条件核同版实现。完成验收后才挑下一项，未解决的问题保留归属。

- 按需求类型核应有的测试或人工观察覆盖哪些原条件，再让代码审查人看本轮差异与风险。关键逻辑未测、审查拒绝或缺输入分别保留。选择自审时只记实际自审结果。 [review-gates](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/story-done/references/review-gates.md)
- 负责人接受延期修的建议后，每个偏差单独登记原需求、文件、原因、影响、成本、日期和未关闭状态。能阻断本次验收的失败先回需求处理。 [tech-debt-row](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/story-done/references/tech-debt-row.md)
- 从当前迭代挑依赖已满足的必做或应做需求，列可开工和仍被阻塞的原因。必做项都完成或受阻时，转到迭代收尾并核未交的目标。 [sprint-next](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/story-done/references/sprint-next.md)

## gate-check

先明确“从哪个阶段进入哪个阶段”，只取对应阶段的一项，再结合通用步骤判断。项目组自行确定适用的验收规模。[制作阶段的验收](studio-workflows.md#制作阶段的验收)

- 先确认项目和单个系统已约定的检查力度，区分必需、建议、豁免与阶段不适用。核被覆盖的系统是否真实存在。必需项裁到零记未评。原作精简模式允许跳过“系统设计进入技术准备”，应注明该阶段不适用。保留约定的冒烟和性能预算检查。 [2b-workflow-tier](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/gate-check/references/2b-workflow-tier.md)
- 概念进入系统设计。用简报复述目标玩家、核心循环和体验原则，核一条可执行视觉方向及支撑它的具体规则。概念原型可帮助降低风险，缺少时记录假设尚待实测。 [gate-systems-design](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/gate-check/references/gate-systems-design.md)
- 系统设计进入技术准备。列最小版本必须具备的系统，核各自的规格、依赖和验收，再看跨系统审查有无悬而未决的规则冲突。没有覆盖多系统的报告时该项待验。 [gate-technical-setup](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/gate-check/references/gate-technical-setup.md)
- 技术准备进入预制作。核引擎、输入和性能约束，美术基础、无障碍目标、基础架构决定、需求到决定的对应关系和最小测试。查架构审查覆盖的模式与范围，计划采用的 CI 另看真实入口。 [gate-pre-production](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/gate-check/references/gate-pre-production.md)
- 预制作进入生产。查核心决定已采纳、最小版本的设计可实施、首轮任务有容量及依赖、关键 UI 已定。纵切片、试玩及清单按项目约定列为建议或必需。缺证写风险和负责人。 [gate-production](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/gate-check/references/gate-production.md)
- 生产进入打磨。跑通核心玩法首尾，对照核心机制、当前迭代用例、同版完整冒烟、关键缺陷及性能。需要试玩时核新手、中期与难度各有实际观察，按约定保留待验部分。 [gate-polish](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/gate-check/references/gate-polish.md)
- 打磨进入发布。对候选构建核所有必做需求、内容及目标语言、平台性能、缺陷、QA 结论，复跑完整冒烟。列渠道资料、发布清单和版本说明。真实商店操作或签收使用正式发行流程。 [gate-release](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/gate-check/references/gate-release.md)
- 逐项先看产物可读且有实质内容，再核其更新时间、版本、范围、质量结论及交叉引用。一次快速测试、旧版截图或文件占位都要标明能支持的范围。 [3-run-gate-check](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/gate-check/references/3-run-gate-check.md)
- 自动步骤不能判断的体验或团队决定交负责岗位，给它原始观察、候选构建和明确问题。记录谁实际复核、采纳或不同意什么，未获得独立复核的项目保持待验。 [4-assessment](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/gate-check/references/4-assessment.md)
- 用必需项的分母列通过、已证实失败和未评，建议另列。关键失败维持原阶段。关键缺证列待验。仅余可接受的建议时由负责人记录接受的风险和复查日。用最强反例重查影响结论的项。 [5-verdict](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/gate-check/references/5-verdict.md)
- 在项目负责人作出推进决定后，更新项目认可的阶段记录和必要的同步处，再从消费者原入口读回。如果登记不一致，恢复或修正对应记录后核对。 [6-update-stage](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/gate-check/references/6-update-stage.md)
- 阻断项交能修的人，给缺少的材料、重试办法与预期信号。通过后只列新阶段第一项可开展的工作。记录下次复查谁负责和应使用哪个版本。 [7-next-steps](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/gate-check/references/7-next-steps.md)

## test-setup

为项目已有测试体系补出可由另一人复跑的最小路径。所需证据随引擎与交付目标选择。[Unity 测试前置与证据](../../../../Docs/Onboarding/VALIDATION.md#unity-测试前置与证据)

- 核实际引擎、当前测试根目录、已有用例、程序集或运行器、CI 配置与最近结果。已存在的配置先试原入口。引擎或测试依赖未知时先定位它。 [1-detect](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/test-setup/references/1-detect.md)
- 列需要新增与可以复用的项目。分清纯逻辑、集成与人工冒烟各自验什么、使用哪种环境，列出本次写入点和回滚范围。 [2-plan](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/test-setup/references/2-plan.md)
- 在本项目已支持的测试位置放一条来自真实规则的用例。Unity 区分 EditMode 和 PlayMode。Unreal 用 Automation，Godot 或 Web 用各自运行器。把运行方法与证据路径留给下一位。 [3-directories](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/test-setup/references/3-directories.md)
- 项目需要 CI 时复用当前流水线，选择有相应编辑器、平台或浏览器环境的执行器，核依赖安装、失败退出和报告留存。没有本次任务回执就只记录配置状态。 [4-ci](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/test-setup/references/4-ci.md)
- 从可操作入口写短清单，覆盖启动、核心动作、保存或恢复，以及本项目关心的性能信号。每项填初始状态、操作、预期与结果，迭代时替换本轮有变化的动作。 [5-smoke-seed](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/test-setup/references/5-smoke-seed.md)
- 交付已复用和新增的位置、运行命令或编辑器入口、示例用例结果及现存缺件。用受控失败和恢复后的通过确认入口会报真实结果，清理临时测试输入。 [6-summary](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/test-setup/references/6-summary.md)

## smoke-check

在同一候选版本运行风险最高的一小组用例。快速检查和完整检查分别注明范围。

- 核实际平台、引擎版本、测试命令指向的入口、运行器、当前构建和对应 QA 计划。声明与实际文件不符时先识别缺件，将可独立运行的部分继续验证。 [1-detect-setup](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/smoke-check/references/1-detect-setup.md)
- 调用当前引擎已有测试路径。在 Unity 区分编辑器测试、进入运行状态和目标构建。采集执行状态、退出码、通过／失败数及报告。没有运行器、超时和真实断言失败分别记录。 [2-run-tests](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/smoke-check/references/2-run-tests.md)
- 从当前 QA 计划或迭代需求逐项连接预期证据。逻辑和集成查可运行用例，UI 和体验查对应人工记录。快速检查省略覆盖扫描时在结论标出这项空缺。 [3-coverage](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/smoke-check/references/3-coverage.md)
- 先沿实际入口操作启动、进玩法、关键动作、退出。再核本轮改动和易回归点。需要完整检查时加存档、性能及目标平台特有操作，例如移动端切后台再恢复。 [4-manual-checks](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/smoke-check/references/4-manual-checks.md)
- 报告分别列自动结果、业务覆盖、手工路径和平台。观察到关键失败即失败。关键路径没运行记未评。已满足必需项但有警告则附警告和影响。标明快速检查具体省了哪几项。 [5-report](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/smoke-check/references/5-report.md)
- 把结论连到同一候选构建与证据，按项目既定质量要求决定是否可交下一环。把阻断的最早失败、未测原因、责任人和重跑入口交下一位。正式放行前检查所需完整范围。 [6-write-gate](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/skills/smoke-check/references/6-write-gate.md)
