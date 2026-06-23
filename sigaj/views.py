from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.core.exceptions import PermissionDenied
from django.db import models
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from personnes.decorators import role_required
from personnes.models import FicheIndividu, Personnel

from . import interventions, nullites, permissions, security
from .forms import (
    DossierAccesForm,
    DossierForm,
    DossierTransferForm,
    DossierUpdateForm,
    FicheIndividuForm,
    JugementDraftForm,
    JugementSealForm,
    MandatForm,
    MandatRevokeForm,
    PersonnelRegistrationForm,
)
from .models import Dossier, JournalAudit, Jugement, Mandat


def _log_audit(request, action, obj, motif=''):
    return security.write_audit_log(request, action, obj=obj, motif=motif)


@login_required
def mes_dossiers(request):
    """Dossiers dont l'utilisateur est responsable direct (créateur,
    magistrat instructeur, juge ou greffier traitant) — plus étroit que
    « Mes interventions » : c'est ICI qu'on retrouve le filtre par statut
    qui existait sur la liste générale des dossiers."""
    personnel = getattr(request.user, 'personnel', None)
    if personnel is None:
        raise PermissionDenied("Aucun profil personnel associé à ce compte.")

    dossiers = interventions.mes_dossiers(personnel)
    statut_filtre = request.GET.get('statut') or None
    if request.GET.get('actif') == '1':
        dossiers = dossiers.filter(statut__in=(Dossier.STATUT_OUVERT, Dossier.STATUT_EN_INSTRUCTION))
    elif statut_filtre:
        dossiers = dossiers.filter(statut=statut_filtre)

    return render(request, 'sigaj/mes_dossiers.html', {
        'dossiers': dossiers, 'statut_filtre': statut_filtre, 'statut_choices': Dossier.STATUT_CHOICES,
    })


@login_required
def mes_interventions(request):
    """Vue transversale, ouverte à tout personnel quel que soit son rôle :
    tous les dossiers et fiches individuelles où il est intervenu, même
    sans en être responsable — témoin, consultation, transfert reçu,
    signature d'un mandat ou d'un jugement qui s'y rattache. Le paramètre
    `vue=scelles` bascule sur les actes personnellement signés."""
    personnel = getattr(request.user, 'personnel', None)
    if personnel is None:
        raise PermissionDenied("Aucun profil personnel associé à ce compte.")

    vue = 'scelles' if request.GET.get('vue') == 'scelles' else 'en_cours'
    actes_scelles = None
    if vue == 'scelles':
        dossiers, fiches = [], []
        actes_scelles = interventions.actes_scelles_signes_par(personnel)
    else:
        dossiers, fiches = interventions.dossiers_et_fiches_intervenus(personnel)

    return render(request, 'sigaj/mes_interventions.html', {
        'vue': vue, 'dossiers': dossiers, 'fiches': fiches, 'actes_scelles': actes_scelles,
    })


@login_required
def mon_registre(request):
    """Historique d'accès personnel, ouvert à tout personnel quel que soit
    son rôle — équivalent générique de `greffier_mon_registre` /
    `juge_mon_registre`, utilisé par la sous-rubrique « Mes interventions »
    de la sidebar commune à tous les rôles."""
    personnel = getattr(request.user, 'personnel', None)
    if personnel is None:
        raise PermissionDenied("Aucun profil personnel associé à ce compte.")
    entrees = JournalAudit.objects.filter(personnel=personnel).order_by('-horodatage')[:200]
    return render(request, 'sigaj/mon_registre.html', {'entrees': entrees})


def _signature_personnel(request):
    """Le profil dont le PIN biométrique doit être vérifié pour sceller un
    acte. Un superutilisateur (maintenance technique) ne porte pas de
    signature judiciaire et passe ce contrôle — il ne peut pas pour autant
    modifier un acte déjà signé (cf. JournalAudit, lecture seule)."""
    if request.user.is_superuser:
        return None
    return request.user.personnel


def _dossiers_visibles(personnel):
    qs = Dossier.objects.select_related('jurisdiction', 'prosecutor__user', 'defendant', 'jugement')
    if personnel.user.is_superuser:
        return qs
    if personnel.role == Personnel.ROLE_OPJ:
        # Accès étendu : un OPJ voit les faits de tous les dossiers de son
        # institution (y compris ceux ouverts par ses collègues), mais les
        # informations personnelles du prévenu restent filtrées séparément
        # (cf. permissions.opj_voit_infos_personnelles).
        return qs.filter(jurisdiction=personnel.institution)
    if personnel.role == Personnel.ROLE_MAGISTRAT_PARQUET:
        return qs.filter(prosecutor=personnel)
    if personnel.role == Personnel.ROLE_MAGISTRAT_SIEGE:
        return qs.filter(
            models.Q(jugement__juge=personnel) |
            models.Q(jurisdiction=personnel.institution, statut=Dossier.STATUT_EN_INSTRUCTION)
        ).distinct()
    if personnel.role == Personnel.ROLE_GREFFIER:
        return qs.filter(jurisdiction=personnel.institution)
    return qs.none()


