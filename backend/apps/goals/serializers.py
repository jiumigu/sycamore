from datetime import date, datetime

from django.db import models
from rest_framework import serializers

from .models import Action, Goal, GoalReview, Milestone, OutputRecord


class MilestoneSerializer(serializers.ModelSerializer):
    """里程碑序列化器"""

    id = serializers.IntegerField(required=False)
    status_display = serializers.SerializerMethodField()
    reward_amount_display = serializers.SerializerMethodField()
    goal_title = serializers.CharField(source='goal.title', read_only=True)
    goal_deadline = serializers.DateField(source='goal.deadline', read_only=True)

    class Meta:
        model = Milestone
        fields = [
            'id', 'goal', 'goal_title', 'goal_deadline', 'title', 'status', 'status_display',
            'completed_note', 'description', 'order_num', 'target_date',
            'target_value', 'actual_value', 'self_review',
            'reward_amount', 'reward_synced', 'reward_issued_at', 'reward_transaction_id',
            'reward_amount_display',
            'created_at', 'updated_at',
        ]
        read_only_fields = ['goal', 'reward_synced', 'reward_issued_at',
                            'reward_transaction_id', 'created_at', 'updated_at']

    def get_status_display(self, obj):
        return obj.get_status_display()

    def get_reward_amount_display(self, obj):
        """获取实际生效的奖励金额"""
        if obj.reward_amount is not None and obj.reward_amount > 0:
            return float(obj.reward_amount)
        goal = obj.goal
        if goal.enable_reward and goal.default_reward_amount > 0:
            return float(goal.default_reward_amount)
        if goal.enable_reward and goal.reward_value > 0:
            return float(goal.reward_value)
        return float(goal.reward_value) if goal.reward_value else 0


class ActionSerializer(serializers.ModelSerializer):
    """行为记录序列化器"""

    goal_title = serializers.SerializerMethodField()
    milestone_title = serializers.SerializerMethodField()

    class Meta:
        model = Action
        fields = [
            'id', 'goal', 'goal_title', 'milestone', 'milestone_title',
            'name', 'note', 'action_date', 'completion_log', 'is_active',
            'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']

    def get_goal_title(self, obj):
        return obj.goal.title if obj.goal else None

    def get_milestone_title(self, obj):
        return obj.milestone.title if obj.milestone else None

    def validate(self, attrs):
        if attrs.get('milestone') and attrs.get('goal'):
            if attrs['milestone'].goal_id != attrs['goal'].id:
                raise serializers.ValidationError({'milestone': '里程碑必须属于同一个目标'})
        return attrs


class BatchActionSerializer(serializers.Serializer):
    """批量创建行为序列化器"""

    goal_ids = serializers.ListField(child=serializers.IntegerField(), allow_empty=False)
    name = serializers.CharField(max_length=200)
    milestone_id = serializers.IntegerField(required=False, allow_null=True)
    note = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    action_date = serializers.DateField(required=False, allow_null=True)

    def validate_goal_ids(self, value):
        existing_ids = set(Goal.objects.filter(id__in=value).values_list('id', flat=True))
        missing = set(value) - existing_ids
        if missing:
            raise serializers.ValidationError(f'目标不存在: {sorted(missing)}')
        return value

    def validate(self, attrs):
        if attrs.get('milestone_id'):
            milestone = Milestone.objects.filter(id=attrs['milestone_id']).first()
            if not milestone:
                raise serializers.ValidationError({'milestone_id': '里程碑不存在'})
            if milestone.goal_id not in attrs['goal_ids']:
                raise serializers.ValidationError({'milestone_id': '里程碑必须属于选中的目标之一'})
        return attrs


class GoalReviewSerializer(serializers.ModelSerializer):
    """目标回顾序列化器"""

    review_type_display = serializers.SerializerMethodField()
    # 复盘列表要显示「放弃的是哪条」，只给 goal id 等于让前端去猜
    goal_title = serializers.CharField(source='goal.title', read_only=True, default='')

    class Meta:
        model = GoalReview
        fields = [
            'id', 'goal', 'goal_title', 'review_type', 'review_type_display',
            'review_date', 'score', 'what_worked', 'what_blocked',
            'next_adjustment', 'content', 'progress_note', 'created_at',
        ]
        read_only_fields = ['id', 'created_at']

    def get_review_type_display(self, obj):
        return obj.get_review_type_display()


