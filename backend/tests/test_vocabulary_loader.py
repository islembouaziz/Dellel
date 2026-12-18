from pathlib import Path

from app.services.vocabulary_loader import VocabularyLoader


def entry(entry_id, aliases, *, fr=None, derja=None, category="common"):
    return {
        "id": entry_id,
        "aliases": [{"text": value, "language": "und", "script": "latin"} for value in aliases],
        "derja": {"arabic": None, "latin": derja}, "ar": None, "fr": fr, "en": None,
        "category": category, "meaning": None, "context": [],
        "review_status": "legacy_unreviewed",
    }


class MemoryVocabularyLoader(VocabularyLoader):
    def __init__(self, common, mode, restaurant, promotions):
        self.data_dir = Path("vocabulary")
        self.files = {
            "common.json": common,
            "categories/mode_accessories.json": mode,
            "categories/restauration.json": restaurant,
            "categories/other.json": [],
            "promotions.json": promotions,
        }

    def _category_slug(self, category):
        return {"Mode & accessoires": "mode_accessories", "Restauration": "restauration"}.get(category, "other")

    def _read_entries(self, path):
        return self.files.get(path.relative_to(self.data_dir).as_posix(), [])


def test_loads_common_selected_category_and_promotions_only():
    loader = MemoryVocabularyLoader(
        [entry("common.today", ["taw"], fr="maintenant")],
        [entry("clothing.robe", ["robe"], fr="robe", category="mode_accessories")],
        [entry("food.pizza", ["pizza"], fr="pizza", category="restauration")],
        [entry("promotion.discount", ["promo"], fr="promotion", category="promotion")],
    )

    result = loader.load("Mode & accessoires", "taw mini robe promo pizza")

    assert result.category_slug == "mode_accessories"
    # The selected category loads common, clothing, and promotion concepts.
    # Pizza belongs only to the restaurant category and cannot leak across.
    assert {row["id"] for row in result.entries} == {
        "common.today", "clothing.robe", "promotion.discount"
    }


def test_matches_arabic_and_latin_aliases_with_word_boundaries():
    arabic = entry("common.ghodwa", ["ghodwa", "غدوة"], fr="demain")
    latin = entry("common.barcha", ["barcha"], derja="barcha")
    loader = MemoryVocabularyLoader([arabic, latin], [], [], [])

    result = loader.load("Autre", "ghodwa w barcha", "غدوة")

    assert {row["id"] for row in result.entries} == {"common.ghodwa", "common.barcha"}
    assert loader.load("Autre", "barchane").entries == []


def test_longest_expression_prevents_short_alias_interference():
    short = entry("common.mini", ["mini"], fr="petit")
    phrase = entry("clothing.mini_robe", ["mini robe"], category="mode_accessories")
    loader = MemoryVocabularyLoader([short], [phrase], [], [])

    result = loader.load("Mode & accessoires", "mini robe")

    assert [row["id"] for row in result.entries] == ["clothing.mini_robe"]


def test_conflicting_alias_is_reported_and_not_sent_as_translation_guidance():
    common = entry("common.lait", ["lait"], fr="lait", derja="7lib")
    category = entry("grocery.lait", ["lait"], fr="lait", derja="7liba", category="grocery_food")
    loader = MemoryVocabularyLoader([common], [], [], [category])

    result = loader.load("Autre", "lait")

    assert result.conflicts
    assert result.entries == []


def test_repository_vocabulary_keeps_category_terms_isolated_and_mini_robe_atomic():
    loader = VocabularyLoader()

    clothing = loader.load("Mode & accessoires", "mini robe")
    restaurant = loader.load("Restauration", "mini robe")

    clothing_ids = {row["id"] for row in clothing.entries}
    restaurant_ids = {row["id"] for row in restaurant.entries}
    assert "clothing.mini_robe_context" in clothing_ids
    assert "clothing.mini_robe_context" not in restaurant_ids
    assert not any("restauration" in row["id"] for row in clothing.entries)


def test_multilingual_dialect_cases_match_only_relevant_vocabulary():
    loader = VocabularyLoader()
    cases = [
        ("Restauration", "زوز بيتزا بالتونة اليوم", "legacy.translation_glossary.035"),
        ("Épicerie & alimentation", "bouteille زيت الزيتون ghodwa", "common.ghodwa"),
        ("Mode & accessoires", "فساتين mini robe", "clothing.mini_robe_context"),
        ("Électronique", "15% sur téléphone ghodwa", "common.ghodwa"),
    ]
    for category, mixed_text, expected_id in cases:
        result = loader.load(category, source_text=mixed_text)
        assert expected_id in {row["id"] for row in result.entries}


def test_shoes_and_pharmacy_have_isolated_category_vocabularies():
    loader = VocabularyLoader()

    shoe = loader.load("Chaussures", "sabbat noir")
    pharmacy = loader.load("Pharmacie", "pharmacie")

    assert "legacy.business_categories.009" in {row["id"] for row in shoe.entries}
    assert "legacy.business_categories.012" in {row["id"] for row in pharmacy.entries}
    assert "legacy.business_categories.012" not in {row["id"] for row in shoe.entries}

