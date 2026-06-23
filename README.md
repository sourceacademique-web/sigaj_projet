# Système Unifié de Justice & Citoyenneté (SUJC) — RDC

Projet Django de diagnostic et de prototypage pour la modernisation de la chaîne
judiciaire congolaise (SIGAJ, SIGM, Casier judiciaire, SIGE), à partir des constats
et de l'architecture-cible décrits dans :

- `Architecture Unifiée Justice RDC.docx` — modèle d'interopérabilité fédéré
  (inspiré de X-Road), structuration des données par organisation, synchronisation
  offline-first, dématérialisation des paiements.
- `permission .pdf` — vision produit (Hub & Spoke, RBAC, fiche individuelle
  unifiée, sprint de déploiement).
- `problème .docx` / `Solution .docx` — diagnostic des faiblesses des systèmes
  existants et pistes de solution, organisé par catégorie.
- `instruction.txt` — spécification du modèle de fiche individuelle (NIN/CENI),
  schéma d'interconnexion et recommandations d'outillage (Django + Tailwind +
  HTMX/Alpine).

## Ce que le dépôt contient réellement

Le projet regroupe **deux briques distinctes** sous un seul site Django :

### 1. Tableau de bord de diagnostic (`dashboard` + apps `sigaj`/`sigm`/`casier`/`sige`)

Chaque application sectorielle (SIGAJ, SIGM, Casier judiciaire, SIGE) expose un
modèle `System`, `Weakness` et `SystemAnalysis` (basés sur les classes abstraites
de `dashboard/models.py`). Le module `dashboard` agrège ces données pour
présenter : statistiques globales, liste des systèmes, faiblesses filtrables par
catégorie/sévérité/système, et solutions proposées. C'est la mise en œuvre directe
de `problème .docx` et `Solution .docx`. Les données sont chargées via
`dashboard/fixtures/initial_data.json`.

### 2. Prototype fonctionnel SIGAJ (`personnes` + `sigaj`)

Seule l'application **SIGAJ** dépasse le stade du diagnostic et implémente un
véritable flux métier :

- `personnes.FicheIndividu` : fiche individuelle unique ancrée sur le **NIN**
  (avec `ceni_id` en index de secours), conforme à la section « Identification »
  d'`instruction.txt`.
- `personnes.Institution` / `personnes.Personnel` : rattachement de chaque agent
  à une institution et à un **rôle** (Agent de terrain, OPJ, Magistrat du parquet,
  Magistrat du siège, Greffier, Administrateur), base du contrôle d'accès RBAC.
- `sigaj.Dossier` : dossier judiciaire identifié par `case_uuid` (UUID v4), reliant
  prévenu, parquet et juridiction — équivalent du `Case_UUID` décrit dans
  l'architecture cible.
- `sigaj.Mandat` et `sigaj.Jugement` : actes liés au dossier (mandat d'amener,
  d'arrêt provisoire, avis de recherche ; dispositif de jugement et statut de
  réhabilitation).
- `sigaj.JournalAudit` : journal d'audit immuable (lecture seule dans l'admin,
  création/modification/suppression non autorisées) enregistrant qui a agi, sur
  quel objet et quand.
- `personnes/decorators.role_required` : contrôle d'accès par rôle sur chaque vue,
  avec visibilité des dossiers restreinte selon le rôle (`sigaj/views.py:_dossiers_visibles`).

### Permissions OPJ — accès étendu mais informations personnelles cloisonnées

Conformément à `permission.pdf` (« l'OPJ a un accès étendu, il participe à la
construction du dossier »), les règles suivantes sont implémentées dans
`sigaj/permissions.py` :

- **Visibilité des faits** : un OPJ voit tous les dossiers de son institution
  (pas seulement les siens), y compris ceux ouverts par ses collègues —
  `sigaj/views.py:_dossiers_visibles`.
- **Modification** : un OPJ ne peut modifier que les dossiers qu'il a lui-même
  ouverts, et seulement tant qu'ils sont au statut « ouvert » (avant
  transmission au parquet) — `permissions.opj_peut_modifier_dossier`.
- **Informations personnelles du prévenu** (filiation, adresse, date/lieu de
  naissance) : visibles uniquement par l'OPJ créateur de la fiche ou du
  dossier concerné, ou par un OPJ explicitement autorisé via le bouton
  « Gérer les accès » (page `sigaj:dossier_gerer_acces`, champ
  `Dossier.autorisations_consultation`) — `permissions.opj_voit_infos_personnelles`.
  Les autres rôles (greffier, magistrat, administrateur) gardent un accès complet.
