<template>
  <div class="today-dashboard" v-loading="loading">
    <!-- ① 今日战果 -->
    <div class="battle-row">
      <div class="battle-card">
        <div class="battle-num">{{ battle.done_today }}</div>
        <div class="battle-label">今日已完成</div>
      </div>
      <div class="battle-card" :class="{ pending: battle.pending_today > 0 }">
        <div class="battle-num">{{ battle.pending_today }}</div>
        <div class="battle-label">今天待做</div>
      </div>
    </div>

    <!-- ② 欠债钩子 -->
    <div v-if="debt.undated_milestones > 0" class="debt-banner">
      <div class="debt-main">
        <span class="debt-icon">⚠️</span>
        <span class="debt-text">
          进行中的 {{ debt.active_goals }} 个目标，还有 <b>{{ debt.undated_milestones }}</b> 条里程碑没排日期 —— 不排期，就永远「以后再做」
        </span>
      </div>
      <div class="debt-actions">
        <el-button size="small" type="warning" @click="goSchedule">
          去排期
        </el-button>
      </div>
    </div>

    <!-- ③ 今天该做 -->
    <el-card shadow="never" class="section-card">
      <template #header>
        <span class="section-title">今天该做</span>
      </template>
      <div v-if="today.length" class="item-list">
        <div v-for="item in today" :key="`${item.type}-${item.id}`" class="item-row">
          <span class="type-icon">{{ typeIcon(item.type) }}</span>
          <div class="item-main">
            <div class="item-title">{{ item.title }}</div>
            <div class="item-sub">
              <span v-if="item.goal_title" class="item-goal">{{ item.goal_title }}</span>
              <span class="item-days" :class="daysClass(item)">{{ daysText(item) }}</span>
            </div>
          </div>
          <el-button size="small" type="success" @click="complete(item)">
            完成
          </el-button>
        </div>
      </div>
      <div v-else class="empty-state">
        今天没排任何事 —— 但你还有 {{ debt.undated_milestones }} 条里程碑欠着没安排
      </div>
    </el-card>

    <!-- ④ 即将到期 -->
    <el-card v-if="upcoming.length" shadow="never" class="section-card">
      <template #header>
        <span class="section-title">即将到期</span>
      </template>
      <div class="item-list">
        <div v-for="item in upcoming" :key="`${item.type}-${item.id}`" class="item-row">
          <span class="type-icon">{{ typeIcon(item.type) }}</span>
          <div class="item-main">
            <div class="item-title">{{ item.title }}</div>
            <div class="item-sub">
              <span v-if="item.goal_title" class="item-goal">{{ item.goal_title }}</span>
            </div>
          </div>
          <CountdownBadge :days="item.days_left" />
        </div>
      </div>
    </el-card>

    <!-- ⑤ 停滞 / 落后告警 -->
    <el-card v-if="alerts.length" shadow="never" class="section-card">
      <template #header>
        <span class="section-title">停滞 / 落后</span>
      </template>
      <div class="item-list">
        <div
          v-for="a in alerts"
          :key="a.goal_id"
          class="item-row clickable"
          @click="goSchedule"
        >
          <el-tag :type="verdictType(a.verdict)" size="small" effect="dark">{{ a.verdict_label }}</el-tag>
          <div class="item-main">
            <div class="item-title">{{ a.title }}</div>
            <div class="item-sub">
              <span v-if="a.days_since_activity !== null">已 {{ a.days_since_activity }} 天没动</span>
              <span v-if="a.days_left !== null && a.days_left <= 0" class="item-days overdue">已逾期 {{ -a.days_left }} 天</span>
            </div>
          </div>
        </div>
      </div>
    </el-card>

    <!-- 完成 dialog（里程碑必填批阅；待办可选心得） -->
    <el-dialog
      v-model="dialogVisible"
      :title="completingItem?.type === 'milestone' ? '完成里程碑' : '完成待办'"
      width="420px"
      append-to-body
    >
      <div v-if="completingItem">
        <div class="dialog-title-text">{{ completingItem.title }}</div>
        <el-input
          v-model="completionNote"
          type="textarea"
          :rows="4"
          :placeholder="completingItem.type === 'milestone'
            ? '难在哪，下次怎么改 —— 一句话就够'
            : '做完有什么感想？留个记录（可留空）'"
          maxlength="500"
          show-word-limit
        />
      </div>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="success" :loading="submitting" @click="submitComplete">确认完成</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import request from '@/shared/utils/request'
import { apiErrorText } from '@/shared/utils/apiError'
import CountdownBadge from '@/modules/goals/components/CountdownBadge.vue'
import {
  getTodayDashboard,
  patchMilestone,
} from '@/modules/goals/api/goalApi'
import type { TodayDashboardResponse, TodayItem } from '@/modules/goals/api/goalApi'

const router = useRouter()

const loading = ref(false)
const dashboard = ref<TodayDashboardResponse | null>(null)
const dialogVisible = ref(false)
const completingItem = ref<TodayItem | null>(null)
const completionNote = ref('')
const submitting = ref(false)

