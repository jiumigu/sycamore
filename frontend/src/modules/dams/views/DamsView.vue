<template>
  <div class="page">
    <div class="page-header">
      <div class="header-left">
        <h2>数字资产</h2>
        <span class="subtitle">判决台账 · 按目录判，判决与执行分开记</span>
      </div>
      <div class="header-actions">
        <el-input
          v-model="checkKeyword"
          placeholder="我下了个东西，叫……"
          clearable
          style="width: 240px"
          :prefix-icon="Search"
          @keyup.enter="doCheck"
        />
        <el-button :loading="checking" @click="doCheck">查清过没有</el-button>
      </div>
    </div>

    <div v-if="checkResult" class="check-panel">
      <div class="check-head">
        <span>
          查「{{ checkResult.keyword }}」：
          <b v-if="checkResult.count">{{ checkResult.count }} 条你清过</b>
          <b v-else>没查到你清过同名或同路径的东西</b>
        </span>
        <el-button link @click="checkResult = null">收起</el-button>
      </div>
      <div v-for="hit in checkResult.hits" :key="hit.id" class="check-row">
        <div class="check-main">
          <span class="check-path">{{ hit.rel_path }}</span>
          <span class="check-meta">
            {{ hit.purged_on ? `${hit.purged_on} 清过` : '判过清、没记执行' }}
            <template v-if="hit.verdict_reason"> · 理由：{{ hit.verdict_reason }}</template>
            · 当时 {{ formatMb(hit.size_mb) }}
          </span>
        </div>
        <el-button size="small" @click="reacquire(hit)">改判回留</el-button>
      </div>
      <div v-if="checkResult.count" class="check-foot">
        命中不代表同一个文件 —— 名字像、路径像都可能出错。看理由和大小自己判断。
      </div>
    </div>

    <el-tabs v-model="activeTab" class="dams-tabs">
      <el-tab-pane label="概览" name="overview">
        <div v-if="!overview" class="loading-block">读取中…</div>
        <template v-else>
          <!-- 空态也要露出「新增介质」按钮，否则第一次进来无处可点 -->
          <div v-if="overview.media.length === 0" class="empty-guide">
            <div class="empty-title">还没有介质。先加一块，再把扫描清单导进来</div>
            <div>1. 点下面「新增介质」，填名称与容量（容量可留空）</div>
            <div>2. 不确定怎么扫？点「怎么扫」—— 那里能下载扫描脚本，也给出要跑的命令（只读，不动文件）</div>
            <div>3. 介质卡片上「导入清单」直接选 manifest.json —— 不用开终端</div>
            <div class="empty-actions">
              <el-button size="small" @click="openGuide('export')">怎么扫</el-button>
            </div>
          </div>

          <section v-if="overview.media.length" class="section">
            <div class="section-title">风险</div>
            <RiskCards :data="overview" />
          </section>

          <section class="section">
            <div class="section-title">介质与盲区</div>
            <MediaPanel :media="overview.media" @changed="refreshAll" />
          </section>

          <section v-if="overview.media.length" class="section">
            <!-- 一块地方两件事：每次导入「多了/少了多少」＋ 逐条动作流水。
                 前者是汇总（回答「这次清理了多少」），后者是凭据（哪条、几个文件）。
                 默认开汇总：以前默认开流水，满屏「已不在」看不出数量。 -->
            <div class="section-title with-switch">
              <span>导入与清理</span>
              <el-radio-group v-model="ledgerTab" size="small">
                <el-radio-button value="import">导入对账</el-radio-button>
                <el-radio-button value="actions">动作流水</el-radio-button>
              </el-radio-group>
              <span class="freed-line">
                本月腾出 <b>{{ formatMb(overview.freed.month_mb) }}</b>
                <span class="sep">·</span>
                累计 <b>{{ formatMb(overview.freed.total_mb) }}</b>
                <span class="sep">·</span>
                <span class="freed-hint">只算判「清」并真删掉的</span>
              </span>
            </div>
            <ImportLedger v-if="ledgerTab === 'import'" :refresh-token="refreshToken" />
            <ActionLog v-else :refresh-token="refreshToken" />
          </section>
        </template>
      </el-tab-pane>

      <el-tab-pane label="待判决" name="pending" lazy>
        <PendingQueue
          ref="queueRef"
          :media-options="mediaOptions"
          @decide="openDecide"
          @changed="onJudged"
        />
      </el-tab-pane>

      <el-tab-pane label="浏览" name="browse" lazy>
        <BrowseTree
          ref="treeRef"
          :initial-media="firstMediaId"
          :media-options="mediaOptions"
          @decide="openDecide"
          @changed="onJudged"
        />
      </el-tab-pane>

      <el-tab-pane label="备份" name="backup" lazy>
        <BackupPanel ref="backupRef" />
      </el-tab-pane>
    </el-tabs>

    <DecideDialog
      v-model:visible="decideVisible"
      :target="decideTarget"
      :questions="overview?.verdict_questions ?? []"
      @done="onJudged"
    />

    <ScanGuideDialog v-model:visible="guideVisible" :mode="guideMode" />
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Search } from '@element-plus/icons-vue'

