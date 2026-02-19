# ESG Strategy Service (Backend-Only)

This repository contains a **minimal but production-minded backend service** for ESG (environmental, social, governance) reporting and strategy generation.

The goal is to implement a complete, testable backend component that a SaaS product can call to:

- Ingest emissions reports with a clear, validated input contract.
- Normalize and persist core Scope 1 & 2 metrics (optionally Scope 3, energy, notes).
- Generate three strategy variants (short, neutral, detailed) via an AI-style pipeline.
- Apply guardrails for numeric and unit consistency and avoid hallucinated facts.
- Persist generated strategies with metadata for observability and traceability.

No UI is included; interaction is via HTTP APIs and tests.

---

## 1. Tech Stack & Layout

- Language: Python 3
- Web framework: FastAPI
- ORM / DB: SQLAlchemy + SQLite
- Validation: Pydantic v2
- Testing: Pytest + FastAPI `TestClient`

Directory structure:

- `app/`
  - `main.py` – FastAPI application and HTTP endpoints.
  - `database.py` – DB engine, session dependency, schema initialization.
  - `models.py` – SQLAlchemy ORM models (`Report`, `Strategy`).
  - `schemas.py` – Pydantic models for request/response contracts.
  - `strategy_engine.py` – Stubbed AI pipeline, guardrails, observability metadata.
- `tests/`
  - `test_api.py` – API tests for reports and strategies.
- `eval_cases.json` – Small set of evaluation inputs.
- `eval_harness.py` – Mini evaluation harness for regression checks.
- `requirements.txt` – Python dependencies.
- `AGENTS.md` – Local repo instructions (for the AI coding assistant).

---

## 2. Setup & Environment

From the project root (`c:\Users\chinm\Downloads\ESG pipeline` or equivalent):

```bash
python -m venv esg
.\esg\Scripts\Activate.ps1          # PowerShell on Windows
pip install -r requirements.txt
```

To run the API:

```bash
uvicorn app.main:app --reload
```

The interactive documentation will be available at:

- OpenAPI/Swagger UI: `http://127.0.0.1:8000/docs`
- OpenAPI JSON: `http://127.0.0.1:8000/openapi.json`

---

## 3. Data Model & Normalization

### 3.1 Report model (`app/models.py`)

Core persisted entity representing a single ESG emissions report:

- Identity & uniqueness:
  - `id: int` – Primary key.
  - `company_name: str` – Name of the company.
  - `reporting_year: int` – Reporting year (e.g. 2024).
  - Unique constraint on `(company_name, reporting_year)` to avoid duplicates.

- Raw input values:
  - `scope1_value: float`
  - `scope1_unit: str` – `"kg_co2e"` or `"t_co2e"`.
  - `scope2_value: float`
  - `scope2_unit: str` – `"kg_co2e"` or `"t_co2e"`.
  - `scope3_value: Optional[float]`
  - `scope3_unit: Optional[str]` – `"kg_co2e"` or `"t_co2e"`.
  - `energy_consumption_kwh: Optional[float]`
  - `notes: Optional[str]`

- Normalized fields:
  - `scope1_tco2e: float`
  - `scope2_tco2e: float`

  Conversion logic:

  - If input unit is `"kg_co2e"`, divide by 1000.
  - If input unit is `"t_co2e"`, keep the value.

- Metadata:
  - `created_at: datetime`

### 3.2 Strategy model (`app/models.py`)

Represents a generated strategy for a report (1:1 relationship):

- Identity & relationship:
  - `id: int`
  - `report_id: int` – Foreign key to `Report.id`, unique to enforce 1:1.

- Status / stability:
  - `status: Enum("pending", "done", "failed")`

- Variant texts:
  - `short_text: Text`
  - `short_guardrail_result: str` (`"pass"`, `"warn"`, `"fail"`)
  - `neutral_text: Text`
  - `neutral_guardrail_result: str`
  - `detailed_text: Text`
  - `detailed_guardrail_result: str`

