"""Détecteur d'alertes de procédure (« nullités » potentielles), affiché de
manière transversale sur le Dossier et le tableau de bord du juge.

Ce module généralise l'ancienne logique ad hoc `_detention_alerte` en un
moteur à plusieurs règles. Comme le reste du prototype (cf. README, section
« Écart entre la vision documentée et le code actuel »), il reste honnête sur
ses limites : il ne calcule QUE ce que les champs existants permettent
(dates de mandat, statuts) — il n'existe aucune table de délais légaux par
nature d'infraction, aucun champ « avocat présent » ni « date de garde à
vue » dans ce prototype. Chaque règle ci-dessous documente la donnée réelle
sur laquelle elle s'appuie ; le juge reste seul responsable de vérifier la
légalité exacte du maintien en détention ou de la procédure.
"""

from django.utils import timezone

from .models import Dossier, Jugement, Mandat

GRAVITE_BLOQUANTE = 'bloquante'
GRAVITE_MAJEURE = 'majeure'
GRAVITE_INFO = 'info'

_ORDRE_GRAVITE = {GRAVITE_BLOQUANTE: 0, GRAVITE_MAJEURE: 1, GRAVITE_INFO: 2}


def _alerte(code, gravite, titre, message, jours=None):
    return {'code': code, 'gravite': gravite, 'titre': titre, 'message': message, 'jours': jours}


def _alerte_detention_preventive(dossier, aujourd_hui):
    """Mandat d'arrêt provisoire actif : ancienneté en jours depuis son
    émission. Ce prototype ne connaît pas la durée légale de renouvellement
    propre à chaque infraction (Art. 27-30 CPP) — les seuils ci-dessous sont
    indicatifs, repris de l'affichage existant du tableau de bord du juge."""
    mandat = (
        dossier.mandats.filter(type_mandat=Mandat.TYPE_ARRET_PROVISOIRE, actif=True)
        .order_by('-date_emission')
        .first()
    )
    if not mandat:
        return None
    jours = (aujourd_hui - mandat.date_emission).days
    if jours >= 60:
        gravite = GRAVITE_BLOQUANTE
    elif jours >= 30:
        gravite = GRAVITE_MAJEURE
    else:
        gravite = GRAVITE_INFO
    return _alerte(
        'detention_preventive',
        gravite,
        "Détention préventive prolongée",
        f"Mandat d'arrêt provisoire émis le {mandat.date_emission} par "
        f"{mandat.autorite_emettrice}, actif depuis {jours} jour(s) sans renouvellement "
        "constaté dans le dossier. Vérifiez la légalité du maintien en détention "
        "(Art. 27-30 CPP) — ce prototype ne calcule aucun délai légal par infraction.",
        jours=jours,
    )


def _alerte_delibere_en_attente(dossier, aujourd_hui):
    """Minute rédigée par le greffier (statut brouillon) en attente de
    scellement par le magistrat du siège — ancienneté depuis sa rédaction."""
    jugement = getattr(dossier, 'jugement', None)
    if jugement is None or jugement.statut != Jugement.STATUT_BROUILLON:
        return None
    jours = (aujourd_hui - jugement.date_creation.date()).days
    if jours >= 30:
        gravite = GRAVITE_MAJEURE
    elif jours >= 15:
        gravite = GRAVITE_INFO
    else:
        return None
    return _alerte(
        'delibere_en_attente',
        gravite,
        "Délibéré en attente de scellement",
        f"Minute rédigée par {jugement.enregistre_par} le {jugement.date_creation:%d/%m/%Y}, "
        f"toujours non scellée {jours} jour(s) plus tard.",
        jours=jours,
    )


def _alerte_instruction_prolongee(dossier, aujourd_hui):
    """Dossier en instruction depuis longtemps sans minute rédigée — signal
    de lenteur de procédure, pas une nullité au sens strict."""
    if dossier.statut != Dossier.STATUT_EN_INSTRUCTION or hasattr(dossier, 'jugement'):
        return None
    jours = (aujourd_hui - dossier.date_ouverture).days
    if jours >= 180:
        gravite = GRAVITE_MAJEURE
    elif jours >= 90:
        gravite = GRAVITE_INFO
    else:
        return None
    return _alerte(
        'instruction_prolongee',
        gravite,
        "Instruction prolongée",
        f"Dossier ouvert le {dossier.date_ouverture}, en instruction depuis {jours} jour(s) "
        "sans minute d'audience rédigée.",
        jours=jours,
    )


_REGLES = [_alerte_detention_preventive, _alerte_delibere_en_attente, _alerte_instruction_prolongee]


def detecter_alertes(dossier):
    """Retourne la liste des alertes de procédure pour ce dossier, triées de
    la plus grave à la moins grave. Recalculée à la volée à chaque appel —
    jamais stockée, pour rester toujours à jour (même principe que les
    statistiques du tableau de bord du magistrat du parquet)."""
    aujourd_hui = timezone.now().date()
    alertes = [regle(dossier, aujourd_hui) for regle in _REGLES]
    alertes = [alerte for alerte in alertes if alerte is not None]
    return sorted(alertes, key=lambda alerte: _ORDRE_GRAVITE[alerte['gravite']])


def gravite_maximale(alertes):
    """Plus haute sévérité parmi une liste d'alertes, ou None si vide —
    utilisé pour la couleur du badge de synthèse."""
    if not alertes:
        return None
    return min(alertes, key=lambda alerte: _ORDRE_GRAVITE[alerte['gravite']])['gravite']
