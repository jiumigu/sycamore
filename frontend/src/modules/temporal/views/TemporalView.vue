<template>
  <div class="daily-log-view">
    <!-- 页面头部 -->
    <div class="page-header">
      <div class="header-left">
        <h1 class="page-title">📝 日记流</h1>
        <el-tag type="primary" class="module-tag">时间感知</el-tag>
      </div>
      <div class="header-actions">
        <el-button @click="$router.push('/temporal/oneday/one-liners')">
          💬 一句话回顾
        </el-button>
        <el-button :loading="lastYearLoading" @click="openLastYearToday">
          🕰 去年今日
        </el-button>
        <el-button @click="handleRefresh">
          <el-icon><Refresh /></el-icon>
          刷新
        </el-button>
      </div>
    </div>

    <!-- 统计卡片 -->
    <div class="stats-section">
      <el-row :gutter="20">
        <el-col :span="6">
          <el-card class="stat-card">
            <div class="stat-content">
              <div class="stat-icon" style="background: #e6f7ff">
                <el-icon color="#1890ff"><Document /></el-icon>
              </div>
              <div class="stat-info">
                <div class="stat-value">{{ stats?.total_count || 0 }}</div>
                <div class="stat-label">总记录数</div>
              </div>
            </div>
          </el-card>
        </el-col>
        <el-col :span="6">
          <el-card class="stat-card">
            <div class="stat-content">
              <div class="stat-icon" style="background: #f6ffed">
                <el-icon color="#52c41a"><Edit /></el-icon>
              </div>
              <div class="stat-info">
                <div class="stat-value">{{ formatNumber(stats?.total_words) }}</div>
                <div class="stat-label">总字数</div>
              </div>
            </div>
          </el-card>
        </el-col>
        <el-col :span="6">
          <el-card class="stat-card">
            <div class="stat-content">
              <div class="stat-icon" style="background: #fff7e6">
                <el-icon color="#fa8c16"><EditPen /></el-icon>
              </div>
              <div class="stat-info">
                <div class="stat-value">{{ formatNumber(stats?.total_oneday) }}</div>
                <div class="stat-label">OneDay 字数</div>
              </div>
            </div>
          </el-card>
        </el-col>
        <el-col :span="6">
          <el-card class="stat-card">
            <div class="stat-content">
              <div class="stat-icon" style="background: #fff1f0">
                <el-icon color="#f5222d"><Calendar /></el-icon>
              </div>
              <div class="stat-info">
                <div class="stat-value">{{ stats?.month_count || 0 }}</div>
                <div class="stat-label">本月新增</div>
              </div>
            </div>
          </el-card>
        </el-col>
      </el-row>
    </div>

    <!-- 日历热图 -->
    <el-card class="heatmap-card">
      <template #header>
        <div class="card-header">
          <span>📅 日记日历热图</span>
          <div class="year-switcher">
            <el-button @click="prevYear" :icon="ArrowLeft" circle size="small" />
            <span class="year-label">{{ currentYear }}</span>
            <el-button @click="nextYear" :icon="ArrowRight" circle size="small" />
          </div>
        </div>
      </template>
      <div class="heatmap-body">
        <ContributionGraph
          v-if="graphList.length"
          :data="graphList"
          :min-year="currentYear"
          :max-year="currentYear"
          :title="`${currentYear} 年日记字数`"
          :unit-label="'字'"
          mark-today
          @cell-click="onCellClick"
        />
        <el-empty v-else-if="!loadingHeatmap" description="该年暂无日记" />
      </div>
    </el-card>

    <!-- 年份筛选标签 -->
    <el-card class="section-card filter-tabs-card">
      <el-radio-group v-model="searchForm.years" @change="handleSearch">
        <el-radio-button value="">全部年份</el-radio-button>
        <el-radio-button v-for="y in yearOptions" :key="y" :value="String(y)">{{ y }}</el-radio-button>
      </el-radio-group>
    </el-card>

    <!-- 筛选栏 -->
    <el-card class="section-card">
      <div class="filter-bar">
        <el-input
          v-model="searchForm.title"
          placeholder="搜索主题或一句话..."
          clearable
          class="search-input"
          @input="handleSearch"
        />
        <el-select v-model="searchForm.otype" placeholder="类型" clearable @change="handleSearch" class="filter-select">
          <el-option v-for="o in OTYPE_OPTIONS" :key="o.value" :label="o.label" :value="o.value" />
        </el-select>
        <el-input
          v-model="searchForm.flag"
          placeholder="按标签筛选，如：待回顾"
          clearable
          class="filter-select"
          @input="handleSearch"
        >
          <template #prefix><el-icon><CollectionTag /></el-icon></template>
        </el-input>
        <el-date-picker
          v-model="searchForm.dateRange"
          type="daterange"
          range-separator="~"
          start-placeholder="开始日期"
          end-placeholder="结束日期"
          value-format="YYYY-MM-DD"
          class="filter-select"
          style="width: 230px"
          @change="handleSearch"
        />
        <el-button type="danger" :disabled="!selectedIds.length" @click="handleBulkDelete" class="bulk-delete-btn">
          <el-icon><Delete /></el-icon>
          批量删除
        </el-button>
        <div class="filter-actions">
          <el-button @click="$router.push('/temporal/oneday/contrib')">
            📊 贡献图
          </el-button>
          <el-button type="primary" @click="openCreateDialog">
            <el-icon><Plus /></el-icon>
            新增日记
          </el-button>
          <el-button @click="resetSearch" class="reset-btn">
            <el-icon><RefreshRight /></el-icon>重置
          </el-button>
        </div>
      </div>
    </el-card>

    <!-- 数据表格 -->
    <el-card class="table-card">
      <el-table
        v-loading="loading"
        :data="onedayList"
        style="width: 100%; cursor: pointer;"
        @selection-change="handleSelectionChange"
        @row-click="handleRowClick"
        @row-dblclick="openEditDialog"
      >
        <el-table-column type="selection" width="55" />
        <el-table-column prop="oid" label="ID" width="70" sortable />
        <el-table-column prop="title" label="主题" min-width="160" show-overflow-tooltip>
          <template #default="{ row }">
            <span class="logseq-title" :class="{ 'has-logseq': row.logseq_file }">
              {{ row.title || '无标题' }}
            </span>
            <el-tooltip v-if="row.logseq_file" content="在 Logseq 中打开" placement="top">
              <el-icon class="logseq-icon"><Link /></el-icon>
            </el-tooltip>
          </template>
        </el-table-column>
        <el-table-column label="创建日期" width="120" sortable>
          <template #default="{ row }">
            {{ formatDate(row.begin_date) }}
          </template>
        </el-table-column>
        <el-table-column label="类型" width="90">
          <template #default="{ row }">
            <el-tag :type="getTypeTagType(row.otype)" size="small">
              {{ row.otype_display }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="标签" width="150">
          <template #default="{ row }">
            <template v-if="row.flag">
              <el-tag v-for="t in row.flag.split(',').map((x: string) => x.trim()).filter(Boolean)" :key="t" size="small" class="flag-tag">
                {{ t }}
              </el-tag>
            </template>
            <span v-else class="flag-empty">—</span>
          </template>
        </el-table-column>
        <el-table-column prop="oneday" label="OneDay" width="90" sortable>
          <template #default="{ row }">
            <el-input-number
              v-if="editingRow === row.oid && editingField === 'oneday'"
              v-model="row.oneday"
              :min="0"
              size="small"
              controls-position="right"
              @blur="handleFieldBlur(row, 'oneday')"
              @keyup.enter="handleFieldBlur(row, 'oneday')"
            />
            <span v-else @click="startEditField(row, 'oneday')" class="editable-cell">{{ row.oneday ?? 0 }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="page" label="Page" width="90" sortable>
          <template #default="{ row }">
            <el-input-number
              v-if="editingRow === row.oid && editingField === 'page'"
              v-model="row.page"
              :min="0"
              size="small"
              controls-position="right"
              @blur="handleFieldBlur(row, 'page')"
              @keyup.enter="handleFieldBlur(row, 'page')"
            />
            <span v-else @click="startEditField(row, 'page')" class="editable-cell">{{ row.page ?? 0 }}</span>
          </template>
        </el-table-column>
        <el-table-column label="总字数" width="80" sortable prop="total">
          <template #default="{ row }">
            <el-tag size="small" :type="(row.total ?? 0) > 0 ? 'success' : 'info'">
              {{ row.total ?? 0 }}
            </el-tag>
          </template>
        </el-table-column>
        <!-- 216：Logseq + 编辑 + 删除 三个按钮 200 装不下，删除会单独折到下一行 -->
        <el-table-column label="操作" width="216" fixed="right">
          <template #default="{ row }">
            <el-button v-if="row.logseq_file" size="small" text @click.stop="openLogseq(row)">
              <el-icon><Link /></el-icon> Logseq
            </el-button>
            <el-button type="primary" link size="small" @click.stop="openEditDialog(row)">
              <el-icon><Edit /></el-icon> 编辑
            </el-button>
            <el-button type="danger" link size="small" @click.stop="handleDelete(row)">
              <el-icon><Delete /></el-icon> 删除
            </el-button>
          </template>
        </el-table-column>
      </el-table>

      <div class="pagination-container">
        <el-pagination
          v-model:current-page="currentPage"
          v-model:page-size="pageSize"
          :page-sizes="[10, 20, 50, 100]"
          :total="totalCount"
          layout="total, sizes, prev, pager, next, jumper"
          @size-change="handleSizeChange"
          @current-change="handleCurrentChange"
        />
      </div>
    </el-card>

    <!-- Logseq 查看对话框 -->
    <LogseqViewer
      v-model="showLogseqViewer"
      :title="viewingLogseqTitle"
      :filepath="viewingLogseqPath"
    />

    <!-- 创建/编辑对话框 -->
    <el-dialog
      v-model="dialogVisible"
      :title="dialogType === 'create' ? '新建每日记录' : '编辑每日记录'"
      width="520px"
      @close="handleDialogClose"
    >
      <!-- 118px：7 个字的「一句话记录今天」在 100px 下会折成两行（标签区不会自动加宽） -->
      <el-form ref="formRef" :model="formData" :rules="formRules" label-width="118px">
        <el-form-item label="主题" prop="title">
          <el-input v-model="formData.title" placeholder="请输入主题" maxlength="255" />
        </el-form-item>

        <!-- 一句话记录今天：载体就是 `remark`（原来叫「备注」）。
             存量 30 条「当初为什么做这个决定」「那天的一件小事」本来就是这件事，
             所以改的是**标签**，不是加一个字段 —— 同一天不能有两个「一句话」。 -->
        <el-form-item label="一句话记录今天">
          <el-input
            v-model="formData.remark"
            type="textarea"
            :rows="2"
            maxlength="255"
            show-word-limit
            resize="none"
            placeholder="今天发生了什么？一句就够，例如：第一次自己换灯泡，成了"
          />
        </el-form-item>

        <el-form-item label="创建日期" prop="begin_date">
          <el-date-picker
            v-model="formData.begin_date"
            type="date"
            placeholder="选择日期"
            format="YYYY-MM-DD"
            value-format="YYYY-MM-DD"
            :disabled-date="(d: Date) => d.getTime() > Date.now()"
            style="width: 100%"
          />
        </el-form-item>

        <el-form-item label="内容类型" prop="otype">
          <el-select v-model="formData.otype" placeholder="请选择" style="width: 100%">
            <el-option v-for="o in OTYPE_OPTIONS" :key="o.value" :label="o.label" :value="o.value" />
          </el-select>
        </el-form-item>

        <el-row :gutter="16">
          <el-col :span="12">
            <el-form-item label="OneDay" prop="oneday">
              <el-input-number v-model="formData.oneday" :min="0" :max="999999" style="width: 100%" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="Page" prop="page">
              <el-input-number v-model="formData.page" :min="0" :max="999999" style="width: 100%" />
            </el-form-item>
          </el-col>
        </el-row>

        <el-form-item label="标签">
          <div class="tags-wrapper">
            <span class="preset-label">常用：</span>
            <el-tag
              v-for="tag in presetTags"
              :key="tag"
              size="small"
              :class="{ selected: tagList.includes(tag) }"
              class="preset-tag"
              @click="togglePresetTag(tag)"
            >
              {{ tag }}
            </el-tag>

            <div class="custom-tags">
              <el-tag
                v-for="tag in customTags"
                :key="tag"
                closable
                size="small"
                type="warning"
                @close="removeTag(tag)"
              >
                {{ tag }}
              </el-tag>
              <el-input
                v-if="showTagInput"
                v-model="newTag"
                size="small"
                style="width: 80px"
                @keyup.enter="addTag"
                @blur="addTag"
              />
              <el-button v-else size="small" @click="showTagInput = true">+ 自定义</el-button>
            </div>
          </div>
        </el-form-item>

      </el-form>

      <template #footer>
        <span class="dialog-footer">
          <el-button @click="dialogVisible = false">取消</el-button>
          <el-button type="primary" :loading="submitting" @click="handleSubmit">确定</el-button>
        </span>
      </template>
    </el-dialog>
  </div>
    <DailyDetailDialog
      v-model:visible="detailVisible"
      :title="detailTitle"
      :data="detailItems"
      :columns="detailColumns"
      :loading="detailLoading"
      :empty-text="detailEmptyText"
    >
      <!-- 当天写的全部内容（v3.69.11）：热图点格与「去年今日」共用；取不到正文单独说，不混成「没记录」 -->
      <template #extra>
        <div v-if="detailItems.length" class="detail-journal">
          <div class="journal-title">当天写的全部内容</div>
          <div v-loading="detailJournalLoading" class="journal-body">
            <div v-if="detailJournalError" class="journal-error">{{ detailJournalError }}</div>
            <MarkdownText
              v-else-if="detailJournalContent"
              :text="detailJournalContent"
              mode="markdown"
              class="journal-content"
            />
            <div v-else-if="!detailJournalLoading" class="journal-empty">这一天还没写正文</div>
          </div>
        </div>
      </template>
    </DailyDetailDialog>
</template>

<script setup lang="ts">
import { ref, reactive, computed, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  Search, Refresh, Plus, Delete, Edit, ArrowLeft, ArrowRight,
  Document, EditPen, Calendar, RefreshRight, Link, CollectionTag,
} from '@element-plus/icons-vue'
import { useTemporalStore } from '../stores/temporalStore'
import { OTYPE_OPTIONS } from '../types/temporalTypes'
import { getYearlyHeatmap } from '../api/temporalApi'
import ContributionGraph from '@/shared/components/ContributionGraph.vue'
import DailyDetailDialog from '@/shared/components/DailyDetailDialog.vue'
import MarkdownText from '@/shared/components/MarkdownText.vue'
import { getDayJournal, getLastYearToday, getOnedayDailyDetail } from '@/modules/temporal/api/temporalApi'
import type { OneDayPage } from '../types/temporalTypes'
import LogseqViewer from '../components/LogseqViewer.vue'
import { getPresetByType } from '@/shared/api/coreApi'
import { todayLocal } from '@/shared/utils/datetime'
import { apiErrorText } from '@/shared/utils/apiError'
// 「值得留」标签 → 作品库的「待提炼」（v3.62.0）。四个入口同一个模式：**前端串联**。
// ⚠️ 标签选项**不在这里写死** —— 它是 core 的预设表里的一项（迁移 seed 的），
//    这样用户在「系统预设」页也看得到、也删得掉（界面枚举随接口下发）。
import { capture as captureWork, getCaptures, uncapture } from '@/modules/works/api/workApi'

const store = useTemporalStore()
const route = useRoute()

const loading = computed(() => store.loading)
const onedayList = computed(() => store.onedayList)
const stats = computed(() => store.stats)
const totalCount = computed(() => store.totalCount)
const submitting = computed(() => store.submitting)

const currentPage = ref(1)
const pageSize = ref(20)
const selectedIds = ref<number[]>([])
const dialogVisible = ref(false)
const dialogType = ref<'create' | 'edit'>('create')
const formRef = ref()
const editingRow = ref<number | null>(null)
const editingField = ref<string | null>(null)
const showLogseqViewer = ref(false)
const viewingLogseqTitle = ref('')
const viewingLogseqPath = ref('')

// ── 日历热图 ──

const currentYear = ref(new Date().getFullYear())
const heatmapData = ref<Record<string, { count: number; title: string }>>({})
const loadingHeatmap = ref(false)

// 当年热图数据 → 贡献图格式 [{date, value}]
const graphList = computed(() =>
  Object.entries(heatmapData.value).map(([k, v]) => ({
    date: `${currentYear.value}-${k}`,
    value: v.count,
  })),
)

async function fetchYearlyHeatmap(year: number) {
  loadingHeatmap.value = true
  try {
    const res = await getYearlyHeatmap(year)
    const map: Record<string, { count: number; title: string }> = {}
    for (const item of res.data.data) {
      const key = item.date.slice(5)
      map[key] = { count: item.count, title: item.title }
    }
    heatmapData.value = map
  } catch {
    heatmapData.value = {}
  } finally {
    loadingHeatmap.value = false
  }
}

function prevYear() { currentYear.value--; fetchYearlyHeatmap(currentYear.value) }
function nextYear() { currentYear.value++; fetchYearlyHeatmap(currentYear.value) }

// ──

const yearOptions = computed(() => {
  const years: number[] = []
  const cy = new Date().getFullYear()
  for (let i = cy; i >= cy - 10; i--) years.push(i)
  return years
})

const searchForm = reactive({
  years: '',
  otype: '',
  title: '',
  flag: '',
  dateRange: [] as string[],
})

const formData = reactive({
  oid: undefined as number | undefined,
  title: '',
  begin_date: '',
  otype: 'ONEDAY',
  oneday: 0,
  page: 0,
  remark: '',
})

// ── 标签（预设 + 自定义，与小确幸共用同一套预设） ──
const tagList = ref<string[]>([])
const showTagInput = ref(false)
const newTag = ref('')

const presetTags = ref<string[]>([])
const customTags = computed(() => tagList.value.filter(t => !presetTags.value.includes(t)))

async function loadPresetTags() {
  try {
    const res = await getPresetByType('diary_tags')
    presetTags.value = res.data.values || []
  } catch {
    presetTags.value = []
  }
}

function togglePresetTag(tag: string) {
  const idx = tagList.value.indexOf(tag)
  if (idx > -1) {
    tagList.value.splice(idx, 1)
  } else {
    tagList.value.push(tag)
  }
}

function addTag() {
  const tag = newTag.value.trim()
  if (tag && !tagList.value.includes(tag)) {
    tagList.value.push(tag)
  }
  newTag.value = ''
  showTagInput.value = false
}

function removeTag(tag: string) {
  const idx = tagList.value.indexOf(tag)
  if (idx > -1) {
    tagList.value.splice(idx, 1)
  }
}

const formRules = {
  begin_date: [{ required: true, message: '请选择创建日期', trigger: 'change' }],
  otype: [{ required: true, message: '请选择内容类型', trigger: 'change' }],
}

function formatNumber(n: number | undefined | null): string {
  if (!n) return '0'
  if (n >= 10000) return (n / 10000).toFixed(1) + '万'
  return String(n)
}

function formatDate(d: string | undefined | null): string {
  if (!d) return ''
  return d.slice(0, 10)
}

function getTypeTagType(type: string) {
  const m: Record<string, string> = {
    MIGU: 'success', HAPPY: 'warning', SAD: 'danger',
    DIGITAL: 'info', SUMMARY: 'info', ONEDAY: 'info', IDEA: 'info', ACHIEVE: 'success',
  }
  return m[type] || 'info'
}

function handleSelectionChange(val: OneDayPage[]) {
  selectedIds.value = val.map(v => v.oid)
}

function startEditField(row: OneDayPage, field: string) {
  editingRow.value = row.oid
  editingField.value = field
}

async function handleFieldBlur(row: OneDayPage, field: string) {
  editingRow.value = null
  editingField.value = null
  try {
    await store.updateOneDay(row.oid, { [field]: row[field as keyof OneDayPage] })
    ElMessage.success(field === 'oneday' ? 'OneDay 字数已更新' : 'Page 字数已更新')
    store.fetchStats()
  } catch {
    ElMessage.error('更新失败')
  }
}

function handleSearch() {
  currentPage.value = 1
  fetchData()
}

function resetSearch() {
  searchForm.years = ''
  searchForm.otype = ''
  searchForm.title = ''
  searchForm.flag = ''
  searchForm.dateRange = []
  handleSearch()
}

async function fetchData() {
  const params: Record<string, unknown> = {
    page: currentPage.value,
    page_size: pageSize.value,
  }
  if (searchForm.years) params.years = searchForm.years
  if (searchForm.otype) params.otype = searchForm.otype
  if (searchForm.title) params.search = searchForm.title
  if (searchForm.flag) params.flag = searchForm.flag
  if (searchForm.dateRange?.length === 2) {
    params.date_from = searchForm.dateRange[0]
    params.date_to = searchForm.dateRange[1]
  }
  await store.fetchOneDayList(params)
}

function openCreateDialog() {
  dialogType.value = 'create'
  formData.oid = undefined
  formData.title = ''
  formData.begin_date = todayLocal()
  formData.otype = 'ONEDAY'
  formData.oneday = 0
  formData.page = 0
  formData.remark = ''
  tagList.value = []
  dialogVisible.value = true
}

function openEditDialog(row: OneDayPage) {
  dialogType.value = 'edit'
  formData.oid = row.oid
  formData.title = row.title || ''
  formData.begin_date = formatDate(row.begin_date)
  formData.otype = row.otype
  formData.oneday = row.oneday ?? 0
  formData.page = row.page ?? 0
  formData.remark = row.remark || ''
  tagList.value = row.flag ? row.flag.split(',').map(t => t.trim()).filter(Boolean) : []
  dialogVisible.value = true
}

/**
 * 内置标签「值得留」——它与里程碑/收件箱/读书那三个勾是**同一个含义**，
 * 只是入口长得不一样（日记流是靠标签，那三处是靠勾选框）。
 *
 * 🔴 刻意**不做**「打了标签就自动生成草稿」：日记是你的**原始素材**，
 *    不该被自动改写成别的东西。
 */
const KEEP_TAG = '值得留'

/**
 * 把日记的「值得留」标签**同步**到作品库的待提炼。
 *
 * ⚠️ 标签**取消**时也同步撤掉那条标记 —— 否则「我明明取消了啊」会一直挂在收口台上。
 *    但**已收进作品的不撤**（后端会拒）：那件事已经成了一样东西的来源，
 *    不该因为改了个标签就断链。
 * ⚠️ 全程 try —— 它是个附加标记，失败绝不能阻断日记保存。
 */
async function syncDiaryKeep(oid: number, title: string, tags: string[]) {
  const has = tags.includes(KEEP_TAG)
  try {
    if (has) {
      await captureWork({
        source_type: 'diary',
        source_id: oid,
        title: title || `日记 ${oid}`,
      })
      return
    }
    // ⚠️ 接口层是 axios 包装 ⇒ 必须 `.data`（少了这层会得到一个对象、
    //    没有 `.find`，而 `?.` 之类又容易把它伪装成「没标记」）
    const res = await getCaptures({ source_type: 'diary' })
    const mine = res.data.find((r) => r.source_id === oid && r.status === 'pending')
    if (mine) await uncapture(mine.id)
  } catch {
    /* 见上：附加标记 */
  }
}

async function handleSubmit() {
  if (!formRef.value) return
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) return

  const data: Record<string, unknown> = {
    title: formData.title || null,
    begin_date: formData.begin_date || null,
    otype: formData.otype,
    oneday: formData.oneday,
    page: formData.page,
    flag: tagList.value.length ? tagList.value.join(',') : null,
    remark: formData.remark || null,
  }
  Object.keys(data).forEach(k => { if (data[k] === null || data[k] === undefined) delete data[k] })

  try {
    let oid: number | undefined
    if (dialogType.value === 'create') {
      const created: any = await store.createOneDay(data)
      oid = created?.oid
      ElMessage.success('创建成功')
    } else if (formData.oid) {
      await store.updateOneDay(formData.oid, data)
      oid = formData.oid
      ElMessage.success('更新成功')
    }
    // 「值得留」→ 作品库。放在保存**之后**、**不阻断**（见 syncDiaryKeep）。
    if (oid) await syncDiaryKeep(oid, formData.title, tagList.value)
    dialogVisible.value = false
    fetchData()
    store.fetchStats()
  } catch {
    ElMessage.error('操作失败')
  }
}

async function handleDelete(row: OneDayPage) {
  try {
    await ElMessageBox.confirm('确定删除这条记录？', '提示', { type: 'warning' })
    await store.deleteOneDay(row.oid)
    ElMessage.success('已删除')
    fetchData()
    store.fetchStats()
  } catch { /* cancelled */ }
}

async function handleBulkDelete() {
  if (!selectedIds.value.length) return
  try {
    await ElMessageBox.confirm(`确定删除 ${selectedIds.value.length} 条记录？`, '提示', { type: 'warning' })
    await store.bulkDeleteOneDay(selectedIds.value)
    ElMessage.success('批量删除成功')
    selectedIds.value = []
    fetchData()
    store.fetchStats()
  } catch { /* cancelled */ }
}

function handleDialogClose() {
  formRef.value?.resetFields()
}

function handleSizeChange(val: number) { pageSize.value = val; fetchData() }
function handleCurrentChange(val: number) { currentPage.value = val; fetchData() }

const handleRowClick = (row: OneDayPage) => {
  if (row.logseq_file) {
    openLogseq(row)
  } else {
    openEditDialog(row)
  }
}

const openLogseq = (row: OneDayPage) => {
  viewingLogseqTitle.value = row.title || row.begin_date?.slice(0, 10) || 'Logseq'
  viewingLogseqPath.value = row.logseq_file ?? ''
  showLogseqViewer.value = true
}

function handleRefresh() {
  fetchData()
  store.fetchStats()
  fetchYearlyHeatmap(currentYear.value)
  ElMessage.success('数据已刷新')
}

onMounted(() => {
  // 从「一句话回顾」点进来时带 ?date=YYYY-MM-DD：直接把列表收到那一天，
  // 否则回到日记流还是全部日期、要自己再翻（铁律：落点归页面，别让用户找）
  const day = typeof route.query.date === 'string' ? route.query.date : ''
  if (/^\d{4}-\d{2}-\d{2}$/.test(day)) searchForm.dateRange = [day, day]

  fetchData()
  store.fetchStats()
  fetchYearlyHeatmap(currentYear.value)
  loadPresetTags()
})

// ─── 单日日记明细（热图点格 / 页头「去年今日」共用同一个弹窗）───
const detailVisible = ref(false)
const detailTitle = ref('')
const detailEmptyText = ref<string | undefined>(undefined)
const detailItems = ref<any[]>([])
const detailLoading = ref(false)
const lastYearLoading = ref(false)
// 弹窗下半截的「当天写的全部内容」（v3.69.11）：按弹窗当前日期另取，与条目表互不阻塞
const detailDate = ref('')
const detailJournalContent = ref('')
const detailJournalLoading = ref(false)
const detailJournalError = ref('')
const otypeLabel = (v: string) => OTYPE_OPTIONS.find(o => o.value === v)?.label ?? v
const detailColumns = [
  { prop: 'title', label: '主题', minWidth: 200 },
  { prop: 'otype', label: '类型', width: 100, formatter: (v: string) => otypeLabel(v) },
  { prop: 'total', label: '总字数', width: 100, align: 'right' as const },
  { prop: 'flag', label: '标签', minWidth: 100 },
  { prop: 'remark', label: '一句话', minWidth: 180 },
]

/** 取当天全文并渲染进弹窗；`detailDate` 变了就丢弃旧响应（快速换日期不串台） */
async function loadDetailJournal(day: string) {
  detailJournalContent.value = ''
  detailJournalError.value = ''
  detailJournalLoading.value = true
  try {
    const res = await getDayJournal({ date: day })
    if (detailDate.value !== day) return
    detailJournalContent.value = res.data.content || ''
  } catch (err) {
    if (detailDate.value !== day) return
    detailJournalError.value = apiErrorText(err, '读取当天正文失败')
  } finally {
    if (detailDate.value === day) detailJournalLoading.value = false
  }
}

async function onCellClick(date: string) {
  detailDate.value = date
  detailTitle.value = `${date} 日记`
  detailEmptyText.value = undefined
  detailVisible.value = true
  detailItems.value = []
  detailJournalContent.value = ''
  detailJournalError.value = ''
  detailLoading.value = true
  try {
    const res = await getOnedayDailyDetail({ date })
    if (detailDate.value !== date) return
    const data: any = res.data
    const items = data.items || []
    detailItems.value = items
    if (items.length) loadDetailJournal(date)
  } catch {
    if (detailDate.value === date) ElMessage.error('获取明细失败')
  } finally {
    if (detailDate.value === date) detailLoading.value = false
  }
}

/**
 * 页头「去年今日」：去年同月同日的日记条目。
 *
 * 🔴 目标日期由后端给（闰日落到去年 2-28），前端不推算、也不传日期；
 * 🔴 先等接口回来再开弹窗 —— 请求失败只报错、**不**开一个「没有记录」，
 *    否则「取不到」会被伪装成「去年今天没写」。
 */
async function openLastYearToday() {
  lastYearLoading.value = true
  try {
    const res = await getLastYearToday()
    const data: any = res.data
    detailDate.value = data.date
    detailTitle.value = `去年今日 · ${data.date} 日记`
    detailEmptyText.value = `去年的今天（${data.date}）没有记录`
    const items = data.items || []
    detailItems.value = items
    detailJournalContent.value = ''
    detailJournalError.value = ''
    detailVisible.value = true
    if (items.length) loadDetailJournal(data.date)
  } catch (err) {
    ElMessage.error(apiErrorText(err, '获取去年今日日记失败'))
  } finally {
    lastYearLoading.value = false
  }
}
</script>

<style scoped lang="scss">
// ── 页面头部 ──
.page-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 24px;

  .header-left {
    display: flex;
    align-items: center;
    gap: 12px;

    .page-title {
      margin: 0;
      font-size: 24px;
      font-weight: 600;
      color: var(--el-text-color-primary);
    }
    .module-tag { font-size: 12px; }
  }
  .header-actions { display: flex; gap: 12px; }
}

