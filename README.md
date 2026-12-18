# Dellel — assistant d’offres pour commerçants

Dellel transforme quelques mots d’un commerçant en une offre structurée et en trois textes de publication : français, arabe et derja tunisienne. L’application met en évidence les informations manquantes et les formulations risquées, puis exige une validation humaine avant de considérer l’offre comme approuvée.

Projet réalisé pour le test PFE IA-02 de ByMap. Toutes les données de démonstration et d’évaluation sont synthétiques.

## Soutenance

- [Présentation de 10 minutes](docs/PRESENTATION.md)
- [Interactive technical presentation (English, 12 slides)](docs/PRESENTATION_TECHNIQUE.html)
- Vérification complète sur la machine Ollama : scripts/verify_ai.ps1



## Parcours

1. Le commerçant choisit ou crée sa fiche : nom, catégorie et ville.
2. Il décrit sa promotion en langage naturel.
3. Le backend extrait une offre validée par un schéma Pydantic.
4. Les dates relatives sont résolues en Python à partir d’une date de référence.
5. Le modèle prépare les versions française, arabe et derja.
6. Les garde-fous signalent les champs manquants, nombres inventés et formulations trompeuses.
7. Le commerçant corrige, enregistre et valide explicitement l’offre.
8. La génération originale et les modifications restent consultables dans l’historique.

## Captures d’écran

### Création d’une offre

![Création d’une offre](docs/screenshots/01-create-offer.png)

### Révision et validation humaine

![Révision d’une offre](docs/screenshots/02-review-offer.png)

### Historique

![Historique des offres](docs/screenshots/03-offer-history.png)

### Captures compl?mentaires

Les captures suivantes montrent les trois langues, le formulaire de cr?ation, la r?vision et plusieurs vues de l?historique.

<table>
  <tr>
    <td><a href="docs/screenshots/04-offer-french.png"><img src="docs/screenshots/04-offer-french.png" alt="Offre en fran?ais" width="360"></a></td>
    <td><a href="docs/screenshots/05-offer-arabic.png"><img src="docs/screenshots/05-offer-arabic.png" alt="Offre en arabe" width="360"></a></td>
    <td><a href="docs/screenshots/06-offer-derja.png"><img src="docs/screenshots/06-offer-derja.png" alt="Offre en derja tunisienne" width="360"></a></td>
  </tr>
  <tr>
    <td><a href="docs/screenshots/07-offer-review.png"><img src="docs/screenshots/07-offer-review.png" alt="R?vision des informations et alertes" width="360"></a></td>
    <td><a href="docs/screenshots/08-create-offer-form.png"><img src="docs/screenshots/08-create-offer-form.png" alt="Formulaire de cr?ation d?offre" width="360"></a></td>
    <td><a href="docs/screenshots/09-transliterated-input.png"><img src="docs/screenshots/09-transliterated-input.png" alt="Saisie en derja translitt?r?e" width="360"></a></td>
  </tr>
  <tr>
    <td><a href="docs/screenshots/10-offers-list-arabic.png"><img src="docs/screenshots/10-offers-list-arabic.png" alt="Liste des offres en interface arabe" width="360"></a></td>
    <td><a href="docs/screenshots/11-offers-list-clothing.png"><img src="docs/screenshots/11-offers-list-clothing.png" alt="Offres de v?tements dans l?historique" width="360"></a></td>
    <td><a href="docs/screenshots/12-offers-list-french.png"><img src="docs/screenshots/12-offers-list-french.png" alt="Liste des offres en interface fran?aise" width="360"></a></td>
  </tr>
</table>

## Architecture

~~~text
Application Expo / React Native
        |
        | API JSON
        v
Backend FastAPI
  ├── schémas Pydantic
  ├── résolution déterministe des dates
  ├── garde-fous déterministes
  ├── service LLM et prompts versionnés
  └── SQLAlchemy
        |
        v
      SQLite
~~~

Le résultat du modèle n’est enregistré qu’après validation du schéma et exécution des garde-fous. Une offre est d’abord créée avec le statut draft. Le passage au statut approved est refusé tant qu’un champ obligatoire manque.

## Organisation du dépôt

