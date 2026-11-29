# IMMS v0.1

用户给一份现成剧本 → 系统解析、归一化、装配 GM + N−1 角色 agent + 1 用户席位并开局。系统不创作剧本。

## 原始设定与差距

用户提供的 IMMS v1.0 全文逐字存于 `docs/ORIGINAL_SPEC.md`；与现有实现的冲突、公式落地情况和待补任务见 `docs/GAP_AUDIT.md`。当前范围冻结为「现成剧本装配 + 纯文本对局」。**G16（原书抽取流水线 / UGC / Web / TTS / 跨本元游戏）已标记为条件冻结：若不做客户端运行，则这一部分整体不做**；解冻的唯一前置是决定做客户端运行。详见 `docs/GAP_AUDIT.md` C1 与 §4 执行顺序。

## 核心规则模块

分工：**guide 提示词驱动变化，IMMS 控制和记忆人物数据**。核心模块把规则固化进 `src/imms/`：人物抽取（`profile`）、提示词生成引擎（`prompt_engine`）、人格→说话风格引擎（`speech_style`，80% 锚点 / 20% 受控漂移，逐轮漂移入账；`style_compiler` 在 LLM 路径把关键词编译成连贯风格指令并逐字/数值校验；`performance_guide` 把本轮意图/怀疑/情绪零 LLM 映射为表演指引，只改措辞）、变量计算（`variables`）、确定性随机源（`random_source`）、guide 提示词库（`guides`）。CLI 见 `imms core --help` / `imms guides --help` / `imms style ledger --help` / `imms style compiled --help`，说明见 `docs/CORE_MODULES.md` 与 `docs/SPEECH_STYLE.md`。

人设有两条来源，互不混淆：带行为证据句的 `canon_evidence` 经 F29 锚点打分进 L1 数值键（`source=canon_extract`）；剧本自述的 `personality` / `speaking_style` / `lexicon` 逐字进 L1 文本槽位（`source=script_text`，不打分、缺则 `None + missing_evidence`）；`public_identity` 属 L2，装配时从剧本写入 `persona_l2` 并回填席位视图。三者共同让 Prompt 身份段不再全为「（未配置）」。

谎言账本严格私有：每个 agent 只看见并维护自己的谎言；`lie_id / inner_intent / recalled / guard` 在可见性层对他人（含玩家）裁剪，发言者与 GM 保留，落库不受影响以便复盘。见 `docs/CORE_MODULES.md` 的私有边界段。

所有会话状态与事件读写统一走 `journal.py`：`game_state` 每次写入落 `state_change_audit`（改前/改后 + reason + actor），事件读取区分席位可见视图与全量审计视图，分叉时审计链一并克隆。可用 `imms core journal --session <id> --round N [--seat X | --full] [--audit]` 复查。见 `docs/MEMORY.md`。

IPS 融合已落 P0/P1（G17、G18、G24）：`ips.py` 用 `s_k` 冲击表与泄漏积分器维护 AI 席位蓄能，按确定性种子产出 `delivery` 表达参数；越阈后经 Kairos 与 `ImprovBudget` 令牌竞争，同轮只放一位席位爆发，未放行者的蓄能不清空并记 `suppressed_burst`，meso/macro 强制带余波。玩家可用 `provoke` / `accuse` / `ally` 点火目标，但玩家席位自身不进 IPS。即兴产出只标 `unverified_claim`，不改真相图。见 `docs/IPS_FUSION.md`。

## 安装

```bash
uv sync
```

## 端到端示例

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
uv run imms --db imms.db audit-all --out audit.json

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

## 记忆与承诺

运行时为每个席位维护听众账本（谁在何时对谁说了什么）、承诺状态机（`stated → revised/confessed/weakened → retracted`）与 F26 召回评分。新供述与旧供述共享事实且出现否定/改口/撤回时，写 GM-only `statement_conflict`（带归因与强度）；双轨时间线只在证词与真相同步倒挂时报警，并用 `alibi_gap` 数值抬高暴露风险。召回结果只进 Prompt 与事件载荷，不生成新事实、不改数值。GM 分叉 diff 会列出记忆与承诺差异。

