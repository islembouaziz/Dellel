# Dellel — assistant d'offres multilingues pour commerçants tunisiens
 
Dellel transforme quelques mots écrits par un commerçant (français, arabe, derja en lettres arabes ou latines, ou un mélange) en une **offre structurée** et en **trois textes de publication** : français, arabe standard et derja tunisienne.
 
Le principe directeur du projet : **le modèle rédige, mais il ne décide jamais des faits commerciaux**. Produits, prix, remises, quantités et dates sont extraits avec leur preuve dans le texte d'origine, vérifiés, puis contrôlés dans chaque langue. Rien n'est approuvé sans validation humaine.
 
Projet réalisé pour le test PFE IA-02 de ByMap. Toutes les données de démonstration et d'évaluation sont synthétiques.
 
## Sommaire
 
1. [Fonctionnalités](#fonctionnalités)
2. [Soutenance et documents](#soutenance-et-documents)
3. [Architecture](#architecture)
4. [Pipeline de génération](#pipeline-de-génération)
5. [Fiabilité : comment on évite les fausses informations](#fiabilité--comment-on-évite-les-fausses-informations)
6. [Vocabulaire multilingue](#vocabulaire-multilingue)
7. [Corrections et apprentissage](#corrections-et-apprentissage)
8. [Installation](#installation)
9. [Configuration](#configuration)
10. [API](#api)
11. [Tests](#tests)
12. [Évaluation](#évaluation)
13. [Limites connues et travaux restants](#limites-connues-et-travaux-restants)
14. [Organisation du dépôt](#organisation-du-dépôt)
15. [Usage de l'IA](#usage-de-lia)
16. [Données et secrets](#données-et-secrets)
 
## Fonctionnalités
 
| Domaine | Ce que fait l'application |
|---|---|
| **Extraction** | Produits, prix, mécanique promotionnelle, conditions et période, chacun avec sa preuve (`source_span`) et un statut `known`, `unknown` ou `ambiguous`. |
| **Dates** | Résolution déterministe en Python (aujourd'hui, demain, week-end, semaine prochaine, jours de la semaine…). Une expression ambiguë ou inconnue reste **non résolue** au lieu d'être devinée. |
| **Génération** | Trois versions (FR, AR, derja) produites à partir des seuls faits extraits. Les offres passées ne sont jamais injectées dans le prompt. |
| **Garde-fous** | Contrôles déterministes (nombres non justifiés, superlatifs, champs manquants) et validation sémantique par le modèle. Une validation échouée ou indisponible bloque l'approbation. |
| **Vocabulaire** | Glossaire central : commun + catégorie + promotions. Seules les entrées pertinentes sont envoyées au modèle. |
| **Édition** | Éditeur par mots : toucher un mot pour le remplacer, le supprimer, insérer un mot avant ou après, ou le déplacer. Mode texte libre en secours. Écriture de droite à gauche gérée selon la langue et l'alphabet. |
| **Corrections** | Chaque correction validée est conservée par langue avec son diff, puis classée `safe`, `changed` ou `uncertain` selon qu'elle préserve les faits. |
| **Apprentissage** | Extraction hors ligne de règles de formulation candidates, revue humaine, application après génération (désactivée par défaut). |
| **Analytics** | Taux de correction, règles candidates, taux d'application et d'annulation des règles. |
| **Évaluation** | Script reproductible : exactitude d'extraction, faits omis, mécaniques modifiées, fidélité des dates, répétitions à graine fixe. |
 
## Soutenance et documents
 
- [Présentation de 10 minutes](docs/PRESENTATION.md)
- [Présentation technique interactive (anglais, 12 diapositives)](docs/PRESENTATION_TECHNIQUE.html)
- Vérification complète sur la machine Ollama : `scripts/verify_ai.ps1`
- Documentation du vocabulaire : `backend/data/vocabulary/README.md`
- Rapport de migration du vocabulaire : `backend/data/vocabulary/migration_report.json`
- Comparaison avant/après vocabulaire : `evaluation/vocabulary_comparison.md`
 
## Architecture
 
```text
Application Expo / React Native (web et mobile)
        │  API JSON
        ▼
Backend FastAPI
  ├── schémas Pydantic (registre de faits avec preuves)
  ├── résolution déterministe des dates
  ├── chargeur de vocabulaire (commun / catégorie / promotions)
  ├── service LLM + prompts versionnés  ──►  Ollama (modèle local)
  ├── garde-fous déterministes + validation sémantique
  ├── corrections, extraction de règles, application de règles
  ├── analytics
  └── SQLAlchemy
        │
        ▼
      SQLite
```
 
Tout fonctionne en local : aucun appel à une API payante, et les brouillons commerciaux ne quittent pas la machine.
 
## Pipeline de génération
 
```text
Texte du commerçant + commerce + date de référence
        │
        ▼
Extraction par le modèle  →  registre de faits (valeur + preuve + statut)
        │
        ▼
Ancrage : toute valeur sans preuve exacte dans le texte devient "inconnue"
        │
        ▼
Résolution des dates (résolue / non résolue, avec alternatives si ambigu)
        │
        ▼
Chargement du vocabulaire pertinent (commun + catégorie + promotions)
        │
        ▼
Génération FR / AR / derja à partir des faits immuables uniquement
        │
        ▼
[Optionnel] Application des règles de formulation approuvées
        │
        ▼
Garde-fous déterministes + validation sémantique
        │
        ▼
Enregistrement en brouillon  →  correction humaine  →  approbation
```
 
Une offre est toujours créée au statut `draft`. L'approbation est refusée tant qu'un champ obligatoire manque, ou tant que la dernière validation n'a pas réussi.
 
## Fiabilité : comment on évite les fausses informations
 
Les petits modèles locaux inventent facilement : prix déplacés, promotions fabriquées, dates perdues. Dellel ne s'appuie donc pas sur la seule consigne « n'invente rien » :
 
1. **Registre de faits.** Chaque fait cite un passage exact du texte du commerçant. Sans preuve, la valeur est ramenée à `unknown` ; le système ne la devine pas.
2. **Les faits sont la seule source.** Le prompt de génération ne reçoit que les faits immuables, plus un vocabulaire filtré. Les anciennes offres et les expressions de date brutes ne sont pas envoyées.
3. **Dates explicites.** Une expression non reconnue ou ambiguë (par exemple un mot qui peut désigner le vendredi ou la semaine) est signalée au commerçant au lieu d'être transformée en période.
4. **Validation avant approbation.** Les contrôles déterministes et la validation sémantique alimentent le statut de l'offre. Une validation incertaine ou en erreur n'est jamais présentée comme « sans alerte ».
5. **Corrections tracées.** Une correction qui modifie un prix, une quantité ou une date est enregistrée mais exclue de l'apprentissage.
6. **Revue humaine obligatoire.** Même sans alerte, l'application ne prétend pas qu'un texte est vrai : elle demande une validation explicite.
 
## Vocabulaire multilingue
 
Le vocabulaire est organisé en trois niveaux dans `backend/data/vocabulary/` :
 
| Niveau | Contenu |
|---|---|
| `common.json` | Expressions partagées par toutes les catégories (derja courante, tailles, adjectifs, temps). |
| `categories/*.json` | Termes propres à chaque catégorie : restauration, café, boulangerie, épicerie, mode, chaussures, beauté, pharmacie, maison, électronique, librairie, services, sport, autre. |
| `promotions.json` | Expressions promotionnelles réutilisables : pourcentage, offert, prix fixe, livraison, achat minimum. |
 
Principes :
 
- Le chargeur (`vocabulary_loader.py`) ne charge que commun + catégorie du commerce + promotions, puis ne garde que les entrées présentes dans l'offre.
- Les expressions longues sont prioritaires sur les mots isolés : une expression comme « mini robe » reste dans son contexte vestimentaire.
- Les alias en conflit sont signalés et non fusionnés ; aucune traduction ambiguë n'est choisie en silence.
- Les entrées migrées de l'ancien système sont marquées `legacy_unreviewed` ; les nouvelles entrées incertaines sont marquées « à réviser ». Elles ne servent pas de traduction certaine.
- Une source unique côté backend : l'ancien glossaire de mode du frontend n'est plus utilisé dans le parcours actif.
- Aucun remplacement de texte aveugle (par sous-chaîne).
 
Les anciens fichiers JSON sont conservés pour la traçabilité. La migration est décrite dans `migration_report.json`.
 
## Corrections et apprentissage
 
L'apprentissage ne réentraîne aucun modèle. Il suit trois niveaux :
 
1. **Stockage.** Chaque correction validée est conservée par langue, avec le texte original et corrigé, les jetons, le diff, la catégorie, le commerce et un statut de préservation des faits (`safe`, `changed`, `uncertain`). Le bouton « Valider la correction » est le seul à créer un enregistrement ; une simple sauvegarde n'en crée pas.
2. **Règles candidates.** Un script hors ligne (`python -m scripts.extract_rules`) extrait des remplacements de formulation à partir des seules corrections `safe`. Les langues et les alphabets de la derja (arabe / latin) restent séparés. Une règle de commerce demande un nombre minimum d'occurrences ; une règle globale demande en plus plusieurs commerces distincts. Les contradictions bloquent l'approbation.
3. **Application.** Les règles approuvées s'appliquent **après** la génération, par correspondance de jetons et de contexte, jamais dans le prompt. Les passages protégés (nombres, dates, prix, produits) ne sont pas modifiés. Si une règle introduit une alerte ou change un fait, la modification est annulée et journalisée.
 
Cette application est **désactivée par défaut** (`BYMAP_RULE_APPLICATION_ENABLED=false`) : elle n'a pas encore été validée sur de vraies règles approuvées.
 
Les actions approuver, rejeter et désactiver une règle exigent l'en-tête `X-ByMap-Admin-Token` (variable `BYMAP_RULE_ADMIN_TOKEN`). Ce jeton partagé n'est pas un système d'authentification complet.
 
## Installation
 
### Backend
 
Prérequis : Python 3.10 ou plus récent.
 
```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item ..\.env.example .env
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```
 
La racine `/` renvoie 404 : c'est normal. Utiliser `http://localhost:8000/docs` (documentation de l'API) et `http://localhost:8000/health` (état d'Ollama et du modèle).
 
### Modèle local
 
Ollama n'est nécessaire que sur la machine qui exécute la génération. Si le port 11434 est déjà utilisé, Ollama tourne déjà : vérifier avec `ollama list`.
 
```powershell
ollama pull qwen2.5:3b-instruct-q4_K_M
ollama list
```
 
Un modèle plus grand peut être essayé sans modifier le code :
 
```powershell
ollama pull qwen2.5:7b-instruct-q4_K_M
$env:BYMAP_OLLAMA_MODEL = "qwen2.5:7b-instruct-q4_K_M"
```
 
Le 7B demande davantage de mémoire et allonge nettement les temps de réponse sur CPU ; le comparer avec le 3B sur le même jeu de cas avant de l'adopter. Aucun modèle n'est inclus dans le dépôt.
 
### Frontend
 
Prérequis : Node.js 20 ou plus récent.
 
```powershell
cd frontend
npm ci
npm run web
```
 
L'interface est disponible sur l'adresse indiquée par Expo, généralement `http://localhost:8081`. Pour un appareil physique, définir `EXPO_PUBLIC_API_URL` avec l'adresse réseau du backend.
 
## Configuration
 
Les valeurs sont documentées dans `.env.example`.
 
| Variable | Rôle | Défaut |
|---|---|---|
| `BYMAP_DATABASE_URL` | Base SQLAlchemy | SQLite du projet |
| `BYMAP_OLLAMA_MODEL` | Modèle Ollama | `qwen2.5:3b-instruct-q4_K_M` |
| `BYMAP_NUM_CTX` | Taille du contexte | `4096` |
| `BYMAP_NUM_THREAD` | Nombre de threads | `8` |
| `BYMAP_KEEP_ALIVE` | Durée de maintien du modèle en mémoire | `10m` |
| `BYMAP_OLLAMA_SEED` | Graine pour des résultats reproductibles | `42` |
| `BYMAP_REF_DATE` | Date de référence fixe pour les dates relatives | date du jour |
| `BYMAP_RULE_APPLICATION_ENABLED` | Applique les règles approuvées après génération | `false` |
| `BYMAP_RULE_ADMIN_TOKEN` | Jeton pour approuver, rejeter, désactiver une règle | non défini (écritures refusées) |
| `EXPO_PUBLIC_API_URL` | Adresse du backend pour Expo | locale |
 
Les seuils d'extraction des règles sont documentés dans `backend/app/services/rule_learning.py` et peuvent être remplacés par variables d'environnement.
 
## API
 
| Route | Rôle |
|---|---|
| `GET /health` | État d'Ollama et du modèle configuré |
| `POST /commerces`, `GET /commerces` | Créer et lister les commerces |
| `POST /offers/generate` | Extraire et générer une offre (brouillon). Répond 503 avec un message clair si le modèle se bloque après plusieurs tentatives |
| `GET /offers`, `GET /offers/{id}` | Lister et consulter les offres |
| `PUT /offers/{id}` | Modifier l'offre et ses textes ; `correction_submission: true` enregistre une correction |
| `PUT /offers/{id}/approve` | Approuver (refusé si champs manquants ou validation non réussie) |
| `DELETE /offers/{id}` | Supprimer une offre |
| `GET /offers/{id}/corrections` | Historique des corrections d'une offre |
| `GET /offers/feedback/export` | Export JSONL des corrections approuvées |
| `GET /analytics/corrections`, `GET /analytics/rules` | Métriques agrégées en lecture seule |
| routes de `rules.py` | Lister les règles candidates ; approuver, rejeter, désactiver (jeton requis) |
 
Les réponses d'analytics n'incluent ni noms de commerces ni identité de réviseurs.
 
## Tests
 
Les tests backend utilisent une base SQLite en mémoire et simulent Ollama : ils ne lancent aucun modèle. Ils couvrent le cycle de vie des offres, les dates, le vocabulaire, les corrections, l'extraction et l'application des règles, les analytics, les nouvelles tentatives en cas de blocage du modèle et les métriques d'évaluation.
 
```powershell
cd backend
python -m pytest -p no:cacheprovider -p no:tmpdir
```
 
Un fichier `pytest.ini` à la racine permet aussi de lancer les tests depuis la racine du dépôt.
 
Frontend :
 
```powershell
cd frontend
npm run typecheck
npm run test:unit
```
 
## Évaluation
 
Le jeu `evaluation/test_cases.json` contient 20 demandes synthétiques sur 10 commerces (restauration, café, mode, boulangerie, librairie, épicerie, beauté, électronique, sport, décoration). Des cas multilingues complémentaires (arabe, derja en lettres latines, mélange de langues) sont dans `evaluation/`.
 
```powershell
cd backend
python -m scripts.evaluate --dataset ..\evaluation\test_cases.json
```
 
Options utiles : `--repeats 3 --seed 42` (moyenne et dispersion), `--paired-rule-application` (comparaison appariée règles désactivées / activées), `--token-repeat-retries` (nouvelles tentatives sur le blocage « token repeat limit reached »), `--power-watts` et `--electricity-price-tnd-kwh` (estimation énergétique). Les résultats sont écrits dans `evaluation/results.md` et `evaluation/results.json`.
 
### Résultats mesurés
 
Modèle : Qwen2.5 3B Instruct Q4 via Ollama, 20 cas synthétiques, graine 42.
 
| Mesure | Mesure initiale (18/12/2026, avant la couche de fiabilité) | Mesure récente (avec validation sémantique) |
|---|---:|---:|
| Champs extraits correctement | 92,0 % | 91,6 % |
| Champs manquants identifiés | 90,0 % | 60,0 % |
| Rappel des formulations trompeuses | 100 % | 100 % |
| Offres avec un nombre non justifié | 7 / 20 | 11 / 20 |
| Faits omis (total) | non mesuré | 60 |
| Mécaniques modifiées (total) | non mesuré | 9 |
| Fidélité des dates | non mesuré | 47,4 % |
| Temps moyen par offre | 3,9 s | 16,4 s |
 
Lecture honnête de ces chiffres :
 
- Les deux colonnes ne sont pas strictement comparables : les métriques de faits omis, de mécaniques et de dates sont plus exigeantes et plus récentes, et la validation sémantique ajoute un appel au modèle (d'où le temps plus long).
- Les variations d'un passage à l'autre sont dues à l'échantillonnage du modèle, même avec une graine fixe. Les comparaisons doivent utiliser des répétitions appariées.
- La **cohérence entre langues** est actuellement mesurée à 0 % : cette métrique dépend d'un juge de 3 milliards de paramètres peu fiable, elle est donc à vérifier avant d'être citée.
- La fidélité des dates (47 % puis 60 % sur un petit jeu multilingue) est le principal point faible. Le résolveur a été étendu aux jours de la semaine depuis ces mesures ; **une nouvelle évaluation est à refaire**.
- Les coûts énergétiques (65 W, 0,414 TND/kWh) sont des estimations d'inférence, pas une mesure sur secteur.
 
Les résultats complets figurent dans `evaluation/results.json` et `evaluation/phase5_multilingual_results.md`.
 
## Limites connues et travaux restants
 
### Limites actuelles
 
- **Qualité de la derja.** Elle dépend fortement du modèle (le 3B est limité) et doit être relue par un locuteur. Les entrées de vocabulaire migrées sont non relues.
- **Mécanique « N articles pour un prix ».** Une phrase comme « 3 robes à 50 DT » est un prix de lot ; le schéma d'origine n'avait que prix unitaire et remise, ce qui pousse le modèle à inventer une offre « achetez-en 2, le 3ᵉ offert ». Voir les travaux restants.
- **Dates ambiguës.** Un mot comme « jom3a » peut désigner le vendredi ou la semaine ; l'application le signale au lieu de choisir. Les expressions non listées restent non résolues.
- **Validation sémantique.** Elle repose sur un modèle local, donc incomplète et parfois incohérente. Ses résultats déclenchent une revue, jamais une règle d'apprentissage automatique.
- **Application des règles.** Désactivée par défaut et non testée sur de vraies règles approuvées.
- **Authentification.** Aucun système d'identité ; un simple jeton protège la revue des règles, et les identifiants de commerce ne sont pas vérifiés.
- **Éditeur par mots.** Le réordonnancement se fait par boutons « déplacer », pas par glisser-déposer. Seuls les utilitaires de jetons ont des tests frontend ; il n'y a pas de tests de composants.
- **Stockage.** SQLite convient à un prototype, pas à un usage multi-utilisateur important.
- **Publication.** Pas encore de publication directe vers le fil ByMap.
- **Une relecture humaine reste obligatoire**, même quand aucune alerte n'est détectée.
 
### Feuille de route
 
Par ordre de priorité :
 
- [ ] Type de mécanique `bundle_price` (quantité + prix total) dans le registre de faits et les prompts.
- [ ] Contrôle déterministe de présence : chaque prix, quantité et date de l'offre doit apparaître dans chaque langue ; devise inattendue et période inventée signalées.
- [ ] Intégrer ces constats aux alertes et bloquer l'approbation sur les alertes de gravité élevée.
- [ ] Statut « À vérifier » au lieu de « Prêt à publier » tant qu'une alerte grave, un champ manquant ou une validation non réussie subsiste.
- [ ] Faire échouer proprement la détection de formulations trompeuses (aujourd'hui, une erreur de ce contrôle retourne une liste vide).
- [ ] Relancer l'évaluation après l'extension du résolveur de dates et documenter l'écart.
- [ ] Revoir la métrique de cohérence entre langues.
- [ ] Faire relire le vocabulaire `legacy_unreviewed` et les alias en conflit par un locuteur.
- [ ] Comparer les modèles 3B et 7B sur le même jeu (qualité, temps, mémoire).
- [ ] Tester l'application des règles avec de vraies règles approuvées avant de l'activer.
- [ ] Authentification et rôles, puis base de données multi-utilisateur.
 
## Organisation du dépôt
 
```text
frontend/                      Interface Expo responsive (écrans, composants, i18n)
  components/OfferDetail.tsx   Révision, éditeur, validation de correction
  components/TokenEditor.tsx   Éditeur de texte par mots
  services/                    Client API, types, utilitaires de diff et de jetons
backend/app/routes/            Santé, commerces, offres, règles, analytics
backend/app/schemas/           Registre de faits, offres, alertes, règles
backend/app/services/          LLM, dates, vocabulaire, garde-fous, corrections,
                               apprentissage et application de règles, analytics
backend/app/models/            Modèle de données SQLAlchemy
backend/prompts/               Prompts versionnés (extraction, génération, validation)
backend/data/vocabulary/       Vocabulaire commun, par catégorie et promotions
backend/data/                  Dates relatives et anciens glossaires (conservés)
backend/scripts/               evaluate.py, extract_rules.py, migrate_vocabulary.py
backend/tests/                 Tests automatisés
evaluation/                    Jeux de cas et résultats
docs/                          Présentations et captures d'écran
scripts/verify_ai.ps1          Vérification complète sous Windows
```
 
## Captures d'écran
 
À mettre à jour avec l'éditeur par mots et le statut « À vérifier ».
 
### Création d'une offre
 
![Création d'une offre](docs/screenshots/01-create-offer.png)
 
### Révision et validation humaine
 
![Révision d'une offre](docs/screenshots/02-review-offer.png)
 
### Historique
 
![Historique des offres](docs/screenshots/03-offer-history.png)
 
### Captures complémentaires
 
Les trois langues, le formulaire de création, la révision et plusieurs vues de l'historique.
 
<table>
  <tr>
    <td><a href="docs/screenshots/04-offer-french.png"><img src="docs/screenshots/04-offer-french.png" alt="Offre en français" width="360"></a></td>
    <td><a href="docs/screenshots/05-offer-arabic.png"><img src="docs/screenshots/05-offer-arabic.png" alt="Offre en arabe" width="360"></a></td>
    <td><a href="docs/screenshots/06-offer-derja.png"><img src="docs/screenshots/06-offer-derja.png" alt="Offre en derja tunisienne" width="360"></a></td>
  </tr>
  <tr>
    <td><a href="docs/screenshots/07-offer-review.png"><img src="docs/screenshots/07-offer-review.png" alt="Révision des informations et alertes" width="360"></a></td>
    <td><a href="docs/screenshots/08-create-offer-form.png"><img src="docs/screenshots/08-create-offer-form.png" alt="Formulaire de création d'offre" width="360"></a></td>
    <td><a href="docs/screenshots/09-transliterated-input.png"><img src="docs/screenshots/09-transliterated-input.png" alt="Saisie en derja translittérée" width="360"></a></td>
  </tr>
  <tr>
    <td><a href="docs/screenshots/10-offers-list-arabic.png"><img src="docs/screenshots/10-offers-list-arabic.png" alt="Liste des offres en interface arabe" width="360"></a></td>
    <td><a href="docs/screenshots/11-offers-list-clothing.png"><img src="docs/screenshots/11-offers-list-clothing.png" alt="Offres de vêtements dans l'historique" width="360"></a></td>
    <td><a href="docs/screenshots/12-offers-list-french.png"><img src="docs/screenshots/12-offers-list-french.png" alt="Liste des offres en interface française" width="360"></a></td>
  </tr>
</table>
 
## Usage de l'IA
 
Des assistants d'IA ont été utilisés pour analyser le sujet, concevoir et implémenter l'application, auditer sa fiabilité, rédiger des prompts et structurer cette documentation (OpenAI Codex pour l'implémentation dans l'éditeur, Claude pour la revue de conception et la planification). Les choix fonctionnels, le code livré et les résultats d'évaluation restent à vérifier et à expliquer par le candidat. Aucun résultat d'évaluation ni aucune donnée réelle n'a été fabriqué par un assistant.
 
## Données et secrets
 
Le jeu d'évaluation utilise uniquement des commerces et des offres fictifs. Les secrets (jeton d'administration, URL de base de données) doivent rester dans un fichier `.env` local ; seul `.env.example` est destiné au dépôt. Aucune clé, aucun mot de passe et aucune donnée personnelle ne doivent être ajoutés au dépôt.
 