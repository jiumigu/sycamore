"""净资产变动归因（v3.62.42，第 5 条）

守六件事：
1. **恒等式**：Δ净资产 = 账本净流量 + 未解释差额 − Δ负债，每期都成立
2. 🔴 **还债不该报成漏记**：差额只算**资产端**，Δ负债 只作为独立一行
   （若把 Δ负债 减进差额，还债会被算成「账本漏记」、而真漏记反而静默放过 —— 正好反了）
3. **窗口 = (上期盘点日, 本期盘点日]**：起点日整天排除、终点日整天纳入
4. **无盘点日期 ⇒ 不下结论**（`no_window`），不拿 0 假装算过
5. **门槛只在后端**：500 元以下算噪声，前端不自己比大小
6. **缺月不静默**：跳过 2025-10 这类不连续盘点要显式列出
"""
import datetime as dt
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.wealth.models import (
    WealthAssetAccount,
    WealthAssetSnapshot,
    WealthAssetSnapshotItem,
    WealthBillList,
    WealthProperty,
    WealthPropertyCategory,
)
from apps.wealth.services.networth_bridge import build_networth_bridge
from apps.wealth.services import ratio_service

D = dt.date


def _account(name='银行卡', category='流动性', is_liquid=True, sort=10):
    return WealthAssetAccount.objects.create(
        name=name, category=category, account_kind='储蓄卡',
        is_liquid=is_liquid, include_in_balance_sheet=True, sort=sort, user_id=1,
    )


def _snapshot(yearmon, snapshot_date, amount, borrow=0.0, account=None):
    snap = WealthAssetSnapshot.objects.create(
        yearmon=yearmon, snapshot_date=snapshot_date, borrow=borrow, user_id=1,
    )
    WealthAssetSnapshotItem.objects.create(
        snapshot=snap, account=account or _account(), amount=amount,
    )
    return snap


def _bill(day, ttype, amount, user_id=1):
    """账单是 managed=False 外部表，但测试库有镜像，可直接写

    ⚠️ `created_at` / `updated_at` 在模型里是 `null=True`，而库 DDL 是
    `NOT NULL DEFAULT CURRENT_TIMESTAMP` —— 不显式传会以 NULL 插入而报 1048。
    """
    stamp = timezone.make_aware(dt.datetime.combine(day, dt.time(12, 0)))
    return WealthBillList.objects.create(
        transaction_type=ttype,
        date=stamp,
        amount=Decimal(str(amount)),
        user_id=user_id,
        created_at=stamp,
        updated_at=stamp,
    )


def _latest(periods=2):
    """造两期快照后取最后一期归因"""
    return build_networth_bridge(limit=12)['periods'][-1]


@pytest.mark.django_db
class TestIdentity:
    def test_identity_holds(self):
        acc = _account()
        _snapshot('2026-08', D(2026, 8, 1), 10000, borrow=2000, account=acc)
        _snapshot('2026-09', D(2026, 9, 1), 13000, borrow=2000, account=acc)
        _bill(D(2026, 8, 10), '收入', 5000)
        _bill(D(2026, 8, 20), '支出', 2000)

        p = _latest()
        rebuilt = p['flow_net'] + p['unexplained'] - p['borrow_change']
        assert abs(rebuilt - p['net_worth_change']) < 0.02
        assert p['level'] == 'ok'
        assert build_networth_bridge()['summary']['identity_ok'] is True


@pytest.mark.django_db
class TestDebtIsNotUnexplained:
    """这条是本模块最容易被写反的地方"""

    def test_recorded_repayment_does_not_warn(self):
        """还债记进了账本（支出）⇒ 资产端差额 0，不该报警"""
        acc = _account()
        _snapshot('2026-08', D(2026, 8, 1), 20000, borrow=10000, account=acc)
        _snapshot('2026-09', D(2026, 9, 1), 12000, borrow=2000, account=acc)
        _bill(D(2026, 8, 15), '支出', 8000)   # 还款 8000 记成支出

        p = _latest()
        assert p['assets_change'] == -8000
        assert p['flow_net'] == -8000
        assert p['unexplained'] == 0
        assert p['borrow_change'] == -8000
        assert p['net_worth_change'] == 0     # 还债不改变净资产
        assert p['level'] == 'ok'

    def test_unrecorded_repayment_is_flagged(self):
        """还债**没记**进账本 ⇒ 差额 = −8000，报「现金流出没有账」"""
        acc = _account()
        _snapshot('2026-08', D(2026, 8, 1), 20000, borrow=10000, account=acc)
        _snapshot('2026-09', D(2026, 9, 1), 12000, borrow=2000, account=acc)

        p = _latest()
        assert p['unexplained'] == -8000
        assert p['unexplained_side'] == 'less_than_recorded'
        assert p['level'] == 'material'


