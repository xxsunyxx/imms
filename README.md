# IMMS v1.0

用户给一份现成剧本 → 系统解析、归一化、为角色装配虚拟人格与行为算子 → 开局跑通纯文本对局并复盘。系统不创作剧本。

当前范围冻结为「现成剧本装配 + 纯文本对局」。**G16（原书抽取流水线 / UGC / Web / TTS / 跨本元游戏）条件冻结：若不做客户端运行，则这一部分整体不做**；解冻的唯一前置是决定做客户端运行。原始设定全文见 `docs/ORIGINAL_SPEC.md`，逐章对照与缺口见 `docs/GAP_AUDIT.md`。

---

## 一、虚拟角色：从来源数据到会说话的人

这是系统的核心链路。一句话概括：**从公开人物采出匿名原型卡作底座，从剧本采出角色自己的行为证据作赋予，开本时把两层复合成一个"这一局的角色"，再叠上模拟人性的行为算子，最后才由 agent 用自然语言说出来。** 全程"数值归公式、语言归模型、真相归引擎"。

```
采集（来源证据） → 归一化（五档锚点/缺证留空） → 调用（开本 cast + 70/30 复合）
                 → 算子叠加（IPS 蓄能/爆发/越界/人格面、L4 投影、谎言、记忆、风格）
                 → agent 按私有 prompt 说出的话（不含真相/票数/内部 id）
```

### 1. 采集：数据从哪来，绝不凭空造

人设来源严格分两类，互不污染：

| 层 | 数据 | 位置 | 谁写 | 原则 |
|---|---|---|---|---|
| **底座 70%**：匿名原型卡 | 从公开人物资料数字化的 OCEAN / values / skill_set / 习惯用语，换成随机姓名，不保留来源角色名、作品名、剧情事实 | `config/archetypes.json`（权威，九张卡）、`config/anchors.json`（五档锚点） | 预先写死、只读 | 每条量化特质由两条公开行为摘要锚定；无证据的键保持 null |
| **赋予 30%**：剧本角色证据 | 角色自己的 `canon_evidence`（带逐字引文的锚点打分）、`personality` / `speaking_style` / `lexicon` 文本槽、`public_identity`（L2） | 剧本 YAML `scripts/*.yaml` → DB `persona_l1` | 归一化 / `persona-evidence` / `persona-seed` | 引文必须逐字命中角色字段；缺证据一律 `null + missing_evidence`，不打分、不编造 |

- **原文 → 文本证据（赋予层）**：`evidence_seed.py` + `config/evidence_rules.json` 按显式规则词典从角色公开文字字段切出行为片段，每键至少两条独立引文才提案；`l1_extract.py` 再校验引文逐字命中、键与锚点合法、不含内部 id / `logLR` / 诊断标签，通过后写新 L1 版本。`personality` / `speaking_style` / `lexicon` 按剧本 verbatim 入文本槽，不打分。见 `docs/NORMALIZATION.md`。
- **各类来源 → 可归一化剧本**：`ingest detect → admit → skeleton → canonical` 统一管线接收 YAML / 盒装本 Markdown / RolePlayingGame JSON / 旧式分段文本；LLM 只在固定槽位摘要，越界内容丢弃，不生成人物、时间、事实或数值。需要鼠标搜证或图片认物的本子直接 SKIP。见 `docs/INGEST.md`、`docs/REGISTRY.md`。
- **底座不入角色卡**：`archetypes.build_persona_doc` 的 `identity.*` 属性不进人格视图，卡名永远不会进 agent prompt；底座只从配置文件读取，`imms.db` 与 `corpus.db` 行为一致。

```bash
uv run imms ingest detect --path <任意来源>
uv run imms ingest convert --path <来源> --llm template --out ontology.json
uv run imms --db imms.db persona-evidence --script-id C01 --file evidence.json   # agent 提案带引文证据，校验后写 L1
uv run imms --db imms.db persona-seed --script-id C01                            # 保守规则从原文补证据（缺证不补）
```

