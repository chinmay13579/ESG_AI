from __future__ import annotations

import os

from fastapi.testclient import TestClient

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.main import app  # noqa: E402
from app.database import init_db  # noqa: E402


def setup_module() -> None:
    if os.path.exists("esg_reports.db"):
        os.remove("esg_reports.db")
    init_db()


client = TestClient(app)


def _sample_report_payload():
    return {
        "company_name": "Example Corp",
        "reporting_year": 2024,
        "scope1_value": 50000,
        "scope1_unit": "kg_co2e",
        "scope2_value": 80,
        "scope2_unit": "t_co2e",
        "energy_consumption_kwh": 120000,
        "notes": "Test report",
    }


def test_create_and_get_latest_report():
    resp = client.post("/reports", json=_sample_report_payload())
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["company_name"] == "Example Corp"
    assert data["scope1_tco2e"] == 50
    assert data["scope2_tco2e"] == 80

    latest = client.get("/reports/latest")
    assert latest.status_code == 200
    latest_data = latest.json()
    assert latest_data["id"] == data["id"]


def test_generate_strategy_and_retrieve():
    resp = client.post("/reports", json=_sample_report_payload())
    report_id = resp.json()["id"]

    gen = client.post(f"/reports/{report_id}/generate-strategy")
    assert gen.status_code == 200
    body = gen.json()
    assert body["report_id"] == report_id
    assert body["status"] == "done"
    assert len(body["variants"]) == 3

    styles = {v["style"] for v in body["variants"]}
    assert styles == {"short", "neutral", "detailed"}

    for variant in body["variants"]:
        text = variant["text"].lower()
        # Each variant should clearly reference both scopes,
        # but the exact phrasing can vary by template.
        assert "scope 1" in text
        assert "scope 2" in text
        assert variant["guardrail_result"] in {"pass", "warn", "fail"}
        nums = variant["numbers_used"]
        assert nums["scope1_tco2e"] == body["variants"][0]["numbers_used"][
            "scope1_tco2e"
        ]

    again = client.post(f"/reports/{report_id}/generate-strategy")
    assert again.status_code == 200
    assert again.json()["id"] == body["id"]

    got = client.get(f"/reports/{report_id}/strategy")
    assert got.status_code == 200
    assert got.json()["id"] == body["id"]
