"""数字资产 —— 服务层。

口径只在这里出现一次：
- 继承判决在**这里算**，不落库（`verdict` 只存自己判的）
- 「已清理」从 `DamsAction` 反推，不存布尔
- 盲区 = 容量 − **覆盖集**（没有已登记祖先的那些路径）的递归大小（父目录已含子目录，全表求和会重复算）
- 备份风险 = 主介质里「极重要」且（无副本 或 副本落后）的目录，见 `backup_tracking()`
"""

from __future__ import annotations

import copy
from bisect import bisect_left
from collections import defaultdict
from datetime import date
from pathlib import Path

from django.conf import settings
from django.db import transaction
from django.db.models import Max, Q, Sum
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from .constants import (
    IMPORTANCE_CRITICAL,
    IMPORTANCE_NONE,
    IMPORTANCE_NORMAL,
    KIND_CHOICES,
    MANIFEST_SCHEMA,
    SCAN_GUIDES,
    VERDICT_CHOICES,
    VERDICT_DEFER,
    VERDICT_KEEP,
    VERDICT_PURGE,
    VERDICT_QUESTIONS,
    VERDICT_UNJUDGED,
)
from .models import DamsAction, DamsImportBatch, DamsMedia, DamsResource

VERDICT_VALUES = {value for value, _ in VERDICT_CHOICES}
IMPORTANCE_VALUES = {IMPORTANCE_CRITICAL, IMPORTANCE_NORMAL, IMPORTANCE_NONE}


class DamsError(Exception):
    """业务规则的违规，视图层转 400。"""


class KeptDescendantsError(DamsError):
    """要清的这个目录下面，有自己判过「留」的东西。"""

    def __init__(self, resources):
        self.resources = resources
        count = len(resources)
        super().__init__(f'下面有 {count} 项你判过要留')


class DuplicatePathError(DamsError):
    """同一块介质上已经有这个相对路径。视图层转 409。

    不靠数据库唯一约束兜底：撞约束是 500，而这里要的是一句人话。
    """


def _key(text: str) -> str:
    return (text or '').strip().lower()


def root_prefix(root_label: str) -> str:
    """清单的盘标签 → `rel_path` 前缀：`E:` → `E:/`，空标签 → `''`（不加前缀）。

    🔴 为什么盘要进 `rel_path`：一块介质（旧电脑）上有多块盘，`rel_path` 各自相对盘根，
       于是 `E:\\影视` 和 `D:\\影视` 会撞成同一条记录 —— 后导入的把先导入的静默覆盖。
       更糟的是 diff 会拿「C 盘清单」去比「E 盘的全部记录」，把 E 盘整批标成「已消失」。

    盘标签由扫描器给（`root_label`），人不用记；手工登记时自己写在最前面。
    """
    label = (root_label or '').strip().strip('/\\')
    return f'{label}/' if label else ''


def import_scope(payload) -> str:
    """这份清单**覆盖**的路径前缀 = 盘 + 扫描根子路径。

    🔴 只比这一段的旧记录。扫子目录时若拿整个盘去比（`E:/`），
       盘上其余部分会整批进 `removed` 并被标成「清单里不再出现」——
       数据好好在盘上，台账说它没了。先扫整盘、后扫子目录是最容易撞上的顺序。

    `E:/`（扫整盘）｜`E:/003-成果库/`（只扫了这个子目录）｜`''`（老清单，不划分）。
    """
    prefix = root_prefix(payload.get('root_label'))
    sub = normalize_rel_path(payload.get('root_subpath'))
    return f'{prefix}{sub}/' if sub else prefix


def normalize_rel_path(raw: str) -> str:
    """把用户/清单写的路径归一成 `a/b/c`。

    统一处理三件事：反斜杠转正斜杠、去掉首尾斜杠、盘符转大写。
    归一放在一处 —— 导入与手工登记各写一遍，迟早一处忘掉 `\\`。
    """
    text = (raw or '').strip().replace('\\', '/')
    if len(text) >= 2 and text[1] == ':':
        text = text[0].upper() + text[1:]
    return text.strip('/')


def _to_date(value):
    """清单里的 `mtime` 是 `2026-11-01T10:00:00`（扫描机本地时间，无时区）。

    只取日期：台账关心的是「哪一天动过」，精确到秒没有判决意义，
    而且带时区换算会在跨时区机器之间差一天。
    """
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


# ══════════════════════════════════════════════════════════════════
# 判决继承
# ══════════════════════════════════════════════════════════════════


def effective_map(resources) -> dict[int, str]:
    """算出每条资源的「实际生效判决」。

    自己有判决用它；否则取最近祖先的判决；都没有就是 unjudged。
    返回 {resource_id: verdict}，**不落库**。
    """
    by_path = {r.rel_path: r for r in resources}
    cache: dict[int, str] = {}

    def resolve(resource) -> str:
        if resource.id in cache:
            return cache[resource.id]
        if resource.verdict != VERDICT_UNJUDGED:
            cache[resource.id] = resource.verdict
            return resource.verdict
        parts = resource.rel_path.split('/')
        for cut in range(len(parts) - 1, 0, -1):
            ancestor = by_path.get('/'.join(parts[:cut]))
            if ancestor is not None and ancestor.verdict != VERDICT_UNJUDGED:
                cache[resource.id] = ancestor.verdict
                return ancestor.verdict
        cache[resource.id] = VERDICT_UNJUDGED
        return VERDICT_UNJUDGED

    for item in resources:
        resolve(item)
    return cache


def kept_descendants(resource):
    """`resource` 下面，**自己判了 keep** 的后代（继承来的不算，那些跟着父级走）。"""
    return list(
        DamsResource.objects
        .filter(media_id=resource.media_id, rel_path__startswith=f'{resource.rel_path}/')
        .filter(verdict=VERDICT_KEEP)
        .order_by('rel_path')
        .only('id', 'rel_path', 'title_key', 'size_mb')
    )


# ══════════════════════════════════════════════════════════════════
# 判决 / 动作
# ══════════════════════════════════════════════════════════════════


@transaction.atomic
def decide(resource, *, verdict, reason='', review_on=None, title_key=None, force=False):
    """给一条资源下判决。

    三条硬规则：
    ① `defer` 必须给 `review_on` —— 没有复查日的待定等于永远留着；
    ② 除了 `unjudged`，判决必须可搜（`title_key` 非空），否则 purge 记录等于不存在；
    ③ 判 `purge` 时，若后代里有自己判 `keep` 的，拦下来（除非 `force`）——
       没有这一条，"清整个目录"会把你判过要留的东西一起删掉。
    """
    if verdict not in VERDICT_VALUES:
        raise DamsError(f'未知判决：{verdict}')
    if verdict == VERDICT_UNJUDGED:
        raise DamsError('不能用接口把判决改回「未判」')

    key = _key(title_key if title_key is not None else resource.title_key)
    if not key:
        raise DamsError('必须填归一化名（title_key）—— 查重只靠它')

    if verdict == VERDICT_DEFER and not review_on:
        raise DamsError('「待定」必须给复查日，否则等于永远留着')

    if verdict == VERDICT_PURGE and not force:
        blocked = kept_descendants(resource)
        if blocked:
            raise KeptDescendantsError(blocked)

    old = resource.verdict
    resource.title_key = key
    resource.verdict = verdict
    resource.verdict_reason = (reason or '').strip()[:300]
    resource.decided_on = timezone.localdate()
    resource.review_on = review_on if verdict == VERDICT_DEFER else None
    resource.save(update_fields=[
        'title_key', 'verdict', 'verdict_reason', 'decided_on', 'review_on', 'updated_at',
    ])

    # 「当初判清、现在又要了」是一次改判，不是普通判决 —— 档案要能读出这个转折
    if old == VERDICT_PURGE and verdict == VERDICT_KEEP:
        DamsAction.objects.create(
            resource=resource, action='reacquire',
            note=(f'原判 {old} → 改回 keep。{resource.verdict_reason}'[:300]),
        )
    else:
        DamsAction.objects.create(
            resource=resource, action='decide',
            note=f'{old} → {verdict}。{resource.verdict_reason}'[:300],
        )
    return resource


