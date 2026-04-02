from __future__ import annotations

import hashlib
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from agentic_workflow import AuditAgent, AuditOrchestrator, CaseMemory, ComplianceReviewer, ReviewerResult, WorkflowDecision
from db import init_db, insert_receipt, insert_report, list_reports_history
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from ocr_service import (
    build_ocr_payload,
    extract_invoice_structured,
    image_suffix,
    run_ocr as run_paddle_ocr,
)
from policy_parser import (
    ACTIVE_POLICY_PATH,
    get_active_policy,
    list_policies,
    set_active_policy,
    upload_and_parse_policy,
)
from policy_engine import evaluate_receipt
from report_service import build_report


app = FastAPI(title="AI Reimbursement Audit Prototype", version="0.1.0")
case_memory = CaseMemory()
audit_orchestrator = AuditOrchestrator(case_memory=case_memory)
compliance_reviewer = ComplianceReviewer(case_memory=case_memory)
audit_agent = AuditAgent(
    orchestrator=audit_orchestrator,
    reviewer=compliance_reviewer,
    case_memory=case_memory,
)

#CORS settings, let frontend access the API 
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

#initialize the database when the application starts
@app.on_event("startup")
def startup_event() -> None:
    init_db()

# Utility function to compute SHA-256 hash of file content for deduplication and integrity checks
def sha256_bytes(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()

#when a frontend request is sent, the variable you need
class ComplianceRequest(BaseModel):
    ocr_result: dict[str, Any]


class ReportRequest(BaseModel):
    ocr_result: dict[str, Any]
    compliance_result: dict[str, Any]
    selected_item_ids: list[str] = Field(default_factory=list)


class ActivePolicyRequest(BaseModel):
    policy_id: str

#collect the policy rules from the item_evaluations.
def collect_triggered_policy_rules(compliance_result: dict[str, Any]) -> list[str]:
    return sorted(
        {
            str(item.get("policy_rule_name") or "").strip()
            for item in compliance_result.get("item_evaluations", [])
            if isinstance(item, dict) and str(item.get("policy_rule_name") or "").strip()
        }
    )

#find similar past cases
def refresh_case_context(
    *,
    ocr_result: dict[str, Any],
    active_policy: dict[str, Any] | None,
    compliance_result: dict[str, Any],
    reviewer_result: ReviewerResult | None = None,
) -> dict[str, Any]:
    return case_memory.summarize_case_context(
        ocr_result,
        active_policy,
        compliance_result=compliance_result,
        reviewer_result=reviewer_result,
    )

# Attach workflow metadata to the compliance result
def attach_workflow_metadata(
    *,
    compliance_result: dict[str, Any],
    reviewer_result: ReviewerResult,
    workflow_decision: WorkflowDecision,
    saved_case_summary: dict[str, Any],
    agent_trace: list[dict[str, Any]] | None = None,
    agent_messages: list[dict[str, Any]] | None = None,
    agent_profile: dict[str, Any] | None = None,
) -> dict[str, Any]:
    compliance_result["workflow_decision"] = workflow_decision.to_dict()
    compliance_result["reviewer_result"] = reviewer_result.to_dict()
    compliance_result["case_context"] = workflow_decision.case_context
    compliance_result["triggered_policy_rules"] = collect_triggered_policy_rules(compliance_result)
    compliance_result["workflow_trace"] = {
        "case_summary_id": saved_case_summary.get("case_id"),
        "route": workflow_decision.decision,
        "review_status": reviewer_result.final_status,
        "recommended_action": reviewer_result.recommended_action,
        "memory_notes": (workflow_decision.case_context or {}).get("memory_notes", []),
    }
    compliance_result["agent_trace"] = agent_trace or []
    compliance_result["agent_messages"] = agent_messages or []
    compliance_result["agent_profile"] = agent_profile or {}
    compliance_result["compliance_result_source"] = "gemini"
    return compliance_result

# Run the compliance workflow: evaluate the receipt, get reviewer feedback, and save the case summary
def run_compliance_workflow(
    *,
    ocr_result: dict[str, Any],
    active_policy: dict[str, Any] | None,
    workflow_decision: WorkflowDecision,
) -> dict[str, Any]:
    agent_run = audit_agent.run(
        ocr_result=ocr_result,
        active_policy=active_policy,
        compliance_runner=evaluate_receipt,
        initial_workflow_decision=workflow_decision,
    )
    return attach_workflow_metadata(
        compliance_result=agent_run["compliance_result"],
        reviewer_result=agent_run["reviewer_result"],
        workflow_decision=agent_run["workflow_decision"],
        saved_case_summary=agent_run["saved_case_summary"],
        agent_trace=agent_run.get("agent_trace"),
        agent_messages=agent_run.get("agent_messages"),
        agent_profile=agent_run.get("agent_profile"),
    )

##Api interface
@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}

#check file
@app.post("/upload-receipt")
async def upload_receipt(file: UploadFile = File(...)) -> dict[str, Any]:
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing file name.")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    return {
        "message": "Receipt uploaded successfully.",
        "file_name": file.filename,
        "content_type": file.content_type or "application/octet-stream",
        "size_bytes": len(content),
    }