@role_required(
    Personnel.ROLE_OPJ,
    Personnel.ROLE_MAGISTRAT_PARQUET,
    Personnel.ROLE_MAGISTRAT_SIEGE,
    Personnel.ROLE_GREFFIER,
)
def dossier_list(request):
    statut_filtre = request.GET.get('statut') or None

    dossiers = _dossiers_visibles(request.user.personnel)
    if statut_filtre:
        dossiers = dossiers.filter(statut=statut_filtre)

    context = {
        'dossiers': dossiers,
        'statut_filtre': statut_filtre,
        'statut_choices': Dossier.STATUT_CHOICES,
    }
    return render(request, 'sigaj/dossier_list.html', context)


def _dossier_chronologie(dossier):
    """Reconstitue la timeline d'audit du dossier (vue 360° du juge) en
    fusionnant les entrées du JournalAudit liées au dossier lui-même, à ses
    mandats et à son jugement — ces actes portent chacun leur propre
    `content_type`/`object_id` (GenericForeignKey), il n'existe pas de FK
    directe dossier→audit à interroger en une seule requête."""
    objets = [dossier, *dossier.mandats.all()]
    if hasattr(dossier, 'jugement'):
        objets.append(dossier.jugement)
    entries = JournalAudit.objects.none()
    for objet in objets:
        content_type = ContentType.objects.get_for_model(objet)
        entries = entries | JournalAudit.objects.filter(content_type=content_type, object_id=objet.pk)
    return entries.select_related('personnel').order_by('horodatage')


@role_required(
    Personnel.ROLE_OPJ,
    Personnel.ROLE_MAGISTRAT_PARQUET,
    Personnel.ROLE_MAGISTRAT_SIEGE,
    Personnel.ROLE_GREFFIER,
)
def dossier_detail(request, case_uuid):
    personnel = request.user.personnel
    dossier = get_object_or_404(_dossiers_visibles(personnel), case_uuid=case_uuid)
    _log_audit(request, JournalAudit.ACTION_CONSULTATION, dossier)
    voit_chronologie = request.user.is_superuser or personnel.role == Personnel.ROLE_MAGISTRAT_SIEGE
    context = {
        'dossier': dossier,
        'alertes_procedure': nullites.detecter_alertes(dossier),
        'voit_infos_personnelles': (
            request.user.is_superuser
            or permissions.opj_voit_infos_personnelles(personnel, dossier.defendant)
        ),
        'peut_modifier_dossier': (
            request.user.is_superuser
            or personnel.role in (Personnel.ROLE_GREFFIER, Personnel.ROLE_MAGISTRAT_PARQUET)
            or permissions.opj_peut_modifier_dossier(personnel, dossier)
        ),
        'peut_gerer_acces': (
            request.user.is_superuser
            or permissions.peut_gerer_autorisations(personnel, dossier)
        ),
        'voit_chronologie': voit_chronologie,
        'chronologie': _dossier_chronologie(dossier) if voit_chronologie else None,
    }
    return render(request, 'sigaj/dossier_detail.html', context)


@role_required(Personnel.ROLE_OPJ, Personnel.ROLE_GREFFIER)
def dossier_create(request):
    if request.method == 'POST':
        form = DossierForm(request.POST)
        if form.is_valid():
            dossier = form.save(commit=False)
            dossier.jurisdiction = request.user.personnel.institution
            dossier.cree_par = request.user.personnel
            dossier.save()
            _log_audit(request, JournalAudit.ACTION_CREATION, dossier)
            messages.success(request, "Le dossier a été créé avec succès.")
            return redirect('sigaj:dossier_detail', case_uuid=dossier.case_uuid)
    else:
        form = DossierForm()

    return render(request, 'sigaj/dossier_form.html', {'form': form, 'mode': 'create'})


@role_required(Personnel.ROLE_GREFFIER, Personnel.ROLE_MAGISTRAT_PARQUET, Personnel.ROLE_OPJ)
def dossier_update(request, case_uuid):
    personnel = request.user.personnel
    dossier = get_object_or_404(_dossiers_visibles(personnel), case_uuid=case_uuid)

    if not (
        request.user.is_superuser
        or personnel.role in (Personnel.ROLE_GREFFIER, Personnel.ROLE_MAGISTRAT_PARQUET)
        or permissions.opj_peut_modifier_dossier(personnel, dossier)
    ):
        raise PermissionDenied(
            "Un OPJ ne peut compléter que les dossiers qu'il a lui-même ouverts, "
            "et seulement avant leur transmission au parquet."
        )

    if not request.user.is_superuser and hasattr(dossier, 'jugement') and dossier.jugement.statut == Jugement.STATUT_SCELLE:
        raise PermissionDenied(
            "Ce dossier est verrouillé : le jugement a été scellé par co-signature et ne peut plus être modifié."
        )

    if not request.user.is_superuser and dossier.statut == Dossier.STATUT_CLASSE:
        raise PermissionDenied(
            "Ce dossier est classé sans suite : il est archivé en lecture seule et ne peut plus être modifié."
        )

    if request.method == 'POST':
        form = DossierUpdateForm(request.POST, instance=dossier)
        if form.is_valid():
            form.save()
            _log_audit(request, JournalAudit.ACTION_MODIFICATION, dossier)
            messages.success(request, "Le dossier a été mis à jour avec succès.")
            return redirect('sigaj:dossier_detail', case_uuid=dossier.case_uuid)
    else:
        form = DossierUpdateForm(instance=dossier)

    return render(request, 'sigaj/dossier_form.html', {'form': form, 'mode': 'update', 'dossier': dossier})


