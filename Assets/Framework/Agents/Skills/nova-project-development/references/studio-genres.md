# 玩法品类卡

当项目已经有想法、需要决定玩家开局做什么时，按玩家动词选一张卡。例如玩家要“推理下一步”，可找逻辑解谜；要“判断把防御放在哪”，可找塔防。每张卡给出一次可尝试的动作、玩家能感知的反馈，以及一条可能推翻假设的观察。此处的“首分钟”指玩家第一次接触这项机制的短片段；若完整循环很长，可从项目已有存档的一段开始，并注明这一前提。

从当前目标选一行，换成自己的场景、输入和反馈，给玩家一条不会透露解法的任务。观察后决定保留哪一点、改哪一点。卡中例子供试用，项目负责人决定规则、数值与投入。用到的卡和本轮判断可以直接填进项目已有的[玩法实验与试玩记录](task-templates.md#探索或玩法实验)。

[移动、竞速与节奏](#移动、竞速与节奏) · [即时动作与生存](#即时动作与生存) · [探索、角色与叙事](#探索、角色与叙事) · [棋盘、卡牌与策略](#棋盘、卡牌与策略) · [解谜、观察与问答](#解谜、观察与问答) · [生产、经营与建造](#生产、经营与建造) · [生活与轻量休闲](#生活与轻量休闲) · [合作、对抗与持续世界](#合作、对抗与持续世界)

## 如何选卡和交接

- **单人做逻辑解谜。** 假设是“看到行列线索就能推出第一格”。从已确认可推理的同一题面开始，先自测标记与撤销，再给目标玩家“请往下解一步”的任务。记下他实际标了哪格、凭什么判断。若只能猜，就先查题面信息或提示，再用另一道等难题复测。
- **团队做卡牌塔防。** 策划明确卡牌决定手上可用的防御，塔防决定摆放位置、作用范围和漏敌代价。UI 与程序约定“选中卡牌、预览范围、确认放置、扣除一次资源”，QA 用同一构建先复核这条路径，再请玩家自由布置，看他能否把一次漏敌追溯到布置的覆盖空白。

混合品类先列出本轮同时改变的系统，每个系统由哪张卡解释、由谁作最终决定。一个系统遇到两套冲突规则时，由产品负责人选定本轮的玩法，再约定一个能验证取舍的情境。手机先核对实际手指遮挡、触控与目标屏幕，手柄看焦点和可达输入，VR 看目标设备。多人任务写清同屏、异步、跨设备对局或持续共享世界，并分别记录实际参与的人、替身与设备。单机机器人或本地记录可验证流程，连接和共享状态另在真实两端取证。视觉方向可用项目授权参考和目标画面验证关键线索在操作时能否辨认。[混合品类](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/mashups.md) · [设备与联机](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/online-and-devices.md) · [美术方向](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/art-direction.md)

## 移动、竞速与节奏

| 品类与源文件标识 | 玩家可以做什么，如何看见结果 | 试玩时观察什么 | 原卡 |
| --- | --- | --- | --- |
| 平台跳跃 `platformer` | 用短按和长按跨过高低不同的平台，看落点是否随输入改变，失手后能马上再跳。 | 玩家连续在同一边缘踏空，先区分没看见落点和起跳没有响应。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/platformer.md) |
| 解谜平台 `puzzle-platformer` | 在同一房间拨动机关，观察平台改变，再跳回去试刚才走不通的路线。 | 玩家已经说出解法却反复跳不过，分开调整机关理解和跳跃难度。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/puzzle-platformer.md) |
| 能力解锁式探索 `metroidvania` | 先让玩家遇到显眼的岔路，再获得能改变移动方式的能力，观察他是否想起原处。 | 拿到新能力后只在原地试按键，先检查新动作与旧路障的视觉联系。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/metroidvania.md) |
| 跑酷闯关 `parkour` | 借助墙面、栏杆连续移动，通过路标、镜头或声音感到速度在保持或丢失。 | 玩家总要停下来找下一处落脚点，回看路径可见性和接续输入。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/parkour.md) |
| 无尽跑酷 `endless-runner` | 角色自动前进，玩家读出前方空隙再跳或换道，失误后距离记录可供对照。 | 回放中障碍进入视野时已无可行输入，先修这一段再增加速度。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/endless-runner.md) |
| 经典街机计分 `arcade-classic` | 做一个简单动作为自己挣到分数，躲过下一次变化，失误后立即看见本局与个人纪录。 | 分数在涨却说不清因何得分，先减去会淹没得分动作的表现。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/arcade-classic.md) |
| 竞速 `racing` | 在同一弯道换一个入弯时机，用出弯速度、名次或分段成绩看到差异。 | 两次明显不同的过弯得出难以分辨的反馈时，先核对车感和反馈时机。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/racing.md) |
| 飞行 `flight` | 尝试掠过标志物再越过高处，画面里能读出高度、速度和飞行方向的变化。 | 玩家看到了目标却误判地面距离，先调整地平线与高度线索。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/flight.md) |
| 航海 `sailing` | 朝同一航标转向两次，根据帆和水面的变化判断哪条航线更快。 | 若玩家只跟航标箭头，从未察觉风向与航速的关系，就重做风向反馈。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/sailing.md) |
| 滑板与冲浪 `skate-and-surf` | 沿坡或浪面蓄速、腾空接动作、稳定落地，看连续动作在落地时如何结算。 | 玩家能做出动作却不明白连段为何中断，回看失衡与落地提示。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/skate-and-surf.md) |
| 节奏音游 `rhythm` | 随一段简单节拍敲击，看偏早、命中、偏晚的反馈，再听同一节试着修正。 | 同一人换输出设备后持续同向偏移，先核对设备延迟与校准。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/rhythm.md) |
| 街机体育 `arcade-sports` | 让玩家从接球做到传球或得分，以角色动作和场上局势看懂输入有没有接上。 | 玩家按对时机仍经常丢动作，检查接球前可否输入及交接的表现。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/arcade-sports.md) |

