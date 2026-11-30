# IMMS v1.0 原始设定 · 现状审计与待办

> 基线：`docs/ORIGINAL_SPEC.md`（用户 2026-11-26 提供的长文本，逐字归档，未删改）。  
> 代码快照：`5e61bf1` + 工作区（人格两层模型与 OCEAN 风格种子，2026-11-29 尚未提交）；包版本 `1.0.0`（口径＝冻结范围内的完整产品，非 G16 全设定）；**419 个 unittest 全通过**（本文件只做审计，不改运行时）。  
> 本次同步（2026-11-29）：修正 §6 的 L4/G2 过期状态、§13 的 API 口径，补记 G31–G36（人格两层 / 风格种子 / YAML 权威仓库 / engine 查询面 / GM 连续叙事 / 时间线精确锚点），并新增 §6「审计自身缺口」列出此前漏掉的设定项。  
> 图例：✅ 已落地｜◐ 部分实现 / 仅登记为纯函数或静态检查｜❌ 未实现｜⚠ 与既有工程决策冲突。



---

## 0. 归档结论

- 原始设定此前**没有**独立落盘；只在对话中出现，散落在 `FORMULAS.md` / `RUNTIME.md` 等派生文档里。
- 现已把全文写入 `docs/ORIGINAL_SPEC.md`（1028 行 / 28673 字符），作为后续所有对照的唯一基线。
- 本文件只做对照与排序，**不修改原始设定的任何文字**。

---

## 1. 逐章对照

| 原始设定章节              | 状态 | 现有实现                                                                                                                        | 主要缺口                                                                                                                   |
| ------------------- | -- | --------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------- |
| §1 目标与五条铁律          | ✅  | R1 白名单 + InfoGuard；R2 L4 投影 + 人格余弦护栏；R3 `lie.py` 账本闭环；R4 `script_locks` 输出侧硬检查与终幕审计；R5 GM 单一真相写入 + 事件溯源                | 五条铁律均有运行时落点；信息不对称破口见 C2（已修）                                                                     |
| §2 总体架构             | ◐  | Content（ingest/corpus/registry/YAML 仓库）、Agent（profile/runtime/llm/memory/人格两层复合）、Adjudication（vote/gm/infoguard）、复盘（replay/retro）、只读查询面（engine CLI）均有模块 | 表现层/Web 属 G16 冻结；EventBus 是 SQLite `game_events` 轮询而非推送；小模型事件分类层主动不做（数值归公式） |
| §3 五层人格             | ✅  | L1 Canon 只读 + 证据化打分（F29）+ 匿名原型卡底座 70% / 剧本赋予 30% 开本复合；L2/L3 信封与变更审计；L0 `session.l0`；L4 `l4.py` 表演投影 + 余弦护栏（G05）；显式 `script_locks`（G09）；OCEAN 风格种子与机制值隔离 | 属性信封的 `volatility`/`decay` 字段未落库（其余六字段在 `normalize.envelope`）；`meta_bias` 未进元层配置表 |
| §4 关系场与情绪           | ✅  | F02–F05 + F06 信任不对称（负向 β×2.5、λ⁻>λ⁺）进入 `_appraise`；F07–F11 创伤、离散情绪、矛盾事件、阵营滞回均接 runtime；关系域 clip 与审计齐全       | 未声明的 trauma/faction 保持空，不编造（按设计如此，不是缺口）                                              |
| §5 信念图与怀疑           | ◐  | log-odds 怀疑更新、sigmoid、证据权重、投票分布；按可见性初始化（C2）；F17 `contradiction_event` 归因生成（G10）；双轨 `Timeline_Narrated` + `alibi_gap`（G07）      | `is_true` 分离存储未建立（真相只留引擎与审计，席位信念不写）                                                      |
| §6 表演与说谎            | ✅  | `src/imms/lie.py`：F20 决策、F21 heat、谎言创建/修订 + `reasoning_log` 双分支（G03）；L4 `shown_attitude` + F18 泄露 σ + G2 余弦护栏（G05）；Prompt 与 replay 可见           | 无阻断项；小模型意图分类主动不做（见 §6 审计自身缺口）                                                                     |
| §7 世界状态与本体          | ◐  | Ontology 九槽位 + solver 门禁；`endings[].condition` 参与裁决（G08）；线索可见性与 AP 搜证已建模（G06）；时间线只认精确时钟锚点（G36）                              | `truth_graph` 仍是字符串列表而非 `(s,p,o,t,visibility)` 三元组；线索 `forgeable/decay_rounds/chain` 属性未建模（补造会违反缺证据不编造）    |
| §8 回合流程与节奏          | ✅  | `phases` 阶段状态机 + AP/搜证/质询 token；GM `advance_stage/private_allowed` 消费为状态；F22 用 `T_total`；F23 热度调控；阶段化 `play` 与 headless 逐轮驱动（G06/G13）    | 时限未建模（纯文本回合制按设计不需要）                                                                         |
| §8.2 GM 事件注入库       | ✅  | `src/imms/events.py` 七类事件 + 多变量触发 + `gm inject` / `gm branch --inject-event` + `attribute_events` 审计 + retro 注入审计           | `ap_penalty` / `clue_decay_multiplier` 已入局势层但搜证与衰减流程尚未消费（G06/G14）；默认回合不隐式注入                                            |
| §9 Agent 决策循环       | ◐  | 感知→评价→F26 三层召回→效用 F24→softmax F25→模板/LLM→护栏→落库；语义/反思记忆已实现（G11）；F01 张力调温                                             | `appraise` 是按 `act_type` 的固定映射，不是小模型分类 + 归因；意图集合固定 8 个；人类发言由输入脚本提供                                |
| §10 三重护栏            | ◐  | G1 白名单 + InfoGuard；G2 `l4.persona_guard` 余弦护栏 + 锚点重注入（G05）；G3 `lie.py` 谎言账本闭环；G4 输入传闻化 + 输出改写 + 角色化拒绝                        | G4 的提示注入只做传闻化与改写，不做意图分类级判定                                                                      |
| §11 原书→剧本自动生成       | ⚠  | 只做"用户给现成剧本 → 解析/归一化/装配/准入"；solver 做可解性校验；`oracle` 做盲测与 5 局平衡冒烟                                                             | 与项目既定边界冲突（C1）：原书抽取、案件模板匹配、UGC 发布均未实现且当前不在范围                                                                  |
| §12 变量总表            | ◐  | SCHEMA.md 已登记 L1/L2/L3；`formulas.py` 覆盖 F01–F28；`variables.situation_snapshot` 计算全部 8 项局势层变量（GM 专用，不暴露玩家）                         | L0 `meta_bias` 与 60+ 参数未做成可编辑配置表                                                                        |
| §13 数据模型/API/Prompt | ◐  | SQLite 事件溯源 + `journal.py` 统一读写与审计；LLM Prompt 分块注入且裁剪事实；CLI（`drive` / `engine` 四档角色）替代 HTTP API；记忆段统一写 F26；`engine` 批量/增量查询 | 无 HTTP/WebSocket API（G16 冻结）；`state_snapshots` 只服务分叉；无 `claim/rewrite` 字段级留痕；`event appraisal` Prompt 的分类/归因由固定映射替代（G34） |
| §14 评分与复盘           | ✅  | `retro` lockedroom 5 指标、转折点、时间线/投票/分支审计；`scoring` F27 与玩家六维；`degradation.audit` 覆盖 §14.3 全部 9 项风险并进 replay 第 16 节                             | 纯文本个人目标无机读判据时记 unscored（按设计如此，不按措辞猜）                                                        |
| §15 路线与扩展           | ⚠  | MVP 的纯文本对局已可跑；V1 的投票/记忆/分叉已补；IPS 即兴九段（G17–G25）已并入                                                                          | 三阶段时间表不适用；Web/TTS/赛季化 Meta-Persona/原书抽取属 G16 冻结；导演模式以 `director` 五旋钮部分实现；扩展清单的推理教练/对抗训练未做；末尾三个选项见 C9 |