@login_required
def dossier_gerer_acces(request, case_uuid):
    personnel = getattr(request.user, 'personnel', None)
    if personnel is None:
        raise PermissionDenied("Aucun profil personnel associé à ce compte.")

    dossier = get_object_or_404(_dossiers_visibles(personnel), case_uuid=case_uuid)

    if not (request.user.is_superuser or permissions.peut_gerer_autorisations(personnel, dossier)):
        raise PermissionDenied(
            "Seul le créateur du dossier, le magistrat instructeur ou un "
            "administrateur peut gérer les autorisations de consultation."
        )

    if request.method == 'POST':
        form = DossierAccesForm(request.POST, instance=dossier, institution=dossier.jurisdiction)
        if form.is_valid():
            form.save()
            _log_audit(
                request, JournalAudit.ACTION_MODIFICATION, dossier,
                motif="Mise à jour des autorisations de consultation des informations personnelles",
            )
            messages.success(request, "Les autorisations de consultation ont été mises à jour.")
            return redirect('sigaj:dossier_detail', case_uuid=dossier.case_uuid)
    else:
        form = DossierAccesForm(instance=dossier, institution=dossier.jurisdiction)

    return render(request, 'sigaj/dossier_acces_form.html', {'form': form, 'dossier': dossier})


@role_required(Personnel.ROLE_MAGISTRAT_PARQUET)
def mandat_create(request, case_uuid):
    """issueJudicialWarrant — émission d'un mandat par le magistrat du
    parquet saisi du dossier. Le verrou territorial est vérifié explicitement
    (403 + alerte d'audit) avant toute écriture, et la signature électronique
    (PIN biométrique) est exigée pour sceller l'acte."""
    dossier = get_object_or_404(Dossier, case_uuid=case_uuid)
    personnel = request.user.personnel
    security.enforce_territorial_lock(request, personnel, dossier)

    if request.method == 'POST':
        form = MandatForm(request.POST, personnel=_signature_personnel(request))
        if form.is_valid():
            with transaction.atomic():
                mandat = form.save(commit=False)
                mandat.dossier = dossier
                mandat.autorite_emettrice = personnel
                mandat.signature_hash = security.generate_signature_hash(
                    personnel, f"{dossier.case_uuid}|{mandat.type_mandat}|{mandat.date_emission}"
                )
                mandat.save()
                if dossier.statut == Dossier.STATUT_OUVERT:
                    dossier.statut = Dossier.STATUT_EN_INSTRUCTION
                    dossier.save()
                # Propagation automatique : le statut "Recherché" est dérivé en
                # temps réel des mandats actifs (cf. verification_mandat), visible
                # immédiatement par les OPJ et agents connectés au même serveur.
                _log_audit(request, JournalAudit.ACTION_CREATION, mandat)
            messages.success(request, "Le mandat a été enregistré et signé électroniquement.")
            return redirect('sigaj:dossier_detail', case_uuid=dossier.case_uuid)
    else:
        form = MandatForm(personnel=_signature_personnel(request))

    return render(request, 'sigaj/magistrat/mandat_form.html', {'form': form, 'dossier': dossier})


@role_required(Personnel.ROLE_MAGISTRAT_PARQUET)
def mandat_revoke(request, case_uuid, mandat_id):
    """revokeJudicialWarrant — annule un mandat actif et bascule
    instantanément son état, visible des OPJ et de l'administration
    pénitentiaire connectés au même serveur local."""
    dossier = get_object_or_404(Dossier, case_uuid=case_uuid)
    personnel = request.user.personnel
    security.enforce_territorial_lock(request, personnel, dossier)
    mandat = get_object_or_404(Mandat, pk=mandat_id, dossier=dossier)

    if not mandat.actif:
        messages.info(request, "Ce mandat est déjà inactif.")
        return redirect('sigaj:dossier_detail', case_uuid=dossier.case_uuid)

    if request.method == 'POST':
        form = MandatRevokeForm(request.POST, personnel=_signature_personnel(request))
        if form.is_valid():
            with transaction.atomic():
                mandat.actif = False
                mandat.date_revocation = timezone.now()
                mandat.motif_revocation = form.cleaned_data['motif']
                mandat.revoque_par = personnel
                mandat.save()
                _log_audit(
                    request, JournalAudit.ACTION_MODIFICATION, mandat,
                    motif=f"Révocation du mandat : {form.cleaned_data['motif']}",
                )
            messages.success(request, "Le mandat a été révoqué ; la fin de recherche est propagée immédiatement.")
            return redirect('sigaj:dossier_detail', case_uuid=dossier.case_uuid)
    else:
        form = MandatRevokeForm(personnel=_signature_personnel(request))

    return render(request, 'sigaj/magistrat/mandat_revoke_confirm.html', {'form': form, 'dossier': dossier, 'mandat': mandat})


def _generer_faits_procedure(dossier):
    """Pré-remplissage de la section « Faits et procédure » du canevas
    (Art. 17 CPP) à partir des seules données déjà connues du dossier — un
    point de départ à corriger par le greffier, jamais un texte définitif."""
    lignes = [
        f"Le dossier {dossier.numero_rmp or dossier.case_uuid} a été ouvert le "
        f"{dossier.date_ouverture:%d/%m/%Y} auprès de {dossier.jurisdiction}, "
        f"sous la direction du magistrat instructeur {dossier.prosecutor}.",
        f"Faits reprochés : {dossier.nature_infraction}",
    ]
    mandats = list(dossier.mandats.order_by('date_emission'))
    if mandats:
        lignes.append("Mesures prises au cours de l'instruction :")
        for mandat in mandats:
            etat = "actif" if mandat.actif else "révoqué"
            lignes.append(
                f"- {mandat.get_type_mandat_display()} émis le {mandat.date_emission:%d/%m/%Y} "
                f"par {mandat.autorite_emettrice} ({etat})."
            )
    return '\n'.join(lignes)


