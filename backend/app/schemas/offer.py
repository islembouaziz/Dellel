from datetime import date, datetime
import re
from typing import Any, Generic, Literal, Optional, TypeVar
from pydantic import BaseModel, Field

from .guardrail import AlertOut, AlertSchema

TO_COMPLETE = "à compléter"
T = TypeVar("T")


class EvidenceFact(BaseModel, Generic[T]):
    """One extracted fact and the exact user text supporting it."""

    value: Optional[T] = None
    source_span: Optional[str] = None
    status: Literal["known", "unknown", "ambiguous"] = "unknown"


class PromotionMechanic(BaseModel):
    kind: Literal[
        "percent_off", "buy_x_get_y", "fixed_price", "free_item",
        "minimum_purchase", "bundle_price", "other", "none",
    ] = "none"
    percent: Optional[float] = None
    buy_quantity: Optional[int] = None
    get_quantity: Optional[int] = None
    fixed_price: Optional[float] = None
    free_item: Optional[str] = None
    minimum_purchase: Optional[float] = None
    bundle_quantity: Optional[int] = None   # N items ...
    bundle_price: Optional[float] = None    # ... for this total price
    original_expression: Optional[str] = None


class OfferFactLedger(BaseModel):
    title: EvidenceFact[str] = Field(default_factory=EvidenceFact)
    products: list[EvidenceFact[str]] = Field(default_factory=list)
    price: EvidenceFact[float] = Field(default_factory=EvidenceFact)
    mechanic: EvidenceFact[PromotionMechanic] = Field(default_factory=EvidenceFact)
    start_date: EvidenceFact[date] = Field(default_factory=EvidenceFact)
    end_date: EvidenceFact[date] = Field(default_factory=EvidenceFact)
    date_phrase: EvidenceFact[str] = Field(default_factory=EvidenceFact)
    conditions: list[EvidenceFact[str]] = Field(default_factory=list)

    def grounded(self, user_text: str) -> "OfferFactLedger":
        """Downgrade unsupported evidence to unknown without guessing replacements."""
        digit_map = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

        def check(fact: EvidenceFact):
            if fact.status == "known" and (
                not fact.source_span or fact.source_span not in user_text
            ):
                fact.value = None
                fact.source_span = None
                fact.status = "unknown"
            if fact.status == "known" and isinstance(fact.value, str):
                cited_numbers = set(re.findall(r"\d+(?:[.,]\d+)?", fact.source_span.translate(digit_map)))
                value_numbers = set(re.findall(r"\d+(?:[.,]\d+)?", fact.value.translate(digit_map)))
                if not value_numbers.issubset(cited_numbers):
                    fact.value = None
                    fact.source_span = None
                    fact.status = "unknown"
            return fact

        check(self.title)
        for collection in (self.products, self.conditions):
            for fact in collection:
                check(fact)
        for fact in (self.price, self.mechanic, self.start_date, self.end_date, self.date_phrase):
            check(fact)
        if self.price.status == "known" and self.price.value is not None:
            cited_numbers = set(re.findall(r"\d+(?:[.,]\d+)?", self.price.source_span.translate(digit_map)))
            expected = f"{self.price.value:g}" if isinstance(self.price.value, float) else str(self.price.value)
            if expected not in cited_numbers and expected.replace(".", ",") not in cited_numbers:
                self.price.value = None
                self.price.source_span = None
                self.price.status = "unknown"
        # Typed mechanic values must also be supported by the cited source span.
        mechanic_fact = self.mechanic
        if mechanic_fact.status == "known" and mechanic_fact.value:
            cited = mechanic_fact.source_span or ""
            payload = mechanic_fact.value
            values = [payload.percent, payload.buy_quantity, payload.get_quantity,
                      payload.fixed_price, payload.minimum_purchase,
                      payload.bundle_quantity, payload.bundle_price]
            cited_numbers = set(re.findall(r"\d+(?:[.,]\d+)?", cited.translate(digit_map)))
            for value in values:
                expected = f"{value:g}" if isinstance(value, float) else str(value) if value is not None else None
                if expected is not None and expected.replace(".", ",") not in cited_numbers and expected not in cited_numbers:
                    mechanic_fact.value = None
                    mechanic_fact.source_span = None
                    mechanic_fact.status = "unknown"
                    break
        return self

    def to_legacy_offer(self) -> "ExtractedOffer":
        """Keep current service/storage/API consumers working during migration."""
        mechanic = self.mechanic.value if self.mechanic.status == "known" else None
        discount = None
        if mechanic and mechanic.kind != "none":
            discount = mechanic.original_expression
            if not discount and mechanic.kind == "percent_off" and mechanic.percent is not None:
                discount = f"{mechanic.percent:g}%"
            elif not discount and mechanic.kind == "buy_x_get_y":
                discount = f"{mechanic.buy_quantity} achetées = {mechanic.get_quantity} offerte(s)"
            elif not discount and mechanic.kind == "fixed_price" and mechanic.fixed_price is not None:
                discount = f"prix fixe {mechanic.fixed_price:g}"
            elif not discount and mechanic.kind == "free_item":
                discount = mechanic.free_item or "article offert"
            elif not discount and mechanic.kind == "minimum_purchase" and mechanic.minimum_purchase is not None:
                discount = f"achat minimum {mechanic.minimum_purchase:g}"
            elif not discount and mechanic.kind == "bundle_price" \
                    and mechanic.bundle_quantity and mechanic.bundle_price is not None:
                discount = f"{mechanic.bundle_quantity} pour {mechanic.bundle_price:g} DT"
        return ExtractedOffer(
            title=self.title.value if self.title.status == "known" else None,
            products=[fact.value for fact in self.products if fact.status == "known" and fact.value],
            price=(self.price.value if self.price.status == "known"
                   else (mechanic.bundle_price if mechanic and mechanic.kind == "bundle_price" else None)),
            discount=discount,
            start_date=self.start_date.value if self.start_date.status == "known" else None,
            end_date=self.end_date.value if self.end_date.status == "known" else None,
            relative_date_text=self.date_phrase.value if self.date_phrase.status == "known" else None,
            conditions="; ".join(f.value for f in self.conditions if f.status == "known" and f.value) or None,
            fact_ledger=self,
        )


