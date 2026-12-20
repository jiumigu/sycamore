# Goals — 目标管理

> 文档对齐 v3.68.7 ｜ 最后核对 2026-11-30

## Models
| Model | Table | 用途 |
|-------|-------|------|
| Goal | goals_goal | 目标（年度/季度/月度/长期/项目，P0-P3 优先级，支持 `parent_goal` 自关联父子嵌套 + `life_dimension` 人生维度必填 + `goal_completion_bonus` 完成奖励金 + 里程碑/完成双重奖励） |
| Milestone | goals_milestone | 里程碑（按序排列，含奖励同步 + `self_review` 自我批阅 + 完成备注） |
| Action | goals_action | 行为记录 |
| GoalReview | goals_review | 目标回顾（周/月/里程碑三种回顾类型） |
| OutputRecord | goals_output_record | 良品率记录（类别/质量判定/难度/失败原因/失败类型，含 created_at 月度聚合） |

## Services
- `GoalProgressService`：进度重算（🔴 自己有里程碑 → 自身里程碑完成占比；自己没里程碑 → 子目标平均；都没有 → 0；递归向上冒泡同步父目标进度），进度达 100% 自动切换为已完成并发放完成奖励金（仅一次）
  - `ledger_progress()`：**可复算的账本进度**（自己有里程碑按自身完成率；否则子目标取平均；都没有返回 `None` 而不是 0），**不写库**。响应字段 `progress_ledger`（列表与详情都下发；`progress_source` 为历史兼容标记）
  - 页面进度**统一按账本口径显示**（卡片环/条、子目标弹窗、维度图、里程碑详情）：`progress_ledger ?? progress_percentage`；存储的 `progress_percentage` 只是缓存，任何写路径（里程碑增删改/目标改/打卡）都要 recal，recalc 末尾必向上冒泡到父目标
  - `python manage.py sync_goal_progress [--dry-run]`：把存量目标的存储进度按账本口径修复（`--dry-run` 只列差异不写库）
- `QuickGoalService`：快速创建含批量里程碑模板的目标（月度/季度/每周模板）
- `GoalCloneService`：复制目标及其里程碑和行为
- `MilestoneRewardService`：里程碑完成时同步奖励池；打卡自动推进里程碑（按打卡日期匹配，未命中则推进下一个未完成里程碑）
- `calculate_streak`：从 completion_log（`{"date": true}`）计算连续打卡天数（current/longest/total）
- `goal_checkup.build_checkup()`：PDCA 的「C」—— **只读**过程检查，回答「哪些目标名义上还在进行、实际已经不动了」；阈值只在 `constants.py`（`STALL_DAYS=30`、`BEHIND_GAP=15`、`HORIZON_YEARS=10`），前端只查 `verdict`
- `today_dashboard.build_today_dashboard()`：**今日督促台聚合**（v3.68.4）。一次取齐战果 / 欠债 / 今天该做 / 即将到期 / 告警，口径只一份。🔴 「今天该做」把**已逾期未做**（`days_left <= 0`）的里程碑与收件箱待办一起捞进来——只摆「今天排了什么」的话，空白清单永远不催人。🔴 **刻意不含 Action**：Action 在本系统是「里程碑下已发生的一件事的记录」（有发生日期 + 事后备注），不是待打卡的待办；当作 todo 会把这些早做完的事误报成今天还没做。督促只盯「未完成 + 有截止日期」的里程碑与收件箱待办。告警直接复用 `build_checkup()` 的 `PROBLEM_VERDICTS` 行。

## API Endpoints

前缀 `/api/goals/`