class GoalListSerializer(serializers.ModelSerializer):
    """列表用序列化器——轻量字段"""

    category_display = serializers.SerializerMethodField()
    priority_display = serializers.SerializerMethodField()
    status_display = serializers.SerializerMethodField()
    days_remaining = serializers.SerializerMethodField()
    action_count = serializers.SerializerMethodField()
    milestone_count = serializers.SerializerMethodField()
    is_tracking_mode = serializers.SerializerMethodField()
    sub_goals_count = serializers.SerializerMethodField()
    # 🔴 进度有两个数，必须一起下发（§114.3）：手填的、和账本算的
    progress_source = serializers.SerializerMethodField()
    progress_ledger = serializers.SerializerMethodField()
    parent_goal_name = serializers.CharField(source='parent_goal.title', read_only=True, default='')

    class Meta:
        model = Goal
        fields = [
            'id', 'title', 'description', 'category', 'category_display',
            'tags', 'priority', 'priority_display', 'status', 'status_display',
            'days_remaining',
            'progress_percentage', 'progress_source', 'progress_ledger',
            'start_date', 'deadline', 'year',
            'notes', 'reward_value', 'user_id',
            'enable_reward', 'default_reward_amount', 'goal_completion_bonus', 'total_reward_issued',
            'action_count', 'milestone_count', 'is_tracking_mode',
            'parent_goal', 'parent_goal_name', 'sub_goals_count',
            'life_dimension',
            'created_at', 'updated_at',
        ]

    def get_category_display(self, obj):
        return obj.get_category_display()

    def get_priority_display(self, obj):
        return obj.get_priority_display()

    def get_status_display(self, obj):
        return obj.get_status_display()

    def get_days_remaining(self, obj):
        """计算距离截止日期的剩余天数；无截止日期返回 None，已过期返回 0"""
        if not obj.deadline:
            return None
        today = date.today()
        if obj.deadline < today:
            return 0
        return (obj.deadline - today).days

    def get_action_count(self, obj):
        if hasattr(obj, 'action_count'):
            return obj.action_count
        return obj.actions.count()

    def get_milestone_count(self, obj):
        if hasattr(obj, 'milestone_count'):
            return obj.milestone_count
        return obj.milestones.count()

    def get_progress_source(self, obj):
        """进度来源。当前只有一种：`manual`（手填）。

        🔴 存在的意义是**别让人误以为它是算出来的**：
           `progress_percentage` 是输入字段，接口可写、界面能改；
           系统里另外还有一个可复算的「账本进度」，见 `progress_ledger`。
           两个数并存时人一定会相信更乐观的那个 —— 所以把来源写进数据，
           而不是靠文档记着。
        """
        return 'manual'

    def get_progress_ledger(self, obj):
        """账本口径进度（只读）：有子目标取平均，否则里程碑完成率。

        ⚠️ 返回 `None` 不是 0 —— 「这个目标没有账本」与「账本说 0%」
           是两件事，前端要分开展示（`—` vs `0%`）。
        """
        from .services import GoalProgressService
        return GoalProgressService.ledger_progress(obj)

    def get_is_tracking_mode(self, obj):
        """行为追踪模式：只有1个行为时切换"""
        count = self.get_action_count(obj)
        return count == 1

    def get_sub_goals_count(self, obj):
        return obj.sub_goals.count()


