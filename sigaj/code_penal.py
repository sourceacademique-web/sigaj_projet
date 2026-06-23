"""Référentiel minimal d'aide à la rédaction du dispositif (Bloc « Éditeur de
jugement structuré »).

Ce n'est PAS une codification complète du Code pénal congolais : seules
quelques qualifications fréquentes dans les dossiers SIGAJ sont couvertes,
avec une fourchette de peine purement indicative affichée dans le libellé du
choix. Conformément à un choix de schéma déjà établi dans ce prototype
(`Jugement.peine_prononcee` reste un `TextField` libre — cf. test
`test_38_duree_peine_texte_au_lieu_entier`), ce référentiel n'impose et ne
valide AUCUNE durée : il aide le juge à se situer, sans jamais se substituer
à sa propre vérification du texte légal en vigueur.
"""

QUALIFICATIONS = [
    {
        'code': 'art43_meurtre',
        'article': 'Art. 43 CP',
        'libelle': 'Meurtre',
        'peine_indicative': '5 à 20 ans de servitude pénale',
    },
    {
        'code': 'art44_assassinat',
        'article': 'Art. 44 CP',
        'libelle': 'Assassinat',
        'peine_indicative': '20 ans à perpétuité',
    },
    {
        'code': 'art81_vol_qualifie',
        'article': 'Art. 81 CP',
        'libelle': 'Vol qualifié (avec violence)',
        'peine_indicative': '5 à 15 ans de servitude pénale',
    },
    {
        'code': 'art95_escroquerie',
        'article': 'Art. 95 CP',
        'libelle': 'Escroquerie',
        'peine_indicative': 'jusqu’à 5 ans de servitude pénale',
    },
    {
        'code': 'art46_coups_blessures',
        'article': 'Art. 46 CP',
        'libelle': 'Coups et blessures volontaires',
        'peine_indicative': 'jusqu’à 2 ans de servitude pénale',
    },
    {
        'code': 'acquittement',
        'article': '—',
        'libelle': 'Acquittement / non-lieu',
        'peine_indicative': 'sans objet',
    },
    {
        'code': 'autre',
        'article': '—',
        'libelle': 'Autre qualification (à préciser dans le dispositif)',
        'peine_indicative': 'sans référentiel',
    },
]


def choices():
    """Choix Django (code, libellé incluant la fourchette indicative) — un
    seul endroit à maintenir si le référentiel évolue."""
    return [
        (q['code'], f"{q['article']} — {q['libelle']} (indicatif : {q['peine_indicative']})")
        for q in QUALIFICATIONS
    ]


def get(code):
    return next((q for q in QUALIFICATIONS if q['code'] == code), None)