## 即时动作与生存

| 品类与源文件标识 | 玩家可以做什么，如何看见结果 | 试玩时观察什么 | 原卡 |
| --- | --- | --- | --- |
| 动作冒险 `action-adventure` | 先发现受阻的门，再用场景里的道具或机关开出新路，让玩家看见世界因自己改变。 | 开门后不知道做对了什么，重看道具使用与门状态改变是否能联系。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/action-adventure.md) |
| 动作角色扮演 `action-rpg` | 体验一个小型遭遇，再换上新装备面对同类对手，观察玩家是否感到打法或耗时有变。 | 只记得面板数字变大，实战里察觉不到差异时，回看装备效果。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/action-rpg.md) |
| 动作肉鸽 `action-roguelite` | 清完一间短房间选一个强化，下一次行动马上能看见强化如何改变技能或收益。 | 刻意改选后仍看不出路线差别，先拉开强化组合的实际作用。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/action-roguelite.md) |
| 连招动作 `character-action` | 用不同动作接出连段，看到风格评价随变化上升，并留出躲避后重新接上的机会。 | 反复按同一键比尝试组合更容易拿高评价，就检查评价是否鼓励预期玩法。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/character-action.md) |
| 横版清关动作 `beat-em-up` | 在可移动的前后排之间换位，用一组动作打散屏幕中的对手，观察队形与硬直变化。 | 玩家反复挥空却以为距离足够，先看角色是否处在同一纵深位置。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/beat-em-up.md) |
| 格斗对战 `fighting` | 读一个对手动作，选择防守或回应，看回合状态与双方恢复时机。 | 玩家一直能看见出招，却说不清何时能重新行动，检查收招和受击表现。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/fighting.md) |
| 第一人称射击 `first-person-shooter` | 转动视角，在游戏场景中命中不同虚拟目标，分别辨认命中、未命中与资源耗尽的反馈。 | 视觉效果很多却分不清有没有命中时，先核对准星、声音和目标反应的一致性。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/first-person-shooter.md) |
| 纵横卷轴射击 `shoot-em-up` | 在固定推进的画面里看出一处空隙，移动角色穿过去，再辨认下个图案从哪出现。 | 玩家以为穿过空隙仍受损时，用回放核对可见角色与判定区域。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/shoot-em-up.md) |
| 双摇杆射击 `twin-stick-shooter` | 朝一个方向移动，同时把游戏内指向转向另一边的目标，观察两种输入是否能各自保持。 | 一边移动一边瞄准经常丢掉一个方向，换目标设备复测摇杆布局。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/twin-stick-shooter.md) |
| 幸存者式自动战斗 `survivors-like` | 先靠走位获取经验，升级后观察自动技能是否让此前堵住的路线变得可走。 | 若只注意到屏幕更亮，没感到路线选择变化，回看升级后的作用范围。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/survivors-like.md) |
| 类魂动作 `soulslike` | 观察虚拟对手的动作前兆，在闪避和继续行动之间选择，并看到精力与恢复窗口。 | 失败后愿意重试却仍说不出想换哪一步，回看提示是否出现在可决定的时候。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/soulslike.md) |
| 潜行 `stealth` | 观察游戏角色的视野与巡逻，换到遮挡后，看警觉如何从察觉转为搜索再解除。 | 同一掩体下几次暴露都无法解释，先让视野、声响和警觉来源可区分。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/stealth.md) |
| 生存恐怖 `survival-horror` | 在照明或补给有限时搜一间房，依据声响或痕迹决定多找一会儿还是退回安全处。 | 若紧张全来自听不见唯一线索，换用可辨的视觉提示后再看取舍是否成立。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/survival-horror.md) |

