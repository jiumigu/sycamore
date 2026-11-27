<template>
  <div class="media-stats-view">
    <div class="page-header">
      <div class="header-left">
        <h2 class="page-title">📊 影视统计</h2>
        <el-tag type="primary" class="module-tag">影视观看 · 形态与节奏</el-tag>
      </div>
      <div class="header-actions">
        <el-button :loading="loading" @click="fetchData">
          <el-icon><Refresh /></el-icon>刷新
        </el-button>
        <el-button type="primary" plain @click="goBack">
          <el-icon><ArrowLeft /></el-icon>返回影视观看
        </el-button>
      </div>
    </div>

    <div v-loading="loading" class="page-body">
      <el-row :gutter="20" class="mini-row">
        <el-col :span="6">
          <el-card class="mini-card" shadow="never">
            <div class="mini-value">{{ stats?.total_count ?? 0 }}</div>
            <div class="mini-label">全部记录</div>
          </el-card>
        </el-col>
        <el-col :span="6">
          <el-card class="mini-card" shadow="never">
            <!-- 完成率：分母只有「看完 + 弃剧」，想看不算。分母为 0 时是「—」，
                 不是 0%，也不是 100% —— 那种数会让人以为自己在稳步推进 -->
            <div class="mini-value">
              {{ stats?.completion_rate === null || stats?.completion_rate === undefined ? '—' : `${stats.completion_rate.toFixed(1)}%` }}
            </div>
            <div class="mini-label">
              完成率<template v-if="stats">（{{ stats.finished_count }} / {{ stats.finished_count + stats.dropped_count }} 部有结论）</template>
            </div>
          </el-card>
        </el-col>
        <el-col :span="6">
          <el-card class="mini-card" shadow="never">
            <div class="mini-value">
              {{ stats?.avg_rating === null || stats?.avg_rating === undefined ? '—' : stats.avg_rating.toFixed(1) }}
            </div>
            <div class="mini-label">
              平均分<template v-if="stats?.rated_count">（{{ stats.rated_count }} 部有评）</template>
            </div>
          </el-card>
        </el-col>
        <el-col :span="6">
          <el-card class="mini-card" shadow="never">
            <div class="mini-value">{{ stats?.to_watch_count ?? 0 }}</div>
            <div class="mini-label">想看（不计入完成率）</div>
          </el-card>
        </el-col>
      </el-row>

      <el-row :gutter="20">
        <el-col :span="14">
          <el-card class="chart-card" shadow="never">
            <template #header>
              <div class="card-header">
                <span>近 12 个月看完数</span>
                <span class="card-tip">只数「看完」，弃剧不在这张图里</span>
              </div>
            </template>
            <div v-if="hasMonthly" ref="monthChartRef" class="chart-container" />
            <el-empty v-else description="近 12 个月还没有看完的记录" :image-size="90" />
          </el-card>
        </el-col>
        <el-col :span="10">
          <el-card class="chart-card" shadow="never">
            <template #header>
              <div class="card-header">
                <span>形态分布</span>
                <span class="card-tip">电影 / 剧集</span>
              </div>
            </template>
            <div v-if="formData.length" ref="formChartRef" class="chart-container" />
            <el-empty v-else description="还没有记录" :image-size="90" />
          </el-card>
        </el-col>
      </el-row>

      <div v-if="stats && stats.unattributed_count > 0" class="data-gap">
        有 <b>{{ stats.unattributed_count }}</b> 条记录没填主创 —— 它们不会出现在主创榜上。
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { ArrowLeft, Refresh } from '@element-plus/icons-vue'
import * as echarts from 'echarts'
import * as mediaApi from '../api/mediaApi'
import type { MediaStats } from '../types/mediaTypes'

const router = useRouter()

const loading = ref(false)
const stats = ref<MediaStats | null>(null)

const monthChartRef = ref<HTMLDivElement>()
const formChartRef = ref<HTMLDivElement>()
let monthChart: echarts.ECharts | null = null
let formChart: echarts.ECharts | null = null

const monthly = computed(() => stats.value?.monthly_finished || [])
const hasMonthly = computed(() => monthly.value.some(m => m.count > 0))
const formData = computed(() => (stats.value?.form_stats || []).filter(f => f.count > 0))

/** `2026-11` → `11月`；跨年那几个月带上年份，否则「1 月」会出现两次分不清 */
function monthLabel(month: string, index: number): string {
  const [y, m] = month.split('-')
  const prev = index > 0 ? monthly.value[index - 1].month.split('-')[0] : y
  const mm = `${Number(m)}月`
  return y !== prev ? `${y.slice(2)}年${mm}` : mm
}

