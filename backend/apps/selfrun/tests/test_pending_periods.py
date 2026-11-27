"""自我运转 · 欠归档（补归档入口 + 到期自动归档）

覆盖三件事：
1. `pending_periods()` 只报「已经结束、库里没有 closed_at」的期，**不含正在进行的本期**；
2. `auto_close_due()` 受阶段开关控制，且只补周、不碰月；
3. `GET /periods/pending/` 先自动补、再报欠账（避免同一条要点两次）。

🔴 这里的「欠」是**时间意义上的欠**，不是「数据不全」：
   整期 `empty`（系统正常、真的一条没有）照样算该归档的期。
"""
import datetime as dt
from io import StringIO

import pytest
from django.core.management import call_command
from django.utils import timezone
from rest_framework.test import APIClient

from apps.selfrun import services
from apps.selfrun.models import SelfRunPeriod, SelfRunStage

pytestmark = pytest.mark.django_db

URL = '/api/selfrun'


@pytest.fixture
def client():
    return APIClient()


def _make_stage(client, weeks_back=3, auto_close=False):
    """开一个从 `weeks_back` 周前开始的阶段（起点对齐到那一周的周一）。"""
    today = timezone.localdate()
    monday = today - dt.timedelta(days=today.weekday())
    start = monday - dt.timedelta(weeks=weeks_back)
    resp = client.post(f'{URL}/stages/', {
        'name': '欠归档测试阶段',
        'start_date': str(start),
        'metrics': [{'template_key': 'xuanzhi', 'goal_value': 6, 'floor_value': None}],
    }, format='json')
    assert resp.status_code == 201, resp.data
    stage = SelfRunStage.objects.get()
    if auto_close:
        stage.auto_close_missed = True
        stage.save(update_fields=['auto_close_missed'])
    return stage


def _expected_missed_keys(stage, period_type='weekly'):
    """按「本期之前、且整期落在阶段起点之后」逐期枚举，作为期望值。"""
    today = timezone.localdate()
    cur_start, _e, cur_key = services.period_range(period_type, today)
    keys = []
    ref = cur_start - dt.timedelta(days=1)
    for _ in range(12):
        start, end, key = services.period_range(period_type, ref)
        if end <= stage.start_date:
            break
        keys.append(key)
        ref = start - dt.timedelta(days=1)
    return list(reversed(keys)), cur_key


def test_pending_lists_only_finished_unclosed_periods(client):
    stage = _make_stage(client, weeks_back=3)
    expected, cur_key = _expected_missed_keys(stage)

    items = services.pending_periods(stage)
    got = [i['period_key'] for i in items if i['period_type'] == 'weekly']

    assert got == expected
    assert cur_key not in got, '正在进行的本期不该算欠账'
    # 正序：最老的在前，补的时候按时间顺过去
    assert got == sorted(got)
    # 半开区间：期结束那天 days_over = 0
    assert all(i['days_over'] >= 0 for i in items)


def test_pending_skips_closed_period(client):
    stage = _make_stage(client, weeks_back=3)
    expected, _ = _expected_missed_keys(stage)
    target = expected[0]

    services.close_period('weekly', target)

    got = [i['period_key'] for i in services.pending_periods(stage) if i['period_type'] == 'weekly']
    assert target not in got
    assert got == expected[1:]


def test_pending_does_not_reach_before_stage_start(client):
    """阶段起点之前的那几周不该被算成欠账（那时还没有这个阶段）。"""
    stage = _make_stage(client, weeks_back=1)
    got = [i for i in services.pending_periods(stage) if i['period_type'] == 'weekly']
    for item in got:
        assert item['period_end'] > stage.start_date


def test_auto_close_off_writes_nothing(client):
    stage = _make_stage(client, weeks_back=3, auto_close=False)
    before = SelfRunPeriod.objects.filter(closed_at__isnull=False).count()

    result = services.auto_close_due(stage)

    assert result == {'closed': [], 'skipped': []}
    assert SelfRunPeriod.objects.filter(closed_at__isnull=False).count() == before


def test_auto_close_on_closes_finished_weeks_only(client):
    stage = _make_stage(client, weeks_back=3, auto_close=True)
    expected, cur_key = _expected_missed_keys(stage)

    result = services.auto_close_due(stage)

    assert result['closed'] == expected
    assert cur_key not in result['closed']
    closed = SelfRunPeriod.objects.filter(
        stage=stage, period_type='weekly', closed_at__isnull=False,
    )
    assert set(closed.values_list('period_key', flat=True)) == set(expected)
    # 🔴 「谁动的手」必须留痕，否则历史里分不清「我归的」和「系统补的」
    assert all(p.auto_closed for p in closed)


