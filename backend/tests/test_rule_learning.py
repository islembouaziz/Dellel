import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.models import Commerce, Generation, Offer, OfferCorrection, OfferValidationResult, RuleCandidate, RuleReviewLog
from app.services.correction_service import tokenize
from app.services.rule_learning import RuleThresholds, extract_rule_candidates


@pytest.fixture()
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    maker = sessionmaker(bind=engine)
    session = maker()
    yield session
    session.close()
    engine.dispose()


def add_correction(db, merchant_name, language, before, after, *, safe=True, category="General", script=None):
    merchant = db.query(Commerce).filter_by(name=merchant_name, category=category).first()
    if merchant is None:
        merchant = Commerce(name=merchant_name, category=category, city="Tunis")
        db.add(merchant); db.flush()
    offer = Offer(commerce_id=merchant.id, title="Offer", products_json="[]")
    db.add(offer); db.flush()
    generation = Generation(offer_id=offer.id, original_input="text", model_name="test",
                            prompt_version="test", raw_llm_output="{}", duration_s=0)
    db.add(generation); db.flush()
    validation = OfferValidationResult(generation_id=generation.id, status="passed", validator_version="test")
    db.add(validation); db.flush()
    correction = OfferCorrection(
        generation_id=generation.id, offer_id=offer.id, merchant_id=merchant.id,
        validation_result_id=validation.id, language=language, derja_script=script,
        original_text=before, corrected_text=after,
        original_tokens_json=json.dumps(tokenize(before), ensure_ascii=False),
        corrected_tokens_json=json.dumps(tokenize(after), ensure_ascii=False),
        token_diff_json="[]", category=category, promotion_type=None,
        fact_status="safe" if safe else "changed",
    )
    db.add(correction); db.flush()
    return correction


def test_extracts_only_repeated_safe_phrase_replacements_and_is_idempotent(db):
    add_correction(db, "M1", "fr", "Le service est bon", "Le service est excellent")
    add_correction(db, "M1", "fr", "Le service est bon", "Le service est excellent")
    add_correction(db, "M1", "fr", "Le service est bon", "Le service est excellent", safe=False)
    result = extract_rule_candidates(db, RuleThresholds(merchant_occurrences=2, global_occurrences=9, global_merchants=3))
    assert result["created"] == 1
    row = db.query(RuleCandidate).one()
    assert row.scope == "merchant"
    assert row.occurrence_count == 2
    assert json.loads(row.supporting_correction_ids_json)
    assert extract_rule_candidates(db, RuleThresholds(2, 9, 3))["created"] == 0
    db.refresh(row)
    assert row.occurrence_count == 2
    assert db.query(RuleCandidate).count() == 1


def test_language_derja_script_and_category_are_partitioned(db):
    for merchant in ("M1", "M2"):
        add_correction(db, merchant, "derja", "service behi", "service mezian", category="Cafe", script="latin")
    for merchant in ("M1", "M2"):
        add_correction(db, merchant, "derja", "خدمة باهية", "خدمة مليحة", category="Cafe", script="arabic")
    for merchant in ("M1", "M2"):
        add_correction(db, merchant, "fr", "service bon", "service excellent", category="Cafe")
    result = extract_rule_candidates(db, RuleThresholds(2, 2, 2))
    assert result["eligible"] == 3  # only global candidates meet two-occurrence support
    partitions = {(x.language, x.derja_script) for x in db.query(RuleCandidate).all()}
    assert partitions == {("derja", "latin"), ("derja", "arabic"), ("fr", None)}


def test_global_threshold_requires_distinct_merchants(db):
    for merchant in ("M1", "M2"):
        add_correction(db, merchant, "fr", "service bon", "service excellent")
    result = extract_rule_candidates(db, RuleThresholds(merchant_occurrences=3, global_occurrences=2, global_merchants=2))
    assert result["eligible"] == 1
    row = db.query(RuleCandidate).one()
    assert row.scope == "global" and row.distinct_merchants == 2


def test_numbers_dates_products_and_mechanics_are_excluded(db):
    # Each correction is marked safe to prove the extractor also independently
    # screens edits before proposing reusable wording.
    rows = [
        add_correction(db, "M1", "fr", "service bon", "service 2 bon"),
        add_correction(db, "M1", "fr", "service aujourd'hui", "service demain"),
        add_correction(db, "M1", "fr", "robe jolie", "jupe jolie"),
        add_correction(db, "M1", "fr", "offre promo", "offre spéciale"),
    ]
    for row in rows:
        row.offer.products_json = json.dumps(["robe"])
    extract_rule_candidates(db, RuleThresholds(1, 1, 1))
    assert db.query(RuleCandidate).count() == 0


