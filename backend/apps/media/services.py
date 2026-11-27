from collections import defaultdict

from django.db.models import Count
from django.utils import timezone

from .models import MediaItem

# ── 主创榜口径（唯一实现，页面与接口都从这里取）──────────────────────
#
# 🔴 进榜门槛是「≥2 部**有评分的**已看」，不是「≥2 部已看」：
#    看过 3 部一部没评，平均分仍然算不出来，进榜只会显示一个 `—`。
# 🔴 「已看」= 看完 + 弃剧；`to_watch` 不进榜（还没看，谈不上质量）。
CREATOR_RANK_MIN_RATED = 2

# 「未标主创」的条目归到这里 —— 它**不是**一个作者，绝不进榜：
# 造一个叫「未标」的桶，它一定排第一，而那个第一名什么都没说。
UNATTRIBUTED_LABEL = '未标主创'


class MediaService:
    """影视统计与主创榜。纯读，不写库。"""

    # ── 统计 ──────────────────────────────────────────────
    @staticmethod
    def get_stats():
        """四格 + 形态分布 + 近 12 个月看完数。

        🔴 完成率 = 看完 /（看完 + 弃剧），`to_watch` **不进分母** ——
           想看清单里堆 50 部不该把完成率稀释成 2%（书籍同一条口径）。
        🔴 平均分只对 `rating` 非空求平均；一条都没评时是 `None`（前端 `—`），
           **不是 0.0**。「未评不是 0 分」是这个模块最容易踩的一脚。
        🔴 分母为 0 时完成率是 `None`，不是 0% 也不是 100%。
        """
        qs = MediaItem.objects.all()
        total_count = qs.count()
        to_watch_count = qs.filter(status=MediaItem.STATUS_TO_WATCH).count()
        watching_count = qs.filter(status__in=MediaItem.STATUS_ACTIVE).count()
        finished_count = qs.filter(status=MediaItem.STATUS_FINISHED).count()
        dropped_count = qs.filter(status=MediaItem.STATUS_DROPPED).count()

        today = timezone.localdate()
        finished_this_year = qs.filter(
            status=MediaItem.STATUS_FINISHED, closed_on__year=today.year,
        ).count()

        rated = list(qs.filter(rating__isnull=False).values_list('rating', flat=True))
        avg_rating = round(sum(rated) / len(rated), 1) if rated else None

        # 弃剧也算「有结论」：分母是「看完 + 弃剧」，两者都是「看过了」。
        closed_count = finished_count + dropped_count
        completion_rate = (
            round(finished_count * 100 / closed_count, 1) if closed_count else None
        )

        form_stats = [
            {
                'form': row['form'],
                'form_display': dict(MediaItem.FORM_CHOICES).get(row['form'], row['form']),
                'count': row['count'],
            }
            for row in (
                qs.values('form').annotate(count=Count('media_id')).order_by('-count')
            )
        ]

        # 年份下拉的选项**由数据给**，不写死「今年往前 6 年」：
        # 写死的范围既会漏（老片没有可选年份），也会多（摆着几年一条没有的选项），
        # 而「第二套刻度」正是这类页面最常见的坑。
        closed_years = sorted(
            {
                d.year
                for d in qs.filter(closed_on__isnull=False).values_list('closed_on', flat=True)
            },
            reverse=True,
        )

        return {
            'total_count': total_count,
            'to_watch_count': to_watch_count,
            'watching_count': watching_count,
            'finished_count': finished_count,
            'dropped_count': dropped_count,
            'finished_this_year': finished_this_year,
            'rated_count': len(rated),
            'avg_rating': avg_rating,
            'completion_rate': completion_rate,
            'unattributed_count': qs.filter(creator='').count(),
            'closed_years': closed_years,
            'form_stats': form_stats,
            'monthly_finished': MediaService._monthly_finished(qs, today),
        }

    @staticmethod
    def _monthly_finished(qs, today, months: int = 12):
        """近 N 个月「看完」的条数（含当月），按 `closed_on` 归月。

        🔴 只数 `finished`，不含 `dropped`：这张图画的是「这段时间看了多少」，
           弃剧不是看完了。要弃剧数上面四格里有。
        🔴 先按本地日分桶再统计，不逐月查库（12 次查询换一张小图不值得）。
        """
        keys = []
        year, month = today.year, today.month
        for _ in range(months):
            keys.append(f'{year:04d}-{month:02d}')
            month -= 1
            if month == 0:
                month = 12
                year -= 1
        keys.reverse()

        counts = dict.fromkeys(keys, 0)
        dates = qs.filter(
            status=MediaItem.STATUS_FINISHED, closed_on__isnull=False,
        ).values_list('closed_on', flat=True)
        for d in dates:
            key = f'{d.year:04d}-{d.month:02d}'
            if key in counts:
                counts[key] += 1

        return [{'month': k, 'count': counts[k]} for k in keys]

    # ── 主创榜 ────────────────────────────────────────────
    @staticmethod
    def creator_ranking():
        """按主创聚合「已看」的片 → 一张能答「这导演值不值得追」的榜。

        🔴 **按字面聚合，不拆分隔符、不做模糊匹配**：
           一格写了 `A / B` 就聚合成一个叫 `A / B` 的人。
           拆开只会造出两个「作品数为 0」的假导演（设计稿第 11 节第 16 条钉住这里）。
           这与书籍作者榜「去国籍前缀 / 去著译后缀」的做法**不同**，是刻意的：
           书籍那批数据是旧库导进来的脏名（`[美] X著；Y译`），
           影视从 0 条开始录，名字是人当场敲的 —— 该管的是「别敲成两个人」，
           靠录入时的名字补全（`names`）防分裂，不靠事后猜。

        🔴 `names` 是**另一个用途**：录入弹窗的名字补全。它含全部状态的主创，
           不只是进榜的 —— 否则「刚录第一部片，想补全时搜不到自己刚写的名字」。
        """
        qs = MediaItem.objects.filter(status__in=MediaItem.STATUS_CLOSED).order_by(
            '-closed_on', '-media_id',
        )

        grouped = defaultdict(list)
        unattributed_read_count = 0

        for item in qs:
            name = (item.creator or '').strip()
            if not name:
                unattributed_read_count += 1
                continue
            grouped[name].append(item)

        creators = []
        for name, items in grouped.items():
            rated = [i.rating for i in items if i.rating is not None]
            creators.append({
                'name': name,
                'read_count': len(items),
                'finished_count': sum(1 for i in items if i.status == MediaItem.STATUS_FINISHED),
                'dropped_count': sum(1 for i in items if i.status == MediaItem.STATUS_DROPPED),
                'rated_count': len(rated),
                'avg_rating': round(sum(rated) / len(rated), 1) if rated else None,
                'best_rating': max(rated) if rated else None,
                'items': [
                    {
                        'media_id': i.media_id,
                        'title': i.title,
                        'form': i.form,
                        'status': i.status,
                        'rating': i.rating,
                        'closed_on': i.closed_on,
                        'creator': i.creator,   # 原文（聚合键做过 strip，显示要用原文）
                    }
                    for i in items
                ],
            })

        def sort_key(item):
            qualified = item['rated_count'] >= CREATOR_RANK_MIN_RATED
            avg = item['avg_rating']
            return (
                0 if qualified else 1,
                0 if avg is not None else 1,
                -(avg or 0),
                -item['rated_count'],
                item['name'],
            )

        creators.sort(key=sort_key)
        qualified_count = sum(
            1 for c in creators if c['rated_count'] >= CREATOR_RANK_MIN_RATED
        )

        names = sorted({
            (n or '').strip()
            for n in MediaItem.objects.values_list('creator', flat=True)
            if (n or '').strip()
        })

        return {
            'min_rated': CREATOR_RANK_MIN_RATED,
            'unattributed_label': UNATTRIBUTED_LABEL,
            'summary': {
                'creator_count': len(creators),
                'qualified_count': qualified_count,
                'single_count': len(creators) - qualified_count,
                'unattributed_read_count': unattributed_read_count,
            },
            'names': names,
            'creators': creators,
        }
