"""Suite de 50 scénarios de test couvrant la sécurité, la logique métier et la
résilience du SUJC, organisés par thématique.

Chaque scénario du plan de test (Test 1 à Test 50) est traité explicitement :
- s'il correspond à une fonctionnalité réellement implémentée dans ce
  prototype Django mono-serveur, le test exécute une assertion réelle ;
- s'il porte sur une brique non construite (offline-first/SQLCipher, FinTech/
  Mobile Money, 2FA/OTP, intégration SIGM/SIGE/Casier, validation biométrique
  ANSI/NIST...), le test est explicitement « skip » avec un motif qui renvoie
  au tableau d'écarts du README plutôt que de simuler un faux succès.

Aucun test n'est laissé "silencieusement" non traité : un test skip apparaît
toujours dans le rapport `manage.py test`, ce qui permet de garder cette
suite comme document vivant de ce qui reste à construire.
"""

import datetime

from django.contrib.auth.hashers import make_password
from django.contrib.auth.models import User
from django.test import Client, TestCase, override_settings

from personnes.models import FicheIndividu, Institution, Personnel
from .admin import JournalAuditAdmin
from .forms import DossierForm, DossierTransferForm, JugementDraftForm, MandatForm
from .models import Dossier, JournalAudit, Jugement, Mandat

DEMO_PIN = '135790'


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class SUJCTestCase(TestCase):
    """Fixtures communes : deux juridictions, un agent par rôle, un dossier.

    Le hasher PBKDF2 par défaut (100 000 itérations) est volontairement
    remplacé par MD5 pour la durée des tests uniquement (chaque test recrée 7
    comptes + vérifie des PIN) — pratique standard Django pour ne pas faire
    payer le coût cryptographique de production à chaque exécution de la suite."""

    def setUp(self):
        self.gombe = Institution.objects.create(nom='Parquet de Gombe', type_institution='parquet', ville='Kinshasa')
        self.ndjili = Institution.objects.create(nom='TGI Ndjili', type_institution='tribunal', ville='Kinshasa')

        self.opj1 = self._make_personnel('opj1', Personnel.ROLE_OPJ, self.gombe, 'OPJ-001')
        self.agent1 = self._make_personnel('agent1', Personnel.ROLE_AGENT_TERRAIN, self.gombe, 'AGT-001')
        self.magistrat1 = self._make_personnel('magistrat1', Personnel.ROLE_MAGISTRAT_PARQUET, self.gombe, 'MP-001')
        self.magistrat2 = self._make_personnel('magistrat2', Personnel.ROLE_MAGISTRAT_PARQUET, self.ndjili, 'MP-002')
        self.juge1 = self._make_personnel('juge1', Personnel.ROLE_MAGISTRAT_SIEGE, self.gombe, 'MS-001')
        self.greffier1 = self._make_personnel('greffier1', Personnel.ROLE_GREFFIER, self.gombe, 'GR-001')

        self.superuser = User.objects.create_superuser('admin', 'admin@example.com', 'demo1234')

        self.fiche = FicheIndividu.objects.create(
            nin='198001010001', nom='Mukendi', post_nom='Tshibangu', sexe=FicheIndividu.SEXE_HOMME,
            ceni_id='CENI-77001', cree_par=self.opj1,
        )
        self.dossier = Dossier.objects.create(
            jurisdiction=self.gombe, prosecutor=self.magistrat1, defendant=self.fiche,
            nature_infraction='Vol qualifié', cree_par=self.opj1,
        )

    def _make_personnel(self, username, role, institution, matricule):
        user = User.objects.create_user(username=username, password='demo1234')
        return Personnel.objects.create(
            user=user, matricule=matricule, role=role, institution=institution,
            biometric_hash=make_password(DEMO_PIN), actif=True,
        )

    def login(self, username):
        client = Client()
        client.login(username=username, password='demo1234')
        return client


