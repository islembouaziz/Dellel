import json
import re
from pathlib import Path

PHRASES = Path(__file__).resolve().parents[2] / "data" / "relative_date_phrases.json"
DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
NUM = re.compile(r"\d+(?:[.,]\d+)?")
CURRENCY = re.compile(r"€|\$|£|\b(?:euros?|dollars?)\b|يورو|دولار", re.IGNORECASE)
PERIOD_WORDS = ["toute la semaine", "semaine", "jusqu", "week-end", "weekend",
                "حتى", "الأسبوع", "الاسبوع", "السيمانة", "ويكند", "الويكاند"]
# Best effort: quantities may be written as words instead of digits.
WORDS = {
    "un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5,
    "six": 6, "sept": 7, "huit": 8, "neuf": 9, "dix": 10,
    "واحد": 1, "واحدة": 1, "اثنان": 2, "اثنين": 2, "زوز": 2, "ثلاثة": 3,
    "تلاتة": 3, "أربعة": 4, "اربعة": 4, "ربعة": 4, "خمسة": 5, "ستة": 6,
    "سبعة": 7, "ثمانية": 8, "تسعة": 9, "عشرة": 10,
}


def _numbers(text: str) -> set[float]:
    return {float(n.replace(",", ".")) for n in NUM.findall(text.translate(DIGITS))}


def _number_words(text: str) -> set[float]:
    low = text.lower()
    return {float(v) for w, v in WORDS.items()
            if re.search(rf"(?<!\w){re.escape(w)}(?!\w)", low)}


def _date_aliases() -> list[str]:
    data = json.loads(PHRASES.read_text(encoding="utf-8-sig"))
    out: list[str] = []
    for entry in data if isinstance(data, list) else []:
        for key in ("aliases", ):
            out += [a.lower() for a in entry.get(key, []) if a]
        out += [str(entry[k]).lower() for k in ("fr", "ar", "derja") if entry.get(k)]
    return out


def _required(facts: dict) -> tuple[set[float], set[float]]:
    """strict = prices/percentages (digits required); soft = quantities (words allowed)."""
    strict: set[float] = set()
    soft: set[float] = set()
    if facts.get("price") is not None:
        strict.add(float(facts["price"]))
    mech = facts.get("promotion_mechanic")
    if isinstance(mech, dict):
        for key in ("percent", "fixed_price", "bundle_price", "minimum_purchase"):
            if mech.get(key) is not None:
                strict.add(float(mech[key]))
        for key in ("buy_quantity", "get_quantity", "bundle_quantity"):
            if mech.get(key) is not None:
                soft.add(float(mech[key]))
    elif isinstance(mech, str):
        soft |= _numbers(mech)
    return strict, soft


def check_facts_present(facts: dict, texts: dict[str, str], source_text: str = "") -> list[dict]:
    """Return findings for omitted prices/quantities/dates, invented periods and currencies."""
    f = facts.get("facts", facts)
    strict, soft = _required(f)
    has_dates = bool(f.get("start_date") or f.get("end_date"))
    unresolved = bool(f.get("unresolved_date_phrase")) or not has_dates
    aliases = _date_aliases()
    source_currency = {m.lower() for m in CURRENCY.findall(source_text)}
    findings: list[dict] = []

    for lang, text in texts.items():
        low = text.lower()
        present = _numbers(text)
        words = _number_words(text)
        findings += [{"language": lang, "type": "missing_number", "value": v, "severity": "high"}
                     for v in sorted(strict - present)]
        findings += [{"language": lang, "type": "missing_quantity", "value": v, "severity": "medium"}
                     for v in sorted(soft - present - words)]
        if has_dates:
            end_day = str(f.get("end_date") or f.get("start_date"))[-2:].lstrip("0")
            if not any(a in low for a in aliases) and float(end_day or 0) not in present:
                findings.append({"language": lang, "type": "missing_date", "value": None,
                                 "severity": "high"})
        elif unresolved and any(w in low for w in PERIOD_WORDS):
            findings.append({"language": lang, "type": "period_not_in_offer", "value": None,
                             "severity": "medium"})
        extra = {m.lower() for m in CURRENCY.findall(text)} - source_currency
        if extra:
            findings.append({"language": lang, "type": "currency_not_in_offer",
                             "value": sorted(extra), "severity": "high"})
    return findings