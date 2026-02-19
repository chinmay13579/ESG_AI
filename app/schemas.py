from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field, ValidationInfo, field_validator


UnitEnum = Literal["kg_co2e", "t_co2e"]
GuardrailResult = Literal["pass", "warn", "fail"]
StrategyStatus = Literal["pending", "done", "failed"]


class ReportBase(BaseModel):
    company_name: str = Field(..., min_length=1)
    reporting_year: int = Field(..., ge=1900, le=2200)

    scope1_value: float
    scope1_unit: UnitEnum
    scope2_value: float
    scope2_unit: UnitEnum

    scope3_value: Optional[float] = None
    scope3_unit: Optional[UnitEnum] = None
    energy_consumption_kwh: Optional[float] = None
    notes: Optional[str] = None

    @field_validator("scope3_unit")
    @classmethod
    def validate_scope3_unit(
        cls, v: Optional[str], info: ValidationInfo
    ) -> Optional[str]:
        data = info.data or {}
        if v is not None and data.get("scope3_value") is None:
            raise ValueError("scope3_unit provided without scope3_value")
        if v is None and data.get("scope3_value") is not None:
            raise ValueError("scope3_value provided without scope3_unit")
        return v


class ReportCreate(ReportBase):
    pass


class ReportOut(ReportBase):
    id: int
    scope1_tco2e: float
    scope2_tco2e: float
    created_at: datetime

    class Config:
        from_attributes = True


class StrategyVariant(BaseModel):
    style: Literal["short", "neutral", "detailed"]
    text: str
    guardrail_result: GuardrailResult
    numbers_used: dict


class StrategyOut(BaseModel):
    id: int
    report_id: int
    status: StrategyStatus
    created_at: datetime
    updated_at: datetime
    duration_ms: Optional[int]
    model_name: str
    prompt_version: str
    token_usage: Optional[int]
    variants: list[StrategyVariant]

    class Config:
        from_attributes = True