@role_required(Personnel.ROLE_GREFFIER)
def jugement_draft_create(request, case_uuid):
    """draftJudgmentMin — le greffier rédige la minute d'audience. L'acte
    reste un brouillon, sans valeur juridique, jusqu'à son scellement par le
    magistrat du siège (jugement_seal)."""
    personnel = request.user.personnel
    dossier = get_object_or_404(
        _dossiers_visibles(personnel), case_uuid=case_uuid, statut=Dossier.STATUT_EN_INSTRUCTION,
    )
    security.enforce_territorial_lock(request, personnel, dossier)

    if hasattr(dossier, 'jugement'):
        messages.info(request, "Une minute existe déjà pour ce dossier.")
        return redirect('sigaj:dossier_detail', case_uuid=dossier.case_uuid)

    if request.method == 'POST':
        form = JugementDraftForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                jugement = form.save(commit=False)
                jugement.dossier = dossier
                jugement.enregistre_par = personnel
                jugement.statut = Jugement.STATUT_BROUILLON
                jugement.save()
                _log_audit(request, JournalAudit.ACTION_CREATION, jugement, motif="Rédaction de la minute d'audience")
            messages.success(request, "La minute a été enregistrée ; elle attend le scellement du magistrat.")
            return redirect('sigaj:dossier_detail', case_uuid=dossier.case_uuid)
    else:
        form = JugementDraftForm(initial={'faits_procedure': _generer_faits_procedure(dossier)})

    return render(request, 'sigaj/greffier/jugement_draft_form.html', {'form': form, 'dossier': dossier})


@role_required(Personnel.ROLE_MAGISTRAT_SIEGE)
def jugement_seal(request, case_uuid):
    """sealAndSignJudgment / signElectronicAct — le magistrat du siège relit
    la minute rédigée par le greffier et la scelle par co-signature
    biométrique (les deux PIN sont exigés conjointement) ; c'est cet acte,
    et non la rédaction, qui clôture juridiquement le dossier."""
    personnel = request.user.personnel
    dossier = get_object_or_404(
        _dossiers_visibles(personnel), case_uuid=case_uuid, statut=Dossier.STATUT_EN_INSTRUCTION,
    )
    security.enforce_territorial_lock(request, personnel, dossier)
    jugement = get_object_or_404(Jugement, dossier=dossier, statut=Jugement.STATUT_BROUILLON)
    greffier = jugement.enregistre_par

    if request.method == 'POST':
        form = JugementSealForm(request.POST, instance=jugement, magistrat=personnel, greffier=greffier)
        if form.is_valid():
            with transaction.atomic():
                jugement = form.save(commit=False)
                jugement.tribunal = personnel.institution
                jugement.juge = personnel
                jugement.statut = Jugement.STATUT_SCELLE
                jugement.date_scellement = timezone.now()
                jugement.signature_hash = security.generate_dual_signature_hash(
                    f"{dossier.case_uuid}|{jugement.date_jugement}|{jugement.dispositif}",
                    personnel, greffier,
                )
                jugement.save()
                dossier.statut = Dossier.STATUT_JUGE
                dossier.save()
                _log_audit(
                    request, JournalAudit.ACTION_MODIFICATION, jugement,
                    motif=f"Scellement du jugement (co-signature avec {greffier})",
                )
            messages.success(request, "Le jugement a été scellé par co-signature biométrique.")
            return redirect('sigaj:dossier_detail', case_uuid=dossier.case_uuid)
    else:
        form = JugementSealForm(instance=jugement, magistrat=personnel, greffier=greffier)

    return render(request, 'sigaj/magistrat/jugement_seal_form.html', {'form': form, 'dossier': dossier, 'jugement': jugement})


@role_required(Personnel.ROLE_MAGISTRAT_PARQUET)
def dossier_transfer(request, case_uuid):
    """transferCase — transfère la compétence d'un dossier vers une autre
    juridiction et un autre magistrat instructeur."""
    dossier = get_object_or_404(Dossier, case_uuid=case_uuid)
    personnel = request.user.personnel
    security.enforce_territorial_lock(request, personnel, dossier)

    if request.method == 'POST':
        form = DossierTransferForm(
            request.POST, personnel=_signature_personnel(request), current_jurisdiction=dossier.jurisdiction
        )
        if form.is_valid():
            destination = form.cleaned_data['destination_jurisdiction']
            nouveau_prosecutor = form.cleaned_data['nouveau_prosecutor']
            motif = form.cleaned_data['motif']
            with transaction.atomic():
                ancienne_juridiction = dossier.jurisdiction
                dossier.jurisdiction = destination
                dossier.prosecutor = nouveau_prosecutor
                dossier.save()
                _log_audit(
                    request, JournalAudit.ACTION_MODIFICATION, dossier,
                    motif=(
                        f"Transfert de compétence : {ancienne_juridiction} → {destination} "
                        f"(nouveau magistrat instructeur : {nouveau_prosecutor}). Motif : {motif}"
                    ),
                )
            messages.success(request, f"Le dossier a été transféré vers {destination}.")
            return redirect('sigaj:dossier_detail', case_uuid=dossier.case_uuid)
    else:
        form = DossierTransferForm(personnel=_signature_personnel(request), current_jurisdiction=dossier.jurisdiction)

    return render(request, 'sigaj/magistrat/dossier_transfer_form.html', {'form': form, 'dossier': dossier})


