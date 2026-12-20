import { acceptHMRUpdate, defineStore } from 'pinia'
import { computed, ref } from 'vue'
import * as vocabApi from '../api/vocabApi'
import type { EntryAction, VocabEntry, VocabEntryPayload, VocabGap } from '../types/vocabTypes'

export const useVocabStore = defineStore('vocab', () => {
  const gaps = ref<VocabGap[]>([])
  /** 收录的词：gap=null（没挂糙话的替换词 + 只想收着的事物 / 名字）。 */
  const unhooked = ref<VocabEntry[]>([])
  const q = ref('')
  const includeComplete = ref(false)
  const loading = ref(false)
  const submitting = ref(false)
  /** 🔴 区分「列表没取到」与「真的没有」——取不到时不能显示「还没有词」。 */
  const loadError = ref(false)

  /** 页头待用清单 = 有 ready 且未休眠词的糙话（`in_ready` 后端派生）。
   *  只列出每组里 `effective_status === 'ready'` 的词。 */
  const readyGaps = computed(() => gaps.value.filter(g => g.in_ready))

  async function fetchAll() {
    loading.value = true
    loadError.value = false
    try {
      const [gapRes, unhookedRes] = await Promise.all([
        vocabApi.getGaps({
          q: q.value || undefined,
          include_complete: includeComplete.value ? 1 : undefined,
        }),
        vocabApi.getUnhooked({ q: q.value || undefined }),
      ])
      gaps.value = Array.isArray(gapRes.data) ? gapRes.data : []
      unhooked.value = Array.isArray(unhookedRes.data) ? unhookedRes.data : []
    } catch (error) {
      // 服务端派生值随 now 变：取不到就清空 + 报错，不保留旧列表装作没事
      loadError.value = true
      gaps.value = []
      unhooked.value = []
      console.error('获取用词列表失败:', error)
    } finally {
      loading.value = false
    }
  }

  async function createEntry(payload: VocabEntryPayload) {
    submitting.value = true
    try {
      await vocabApi.createEntry(payload)
      await fetchAll()
    } finally {
      submitting.value = false
    }
  }

  async function patchEntry(id: number, payload: VocabEntryPayload) {
    submitting.value = true
    try {
      await vocabApi.updateEntry(id, payload)
      await fetchAll()
    } finally {
      submitting.value = false
    }
  }

  async function removeEntry(id: number) {
    await vocabApi.deleteEntry(id)
    await fetchAll()
  }

  async function runAction(id: number, action: EntryAction) {
    await vocabApi.entryAction(id, action)
    await fetchAll()
  }

  async function patchGapRough(id: number, rough: string) {
    await vocabApi.updateGapRough(id, rough)
    await fetchAll()
  }

  async function removeGap(id: number) {
    await vocabApi.deleteGap(id)
    await fetchAll()
  }

  if (import.meta.hot) {
    import.meta.hot.accept(acceptHMRUpdate(useVocabStore, import.meta.hot))
  }

  return {
    gaps, unhooked, q, includeComplete, loading, submitting, loadError, readyGaps,
    fetchAll, createEntry, patchEntry, removeEntry, runAction, patchGapRough, removeGap,
  }
})