- **Rôle « Agent de terrain »** (`Personnel.ROLE_AGENT_TERRAIN`) : accès le plus
  restreint, conforme à `permission.pdf` (« voit si une personne fait l'objet
  d'un mandat, ne voit pas les antécédents familiaux »). Il n'a accès qu'à la
  page `sigaj:verification_mandat` — recherche par NIN, affichage du statut de
  mandat actif uniquement, sans aucune donnée personnelle.

## Écart entre la vision documentée et le code actuel

| Élément de la vision (docs) | État dans le code |
|---|---|
| Hub central d'interopérabilité / protocole X-Road entre Ministère, CSM, Administration pénitentiaire | **Absent.** Toutes les apps partagent une seule base SQLite via des ForeignKey Django — pas de nœud d'échange, pas de serveurs de sécurité distincts. |
| Modèles de données SIGM (`Magistrate_UUID`, `Career_Path`, `Disciplinary_Logs`…), SIGE (`Inmate_UUID`, `Sentence_Length`, `Release_Calculated`…), Casier (`Criminal_Record_ID`, `Rehabilitation_Date`, `Payment_Reference`…) | **Non implémentés.** Les apps `sigm`, `sige`, `casier` ne contiennent que les modèles `System`/`Weakness`/`SystemAnalysis` du tableau de bord ; leurs `views.py` sont des stubs vides. |
| Synchronisation Offline-First, jeton d'intégrité HMAC-SHA256, SQLCipher | **Absent.** Le projet tourne en mode mono-serveur classique, sans micro-serveur local ni synchroniseur. |
| Paiement Mobile Money / QR Code, extinction automatique des amendes | **Absent.** Aucun module fiscal/paiement n'est codé (pas de champs DGRK, vignette, amende de roulage). |
| Registre d'audit inaltérable de type chaîne de blocs | **Partiellement couvert.** `JournalAudit` empêche modification/suppression via l'admin Django, mais reste une table SQL classique (pas de hachage chaîné ni de signature cryptographique). |
| Biométrie | **Champ texte uniquement.** `FicheIndividu.code_biometrique` est un `CharField` vide par défaut, sans capture ni vérification réelle. |
| Fiche individuelle unique avec volets pénal/prison/fiscal | **Partiellement fait.** Le volet pénal existe (`Dossier`/`Mandat`/`Jugement` liés à `FicheIndividu`). Les volets prison et fiscal décrits dans `instruction.txt` n'ont pas de modèle correspondant. |
| RBAC par rôle (agent de terrain, OPJ, magistrat, admin) | **Implémenté** pour le périmètre SIGAJ via `Personnel.role` + `role_required`. |
| Dossier identifié par UUID, mandat consommé par incarcération, jugement déclenchant le casier | **Partiellement fait.** `case_uuid` existe et le flux Dossier → Mandat → Jugement fonctionne ; mais rien ne se propage automatiquement vers un Casier ou un SIGE séparés (puisqu'ils n'ont pas de modèles métier).

**En résumé** : le code livré correspond fidèlement à la partie « diagnostic des
faiblesses » des documents, et à une preuve de concept solide du flux SIGAJ
(dossier → mandat → jugement, RBAC, audit). Le volet « architecture fédérée
souveraine » (hub d'interopérabilité, offline-first, paiement dématérialisé,
biométrie, SIGM/SIGE/Casier fonctionnels) reste à construire — il s'agit de la
suite logique du projet, pas d'un bug.

## Installation

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Lancement du serveur

```bash
python manage.py migrate
python manage.py runserver
```

Le site est servi sur `http://127.0.0.1:8000/` :

- `/` — tableau de bord de diagnostic.
- `/sigaj/connexion/` — connexion au prototype SIGAJ.
- `/admin/` — interface d'administration Django.

> Si une requête locale renvoie `503 Forwarding failure`, c'est le proxy système
> (Privoxy) qui intercepte `127.0.0.1`, pas le serveur Django — contourner avec
> `curl --noproxy '*' ...` ou désactiver la variable `http_proxy` pour le terminal.

## Données de démonstration

Charger les données de diagnostic (faiblesses des 4 systèmes) :

```bash
python manage.py loaddata dashboard/fixtures/initial_data.json
```

Charger un jeu de données de démonstration pour le prototype SIGAJ (institution,
agents, fiches individuelles, dossiers) — commande idempotente :

```bash
python manage.py seed_sigaj_demo
```

Comptes créés (mot de passe commun : `demo1234`) :

| Utilisateur | Rôle |
|---|---|
| `opj1` | Officier de police judiciaire (créateur des dossiers de démo) |
| `opj2` | Officier de police judiciaire (même institution, pour tester le cloisonnement des infos personnelles) |
| `agent1` | Agent de terrain (accès restreint à la vérification rapide de mandat) |
| `magistrat1` | Magistrat du parquet |
| `juge1` | Magistrat du siège |
| `greffier1` | Greffier |

Tout superutilisateur Django (`createsuperuser`) reçoit automatiquement un profil
`Personnel` avec le rôle Administrateur (`personnes/signals.py`).

## Structure du dépôt

```
judiciary_solution/   Configuration du projet Django (settings, urls)
dashboard/            Tableau de bord de diagnostic (faiblesses, solutions)
personnes/            Identité, institutions, personnel, RBAC
sigaj/                Prototype fonctionnel : dossiers, mandats, jugements, audit
sigm/ sige/ casier/   Modules de diagnostic uniquement (pas de logique métier)
templates/            Gabarits HTML (dashboard + sigaj)
theme/                Application django-tailwind
static/               Assets statiques (logo, Lucide icons)
```

## Prochaines étapes suggérées

1. Donner à `sigm`, `sige` et `casier` de vrais modèles métier (cf. tableau
   ci-dessus) et les relier à `sigaj.Dossier` / `personnes.FicheIndividu` par
   clé étrangère, en suivant le principe de « saisie unique ».
2. Ajouter le volet fiscal/civique (`amendes_roulage_solde`, `vignette_vehicule`,
   `dgrk_impot_foncier`…) sur ou autour de `FicheIndividu`.
3. Introduire un module de paiement (génération de QR code, webhook Mobile
   Money) qui met à jour automatiquement le statut d'une amende.
4. Étudier une architecture multi-base ou multi-service avant de viser un
   déploiement multi-juridiction réel (le mode actuel suppose une base unique).
# sigaj_projet
