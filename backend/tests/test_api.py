import json
from datetime import date
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.schemas import (ClaimFinding, EvidenceFact, ExtractedOffer, OfferFactLedger,
                         OfferTextValidation, OfferTexts, PromotionMechanic)
from app.services.date_resolver import resolve_relative_dates
from app.services.guardrails import check_rules

VALIDATION_PASSED = {"response": json.dumps({"status": "passed", "findings": []})}


@pytest.fixture()
def client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def test_resolve_relative_dates_weekend():
    ref = date(2026, 12, 17)
    offer = ExtractedOffer(
        title="Promo Pizza",
        products=["Pizza"],
        relative_date_text="ce week-end",
    )
    resolved = resolve_relative_dates(offer, ref)
    assert resolved.status == "resolved"
    assert resolved.matched_phrase == "ce week-end"
    assert resolved.start == date(2026, 12, 19)
    assert resolved.end == date(2026, 12, 20)


def test_guardrails_rules():
    offer = ExtractedOffer(
        title="2 pizzas achetées = 1 offerte",
        products=["Pizza"],
        discount="2 achetées = 1 offerte",
        conditions="Valable pour tout achat de 2 pizzas",
    )
    texts = OfferTexts(
        fr="Profitez du meilleur prix : 2 pizzas achetées = 1 gratuit ! Offre à 15 DT.",
        ar="أرخص بيتزا! اشتر 2 واحصل على 1 مجانا",
        derja="اشري 2 بيتزا وخذ وحدة هدية!",
    )
    alerts = check_rules("2 pizzas achetées 1 offerte", offer, texts)
    types = {a.type for a in alerts}
    assert "misleading" in types
    assert "unsupported" in types
    assert any("15" in a.evidence for a in alerts)


def test_fact_ledger_rejects_ungrounded_product_price_and_mechanic():
    ledger = OfferFactLedger(
        products=[EvidenceFact(value="robe", source_span="robe", status="known")],
        price=EvidenceFact(value=50, source_span="50 euros", status="known"),
        mechanic=EvidenceFact(
            value=PromotionMechanic(kind="buy_x_get_y", buy_quantity=2, get_quantity=1,
                                    original_expression="2 achetées 1 offerte"),
            source_span="2 achetées 1 offerte",
            status="known",
        ),
    ).grounded("3 robes à 50 DT")

    assert ledger.products[0].value == "robe"
    assert ledger.products[0].status == "known"
    assert ledger.price.value is None and ledger.price.status == "unknown"
    assert ledger.mechanic.value is None and ledger.mechanic.status == "unknown"


def test_fact_ledger_converts_typed_mechanic_for_legacy_consumers():
    ledger = OfferFactLedger(
        products=[EvidenceFact(value="pizzas", source_span="pizzas", status="known")],
        mechanic=EvidenceFact(
            value=PromotionMechanic(kind="percent_off", percent=20, original_expression="20%"),
            source_span="20%", status="known",
        ),
    ).grounded("20% sur pizzas")
    offer = ledger.to_legacy_offer()

    assert offer.products == ["pizzas"]
    assert offer.discount == "20%"
    assert offer.fact_ledger is ledger


def test_generation_facts_drop_resolved_source_date_and_external_examples():
    from app.services.llm_service import build_immutable_facts

    ledger = OfferFactLedger(
        date_phrase=EvidenceFact(value="ghodwa", source_span="ghodwa", status="known")
    )
    offer = ExtractedOffer(
        products=["robe"], start_date=date(2026, 12, 18), end_date=date(2026, 12, 18),
        relative_date_text="ghodwa", fact_ledger=ledger,
    )
    facts = build_immutable_facts(offer, {"name": "Shop", "category": "Mode"})

    assert facts["facts"]["start_date"] == "2026-12-18"
    assert facts["facts"]["end_date"] == "2026-12-18"
    assert "unresolved_date_phrase" not in facts["facts"]
    assert "relative_date_text" not in facts["facts"]