@transaction.atomic
def mark_purged(resource, *, freed_mb=None, note=''):
    """真的删了之后记一笔。**不删资源行** —— 删了就再也查不到「我清过什么」。"""
    freed = resource.size_mb if freed_mb is None else freed_mb
    action = DamsAction.objects.create(
        resource=resource, action='purge', freed_mb=freed,
        file_count=resource.file_count, size_mb=resource.size_mb,
        note=(note or '')[:300],
    )
    if resource.verdict != VERDICT_PURGE:
        # 动作与判决不一致时，以动作为准回写判决：真删了，它就是 purge
        resource.verdict = VERDICT_PURGE
        resource.decided_on = timezone.localdate()
        resource.save(update_fields=['verdict', 'decided_on', 'updated_at'])
    return action


def mark_vanished(resource, note='', batch=None):
    """清单里不再出现。

    `file_count` / `size_mb` 存**当时的快照**，不留给前端去读资源行：
    路径若在下次导入时又出现，资源行会被重扫覆盖，历史流水跟着变。

    🔴 这里只管写，不管该不该写 —— 「同一段消失只记一次」的判断在
    `import_manifest()` 里做（要批量预取才不 N+1）。单独调用本函数
    （比如补录一次人工确认的消失）应当真的写进去。
    """
    return DamsAction.objects.create(
        resource=resource, action='vanished', batch=batch,
        file_count=resource.file_count, size_mb=resource.size_mb,
        note=(note or '')[:300],
    )


# ══════════════════════════════════════════════════════════════════
# 台账记录删除（不是清磁盘，也不是判决）
# ══════════════════════════════════════════════════════════════════

# 这些动作是人做的；`scan` / `vanished` 是系统推断的，不代表任何结论。
# 区分它们是为了让「导错了清单」还有救：错误导入再导一次正确清单时，
# 旧路径会被自动记 `vanished` —— 若连它都拦，错误记录就永远删不掉了。
HUMAN_ACTIONS = ('decide', 'purge', 'restore', 'copy', 'archive', 'reacquire')


class HasJudgedError(DamsError):
    """要删的东西里有人判过 / 有人的动作。视图层转 409 并列出它们。"""

    def __init__(self, resources):
        self.resources = resources
        super().__init__(f'其中 {len(resources)} 条已经判过，不能删')


def _subtree_q(roots):
    """选中的行 + 它们的全部后代。

    🔴 删父不删子 ⇒ 台账里剩下无父的孤儿，树会合成一个「缺本层」节点，
       数据看着还在但没人认领。所以删除范围只能是整棵子树。
    """
    q = Q()
    for item in roots:
        q |= Q(id=item.id)
        q |= Q(media_id=item.media_id, rel_path__startswith=f'{item.rel_path}/')
    return q


@transaction.atomic
def delete_resources(ids, *, dry_run=False):
    """删掉台账里的记录 —— **不动磁盘，也不是判决**。

    为什么必须有这条：判决是「这个东西要不要留」，而记录本身可能一开始就是错的
    （导错清单、旧脚本产物、重复导入）。没有删除口，一次错误导入就永久污染台账。

    与 `mark_purged` 的分工：清完东西记事用 `mark_purged`（不删行，留痕）；
    记录本身错了才用这里。判过的一律不删 —— 判过就是历史，删了就查不到。
    """
    ids = [int(i) for i in (ids or [])]
    if not ids:
        raise DamsError('没有指定要删的记录')

    roots = list(DamsResource.objects.filter(id__in=ids))
    if len(roots) != len(set(ids)):
        raise DamsError('有记录不存在（可能已经被删了），刷新后再试')

    targets = list(
        DamsResource.objects.filter(_subtree_q(roots))
        .select_related('media')
        .order_by('rel_path')
    )
    target_ids = [item.id for item in targets]

    human_action_ids = set(
        DamsAction.objects
        .filter(resource_id__in=target_ids, action__in=HUMAN_ACTIONS)
        .values_list('resource_id', flat=True)
    )
    blocked = [
        item for item in targets
        if item.verdict != VERDICT_UNJUDGED or item.id in human_action_ids
    ]

    def brief(item):
        return {
            'id': item.id,
            'rel_path': item.rel_path,
            'verdict': item.verdict,
            'size_mb': item.size_mb,
        }

    report = {
        'dry_run': dry_run,
        'roots': [brief(item) for item in roots],
        # 只列多出来的下级，前端用来劝「会连带删掉 N 条」
        'descendants': [brief(item) for item in targets if item.id not in set(ids)],
        'blocked': [brief(item) for item in blocked],
        'deleted': 0,
    }
    if dry_run or blocked:
        return report

    # 🔴 `DamsAction.resource` 是 PROTECT：哪怕只有一条系统写的 `vanished`，
    #    资源行也删不掉（抛 ProtectedError = 500）。系统动作随记录一起消失，
    #    人为动作在上面已经拦住了，不会走到这里。
    DamsAction.objects.filter(
        resource_id__in=target_ids, action__in=('scan', 'vanished'),
    ).delete()
    DamsResource.objects.filter(id__in=target_ids).delete()
    report['deleted'] = len(target_ids)
    return report


# ══════════════════════════════════════════════════════════════════
# 清单导入与快照 diff
# ══════════════════════════════════════════════════════════════════


@transaction.atomic
def validate_manifest(payload) -> list:
    """清单格式的**唯一**校验：命令行与页面上传都先走这里。

    返回 `entries`。格式不对抛 `DamsError`（视图转 400，命令行转 `CommandError`）。
    """
    if not isinstance(payload, dict):
        raise DamsError('清单得是一个 JSON 对象')
    if payload.get('schema') != MANIFEST_SCHEMA:
        raise DamsError(
            f'清单格式不对：期望 {MANIFEST_SCHEMA}，实际 {payload.get("schema")!r}'
        )
    entries = payload.get('entries')
    if not isinstance(entries, list):
        raise DamsError('清单里没有 entries 数组')
    return entries


# ── 导入对账：条数 / 文件数 / 大小 ────────────────────────────────
#
# 条数与文件数是两件事，不能互相顶替：一条目录可能是 5000 个文件。
# 这里算的数进 `DamsImportBatch`，前端「导入对账」只读它，不自己再算一遍。


def _sum_or_none(values):
    """全都有值才求和，缺一个就返回 `None`。

    🔴 不做「有多少加多少」：少算出来的数看起来完全正常
       （「这次少了 3 个文件」），却是从 800 里漏了 797 个。
       0 表示「确实没有」，`None` 表示「算不出来」，两者不能混。
    """
    values = list(values)
    if not values:
        return 0
    if any(v is None for v in values):
        return None
    return sum(values)


def covering_rows(rows):
    """只留「没有祖先也在这批里」的条目，用于按文件数/大小求和。

    🔴 父目录的 `file_count` / `size_mb` 本来就含子目录。扫子目录时清单里
       **同时**有根目录和它的整棵子树（`照片`、`照片/2024`、
       `照片/2024/.`），全加一遍会虚高几倍 —— 这正是「15 万文件」那个
       错数的来源。
    """
    paths = {rel for rel, _files, _mb in rows}
    kept = []
    for rel, files, mb in rows:
        segments = rel.split('/')
        if any('/'.join(segments[:i]) in paths for i in range(1, len(segments))):
            continue        # 已被某个祖先条目覆盖，不重复计
        kept.append((rel, files, mb))
    return kept


