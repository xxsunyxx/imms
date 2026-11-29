# IMMS 基础数据归一化规则 v0.1

范围：题材无关、配置驱动。用户提供的剧本 → L1 只读卡；L2/L3 变更走 CLI。规则表存 `config_aliases` / `config_anchors` / `config_derivations`，样例见 `config/`。公式全集见 `docs/FORMULAS.md`。

## 1. 管线五步

| 步 | 动作 | 输出 | 失败处理 |
|---|---|---|---|
| 1 切分 | 章节切块 + 指代消解 | 带 `locator` 的句库 | 无法定位的句子丢弃并计数 |
| 2 证据抽取 | 抽行为/外貌/能力/关系证据句 | `evidence[]` = `{quote, locator}` | 无证据 → 该维度 `null` |
| 3 语义对齐 | alias 表映射到标准键 + 极性 | 标准化维度候选 | 未命中 → 落 `unmapped` 报告，不造键 |
| 4 锚点打分 | 证据句归入 5 档锚点 → `0.1/0.3/0.5/0.7/0.9` | `raw_e` | 每维 < 2 条证据 → `null` |
| 5 冲突消解 + 入库 | 多源加权 → `value/confidence` | L1 信封，`locked=true` | 冲突 Δ>0.35 标 `needs_review` |

## 2. 别名表（节选，`config_aliases`）

| 别名 | 标准键 | 极性 | 说明 |
|---|---|---|---|
| 心机深 / 城府重 / calculating | `OCEAN.C`, `OCEAN.A` | + / − | 计划性↑、宜人性↓ |
| 冲动 / 急躁 / impulsive | `OCEAN.C`, `OCEAN.N` | − / + | 计划性↓、神经质↑ |
| 重情义 / 护短 / loyal | `values.loyalty` | + | |
| 胆小 / 怯懦 / timid | `OCEAN.N`, `pad_dominance` | + / − | |
| 口齿伶俐 / 善辩 / eloquent | `skill_set.eloquence` | + | |
| 体弱 / 多病 / frail | `health` | − | |

规则：别名命中即写入 evidence，不覆盖原文。同句多命中全部记录。未命中别名不强行映射。

## 3. 锚点表（`config_anchors`）

### OCEAN 五档

| 分 | O | C | E | A | N |
|---|---|---|---|---|---|
| 0.1 | 只谈眼前实务，拒绝假设 | 无计划、随口承诺 | 独处、回避主动发言 | 处处挑衅、拒绝协作 | 小事即慌 |
| 0.3 | 极少联想，需提示才发散 | 偶有计划，常拖延 | 熟人前才话多 | 合作但明显护短 | 压力下有紧张反应 |
| 0.5 | 偶尔提出新解 | 大体守约，偶有例外 | 熟人圈活跃 | 愿合作，底线清晰 | 被激怒后需时间平复 |
| 0.7 | 主动联想、好设问 | 事前列计划并跟进 | 主动组织讨论 | 愿让步、能调解 | 易被刺激，反应明显 |
| 0.9 | 抽象推演成习惯 | 记账式核对、零失约 | 全场主导发言 | 过度迁就、几乎不拒绝 | 微小刺激即爆发 |

### values 通用档

| 分 | 行为判据 |
|---|---|
| 0.1 | 只在直接利益冲突时才体现，常反悔 |
| 0.5 | 多数场合遵守，压力下有例外 |
| 0.9 | 稳定一致，可作为决策首要依据 |

### skill_set

0 = 完全不会；5 = 能应付日常；10 = 领域顶尖。归一化 `skill_norm = skill / 10`。

## 4. 证据打分公式

```
raw_e ∈ {0.1, 0.3, 0.5, 0.7, 0.9}     # 由锚点归类，禁止自由小数
score       = Σ(w_e · raw_e) / Σ w_e
consistency = 1 - min(1, std(raw_e) / 0.3)
confidence  = (n / (n + 2)) · consistency
if n < 2: score = null, reason = "insufficient_evidence"
```

`w_e` = `locator` 精度 × 语义直接度：直接引述 1.0，转述 0.6，推测 0.3。

