<template>
  <div class="bill-list-view">
    <!-- 支出必要性小结（必要/可选/冲动/未标记） -->
    <div class="necessity-summary">
      <span class="sum-label"><el-icon><DataAnalysis /></el-icon> 支出小结</span>
      <span v-for="s in statsList" :key="s.necessity" class="sum-item">
        <el-tag :type="necessityTagType(s.necessity)" size="small" effect="plain">
          {{ s.necessity === 'unmarked' ? '未标记' : s.necessity }}
        </el-tag>
        {{ s.count }} 笔
        <b>¥{{ formatAmount(s.total, 0) }}</b>
      </span>
      <span class="sum-grand">共 {{ statsGrand.count }} 笔 / ¥{{ formatAmount(statsGrand.total, 0) }}</span>
    </div>

    <!-- 消费效果小结（旺自己/克自己/未标记，仅支出） -->
    <div class="necessity-summary effect-summary">
      <span class="sum-label"><el-icon><DataAnalysis /></el-icon> 消费效果</span>
      <span v-for="s in effectStatsList" :key="s.effect" class="sum-item">
        <el-tag :style="effectTagStyle(s.effect)" size="small" effect="plain">
          {{ s.effect === 'unmarked' ? '未标记' : s.effect }}
        </el-tag>
        {{ s.count }} 笔
        <b>¥{{ formatAmount(s.total, 0) }}</b>
      </span>
      <span class="sum-grand">共 {{ effectStatsGrand.count }} 笔 / ¥{{ formatAmount(effectStatsGrand.total, 0) }}</span>
    </div>

    <!-- 赎回归属小结（为自己/过渡/为别人/不计入/未标记，收入支出合计） -->
    <div class="necessity-summary period-summary">
      <span class="sum-label"><el-icon><Collection /></el-icon> 赎回归属</span>
      <span v-for="s in periodStatsList" :key="s.period_tag" class="sum-item">
        <el-tag :style="periodTagStyle(s.period_tag)" size="small" effect="plain">
          {{ s.period_tag === 'unmarked' ? '未标记' : s.period_tag }}
        </el-tag>
        {{ s.count }} 笔
        <b>¥{{ formatAmount(s.total, 0) }}</b>
      </span>
      <span class="sum-grand">共 {{ periodStatsGrand.count }} 笔 / ¥{{ formatAmount(periodStatsGrand.total, 0) }}</span>
    </div>

    <!-- 工具条 -->
    <div class="bill-toolbar">
      <el-button type="primary" @click="openForm()">
        <el-icon><Plus /></el-icon>新增账单
      </el-button>

      <el-dropdown trigger="click" :disabled="!canBatch" @command="applyBatch">
        <el-button :disabled="!canBatch">
          批量标记<el-badge v-if="selectedExpenseCount" :value="selectedExpenseCount" class="batch-badge" />
        </el-button>
        <template #dropdown>
          <el-dropdown-menu>
            <el-dropdown-item v-for="n in NECESSITY_CHOICES" :key="n" :command="n">
              <el-tag :type="necessityTagType(n)" size="small" effect="plain">{{ n }}</el-tag>
            </el-dropdown-item>
          </el-dropdown-menu>
        </template>
      </el-dropdown>

      <el-dropdown trigger="click" :disabled="!canPeriodBatch" @command="applyBatchPeriodTag">
        <el-button :disabled="!canPeriodBatch">
          批量归属<el-badge v-if="selectedRows.length" :value="selectedRows.length" class="batch-badge" />
        </el-button>
        <template #dropdown>
          <el-dropdown-menu>
            <el-dropdown-item v-for="t in PERIOD_TAGS" :key="t" :command="t">
              <el-tag :style="periodTagStyle(t)" size="small" effect="plain">{{ t }}</el-tag>
            </el-dropdown-item>
          </el-dropdown-menu>
        </template>
      </el-dropdown>

      <el-dropdown trigger="click" :disabled="!canBatch" @command="applyBatchEffect">
        <el-button :disabled="!canBatch">
          批量效果<el-badge v-if="selectedExpenseCount" :value="selectedExpenseCount" class="batch-badge" />
        </el-button>
        <template #dropdown>
          <el-dropdown-menu>
            <el-dropdown-item v-for="e in EFFECT_VALUES" :key="e" :command="e">
              <el-tag :style="effectTagStyle(e)" size="small" effect="plain">{{ e }}</el-tag>
            </el-dropdown-item>
          </el-dropdown-menu>
        </template>
      </el-dropdown>

      <el-select
        v-model="necessityFilter" size="small" clearable placeholder="必要性" style="width: 110px"
        @change="reloadFromFilter"
      >
        <el-option v-for="o in necessityFilterOptions" :key="o.value" :label="o.label" :value="o.value" />
      </el-select>

      <el-select
        v-model="effectFilter" size="small" clearable placeholder="效果" style="width: 100px"
        @change="reloadFromFilter"
      >
        <el-option v-for="o in effectFilterOptions" :key="o.value" :label="o.label" :value="o.value" />
      </el-select>

      <el-select
        v-model="periodTagFilter" size="small" clearable placeholder="赎回归属" style="width: 110px"
        @change="reloadFromFilter"
      >
        <el-option v-for="o in PERIOD_TAG_FILTER_OPTIONS" :key="o.value" :label="o.label" :value="o.value" />
      </el-select>

      <el-select v-model="billTypeFilter" size="small" clearable placeholder="类型" style="width: 96px" @change="reloadFromFilter">
        <el-option label="收入" value="收入" />
        <el-option label="支出" value="支出" />
      </el-select>

      <el-date-picker
        v-model="billDateRange" size="small" type="daterange" value-format="YYYY-MM-DD"
        start-placeholder="开始" end-placeholder="结束" style="width: 236px"
        @change="onRangeChange"
      />

      <el-input
        v-model="billSearch" placeholder="搜索备注 / 商户 / 分类 / 子分类" clearable size="small" style="width: 190px"
        @keyup.enter="applySearch" @clear="applySearch"
      >
        <template #prefix><el-icon><Search /></el-icon></template>
      </el-input>

      <el-button size="small" @click="resetFilters">重置</el-button>
      <span class="total-hint">共 {{ billTotal }} 条</span>
    </div>

    <!-- 表格 -->
    <el-table
      :data="bills" v-loading="billsLoading" stripe size="small" max-height="480"
      @selection-change="(rows: any[]) => (selectedRows = rows)"
    >
      <el-table-column type="selection" width="42" :selectable="(row: any) => true" />
      <el-table-column label="日期" width="104">
        <template #default="{ row }">{{ (row.date || '').slice(0, 10) }}</template>
      </el-table-column>
      <el-table-column label="类型" width="56" prop="transaction_type" />
      <el-table-column label="金额" width="96" align="right">
        <template #default="{ row }">
          <span :class="row.transaction_type === '收入' ? 'amount income' : 'amount'">
            {{ formatSignedAmount(row.transaction_type === '收入' ? Number(row.amount) : -Number(row.amount), 0, true) }}
          </span>
        </template>
      </el-table-column>
      <el-table-column label="必要性" width="106">
        <template #default="{ row }">
          <el-select
            v-if="row.transaction_type === '支出'"
            size="small" :model-value="row.necessity || ''" style="width: 100px"
            @change="(v: string) => onRowNecessityChange(row, v)"
          >
            <el-option v-for="o in necessitySelectOptions" :key="o.value" :label="o.label" :value="o.value" />
          </el-select>
          <span v-else class="muted">-</span>
        </template>
      </el-table-column>
      <el-table-column label="效果" width="106">
        <template #default="{ row }">
          <el-select
            v-if="row.transaction_type === '支出'"
            size="small" :model-value="row.effect || ''" style="width: 100px"
            @change="(v: string) => onRowEffectChange(row, v)"
          >
            <el-option v-for="o in effectSelectOptions" :key="o.value" :label="o.label" :value="o.value" />
          </el-select>
          <span v-else class="muted">-</span>
        </template>
      </el-table-column>
      <el-table-column label="归属" width="150">
        <template #default="{ row }">
          <div class="period-cell">
            <el-select
              size="small" :model-value="row.period_tag || ''" style="width: 100px"
              @change="(v: string) => onRowPeriodTagChange(row, v)"
            >
              <el-option label="未标记" value="" />
              <el-option v-for="t in PERIOD_TAGS" :key="t" :label="t" :value="t" />
            </el-select>
            <el-tag v-if="row.exclude_from_period" size="small" type="info" effect="plain">不计入</el-tag>
          </div>
        </template>
      </el-table-column>
      <el-table-column label="分类" width="76" prop="category" show-overflow-tooltip />
      <!-- 子分类紧挨分类：分类是大类（食品酒水）、子分类是细类（早午晚餐），
           两者在数据里从不重复，只看分类等于拿到一半信息。
           空值留白、不写破折号（§39：数值占位、文本留白）。 -->
      <el-table-column label="子分类" width="96" prop="subcategory" show-overflow-tooltip />
      <el-table-column label="商户" width="104" prop="merchant" show-overflow-tooltip />
      <el-table-column label="备注" min-width="150" show-overflow-tooltip>
        <template #default="{ row }">{{ row.notes || '-' }}</template>
      </el-table-column>
      <el-table-column label="操作" width="100" fixed="right">
        <template #default="{ row }">
          <el-button size="small" link @click="openForm(row)">编辑</el-button>
          <el-button size="small" link type="danger" @click="handleDelete(row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>

    <!-- 筛选结果总计 —— 位置在分页栏上方。
         🔴 统计的是**当前筛选条件下全部结果**（跨页），不是当前页 20 行的小计；
         与列表共用 `filterParams()`，两者永远同源，不会各算各的。 -->
    <div v-if="billTotals" class="bill-totals">
      <span class="totals-hint">本轮筛选合计</span>
      <span class="totals-item">共 <b>{{ billTotals.count }}</b> 笔</span>
      <span v-if="billTotals.income" class="totals-item">
        收入 <b class="amount income">¥{{ formatAmount(billTotals.income) }}</b>
      </span>
      <span v-if="billTotals.expense" class="totals-item">
        支出 <b class="amount">¥{{ formatAmount(billTotals.expense) }}</b>
      </span>
      <span v-if="billTotals.count" class="totals-item">
        净额 <b class="amount" :class="{ income: billTotals.net > 0 }">{{ formatSignedAmount(billTotals.net, 2, true) }}</b>
      </span>
    </div>

    <el-pagination
      v-model:current-page="billPage" :page-size="PAGE_SIZE" :total="billTotal"
      layout="prev, pager, next" small style="margin-top: 10px; justify-content: center"
      @current-change="loadBills"
    />

    <!-- 新增/编辑弹窗 -->
    <el-dialog v-model="formVisible" :title="editingId ? '编辑账单' : '新增账单'" width="520px" :close-on-click-modal="false">
      <el-form :model="form" label-width="80px" size="small">
        <el-row :gutter="10">
          <el-col :span="12">
            <el-form-item label="类型" required>
              <el-select v-model="form.transaction_type" style="width: 100%" @change="onTypeChange">
                <el-option label="收入" value="收入" />
                <el-option label="支出" value="支出" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="金额" required>
              <el-input-number v-model="form.amount" :min="0" :precision="2" style="width: 100%" />
            </el-form-item>
          </el-col>
        </el-row>
        <el-form-item v-if="form.transaction_type === '支出'" label="必要性">
          <el-radio-group v-model="form.necessity">
            <el-radio-button v-for="n in NECESSITY_CHOICES" :key="n" :value="n">{{ n }}</el-radio-button>
            <el-radio-button value="">不标记</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item v-if="form.transaction_type === '支出'" label="效果">
          <el-radio-group v-model="form.effect">
            <el-radio-button v-for="e in EFFECT_VALUES" :key="e" :value="e">{{ e }}</el-radio-button>
            <el-radio-button value="">不标记</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="赎回归属">
          <el-select v-model="form.period_tag" clearable placeholder="选择归属（收入支出都标）" style="width: 100%">
            <el-option v-for="t in PERIOD_TAGS" :key="t" :label="t" :value="t" />
          </el-select>
        </el-form-item>
        <el-form-item label="不计入归属期">
          <el-switch v-model="form.exclude_from_period" />
          <span class="inject-hint">开 = 这笔钱不算进 3 年归属期的「为自己净消耗」</span>
        </el-form-item>
        <!-- 中途注入只对收入有意义：注入是「钱进来」。
             🔴 它和「赎回归属」是**两把正交的尺子**：归属管「这笔钱算不算自己的生活支出」，
                注入管「这笔钱有没有补进赎回池」。所以不塞进归属枚举（那会让归属多一个
                兜底桶），而是单独一维。 -->
        <el-form-item v-if="form.transaction_type === '收入'" label="中途注入">
          <el-switch v-model="form.pool_inject" :disabled="!injectReady" />
          <span class="inject-hint">
            <template v-if="injectReady">
              补进赎回池的「中途注入」；标了会从「为自己」净消耗里排除，不重复计算
            </template>
            <template v-else>
              <!-- 🔴 开关留着但禁用：直接隐藏会让「刚建好的一列」凭空消失，
                   用户以为功能没做；禁用它才说得清「现在不能用、为什么不能用」 -->
              暂不可用 —— 后端缺 selfrun_pool_inject 表，先执行数据库迁移
            </template>
          </span>
        </el-form-item>
        <el-row :gutter="10">
          <el-col :span="12">
            <el-form-item label="日期">
              <el-date-picker v-model="form.date" type="datetime" value-format="YYYY-MM-DD HH:mm:ss" style="width: 100%" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="分类">
              <el-input v-model="form.category" placeholder="餐饮/交通…" />
            </el-form-item>
          </el-col>
        </el-row>
        <el-row :gutter="10">
          <el-col :span="12">
            <el-form-item label="商户">
              <el-input v-model="form.merchant" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="子分类">
              <el-input v-model="form.subcategory" placeholder="细类，如 早午晚餐" />
            </el-form-item>
          </el-col>
        </el-row>
        <el-form-item label="备注">
          <el-input v-model="form.notes" type="textarea" :rows="2" placeholder="完善这笔账单的备注说明" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button size="small" @click="formVisible = false">取消</el-button>
        <el-button size="small" type="primary" :loading="saving" @click="saveBill">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { apiErrorText } from '@/shared/utils/apiError'
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Search, DataAnalysis, Collection } from '@element-plus/icons-vue'
import * as wealthApi from '../api/wealthApi'
import { PERIOD_TAGS, PERIOD_TAG_META, PERIOD_TAG_FILTER_OPTIONS, EFFECT_VALUES, EFFECT_META } from '../types/wealthTypes'
import { listPoolInjects, setPoolInject } from '@/modules/selfrun/api/selfrunApi'
import { formatAmount, formatSignedAmount } from '@/shared/utils/format'

