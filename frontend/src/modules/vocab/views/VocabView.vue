<!--
  用词（v3.69.0 / v3.69.1）—— 读书遇到的词 + 可空的「糙话」挂钩。

  🔴 文档顺序 = 使用顺序：页头待用清单（看）→ 糙话列表（管）→ 收录的词（收）→ 记一个词（记）。
  🔴 有没有挂糙话即分流：有 = 替换词（待用清单）；无 = 收录词（事物 / 名字也收着，不催挂、不休眠）。
  🔴 状态与派生值只读后端（effective_status / in_ready / is_complete），前端不算天数不汇总。
  🔴 写前触发的全部实现 = 页头「复制替换对」（每组糙话拷一行纯文本）。
-->
<template>
  <div class="vocab-hub">
    <div class="page-header">
      <div class="header-left">
        <h1 class="page-title">用词</h1>
        <el-tag type="info" class="module-tag">工具箱</el-tag>
      </div>
      <div class="header-actions">
        <el-button type="primary" @click="openNewEntry">
          <el-icon><Plus /></el-icon>
          记一个词
        </el-button>
        <el-button @click="store.fetchAll()">
          <el-icon><Refresh /></el-icon>
          刷新
        </el-button>
      </div>
    </div>

    <el-alert
      v-if="store.loadError"
      class="hub-alert"
      type="error"
      :closable="false"
      show-icon
      title="列表没取到（这不是「还没有词」）—— 点右上角「刷新」重试"
    />

    <el-card class="filter-card">
      <div class="filter-row">
        <el-input
          v-model="store.q"
          class="search-input"
          placeholder="搜糙话或词，如：挺累的 / 心力交瘁……"
          clearable
          @input="onSearchInput"
          @clear="onSearchInput"
        >
          <template #prefix><el-icon><Search /></el-icon></template>
        </el-input>
        <el-checkbox v-model="store.includeComplete" @change="store.fetchAll()">
          含已全部用过的糙话
        </el-checkbox>
      </div>
    </el-card>

    <!-- ─── ① 页头 · 待用清单（只列 ready 且未休眠的词，按糙话分组） ─── -->
    <el-card class="board-card">
      <template #header>
        <div class="card-head">
          <div>
            <span class="card-title">待用清单</span>
            <span class="card-sub">写东西前扫一眼 · {{ readyEntryCount }} 个词在等用</span>
          </div>
          <el-button size="small" type="primary" plain :disabled="!store.readyGaps.length" @click="copyPairs">
            <el-icon><CopyDocument /></el-icon>
            复制替换对
          </el-button>
        </div>
      </template>

      <div v-if="store.readyGaps.length" class="ready-board">
        <div v-for="gap in store.readyGaps" :key="gap.gap_id" class="ready-card">
          <div class="ready-rough">{{ gap.rough }}</div>
          <div class="ready-chips">
            <VocabEntryChip
              v-for="entry in readyEntriesOf(gap)"
              :key="entry.entry_id"
              :entry="entry"
              @action="(action) => handleAction(entry, action)"
            />
          </div>
        </div>
      </div>
      <div v-else class="board-empty">
        待用清单是空的。在下面给一个词「挂个糙话」，或在记词时填上糙话，它就会出现在这里。
      </div>
    </el-card>

    <!-- ─── ② 糙话列表（全部，默认不含已全部用过的） ─── -->
    <el-card class="list-card">
      <template #header>
        <div class="card-head">
          <div>
            <span class="card-title">糙话列表</span>
            <span class="card-sub">{{ store.gaps.length }} 句</span>
          </div>
        </div>
      </template>
      <div v-if="store.gaps.length">
        <VocabGapRow
          v-for="gap in store.gaps"
          :key="gap.gap_id"
          :gap="gap"
          @entry-action="handleAction"
          @add-entry="openAddEntryToGap(gap)"
          @edit-rough="handleEditRough(gap)"
          @delete-gap="handleDeleteGap(gap)"
        />
      </div>
      <div v-else class="board-empty">
        {{ store.q ? '没有匹配的糙话或词。' : '还没有糙话。记词时顺手填一句糙话，就会出现在这里。' }}
      </div>
    </el-card>

    <!-- ─── ③ 收录的词（gap=null：没挂糙话的替换词 + 只想收着的事物 / 名字） ─── -->
    <el-card class="list-card">
      <template #header>
        <div class="card-head">
          <div>
            <span class="card-title">收录的词</span>
            <span class="card-sub">
              {{ store.unhooked.length }} 个 · 没挂糙话、先收着的词；不催你挂，写前用上了就点「用过了」
            </span>
          </div>
        </div>
      </template>
      <VocabUnhookedList
        :entries="store.unhooked"
        @hook="openHookDialog"
        @use="(entry) => handleAction(entry, 'use')"
        @unuse="(entry) => handleAction(entry, 'unuse')"
        @remove="handleDeleteEntry"
      />
    </el-card>

    <!-- ─── 记一个词 / ＋加一个词 ─── -->
    <VocabEntryForm
      v-model="formVisible"
      :prefill="entryPrefill"
      :gap-options="gapOptions"
    />

    <!-- ─── 挂个糙话（给收录的词） ─── -->
    <el-dialog v-model="hookVisible" title="挂个糙话" width="420px" destroy-on-close>
      <div class="hook-tip">
        给「{{ hookTarget?.term }}」挑一句它替掉的糙话（选已有的，或直接输入新的）
      </div>
      <el-select
        v-model="hookChoice"
        class="hook-select"
        filterable
        allow-create
        clearable
        default-first-option
        placeholder="如：挺累的"
      >
        <el-option v-for="g in store.gaps" :key="g.gap_id" :label="g.rough" :value="g.rough" />
      </el-select>
      <template #footer>
        <el-button @click="hookVisible = false">取消</el-button>
        <el-button type="primary" :loading="store.submitting" @click="confirmHook">挂上</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { CopyDocument, Plus, Refresh, Search } from '@element-plus/icons-vue'
