<template>
  <div class="borrow-page">
    <!-- 页头 -->
    <div class="page-header">
      <div class="header-left">
        <h2>🧭 人生借鉴</h2>
        <span class="header-subtitle">他面对什么困境 · 我迁移成什么动作</span>
      </div>
      <div class="header-actions">
        <el-button :type="pendingOnly ? 'warning' : 'default'" @click="pendingOnly = !pendingOnly">
          待回看（{{ pendingCount }}）
        </el-button>
        <el-button type="primary" @click="openLessonCreate">
          <el-icon><Plus /></el-icon> 记一条借鉴
        </el-button>
      </div>
    </div>

    <div v-loading="store.loading" class="borrow-body">
      <!-- 左：议题列表 -->
      <aside class="issue-side">
        <div class="issue-side-header">
          <span>我的议题</span>
          <el-button size="small" text type="primary" @click="openIssueCreate">+ 新议题</el-button>
        </div>
        <div class="issue-list">
          <div
            class="issue-item"
            :class="{ active: selectedIssueId === 0 }"
            @click="selectIssue(0)"
          >
            <span class="issue-title">全部</span>
            <span class="issue-count">{{ store.lessons.length }}</span>
          </div>
          <div
            v-for="issue in store.issues"
            :key="issue.id"
            class="issue-item"
            :class="{ active: selectedIssueId === issue.id }"
            @click="selectIssue(issue.id)"
          >
            <span
              class="issue-dot"
              :style="{ background: IssueStatusConfig[issue.status].color }"
            />
            <span class="issue-title">{{ issue.title }}</span>
            <span class="issue-count">{{ issue.lesson_count }}</span>
            <span class="issue-ops" @click.stop>
              <el-button size="small" text @click="openIssueEdit(issue)">编辑</el-button>
              <el-button size="small" text type="danger" @click="handleIssueDelete(issue)">删</el-button>
            </span>
          </div>
          <div v-if="store.issues.length === 0" class="issue-empty">
            还没有议题 —— 点「+ 新议题」建第一个，借鉴卡才有地方挂。
          </div>
        </div>
      </aside>

      <!-- 右：借鉴卡列表 -->
      <section class="lesson-main">
        <div v-if="filteredLessons.length === 0" class="empty-state">
          <p>这里还空着</p>
          <p class="hint">
            看影视 / 读书 / 遇到事时「突然想到值得学的人」，点右上「记一条借鉴」落成一条。
          </p>
        </div>

        <div v-for="lesson in filteredLessons" :key="lesson.id" class="lesson-card">
          <div class="lesson-head">
            <div class="lesson-who">
              <strong>{{ lesson.person_name }}</strong>
              <el-tag size="small" type="info" effect="plain">{{ lesson.source_label }}</el-tag>
              <el-tag v-if="selectedIssueId === 0" size="small" effect="plain">
                {{ lesson.issue_title }}
              </el-tag>
            </div>
            <div class="lesson-actions">
              <el-button
                v-if="lesson.my_move && !lesson.outcome"
                size="small"
                type="warning"
                @click="openReview(lesson)"
              >回看</el-button>
              <el-button size="small" @click="openLessonEdit(lesson)">编辑</el-button>
              <el-button size="small" type="danger" text @click="handleLessonDelete(lesson)">删</el-button>
            </div>
          </div>

          <blockquote v-if="lesson.quote" class="lesson-quote">「{{ lesson.quote }}」</blockquote>

          <div class="lesson-block">
            <div class="block-label">他面对什么困境</div>
            <div class="block-text">{{ lesson.dilemma }}</div>
          </div>

          <div v-if="lesson.response" class="lesson-block">
            <div class="block-label">他怎么应对</div>
            <div class="block-text">{{ lesson.response }}</div>
          </div>

          <div v-if="lesson.my_move" class="lesson-block move">
            <div class="block-label">我迁移成什么动作</div>
            <div class="block-text">{{ lesson.my_move }}</div>
          </div>

          <div v-if="lesson.outcome" class="lesson-block outcome">
            <div class="block-label">
              回看
              <span v-if="lesson.reviewed_at" class="reviewed-at">{{ formatDateTime(lesson.reviewed_at) }}</span>
            </div>
            <div class="block-text">{{ lesson.outcome }}</div>
          </div>
        </div>
      </section>
    </div>

    <!-- 议题表单 -->
    <el-dialog
      v-model="issueDialog"
      :title="editingIssue ? '编辑议题' : '新议题'"
      width="480px"
    >
      <el-form label-width="64px" @submit.prevent>
        <el-form-item label="议题">
          <el-input v-model="issueForm.title" placeholder="我在纠结 / 想不清楚的一句话" maxlength="120" />
        </el-form-item>
        <el-form-item label="分类">
          <el-select v-model="issueForm.category" placeholder="筛选用，可不选" clearable style="width: 100%" :teleported="false">
            <el-option
              v-for="(label, value) in IssueCategoryLabels"
              :key="value"
              :label="label"
              :value="value"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="状态">
          <el-select v-model="issueForm.status" style="width: 100%" :teleported="false">
            <el-option
              v-for="(config, value) in IssueStatusConfig"
              :key="value"
              :label="config.label"
              :value="value"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="背景">
          <el-input v-model="issueForm.note" type="textarea" :rows="2" placeholder="补充背景，可不填" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="issueDialog = false">取消</el-button>
        <el-button type="primary" @click="submitIssue">保存</el-button>
      </template>
    </el-dialog>

    <!-- 借鉴卡表单 -->
    <el-dialog
      v-model="lessonDialog"
      :title="editingLesson ? '编辑借鉴' : '记一条借鉴'"
      width="560px"
    >
      <el-form label-width="96px" @submit.prevent>
        <el-form-item label="挂到议题" required>
          <div class="issue-picker">
            <el-select
              v-model="lessonForm.issue"
              placeholder="这条借鉴回答我哪个问题"
              filterable
              style="flex: 1"
              :teleported="false"
            >
              <el-option
                v-for="issue in store.issues"
                :key="issue.id"
                :label="issue.title"
                :value="issue.id"
              />
            </el-select>
            <el-button text type="primary" @click="quickCreateIssue">新建</el-button>
          </div>
        </el-form-item>
        <el-form-item label="人名" required>
          <el-input v-model="lessonForm.person_name" placeholder="他 / 她是谁" maxlength="80" />
        </el-form-item>
        <el-form-item label="来源">
          <el-select v-model="lessonForm.source" style="width: 100%" :teleported="false">
            <el-option
              v-for="(label, value) in LessonSourceLabels"
              :key="value"
              :label="label"
              :value="value"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="一句话原话">
          <el-input v-model="lessonForm.quote" placeholder="常是某句台词 / 某句话触发你，可不填" maxlength="200" />
        </el-form-item>
        <el-form-item label="他面对什么" required>
          <el-input
            v-model="lessonForm.dilemma"
            type="textarea"
            :rows="2"
            placeholder="他破碎 / 想放弃 / 走投无路的时刻"
          />
        </el-form-item>
        <el-form-item label="他怎么应对">
          <el-input
            v-model="lessonForm.response"
            type="textarea"
            :rows="2"
            placeholder="他怎么没碎掉，可不填"
          />
        </el-form-item>
        <el-form-item label="我的动作">
          <el-input
            v-model="lessonForm.my_move"
            type="textarea"
            :rows="2"
            placeholder="我迁移成什么具体动作，可不填（填了会进「待回看」）"
            maxlength="200"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="lessonDialog = false">取消</el-button>
        <el-button type="primary" @click="submitLesson">保存</el-button>
      </template>
    </el-dialog>

    <!-- 回看 -->
    <el-dialog v-model="reviewDialog" title="回看：帮到我没" width="480px">
      <div class="review-person">
        来自「{{ reviewingLesson?.person_name }}」的借鉴
      </div>
      <el-input
        v-model="reviewForm.outcome"
        type="textarea"
        :rows="4"
        placeholder="隔了一段时间，这条借鉴真的帮到我了吗？"
      />
      <template #footer>
        <el-button @click="reviewDialog = false">取消</el-button>
        <el-button type="primary" @click="submitReview">记下回看</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus } from '@element-plus/icons-vue'