- Traceability & observability:
  - `numbers_used_json: Text` – JSON snapshot of key numbers used (e.g. `{"scope1_tco2e": 50.0, "scope2_tco2e": 80.0}`).
  - `created_at: datetime`
  - `updated_at: datetime`
  - `duration_ms: Optional[int]` – Time to run the generation pipeline.
  - `model_name: str` – e.g. `"stub"` or `"gpt-4.1"`.
  - `prompt_version: str` – e.g. `"v1"`.
  - `token_usage: Optional[int]` – Optional for real LLM calls.

---

## 4. Pydantic Schemas & Input Contract

All external contracts are defined in `app/schemas.py`. FastAPI uses these for:

- Request validation (422 responses on invalid input).
- Response shaping and validation (ensuring the API returns a fixed schema).

### 4.1 Report input and output

**Request model** – `ReportCreate` (inherits `ReportBase`):

- Required:
  - `company_name: str` – non-empty.
  - `reporting_year: int` – between 1900 and 2200.
  - `scope1_value: float`
  - `scope1_unit: "kg_co2e" | "t_co2e"`
  - `scope2_value: float`
  - `scope2_unit: "kg_co2e" | "t_co2e"`
- Optional:
  - `scope3_value: float | None`
  - `scope3_unit: "kg_co2e" | "t_co2e" | None`
  - `energy_consumption_kwh: float | None`
  - `notes: str | None`

Validator in `ReportBase`:

- Ensures `scope3_value` and `scope3_unit` are consistent:
  - If `scope3_unit` is provided but `scope3_value` is missing: error.
  - If `scope3_value` is provided but `scope3_unit` is missing: error.

**Response model** – `ReportOut`:

- Inherits all fields from `ReportBase`.
- Adds:
  - `id: int`
  - `scope1_tco2e: float`
  - `scope2_tco2e: float`
  - `created_at: datetime`

### 4.2 Strategy output schema

**Variant model** – `StrategyVariant`:

- `style: "short" | "neutral" | "detailed"`
- `text: str`
- `guardrail_result: "pass" | "warn" | "fail"`
- `numbers_used: dict` – carries normalized numbers used in the text (keys like `scope1_tco2e`, `scope2_tco2e`).

**Top-level strategy model** – `StrategyOut`:

- `id: int`
- `report_id: int`
- `status: "pending" | "done" | "failed"`
- `created_at: datetime`
- `updated_at: datetime`
- `duration_ms: Optional[int]`
- `model_name: str`
- `prompt_version: str`
- `token_usage: Optional[int]`
- `variants: list[StrategyVariant]` – exactly three entries under normal operation.

---

## 5. API Endpoints & Behavior

### 5.1 `POST /reports` – create or update a report

**Purpose:**  
Validate the input contract, normalize scopes, and persist a report. Upsert behavior prevents duplicates by `(company_name, reporting_year)`.

**Request body example:**

```json
{
  "company_name": "Example Corp",
  "reporting_year": 2024,
  "scope1_value": 50000,
  "scope1_unit": "kg_co2e",
  "scope2_value": 80,
  "scope2_unit": "t_co2e",
  "energy_consumption_kwh": 120000,
  "notes": "Test report from Swagger"
}
```

**Response (200) example (simplified):**

```json
{
  "company_name": "Example Corp",
  "reporting_year": 2024,
  "scope1_value": 50000.0,
  "scope1_unit": "kg_co2e",
  "scope2_value": 80.0,
  "scope2_unit": "t_co2e",
  "scope3_value": null,
  "scope3_unit": null,
  "energy_consumption_kwh": 120000.0,
  "notes": "Test report from Swagger",
  "id": 1,
  "scope1_tco2e": 50.0,
  "scope2_tco2e": 80.0,
  "created_at": "2026-02-19T10:02:35.617Z"
}
```

**Upsert semantics:**

- If a report with the same `company_name` and `reporting_year` already exists, its values are updated.
- This prevents logical duplicates while still allowing changes.

### 5.2 `GET /reports/latest` – retrieve the latest report

Returns the most recent `Report` ordered by `created_at`.  
If no reports exist, returns `404` with JSON: `{"detail": "No reports found"}`.

### 5.3 `POST /reports/{id}/generate-strategy` – run AI pipeline