# OCR endpoint: process the uploaded receipt image, extract text and structured data, save to database, and return the OCR payload
@app.post("/ocr")
@app.post("/mock-ocr")
async def ocr_endpoint(file: UploadFile = File(...)) -> dict[str, Any]:
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing file name.")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    receipt_hash = sha256_bytes(content)

    suffix = image_suffix(file.filename)
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as temp_file:
        temp_file.write(content)
        temp_path = Path(temp_file.name)

    try:
        ocr_result = run_paddle_ocr(str(temp_path))
        raw_text = ocr_result["raw_text"]
        raw_lines = ocr_result["raw_lines"]
        try:
            structured_data, structured_data_source = extract_invoice_structured(raw_text)
        except Exception as exc:
            print(f"OCR STRUCTURED EXTRACTION ERROR: {exc}", flush=True)
            raise HTTPException(status_code=502, detail="Structured OCR extraction failed.") from exc
    finally:
        temp_path.unlink(missing_ok=True)

    print(f"OCR RESULT SOURCE: {structured_data_source}", flush=True)
    print("==== OCR DEBUG ====", flush=True)
    print("RAW TEXT PREVIEW:", raw_text[:300], flush=True)
    print("STRUCTURED DATA:", structured_data, flush=True)
    print("STRUCTURED DATA TYPE:", type(structured_data), flush=True)
    print("==== END OCR DEBUG ====", flush=True)

    ocr_payload = build_ocr_payload(
        source_file=file.filename,
        receipt_hash=receipt_hash,
        raw_text=raw_text,
        raw_lines=raw_lines,
        structured_data=structured_data,
        structured_data_source=structured_data_source,
    )
    receipt_id = f"receipt_{receipt_hash[:16]}"
    insert_receipt(
        receipt_id=receipt_id,
        source_file=file.filename,
        receipt_hash=receipt_hash,
        raw_text=raw_text,
        raw_lines=raw_lines,
        structured_data=structured_data,
        structured_data_source=structured_data_source,
        ocr_payload=ocr_payload,
        uploaded_at=datetime.now(UTC).isoformat(),
    )
    ocr_payload["receipt_id"] = receipt_id
    return ocr_payload

# Compliance check endpoint
@app.post("/compliance-check")
def compliance_check(payload: ComplianceRequest) -> dict[str, Any]:
    print("API /compliance-check START", flush=True)
    print("API ACTIVE POLICY FILE PATH:", ACTIVE_POLICY_PATH, flush=True)
    active_policy = get_active_policy()
    if not active_policy:
        raise HTTPException(status_code=409, detail="No active policy selected.")
    workflow_decision = audit_orchestrator.decide(payload.ocr_result, active_policy)
    compliance_result = run_compliance_workflow(
        ocr_result=payload.ocr_result,
        active_policy=active_policy,
        workflow_decision=workflow_decision,
    )
    print("COMPLIANCE RESULT SOURCE: gemini", flush=True)
    return compliance_result

# Policy management endpoints
@app.post("/policies/upload")
async def upload_policy_document(file: UploadFile = File(...)) -> dict[str, Any]:
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing policy file name.")

    suffix = Path(file.filename).suffix.lower()
    if suffix not in {".pdf", ".docx"}:
        raise HTTPException(status_code=400, detail="Unsupported policy file type.")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded policy file is empty.")

    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as temp_file:
        temp_file.write(content)
        temp_path = Path(temp_file.name)

    try:
        policy = upload_and_parse_policy(temp_path, file.filename)
    finally:
        temp_path.unlink(missing_ok=True)

    return policy


@app.get("/policies")
def policy_list() -> dict[str, Any]:
    return {"policies": list_policies()}


@app.post("/policies/active")
def activate_policy(payload: ActivePolicyRequest) -> dict[str, Any]:
    return set_active_policy(payload.policy_id)


@app.get("/policies/active")
def active_policy() -> dict[str, Any]:
    policy = get_active_policy()
    return {"active_policy": policy}

# Report generation endpoint
@app.post("/generate-report")
def generate_report(payload: ReportRequest) -> dict[str, Any]:
    report = build_report(
        ocr_result=payload.ocr_result,
        compliance_result=payload.compliance_result,
        selected_item_ids=payload.selected_item_ids,
    )
    report_id = report.get("report_id") or f"report_{datetime.now(UTC).strftime('%Y%m%d%H%M%S')}"
    receipt_id = payload.ocr_result.get("receipt_id")
    active_policy = get_active_policy()
    policy_id = (active_policy or {}).get("policy_id")
    insert_report(
        report_id=report_id,
        receipt_id=receipt_id,
        policy_id=policy_id,
        ocr_result=payload.ocr_result,
        compliance_result=payload.compliance_result,
        selected_item_ids=payload.selected_item_ids,
        report_json=report,
        created_at=report.get("generated_at"),
    )
    return report

# Endpoint to list historical reports for display in the frontend report history view
@app.get("/reports/history")
def report_history() -> dict[str, Any]:
    return {"reports": list_reports_history()}
