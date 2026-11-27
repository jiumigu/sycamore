from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from . import constants
from .models import LifeInfoItem
from .serializers import (
    LifeInfoItemDetailSerializer,
    LifeInfoItemListSerializer,
    LifeInfoItemWriteSerializer,
)


class LifeInfoItemViewSet(viewsets.ModelViewSet):
    """`/api/lifeinfo/` —— 生活资料的增删改查。

    🔴 列表**不分页**，返回裸数组：这类资料量级是几十条，小基数加分页是负资产。
       若将来要加分页，消费侧必须同步改，否则前端按数组取用会得「假 0」。

    🔴 参数错要报 400，不能返空列表：`?kind=accout`（拼错）若只是过滤不到东西，
       页面会显示「还没记过」，看着像数据丢了。
    """

    queryset = LifeInfoItem.objects.all()
    permission_classes = [AllowAny]
    pagination_class = None

    def get_serializer_class(self):
        if self.action in ('create', 'update', 'partial_update'):
            return LifeInfoItemWriteSerializer
        if self.action == 'list':
            return LifeInfoItemListSerializer
        return LifeInfoItemDetailSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        params = self.request.query_params

        kind = params.get('kind')
        if kind:
            if kind not in dict(constants.KIND_CHOICES):
                raise ValidationError({'kind': f'不认识的类型：{kind}'})
            queryset = queryset.filter(kind=kind)

        # 页头搜索框：名称 / 内容 / 标签 / 备注四入口。
        # 四种模糊回忆（记得姓什么、记得是电费…）都要能命中。
        search = (params.get('search') or '').strip()
        if search:
            from django.db.models import Q
            queryset = queryset.filter(
                Q(title__icontains=search)
                | Q(value__icontains=search)
                | Q(tags__icontains=search)
                | Q(note__icontains=search)
            )

        return queryset

    @action(detail=False, methods=['get'])
    def meta(self, request):
        """`GET /api/lifeinfo/meta/` —— 口径下发，前端不写第二份 label。"""
        return Response({'kind_options': constants.kind_options()})
