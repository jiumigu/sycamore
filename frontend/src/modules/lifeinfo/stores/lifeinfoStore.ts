import { acceptHMRUpdate, defineStore } from 'pinia'
import { ref } from 'vue'
import * as lifeinfoApi from '../api/lifeinfoApi'
import type { KindOption, LifeInfoItem, LifeInfoListParams } from '../types/lifeinfoTypes'

export const useLifeInfoStore = defineStore('lifeinfo', () => {
  const list = ref<LifeInfoItem[]>([])
  const kindOptions = ref<KindOption[]>([])
  const loading = ref(false)
  const submitting = ref(false)
  /** 🔴 区分「列表没取到」与「真的没有」——取不到时不能显示「还没记过」，
   *  否则用户会重复登记一条。 */
  const loadError = ref(false)
  const metaUnavailable = ref(false)

  /** 列表：**裸数组、不分页**。失败时清空 list 并置 loadError=true。 */
  async function fetchList(params?: LifeInfoListParams) {
    loading.value = true
    loadError.value = false
    try {
      const response = await lifeinfoApi.getLifeInfoList(params)
      list.value = Array.isArray(response.data) ? response.data : []
      return response.data
    } catch (error) {
      loadError.value = true
      list.value = []
      console.error('获取生活资料列表失败:', error)
      throw error
    } finally {
      loading.value = false
    }
  }

  async function fetchMeta() {
    try {
      const response = await lifeinfoApi.getLifeInfoMeta()
      kindOptions.value = response.data.kind_options || []
      metaUnavailable.value = false
    } catch (error) {
      metaUnavailable.value = true
      console.error('获取生活资料口径失败:', error)
    }
  }

  async function createItem(payload: Record<string, unknown>) {
    submitting.value = true
    try {
      return await lifeinfoApi.createLifeInfo(payload)
    } finally {
      submitting.value = false
    }
  }

  async function updateItem(id: number, payload: Record<string, unknown>) {
    submitting.value = true
    try {
      return await lifeinfoApi.updateLifeInfo(id, payload)
    } finally {
      submitting.value = false
    }
  }

  async function removeItem(id: number) {
    return lifeinfoApi.deleteLifeInfo(id)
  }

  if (import.meta.hot) {
    import.meta.hot.accept(acceptHMRUpdate(useLifeInfoStore, import.meta.hot))
  }

  return {
    list, kindOptions, loading, submitting, loadError, metaUnavailable,
    fetchList, fetchMeta, createItem, updateItem, removeItem,
  }
})
