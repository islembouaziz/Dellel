# Questions d’entretien — Dellel

## La réponse essentielle

### « Est-ce que la partie IA fonctionne ? »

> Le pipeline IA est implémenté de bout en bout : appel Ollama, sortie JSON contrainte, validation Pydantic, retry, génération en trois langues, garde-fous et persistance. Le cycle complet est testé avec des réponses Ollama simulées. En revanche, je ne prétends pas que la qualité réelle est prouvée avant d’avoir exécuté les 20 cas sur la machine qui contient le modèle ; cette exécution produira les chiffres finaux de précision, hallucination et latence.

Cette réponse est honnête et techniquement solide. Après une évaluation réelle réussie, ajouter : « J’ai obtenu X % de précision et Y valeur inventée, avec Z secondes en moyenne. »

## Questions probables

### 1. Pourquoi avoir choisi un modèle local ?

Le local protège les brouillons commerciaux, évite un coût par requête et fonctionne sans clé d’API. Qwen2.5 3B Q4 reste assez petit pour une machine modeste. La contrepartie est une qualité linguistique et une vitesse potentiellement inférieures à une grande API.

### 2. Pourquoi Qwen2.5 3B ?

Il offre un compromis entre taille, capacité multilingue et sortie structurée. La quantification Q4 réduit la mémoire nécessaire. Ce choix doit être confirmé par l’évaluation et peut être remplacé grâce à la variable de configuration du modèle.

### 3. Comment empêchez-vous les hallucinations ?

Je combine plusieurs niveaux : consignes explicites dans les prompts, schéma JSON imposé par Ollama, validation Pydantic, température nulle pour l’extraction, calcul des dates en Python, contrôle des nombres générés et validation humaine obligatoire. Aucun mécanisme n’élimine totalement les hallucinations, d’où la révision finale.

### 4. Pourquoi ne pas laisser le LLM calculer « ce week-end » ?

Un calcul Python est déterministe, testable et reproductible. Le modèle se contente d’extraire l’expression relative. La date de référence permet de reproduire exactement un résultat pendant les tests.

### 5. Que se passe-t-il si le JSON est invalide ?

La sortie est validée par Pydantic. Le service effectue une nouvelle tentative. Si elle échoue encore, l’API retourne une erreur contrôlée et aucune offre invalide n’est enregistrée.

### 6. Pourquoi garder des garde-fous déterministes ?

Une règle sur les nombres ou un superlatif doit donner le même résultat à chaque exécution. Les règles sont rapides, explicables et indépendantes du modèle. Un contrôle LLM complémentaire existe pour les formulations plus subtiles.

### 7. Pourquoi une validation humaine ?

Le commerçant reste juridiquement et commercialement responsable de l’offre. L’IA ne connaît pas le stock, les conditions réelles ni la stratégie du commerce. L’application considère donc tout résultat comme un brouillon jusqu’à l’accord explicite.

### 8. Quelles données sont enregistrées ?

La fiche commerce, l’offre structurée, l’entrée originale, la sortie brute du modèle, les trois textes, les alertes, le modèle utilisé, la version des prompts, la durée et le journal des modifications. Cela permet d’expliquer le passage de la proposition à la version validée.

### 9. Comment évaluez-vous le système ?

Avec 20 demandes synthétiques pour 10 commerces. Je mesure cinq champs structurés, les champs manquants, les valeurs numériques inventées, la détection des formulations trompeuses, la durée et le coût estimé. Le critère prioritaire est zéro invention.

### 10. Comment évaluer la derja ?

Les métriques automatiques sont insuffisantes pour un dialecte. Je proposerais une grille de naturel, clarté, fidélité et ton commercial, évaluée par deux ou trois locuteurs tunisiens sur dix textes.

### 11. Pourquoi Expo et React Native ?

Une base de code permet de viser web et mobile, ce qui correspond à l’usage d’un commerçant. L’interface reste rapide à prototyper et partage les mêmes types avec le client API.

### 12. Pourquoi FastAPI ?

FastAPI fournit validation, documentation OpenAPI, injection de dépendances et tests simples. Pydantic est particulièrement utile pour contrôler les sorties du LLM.

### 13. Pourquoi SQLite ?

SQLite simplifie le prototype et les démonstrations. Pour une version multi-utilisateur, je passerais à PostgreSQL avec migrations, authentification et isolation des données par commerce.

### 14. Que se passe-t-il sans Ollama ?

L’interface et l’historique peuvent démarrer, mais la génération retourne une erreur de service. Le endpoint de santé indique si Ollama et le modèle configuré sont disponibles.

### 15. Le système publie-t-il automatiquement ?

Non. Le statut initial est draft. Le backend refuse l’approbation si un champ obligatoire manque, et une offre approuvée est verrouillée. La publication vers ByMap serait une intégration ultérieure.

### 16. Quels sont les principaux risques ?

Une mauvaise extraction, une derja peu naturelle, une promesse trompeuse non détectée et une indisponibilité du modèle local. Les réponses sont respectivement la validation du schéma, l’évaluation humaine, les garde-fous et un état de santé explicite.

### 17. Comment réduiriez-vous le coût et le temps ?

Réduire le contexte, limiter les jetons de sortie, garder le modèle en mémoire, utiliser une extraction à température nulle et éviter un appel LLM lorsque des règles déterministes suffisent. Je mesurerais chaque optimisation avant de la conserver.

### 18. Pourquoi les prompts sont-ils dans des fichiers ?

Ils sont lisibles, versionnables et évaluables séparément du code. Chaque génération conserve une version de prompt, ce qui facilite la reproduction d’un résultat.

### 19. Qu’avez-vous utilisé comme assistance IA ?

OpenAI Codex a aidé à analyser le sujet, concevoir l’interface, compléter l’évaluation et structurer la documentation. Je dois pouvoir expliquer et défendre chaque choix. Aucun résultat d’évaluation réel n’a été inventé.

### 20. Que feriez-vous avec plus de temps ?

Exécuter plusieurs modèles sur le même jeu, faire évaluer la derja par des locuteurs, ajouter l’authentification, passer à PostgreSQL, intégrer la publication ByMap et choisir une extension photo ou voix après avoir stabilisé le socle.

## Démonstration conseillée

1. Créer ou sélectionner « Pizzeria Medina ».
2. Entrer : « 2 pizzas margherita achetées, la troisième offerte ce week-end, sur place ».
3. Montrer le JSON indirectement à travers les champs structurés.
4. Montrer les trois langues.
5. Effacer une date et montrer que la validation est bloquée.
6. Enregistrer, compléter, puis valider.
7. Ouvrir l’historique et montrer le journal.

Ne dépendez pas d’une génération en direct pour toute la présentation. Conservez une offre déjà générée afin de continuer la démonstration si Ollama est lent.