@role_required(Personnel.ROLE_MAGISTRAT_PARQUET)
def magistrat_dashboard(request):
    """Tableau de bord du magistrat du Parquet (poursuite) : file d'instruction
    et mandats émis, calculés à la volée (jamais stockés) pour éviter toute
    falsification d'évaluation de performance, conformément à
    `performance_metrics` du SIGM. Distinct du tableau de bord du juge
    (`juge_dashboard`) : le Parquet instruit à charge, le siège arbitre."""
    personnel = request.user.personnel
    dossiers = _dossiers_visibles(personnel)

    context = {
        'dossiers_a_instruire': dossiers.filter(statut=Dossier.STATUT_OUVERT),
        'dossiers_en_instruction': dossiers.filter(statut=Dossier.STATUT_EN_INSTRUCTION),
        'dossiers_juges': dossiers.filter(statut=Dossier.STATUT_JUGE),
        'mandats_actifs': Mandat.objects.filter(autorite_emettrice=personnel, actif=True).select_related('dossier'),
        'nb_dossiers_instruits': dossiers.count(),
        'nb_dossiers_juges': dossiers.filter(statut=Dossier.STATUT_JUGE).count(),
    }
    return render(request, 'sigaj/magistrat/dashboard.html', context)


@role_required(Personnel.ROLE_MAGISTRAT_SIEGE)
def juge_dashboard(request):
    """Tableau de bord du magistrat du Siège (juge) : à la différence du
    Parquet, qui instruit à charge, le juge est l'arbitre impartial — son
    écran met en avant le rôle d'audience, les délibérés en attente de
    scellement et l'historique de ses jugements scellés, sans jamais
    l'exposer aux seuls réquisitoires du procureur."""
    personnel = request.user.personnel
    dossiers = _dossiers_visibles(personnel)

    role_audience_annote = _juge_role_audience(personnel)
    deliberes = _juge_deliberes(personnel)
    jugements_scelles = _juge_jugements_scelles(personnel)

    context = {
        'role_audience': role_audience_annote,
        'deliberes': deliberes,
        'jugements_scelles': jugements_scelles,
        'nb_role_audience': len(role_audience_annote),
        'nb_deliberes': deliberes.count(),
        'nb_jugements_scelles': jugements_scelles.count(),
    }
    return render(request, 'sigaj/magistrat/dashboard_juge.html', context)


def _juge_role_audience(personnel):
    """Dossiers en instruction visibles par ce juge, sans minute rédigée
    encore, annotés des alertes de procédure (cf. sigaj/nullites.py)."""
    dossiers = _dossiers_visibles(personnel).filter(statut=Dossier.STATUT_EN_INSTRUCTION, jugement__isnull=True)
    annote = []
    for dossier in dossiers:
        alertes = nullites.detecter_alertes(dossier)
        annote.append({'dossier': dossier, 'alertes': alertes, 'gravite_max': nullites.gravite_maximale(alertes)})
    return annote


def _juge_deliberes(personnel):
    """Minutes rédigées par le greffier, en attente de scellement, pour les
    dossiers visibles par ce juge."""
    return Jugement.objects.filter(
        dossier__in=_dossiers_visibles(personnel), statut=Jugement.STATUT_BROUILLON
    ).select_related('dossier__defendant', 'enregistre_par')


def _juge_jugements_scelles(personnel):
    return Jugement.objects.filter(
        juge=personnel, statut=Jugement.STATUT_SCELLE
    ).select_related('dossier__defendant').order_by('-date_scellement')


@role_required(Personnel.ROLE_MAGISTRAT_SIEGE)
def juge_role_audience(request):
    """📅 Rôles d'Audience — ordre du jour des affaires fixées, avec leurs
    alertes de procédure éventuelles."""
    personnel = request.user.personnel
    annote = _juge_role_audience(personnel)
    return render(request, 'sigaj/magistrat/role_audience_juge.html', {'role_audience': annote})


@role_required(Personnel.ROLE_MAGISTRAT_SIEGE)
def juge_cabinet_deliberer(request):
    """📖 Cabinet de Délibéré — point d'entrée vers l'examen approfondi des
    dossiers dont la minute est rédigée : chaque entrée renvoie vers la vue
    360° du dossier (pièces, mandats, chronologie, alertes) où s'effectue
    réellement la relecture avant scellement."""
    personnel = request.user.personnel
    deliberes = _juge_deliberes(personnel)
    return render(request, 'sigaj/magistrat/cabinet_deliberer.html', {'deliberes': deliberes})