## 探索、角色与叙事

| 品类与源文件标识 | 玩家可以做什么，如何看见结果 | 试玩时观察什么 | 原卡 |
| --- | --- | --- | --- |
| 传统回合制地牢 `traditional-roguelike` | 停下观察局面，再走一格或用一个道具，对照敌我位置在这一回合各改了什么。 | 玩家思考时局面仍推进，先确认目标究竟是逐回合推演还是即时压力。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/traditional-roguelike.md) |
| 地牢探索 `dungeon-crawler` | 摸索一条未知岔路，看地图补全并凭自己留下的路线找到返回处。 | 每次回岔路都像首次到达，回看已探索区域和地标能否识别。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/dungeon-crawler.md) |
| 回合制队伍冒险 `turn-based-jrpg` | 从队伍指令选防御、治疗或普通行动，通过回合顺序预判一次结果。 | 玩家能看见数值却不知道下一位是谁，先把行动顺序和预告做清楚。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/turn-based-jrpg.md) |
| 生物收集养成 `creature-collector` | 选出初始伙伴，尝试收集另一种生物，再让新伙伴上场显出与原伙伴的差异。 | 玩家只看收集数量，换谁上场都无所谓时，给两者可辨认的用途。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/creature-collector.md) |
| 侦探推理 `detective` | 对照现场痕迹与笔记提出判断，把线索连到人物或事件，再观察哪些推断得到支持。 | 逐项乱点比结合线索判断更快时，改答复时机或证据组合。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/detective.md) |
| 点击式冒险 `point-and-click` | 检查场景物件，再将找到的物品用于另一个对象，让角色或环境具体回应这次尝试。 | 玩家知道想做什么却只能逐像素试点，先改可交互物的辨认方式。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/point-and-click.md) |
| 视觉小说 `visual-novel` | 读一段对话，按自己的立场回应，在接下来的表情、措辞或关系里识别影响。 | 玩家几乎记不住刚才选过什么，先让当前场景对选择有可读的回应。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/visual-novel.md) |
| 步行叙事 `walking-sim` | 沿空间痕迹走向一个物件，拿起或靠近后补上一段信息，再自行决定往哪走。 | 玩家只跟导航走，回忆不起环境里的线索，就检查地标与叙事是否连在一起。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/walking-sim.md) |

