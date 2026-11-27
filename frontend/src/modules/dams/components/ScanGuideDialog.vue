<template>
  <el-dialog
    :model-value="visible"
    :title="guide ? guide.title : '怎么扫'"
    width="640px"
    :close-on-click-modal="false"
    @update:model-value="(v: boolean) => emit('update:visible', v)"
  >
    <div v-if="loading" class="loading-block">读取中…</div>
    <div v-else-if="error" class="error-block">{{ error }}</div>

    <template v-else-if="guide">
      <div class="hint">{{ guide.hint }}</div>

      <ol class="steps">
        <li v-for="(step, index) in guide.steps" :key="index">{{ step }}</li>
      </ol>

      <template v-if="guide.supported && guide.variants.length">
        <div class="download-row">
          <el-button
            type="primary"
            plain
            size="small"
            :icon="Download"
            :loading="downloading"
            @click="downloadScript"
          >
            下载扫描脚本 dams_scan.py
          </el-button>
          <span class="download-note">单文件 8 KB，不依赖本仓库，拷到哪台机器都能跑</span>
        </div>

        <div class="block-title">命令</div>

        <el-radio-group v-model="platform" size="small" class="platform-switch">
          <el-radio-button
            v-for="variant in guide.variants"
            :key="variant.platform"
            :value="variant.platform"
          >
            {{ variant.label }}
          </el-radio-button>
        </el-radio-group>

        <el-input
          v-model="root"
          class="root-input"
          :placeholder="`根目录，如 ${currentVariant?.placeholder ?? ''}`"
          clearable
        >
          <template #prepend>盘根</template>
        </el-input>

        <div class="command-row">
          <code class="command">{{ command }}</code>
          <el-button size="small" :icon="CopyDocument" @click="copy">复制</el-button>
        </div>

        <div class="field-note">
          只读：只数目录和大小，不动任何文件。<code>--max-depth</code> 默认 3 层，太浅就调大再跑一次。<br>
          输出自动按盘命名（<code>manifest-E.json</code>）—— 三个盘各扫一次不会互相覆盖。<br>
          脚本没下到「下载」文件夹的话，把第一行 <code>cd</code> 换成实际那个目录。
        </div>
      </template>

      <el-alert
        v-else
        type="info"
        :closable="false"
        show-icon
        title="这块介质没有清单可取"
        description="云盘 / 手机 / 别人递来的盘拿不到目录结构，直接在「浏览」页手工新增。"
      />
    </template>

    <template #footer>
      <el-button @click="emit('update:visible', false)">关闭</el-button>
    </template>
  </el-dialog>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { CopyDocument, Download } from '@element-plus/icons-vue'

import * as api from '../api/damsApi'
import { copyText } from '../composables/useDams'
import type { ScanGuide, ScanMode } from '../types/damsTypes'

const props = defineProps<{
  visible: boolean
  mode: ScanMode
  mediaName?: string
}>()

const emit = defineEmits<{ 'update:visible': [boolean] }>()

const guide = ref<ScanGuide | null>(null)
const loading = ref(false)
const error = ref('')
const platform = ref<'posix' | 'windows'>('posix')
const root = ref('')

const currentVariant = computed(() => (
  guide.value?.variants.find(v => v.platform === platform.value) ?? guide.value?.variants[0]
))

/** 只做占位替换，不拼参数 —— 参数（`--out` / 路径）的真源在后端 constants */
const command = computed(() => {
  const variant = currentVariant.value
  if (!variant) return ''
  return variant.template.replace(/\{root\}/g, root.value.trim() || variant.placeholder)
})

async function load() {
  loading.value = true
  error.value = ''
  try {
    const resp = await api.getScanGuide(props.mode)
    guide.value = resp.data
    // 默认选中当前系统那一栏：Mac 上打开就显示 Windows 命令，等于让人复制错。
    // 只是「默认选中」，另一栏一直在，随时可切（不是口径，不违反后端唯一下发）。
    const preferred = /windows/i.test(navigator.userAgent) ? 'windows' : 'posix'
    const hasPreferred = resp.data.variants.some(v => v.platform === preferred)
    platform.value = hasPreferred
      ? preferred as 'windows' | 'posix'
      : (resp.data.variants[0]?.platform ?? 'posix')
    root.value = ''
  } catch (err: unknown) {
    const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
    error.value = detail || '取不到说明'
    guide.value = null
  } finally {
    loading.value = false
  }
}

async function copy() {
  const ok = await copyText(command.value)
  if (ok) ElMessage.success('已复制')
  else ElMessage.warning('复制不了，请手动选中命令')
}

const downloading = ref(false)

/** 下载脚本本体 —— 文件名与后端 `Content-Disposition` 保持一致 */
async function downloadScript() {
  downloading.value = true
  let objectUrl = ''
  try {
    const resp = await api.downloadScanScript()
    objectUrl = URL.createObjectURL(resp.data)
    const link = document.createElement('a')
    link.href = objectUrl
    link.download = 'dams_scan.py'
    document.body.appendChild(link)
    link.click()
    link.remove()
    ElMessage.success('已下载 dams_scan.py')
  } catch {
    ElMessage.error('下载失败：确认后端在跑，且仓库里有 scripts/dams_scan.py')
  } finally {
    // 立刻 revoke 在部分浏览器会打断下载，留一秒
    if (objectUrl) setTimeout(() => URL.revokeObjectURL(objectUrl), 1000)
    downloading.value = false
  }
}

watch(() => props.visible, (open) => {
  if (open) load()
})
</script>

<style scoped lang="scss">
.hint {
  font-size: 13px;
  color: var(--el-text-color-regular);
  margin-bottom: 10px;
}

.steps {
  margin: 0 0 16px;
  padding-left: 20px;
  font-size: 13px;
  line-height: 1.9;
  color: var(--el-text-color-regular);
}

.download-row {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  margin-bottom: 16px;
  padding: 10px 12px;
  border-radius: 6px;
  background: var(--el-fill-color-lighter);
}

.download-note {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.block-title {
  font-weight: 600;
  font-size: 13px;
  margin-bottom: 8px;
}

.platform-switch {
  margin-bottom: 10px;
}

.root-input {
  margin-bottom: 10px;
}

.command-row {
  display: flex;
  gap: 8px;
  align-items: center;
}

.command {
  flex: 1;
  min-width: 0;
  padding: 8px 10px;
  border-radius: 6px;
  background: var(--el-fill-color-light);
  font-family: var(--el-font-family-mono, monospace);
  font-size: 12px;
  line-height: 1.6;
  word-break: break-all;
  white-space: pre-wrap;
}

.field-note {
  margin-top: 8px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.loading-block,
.error-block {
  padding: 24px 0;
  text-align: center;
  font-size: 13px;
  color: var(--el-text-color-secondary);
}

.error-block {
  color: var(--el-color-danger);
}
</style>