@role_required(Personnel.ROLE_MAGISTRAT_SIEGE)
def juge_chambre_signature(request):
    """✍️ Chambre de Signature — file d'attente triée par urgence (détention
    préventive proche du seuil critique en tête, cf. sigaj/nullites.py),
    avec aperçu détaillé de l'acte sélectionné (qualification, dispositif,
    peine en gros caractères, état des deux signatures) avant le renvoi
    vers l'écran de scellement dédié (jugement_seal) — focus mode, sans
    distraction, conformément au Code du numérique."""
    personnel = request.user.personnel
    deliberes = list(_juge_deliberes(personnel))

    file_attente = []
    for jugement in deliberes:
        alertes = nullites.detecter_alertes(jugement.dossier)
        urgent = any(alerte['gravite'] == nullites.GRAVITE_BLOQUANTE for alerte in alertes)
        file_attente.append({'jugement': jugement, 'alertes': alertes, 'urgent': urgent})
    file_attente.sort(key=lambda entry: (not entry['urgent'], entry['jugement'].date_creation))

    case_uuid_selectionne = request.GET.get('dossier')
    selection = None
    if case_uuid_selectionne:
        selection = next(
            (e for e in file_attente if str(e['jugement'].dossier.case_uuid) == case_uuid_selectionne), None
        )
    if selection is None and file_attente:
        selection = file_attente[0]

    context = {
        'file_attente': file_attente,
        'selection': selection,
        'jugements_scelles': _juge_jugements_scelles(personnel)[:20],
    }
    return render(request, 'sigaj/magistrat/chambre_signature.html', context)


@role_required(Personnel.ROLE_MAGISTRAT_SIEGE)
def juge_passerelles(request):
    """🔄 Suivi Interconnexion — tour de contrôle de l'interopérabilité pour
    les jugements scellés par ce juge. Seul le volet SIGE est réel (cf.
    sige.Detenu, lié 1-1 au Jugement, créé par l'agent pénitentiaire à la
    réception du condamné dans la même base — pas de webhook réseau, pas de
    jeton d'intégrité chiffré : le « Zéro Silo » tient ici au principe de
    saisie unique, pas à une interconnexion distante). Casier Judiciaire et
    DGRK/FinTech restent des stubs honnêtes : aucun système externe
    n'existe à connecter dans ce prototype mono-serveur (cf. README)."""
    personnel = request.user.personnel
    q = request.GET.get('q') or None
    statut_filtre = request.GET.get('statut') if request.GET.get('statut') in ('recu', 'attente') else None

    jugements = _juge_jugements_scelles(personnel)
    if q:
        jugements = jugements.filter(
            models.Q(dossier__numero_rmp__icontains=q)
            | models.Q(dossier__defendant__nom__icontains=q)
            | models.Q(dossier__defendant__post_nom__icontains=q)
        )

    lignes = []
    for jugement in jugements:
        ecrou = getattr(jugement, 'ecrou', None)
        # Une décision d'acquittement ne donne jamais lieu à un écrou — la
        # ligne n'attend rien du SIGE, elle ne doit donc jamais apparaître
        # comme « en attente ».
        attend_sige = jugement.qualification_code != 'acquittement'
        lignes.append({'jugement': jugement, 'ecrou': ecrou, 'attend_sige': attend_sige})

    if statut_filtre == 'recu':
        lignes = [l for l in lignes if l['ecrou']]
    elif statut_filtre == 'attente':
        lignes = [l for l in lignes if l['attend_sige'] and not l['ecrou']]

    aujourdhui = timezone.now().date()
    context = {
        'lignes': lignes,
        'q': q or '',
        'statut_filtre': statut_filtre or '',
        'nb_scelles_aujourdhui': _juge_jugements_scelles(personnel).filter(date_scellement__date=aujourdhui).count(),
        'nb_ecrous_recus': sum(1 for l in lignes if l['ecrou']),
        'nb_en_attente': sum(1 for l in lignes if l['attend_sige'] and not l['ecrou']),
    }
    return render(request, 'sigaj/magistrat/passerelles_juge.html', context)


@role_required(Personnel.ROLE_MAGISTRAT_SIEGE)
def juge_mon_registre(request):
    """👁️‍🗨️ Mon Registre — journal d'audit personnel intégral (Append-Only)
    du juge, preuve de bonne foi face à l'Inspection."""
    personnel = request.user.personnel
    entrees = JournalAudit.objects.filter(personnel=personnel).order_by('-horodatage')[:200]
    return render(request, 'sigaj/magistrat/mon_registre_juge.html', {'entrees': entrees})


def _greffier_brouillons(personnel):
    return Jugement.objects.filter(
        enregistre_par=personnel, statut=Jugement.STATUT_BROUILLON
    ).select_related('dossier__defendant')


def _greffier_dossiers_a_documenter(personnel):
    return _dossiers_visibles(personnel).filter(statut=Dossier.STATUT_EN_INSTRUCTION, jugement__isnull=True)


@role_required(Personnel.ROLE_GREFFIER)
def greffier_dashboard(request):
    """🏠 Tableau de Bord — vue d'ensemble orientée action : la charge de
    travail du greffier doit être compréhensible en 3 secondes, avec un accès
    direct aux files d'attente plutôt qu'un simple mur de statistiques."""
    personnel = request.user.personnel

    context = {
        'nb_a_documenter': _greffier_dossiers_a_documenter(personnel).count(),
        'nb_en_attente_scellement': _greffier_brouillons(personnel).count(),
        'nb_actes_scelles': Jugement.objects.filter(enregistre_par=personnel, statut=Jugement.STATUT_SCELLE).count(),
        'dernieres_actions': JournalAudit.objects.filter(personnel=personnel).order_by('-horodatage')[:5],
    }
    return render(request, 'sigaj/greffier/dashboard.html', context)


