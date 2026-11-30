"""自我运转 · 复盘奖励进小确幸 —— 归档自动发自律奖励（设计稿 2026-11-29）

规则：归档判定「合格 / 我超棒」时，自动往小确幸发一条自律奖励；
分数与金额同值（合格 +6、我超棒 +8）；其它档位不发。

覆盖：
1. 合格 on_track → +6（快乐程度与奖励金额同值）
2. 我超棒 great → +8
3. 月归档标题前缀「本月」
4. 及格/活着/休耕/无记录 → 不发
5. 幂等：sugar_record_id 已设 → 不再发
6. 集成：close_period 归档「合格 / 我超棒」→ 自动发一条 + 奖励池 +6/+8
7. 重复归档 409 → 不重复发
8. 重开再归档 → 不重复发（sugar_record_id 保留、不补差价）
9. auto=True（到期自动归档路径）也发
"""
import datetime as dt
from decimal import Decimal

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.reward.models import RewardPool
from apps.selfrun.models import SelfRunPeriod, SelfRunStage
from apps.selfrun.services import _grant_period_sugar_reward, close_period
from apps.sugar.models import SugarRecord
from apps.temporal.models import TaskMeta, TemporalTask

pytestmark = pytest.mark.django_db

URL = '/api/selfrun'


@pytest.fixture
def client():
    return APIClient()


@pytest.fixture
def stage(client):
    today = timezone.localdate()
    resp = client.post(f'{URL}/stages/', {
        'name': '奖励测试阶段',
        'start_date': str(today - dt.timedelta(days=today.weekday())),
        'metrics': [
            {'template_key': 'grow_hours'},
            {'template_key': 'xuanzhi', 'goal_value': 6, 'floor_value': None},
            {'template_key': 'output_count'},
        ],
    }, format='json')
    assert resp.status_code == 201, resp.data
    return SelfRunStage.objects.get()


def _metric(stage, key):
    return stage.metrics.get(template_key=key)


def _seed_temporal(name, l2, days_ago_list, hours=1.0, counts_growth=True):
    """造时间记录 + 映射行。`counts_growth` 默认 True：成长计时只看这个开关。"""
    TaskMeta.objects.get_or_create(
        task_name=name,
        defaults={'activity_type': l2, 'default_attribution': '关系',
                  'counts_growth': counts_growth},
    )
    today = timezone.localdate()
    for d in days_ago_list:
        TemporalTask.objects.create(
            task_name=name, start_time=timezone.make_aware(
                dt.datetime.combine(today - dt.timedelta(days=d), dt.time(9, 0)),
            ),
            duration_hours=hours, year=2026, mon='10', day=1,
        )


def _seed_fresh_growth(hours=0.5):
    """造一条**今天**的成长记录，把 growth_hours 数据源刷成 fresh。

    🔴 `STALE_RULES['growth_hours'] = {'days': 3}`：归档「上周」时，上周的成长记录
       距今 > 3 天 ⇒ 整条 metric 判 stale ⇒ verdict=unknown 不进分母（看起来像「没达标」）。
       补一条今天的记录让 `MAX(start_time)` 落到今天 ⇒ 数据源 fresh，上周的 12h 才进分母。
       今天的记录落在「本周」区间，不影响「上周」的读数（半开区间过滤）。
    """
    _seed_temporal('代码编程', '深度工作', [0], hours=hours)


def _last_week_days_ago(offset=1):
    return timezone.localdate().weekday() + offset


def _week_key(days_ago):
    ref = timezone.localdate() - dt.timedelta(days=days_ago)
    iso = ref.isocalendar()
    return f'{iso[0]}-W{iso[1]:02d}'


def _close(client, key, **extra):
    return client.post(f'{URL}/periods/close/', {
        'period_type': 'weekly', 'period_key': key, **extra,
    }, format='json')


def _make_period(status, period_type='weekly', period_key='2026-W40'):
    """单元测试用：直接摆一个已归档周期（不经过 close_period）。"""
    today = timezone.localdate()
    st = SelfRunStage.objects.create(
        name='单元测试阶段', start_date=today - dt.timedelta(days=30), status='active',
    )
    return SelfRunPeriod.objects.create(
        stage=st, period_type=period_type, period_key=period_key,
        period_start=today - dt.timedelta(days=7), period_end=today,
        status=status, closed_at=timezone.now(),
    )


def _sugar_of(period):
    return SugarRecord.objects.get(s_id=period.sugar_record_id)


# ── 单元：档位 → 分数 ──────────────────────────────
def test_on_track_grants_6(client):
    period = _make_period('on_track')
    _grant_period_sugar_reward(period)
    period.refresh_from_db()
    assert period.sugar_record_id is not None
    rec = _sugar_of(period)
    assert rec.level_of_happiness == Decimal('6')
    assert rec.reward_amount == Decimal('6')
    assert rec.title == '本周复盘合格'
    assert rec.category == 'other'
    assert rec.joy_type == '秩序型'
    assert rec.tags == '复盘奖励'
    assert rec.notes == '2026-W40 复盘合格 · 自律奖励'
    assert RewardPool.objects.first().balance == Decimal('6')


def test_great_grants_8(client):
    period = _make_period('great')
    _grant_period_sugar_reward(period)
    period.refresh_from_db()
    rec = _sugar_of(period)
    assert rec.level_of_happiness == Decimal('8')
    assert rec.reward_amount == Decimal('8')
    assert rec.title == '本周复盘我超棒'
    assert RewardPool.objects.first().balance == Decimal('8')


