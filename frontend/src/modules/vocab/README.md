# 用词（前端）

> 文档对齐 v3.69.1 ｜ 最后核对 2026-12-15

设计稿：`docs/2026-12-15-用词-设计v0.1.md`（内容为 v0.5）。页面 `/vocab`，侧栏「工具箱」组（`摘录管理` 下面一格）。

读书遇到的词 → 可选挂到一句「糙话」下 → 写东西前复制替换对 → 用过了才算拿下。
**有没有挂糙话即分流**：挂了 = 替换词（待用清单）；没挂 = 收录词（事物 / 名字也收着，不催挂、不休眠）。

## 文件

| 文件 | 用途 |
|---|---|
| `types/vocabTypes.ts` | `VocabGap` / `VocabEntry`（含 `reading` 读音）/ 入参类型 / 状态 label（四值含派生 `dormant`） |
| `api/vocabApi.ts` | gaps（查 / 改 rough / 删）、entries（查 / 建 / 改 / 删 + 六个动作：use / activate / requeue / reactivate / unsure / unuse）。列表返回**裸数组**，不写 `{count,results}` |
| `stores/vocabStore.ts` | `gaps`（嵌套 entries）、`unhooked`（收录的词）、`q`、`includeComplete`、`readyGaps`（`in_ready` 过滤）；动作后一律重取列表（派生值随 `now` 变，不以本地拼接为准） |
| `views/VocabView.vue` | 页头待用清单 + 复制替换对 / 糙话列表 / 收录的词 / 记一个词 / 挂个糙话 |
| `components/VocabGapRow.vue` | 糙话行：rough + 名下全部 word chip + 改糙话 / 删糙话 / ＋加一个词 |
| `components/VocabEntryChip.vue` | 词 chip：词 + 读音（有则显示）+ 状态标签 + 当状态该有的动作（存疑：要用 / 用过了；待用：用过了 / 放回存疑；已用：放回待用；休眠：重新放回待用） |
| `components/VocabEntryForm.vue` | 「记一个词」弹窗：词、读音（选填）、出处、例句、糙话（选已有 / 输入新的 / 留空 = 收录词）、勾「已经用过了」（不要求糙话） |
| `components/VocabUnhookedList.vue` | 收录的词：词 + 读音 + 出处 + 原句；动作 挂个糙话 / 用过了 / 放回收藏 / 删除 |

## 口径

- 🔴 状态与派生值只读后端（`effective_status` / `in_ready` / `is_complete`），前端不算天数、不汇总。
- 🔴 出处至少一项：`source` 或 `quote`（从摘录带入）。
- 🔴 没挂糙话的词是**收录词**：可以只是从没见过的事物 / 名字（不知道读音也能收），不进待用清单、不休眠；「用过了」不要求先有糙话；已用的显示日期与「放回收藏」（`unuse`）。
- 🔴 页头「复制替换对」= 写作前触发的全部实现：每组糙话一行 `糙话 → 词1 / 词2`；剪贴板失败必须可见报错。
- 🔴 删糙话的二次确认要写明「名下 N 个词退回收录的词，词不会被删」（不级联删）。
- 搜索 300ms 防抖，`?q=` 走后端（命中糙话或任一名下词）；收录的词区同步过滤。
- 从摘录管理点「记成用词」→ `/vocab?quote=<id>`：`onMounted` 先取摘录再打开表单，预填 `quote / source / example`，`term` 与 `糙话` 留空（读音也留空手填）。
