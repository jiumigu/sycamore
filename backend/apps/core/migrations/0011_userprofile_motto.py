from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0010_db_comments'),
    ]

    operations = [
        migrations.AddField(
            model_name='userprofile',
            name='motto',
            field=models.CharField(default='', max_length=200, blank=True, verbose_name='系统宣言'),
        ),
    ]
