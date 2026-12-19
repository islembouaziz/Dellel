import json
import logging
import os
import re
import time
from pathlib import Path
import ollama
from pydantic import ValidationError
from ..schemas import (
    AlertSchema, EvidenceFact, ExtractedOffer, MisleadingDetectionResult,
    OfferFactLedger, OfferTexts, OfferTextValidation, PromotionMechanic,
)
from .vocabulary_loader import VocabularyLoader, prompt_entries

MODEL = os.getenv("BYMAP_OLLAMA_MODEL", "qwen2.5:7b-instruct-q4_K_M")
PROMPT_VERSION = "v2.4"
PROMPTS = Path(__file__).resolve().parent.parent.parent / "prompts"
DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data"
DATE_PHRASES_PATH = DATA_DIR / "relative_date_phrases.json"
logger = logging.getLogger(__name__)
VOCABULARY = VocabularyLoader()

BASE_OPTIONS = {
    "num_ctx": int(os.getenv("BYMAP_NUM_CTX", "4096")),
    "num_thread": int(os.getenv("BYMAP_NUM_THREAD", "8")),
    # Ollama accepts a seed; keep evaluation and generated text reproducible.
    "seed": int(os.getenv("BYMAP_OLLAMA_SEED", "42")),
}
KEEP_ALIVE = os.getenv("BYMAP_KEEP_ALIVE", "10m")


def _prompt(name: str, **kw) -> str:
    """Fill {placeholders}. Plain replace (not str.format) so that the JSON
    examples written inside the prompt files can use literal braces."""
    text = (PROMPTS / f"{name}.txt").read_text(encoding="utf-8")
    for key, value in kw.items():
        text = text.replace("{" + key + "}", str(value))
    return text


def _correct_weekday_deadline(texts: OfferTexts, offer: ExtractedOffer) -> OfferTexts:
    """Keep generated deadline wording aligned with a configured weekday alias."""
    if not offer.relative_date_text or not DATE_PHRASES_PATH.exists():
        return texts
    phrases = json.loads(DATE_PHRASES_PATH.read_text(encoding="utf-8-sig"))
    source = offer.relative_date_text.casefold()
    deadline = next(
        (
            entry for entry in phrases
            if entry.get("type") == "weekday_end"
            and any(str(alias).casefold() in source for alias in entry.get("aliases", []))
        ),
        None,
    )
    if deadline is None:
        return texts

    translated = texts.model_dump()
    translated["fr"] = re.sub(
        r"\b(?:jusqu['’ ]?(?:a|à)\s+)?(?:demain|tomorrow|week[- ]end|weekend)\b",
        deadline["fr"], translated["fr"], flags=re.IGNORECASE,
    )
    translated["ar"] = re.sub(
        r"(?:حتى\s+)?(?:نهار\s+)?(?:الغد|غدا|غدًا|غدوة|غداً|الويكاند)(?:\s+برك)?",
        deadline["ar"], translated["ar"],
    )
    translated["derja"] = re.sub(
        r"(?:حتى\s+)?(?:نهار\s+)?(?:الغد|غدا|غدًا|غدوة|غداً|الويكاند)(?:\s+برك)?",
        deadline["derja"], translated["derja"],
    )
    return OfferTexts.model_validate(translated)


REPEAT_LIMIT_MSG = "token repeat limit reached"


class GenerationUnavailable(Exception):
    """The local model could not produce a usable answer."""


def _call_once(prompt: str, schema: dict | None, temperature: float, num_predict: int) -> tuple[str, float]:
    t0 = time.perf_counter()
    r = ollama.generate(
        model=MODEL,
        prompt=prompt,
        format=schema,
        options={**BASE_OPTIONS, "temperature": temperature, "num_predict": num_predict},
        keep_alive=KEEP_ALIVE,
    )
    return r["response"], time.perf_counter() - t0


