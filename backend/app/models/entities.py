from datetime import datetime, timezone
from sqlalchemy import Column, Date, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship
from ..database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Commerce(Base):
    __tablename__ = "commerce"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False)
    category = Column(String(100), nullable=False)
    city = Column(String(100), nullable=False)

    offers = relationship("Offer", back_populates="commerce", cascade="all, delete-orphan")


class Offer(Base):
    __tablename__ = "offer"

    id = Column(Integer, primary_key=True, index=True)
    commerce_id = Column(Integer, ForeignKey("commerce.id"), nullable=False, index=True)
    title = Column(String(300), nullable=True)
    products_json = Column(Text, nullable=False, default="[]")
    price = Column(Float, nullable=True)
    discount = Column(String(200), nullable=True)
    start_date = Column(Date, nullable=True)
    end_date = Column(Date, nullable=True)
    conditions = Column(String(500), nullable=True)
    missing_fields_json = Column(Text, nullable=False, default="[]")
    status = Column(String(20), nullable=False, default="draft")  # draft | approved
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    approved_at = Column(DateTime(timezone=True), nullable=True)

    commerce = relationship("Commerce", back_populates="offers")
    generations = relationship(
        "Generation",
        back_populates="offer",
        cascade="all, delete-orphan",
        order_by="Generation.id.desc()",
    )
    validation_logs = relationship(
        "ValidationLog",
        back_populates="offer",
        cascade="all, delete-orphan",
        order_by="ValidationLog.id.desc()",
    )
    derja_feedback_examples = relationship(
        "DerjaFeedbackExample", cascade="all, delete-orphan"
    )
    corrections = relationship(
        "OfferCorrection", back_populates="offer", cascade="all, delete-orphan",
        order_by="OfferCorrection.id.asc()",
    )


class Generation(Base):
    __tablename__ = "generation"

    id = Column(Integer, primary_key=True, index=True)
    offer_id = Column(Integer, ForeignKey("offer.id"), nullable=False, index=True)
    original_input = Column(Text, nullable=False)
    model_name = Column(String(100), nullable=False)
    prompt_version = Column(String(50), nullable=False)
    raw_llm_output = Column(Text, nullable=False)
    duration_s = Column(Float, nullable=False, default=0.0)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    offer = relationship("Offer", back_populates="generations")
    texts = relationship("OfferText", back_populates="generation", cascade="all, delete-orphan")
    alerts = relationship("Alert", back_populates="generation", cascade="all, delete-orphan")
    validation_result = relationship(
        "OfferValidationResult", back_populates="generation", uselist=False,
        cascade="all, delete-orphan",
    )
    corrections = relationship("OfferCorrection", back_populates="generation")
    rule_applications = relationship(
        "RuleApplication", back_populates="generation", cascade="all, delete-orphan",
        order_by="RuleApplication.id.asc()",
    )