### 2. 归一化：把行为变成可计算的五档值

`normalize.py` 按 F29 把带引文的 `canon_evidence` 吸附到五档锚点 `0.1 / 0.3 / 0.5 / 0.7 / 0.9`；数字是写死规则的产物，不是 LLM 打分。`profile.py` 是唯一读取入口：无证据的键 `value=None + missing_evidence`，派生能力（观察/推理/欺骗/冲动控制/社交杠杆/leak_sigma）由 `derive.py` 从已有值算出，不落库。L1 用 SQLite 触发器硬拦 UPDATE/DELETE，append-only。

**独立行为句 ≠ 角色台词**：判据是"剧本有没有写出可归因于该角色的行为倾向片段"，动作、选择、他人评价、身份交代都算；`evidence_seed` 当前只扫 `role / public_identity / stance / goals / intro`，`acts` / `secret` / `personality` 虽在校验白名单但 proposer 未纳入——靠事件暗示、没有显式行为词写出的性格会标 `insufficient_verbatim_quotes`，这是提取器能力边界，不是两层模型要求必须有台词。

```bash
uv run imms --db imms.db parse --script examples/scripts/snow-night-villa.yaml
uv run imms --db imms.db normalize --script-id snow-night-villa
uv run imms --db imms.db persona show --script-id snow-night-villa --char lin_wanqiu
uv run imms --db imms.db persona-restore --script-id C01     # 重建纯证据赋予层，修复旧 cast 污染
```

### 3. 调用：开本时复合，只进本场运行时

`assemble` 用 `session_id` 作确定性 seed 自动生成"哪个席位借哪张卡"的 cast 计划（`persona-cast --persist` 只用于显式覆盖）；`persona_blend.compose()` 在 `init_runtime` 时执行：

- **数值键**：底座与赋予都有值 → `0.7×base + 0.3×assigned` 后吸附五档；只有底座 → 保持卡库原值（`base_only`，不二次吸附）；只有赋予 → 用赋予值。
- **文本槽**：剧本 verbatim 在前、卡的习惯用语在后，去重拼接；不生成新形容词、不加权。
- **复合结果只写本场 `session.runtime` 与 GM 侧 `persona_blend_trace`**，绝不回写 L1 / YAML，两层源库始终干净。席位姓名始终是剧本角色名。
- GM 可用 `engine query --as gm --views persona --session <sid>` 看每键 base/assigned/result；席位访问返回 `role_not_allowed`。未知卡进 `trace.gaps`，不静默降级。

```bash
uv run imms --db imms.db assemble --script-id C01 --human c01_r01
uv run imms --db imms.db persona-cast --script-id C01 --dry-run                   # 可选：预览默认映射
uv run imms engine manifest --as gm
uv run imms engine query --as gm --views persona,situation,gaps --session <sid> --since-round 3
```

### 4. 算子叠加：让复合后的人格像活人

复合值是"这个人是谁"，下面这些算子决定"这一刻他怎么做、怎么说"。全部确定性、可回放；agent 只写自然语言，不碰数值。

