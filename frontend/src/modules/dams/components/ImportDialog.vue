<template>
  <el-dialog
    :model-value="visible"
    :title="`导入清单${media ? ` · ${media.name}` : ''}`"
    width="640px"
    :close-on-click-modal="false"
    @update:model-value="(v: boolean) => emit('update:visible', v)"
  >
    <div class="row">
      <input ref="fileInput" type="file" accept=".json,application/json" class="hidden-input" @change="onFile" />
      <el-button :icon="FolderOpened" @click="fileInput?.click()">选清单文件</el-button>
      <span class="file-name">{{ fileName || '还没选（dams_scan.py 产出的 manifest.json）' }}</span>
    </div>

    <div class="field-note">
      先出预览、再确认写库。预览不写任何数据 —— 看一眼「消失」和「清过又出现」两项再决定。
    </div>

    <div v-if="parsing" class="loading-block">解析中…</div>

    <div v-else-if="preview" class="report">
      <div class="report-head">
        清单 {{ preview.entry_count }} 条
        <span v-if="preview.scanned_at" class="muted">· 扫描于 {{ preview.scanned_at }}</span>
        <el-tag v-if="preview.dry_run" size="small" type="warning" effect="plain">预览，未写库</el-tag>
        <el-tag v-else size="small" type="success" effect="plain">已写入</el-tag>
      </div>

      <div v-if="preview.prefix" class="volume-line">
        <el-tag size="small" effect="dark" type="info">{{ preview.root_label }}</el-tag>
        <span>
          这份清单来自 <b>{{ preview.root_label }}</b> 盘，导入后路径形如
          <code>{{ preview.prefix }}影视</code>
          <template v-if="preview.scope && preview.scope !== preview.prefix">
            　只扫了 <code>{{ preview.scope }}</code> 这一段，
            差异也只与这一段里的旧记录比 —— 盘上其余部分不动
          </template>
          <template v-else>　差异只与这个盘的旧记录比</template>
        </span>
      </div>
      <div v-else class="volume-line is-plain">
        <span>
          这份清单<b>没带盘标签</b> —— 路径按介质根原样落库。
          旧版脚本扫出来的清单就是这种；升级脚本后重扫一份，就能分清是哪个盘。
        </span>
      </div>

      <div class="counts">
        <div class="count-cell">
          <div class="count-num is-new">{{ preview.stats.added_items }}</div>
          <div class="count-label">新增条数</div>
          <div class="count-sub">
            {{ formatFiles(preview.stats.added_files) }} 个文件 · {{ formatMb(preview.stats.added_mb) }}
          </div>
        </div>
        <div class="count-cell">
          <div class="count-num is-gone">{{ formatFiles(preview.stats.shrunk_files) }}</div>
          <div class="count-label">目录内变少</div>
          <div class="count-sub">个文件 · 共 {{ preview.stats.changed_items }} 处变了</div>
        </div>
        <div class="count-cell">
          <div class="count-num">{{ preview.stats.unchanged_items }}</div>
          <div class="count-label">未变</div>
          <div class="count-sub">条</div>
        </div>
        <div class="count-cell">
          <div class="count-num is-gone">{{ preview.stats.removed_items }}</div>
          <div class="count-label">本次不再出现</div>
          <div class="count-sub">
            {{ formatFiles(preview.stats.removed_files) }} 个文件 · {{ formatMb(preview.stats.removed_mb) }}
          </div>
          <!-- 只说「仍然不在」多少条，不说「又消失」—— 上次已记过的不再重复记账 -->
          <div v-if="preview.removed_repeat" class="count-note">
            另有 {{ preview.removed_repeat }} 条仍然不在（已记过，不重复）
          </div>
        </div>
      </div>

      <div class="net-line">
        净变化
        <b :class="netClass(preview.stats.net_files)">{{ formatSignedFiles(preview.stats.net_files) }}</b>
        个文件
        <span class="muted">
          （新增 − 不再出现 ± 目录内增减。目录没变、里面的文件删了一半时，
          前两栏都是 0，只有这一栏会动）
        </span>
      </div>

      <div v-if="preview.resurfaced.length" class="warn-box">
        <div class="warn-title">⚠️ {{ preview.resurfaced.length }} 条你记过清理、这次又在了</div>
        <div class="warn-body">重复下载，或上次没删干净。看名字自己认一下：</div>
        <div v-for="rel in preview.resurfaced.slice(0, 8)" :key="rel" class="path-line">{{ rel }}</div>
        <div v-if="preview.resurfaced.length > 8" class="muted">
          …另有 {{ preview.resurfaced.length - 8 }} 条
        </div>
      </div>

      <div v-if="preview.auto_deleted.length" class="warn-box">
        <div class="warn-title">将自动删除台账 {{ preview.auto_deleted.length }} 条（未判的消失目录）</div>
        <div class="warn-body">
          磁盘上已经没了、也没判过 —— 确认后从台账删掉，浏览列表不再显示。
        </div>
        <div v-for="rel in preview.auto_deleted.slice(0, 5)" :key="rel" class="path-line">{{ rel }}</div>
        <div v-if="preview.auto_deleted.length > 5" class="muted">
          …另有 {{ preview.auto_deleted.length - 5 }} 条
        </div>
      </div>

      <div v-if="preview.vanished_kept.length" class="plain-box">
        <div class="warn-title">保留并标「已不在」 {{ preview.vanished_kept.length }} 条（判过 / 有历史）</div>
        <div class="warn-body">
          你判过它们（留 / 清 / 待定），结论不该被一次扫描覆盖 —— 台账留着，浏览里标灰。
        </div>
        <div v-for="rel in preview.vanished_kept.slice(0, 5)" :key="rel" class="path-line">{{ rel }}</div>
        <div v-if="preview.vanished_kept.length > 5" class="muted">
          …另有 {{ preview.vanished_kept.length - 5 }} 条
        </div>
      </div>

      <div v-if="preview.similar.length" class="plain-box">
        <div class="warn-body">
          另有 {{ preview.similar.length }} 条名字像你清过的东西（只是提示，目录名不可靠）：
        </div>
        <div v-for="row in preview.similar.slice(0, 5)" :key="row.rel_path" class="path-line">
          {{ row.rel_path }} ≈ {{ row.title_key }}
        </div>
      </div>
    </div>

    <template #footer>
      <el-button @click="emit('update:visible', false)">关闭</el-button>
      <el-button
        v-if="manifest && (!preview || preview.dry_run)"
        type="primary"
        :loading="busy"
        :disabled="!manifest"
        @click="commit"
      >
        确认导入
      </el-button>
      <el-button v-else-if="preview && !preview.dry_run" type="primary" @click="emit('update:visible', false)">
        完成
      </el-button>
    </template>
  </el-dialog>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { FolderOpened } from '@element-plus/icons-vue'

