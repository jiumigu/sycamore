<!--
  生活资料库（v3.68.0）

  🔴 这是「资料」不是档案/账本：一条 = 一个信息点（账号 / 号码 / 地址）。
     没有统计、没有状态机、没有图表 —— 只有录入、搜索、定位、脱敏。

  🔴 脱敏只认 shared/utils/privacy.ts 一份规则：列表与详情的 value/note 走
     usePrivacyMask().maskFreeText()，title 走 maskText()。录入/编辑弹窗不掩
     （输入态隐藏等于让用户盲填）。

  🔴 隐私模式下这里会全是星号 ⇒ 详情弹窗给「显示这一条」的瞬时眼睛按钮，
     否则这个模块开了隐私模式就废了。按钮状态只在组件内，关弹窗即复原。
-->
<template>
  <div class="lifeinfo-hub">
    <div class="page-header">
      <div class="header-left">
        <h1 class="page-title">生活资料库</h1>
        <el-tag type="info" class="module-tag">工具箱</el-tag>
      </div>
      <div class="header-actions">
        <el-button type="primary" @click="handleAddNew">
          <el-icon><Plus /></el-icon>
          记一条
        </el-button>
        <el-button @click="refreshData">
          <el-icon><Refresh /></el-icon>
          刷新
        </el-button>
      </div>
    </div>

    <!-- 🔴 「取不到」不能说成「没有」：列表空 + 接口挂了 ⇒ 用户会去重复登记一条 -->
    <el-alert
      v-if="store.loadError"
      class="hub-alert"
      type="error"
      :closable="false"
      show-icon
      title="列表没取到（这不是「还没有记录」）—— 点右上角「刷新」重试"
    />
    <el-alert
      v-if="store.metaUnavailable"
      class="hub-alert"
      type="warning"
      :closable="false"
      show-icon
      title="类型文案没取到（筛选下拉会是空的）—— 点「刷新」重试"
    />

    <el-card class="filter-card">
      <div class="filter-row">
        <el-input
          v-model="searchInput"
          class="search-input"
          placeholder="搜名称 / 内容 / 标签……"
          clearable
        >
          <template #prefix><el-icon><Search /></el-icon></template>
        </el-input>
        <el-radio-group v-model="filterKind" class="kind-tabs" @change="fetchData">
          <el-radio-button value="">全部</el-radio-button>
          <el-radio-button v-for="opt in store.kindOptions" :key="opt.value" :value="opt.value">
            {{ opt.label }}
          </el-radio-button>
        </el-radio-group>
      </div>
    </el-card>

    <div v-loading="store.loading" class="card-grid">
      <el-card
        v-for="item in store.list" :key="item.item_id"
        class="info-card"
        shadow="hover"
        @click="openDetail(item)"
      >
        <div class="card-head">
          <span class="card-kind">{{ kindLabelOf(item) }}</span>
          <span class="card-title">{{ maskText(item.title) }}</span>
        </div>
        <div class="card-value">{{ maskFreeText(item.value) }}</div>
        <div v-if="item.note" class="card-note">{{ maskFreeText(item.note) }}</div>
        <div class="card-foot">
          <span v-if="item.tags" class="card-tags">{{ maskTags(item.tags) }}</span>
          <span class="card-date">{{ item.created_at?.slice(0, 10) }}</span>
        </div>
      </el-card>
      <el-empty
        v-if="!store.list.length && !store.loading"
        :description="emptyText"
        :image-size="110"
      />
    </div>

    <!-- ─── 详情弹窗 ─── -->
    <el-dialog
      v-model="showDetailDialog"
      title="资料详情"
      width="520px"
      destroy-on-close
      @closed="revealCurrent = false"
    >
      <template v-if="viewingItem">
        <div class="detail-meta">
          <el-tag size="small" effect="plain">{{ kindLabelOf(viewingItem) }}</el-tag>
          <span class="detail-time">{{ viewingItem.created_at }}</span>
        </div>
        <div class="detail-section">
          <div class="detail-label">名称</div>
          <div class="detail-text">{{ maskText(viewingItem.title) }}</div>
        </div>
        <div class="detail-section">
          <div class="detail-label">
            内容
            <!-- 瞬时眼睛：隐私模式下唯一的「看这一条」出口，关弹窗即复原 -->
            <el-button
              v-if="isActive"
              link
              type="primary"
              size="small"
              class="reveal-btn"
              @click="revealCurrent = !revealCurrent"
            >
              {{ revealCurrent ? '隐藏' : '显示这一条' }}
            </el-button>
          </div>
          <div class="detail-text detail-value">
            {{ revealCurrent ? viewingItem.value : maskFreeText(viewingItem.value) }}
          </div>
        </div>
        <div v-if="viewingItem.note" class="detail-section">
          <div class="detail-label">备注</div>
          <div class="detail-text">{{ revealCurrent ? viewingItem.note : maskFreeText(viewingItem.note) }}</div>
        </div>
        <div v-if="viewingItem.tags" class="detail-section">
          <div class="detail-label">标签</div>
          <div class="detail-text">{{ maskTags(viewingItem.tags) }}</div>
        </div>
      </template>
      <template #footer>
        <el-button
          v-if="viewingItem"
          type="danger"
          plain
          @click="handleDelete(viewingItem)"
        >删除</el-button>
        <el-button
          v-if="viewingItem"
          type="primary"
          @click="openEdit(viewingItem)"
        >编辑</el-button>
        <el-button @click="showDetailDialog = false">关闭</el-button>
      </template>
    </el-dialog>

    <!-- ─── 新增 / 编辑弹窗（输入态不脱敏） ─── -->
    <el-dialog v-model="dialogVisible" :title="dialogTitle" width="520px" destroy-on-close>
      <el-form
        ref="formRef"
        :model="form"
        :rules="formRules"
        :validate-on-rule-change="false"
        label-width="80px"
      >
        <el-form-item label="名称" prop="title">
          <el-input v-model="form.title" placeholder="如：电费缴费账号 / 张三 / 老家地址" maxlength="200" />
        </el-form-item>
        <el-form-item label="类型" prop="kind">
          <el-select v-model="form.kind" style="width:100%">
            <el-option v-for="opt in store.kindOptions" :key="opt.value" :label="opt.label" :value="opt.value" />
          </el-select>
        </el-form-item>
        <el-form-item label="内容" prop="value">
          <el-input
            v-model="form.value"
            type="textarea"
            :rows="3"
            placeholder="要抄走的那串字：账号 / 号码 / 地址……"
            maxlength="2000"
          />
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="form.note" type="textarea" :rows="2" placeholder="选填：国网 App 也能查……" />
        </el-form-item>
        <el-form-item label="标签">
          <el-input v-model="form.tags" placeholder="选填，多个用逗号分隔" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="store.submitting" @click="handleSubmit">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Refresh, Search } from '@element-plus/icons-vue'