---

## 2. 硬冲突（先修口径或先改代码，再谈新功能）

### C1 · 产品边界（已拍板：条件冻结 G16）⚠

原始设定 §11/§15 要求「原书 → 剧本自动生成」和 UGC、Web 前端、语音扩展；项目 README / `SCHEMA.md` 明确「系统不创作剧本、无 Web UI、纯文本、以用户剧本为输入」。  
**当前按项目既定边界实现**。若要启用原书抽取流水线，属于范围变更，需要先确认，不能用"补全"名义默默塞进来。

> **2026-11-26 用户定案**：G16 整组（原书抽取 / UGC / Web / TTS / 跨本元游戏）标记为 **条件冻结**——**若不做客户端运行，则 G16 这一部分整体不做**。冻结范围包含全部五个子项，不单独解冻某一项；解冻的唯一前置是「决定做客户端运行」。在此之前 G16 不进入排期、不写验收、不占开发资源。已在 §4 执行顺序与 README 同步该口径。

### C2 · 信息不对称破口（P0，已修）

`runtime.init_runtime()` 把 `onto.clue_pool` 的**每条**线索写入**每个席位**的 `beliefs`（`belief=0.6, is_true=True`）。这与 §1.3、§5.1「每人只有世界一块碎片」直接矛盾，也让 InfoGuard 的 scope 与信念图失去意义。  
已按 `facts.visibility=public` 与角色 `known_fact_ids` 初始化；线索卡进入 `clue_pool` 不等于知识，只有释放后才把 `reveals_fact_ids` 写入各席位信念图。`is_true` 不再进入角色信念。

### C3 · F22 热度目标恒定（P0，已修）

`runtime._gm_step()` 调用 `heat_target(round_no, max(1, round_no), 3.0)`。`formulas.heat_target(t, total_rounds, ...)` 在 `total_rounds == t` 时恒返回 `3.0`：

- `heat < target - 0.3` 几乎每轮成立 → 每轮都放线索；
- `heat > target + 0.3` 永不成立 → 休整/私聊分支从未触发。  
  `T_total` 已写入 `game_state` 与 `@global` 快照，策略与 `_gm_step` 共用；旧会话无该字段时回退到已跑轮数。测试覆盖「早期高热度触发休整」。

### C4 · 谎言账本空转（P0，已修）

原状态：`lie_ledger` 初始化为 `[]` 且无写入点。现已补 `src/imms/lie.py`：F20 决策、F21 heat、创建/修订/策略升级、被相信与被揭穿双分支推理记录（`reasoning_log`），LLM Prompt 与 replay 均可读。剩余缺口只在 L4 表演投影与 G2 人格护栏，见 C5。

### C5 · 人格层数口径不一致（已修：G05）

原始设定是 L0–L4 五层；项目是 L1–L3 三层 + `session.l0` 字段。L4 表演层缺失，Prompt 注入的是真实 L3，其他角色能"读到真心"，§3.4「看走眼」机制无法发生。

### C6 · 流程状态机口径不一致（已修：G06/G13）

