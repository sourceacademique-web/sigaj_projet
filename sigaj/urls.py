from django.contrib.auth import views as auth_views
from django.urls import path

from . import views
from .forms import SigajAuthenticationForm

app_name = 'sigaj'

urlpatterns = [
    path(
        'connexion/',
        auth_views.LoginView.as_view(
            template_name='sigaj/login.html',
            authentication_form=SigajAuthenticationForm,
            redirect_authenticated_user=True,
        ),
        name='login',
    ),
    path('inscription/', views.personnel_register, name='register'),
    path('deconnexion/', auth_views.LogoutView.as_view(), name='logout'),
    path('accueil/', views.home, name='home'),
    path('mes-dossiers/', views.mes_dossiers, name='mes_dossiers'),
    path('mes-interventions/', views.mes_interventions, name='mes_interventions'),
    path('mon-registre/', views.mon_registre, name='mon_registre'),
    path('', views.dossier_list, name='dossier_list'),
    path('dossiers/nouveau/', views.dossier_create, name='dossier_create'),
    path('dossiers/<uuid:case_uuid>/', views.dossier_detail, name='dossier_detail'),
    path('dossiers/<uuid:case_uuid>/modifier/', views.dossier_update, name='dossier_update'),
    path('dossiers/<uuid:case_uuid>/acces/', views.dossier_gerer_acces, name='dossier_gerer_acces'),
    path('dossiers/<uuid:case_uuid>/mandats/nouveau/', views.mandat_create, name='mandat_create'),
    path('dossiers/<uuid:case_uuid>/mandats/<int:mandat_id>/revoquer/', views.mandat_revoke, name='mandat_revoke'),
    path('dossiers/<uuid:case_uuid>/transferer/', views.dossier_transfer, name='dossier_transfer'),
    path('dossiers/<uuid:case_uuid>/jugement/brouillon/', views.jugement_draft_create, name='jugement_draft_create'),
    path('dossiers/<uuid:case_uuid>/jugement/sceller/', views.jugement_seal, name='jugement_seal'),
    path('magistrat/tableau-de-bord/', views.magistrat_dashboard, name='magistrat_dashboard'),
    path('juge/tableau-de-bord/', views.juge_dashboard, name='juge_dashboard'),
    path('juge/role-audience/', views.juge_role_audience, name='juge_role_audience'),
    path('juge/cabinet-delibere/', views.juge_cabinet_deliberer, name='juge_cabinet_deliberer'),
    path('juge/chambre-signature/', views.juge_chambre_signature, name='juge_chambre_signature'),
    path('juge/passerelles/', views.juge_passerelles, name='juge_passerelles'),
    path('juge/mon-registre/', views.juge_mon_registre, name='juge_mon_registre'),
    path('greffier/tableau-de-bord/', views.greffier_dashboard, name='greffier_dashboard'),
    path('greffier/role-audience/', views.greffier_role_audience, name='greffier_role_audience'),
    path('greffier/salle-audition/', views.greffier_salle_audition, name='greffier_salle_audition'),
    path('greffier/coffre-signatures/', views.greffier_coffre_signatures, name='greffier_coffre_signatures'),
    path('greffier/caisse-numerique/', views.greffier_caisse_numerique, name='greffier_caisse_numerique'),
    path('greffier/passerelles/', views.greffier_passerelles, name='greffier_passerelles'),
    path('greffier/moniteur-synchro/', views.greffier_moniteur_synchro, name='greffier_moniteur_synchro'),
    path('greffier/mon-registre/', views.greffier_mon_registre, name='greffier_mon_registre'),
    path('fiches/', views.fiche_individu_list, name='fiche_individu_list'),
    path('fiches/nouvelle/', views.fiche_individu_create, name='fiche_individu_create'),
    path('fiches/<int:pk>/', views.fiche_individu_detail, name='fiche_individu_detail'),
    path('verification-mandat/', views.verification_mandat, name='verification_mandat'),
    path('recherche-individus/', views.recherche_individus, name='recherche_individus'),
]
