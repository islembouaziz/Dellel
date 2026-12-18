import json
from datetime import datetime, timezone

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.database as database
from app.database import Base, get_db
from app.main import app
from app.models import (
    Commerce, Generation, Offer, OfferCorrection, OfferText,
    OfferValidationResult, RuleApplication, RuleCandidate,
)
from app.services.analytics_service import correction_analytics, rule_analytics


def _base():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    return engine, sessionmaker(bind=engine)


def _generation(db, merchant_name, category, derja_text):
    commerce = db.query(Commerce).filter_by(name=merchant_name).first()
    if commerce is None:
        commerce = Commerce(name=merchant_name, category=category, city="Tunis")
        db.add(commerce); db.flush()
    offer = Offer(commerce_id=commerce.id, title="Offer", products_json="[]")
    db.add(offer); db.flush()
    generation = Generation(offer_id=offer.id, original_input="synthetic", model_name="test",
                            prompt_version="test", raw_llm_output="{}", duration_s=0)
    db.add(generation); db.flush()
    texts = {"fr": "Offre simple", "ar": "عرض بسيط", "derja": derja_text}
    for language, content in texts.items():
        db.add(OfferText(generation_id=generation.id, language=language, content=content))
    validation = OfferValidationResult(generation_id=generation.id, status="passed", validator_version="test")
    db.add(validation); db.flush()
    return commerce, offer, generation, validation


def _correction(db, records, language, script, status, diff, day=1):
    commerce, offer, generation, validation = records
    row = OfferCorrection(
        generation_id=generation.id, offer_id=offer.id, merchant_id=commerce.id,
        validation_result_id=validation.id, language=language, derja_script=script,
        original_text="before", corrected_text="after", original_tokens_json="[]",
        corrected_tokens_json="[]", token_diff_json=json.dumps(diff), category=commerce.category,
        promotion_type=None, fact_status=status,
        created_at=datetime(2026, 1, day, tzinfo=timezone.utc),
    )
    db.add(row); db.flush()
    return row


def test_correction_analytics_rates_shares_expressions_and_merchant_scope():
    engine, maker = _base()
    with maker() as db:
        first = _generation(db, "private name one", "Cafe", "barcha sghir")
        second = _generation(db, "private name one", "Cafe", "مرحبا")
        third = _generation(db, "private name two", "Books", "barcha behi")
        _correction(db, first, "fr", None, "safe", [{"kind": "replaced", "before": "bon", "after": "excellent"}], 1)
        _correction(db, first, "derja", "latin", "changed", [{"kind": "replaced", "before": "behi", "after": "mezian"}], 1)
        _correction(db, second, "derja", "arabic", "uncertain", [{"kind": "replaced", "before": "باهية", "after": "مليحة"}], 2)
        data = correction_analytics(db)
        fr = next(row for row in data["correction_rate"]["by_language"] if row["language"] == "fr")
        assert (fr["corrected_generations"], fr["total_generations"], fr["correction_rate"]) == (1, 3, 1 / 3)
        derja_scripts = {row["derja_script"]: row for row in data["correction_rate"]["by_derja_script"]}
        assert derja_scripts["latin"]["corrected_generations"] == 1
        assert derja_scripts["arabic"]["corrected_generations"] == 1
        merchant_fr = {row["merchant_id"]: row for row in data["correction_rate"]["by_merchant"] if row["language"] == "fr"}
        assert merchant_fr[first[0].id]["correction_rate"] == .5
        assert merchant_fr[third[0].id]["correction_rate"] == 0
        statuses = {row["fact_status"]: row for row in data["fact_status_share"]["overall"]}
        assert statuses["safe"]["share"] == statuses["changed"]["share"] == statuses["uncertain"]["share"] == 1 / 3
        assert any(item["original_expr"] == "bon" for item in data["most_corrected_expressions"])
        assert sum(item["fact_change_flags"] for item in data["fact_change_flags_over_time"]) == 2
        rendered = json.dumps(data)
        assert "private name one" not in rendered and "private name two" not in rendered
    engine.dispose()


def test_empty_analytics_has_zero_rates_and_no_personal_fields():
    engine, maker = _base()
    with maker() as db:
        correction_data = correction_analytics(db)
        rules_data = rule_analytics(db)
        assert all(row["correction_rate"] == 0 for row in correction_data["correction_rate"]["by_language"])
        assert correction_data["fact_status_share"]["total_corrections"] == 0
        assert correction_data["most_corrected_expressions"] == []
        assert rules_data["rule_applications"]["hit_rate"] == 0
        assert all(item["count"] == 0 for item in rules_data["candidate_funnel"])
    engine.dispose()


def test_rule_funnel_revert_rates_reasons_and_threshold_flag():
    engine, maker = _base()
    with maker() as db:
        commerce = Commerce(name="not returned", category="Cafe", city="Tunis")
        db.add(commerce); db.flush()
        for index, status in enumerate(("candidate", "approved", "rejected", "contradicted")):
            db.add(RuleCandidate(candidate_key=f"key-{index}", language="fr", category="Cafe",
                scope="global", original_expr="a", corrected_expr="b", left_context_json="[]",
                right_context_json="[]", occurrence_count=2, distinct_merchants=1, confidence=.1,
                status=status, supporting_correction_ids_json="[]"))
        db.flush()
        candidate = db.query(RuleCandidate).filter_by(status="candidate").one()
        gen_records = _generation(db, "not returned", "Cafe", "barcha")
        for outcome, reason in (("kept", None), ("reverted", "new_guardrail_alert"), ("skipped_protected", None)):
            db.add(RuleApplication(generation_id=gen_records[2].id, rule_candidate_id=candidate.id,
                language="fr", start=0, end=1, before_text="a", after_text="b", outcome=outcome,
                revert_reason=reason, pre_rule_text="a"))
        db.flush()
        result = rule_analytics(db)
        funnel = {item["status"]: item["count"] for item in result["candidate_funnel"]}
        assert funnel == {"candidate": 1, "approved": 1, "rejected": 1, "contradicted": 1, "disabled": 0}
        assert result["candidates"][0]["below_threshold"] is True
        assert result["rule_applications"]["hit_rate"] == 2 / 3
        assert result["rule_applications"]["revert_rate"] == .5
        assert result["rule_applications"]["revert_reasons"] == [{"reason": "new_guardrail_alert", "count": 1}]
        assert "not returned" not in json.dumps(result)
    engine.dispose()


def test_analytics_endpoints_are_open_and_migration_adds_revert_reason(monkeypatch):
    engine, maker = _base()
    def override_db():
        session = maker()
        try:
            yield session
        finally:
            session.close()
    app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(app) as client:
            assert client.get("/analytics/corrections").status_code == 200
            assert client.get("/analytics/rules").status_code == 200
    finally:
        app.dependency_overrides.clear()
    engine.dispose()

    legacy = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    with legacy.begin() as connection:
        connection.exec_driver_sql("CREATE TABLE rule_applications (id INTEGER PRIMARY KEY)")
    monkeypatch.setattr(database, "engine", legacy)
    database.ensure_rule_application_columns()
    assert "revert_reason" in {column["name"] for column in inspect(legacy).get_columns("rule_applications")}
    legacy.dispose()
