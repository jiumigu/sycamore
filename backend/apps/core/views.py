import logging
import os
import subprocess
from datetime import date, datetime

from django.conf import settings
from django.db.models import Max, Q
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import (
    QUOTE_POOL_LEN_RANGE,
    MenuGroup,
    MenuPreference,
    Notification,
    SystemPreset,
    UserProfile,
)


logger = logging.getLogger(__name__)


class DatabaseBackupView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        backup_dir = os.path.join(settings.BASE_DIR, 'media', 'backups')
        os.makedirs(backup_dir, exist_ok=True)

        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = f'sycamore_backup_{timestamp}.sql'
        filepath = os.path.join(backup_dir, filename)

        try:
            db_settings = settings.DATABASES['default']
            cmd = [
                'mysqldump',
                f'--host={db_settings["HOST"]}',
                f'--user={db_settings["USER"]}',
                f'--password={db_settings["PASSWORD"]}',
                db_settings['NAME'],
                '--result-file=' + filepath,
                '--single-transaction',
                '--routines',
                '--triggers',
            ]
            subprocess.run(cmd, check=True)

            return Response({
                'success': True,
                'filename': filename,
                'path': filepath,
                'size': os.path.getsize(filepath),
            })
        except Exception as e:
            return Response({'success': False, 'error': str(e)}, status=500)

    def get(self, request):
        """获取备份历史列表"""
        backup_dir = os.path.join(settings.BASE_DIR, 'media', 'backups')
        if not os.path.exists(backup_dir):
            return Response([])

        backups = []
        for f in sorted(os.listdir(backup_dir), reverse=True):
            if f.endswith('.sql'):
                path = os.path.join(backup_dir, f)
                backups.append({
                    'filename': f,
                    'size': os.path.getsize(path),
                    'created_at': datetime.fromtimestamp(os.path.getmtime(path)).isoformat(),
                })
        return Response(backups[:10])


class QuickRecordView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        content = request.data.get('content', '').strip()
        module = request.data.get('module', 'temporal')

        if not content:
            return Response({'error': '内容不能为空'}, status=400)

        if module == 'temporal':
            from apps.temporal.models import OneDayPage
            OneDayPage.objects.create(
                title=content,
                begin_date=date.today(),
                otype='ONEDAY',
            )
        elif module == 'sugar':
            from apps.sugar.models import SugarRecord
            SugarRecord.objects.create(
                title=content,
                time=date.today(),
                category='other',
                level_of_happiness=5.0,
            )
        elif module == 'goals':
            from apps.inbox.models import InboxItem
            InboxItem.objects.create(
                content=content,
                category='todo',
                status='pending',
                source='manual',
            )
        else:
            # 🔴 未知 module 必须报错。原来的写法是落到函数末尾直接返回
            #    `success: True`：前端把模块名拼错一次，用户看到「已记录」，
            #    而库里什么都没写 —— 典型的静默失败，事后无从查起。
            #    ⚠️ 记账（wealth）不走这里：它有自己的 `/wealth/bill/create/`，
            #       这条通道只处理纯文本记录（日记 / 小确幸 / 待办）。
            return Response(
                {'error': f'不认识的记录类型「{module}」', 'code': 'unknown_module'},
                status=400,
            )

        return Response({'success': True, 'message': '记录成功'})


class NotificationSerializer(serializers.ModelSerializer):
    """通知列表项。

    🔴 字段集合与前端 `notificationApi.ts` 的 `NotificationItem` **逐字对应** ——
       少声明一个 = 静默丢键（§109），前端画出来就是空值。
    """

    class Meta:
        model = Notification
        fields = [
            'id', 'source_module', 'source_object_id', 'category',
            'title', 'body', 'action_url', 'is_read', 'created_at',
        ]


class NotificationViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [AllowAny]
    # 🔴 `serializer_class` 不能省：`ReadOnlyModelViewSet.list` 会在
    #    `get_serializer_class()` 里断言它非空 —— 漏了就是 **list 直接 500**
    #    （v3.62.37 修：上一版只加了 `generate`/`read` 三个 action，
    #     没人调过 list，于是通知中心一直「列表 500、看起来像没有通知」）。
    serializer_class = NotificationSerializer
    queryset = Notification.objects.all()
    ordering = ['-created_at']

    @action(detail=False, methods=['get'])
    def unread_count(self, request):
        count = Notification.objects.filter(is_read=False).count()
        return Response({'count': count})

    @action(detail=False, methods=['post'])
    def generate(self, request):
        """按节流窗口生成通知（默认 30 分钟内只跑一次）。

        🔴 用 **POST** 而不是让 `list` 顺手生成：`GET` 不写库是项目铁律
           （§自我运转 services 铁律 2）。前端在打开通知中心时显式调一次。
        `?force=1` 可跳过节流（调试 / 手动补跑）。
        """
        from .notification_service import NotificationService

        force = request.query_params.get('force') in ('1', 'true', 'True')
        return Response(NotificationService.generate_if_due(force=force))

    @action(detail=True, methods=['post'])
    def read(self, request, pk):
        """标记单条已读（幂等）。"""
        obj = self.get_object()
        if not obj.is_read:
            obj.is_read = True
            obj.save(update_fields=['is_read'])
        return Response({'id': obj.id, 'is_read': True})

    @action(detail=False, methods=['post'])
    def read_all(self, request):
        """全部标为已读；返回真正被改动的条数。"""
        updated = Notification.objects.filter(is_read=False).update(is_read=True)
        return Response({'updated': updated})


class UserProfileSerializer(serializers.ModelSerializer):
    # 合法区间由后端**下发**而不是前端各写一份数字：
    # 项目既有教训（`RATIO_BANDS`）是「阈值只该有一份，前端只负责显示」。
    quote_pool_len_range = serializers.SerializerMethodField()

    class Meta:
        model = UserProfile
        fields = [
            'user_id', 'privacy_mode', 'logseq_path',
            'quote_pool_max_len', 'quote_pool_len_range',
            'motto',
        ]

    def get_quote_pool_len_range(self, obj) -> list:
        return list(QUOTE_POOL_LEN_RANGE)

    def validate_quote_pool_max_len(self, value):
        """区间校验走模型侧的单一真源常量，前端输入框引用同一份（由接口下发）。

        ⚠️ 只在后端挡住越界值是不够的（前端输入框也可能被绕过），
        但也**不做静默夹取** —— 静默改成别的数，用户会以为配置生效了。
        """
        low, high = QUOTE_POOL_LEN_RANGE
        if not (low <= value <= high):
            raise serializers.ValidationError(f'长度上限需在 {low} ~ {high} 字之间')
        return value

