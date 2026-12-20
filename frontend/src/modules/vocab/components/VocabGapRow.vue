<!-- 糙话行：rough 标题 + 名下全部词 chip + 行右侧动作。 -->
<template>
  <div class="gap-row">
    <div class="gap-head">
      <div class="gap-title">
        <span class="gap-rough">{{ gap.rough }}</span>
        <el-tag v-if="gap.is_complete" size="small" type="success" effect="plain">已全部用过</el-tag>
      </div>
      <div class="gap-actions">
        <el-button size="small" text type="primary" @click="emit('add-entry')">＋ 加一个词</el-button>
        <el-button size="small" text @click="emit('edit-rough')">改糙话</el-button>
        <el-button size="small" text type="danger" @click="emit('delete-gap')">删糙话</el-button>
      </div>
    </div>

    <div v-if="gap.entries.length" class="gap-entries">
      <VocabEntryChip
        v-for="entry in gap.entries"
        :key="entry.entry_id"
        :entry="entry"
        @action="(action) => emit('entry-action', entry, action)"
      />
    </div>
    <div v-else class="gap-empty">
      还没有词 ·
      <el-button size="small" link type="primary" @click="emit('add-entry')">记一个词</el-button>
    </div>
  </div>
</template>

<script setup lang="ts">
import VocabEntryChip from './VocabEntryChip.vue'
import type { EntryAction, VocabEntry, VocabGap } from '../types/vocabTypes'

defineProps<{ gap: VocabGap }>()
const emit = defineEmits<{
  (e: 'entry-action', entry: VocabEntry, action: EntryAction): void
  (e: 'add-entry'): void
  (e: 'edit-rough'): void
  (e: 'delete-gap'): void
}>()
</script>

<style scoped lang="scss">
.gap-row {
  padding: 12px 0;
  border-bottom: 1px solid var(--el-border-color-extra-light);

  &:last-child {
    border-bottom: none;
  }
}

.gap-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 8px;
}

.gap-title {
  display: flex;
  align-items: center;
  gap: 8px;
}

.gap-rough {
  font-size: 15px;
  font-weight: 500;
  color: var(--el-text-color-primary);
}

.gap-entries {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  padding-left: 12px;
}

.gap-empty {
  padding-left: 12px;
  font-size: 13px;
  color: var(--el-text-color-secondary);
}
</style>
