"""用词：状态转换与派生值的**唯一实现**。

视图、序列化器都只调这里，不各写一份天数判断 / 状态联动。

状态约定：
- 落库三值：doubtful 存疑 / ready 待用 / active 已用
- 派生第四值：dormant 休眠 = status=ready 且 now − ready_at > DORMANT_AFTER_DAYS（不写库）
- 不变量：ready ⇒ gap 非空（没挂钩的词不可能是待用）
"""

from datetime import timedelta

from django.utils import timezone
from rest_framework.exceptions import ValidationError

from . import constants
from .models import VocabEntry


def effective_status(entry, now=None):
    """读时现算：ready 且满 14 天 ⇒ dormant；否则就是落库的 status。"""
    if entry.status != constants.STATUS_READY:
        return entry.status
    if entry.ready_at is None:
        return entry.status
    now = now or timezone.now()
    if now - entry.ready_at > timedelta(days=constants.DORMANT_AFTER_DAYS):
        return constants.EFFECTIVE_DORMANT
    return entry.status


def gap_in_ready(entries, now=None):
    """糙话派生：名下 ≥1 个 ready 且未休眠的词。"""
    now = now or timezone.now()
    return any(effective_status(e, now) == constants.STATUS_READY for e in entries)


def gap_is_complete(entries, now=None):
    """糙话派生：名下 ≥1 个词且全部 active。"""
    if not entries:
        return False
    now = now or timezone.now()
    return all(effective_status(e, now) == constants.STATUS_ACTIVE for e in entries)


def save_entry(entry):
    """统一落库字段集合：状态转换只动这几列。"""
    entry.save(update_fields=[
        'gap', 'status', 'ready_at', 'used_at', 'term', 'reading', 'example',
        'source', 'quote', 'updated_at',
    ])
    return entry


def hook_entry(entry, gap, now=None):
    """把词挂到糙话下：doubtful → ready 写 ready_at；已 ready 改挂别句**不重置** ready_at。"""
    now = now or timezone.now()
    entry.gap = gap
    if entry.status == constants.STATUS_DOUBTFUL:
        entry.status = constants.STATUS_READY
        entry.ready_at = now
    return entry


def unhook_entry(entry):
    """解除挂钩：ready（含休眠）→ doubtful 清 ready_at；active 保持 active。"""
    entry.gap = None
    if entry.status == constants.STATUS_READY:
        entry.status = constants.STATUS_DOUBTFUL
        entry.ready_at = None
    return entry


def on_gap_delete(entries):
    """删糙话：名下词一个不删，退回「没挂钩」（原 ready→doubtful，active 不变）。"""
    for entry in entries:
        unhook_entry(entry)
        save_entry(entry)


def mark_used(entry, now=None):
    """用过了：非 active → active 写 used_at；已 active 幂等、不动 used_at。"""
    if entry.status == constants.STATUS_ACTIVE:
        return entry
    entry.status = constants.STATUS_ACTIVE
    entry.used_at = now or timezone.now()
    return entry


def activate(entry, now=None):
    """存疑 → 待用（须已挂钩；已待用幂等）。"""
    if not entry.gap_id:
        raise ValidationError({'detail': '先给它挂个糙话，才能进待用清单'})
    if entry.status == constants.STATUS_ACTIVE:
        raise ValidationError({'detail': '这个词已经用过了'})
    if entry.status == constants.STATUS_READY:
        return entry
    entry.status = constants.STATUS_READY
    entry.ready_at = now or timezone.now()
    return entry


def requeue(entry, now=None):
    """放回待用：active → ready（须已挂钩）；清 used_at，重算 ready_at。"""
    if not entry.gap_id:
        raise ValidationError({'detail': '先给它挂个糙话，才能放回待用'})
    if entry.status != constants.STATUS_ACTIVE:
        raise ValidationError({'detail': '只有已用的词才能放回待用'})
    entry.status = constants.STATUS_READY
    entry.ready_at = now or timezone.now()
    entry.used_at = None
    return entry


def reactivate(entry, now=None):
    """重新放回待用：仅休眠（ready 超 14 天）→ ready，ready_at 重置为现在。"""
    now = now or timezone.now()
    if effective_status(entry, now) != constants.EFFECTIVE_DORMANT:
        raise ValidationError({'detail': '只有休眠的词才能重新放回待用'})
    entry.ready_at = now
    return entry


def unsure(entry, now=None):
    """放回存疑：ready（含休眠）→ doubtful，**保留 gap**，清 ready_at。"""
    if effective_status(entry, now) not in (constants.STATUS_READY, constants.EFFECTIVE_DORMANT):
        raise ValidationError({'detail': '只有待用中的词才能放回存疑'})
    entry.status = constants.STATUS_DOUBTFUL
    entry.ready_at = None
    return entry


def unmark_used(entry, now=None):
    """放回收藏：仅收录词（无糙话）的 active → doubtful，清 `used_at`。

    有糙话的已用词走 `requeue`（放回待用）；非 active 不行。
    """
    if entry.gap_id:
        raise ValidationError({'detail': '它挂在糙话下，放回请用「放回待用」'})
    if entry.status != constants.STATUS_ACTIVE:
        raise ValidationError({'detail': '只有已用的词才能放回收藏'})
    entry.status = constants.STATUS_DOUBTFUL
    entry.used_at = None
    return entry


def duplicate_term_exists(gap, term, exclude_pk=None):
    """同一句糙话下不重复挂同一个词（跨糙话可各挂一条）。"""
    if gap is None or not term:
        return False
    queryset = VocabEntry.objects.filter(gap=gap, term__iexact=term)
    if exclude_pk is not None:
        queryset = queryset.exclude(pk=exclude_pk)
    return queryset.exists()
