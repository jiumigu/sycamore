from django.contrib import admin

from .models import DamsAction, DamsMedia, DamsResource


@admin.register(DamsMedia)
class DamsMediaAdmin(admin.ModelAdmin):
    list_display = ['name', 'media_type', 'scan_mode', 'can_write', 'is_single_point',
                    'capacity_gb', 'last_scanned_at']
    list_filter = ['media_type', 'scan_mode', 'can_write', 'is_single_point']


@admin.register(DamsResource)
class DamsResourceAdmin(admin.ModelAdmin):
    list_display = ['rel_path', 'media', 'size_mb', 'verdict', 'title_key', 'decided_on']
    list_filter = ['verdict', 'media']
    search_fields = ['rel_path', 'title_key']


@admin.register(DamsAction)
class DamsActionAdmin(admin.ModelAdmin):
    list_display = ['resource', 'action', 'acted_on', 'freed_mb']
    list_filter = ['action', 'acted_on']
    date_hierarchy = 'acted_on'
