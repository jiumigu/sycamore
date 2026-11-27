"""奖励池服务 — 增删改查与统计"""

from datetime import datetime
from decimal import Decimal

from django.db import transaction as db_transaction

from .models import GiftList, RewardPool, RewardTransaction

# 撤销兑换的冲销笔类型（与 `models.RewardTransaction.TRANSACTION_TYPES` 里的
# `gift_exchange_revert` 同源）。
#
# 🔴 为什么不复用 `gift_exchange`（金额填正数）：
#    它必须被剔出「累计获得」—— 撤销兑换退回的是**当初支出的钱**，不是新赚的。
#    混进正数就会被 `get_pool()` 算成收入，余额对、但「累计获得」凭空涨一万多；
#    这正是本文件 `test_pool_ledger.py` 开头记的那个历史坑。
REVERT_TYPE = 'gift_exchange_revert'


def _to_decimal(value) -> Decimal:
    """金额归一 —— 写进奖励池的**唯一入口**。

    `RewardPool.balance / total_earned` 是 DecimalField，`Decimal += float`
    会抛 `TypeError: unsupported operand type(s) for +=: 'decimal.Decimal' and 'float'`。
    而调用方给的类型并不统一：serializer 的 `FloatField` 是 float、前端 JS 传的是
    float、`DecimalField` 给的是 Decimal ⇒ 在每个调用方各转一次必然漏，收在服务入口
    统一转一次（转成 str 再进 Decimal，避免 `Decimal(0.1)` 的二进制尾差）。
    """
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))