原始设定 §8 是「自述→搜证→圆桌→私聊→质询→GM 注入→终幕」；`play` 是单一 round loop。`gm.suggest_decision` 输出的 `advance_stage` / `private_allowed` 没有任何消费者。AP、搜证、challenge token 均无；`SPEECH_BUDGET=120` 只在 LLM 路径截断，不是全局资源。

### C7 · 真相图与时间线被降级为字符串（时间线已修：G07；真相图三元组仍未建模）

`truth_graph` / `timeline_true` / 角色 `timeline` 都是字符串列表；`solver.audit_timeline()` 只解析时间戳做顺序检查。§7.1 的结构化三元组、§7.3 双轨时间线与 `alibi_gap` 未建立。

### C8 · 公式编号漂移（低）

早期 `memory.recall()` docstring、`llm.build_prompt()` 的 Prompt 段与 CLI 帮助写「F30」；记忆检索实际是 **F26**（`formulas.memory_score`），F30 是派生能力号（见 `derive.py` / `docs/FORMULAS.md`）。已统一为 F26 并用测试锁定；派生能力文档中的 F30 保持不变，不与检索号混用。

### C9 · 三个选项未显式落账

原始设定末尾要求拍板形态/题材/规模。项目实际选择是：真人 + AI 混编、题材无关（标准键 + 别名）、规模随剧本（2–10 席）。这是合理默认，但此前没有写进文档，现记入本节；如需改为纯 AI 自对弈或只做古典本，需重新确认。

---

## 3. 公式落地矩阵（F01–F30）

| ID  | 公式          | 状态 | 说明                                                        |
| --- | ----------- | -- | --------------------------------------------------------- |
| F01 | 戏剧张力        | ✅  | `variables.tension_snapshot()` 入 runtime，抬高决策温度与 L4 泄露 σ              |
| F02 | 关系更新        | ✅  | `_appraise()` 调用                                          |
| F03 | 关系放大 κ      | ✅  | `_appraise()` 调用                                          |
| F04 | 个体敏感度 ν     | ✅  | `init_runtime()` 调用                                       |
| F05 | β 影响矩阵      | ✅  | `formulas.BETA_MATRIX` 被 `_appraise()` 使用                 |
| F06 | 信任不对称       | ✅  | `_appraise()` 负向 β×2.5、λ⁻=0.92 > λ⁺=0.85，变更写审计 reason        |
| F07 | PAD 更新      | ✅  | `_appraise()` 调用                                          |
| F08 | 创伤放大        | ✅  | `emotion.apply_impact()` 显式创伤命中时 PAD 冲击 ×1.8、tau ×1.8       |
| F09 | 离散情绪映射      | ✅  | `emotion.py` PAD→愤怒/恐惧/悲伤/兴奋/平静，进表演指引                    |
| F10 | 阵营对齐        | ✅  | `faction.py` 阈值对齐，`faction_state` 入席位状态并落审计             |
| F11 | 滞回与背叛闸门     | ✅  | 0.70/0.50 滞回 + 2 轮冷却 + 忠诚闸门，`faction_shift` 事件化         |
| F12 | 怀疑 log-odds | ✅  | `_update_suspicion()` / GM 线索释放                           |
| F13 | Sigmoid     | ✅  | 同上                                                        |
| F14 | 证据权重        | ◐  | 调用时写死 `cred=0.8, strength=1.0, bias=0.1`                  |
| F15 | logLR 表     | ◐  | 配置样例；剧本权重来自 `clue_pool` 文本                                |
| F16 | 归一化投票分布     | ✅  | `vote.py` softmax；`replay.py` 反事实                         |
| F17 | 矛盾检测        | ✅  | `contradiction.py` 归因事件 + 强度 + 下一轮优先抛出                  |
| F18 | 泄露强度 σ      | ✅  | `l4.leak_sigma()` 驱动投影噪声，并叠加 F01 张力                        |
| F19 | 表现态度        | ✅  | `l4.py` 用 `shown_attitude()` 生成 `shown_attitude` 投影              |
| F20 | 说谎收益        | ✅  | `lie.should_lie()` 接入 AI 意图分支                             |
| F21 | 谎言热度        | ✅  | `lie.update_from_events()`，被揭穿/矛盾时升级策略                    |
| F22 | 目标热度曲线      | ✅  | `T_total` 入 `game_state`，GM 策略与 `_gm_step` 共用（C3 已修）        |
| F23 | 实际热度与调控     | ◐  | 只实现「放线索 / 休整」两支                                           |
| F24 | 行为效用        | ✅  | `_choose_intent()`                                        |
| F25 | 温度与 softmax | ✅  | `_choose_intent()` / `vote.py` |
| F26 | 记忆检索        | ✅  | `memory.recall()`（编号漂移见 C8）    |
| F27 | AI 评分       | ✅  | `scoring.score_sessions` 五分量加权，缺证据分量留空            |
| F28 | 可解性         | ✅  | `solver.audit_script()`        |
| F29 | 证据打分        | ✅  | `normalize.py`                 |
| F30 | 派生能力        | ✅  | `derive.py`                    |

---

## 4. 待补任务（按优先级）