const battle = ref({ done_today: 0, pending_today: 0 })
const debt = ref({ undated_milestones: 0, active_goals: 0 })
const today = ref<TodayItem[]>([])
const upcoming = ref<TodayItem[]>([])
const alerts = ref<any[]>([])

function typeIcon(type: string) {
  return { milestone: '🎯', inbox: '📥', goal: '🎯' }[type] || '📌'
}

function daysText(item: TodayItem) {
  if (item.days_left === 0) return '今天到期'
  if (item.days_left < 0) return `已逾期 ${-item.days_left} 天`
  return `还有 ${item.days_left} 天`
}

function daysClass(item: TodayItem) {
  if (item.days_left <= 0) return 'overdue'
  if (item.days_left <= 3) return 'urgent'
  return 'warning'
}

function verdictType(verdict: string) {
  return { overdue: 'danger', stalled: 'warning', behind: 'warning' }[verdict] || 'info'
}

function goSchedule() {
  router.push('/goals')
}

async function fetch() {
  loading.value = true
  try {
    const res = await getTodayDashboard()
    dashboard.value = res.data
    battle.value = res.data.battle
    debt.value = res.data.debt
    today.value = res.data.today
    upcoming.value = res.data.upcoming
    alerts.value = res.data.alerts
  } catch (e: any) {
    ElMessage.error(apiErrorText(e, '获取今日数据失败'))
  } finally {
    loading.value = false
  }
}

function complete(item: TodayItem) {
  // 里程碑 / 待办走完成 dialog
  completingItem.value = item
  completionNote.value = ''
  dialogVisible.value = true
}

async function submitComplete() {
  const item = completingItem.value
  if (!item) return
  const note = completionNote.value.trim()
  if (item.type === 'milestone' && !note) {
    ElMessage.warning('留一句再完成')
    return
  }
  submitting.value = true
  try {
    if (item.type === 'milestone') {
      await patchMilestone(item.id, { status: 'completed', self_review: note })
    } else {
      await request({
        url: `/inbox/items/${item.id}/`,
        method: 'patch',
        data: { status: 'done', completion_note: note },
      })
    }
    ElMessage.success('已完成 ✓')
    dialogVisible.value = false
    completingItem.value = null
    completionNote.value = ''
    fetch()
  } catch (e: any) {
    ElMessage.error(apiErrorText(e, '操作失败'))
  } finally {
    submitting.value = false
  }
}

onMounted(fetch)
</script>

<style scoped lang="scss">
.today-dashboard {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.battle-row {
  display: flex;
  gap: 12px;

  .battle-card {
    flex: 1;
    text-align: center;
    padding: 16px 8px;
    background: #f5f7fa;
    border: 1px solid #ebeef5;
    border-radius: 8px;

    &.pending .battle-num {
      color: #f56c6c;
    }

    .battle-num {
      font-size: 28px;
      font-weight: 700;
      color: #1f2937;
      line-height: 1.2;
    }

    .battle-label {
      font-size: 12px;
      color: #909399;
      margin-top: 4px;
    }
  }
}

.debt-banner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 12px 16px;
  background: #fef0f0;
  border: 1px solid #fbc4c4;
  border-radius: 8px;

  .debt-main {
    display: flex;
    align-items: center;
    gap: 8px;
    flex: 1;
  }

  .debt-icon {
    font-size: 18px;
  }

  .debt-text {
    font-size: 13px;
    color: #c45656;
    line-height: 1.6;

    b {
      color: #f56c6c;
    }
  }

  .debt-actions {
    display: flex;
    gap: 8px;
    flex-shrink: 0;
  }
}

.section-card {
  border-radius: 8px;

  :deep(.el-card__header) {
    padding: 10px 16px;
  }

  :deep(.el-card__body) {
    padding: 4px 16px 12px;
  }

  .section-title {
    font-size: 14px;
    font-weight: 600;
    color: #1f2937;
  }
}

.item-list {
  display: flex;
  flex-direction: column;
}

.item-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 0;
  border-bottom: 1px solid #f5f5f5;

  &:last-child {
    border-bottom: none;
  }

  &.clickable {
    cursor: pointer;

    &:hover {
      background: #f5f7fa;
    }
  }

  .type-icon {
    font-size: 16px;
    flex-shrink: 0;
  }

  .item-main {
    flex: 1;
    min-width: 0;
  }

  .item-title {
    font-size: 14px;
    color: #1f2937;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .item-sub {
    display: flex;
    gap: 8px;
    align-items: center;
    font-size: 12px;
    color: #909399;
    margin-top: 2px;
  }

  .item-days {
    &.overdue {
      color: #f56c6c;
    }

    &.urgent {
      color: #f56c6c;
    }

    &.warning {
      color: #e6a23c;
    }
  }
}

.empty-state {
  text-align: center;
  padding: 24px 8px;
  color: #9ca3af;
  font-size: 13px;
  line-height: 1.6;
}

.dialog-title-text {
  font-size: 14px;
  font-weight: 600;
  color: #1f2937;
  margin-bottom: 12px;
}
</style>
