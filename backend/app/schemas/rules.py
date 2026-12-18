from datetime import datetime
from typing import Literal
from pydantic import BaseModel


class RuleCandidateOut(BaseModel):
    id: int
    language: Literal["fr", "ar", "derja"]
    derja_script: Literal["arabic", "latin", "mixed"] | None = None
    category: str
    scope: Literal["merchant", "global"]
    merchant_id: int | None = None
    original_expr: str
    corrected_expr: str
    left_context: list[str]
    right_context: list[str]
    occurrence_count: int
    distinct_merchants: int
    confidence: float
    status: Literal["candidate", "approved", "rejected", "disabled", "contradicted"]
    supporting_correction_ids: list[int]
    created_at: datetime
    updated_at: datetime
    reviewer: str | None = None
    reviewed_at: datetime | None = None


class RuleReviewRequest(BaseModel):
    reviewer: str | None = None
    note: str | None = None


class RuleReviewResult(BaseModel):
    candidate: RuleCandidateOut
    warning: str | None = None
