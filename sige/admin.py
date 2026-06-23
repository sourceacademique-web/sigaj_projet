from django.contrib import admin

from .models import Detenu, System, SystemAnalysis, Weakness


@admin.register(Detenu)
class DetenuAdmin(admin.ModelAdmin):
    list_display = ('inmate_uuid', 'jugement', 'etablissement', 'statut', 'date_entree', 'date_liberation_calculee')
    list_filter = ('statut', 'etablissement', 'perpetuite')
    readonly_fields = ('inmate_uuid', 'date_liberation_calculee', 'date_creation')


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