## 5. 多源冲突消解

优先级：`canon_extract 1.0 > script 0.8 > player_input 0.6 > history_infer 0.4`

1. 取最高优先级非空 `score` 为 base。
2. 低优先级若 `|s − base| ≤ 0.2` 且 `confidence ≥ 0.5`，按权重混合；否则记入 evidence 的 `conflict` 字段，不改 base。
3. 任一 `|Δ| > 0.35`：`confidence *= 0.7`，`needs_review = true`。
4. 消解只发生在入库前。L1 入库后不可重算；要改就新版本。

## 6. 派生能力（读取时计算，不入库）

```
observation     = 0.6*O + 0.4*skill_norm('observation')
reasoning       = 0.5*O + 0.3*C + 0.2*skill_norm('reasoning')
deception       = 0.5*(1-A) + 0.3*C + 0.2*acting_skill
impulse_control = 0.6*C + 0.4*(1-N)
nu              = 0.5 + N
leak_sigma      = sigma0*(1+γ1*arousal)*(1+γ2*stress)*(1-acting_skill)
T_v             = T0*(1+κ_stress*stress)/(1+κ_C*C)
```

缓存必须带 `derivation`；输入变化即失效。L1 只读，实际会变的只有 L0/L3。

## 7. L2/L3 规范化

- L2：枚举/范围校验；`visibility` 必填；`source ∈ {script, gm_cli}`。
- L3：公式更新沿用 IMMS §4.1；GM 覆盖必须带 `reason`。`--lock` 置 `locked=true` 阻止公式覆盖，`unlock` 后恢复。
- 所有变更写 `attribute_events`，含 `before/after/reason`。

## 8. CLI 契约

| 命令 | 作用 | 约束 |
|---|---|---|
| `imms normalize --input <dir> --out persona.l1.json --report report.json` | 抽取归一化 | 只产出 L1，不写 L2/L3 |
| `imms persona show <char> [--layer L1\|L2\|L3] [--target <id>]` | 查看 | 默认按 visibility 裁剪 |
| `imms assigned set <char> <key> <value> --reason "..." --round N` | 改 L2 | L1 键报错 |
| `imms emergent set <char> <key> [--target <id>] <value> --reason "..." --round N [--lock]` | 改 L3 | 必带 reason |
| `imms emergent unlock <char> <key> [--target <id>]` | 解除锁定 | 写审计 |
| `imms derive <char> --key observation` | 算派生值 | 不落库 |
| `imms audit <char> --since N` | 查变更历史 | 只读 |

错误码：`ERR_L1_IMMUTABLE` / `ERR_DOMAIN` / `ERR_VISIBILITY_MISSING` / `ERR_REASON_REQUIRED` / `ERR_UNMAPPED_ALIAS`。

## 9. 验收

- [ ] 未命中别名的句子出现在 `unmapped` 报告，不产生标准键
- [ ] 每维得分只取 5 档锚点值，无自由小数
- [ ] 每维证据数 ≥ 2，否则为 `null`
- [ ] 冲突消解结果可回溯到 `evidence[].conflict`
- [ ] 派生值不出现在 `persona_l1`
- [ ] 所有 `gm_cli` 变更可在 `attribute_events` 中定位到 `before/after/reason`

## 10. 跨来源等效（柯南 + 钢铁侠）

归一化的目标不是"把某本书读对"，而是**把任意来源的角色放到同一等效框架里**。标准向量固定为：
`O/C/E/A/N`、`values.*`、`skill_set.*`、`observation`、`reasoning`、`deception`、`impulse_control`、`nu`、`tech_craft`、`combat_effective`、`social_leverage`。

标准公式（与题材无关，全部读取时计算，不落库）：

```
skill_norm(s)     = skill_set[s] / 10                 # 统一到 [0,1]
observation       = 0.6·O + 0.4·skill_norm('observation')
reasoning         = 0.5·O + 0.3·C + 0.2·skill_norm('reasoning')
deception         = 0.5·(1−A) + 0.3·C + 0.2·acting_skill
impulse_control   = 0.6·C + 0.4·(1−N)
nu                = 0.5 + N
tech_craft        = 0.7·skill_norm('craft') + 0.3·O
combat_effective  = 0.6·skill_norm('combat') + 0.2·physique + 0.2·(1−N)
social_leverage   = 0.4·E + 0.3·skill_norm('eloquence') + 0.3·(1−A)
```