def test_full_offer_lifecycle_with_retry(client):
    r = client.post(
        "/commerces",
        json={"name": "Pizzeria Medina", "category": "Restauration", "city": "Tunis"},
    )
    assert r.status_code == 201
    commerce_id = r.json()["id"]

    extract_valid = json.dumps(
        {
            "title": "pizza margherita",
            "products": ["pizza margherita"],
            "price": None,
            "discount": "2 pizza margherita achetées 1 offerte",
            "start_date": None,
            "end_date": None,
            "relative_date_text": None,
            "conditions": "Sur place uniquement",
        }
    )
    texts_valid = json.dumps(
        {
            "fr": "2 Pizza Margherita achetées = 1 offerte sur place uniquement.",
            "ar": "عرض بيتزا مارغريتا: اشتر 2 واحصل على 1 هدية في المحل فقط.",
            "derja": "اشري زوز بيتزا مارغريتا وخذ وحدة هدية على عين المكان.",
        }
    )

    calls = iter(
        [
            {"response": "{invalid json"},
            {"response": extract_valid},
            {"response": texts_valid},
            VALIDATION_PASSED,
            VALIDATION_PASSED,
        ]
    )

    with patch("app.services.llm_service.ollama.generate", side_effect=lambda **_kw: next(calls)):
        gen_resp = client.post(
            "/offers/generate",
            json={
                "commerce_id": commerce_id,
                "user_text": "2 pizza margherita achetées 1 offerte sur place",
                "ref_date": "2026-12-17",
            },
        )

    assert gen_resp.status_code == 201
    offer = gen_resp.json()
    offer_id = offer["id"]
    assert offer["status"] == "draft"
    assert set(offer["missing_fields"]) == {"start_date", "end_date"}
    assert offer["texts"]["derja"] is not None

    bad_approve = client.put(f"/offers/{offer_id}/approve")
    assert bad_approve.status_code == 422
    assert "start_date" in bad_approve.json()["detail"]["missing_fields"]

    with patch("app.services.llm_service.ollama.generate", return_value=VALIDATION_PASSED):
        upd_resp = client.put(
            f"/offers/{offer_id}",
            json={"start_date": "2026-12-19", "end_date": "2026-12-20"},
        )
    assert upd_resp.status_code == 200
    updated = upd_resp.json()
    assert updated["missing_fields"] == []
    assert len(updated["validation_logs"]) == 2

    app_resp = client.put(f"/offers/{offer_id}/approve")
    assert app_resp.status_code == 200
    approved = app_resp.json()
    assert approved["status"] == "approved"
    assert approved["approved_at"] is not None

    locked_resp = client.put(
        f"/offers/{offer_id}",
        json={"title": "Modification après validation"},
    )
    assert locked_resp.status_code == 409

    hist_resp = client.get(f"/offers?commerce_id={commerce_id}&status=approved")
    assert hist_resp.status_code == 200
    assert len(hist_resp.json()) == 1


# ---------------------------------------------------------------- v2 additions
def test_guardrail_allows_derived_third_item():
    """'2 achetées = 1 offerte' -> '3ème' is 2+1, not an invented number."""
    offer = ExtractedOffer(
        title="Pizza thon, 2 achetées = 1 offerte, ce week-end",
        products=["pizza thon"],
        discount="2 achetées = 1 offerte",
    )
    texts = OfferTexts(
        fr="🍕 Offre spéciale chez Pizza House !\nPour 2 pizzas au thon achetées, la 3ème est offerte.",
        ar="🍕 عرض خاص من Pizza House!\nعند شراء بيتزتين بالتونة، تحصل على الثالثة هدية.",
        derja="🍕 عرض خاص عند Pizza House!\nاشري زوز بيتزا تونة وخوذ التالتة هدية.",
    )
    alerts = check_rules("pizza thon 2 achetées 1 offerte ce week-end", offer, texts)
    assert [a for a in alerts if a.type == "unsupported"] == []


def test_guardrail_still_flags_wrong_rank_and_arabic_digits():
    offer = ExtractedOffer(products=["pizza"], discount="2 achetées = 1 offerte")
    texts = OfferTexts(fr="la 4ème est offerte", ar="الرابعة ٤ هدية", derja="x")
    nums = {a.evidence for a in check_rules("2 achetées 1 offerte", offer, texts) if a.type == "unsupported"}
    assert nums == {"4"}