| 算子 | 模块 | 作用 | 边界 |
|---|---|---|---|
| **OCEAN 风格种子** | `persona_blend.seeded_ocean()` + `speech_style` | 赋予层缺 OCEAN 时按 `session_id+seat_id` 抽一套五档种子，与底座 70/30 加权后**只**派生语气/句式/节奏；同场稳定、换场换席位重抽 | 种子只进 `style_ocean`，标 `seeded_not_evidence` / `speech_style_only`；`state["l1"]` 的机制 OCEAN 不变（`ips` 阈值与 `nu()` 读它），`values.*`/health/技能/文本槽不随机，不写 L1/YAML；`compose(variants=False)` 可关 |
| **说话风格** | `speech_style` | 80% 锚点 / 20% 受控漂移，逐轮漂移入账；`style_compiler` 在 LLM 路径把关键词编译成连贯风格指令并逐字/数值校验；`performance_guide` 零 LLM 映射本轮意图/怀疑/情绪为表演指引 | 只改措辞不改事实与数值，见 `docs/SPEECH_STYLE.md` |
| **IPS 行为调制** | `ips.py` / `direction.py` / `breakout.py` / `aftermath.py` | 蓄能器 + 确定性 `delivery`；越阈经 Kairos 与 `ImprovBudget` 令牌竞争，同轮只放一位爆发；三档幅度 + 后悔/圆场/加码余波；急性越界态（疯批）三态机 + 每局 token | 玩家可 `provoke`/`accuse`/`ally` 点火，但玩家席位不进 IPS；即兴只标 `unverified_claim`，不改真相 |
| **L4 表演投影 + 人格护栏** | `l4.py` | `shown_attitude` 生成对外可见态度，F18 泄露 σ 由 arousal/stress/acting_skill 驱动；余弦相似度 < 0.72 触发重注入并留审计 | 其他席位只看到 L4，看不到 L1/L3 真值；"看走眼"由此发生 |
| **关系 / 情绪 / 阵营** | `formulas.py` / `emotion.py` / `faction.py` | F01–F11：信任负向 β×2.5 且 λ⁻>λ⁺（跌得快回得慢）、创伤 1.8×、PAD→离散情绪、阵营 0.70/0.50 滞回 + 2 轮冷却 + 忠诚闸门 | 未声明的 trauma/faction 保持空，不编造 |
| **怀疑 / 记忆 / 谎言** | `vote.py` / `memory.py` / `lie.py` | log-odds + sigmoid 怀疑；F26 四层记忆（情节/语义/反思/工作）召回；F20 说谎决策 + heat + 账本，被相信/被揭穿都写自洽记录 | `lie_ledger` 严格私有：他人只见裁剪视图；记忆只召回已有事实，不生成新事实 |
| **长期人格面 / 跨局记忆** | `facets.py` / `longterm.py` | 连续面共享记忆，分离面分桶信念与记忆（记忆断层）；跨局体验 3 天半衰期、再交互复活、局末结算 | 切换留 `facet_switch`/`memory_gap` 审计；L1 不变；玩家文本无诊断名 |
| **真凶栽赃** | `frame.py` | 只给真凶席位算他人破绽候选与可引用已知片段，agent 自己措辞 | 引擎不写假事实、不塞真相/internal id；`frame_guidance` 仅真凶 + GM 可见 |

一句话记住边界：**随机只发生在风格层，机制值只由证据和公式决定；agent 只被赋予私有 prompt 与规则，不获得改写数值或真相的能力。**

---

## 二、安装与端到端示例

```bash
uv sync
```