## 棋盘、卡牌与策略

| 品类与源文件标识 | 玩家可以做什么，如何看见结果 | 试玩时观察什么 | 原卡 |
| --- | --- | --- | --- |
| 棋盘与抽象对弈 `board-and-abstract` | 先辨认局面再落子，看到对手刚才改动的位置，下一手能据此重新估计威胁。 | 玩家漏看对手上一手，先查局面的变化是否留够辨认时间。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/board-and-abstract.md) |
| 卡牌对战 `card-battler` | 读出对手意图，分配本回合资源打两张效果不同的牌，观察结算先后带来的差别。 | 牌面看懂了却预测不了顺序，拆开重叠的表现再试同一手牌。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/card-battler.md) |
| 肉鸽牌组构筑 `roguelike-deckbuilder` | 拿同一副起始牌过一场短遭遇，再决定加牌或跳过，下一轮观察抽牌质量的变化。 | 玩家凡牌必拿，从未考虑它会稀释什么，先让牌组内容和获得代价可见。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/roguelike-deckbuilder.md) |
| 塔防 `tower-defense` | 在开局路线旁预览并放下防御单位，看覆盖范围、敌人行进与漏过一只的代价。 | 玩家把失败一律归因于钱少，却没看见覆盖空白，先检查路径与作用范围。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/tower-defense.md) |
| 自走棋 `auto-battler` | 从商店选一名单位并调整站位，随后观察自动交锋中哪次组合效果改变结果。 | 玩家只知道输赢，换位后仍解释不了差异，补先后手或能力触发的反馈。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/auto-battler.md) |
| 即时战略 `real-time-strategy` | 给一组单位下达移动或分工指令，观察指令应答、执行进度与被打断的位置。 | 玩家反复下同一指令时，检查是没看懂响应还是单位确实受阻。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/real-time-strategy.md) |
| 回合制战略 `turn-based-strategy` | 比较两块区域的产出并选择发展方向，结束回合后核对收益与下一个可做的决定。 | 玩家连续跳过回合只等数字上涨，缩短决策与局面变化之间的距离。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/turn-based-strategy.md) |
| 战棋角色扮演 `tactical-rpg` | 在格图上预览可达位置和对手意图，用移动、推位或协作保住任务目标。 | 玩家发现有利格子却不能预测移过去的后果，核对行动范围与结算预览。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/tactical-rpg.md) |

## 解谜、观察与问答

| 品类与源文件标识 | 玩家可以做什么，如何看见结果 | 试玩时观察什么 | 原卡 |
| --- | --- | --- | --- |
| 方格推箱与规则谜题 `grid-puzzle` | 先走格或推动一个物件，再撤销重走，观察能否由前后状态推断同一条规则。 | 玩家已看出死局却只能重做整段时，检查回退是否保留思考节奏。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/grid-puzzle.md) |
| 逻辑解谜 `logic-puzzle` | 从给定线索标出一个确定格，再用这次变化推出下一格，并能说出依据。 | 在承诺可纯推理解的题面出现了必须猜的一步，保留题面与推演复查。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/logic-puzzle.md) |
| 落块消除 `falling-block-puzzle` | 读到下一个方块后旋转落下，看落点、消行与堆叠高度如何影响下一步。 | 已看见空位却总落入相邻列，先复查移动、旋转和锁定时机。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/falling-block-puzzle.md) |
| 物理解谜 `physics-puzzle` | 对准场景目标释放物体，等运动停稳后记录结果，再用相同起点和操作复试。 | 若同样的输入得到相反判定，先区分物理差异与结算过早。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/physics-puzzle.md) |
| 场景寻物 `hidden-object` | 读出目标特征，在场景中自主搜索，点中后确认已找到，再看还差什么。 | 反复点中相似装饰且无法说明区别时，重看线索与目标在目标屏幕上的辨识度。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/hidden-object.md) |
| 知识问答 `trivia-quiz` | 在答案揭晓前读题并选择，看到正确答案和本轮得分后能解释刚才为何选错。 | 多数时间花在辨认选项和按钮，先检查文字与计时是否挤占思考时间。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/trivia-quiz.md) |
| 文字组词 `word-game` | 用同一组字母或字符拼词，比较有效词和拒绝词的回应，再尝试换个排列。 | 玩家因不知道词库是否接受某类词而反复试提交，先说明适用的词形规则。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/word-game.md) |

