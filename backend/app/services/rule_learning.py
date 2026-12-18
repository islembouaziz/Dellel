"""On-demand, offline extraction of review-only wording candidates.

Defaults: merchant threshold 3 safe corrections; global threshold 5 occurrences
from at least 3 merchants. Override with BYMAP_RULE_MERCHANT_MIN_OCCURRENCES,
BYMAP_RULE_GLOBAL_MIN_OCCURRENCES, and BYMAP_RULE_GLOBAL_MIN_MERCHANTS.
Confidence = support saturation * merchant-diversity saturation * consistency;
contradiction halves the consistency score. No model calls or generation hooks.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from difflib import SequenceMatcher
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from ..models import Offer, OfferCorrection, RuleCandidate


@dataclass(frozen=True)
class RuleThresholds:
    merchant_occurrences: int = 3
    global_occurrences: int = 5
    global_merchants: int = 3

    @classmethod
    def from_environment(cls) -> "RuleThresholds":
        return cls(
            max(1, int(os.getenv("BYMAP_RULE_MERCHANT_MIN_OCCURRENCES", "3"))),
            max(1, int(os.getenv("BYMAP_RULE_GLOBAL_MIN_OCCURRENCES", "5"))),
            max(1, int(os.getenv("BYMAP_RULE_GLOBAL_MIN_MERCHANTS", "3"))),
        )


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold()
    return " ".join(re.sub(r"[^\w]+", " ", text, flags=re.UNICODE).split())


_DATE_WORDS = set("today tomorrow yesterday lundi mardi mercredi jeudi vendredi samedi dimanche aujourd hui aujourd'hui demain hier jem3a khmis ghodwa lyom jeya next prochain prochaine اليوم غدوة غدا بارح الاثنين الإثنين الثلاثاء الأربعاء الخميس الجمعة السبت الأحد".split())
_MECHANIC_WORDS = set("buy get free gratuit gratuite offert offerte remise réduction reduction discount promo promotion pourcent percent livraison delivery اشري خذ مجاني مجانا تخفيض بروموسيون ناقص عرض".split())


def _protected_phrase(expr: str, offer: Offer | None, snapshot_terms: set[str] | None = None) -> bool:
    """Conservative, generic exclusion for edits likely to touch commercial facts."""
    if any(unicodedata.category(ch)[0] == "N" for ch in expr):
        return True
    words = set(_norm(expr).split())
    if words & (_DATE_WORDS | _MECHANIC_WORDS):
        return True
    if snapshot_terms and words & snapshot_terms:
        return True
    # Any lexical overlap with the current offer's explicit product names is
    # withheld for review rather than risking a product-name wording rule.
    if offer:
        try:
            products = json.loads(offer.products_json or "[]")
        except (TypeError, json.JSONDecodeError):
            products = []
        product_words = set(_norm(" ".join(map(str, products))).split())
        if words & product_words:
            return True
        protected_fields = [offer.price, offer.discount, offer.conditions]
        field_words = set(_norm(" ".join(str(x) for x in protected_fields if x is not None)).split())
        if words & field_words:
            return True
    return False


def _edits(row: OfferCorrection) -> list[dict[str, Any]]:
    before = json.loads(row.original_tokens_json)
    after = json.loads(row.corrected_tokens_json)
    a = [str(x["token"]) for x in before]
    b = [str(x["token"]) for x in after]
    # A pure reorder is a style rearrangement, not a phrase substitution.
    if len(a) == len(b) and sorted(a) == sorted(b) and a != b:
        return []
    matcher = SequenceMatcher(a=a, b=b, autojunk=False)
    changes = []
    protected = _snapshot_terms(row)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        original = " ".join(a[i1:i2]).strip()
        corrected = " ".join(b[j1:j2]).strip()
        if not original and not corrected:
            continue
        # Keep exact surface text (including original punctuation) for the
        # changed region; context remains token arrays for safe future matching.
        original = row.original_text[int(before[i1]["start"]):int(before[i2 - 1]["end"])] if i2 > i1 else ""
        corrected = row.corrected_text[int(after[j1]["start"]):int(after[j2 - 1]["end"])] if j2 > j1 else ""
        left = [str(x["token"]) for x in before[max(0, i1 - 3):i1]]
        right = [str(x["token"]) for x in before[i2:i2 + 3]]
        if _protected_phrase(original, None, protected) or _protected_phrase(corrected, None, protected):
            continue
        changes.append({"original": original, "corrected": corrected, "left": left, "right": right})
    return changes


def _snapshot_terms(row: OfferCorrection) -> set[str]:
    """Words from the immutable extraction snapshot are excluded from rule edits."""
    try:
        evidence = json.loads(row.validation_result.evidence_json or "{}")
        facts = evidence.get("original_facts") if isinstance(evidence, dict) else None
    except (AttributeError, TypeError, json.JSONDecodeError):
        facts = None
    if not isinstance(facts, dict):
        return set()
    values = facts.get("facts", facts)
    protected_values: list[str] = []
    for name in ("products", "price", "promotion_mechanic", "mechanic", "start_date", "end_date", "date_phrase", "conditions"):
        protected_values.extend(_flatten_values(values.get(name)))
    return set(_norm(" ".join(protected_values)).split())


def _flatten_values(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, dict):
        return sum((_flatten_values(item) for item in value.values()), [])
    if isinstance(value, (list, tuple)):
        return sum((_flatten_values(item) for item in value), [])
    return [str(value)]


def _key(data: dict[str, Any]) -> str:
    encoded = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _confidence(count: int, merchants: int, threshold: int, merchant_threshold: int, conflict: bool) -> float:
    support = min(1.0, count / max(1, threshold))
    diversity = 1.0 if merchant_threshold <= 1 else min(1.0, merchants / merchant_threshold)
    consistency = 0.5 if conflict else 1.0
    return round(support * diversity * consistency, 3)


def extract_rule_candidates(db: Session, thresholds: RuleThresholds | None = None) -> dict[str, int]:
    """Rebuild candidate evidence from safe corrections; repeated runs are idempotent."""
    thresholds = thresholds or RuleThresholds.from_environment()
    grouped: dict[tuple[Any, ...], dict[str, Any]] = {}
    safe_rows = db.query(OfferCorrection).filter(OfferCorrection.fact_status == "safe").order_by(OfferCorrection.id).all()
    for row in safe_rows:
        offer = db.query(Offer).filter(Offer.id == row.offer_id).first()
        for edit in _edits(row):
            protected = _snapshot_terms(row)
            if _protected_phrase(edit["original"], offer, protected) or _protected_phrase(edit["corrected"], offer, protected):
                continue
            shared = (row.language, row.derja_script if row.language == "derja" else None,
                      row.category, _norm(edit["original"]), _norm(edit["corrected"]),
                      tuple(_norm(x) for x in edit["left"]), tuple(_norm(x) for x in edit["right"]))
            item = grouped.setdefault(shared, {**edit, "language": row.language,
                "derja_script": row.derja_script if row.language == "derja" else None,
                "category": row.category, "corrections": set(), "merchants": set()})
            item["corrections"].add(row.id)
            item["merchants"].add(row.merchant_id)

    aggregates: dict[str, dict[str, Any]] = {}
    for item in grouped.values():
        for scope, merchant in [("global", None), *(('merchant', m) for m in item["merchants"] if m is not None)]:
            ids = set(item["corrections"])
            if merchant is not None:
                ids = {r.id for r in safe_rows if r.id in ids and r.merchant_id == merchant}
            count, merchant_count = len(ids), len({r.merchant_id for r in safe_rows if r.id in ids})
            if scope == "global" and (count < thresholds.global_occurrences or merchant_count < thresholds.global_merchants):
                continue
            if scope == "merchant" and count < thresholds.merchant_occurrences:
                continue
            key_data = {"language": item["language"], "script": item["derja_script"], "category": item["category"],
                        "scope": scope, "merchant": merchant, "original": item["original"], "corrected": item["corrected"],
                        "left": item["left"], "right": item["right"]}
            key = _key(key_data)
            aggregates[key] = {**key_data, "count": count, "merchants": merchant_count,
                               "ids": sorted(ids), "threshold": thresholds.global_occurrences if scope == "global" else thresholds.merchant_occurrences,
                               "merchant_threshold": thresholds.global_merchants if scope == "global" else 1}

    # Determine contradictions in the same language/script/category/context and scope.
    conflict_keys: set[str] = set()
    rows = list(aggregates.items())
    for idx, (key_a, a) in enumerate(rows):
        for key_b, b in rows[idx + 1:]:
            same_partition = all(a[k] == b[k] for k in ("language", "script", "category", "scope", "merchant", "left", "right"))
            if not same_partition:
                continue
            if (_norm(a["original"]) == _norm(b["original"]) and _norm(a["corrected"]) != _norm(b["corrected"])) or \
               (_norm(a["original"]) == _norm(b["corrected"]) and _norm(a["corrected"]) == _norm(b["original"])):
                conflict_keys.update((key_a, key_b))

    created = updated = 0
    now = datetime.now(timezone.utc)
    for key, item in aggregates.items():
        candidate = db.query(RuleCandidate).filter(RuleCandidate.candidate_key == key).first()
        conflict = key in conflict_keys
        status = "contradicted" if conflict else "candidate"
        confidence = _confidence(item["count"], item["merchants"], item["threshold"], item["merchant_threshold"], conflict)
        if candidate is None:
            candidate = RuleCandidate(candidate_key=key, language=item["language"], derja_script=item["script"],
                category=item["category"], scope=item["scope"], merchant_id=item["merchant"], original_expr=item["original"],
                corrected_expr=item["corrected"], left_context_json=json.dumps(item["left"], ensure_ascii=False),
                right_context_json=json.dumps(item["right"], ensure_ascii=False), occurrence_count=item["count"],
                distinct_merchants=item["merchants"], confidence=confidence, status=status,
                supporting_correction_ids_json=json.dumps(item["ids"]), created_at=now, updated_at=now)
            db.add(candidate); created += 1
        else:
            candidate.occurrence_count = item["count"]
            candidate.distinct_merchants = item["merchants"]
            candidate.supporting_correction_ids_json = json.dumps(item["ids"])
            candidate.confidence = confidence
            if conflict:
                candidate.status = "contradicted"
            elif candidate.status == "contradicted":
                candidate.status = "candidate"
            candidate.updated_at = now
            updated += 1
    db.commit()
    return {"created": created, "updated": updated, "eligible": len(aggregates)}
