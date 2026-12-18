"""One-time, non-destructive migration of legacy vocabulary JSON files.

All source entries are copied with source file/index metadata. Duplicates are
retained and called out in the generated migration report.
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "backend" / "data"
OUT = DATA / "vocabulary"

CATEGORIES = [
    ("restauration", "Restauration", ["restaurant", "resto"]),
    ("cafe_tea", "Café & salon de thé", ["cafe", "coffee shop"]),
    ("bakery_pastry", "Boulangerie & pâtisserie", ["bakery", "patisserie"]),
    ("grocery_food", "Épicerie & alimentation", ["grocery", "supermarket"]),
    ("mode_accessories", "Mode & accessoires", ["clothing", "fashion"]),
    ("shoes", "Chaussures", ["shoe store", "footwear"]),
    ("beauty_wellness", "Beauté & bien-être", ["beauty", "wellness"]),
    ("pharmacy", "Pharmacie", ["pharmacy", "drugstore"]),
    ("home_decor", "Maison & décoration", ["home", "decor"]),
    ("electronics", "Électronique", ["electronics", "computer"]),
    ("books_stationery", "Librairie & papeterie", ["bookstore", "stationery"]),
    ("services", "Services", ["service"]),
    ("sport_leisure", "Sport & loisirs", ["sport", "leisure"]),
    ("other", "Autre", ["other"]),
]


def norm(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).casefold()
    value = "".join(ch for ch in value if unicodedata.category(ch) != "Mn")
    return " ".join(re.sub(r"[\W_]+", " ", value).split())


def read_legacy(path: Path) -> list[dict[str, Any]]:
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, list):
        raise ValueError(f"Expected an array in {path}")
    return value


def derja_script(value: str | None) -> dict[str, str | None]:
    if not value:
        return {"arabic": None, "latin": None}
    key = "arabic" if any("\u0600" <= c <= "\u06ff" for c in value) else "latin"
    return {"arabic": value if key == "arabic" else None,
            "latin": value if key == "latin" else None}


def entry_kind(path: Path, index: int) -> str:
    """Classify legacy rows without inferring new translations or meanings."""
    if path.name == "business_categories.json":
        return "business_type"
    if path.name == "translation_glossary.json":
        if index in {58, 59, 60, 61, 62, 64, 65, 71}:
            return "promotion"
        if index in {67, 68, 69}:
            return "service_or_condition"
        if index in {70, 72, 73, 74, 75, 76}:
            return "adjective_or_description"
        return "product_or_food_term"
    if path.name == "clothes_glossary.json":
        if index in {12, 13, 14, 15, 16}:
            return "shoe_product"
        if index in {23, 24, 25, *range(26, 35)}:
            return "adjective_or_description"
        if index == 35:
            return "promotion"
        return "clothing_product"
    if path.name == "fashion_glossary.json":
        if index == 12:
            return "shoe_product"
        if index in {3, 4, 15}:
            return "promotion_or_condition"
        if index == 1:
            return "product_description"
        if index in {14}:
            return "adjective_or_description"
        return "clothing_product_or_phrase"
    if path.parent.name == "category_glossaries":
        slug = path.stem
        if slug == "mode_accessories":
            if index == 12:
                return "shoe_product"
            return "promotion" if index == 15 else ("adjective_or_description" if index == 14 else "clothing_product")
        if slug == "other":
            return "promotion_or_description" if index in {1, 3, 4, 5} else "common_commercial_term"
        if slug == "services":
            return "promotion_or_condition" if index in {5, 6} else "service"
        if slug == "beauty_wellness":
            return "service_or_product"
        return "product_or_category_term"
    return "legacy_term"


def target_for(path: Path, index: int, entry: dict[str, Any]) -> tuple[str, str]:
    name = path.name
    if name == "business_categories.json" and index == 9:
        return "shoes", "categories/shoes.json"
    if name == "business_categories.json" and index == 12:
        return "pharmacy", "categories/pharmacy.json"
    if name in {"business_categories.json", "relative_date_phrases.json"}:
        return "retained_special_resource", str(path.relative_to(ROOT)).replace("\\", "/")
    if path.parent.name == "category_glossaries":
        slug = path.stem
        if slug == "mode_accessories" and index == 12:
            return "shoes", "categories/shoes.json"
        return slug, f"categories/{slug}.json"
    if name in {"clothes_glossary.json", "fashion_glossary.json"}:
        if (name == "clothes_glossary.json" and index in {12, 13, 14, 15, 16}) or (
            name == "fashion_glossary.json" and index == 12
        ):
            return "shoes", "categories/shoes.json"
        if index in ({35} if name == "clothes_glossary.json" else {3, 4, 15}):
            return "promotion", "promotions.json"
        if name == "clothes_glossary.json" and index in {24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34}:
            return "common", "common.json"
        if name == "fashion_glossary.json" and index == 5:
            return "retained_special_resource", "backend/data/relative_date_phrases.json"
        if name == "fashion_glossary.json" and index == 0:
            return "promotion", "promotions.json"
        return "mode_accessories", "categories/mode_accessories.json"

    # translation_glossary.json is a mixed legacy file. Preserve every row,
    # using entry-level classification rather than treating the whole file as common.
    if index in {0, 4, 6, 7, 9, 10, 11, 12, 13, 14, 16, 17, 19, 20, 21, 22, 23, 24, 48, 49, 50}:
        return "grocery_food", "categories/grocery_food.json"
    if index in {1, 2, 3, 5, 15, 18, 25, 26, 27, 28, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 51, 52, 66, 77, 78, 79}:
        return "restauration", "categories/restauration.json"
    if index in {29, 30, 31, 32, 33, 34, 53, 54, 55}:
        return "cafe_tea", "categories/cafe_tea.json"
    if index in {56, 57, 70, 72, 73, 74, 75}:
        return "common", "common.json"
    if index in {58, 59, 60, 61, 62, 64, 65, 71}:
        return "promotion", "promotions.json"
    if index == 63:
        return "common", "common.json"
    if index in {67, 68, 69}:
        return "services", "categories/services.json"
    if index == 76:
        return "mode_accessories", "categories/mode_accessories.json"
    return "grocery_food", "categories/grocery_food.json"


def convert(path: Path, index: int, entry: dict[str, Any], category: str) -> dict[str, Any]:
    aliases = []
    for alias in entry.get("aliases", []):
        if not norm(alias):
            continue
        script = "arabic" if any("\u0600" <= c <= "\u06ff" for c in alias) else "latin"
        aliases.append({"text": alias, "language": "und", "script": script})
    if path.name == "translation_glossary.json" and index == 70:
        if not any(alias["text"] == "jdid" for alias in aliases):
            aliases.append({"text": "jdid", "language": "derja", "script": "latin"})
    return {
        "id": f"legacy.{path.stem}.{index:03d}",
        "kind": entry_kind(path, index),
        "aliases": aliases,
        "derja": derja_script(entry.get("derja")),
        "ar": entry.get("ar"),
        "fr": entry.get("fr"),
        "en": None,
        "category": category,
        "meaning": None,
        "context": [],
        "notes": "Imported without changing source translations; review before treating as canonical.",
        "review_status": "legacy_unreviewed",
        "source": {"file": str(path.relative_to(ROOT)).replace("\\", "/"), "entry_index": index},
    }


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "categories").mkdir(exist_ok=True)
    by_target: dict[str, list[dict[str, Any]]] = defaultdict(list)
    report_rows = []
    sources = [
        DATA / "translation_glossary.json",
        DATA / "clothes_glossary.json",
        ROOT / "frontend" / "data" / "fashion_glossary.json",
        *sorted((DATA / "category_glossaries").glob("*.json")),
        DATA / "business_categories.json",
        DATA / "relative_date_phrases.json",
    ]
    for path in sources:
        for i, row in enumerate(read_legacy(path)):
            category, target = target_for(path, i, row)
            if category == "retained_special_resource":
                report_rows.append({"source_file": str(path.relative_to(ROOT)).replace("\\", "/"),
                                    "source_entry_index": i, "aliases": row.get("aliases", []),
                                    "destination": target, "status": "retained_special_resource"})
                continue
            converted = convert(path, i, row, category)
            by_target[target].append(converted)
            report_rows.append({"source_file": converted["source"]["file"],
                                "source_entry_index": i, "source_id": converted["id"],
                                "aliases": [a["text"] for a in converted["aliases"]],
                                "destination": f"backend/data/vocabulary/{target}",
                                "status": "copied_legacy_unreviewed"})

    # User-specified Derja examples are preserved as review-needed aliases,
    # with no guessed translation. Existing common concepts remain traceable
    # to their legacy source records.
    common_seeds = [
        ("common.barcha", ["barcha"], "Shared intensifier; confirm exact usage and translations."),
        ("common.barcha_barcha", ["barcha barcha"], "Repeated intensifier; confirm usage."),
        ("common.blesh", ["blesh"], "User-provided transliteration; Arabic spelling and translations need review."),
        ("common.taw", ["taw"], "User-provided transliteration; meanings vary by context; review required."),
        ("common.jem3a", ["jem3a"], "User-provided transliteration; review required."),
        ("common.nos", ["nos"], "User-provided transliteration; review required."),
    ]
    for entry_id, seed_aliases, note in common_seeds:
        by_target["common.json"].append({
            "id": entry_id, "kind": "common_expression",
            "aliases": [{"text": alias, "language": "und",
                         "script": "arabic" if any("\u0600" <= c <= "\u06ff" for c in alias) else "latin"}
                        for alias in seed_aliases],
            "derja": {"arabic": None, "latin": None}, "ar": None, "fr": None, "en": None,
            "category": "common", "meaning": None, "context": [], "notes": note,
            "review_status": "needs_review", "source": {"user_requirement": True},
        })
    by_target["common.json"].append({
        "id": "common.ghodwa", "kind": "common_expression",
        "aliases": [{"text": alias, "language": "und", "script": script} for alias, script in
                    (("ghodwa", "latin"), ("غدوة", "arabic"), ("8odwa", "latin"))],
        "derja": {"arabic": "غدوة", "latin": "ghodwa"}, "ar": "غدا",
        "fr": "demain", "en": "tomorrow", "category": "common",
        "meaning": "Relative-day expression already present in the date phrase resource.",
        "context": ["time expression"], "notes": "Imported from date phrases; review as a vocabulary entry.",
        "review_status": "legacy_unreviewed",
        "source": {"file": "backend/data/relative_date_phrases.json", "entry_index": 3},
    })
    by_target["categories/mode_accessories.json"].append({
        "id": "clothing.mini_robe_context", "kind": "product_expression",
        "aliases": [{"text": alias, "language": "und", "script": "latin"}
                    for alias in ("mini robe", "mini-robe", "robe mini")],
        "derja": {"arabic": None, "latin": None}, "ar": None, "fr": None, "en": None,
        "category": "mode_accessories", "meaning": "Clothing expression to interpret as a phrase, not as a generic size adjective plus an independently translated product.",
        "context": ["clothing product phrase"],
        "notes": "Added from the user requirement. Do not translate literally without human review.",
        "review_status": "needs_review", "source": {"user_requirement": True},
    })
    promotion_seeds = [
        ("promotion.bogo", ["buy one get one free"]),
        ("promotion.second_50", ["second item at 50%"]),
        ("promotion.percentage_discount", ["percentage discount"]),
        ("promotion.fixed_price", ["fixed-price offer", "fixed price offer"]),
        ("promotion.free_delivery", ["free delivery"]),
        ("promotion.minimum_purchase", ["minimum purchase condition"]),
    ]
    for entry_id, values in promotion_seeds:
        by_target["promotions.json"].append({
            "id": entry_id, "kind": "promotion_expression",
            "aliases": [{"text": value, "language": "en", "script": "latin"} for value in values],
            "derja": {"arabic": None, "latin": None}, "ar": None, "fr": None, "en": values[0],
            "category": "promotion", "meaning": None, "context": ["promotion mechanic"],
            "notes": "English source example; Tunisian/French equivalents need human review.",
            "review_status": "needs_review", "source": {"user_requirement": True},
        })

    # Ensure every app/approved category has a dedicated file, including the
    # explicitly requested shoes and pharmacy domains.
    category_slugs = [item[0] for item in CATEGORIES]
    for slug in category_slugs:
        by_target.setdefault(f"categories/{slug}.json", [])
    documents = {
        "common.json": ("common", by_target.pop("common.json", [])),
        "promotions.json": ("promotion", by_target.pop("promotions.json", [])),
    }
    for slug in category_slugs:
        rel = f"categories/{slug}.json"
        documents[rel] = (f"category:{slug}", by_target.pop(rel, []))
    for rel, (scope, entries) in documents.items():
        target = OUT / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps({"schema_version": "1.0", "scope": scope,
                                      "entries": entries}, ensure_ascii=False, indent=2) + "\n",
                          encoding="utf-8")

    taxonomy = {"schema_version": "1.0", "categories": [
        {"slug": slug, "label": label, "aliases": aliases}
        for slug, label, aliases in CATEGORIES
    ]}
    (OUT / "taxonomy.json").write_text(json.dumps(taxonomy, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    added_rows = []
    for rel, (_, rows) in documents.items():
        for row in rows:
            if row.get("id") == "legacy.translation_glossary.070":
                added_rows.append({"entry_id": row["id"], "destination": f"backend/data/vocabulary/{rel}",
                                   "added_aliases": ["jdid"], "status": "user_supplied_alias_added"})
            if row.get("source", {}).get("user_requirement"):
                added_rows.append({"entry_id": row["id"], "destination": f"backend/data/vocabulary/{rel}",
                                   "aliases": [alias["text"] for alias in row["aliases"]],
                                   "review_status": row["review_status"],
                                   "status": "added_from_user_requirement"})
            elif row.get("id") == "common.ghodwa":
                added_rows.append({"entry_id": row["id"], "destination": f"backend/data/vocabulary/{rel}",
                                   "source": row["source"], "aliases": [alias["text"] for alias in row["aliases"]],
                                   "review_status": row["review_status"],
                                   "status": "derived_from_retained_date_resource"})
    report = {"schema_version": "1.0", "source_entry_count": len(report_rows),
              "entries": report_rows, "added_entries": added_rows}
    (OUT / "migration_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Duplicate and translation conflict inventory; duplicates are preserved.
    aliases: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for rel, (_, rows) in documents.items():
        for row in rows:
            for alias in row["aliases"]:
                aliases[norm(alias["text"])].append({"id": row["id"], "target": rel,
                    "alias": alias["text"], "derja": row["derja"], "ar": row["ar"],
                    "fr": row["fr"], "source": row["source"]})
    conflicts = []
    duplicates = []
    for key, rows in sorted(aliases.items()):
        if len(rows) > 1:
            signatures = {(json.dumps(r["derja"], ensure_ascii=False, sort_keys=True), r["ar"], r["fr"]) for r in rows}
            record = {"normalized_alias": key, "occurrences": rows,
                      "distinct_translation_sets": len(signatures)}
            (conflicts if len(signatures) > 1 else duplicates).append(record)
    inventory = {"alias_collision_count": len(duplicates) + len(conflicts),
                 "duplicate_same_translation": duplicates,
                 "conflicting_translations_or_concepts": conflicts}
    (OUT / "conflict_report.json").write_text(json.dumps(inventory, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Migrated {len(report_rows)} source entries (duplicates preserved).")
    print(f"Alias collisions: {len(duplicates) + len(conflicts)}; conflicting groups: {len(conflicts)}.")
    print(f"Vocabulary written to {OUT}")


if __name__ == "__main__":
    main()
