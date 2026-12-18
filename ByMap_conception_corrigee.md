# ByMap IA-02 — Conception corrigée (LLM local Ollama)

Hypothèses : LLM local (Ollama, Qwen2.5 3B Q4) · date de référence fixe pour « ce week-end » · prompts versionnés dans `prompts/`.

---

## 1. Architecture

```mermaid
flowchart TB
    U["Commerçant"]
    subgraph MOBILE["Mobile"]
        EXPO["React Native + Expo"]
    end
    subgraph BACKEND["Backend FastAPI"]
        API["REST API"]
        LOGIC["Business Logic"]
        DATE["Résolution des dates (Python)"]
        VALID["Validation Pydantic"]
        GUARD["Garde-fous (règles + LLM)"]
        SERVICE["LLM Service"]
    end
    PROMPTS[["prompts/*.txt (versionnés)"]]
    OLLAMA["Ollama : Qwen2.5 3B Q4 (local)"]
    DB[("SQLite")]
    EVAL["scripts/evaluate.py + eval/dataset.json"]

    U <--> EXPO
    EXPO <--> API
    API --> LOGIC
    LOGIC --> SERVICE
    SERVICE --> PROMPTS
    SERVICE <--> OLLAMA
    LOGIC --> DATE
    LOGIC --> VALID
    LOGIC --> GUARD
    LOGIC <--> DB
    EVAL --> LOGIC
```

Règle : la sortie du LLM n'est écrite en base qu'**après** validation + garde-fous.

---

## 2. Séquence (avec retry et champs à compléter)

```mermaid
sequenceDiagram
    actor M as Commerçant
    participant App as Expo App
    participant API as FastAPI
    participant AI as LLM Service (Ollama)
    participant DB as SQLite

    M->>App: Saisir quelques mots
    App->>API: POST /offers/generate
    API->>AI: extract_offer (prompt + fiche commerce)
    AI-->>API: JSON brut
    API->>API: Valider schéma Pydantic
    alt JSON invalide
        API->>AI: Retry (1 fois)
        AI-->>API: JSON brut
        API->>API: Revalider
    end
    API->>API: Résoudre dates, marquer champs "à compléter"
    API->>AI: generate_texts (FR, AR, derja) depuis offre validée
    AI-->>API: 3 textes
    API->>API: Garde-fous (règles + détection LLM)
    API->>DB: Enregistrer génération, textes, alertes (status=draft)
    API-->>App: Offre + alertes + champs à compléter + textes
    App-->>M: Afficher proposition

    M->>App: Compléter / modifier
    App->>API: PUT /offers/{id}
    API->>DB: Enregistrer modifications (validation_log)

    M->>App: Valider
    App->>API: PUT /offers/{id}/approve
    alt Champs requis encore manquants
        API-->>App: Refus (champs à compléter)
    else Tout complet
        API->>DB: status=approved + validation_log
        API-->>App: Offre validée
    end
```

---

## 3. Modèle de données (ER)

```mermaid
erDiagram
    COMMERCE ||--o{ OFFER : owns
    OFFER ||--o{ GENERATION : has
    GENERATION ||--o{ OFFER_TEXT : produces
    GENERATION ||--o{ ALERT : raises
    OFFER ||--o{ VALIDATION_LOG : records

    COMMERCE {
        int id PK
        string name
        string category
        string city
    }
    OFFER {
        int id PK
        int commerce_id FK
        string title
        string products_json
        float price
        string discount
        date start_date
        date end_date
        string conditions
        string missing_fields_json
        string status "draft | approved"
        datetime created_at
        datetime approved_at
    }
    GENERATION {
        int id PK
        int offer_id FK
        string original_input
        string model_name
        string prompt_version
        text raw_llm_output
        float duration_s
        datetime created_at
    }
    OFFER_TEXT {
        int id PK
        int generation_id FK
        string language "fr | ar | derja"
        text content
    }
    ALERT {
        int id PK
        int generation_id FK
        string type "misleading | missing | unsupported"
        string message
        string evidence
        string severity "low | medium | high"
    }
    VALIDATION_LOG {
        int id PK
        int offer_id FK
        string action "edit | approve"
        string field
        text generated_value
        text previous_value
        text new_value
        datetime action_date
    }
```

---

## 4. Classes

