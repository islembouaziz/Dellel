import json
import os
import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import RuleCandidate, RuleReviewLog
from ..schemas.rules import RuleCandidateOut, RuleReviewRequest, RuleReviewResult
from ..services.rule_learning import RuleThresholds

router = APIRouter(prefix="/rules/candidates", tags=["rule review"])


def require_rule_admin(x_bymap_admin_token: str | None = Header(default=None)) -> None:
    """Protect rule-review writes with a shared admin token; listing remains public."""
    configured = os.getenv("BYMAP_RULE_ADMIN_TOKEN")
    if not configured:
        raise HTTPException(503, "Rule review writes are disabled: BYMAP_RULE_ADMIN_TOKEN is unset")
    if not x_bymap_admin_token or not secrets.compare_digest(x_bymap_admin_token, configured):
        raise HTTPException(403, "Invalid or missing rule admin token")


def _serialize(row: RuleCandidate) -> dict:
    return {
        "id": row.id, "language": row.language, "derja_script": row.derja_script,
        "category": row.category, "scope": row.scope, "merchant_id": row.merchant_id,
        "original_expr": row.original_expr, "corrected_expr": row.corrected_expr,
        "left_context": json.loads(row.left_context_json or "[]"),
        "right_context": json.loads(row.right_context_json or "[]"),
        "occurrence_count": row.occurrence_count, "distinct_merchants": row.distinct_merchants,
        "confidence": row.confidence, "status": row.status,
        "supporting_correction_ids": json.loads(row.supporting_correction_ids_json or "[]"),
        "created_at": row.created_at, "updated_at": row.updated_at,
        "reviewer": row.reviewer, "reviewed_at": row.reviewed_at,
    }


@router.get("", response_model=list[RuleCandidateOut])
def list_candidates(
    status: str | None = Query(default=None), language: str | None = Query(default=None),
    scope: str | None = Query(default=None), db: Session = Depends(get_db),
):
    query = db.query(RuleCandidate)
    if status:
        if status not in {"candidate", "approved", "rejected", "disabled", "contradicted"}:
            raise HTTPException(422, "Invalid candidate status")
        query = query.filter(RuleCandidate.status == status)
    if language:
        if language not in {"fr", "ar", "derja"}:
            raise HTTPException(422, "Invalid language")
        query = query.filter(RuleCandidate.language == language)
    if scope:
        if scope not in {"merchant", "global"}:
            raise HTTPException(422, "Invalid scope")
        query = query.filter(RuleCandidate.scope == scope)
    return [_serialize(row) for row in query.order_by(RuleCandidate.id).all()]


def _review(candidate_id: int, action: str, body: RuleReviewRequest, db: Session) -> dict:
    row = db.query(RuleCandidate).filter(RuleCandidate.id == candidate_id).first()
    if row is None:
        raise HTTPException(404, "Rule candidate not found")
    if action == "approved":
        if row.status == "contradicted":
            raise HTTPException(409, "Contradicted candidates must be resolved before approval")
        threshold = RuleThresholds.from_environment().global_merchants
        if row.scope == "global" and row.distinct_merchants < threshold:
            raise HTTPException(409, detail={
                "message": "Global rule approval blocked",
                "warning": f"Only {row.distinct_merchants} distinct merchants; configured minimum is {threshold}.",
            })
    now = datetime.now(timezone.utc)
    row.status = action
    row.reviewer = body.reviewer
    row.reviewed_at = now
    row.updated_at = now
    db.add(RuleReviewLog(candidate_id=row.id, action=action, reviewer=body.reviewer,
                         note=body.note, created_at=now))
    db.commit()
    db.refresh(row)
    warning = None
    return {"candidate": _serialize(row), "warning": warning}


@router.post("/{candidate_id}/approve", response_model=RuleReviewResult, dependencies=[Depends(require_rule_admin)])
def approve_candidate(candidate_id: int, body: RuleReviewRequest = RuleReviewRequest(), db: Session = Depends(get_db)):
    return _review(candidate_id, "approved", body, db)


@router.post("/{candidate_id}/reject", response_model=RuleReviewResult, dependencies=[Depends(require_rule_admin)])
def reject_candidate(candidate_id: int, body: RuleReviewRequest = RuleReviewRequest(), db: Session = Depends(get_db)):
    return _review(candidate_id, "rejected", body, db)


@router.post("/{candidate_id}/disable", response_model=RuleReviewResult, dependencies=[Depends(require_rule_admin)])
def disable_candidate(candidate_id: int, body: RuleReviewRequest = RuleReviewRequest(), db: Session = Depends(get_db)):
    return _review(candidate_id, "disabled", body, db)
