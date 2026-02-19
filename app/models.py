from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Column,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from .database import Base


class Report(Base):
    __tablename__ = "reports"
    __table_args__ = (
        UniqueConstraint(
            "company_name",
            "reporting_year",
            name="uq_report_company_year",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    company_name = Column(String(255), nullable=False)
    reporting_year = Column(Integer, nullable=False)

    scope1_value = Column(Float, nullable=False)
    scope1_unit = Column(String(16), nullable=False)  # kg_co2e or t_co2e
    scope2_value = Column(Float, nullable=False)
    scope2_unit = Column(String(16), nullable=False)

    scope3_value = Column(Float, nullable=True)
    scope3_unit = Column(String(16), nullable=True)
    energy_consumption_kwh = Column(Float, nullable=True)
    notes = Column(Text, nullable=True)

    scope1_tco2e = Column(Float, nullable=False)
    scope2_tco2e = Column(Float, nullable=False)

    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    strategy = relationship("Strategy", back_populates="report", uselist=False)


class Strategy(Base):
    __tablename__ = "strategies"

    id = Column(Integer, primary_key=True, index=True)
    report_id = Column(Integer, ForeignKey("reports.id"), unique=True, nullable=False)

    status = Column(
        Enum("pending", "done", "failed", name="strategy_status"),
        nullable=False,
        default="pending",
    )

    short_text = Column(Text, nullable=True)
    short_guardrail_result = Column(String(16), nullable=True)
    neutral_text = Column(Text, nullable=True)
    neutral_guardrail_result = Column(String(16), nullable=True)
    detailed_text = Column(Text, nullable=True)
    detailed_guardrail_result = Column(String(16), nullable=True)

    numbers_used_json = Column(Text, nullable=True)

    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
    )
    duration_ms = Column(Integer, nullable=True)
    model_name = Column(String(64), nullable=False, default="stub")
    prompt_version = Column(String(32), nullable=False, default="v1")
    token_usage = Column(Integer, nullable=True)

    report = relationship("Report", back_populates="strategy")


