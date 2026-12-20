from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import LifeIssueViewSet, LifeLessonViewSet, LifeSampleViewSet, ObsidianConfigViewSet

router = DefaultRouter()
router.register(r'samples', LifeSampleViewSet, basename='life-sample')
router.register(r'obsidian', ObsidianConfigViewSet, basename='obsidian-config')
router.register(r'issues', LifeIssueViewSet, basename='life-issue')
router.register(r'lessons', LifeLessonViewSet, basename='life-lesson')

urlpatterns = [
    path('', include(router.urls)),
]