class ExtractedOffer(BaseModel):
    title: Optional[str] = None
    products: list[str] = Field(default_factory=list)
    price: Optional[float] = None            # None => à compléter
    discount: Optional[str] = None           # ex: "2 achetées = 1 offerte"
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    relative_date_text: Optional[str] = None # ex: "ce week-end" (résolu par Python)
    conditions: Optional[str] = None
    # Internal migration field; omitted from existing API response schemas.
    fact_ledger: Optional[OfferFactLedger] = Field(default=None, exclude=True)


class OfferTexts(BaseModel):
    fr: str
    ar: str
    derja: str


REQUIRED = ["title", "products"]  # prix OU remise exigé : voir missing_fields()


def missing_fields(o: ExtractedOffer) -> list[str]:
    miss = [f for f in REQUIRED if not getattr(o, f)]
    if o.price is None and not o.discount:
        miss.append("price_or_discount")
    if o.start_date is None:
        miss.append("start_date")
    if o.end_date is None:
        miss.append("end_date")
    return miss


class OfferGenerateRequest(BaseModel):
    commerce_id: int
    user_text: str = Field(..., min_length=2, max_length=2000)
    ref_date: Optional[date] = None


class OfferUpdateRequest(BaseModel):
    title: Optional[str] = None
    products: Optional[list[str]] = None
    price: Optional[float] = None
    discount: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    conditions: Optional[str] = None
    texts: Optional[OfferTexts] = None
    # Explicit correction action marker; plain offer saves never create feedback rows.
    correction_submission: bool = False


class CorrectionTokenOut(BaseModel):
    token: str
    start: int
    end: int


class CorrectionDiffOut(BaseModel):
    kind: Literal["added", "deleted", "replaced", "reordered"]
    before: str
    after: str


class OfferCorrectionOut(BaseModel):
    id: int
    generation_id: int
    offer_id: int
    feedback_example_id: Optional[int] = None
    merchant_id: int
    validation_result_id: int
    language: Literal["fr", "ar", "derja"]
    derja_script: Optional[Literal["arabic", "latin", "mixed"]] = None
    original_text: str
    corrected_text: str
    original_tokens: list[CorrectionTokenOut]
    corrected_tokens: list[CorrectionTokenOut]
    token_diff: list[CorrectionDiffOut]
    category: str
    promotion_type: Optional[str] = None
    created_at: datetime
    fact_status: Literal["safe", "changed", "uncertain"]

    model_config = {"from_attributes": True}


class OfferTextOut(BaseModel):
    id: int
    language: str
    content: str

    model_config = {"from_attributes": True}


class RuleApplicationOut(BaseModel):
    id: int
    rule_candidate_id: int
    language: Literal["fr", "ar", "derja"]
    start: int
    end: int
    before_text: str
    after_text: str
    outcome: Literal["kept", "reverted", "skipped_protected"]
    revert_reason: Optional[str] = None
    pre_rule_text: str
    created_at: datetime

    model_config = {"from_attributes": True}


class GenerationOut(BaseModel):
    id: int
    original_input: str
    model_name: str
    prompt_version: str
    raw_llm_output: str
    duration_s: float
    created_at: datetime
    texts: list[OfferTextOut] = Field(default_factory=list)
    alerts: list[AlertOut] = Field(default_factory=list)
    rule_applications: list[RuleApplicationOut] = Field(default_factory=list)

    model_config = {"from_attributes": True}


class ValidationLogOut(BaseModel):
    id: int
    action: str
    field: Optional[str] = None
    generated_value: Optional[str] = None
    previous_value: Optional[str] = None
    new_value: Optional[str] = None
    action_date: datetime

    model_config = {"from_attributes": True}


class OfferOut(BaseModel):
    id: int
    commerce_id: int
    title: Optional[str] = None
    products: list[str] = Field(default_factory=list)
    price: Optional[float] = None
    discount: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    conditions: Optional[str] = None
    missing_fields: list[str] = Field(default_factory=list)
    status: str
    created_at: datetime
    approved_at: Optional[datetime] = None
    texts: Optional[OfferTexts] = None
    alerts: list[AlertSchema] = Field(default_factory=list)
    validation_result: Optional[dict[str, Any]] = None
    latest_generation: Optional[GenerationOut] = None
    validation_logs: list[ValidationLogOut] = Field(default_factory=list)
