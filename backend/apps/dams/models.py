"""数字资产 —— 判决台账。

判据：人只能对「一批」下判断，不能对五万个文件下判断。
所以判决单位是**目录**，判决与动作**分表**（「我认为该清」和「我把它清了」是两件事）。

旧模型（`DamsFileResource` / `DamsAccessLog`，2026-10 建、全表 1 条记录）
已于 v3.66.1 从代码和库里一并退役（迁移 `0004_retire_legacy_tables`）。
"""

from django.db import models
from django.utils import timezone

from .constants import (
    IMPORTANCE_CHOICES,
    IMPORTANCE_NORMAL,
    KIND_CHOICES,
    MEDIA_TYPE_CHOICES,
    SCAN_MODE_CHOICES,
    VERDICT_CHOICES,
)


# ══════════════════════════════════════════════════════════════════
# 新表（v3.66.0）
# ══════════════════════════════════════════════════════════════════


class DamsMedia(models.Model):
    """介质：数据存在哪块盘 / 哪台机器上。

    `scan_mode` 与 `can_write` 必须拆开：旧硬盘是 NTFS，macOS 能读不能写
    ⇒「能扫」但「不能执行删除」。一个枚举装不下四种组合。
    """

    name = models.CharField(max_length=100, verbose_name='名称')
    media_type = models.CharField(
        max_length=20, choices=MEDIA_TYPE_CHOICES, default='external', verbose_name='类型',
    )
    identity = models.CharField(
        max_length=200, blank=True, default='', verbose_name='标识',
        help_text='序列号，或「容量 + 购入年」。没有就留空，不强制',
    )
    capacity_gb = models.FloatField(null=True, blank=True, verbose_name='容量(GB)')
    free_gb = models.FloatField(null=True, blank=True, verbose_name='剩余(GB)')
    scan_mode = models.CharField(
        max_length=20, choices=SCAN_MODE_CHOICES, default='export', verbose_name='取数方式',
        help_text='direct 直接扫 / export 靠导出清单 / manual 只能手填',
    )
    can_write = models.BooleanField(
        default=False, verbose_name='本机可写',
        help_text='能否在跑 Sycamore 的这台机器上对它执行删除',
    )
    is_single_point = models.BooleanField(
        default=True, verbose_name='单点介质',
        help_text='这块介质没了，上面的东西是否就没了。决定风险清单，不是备注',
    )
    is_primary = models.BooleanField(
        default=False, verbose_name='主介质',
        help_text='这块盘是「正本」所在，里面的内容要跟踪备份；没开的盘是备份仓库，不单独跟踪',
    )
    is_available = models.BooleanField(default=True, verbose_name='当前可用')
    last_scanned_at = models.DateField(null=True, blank=True, verbose_name='最后扫描')
    note = models.CharField(max_length=300, blank=True, default='', verbose_name='备注')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='创建时间')
    updated_at = models.DateTimeField(auto_now=True, verbose_name='更新时间')

    class Meta:
        managed = True
        db_table = 'dams_media'
        db_table_comment = '介质：数据存在哪；拆 scan_mode 与 can_write 两个轴'
        verbose_name = '介质'
        verbose_name_plural = '介质'
        ordering = ['id']

    def __str__(self):
        return self.name


