import request from '@/shared/utils/request'
import type {
  LifeInfoItem, LifeInfoListParams, LifeInfoMeta,
} from '../types/lifeinfoTypes'

/** 列表：**裸数组、不分页**（后端 pagination_class = None）。
 *  🔴 这里刻意不写 `request<{count, results}>` —— 那会让「假 0」从类型层就合法。 */
export function getLifeInfoList(params?: LifeInfoListParams) {
  return request<LifeInfoItem[]>({
    url: '/lifeinfo/',
    method: 'get',
    params,
  })
}

export function getLifeInfoDetail(id: number) {
  return request<LifeInfoItem>({
    url: `/lifeinfo/${id}/`,
    method: 'get',
  })
}

export function createLifeInfo(data: Record<string, unknown>) {
  return request<LifeInfoItem>({
    url: '/lifeinfo/',
    method: 'post',
    data,
  })
}

export function updateLifeInfo(id: number, data: Record<string, unknown>) {
  return request<LifeInfoItem>({
    url: `/lifeinfo/${id}/`,
    method: 'patch',
    data,
  })
}

export function deleteLifeInfo(id: number) {
  return request({
    url: `/lifeinfo/${id}/`,
    method: 'delete',
  })
}

/** 口径下发：kind 的 label 只在后端 constants 有一份。 */
export function getLifeInfoMeta() {
  return request<LifeInfoMeta>({
    url: '/lifeinfo/meta/',
    method: 'get',
  })
}
