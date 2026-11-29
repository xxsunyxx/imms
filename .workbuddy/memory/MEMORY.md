# 项目长期约定（IMMS）

- 选角/让用户在角色间选择时，只给公开人设与角色姓名，**绝不标注谁是真凶**（2026-11-26 用户明确指出）。
- 席位 agent 与 GM agent 的对外名字用剧本里的角色姓名（郑可欣 / 孟晓萌 / 韩子昂 / 沈巍 / 主持人）；`ai:<id>`、`actor-xxx` 只作内部键，不进 prompt、报告或复盘正文。
- GM 叙事按轮连续，掌握到当前轮为止的公开全景 + 自己的主持记忆；「跑偏拉回」只在人类玩家误导且多名 AI 跟随才触发，否则每轮只输出场景叙述。
- GM 读全本后知道真凶，真相只进 GM prompt 的「导演视角」段；真凶目标（隐藏、搅浑水、栽赃）与角色间私怨只进各自席位的私有 prompt。公开叙述不得泄露真相、票数、数值、未公开线索或自造台词。
- GM 每轮只输出一条场景叙述；拉回是叙述内部的自然转场，不是第二个 GM 事件或第二次 agent 调用。触发条件仍是人类玩家误导且至少两名席位跟随。
- 场景叙述要有信息量：必须带进客观案情事实或已揭示线索的具体内容；只写灯光气氛的空叙述会被校验回退。未揭示真相只在 GM 导演段，线索公开后其证实的私有事实才可讲。
- **开场与每轮目的（2026-11-29 用户明确纠正）**：开本必须先有一场自然语言背景介绍，说清故事、全场要盘的事、六轮公聊与最后投票的意义；每轮唯一的 GM 场景叙述在席位发言**之前**输出。幕目标只读抽取自 YAML `plot_locks` / `characters[*].acts`，按轮均匀映射；揭示性后半句（动机、早于认领等）进 prompt 前剔除。目标只是 GM 底稿，叙述必须场景化，`ERR_GM_META_STYLE` 拦「目标：/第几幕/公开信息」字段腔。直接 `run_session` 也会补开场，靠 `opening_narrated` 标记防重复。
- **投票语义不得写死「指控」（2026-11-29 用户明确纠正）**：票要回答什么由剧本公开问题决定（`story_acts.public_question()`）——C03 是鉴别真身，O01 是谁进末位淘汰；写「收束成指控」「定罪」会被 `ERR_GM_META_STYLE` 拦。GM 讲述口吻按 session seed 抽一位角色人格整场沿用（`default_voice=random`），只借语气节奏；风格指纹以口语单句进 prompt，不写字段清单。公开角色名不得进 `hidden_truth_terms`（私有关键词重复角色名片段要白名单化）。实测换本优先用非 C03 的四人本（如 O01）。
- `revealed_clues` 落库值是 `c_report 急救初步判断记录|logLR:x=1` 这类展示串，不是裸 id；任何比较都要先经 `gm_direction.revealed_ids()` 归一化，否则会误判「线索未公开」并错误屏蔽已揭示事实。
- **人格两层模型（2026-11-29 用户明确纠正）**：原始数据＝从公开人物数字化来的匿名原型卡，写死在 `config/archetypes.json`（权威，不依赖任何 DB）、只读、占 70% 底座；赋予＝剧本角色自己的行为证据，占 30%。两层严格分离——**绝不把原型卡或"赋予"写进角色 `persona_l1`/YAML 信封**。复合只在开本（`init_runtime`）发生，结果只进本场运行时状态，轨迹存 GM 侧 `persona_blend_trace`，不进 prompt。`assemble` 用 session_id 作 seed 自动生成 cast 计划（`persona_cast` 字段）；`persona-cast --session --persist` 只用于覆盖。写 L1 的只有 `normalize` / `persona-evidence`（赋予层）与 `persona-restore`（修复用）。
- 卡库分数是数字化写死结果（如 0.4＝两锚点平均），`base_only` 时不可二次吸附锚点；只有两侧都有值才做 70/30 加权后 snap。
- **OCEAN 有两个消费方，务必分清**：`ips.new_accumulator`/`nu()` 用 OCEAN.N/C 算情绪阈值与 leak（`state["l1"]` 的机制值，必须稳定）；`speech_style` 用 OCEAN 派生语气/句式/节奏（可用风格值）。缺证据角色的随机 OCEAN 种子只能放 `state["style_ocean"]`/`trace["style_ocean"]`，**绝不写进 `state["l1"]`**——否则拉低 theta、误触发 breakout、改变游戏事件序列（2026-11-29 实测踩坑）。种子按 `session_id+seat_id` 派生，只随机 OCEAN 五维，values.*/技能/文本不碰，标 `seeded_not_evidence`/`speech_style_only`，不写 L1/YAML。
- **版本口径（2026-11-29 用户确认「按你建议来，G16 不整」）**：包版本显式为 `1.0.0`（pyproject / `__init__` / uv.lock / `imms --version`），含义是「**冻结范围内的完整产品**」，不是原始设定 G16 全量完成；G16（原书抽取/UGC/Web/TTS/跨本元游戏）保持条件冻结，解冻唯一前置是决定做客户端运行。README 以虚拟角色主线（采集→归一化→调用→人性算子叠加）开头，用户明确要求着重说明这条链路。
- GAP_AUDIT 的「当前不做」与「审计自身缺口」是两类：前者是主动边界（缺证据不编造 / 数值归公式 / G16），后者是真实尾巴（§8.2 `ap_penalty`/`clue_decay_multiplier` 只入账未消费、§10.3 防冷场扶弱无触发逻辑、§3.5 `volatility`/`decay` 未落库）。别把二者混为一谈。