import { useBorrowStore } from '../stores/borrow'
import { IssueCategoryLabels, IssueStatusConfig, LessonSourceLabels } from '../types'
import type { IssueCategory, IssueStatus, LessonSource, LifeIssue, LifeLesson } from '../types'
import { formatDateTime } from '@/shared/utils/datetime'
import { apiErrorText } from '@/shared/utils/apiError'

const store = useBorrowStore()

const selectedIssueId = ref(0) // 0 = 全部
const pendingOnly = ref(false)

// ─── 议题表单 ───
const issueDialog = ref(false)
const editingIssue = ref<LifeIssue | null>(null)
const issueForm = reactive<{ title: string; category: IssueCategory; status: IssueStatus; note: string }>({
  title: '',
  category: '',
  status: 'active',
  note: '',
})

// ─── 借鉴卡表单 ───
const lessonDialog = ref(false)
const editingLesson = ref<LifeLesson | null>(null)
const lessonForm = reactive<{
  issue: number | null
  person_name: string
  source: LessonSource
  quote: string
  dilemma: string
  response: string
  my_move: string
}>({
  issue: null,
  person_name: '',
  source: 'film',
  quote: '',
  dilemma: '',
  response: '',
  my_move: '',
})

// ─── 回看 ───
const reviewDialog = ref(false)
const reviewingLesson = ref<LifeLesson | null>(null)
const reviewForm = reactive<{ outcome: string }>({ outcome: '' })

