import pytest
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models import Commerce, DerjaFeedbackExample, Generation, Offer, OfferValidationResult
from app.services.correction_service import (
    assess_correction_fact_status,
    derja_script,
    diff_tokens,
    rebuild_from_tokens,
    tokenize,
)


@pytest.mark.parametrize(
    "text",
    [
        "L’offre: 3 robes à 50 DT.",
        "تخفيض ٢٠٪ على القهوة اليوم",
        "3 robes b 50 DT jem3a jeya",
        "3 فساتين b 50 DT يوم الجمعة",
    ],
)
def test_multilingual_tokenizer_preserves_surface_offsets(text):
    result = tokenize(text)
    assert result
    assert rebuild_from_tokens(text, result) == text
    assert all(0 <= token["start"] < token["end"] <= len(text) for token in result)


@pytest.mark.parametrize(
    "original,corrected,kind",
    [
        ("robe rouge", "robe bleue", "replaced"),
        ("robe rouge", "robe", "deleted"),
        ("robe", "robe neuve", "added"),
        ("trois robes", "robes trois", "reordered"),
    ],
)
def test_token_diff_classifies_changes_like_frontend(original, corrected, kind):
    changes = diff_tokens(tokenize(original), tokenize(corrected))
    assert changes[0]["kind"] == kind


def _facts():
    return {
        "reference_date": "2026-12-17",
        "facts": {
            "title": "robes",
            "products": ["robes"],
            "price": 50.0,
            "promotion_mechanic": {
                "kind": "buy_x_get_y", "buy_quantity": 3, "get_quantity": 1,
            },
            "start_date": "2026-12-18",
            "end_date": "2026-12-18",
            "conditions": "en magasin",
        },
    }


@pytest.mark.parametrize(
    "language,text",
    [
        ("fr", "3 robes à 60 DT, vendredi"),
        ("ar", "٣ فساتين بـ ٦٠ دينار يوم الجمعة"),
        ("derja", "3 robes b 60 DT nhar jem3a"),
    ],
)
def test_price_changes_are_rejected_in_all_languages(language, text):
    assert assess_correction_fact_status(
        text, _facts(), _facts(), "passed", [], language
    ) == "changed"


@pytest.mark.parametrize(
    "language,text",
    [
        ("fr", "5 robes à 50 DT, vendredi"),
        ("ar", "٥ فساتين بـ ٥٠ دينار يوم الجمعة"),
        ("derja", "5 robes b 50 DT nhar jem3a"),
    ],
)
def test_quantity_changes_are_rejected_in_all_languages(language, text):
    assert assess_correction_fact_status(
        text, _facts(), _facts(), "passed", [], language
    ) == "changed"


@pytest.mark.parametrize(
    "language,text",
    [
        ("fr", "3 robes à 50 DT, samedi"),
        ("ar", "٣ فساتين بـ ٥٠ دينار يوم السبت"),
        ("derja", "3 robes b 50 DT nhar sabt"),
    ],
)
def test_changed_date_words_are_rejected_in_all_languages(language, text):
    assert assess_correction_fact_status(
        text, _facts(), _facts(), "passed", [], language
    ) == "changed"


def test_arabic_indic_digits_and_derja_script_are_normalized():
    assert assess_correction_fact_status(
        "٣ robes b ٥٠ DT nhar jem3a", _facts(), _facts(), "passed", [], "derja"
    ) == "safe"
    assert derja_script("مرحبا") == "arabic"
    assert derja_script("marhba") == "latin"
    assert derja_script("مرحبا marhba") == "mixed"
    assert derja_script("123") is None


def test_all_latin_derja_is_latin_and_mixed_requires_both_scripts():
    assert derja_script("barcha barcha sghir kbira jdid") == "latin"
    assert derja_script("بَرْشَا barcha") == "mixed"
    assert derja_script("بَرْشَا") == "arabic"


def test_uncertain_validation_never_marks_correction_safe():
    assert assess_correction_fact_status(
        "3 robes b 50 DT nhar jem3a", _facts(), _facts(), "uncertain", [], "derja"
    ) == "uncertain"


def test_unresolvable_date_words_are_uncertain():
    facts = _facts()
    facts["facts"]["start_date"] = None
    facts["facts"]["end_date"] = None
    assert assess_correction_fact_status(
        "3 robes b 50 DT jem3a", facts, facts, "passed", [], "derja"
    ) == "uncertain"


def test_correction_table_is_added_to_existing_database_without_rewriting_feedback():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    legacy_tables = [table for table in Base.metadata.sorted_tables if table.name != "offer_corrections"]
    Base.metadata.create_all(engine, tables=legacy_tables)
    with Session(engine) as session:
        merchant = Commerce(name="Merchant", category="General", city="Tunis")
        session.add(merchant)
        session.flush()
        offer = Offer(commerce_id=merchant.id, title="Offer")
        session.add(offer)
        session.flush()
        generation = Generation(
            offer_id=offer.id, original_input="offer", model_name="local",
            prompt_version="v1", raw_llm_output="{}", duration_s=0,
        )
        session.add(generation)
        session.flush()
        validation = OfferValidationResult(
            generation_id=generation.id, status="passed", validator_version="test"
        )
        session.add(validation)
        session.add(DerjaFeedbackExample(
            offer_id=offer.id, generation_id=generation.id, original_input="offer",
            category="General", generated_derja="old", corrected_derja="new",
            model_name="local", prompt_version="v1",
        ))
        session.commit()
        existing_feedback_id = session.query(DerjaFeedbackExample.id).scalar()

    Base.metadata.create_all(engine)
    assert inspect(engine).has_table("offer_corrections")
    with Session(engine) as session:
        assert session.query(DerjaFeedbackExample.id).scalar() == existing_feedback_id
        assert session.query(DerjaFeedbackExample).count() == 1
    engine.dispose()
