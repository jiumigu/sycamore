<template>
  <el-dialog
    :model-value="visible"
    title="判决"
    width="580px"
    @update:model-value="(v: boolean) => emit('update:visible', v)"
  >
    <template v-if="target">
      <div class="target">
        <div class="target-path">{{ target.rel_path }}</div>
        <div class="target-meta">
          <span v-if="target.media_name">{{ target.media_name }}</span>
          <span>{{ sizeText }}</span>
          <el-tag size="small" effect="plain" :type="VERDICT_TAG_TYPE[target.verdict]">
            {{ VERDICT_LABELS[target.verdict] }}
          </el-tag>
        </div>
      </div>

      <el-form label-width="86px" class="decide-form">
        <el-form-item label="归一化名">
          <el-input
            v-model="titleKey"
            maxlength="255"
            placeholder="查重只靠它，如「漫长的季节 1080p」"
          />
        </el-form-item>
        <el-form-item label="判决">
          <div class="verdict-picker">
            <el-button
              v-for="option in VERDICT_OPTIONS"
              :key="option.value"
              :type="verdict === option.value ? option.type : 'default'"
              @click="verdict = option.value"
            >
              {{ option.label }}
            </el-button>
          </div>
        </el-form-item>
        <el-form-item v-if="verdict === 'defer'" label="复查日">
          <el-date-picker
            v-model="reviewOn"
            type="date"
            value-format="YYYY-MM-DD"
            placeholder="到这天才浮出来"
          />
        </el-form-item>
        <el-form-item label="理由">
          <el-input v-model="reason" maxlength="300" placeholder="一句话，可空" />
        </el-form-item>
      </el-form>

      <div class="hints">
        <div class="hints-title">判据：如果它没了，我会做什么？</div>
        <div
          v-for="q in questions"
          :key="q.answer"
          class="hint-row"
          @click="verdict = q.verdict as 'keep' | 'purge' | 'defer'"
        >
          <span class="hint-answer">{{ q.answer }}</span>
          <span class="hint-verdict">{{ VERDICT_LABELS[q.verdict] }}</span>
          <span v-if="q.hint" class="hint-note">{{ q.hint }}</span>
        </div>
      </div>

      <div v-if="blocked.length" class="blocked">
        <div class="blocked-title">
          这 {{ blocked.length }} 项你判过要留，整块清会连它们一起删
        </div>
        <div v-for="item in blocked" :key="item.id" class="blocked-row">
          <span class="blocked-path">{{ item.rel_path }}</span>
          <span class="blocked-key">{{ item.title_key }}</span>
          <span class="blocked-size">{{ formatMb(item.size_mb) }}</span>
        </div>
        <div class="blocked-actions">
          <el-button size="small" type="success" @click="submitAs('keep')">这块整块留</el-button>
          <el-button size="small" type="danger" plain @click="forcePurge">连它一起清</el-button>
          <span class="blocked-note">或先把要留的挪走，再回来清</span>
        </div>
      </div>
    </template>

    <template #footer>
      <el-button @click="emit('update:visible', false)">取消</el-button>
      <el-button type="primary" :loading="saving" @click="submit">保存</el-button>
    </template>
  </el-dialog>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'

import * as api from '../api/damsApi'
import { formatMb, type DecideTarget } from '../composables/useDams'
import {
  VERDICT_LABELS, VERDICT_TAG_TYPE,
} from '../types/damsTypes'
import type { KeptDescendant, VerdictQuestion } from '../types/damsTypes'

const props = defineProps<{
  visible: boolean
  target: DecideTarget | null
  questions: VerdictQuestion[]
}>()

const emit = defineEmits<{
  'update:visible': [boolean]
  done: []
}>()

const VERDICT_OPTIONS: Array<{ value: 'keep' | 'purge' | 'defer'; label: string; type: 'success' | 'danger' | 'warning' }> = [
  { value: 'keep', label: '留', type: 'success' },
  { value: 'purge', label: '清', type: 'danger' },
  { value: 'defer', label: '待定', type: 'warning' },
]

const titleKey = ref('')
const verdict = ref<'keep' | 'purge' | 'defer'>('keep')
const reason = ref('')
const reviewOn = ref<string | null>(null)
const saving = ref(false)
const blocked = ref<KeptDescendant[]>([])

const sizeText = computed(() => formatMb(props.target?.size_mb ?? null))