const pendingCount = computed(() => store.lessons.filter((l) => l.my_move && !l.outcome).length)

const filteredLessons = computed(() => {
  let list = store.lessons
  if (selectedIssueId.value !== 0) {
    list = list.filter((l) => l.issue === selectedIssueId.value)
  }
  if (pendingOnly.value) {
    list = list.filter((l) => l.my_move && !l.outcome)
  }
  return list
})

function selectIssue(id: number) {
  selectedIssueId.value = id
}

// ─── 议题 ───
function openIssueCreate() {
  editingIssue.value = null
  issueForm.title = ''
  issueForm.category = ''
  issueForm.status = 'active'
  issueForm.note = ''
  issueDialog.value = true
}

function openIssueEdit(issue: LifeIssue) {
  editingIssue.value = issue
  issueForm.title = issue.title
  issueForm.category = issue.category
  issueForm.status = issue.status
  issueForm.note = issue.note
  issueDialog.value = true
}

async function submitIssue() {
  if (!issueForm.title.trim()) {
    ElMessage.warning('议题不能为空')
    return
  }
  try {
    if (editingIssue.value) {
      await store.updateIssue(editingIssue.value.id, { ...issueForm })
      ElMessage.success('已更新')
    } else {
      const created = await store.createIssue({ ...issueForm })
      selectedIssueId.value = created.id
      ElMessage.success('已建议题')
    }
    issueDialog.value = false
  } catch (err) {
    ElMessage.error(apiErrorText(err, '保存失败'))
  }
}

async function quickCreateIssue() {
  try {
    const { value } = await ElMessageBox.prompt('输入新议题的一句话（如：自由职业怎么起步）', '新建议题', {
      confirmButtonText: '创建',
      cancelButtonText: '取消',
      inputPattern: /\S+/,
      inputErrorMessage: '议题不能为空',
    })
    const created = await store.createIssue({ title: value.trim(), category: '', status: 'active', note: '' })
    lessonForm.issue = created.id
    ElMessage.success('已建议题并选中')
  } catch {
    // 取消
  }
}

