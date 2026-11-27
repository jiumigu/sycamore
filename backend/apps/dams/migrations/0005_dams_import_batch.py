# v3.66.8 数字资产：每次导入落一条「对账批次」。
#
# 为什么加表：此前「清理记录」只有逐条 `vanished` 路径，既答不出
# 「这次少了多少文件」，更答不出「这次新增了多少文件」——
# 新增的路径只落在 `dams_resource` 里，没有任何留痕载体。
#
# `dams_action` 同时补三列：
#   · `batch_id`  —— 把一次导入产生的「已不在」归到同一批
#   · `file_count` / `size_mb` —— 动作发生那一刻的快照。
#     不读资源行：路径重新出现后 `dams_resource.file_count` 会被重扫覆盖，
#     历史流水跟着变，等于「同一条记录昨天说带走 30 个文件、今天说 3 个」。
#
# ⚠️ 全为 ADD COLUMN / CREATE TABLE，不改不删既有数据；`freed_mb` 只是补注释。
# 旧 `vanished` 行 `batch_id` 为空 —— 那是升级前导入的，无批次可归，前端单独说明。

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('dams', '0004_retire_legacy_tables'),
    ]

    operations = [
        migrations.AddField(
            model_name='damsaction',
            name='file_count',
            field=models.IntegerField(blank=True, db_comment='动作发生时的文件数快照；不随后续重扫变化', null=True, verbose_name='涉及文件数'),
        ),
        migrations.AddField(
            model_name='damsaction',
            name='size_mb',
            field=models.FloatField(blank=True, db_comment='动作发生时的递归大小快照；不随后续重扫变化', null=True, verbose_name='涉及大小(MB)'),
        ),
        migrations.AlterField(
            model_name='damsaction',
            name='freed_mb',
            field=models.FloatField(blank=True, db_comment='只有「清理」才填：真删掉之后腾出的空间。已不在 ≠ 腾出', null=True, verbose_name='腾出(MB)'),
        ),
        migrations.CreateModel(
            name='DamsImportBatch',
            fields=[
                ('id', models.AutoField(auto_created=True, db_comment='主键', primary_key=True, serialize=False, verbose_name='ID')),
                ('root_label', models.CharField(blank=True, db_comment='盘标签', default='', help_text='清单自称来自哪个盘（E:）。空 = 旧脚本产物，没有盘标签', max_length=16, verbose_name='盘标签')),
                ('prefix', models.CharField(blank=True, db_comment='路径前缀', default='', help_text='导入时拼在 rel_path 前面的部分（E:/）。空 = 按介质根原样落库', max_length=32, verbose_name='路径前缀')),
                ('scope', models.CharField(blank=True, db_comment='比对范围', default='', help_text='这份清单覆盖的范围；差异只与这一段里的旧记录比，盘上其余部分不动', max_length=512, verbose_name='比对范围')),
                ('scanned_at', models.DateTimeField(blank=True, db_comment='清单扫描时间', help_text='清单自己带的时点。解析不出/没带就是空，不拿导入时间冒充', null=True, verbose_name='清单扫描时间')),
                ('imported_at', models.DateTimeField(auto_now_add=True, db_comment='导入时间', verbose_name='导入时间')),
                ('entry_count', models.IntegerField(db_comment='清单条目数', default=0, verbose_name='清单条目数')),
                ('added_items', models.IntegerField(db_comment='新增条数', default=0, verbose_name='新增条数')),
                ('added_files', models.IntegerField(blank=True, db_comment='新增文件数', null=True, verbose_name='新增文件数')),
                ('added_mb', models.FloatField(blank=True, db_comment='新增大(MB)', null=True, verbose_name='新增大(MB)')),
                ('removed_items', models.IntegerField(db_comment='消失条数', default=0, verbose_name='消失条数')),
                ('removed_files', models.IntegerField(blank=True, db_comment='消失文件数', null=True, verbose_name='消失文件数')),
                ('removed_mb', models.FloatField(blank=True, db_comment='消失大(MB)', null=True, verbose_name='消失大(MB)')),
                ('changed_items', models.IntegerField(db_comment='变化条数', default=0, verbose_name='变化条数')),
                ('unchanged_items', models.IntegerField(db_comment='未变条数', default=0, verbose_name='未变条数')),
                ('media', models.ForeignKey(db_column='media_id', db_comment='所在介质', on_delete=django.db.models.deletion.PROTECT, related_name='import_batches', to='dams.damsmedia', verbose_name='所在介质')),
            ],
            options={
                'verbose_name': '导入批次',
                'verbose_name_plural': '导入批次',
                'db_table': 'dams_import_batch',
                'db_table_comment': '一次导入的对账结果：只记本次多了/少了多少，判决不在这里',
                'ordering': ['-imported_at', '-id'],
                'managed': True,
            },
        ),
        migrations.AddField(
            model_name='damsaction',
            name='batch',
            field=models.ForeignKey(blank=True, db_column='batch_id', db_comment='导入批次', help_text='系统推断的动作（已不在）挂到产生它的那次导入；人做的动作不挂。批次没了流水还在 —— 动作是事实，批次只是上下文', null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='actions', to='dams.damsimportbatch', verbose_name='导入批次'),
        ),
        migrations.AddIndex(
            model_name='damsimportbatch',
            index=models.Index(fields=['media', 'imported_at'], name='idx_dams_batch_media_time'),
        ),
    ]
