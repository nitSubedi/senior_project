import re

from pydantic import BaseModel, Field, EmailStr, field_validator
from typing import Optional
from datetime import datetime


# ============ Auth Schemas ============

class UserCreate(BaseModel):
    email: EmailStr
    username: str = Field(..., min_length=3, max_length=50)
    password: str = Field(..., min_length=8)

    @field_validator("password")
    @classmethod
    def validate_password_complexity(cls, v: str) -> str:
        if not re.search(r"[A-Z]", v):
            raise ValueError("Password must contain at least one uppercase letter")
        if not re.search(r"[a-z]", v):
            raise ValueError("Password must contain at least one lowercase letter")
        if not re.search(r"[0-9]", v):
            raise ValueError("Password must contain at least one digit")
        return v


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserResponse(BaseModel):
    id: int
    email: str
    username: str
    is_active: bool
    created_at: datetime

    class Config:
        from_attributes = True


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class TokenData(BaseModel):
    user_id: Optional[int] = None


# ============ Sharing Schemas ============

class ShareRequest(BaseModel):
    prediction_id: int
    share_with_email: EmailStr
    can_edit: bool = False


class SharedPredictionResponse(BaseModel):
    id: int
    prediction_id: int
    shared_by: UserResponse
    shared_with: UserResponse
    can_edit: bool
    created_at: datetime

    class Config:
        from_attributes = True


class PredictionRequest(BaseModel):
    sequence: str = Field(..., min_length=10, max_length=10000, description="Protein sequence")
    name: Optional[str] = Field(None, max_length=255, description="Optional job name")

    @field_validator("name")
    @classmethod
    def sanitize_name(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        v = re.sub(r"<[^>]+>", "", v)
        v = re.sub(r"[^\w\s\-.,()/#]", "", v)
        return v.strip() or None


class SitePrediction(BaseModel):
    position: int
    residue: str
    site_type: str  # "N-linked" or "O-linked"
    probability: float


class PredictionResponse(BaseModel):
    prediction_id: Optional[int] = None
    protein_length: int
    predictions: list[SitePrediction]
    model_version: str
    name: Optional[str] = None
    sequence: Optional[str] = None


class StructureRequest(BaseModel):
    sequence: str = Field(..., min_length=10, max_length=400, description="Protein sequence (max 400 for ESMFold)")


class StructureResponse(BaseModel):
    pdb_data: Optional[str] = None
    error: Optional[str] = None


class KnownSiteSchema(BaseModel):
    position: int
    site_type: str
    glycan_composition: Optional[str] = None
    source: Optional[str] = None

    class Config:
        from_attributes = True


class ProteinSchema(BaseModel):
    uniprot_id: Optional[str]
    protein_name: Optional[str]
    organism: Optional[str]
    sequence: str
    known_sites: list[KnownSiteSchema] = []

    class Config:
        from_attributes = True


class ComparisonResponse(BaseModel):
    predicted: list[SitePrediction]
    known: list[KnownSiteSchema]
    metrics: dict
