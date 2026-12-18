"""Read-only aggregation for correction quality and reviewed-rule operations."""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from ..models import (
    Commerce, Generation, Offer, OfferCorrection, OfferText,
    RuleApplication, RuleCandidate,
)
from .correction_service import derja_script
from .rule_learning import RuleThresholds

LANGUAGES = ("fr", "ar", "derja")
FACT_STATUSES = ("safe", "changed", "uncertain")
RULE_STATUSES = ("candidate", "approved", "rejected", "contradicted", "disabled")


def _rate_row(key: dict[str, Any], total: int, corrected: int) -> dict[str, Any]:
    return {**key, "total_generations": total, "corrected_generations": corrected,
            "correction_rate": corrected / total if total else 0.0}


def correction_analytics(db: Session) -> dict[str, Any]:
    """Correction rate = generations corrected / all generations, per language.

    Rows exist only after an explicit validated correction action. Plain PUT saves
    never add OfferCorrection rows and therefore never enter the numerator.
    """
    generation_rows = (
        db.query(Generation.id, Commerce.category, Offer.commerce_id,
                 OfferText.language, OfferText.content)
        .join(Offer, Offer.id == Generation.offer_id)
        .join(Commerce, Commerce.id == Offer.commerce_id)
        .join(OfferText, OfferText.generation_id == Generation.id)
        .all()
    )
    correction_rows = db.query(OfferCorrection).order_by(OfferCorrection.id).all()

    group_total: dict[tuple[str, str, Any], set[int]] = defaultdict(set)
    for generation_id, category, merchant_id, language, content in generation_rows:
        group_total[("language", language, language)].add(generation_id)
        group_total[("category", language, category)].add(generation_id)
        group_total[("merchant", language, merchant_id)].add(generation_id)
        if language == "derja":
            script = derja_script(content) or "unknown"
            group_total[("script", language, script)].add(generation_id)

    corrected_sets: dict[tuple[str, str, Any], set[int]] = defaultdict(set)
    correction_status_counts: Counter[str] = Counter()
    by_language_status: dict[str, Counter[str]] = defaultdict(Counter)
    expression_ids: dict[tuple[str, str | None, str, str], set[int]] = defaultdict(set)
    fact_flags: dict[str, Counter[str]] = defaultdict(Counter)

    for row in correction_rows:
        status = row.fact_status if row.fact_status in FACT_STATUSES else "uncertain"
        correction_status_counts[status] += 1
        by_language_status[row.language][status] += 1
        corrected_sets[("language", row.language, row.language)].add(row.generation_id)
        corrected_sets[("category", row.language, row.category)].add(row.generation_id)
        corrected_sets[("merchant", row.language, row.merchant_id)].add(row.generation_id)
        if row.language == "derja":
            script = row.derja_script or derja_script(row.corrected_text) or "unknown"
            corrected_sets[("script", row.language, script)].add(row.generation_id)
        stamp = row.created_at.date().isoformat() if isinstance(row.created_at, datetime) else "unknown"
        fact_flags[stamp][status] += 1
        try:
            diffs = json.loads(row.token_diff_json or "[]")
        except (TypeError, json.JSONDecodeError):
            diffs = []
        for change in diffs:
            before = str(change.get("before") or "").strip()
            after = str(change.get("after") or "").strip()
            if not before and not after:
                continue
            expression_ids[(row.language, row.derja_script, before, after)].add(row.id)

    by_language = [
        _rate_row({"language": language}, len(group_total[("language", language, language)]),
                  len(corrected_sets[("language", language, language)]))
        for language in LANGUAGES
    ]
    by_script = [
        _rate_row({"language": "derja", "derja_script": script},
                  len(group_total[("script", "derja", script)]),
                  len(corrected_sets[("script", "derja", script)]))
        for script in ("arabic", "latin", "mixed", "unknown")
        if group_total[("script", "derja", script)] or corrected_sets[("script", "derja", script)]
    ]
    categories = sorted({key[2] for key in group_total if key[0] == "category"} |
                        {key[2] for key in corrected_sets if key[0] == "category"})
    by_category = [
        _rate_row({"language": language, "category": category},
                  len(group_total[("category", language, category)]),
                  len(corrected_sets[("category", language, category)]))
        for category in categories for language in LANGUAGES
        if group_total[("category", language, category)] or corrected_sets[("category", language, category)]
    ]
    merchants = sorted({key[2] for key in group_total if key[0] == "merchant"} |
                       {key[2] for key in corrected_sets if key[0] == "merchant"})
    by_merchant = [
        _rate_row({"language": language, "merchant_id": merchant_id},
                  len(group_total[("merchant", language, merchant_id)]),
                  len(corrected_sets[("merchant", language, merchant_id)]))
        for merchant_id in merchants for language in LANGUAGES
        if group_total[("merchant", language, merchant_id)] or corrected_sets[("merchant", language, merchant_id)]
    ]
    total_corrections = len(correction_rows)
    shares = [{"fact_status": status, "count": correction_status_counts[status],
               "share": correction_status_counts[status] / total_corrections if total_corrections else 0.0}
              for status in FACT_STATUSES]
    shares_by_language = [
        {"language": language, "fact_status": status,
         "count": by_language_status[language][status],
         "share": (by_language_status[language][status] / sum(by_language_status[language].values())
                   if sum(by_language_status[language].values()) else 0.0)}
        for language in LANGUAGES for status in FACT_STATUSES
    ]
    expressions = [
        {"language": language, "derja_script": script, "original_expr": before,
         "corrected_expr": after, "count": len(ids)}
        for (language, script, before, after), ids in expression_ids.items()
    ]
    expressions.sort(key=lambda item: (-item["count"], item["language"], item["original_expr"]))
    time_series = [
        {"date": day, **{status: fact_flags[day][status] for status in FACT_STATUSES},
         "fact_change_flags": fact_flags[day]["changed"] + fact_flags[day]["uncertain"]}
        for day in sorted(fact_flags)
    ]
    return {
        "definition": "corrected generations / total generations, per language; only explicit validated corrections count, plain saves are excluded",
        "correction_rate": {"by_language": by_language, "by_derja_script": by_script,
                            "by_category": by_category, "by_merchant": by_merchant},
        "fact_status_share": {"overall": shares, "by_language": shares_by_language,
                               "total_corrections": total_corrections},
        "most_corrected_expressions": expressions[:20],
        "fact_change_flags_over_time": time_series,
    }


