import re
from collections import defaultdict
from datetime import date

from django.db import transaction
from django.db.models import Avg, Count, Q
from django.utils import timezone

from .models import Book, ReadingFocus

# ── 作者榜口径（唯一实现，页面与接口都从这里取，不许各写一份）─────────────
#
# 🔴 进榜门槛 2 本：「只读过 1 本」的平均分就是那一本的分，等于没信息。
#    门槛是**决策属性**（谁进榜），所以只放后端 —— 前端拿 `min_books` 显示文案即可。
# 🔴 「已读」= 已读完 + 弃读。待读不算读过（书都没翻开），
#    在读 / 搁置没读完，平均分里混进来会让「这人越看越差」变成假象。
AUTHOR_RANK_MIN_BOOKS = 2
AUTHOR_READ_STATUS = (Book.STATUS_FINISHED, Book.STATUS_ABANDONED)

# 国籍前缀：`[美]` `（英）` `(日)` `【法】`
_AUTHOR_NATIONALITY_RE = re.compile(r'^\s*[\[\(（【]\s*[^\]\)）】]{1,10}\s*[\]\)）】]\s*')
# 角色后缀：`著` `编著` `主编` `译注` `译` `编` `撰` `等`
_AUTHOR_ROLE_RE = re.compile(r'(?:编著|主编|译注|著|编|译|撰|等)+$')
# 译者分句分隔符：`著；吴果锦译` 只取分号前那一段（作者），译者不单独成为「作者」
_AUTHOR_SPLIT_RE = re.compile(r'[；;]')


def normalize_author(raw: str | None) -> str:
    """把 `author` 原文折成聚合用的作者名。**只读，不写库。**

    做的三件事（都只为「同一个人别被算成两个人」）：

    1. 去国籍前缀 —— `[美] 布赖恩·费瑟斯通豪` → `布赖恩·费瑟斯通豪`
    2. 截掉译者 —— `（美）霍华德·舒尔茨著；吴果锦译` → `霍华德·舒尔茨`
    3. 去角色后缀 —— `朱惠荣译注` → `朱惠荣`、`朱凌，常清著` → `朱凌，常清`

    🔴 **不做模糊匹配**：「博多.舍费儿」和「博多·舍费尔」不会被合并 ——
       自动合并会误伤同名不同人，而且这种错不报错、只在榜上少两个人。
       要合并就逐条改原文（由用户执行），归一化只负责把明显不是名字的部分剥掉。

    🔴 **不拆多人合著**：`朱凌，常清` 作为一条，**不拆成两个人**。
       拆了要给同一本书记两次，而「这本书到底是谁写的」系统里没有答案；
       合成一条至少不丢人、也不把两个人错并成一个人。
       代价是这条进不了榜 —— 页面上原样显示，看得见。

    返回空串表示「没有可用的作者名」，调用方把它记进 `missing_author_count`，
    **不是**记成一个叫「未知」的作者（那会变成一个永远第一名的兜底桶）。
    """
    s = (raw or '').strip()
    if not s:
        return ''
    s = _AUTHOR_SPLIT_RE.split(s)[0]
    s = _AUTHOR_NATIONALITY_RE.sub('', s)
    s = _AUTHOR_ROLE_RE.sub('', s.strip())
    return s.strip(' 　.,，。:：-—')


class FocusSwitchError(Exception):
    """换书被拒 —— 带一个稳定的 `code`，前端只查表、不解析文案。"""

    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(message)