/** 外部（月度日历）联动年月：默认按该月筛选 */
const props = defineProps<{ year?: number; month?: number }>()

const NECESSITY_CHOICES = ['必要', '可选', '冲动'] as const
const PAGE_SIZE = 20

const NECESSITY_TAG: Record<string, 'success' | 'warning' | 'danger' | 'info'> = {
  必要: 'success', 可选: 'warning', 冲动: 'danger', unmarked: 'info',
}
function necessityTagType(v: string) {
  return NECESSITY_TAG[v] || 'info'
}
const necessityFilterOptions = [
  { label: '未标记', value: 'unmarked' },
  ...NECESSITY_CHOICES.map((n) => ({ label: n, value: n })),
]
const effectFilterOptions = [
  { label: '未标记', value: 'unmarked' },
  ...EFFECT_VALUES.map((n) => ({ label: n, value: n })),
]
const necessitySelectOptions = [
  ...NECESSITY_CHOICES.map((n) => ({ label: n, value: n })),
  { label: '未标记', value: '' },
]
const effectSelectOptions = [
  ...EFFECT_VALUES.map((n) => ({ label: n, value: n })),
  { label: '未标记', value: '' },
]

/** 消费效果标签配色（旺自己=绿、克自己=红） */
function effectTagStyle(v: string) {
  const m = EFFECT_META[v]
  return m ? { color: m.color, borderColor: m.color, backgroundColor: m.bg } : {}
}