| ID  | 任务                                                                                          | 依据              | 验收口径                                                                         | 旧计划 |
| --- | ------------------------------------------------------------------------------------------- | --------------- | ---------------------------------------------------------------------------- | --- |
| G01 | ~~修 `T_total`~~ **已完成**：入 `game_state` / `@global` 快照，`gm.suggest_decision` 与 `_gm_step` 共用 | C3              | 第 1 轮目标 < 第 T 轮目标；热度过高能触发休整；分叉恢复后目标一致                                        | —   |
| G02 | ~~按可见性初始化信念图~~ **已完成**：取消全场全量线索，释放线索才补 `reveals_fact_ids`                                   | C2 / §5.1       | N×F 断言：角色只持有自己 `known_fact_ids` 与已公开事实；InfoGuard scope 与信念一致                 | —   |
| G03 | ~~谎言账本闭环~~ **已完成**：LieGain、创建/heat/策略、被相信与被揭穿双分支推理记录、Prompt/replay 可见                       | C4 / §6.3       | 一局内出现可追踪谎言；reasoning_log 有 created/believed/exposed/rejustified；replay 谎言图非空 | —   |
| G04 | ~~GM 事件注入库~~ **已完成**：7 类事件 + 多变量触发 + `gm inject` + 分叉注入 + retro 审计                          | §8.2            | 每类事件有触发变量、影响变量、可见性、可回归；分叉能复现；无 LLM 决定数值                                      | —   |
| G05 | ~~L4 表演投影 + G2 人格余弦护栏~~ **已完成**                                                             | C5 / §3.4 / R2  | 感知层只读 L4；L1/L3 真值不进他人 Prompt；越阈重生成并留审计                                       | —   |
| ✅ G06 | ~~幕/阶段状态机：AP、搜证、质询 token、私聊窗口、GM 注入节点、终幕~~ **已完成**：`phases.validate_transition` 禁止跳阶；`investigation` AP 与 `stage_gate` challenge token 事件化；GM `advance_stage/private_allowed` 消费为阶段/私聊窗口状态 | C6 / §8         | 阶段顺序不可跳；AP/token 消耗可审计；`advance_stage/private_allowed` 被消费                   | #31 |
| ✅ G07 | ~~双轨时间线 + `alibi_gap` + 语义级冲突（低误报口径）~~ **已完成**：`timeline.audit` 对齐 `timeline_true` 与角色证词，只在双端有时间且对齐时报倒挂；`alibi_gap` 数值化并抬高 `exposure_risk`；`memory.detect_conflict` 低误报判定改口/撤回/交代 | C7 / §7.3       | 角色证词可对齐真相；空洞有数值；只报真实倒挂                                                       | #31 |
| ✅ G08 | ~~多结局与个人目标评分（F27 + 玩家六维）~~ **已完成**：`scoring.py` 条件结局判定、显式目标判据结算、F27/玩家六维评分；纯文本目标不猜测；runtime 落公共结局 + 席位私有目标事件；replay 第 11 节与 retro 看板可见 | §14             | 结局按脚本条件文本触发；评分可从事件复算；lockedroom 5 指标不变                                         | #32 |
| ✅ G09 | ~~运行时剧本锁 R4~~ **已完成**：`script_locks.py` 只编译显式声明的锁，output 侧拦截 taboo、终幕审计 must_say/must_trigger，分叉继承同一套规则；`solver.is_unique_path()` 使 IR3/IR4 转正 | §1 / §3.2 / IPS IR3/IR4 | 未触发/被违反的锁在 audit 中标红；不可被分叉绕过；IR3 唯一路径降级、IR4 锁/核心目标降级可审计 | #125 |
| ✅ G10 | ~~情绪与阵营运行时接线~~ **已完成**：`emotion.py` 显式创伤触发 1.8 倍放大 + tau 延长 + PAD→离散情绪；`contradiction.py` 归因事件 + arousal+0.3 / suspicion+0.2 + 下一轮优先抛出；`faction.py` 滞回阈值、2 轮冷却与忠诚闸门 | F08/F09/F11/F17 | `contradiction_event` 有见证/对象/强度；阵营变更可审计且不再恒为 `None`；未声明的创伤/阵营保持空 | #126 |
| ✅ G11 | ~~记忆四层补齐~~ **已完成**：`memory.py` 语义记忆只取公开事实/显式规则与目标；每幕/终幕生成 3 条带来源事件、`weight_factor=2` 的反思；F26 检索同时命中情节/语义/反思 | §9.3 | 反思有来源事件、权重加倍；检索可同时命中三层；replay 第 15 节与 retro 看板可见 | #127 |
| ✅ G12 | ~~盲测 oracle + 5 局自对弈平衡冒烟~~ **已完成**：`oracle.py` 公共证据盲推嫌疑人（真相只进 audit_only 对照）、作者准入校验、固定 seed 5 局 scratch DB 冒烟；CLI `oracle check/smoke`，`audit-all` 带准入标记 | §11.3 / §14.3   | 5 局可复现（seed + 版本）；记录每局胜方/冤案/冷场率，抽样看趋势，不设统计区间硬门槛；不编造数据                | #33 |
| ✅ G13 | ~~交互驱动层~~ **已完成**：`driver.py` headless 逐轮 step、输入回调/JSON 文件、按持久化 round/resume、JSONL 事件流；CLI `drive status/step/run`；`run_session(finalize=False)` 只跑单轮 | §13.2 / #34     | 现有 CLI 行为不变；新增驱动可替换输入输出                                                      | #34 |
| ✅ G14 | ~~100 套存量质量分层~~ **已完成**：`script_quality.py` 五档 tier + 来源类型 + 缺口标注；派生 `corpus/quality_manifest.json`；CLI `quality summary/build`，`audit-all --by-tier` 分层汇总 | §15 / #35       | manifest 增 quality tier；不编造数据；只改派生清单不改来源                                     | #35 |
| ✅ G15 | ~~修正 F26 编号漂移~~ **已完成**：`memory.py` / `prompt_engine.py` Prompt 段与 CLI 帮助统一写 F26；F30 只保留在派生能力文档；测试锁定 | C8 | 记忆检索不再出现 F30；F30 派生能力不受影响 | #128 |
| G16 | 原书抽取流水线 / UGC / Web / TTS / 跨本元游戏（条件冻结：以客户端运行为开关）                                       | §11 / §15       | **条件冻结（2026-11-26 用户拍板）**：仅当决定做客户端运行时才启动；**不做客户端运行则不做这一部分**。当前排期只含 G06–G15，G16 不列入待办 | —   |