async function handleIssueDelete(issue: LifeIssue) {
  try {
    await ElMessageBox.confirm(
      `删除「${issue.title}」会连它下面的 ${issue.lesson_count} 条借鉴卡一起删，确定吗？`,
      '删除议题',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' },
    )
    await store.deleteIssue(issue.id)
    if (selectedIssueId.value === issue.id) selectedIssueId.value = 0
    ElMessage.success('已删除')
  } catch (err) {
    // 取消或失败；失败单独提示
    if (err !== 'cancel' && err !== 'close') {
      ElMessage.error(apiErrorText(err, '删除失败'))
    }
  }
}

// ─── 借鉴卡 ───
function openLessonCreate() {
  editingLesson.value = null
  lessonForm.issue = selectedIssueId.value !== 0 ? selectedIssueId.value : (store.issues[0]?.id ?? null)
  lessonForm.person_name = ''
  lessonForm.source = 'film'
  lessonForm.quote = ''
  lessonForm.dilemma = ''
  lessonForm.response = ''
  lessonForm.my_move = ''
  lessonDialog.value = true
}

function openLessonEdit(lesson: LifeLesson) {
  editingLesson.value = lesson
  lessonForm.issue = lesson.issue
  lessonForm.person_name = lesson.person_name
  lessonForm.source = lesson.source
  lessonForm.quote = lesson.quote
  lessonForm.dilemma = lesson.dilemma
  lessonForm.response = lesson.response
  lessonForm.my_move = lesson.my_move
  lessonDialog.value = true
}

async function submitLesson() {
  if (!lessonForm.issue) {
    ElMessage.warning('先选一个议题（或点「新建」）')
    return
  }
  if (!lessonForm.person_name.trim()) {
    ElMessage.warning('人名不能为空')
    return
  }
  if (!lessonForm.dilemma.trim()) {
    ElMessage.warning('「他面对什么困境」不能为空')
    return
  }
  const payload = {
    issue: lessonForm.issue,
    person_name: lessonForm.person_name.trim(),
    source: lessonForm.source,
    quote: lessonForm.quote.trim(),
    dilemma: lessonForm.dilemma.trim(),
    response: lessonForm.response.trim(),
    my_move: lessonForm.my_move.trim(),
  }
  try {
    if (editingLesson.value) {
      await store.updateLesson(editingLesson.value.id, payload)
      ElMessage.success('已更新')
    } else {
      await store.createLesson(payload)
      ElMessage.success('已记下')
    }
    lessonDialog.value = false
  } catch (err) {
    ElMessage.error(apiErrorText(err, '保存失败'))
  }
}