// ── 统计卡片 ──
.stats-section { margin-bottom: 24px; }

.stat-card {
  :deep(.el-card__body) { padding: 20px; }

  .stat-content {
    display: flex;
    align-items: center;
    gap: 16px;

    .stat-icon {
      width: 48px; height: 48px;
      border-radius: 8px;
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 20px;
    }
    .stat-info {
      .stat-value { font-size: 24px; font-weight: 600; line-height: 1; color: var(--el-text-color-primary); margin-bottom: 4px; }
      .stat-label { font-size: 14px; color: var(--el-text-color-regular); }
    }
  }
}

// ── 日历热图 ──
.heatmap-card {
  margin-bottom: 20px;

  .card-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 0 10px;
    span { font-size: 16px; font-weight: 500; }

    .year-switcher {
      display: flex;
      align-items: center;
      gap: 8px;

      .year-label {
        font-size: 16px; font-weight: 600; color: var(--el-text-color-primary);
        min-width: 48px; text-align: center;
      }
    }
  }

  .heatmap-body {
    padding: 4px 8px 12px;

    .heatmap-grid {
      display: flex; gap: 4px; overflow-x: auto;

      .heatmap-month {
        flex: 1; min-width: 0; display: flex; flex-direction: column;

        .month-label {
          font-size: 11px; color: #6B7280; text-align: center;
          margin-bottom: 4px; width: 100%;
        }

        .month-days {
          display: flex; flex-direction: column; gap: 2px; width: 100%;

          .heatmap-day {
            width: 100%; height: 10px;
            border-radius: 2px; cursor: default;

            &:hover {
              outline: 1px solid rgba(0,0,0,0.4);
              outline-offset: 0;
            }
          }
        }
      }
    }

    .heatmap-footer {
      display: flex; align-items: center; gap: 2px; margin-top: 8px;

      .legend-label { font-size: 10px; color: #9CA3AF; }
      .legend-block {
        width: 8px; height: 8px; border-radius: 1px; display: inline-block;
      }
      .legend-summary { margin-left: 12px; font-size: 11px; color: #6B7280;
        strong { color: var(--el-text-color-primary); }
      }
    }
  }
}

