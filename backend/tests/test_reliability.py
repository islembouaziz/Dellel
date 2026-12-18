"""General multilingual evidence and validation regression cases."""

import pytest

from app.schemas import EvidenceFact, OfferFactLedger, OfferTextValidation, ClaimFinding
from app.services.guardrails import validation_outcome
from app.schemas import ExtractedOffer, OfferTexts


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