// ─── 赎回归属 ───
function periodTagStyle(tag: string) {
  const m = PERIOD_TAG_META[tag] || PERIOD_TAG_META.unmarked
  return { color: m.color, borderColor: m.color, backgroundColor: m.bg }
}

// ─── 列表 ───
const bills = ref<any[]>([])
const billsLoading = ref(false)
const billTotal = ref(0)
const billPage = ref(1)
const selectedRows = ref<any[]>([])

// ─── 筛选 ───
const billTypeFilter = ref('')
const necessityFilter = ref('')
const effectFilter = ref('')
const periodTagFilter = ref('')
const billSearch = ref('')
const billDateRange = ref<[string, string] | null>(null)
const rangeTouched = ref(false) // 用户是否手动改过日期范围（改过则脱离年月联动）

const defaultMonthRange = computed<[string, string] | null>(() => {
  if (!props.year || !props.month) return null
  const lastDay = new Date(props.year, props.month, 0).getDate()
  const p = (n: number) => String(n).padStart(2, '0')
  return [`${props.year}-${p(props.month)}-01`, `${props.year}-${p(props.month)}-${p(lastDay)}`]
})

watch(
  () => [props.year, props.month],
  () => {
    if (rangeTouched.value) return
    billDateRange.value = defaultMonthRange.value
    billPage.value = 1
    loadBills()
    loadStats()
  },
)