@role_required(Personnel.ROLE_GREFFIER)
def greffier_role_audience(request):
    """📅 Rôle d'Audience — ordre du jour des affaires fixées : à défaut d'un
    calendrier d'audience (non modélisé dans ce prototype), liste
    chronologique des dossiers en instruction prêts à être appelés à la barre."""
    personnel = request.user.personnel
    dossiers = _dossiers_visibles(personnel).filter(statut=Dossier.STATUT_EN_INSTRUCTION).select_related('defendant')
    return render(request, 'sigaj/greffier/role_audience.html', {'dossiers': dossiers})


@role_required(Personnel.ROLE_GREFFIER)
def greffier_salle_audition(request):
    """✍️ Salle d'Audition — dossiers en instruction sans minute rédigée :
    point d'entrée vers la saisie du dispositif de la sentence (draftJudgmentMin)."""
    personnel = request.user.personnel
    dossiers = _greffier_dossiers_a_documenter(personnel).select_related('defendant')
    return render(request, 'sigaj/greffier/salle_audition.html', {'dossiers': dossiers})


@role_required(Personnel.ROLE_GREFFIER)
def greffier_coffre_signatures(request):
    """🔐 Coffre-fort des Signatures — file d'attente de scellement biométrique
    (minutes rédigées par ce greffier, en attente de co-signature du magistrat)
    et historique des actes déjà scellés avec leur Signature_Hash."""
    personnel = request.user.personnel
    context = {
        'brouillons_en_attente': _greffier_brouillons(personnel),
        'actes_scelles': Jugement.objects.filter(
            enregistre_par=personnel, statut=Jugement.STATUT_SCELLE
        ).select_related('dossier__defendant').order_by('-date_scellement')[:20],
    }
    return render(request, 'sigaj/greffier/coffre_signatures.html', context)


@role_required(Personnel.ROLE_GREFFIER)
def greffier_caisse_numerique(request):
    """💰 Caisse Numérique — non implémenté dans ce prototype : aucune
    passerelle de paiement (Mobile Money/FinTech) n'existe encore dans le
    SUJC. Page d'attente honnête plutôt qu'une fausse simulation de données."""
    return render(request, 'sigaj/greffier/caisse_numerique.html')


@role_required(Personnel.ROLE_GREFFIER)
def greffier_passerelles(request):
    """🔄 Passerelles de Transmission — aucune interconnexion réelle avec le
    Casier Judiciaire ou le SIGE n'existe dans ce prototype mono-serveur.
    Affiche ce qui *devrait* se propager (jugements scellés) sans simuler un
    envoi réellement effectué."""
    personnel = request.user.personnel
    actes_a_propager = Jugement.objects.filter(
        enregistre_par=personnel, statut=Jugement.STATUT_SCELLE
    ).select_related('dossier__defendant').order_by('-date_scellement')[:20]
    return render(request, 'sigaj/greffier/passerelles.html', {'actes_a_propager': actes_a_propager})


@role_required(Personnel.ROLE_GREFFIER)
def greffier_moniteur_synchro(request):
    """📡 Moniteur de Synchro — non implémenté : ce prototype tourne en mode
    mono-serveur (cf. README), sans micro-serveur local ni synchroniseur
    asynchrone. Page d'état honnête sur l'architecture actuelle."""
    return render(request, 'sigaj/greffier/moniteur_synchro.html')


@role_required(Personnel.ROLE_GREFFIER)
def greffier_mon_registre(request):
    """👁️‍🗨️ Mon Registre — journal d'audit personnel intégral (Append-Only),
    preuve de bonne foi de l'agent face à l'Inspection."""
    personnel = request.user.personnel
    entrees = JournalAudit.objects.filter(personnel=personnel).order_by('-horodatage')[:200]
    return render(request, 'sigaj/greffier/mon_registre.html', {'entrees': entrees})


@role_required(
    Personnel.ROLE_OPJ,
    Personnel.ROLE_MAGISTRAT_PARQUET,
    Personnel.ROLE_MAGISTRAT_SIEGE,
    Personnel.ROLE_GREFFIER,
)
def fiche_individu_list(request):
    q = request.GET.get('q') or None

    fiches = FicheIndividu.objects.all()
    if q:
        # Index de secours : tant que le NIN (ONIP) n'est pas universellement
        # déployé, la recherche doit retomber sur le numéro CENI sans jamais
        # bloquer le travail d'instruction (recommandation « COALESCE »).
        fiches = fiches.filter(
            models.Q(nin__icontains=q) |
            models.Q(ceni_id__icontains=q) |
            models.Q(nom__icontains=q) |
            models.Q(post_nom__icontains=q)
        )

    return render(request, 'sigaj/fiche_individu_list.html', {'fiches': fiches, 'q': q})


