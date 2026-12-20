import { acceptHMRUpdate, defineStore } from 'pinia'
import { ref } from 'vue'
import { issueApi, lessonApi } from '../api'
import type { LifeIssue, LifeIssueForm, LifeLesson, LifeLessonForm } from '../types'

export const useBorrowStore = defineStore('life-borrow', () => {
  const issues = ref<LifeIssue[]>([])
  const lessons = ref<LifeLesson[]>([])
  const loading = ref(false)

  async function loadAll() {
    loading.value = true
    try {
      const [issueRes, lessonRes] = await Promise.all([
        issueApi.getList(),
        lessonApi.getList(),
      ])
      issues.value = issueRes.data
      lessons.value = lessonRes.data
    } finally {
      loading.value = false
    }
  }

  async function createIssue(data: Partial<LifeIssueForm>): Promise<LifeIssue> {
    const res = await issueApi.create(data)
    await loadAll()
    return res.data
  }

  async function updateIssue(id: number, data: Partial<LifeIssueForm>): Promise<LifeIssue> {
    const res = await issueApi.update(id, data)
    await loadAll()
    return res.data
  }

  async function deleteIssue(id: number) {
    await issueApi.delete(id)
    await loadAll()
  }

  async function createLesson(data: Partial<LifeLessonForm>): Promise<LifeLesson> {
    const res = await lessonApi.create(data)
    await loadAll()
    return res.data
  }

  async function updateLesson(id: number, data: Partial<LifeLessonForm>): Promise<LifeLesson> {
    const res = await lessonApi.update(id, data)
    await loadAll()
    return res.data
  }

  async function deleteLesson(id: number) {
    await lessonApi.delete(id)
    await loadAll()
  }

  return {
    issues,
    lessons,
    loading,
    loadAll,
    createIssue,
    updateIssue,
    deleteIssue,
    createLesson,
    updateLesson,
    deleteLesson,
  }
})

// 开发期热更新：Vite 只重建 `.vue`，Pinia 的 store 实例不会重建 ——
// 改本文件之后，页面上跑的还是旧定义。生产构建里 import.meta.hot 是 undefined，
// 整段被 tree-shake，对线上零影响。
if (import.meta.hot) {
  import.meta.hot.accept(acceptHMRUpdate(useBorrowStore, import.meta.hot))
}
