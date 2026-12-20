# Relation — 关系管理

> 文档对齐 v3.68.7 ｜ 最后核对 2026-11-30

## Models
| Model | Table | 用途 |
|-------|-------|------|
| Relationship | relationship_relationship | 关系档案（managed=False） |
| Interaction | relationship_interaction | 互动记录（managed=False） |
| ReaderGroup | relation_reader_group | 读者群体 |
| ReaderInteraction | relation_reader_interaction | 读者互动记录（含 6 种互动类型 + 能量分 + 互动日期） |
| ConflictEvent | relation_conflict_event | 冲突事件（情绪等级 1-5、解决状态、关联人、备注、事件时间） |
| ReaderMonthlySummary | relation_reader_monthly_summary | 读者**月度复盘**（总关注数、新增关注、取关、`published_count` 发文篇数、`top_article` + `top_article_views`、年度月份唯一约束） |

## Services
- `services/quality_service.py`：自动质量诊断（近20次互动平均能量分 → nourishing/neutral/draining/toxic）
- `services/stats_service.py`：5统计方法（overview/quality_distribution/energy_trend/interaction_frequency/due_reminders）

## 月度复盘口径（v3.64.93）

「月末盘点」已统一改叫「月度复盘」。年度统计（`/reader-monthly-summaries/stats/`）三条口径：

- 🔴 **「最佳月份」按当月 `new_followers` 选，不按互动**：互动字段历史 20 期全为 0，按它会稳定选出一个「互动 0 次」的月份。出参 `best_month` 带 `year`，避免跨年时把老月份读成今年。
- 新增 `total_published`（全年发文篇数）与 `max_article_views`（单篇最高阅读）；单条 `top_article_views` 允许 `null`（没填就是没填，不当 0）。
- 「本月取关」= 上月总关注 + 本月新增 − 本月总关注，由前端算，**缺上月记录或未填总关注 ⇒ 显示原因并拦住保存**（不把上月粉丝整个算成取关）；「截至本月总关注」**不预填 0**。

## Signals
Interaction post_save/post_delete → 触发质量更新

## Constants
- ENERGY_THRESHOLDS：nourishing >=5, neutral >=1, draining >=-3, else toxic
- ENERGY_REVIEW_DAYS=20, DUE_REMINDER_DAYS=30
- 读者互动类型：comment/like/share/follow/unfollow/reward

## API Endpoints

前缀 `/api/relation/`

| 方法 | 端点 | 用途 |
|------|------|------|
| GET/POST | /relationships/ | 列表/创建 |
| GET/PUT/DELETE | /relationships/&lt;id&gt;/ | 详情/更新/删除 |
| GET | /relationships/stats/ | 关系档案统计 |
| GET | /relationships/met_places/ | 相遇地点分布 |
| GET | /interactions/ | 互动列表（?relationship_id=） |
| POST | /interactions/ | 创建互动 |
| GET/PUT/DELETE | /interactions/&lt;id&gt;/ | 详情/更新/删除 |
| GET | /stats/overview/ | 统计总览 |
| GET | /stats/quality_distribution/ | 质量分布 |
| GET | /stats/energy_trend/ | 能量趋势 |
| GET | /stats/interaction_frequency/ | 互动频率 |
| GET | /stats/due_reminders/ | 待跟进提醒 |
| GET | /stats/location_stats/ | 地点统计 |
| GET/POST | /conflicts/ | 冲突事件列表（?contact=&status=&start_date=&end_date= 筛选）/ 创建 |
| GET/PUT/DELETE | /conflicts/&lt;id&gt;/ | 冲突事件详情/更新/删除 |
| GET | /conflicts/stats/ | 冲突统计（总次数/未解决数/按联系人汇总/情绪平均值/月度趋势） |
| GET/POST | /reader-monthly-summaries/ | 读者月末复盘列表（?year=&month=&reader_group= 筛选，**不分页**：一年最多 12 条）/ 创建 |
| GET/PUT/DELETE | /reader-monthly-summaries/&lt;id&gt;/ | 复盘详情/更新/删除 |
| GET | /reader-monthly-summaries/stats/ | 复盘年度统计（?year= 省略即全期；12 个月汇总 + 最佳月份含年份 + 全年发文/最高阅读） |
| GET/POST | /reader-groups/ | 读者群体列表/创建 |
| GET/PUT/DELETE | /reader-groups/&lt;id&gt;/ | 群体详情/更新/删除 |
| GET/POST | /reader-interactions/ | 读者互动列表（?group_id=）/ 创建 |
| GET/PUT/DELETE | /reader-interactions/&lt;id&gt;/ | 互动详情/更新/删除 |
| POST | /reader-interactions/quick_record/ | 一键记录（自动分配默认读者群，仅需 content 即可保存） |
| GET | /reader-interactions/recent/ | 最近 5 条读者互动 |
| GET | /reader-interactions/resonance_points/ | 认知共振点（energy_score >= 3） |
