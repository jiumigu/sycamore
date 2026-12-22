"""去年今日（`/oneday/last_year_today/`）：日期由后端算、闰日有落点、空日不报错。

守四件事：
① 「去年今日」= 同月同日减一年，不是「减 365 天」；
② 2-29 遇去年非闰年 ⇒ 2-28（前端不另算一套闰年规则）；
③ 只取 `begin_date == 目标日` 的记录，不混入今年同日 / 前年同日；
④ 目标日没有记录是空列表 + 200（不是 404/500）—— 「没写」与「取不到」是两件事。
"""

from datetime import date
from unittest.mock import patch

import pytest
from rest_framework.test import APIClient

from apps.temporal.models import OneDayPage
from apps.temporal.services import last_year_same_day

pytestmark = pytest.mark.django_db

URL = '/api/temporal/oneday/last_year_today/'


def _row(day, title='普通一天', *, remark=None, flag=None, oneday=10, page=5, otype='ONEDAY'):
    return OneDayPage.objects.create(
        title=title, begin_date=day, remark=remark, flag=flag,
        oneday=oneday, page=page, otype=otype, years=str(day.year),
    )


class TestLastYearSameDay:
    def test_normal_day_shifts_one_year_back(self):
        assert last_year_same_day(date(2026, 12, 22)) == date(2025, 12, 22)

    def test_year_boundary_keeps_month_and_day(self):
        assert last_year_same_day(date(2026, 1, 1)) == date(2025, 1, 1)

    def test_feb_29_falls_back_to_feb_28_in_common_year(self):
        assert last_year_same_day(date(2024, 2, 29)) == date(2023, 2, 28)

    def test_feb_28_stays_feb_28_not_promoted(self):
        assert last_year_same_day(date(2025, 2, 28)) == date(2024, 2, 28)


class TestLastYearTodayApi:
    def test_returns_only_last_year_same_day_items(self):
        old = _row(date(2025, 12, 22), '去年那天的第一笔', remark='去年的今天写了这句',
                   flag='值得留', oneday=30, page=12, otype='SUMMARY')
        new = _row(date(2025, 12, 22), '去年那天的第二笔')
        _row(date(2026, 12, 22), '今天')
        _row(date(2024, 12, 22), '前年的今天')

        with patch('django.utils.timezone.localdate', return_value=date(2026, 12, 22)):
            r = APIClient().get(URL)

        assert r.status_code == 200
        assert r.data['date'] == '2025-12-22'
        assert [i['oid'] for i in r.data['items']] == [old.oid, new.oid]
        first = r.data['items'][0]
        assert first['title'] == '去年那天的第一笔'
        assert first['otype'] == 'SUMMARY'
        assert first['total'] == 42  # oneday 30 + page 12 落库求和
        assert first['flag'] == '值得留'
        assert first['remark'] == '去年的今天写了这句'

    def test_empty_target_day_is_empty_list_not_error(self):
        _row(date(2026, 12, 22), '今天')

        with patch('django.utils.timezone.localdate', return_value=date(2026, 12, 22)):
            r = APIClient().get(URL)

        assert r.status_code == 200
        assert r.data == {'date': '2025-12-22', 'items': []}

    def test_leap_day_queries_feb_28_of_last_year(self):
        _row(date(2023, 2, 28), '闰日落到去年 2-28')
        _row(date(2023, 3, 1), '隔一天')

        with patch('django.utils.timezone.localdate', return_value=date(2024, 2, 29)):
            r = APIClient().get(URL)

        assert r.status_code == 200
        assert r.data['date'] == '2023-02-28'
        assert [i['title'] for i in r.data['items']] == ['闰日落到去年 2-28']

    def test_query_date_param_does_not_override_today(self):
        """「去年今日」的今天就是此刻；任意日期走 daily_detail，不在这里被参数顶掉。"""
        _row(date(2025, 12, 22), '按今天算才对')

        with patch('django.utils.timezone.localdate', return_value=date(2026, 12, 22)):
            r = APIClient().get(URL, {'date': '2020-01-01'})

        assert r.data['date'] == '2025-12-22'
        assert [i['title'] for i in r.data['items']] == ['按今天算才对']