### IPS v1.0 行为调制层（用户 2026-11-26 追加）

原文逐字归档于 `docs/IPS_ORIGINAL_SPEC.md`；融合审计与逐段对照见 `docs/IPS_FUSION.md`。结论：**可融入**，作为行为调制层插入 `_choose_intent` 与生成之间，不新增第二套账本。下列任务与 G01–G16 共用编号序列。


| ID | 任务 | 依据 | 验收口径 | 前置 |
|---|---|---|---|---|
| ✅ G17 | ~~蓄能器 + 常态微扰 + 安全即兴库（P0）~~ **已完成**：`ips.py` 落 `accumulator`（ρ/θ/不应期/冲击明细）与 7 项安全库，`micro_perturb` 的 `delivery` 进事件但不进真相；玩家席位按 B3 例外 | IPS §4/§9/§7.5 | AI 席位每轮产出 delivery；派生 seed 可复现；126 项测试通过 | 无 |
| ✅ G18 | ~~越阈触发 + 三档幅度 + ImprovBudget + IR1/IR2/IR5（P1）~~ **已完成**：`resolve_bursts` 令牌竞争 + `suppressed_burst` + 三策略 aftermath；IR3/IR4 仍待 G09/solver | IPS §6/§8/§10 | 同轮多人越阈只放最高者；未放行者蓄能不清空；meso/macro 必有 ≥1 后效 | G17；IR4 需 G09、IR3 需 solver 唯一路径查询 |
| ✅ G19 | ~~面具梯度 + 阴影反转 + 双目标带通（P2）~~ **已完成**：`direction.py` 三候选带通，保真/对齐用 centered OCEAN 代理，ζ 缺失降级不编造 | IPS §5/§6 | 候选被拒记原因；ζ=None 时不反转；人格锚守恒 | G05 + B2 定案 |
| ✅ G20 | ~~余波三策略 + 记忆烙印 + 级联阻尼（P3）~~ **已完成**：`aftermath.py` 三策略后果复用 lie/memory 账本，imp 烙印 τ×3，漂移 L1 范数保险丝 0.08，级联 d≤2 降档 + 配额 | IPS §11/§12 | 策略∈{regret,rationalize,escalate}；级联 d≤2 且降档；漂移只审计 | G18 + B1 定案 |
| ✅ G21 | ~~导演拨盘 5 旋钮 + retro 即兴指标看板（P4）~~ **已完成**：`director.py` 五旋钮+五预设，retro 输出 10 项指标与目标区间 | IPS §14/§15 | 拨盘可复现；有效即兴率 30–60%、余波覆盖 100%、漂移 ≤0.08 | G17–G20；指标依赖 G08/G12 |
| ✅ G22 ★ | ~~急性越界态（疯批）~~ **已完成**：`breakout.py` 三态机 + 每局 token + `suppressed_burst` 前置 + 状态带通 + 退出代价；replay 单列 | 用户 2026-11-26 追加 | `s>3.2` 仅在 frenzy 态放行且记 `state`；记忆不隔离；IR1/IR2/R4/R5 不破；token 每局 ≤1；IR4 仍待 G09 | G17–G19；IR4 需 G09 |
| ✅ G23 ★ | ~~跨局长期体验记忆~~ **已完成**：`long_term_memory` 表 + `longterm.py` 3 天半衰期/再强化/局末结算/开局 L3 先验注入 + CLI `memory longterm` | 用户 2026-11-26 追加 | 跨局可查；衰退可标 `faded`；再交互复活；**L1 不变**；证据溯源 | 需稳定 `player_id`；可与 G17 并行 |
| ✅ G24 | ~~点火 Provocation~~ **已完成（并入 G18）**：`provoke` 意图 + 玩家 accuse/ally/显式 impact 注入目标 `s_k` + AI 互燃 | 用户 2026-11-26 追加（B3） | 玩家点火抬高目标 accumulator 且落库；玩家席位无 accumulator/delivery | G17 + G04 冲击通道 |
| ✅ G25 ★★ | ~~长期人格面（facet）~~ **已完成**：`facets.py` 连续面（记忆共享、行为权重重排）vs 分离面（beliefs/memory/lie_ledger 分桶 + 记忆断层）；CLI `facets register/switch/list`；Prompt 只见行为维度 | 用户 2026-11-26 追加（状态 ≠ 面） | 两族 `memory_scope` 可验证；分离面间不共享信念；切换有 `facet_switch`/`memory_gap`；L1 不变；玩家文本无诊断名 | G17/G19/G23；分离面需 InfoGuard 面过滤 |

> 边界已拍板（2026-11-26，详见 `IPS_FUSION.md` §3）：**B1** 基础人格依原文只读、不回写；漂移只进审计。**B2** ζ 缺证据即写 `None + missing_evidence` 并降级。**B3** 玩家靠自身情绪、不进 IPS；玩家与 AI 均可点火他人（→ G24）。
> 追加需求见 `IPS_FUSION.md` §4：越界态（G22，即兴不止于安全）与跨局长期记忆（G23，约 3 天记忆期 + 再强化）。

### 核心规则模块与私有边界（用户 2026-11-26 追加）

按「guide 提示词驱动变化、IMMS 控制并记忆人物数据」的分工，已固化四个核心模块（`profile` / `prompt_engine` / `variables` / `random_source`，见 `docs/CORE_MODULES.md`）。下列任务沿用同一编号序列。

