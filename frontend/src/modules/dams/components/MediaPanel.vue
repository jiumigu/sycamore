<template>
  <div>
    <div class="media-toolbar">
      <el-button size="small" :icon="Plus" @click="openCreate">新增介质</el-button>
    </div>

    <div class="media-grid">
      <div v-for="item in media" :key="item.id" class="media-card">
        <div class="media-head">
          <span class="media-name">{{ item.name }}</span>
          <el-tag size="small" effect="plain" type="info">{{ item.media_type_display }}</el-tag>
          <el-tag v-if="item.is_primary" size="small" effect="plain" type="primary">主</el-tag>
          <el-tag v-if="item.is_single_point" size="small" effect="plain" type="warning">单点</el-tag>
          <el-tag v-if="!item.is_available" size="small" effect="plain" type="danger">不可用</el-tag>
        </div>

        <div class="media-rows">
          <div class="media-row">
            <span>容量</span>
            <span>{{ formatMb(item.capacity_mb) }}</span>
          </div>
          <div class="media-row">
            <span>已登记</span>
            <span>{{ formatMb(item.registered_mb) }}</span>
          </div>
          <div class="media-row">
            <span>盲区</span>
            <span :class="{ 'is-empty': item.blind_mb === null }">
              {{ item.blind_mb === null ? '—（没填容量）' : formatMb(item.blind_mb) }}
            </span>
          </div>
          <!-- 填了容量但登记量超了：三块盘合进一块介质时最常见。
               不单独说一句，盲区会停在 0，看起来像「刚好装满」 -->
          <div v-if="item.over_capacity" class="media-row is-warn">
            <span>登记量已超容量 {{ formatMb(item.over_mb) }}，容量可能只填了一块盘</span>
          </div>
          <div class="media-row">
            <span>资源条数</span>
            <span>{{ item.resource_count }}</span>
          </div>
          <div class="media-row">
            <span>文件数量</span>
            <span :class="{ 'is-empty': item.file_count === null }">
              {{ item.file_count === null ? '—' : item.file_count }}
            </span>
          </div>
        </div>

        <!-- 一台机器多块盘时，逐盘给一行：不然「已登记 3000 GB」看不出是哪块盘的 -->
        <div v-if="hasVolumes(item)" class="media-volumes">
          <span class="vol-label">盘</span>
          <span
            v-for="v in item.volumes.filter(v => v.label)"
            :key="v.label"
            class="vol-chip"
            :title="`${v.unjudged} 条未判${v.last_scanned ? ` · 扫于 ${v.last_scanned}` : ' · 从未扫描'}`"
          >
            <b>{{ v.label }}</b> {{ v.count }} 条
          </span>
        </div>

        <div v-if="item.note" class="media-note">{{ item.note }}</div>

        <div class="media-foot">
          <span>{{ item.scan_mode_display }} · {{ item.can_write ? '本机可删' : '本机只读' }}</span>
          <span>{{ item.last_scanned_at ? `扫于 ${item.last_scanned_at}` : '从未扫描' }}</span>
        </div>

        <!-- 三种取数方式各有一个真入口：不给入口，选它就是选了个死标签 -->
        <div class="media-actions">
          <el-button size="small" @click="openGuide(item)">怎么扫</el-button>
          <el-button size="small" type="primary" plain @click="openImport(item)">导入清单</el-button>
          <el-button size="small" text @click="openEdit(item)">编辑</el-button>
        </div>
      </div>
    </div>

    <ScanGuideDialog v-model:visible="guideVisible" :mode="guideMode" :media-name="guideName" />
    <ImportDialog v-model:visible="importVisible" :media="importTarget" @changed="emit('changed')" />

    <el-dialog v-model="dialogVisible" :title="editing ? '编辑介质' : '新增介质'" width="520px">
      <el-form label-width="96px">
        <el-form-item label="名称">
          <el-input v-model="form.name" maxlength="100" placeholder="旧电脑 / 希捷 2T / 新机内置" />
        </el-form-item>
        <el-form-item label="类型">
          <el-select v-model="form.media_type" style="width: 100%">
            <el-option v-for="option in MEDIA_TYPE_OPTIONS" :key="option.value" :label="option.label" :value="option.value" />
          </el-select>
        </el-form-item>
        <el-form-item label="容量(GB)">
          <el-input-number v-model="form.capacity_gb" :min="0" :step="100" controls-position="right" style="width: 100%" />
          <div class="field-note">留空表示不知道 —— 显示 `—`，不显示 0（0 会被读成这块盘是空的）</div>
        </el-form-item>
        <el-form-item label="取数方式">
          <el-select v-model="form.scan_mode" style="width: 100%">
            <el-option v-for="option in SCAN_MODE_OPTIONS" :key="option.value" :label="option.label" :value="option.value" />
          </el-select>
          <div class="field-note">{{ scanModeHint }}</div>
        </el-form-item>
        <el-form-item label="本机可删">
          <el-switch v-model="form.can_write" />
          <span class="field-note">NTFS 盘在 Mac 上只读 ⇒ 能扫不能删；旧电脑要回那台机器删</span>
        </el-form-item>
        <el-form-item label="单点介质">
          <el-switch v-model="form.is_single_point" />
          <span class="field-note">这块介质没了，上面的东西是不是就没了</span>
        </el-form-item>
        <el-form-item label="主介质">
          <el-switch v-model="form.is_primary" />
          <span class="field-note">这块盘是「正本」，里面重要的内容要盯备份；没开的是备份仓库</span>
        </el-form-item>
        <el-form-item label="当前可用">
          <el-switch v-model="form.is_available" />
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="form.note" maxlength="300" placeholder="NTFS 只读，清理需回旧机" />
        </el-form-item>
      </el-form>

      <template #footer>
        <el-button v-if="editing" type="danger" plain :loading="saving" @click="remove">删除</el-button>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="save">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus } from '@element-plus/icons-vue'