```bash
uv run imms --db imms.db parse --script examples/scripts/snow-night-villa.yaml
uv run imms --db imms.db normalize --script-id snow-night-villa
uv run imms --db imms.db assemble --script-id snow-night-villa --human lin_wanqiu
uv run imms --db imms.db persona show --script-id snow-night-villa --char lin_wanqiu
uv run imms --db imms.db derive --script-id snow-night-villa --char lin_wanqiu --key observation
uv run imms --db imms.db compare --script-id snow-night-villa --a lin_wanqiu --b zhou_muchen
uv run imms --db imms.db assigned set --session snow-night-villa-s001 --char lin_wanqiu --key public_identity --value '"山庄管家"' --reason '第二幕身份揭示' --round 2
uv run imms --db imms.db emergent set --session snow-night-villa-s001 --char lin_wanqiu --key trust --target gu_chengye --value -0.2 --reason '谎言被戳穿' --round 3
uv run imms --db imms.db audit --session snow-night-villa-s001 --char lin_wanqiu
uv run imms --db imms.db play --session snow-night-villa-s001 --rounds 2 --scripted examples/scripts/user_script.json --seed 42
uv run imms --db imms.db private open --session snow-night-villa-s001 --round 3 --seats human:lin_wanqiu,ai:gu_chengye
uv run imms --db imms.db private say --session snow-night-villa-s001 --room snow-night-villa-s001-p001 --actor human:lin_wanqiu --to ai:gu_chengye --utterance "我听到书房里有争执。"
uv run imms --db imms.db private close --session snow-night-villa-s001 --room snow-night-villa-s001-p001
uv run imms --db imms.db infoguard scopes --session snow-night-villa-s001
uv run imms --db imms.db infoguard check --session snow-night-villa-s001 --char gu_chengye --text "死者死于过量胰岛素注射"
uv run imms --db imms.db replay --session snow-night-villa-s001 --out replay.md
uv run imms --db imms.db branch fork --session snow-night-villa-s001 --at-round 2 --override-round 2 --override-utterance "我承认偷看过遗嘱" --out branch_report.json

# 剧本准入 / 可解性审计
uv run imms --db imms.db audit-script --script-id snow-night-villa --out audit.json
uv run imms --db imms.db audit-all --out audit_all.json

# GM 决策核：策略 → 分支树 → 叙事 diff → 合并/回滚
uv run imms --db imms.db gm decide --session snow-night-villa-s001 --round 2 --policy adaptive
uv run imms --db imms.db gm branch --session snow-night-villa-s001 --at-round 2 --label "改口" --override-round 2 --override-utterance "我只相信自己" --policy information
uv run imms --db imms.db gm tree --session snow-night-villa-s001
uv run imms --db imms.db gm diff --branch snow-night-villa-s001-gm001
uv run imms --db imms.db gm merge --branch snow-night-villa-s001-gm001 --rationale "反事实基准"

# 复盘回溯评估（5 指标 + 决策时点复核 + 分支对照）
uv run imms --db imms.db retro --session snow-night-villa-s001 --out retro.json --markdown retro.md
uv run imms --db imms.db replay --session snow-night-villa-s001 --with-eval --out full_replay.md

# 盲测 oracle / 作者准入 / 5 局固定 seed 冒烟
uv run imms --db imms.db oracle check --session snow-night-villa-s001 --out oracle.json
uv run imms --db imms.db oracle smoke --script-id snow-night-villa --games 5 --rounds 2 --out smoke.json

# headless 逐轮驱动（会话可恢复，事件流为 JSONL）
uv run imms --db imms.db drive status --session snow-night-villa-s001
uv run imms --db imms.db drive step --session snow-night-villa-s001 --rounds 3 --utterance "我只说公开信息" --out events.jsonl
uv run imms --db imms.db drive run --session snow-night-villa-s001 --inputs inputs.json --phases --out events.jsonl

# 剧本质量分层（派生清单，不改来源）
uv run imms --db imms.db quality summary
uv run imms --db imms.db audit-all --by-tier
uv run imms --db imms.db quality build --out corpus/quality_manifest.json
```

LLM 台词（可选）：设 `IMMS_LLM_URL` / `IMMS_LLM_MODEL` 后 `play --llm auto`；未配置时用离线模板。LLM 写台词并可提案意图/对象（白名单校验后生效），不碰数值、事实声明与谎言账本。

---

## 三、对局机制

**记忆与承诺**：每个席位维护听众账本、承诺状态机（`stated → revised/confessed/weakened → retracted`）与 F26 召回评分。新供述与旧供述共享事实且出现否定/改口/撤回时，写 GM-only `statement_conflict`；双轨时间线只在证词与真相同步倒挂时报警，用 `alibi_gap` 抬高暴露风险。见 `docs/MEMORY.md`。

**谎言与事件注入**：F20 决定说谎，heat>0.8 时发言前强制重新自圆其说，Prompt 与复盘可追溯。GM 事件注入 7 类外部扰动由局势变量确定性触发，写入 `game_events` / `attribute_events` 并进 replay 审计。见 `docs/EVENTS.md`。