@pytest.mark.parametrize(
    "expr,start,end",
    [
        ("الويكاند", date(2026, 12, 19), date(2026, 12, 20)),
        ("غدوة", date(2026, 12, 18), date(2026, 12, 18)),
        ("اليوم", date(2026, 12, 17), date(2026, 12, 17)),
        ("lyoma", date(2026, 12, 17), date(2026, 12, 17)),
        ("ken lyoma akahaw", date(2026, 12, 17), date(2026, 12, 17)),
        ("بعد غدوة", date(2026, 12, 19), date(2026, 12, 19)),
        ("السيمانة الجاية", date(2026, 12, 21), date(2026, 12, 27)),
    ],
)
def test_resolve_arabic_and_derja_dates(expr, start, end):
    offer = ExtractedOffer(title="t", products=["p"], relative_date_text=expr)
    resolved = resolve_relative_dates(offer, date(2026, 12, 17))
    assert resolved.status == "resolved"
    assert (resolved.start, resolved.end) == (start, end)


def test_unrecognized_relative_date_is_explicitly_unresolved():
    offer = ExtractedOffer(title="t", products=["p"], relative_date_text="jem3a jeya")
    resolved = resolve_relative_dates(offer, date(2026, 12, 17))
    assert resolved.status == "unresolved"
    assert resolved.matched_phrase == "jem3a jeya"
    assert resolved.start is None and resolved.end is None


def test_prompts_fill_placeholders_and_keep_json_braces():
    from app.services import llm_service

    out = llm_service._prompt(
        "generate_texts", offer='{"title": "X"}', commerce='{"name": "Pizza House"}'
    )
    assert "{offer}" not in out and "{commerce}" not in out
    assert '{"fr": "..."' in out  # literal braces from the prompt file survive
    out = llm_service._prompt("extract_offer", ref_date="2026-12-17", commerce="c", text="t")
    assert "{ref_date}" not in out and "{text}" not in out


def test_delete_offer(client):
    commerce_id = client.post(
        "/commerces", json={"name": "Pizza House", "category": "Restauration", "city": "Tunis"}
    ).json()["id"]
    extract = json.dumps(
        {"title": "Pizza thon", "products": ["pizza thon"], "price": None,
         "discount": "2 achetées = 1 offerte", "start_date": None, "end_date": None,
         "relative_date_text": "ce week-end", "conditions": None}
    )
    texts = json.dumps({"fr": "a", "ar": "b", "derja": "c"})
    calls = iter([{"response": extract}, {"response": texts}, VALIDATION_PASSED])
    with patch("app.services.llm_service.ollama.generate", side_effect=lambda **_kw: next(calls)):
        offer_id = client.post(
            "/offers/generate",
            json={"commerce_id": commerce_id, "user_text": "pizza thon 2 achetées 1 offerte ce week-end",
                  "ref_date": "2026-12-17"},
        ).json()["id"]

    assert client.delete(f"/offers/{offer_id}").status_code == 204
    assert client.get(f"/offers/{offer_id}").status_code == 404
    assert client.get("/offers").json() == []
    assert client.delete(f"/offers/{offer_id}").status_code == 404


