import uuid

from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db import models

from . import code_penal
from dashboard.models import AbstractSystem, AbstractSystemAnalysis, AbstractWeakness
from personnes.models import FicheIndividu, Institution, Personnel


class System(AbstractSystem):
    class Meta:
        verbose_name = "Système SIGAJ"
        verbose_name_plural = "Système SIGAJ"


class Weakness(AbstractWeakness):
    system = models.ForeignKey(System, on_delete=models.CASCADE, related_name='weaknesses')

    class Meta(AbstractWeakness.Meta):
        verbose_name = "Faiblesse SIGAJ"
        verbose_name_plural = "Faiblesses SIGAJ"


class SystemAnalysis(AbstractSystemAnalysis):
    system = models.ForeignKey(System, on_delete=models.CASCADE, related_name='analyses')

    class Meta(AbstractSystemAnalysis.Meta):
        verbose_name = "Analyse SIGAJ"
        verbose_name_plural = "Analyses SIGAJ"


class Dossier(models.Model):
    STATUT_OUVERT = 'ouvert'
    STATUT_EN_INSTRUCTION = 'instruction'
    STATUT_JUGE = 'juge'
    STATUT_CLASSE = 'classe'
    STATUT_CHOICES = [
        (STATUT_OUVERT, 'Ouvert'),
        (STATUT_EN_INSTRUCTION, "En instruction"),
        (STATUT_JUGE, 'Jugé'),
        (STATUT_CLASSE, 'Classé sans suite'),
    ]

    case_uuid = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    numero_rmp = models.CharField('Référence RMP', max_length=50, blank=True)
    jurisdiction = models.ForeignKey(Institution, on_delete=models.PROTECT, related_name='dossiers')
    prosecutor = models.ForeignKey(Personnel, on_delete=models.PROTECT, related_name='dossiers_instruits')
    defendant = models.ForeignKey(FicheIndividu, on_delete=models.PROTECT, related_name='dossiers')
    nature_infraction = models.TextField()
    statut = models.CharField(max_length=20, choices=STATUT_CHOICES, default=STATUT_OUVERT)
    date_ouverture = models.DateField(auto_now_add=True)
    date_creation = models.DateTimeField(auto_now_add=True)
    date_modification = models.DateTimeField(auto_now=True)
    cree_par = models.ForeignKey(Personnel, on_delete=models.SET_NULL, null=True, related_name='dossiers_crees')
    autorisations_consultation = models.ManyToManyField(
        Personnel,
        blank=True,
        related_name='dossiers_autorises',
        verbose_name="OPJ autorisés à consulter les informations personnelles",
    )

    class Meta:
        verbose_name = "Dossier"
        ordering = ['-date_ouverture']

    def __str__(self):
        return f"Dossier {self.case_uuid} — {self.defendant}"


class Mandat(models.Model):
    TYPE_AMENER = 'amener'
    TYPE_ARRET_PROVISOIRE = 'arret_provisoire'
    TYPE_AVIS_RECHERCHE = 'avis_recherche'
    TYPE_CHOICES = [
        (TYPE_AMENER, "Mandat d'Amener"),
        (TYPE_ARRET_PROVISOIRE, "Mandat d'Arrêt Provisoire"),
        (TYPE_AVIS_RECHERCHE, "Avis de recherche"),
    ]
    dossier = models.ForeignKey(Dossier, on_delete=models.CASCADE, related_name='mandats')
    type_mandat = models.CharField(max_length=20, choices=TYPE_CHOICES)
    autorite_emettrice = models.ForeignKey(Personnel, on_delete=models.PROTECT, related_name='mandats_emis')
    date_emission = models.DateField()
    actif = models.BooleanField(default=True)
    motif = models.TextField(blank=True)
    # Empreinte cryptographique de la signature électronique (case_uuid +
    # magistrate_uuid + biometric_hash + horodatage), générée à l'émission.
    signature_hash = models.CharField(max_length=255, blank=True)
    date_creation = models.DateTimeField(auto_now_add=True)
    date_revocation = models.DateTimeField(null=True, blank=True)
    motif_revocation = models.TextField(blank=True)
    revoque_par = models.ForeignKey(
        Personnel, on_delete=models.SET_NULL, null=True, blank=True, related_name='mandats_revoques'
    )

    class Meta:
        verbose_name = "Mandat"
        ordering = ['-date_emission']

    def __str__(self):
        return f"{self.get_type_mandat_display()} — {self.dossier}"


