"""Token and conservative fact checks for explicit merchant corrections.

Word and punctuation token boundaries mirror frontend/services/correctionUtils.ts.
Backend offsets are Python Unicode code-point offsets; the frontend only renders
the compact diff and does not persist or compare offsets.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any


def tokenize(text: str) -> list[dict[str, int | str]]:
    """Return non-whitespace tokens with code-point offsets and original surface."""
    result: list[dict[str, int | str]] = []
    index = 0
    while index < len(text):
        if text[index].isspace():
            index += 1
            continue
        start = index
        if _is_word_char(text[index]):
            index += 1
            while index < len(text):
                if _is_word_char(text[index]):
                    index += 1
                    continue
                if (text[index] in "'’" and index + 1 < len(text)
                        and _is_word_char(text[index + 1])):
                    index += 1
                    continue
                break
        else:
            index += 1
        result.append({"token": text[start:index], "start": start, "end": index})
    return result


def _is_word_char(char: str) -> bool:
    return unicodedata.category(char)[0] in {"L", "M", "N"}


def rebuild_from_tokens(text: str, tokens: list[dict[str, Any]]) -> str:
    """Rebuild using exact gaps and surfaces; offsets use [start, end)."""
    pieces: list[str] = []
    cursor = 0
    for item in tokens:
        start, end = int(item["start"]), int(item["end"])
        if start < cursor or end < start or end > len(text):
            raise ValueError("Token offsets are invalid or out of order")
        pieces.extend((text[cursor:start], text[start:end]))
        cursor = end
    pieces.append(text[cursor:])
    return "".join(pieces)


def diff_tokens(original: list[dict[str, Any]], corrected: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Match the frontend's LCS-based compact change classification."""
    before = [str(item["token"]) for item in original]
    after = [str(item["token"]) for item in corrected]
    before_counts: dict[str, int] = {}
    after_counts: dict[str, int] = {}
    for token in before:
        before_counts[token] = before_counts.get(token, 0) + 1
    for token in after:
        after_counts[token] = after_counts.get(token, 0) + 1
    if (len(before) == len(after) and before_counts == after_counts
            and any(left != right for left, right in zip(before, after))):
        return [{"kind": "reordered", "before": " ".join(before), "after": " ".join(after)}]

    lcs = [[0] * (len(after) + 1) for _ in range(len(before) + 1)]
    for i in range(len(before) - 1, -1, -1):
        for j in range(len(after) - 1, -1, -1):
            lcs[i][j] = (lcs[i + 1][j + 1] + 1 if before[i] == after[j]
                         else max(lcs[i][j + 1], lcs[i + 1][j]))
    removed: list[str] = []
    added: list[str] = []
    i = j = 0
    while i < len(before) or j < len(after):
        if i < len(before) and j < len(after) and before[i] == after[j]:
            i += 1
            j += 1
        elif j < len(after) and (i == len(before) or lcs[i][j + 1] >= lcs[i + 1][j]):
            added.append(after[j])
            j += 1
        else:
            removed.append(before[i])
            i += 1
    if not removed and not added:
        return []
    if len(removed) == len(added) == 1:
        return [{"kind": "replaced", "before": removed[0], "after": added[0]}]
    changes = []
    if removed:
        changes.append({"kind": "deleted", "before": " ".join(removed), "after": ""})
    if added:
        changes.append({"kind": "added", "before": "", "after": " ".join(added)})
    return changes


def derja_script(text: str) -> str | None:
    has_arabic = False
    has_latin = False
    for char in text:
        if unicodedata.category(char)[0] != "L":
            continue
        name = unicodedata.name(char, "")
        has_arabic |= "ARABIC" in name
        has_latin |= "LATIN" in name
    if has_arabic and has_latin:
        return "mixed"
    if has_arabic:
        return "arabic"
    if has_latin:
        return "latin"
    return None


_DIGITS = str.maketrans(
    "٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789"
)
_NUMBER_RE = re.compile(r"(?<!\w)\d+(?:[.,]\d+)?(?!\w)")
_ORDINAL_RE = re.compile(r"(?<!\w)(\d+)(?:er|e|eme|ème|º|ª)(?!\w)", re.IGNORECASE)
_DATE_RE = re.compile(
    r"(?<!\d)(?:\d{4}[-/.]\d{1,2}[-/.]\d{1,2}|"
    r"\d{1,2}[-/.]\d{1,2}[-/.]\d{4})(?!\d)"
)


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.translate(_DIGITS)).casefold()
    text = "".join(char for char in text if unicodedata.category(char) != "Mn")
    return " ".join(re.sub(r"[^\w]+", " ", text, flags=re.UNICODE).split())


