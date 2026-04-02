# Defense Quick Guide

## 30-Second Overview

This project is a reimbursement auditing system with a stable pipeline and a lightweight agentic layer.
The pipeline handles OCR, policy matching, compliance checks, and report generation.
The agentic layer adds practical decision-routing and review governance:

- `AuditOrchestrator` routes each case (`proceed_direct`, `manual_review`, `request_additional_documents`)
- `AuditOrchestrator` routes each case (`proceed_direct`, `manual_review`, `request_additional_documents`)
- `ComplianceReviewer` reviews compliance outputs and returns structured escalation reasoning
- `CaseMemory` provides lightweight historical context from prior cases in SQLite

## 1-Minute `/compliance-check` Walkthrough

Backend entrypoint: `backend/main.py` -> `POST /compliance-check`

1. Load active policy
2. `AuditOrchestrator.decide(...)` selects initial workflow path
3. `evaluate_receipt(...)` runs compliance logic
4. `CaseMemory` builds case context from prior similar cases
5. `ComplianceReviewer.review(...)` returns structured reviewer result
6. Save compact case summary to `audit_case_history` in SQLite
7. Return response with:
   - `workflow_decision`
   - `reviewer_result`
   - `case_context`
   - `triggered_policy_rules`
   - `workflow_trace`

## What to Show in Demo

### Case A: No Active Policy
- Expected result: API rejects the request
- Explain: policy-based audit cannot proceed without an active policy

### Case B: Missing Key Receipt Fields
- Example: missing invoice number or very low OCR confidence
- Expected route: `request_additional_documents`
- Explain: case may be valid but lacks enough evidence

### Case C: High-Amount Receipt
- Expected route: `manual_review` (above auto-approval threshold)
- Explain: requires human approval despite valid extraction

## Most Common Questions and Short Answers

### Why not full multi-agent framework?
This project intentionally uses lightweight deterministic components to stay explainable and stable for a student prototype.

### Why keep API-based frontend/backend instead of direct function imports?
Frontend (Streamlit) and backend (FastAPI) run as separate processes, so communication is done through HTTP APIs.

### What does agentic behavior add?
It adds explicit routing and structured review reasoning around the existing pipeline, improving consistency and explainability.

### How is memory implemented?
SQLite table `audit_case_history` stores compact case summaries and retrieves top similar cases using rule-based scoring (no embeddings).

## File Map to Study First

1. `backend/main.py` (API orchestration and workflow assembly)
2. `backend/policy_engine.py` (core compliance logic)
3. `backend/agentic_workflow.py` (orchestrator/reviewer/memory)
4. `backend/db.py` (SQLite persistence)
5. `frontend/app.py` (UI flow and API consumption)
