from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
# 空前缀：列表就是 `/api/media/`，详情 `/api/media/<media_id>/`。
# `stats/` 与 `creators/` 用 `@action` 挂在同一 ViewSet 上 ——
# router 会把动态路由排在详情正则**之前**，不存在「被当成 pk 的详情请求」那个坑
# （书籍的 `reading-focus/` 是手写路径，才必须手排顺序）。
router.register(r'', views.MediaItemViewSet, basename='media')

urlpatterns = [
    path('', include(router.urls)),
]