_WEEKDAYS: dict[int, tuple[str, ...]] = {
    0: ("monday", "lundi", "الاثنين", "الإثنين", "tnin", "ithnin"),
    1: ("tuesday", "mardi", "الثلاثاء"),
    2: ("wednesday", "mercredi", "الأربعاء"),
    3: ("thursday", "jeudi", "الخميس", "khmis"),
    4: ("friday", "vendredi", "الجمعة", "jem3a", "jmaa"),
    5: ("saturday", "samedi", "السبت", "sabt"),
    6: ("sunday", "dimanche", "الأحد", "7ad", "el7ad"),
}
_RELATIVE_DATES: dict[str, tuple[str, ...]] = {
    "today": ("today", "aujourd hui", "اليوم", "lyom", "lyouma"),
    "tomorrow": ("tomorrow", "demain", "غدوة", "غدا", "ghodwa", "ghadwa"),
    "yesterday": ("yesterday", "hier", "بارح", "bare7", "bere7"),
    "weekend": ("weekend", "week end", "ويكاند", "wikend"),
}
_NEXT_MARKERS = ("next", "prochain", "prochaine", "القادم", "القادمة", "الجاي", "jeya", "jey")
_MONTH_WORDS = (
    "january", "janvier", "جانفي", "يناير", "february", "février", "فبراير",
    "march", "mars", "مارس", "april", "avril", "أفريل", "أبريل", "may", "mai", "ماي",
    "june", "juin", "جوان", "يونيو", "july", "juillet", "جويلية", "يوليو",
    "august", "août", "أوت", "أغسطس", "september", "septembre", "سبتمبر",
    "october", "octobre", "أكتوبر", "november", "novembre", "نوفمبر",
    "december", "décembre", "ديسمبر",
)


def _mentions(normalized_text: str, phrase: str) -> bool:
    haystack = f" {normalized_text} "
    needle = f" {_normalize(phrase)} "
    return needle != "  " and needle in haystack


def _date_range(facts: dict[str, Any]) -> tuple[date, date] | None:
    values = facts.get("facts", facts)
    try:
        start = date.fromisoformat(str(values.get("start_date")))
        end = date.fromisoformat(str(values.get("end_date")))
    except (TypeError, ValueError):
        return None
    return (start, end) if start <= end else None


def _commercial_numbers(facts: dict[str, Any]) -> set[str]:
    values = facts.get("facts", facts)
    selected = [
        values.get("title"), values.get("products"), values.get("price"),
        values.get("promotion_mechanic"), values.get("conditions"),
    ]
    number_sets = [
        _number_values(_flatten(value))
        for value in selected
    ]
    allowed = set().union(*number_sets)
    mechanic_numbers = number_sets[3]
    if len(mechanic_numbers) == 2:
        try:
            allowed.add(_canonical_number(str(sum(Decimal(number) for number in mechanic_numbers))))
        except (ValueError, InvalidOperation):
            pass
    return allowed


def _flatten(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, dict):
        return " ".join(_flatten(item) for item in value.values())
    if isinstance(value, (list, tuple)):
        return " ".join(_flatten(item) for item in value)
    return str(value)


def _canonical_number(value: str) -> str:
    try:
        return format(Decimal(value.replace(",", ".")).normalize(), "f")
    except InvalidOperation:
        return value.replace(",", ".")


def _number_values(text: str) -> set[str]:
    normalized = text.translate(_DIGITS)
    values = {_canonical_number(match) for match in _NUMBER_RE.findall(normalized)}
    values.update(_canonical_number(match) for match in _ORDINAL_RE.findall(normalized))
    return values


def _parse_date_literal(value: str) -> date | None:
    parts = re.split(r"[-/.]", value.translate(_DIGITS))
    try:
        if len(parts[0]) == 4:
            year, month, day = map(int, parts)
        else:
            day, month, year = map(int, parts)
        return date(year, month, day)
    except (ValueError, TypeError):
        return None