# ---------------------------------------------------------------------------
# Thématique 1 : Enrôlement, Sécurité & Droits (RBAC)
# ---------------------------------------------------------------------------
class Theme1RBACTests(SUJCTestCase):

    def test_01_usurpation_role_opj_emet_mandat(self):
        """Test 1 — un OPJ ne peut pas émettre de mandat (rôle exclusif magistrat)."""
        client = self.login('opj1')
        response = client.post(
            f'/sigaj/dossiers/{self.dossier.case_uuid}/mandats/nouveau/',
            {'type_mandat': 'amener', 'date_emission': '2026-06-22', 'motif': 'x', 'signature_pin': DEMO_PIN},
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(Mandat.objects.count(), 0)

    def test_02_verrou_territorial_magistrat(self):
        """Test 2 — un magistrat d'une autre juridiction ne peut pas agir sur le dossier."""
        client = self.login('magistrat2')
        response = client.post(
            f'/sigaj/dossiers/{self.dossier.case_uuid}/mandats/nouveau/',
            {'type_mandat': 'amener', 'date_emission': '2026-06-22', 'motif': 'x', 'signature_pin': DEMO_PIN},
        )
        self.assertEqual(response.status_code, 403)
        self.assertTrue(JournalAudit.objects.filter(action=JournalAudit.ACTION_ACCES_REFUSE).exists())

    def test_03_enrolement_opj_matricule_invalide_sigm(self):
        """Test 3 — validation du matricule contre le référentiel SIGM externe."""
        self.skipTest(
            "Aucun registre SIGM externe n'est interrogé dans ce prototype : seule "
            "l'unicité locale du matricule est validée (PersonnelRegistrationForm.clean_matricule)."
        )

    def test_04_admin_acces_total_non_masque(self):
        """Test 4 — constat : le superutilisateur a aujourd'hui un accès TOTAL en
        lecture (pas de masquage), ce qui contredit la recommandation « pas de
        passe-droit admin ». Ce test documente le comportement réel actuel."""
        client = self.login('admin')
        response = client.get(f'/sigaj/dossiers/{self.dossier.case_uuid}/')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context['voit_infos_personnelles'])

    def test_05_suppression_log_audit_interdite(self):
        """Test 5 — le journal d'audit est protégé en suppression côté admin
        (Append-Only). Note : la garantie n'est qu'applicative (admin Django),
        pas une contrainte au niveau de la base de données."""
        admin_instance = JournalAuditAdmin(JournalAudit, None)
        self.assertFalse(admin_instance.has_delete_permission(None))
        self.assertFalse(admin_instance.has_add_permission(None))

    def test_06_expiration_session_jwt_brouillon(self):
        """Test 6 — sauvegarde locale chiffrée à l'expiration du token pendant la saisie."""
        self.skipTest(
            "Authentification par session Django classique (pas de JWT) et pas de "
            "stockage local chiffré côté client dans ce prototype web mono-serveur."
        )

    def test_07_biometrie_corrompue_enrolement(self):
        """Test 7 — validateur d'empreinte ANSI/NIST au format standard."""
        self.skipTest(
            "Le biometric_hash de ce prototype est un PIN haché (simulation) : aucun "
            "capteur d'empreinte ni validateur de format ANSI/NIST n'est intégré."
        )

    def test_08_contournement_2fa_otp_expire(self):
        """Test 8 — refus d'authentification sur OTP expiré + verrouillage temporaire."""
        self.skipTest(
            "Aucun second facteur (2FA/OTP) n'est implémenté : l'authentification "
            "repose uniquement sur identifiant + mot de passe (cf. SigajAuthenticationForm)."
        )


# ---------------------------------------------------------------------------
# Thématique 2 : Résilience Réseau & Mode Offline-First
# ---------------------------------------------------------------------------
class Theme2OfflineFirstTests(SUJCTestCase):

    OFFLINE_REASON = (
        "Architecture Offline-First non implémentée : ce prototype tourne en mode "
        "mono-serveur classique (une seule base SQLite), sans micro-serveur local, "
        "sans synchroniseur asynchrone ni jeton d'intégrité J_I (cf. README, "
        "section « Écart entre la vision documentée et le code actuel »)."
    )

    def test_09_coupure_internet_bascule_locale(self):
        """Test 9 — bascule transparente en mode déconnecté (SQLCipher local)."""
        self.skipTest(self.OFFLINE_REASON)

    def test_10_conflit_version_logique_reconnexion(self):
        """Test 10 — résolution de conflit par vecteurs de version logique."""
        self.skipTest(self.OFFLINE_REASON)

    def test_11_alteration_lot_transfert_detectee(self):
        """Test 11 — détection de fraude par recalcul du jeton d'intégrité J_I."""
        self.skipTest(self.OFFLINE_REASON)

    def test_12_coupure_intermittente_atomicite_lot(self):
        """Test 12 — atomicité du lot de synchronisation (tout ou rien)."""
        self.skipTest(self.OFFLINE_REASON)

    def test_13_modifications_simultanees_hors_ligne(self):
        """Test 13 — fusion intelligente / isolement des champs conflictuels."""
        self.skipTest(self.OFFLINE_REASON)

    def test_14_saturation_stockage_local(self):
        """Test 14 — blocage des écritures non critiques en cas de disque plein."""
        self.skipTest(self.OFFLINE_REASON)

    def test_15_crash_materiel_restauration(self):
        """Test 15 — réparation automatique de la base locale après coupure de courant."""
        self.skipTest(self.OFFLINE_REASON)

    def test_16_synchro_bande_passante_faible(self):
        """Test 16 — compression et priorisation des files de synchronisation 3G."""
        self.skipTest(self.OFFLINE_REASON)


