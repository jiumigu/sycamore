from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
# 空前缀：由 sycamore/urls.py 挂 `api/vocab/` 下
# 糙话 = /api/vocab/gaps/，词 = /api/vocab/entries/，动作 = /api/vocab/entries/<id>/use/ 等
router.register(r'gaps', views.VocabGapViewSet, basename='vocab-gap')
router.register(r'entries', views.VocabEntryViewSet, basename='vocab-entry')

urlpatterns = [
    path('', include(router.urls)),
]