def rule_analytics(db: Session) -> dict[str, Any]:
    candidates = db.query(RuleCandidate).order_by(RuleCandidate.updated_at.desc(), RuleCandidate.id.desc()).all()
    counts = Counter(row.status for row in candidates)
    funnel = [{"status": status, "count": counts[status]} for status in RULE_STATUSES]
    thresholds = RuleThresholds.from_environment()
    candidate_list = []
    for row in candidates:
        below = ((row.scope == "global" and row.distinct_merchants < thresholds.global_merchants)
                 or (row.scope == "global" and row.occurrence_count < thresholds.global_occurrences)
                 or (row.scope == "merchant" and row.occurrence_count < thresholds.merchant_occurrences))
        candidate_list.append({
            "id": row.id, "language": row.language, "derja_script": row.derja_script,
            "category": row.category, "scope": row.scope, "merchant_id": row.merchant_id,
            "original_expr": row.original_expr, "corrected_expr": row.corrected_expr,
            "occurrence_count": row.occurrence_count, "distinct_merchants": row.distinct_merchants,
            "confidence": row.confidence, "status": row.status,
            "below_threshold": below,
        })
    application_rows = db.query(RuleApplication).all()
    outcomes = Counter(row.outcome for row in application_rows)
    eligible_hits = outcomes["kept"] + outcomes["reverted"]
    considered = eligible_hits + outcomes["skipped_protected"]
    revert_reasons = Counter(row.revert_reason or "unspecified" for row in application_rows
                             if row.outcome == "reverted")
    return {
        "candidate_funnel": funnel,
        "thresholds": {"merchant_occurrences": thresholds.merchant_occurrences,
                       "global_occurrences": thresholds.global_occurrences,
                       "global_merchants": thresholds.global_merchants},
        "candidates": candidate_list,
        "rule_applications": {
            "record_count": len(application_rows), "kept": outcomes["kept"],
            "reverted": outcomes["reverted"], "skipped_protected": outcomes["skipped_protected"],
            "hit_rate": eligible_hits / considered if considered else 0.0,
            "revert_rate": outcomes["reverted"] / eligible_hits if eligible_hits else 0.0,
            "hit_rate_definition": "(kept + reverted matched substitutions) / all logged matched rules",
            "revert_rate_definition": "reverted / (kept + reverted); protected-span skips excluded",
            "revert_reasons": [{"reason": reason, "count": count} for reason, count in sorted(revert_reasons.items())],
        },
    }