// ── 通用卡片区 ──
.section-card { margin-bottom: 16px; }

.filter-tabs-card {
  :deep(.el-card__body) { padding: 12px 16px; }
}

// ── 筛选栏 ──
.filter-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px;

  .search-input { width: 200px; }
  .filter-select { width: 120px; }
  .flag-tag { margin-right: 4px; }
  .flag-empty { color: #c0c4cc; }

  .filter-actions {
    display: flex;
    align-items: center;
    gap: 8px;
    margin-left: auto;
  }
}

// ── 数据表格 ──
.table-card {
  :deep(.el-card__body) { padding: 20px; }

  .pagination-container {
    margin-top: 20px;
    display: flex;
    justify-content: flex-end;
  }
}

.editable-cell {
  cursor: pointer; padding: 2px 4px; border-radius: 3px; display: inline-block;
  &:hover { background: var(--el-fill-color-light); color: var(--el-color-primary); }
}

.logseq-title.has-logseq {
  color: var(--el-color-primary);
  font-weight: 500;
}

.logseq-icon {
  margin-left: 4px;
  font-size: 14px;
  color: var(--el-color-primary);
  vertical-align: middle;
}

.dialog-footer {
  display: flex;
  justify-content: flex-end;
  gap: 12px;
}

// ── 标签（预设 + 自定义） ──
.tags-wrapper {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}

