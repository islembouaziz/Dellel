from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..services import analytics_service

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/corrections")
def get_correction_analytics(db: Session = Depends(get_db)):
    """Public aggregate metrics only; merchant labels and reviewer identity are omitted."""
    return analytics_service.correction_analytics(db)


@router.get("/rules")
def get_rule_analytics(db: Session = Depends(get_db)):
    """Public rule funnel and review list; merchant references are numeric ids only."""
    return analytics_service.rule_analytics(db)