| ID | 任务 | 依据 | 验收口径 | 前置 |
|---|---|---|---|---|
| G26 | ~~lie 私有边界~~ **已完成**：`lie_ledger` 每席位独立存储与维护；公开事件在可见性层裁剪 `lie_id/inner_intent/recalled/guard`，发言者与 GM 保留全量，落库不动以便复盘 | 用户 2026-11-26「lie 只能 agent 自己看见自己、自己维护」 | 他人席位读不到私有字段；自己的谎言与推理日志仍可自洽；replay/retro 全量审计不回归 | G03 |
| G27 | ~~guide 提示词库~~ **已完成**：`guides.py` + 版本化 `guide_rules` 表，`prompt_engine` 按 purpose 注入措辞；事实 id 与 `key=value` 双重清洗 | 用户分工「guide 驱动变化」 | guide 只改措辞不改事实/数值；有 CLI 管理入口；注入前后 claimed_facts 不变 | 核心模块已落地 |
| G28 | ~~日志/记忆统一读写入口~~ **已完成**：`journal.py` 收拢 state/event 读写；状态写入落 `state_change_audit`（before/after + reason + actor），事件读分「席位可见视图」与「全量审计视图」，分支克隆同步审计链 | 用户 2026-11-26「等等吧」 | 现有 CLI 行为不变；新入口可追溯、可复现 | G26 |
| G29 | ~~真凶专用栽赃系统~~ **已完成**：`frame.py` 只为真凶席位从公开事件/已揭示线索/自身怀疑计算他人破绽候选与可引用片段，agent 按私有 prompt 段自行措辞；引擎不编造事实 | 用户 2026-11-28「真凶专用栽赃系统…提示词驱动的伪代码也可以」 | 仅真凶席位可见；候选有依据；无内部 id/真相文本进 prompt；replay/retro 可审计 | G08/G10 |
| ✅ G30 | ~~规则闭环补漏~~ **已完成**：F06 信任不对称（β⁻×2.5、λ⁻>λ⁺）、F01 张力入决策温度与 L4 泄露 σ；`variables.situation_snapshot` 计算 §12.5 全部局势层变量；`degradation.audit` 覆盖 §14.3 九类风险并进 replay 第 16 节与 retro | §12.5 / §14.3 / F01 / F06 | F06 负向跌幅大于正向回补；张力调温/泄露有数值；局势层纯函数不暴露玩家；防退化按证据判 `ok/warn/no_data` | G05/G10 |

> **2026-11-29 补记**：以下 G31–G36 是旧审计（停在 `c6b107a` / 83 项测试快照）之后落地的能力，此前漏记于任务表。它们不改变 G01–G30 的状态，只补上「已做但没写进审计」的部分。

| ID | 任务 | 依据 | 验收口径 | 前置 |
|---|---|---|---|---|
| ✅ G31 | 人格两层模型：**底座**（`config/archetypes.json` 匿名原型卡，70%）+ **赋予**（剧本 `canon_evidence`，30%）开本复合；`evidence_seed` / `l1_extract` 保守补证据，文本槽 verbatim 去重复合；合成只进 session runtime + GM trace，不写 L1/YAML | 用户 2026-11-29「原始数据只读，赋予在开本时注入复合」 | 开本前后 L1 版本不变；引文逐字命中才写值；缺证据标 `insufficient_verbatim_quotes`；未知卡进 `gaps`；`base_only` 不再吸附锚点 | G05/F29 |
| ✅ G32 | OCEAN 风格种子：缺证据维度按 `session_id+seat_id` 抽五档种子，只供 `speech_style` 派生语气/句式/节奏；机制 OCEAN 保持证据/底座值 | 用户 2026-11-29「没有 ocean 的随机一套用于说话风格」 | 同场可复现、换场换席位重抽；4 席位 4 种语气；`ips` 阈值/事件序列不变；种子不写 L1/YAML、标 `seeded_not_evidence` | G31 |
| ✅ G33 | 外挂 YAML 权威信封：`scripts/*.yaml` 为权威源，DB `ontology_json` 降为镜像；`repo migrate/import/export/sync/validate/timeline` 统一入口；`export --latest-only` 防历史污染复活 | 审计 C1 边界内的存量治理 | YAML 与 DB 信封一致；`:memory:` 隔离；108 本 L1 回填；旧污染版本不被导出 | — |
| ✅ G34 | 只读 Engine 查询面：`engine manifest/query`，四档角色（gm/seat/qc/debrief）、批量 `--all` / `--views` / `--since-round` / `gaps`；GM-only `persona` 视图 | §13.2 API 在纯文本 CLI 下的等价替代 | 越权 `role_not_allowed`；席位视图过 InfoGuard；增量游标不误伤静态视图；缺证据标 `gaps` | G26/G33 |
| ✅ G35 | GM 按轮连续叙事 + 导演视角：真相只进 GM prompt 导演段；公开叙述经 `_public_narration()` 白名单；拉回只在「人类误导且 ≥2 席位跟随」时并入同一轮叙述 | §10.2 / 用户 2026-11-26 多轮纠正 | 真相/票数/数值/内部 id 不进公开事件；每轮一条叙述、不另起主持词；叙述必带案情锚点 | G05/G12 |
| ✅ G36 | 时间线只提升精确时钟锚点（`21:52` / `19点`）为 `timeline_true`；散文式相对时间标缺口 | 用户 2026-11-26「时间线是不是故事的障碍」 | 100 盒装本只有 10 本有真时钟，其余 90 本明确标缺口；求解器不再把背景修辞当倒挂 | G33 |
| ✅ G38 | 公开开场与逐轮设场：从 `plot_locks` / `characters[*].acts` 只读抽取幕目标，开本先讲背景与投票意义，每轮发言前出同一条场景叙述；目标只作 GM 底稿，叙述必须场景化、禁字段腔 | 用户 2026-11-29「开场没有背景、场景排在最后、六轮毫无目的」 | 幕次按轮均匀映射；揭示性后半句在进 prompt 前剔除；`ERR_GM_META_STYLE` 拦「目标：/第几幕」式输出；开场与设场事件都在席位发言前 | G35 |
| ✅ G39 | 投票口径由剧本公开问题决定（C03「到底来了几位、谁才是真身」/ O01「互投出一名 C 绩效、谁进末位淘汰」），不再写死「收束成指控」；公开角色名不再被 `hidden_truth_terms` 误当真相禁词 | 用户 2026-11-29「用词不人性化」「投票怎么能变成指控」「下次测试换一个故事」 | `public_question()` 从公开事实抽取投票问题；`ERR_GM_META_STYLE` 拦「收束成…指控/定罪」；换本 O01 六轮实测 8 条 GM 全部 `narrated`、报告无「指控」字样 | G35/G37/G38 |
| ✅ G40 | GM 口吻改从 `config/archetypes.json` 九张匿名原型卡按 session seed 抽一张、整场沿用，**不再从本场剧本席位抽**；开场梗概与席位发言篇幅放开（叙述 720/开场 1200 字、发言 360 字），并要求把场景、所见细节和判断讲完整；stage_gate deflect 文案不再单一 | 用户 2026-11-29「gm 的风格是从我给你那几个人格里选」「故事梗概和人员说话都太短」 | `archetype_voice_fp` 只读原型卡生成口吻指纹，边界明确"别在叙述里叫出这个名字、不当成在座的人"；`case_text` 不截断公开事实后半句；换本 C18《重名登记处》六轮实测 8 条 GM 全 `narrated`、平均叙述 329 字；全量 453 unittest 通过 | G39 |
| ✅ G41 | 投票后的复盘必须回答剧本的公开问题并给出推理闭环：从 `endings` / `clues` / `facts` 只读抽取答案链（经过、线索指向、结局、分支），非凶案本不再套用「死者／动手／手法」模板 | 用户 2026-11-30「六轮对话后仍没有完整逻辑，谁在冒名、名字为何值钱没有答案」 | `truth_chain.py` 不调 LLM、不编造，缺结局文本时显式留缺口；`gm_debrief` 按 `evaluation.has_murder` 分流，winner 双映射不漏内部 id；C18 复盘含 3 段经过 + 4 张线索卡 + 结局与分支；全量 459 unittest 通过 | G37/G39 |

