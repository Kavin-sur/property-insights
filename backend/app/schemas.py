from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, Field


class EstimateRequest(BaseModel):
    property_type: Literal["hdb", "condo", "landed"] = Field(
        description="Property segment. Only 'hdb' is supported in this prototype."
    )
    address: str = Field(
        min_length=3, max_length=120, description="Block and street ('406 ANG MO KIO AVE 10') or a 6-digit postal code."
    )
    flat_type: str
    floor_area_sqm: float = Field(gt=0, le=400)
    storey_range: str
    flat_model: str | None = Field(
        default=None, description="Optional. Defaults to the most common model for this block and flat type."
    )
    lease_commence_year: int | None = Field(
        default=None, ge=1960, le=2030, description="Optional. Defaults to the block's recorded lease start."
    )


class PredictionRequest(EstimateRequest):
    scenario: str = Field(
        default="baseline", description="Economic scenario code. Scenarios other than the baseline need Premium."
    )


# ---------------------------------------------------------------- accounts
class RegisterRequest(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)


class LoginRequest(BaseModel):
    email: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=128)
    remember: bool = False


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=1, max_length=128)


class SubscribeRequest(BaseModel):
    request_key: uuid.UUID = Field(description="Idempotency key: a retry with the same key cannot pay twice.")
    scenario: Literal["succeed", "decline", "error"] = Field(
        default="succeed", description="Demonstration payment: choose how the simulated payment turns out."
    )


class SaveRequest(BaseModel):
    prediction_id: str = Field(min_length=1, max_length=64)
    label: str | None = Field(default=None, max_length=80, description="Optional label, e.g. 'Parents' flat'.")


class LabelUpdate(BaseModel):
    label: str | None = Field(default=None, max_length=80)


# ---------------------------------------------------------------- admin
class AdminUserUpdate(BaseModel):
    plan: Literal["free", "premium"] | None = None
    role: Literal["user", "admin"] | None = None
    status: Literal["active", "disabled"] | None = None


class ActivateModel(BaseModel):
    model_id: str = Field(min_length=1, max_length=64, pattern=r"^[a-z]{2,3}-[a-z]+-\d{8}$")
