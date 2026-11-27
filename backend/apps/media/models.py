from datetime import date

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class MediaItem(models.Model):
    """影视观看记录：电影 / 剧集的全生命周期（想看 → 在看 → 看完 / 弃剧）。

    🔴 **形态只有两个值**（`movie` / `series`），它只决定「有没有集数」。
       纪录片 / 综艺 / 动漫是**内容**上的区别，写进 `tags` ——
       五个并排塞进一个下拉，一定会出现「纪录片电影无处可放」
       （= 枚举混不同质 ⇒ 成兜底桶，v3.64.79 书籍状态就是这么坏掉的）。

    🔴 `creator` 是**聚合键**，只放一个人：电影/剧集填导演，动漫填监督或原作者。
       写「A / B」会让榜上出现一个叫「A / B」的人，A 和 B 各自的作品数都是 0 ——
       这种错不报错，只会让榜单静默少两个人。联合执导、主演一律进 `tags`。

    🔴 不加唯一约束：片名是用户能改的字段，拿它当去重键违反「幂等键不建在可改字段上」；
       何况同名不同年版（《沙丘》1984 / 2021）、同一部重看都是合法的。
       去重靠**创建时提示**（同形态 + 同名），不靠数据库拦。

    🔴 `to_watch` 不是「读过」：主创榜与完成率的分母都不含它 ——
       想看清单里堆 50 部，不该把完成率稀释成 2%。
    """

    # ── 形态（结构轴，只决定有没有集数）────────────────────
    FORM_MOVIE = 'movie'
    FORM_SERIES = 'series'
    FORM_CHOICES = [
        (FORM_MOVIE, '电影'),
        (FORM_SERIES, '剧集'),
    ]

    # ── 状态（唯一一个维度：生命周期）──────────────────────
    STATUS_TO_WATCH = 'to_watch'
    STATUS_WATCHING = 'watching'
    STATUS_FINISHED = 'finished'
    STATUS_DROPPED = 'dropped'
    STATUS_CHOICES = [
        (STATUS_TO_WATCH, '想看'),
        (STATUS_WATCHING, '在看'),
        (STATUS_FINISHED, '看完'),
        (STATUS_DROPPED, '弃剧'),
    ]

    # 「在看」**只算 watching**，不含 to_watch。
    # ⚠️ 这份元组是唯一口径：页面与统计都从这取，别在视图里各写一份
    #    （书籍 v3.64.79 就是两处 map 只改了一份，二刷的书从统计里静默消失）。
    STATUS_ACTIVE = (STATUS_WATCHING,)

    # 「已看」= 看完 + 弃剧。主创榜的分母、完成率的分子与分母都只认这两个。
    STATUS_CLOSED = (STATUS_FINISHED, STATUS_DROPPED)

    media_id = models.AutoField(primary_key=True, verbose_name='编号')
    title = models.CharField(max_length=255, verbose_name='片名')
    creator = models.CharField(max_length=120, blank=True, default='', verbose_name='主创',
        help_text='电影/剧集填导演，动漫填监督或原作者；只填最主要那一位')
    form = models.CharField(max_length=10, choices=FORM_CHOICES, default=FORM_MOVIE, verbose_name='形态')
    status = models.CharField(max_length=15, choices=STATUS_CHOICES, default=STATUS_TO_WATCH,
                              verbose_name='状态')
    # 1–5；`null` = 未评。**没有 0 分** —— 书籍的 0 是「禁止阅读」，影视没有这个语义。
    rating = models.IntegerField(
        null=True, blank=True, verbose_name='评分',
        validators=[MinValueValidator(1), MaxValueValidator(5)],
        help_text='1–5 星；留空 = 还没评',
    )
    # 集数只对 `series` 有意义；形态改成 movie 时**不清空**，只是不显示。
    # ⚠️ 凡是用到集数的统计必须先按 `form=series` 过滤，否则改过形态的行会把脏数据带进来。
    episodes_total = models.IntegerField(null=True, blank=True, verbose_name='共几集',
        validators=[MinValueValidator(0)])
    episodes_seen = models.IntegerField(null=True, blank=True, verbose_name='看到第几集',
        validators=[MinValueValidator(0)],
        help_text='`null` = 没填，`0` = 一集没看（刚点开）—— 两件事')
    note = models.TextField(blank=True, default='', verbose_name='一句话')
    started_on = models.DateField(null=True, blank=True, verbose_name='开看那天')
    closed_on = models.DateField(null=True, blank=True, verbose_name='结束那天',
        help_text='看完或弃剧那天；只有 finished / dropped 才有值')
    tags = models.CharField(max_length=200, blank=True, default='', verbose_name='标签')
    created_at = models.DateField(default=date.today, verbose_name='创建日期')
    updated_at = models.DateField(auto_now=True, verbose_name='更新日期')
    user_id = models.IntegerField(null=True, blank=True, verbose_name='用户ID（预留）')

    class Meta:
        db_table = 'media_item'
        db_table_comment = ('影视观看记录：电影/剧集的生命周期（想看→在看→看完/弃剧）；'
                            '形态只分 movie/series，品类走 tags；主创为聚合键（一格一人）')
        # 最近动的排前面：记完一部想立刻在列表顶上看到它。
        # `updated_at` 只到日，同一天的靠 `-media_id` 兜底（别依赖数据库默认顺序）。
        ordering = ['-updated_at', '-media_id']
        verbose_name = '影视记录'
        verbose_name_plural = '影视记录'

    @property
    def is_closed(self):
        """已看：看完或弃剧。"""
        return self.status in self.STATUS_CLOSED

    def __str__(self):
        return f'{self.title} - {self.creator}'
