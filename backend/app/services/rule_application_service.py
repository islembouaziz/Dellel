"""One-pass, context-aware application of reviewed phrase rules after generation."""
from __future__ import annotations

import json
import os
import re
import unicodedata
from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from ..models import RuleCandidate
from ..schemas import AlertSchema, ExtractedOffer, OfferTexts
from .correction_service import (
    _MONTH_WORDS, _NEXT_MARKERS, _RELATIVE_DATES, _WEEKDAYS,
    derja_script, deterministic_fact_status, tokenize,
)
from .guardrails import run_guardrails


def enabled() -> bool:
    return os.getenv("BYMAP_RULE_APPLICATION_ENABLED", "false").strip().casefold() in {"1", "true", "yes", "on"}


def _norm(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).casefold()
    value = "".join(ch for ch in value if unicodedata.category(ch) != "Mn")
    return " ".join(re.sub(r"[^\w]+", " ", value, flags=re.UNICODE).split())


def _word_tokens(text: str) -> list[dict[str, Any]]:
    return [token for token in tokenize(text) if _norm(str(token["token"]))]


def _words(text: str) -> list[str]:
    return [_norm(str(token["token"])) for token in tokenize(text) if _norm(str(token["token"]))]


def _flatten(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, dict):
        return sum((_flatten(item) for item in value.values()), [])
    if isinstance(value, (list, tuple, set)):
        return sum((_flatten(item) for item in value), [])
    return [str(value)]


_CURRENCIES_UNITS = set("dt tnd dinar dinars eur euro euros usd dollar dollars kg g mg ml cl l litre liter cm mm m2".split())
_PROMOTION_TERMS = set("free gratuit gratuite offert offerte gratis cadeau promotion promo remise réduction reduction discount delivery livraison مجاني مجانا تخفيض بروموسيون ناقص عرض".split())
_NUMBER_WORDS = set("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty first second third zéro un une deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze seize dix-sept dix-huit dix-neuf vingt premier première deuxième wahda wa7ed zouz thnin ithnin thletha arba3a khamsa ستة سبعة ثمانية تسعة عشرة واحد واحدة اثنين زوز ثلاثة أربعة خمسة".split())


def _protected_words(offer: ExtractedOffer, facts: dict[str, Any] | None) -> set[str]:
    values = list(_flatten(offer.model_dump(mode="json")))
    if offer.fact_ledger is not None:
        def collect_ledger(node: Any) -> list[str]:
            if isinstance(node, dict):
                collected: list[str] = []
                if node.get("status") in {"known", "ambiguous"}:
                    collected.extend(_flatten(node.get("value")))
                    collected.extend(_flatten(node.get("source_span")))
                for key, value in node.items():
                    if key not in {"value", "source_span"}:
                        collected.extend(collect_ledger(value))
                return collected
            if isinstance(node, list):
                return sum((collect_ledger(item) for item in node), [])
            return []
        values.extend(collect_ledger(offer.fact_ledger.model_dump(mode="json")))
    if isinstance(facts, dict):
        values.extend(_flatten(facts))
    date_aliases = [*list(_NEXT_MARKERS), *list(_MONTH_WORDS)]
    for aliases in (*_WEEKDAYS.values(), *_RELATIVE_DATES.values()):
        date_aliases.extend(aliases)
    result = set(_words(" ".join(values + date_aliases)))
    result |= _CURRENCIES_UNITS | _PROMOTION_TERMS | _NUMBER_WORDS
    return result


def _candidate_tokens(candidate: RuleCandidate) -> tuple[list[str], list[str], list[str]]:
    return (
        _words(candidate.original_expr),
        [word for token in json.loads(candidate.left_context_json or "[]") if (word := _norm(str(token)))],
        [word for token in json.loads(candidate.right_context_json or "[]") if (word := _norm(str(token)))],
    )


def _find_matches(text: str, candidates: list[RuleCandidate]) -> list[dict[str, Any]]:
    words = _word_tokens(text)
    normalized = [_norm(str(item["token"])) for item in words]
    found: list[dict[str, Any]] = []
    for candidate in candidates:
        phrase, left, right = _candidate_tokens(candidate)
        if not phrase or _words(candidate.corrected_expr) == phrase:
            continue
        for start in range(0, len(normalized) - len(phrase) + 1):
            end = start + len(phrase)
            if normalized[start:end] != phrase:
                continue
            if left and normalized[max(0, start - len(left)):start] != left:
                continue
            if right and normalized[end:end + len(right)] != right:
                continue
            found.append({
                "rule": candidate,
                "start": int(words[start]["start"]),
                "end": int(words[end - 1]["end"]),
                "before": text[int(words[start]["start"]):int(words[end - 1]["end"])],
                "after": candidate.corrected_expr,
                "word_start": start,
                "word_end": end,
            })
    return found


