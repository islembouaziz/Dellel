import pytest

from app.schemas import ClaimFinding, OfferTexts
from scripts.evaluate import (
    call_with_token_repeat_retry, cross_language_parity, date_checks,
    paired_delta_summary, summarize_repeats,
)


def test_cross_language_metric_is_parity_not_empty_findings():
    findings = [
        ClaimFinding(type="omitted", language=lang, fact="start_date", evidence=f"date missing in {lang}")
        for lang in ("fr", "ar", "derja")
    ]
    consistent, signatures = cross_language_parity(findings)
    assert consistent is True
    assert len({tuple(value) for value in signatures.values()}) == 1
    inconsistent, _ = cross_language_parity(findings[:2])
    assert inconsistent is False


def test_date_metric_checks_each_language_and_handles_no_date_offer():
    known = date_checks(
        OfferTexts(fr="Offre valable ce week-end", ar="عرض القهوة", derja="café behi"),
        {"start_date": "2026-12-19", "end_date": "2026-12-20"}, "2026-12-17",
    )
    assert len(known) == 3
    assert known[0]["valid"] is True
    assert known[1]["valid"] is False
    unknown = date_checks(OfferTexts(fr="Offre simple", ar="عرض بسيط", derja="offre behia"),
                          {"start_date": None, "end_date": None}, "2026-12-17")
    assert all(item["valid"] for item in unknown)


def test_date_metric_accepts_literal_and_rejects_changed_literal():
    correct = date_checks(OfferTexts(fr="Le 19/12/2026", ar="", derja=""),
        {"start_date": "2026-12-19", "end_date": "2026-12-20"}, "2026-12-17")
    changed = date_checks(OfferTexts(fr="Le 22/12/2026", ar="", derja=""),
        {"start_date": "2026-12-19", "end_date": "2026-12-20"}, "2026-12-17")
    assert correct[0]["valid"] is True
    assert changed[0]["valid"] is False


def test_retry_is_bounded_and_returns_clear_exhaustion_message():
    calls = 0
    def transient(*_args, **_kwargs):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("prediction aborted, token repeat limit reached")
        return "ok", 0.25
    assert call_with_token_repeat_retry(transient, retries=1)("p", None, .0, 5) == ("ok", .25)
    assert calls == 2

    calls = 0
    def always_fails(*_args, **_kwargs):
        nonlocal calls
        calls += 1
        raise RuntimeError("prediction aborted, token repeat limit reached")
    with pytest.raises(RuntimeError, match="after 2 attempts.*case was skipped"):
        call_with_token_repeat_retry(always_fails, retries=1)("p", None, .0, 5)
    assert calls == 2


def test_repeat_summary_reports_mean_spread_and_paired_delta():
    cases = [{"id": "x", "expected_alert_types": []}]
    rows = [
        {"id": "x", "repeat": 1, "status": "ok", "duration_s": 2,
         "metrics": {"field_correct": 4, "field_total": 5, "missing_correct": 1,
                     "has_invention": 0, "misleading_detected": 0, "omitted_facts": 1,
                     "invented_claims": 0, "changed_mechanics": 0, "date_correct": 3,
                     "date_total": 3, "cross_language_consistent": 1,
                     "cross_language_total": 1}},
        {"id": "x", "repeat": 2, "status": "ok", "duration_s": 4,
         "metrics": {"field_correct": 5, "field_total": 5, "missing_correct": 1,
                     "has_invention": 0, "misleading_detected": 0, "omitted_facts": 0,
                     "invented_claims": 0, "changed_mechanics": 0, "date_correct": 2,
                     "date_total": 3, "cross_language_consistent": 1,
                     "cross_language_total": 1}},
    ]
    summary = summarize_repeats(rows, cases, 2)
    assert summary["mean_and_spread"]["average_duration_s"]["mean"] == 3
    assert summary["mean_and_spread"]["average_duration_s"]["stddev"] == 1
    delta = paired_delta_summary({"repeat_summary": summary}, {"repeat_summary": summary})
    assert delta["metrics"]["field_accuracy_pct"]["mean_delta_on_minus_off"] == 0