import * as api from '../api/damsApi'
import { apiErrorText } from '@/shared/utils/apiError'
import { formatFiles, formatMb, formatSignedFiles } from '../composables/useDams'
import type { ImportReport, MediaStat } from '../types/damsTypes'

const props = defineProps<{
  visible: boolean
  media: MediaStat | null
}>()

const emit = defineEmits<{ 'update:visible': [boolean]; changed: [] }>()

const fileInput = ref<HTMLInputElement | null>(null)
const fileName = ref('')
const manifest = ref<unknown>(null)
const preview = ref<ImportReport | null>(null)
const parsing = ref(false)
const busy = ref(false)

/** 净变化只分「多了 / 少了」，不判好坏：少文件可能是清理成功，也可能是丢了 */
function netClass(value: number | null): string {
  if (value === null || value === 0) return ''
  return value > 0 ? 'is-new' : 'is-gone'
}

function reset() {
  fileName.value = ''
  manifest.value = null
  preview.value = null
  parsing.value = false
  busy.value = false
  if (fileInput.value) fileInput.value.value = ''
}

async function onFile(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  if (!props.media) {
    ElMessage.warning('先选一块介质')
    return
  }

  fileName.value = file.name
  parsing.value = true
  preview.value = null
  manifest.value = null
  try {
    const text = await file.text()
    let parsed: unknown
    try {
      parsed = JSON.parse(text)
    } catch {
      ElMessage.error('这个文件不是合法 JSON')
      return
    }
    manifest.value = parsed
    // 先预览：dry_run 一个字都不写库
    const resp = await api.importManifest(props.media.id, parsed, true)
    preview.value = resp.data
  } catch (err) {
    manifest.value = null
    ElMessage.error(apiErrorText(err, '读不了这份清单'))
  } finally {
    parsing.value = false
  }
}

