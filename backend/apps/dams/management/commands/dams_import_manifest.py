"""把扫描脚本产出的清单导进台账（`python manage.py dams_import_manifest ...`）。

薄壳：解析参数 + 找人读的报告，口径全在 `dams.services.import_manifest`。
"""

import json

from django.core.management.base import BaseCommand, CommandError

from apps.dams.models import DamsMedia, DamsResource
from apps.dams.services import DamsError, import_manifest


class Command(BaseCommand):
    help = '导入数字资产清单（dams_scan.py 产出），并做快照 diff'

    def add_arguments(self, parser):
        parser.add_argument('manifest', help='清单 JSON 路径')
        parser.add_argument(
            '--media', required=True,
            help='介质 id 或名称。清单里没有盘符，属于哪块盘由这里指定',
        )
        parser.add_argument('--dry-run', action='store_true', help='只算差异，不写库')

    def handle(self, *args, **options):
        try:
            with open(options['manifest'], encoding='utf-8') as fh:
                payload = json.load(fh)
        except OSError as exc:
            raise CommandError(f'读不到清单：{exc}')
        except json.JSONDecodeError as exc:
            raise CommandError(f'清单不是合法 JSON：{exc}')

        media = self._resolve_media(options['media'])
        # 格式校验在 services.validate_manifest（页面导入走同一条），这里不再判一遍
        try:
            report = import_manifest(media, payload, dry_run=options['dry_run'])
        except DamsError as exc:
            raise CommandError(str(exc))

        out = self.stdout
        out.write(f'介质：{media.name}（{media.get_media_type_display()}）')
        out.write(f'清单：{report["scanned_at"]} 共 {report["entry_count"]} 条')
        out.write(
            f'新增 {len(report["added"])}｜大小变化 {len(report["updated"])}'
            f'｜未变 {report["unchanged"]}｜消失 {len(report["removed"])}'
        )

        if report['resurfaced']:
            out.write('')
            out.write(self.style.WARNING(
                f'⚠️ {len(report["resurfaced"])} 条你记过清理、这次又在了'
                '（重复下载，或根本没删干净）：'
            ))
            for rel in report['resurfaced']:
                out.write(f'   {rel}')

        if report['similar']:
            out.write('')
            out.write(
                f'另有 {len(report["similar"])} 条名字像你清过的东西'
                '（仅提示，目录名不可靠，判不判回留由你定）：'
            )
            for row in report['similar']:
                out.write(f'   {row["rel_path"]}  ≈  {row["title_key"]}')

        if report['removed']:
            out.write('')
            out.write(f'消失的 {len(report["removed"])} 条已记「已不在」，判决保留：')
            for rel in report['removed'][:10]:
                out.write(f'   {rel}')
            if len(report['removed']) > 10:
                out.write(f'   …另有 {len(report["removed"]) - 10} 条')

        pending = DamsResource.objects.filter(
            media=media, verdict='unjudged',
        ).count()
        out.write('')
        out.write(f'该介质当前待判决 {pending} 条')

        if options['dry_run']:
            out.write(self.style.WARNING('（--dry-run，未写库）'))

    def _resolve_media(self, token):
        token = str(token).strip()
        if token.isdigit():
            media = DamsMedia.objects.filter(id=int(token)).first()
        else:
            media = DamsMedia.objects.filter(name=token).first()
        if media is None:
            names = '、'.join(DamsMedia.objects.values_list('name', flat=True)) or '（还没有）'
            raise CommandError(f'找不到介质 {token!r}。已有：{names}')
        return media
