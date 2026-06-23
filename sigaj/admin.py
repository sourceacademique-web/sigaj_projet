from django.contrib import admin

from .models import Dossier, JournalAudit, Jugement, Mandat, System, SystemAnalysis, Weakness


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


@admin.register(Dossier)
class DossierAdmin(admin.ModelAdmin):
    list_display = ('case_uuid', 'defendant', 'statut', 'jurisdiction', 'prosecutor', 'date_ouverture')
    list_filter = ('statut', 'jurisdiction')
    search_fields = ('case_uuid', 'numero_rmp', 'defendant__nom', 'defendant__post_nom')
    filter_horizontal = ('autorisations_consultation',)


@admin.register(Mandat)
class MandatAdmin(admin.ModelAdmin):
    list_display = ('dossier', 'type_mandat', 'autorite_emettrice', 'date_emission', 'actif', 'revoque_par')
    list_filter = ('type_mandat', 'actif')
    readonly_fields = ('signature_hash', 'date_revocation', 'revoque_par')


@admin.register(Jugement)
class JugementAdmin(admin.ModelAdmin):
    list_display = ('dossier', 'statut', 'enregistre_par', 'tribunal', 'juge', 'date_jugement', 'statut_rehabilitation')
    list_filter = ('statut',)
    readonly_fields = ('signature_hash', 'date_scellement')


@admin.register(JournalAudit)
class JournalAuditAdmin(admin.ModelAdmin):
    list_display = ('action', 'personnel', 'content_type', 'object_id', 'horodatage', 'adresse_ip')
    list_filter = ('action', 'content_type')
    readonly_fields = [f.name for f in JournalAudit._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