# ---------------------------------------------------------------------------
# Thématique 3 : Opérations Métier — Module Magistrat
# ---------------------------------------------------------------------------
class Theme3MagistratTests(SUJCTestCase):

    def test_17_mandat_sans_motif_rejete(self):
        """Test 17 — le motif légal est obligatoire à l'émission d'un mandat."""
        form = MandatForm(
            data={'type_mandat': 'amener', 'date_emission': '2026-06-22', 'motif': '', 'signature_pin': DEMO_PIN},
            personnel=self.magistrat1,
        )
        self.assertFalse(form.is_valid())
        self.assertIn('motif', form.errors)

    def test_18_revocation_mandat_deja_execute(self):
        """Test 18 — interdiction de révoquer un mandat déjà consommé par une incarcération."""
        self.skipTest(
            "Aucun modèle d'écrou/SIGE n'existe dans ce prototype pour déterminer si "
            "l'individu est déjà incarcéré : seul l'état actif/inactif du mandat est modélisé."
        )

    def test_19_recherche_citoyen_repli_ceni(self):
        """Test 19 — recherche par CENI quand le NIN est absent (repli COALESCE)."""
        fiche_sans_nin = FicheIndividu.objects.create(
            nin='000000000000', ceni_id='CENI-99887', nom='Kalala', sexe=FicheIndividu.SEXE_HOMME,
        )
        client = self.login('magistrat1')
        response = client.get('/sigaj/fiches/', {'q': 'CENI-99887'})
        self.assertContains(response, 'Kalala')
        self.assertIn(fiche_sans_nin, response.context['fiches'])

    def test_20_signature_cle_non_homologuee_ancy(self):
        """Test 20 — refus de sceller si la clé n'est pas homologuée par l'ANCy."""
        self.skipTest(
            "Aucune autorité de certification / HSM n'est intégrée : le Signature_Hash "
            "est un sha256 local lié au PIN biométrique simulé, sans homologation externe."
        )

    def test_21_transfert_vers_juridiction_inexistante(self):
        """Test 21 — rejet du transfert vers un Jurisdiction_ID inexistant."""
        form = DossierTransferForm(
            data={
                'destination_jurisdiction': 999999, 'nouveau_prosecutor': self.magistrat1.pk,
                'motif': 'x', 'signature_pin': DEMO_PIN,
            },
            personnel=self.magistrat1, current_jurisdiction=self.gombe,
        )
        self.assertFalse(form.is_valid())
        self.assertIn('destination_jurisdiction', form.errors)

    def test_22_metriques_rendement_calculees_a_la_volee(self):
        """Test 22 — les métriques de rendement sont recalculées en direct (non stockées,
        par choix délibéré anti-fraude) au lieu d'un champ performance_metrics figé."""
        for i in range(3):
            d = Dossier.objects.create(
                jurisdiction=self.gombe, prosecutor=self.magistrat1, defendant=self.fiche,
                nature_infraction=f'Affaire {i}', statut=Dossier.STATUT_EN_INSTRUCTION,
            )
            Jugement.objects.create(
                dossier=d, statut=Jugement.STATUT_SCELLE, tribunal=self.gombe, juge=self.juge1,
                date_jugement=datetime.date(2026, 1, 1), dispositif='x', enregistre_par=self.greffier1,
            )
            d.statut = Dossier.STATUT_JUGE
            d.save()

        client = self.login('magistrat1')
        response = client.get('/sigaj/magistrat/tableau-de-bord/')
        self.assertEqual(response.context['nb_dossiers_juges'], 3)

    def test_23_consultation_abusive_anti_corruption(self):
        """Test 23 — alerte automatique sur consultation massive sans dossier actif."""
        self.skipTest(
            "Aucune détection d'anomalie comportementale (lecture massive hors contexte) "
            "n'est implémentée : seule la consultation individuelle est journalisée "
            "(JournalAudit.ACTION_CONSULTATION), sans moteur d'alerte sur le volume."
        )

    def test_24_magistrat_suspendu_acces_bloque(self):
        """Test 24 — un agent désactivé (équivalent suspension CSM) perd tout accès RBAC."""
        self.magistrat1.actif = False
        self.magistrat1.save()
        client = self.login('magistrat1')
        response = client.get(f'/sigaj/dossiers/{self.dossier.case_uuid}/mandats/nouveau/')
        self.assertEqual(response.status_code, 403)

    def test_25_double_signature_procureur_juge_crime_de_sang(self):
        """Test 25 — double signature Procureur + Juge Président pour crimes graves."""
        self.skipTest(
            "Aucune gravité d'infraction ni composition de chambre n'est modélisée : "
            "le SUJC implémente une double signature (greffier + juge) à la clôture de "
            "TOUT jugement (jugement_seal), mais pas une règle différenciée par gravité."
        )