~~~text
frontend/                   Interface Expo responsive
backend/app/routes/         API commerces, offres et santé
backend/app/schemas/        Schémas d’entrée et de sortie
backend/app/services/       LLM, dates, garde-fous et logique métier
backend/app/models/         Modèle de données SQLAlchemy
backend/prompts/            Prompts versionnés
backend/tests/              Tests du cycle de vie de l’offre
backend/scripts/evaluate.py Évaluation reproductible
evaluation/test_cases.json  20 cas, 10 commerces synthétiques
docs/screenshots/           Captures du parcours
~~~

## Choix du modèle

La configuration de référence utilise Qwen2.5 3B Instruct quantifié en Q4 avec Ollama. Ce choix vise un compromis entre :

- exécution locale et confidentialité des brouillons commerciaux ;
- compatibilité avec une carte graphique disposant d’environ 4 Go de VRAM ;
- sortie JSON contrainte par le schéma ;
- bonne couverture du français et de l’arabe ;
- coût d’inférence sans API payante.

Le contexte est limité à 2 048 jetons et les appels d’extraction utilisent une température nulle pour réduire la variabilité. Une seule nouvelle tentative est autorisée lorsque le JSON ne respecte pas le schéma. Le nom du modèle peut être remplacé avec la variable BYMAP_OLLAMA_MODEL.


### Backend

Prérequis : Python 3.10 ou plus récent.

~~~powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item ..\.env.example .env
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
~~~

Documentation de l’API : http://localhost:8000/docs

### Modèle local

Ollama est nécessaire uniquement sur la machine qui exécute la génération. Il n’est pas requis pour consulter ou compiler l’interface.

~~~powershell
ollama pull qwen2.5:3b-instruct-q4_K_M
ollama list
~~~

Aucun modèle Ollama n’est inclus dans le dépôt.

### Frontend

Prérequis : Node.js 20 ou plus récent.

~~~powershell
cd frontend
npm ci
npm run web
~~~

L’interface est ensuite disponible sur l’adresse indiquée par Expo, généralement http://localhost:8081.

Pour un appareil physique, définir EXPO_PUBLIC_API_URL avec l’adresse réseau du backend.

## Configuration

Les valeurs configurables sont documentées dans .env.example :

- BYMAP_DATABASE_URL : connexion SQLite ou autre base SQLAlchemy ;
- BYMAP_OLLAMA_MODEL : modèle Ollama ;
- BYMAP_NUM_CTX : taille du contexte ;
- BYMAP_NUM_THREAD : nombre de threads ;
- BYMAP_KEEP_ALIVE : durée de maintien du modèle en mémoire ;
- BYMAP_REF_DATE : date reproductible pour les expressions relatives ;
- EXPO_PUBLIC_API_URL : adresse du backend pour Expo.

Aucune clé, aucun mot de passe et aucune donnée personnelle ne doivent être ajoutés au dépôt.

## Tests

Les tests backend utilisent une base SQLite en mémoire et simulent les réponses d’Ollama. Ils ne téléchargent ni ne lancent de modèle.

~~~powershell
cd backend
pytest
~~~

Vérification TypeScript :

~~~powershell
cd frontend
npm run typecheck
~~~

## Évaluation

Le jeu evaluation/test_cases.json contient 20 demandes synthétiques réparties sur 10 commerces : restauration, café, mode, boulangerie, librairie, épicerie, beauté, électronique, sport et décoration.

Le script mesure :

- la précision des produits, prix, remises et dates extraits ;
- la correspondance des champs manquants ;
- le nombre d’offres contenant une valeur numérique inventée ;
- le rappel des formulations trompeuses ;
- le temps de réponse moyen ;
- l’énergie et le coût estimés par offre et pour 20 offres mensuelles.

Sur la machine équipée d’Ollama :

~~~powershell
cd backend
python scripts/evaluate.py --dataset ..\evaluation\test_cases.json
~~~

Le script génère automatiquement :

- evaluation/results.md : tableau lisible à intégrer au rendu ;
- evaluation/results.json : détail de chaque cas.

Les hypothèses par défaut sont 65 W et 0,414 TND/kWh. Elles peuvent être remplacées :

~~~powershell
python scripts/evaluate.py --power-watts 80 --electricity-price-tnd-kwh 0.414
~~~

État actuel des mesures : [evaluation/results.md](evaluation/results.md). Les valeurs réelles doivent être produites sur la machine qui dispose du modèle ; aucun résultat n’est inventé dans ce dépôt.

### Resultats mesures (2026-12-18)