```bash
uv run imms --db imms.db memory show --session snow-night-villa-s001 --seat ai:gu_chengye --cue "书房 争吵"
uv run imms --db imms.db memory commitments --session snow-night-villa-s001 --seat human:lin_wanqiu
```

详见 `docs/MEMORY.md`。

## 谎言推理闭环与事件注入

每个 agent 维护 `lie_ledger` + `reasoning_log`：说谎由 F20 决定，被相信或被揭穿都会写入一次修订，heat>0.8 时发言前强制重新自圆其说。Prompt 与复盘均可追溯「何时说谎、谁相信、谁戳穿、如何改口」。

GM 事件注入库支持 7 类外部扰动（第二具尸体/停电/信件/匿名举报/旧情复燃/酒后失言/天气），由局势变量确定性触发：

```bash
uv run imms --db imms.db gm inject --session S --round 2 --dry-run
uv run imms --db imms.db gm inject --session S --round 2 --event blackout
uv run imms --db imms.db gm branch --session S --at-round 2 --inject-event blackout
```

注入写入 `game_events` / `attribute_events`，复盘追加「GM 事件注入审计」。详见 `docs/EVENTS.md`。

## 投票体系

```bash
uv run imms --db imms.db vote run --session snow-night-villa-s001 --scripted vote_script.json
uv run imms --db imms.db vote cast --session snow-night-villa-s001 --voter human:lin_wanqiu --target zhou_muchen
uv run imms --db imms.db vote replay --session snow-night-villa-s001
uv run imms --db imms.db vote audit --session snow-night-villa-s001
uv run imms --db imms.db vote config --session snow-night-villa-s001
```

投票支持弃票/自我投票拦截、非法目标处理、证据平票裁决、1–5 轮复投改票、AI `argmax`/`persona` 策略与完整票据账本。`play` 自动投票并保持旧的 `scripted.vote` 兼容；`scripted.votes` + `vote_config` 可指定多轮票型。复盘会附加投票审计。详见 `docs/VOTE.md`。

## 结局与个人目标评分

每局投票结束后由 `scoring.py` 从事件溯源复算：条件结局（脚本 `endings` 里的 `condition`，支持 `solved` / `tie` / `winner` / `motive_correct` / `min_clue_coverage` / `min_goal_completion` / `max_violations` 与 `all`/`any`/`not`，无 `eval`）、真凶策略行为记录、F27 五项 AI 评分与玩家六维评分。公共事件 `ending_settled` 只带角色姓名和评分，不含内部席位 id；个人目标逐席写 `goal_settled`（可见性仅本人 + GM）。只有脚本给出 `check` 判据（secret / identify / escape / frame / vote_for）的目标才判完成，纯文本目标记 `unscored`，不按措辞猜测。复盘第 11 节与 `retro` 看板都会显示结算；旧会话没有落库评分时按需离线复算。

## 盲测 oracle 与准入

`oracle.py` 的盲测只从公开线索推导嫌疑人；真相仅在同一份报告的 `audit_only` 段用于事后对照，不参与推导。`oracle check --session` 出单局报告，`oracle check --script-id` 出静态作者准入；`audit-all` 在每条 solvability 摘要上附 `authoring` / `admitted` 门禁。`oracle smoke` 在独立临时库用固定 seed 跑 5 局（默认 2 轮、模板 LLM、轮换固定票型），记录每局胜方、冤案、冷场率和指纹；小样本只报告观察值，不做统计区间硬门槛。

## Headless 交互驱动

`driver.py` 不另造引擎：每次 `step` 调一次现有 runtime，`finalize=False` 只跑当前讨论轮，最后一轮才投票、结算结局与个人目标。`drive status` 从持久化 `round` / `game_events` 复原游标（进程重启后可续），`drive step` 逐轮送用户发言，`drive run` 从 JSON 数组读每轮输入，均可把新增事件追加成 JSONL 事件流。事件是宿主侧全量审计视图，带 `visibility` 字段，消费方需自行按席位过滤；不提供 Web UI 或 WebSocket 协议。

