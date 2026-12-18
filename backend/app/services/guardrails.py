import re
from ..schemas import AlertSchema, ExtractedOffer, OfferTextValidation, OfferTexts, missing_fields

SUPERLATIVES = [
    r"le moins cher",
    r"meilleur prix",
    r"le meilleur",
    r"garanti",
    r"أرخص",
    r"الأرخص",
    r"الأفضل",
    r"أحسن سعر",
]
FREE = [r"gratuit", r"مجاني", r"free", r"offert"]

# Arabic-Indic and Persian digits -> ASCII, so "٣" and "3" are the same number.
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def _numbers(text: str) -> set[str]:
    return set(re.findall(r"\d+", text.translate(_DIGITS)))


def _derived_numbers(*sources: str | None) -> set[str]:
    """Numbers that are legitimately computed from the offer, not invented.

    "2 achetées = 1 offerte" -> the free item is the "3ème": 2 + 1.
    """
    derived: set[str] = set()
    for src in sources:
        if not src:
            continue
        nums = re.findall(r"\d+", src.translate(_DIGITS))
        if len(nums) == 2:
            derived.add(str(int(nums[0]) + int(nums[1])))
    return derived


FIELD_LABELS = {
    "title": "Titre de l'offre",
    "products": "Produits concernés",
    "price_or_discount": "Prix ou remise",
    "start_date": "Date de début",
    "end_date": "Date de fin",
}


def check_rules(user_text: str, offer: ExtractedOffer, texts: OfferTexts) -> list[AlertSchema]:
    """Deterministic rule-based guardrails on extracted offer and generated texts."""
    alerts: list[AlertSchema] = []
    blob = " ".join([texts.fr, texts.ar, texts.derja]).lower()

    if (
        any(re.search(p, blob) for p in FREE[:3])
        and offer.conditions
        and "achat" in offer.conditions.lower()
    ):
        alerts.append(
            AlertSchema(
                type="misleading",
                severity="high",
                message="Mot 'gratuit' alors qu'un achat est exigé",
                evidence=offer.conditions,
            )
        )

    for p in SUPERLATIVES:
        if re.search(p, user_text.lower()) or re.search(p, blob):
            alerts.append(
                AlertSchema(
                    type="misleading",
                    severity="high",
                    message=f"Superlatif non vérifiable : {p}",
                    evidence=p,
                )
            )

    allowed = _numbers(user_text + " " + (offer.model_dump_json() or ""))
    allowed |= _derived_numbers(offer.discount, user_text)
    for num in sorted(_numbers(blob) - allowed):
        alerts.append(
            AlertSchema(
                type="unsupported",
                severity="high",
                message=f"Nombre absent de l'entrée : {num}",
                evidence=num,
            )
        )

    return alerts


def check_missing_alerts(offer: ExtractedOffer) -> list[AlertSchema]:
    """Generate 'missing' alerts for required fields that still need merchant completion."""
    miss = missing_fields(offer)
    return [
        AlertSchema(
            type="missing",
            severity="medium",
            message=f"Champ à compléter : {FIELD_LABELS.get(field, field)}",
            evidence=field,
        )
        for field in miss
    ]


def run_guardrails(
    user_text: str,
    offer: ExtractedOffer,
    texts: OfferTexts,
    llm_alerts: list[AlertSchema] | None = None,
) -> list[AlertSchema]:
    """Combine deterministic rules, missing field alerts, and optional LLM-detected alerts."""
    alerts = check_rules(user_text, offer, texts)
    alerts.extend(check_missing_alerts(offer))
    if llm_alerts:
        seen = {(a.type, a.message) for a in alerts}
        for a in llm_alerts:
            if (a.type, a.message) not in seen:
                alerts.append(a)
                seen.add((a.type, a.message))
    return alerts


def validation_outcome(
    user_text: str,
    offer: ExtractedOffer,
    texts: OfferTexts,
    semantic: OfferTextValidation | None,
    validator_error: str | None = None,
) -> tuple[str, list[dict[str, str]]]:
    """Combine cheap deterministic checks with the semantic verifier fail-closed."""
    if validator_error or semantic is None:
        return "uncertain", [{"type": "validator_unavailable", "evidence": validator_error or ""}]
    deterministic = check_rules(user_text, offer, texts)
    findings = [
        {"type": alert.type, "message": alert.message, "evidence": alert.evidence}
        for alert in deterministic
        if alert.type in {"unsupported", "misleading"}
    ]
    findings.extend(finding.model_dump() for finding in semantic.findings)
    if semantic.status == "failed" or findings:
        return "failed", findings
    if missing_fields(offer):
        return "pending", []
    return "passed", []
