<template>
  <div>
    <!-- 最近一次：用户真正想看的是「这次到底多了/少了多少」，
         而不是一张几百行的路径清单 -->
    <div v-if="latest" class="latest">
      <div class="latest-head">
        <span class="when">{{ when(latest.imported_at) }}</span>
        <span class="muted">
          {{ latest.media_name }}
          <span class="sep">·</span>
          范围 {{ latest.scope || latest.root_label || '介质根' }}
          <template v-if="latest.scanned_at">
            <span class="sep">·</span>扫描于 {{ when(latest.scanned_at) }}
          </template>
        </span>
      </div>

      <div class="grid">
        <div class="cell">
          <div class="num is-new">{{ files(latest.added_files) }}</div>
          <div class="label">新增文件</div>
          <div class="sub">{{ latest.added_items }} 条 · {{ formatMb(latest.added_mb) }}</div>
        </div>
        <div class="cell">
          <div class="num is-gone">{{ files(latest.removed_files) }}</div>
          <div class="label">本次不再出现</div>
          <div class="sub">{{ latest.removed_items }} 条 · {{ formatMb(latest.removed_mb) }}</div>
        </div>
        <div class="cell">
          <div class="num is-gone">{{ files(latest.shrunk_files) }}</div>
          <div class="label">目录内变少</div>
          <div class="sub">
            {{ latest.changed_items }} 处变了 · {{ formatMb(latest.shrunk_mb) }}
          </div>
        </div>
        <div class="cell">
          <div class="num" :class="netClass(latest.net_files)">{{ signed(latest.net_files) }}</div>
          <div class="label">净变化</div>
          <div class="sub">新增 − 不再出现 ± 目录内增减</div>
        </div>
      </div>

      <!-- 🔴 这一句是整块的关键：「不再出现」不是「我删了」 -->
      <div class="caveat">
        「不再出现」按<b>清单</b>算：改名、移到别的盘、系统外删除都会这样。
        它<b>不等于已清理</b>，也不计入「腾出」—— 真删并记过清理的才腾出。
        每条路径<b>只记一次</b>：上次已记过、这次仍不在的，不重复计数。
        <br />
        「目录内变少」是<b>目录还在、里面的文件少了</b>（整条消失的不在这里算，
        免得同一批文件记两遍）。三栏相加才等于「净变化」—— 只目录还在而文件被删一半时，
        前两栏都会是 0。
      </div>

      <!-- 旧批次的 `—` 不是「没变化」，是「当时没记上次数值」，说清楚免得被误读 -->
      <div v-if="latest.net_files === null" class="caveat">
        这一批导入时还<b>没有记</b>「净变化 / 目录内变少」—— v3.67.0 起才有这两栏。
        历史批次没存过上次的文件数，补不回来，也不拿今天的数反推一个看着合理的历史。
      </div>
    </div>

    <el-empty v-else description="还没有导入记录（导一次清单就会留下一条）" :image-size="56" />

    <div class="table-head">
      <span>每次导入</span>
      <span class="muted">点开一行，看这次是哪些目录变了、哪些整条不见了</span>
    </div>

    <el-table
      v-loading="loading"
      :data="rows"
      class="ledger-table"
      row-key="id"
      :empty-text="emptyText"
      @expand-change="onExpand"
    >
      <el-table-column type="expand">
        <template #default="{ row }">
          <div class="detail">
            <div v-if="!detailOf(row.id) || detailOf(row.id)?.loading" class="muted">
              明细加载中…
            </div>
            <div v-else-if="!detailOf(row.id)?.data" class="muted">明细取数失败</div>
            <template v-else>
              <!-- ① 目录还在、里面数变了：这是「文件被删了一批但目录没消失」的唯一落点 -->
              <div class="detail-title">
                目录内变化 {{ detailOf(row.id)?.data?.changed.total }} 处
                <span class="muted">
                  （路径还在，只是文件数/大小不等于上次；父目录含子目录，别把小字相加）
                </span>
              </div>
              <el-table
                v-if="detailOf(row.id)?.data?.changed.total"
                :data="detailOf(row.id)?.data?.changed.rows ?? []"
                size="small"
                border
              >
                <el-table-column prop="rel_path" label="路径" min-width="300">
                  <template #default="{ row: item }">
                    <span class="path">{{ item.rel_path }}</span>
                  </template>
                </el-table-column>
                <el-table-column label="文件数" width="150" align="right">
                  <template #default="{ row: item }">
                    <span class="muted">{{ files(item.before_files) }}</span>
                    <span class="arrow">→</span>
                    {{ files(item.after_files) }}
                  </template>
                </el-table-column>
                <el-table-column label="变化" width="110" align="right">
                  <template #default="{ row: item }">
                    <span class="net" :class="netClass(item.delta_files)">
                      {{ signed(item.delta_files) }}
                    </span>
                  </template>
                </el-table-column>
                <el-table-column label="大小" width="110" align="right">
                  <template #default="{ row: item }">{{ formatMb(item.after_mb) }}</template>
                </el-table-column>
              </el-table>
              <div v-else class="muted">这次没有「目录还在、里面数变了」的条目。</div>

              <!-- ② 整条路径消失 -->
              <div class="detail-title second">
                <template v-if="!detailOf(row.id)?.data?.items.total && row.removed_items > 0">
                  不再出现的明细已清空
                  <span class="muted">
                    （汇总仍记着 {{ files(row.removed_items) }} 条 —— 那是导入时落下的快照，
                    不是「这次没有」）
                  </span>
                </template>
                <template v-else>
                  不再出现的 {{ detailOf(row.id)?.data?.items.total }} 条
                  <span class="muted">
                    （按大小排序<template v-if="(detailOf(row.id)?.data?.items.total ?? 0) > (detailOf(row.id)?.data?.items.limit ?? 0)">，只列前 {{ detailOf(row.id)?.data?.items.limit }} 条</template>；新增的看「浏览」页）
                  </span>
                </template>
              </div>
              <el-table
                v-if="detailOf(row.id)?.data?.items.total"
                :data="detailOf(row.id)?.data?.items.rows ?? []"
                size="small"
                border
              >
                <el-table-column prop="rel_path" label="路径" min-width="320">
                  <template #default="{ row: item }">
                    <span class="path">{{ item.rel_path }}</span>
                  </template>
                </el-table-column>
                <el-table-column label="文件数" width="100" align="right">
                  <template #default="{ row: item }">{{ files(item.file_count) }}</template>
                </el-table-column>
                <el-table-column label="大小" width="110" align="right">
                  <template #default="{ row: item }">{{ formatMb(item.size_mb) }}</template>
                </el-table-column>
              </el-table>
              <div v-else-if="row.removed_items > 0" class="muted">
                逐条路径已经查不回来了 —— 动作流水被清理过，只剩导入时落下的汇总快照。
              </div>
              <div v-else class="muted">这次没有「不再出现」的条目。</div>
            </template>
          </div>
        </template>
      </el-table-column>

      <el-table-column label="导入时间" width="150">
        <template #default="{ row }">{{ when(row.imported_at) }}</template>
      </el-table-column>
      <el-table-column prop="media_name" label="介质" width="110" />
      <el-table-column label="范围" min-width="150">
        <template #default="{ row }">
          <span class="path">{{ row.scope || row.root_label || '介质根' }}</span>
        </template>
      </el-table-column>
      <el-table-column label="新增" width="130" align="right">
        <template #default="{ row }">
          <div class="pair">
            <span class="pair-main is-new">{{ files(row.added_files) }}</span>
            <span class="pair-sub">{{ row.added_items }} 条 · {{ formatMb(row.added_mb) }}</span>
          </div>
        </template>
      </el-table-column>
      <el-table-column label="不再出现" width="130" align="right">
        <template #default="{ row }">
          <div class="pair">
            <span class="pair-main is-gone">{{ files(row.removed_files) }}</span>
            <span class="pair-sub">{{ row.removed_items }} 条 · {{ formatMb(row.removed_mb) }}</span>
          </div>
        </template>
      </el-table-column>
      <el-table-column label="目录内变少" width="130" align="right">
        <template #default="{ row }">
          <div class="pair">
            <span class="pair-main is-gone">{{ files(row.shrunk_files) }}</span>
            <span class="pair-sub">{{ row.changed_items }} 处变了 · {{ formatMb(row.shrunk_mb) }}</span>
          </div>
        </template>
      </el-table-column>
      <el-table-column label="净变化" width="110" align="right">
        <template #default="{ row }">
          <span class="net" :class="netClass(row.net_files)">{{ signed(row.net_files) }}</span>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="76" align="center">
        <template #default="{ row }">
          <el-button link type="danger" size="small" @click="removeRow(row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>

    <div v-if="total > pageSize" class="pager">
      <el-pagination
        v-model:current-page="page"
        :page-size="pageSize"
        :total="total"
        layout="prev, pager, next"
        background
        @current-change="fetchRows"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, h, onMounted, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'