## 剧本质量分层

`script_quality.py` 按已存字段把剧本分五档（`explicit_full` / `explicit_partial` / `explicit_minimal` / `narrative_only` / `insufficient`），并标来源类型（盒装本 md、显式 yaml、RPG JSON、配置、未知）与具体缺口（无真凶、无线索、无结构化事实、无时间线等）。当前存量：100 套盒装本为 `explicit_partial`（有真凶与线索但无 `timeline_true`），6 套显式真凶本为 `explicit_full`。`quality build` 只写派生 `corpus/quality_manifest.json`，不改 `manifest.json` 或来源字节；`audit-all --by-tier` 出分层汇总。

## 剧本锁与即兴护栏

`script_locks.py` 只编译剧本显式声明的 `script_locks` / `must_say` / `must_trigger` / `taboo`，没有声明就没有锁，不从叙事文本猜。`must_say` / `must_trigger` 在终幕按事件轨迹审计，未达成标红；`taboo` 在输出落库前硬拦截，尝试记录只进 GM + 本人可见的事件。分叉继承同一份编译规则与席位锁账本，不能靠换分支跳过。replay 第 12 节和 retro 看板给出红标统计，不含锁的具体文本。

`solver.is_unique_path()` 提供 IR3 的唯一证据路径查询：即兴动作若销毁/伪造唯一路径会降级为 `damaged_recoverable` / `forgery_failed`；IR4 检查显式锁与权重 >0.8 的主线目标，违规降级为 `safe_library`（仅 morale<0.15 且有 GM 令牌才放行）。当前默认即兴是 claim-only，销毁/伪造动作需显式传入，不会自行发生。

## 情绪、矛盾与阵营

`emotion.py` 只对剧本显式 `trauma[]` 生效：命中后 PAD 冲击 ×1.8、tau ×1.8，并写 GM+本人可见的 `trauma_trigger`；离散情绪由 PAD 区域映射（愤怒/恐惧/悲伤/愉悦/平静）。`contradiction.py` 把已记录的供述冲突变成带见证人、对象、来源 seq 与强度的 `contradiction_event`，数值效果是 arousal +0.3、对象 suspicion +0.2，下一轮 AI 会优先抛出这个已记录矛盾，不新增事实。`faction.py` 用滞回阈值（0.70/0.50）、2 轮冷却和忠诚闸门更新阵营；没有声明阵营的剧本保持未结盟并记录原因。replay 第 13 节与 retro 看板给审计计数。

## 真凶栽赃系统

`frame.py` 只服务真凶席位：从该席位可见的公开事件、已揭示线索指向、自身怀疑与供述矛盾里，给其他角色算“破绽分”，挑最多 3 个候选，并列出可引用的已知片段。引擎不写假事实、不把真相时间线或内部 id 塞进 prompt；它以一个私有 prompt 块告诉真凶 agent“候选是谁、依据是什么、只能引用已知事实”，具体栽赃措辞由 agent 自己生成。没有可观察依据时不给候选。`frame_guidance` 事件只写真凶席位 + GM，replay 第 14 节与 retro 看板只做审计计数。

## 四层记忆

`memory.py` 在情节记忆之外补齐语义记忆与反思记忆：语义只取公开事实、显式规则与角色自己的目标，不复制私有真相；每次幕切换或终幕生成最多 3 条带来源事件 seq 的反思，权重是普通条目的 2 倍。F26 检索同时给情节、语义、反思三层打分，prompt 的召回段会标明「剧本知识 / 反思」。replay 第 15 节与 retro 看板给分层计数。

## 局势层与防退化