def _known_inside(rel, sorted_keys, existing):
    """这一条新增路径里，有多少文件在导入前**已经登记过**。

    场景：先扫 `D:\\照片`，之后扫整盘 ⇒ `D:\\照片` 本身成了「新增」，
    但它的 `file_count` 含着一堆早就在册的子目录。不扣掉，
    「这次新增 5000 个文件」会让人以为盘上凭空多了 5000 个文件。
    """
    inner = []
    i = bisect_left(sorted_keys, rel + '/')
    while i < len(sorted_keys) and sorted_keys[i].startswith(rel + '/'):
        inner.append(sorted_keys[i])
        i += 1
    if not inner:
        return 0, 0.0
    covered = covering_rows([
        (key, existing[key].file_count, existing[key].size_mb) for key in inner
    ])
    return (
        _sum_or_none(f for _r, f, _m in covered),
        _sum_or_none(m for _r, _f, m in covered),
    )


def _to_datetime(value):
    """清单里的 `scanned_at` 是扫描机本地时间、不带时区。

    按本地时区补齐再存：`USE_TZ=True` 下把裸时间当 UTC 存，跨零点的记录
    日期会差一天，而这正是「这台机器哪次扫的」唯一凭据。
    """
    if not value:
        return None
    parsed = parse_datetime(str(value))
    if parsed is None:
        return None
    if timezone.is_naive(parsed):
        parsed = timezone.make_aware(parsed)
    return parsed


