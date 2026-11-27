"""撤销兑换（`RewardPoolService.revert_gift_exchange`）—— 冲销，不删流水。

背景（2026-11-22 实案）：苹果电脑冲动兑换，扣了 11350.90、余额归零；
冷静后要退回。退法有两种，只有一种对：

| 做法 | 余额 | 累计获得 | 之后的 98 条流水 before/after |
|---|---|---|---|
| 删掉那笔 `gift_exchange` | 对 | 对 | **整体错位 11350.90** |
| 追加一笔正数冲销（本实现） | 对 | 不能虚增 | 不动，自洽 |

所以本文件钉的是「余额对」之外的两件事：**累计获得不能涨**、
**账本恒等式不能破**（同 `test_pool_ledger.py` 的口径）。

退款额还有一处必须钉：取**流水**的绝对值，不取 `actual_reward` 字段 ——
实案里流水扣 11350.90 而字段记 10000.00，两个数不一致。
"""
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from apps.reward.models import GiftList, RewardTransaction
from apps.reward.services import RewardPoolService


def _gift(name: str = '苹果电脑', expected: str = '11350.90',
          status: str = 'pending') -> GiftList:
    return GiftList.objects.create(
        name=name,
        expected_reward=Decimal(expected),
        status=status,
    )


def _exchange(gift_id: int, actual: str | None = None):
    return RewardPoolService.exchange_gift(
        gift_id=gift_id,
        actual_reward=Decimal(actual) if actual else None,
    )


@pytest.mark.django_db
def test_revert_restores_balance_and_keeps_earned_intact() -> None:
    """核心：余额回到「兑换前 + 期间新增」，累计获得一分不涨。

    11350.90 赚 → 兑换（归零）→ 再赚 957.30 → 撤销
    期望余额 = 11350.90 + 957.30 = 12308.20（不是 11350.90：
    兑换后赚的那 957.30 本来就是他的，不该被抹掉）
    """
    gift = _gift()
    RewardPoolService.add_reward(
        source_id=1, source_type='sugar', amount=Decimal('11350.90'),
        transaction_type='sugar_create')
    _exchange(gift.id)
    assert RewardPoolService.get_pool()['balance'] == 0.0

    RewardPoolService.add_reward(
        source_id=2, source_type='sugar', amount=Decimal('957.30'),
        transaction_type='sugar_create')
    assert RewardPoolService.get_pool()['balance'] == pytest.approx(957.30)

    result = RewardPoolService.revert_gift_exchange(gift.id)
    pool = RewardPoolService.get_pool()

    assert result['reverted_amount'] == pytest.approx(11350.90)
    assert pool['balance'] == pytest.approx(12308.20)
    # 🔴 关键断言：退款不算收入，累计获得仍是当初赚到的 12308.20
    assert pool['total_earned'] == pytest.approx(12308.20)
    # 累计提取从 11350.90 回落到 0
    assert pool['total_withdrawn'] == pytest.approx(0.0)


@pytest.mark.django_db
def test_revert_keeps_ledger_identity() -> None:
    """恒等式 累计获得 - 累计提取 == 余额（`test_pool_ledger.py` 同款口径）。"""
    gift = _gift()
    RewardPoolService.add_reward(
        source_id=1, source_type='sugar', amount=Decimal('20000'),
        transaction_type='sugar_create')
    _exchange(gift.id)
    RewardPoolService.revert_gift_exchange(gift.id)

    pool = RewardPoolService.get_pool()
    assert pool['total_earned'] - pool['total_withdrawn'] == pytest.approx(pool['balance'])


@pytest.mark.django_db
def test_revert_does_not_delete_original_tx() -> None:
    """原兑换流水必须还在 —— 删它会让后续流水的 before/after 整体错位。"""
    gift = _gift()
    RewardPoolService.add_reward(
        source_id=1, source_type='sugar', amount=Decimal('11350.90'),
        transaction_type='sugar_create')
    _exchange(gift.id)
    RewardPoolService.revert_gift_exchange(gift.id)

    exchanges = RewardTransaction.objects.filter(
        source_type='gift', source_id=gift.id, transaction_type='gift_exchange')
    reverts = RewardTransaction.objects.filter(
        source_type='gift', source_id=gift.id,
        transaction_type='gift_exchange_revert')
    assert exchanges.count() == 1          # 原笔保留
    assert exchanges.first().amount == Decimal('-11350.90')
    assert reverts.count() == 1            # 冲销笔另起一条
    assert reverts.first().amount == Decimal('11350.90')