## 生产、经营与建造

| 品类与源文件标识 | 玩家可以做什么，如何看见结果 | 试玩时观察什么 | 原卡 |
| --- | --- | --- | --- |
| 城市建设 `city-builder` | 画一段路或划一块用地，观察居民流动、需求或服务覆盖在哪里出现变化。 | 玩家看到了拥堵却找不到与路网的关系，先让问题能在地图上定位。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/city-builder.md) |
| 聚落模拟 `colony-sim` | 给一名有名字的居民安排工作，看他自行行动、受何种需要打断，再调整安排。 | 居民停工时只能反复点命令，先把造成停工的状态和原因表现出来。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/colony-sim.md) |
| 工厂自动化 `factory-automation` | 先手工交一次材料，再接上能替代这一步的机器，跟随一件物品排查断流或积压。 | 整线停了却找不到第一处堵点，先让物料方向、缺料和满载可分辨。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/factory-automation.md) |
| 经营大亨 `management-tycoon` | 投入一笔有去向的钱，观察设施、顾客与收入变化，从当期收支决定下一笔投入。 | 现金在减少却分不出建造支出和持续开销，先改账目或现场反馈。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/management-tycoon.md) |
| 自由沙盒 `sandbox` | 自由组合几件材料做出小装置，再亲自使用，看到组合发生预期或意外的反应。 | 材料看起来不同却总得出同样效果时，先挑一种真正有差异的组合验证。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/sandbox.md) |
| 关卡编辑与创作 `level-maker` | 移动一个现成部件，从修改处立刻试玩，再回编辑状态修正刚发现的问题。 | 玩家反复核对自己到底在试哪次修改，先理清编辑与试玩的状态切换。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/level-maker.md) |
| 生存制作 `survival-crafting` | 感到一个迫切需要，找材料合成能解决它的物件，在同一环境看见需要缓解。 | 照配方做完却不知道为何要做，先让威胁和成品效果能直接比较。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/survival-crafting.md) |
| 采矿与升级 `mining` | 向下采一份可卖的矿物，在容量或能源用尽前返回，升级后体验同一路线的变化。 | 总在回程才意外耗尽时，先让深度、剩余资源与返程代价可估计。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/mining.md) |
| 放置与增量 `idle-incremental` | 从手动获得第一份资源到买下自动产出，对照购买前后的增长速度。 | 玩家只见数字跳动却感受不到这次购买的价值，先让新增产率可比较。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/idle-incremental.md) |

## 生活与轻量休闲

