---
name: wow-mage-leveling
description: 操控魔兽世界法师做任务升级时使用，涵盖第三人称镜头、键盘走位、单怪接战和经验效率复盘。
---

# 法师任务练级

当前版本以杀适级怪获取经验为主。先选普通怪接近角色等级、能稳定单杀的地区，再挑同区难度合适的任务。去接任务或交任务途中，遇到落单、适级、能给经验的怪就停步击杀，拾取后继续赶路。任务掉落和击杀经验可以同时获取，远距离绕路或容易引到一群怪的目标可以跳过。

判断换区时看附近常见怪物的等级数字颜色、实际击杀经验和恢复耗时。整片区域的怪物等级都已变绿，就转往下一处适级地区。姓名或血条颜色表示敌对关系，不能单独用来判断经验收益。

跨区域赶路前先查看地图和已发现的飞行点；在飞行管理员处确认目的地是否可选、费用是否足够。比较从当前位置到飞行管理员、飞行、落地后赶路的总耗时，与直接步行的总耗时，再选更快的路线。已在奥格瑞玛且目标靠近十字路口时，优先核实是否能直接飞往十字路口，避免未经比较就徒步穿越杜隆塔尔。不要假设飞行点已经开通；如果尚未开通或返回飞行管理员比继续走更耗时，就从当前位置选择更快的路线。途中注意顺路开通有用的飞行点。

## 基础走位练习

用户习惯从人物正后方看路，短距离用 WASD，长直路开自动前进，弯道用鼠标右拖，让人物与镜头同步转。练习时在安全平地选一个近处和一个远处地标。每轮只增加一个动作，先看角色的脚往哪里走，再看镜头里地标怎么移动。上下身的待机姿势不能单独判定方向。

| 练习 | 输入 | 通过条件 |
| --- | --- | --- |
| 前进、后退 | 用 wow_input 的 hold_wasd 压 W 半秒左右，松手停稳，再压 S | 沿原朝向前移、后移，松手后停下。后退可慢些，不要求等时回到原点 |
| 左右横移 | 面向远处地标，分别短按住 A、D | 人物向两侧平移，人物朝向基本不变。遇到门柱时可用横移让出通道 |
| 原地转身 | 用 right_drag 做一次小幅水平右拖，再反向拖动 | 人物朝向改变，远处地标向相反方向移动，人物的背仍朝镜头。按 W 应朝新的画面前方走 |
| 跑动中转弯 | 先沿宽路启动自动前进，确认正在移动，再用 right_drag 把下段路转到中央，继续几步后停下 | 转向前后都有实际位移，出弯沿新方向继续前进。若只在原地转身，回到直跑与原地转身分练 |

妮饼饼的实测基准：十字路口长按 W 700 毫秒前进约 5 码；静止时 right_drag(dx=45, dy=0, duration_ms=250) 右转约 6.4°。这些是当前设备和灵敏度的一次测量。黄金之路实测各按 650 毫秒：S 后退约 3 码，A/D 各横移约 4.5 码，朝向保持 167.6°。左右小弯均已在奔跑中验证，转向期间坐标持续变化。重登后先读当前自动奔跑绑定，上次读到 Num Lock 和鼠标侧键 4。

从静止开始练短弯时直接调用 [run_bend.py](scripts/run_bend.py)，参数为水平拖动量和出弯后继续跑的秒数。例如 -75 0.7 向左转约 11°，75 0.7 向右转约 11°，之后自动停步。它复用 wow_input 的右拖，要求 BUTTON4 已绑定自动前进。调用前看清出弯路线，并确认人物站定。普通前后左右走位直接调用 hold_wasd。已有动作优先复用，只为尚未覆盖的组合补充实现。

校准时比较 UnitPosition("player")、GetPlayerFacing() 和停步后的 GetUnitSpeed("player")。跑动中若要采样，出发前安排只读的定时采样，避免途中打开聊天框干扰输入。跑动中朝向明显改变而坐标几乎不变，即使截图看起来转了弯，也只记录“转身”。在两种方向的小弯均可重复后，再用于绕木桩、过门洞和任务赶路；通过一项更新一项。

走长路时用小地图选方向，用角色前方连续可见的地面选落脚点。墙、棚顶或树根遮住前路就停步，横移看清边缘，再朝缺口走。只在看清低障碍和落点时跳跃。保持点击移动关闭；不用 FlipCameraYaw 来转人物，之前它留下过镜头偏角，用户通过小退恢复。