import { useLifeInfoStore } from '../stores/lifeinfoStore'
import { emptyLifeInfoForm } from '../types/lifeinfoTypes'
import type { LifeInfoItem, LifeInfoFormState } from '../types/lifeinfoTypes'
import * as lifeinfoApi from '../api/lifeinfoApi'
import { usePrivacyMask } from '@/shared/composables/usePrivacyMask'
import { apiErrorText } from '@/shared/utils/apiError'

const store = useLifeInfoStore()
const route = useRoute()
const { isActive, maskText, maskFreeText, maskTags } = usePrivacyMask()

const filterKind = ref('')
const searchInput = ref('')
const dialogVisible = ref(false)
const showDetailDialog = ref(false)
const viewingItem = ref<LifeInfoItem | null>(null)
const editingId = ref<number | null>(null)
/** 瞬时解除掩码：只作用于当前详情这一条，关弹窗即复原（不写 store/localStorage） */
const revealCurrent = ref(false)
const formRef = ref()
const form = reactive<LifeInfoFormState>(emptyLifeInfoForm())

const formRules = {
  title: [{ required: true, message: '请输入名称', trigger: 'blur' }],
  value: [{ required: true, message: '请输入内容', trigger: 'blur' }],
}

const dialogTitle = computed(() => editingId.value ? '编辑资料' : '记一条')
const emptyText = computed(() => {
  if (store.loadError) return '列表没取到 —— 先看上面那条红字，别急着登记新记录'
  if (searchInput.value || filterKind.value) return '没有符合条件的记录 —— 换个关键词试试'
  return '还没记过。下次遇到要记的号码，先存这儿。'
})

function kindLabelOf(item: LifeInfoItem): string {
  return item.kind_display || store.kindOptions.find(o => o.value === item.kind)?.label || '其他'
}

/** 取数：筛选条件统一从这里走，页头搜索与 kind 筛选共用一套口径。 */
function fetchData() {
  const params: Record<string, string> = {}
  if (filterKind.value) params.kind = filterKind.value
  const search = (searchInput.value || '').trim()
  if (search) params.search = search
  return store.fetchList(params)
}

function refreshData() {
  store.fetchMeta()
  fetchData()
}

// 搜索框 300ms 防抖（与顶栏全局搜索一致）
let searchTimer: ReturnType<typeof setTimeout>
watch(searchInput, () => {
  clearTimeout(searchTimer)
  searchTimer = setTimeout(() => { fetchData() }, 300)
})

