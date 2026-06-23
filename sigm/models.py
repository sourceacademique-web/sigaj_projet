from django.db import models

from dashboard.models import AbstractSystem, AbstractSystemAnalysis, AbstractWeakness


class System(AbstractSystem):
    class Meta:
        verbose_name = "Système SIGM"
        verbose_name_plural = "Système SIGM"


class Weakness(AbstractWeakness):
    system = models.ForeignKey(System, on_delete=models.CASCADE, related_name='weaknesses')

    class Meta(AbstractWeakness.Meta):
        verbose_name = "Faiblesse SIGM"
        verbose_name_plural = "Faiblesses SIGM"


class SystemAnalysis(AbstractSystemAnalysis):
    system = models.ForeignKey(System, on_delete=models.CASCADE, related_name='analyses')

    class Meta(AbstractSystemAnalysis.Meta):
        verbose_name = "Analyse SIGM"
        verbose_name_plural = "Analyses SIGM"