class ProfileView(APIView):
    """用户配置（单用户系统，固定 user_id=1）"""

    permission_classes = [AllowAny]

    def get(self, request):
        profile, _ = UserProfile.objects.get_or_create(user_id=1)
        return Response(UserProfileSerializer(profile).data)

    def patch(self, request):
        profile, _ = UserProfile.objects.get_or_create(user_id=1)
        serializer = UserProfileSerializer(profile, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        return Response(serializer.errors, status=400)


class SystemPresetSerializer(serializers.ModelSerializer):
    class Meta:
        model = SystemPreset
        fields = ['preset_type', 'values', 'updated_at']


class SystemPresetViewSet(viewsets.ReadOnlyModelViewSet):
    """系统预设：标签 / 快捷短语，按 preset_type 存取"""

    permission_classes = [AllowAny]
    queryset = SystemPreset.objects.all()
    serializer_class = SystemPresetSerializer

    @action(detail=False, methods=['get'])
    def by_type(self, request):
        """按类型获取预设值，如 ?type=diary_tags"""
        preset_type = request.query_params.get('type', '')
        obj = SystemPreset.objects.filter(preset_type=preset_type).first()
        if not obj:
            return Response({'preset_type': preset_type, 'values': []})
        return Response(self.get_serializer(obj).data)

    @action(detail=False, methods=['post'])
    def save_by_type(self, request):
        """按类型创建/更新预设，body: {preset_type, values}"""
        preset_type = request.data.get('preset_type', '').strip()
        values = request.data.get('values')

        if preset_type not in dict(SystemPreset.PRESET_TYPE_CHOICES):
            return Response({'error': '无效的预设类型'}, status=400)
        if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
            return Response({'error': 'values 必须是字符串列表'}, status=400)

        obj, _ = SystemPreset.objects.update_or_create(
            preset_type=preset_type,
            defaults={'values': values},
        )
        return Response(self.get_serializer(obj).data)


# ========== 菜单管理（动态侧边栏） ==========

DEFAULT_MENU_GROUPS = [
    {'key': 'overview', 'name': '总览', 'sort': 1},
    {'key': 'temporal', 'name': '时间感知', 'sort': 2},
    {'key': 'goals', 'name': '目标与项目', 'sort': 3},
    # 自我运转（v3.61.0）：独立分组，不挂在「目标与项目」下 ——
    # 目标量「要到哪里去」，自我运转量「这一阶段里有没有在动」。
    {'key': 'selfrun', 'name': '自我运转', 'sort': 4},
    {'key': 'health', 'name': '身心健康', 'sort': 5},
    {'key': 'nourishment', 'name': '精神滋养', 'sort': 6},
    {'key': 'wealth', 'name': '财富管理', 'sort': 7},
    {'key': 'connection', 'name': '连接与足迹', 'sort': 8},
    {'key': 'tools', 'name': '工具箱', 'sort': 9},
    {'key': 'system', 'name': '系统运维', 'sort': 10},
    # 展厅（v3.64.0）：独立顶级分组 —— 对外输出端口，与所有「对内记录」分组不同质。
    {'key': 'showroom', 'name': '展厅', 'sort': 11},
]


def ensure_default_menu_groups() -> None:
    """惰性补齐**缺失**的默认分组。

    ⚠️ 与旧版「表空才 seed」的差别：老库也能拿到后来新增的分组 ——
       否则改 `DEFAULT_MENU_GROUPS` 只对新库生效，老库表现为**静默部分修复**
       （新分组永远不出现，还不报错）。
    🔴 只 INSERT 缺失项，**绝不 UPDATE 已有行** —— 用户会在「菜单管理」里
       上下拖分组（这个库就是：`wealth` 已被拖到第 2 位），覆盖 = 把他的排序弄乱。
    ⚠️ sort 与老库已有分组撞号时**不管**（1..9 已被占满，插不进空位）：
       后端 `MenuGroup.Meta.ordering = ['sort_order', 'group_key']`，
       前端再按 sort 稳定排序，撞号时按 `group_key` 字母序 ——
       `selfrun` 落在 `temporal` 之前，正好紧跟在「目标与项目」后面。
    """
    existing = set(MenuGroup.objects.values_list('group_key', flat=True))
    # 逐个 create（不用 bulk_create）：bulk_create 不跑 pre_save，
    # auto_now_add / auto_now 会双双落空（created_at 直接是 NULL）。
    for g in DEFAULT_MENU_GROUPS:
        if g['key'] in existing:
            continue
        MenuGroup.objects.create(
            group_key=g['key'],
            group_name=g['name'],
            sort_order=g['sort'],
        )


class MenuPreferenceSerializer(serializers.ModelSerializer):
    class Meta:
        model = MenuPreference
        fields = ['id', 'menu_key', 'is_favorite', 'sort_order', 'updated_at']


class MenuGroupSerializer(serializers.ModelSerializer):
    class Meta:
        model = MenuGroup
        fields = ['id', 'group_key', 'group_name', 'sort_order', 'is_visible', 'created_at', 'updated_at']


class MenuPreferenceViewSet(viewsets.ReadOnlyModelViewSet):
    """菜单偏好：常用/归档切换 + 批量更新"""

    permission_classes = [AllowAny]
    queryset = MenuPreference.objects.all()
    serializer_class = MenuPreferenceSerializer

    @action(detail=False, methods=['get'])
    def user_prefs(self, request):
        """获取当前用户菜单偏好"""
        user_id = request.query_params.get('user_id', 1)
        prefs = MenuPreference.objects.filter(user_id=user_id)
        return Response(self.get_serializer(prefs, many=True).data)

    @action(detail=False, methods=['post'])
    def batch_update(self, request):
        """批量更新菜单偏好，body: {updates: [{menu_key, is_favorite, sort_order}]}"""
        updates = request.data.get('updates', [])
        if not isinstance(updates, list):
            return Response({'error': 'updates 必须是列表'}, status=400)
        for u in updates:
            menu_key = u.get('menu_key')
            if not menu_key:
                continue
            MenuPreference.objects.update_or_create(
                menu_key=menu_key,
                defaults={
                    'is_favorite': bool(u.get('is_favorite', True)),
                    'sort_order': int(u.get('sort_order', 0)),
                },
            )
        return Response({'success': True, 'updated': len(updates)})


class MenuGroupViewSet(viewsets.ModelViewSet):
    """菜单分组 CRUD（重命名/排序/新增/删除/显隐）"""

    permission_classes = [AllowAny]
    queryset = MenuGroup.objects.all()
    serializer_class = MenuGroupSerializer
    # 🔴 分组是「全量配置清单」，量恒少，禁分页 —— 一旦分组数突破 page_size（10），
    #    排最末的新分组会被截到第 2 页，前端只读第一页 results ⇒ 侧边栏静默少一组。
    pagination_class = None

    def list(self, request, *args, **kwargs):
        ensure_default_menu_groups()
        return super().list(request, *args, **kwargs)

    def perform_create(self, serializer):
        # 新分组默认排在最后
        max_sort = MenuGroup.objects.aggregate(Max('sort_order'))['sort_order__max'] or 0
        serializer.save(sort_order=max_sort + 1)


class GlobalSearchView(APIView):
    """全局搜索 — 跨模块检索，按模块分组"""

    permission_classes = [AllowAny]

    def get(self, request):
        query = request.GET.get('q', '').strip()
        if not query or len(query) < 2:
            return Response({'results': []})

        results = []

        # 1. 摘录馆
        try:
            from apps.toolkit.models import Quote
            for q in Quote.objects.filter(
                Q(content__icontains=query) |
                Q(short_title__icontains=query) |
                Q(tags__icontains=query) |
                Q(author__icontains=query)
            )[:5]:
                results.append({
                    'module': 'quote', 'module_name': '📖 摘录馆',
                    'id': q.id, 'title': q.short_title or q.content[:50],
                    'content': q.content[:100], 'date': q.created_at.strftime('%Y-%m-%d'),
                })
        except Exception as e:
            logger.warning('全局搜索模块「摘录馆」失败: %s', e)

        # 2. 日记流
        try:
            from apps.temporal.models import OneDayPage
            for d in OneDayPage.objects.filter(
                Q(title__icontains=query) | Q(remark__icontains=query)
            )[:5]:
                results.append({
                    'module': 'diary', 'module_name': '📝 日记流',
                    'id': d.oid, 'title': d.title or '无标题',
                    'content': (d.remark or '')[:100], 'date': d.begin_date.isoformat(),
                })
        except Exception as e:
            logger.warning('全局搜索模块「日记流」失败: %s', e)

        # 3. 小确幸
        try:
            from apps.sugar.models import SugarRecord
            for s in SugarRecord.objects.filter(
                Q(title__icontains=query) | Q(joy_type__icontains=query)
            )[:5]:
                results.append({
                    'module': 'sugar', 'module_name': '🍰 小确幸',
                    'id': s.s_id, 'title': s.title[:50],
                    'content': s.title[:100], 'date': s.time.isoformat(),
                })
        except Exception as e:
            logger.warning('全局搜索模块「小确幸」失败: %s', e)

        # 4. 好东西档案馆
        try:
            from apps.treasure.models import GoodThing
            for t in GoodThing.objects.filter(
                Q(name__icontains=query) |
                Q(why_good__icontains=query) |
                Q(avoid_reason__icontains=query) |
                Q(tags__icontains=query)
            )[:5]:
                results.append({
                    'module': 'treasure', 'module_name': '💎 好东西',
                    'id': t.id, 'title': t.name,
                    'content': (t.why_good or t.avoid_reason or '')[:100],
                    'date': t.created_at.strftime('%Y-%m-%d'),
                })
        except Exception as e:
            logger.warning('全局搜索模块「好东西」失败: %s', e)

        # 5. 生活资料库（v3.68.0）
        # 🔴 只发 title、**不发 value**：搜索结果是「找是哪一条」，不是「在这抄号码」。
        #    脱敏规则只有前端 privacy.ts 一份，后端不新造 Python 掩码（必漂移）。
        #    content 发空串由前端不渲染；前端对 title 走 maskText()。
        try:
            from apps.lifeinfo.models import LifeInfoItem
            for info in LifeInfoItem.objects.filter(
                Q(title__icontains=query) |
                Q(value__icontains=query) |
                Q(tags__icontains=query) |
                Q(note__icontains=query)
            )[:5]:
                results.append({
                    'module': 'lifeinfo', 'module_name': '🗂 生活资料',
                    'id': info.item_id, 'title': info.title,
                    'content': '',  # 刻意不发 value，见上
                    'date': info.created_at.strftime('%Y-%m-%d'),
                })
        except Exception as e:
            logger.warning('全局搜索模块「生活资料」失败: %s', e)

        # 按模块分组
        grouped = {}
        for r in results:
            group_key = r['module']
            if group_key not in grouped:
                grouped[group_key] = {'module_name': r['module_name'], 'items': []}
            grouped[group_key]['items'].append(r)

        return Response({
            'query': query,
            'total': len(results),
            'groups': list(grouped.values()),
        })