import * as api from '../api/damsApi'
import ActionLog from '../components/ActionLog.vue'
import BackupPanel from '../components/BackupPanel.vue'
import BrowseTree from '../components/BrowseTree.vue'
import DecideDialog from '../components/DecideDialog.vue'
import ImportLedger from '../components/ImportLedger.vue'
import MediaPanel from '../components/MediaPanel.vue'
import PendingQueue from '../components/PendingQueue.vue'
import RiskCards from '../components/RiskCards.vue'
import ScanGuideDialog from '../components/ScanGuideDialog.vue'
import { formatMb, type DecideTarget } from '../composables/useDams'
import type { CheckHit, OverviewPayload, ScanMode } from '../types/damsTypes'

const overview = ref<OverviewPayload | null>(null)
const activeTab = ref('overview')
/** 「导入与清理」当前看哪一块：汇总（每次导入）还是逐条流水 */
const ledgerTab = ref<'import' | 'actions'>('import')
/** 子组件跟着父级刷新 —— 导入完、判决完都要重取，不能只刷概览 */
const refreshToken = ref(0)

const decideVisible = ref(false)
const decideTarget = ref<DecideTarget | null>(null)

const guideVisible = ref(false)
const guideMode = ref<ScanMode>('export')

function openGuide(mode: ScanMode) {
  guideMode.value = mode
  guideVisible.value = true
}

const queueRef = ref<InstanceType<typeof PendingQueue> | null>(null)
const treeRef = ref<InstanceType<typeof BrowseTree> | null>(null)
const backupRef = ref<InstanceType<typeof BackupPanel> | null>(null)

const checkKeyword = ref('')
const checking = ref(false)
const checkResult = ref<{ keyword: string; count: number; hits: CheckHit[] } | null>(null)

const mediaOptions = computed(() => (
  (overview.value?.media ?? []).map(item => ({ id: item.id, name: item.name }))
))
const firstMediaId = computed(() => mediaOptions.value[0]?.id ?? null)

async function fetchOverview() {
  try {
    const resp = await api.getOverview()
    overview.value = resp.data as OverviewPayload
  } catch {
    ElMessage.error('概览取数失败')
  }
}

function refreshAll() {
  fetchOverview()
  refreshToken.value += 1
}

function onJudged() {
  fetchOverview()
  queueRef.value?.reload()
  treeRef.value?.reload()
  backupRef.value?.reload()
}

function openDecide(target: DecideTarget) {
  decideTarget.value = target
  decideVisible.value = true
}

async function doCheck() {
  const keyword = checkKeyword.value.trim()
  if (keyword.length < 2) {
    ElMessage.warning('至少两个字')
    return
  }
  checking.value = true
  try {
    const resp = await api.checkDuplicate(keyword)
    checkResult.value = resp.data
  } catch (error: unknown) {
    const detail = (error as { response?: { data?: { detail?: string } } })?.response?.data?.detail
    ElMessage.error(detail || '查询失败')
  } finally {
    checking.value = false
  }
}

async function reacquire(hit: CheckHit) {
  try {
    await api.decideResource(hit.id, {
      verdict: 'keep',
      title_key: hit.title_key,
      reason: '重新下载后改判回留',
    })
    ElMessage.success('已改判为留')
    checkResult.value = null
    onJudged()
  } catch (error: unknown) {
    const detail = (error as { response?: { data?: { detail?: string } } })?.response?.data?.detail
    ElMessage.error(detail || '改判失败')
  }
}

onMounted(fetchOverview)
</script>

<style scoped lang="scss">
.page {
  padding: 16px 20px 32px;
}

.page-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 12px;
}

.header-left {
  display: flex;
  gap: 10px;
  align-items: baseline;
}

.header-left h2 {
  margin: 0;
  font-size: 18px;
}

.subtitle {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.header-actions {
  display: flex;
  gap: 8px;
}

.check-panel {
  margin-bottom: 14px;
  padding: 12px 14px;
  border: 1px solid var(--el-color-warning-light-5);
  border-radius: 8px;
  background: var(--el-color-warning-light-9);
}

.check-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 13px;
}

.check-row {
  display: flex;
  gap: 12px;
  align-items: center;
  padding: 6px 0;
  border-top: 1px dashed var(--el-border-color-lighter);
  margin-top: 6px;
}

.check-main {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.check-path {
  font-weight: 500;
  word-break: break-all;
}

.check-meta {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.check-foot {
  margin-top: 8px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.section {
  margin-bottom: 22px;
}

.section-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--el-text-color-regular);
  margin-bottom: 10px;
}

.section-title.with-switch {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.freed-line {
  margin-left: auto;
  font-size: 12px;
  font-weight: 400;
  color: var(--el-text-color-secondary);
}

.freed-line b {
  color: var(--el-color-primary);
  font-weight: 600;
}

.freed-line .sep {
  margin: 0 4px;
  color: var(--el-text-color-placeholder);
}

.freed-hint {
  color: var(--el-text-color-placeholder);
}

.loading-block {
  padding: 40px 0;
  text-align: center;
  color: var(--el-text-color-secondary);
}

.empty-guide {
  margin-bottom: 16px;
  padding: 14px 16px;
  border: 1px dashed var(--el-border-color);
  border-radius: 8px;
  font-size: 12px;
  line-height: 1.9;
  color: var(--el-text-color-secondary);
}

.empty-title {
  margin-bottom: 4px;
  font-size: 13px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.empty-guide code {
  padding: 1px 5px;
  border-radius: 3px;
  background: var(--el-fill-color);
}

.empty-actions {
  margin-top: 8px;
}
</style>