function onRangeChange(val: [string, string] | null) {
  rangeTouched.value = true
  billDateRange.value = val
  billPage.value = 1
  loadBills()
  loadStats()
}
function reloadFromFilter() {
  billPage.value = 1
  loadBills()
}
function applySearch() {
  billPage.value = 1
  loadBills()
}
function resetFilters() {
  billTypeFilter.value = ''
  necessityFilter.value = ''
  effectFilter.value = ''
  periodTagFilter.value = ''
  billSearch.value = ''
  rangeTouched.value = false
  billDateRange.value = defaultMonthRange.value
  billPage.value = 1
  loadBills()
  loadStats()
}

/**
 * 筛选条件的**唯一真源**。
 *
 * 🔴 列表与「筛选结果总计」都必须走这里。各写一份的后果不是报错，而是
 * 两个数字对不上 —— 界面上看不出谁错，只会觉得统计不准。
 */
function filterParams() {
  const params: Record<string, unknown> = {}
  if (billTypeFilter.value) params.transaction_type = billTypeFilter.value
  if (necessityFilter.value) params.necessity = necessityFilter.value
  if (effectFilter.value) params.effect = effectFilter.value
  if (periodTagFilter.value) params.period_tag = periodTagFilter.value
  if (billDateRange.value?.length === 2) {
    params.date_from = billDateRange.value[0]
    params.date_to = billDateRange.value[1]
  }
  if (billSearch.value.trim()) params.search = billSearch.value.trim()
  return params
}

