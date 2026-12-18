import json
import os
import re
import unicodedata
from datetime import date, datetime, timezone
from fastapi import HTTPException
from sqlalchemy.orm import Session

from . import llm_service
from .date_resolver import resolve_relative_dates
from .guardrails import run_guardrails, validation_outcome
from . import rule_application_service
from .correction_service import (
    assess_correction_fact_status,
    derja_script,
    diff_tokens,
    tokenize,
)
from ..models import (Alert, Commerce, DerjaFeedbackExample, Generation, Offer,
                      OfferCorrection, OfferText, OfferValidationResult, RuleApplication, ValidationLog)
from ..schemas import (
    AlertOut,
    AlertSchema,
    ExtractedOffer,
    OfferFactLedger,
    GenerationOut,
    OfferOut,
    OfferTextOut,
    OfferTexts,
    OfferUpdateRequest,
    ValidationLogOut,
    missing_fields,
)


def get_ref_date(explicit_ref_date: date | None = None) -> date:
    if explicit_ref_date is not None:
        return explicit_ref_date
    env_date = os.getenv("BYMAP_REF_DATE")
    if env_date:
        return date.fromisoformat(env_date)
    return date.today()


def _offer_to_extracted(offer: Offer) -> ExtractedOffer:
    return ExtractedOffer(
        title=offer.title,
        products=json.loads(offer.products_json or "[]"),
        price=offer.price,
        discount=offer.discount,
        start_date=offer.start_date,
        end_date=offer.end_date,
        conditions=offer.conditions,
    )


def _offer_from_facts_snapshot(snapshot: dict) -> ExtractedOffer:
    facts = snapshot.get("facts", {}) if isinstance(snapshot, dict) else {}
    mechanic = facts.get("promotion_mechanic")
    if isinstance(mechanic, dict):
        discount = mechanic.get("original_expression") or json.dumps(mechanic, ensure_ascii=False)
    else:
        discount = mechanic
    return ExtractedOffer(
        title=facts.get("title"),
        products=facts.get("products") or [],
        price=facts.get("price"),
        discount=discount,
        start_date=facts.get("start_date"),
        end_date=facts.get("end_date"),
        relative_date_text=(facts.get("unresolved_date_phrase") or {}).get("value"),
        conditions=facts.get("conditions"),
    )


def _facts_from_generation(generation: Generation, commerce: dict) -> dict | None:
    """Recover a legacy generation's facts only when its stored extraction parses."""
    try:
        payload = json.loads(generation.raw_llm_output or "{}")
        extraction = payload.get("extract")
        if not extraction:
            return None
        try:
            ledger = OfferFactLedger.model_validate_json(extraction).grounded(generation.original_input)
            extracted = ledger.to_legacy_offer()
        except Exception:
            extracted = ExtractedOffer.model_validate_json(extraction)
        return llm_service.build_immutable_facts(extracted, commerce)
    except Exception:
        return None


