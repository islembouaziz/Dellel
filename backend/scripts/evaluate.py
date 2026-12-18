"""Evaluate the Dellel offer pipeline on the versioned synthetic dataset."""

import argparse
import json
import re
import sys
import time
import unicodedata
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = BACKEND_DIR.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.schemas import AlertSchema, missing_fields  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.models import Commerce  # noqa: E402
from app.services import llm_service  # noqa: E402
from app.services.date_resolver import resolve_relative_dates  # noqa: E402
from app.services.guardrails import run_guardrails  # noqa: E402
from app.services import rule_application_service  # noqa: E402

EVALUATED_FIELDS = ("products", "price", "discount", "start_date", "end_date")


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


def evaluate(
    dataset_path: Path,
    power_watts: float,
    electricity_price_tnd_kwh: float,
    repeats: int = 1,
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
    cross_language_checks = 0
    cross_language_consistent = 0
    validator_uncertain_cases = 0
    total_duration = 0.0
    successful = 0
    results: list[dict[str, Any]] = []

    if repeats < 1:
        raise ValueError("repeats must be at least 1")
    rule_db = None
    if rule_application_service.enabled():
        # The application path is additive and uses the same approved-rule table.
        Base.metadata.create_all(bind=engine)
        rule_db = SessionLocal()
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
            omitted_facts += sum(f.type == "omitted" for f in findings)
            invented_claims += sum(f.type == "invented" for f in findings)
            changed_mechanics += sum(
                f.type == "changed" and "mechanic" in f.fact.casefold() for f in findings
            )
            date_findings = [f for f in findings if "date" in f.fact.casefold()]
            date_fidelity_total += 1
            date_fidelity_correct += int(not date_findings and validation is not None)
            cross_language_checks += 1
            cross_language_consistent += int(not findings and validation is not None)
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
                "duration_s": round(duration_s, 4),
            }
            print(
                f"[{test_case['id']}] fields={sum(per_field.values())}/"
                f"{len(per_field)} missing={'ok' if missing_match else 'mismatch'} "
                f"alerts={sorted(alert_types)} duration={duration_s:.2f}s"
            )
        except Exception as exc:
            case_result["error"] = str(exc)
            print(f"[{test_case['id']}] ERROR: {ascii(str(exc))}")
        results.append(case_result)

    if rule_db is not None:
        rule_db.close()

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
        "cross_language_consistency_pct": (
            100 * cross_language_consistent / cross_language_checks if cross_language_checks else 0.0
        ),
        "validator_uncertain_cases": validator_uncertain_cases,
        "repeats_per_case": repeats,
        "ollama_seed": llm_service.BASE_OPTIONS.get("seed"),
        "average_duration_s": average_duration,
        "power_watts": power_watts,
        "electricity_price_tnd_kwh": electricity_price_tnd_kwh,
        "estimated_energy_wh_per_offer": energy_wh,
        "estimated_cost_tnd_per_offer": cost_per_offer,
        "estimated_monthly_cost_tnd": cost_per_offer * 20,
    }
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
                        help="Run each paired input this many times (same Ollama seed).")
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

    summary, results = evaluate(
        args.dataset, args.power_watts, args.electricity_price_tnd_kwh, args.repeats
    )
    markdown = render_markdown(summary)
    args.markdown_output.write_text(markdown, encoding="utf-8")
    args.json_output.write_text(
        json.dumps({"summary": summary, "cases": results}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print("\n" + markdown)
    print(f"Rapport Markdown : {args.markdown_output}")
    print(f"Rapport JSON : {args.json_output}")
    raise SystemExit(0 if summary["failed_cases"] == 0 else 1)


if __name__ == "__main__":
    main()
