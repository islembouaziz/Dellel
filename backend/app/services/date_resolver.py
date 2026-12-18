from datetime import date, timedelta
import json
import re
from pathlib import Path
from typing import Literal
from pydantic import BaseModel

from ..schemas import ExtractedOffer

PHRASES_PATH = Path(__file__).resolve().parents[2] / "data" / "relative_date_phrases.json"

_MODIFIER = re.compile(r"(?<!\w)(?:jeya|jaya|prochain|prochaine|الجاي|الجاية|القادم|القادمة)(?!\w)", re.IGNORECASE)


def _rx(words) -> re.Pattern[str]:
    alts = []
    for w in words:
        if w and w.strip():
            escaped = re.escape(w.strip()).replace(r"\ ", r"\s+")
            alts.append(rf"(?<!\w){escaped}(?!\w)")
    return re.compile("|".join(alts) or r"(?!)", re.IGNORECASE)


def _load_weekday_entries() -> list[dict]:
    phrases = json.loads(PHRASES_PATH.read_text(encoding="utf-8-sig"))
    if isinstance(phrases, dict):
        return []
    return [
        {
            "weekday": int(e["weekday"]),
            "aliases": _rx(e.get("aliases", [])),
            "ambiguous": _rx(e.get("ambiguous_aliases", [])),
        }
        for e in phrases
        if e.get("type") == "weekday_end" and "weekday" in e
    ]
class DateResolution(BaseModel):
    matched_phrase: str | None = None
    start: date | None = None
    end: date | None = None
    status: Literal["resolved", "unresolved", "not_present"]
    alternatives: list[tuple[date, date]] = []


def _load_patterns() -> dict[str, re.Pattern[str]]:
    """Load date aliases from the glossary-style JSON format (or legacy patterns)."""
    phrases = json.loads(PHRASES_PATH.read_text(encoding="utf-8-sig"))
    if isinstance(phrases, dict):
        return {
            kind: re.compile("|".join(f"(?:{pattern})" for pattern in patterns), re.IGNORECASE)
            for kind, patterns in phrases.items()
        }

    groups: dict[str, list[str]] = {
        "weekend": [], "today": [], "day_after_tomorrow": [],
        "tomorrow": [], "this_week": [], "next_week": [], "weekday_end": [],
    }
    for entry in phrases:
        if entry.get("type") == "weekday_end":
            groups["weekday_end"].extend(str(alias) for alias in entry.get("aliases", []) if alias)
            continue
        label = str(entry.get("fr", "")).lower()
        if "week-end" in label or "weekend" in label:
            kind = "weekend"
        elif "aujourd" in label or "today" in label:
            kind = "today"
        elif "apres" in label or "après" in label or "aprÃ" in label:
            kind = "day_after_tomorrow"
        elif "demain" in label:
            kind = "tomorrow"
        elif "cette semaine" in label:
            kind = "this_week"
        elif "semaine prochaine" in label:
            kind = "next_week"
        else:
            continue
        groups[kind].extend(str(alias) for alias in entry.get("aliases", []) if alias)

    patterns: dict[str, re.Pattern[str]] = {}
    for kind, aliases in groups.items():
        alternatives = []
        for alias in aliases:
            escaped = re.escape(alias.strip()).replace(r"\ ", r"\s+")
            alternatives.append(rf"(?<!\w){escaped}(?!\w)")
        patterns[kind] = re.compile("|".join(alternatives) or r"(?!)", re.IGNORECASE)
    return patterns


def resolve_relative_dates(offer: ExtractedOffer, ref_date: date) -> DateResolution:
    """Resolve a phrase explicitly; never disguise an unrecognized phrase as success."""
    if not offer.relative_date_text:
        status = "resolved" if offer.start_date and offer.end_date else "not_present"
        return DateResolution(start=offer.start_date, end=offer.end_date, status=status)

    patterns = _load_patterns()
    text = offer.relative_date_text.lower().strip()
    weekday = ref_date.weekday()
    start: date | None = None
    end: date | None = None

    if patterns["weekend"].search(text):
        if weekday <= 5:
            start = ref_date + timedelta(days=5 - weekday)
            end = start + timedelta(days=1)
        else:
            start = end = ref_date
    elif patterns["today"].search(text):
        start = end = ref_date
    elif patterns["day_after_tomorrow"].search(text):
        start = end = ref_date + timedelta(days=2)
    elif patterns["tomorrow"].search(text):
        start = end = ref_date + timedelta(days=1)
    elif patterns["this_week"].search(text):
        start = ref_date
        end = ref_date + timedelta(days=6 - weekday)
    elif patterns["next_week"].search(text):
        start = ref_date + timedelta(days=7 - weekday)
        end = start + timedelta(days=6)
    else:
        start_base = offer.start_date or ref_date
        modifier = bool(_MODIFIER.search(text))
        for entry in _load_weekday_entries():
            delta = (entry["weekday"] - weekday) % 7
            if modifier:
                delta = delta or 7
            day = ref_date + timedelta(days=delta)
            if entry["aliases"].search(text):
                start, end = start_base, day
                break
            if entry["ambiguous"].search(text):
                # Word can mean the weekday OR "week": do not guess.
                week_start = ref_date + timedelta(days=(7 - weekday) if modifier else 0)
                week_end = week_start + timedelta(days=6 - week_start.weekday())
                return DateResolution(
                    matched_phrase=offer.relative_date_text,
                    start=offer.start_date,
                    end=offer.end_date,
                    status="unresolved",
                    alternatives=[(start_base, day), (start_base, week_end)],
                )

    if start is None or end is None:
        return DateResolution(
            matched_phrase=offer.relative_date_text,
            start=offer.start_date,
            end=offer.end_date,
            status="unresolved",
        )
    return DateResolution(
        matched_phrase=offer.relative_date_text,
        start=start,
        end=end,
        status="resolved",
    )