def serialize_offer(offer: Offer) -> OfferOut:
    products = json.loads(offer.products_json or "[]")
    miss = json.loads(offer.missing_fields_json or "[]")

    latest_gen = offer.generations[0] if offer.generations else None
    texts_obj: OfferTexts | None = None
    alerts_list: list[AlertSchema] = []
    latest_gen_out: GenerationOut | None = None
    validation_out: dict | None = None

    if latest_gen is not None:
        if latest_gen.validation_result is not None:
            try:
                validation_out = {
                    "status": latest_gen.validation_result.status,
                    "findings": json.loads(latest_gen.validation_result.findings_json or "[]"),
                }
            except (TypeError, ValueError):
                validation_out = {"status": "uncertain", "findings": []}
        text_map = {t.language: t.content for t in latest_gen.texts}
        if {"fr", "ar", "derja"}.issubset(text_map.keys()):
            texts_obj = OfferTexts(
                fr=text_map["fr"],
                ar=text_map["ar"],
                derja=text_map["derja"],
            )
        alerts_list = [
            AlertSchema(
                type=a.type,  # type: ignore[arg-type]
                message=a.message,
                evidence=a.evidence,
                severity=a.severity,  # type: ignore[arg-type]
            )
            for a in latest_gen.alerts
        ]
        latest_gen_out = GenerationOut(
            id=latest_gen.id,
            original_input=latest_gen.original_input,
            model_name=latest_gen.model_name,
            prompt_version=latest_gen.prompt_version,
            raw_llm_output=latest_gen.raw_llm_output,
            duration_s=latest_gen.duration_s,
            created_at=latest_gen.created_at,
            texts=[OfferTextOut.model_validate(t) for t in latest_gen.texts],
            alerts=[AlertOut.model_validate(a) for a in latest_gen.alerts],
            rule_applications=[
                {
                    "id": application.id,
                    "rule_candidate_id": application.rule_candidate_id,
                    "language": application.language,
                    "start": application.start,
                    "end": application.end,
                    "before_text": application.before_text,
                    "after_text": application.after_text,
                    "outcome": application.outcome,
                    "pre_rule_text": application.pre_rule_text,
                    "created_at": application.created_at,
                }
                for application in latest_gen.rule_applications
            ],
        )

    return OfferOut(
        id=offer.id,
        commerce_id=offer.commerce_id,
        title=offer.title,
        products=products,
        price=offer.price,
        discount=offer.discount,
        start_date=offer.start_date,
        end_date=offer.end_date,
        conditions=offer.conditions,
        missing_fields=miss,
        status=offer.status,
        created_at=offer.created_at,
        approved_at=offer.approved_at,
        texts=texts_obj,
        alerts=alerts_list,
        validation_result=validation_out,
        latest_generation=latest_gen_out,
        validation_logs=[ValidationLogOut.model_validate(v) for v in offer.validation_logs],
    )


def _generation_original_texts(generation: Generation) -> dict[str, str] | None:
    try:
        output = json.loads(generation.raw_llm_output or "{}")
        texts = output.get("texts")
        if isinstance(texts, str):
            texts = json.loads(texts)
        if isinstance(texts, dict) and all(
            isinstance(texts.get(language), str) for language in ("fr", "ar", "derja")
        ):
            return {language: texts[language] for language in ("fr", "ar", "derja")}
    except (TypeError, ValueError, AttributeError):
        return None
    return None


def _promotion_type(original_facts: dict | None, current: ExtractedOffer) -> str | None:
    facts = original_facts.get("facts", {}) if isinstance(original_facts, dict) else {}
    mechanic = facts.get("promotion_mechanic")
    if isinstance(mechanic, dict) and mechanic.get("kind") not in {None, "none"}:
        return str(mechanic["kind"])
    return "other" if current.discount else None