@role_required(Personnel.ROLE_OPJ, Personnel.ROLE_AGENT_TERRAIN)
def recherche_individus(request):
    """Recherche d'un individu par identité (nom, post-nom, prénom — ou à
    défaut NIN/CENI), pensée pour le terrain : résultats sous forme de
    cartes minimalistes (photo + nom complet uniquement, jamais l'adresse
    ni la filiation — cf. permission.pdf). Le clic renvoie vers la fiche
    complète pour l'OPJ (gating par `opj_voit_infos_personnelles`, qui ne
    révèle les informations personnelles que si l'OPJ a déjà constitué un
    PV sur cette personne), ou vers la vérification de mandat pour l'agent
    de terrain, qui ne voit jamais ces informations."""
    q = request.GET.get('q') or None
    fiches = FicheIndividu.objects.none()

    if q:
        filtre_nom = models.Q()
        for terme in q.split():
            filtre_nom &= (
                models.Q(nom__icontains=terme) |
                models.Q(post_nom__icontains=terme) |
                models.Q(prenom__icontains=terme)
            )
        fiches = FicheIndividu.objects.filter(
            filtre_nom | models.Q(nin__icontains=q) | models.Q(ceni_id__icontains=q)
        ).distinct()[:50]

    return render(request, 'sigaj/recherche_individus.html', {'fiches': fiches, 'q': q or ''})


@role_required(Personnel.ROLE_OPJ, Personnel.ROLE_GREFFIER)
def fiche_individu_create(request):
    if request.method == 'POST':
        form = FicheIndividuForm(request.POST)
        if form.is_valid():
            fiche = form.save(commit=False)
            fiche.cree_par = request.user.personnel
            fiche.save()
            _log_audit(request, JournalAudit.ACTION_CREATION, fiche)
            messages.success(request, "La fiche individuelle a été créée avec succès.")
            return redirect('sigaj:fiche_individu_detail', pk=fiche.pk)
    else:
        form = FicheIndividuForm()

    return render(request, 'sigaj/fiche_individu_form.html', {'form': form})


@role_required(
    Personnel.ROLE_OPJ,
    Personnel.ROLE_MAGISTRAT_PARQUET,
    Personnel.ROLE_MAGISTRAT_SIEGE,
    Personnel.ROLE_GREFFIER,
)
def fiche_individu_detail(request, pk):
    personnel = request.user.personnel
    fiche = get_object_or_404(FicheIndividu, pk=pk)
    _log_audit(request, JournalAudit.ACTION_CONSULTATION, fiche)
    dossiers = fiche.dossiers.select_related('jurisdiction').all()
    context = {
        'fiche': fiche,
        'dossiers': dossiers,
        'voit_infos_personnelles': (
            request.user.is_superuser
            or permissions.opj_voit_infos_personnelles(personnel, fiche)
        ),
    }
    return render(request, 'sigaj/fiche_individu_detail.html', context)


@login_required
def home(request):
    """Point d'entrée post-connexion : redirige chaque rôle vers son écran utile."""
    personnel = getattr(request.user, 'personnel', None)
    if personnel and not request.user.is_superuser:
        if personnel.role == Personnel.ROLE_AGENT_TERRAIN:
            return redirect('sigaj:verification_mandat')
        if personnel.role == Personnel.ROLE_MAGISTRAT_PARQUET:
            return redirect('sigaj:magistrat_dashboard')
        if personnel.role == Personnel.ROLE_MAGISTRAT_SIEGE:
            return redirect('sigaj:juge_dashboard')
        if personnel.role == Personnel.ROLE_GREFFIER:
            return redirect('sigaj:greffier_dashboard')
    return redirect('sigaj:dossier_list')


@role_required(
    Personnel.ROLE_AGENT_TERRAIN,
    Personnel.ROLE_OPJ,
    Personnel.ROLE_MAGISTRAT_PARQUET,
    Personnel.ROLE_MAGISTRAT_SIEGE,
    Personnel.ROLE_GREFFIER,
)
def verification_mandat(request):
    """Vérification rapide de terrain : statut de mandat d'une personne par
    son NIN, sans exposer ses informations personnelles (filiation, adresse…)."""
    nin = request.GET.get('nin') or None
    fiche = None
    mandats_actifs = []
    recherche_effectuee = bool(nin)

    if nin:
        # Index de secours CENI : un OPJ/agent de terrain face à une simple
        # carte d'électeur ne doit jamais voir son contrôle bloqué faute de NIN.
        fiche = FicheIndividu.objects.filter(models.Q(nin=nin) | models.Q(ceni_id=nin)).first()
        if fiche:
            mandats_actifs = list(
                Mandat.objects.filter(dossier__defendant=fiche, actif=True)
                .select_related('dossier__jurisdiction')
            )
            if mandats_actifs:
                # Interception d'un individu recherché : événement sensible,
                # toujours consigné (qui a intercepté, quand, depuis où).
                security.write_audit_log(
                    request, JournalAudit.ACTION_CONSULTATION, obj=fiche,
                    motif=f"Interception : {len(mandats_actifs)} mandat(s) actif(s) détecté(s)",
                )

    context = {
        'nin': nin or '',
        'fiche': fiche,
        'mandats_actifs': mandats_actifs,
        'recherche_effectuee': recherche_effectuee,
    }
    return render(request, 'sigaj/verification_mandat.html', context)


def personnel_register(request):
    """Inscription du personnel judiciaire au SIGAJ."""
    if request.user.is_authenticated:
        return redirect('sigaj:home')

    form = PersonnelRegistrationForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            form.save()
        messages.success(
            request,
            'Votre compte personnel a été créé. Vous pouvez vous connecter au SIGAJ.',
        )
        return redirect('sigaj:login')

    return render(request, 'sigaj/register.html', {'form': form})
