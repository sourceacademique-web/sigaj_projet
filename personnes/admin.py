from django.contrib import admin

from .models import FicheIndividu, Institution, Personnel


@admin.register(Institution)
class InstitutionAdmin(admin.ModelAdmin):
    list_display = ('nom', 'type_institution', 'ville')
    list_filter = ('type_institution',)
    search_fields = ('nom', 'ville')


@admin.register(Personnel)
class PersonnelAdmin(admin.ModelAdmin):
    list_display = ('nom_complet', 'matricule', 'role', 'institution', 'actif')
    list_filter = ('role', 'institution', 'actif')
    search_fields = ('matricule', 'user__username', 'user__first_name', 'post_nom', 'user__last_name')
    readonly_fields = ('personnel_uuid', 'biometric_hash')

    def nom_complet(self, obj):
        return obj.nom_complet
    nom_complet.short_description = 'Nom complet'


@admin.register(FicheIndividu)
class FicheIndividuAdmin(admin.ModelAdmin):
    list_display = ('nom', 'post_nom', 'prenom', 'nin', 'sexe')
    search_fields = ('nom', 'post_nom', 'prenom', 'nin', 'ceni_id')
