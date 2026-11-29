# 外挂剧本仓库（scriptrepo）

统一入口：`src/imms/scriptrepo.py`。所有剧本读写都经它，`db.get_script` / `save_script` 是它下面的薄层。SQLite 只保留索引与过渡镜像，`scripts/*.yaml` 是权威源。

## 信封格式

一本一个 YAML，顶层字段与 DB 表一一对应：

| 字段 | 来源 |
|---|---|
| `envelope_version` | 固定 `"1.0"` |
| `script_id` / `title` / `created_at` / `source_files` | `db.scripts` |
| `ontology` | `db.scripts.ontology_json`（完整 canonical Ontology） |
| `persona_l1` | `db.persona_l1` 的该本行 |
| `registry` | `db.script_registry` 的该本行（可空） |
| `skeletons` | `db.script_skeletons` 的该本行 |
| `script_events` | `db.script_events` 的该本行 |

信封里的 `ontology` 是 canonical Ontology 的直接序列化，**不是** `examples/scripts/*.yaml` 的源格式（那套格式字段集不同，且没有反向转换器）。`yaml.safe_dump(allow_unicode=True)` 会给 `19:52` 这类字符串加引号，规避 PyYAML 1.1 的六十进制隐式转换。

## 权威性

- `repo get` 先读 YAML；文件不存在时回退 DB 镜像（迁移期兼容）；两者都没有才抛 `ERR_SCRIPT_NOT_FOUND`。
- 直接改 YAML 文件，下一次读取立即反映，DB 镜像不变——`test_yaml_is_authoritative_over_db_mirror` 锁住了这条。
- `repo sync` 把信封里的 persona/registry/skeleton/event 行回灌 DB；`repo validate` 只读不改。L1 受只读触发器保护，sync 只补缺失行，不会覆盖已有值。
- 早期迁移只写了 ontology，L1 等元数据留在 DB；从这种 YAML 重建 DB 会静默丢行。`load_envelope` 的 DB 兜底现在走完整信封，`repo backfill` 把 DB 里缺的元数据行补进已有 YAML——只填空字段，不覆盖 YAML 本体或已有行。回填前先用 `--dry-run` 看清单。

## 目录隔离

`db.connect()` 按连接绑定 `scripts_dir`，存在 `db_config` 表：

- 项目根目录下的 DB → 共享 `scripts/`
- 其他路径的 DB → 该目录旁的 `scripts/`
- `:memory:` → 独立临时目录（`imms_mem_scripts_*`），只读克隆过来的 `scripts` 表镜像

最后一条是必要的：GM 分支在内存库重放，若它读到正式 YAML 会拿到错误版本的本体（例如未提交的锁改动）。`test_memory_db_has_isolated_scripts_dir` 与 `test_untriggered_lock_is_red_and_branch_cannot_bypass` 覆盖这点。

## 时间线补建：为什么只认精确时钟

`solver._time_point()` 只能解析 `HH:MM`、`第N幕`、`N点`。散文式相对时间（`去年`、`今晚`、`当晚`、`子时`）返回 `None`，但 `timeline.build_tracks()` 和 `gm_debrief.py` 照样把它们当 Truth_True 轨道和"客观发生"。结果：背景修辞被当成有时间点的案情事件，倒挂检测与 GM 叙述失真。

因此 `timeline_infer` 只提升带精确时钟锚点的原文句子，每条附 `timeline_provenance`（`source_field` / `source_quote` / `inferred=true` / `minute`）。幕结构前缀（`- 第三幕：22:30 ...`）会被剥离，只保留锚点后的句子。

对 100 套盒装本的实际结果：

- 10 套有真时钟锚点 → `timeline_true` 非空、`explicit_full`
- 90 套只有散文式相对时间或幕结构 → 保持空、`explicit_partial`、标 `no_timeline_true`

`repo timeline --redo` 会先丢弃之前 `inferred=true` 的时间线再按新规则重算，不覆盖作者原本声明的时间线。

## 命令

```bash
imms repo path
imms --db imms.db repo migrate --from-db corpus.db [--limit N]
imms repo export --script-id C01 [--out DIR]
imms repo import --file scripts/C01.yaml
imms repo validate [--script-id C01]
imms repo sync --script-id C01
imms repo backfill [--script-id C01] [--dry-run]
imms repo timeline --all [--dry-run] [--redo]
```