def test_monthly_prefix(client):
    period = _make_period('on_track', period_type='monthly', period_key='2026-10')
    _grant_period_sugar_reward(period)
    period.refresh_from_db()
    rec = _sugar_of(period)
    assert rec.title == '本月复盘合格'
    assert rec.notes == '2026-10 复盘合格 · 自律奖励'


def test_non_reward_status_not_granted(client):
    for i, status in enumerate(('slipping', 'slid', 'no_record', 'fallow')):
        period = _make_period(status, period_key=f'2026-W{40 + i}')
        _grant_period_sugar_reward(period)
        period.refresh_from_db()
        assert period.sugar_record_id is None, f'{status} 不应发奖'
    assert SugarRecord.objects.count() == 0
    assert not RewardPool.objects.exists()


def test_idempotent_no_double_grant(client):
    period = _make_period('on_track')
    _grant_period_sugar_reward(period)
    _grant_period_sugar_reward(period)          # 再调一次
    assert SugarRecord.objects.count() == 1
    assert RewardPool.objects.first().balance == Decimal('6')


# ── 集成：close_period 触发 ────────────────────────
def test_close_period_grants_on_track(client, stage):
    days = _last_week_days_ago(1)
    _seed_temporal('代码编程', '深度工作', [days], hours=12.0)   # 上周成长 12h = 达标
    _seed_fresh_growth()                                          # 刷新鲜度，避免 stale
    xuanzhi = _metric(stage, 'xuanzhi')
    day = timezone.localdate() - dt.timedelta(days=days)
    client.post(f'{URL}/checkins/', {
        'metric': xuanzhi.id, 'value': 6, 'checkin_date': str(day),
    }, format='json')                                            # 宣纸 6 张 = 达标
    # output_count 不造 → empty miss ⇒ 2/3 = 67% = on_track
    key = _week_key(days)
    resp = _close(client, key)
    assert resp.status_code == 201, resp.data
    period = SelfRunPeriod.objects.get(period_key=key)
    assert period.status == 'on_track'
    assert period.sugar_record_id is not None
    assert _sugar_of(period).level_of_happiness == Decimal('6')
    assert RewardPool.objects.first().balance == Decimal('6')


def test_close_period_grants_great(client, stage):
    days = _last_week_days_ago(1)
    _seed_temporal('代码编程', '深度工作', [days], hours=12.0)
    _seed_fresh_growth()
    xuanzhi = _metric(stage, 'xuanzhi')
    out = _metric(stage, 'output_count')
    key = _week_key(days)
    resp = _close(client, key, skipped_metric_ids=[xuanzhi.id, out.id])
    assert resp.status_code == 201, resp.data
    period = SelfRunPeriod.objects.get(period_key=key)
    assert period.status == 'great'             # 1/1 = 100%
    assert _sugar_of(period).level_of_happiness == Decimal('8')
    assert RewardPool.objects.first().balance == Decimal('8')


def test_double_close_no_double_grant(client, stage):
    days = _last_week_days_ago(1)
    _seed_temporal('代码编程', '深度工作', [days], hours=12.0)
    _seed_fresh_growth()
    xuanzhi = _metric(stage, 'xuanzhi')
    out = _metric(stage, 'output_count')
    key = _week_key(days)
    assert _close(client, key, skipped_metric_ids=[xuanzhi.id, out.id]).status_code == 201
    again = _close(client, key, skipped_metric_ids=[xuanzhi.id, out.id])
    assert again.status_code == 409
    assert SugarRecord.objects.count() == 1
    assert RewardPool.objects.first().balance == Decimal('8')


def test_reopen_then_reclose_no_double_grant(client, stage):
    days = _last_week_days_ago(1)
    _seed_temporal('代码编程', '深度工作', [days], hours=12.0)
    _seed_fresh_growth()
    xuanzhi = _metric(stage, 'xuanzhi')
    out = _metric(stage, 'output_count')
    key = _week_key(days)
    assert _close(client, key, skipped_metric_ids=[xuanzhi.id, out.id]).status_code == 201
    period = SelfRunPeriod.objects.get(period_key=key)
    first_sid = period.sugar_record_id
    assert SugarRecord.objects.count() == 1

    reopen = client.post(f'{URL}/periods/{period.id}/reopen/', {'reason': '重新判定'}, format='json')
    assert reopen.status_code == 200, reopen.data
    period.refresh_from_db()
    assert period.closed_at is None
    assert period.sugar_record_id == first_sid      # 🔴 重开不重置幂等标记

    resp2 = _close(client, key, skipped_metric_ids=[xuanzhi.id, out.id])
    assert resp2.status_code == 201, resp2.data
    period.refresh_from_db()
    assert period.sugar_record_id == first_sid      # 不重发、不补差价
    assert SugarRecord.objects.count() == 1
    assert RewardPool.objects.first().balance == Decimal('8')


def test_auto_close_grants_sugar(client, stage):
    days = _last_week_days_ago(1)
    _seed_temporal('代码编程', '深度工作', [days], hours=12.0)
    _seed_fresh_growth()
    xuanzhi = _metric(stage, 'xuanzhi')
    out = _metric(stage, 'output_count')
    key = _week_key(days)
    close_period('weekly', key, skipped_metric_ids=[xuanzhi.id, out.id], auto=True)
    period = SelfRunPeriod.objects.get(period_key=key)
    assert period.auto_closed is True
    assert period.sugar_record_id is not None
    assert SugarRecord.objects.count() == 1