function listParams() {
  return { ...filterParams(), page: billPage.value, page_size: PAGE_SIZE }
}

/** 筛选结果总计（跨页全量，与列表同源） */
const billTotals = ref<{ count: number; income: number; expense: number; net: number } | null>(null)

async function loadTotals() {
  try {
    const res = await wealthApi.getBillTotals(filterParams())
    billTotals.value = res.data
  } catch {
    // 取不到就整行不渲染（模板用 v-if）—— 不留一个可能已过期的旧数字
    billTotals.value = null
  }
}

async function loadBills() {
  billsLoading.value = true
  try {
    // 两者并行、同一轮筛选条件：串行会出现「新列表配旧总计」的一帧
    const [res] = await Promise.all([wealthApi.getBills(listParams()), loadTotals()])
    const data = res.data
    bills.value = (data.results || data) as any[]
    billTotal.value = data.count ?? bills.value.length
  } catch {
    bills.value = []
  } finally {
    billsLoading.value = false
  }
}

// ─── 必要性小结（仅支出，按当前日期范围统计） ───
const statsList = ref<{ necessity: string; count: number; total: number }[]>([])
const statsGrand = ref({ count: 0, total: 0 })

// ─── 赎回归属小结（收入支出合计） ───
const periodStatsList = ref<{ period_tag: string; count: number; total: number }[]>([])
const periodStatsGrand = ref({ count: 0, total: 0 })