def test_auto_close_is_idempotent(client):
    stage = _make_stage(client, weeks_back=3, auto_close=True)
    first = services.auto_close_due(stage)
    second = services.auto_close_due(stage)

    assert first['closed']
    assert second['closed'] == [], '已经归档的期不该二次归档（否则就是 409）'


def test_auto_close_skips_period_with_no_readable_source(client, monkeypatch):
    """整期全部 `unknown`（系统读不到）时不归档：那会落一个没有依据的档位。

    ⚠️ 只 patch `compute_metric_reading`，不动 `close_period` 的其它步骤 ——
       这里要验的是「判据看得见 unknown」，不是归档本身。
    """
    stage = _make_stage(client, weeks_back=2, auto_close=True)

    def _unknown(*_a, **_k):
        return {'verdict': 'unknown', 'state': 'unconfigured', 'final_value': None}

    monkeypatch.setattr(services, 'compute_metric_reading', _unknown)

    result = services.auto_close_due(stage)

    assert result['closed'] == []
    assert result['skipped']
    assert all(s['reason'] == 'no_readable_source' for s in result['skipped'])


def test_auto_close_never_touches_monthly(client):
    """月度档位只来自三问 —— 自动归档等于替你答题，明确不做。"""
    stage = _make_stage(client, weeks_back=6, auto_close=True)
    services.auto_close_due(stage)
    assert not SelfRunPeriod.objects.filter(
        stage=stage, period_type='monthly', closed_at__isnull=False,
    ).exists()


def test_pending_endpoint_is_read_only(client):
    """GET 只报欠账、**一行都不写** —— 归档要显式 POST。"""
    stage = _make_stage(client, weeks_back=3, auto_close=True)
    expected, _ = _expected_missed_keys(stage)
    before = SelfRunPeriod.objects.filter(closed_at__isnull=False).count()

    resp = client.get(f'{URL}/periods/pending/')

    assert resp.status_code == 200, resp.data
    assert [p['period_key'] for p in resp.data['pending'] if p['period_type'] == 'weekly'] == expected
    assert SelfRunPeriod.objects.filter(closed_at__isnull=False).count() == before
    assert resp.data['written'] == {}


def test_auto_close_endpoint_closes_finished_weeks(client):
    stage = _make_stage(client, weeks_back=3, auto_close=True)
    expected, _ = _expected_missed_keys(stage)

    resp = client.post(f'{URL}/periods/auto-close/')

    assert resp.status_code == 200, resp.data
    assert resp.data['closed'] == expected
    assert resp.data['written']['selfrun_period'] == len(expected)
    # 补完再看欠账，应当已经空了（否则同一条要点两次）
    assert client.get(f'{URL}/periods/pending/').data['pending'] == []


def test_auto_close_endpoint_noop_when_switch_off(client):
    _make_stage(client, weeks_back=3, auto_close=False)

    resp = client.post(f'{URL}/periods/auto-close/')

    assert resp.status_code == 200
    assert resp.data['closed'] == []
    assert not SelfRunPeriod.objects.filter(closed_at__isnull=False).exists()


def test_pending_endpoint_reports_days_over(client):
    stage = _make_stage(client, weeks_back=2, auto_close=False)
    resp = client.get(f'{URL}/periods/pending/')
    assert resp.status_code == 200

    rows = [p for p in resp.data['pending'] if p['period_type'] == 'weekly']
    assert rows
    for row in rows:
        # 已经结束的期：days_over ≥ 0，且 end 是半开口（>= 下一期起点）
        assert row['days_over'] >= 0
        assert row['period_start'] < row['period_end']
        assert row['needs_answers'] is False


# ── 定时入口（management command）────────────────────────────────
# 命令是「不打开页面也能归档」的唯一出路，所以两条边界必须钉住：
# dry-run 一行不写、关着开关不要动。

def test_command_dry_run_writes_nothing(client):
    _make_stage(client, weeks_back=3, auto_close=True)
    before = SelfRunPeriod.objects.filter(closed_at__isnull=False).count()

    out = StringIO()
    call_command('selfrun_autoclose', '--dry-run', stdout=out)

    assert '[dry]' in out.getvalue()
    assert SelfRunPeriod.objects.filter(closed_at__isnull=False).count() == before


def test_command_respects_stage_switch(client):
    _make_stage(client, weeks_back=3, auto_close=False)

    call_command('selfrun_autoclose', stdout=StringIO())

    assert not SelfRunPeriod.objects.filter(closed_at__isnull=False).exists()


def test_command_force_does_not_persist_switch(client):
    """`--force` 只在内存里临时打开：跑完库里开关仍是关的。"""
    stage = _make_stage(client, weeks_back=3, auto_close=False)

    call_command('selfrun_autoclose', '--force', stdout=StringIO())

    stage.refresh_from_db()
    assert stage.auto_close_missed is False
    assert SelfRunPeriod.objects.filter(closed_at__isnull=False).exists()