**Purpose:**  
Generate three strategy variants (short, neutral, detailed) based on the normalized data and store them in the DB.

Steps:

1. Look up the `Report` by `id`. If missing, respond with `404` (`{"detail": "Report not found"}`).
2. Check if a `Strategy` already exists for this report.
   - If yes, return the existing strategy (idempotent behavior).
3. If no strategy exists:
   - Call `run_strategy_pipeline(report)`.
   - Persist the new `Strategy`.
   - Return it as `StrategyOut`.

**Response:**

- Contains:
  - Metadata: `status`, `created_at`, `updated_at`, `duration_ms`, `model_name="stub"`, `prompt_version="v1"`, optional `token_usage`.
  - `variants`: three objects with `style`, `text`, `guardrail_result`, `numbers_used`.

### 5.4 `GET /reports/{id}/strategy` – fetch stored strategy

Fetches the persisted `Strategy` for a report and returns it in the same `StrategyOut` schema.

If no strategy is found, returns `404` with `{"detail": "Strategy not found"}`.

---

## 6. Strategy Generation Pipeline & LLM Stub

All strategy logic lives in `app/strategy_engine.py`.

### 6.1 Generation logic (`generate_strategy_variants`)

Input: a `Report` ORM object with normalized fields set.

- Compute:
  - `scope1 = report.scope1_tco2e`
  - `scope2 = report.scope2_tco2e`
  - `total = scope1 + scope2`
  - Intensity bucket:
    - `< 100 t CO2e` → `"low"`
    - `< 1000 t CO2e` → `"moderate"`
    - `>= 1000 t CO2e` → `"high"`

- Build shared base sentence:

  > For reporting year {reporting_year}, Scope 1 emissions are {scope1_str} t CO2e and Scope 2 emissions are {scope2_str} t CO2e.

- Generate three variants:
  - **Short**: 2–4 sentences focusing on current emissions level and 1–2 high-level actions.
  - **Neutral**: longer explanatory text (5–8 sentences) that also:
    - Mentions energy consumption if available.
    - Talks about governance and year-on-year reductions.
  - **Detailed**: multiple concatenated “blocks”:
    - Governance & Scope.
    - Targets & Trajectory.
    - Operational Measures (conditional on energy data).
    - Data & Controls.
    - Verification.

- Each variant is represented as a `GeneratedVariant`:

  - `style` – `"short" | "neutral" | "detailed"`.
  - `text` – the generated text.
  - `guardrail_result` – initially `"pass"`.
  - `numbers_used` – `{"scope1_tco2e": scope1, "scope2_tco2e": scope2}`.

### 6.2 Guardrails (`apply_guardrails`)

Ensures that the generated variants are numerically and unit consistent:

- **Numeric consistency**:
  - Validates that `variant.numbers_used["scope1_tco2e"] == report.scope1_tco2e`
    and `["scope2_tco2e"] == report.scope2_tco2e`.
  - If mismatch: `guardrail_result="fail"` for that variant.

- **Unit consistency**:
  - Text uses only `t CO2e` after normalization.
  - Additional check: if the text contains both `" kg co2e"` and `" t co2e"`, `guardrail_result` is set to `"warn"`.

- **Hallucination minimization**:
  - The stub generator uses only:
    - `company_name`
    - `reporting_year`
    - `scope1_tco2e`, `scope2_tco2e`
    - `energy_consumption_kwh` (if present)
  - No external commitments, certifications, or additional facts are referenced.

### 6.3 Pipeline wrapper (`run_strategy_pipeline`)

This function orchestrates generation, guardrails, and observability:

1. Measure start time.
2. Call `generate_strategy_variants(report)`.
3. Run `apply_guardrails(report, variants)`.
4. Compute `duration_ms`.
5. Build a `Strategy` ORM instance:
   - `status="done"`.
   - Fill `short_text`, `neutral_text`, `detailed_text`.
   - Fill `*_guardrail_result`.
   - Store `numbers_used_json` from the variants.
   - Set `created_at`, `updated_at`, `duration_ms`.
   - Set `model_name="stub"`, `prompt_version="v1"`, `token_usage=None`.

