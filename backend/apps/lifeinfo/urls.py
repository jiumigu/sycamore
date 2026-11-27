from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
# 空前缀：列表 = `/api/lifeinfo/`，详情 = `/api/lifeinfo/<item_id>/`，
# meta = `/api/lifeinfo/meta/`（router 把动态路由排在详情正则之前）。
router.register(r'', views.LifeInfoItemViewSet, basename='lifeinfo')

urlpatterns = [
    path('', include(router.urls)),
]
