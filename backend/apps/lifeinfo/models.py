from django.db import models

from . import constants


class LifeInfoItem(models.Model):
    """生活资料：需要时能瞬间查到的一条个人信息。

    🔴 这是**资料**，不是档案、账本、关系：
       - 一条 = 一个信息点（一个账号 / 一个号码 / 一个地址），
         这样搜索命中的就是你要抄走的那串字；
       - 低频写入、偶尔急需、按名字精确查 ⇒ 没有统计、没有状态机、没有图表。

    🔴 **只存「账号是什么」，不存密码 / 验证码 / 密钥**：
       凭据需要加密与访问审计，性质完全不同。模型里刻意没有 password 字段，
       页面与 API 也不出现，从根上挡住凭据混进资料表。

    🔴 不加唯一约束：`title`（称呼）是用户能改的字段，拿它当去重键违反
       「幂等键不建在可改字段上」；两个人都叫「张三」、各有不同号码是合法的。
    """

    item_id = models.AutoField(primary_key=True, verbose_name='编号')
    title = models.CharField(
        max_length=200, verbose_name='名称',
        help_text='你记得的那个名字，如：电费缴费账号 / 张三 / 老家地址',
    )
    kind = models.CharField(
        max_length=20, choices=constants.KIND_CHOICES,
        default=constants.KIND_OTHER, verbose_name='类型',
    )
    # TextField：地址可能长，不用 CharField(200) 卡住。
    value = models.TextField(verbose_name='内容')
    note = models.TextField(blank=True, default='', verbose_name='备注')
    tags = models.CharField(max_length=200, blank=True, default='', verbose_name='标签')
    user_id = models.IntegerField(default=1, verbose_name='用户ID（预留）')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='创建时间')
    updated_at = models.DateTimeField(auto_now=True, verbose_name='更新时间')

    class Meta:
        db_table = 'lifeinfo_item'
        db_table_comment = ('生活资料库：一条=一个信息点（账号/联系方式/地址/证件/其他）；'
                            '只存信息本身不存密码；按名称或关键词检索，无统计口径')
        ordering = ['-created_at', '-item_id']
        verbose_name = '生活资料'
        verbose_name_plural = '生活资料'

    def __str__(self):
        return self.title