function openDetail(item: LifeInfoItem) {
  viewingItem.value = item
  revealCurrent.value = false
  showDetailDialog.value = true
}

function resetForm() {
  Object.assign(form, emptyLifeInfoForm())
  editingId.value = null
}

function handleAddNew() {
  resetForm()
  dialogVisible.value = true
}

function openEdit(item: LifeInfoItem) {
  editingId.value = item.item_id
  form.title = item.title
  form.kind = item.kind
  form.value = item.value
  form.note = item.note || ''
  form.tags = item.tags || ''
  showDetailDialog.value = false
  dialogVisible.value = true
}

async function handleSubmit() {
  if (!formRef.value) return
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) return
  const payload = {
    title: form.title.trim(),
    kind: form.kind,
    value: form.value.trim(),
    note: form.note.trim(),
    tags: form.tags.trim(),
  }
  try {
    if (editingId.value) {
      await store.updateItem(editingId.value, payload)
      ElMessage.success('已更新')
    } else {
      await store.createItem(payload)
      ElMessage.success('已记下')
    }
    dialogVisible.value = false
    await fetchData()
  } catch (err) {
    ElMessage.error(apiErrorText(err, '保存失败'))
  }
}

async function handleDelete(item: LifeInfoItem) {
  try {
    await ElMessageBox.confirm(`确定删除「${maskText(item.title)}」？删除后无法恢复。`, '提示', { type: 'warning' })
    await store.removeItem(item.item_id)
    ElMessage.success('已删除')
    showDetailDialog.value = false
    await fetchData()
  } catch { /* 取消 */ }
}

onMounted(async () => {
  await store.fetchMeta()
  // 🔴 必须 await：下面按 id 从 list 里找目标，列表没到位就永远找不到
  await fetchData()
  // 顶栏全局搜索点结果跳来（?focus=<item_id>）⇒ 直接打开那一条详情
  const focus = route.query.focus
  if (focus) {
    const target = store.list.find((it) => it.item_id === Number(focus))
    if (target) openDetail(target)
  }
})

// 顶栏搜索可能从本页再点一次（同路由不同 query）——监听 query 变化
watch(() => route.query.focus, (focus) => {
  if (!focus) return
  const target = store.list.find((it) => it.item_id === Number(focus))
  if (target) openDetail(target)
})
</script>

<style scoped lang="scss">
.lifeinfo-hub {
  padding: 20px;
  background: var(--el-bg-color-page);
  min-height: 100vh;
}

.page-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 20px;
  .header-left { display: flex; align-items: center; gap: 12px;
    .page-title { margin: 0; font-size: 24px; font-weight: 600; }
  }
  .header-actions { display: flex; gap: 8px; }
}

.hub-alert { margin-bottom: 12px; }

.filter-card {
  margin-bottom: 14px;
  :deep(.el-card__body) { padding: 12px 16px; }
  .filter-row { display: flex; align-items: center; gap: 14px; flex-wrap: wrap; }
  .search-input { width: 320px; max-width: 100%; }
  .kind-tabs { display: flex; flex-wrap: wrap; }
}

.card-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
  gap: 14px;
}

.info-card {
  cursor: pointer;
  :deep(.el-card__body) { padding: 14px 16px; }
}

.card-head {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 10px;
  min-width: 0;
}
.card-kind { font-size: 12px; color: var(--el-color-primary); flex-shrink: 0; }
.card-title {
  font-size: 15px;
  font-weight: 600;
  color: var(--el-text-color-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.card-value {
  font-size: 14px;
  color: var(--el-text-color-regular);
  line-height: 1.6;
  word-break: break-all;
  min-height: 22px;
}
.card-note {
  font-size: 12px;
  color: var(--el-text-color-secondary);
  margin-top: 6px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.card-foot {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-top: 10px;
  gap: 8px;
}
.card-tags { font-size: 12px; color: var(--el-text-color-secondary); }
.card-date { font-size: 11px; color: var(--el-text-color-placeholder); margin-left: auto; }

.detail-meta {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
}
.detail-time { font-size: 12px; color: var(--el-text-color-placeholder); }
.detail-section { margin-bottom: 14px; }
.detail-label {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-weight: 600;
  font-size: 13px;
  color: var(--el-text-color-primary);
  margin-bottom: 6px;
}
.reveal-btn { font-weight: 400; }
.detail-text {
  font-size: 14px;
  color: var(--el-text-color-regular);
  line-height: 1.6;
  background: var(--el-fill-color-light);
  padding: 10px 12px;
  border-radius: 6px;
  border-left: 3px solid var(--el-color-primary);
  word-break: break-all;
}
</style>