def import_manifest(media: DamsMedia, payload: dict, *, dry_run=False):
    """把一份清单导进台账，并与上一份快照比。

    返回报告：added / updated / unchanged / removed / reappeared / collided。
    - `added`：新路径 ⇒ 落 `unjudged`，进待判决队列
    - `removed`：上次有、这次没有 ⇒ 记 `vanished`（**不改判决**）
    - `resurfaced`：这次在，但那条记过清理动作 ⇒ 报警「这个你清过」
      （资源行从不删除，所以「删了又下回来」和「根本没删干净」都从这里出）
    - `similar`：新路径的名字跟某条清过的 `title_key` 互相包含 ⇒ 弱提示，不是断言
    """
    entries = validate_manifest(payload)
    scanned_on = timezone.localdate()
    prefix = root_prefix(payload.get('root_label'))
    scope = import_scope(payload)
    # 🔴 只比**这份清单覆盖的那一段**：一块介质上有多块盘（前缀不同），
    #    一次扫描也可能只看了某个子目录。拿全介质去比，别处会被整批标成「清单里不再出现」。
    existing = {
        r.rel_path: r for r in DamsResource.objects.filter(
            media=media, rel_path__startswith=scope,
        )
    }
    purged_rel = set(
        DamsAction.objects
        .filter(
            resource__media=media,
            resource__rel_path__startswith=scope,
            action='purge',
        )
        .values_list('resource__rel_path', flat=True)
    )
    purged_keys = [
        k for k in DamsAction.objects
        .filter(resource__media=media, action='purge')
        .values_list('resource__title_key', flat=True).distinct()
        if k
    ]

    added, updated, unchanged, resurfaced, similar = [], [], [], [], []
    seen_paths = set()
    # 对账明细：(rel_path, 文件数, MB)。同一个 rel 只留一条 —— 清单若有重复条目，
    # 列表里重复无所谓，求和重复就是「新增 2 条」实际 1 条。
    added_detail: dict[str, tuple] = {}
    # 目录内变化：rel → (rel, 上次文件数, 上次MB, 本次文件数, 本次MB)
    changed_raw: dict[str, tuple] = {}
    sorted_keys = sorted(existing)

    for row in entries:
        raw_rel = normalize_rel_path(row.get('rel_path'))
        if not raw_rel:
            continue
        rel = prefix + raw_rel
        seen_paths.add(rel)
        resource = existing.get(rel)
        if resource is None:
            files, size = row.get('file_count'), row.get('size_mb')
            # 扣掉这条路径里「导入前就已登记」的下级，否则父目录会把
            # 早就在册的子目录再算一次（先扫子目录、后扫整盘时必现）。
            known_files, known_mb = _known_inside(rel, sorted_keys, existing)
            if files is not None and known_files is not None:
                files = max(files - known_files, 0)
            if size is not None and known_mb is not None:
                size = max(round(size - known_mb, 2), 0.0)
            item = DamsResource(
                media=media,
                rel_path=rel,
                kind=row.get('kind') or 'dir',
                size_mb=row.get('size_mb'),
                own_size_mb=row.get('own_size_mb'),
                file_count=row.get('file_count'),
                last_modified_on=_to_date(row.get('mtime')),
                last_scanned=scanned_on,
                first_seen=scanned_on,
            )
            if not dry_run:
                item.save()
            added.append(rel)
            added_detail.setdefault(rel, (rel, files, size))
            if rel in purged_rel:
                resurfaced.append(rel)
            elif len(similar) < 20:
                # 目录名不可靠，所以这只是「名字像」的提示；判不判回留还是人来定
                base = rel.rsplit('/', 1)[-1].lower()
                if len(base) >= 2:
                    for key in purged_keys:
                        if key in base or base in key:
                            similar.append({'rel_path': rel, 'title_key': key})
                            break
            continue

        # 🔴 先存上一次的数：下面一覆盖，db 里就再也查不到「这次到底变了多少」
        prev_counts = (resource.file_count, resource.size_mb)
        before = (
            resource.size_mb, resource.own_size_mb,
            resource.file_count, resource.last_modified_on,
        )
        resource.size_mb = row.get('size_mb')
        resource.own_size_mb = row.get('own_size_mb')
        resource.file_count = row.get('file_count')
        resource.last_modified_on = _to_date(row.get('mtime'))
        resource.last_scanned = scanned_on
        after = (
            resource.size_mb, resource.own_size_mb,
            resource.file_count, resource.last_modified_on,
        )
        if before != after:
            updated.append(rel)
            changed_raw[rel] = (
                rel, prev_counts[0], prev_counts[1],
                resource.file_count, resource.size_mb,
            )
        else:
            unchanged.append(rel)
        if not dry_run:
            resource.save(update_fields=[
                'size_mb', 'own_size_mb', 'file_count', 'last_modified_on',
                'last_scanned', 'updated_at',
            ])
        if rel in purged_rel:
            resurfaced.append(rel)

    # 🔴 「仍不在」≠「这次消失」。资源行不会因为消失而删除，所以只要它一直不回来，
    #    每次导入都会重新落进 removed —— 不去重就是一条路径消失一次、流水里出现 N 次
    #    （实测：同一天导两次，17 个路径各记两条，页面上并排两行一模一样）。
    #    判据用 `last_scanned`（最后一次被清单扫到的日子）与上一次 vanished 的发生日比：
    #    前者不晚于后者 ⇒ 自上次记完就没再出现过 ⇒ 这次没有新信息。
    #    粒度是「天」：同一天里「消失 → 回来 → 再消失」会被当成重复、少记一条，
    #    代价只是流水少一行（vanished 不计入腾出、不参与任何合计），可以接受。
    removed_all = [rel for rel in existing if rel not in seen_paths]
    last_gone = {
        row['resource_id']: row['last']
        for row in DamsAction.objects
        .filter(
            resource_id__in=[existing[rel].id for rel in removed_all],
            action='vanished',
        )
        .values('resource_id')
        .annotate(last=Max('acted_on'))
    }
    removed, repeat_gone = [], []
    for rel in removed_all:
        res = existing[rel]
        last = last_gone.get(res.id)
        if last and res.last_scanned and res.last_scanned <= last:
            repeat_gone.append(rel)
        else:
            removed.append(rel)

    removed_detail = [
        (rel, existing[rel].file_count, existing[rel].size_mb) for rel in removed
    ]

    # 🔴 「不再出现」分两类（作用于 removed_all = 清单里所有消失的路径，含上次已记过的）：
    #   · 未判且无人类动作、子树里也没有判过/动作/仍在清单的 → 自动删台账行
    #     （连带子树 + 系统动作）。磁盘已删、台账未判 = 纯垃圾，留着只会污染
    #     浏览列表（用户 2026-11-30 反馈：删掉的目录还躺在浏览页里）。
    #   · 判过 / 有人类动作 / 子树里藏着上面那些 → 保留台账行，浏览页标「已不在」。
    #     判过是历史，删了就查不到「我判过什么」；子树有判过的，删父会连带删判过的子。
    removed_res = [existing[rel] for rel in removed_all]
    human_ids = set(
        DamsAction.objects
        .filter(resource_id__in=[r.id for r in removed_res], action__in=HUMAN_ACTIONS)
        .values_list('resource_id', flat=True)
    )
    keep_paths = {
        r.rel_path for r in removed_res
        if r.verdict != VERDICT_UNJUDGED or r.id in human_ids
    }
    sorted_seen = sorted(seen_paths)
    auto_delete, keep_mark = [], []
    for r in removed_res:
        base = r.rel_path + '/'
        # 🔴 空 label 老清单（scope=''）范围不明确：existing 是全介质，
        #    别的盘的记录也会被算成「不再出现」。这种「不再出现」不可靠，
        #    只标记、不自动删（旧行为），否则老清单一导入就把带盘前缀的目录删光。
        if not scope:
            keep_mark.append(r)
        elif r.rel_path in keep_paths:
            keep_mark.append(r)
        elif any(k.startswith(base) for k in keep_paths):
            keep_mark.append(r)          # 删它会连带删判过的子
        else:
            # 「父消失、子还在清单」= 清单不自洽；删父会连带删还在的子，保守保留
            i = bisect_left(sorted_seen, base)
            if i < len(sorted_seen) and sorted_seen[i].startswith(base):
                keep_mark.append(r)
            else:
                auto_delete.append(r)

    # 求和只在「覆盖集」上做：父目录已含子目录，父子都加会虚高几倍。
    added_covered = covering_rows(list(added_detail.values()))
    removed_covered = covering_rows(removed_detail)
    added_files = _sum_or_none(f for _r, f, _m in added_covered)
    added_mb = _sum_or_none(m for _r, _f, m in added_covered)
    removed_files = _sum_or_none(f for _r, f, _m in removed_covered)
    removed_mb = _sum_or_none(m for _r, _f, m in removed_covered)

    # ── 目录内增减（v3.67.0）──────────────────────────────────
    # 🔴 只算「路径还在、里面的数变了」那部分，并且必须扣掉落在它下面的
    #    「整条新增 / 整条消失」：父目录的 file_count 已含子目录，不扣就会
    #    与上面两栏重复记同一批文件 —— 目录被整个删掉时，父目录也会跟着降。
    added_cover = {rel: (f, m) for rel, f, m in added_covered}
    removed_cover = {rel: (f, m) for rel, f, m in removed_covered}

    def _under(path_map, rel):
        """这条路径下面（不含自己）的整条新增/消失合计。"""
        base = rel if rel.endswith('/') else rel + '/'
        files, mbs = [], []
        for child, (f, m) in path_map.items():
            if child.startswith(base):
                files.append(f)
                mbs.append(m)
        return _sum_or_none(files), _sum_or_none(mbs)

    grown_parts, shrunk_parts = [], []
    grown_mb_parts, shrunk_mb_parts = [], []
    unknown_f = unknown_m = False
    changed_rows = []
    for rel in (p for p, _f, _m in covering_rows([(r, 0, 0) for r in updated])):
        _rel, prev_f, prev_m, now_f, now_m = changed_raw[rel]
        add_f, add_m = _under(added_cover, rel)
        rem_f, rem_m = _under(removed_cover, rel)
        delta_f = None if (prev_f is None or now_f is None) else now_f - prev_f
        delta_m = None if (prev_m is None or now_m is None) else round(now_m - prev_m, 2)
        # 还原：本次 − 上次 − 其下整条新增 + 其下整条消失 = 就地增删
        pure_f = None if (delta_f is None or add_f is None or rem_f is None) else delta_f + rem_f - add_f
        pure_m = None if (delta_m is None or add_m is None or rem_m is None) else round(delta_m + rem_m - add_m, 2)
        # 🔴 一条算不出 ⇒ 合计算不出（`_sum_or_none` 的老教训）：只把算得出来的
        #    加起来会给出一个看着完全合理的「少了 3 个文件」，而实际差了三个数量级
        if pure_f is None:
            unknown_f = True
        elif pure_f > 0:
            grown_parts.append(pure_f)
        elif pure_f < 0:
            shrunk_parts.append(-pure_f)
        if pure_m is None:
            unknown_m = True
        elif pure_m > 0:
            grown_mb_parts.append(pure_m)
        elif pure_m < 0:
            shrunk_mb_parts.append(-pure_m)
        changed_rows.append({
            'rel_path': rel,
            'before_files': prev_f,
            'after_files': now_f,
            'delta_files': pure_f,
            'before_mb': prev_m,
            'after_mb': now_m,
            'delta_mb': pure_m,
        })
    changed_rows.sort(
        key=lambda r: (r['delta_files'] is None, -abs(r['delta_files'] or 0)),
    )

    # ── 净变化：三条成因相加 ───────────────────────────────────
    # 🔴 不用「新增 − 不再出现」也不单看顶层目录的差：
    #    · 前者对「目录还在、里面删了一半文件」恒等于 0 —— 2026-11-24 用户
    #      在页面上看到的就是这个假 0；
    #    · 后者要求父目录的 file_count 一定跟着子目录变，清单不够自洽时
    #      （只报了父目录、没报子目录）会把消失的 50 个文件吞掉。
    #    三个成因都已经是「互斥且覆盖」的，直接相加才是既不多算也不漏算的口径。
    if None in (added_files, removed_files) or unknown_f:
        net_files = None
    else:
        net_files = added_files - removed_files + sum(grown_parts) - sum(shrunk_parts)
    net_mb = None if (unknown_m or added_mb is None or removed_mb is None) else round(
        float(added_mb) - float(removed_mb)
        + sum(grown_mb_parts) - sum(shrunk_mb_parts),
        1,
    )

    batch_fields = {
        'entry_count': len(entries),
        'added_items': len(added_detail),
        'added_files': added_files,
        'added_mb': None if added_mb is None else round(float(added_mb), 1),
        'removed_items': len(removed),
        'removed_files': removed_files,
        'removed_mb': None if removed_mb is None else round(float(removed_mb), 1),
        'changed_items': len(updated),
        'unchanged_items': len(unchanged),
        'net_files': net_files,
        'net_mb': None if net_mb is None else round(float(net_mb), 1),
        'shrunk_files': None if unknown_f else sum(shrunk_parts),
        'shrunk_mb': None if unknown_m else round(sum(shrunk_mb_parts), 1),
        'grown_files': None if unknown_f else sum(grown_parts),
        'grown_mb': None if unknown_m else round(sum(grown_mb_parts), 1),
        'changed_rows': changed_rows[:200],
    }
    stats = {
        **batch_fields,
        # 只在预览里给：便于人核对「三条成因加起来等于净变化」
        'shrunk_rows': len(shrunk_parts),
        'grown_rows': len(grown_parts),
    }

    batch = None
    if not dry_run:
        batch = DamsImportBatch.objects.create(
            media=media,
            root_label=payload.get('root_label') or '',
            prefix=prefix,
            scope=scope,
            scanned_at=_to_datetime(payload.get('scanned_at')),
            **batch_fields,
        )
        # 未判的消失目录：直接删台账行（连带子树 + 系统动作），浏览列表随之干净
        if auto_delete:
            delete_resources([r.id for r in auto_delete])
        # 判过 / 有动作 / 子树有判过的：保留，这次「新消失」的补记 vanished
        removed_set = set(removed)
        for r in keep_mark:
            if r.rel_path in removed_set:
                mark_vanished(
                    r,
                    note='本次导入时清单里不再出现（系统外删除、改名或移走）',
                    batch=batch,
                )
        media.last_scanned_at = scanned_on
        media.save(update_fields=['last_scanned_at', 'updated_at'])

    return {
        'media': media.name,
        'root_label': payload.get('root_label') or '',
        'prefix': prefix,
        'scope': scope,
        'scanned_at': payload.get('scanned_at'),
        'entry_count': len(entries),
        'added': added,
        'updated': updated,
        'unchanged': len(unchanged),
        'removed': removed,
        # 仍然不在、但上次已经记过的条数。单独给出来，不是给前端算数用，
        # 是为了让「这次消失 0 条」看起来不像「什么都没发生」。
        'removed_repeat': len(repeat_gone),
        # 这次会自动从台账删掉的消失目录（未判 + 子树干净）；预览里要摆给人看
        'auto_deleted': [r.rel_path for r in auto_delete],
        # 保留并标「已不在」的（判过 / 有动作 / 子树有判过 / 清单不自洽）
        'vanished_kept': [r.rel_path for r in keep_mark],
        'resurfaced': list(dict.fromkeys(resurfaced)),
        'similar': similar,
        'stats': stats,
        'batch': batch.id if batch else None,
        'dry_run': dry_run,
    }


