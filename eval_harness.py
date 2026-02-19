from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.database import init_db
from app.main import app


def run_eval() -> None:
    if Path("esg_reports.db").exists():
        Path("esg_reports.db").unlink()
    init_db()
    client = TestClient(app)

    cases_path = Path("eval_cases.json")
    cases = json.loads(cases_path.read_text(encoding="utf-8"))

    summary = []
    for case in cases:
        report_resp = client.post("/reports", json=case)
        report_resp.raise_for_status()
        report_id = report_resp.json()["id"]

        gen_resp = client.post(f"/reports/{report_id}/generate-strategy")
        gen_resp.raise_for_status()
        body = gen_resp.json()

        variants = body["variants"]
        assert len(variants) == 3

        all_numbers_in_text = True
        guardrails_ok = True

        nums = variants[0]["numbers_used"]
        s1 = nums["scope1_tco2e"]
        s2 = nums["scope2_tco2e"]
        s1_str = f"{s1:.3f}"
        s2_str = f"{s2:.3f}"

        for v in variants:
            text = v["text"]
            if s1_str not in text or s2_str not in text:
                all_numbers_in_text = False
            if v["guardrail_result"] == "fail":
                guardrails_ok = False

        summary.append(
            {
                "company_name": case["company_name"],
                "report_id": report_id,
                "all_numbers_in_text": all_numbers_in_text,
                "guardrails_pass_or_warn": guardrails_ok,
            }
        )

    print("Eval summary:")
    for item in summary:
        print(
            f"- {item['company_name']} (report {item['report_id']}): "
            f"numbers_ok={item['all_numbers_in_text']}, "
            f"guardrails_pass_or_warn={item['guardrails_pass_or_warn']}"
        )


if __name__ == "__main__":
    run_eval()


