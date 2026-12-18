from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Commerce
from ..schemas import CommerceCreate, CommerceOut, CommerceUpdate

router = APIRouter(prefix="/commerces", tags=["commerces"])


@router.post("", response_model=CommerceOut, status_code=201)
def create_commerce(payload: CommerceCreate, db: Session = Depends(get_db)):
    commerce = Commerce(**payload.model_dump())
    db.add(commerce)
    db.commit()
    db.refresh(commerce)
    return commerce


@router.get("", response_model=list[CommerceOut])
def list_commerces(db: Session = Depends(get_db)):
    return db.query(Commerce).order_by(Commerce.id.desc()).all()


@router.get("/{commerce_id}", response_model=CommerceOut)
def get_commerce(commerce_id: int, db: Session = Depends(get_db)):
    commerce = db.query(Commerce).filter(Commerce.id == commerce_id).first()
    if not commerce:
        raise HTTPException(status_code=404, detail="Commerce introuvable")
    return commerce


@router.put("/{commerce_id}", response_model=CommerceOut)
def update_commerce(commerce_id: int, payload: CommerceUpdate, db: Session = Depends(get_db)):
    commerce = db.query(Commerce).filter(Commerce.id == commerce_id).first()
    if not commerce:
        raise HTTPException(status_code=404, detail="Commerce introuvable")
    for field, val in payload.model_dump(exclude_unset=True).items():
        setattr(commerce, field, val)
    db.commit()
    db.refresh(commerce)
    return commerce
