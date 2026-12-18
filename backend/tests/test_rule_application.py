import json

import pytest
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models import Commerce, Generation, Offer, RuleApplication, RuleCandidate
from app.schemas import ExtractedOffer, OfferTextValidation, OfferTexts
from app.services import llm_service, rule_application_service
from app.services.offer_service import generate_offer_pipeline
from app.services.rule_application_service import apply_approved_rules


@pytest.fixture()
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()


def merchant(db, name="Shop", category="General"):
    row = Commerce(name=name, category=category, city="Tunis")
    db.add(row); db.flush()
    return row


def candidate(db, phrase, replacement, *, language="fr", script=None, scope="global",
              merchant_id=None, category="General", left=None, right=None):
    row = RuleCandidate(
        candidate_key=f"{phrase}-{replacement}-{language}-{script}-{scope}-{merchant_id}",
        language=language, derja_script=script, category=category, scope=scope,
        merchant_id=merchant_id, original_expr=phrase, corrected_expr=replacement,
        left_context_json=json.dumps(left or []), right_context_json=json.dumps(right or []),
        occurrence_count=5, distinct_merchants=3, confidence=1.0, status="approved",
        supporting_correction_ids_json="[]",
    )
    db.add(row); db.flush()
    return row


def base_offer():
    return ExtractedOffer(title="Promotion", products=["robe"], price=50,
                          discount=None, conditions="en magasin")


def snapshot():
    return {"reference_date": "2026-12-17", "facts": {
        "title": "Promotion", "products": ["robe"], "price": 50,
        "promotion_mechanic": None, "start_date": None, "end_date": None,
        "conditions": "en magasin",
    }}


def test_merchant_precedence_no_chaining_and_context(db):
    shop = merchant(db)
    candidate(db, "bon", "excellent", left=["service", "est"])
    merchant_rule = candidate(db, "bon", "bien", scope="merchant", merchant_id=shop.id,
                              left=["service", "est"])
    candidate(db, "bien", "parfait")
    texts = OfferTexts(fr="Le service est bon", ar="Ø§Ù„Ø®Ø¯Ù…Ø© Ø¬ÙŠØ¯Ø©", derja="service behi")
    result = apply_approved_rules(db, texts, base_offer(), snapshot(), "texte", "General", shop.id)
    assert result.texts.fr == "Le service est bien"
    assert result.adjusted_languages == {"fr"}
    assert [row["rule"].id for row in result.records if row["outcome"] == "kept"] == [merchant_rule.id]


def test_full_token_matching_and_language_script_isolation(db):
    shop = merchant(db)
    candidate(db, "robe", "jupe")
    candidate(db, "behi", "mezian", language="derja", script="latin")
    candidate(db, "باهية", "مليحة", language="derja", script="arabic")
    texts = OfferTexts(fr="beaucoup", ar="باهية", derja="behi")
    result = apply_approved_rules(db, texts, base_offer(), snapshot(), "", "General", shop.id)
    assert result.texts.fr == "beaucoup"  # no substring match inside "beaucoup"
    assert result.texts.ar == "باهية"  # Arabic text cannot use Derja rules
    assert result.texts.derja == "mezian"
    assert result.adjusted_languages == {"derja"}


def test_product_number_date_currency_and_mechanic_spans_are_skipped(db):
    shop = merchant(db)
    product = candidate(db, "robe", "jupe")
    number = candidate(db, "50", "60")
    date = candidate(db, "vendredi", "samedi")
    currency = candidate(db, "DT", "EUR")
    mechanic = candidate(db, "gratuit", "offert")
    texts = OfferTexts(fr="robe vendredi 50 DT gratuit", ar="ar", derja="derja")
    result = apply_approved_rules(db, texts, base_offer(), snapshot(), "", "General", shop.id)
    assert result.texts.fr == texts.fr
    assert result.adjusted_languages == set()
    assert {row["outcome"] for row in result.records} == {"skipped_protected"}
    assert {row["rule"].id for row in result.records} == {product.id, number.id, date.id, currency.id, mechanic.id}


def test_new_guardrail_claim_reverts_language(db):
    shop = merchant(db)
    row = candidate(db, "bon", "le meilleur", left=["service", "est"])
    texts = OfferTexts(fr="Le service est bon", ar="ar", derja="derja")
    result = apply_approved_rules(db, texts, base_offer(), snapshot(), "", "General", shop.id)
    assert result.texts.fr == texts.fr
    assert result.records[0]["rule"].id == row.id
    assert result.records[0]["outcome"] == "reverted"


def test_fact_check_failure_reverts_language(db, monkeypatch):
    shop = merchant(db)
    candidate(db, "bon", "excellent", left=["service", "est"])
    monkeypatch.setattr(rule_application_service, "deterministic_fact_status", lambda *_args: "changed")
    texts = OfferTexts(fr="Le service est bon", ar="ar", derja="derja")
    result = apply_approved_rules(db, texts, base_offer(), snapshot(), "", "General", shop.id)
    assert result.texts.fr == texts.fr
    assert result.records[0]["outcome"] == "reverted"


def test_create_all_registers_rule_tables():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    tables = set(inspect(engine).get_table_names())
    assert {"rule_candidates", "rule_review_log", "rule_applications"}.issubset(tables)
    engine.dispose()


@pytest.mark.parametrize("enabled,expected", [("false", "Le service est bon"), ("true", "Le service est excellent")])
def test_generation_flag_and_application_logging(db, monkeypatch, enabled, expected):
    shop = merchant(db)
    candidate(db, "bon", "excellent", left=["service", "est"])
    extracted = base_offer()
    texts = OfferTexts(fr="Le service est bon", ar="العرض", derja="l'offre")
    monkeypatch.setenv("BYMAP_RULE_APPLICATION_ENABLED", enabled)
    monkeypatch.setattr(llm_service, "extract_offer", lambda *_args: (extracted, "{}", 0.01))
    monkeypatch.setattr(llm_service, "generate_texts", lambda *_args, **_kwargs: (texts, json.dumps(texts.model_dump(), ensure_ascii=False), 0.01))
    monkeypatch.setattr(llm_service, "validate_offer_texts", lambda *_args: OfferTextValidation(status="passed", findings=[]))
    generated = generate_offer_pipeline(db, shop, "un texte d'offre")
    assert generated.generations[0].texts[0].content == expected
    logs = db.query(RuleApplication).filter_by(generation_id=generated.generations[0].id).all()
    assert len(logs) == (1 if enabled == "true" else 0)
    if logs:
        assert logs[0].outcome == "kept"
        assert logs[0].pre_rule_text == "Le service est bon"
        assert logs[0].before_text == "bon" and logs[0].after_text == "excellent"
        assert json.loads(generated.generations[0].raw_llm_output)["texts"] == json.dumps(texts.model_dump(), ensure_ascii=False)