async function fetchData() {
  loading.value = true
  try {
    const resp = await mediaApi.getMediaStats()
    stats.value = resp.data
    await nextTick()
    renderMonthChart()
    renderFormChart()
  } catch {
    ElMessage.error('获取统计失败')
  } finally {
    loading.value = false
  }
}

function renderMonthChart() {
  const el = monthChartRef.value
  if (!el) {
    monthChart?.dispose()
    monthChart = null
    return
  }
  if (!monthChart) monthChart = echarts.init(el)
  const rows = monthly.value
  monthChart.setOption({
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' },
      formatter: (ps: unknown) => {
        const arr = ps as Array<{ dataIndex: number; value: number }>
        if (!Array.isArray(arr) || !arr.length) return ''
        const item = arr[0]
        const row = rows[item.dataIndex]
        return `${row.month}：<b>${item.value}</b> 部`
      } },
    grid: { left: '3%', right: '4%', bottom: '3%', top: '12%', containLabel: true },
    xAxis: {
      type: 'category',
      data: rows.map((m, i) => monthLabel(m.month, i)),
      // `interval: 0` ⇒ 12 个标签全显示：默认会自动隔一个省一个，
      // 于是「这个月到底是几根柱子」得靠数格子，看着像图缺了数据。
      axisLabel: { fontSize: 10, interval: 0 },
    },
    yAxis: { type: 'value', minInterval: 1, name: '部' },
    series: [{
      type: 'bar',
      barWidth: '46%',
      data: rows.map((m, i) => ({
        value: m.count,
        itemStyle: i === rows.length - 1
          ? { color: '#F5A623', borderRadius: [4, 4, 0, 0] }
          : { color: '#409EFF', borderRadius: [4, 4, 0, 0] },
      })),
    }],
  }, true)
}

function renderFormChart() {
  const el = formChartRef.value
  if (!el) {
    formChart?.dispose()
    formChart = null
    return
  }
  if (!formChart) formChart = echarts.init(el)
  const rows = formData.value
  formChart.setOption({
    tooltip: { trigger: 'item', formatter: '{b}：{c} 部（{d}%）' },
    legend: { bottom: 0, icon: 'circle' },
    series: [{
      type: 'pie',
      radius: ['48%', '68%'],
      center: ['50%', '45%'],
      itemStyle: { borderRadius: 8, borderColor: '#fff', borderWidth: 2 },
      label: { formatter: '{b}\n{c}' },
      data: rows.map(f => ({ name: f.form_display, value: f.count })),
    }],
  }, true)
}

function handleResize() {
  monthChart?.resize()
  formChart?.resize()
}

function goBack() {
  router.push('/watch')
}

onMounted(() => {
  fetchData()
  window.addEventListener('resize', handleResize)
})

onUnmounted(() => {
  window.removeEventListener('resize', handleResize)
  monthChart?.dispose()
  formChart?.dispose()
  monthChart = null
  formChart = null
})
</script>

<style scoped lang="scss">
.media-stats-view {
  padding: 20px;
  background-color: var(--el-bg-color-page);
  min-height: 100vh;
}

.page-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 18px;
  .header-left {
    display: flex;
    align-items: center;
    gap: 12px;
    .page-title { margin: 0; font-size: 22px; font-weight: 600; color: var(--el-text-color-primary); }
    .module-tag { font-size: 12px; }
  }
  .header-actions { display: flex; gap: 12px; }
}

.mini-row {
  margin-bottom: 18px;
  .mini-card {
    :deep(.el-card__body) { padding: 16px 18px; }
    .mini-value { font-size: 24px; font-weight: 600; color: var(--el-text-color-primary); line-height: 1.2; }
    .mini-label { margin-top: 4px; font-size: 12px; color: var(--el-text-color-secondary); }
  }
}

.chart-card {
  :deep(.el-card__header) { padding: 14px 18px; }
  .card-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 10px;
    span { font-size: 15px; font-weight: 500; }
    .card-tip { font-size: 12px; font-weight: 400; color: var(--el-text-color-secondary); }
  }
  .chart-container { height: 320px; width: 100%; padding: 8px; }
}

.data-gap {
  margin-top: 14px;
  padding: 10px 14px;
  border-radius: 8px;
  background: var(--el-fill-color-lighter);
  font-size: 12px;
  color: var(--el-text-color-secondary);
  b { color: var(--el-color-warning-dark-2); }
}

@media (max-width: 768px) {
  .page-header { flex-direction: column; align-items: stretch; gap: 16px; }
  .mini-row .el-col { width: 100%; margin-bottom: 12px; }
}
</style>
