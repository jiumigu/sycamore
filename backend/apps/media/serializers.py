from rest_framework import serializers

from .models import MediaItem


class MediaItemListSerializer(serializers.ModelSerializer):
    """列表行的字段 —— 只发这一行要显示的东西。

    🔴 `episodes_total` / `episodes_seen` 原样发（**不在这里拼成 `5/12`**）：
       前端要能区分 `null`（没填）与 `0`（一集没看），拼好的字符串就把这两个
       变成同一个 `—/12` 了。「进度」是显示层的事。
    """

    form_display = serializers.CharField(source='get_form_display', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)

    class Meta:
        model = MediaItem
        fields = [
            'media_id', 'title', 'creator', 'form', 'form_display',
            'status', 'status_display', 'rating',
            'episodes_total', 'episodes_seen',
            'started_on', 'closed_on', 'tags', 'note',
            'created_at', 'updated_at',
        ]
        read_only_fields = fields


class MediaItemDetailSerializer(MediaItemListSerializer):
    """详情 = 列表字段 + 其余（`user_id` 这类预留字段也发，和书籍一致）。"""

    class Meta(MediaItemListSerializer.Meta):
        fields = MediaItemListSerializer.Meta.fields + ['user_id']
        read_only_fields = fields


class MediaItemWriteSerializer(serializers.ModelSerializer):
    """创建 / 更新。三条硬校验都在这里（后端守，不能只靠前端不画）：

    ① `rating` 只能是 1–5 或留空 —— 没有 0 分（0 是「禁止阅读」，是书籍的语义）
    ② 进 `finished` / `dropped` 必须给 `closed_on`（前端默认今天，但后端仍要拦）
    ③ `episodes_seen` 不能大于 `episodes_total`
    """

    class Meta:
        model = MediaItem
        fields = [
            'title', 'creator', 'form', 'status', 'rating',
            'episodes_total', 'episodes_seen', 'note',
            'started_on', 'closed_on', 'tags',
        ]

    def validate_title(self, value):
        value = (value or '').strip().lstrip('《').rstrip('》').strip()
        if not value:
            raise serializers.ValidationError('片名不能为空')
        return value

    def validate_creator(self, value):
        # 留空可以（主创是选填）；但不要存一串空格 —— 那会让「未标主创」的
        # 计数把「其实填了空」也算进去，榜单上少一个人却查不出为什么。
        return (value or '').strip()

    def validate_rating(self, value):
        if value is not None and not (1 <= value <= 5):
            raise serializers.ValidationError('评分只能是 1–5 星，留空表示还没评')
        return value

    def validate(self, attrs):
        inst = self.instance

        def pick(field):
            """partial 更新时「没传」要回退到库里的值，否则会把已有数据判成缺失。"""
            if field in attrs:
                return attrs[field]
            return getattr(inst, field, None) if inst is not None else None

        status = pick('status') or MediaItem.STATUS_TO_WATCH
        closed_on = pick('closed_on')

        # 🔴 只有「看完 / 弃剧」才有结束日。进这两个状态必须给日期 ——
        #    少给一个，「今年看完几部」就少算一部，而且不报错。
        if status in MediaItem.STATUS_CLOSED and not closed_on:
            raise serializers.ValidationError(
                {'closed_on': '进「看完」或「弃剧」要填结束日期'}
            )

        total = pick('episodes_total')
        seen = pick('episodes_seen')
        if total is not None and seen is not None and seen > total:
            raise serializers.ValidationError(
                {'episodes_seen': '看到第几集不能大于总集数'}
            )

        return attrs

    def _drop_closed_on_if_open(self, validated_data, previous_status=None):
        """离开「看完 / 弃剧」⇒ 结束日置空。

        🔴 这是**显式抹数据**：`closed_on` 一旦清掉就找不回来。
           所以前端在切状态时必须二次确认并写明「结束日期会清空」，
           后端只负责保证这条不变量成立（不回退成「忘记清」的半状态）。
        """
        status = validated_data.get('status', previous_status)
        if status is not None and status not in MediaItem.STATUS_CLOSED:
            validated_data['closed_on'] = None
        return validated_data

    def create(self, validated_data):
        self._drop_closed_on_if_open(validated_data)
        return super().create(validated_data)

    def update(self, instance, validated_data):
        self._drop_closed_on_if_open(validated_data, previous_status=instance.status)
        return super().update(instance, validated_data)


class MediaStatsSerializer(serializers.Serializer):
    """统计出参的形状（只做声明与类型，计算在 `MediaService.get_stats`）。"""

    total_count = serializers.IntegerField()
    to_watch_count = serializers.IntegerField()
    watching_count = serializers.IntegerField()
    finished_count = serializers.IntegerField()
    dropped_count = serializers.IntegerField()
    finished_this_year = serializers.IntegerField()
    rated_count = serializers.IntegerField()
    avg_rating = serializers.FloatField(allow_null=True)
    completion_rate = serializers.FloatField(allow_null=True)
    unattributed_count = serializers.IntegerField()
    # 年份下拉的选项：由数据给（有结束日的那些年），不写死范围
    closed_years = serializers.ListField(child=serializers.IntegerField())
    form_stats = serializers.ListField()
    monthly_finished = serializers.ListField()
