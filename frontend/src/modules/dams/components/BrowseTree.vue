<template>
  <div>
    <div class="tree-bar">
      <el-select v-model="mediaId" placeholder="选一块介质" style="width: 180px" @change="resetToRoot">
        <el-option v-for="item in mediaOptions" :key="item.id" :label="item.name" :value="item.id" />
      </el-select>

      <el-breadcrumb v-if="payload" class="crumbs" separator="/">
        <el-breadcrumb-item>
          <span class="crumb" @click="go('')">{{ payload.media_name }}</span>
        </el-breadcrumb-item>
        <el-breadcrumb-item v-for="crumb in payload.breadcrumbs" :key="crumb.rel_path">
          <span class="crumb" @click="go(crumb.rel_path)">{{ crumb.name }}</span>
        </el-breadcrumb-item>
      </el-breadcrumb>

      <div v-if="payload" class="tree-summary">
        本层 {{ payload.summary.local_count }} 个 · 未判 {{ payload.summary.local_unjudged }} 个 ·
        合计 {{ formatMb(payload.summary.local_size_mb) }}
      </div>

      <el-button size="small" :icon="Plus" :disabled="!mediaId" @click="manualVisible = true">
        手工新增
      </el-button>
      <el-button
        size="small"
        type="danger"
        plain
        :disabled="!selected.length"
        @click="removeRows(selected.map(row => row.id as number))"
      >
        删除选中{{ selected.length ? `（${selected.length}）` : '' }}
      </el-button>
    </div>

    <el-table
      ref="tableRef"
      v-loading="loading"
      :data="payload?.rows ?? []"
      class="tree-table"
      :empty-text="emptyText"
      @selection-change="onSelectionChange"
    >
      <!-- 虚拟节点没有数据库行，选了也删不了 —— 直接不给勾 -->
      <el-table-column type="selection" width="42" :selectable="canSelect" />
      <el-table-column label="目录" min-width="260">
        <template #default="{ row }">
          <span
            class="node-name"
            :class="{ 'is-enter': row.has_children, 'is-gone': row.vanished }"
            @click="row.has_children && go(row.rel_path)"
          >
            {{ row.kind === 'file' && row.name === '.' ? '（本层散文件）' : row.name }}
            <el-icon v-if="row.has_children" class="node-arrow"><ArrowRight /></el-icon>
            <el-tag v-if="row.vanished" size="small" type="info" effect="plain">已不在</el-tag>
          </span>
        </template>
      </el-table-column>
      <el-table-column label="直接大小" width="100" align="right">
        <template #default="{ row }">{{ formatMb(row.own_size_mb) }}</template>
      </el-table-column>
      <el-table-column label="递归大小" width="100" align="right">
        <template #default="{ row }">{{ formatMb(row.size_mb) }}</template>
      </el-table-column>
      <el-table-column label="文件数" width="90" align="right">
        <template #default="{ row }">{{ row.file_count ?? '—' }}</template>
      </el-table-column>
      <el-table-column label="最后修改" width="110">
        <template #default="{ row }">{{ row.last_modified_on ?? '—' }}</template>
      </el-table-column>
      <el-table-column label="重要" width="116">
        <template #default="{ row }">
          <el-select
            v-if="!row.virtual && row.importance"
            :model-value="row.importance"
            size="small"
            @change="(v: Importance) => setImportance(row, v)"
          >
            <el-option
              v-for="o in IMPORTANCE_OPTIONS"
              :key="o.value"
              :label="o.label"
              :value="o.value"
            />
          </el-select>
          <span v-else class="cell-dash">—</span>
        </template>
      </el-table-column>
      <el-table-column label="判决" width="140">
        <template #default="{ row }">
          <!-- 两种虚拟节点都不可判（库里没有这一条），但原因不同：
               盘：清单里本来就没有「E:」这条
               缺本层：这一层目录从没进过台账 —— 只扫过它下面的子目录时就是这样，
                      想在这层判「留 / 清」得先扫它自己 -->
          <template v-if="row.virtual">
            <el-tag
              size="small"
              effect="plain"
              type="info"
              :title="row.virtual_kind === 'missing'
                ? '这一层没有自己的台账记录，只能进去看下级'
                : '盘不是一个目录，判不了它本身'"
            >
              {{ row.virtual_kind === 'missing' ? '缺本层' : '盘' }}
            </el-tag>
            <span v-if="row.judged_below" class="below-note">内含 {{ row.judged_below }}</span>
          </template>
          <template v-else>
            <el-tag size="small" effect="plain" :type="tagType(row.effective)">
              {{ verdictLabel(row.effective) }}
            </el-tag>
            <span v-if="row.verdict === 'unjudged' && row.effective !== 'unjudged'" class="inherit-note">
              继承
            </span>
            <span v-if="row.judged_below" class="below-note">内含 {{ row.judged_below }}</span>
          </template>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="196" align="right">
        <template #default="{ row }">
          <el-button v-if="!row.virtual" size="small" @click="openDecide(row)">判</el-button>
          <el-button v-if="row.has_children" size="small" text @click="go(row.rel_path)">进去</el-button>
          <!-- 删的是台账记录，不是磁盘文件：导错的清单、旧脚本产物靠它清掉 -->
          <el-button v-if="!row.virtual" size="small" type="danger" text @click="removeRows([row.id])">
            删
          </el-button>
        </template>
      </el-table-column>
    </el-table>

    <ManualResourceDialog
      v-model:visible="manualVisible"
      :media-id="mediaId"
      :media-name="payload?.media_name"
      :prefix="prefix"
      @created="fetchTree"
    />
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { ArrowRight, Plus } from '@element-plus/icons-vue'