class DamsResource(models.Model):
    """资源：一个目录（或单文件），判决的单位。

    `verdict` 只存**自己判的**。继承来的结论在 API 层算（`effective`），不落库 ——
    同一事实两处存，父目录一改就要级联刷新，必然有一处漏。
    """

    media = models.ForeignKey(
        DamsMedia, on_delete=models.PROTECT, related_name='resources',
        db_column='media_id', verbose_name='所在介质',
    )
    rel_path = models.CharField(
        max_length=512, verbose_name='相对路径',
        help_text='相对介质根的路径，如「影视/漫长的季节」。不存绝对路径：换机后它是死字符串',
    )
    title_key = models.CharField(
        max_length=255, blank=True, default='', verbose_name='归一化名',
        help_text='查重唯一靠它。判过之后必须可搜，否则 purge 记录等于不存在',
    )
    kind = models.CharField(
        max_length=10, choices=KIND_CHOICES, default='dir', verbose_name='形态',
    )
    size_mb = models.FloatField(null=True, blank=True, verbose_name='递归大小(MB)')
    own_size_mb = models.FloatField(null=True, blank=True, verbose_name='直接大小(MB)')
    file_count = models.IntegerField(null=True, blank=True, verbose_name='文件数')
    last_modified_on = models.DateField(null=True, blank=True, verbose_name='最后修改')

    importance = models.CharField(
        max_length=10, choices=IMPORTANCE_CHOICES, default=IMPORTANCE_NORMAL,
        verbose_name='重要程度',
        help_text='这段数据多重要，决定要不要盯备份。与判决正交：判「留」的也可能「无所谓备份」',
    )
    verdict = models.CharField(
        max_length=20, choices=VERDICT_CHOICES, default='unjudged', verbose_name='判决',
    )
    verdict_reason = models.CharField(
        max_length=300, blank=True, default='', verbose_name='判决理由',
    )
    decided_on = models.DateField(null=True, blank=True, verbose_name='判决日期')
    review_on = models.DateField(
        null=True, blank=True, verbose_name='复查日',
        help_text='defer 必填。没有复查日的待定等于永远留着',
    )

    first_seen = models.DateField(default=timezone.localdate, verbose_name='首次登记')
    last_scanned = models.DateField(null=True, blank=True, verbose_name='最后扫描')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='创建时间')
    updated_at = models.DateTimeField(auto_now=True, verbose_name='更新时间')

    class Meta:
        managed = True
        db_table = 'dams_resource'
        db_table_comment = '资源：判决单位；verdict 只存自己判的，继承在接口层算'
        verbose_name = '资源'
        verbose_name_plural = '资源'
        ordering = ['-size_mb', 'rel_path']
        constraints = [
            models.UniqueConstraint(fields=['media', 'rel_path'], name='uniq_dams_media_path'),
        ]
        indexes = [
            models.Index(fields=['media', 'verdict'], name='idx_dams_media_verdict'),
            models.Index(fields=['title_key'], name='idx_dams_title_key'),
        ]

    def __str__(self):
        return f'{self.media_id}:{self.rel_path}'


class DamsImportBatch(models.Model):
    """一次「导入清单」的对账结果。

    🔴 为什么必须单独一张表：**「新增」在别处没有任何留痕**。
       `DamsAction` 只在路径消失时写一行，新增的路径只落在 `DamsResource`
       里，事后无法回答「这次导入到底多了几条、多了多少个文件」。
       而「少了多少」也只有一条条路径，没有合计。

    口径（每个数只在 `services.import_manifest()` 算一次）：
      · `*_items` 是**条数**（台账行数），`*_files` 是**文件数**。
        两个都留：一条目录可能是 5000 个文件，条数当文件数用会差三个数量级。
      · 文件数只对「上层条目」求和：父目录的 `file_count` 已含子目录，
        父子都加会把同一批文件算两三遍。
      · 拿不到就是 `null`，不写 0 —— 0 会被读成「这次一个文件都没变」。
      · 三条成因互斥、可加：`新增`（整条路径出现）+ `不再出现`（整条路径消失）
        + `目录内增减`（路径还在、里面的数变了）。三者的文件数之和 = `net_files`。
        目录被整个删掉时，父目录的 `file_count` 也会跟着降；那部分**只归**「不再出现」，
        从父目录的增量里扣掉，否则同一条文件的消失会被记两次（§200）。
    """

    media = models.ForeignKey(
        'DamsMedia', on_delete=models.PROTECT, related_name='import_batches',
        db_column='media_id', verbose_name='所在介质',
    )
    root_label = models.CharField(
        max_length=16, blank=True, default='', verbose_name='盘标签',
        help_text='清单自称来自哪个盘（E:）。空 = 旧脚本产物，没有盘标签',
    )
    prefix = models.CharField(
        max_length=32, blank=True, default='', verbose_name='路径前缀',
        help_text='导入时拼在 rel_path 前面的部分（E:/）。空 = 按介质根原样落库',
    )
    scope = models.CharField(
        max_length=512, blank=True, default='', verbose_name='比对范围',
        help_text='这份清单覆盖的范围；差异只与这一段里的旧记录比，盘上其余部分不动',
    )
    scanned_at = models.DateTimeField(
        null=True, blank=True, verbose_name='清单扫描时间',
        help_text='清单自己带的时点。解析不出/没带就是空，不拿导入时间冒充',
    )
    imported_at = models.DateTimeField(auto_now_add=True, verbose_name='导入时间')

    entry_count = models.IntegerField(default=0, verbose_name='清单条目数')
    added_items = models.IntegerField(default=0, verbose_name='新增条数')
    added_files = models.IntegerField(null=True, blank=True, verbose_name='新增文件数')
    added_mb = models.FloatField(null=True, blank=True, verbose_name='新增大(MB)')
    removed_items = models.IntegerField(default=0, verbose_name='消失条数')
    removed_files = models.IntegerField(null=True, blank=True, verbose_name='消失文件数')
    removed_mb = models.FloatField(null=True, blank=True, verbose_name='消失大(MB)')
    changed_items = models.IntegerField(default=0, verbose_name='变化条数')
    unchanged_items = models.IntegerField(default=0, verbose_name='未变条数')

    # 🔴 0006：v3.67.0 之前只有「新增 / 不再出现」，两条都是**路径级**。
    #    目录还在、里面的文件被删掉一部分 ⇒ 两边都是 0，净变化也是 0，
    #    看着像「这次什么都没变」。用户在 2026-11-24 就是被这个骗了。
    net_files = models.IntegerField(
        null=True, blank=True, verbose_name='净变化文件数',
        help_text='三条成因相加：新增 − 不再出现 + 目录内变多 − 目录内变少；唯一合计',
    )
    net_mb = models.FloatField(null=True, blank=True, verbose_name='净变化大小(MB)')
    shrunk_files = models.IntegerField(
        null=True, blank=True, verbose_name='目录内变少文件数',
        help_text='路径还在、里面文件变少的部分；已扣掉「整条消失」与「整条新增」的子路径，不与另两栏重复',
    )
    shrunk_mb = models.FloatField(null=True, blank=True, verbose_name='目录内变少(MB)')
    grown_files = models.IntegerField(null=True, blank=True, verbose_name='目录内变多文件数')
    grown_mb = models.FloatField(null=True, blank=True, verbose_name='目录内变多(MB)')
    changed_rows = models.JSONField(
        default=list, blank=True, verbose_name='目录内变化明细',
        help_text='[{rel_path, before_files, after_files, delta_files, ...}]，最多 200 条，按变化量排序',
    )

    class Meta:
        managed = True
        db_table = 'dams_import_batch'
        db_table_comment = '一次导入的对账结果：只记本次多了/少了多少，判决不在这里'
        verbose_name = '导入批次'
        verbose_name_plural = '导入批次'
        ordering = ['-imported_at', '-id']
        indexes = [
            models.Index(fields=['media', 'imported_at'], name='idx_dams_batch_media_time'),
        ]

    def __str__(self):
        return f'batch {self.pk} @ {self.media_id} {self.scope}'


