"""General multilingual evidence and validation regression cases."""

import pytest

from app.schemas import EvidenceFact, OfferFactLedger, OfferTextValidation, ClaimFinding, ExtractedOffer
from app.services.guardrails import validation_outcome
from app.schemas import ExtractedOffer, OfferTexts
from app.services import llm_service
from app.services.date_resolver import resolve_relative_dates
from datetime import date
REF = date(2026, 12, 17)  # Thursday

def _res(phrase):
    return resolve_relative_dates(ExtractedOffer(relative_date_text=phrase), REF)

def test_explicit_weekday_resolves():
    r = _res("jusqu'à vendredi")
    assert r.status == "resolved" and r.end == date(2026, 12, 18)

def test_sunday_still_works():
    assert _res("jusqu'à dimanche").end == date(2026, 12, 20)

def test_ambiguous_jom3a_is_not_guessed():
    r = _res("7ata il jom3a jeya")
    assert r.status == "unresolved"
    assert len(r.alternatives) == 2

@pytest.mark.parametrize(
    "source,product,mechanic_span",
    [
        ("تخفيض 20% على القهوة اليوم", "القهوة", "20%"),
        ("20% réduction 3al café lyoma", "café", "20%"),
        ("20% off café, valable lyoma", "café", "20%"),
    ],
)
def test_multilingual_source_spans_are_grounded(source, product, mechanic_span):
    ledger = OfferFactLedger(
        products=[EvidenceFact(value=product, source_span=product, status="known")],
        mechanic=EvidenceFact(value={"kind": "percent_off", "percent": 20},
                              source_span=mechanic_span, status="known"),
    ).grounded(source)
    assert ledger.products[0].status == "known"
    assert ledger.mechanic.status == "known"


def test_conflicting_offer_values_remain_ambiguous():
    ledger = OfferFactLedger(
        price=EvidenceFact(value=None, source_span="10 DT ou 12 DT", status="ambiguous")
    ).grounded("10 DT ou 12 DT")
    assert ledger.price.status == "ambiguous"
    assert ledger.price.value is None


def test_validator_findings_fail_closed_and_keep_language_evidence():
    offer = ExtractedOffer(title="article", products=["article"], discount="20%")
    texts = OfferTexts(fr="25%", ar="20%", derja="20%")
    validation = OfferTextValidation(
        status="failed",
        findings=[ClaimFinding(type="changed", language="fr", fact="promotion mechanic", evidence="25%")],
    )
    status, findings = validation_outcome("article 20%", offer, texts, validation)
    assert status == "failed"
    assert any(item.get("language") == "fr" for item in findings)
    assert validation_outcome("article 20%", offer, texts, None, "offline")[0] == "uncertain"
def test_repeat_limit_retries_then_succeeds(monkeypatch):
    calls = {"n": 0}

    def fake(prompt, schema, temperature, num_predict):
        calls["n"] += 1
        if calls["n"] < 3:
            raise RuntimeError("Token repeat limit reached")
        return "{}", 0.1

    monkeypatch.setattr(llm_service, "_call_once", fake)
    assert llm_service._call("p", None, 0.0, 10)[0] == "{}"
    assert calls["n"] == 3


def test_repeat_limit_gives_clear_error(monkeypatch):
    def fake(*a, **k):
        raise RuntimeError("token repeat limit reached")

    monkeypatch.setattr(llm_service, "_call_once", fake)
    with pytest.raises(llm_service.GenerationUnavailable):
        llm_service._call("p", None, 0.0, 10)


def test_other_errors_are_not_swallowed(monkeypatch):
    def fake(*a, **k):
        raise RuntimeError("connection refused")

    monkeypatch.setattr(llm_service, "_call_once", fake)
    with pytest.raises(RuntimeError):
        llm_service._call("p", None, 0.0, 10)



def test_repeat_limit_retries_then_succeeds(monkeypatch):
    calls = {"n": 0}

    def fake(prompt, schema, temperature, num_predict):
        calls["n"] += 1
        if calls["n"] < 3:
            raise RuntimeError("Token repeat limit reached")
        return "{}", 0.1

    monkeypatch.setattr(llm_service, "_call_once", fake)
    assert llm_service._call("p", None, 0.0, 10)[0] == "{}"
    assert calls["n"] == 3


def test_repeat_limit_gives_clear_error(monkeypatch):
    def fake(*a, **k):
        raise RuntimeError("token repeat limit reached")

    monkeypatch.setattr(llm_service, "_call_once", fake)
    with pytest.raises(llm_service.GenerationUnavailable):
        llm_service._call("p", None, 0.0, 10)


def test_other_errors_are_not_swallowed(monkeypatch):
    def fake(*a, **k):
        raise RuntimeError("connection refused")

    monkeypatch.setattr(llm_service, "_call_once", fake)
    with pytest.raises(RuntimeError):
        llm_service._call("p", None, 0.0, 10)