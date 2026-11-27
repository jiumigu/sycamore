# v3.66.1 数字资产：旧「文件资源索引」两表退役（代码 + 库 + 元数据一起）。
#
# 为什么删：2026-10 建的两张表，12 个字段里有 5 个只有扫描器能填，而扫描器
# 从未实现 ⇒ `attention_map` 全落 gray；全表实际只有 1 条测试残留
# （`test.txt` / `/tmp/test.txt`，2026-05-08 造）。v3.66.0 已改判为「判决台账」
# （`dams_media` / `dams_resource` / `dams_action`），旧路径零引用。
#
# 顺序不能反：`dams_access_log.file_id` 外键指向 `dams_file_resource`，
# 先删被引用方 MySQL 会直接报错（errno 1217 / 3730）。
#
# ⚠️ 这一步会 DROP 两张表，上面那 1 条记录一并消失。执行前若要留存：
#
#   mysqldump -h127.0.0.1 -uroot -p sycamore \
#     dams_file_resource dams_access_log > db_backups/dams_legacy_20261122.sql
#
# 反向迁移只能把**空表结构**建回来，数据不回来 —— 这是 DROP 的固有性质，
# 不是这里省了什么。

from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('dams', '0003_dams_verdict_ledger'),
    ]

    operations = [
        migrations.DeleteModel(name='DamsAccessLog'),
        migrations.DeleteModel(name='DamsFileResource'),
    ]
