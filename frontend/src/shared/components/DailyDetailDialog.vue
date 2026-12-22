<template>
  <el-dialog
    :model-value="visible"
    :title="title"
    width="780px"
    append-to-body
    @update:model-value="$emit('update:visible', $event)"
  >
    <div v-if="summary" class="daily-summary">{{ summary }}</div>
    <el-table :data="data" v-loading="loading" stripe size="small" max-height="420">
      <el-table-column
        v-for="col in columns"
        :key="col.prop"
        :label="col.label"
        :prop="col.prop"
        :width="col.width"
        :align="col.align || 'left'"
        :min-width="col.minWidth"
      >
        <template v-if="col.formatter" #default="{ row }">
          {{ col.formatter(row[col.prop], row) }}
        </template>
      </el-table-column>
      <!-- ⚠️ 必须用 el-table 的 #empty 插槽：裸写 <template v-if> 会被当成默认列插槽，
           空态照旧显示 Element Plus 自带的「暂无数据」，自定义文案永远不出现（v3.69.9 实测） -->
      <template #empty>
        <div v-if="!loading" class="empty-tip">{{ emptyText }}</div>
      </template>
    </el-table>
    <!-- 可选扩展区（v3.69.11）：日记流的「单日明细 / 去年今日」在表格下方展示当天全文；
         其它模块（健康 / 财富等）不传这个插槽就与原来一模一样 -->
    <slot name="extra" />
  </el-dialog>
</template>

<script setup lang="ts">
withDefaults(defineProps<{
  visible: boolean
  title: string
  data: any[]
  columns: Array<{ prop: string; label: string; width?: number; minWidth?: number; align?: 'left' | 'right' | 'center'; formatter?: (v: any, row: any) => string }>
  loading?: boolean
  summary?: string
  /** 空态文案：不同入口说清「哪一天」没记录（如去年今日） */
  emptyText?: string
}>(), {
  emptyText: '该日暂无记录',
})

defineEmits<{
  'update:visible': [boolean]
}>()
</script>

<style scoped>
.daily-summary {
  font-size: 13px;
  color: #4B5563;
  margin-bottom: 10px;
  padding: 6px 10px;
  background: #F3F4F6;
  border-radius: 6px;
}
.empty-tip {
  text-align: center;
  color: #9CA3AF;
  font-size: 13px;
  padding: 30px 0;
}
</style>