`variables.situation_snapshot()` 纯函数计算 §12.5 的 8 项局势变量（进度、热度、信念熵、指认众数、线索释放率、阵营极化、存活人数、调控增益），结果写入 `game_state.situation`，只供 GM 调控，不进玩家 prompt。F01 张力由 canon/mask 差与当前压力算出，抬高决策温度并加大 L4 泄露 σ；F06 让信任跌得快（负向 β×2.5、λ⁻=0.92）而回得慢（λ⁺=0.85）。

`degradation.audit()` 覆盖原设定 §14.3 的九类风险（人格漂移、关系爆炸、数值抖动、幻觉造事实、记忆爆炸、逻辑死锁、并发竞态、提示注入、全员理性），只读 drift ledger、席位状态、护栏统计与事件流。每条检查给 `ok` / `warn` / `no_data` 和证据；无数据不冒充通过。replay 第 16 节与 retro 看板显示结果。

## Agent 可调用的 Engine CLI

引擎分两种注入方式：每轮必用的（情绪、谎言、记忆召回、风格、栽赃指引、真相尾部段）在进程内直接装配进 prompt；不适合塞 prompt 的（局势、时间线、结局判据、硬锁、阵营、质检、退化巡检、复盘、措辞指引库）走统一的只读 CLI 查询面。`engine manifest --as <role>` 按角色过滤后的清单可以直接贴进 agent prompt，`engine query --as <role> --views a,b --session <sid>` 一次批量拉取数据。`gm` / `seat:<id>` / `qc` / `debrief` 四档角色视图，越权返回 `role_not_allowed`；席位视图经 InfoGuard 清洗，真凶栽赃指引只对真凶本人开放。缺证据一律标 `gaps`，不猜值。详见 `docs/ENGINE_CLI.md`。

```bash
uv run imms engine manifest --as gm
uv run imms engine query --as gm --views situation,timeline,gaps --session <sid> --since-round 3
uv run imms engine query --as qc --all --script <script_id>
```

## 统一摄入：先骨架，再归一化

```bash
uv run imms ingest detect --path <任意来源>
uv run imms ingest skeleton --path <来源> --llm auto --out skeleton.json
uv run imms ingest convert --path <来源> --llm template --out ontology.json
uv run imms ingest add --path <来源> --root corpus
uv run imms ingest batch --path <目录> --root corpus
uv run imms ingest report && uv run imms ingest validate --file corpus/scripts/rpg_last_train.json
```

YAML / 盒装本 Markdown / RolePlayingGame JSON / 旧式分段文本 / 标准 Ontology 走同一条 `detect → admit → skeleton → 补全 → canonical` 管线；需要鼠标搜证或图片认物的本子直接 SKIP 并留原因。LLM 只在固定槽位里摘要，越界内容丢弃，不生成人物、时间、事实或数值。详见 `docs/INGEST.md`、`docs/REGISTRY.md`。

## 剧本管理

```bash
uv run imms script list --status normalized
uv run imms script show --script-id rpg_last_train
uv run imms script skeleton --script-id rpg_last_train --version 1
uv run imms script history --script-id rpg_last_train
uv run imms script promote --script-id rpg_last_train --status ready --notes "audit passed"
```

每个本子有生命周期（staged → normalized → ready → archived，或 rejected）、按版本追加的骨架和事件日志。`parse` / `import-corpus` 会自动登记；详见 `docs/REGISTRY.md`。

## 外挂剧本仓库（YAML 信封）

本体不再只存 DB：`scripts/` 下一本一个 YAML 信封，字段与 DB 表一一对应（`script_id/title/created_at/source_files/ontology/persona_l1/registry/skeletons/script_events`）。YAML 是权威源，改文件即生效；DB 的 `scripts.ontology_json` 只作过渡镜像。统一入口是 `imms repo`（内部 `scriptrepo`），所有读写都走它：