import * as api from '../api/damsApi'
import { formatFiles, formatMb, formatSignedFiles } from '../composables/useDams'
import type { DamsImportBatchDetail, DamsImportBatchRow } from '../types/damsTypes'

const props = defineProps<{ refreshToken?: number }>()

interface DetailState {
  loading: boolean
  data: DamsImportBatchDetail | null
}

const rows = ref<DamsImportBatchRow[]>([])
const details = ref<Record<number, DetailState>>({})
const total = ref(0)
const page = ref(1)
const pageSize = 10
const loading = ref(false)

const latest = computed(() => rows.value[0] ?? null)
const emptyText = computed(() => (page.value > 1 ? '这一页没有记录了' : '还没有导入记录'))

/** `2026-11-22T15:28:44.635758+08:00` → `2026-11-22 15:28`
 *  🔴 只截字符串，不过 `new Date()`：后端下发的是本地时间，
 *     转一道会按浏览器时区再挪一次，差 8 小时还看不出来。 */
function when(value: string | null | undefined): string {
  if (!value) return '—'
  return value.slice(0, 16).replace('T', ' ')
}

/** 模板里短一点；实现只在 `useDams` 一份（导入预览、动作流水共用） */
const files = formatFiles
const signed = formatSignedFiles

/** 只区分「多了」和「少了」，不判好坏：少文件可能是清理成功，也可能是丢了 */
function netClass(value: number | null | undefined): string {
  if (value === null || value === undefined || value === 0) return ''
  return value > 0 ? 'is-new' : 'is-gone'
}

