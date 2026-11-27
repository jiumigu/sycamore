import request from '@/shared/utils/request'
import type {
  MediaCreatorsPayload, MediaItem, MediaListParams, MediaStats,
} from '../types/mediaTypes'

export function getMediaList(params?: MediaListParams) {
  return request<{ count: number; results: MediaItem[] }>({
    url: '/media/',
    method: 'get',
    params,
  })
}

export function getMediaDetail(id: number) {
  return request<MediaItem>({
    url: `/media/${id}/`,
    method: 'get',
  })
}

export function createMedia(data: Record<string, unknown>) {
  return request<MediaItem>({
    url: '/media/',
    method: 'post',
    data,
  })
}

export function updateMedia(id: number, data: Record<string, unknown>) {
  return request<MediaItem>({
    url: `/media/${id}/`,
    method: 'patch',
    data,
  })
}

export function deleteMedia(id: number) {
  return request({
    url: `/media/${id}/`,
    method: 'delete',
  })
}

/** 四格 + 形态分布 + 近 12 个月看完数。口径全在后端，前端只显示。 */
export function getMediaStats() {
  return request<MediaStats>({
    url: '/media/stats/',
    method: 'get',
  })
}

/** 主创榜 + 名字补全（`names`）。
 *
 *  不分页：几十位主创一次全给。列表页也调它 —— 只是为了拿 `names` 做输入提示，
 *  这不是「多一次没用的请求」：补全源必须含全部状态的主创（见后端 README 口径 9）。 */
export function getMediaCreators() {
  return request<MediaCreatorsPayload>({
    url: '/media/creators/',
    method: 'get',
  })
}