| Mesure | Resultat |
|---|---:|
| Cas synthetiques executes | 20/20 (10 commerces) |
| Champs extraits correctement | 92/100 (92.0 %) |
| Champs manquants identifies correctement | 18/20 (90.0 %) |
| Rappel des formulations trompeuses | 3/3 (100 %) |
| Offres avec au moins un nombre non justifie detecte | 7/20 |
| Temps moyen extraction + generation | 3.92 s/offre |
| Energie estimee | 0.0708 Wh/offre |
| Cout electrique estime | 0.000029 TND/offre; 0.000586 TND pour 20 offres/mois |

Run with Qwen2.5 3B Instruct Q4 through Ollama on the local GPU. Cost is an estimate using 65 W and 0.414 TND/kWh, not a wall-power measurement. The 7 numeric alerts are a known weakness and require case-by-case review; the score is not evidence that outputs are ready to publish without human approval. Full per-case results are in [evaluation/results.json](evaluation/results.json).

## Analytics des corrections et des règles

Les métriques agrégées sont accessibles en lecture via `GET /analytics/corrections` et `GET /analytics/rules`. Les réponses n'incluent pas les noms des commerces ni l'identité des réviseurs ; elles utilisent les identifiants numériques existants.

Le taux de correction est défini comme le nombre de générations distinctes ayant une correction validée, divisé par le nombre total de générations, par langue et dimension demandée. Une correction n'est enregistrée qu'après l'action explicite de validation et si le texte diffère de la génération. Les sauvegardes ordinaires ne sont pas comptées. Pour le découpage Derja, l'écriture est détectée depuis le texte généré.

Le taux de succès des règles rapporte les substitutions conservées ou annulées aux correspondances consignées ; le taux d'annulation rapporte les annulations aux substitutions non ignorées pour fait protégé. Les réponses indiquent les motifs d'annulation et les seuils globaux/commerce. La file affiche les candidates sous le seuil ; leur approbation reste bloquée par le backend.

L'évaluateur peut répéter les cas avec une graine fixe et afficher moyenne/dispersion (`--repeats 3 --seed 42`). Pour comparer les règles de façon appariée, utilisez `--paired-rule-application` : le jeu et la graine restent les mêmes pour OFF et ON. Un abort Ollama « token repeat limit reached » est réessayé une fois par défaut (configurable de 0 à 2 avec `--token-repeat-retries`) ; après épuisement, l'évaluateur indique clairement que le cas a été ignoré.

Les règles de formulation approuvées restent désactivées par défaut. Pour activer leur application après la génération, définissez `BYMAP_RULE_APPLICATION_ENABLED=true`. Configurez aussi `BYMAP_RULE_ADMIN_TOKEN` avec un secret privé pour autoriser les actions approuver, rejeter et désactiver via l’en-tête `X-ByMap-Admin-Token`. Sans cette variable, les écritures de revue sont refusées ; la liste des candidates reste accessible. Ce jeton partagé protège uniquement ces actions, sans créer un système complet d’authentification.

## Limites connues

- La qualité de la derja dépend fortement du modèle et doit être relue par un locuteur.
- Les garde-fous détectent surtout des motifs déterministes et des nombres absents ; ils ne prouvent pas la véracité commerciale d’une offre.
- Les expressions de date prises en charge sont limitées à aujourd’hui, demain, après-demain, ce week-end, cette semaine et la semaine prochaine.
- SQLite convient au prototype, pas à une exploitation multi-utilisateur importante.
- Il n’existe pas encore d’authentification ni de publication directe vers le fil ByMap.
- Les coûts énergétiques sont des estimations ; une mesure matérielle est préférable.
- Une validation humaine reste obligatoire même lorsqu’aucune alerte n’est détectée.

## Usage de l’IA

Un assistant d’IA, OpenAI Codex, a été utilisé pour aider à analyser le sujet, concevoir et implémenter l’interface Dellel, compléter le jeu d’évaluation, améliorer le script de mesure et structurer cette documentation. Les choix fonctionnels, le code livré et les résultats d’évaluation restent à vérifier et à expliquer par le candidat. Aucun résultat d’évaluation ni aucune donnée réelle n’a été fabriqué par l’assistant.

## Données et secrets

Le jeu d’évaluation utilise uniquement des commerces et des offres fictifs. Les secrets éventuels doivent rester dans un fichier .env local ; seul .env.example est destiné au dépôt.
