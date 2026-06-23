"""Calculs partagés entre la vue « Mes interventions » et le context
processor qui alimente les compteurs de la sidebar (cf.
sigaj/context_processors.py) — reconstitués à partir du JournalAudit, seule
source de vérité transversale du SIGAJ, déjà alimentée à chaque action
sensible (création, modification, consultation, signature)."""

from django.contrib.contenttypes.models import ContentType
from django.db import models

from personnes.models import FicheIndividu

from .models import Dossier, JournalAudit, Jugement, Mandat


def dossiers_et_fiches_intervenus(personnel):
    """Tous les dossiers et fiches individuelles où ce personnel est
    intervenu de quelque manière que ce soit — directement, ou
    indirectement via un mandat ou un jugement qui s'y rattache."""
    entrees = JournalAudit.objects.filter(personnel=personnel)
    dossier_ct = ContentType.objects.get_for_model(Dossier)
    mandat_ct = ContentType.objects.get_for_model(Mandat)
    jugement_ct = ContentType.objects.get_for_model(Jugement)
    fiche_ct = ContentType.objects.get_for_model(FicheIndividu)

    dossier_ids = set(entrees.filter(content_type=dossier_ct).values_list('object_id', flat=True))
    mandat_ids = list(entrees.filter(content_type=mandat_ct).values_list('object_id', flat=True))
    jugement_ids = list(entrees.filter(content_type=jugement_ct).values_list('object_id', flat=True))
    fiche_ids = set(entrees.filter(content_type=fiche_ct).values_list('object_id', flat=True))

    dossier_ids |= set(Mandat.objects.filter(pk__in=mandat_ids).values_list('dossier_id', flat=True))
    dossier_ids |= set(Jugement.objects.filter(pk__in=jugement_ids).values_list('dossier_id', flat=True))

    dossiers = Dossier.objects.filter(pk__in=dossier_ids).select_related('defendant', 'jurisdiction')
    fiches = FicheIndividu.objects.filter(pk__in=fiche_ids)

    dossiers_annotes = []
    for dossier in dossiers:
        mandat_ids_du_dossier = list(dossier.mandats.values_list('pk', flat=True))
        filtre = models.Q(content_type=dossier_ct, object_id=dossier.pk) | models.Q(
            content_type=mandat_ct, object_id__in=mandat_ids_du_dossier
        )
        if hasattr(dossier, 'jugement'):
            filtre |= models.Q(content_type=jugement_ct, object_id=dossier.jugement.pk)
        mes_entrees = entrees.filter(filtre).order_by('-horodatage')
        dossiers_annotes.append({
            'dossier': dossier,
            'actions': sorted({entree.get_action_display() for entree in mes_entrees}),
            'derniere_intervention': mes_entrees.first(),
        })
    dossiers_annotes.sort(key=lambda entry: entry['derniere_intervention'].horodatage, reverse=True)

    fiches_annotees = []
    for fiche in fiches:
        mes_entrees = entrees.filter(content_type=fiche_ct, object_id=fiche.pk).order_by('-horodatage')
        fiches_annotees.append({
            'fiche': fiche,
            'actions': sorted({entree.get_action_display() for entree in mes_entrees}),
            'derniere_intervention': mes_entrees.first(),
        })
    fiches_annotees.sort(key=lambda entry: entry['derniere_intervention'].horodatage, reverse=True)

    return dossiers_annotes, fiches_annotees


def mes_dossiers(personnel):
    """Dossiers dont ce personnel est le responsable direct : créateur,
    magistrat instructeur saisi, ou juge/greffier ayant traité le jugement.
    Plus étroit que `dossiers_et_fiches_intervenus` : un témoin, un OPJ
    simplement autorisé à consulter, ou un magistrat ayant reçu le dossier
    par transfert récent n'apparaissent ici que s'ils en sont redevenus
    responsables — sinon ils relèvent seulement de « Mes interventions »."""
    return Dossier.objects.filter(
        models.Q(cree_par=personnel)
        | models.Q(prosecutor=personnel)
        | models.Q(jugement__juge=personnel)
        | models.Q(jugement__enregistre_par=personnel)
    ).distinct().select_related('defendant', 'jurisdiction')


def actes_scelles_signes_par(personnel):
    """Mandats et jugements que ce personnel a personnellement scellés de sa
    propre signature électronique — distinct des dossiers où il est
    seulement intervenu sans avoir signé d'acte."""
    return {
        'mandats': (
            Mandat.objects.filter(autorite_emettrice=personnel)
            .exclude(signature_hash='')
            .select_related('dossier__defendant')
            .order_by('-date_emission')
        ),
        'jugements': (
            Jugement.objects.filter(
                models.Q(juge=personnel) | models.Q(enregistre_par=personnel),
                statut=Jugement.STATUT_SCELLE,
            )
            .exclude(signature_hash='')
            .distinct()
            .select_related('dossier__defendant')
            .order_by('-date_scellement')
        ),
    }


def compteurs(personnel):
    """Compteurs légers affichés dans la sidebar — recalculés à chaque
    requête, jamais mis en cache, pour rester exacts juste après une action."""
    dossiers_en_cours = mes_dossiers(personnel).filter(
        statut__in=(Dossier.STATUT_OUVERT, Dossier.STATUT_EN_INSTRUCTION)
    ).count()
    actes = actes_scelles_signes_par(personnel)
    return {
        'dossiers_en_cours': dossiers_en_cours,
        'actes_scelles': actes['mandats'].count() + actes['jugements'].count(),
    }
