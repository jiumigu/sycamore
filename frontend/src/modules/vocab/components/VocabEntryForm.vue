<!-- 记一个词：唯一新建入口。
  词 + 出处（书名或摘录）必填；读音选填；糙话选填（选已有 / 直接输入新糙话；留空 = 收录词）。
  勾「已经用过了」不要求糙话（收录词用上了也能勾）。 -->
<template>
  <el-dialog
    :model-value="modelValue"
    title="记一个词"
    width="480px"
    destroy-on-close
    @update:model-value="(v: boolean) => emit('update:modelValue', v)"
  >
    <el-form label-position="top" @submit.prevent="submit">
      <el-form-item label="词" required>
        <el-input v-model="term" placeholder="一格只放一个词 / 搭配，如：倦怠 / 鸱鸮" maxlength="100" />
      </el-form-item>

      <el-form-item label="读音（选填）">
        <el-input v-model="reading" placeholder="如：chī xiāo（拼音或同音字，不知道就空着）" maxlength="100" />
      </el-form-item>

      <el-form-item label="出处（哪本书 / 哪篇文章 / 谁说的）" :required="quoteId === null">
        <el-input
          v-model="source"
          :placeholder="quoteId !== null ? '从摘录带入，可不改' : '如：《慢慢来》'"
          maxlength="200"
        />
      </el-form-item>
      <div v-if="quoteId !== null" class="quote-hint">
        已挂到摘录馆 #{{ quoteId }}（原句同时作为例句，不复制原文）
      </div>

      <el-form-item label="例句（选填）">
        <el-input v-model="example" type="textarea" :rows="2" placeholder="原句，或自己造的一句" />
      </el-form-item>

      <el-form-item label="糙话（选填）—— 这词替掉你常说的哪句话；留空 = 只是收着这个事物 / 名字">
        <el-select
          v-model="gapChoice"
          class="gap-select"
          filterable
          allow-create
          clearable
          default-first-option
          placeholder="选一句已有的，或直接输入新的；可以先空着"
        >
          <el-option v-for="g in gapOptions" :key="g.gap_id" :label="g.rough" :value="g.rough" />
        </el-select>
      </el-form-item>

      <el-form-item>
        <el-checkbox v-model="usedNow">已经用过了（写东西时刚用过这个词 / 这个名字）</el-checkbox>
      </el-form-item>
    </el-form>

    <template #footer>
      <el-button @click="emit('update:modelValue', false)">取消</el-button>
      <el-button type="primary" :loading="store.submitting" @click="submit">保存</el-button>
    </template>
  </el-dialog>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { apiErrorText } from '@/shared/utils/apiError'
import { useVocabStore } from '../stores/vocabStore'
import type { EntryPrefill, VocabEntryPayload } from '../types/vocabTypes'

const props = defineProps<{
  modelValue: boolean
  prefill: EntryPrefill | null
  gapOptions: { gap_id: number; rough: string }[]
}>()
const emit = defineEmits<{ (e: 'update:modelValue', v: boolean): void; (e: 'saved'): void }>()

const store = useVocabStore()
const term = ref('')
const reading = ref('')
const source = ref('')
const example = ref('')
const gapChoice = ref('')
const usedNow = ref(false)
const quoteId = ref<number | null>(null)

watch(() => props.modelValue, (open) => {
  if (!open) return
  const p = props.prefill
  term.value = ''
  reading.value = ''
  source.value = p?.source || ''
  example.value = p?.example || ''
  gapChoice.value = p?.gapRough || ''
  usedNow.value = false
  quoteId.value = p?.quote ?? null
})

async function submit() {
  const trimmedTerm = term.value.trim()
  if (!trimmedTerm) {
    ElMessage.warning('词不能为空')
    return
  }
  const trimmedSource = source.value.trim()
  if (!trimmedSource && quoteId.value === null) {
    ElMessage.warning('给这个词留个出处——哪本书，或者摘录馆里的那句原话')
    return
  }
  const choice = gapChoice.value.trim()

  const payload: VocabEntryPayload = {
    term: trimmedTerm,
    reading: reading.value.trim(),
    source: trimmedSource,
    example: example.value.trim(),
    quote: quoteId.value,
  }
  if (choice) {
    const existing = props.gapOptions.find(g => g.rough === choice)
    if (existing) payload.gap = existing.gap_id
    else payload.gap_rough = choice
  }
  if (usedNow.value) payload.used_now = true

  try {
    await store.createEntry(payload)
    ElMessage.success('已记下')
    emit('update:modelValue', false)
    emit('saved')
  } catch (err) {
    ElMessage.error(apiErrorText(err, '保存失败'))
  }
}
</script>

<style scoped lang="scss">
.gap-select {
  width: 100%;
}

.quote-hint {
  margin: -10px 0 12px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}
</style>
