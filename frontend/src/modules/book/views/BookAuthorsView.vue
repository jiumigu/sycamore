<template>
  <div class="book-authors-view">
    <div class="page-header">
      <div class="header-left">
        <h2 class="page-title">🏅 作者榜</h2>
        <el-tag type="primary" class="module-tag">书籍阅读 · 按作者聚合</el-tag>
      </div>
      <div class="header-actions">
        <el-button :loading="loading" @click="fetchData">
          <el-icon><Refresh /></el-icon>刷新
        </el-button>
        <el-button type="primary" plain @click="goBack">
          <el-icon><ArrowLeft /></el-icon>返回阅读管理
        </el-button>
      </div>
    </div>

    <div v-loading="loading" class="page-body">
      <!-- 口径条：一句话说清「榜上这些人是怎么算出来的」，免得看榜的人自己猜分母 -->
      <div class="scope-bar">
        <span class="scope-item">已读 <b>{{ summary.read_total }}</b> 本</span>
        <span class="scope-sep">·</span>
        <span class="scope-item"><b>{{ summary.author_count }}</b> 位作者</span>
        <span class="scope-sep">·</span>
        <span class="scope-item is-strong">进榜 <b>{{ summary.qualified_count }}</b> 位（≥ {{ minBooks }} 本）</span>
        <span class="scope-sep">·</span>
        <span class="scope-item" :class="{ 'is-warn': summary.missing_author_count > 0 }">
          <b>{{ summary.missing_author_count }}</b> 本没填作者，不进榜
        </span>
      </div>

      <!-- 一、进榜作者 -->
      <el-card class="rank-card" shadow="never">
        <template #header>
          <div class="card-header">
            <span>进榜作者</span>
            <span class="card-tip">
              按平均推荐降序；平均分只算 1–5 分（未评分显示 —，0 = 禁止阅读不计入）
            </span>
          </div>
        </template>

        <el-table
          v-if="qualified.length"
          :data="qualified"
          row-key="name"
          class="rank-table"
        >
          <el-table-column type="expand">
            <template #default="{ row }">
              <div class="expand-books">
                <div v-for="b in row.books" :key="b.bid" class="expand-book">
                  <span class="eb-title">{{ b.btitle || '（无书名）' }}</span>
                  <el-tag size="small" effect="plain" :type="statusTag(b.status)">
                    {{ statusLabel(b.status) }}
                  </el-tag>
                  <span class="eb-score" :class="{ 'is-banned': b.recommend === 0 }">
                    {{ recommendText(b.recommend) }}
                  </span>
                  <span class="eb-date">{{ b.readDate || '—' }}</span>
                </div>
              </div>
            </template>
          </el-table-column>
          <el-table-column label="名次" width="64" align="center">
            <template #default="{ $index }">
              <span class="rank-no" :class="`no-${$index + 1}`">{{ $index + 1 }}</span>
            </template>
          </el-table-column>
          <el-table-column prop="name" label="作者" min-width="150" show-overflow-tooltip />
          <el-table-column label="已读" width="150">
            <template #default="{ row }">
              <span class="count-main">{{ row.read_count }} 本</span>
              <span class="count-sub">
                读完 {{ row.finished_count }}<template v-if="row.abandoned_count"> · 弃读 {{ row.abandoned_count }}</template>
              </span>
            </template>
          </el-table-column>
          <el-table-column label="平均推荐" width="100" align="center">
            <template #default="{ row }">
              <span v-if="row.avg_recommend === null" class="is-empty">—</span>
              <span v-else class="avg-score">{{ row.avg_recommend.toFixed(1) }}</span>
            </template>
          </el-table-column>
          <el-table-column label="最高" width="110">
            <template #default="{ row }">{{ recommendText(row.best_recommend) }}</template>
          </el-table-column>
          <el-table-column label="最近读" width="118">
            <template #default="{ row }">{{ lastRead(row) }}</template>
          </el-table-column>
        </el-table>

        <el-empty
          v-else
          :description="`还没有作者读过 ${minBooks} 本以上`"
          :image-size="80"
        />
      </el-card>

      <!-- 二、只读过 1 本：不排名次，但值不值得追要看一眼 -->
      <el-card class="single-card" shadow="never">
        <template #header>
          <div class="card-header">
            <span>
              只读过 1 本（{{ singleAwards.length }} 位）
              <span class="card-tip inline">样本不足，不排名次</span>
            </span>
            <el-button v-if="singleAwards.length" link size="small" @click="showSingles = !showSingles">
              {{ showSingles ? '收起' : '展开' }}
            </el-button>
          </div>
        </template>

        <el-table v-if="showSingles && singleAwards.length" :data="singleAwards" row-key="name">
          <el-table-column prop="name" label="作者" min-width="150" show-overflow-tooltip />
          <el-table-column label="书名" min-width="220" show-overflow-tooltip>
            <template #default="{ row }">{{ row.books[0]?.btitle || '—' }}</template>
          </el-table-column>
          <el-table-column label="推荐" width="110">
            <template #default="{ row }">
              <span :class="{ 'is-banned': row.books[0]?.recommend === 0 }">
                {{ recommendText(row.books[0]?.recommend) }}
              </span>
            </template>
          </el-table-column>
          <el-table-column label="状态" width="100">
            <template #default="{ row }">
              <el-tag size="small" effect="plain" :type="statusTag(row.books[0]?.status)">
                {{ statusLabel(row.books[0]?.status) }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="读于" width="118">
            <template #default="{ row }">{{ row.books[0]?.readDate || '—' }}</template>
          </el-table-column>
        </el-table>

        <div v-else-if="!singleAwards.length" class="empty-line">没有只读过 1 本的作者</div>
        <div v-else class="empty-line">已收起 {{ singleAwards.length }} 位，点右上角「展开」</div>
      </el-card>

      <!-- 三、名字待整理：只报不改，改原文由你逐条来 -->
      <el-card v-if="dirty.length" class="dirty-card" shadow="never">
        <template #header>
          <div class="card-header">
            <span>
              名字待整理（{{ dirty.length }} 条）
              <span class="card-tip inline">只影响聚合显示，原文没改</span>
            </span>
            <el-button link size="small" @click="showDirty = !showDirty">
              {{ showDirty ? '收起' : '展开' }}
            </el-button>
          </div>
        </template>

        <el-table v-if="showDirty" :data="dirty" row-key="bid">
          <el-table-column prop="btitle" label="书名" min-width="220" show-overflow-tooltip />
          <el-table-column prop="author" label="原文" min-width="200" show-overflow-tooltip />
          <el-table-column label="榜上按" min-width="180" show-overflow-tooltip>
            <template #default="{ row }">{{ row.normalized }}</template>
          </el-table-column>
        </el-table>
        <div v-else class="empty-line">已收起 {{ dirty.length }} 条</div>
      </el-card>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Refresh, ArrowLeft } from '@element-plus/icons-vue'