def _call(prompt: str, schema: dict | None, temperature: float, num_predict: int,
          retries: int = 2) -> tuple[str, float]:
    last_exc: Exception | None = None
    for attempt in range(retries + 1):
        # On retries, raise the temperature slightly to break the repetition loop.
        temp = temperature if attempt == 0 else min(temperature + 0.1 * attempt + 0.1, 0.5)
        try:
            return _call_once(prompt, schema, temp, num_predict)
        except Exception as exc:
            if REPEAT_LIMIT_MSG not in str(exc).casefold():
                raise
            last_exc = exc
    raise GenerationUnavailable(
        "La génération a échoué (le modèle s'est bloqué). Veuillez réessayer."
    ) from last_exc

def build_immutable_facts(offer: ExtractedOffer, commerce: dict) -> dict:
    """Create the generation payload from grounded facts, excluding resolved source wording."""
    ledger = offer.fact_ledger
    facts = {
        "title": offer.title,
        "products": offer.products,
        "price": offer.price,
        "promotion_mechanic": offer.discount,
        "start_date": offer.start_date.isoformat() if offer.start_date else None,
        "end_date": offer.end_date.isoformat() if offer.end_date else None,
        "conditions": offer.conditions,
    }
    if ledger is not None:
        if ledger.mechanic.status == "known" and ledger.mechanic.value:
            if ledger.mechanic.value.kind == "bundle_price":
                facts["price"] = None
            facts["promotion_mechanic"] = ledger.mechanic.value.model_dump(exclude_none=True)
        if not (offer.start_date and offer.end_date) and ledger.date_phrase.status in {"known", "ambiguous"}:
            facts["unresolved_date_phrase"] = {
                "value": ledger.date_phrase.value,
                "status": ledger.date_phrase.status,
            }
    return {
        "shop_name": commerce.get("name"),
        "category": commerce.get("category"),
        "facts": facts,
    }


def extract_offer(commerce: dict, user_text: str, ref_date: str) -> tuple[ExtractedOffer, str, float]:
    prompt = _prompt(
        "extract_offer",
        commerce=json.dumps(commerce, ensure_ascii=False),
        text=user_text,
        ref_date=ref_date,
    )
    schema = OfferFactLedger.model_json_schema()
    total_dt = 0.0
    last_raw = ""
    for _attempt in range(2):
        raw, dt = _call(prompt, schema, temperature=0.0, num_predict=400)
        total_dt += dt
        last_raw = raw
        try:
            ledger = OfferFactLedger.model_validate_json(raw).grounded(user_text)
            return ledger.to_legacy_offer(), raw, total_dt
        except ValidationError:
            # Transitional adapter for old model/test payloads. It only retains
            # values whose source text can be quoted exactly; unmatched values
            # become unknown.
            try:
                old = ExtractedOffer.model_validate_json(raw)
                ledger = _legacy_ledger(old, user_text).grounded(user_text)
                return ledger.to_legacy_offer(), raw, total_dt
            except ValidationError:
                continue
    raise ValueError(f"Extraction invalide après retry: {last_raw[:200]}")


def _legacy_ledger(offer: ExtractedOffer, user_text: str) -> OfferFactLedger:
    """Convert a legacy extraction response only where literal evidence exists."""
    def fact(value, evidence=None):
        if value is None:
            return EvidenceFact()
        span = evidence if evidence and evidence in user_text else (
            str(value) if str(value) in user_text else None
        )
        return EvidenceFact(value=value if span else None, source_span=span,
                            status="known" if span else "unknown")

    products = [fact(value) for value in offer.products]
    mechanic = None
    if offer.discount:
        span = offer.discount if offer.discount in user_text else None
        mechanic = EvidenceFact(
            value=PromotionMechanic(kind="other", original_expression=offer.discount) if span else None,
            source_span=span,
            status="known" if span else "unknown",
        )
    return OfferFactLedger(
        title=fact(offer.title), products=products, price=fact(offer.price),
        mechanic=mechanic or EvidenceFact(), start_date=fact(offer.start_date),
        end_date=fact(offer.end_date), date_phrase=fact(offer.relative_date_text),
        conditions=[fact(value) for value in [offer.conditions] if value],
    )

def _clean_texts(texts: OfferTexts) -> OfferTexts | None:
    """Unwrap a nested JSON answer, or reject it so the caller retries."""
    values = [texts.fr, texts.ar, texts.derja]
    if not any(v.lstrip().startswith("{") or '"derja"' in v for v in values):
        return texts
    for v in values:
        try:
            data = json.loads(v)
            if isinstance(data, dict) and {"fr", "ar", "derja"} <= data.keys():
                return OfferTexts.model_validate(data)
        except (ValueError, ValidationError):
            continue
    return None  # malformed nested output: reject
