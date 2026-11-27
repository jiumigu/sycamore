from rest_framework import serializers

from . import constants
from .models import LifeInfoItem


class LifeInfoItemListSerializer(serializers.ModelSerializer):
    """列表行：只发显示需要的字段。

    🔴 `value` 原样发——脱敏是**前端展示层**的事（`privacy.ts` 唯一真源）。
       后端不做掩码，否则会出现第二套 Python 规则，与前端漂移。
    """

    kind_display = serializers.CharField(source='get_kind_display', read_only=True)

    class Meta:
        model = LifeInfoItem
        fields = [
            'item_id', 'title', 'kind', 'kind_display', 'value',
            'note', 'tags', 'created_at', 'updated_at',
        ]
        read_only_fields = fields


class LifeInfoItemDetailSerializer(LifeInfoItemListSerializer):
    class Meta(LifeInfoItemListSerializer.Meta):
        fields = LifeInfoItemListSerializer.Meta.fields + ['user_id']
        read_only_fields = fields


class LifeInfoItemWriteSerializer(serializers.ModelSerializer):
    """创建 / 更新：`title` / `value` 必填且不能是空白串。

    `kind` 的枚举校验由 ModelSerializer 自动生成（传枚举外的值 ⇒ 400），
    前端下拉选项由 meta 下发，两边同源。
    """

    class Meta:
        model = LifeInfoItem
        fields = ['title', 'kind', 'value', 'note', 'tags']

    def validate_title(self, value):
        value = (value or '').strip()
        if not value:
            raise serializers.ValidationError('名称不能为空')
        return value

    def validate_value(self, value):
        # 空串归一：本字段必填，空白就是没填，不静默存一串空格。
        value = (value or '').strip()
        if not value:
            raise serializers.ValidationError('内容不能为空')
        return value

    def validate_note(self, value):
        return (value or '').strip()

    def validate_tags(self, value):
        return (value or '').strip()
