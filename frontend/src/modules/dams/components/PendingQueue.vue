<template>
  <div>
    <div class="queue-bar">
      <div class="queue-filters">
        <el-select v-model="mediaFilter" placeholder="全部介质" clearable style="width: 160px" @change="reload">
          <el-option v-for="item in mediaOptions" :key="item.id" :label="item.name" :value="item.id" />
        </el-select>
        <el-input
          v-model="keyword"
          placeholder="按路径或归一化名搜"
          clearable
          style="width: 240px"
          :prefix-icon="Search"
          @keyup.enter="reload"
          @clear="reload"
        />
        <el-button @click="reload">查询</el-button>
      </div>
      <div class="queue-total">共 {{ total }} 条待判 · 按大小降序（先处理大的）</div>
    </div>

    <el-table v-loading="loading" :data="rows" class="queue-table" empty-text="没有待判决的目录">
      <el-table-column label="目录" min-width="260">
        <template #default="{ row }">
          <div class="path-cell">
            <span class="path-text">{{ row.rel_path }}</span>
            <span v-if="row.title_key" class="path-key">{{ row.title_key }}</span>
          </div>
        </template>
      </el-table-column>
      <el-table-column prop="media_name" label="介质" width="110" />
      <el-table-column label="大小" width="100" align="right">
        <template #default="{ row }">{{ formatMb(row.size_mb) }}</template>
      </el-table-column>
      <el-table-column label="文件数" width="90" align="right">
        <template #default="{ row }">{{ row.file_count ?? '—' }}</template>
      </el-table-column>
      <el-table-column label="最后修改" width="110">
        <template #default="{ row }">{{ row.last_modified_on ?? '—' }}</template>
      </el-table-column>
      <el-table-column label="判决" width="236" align="right">
        <template #default="{ row }">
          <el-button size="small" type="success" plain @click="quick(row, 'keep')">留</el-button>
          <el-button size="small" type="danger" plain @click="quick(row, 'purge')">清</el-button>
          <el-button size="small" @click="openDecide(row)">待定…</el-button>
        </template>
      </el-table-column>
    </el-table>

    <div class="queue-pager">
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
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Search } from '@element-plus/icons-vue'

import * as api from '../api/damsApi'
import { formatMb, type DecideTarget } from '../composables/useDams'
import type { DamsResource } from '../types/damsTypes'

const props = defineProps<{ mediaOptions: Array<{ id: number; name: string }> }>()

const emit = defineEmits<{
  decide: [DecideTarget]
  changed: []
}>()

const rows = ref<DamsResource[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = 20
const loading = ref(false)
const mediaFilter = ref<number | null>(null)
const keyword = ref('')

const currentMedia = computed(() => mediaFilter.value ?? undefined)

async function fetchRows() {
  loading.value = true
  try {
    const resp = await api.getResourceList({
      media: currentMedia.value,
      verdict: 'unjudged',
      search: keyword.value.trim() || undefined,
      page: page.value,
      page_size: pageSize,
    })
    const data = resp.data
    rows.value = data.results ?? []
    total.value = data.count ?? 0
  } catch {
    ElMessage.error('取数失败')
    rows.value = []
    total.value = 0
  } finally {
    loading.value = false
  }
}

function reload() {
  page.value = 1
  fetchRows()
}

async function quick(row: DamsResource, verdict: 'keep' | 'purge') {
  // 快捷判决也要归一化名：用路径最后一段当起点，判完可以在弹窗里改
  const titleKey = row.title_key || row.rel_path.split('/').pop() || row.rel_path
  try {
    await api.decideResource(row.id, { verdict, title_key: titleKey })
    ElMessage.success(verdict === 'keep' ? '记为留' : '记为清')
    emit('changed')
    fetchRows()
  } catch (error: unknown) {
    const data = (error as { response?: { data?: { code?: string; detail?: string } } })?.response?.data
    if (data?.code === 'kept_descendants') {
      // 下面有判过要留的 —— 交给弹窗展示拦截清单，别在这里只弹一句红字
      openDecide(row)
      ElMessage.warning('这块下面有要留的东西，看清单再决定')
      return
    }
    ElMessage.error(data?.detail || '保存失败')
  }
}

function openDecide(row: DamsResource) {
  emit('decide', {
    id: row.id,
    rel_path: row.rel_path,
    size_mb: row.size_mb,
    verdict: row.verdict,
    title_key: row.title_key,
    review_on: row.review_on,
    verdict_reason: row.verdict_reason,
    media_name: row.media_name,
  })
}

onMounted(fetchRows)

defineExpose({ reload })
</script>

<style scoped lang="scss">
.queue-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 10px;
}

.queue-filters {
  display: flex;
  gap: 8px;
  align-items: center;
}

.queue-total {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.path-cell {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.path-text {
  word-break: break-all;
}

.path-key {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.queue-pager {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}
</style>