```bash
uv run imms --db imms.db gm inject --session S --round 2 --dry-run
uv run imms --db imms.db gm inject --session S --round 2 --event blackout
uv run imms --db imms.db gm branch --session S --at-round 2 --inject-event blackout
uv run imms --db imms.db memory show --session snow-night-villa-s001 --seat ai:gu_chengye --cue "书房 争吵"
uv run imms --db imms.db memory commitments --session snow-night-villa-s001 --seat human:lin_wanqiu
```

**投票与结局**：投票支持弃票/自我投票拦截、非法目标处理、证据平票裁决、1–5 轮复投改票、AI `argmax`/`persona` 策略与完整票据账本（`docs/VOTE.md`）。`scoring.py` 从事件溯源复算条件结局、F27 五项 AI 评分与玩家六维评分；只有脚本给出 `check` 判据的目标才判完成，纯文本目标记 `unscored`，不按措辞猜。

**盲测与准入**：`oracle` 只从公开线索推导嫌疑人，真相仅在 `audit_only` 段事后对照；`audit-all` 附作者准入门禁；`oracle smoke` 固定 seed 跑 5 局并记录胜方/冤案/冷场率，小样本只报观察值，不设统计硬门槛。

**GM 叙事与阶段**：`phases.py` 六状态机（`play --phased`）；`gm_narrator` 按轮连续叙述且必带案情锚点，GM 真相只在导演视角段；拉回只在"人类误导且至少两名席位跟随"时并入同一轮叙述。搜证与私聊进第一轮，replay 三段式（实录 → 主持复盘 → 审计明细）。见 `docs/GM.md`、`docs/RUNTIME.md`、`docs/JUBENSHA_RULES_AND_GM_PLAN.md`。

**剧本锁与护栏**：`script_locks.py` 只编译显式声明的锁，`must_say` / `must_trigger` 终幕审计、`taboo` 输出侧硬拦截，分叉继承同一规则；`solver.is_unique_path()` 让 IR3/IR4 转正。InfoGuard 在 detector 与 context guard 两侧同步豁免，AI 台词按其可见性裁剪，人类玩家说什么都合法、超知内容只在别人感知时包成传闻。见 `docs/INFOGUARD.md`。

**局势层与防退化**：`variables.situation_snapshot()` 纯函数算 8 项局势变量（GM 专用，不进玩家 prompt）；F01 张力抬高决策温度与泄露 σ；`degradation.audit()` 覆盖原设定 §14.3 九类风险并给 `ok`/`warn`/`no_data`，无数据不冒充通过。

```bash
uv run imms --db imms.db vote run --session snow-night-villa-s001 --scripted vote_script.json
uv run imms --db imms.db vote replay --session snow-night-villa-s001
uv run imms --db imms.db director --session S --preset shakaiha --set improv_gain=1.5
uv run imms --db imms.db facets register --session S --seat ai:xxx --facet f1 --kind continuous --dim goal_fixation=0.7
uv run imms --db imms.db memory longterm --session S
```

---

## 四、剧本仓库与管理

**外挂 YAML 信封**：`scripts/` 下一本一个 YAML 信封，字段与 DB 表一一对应；YAML 是权威源，DB `ontology_json` 只作过渡镜像。统一入口 `imms repo`。时间线补建只认精确时钟锚点（`21:52`、`19点`），散文式相对时间与幕结构不进 `timeline_true`——它们会让求解器倒挂检测和 GM 客观叙述把背景修辞当事件。100 套盒装本中只有 10 套有真时钟，其余 90 套标缺口。见 `docs/SCRIPT_REPO.md`。

```bash
uv run imms repo path
uv run imms --db imms.db repo migrate --from-db corpus.db
uv run imms repo export --script-id C01 --latest-only
uv run imms repo import --file scripts/C01.yaml
uv run imms repo validate --script-id C01
uv run imms repo sync --script-id C01
uv run imms repo timeline --all --dry-run
uv run imms --db imms.db script list --status normalized
uv run imms --db imms.db script promote --script-id rpg_last_train --status ready --notes "audit passed"
```

