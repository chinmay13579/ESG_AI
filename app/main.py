from __future__ import annotations

from datetime import datetime
from typing import List

from fastapi import Depends, FastAPI, HTTPException, Path
from sqlalchemy.orm import Session

from .database import get_session, init_db
from .models import Report, Strategy
from .schemas import ReportCreate, ReportOut, StrategyOut, StrategyVariant
from .strategy_engine import run_strategy_pipeline

app = FastAPI(title="ESG Strategy Service", version="0.1.0")


def _normalize_to_tons(value: float, unit: str) -> float:
    if unit == "t_co2e":
        return value
    if unit == "kg_co2e":
        return value / 1000.0
    raise ValueError(f"Unsupported unit: {unit}")


@app.on_event("startup")
def on_startup() -> None:
    init_db()


@app.post("/reports", response_model=ReportOut)
def create_or_update_report(
    payload: ReportCreate,
    db: Session = Depends(get_session),
) -> ReportOut:
    scope1_t = _normalize_to_tons(payload.scope1_value, payload.scope1_unit)
    scope2_t = _normalize_to_tons(payload.scope2_value, payload.scope2_unit)

    existing = (
        db.query(Report)
        .filter(
            Report.company_name == payload.company_name,
            Report.reporting_year == payload.reporting_year,
        )
        .one_or_none()
    )

    if existing:
        report = existing
    else:
        report = Report(
            company_name=payload.company_name,
            reporting_year=payload.reporting_year,
        )
        db.add(report)

    report.scope1_value = payload.scope1_value
    report.scope1_unit = payload.scope1_unit
    report.scope2_value = payload.scope2_value
    report.scope2_unit = payload.scope2_unit
    report.scope3_value = payload.scope3_value
    report.scope3_unit = payload.scope3_unit
    report.energy_consumption_kwh = payload.energy_consumption_kwh
    report.notes = payload.notes

    report.scope1_tco2e = scope1_t
    report.scope2_tco2e = scope2_t

    db.flush()
    return ReportOut.model_validate(report)


@app.get("/reports/latest", response_model=ReportOut)
def get_latest_report(db: Session = Depends(get_session)) -> ReportOut:
    report = db.query(Report).order_by(Report.created_at.desc()).first()
    if not report:
        raise HTTPException(status_code=404, detail="No reports found")
    return ReportOut.model_validate(report)


@app.post("/reports/{report_id}/generate-strategy", response_model=StrategyOut)
def generate_strategy(
    report_id: int = Path(..., ge=1),
    db: Session = Depends(get_session),
) -> StrategyOut:
    report = db.query(Report).filter(Report.id == report_id).one_or_none()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")

    existing = db.query(Strategy).filter(Strategy.report_id == report.id).one_or_none()
    if existing:
        return _strategy_to_schema(existing)

    strategy, variants = run_strategy_pipeline(report)
    db.add(strategy)
    db.flush()

    return _strategy_to_schema(strategy, variants)


@app.get("/reports/{report_id}/strategy", response_model=StrategyOut)
def get_strategy(
    report_id: int = Path(..., ge=1),
    db: Session = Depends(get_session),
) -> StrategyOut:
    strategy = (
        db.query(Strategy).filter(Strategy.report_id == report_id).one_or_none()
    )
    if not strategy:
        raise HTTPException(status_code=404, detail="Strategy not found")
    return _strategy_to_schema(strategy)


def _strategy_to_schema(
    strategy: Strategy, variants: List = None
) -> StrategyOut:
    if variants is None:
        from .strategy_engine import GeneratedVariant
        import json

        numbers_used = {}
        if strategy.numbers_used_json:
            numbers_used = json.loads(strategy.numbers_used_json)

        variants = [
            GeneratedVariant(
                style="short",
                text=strategy.short_text or "",
                guardrail_result=strategy.short_guardrail_result or "pass",
                numbers_used=numbers_used,
            ),
            GeneratedVariant(
                style="neutral",
                text=strategy.neutral_text or "",
                guardrail_result=strategy.neutral_guardrail_result or "pass",
                numbers_used=numbers_used,
            ),
            GeneratedVariant(
                style="detailed",
                text=strategy.detailed_text or "",
                guardrail_result=strategy.detailed_guardrail_result or "pass",
                numbers_used=numbers_used,
            ),
        ]

    variant_models = [
        StrategyVariant(
            style=v.style,
            text=v.text,
            guardrail_result=v.guardrail_result,
            numbers_used=v.numbers_used,
        )
        for v in variants
    ]

    return StrategyOut(
        id=strategy.id,
        report_id=strategy.report_id,
        status=strategy.status,
        created_at=strategy.created_at,
        updated_at=strategy.updated_at or datetime.utcnow(),
        duration_ms=strategy.duration_ms,
        model_name=strategy.model_name,
        prompt_version=strategy.prompt_version,
        token_usage=strategy.token_usage,
        variants=variant_models,
    )


