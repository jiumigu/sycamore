import request from '@/shared/utils/request'
import type { EntryAction, VocabEntry, VocabEntryPayload, VocabGap } from '../types/vocabTypes'

/** 糙话列表（含名下全部词）：**裸数组、不分页**（后端 pagination_class = None）。
 *  `q` 命中糙话或名下任一词的 term；默认不含已完成（全部已用）的糙话。 */
export function getGaps(params?: { q?: string; include_complete?: number }) {
  return request<VocabGap[]>({
    url: '/vocab/gaps/',
    method: 'get',
    params,
  })
}

export function updateGapRough(id: number, rough: string) {
  return request<VocabGap>({
    url: `/vocab/gaps/${id}/`,
    method: 'patch',
    data: { rough },
  })
}

/** 删糙话：名下词不删，退回收录的词（后端 services.on_gap_delete 联动状态）。 */
export function deleteGap(id: number) {
  return request({
    url: `/vocab/gaps/${id}/`,
    method: 'delete',
  })
}

/** 收录的词（`gap=null`，含没收过糙话的事物 / 名字）：**裸数组**。 */
export function getUnhooked(params?: { q?: string }) {
  return request<VocabEntry[]>({
    url: '/vocab/entries/',
    method: 'get',
    params: { unhooked: 1, ...params },
  })
}

export function createEntry(data: VocabEntryPayload) {
  return request<VocabEntry>({
    url: '/vocab/entries/',
    method: 'post',
    data,
  })
}

export function updateEntry(id: number, data: VocabEntryPayload) {
  return request<VocabEntry>({
    url: `/vocab/entries/${id}/`,
    method: 'patch',
    data,
  })
}

export function deleteEntry(id: number) {
  return request({
    url: `/vocab/entries/${id}/`,
    method: 'delete',
  })
}

/** 状态动作：use 用过了 / activate 要用 / requeue 放回待用 / reactivate 重新放回待用 / unsure 放回存疑 / unuse 放回收藏（仅无糙话的 active）。 */
export function entryAction(id: number, action: EntryAction) {
  return request<VocabEntry>({
    url: `/vocab/entries/${id}/${action}/`,
    method: 'post',
  })
}
