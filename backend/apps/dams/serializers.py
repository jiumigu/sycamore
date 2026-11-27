"""数字资产 —— 序列化器。

中文标签由后端给（`*_display`），前端不查一份自己的映射表。
旧模型的序列化器已随旧表一起退役（v3.66.1，表也删了）。
"""

from rest_framework import serializers

from .models import DamsAction, DamsImportBatch, DamsMedia, DamsResource


class DamsMediaSerializer(serializers.ModelSerializer):
    media_type_display = serializers.CharField(source='get_media_type_display', read_only=True)
    scan_mode_display = serializers.CharField(source='get_scan_mode_display', read_only=True)

    class Meta:
        model = DamsMedia
        fields = [
            'id', 'name', 'media_type', 'media_type_display', 'identity',
            'capacity_gb', 'free_gb', 'scan_mode', 'scan_mode_display',
            'can_write', 'is_single_point', 'is_primary', 'is_available',
            'last_scanned_at', 'note', 'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']


class DamsResourceSerializer(serializers.ModelSerializer):
    media_name = serializers.CharField(source='media.name', read_only=True)
    verdict_display = serializers.CharField(source='get_verdict_display', read_only=True)
    importance_display = serializers.CharField(source='get_importance_display', read_only=True)

    class Meta:
        model = DamsResource
        fields = [
            'id', 'media', 'media_name', 'rel_path', 'title_key', 'kind',
            'size_mb', 'own_size_mb', 'file_count', 'last_modified_on',
            'importance', 'importance_display',
            'verdict', 'verdict_display', 'verdict_reason',
            'decided_on', 'review_on', 'first_seen', 'last_scanned',
        ]
        # 判决 / 理由 / 复查日只能走 `decide` 接口 —— 直接 PATCH 会绕过
        # 「defer 必填 review_on」「keep 后代拦截」「title_key 必填」三条规则。
        # importance 同理：只能走 `importance` 接口（与判决正交，独立一把尺子）。
        read_only_fields = [
            'id', 'rel_path', 'kind', 'size_mb', 'own_size_mb', 'file_count',
            'last_modified_on', 'importance',
            'verdict', 'verdict_reason',
            'decided_on', 'review_on', 'first_seen', 'last_scanned',
        ]


class DamsImportBatchSerializer(serializers.ModelSerializer):
    """一次导入的对账结果。数字全部由 `services.import_manifest()` 算好落库。

    ⚠️ 这里**不**做任何加减：`net_files` / `shrunk_files` 都是后端算好的，
       前端再算一遍就是第二把尺子，改了后端它不会跟着改。
    🔴 v3.67.0 起 `net_files` 是**落库值**（覆盖集真实差值），不再是
       `added − removed` 的即时相减 —— 那个算法对「目录还在、里面删了文件」
       恒等于 0，2026-11-24 用户在页面上看到的就是这个假 0。
       旧批次没存过这个数 ⇒ `null`（`—`），不拿新口径倒推。
    """

    media_name = serializers.CharField(source='media.name', read_only=True)
    action_count = serializers.SerializerMethodField()

    class Meta:
        model = DamsImportBatch
        fields = [
            'id', 'media', 'media_name', 'root_label', 'prefix', 'scope',
            'scanned_at', 'imported_at', 'entry_count',
            'added_items', 'added_files', 'added_mb',
            'removed_items', 'removed_files', 'removed_mb',
            'changed_items', 'unchanged_items',
            'net_files', 'net_mb',
            'shrunk_files', 'shrunk_mb', 'grown_files', 'grown_mb',
            'action_count',
        ]
        read_only_fields = fields

    def get_action_count(self, obj):
        """这条批次写下的「已不在」动作有几条。

        🔴 不是摆设：删批次会连带删掉这些动作，删之前必须在确认框里说清
           连带几条 —— 「删一条对账记录」和「连带删 4,000 条流水」不是一件事。
        🔴 列表走 `get_queryset` 的 annotate（一次查询算完）；
           单条 retrieve 没有 annotate，这里回落到 count()，不会静默显示 0。
        """
        cached = getattr(obj, 'action_count', None)
        if cached is not None:
            return cached
        return obj.actions.filter(action='vanished').count()


class DamsActionSerializer(serializers.ModelSerializer):
    action_display = serializers.CharField(source='get_action_display', read_only=True)
    rel_path = serializers.CharField(source='resource.rel_path', read_only=True)
    media_name = serializers.CharField(source='resource.media.name', read_only=True)

    class Meta:
        model = DamsAction
        fields = [
            'id', 'resource', 'rel_path', 'media_name', 'batch',
            'action', 'action_display', 'acted_on', 'freed_mb',
            'file_count', 'size_mb', 'note', 'created_at',
        ]
        read_only_fields = ['id', 'created_at']


class DecideSerializer(serializers.Serializer):
    verdict = serializers.ChoiceField(choices=['keep', 'purge', 'defer'])
    reason = serializers.CharField(required=False, allow_blank=True, default='', max_length=300)
    review_on = serializers.DateField(required=False, allow_null=True, default=None)
    title_key = serializers.CharField(required=False, allow_blank=True, default='', max_length=255)
    force = serializers.BooleanField(required=False, default=False)


class ManualResourceSerializer(serializers.Serializer):
    """手工登记一条资源。

    ⚠️ 这里只做「类型对不对」，语义校验（相对路径、重复、负数）全在
       `services.create_manual` —— 命令行、页面、脚本以后都从那里过。
    """

    media = serializers.IntegerField()
    rel_path = serializers.CharField(max_length=512)
    kind = serializers.ChoiceField(choices=['dir', 'file'], required=False, default='dir')
    size_mb = serializers.FloatField(required=False, allow_null=True, default=None)
    own_size_mb = serializers.FloatField(required=False, allow_null=True, default=None)
    file_count = serializers.IntegerField(required=False, allow_null=True, default=None)
    title_key = serializers.CharField(required=False, allow_blank=True, default='', max_length=255)


class PurgeSerializer(serializers.Serializer):
    freed_mb = serializers.FloatField(required=False, allow_null=True, default=None)
    note = serializers.CharField(required=False, allow_blank=True, default='', max_length=300)


class ImportanceSerializer(serializers.Serializer):
    """重要程度 —— 与判决正交的一把尺子，独立写入口。"""

    importance = serializers.ChoiceField(
        choices=['critical', 'normal', 'none'],
    )


class MarkBackedUpSerializer(serializers.Serializer):
    """手动标记「已备份」。写一条 copy 动作流水，acted_on = 今天。"""

    note = serializers.CharField(required=False, allow_blank=True, default='', max_length=300)