@pytest.mark.django_db
class TestDirection:
    def test_more_than_recorded(self):
        """资产涨得比账本记的多 ⇒ 漏记收入 / 余额抄少"""
        acc = _account()
        _snapshot('2026-08', D(2026, 8, 1), 10000, account=acc)
        _snapshot('2026-09', D(2026, 9, 1), 20000, account=acc)

        p = _latest()
        assert p['unexplained'] == 10000
        assert p['unexplained_side'] == 'more_than_recorded'

    def test_adjustment_counts_as_flow(self):
        """「余额变更」是账本的一部分，不是差额"""
        acc = _account()
        _snapshot('2026-08', D(2026, 8, 1), 10000, account=acc)
        _snapshot('2026-09', D(2026, 9, 1), 10500, account=acc)
        _bill(D(2026, 8, 5), '余额变更', 500)

        p = _latest()
        assert p['adjustment'] == 500
        assert p['flow_net'] == 500
        assert p['unexplained'] == 0


@pytest.mark.django_db
class TestWindow:
    def test_window_excludes_start_day_includes_end_day(self):
        """(上期日, 本期日]：上期当天记的单据不算进本期"""
        acc = _account()
        _snapshot('2026-08', D(2026, 8, 10), 10000, account=acc)
        _snapshot('2026-09', D(2026, 9, 10), 10500, account=acc)
        _bill(D(2026, 8, 10), '收入', 9999)   # 起点日 ⇒ 不计
        _bill(D(2026, 9, 10), '收入', 500)    # 终点日 ⇒ 计入

        p = _latest()
        assert p['income'] == 500
        assert p['unexplained'] == 0
        assert p['days'] == 31

    def test_missing_date_yields_no_window(self):
        acc = _account()
        _snapshot('2026-08', None, 10000, account=acc)
        _snapshot('2026-09', D(2026, 9, 1), 12000, account=acc)

        p = _latest()
        assert p['window_reason'] == 'undated'
        assert p['level'] == 'no_window'
        assert p['unexplained'] is None       # null 不是 0
        assert p['income'] is None

    def test_invalid_span_yields_no_window(self):
        acc = _account()
        _snapshot('2026-08', D(2026, 9, 5), 10000, account=acc)
        _snapshot('2026-09', D(2026, 9, 5), 12000, account=acc)

        p = _latest()
        assert p['window_reason'] == 'invalid_span'
        assert p['unexplained'] is None


@pytest.mark.django_db
class TestThreshold:
    def test_small_gap_is_noise(self):
        acc = _account()
        _snapshot('2026-08', D(2026, 8, 1), 100000, account=acc)
        _snapshot('2026-09', D(2026, 9, 1), 100300, account=acc)

        p = _latest()
        assert p['unexplained'] == 300
        assert p['level'] == 'ok'

    def test_threshold_is_inclusive(self):
        acc = _account()
        _snapshot('2026-08', D(2026, 8, 1), 100000, account=acc)
        _snapshot('2026-09', D(2026, 9, 1), 100500, account=acc)

        data = build_networth_bridge()
        assert data['periods'][-1]['level'] == 'material'
        assert data['thresholds']['material_amount'] == 500.0


@pytest.mark.django_db
class TestContinuity:
    def test_missing_month_is_reported(self):
        acc = _account()
        _snapshot('2026-07', D(2026, 7, 1), 10000, account=acc)
        _snapshot('2026-09', D(2026, 9, 1), 10000, account=acc)

        s = build_networth_bridge()['summary']
        assert s['missing_months'] == ['2026-08']
        assert s['missing_count'] == 1
        assert s['snapshot_count'] == 2

    def test_continuous_periods_have_no_gap(self):
        acc = _account()
        for i in (7, 8, 9):
            _snapshot(f'2026-{i:02d}', D(2026, i, 1), 10000, account=acc)

        assert build_networth_bridge()['summary']['missing_count'] == 0

    def test_stale_days_from_last_snapshot(self):
        acc = _account()
        _snapshot('2026-08', timezone.localdate() - dt.timedelta(days=40), 10000, account=acc)
        _snapshot('2026-09', timezone.localdate() - dt.timedelta(days=3), 12000, account=acc)

        assert build_networth_bridge()['summary']['stale_days'] == 3


