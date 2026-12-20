<!-- 词 chip：一个词 + 状态（四值由后端下发）+ 当状态该有的动作。 -->
<template>
  <div class="entry-chip">
    <div class="chip-main">
      <span class="chip-term">{{ entry.term }}</span>
      <span v-if="entry.reading" class="chip-reading">{{ entry.reading }}</span>
      <el-tag size="small" effect="plain" :type="STATUS_TAG_TYPE[entry.effective_status]">
        {{ STATUS_LABEL[entry.effective_status] }}
      </el-tag>

      <template v-if="entry.effective_status === 'doubtful'">
        <el-button size="small" link type="primary" @click="emit('action', 'activate')">要用</el-button>
        <el-button size="small" link type="success" @click="emit('action', 'use')">用过了</el-button>
      </template>
      <template v-else-if="entry.effective_status === 'ready'">
        <el-button size="small" link type="success" @click="emit('action', 'use')">用过了</el-button>
        <el-button size="small" link @click="emit('action', 'unsure')">放回存疑</el-button>
      </template>
      <template v-else-if="entry.effective_status === 'active'">
        <span v-if="entry.used_at" class="chip-date">{{ entry.used_at.slice(0, 10) }}</span>
        <el-button size="small" link @click="emit('action', 'requeue')">放回待用</el-button>
      </template>
      <template v-else>
        <el-button size="small" link type="primary" @click="emit('action', 'reactivate')">重新放回待用</el-button>
      </template>
    </div>
    <div v-if="entry.example" class="chip-example">{{ entry.example }}</div>
  </div>
</template>

<script setup lang="ts">
import { STATUS_LABEL, STATUS_TAG_TYPE } from '../types/vocabTypes'
import type { EntryAction, VocabEntry } from '../types/vocabTypes'

defineProps<{ entry: VocabEntry }>()
const emit = defineEmits<{ (e: 'action', action: EntryAction): void }>()
</script>

<style scoped lang="scss">
.entry-chip {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 6px 10px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 8px;
  background: var(--el-fill-color-blank);
}

.chip-main {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}

.chip-term {
  font-size: 13px;
  font-weight: 500;
  color: var(--el-text-color-primary);
}

.chip-reading {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.chip-date {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.chip-example {
  font-size: 12px;
  color: var(--el-text-color-secondary);
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
  max-width: 100%;
}
</style>
