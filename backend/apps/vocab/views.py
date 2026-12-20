from django.db.models import Prefetch
from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from . import services
from .models import VocabEntry, VocabGap
from .serializers import (
    VocabEntrySerializer,
    VocabEntryWriteSerializer,
    VocabGapSerializer,
    VocabGapWriteSerializer,
)


class _NowContextMixin:
    """同一次响应里所有派生值共用同一个 now（不各算各的）。"""

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context.setdefault('now', timezone.now())
        return context


class VocabGapViewSet(_NowContextMixin, mixins.ListModelMixin,
                      mixins.RetrieveModelMixin, mixins.UpdateModelMixin,
                      mixins.DestroyModelMixin, viewsets.GenericViewSet):
    """`/api/vocab/gaps/` —— 糙话：只读列表 / 改 rough / 删除。

    🔴 没有 POST：糙话只随词产生（新建词时 `gap_rough`，或给词挂新糙话），不建空糙话。
    🔴 列表**不分页**、返回裸数组（小基数加分页是负资产）。
    🔴 `?q=` 与「默认排除已完成」在 Python 里过滤：派生值只认 services 一处实现，
       不做第二套 SQL 口径；量级几十条，代价可忽略。
    """

    permission_classes = [AllowAny]
    pagination_class = None

    def get_queryset(self):
        return VocabGap.objects.all().prefetch_related(
            Prefetch('entries', queryset=VocabEntry.objects.select_related('gap')))

    def get_serializer_class(self):
        if self.action in ('update', 'partial_update'):
            return VocabGapWriteSerializer
        return VocabGapSerializer

    def list(self, request, *args, **kwargs):
        qs = self.get_queryset()
        now = timezone.now()
        q = (request.query_params.get('q') or '').strip().lower()
        include_complete = request.query_params.get('include_complete') in ('1', 'true', 'True')

        gaps = []
        for gap in qs:
            entries = list(gap.entries.all())
            if q and q not in gap.rough.lower() and not any(q in e.term.lower() for e in entries):
                continue
            if not include_complete and services.gap_is_complete(entries, now):
                continue
            gaps.append(gap)

        serializer = VocabGapSerializer(
            gaps, many=True, context=self.get_serializer_context())
        return Response(serializer.data)

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop('partial', False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        self.perform_update(serializer)
        return Response(VocabGapSerializer(
            serializer.instance, context=self.get_serializer_context()).data)

    def perform_destroy(self, instance):
        # 先解挂名下词（ready→doubtful 清 ready_at；active 不动），再删糙话——
        # 只靠 FK SET_NULL 会留下「ready 但没有 gap」的破状态。
        services.on_gap_delete(list(instance.entries.all()))
        instance.delete()


class VocabEntryViewSet(_NowContextMixin, viewsets.ModelViewSet):
    """`/api/vocab/entries/` —— 词：CRUD + 五个状态动作。

    🔴 列表**不分页**、返回裸数组；`?unhooked=1` 取「收录的词」（gap=null，含没收过糙话的）。
    🔴 动作：use（用过了）/ activate（要用）/ requeue（放回待用）/
       reactivate（重新放回待用）/ unsure（放回存疑，保留 gap）/
       unuse（收录词放回收藏：仅 active 且 gap=null）。
    """

    permission_classes = [AllowAny]
    pagination_class = None

    def get_queryset(self):
        qs = VocabEntry.objects.select_related('gap', 'quote')
        params = self.request.query_params
        if params.get('unhooked') in ('1', 'true', 'True'):
            qs = qs.filter(gap__isnull=True)
        q = (params.get('q') or '').strip()
        if q:
            qs = qs.filter(term__icontains=q)
        return qs

    def get_serializer_class(self):
        if self.action in ('create', 'update', 'partial_update'):
            return VocabEntryWriteSerializer
        return VocabEntrySerializer

    def _out(self, entry, http_status=status.HTTP_200_OK):
        return Response(
            VocabEntrySerializer(entry, context=self.get_serializer_context()).data,
            status=http_status,
        )

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        entry = serializer.save()
        return self._out(entry, status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop('partial', False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        self.perform_update(serializer)
        return self._out(serializer.instance)

    def _act(self, request, service_fn):
        entry = self.get_object()
        service_fn(entry, timezone.now())
        services.save_entry(entry)
        return self._out(entry)

    @action(detail=True, methods=['post'])
    def use(self, request, pk=None):
        return self._act(request, services.mark_used)

    @action(detail=True, methods=['post'])
    def activate(self, request, pk=None):
        return self._act(request, services.activate)

    @action(detail=True, methods=['post'])
    def requeue(self, request, pk=None):
        return self._act(request, services.requeue)

    @action(detail=True, methods=['post'])
    def reactivate(self, request, pk=None):
        return self._act(request, services.reactivate)

    @action(detail=True, methods=['post'])
    def unsure(self, request, pk=None):
        return self._act(request, services.unsure)

    @action(detail=True, methods=['post'])
    def unuse(self, request, pk=None):
        return self._act(request, services.unmark_used)
