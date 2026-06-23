import uuid

from django.conf import settings
from django.db import models


class Institution(models.Model):
    nom = models.CharField(max_length=150)
    type_institution = models.CharField(max_length=30, choices=[
        ('parquet', 'Parquet'),
        ('tribunal', 'Tribunal'),
        ('commissariat', 'Commissariat / OPJ'),
        ('greffe', 'Greffe'),
        ('direction', 'Direction / Administration centrale'),
        ('prison', 'Établissement pénitentiaire (SIGE)'),
    ])
    ville = models.CharField(max_length=100, blank=True)

    class Meta:
        verbose_name = "Institution"
        ordering = ['nom']

    def __str__(self):
        return self.nom


class Personnel(models.Model):
    ROLE_AGENT_TERRAIN = 'agent_terrain'
    ROLE_OPJ = 'opj'
    ROLE_MAGISTRAT_PARQUET = 'magistrat_parquet'
    ROLE_MAGISTRAT_SIEGE = 'magistrat_siege'
    ROLE_GREFFIER = 'greffier'
    ROLE_AGENT_PENITENTIAIRE = 'agent_penitentiaire'
    ROLE_ADMIN = 'admin'
    ROLE_CHOICES = [
        (ROLE_AGENT_TERRAIN, 'Agent de terrain (Police/PSR)'),
        (ROLE_OPJ, 'Officier de police judiciaire (OPJ)'),
        (ROLE_MAGISTRAT_PARQUET, 'Magistrat du parquet'),
        (ROLE_MAGISTRAT_SIEGE, 'Magistrat du siège'),
        (ROLE_GREFFIER, 'Greffier'),
        (ROLE_AGENT_PENITENTIAIRE, 'Agent de l\'administration pénitentiaire (SIGE)'),
        (ROLE_ADMIN, 'Administrateur système'),
    ]
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='personnel')
    # Identifiant unique universel inter-applicatif (SIGAJ ↔ SIGM ↔ SIGE) : pour
    # un magistrat, ce champ joue le rôle du Magistrate_UUID décrit par le SIGM.
    personnel_uuid = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    # Convention congolaise : l'identité légale se compose de trois éléments
    # (nom, post-nom, prénom). Le nom est porté par user.last_name et le
    # prénom par user.first_name ; le post-nom n'a pas d'équivalent sur le
    # modèle User standard de Django, d'où ce champ dédié.
    post_nom = models.CharField('Post-nom', max_length=100, blank=True)
    matricule = models.CharField(max_length=30, unique=True)
    role = models.CharField(max_length=30, choices=ROLE_CHOICES)
    institution = models.ForeignKey(Institution, on_delete=models.PROTECT, related_name='personnel')
    telephone = models.CharField(max_length=20, blank=True)
    # Empreinte du code de signature électronique (PIN biométrique simulé,
    # haché avec le même algorithme que les mots de passe). Ce code distinct
    # du mot de passe de connexion est exigé pour sceller un acte (mandat,
    # jugement) — il matérialise la "confirmation biométrique" exigée par le
    # Code du numérique sans dépendre d'un capteur physique non disponible
    # dans ce prototype.
    biometric_hash = models.CharField(max_length=255, blank=True)
    actif = models.BooleanField(default=True)
    date_creation = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Personnel"
        verbose_name_plural = "Personnel"
        ordering = ['user__last_name', 'post_nom', 'user__first_name']

    @property
    def nom_complet(self):
        parts = [self.user.last_name, self.post_nom, self.user.first_name]
        return ' '.join(part for part in parts if part) or self.user.username

    def __str__(self):
        return f"{self.nom_complet} ({self.get_role_display()})"


class FicheIndividu(models.Model):
    SEXE_HOMME = 'M'
    SEXE_FEMME = 'F'
    SEXE_CHOICES = [(SEXE_HOMME, 'Homme'), (SEXE_FEMME, 'Femme')]

    nin = models.CharField('NIN', max_length=14, unique=True, db_index=True)
    ceni_id = models.CharField('Numéro CENI', max_length=20, blank=True)
    code_biometrique = models.CharField(max_length=255, blank=True)
    # Photo d'identité — affichée sur la carte de résultat de recherche
    # (nom + photo seuls, jamais l'adresse ni la filiation) pour permettre
    # une identification visuelle rapide à l'OPJ et à l'agent de terrain.
    photo = models.ImageField(upload_to='fiches/photos/', blank=True, null=True)

    nom = models.CharField(max_length=100)
    post_nom = models.CharField(max_length=100, blank=True)
    prenom = models.CharField(max_length=100, blank=True)
    sexe = models.CharField(max_length=1, choices=SEXE_CHOICES)
    date_naissance = models.DateField(null=True, blank=True)
    lieu_naissance = models.CharField(max_length=100, blank=True)
    filiation_pere = models.CharField(max_length=150, blank=True)
    filiation_mere = models.CharField(max_length=150, blank=True)
    adresse_domicile = models.TextField(blank=True)

    date_creation = models.DateTimeField(auto_now_add=True)
    cree_par = models.ForeignKey(Personnel, on_delete=models.SET_NULL, null=True, blank=True, related_name='fiches_creees')

    class Meta:
        verbose_name = "Fiche individuelle"
        ordering = ['nom', 'post_nom']

    def __str__(self):
        return f"{self.nom} {self.post_nom} ({self.nin})"