def batch_items(batch, *, limit=200):
    """一个批次里「不再出现」的明细。

    只列 `vanished`：新增的路径已经在台账树里（对应「浏览」页），
    消失的路径除此之外没有任何入口 —— 想复核「到底是哪几条没了」只能看这里。
    """
    queryset = DamsAction.objects.filter(
        batch=batch, action='vanished',
    ).select_related('resource')
    total = queryset.count()
    rows = [
        {
            'rel_path': action.resource.rel_path,
            'file_count': action.file_count,
            'size_mb': action.size_mb,
        }
        for action in queryset.order_by('-size_mb', 'resource__rel_path')[:limit]
    ]
    return {'total': total, 'limit': limit, 'rows': rows}


def batch_changed(batch, *, limit=200):
    """一个批次里「路径还在、里面的数变了」的明细。

    🔴 明细必须是**导入那一刻的快照**：资源行会被下次重扫覆盖，事后没有
       第二个来源能还原「这次到底变了多少」。所以它在导入时就落进
       `DamsImportBatch.changed_rows`，这里只做截断，不再回表算。
    """
    rows = list(batch.changed_rows or [])
    return {'total': len(rows), 'limit': limit, 'rows': rows[:limit]}


def scan_guide(mode: str) -> dict:
    """某种取数方式的「下一步」：做什么、跑什么命令。

    文案与命令模板都在 `constants.SCAN_GUIDES` —— 前端只做 `{root}` 占位替换，
    不自己拼参数（拼了就是第二把尺子，改了 `--max-depth` 两边不同步）。
    """
    guide = SCAN_GUIDES.get(mode)
    if guide is None:
        raise DamsError(f'未知的取数方式 {mode!r}')
    # deepcopy：direct 与 export 共用同一份 variants，谁改都不该串到另一个
    return {'mode': mode, **copy.deepcopy(guide)}


def scan_script_path() -> Path:
    """扫描脚本的真源：仓库根目录下的 `scripts/dams_scan.py`。

    🔴 页面直接给下载，而不是「自己去项目里找」：要扫的那台机器上往往根本没有
       这个仓库（旧电脑只装了 Python）。2026-11-22 真机截图就是这么栽的 ——
       `python scripts\\dams_scan.py` → `can't open file ... No such file`。
    🔴 路径从 `settings.BASE_DIR` 推，不写死绝对路径：换机器、换部署目录都不失效。
    """
    path = Path(settings.BASE_DIR).parent / 'scripts' / 'dams_scan.py'
    if not path.is_file():
        raise DamsError('仓库里找不到 scripts/dams_scan.py，无法提供下载')
    return path


def create_manual(media: DamsMedia, *, rel_path, kind='dir', size_mb=None,
                  own_size_mb=None, file_count=None, title_key=''):
    """手工登记一条 —— 给「连清单都导不出来」的介质兜底（云盘 / 手机 / 别人给的盘）。

    🔴 `last_scanned` 留空：这条不是扫出来的。填成今天就等于宣称「今天扫过它」，
       而新鲜度全靠这一个字段判断。`first_seen` 才记今天。

    🔴 绝对路径必须拦在入口：`rel_path` 存的是相对介质根的路径，存成
       `/Volumes/Seagate/x` 换台机器就是死字符串，而且 tree 视图按 `/` 切层级，
       多一个前导斜杠会在根层切出一个空节点。
    """
    raw = (rel_path or '').strip()
    if not raw:
        raise DamsError('填一个路径，如「E:/影视/漫长的季节」')
    if raw.startswith('/') or raw.startswith('~') or raw.startswith('\\'):
        raise DamsError('不填绝对路径：从盘根写起「E:/影视」，或从介质根写「影视」')

    rel = normalize_rel_path(raw)
    if not rel or (len(rel) == 2 and rel[1] == ':'):
        raise DamsError('要填到盘里的某一层，如「E:/影视」——只写盘符不行')
    if rel == '.':
        raise DamsError('「.」留给「本层散文件」，换一个名字')
    kind_values = {value for value, _ in KIND_CHOICES}
    if kind not in kind_values:
        raise DamsError('形态只有「目录」或「文件」')

    for label, value in (('递归大小', size_mb), ('直接大小', own_size_mb), ('文件数', file_count)):
        if value is not None and value < 0:
            raise DamsError(f'{label}不能是负数')

    if DamsResource.objects.filter(media=media, rel_path=rel).exists():
        raise DuplicatePathError(f'「{rel}」在这块介质上已经登记过了')

    return DamsResource.objects.create(
        media=media,
        rel_path=rel,
        kind=kind,
        size_mb=size_mb,
        own_size_mb=own_size_mb,
        file_count=file_count,
        title_key=_key(title_key),
        first_seen=timezone.localdate(),
        last_scanned=None,
    )


# ══════════════════════════════════════════════════════════════════
# 树视图
# ══════════════════════════════════════════════════════════════════


