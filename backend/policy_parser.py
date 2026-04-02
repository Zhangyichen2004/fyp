from __future__ import annotations

import json
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from db import (
    get_active_policy_db,
    list_policies_db,
    set_active_policy_db,
    upsert_policy,
)
from docx import Document
from pypdf import PdfReader

from ocr_service import GEMINI_MODEL_NAME, get_gemini_client, parse_json_response
from schema_normalizer import normalize_policy_json


ROOT_DIR = Path(__file__).resolve().parent.parent
POLICY_DIR = ROOT_DIR / "data" / "policies"
UPLOADED_DIR = POLICY_DIR / "uploaded_files"
PARSED_DIR = POLICY_DIR / "parsed_json"
ACTIVE_POLICY_PATH = POLICY_DIR / "active_policy.json"


def ensure_policy_storage() -> None:
    POLICY_DIR.mkdir(parents=True, exist_ok=True)
    UPLOADED_DIR.mkdir(parents=True, exist_ok=True)
    PARSED_DIR.mkdir(parents=True, exist_ok=True)


def _safe_name(file_name: str) -> str:
    return Path(file_name).name.replace(" ", "_")


def _policy_id(file_name: str) -> str:
    timestamp = datetime.now(UTC).strftime("%Y%m%d%H%M%S")
    stem = Path(_safe_name(file_name)).stem
    return f"{timestamp}_{stem}"


def save_uploaded_policy(temp_path: Path, original_name: str) -> tuple[str, Path]:
    ensure_policy_storage()
    policy_id = _policy_id(original_name)
    saved_path = UPLOADED_DIR / f"{policy_id}{temp_path.suffix.lower()}"
    shutil.copyfile(temp_path, saved_path)
    return policy_id, saved_path


def extract_policy_text(file_path: Path) -> str:
    suffix = file_path.suffix.lower()
    if suffix == ".pdf":
        reader = PdfReader(str(file_path))
        return "\n".join((page.extract_text() or "") for page in reader.pages).strip()
    if suffix == ".docx":
        document = Document(str(file_path))
        paragraph_text = [paragraph.text for paragraph in document.paragraphs if paragraph.text.strip()]
        table_text: list[str] = []
        for table in document.tables:
            for row in table.rows:
                row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                if row_text:
                    table_text.append(row_text)
        return "\n".join(paragraph_text + table_text).strip()
    raise ValueError("Unsupported policy file type. Only .pdf and .docx are supported.")


def parse_policy_text(raw_policy_text: str) -> dict[str, Any] | None:
    print("POLICY PARSING START", flush=True)
    print("RAW POLICY TEXT PREVIEW:", raw_policy_text[:500], flush=True)
    prompt = f"""
You are a policy extraction system.
Return JSON only.
Use the exact schema below.
Separate explicit machine-checkable rules into hard_rules.
Put ambiguous, contextual, or exception-based rules into soft_rules.
Preserve important original wording in soft_rules.original_text.
Keep the original English policy meaning.
Extract only explicit numeric, boolean, document, category, approval, class, and deadline requirements into hard_rules.

Required schema:
{{
  "policy_name": "",
  "policy_version": "",
  "company_name": "",
  "currency": "GBP",
  "hard_rules": {{
    "receipt_required": true,
    "statement_required_categories": [],
    "submission_deadline_days": null,
    "cross_year_deadline": "",
    "approval_required_categories": [],
    "max_auto_approval_amount": null,
    "meal_limit_domestic_per_day": null,
    "meal_limit_international_per_day": null,
    "hotel_limit_domestic_per_day": {{}},
    "hotel_limit_international_per_day": null,
    "flight_economy_only": false,
    "advance_booking_days": null,
    "train_required_under_hours": null,
    "train_seat_class": "",
    "taxi_requires_trip_record": false,
    "taxi_luxury_forbidden": false,
    "non_reimbursable_items": []
  }},
  "soft_rules": [
    {{
      "rule_type": "",
      "description": "",
      "original_text": ""
    }}
  ],
  "raw_policy_text": ""
}}

Policy text:
{raw_policy_text}
""".strip()

    client = get_gemini_client()
    response = client.models.generate_content(
        model=GEMINI_MODEL_NAME,
        contents=prompt,
        config={"response_mime_type": "application/json", "temperature": 0},
    )
    response_text = getattr(response, "text", "") or ""
    print("POLICY GEMINI RAW RESPONSE:", response_text, flush=True)
    if not response_text.strip():
        return None
    try:
        parsed = parse_json_response(response_text)
        parsed["raw_policy_text"] = raw_policy_text
        normalized = normalize_policy_json(parsed)
        print("NORMALIZED POLICY JSON:", normalized, flush=True)
        return normalized
    except Exception as exc:
        print(f"POLICY JSON PARSE ERROR: {exc}", flush=True)
        return None


