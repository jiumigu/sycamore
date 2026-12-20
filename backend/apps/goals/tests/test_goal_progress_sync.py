"""目标进度「同一事实一把尺子」：存储进度与账本进度同步

背景（2026-12-20）：
- 卡片同时显示存储的 `progress_percentage` 和「账本」对照值，出现
  85% / 账本 100%、33% / 账本 40% 两组矛盾数字；
- 根因一：`recalculate()` 只在「有子目标」分支里向父目标冒泡，
  叶子目标完成里程碑后父目标进度停在旧值；
- 根因二：历史数据（导入/旧逻辑）里存储值本身已过期。

修复：recalculate 永远向上冒泡；写接口一并下发 progress_ledger；
`sync_goal_progress` 命令按账本口径修复存量；页面只显示账本口径。
"""
import datetime as dt

import pytest
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.goals.models import Goal, Milestone

GOALS_URL = '/api/goals/goals/'


def _goal(**kw):
    today = dt.date.today()
    defaults = dict(
        title='测试目标', user_id=1, status='in-progress',
        start_date=today, deadline=today + dt.timedelta(days=30),
    )
    defaults.update(kw)
    return Goal.objects.create(**defaults)


# ══════════════════════════════════════════════════════════
# 服务层：叶子目标进度变化必须冒泡到父目标
# ══════════════════════════════════════════════════════════

@pytest.mark.django_db
def test_completing_leaf_milestone_bubbles_to_parent():
    parent = _goal(title='一月一城', progress_percentage=85)
    child = _goal(title='26年旅行计划', parent_goal=parent)
    m = Milestone.objects.create(goal=child, title='打卡霞浦', status='pending')

    from apps.goals.services import GoalProgressService

    m.status = 'completed'
    m.save(update_fields=['status'])
    GoalProgressService.recalculate(child)

    parent.refresh_from_db()
    child.refresh_from_db()
    assert child.progress_percentage == 100
    assert parent.progress_percentage == 100
    # 100% 按既有规则自动流转为已完成
    assert parent.status == 'completed'


@pytest.mark.django_db
def test_parent_still_averages_sub_goals_after_bubbling():
    parent = _goal(title='父目标', progress_percentage=0)
    c1 = _goal(title='子1', parent_goal=parent, progress_percentage=80)
    c2 = _goal(title='子2', parent_goal=parent, progress_percentage=20)
    for i in range(5):
        Milestone.objects.create(goal=c1, title=f'c1-{i}', status='completed' if i < 4 else 'pending')
        Milestone.objects.create(goal=c2, title=f'c2-{i}', status='completed' if i < 2 else 'pending')

    from apps.goals.services import GoalProgressService

    GoalProgressService.recalculate(c2)
    c2.refresh_from_db()
    parent.refresh_from_db()
    assert c2.progress_percentage == 40  # 2/5 里程碑
    assert parent.progress_percentage == 60  # (80 + 40) / 2


# ══════════════════════════════════════════════════════════
# 接口层：写接口也要回传账本进度（前端本地缓存要用）
# ══════════════════════════════════════════════════════════

@pytest.mark.django_db
def test_milestone_patch_response_carries_ledger_progress():
    goal = _goal(title='关键事项', progress_percentage=33)
    m = Milestone.objects.create(goal=goal, title='2月离职搬家', status='pending')

    r = APIClient().patch(
        f'/api/goals/milestones/{m.id}/',
        {'status': 'completed', 'self_review': '完成了'},
        format='json',
    )
    assert r.status_code == 200
    body = r.json()
    assert body['goal_progress'] == 100
    assert body['progress_ledger'] == 100


@pytest.mark.django_db
def test_toggle_milestone_response_carries_ledger_progress():
    goal = _goal(title='关键事项', progress_percentage=33)
    m = Milestone.objects.create(goal=goal, title='2月离职搬家', status='pending')

    r = APIClient().post(
        f'/api/goals/goals/{goal.id}/toggle_milestone/',
        {'milestone_id': m.id, 'status': 'completed', 'self_review': '完成了'},
        format='json',
    )
    assert r.status_code == 200
    assert r.json()['progress_ledger'] == 100


