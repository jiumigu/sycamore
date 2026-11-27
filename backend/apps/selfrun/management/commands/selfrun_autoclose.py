"""到期自动归档（把「已结束、且有数据」的周定格），可挂 cron。

用法：

    python manage.py selfrun_autoclose              # 按各阶段开关执行
    python manage.py selfrun_autoclose --dry-run    # 只列出会归哪几期，不写库
    python manage.py selfrun_autoclose --force      # 忽略开关强制补（仍不碰月）

为什么要有它：网页上的触发点是「打开历史复盘页」（`GET /periods/pending/`）。
可如果一整周都没打开过，那一周就一直欠着 —— 命令给它一个**不依赖前端**的入口，
与 `generate_notifications` 是同一个理由（那两个都是「没人看就不该停」的事）。

🔴 只补周、不碰月：月度档位只来自三问，自动答题 = 替你做判断。
🔴 默认尊重阶段上的 `auto_close_missed` 开关；`--force` 只在本进程内存里临时打开，
   **不写回库**（不 save），所以不会顺手把用户的开关改掉。
🔴 `--dry-run` 一行都不写：它只列 `pending_periods()` 的结果。
"""
from django.core.management.base import BaseCommand

from apps.selfrun import services
from apps.selfrun.constants import STAGE_KIND_RUN
from apps.selfrun.models import SelfRunStage


class Command(BaseCommand):
    help = '到期自动归档：把已结束、且有数据的周定格（只补周，不碰月）'

    def add_arguments(self, parser):
        parser.add_argument(
            '--dry-run', action='store_true', help='只列出会归档哪几期，不写库',
        )
        parser.add_argument(
            '--force', action='store_true',
            help='忽略阶段上的「到期自动归档」开关（仍只补周）',
        )

    def handle(self, *args, **options):
        dry = options['dry_run']
        closed_total = skipped_total = 0
        stages = SelfRunStage.objects.filter(status='active', stage_kind=STAGE_KIND_RUN)

        for stage in stages:
            on = stage.auto_close_missed
            if not on and not options['force']:
                continue

            if dry:
                for item in services.pending_periods(stage, period_types=('weekly',)):
                    self.stdout.write(
                        f"[dry] {stage.name} · {item['period_key']}"
                        f"（{item['period_start']} ~ {item['period_end']}，"
                        f"已过 {item['days_over']} 天）"
                    )
                continue

            # 🔴 `--force` 只在内存里临时打开：`auto_close_due` 读的是这个属性，
            #    不 save ⇒ 不会把用户的开关持久化改掉
            stage.auto_close_missed = True
            try:
                result = services.auto_close_due(stage)
            finally:
                stage.auto_close_missed = on

            for key in result['closed']:
                self.stdout.write(self.style.SUCCESS(f'已归档 {stage.name} · {key}'))
            for item in result['skipped']:
                self.stdout.write(self.style.WARNING(
                    f"跳过 {stage.name} · {item['period_key']}（{item['reason']}）",
                ))
            closed_total += len(result['closed'])
            skipped_total += len(result['skipped'])

        if dry:
            self.stdout.write('（--dry-run，未写任何数据）')
        else:
            self.stdout.write(f'合计：归档 {closed_total} 期，跳过 {skipped_total} 期')