```bash
uv run imms repo path                                   # 外挂目录
uv run imms --db imms.db repo migrate --from-db corpus.db  # 多库存量并入库
uv run imms repo export --script-id C01
uv run imms repo import --file scripts/C01.yaml
uv run imms repo validate --script-id C01               # 不改动、只报缺口
uv run imms repo sync --script-id C01                   # 信封行回灌 DB
uv run imms repo timeline --all --dry-run               # 时间线补建预演
```

`:memory:` 分支库自动隔离到临时目录，不会读到正式 YAML。时间线补建**只认精确时钟锚点**（`21:52`、`19点`）；散文式相对时间（去年/今晚/子时）和幕结构不是时序锚点，不进 `timeline_true`——它们会让求解器倒挂检测和 GM 客观叙述把背景修辞当事件。100 套盒装本中只有 10 套有真时钟，其余 90 套明确标缺口。详见 `docs/SCRIPT_REPO.md`。

## 单测

```bash
uv run python -m unittest discover -s tests
```

## 剧本格式

真实剧本见 `examples/scripts/*.yaml`（取自 lockedroom-ai）。结构：`facts`（`id/visibility/core/content/keywords`）、`characters`（含 `known_fact_ids/goals/timeline/speaking_style`）、`clues`（`reveals_fact_ids/stage`）、`evaluation`（`killer_id/motive_fact_id/required_fact_ids`）。旧 markdown 分节格式仍兼容，新剧本优先 yaml。

真实剧本通常不含行为证据句。归一化对无 `canon_evidence` 的角色产出 `value=null` 并在报告的 `missing_evidence` 中列名，不编造分值；对局用中性默认值，属性补齐后重跑 `normalize` 生成新版本。

角色性格由**两层严格分离**的数据在开本时合成：写死在 `config/archetypes.json` 的匿名原型卡是**底座（70%）**，剧本角色自己的行为证据是**赋予（30%）**。底座从配置读取，不依赖任何数据库——`imms.db` 与 `corpus.db` 行为一致；合成结果只进本场运行时状态，不回写 L1 或 YAML，两层源库始终干净。

```bash
uv run imms --db imms.db persona-cast --script-id C01 --dry-run                       # 可选：预览默认映射
uv run imms --db imms.db assemble --script-id C01 --human c01_r01                      # 开本：自动生成并存储 cast 计划
uv run imms --db imms.db persona-cast --script-id C01 --session C01-s001 --persist     # 可选：用 seed / 显式映射覆盖
uv run imms --db imms.db persona-evidence --script-id C01 --file evidence.json        # 给赋予层补证据（写新 L1 版本）
uv run imms --db imms.db persona-restore --script-id C01                              # 重建纯证据赋予层（修复旧 cast 污染）
```

`assemble` 用 session_id 作确定性 seed 自动生成「哪个席位借哪张卡」的映射并存到 session；`persona_blend.compose` 在开本时按 70/30 加权（吸附五档锚点）合成数值，文本槽把两侧 verbatim 拼接去重（剧本在前、卡的习惯用语在后），轨迹存 GM 侧审计字段，不进 prompt。席位姓名始终是剧本角色名，卡的来源身份不进角色卡。`persona-evidence` 让 agent 从剧本原文提出带引文的锚点证据，引擎校验引文必须逐字命中该角色字段后才写 L1；引文对不上、键或锚点越界一律拒绝。详见 `docs/NORMALIZATION.md`。

## 文档

