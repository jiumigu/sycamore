"""今日督促台 = 一次取齐「战果 / 欠债 / 今天该做 / 即将到期 / 告警」（v3.68.4）

守四件事：
1. **行为（Action）不进「今天该做」** —— 行为是「已发生的记录」（action_date + note），不是待办
2. **逾期也算「今天该做」** —— target_date / due_date 已过还没完成的，days_left 为负仍进 today
3. **欠债钩子如实计数** —— 在途目标下没排日期的里程碑
4. **告警复用体检** —— alerts 只含 overdue / stalled / behind，判据仍来自 goal_checkup
"""
import datetime as dt

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.goals.models import Action, Goal, Milestone
from apps.goals.services import build_today_dashboard
from apps.inbox.models import InboxItem

TODAY = '/api/goals/goals/today/'
ACTIONS_TODAY_PENDING = '/api/goals/actions/today_pending/'


@pytest.fixture
def client():
    return APIClient()


def _goal(**kw):
    defaults = dict(
        user_id=1, title='测试目标', category='year',
        life_dimension='学习成长', status='in-progress',
    )
    defaults.update(kw)
    return Goal.objects.create(**defaults)


def _action(goal, name='行为', is_active=True, completion_log=None):
    return Action.objects.create(
        goal=goal, name=name, is_active=is_active,
        completion_log=completion_log or {},
    )


@pytest.mark.django_db
class TestActionExcluded:
    """行为（Action）是「已发生的记录」，不是待办 —— 一律不进「今天该做」"""

    def test_action_never_enters_today(self):
        live_goal = _goal(status='in-progress')
        done_goal = _goal(status='completed')

        _action(live_goal, name='在途目标下的行为')
        _action(done_goal, name='已完结目标下的行为')

        data = build_today_dashboard()
        titles = [x['title'] for x in data['today']]
        assert '在途目标下的行为' not in titles
        assert '已完结目标下的行为' not in titles

    def test_checked_action_still_not_in_today(self):
        today = timezone.localdate()
        g = _goal(status='in-progress')
        _action(g, name='今天打过的', completion_log={today.isoformat(): True})
        _action(g, name='今天没打的')

        data = build_today_dashboard()
        titles = [x['title'] for x in data['today']]
        assert '今天打过的' not in titles
        assert '今天没打的' not in titles


@pytest.mark.django_db
class TestDebt:
    def test_undated_milestones_only_counts_active_goals(self):
        live = _goal(status='in-progress')
        dead = _goal(status='abandoned')

        Milestone.objects.create(goal=live, title='没日期', status='pending', target_date=None)
        Milestone.objects.create(goal=live, title='已完成的', status='completed', target_date=None)
        Milestone.objects.create(goal=dead, title='放弃目标下的', status='pending', target_date=None)

        data = build_today_dashboard()
        assert data['debt']['undated_milestones'] == 1
        assert data['debt']['active_goals'] >= 1


@pytest.mark.django_db
class TestTodayBucket:
    def test_overdue_milestone_and_inbox_enter_today(self):
        today = timezone.localdate()
        g = _goal(status='in-progress')

        Milestone.objects.create(goal=g, title='逾期里程碑', status='pending',
                                 target_date=today - dt.timedelta(days=2))
        InboxItem.objects.create(content='逾期待办', status='pending',
                                 due_date=today - dt.timedelta(days=1))

        data = build_today_dashboard()
        by_title = {x['title']: x for x in data['today']}

        assert '逾期里程碑' in by_title
        assert by_title['逾期里程碑']['days_left'] == -2
        assert '逾期待办' in by_title
        assert by_title['逾期待办']['days_left'] == -1

    def test_today_due_enters_today(self):
        today = timezone.localdate()
        g = _goal(status='in-progress')
        Milestone.objects.create(goal=g, title='今日里程碑', status='pending',
                                 target_date=today)

        data = build_today_dashboard()
        item = next(x for x in data['today'] if x['title'] == '今日里程碑')
        assert item['days_left'] == 0


@pytest.mark.django_db
class TestUpcomingBucket:
    def test_within_7_days_enters_upcoming_not_today(self):
        today = timezone.localdate()
        g = _goal(status='in-progress')

        Milestone.objects.create(goal=g, title='三天后', status='pending',
                                 target_date=today + dt.timedelta(days=3))
        InboxItem.objects.create(content='五天后待办', status='pending',
                                 due_date=today + dt.timedelta(days=5))

        data = build_today_dashboard()
        up_titles = [x['title'] for x in data['upcoming']]
        today_titles = [x['title'] for x in data['today']]

        assert '三天后' in up_titles
        assert '五天后待办' in up_titles
        assert '三天后' not in today_titles

    def test_beyond_7_days_excluded(self):
        today = timezone.localdate()
        g = _goal(status='in-progress')
        Milestone.objects.create(goal=g, title='八天后', status='pending',
                                 target_date=today + dt.timedelta(days=8))

        data = build_today_dashboard()
        assert '八天后' not in [x['title'] for x in data['upcoming']]
        assert '八天后' not in [x['title'] for x in data['today']]

    def test_goal_deadline_within_7_days(self):
        today = timezone.localdate()
        _goal(status='in-progress', title='快到期目标',
              deadline=today + dt.timedelta(days=4))

        data = build_today_dashboard()
        goals = [x for x in data['upcoming'] if x['type'] == 'goal']
        assert any(x['title'] == '快到期目标' and x['days_left'] == 4 for x in goals)


@pytest.mark.django_db
class TestAlertsReuse:
    def test_alerts_only_problem_verdicts(self):
        today = timezone.localdate()
        # 停滞目标（30 天没动）
        stalled = _goal(status='in-progress', title='停滞目标')
        Milestone.objects.create(goal=stalled, title='m', status='pending')
        Milestone.objects.filter(goal=stalled).update(
            updated_at=timezone.now() - dt.timedelta(days=40),
        )

        data = build_today_dashboard()
        verdicts = {x['verdict'] for x in data['alerts']}
        assert 'stalled' in verdicts
        assert 'on_track' not in verdicts
        assert 'ahead' not in verdicts


@pytest.mark.django_db
class TestContract:
    def test_endpoint_shape(self, client):
        today = timezone.localdate()
        g = _goal(status='in-progress')
        Milestone.objects.create(goal=g, title='今日里程碑', status='pending', target_date=today)

        r = client.get(TODAY)
        assert r.status_code == 200
        body = r.json()

        assert {'as_of', 'battle', 'debt', 'today', 'upcoming', 'alerts'} <= set(body)
        assert set(body['battle']) == {'done_today', 'pending_today'}
        assert set(body['debt']) == {'undated_milestones', 'active_goals'}

        item = body['today'][0]
        for key in ('type', 'id', 'title', 'goal_id', 'goal_title', 'date', 'days_left'):
            assert key in item, f'item 缺字段 {key}'


@pytest.mark.django_db
class TestTodayPendingScope:
    def test_today_pending_excludes_finished_goals(self, client):
        today = timezone.localdate()
        done_goal = _goal(status='completed')
        live_goal = _goal(status='in-progress')
        _action(done_goal, name='僵尸行为')
        _action(live_goal, name='该做的行为')

        r = client.get(ACTIONS_TODAY_PENDING)
        assert r.status_code == 200
        titles = [x['name'] for x in r.json()]
        assert '该做的行为' in titles
        assert '僵尸行为' not in titles