import { apiErrorText } from '@/shared/utils/apiError'
import { getQuoteDetail } from '@/modules/toolkit/api/quoteApi'
import type { Quote } from '@/modules/toolkit/types/quoteTypes'
import VocabEntryChip from '../components/VocabEntryChip.vue'
import VocabEntryForm from '../components/VocabEntryForm.vue'
import VocabGapRow from '../components/VocabGapRow.vue'
import VocabUnhookedList from '../components/VocabUnhookedList.vue'
import { useVocabStore } from '../stores/vocabStore'
import type { EntryAction, EntryPrefill, VocabEntry, VocabGap } from '../types/vocabTypes'

const route = useRoute()
const store = useVocabStore()

const formVisible = ref(false)
const entryPrefill = ref<EntryPrefill | null>(null)

const hookVisible = ref(false)
const hookTarget = ref<VocabEntry | null>(null)
const hookChoice = ref('')

const gapOptions = computed(() => store.gaps.map(g => ({ gap_id: g.gap_id, rough: g.rough })))

/** 待用清单的计数：只数 effective_status === 'ready' 的词（不从 in_ready 反推）。 */
const readyEntryCount = computed(() =>
  store.readyGaps.reduce((sum, g) => sum + readyEntriesOf(g).length, 0))

function readyEntriesOf(gap: VocabGap) {
  return gap.entries.filter(e => e.effective_status === 'ready')
}

let searchTimer: ReturnType<typeof setTimeout> | undefined
function onSearchInput() {
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(() => { store.fetchAll() }, 300)
}

function openNewEntry() {
  entryPrefill.value = null
  formVisible.value = true
}

function openAddEntryToGap(gap: VocabGap) {
  entryPrefill.value = { quote: null, source: '', example: '', gapRough: gap.rough }
  formVisible.value = true
}

const ACTION_DONE: Record<EntryAction, string> = {
  use: '已标记用过了',
  activate: '已放回待用',
  requeue: '已放回待用',
  reactivate: '已重新放回待用',
  unsure: '已放回存疑',
  unuse: '已放回收藏',
}

async function handleAction(entry: VocabEntry, action: EntryAction) {
  try {
    await store.runAction(entry.entry_id, action)
    ElMessage.success(ACTION_DONE[action])
  } catch (err) {
    ElMessage.error(apiErrorText(err, '操作失败'))
  }
}

async function copyPairs() {
  const lines = store.readyGaps.map((g) => {
    const terms = readyEntriesOf(g).map(e => e.term)
    return `${g.rough} → ${terms.join(' / ')}`
  })
  if (!lines.length) {
    ElMessage.info('待用清单是空的')
    return
  }
  try {
    await navigator.clipboard.writeText(lines.join('\n'))
    ElMessage.success('已复制替换对')
  } catch (err) {
    console.error('复制替换对失败:', err)
    ElMessage.error('复制失败——请手动选中文字复制')
  }
}