// ─── 消费效果小结（仅支出） ───
const effectStatsList = ref<{ effect: string; count: number; total: number }[]>([])
const effectStatsGrand = ref({ count: 0, total: 0 })

async function loadStats() {
  try {
    const params: Record<string, unknown> = { transaction_type: '支出' }
    if (billDateRange.value?.length === 2) {
      params.date_from = billDateRange.value[0]
      params.date_to = billDateRange.value[1]
    }
    const res = await wealthApi.getNecessityStats(params)
    statsList.value = (res.data?.summary || []).filter((s: any) => s.count > 0)
    statsGrand.value = {
      count: res.data?.grand_count ?? 0,
      total: res.data?.grand_total ?? 0,
    }
  } catch {
    statsList.value = []
    statsGrand.value = { count: 0, total: 0 }
  }
  await loadPeriodTagStats()
  await loadEffectStats()
}

async function loadPeriodTagStats() {
  try {
    const params: Record<string, unknown> = {}
    if (billDateRange.value?.length === 2) {
      params.date_from = billDateRange.value[0]
      params.date_to = billDateRange.value[1]
    }
    const res = await wealthApi.getPeriodTagStats(params)
    periodStatsList.value = (res.data?.summary || []).filter((s: any) => s.count > 0)
    periodStatsGrand.value = {
      count: res.data?.grand_count ?? 0,
      total: res.data?.grand_total ?? 0,
    }
  } catch {
    periodStatsList.value = []
    periodStatsGrand.value = { count: 0, total: 0 }
  }
}

async function loadEffectStats() {
  try {
    const params: Record<string, unknown> = { transaction_type: '支出' }
    if (billDateRange.value?.length === 2) {
      params.date_from = billDateRange.value[0]
      params.date_to = billDateRange.value[1]
    }
    const res = await wealthApi.getEffectStats(params)
    effectStatsList.value = (res.data?.summary || []).filter((s: any) => s.count > 0)
    effectStatsGrand.value = {
      count: res.data?.grand_count ?? 0,
      total: res.data?.grand_total ?? 0,
    }
  } catch {
    effectStatsList.value = []
    effectStatsGrand.value = { count: 0, total: 0 }
  }
}

// ─── 批量标记 ───
const selectedExpenseCount = computed(
  () => selectedRows.value.filter((r) => r.transaction_type === '支出').length,
)
const canBatch = computed(() => selectedExpenseCount.value > 0)
const canPeriodBatch = computed(() => selectedRows.value.length > 0)

async function applyBatch(necessity: string) {
  if (!canBatch.value) return
  const ids = selectedRows.value.filter((r) => r.transaction_type === '支出').map((r) => r.id)
  try {
    const res = await wealthApi.batchSetNecessity(ids, necessity)
    ElMessage.success(`已批量标记 ${res.data?.updated ?? ids.length} 笔为「${necessity}」`)
    selectedRows.value = []
    loadBills()
    loadStats()
  } catch {
    ElMessage.error('批量标记失败')
  }
}

async function applyBatchPeriodTag(tag: string) {
  if (!canPeriodBatch.value) return
  const ids = selectedRows.value.map((r) => r.id)
  try {
    const res = await wealthApi.batchSetPeriodTag(ids, tag)
    ElMessage.success(`已批量标记 ${res.data?.updated ?? ids.length} 笔为「${tag}」`)
    selectedRows.value = []
    loadBills()
    loadStats()
  } catch {
    ElMessage.error('批量标记失败')
  }
}

async function applyBatchEffect(effect: string) {
  if (!canBatch.value) return
  const ids = selectedRows.value.filter((r) => r.transaction_type === '支出').map((r) => r.id)
  try {
    const res = await wealthApi.batchSetEffect(ids, effect)
    ElMessage.success(`已批量标记 ${res.data?.updated ?? ids.length} 笔为「${effect}」`)
    selectedRows.value = []
    loadBills()
    loadStats()
  } catch {
    ElMessage.error('批量标记失败')
  }
}