async function commit() {
  if (!props.media || !manifest.value) return
  busy.value = true
  try {
    const resp = await api.importManifest(props.media.id, manifest.value, false)
    preview.value = resp.data
    emit('changed')
    const stats = resp.data.stats
    const deleted = resp.data.auto_deleted?.length || 0
    ElMessage.success(
      `已导入：新增 ${stats.added_items} 条 / ${formatFiles(stats.added_files)} 个文件，`
      + `不再出现 ${stats.removed_items} 条` + (deleted ? `，自动删台账 ${deleted} 条` : ''),
    )
  } catch (err) {
    ElMessage.error(apiErrorText(err, '导入失败'))
  } finally {
    busy.value = false
  }
}

watch(() => props.visible, (open) => {
  if (open) reset()
})
</script>

<style scoped lang="scss">
.row {
  display: flex;
  gap: 10px;
  align-items: center;
}

.hidden-input {
  display: none;
}

.file-name {
  font-size: 12px;
  color: var(--el-text-color-secondary);
  word-break: break-all;
}

.field-note {
  margin: 8px 0 14px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
  line-height: 1.7;
}

.report-head {
  display: flex;
  gap: 8px;
  align-items: center;
  font-size: 13px;
  margin-bottom: 10px;
}

.muted {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.volume-line {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  padding: 8px 10px;
  margin-bottom: 12px;
  border-radius: 6px;
  background: var(--el-color-primary-light-9);
  font-size: 12px;
  line-height: 1.7;
  color: var(--el-text-color-regular);
}

.volume-line.is-plain {
  background: var(--el-fill-color-lighter);
  color: var(--el-text-color-secondary);
}

.volume-line code {
  padding: 1px 5px;
  border-radius: 3px;
  background: var(--el-fill-color);
  font-size: 11px;
}

.counts {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 8px;
  margin-bottom: 12px;
}

.count-cell {
  padding: 8px 10px;
  border-radius: 6px;
  background: var(--el-fill-color-lighter);
  text-align: center;
}

.count-num {
  font-size: 18px;
  font-weight: 600;
  line-height: 1.3;
}

.count-num.is-new {
  color: var(--el-color-primary);
}

.count-num.is-gone {
  color: var(--el-color-warning);
}

.count-label {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.count-sub {
  margin-top: 2px;
  font-size: 11px;
  color: var(--el-text-color-secondary);
}

/* 「仍然不在」是补充说明，比主数字更弱：它不是本次变化 */
.count-note {
  margin-top: 4px;
  font-size: 11px;
  line-height: 1.4;
  color: var(--el-text-color-placeholder);
}

.net-line {
  margin: -4px 0 12px;
  font-size: 12px;
  color: var(--el-text-color-regular);
}

.net-line b.is-new {
  color: var(--el-color-primary);
}

.net-line b.is-gone {
  color: var(--el-color-warning);
}

.warn-box,
.plain-box {
  padding: 8px 10px;
  border-radius: 6px;
  margin-bottom: 10px;
  font-size: 12px;
  line-height: 1.7;
}

.warn-box {
  background: var(--el-color-warning-light-9);
  border: 1px solid var(--el-color-warning-light-5);
}

.plain-box {
  background: var(--el-fill-color-lighter);
}

.warn-title {
  font-weight: 600;
  margin-bottom: 2px;
}

.warn-body {
  color: var(--el-text-color-regular);
}

.path-line {
  font-family: var(--el-font-family-mono, monospace);
  word-break: break-all;
  color: var(--el-text-color-regular);
}

.loading-block {
  padding: 20px 0;
  text-align: center;
  font-size: 13px;
  color: var(--el-text-color-secondary);
}
</style>
