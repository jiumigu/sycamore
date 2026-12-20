<!-- 收录的词：gap=null 的词（没挂糙话的替换词 + 只想收着的事物 / 名字；不催挂、不休眠）。
  动作：挂个糙话 / 用过了（不要求先有糙话）/ 放回收藏（仅已用）/ 删除。 -->
<template>
  <div class="unhooked-list">
    <div v-if="!entries.length" class="unhooked-empty">
      没有收录的词。记一个词时糙话可以留空，它会先落在这里——不知道读音、只想收着的事物名字也可以。
    </div>
    <div v-for="entry in entries" :key="entry.entry_id" class="unhooked-row">
      <div class="unhooked-main">
        <span class="unhooked-term">{{ entry.term }}</span>
        <span v-if="entry.reading" class="unhooked-reading">{{ entry.reading }}</span>
        <el-tag v-if="entry.status === 'active'" size="small" effect="plain" type="success">已用</el-tag>
        <span class="unhooked-source">
          出处：{{ entry.source || (entry.quote ? `摘录馆 #${entry.quote}` : '—') }}
        </span>
        <div class="unhooked-actions">
          <el-button size="small" link type="primary" @click="emit('hook', entry)">挂个糙话</el-button>
          <el-button
            v-if="entry.status !== 'active'"
            size="small"
            link
            type="success"
            @click="emit('use', entry)"
          >
            用过了
          </el-button>
          <el-button v-else size="small" link @click="emit('unuse', entry)">放回收藏</el-button>
          <el-button size="small" link type="danger" @click="emit('remove', entry)">删除</el-button>
        </div>
      </div>
      <div v-if="entry.example" class="unhooked-example">{{ entry.example }}</div>
      <div v-if="entry.status === 'active' && entry.used_at" class="unhooked-used">
        用过：{{ entry.used_at.slice(0, 10) }}
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import type { VocabEntry } from '../types/vocabTypes'

defineProps<{ entries: VocabEntry[] }>()
const emit = defineEmits<{
  (e: 'hook', entry: VocabEntry): void
  (e: 'use', entry: VocabEntry): void
  (e: 'unuse', entry: VocabEntry): void
  (e: 'remove', entry: VocabEntry): void
}>()
</script>

<style scoped lang="scss">
.unhooked-empty {
  padding: 8px 0;
  font-size: 13px;
  color: var(--el-text-color-secondary);
}

.unhooked-row {
  padding: 10px 0;
  border-bottom: 1px solid var(--el-border-color-extra-light);

  &:last-child {
    border-bottom: none;
  }
}

.unhooked-main {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}

.unhooked-term {
  font-size: 14px;
  font-weight: 500;
  color: var(--el-text-color-primary);
}

.unhooked-reading {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.unhooked-source {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.unhooked-actions {
  margin-left: auto;
  display: flex;
  align-items: center;
  gap: 4px;
}

.unhooked-example {
  margin-top: 4px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.unhooked-used {
  margin-top: 4px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}
</style>
