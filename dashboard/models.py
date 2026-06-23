from django.db import models

SEVERITY_CRITIQUE = 'Critique'
SEVERITY_MAJEUR = 'Majeur'
SEVERITY_MODERE = 'Modéré'

SEVERITY_CHOICES = [
    (SEVERITY_CRITIQUE, 'Critique'),
    (SEVERITY_MAJEUR, 'Majeur'),
    (SEVERITY_MODERE, 'Modéré'),
]


class WeaknessCategory(models.Model):
    """Catégorie transversale de faiblesse, partagée par tous les systèmes."""

    title = models.CharField(max_length=150)
    slug = models.SlugField(max_length=160, unique=True)
    description = models.TextField(blank=True)
    order = models.IntegerField(default=0)

    class Meta:
        ordering = ['order', 'title']
        verbose_name = "Catégorie de faiblesse"
        verbose_name_plural = "Catégories de faiblesses"

    def __str__(self):
        return self.title


class GlobalSummary(models.Model):
    """Bloc de texte affiché sur la page d'accueil du tableau de bord."""

    title = models.CharField(max_length=200)
    content = models.TextField()
    order = models.IntegerField(default=0)

    class Meta:
        ordering = ['order']
        verbose_name = "Résumé global"
        verbose_name_plural = "Résumés globaux"

    def __str__(self):
        return self.title


class AbstractSystem(models.Model):
    """Base partagée par le modèle System de chaque application-organisation."""

    name = models.CharField(max_length=50, unique=True)
    full_name = models.CharField(max_length=255)
    description = models.TextField()
    deployment_info = models.TextField()
    weaknesses_summary = models.TextField()
    icon_class = models.CharField(max_length=100, blank=True, default='')

    class Meta:
        abstract = True

    def __str__(self):
        return self.name


class AbstractWeakness(models.Model):
    """Base partagée par le modèle Weakness de chaque application-organisation."""

    category = models.ForeignKey(
        WeaknessCategory,
        on_delete=models.CASCADE,
        related_name='%(app_label)s_weaknesses',
    )
    title = models.CharField(max_length=255)
    description = models.TextField()
    severity = models.CharField(max_length=20, choices=SEVERITY_CHOICES)
    solution = models.TextField()

    class Meta:
        abstract = True
        ordering = ['category__order', 'title']

    def __str__(self):
        return self.title


class AbstractSystemAnalysis(models.Model):
    """Base partagée par le modèle SystemAnalysis de chaque application-organisation."""

    detailed_analysis = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        abstract = True
        ordering = ['-created_at']