```mermaid
classDiagram
    class Commerce {
        +int id
        +String name
        +String category
        +String city
    }
    class Offer {
        +int id
        +String title
        +List products
        +Float price
        +String discount
        +Date startDate
        +Date endDate
        +String conditions
        +List missingFields
        +String status
        +update()
        +approve()
    }
    class Generation {
        +int id
        +String originalInput
        +String modelName
        +String promptVersion
        +String rawOutput
        +Float durationS
    }
    class OfferText {
        +int id
        +String language
        +String content
    }
    class Alert {
        +int id
        +String type
        +String message
        +String evidence
        +String severity
    }
    class ValidationLog {
        +int id
        +String action
        +String field
        +String generatedValue
        +String previousValue
        +String newValue
        +Date actionDate
    }
    class LLMService {
        +extract_offer()
        +generate_texts()
        +detect_misleading()
    }
    class Guardrails {
        +check_rules()
        +check_unsupported()
    }

    Commerce "1" --> "*" Offer : owns
    Offer "1" --> "*" Generation : generated through
    Generation "1" --> "*" OfferText : produces
    Generation "1" --> "*" Alert : raises
    Offer "1" --> "*" ValidationLog : tracks
    Generation ..> LLMService : uses
    Generation ..> Guardrails : checked by
```

---

## 5. Cas d'utilisation

```mermaid
flowchart LR
    M["Commerçant"]
    subgraph APP["ByMap Copilote"]
        UC1(["Saisir fiche commerce"])
        UC2(["Générer une offre avec IA"])
        UC3(["Consulter proposition + alertes"])
        UC4(["Compléter / modifier"])
        UC5(["Valider l'offre"])
        UC6(["Consulter historique"])
    end
    M --> UC1
    M --> UC2
    M --> UC3
    M --> UC4
    M --> UC5
    M --> UC6
    UC2 -. include .-> UC3
    UC5 -. extend: champs manquants .-> UC4
```

---

## 6. Schéma Pydantic (`app/schemas.py`)

```python
from datetime import date
from typing import Literal, Optional
from pydantic import BaseModel, Field

TO_COMPLETE = "à compléter"


class ExtractedOffer(BaseModel):
    title: Optional[str] = None
    products: list[str] = Field(default_factory=list)
    price: Optional[float] = None            # None => à compléter
    discount: Optional[str] = None           # ex: "2 achetées = 1 offerte"
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    relative_date_text: Optional[str] = None # ex: "ce week-end" (résolu par Python)
    conditions: Optional[str] = None


class Alert(BaseModel):
    type: Literal["misleading", "missing", "unsupported"]
    message: str
    evidence: str = ""
    severity: Literal["low", "medium", "high"] = "medium"


class OfferTexts(BaseModel):
    fr: str
    ar: str
    derja: str


REQUIRED = ["title", "products"]  # prix OU remise exigé : voir missing_fields()


def missing_fields(o: ExtractedOffer) -> list[str]:
    miss = [f for f in REQUIRED if not getattr(o, f)]
    if o.price is None and not o.discount:
        miss.append("price_or_discount")
    if o.start_date is None:
        miss.append("start_date")
    if o.end_date is None:
        miss.append("end_date")
    return miss
```

---

## 7. Service LLM local optimisé (`app/llm_service.py`)

```python
import json, time
from pathlib import Path
import ollama
from pydantic import ValidationError
from .schemas import ExtractedOffer, OfferTexts

MODEL = "qwen2.5:3b-instruct-q4_K_M"   # vérifier le tag exact avec `ollama list`
PROMPTS = Path(__file__).parent.parent / "prompts"

# Optimisations adaptées à RTX 3050 (4 Go VRAM)
BASE_OPTIONS = {
    "num_ctx": 2048,      # contexte réduit => moins de VRAM
    "num_thread": 8,      # cœurs physiques du Ryzen 7 (si offload CPU)
}
KEEP_ALIVE = "10m"        # évite de recharger le modèle


def _prompt(name: str, **kw) -> str:
    return (PROMPTS / f"{name}.txt").read_text(encoding="utf-8").format(**kw)


def _call(prompt: str, schema: dict | None, temperature: float, num_predict: int):
    t0 = time.perf_counter()
    r = ollama.generate(
        model=MODEL,
        prompt=prompt,
        format=schema,                       # sortie JSON contrainte par schéma
        options={**BASE_OPTIONS, "temperature": temperature, "num_predict": num_predict},
        keep_alive=KEEP_ALIVE,
    )
    return r["response"], time.perf_counter() - t0


def extract_offer(commerce: dict, user_text: str, ref_date: str) -> tuple[ExtractedOffer, str, float]:
    prompt = _prompt("extract_offer", commerce=json.dumps(commerce, ensure_ascii=False),
                     text=user_text, ref_date=ref_date)
    schema = ExtractedOffer.model_json_schema()
    for attempt in range(2):                 # 1 essai + 1 retry
        raw, dt = _call(prompt, schema, temperature=0.0, num_predict=400)
        try:
            return ExtractedOffer.model_validate_json(raw), raw, dt
        except ValidationError:
            continue
    raise ValueError("Extraction invalide après retry")


def generate_texts(offer: ExtractedOffer, commerce: dict) -> tuple[OfferTexts, str, float]:
    prompt = _prompt("generate_texts", offer=offer.model_dump_json(), commerce=json.dumps(commerce, ensure_ascii=False))
    schema = OfferTexts.model_json_schema()
    raw, dt = _call(prompt, schema, temperature=0.3, num_predict=900)
    return OfferTexts.model_validate_json(raw), raw, dt
```