# ---------------------------------------------------------------------------
# Thématique 4 : Opérations Métier — Module OPJ
# ---------------------------------------------------------------------------
class Theme4OPJTests(SUJCTestCase):

    def test_26_interception_individu_recherche_consignee(self):
        """Test 26 — interception d'un individu sous mandat actif : flag + audit consigné."""
        Mandat.objects.create(
            dossier=self.dossier, type_mandat=Mandat.TYPE_AVIS_RECHERCHE,
            autorite_emettrice=self.magistrat1, date_emission=datetime.date(2026, 6, 1), actif=True,
        )
        client = self.login('opj1')
        response = client.get('/sigaj/verification-mandat/', {'nin': self.fiche.nin})
        self.assertEqual(len(response.context['mandats_actifs']), 1)
        self.assertTrue(
            JournalAudit.objects.filter(action=JournalAudit.ACTION_CONSULTATION, motif__icontains='Interception').exists()
        )

    def test_27_opj_acces_donnees_fiscales_refuse(self):
        """Test 27 — masquage de la couche fiscale (dgrk_impot_foncier) pour l'OPJ."""
        self.skipTest(
            "Aucun volet fiscal/civique (dgrk_impot_foncier, vignette...) n'est modélisé "
            "sur FicheIndividu dans ce prototype : rien à masquer encore (cf. README)."
        )

    def test_28_dossier_sans_identite_civile_rejete(self):
        """Test 28 — un dossier ne peut être ouvert sans identité civile validée (defendant)."""
        form = DossierForm(data={
            'numero_rmp': 'RMP-X', 'prosecutor': self.magistrat1.pk, 'defendant': '',
            'nature_infraction': 'Vol',
        })
        self.assertFalse(form.is_valid())
        self.assertIn('defendant', form.errors)

    def test_29_modification_apres_scellement_bloquee(self):
        """Test 29 — un dossier dont le jugement est scellé devient en lecture seule.
        (Le SUJC renvoie 403 PermissionDenied ; le plan de test évoquait un 451, non
        supporté nativement par Django — l'effet de blocage est identique.)"""
        Jugement.objects.create(
            dossier=self.dossier, statut=Jugement.STATUT_SCELLE, tribunal=self.gombe, juge=self.juge1,
            date_jugement=datetime.date(2026, 1, 1), dispositif='x', enregistre_par=self.greffier1,
        )
        self.dossier.statut = Dossier.STATUT_JUGE
        self.dossier.save()
        client = self.login('opj1')
        response = client.post(
            f'/sigaj/dossiers/{self.dossier.case_uuid}/modifier/',
            {'numero_rmp': 'NOUVEAU', 'nature_infraction': 'x', 'statut': Dossier.STATUT_JUGE},
        )
        self.assertEqual(response.status_code, 403)

    def test_30_qualification_hors_nomenclature_code_penal(self):
        """Test 30 — rejet d'un libellé d'infraction hors nomenclature du Code pénal."""
        self.skipTest(
            "nature_infraction est un TextField libre : aucune nomenclature/Offense_Code "
            "du Code pénal n'est encore intégrée comme référentiel de validation."
        )

    def test_31_depassement_garde_a_vue_48h(self):
        """Test 31 — alerte critique au Procureur au-delà de 48h de garde à vue."""
        self.skipTest(
            "Aucun minuteur de garde à vue n'est modélisé (pas de date_arrestation ni "
            "de job d'alerte) : la chaîne pénale démarre directement au Dossier/SIGAJ."
        )

    def test_32_arrestation_sans_gps_saisie_manuelle(self):
        """Test 32 — exigence de saisie manuelle du lieu si le GPS est indisponible."""
        self.skipTest(
            "La géolocalisation de ce prototype est capturée côté client en best-effort "
            "et n'est JAMAIS bloquante par conception (cf. sigaj/security.py:client_location) "
            "— aucune saisie manuelle de repli n'est exigée."
        )

    def test_33_doublon_infraction_meme_horodatage(self):
        """Test 33 — détection de doublon (NIN + Code infraction + horodatage)."""
        self.skipTest(
            "Aucune contrainte d'unicité composite n'existe sur Dossier pour empêcher "
            "deux OPJ de saisir la même infraction pour le même prévenu au même instant."
        )