**摄入与生命周期**：每个本子有 staged → normalized → ready → archived（或 rejected）状态、按版本追加的骨架与事件日志；`parse` / `import-corpus` 自动登记。见 `docs/INGEST.md`、`docs/REGISTRY.md`。

**质量分层**：`script_quality.py` 按已存字段分五档（`explicit_full` / `explicit_partial` / `explicit_minimal` / `narrative_only` / `insufficient`），只写派生清单不改来源。当前存量：100 套盒装本 `explicit_partial`，6 套显式真凶本 `explicit_full`。见 `README.md` 本节与 `docs/GAP_AUDIT.md` G14。

真实剧本见 `examples/scripts/*.yaml`（取自 lockedroom-ai）。结构：`facts`（`id/visibility/core/content/keywords`）、`characters`（含 `known_fact_ids/goals/timeline/speaking_style`）、`clues`（`reveals_fact_ids/stage`）、`evaluation`（`killer_id/motive_fact_id/required_fact_ids`）。旧 markdown 分节格式仍兼容，新剧本优先 yaml。

---

## 五、Agent 可调用的 Engine CLI

引擎分两种注入方式：每轮必用的（情绪、谎言、记忆召回、风格、栽赃指引、真相尾部段）在进程内直接装配进 prompt；不适合塞 prompt 的（局势、时间线、结局判据、硬锁、阵营、质检、退化巡检、复盘、措辞指引库、人格复合轨迹）走统一只读 CLI 查询面。`engine manifest --as <role>` 按角色过滤后可直接贴进 agent prompt，`engine query --as <role> --views a,b --session <sid>` 批量拉取。四档角色 `gm` / `seat:<id>` / `qc` / `debrief`，越权返回 `role_not_allowed`；席位视图经 InfoGuard 清洗，真凶栽赃指引只对真凶本人开放。缺证据一律标 `gaps`，不猜值。见 `docs/ENGINE_CLI.md`。

所有会话状态与事件读写统一走 `journal.py`：`game_state` 每次写入落 `state_change_audit`（改前/改后 + reason + actor），事件读分席位可见视图与全量审计视图，分叉时审计链一并克隆。`imms core journal --session <id> --round N [--seat X | --full] [--audit]` 可复查。见 `docs/MEMORY.md`。

核心规则模块与分工：**guide 提示词驱动变化，IMMS 控制和记忆人物数据**。`profile` / `prompt_engine` / `speech_style` / `variables` / `random_source` / `guides` 六个模块把规则固化进 `src/imms/`；guide 只改措辞不改事实/数值，有版本化提示词库与 CLI 管理入口。见 `docs/CORE_MODULES.md`、`docs/SPEECH_STYLE.md`。

---

## 六、测试与文档

```bash
uv run python -m unittest discover -s tests    # 419 项，全绿
```

- `docs/ORIGINAL_SPEC.md` — 用户提供的 IMMS v1.0 原始设定（逐字归档）
- `docs/GAP_AUDIT.md` — 原始设定 vs 现状：冲突、公式落地矩阵与待补任务（G01–G15/G17–G30 已完成；G16 条件冻结；未覆盖项单列理由）
- `docs/NORMALIZATION.md` — 归一化规则、两层人格与文本槽复合
- `docs/SCHEMA.md` / `docs/STORAGE.md` — 属性信封与标准键 / SQLite 表与只读约束
- `docs/ASSEMBLY.md` / `docs/RUNTIME.md` — 建局装配 / 对局引擎与回合循环
- `docs/FORMULAS.md` — F01–F30 公式登记
- `docs/INFOGUARD.md` / `docs/CORE_MODULES.md` / `docs/SPEECH_STYLE.md` — 信息边界 / 核心规则模块 / 说话风格算子
- `docs/IPS_ORIGINAL_SPEC.md` / `docs/IPS_FUSION.md` — IPS 原文与融合审计（越界态、长期人格面、跨局记忆，G17–G25）
- `docs/MEMORY.md` / `docs/EVENTS.md` / `docs/GM.md` / `docs/RETRO.md` / `docs/VOTE.md` / `docs/SOLVER.md` — 记忆与承诺 / 事件注入 / GM 决策 / 复盘 / 投票 / 可解性
- `docs/INGEST.md` / `docs/REGISTRY.md` / `docs/SCRIPT_REPO.md` — 统一摄入 / 剧本生命周期 / 外挂 YAML 信封
- `docs/JUBENSHA_RULES_AND_GM_PLAN.md` — 剧本杀玩法与 DM 职责调研（带来源）及 GM 工作安排
- `docs/ENGINE_CLI.md` — agent 只读查询面：角色可见性矩阵、批量/增量查询、缺口语义与审计边界

