"""今日督促台聚合 —— 一次取齐「今天该做什么 + 欠债 + 告警 + 战果」

回答的问题
    「今天该做什么、还欠多少、哪些目标已经不动了？」

为什么聚合在一个函数里
    今日督促台的四个区块（战果 / 欠债 / 今天该做 / 即将到期 / 告警）分别来自
    里程碑、收件箱、目标三张表。前端各发各的请求，排序和去重逻辑就散落
    各处；聚合在这里，口径只一份（§「依据由算出它的层给」）。

督促的关键设计（§「督促 = 暴露欠债」）
    「今天该做」不只看「今天排了什么」，更要把**已逾期还没做**的里程碑 / 待办
    一起捞进来（`days_left <= 0`）。只有摆出「已经过期了还没做」，督促才成立，
    否则一个空白清单永远不催人。

为什么不含「行为（Action）」
    Action 在系统里的实际语义是「里程碑下已发生的一件事的记录」（有 `action_date`
    发生日期 + `note` 事后备注），不是「今天要打卡的待办」。把 action 当「待打卡」
    塞进「今天该做」，会把「6 月 6 号买荔枝」这种早就做完的事当成今天还没做的
    待办 —— 逻辑错误。督促只盯「还没做、有截止日期」的里程碑与收件箱待办。
"""
from datetime import timedelta

from django.utils import timezone

from apps.inbox.models import InboxItem

from ..constants import ACTIVE_STATUSES, PROBLEM_VERDICTS
from ..models import Goal, Milestone
from .goal_checkup import build_checkup


def build_today_dashboard():
    today = timezone.localdate()

    # ── 在途目标（planning / in-progress / paused）──────────────────
    active_goals = list(Goal.objects.filter(status__in=ACTIVE_STATUSES).order_by('id'))
    active_goal_ids = [g.id for g in active_goals]

    # ── 里程碑：在途目标、未完成、有日期、且不晚于未来 7 天 ──────────
    upcoming_milestones = list(
        Milestone.objects.filter(
            goal_id__in=active_goal_ids,
            status__in=['pending', 'in-progress'],
            target_date__isnull=False,
            target_date__lte=today + timedelta(days=7),
        )
        .select_related('goal')
        .order_by('target_date', 'order_num', 'id')
    )

    # ── 收件箱待办：pending、有日期、不晚于未来 7 天 ──────────────────
    upcoming_inbox = list(
        InboxItem.objects.filter(
            status='pending',
            due_date__isnull=False,
            due_date__lte=today + timedelta(days=7),
        ).order_by('due_date', 'created_at')
    )

    today_items = []
    upcoming_items = []

    for m in upcoming_milestones:
        days_left = (m.target_date - today).days
        item = {
            'type': 'milestone',
            'id': m.id,
            'title': m.title,
            'goal_id': m.goal_id,
            'goal_title': m.goal.title,
            'date': m.target_date.isoformat(),
            'days_left': days_left,
        }
        (today_items if days_left <= 0 else upcoming_items).append(item)

    for i in upcoming_inbox:
        days_left = (i.due_date - today).days
        item = {
            'type': 'inbox',
            'id': i.id,
            'title': i.content,
            'goal_id': None,
            'goal_title': None,
            'date': i.due_date.isoformat(),
            'days_left': days_left,
        }
        (today_items if days_left <= 0 else upcoming_items).append(item)

    # ── 目标 deadline：在途、未来 7 天内到期 ─────────────────────────
    for g in active_goals:
        if not g.deadline:
            continue
        days_left = (g.deadline - today).days
        if 0 < days_left <= 7:
            upcoming_items.append({
                'type': 'goal',
                'id': g.id,
                'title': g.title,
                'goal_id': g.id,
                'goal_title': g.title,
                'date': g.deadline.isoformat(),
                'days_left': days_left,
            })

    # 逾期最久优先（days_left 升序），同天按类型 / id 稳定
    today_items.sort(key=lambda x: (x['days_left'], x['type'], x['id']))
    upcoming_items.sort(key=lambda x: (x['days_left'], x['type'], x['id']))

    # ── 告警：复用体检，只取「需要处理」的（逾期 / 停滞 / 落后）──────
    checkup = build_checkup()
    alerts = [
        {
            'goal_id': r['id'],
            'title': r['title'],
            'verdict': r['verdict'],
            'verdict_label': r['verdict_label'],
            'progress': r['progress'],
            'days_left': r['days_left'],
            'days_since_activity': r['days_since_activity'],
        }
        for r in checkup['rows'] if r['verdict'] in PROBLEM_VERDICTS
    ]

    # ── 欠债钩子：在途目标下没排日期的里程碑 ─────────────────────────
    undated_milestones = Milestone.objects.filter(
        goal_id__in=active_goal_ids,
        status__in=['pending', 'in-progress'],
        target_date__isnull=True,
    ).count()

    # 今日已完成待办（processed_at 是「离开收件箱的时刻」，done 时落今日）
    done_inbox_today = InboxItem.objects.filter(
        status='done',
        processed_at__date=today,
    ).count()

    return {
        'as_of': today.isoformat(),
        'battle': {
            'done_today': done_inbox_today,
            'pending_today': len(today_items),
        },
        'debt': {
            'undated_milestones': undated_milestones,
            'active_goals': len(active_goals),
        },
        'today': today_items,
        'upcoming': upcoming_items,
        'alerts': alerts,
    }
