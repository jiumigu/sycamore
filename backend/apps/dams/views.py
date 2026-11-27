"""数字资产 —— 接口。

判决 / 理由 / 复查日只能走 `decide`，不能 PATCH：直接改字段会绕过三条规则
（defer 必填 review_on、purge 时 keep 后代拦截、title_key 必填）。

导入清单也只走 `services.import_manifest` —— 命令行与页面上传是同一个实现。
"""

import json

from django.db import transaction
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from . import services
from .models import DamsAction, DamsImportBatch, DamsMedia, DamsResource
from .serializers import (
    DamsActionSerializer,
    DamsImportBatchSerializer,
    DamsMediaSerializer,
    DamsResourceSerializer,
    DecideSerializer,
    ImportanceSerializer,
    ManualResourceSerializer,
    MarkBackedUpSerializer,
    PurgeSerializer,
)


class DamsMediaViewSet(viewsets.ModelViewSet):
    """介质 CRUD。介质只有三五块，不分页。"""

    queryset = DamsMedia.objects.all()
    serializer_class = DamsMediaSerializer
    permission_classes = [AllowAny]
    pagination_class = None

    @action(detail=True, methods=['post'], url_path='import')
    def import_file(self, request, pk=None):
        """导一份扫描清单（`dams_scan.py` 的产出）。

        `dry_run=true` ⇒ 只算差异、不写库。页面先用它出预览，人点确认才真写。
        """
        media = self.get_object()
        payload = request.data.get('manifest')
        if payload is None:
            return Response({'detail': '请求里没有 manifest'}, status=400)
        if isinstance(payload, str):
            try:
                payload = json.loads(payload)
            except json.JSONDecodeError as exc:
                return Response({'detail': f'清单不是合法 JSON：{exc}'}, status=400)
        try:
            report = services.import_manifest(
                media, payload, dry_run=bool(request.data.get('dry_run')),
            )
        except services.DamsError as exc:
            return Response({'detail': str(exc)}, status=400)
        return Response(report)


