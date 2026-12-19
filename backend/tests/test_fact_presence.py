from app.services.fact_presence import check_facts_present

FACTS = {"facts": {
    "price": None,
    "promotion_mechanic": {"kind": "bundle_price", "bundle_quantity": 3, "bundle_price": 50.0},
    "start_date": None, "end_date": None,
    "unresolved_date_phrase": {"value": "x", "status": "known"},
}}


def _types(texts, source="3 robes b 50 DT"):
    return {(f["language"], f["type"]) for f in check_facts_present(FACTS, texts, source)}


def test_lost_price_and_invented_period_are_flagged():
    found = _types({"fr": "Achetez 2 robes, la 3ème offerte ! Toute la semaine"})
    assert ("fr", "missing_number") in found
    assert ("fr", "period_not_in_offer") in found


def test_currency_not_in_offer_is_flagged():
    assert ("fr", "currency_not_in_offer") in _types({"fr": "3 robes à 50,00 €"})


def test_correct_text_passes():
    assert _types({"fr": "3 robes pour 50 DT chez fripe"}) == set()


def test_quantity_as_word_is_accepted():
    assert _types({"fr": "trois robes pour 50 DT"}) == set()