- `docs/ASSEMBLY.md` — 建局装配
- `docs/SCHEMA.md` — 属性信封与标准键
- `docs/NORMALIZATION.md` — 归一化规则
- `docs/FORMULAS.md` — F01–F30 公式登记
- `docs/STORAGE.md` — SQLite 表与只读约束
- `docs/RUNTIME.md` — 对局引擎与回合循环
- `docs/INFOGUARD.md` — 信息边界四层引擎与参考取舍
- `docs/INGEST.md` — 统一摄入管线、格式适配与自持存储
- `docs/REGISTRY.md` — 骨架夹具、LLM 边界与剧本生命周期管理
- `docs/SOLVER.md` — 可解性求解器、真值模型规则与时间线系统
- `docs/GM.md` — GM 决策策略、分支树、合并回滚与叙事 diff
- `docs/RETRO.md` — 复盘回溯评估指标与决策时点复核
- `docs/VOTE.md` — 投票规则、多轮复投、AI 策略与票据审计
- `docs/CORE_MODULES.md` — 核心规则模块：人物抽取、提示词引擎、变量计算、确定性随机源、guide 库、谎言私有边界
- `docs/MEMORY.md` — 听众账本、承诺状态机与 F26 召回
- `docs/ORIGINAL_SPEC.md` — 用户提供的 IMMS v1.0 原始设定（逐字归档）
- `docs/GAP_AUDIT.md` — 原始设定 vs 现状：冲突、公式落地矩阵与待补任务（G01–G15/G17–G30 已完成；G16 条件冻结；未覆盖项单列理由）
- `docs/IPS_ORIGINAL_SPEC.md` — 用户提供的 IPS v1.0 即兴扰动系统原文（逐字归档）
- `docs/IPS_FUSION.md` — IPS 九段流水线对照、可融入性结论与已定案边界；区分急性越界态（疯批）与长期人格面（黑化/病娇/DID，按记忆作用域分族），含跨局体验记忆，分期 G17–G25
- `docs/EVENTS.md` — GM 事件注入库：七类外部扰动与多变量触发
- `docs/JUBENSHA_RULES_AND_GM_PLAN.md` — 剧本杀通用玩法/DM 职责调研（带来源）与 IMMS GM 工作安排（已确认：阶段化 + 搜证私聊第一轮 + replay 内 DM 复盘）
- `docs/ENGINE_CLI.md` — agent 可调用的只读查询面：角色可见性矩阵、批量/增量查询、缺口语义与审计边界
- `docs/SCRIPT_REPO.md` — 外挂 YAML 信封：字段与 DB 对应、权威性、内存库隔离、时间线只认精确时钟

## 已踩过的坑

按主题归并，只留仍在生效的硬约束；一次性 bug 的完整经过见 `commit.log`。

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

## 实现落点速览

- **表演与 IPS**：`l4.py`（L4 投影 + OCEAN 中立基线余弦护栏）、`direction.py`（canon→mask 带通筛选）、`breakout.py`（normal/charged/frenzy 令牌窗口）、`aftermath.py`（后悔/圆场/加码，复用既有账本）。见 `docs/IPS_FUSION.md`。
- **长期记忆与人格面**：`longterm.py`（3 天半衰期，低于 0.15 标 `faded`）、`facets.py`（12 行为维度，分离面切换桶）。命令 `imms memory longterm`、`imms facets register|switch`。见 `docs/MEMORY.md`。
- **导演拨盘**：`imms director --session S --preset shakaiha [--set improv_gain=1.5]`，5 个旋钮写 `session.l0`；`retro` 输出 10 项 IPS 指标。
- **GM 叙事与导演视角**：`gm_narrator` 按轮连续叙述且必带案情锚点；`gm_direction` 给 GM 真相简报、给席位私有目标。拉回只在「人类误导且至少两名席位跟随」时并入同一轮叙述，不另起主持词。
- **阶段化流程**：`phases.py` 六状态机，`imms play --phased`；搜证与私聊进第一轮，`replay` 三段式（实录 → 主持复盘 → 审计明细）。见 `docs/RUNTIME.md`、`docs/JUBENSHA_RULES_AND_GM_PLAN.md`。
- **Agent 可调用引擎**：`imms engine manifest / query`，四档角色、批量与增量查询、缺口标记、GM-only 审计。见 `docs/ENGINE_CLI.md`。
- **验收记录**：P5 原生 4 agent 五轮阶段局（3:1 命中真凶、0 回退）产物在 `output/phased_replay.md`、`phased_summary.json`；`phase_e2e_check.py` 是接线自检。该 replay 是修复前的原始记录，复验修复后台词用 `seat_hygiene_driver.py`。