import * as api from '../api/damsApi'
import ManualResourceDialog from './ManualResourceDialog.vue'
import { formatMb, type DecideTarget } from '../composables/useDams'
import { IMPORTANCE_OPTIONS, VERDICT_LABELS, VERDICT_TAG_TYPE } from '../types/damsTypes'
import type { DeleteReport, Importance, TreePayload, TreeRow, Verdict } from '../types/damsTypes'

// 表格插槽里的 `row` 是 any，直接拿它索引 `Record<Verdict, ...>` 会报 TS7053。
// 收口成两个函数，顺便把「未知值」兜住（后端加枚举时前端不至于白屏）
function tagType(value: string): 'info' | 'success' | 'danger' | 'warning' {
  return VERDICT_TAG_TYPE[value as Verdict] ?? 'info'
}

function verdictLabel(value: string): string {
  return VERDICT_LABELS[value as Verdict] ?? '—'
}

const props = defineProps<{
  initialMedia: number | null
  mediaOptions: Array<{ id: number; name: string }>
}>()

const emit = defineEmits<{
  decide: [DecideTarget]
  changed: []
}>()

const mediaId = ref<number | null>(props.initialMedia)
const prefix = ref('')
const payload = ref<TreePayload | null>(null)
const loading = ref(false)
const manualVisible = ref(false)
const tableRef = ref()
const selected = ref<TreeRow[]>([])

const emptyText = computed(() => (
  mediaId.value ? '这一层没有目录（或还没扫描过）' : '先选一块介质'
))

async function fetchTree() {
  if (!mediaId.value) {
    payload.value = null
    return
  }
  loading.value = true
  try {
    const resp = await api.getTree(mediaId.value, prefix.value)
    payload.value = resp.data as TreePayload
    // 换层 / 刷新之后旧选择已经没有意义（那些行可能不在本层了）
    selected.value = []
    tableRef.value?.clearSelection()
  } catch {
    ElMessage.error('取数失败')
    payload.value = null
  } finally {
    loading.value = false
  }
}

function go(next: string) {
  prefix.value = next
  fetchTree()
}

function canSelect(row: TreeRow) {
  // 虚拟节点（盘 / 缺本层）没有数据库行，选了也删不了
  return !row.virtual
}

function onSelectionChange(rows: TreeRow[]) {
  selected.value = rows
}

