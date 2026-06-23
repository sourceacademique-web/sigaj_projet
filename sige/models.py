import uuid
from datetime import timedelta

from django.db import models

from dashboard.models import AbstractSystem, AbstractSystemAnalysis, AbstractWeakness
from personnes.models import Institution, Personnel
from sigaj.models import Jugement


class System(AbstractSystem):
    class Meta:
        verbose_name = "Système SIGE"
        verbose_name_plural = "Système SIGE"


class Weakness(AbstractWeakness):
    system = models.ForeignKey(System, on_delete=models.CASCADE, related_name='weaknesses')

    class Meta(AbstractWeakness.Meta):
        verbose_name = "Faiblesse SIGE"
        verbose_name_plural = "Faiblesses SIGE"


class SystemAnalysis(AbstractSystemAnalysis):
    system = models.ForeignKey(System, on_delete=models.CASCADE, related_name='analyses')

    class Meta(AbstractSystemAnalysis.Meta):
        verbose_name = "Analyse SIGE"
        verbose_name_plural = "Analyses SIGE"


class Detenu(models.Model):
    """Dossier carcéral (titre d'écrou) ouvert à réception d'un jugement
    scellé prononçant une peine privative de liberté — principe de saisie
    unique : ancré sur le `Jugement` déjà signé, jamais ressaisi depuis zéro.

    `Jugement.peine_prononcee` reste un texte libre par conception (langage
    judiciaire, cf. sigaj/code_penal.py et le test associé) : il n'est donc
    pas exploitable automatiquement pour calculer une date de libération.
    `duree_peine_jours` est la traduction structurée de cette peine, saisie
    manuellement par l'agent pénitentiaire à la lecture du dispositif au
    moment de la réception — c'est ICI, et seulement ici, que la peine
    devient une donnée calculable."""

    STATUT_INCARCERE = 'incarcere'
    STATUT_LIBERE = 'libere'
    STATUT_TRANSFERE = 'transfere'
    STATUT_EVADE = 'evade'
    STATUT_CHOICES = [
        (STATUT_INCARCERE, 'Incarcéré'),
        (STATUT_LIBERE, 'Libéré'),
        (STATUT_TRANSFERE, 'Transféré vers un autre établissement'),
        (STATUT_EVADE, 'Évadé'),
    ]

    inmate_uuid = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    jugement = models.OneToOneField(Jugement, on_delete=models.PROTECT, related_name='ecrou')
    etablissement = models.ForeignKey(
        Institution, on_delete=models.PROTECT, related_name='detenus',
        limit_choices_to={'type_institution': 'prison'},
    )
    statut = models.CharField(max_length=20, choices=STATUT_CHOICES, default=STATUT_INCARCERE)

    date_entree = models.DateField("Date d'écrou")
    perpetuite = models.BooleanField('Servitude pénale à perpétuité', default=False)
    duree_peine_jours = models.PositiveIntegerField(
        'Durée de la peine (jours)', null=True, blank=True,
        help_text="Traduction structurée du dispositif, saisie manuellement. Laisser vide si peine à perpétuité.",
    )
    # Recalculée à chaque sauvegarde à partir de date_entree + duree_peine_jours
    # — jamais saisie directement, pour éviter toute incohérence manuelle.
    date_liberation_calculee = models.DateField(null=True, blank=True, editable=False)
    date_liberation_effective = models.DateField(null=True, blank=True)

    # Empreinte du Commitment_Title reçu (simulé : aucun webhook réel
    # n'existe dans ce prototype mono-serveur, cf. README).
    commitment_title_hash = models.CharField(max_length=255, blank=True)
    receptionne_par = models.ForeignKey(
        Personnel, on_delete=models.SET_NULL, null=True, related_name='ecrous_receptionnes',
    )
    date_creation = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Détenu (titre d'écrou)"
        verbose_name_plural = "Détenus (titres d'écrou)"
        ordering = ['-date_entree']

    def save(self, *args, **kwargs):
        if self.perpetuite:
            self.date_liberation_calculee = None
        elif self.duree_peine_jours:
            self.date_liberation_calculee = self.date_entree + timedelta(days=self.duree_peine_jours)
        else:
            self.date_liberation_calculee = None
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Écrou {self.inmate_uuid} — {self.jugement.dossier.defendant}"
