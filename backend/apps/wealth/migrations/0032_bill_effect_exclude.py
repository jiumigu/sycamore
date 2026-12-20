# 为外部表 wealth_bill_list 增加 effect（消费效果）与 exclude_from_period（不计入归属期）两列，
# 并把旧的 period_tag='不计入' 迁移为「为自己 + exclude_from_period=1」。
#
# managed=False 表：迁移不自动建列，需 ① 下方 RunSQL 在开发库执行 ② conftest 同步镜像 DDL。
# 统计口径不变的关键：改前「为自己净消耗」= period_tag='为自己'，
# 改后 = period_tag='为自己' AND exclude_from_period=0 —— 旧「不计入」迁成
# 「为自己 + exclude=1」后仍被排除，三个集合逐行等价，余额/日均/撑到哪天一个不变。

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('wealth', '0031_charset_utf8mb4'),
    ]

    operations = [
        migrations.RunSQL(
            sql="""
                ALTER TABLE wealth_bill_list
                ADD COLUMN effect VARCHAR(10) NULL
                COMMENT '消费效果(旺自己/克自己)'
            """,
            reverse_sql="ALTER TABLE wealth_bill_list DROP COLUMN effect",
        ),
        migrations.RunSQL(
            sql="""
                ALTER TABLE wealth_bill_list
                ADD COLUMN exclude_from_period TINYINT(1) NOT NULL DEFAULT 0
                COMMENT '不计入3年归属期'
            """,
            reverse_sql="ALTER TABLE wealth_bill_list DROP COLUMN exclude_from_period",
        ),
        # 数据迁移：旧「不计入」→「为自己 + 不计入开关开」。反向迁移会把「为自己且不计入」
        # 的账折回 period_tag='不计入'（best-effort，迁移后新增的同形态账也会被折回，可接受）。
        migrations.RunSQL(
            sql="""
                UPDATE wealth_bill_list
                SET exclude_from_period = 1, period_tag = '为自己'
                WHERE period_tag = '不计入'
            """,
            reverse_sql="""
                UPDATE wealth_bill_list
                SET period_tag = '不计入', exclude_from_period = 0
                WHERE exclude_from_period = 1 AND period_tag = '为自己'
            """,
        ),
        migrations.AddField(
            model_name='WealthBillList',
            name='effect',
            field=models.CharField(
                blank=True, max_length=10, null=True,
                verbose_name='消费效果(旺自己/克自己)',
            ),
        ),
        migrations.AddField(
            model_name='WealthBillList',
            name='exclude_from_period',
            field=models.BooleanField(default=False, verbose_name='不计入3年归属期'),
        ),
    ]