class GoalDetailSerializer(serializers.ModelSerializer):
    """详情用序列化器——嵌套里程碑和行为"""

    category_display = serializers.SerializerMethodField()
    priority_display = serializers.SerializerMethodField()
    status_display = serializers.SerializerMethodField()
    days_remaining = serializers.SerializerMethodField()
    milestones = MilestoneSerializer(many=True, read_only=True)
    actions = ActionSerializer(many=True, read_only=True)
    reviews = GoalReviewSerializer(many=True, read_only=True)
    sub_goals = GoalListSerializer(many=True, read_only=True)
    parent_goal_name = serializers.CharField(source='parent_goal.title', read_only=True, default='')
    # 与列表接口同一组进度字段（2026-12-20）：详情页/子目标弹窗都按账本口径显示，
    # 不能只有卡片带 progress_ledger、详情还拿存储值——同屏两个数又会走岔。
    progress_source = serializers.SerializerMethodField()
    progress_ledger = serializers.SerializerMethodField()

    class Meta:
        model = Goal
        fields = [
            'id', 'title', 'description', 'category', 'category_display',
            'tags', 'priority', 'priority_display', 'status', 'status_display',
            'days_remaining',
            'progress_percentage', 'progress_source', 'progress_ledger',
            'start_date', 'deadline', 'year',
            'notes', 'reward_value', 'user_id',
            'enable_reward', 'default_reward_amount', 'goal_completion_bonus', 'total_reward_issued',
            'decision_quality', 'mental_models_used', 'inversion_check',
            'first_principles', 'circle_check', 'happiness_impact', 'peace_impact',
            'parent_goal', 'parent_goal_name', 'sub_goals',
            'milestones', 'actions', 'reviews',
            'life_dimension',
            'created_at', 'updated_at',
        ]

    def get_progress_source(self, obj):
        return 'manual'

    def get_progress_ledger(self, obj):
        from .services import GoalProgressService
        return GoalProgressService.ledger_progress(obj)

    def get_category_display(self, obj):
        return obj.get_category_display()

    def get_priority_display(self, obj):
        return obj.get_priority_display()

    def get_status_display(self, obj):
        return obj.get_status_display()

    def get_days_remaining(self, obj):
        """计算距离截止日期的剩余天数；无截止日期返回 None，已过期返回 0"""
        if not obj.deadline:
            return None
        today = date.today()
        if obj.deadline < today:
            return 0
        return (obj.deadline - today).days


class GoalCreateUpdateSerializer(serializers.ModelSerializer):
    """创建/更新用序列化器"""

    milestones = MilestoneSerializer(many=True, required=False)
    life_dimension = serializers.CharField(required=True)

    class Meta:
        model = Goal
        fields = [
            'title', 'description', 'category', 'tags', 'priority',
            'status',
            'start_date', 'deadline', 'notes', 'reward_value',
            'enable_reward', 'default_reward_amount', 'goal_completion_bonus',
            'parent_goal', 'life_dimension',
            'milestones',
        ]

    def validate_deadline(self, value):
        if value is None:
            return value
        start_date = self.initial_data.get('start_date')
        if start_date:
            if isinstance(start_date, str):
                start_date = datetime.strptime(start_date, '%Y-%m-%d').date()
            if isinstance(value, str):
                value = datetime.strptime(value, '%Y-%m-%d').date()
            if value < start_date:
                raise serializers.ValidationError('截止日期不能早于开始日期')
        return value

    def validate_tags(self, value):
        if value and len(value) > 10:
            raise serializers.ValidationError('标签数量不能超过10个')
        return value

    def validate_parent_goal(self, value):
        if value and self.instance:
            # 检查循环引用：向上遍历，确保 value 不是 self.instance 的后代
            current = value
            seen = {self.instance.pk}
            while current:
                if current.pk in seen:
                    raise serializers.ValidationError('不允许循环引用父目标')
                seen.add(current.pk)
                current = current.parent_goal
        return value

    def validate_priority(self, value):
        if isinstance(value, str) and value.startswith('p') and len(value) == 2:
            return value
        if isinstance(value, int) and 0 <= value <= 3:
            return f'p{value}'
        return value

    def create(self, validated_data):
        milestones_data = validated_data.pop('milestones', [])
        start_date = validated_data.get('start_date')
        if start_date:
            validated_data['year'] = start_date.year
        goal = Goal.objects.create(**validated_data)
        for idx, m in enumerate(milestones_data):
            Milestone.objects.create(goal=goal, order_num=idx, **m)
        return goal

    def update(self, instance, validated_data):
        milestones_data = validated_data.pop('milestones', None)
        start_date = validated_data.get('start_date')
        if start_date:
            validated_data['year'] = start_date.year
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()

        if milestones_data is not None:
            from .services import GoalProgressService

            existing_ids = set(instance.milestones.values_list('id', flat=True))
            sent_ids = set()
            for m_data in milestones_data:
                m_id = m_data.pop('id', None)
                if m_id and m_id in existing_ids:
                    existing = Milestone.objects.get(id=m_id, goal=instance)
                    # 保护已完成里程碑的状态不被覆盖
                    if existing.status == 'completed':
                        m_data.pop('status', None)
                    for key, value in m_data.items():
                        setattr(existing, key, value)
                    existing.save()
                    sent_ids.add(m_id)
                else:
                    Milestone.objects.create(goal=instance, **m_data)
                    sent_ids.add(m_id)
            # 不删除有奖励记录或已完成的关键里程碑
            to_delete = existing_ids - sent_ids
            if to_delete:
                keep_ids = set(Milestone.objects.filter(
                    id__in=to_delete, reward_synced=True,
                ).values_list('id', flat=True))
                to_delete -= keep_ids
            if to_delete:
                Milestone.objects.filter(id__in=to_delete, goal=instance).delete()

        # 里程碑变更后重新计算进度
        GoalProgressService.recalculate(instance)

        return instance