| 方法 | 端点 | 用途 |
|------|------|------|
| GET/POST | /goals/ | 列表（?year=&category=&status=&priority= 筛选，含序列化计算字段 `days_remaining` 截止倒计时：无 deadline 为 null、已过期为 0）/ 创建 |
| GET/PUT/PATCH/DELETE | /goals/&lt;pk&gt;/ | 详情/更新/删除 |
| POST | /goals/quick_create/ | 快速创建（含批量里程碑） |
| POST | /goals/&lt;pk&gt;/clone/ | 复制目标 |
| GET | /goals/&lt;pk&gt;/sub_goals/ | 获取子目标列表 |
| POST | /goals/&lt;pk&gt;/toggle_milestone/ | 切换里程碑状态。🔴 置为 `completed` 时**必须带 `self_review`**（否则 400），与 `PATCH /milestones/&lt;pk&gt;/` 同一道闸 —— 判据唯一实现在 `services/completion_review.py`。🔴 已写下的批阅**可以改、不能清空**（原本为空的放行） |
| POST | /goals/&lt;pk&gt;/recalculate/ | 手动重算进度 |
| GET | /goals/stats/ | 统计总览 |
| GET | /goals/checkup/ | **只读**过程检查（停滞 / 落后 / 逾期；不改任何数据） |
| GET | /goals/today/ | **今日督促台**聚合（v3.68.4）：战果（今日完成收件箱数 / 待办数）/ 欠债（无日期里程碑、在途目标数）/ 今天该做（逾期 + 今天到期）/ 即将到期（未来 7 天）/ 告警（复用体检的问题行）。**只读、不写库**；**不含 Action**（Action 是已发生记录，不是待办） |
| GET | /goals/dimension_stats/ | 人生维度统计（按维度聚合目标数与平均进度，供雷达图） |
| POST | /goals/&lt;pk&gt;/abandon/ | 放弃目标（理由必填；写 `status=abandoned` + `GoalReview` 留痕；里程碑不动） |
| DELETE | /goals/bulk_delete/ | 批量删除 |
| GET/POST | /milestones/ | 里程碑列表（?goal= 筛选）/ 创建。日历用 `?target_date_year=&target_date_month=&exclude_abandoned_goals=1` —— **已放弃目标 + 还没完成（`status != completed`）的里程碑不算待办**；已完成的留着（历史日程要能翻回去看）。该开关必须显式传，默认不过滤（目标详情页要看得见自己的全部里程碑，否则放弃后子项「凭空消失」） |
| GET/PUT/PATCH/DELETE | /milestones/&lt;pk&gt;/ | 详情/更新/删除。🔴 `PATCH {"status": "completed"}` **必须带 `self_review`**（缺失 400 且不落库；已完成条目再编辑不追溯、打卡推进不拦 —— 判据 `services/completion_review.py`）。🔴 已完成且原本有批阅时，`self_review: ""` 会被拒（400）—— 可以改，不能抹掉 |
| GET/POST | /actions/ | 行为列表（?goal_id=&milestone_id= 筛选）/ 创建 |
| GET/PUT/DELETE | /actions/&lt;pk&gt;/ | 详情/更新/删除 |
| GET | /actions/today_pending/ | 今日未完成行为 |
| POST | /actions/batch/ | 批量创建行为 |
| POST | /actions/&lt;pk&gt;/checkin/ | 今日打卡（更新 completion_log + 完成今日里程碑 + 发放奖励 + 重算进度） |
| GET | /actions/&lt;pk&gt;/checkin_stats/ | 打卡统计（连续天数/里程碑进度/日历数据/完整里程碑列表含编辑字段/里程碑奖励） |
| GET/POST | /reviews/ | 回顾列表/创建 |
| GET/PUT/DELETE | /reviews/&lt;pk&gt;/ | 详情/更新/删除 |
| GET/POST | /outputs/ | 良品率记录列表（?category=&quality=&difficulty= 筛选）/ 创建 |
| GET/PUT/DELETE | /outputs/&lt;pk&gt;/ | 记录详情/更新/删除 |
| GET | /outputs/stats/ | 统计（按类别/难度汇总 + 月度趋势 + 总良品率/容错率/废品率） |