watch(
  () => [props.visible, props.target] as const,
  ([visible]) => {
    if (!visible || !props.target) return
    blocked.value = []
    reason.value = props.target.verdict_reason ?? ''
    // 归一化名预填「路径最后一段」：一个可改的起点，比空框好填
    titleKey.value = props.target.title_key || props.target.rel_path.split('/').pop() || ''
    verdict.value = props.target.verdict === 'unjudged' ? 'keep' : props.target.verdict
    reviewOn.value = props.target.review_on ?? null
  },
)

async function submitAs(next: 'keep' | 'purge' | 'defer', force = false) {
  if (!props.target) return
  if (!titleKey.value.trim()) {
    ElMessage.warning('归一化名必填 —— 查重只靠它')
    return
  }
  if (next === 'defer' && !reviewOn.value) {
    ElMessage.warning('「待定」必须给复查日，否则等于永远留着')
    return
  }

  saving.value = true
  try {
    await api.decideResource(props.target.id, {
      verdict: next,
      title_key: titleKey.value.trim(),
      reason: reason.value.trim(),
      review_on: next === 'defer' ? reviewOn.value : null,
      force,
    })
    ElMessage.success(next === 'keep' ? '记为留' : next === 'purge' ? '记为清' : '记为待定')
    blocked.value = []
    emit('done')
    emit('update:visible', false)
  } catch (error: unknown) {
    const data = (error as { response?: { data?: unknown } })?.response?.data
    const payload = data as { code?: string; detail?: string; blocked?: KeptDescendant[] } | undefined
    if (payload?.code === 'kept_descendants' && payload.blocked) {
      blocked.value = payload.blocked
    } else {
      ElMessage.error(payload?.detail || '保存失败')
    }
  } finally {
    saving.value = false
  }
}

function submit() {
  submitAs(verdict.value)
}

async function forcePurge() {
  try {
    await ElMessageBox.confirm(
      `会连下面 ${blocked.value.length} 项你判过要留的东西一起删。确定？`,
      '二次确认',
      { type: 'warning', confirmButtonText: '连它一起清', cancelButtonText: '先不动' },
    )
  } catch {
    return
  }
  reason.value = reason.value || '整块清理（连已判留的子项一起）'
  await submitAs('purge', true)
}
</script>

<style scoped lang="scss">
.target {
  margin-bottom: 14px;
  padding: 10px 12px;
  border-radius: 6px;
  background: var(--el-fill-color-lighter);
}

.target-path {
  font-weight: 600;
  word-break: break-all;
}

.target-meta {
  display: flex;
  gap: 12px;
  align-items: center;
  margin-top: 4px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.decide-form {
  margin-top: 4px;
}

.verdict-picker {
  display: flex;
  gap: 8px;
}

.hints {
  margin: 4px 0 0 86px;
  padding: 10px 12px;
  border-radius: 6px;
  border: 1px dashed var(--el-border-color);
}

.hints-title {
  font-size: 12px;
  color: var(--el-text-color-secondary);
  margin-bottom: 6px;
}

.hint-row {
  display: flex;
  gap: 8px;
  align-items: baseline;
  padding: 3px 0;
  font-size: 13px;
  cursor: pointer;
}

.hint-row:hover .hint-answer {
  color: var(--el-color-primary);
}

.hint-answer {
  flex: 1;
}

.hint-verdict {
  font-size: 12px;
  padding: 1px 6px;
  border-radius: 4px;
  background: var(--el-fill-color);
  color: var(--el-text-color-regular);
}

.hint-note {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.blocked {
  margin-top: 14px;
  padding: 10px 12px;
  border-radius: 6px;
  border: 1px solid var(--el-color-danger-light-5);
  background: var(--el-color-danger-light-9);
}

.blocked-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--el-color-danger);
  margin-bottom: 8px;
}

.blocked-row {
  display: flex;
  gap: 10px;
  font-size: 12px;
  padding: 2px 0;
}

.blocked-path {
  flex: 1;
  word-break: break-all;
}

.blocked-key {
  color: var(--el-text-color-secondary);
}

.blocked-size {
  width: 72px;
  text-align: right;
  color: var(--el-text-color-secondary);
}

.blocked-actions {
  display: flex;
  gap: 8px;
  align-items: center;
  margin-top: 10px;
}

.blocked-note {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}
</style>