class GoalStatsSerializer(serializers.Serializer):
    """统计信息序列化器"""

    total_goals = serializers.IntegerField()
    completed_goals = serializers.IntegerField()
    in_progress_goals = serializers.IntegerField()
    overdue_goals = serializers.IntegerField()
    avg_progress = serializers.FloatField()
    by_category = serializers.DictField()
    by_priority = serializers.DictField()
    by_status = serializers.DictField()
    by_year = serializers.DictField()
    popular_tags = serializers.ListField(default=[])


class QuickGoalSerializer(serializers.Serializer):
    """快速创建目标+批量里程碑序列化器"""

    name = serializers.CharField(max_length=255, help_text='目标名称')
    milestone_prefix = serializers.CharField(max_length=255, required=False, allow_blank=True, help_text='里程碑名称前缀')
    year = serializers.IntegerField(min_value=2000, max_value=2100)
    frequency = serializers.ChoiceField(choices=['daily', 'weekly', 'monthly', 'quarterly', 'yearly'], help_text='频率')
    reward_per_milestone = serializers.DecimalField(max_digits=10, decimal_places=2, default=0)
    start_date = serializers.DateField(required=False, allow_null=True, help_text='开始日期')
    end_date = serializers.DateField(required=False, allow_null=True, help_text='结束日期')
    content_order = serializers.ChoiceField(choices=['asc', 'desc'], default='asc', help_text='内容排序：正序(第1天)或倒序(倒计时)')
    display_order = serializers.ChoiceField(choices=['asc', 'desc'], default='asc', help_text='显示排序：日期从早到晚或从晚到早')

    def validate(self, attrs):
        if attrs['frequency'] == 'daily':
            if not attrs.get('start_date') or not attrs.get('end_date'):
                raise serializers.ValidationError('每天频率需要填写开始日期和结束日期')
            if attrs['end_date'] < attrs['start_date']:
                raise serializers.ValidationError('结束日期不能早于开始日期')
        return attrs


class CloneGoalSerializer(serializers.Serializer):
    """复制目标序列化器"""

    name = serializers.CharField(max_length=255, help_text='新目标名称')
    copy_milestones = serializers.BooleanField(default=True, help_text='是否复制里程碑')
    copy_actions = serializers.BooleanField(default=True, help_text='是否复制行为记录')


class MilestoneToggleSerializer(serializers.Serializer):
    """里程碑状态切换序列化器"""

    status = serializers.ChoiceField(choices=Milestone.STATUS_CHOICES, required=False)
    completed_note = serializers.CharField(required=False, allow_blank=True)
    self_review = serializers.CharField(required=False, allow_blank=True)
    actual_value = serializers.DecimalField(max_digits=12, decimal_places=2, required=False)


