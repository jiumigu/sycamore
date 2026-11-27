from django.contrib import admin

from .models import MediaItem


@admin.register(MediaItem)
class MediaItemAdmin(admin.ModelAdmin):
    list_display = ('media_id', 'title', 'creator', 'form', 'status', 'rating', 'closed_on')
    list_filter = ('form', 'status')
    search_fields = ('title', 'creator')
