# Goals — 目标管理前端

> 文档对齐 v3.68.7 ｜ 最后核对 2026-11-30

## Views

| 文件 | 职责 |
|------|------|
| `GoalHub.vue` | 目标总览（页头含「人生维度分布 / 快速创建 / 手动创建 / 刷新」+ 动态统计卡点击筛选 + 搜索/优先级/状态/类别筛选 + 看板卡片墙 + 勾选批量操作） |
| `GoalDetail.vue` | 目标详情/编辑弹窗（表单：标题/类别(含项目目标)/优先级/生命周期/人生维度/标签/备注 + 里程碑网格 + 行为时间线 + 回顾 + 父目标选择器） |
| `DimensionChart.vue` | 人生维度雷达图（按维度聚合目标数与平均进度） |

## Components

| 文件 | 职责 |
|------|------|
| `GoalCard.vue` | 目标卡片（进度环/状态/优先级/日期区间/截止倒计时/标签/里程碑计数 + 展开区含里程碑或行为追踪 + 编辑/复制/删除）。🔴 进度只显示**一个数 = 账本口径**（`progress_ledger ?? progress_percentage`），环/条/颜色同源；口径=自己有里程碑按自身完成率、否则子目标平均（子目标不能顶替自身进度）；无账本（没里程碑也没子目标）标「未设里程碑」；不再显示「手填/账本」双数 |
| `CountdownBadge.vue` | 截止倒计时徽章（无截止日期/已过期/🔥≤3天/⚠️≤7天/📅N天，按剩余天数分级着色） |
| `MilestoneBoard.vue` | 里程碑面板（列表/勾选完成/展开详情） |
| `BehaviorTrackCard.vue` | 行为追踪打卡卡（连续天数/进度条/打卡按钮/日历热力图/里程碑列表含折叠与编辑弹窗）。🔴 里程碑「标完成」前必须写一句批阅（`self_review`）：写下的可改、不能清空 |
| `ActionDrawer.vue` | 行为记录抽屉（按目标查看/新增行为） |
| `CreateActionDialog.vue` | 创建行为弹窗 |
| `QuickGoalDialog.vue` | 快速创建弹窗（频率模板 + 批量里程碑 + 奖励设置） |
| `GoalCheckupDialog.vue` | PDCA「C」只读体检（停滞 / 落后 / 逾期）；只查后端 `verdict`，不自己比大小 |
| `MonthlyReviewDialog.vue` | PDCA「A」月度复盘；放弃理由必填，里程碑不动 |

## Store

| Store | 职责 |
|-------|------|
| `goalStore.ts` | 目标主状态（goalList/currentGoal/stats + CRUD + 里程碑/状态切换 + 快速创建 + 复制） |
| `goalBoardStore.ts` | 看板状态（勾选目标 ID 集合 + 行为缓存 actionsCache: goalId→Action[]） |

## 完成批阅（v3.64.84–87）

里程碑从「进行中」置为「已完成」前**必须写一句自我批阅**（`self_review`）——填空才能确认，
后端同样有一道闸（`PATCH /milestones/<pk>/`、`POST /goals/<pk>/toggle_milestone/` 缺批阅即 400）。

- 🔴 弹窗实现只在 `shared/utils/completionReview.ts`（`promptCompletionReview`），goals 的 `GoalHub` / `BehaviorTrackCard`
  与 temporal 的 `ScheduleView` / `TodayDashboard` **共用**，不各写一份。
- 🔴 已写下的批阅**可以改、不能清空**（原本为空的才放行）；已完成条目再编辑**不追溯**、打卡推进**不拦**。
- 完成出口不止一处（目标详情、行为卡、日程/督促台），判定统一在后端 `services/completion_review.py`，
  前端只负责弹框收字。

## API / Types

- `api/goalApi.ts`：目标/里程碑/行为/回顾/良品率 CRUD + quick_create/clone/stats/dimension_stats/checkin/checkup/abandon，以及 `fetchToday()`（`GET /goals/today/`，供 temporal 的 `TodayDashboard` 今日督促台消费）
- `types/goalTypes.ts`：`Goal`/`Milestone`/`Action`/`GoalStats` 等类型 + `CATEGORY_OPTIONS`（含「📋 项目目标」）/`PRIORITY_OPTIONS`/`STATUS_OPTIONS`/`DIMENSION_OPTIONS` 常量