class BookService:
    """书籍业务逻辑"""

    @staticmethod
    def get_stats(year=None):
        """获取综合统计数据

        year 非空时按记录年份(years)限定统计范围（卡片计数、类型/状态等分布均基于该年）；
        年度趋势 year_stats 恒用全量，保证跨年柱状图不失真；
        month_count/year_count 恒为「当前自然月/年」真实口径，不随 year 变化。
        """
        base_qs = Book.objects.all()
        queryset = base_qs.filter(years=year) if year else base_qs

        total_count = queryset.count()
        completed_count = queryset.filter(status=Book.STATUS_FINISHED).count()
        # 🔴 「在读」= 在读 + 二刷（`STATUS_ACTIVE`）。二刷也是正在读，
        #    只数 `reading` 会让二刷的书在统计里凭空消失。
        reading_count = queryset.filter(status__in=Book.STATUS_ACTIVE).count()
        abandoned_count = queryset.filter(status=Book.STATUS_ABANDONED).count()
        # 名字仍叫 `planned`，语义已放宽成「待读」—— 前端字段名不动，避免又改一处契约。
        planned_count = queryset.filter(status=Book.STATUS_TO_READ).count()

        now = timezone.now()
        month_count = base_qs.filter(readDate__year=now.year, readDate__month=now.month).count()
        year_count = base_qs.filter(readDate__year=now.year).count()

        avg_recommend = queryset.aggregate(avg=Avg('recommend'))['avg'] or 0

        status_stats = list(
            queryset.values('status')
            .annotate(count=Count('bid'))
            .order_by('-count')
        )

        type_stats = list(
            queryset.values('btype')
            .annotate(count=Count('bid'), avg_recommend=Avg('recommend'))
            .order_by('-count')
        )

        year_stats = list(
            base_qs.values('years')
            .annotate(count=Count('bid'))
            .order_by('-years')
        )

        recommend_stats = list(
            queryset.values('recommend')
            .annotate(count=Count('bid'))
            .order_by('-recommend')
        )

        depth_stats = list(
            queryset.values('reading_depth')
            .annotate(count=Count('bid'))
            .order_by('reading_depth')
        )

        for item in type_stats:
            if item['btype'] is None:
                item['btype'] = '未分类'

        return {
            'total_count': total_count,
            'completed_count': completed_count,
            'reading_count': reading_count,
            'abandoned_count': abandoned_count,
            'planned_count': planned_count,
            'month_count': month_count,
            'year_count': year_count,
            'avg_recommend': round(avg_recommend, 1),
            'status_stats': status_stats,
            'type_stats': type_stats,
            'year_stats': year_stats,
            'recommend_stats': recommend_stats,
            'depth_stats': depth_stats,
        }

    # ── 作者榜 ────────────────────────────────────────────
    @staticmethod
    def author_ranking():
        """按作者聚合「已读」的书 → 一张能答「谁的书值得追」的榜。

        🔴 这个接口**既是榜单也是补全源**（录入作者时的候选名），
           所以 `authors` 里不带任何只有页面才知道的字段。

        🔴 归一化只在**聚合时**做，不写回 `book_read_list.author`。
           把 `[美] 布赖恩·费瑟斯通豪` 改成 `布赖恩·费瑟斯通豪` 是**改用户数据**，
           要不要改、改哪几条由用户决定（一览表在出参 `dirty` 里给线索）。
           自动 UPDATE 会让「原文到底怎么写的」永久消失。

        口径（改这里就是改全站，页面不许重算）：
        · 分母 = `status in (finished, abandoned)`；待读 / 在读 / 搁置**不算读过**
        · 平均分只在 `recommend` 1–5 里求平均；`0` 是「禁止阅读」，是判决不是分数，
          排除出平均、单列 `banned_count`（**不静默丢掉**）
        · 排序：进榜（≥2 本）在前 → 平均分降序 → 本数降序 → 名字
        · 平均分为 `None`（全没评分）排在同组末尾，**不是 0 分**
        """
        qs = (
            Book.objects
            .filter(status__in=AUTHOR_READ_STATUS)
            .only('bid', 'btitle', 'author', 'recommend', 'status', 'readDate')
            .order_by('-readDate', '-bid')
        )

        grouped = defaultdict(list)
        missing_author = 0
        read_total = 0
        rated_all = []
        dirty = []          # 原文 ≠ 归一化名 ⇒ 建议手改的条（只报不改）

        for book in qs:
            read_total += 1
            score = book.recommend
            if score and score > 0:
                rated_all.append(score)
            raw = (book.author or '').strip()
            name = normalize_author(raw)
            if not name:
                missing_author += 1
                continue
            if raw != name:
                dirty.append({
                    'bid': book.bid, 'btitle': book.btitle,
                    'author': raw, 'normalized': name,
                })
            grouped[name].append(book)

        authors = []
        for name, books in grouped.items():
            rated = [b.recommend for b in books if b.recommend and b.recommend > 0]
            authors.append({
                'name': name,
                'read_count': len(books),
                'finished_count': sum(1 for b in books if b.status == Book.STATUS_FINISHED),
                'abandoned_count': sum(1 for b in books if b.status == Book.STATUS_ABANDONED),
                'rated_count': len(rated),
                'banned_count': sum(1 for b in books if b.recommend == 0),
                # `None` 表示「一本都没评分」，前端显示 `—`；不是 0 分
                'avg_recommend': round(sum(rated) / len(rated), 1) if rated else None,
                'best_recommend': max(rated) if rated else None,
                'books': [
                    {
                        'bid': b.bid,
                        'btitle': b.btitle,
                        'author': b.author,          # 原文，归一化后的名字只用于聚合
                        'recommend': b.recommend,
                        'status': b.status,
                        'readDate': b.readDate,
                    }
                    for b in books
                ],
            })

        def sort_key(item):
            qualified = item['read_count'] >= AUTHOR_RANK_MIN_BOOKS
            avg = item['avg_recommend']
            return (
                0 if qualified else 1,          # 进榜的永远在前
                0 if avg is not None else 1,    # 没评分的排同组末尾
                -(avg or 0),
                -item['read_count'],
                item['name'],
            )

        authors.sort(key=sort_key)
        qualified_count = sum(1 for a in authors if a['read_count'] >= AUTHOR_RANK_MIN_BOOKS)

        return {
            'min_books': AUTHOR_RANK_MIN_BOOKS,
            'summary': {
                'read_total': read_total,
                'author_count': len(authors),
                'qualified_count': qualified_count,
                'single_count': len(authors) - qualified_count,
                'missing_author_count': missing_author,
                'avg_recommend': round(sum(rated_all) / len(rated_all), 1) if rated_all else None,
                'rated_total': len(rated_all),
            },
            'dirty': sorted(dirty, key=lambda d: d['bid']),
            'authors': authors,
        }

    @staticmethod
    def mark_completed(book):
        """标记为已读完"""
        book.status = Book.STATUS_FINISHED
        book.save()

    @staticmethod
    def bulk_update(bids, status=None, reading_depth=None):
        """按编号批量改「阅读状态」/「阅读深度」，返回**实际命中并改动**的行数。

        统一走 `Book.objects.filter(bid__in=...)` 一次 UPDATE —— 逐条 `save()`
        会按选中数发 N 条语句，选 100 本就是一串请求。

        🔴 **`updated_at` 必须手工带上**：`QuerySet.update()` 走的是 SQL UPDATE，
        绕过了 `Model.save()`，而 `auto_now` 那个钩子挂在 `save()` 上 ——
        不手工写就会变成「内容改了、更新日期还是旧的」（静默的假数据）。

        ⚠️ 返回的是**命中数**，可能小于 `len(bids)`（选中的书被别处删掉了）。
        调用方要把「请求了多少本」和「改了几本」分开报，不能把命中数当成请求数。
        """
        fields = {}
        if status is not None:
            fields['status'] = status
        if reading_depth is not None:
            fields['reading_depth'] = reading_depth
        if not fields:
            return 0
        fields['updated_at'] = date.today()
        return Book.objects.filter(bid__in=bids).update(**fields)


