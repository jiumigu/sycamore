<template>
  <div class="risk-grid">
    <div class="risk-card">
      <div class="risk-label">极重要但没备份 / 备份过期</div>
      <div class="risk-value">{{ data.cards.backup_at_risk.count }}</div>
      <div class="risk-sub">合计 {{ formatMb(data.cards.backup_at_risk.size_mb) }}</div>
      <div class="risk-hint">只在主介质上盯；一般的去「备份」页看，无所谓的不跟踪</div>
    </div>

    <div class="risk-card is-warn">
      <div class="risk-label">在单点介质上的高价值资源</div>
      <div class="risk-value">{{ data.cards.on_single_point.count }}</div>
      <div class="risk-sub">合计 {{ formatMb(data.cards.on_single_point.size_mb) }}</div>
      <div class="risk-hint">介质一坏、一卖、一重装，这部分就没了</div>
    </div>

    <div class="risk-card">
      <div class="risk-label">待定已过期</div>
      <div class="risk-value">{{ data.cards.defer_overdue.count }}</div>
      <div v-if="data.cards.defer_overdue.items.length" class="risk-list">
        <div v-for="item in data.cards.defer_overdue.items.slice(0, 3)" :key="item.id" class="risk-item">
          <span class="risk-item-name">{{ item.rel_path }}</span>
          <span class="risk-item-meta">过期 {{ item.days_over }} 天</span>
        </div>
      </div>
      <div v-else class="risk-hint">没有过期的待定</div>
    </div>

    <div class="risk-card">
      <div class="risk-label">盲区（容量 − 已登记）</div>
      <div class="risk-value">
        {{ data.cards.blind_spot.mb === null ? '—' : formatMb(data.cards.blind_spot.mb) }}
      </div>
      <div class="risk-hint">
        {{ data.cards.blind_spot.complete
          ? '扫描之前不可能知道「总共有多少东西」，这是唯一诚实的概览'
          : '有介质没填容量，算不出盲区（不是 0）' }}
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { formatMb } from '../composables/useDams'
import type { OverviewPayload } from '../types/damsTypes'

defineProps<{ data: OverviewPayload }>()
</script>

<style scoped lang="scss">
.risk-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
}

@media (max-width: 1200px) {
  .risk-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

.risk-card {
  padding: 14px 16px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 8px;
  background: var(--el-bg-color);
}

.risk-card.is-warn {
  border-color: var(--el-color-warning-light-5);
  background: var(--el-color-warning-light-9);
}

.risk-label {
  font-size: 13px;
  color: var(--el-text-color-secondary);
}

.risk-value {
  margin: 6px 0 2px;
  font-size: 26px;
  font-weight: 600;
  line-height: 1.1;
  color: var(--el-text-color-primary);
}

.risk-sub {
  font-size: 12px;
  color: var(--el-text-color-regular);
}

.risk-hint {
  margin-top: 8px;
  font-size: 12px;
  line-height: 1.5;
  color: var(--el-text-color-secondary);
}

.risk-list {
  margin-top: 6px;
}

.risk-item {
  display: flex;
  gap: 8px;
  justify-content: space-between;
  font-size: 12px;
  padding: 2px 0;
}

.risk-item-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.risk-item-meta {
  flex: none;
  color: var(--el-color-warning);
}
</style>
