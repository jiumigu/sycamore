"""把目标的存储进度同步为账本口径（可复算）

背景：`goals_goal.progress_percentage` 是派生值的缓存，但历史上有两条路
没把父目标的进度带上来，库里出现了「存储值 ≠ 账本值」：
  - `#53 2026年关键事项`：存 33%，账本（里程碑 2/5）40%
  - 口径调整（2026-12-20）：自身里程碑优先于子目标平均，
    `#52 一月一城` 由 100%（被子目标顶满）修回 1/6 = 16%

用法：
    python manage.py sync_goal_progress --dry-run   # 只看差异，不写库
    python manage.py sync_goal_progress             # 写库同步
"""

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.goals.models import Goal
from apps.goals.services import GoalProgressService


class Command(BaseCommand):
    help = '把目标存储进度 progress_percentage 同步为账本口径'

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true', help='仅预览差异，不写库')

    def handle(self, *args, **options):
        dry_run = options['dry_run']
        stale = []
        for goal in Goal.objects.order_by('id'):
            ledger = GoalProgressService.ledger_progress(goal)
            if ledger is None or ledger == goal.progress_percentage:
                continue
            stale.append((goal, ledger))

        if not stale:
            self.stdout.write(self.style.SUCCESS('所有目标的存储进度已与账本一致，无需处理'))
            return

        self.stdout.write(f'发现 {len(stale)} 个目标存储进度 ≠ 账本进度：')
        for goal, ledger in stale:
            self.stdout.write(
                f'  #{goal.id} {goal.title}: '
                f'存储 {goal.progress_percentage}% → 账本 {ledger}%'
            )

        if dry_run:
            self.stdout.write(self.style.WARNING('DRY-RUN 模式，未实际修改'))
            return

        with transaction.atomic():
            for goal, _ledger in stale:
                GoalProgressService.recalculate(goal)

        self.stdout.write(self.style.SUCCESS(f'已同步 {len(stale)} 个目标：'))
        for goal, _ledger in stale:
            goal.refresh_from_db()
            self.stdout.write(
                f'  #{goal.id} {goal.title}: '
                f'progress={goal.progress_percentage}% status={goal.status}'
            )