def _matches_context(candidate: RuleCandidate, text: str, language: str, script: str | None,
                     category: str, merchant_id: int) -> bool:
    if candidate.status != "approved" or candidate.language != language:
        return False
    if (candidate.category or "").casefold() != (category or "").casefold():
        return False
    if language == "derja" and candidate.derja_script != script:
        return False
    if language != "derja" and candidate.derja_script is not None:
        return False
    if candidate.scope == "merchant":
        return candidate.merchant_id == merchant_id
    return candidate.scope == "global" and candidate.merchant_id is None


@dataclass
class RuleApplicationResult:
    texts: OfferTexts
    records: list[dict[str, Any]]
    adjusted_languages: set[str]


def apply_approved_rules(
    db: Session,
    texts: OfferTexts,
    offer: ExtractedOffer,
    fact_snapshot: dict[str, Any] | None,
    user_text: str,
    category: str,
    merchant_id: int,
) -> RuleApplicationResult:
    """Apply matching rules once from the immutable pre-rule texts, then gate each language."""
    output = texts.model_copy(deep=True)
    rows = db.query(RuleCandidate).filter(RuleCandidate.status == "approved").all()
    protected = _protected_words(offer, fact_snapshot)
    baseline_alerts = run_guardrails(user_text, offer, texts)
    baseline_signatures = {(a.type, a.message, a.evidence) for a in baseline_alerts}
    records: list[dict[str, Any]] = []
    adjusted: set[str] = set()

    for language in ("fr", "ar", "derja"):
        original_text = getattr(texts, language)
        script = derja_script(original_text) if language == "derja" else None
        eligible = [row for row in rows if _matches_context(row, original_text, language, script, category, merchant_id)]
        matches = _find_matches(original_text, eligible)
        # Merchant rules win overlaps; within a scope, longer phrases win.
        matches.sort(key=lambda m: (0 if m["rule"].scope == "merchant" else 1,
                                    m["start"], -(m["end"] - m["start"]), m["rule"].id))
        selected: list[dict[str, Any]] = []
        occupied: list[tuple[int, int]] = []
        for match in matches:
            span = (match["start"], match["end"])
            if any(span[0] < end and start < span[1] for start, end in occupied):
                continue
            occupied.append(span)
            phrase_words = _words(match["before"])
            replacement_words = _words(match["after"])
            if (any(unicodedata.category(char)[0] == "N" for char in match["before"] + match["after"])
                    or set(phrase_words) & protected or set(replacement_words) & protected):
                records.append({**match, "language": language, "outcome": "skipped_protected",
                                "pre_rule_text": original_text})
            else:
                selected.append(match)

        # Assemble from right to left against original offsets: no chaining or recursion.
        proposed = original_text
        for match in sorted(selected, key=lambda m: m["start"], reverse=True):
            proposed = proposed[:match["start"]] + match["after"] + proposed[match["end"]:]

        if not selected:
            continue
        candidate_texts = texts.model_copy(deep=True)
        setattr(candidate_texts, language, proposed)
        deterministic = deterministic_fact_status(proposed, fact_snapshot or {})
        candidate_alerts = run_guardrails(user_text, offer, candidate_texts)
        new_alerts = {(a.type, a.message, a.evidence) for a in candidate_alerts} - baseline_signatures
        if deterministic != "safe" or new_alerts:
            reasons = []
            if deterministic == "changed":
                reasons.append("fact_check_changed")
            elif deterministic != "safe":
                reasons.append("fact_check_uncertain")
            if new_alerts:
                reasons.append("new_guardrail_alert")
            for match in selected:
                records.append({**match, "language": language, "outcome": "reverted",
                                "revert_reason": ",".join(reasons), "pre_rule_text": original_text})
            continue

        setattr(output, language, proposed)
        adjusted.add(language)
        for match in selected:
            records.append({**match, "language": language, "outcome": "kept",
                            "pre_rule_text": original_text})

    return RuleApplicationResult(output, records, adjusted)