import * as api from '../api/damsApi'
import ImportDialog from './ImportDialog.vue'
import ScanGuideDialog from './ScanGuideDialog.vue'
import { formatMb } from '../composables/useDams'
import { MEDIA_TYPE_OPTIONS, SCAN_MODE_OPTIONS } from '../types/damsTypes'
import type { MediaStat, MediaType, ScanMode } from '../types/damsTypes'

defineProps<{ media: MediaStat[] }>()

const emit = defineEmits<{ changed: [] }>()

const dialogVisible = ref(false)
const editing = ref<MediaStat | null>(null)
const saving = ref(false)

const guideVisible = ref(false)
const guideMode = ref<ScanMode>('export')
const guideName = ref('')

const importVisible = ref(false)
const importTarget = ref<MediaStat | null>(null)

/** 只有带盘标签的记录才值得单列一行；全是裸路径就别占地方 */
function hasVolumes(item: MediaStat): boolean {
  return (item.volumes ?? []).some(v => v.label !== '')
}

function openGuide(item: MediaStat) {  guideMode.value = item.scan_mode
  guideName.value = item.name
  guideVisible.value = true
}

function openImport(item: MediaStat) {
  importTarget.value = item
  importVisible.value = true
}

const form = reactive({
  name: '',
  media_type: 'external' as MediaType,
  capacity_gb: null as number | null,
  // 🔴 默认值与后端模型 `scan_mode` 的 default 必须一致（都是 direct）：
  //    两处不同 = 新建后「显示的值」和「存的值」可能不是同一个
  scan_mode: 'direct' as ScanMode,
  can_write: false,
  is_single_point: true,
  is_primary: false,
  is_available: true,
  note: '',
})

/** 选完这个枚举要去哪 —— 不写这句，三个词就是三个死标签 */
const scanModeHint = computed(() => (
  SCAN_MODE_OPTIONS.find(o => o.value === form.scan_mode)?.hint ?? ''
))

