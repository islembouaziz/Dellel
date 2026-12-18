from typing import Literal
from pydantic import BaseModel, Field


class AlertSchema(BaseModel):
    type: Literal["misleading", "missing", "unsupported"]
    message: str
    evidence: str = ""
    severity: Literal["low", "medium", "high"] = "medium"


Alert = AlertSchema


class MisleadingDetectionResult(BaseModel):
    alerts: list[AlertSchema] = Field(default_factory=list)


class ClaimFinding(BaseModel):
    type: Literal["invented", "omitted", "changed"]
    language: Literal["fr", "ar", "derja"]
    fact: str
    evidence: str


class OfferTextValidation(BaseModel):
    status: Literal["passed", "failed"]
    findings: list[ClaimFinding] = Field(default_factory=list)


class AlertOut(BaseModel):
    id: int
    type: str
    message: str
    evidence: str
    severity: str

    model_config = {"from_attributes": True}