def media_tree(media: DamsMedia, prefix: str = ''):
    """一次取全量资源，在内存里按 `rel_path` 建树，返回 `prefix` 那一层的直接子节点。

    层级由 `rel_path` 推，不存 `parent` —— 同一事实两处存，改名时必有一处不同步。
    """
    resources = list(DamsResource.objects.filter(media=media).only(
        'id', 'rel_path', 'title_key', 'kind', 'size_mb', 'own_size_mb', 'file_count',
        'last_modified_on', 'last_scanned', 'importance', 'verdict', 'verdict_reason',
        'decided_on', 'review_on',
    ))
    eff = effective_map(resources)
    # 「已不再出现」：这条资源记过 vanished，且最后一次扫描没比那条 vanished 更新。
    # 与 import_manifest 的 repeat_gone 同一把尺子（last_scanned <= 最近 vanished 日期）。
    gone = {
        row['resource_id']: row['last']
        for row in DamsAction.objects
        .filter(resource__media=media, action='vanished')
        .values('resource_id')
        .annotate(last=Max('acted_on'))
    }
    prefix = prefix.strip('/')
    base = f'{prefix}/' if prefix else ''

    # 有子目录的路径集合：由 rel_path 一次推出来，避免每个节点都扫一遍全表（O(n²)）
    has_child = {r.rel_path.rsplit('/', 1)[0] for r in resources if '/' in r.rel_path}

    children: dict[str, dict] = {}
    judged_below: dict[str, int] = defaultdict(int)
    # 本层「没有自己的记录、但下面有东西」的目录：head → 它名下的所有后代
    orphans: dict[str, list] = defaultdict(list)
    unjudged_total = sum(1 for item in resources if item.verdict == VERDICT_UNJUDGED)

    for item in resources:
        rel = item.rel_path
        if base and not rel.startswith(base):
            continue
        tail = rel[len(base):]
        if not tail:
            continue
        head, _, rest = tail.partition('/')
        if rest:
            # 不是本层直接子节点：用来累计「这层下面已经判过几条」，
            # 也证明 head 是个真实目录 —— 哪怕它自己没有一条记录
            if item.verdict != VERDICT_UNJUDGED:
                judged_below[head] += 1
            orphans[head].append(item)
            continue
        children[tail] = {
            'id': item.id,
            'name': tail,
            'rel_path': rel,
            'kind': item.kind,
            'size_mb': item.size_mb,
            'own_size_mb': item.own_size_mb,
            'file_count': item.file_count,
            'last_modified_on': item.last_modified_on.isoformat()
            if item.last_modified_on else None,
            'importance': item.importance,
            'importance_display': item.get_importance_display(),
            'verdict': item.verdict,
            'effective': eff[item.id],
            'verdict_reason': item.verdict_reason,
            'decided_on': item.decided_on.isoformat() if item.decided_on else None,
            'review_on': item.review_on.isoformat() if item.review_on else None,
            'has_children': rel in has_child,
            'judged_below': 0,
            # 已不再出现：磁盘上没了，但台账行保留着（判过是历史，不删）
            'vanished': item.id in gone and (
                item.last_scanned is None or item.last_scanned <= gone[item.id]
            ),
        }

    # 🔴 本层目录没有自己的记录时，合成一个虚拟节点。
    #    三种来源都会缺记录：
    #    ① 盘：清单里只有目录，没有「E:」这一条；
    #    ② 扫描根：只扫 `D:\照片` 时，清单里的路径是 `照片/2024`，而 `D:/照片` 自己没进台账
    #       （旧脚本如此；新脚本会补上根自身，但已有数据不能指望）；
    #    ③ 整盘扫之后又加了新目录、只重扫那段 —— 中间层那几条从没进过台账。
    #    不合成 ⇒ 那一层 tail 含 `/`、不算本层子节点 ⇒ 顶层直接空白，
    #    人只会以为「清单没导进来」。虚拟节点不能判决（id=None），只用来下钻。
    for head, items in orphans.items():
        if head in children:
            continue
        # 大小取「没有已登记祖先」的那些求和：父子递归大小相加会虚高
        sizes = {it.rel_path: (it.size_mb or 0) for it in items}
        counts = {it.rel_path: (it.file_count or 0) for it in items}
        cover = set(cover_paths(sizes))
        is_volume = len(head) == 2 and head[1] == ':'
        children[head] = {
            'id': None,
            'name': head,
            # 盘要带尾斜杠（`E:/`），其余目录与真实记录一样不带
            'rel_path': f'{base}{head}/' if is_volume else f'{base}{head}',
            'kind': 'dir',
            'size_mb': round(sum(sizes[p] for p in cover), 2),
            # 盘没有「直接大小」这个概念；缺记录的目录也说不出来。
            # 填 0 会被读成「这一层一个文件都没有」——两件事必须分开。
            'own_size_mb': None,
            'file_count': sum(counts[p] for p in cover),
            'last_modified_on': None,
            'importance': None,
            'verdict': VERDICT_UNJUDGED,
            'effective': VERDICT_UNJUDGED,
            'verdict_reason': '',
            'decided_on': None,
            'review_on': None,
            'has_children': True,
            'judged_below': 0,
            'vanished': False,
            'virtual': True,
            # 两种虚拟节点不是一回事，前端不能都标成「盘」：
            # volume = 盘（清单里本来就没有这一条）；missing = 这一层从没进过台账
            'virtual_kind': 'volume' if is_volume else 'missing',
        }

    for name, node in children.items():
        node['judged_below'] = judged_below.get(name, 0)

    rows = sorted(children.values(), key=lambda n: -(n['size_mb'] or 0))

    # 面包屑：由 prefix 切出来，每段带自己的 rel_path
    crumbs = []
    if prefix:
        parts = prefix.split('/')
        for i, part in enumerate(parts):
            crumbs.append({'name': part, 'rel_path': '/'.join(parts[:i + 1])})

    local_unjudged = sum(
        1 for n in rows if n['effective'] == VERDICT_UNJUDGED and not n.get('virtual')
    )
    return {
        'media_id': media.id,
        'media_name': media.name,
        'prefix': prefix,
        'breadcrumbs': crumbs,
        'rows': rows,
        'summary': {
            'local_count': len(rows),
            'local_unjudged': local_unjudged,
            'local_size_mb': round(sum(n['size_mb'] or 0 for n in rows), 2),
            'media_unjudged_total': unjudged_total,
        },
    }


# ══════════════════════════════════════════════════════════════════
# 概览：第一屏是风险不是统计
# ══════════════════════════════════════════════════════════════════


def unjudged_count() -> int:
    """「一次都没亲自判过」的目录条数 —— 概览 KPI 与通知共用的**唯一实现**。

    🔴 与 `media_tree.summary.local_unjudged` **不是同一个数**：
    那个问的是「本层现在该判几个」（走 `effective` 继承，父级判了就不算），
    这个问的是「全库有几条自己没判过」。父判 `keep` 后子项仍是 `unjudged`，
    所以这个数**必然大于等于**前者。两个都真实，只是问题不同 ——
    通知要的是「还有多少活没开始」，故取这个。

    历史：通知原先直接 import 旧表 `DamsFileResource` 数 `is_organized=False`，
    那是旧表退役的最后一个阻挡点（v3.66.1 改到这里）。
    """
    return DamsResource.objects.filter(verdict=VERDICT_UNJUDGED).count()


def _covered(path: str, path_set) -> bool:
    """这条路径的某个**已登记祖先**在集合里 ⇒ 它的 size 已经被那个祖先算过了。"""
    parts = path.split('/')
    for cut in range(1, len(parts)):
        if '/'.join(parts[:cut]) in path_set:
            return True
    return False


def cover_paths(rel_paths) -> list[str]:
    """已登记量的求和范围：去掉「有已登记祖先」的那些，剩下的就是最小覆盖集。

    🔴 为什么不是判「顶层」（盘下第一段）：
       只扫过 `D:\\照片` 时，最浅的一条是 `D:/照片/2024` —— 按「盘下两段」判顶层，
       一条都不算 ⇒ 已登记 0、盲区 = 整盘容量，而页面看起来完全合理
       （「这块盘都还没登记」）。这正是「参数错返空 = 假合法」的翻版。
       反过来全表求和又会虚高（父目录的 size 已含子目录）。
       取「没有已登记祖先」的那些，两种错都避开：
       整盘扫 ⇒ 只算盘下第一段；子目录扫 ⇒ 算那个子目录本身。
    """
    paths = {p for p in rel_paths if p}
    return [p for p in paths if not _covered(p, paths)]