class Jugement(models.Model):
    """Minute d'audience rédigée par le greffier (brouillon), puis scellée par
    co-signature biométrique du greffier et du magistrat du siège. Le dossier
    ne passe au statut "Jugé" qu'au scellement — tant que le jugement est en
    brouillon, il n'engage juridiquement personne et reste modifiable."""

    STATUT_BROUILLON = 'brouillon'
    STATUT_SCELLE = 'scelle'
    STATUT_CHOICES = [
        (STATUT_BROUILLON, 'Brouillon (minute non scellée)'),
        (STATUT_SCELLE, 'Scellé'),
    ]

    dossier = models.OneToOneField(Dossier, on_delete=models.CASCADE, related_name='jugement')
    statut = models.CharField(max_length=20, choices=STATUT_CHOICES, default=STATUT_BROUILLON)
    # Aide à la rédaction (cf. sigaj/code_penal.py) : référentiel indicatif et
    # non exhaustif, qui n'impose ni ne valide la durée saisie dans
    # `peine_prononcee` (ce dernier reste un TextField libre par conception).
    qualification_code = models.CharField(
        'Qualification pénale retenue', max_length=40, blank=True, choices=code_penal.choices(),
    )
    tribunal = models.ForeignKey(
        Institution, on_delete=models.PROTECT, related_name='jugements_rendus', null=True, blank=True
    )
    juge = models.ForeignKey(
        Personnel, on_delete=models.PROTECT, related_name='jugements_rendus', null=True, blank=True
    )
    date_jugement = models.DateField()
    # Canevas en 4 sections conforme à l'Art. 17 CPP (l'en-tête — République,
    # tribunal, composition — n'est pas stocké : il est recalculé à l'affichage
    # à partir de `tribunal`/`juge`/`enregistre_par`). `faits_procedure` est
    # pré-rempli automatiquement à l'ouverture du brouillon à partir des
    # données déjà connues du dossier (cf. views._generer_faits_procedure),
    # mais reste librement modifiable par le greffier avant scellement.
    faits_procedure = models.TextField('Faits et procédure', blank=True)
    motifs = models.TextField('Motifs de la décision', default='')
    dispositif = models.TextField()
    peine_prononcee = models.TextField(blank=True)
    statut_rehabilitation = models.BooleanField(default=False)
    # Empreinte combinant les deux signatures biométriques (greffier + juge),
    # générée uniquement au scellement.
    signature_hash = models.CharField(max_length=255, blank=True)
    # Greffier ayant rédigé la minute (Once-Only Principle : c'est lui qui
    # co-signe au scellement, pas un greffier quelconque).
    enregistre_par = models.ForeignKey(Personnel, on_delete=models.SET_NULL, null=True, related_name='jugements_enregistres')
    date_creation = models.DateTimeField(auto_now_add=True)
    date_scellement = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Jugement"

    def __str__(self):
        return f"Jugement — {self.dossier}"


class JournalAudit(models.Model):
    ACTION_CREATION = 'creation'
    ACTION_MODIFICATION = 'modification'
    ACTION_SUPPRESSION = 'suppression'
    ACTION_CONNEXION = 'connexion'
    ACTION_DECONNEXION = 'deconnexion'
    ACTION_ECHEC_CONNEXION = 'echec_connexion'
    ACTION_ACCES_REFUSE = 'acces_refuse'
    ACTION_CONSULTATION = 'consultation'
    ACTION_CHOICES = [
        (ACTION_CREATION, 'Création'),
        (ACTION_MODIFICATION, 'Modification'),
        (ACTION_SUPPRESSION, 'Suppression'),
        (ACTION_CONNEXION, 'Connexion'),
        (ACTION_DECONNEXION, 'Déconnexion'),
        (ACTION_ECHEC_CONNEXION, 'Échec de connexion'),
        (ACTION_ACCES_REFUSE, 'Accès refusé (verrou territorial/RBAC)'),
        (ACTION_CONSULTATION, 'Consultation'),
    ]
    personnel = models.ForeignKey(
        Personnel, on_delete=models.SET_NULL, null=True, blank=True, related_name='actions_audit'
    )
    action = models.CharField(max_length=20, choices=ACTION_CHOICES)
    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE, null=True, blank=True)
    object_id = models.PositiveIntegerField(null=True, blank=True)
    objet = GenericForeignKey('content_type', 'object_id')
    horodatage = models.DateTimeField(auto_now_add=True)
    motif = models.CharField(max_length=255, blank=True)
    adresse_ip = models.GenericIPAddressField(null=True, blank=True)
    # Position GPS optionnelle ("latitude,longitude"), transmise par le
    # terminal via géolocalisation navigateur — best-effort, jamais bloquant.
    localisation = models.CharField(max_length=64, blank=True)

    class Meta:
        verbose_name = "Entrée du journal d'audit"
        verbose_name_plural = "Entrées du journal d'audit"
        ordering = ['-horodatage']

    def __str__(self):
        return f"{self.get_action_display()} sur {self.objet} par {self.personnel}"