class RewardPoolService:
    """奖励池业务逻辑"""

    @staticmethod
    def _get_or_create_pool() -> RewardPool:
        pool = RewardPool.objects.first()
        if not pool:
            pool = RewardPool.objects.create()
        return pool

    @staticmethod
    @db_transaction.atomic
    def add_reward(*, source_id: int, source_type: str, amount: Decimal,
                   transaction_type: str, description: str = '') -> RewardTransaction:
        """增加奖励（里程碑完成/小确幸等）"""
        amount = _to_decimal(amount)
        pool = RewardPoolService._get_or_create_pool()
        old_balance = pool.balance

        pool.balance += amount
        pool.total_earned += amount
        pool.save()

        tx = RewardTransaction.objects.create(
            source_id=source_id,
            source_type=source_type,
            amount=amount,
            transaction_type=transaction_type,
            balance_before=old_balance,
            balance_after=pool.balance,
            description=description,
        )
        RewardPoolService._check_gift_availability()
        return tx

    @staticmethod
    @db_transaction.atomic
    def adjust_reward(*, source_id: int, source_type: str, delta: Decimal,
                      description: str = '') -> RewardTransaction | None:
        """调整奖励（里程碑金额变更时）"""
        delta = _to_decimal(delta)
        if delta == 0:
            return None

        pool = RewardPoolService._get_or_create_pool()
        old_balance = pool.balance

        pool.balance += delta
        if delta > 0:
            pool.total_earned += delta
        pool.save()

        tx_type = 'milestone_update'
        tx = RewardTransaction.objects.create(
            source_id=source_id,
            source_type=source_type,
            amount=delta,
            transaction_type=tx_type,
            balance_before=old_balance,
            balance_after=pool.balance,
            description=description,
        )
        RewardPoolService._check_gift_availability()
        return tx

    @staticmethod
    @db_transaction.atomic
    def deduct_reward(*, source_id: int, source_type: str, amount: Decimal,
                      reason: str = 'milestone_delete', description: str = '') -> RewardTransaction:
        """扣除奖励（删除已完成里程碑时）"""
        amount = _to_decimal(amount)
        pool = RewardPoolService._get_or_create_pool()
        old_balance = pool.balance

        pool.balance -= amount
        pool.total_withdrawn += amount
        pool.save()

        tx = RewardTransaction.objects.create(
            source_id=source_id,
            source_type=source_type,
            amount=-amount,
            transaction_type=reason,
            balance_before=old_balance,
            balance_after=pool.balance,
            description=description,
        )
        RewardPoolService._check_gift_availability()
        return tx

    @staticmethod
    def get_pool() -> dict:
        """奖励池概览 —— 三个数全部**从流水派生**。

        🔴 池表上的 `total_earned / total_withdrawn` 是独立累加字段，
        删流水、历史迁移、任何绕过 service 的写库都会让它与账本脱钩。
        2026-10-23 实测：字段 22,092.00 / 21,395.90，
        而流水实际正数 12,063.00、负数 11,378.00 —— 而且
        `earned - withdrawn = 696.10 ≠ 余额 685.00`，三个数字互相打架。

        流水的 `balance_before / balance_after` 从 0 起算、逐条连续
        （最早一条 before=0.00），才是唯一可信的账本 ⇒ 展示一律派生，
        两个累计字段不再作为真源（写入路径仍维护，只为兼容旧读法）。
        """
        from django.db.models import Q, Sum

        agg = RewardTransaction.objects.aggregate(
            # 冲销笔（撤销兑换）金额为正，但**不是收入** ⇒ 剔出 income、单列 refund。
            # 不剔的后果：余额还对，但「累计获得」凭空涨一笔，「累计提取」也不减。
            income=Sum('amount', filter=Q(amount__gt=0) & ~Q(transaction_type=REVERT_TYPE)),
            refund=Sum('amount', filter=Q(transaction_type=REVERT_TYPE)),
            expense=Sum('amount', filter=Q(amount__lt=0)),
        )
        income = agg['income'] or Decimal('0')
        refund = agg['refund'] or Decimal('0')
        expense = agg['expense'] or Decimal('0')
        return {
            # 恒等式仍成立：balance == total_earned - total_withdrawn
            #   收入 -（支出 - 退回）= 收入 + 支出 + 退回
            'balance': float(income + expense + refund),
            'total_earned': float(income),
            'total_withdrawn': float(-expense - refund),
        }

    @staticmethod
    def get_stats_by_source() -> dict:
        """按来源统计**收入** —— 只算正数流水。

        🔴 口径必须与 `get_pool()['total_earned']` 同源：两者都只取正数，
        所以「四个来源之和 == 累计获得」是恒等式，百分比的分母也才对得上。
        混进负数（小确幸删除扣回、快乐程度调低）会让来源合计永远比累计获得
        少一截 —— 页面看起来就是「流水明细和总数对不上」。
        """
        from django.db.models import Sum

        # 冲销笔（撤销兑换）不是收入 ⇒ 一并排除，
        # 否则「四个来源之和 == 累计获得」这条恒等式会被那笔退款撑破。
        income = RewardTransaction.objects.filter(amount__gt=0).exclude(
            transaction_type=REVERT_TYPE,
        )

        sugar_total = income.filter(
            source_type='sugar',
        ).aggregate(total=Sum('amount'))['total'] or 0

        milestone_total = income.filter(
            source_type='milestone',
        ).aggregate(total=Sum('amount'))['total'] or 0

        milestone_detail = list(
            RewardTransaction.objects
            .filter(source_type='milestone', transaction_type='milestone_complete')
            .values('source_id', 'amount', 'description', 'created_at')
            .order_by('-created_at')
        )

        goal_complete_total = income.filter(
            source_type='goal_complete',
        ).aggregate(total=Sum('amount'))['total'] or 0

        inbox_complete_total = income.filter(
            source_type='inbox_complete',
        ).aggregate(total=Sum('amount'))['total'] or 0

        return {
            'sugar': float(sugar_total),
            'milestone': float(milestone_total),
            'goal_complete': float(goal_complete_total),
            'inbox_complete': float(inbox_complete_total),
            'total': float(sugar_total + milestone_total + goal_complete_total + inbox_complete_total),
            'milestone_detail': [
                {
                    'source_id': item['source_id'],
                    'amount': float(item['amount']),
                    'description': item['description'] or '',
                    'created_at': item['created_at'].strftime('%Y-%m-%d %H:%M:%S') if item['created_at'] else '',
                }
                for item in milestone_detail
            ],
        }

    # ────────── 礼物清单 ──────────

    @staticmethod
    @db_transaction.atomic
    def exchange_gift(gift_id: int, actual_reward: Decimal | None = None) -> dict:
        """兑换礼物"""
        from django.core.exceptions import ValidationError

        gift = GiftList.objects.get(id=gift_id)

        if gift.status != 'waiting':
            raise ValidationError(f'礼物当前状态为 {gift.get_status_display()}，不可兑换')

        pool = RewardPoolService._get_or_create_pool()
        if pool.balance < gift.expected_reward:
            raise ValidationError('奖励池余额不足')

        deduct_amount = actual_reward if actual_reward else gift.expected_reward
        old_balance = pool.balance

        pool.balance -= deduct_amount
        pool.total_withdrawn += deduct_amount
        pool.save()

        gift.status = 'redeemed'
        gift.redeemed_at = datetime.now()
        if actual_reward:
            gift.actual_reward = actual_reward
        gift.save()

        tx = RewardTransaction.objects.create(
            source_id=gift.id,
            source_type='gift',
            amount=-deduct_amount,
            transaction_type='gift_exchange',
            balance_before=old_balance,
            balance_after=pool.balance,
            description=f'兑换礼物：{gift.name}',
        )

        return {
            'gift': {
                'id': gift.id,
                'name': gift.name,
                'status': gift.status,
                'redeemed_at': gift.redeemed_at.isoformat() if gift.redeemed_at else None,
                'actual_reward': float(deduct_amount),
            },
            'reward_pool_balance': float(pool.balance),
        }

    @staticmethod
    @db_transaction.atomic
    def revert_gift_exchange(gift_id: int, *, note: str = '') -> dict:
        """撤销一次礼物兑换 —— 追加一笔冲销流水，**不删原流水**。

        为什么不去删那笔 `gift_exchange`：
        流水是 append-only 的逐笔账本（`balance_before/after` 从 0 起算、每条接上一条）。
        删中间一条，它之后的每一条「交易后余额」都会整体偏掉 N 元，
        明细与顶部当前余额打架，看着像系统坏了。⇒ 用正数冲销，账本自洽、历史可查。

        退款额取该礼物**最近一笔** `gift_exchange` 的绝对值 ——
        同一礼物可能「兑换→撤销→再兑换」，每次都冲最近那笔。
        取 `abs(流水)` 而不是 `actual_reward` 字段：后者可能被单独改过
        （实测苹果电脑：流水扣 11350.90，`actual_reward` 却是 10000.00）。

        状态先回 `pending`，再交给 `_check_gift_availability()` 按当前余额定成
        `waiting`/`pending` —— 「什么余额算可兑换」只在一处判断。
        """
        from django.core.exceptions import ValidationError

        gift = GiftList.objects.get(id=gift_id)
        if gift.status != 'redeemed':
            raise ValidationError(
                f'礼物当前状态为 {gift.get_status_display()}，只有「已兑换」的才能撤销')

        last_exchange = (
            RewardTransaction.objects
            .filter(source_type='gift', source_id=gift.id,
                    transaction_type='gift_exchange')
            .order_by('-created_at')
            .first()
        )
        if not last_exchange:
            raise ValidationError(f'找不到礼物「{gift.name}」的兑换流水，无法撤销')

        refund = -last_exchange.amount          # 兑换记负数，取正
        pool = RewardPoolService._get_or_create_pool()
        old_balance = pool.balance

        pool.balance += refund
        pool.total_withdrawn -= refund
        pool.save()

        gift.status = 'pending'
        gift.redeemed_at = None
        gift.actual_reward = None
        gift.save(update_fields=['status', 'redeemed_at', 'actual_reward'])

        tx = RewardTransaction.objects.create(
            source_id=gift.id,
            source_type='gift',
            amount=refund,
            transaction_type=REVERT_TYPE,
            balance_before=old_balance,
            balance_after=pool.balance,
            description=note or f'撤销兑换：{gift.name}（冲销流水 #{last_exchange.id}）',
        )

        RewardPoolService._check_gift_availability()
        gift.refresh_from_db()

        return {
            'gift': {
                'id': gift.id,
                'name': gift.name,
                'status': gift.status,
                'status_display': gift.get_status_display(),
                'redeemed_at': None,
                'actual_reward': None,
            },
            'reverted_amount': float(refund),
            'reverted_tx_id': tx.id,
            'reward_pool_balance': float(pool.balance),
        }

    @staticmethod
    def _check_gift_availability() -> None:
        """奖励池变动后自动检查礼物可兑换状态"""
        pool = RewardPoolService._get_or_create_pool()
        gifts = GiftList.objects.filter(status__in=['pending', 'waiting'])
        for gift in gifts:
            new_status = 'waiting' if pool.balance >= gift.expected_reward else 'pending'
            if gift.status != new_status:
                gift.status = new_status
                gift.save(update_fields=['status'])

    @staticmethod
    def get_gift_stats() -> dict:
        """获取礼物统计"""
        from django.db.models import Sum

        total = GiftList.objects.count()
        pending = GiftList.objects.filter(status='pending').count()
        waiting = GiftList.objects.filter(status='waiting').count()
        redeemed = GiftList.objects.filter(status='redeemed').count()
        cancelled = GiftList.objects.filter(status='cancelled').count()

        total_expected = GiftList.objects.aggregate(
            total=Sum('expected_reward'),
        )['total'] or 0

        total_redeemed = GiftList.objects.filter(
            status__in=['redeemed'],
        ).aggregate(
            total=Sum('actual_reward'),
        )['total'] or 0

        return {
            'total': total,
            'pending': pending,
            'waiting': waiting,
            'redeemed': redeemed,
            'cancelled': cancelled,
            'total_expected': float(total_expected),
            'total_redeemed': float(total_redeemed),
        }
