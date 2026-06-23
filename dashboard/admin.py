from django.contrib import admin

from .models import GlobalSummary, WeaknessCategory


@admin.register(WeaknessCategory)
class WeaknessCategoryAdmin(admin.ModelAdmin):
    list_display = ('order', 'title', 'slug')
    list_display_links = ('title',)
    list_editable = ('order',)
    prepopulated_fields = {'slug': ('title',)}
    ordering = ('order',)


@admin.register(GlobalSummary)
class GlobalSummaryAdmin(admin.ModelAdmin):
    list_display = ('order', 'title')
    list_display_links = ('title',)
    list_editable = ('order',)
    ordering = ('order',)
