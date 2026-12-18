"""Load the small vocabulary slice relevant to an offer.

Vocabulary entries remain source-traceable. Legacy imported translations are
candidate guidance only until reviewed; they are never used for deterministic
text replacement.
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any


DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "vocabulary"


def normalize_alias(value: str) -> str:
    """Normalize formatting while keeping Arabic letters and digits intact."""
    value = unicodedata.normalize("NFKC", value).casefold()
    value = "".join(ch for ch in value if unicodedata.category(ch) != "Mn")
    value = re.sub(r"[\W_]+", " ", value, flags=re.UNICODE)
    return " ".join(value.split())


def _translation_signature(entry: dict[str, Any]) -> tuple[Any, ...]:
    derja = entry.get("derja") or {}
    return (
        normalize_alias(derja.get("arabic") or ""),
        normalize_alias(derja.get("latin") or ""),
        normalize_alias(entry.get("ar") or ""),
        normalize_alias(entry.get("fr") or ""),
        normalize_alias(entry.get("en") or ""),
        normalize_alias(entry.get("meaning") or ""),
    )


def _alias_text(alias: str | dict[str, str]) -> str:
    return alias if isinstance(alias, str) else alias.get("text", "")


def _matched_aliases(text: str, entries: list[dict[str, Any]]) -> list[tuple[str, dict[str, Any]]]:
    normalized_text = f" {normalize_alias(text)} "
    candidates: list[tuple[int, int, int, str, dict[str, Any]]] = []
    for entry in entries:
        for alias in entry.get("aliases", []):
            raw = _alias_text(alias)
            normalized_alias = normalize_alias(raw)
            if not normalized_alias:
                continue
            needle = f" {normalized_alias} "
            start = normalized_text.find(needle)
            if start >= 0:
                candidates.append((start + 1, start + len(needle) - 1,
                                   -len(normalized_alias), normalized_alias, entry))
    # Longest phrase wins where aliases overlap, so "mini robe" is considered
    # as one clothing expression instead of independent "mini" and "robe".
    chosen: list[tuple[int, int, int, str, dict[str, Any]]] = []
    for candidate in sorted(candidates, key=lambda row: (row[2], row[0])):
        start, end = candidate[:2]
        if any(start < other_end and other_start < end and candidate[3] != other_alias
               for other_start, other_end, _, other_alias, _ in chosen):
            continue
        chosen.append(candidate)
    return [(alias, entry) for _, _, _, alias, entry in chosen]


@dataclass(frozen=True)
class VocabularyResult:
    entries: list[dict[str, Any]]
    conflicts: list[dict[str, Any]]
    category_slug: str


class VocabularyLoader:
    """Loads common + one category + promotion vocabulary, then matches context."""

    def __init__(self, data_dir: Path | str = DATA_DIR):
        self.data_dir = Path(data_dir)

    def _read_entries(self, path: Path) -> list[dict[str, Any]]:
        if not path.exists():
            return []
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(payload, dict) or not isinstance(payload.get("entries"), list):
            raise ValueError(f"Invalid vocabulary file format: {path}")
        return [entry for entry in payload["entries"] if isinstance(entry, dict)]

    def _category_slug(self, category: str) -> str:
        taxonomy_path = self.data_dir / "taxonomy.json"
        taxonomy = json.loads(taxonomy_path.read_text(encoding="utf-8-sig"))
        key = normalize_alias(category)
        for item in taxonomy.get("categories", []):
            values = [item.get("slug", ""), item.get("label", ""), *item.get("aliases", [])]
            if any(normalize_alias(value) == key for value in values if value):
                return item["slug"]
        # Existing API categories are stored in French. Unknown values map to
        # the `other` vocabulary rather than loading an arbitrary path.
        return "other"

    def available_entries(self, category: str) -> list[dict[str, Any]]:
        """Load only the three permitted vocabulary levels for this category."""
        slug = self._category_slug(category)
        return (
            self._read_entries(self.data_dir / "common.json")
            + self._read_entries(self.data_dir / "categories" / f"{slug}.json")
            + self._read_entries(self.data_dir / "promotions.json")
        )

    def load(self, category: str, source_text: str = "", offer_text: str = "") -> VocabularyResult:
        slug = self._category_slug(category)
        all_entries = self.available_entries(category)
        context = f"{source_text}\n{offer_text}"
        hits = _matched_aliases(context, all_entries)
        matched = list({entry.get("id"): entry for _, entry in hits}.values())
        by_alias: dict[str, list[dict[str, Any]]] = {}
        for alias, entry in hits:
            by_alias.setdefault(alias, []).append(entry)
        conflicts: list[dict[str, Any]] = []
        conflicting_ids: set[str] = set()
        for alias, rows in by_alias.items():
            signatures = {_translation_signature(row) for row in rows}
            if len(signatures) > 1:
                ids = [row.get("id", "") for row in rows]
                conflicting_ids.update(ids)
                conflicts.append({"alias": alias, "entry_ids": ids})

        # Do not send disputed records as translation guidance. Keep them in
        # the conflict report for explicit curation.
        safe_entries = [row for row in matched if row.get("id") not in conflicting_ids]
        # Collapse exact same concepts while retaining all source references.
        collapsed: dict[tuple[Any, ...], dict[str, Any]] = {}
        for row in safe_entries:
            key = (_translation_signature(row), tuple(sorted(normalize_alias(_alias_text(a)) for a in row.get("aliases", []))))
            if key not in collapsed:
                collapsed[key] = row
                collapsed[key] = {**row, "source_references": [row.get("source", {})]}
            else:
                references = collapsed[key].setdefault("source_references", [])
                source = row.get("source", {})
                if source not in references:
                    references.append(source)
        return VocabularyResult(list(collapsed.values()), conflicts, slug)


def prompt_entries(result: VocabularyResult) -> list[dict[str, Any]]:
    """Compact records for the model; legacy entries are explicitly tentative."""
    output = []
    for entry in result.entries:
        aliases = []
        seen_aliases = set()
        for alias in entry.get("aliases", []):
            text = _alias_text(alias)
            key = normalize_alias(text)
            if key and key not in seen_aliases:
                aliases.append(text)
                seen_aliases.add(key)
        output.append({
            "id": entry.get("id"),
            "aliases": aliases,
            "derja": entry.get("derja"),
            "ar": entry.get("ar"),
            "fr": entry.get("fr"),
            "en": entry.get("en"),
            "meaning": entry.get("meaning"),
            "context": entry.get("context"),
            "notes": entry.get("notes"),
            "review_status": entry.get("review_status", "needs_review"),
        })
    return output