---

## 已踩过的坑

按主题归并，只留仍在生效的硬约束；一次性 bug 的完整经过见 `commit.log`。

**人格两层与随机边界**
- 底座是写死的匿名原型卡（70%），赋予是剧本证据（30%）；合成只在开本发生、只进本场 runtime，绝不写 L1 / YAML。
- `base_only` 不得把卡库 0.4 二次吸附成 0.5；只有两侧都有值才做 70/30 加权后 snap。
- OCEAN 有两个消费方：`ips.new_accumulator` / `nu()` 用 OCEAN.N/C 算机制阈值，`speech_style` 用它派生语气。风格种子只能进 `style_ocean`，写进 `state["l1"]` 会拉低 theta、误触发 breakout、改变游戏事件序列。
- `revealed_clues` 落库是展示串，比较前必须经 `gm_direction.revealed_ids()` 归一化。

**信息边界**
- L1 只读用 SQLite 触发器硬拦，不能只靠 CLI 判断。
- `claimed_facts` 白名单过滤、`act_type` 由引擎裁决；LLM 可提案 intent / target，但必须经白名单校验，且在护栏之前生效，护栏仍可把它改回 `deflect`。
- 展示文本统一过 `infoguard.display_text()`（id 前缀与 `|logLR:` 权重），白名单仍用原始键；线索公开要在 detector 与 context guard 两侧同步 `exempt_fact`。
- AI 台词由 InfoGuard 裁剪，人类玩家说什么都合法，超知内容只在别人感知时包成传闻。席位、GM 与报告一律用剧本角色姓名；选角只给公开人设，内部 id 不进 prompt。

**确定性与数值**
- 派生值读取时算不落库；归一化只取五档锚点；F26 是记忆检索，F30 是派生能力，编号不混用。
- 平票不能用 `max()`（依赖字典插入顺序），要由证据分数或显式规则裁决；`majority_stop=false` 是投满轮次，不是提前 break。
- 动机指认必须显式提供，不能把「投中凶手」自动算成「动机正确」；分叉 `solvable` 只校验投票机制，不拿玩家是否破案当指标。
- 线索权重直接 f-string 拼接，不能用 `"|".join(单字符串)`；求解器的 `clue_weights_parseable` 会抓这种退化。

**时序与状态**
- 私聊与圆桌共用全局自增 `seq`；记忆账本按 `seq` 去重，否则每轮重读事件会重复评价与召回。
- 分叉落在轮末快照边界（第 k 轮 = 恢复第 k−1 轮末），不能从事件日志现推状态；分叉后校验数值域、信息隔离与可解性。
- 时间线无时间戳只是 warning，只有真实倒挂才阻断可解性；judge 解析失败按 `confirmed` 处理，不能失败即放行。

**摄入与剧本**
- 骨架先于归一化，LLM 只做槽内摘要；原文没有的句子一律丢弃，补不出的逻辑缺口标缺口，不编造时间与事实。
- 依赖 `refer/` 的来源必须在目录消失前转成自持 `corpus/`；需要鼠标、实景或图片认物的本子直接 SKIP。
- manifest 每次 upsert 后重算（不同 SKIP 文件可能哈希相同）；结构化本子 `admit` 之后才调下游 parser，否则门禁原因会被解析异常盖掉。