def test_approved_multilingual_correction_is_not_reused_without_validation(client):
    commerce_id = client.post(
        "/commerces",
        json={"name": "Mode Test", "category": "Mode & accessoires", "city": "Tunis"},
    ).json()["id"]
    user_text = "25% sur les vêtements femme jusqu'à dimanche"
    extraction = json.dumps({
        "title": "vêtements femme",
        "products": ["vêtements femme"],
        "price": None,
        "discount": "25%",
        "start_date": None,
        "end_date": None,
        "relative_date_text": "jusqu'à dimanche",
        "conditions": None,
    }, ensure_ascii=False)
    generated_texts = json.dumps({
        "fr": "Réduction 25% vêtements femme",
        "ar": "خصم 25 بالمئة",
        "derja": "تخفيض 25 بالمئة",
    }, ensure_ascii=False)
    calls = iter([{"response": extraction}, {"response": generated_texts}, VALIDATION_PASSED])
    with patch("app.services.llm_service.ollama.generate", side_effect=lambda **_kw: next(calls)):
        first = client.post(
            "/offers/generate",
            json={"commerce_id": commerce_id, "user_text": user_text, "ref_date": "2026-12-18"},
        ).json()

    corrected = {
        "fr": "25 % de réduction sur les vêtements pour femmes",
        "ar": "خصم 25 بالمئة على ملابس النساء",
        "derja": "تخفيض 25% على حوايج النساء",
    }
    with patch("app.services.llm_service.ollama.generate", return_value=VALIDATION_PASSED):
        assert client.put(f"/offers/{first['id']}", json={"texts": corrected}).status_code == 200
    assert client.put(f"/offers/{first['id']}/approve").status_code == 200

    fresh_texts = json.dumps({
        "fr": "Nouveau texte à vérifier",
        "ar": "نص جديد للمراجعة",
        "derja": "نص جديد للمراجعة",
    }, ensure_ascii=False)
    repeat_calls = iter([{"response": extraction}, {"response": fresh_texts}, VALIDATION_PASSED])
    with patch("app.services.llm_service.ollama.generate", side_effect=lambda **_kw: next(repeat_calls)):
        repeated = client.post(
            "/offers/generate",
            json={"commerce_id": commerce_id, "user_text": user_text, "ref_date": "2026-12-18"},
        )
    assert repeated.status_code == 201
    assert repeated.json()["texts"]["fr"] == "Nouveau texte à vérifier"
    assert repeated.json()["texts"] != corrected

    exported = client.get("/offers/feedback/export").text.splitlines()
    feedback_rows = [json.loads(line) for line in exported]
    assert {row["metadata"]["language"] for row in feedback_rows} == {"fr", "ar", "derja"}


def test_validation_unavailable_is_uncertain_and_blocks_approval(client):
    commerce_id = client.post(
        "/commerces", json={"name": "Shop", "category": "General", "city": "Tunis"}
    ).json()["id"]
    extraction = json.dumps({"title": "x", "products": ["x"], "price": None,
                             "discount": "10%", "start_date": "2026-12-18",
                             "end_date": "2026-12-19", "conditions": None})
    texts = json.dumps({"fr": "10%", "ar": "10%", "derja": "10%"})
    calls = iter([{"response": extraction}, {"response": texts}, RuntimeError("offline")])
    with patch("app.services.llm_service.ollama.generate", side_effect=lambda **_kw: next(calls)):
        result = client.post("/offers/generate", json={
                "commerce_id": commerce_id,
                "user_text": "x 10% from 2026-12-18 to 2026-12-19",
                "ref_date": "2026-12-18"
        }).json()
    assert result["latest_generation"] is not None
    with patch("app.services.llm_service.ollama.generate", side_effect=RuntimeError("offline")):
        edited = client.put(f"/offers/{result['id']}", json={"title": "x"})
    assert edited.status_code == 200
    blocked = client.put(f"/offers/{result['id']}/approve")
    assert blocked.status_code == 422
    assert blocked.json()["detail"]["validation_status"] == "uncertain"


def test_correction_save_checks_original_and_current_facts_without_blocking_save(client):
    commerce_id = client.post(
        "/commerces", json={"name": "Mode", "category": "Clothing", "city": "Tunis"}
    ).json()["id"]
    source = "robes 20% du 2026-12-18 au 2026-12-20"
    extraction = json.dumps({
        "title": "robes", "products": ["robes"], "price": None, "discount": "20%",
        "start_date": "2026-12-18", "end_date": "2026-12-20", "conditions": None,
    })
    texts = json.dumps({"fr": "Robes à -20% jusqu'au 2026-12-20",
                        "ar": "خصم 20% على robes",
                        "derja": "20% réduction 3al robes"}, ensure_ascii=False)
    calls = iter([{"response": extraction}, {"response": texts}, VALIDATION_PASSED])
    with patch("app.services.llm_service.ollama.generate", side_effect=lambda **_kw: next(calls)):
        generated = client.post("/offers/generate", json={
            "commerce_id": commerce_id, "user_text": source, "ref_date": "2026-12-18",
        })
    assert generated.status_code == 201
    offer_id = generated.json()["id"]
    failed_original = OfferTextValidation(
        status="failed",
        findings=[ClaimFinding(type="changed", language="fr", fact="discount", evidence="25%")],
    )
    with (
        patch("app.services.llm_service.validate_offer_texts", return_value=OfferTextValidation(status="passed")),
        patch("app.services.llm_service.validate_offer_texts_against_facts", return_value=failed_original),
    ):
        saved = client.put(f"/offers/{offer_id}", json={"texts": {
            "fr": "Robes à -25% jusqu'au 2026-12-20",
            "ar": "خصم 20% على robes",
            "derja": "20% réduction 3al robes",
        }})
    assert saved.status_code == 200
    assert saved.json()["texts"]["fr"] == "Robes à -25% jusqu'au 2026-12-20"
    assert saved.json()["validation_result"]["status"] == "failed"
    assert any(
        finding.get("scope") == "original_generation"
        for finding in saved.json()["validation_result"]["findings"]
    )


