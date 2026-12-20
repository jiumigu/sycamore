# Vocab — 用词

> 文档对齐 v3.69.1 ｜ 最后核对 2026-12-15

设计稿：`docs/2026-12-15-用词-设计v0.1.md`（内容为 v0.5）。改动清单：`docs/2026-12-15-用词-改动清单.md`。

**一个词 + 它替得掉的那句糙话**：读书遇到生词就记下（词 + 出处 + 选填读音），糙话是选填挂钩；挂过钩的是**替换词**（进写作提示），没挂糙话的是**收录词**（从没见过的事物 / 名字也收着，不催挂、不休眠）。**在自己的文字里用过一次**才算拿下。
不是单词本：没有释义、没有熟练度、没有每日复习。

## Models

| Model | Table | 用途 |
|---|---|---|
| `VocabGap` | `vocab_gap` | 糙话 / 用场（`rough`）；不落状态，`in_ready` / `is_complete` 由名下词派生 |
| `VocabEntry` | `vocab_entry` | 词（`term` / `reading` / `example` / `source` / `quote`）+ 可空 `gap` 挂钩 + `status` / `ready_at` / `used_at` |

### 建模与口径纪律

1. 🔴 **入库门槛只有「词 + 出处」**：`source` 或 `quote` 至少一项；糙话留空也能存（进「收录的词」）。**有没有挂糙话**即分流：有 = 替换词（待用清单），无 = 收录词（不催挂、不休眠）。
2. 🔴 **状态在词上**：落库 `doubtful / ready / active`；`dormant` 是派生第四值，不落库、无定时任务、GET 不写库。
3. 🔴 **不变量：`ready` ⇒ `gap` 非空**。删糙话不连带删词（`SET_NULL`）：原 `ready` → `doubtful` 且清 `ready_at`，`active` 保持。
4. 🔴 **改挂别句糙话不重置 `ready_at`**（不让改字把 14 天钟拨回去）。
5. 🔴 状态**不接受客户端直接写**：只收 `term / reading / example / source / quote / gap / gap_rough / used_now`，落库状态由入参规则得出；`used_now=true` 不要求糙话（有糙话=替换词已用，无糙话=收录词已用）。
6. 不加唯一约束（`term` / `rough` 都可改）；同一糙话下不重复挂同一个词由写序列化器校验 400，跨糙话可各挂一条。
7. 阈值只在 `constants.DORMANT_AFTER_DAYS = 14`；没有任何数量上限常量、没有 `pool_full`。

## 状态动作（`services.py` 唯一实现）

| 动作 | 端点 | 行为 |
|---|---|---|
| `use` | `POST /api/vocab/entries/<id>/use/` | 非 active → active 写 `used_at`；已 active 幂等不改 `used_at` |
| `activate` | `.../activate/` | doubtful → ready（须有 gap，否则 400）；已 active ⇒ 400 |
| `requeue` | `.../requeue/` | active → ready（须有 gap）；`ready_at=now`、`used_at=None` |
| `reactivate` | `.../reactivate/` | 仅休眠 → ready（`ready_at=now`） |
| `unsure` | `.../unsure/` | ready（含休眠）→ doubtful，**保留 gap**、清 `ready_at` |
| `unuse` | `.../unuse/` | 收录词（无糙话）的 active → doubtful，清 `used_at`（「放回收藏」）；有糙话 / 非 active ⇒ 400 |

## API Endpoints

前缀 `/api/vocab/`

| 方法 | 端点 | 用途 |
|---|---|---|
| GET | `/gaps/` | 糙话列表（嵌套名下全部词）；`?q=` 命中 rough 或任一 term；默认排除 `is_complete`，`?include_complete=1` 才含 |
| PATCH / DELETE | `/gaps/<gap_id>/` | 改 `rough` / 删糙话（先解挂名下词，再删）——**没有 POST**，糙话只随词产生 |
| GET | `/entries/` | 词列表；`?unhooked=1` 只取 `gap=null` 的词；`?q=` 命中 term |
| POST | `/entries/` | 建词：`term` 必填、出处至少一项；`reading` 选填；`gap` 或 `gap_rough` 二选一；`used_now=true` 不要求糙话 |
| PATCH / DELETE | `/entries/<entry_id>/` | 改字段 / `gap`、`gap_rough` 挂·改·解除（`gap:null`）/ 删词 |
| POST | `/entries/<entry_id>/use/` 等六动作 | 见上表 |

🔴 **列表不分页、返回裸数组**；`?q=` 与「默认排除已完成」在视图里用 `services` 的派生函数过滤（量级几十条，不做第二套 SQL 口径）。

## 踩坑备忘

- 删糙话若只靠 FK `SET_NULL`，会留下「`status=ready` 但 `gap=null`」的破状态 ⇒ 必须先 `services.on_gap_delete()` 再删。
- 🚨 **加表 / 加列必须同步 `backend/conftest.py` 镜像**（`--reuse-db` 的旧测试库不会自动建表补列，否则 `Unknown column`）：vocab 两表与 0002 `reading` 补列已补进 conftest。删糙话 / `used_now` 的入参逻辑仍在写序列化器（`gap` 与 `gap_rough` 二选一、`used_now` 不要求糙话）。
