from typing import Optional
from pydantic import BaseModel, Field


class CommerceCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    category: str = Field(..., min_length=1, max_length=100)
    city: str = Field(..., min_length=1, max_length=100)


class CommerceUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=200)
    category: Optional[str] = Field(None, min_length=1, max_length=100)
    city: Optional[str] = Field(None, min_length=1, max_length=100)


class CommerceOut(BaseModel):
    id: int
    name: str
    category: str
    city: str

    model_config = {"from_attributes": True}