class ReadingFocusService:
    """「当前在读哪本」的唯一读写入口。

    🔴 全库只有一行（`pk=1`）。任何写操作都必须经过这里 ——
       直接 `ReadingFocus.objects.create()` 会造出第二行，
       于是「现在读哪本」有两个答案，页面再也不会一致。
    """

    FOCUS_PK = 1

    CLOSE_FINISHED = 'finished'     # 旧书：已完成（记今天为阅读日期）
    CLOSE_ABANDONED = 'abandoned'   # 旧书：弃读（必须写原因）
    CLOSE_LATER = 'later'           # 旧书：放回待读池

    CLOSE_CHOICES = [
        (CLOSE_FINISHED, '读完'),
        (CLOSE_ABANDONED, '弃读'),
        (CLOSE_LATER, '先放回'),
    ]

    # ── 读 ────────────────────────────────────────────────
    @staticmethod
    def get_focus():
        """取指针行（可能不存在）。`select_related` 一次取回书，避免详情页多一次查询。"""
        return ReadingFocus.objects.select_related('book').filter(pk=ReadingFocusService.FOCUS_PK).first()

    @staticmethod
    def current_book():
        """当前在读的书；没有指针、或指针指向的书已被删 ⇒ `None`。

        🔴 这里**不看** `Book.status`：状态是「在读」的书可能有一堆，
           「当前这本」永远只有一本 —— 判断依据是这张表，不是状态字段。
        """
        focus = ReadingFocusService.get_focus()
        return focus.book if focus and focus.book_id else None

    @staticmethod
    def days_on(book, started_on, *, today) -> int | None:
        """当前这本读到第几天（开始当天算第 1 天）。

        算不出来就返回 `None` —— 不返回 0（`0` 会被读成「今天刚开始」）。
        """
        if not book or not started_on:
            return None
        return (today - started_on).days + 1

    # ── 换书的候选（v3.64.81）─────────────────────────────
    CANDIDATE_LIMIT = 20

    @staticmethod
    def candidate_queryset(*, focus=None, keyword: str = ''):
        """「接下来读哪本」的候选集：**只含还能读的书**，不含当前这本。

        🔴 这个口径从前端搬进来的（`bookStore.searchFocusCandidates` 原来直接拿
           整张书单按 `-updated_at` 截 20 条）—— 于是 93 本「已读完」和 4 本
           「弃读」都躺在选择列表里，用户报的就是这个。放在后端是**唯一实现**：
           前端再筛一遍就是第二份口径，改一处漏一处、还不报错。

        🔴 已读完 / 弃读被排除（见 `Book.STATUS_SELECTABLE` 的注释）。
           它们的入口是「编辑 → 阅读状态」，不是换书弹窗。
        """
        qs = Book.objects.filter(status__in=Book.STATUS_SELECTABLE)
        if focus is not None and focus.book_id:
            qs = qs.exclude(pk=focus.book_id)
        keyword = (keyword or '').strip()
        if keyword:
            qs = qs.filter(Q(btitle__icontains=keyword) | Q(author__icontains=keyword))
        # 次级键 `-bid`：`updated_at` 撞秒时不靠数据库默认顺序（那玩意儿没人保证）
        return qs.order_by('-updated_at', '-bid')

    # ── 写（唯一入口）─────────────────────────────────────
    @staticmethod
    def switch(book: Book, *, today, close_mode: str | None = None,
               reason: str = '') -> dict:
        """换书：先给旧书结论，再把指针移到新书。整体一个事务。

        返回 `{'focus': ReadingFocus, 'written': {...}}`，
        `written` 逐表报**实际改动的行数**（本项目写接口的约定：
        不能只说「成功了」，因为「关掉旧书 0 行」和「关掉旧书 1 行」是两件事）。
        """
        written = {'book_read_list': 0, 'book_reading_focus': 1}
        touched = 0          # 本轮**真的**写了几行 `book_read_list`（同状态不重复写、不谎报）

        with transaction.atomic():
            focus = (
                ReadingFocus.objects
                .select_for_update()
                .select_related('book')
                .filter(pk=ReadingFocusService.FOCUS_PK)
                .first()
            )
            old = focus.book if focus and focus.book_id else None

            # ① 切到自己 ⇒ 拒绝。放行的话会先给自己写一个结论（比如「已完成」），
            #    再把自己设成在读 —— 一次点击把书的状态改坏。
            if old is not None and old.pk == book.pk:
                raise FocusSwitchError('same_book', '这一本已经是当前在读')

            # ② 旧书结论
            if old is None:
                # 没有旧书却传了结论：说明调用方以为在关一本书。静默忽略就是
                # 「用户以为点完了，其实什么也没发生」—— 直接说清楚。
                if close_mode:
                    raise FocusSwitchError('no_current_book', '当前没有在读的书，不需要给结论')
            else:
                if not close_mode:
                    raise FocusSwitchError('close_mode_required', '换书前要先给现在这本一个结论')

                if close_mode == ReadingFocusService.CLOSE_FINISHED:
                    # 🔴 已经是「已读完」就不动 `readDate`：那本书的完成日期是
                    #    既成事实，再点一次「读完了」不该把它改成今天
                    #    （书页的编辑弹窗可以单独把状态改成已读完，之后再换书就会走到这里）。
                    if old.status != Book.STATUS_FINISHED:
                        old.status = Book.STATUS_FINISHED
                        old.readDate = today
                        old.save(update_fields=['status', 'readDate', 'updated_at'])
                        touched += 1
                elif close_mode == ReadingFocusService.CLOSE_ABANDONED:
                    text = (reason or '').strip()
                    if not text:
                        raise FocusSwitchError('reason_required', '弃读必须写原因')
                    old.status = Book.STATUS_ABANDONED
                    old.abandon_reason = text
                    old.save(update_fields=['status', 'abandon_reason', 'updated_at'])
                    touched += 1
                elif close_mode == ReadingFocusService.CLOSE_LATER:
                    # 只回待读池：`abandon_reason` 原样保留 —— 之前写过弃读原因的，
                    # 不因为「暂时放回」被抹掉。
                    if old.status != Book.STATUS_TO_READ:
                        old.status = Book.STATUS_TO_READ
                        old.save(update_fields=['status', 'updated_at'])
                        touched += 1
                else:
                    raise FocusSwitchError('bad_close_mode', '不认识的结论')

            # ③ 新书：待读 / 搁置 → 在读；在读 / 二刷不动。
            #    · 搁置被选中 = 捡回来了，留在「搁置」里与指针矛盾（页头写「现在读这本」，
            #      列表里挂着「搁置」标签）；
            #    · 二刷尤其不能动 —— 降级会把「第几遍」抹掉；
            #    · 已在读的那本被选中，状态本来就是对的。
            if book.status in (Book.STATUS_TO_READ, Book.STATUS_SHELVED):
                book.status = Book.STATUS_READING
                book.save(update_fields=['status', 'updated_at'])
                touched += 1

            written['book_read_list'] = touched

            # ④ 指针（`update_or_create(pk=1)` 是单行的唯一保证）
            focus, _ = ReadingFocus.objects.update_or_create(
                pk=ReadingFocusService.FOCUS_PK,
                defaults={'book': book, 'started_on': today},
            )

        return {'focus': focus, 'written': written}