跨来源三条硬规则：

1. **同一锚点表**：侦探、超级英雄、古典人物都用 §3 的同一份锚点，不为任何题材另设量表。
2. **同一派生式**：上面的公式对所有角色一致；差值只来自输入值，不来自公式切换。
3. **同一比较命令**：`imms compare --script-id <id> --a <char> --b <char>` 输出逐维并列向量。

真实剧本示例（`examples/scripts/snow-night-villa.yaml`）：

```bash
uv run imms --db imms.db compare --script-id snow-night-villa --a lin_wanqiu --b zhou_muchen
```

该剧本不含行为证据句，归一化报告列出 `missing_evidence`，标准键产出 `value=null`，派生值走中性默认。**没有证据就不给分**——跨来源等效的前提是差异来自可比数值，而不是题材标签或臆测。补入 `canon_evidence` 后重跑 `normalize` 生成新 `extraction_version`，再比较才会出现角色差异。

## 6. 人格两层模型：写死的底座 + 开本注入的赋予

角色性格由**两层严格分离**的数据构成，在**开本时**复合成一个变化多端的角色：

| 层 | 数据 | 位置 | 可变性 | 权重 |
|---|---|---|---|---|
| 原始数据（底座） | 从公开人物数字化来的 9 张匿名原型卡 | `config/archetypes.json`（权威；`trait-archetypes-001` 只是旧版 DB 镜像） | **写死在配置**，只读，全安装共享、与数据库无关 | 70% |
| 赋予（本子性格） | 剧本角色自己的行为证据 | 各剧本 `persona_l1`，由 `normalize` / `persona-evidence` 从原文生成 | 逐本不同；缺证据就是 `null`，不编造 | 30% |

**复合只发生在开本**。`assemble` 以 session_id 为确定性 seed 自动生成「哪个席位借哪张卡」的映射，存到 session 的 `persona_cast` 字段（不写 L1）；需要换卡时再用 `persona-cast --session … --persist` 覆盖该计划。`init_runtime` 里 `persona_blend.compose` 读两层，按 70/30 加权并把结果吸附到五档锚点，产出该场的合成人格。**合成结果只写进本场运行时状态，不回写 `persona_l1`，也不改 YAML 信封**——两层源库始终干净。合成轨迹（每键 base/assigned/result）存 GM 侧 `persona_blend_trace`，不进任何 prompt；引用了配置中不存在的卡会记进 `trace.gaps`，不静默降级。

```bash
imms assemble --script-id C01 --human c01_r01                            # 开本：自动生成 cast 计划
imms persona-cast --script-id C01 --session C01-s001 --persist           # 可选：换卡 / 显式映射覆盖
imms core state --session C01-s001 --key persona_blend_trace --as gm:host
```

注意顺序：`persona-cast --persist` 需要一个已存在的 session，必须先 `assemble` 再覆盖，反过来会报 `ERR_SESSION_NOT_FOUND`。

- 若某键的 assigned 缺证据，`compose` 用底座值（`base_only`）；底座也没有就跳过，走运行时中性默认。文本槽（personality / speaking_style / lexicon / trait.tags / speech.habit_phrases）做**受控复合**：剧本自己的 verbatim 在前、卡的习惯用语在后，相同片段只留一次；数值键才做 70/30 加权，文本不加权、不生成新形容词。
- 老会话没有 cast 计划时保持原 L1 不变；配置里没有原型卡时 `assemble` 记 `persona_cast_status=unavailable` 并跳过注入，行为零变化。
- 席位姓名始终是剧本角色名；卡只借行为锚点和 verbatim 用语，卡的来源身份不进角色卡。

### 6.1 OCEAN 风格种子（只改措辞，不改机制）