function reset(item: MediaStat | null) {
  editing.value = item
  form.name = item?.name ?? ''
  form.media_type = item?.media_type ?? 'external'
  form.capacity_gb = item?.capacity_mb === null || item?.capacity_mb === undefined
    ? null
    : Math.round(item.capacity_mb / 1024)
  form.scan_mode = item?.scan_mode ?? 'direct'
  form.can_write = item?.can_write ?? false
  form.is_single_point = item?.is_single_point ?? true
  form.is_primary = item?.is_primary ?? false
  form.is_available = item?.is_available ?? true
  // 🔴 必须回显：写死空串 = 每保存一次就把备注清掉
  form.note = item?.note ?? ''
}

function openCreate() {
  reset(null)
  dialogVisible.value = true
}

function openEdit(item: MediaStat) {
  reset(item)
  dialogVisible.value = true
}

async function save() {
  if (!form.name.trim()) {
    ElMessage.warning('给个名字')
    return
  }
  saving.value = true
  try {
    const payload = {
      name: form.name.trim(),
      media_type: form.media_type,
      capacity_gb: form.capacity_gb,
      scan_mode: form.scan_mode,
      can_write: form.can_write,
      is_single_point: form.is_single_point,
      is_primary: form.is_primary,
      is_available: form.is_available,
      note: form.note,
    }
    if (editing.value) {
      await api.updateMedia(editing.value.id, payload)
    } else {
      await api.createMedia(payload)
    }
    ElMessage.success('已保存')
    dialogVisible.value = false
    emit('changed')
  } catch {
    ElMessage.error('保存失败')
  } finally {
    saving.value = false
  }
}

async function remove() {
  if (!editing.value) return
  try {
    await ElMessageBox.confirm(
      `删掉「${editing.value.name}」这块介质？上面登记的资源会一起消失（后端会拦住，如果还有资源挂着）。`,
      '删除介质',
      { type: 'warning' },
    )
  } catch {
    return
  }
  saving.value = true
  try {
    await api.deleteMedia(editing.value.id)
    ElMessage.success('已删除')
    dialogVisible.value = false
    emit('changed')
  } catch (error: unknown) {
    const detail = (error as { response?: { data?: { detail?: string } } })?.response?.data?.detail
    ElMessage.error(detail || '删不掉：这块介质上还挂着资源（先退役它们）')
  } finally {
    saving.value = false
  }
}
</script>

<style scoped lang="scss">
.media-toolbar {
  display: flex;
  justify-content: flex-end;
  margin-bottom: 8px;
}

.media-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
}

@media (max-width: 1200px) {
  .media-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

.media-card {
  padding: 14px 16px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 8px;
  background: var(--el-bg-color);
}

.media-head {
  display: flex;
  gap: 6px;
  align-items: center;
  flex-wrap: wrap;
}

.media-name {
  font-weight: 600;
  margin-right: 2px;
}

.media-rows {
  margin: 10px 0 8px;
}

.media-row {
  display: flex;
  justify-content: space-between;
  font-size: 12px;
  padding: 2px 0;
  color: var(--el-text-color-regular);
}

.is-empty {
  color: var(--el-text-color-secondary);
}

.media-row.is-warn {
  justify-content: flex-end;
  font-size: 11px;
  line-height: 1.5;
  text-align: right;
  color: var(--el-color-warning);
}

.media-foot {
  display: flex;
  flex-direction: column;
  gap: 2px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
  border-top: 1px dashed var(--el-border-color-lighter);
  padding-top: 8px;
}

.media-actions {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
  margin-top: 8px;
}

.media-volumes {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  margin-bottom: 8px;
  font-size: 12px;
}

.vol-label {
  color: var(--el-text-color-secondary);
}

.vol-chip {
  padding: 1px 7px;
  border-radius: 10px;
  background: var(--el-fill-color);
  color: var(--el-text-color-regular);
  cursor: default;
}

.media-note {
  font-size: 12px;
  color: var(--el-text-color-secondary);
  margin-bottom: 6px;
  line-height: 1.5;
  word-break: break-all;
}

.field-note {
  margin-left: 8px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}
</style>