### 执行顺序（2026-11-26 定；G17–G28 全部完成）

1. ~~**G27 guide 库**~~ — 已完成，四个核心模块可用。
2. ~~**G28 日志/记忆统一入口**~~ — 已完成，IPS 接入前先收拢读写边界。
3. ~~**G17 活人感**~~ — 已完成，蓄能器与 delivery 已入运行链路。
4. ~~**G18 → G24**~~ — 已完成越阈爆发、令牌池、余波与点火。
5. ~~**G05 L4 表演层**~~、~~**G19 方向引擎**~~、~~**G22 越界态**~~、~~**G20 余波闭环**~~ — 已完成投影护栏、带通选择、受控越界与后果结算。
6. ~~**G21 拨盘与指标看板**~~ — 已完成五旋钮、五预设与 10 项 retro 指标。
7. ~~**G23 跨局长期记忆**~~ — 已完成半衰期、再强化、先验注入与 CLI。
8. ~~**G25 长期人格面**~~ — 已完成连续面/分离面、记忆隔离与切换审计；IPS 融合链 G17–G25 全部完成。
9. ~~**G06/G07 时序门控与双轨时间线**~~ — 已完成阶段跳阶拒绝、AP/质询 token 审计、GM 阶段开关消费、真倒挂与 `alibi_gap`。
10. ~~**G08 多结局与个人目标评分**~~ — 已完成条件结局、显式目标判据、F27 与玩家六维评分；未给判据的纯文本目标记 `unscored`，不按措辞猜。
11. ~~**G12 盲测 oracle 与自动验收**~~ — 已完成公共证据盲推、作者准入与 5 局可复现冒烟，`audit-all` 带准入标记。
12. ~~**G13 交互驱动层**~~ — 已完成 headless 逐轮驱动、resume 与事件流，不引入 Web UI。
13. ~~**G14 剧本质量分层**~~ — 已完成五档质量标签、来源类型、缺口标注与派生清单；100 套盒装本标 `explicit_partial`、6 套显式真凶本标 `explicit_full`，不补造缺失字段。
14. ~~**G09 剧本锁 R4**~~ — 已完成显式锁编译、输出侧硬拦截、终幕红标与分叉继承；IR3/IR4 由此转正。
15. ~~**G10 情绪与阵营接线**~~ — 已完成创伤触发器、矛盾事件归因与数值、PAD→离散情绪、阵营滞回/冷却/忠诚闸门。
16. ~~**G29 真凶栽赃系统**~~ — 已完成破绽候选评分、可引用事实片段、真凶私有 prompt 块与 GM 审计；自然语言栽赃由 agent 生成，引擎不写假事实。
17. ~~**G11 语义与反思记忆**~~、~~**G15 F26 编号修正**~~ — 已完成四层记忆补齐与编号锁定。
18. ~~**G30 规则闭环补漏**~~ — 已完成 F01/F06 接线、局势层变量与 §14.3 防退化自动检测；同时修正公式矩阵中 10 项「已做但标错」的状态。**G16 条件冻结**——若不做客户端运行则不做这一部分（用户 2026-11-26 定案，见 C1）。解冻条件只有一个：决定做客户端运行。

