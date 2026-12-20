<template>
  <div class="media-view">
    <div class="page-header">
      <div class="header-left">
        <h1 class="page-title">影视观看</h1>
        <el-tag type="primary" class="module-tag">精神滋养</el-tag>
      </div>
      <div class="header-actions">
        <el-button @click="goCreators">
          <el-icon><Trophy /></el-icon>
          主创榜
        </el-button>
        <el-button @click="goStats">
          <el-icon><DataAnalysis /></el-icon>
          统计
        </el-button>
        <el-button type="primary" @click="openCreate">
          <el-icon><Plus /></el-icon>
          记一部
        </el-button>
        <el-button @click="refreshAll">
          <el-icon><Refresh /></el-icon>
          刷新
        </el-button>
      </div>
    </div>

    <!-- 四格：只看四个数（在看 / 今年看完 / 弃剧 / 平均分）。
         想看数不占格子 —— 它没有上限也没有时间性，摆在最显眼的地方只会让人盯着它涨。 -->
    <div class="stats-section">
      <el-row :gutter="20">
        <el-col :span="6">
          <el-card class="stat-card">
            <div class="stat-content">
              <div class="stat-icon" style="background: #e6f7ff">
                <el-icon color="#1890ff"><VideoPlay /></el-icon>
              </div>
              <div class="stat-info">
                <div class="stat-value">{{ stats?.watching_count ?? 0 }}</div>
                <div class="stat-label">在看</div>
              </div>
            </div>
          </el-card>
        </el-col>
        <el-col :span="6">
          <el-card class="stat-card">
            <div class="stat-content">
              <div class="stat-icon" style="background: #f6ffed">
                <el-icon color="#52c41a"><Check /></el-icon>
              </div>
              <div class="stat-info">
                <div class="stat-value">{{ stats?.finished_this_year ?? 0 }}</div>
                <div class="stat-label">今年看完</div>
              </div>
            </div>
          </el-card>
        </el-col>
        <el-col :span="6">
          <el-card class="stat-card">
            <div class="stat-content">
              <div class="stat-icon" style="background: #fff1f0">
                <el-icon color="#f5222d"><CircleClose /></el-icon>
              </div>
              <div class="stat-info">
                <div class="stat-value">{{ stats?.dropped_count ?? 0 }}</div>
                <div class="stat-label">弃剧</div>
              </div>
            </div>
          </el-card>
        </el-col>
        <el-col :span="6">
          <el-card class="stat-card">
            <div class="stat-content">
              <div class="stat-icon" style="background: #fff7e6">
                <el-icon color="#fa8c16"><Star /></el-icon>
              </div>
              <div class="stat-info">
                <!-- 一条都没评时是「—」，不是 0.0：0.0 会被读成「全都给了零分」 -->
                <div class="stat-value">
                  {{ stats?.avg_rating === null || stats?.avg_rating === undefined ? '—' : stats.avg_rating.toFixed(1) }}
                </div>
                <div class="stat-label">平均分<template v-if="stats?.rated_count">（{{ stats.rated_count }} 部有评）</template></div>
              </div>
            </div>
          </el-card>
        </el-col>
      </el-row>
    </div>

    <div class="filter-bar">
      <el-select
        v-model="filters.status"
        placeholder="全部状态"
        clearable
        class="f-item f-status"
        @change="applyFilter"
      >
        <el-option v-for="s in STATUS_OPTIONS" :key="s" :label="STATUS_LABELS[s]" :value="s" />
      </el-select>
      <el-select
        v-model="filters.form"
        placeholder="全部形态"
        clearable
        class="f-item f-form"
        @change="applyFilter"
      >
        <el-option v-for="f in FORM_OPTIONS" :key="f" :label="FORM_LABELS[f]" :value="f" />
      </el-select>
      <!-- 年份筛的是「结束年份」—— 想看/在看没有结束日，选年份它们就不在表里，这是对的 -->
      <el-select
        v-model="filters.year"
        placeholder="全部年份"
        clearable
        class="f-item f-year"
        @change="applyFilter"
      >
        <el-option
          v-for="y in stats?.closed_years || []"
          :key="y"
          :label="`${y} 年`"
          :value="String(y)"
        />
      </el-select>
      <el-select
        v-model="filters.creator"
        placeholder="全部主创"
        clearable
        filterable
        class="f-item f-creator"
        @change="applyFilter"
      >
        <el-option v-for="n in store.creatorNames" :key="n" :label="n" :value="n" />
      </el-select>
      <el-input
        v-model="filters.search"
        placeholder="搜索片名"
        clearable
        class="f-item f-search"
        @keyup.enter="applyFilter"
        @clear="applyFilter"
      >
        <template #prefix>
          <el-icon><Search /></el-icon>
        </template>
      </el-input>
      <el-button v-if="hasFilter" link @click="resetFilter">清空筛选</el-button>
    </div>

    <el-table
      v-loading="store.loading"
      :data="store.list"
      row-key="media_id"
      class="media-table"
      :row-class-name="rowClass"
    >
      <el-table-column label="片名" min-width="220" show-overflow-tooltip>
        <template #default="{ row }">
          <!-- 点片名 = 看详情（只读）：一句话点评全文、评分、日期都在那儿，不必先点「编辑」 -->
          <span class="cell-title" @click="openDetail(row)">{{ row.title }}</span>
        </template>
      </el-table-column>
      <el-table-column label="主创" width="140" show-overflow-tooltip>
        <template #default="{ row }">
          <!-- 点它就是「筛出这个人的全部作品」——这是「找他的其它片」最短的一条路 -->
          <el-button
            v-if="row.creator"
            link
            type="primary"
            class="creator-link"
            @click="filterByCreator(row.creator)"
          >{{ row.creator }}</el-button>
          <span v-else class="is-empty">—</span>
        </template>
      </el-table-column>
      <el-table-column label="形态" width="80">
        <template #default="{ row }">
          <el-tag size="small" effect="plain" type="info">{{ row.form_display }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="状态" width="88">
        <template #default="{ row }">
          <el-tag size="small" effect="plain" :type="statusTag(row.status)">
            {{ row.status_display }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="进度" width="86">
        <template #default="{ row }">
          <span :class="{ 'is-empty': progressText(row) === '—' }">{{ progressText(row) }}</span>
        </template>
      </el-table-column>
      <!-- 🔴 评分用文字不用 `el-rate`：五颗星的宽度在表格里会被裁成
           「★★★★…」，看着像「五星差一点」。数字读得准，星星留给弹窗里打分时用。
           未评是 `—`，不是 0 星 —— 0 星读起来像「给了最低分」。 -->
      <el-table-column label="评分" width="84">
        <template #default="{ row }">
          <span v-if="row.rating === null || row.rating === undefined" class="is-empty">—</span>
          <span v-else class="cell-rating">{{ row.rating }} 星</span>
        </template>
      </el-table-column>
      <el-table-column label="结束日" width="112">
        <template #default="{ row }">
          <span :class="{ 'is-empty': !row.closed_on }">{{ row.closed_on || '—' }}</span>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="112" fixed="right">
        <template #default="{ row }">
          <el-button type="primary" link size="small" @click="openEdit(row)">编辑</el-button>
          <el-button type="danger" link size="small" @click="handleDelete(row)">删除</el-button>
        </template>
      </el-table-column>

      <template #empty>
        <div class="table-empty">
          <div class="empty-title">还没记过。今天看的这部，就是第一条。</div>
          <el-button type="primary" plain size="small" @click="openCreate">记一部</el-button>
        </div>
      </template>
    </el-table>

    <div class="pager">
      <el-pagination
        v-model:current-page="store.currentPage"
        v-model:page-size="store.pageSize"
        :total="store.totalCount"
        :page-sizes="[20, 50, 100]"
        layout="total, sizes, prev, pager, next"
        background
        @current-change="fetchList"
        @size-change="onSizeChange"
      />
    </div>

    <!-- ── 新增 / 编辑 ─────────────────────────────────────── -->
    <el-dialog
      v-model="dialogVisible"
      :title="editingId ? '编辑影视' : '记一部'"
      width="560px"
      :close-on-click-modal="false"
    >
      <el-form
        ref="formRef"
        :model="form"
        :rules="rules"
        :validate-on-rule-change="false"
        label-width="92px"
      >
        <el-form-item label="片名" prop="title">
          <el-input v-model="form.title" placeholder="例如：罗小黑战记2" maxlength="255" />
        </el-form-item>

        <el-form-item label="主创">
          <!-- 只提示不强制：新导演直接敲，已有的点一下。
               补全源含全部状态（后端 `names`），否则刚录的第一部片就搜不到自己写的名字。 -->
          <el-autocomplete
            v-model="form.creator"
            :fetch-suggestions="queryCreator"
            placeholder="导演 / 监督 / 原作者（只填最主要那一位）"
            clearable
            style="width: 100%"
          />
        </el-form-item>

        <el-form-item label="形态" prop="form">
          <el-radio-group v-model="form.form">
            <el-radio-button v-for="f in FORM_OPTIONS" :key="f" :value="f">
              {{ FORM_LABELS[f] }}
            </el-radio-button>
          </el-radio-group>
        </el-form-item>

        <el-form-item label="状态" prop="status">
          <el-select v-model="form.status" style="width: 100%" @change="onStatusChange">
            <el-option v-for="s in STATUS_OPTIONS" :key="s" :label="STATUS_LABELS[s]" :value="s" />
          </el-select>
        </el-form-item>

        <template v-if="form.form === 'series'">
          <el-form-item label="共几集">
            <el-input-number v-model="form.episodes_total" :min="1" :max="9999" controls-position="right" style="width: 160px" />
            <span class="field-hint">留空 = 不知道 / 不记</span>
          </el-form-item>
          <el-form-item v-if="form.status === 'watching'" label="看到第几集">
            <el-input-number v-model="form.episodes_seen" :min="0" :max="form.episodes_total || 9999" controls-position="right" style="width: 160px" />
            <span class="field-hint">0 = 点开了还没看完一集</span>
          </el-form-item>
        </template>

        <el-form-item label="评分">
          <!-- 未评 = `null`（显示 —）；`el-rate` 的 0 在这里映射回 `null`，
               因为后端没有 0 分（0 是书籍那边的「禁止阅读」） -->
          <el-rate v-model="ratingValue" :max="5" show-text :texts="RATING_TEXTS" clearable />
          <span v-if="!ratingValue" class="field-hint">不点 = 还没评</span>
        </el-form-item>

        <el-form-item label="一句话">
          <el-input
            v-model="form.note"
            type="textarea"
            :rows="2"
            resize="none"
            maxlength="500"
            placeholder="看完的感受，或为什么弃"
          />
        </el-form-item>

        <el-form-item label="开始日">
          <el-date-picker
            v-model="form.started_on"
            type="date"
            value-format="YYYY-MM-DD"
            placeholder="哪天开的头（可空）"
            style="width: 100%"
          />
        </el-form-item>

        <!-- 结束日只在「看完 / 弃剧」出现：让它一直显示，就会有人在「在看」时也填上，
             而保存后它会被后端清掉 —— 那种「我明明填了」最难解释。 -->
        <el-form-item v-if="isClosedStatus" label="结束日" prop="closed_on">
          <el-date-picker
            v-model="form.closed_on"
            type="date"
            value-format="YYYY-MM-DD"
            placeholder="看完 / 弃剧那天"
            style="width: 100%"
          />
        </el-form-item>

        <el-form-item label="标签">
          <el-input v-model="form.tags" placeholder="纪录片 / 综艺 / 日漫 / 和谁一起看…（逗号分隔）" maxlength="200" />
        </el-form-item>
      </el-form>

      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="store.submitting" @click="handleSubmit">确定</el-button>
      </template>
    </el-dialog>

    <!-- ── 只读详情 ─────────────────────────────────────── -->
    <el-dialog
      v-model="detailVisible"
      title="影视详情"
      width="560px"
      :close-on-click-modal="false"
    >
      <template v-if="detailItem">
        <el-descriptions :column="2" border class="detail-desc">
          <el-descriptions-item label="片名">{{ detailItem.title }}</el-descriptions-item>
          <el-descriptions-item label="主创">{{ detailItem.creator || '—' }}</el-descriptions-item>
          <el-descriptions-item label="形态">{{ detailItem.form_display }}</el-descriptions-item>
          <el-descriptions-item label="状态">{{ detailItem.status_display }}</el-descriptions-item>
          <el-descriptions-item label="评分">
            <span v-if="detailItem.rating === null || detailItem.rating === undefined" class="is-empty">—</span>
            <span v-else>{{ detailItem.rating }} 星</span>
          </el-descriptions-item>
          <el-descriptions-item label="进度">{{ progressText(detailItem) }}</el-descriptions-item>
          <el-descriptions-item label="开始日">
            <span :class="{ 'is-empty': !detailItem.started_on }">{{ detailItem.started_on || '—' }}</span>
          </el-descriptions-item>
          <el-descriptions-item label="结束日">
            <span :class="{ 'is-empty': !detailItem.closed_on }">{{ detailItem.closed_on || '—' }}</span>
          </el-descriptions-item>
          <el-descriptions-item label="标签" :span="2">
            <span :class="{ 'is-empty': !detailItem.tags }">{{ detailItem.tags || '—' }}</span>
          </el-descriptions-item>
        </el-descriptions>

        <!-- 一句话点评全文：列表里不放它（长文会撑爆行高），这里铺开看全 -->
        <div class="detail-note">
          <div class="detail-note-label">一句话</div>
          <div class="detail-note-text" :class="{ 'is-empty': !detailItem.note }">{{ detailItem.note || '—' }}</div>
        </div>
      </template>

      <template #footer>
        <el-button @click="detailVisible = false">关闭</el-button>
        <el-button type="primary" @click="editFromDetail">编辑</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox, type FormInstance, type FormRules } from 'element-plus'
import {
  Check, CircleClose, DataAnalysis, Plus, Refresh, Search, Star, Trophy, VideoPlay,
} from '@element-plus/icons-vue'
import { useMediaStore } from '../stores/mediaStore'
import { todayLocal } from '@/shared/utils/datetime'
import {
  CLOSED_STATUS, FORM_LABELS, FORM_OPTIONS, RATING_TEXTS, STATUS_LABELS, STATUS_OPTIONS,
  STATUS_TAG_TYPE, emptyMediaForm, progressText,
} from '../types/mediaTypes'
import type { MediaForm, MediaItem, MediaListParams, MediaStatus } from '../types/mediaTypes'

const router = useRouter()
const store = useMediaStore()

const dialogVisible = ref(false)
const editingId = ref<number | null>(null)
/** 编辑前那条的状态 —— 用来判断「是不是正在离开看完/弃剧」（要二次确认） */
const originalStatus = ref<MediaStatus | null>(null)
const formRef = ref<FormInstance>()
const form = ref(emptyMediaForm())
/** `el-rate` 只吃 number：0 表示「没评」，提交时再映射回 `null` */
const ratingValue = ref(0)

// ── 只读详情 ──
const detailVisible = ref(false)
const detailItem = ref<MediaItem | null>(null)

const filters = reactive({
  status: '' as MediaStatus | '',
  form: '' as MediaForm | '',
  year: '',
  creator: '',
  search: '',
})

const rules: FormRules = {
  title: [{ required: true, message: '片名不能为空', trigger: 'blur' }],
}

const stats = computed(() => store.stats)
const isClosedStatus = computed(() => CLOSED_STATUS.includes(form.value.status))

/** 有没有筛选 —— 只影响「清空筛选」按钮显不显示，不参与任何取数 */
const hasFilter = computed(() => Boolean(
  filters.status || filters.form || filters.year || filters.creator || filters.search,
))

function buildParams(): MediaListParams {
  const params: MediaListParams = {}
  if (filters.status) params.status = filters.status
  if (filters.form) params.form = filters.form
  if (filters.year) params.year = filters.year
  if (filters.creator) params.creator = filters.creator
  if (filters.search.trim()) params.search = filters.search.trim()
  return params
}

async function fetchList() {
  try {
    await store.fetchList(buildParams())
  } catch {
    ElMessage.error('获取影视列表失败')
  }
}

/** 换筛选条件回第 1 页；增删改**不回**（否则记完一条会被弹回第一页） */
function applyFilter() {
  store.currentPage = 1
  fetchList()
}

function resetFilter() {
  filters.status = ''
  filters.form = ''
  filters.year = ''
  filters.creator = ''
  filters.search = ''
  applyFilter()
}

function filterByCreator(name: string) {
  filters.creator = name
  applyFilter()
}

function onSizeChange() {
  store.currentPage = 1
  fetchList()
}

async function refreshAll() {
  try {
    await Promise.all([fetchList(), store.fetchStats(), store.fetchCreatorNames()])
  } catch {
    // 卡片没数不该把整页打断（列表已经各自报过错了）
    ElMessage.error('获取统计失败')
  }
}

/** 状态 → 标签色。`STATUS_TAG_TYPE` 是唯一映射，这里只负责兜底与类型收窄。 */
function statusTag(status: string): 'info' | 'primary' | 'success' | 'danger' {
  return STATUS_TAG_TYPE[status as MediaStatus] ?? 'info'
}

/** 看完 / 弃剧的行稍微压暗一点的颜色，方便扫表时把「在看」挑出来 */
function rowClass({ row }: { row: MediaItem }) {
  return CLOSED_STATUS.includes(row.status) ? 'row-closed' : ''
}

// ── 弹窗 ────────────────────────────────────────────────────
function queryCreator(query: string, cb: (arg: Array<{ value: string }>) => void) {
  const q = (query || '').trim()
  const pool = store.creatorNames
  const hit = q ? pool.filter(n => n.includes(q)) : pool
  cb(hit.slice(0, 20).map(n => ({ value: n })))
}

function openCreate() {
  editingId.value = null
  originalStatus.value = null
  form.value = emptyMediaForm()
  ratingValue.value = 0
  dialogVisible.value = true
  formRef.value?.clearValidate()
}

function openEdit(row: MediaItem) {
  editingId.value = row.media_id
  originalStatus.value = row.status
  form.value = {
    title: row.title,
    creator: row.creator || '',
    form: row.form,
    status: row.status,
    rating: row.rating,
    episodes_total: row.episodes_total,
    episodes_seen: row.episodes_seen,
    note: row.note || '',
    started_on: row.started_on || '',
    closed_on: row.closed_on || '',
    tags: row.tags || '',
  }
  ratingValue.value = row.rating ?? 0
  dialogVisible.value = true
  formRef.value?.clearValidate()
}

/** 点片名看详情（只读）。列表接口已把全部字段都发了，直接用行数据，不额外请求。 */
function openDetail(row: MediaItem) {
  detailItem.value = row
  detailVisible.value = true
}

/** 详情弹窗里的「编辑」：关详情、开编辑（复用同一个 openEdit）。 */
function editFromDetail() {
  if (!detailItem.value) return
  const row = detailItem.value
  detailVisible.value = false
  openEdit(row)
}

/** 切到「看完 / 弃剧」时把结束日默认成今天；切回开放状态则清空。
 *  🔴 清空是**有意的**：结束日只属于「有结论」的那两个状态。
 *     后端也会强制置空，这里同步只是让表单所见即所得。 */
function onStatusChange(value: MediaStatus) {
  if (CLOSED_STATUS.includes(value)) {
    if (!form.value.closed_on) form.value.closed_on = todayLocal()
  } else {
    form.value.closed_on = ''
  }
}

async function handleSubmit() {
  if (!formRef.value) return
  try {
    await formRef.value.validate()
  } catch {
    return
  }

  if (form.value.status === 'finished' && !form.value.closed_on) {
    form.value.closed_on = todayLocal()
  }

  const total = form.value.episodes_total
  const seen = form.value.episodes_seen
  if (total !== null && total !== undefined && seen !== null && seen !== undefined && seen > total) {
    ElMessage.warning('看到第几集不能大于总集数')
    return
  }

  // 离开「看完 / 弃剧」⇒ 结束日会被清掉。这是显式抹数据，必须让人看见。
  if (
    editingId.value
    && originalStatus.value
    && CLOSED_STATUS.includes(originalStatus.value)
    && !CLOSED_STATUS.includes(form.value.status)
  ) {
    try {
      await ElMessageBox.confirm(
        '这条记录原来的结束日期会被清空（找不回来）。要继续吗？',
        '结束日期会清空',
        { type: 'warning', confirmButtonText: '继续', cancelButtonText: '算了' },
      )
    } catch {
      return
    }
  }

  const data: Record<string, unknown> = {
    title: form.value.title.trim(),
    creator: form.value.creator.trim(),
    form: form.value.form,
    status: form.value.status,
    // `el-rate` 的 0 在这里回到 `null`：未评不是 0 分
    rating: ratingValue.value || null,
    note: form.value.note,
    started_on: form.value.started_on || null,
    tags: form.value.tags,
  }

  if (CLOSED_STATUS.includes(form.value.status)) {
    data.closed_on = form.value.closed_on || todayLocal()
  } else {
    data.closed_on = null
  }

  // 🔴 集数只在「剧集」时提交；形态改成电影时**不提交这两个字段**，
  //    这样库里的旧值留着（设计稿口径 5：改形态不清空，只是不显示）。
  if (form.value.form === 'series') {
    data.episodes_total = form.value.episodes_total ?? null
    if (form.value.status === 'watching') {
      data.episodes_seen = form.value.episodes_seen ?? null
    }
  }

  try {
    if (editingId.value) {
      await store.updateItem(editingId.value, data)
      ElMessage.success('已更新')
    } else {
      await store.createItem(data)
      ElMessage.success('已记下')
    }
    dialogVisible.value = false
    // 增删改**不回第 1 页**：刚记完的那条就在当前页（默认按更新日倒序，它在最上面）
    await Promise.all([fetchList(), store.fetchStats(), store.fetchCreatorNames()])
  } catch (error: unknown) {
    // 后端把字段错误放在 `{field: [msg]}` 里，直接显示第一句 —— 不要只说「保存失败」
    const detail = (error as { response?: { data?: Record<string, unknown> } })?.response?.data
    let message = '保存失败'
    if (detail && typeof detail === 'object') {
      const first = Object.values(detail)[0]
      if (Array.isArray(first) && first.length) message = String(first[0])
      else if (typeof first === 'string') message = first
    }
    ElMessage.error(message)
  }
}

async function handleDelete(row: MediaItem) {
  try {
    await ElMessageBox.confirm(`删除「${row.title}」？删了就找不回来。`, '确认删除', {
      type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消',
    })
  } catch {
    return
  }
  try {
    await store.removeItem(row.media_id)
    ElMessage.success('已删除')
    // 删空当前页时退到上一页（否则会停在一个空白页上）
    if (store.list.length === 1 && store.currentPage > 1) store.currentPage -= 1
    await Promise.all([fetchList(), store.fetchStats(), store.fetchCreatorNames()])
  } catch {
    ElMessage.error('删除失败')
  }
}

function goCreators() {
  router.push('/watch/creators')
}

function goStats() {
  router.push('/watch/stats')
}

onMounted(() => {
  refreshAll()
})
</script>

<style scoped lang="scss">
.media-view {
  padding: 20px;
  background-color: var(--el-bg-color-page);
  min-height: 100vh;
}

.page-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 20px;
  .header-left {
    display: flex;
    align-items: center;
    gap: 12px;
    .page-title { margin: 0; font-size: 22px; font-weight: 600; color: var(--el-text-color-primary); }
    .module-tag { font-size: 12px; }
  }
  .header-actions { display: flex; gap: 12px; }
}

