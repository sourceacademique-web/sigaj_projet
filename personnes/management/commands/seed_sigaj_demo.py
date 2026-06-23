import datetime

from django.contrib.auth.hashers import make_password
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand

from personnes.models import FicheIndividu, Institution, Personnel
from sigaj.models import Dossier, Jugement, Mandat

DEMO_PASSWORD = 'demo1234'
# Code de signature électronique (PIN biométrique simulé) commun aux comptes
# de démonstration, distinct du mot de passe de connexion.
DEMO_SIGNATURE_PIN = '135790'


class Command(BaseCommand):
    help = "Seed demo data for the SIGAJ pilot (idempotent — safe to run multiple times)."

    def handle(self, *args, **options):
        institution = self._seed_institution()
        personnel_by_username = self._seed_personnel(institution)
        fiches_by_nin = self._seed_fiches(personnel_by_username['opj1'])
        self._seed_dossiers(institution, personnel_by_username, fiches_by_nin)

        self.stdout.write(self.style.SUCCESS("Seed terminé."))
        self.stdout.write(f"Code de signature électronique de démonstration : {DEMO_SIGNATURE_PIN}")

    # ------------------------------------------------------------------
    def _report(self, label, created):
        if created:
            self.stdout.write(self.style.SUCCESS(f"Créé : {label}"))
        else:
            self.stdout.write(f"Déjà existant : {label}")

    # ------------------------------------------------------------------
    def _seed_institution(self):
        institution, created = Institution.objects.get_or_create(
            nom="Parquet de Grande Instance de Kinshasa/Gombe",
            defaults={
                'type_institution': 'parquet',
                'ville': "Kinshasa",
            },
        )
        self._report(f"Institution « {institution.nom} »", created)
        return institution

    # ------------------------------------------------------------------
    def _seed_personnel(self, institution):
        demo_users = [
            {
                'username': 'opj1',
                'matricule': 'OPJ-001',
                'role': Personnel.ROLE_OPJ,
                'first_name': 'Joseph',
                'last_name': 'Kalala',
            },
            {
                'username': 'opj2',
                'matricule': 'OPJ-002',
                'role': Personnel.ROLE_OPJ,
                'first_name': 'Pierre',
                'last_name': 'Mbala',
            },
            {
                'username': 'agent1',
                'matricule': 'AGT-001',
                'role': Personnel.ROLE_AGENT_TERRAIN,
                'first_name': 'Eric',
                'last_name': 'Mputu',
            },
            {
                'username': 'magistrat1',
                'matricule': 'MP-001',
                'role': Personnel.ROLE_MAGISTRAT_PARQUET,
                'first_name': 'Marie',
                'last_name': 'Tshilombo',
            },
            {
                'username': 'juge1',
                'matricule': 'MS-001',
                'role': Personnel.ROLE_MAGISTRAT_SIEGE,
                'first_name': 'Albert',
                'last_name': 'Mbuyi',
            },
            {
                'username': 'greffier1',
                'matricule': 'GR-001',
                'role': Personnel.ROLE_GREFFIER,
                'first_name': 'Sarah',
                'last_name': 'Ilunga',
            },
        ]

        personnel_by_username = {}

        for entry in demo_users:
            user, user_created = User.objects.get_or_create(
                username=entry['username'],
                defaults={
                    'first_name': entry['first_name'],
                    'last_name': entry['last_name'],
                    'is_staff': False,
                },
            )
            # Always (re)set the password and ensure non-staff status so the
            # demo credentials stay known/resettable across repeated runs.
            user.first_name = entry['first_name']
            user.last_name = entry['last_name']
            user.is_staff = False
            user.set_password(DEMO_PASSWORD)
            user.save()
            self._report(f"Utilisateur « {entry['username']} »", user_created)

            personnel, personnel_created = Personnel.objects.get_or_create(
                matricule=entry['matricule'],
                defaults={
                    'user': user,
                    'role': entry['role'],
                    'institution': institution,
                    'biometric_hash': make_password(DEMO_SIGNATURE_PIN),
                    'actif': True,
                },
            )
            if not personnel.biometric_hash:
                personnel.biometric_hash = make_password(DEMO_SIGNATURE_PIN)
                personnel.save(update_fields=['biometric_hash'])
            self._report(
                f"Personnel « {entry['matricule']} » ({entry['username']})",
                personnel_created,
            )

            personnel_by_username[entry['username']] = personnel

        return personnel_by_username

    # ------------------------------------------------------------------
    def _seed_fiches(self, cree_par):
        demo_fiches = [
            {
                'nin': '198005120001',
                'nom': 'Mukendi',
                'post_nom': 'Tshibangu',
                'prenom': 'Jean',
                'sexe': FicheIndividu.SEXE_HOMME,
                'date_naissance': datetime.date(1980, 5, 12),
                'lieu_naissance': 'Kinshasa',
                'adresse_domicile': 'Av. de la Justice, Kinshasa/Gombe',
            },
            {
                'nin': '199203450002',
                'nom': 'Kabila',
                'post_nom': 'Mwamba',
                'prenom': 'Alice',
                'sexe': FicheIndividu.SEXE_FEMME,
                'date_naissance': datetime.date(1992, 3, 4),
                'lieu_naissance': 'Lubumbashi',
                'adresse_domicile': 'Av. Kasavubu, Kinshasa/Lemba',
            },
            {
                'nin': '197511220003',
                'nom': 'Lumumba',
                'post_nom': 'Kasongo',
                'prenom': 'Patrice',
                'sexe': FicheIndividu.SEXE_HOMME,
                'date_naissance': datetime.date(1975, 11, 22),
                'lieu_naissance': 'Kananga',
                'adresse_domicile': 'Av. Mobutu, Kinshasa/Ngaliema',
            },
        ]

        fiches_by_nin = {}
        for entry in demo_fiches:
            nin = entry.pop('nin')
            fiche, created = FicheIndividu.objects.get_or_create(
                nin=nin,
                defaults={**entry, 'cree_par': cree_par},
            )
            self._report(f"Fiche individuelle « {fiche.nom} {fiche.post_nom} » ({nin})", created)
            fiches_by_nin[nin] = fiche

        return fiches_by_nin

    # ------------------------------------------------------------------
    def _seed_dossiers(self, institution, personnel_by_username, fiches_by_nin):
        opj1 = personnel_by_username['opj1']
        magistrat1 = personnel_by_username['magistrat1']
        juge1 = personnel_by_username['juge1']
        greffier1 = personnel_by_username['greffier1']

        # ------------------------------------------------------------
        # Dossier A — fully resolved (jugé), with mandat + jugement.
        # ------------------------------------------------------------
        dossier_a, created_a = Dossier.objects.get_or_create(
            numero_rmp='RMP-2026-001',
            defaults={
                'jurisdiction': institution,
                'prosecutor': magistrat1,
                'defendant': fiches_by_nin['198005120001'],
                'nature_infraction': (
                    "Vol qualifié avec violence commis le 03/02/2026 au marché central."
                ),
                'statut': Dossier.STATUT_JUGE,
                'cree_par': opj1,
            },
        )
        self._report(f"Dossier « {dossier_a.numero_rmp} »", created_a)

        mandat_a, created_mandat_a = Mandat.objects.get_or_create(
            dossier=dossier_a,
            type_mandat=Mandat.TYPE_ARRET_PROVISOIRE,
            defaults={
                'autorite_emettrice': magistrat1,
                'date_emission': datetime.date(2026, 2, 4),
                'actif': False,
                'motif': "Risque de fuite et de récidive.",
            },
        )
        self._report(f"Mandat pour « {dossier_a.numero_rmp} »", created_mandat_a)

        jugement_a, created_jugement_a = Jugement.objects.get_or_create(
            dossier=dossier_a,
            defaults={
                'statut': Jugement.STATUT_SCELLE,
                'tribunal': institution,
                'juge': juge1,
                'date_jugement': datetime.date(2026, 3, 10),
                'date_scellement': datetime.datetime(2026, 3, 10, 12, 0, tzinfo=datetime.timezone.utc),
                'dispositif': (
                    "Le tribunal déclare le prévenu coupable de vol qualifié et le "
                    "condamne à une peine de servitude pénale."
                ),
                'peine_prononcee': "5 ans de servitude pénale principale.",
                'statut_rehabilitation': False,
                'enregistre_par': greffier1,
            },
        )
        self._report(f"Jugement pour « {dossier_a.numero_rmp} »", created_jugement_a)

        # ------------------------------------------------------------
        # Dossier B — en instruction, mandat only, no jugement yet.
        # ------------------------------------------------------------
        dossier_b, created_b = Dossier.objects.get_or_create(
            numero_rmp='RMP-2026-002',
            defaults={
                'jurisdiction': institution,
                'prosecutor': magistrat1,
                'defendant': fiches_by_nin['199203450002'],
                'nature_infraction': "Escroquerie portant sur des fonds publics.",
                'statut': Dossier.STATUT_EN_INSTRUCTION,
                'cree_par': opj1,
            },
        )
        self._report(f"Dossier « {dossier_b.numero_rmp} »", created_b)

        mandat_b, created_mandat_b = Mandat.objects.get_or_create(
            dossier=dossier_b,
            type_mandat=Mandat.TYPE_AMENER,
            defaults={
                'autorite_emettrice': magistrat1,
                'date_emission': datetime.date(2026, 4, 15),
                'actif': True,
                'motif': "Convocation pour audition.",
            },
        )
        self._report(f"Mandat pour « {dossier_b.numero_rmp} »", created_mandat_b)

        # ------------------------------------------------------------
        # Dossier C — freshly opened, no mandat yet.
        # ------------------------------------------------------------
        dossier_c, created_c = Dossier.objects.get_or_create(
            numero_rmp='RMP-2026-003',
            defaults={
                'jurisdiction': institution,
                'prosecutor': magistrat1,
                'defendant': fiches_by_nin['197511220003'],
                'nature_infraction': "Coups et blessures volontaires.",
                'statut': Dossier.STATUT_OUVERT,
                'cree_par': opj1,
            },
        )
        self._report(f"Dossier « {dossier_c.numero_rmp} »", created_c)
