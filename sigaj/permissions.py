"""Règles de visibilité fines pour le rôle OPJ.

Les autres rôles (greffier, magistrat, administrateur) gardent un accès
complet sur leur périmètre habituel — ces règles ne s'appliquent qu'à l'OPJ,
qui a un accès étendu aux faits d'un dossier mais pas aux informations
personnelles d'une fiche individuelle qu'il n'a pas lui-même constituée.
"""

from django.db.models import Q

from personnes.models import Personnel


def opj_voit_infos_personnelles(personnel, fiche):
    """Un OPJ ne voit les données personnelles d'une fiche que s'il l'a créée
    lui-même, ou qu'il a été explicitement autorisé sur un des dossiers liés.
    L'agent de terrain ne les voit jamais, quel que soit le contexte — son
    accès se limite au statut de mandat (cf. permission.pdf : « voit si une
    personne fait l'objet d'un mandat, ne voit pas les antécédents »)."""
    if personnel.role == Personnel.ROLE_AGENT_TERRAIN:
        return False
    if personnel.role != Personnel.ROLE_OPJ:
        return True
    if fiche.cree_par_id == personnel.id:
        return True
    return fiche.dossiers.filter(
        Q(cree_par=personnel) | Q(autorisations_consultation=personnel)
    ).exists()


def opj_peut_modifier_dossier(personnel, dossier):
    """Un OPJ ne peut compléter que les dossiers qu'il a ouverts, et seulement
    avant leur transmission effective (statut encore 'ouvert')."""
    return (
        personnel.role == Personnel.ROLE_OPJ
        and dossier.cree_par_id == personnel.id
        and dossier.statut == dossier.STATUT_OUVERT
    )


def peut_gerer_autorisations(personnel, dossier):
    """Le créateur du dossier, le magistrat instructeur ou un administrateur
    peuvent décider quels autres OPJ ont accès aux informations personnelles."""
    return (
        personnel.role == Personnel.ROLE_ADMIN
        or dossier.cree_par_id == personnel.id
        or dossier.prosecutor_id == personnel.id
    )
