from django.db import models

from . import constants


class VocabGap(models.Model):
    """糙话 / 用场：一句你平时会说的糙话（如「挺累的」），词可以挂到它下面。

    🔴 糙话**不是**入库门槛：词先入库，糙话是「它替掉哪句我常说的话」的选填挂钩。
       只由「记词时新建」或「给词挂钩时新建」产生。
    🔴 不落状态：`in_ready` / `is_complete` 都由后端从词派生（services 唯一实现）。
    🔴 不加唯一约束：`rough` 是用户能改的字段，不能拿来当去重键。
    """

    gap_id = models.AutoField(primary_key=True, verbose_name='编号')
    rough = models.CharField(
        max_length=200, verbose_name='糙话',
        help_text='你平时会说的那句话，如：挺累的 / 帮助很大',
    )
    user_id = models.IntegerField(default=1, verbose_name='用户ID（预留）')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='创建时间')
    updated_at = models.DateTimeField(auto_now=True, verbose_name='更新时间')

    class Meta:
        db_table = 'vocab_gap'
        db_table_comment = ('用词·糙话：一句常说的糙话（用场）；词可挂在其下，'
                            '状态由名下词派生，本身不落状态')
        ordering = ['-created_at', '-gap_id']
        verbose_name = '糙话'
        verbose_name_plural = '糙话'

    def __str__(self):
        return self.rough


class VocabEntry(models.Model):
    """词：书里遇到的一个生词 / 搭配；可挂到一句糙话下（`gap` 可空 = 没挂钩）。

    🔴 入库门槛只有「词 + 出处」（source 或 quote 至少一项），糙话留空也能存；
       糙话留空 = 收录词（可只是从没见过的事物/名字，不催挂、不休眠）。
    🔴 `used_now` 不要求糙话：收录词哪天写作用上了也能点「用过了」（active 且无 gap）。
    🔴 状态在词上：doubtful / ready / active 落库；dormant 是派生态（ready 且
       `now − ready_at > 14 天`），不落库，无定时任务，GET 不写库。
    🔴 `ready` 必有 `gap`（不变量，services 维护）；`ready_at` 不拿 updated_at——
       改一个字就把休眠钟拨回去等于静默续期。
    🔴 不加唯一约束（term 可改）；同糙话不重复挂同词由写序列化器校验。
    """

    entry_id = models.AutoField(primary_key=True, verbose_name='编号')
    gap = models.ForeignKey(
        VocabGap, null=True, blank=True, on_delete=models.SET_NULL,
        related_name='entries', verbose_name='糙话（用场）',
        help_text='它替掉哪句糙话；null = 没挂钩',
    )
    term = models.CharField(
        max_length=100, verbose_name='词',
        help_text='一格只放一个词/搭配，如：倦怠 / 心力交瘁',
    )
    reading = models.CharField(
        max_length=100, blank=True, default='', verbose_name='读音',
        help_text='读音备忘（拼音/同音字都可），如：chī xiāo；不知道可空着',
    )
    example = models.TextField(blank=True, default='', verbose_name='例句')
    source = models.CharField(
        max_length=200, blank=True, default='', verbose_name='出处',
        help_text='书名 / 文章 / 人',
    )
    quote = models.ForeignKey(
        'toolkit.Quote', null=True, blank=True, on_delete=models.SET_NULL,
        related_name='vocab_entries', verbose_name='摘录馆原句',
        help_text='出自摘录馆某条时挂上，不复制原句',
    )
    status = models.CharField(
        max_length=10, choices=constants.STATUS_CHOICES,
        default=constants.STATUS_DOUBTFUL, verbose_name='状态',
    )
    ready_at = models.DateTimeField(null=True, blank=True, verbose_name='进入待用的时刻')
    used_at = models.DateTimeField(null=True, blank=True, verbose_name='用过了的时刻')
    user_id = models.IntegerField(default=1, verbose_name='用户ID（预留）')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='创建时间')
    updated_at = models.DateTimeField(auto_now=True, verbose_name='更新时间')

    class Meta:
        db_table = 'vocab_entry'
        db_table_comment = ('用词·词条：读书遇到的生词/搭配 + 出处（书名或摘录）+ 可空的糙话挂钩；'
                            '状态 doubtful/ready/active 落库，休眠由 ready_at 派生')
        ordering = ['-created_at', '-entry_id']
        verbose_name = '词'
        verbose_name_plural = '词'

    def __str__(self):
        return self.term
