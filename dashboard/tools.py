"""Utilitaires de calcul, d'agrégation et de formatage pour le tableau de bord.

Chaque organisation (SIGAJ, SIGM, Casier judiciaire, SIGE) possède sa propre
application Django avec ses propres modèles System / Weakness / SystemAnalysis.
Les fonctions ci-dessous parcourent ces applications pour produire les
statistiques et listes consolidées affichées par le tableau de bord central.
"""

from django.apps import apps as django_apps

from .models import WeaknessCategory

SYSTEM_APP_LABELS = ['sigaj', 'sigm', 'casier', 'sige']

SEVERITY_CSS_CLASSES = {
    'Critique': 'bg-red-100 text-red-800 border border-red-300',
    'Majeur': 'bg-orange-100 text-orange-800 border border-orange-300',
    'Modéré': 'bg-yellow-100 text-yellow-800 border border-yellow-300',
}


def get_system_model(app_label):
    return django_apps.get_model(app_label, 'System')


def get_weakness_model(app_label):
    return django_apps.get_model(app_label, 'Weakness')


def get_analysis_model(app_label):
    return django_apps.get_model(app_label, 'SystemAnalysis')


def all_systems():
    """Renvoie tous les objets System (toutes applications), avec leur app_label attaché."""
    systems = []
    for label in SYSTEM_APP_LABELS:
        for system in get_system_model(label).objects.all():
            system.app_label = label
            systems.append(system)
    return systems


def all_weaknesses(category_slug=None, severity=None, app_label=None):
    """Combine les faiblesses de toutes les applications (ou d'une seule), avec filtres optionnels."""
    labels = [app_label] if app_label else SYSTEM_APP_LABELS
    results = []
    for label in labels:
        qs = get_weakness_model(label).objects.select_related('category', 'system')
        if category_slug:
            qs = qs.filter(category__slug=category_slug)
        if severity:
            qs = qs.filter(severity=severity)
        for weakness in qs:
            weakness.app_label = label
            results.append(weakness)
    return results


def count_weaknesses_by_system():
    """dict {system.name: nombre de faiblesses}."""
    counts = {}
    for label in SYSTEM_APP_LABELS:
        weakness_model = get_weakness_model(label)
        for system in get_system_model(label).objects.all():
            counts[system.name] = weakness_model.objects.filter(system=system).count()
    return counts


def count_solutions_by_category():
    """dict {category.title: nombre de faiblesses ayant une solution non vide}."""
    counts = {}
    for category in WeaknessCategory.objects.all():
        total = 0
        for label in SYSTEM_APP_LABELS:
            total += (
                get_weakness_model(label)
                .objects.filter(category=category)
                .exclude(solution='')
                .count()
            )
        counts[category.title] = total
    return counts


def get_global_stats():
    """dict avec les totaux globaux : systèmes, faiblesses, solutions."""
    nb_systems = sum(get_system_model(label).objects.count() for label in SYSTEM_APP_LABELS)
    nb_weaknesses = sum(get_weakness_model(label).objects.count() for label in SYSTEM_APP_LABELS)
    nb_solutions = sum(
        get_weakness_model(label).objects.exclude(solution='').count()
        for label in SYSTEM_APP_LABELS
    )
    return {
        'nb_systems': nb_systems,
        'nb_weaknesses': nb_weaknesses,
        'nb_solutions': nb_solutions,
    }


def format_severity(severity):
    """Renvoie les classes CSS Tailwind correspondant à la sévérité d'une faiblesse."""
    return SEVERITY_CSS_CLASSES.get(severity, 'bg-gray-100 text-gray-800 border border-gray-300')