class OfferValidationResult(Base):
    __tablename__ = "offer_validation_result"

    id = Column(Integer, primary_key=True, index=True)
    generation_id = Column(Integer, ForeignKey("generation.id"), nullable=False, unique=True, index=True)
    status = Column(String(20), nullable=False)  # passed | failed | uncertain | pending
    findings_json = Column(Text, nullable=False, default="[]")
    evidence_json = Column(Text, nullable=False, default="[]")
    validator_version = Column(String(50), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    generation = relationship("Generation", back_populates="validation_result")
    corrections = relationship("OfferCorrection", back_populates="validation_result")


class OfferText(Base):
    __tablename__ = "offer_text"

    id = Column(Integer, primary_key=True, index=True)
    generation_id = Column(Integer, ForeignKey("generation.id"), nullable=False, index=True)
    language = Column(String(10), nullable=False)  # fr | ar | derja
    content = Column(Text, nullable=False)

    generation = relationship("Generation", back_populates="texts")


class Alert(Base):
    __tablename__ = "alert"

    id = Column(Integer, primary_key=True, index=True)
    generation_id = Column(Integer, ForeignKey("generation.id"), nullable=False, index=True)
    type = Column(String(30), nullable=False)      # misleading | missing | unsupported
    message = Column(String(500), nullable=False)
    evidence = Column(String(500), nullable=False, default="")
    severity = Column(String(20), nullable=False, default="medium")  # low | medium | high

    generation = relationship("Generation", back_populates="alerts")


class ValidationLog(Base):
    __tablename__ = "validation_log"

    id = Column(Integer, primary_key=True, index=True)
    offer_id = Column(Integer, ForeignKey("offer.id"), nullable=False, index=True)
    action = Column(String(20), nullable=False)  # edit | approve
    field = Column(String(100), nullable=True)
    generated_value = Column(Text, nullable=True)
    previous_value = Column(Text, nullable=True)
    new_value = Column(Text, nullable=True)
    action_date = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    offer = relationship("Offer", back_populates="validation_logs")


class DerjaFeedbackExample(Base):
    """Human-approved multilingual output pair for future fine-tuning."""

    __tablename__ = "derja_feedback_example"

    id = Column(Integer, primary_key=True, index=True)
    offer_id = Column(Integer, ForeignKey("offer.id"), nullable=False, index=True)
    generation_id = Column(Integer, ForeignKey("generation.id"), nullable=False, unique=True)
    original_input = Column(Text, nullable=False)
    category = Column(String(100), nullable=False)
    generated_derja = Column(Text, nullable=False)
    corrected_derja = Column(Text, nullable=False)
    generated_fr = Column(Text, nullable=True)
    corrected_fr = Column(Text, nullable=True)
    generated_ar = Column(Text, nullable=True)
    corrected_ar = Column(Text, nullable=True)
    model_name = Column(String(100), nullable=False)
    prompt_version = Column(String(50), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)


class OfferCorrection(Base):
    """Append-only, per-language correction evidence for human-reviewed text."""

    __tablename__ = "offer_corrections"

    id = Column(Integer, primary_key=True, index=True)
    generation_id = Column(Integer, ForeignKey("generation.id"), nullable=False, index=True)
    offer_id = Column(Integer, ForeignKey("offer.id"), nullable=False, index=True)
    feedback_example_id = Column(
        Integer, ForeignKey("derja_feedback_example.id"), nullable=True, index=True
    )
    merchant_id = Column(Integer, ForeignKey("commerce.id"), nullable=False, index=True)
    validation_result_id = Column(
        Integer, ForeignKey("offer_validation_result.id"), nullable=False, index=True
    )
    language = Column(String(10), nullable=False)
    derja_script = Column(String(10), nullable=True)
    original_text = Column(Text, nullable=False)
    corrected_text = Column(Text, nullable=False)
    original_tokens_json = Column(Text, nullable=False)
    corrected_tokens_json = Column(Text, nullable=False)
    token_diff_json = Column(Text, nullable=False)
    category = Column(String(100), nullable=False)
    promotion_type = Column(String(50), nullable=True)
    fact_status = Column(String(20), nullable=False)  # safe | changed | uncertain
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    generation = relationship("Generation", back_populates="corrections")
    offer = relationship("Offer", back_populates="corrections")
    validation_result = relationship("OfferValidationResult", back_populates="corrections")
    merchant = relationship("Commerce")
    feedback_example = relationship("DerjaFeedbackExample")


class RuleCandidate(Base):
    """Offline, review-only wording rule candidate; never used by generation."""

    __tablename__ = "rule_candidates"

    id = Column(Integer, primary_key=True, index=True)
    candidate_key = Column(String(64), nullable=False, unique=True, index=True)
    language = Column(String(10), nullable=False, index=True)
    derja_script = Column(String(10), nullable=True, index=True)
    category = Column(String(100), nullable=False, index=True)
    scope = Column(String(20), nullable=False, index=True)  # merchant | global
    merchant_id = Column(Integer, ForeignKey("commerce.id"), nullable=True, index=True)
    original_expr = Column(Text, nullable=False)
    corrected_expr = Column(Text, nullable=False)
    left_context_json = Column(Text, nullable=False, default="[]")
    right_context_json = Column(Text, nullable=False, default="[]")
    occurrence_count = Column(Integer, nullable=False, default=0)
    distinct_merchants = Column(Integer, nullable=False, default=0)
    confidence = Column(Float, nullable=False, default=0.0)
    status = Column(String(20), nullable=False, default="candidate", index=True)
    supporting_correction_ids_json = Column(Text, nullable=False, default="[]")
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    reviewer = Column(String(200), nullable=True)
    reviewed_at = Column(DateTime(timezone=True), nullable=True)


class RuleReviewLog(Base):
    """Append-only audit trail for human decisions on candidate rules."""

    __tablename__ = "rule_review_log"

    id = Column(Integer, primary_key=True, index=True)
    candidate_id = Column(Integer, ForeignKey("rule_candidates.id"), nullable=False, index=True)
    action = Column(String(20), nullable=False)  # approved | rejected | disabled
    reviewer = Column(String(200), nullable=True)
    note = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    candidate = relationship("RuleCandidate")


class RuleApplication(Base):
    """Audit record for an approved phrase rule considered after generation."""

    __tablename__ = "rule_applications"

    id = Column(Integer, primary_key=True, index=True)
    generation_id = Column(Integer, ForeignKey("generation.id"), nullable=False, index=True)
    rule_candidate_id = Column(Integer, ForeignKey("rule_candidates.id"), nullable=False, index=True)
    language = Column(String(10), nullable=False)
    start = Column(Integer, nullable=False)
    end = Column(Integer, nullable=False)
    before_text = Column(Text, nullable=False)
    after_text = Column(Text, nullable=False)
    outcome = Column(String(30), nullable=False)  # kept | reverted | skipped_protected
    revert_reason = Column(String(100), nullable=True)
    pre_rule_text = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    generation = relationship("Generation", back_populates="rule_applications")
    rule_candidate = relationship("RuleCandidate")