async function handleEditRough(gap: VocabGap) {
  try {
    const { value } = await ElMessageBox.prompt('改这句糙话的说法', '改糙话', {
      inputValue: gap.rough,
      inputValidator: (v: string) => (v && v.trim() ? true : '糙话不能为空'),
    })
    await store.patchGapRough(gap.gap_id, value.trim())
    ElMessage.success('已修改')
  } catch (err) {
    if (err === 'cancel' || err === 'close') return
    ElMessage.error(apiErrorText(err, '修改失败'))
  }
}

async function handleDeleteGap(gap: VocabGap) {
  try {
    await ElMessageBox.confirm(
      `删掉这句糙话，它下面的 ${gap.entries.length} 个词会退回收录的词，词不会被删。`,
      '删糙话',
      { type: 'warning', confirmButtonText: '删糙话', cancelButtonText: '取消' },
    )
    await store.removeGap(gap.gap_id)
    ElMessage.success('已删糙话，名下词退回收录的词')
  } catch (err) {
    if (err === 'cancel' || err === 'close') return
    ElMessage.error(apiErrorText(err, '删除失败'))
  }
}

async function handleDeleteEntry(entry: VocabEntry) {
  try {
    await ElMessageBox.confirm(`删掉「${entry.term}」？删除后无法恢复。`, '删除词', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
    await store.removeEntry(entry.entry_id)
    ElMessage.success('已删除')
  } catch (err) {
    if (err === 'cancel' || err === 'close') return
    ElMessage.error(apiErrorText(err, '删除失败'))
  }
}

function openHookDialog(entry: VocabEntry) {
  hookTarget.value = entry
  hookChoice.value = ''
  hookVisible.value = true
}

async function confirmHook() {
  const target = hookTarget.value
  const choice = hookChoice.value.trim()
  if (!target) return
  if (!choice) {
    ElMessage.warning('先选一句糙话，或输入新的')
    return
  }
  const existing = gapOptions.value.find(g => g.rough === choice)
  try {
    if (existing) await store.patchEntry(target.entry_id, { gap: existing.gap_id })
    else await store.patchEntry(target.entry_id, { gap_rough: choice })
    hookVisible.value = false
    ElMessage.success('已挂上，进入待用清单')
  } catch (err) {
    ElMessage.error(apiErrorText(err, '挂上去失败'))
  }
}

async function openFormFromQuote(quoteId: number) {
  try {
    const res = await getQuoteDetail(quoteId)
    const quote = res.data as Quote
    entryPrefill.value = {
      quote: quoteId,
      source: quote.source || quote.author || '',
      example: quote.content || '',
    }
  } catch (err) {
    console.error('读取摘录失败:', err)
    ElMessage.error(apiErrorText(err, '摘录没取到，已打开空表单'))
    entryPrefill.value = { quote: quoteId, source: '', example: '' }
  }
  formVisible.value = true
}

onMounted(async () => {
  await store.fetchAll()
  const raw = route.query.quote
  if (raw !== undefined && raw !== null && raw !== '') {
    const quoteId = Number(raw)
    if (Number.isFinite(quoteId) && quoteId > 0) await openFormFromQuote(quoteId)
  }
})
</script>

<style scoped lang="scss">
.vocab-hub {
  padding: 20px 24px 40px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.page-header {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.header-left {
  display: flex;
  align-items: center;
  gap: 10px;
}

.page-title {
  margin: 0;
  font-size: 22px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.header-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.hub-alert {
  margin: 0;
}

.filter-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 16px;
}

.search-input {
  width: 320px;
  max-width: 100%;
}

.card-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.card-title {
  font-size: 15px;
  font-weight: 500;
  color: var(--el-text-color-primary);
}

.card-sub {
  margin-left: 10px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.ready-board {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: 12px;
}

.ready-card {
  padding: 12px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 10px;
  background: var(--el-fill-color-light);
}

.ready-rough {
  margin-bottom: 8px;
  font-size: 15px;
  font-weight: 500;
  color: var(--el-text-color-primary);
}

.ready-chips {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.board-empty {
  font-size: 13px;
  line-height: 1.7;
  color: var(--el-text-color-secondary);
}

.hook-tip {
  margin-bottom: 10px;
  font-size: 13px;
  color: var(--el-text-color-secondary);
}

.hook-select {
  width: 100%;
}
</style>
