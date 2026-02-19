from __future__ import annotations

import json
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Tuple

from .models import Report, Strategy


@dataclass
class GeneratedVariant:
    style: str
    text: str
    guardrail_result: str
    numbers_used: Dict[str, float]


def _format_tons(value: float) -> str:
    return f"{value:.3f}"


def generate_strategy_variants(report: Report) -> List[GeneratedVariant]:
    scope1 = report.scope1_tco2e
    scope2 = report.scope2_tco2e
    total = scope1 + scope2

    if total < 100:
        intensity = "low"
    elif total < 1000:
        intensity = "moderate"
    else:
        intensity = "high"

    scope1_str = _format_tons(scope1)
    scope2_str = _format_tons(scope2)

    base_line = (
        f"For reporting year {report.reporting_year}, "
        f"Scope 1 emissions are {scope1_str} t CO2e "
        f"and Scope 2 emissions are {scope2_str} t CO2e."
    )

    if intensity == "low":
        focus_line = (
            "The company should preserve this low-emission profile by tightening data quality, "
            "maintaining efficient operations, and preparing for future regulatory expectations."
        )
    elif intensity == "moderate":
        focus_line = (
            "The company should prioritise efficiency measures, accelerate renewable electricity procurement, "
            "and introduce targeted abatement projects for the largest sources."
        )
    else:
        focus_line = (
            "The company should launch a structured decarbonisation programme with clear interim targets, "
            "phasing out carbon‑intensive activities and rapidly scaling low‑carbon alternatives."
        )

    short_text = (
        f"{base_line} "
        f"{focus_line} "
        "All figures are expressed in metric tons of CO2e after unit normalisation."
    )

    neutral_extra = (
        "The strategy should link operational actions to year‑on‑year reduction milestones, "
        "with governance that assigns clear ownership for Scope 1 and Scope 2 performance. "
        "Reporting should remain aligned to the stated reporting year without introducing unsupported claims."
    )

    if report.energy_consumption_kwh is not None:
        energy_line = (
            f"Reported energy consumption is {report.energy_consumption_kwh:.0f} kWh, "
            "which should be monitored alongside emissions intensity."
        )
    else:
        energy_line = (
            "Where energy consumption data is incomplete, the company should improve metering and data coverage."
        )

    neutral_text = (
        f"{base_line} "
        f"{energy_line} "
        f"{focus_line} "
        f"{neutral_extra} "
        "All numeric values are taken directly from the normalised inventory in tons of CO2e."
    )

    detailed_blocks = []
    detailed_blocks.append(
        "Governance & Scope: "
        f"For reporting year {report.reporting_year}, the strategy covers Scope 1 "
        f"({scope1_str} t CO2e) and Scope 2 ({scope2_str} t CO2e) emissions only. "
        "No additional scopes or geographies are assumed beyond the provided data."
    )
    detailed_blocks.append(
        "Targets & Trajectory: "
        f"Using the current baseline of {scope1_str} t CO2e (Scope 1) and "
        f"{scope2_str} t CO2e (Scope 2), the company should define annual reduction "
        "objectives that are realistic for its operations, without referencing external "
        "commitments that are not stated in the input."
    )
    if report.energy_consumption_kwh is not None:
        detailed_blocks.append(
            "Operational Measures: "
            f"Link energy‑efficiency initiatives to the reported {report.energy_consumption_kwh:.0f} kWh "
            "of consumption, focusing on the largest controllable loads and procurement choices."
        )
    detailed_blocks.append(
        "Data & Controls: "
        "Maintain consistent activity data, emission factors, and calculation methods for future years "
        "so that progress can be compared directly to the current reporting year."
    )
    detailed_blocks.append(
        "Verification: "
        "Where feasible, seek limited assurance over the reported Scope 1 and Scope 2 figures. "
        "Do not assert verification or certification in disclosures unless it has actually occurred."
    )
    detailed_text = " ".join(detailed_blocks)

    numbers_used = {
        "scope1_tco2e": scope1,
        "scope2_tco2e": scope2,
    }

    variants: List[GeneratedVariant] = []
    for style, text in [
        ("short", short_text),
        ("neutral", neutral_text),
        ("detailed", detailed_text),
    ]:
        variants.append(
            GeneratedVariant(
                style=style,
                text=text,
                guardrail_result="pass",
                numbers_used=numbers_used,
            )
        )

    return variants


def apply_guardrails(report: Report, variants: List[GeneratedVariant]) -> Tuple[List[GeneratedVariant], str]:
    scope1 = report.scope1_tco2e
    scope2 = report.scope2_tco2e

    overall = "pass"
    for variant in variants:
        used1 = variant.numbers_used.get("scope1_tco2e")
        used2 = variant.numbers_used.get("scope2_tco2e")
        if used1 != scope1 or used2 != scope2:
            variant.guardrail_result = "fail"
            overall = "fail"
            continue

        text = variant.text.lower()
        if " kg co2e" in text and " t co2e" in text:
            variant.guardrail_result = "warn"
            if overall == "pass":
                overall = "warn"

    return variants, overall


def run_strategy_pipeline(report: Report) -> Tuple[Strategy, List[GeneratedVariant]]:
    start = time.perf_counter()
    variants = generate_strategy_variants(report)
    variants, _overall_guardrail = apply_guardrails(report, variants)
    duration_ms = int((time.perf_counter() - start) * 1000)

    strategy = Strategy(
        report=report,
        status="done",
        short_text=variants[0].text,
        short_guardrail_result=variants[0].guardrail_result,
        neutral_text=variants[1].text,
        neutral_guardrail_result=variants[1].guardrail_result,
        detailed_text=variants[2].text,
        detailed_guardrail_result=variants[2].guardrail_result,
        numbers_used_json=json.dumps(variants[0].numbers_used),
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
        duration_ms=duration_ms,
        model_name="stub",
        prompt_version="v1",
        token_usage=None,
    )

    return strategy, variants