def save_parsed_policy_json(policy_id: str, policy_json: dict[str, Any], original_file_name: str, stored_file_name: str) -> Path:
    ensure_policy_storage()
    payload = {
        "policy_id": policy_id,
        "original_file_name": original_file_name,
        "stored_file_name": stored_file_name,
        "uploaded_at": datetime.now(UTC).isoformat(),
        "policy_json": policy_json,
    }
    parsed_path = PARSED_DIR / f"{policy_id}.json"
    parsed_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return parsed_path


def upload_and_parse_policy(temp_path: Path, original_name: str) -> dict[str, Any]:
    policy_id, stored_path = save_uploaded_policy(temp_path, original_name)
    raw_policy_text = extract_policy_text(stored_path)
    parsed_policy_json = parse_policy_text(raw_policy_text)
    if parsed_policy_json is None:
        parsed_policy_json = normalize_policy_json({"raw_policy_text": raw_policy_text})
    uploaded_at = datetime.now(UTC).isoformat()
    save_parsed_policy_json(policy_id, parsed_policy_json, original_name, stored_path.name)
    upsert_policy(
        policy_id=policy_id,
        original_file_name=original_name,
        stored_file_name=stored_path.name,
        uploaded_at=uploaded_at,
        policy_name=parsed_policy_json.get("policy_name") or original_name,
        policy_version=parsed_policy_json.get("policy_version", ""),
        company_name=parsed_policy_json.get("company_name", ""),
        currency=parsed_policy_json.get("currency", "GBP"),
        summary=build_policy_summary(parsed_policy_json),
        policy_json=parsed_policy_json,
        is_active=False,
    )
    return set_active_policy(policy_id)


def get_policy_metadata(policy_id: str) -> dict[str, Any]:
    parsed_path = PARSED_DIR / f"{policy_id}.json"
    payload = json.loads(parsed_path.read_text(encoding="utf-8"))
    policy_json = payload["policy_json"]
    return {
        "policy_id": payload["policy_id"],
        "original_file_name": payload["original_file_name"],
        "stored_file_name": payload["stored_file_name"],
        "uploaded_at": payload["uploaded_at"],
        "policy_name": policy_json.get("policy_name") or payload["original_file_name"],
        "policy_version": policy_json.get("policy_version", ""),
        "company_name": policy_json.get("company_name", ""),
        "summary": build_policy_summary(policy_json),
        "policy_json": policy_json,
    }


def list_policies() -> list[dict[str, Any]]:
    ensure_policy_storage()
    policies_from_db = list_policies_db()
    if policies_from_db:
        return policies_from_db
    policies: list[dict[str, Any]] = []
    for parsed_path in sorted(PARSED_DIR.glob("*.json"), reverse=True):
        try:
            policy_id = parsed_path.stem
            policies.append(get_policy_metadata(policy_id))
        except Exception:
            continue
    return policies


def set_active_policy(policy_id: str) -> dict[str, Any]:
    policy = set_active_policy_db(policy_id)
    if policy is None:
        policy = get_policy_metadata(policy_id)
    if policy is None:
        raise FileNotFoundError(f"Policy not found: {policy_id}")
    ACTIVE_POLICY_PATH.write_text(json.dumps(policy, indent=2), encoding="utf-8")
    print("ACTIVE POLICY CHANGED:", policy_id, flush=True)
    print("ACTIVE POLICY FILE:", ACTIVE_POLICY_PATH, flush=True)
    return policy


def get_active_policy() -> dict[str, Any] | None:
    ensure_policy_storage()
    policy = get_active_policy_db()
    if policy is not None:
        return policy
    if not ACTIVE_POLICY_PATH.exists():
        return None
    return json.loads(ACTIVE_POLICY_PATH.read_text(encoding="utf-8"))


def build_policy_summary(policy_json: dict[str, Any]) -> dict[str, Any]:
    hard_rules = policy_json.get("hard_rules", {})
    soft_rules = policy_json.get("soft_rules", [])
    return {
        "policy_name": policy_json.get("policy_name", ""),
        "policy_version": policy_json.get("policy_version", ""),
        "company_name": policy_json.get("company_name", ""),
        "currency": policy_json.get("currency", "GBP"),
        "hard_rule_count": len([key for key, value in hard_rules.items() if value not in (None, "", [], {}, False)]),
        "soft_rule_count": len(soft_rules),
        "max_auto_approval_amount": hard_rules.get("max_auto_approval_amount"),
        "non_reimbursable_items": hard_rules.get("non_reimbursable_items", []),
    }
