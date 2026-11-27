<template>
  <div>
    <div class="log-bar">
      <div class="log-filters">
        <el-select v-model="actionFilter" style="width: 140px" @change="reload">
          <el-option label="全部动作" value="" />
          <el-option v-for="option in ACTION_OPTIONS" :key="option.value" :label="option.label" :value="option.value" />
        </el-select>
      </div>
      <div class="log-hint">
        每条都带「发生时」的文件数与大小 —— 快照，不随后续重扫变化
      </div>
    </div>

    <el-table v-loading="loading" :data="rows" empty-text="还没有动作记录">
      <el-table-column prop="acted_on" label="日期" width="104" />
      <el-table-column label="动作" width="90">
        <template #default="{ row }">
          <el-tag size="small" effect="plain" :type="actionTag(row.action)">{{ row.action_display }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="路径" min-width="220">
        <template #default="{ row }">
          <span class="log-path">{{ row.rel_path }}</span>
        </template>
      </el-table-column>
      <el-table-column prop="media_name" label="介质" width="118" />
      <el-table-column label="文件数" width="84" align="right">
        <template #default="{ row }">{{ formatFiles(row.file_count) }}</template>
      </el-table-column>
      <el-table-column label="大小" width="96" align="right">
        <template #default="{ row }">{{ formatMb(row.size_mb) }}</template>
      </el-table-column>
      <el-table-column label="腾出" width="92" align="right">
        <template #default="{ row }">{{ row.freed_mb === null ? '—' : formatMb(row.freed_mb) }}</template>
      </el-table-column>
      <el-table-column prop="note" label="备注" min-width="180">
        <template #default="{ row }">
          <span class="log-note">{{ row.note || '—' }}</span>
        </template>
      </el-table-column>
    </el-table>

    <div class="log-pager">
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
import { onMounted, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'

import * as api from '../api/damsApi'
import { formatFiles, formatMb } from '../composables/useDams'
import { ACTION_OPTIONS, ACTION_TAG_TYPE } from '../types/damsTypes'
import type { ActionType, DamsActionRow } from '../types/damsTypes'

const props = defineProps<{ refreshToken?: number }>()

const rows = ref<DamsActionRow[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = 20
const loading = ref(false)
const actionFilter = ref('')

function actionTag(action: ActionType) {
  return ACTION_TAG_TYPE[action] ?? 'info'
}

async function fetchRows() {
  loading.value = true
  try {
    const resp = await api.getActionList({
      action: actionFilter.value || undefined,
      page: page.value,
      page_size: pageSize,
    })
    rows.value = resp.data.results ?? []
    total.value = resp.data.count ?? 0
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

watch(() => props.refreshToken, () => {
  // 父级刷新过说明有动作/导入发生过，跟着刷一次，
  // 免得「概览变了但这张流水没变」
  fetchRows()
})

onMounted(fetchRows)
</script>

<style scoped lang="scss">
.log-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
}

.log-hint {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.log-path {
  word-break: break-all;
}

.log-note {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.log-pager {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}
</style>
