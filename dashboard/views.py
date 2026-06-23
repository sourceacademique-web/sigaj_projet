from django.http import Http404
from django.shortcuts import get_object_or_404, render

from . import tools
from .models import GlobalSummary, WeaknessCategory


def home(request):
    stats = tools.get_global_stats()
    category_counts = tools.count_solutions_by_category()
    categories = WeaknessCategory.objects.all()
    summaries = GlobalSummary.objects.all()

    max_count = max(category_counts.values(), default=0)
    chart_data = [
        {
            'category': category,
            'count': category_counts.get(category.title, 0),
            'percent': (
                round((category_counts.get(category.title, 0) / max_count) * 100)
                if max_count
                else 0
            ),
        }
        for category in categories
    ]

    context = {
        'stats': stats,
        'summaries': summaries,
        'chart_data': chart_data,
    }
    return render(request, 'dashboard/home.html', context)


def system_list(request):
    systems = tools.all_systems()
    counts = tools.count_weaknesses_by_system()
    for system in systems:
        system.weakness_count = counts.get(system.name, 0)
    return render(request, 'dashboard/system_list.html', {'systems': systems})


def system_detail(request, app_label):
    if app_label not in tools.SYSTEM_APP_LABELS:
        raise Http404("Système introuvable.")

    system = tools.get_system_model(app_label).objects.first()
    if system is None:
        raise Http404("Système introuvable.")
    system.app_label = app_label

    weaknesses = (
        tools.get_weakness_model(app_label)
        .objects.select_related('category')
        .all()
    )
    categories = {}
    for weakness in weaknesses:
        weakness.app_label = app_label
        categories.setdefault(weakness.category, []).append(weakness)

    analyses = tools.get_analysis_model(app_label).objects.filter(system=system)

    context = {
        'system': system,
        'categories': categories,
        'analyses': analyses,
    }
    return render(request, 'dashboard/system_detail.html', context)


def weakness_list(request):
    category_slug = request.GET.get('categorie') or None
    severity = request.GET.get('severite') or None
    app_label = request.GET.get('systeme') or None
    if app_label not in tools.SYSTEM_APP_LABELS:
        app_label = None

    weaknesses = tools.all_weaknesses(
        category_slug=category_slug, severity=severity, app_label=app_label
    )

    context = {
        'weaknesses': weaknesses,
        'categories': WeaknessCategory.objects.all(),
        'systems': tools.all_systems(),
        'selected_category': category_slug,
        'selected_severity': severity,
        'selected_system': app_label,
        'severities': ['Critique', 'Majeur', 'Modéré'],
    }
    return render(request, 'dashboard/weakness_list.html', context)


def weakness_detail(request, app_label, pk):
    if app_label not in tools.SYSTEM_APP_LABELS:
        raise Http404("Faiblesse introuvable.")

    weakness = get_object_or_404(
        tools.get_weakness_model(app_label).objects.select_related('category', 'system'),
        pk=pk,
    )
    weakness.app_label = app_label
    return render(request, 'dashboard/weakness_detail.html', {'weakness': weakness})


def category_detail(request, slug):
    category = get_object_or_404(WeaknessCategory, slug=slug)
    weaknesses = tools.all_weaknesses(category_slug=slug)
    return render(
        request,
        'dashboard/category_detail.html',
        {'category': category, 'weaknesses': weaknesses},
    )


def solutions(request):
    grouped = []
    for category in WeaknessCategory.objects.all():
        weaknesses = [w for w in tools.all_weaknesses(category_slug=category.slug) if w.solution]
        if weaknesses:
            grouped.append({'category': category, 'weaknesses': weaknesses})
    return render(request, 'dashboard/solutions.html', {'grouped': grouped})