class OutputRecordSerializer(serializers.ModelSerializer):
    """产出记录序列化器"""

    quality_display = serializers.SerializerMethodField()
    category_display = serializers.SerializerMethodField()
    difficulty_display = serializers.SerializerMethodField()
    fail_type_display = serializers.SerializerMethodField()
    # 🔴 发生日期改为**必填**：统计与列表都按它过滤，留空 ⇒ 这条记录
    #    既进不了「近 30 天」，也进不了「今年」，等于人间蒸发（v3.62.39 之前
    #    确实有 1 条这么丢了）。宁可在录入时 400，也不要事后静默少一条。
    occurred_at = serializers.DateField(required=True)

    class Meta:
        model = OutputRecord
        fields = [
            'id', 'title', 'category', 'category_display',
            'expected_result', 'actual_result',
            'quality', 'quality_display',
            'difficulty', 'difficulty_display',
            'fail_reason', 'fail_type', 'fail_type_display',
            'lesson_learned', 'occurred_at',
            'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']

    def get_quality_display(self, obj):
        return obj.get_quality_display()

    def get_category_display(self, obj):
        return obj.get_category_display()

    def get_difficulty_display(self, obj):
        return obj.get_difficulty_display()

    def get_fail_type_display(self, obj):
        return obj.get_fail_type_display() if obj.fail_type else ''


class OutputStatsSerializer(serializers.Serializer):
    """产出统计序列化器

    🔴 这里是一张**显式白名单**：少声明一个字段 = 前端静默丢键（§109）。
       新增统计项必须同时加在这里，否则接口看着 200、前端拿到的就是 undefined。
    """

    window = serializers.CharField()
    total_records = serializers.IntegerField()
    good_count = serializers.IntegerField()
    defective_count = serializers.IntegerField()
    waste_count = serializers.IntegerField()
    redo_count = serializers.IntegerField()
    yield_rate = serializers.FloatField()
    defect_rate = serializers.FloatField()
    waste_rate = serializers.FloatField()
    # 样本门槛：低于 min_sample 时 sample_enough=False，前端不显示比例
    min_sample = serializers.IntegerField()
    sample_enough = serializers.BooleanField()
    by_category = serializers.DictField()
    # `by_difficulty` 于 v3.62.39 停用（默认值占 16/22，且原页面结论是写死的文案）
    by_fail_type = serializers.ListField()
    top_fail_type = serializers.JSONField(allow_null=True)
    fail_type_missing = serializers.IntegerField()
    undated_count = serializers.IntegerField()
    monthly_trend = serializers.ListField()


class GoalCheckupRowSerializer(serializers.Serializer):
    """过程检查单行

    显式白名单：与 `OutputStatsSerializer` 同一条理由 —— 少声明一个键，
    前端就恒显 `--`，而且不会报错（§109 同族问题）。新增字段必须同时改这里。
    """

    id = serializers.IntegerField()
    title = serializers.CharField()
    status = serializers.CharField()
    category = serializers.CharField()
    priority = serializers.CharField()
    life_dimension = serializers.CharField()
    progress = serializers.IntegerField()
    # 时间进度可能是 None（无截止日 / 无开始日 / 跨度太长），null 不是 0
    time_progress = serializers.FloatField(allow_null=True)
    progress_gap = serializers.FloatField(allow_null=True)
    time_progress_reason = serializers.CharField()
    start_date = serializers.DateField(allow_null=True)
    deadline = serializers.DateField(allow_null=True)
    days_left = serializers.IntegerField(allow_null=True)
    last_activity_at = serializers.DateField(allow_null=True)
    days_since_activity = serializers.IntegerField(allow_null=True)
    milestones_total = serializers.IntegerField()
    milestones_done = serializers.IntegerField()
    verdict = serializers.CharField()
    verdict_label = serializers.CharField()


class GoalCheckupSerializer(serializers.Serializer):
    """过程检查结果 —— 阈值随结果一起下发，前端不硬编码"""

    as_of = serializers.DateField()
    stall_days = serializers.IntegerField()
    behind_gap = serializers.IntegerField()
    horizon_years = serializers.IntegerField()
    summary = serializers.DictField()
    rows = GoalCheckupRowSerializer(many=True)
