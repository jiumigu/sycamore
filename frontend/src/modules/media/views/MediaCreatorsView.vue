<template>
  <div class="media-creators-view">
    <div class="page-header">
      <div class="header-left">
        <h2 class="page-title">🎬 主创榜</h2>
        <el-tag type="primary" class="module-tag">影视观看 · 按主创聚合</el-tag>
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
      <!-- 口径条：把「榜上这些人是怎么来的」和「缺口在哪」都说清楚 -->
      <div class="scope-bar">
        <span class="scope-item"><b>{{ summary.qualified_count }}</b> 位进榜（≥ {{ minRated }} 部有评分）</span>
        <span class="scope-sep">·</span>
        <span class="scope-item"><b>{{ summary.single_count }}</b> 位样本不足</span>
        <span class="scope-sep">·</span>
        <span class="scope-item" :class="{ 'is-warn': summary.unattributed_read_count > 0 }">
          <b>{{ summary.unattributed_read_count }}</b> 部已看没填主创，不进榜
        </span>
        <span class="scope-sep">·</span>
        <span class="scope-item">「看过几部」不含想看</span>
      </div>

      <el-card class="rank-card" shadow="never">
        <template #header>
          <div class="card-header">
            <span>进榜主创</span>
            <span class="card-tip">
              按平均分降序；平均分只算有评分的部数（未评显示 —，不是 0 分）
            </span>
          </div>
        </template>

        <el-table v-if="qualified.length" :data="qualified" row-key="name" class="rank-table">
          <el-table-column type="expand">
            <template #default="{ row }">
              <div class="expand-items">
                <div v-for="m in row.items" :key="m.media_id" class="expand-item">
                  <span class="ei-title">{{ m.title }}</span>
                  <el-tag size="small" effect="plain" type="info">{{ formLabel(m.form) }}</el-tag>
                  <el-tag size="small" effect="plain" :type="statusTag(m.status)">
                    {{ statusLabel(m.status) }}
                  </el-tag>
                  <span class="ei-score" :class="{ 'is-empty': m.rating === null }">
                    {{ m.rating === null ? '未评' : `${m.rating} 星` }}
                  </span>
                  <span class="ei-date">{{ m.closed_on || '—' }}</span>
                </div>
              </div>
            </template>
          </el-table-column>
          <el-table-column label="名次" width="64" align="center">
            <template #default="{ $index }">
              <span class="rank-no" :class="`no-${$index + 1}`">{{ $index + 1 }}</span>
            </template>
          </el-table-column>
          <el-table-column prop="name" label="主创" min-width="150" show-overflow-tooltip />
          <el-table-column label="已看" width="150">
            <template #default="{ row }">
              <span class="count-main">{{ row.read_count }} 部</span>
              <span class="count-sub">
                看完 {{ row.finished_count }}<template v-if="row.dropped_count"> · 弃 {{ row.dropped_count }}</template>
              </span>
            </template>
          </el-table-column>
          <el-table-column label="平均分" width="96" align="center">
            <template #default="{ row }">
              <span v-if="row.avg_rating === null" class="is-empty">—</span>
              <span v-else class="avg-score">{{ row.avg_rating.toFixed(1) }}</span>
            </template>
          </el-table-column>
          <el-table-column label="最高" width="86">
            <template #default="{ row }">
              <span :class="{ 'is-empty': row.best_rating === null }">
                {{ row.best_rating === null ? '—' : `${row.best_rating} 星` }}
              </span>
            </template>
          </el-table-column>
          <el-table-column label="最近看" width="116">
            <template #default="{ row }">{{ lastWatched(row) }}</template>
          </el-table-column>
        </el-table>

        <el-empty
          v-else
          :description="`还没有主创达到 ${minRated} 部有评分`"
          :image-size="80"
        />
      </el-card>

      <el-card class="single-card" shadow="never">
        <template #header>
          <div class="card-header">
            <span>
              样本不足（{{ singles.length }} 位）
              <span class="card-tip inline">只有 1 部有评分，不排名次</span>
            </span>
            <el-button v-if="singles.length" link size="small" @click="showSingles = !showSingles">
              {{ showSingles ? '收起' : '展开' }}
            </el-button>
          </div>
        </template>

        <el-table v-if="showSingles && singles.length" :data="singles" row-key="name">
          <el-table-column prop="name" label="主创" min-width="150" show-overflow-tooltip />
          <el-table-column label="片名" min-width="220" show-overflow-tooltip>
            <template #default="{ row }">{{ row.items[0]?.title || '—' }}</template>
          </el-table-column>
          <el-table-column label="评分" width="90">
            <template #default="{ row }">
              <span :class="{ 'is-empty': row.items[0]?.rating === null }">
                {{ row.items[0]?.rating === null ? '未评' : `${row.items[0]?.rating} 星` }}
              </span>
            </template>
          </el-table-column>
          <el-table-column label="状态" width="88">
            <template #default="{ row }">
              <el-tag size="small" effect="plain" :type="statusTag(row.items[0]?.status)">
                {{ statusLabel(row.items[0]?.status) }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="结束日" width="116">
            <template #default="{ row }">{{ row.items[0]?.closed_on || '—' }}</template>
          </el-table-column>
        </el-table>

        <div v-else-if="!singles.length" class="empty-line">没有样本不足的主创</div>
        <div v-else class="empty-line">已收起 {{ singles.length }} 位</div>
      </el-card>

      <div class="footnote">
        这个榜能回答「这位主创我看过的几部平均几分」，<b>不能</b>回答「他还有哪些片我没看」——
        那需要外部片单，本系统里没有。所以「找他其它片」这一步仍在系统外完成，
        系统只负责告诉你值不值得找。
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { ArrowLeft, Refresh } from '@element-plus/icons-vue'
import * as mediaApi from '../api/mediaApi'
import {
  FORM_LABELS, STATUS_LABELS, STATUS_TAG_TYPE,
} from '../types/mediaTypes'
import type {
  MediaCreatorRow, MediaCreatorsPayload, MediaForm, MediaStatus,
} from '../types/mediaTypes'

const router = useRouter()

const loading = ref(false)
const showSingles = ref(false)
const minRated = ref(2)
const creators = ref<MediaCreatorRow[]>([])
const summary = ref<MediaCreatorsPayload['summary']>({
  creator_count: 0,
  qualified_count: 0,
  single_count: 0,
  unattributed_read_count: 0,
})

/** 进榜 / 样本不足按后端给的 `qualified_count` 切 —— 前端不重算门槛 */
const qualified = computed(() => creators.value.slice(0, summary.value.qualified_count))
const singles = computed(() => creators.value.slice(summary.value.qualified_count))

/** 最近看：`items` 已按结束日降序下发，取第一条有日期的 */
function lastWatched(row: MediaCreatorRow): string {
  const hit = row.items.find(i => !!i.closed_on)
  return hit?.closed_on || '—'
}

function statusTag(status: string | undefined): 'info' | 'primary' | 'success' | 'danger' {
  if (!status) return 'info'
  return STATUS_TAG_TYPE[status as MediaStatus] ?? 'info'
}

/** 表格插槽里的 `row` 是 `any`，直接 `FORM_LABELS[row.form]` 过不了类型检查 ——
 *  这两层薄封装就是唯一的取词入口（不在模板里各写一个三元）。 */
function formLabel(form: string | undefined): string {
  return form ? (FORM_LABELS[form as MediaForm] ?? '—') : '—'
}

function statusLabel(status: string | undefined): string {
  return status ? (STATUS_LABELS[status as MediaStatus] ?? '—') : '—'
}

async function fetchData() {
  loading.value = true
  try {
    const resp = await mediaApi.getMediaCreators()
    creators.value = resp.data.creators || []
    summary.value = resp.data.summary
    minRated.value = resp.data.min_rated
  } catch {
    ElMessage.error('获取主创榜失败')
  } finally {
    loading.value = false
  }
}

function goBack() {
  router.push('/watch')
}

onMounted(fetchData)
</script>

<style scoped lang="scss">
.media-creators-view {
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

.scope-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  padding: 10px 14px;
  margin-bottom: 16px;
  border-radius: 8px;
  background: var(--el-fill-color-light);
  font-size: 13px;
  color: var(--el-text-color-regular);
  b { color: var(--el-text-color-primary); font-weight: 600; }
  .scope-sep { color: var(--el-text-color-placeholder); }
  .is-warn { color: var(--el-color-warning-dark-2); b { color: inherit; } }
}

.rank-card, .single-card {
  margin-bottom: 16px;
  :deep(.el-card__header) { padding: 14px 18px; }
  .card-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
    span { font-size: 15px; font-weight: 500; }
    .card-tip { font-size: 12px; font-weight: 400; color: var(--el-text-color-secondary); }
    .card-tip.inline { margin-left: 8px; }
  }
}