def volume_rollup(rows) -> list:
    """按盘前缀把资源分组：每块盘几条、登记多大、最近扫于哪天。

    由调用方一次查出，顺手把「已登记」和「资源条数」一起算掉。
    `top_size_mb` 用与概览同一个口径（`cover_paths`）：父子递归大小相加会虚高，
    只认盘下第一段又会把「只扫了某个子目录」算成 0。
    """
    buckets: dict[str, dict] = {}
    for rel, size, _file_count, verdict, scanned in rows:
        segments = rel.split('/')
        prefixed = len(segments[0]) == 2 and segments[0][1] == ':'
        label = segments[0] if prefixed else ''
        node = buckets.get(label)
        if node is None:
            node = buckets[label] = {
                'label': label,
                'count': 0,
                'unjudged': 0,
                '_sizes': {},
                'last_scanned': None,
            }
        node['count'] += 1
        node['_sizes'][rel] = size
        if verdict == VERDICT_UNJUDGED:
            node['unjudged'] += 1
        if scanned and (node['last_scanned'] is None or scanned > node['last_scanned']):
            node['last_scanned'] = scanned

    out = []
    for node in buckets.values():
        sizes = node.pop('_sizes')
        cover = set(cover_paths(sizes))
        node['top_size_mb'] = round(sum(sizes[p] or 0 for p in cover), 1)
        node['last_scanned'] = node['last_scanned'].isoformat() if node['last_scanned'] else None
        out.append(node)
    # 有盘标签的按字母排前面，没有标签的（老清单 / 手工登记）排最后
    return sorted(out, key=lambda n: (n['label'] == '', n['label']))


def set_importance(resource, importance):
    """改重要程度 —— 与判决正交的一把尺子，独立写入口。

    不碰 verdict、不写判决动作流水：改重要性不是一次判决。
    """
    if importance not in IMPORTANCE_VALUES:
        raise DamsError(f'未知重要程度：{importance}')
    resource.importance = importance
    resource.save(update_fields=['importance', 'updated_at'])
    return resource


def mark_backed_up(resource, *, note=''):
    """手动标记「刚备份过」—— 写一条 copy 动作，`acted_on` = 今天。

    为什么需要手动补：拖拽复制后副本可能还没扫进台账，日期上判不出新鲜；
    人心里有数时点一下，让「最近备份时间」追上今天。
    """
    return DamsAction.objects.create(
        resource=resource, action='copy', note=(note or '')[:300],
    )


def backup_tracking():
    """备份跟踪：主介质里 importance ∈ {critical, normal} 的目录，有没有副本、副本新不新。

    四态（设计稿 §4）：
      · 未备份 —— 其他介质上没有同名（`title_key` 相同）副本
      · 已备份·新鲜 —— 副本最大修改日 ≥ 本资源最后修改日
      · 已备份·过期 —— 副本最大修改日 < 本资源最后修改日（落后 X 天）
      · 不跟踪 —— importance=none，或不在主介质，或已判「清」

    「最近备份时间」= max(自动副本日期, 最近一条手动 copy 的 acted_on)。
    只认硬信号（日期大小），`size_mb` 差只展示不判定 —— 扫描时机不同会误报。

    🔴 手动复制没有「源 → 目标」方向，所以不猜谁是源：只标「这组不同步了」，
       副本并排摆出来，谁追谁由人一眼判断（与「不再出现 ≠ 已删除」同一哲学）。
    """
    media_list = list(DamsMedia.objects.all())
    media_names = {m.id: m.name for m in media_list}
    primary_ids = {m.id for m in media_list if m.is_primary}
    primary_media = [{'id': m.id, 'name': m.name} for m in media_list if m.is_primary]

    tracked = list(
        DamsResource.objects
        .filter(
            media_id__in=primary_ids,
            importance__in=[IMPORTANCE_CRITICAL, IMPORTANCE_NORMAL],
        )
        .exclude(verdict=VERDICT_PURGE)
        .exclude(title_key='')
        .select_related('media')
    )

    empty = {
        'primary_media': primary_media,
        'summary': {
            'critical_unbacked': 0, 'critical_stale': 0,
            'normal_unbacked': 0, 'normal_stale': 0,
        },
        'alerts': [], 'warnings': [], 'ok': [],
    }
    if not tracked:
        return empty

    # 所有非 purge、有 title_key 的资源，按 title_key 分组 —— 副本 = 同键、跨介质
    by_key = defaultdict(list)
    for row in (
        DamsResource.objects
        .exclude(verdict=VERDICT_PURGE)
        .exclude(title_key='')
        .values('title_key', 'media_id', 'last_modified_on')
    ):
        by_key[row['title_key']].append(row)

    # 手动 copy 的最近日期：一条资源的最近一次「标记已备份」
    manual_dates = {
        resource_id: last
        for resource_id, last in (
            DamsAction.objects
            .filter(action='copy')
            .values('resource_id')
            .annotate(last=Max('acted_on'))
            .values_list('resource_id', 'last')
        )
    }

    alerts, warnings, ok = [], [], []
    for r in tracked:
        candidates = [
            c for c in by_key.get(r.title_key, []) if c['media_id'] != r.media_id
        ]
        auto_dates = [c['last_modified_on'] for c in candidates if c['last_modified_on']]
        auto_date = max(auto_dates) if auto_dates else None
        manual_date = manual_dates.get(r.id)
        backup_dates = [d for d in (auto_date, manual_date) if d]
        last_backup = max(backup_dates) if backup_dates else None

        # 「有副本」只看跨介质存在性，日期只用来判「新鲜 vs 过期」——
        # 副本存在但日期未知（手工登记 / 旧清单）不能当成「没备份」。
        has_copy = bool(candidates)
        if not has_copy and manual_date is None:
            state, days_stale = 'unbacked', None
        elif (last_backup is not None and r.last_modified_on is not None
              and last_backup < r.last_modified_on):
            state, days_stale = 'stale', (r.last_modified_on - last_backup).days
        else:
            state, days_stale = 'fresh', None
        entry = {
            'id': r.id,
            'rel_path': r.rel_path,
            'title_key': r.title_key,
            'media_id': r.media_id,
            'media_name': media_names.get(r.media_id, ''),
            'importance': r.importance,
            'importance_display': r.get_importance_display(),
            'size_mb': r.size_mb,
            'last_modified_on': r.last_modified_on.isoformat() if r.last_modified_on else None,
            'last_backup_on': last_backup.isoformat() if last_backup else None,
            'state': state,
            'days_stale': days_stale,
            'copy_media': sorted({
                media_names[c['media_id']] for c in candidates if c['media_id'] in media_names
            }),
        }

        if r.importance == IMPORTANCE_CRITICAL:
            (alerts if state != 'fresh' else ok).append(entry)
        else:
            (warnings if state != 'fresh' else ok).append(entry)

    def _risk_key(e):
        # 先处理大的、再处理过期久的 —— 与台账「先处理大的」同一顺序
        return (-(e['size_mb'] or 0), -(e['days_stale'] or 0), e['rel_path'])

    alerts.sort(key=_risk_key)
    warnings.sort(key=_risk_key)
    ok.sort(key=lambda e: (-(e['size_mb'] or 0), e['rel_path']))

    return {
        'primary_media': primary_media,
        'summary': {
            'critical_unbacked': sum(1 for e in alerts if e['state'] == 'unbacked'),
            'critical_stale': sum(1 for e in alerts if e['state'] == 'stale'),
            'normal_unbacked': sum(1 for e in warnings if e['state'] == 'unbacked'),
            'normal_stale': sum(1 for e in warnings if e['state'] == 'stale'),
        },
        'alerts': alerts,
        'warnings': warnings,
        'ok': ok,
    }


