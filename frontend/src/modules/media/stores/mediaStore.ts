import { acceptHMRUpdate, defineStore } from 'pinia'
import { ref } from 'vue'
import * as mediaApi from '../api/mediaApi'
import type { MediaItem, MediaListParams, MediaStats } from '../types/mediaTypes'

export const useMediaStore = defineStore('media', () => {
  const list = ref<MediaItem[]>([])
  const stats = ref<MediaStats | null>(null)
  /** 录入弹窗的名字补全源。含**全部状态**的主创，不只是榜上那些。 */
  const creatorNames = ref<string[]>([])
  const loading = ref(false)
  const submitting = ref(false)
  const totalCount = ref(0)
  const currentPage = ref(1)
  const pageSize = ref(20)

  /** 🔴 分页参数由 store 追加，`params` 只放筛选条件 ——
   *  页面里再传一次 `page` 会覆盖掉翻页时 store 记的值（翻到第 2 页又跳回第 1 页）。 */
  async function fetchList(params?: MediaListParams) {
    loading.value = true
    try {
      const response = await mediaApi.getMediaList({
        page: currentPage.value,
        page_size: pageSize.value,
        ...params,
      })
      list.value = response.data.results || []
      totalCount.value = response.data.count || 0
      return response.data
    } catch (error) {
      console.error('获取影视列表失败:', error)
      throw error
    } finally {
      loading.value = false
    }
  }

  async function fetchStats() {
    try {
      const response = await mediaApi.getMediaStats()
      stats.value = response.data
      return response.data
    } catch (error) {
      console.error('获取影视统计失败:', error)
      throw error
    }
  }

  /** 补全源。失败不打断页面（提示词少几个名字而已），但要打日志，不要静默吞。 */
  async function fetchCreatorNames() {
    try {
      const response = await mediaApi.getMediaCreators()
      creatorNames.value = response.data.names || []
    } catch (error) {
      console.error('获取主创名单失败:', error)
    }
  }

  async function createItem(payload: Record<string, unknown>) {
    submitting.value = true
    try {
      return await mediaApi.createMedia(payload)
    } finally {
      submitting.value = false
    }
  }

  async function updateItem(id: number, payload: Record<string, unknown>) {
    submitting.value = true
    try {
      return await mediaApi.updateMedia(id, payload)
    } finally {
      submitting.value = false
    }
  }

  async function removeItem(id: number) {
    return mediaApi.deleteMedia(id)
  }

  if (import.meta.hot) {
    import.meta.hot.accept(acceptHMRUpdate(useMediaStore, import.meta.hot))
  }

  return {
    list, stats, creatorNames, loading, submitting, totalCount, currentPage, pageSize,
    fetchList, fetchStats, fetchCreatorNames, createItem, updateItem, removeItem,
  }
})
