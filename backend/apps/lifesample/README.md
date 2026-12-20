# LifeSample — 人生样本

> 文档对齐 v3.68.7 ｜ 最后核对 2026-11-30

轻量索引人生参照样本，深度内容存放在 Obsidian。Sycamore 侧只存索引（姓名/别名/类型/标签/一句话简介/Obsidian 路径/我的笔记），Obsidian 仓库按 `frontmatter` 扫描自动关联。

## Models

| Model | Table | 用途 |
|-------|-------|------|
| LifeSample | life_sample | 人生样本索引（name/alias/sample_type/tags JSON/summary/obsidian_path/my_note/related_goals/related_diary JSON + status/verified_at/reviewed_at/relevance/relevance_reason） |
| ObsidianConfig | obsidian_config | Obsidian 集成配置（单例 id=1：enabled/vault_path/samples_folder） |
| LifeIssue | life_issue | 人生议题（借鉴闭环的锚点：title/category/status/note，category 只作筛选用） |
| LifeLesson | life_lesson | 借鉴卡（issue FK 必填/sample FK 可空/person_name/source/quote/dilemma/response/my_move/outcome/reviewed_at） |

> **人生议题 `LifeIssue`**：`status` ∈ 活跃/已搁置/已解决；`category` ∈ 谋生/自我/关系/兴趣（可空，只筛选用）。`status_label`/`category_label` 为只读属性输出中文标签。
>
> **借鉴卡 `LifeLesson`**：`issue` 必填（`CASCADE`，删议题连带删卡）；`sample` 可空（`SET_NULL`，影视里「突然想到的人」先只记 `person_name`）；`reviewed_at` 只读，由 `save()` 维护 —— 有 `outcome` 补时间戳、清空 `outcome` 清时间戳。

> **状态管理**：`status` ∈ 已收集/已核实/已审阅；`relevance` ∈ 高度借鉴/参考/了解。`verified_at`/`reviewed_at` 为只读，由 `save()` 在状态推进时自动补齐（模型属性 `status_label`/`relevance_label` 输出中文标签）。

`LifeSample.obsidian_full_path` 为属性，惰性调用 `ObsidianService.get_full_path`（集成未启用或无路径时返回空串）。

## Services

`services/obsidian_service.py` — `ObsidianService` 全静态方法：

| 方法 | 职责 |
|------|------|
| `get_config()` | 取单例配置（get_or_create id=1） |
| `get_full_path(rel_path)` | 相对路径 → 仓库绝对路径（未启用/无 vault 返回 ''） |
| `get_samples_folder_path()` | 样本文件夹绝对路径（`Optional[Path]`） |
| `parse_frontmatter(content)` | 解析 frontmatter：name/alias/era/region/birth_year/death_year/type/tags/summary |
| `scan_samples()` | 扫描样本文件夹，解析 frontmatter，按 mtime 倒序返回 `[{name, alias, era, region, birth_year, death_year, type, tags, summary, path, filename, modified_at, exists}]` |
| `sync_samples()` | **双向同步核心（防重复）**：匹配顺序 ① `obsidian_path` 精确匹配 → 字段变更则更新；② 文件名（不含扩展名）在已关联记录路径里包含匹配（重命名时 frontmatter name 也可能变，如 `李白.md` → 旧路径 `诗人_李白.md`）→ 迁移路径 + 更新内容；③ `name` 匹配（重命名后路径已变，或手动索引未关联）→ 迁移/补齐路径 + 更新内容，**保留 status/relevance**；④ 都找不到 → 新建；`transaction.atomic` 包裹，返回 `{success, message, created, updated, migrated, skipped, total}`；跳过 `SYNC_SKIP_FILENAMES`（`待采集名单.md`） |
| `_normalize_type(value)` | frontmatter type 归一化为合法 code（支持中文标签，非法回退 historical） |
| `get_obsidian_uri(relative_path)` | 生成 `obsidian://open?path=<绝对路径>` URI（`path` 参数需绝对路径 Obsidian 才能解析，拼上仓库路径；集成未启用/无仓库路径返回 `''`） |
| `get_obsidian_vault_uri()` | 生成仓库根目录打开 URI |

## API Endpoints

前缀 `/api/lifesample/`

| 方法 | 端点 | 用途 |
|------|------|------|
| GET/POST | /samples/ | 样本列表（**不分页**，?search=&type=&status=&relevance=&tag= 筛选）/ 创建 |
| GET/PATCH/DELETE | /samples/&lt;pk&gt;/ | 详情 / 更新 / 删除 |
| GET | /samples/tags/ | 去重标签列表（排序） |
| GET | /samples/stats/ | 统计 `{total, synced, pending, obsidian_files, status, relevance}`（状态/评级分布 dict） |
| POST | /samples/sync-from-obsidian/ | **同步**：扫描并自动创建/更新/迁移索引，返回 `{success, message, created, updated, migrated, skipped, total}`（无文件时 404 + 提示信息） |
| GET/POST | /obsidian/config/ | 集成配置（单例：GET 取 / POST 局部更新） |
| GET | /obsidian/scan/ | 扫描样本文件夹（预览），返回扩展字段数组 |
| GET | /obsidian/open/&lt;path&gt;/ | 打开 Obsidian 文件，返回 `{uri}`（绝对路径，Obsidian 可直接解析） |
| GET/POST | /issues/ | 议题列表（**不分页**，?status=&category= 筛选，含 `lesson_count`）/ 创建 |
| GET/PATCH/DELETE | /issues/&lt;pk&gt;/ | 议题详情 / 更新 / 删除（**CASCADE 连带删卡**） |
| GET/POST | /lessons/ | 借鉴卡列表（**不分页**，?issue=&pending=1 筛选）/ 创建 |
| GET/PATCH/DELETE | /lessons/&lt;pk&gt;/ | 借鉴卡详情 / 更新 / 删除 |

> `LifeSampleViewSet` 设 `pagination_class = None`（轻量索引，前端直接读数组）；`open/<path>` 用 DefaultRouter 正则捕获路径，含 `/` 与中文原样保留。
>
> `LifeIssueViewSet` / `LifeLessonViewSet` 同样不分页（个人清单，数据量小，前端一次取数按议题分组）。`?pending=1` 表示「待回看」= 已迁移出动作（`my_move` 非空）但还没回看（`outcome` 空）。