def test_contradictory_and_reverse_feedback_is_flagged(db):
    for merchant in ("M1", "M2"):
        add_correction(db, merchant, "fr", "service bon", "service excellent")
        add_correction(db, merchant, "fr", "service bon", "service magnifique")
        add_correction(db, merchant, "fr", "service excellent", "service bon")
    extract_rule_candidates(db, RuleThresholds(2, 2, 2))
    rows = db.query(RuleCandidate).filter(RuleCandidate.scope == "global").all()
    assert len(rows) == 3
    assert {row.status for row in rows} == {"contradicted"}
    assert all(row.confidence < 1 for row in rows)


def test_review_endpoints_and_global_approval_warning(db, monkeypatch):
    candidate = RuleCandidate(candidate_key="x", language="fr", category="General", scope="global",
        original_expr="bon", corrected_expr="excellent", left_context_json="[]", right_context_json="[]",
        occurrence_count=5, distinct_merchants=1, confidence=.5, status="candidate",
        supporting_correction_ids_json="[]")
    contradicted = RuleCandidate(candidate_key="y", language="ar", category="General", scope="merchant",
        merchant_id=None, original_expr="x", corrected_expr="y", left_context_json="[]", right_context_json="[]",
        occurrence_count=2, distinct_merchants=1, confidence=.2, status="contradicted",
        supporting_correction_ids_json="[]")
    approveable = RuleCandidate(candidate_key="z", language="derja", derja_script="latin", category="General",
        scope="merchant", merchant_id=1, original_expr="behi", corrected_expr="mezian",
        left_context_json="[]", right_context_json="[]", occurrence_count=3,
        distinct_merchants=1, confidence=1.0, status="candidate", supporting_correction_ids_json="[]")
    db.add_all([candidate, contradicted, approveable]); db.commit()
    engine = db.get_bind()
    maker = sessionmaker(bind=engine)

    def override_get_db():
        session = maker()
        try:
            yield session
        finally:
            session.close()
    app.dependency_overrides[get_db] = override_get_db
    monkeypatch.setenv("BYMAP_RULE_ADMIN_TOKEN", "test-admin-secret")
    try:
        with TestClient(app) as client:
            response = client.get("/rules/candidates", params={"language": "fr", "scope": "global"})
            assert response.status_code == 200 and len(response.json()) == 1
            unauthorized = client.post(f"/rules/candidates/{candidate.id}/reject", json={}, headers={"X-ByMap-Admin-Token": "wrong"})
            assert unauthorized.status_code == 403
            blocked = client.post(f"/rules/candidates/{candidate.id}/approve", json={"reviewer": "reviewer"}, headers={"X-ByMap-Admin-Token": "test-admin-secret"})
            assert blocked.status_code == 409 and "warning" in blocked.json()["detail"]
            assert client.post(f"/rules/candidates/{contradicted.id}/approve", json={}, headers={"X-ByMap-Admin-Token": "test-admin-secret"}).status_code == 409
            approved = client.post(f"/rules/candidates/{approveable.id}/approve", json={"reviewer": "Ada"}, headers={"X-ByMap-Admin-Token": "test-admin-secret"})
            assert approved.status_code == 200 and approved.json()["candidate"]["status"] == "approved"
            assert client.post(f"/rules/candidates/{candidate.id}/reject", json={"reviewer": "Ada"}, headers={"X-ByMap-Admin-Token": "test-admin-secret"}).status_code == 200
            assert client.post(f"/rules/candidates/{candidate.id}/disable", json={"reviewer": "Ada"}, headers={"X-ByMap-Admin-Token": "test-admin-secret"}).status_code == 200
        db.expire_all()
        assert db.query(RuleReviewLog).count() == 3
        assert db.query(RuleCandidate).filter_by(id=candidate.id).one().status == "disabled"
    finally:
        app.dependency_overrides.clear()


def test_review_writes_fail_when_admin_token_is_unset(db, monkeypatch):
    monkeypatch.delenv("BYMAP_RULE_ADMIN_TOKEN", raising=False)
    maker = sessionmaker(bind=db.get_bind())
    def override_get_db():
        session = maker()
        try:
            yield session
        finally:
            session.close()
    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            assert client.get("/rules/candidates").status_code == 200
            response = client.post("/rules/candidates/123/approve", json={}, headers={"X-ByMap-Admin-Token": "anything"})
            assert response.status_code == 503
    finally:
        app.dependency_overrides.clear()
