from django.db import models

from dashboard.models import AbstractSystem, AbstractSystemAnalysis, AbstractWeakness


class System(AbstractSystem):
    class Meta:
        verbose_name = "Système Casier judiciaire"
        verbose_name_plural = "Système Casier judiciaire"


class Weakness(AbstractWeakness):
    system = models.ForeignKey(System, on_delete=models.CASCADE, related_name='weaknesses')

    class Meta(AbstractWeakness.Meta):
        verbose_name = "Faiblesse Casier judiciaire"
        verbose_name_plural = "Faiblesses Casier judiciaire"


class SystemAnalysis(AbstractSystemAnalysis):
    system = models.ForeignKey(System, on_delete=models.CASCADE, related_name='analyses')

    class Meta(AbstractSystemAnalysis.Meta):
        verbose_name = "Analyse Casier judiciaire"
        verbose_name_plural = "Analyses Casier judiciaire"