The FastAPI endpoint then persists this `Strategy` and returns it serialized through `StrategyOut`.

### 6.4 Where a real LLM would plug in

To switch from a stub to an actual LLM:

- Replace or extend `generate_strategy_variants` to:
  - Build a prompt that includes:
    - `reporting_year`
    - `scope1_tco2e`, `scope2_tco2e` plus units
    - Optional energy data
    - Requirements about three variants and a JSON schema.
  - Call your LLM API client.
  - Parse the JSON response.
  - Validate it against the `StrategyVariant` schema before returning.

The rest (guardrails, persistence, observability) can remain as-is.

---

## 7. Guardrails, Idempotency, Observability (Summary)

- **Guardrails**
  - Numeric consistency via `numbers_used` vs. normalized DB values.
  - Unit consistency checks on the presence of `"kg"` vs `"t"` strings.
  - Design-time hallucination minimization by restricting what data can be referenced.

- **Idempotency**
  - `POST /reports/{id}/generate-strategy`:
    - If a `Strategy` already exists for the `report_id`, returns the existing row instead of inserting a new one.

- **Observability**
  - Per run:
    - `status`: `pending`/`done`/`failed` (currently set to `done` on success).
    - `created_at`, `updated_at`.
    - `duration_ms` for the pipeline.
    - `model_name`, `prompt_version`, optional `token_usage`.
    - Per-variant `guardrail_result`.

---

## 8. Tests

Tests live in `tests/test_api.py` and can be executed with:

```bash
pytest
```

Coverage includes:

- Report creation and normalization via `POST /reports`:
  - Validates `scope1_tco2e` and `scope2_tco2e` values.
- Retrieval of last report via `GET /reports/latest`.
- Strategy generation via `POST /reports/{id}/generate-strategy`:
  - Checks:
    - 3 variants exist.
    - Styles are `short`, `neutral`, `detailed`.
    - Text references Scope 1 and Scope 2.
    - `guardrail_result` fields exist and are valid.
    - `numbers_used` is consistent across variants.
- Idempotency:
  - Calling generate twice for the same report returns the same strategy `id`.
- Retrieval of stored strategy via `GET /reports/{id}/strategy`.

---

## 9. Mini Evaluation Harness

The mini eval harness is designed for quick regression-style checks.

### 9.1 Cases (`eval_cases.json`)

Contains 3 predefined input reports:

- `LowCo` – Low emissions.
- `MidCo` – Moderate emissions.
- `HighCo` – High emissions.

Each has the required fields and some optional ones (like energy).

### 9.2 Running the harness (`eval_harness.py`)

Run:

```bash
python eval_harness.py
```

This will:

1. Remove any existing `esg_reports.db` file.
2. Initialize DB schema.
3. For each case:
   - Create a report via `POST /reports`.
   - Generate a strategy via `POST /reports/{id}/generate-strategy`.
   - Verify:
     - Exactly 3 variants exist.
     - Normalized numbers (formatted to 3 decimals) appear in the texts.
     - No variant has `guardrail_result == "fail"`.
4. Print a human-readable summary, for example:

```text
Eval summary:
- LowCo (report 1): numbers_ok=True, guardrails_pass_or_warn=True
- MidCo (report 2): numbers_ok=True, guardrails_pass_or_warn=True
- HighCo (report 3): numbers_ok=True, guardrails_pass_or_warn=True
```

This acts as a lightweight regression harness ensuring that core behavior doesn’t silently break as strategy templates or logic evolve.

---

## 10. Next Steps / Extension Ideas

- Replace the stubbed `strategy_engine` with a real LLM call while keeping:
  - Strict JSON schema for structured output.
  - Guardrails for numeric and unit consistency.
  - Observability fields populated from the LLM call (model name, token usage).
- Add authentication / multi-tenant separation for SaaS use.
- Introduce migrations for DB schema evolution (e.g. Alembic).
- Extend guardrails to:
  - Enforce length ranges more strictly.
  - Run regex checks for numbers and unit strings.
  - Detect and flag unsupported claims more aggressively.

This README should gives us a full, end-to-end view of how the service works and where to plug in additional AI or product integrations.