赋予层缺 OCEAN 证据的角色若只用底座，借同一张卡的不同席位说话会完全一样。`compose(variants=True)`（默认）因此对**每个缺证据的 OCEAN 维度**按 `random_source.rng_for(session_id, seat_id=cid, purpose=persona_variant)` 从五档锚点抽一个风格种子，与底座 70/30 加权吸附后，放进独立的 `trace["style_ocean"][cid]`（有证据的维度直接复用机制值，标 `style=evidence`）。它经 `init_runtime` 写到席位 `state["style_ocean"]`，只由 `speech_style.extract_fingerprint` 在派生 `tone_baseline / syntax / rhythm / ocean_anchor` 时覆盖 OCEAN 读取。

| 项 | 机制值（`state["l1"]`） | 风格值（`state["style_ocean"]`） |
|---|---|---|
| OCEAN 来源 | 底座 + 证据的 70/30，`base_only` 不重取整 | 缺证据时叠加确定性种子 |
| 读取方 | `ips.new_accumulator`（`theta`/`rho`）、`formulas.nu` | `speech_style` 的语气/句式/节奏派生 |
| 是否被随机 | 否 | 是（缺证据时） |

关键边界（踩过的坑）：`OCEAN.N/C` 同时驱动 IPS 的情绪阈值——早期把风格种子直接写进 `state["l1"]` 会拉低 `theta`、触发额外 `breakout`、改变游戏事件序列。因此种子必须与机制值分离到独立字段；`values.*`（信念锚）、health、技能数值和文本槽从不参与随机。种子标 `source=seeded_not_evidence`、`scope=speech_style_only`，只进 GM 轨迹与运行时，不写 L1/YAML。同 `(session_id, seat_id)` 稳定可复现（replay/GM 分支一致），换场或换席位重抽。传 `variants=False` 关闭（回到纯 `base_only`）。`engine query --view persona` 的 GM-only 视图返回 `variant_policy` 供审计。

**不要用 `persona-cast` 写 L1**。早期版本曾把原型卡值以新版本写入角色 `persona_l1`（C01 v2 的 6 个文本槽），已用 `imms persona-restore --script-id C01` 重建为纯证据层（v4）；旧版本留作审计，最新层已无原型卡值。

## 7. 剧本证据提取（赋予层的写入路径）

`imms persona-evidence --script-id C01 --file ev.json`：agent 读剧本提出 `key/raw_e/quote/locator`，引擎逐条校验后追加新 L1 版本并同步 YAML 信封。JSON 形如 `{"evidence": [{"character_id":"c01_r01","key":"OCEAN.C","raw_e":0.7,"quote":"誓死维护年会流程公正","locator":"stance"}]}`。`locator` 必须是角色文本字段；`quote` 必须逐字命中该字段（只忽略 markdown 装饰和空白）；`key` 必须在标准 L1 键内，`raw_e` 必须是 `anchors.json` 五档之一；内部事实 id、`logLR`、诊断标签一律拒绝。被拒条目进 `rejected` 报告，不静默丢弃。

批量确定性路径 `imms persona-seed --script-id C01 [--dry-run]`（或 `--all`）用 `config/evidence_rules.json` 的显式词典从角色原文抽行为片段，逐字引文经同一套 `l1_extract` 校验后才写新版本。每条规则引用 `anchors.json` 的一个档位描述；一句可拆成多个不同片段（与 O09 人工证据同构），但同一片段只计一次，且一个键至少两条独立引文才产出数值。已有 `canon_evidence` 的剧本默认跳过（`--force` 覆盖）。**覆盖率刻意保守**：盒装本大多只有模板化的短 stance，`hide_hunt` 全是同一句套话（用了就等于给所有角色编造相同证据），因此只有原文确有独立行为句的角色会被赋值，其余在 `gaps` 里标 `insufficient_verbatim_quotes` 并保持 null。这是「缺证据不编造」的直接结果，不是待修复的覆盖率 bug。

`imms repo export --script-id C01 --latest-only` 只导出每个 `(character_id, key)` 的最高版本，避免把已修正的旧值（如 C01 v2 的原型卡文本槽）带进分发包；正式仓库默认全版本导出以保留审计轨迹。
