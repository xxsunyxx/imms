# Engine CLI：给 agent 的只读查询面

## 为什么需要它

盘点引擎到 prompt 的链路后，结论是 GM 和演员走两套装配管线：

- GM：三个独立 prompt 构造（`narrate` / `build_vote_prompt` / `build_phase_prompt`），尾部追加导演视角。
- 演员：`prompt_engine` 的 14 个数据块 + `frame` 注册块，尾部追加私有指令。

两边都有一些引擎「算得出来但 LLM 永远看不到」——它们只落 `game_state` 或只进复盘。直接塞进 prompt 会同时破坏信息不对称、让提示词臃肿，所以统一走一层 CLI 查询面：

- **能直接注入的**（情绪、谎言、记忆召回、风格、栽赃指引、真相尾部段）继续在进程内装配，不拆成 CLI。
- **不能直接注入的**（局势、时间线、结局判据、硬锁、阵营、质检、退化巡检、复盘、措辞指引库）通过 CLI engine 按角色取。

Agent 发现命令靠 `engine manifest --as <role>`：这份清单按角色过滤后可以直接贴进专家的 system prompt；真正的数据每次用 `engine query` 批量拉取。**manifest 注入 prompt，数据靠 CLI 取**——这就是两种注入方式之间的桥。

## 角色可见性矩阵

| 视图 | GM | 席位 | QC | 复盘 | 说明 |
|---|---|---|---|---|---|
| `situation` | ✅ | ❌ | ❌ | ✅ | 局势八项；GM 调控用 |
| `timeline` | ✅ | ❌ | ❌ | ✅ | 双轨对齐、缺口与倒置 |
| `scoring` | ✅ | ❌ | ❌ | ✅ | 结局判据、目标状态、评分依据 |
| `script_locks` | ✅ | ❌ | ❌ | ✅ | 硬锁满足/未触发/违反 |
| `degradation` | ✅ | ❌ | ❌ | ✅ | 九类退化风险巡检 |
| `debrief` | ✅ | ❌ | ❌ | ✅ | 完整复盘（含真相） |
| `faction` | ✅ | 本人 | ❌ | ❌ | 席位只能读自己 |
| `frame` | ✅ | 真凶本人 | ❌ | ❌ | 席位只拿显示层指引，不给评分 |
| `scope` | ✅ | 本人 | ❌ | ❌ | 席位拿清洗后的已知文本 + 禁知数量 |
| `script` | ✅ | ❌ | ✅ | ❌ | solver / oracle / quality 三合一，含剧透 |
| `guides` | ✅ | ✅ | ✅ | ✅ | 措辞指引库；只改怎么说，全角色可读 |
| `gaps` | ✅ | ✅ | ✅ | ✅ | 数据缺口总览；席位只拿计数不拿 fact id |
| `persona` | ✅ | ❌ | ❌ | ❌ | 开本人格合成审计：权重、每键 base/assigned/result 与缺卡缺口；GM-only |

无权限视图不会静默消失：返回 `rejected[name] = "role_not_allowed"`，让 agent 明确知道自己没拿到，而不是误判为「没有数据」。

## 命令

```bash
# 发现：按角色列出可查询视图，可直接贴进 agent prompt
uv run imms engine manifest --as gm
uv run imms engine manifest --as seat:ai:zhou_muchen

# 批量：一条命令取多个视图
uv run imms engine query --as gm \
  --views situation,timeline,script_locks,gaps --session <sid>

# 一次取当前角色全部允许视图
uv run imms engine query --as qc --all --script <script_id>

# 增量：跳过 round 早于 N 的视图（data=null, gaps=[unchanged_since]）
# 只对 situation/timeline/scoring/script_locks/degradation 生效；静态视图始终返回
uv run imms engine query --as gm --views timeline,degradation \
  --session <sid> --since-round 3

# 措辞指引库：按 purpose / tag 过滤，不需要 session
uv run imms engine query --as seat:ai:zhou_muchen --views guides --purpose tone --tag 克制
```

`--as seat:<seat_id>` 的席位 ID 会在 roster 里校验，伪造角色直接报错。GM 可用 `--seat <id>` 指定查询对象；席位传别人的 ID 会得到 `seat_scope_violation`。

## 返回契约

```json
{
  "version": 1,
  "role": "gm",
  "requested": ["situation", "timeline"],
  "views": {
    "situation": {"round": 3, "data": {...}, "gaps": []},
    "timeline": {"round": 0, "data": null, "gaps": ["no_timeline_audit"]}
  },
  "rejected": {},
  "gaps": ["no_timeline_audit"]
}
```

**缺口语义**：`gaps` 是「证据不足」的显式声明，不是否定结论。典型值：`no_timeline_audit`、`no_lock_audit`、`no_frame_guide`、`not_killer`、`seat_scope_violation`、`script_required`、`unchanged_since`。引擎只报缺口，不猜值。

`gaps` 视图是集中出口：汇总剧本证据缺口（`script_quality.classify` 的 `gaps`/`evidence`）与运行时缺失的 state key。席位版只给 `evidence_counts`，不给 `killer_id` 这类 fact id。

## 审计与边界

每次 `engine query` 写一条 `engine_query` 事件，actor `gm:host`、witness `agent:<role>`、visibility `["gm:host"]`。payload 只记视图名、拒绝项与缺口摘要，不重复写入视图正文。席位看不到这条审计事件。

保持确定性的部分**不经过 CLI，也不交给 LLM**：InfoGuard 输出清洗、阶段门禁、剧本硬锁的输出拦截、claim 白名单。查询面只读；唯一写入是审计事件。

## 已踩过的坑

- `db` 没有 `state_snapshot`，要调 `journal.state_snapshot`；`db.get_game_state` 负责单 key。
- 会话 roster 的席位键是 `participants[].id`，不是 `seat_id`。
- `timeline.update_session`、`script_locks.audit`、`scoring.settle`、`frame.build_guide` 名字像查询但有写入副作用；查询面只读已落的 state key 或调纯函数，不调这些。
- `scoring.evaluate` 在未终局也会按剧本顺序给一个默认 `ending.code`；判读时结合 `basis`，不要把默认值当玩家结论。
- `frame` 的 `score` / `components` 属于审计层，席位视图只返回 `frame_guide` 的显示层文本行。
- `guides` YAML 库此前只被 `core prompt --guide-purpose` 调用，runtime 走的是 `performance_guide`，等于静默旁路；现在以只读视图暴露给 agent。它的规则在导入期就拒绝事实 id 与赋值，视图只回 `id/purpose/text/weight/tags`，不回 `source/version/tags_json`。
