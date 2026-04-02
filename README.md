# Reimbursement Auditing Prototype

## Overview

This project is a FastAPI + Streamlit reimbursement auditing prototype for receipt processing, policy parsing, compliance evaluation, item selection, and report generation.

The current system includes:

- real PaddleOCR receipt text extraction
- Gemini-based structured extraction and policy parsing
- SQLite persistence for policies, receipts, and reports
- a lightweight agentic workflow layer for routing and review
- pytest-based unit and API smoke tests

## System Architecture

High-level flow:

1. Upload a receipt in Streamlit
2. FastAPI runs PaddleOCR and Gemini structured extraction
3. The active reimbursement policy is loaded from SQLite
4. An orchestration step decides whether the case should proceed directly or be escalated for manual review
5. Compliance evaluation runs against the normalized receipt and policy data
6. A reviewer step adds workflow-level notes and flags
7. The user selects reimbursable items and generates a reimbursement report
8. Receipts and reports are stored in SQLite

## Main Modules

- `backend/main.py`
  - FastAPI app entrypoint and API routes
- `backend/ocr_service.py`
  - PaddleOCR integration, Gemini structured receipt extraction, fallback parsing
- `backend/policy_parser.py`
  - policy upload, text extraction, Gemini policy parsing, active policy management
- `backend/policy_engine.py`
  - normalized compliance evaluation and item-level reasoning
- `backend/agentic_workflow.py`
  - `AuditOrchestrator` and `ComplianceReviewer`
- `backend/report_service.py`
  - reimbursement report building
- `backend/schema_normalizer.py`
  - canonical receipt/policy schema normalization
- `backend/db.py`
  - SQLite initialization and persistence helpers
- `frontend/app.py`
  - Streamlit product-style UI
- `tests/`
  - unit tests and API smoke tests

## Run Backend

From the project root:

```bash
cd /Users/zhangyichen/Documents/Playground/fyp
pip install -r requirements.txt
pip install paddlepaddle
export GEMINI_API_KEY="your_api_key"
uvicorn main:app --reload --app-dir backend
```

Backend startup notes:

- SQLite database file is created automatically at `data/app.db`
- tables are initialized automatically on FastAPI startup
- policy files are still exported under `data/policies/` for compatibility and inspection

## Run Frontend

In a second terminal:

```bash
cd /Users/zhangyichen/Documents/Playground/fyp
streamlit run frontend/app.py
```

## Run Tests

```bash
cd /Users/zhangyichen/Documents/Playground/fyp
python3 -m pytest tests -q
```

Test notes:

- tests do not call real Gemini or real PaddleOCR
- API smoke tests stub external OCR/LLM imports
- tests use temporary SQLite paths for isolation

## Database Schema Summary

SQLite tables:

- `policies`
  - uploaded policy metadata
  - parsed policy summary JSON
  - full normalized policy JSON
  - active policy flag
- `receipts`
  - uploaded receipt metadata
  - raw OCR text
  - OCR lines JSON
  - structured extraction JSON
  - OCR payload JSON
- `reports`
  - generated reimbursement report payload
  - associated receipt ID
  - associated policy ID
  - stored OCR/compliance/report snapshots

## Agentic Workflow Upgrade

The project was not rewritten into a heavy multi-agent framework.

Instead, it now has a lightweight agentic layer:

- `AuditOrchestrator`
  - runs before compliance
  - checks missing key receipt fields, high-value receipts, and weak OCR signals
  - returns a workflow decision such as `proceed_direct` or `manual_review`
- `ComplianceReviewer`
  - runs after compliance
  - reviews warnings, hard-rule conflicts, and orchestration flags
  - returns reviewer notes and reviewer flags

This keeps the original pipeline stable while adding practical decision-routing and review behavior.

## Known Limitations / Future Work

- Gemini output can still vary across receipts and policies
- OCR quality depends on receipt image quality and PaddleOCR accuracy
- dependency handling for add-ons and bundled items is improved but still heuristic in edge cases
- report history is stored in SQLite, but the frontend does not yet expose a full historical report browser
- there is no user authentication or multi-user separation
- compliance remains a prototype hybrid evaluator, not a production rules engine
