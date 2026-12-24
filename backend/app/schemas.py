from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, Field


class EstimateRequest(BaseModel):
    property_type: Literal["hdb", "condo", "landed"] = Field(
        description="Property segment. Only 'hdb' is supported for now."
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


class DetailChoice(BaseModel):
    """One extra property detail (PROPERTY_CATEGORY) and the answer given for it."""

    category_id: str = Field(min_length=1, max_length=64)
    option_ids: list[str] = Field(min_length=1, max_length=10)
    quantity: int | None = Field(default=None, ge=1, le=10, description="For 'count' categories, e.g. 3 units.")
    year_done: int | None = Field(default=None, ge=1960, le=2100, description="Year the work was done, if asked.")


class PredictionRequest(EstimateRequest):
    scenario: str = Field(
        default="baseline", description="Economic scenario code. Scenarios other than the baseline need Premium."
    )
    details: list[DetailChoice] = Field(
        default_factory=list, max_length=30, description="Optional extra details, such as renovations."
    )


# ---------------------------------------------------------------- my properties
class PropertyCreate(BaseModel):
    """Keep the flat of a prediction (USER_PROPERTY)."""

    prediction_id: str = Field(min_length=1, max_length=64)
    purpose: Literal["own", "considering"]
    name: str | None = Field(default=None, max_length=80)
    asking_price: float | None = Field(default=None, ge=50_000, le=5_000_000)


class PropertyUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    purpose: Literal["own", "considering"] | None = None
    asking_price: float | None = Field(default=None, ge=50_000, le=5_000_000)


class PropertyPredict(BaseModel):
    """Predict again. Without `inputs` the stored details are used as they are; the address never changes."""

    inputs: PredictionRequest | None = None


# ---------------------------------------------------------------- accounts
class Profile(BaseModel):
    """Sign-up profile (USER_PROFILE). Each value is checked against its list of choices."""

    age_range: str = Field(max_length=10)
    marital_status: str = Field(max_length=20)
    gender: str = Field(max_length=20)
    household_size: str = Field(max_length=3)
    intent: str = Field(max_length=20)
    budget_range: str = Field(max_length=20)
    towns: list[str] = Field(min_length=1, max_length=6)
    flat_types: list[str] = Field(default_factory=list, max_length=7)
    marketing_opt_in: bool = False


class EmailOnly(BaseModel):
    email: str = Field(min_length=3, max_length=254)


class SignupVerify(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    code: str = Field(pattern=r"^\s*\d{6}\s*$", description="The 6-digit code from the email.")


class SignupComplete(BaseModel):
    signup_ticket: str = Field(min_length=20, max_length=100)
    name: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=128)
    profile: Profile
    accept_terms: Literal[True] = Field(description="The terms of use and privacy notice must be accepted.")
    remember: bool = False


class ResetPassword(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    code: str = Field(pattern=r"^\s*\d{6}\s*$")
    new_password: str = Field(min_length=1, max_length=128)


class ProfileUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    profile: Profile


class DeleteAccount(BaseModel):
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


class AdminUserEdit(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(min_length=3, max_length=254)
    profile: Profile | None = None


class AdminUserDelete(BaseModel):
    confirm_email: str = Field(min_length=1, max_length=254)


class CategoryOptionIn(BaseModel):
    option_id: str | None = Field(default=None, max_length=64, description="Leave out to add a new option.")
    label: str = Field(min_length=1, max_length=60)
    effect_pct: float = Field(ge=-10, le=10, description="Adjustment as a percentage of the model's estimate.")


class CategoryIn(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    group_name: str = Field(min_length=2, max_length=40)
    description: str | None = Field(default=None, max_length=200)
    input_type: Literal["choice", "multi", "count", "yesno"]
    unit_label: str | None = Field(default=None, max_length=20)
    max_count: int | None = Field(default=None, ge=1, le=10)
    life_years: int | None = Field(default=None, ge=1, le=50)
    options: list[CategoryOptionIn] = Field(min_length=1, max_length=12)


class CategoryStatus(BaseModel):
    status: Literal["active", "retired"]