def generate_texts(
    offer: ExtractedOffer,
    commerce: dict,
    feedback_examples: list[dict] | None = None,
    source_text: str = "",
) -> tuple[OfferTexts, str, float]:
    vocabulary = VOCABULARY.load(
        commerce.get("category", "Autre"),
        source_text=source_text,
        offer_text=offer.model_dump_json(),
    )
    if vocabulary.conflicts:
        logger.warning("Vocabulary conflicts for category %s: %s", vocabulary.category_slug,
                       vocabulary.conflicts)
    prompt_glossary = prompt_entries(vocabulary)
    immutable_facts = build_immutable_facts(offer, commerce)
    prompt = _prompt(
        "generate_texts",
        offer=json.dumps(immutable_facts, ensure_ascii=False),
        commerce=json.dumps({"name": commerce.get("name")}, ensure_ascii=False),
        glossary=json.dumps(prompt_glossary, ensure_ascii=False),
    )
    schema = OfferTexts.model_json_schema()
    total_dt = 0.0
    last_raw = ""
    for _attempt in range(2):
        raw, dt = _call(prompt, schema, temperature=0.3, num_predict=900)
        total_dt += dt
        last_raw = raw
        try:
            texts = OfferTexts.model_validate_json(raw)
            texts = _clean_texts(texts)
            if texts is None:
                continue
            texts = _correct_weekday_deadline(texts, offer)
            return texts, raw, total_dt
        except ValidationError:
            continue
    raise ValueError(f"Génération de textes invalide après retry: {last_raw[:200]}")


def detect_misleading(user_text: str, offer: ExtractedOffer, texts: OfferTexts) -> list[AlertSchema]:
    prompt = _prompt(
        "detect_misleading",
        user_text=user_text,
        offer=offer.model_dump_json(),
        texts=texts.model_dump_json(),
    )
    schema = MisleadingDetectionResult.model_json_schema()
    try:
        raw, _dt = _call(prompt, schema, temperature=0.0, num_predict=300)
        parsed = MisleadingDetectionResult.model_validate_json(raw)
        return parsed.alerts
    except Exception:
        return []


def validate_offer_texts(offer: ExtractedOffer, commerce: dict,
                         texts: OfferTexts) -> OfferTextValidation:
    """Semantic claim check; exceptions deliberately propagate to uncertain state."""
    facts = build_immutable_facts(offer, commerce)
    return validate_offer_texts_against_facts(facts, texts)


def validate_offer_texts_against_facts(
    facts: dict, texts: OfferTexts
) -> OfferTextValidation:
    """Validate text against a saved immutable fact snapshot."""
    prompt = _prompt(
        "validate_offer_texts",
        facts=json.dumps(facts, ensure_ascii=False),
        texts=texts.model_dump_json(),
    )
    last_error = None
    for _attempt in range(2):
        raw, _duration = _call(
            prompt, OfferTextValidation.model_json_schema(), temperature=0.0, num_predict=800
        )
        try:
            return OfferTextValidation.model_validate_json(raw)
        except ValidationError as exc:
            last_error = exc
    # Do not include malformed model output in the error: it can be large, sensitive,
    # or contain characters unsafe for console/log encodings. Callers fail closed.
    raise ValueError(f"Offer text validator returned invalid JSON after retry: {type(last_error).__name__}")


def check_ollama_health() -> dict:
    try:
        listing = ollama.list()
        models = []
        if hasattr(listing, "models"):
            models = [getattr(m, "model", str(m)) for m in listing.models]
        elif isinstance(listing, dict):
            models = [m.get("name") or m.get("model", "") for m in listing.get("models", [])]
        return {
            "ollama_reachable": True,
            "configured_model": MODEL,
            "model_available": any(MODEL in m for m in models),
            "available_models": models,
        }
    except Exception as exc:
        return {
            "ollama_reachable": False,
            "configured_model": MODEL,
            "model_available": False,
            "error": str(exc),
        }