.preset-label {
  font-size: 12px;
  color: #999;
  flex-shrink: 0;
}

.preset-tag {
  cursor: pointer;
  transition: all 0.2s;

  &:hover { opacity: 0.8; }

  &.selected {
    background: #ecf5ff;
    border-color: #409eff;
    color: #409eff;
  }
}

.custom-tags {
  display: flex;
  align-items: center;
  gap: 4px;
  flex-wrap: wrap;
}

/* ─── 单日明细弹窗下半截：当天全文（v3.69.11）─── */
.detail-journal {
  margin-top: 14px;
  border-top: 1px solid var(--el-border-color-lighter);
  padding-top: 10px;

  .journal-title {
    font-size: 13px;
    font-weight: 600;
    color: var(--el-text-color-regular);
    margin-bottom: 8px;
  }

  .journal-body {
    min-height: 60px;
    max-height: 38vh;
    overflow-y: auto;
    padding-right: 4px;
  }

  .journal-content {
    font-size: 13px;
    line-height: 1.8;
    color: var(--el-text-color-primary);
  }

  .journal-error {
    padding: 16px 0;
    text-align: center;
    font-size: 13px;
    color: var(--el-color-danger);
  }

  .journal-empty {
    padding: 16px 0;
    text-align: center;
    font-size: 13px;
    color: var(--el-text-color-secondary);
  }
}
</style>
