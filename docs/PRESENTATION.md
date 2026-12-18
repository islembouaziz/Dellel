# Dellel — présentation de soutenance

Durée cible : 10 minutes. Les blocs « À dire » sont des notes orales et ne doivent pas nécessairement apparaître dans les diapositives.

---

## 1. Dellel

### L’IA au service des commerçants locaux

- Transformer quelques mots en offre exploitable
- Français, arabe et derja tunisienne
- Contrôle automatique et validation humaine

**Durée : 30 secondes**

> **À dire :** Bonjour, je vais vous présenter Dellel, un assistant destiné aux petits commerçants tunisiens. Son objectif est de réduire le temps nécessaire pour structurer et rédiger une offre, sans jamais publier à la place du commerçant.

---

## 2. Problème et objectif

### Le problème

- Peu de temps pour rédiger trois versions d’une même publication
- Informations souvent incomplètes ou exprimées oralement
- Risque d’inventer un prix, une date ou une promesse
- Besoin d’un parcours simple pour un utilisateur non technique

### L’objectif

Produire rapidement un brouillon fiable, modifiable et traçable.

**Durée : 50 secondes**

> **À dire :** Le besoin n’est pas uniquement de générer du texte. Il faut comprendre une offre informelle, isoler les informations fiables, signaler ce qui manque et conserver le commerçant dans la boucle de décision.

---

## 3. Parcours du commerçant

1. Choisir une fiche commerce
2. Décrire l’offre en langage naturel
3. Recevoir une offre structurée
4. Relire les alertes et compléter les champs
5. Corriger les textes FR, AR et derja
6. Enregistrer puis valider
7. Retrouver l’offre dans l’historique

![Création](screenshots/01-create-offer.png)

**Durée : 1 minute**

> **À dire :** L’interface guide le commerçant en trois étapes : décrire, réviser et valider. Le contenu reste toujours un brouillon privé avant l’accord humain.

---

## 4. Révision et validation humaine

![Révision](screenshots/02-review-offer.png)

- Champs manquants visibles
- Alertes de fiabilité séparées du contenu
- Trois langues modifiables
- Bouton de validation bloqué si l’offre est incomplète
- Offre verrouillée après validation

**Durée : 1 minute**

> **À dire :** Cette étape est centrale. L’IA propose, mais elle ne décide pas. Le backend refuse la validation si les données obligatoires manquent et verrouille ensuite la version approuvée pour préserver sa traçabilité.

---

## 5. Architecture

~~~text
Expo / React Native
        |
        | API REST JSON
        v
FastAPI
  ├── Pydantic : validation du schéma
  ├── Python : résolution des dates
  ├── règles : garde-fous déterministes
  ├── Ollama : extraction + textes multilingues
  └── SQLAlchemy
        |
        v
      SQLite
~~~

**Durée : 1 minute**

> **À dire :** J’ai séparé l’interface, l’API, la logique métier et le service LLM. Cela permet de remplacer le modèle ou la base sans réécrire le parcours. SQLite est adapté au prototype, tandis que FastAPI fournit une API documentée et testable.

---

## 6. Fonctionnement de la partie IA

~~~text
Texte commerçant
      ↓
Extraction JSON contrainte par le schéma
      ↓
Validation Pydantic + une nouvelle tentative
      ↓
Résolution déterministe des dates en Python
      ↓
Génération FR / AR / derja
      ↓
Garde-fous + enregistrement comme brouillon
~~~

- Qwen2.5 3B Instruct Q4 via Ollama
- Température 0 pour l’extraction
- Prompts versionnés, actuellement v2.3
- Sorties JSON contraintes par les schémas

**Durée : 1 minute 20**

> **À dire :** Je ne demande pas au modèle de tout faire. Le LLM comprend le langage naturel et rédige. Pydantic valide la structure, et Python calcule les dates relatives de manière reproductible. Cette séparation réduit les hallucinations.

---

## 7. Garde-fous et traçabilité

### Garde-fous

- Aucun nombre généré ne doit être absent des sources
- Détection de superlatifs non prouvables
- Détection du faux « gratuit »
- Alertes pour les champs obligatoires absents

### Traçabilité

- Entrée originale
- Sortie brute du modèle
- Nom du modèle et version des prompts
- Temps de réponse
- Modifications et validation finale

**Durée : 1 minute**

> **À dire :** Les contrôles les plus importants sont déterministes, car ils doivent rester prévisibles même si le modèle change. Je conserve également la génération originale et le journal des corrections pour comparer ce que l’IA a proposé avec ce que le commerçant a validé.

---

## 8. Évaluation

- 20 demandes synthétiques
- 10 commerces fictifs
- Secteurs variés et cas incomplets
- Dates relatives et formulations trompeuses

### Mesures

- Précision des produits, prix, remises et dates
- Exactitude des champs manquants
- Valeurs numériques inventées
- Rappel des formulations trompeuses
- Temps moyen
- Énergie et coût estimés

**Durée : 1 minute**

> **À dire :** Le critère prioritaire est zéro valeur inventée, avant la vitesse. Le script génère un rapport Markdown et un rapport JSON détaillé afin que l’évaluation soit reproductible.

---

## 9. ?tat de validation

### ?valuation locale d?j? ex?cut?e

- Mod?le : Qwen2.5 3B Instruct Q4 avec Ollama
- 20 demandes synth?tiques et 10 commerces
- 92 % des champs structur?s correctement extraits (92/100)
- 90 % des champs manquants correctement identifi?s (18/20)
- 3/3 cas trompeurs d?tect?s, sur ce petit jeu de test
- 7/20 cas avec un r?sultat num?rique non justifi?
- Temps moyen : 3,92 secondes par offre

Le co?t ?lectrique est une estimation, pas une mesure au compteur. La qualit? de la derja doit encore ?tre ?valu?e par des locuteurs tunisiens.

**Dur?e : 50 secondes**

> **? dire :** J?ai ex?cut? les 20 cas avec le mod?le local. Les chiffres d?crivent uniquement ce petit jeu synth?tique : ils ne garantissent pas la qualit? en production. Le point ? am?liorer en priorit? est le r?sultat num?rique non justifi? observ? dans 7 cas. La derja doit aussi ?tre ?valu?e par des locuteurs.

---

## 10. Limites et perspectives

### Limites

- Derja à valider humainement
- Garde-fous non exhaustifs
- Pas encore d’authentification
- SQLite et Ollama local adaptés au prototype

### Prochaines étapes

- Comparer modèle local et API
- Ajouter authentification et comptes commerçants
- Publier vers le fil et la carte ByMap
- Tester la derja avec 2 ou 3 locuteurs
- Ajouter photo ou note vocale vers offre

### Conclusion

**Dellel accélère la création sans retirer la décision au commerçant.**

**Durée : 1 minute**

> **À dire :** La valeur du projet est l’équilibre entre automatisation et contrôle. Dellel produit un brouillon multilingue rapidement, mais la vérité commerciale et la publication restent sous responsabilité humaine.