@pytest.mark.django_db
class TestScope:
    def test_other_user_bills_are_excluded(self):
        acc = _account()
        _snapshot('2026-08', D(2026, 8, 1), 10000, account=acc)
        _snapshot('2026-09', D(2026, 9, 1), 10000, account=acc)
        _bill(D(2026, 8, 10), '收入', 8888, user_id=2)

        p = _latest()
        assert p['income'] == 0
        assert p['unexplained'] == 0

    def test_empty_dataset_returns_empty(self):
        data = build_networth_bridge()
        assert data['periods'] == []
        assert data['latest'] is None
        assert data['as_of'] is None
        assert data['summary']['identity_ok'] is True

    def test_single_snapshot_has_no_period(self):
        _snapshot('2026-09', D(2026, 9, 1), 10000, account=_account())

        data = build_networth_bridge()
        assert data['periods'] == []
        assert data['as_of'] == '2026-09'


def _category(name='家电'):
    return WealthPropertyCategory.objects.create(name=name, user_id=1)


def _property(amount, purchased, lifespan=120, category=None):
    return WealthProperty.objects.create(
        user_id=1,
        category=category or _category(),
        name='测试物件',
        purchase_amount=Decimal(str(amount)),
        purchase_date=purchased,
        lifespan_months=lifespan,
    )


@pytest.mark.django_db
class TestPropertyChange:
    """物件净值接入净资产（v3.64.91）后，归因必须把「物件变化」从「未解释差额」拆出。

    实测物件月折旧 ≈ 940 元，若混进「未解释差额」会把「自然贬值」误报成
    「钱少了没记账」—— 这就是拆独立一行的原因。
    """

    def test_property_net_value_enters_net_worth(self):
        # 物件：1200 元、2026-01-01 购入、规划 120 个月 → 月折旧 10 元
        _property(1200, D(2026, 1, 1))
        acc = _account()
        _snapshot('2026-08', D(2026, 8, 1), 10000, account=acc)
        # 补一期更晚的快照，让 2026-08 成为「历史期」—— 历史期按盘点日定格。
        # （最新一期按「今天」估值，见 test_latest_position_uses_today_property_value）
        _snapshot('2026-09', D(2026, 9, 1), 10000, account=acc)

        pos = ratio_service.resolve_asset_position('2026-08', 1)
        # 2026-08-01 已用 7 个月 → 净值 1200 − 70 = 1130
        assert pos['property_net_value'] == 1130.0
        assert pos['self_use_total'] == 1130.0
        assert pos['total_assets'] == 11130.0
        assert pos['net_worth'] == 11130.0
        # 物件是自用资产，变不成钱 → 不进「可用净资产」
        assert pos['available_net_worth'] == 10000.0

    def test_latest_position_uses_today_property_value(self):
        """最新一期的物件净值按**今天**重算（v3.69.5）。

        2026-12-20 用户报「资产盘点里的物件资产不是实时的」：首屏取的是
        2026-12-14 盘点日的定格值 ¥56,169.80，物件页「在用净值合计」按今天
        已是 ¥55,903.76 —— 差的就是几天折旧。最新一期就是「现在的在用净值」，
        必须与 `property_service.get_summary()` 的在用净值合计同一个数。
        """
        from apps.wealth.services import property_service

        _property(1200, D(2026, 1, 1))
        acc = _account()
        _snapshot('2026-08', D(2026, 8, 1), 10000, account=acc)

        live = float(property_service.get_summary()['in_use_net_value']['total'])
        pos = ratio_service.resolve_asset_position(None, 1)
        assert pos['property_net_value'] == live
        assert pos['net_worth'] == round(10000 + live, 2)
        # 精确命中最新期（carry_forward=False）拿到的也是同一个数 —— 两条入口不许分叉
        assert ratio_service.resolve_asset_position('2026-08', 1)['property_net_value'] == live

    def test_depreciation_does_not_pollute_unexplained(self):
        _property(1200, D(2026, 1, 1))
        acc = _account()
        _snapshot('2026-08', D(2026, 8, 1), 10000, account=acc)
        _snapshot('2026-09', D(2026, 9, 1), 10000, account=acc)
        # 再补一期让 08→09 成为历史期（两端都按各自盘点日定格 = 1130 → 1120）
        _snapshot('2026-10', D(2026, 10, 1), 10000, account=acc)

        p = next(x for x in build_networth_bridge()['periods']
                 if x['to_yearmon'] == '2026-09')
        # 8 月净值 1130、9 月净值 1120 → 折旧 10 元
        assert p['property_change'] == -10.0
        # 金融端没变、账本没记 → 未解释差额应为 0，而不是 -10
        assert p['unexplained'] == 0.0
        # 净资产只少了折旧这一笔
        assert p['net_worth_change'] == -10.0
        # 恒等式：账本净流量 + 物件变化 + 未解释差额 − Δ负债
        rebuilt = p['flow_net'] + p['property_change'] + p['unexplained'] - p['borrow_change']
        assert abs(rebuilt - p['net_worth_change']) < 0.02