import * as bookApi from '../api/bookApi'
import { STATUS_LABELS, STATUS_TAG_TYPE, recommendText } from '../types/bookTypes'
import type { AuthorRankItem, AuthorRanking, BookStatus } from '../types/bookTypes'

const router = useRouter()

const loading = ref(false)
const showSingles = ref(false)
const showDirty = ref(false)

const minBooks = ref(2)
const authors = ref<AuthorRankItem[]>([])
const dirty = ref<AuthorRanking['dirty']>([])
const summary = ref<AuthorRanking['summary']>({
  read_total: 0,
  author_count: 0,
  qualified_count: 0,
  single_count: 0,
  missing_author_count: 0,
  avg_recommend: null,
  rated_total: 0,
})

/** 进榜 / 只读一本 —— 都按后端给的 `qualified_count` 切，
 *  前端**不重算门槛**（重算就是第二份口径，改一处漏一处还不报错）。 */
const qualified = computed(() => authors.value.slice(0, summary.value.qualified_count))
const singleAwards = computed(() => authors.value.slice(summary.value.qualified_count))

/** 最近读：这本书的最后日期。`books` 已按 readDate 降序下发，取第一条有日期的即可。 */
function lastRead(row: AuthorRankItem): string {
  const hit = row.books.find(b => !!b.readDate)
  return hit?.readDate || '—'
}

function statusLabel(status: string | null | undefined): string {
  if (!status) return '—'
  return STATUS_LABELS[status as BookStatus] ?? '—'
}

type TagType = 'info' | 'primary' | 'success' | 'warning' | 'danger'

function statusTag(status: string | null | undefined): TagType {
  if (!status) return 'info'
  return STATUS_TAG_TYPE[status as BookStatus] ?? 'info'
}

async function fetchData() {
  loading.value = true
  try {
    const resp = await bookApi.getAuthorRanking()
    authors.value = resp.data.authors || []
    dirty.value = resp.data.dirty || []
    minBooks.value = resp.data.min_books
    summary.value = resp.data.summary
  } catch {
    ElMessage.error('获取作者榜失败')
  } finally {
    loading.value = false
  }
}

function goBack() {
  router.push('/books')
}

onMounted(fetchData)
</script>

<style scoped lang="scss">
.book-authors-view {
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
  .is-strong b { color: var(--el-color-primary); }
  .is-warn { color: var(--el-color-warning-dark-2); b { color: inherit; } }
}

.rank-card, .single-card, .dirty-card {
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
.is-banned { color: var(--el-color-danger); }

.expand-books {
  padding: 6px 16px 6px 48px;
  background: var(--el-fill-color-lighter);
  .expand-book {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 5px 0;
    font-size: 13px;
    color: var(--el-text-color-regular);
    .eb-title { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .eb-score { width: 88px; color: var(--el-text-color-secondary); }
    .eb-date { width: 96px; color: var(--el-text-color-placeholder); }
  }
}

.empty-line {
  padding: 10px 2px;
  font-size: 13px;
  color: var(--el-text-color-secondary);
}

@media (max-width: 768px) {
  .page-header { flex-direction: column; align-items: stretch; gap: 16px; }
}
</style>
