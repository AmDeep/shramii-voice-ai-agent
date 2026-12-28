"""Pydantic schemas for bilingual extraction output.

Every Information Agent extraction passes through this schema before any DB write.
Invalid model output -> abstain or handoff; never coerced into a write.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator


class Extraction(BaseModel):
    """Validated structured extraction from a Hindi/English customer message.

    All fields required except lang (detected). preferred_time is stored as the
    raw customer string; parsing to Asia/Kolkata datetime happens in the
    scheduling layer using the injectable clock.
    """

    appliance_problem: str = Field(..., min_length=1, description="Customer-described appliance fault")
    address_landmark: str = Field(..., min_length=1, description="Landmark-only address, synthetic only")
    preferred_time: str = Field(..., min_length=1, description="Customer's preferred time (raw string)")
    lang: Literal["hi", "en", "mixed"] = Field(..., description="Detected input language")

    @field_validator("appliance_problem", "address_landmark", "preferred_time")
    @classmethod
    def _non_empty_after_strip(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("field must not be empty or whitespace-only")
        return v.strip()


class ExtractionResult(BaseModel):
    """Wrapper carrying extraction plus provenance and abstention flags."""

    extraction: Optional[Extraction] = None
    abstained: bool = False
    reason: Optional[str] = None
    evidence_ids: list[str] = Field(default_factory=list)
    lang: Optional[Literal["hi", "en", "mixed"]] = None
