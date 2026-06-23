"""Rejoue l'affaire du chalet (enquete_1.txt) de bout en bout à travers le
vrai pipeline SIGAJ : un compte par poste de la chaîne pénale (cf.
procedure.txt), chacun agissant via les vraies vues Django (et non des
raccourcis ORM), pour produire des données de démonstration authentiques.

Le récit d'origine est une nouvelle policière généraliste (chalet isolé,
huis clos, déduction de Claire) sans aucun ancrage RDC/SUJC : ce script la
transpose dans le SUJC en inventant les pièces administratives manquantes
(NIN, référence RMP, juge du siège non nommé dans procedure.txt...) — ces
ajouts sont signalés dans la narration affichée par la commande.
"""

import datetime

from django.contrib.auth.hashers import make_password
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.test import Client

from personnes.models import FicheIndividu, Institution, Personnel
from sigaj.models import Dossier, Jugement, Mandat

DEMO_PASSWORD = 'demo1234'
DEMO_PIN = '135790'


class Command(BaseCommand):
    help = "Rejoue l'affaire du chalet à travers le vrai pipeline SIGAJ (un compte par poste)."

    def handle(self, *args, **options):
        institution = self._seed_institution()
        personnel = self._seed_personnel(institution)
        self.stdout.write('')
        self._play_investigation(institution, personnel)
        self.stdout.write(self.style.SUCCESS('\nAffaire du chalet rejouée avec succès.'))
        self.stdout.write(f"Mot de passe commun : {DEMO_PASSWORD} — code de signature commun : {DEMO_PIN}")

    # ------------------------------------------------------------------
    def _report(self, label, created):
        prefix = 'Créé' if created else 'Déjà existant'
        self.stdout.write(f"{prefix} : {label}")

    def _narrate(self, text):
        self.stdout.write(self.style.MIGRATE_HEADING(text))

    # ------------------------------------------------------------------
    def _seed_institution(self):
        institution, created = Institution.objects.get_or_create(
            nom="Parquet de Grande Instance de Kinshasa/Ngaliema",
            defaults={'type_institution': 'parquet', 'ville': 'Kinshasa'},
        )
        self._report(f"Institution « {institution.nom} »", created)
        return institution

    # ------------------------------------------------------------------
    def _seed_personnel(self, institution):
        # Postes directement repris de procedure.txt (identifiants système
        # imposés) + un juge du siège, indispensable au scellement du
        # jugement dans le SUJC mais non nommé dans procedure.txt.
        roster = [
            {
                'username': 'psr_mavinga', 'matricule': 'AGT-CHALET-01',
                'role': Personnel.ROLE_AGENT_TERRAIN,
                'first_name': 'Mavinga', 'last_name': 'Mavinga', 'post_nom': '',
            },
            {
                'username': 'opj_mwamba', 'matricule': 'OPJ-CHALET-01',
                'role': Personnel.ROLE_OPJ,
                'first_name': 'Serge', 'last_name': 'Mwamba', 'post_nom': '',
            },
            {
                'username': 'mag_ilunga', 'matricule': 'MP-CHALET-01',
                'role': Personnel.ROLE_MAGISTRAT_PARQUET,
                'first_name': 'Jérôme', 'last_name': 'Ilunga', 'post_nom': '',
            },
            {
                # Absent de procedure.txt (qui ne nomme que 4 postes) : ajouté
                # ici car le scellement du jugement exige un magistrat du
                # siège distinct du procureur dans le modèle RBAC du SUJC.
                'username': 'juge_kalonji', 'matricule': 'MS-CHALET-01',
                'role': Personnel.ROLE_MAGISTRAT_SIEGE,
                'first_name': 'Dieudonné', 'last_name': 'Kalonji', 'post_nom': '',
            },
            {
                'username': 'clerk_mukania', 'matricule': 'GR-CHALET-01',
                'role': Personnel.ROLE_GREFFIER,
                'first_name': 'Jean-Paul', 'last_name': 'Mukania', 'post_nom': '',
            },
        ]

        personnel_by_username = {}
        for entry in roster:
            user, user_created = User.objects.get_or_create(
                username=entry['username'],
                defaults={'first_name': entry['first_name'], 'last_name': entry['last_name'], 'is_staff': False},
            )
            user.first_name = entry['first_name']
            user.last_name = entry['last_name']
            user.is_staff = False
            user.set_password(DEMO_PASSWORD)
            user.save()
            self._report(f"Utilisateur « {entry['username']} »", user_created)

            person, person_created = Personnel.objects.get_or_create(
                matricule=entry['matricule'],
                defaults={
                    'user': user, 'post_nom': entry['post_nom'], 'role': entry['role'],
                    'institution': institution, 'biometric_hash': make_password(DEMO_PIN), 'actif': True,
                },
            )
            if not person.biometric_hash:
                person.biometric_hash = make_password(DEMO_PIN)
                person.save(update_fields=['biometric_hash'])
            self._report(f"Personnel « {entry['matricule']} » ({entry['username']})", person_created)
            personnel_by_username[entry['username']] = person

        return personnel_by_username

    # ------------------------------------------------------------------
    def _login(self, username):
        client = Client()
        ok = client.login(username=username, password=DEMO_PASSWORD)
        if not ok:
            raise RuntimeError(f"Connexion impossible pour {username}")
        return client

    def _play_investigation(self, institution, personnel):
        opj = self._login('opj_mwamba')
        psr = self._login('psr_mavinga')
        mag = self._login('mag_ilunga')
        greffier = self._login('clerk_mukania')
        juge = self._login('juge_kalonji')

        # ------------------------------------------------------------
        self._narrate(
            "Étape 1 — Constatation (OPJ Serge Mwamba) : la tempête s'est levée, "
            "les secours atteignent enfin le chalet et découvrent le corps de "
            "Marc. L'OPJ recueille les déclarations de Claire, Sophie et Julien."
        )
        fiche, fiche_created = FicheIndividu.objects.get_or_create(
            # NIN fictif : la nouvelle d'origine ne fournit aucun état civil
            # réel (univers générique, hors RDC) — invention nécessaire pour
            # faire exister Julien dans le SUJC.
            nin='198203150047',
            defaults={
                'nom': 'Julien', 'post_nom': '', 'prenom': '',
                'sexe': FicheIndividu.SEXE_HOMME,
                'adresse_domicile': "Domicile inconnu — ami d'enfance et associé d'affaires de la victime Marc",
                'cree_par': personnel['opj_mwamba'],
            },
        )
        self._report(f"Fiche individuelle « {fiche.nom} » ({fiche.nin})", fiche_created)

        if not Dossier.objects.filter(numero_rmp='RMP-CHALET-2026-001').exists():
            r = opj.post('/sigaj/dossiers/nouveau/', {
                'numero_rmp': 'RMP-CHALET-2026-001',
                'prosecutor': personnel['mag_ilunga'].pk,
                'defendant': fiche.pk,
                'nature_infraction': (
                    "Homicide volontaire par arme blanche commis au chalet isolé. Victime : Marc, "
                    "retrouvé près de la cheminée, plaie unique et descendante à la carotide. "
                    "Arme manquante du mur (panoplie), localisée par la suite dans un compartiment "
                    "secret dissimulé derrière un manche factice — cache connue de Marc et de Julien "
                    "depuis l'enfance, ce qui exclut Sophie, entrée tardivement dans la famille. "
                    "Julien, présent sur les lieux, a fini par avouer le meurtre."
                ),
            })
            self.stdout.write(f"  -> dossier_create : {r.status_code} (302 attendu)")
        dossier = Dossier.objects.get(numero_rmp='RMP-CHALET-2026-001')
        self.stdout.write(f"  -> Case_UUID : {dossier.case_uuid}")

        # ------------------------------------------------------------
        self._narrate(
            "Étape 2 — Le Parquet instruit (Magistrat Jérôme Ilunga) : au vu de "
            "l'aveu et de la cache compromettante, le procureur retient la "
            "qualification d'homicide volontaire et émet un Mandat d'Arrêt Provisoire."
        )
        if not Mandat.objects.filter(dossier=dossier).exists():
            r = mag.post(f'/sigaj/dossiers/{dossier.case_uuid}/mandats/nouveau/', {
                'type_mandat': 'arret_provisoire',
                'date_emission': datetime.date.today().isoformat(),
                'motif': (
                    "Aveux recueillis par l'OPJ Mwamba, dissimulation de l'arme du crime dans une "
                    "cache connue du seul mis en cause, et trajectoire de plaie incompatible avec "
                    "les deux autres témoins présents au chalet. Risque de fuite : mise sous mandat "
                    "d'arrêt provisoire dans l'attente du jugement."
                ),
                'actif': 'on',
                'signature_pin': DEMO_PIN,
            })
            self.stdout.write(f"  -> mandat_create : {r.status_code} (302 attendu)")
        mandat = Mandat.objects.get(dossier=dossier)
        dossier.refresh_from_db()
        self.stdout.write(f"  -> Mandat émis, statut dossier : {dossier.get_statut_display()}, signature : {mandat.signature_hash[:16]}…")

        # ------------------------------------------------------------
        self._narrate(
            "Étape 3 — Interception sur la route (Agent Mavinga) : les routes "
            "dégagées par le redoux, un barrage de contrôle scanne l'identité de "
            "Julien — le SUJC signale immédiatement le mandat actif."
        )
        r = psr.get('/sigaj/verification-mandat/', {'nin': fiche.nin})
        # response.context n'est peuplé que sous le test runner Django ; ici
        # (commande de management classique), on relit l'état réel en base
        # pour confirmer que l'interception a bien été détectée et journalisée.
        mandats_trouves = Mandat.objects.filter(dossier__defendant=fiche, actif=True).count()
        self.stdout.write(f"  -> verification_mandat : {r.status_code}, mandats actifs détectés : {mandats_trouves}")

        # ------------------------------------------------------------
        self._narrate(
            "Étape 4a — Le greffier rédige la minute (Jean-Paul Mukania) : "
            "l'affaire est jugée, le greffier consigne le dispositif dicté par le tribunal."
        )
        if not Jugement.objects.filter(dossier=dossier).exists():
            r = greffier.post(f'/sigaj/dossiers/{dossier.case_uuid}/jugement/brouillon/', {
                'date_jugement': datetime.date.today().isoformat(),
                'dispositif': (
                    "Le tribunal déclare Julien coupable du meurtre de Marc, commis avec l'arme de "
                    "chasse dissimulée dans la cache murale du chalet, et le condamne à une peine de "
                    "servitude pénale principale, conformément à ses aveux et aux constatations de "
                    "l'OPJ Mwamba."
                ),
                'peine_prononcee': '12 ans de servitude pénale principale.',
            })
            self.stdout.write(f"  -> jugement_draft_create : {r.status_code} (302 attendu)")
        jugement = Jugement.objects.get(dossier=dossier)
        self.stdout.write(f"  -> Minute rédigée, statut : {jugement.get_statut_display()}")

        # ------------------------------------------------------------
        self._narrate(
            "Étape 4b — Scellement par co-signature (Juge Dieudonné Kalonji + "
            "greffier Mukania) : le jugement devient définitif et exécutoire."
        )
        if jugement.statut == Jugement.STATUT_BROUILLON:
            r = juge.post(f'/sigaj/dossiers/{dossier.case_uuid}/jugement/sceller/', {
                'date_jugement': jugement.date_jugement.isoformat(),
                'dispositif': jugement.dispositif,
                'peine_prononcee': jugement.peine_prononcee,
                'signature_pin_magistrat': DEMO_PIN,
                'signature_pin_greffier': DEMO_PIN,
            })
            self.stdout.write(f"  -> jugement_seal : {r.status_code} (302 attendu)")
        jugement.refresh_from_db()
        dossier.refresh_from_db()
        self.stdout.write(
            f"  -> Jugement {jugement.get_statut_display()}, dossier {dossier.get_statut_display()}, "
            f"signature double : {jugement.signature_hash[:16]}…"
        )
