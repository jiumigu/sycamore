import request from '@/shared/utils/request'

export function getGoalList(params?: Record<string, unknown>) {
  return request({ url: '/goals/goals/', method: 'get', params })
}

export function getGoalDetail(id: number) {
  return request({ url: `/goals/goals/${id}/`, method: 'get' })
}

export function createGoal(data: Record<string, unknown>) {
  return request({ url: '/goals/goals/', method: 'post', data })
}

export function updateGoal(id: number, data: Record<string, unknown>) {
  return request({ url: `/goals/goals/${id}/`, method: 'put', data })
}

export function patchGoal(id: number, data: Record<string, unknown>) {
  return request({ url: `/goals/goals/${id}/`, method: 'patch', data })
}

export function deleteGoal(id: number) {
  return request({ url: `/goals/goals/${id}/`, method: 'delete' })
}

/** 放弃一条目标：改状态 + 写一条月度复盘留痕（理由必填） */
export function abandonGoal(id: number, reason: string) {
  return request({ url: `/goals/goals/${id}/abandon/`, method: 'post', data: { reason } })
}

export function bulkDeleteGoals(ids: number[]) {
  return request({ url: '/goals/goals/bulk_delete/', method: 'delete', data: { ids } })
}

export function getGoalStats() {
  return request({ url: '/goals/goals/stats/', method: 'get' })
}

export function getStatusStats() {
  return request({ url: '/goals/goals/status_stats/', method: 'get' })
}

export function getDimensionStats() {
  return request({ url: '/goals/goals/dimension_stats/', method: 'get' })
}

export function toggleMilestone(goalId: number, milestoneId: number, data: Record<string, unknown>) {
  return request({
    url: `/goals/goals/${goalId}/toggle_milestone/`,
    method: 'post',
    data: { milestone_id: milestoneId, ...data },
  })
}

/** 更新里程碑字段（复用 toggle_milestone 端点） */
export function updateMilestone(goalId: number, milestoneId: number, data: Record<string, unknown>) {
  return toggleMilestone(goalId, milestoneId, data)
}

/** 里程碑 ViewSet PATCH 端点 */
export function patchMilestone(id: number, data: Record<string, unknown>) {
  return request({ url: `/goals/milestones/${id}/`, method: 'patch', data })
}

/** 创建里程碑 */
export function createMilestone(data: Record<string, unknown>) {
  return request({ url: '/goals/milestones/', method: 'post', data })
}

/** 获取里程碑列表 */
export function getMilestoneList(params?: Record<string, unknown>) {
  return request({ url: '/goals/milestones/', method: 'get', params })
}

export function recalculateProgress(id: number) {
  return request({ url: `/goals/goals/${id}/recalculate/`, method: 'post' })
}

export function quickCreateGoal(data: Record<string, unknown>) {
  return request({ url: '/goals/goals/quick_create/', method: 'post', data })
}

export function cloneGoal(id: number, data: Record<string, unknown>) {
  return request({ url: `/goals/goals/${id}/clone/`, method: 'post', data })
}

export function getSubGoals(id: number) {
  return request({ url: `/goals/goals/${id}/sub_goals/`, method: 'get' })
}

export function createAction(data: Record<string, unknown>) {
  return request({ url: '/goals/actions/', method: 'post', data })
}

export function batchCreateActions(data: Record<string, unknown>) {
  return request({ url: '/goals/actions/batch/', method: 'post', data })
}

export function updateAction(id: number, data: Record<string, unknown>) {
  return request({ url: `/goals/actions/${id}/`, method: 'patch', data })
}

export function deleteAction(id: number) {
  return request({ url: `/goals/actions/${id}/`, method: 'delete' })
}

export function getActionList(params?: Record<string, unknown>) {
  return request({ url: '/goals/actions/', method: 'get', params })
}

/** 打卡（今日或指定日期） */
export function checkinAction(actionId: number, date?: string) {
  return request({ url: `/goals/actions/${actionId}/checkin/`, method: 'post', data: date ? { date } : {} })
}

/** 打卡统计数据 */
export function getCheckinStats(actionId: number) {
  return request({ url: `/goals/actions/${actionId}/checkin_stats/`, method: 'get' })
}

/** 获取今日未完成的行为 */
export function getTodayPending() {
  return request({ url: '/goals/actions/today_pending/', method: 'get' })
}

export function getReviewList(params?: Record<string, unknown>) {
  return request({ url: '/goals/reviews/', method: 'get', params })
}

export function createReview(data: Record<string, unknown>) {
  return request({ url: '/goals/reviews/', method: 'post', data })
}

export function updateReview(id: number, data: Record<string, unknown>) {
  return request({ url: `/goals/reviews/${id}/`, method: 'put', data })
}

export function deleteReview(id: number) {
  return request({ url: `/goals/reviews/${id}/`, method: 'delete' })
}

// ────────── 产出记录（良品率） ──────────

export function createOutputRecord(data: Record<string, unknown>) {
  return request({ url: '/goals/outputs/', method: 'post', data })
}

// ────────── 过程检查（PDCA 的 C） ──────────

/** 检查结果单行。`time_progress` 为 null 时看 `time_progress_reason`，不要当 0 */
export interface GoalCheckupRow {
  id: number
  title: string
  status: string
  category: string
  priority: string
  life_dimension: string
  progress: number
  time_progress: number | null
  progress_gap: number | null
  time_progress_reason: string
  start_date: string | null
  deadline: string | null
  days_left: number | null
  last_activity_at: string | null
  days_since_activity: number | null
  milestones_total: number
  milestones_done: number
  verdict: string
  verdict_label: string
}

export interface GoalCheckupResponse {
  as_of: string
  /** 阈值随结果下发，前端不写死 */
  stall_days: number
  behind_gap: number
  horizon_years: number
  summary: {
    checked: number
    problem: number
    overdue: number
    stalled: number
    behind: number
    paused: number
    on_track: number
    ahead: number
    long_horizon: number
    never_recorded: number
  }
  rows: GoalCheckupRow[]
}

/** 目标过程检查（只读，不改任何数据） */
export function getGoalCheckup() {
  return request({ url: '/goals/goals/checkup/', method: 'get' })
}

// ────────── 今日督促台 ──────────

export interface TodayItem {
  type: 'milestone' | 'inbox' | 'goal'
  id: number
  title: string
  goal_id: number | null
  goal_title: string | null
  /** 排期日期 */
  date: string | null
  /** 距到期天数：0=今天，负数=已逾期 N 天，正数=还有 N 天 */
  days_left: number
}

export interface TodayAlert {
  goal_id: number
  title: string
  verdict: string
  verdict_label: string
  progress: number
  days_left: number | null
  days_since_activity: number | null
}

export interface TodayDashboardResponse {
  as_of: string
  battle: { done_today: number; pending_today: number }
  debt: { undated_milestones: number; active_goals: number }
  today: TodayItem[]
  upcoming: TodayItem[]
  alerts: TodayAlert[]
}

/** 今日督促台聚合（一次取齐战果/欠债/今天该做/即将到期/告警） */
export function getTodayDashboard() {
  return request({ url: '/goals/goals/today/', method: 'get' })
}