// ─── 行内快速改必要性 ───
async function onRowNecessityChange(row: any, val: string) {
  const prev = row.necessity || ''
  row.necessity = val
  try {
    await wealthApi.updateBill(row.id, { necessity: val })
    loadStats()
  } catch {
    row.necessity = prev
    ElMessage.error('修改失败')
  }
}

// ─── 行内快速改消费效果（仅支出） ───
async function onRowEffectChange(row: any, val: string) {
  const prev = row.effect || ''
  row.effect = val
  try {
    await wealthApi.updateBill(row.id, { effect: val })
    loadEffectStats()
  } catch {
    row.effect = prev
    ElMessage.error('修改失败')
  }
}

// ─── 行内快速改赎回归属（收入支出都生效） ───
async function onRowPeriodTagChange(row: any, val: string) {
  const prev = row.period_tag || ''
  row.period_tag = val
  try {
    await wealthApi.updateBill(row.id, { period_tag: val })
    loadPeriodTagStats()
  } catch {
    row.period_tag = prev
    ElMessage.error('修改失败')
  }
}

// ─── 新增 / 编辑 ───
const formVisible = ref(false)
const saving = ref(false)
const editingId = ref<number | null>(null)
const form = reactive({
  transaction_type: '支出', amount: 0, date: '', category: '', subcategory: '',
  merchant: '', notes: '', necessity: '', effect: '', period_tag: '',
  exclude_from_period: false, pool_inject: false,
})

/** 已标为「中途注入」的账单 id。**只用来预填表单开关**，不参与列表渲染。 */
const poolInjectIds = ref<Set<number>>(new Set())
/** 注入标记能不能用（后端 503 = 表没建）。`false` 时开关禁用并写明原因 */
const injectReady = ref(true)

async function loadPoolInjects() {
  try {
    const res = await listPoolInjects()
    poolInjectIds.value = new Set(res.data.bill_ids)
    injectReady.value = true
  } catch {
    // 后端还没跑 selfrun 0010 迁移时这里是 503。**不弹错**：
    // 记账页本身能正常用，只是这个开关不起作用；弹红框会把「没迁移」说成「记账坏了」。
    // 🔴 但也不能假装一切都好 —— 开关禁用并在旁边写明原因（`injectReady`），
    //    否则用户点它没反应，还以为是浏览器卡了。
    poolInjectIds.value = new Set()
    injectReady.value = false
  }
}

function openForm(row?: any) {
  editingId.value = row?.id ?? null
  form.transaction_type = row?.transaction_type || '支出'
  form.amount = row?.amount != null ? Number(row.amount) : 0
  form.date = row?.date || ''
  form.category = row?.category || ''
  form.subcategory = row?.subcategory || ''
  form.merchant = row?.merchant || ''
  form.notes = row?.notes || ''
  form.necessity = row?.transaction_type === '支出' ? (row?.necessity || '') : ''
  form.effect = row?.transaction_type === '支出' ? (row?.effect || '') : ''
  form.period_tag = row?.period_tag || ''
  form.exclude_from_period = row?.exclude_from_period ?? false
  form.pool_inject = row?.id != null && poolInjectIds.value.has(row.id)
  formVisible.value = true
}

function onTypeChange(t: string) {
  if (t === '收入') {
    form.necessity = ''
    form.effect = ''
  }
  // 支出不能标注入（后端也会拒），切回支出时把开关连同状态一起归零 ——
  // 否则「切到支出再切回收入」会让一个看不见的 `true` 留在这里
  if (t !== '收入') form.pool_inject = false
}

