"""消费效果（effect）+ 不计入归属期（exclude_from_period）测试。

v3.69.4 拆出两个正交维度：
- effect（旺自己/克自己）与 necessity 平行，只对支出行有意义（收入清空）。
- exclude_from_period（布尔开关）替代旧的 period_tag='不计入'，收入/支出都适用。
"""
import pytest
from datetime import datetime

from rest_framework.test import APIClient

from apps.wealth.models import WealthBillList


@pytest.mark.django_db
class TestBillEffect:
    def _mk(self, ttype='支出', amount=100, effect=None, **kw):
        now = datetime.now()
        return WealthBillList.objects.create(
            transaction_type=ttype, date=datetime.fromisoformat('2026-10-15 10:00:00'),
            amount=amount, category='餐饮', merchant='店', notes='', user_id=1,
            created_at=now, updated_at=now, effect=effect, **kw,
        )

    def test_effect_filter_and_unmarked(self):
        c = APIClient()
        self._mk(effect='旺自己')
        self._mk(effect='克自己')
        self._mk()  # 未标记
        r = c.get('/api/wealth/bills/?effect=旺自己')
        assert r.status_code == 200
        assert r.data['count'] == 1
        r = c.get('/api/wealth/bills/?effect=unmarked')
        assert r.data['count'] == 1

    def test_income_effect_force_blank(self):
        """收入行 effect 一律清空（「买来旺/克自己」只针对消费）"""
        c = APIClient()
        inc = self._mk('收入', 8000)
        r = c.patch(f'/api/wealth/bills/{inc.id}/', {'effect': '旺自己'}, format='json')
        assert r.status_code == 200
        assert r.data['effect'] in (None, '')
        inc.refresh_from_db()
        assert inc.effect in (None, '')

    def test_batch_effect_only_expense(self):
        c = APIClient()
        exp = self._mk('支出', 100)
        inc = self._mk('收入', 5000)
        r = c.post('/api/wealth/bills/batch-effect/', {
            'ids': [exp.id, inc.id], 'effect': '克自己',
        }, format='json')
        assert r.status_code == 200
        assert r.data['updated'] == 1  # 只有支出那笔
        exp.refresh_from_db()
        inc.refresh_from_db()
        assert exp.effect == '克自己'
        assert inc.effect in (None, '')

    def test_batch_effect_reject_bad_value(self):
        c = APIClient()
        exp = self._mk()
        r = c.post('/api/wealth/bills/batch-effect/', {
            'ids': [exp.id], 'effect': '随便',
        }, format='json')
        assert r.status_code == 400

    def test_effect_stats(self):
        c = APIClient()
        self._mk('支出', 100, effect='旺自己')
        self._mk('支出', 70, effect='旺自己')
        self._mk('支出', 50, effect='克自己')
        r = c.get('/api/wealth/bills/effect_stats/')
        assert r.status_code == 200
        m = {x['effect']: x for x in r.data['summary']}
        assert m['旺自己']['count'] == 2 and m['旺自己']['total'] == 170.0
        assert m['克自己']['count'] == 1 and m['克自己']['total'] == 50.0


@pytest.mark.django_db
class TestBillExclude:
    def _mk(self, ttype='支出', amount=100, period_tag=None, exclude_from_period=False, **kw):
        now = datetime.now()
        return WealthBillList.objects.create(
            transaction_type=ttype, date=datetime.fromisoformat('2026-10-15 10:00:00'),
            amount=amount, category='餐饮', merchant='店', notes='', user_id=1,
            created_at=now, updated_at=now, period_tag=period_tag,
            exclude_from_period=exclude_from_period, **kw,
        )

    def test_batch_exclude_both_sides(self):
        """不计入开关对收入/支出都生效（区别于 effect 仅支出）"""
        c = APIClient()
        exp = self._mk('支出', 100)
        inc = self._mk('收入', 5000)
        r = c.post('/api/wealth/bills/batch-exclude/', {
            'ids': [exp.id, inc.id], 'exclude': True,
        }, format='json')
        assert r.status_code == 200
        assert r.data['updated'] == 2
        exp.refresh_from_db()
        inc.refresh_from_db()
        assert exp.exclude_from_period is True
        assert inc.exclude_from_period is True

    def test_filter_bujirru(self):
        """period_tag='不计入' 应转成筛 exclude_from_period=True（兼容旧筛选词）"""
        c = APIClient()
        self._mk(period_tag='为自己', exclude_from_period=True)
        self._mk(period_tag='为自己')  # 计入
        r = c.get('/api/wealth/bills/?period_tag=不计入')
        assert r.status_code == 200
        assert r.data['count'] == 1

    def test_period_tag_stats_bucket_bujirru(self):
        """period_tag_stats 的「不计入」桶由开关派生，四桶展示不变"""
        c = APIClient()
        self._mk('支出', 100, period_tag='为自己')                        # 为自己(计入)
        self._mk('支出', 50, period_tag='为自己', exclude_from_period=True)  # 不计入
        self._mk('支出', 30, period_tag='过渡')
        r = c.get('/api/wealth/bills/period_tag_stats/')
        assert r.status_code == 200
        by_tag = {s['period_tag']: s for s in r.data['summary']}
        assert by_tag['为自己']['count'] == 1 and by_tag['为自己']['total'] == 100.0
        assert by_tag['不计入']['count'] == 1 and by_tag['不计入']['total'] == 50.0
        assert by_tag['过渡']['count'] == 1
