<template>
  <el-dialog
    :model-value="visible"
    :title="`手工新增${mediaName ? ` · ${mediaName}` : ''}`"
    width="560px"
    :close-on-click-modal="false"
    @update:model-value="(v: boolean) => emit('update:visible', v)"
  >
    <div class="field-note">
      给导不出清单的介质用（云盘、手机、别人递来的盘）。加进来就是「未判」，照样进待判决队列。
    </div>

    <el-form label-width="92px" :validate-on-rule-change="false">
      <el-form-item label="路径" required>
        <el-input v-model="form.rel_path" maxlength="512" placeholder="E:/003-成果库/影视" />
        <div class="field-note">
          一块介质上有多块盘时，<b>开头写盘符</b>（<code>E:/</code>）——
          不然两块盘上的同名目录会撞成同一条。不填盘符也可以（按介质根算）。
          反斜杠会自动转成正斜杠；「.」留给本层散文件。
        </div>
      </el-form-item>
      <el-form-item label="形态">
        <el-radio-group v-model="form.kind">
          <el-radio value="dir">目录</el-radio>
          <el-radio value="file">单个文件</el-radio>
        </el-radio-group>
      </el-form-item>
      <el-form-item label="递归大小">
        <el-input-number
          v-model="form.size_mb"
          :min="0"
          :step="100"
          controls-position="right"
          placeholder="不知道就留空"
          style="width: 100%"
        />
        <div class="field-note">MB。留空 = 不知道（显示 `—`），不要填 0 表示不知道。</div>
      </el-form-item>
      <el-form-item label="直接大小">
        <el-input-number
          v-model="form.own_size_mb"
          :min="0"
          :step="100"
          controls-position="right"
          placeholder="不知道就留空"
          style="width: 100%"
        />
        <div class="field-note">这一层自己的文件多大，不含子目录。不知道就留空。</div>
      </el-form-item>
      <el-form-item label="文件数">
        <el-input-number
          v-model="form.file_count"
          :min="0"
          :step="1"
          controls-position="right"
          placeholder="不知道就留空"
          style="width: 100%"
        />
      </el-form-item>
      <el-form-item label="归一化名">
        <el-input v-model="form.title_key" maxlength="255" placeholder="留空也行，判决时再填" />
      </el-form-item>
    </el-form>

    <template #footer>
      <el-button @click="emit('update:visible', false)">取消</el-button>
      <el-button type="primary" :loading="saving" @click="save">保存</el-button>
    </template>
  </el-dialog>
</template>

<script setup lang="ts">
import { reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'

import * as api from '../api/damsApi'
import { apiErrorText } from '@/shared/utils/apiError'

const props = defineProps<{
  visible: boolean
  mediaId: number | null
  mediaName?: string
  /** 当前浏览到的那一层，作为默认前缀，省得手打 */
  prefix?: string
}>()

const emit = defineEmits<{ 'update:visible': [boolean]; created: [] }>()

const saving = ref(false)

const form = reactive({
  rel_path: '',
  kind: 'dir' as 'dir' | 'file',
  size_mb: null as number | null,
  own_size_mb: null as number | null,
  file_count: null as number | null,
  title_key: '',
})

function reset() {
  form.rel_path = props.prefix ? `${props.prefix}/` : ''
  form.kind = 'dir'
  form.size_mb = null
  form.own_size_mb = null
  form.file_count = null
  form.title_key = ''
  saving.value = false
}

async function save() {
  if (!props.mediaId) {
    ElMessage.warning('先选一块介质')
    return
  }
  if (!form.rel_path.trim()) {
    ElMessage.warning('填一个相对路径')
    return
  }
  saving.value = true
  try {
    await api.createManualResource({
      media: props.mediaId,
      rel_path: form.rel_path.trim(),
      kind: form.kind,
      size_mb: form.size_mb,
      own_size_mb: form.own_size_mb,
      file_count: form.file_count,
      title_key: form.title_key.trim(),
    })
    ElMessage.success('已登记，进待判决队列')
    emit('update:visible', false)
    emit('created')
  } catch (err) {
    // 409 = 这块介质上已经有同一个路径；apiErrorText 会把后端的原话带出来
    ElMessage.error(apiErrorText(err, '登记失败'))
  } finally {
    saving.value = false
  }
}

watch(() => props.visible, (open) => {
  if (open) reset()
})
</script>

<style scoped lang="scss">
.field-note {
  margin-top: 4px;
  font-size: 12px;
  line-height: 1.6;
  color: var(--el-text-color-secondary);
}
</style>