def test_correction_history_requires_explicit_action_and_is_offer_scoped(client):
    commerce_id = client.post(
        "/commerces", json={"name": "Mode", "category": "Clothing", "city": "Tunis"}
    ).json()["id"]
    source = "3 robes b 50.0 DT vendredi du 2026-12-18 au 2026-12-18"
    extraction = json.dumps({
        "title": "robes", "products": ["robes"], "price": None,
        "discount": "3 robes b 50.0 DT", "start_date": "2026-12-18",
        "end_date": "2026-12-18", "conditions": None,
    })
    original_texts = {
        "fr": "3 robes à 50 DT, vendredi",
        "ar": "3 فساتين بـ 50 DT، الجمعة",
        "derja": "3 robes b 50 DT nhar jem3a",
    }
    calls = iter([
        {"response": extraction},
        {"response": json.dumps(original_texts, ensure_ascii=False)},
        VALIDATION_PASSED,
    ])
    with patch("app.services.llm_service.ollama.generate", side_effect=lambda **_kw: next(calls)):
        generated = client.post("/offers/generate", json={
            "commerce_id": commerce_id, "user_text": source, "ref_date": "2026-12-17",
        })
    assert generated.status_code == 201
    offer_id = generated.json()["id"]

    validation_passed = OfferTextValidation(status="passed")
    first_edit = {**original_texts, "fr": "3 robes à 50 DT le vendredi"}
    with (
        patch("app.services.llm_service.validate_offer_texts", return_value=validation_passed),
        patch("app.services.llm_service.validate_offer_texts_against_facts", return_value=validation_passed),
    ):
        plain_save = client.put(f"/offers/{offer_id}", json={"texts": first_edit})
    assert plain_save.status_code == 200
    assert client.get(f"/offers/{offer_id}/corrections").json() == []

    corrected = {
        "fr": "Offre mode : 3 robes à 50 DT, vendredi",
        "ar": "تخفيض على 3 فساتين بـ 50 DT يوم الجمعة",
        "derja": "3 robes b 50 DT jem3a bark",
    }
    with (
        patch("app.services.llm_service.validate_offer_texts", return_value=validation_passed),
        patch("app.services.llm_service.validate_offer_texts_against_facts", return_value=validation_passed),
    ):
        explicit = client.put(f"/offers/{offer_id}", json={
            "texts": corrected, "correction_submission": True,
        })
    assert explicit.status_code == 200
    history = client.get(f"/offers/{offer_id}/corrections")
    assert history.status_code == 200
    rows = history.json()
    assert [row["language"] for row in rows] == ["fr", "ar", "derja"]
    assert all(row["fact_status"] == "safe" for row in rows), [
        (row["language"], row["fact_status"]) for row in rows
    ]
    assert rows[0]["original_text"] == original_texts["fr"]
    assert rows[0]["corrected_text"] == corrected["fr"]
    assert rows[0]["token_diff"]
    assert rows[1]["derja_script"] is None
    assert rows[2]["derja_script"] == "latin"
    assert all(row["validation_result_id"] for row in rows)
    approved = client.put(f"/offers/{offer_id}/approve")
    assert approved.status_code == 200
    linked_rows = client.get(f"/offers/{offer_id}/corrections").json()
    assert all(row["feedback_example_id"] for row in linked_rows)
    assert client.get("/offers/999999/corrections").status_code == 404