async function saveBill() {
  if (!form.amount) {
    ElMessage.warning('请输入金额')
    return
  }
  saving.value = true
  try {
    // 🔴 `pool_inject` 不在这张表里（wealth_bill_list 是外部表，禁加列），
    //    必须从账单 payload 里摘掉，否则会被账单接口当成未知字段
    const payload: Record<string, unknown> = { ...form }
    delete payload.pool_inject
    if (form.transaction_type === '收入') {
      payload.necessity = ''
      payload.effect = ''
    }
    payload.date = form.date || new Date().toISOString().slice(0, 19).replace('T', ' ')

    let billId = editingId.value
    if (billId) {
      await wealthApi.updateBill(billId, payload)
    } else {
      const res: any = await wealthApi.createBillRecord(payload)
      billId = res?.data?.id ?? res?.data?.bill_id ?? null
    }

    // 标记单独一次请求：账单保存成功不该被标记失败拖回滚（钱已经记进去了）
    if (billId) {
      const want = form.transaction_type === '收入' && form.pool_inject
      const had = poolInjectIds.value.has(billId)
      if (want !== had) {
        try {
          await setPoolInject(billId, want)
          if (want) poolInjectIds.value.add(billId)
          else poolInjectIds.value.delete(billId)
        } catch (err) {
          ElMessage.warning(`账单已保存，但「中途注入」没标上：${apiErrorText(err, '标记失败')}`)
        }
      }
    }

    ElMessage.success('保存成功')
    formVisible.value = false
    loadBills()
    loadStats()
  } catch (err) {
    ElMessage.error(apiErrorText(err, '保存失败'))
  } finally {
    saving.value = false
  }
}

async function handleDelete(row: any) {
  try {
    await ElMessageBox.confirm(
      `确认删除这笔账单（${row.date?.slice(0, 10)} ¥${formatAmount(row.amount, 0)}）？`,
      '删除确认', { type: 'warning' },
    )
    await wealthApi.deleteBill(row.id)
    ElMessage.success('已删除')
    loadBills()
    loadStats()
  } catch { /* 取消 */ }
}

onMounted(() => {
  billDateRange.value = defaultMonthRange.value
  loadBills()
  loadStats()
  loadPoolInjects()
})
</script>

<style scoped>
.bill-list-view {
  /* 默认无外层内边距，由父卡片容器控制 */
}

/* 开关右边那句解释：它是「口径说明」，不是报错 —— 用次级色，别抢眼 */
.inject-hint {
  margin-left: 10px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
  line-height: 1.6;
}

/* 归属列：select 旁并排一个「不计入」小标 */
.period-cell {
  display: flex;
  align-items: center;
  gap: 4px;
}

.necessity-summary {
  display: flex;
  align-items: center;
  gap: 14px;
  flex-wrap: wrap;
  padding: 8px 12px;
  background: var(--el-fill-color-light);
  border-radius: 6px;
  margin-bottom: 10px;
  font-size: 13px;
  color: var(--el-text-color-regular);

  .sum-label {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    font-weight: 600;
    color: var(--el-text-color-primary);
  }
  .sum-item {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    b { color: var(--el-text-color-primary); }
  }
  .sum-grand {
    margin-left: auto;
    color: var(--el-text-color-secondary);
    b { color: #f56c6c; }
  }
}

.bill-toolbar {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: 10px;

  .total-hint {
    margin-left: auto;
    font-size: 12px;
    color: var(--el-text-color-secondary);
  }
  .batch-badge {
    margin-left: 2px;
    :deep(.el-badge__content) { font-size: 10px; }
  }
}

.amount {
  color: #67c23a;
  &.income { color: #f56c6c; }
}
.muted { color: var(--el-text-color-placeholder); }

/* 筛选结果总计（分页栏上方）—— 承接表格的「页脚」感，右对齐 */
.bill-totals {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 16px;
  padding: 8px 12px 0;
  margin-top: 6px;
  border-top: 1px solid var(--el-border-color-lighter);
  font-size: 13px;
  color: var(--el-text-color-regular);
}
.bill-totals .totals-hint {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}
.bill-totals .totals-item {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}
/* 只给「纯数字」加深色；带 .amount 的交给上方收／支配色，
   否则这里会把红绿盖成灰黑 */
.bill-totals .totals-item > b:not(.amount) { color: var(--el-text-color-primary); }
.bill-totals .totals-item .amount { font-weight: 600; }
</style>
