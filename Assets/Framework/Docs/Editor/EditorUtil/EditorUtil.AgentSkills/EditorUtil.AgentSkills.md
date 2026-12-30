# Nova Skills 与 AI 工具链安装

`EditorUtil.AgentSkills` 在安装或升级 Framework 后，自动补齐 Unity 官方 Agent 插件、Unity CLI、Coplay Unity MCP、Nova MCP 和 Nova Skills，并绑定当前项目。项目组无需执行补装命令。

## 自动触发与完成条件

- NovaSpark 首装、配置矫正或重复导入时，先核对 UPM 实际包图和编译结果，再调用 `Nova/Check and Setup AI Toolchain`。本地安装、绑定及复核通过后，NovaSpark 才清除接力标记并自删除。
- 新版引导显示 `waiting-packages` 时，保留 `Assets/Editor/NovaSpark.cs` 和项目职责文件。若等待持续，Console 的 `[NovaSpark]` 会指出具体依赖。到 Unity Package Manager 核对该包和 `Packages/manifest.json` 中的版本、仓库及解析错误。待 Unity 完成解析与编译，引导会自动复查。若清单刚被其他人改动，先核对团队选择，避免覆盖。
- 引导直接安装外网仓库的 `com.solotopia.nova.framework`、`com.solotopia.nova.framework.mcp` 和 `com.solotopia.nova.framework.memory.protection`。三个包都要满足项目声明和脚本下限，UPM 查询与编辑器注册的版本、来源和目录要一致。打开 PlugPals 期间这些条件也可能变化，因此菜单返回后还要复核。若提示等待 Framework 声明的依赖解析器，先处理该依赖的解析问题，不额外安装第二套。关闭所有职责仍需满足基础依赖，无需补装 Game Studios。
- 使用新版 `NovaSpark.cs` 时，已选职责、已全部关闭或有未完成同步的项目要保留支持职责选择的 Framework。自动矫正和接力前会核对已加载的程序集、注册包、直接版本和仓库。仅版本号相同不足以继续。使用本地 `file:` 引用 Framework 时跳过引导，旧接力标记保留。
- 看到 `waiting-framework` 或“引导已暂停”时，保留项目选择、登记和同步现场。先恢复支持职责选择的原 Framework 与仓库配置，等待编译完成后重新导入 `NovaSpark.cs`。若确认时清单已变化，先核对他人的改动再重试。不能删除登记来解除暂停，旧工具可能恢复已关闭的入口。
- 采用职责选择后，复用已通过的检查、异步检查结束和首装交接前均重新核对当前选择、入口登记与包绑定。来源变化或同步中断时保留现场，先在 PlugPals 核实、恢复并应用，再从 `Nova/Check and Setup AI Toolchain` 重检。已确认关闭全部入口的工程不用重新安装可选制作包。必需依赖和个人授权仍需单独核验。
- 如果工具链曾显示通过，但引导仍在等待且 Console 的 `[Nova AI 工具链]` 提示包不匹配，请保留引导文件。Framework 会在确认成功、复用结果和引导交接时重新核对必需依赖。到 Package Manager 检查 `com.solotopia.nova.framework.mcp` 和 `com.coplaydev.unity-mcp` 是否各自只有一个有效注册，版本要分别匹配 Framework 和 Nova MCP 所声明的依赖。待包解析、编译稳定后，若自动重试已暂停，使用 `Nova/Check and Setup AI Toolchain` 重新检查。确认这两项通过且引导正常结束。重检不要求重新启用已关闭的职责。
- 使用当前 `NovaSpark.cs` 时，打开 PlugPals 前和菜单返回后都要通过交接检查。`waiting-toolchain` 表示正在等待可确认的安装与职责状态。旧 Framework 未提供交接接口时，仅未采用职责选择且没有未完成事务的项目可按旧规则继续。已有旧登记还须由旧版校验通过。出现 `blocked` 时先按工具链报告处理，再手动重检。
- `waiting-cleanup` 表示脚本或 `.meta` 发生变化、路径异常，或 Unity 未确认清理。保留本地修改，核对版本控制、文件权限和两份文件的实际状态。脚本仍在时处理后重新打开工程复核。若脚本已被删除但有残留，先从可信备份恢复同版脚本及对应资源信息，再复查。不要直接删接力标记。旧脚本不会因单独更新 Framework 自动获得这些检查。
- Package Manager 或 PlugPals 手动升级 Framework：包注册事件和编译重载后自动同步 Skills，再执行同一安装流程；同版本重新安装也会触发。
- Editor 启动和域重载：编译与包更新稳定后接续未完成任务。相同来源和版本在当前会话已成功时去重；显式重试绕过去重。
- 可恢复失败：保留未完成状态，依次等待 30、120、300 秒重试，之后每 300 秒重试。未连接、超时、编译、重载或等待窗口会说明实际原因，不当作成功。