# ---------------------------------------------------------------------------
# Thématique 5 : Opérations Métier — Module Greffier
# ---------------------------------------------------------------------------
class Theme5GreffierTests(SUJCTestCase):

    def test_34_minute_non_modifiable_apres_redaction(self):
        """Test 34 — par conception, une minute déjà rédigée n'est plus ré-éditable en
        ligne par le greffier (pas de vue d'édition du brouillon) : il doit s'agir d'un
        nouvel acte. Ce comportement diverge volontairement du scénario "édition live"."""
        self.dossier.statut = Dossier.STATUT_EN_INSTRUCTION
        self.dossier.save()
        Jugement.objects.create(
            dossier=self.dossier, statut=Jugement.STATUT_BROUILLON, dispositif='Premier jet',
            date_jugement=datetime.date(2026, 6, 1), enregistre_par=self.greffier1,
        )
        client = self.login('greffier1')
        client.post(
            f'/sigaj/dossiers/{self.dossier.case_uuid}/jugement/brouillon/',
            {'date_jugement': '2026-06-22', 'dispositif': 'Tentative de doublon', 'peine_prononcee': ''},
        )
        self.assertEqual(Jugement.objects.filter(dossier=self.dossier).count(), 1)
        self.assertEqual(Jugement.objects.get(dossier=self.dossier).dispositif, 'Premier jet')

    def test_35_discordance_co_signature_pin_greffier_invalide(self):
        """Test 35 — le scellement échoue si l'empreinte du greffier rédacteur ne
        correspond pas (équivalent fonctionnel d'une discordance de composition)."""
        self.dossier.statut = Dossier.STATUT_EN_INSTRUCTION
        self.dossier.save()
        Jugement.objects.create(
            dossier=self.dossier, statut=Jugement.STATUT_BROUILLON, dispositif='Dispositif',
            date_jugement=datetime.date(2026, 6, 1), enregistre_par=self.greffier1,
        )
        client = self.login('juge1')
        response = client.post(
            f'/sigaj/dossiers/{self.dossier.case_uuid}/jugement/sceller/',
            {
                'date_jugement': '2026-06-01', 'dispositif': 'Dispositif', 'peine_prononcee': '',
                'signature_pin_magistrat': DEMO_PIN, 'signature_pin_greffier': '000000',
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn('signature_pin_greffier', response.context['form'].errors)
        self.assertEqual(Jugement.objects.get(dossier=self.dossier).statut, Jugement.STATUT_BROUILLON)

    def test_36_propagation_casier_judiciaire(self):
        """Test 36 — propagation automatique (webhook) vers le Casier Judiciaire."""
        self.skipTest(
            "Aucune intégration réelle avec un Casier Judiciaire externe : la page "
            "'Passerelles' du greffier liste les actes scellés à propager sans "
            "déclencher de webhook réel (cf. templates/sigaj/greffier/passerelles.html)."
        )

    def test_37_envoi_titre_ecrou_sige(self):
        """Test 37 — envoi automatique du Commitment_Title au SIGE (Makala)."""
        self.skipTest(
            "L'application sige/ ne contient que les modèles de diagnostic "
            "(System/Weakness) : aucun modèle Inmate/Commitment_Title réel n'existe."
        )

    def test_38_duree_peine_texte_au_lieu_entier(self):
        """Test 38 — la peine doit être un entier de jours, pas une chaîne libre."""
        self.skipTest(
            "Choix de schéma délibéré : Jugement.peine_prononcee est un TextField "
            "libre (« 5 ans de servitude pénale »), pas un Sentence_Length:Integer — "
            "aligné sur le besoin de rédaction judiciaire en langage naturel."
        )

    def test_39_conflit_planification_role_audience(self):
        """Test 39 — collision d'agenda (même chambre/heure/greffier)."""
        self.skipTest(
            "Aucun modèle de planification d'audience (chambre, heure) n'existe : "
            "'Rôle d'Audience' est une liste chronologique de dossiers, pas un agenda."
        )

    def test_40_cloture_dispositif_vide_bloquee(self):
        """Test 40 — le dispositif de la sentence est obligatoire à la rédaction."""
        form = JugementDraftForm(data={
            'date_jugement': '2026-06-22', 'dispositif': '', 'peine_prononcee': '',
        })
        self.assertFalse(form.is_valid())
        self.assertIn('dispositif', form.errors)

    def test_41_edition_dossier_classe_bloquee(self):
        """Test 41 — un dossier classé sans suite (archivé) est verrouillé en écriture."""
        self.dossier.statut = Dossier.STATUT_CLASSE
        self.dossier.save()
        client = self.login('greffier1')
        response = client.post(
            f'/sigaj/dossiers/{self.dossier.case_uuid}/modifier/',
            {'numero_rmp': 'X', 'nature_infraction': 'x', 'statut': Dossier.STATUT_CLASSE},
        )
        self.assertEqual(response.status_code, 403)


# ---------------------------------------------------------------------------
# Thématique 6 : Recouvrement, Taxes & Flux Financiers (FinTech)
# ---------------------------------------------------------------------------
class Theme6FinTechTests(SUJCTestCase):

    FINTECH_REASON = (
        "Aucun module fiscal/paiement n'existe dans ce prototype (pas de QR Code, "
        "pas de webhook Mobile Money/FinTech, pas de champ d'amende) — cf. README, "
        "« Paiement Mobile Money / QR Code, extinction automatique des amendes : Absent », "
        "et la page greffier 'Caisse Numérique' qui documente honnêtement ce vide."
    )

    def test_42_generation_note_perception_qrcode(self):
        """Test 42 — génération d'un identifiant de paiement unique + QR Code."""
        self.skipTest(self.FINTECH_REASON)

    def test_43_echec_transaction_mobile_money(self):
        """Test 43 — gestion d'un échec webhook (fonds insuffisants) + SMS de relance."""
        self.skipTest(self.FINTECH_REASON)

    def test_44_extinction_automatique_amende_payee(self):
        """Test 44 — passage automatique à "En règle" après confirmation de paiement."""
        self.skipTest(self.FINTECH_REASON)

    def test_45_paiement_double_detecte(self):
        """Test 45 — détection d'un double paiement sur la même référence."""
        self.skipTest(self.FINTECH_REASON)

    def test_46_expiration_delai_paiement_amende(self):
        """Test 46 — cron de transfert au Parquet après 15 jours d'impayé."""
        self.skipTest(self.FINTECH_REASON)

    def test_47_indisponibilite_api_bancaires(self):
        """Test 47 — mode dégradé asynchrone (promesse de paiement) si panne FinTech."""
        self.skipTest(self.FINTECH_REASON)

    def test_48_alteration_montant_qrcode(self):
        """Test 48 — rejet si le hash de prix du QR Code a été altéré."""
        self.skipTest(self.FINTECH_REASON)

    def test_49_reconciliation_comptable_dgrk(self):
        """Test 49 — rapport consolidé chiffré de fin de mois pour la DGRK."""
        self.skipTest(self.FINTECH_REASON)

    def test_50_annulation_remboursement_amende(self):
        """Test 50 — ordre de reversement Mobile Money sur décision du juge."""
        self.skipTest(self.FINTECH_REASON)