async function handleLessonDelete(lesson: LifeLesson) {
  try {
    await ElMessageBox.confirm(`删除「${lesson.person_name}」这条借鉴？`, '删除', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
    await store.deleteLesson(lesson.id)
    ElMessage.success('已删除')
  } catch (err) {
    if (err !== 'cancel' && err !== 'close') {
      ElMessage.error(apiErrorText(err, '删除失败'))
    }
  }
}

// ─── 回看 ───
function openReview(lesson: LifeLesson) {
  reviewingLesson.value = lesson
  reviewForm.outcome = lesson.outcome
  reviewDialog.value = true
}

async function submitReview() {
  if (!reviewingLesson.value) return
  try {
    await store.updateLesson(reviewingLesson.value.id, { outcome: reviewForm.outcome.trim() })
    ElMessage.success('已记下回看')
    reviewDialog.value = false
  } catch (err) {
    ElMessage.error(apiErrorText(err, '保存失败'))
  }
}

onMounted(() => {
  store.loadAll()
})
</script>

<style scoped lang="scss">
.borrow-page {
  padding: 24px;
  background: #f5f7fa;
  min-height: 100vh;

  .page-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 16px;

    .header-left {
      display: flex;
      align-items: baseline;
      gap: 12px;

      h2 {
        margin: 0;
        font-size: 20px;
        font-weight: 700;
        color: #1f2937;
      }

      .header-subtitle {
        font-size: 13px;
        color: var(--el-text-color-secondary);
      }
    }

    .header-actions {
      display: flex;
      gap: 8px;
    }
  }

  .borrow-body {
    display: flex;
    gap: 16px;
    align-items: flex-start;
  }

  .issue-side {
    width: 240px;
    flex-shrink: 0;
    background: var(--el-bg-color);
    border-radius: 8px;
    border: 1px solid var(--el-border-color-light);
    padding: 12px;
    position: sticky;
    top: 16px;

    .issue-side-header {
      display: flex;
      justify-content: space-between;
      align-items: center;
      font-weight: 600;
      font-size: 13px;
      color: var(--el-text-color-primary);
      margin-bottom: 8px;
    }

    .issue-list {
      display: flex;
      flex-direction: column;
      gap: 2px;
    }

    .issue-item {
      display: flex;
      align-items: center;
      gap: 8px;
      padding: 8px 10px;
      border-radius: 6px;
      cursor: pointer;
      font-size: 13px;
      color: var(--el-text-color-primary);

      &:hover {
        background: var(--el-fill-color-light);
      }

      &.active {
        background: var(--el-color-primary-light-9);
        color: var(--el-color-primary);
      }

      .issue-dot {
        width: 8px;
        height: 8px;
        border-radius: 50%;
        flex-shrink: 0;
      }

      .issue-title {
        flex: 1;
        overflow: hidden;
        text-overflow: ellipsis;
        white-space: nowrap;
      }

      .issue-count {
        font-size: 12px;
        color: var(--el-text-color-secondary);
      }

      .issue-ops {
        display: none;
        align-items: center;
        gap: 2px;
      }

      &:hover .issue-count {
        display: none;
      }

      &:hover .issue-ops {
        display: inline-flex;
      }
    }

    .issue-empty {
      font-size: 12px;
      color: var(--el-text-color-secondary);
      padding: 8px 4px;
      line-height: 1.6;
    }
  }

  .lesson-main {
    flex: 1;
    display: flex;
    flex-direction: column;
    gap: 12px;
    min-height: 300px;
  }

  .empty-state {
    text-align: center;
    padding: 80px 20px;
    color: var(--el-text-color-secondary);

    .hint {
      font-size: 14px;
      margin-top: 8px;
      line-height: 1.6;
    }
  }

  .lesson-card {
    background: var(--el-bg-color);
    border-radius: 8px;
    border: 1px solid var(--el-border-color-light);
    padding: 16px;

    .lesson-head {
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin-bottom: 10px;

      .lesson-who {
        display: flex;
        align-items: center;
        gap: 8px;
        flex-wrap: wrap;

        strong {
          font-size: 15px;
          color: var(--el-text-color-primary);
        }
      }
    }

    .lesson-quote {
      margin: 0 0 10px;
      padding: 8px 12px;
      border-left: 3px solid var(--el-color-primary);
      background: var(--el-fill-color-light);
      color: var(--el-text-color-regular);
      font-size: 13px;
      border-radius: 0 4px 4px 0;
    }

    .lesson-block {
      margin-bottom: 10px;

      .block-label {
        font-size: 12px;
        color: var(--el-text-color-secondary);
        margin-bottom: 4px;

        .reviewed-at {
          margin-left: 6px;
          color: var(--el-text-color-placeholder);
        }
      }

      .block-text {
        font-size: 14px;
        color: var(--el-text-color-primary);
        white-space: pre-wrap;
        line-height: 1.6;
      }

      &.move .block-text {
        color: var(--el-color-primary);
        font-weight: 500;
      }

      &.outcome {
        background: var(--el-color-success-light-9);
        padding: 8px 12px;
        border-radius: 6px;
        margin-bottom: 0;
      }
    }
  }
}

.issue-picker {
  display: flex;
  gap: 8px;
  width: 100%;
  align-items: center;
}

.review-person {
  font-size: 13px;
  color: var(--el-text-color-secondary);
  margin-bottom: 10px;
}
</style>