def overview():
    today = timezone.localdate()
    media_list = list(DamsMedia.objects.all())
    single_point_ids = {m.id for m in media_list if m.is_single_point}

    keeps = list(
        DamsResource.objects.filter(verdict=VERDICT_KEEP)
        .only('id', 'rel_path', 'title_key', 'size_mb', 'media_id', 'decided_on')
    )

    # 备份风险 = 极重要且（无副本 或 副本落后），由 backup_tracking 现算。
    # 🔴 不再用「所有 keep 只有一份都报警」：标了「无所谓」的也报警 = 自相矛盾。
    backup_at_risk = backup_tracking()['alerts']
    on_single = [r for r in keeps if r.media_id in single_point_ids]

    overdue = list(
        DamsResource.objects
        .filter(verdict=VERDICT_DEFER, review_on__lt=today)
        .only('id', 'rel_path', 'review_on', 'size_mb', 'media_id')
    )

    # 盲区：容量 − **已登记覆盖集**（没有已登记祖先的那些路径）的递归大小。
    # 父目录已含子目录，全表求和会重复算；只认「盘下第一段」则会漏掉
    # 「只扫了某个子目录」那种情形（已登记 0、盲区 = 整盘容量，看着还挺合理）。
    # 拿不到容量 ⇒ null + reason，不写 0（0 会被读成「这块盘是空的」）。
    media_rows = []
    blind_total = 0.0
    blind_known = True
    for media in media_list:
        # 一次查出本介质全部资源：已登记、资源条数、按盘汇总都用这一份，
        # 免得同一件事查三遍（而且三遍各自的过滤条件迟早会写歪一次）
        rows = list(
            DamsResource.objects.filter(media=media)
            .values_list('rel_path', 'size_mb', 'file_count', 'verdict', 'last_scanned')
        )
        cover = set(cover_paths([rel for rel, _s, _fc, _v, _sc in rows]))
        registered = float(sum(
            size or 0 for rel, size, _fc, _v, _s in rows
            if rel in cover
        ))
        # 文件数量：与「已登记」同一把尺子 —— 父目录 file_count 已含子目录，
        # 只对 cover 集求和，否则同一批文件被算两三遍（与 registered_mb 完全同口径）。
        # 覆盖集里一个文件数都没登记 ⇒ 发 null 不是 0（0 会被读成「这块盘是空的」）。
        fc_in_cover = [fc for rel, _s, fc, _v, _sc in rows if rel in cover]
        file_count = (
            sum(fc or 0 for fc in fc_in_cover)
            if any(fc is not None for fc in fc_in_cover)
            else None
        )
        capacity = media.capacity_gb * 1024 if media.capacity_gb is not None else None
        # 一块介质（旧电脑）上有多块盘时，容量填的是哪块？填小了就会
        # 「已登记 > 容量」，盲区被 max(...,0) 压成 0 —— 看起来像「刚好装满」。
        # 所以把超出的量单独给出来，让页面能说「容量可能填小了」而不是沉默。
        over = capacity is not None and registered > capacity
        if capacity is None:
            blind = None
            blind_known = False
            reason = 'no_capacity'
        else:
            blind = max(capacity - registered, 0.0)
            blind_total += blind
            reason = None
        media_rows.append({
            'id': media.id,
            'name': media.name,
            'media_type': media.media_type,
            # 中文标签由后端给：前端不再自己维护一份「枚举 → 中文」的映射
            'media_type_display': media.get_media_type_display(),
            'capacity_mb': round(capacity, 1) if capacity is not None else None,
            'registered_mb': round(registered, 1),
            'blind_mb': round(blind, 1) if blind is not None else None,
            'blind_reason': reason,
            'over_capacity': over,
            # 超出多少（登记量 − 容量）。只在 over_capacity 时有意义
            'over_mb': round(registered - capacity, 1) if over else None,
            'scan_mode': media.scan_mode,
            'scan_mode_display': media.get_scan_mode_display(),
            'can_write': media.can_write,
            'is_single_point': media.is_single_point,
            'is_primary': media.is_primary,
            'is_available': media.is_available,
            'last_scanned_at': media.last_scanned_at.isoformat()
            if media.last_scanned_at else None,
            'note': media.note,
            'resource_count': len(rows),
            # 登记资源对应的实际文件数（cover 集求和，父含子去重）；null = 没登记过文件数
            'file_count': file_count,
            # 一块介质上有多块盘时，这里逐盘给：几条 / 多大 / 最近扫于哪天
            'volumes': volume_rollup(rows),
        })

    month_start = today.replace(day=1)
    freed_month = (
        DamsAction.objects.filter(action='purge', acted_on__gte=month_start)
        .aggregate(total=Sum('freed_mb'))['total']
    )
    freed_all = (
        DamsAction.objects.filter(action='purge').aggregate(total=Sum('freed_mb'))['total']
    )

    return {
        'cards': {
            'backup_at_risk': {
                'count': len(backup_at_risk),
                'size_mb': round(sum(r['size_mb'] or 0 for r in backup_at_risk), 1),
            },
            'on_single_point': {
                'count': len(on_single),
                'size_mb': round(sum(r.size_mb or 0 for r in on_single), 1),
            },
            'defer_overdue': {
                'count': len(overdue),
                'items': [
                    {
                        'id': r.id,
                        'rel_path': r.rel_path,
                        'review_on': r.review_on.isoformat() if r.review_on else None,
                        'days_over': (today - r.review_on).days if r.review_on else None,
                    }
                    for r in overdue[:10]
                ],
            },
            'blind_spot': {
                'mb': round(blind_total, 1) if blind_known else None,
                'reason': None if blind_known else 'no_capacity',
                'complete': blind_known,
            },
        },
        'pending': {
            'unjudged': unjudged_count(),
            'defer': DamsResource.objects.filter(verdict=VERDICT_DEFER).count(),
            'keep': DamsResource.objects.filter(verdict=VERDICT_KEEP).count(),
            'purge': DamsResource.objects.filter(verdict=VERDICT_PURGE).count(),
        },
        'freed': {
            'month_mb': round(float(freed_month or 0), 1),
            'total_mb': round(float(freed_all or 0), 1),
        },
        'media': media_rows,
        'verdict_questions': VERDICT_QUESTIONS,
    }


# ══════════════════════════════════════════════════════════════════
# 查重：靠对撞，也留一个主动入口
# ══════════════════════════════════════════════════════════════════


def recheck(keyword: str, *, limit=20):
    """「我下了一个东西，叫……」。命中已判 purge 的记录就告诉他清过。

    双向模糊：关键词包含 title_key，或 title_key 包含关键词。文件名跨站不可靠，
    所以这是**提示**，不是断言 —— 出参带 `matched_by` 让人自己判断。
    """
    key = _key(keyword)
    if len(key) < 2:
        raise DamsError('至少输入两个字')

    rows = (
        DamsResource.objects
        .filter(
            Q(verdict=VERDICT_PURGE) &
            (Q(title_key__icontains=key) | Q(rel_path__icontains=key))
        )
        .select_related('media')
        .order_by('-decided_on')[:limit]
    )

    hits = []
    for r in rows:
        last_purge = (
            DamsAction.objects.filter(resource=r, action='purge')
            .order_by('-acted_on', '-id').first()
        )
        hits.append({
            'id': r.id,
            'media_name': r.media.name,
            'rel_path': r.rel_path,
            'title_key': r.title_key,
            'size_mb': r.size_mb,
            'verdict_reason': r.verdict_reason,
            'decided_on': r.decided_on.isoformat() if r.decided_on else None,
            'purged_on': last_purge.acted_on.isoformat() if last_purge else None,
            'matched_by': 'title_key' if key in r.title_key.lower() else 'rel_path',
        })
    return {'keyword': keyword, 'count': len(hits), 'hits': hits}