@pytest.mark.django_db
def test_revert_amount_comes_from_ledger_not_actual_reward_field() -> None:
    """退款额取流水，不取 `actual_reward` —— 实案里两者不一致。

    流水扣 11350.90（兑换时没传 actual_reward ⇒ 按参考价扣），
    字段却是 10000.00（后来被单独改过）。撤销应退 11350.90。
    """
    gift = _gift()
    RewardPoolService.add_reward(
        source_id=1, source_type='sugar', amount=Decimal('11350.90'),
        transaction_type='sugar_create')
    _exchange(gift.id)                      # 不传 actual ⇒ 扣 11350.90

    gift.actual_reward = Decimal('10000.00')   # 模拟字段被单独改过
    gift.save(update_fields=['actual_reward'])

    result = RewardPoolService.revert_gift_exchange(gift.id)
    assert result['reverted_amount'] == pytest.approx(11350.90)
    assert RewardPoolService.get_pool()['balance'] == pytest.approx(11350.90)


@pytest.mark.django_db
def test_revert_resets_gift_fields() -> None:
    """状态离开 redeemed，`redeemed_at` 与 `actual_reward` 都要清空。

    `actual_reward` 记的是「实际花了多少」；撤销=没花，留着会变成一条假记录。
    """
    gift = _gift()
    RewardPoolService.add_reward(
        source_id=1, source_type='sugar', amount=Decimal('11350.90'),
        transaction_type='sugar_create')
    _exchange(gift.id, actual='10000')

    RewardPoolService.revert_gift_exchange(gift.id)
    gift.refresh_from_db()

    assert gift.status != 'redeemed'
    assert gift.redeemed_at is None
    assert gift.actual_reward is None


@pytest.mark.django_db
def test_revert_then_redeem_again() -> None:
    """撤销后能重新兑换 —— 状态机可逆，不是单程票。"""
    gift = _gift()
    RewardPoolService.add_reward(
        source_id=1, source_type='sugar', amount=Decimal('11350.90'),
        transaction_type='sugar_create')
    _exchange(gift.id)
    RewardPoolService.revert_gift_exchange(gift.id)

    gift.refresh_from_db()
    assert gift.status == 'waiting'     # 余额够，回到可兑换

    result = _exchange(gift.id)
    assert result['gift']['status'] == 'redeemed'
    assert RewardPoolService.get_pool()['balance'] == 0.0


@pytest.mark.django_db
def test_revert_rejects_non_redeemed() -> None:
    """只有「已兑换」能撤销；待兑换/可兑换本来就没扣过钱。"""
    gift = _gift(status='waiting')
    with pytest.raises(ValidationError, match='只有「已兑换」的才能撤销'):
        RewardPoolService.revert_gift_exchange(gift.id)


@pytest.mark.django_db
def test_revert_rejects_when_no_exchange_tx() -> None:
    """状态是 redeemed 但找不到兑换流水（历史脏数据）⇒ 报错，不猜金额。"""
    gift = _gift(status='redeemed')
    with pytest.raises(ValidationError, match='找不到'):
        RewardPoolService.revert_gift_exchange(gift.id)


@pytest.mark.django_db
def test_revert_multiple_times_uses_latest_exchange() -> None:
    """兑换→撤销→再兑换→再撤销：每次冲最近那笔，余额回到起点。"""
    gift = _gift()
    RewardPoolService.add_reward(
        source_id=1, source_type='sugar', amount=Decimal('30000'),
        transaction_type='sugar_create')

    _exchange(gift.id, actual='10000')
    first = RewardPoolService.revert_gift_exchange(gift.id)
    assert first['reverted_amount'] == pytest.approx(10000)

    _exchange(gift.id, actual='8000')       # 第二次兑换换了价
    second = RewardPoolService.revert_gift_exchange(gift.id)
    assert second['reverted_amount'] == pytest.approx(8000)

    assert RewardPoolService.get_pool()['balance'] == pytest.approx(30000)
    assert RewardPoolService.get_pool()['total_withdrawn'] == pytest.approx(0)


@pytest.mark.django_db
def test_revert_not_counted_in_source_stats() -> None:
    """冲销笔不进「按来源统计」，否则四源合计会超过累计获得。"""
    gift = _gift()
    RewardPoolService.add_reward(
        source_id=1, source_type='sugar', amount=Decimal('11350.90'),
        transaction_type='sugar_create')
    _exchange(gift.id)
    RewardPoolService.revert_gift_exchange(gift.id)

    by_source = RewardPoolService.get_stats_by_source()
    pool = RewardPoolService.get_pool()
    assert by_source['total'] == pytest.approx(pool['total_earned'])
    assert by_source['sugar'] == pytest.approx(11350.90)