拉怪前找一个能单独引出的同级目标，看清身后退路，确认血蓝和快捷栏。停步面向目标，用寒冰箭远程起手，通过读条、目标掉血和向自己移动确认接战。怪接近时，按血量决定用瞬发收尾，或用冰霜新星定身后沿已看清的方向拉开，再转身施法。发生抵抗或引到第二只怪时重新判断距离、退路和控制技能。拾取后看任务计数，再选下一只。

同区任务合并跑，交付时顺带补给。比较路线时记下起止时间、游戏内经验和等级，把跑图、喝水、找目标及死亡耗时计入；跨级时分段累计经验。优先修改反复浪费时间的动作，把已实测的键位和有效做法写回本文件。目标暂停时只整理已有观察，恢复后再校准。
长途移动先看地图，把路线按路口、山口、桥头或围墙入口分段。每段选一个从当前位置可达的地标，到达后再转向下一段。地图上看不清坡度或入口时，用背后视角确认前方地面是否连通。目标在墙后或山脊另一侧时，先沿路找入口或缓坡。
赶路和沿途打怪时，优先走建筑群外围视野开阔、地面连通的路线。交任务需要进入时，先找入口，再沿通道走到任务 NPC。
妮饼饼的「冰火单体」宏已放在 3 键。拉怪前选好单个目标和撤退方向，确认在射程内且角色面向目标。连续按 3 依次施放寒冰箭、火球术、火球术，每次按键推进一次；Q 留作瞬发收尾。目标贴身仍有较多血量时用 R 定身，沿预选退路拉开，停步并确认角色重新面向目标后再接读条。战斗中只在抵抗、额外引怪、目标跑出射程或生命危险时重新判断。打完再复盘掉血和恢复耗时。
接手、复活后以及拉怪前看右上角增益。妮饼饼用 Ctrl+3 补霜甲术、Ctrl+2 补奥术智慧；只补缺失或即将到期的一项。补完以增益图标和剩余时间确认，再按需要吃喝。
以任务为主线。钢鬃猎手和身边的狼按同一组敌人评估；若旁边还有巡逻怪，绕到营地侧面。残血敌人逃向同伴时从远处收尾。第二只怪加入且无法稳定控制时立即撤向已清过的空地。跑尸时在可复活范围边缘选远离敌人的一侧，复活后先补增益和血蓝。

回城交任务或经过商人时查看背包空格和装备耐久。找带修理功能的商人修理全部装备，核实修理结果；死亡后优先检查耐久。清包时出售灰色品质杂物，保留任务物品、补给、材料和可能升级的装备。临近满包或出现耐久警告时提前安排补给。

做任务前或沿已确认安全的路段赶路时，从项目根目录运行 node tools/questie-lookup.mjs Quest 任务ID。查物品任务时沿 Item 物品ID、Object 采集物ID 或 NPC 记录继续查，Object 的字段 4 按区域列出候选坐标。菌类孢子的链为 Quest 848 → Item 5012 → Object 3640。到点后用游戏画面确认刷新，以任务计数验证拾取。数据库快照来自本机 Forever 版 QuestieDB。
甜水绿洲外围实测：14级妮饼饼在满血、有霜甲的情况下用3键击杀13级快步斑马，获得96经验，结束时生命约41%。贴身持续读条损血很高。下一次单怪练习先把怪放在角色正前方，预留一侧空地；贴身按R后查看定身和距离，立刻横移拉开，再转向读条。若第二只怪已加入，立即中止输出，冰环后沿已看过的空地撤离，直到战斗标记消失。此次未验证冰环撤离成功。

Range and timing drill: LibStub("LibRangeCheck-3.0"):GetRange("target") returned 35–40 and 45–100 yards on a neutral zhevra outside combat. Movement by the target affects the result. Batch movement, guaranteed stop and one observation. One 1.7 s movement batch took 2.125 s at the tool boundary. Measure observation-to-next-input separately. During combat, prepare the retreat direction before pulling, pair Frost Nova with immediate movement and reassess before resuming casts. Combat range availability and escape latency still need measurement.
Neutral zhevra drill: right-button drag dx=-430 turned the character from 134.11 to 239.00 degrees at fixed coordinates. A rightward correction dx=84 and a 1600 ms S hold ended at 226.49 degrees, about 7.2 yards from the original position. The target remained visible forward-left. Use fresh target position for each correction; moving mobs and camera recentering make a fixed pixel-to-angle ratio unreliable.
Facing check (Forever, Barrens): UnitPosition returned player coordinates and nil,nil for a selected live neutral zhevra. Use the selected nameplate and the first cast bar to confirm facing. On a facing error interrupt the input batch and right-drag toward the last visible side. One level 14 kill yielded 115 XP with about 35% HP remaining. Long input batches at melee delayed reassessment; check after each cast when the target closes. Confirm Frost Armor before pulling.
