from rest_framework import filters, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from .models import MediaItem
from .serializers import (
    MediaItemDetailSerializer,
    MediaItemListSerializer,
    MediaItemWriteSerializer,
    MediaStatsSerializer,
)
from .services import MediaService


class MediaPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = 'page_size'
    max_page_size = 100


class MediaItemViewSet(viewsets.ModelViewSet):
    """`/api/media/` —— 影视记录的增删改查 + 统计 + 主创榜。

    🔴 参数错**要报错，不能返空列表**：`?status=finish`（少个 ed）如果只是
       过滤不到东西，页面会显示「还没有记录」，看上去像数据丢了。
       不认识的枚举值一律 400。
    """

    queryset = MediaItem.objects.all()
    permission_classes = [AllowAny]
    pagination_class = MediaPagination
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    # 搜索只搜片名：页面上那个框写的就是「搜索片名」。
    # 想按主创找有 `?creator=`（精确），按一句话找没有需求 —— 别让一个框包三件事，
    # 否则「为什么这条会搜出来」永远说不清。
    search_fields = ['title']
    ordering_fields = ['closed_on', 'updated_at', 'rating', 'title', 'started_on', 'media_id']
    ordering = ['-updated_at', '-media_id']

    def get_serializer_class(self):
        if self.action in ('create', 'update', 'partial_update'):
            return MediaItemWriteSerializer
        if self.action == 'list':
            return MediaItemListSerializer
        return MediaItemDetailSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        params = self.request.query_params

        status = params.get('status')
        if status:
            if status not in dict(MediaItem.STATUS_CHOICES):
                raise ValidationError({'status': f'不认识的状态：{status}'})
            queryset = queryset.filter(status=status)

        form = params.get('form')
        if form:
            if form not in dict(MediaItem.FORM_CHOICES):
                raise ValidationError({'form': f'不认识的形态：{form}'})
            queryset = queryset.filter(form=form)

        creator = params.get('creator')
        if creator:
            # 精确匹配：这是「点主创列筛出他的全部作品」那条路，不能模糊
            # （模糊会让「张三」把「张三丰」也带进来）。
            queryset = queryset.filter(creator=creator.strip())

        # 🔴 年份筛的是**结束年份**（`closed_on`），不是创建年也不是开始年：
        #    这个参数只服务「这一年我看完了哪些」。想看 / 在看没有结束日，
        #    天然不在这张表里 —— 这是对的，不是漏。
        year = params.get('year')
        if year:
            try:
                year_value = int(year)
            except (TypeError, ValueError):
                raise ValidationError({'year': '年份要是一个整数'})
            queryset = queryset.filter(closed_on__year=year_value)

        return queryset

    @action(detail=False, methods=['get'])
    def stats(self, request):
        """`GET /api/media/stats/` —— 四格与分布（口径全在 `MediaService.get_stats`）。"""
        data = MediaService.get_stats()
        return Response(MediaStatsSerializer(data).data)

    @action(detail=False, methods=['get'])
    def creators(self, request):
        """`GET /api/media/creators/` —— 主创榜，兼作录入时的名字补全源。

        🔴 不分页：几十位主创一次全给（小基数加分页是负资产，同「换书候选」）。
        🔴 两种用途共用一个端点，但**含义不变**：`creators` 是榜（只含已看），
           `names` 是补全（含全部状态）。合成一个数组就会逼着补全去用「已看」的口径，
           于是刚录的第一部片补全时搜不到自己写的名字。
        """
        return Response(MediaService.creator_ranking())