### Garde-fous (`app/guardrails.py`)

```python
import re
from .schemas import Alert, ExtractedOffer, OfferTexts

SUPERLATIVES = [r"le moins cher", r"meilleur prix", r"le meilleur", r"garanti", r"أرخص", r"الأفضل"]
FREE = [r"gratuit", r"مجاني", r"free", r"offert"]


def check_rules(user_text: str, offer: ExtractedOffer, texts: OfferTexts) -> list[Alert]:
    alerts: list[Alert] = []
    blob = " ".join([texts.fr, texts.ar, texts.derja]).lower()

    # « gratuit » alors qu'un achat est exigé
    if any(re.search(p, blob) for p in FREE[:3]) and offer.conditions and "achat" in offer.conditions.lower():
        alerts.append(Alert(type="misleading", severity="high",
                            message="Mot 'gratuit' alors qu'un achat est exigé",
                            evidence=offer.conditions))

    # superlatifs non prouvables
    for p in SUPERLATIVES:
        if re.search(p, user_text.lower()) or re.search(p, blob):
            alerts.append(Alert(type="misleading", severity="high",
                                message=f"Superlatif non vérifiable : {p}", evidence=p))

    # chiffres inventés : tout nombre du texte généré doit exister dans l'entrée/l'offre
    allowed = set(re.findall(r"\d+", user_text + (offer.model_dump_json() or "")))
    for num in set(re.findall(r"\d+", blob)) - allowed:
        alerts.append(Alert(type="unsupported", severity="high",
                            message=f"Nombre absent de l'entrée : {num}", evidence=num))
    return alerts
```

---

## 8. Prompts (exemples)

`prompts/extract_offer.txt`
```
Tu extrais une offre commerciale. Réponds uniquement en JSON conforme au schéma.
RÈGLES : n'invente JAMAIS un prix, une date ou une condition. Si absent => null.
Si une date relative apparaît ("ce week-end"), copie-la dans relative_date_text et laisse start_date/end_date à null.
Date de référence : {ref_date}
Commerce : {commerce}
Texte du commerçant : {text}
```

`prompts/generate_texts.txt`
```
Écris un texte de publication court pour cette offre, en 3 versions :
fr (français), ar (arabe, écriture arabe), derja (dialecte tunisien, naturel, écriture arabe).
Utilise UNIQUEMENT les infos de l'offre. N'ajoute aucun prix, date ou condition.
Si un champ est null, ne le mentionne pas. N'écris pas "gratuit" si un achat est requis.
Exemple derja : "اشري زوز بيتزا وخذ وحدة هدية!"
Offre : {offer}
Commerce : {commerce}
```

---

## 9. Optimisation LLM : protocole « si ça marche »

Tester dans cet ordre, garder la config la plus rapide **sans** perte de précision :

| # | Config | Mesurer |
|---|--------|---------|
| A | Qwen2.5 3B Q4, `num_ctx` 2048, `format` JSON | % champs corrects, valeurs inventées, temps |
| B | A + prompts avec exemples derja | qualité derja (2–3 locuteurs) |
| C | Modèle 1,5B Q4 | gain vitesse vs perte précision |
| D | Q5/Q8 si VRAM suffisante | gain précision vs vitesse |

Commandes :
```bash
ollama pull qwen2.5:3b-instruct-q4_K_M
ollama ps          # vérifier GPU vs CPU
nvidia-smi         # VRAM pic
```

Critère de décision : **zéro valeur inventée** d'abord, vitesse ensuite.
Si derja inutilisable en local : garder le local pour l'extraction, et documenter la limite (ou comparer avec une API gratuite dans le README).

Coût estimé par offre (local) = énergie : `puissance (W) × durée (s) / 3 600 000 × prix kWh`. À documenter dans le README.