| 品类与源文件标识 | 玩家可以做什么，如何看见结果 | 试玩时观察什么 | 原卡 |
| --- | --- | --- | --- |
| 农场生活 `farming-life-sim` | 耕地、播种、浇水，看每块地留下清楚的照料状态，再决定今天余下时间做什么。 | 隔天无法判断哪块地还需要照料，先核对作物、土地和日期反馈。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/farming-life-sim.md) |
| 宠物养成 `pet-raising` | 观察宠物的状态和行为，选择喂食、玩耍或休息，看看它的反应是否符合需要。 | 玩家只盯状态条，遮住数值便无法理解宠物，补可感知的动作或表情。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/pet-raising.md) |
| 钓鱼 `fishing` | 在选定水域等待，辨出真正咬钩的信号再收线，从鱼与线的反应调整操作。 | 若总在无效的波纹上收线，先检查试探和咬钩在当前设备上是否可分。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/fishing.md) |
| 清洁与收纳 `cozy-cleanup` | 扫过一小片脏污或把物件归位，每次动作留下可见改变，完成时能看出前后差异。 | 画面已显干净却总找不到最后一点，先修完成范围与遗漏提示。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/cozy-cleanup.md) |

## 合作、对抗与持续世界

| 品类与源文件标识 | 玩家可以做什么，如何看见结果 | 试玩时观察什么 | 原卡 |
| --- | --- | --- | --- |
| 合作过关 `co-op` | 两位参与者分做互补动作，看到彼此的贡献怎样共同开路，或帮助队友恢复行动。 | 一人做完后另一人一直旁观，调整任务分工再交换角色复测。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/co-op.md) |
| 聚会小游戏 `party-game` | 每人认出自己的角色并加入一轮短挑战，看见共同可读的结算后立即再玩一轮。 | 玩家先花时间找自己而错过开局，优先调整身份标记和首次入场。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/party-game.md) |
| 异步互动 `async-multiplayer` | 一方留下回合、标记或帮助，另一方稍后进入读懂变化并作出回应。 | 重开便丢上下文，或对方无法识别谁留下何物时，先验保存和交接。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/async-multiplayer.md) |
| 竞技对抗 `competitive-multiplayer` | 两方在相同规则下争夺一分，结算时能指出是谁得分、对方还有什么应对机会。 | 双方对同一得分的先后判断有分歧，用双端记录核对，再判断规则公平性。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/competitive-multiplayer.md) |
| 缩圈生存竞技 `battle-royale` | 在安全区变化前选择去留，查看安全区、场上剩余人数和资源变化后调整路线。 | 玩家淘汰后才发现安全区在移动，优先检查倒计时、地图和边缘表现。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/battle-royale.md) |
| 搜集撤离 `extraction` | 带着已知风险入场，捡到有价值的物品后决定继续还是返回，并核对带出的物品。 | 若大家都愿继续却说不清失败会失去什么，先把背包与带回仓库的边界讲清。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/extraction.md) |
| 大型多人在线角色扮演 `mmo` | 在共享地点接受一项目标或与他人互动，回来时辨认自己的角色成长与公共状态。 | 对方在另一设备无法看到约定的共同变化时，把同步问题与个人存档分开核验。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/mmo.md) |
| 多人在线战术竞技 `moba` | 在一条队伍路线内争夺目标，选一次角色升级或配合队友，观察局势改变。 | 玩家把升级误当永久养成，或不知道队友在请求什么时，先澄清局内状态和信号。 | [原卡](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets/moba.md) |

## 使用范围与来源

69 张卡对照 Donchitos 1.3.0 与 JuckZ 同源固定提交的卡名和主要机制，中文试法按 Nova 项目场景改写。上游卡片中的品类惯例、样例数值以及参考作品的做法都需要由当前项目检验。需要查某张卡更细的玩法变体、延后制作项或原始案例时，打开该行原卡和来源索引。[原作目录](https://github.com/Donchitos/Claude-Code-Game-Studios/tree/abc0de79d6ceb0b5d7aa693945849b3937afbe6a/.claude/genres) · [JuckZ 品类索引](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/chipsets.yaml) · [上游资料来源](https://github.com/JuckZ/Claude-Code-Game-Studios/blob/55aeb5bfa115beaa9a8dafac68d9abafeeaca4af/.claude/genres/sources.md) · [随包许可](studio-license.txt)