def _date_fact_status(text: str, facts: dict[str, Any]) -> str:
    normalized = _normalize(text)
    interval = _date_range(facts)
    reference = facts.get("reference_date")
    try:
        reference_date = date.fromisoformat(str(reference)) if reference else None
    except ValueError:
        reference_date = None

    spans: list[tuple[int, int]] = []
    for match in _DATE_RE.finditer(text.translate(_DIGITS)):
        spans.append(match.span())
        parsed = _parse_date_literal(match.group())
        if parsed is None or interval is None:
            return "uncertain"
        if not interval[0] <= parsed <= interval[1]:
            return "changed"

    relative_types = [
        key for key, aliases in _RELATIVE_DATES.items()
        if any(_mentions(normalized, alias) for alias in aliases)
    ]
    weekdays = {
        weekday for weekday, aliases in _WEEKDAYS.items()
        if any(_mentions(normalized, alias) for alias in aliases)
    }
    if any(_mentions(normalized, month) for month in _MONTH_WORDS) and not spans:
        # Month-name formats vary across French, Arabic, and Derja; do not call
        # them safe until a parser can bind their day and year to the fact range.
        return "uncertain"
    if not relative_types and not weekdays:
        return "safe"
    if interval is None:
        return "uncertain"

    if weekdays:
        if any(_mentions(normalized, marker) for marker in _NEXT_MARKERS):
            if reference_date is None:
                return "uncertain"
            for weekday in weekdays:
                distance = (weekday - reference_date.weekday()) % 7 or 7
                if not interval[0] <= reference_date + timedelta(days=distance) <= interval[1]:
                    return "changed"
        else:
            days = min((interval[1] - interval[0]).days + 1, 7)
            allowed_weekdays = {(interval[0].weekday() + offset) % 7 for offset in range(days)}
            if not weekdays.issubset(allowed_weekdays):
                return "changed"

    if relative_types:
        if reference_date is None:
            return "uncertain"
        expected: set[date] = set()
        for relative in relative_types:
            if relative == "today":
                expected.add(reference_date)
            elif relative == "tomorrow":
                expected.add(reference_date + timedelta(days=1))
            elif relative == "yesterday":
                expected.add(reference_date - timedelta(days=1))
            else:
                days_until_saturday = (5 - reference_date.weekday()) % 7
                saturday = reference_date + timedelta(days=days_until_saturday)
                expected.update({saturday, saturday + timedelta(days=1)})
        if not any(interval[0] <= candidate <= interval[1] for candidate in expected):
            return "changed"
    return "safe"


def _deterministic_fact_status(text: str, facts: dict[str, Any]) -> str:
    numeric_text = text.translate(_DIGITS)
    date_spans = list(_DATE_RE.finditer(numeric_text))
    text_without_dates = list(numeric_text)
    for match in date_spans:
        text_without_dates[match.start():match.end()] = " " * (match.end() - match.start())
    output_numbers = _number_values("".join(text_without_dates))
    if not output_numbers.issubset(_commercial_numbers(facts)):
        return "changed"
    return _date_fact_status(text, facts)


def deterministic_fact_status(text: str, facts: dict[str, Any]) -> str:
    """Public deterministic-only check used by post-generation rule safeguards."""
    return _deterministic_fact_status(text, facts)


def assess_correction_fact_status(
    text: str,
    original_facts: dict[str, Any] | None,
    current_facts: dict[str, Any],
    validation_status: str,
    validation_findings: list[dict[str, Any]],
    language: str,
    llm_statuses: dict[str, str] | None = None,
) -> str:
    """Safe requires deterministic checks against both baselines and an LLM pass."""
    if original_facts is None:
        return "uncertain"
    deterministic = [
        _deterministic_fact_status(text, original_facts),
        _deterministic_fact_status(text, current_facts),
    ]
    if "changed" in deterministic:
        return "changed"
    relevant = [
        finding for finding in validation_findings
        if finding.get("language") == language
    ]
    if any(finding.get("type") in {"invented", "omitted", "changed", "unsupported", "misleading"}
           for finding in relevant):
        return "changed"
    if any(status != "safe" for status in deterministic):
        return "uncertain"
    if llm_statuses is not None:
        components = (llm_statuses.get("original_generation"), llm_statuses.get("current_offer"))
        if components != ("passed", "passed"):
            return "uncertain"
    elif validation_status != "passed":
        return "uncertain"
    return "safe"
