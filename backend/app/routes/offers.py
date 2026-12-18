import json
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Commerce, DerjaFeedbackExample, Offer, OfferCorrection
from ..schemas import OfferCorrectionOut, OfferGenerateRequest, OfferOut, OfferUpdateRequest
from ..services import offer_service
from ..services.llm_service import GenerationUnavailable
router = APIRouter(prefix="/offers", tags=["offers"])


@router.post("/generate", response_model=OfferOut, status_code=201)
def generate_offer(payload: OfferGenerateRequest, db: Session = Depends(get_db)):
    commerce = db.query(Commerce).filter(Commerce.id == payload.commerce_id).first()
    if not commerce:
        raise HTTPException(status_code=404, detail="Commerce introuvable")
    try:
        offer = offer_service.generate_offer_pipeline(
            db=db,
            commerce=commerce,
            user_text=payload.user_text,
            ref_date=payload.ref_date,
        )
    except GenerationUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Erreur lors de la génération LLM (Ollama) : {exc}",
        ) from exc
    return offer_service.serialize_offer(offer)

@router.get("", response_model=list[OfferOut])
def list_offers(
    commerce_id: int | None = Query(default=None),
    status: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    q = db.query(Offer)
    if commerce_id is not None:
        q = q.filter(Offer.commerce_id == commerce_id)
    if status is not None:
        q = q.filter(Offer.status == status)
    offers = q.order_by(Offer.id.desc()).all()
    return [offer_service.serialize_offer(o) for o in offers]


@router.get("/feedback/export")
def export_derja_feedback(db: Session = Depends(get_db)):
    """Download approved Derja corrections as chat and preference JSONL."""
    examples = (
        db.query(DerjaFeedbackExample)
        .join(Offer, Offer.id == DerjaFeedbackExample.offer_id)
        .filter(Offer.status == "approved")
        .order_by(DerjaFeedbackExample.id.asc())
        .all()
    )
    rows = []
    language_instructions = {
        "fr": "Rewrite the commercial offer in clear, natural French.",
        "ar": "Rewrite the commercial offer in clear Modern Standard Arabic using Arabic script.",
        "derja": "Rewrite the commercial offer in natural Tunisian Derja using Arabic script.",
    }
    for example in examples:
        user = f"Category: {example.category}\nOffer: {example.original_input}"
        for language in ("fr", "ar", "derja"):
            generated = getattr(example, f"generated_{language}")
            chosen = getattr(example, f"corrected_{language}")
            if not generated or not chosen:
                continue
            system = (
                f"{language_instructions[language]} Preserve products, quantities, prices, "
                "discounts, conditions, and dates exactly."
            )
            row = {
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                    {"role": "assistant", "content": chosen},
                ],
                "prompt": f"{system}\n{user}",
                "chosen": chosen,
                "rejected": generated if generated != chosen else None,
                "metadata": {
                    "offer_id": example.offer_id,
                    "generation_id": example.generation_id,
                    "category": example.category,
                    "language": language,
                    "model_name": example.model_name,
                    "prompt_version": example.prompt_version,
                },
            }
            rows.append(row)
    body = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    return Response(
        content=body,
        media_type="application/x-ndjson",
        headers={"Content-Disposition": 'attachment; filename="derja_feedback.jsonl"'},
    )


@router.get("/{offer_id}", response_model=OfferOut)
def get_offer(offer_id: int, db: Session = Depends(get_db)):
    offer = db.query(Offer).filter(Offer.id == offer_id).first()
    if not offer:
        raise HTTPException(status_code=404, detail="Offre introuvable")
    return offer_service.serialize_offer(offer)


@router.get("/{offer_id}/corrections", response_model=list[OfferCorrectionOut])
def get_offer_corrections(offer_id: int, db: Session = Depends(get_db)):
    """Read correction history scoped to an existing offer."""
    offer = db.query(Offer).filter(Offer.id == offer_id).first()
    if not offer:
        raise HTTPException(status_code=404, detail="Offre introuvable")
    rows = (
        db.query(OfferCorrection)
        .filter(OfferCorrection.offer_id == offer_id)
        .order_by(OfferCorrection.created_at.asc(), OfferCorrection.id.asc())
        .all()
    )
    return [
        {
            "id": row.id,
            "generation_id": row.generation_id,
            "offer_id": row.offer_id,
            "feedback_example_id": row.feedback_example_id,
            "merchant_id": row.merchant_id,
            "validation_result_id": row.validation_result_id,
            "language": row.language,
            "derja_script": row.derja_script,
            "original_text": row.original_text,
            "corrected_text": row.corrected_text,
            "original_tokens": json.loads(row.original_tokens_json),
            "corrected_tokens": json.loads(row.corrected_tokens_json),
            "token_diff": json.loads(row.token_diff_json),
            "category": row.category,
            "promotion_type": row.promotion_type,
            "created_at": row.created_at,
            "fact_status": row.fact_status,
        }
        for row in rows
    ]


@router.put("/{offer_id}", response_model=OfferOut)
def update_offer(offer_id: int, payload: OfferUpdateRequest, db: Session = Depends(get_db)):
    offer = db.query(Offer).filter(Offer.id == offer_id).first()
    if not offer:
        raise HTTPException(status_code=404, detail="Offre introuvable")
    if offer.status == "approved":
        raise HTTPException(
            status_code=409,
            detail="Une offre validée est verrouillée. Créez un nouveau brouillon pour la modifier.",
        )
    updated = offer_service.update_offer_pipeline(db, offer, payload)
    return offer_service.serialize_offer(updated)


@router.put("/{offer_id}/approve", response_model=OfferOut)
def approve_offer(offer_id: int, db: Session = Depends(get_db)):
    offer = db.query(Offer).filter(Offer.id == offer_id).first()
    if not offer:
        raise HTTPException(status_code=404, detail="Offre introuvable")
    approved = offer_service.approve_offer_pipeline(db, offer)
    return offer_service.serialize_offer(approved)


@router.delete("/{offer_id}", status_code=204)
def delete_offer(offer_id: int, db: Session = Depends(get_db)):
    """Permanently delete an offer with its generations, texts, alerts and logs."""
    offer = db.query(Offer).filter(Offer.id == offer_id).first()
    if not offer:
        raise HTTPException(status_code=404, detail="Offre introuvable")
    db.delete(offer)
    db.commit()
    return Response(status_code=204)
