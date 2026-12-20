from django.utils import timezone
from rest_framework import serializers

from . import constants, services
from .models import VocabEntry, VocabGap


class VocabEntrySerializer(serializers.ModelSerializer):
    """读：词条出参。派生值 `effective_status` 由 services 现算，前端不重复算天数。"""

    gap = serializers.SerializerMethodField()
    effective_status = serializers.SerializerMethodField()

    class Meta:
        model = VocabEntry
        fields = [
            'entry_id', 'gap', 'term', 'reading', 'example', 'source', 'quote',
            'status', 'effective_status', 'ready_at', 'used_at', 'created_at',
        ]
        read_only_fields = fields

    def _now(self):
        return self.context.get('now') or timezone.now()

    def get_gap(self, obj):
        if not obj.gap_id:
            return None
        return {'gap_id': obj.gap_id, 'rough': obj.gap.rough}

    def get_effective_status(self, obj):
        return services.effective_status(obj, self._now())


class VocabGapSerializer(serializers.ModelSerializer):
    """读：糙话出参，嵌套名下全部词 + 派生的 in_ready / is_complete。"""

    in_ready = serializers.SerializerMethodField()
    is_complete = serializers.SerializerMethodField()
    entries = VocabEntrySerializer(many=True, read_only=True)

    class Meta:
        model = VocabGap
        fields = ['gap_id', 'rough', 'in_ready', 'is_complete', 'entries', 'created_at']
        read_only_fields = fields

    def _now(self):
        return self.context.get('now') or timezone.now()

    def get_in_ready(self, obj):
        return services.gap_in_ready(list(obj.entries.all()), self._now())

    def get_is_complete(self, obj):
        return services.gap_is_complete(list(obj.entries.all()), self._now())


class VocabGapWriteSerializer(serializers.ModelSerializer):
    """写糙话：只允许改 rough（糙话随词产生，不单独建空糙话）。"""

    class Meta:
        model = VocabGap
        fields = ['rough']

    def validate_rough(self, value):
        value = (value or '').strip()
        if not value:
            raise serializers.ValidationError('糙话不能为空')
        return value


class VocabEntryWriteSerializer(serializers.ModelSerializer):
    """写词条：新建 / 修改 / 挂·改·解除糙话 / 勾「已经用过了」。

    🔴 状态不接受客户端直接写：只收 `term / reading / example / source / quote /
       gap / gap_rough / used_now`，落库状态由入参规则在 create / update 里得出。
    🔴 `used_now=true` **不要求**糙话：有糙话=替换词已用，无糙话=收录词已用。
    🔴 出处至少一项：`source` 或 `quote` 至少一个非空。
    """

    gap = serializers.PrimaryKeyRelatedField(
        queryset=VocabGap.objects.all(), required=False, allow_null=True)
    gap_rough = serializers.CharField(
        required=False, allow_blank=True, allow_null=True, max_length=200, write_only=True)
    used_now = serializers.BooleanField(required=False, default=False, write_only=True)

    class Meta:
        model = VocabEntry
        fields = ['term', 'reading', 'example', 'source', 'quote', 'gap', 'gap_rough', 'used_now']

    def validate_term(self, value):
        value = (value or '').strip()
        if not value:
            raise serializers.ValidationError('词不能为空')
        return value

    def validate_reading(self, value):
        return (value or '').strip()

    def validate_example(self, value):
        return (value or '').strip()

    def validate_source(self, value):
        return (value or '').strip()

    def validate(self, attrs):
        instance = self.instance
        gap_rough = (attrs.pop('gap_rough', None) or '').strip()
        gap_input = attrs.get('gap') if 'gap' in attrs else (
            instance.gap if instance else None)

        if gap_rough and gap_input is not None:
            raise serializers.ValidationError({'gap_rough': '选已有糙话或新建糙话，只能选一个'})

        source = attrs.get('source', getattr(instance, 'source', '') or '')
        quote = attrs.get('quote', getattr(instance, 'quote', None))
        if not source and quote is None:
            raise serializers.ValidationError(
                {'source': '给这个词留个出处——哪本书，或者摘录馆里的那句原话'})

        term = attrs.get('term', getattr(instance, 'term', ''))
        if gap_input is not None and not gap_rough:
            if services.duplicate_term_exists(
                    gap_input, term, exclude_pk=instance.pk if instance else None):
                raise serializers.ValidationError({'term': f'「{term}」已经挂在这句糙话下了'})

        if gap_rough:
            attrs['_gap_rough'] = gap_rough
        return attrs

    def create(self, validated_data):
        now = timezone.now()
        used_now = validated_data.pop('used_now', False)
        rough = validated_data.pop('_gap_rough', '')
        gap = validated_data.pop('gap', None)
        if rough:
            gap = VocabGap.objects.create(rough=rough)

        if used_now:
            status = constants.STATUS_ACTIVE
            used_at, ready_at = now, None
        elif gap is not None:
            status = constants.STATUS_READY
            used_at, ready_at = None, now
        else:
            status = constants.STATUS_DOUBTFUL
            used_at, ready_at = None, None

        return VocabEntry.objects.create(
            gap=gap, status=status, used_at=used_at, ready_at=ready_at,
            **validated_data)

    def update(self, instance, validated_data):
        now = timezone.now()
        used_now = validated_data.pop('used_now', False)
        rough = validated_data.pop('_gap_rough', '')
        gap_provided = 'gap' in validated_data
        gap = validated_data.pop('gap', None) if gap_provided else None

        for field in ('term', 'reading', 'example', 'source', 'quote'):
            if field in validated_data:
                setattr(instance, field, validated_data[field])

        if rough:
            gap = VocabGap.objects.create(rough=rough)
            gap_provided = True

        if gap_provided:
            if gap is None:
                services.unhook_entry(instance)
            elif instance.gap_id != gap.pk:
                # 改挂别句糙话：hook_entry 只在 doubtful 时写 ready_at，已 ready 不重置
                services.hook_entry(instance, gap, now)

        if used_now:
            services.mark_used(instance, now)

        services.save_entry(instance)
        return instance
