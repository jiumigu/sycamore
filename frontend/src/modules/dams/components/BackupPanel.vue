<template>
  <div v-loading="loading" class="backup-panel">
    <!-- 空态：没有主介质 -->
    <div v-if="!data.primary_media.length" class="empty-guide">
      <div class="empty-title">还没指定「主介质」</div>
      <div>备份跟踪只盯「正本」所在的那块盘。去「概览 → 介质」编辑，把正本盘上的「主介质」开关打开。</div>
    </div>

    <template v-else>
      <!-- 小结 -->
      <div class="backup-summary">
        <span class="summary-label">
          主介质：<b>{{ primaryNames }}</b>
        </span>
        <span class="summary-stat is-danger">极重要未备份 {{ data.summary.critical_unbacked }}</span>
        <span class="summary-stat is-danger">极重要过期 {{ data.summary.critical_stale }}</span>
        <span class="summary-stat is-warn">一般未备份 {{ data.summary.normal_unbacked }}</span>
        <span class="summary-stat is-warn">一般过期 {{ data.summary.normal_stale }}</span>
      </div>

      <!-- 红色警报 -->
      <section v-if="data.alerts.length" class="backup-block is-alert">
        <div class="block-title">红色警报 · 极重要（{{ data.alerts.length }}）</div>
        <div v-for="e in data.alerts" :key="e.id" class="backup-row">
          <div class="row-main">
            <span class="row-path">{{ e.rel_path }}</span>
            <span class="row-meta">
              {{ e.media_name }} · {{ formatMb(e.size_mb) }}
              <template v-if="e.state === 'stale'">
                · 备份落后 <b class="is-danger">{{ e.days_stale }} 天</b>
                <template v-if="e.copy_media.length"> · 副本在 {{ e.copy_media.join('、') }}</template>
              </template>
              <template v-else>· 没找到副本</template>
            </span>
          </div>
          <el-button size="small" @click="mark(e)">标记已备份</el-button>
        </div>
      </section>

      <!-- 淡提示 -->
      <section v-if="data.warnings.length" class="backup-block is-warn">
        <div class="block-title">一般 · 丢了可惜（{{ data.warnings.length }}）</div>
        <div v-for="e in data.warnings" :key="e.id" class="backup-row">
          <div class="row-main">
            <span class="row-path">{{ e.rel_path }}</span>
            <span class="row-meta">
              {{ e.media_name }} · {{ formatMb(e.size_mb) }}
              <template v-if="e.state === 'stale'">
                · 备份落后 {{ e.days_stale }} 天
                <template v-if="e.copy_media.length"> · 副本在 {{ e.copy_media.join('、') }}</template>
              </template>
              <template v-else>· 没找到副本</template>
            </span>
          </div>
          <el-button size="small" @click="mark(e)">标记已备份</el-button>
        </div>
      </section>

      <!-- 已达标（折叠） -->
      <el-collapse v-if="data.ok.length" class="backup-ok">
        <el-collapse-item :title="`已备份且新鲜（${data.ok.length}）`" name="ok">
          <div v-for="e in data.ok" :key="e.id" class="ok-row">
            <span class="row-path">{{ e.rel_path }}</span>
            <span class="row-meta">
              {{ e.media_name }} · {{ formatMb(e.size_mb) }}
              <template v-if="e.copy_media.length"> · 副本在 {{ e.copy_media.join('、') }}</template>
            </span>
          </div>
        </el-collapse-item>
      </el-collapse>

      <div v-if="!data.alerts.length && !data.warnings.length && !data.ok.length" class="all-clear">
        主介质里没有需要盯备份的内容 —— 把重要程度标成「极重要 / 一般」的才会出现在这里。
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'

import * as api from '../api/damsApi'
import { formatMb } from '../composables/useDams'
import type { BackupEntry, BackupPayload } from '../types/damsTypes'

const loading = ref(false)
const data = ref<BackupPayload>({
  primary_media: [],
  summary: { critical_unbacked: 0, critical_stale: 0, normal_unbacked: 0, normal_stale: 0 },
  alerts: [],
  warnings: [],
  ok: [],
})

const primaryNames = computed(() => data.value.primary_media.map(m => m.name).join('、') || '无')

async function fetchData() {
  loading.value = true
  try {
    const resp = await api.getBackup()
    data.value = resp.data
  } catch {
    ElMessage.error('备份跟踪取数失败')
  } finally {
    loading.value = false
  }
}

async function mark(entry: BackupEntry) {
  try {
    await api.markBackedUp(entry.id)
    ElMessage.success('已记「今天备份过」')
    await fetchData()
  } catch {
    ElMessage.error('标记失败')
  }
}

onMounted(fetchData)

defineExpose({ reload: fetchData })
</script>

<style scoped lang="scss">
.backup-panel {
  padding: 4px 0;
}

.empty-guide {
  padding: 24px 16px;
  border: 1px dashed var(--el-border-color);
  border-radius: 8px;
  font-size: 13px;
  line-height: 1.9;
  color: var(--el-text-color-secondary);
}

.empty-title {
  margin-bottom: 4px;
  font-size: 14px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.backup-summary {
  display: flex;
  gap: 16px;
  align-items: center;
  flex-wrap: wrap;
  margin-bottom: 14px;
  font-size: 13px;
}

.summary-label b {
  color: var(--el-color-primary);
}

.summary-stat {
  padding: 2px 10px;
  border-radius: 12px;
  background: var(--el-fill-color);
  color: var(--el-text-color-regular);
}

.summary-stat.is-danger {
  background: var(--el-color-danger-light-9);
  color: var(--el-color-danger);
}

.summary-stat.is-warn {
  background: var(--el-color-warning-light-9);
  color: var(--el-color-warning);
}

.backup-block {
  margin-bottom: 14px;
  padding: 12px 14px;
  border-radius: 8px;
}

.backup-block.is-alert {
  border: 1px solid var(--el-color-danger-light-5);
  background: var(--el-color-danger-light-9);
}

.backup-block.is-warn {
  border: 1px solid var(--el-color-warning-light-5);
  background: var(--el-color-warning-light-9);
}

.block-title {
  margin-bottom: 8px;
  font-size: 13px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.backup-row {
  display: flex;
  gap: 12px;
  align-items: center;
  padding: 6px 0;
  border-top: 1px dashed var(--el-border-color-lighter);
}

.row-main {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.row-path {
  font-weight: 500;
  word-break: break-all;
}

.row-meta {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.row-meta .is-danger {
  color: var(--el-color-danger);
}

.backup-ok {
  margin-top: 4px;
}

.ok-row {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 4px 8px;
  font-size: 13px;
}

.all-clear {
  padding: 16px;
  font-size: 13px;
  color: var(--el-text-color-secondary);
}
</style>