async function fetchRows() {
  loading.value = true
  try {
    const resp = await api.getImportBatches({ page: page.value, page_size: pageSize })
    rows.value = resp.data.results ?? []
    total.value = resp.data.count ?? 0
    // 换页后旧的展开明细对新行无意义，留着只会串号
    details.value = {}
  } catch {
    ElMessage.error('导入记录取数失败')
    rows.value = []
    total.value = 0
  } finally {
    loading.value = false
  }
}

function detailOf(id: number): DetailState | undefined {
  return details.value[id]
}

async function onExpand(row: DamsImportBatchRow) {
  if (details.value[row.id] && !details.value[row.id].loading) return
  details.value = { ...details.value, [row.id]: { loading: true, data: null } }
  try {
    const resp = await api.getImportBatchDetail(row.id)
    details.value = {
      ...details.value,
      [row.id]: { loading: false, data: resp.data as DamsImportBatchDetail },
    }
  } catch {
    ElMessage.error('明细取数失败')
    details.value = { ...details.value, [row.id]: { loading: false, data: null } }
  }
}

function reload() {
  page.value = 1
  fetchRows()
}

/**
 * 删掉一条导入记录（导错的那次整条撤掉）。
 *
 * 🔴 后端会**连带删掉这次导入写下的「已不在」动作流水** —— 所以确认框不能
 *    只问「确定删除吗」：得把连带条数和后果都摆出来，让人看清楚再点。
 * 🔴 用的是 `h()` 而不是 HTML 字符串：文案里没有用户数据（只有数字和日期），
 *    但走 VNode 就不必开 `dangerouslyUseHTMLString`。
 */