.rank-table {
  .rank-no {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 24px;
    height: 24px;
    border-radius: 50%;
    font-size: 12px;
    font-weight: 600;
    color: var(--el-text-color-regular);
    background: var(--el-fill-color);
  }
  .rank-no.no-1 { color: #fff; background: #F5A623; }
  .rank-no.no-2 { color: #fff; background: #A8B0BA; }
  .rank-no.no-3 { color: #fff; background: #C89B7B; }
}

.count-main { color: var(--el-text-color-primary); font-weight: 500; }
.count-sub { margin-left: 6px; font-size: 12px; color: var(--el-text-color-secondary); }
.avg-score { font-weight: 600; color: var(--el-color-primary); }
.is-empty { color: var(--el-text-color-placeholder); }

.expand-items {
  padding: 6px 16px 6px 48px;
  background: var(--el-fill-color-lighter);
  .expand-item {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 5px 0;
    font-size: 13px;
    color: var(--el-text-color-regular);
    .ei-title { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .ei-score { width: 64px; color: var(--el-text-color-secondary); }
    .ei-date { width: 96px; color: var(--el-text-color-placeholder); }
  }
}

.empty-line {
  padding: 10px 2px;
  font-size: 13px;
  color: var(--el-text-color-secondary);
}

.footnote {
  margin-top: 4px;
  padding: 10px 14px;
  border-radius: 8px;
  background: var(--el-fill-color-lighter);
  font-size: 12px;
  line-height: 1.7;
  color: var(--el-text-color-secondary);
  b { color: var(--el-text-color-regular); }
}

@media (max-width: 768px) {
  .page-header { flex-direction: column; align-items: stretch; gap: 16px; }
}
</style>