安装或更新 Framework 后，Nova 会在本机准备 [Nova 自动反馈机制的授权入口](../../../Onboarding/NOVA_ISSUES.md#在-codex-中启用-nova-自动反馈机制)。成员可以在 Codex 中自行启用。启用反馈机制后，项目可以照常开发、构建和运行，请放心使用。
- CLI 返回错误工程、非法 JSON、不支持的结构或截断输出：保留未完成状态并暂停当前工程、当前 Framework 来源及版本的自动重试；域重载不会重复相同错误。处理原因后使用 `Nova/Check and Setup AI Toolchain` 显式重检，或由新的 Framework 身份重新核验，不伪造成功、不提前删除 NovaSpark。

NovaSpark 先安装 Framework、MemoryProtection 和 Nova MCP，Unity 会一并解析当前 Framework 包声明的 EDM。安装或升级 Framework 后，编辑器自动核对并接管原生依赖解析。默认直接依赖以脚本声明的正式版本为下限，保留项目已安装的更高正式版本；完成条件同时核对实际 registry、当前注册来源和当前 Framework 的工具链成功身份。旧版脚本仍按精确版本等待时，Framework 的同一成功链可接续收尾。要求固定 `Assets/Editor/NovaSpark.cs`、该工程的接力标记、命中已核实原厂快照的全文摘要及实际直接依赖全部吻合。等待重要声明处理后沿原入口打开 PlugPals，再删除脚本。接力标记保留到 Unity 域重载、旧脚本类型已卸载，避免残存回调重新进入旧版配置矫正。未知、本地修改或软链文件保留。收尾须按实际加载版本核验。

安装进程在线程池限时运行，单次安装最多 120 秒，Unity 自有市场的插件状态查询最多 8 秒，OpenAI 目录的定向查询最多 45 秒，下载最多 30 秒；版本探测最多 8 秒。编译、导入或 Play 切换期间不启动新一轮；域重载和退出会通知后台终止本轮安装进程并保留接力状态。安装和只读查询都通过 [ProcessRunner](../EditorUtil.ProcessRunner/EditorUtil.ProcessRunner.md) 限时收集输出，由执行命令的线程关闭管道。跨工程主机安装使用互斥锁，避免重复写入。batchmode 不自动启动主机安装，CI 可显式调用相应 API。

## 自动处理范围

| 工具 | 自动处理与实际验证 |
|---|---|
| Unity 官方 Agent 插件 | 通过 Codex 插件管理器安装、启用 Unity Technologies 的 Unity 插件；优先 OpenAI 插件目录，必要时使用 Unity 官方 `Unity-Technologies/unity-agent-plugin` 市场。缺失 Codex CLI 时自动从 OpenAI 官方入口安装。安装准备和最终核验都先只查 Unity 自有市场。已确认官方插件安装且启用即可通过；否则再定向查询 OpenAI 目录。每次安装后只复查该来源。两个来源均未确认时，报告分别列出原因。 |
| Unity CLI | 复用能正常返回版本的现有 CLI；缺失时从 Unity 官方安装入口补齐，重新执行 `--version`。不自动安装或升级 Unity Editor。 |
| CLI 的 Editor 连接 | 通过 `unity pipeline install --project-path` 补齐 `com.unity.pipeline`，待 Unity 实际注册，再限定当前项目路径执行只读 `editor status --result-only`。仅当实际返回的 `projectPath` 与当前工程一致、`status=ready` 且未编译或重载时通过。 |
| Coplay Unity MCP、Nova MCP | 由 Framework 的精确 UPM 依赖闭包安装；核对实际注册身份与版本。默认 Provider 自动准备本地运行环境、启动或复用服务、连接本 Editor，并为 Codex 写入当前项目的匹配绑定。保留已有服务和有效配置，不覆盖其他项目或客户端。 |
| Nova Skills | 默认按 Framework Catalog 同步并只读核对。声明协作选择的项目只复核已选入口。明确关闭且登记一致时，此项检查完成，必需的工具和连接仍各自验证。 |

共同入口校验同时支持旧版文字引用和准确指向 [Docs/START_HERE.md](../../../START_HERE.md) 的同包相对链接，仍要求它出现在 Skill 首个正文段落；错误链接或后置引用不能通过。Router 的发现描述覆盖未点名 Nova 的一般 Unity 请求，项目识别与工具优先规则统一见 [NA-002：先核对当前能力，再选择接口或提出补充](../../../Onboarding/DEVELOPMENT_CONSTRAINTS.md#na-002先核对当前能力再选择接口或提出补充)。

Unity 官方 `com.unity.pipeline` 用于 CLI，不能替代 Nova 当前使用的 `com.coplaydev.unity-mcp`。两条连接各自验证。正常安装会修改主机工具、插件状态、项目 MCP 配置及 Pipeline 包依赖；不会调用模型推理，不修改业务资源或凭据，不执行 Git 操作。

## 制作职责选择与恢复（隔离预览）

未启用该方案的项目保留下文的全量同步。隔离预览中，只用基础和工程能力时从 [PlugPals 包详情](../../Windows/PlugPalsWindow.md) 的 Framework 本体检查。需要制作分工或已保存制作选择时从 Game Studios 详情核对。不要在正式项目手写选择文件或删除登记。

- [EditorUtil.AgentSkills.Selection.cs](../../../../Scripts/Editor/EditorUtil/EditorUtil.AgentSkills/EditorUtil.AgentSkills.Selection.cs) 只在明确应用后保存 `ProjectSettings/Nova/Collaboration.json`。选择使用模块 ID，全选固定为本次展示的集合。成员的工具许可和个人信任独立管理。
- Mac 和 Windows 首次保存或更改职责时统一写入无 BOM 的 UTF-8 和 LF 换行。重复应用相同选择会保留旧文件的原始字节。若换机后仍提示变化，先核对实际差异和 Git 行尾设置。需要固定行尾的团队可在项目根 `.gitattributes` 中为该文件单独加一行 `/ProjectSettings/Nova/Collaboration.json text eol=lf`，先在副本核对差异。已有登记仍按原始字节校验，文件发生变化后请在 PlugPals 重新预览，确认无误再应用。
- 预览核对项目原选择、已解析的内容包、Framework、登记与文件。项目自有入口继续由项目维护。同名、手工修改、缺失、链接、来源不明或版本不识别都会中止整批操作。先保护本地内容，确认后用可信备份恢复被误改或误删的原件，再重新预览。不要通过删除登记取得写入权限。
- [工程职责](../../../../Scripts/Editor/EditorUtil/EditorUtil.AgentSkills/EditorUtil.AgentSkills.FrameworkRoles.cs)按 [分组目录](../../../../Agents/collaboration-modules.json) 展示 5 个基础和 30 个工程入口。`frameworkSkills` 固定本次选择的技能 ID。旧版全量项目首次预填已登记的工程项，缺少范围的旧草稿不能移除它们。工作流要求选齐声明的依赖，执行时仍按当前任务选分支。
- [同一职责页的预设](../../Windows/PlugPalsWindow.md#当前筛选语义)由 `TryFillRolePreset` 根据已检查的目录填入草稿。所需入口不可用时保留原勾选。每次切换后都要重新预览。只保存用户确认的明细，不保存随版本变化的预设名称。旧项目不会自动套用预设。
- 启用 `nova-project-preflight-build` 后，可问“请帮我检查当前项目能不能打包，重点回答：本次可以打进包的已启用场景有几个？”也可询问构建条件、目标平台是否一致、阻断项或警告的影响。任务提示只建议做只读检查，不会启动构建、切换平台或恢复已停用的入口。另有测试计划需求时，请另起一句说明。
- 在 Windows 使用本地 Framework 时，版本记录和技能检查采用相同的本地路径解析方式，能识别带盘符的 `file:///D:/…` 地址。若“全量导表”未提示日常批次，先核对当前包版本、Pipify 入口和项目配置。脚本发生变化时，在 Codex 中核对实际待审项，原有个人选择仍由本人管理。
- Windows 本地联调时，请将项目和 Framework 放在同一盘。跨盘时即使能识别包版本，技能说明中指向包内资料的相对链接也无法生成。请调整本地路径后重新检查，保留已有入口和手动改动。
- 如果选中的工作流还缺入口，「预览项目变更」会按工作流列出缺项。展开「基础与工程入口」，按提示中的勾选框名称逐项补选，或取消对应工作流，再次预览。已选的入口不会重复列出。确认应用前，项目选择和入口文件保持原样。
- 若 `doctor` 的 `resolutionChanged` 出现 `dependency:工作流编号->缺少的入口编号`，请到 PlugPals「本地项目职责」的「基础与工程入口」补选箭头右侧的入口，或取消左侧的工作流。应用后重新核对。若依赖已选却出现在 `missing` 或 `modified`，请先核对副本和人工改动。检查和任务提示不会自动恢复文件，重新授权也不能补齐依赖。
- 选择模式的 `.agents/nova-skills.lock.json` 和事务使用版本 2。每个制作目录只写一份稳定的 `SKILL.md`，完整正文由独立内容包提供。工程项继续使用已验证的 Framework 副本及链接重定位。登记同时记录项目选择摘要和修订。关闭后保持空登记，保留再次启用时的选项。
- 启用制作入口时，`studioSourceHash` 将项目目录、包名、仓库、实际位置、版本和已核实的内容摘要绑定到本地登记。此字段不写入团队选择，不存路径原文，也不能证明发布者身份。旧登记缺少该值、换仓或移动目录时，先在原窗口检查 Game Studios，确认来源及变更后重新应用。查阅和自动检查不能代替这一步。
- 清空制作选择并保留工程入口后，制作版本和摘要均为空，工程入口可以单独核验。关闭全部入口时仍可保留停用前的选择。卸载不得省略退出检查。项目选择与登记不匹配、制作仍启用或存在未完成的事务时，先恢复一致状态，再重新计划卸载。
- 卸载 Game Studios 前，即使仍启用工程入口，也要核对项目 `.agents/skills` 下是否有与官方制作技能同名的入口或链接。旧备份可能让 Codex 再次发现它。遇到提示时，先保留原件，按提示的技能名核对归属，在隔离副本确认处理方案。不要仅凭名称删除目录。处理后重新检查卸载条件，再刷新实际工作目录的技能列表。普通项目自有名称不会仅因前缀相同被拦截。
- 从 Framework 本体单独应用时，登记中 `studioVersion`、`studioDigest` 同为 `null`，没有制作入口。缺一个字段、仅一个为空、已保存制作选择或仍有第 2 版制作入口均不能从工程行继续。旧全量项目只保留工程会移除已登记的制作入口，需要先核对预览和确认框。后续加入制作职责时，必须从制作包重新预览。
- 离线运行 `python3 -B "<FrameworkRoot>/Agents/Tools/nova_skills.py" doctor --project-root "<工程根>"`。`missing` 和 `modified` 只列已登记入口，`interrupted` 表示尚有事务或暂存。`selection-lock-or-policy` 表示选择或登记无法验证。启用状态会保留 `needsEditor` 和非零退出码，请到 PlugPals 检查已注册包及归属。关闭后，空登记与团队选择必须一致。检测到候选目录时还要能核对当前 Framework 技能清单。不要以本地目录比对代替当前会话或个人信任检查。
- 版本号未变但技能仍指向旧包时，先看已选工程技能。`sourceChanged` 表示包内技能缺失或与登记内容不一致。`resolutionChanged` 中的 `projection:` 表示按当前安装位置重新生成的入口与登记不一致，`unresolved` 表示无法核实包或目录。`modified` 则是项目副本与登记不一致。多种问题可同时出现，先保留原件及登记，核实原包组合和备份，再到 PlugPals 预览。诊断不会替换文件。
- 先保存团队选择，再登记并执行入口事务。中断时保留原选择、日志和暂存，停止取用。回到相同包组合和选择后，在包详情重新检查，预览恢复范围。只有整批动作、目标、暂存与已验证的内容一致时才继续。若暂存无日志、选择与事务不符或已有人工修改，请保留现场，先核对可信备份。工具链不会自行重试覆盖。
- 写入最终登记或核对备份期间，若检测到团队选择变化，会停止清理，保留事务日志和备份。先核对本批原选择与团队的新意图，确认能安全恢复时再继续。请勿直接删除日志、强行覆盖新选择或用全量同步补装。
- 回退前备份并逐项复核包组合、选择、受管状态和官方入口。有后续编辑就停止。要回到旧版全量模式，先在隔离副本中核对完整的原版登记与受管入口，再恢复配套原件并复核旧版只读计划。单独卸包、关闭或删配置都不能完成回退。

此路径仍在隔离验证。Codex 能列出入口只说明该宿主已发现文件。旧全量命令及旧手册不再作为新选择的后备来源。不要用查阅结果代替执行授权。

### 旧版全量入口首次迁移

在隔离副本中从版本 1 的全量登记转为版本 2 的职责选择时，若旧包与当前版本不同，[迁移检查](../../../../Scripts/Editor/EditorUtil/EditorUtil.AgentSkills/EditorUtil.AgentSkills.Selection.cs)仅接受 Framework `0.7.36`、`0.7.37`、`0.7.38` 的已核准完整记录。包名、版本、目录摘要和 44 组编号、原文与副本摘要均须匹配。目标须位于本工程的标准 UPM 缓存，目录编号集合一致。目标可以是更高的正式版或规范候选版。例如，从 `0.7.38` 到 `0.8.0-rc.1` 可以核对迁移，到 `0.7.38-rc.1` 则属于降级。

`0.7.36` 和 `0.7.37` 按原分发包的完整记录比对。`0.7.38` 还会逐项核对实际文件与原登记，计算整批内容摘要时仅统一链接内的缓存编号。同一批次出现不同的编号、链接改指其他包或内容不符，都会停止。安装 `0.7.38` 本身不会替项目选择职责或批量移除旧制作入口。

迁移前保存可恢复的原包、清单、包锁、本机登记、入口及项目选择的原状。核对预览列出的转换与移除，确认后按当前包重建所选入口。任一受管目录缺失、有手改、多出文件或空目录、含链接时保留现场。中断后保留选择、登记、事务和暂存，按原组合核对并恢复。若需撤回，先在隔离副本成套还原并逐项复查，不要单独降版。旧全量工具可能重新生成团队已经关闭的入口。完成后刷新实际任务目录的技能列表。

### 工程入口换包与恢复

适用于已经保存项目职责的工程。工程技能会把部分 Markdown 链接改写为指向本机包位置的相对路径。换包后，技能原文相同也可能生成不同的项目副本。`doctor` 的 `resolutionChanged` 若先列出 `package-version`，代表版本不同，尚未逐项对照链接。此时不能据空的 `sourceChanged` 认定原文没有变化。

- **准备升级**　先在隔离副本中按 [PlugPals 换包步骤](../../Windows/PlugPalsWindow.md) 演练换包与恢复。备份 `Packages/manifest.json`、`Packages/packages-lock.json`、`ProjectSettings/Nova/Collaboration.json`、本机 `.agents/nova-skills.lock.json` 和对应的 `.agents/skills/` 目录。只保留在本地，勿共享本机登记。确认原版本、来源及对应的安装位置可恢复。

- **仅缓存位置变化**　仍启用的工程入口可以在 PlugPals 预览并显式确认更新链接。只限已经按职责登记的项目、本工程内标准 UPM 缓存和可从 `SKILL.md` 唯一识别旧缓存标识的副本。当前包内原文、按旧位置完整重建的目录以及本机目录必须分别与原登记一致。旧标识只用于内存中的相对链接计算，不访问旧缓存。目录有手改、额外文件、链接或标识不明时停止。更新前旧会话仍不得取用过期入口。
- **不要同时删入口**　缓存位置的核验只允许更新仍选用的工程入口，不授予移除权。先按原选择核对链接。如果团队已关闭或改选，不擅自改回选择，请在原包组合核实本机登记和退出步骤。
- **已经冲突**　看到「无法确认归属」时，先保留现场。若刚换包，请先在隔离副本恢复原包组合和位置，再核对原选择、登记及每个受管目录。原件一致且无后续编辑，才可按原版本预览并安排迁移。若仍不一致，停止使用受影响入口，单独核对变动。不要手改摘要、删登记、手工移动缓存或强行覆盖。
- **准备回退**　目标版本也须支持职责选择。回退目标也支持链接更新且仅缓存位置不同，可先在隔离副本演练原选择往返。内容变动或目标不支持时，需在当前版本完成关闭与复核后再回退。项目选择由团队共享，登记及相对路径须逐台验证。只还原版本号不能证明入口已恢复。个人授权仍需本人确认。

### 已关闭，为什么还能看到技能

旧版全量工具可能不识别团队选择。只带 `ProjectSettings/Nova/Collaboration.json`、缺少 `.agents/nova-skills.lock.json` 时，旧工具可能重新生成全部入口，旧版 `doctor` 仍显示正常。只放回空登记也无法移除已经生成的文件。

1. 暂停使用旧会话入口和旧版全量同步。保留包版本、团队选择、本地登记、入口目录和后续编辑。不要按前缀删文件。
2. 用支持职责选择的版本执行上面的 `doctor`。`selection-lock-or-policy` 表示还不能核实选择或登记。`unexpected` 列出项目根 `.agents/skills` 中与官方清单同名的技能入口或链接。编号相同无法证明文件归属。项目自有技能与已登记的受管副本应分别核对。
3. 在 PlugPals 对应包详情打开「本地项目职责」预览。先核对同名冲突和路径链接，再用可信备份在隔离副本中复核原关闭状态。没有配套备份或存在人工修改时保留现场。仅因登记为空而重装、退版或删除目录都有丢失项目内容的风险。
4. 再检查 AI 工具链和实际任务目录。磁盘有冲突时，任务开始检查可返回 `skillDiscovery.status=unknown`，五项个人授权单独判断。磁盘核对通过后，宿主仍发现额外官方编号会计入 `unexpectedCount`。关闭模式下不使用旧会话中留存的资料。

## Skill 投影链接与内容校验（默认全量模式）

项目 `.agents/skills/` 中的受管 Skill 是普通复制目录。同步时，Editor 与随包 [nova_skills.py](../../../../Agents/Tools/nova_skills.py) 会按当前已解析包的真实位置，重写副本 Markdown 中指向同包 Docs、Tools 和其他包内素材的相对链接；`references/` 等子目录按各文件的最终位置分别计算。Skill 内部和相邻 Skill 的链接、代码示例、链接标题、查询参数和锚点保留，原始包文件不修改，也不额外复制 Docs 或工具。

包内真源继续使用可分发的同包相对链接。副本中的相对链接属于当前绑定快照：registry 安装时可以包含本轮真实解析出的缓存目录名，不能从旧目录名、固定 hash 或其他工程推测位置。包升级、同版本重装、file 依赖位置变化或项目移动后，同步会重新计算投影；仅真源字节相同不足以判定副本无需更新。不同磁盘无法组成相对路径时会明确阻断，不退回本机绝对路径。

受管状态中的 `sourceHash` 记录原文身份，`targetHash` 记录链接转换后的完整副本身份，二者可以不同；格式仍为版本 1。旧版逐字节副本只有在未被本地修改时才自动迁移。同步先核对原始 staging 与真源，再转换链接并核对预期副本摘要及真源是否变化；本地修改、同名未受管目录和链接目录仍按原冲突保护处理。`doctor` 保持只读：原文变化归入 `sourceChanged`，同一原文的投影位置变化归入 `resolutionChanged`，以 `projection:<skill-id>` 标明受影响项。

锁、事务日志和 staging 继续承担中断恢复。已按新规则转换的事务，在当前真源字节相同但链接绑定已变化时会保留现场并阻断恢复；恢复原绑定后再重试，不自动删除事务或覆盖用户数据。真源暂不可解析、来源内容已更新，以及旧版逐字节事务仍沿原冻结快照恢复，随后重新解析并规划当前投影；恢复完成不代表缺失包或当前导航已经就绪。

### 历史缺项与新增

发生升级时先区分首次安装、原有目录完整、现有登记指向缺失目录三种情况。前两种仍按完整目录同步。第三种先核实项目是否有意移除内容，不能根据剩余数量作决定。

从工程根目录运行 `python3 -B "<FrameworkRoot>/Agents/Tools/nova_skills.py" reconcile --project-root . --dry-run` 查看新计划。Windows 用 `py -3`。如已有未完成事务，先按下文核对现场。

- `missing-managed` 表示当前包仍提供的已登记入口不在原位置。保留原登记，不自动恢复。
- `addition-deferred` 表示原计划会新增此项。只要还有上述缺失，暂缓本轮全部新增，不写入该项的目录或所有权记录。冲突总数同时包含缺失和暂缓两类，需按原因分别统计。
- 其他未修改的受管入口仍可更新。当前包已移除的旧入口按原退役规则处理。项目同名目录和本地修改继续保留，不能用同名空目录代替原副本。

确认误删后，使用可信备份还原原来的完整副本，再次预览。缺失解除后，全量模式会恢复正常新增。若是主动精简，保留现状和 `partial`，不要清理登记或反复重装。此保护只对当前同步器新规划的批次生效，回退前也要核实目标版本行为。此前已登记的事务仍按原批次恢复。

### 制作入口缺失或仍显示旧候选

先核对当前工程和已解析的 Framework。从实际任务目录完成[任务开始检查](../../../Onboarding/NOVA_ISSUES.md#在-codex-任务开始时检查审查状态)。五项通过后，按工程模式处理。

**项目职责选择预览**　`skillDiscovery.source=separate-cli` 表示独立查询。`currentSession=unknown` 表示没有验证当前聊天。只在 `status=observed` 且 `mode` 不是 `off` 时检查 `enabled`。核对当前会话里的技能名、启用状态和位置 `.agents/skills/<技能名>/SKILL.md`。一致后按需重读当前入口文件。同名入口在升级或回退后可能有不同内容。切换目录、升级、退出或改变选择后重新检查。

**撤下一项职责后却提示另一项**　先核对本次需求，不按候选数量选择。职责总览只列候选，剩下的唯一入口也可能与当前任务无关。例如，项目撤下功能测试、保留交接后，继续追问回归用例时，应说明项目未启用该职责，停止专项查阅。不要打开交接入口、搜索旧缓存或重用先前答案。若首行显示本机停用、缺失或冲突，按下表分别处理。职责明确且可用时，在任务检查中直接带名称，例如 `--menu onboarding-handoff --with-basics`。

**一次点名多项职责**　例如，同时请求功能测试和交接时，若项目已撤下功能测试，本轮只说明未启用的原因。不要为继续作答再查绑定、搜索同名副本或先读交接材料。单独提出交接请求时，重新核对交接即可。重新启用功能测试后，刷新并确认当前会话所见的入口和实际位置，再从当前版本重新查阅。任务提示不会清除聊天历史，也不能替代编辑器对包来源和职责的核验。

**旧列表恢复**　先暂停受影响的入口。在正在用的 Codex 中刷新工程根和实际任务目录的技能列表，再核对上面的三项。仅新建聊天、等待几秒或另起 CLI 检查都不能保证本次聊天已刷新。若宿主不提供刷新入口，保存工作后重新打开 Codex 并复核。仍不一致时保留停用，按下表核对。无需重启 Unity 或改个人开关。

| 检查结果 | 处理方法 |
|---|---|
| `disabled` | 项目已选择，本机查询显示已停用。文件仍可能存在。保留个人设置。即使点名也不查找或读取该项入口、包内正文、缓存或同名副本，不沿用旧答案，也不用其他职责替代。全菜单仅列出其余已启用项。若任务确属其中一项，在原检查中用 `--menu` 加短名或完整技能名单独核对。 |
| `skillDiscovery.missing` | 项目已选择该职责，但独立检查时至少一个目录的技能列表没有它。先暂停该项，按上面的「旧列表恢复」刷新当前 Codex 并从任务目录复查。仅凭列表缺项无法判断文件丢失，无需重复应用项目选择。若 `nova_skills.py doctor` 也报告 `missing`，再按实际缺少的受管文件排查。 |
| `conflict` | 在工程根和实际任务目录核对 `.agents/skills` 下的 `SKILL.md`。文件夹名不同也要看文件头的 `name`、来源和启用状态。保留原文件，只暂停受影响的方向。 |
| `skillDiscovery.reason=closed_entry_conflict` | 项目选择已关闭，工程根仍有与官方入口同名的文件或链接。检查在请求宿主列表前停止。保留原文件，在 PlugPals「本地项目职责」核对选择和冲突，不能按名称推断归属、直接删除或重新启用。 |
| `unexpectedCount` 大于零 | 扫描发现与官方技能同名的未登记入口，每个名称只计一次。关闭官方入口或个人按路径停用后，按名称选择仍可能附带项目自建的内容。不要用同名项替代官方入口。 |
| `mode=off` | 不再使用任何官方入口，包括旧聊天里出现过的命令和材料。 |
| 选择项目没有该字段，或 `status=unknown` | 先核对五项状态。查询超时或宿主不可用时重查。若项目声明已更新但锁文件尚未跟上，或两者在查询期间变化，等待 UPM 完成解析。版本相同也要核对[有效仓库](../EditorUtil.PlugPals/EditorUtil.PlugPals.md)，尤其是默认仓库或作用域发生变化时。选择变化、登记缺失或同步未完成时，先在 PlugPals 复核选择与来源。 |
| `skillDiscovery.reason=studio_source_unconfirmed` | 暂停使用旧制作入口。在 PlugPals 的 Game Studios 详情核对仓库、版本、安装位置和包内容，待解析完成后预览职责差异。即便入口数量相同，也要逐项核对已选和已排除的职责。确认迁移或换仓后再应用，从任务目录重查。保留原件和登记，无需重新授权。 |
| `skillDiscovery.reason=framework_source_unconfirmed` | 本次未能核实已选工程技能与当前 Framework 的对应关系。即使个人授权已通过，仍要暂停使用这份列表。先按上面的离线诊断核对包和入口，恢复一致的包、登记与文件后，在任务目录重新检查。无需重做个人授权。 |

查阅制作资料时，检查本轮 `skillDiscovery.studioGuide`。`legacy` 表示当前登记版本没有公开查阅操作。`unknown` 或缺失时不使用旧命令，先回 PlugPals 核对版本、选择和启用状态。仅当提示 `read-guide` 且当前会话核对一致时，用 `nova.project.studio.read-guide` 查询对应职责。先省略 `workflow`，再按目录指定工作流。核对本次返回的 `skill` 与 `revision`，选择变更后重新开始。最终包身份和职责归属由 Editor 验证。工程入口照原有操作约束执行。

**默认全量项目**　五项通过后，用当前包的[制作手册](../../../../Agents/Skills/nova-project-development/scripts/find-studio.py)执行 `--menu`。目录和旧对话里仍能看见技能名，不能据此判定本轮可用。

| 观察 | 如何处理 |
|---|---|
| 只有一个方向缺失 | 只暂停该方向。对照 `doctor` 的缺失、本地修改、来源或位置变化，核对对应技能的包内原文、受管登记和副本。不要接管项目自有同名目录。 |
| 所有方向都不可用 | 先核对当前工程的包身份、目录版本和共同手册 `nova-project-development`。登记不完整或有未完成的事务时，不从包目录另起命令绕过工程核实。 |
| 速查正确，当前聊天仍显示旧清单 | 在当前宿主刷新或开新会话复核。保留成员自己的禁用和授权选择。其他进程查询成功只能说明该进程的状态。 |
| 提交提示正常，选用时被拒绝 | 位置变化可能使副本中的相对链接失效。查阅时还会按当前路径重算副本，按实际查阅结果处理。检查期间换包或修改过文件时，先等同步完成再核对一次。 |

在已解析包的 `Agents/Tools/nova_skills.py` 上运行 `doctor --project-root <projectRoot>` 只诊断。查阅不自动恢复缺项，也不替成员授权。检索失败和观测未送达分别排查。

### 同步中断后如何恢复

在 PlugPals 应用时，先看提示区分团队选择和本机入口。已确认的选择会先保存，关闭同步未完成时也不要使用旧入口。只读预览和已经一致的入口不试写。需要移动目录的新批次才会在 `.agents/skills` 内独占创建随机空文件并在关闭时清理。成功只代表当时能创建文件，不能保证之后的移动和登记也会成功。

如果 `doctor` 报告 `interrupted`，先确认没有其他同步进程。该项表示发现事务日志或暂存目录，不能据此判定哪一步失败。首次迁移时，即使团队选择文件丢失、新登记尚未写入，存在日志或暂存也会阻止工具链沿用上次的成功结果。请保留现场，核对迁移前的备份与团队选择，恢复后再从 `Nova/Check and Setup AI Toolchain` 复查。对照 Editor 或 Python 的具体错误区分以下情况。

| 现象 | 处理与复验 |
|---|---|
| 另一个同步正在进行 | 等它结束后再查。锁文件保留在磁盘是正常行为，不要删锁抢占。 |
| 提示「未能确认项目选择已保存」 | 本次尚未开始同步入口。核对 `ProjectSettings/Nova` 中的实际选择、目录权限和空间，再回原入口重新检查。 |
| 提示「项目选择已保存，本机入口同步未完成」 | 暂停使用旧入口，保留项目自建文件和个人开关。核对 `.agents` 和 `.agents/skills` 的权限与空间。若没有事务和暂存，条件恢复后回到原来的 Framework 或 Game Studios 检查项目，按保存的选择重新预览并应用。有事务时核对同一包和选择，再点「恢复入口同步」。仅有暂存时先保留现场核对备份。 |
| 默认全量同步提示目录不可写、权限不足或文件系统只读 | `reconcile --dry-run` 只预览计划。实际写入发现 `.agents/skills` 不可写时，会在新事务开始前停止。权限也可能在移动时改变。请保留原件，先用 `doctor` 查 `interrupted`。仅当项目确实允许生成入口、写入条件恢复且现场一致后，才重试原批次。项目已选择关闭时保持关闭，不通过改权限或旧全量命令补装。 |
| 新入口已经可见，清理备份时提示占用或拒绝访问 | 先关闭占用备份的文件，再查 `doctor`。清理成功才删除日志。若操作系统拒绝删除，同步器会尝试补回本次已移除的暂存内容，遇到同名文件或链接就停止。日志、登记、备份和项目选择仍匹配时，在原模式重试。职责模式用「恢复入口同步」，默认全量模式用 `reconcile`。若只剩暂存、备份不完整或有人工改动，保留现场按下行核对。 |
| 暂存内容、备份或目标已变化，存在未登记内容，或日志字段不合法 | 停止重试，保留 `.agents/nova-skills.transaction.json`、`.agents/nova-skills.lock.json`、同事务的 `.agents/.nova-skills-staging/<transactionId>/` 和受影响的技能目录。核对日志中各项的预期摘要及实际文件，先另存人工改动。只有能从可信副本还原对应状态并获准写入时才恢复。归属不明时交由项目维护者处理，不手改摘要或强制清空目录。 |
| 进程退出，但日志、目标和备份一致 | 在允许写入的同步任务中重试。更新时旧目录可能已移入备份，目标会短暂缺失。恢复会续做原批次，再按当前包重新规划。只读升级验收只报告，不代为恢复。 |

新计划中的独立冲突可以保留并跳过。已经登记的批次会在下一次移动前整批预检，发现已有冲突时不继续移动其他项。最后一项落位后、清理前都复核项目选择。清理前还会核对登记、日志、目标和暂存区。同步期间发生新的冲突仍可能留下已移动的目录，不能假定整批自动撤销。

恢复后重新执行 [nova_skills.py](../../../../Agents/Tools/nova_skills.py) 的 `doctor --project-root <projectRoot>`，核对 `interrupted` 和其余五类结果。若包解析失败或新版本有独立冲突，继续保留未完成状态。跨进程验证方法见 [PAT-11](../../../../Minds/2-Areas/Patterns/PAT-11-qa-battlefield-cleanup.md#中断恢复与清理的对照验证)。

## 结果与连接边界

Console 的 `[Nova AI 工具链]` 以及 `LastToolchainReport` 提供逐项结果。`success` 表示本地工具安装、配置绑定和当前 Editor 服务复核通过；`partial` 表示仍等待解析、连接或查询证据；`blocked` 表示本轮自动处理失败或存在不能覆盖的冲突。可恢复的未完成任务继续自动处理；CLI 响应协议及工程身份错误按上方规则暂停，不用“正在等待连接”掩盖真实原因，相同失败不会反复刷屏。

NovaSpark 接力期间，成功日志补充当前启用的构建场景。对于已打开、已保存的单一启用场景，会核对是否存在唯一启用且连接当前 Framework [Nova 预制体](../../../Onboarding/PROJECT_STRUCTURE.md#nova-根节点)的实例，并显示实际来源。多场景或无法确认时，日志提示待核对的入口或实例状态。通过日志中的就绪检查入口继续核对[首装工程文件](../../../Onboarding/PROJECT_STRUCTURE.md#首装收尾的工程文件)，按[场景交接](../../../Onboarding/PROJECT_STRUCTURE.md#首装后的入口场景交接)完成具体接入。

CLI 连接检查使用 `unity command editor status --project-path <当前工程绝对路径> --result-only --timeout 10 --non-interactive --format json`。`--result-only` 读取 Editor 状态本身；失败仍按 CLI 的错误信封分类。命令清单、版本号和退出码为 0 均不能单独证明连接到当前工程。检查器按实际字段及类型验收，不按版本号猜测格式；未识别的版本或响应形状保留失败边界，不能据此宣称所有 CLI 版本兼容。

工具链及自动 Skills 同步日志统一通过 Nova 日志入口输出，使用 `LogTag.Editor`；普通日志前缀为 `[Nova][Debug][Editor]`，警告为 `[Nova][Warning][Editor]`。

点击 **Nova → Check and Setup AI Toolchain** 会立即显示请求已收到、正在检查或等待编译/导入/退出运行模式的提示。本次完成结果会重新输出，即使与上次内容相同；自动重试的重复结果仍去重。

外部 Agent 当前聊天是否已刷新工具列表仍要现场验证：确认连接同一项目，`tools/list` 能看到 `nova_project_action`，并执行只读 `describe`。项目配置已写入、插件已启用和 Editor 桥接成功分别是明确证据，不能推定当前聊天已自动刷新。宿主不支持即时加载时保留这一限制，不把缺项交给项目组安装。

临时下载脚本在本轮结束、失败或取消后删除。SessionState 只保存会话状态、成功身份和未完成标记；NovaSpark 使用项目专属 EditorPrefs 接续安装，不生成长期验收档案。

### 资产移动与重命名

当实际注册的 `com.coplaydev.unity-mcp` 为 `10.3.0` 或 `10.4.1` 时，`manage_asset` 的移动和重命名会反向判断 Unity 返回值。用 Unity Project 窗口或本次获授权的 Unity 编辑入口执行，并记录移动前的 GUID。成功时 `AssetDatabase.MoveAsset` 返回空字符串，失败时返回错误文本。最终以原路径消失、目标路径存在且 GUID 一致为准。若工具已报告移动失败，先对照原路径、目标路径和原 GUID，再决定是否重试。 [Unity AssetDatabase.MoveAsset](https://docs.unity3d.com/6000.4/Documentation/ScriptReference/AssetDatabase.MoveAsset.html)

## 安装阶段与自动窗口

`Nova.AgentSkills.Toolchain.Active.v1` 是 SessionState 中的只读观察键：立即排队或正在执行的当前一轮安装为 true；延时重试、不可恢复错误、等待重要声明人工确认及完成为 false。后台检查 Codex 插件时，重要声明和普通更新均可继续处理。工具链实际安装本工程的 Pipeline 包时，两类提示才会等待这项安装。重要声明窗口仍在等待人工确认时，不启动下一轮工具链安装；窗口本身非模态，编辑器更新和只读连接继续可用。工具链最终结果只写 Nova 日志、报告及会话状态，不弹出阻塞式完成对话框；由 NovaSpark 菜单接力也沿用这条结果路径。

`Nova.AgentSkills.Toolchain.Phase.v1` 提供 `queued / running / waiting-editor / waiting-retry / waiting-important-updates / blocked / complete`，`Nova.AgentSkills.Toolchain.WaitingReason.v1` 提供中文原因。独立引导脚本可读取这些键安排后续窗口；最终完成仍须使用既有 `ToolchainStateSessionKey` 和匹配的成功身份，不从 Active=false 推断成功。重要声明和普通更新的排队语义见[重要升级声明](../EditorUtil.ImportantUpdates/EditorUtil.ImportantUpdates.md#只读等待状态)及[普通更新检查](../EditorUtil.CheckUpdate/EditorUtil.CheckUpdate.md#查询来源和跳过存档边界)。Unity 6000.4 下不能自动识别所有第三方原生模态，首次超时仍需检查真实窗口。

## 可调用入口

| 入口 | 作用 |
|---|---|
| `EditorUtil.AgentSkills.Reconcile(bool dryRun = false)` | Skills 安全同步或只读规划，保留原有冲突和事务恢复语义。 |
| `EditorUtil.AgentSkills.EnsureToolchainAsync(CancellationToken)` | 实际自动补齐、绑定并返回 `UniTask<ToolchainReport>`。 |
| `EditorUtil.AgentSkills.ProvisionHostToolsAsync(CancellationToken)` | 确定性主机安装实现，供完整流程复用；项目组无需单独调用。 |
| `EditorUtil.AgentSkills.ValidateToolchainAsync()` | 独立只读检查；不安装、不绑定，外部连接单独验收。 |
| `EditorUtil.AgentSkills.RequestToolchainSetup(bool force = true)` | 合并请求，等待 Editor 稳定后自动处理；失败自动重试。 |
| `EditorUtil.AgentSkills.LastToolchainReport` / `IsToolchainSetupRunning` | 当前域最近结果及是否正在执行。 |
| `Nova/Check and Setup AI Toolchain` | NovaSpark 与手动重试共用入口；调用返回仅代表已安排任务。 |

报告包含 `Status`、`Summary`、`Items`、`FormatMessage()`；逐项字段为 `Id`、`Name`、`Status`、`Detail`、`Remediation`。外部进程原始输出不直接转储到项目组 Console。默认 Provider 的服务与绑定实现属于 Nova MCP 包，详见其随包文档。

Skills 真源、投影和 Git 边界见 [Agent 快速入口](../../../START_HERE.md)。
