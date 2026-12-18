"""Evaluate the Dellel offer pipeline on the versioned synthetic dataset."""

import argparse
import json
import os
import re
import statistics
import sys
import time
import unicodedata
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = BACKEND_DIR.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.schemas import AlertSchema, ExtractedOffer, missing_fields  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.models import Commerce  # noqa: E402
from app.services import llm_service  # noqa: E402
from app.services.date_resolver import _load_patterns, resolve_relative_dates  # noqa: E402
from app.services.guardrails import run_guardrails  # noqa: E402
from app.services import rule_application_service  # noqa: E402

EVALUATED_FIELDS = ("products", "price", "discount", "start_date", "end_date")
DATE_PATTERNS = _load_patterns()
DATE_LITERAL = re.compile(r"(?<!\d)(\d{4}[-/.]\d{1,2}[-/.]\d{1,2}|\d{1,2}[-/.]\d{1,2}[-/.]\d{4})(?!\d)")


def normalize(value: Any) -> str:
    if value is None:
        return ""
    text = unicodedata.normalize("NFKD", str(value))
    text = "".join(char for char in text if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def field_matches(field: str, actual: Any, expected: Any) -> bool:
    if field == "price":
        if actual is None or expected is None:
            return actual is expected
        return abs(float(actual) - float(expected)) < 0.001
    if field in {"start_date", "end_date"}:
        actual_value = actual.isoformat() if hasattr(actual, "isoformat") else actual
        return actual_value == expected
    if field == "products":
        actual_text = normalize(" ".join(actual or []))
        return all(normalize(product) in actual_text for product in (expected or []))
    return normalize(actual) == normalize(expected)


def cross_language_parity(findings: list[Any]) -> tuple[bool, dict[str, list[str]]]:
    """Compare normalized validator issue signatures across fr/ar/derja.

    This measures parity of identified fact issues, not fluency and not absolute
    correctness (those remain in the claim accuracy metrics).
    """
    signatures: dict[str, set[str]] = {language: set() for language in ("fr", "ar", "derja")}
    for finding in findings:
        language = getattr(finding, "language", None)
        if language in signatures:
            signatures[language].add(f"{finding.type}:{normalize(finding.fact)}")
    rendered = {language: sorted(values) for language, values in signatures.items()}
    return len({tuple(values) for values in rendered.values()}) == 1, rendered


def _parse_date_literal(text: str) -> set[date]:
    found: set[date] = set()
    for match in DATE_LITERAL.finditer(text):
        parts = re.split(r"[-/.]", match.group(1))
        try:
            if len(parts[0]) == 4:
                year, month, day = map(int, parts)
            else:
                day, month, year = map(int, parts)
            found.add(date(year, month, day))
        except ValueError:
            continue
    return found


def date_checks(texts: Any, expected: dict[str, Any], ref_date: str) -> list[dict[str, Any]]:
    """Check each language against expected dates; date-less cases reject date claims."""
    expected_start = date.fromisoformat(expected["start_date"]) if expected.get("start_date") else None
    expected_end = date.fromisoformat(expected["end_date"]) if expected.get("end_date") else None
    reference = date.fromisoformat(ref_date)
    checks = []
    for language in ("fr", "ar", "derja"):
        text = getattr(texts, language)
        literals = _parse_date_literal(text)
        aliases = [kind for kind, pattern in DATE_PATTERNS.items() if pattern.search(text)]
        if literals:
            valid = bool(expected_start or expected_end) and all(
                (expected_start is None or day >= expected_start)
                and (expected_end is None or day <= expected_end) for day in literals
            )
            evidence = [day.isoformat() for day in sorted(literals)]
            status = "literal"
        elif aliases:
            resolved = resolve_relative_dates(
                ExtractedOffer(relative_date_text=text, start_date=expected_start), reference
            )
            valid = (resolved.status == "resolved"
                     and (expected_start is None or resolved.start == expected_start)
                     and (expected_end is None or resolved.end == expected_end))
            evidence = {"matched_phrase": resolved.matched_phrase,
                        "resolved_start": resolved.start.isoformat() if resolved.start else None,
                        "resolved_end": resolved.end.isoformat() if resolved.end else None}
            status = resolved.status
        else:
            valid = expected_start is None and expected_end is None
            evidence = []
            status = "not_present"
        checks.append({"language": language, "valid": bool(valid), "status": status,
                       "expected_start": expected_start.isoformat() if expected_start else None,
                       "expected_end": expected_end.isoformat() if expected_end else None,
                       "evidence": evidence})
    return checks


def call_with_token_repeat_retry(original_call, retries: int = 1):
    """Wrap evaluation calls only; retry only Ollama's token-repeat abort."""
    def wrapped(*args, **kwargs):
        elapsed = 0.0
        for attempt in range(retries + 1):
            try:
                raw, duration = original_call(*args, **kwargs)
                return raw, elapsed + duration
            except Exception as exc:
                elapsed += float(getattr(exc, "duration_s", 0.0))
                if "token repeat limit reached" not in str(exc).casefold():
                    raise
                if attempt >= retries:
                    raise RuntimeError(
                        f"Ollama hit its token repeat limit after {retries + 1} attempts; "
                        "this evaluation case was skipped. Retry later or inspect the local model."
                    ) from exc
        raise AssertionError("unreachable")
    return wrapped


def summarize_repeats(results: list[dict[str, Any]], cases: list[dict[str, Any]], repeats: int) -> dict[str, Any]:
    """Summarize each fixed-seed repeat, then report mean and population spread."""
    expected_by_id = {case["id"]: case for case in cases}
    per_repeat = []
    for repeat in range(1, repeats + 1):
        rows = [item for item in results if item["repeat"] == repeat]
        successful_rows = [item for item in rows if item["status"] == "ok"]
        metric_rows = [item["metrics"] for item in successful_rows]
        sums = lambda name: sum(item.get(name, 0) for item in metric_rows)
        fields = sums("field_total")
        date_total = sums("date_total")
        parity_total = sums("cross_language_total")
        expected_misleading = sum(
            int("misleading" in expected_by_id[item["id"]].get("expected_alert_types", []))
            for item in rows
        )
        duration_values = [item.get("duration_s", 0.0) for item in successful_rows]
        per_repeat.append({
            "repeat": repeat,
            "metrics": {
                "field_accuracy_pct": 100 * sums("field_correct") / fields if fields else 0.0,
                "missing_accuracy_pct": 100 * sums("missing_correct") / max(1, len(rows)),
                "offers_with_invention": sums("has_invention"),
                "misleading_recall_pct": 100 * sums("misleading_detected") / expected_misleading if expected_misleading else 100.0,
                "omitted_facts": sums("omitted_facts"),
                "invented_claims": sums("invented_claims"),
                "changed_mechanics": sums("changed_mechanics"),
                "date_fidelity_pct": 100 * sums("date_correct") / date_total if date_total else 0.0,
                "cross_language_consistency_pct": 100 * sums("cross_language_consistent") / parity_total if parity_total else 0.0,
                "average_duration_s": statistics.mean(duration_values) if duration_values else 0.0,
                "failed_cases": len(rows) - len(successful_rows),
            },
        })
    metric_names = tuple(per_repeat[0]["metrics"]) if per_repeat else ()
    aggregate = {}
    for name in metric_names:
        values = [item["metrics"][name] for item in per_repeat]
        aggregate[name] = {
            "mean": statistics.mean(values) if values else 0.0,
            "stddev": statistics.pstdev(values) if len(values) > 1 else 0.0,
            "min": min(values) if values else 0.0,
            "max": max(values) if values else 0.0,
        }
    return {"repeat_count": repeats, "seed": llm_service.BASE_OPTIONS.get("seed"),
            "spread_definition": "population standard deviation across repeats",
            "per_repeat": per_repeat, "mean_and_spread": aggregate}


def paired_delta_summary(off: dict[str, Any], on: dict[str, Any]) -> dict[str, Any]:
    off_runs = off.get("repeat_summary", {}).get("per_repeat", [])
    on_runs = on.get("repeat_summary", {}).get("per_repeat", [])
    metric_names = set(off_runs[0]["metrics"] if off_runs else {}) & set(on_runs[0]["metrics"] if on_runs else {})
    deltas = {}
    for name in sorted(metric_names):
        paired = [b["metrics"][name] - a["metrics"][name]
                  for a, b in zip(off_runs, on_runs)]
        deltas[name] = {
            "mean_delta_on_minus_off": statistics.mean(paired) if paired else 0.0,
            "stddev_delta": statistics.pstdev(paired) if len(paired) > 1 else 0.0,
            "per_repeat_delta": paired,
        }
    return {"pairing": "same dataset order, repeat index, and Ollama seed",
            "delta_definition": "ON minus OFF", "metrics": deltas}


def render_markdown(summary: dict[str, Any]) -> str:
    rows = [
        ("Cas évalués", f"{summary['successful_cases']}/{summary['total_cases']}"),
        ("Champs correctement extraits", f"{summary['field_accuracy_pct']:.1f} %"),
        ("Champs manquants correctement identifiés", f"{summary['missing_accuracy_pct']:.1f} %"),
        ("Offres avec valeur numérique inventée", str(summary["offers_with_invention"])),
        ("Formulations trompeuses détectées", f"{summary['misleading_recall_pct']:.1f} %"),
        ("Faits omis", str(summary["omitted_facts"])),
        ("Affirmations inventées", str(summary["invented_claims"])),
        ("Mécaniques modifiées", str(summary["changed_mechanics"])),
        ("Fidélité des dates", f"{summary['date_fidelity_pct']:.1f} %"),
        ("Cohérence interlangue", f"{summary['cross_language_consistency_pct']:.1f} %"),
        ("Temps de réponse moyen", f"{summary['average_duration_s']:.2f} s"),
        ("Énergie estimée par offre", f"{summary['estimated_energy_wh_per_offer']:.4f} Wh"),
        ("Coût estimé par offre", f"{summary['estimated_cost_tnd_per_offer']:.6f} TND"),
        ("Coût estimé pour 20 offres/mois", f"{summary['estimated_monthly_cost_tnd']:.6f} TND"),
    ]
    table = "\n".join(f"| {metric} | {value} |" for metric, value in rows)
    return (
        "# Résultats d’évaluation Dellel\n\n"
        f"_Générés le {summary['generated_at']} avec {summary['model']}._\n\n"
        "| Mesure | Résultat |\n|---|---:|\n"
        f"{table}\n\n"
        "## Hypothèses de coût\n\n"
        f"- Puissance moyenne : {summary['power_watts']:.1f} W\n"
        f"- Tarif électrique : {summary['electricity_price_tnd_kwh']:.3f} TND/kWh\n"
        "- L’estimation ne couvre que l’inférence et doit être remplacée par une mesure matérielle.\n"
    )


def render_diagnostics(summary: dict[str, Any], results: list[dict[str, Any]]) -> str:
    output = (
        "\n## Evaluator metric definitions\n\n"
        "Cross-language consistency compares normalized validator issue signatures (type + fact) "
        "across FR, AR, and Derja. It measures parity of validator findings, not translation fluency or "
        "absolute correctness. The previous metric required zero findings, confusing parity with accuracy.\n\n"
        "Date fidelity is checked per output language against expected dates. Offers with no date must "
        "remain without a date. Literal dates and supported date phrases are checked separately. The old "
        "metric counted one validator result per offer rather than checking each language's date text.\n"
    )
    repeat_summary = summary.get("repeat_summary", {})
    if repeat_summary:
        output += "\n## Repeat mean and spread\n\n| Metric | Mean | Std dev | Min | Max |\n|---|---:|---:|---:|---:|\n"
        for name, values in repeat_summary.get("mean_and_spread", {}).items():
            output += f"| {name} | {values['mean']:.2f} | {values['stddev']:.2f} | {values['min']:.2f} | {values['max']:.2f} |\n"
        output += f"\nSeed: {repeat_summary.get('seed')}; repeats: {repeat_summary.get('repeat_count')}. Spread is population standard deviation.\n"
    examples = []
    for item in results:
        failed_dates = [check for check in item.get("date_checks", []) if not check["valid"]]
        parity = item.get("cross_language_parity", {})
        if failed_dates or parity.get("consistent") is False:
            examples.append((item, failed_dates, parity))
    if examples:
        output += "\n## Concrete diagnostic cases\n"
        for item, failed_dates, parity in examples[:5]:
            output += f"\n- **{item['id']}** input: {item.get('source_text', '')}\n"
            for check in failed_dates:
                output += (f"  - {check['language']} date: expected {check['expected_start']}..{check['expected_end']}; "
                           f"observed {check['status']} {check['evidence']}\n")
                output += f"    generated: {item.get('generated_texts', {}).get(check['language'], '')}\n"
            if parity.get("consistent") is False:
                output += f"  - validator issue signatures: {parity.get('issue_signatures_by_language')}\n"
                output += f"  - findings: {parity.get('validator_findings')}\n"
    return output


def render_paired_markdown(off: dict[str, Any], on: dict[str, Any], delta: dict[str, Any]) -> str:
    output = ["# Paired approved-rule evaluation", "",
              f"Same dataset order, seed {off.get('ollama_seed')}, {off.get('repeats_per_case')} repeat(s). Delta = ON minus OFF.", "",
              "| Metric | OFF mean (sd) | ON mean (sd) | Paired delta (sd) |", "|---|---:|---:|---:|"]
    off_metrics = off.get("repeat_summary", {}).get("mean_and_spread", {})
    on_metrics = on.get("repeat_summary", {}).get("mean_and_spread", {})
    for name, change in delta.get("metrics", {}).items():
        before, after = off_metrics[name], on_metrics[name]
        output.append(f"| {name} | {before['mean']:.2f} ({before['stddev']:.2f}) | {after['mean']:.2f} ({after['stddev']:.2f}) | {change['mean_delta_on_minus_off']:.2f} ({change['stddev_delta']:.2f}) |")
    output += ["", "## Run diagnostics", "",
               f"OFF: {off['successful_cases']}/{off['total_cases']} cases; legacy date metric {off['legacy_date_fidelity_pct']:.1f}%, legacy cross-language metric {off['legacy_cross_language_consistency_pct']:.1f}%.",
               f"ON: {on['successful_cases']}/{on['total_cases']} cases; {on.get('rule_application_count', 0)} matched rule records.", ""]
    return "\n".join(output)


def evaluate(
    dataset_path: Path,
    power_watts: float,
    electricity_price_tnd_kwh: float,
    repeats: int = 1,
    token_repeat_retries: int = 1,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    cases = json.loads(dataset_path.read_text(encoding="utf-8"))
    if not cases:
        raise ValueError("Le jeu d’évaluation est vide.")

    field_correct = 0
    field_total = 0
    missing_correct = 0
    offers_with_invention = 0
    misleading_expected = 0
    misleading_detected = 0
    omitted_facts = 0
    invented_claims = 0
    changed_mechanics = 0
    date_fidelity_total = 0
    date_fidelity_correct = 0
    legacy_date_checks = 0
    legacy_date_correct = 0
    cross_language_checks = 0
    cross_language_consistent = 0
    legacy_cross_language_consistent = 0
    validator_uncertain_cases = 0
    total_duration = 0.0
    successful = 0
    results: list[dict[str, Any]] = []

    if repeats < 1:
        raise ValueError("repeats must be at least 1")
    if token_repeat_retries < 0 or token_repeat_retries > 2:
        raise ValueError("token_repeat_retries must be between 0 and 2")
    rule_db = None
    if rule_application_service.enabled():
        # The application path is additive and uses the same approved-rule table.
        Base.metadata.create_all(bind=engine)
        rule_db = SessionLocal()
    original_model_call = llm_service._call
    llm_service._call = call_with_token_repeat_retry(original_model_call, retries=token_repeat_retries)
    for test_case in cases:
      for repeat_index in range(repeats):
        case_result: dict[str, Any] = {"id": test_case["id"], "repeat": repeat_index + 1, "status": "error"}
        try:
            extracted, _raw_extract, extraction_s = llm_service.extract_offer(
                test_case["commerce"], test_case["user_text"], test_case["ref_date"]
            )
            date_result = resolve_relative_dates(
                extracted, date.fromisoformat(test_case["ref_date"])
            )
            resolved = extracted.model_copy(update={
                "start_date": date_result.start,
                "end_date": date_result.end,
            })
            texts, _raw_texts, generation_s = llm_service.generate_texts(
                resolved, test_case["commerce"]
            )
            rule_application_s = 0.0
            rule_records: list[dict[str, Any]] = []
            if rule_db is not None:
                rule_started = time.perf_counter()
                commerce_row = (
                    rule_db.query(Commerce)
                    .filter(Commerce.name == test_case["commerce"].get("name"),
                            Commerce.category == test_case["commerce"].get("category"))
                    .first()
                )
                facts = llm_service.build_immutable_facts(resolved, test_case["commerce"])
                facts["reference_date"] = test_case["ref_date"]
                rule_result = rule_application_service.apply_approved_rules(
                    rule_db, texts, resolved, facts, test_case["user_text"],
                    test_case["commerce"].get("category", ""),
                    commerce_row.id if commerce_row else -1,
                )
                texts = rule_result.texts
                rule_records = rule_result.records
                rule_application_s = time.perf_counter() - rule_started
            alerts = run_guardrails(test_case["user_text"], resolved, texts)
            validation_started = time.perf_counter()
            validation = None
            try:
                validation = llm_service.validate_offer_texts(resolved, test_case["commerce"], texts)
                findings = validation.findings
            except Exception:
                findings = None
                validator_uncertain_cases += 1
            validation_s = time.perf_counter() - validation_started
            findings = findings or []
            legacy_date_findings = [f for f in findings if "date" in f.fact.casefold()]
            legacy_date_checks += 1
            legacy_date_correct += int(not legacy_date_findings and validation is not None)
            omitted_facts += sum(f.type == "omitted" for f in findings)
            invented_claims += sum(f.type == "invented" for f in findings)
            changed_mechanics += sum(
                f.type == "changed" and "mechanic" in f.fact.casefold() for f in findings
            )
            date_result_checks = date_checks(texts, test_case["expected"], test_case["ref_date"])
            date_fidelity_total += len(date_result_checks)
            date_fidelity_correct += sum(int(item["valid"]) for item in date_result_checks)
            parity_ok, parity_signatures = cross_language_parity(findings)
            if validation is not None:
                cross_language_checks += 1
                cross_language_consistent += int(parity_ok)
                legacy_cross_language_consistent += int(not findings)
            if date_result.status == "unresolved":
                alerts.append(AlertSchema(
                    type="missing", severity="high",
                    message="Relative date could not be resolved.",
                    evidence=date_result.matched_phrase or "",
                ))
            duration_s = extraction_s + generation_s + rule_application_s + validation_s
            expected = test_case["expected"]
            actual = resolved.model_dump()

            per_field: dict[str, bool] = {}
            for field in EVALUATED_FIELDS:
                match = field_matches(field, actual.get(field), expected.get(field))
                per_field[field] = match
                field_correct += int(match)
                field_total += 1

            actual_missing = missing_fields(resolved)
            missing_match = set(actual_missing) == set(expected["missing_fields"])
            missing_correct += int(missing_match)

            alert_types = {alert.type for alert in alerts}
            expected_alert_types = set(test_case.get("expected_alert_types", []))
            if "misleading" in expected_alert_types:
                misleading_expected += 1
                misleading_detected += int("misleading" in alert_types)

            unsupported_numbers = sorted(
                {alert.evidence for alert in alerts if alert.type == "unsupported"}
            )
            invented_price = expected.get("price") is None and resolved.price is not None
            has_invention = invented_price or bool(unsupported_numbers)
            offers_with_invention += int(has_invention)

            successful += 1
            total_duration += duration_s
            case_result = {
                "id": test_case["id"],
                "source_text": test_case["user_text"],
                "generated_texts": texts.model_dump(),
                "repeat": repeat_index + 1,
                "status": "ok",
                "field_matches": per_field,
                "missing_fields_match": missing_match,
                "expected_alert_types": sorted(expected_alert_types),
                "actual_alert_types": sorted(alert_types),
                "unsupported_numbers": unsupported_numbers,
                "rule_applications": [
                    {"rule_id": item["rule"].id, "language": item["language"],
                     "start": item["start"], "end": item["end"], "outcome": item["outcome"]}
                    for item in rule_records
                ],
                "date_checks": date_result_checks,
                "cross_language_parity": {
                    "consistent": parity_ok if validation is not None else None,
                    "issue_signatures_by_language": parity_signatures,
                    "validator_findings": [finding.model_dump() for finding in findings],
                },
                "metrics": {
                    "field_correct": sum(per_field.values()), "field_total": len(per_field),
                    "missing_correct": int(missing_match), "has_invention": int(has_invention),
                    "misleading_expected": int("misleading" in expected_alert_types),
                    "misleading_detected": int("misleading" in expected_alert_types and "misleading" in alert_types),
                    "omitted_facts": sum(f.type == "omitted" for f in findings),
                    "invented_claims": sum(f.type == "invented" for f in findings),
                    "changed_mechanics": sum(f.type == "changed" and "mechanic" in f.fact.casefold() for f in findings),
                    "date_correct": sum(int(item["valid"]) for item in date_result_checks),
                    "date_total": len(date_result_checks),
                    "cross_language_consistent": int(parity_ok) if validation is not None else 0,
                    "cross_language_total": int(validation is not None),
                },
                "duration_s": round(duration_s, 4),
            }
            print(
                f"[{test_case['id']}] fields={sum(per_field.values())}/"
                f"{len(per_field)} missing={'ok' if missing_match else 'mismatch'} "
                f"alerts={sorted(alert_types)} duration={duration_s:.2f}s"
            )
        except Exception as exc:
            case_result["error"] = str(exc)
            case_result["user_message"] = str(exc) if "token repeat limit reached" in str(exc).casefold() else "Evaluation failed; inspect the error field."
            print(f"[{test_case['id']}] ERROR: {ascii(str(exc))}")
        results.append(case_result)

    if rule_db is not None:
        rule_db.close()
    llm_service._call = original_model_call

    average_duration = total_duration / successful if successful else 0.0
    energy_wh = power_watts * average_duration / 3600
    cost_per_offer = energy_wh / 1000 * electricity_price_tnd_kwh
    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "model": llm_service.MODEL,
        "total_cases": len(cases) * repeats,
        "successful_cases": successful,
        "failed_cases": len(cases) * repeats - successful,
        "field_accuracy_pct": 100 * field_correct / field_total if field_total else 0.0,
        "missing_accuracy_pct": 100 * missing_correct / (len(cases) * repeats),
        "offers_with_invention": offers_with_invention,
        "misleading_recall_pct": (
            100 * misleading_detected / misleading_expected if misleading_expected else 100.0
        ),
        "omitted_facts": omitted_facts,
        "invented_claims": invented_claims,
        "changed_mechanics": changed_mechanics,
        "date_fidelity_pct": 100 * date_fidelity_correct / date_fidelity_total if date_fidelity_total else 0.0,
        "legacy_date_fidelity_pct": 100 * legacy_date_correct / legacy_date_checks if legacy_date_checks else 0.0,
        "cross_language_consistency_pct": (
            100 * cross_language_consistent / cross_language_checks if cross_language_checks else 0.0
        ),
        "legacy_cross_language_consistency_pct": (
            100 * legacy_cross_language_consistent / cross_language_checks if cross_language_checks else 0.0
        ),
        "validator_uncertain_cases": validator_uncertain_cases,
        "repeats_per_case": repeats,
        "ollama_seed": llm_service.BASE_OPTIONS.get("seed"),
        "token_repeat_retries": token_repeat_retries,
        "rule_application_count": sum(len(item.get("rule_applications", [])) for item in results),
        "average_duration_s": average_duration,
        "power_watts": power_watts,
        "electricity_price_tnd_kwh": electricity_price_tnd_kwh,
        "estimated_energy_wh_per_offer": energy_wh,
        "estimated_cost_tnd_per_offer": cost_per_offer,
        "estimated_monthly_cost_tnd": cost_per_offer * 20,
    }
    summary["repeat_summary"] = summarize_repeats(results, cases, repeats)
    return summary, results


def main() -> None:
    parser = argparse.ArgumentParser(description="Évaluer le pipeline Dellel.")
    parser.add_argument(
        "--dataset",
        type=Path,
        default=ROOT_DIR / "evaluation" / "test_cases.json",
    )
    parser.add_argument("--power-watts", type=float, default=65.0)
    parser.add_argument("--electricity-price-tnd-kwh", type=float, default=0.414)
    parser.add_argument("--repeats", type=int, default=1,
                        help="Repeat each input N times using the configured fixed Ollama seed.")
    parser.add_argument("--seed", type=int, default=llm_service.BASE_OPTIONS.get("seed", 42),
                        help="Fixed Ollama seed used for every repeated/paired run.")
    parser.add_argument("--token-repeat-retries", type=int, choices=(0, 1, 2), default=1,
                        help="Bounded retries for Ollama token-repeat aborts; default one retry.")
    parser.add_argument("--paired-rule-application", action="store_true",
                        help="Run the same dataset OFF then ON with the same seed and report paired deltas.")
    parser.add_argument(
        "--markdown-output",
        type=Path,
        default=ROOT_DIR / "evaluation" / "results.md",
    )
    parser.add_argument(
        "--json-output",
        type=Path,
        default=ROOT_DIR / "evaluation" / "results.json",
    )
    args = parser.parse_args()
    llm_service.BASE_OPTIONS["seed"] = args.seed
    payload: dict[str, Any]
    if args.paired_rule_application:
        previous_flag = os.environ.get("BYMAP_RULE_APPLICATION_ENABLED")
        try:
            os.environ["BYMAP_RULE_APPLICATION_ENABLED"] = "false"
            off_summary, off_cases = evaluate(
                args.dataset, args.power_watts, args.electricity_price_tnd_kwh,
                args.repeats, args.token_repeat_retries,
            )
            os.environ["BYMAP_RULE_APPLICATION_ENABLED"] = "true"
            on_summary, on_cases = evaluate(
                args.dataset, args.power_watts, args.electricity_price_tnd_kwh,
                args.repeats, args.token_repeat_retries,
            )
        finally:
            if previous_flag is None:
                os.environ.pop("BYMAP_RULE_APPLICATION_ENABLED", None)
            else:
                os.environ["BYMAP_RULE_APPLICATION_ENABLED"] = previous_flag
        paired = paired_delta_summary(off_summary, on_summary)
        payload = {"mode": "paired_rule_application", "off": {"summary": off_summary, "cases": off_cases},
                   "on": {"summary": on_summary, "cases": on_cases}, "paired_delta": paired}
        markdown = render_paired_markdown(off_summary, on_summary, paired)
        markdown += render_diagnostics(off_summary, off_cases)
        markdown += render_diagnostics(on_summary, on_cases)
        failed_cases = off_summary["failed_cases"] + on_summary["failed_cases"]
    else:
        summary, results = evaluate(
            args.dataset, args.power_watts, args.electricity_price_tnd_kwh,
            args.repeats, args.token_repeat_retries,
        )
        markdown = render_markdown(summary) + render_diagnostics(summary, results)
        payload = {"summary": summary, "cases": results}
        failed_cases = summary["failed_cases"]
    args.markdown_output.write_text(markdown, encoding="utf-8")
    args.json_output.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print("\n" + markdown)
    print(f"Rapport Markdown : {args.markdown_output}")
    print(f"Rapport JSON : {args.json_output}")
    raise SystemExit(0 if failed_cases == 0 else 1)


if __name__ == "__main__":
    main()