async function removeRow(row: DamsImportBatchRow) {
  const where = row.scope || row.root_label || '介质根'
  const tip = h('div', { style: 'line-height:1.75;font-size:13px' }, [
    h('div', `导入于 ${when(row.imported_at)} · ${row.media_name} · ${where}`),
    h(
      'div',
      { style: 'margin-top:10px;font-weight:600' },
      row.action_count > 0
        ? `连带删除 ${files(row.action_count)} 条「已不在」动作流水`
        : '这条没有写下「已不在」动作流水，只删记录本身',
    ),
    h('div', { style: 'margin-top:8px' }, '数字资产台账不受影响 —— 删的只是「这次导入了什么」。'),
    row.action_count > 0
      ? h(
          'div',
          { style: 'margin-top:8px;color:var(--el-color-warning)' },
          '删掉后，下一条清单里仍然不存在的路径会被重新记一遍，并计入那一次的「不再出现」。',
        )
      : null,
  ])

  try {
    await ElMessageBox.confirm(tip, '删除这条导入记录？', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
      confirmButtonClass: 'el-button--danger',
    })
  } catch {
    return // 取消，什么都不做
  }

  try {
    const resp = await api.deleteImportBatch(row.id)
    ElMessage.success(
      resp.data.actions > 0
        ? `已删除，连带 ${files(resp.data.actions)} 条动作流水`
        : '已删除这条导入记录',
    )
    delete details.value[row.id]
    // 删空当前页就退回上一页：留在空页会显示「这一页没有记录了」，像出错了
    if (rows.value.length === 1 && page.value > 1) page.value -= 1
    await fetchRows()
  } catch {
    ElMessage.error('删除失败')
  }
}

watch(() => props.refreshToken, reload)

onMounted(fetchRows)
</script>

<style scoped lang="scss">
.latest {
  padding: 12px 14px;
  border-radius: 8px;
  background: var(--el-fill-color-lighter);
  margin-bottom: 14px;
}

.latest-head {
  display: flex;
  gap: 8px;
  align-items: baseline;
  flex-wrap: wrap;
  margin-bottom: 10px;
}

.when {
  font-weight: 600;
  font-size: 13px;
}

.muted {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.sep {
  margin: 0 4px;
}

.grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 8px;
}

.cell {
  padding: 8px 10px;
  border-radius: 6px;
  background: var(--el-bg-color);
  text-align: center;
}

.num {
  font-size: 20px;
  font-weight: 600;
  line-height: 1.3;
}

.num.is-new,
.pair-main.is-new {
  color: var(--el-color-primary);
}

.num.is-gone,
.pair-main.is-gone {
  color: var(--el-color-warning);
}

.label {
  font-size: 12px;
  color: var(--el-text-color-regular);
}

.sub {
  font-size: 11px;
  color: var(--el-text-color-secondary);
}

.caveat {
  margin-top: 10px;
  font-size: 12px;
  line-height: 1.7;
  color: var(--el-text-color-secondary);
}

.caveat b {
  color: var(--el-text-color-regular);
}

.table-head {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  font-size: 13px;
  font-weight: 600;
  margin: 4px 0 8px;
}

.table-head .muted {
  font-weight: 400;
}

.pair {
  display: flex;
  flex-direction: column;
  line-height: 1.35;
}

.pair-main {
  font-weight: 600;
}

.pair-sub {
  font-size: 11px;
  color: var(--el-text-color-secondary);
}

.net {
  font-weight: 600;
}

.path {
  font-family: var(--el-font-family-mono, monospace);
  font-size: 12px;
  word-break: break-all;
}

.detail {
  padding: 4px 12px 10px;
}

.detail-title {
  font-size: 12px;
  font-weight: 600;
  margin-bottom: 6px;
}

.detail-title.second {
  margin-top: 12px;
}

.arrow {
  margin: 0 4px;
  color: var(--el-text-color-placeholder);
}

.pager {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}
</style>
