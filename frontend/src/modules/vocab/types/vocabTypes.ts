/** 用词（v3.69.1）—— 类型。
 *
 *  🔴 状态与派生值**不在前端算**：`effective_status` 四值（含派生 dormant）与
 *     糙话的 `in_ready` / `is_complete` 全部读后端下发，前端不自己算天数、不汇总。
 */

export type EntryStatus = 'doubtful' | 'ready' | 'active'
export type EntryEffectiveStatus = 'doubtful' | 'ready' | 'active' | 'dormant'

export interface VocabGapRef {
  gap_id: number
  rough: string
}

export interface VocabEntry {
  entry_id: number
  gap: VocabGapRef | null
  term: string
  reading: string
  example: string
  source: string
  quote: number | null
  status: EntryStatus
  effective_status: EntryEffectiveStatus
  ready_at: string | null
  used_at: string | null
  created_at: string
}

export interface VocabGap {
  gap_id: number
  rough: string
  in_ready: boolean
  is_complete: boolean
  entries: VocabEntry[]
  created_at: string
}

/** `POST /api/vocab/entries/` 与 `PATCH /api/vocab/entries/<id>/` 的入参。
 *  `gap` 与 `gap_rough` 二选一：挂已有糙话 / 顺手新建糙话；`gap: null` = 解除挂钩。
 *  ⚠️ 没有 `status`：状态只由后端按入参规则得出（used_now → active；有糙话 → ready；否则 doubtful）。 */
export interface VocabEntryPayload {
  term?: string
  reading?: string
  example?: string
  source?: string
  quote?: number | null
  gap?: number | null
  gap_rough?: string
  used_now?: boolean
}

export type EntryAction = 'use' | 'activate' | 'requeue' | 'reactivate' | 'unsure' | 'unuse'

export const STATUS_LABEL: Record<EntryEffectiveStatus, string> = {
  doubtful: '存疑',
  ready: '待用',
  active: '已用',
  dormant: '休眠',
}

export const STATUS_TAG_TYPE: Record<EntryEffectiveStatus, 'info' | 'warning' | 'success' | 'primary'> = {
  doubtful: 'info',
  ready: 'primary',
  active: 'success',
  dormant: 'warning',
}

/** 「记一个词」表单的预填：从摘录馆带入（quote/source/example）或从糙话行「＋加一个词」带入 gapRough。 */
export interface EntryPrefill {
  quote: number | null
  source: string
  example: string
  gapRough?: string
}