/**
 * 删台账记录 —— 不是清磁盘、也不是判决。
 *
 * 先 `dry_run` 拿影响范围：会连带删多少下级、有没有判过的删不了。
 * 判过的一律整批拒绝（后端 409）：部分成功会留下残缺子树，人还以为删干净了。
 */
async function removeRows(ids: number[]) {
  if (!ids.length) return

  let preview: DeleteReport
  try {
    preview = (await api.deleteResources(ids, true)).data as DeleteReport
  } catch {
    ElMessage.error('取删除预览失败')
    return
  }

  if (preview.blocked.length) {
    const names = preview.blocked.slice(0, 5).map(item => item.rel_path).join('、')
    const more = preview.blocked.length > 5 ? ' 等' : ''
    ElMessageBox.alert(
      `${preview.blocked.length} 条已经判过，不能删：${names}${more}。` +
      '把它们移出选择后再删 —— 判过的记录是历史，删了就查不到当时为什么留。',
      '这几条删不了',
      { type: 'warning', confirmButtonText: '知道了' },
    )
    return
  }

  const total = preview.roots.length + preview.descendants.length
  const head = preview.descendants.length
    ? `将删除 ${total} 条记录（含 ${preview.descendants.length} 条下级）。`
    : `将删除 ${total} 条记录。`
  try {
    await ElMessageBox.confirm(
      `${head}只删台账记录，磁盘上的文件不动。下次导入清单会重新加回来。`,
      '删除台账记录',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' },
    )
  } catch {
    return
  }

  try {
    const report = (await api.deleteResources(ids, false)).data as DeleteReport
    ElMessage.success(`已删除 ${report.deleted} 条记录`)
    selected.value = []
    tableRef.value?.clearSelection()
    await fetchTree()
    emit('changed')
  } catch {
    ElMessage.error('删除失败')
  }
}

function resetToRoot() {
  prefix.value = ''
  fetchTree()
}

function openDecide(row: TreeRow) {
  // 盘节点没有数据库行（后端合成的），按钮本来就不显示；这里再挡一次，
  // 免得以后有人给它加按钮，拿着 null 去打 /decide/ 拿到 404
  if (row.id === null) return
  emit('decide', {
    id: row.id,
    rel_path: row.rel_path,
    size_mb: row.size_mb,
    verdict: row.verdict,
    title_key: undefined,
    review_on: row.review_on,
    verdict_reason: row.verdict_reason,
    media_name: payload.value?.media_name,
  })
}

/** 改重要程度 —— 独立写入口，不与判决耦合。改完本地回写，不整页刷新。 */
async function setImportance(row: TreeRow, value: Importance) {
  if (row.id === null) return
  try {
    await api.setImportance(row.id, value)
    row.importance = value
    ElMessage.success('已标记重要程度')
  } catch {
    ElMessage.error('标记失败')
  }
}

watch(() => props.initialMedia, (next) => {
  if (next !== mediaId.value) {
    mediaId.value = next
    resetToRoot()
  }
})

onMounted(fetchTree)

defineExpose({ reload: fetchTree })
</script>

<style scoped lang="scss">
.tree-bar {
  display: flex;
  gap: 12px;
  align-items: center;
  margin-bottom: 10px;
  flex-wrap: wrap;
}

.crumbs {
  flex: 1;
  min-width: 200px;
}

.crumb {
  cursor: pointer;
  color: var(--el-color-primary);
}

.tree-summary {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.node-name {
  display: inline-flex;
  gap: 4px;
  align-items: center;
  word-break: break-all;
}

.node-name.is-enter {
  cursor: pointer;
  color: var(--el-color-primary);
}

/* 已不再出现：磁盘上没了、台账还留着（判过是历史）。置灰区分于真实存在的目录 */
.node-name.is-gone {
  color: var(--el-text-color-placeholder);
}

.node-arrow {
  font-size: 12px;
}

.inherit-note {
  margin-left: 6px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.below-note {
  margin-left: 6px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.cell-dash {
  color: var(--el-text-color-secondary);
}
</style>
