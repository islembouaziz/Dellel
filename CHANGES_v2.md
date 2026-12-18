# Changements v2

## 1. Prompts (backend/prompts, PROMPT_VERSION = v2.0)
- extract_offer.txt : exemples FR / AR, normalisation « 2 achetées 1 offerte » → « 2 achetées = 1 offerte »,
  entrée acceptée en français, arabe ou derja, titre factuel sans mot promotionnel.
- generate_texts.txt : format imposé en 2 lignes (emoji + accroche avec le nom du commerce, puis le détail),
  exemple complet « Pizza House », aide-mémoire derja (اشري، خوذ، زوز، التالتة، هدية، الويكاند، برك…),
  règle d'ordinal (« la 3ème » seulement si N + M), les 3 versions disent la même chose.
- detect_misleading.txt : détecte aussi une mécanique déformée et une version qui diverge des autres.
- llm_service.py : les placeholders sont remplacés avec str.replace (les accolades JSON des exemples sont donc sûres) ;
  num_ctx par défaut 2048 → 4096 (les prompts avec exemples sont plus longs).
- guardrails.py : « 3ème » (= 2+1) n'est plus un faux positif « nombre inventé » ; chiffres arabes ٣ = 3.
- date_resolver.py : comprend aussi الويكاند، غدوة، اليوم، بعد غدوة، السيمانة الجاية…

## 2. Langue de l'interface FR / AR
- frontend/i18n/ (translations.ts + index.tsx) : bouton 🌐 dans la barre du haut, mise en page RTL complète,
  choix mémorisé (web), catégories et villes traduites (la valeur stockée reste en français).

## 3. Suppression d'offres
- API : DELETE /offers/{id} → 204 (404 si inconnue). Supprime aussi textes, alertes et historique.
- UI : bouton « Supprimer » dans la liste et dans la page de révision, avec confirmation
  (avertissement renforcé pour une offre déjà validée).

## Tests
`cd backend && python -m pytest` → 12 tests (9 nouveaux : suppression, ordinal dérivé, dates AR/derja, prompts).
