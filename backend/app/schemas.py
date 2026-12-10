from __future__ import annotations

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
