from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register(r'media', views.DamsMediaViewSet, basename='dams-media')
router.register(r'resources', views.DamsResourceViewSet, basename='dams-resource')
router.register(r'actions', views.DamsActionViewSet, basename='dams-action')
router.register(r'import-batches', views.DamsImportBatchViewSet, basename='dams-import-batch')

urlpatterns = [
    # 四条字面路径排最前：不与 router 的前缀重叠，但顺序先写清楚，
    # 免得以后加 `resources/<pk>/` 之类的规则时把它们吃掉（书籍 authors 栽过）
    path('overview/', views.DamsOverviewView.as_view()),
    path('backup/', views.DamsBackupView.as_view()),
    path('scan-guide/', views.DamsScanGuideView.as_view()),
    path('scan-script/', views.DamsScanScriptView.as_view()),
    path('check/', views.DamsCheckView.as_view()),
    path('', include(router.urls)),
]