.stats-section {
  margin-bottom: 18px;
  .stat-card {
    :deep(.el-card__body) { padding: 18px; }
    .stat-content { display: flex; align-items: center; gap: 14px;
      .stat-icon { width: 46px; height: 46px; border-radius: 8px; display: flex; align-items: center; justify-content: center; font-size: 20px; }
      .stat-info {
        .stat-value { font-size: 24px; font-weight: 600; line-height: 1; color: var(--el-text-color-primary); margin-bottom: 4px; }
        .stat-label { font-size: 13px; color: var(--el-text-color-regular); }
      }
    }
  }
}

.filter-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  margin-bottom: 14px;
  .f-item { flex: 0 0 auto; }
  .f-status { width: 118px; }
  .f-form { width: 110px; }
  .f-year { width: 118px; }
  .f-creator { width: 150px; }
  .f-search { width: 200px; }
}

.media-table {
  background: var(--el-bg-color);
  border-radius: 6px;
  :deep(.row-closed) { color: var(--el-text-color-regular); }
  .cell-title {
    color: var(--el-color-primary);
    font-weight: 500;
    cursor: pointer;
    &:hover { text-decoration: underline; }
  }
  .cell-rating { color: var(--el-text-color-primary); }
  .creator-link { font-weight: 400; }
}

.detail-desc { margin-bottom: 16px; }

.detail-note {
  .detail-note-label {
    margin-bottom: 6px;
    font-size: 13px;
    color: var(--el-text-color-secondary);
  }
  .detail-note-text {
    padding: 12px 14px;
    border-radius: 6px;
    background: var(--el-fill-color-light);
    color: var(--el-text-color-primary);
    font-size: 14px;
    line-height: 1.7;
    /* 全文铺开：保留换行、长词折行，不设高度上限 */
    white-space: pre-wrap;
    word-break: break-word;
  }
}

.is-empty { color: var(--el-text-color-placeholder); }

.table-empty {
  padding: 28px 0 24px;
  .empty-title {
    margin-bottom: 14px;
    font-size: 14px;
    color: var(--el-text-color-secondary);
  }
}

.field-hint {
  margin-left: 10px;
  font-size: 12px;
  color: var(--el-text-color-placeholder);
}

.pager {
  display: flex;
  justify-content: flex-end;
  margin-top: 14px;
}

@media (max-width: 768px) {
  .page-header { flex-direction: column; align-items: stretch; gap: 16px; }
  .stats-section .el-row { flex-direction: column; .el-col { width: 100%; margin-bottom: 16px; } }
}
</style>