class DamsResourceViewSet(viewsets.ReadOnlyModelViewSet):
    """资源：只读 + 两个写动作（decide / purge）。"""

    queryset = DamsResource.objects.select_related('media').all()
    serializer_class = DamsResourceSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        qs = super().get_queryset()
        params = self.request.query_params

        media = params.get('media')
        if media:
            qs = qs.filter(media_id=media)

        verdict = params.get('verdict')
        if verdict == 'pending':
            # 「待办」不是一个存储值：未判 + 待定过期，两件事都等人处理
            qs = qs.filter(Q(verdict='unjudged') | Q(verdict='defer'))
        elif verdict:
            qs = qs.filter(verdict=verdict)

        keyword = params.get('search')
        if keyword:
            qs = qs.filter(
                Q(rel_path__icontains=keyword) | Q(title_key__icontains=keyword)
            )

        # 先处理大的：判完几十个目录，腾出的空间比乱清一年散文件多
        return qs.order_by('-size_mb', 'rel_path')

    @action(detail=False, methods=['get'])
    def tree(self, request):
        """某个介质某一层的直接子节点。层级由 rel_path 推，不存 parent。"""
        media_id = request.query_params.get('media')
        if not media_id:
            return Response({'detail': '必须给 media'}, status=400)
        media = get_object_or_404(DamsMedia, pk=media_id)
        return Response(services.media_tree(media, request.query_params.get('prefix', '')))

    @action(detail=False, methods=['post'], url_path='manual')
    def manual(self, request):
        """手工登记一条。「导出清单」走不通的介质（云盘 / 手机）用这个兜底。

        与导入的差别只在**数据从哪来**：落库后同样是 `unjudged`，判据完全一样。
        """
        payload = ManualResourceSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        media = get_object_or_404(DamsMedia, pk=data['media'])
        try:
            resource = services.create_manual(
                media,
                rel_path=data['rel_path'],
                kind=data.get('kind', 'dir'),
                size_mb=data.get('size_mb'),
                own_size_mb=data.get('own_size_mb'),
                file_count=data.get('file_count'),
                title_key=data.get('title_key', ''),
            )
        except services.DuplicatePathError as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_409_CONFLICT)
        except services.DamsError as exc:
            return Response({'detail': str(exc)}, status=400)
        return Response(self.get_serializer(resource).data, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=['post'], url_path='delete')
    def bulk_delete(self, request):
        """删台账记录（不动磁盘，也不是判决）。

        为什么不用 `DELETE /resources/<id>/`：一次要能删一组（导错的清单往往一整批），
        且要先看影响范围。`dry_run=true` 返回「会删哪些、哪些删不了」，不写库。
        """
        ids = request.data.get('ids')
        if not isinstance(ids, list) or not ids:
            return Response({'detail': '给一组 ids'}, status=400)
        try:
            report = services.delete_resources(
                ids, dry_run=bool(request.data.get('dry_run')),
            )
        except services.DamsError as exc:
            return Response({'detail': str(exc)}, status=400)

        if report['blocked'] and not report['dry_run']:
            # 整批拒绝，不做「能删的先删」：部分成功会让子树残缺，
            # 人还以为删干净了。前端据此让用户把判过的移出选择。
            return Response({
                'code': 'has_judged',
                'detail': f'其中 {len(report["blocked"])} 条已经判过，不能删',
                **report,
            }, status=status.HTTP_409_CONFLICT)
        # 预览一律 200：它要把「哪些删不了」摆出来给人看，不该先报错
        return Response(report)

    @action(detail=True, methods=['post'])
    def decide(self, request, pk=None):
        resource = self.get_object()
        payload = DecideSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        try:
            services.decide(
                resource,
                verdict=data['verdict'],
                reason=data.get('reason', ''),
                review_on=data.get('review_on'),
                title_key=data.get('title_key'),
                force=data.get('force', False),
            )
        except services.KeptDescendantsError as exc:
            return Response({
                'code': 'kept_descendants',
                'detail': f'这个目录下面有 {len(exc.resources)} 项你判过要留，不能整块清',
                'blocked': [
                    {
                        'id': r.id,
                        'rel_path': r.rel_path,
                        'title_key': r.title_key,
                        'size_mb': r.size_mb,
                    }
                    for r in exc.resources
                ],
            }, status=status.HTTP_409_CONFLICT)
        except services.DamsError as exc:
            return Response({'detail': str(exc)}, status=400)

        resource.refresh_from_db()
        return Response(self.get_serializer(resource).data)

    @action(detail=True, methods=['post'])
    def purge(self, request, pk=None):
        """真的删了之后记一笔。资源行不删 —— 删了就再也查不到「我清过什么」。"""
        resource = self.get_object()
        payload = PurgeSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        services.mark_purged(
            resource, freed_mb=data.get('freed_mb'), note=data.get('note', ''),
        )
        resource.refresh_from_db()
        return Response(self.get_serializer(resource).data)

    @action(detail=True, methods=['post'], url_path='importance')
    def set_importance(self, request, pk=None):
        """重要程度 —— 与判决正交的一把尺子，独立写入口。

        不塞进 `decide`：判决有「title_key 必填 / defer 必填复查日」等专属规则，
        只想标个重要性的人不该被逼着填判决信息。
        """
        resource = self.get_object()
        payload = ImportanceSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        services.set_importance(resource, payload.validated_data['importance'])
        resource.refresh_from_db()
        return Response(self.get_serializer(resource).data)

    @action(detail=True, methods=['post'], url_path='mark-backed-up')
    def mark_backed_up(self, request, pk=None):
        """手动标记「刚备份过」—— 写一条 copy 动作，`acted_on` = 今天。

        用于人心里有数、但副本还没扫进台账的情况（刚拖拽完）。
        """
        resource = self.get_object()
        payload = MarkBackedUpSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        action = services.mark_backed_up(
            resource, note=payload.validated_data.get('note', ''),
        )
        return Response(DamsActionSerializer(action).data, status=status.HTTP_201_CREATED)


class DamsImportBatchViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """导入对账：每导一次清单落一行。

    只读 + 可删，不可改：已经发生的对账事实不能 PATCH，但**记错/导错的那次
    可以整条撤掉** —— 撤不掉就只能一直看着一行假数。

    🔴 删除的边界（用户 2026-11-24 要求页面能删）：
       · 删批次 **连带删掉它写下的 `vanished` 动作**（这些动作只由这次导入产生，
         批次没了它们就再也对不上任何一次导入，留着只会变成孤儿行）；
       · **人做的动作一律不碰**（`note`/`keep`/`purge` 的 `batch` 都是空）；
       · **资源台账不动** —— 删的只是「这次导入记了什么」。
    🔴 连带后果必须让用户知道：删掉这些动作 = 删掉「已不在」的去重锚点，
       下一条清单里仍然不存在的路径会被**重新记一遍**，并计入那一次的
       「不再出现」。这不是回归，是基线重建 —— 前端确认框里要写明。
    """

    queryset = DamsImportBatch.objects.select_related('media').all()
    serializer_class = DamsImportBatchSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        queryset = super().get_queryset()
        media = self.request.query_params.get('media')
        if media:
            queryset = queryset.filter(media_id=media)
        # 一次查询算完每条批次连带的动作数，避免列表里 N+1
        return (
            queryset.annotate(
                action_count=Count('actions', filter=Q(actions__action='vanished')),
            )
            .order_by('-imported_at', '-id')
        )

    def retrieve(self, request, *args, **kwargs):
        batch = self.get_object()
        data = self.get_serializer(batch).data
        data['items'] = services.batch_items(batch)
        data['changed'] = services.batch_changed(batch)
        return Response(data)

    @transaction.atomic
    def destroy(self, request, *args, **kwargs):
        """删一条导入记录 + 它写下的「已不在」动作。

        返回实际删了多少，而不是空 204 —— 前端要拿这个数去核对
        「确认框说连带 4,000 条，实际删的是不是 4,000 条」。
        """
        batch = self.get_object()
        side = batch.actions.filter(action='vanished')
        n_actions = side.count()
        side.delete()
        # 理论上为 0（只有 vanished 会挂批次）；留着是为了以后有人给动作挂批次时
        # 能看见「这次删批次顺手把谁解绑了」，不静默。
        detached = batch.actions.count()
        batch.delete()
        return Response({'deleted': 1, 'actions': n_actions, 'detached_actions': detached})


class DamsActionViewSet(mixins.ListModelMixin, mixins.CreateModelMixin, viewsets.GenericViewSet):
    """动作流水：只追加。没有 PUT / PATCH / DELETE —— 能改的就不叫留痕。"""

    queryset = DamsAction.objects.select_related('resource', 'resource__media').all()
    serializer_class = DamsActionSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        qs = super().get_queryset()
        params = self.request.query_params
        action_type = params.get('action')
        if action_type:
            qs = qs.filter(action=action_type)
        media = params.get('media')
        if media:
            qs = qs.filter(resource__media_id=media)
        return qs.order_by('-acted_on', '-id')


class DamsOverviewView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response(services.overview())


class DamsBackupView(APIView):
    """备份跟踪：主介质里该盯备份的内容，有没有备份、新不新。只读。"""

    permission_classes = [AllowAny]

    def get(self, request):
        return Response(services.backup_tracking())


class DamsScanGuideView(APIView):
    """某种取数方式的「下一步」：做什么、跑什么命令。

    不绑介质 —— 还没建介质时也要能先看到命令（空态引导要用）。
    """

    permission_classes = [AllowAny]

    def get(self, request):
        mode = (request.query_params.get('mode') or 'export').strip()
        try:
            return Response(services.scan_guide(mode))
        except services.DamsError as exc:
            return Response({'detail': str(exc)}, status=400)


class DamsScanScriptView(APIView):
    """把扫描脚本本身发下去 —— 单文件，8 KB，不依赖本仓库、不依赖 Django。

    🔴 为什么要有这个端点：命令模板跑的是 `python dams_scan.py`，
       而脚本只在项目 `scripts/` 里。要扫的机器（旧电脑 / 另一台）常常
       没有这个仓库，于是命令必然报 `can't open file`。
       给一条命令却不给文件 = 断头路，与「导入没有上传接口」是同一类错。
    """

    permission_classes = [AllowAny]

    def get(self, request):
        try:
            path = services.scan_script_path()
        except services.DamsError as exc:
            return Response({'detail': str(exc)}, status=404)

        content = path.read_bytes()
        response = HttpResponse(content, content_type='text/x-python; charset=utf-8')
        # 固定文件名：前端与命令模板都按这个名字写，改名要三处同步
        response['Content-Disposition'] = 'attachment; filename="dams_scan.py"'
        response['Content-Length'] = str(len(content))
        return response


class DamsCheckView(APIView):
    """「我下了一个东西，叫……」"""

    permission_classes = [AllowAny]

    def get(self, request):
        keyword = (request.query_params.get('q') or '').strip()
        if not keyword:
            return Response({'detail': '给一个关键词'}, status=400)
        try:
            return Response(services.recheck(keyword))
        except services.DamsError as exc:
            return Response({'detail': str(exc)}, status=400)
