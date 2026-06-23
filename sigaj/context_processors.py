"""Context processor injectant les compteurs de la sidebar « Mes
interventions » sur chaque page du SIGAJ — sans cela, la sidebar (rendue
dans base_sigaj.html, incluse par toutes les vues) n'aurait aucun moyen
d'afficher des compteurs à jour sans que chaque vue les calcule elle-même."""

from . import interventions


def interventions_compteurs(request):
    personnel = getattr(getattr(request, 'user', None), 'personnel', None)
    if personnel is None:
        return {}
    return {'mes_interventions': interventions.compteurs(personnel)}
