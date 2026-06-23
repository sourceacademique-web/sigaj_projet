from django.contrib import admin

from .models import System, SystemAnalysis, Weakness


@admin.register(System)
class SystemAdmin(admin.ModelAdmin):
    list_display = ('name', 'full_name')


@admin.register(Weakness)
class WeaknessAdmin(admin.ModelAdmin):
    list_display = ('title', 'category', 'severity', 'system')
    list_filter = ('category', 'severity')
    search_fields = ('title', 'description', 'solution')


@admin.register(SystemAnalysis)
class SystemAnalysisAdmin(admin.ModelAdmin):
    list_display = ('system', 'created_at')