@pytest.mark.django_db
def test_parent_with_own_milestones_uses_own_rate_not_sub_average():
    """自己有里程碑时按自己的完成率算 —— 子目标 100% 不能把父目标顶成 100%。

    2026-12-20 实例：「一月一城」自己有 6 个里程碑只完成 1 个，
    因挂着一个 100% 的子目标被显示 100% 且自动标成已完成。
    """
    parent = _goal(title='一月一城', progress_percentage=0)
    for i in range(6):
        Milestone.objects.create(
            goal=parent, title=f'm{i}', status='completed' if i == 0 else 'pending'
        )
    _goal(title='26年旅行计划', parent_goal=parent, progress_percentage=100, status='completed')

    from apps.goals.services import GoalProgressService

    ledger = GoalProgressService.ledger_progress(parent)
    assert ledger == 16  # 1/6

    GoalProgressService.recalculate(parent)
    parent.refresh_from_db()
    assert parent.progress_percentage == 16
    assert parent.status == 'in-progress'


@pytest.mark.django_db
def test_goal_without_own_milestones_still_uses_sub_average():
    """自己没有里程碑时仍按子目标平均算（纯分组父目标）。"""
    parent = _goal(title='只有子目标', progress_percentage=0)
    c1 = _goal(title='子1', parent_goal=parent, progress_percentage=80)
    c2 = _goal(title='子2', parent_goal=parent, progress_percentage=20)

    from apps.goals.services import GoalProgressService

    assert GoalProgressService.ledger_progress(parent) == 50
    GoalProgressService.recalculate(parent)
    parent.refresh_from_db()
    assert parent.progress_percentage == 50


@pytest.mark.django_db
def test_parent_with_own_milestones_completes_only_when_all_own_done():
    """自身里程碑全部完成才自动流转为已完成，子目标 100% 不算数。"""
    parent = _goal(title='父', progress_percentage=0)
    for i in range(2):
        Milestone.objects.create(goal=parent, title=f'm{i}', status='completed' if i == 0 else 'pending')
    _goal(title='子', parent_goal=parent, progress_percentage=100, status='completed')

    from apps.goals.services import GoalProgressService

    GoalProgressService.recalculate(parent)
    parent.refresh_from_db()
    assert parent.status == 'in-progress'

    parent.milestones.filter(status='pending').update(status='completed')
    GoalProgressService.recalculate(parent)
    parent.refresh_from_db()
    assert parent.progress_percentage == 100
    assert parent.status == 'completed'


@pytest.mark.django_db
def test_goal_detail_exposes_ledger_progress():
    goal = _goal(title='关键事项', progress_percentage=33)
    Milestone.objects.create(goal=goal, title='a', status='completed')
    Milestone.objects.create(goal=goal, title='b', status='pending')

    r = APIClient().get(f'{GOALS_URL}{goal.id}/')
    assert r.status_code == 200
    body = r.json()
    assert body['progress_ledger'] == 50
    assert body['progress_source'] == 'manual'


# ══════════════════════════════════════════════════════════
# 修复命令：--dry-run 只看不动，默认同步
# ══════════════════════════════════════════════════════════

@pytest.mark.django_db
def test_sync_command_dry_run_does_not_write():
    goal = _goal(title='2026年关键事项', progress_percentage=33)
    Milestone.objects.create(goal=goal, title='a', status='completed')
    Milestone.objects.create(goal=goal, title='b', status='pending')

    call_command('sync_goal_progress', '--dry-run', verbosity=0)

    goal.refresh_from_db()
    assert goal.progress_percentage == 33


@pytest.mark.django_db
def test_sync_command_applies_ledger_progress():
    goal = _goal(title='2026年关键事项', progress_percentage=33)
    Milestone.objects.create(goal=goal, title='a', status='completed')
    Milestone.objects.create(goal=goal, title='b', status='pending')

    parent = _goal(title='一月一城', progress_percentage=85)
    child = _goal(title='26年旅行计划', parent_goal=parent, progress_percentage=100, status='completed')

    call_command('sync_goal_progress', verbosity=0)

    goal.refresh_from_db()
    parent.refresh_from_db()
    assert goal.progress_percentage == 50
    assert goal.status == 'in-progress'
    assert parent.progress_percentage == 100
    assert parent.status == 'completed'