class DamsAction(models.Model):
    """动作流水：只追加。接口不提供 PUT / PATCH / DELETE —— 能改的就不叫留痕。"""

    ACTION_CHOICES = [
        ('scan', '扫描'),
        ('decide', '判决'),
        ('purge', '清理'),
        ('restore', '恢复'),
        ('copy', '复制'),
        ('archive', '归档'),
        ('reacquire', '改判回留'),
        ('vanished', '已不在'),
    ]

    resource = models.ForeignKey(
        DamsResource, on_delete=models.PROTECT, related_name='actions',
        db_column='resource_id', verbose_name='资源',
    )
    action = models.CharField(max_length=20, choices=ACTION_CHOICES, verbose_name='动作')
    batch = models.ForeignKey(
        'DamsImportBatch', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='actions', db_column='batch_id', verbose_name='导入批次',
        help_text='系统推断的动作（已不在）挂到产生它的那次导入；人做的动作不挂。'
                  '批次没了流水还在 —— 动作是事实，批次只是上下文',
    )
    acted_on = models.DateField(default=timezone.localdate, verbose_name='发生日')
    freed_mb = models.FloatField(
        null=True, blank=True, verbose_name='腾出(MB)',
        db_comment='只有「清理」才填：真删掉之后腾出的空间。已不在 ≠ 腾出',
    )
    file_count = models.IntegerField(
        null=True, blank=True, verbose_name='涉及文件数',
        db_comment='动作发生时的文件数快照；不随后续重扫变化',
    )
    size_mb = models.FloatField(
        null=True, blank=True, verbose_name='涉及大小(MB)',
        db_comment='动作发生时的递归大小快照；不随后续重扫变化',
    )
    note = models.CharField(max_length=300, blank=True, default='', verbose_name='备注')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='创建时间')

    class Meta:
        managed = True
        db_table = 'dams_action'
        db_table_comment = '动作流水：只追加；是否已清理由它反推，不存布尔'
        verbose_name = '动作'
        verbose_name_plural = '动作'
        ordering = ['-acted_on', '-id']
        indexes = [
            models.Index(fields=['action', 'acted_on'], name='idx_dams_action_type_day'),
        ]

    def __str__(self):
        return f'{self.action} {self.resource_id} @ {self.acted_on}'