def _normalized_feedback_input(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", text).casefold()
    return " ".join(re.sub(r"[^\w]+", " ", normalized).split())


def _approved_feedback(
    db: Session,
    user_text: str,
    commerce: Commerce,
    resolved: ExtractedOffer,
) -> tuple[dict[str, str] | None, list[dict[str, str]]]:
    records = (
        db.query(DerjaFeedbackExample, Offer)
        .join(Offer, Offer.id == DerjaFeedbackExample.offer_id)
        .filter(
            Offer.status == "approved",
            DerjaFeedbackExample.category == commerce.category,
        )
        .order_by(DerjaFeedbackExample.id.desc())
        .limit(100)
        .all()
    )
    wanted = _normalized_feedback_input(user_text)
    examples: list[dict[str, str]] = []
    for example, saved_offer in records:
        texts = {
            "fr": example.corrected_fr,
            "ar": example.corrected_ar,
            "derja": example.corrected_derja,
        }
        if not all(texts.values()):
            continue
        if (
            _normalized_feedback_input(example.original_input) == wanted
            and saved_offer.title == resolved.title
            and json.loads(saved_offer.products_json or "[]") == resolved.products
            and saved_offer.price == resolved.price
            and saved_offer.discount == resolved.discount
            and saved_offer.start_date == resolved.start_date
            and saved_offer.end_date == resolved.end_date
            and saved_offer.conditions == resolved.conditions
        ):
            return {key: value for key, value in texts.items() if value}, examples[:3]
        examples.append(
            {
                "input": example.original_input,
                **{key: value for key, value in texts.items() if value},
            }
        )
    return None, examples[:3]


def generate_offer_pipeline(
    db: Session,
    commerce: Commerce,
    user_text: str,
    ref_date: date | None = None,
    enable_llm_guardrail: bool = False,
) -> Offer:
    effective_ref_date = get_ref_date(ref_date)
    commerce_dict = {
        "name": commerce.name,
        "category": commerce.category,
        "city": commerce.city,
    }

    extracted, raw_extract, dt_extract = llm_service.extract_offer(
        commerce_dict, user_text, effective_ref_date.isoformat()
    )
    date_resolution = resolve_relative_dates(extracted, effective_ref_date)
    resolved = extracted.model_copy(update={
        "start_date": date_resolution.start,
        "end_date": date_resolution.end,
    })
    miss = missing_fields(resolved)
    immutable_facts = llm_service.build_immutable_facts(resolved, commerce_dict)
    immutable_facts["reference_date"] = effective_ref_date.isoformat()
    # Until the claim validator can certify cached corrections, do not reuse
    # prior text as current-offer content. Human corrections remain stored.
    texts, raw_texts, dt_texts = llm_service.generate_texts(
        resolved, commerce_dict, feedback_examples=None,
        source_text=user_text,
    )

    rule_application_result = None
    if rule_application_service.enabled():
        rule_application_result = rule_application_service.apply_approved_rules(
            db=db,
            texts=texts,
            offer=resolved,
            fact_snapshot=immutable_facts,
            user_text=user_text,
            category=commerce.category,
            merchant_id=commerce.id,
        )
        texts = rule_application_result.texts

    llm_alerts = (
        llm_service.detect_misleading(user_text, resolved, texts)
        if enable_llm_guardrail
        else None
    )
    alerts = run_guardrails(user_text, resolved, texts, llm_alerts=llm_alerts)
    validator_error = None
    semantic_validation = None
    try:
        semantic_validation = llm_service.validate_offer_texts(resolved, commerce_dict, texts)
    except Exception as exc:
        validator_error = str(exc)
    validation_status, validation_findings = validation_outcome(
        user_text, resolved, texts, semantic_validation, validator_error
    )
    if validation_status != "passed":
        alerts.append(AlertSchema(
            type="unsupported", severity="high",
            message=f"Validation de l'offre : {validation_status}",
            evidence=json.dumps(validation_findings, ensure_ascii=False)[:500],
        ))
    if date_resolution.status == "unresolved":
        alerts.append(AlertSchema(
            type="missing",
            severity="high",
            message="Période non comprise : veuillez préciser les dates de début et de fin.",
            evidence=date_resolution.matched_phrase or "",
        ))

    offer = Offer(
        commerce_id=commerce.id,
        title=resolved.title,
        products_json=json.dumps(resolved.products, ensure_ascii=False),
        price=resolved.price,
        discount=resolved.discount,
        start_date=resolved.start_date,
        end_date=resolved.end_date,
        conditions=resolved.conditions,
        missing_fields_json=json.dumps(miss, ensure_ascii=False),
        status="draft",
    )
    db.add(offer)
    db.flush()

    generation = Generation(
        offer_id=offer.id,
        original_input=user_text,
        model_name=llm_service.MODEL,
        prompt_version=llm_service.PROMPT_VERSION,
        raw_llm_output=json.dumps(
            {"extract": raw_extract, "texts": raw_texts}, ensure_ascii=False
        ),
        duration_s=round(dt_extract + dt_texts, 4),
    )
    db.add(generation)
    db.flush()

    if rule_application_result is not None:
        for record in rule_application_result.records:
            db.add(RuleApplication(
                generation_id=generation.id,
                rule_candidate_id=record["rule"].id,
                language=record["language"],
                start=record["start"],
                end=record["end"],
                before_text=record["before"],
                after_text=record["after"],
                outcome=record["outcome"],
                revert_reason=record.get("revert_reason"),
                pre_rule_text=record["pre_rule_text"],
            ))

    db.add(OfferValidationResult(
        generation_id=generation.id,
        status=validation_status,
        findings_json=json.dumps(validation_findings, ensure_ascii=False),
        evidence_json=json.dumps({
            "original_facts": immutable_facts,
            "llm_statuses": {
                "original_generation": semantic_validation.status if semantic_validation else "uncertain",
                "current_offer": semantic_validation.status if semantic_validation else "uncertain",
            },
            "validation_evidence": [finding.get("evidence", "") for finding in validation_findings],
        }, ensure_ascii=False),
        validator_version="llm-claims-v1",
    ))

    for lang in ("fr", "ar", "derja"):
        db.add(
            OfferText(
                generation_id=generation.id,
                language=lang,
                content=getattr(texts, lang),
            )
        )

    for a in alerts:
        db.add(
            Alert(
                generation_id=generation.id,
                type=a.type,
                message=a.message,
                evidence=a.evidence,
                severity=a.severity,
            )
        )

    db.commit()
    db.refresh(offer)
    return offer


def update_offer_pipeline(db: Session, offer: Offer, payload: OfferUpdateRequest) -> Offer:
    data = payload.model_dump(exclude_unset=True)
    texts_payload = data.pop("texts", None)
    correction_submission = bool(data.pop("correction_submission", False))
    latest_gen = offer.generations[0] if offer.generations else None
    generated_texts = _generation_original_texts(latest_gen) if latest_gen else None

    for field, new_val in data.items():
        if field == "products":
            prev_val = json.loads(offer.products_json or "[]")
            if new_val != prev_val:
                offer.products_json = json.dumps(new_val or [], ensure_ascii=False)
                db.add(
                    ValidationLog(
                        offer_id=offer.id,
                        action="edit",
                        field="products",
                        previous_value=json.dumps(prev_val, ensure_ascii=False),
                        new_value=json.dumps(new_val or [], ensure_ascii=False),
                    )
                )
        else:
            prev_val = getattr(offer, field)
            if new_val != prev_val:
                setattr(offer, field, new_val)
                db.add(
                    ValidationLog(
                        offer_id=offer.id,
                        action="edit",
                        field=field,
                        previous_value=str(prev_val) if prev_val is not None else None,
                        new_value=str(new_val) if new_val is not None else None,
                    )
                )

    if texts_payload and offer.generations:
        latest_gen = offer.generations[0]
        text_map = {t.language: t for t in latest_gen.texts}
        for lang in ("fr", "ar", "derja"):
            if lang in texts_payload and lang in text_map:
                t_row = text_map[lang]
                if t_row.content != texts_payload[lang]:
                    prev_text = t_row.content
                    t_row.content = texts_payload[lang]
                    db.add(
                        ValidationLog(
                            offer_id=offer.id,
                            action="edit",
                            field=f"text_{lang}",
                            previous_value=prev_text,
                            new_value=texts_payload[lang],
                        )
                    )

    extracted = _offer_to_extracted(offer)
    miss = missing_fields(extracted)
    offer.missing_fields_json = json.dumps(miss, ensure_ascii=False)

    if latest_gen is not None:
        current = {row.language: row.content for row in latest_gen.texts}
        if {"fr", "ar", "derja"}.issubset(current):
            commerce = offer.commerce
            commerce_dict = {"name": commerce.name, "category": commerce.category, "city": commerce.city}
            current_texts = OfferTexts(**current)
            validator_error = None
            original_semantic = None
            original_offer = None
            original_facts = None
            llm_statuses = {"original_generation": "uncertain", "current_offer": "uncertain"}
            result = latest_gen.validation_result
            if result is not None:
                try:
                    evidence = json.loads(result.evidence_json or "{}")
                    if isinstance(evidence, dict):
                        original_facts = evidence.get("original_facts")
                        stored_statuses = evidence.get("llm_statuses")
                        if isinstance(stored_statuses, dict):
                            llm_statuses.update(stored_statuses)
                except (TypeError, ValueError):
                    original_facts = None
            if original_facts is None:
                original_facts = _facts_from_generation(latest_gen, commerce_dict)
            try:
                semantic = llm_service.validate_offer_texts(extracted, commerce_dict, current_texts)
            except Exception as exc:
                semantic, validator_error = None, str(exc)
            llm_statuses["current_offer"] = semantic.status if semantic else "uncertain"
            current_status, current_findings = validation_outcome(
                latest_gen.original_input, extracted, current_texts, semantic, validator_error
            )
            original_status = "uncertain"
            original_findings: list[dict] = [{
                "type": "original_facts_unavailable",
                "message": "Original generation facts could not be recovered confidently.",
                "evidence": "",
                "scope": "original_generation",
            }]
            if original_facts is not None:
                try:
                    original_semantic = llm_service.validate_offer_texts_against_facts(
                        original_facts, current_texts
                    )
                    llm_statuses["original_generation"] = original_semantic.status
                    original_offer = _offer_from_facts_snapshot(original_facts)
                    deterministic = [
                        alert for alert in run_guardrails(
                            latest_gen.original_input, original_offer, current_texts
                        ) if alert.type in {"unsupported", "misleading"}
                    ]
                    original_findings = [
                        {**finding.model_dump(), "scope": "original_generation"}
                        for finding in original_semantic.findings
                    ]
                    original_findings.extend({
                        "type": alert.type, "message": alert.message,
                        "evidence": alert.evidence, "scope": "original_generation",
                    } for alert in deterministic)
                    original_status = (
                        "failed" if original_semantic.status == "failed" or original_findings
                        else "passed"
                    )
                except Exception as exc:
                    original_status = "uncertain"
                    llm_statuses["original_generation"] = "uncertain"
                    original_findings = [{
                        "type": "validator_unavailable",
                        "message": "Original fact validation could not be completed.",
                        "evidence": str(exc)[:300],
                        "scope": "original_generation",
                    }]
            else:
                llm_statuses["original_generation"] = "uncertain"
            current_findings = [
                {**finding, "scope": "current_offer"} for finding in current_findings
            ]
            findings = original_findings + current_findings
            statuses = {original_status, current_status}
            status = "uncertain" if "uncertain" in statuses else (
                "failed" if "failed" in statuses else (
                    "pending" if "pending" in statuses else "passed"
                )
            )
            if result is None:
                result = OfferValidationResult(generation_id=latest_gen.id, validator_version="llm-claims-v1")
                db.add(result)
            result.status = status
            result.findings_json = json.dumps(findings, ensure_ascii=False)
            result.evidence_json = json.dumps({
                "original_facts": original_facts,
                "llm_statuses": llm_statuses,
                "validation_evidence": [f.get("evidence", "") for f in findings],
            }, ensure_ascii=False)

            if correction_submission and texts_payload and generated_texts:
                db.flush()
                original_snapshot = original_facts
                current_snapshot = llm_service.build_immutable_facts(
                    extracted, commerce_dict
                )
                reference_date = (
                    original_snapshot.get("reference_date")
                    if isinstance(original_snapshot, dict) else None
                )
                if reference_date:
                    current_snapshot["reference_date"] = reference_date
                validation_findings = json.loads(result.findings_json or "[]")
                feedback = db.query(DerjaFeedbackExample).filter_by(
                    generation_id=latest_gen.id
                ).first()
                promotion_type = _promotion_type(original_snapshot, extracted)
                for lang in ("fr", "ar", "derja"):
                    original_text = generated_texts.get(lang)
                    corrected_text = (
                        texts_payload.get(lang) if isinstance(texts_payload, dict)
                        else getattr(texts_payload, lang, None)
                    )
                    if original_text is None or corrected_text is None or corrected_text == original_text:
                        continue
                    original_tokens = tokenize(original_text)
                    corrected_tokens = tokenize(corrected_text)
                    fact_status = assess_correction_fact_status(
                        corrected_text,
                        original_snapshot,
                        current_snapshot,
                        result.status,
                        validation_findings,
                        lang,
                        llm_statuses,
                    )
                    db.add(OfferCorrection(
                        generation_id=latest_gen.id,
                        offer_id=offer.id,
                        feedback_example_id=feedback.id if feedback else None,
                        merchant_id=offer.commerce_id,
                        validation_result_id=result.id,
                        language=lang,
                        derja_script=derja_script(corrected_text) if lang == "derja" else None,
                        original_text=original_text,
                        corrected_text=corrected_text,
                        original_tokens_json=json.dumps(original_tokens, ensure_ascii=False),
                        corrected_tokens_json=json.dumps(corrected_tokens, ensure_ascii=False),
                        token_diff_json=json.dumps(
                            diff_tokens(original_tokens, corrected_tokens), ensure_ascii=False
                        ),
                        category=offer.commerce.category,
                        promotion_type=promotion_type,
                        fact_status=fact_status,
                    ))

    db.commit()
    db.refresh(offer)
    return offer


def approve_offer_pipeline(db: Session, offer: Offer) -> Offer:
    if offer.status == "approved":
        return offer

    extracted = _offer_to_extracted(offer)
    miss = missing_fields(extracted)
    offer.missing_fields_json = json.dumps(miss, ensure_ascii=False)

    if miss:
        db.commit()
        raise HTTPException(
            status_code=422,
            detail={
                "message": "Impossible de valider : champs requis encore manquants",
                "missing_fields": miss,
            },
        )

    latest_generation = offer.generations[0] if offer.generations else None
    validation = latest_generation.validation_result if latest_generation else None
    if validation is None or validation.status != "passed":
        status = validation.status if validation else "pending"
        raise HTTPException(
            status_code=422,
            detail={"message": "Validation de l'offre requise avant approbation", "validation_status": status},
        )

    prev_status = offer.status
    offer.status = "approved"
    offer.approved_at = datetime.now(timezone.utc)
    db.add(
        ValidationLog(
            offer_id=offer.id,
            action="approve",
            field="status",
            previous_value=prev_status,
            new_value="approved",
        )
    )
    _store_derja_feedback(db, offer)
    db.commit()
    db.refresh(offer)
    return offer


def _store_derja_feedback(db: Session, offer: Offer) -> None:
    """Snapshot the raw model output and approved Derja for future training."""
    if not offer.generations:
        return
    generation = offer.generations[0]
    if db.query(DerjaFeedbackExample).filter_by(generation_id=generation.id).first():
        return

    corrected = {row.language: row.content for row in generation.texts}
    try:
        raw = json.loads(generation.raw_llm_output or "{}")
        raw_texts = raw.get("texts", "{}")
        generated_texts = json.loads(raw_texts) if isinstance(raw_texts, str) else raw_texts
    except (TypeError, ValueError, AttributeError):
        return
    if not isinstance(generated_texts, dict):
        return
    generated_derja = generated_texts.get("derja")
    if not generated_derja:
        return
    languages = ("fr", "ar", "derja")
    if all(generated_texts.get(lang) == corrected.get(lang) for lang in languages):
        return

    db.add(
        DerjaFeedbackExample(
            offer_id=offer.id,
            generation_id=generation.id,
            original_input=generation.original_input,
            category=offer.commerce.category,
            generated_derja=generated_derja,
            corrected_derja=corrected.get("derja", generated_derja),
            generated_fr=generated_texts.get("fr"),
            corrected_fr=corrected.get("fr"),
            generated_ar=generated_texts.get("ar"),
            corrected_ar=corrected.get("ar"),
            model_name=generation.model_name,
            prompt_version=generation.prompt_version,
        )
    )
    db.flush()
    feedback = db.query(DerjaFeedbackExample).filter_by(generation_id=generation.id).first()
    if feedback is not None:
        db.query(OfferCorrection).filter(
            OfferCorrection.generation_id == generation.id,
            OfferCorrection.feedback_example_id.is_(None),
        ).update({OfferCorrection.feedback_example_id: feedback.id}, synchronize_session=False)