> 旧计划 #31–#35 已完成（G06/G07/G08/G12/G13/G14）；本表把它们映射到具体可执行项，不新增第二套编号。

### 仍未覆盖的设定项（当前不做，不是遗漏）

| 项 | 状态 | 不做的理由 |
|---|---|---|
| `truth_graph` 结构化 `(s,p,o,t,visibility)` 三元组 | 未建模 | 现有脚本只提供字符串事实；从文本反推三元组等于编造，违反「缺证据不编造」。待作者显式提供结构化真相再接。 |
| 线索 `forgeable/decay_rounds/chain` 属性 | 未建模 | 存量本无这些字段；补造会改变可解性与平衡，需作者显式声明。 |
| 小模型事件分类层替代 `act_type` 固定映射 | 未做 | 当前确定性评价可复算、可审计；引入分类模型会把数值裁决交给 LLM，违反「数值归公式」。 |
| L0 `meta_bias` 与 60+ 参数可编辑配置表 | 未做 | 只在原始设定中列举，缺具体取值与证据；做成配置表需要用户给定参数来源。 |
| HTTP/WebSocket API、Web UI、UGC、TTS、原书抽取 | 条件冻结 | 属 G16，用户 2026-11-26 定案：不做客户端运行则整体不做。 |

---

## 6. 审计自身缺口（2026-11-29 复核补记）

上一节列的是**按既定边界主动不做**的设定项；本节列的是**旧审计漏掉、应当如实登记**的设定项与实现差距。G16 仍冻结，本节不解锁任何冻结项。

| 原始设定条目 | 复核结论 | 处理 |
|---|---|---|
| §3.5 属性五元组 `key/value/layer/visibility/confidence/evidence/volatility/decay/updated_at_round/locked` | `normalize.envelope` 落库 8 项（含 `confidence`/`evidence`/`locked`/`updated_at_round`），但 `volatility` 与 `decay` 从未写入信封；`SCHEMA.md` 把它们列为「可选」，运行时不消费 | 部分实现，已写入 §1 对照表。补齐需作者显式给出易变性与衰减参数，否则违反「缺证据不编造」 |
| §7.2 线索三性（指向性非零 `log_lr`、关键结论 ≥2 独立路径、≥30% 可伪） | `logLR` 权重与 `solver` 双路径校验已有；`forgeable` 比率只是设定目标，存量本无该字段，无法验证 ≥30% | 前两性已落地，第三性未建模；不补造属性 |
| §8.2 `ap_penalty` / `clue_decay_multiplier` 事件效果 | `events.py` 写入 `game_state`，但搜证 AP 流程与线索衰减流程没有读取方——事件有账、效果不生效 | 真实尾巴（非冻结）。影响：停电的「AP−2」与天气的「线索衰减×2」目前只记审计不改玩法；需接 `phases` / 搜证计算 |
| §10.3 防冷场与扶弱（沉默 >2 轮点名、被围攻非凶手注入救援线索、僵局强制矛盾事件） | 代码里没有 `silence_rounds` / `n_accuse_target` 的消费者；`formulas.BETA_MATRIX` 有 `rescue` 事件影响系数但无触发逻辑；GM 注入库有 7 类事件但未含这三条 | 真实缺口（非冻结）。当前靠 GM 策略与 `contradiction` 兜底，不是设定里的硬触发 |
| §13.4 事件评价 Prompt（LLM 只分类/归因，不算数值） | 未走 LLM Prompt；`runtime._appraise` 按 `act_type` 固定映射 η 与归因，可复算可审计 | 主动不做，已在「当前不做」表登记；口径是数值归公式 |
| §15.3 扩展清单（可解释推理教练、对抗训练、导演模式、赛季化 Meta-Persona、语音情绪层） | `director` 五旋钮部分覆盖导演模式；跨局长期记忆（G23）≠赛季化 Meta-Persona；其余三项无实现 | 除导演拨盘外均属 G16 冻结或未做；不写入「已完成」 |
| §14.2 谎言全景图与反事实推演 | replay/retro 已有投票、时间线、分支审计与谎言计数；未做独立的「谎言全景图」可视化与「若第 3 轮相信他」的反事实叙述 | 部分实现：事件级数据齐全、展示层未做；不编造未记录的反事实 |
| 属性信封的 `volatility` / `decay` | 见上，落库缺字段 | 与 §3.5 合并登记，不重复计数 |

> 小结：G16 不动的前提下，**真正可排期的尾巴只有两条**——§8.2 事件效果消费、§10.3 防冷场扶弱。其余要么主动不做（数值归公式 / 缺证据不编造），要么属冻结范围。本次只登记、不实现；是否排期由用户决定。

---

## 5. 执行约束（不可退让）

1. **数值归公式，语言归模型，真相归引擎**：任何新事件只能由规则/阈值触发，LLM 不做数值裁决。
2. **缺证据不编造**：`value=None + missing_evidence`；补全只用来源已有证据。
3. **可回放**：所有新状态入 `game_events` / `attribute_events` / 快照；分叉能确定性复原。
4. **信息隔离**：新增线索/事件必须同步 InfoGuard 的 detector 与 context guard 两侧豁免。
5. **不依赖 `refer/`**：语料自持在 `corpus/`。
6. **回归基线**：每加一项补对应 unittest；419 项既有测试不得回归（2026-11-29 快照；原 83 项为旧基线）。
